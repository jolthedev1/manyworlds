"""Blind A/B for ep02 script_lab: candidate vs baseline, judges from four model families (none Anthropic,
the writer's family), each judging BOTH orders. Labels are hidden ("script 1"/"script 2").

    PYTHONPATH=. python examples/ep02_aairpass/script_lab/ab.py NEW.txt OLD.txt --tag d1_vs_generic

Criteria asked for by the owner: would you still be listening at 30 s, 2 min and 5 min; ear; value per minute;
plus overall and watch-to-end. Every call's cost goes to costs.jsonl beside this file; refuses to start near the cap.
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
JUDGES = ["openai/gpt-5.5", "google/gemini-3.1-pro-preview", "x-ai/grok-4.7", "qwen/qwen3.8-max-0902"]
Pick = Literal["1", "2", "tie"]
TOPIC = "American Airlines' lifetime unlimited first-class pass (the AAirpass), sold from 1981, and how it was taken back"


class Verdict(BaseModel):
    reasoning: str = Field(description="6-10 sentences: what works and what loses you in each, quoting specific lines")
    keep_30s_1: float = Field(ge=0, le=100, description="percent of viewers still listening to script 1 at 30 seconds")
    keep_30s_2: float = Field(ge=0, le=100)
    keep_2min_1: float = Field(ge=0, le=100, description="percent still listening to script 1 at 2 minutes")
    keep_2min_2: float = Field(ge=0, le=100)
    keep_5min_1: float = Field(ge=0, le=100, description="percent still listening to script 1 at 5 minutes")
    keep_5min_2: float = Field(ge=0, le=100)
    hook_30s: Pick = Field(description="which first 30 seconds makes you more likely to keep listening")
    clarity_for_the_ear: Pick = Field(description="which is easier to follow heard once, aloud, with no rewind")
    value_per_minute: Pick = Field(description="value delivered per minute of the viewer's time, normalising for length")
    entertaining: Pick
    takeaway: Pick = Field(description="which leaves the viewer understanding something about how the business works")
    trust: Pick
    watch_to_end: Literal["1", "2"] = Field(description="which one would YOU personally watch to the end")
    overall: Literal["1", "2"]
    confidence: Literal["low", "medium", "high"]
    first_click_away_1: str = Field(description="the first line where you would be most tempted to click away from script 1, and why")
    first_click_away_2: str


class JsonlCosts:
    def log(self, **kw):
        with COSTS.open("a") as f:
            f.write(json.dumps({k: kw.get(k) for k in ("agent", "model", "usd", "input_tokens", "output_tokens")}) + "\n")


def spent() -> float:
    if not COSTS.exists():
        return 0.0
    return sum(json.loads(l)["usd"] or 0 for l in COSTS.read_text().splitlines() if l.strip())


SYSTEM = ("You are a senior YouTube editor who has studied thousands of retention curves on documentary and "
          "business channels (Modern MBA, WSJ The Economics Of, Wendover), and also a demanding viewer who leaves "
          "the moment a video stops earning attention. You compare two narration scripts for a faceless documentary "
          "video on the same material. You HEAR them read aloud by a narrator at about 155 words a minute, once, "
          "with no rewinding; you don't read them. Judge value per minute: do not reward length, and do not reward "
          "a script for being shorter either.")


def pct(xs):
    """Some judges answer 0-1 despite the 0-100 schema; normalise so averages are comparable."""
    return [x * 100 if all(v <= 1 for v in xs) else x for v in [None] for x in xs]


def ask(llm, model, one, two, tag, k):
    w1, w2 = len(one.split()), len(two.split())
    prompt = (f"Topic: {TOPIC}\n\nSCRIPT 1 ({w1} words, about {w1/155:.1f} min)\n{one}\n\n"
              f"SCRIPT 2 ({w2} words, about {w2/155:.1f} min)\n{two}\n\n"
              "For each script, estimate the share of viewers still listening at 30 seconds, 2 minutes and 5 minutes. "
              "Then judge: which first 30 seconds hooks harder; which is clearer for the ear; which gives more value "
              "per minute; which is more entertaining; which leaves a better takeaway about how the business works; "
              "which you trust more; which you would personally watch to the end. Then pick the one more viewers "
              "would watch to the end, enjoy, and come away from with something worth having.")
    return llm.structured(system=SYSTEM, prompt=prompt, schema=Verdict, agent=f"ab.{tag}.{k}", model=model,
                          effort="medium")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("new"); ap.add_argument("old"); ap.add_argument("--tag", required=True)
    ap.add_argument("--judges", default=",".join(JUDGES))
    a = ap.parse_args()
    if spent() >= CAP_USD - 0.35:
        sys.exit(f"cap: ${spent():.2f} of ${CAP_USD:.2f} spent")
    new, old = Path(a.new).read_text().strip(), Path(a.old).read_text().strip()
    llm = OpenRouterLLM(costs=JsonlCosts())
    jobs = [(m, flip) for m in a.judges.split(",") for flip in (False, True)]  # flip=True: new is script 1

    def run(job):
        m, flip = job
        one, two = (new, old) if flip else (old, new)
        try:
            v = ask(llm, m, one, two, a.tag, f"{m.split('/')[0]}.{'newfirst' if flip else 'oldfirst'}")
        except Exception as e:  # report, don't hide
            return {"judge": m, "order": "new first" if flip else "old first", "error": str(e)[:300]}
        ni = "1" if flip else "2"
        oi = "2" if flip else "1"
        pick = lambda x: "tie" if x == "tie" else ("new" if x == ni else "old")
        d = v.model_dump()
        return {"judge": m, "order": "new first" if flip else "old first", "overall": pick(v.overall),
                "watch_to_end": pick(v.watch_to_end), "confidence": v.confidence,
                "criteria": {k: pick(d[k]) for k in ("hook_30s", "clarity_for_the_ear", "value_per_minute",
                                                     "entertaining", "takeaway", "trust")},
                "keep_new": pct([d[f"keep_{t}_{ni}"] for t in ("30s", "2min", "5min")]),
                "keep_old": pct([d[f"keep_{t}_{oi}"] for t in ("30s", "2min", "5min")]),
                "click_away_new": d[f"first_click_away_{ni}"], "click_away_old": d[f"first_click_away_{oi}"],
                "reasoning": v.reasoning}

    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(run, jobs))
    out = HERE / "ab_runs" / f"{a.tag}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"tag": a.tag, "new": a.new, "old": a.old, "new_words": len(new.split()),
                               "old_words": len(old.split()), "verdicts": res}, indent=1))
    ok = [r for r in res if "error" not in r]
    n = max(len(ok), 1)
    avg = lambda key: [round(sum(r[key][i] for r in ok) / n) for i in range(3)]
    print(f"{a.tag}: new {sum(r['overall']=='new' for r in ok)} : old {sum(r['overall']=='old' for r in ok)} "
          f"(watch-to-end new {sum(r['watch_to_end']=='new' for r in ok)}) of {len(ok)}; "
          f"keep 30s/2m/5m new {avg('keep_new')} old {avg('keep_old')}; spent ${spent():.3f}")
    for c in ("hook_30s", "clarity_for_the_ear", "value_per_minute", "entertaining", "takeaway", "trust"):
        print(f"  {c:20s} new {sum(r['criteria'][c]=='new' for r in ok)} old {sum(r['criteria'][c]=='old' for r in ok)} "
              f"tie {sum(r['criteria'][c]=='tie' for r in ok)}")
    for r in res:
        if "error" in r:
            print(" ERROR", r["judge"], r["order"], r["error"]); continue
        print(f" {r['judge']:30s} {r['order']:10s} overall={r['overall']:4s} watch={r['watch_to_end']:4s} "
              f"{r['confidence']:6s} keep new {r['keep_new']} old {r['keep_old']}")


if __name__ == "__main__":
    main()
