"""python -m studio.flywheel <command>

    harvest                    mine every judge verdict on disk into fixtures/evals/script_gold/
    mine                       each rule: how often judges voiced it, its agreement with them, its exit-line lift
    rank [--save]              old checks vs the free ranker: train and held-out agreement, n, 95% intervals
                               (--save refits the frozen model, script_gold/ranker.json, on every pair)
    notes FILE                 the revision notes notes_for() gives a script
    triage --baseline F --candidate F [--candidate F ...] [--champion F] [--json]
                               score prompt-variant outputs offline (studio.flywheel.experiment)
    replay-check RUN_DIR       show that cassette replay ignores the prompt (why triage scores outputs)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def cmd_harvest(a) -> int:
    from .harvest import harvest
    h = harvest()
    from .harvest import summary
    print(json.dumps(summary(h.pairs), indent=1))
    for s in h.skipped:
        print("skipped:", s)
    return 0


def cmd_mine(a) -> int:
    from . import data as D
    from . import mine as M
    for name, items in (("judged pairs", D.judged()), ("built pairs", D.built()), ("all pairs", D.judged() + D.built())):
        st = M.table(items)
        print(f"\n## {name} ({len(items)})\n")
        print(M.table_md(st, {s.id for s in st if s.keep()}))
    return 0


def rank_report() -> dict:
    from . import data as D
    from . import ranker as R
    J, B = D.judged(), D.built()
    rep = R.report(J, B)
    rep["checks"] = {"judged": R.checks_baseline(J), "built": R.checks_baseline(B)}
    rep["shorter_wins"] = {n: round(sum(len(i.good.split()) < len(i.bad.split()) for i in it) / max(1, len(it)), 4)
                           for n, it in (("judged", J), ("built", B))}
    return rep


def cmd_rank(a) -> int:
    from . import data as D
    from . import ranker as R
    rep = rank_report()
    if a.json:
        print(json.dumps(rep, indent=1))
    else:
        print(f"{rep['pairs']['judged']} judged pairs + {rep['pairs']['built']} built pairs, {rep['groups']} groups "
              f"(leave-one-group-out: {rep['folds']} folds). Ties predicted count half.\n")
        print("| set | old checks (strict) | shorter wins | ranker train | ranker held-out | held-out 95% CI |")
        print("|---|---|---|---|---|---|")
        for s in ("judged", "built"):
            c = rep["checks"][s]
            print(f"| {s} (n={rep[s]['n']}) | {c['strict']:.1%} | {rep['shorter_wins'][s]:.1%} | {rep[s]['train']:.1%} | "
                  f"{rep[s]['test']:.1%} | {rep[s]['test_ci'][0]:.0%}-{rep[s]['test_ci'][1]:.0%} |")
        print("\nrules kept (fit on all pairs):", ", ".join(rep["kept_full"]))
        print("rule kept in k of", rep["folds"], "folds:", {k: v for k, v in rep["rule_stability"].items() if v})
    if a.save:
        R.save(R.fit(D.judged() + D.built()))
        print("saved", R.MODEL)
    return 0


def cmd_notes(a) -> int:
    from . import notes_for
    from .experiment import read_candidate
    for n in notes_for(read_candidate(Path(a.file)), limit=a.limit):
        print("-", n)
    return 0


def cmd_triage(a) -> int:
    from .experiment import read_candidate, triage, triage_md
    def name(c: str) -> str:
        p = Path(c)
        return p.name if p.is_dir() else p.stem if p.stem not in ("final", "directed_script") else f"{p.parent.name}/{p.stem}"
    cands = {name(c): read_candidate(Path(c)) for c in a.candidate}
    rows = triage(cands, read_candidate(Path(a.baseline)), read_candidate(Path(a.champion)) if a.champion else None)
    if a.json:
        print(json.dumps([r.to_json() for r in rows], indent=1))
    else:
        print(triage_md(rows, Path(a.baseline).stem))
        for r in rows:
            if r.notes:
                print(f"\n{r.name}:")
                for n in r.notes:
                    print("  -", n[:240])
    return 0


def cmd_replay(a) -> int:
    from .experiment import replay_is_prompt_blind, stage_inputs
    print(json.dumps(replay_is_prompt_blind(Path(a.run_dir), a.agent), indent=1))
    for st in ("draft", "revise", "polish", "judge"):
        print(json.dumps(stage_inputs(Path(a.run_dir), st)))
    return 0


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="studio.flywheel", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("harvest")
    sub.add_parser("mine")
    r = sub.add_parser("rank")
    r.add_argument("--save", action="store_true")
    r.add_argument("--json", action="store_true")
    n = sub.add_parser("notes")
    n.add_argument("file")
    n.add_argument("--limit", type=int, default=8)
    t = sub.add_parser("triage")
    t.add_argument("--baseline", required=True)
    t.add_argument("--candidate", action="append", required=True)
    t.add_argument("--champion")
    t.add_argument("--json", action="store_true")
    p = sub.add_parser("replay-check")
    p.add_argument("run_dir")
    p.add_argument("--agent")
    a = ap.parse_args(argv)
    fn = {"harvest": cmd_harvest, "mine": cmd_mine, "rank": cmd_rank, "notes": cmd_notes, "triage": cmd_triage,
          "replay-check": cmd_replay}[a.cmd]
    sys.exit(fn(a))


if __name__ == "__main__":
    main()
