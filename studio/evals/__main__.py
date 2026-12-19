"""python -m studio.evals: run the suites, compare with the baselines, keep the trend. See docs/EVALS.md."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import ALL_SUITES, NEEDS_REASON, SLOW_SUITES, SUITES
from .core import (BASELINES, HISTORY, Case, append_history, baseline_diff, baseline_doc, compare, git_rev,
                   load_baseline, read_history, render_rows, to_json, write_baseline)


def run_suite(name: str, a) -> list[Case]:
    cases = set(a.case) if a.case else None
    if name == "script":
        from .script import run
        return run(candidate=a.candidate, cases=cases)
    if name == "plan":
        from .plan import run
        return run(plan=a.plan, shotplan=a.shotplan, video=a.video, cases=cases)
    if name == "diagram":
        from .diagram import run
        return run(spec=a.spec, story=a.story, cases=cases)
    if name == "sourcing":
        from .sourcing import run
        return run(recording=a.recording, cases=cases)
    if name == "ideation": return __import__("studio.evals.ideation", fromlist=["run"]).run(cases=cases)  # noqa: E701
    if name == "frames":
        from .frames import run
        return run(cases=cases, keep=getattr(a, "keep_frames", None))
    raise SystemExit(f"unknown suite {name!r} (have {', '.join(ALL_SUITES)})")


def run_tier1(a):
    """The judged cases, through a ReplayJudge. Without --live nothing can be paid: misses are reported."""
    from .tier1 import EST_USD, EvalBudgetExceeded, ReplayJudge, absolute_failures, case_script_gate, case_vision
    if a.max_usd is None:
        raise SystemExit("tier 1 needs an explicit --max-usd (use 0 to replay recorded verdicts only)")
    cases, notes, spent = [], [], 0.0
    if a.candidate:
        inner = None
        if a.live:
            from ..script_engine.runtime import StageLedger
            from ..story.client import StoryLLM
            inner = StoryLLM(StageLedger(Path(a.ledger or "data/evals/story_ledger.jsonl")))
        j = ReplayJudge(inner, max_usd=a.max_usd, suite="judges", est_usd=EST_USD["script"])
        text = Path(a.candidate).read_text()
        if a.candidate.suffix == ".json":
            from .script import load_script
            text = "\n\n".join(" ".join(x.vo for x in p) for p in load_script(a.candidate, "candidate", "candidate")[0].paragraphs())
        try:
            cases.append(case_script_gate(j, text, family=a.candidate_family))
        except EvalBudgetExceeded as e:   # includes ReplayMiss
            notes.append(f"script_gate not judged: {e}")
        spent += j.spent
        notes.append(f"script_gate: {j.replayed} replayed, {j.paid} paid, ${j.spent:.3f}")
    if a.video:
        inner = None
        if a.live:
            from ..llm import make_llm
            inner = make_llm()
        j = ReplayJudge(inner, max_usd=max(0.0, a.max_usd - spent), suite="judges", est_usd=EST_USD["vision"])
        try:
            c = case_vision(j, a.video)
            cases.append(c)
            if c.values()["reviewed"] == 0:
                notes.append("vision_slice not judged: no beat had a recorded verdict or budget for one")
        except EvalBudgetExceeded as e:
            notes.append(f"vision_slice not judged: {e}")
        spent += j.spent
        notes.append(f"vision_slice: {j.replayed} replayed, {j.paid} paid, ${j.spent:.3f}")
    if not a.candidate and not a.video:
        raise SystemExit("tier 1 has nothing to judge: give --candidate SCRIPT and/or --video SLICE.mp4")
    return cases, notes, spent, absolute_failures(cases), any("not judged" in n for n in notes)


def cmd_run(a) -> int:
    suites = ["judges"] if a.tier == 1 else (a.suite or list(SUITES))
    root = Path(a.baselines) if a.baselines else BASELINES
    hist = Path(a.history) if a.history else HISTORY
    failed = incomplete = False
    report = {}
    for name in suites:
        t0 = time.time()
        usd, absolute, notes = 0.0, [], []
        if name == "judges":
            cases, notes, usd, absolute, unjudged = run_tier1(a)
            incomplete |= unjudged
        else:
            cases = run_suite(name, a)
        secs = time.time() - t0
        old = load_baseline(name, root)
        rows = compare(cases, old)
        print(render_rows(name, rows, secs, verbose=a.verbose))
        for n in notes:
            print(f"  note: {n}")
        for x in absolute:
            print(f"  FAIL (absolute rule) {x}")
        if a.update_baseline:
            new = baseline_doc(name, cases, old, only=set(a.case) if a.case else None)
            if name in NEEDS_REASON:
                new["log"] = [*(old or {}).get("log", []), {"t": time.strftime("%Y-%m-%d"), "rev": git_rev(),
                                                             "cases": sorted(c.id for c in cases), "reason": a.reason}]
            diff = baseline_diff(old, new)
            print(f"  baseline {root / (name + '.json')}: " + (f"{len(diff)} change(s)" if diff else "unchanged"))
            for line in diff:
                print(line)
            write_baseline(name, new, root)
            rows = compare(cases, new)   # the history records the run against the baseline it now has
        elif any(r.failed for r in rows) or absolute:
            failed = True
        if not a.no_history:
            append_history(name, 1 if name == "judges" else 0, cases, rows, secs, hist, usd)
        report[name] = {"seconds": round(secs, 2), "usd": usd, "rows": [to_json(r) for r in rows],
                        "info": {c.id: c.info for c in cases}}
    if a.json:
        Path(a.json).write_text(json.dumps(report, indent=1, default=str))
    return 1 if failed else 3 if incomplete else 0


def cmd_report(a) -> int:
    """Metrics of the last N runs against the baseline, one table per suite."""
    hist = Path(a.history) if a.history else HISTORY
    root = Path(a.baselines) if a.baselines else BASELINES
    for name in a.suite or [*SUITES, "judges"]:
        runs = read_history(hist, name)[-a.last:]
        base = load_baseline(name, root)
        if not runs and not base:
            continue
        print(f"== {name}: {len(runs)} run(s) shown" + ("" if base else " (no baseline)"))
        if runs:
            print("   runs: " + "  ".join(f"[{i + 1}] {r['t'][5:16]} {r.get('rev', '')} "
                                       f"{'pass' if r.get('passed') else 'FAIL'}" for i, r in enumerate(runs)))
        keys = []
        for c, ms in (base or {}).get("cases", {}).items():
            keys += [(c, m) for m in ms]
        for r in runs:
            for c, ms in r["metrics"].items():
                keys += [(c, m) for m in ms if (c, m) not in keys]
        for c, m in keys:
            b = ((base or {}).get("cases", {}).get(c, {}).get(m) or {})
            vals = [r["metrics"].get(c, {}).get(m) for r in runs]
            if a.changed and all(v == b.get("value") for v in vals):
                continue
            cells = " ".join(f"{v:>8g}" if isinstance(v, (int, float)) else f"{'-':>8}" for v in vals)
            bv = b.get("value")
            print(f"   {c + '.' + m:<52} base {bv if bv is not None else '-':>8}  {cells}")
    return 0


def cmd_freeze(a) -> int:
    from . import freeze as F
    if a.what == "script":
        paths = F.freeze_script()
    elif a.what == "plan":
        paths = F.freeze_planner()
        if a.slice_video and a.slice_plan:
            paths += F.freeze_slice(a.slice_video, a.slice_plan, a.slice_public, a.slice_reference)
    elif a.what == "diagram":
        paths = F.freeze_diagram()
    elif a.what == "sourcing":
        paths = F.freeze_sourcing(a.hand_manifest, a.http_cache)
    elif a.what == "frames":
        from .frames import freeze_frames
        src = dict(x.split("=", 1) for x in a.source or [])
        if not src:
            raise SystemExit("freeze frames needs --source FILM=PLAN.json (salad, ep01, ep02; any subset)")
        paths = freeze_frames({k: Path(v) for k, v in src.items()}, a.reason or "")
    else:
        raise SystemExit(f"unknown fixture set {a.what!r}")
    for p in paths:
        print(p)
    print("frozen inputs changed: re-run with --update-baseline and commit both with the reason")
    return 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    cmd = argv.pop(0) if argv and argv[0] in ("run", "report", "freeze") else "run"
    ap = argparse.ArgumentParser(prog=f"python -m studio.evals {cmd}", description=__doc__)
    ap.add_argument("--history", help=f"trend file (default {HISTORY}, or STUDIO_EVALS_HISTORY)")
    ap.add_argument("--baselines", help=f"baseline dir (default {BASELINES})")
    if cmd == "report":
        ap.add_argument("--suite", action="append", choices=[*ALL_SUITES, "judges"])
        ap.add_argument("--last", type=int, default=5)
        ap.add_argument("--changed", action="store_true", help="only metrics that moved off the baseline")
        return cmd_report(ap.parse_args(argv))
    if cmd == "freeze":
        ap.add_argument("what", choices=ALL_SUITES)
        ap.add_argument("--source", action="append", help="frames: FILM=render_plan.json to cut the shots from")
        ap.add_argument("--reason", help="frames: why the frozen shots change (required; kept in meta.json)")
        ap.add_argument("--slice-video", type=Path, help="plan: the v9.1 render of 3:20-4:50")
        ap.add_argument("--slice-plan", type=Path, help="plan: its render plan (full or already sliced)")
        ap.add_argument("--slice-public", type=Path, help="plan: its public dir (clip sidecars)")
        ap.add_argument("--slice-reference", type=Path, help="plan: the full-picture slice QC json, kept as meta")
        ap.add_argument("--hand-manifest", type=Path, help="sourcing: the hand-picked manifest.json")
        ap.add_argument("--http-cache", type=Path, help="sourcing: the HTTP cache to record from")
        return cmd_freeze(ap.parse_args(argv))
    ap.add_argument("--suite", action="append", choices=ALL_SUITES, help="repeatable; default: all tier-0 suites "
                    f"(the slow ones, {', '.join(SLOW_SUITES)}, only when named)")
    ap.add_argument("--case", action="append", help="only this case id (repeatable)")
    ap.add_argument("--tier", type=int, choices=(0, 1), default=0)
    ap.add_argument("--update-baseline", action="store_true", help="write the current numbers as the baseline "
                    "(prints the diff); never fails")
    ap.add_argument("--verbose", "-v", action="store_true", help="every metric, not only the ones that moved")
    ap.add_argument("--json", type=Path, help="write the full result here")
    ap.add_argument("--no-history", action="store_true")
    ap.add_argument("--reason", help="--update-baseline of a suite that keeps a log (frames): why the numbers move")
    ap.add_argument("--keep-frames", type=Path, help="frames: keep the geometry sidecars in this dir")
    # candidates: score something new against the frozen baseline
    ap.add_argument("--candidate", type=Path, help="script: a directed script json or plain text (tier 1: the "
                    "script to judge against the champion)")
    ap.add_argument("--plan", type=Path, help="plan: a render plan to score in place of the frozen slice")
    ap.add_argument("--shotplan", type=Path, help="plan: a ShotPlan to score in place of a fresh planner run")
    ap.add_argument("--video", type=Path, help="plan: a render of 3:20-4:50 to pixel-check (tier 1: to vision-check)")
    ap.add_argument("--spec", type=Path, help="diagram: a Forever Scale spec in place of the hand-built one")
    ap.add_argument("--story", type=Path, help="diagram: a Forever Scale story in place of the frozen one")
    ap.add_argument("--recording", type=Path, help="sourcing: another recording")
    # tier 1
    ap.add_argument("--max-usd", type=float, help="tier 1: the most this run may spend (required; 0 = replay only)")
    ap.add_argument("--live", action="store_true", help="tier 1: allow paid calls for verdicts not yet recorded")
    ap.add_argument("--candidate-family", default="", help="tier 1: the candidate writer's model family (judges of "
                    "that family are excluded)")
    ap.add_argument("--ledger", help="tier 1 live: the story client's spend ledger")
    a = ap.parse_args(argv)
    if a.update_baseline and not (a.reason or "").strip() and set(a.suite or []) & NEEDS_REASON:
        ap.error(f"--update-baseline of {', '.join(sorted(set(a.suite) & NEEDS_REASON))} needs --reason: say why "
                 "the frozen counts may move (it is kept in the baseline's log)")
    if a.tier == 1 and a.update_baseline is False and a.max_usd is None:
        ap.error("--tier 1 needs --max-usd")
    return cmd_run(a)


if __name__ == "__main__":
    sys.exit(main())
