"""`python -m studio <command>`: the platform's commands, all on the one orchestrator (docs/RUN.md).

    run     the target pipeline (angle -> story -> ... -> package): python -m studio run <topic|run-dir> ...
    make    topic -> writers' room -> back end -> thumbnails -> review: python -m studio make <topic> --bible B --out D
    doctor  what is ready, what is missing (same as python -m studio.doctor)
"""

import sys

USAGE = ("usage: python -m studio run <topic|run-dir> [--from STAGE] [--to STAGE] [--overrides FILE] [--status]\n"
         "       python -m studio make <topic> --bible FILE --out DIR [--plan-only] [--from STAGE]\n"
         "       python -m studio doctor [--live]")


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(USAGE)
        return 0 if len(sys.argv) >= 2 else 2
    cmd, rest = sys.argv[1], sys.argv[2:]
    if cmd == "run":
        from .run.cli import main as run_main
        return run_main(rest)
    if cmd == "make":
        from .make import main as make_main
        return make_main(rest)
    if cmd == "doctor":
        import runpy
        sys.argv = ["studio.doctor", *rest]
        runpy.run_module("studio.doctor", run_name="__main__")
        return 0
    print(f"unknown command {cmd!r}; try: run, make, doctor")
    return 2


if __name__ == "__main__":
    sys.exit(main())
