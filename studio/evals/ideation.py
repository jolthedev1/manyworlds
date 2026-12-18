"""Ideation suite: how often each packaging ranker picks the better angle of a gold pair.

Gold set: fixtures/evals/ideation/gold.yaml, hand-written pairs of packaged angles (promise, title, thumbnail, click
reason) on the same finance story, one clearly better, labelled with the criterion that decides it (curiosity,
concreteness, stakes, novelty, payoff, demonetization, holistic) and why. Each topic carries the research facts a
package must be paid from.

Rankers (all free at eval time):
  legacy      the writers' room's rule checks before this suite (agents.creative.concept_problems): the 'before'
  offline     studio.ideation.signals through HeuristicJudge (code only)
  free        a no-cost model judge (OpenRouter ':free' model), verdicts recorded in
              fixtures/evals/ideation/verdicts_free.json and replayed here
  paid        a cheap paid model judge, recorded the same way (verdicts_paid.json)
  paid_gated  the same verdicts with the code gates on top, as the ideation stage uses the judge

A recorded ranker whose cassette lacks a pair (the gold set or the prompt changed) reports `unrecorded` > 0, and
that pair counts as a miss: re-record with `python -m studio.ideation record-gold`. Pairs are judged in both
orders (A/B and B/A); for the model judges an order-inconsistent answer is a tie and counts as half.

Metrics per ranker: accuracy (overall, dev split, test split), criterion accuracy (does the judge's pick on the
labelled criterion favour the good side), position consistency, and per-criterion accuracy. The dev/test split is
by a hash of the pair id: the offline signals were tuned looking at dev only. A third split, `hard`, was written
after the offline ranker reached 100% on dev and test, deliberately without the surface cues it reads; it is never
used for tuning.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import yaml

from .core import FIXTURES, Case, Metric

DIR = FIXTURES / "ideation"
GOLD = DIR / "gold.yaml"
RECORDED = {"free": DIR / "verdicts_free.json", "paid": DIR / "verdicts_paid.json"}
MODELS = {"free": "google/gemma-4-26b-a4b-it:free", "paid": "deepseek/deepseek-v4.1-flash-1214"}


def split(pid: str) -> str:
    return "test" if int(hashlib.sha1(pid.encode()).hexdigest(), 16) % 3 == 0 else "dev"


def _pkg(d: dict, pid: str, side: str):
    from ..ideation.schemas import PackagedAngle, Thumbnail
    return PackagedAngle(id=f"{pid}.{side}", promise=d["promise"], title=d["title"],
                         thumbnail=Thumbnail(image=d.get("image", ""), text=d.get("text", "")),
                         click_reason=d.get("click", ""))


def load_gold(path: Path = GOLD) -> tuple[dict, list[dict]]:
    """(contexts by topic id, pairs with packaged good/bad sides)."""
    from ..ideation.signals import Context
    d = yaml.safe_load(Path(path).read_text())
    ctxs = {k: Context(topic=v["topic"], facts=list(v["facts"])) for k, v in d["topics"].items()}
    pairs = []
    for p in d["pairs"]:
        pairs.append({**p, "split": p.get("split") or split(p["id"]), "good_pkg": _pkg(p["good"], p["id"], "good"),
                      "bad_pkg": _pkg(p["bad"], p["id"], "bad")})
    return ctxs, pairs


class LegacyJudge:
    """The rule checks the writers' room applied before this suite existed (agents.creative.concept_problems:
    title length, thumbnail words, thumbnail repeating the title, closeness to a past title): fewer problems
    wins, else a tie. Kept as the 'before' number."""
    name = "legacy"

    def compare(self, a, b, ctx):
        from ..agents.creative import concept_problems
        from ..ideation.schemas import Verdict
        from ..schemas.creative import PackagingConcept

        def n(c):
            return len(concept_problems(PackagingConcept(idea_id="x", title=c.title, thumbnail_concept=c.thumbnail.image,
                                                         thumbnail_text=c.thumbnail.text[:40], promise=c.promise)))
        na, nb = n(a), n(b)
        return Verdict(winner="A" if na < nb else "B" if nb < na else "tie", reason=f"{na} vs {nb} rule problems")


def judge_for(name: str, llm=None, *, replay_only: bool = True):
    from ..ideation.tournament import Cassette, HeuristicJudge, LLMJudge
    if name == "offline":
        return HeuristicJudge()
    if name == "legacy":
        return LegacyJudge()
    # '<ranker>' is the model as it judges; '<ranker>_gated' is how the stage uses it (code gates override it)
    base = name.removesuffix("_gated")
    return LLMJudge(llm, MODELS[base], cassette=Cassette(RECORDED[base], replay_only=replay_only), name=name,
                    gates=name.endswith("_gated"))


def score_ranker(judge, ctxs: dict, pairs: list[dict]) -> dict:
    """Both orders per pair. Returns per-pair results and the aggregates."""
    from ..ideation.tournament import ReplayMiss
    rows = []
    for p in pairs:
        ctx = ctxs[p["topic"]]
        g, b = p["good_pkg"], p["bad_pkg"]
        try:
            v1 = judge.compare(g, b, ctx)   # good is A
            v2 = judge.compare(b, g, ctx)   # good is B
        except ReplayMiss:
            rows.append({"id": p["id"], "criterion": p["criterion"], "split": p["split"], "score": 0.0,
                         "crit": 0.0, "consistent": 0.0, "unrecorded": 1})
            continue
        s1 = {"A": 1.0, "B": 0.0, "tie": 0.5}[v1.winner]
        s2 = {"B": 1.0, "A": 0.0, "tie": 0.5}[v2.winner]
        c = p["criterion"]
        if c in v1.criteria:
            c1 = {"A": 1.0, "B": 0.0, "tie": 0.5}[v1.criteria[c]]
            c2 = {"B": 1.0, "A": 0.0, "tie": 0.5}[v2.criteria[c]]
            crit = (c1 + c2) / 2
        else:
            crit = (s1 + s2) / 2
        rows.append({"id": p["id"], "criterion": c, "split": p["split"], "score": (s1 + s2) / 2, "crit": crit,
                     "consistent": 1.0 if s1 == s2 else 0.0, "unrecorded": 0,
                     "reason": v1.reason})
    return {"rows": rows, **aggregate(rows)}


def aggregate(rows: list[dict]) -> dict:
    def acc(rs, key="score"):
        return round(sum(r[key] for r in rs) / len(rs), 4) if rs else 0.0
    out = {"accuracy": acc(rows), "dev": acc([r for r in rows if r["split"] == "dev"]),
           "test": acc([r for r in rows if r["split"] == "test"]),
           "hard": acc([r for r in rows if r["split"] == "hard"]), "criterion_accuracy": acc(rows, "crit"),
           "consistency": acc(rows, "consistent"), "unrecorded": sum(r["unrecorded"] for r in rows),
           "wrong": sorted(r["id"] for r in rows if r["score"] < 0.5)}
    by = {}
    for r in rows:
        by.setdefault(r["criterion"], []).append(r)
    out["by_criterion"] = {k: acc(v) for k, v in sorted(by.items())}
    return out


LIVE = DIR / "live_salad_oil"


def live_agreement(live: Path = LIVE) -> dict:
    """The offline ranker against the recorded model judge on twelve real generated packages (the live run of
    2026-12-18, 'the 1963 salad oil swindle'): agreement on the model's decisive pairs, both orders."""
    import itertools
    import json as _json

    from ..ideation.schemas import CandidateSet
    from ..ideation.signals import Context
    from ..ideation.tournament import Cassette, HeuristicJudge, LLMJudge, ReplayMiss
    cands = CandidateSet.model_validate_json((live / "candidates.json").read_text()).candidates
    facts = [f["text"] for f in _json.loads((live / "facts.json").read_text())["facts"]]
    ctx = Context(topic="the 1963 salad oil swindle", facts=facts)
    m = LLMJudge(None, MODELS["paid"], cassette=Cassette(live / "cassette_judge.json", replay_only=True), gates=False)
    h = HeuristicJudge()
    agree = decisive = missing = 0
    for a, b in itertools.combinations(cands, 2):
        try:
            v = m.compare(a, b, ctx)
        except ReplayMiss:
            missing += 1
            continue
        if v.winner != "tie":
            decisive += 1
            agree += h.compare(a, b, ctx).winner == v.winner
    return {"pairs": len(cands) * (len(cands) - 1) // 2, "decisive": decisive, "missing": missing,
            "agreement": round(agree / max(1, decisive), 4)}


def run(cases: set[str] | None = None, rankers=("legacy", "offline", "free", "paid", "paid_gated")) -> list[Case]:
    ctxs, pairs = load_gold()
    out = []
    if (not cases or "live_offline_vs_paid" in cases) and (LIVE / "cassette_judge.json").exists():
        la = live_agreement()
        out.append(Case("live_offline_vs_paid", [
            Metric("agreement", la["agreement"], "higher", 0.03,
                   "share of the model judge's decisive verdicts the offline ranker matches (0.5 = chance)"),
            Metric("decisive", la["decisive"], "equal", 0), Metric("unrecorded", la["missing"], "lower", 0)],
            info=la))
    for name in rankers:
        cid = f"gold_{name}"
        if cases and cid not in cases:
            continue
        rec = RECORDED.get(name.removesuffix("_gated"))
        if rec is not None and not rec.exists():
            continue
        r = score_ranker(judge_for(name), ctxs, pairs)
        ms = [Metric("pairs", len(pairs), "equal", 0, "gold-set size: re-baseline when pairs are added"),
              Metric("accuracy", r["accuracy"], "higher", 0.02, "share of pairs where the ranker picks the good side"),
              Metric("accuracy_test", r["test"], "higher", 0.03, "held-out split (offline signals tuned on dev only)"),
              Metric("accuracy_hard", r["hard"], "higher", 0.05, "pairs written after tuning, without surface cues"),
              Metric("criterion_accuracy", r["criterion_accuracy"], "higher", 0.03,
                     "the judge's pick on the labelled criterion favours the good side"),
              Metric("unrecorded", r["unrecorded"], "lower", 0, "pairs with no recorded verdict (re-record)")]
        ms += [Metric(f"acc_{k}", v, "higher", 0.05) for k, v in r["by_criterion"].items()]
        if rec is not None:
            ms.append(Metric("consistency", r["consistency"], "higher", 0.05, "same winner in both orders"))
        out.append(Case(cid, ms, info={"wrong": r["wrong"], "dev": r["dev"], "test": r["test"], "hard": r["hard"]}))
    return out
