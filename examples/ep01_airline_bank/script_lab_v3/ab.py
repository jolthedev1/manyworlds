"""Blind A/B for script_lab_v3: one candidate script against a baseline, three judges from three model
families (none Anthropic, the writer's), each judging BOTH orders. Labels are hidden ("script 1"/"script 2").

    PYTHONPATH=. python examples/ep01_airline_bank/script_lab_v3/ab.py NEW.txt OLD.txt --tag r1_vs_old

Appends every call's cost to costs.jsonl beside this file and refuses to start once that file sums to the cap.
Writes the raw verdicts to ab_runs/<tag>.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from studio.llm import OpenRouterLLM

HERE = Path(__file__).parent
COSTS = HERE / "costs.jsonl"
CAP_USD = 4.0
JUDGES = ["openai/gpt-5.5", "google/gemini-3.1-pro-preview", "x-ai/grok-4.7"]
Pick = Literal["1", "2", "tie"]


class Verdict(BaseModel):
    reasoning: str = Field(description="6-10 sentences: what works and what loses you in each, with specific lines")
    entertaining: Pick
    clarity_for_the_ear: Pick
    takeaway: Pick = Field(description="which leaves the viewer with something they keep")
    originality: Pick
    trust: Pick
    value_per_minute: Pick = Field(description="value delivered per minute of the viewer's time, normalising for length")
    watch_to_end: Literal["1", "2"] = Field(description="which one would YOU personally watch to the end")
    retention_1: float = Field(ge=0, le=100, description="percent of viewers (0-100) still watching at the end of script 1")
    retention_2: float = Field(ge=0, le=100, description="percent (0-100) for script 2")
    overall: Literal["1", "2"]
    confidence: Literal["low", "medium", "high"]
    weakest_moment_1: str = Field(description="the line or stretch where script 1 most risks losing a viewer")
    weakest_moment_2: str


class JsonlCosts:
    def log(self, **kw):
        with COSTS.open("a") as f:
            f.write(json.dumps({k: kw.get(k) for k in ("agent", "model", "usd", "input_tokens", "output_tokens")}) + "\n")


def spent() -> float:
    if not COSTS.exists():
        return 0.0
    return sum(json.loads(l)["usd"] or 0 for l in COSTS.read_text().splitlines() if l.strip())


SYSTEM = ("You are a senior YouTube editor who has studied thousands of retention curves on documentary and "
          "business channels, and also a demanding viewer. You compare two narration scripts for a faceless "
          "documentary video on the same material. You HEAR them read aloud by a narrator at about 150 words a "
          "minute; you don't read them. Judge value per minute: do not reward length, and do not reward a script "
          "for being shorter either. A longer script must earn its extra minutes; a shorter one must not leave the "
          "viewer short-changed.")


def ask(llm, model, one, two, topic, tag, k):
    prompt = (f"Topic: {topic}\n\nSCRIPT 1 ({len(one.split())} words, about {len(one.split())/150:.1f} min)\n{one}\n\n"
              f"SCRIPT 2 ({len(two.split())} words, about {len(two.split())/150:.1f} min)\n{two}\n\n"
              "Judge each criterion: which is more entertaining; which is clearer for the ear; which leaves a better "
              "takeaway the viewer keeps; which is more original; which you trust more; which gives more value per "
              "minute; and which you personally would watch to the end. Estimate end-of-video retention for each. "
              "Then pick the one more viewers would watch to the end, enjoy, and come away from with something worth "
              "having.")
    return llm.structured(system=SYSTEM, prompt=prompt, schema=Verdict, agent=f"ab.{tag}.{k}", model=model,
                          effort="medium")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("new"); ap.add_argument("old"); ap.add_argument("--tag", required=True)
    ap.add_argument("--topic", default="How United Airlines borrowed billions against its frequent flyer program in 2020")
    a = ap.parse_args()
    if spent() >= CAP_USD - 0.3:
        sys.exit(f"cap: ${spent():.2f} of ${CAP_USD:.2f} spent")
    new, old = Path(a.new).read_text().strip(), Path(a.old).read_text().strip()
    llm = OpenRouterLLM(costs=JsonlCosts())
    jobs = [(m, flip) for m in JUDGES for flip in (False, True)]  # flip=True: new is script 1

    def run(job):
        m, flip = job
        one, two = (new, old) if flip else (old, new)
        try:
            v = ask(llm, m, one, two, a.topic, a.tag, f"{m.split('/')[0]}.{'newfirst' if flip else 'oldfirst'}")
        except Exception as e:  # report, don't hide
            return {"judge": m, "order": "new first" if flip else "old first", "error": str(e)[:300]}
        ni = "1" if flip else "2"
        pick = lambda x: "tie" if x == "tie" else ("new" if x == ni else "old")
        d = v.model_dump()
        return {"judge": m, "order": "new first" if flip else "old first", "overall": pick(v.overall),
                "watch_to_end": pick(v.watch_to_end), "confidence": v.confidence,
                "criteria": {k: pick(d[k]) for k in ("entertaining", "clarity_for_the_ear", "takeaway", "originality",
                                                     "trust", "value_per_minute")},
                "retention_new": v.retention_1 if flip else v.retention_2,
                "retention_old": v.retention_2 if flip else v.retention_1,
                "weakest_new": v.weakest_moment_1 if flip else v.weakest_moment_2,
                "weakest_old": v.weakest_moment_2 if flip else v.weakest_moment_1,
                "reasoning": v.reasoning}

    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(run, jobs))
    out = HERE / "ab_runs" / f"{a.tag}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"tag": a.tag, "new_words": len(new.split()), "old_words": len(old.split()),
                               "verdicts": res}, indent=1))
    ok = [r for r in res if "error" not in r]
    print(f"{a.tag}: new {sum(r['overall']=='new' for r in ok)} : old {sum(r['overall']=='old' for r in ok)} "
          f"(watch-to-end new {sum(r['watch_to_end']=='new' for r in ok)}) of {len(ok)}; spent ${spent():.3f}")
    for r in res:
        if "error" in r:
            print(" ERROR", r["judge"], r["order"], r["error"]); continue
        print(f" {r['judge']:32s} {r['order']:10s} overall={r['overall']:4s} watch={r['watch_to_end']:4s} "
              f"{r['confidence']:6s} ret {r['retention_new']:.0f}/{r['retention_old']:.0f} {r['criteria']}")


if __name__ == "__main__":
    main()
