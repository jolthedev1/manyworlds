"""python -m studio.ideation: the front of the funnel from the command line.

    python -m studio.ideation run --topic "..." --facts facts.json --out DIR                    # offline ranker, $0
    python -m studio.ideation run --topic "..." --facts facts.json --out DIR --ranker paid --max-usd 0.30
    python -m studio.ideation run ... --candidates cands.json      # rank given packages instead of generating
    python -m studio.ideation run ... --coverage runs/x/angle.json # novelty also against a saturation search
    python -m studio.ideation research --topic "..." --out facts.json --max-usd 0.10           # web-search facts
    python -m studio.ideation record-gold --ranker free|paid --max-usd 0.20                    # eval cassettes

Facts: a JSON list of strings, a JSON object with "facts", a Dossier JSON (claims[].text) or a text file with one
fact per line. Paid calls go through OpenRouter (the proxy injects the key) and stop at --max-usd; nothing paid
starts when the account balance is under $8.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

GEN_MODEL = "anthropic/claude-sonnet-5.5"
RESEARCH_MODEL = "openai/gpt-6.1-terra"
MIN_BALANCE = 8.0


def load_facts(p: Path) -> list[str]:
    t = Path(p).read_text()
    if p.suffix == ".json":
        d = json.loads(t)
        if isinstance(d, dict):
            d = d.get("facts") or d.get("claims") or []
        return [x if isinstance(x, str) else x.get("text", "") for x in d if x]
    return [ln.strip("-* \t") for ln in t.splitlines() if ln.strip()]


class Budget:
    """Wraps studio.llm's OpenRouterLLM: refuses a call once the spend reaches the cap; logs every call."""

    def __init__(self, inner, cap: float):
        self.inner, self.cap = inner, cap
        self.log: list[dict] = []

    def spent(self) -> float:
        from ..llm import llm_spent
        return llm_spent()

    def structured(self, **kw):
        if self.spent() >= self.cap:
            from ..llm import LLMBudgetExceeded
            raise LLMBudgetExceeded(f"ideation: ${self.spent():.4f} of ${self.cap:.2f} spent")
        before = self.spent()
        out = self.inner.structured(**kw)
        self.log.append({"agent": kw.get("agent"), "model": kw.get("model"), "usd": round(self.spent() - before, 6)})
        return out


def balance() -> float | None:
    import urllib.request
    try:
        with urllib.request.urlopen("https://openrouter.ai/api/v1/credits", timeout=30) as r:
            d = json.loads(r.read())["data"]
        return float(d["total_credits"]) - float(d["total_usage"])
    except Exception:  # noqa: BLE001 - unknown balance: the caller refuses to pay
        return None


def paid_llm(cap: float):
    if cap <= 0:
        return None
    b = balance()
    if b is None or b < MIN_BALANCE:
        raise SystemExit(f"refusing paid calls: OpenRouter balance {'unknown' if b is None else 'below the floor'}")
    from ..llm import OpenRouterLLM
    return Budget(OpenRouterLLM(), cap)


def cmd_run(a) -> int:
    from .generate import clean
    from .schemas import CandidateSet
    from .stage import run
    from .tournament import Cassette, LLMJudge
    facts = load_facts(a.facts) if a.facts else []
    llm = paid_llm(a.max_usd)
    judge = None
    if a.ranker != "offline":
        from ..evals.ideation import MODELS
        model = a.judge_model or MODELS[a.ranker]
        judge = LLMJudge(llm, model, cassette=Cassette(Path(a.out) / "cassette_judge.json"), name=a.ranker)
    cands = None
    if a.candidates:
        cands = clean(CandidateSet.model_validate_json(Path(a.candidates).read_text()).candidates)
    elif llm is None:
        raise SystemExit("no --candidates and no budget to generate them (--max-usd)")
    coverage = []
    if a.coverage:
        d = json.loads(Path(a.coverage).read_text())
        if isinstance(d, dict) and "saturation" in d:   # script_engine's angle.json (its saturation search)
            from ..script_engine.angle import Saturation
            from .generate import coverage_from_saturation
            coverage = coverage_from_saturation(Saturation.model_validate(d["saturation"]))
        else:
            coverage = [str(x) for x in d]
    res = run(a.topic, facts, a.out, llm=llm, judge=judge, n=a.n, cands=cands, gen_model=a.gen_model, coverage=coverage,
              top_k=a.top_k, ranker=a.ranker, workers=a.workers)
    if llm is not None:
        res.usd = round(llm.spent(), 4)
        (Path(a.out) / "ideation.json").write_text(res.model_dump_json(indent=1))
        (Path(a.out) / "costs.json").write_text(json.dumps(llm.log, indent=1))
    print(f"{res.decision.status}: " + " ".join(res.decision.reasons))
    if res.contract:
        print(f"title: {res.contract['title']} | thumbnail: {res.contract['thumbnail_text']}")
    print(f"spent ${res.usd:.4f}; {res.comparisons} comparisons; {Path(a.out) / 'ideation.md'}")
    return 0 if res.decision.go else 3


def cmd_research(a) -> int:
    from .research import research
    llm = paid_llm(a.max_usd)
    if llm is None:
        raise SystemExit("research needs --max-usd")
    fl = research(llm, a.topic, model=a.model)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(fl.model_dump_json(indent=1))
    print(f"{len(fl.facts)} facts -> {a.out}; spent ${llm.spent():.4f}")
    return 0


def cmd_record_gold(a) -> int:
    from ..evals.ideation import judge_for, load_gold, score_ranker
    llm = paid_llm(a.max_usd) if a.ranker == "paid" else None
    if a.ranker == "free":
        from ..llm import OpenRouterLLM
        llm = Budget(OpenRouterLLM(), max(a.max_usd, 0.01))   # free models cost $0; the cap is a tripwire
    j = judge_for(a.ranker, llm, replay_only=False)
    ctxs, pairs = load_gold()
    r = score_ranker(j, ctxs, pairs)
    print(json.dumps({k: v for k, v in r.items() if k != "rows"}, indent=1))
    print(f"{j.calls} calls, {j.replayed} replayed, spent ${llm.spent():.4f}")
    return 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    ap = argparse.ArgumentParser(prog="python -m studio.ideation", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--topic", required=True)
    r.add_argument("--facts", type=Path)
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--candidates", type=Path, help="a CandidateSet JSON to rank instead of generating")
    r.add_argument("--coverage", type=Path, help="what is already told: a JSON list of titles/framings, or the "
                   "angle stage's angle.json (its saturation search)")
    r.add_argument("--ranker", choices=("offline", "free", "paid"), default="offline")
    r.add_argument("--judge-model", help="override the ranker's model")
    r.add_argument("--gen-model", default=GEN_MODEL)
    r.add_argument("--n", type=int, default=12)
    r.add_argument("--top-k", type=int, default=12, help="how many clean packages the model judge ranks")
    r.add_argument("--workers", type=int, default=1, help="concurrent judge calls (keep small)")
    r.add_argument("--max-usd", type=float, default=0.0)
    s = sub.add_parser("research")
    s.add_argument("--topic", required=True)
    s.add_argument("--out", type=Path, required=True)
    s.add_argument("--model", default=RESEARCH_MODEL)
    s.add_argument("--max-usd", type=float, default=0.0)
    g = sub.add_parser("record-gold")
    g.add_argument("--ranker", choices=("free", "paid"), required=True)
    g.add_argument("--max-usd", type=float, default=0.0)
    a = ap.parse_args(argv)
    return {"run": cmd_run, "research": cmd_research, "record-gold": cmd_record_gold}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
