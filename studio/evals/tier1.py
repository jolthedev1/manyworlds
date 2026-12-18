"""Tier 1: the checks that need a model. Opt-in, capped by an explicit --max-usd, every call logged, and replayed
for free when nothing changed.

`ReplayJudge` wraps a model client. Each call is keyed (studio.cache, kind "evals") on everything that decides the
answer: the model, the schema, the system prompt, the prompt and any image bytes. A hit returns the recorded answer
at $0; a miss calls the inner client, but only if the call's estimate fits what is left of the budget, and records
the answer. With no inner client (replay only, the default) a miss raises `ReplayMiss`: nothing is ever paid without
a client and a budget. Every call, paid or replayed, is a line in data/evals/costs.jsonl.

Cases (suite "judges", baseline fixtures/evals/baselines/judges.json once one has been accepted):

- `script_gate`: the story engine's final gate (studio.story.judging.final_gate): a candidate script against the
  frozen champion (fixtures/evals/script/champion_ep02/final.txt), both orders, qualified judges of another model
  family than either writer. Passes at >= 6 of 8 (an absolute rule, whatever the baseline says).
- `vision_slice`: the vision QC (studio.editorial.vision_qc.review_beats) over a render of the ep01 slice, against
  the frozen slice plan. Critical findings (a picture that contradicts the words) fail outright.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from ..llm import LLMBudgetExceeded
from ..script_engine.errors import BudgetExceeded
from .core import FIXTURES, ROOT, Case, Metric

COSTS = ROOT / "data" / "evals" / "costs.jsonl"
KEY_VERSION = "evals-judge-1"
# What a call may cost at most, before the provider reports the real figure (the reserves the callers use).
EST_USD = {"script": 0.02, "vision": 0.004, "default": 0.01}


class EvalBudgetExceeded(BudgetExceeded, LLMBudgetExceeded):
    """--max-usd would be passed. Both base classes, so the story gate and the vision QC stop the way they do for
    their own budgets (the gate stops; the vision QC marks the beat unreviewed)."""


class ReplayMiss(EvalBudgetExceeded):
    """No recorded answer and no client to make one: as far as the caller can tell, there is no budget."""


class ReplayJudge:
    def __init__(self, inner=None, *, max_usd: float = 0.0, suite: str = "judges", est_usd: float | None = None,
                 cache_root: Path | None = None, cost_log: Path | None = None):
        from ..cache import cache
        self.inner, self.max_usd, self.suite = inner, float(max_usd), suite
        self.est = EST_USD["default"] if est_usd is None else est_usd
        self.store = cache("evals", root=cache_root) if cache_root else cache("evals")
        self.cost_log = cost_log or COSTS
        self.spent = 0.0
        self.paid = self.replayed = 0
        self._lock = threading.Lock()

    # ---- the two client shapes the platform uses
    def call(self, *, agent: str, model: str, schema, prompt: str, system: str = "", prefix: str = "", **kw):
        """studio.story.client.StoryLLM.call"""
        return self._run("call", agent, model, schema, [system, prefix, prompt], [],
                         lambda: self.inner.call(agent=agent, model=model, schema=schema, prompt=prompt, system=system,
                                                 prefix=prefix, **kw))

    def structured(self, *, system: str, prompt: str, schema, agent: str = "", model: str | None = None,
                   images: list | None = None, **kw):
        """studio.llm clients' structured()"""
        return self._run("structured", agent, model or "", schema, [system, prompt], list(images or []),
                         lambda: self.inner.structured(system=system, prompt=prompt, schema=schema, agent=agent,
                                                       model=model, images=images, **kw))

    # ---- the core
    def key(self, agent: str, model: str, schema, texts: list[str], images: list) -> str:
        parts: list = [KEY_VERSION, agent, model, getattr(schema, "__name__", str(schema)), *texts]
        parts += [Path(p).read_bytes() for p in images]
        return self.store.key(*parts)

    def _run(self, how, agent, model, schema, texts, images, make):
        k = self.key(agent, model, schema, texts, images)
        raw = self.store.get_bytes(k, ".json")
        if raw is not None:
            ans = schema.model_validate_json(raw)
            with self._lock:
                self.replayed += 1
            self._log(agent, model, 0.0, replayed=True)
            return ans
        if self.inner is None:
            raise ReplayMiss(f"{agent}: no recorded verdict (run tier 1 with a client and --max-usd to record one)")
        with self._lock:
            if self.spent + self.est > self.max_usd + 1e-9:
                raise EvalBudgetExceeded(f"{agent}: the next call (up to ${self.est:.3f}) would pass --max-usd "
                                         f"${self.max_usd:.2f} (spent ${self.spent:.3f})")
            self.spent += self.est   # reserve; corrected below when the client reports the real cost
        before = self._inner_spent()
        try:
            ans = make()
        except Exception:
            with self._lock:
                self.spent -= self.est
            raise
        after = self._inner_spent()
        usd = (after - before) if (before is not None and after is not None and after >= before) else self.est
        with self._lock:
            self.spent += usd - self.est
            self.paid += 1
        self.store.put_bytes(k, ans.model_dump_json().encode(), ".json")
        self._log(agent, model, usd, replayed=False)
        return ans

    def _inner_spent(self) -> float | None:
        for path in (("ledger", "spent"), ("spent",), ("costs", "spent")):
            obj = self.inner
            try:
                for name in path:
                    obj = getattr(obj, name)
                v = obj() if callable(obj) else obj
                return float(v)
            except (AttributeError, TypeError, ValueError):
                continue
        return None

    def _log(self, agent, model, usd, *, replayed):
        self.cost_log.parent.mkdir(parents=True, exist_ok=True)
        rec = {"t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "suite": self.suite, "agent": agent,
               "model_family": (model or "").split("/")[0], "usd": round(usd, 5), "replayed": replayed}
        with self._lock, self.cost_log.open("a") as f:
            f.write(json.dumps(rec) + "\n")


# ------------------------------------------------------------------------------------------ cases

CHAMPION = FIXTURES / "script" / "champion_ep02" / "final.txt"


def qualified_judges(path: Path | None = None) -> tuple[list[str], dict[str, float]]:
    """The judges the gold set qualified (studio/story/gold/judge_qualification.json) and their weights."""
    from ..story.judging import QUAL_FILE
    d = json.loads(Path(path or QUAL_FILE).read_text())
    ok = {m: r for m, r in d.items() if r.get("qualified")}
    return sorted(ok), {m: float(r.get("weight", 1.0)) for m, r in ok.items()}


def case_script_gate(judge: ReplayJudge, candidate_text: str, *, family: str = "", judges: list[str] | None = None,
                     weights: dict[str, float] | None = None, need: int = 6, of: int = 8) -> Case:
    from ..story.judging import Candidate, final_gate
    if judges is None:
        judges, weights = qualified_judges()
    new = Candidate("candidate", candidate_text, family)
    champ = Candidate("champion", CHAMPION.read_text(), "")
    res = final_gate(judge, new, champ, judges, weights or {}, need=need, of=of, stage="evals")
    errors = [v for v in res["verdicts"] if "error" in v]
    return Case("script_gate", [
        Metric("wins", res["wins"], "higher", 0, f"need {res['need']}"),
        Metric("valid_verdicts", res["valid"], "higher", 0),
        Metric("weighted_margin", res["weighted_margin"], "higher", 0.5),
        Metric("gate_pass", 1.0 if res["pass"] else 0.0, "higher", 0, "absolute: >= 6 of 8 against the champion"),
    ], {"errors": [e["error"][:120] for e in errors][:4], "criteria": res["criteria"]})


def case_vision(judge: ReplayJudge, video: Path, *, plan: dict | None = None, root: Path | None = None) -> Case:
    import tempfile
    from ..editorial.vision_qc import beat_score, review_beats, vision_findings
    from .plan import caption_words, load_slice
    p0, side = load_slice()
    plan = plan or p0
    with tempfile.TemporaryDirectory() as td:
        rev = review_beats(plan, Path(video), caption_words(plan), sidecars=side, root=Path(root or td), llm=judge)
    ok = {k: v for k, v in rev.items() if "review" in v}
    found = vision_findings(ok)
    scores = [beat_score(v["review"]) for v in ok.values()]
    sev = {s: sum(f.severity == s for f in found) for s in ("critical", "major", "minor")}
    return Case("vision_slice", [
        Metric("reviewed", len(ok), "higher", 0, f"of {len(rev)} beats"),
        Metric("critical", sev["critical"], "lower", 0, "absolute: a contradiction fails"),
        Metric("major", sev["major"], "lower", 1),
        Metric("beat_score_mean", sum(scores) / len(scores) if scores else 0.0, "higher", 0.3),
    ], {"errors": [v.get("error") for v in rev.values() if "error" in v][:4]})


ABSOLUTE = {("script_gate", "gate_pass"): 1.0, ("vision_slice", "critical"): 0.0}


def absolute_failures(cases: list[Case]) -> list[str]:
    out = []
    for c in cases:
        for m in c.metrics:
            lim = ABSOLUTE.get((c.id, m.name))
            if lim is None:
                continue
            bad = m.value < lim if m.better == "higher" else m.value > lim
            if bad:
                out.append(f"{c.id}.{m.name} = {m.value:g} (rule: {'>=' if m.better == 'higher' else '<='} {lim:g})")
    return out
