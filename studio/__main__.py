"""`python -m studio <command>`: the platform's commands. Today: `run` (see docs/RUN.md)."""

import sys


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print("usage: python -m studio run <topic|run-dir> [--from STAGE] [--to STAGE] [--overrides FILE] [--status]")
        return 0 if len(sys.argv) >= 2 else 2
    cmd, rest = sys.argv[1], sys.argv[2:]
    if cmd == "run":
        from .run.cli import main as run_main
        return run_main(rest)
    print(f"unknown command {cmd!r}; try: run")
    return 2


if __name__ == "__main__":
    sys.exit(main())
