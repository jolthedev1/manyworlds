"""`studio run`: make a video from a topic, or resume one, through the stage DAG. See docs/RUN.md.

    python -m studio run "how cash payers fund card rewards"          # a new run (or resume the run of this topic)
    python -m studio run runs/how_cash_payers_fund_card_rewards       # resume a run directory
    python -m studio run <run> --from render                          # rerun render and everything after it
    python -m studio run <topic> --overrides ep02.json                # provide outputs / configure stages
    python -m studio run <run> --to tts                               # stop after a stage (status READY)
    python -m studio run <run> --status                               # print the last status, run nothing

Exit codes: 0 LOCKED/READY, 2 BLOCKED (also: another orchestrator holds the run), 3 NEEDS_REPAIR,
4 BUDGET_EXHAUSTED.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def parse(argv: list[str]) -> argparse.Namespace:
    from .pipeline import STAGES
    ap = argparse.ArgumentParser(prog="studio run", description=__doc__.split("\n\n")[0])
    ap.add_argument("target", help="a topic (new run, or resume the run of that topic) or a run directory")
    ap.add_argument("--from", dest="from_stage", choices=STAGES, help="rerun this stage and everything downstream")
    ap.add_argument("--to", dest="to_stage", choices=STAGES, help="stop after this stage")
    ap.add_argument("--overrides", type=Path, help="JSON: stages.<name>.{provide|config}, budget, max_iterations")
    ap.add_argument("--run-id", help="name of the run directory for a new topic (default: the topic's slug)")
    ap.add_argument("--max-iterations", type=int, help="send-back rounds before NEEDS_REPAIR (default 2)")
    ap.add_argument("--budget", type=float, help="the run's spend cap in USD (default 6); it narrows an approval, "
                                                 "it never grants one")
    ap.add_argument("--approve-spend", type=float, metavar="USD",
                    help="approve paid calls (models, voice, images, GPUs) for this run, up to USD. Without it (or "
                         "STUDIO_SPEND_APPROVED_USD) every paid call is refused and the run stops before spending")
    ap.add_argument("--status", action="store_true", help="print the run's last status and exit")
    ap.add_argument("--skip-factcheck", metavar="REASON",
                    help="DEV RUNS ONLY: do not run the fact gate; the status and the package are marked UNCHECKED "
                         "with this reason")
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    from .contracts import BLOCKED, EXIT
    from .orchestrator import Orchestrator, RunResult, banner
    from .pipeline import target_dag
    from .store import RunLocked, RunStore
    a = parse(list(sys.argv[1:] if argv is None else argv))
    if a.approve_spend is not None:
        import os

        from ..spend import ENV
        os.environ[ENV] = str(a.approve_spend)
    ov = json.loads(a.overrides.read_text()) if a.overrides else None
    p = Path(a.target)
    if (p / "run.json").exists():
        store = RunStore.open(p)
    else:
        if a.status:
            print(f"no run at {p}")
            return 2
        store = RunStore.create(a.target, run_id=a.run_id, overrides=None)
    if a.status:  # read-only: works while another orchestrator runs
        st = store.status() or {}
        print((store.dir / "STATUS.md").read_text() if (store.dir / "STATUS.md").exists() else "no status yet")
        return EXIT.get(st.get("status", ""), 1)
    try:
        with store.lock():  # before touching run.json: a second orchestrator must change nothing
            if ov is not None:
                meta = store.meta()
                meta["overrides"] = ov
                store.write_meta(meta)
            ov = store.meta().get("overrides") or {}
            if a.max_iterations is not None:
                ov["max_iterations"] = a.max_iterations
            if a.budget is not None:
                ov.setdefault("budget", {})["total"] = a.budget
            if a.skip_factcheck:
                ov.setdefault("stages", {}).setdefault("factcheck", {})["skip"] = a.skip_factcheck
            print(f"[run] {store.dir}")
            from ..spend import approved_usd
            ok = approved_usd()
            print(f"[run] spend approved: ${ok:.2f}" if ok > 0 else
                  "[run] spend approved: none (paid calls are refused; cached and free work still runs)")
            orch = Orchestrator(target_dag(), store, ov)
            res: RunResult = orch.run(targets=[a.to_stage] if a.to_stage else None, from_stage=a.from_stage)
    except RunLocked as e:
        print(f"[run] not started: {e}")
        return EXIT[BLOCKED]
    print(banner(res))
    print(f"[run] status: {store.dir / 'STATUS.md'}")
    return res.exit_code


if __name__ == "__main__":
    sys.exit(main())
