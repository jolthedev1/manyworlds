"""python -m studio.factcheck --out DIR [--script S.txt --display D.txt --facts facts.json|facts.md]

Reads the script (default: <out>/script_final.txt and script_final_display.txt from stage 2, else
<out>/final.txt and final_display.txt), writes the fixed final.txt / final_display.txt, factcheck.md,
script_fixes.md, claims.json, lock.json and network.json to --out. Exit code 2 when lock is blocked.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from .gate import FactGate, GateConfig, GateReport, facts_from_markdown


def inputs(out: Path, script: Path | None = None, display: Path | None = None, facts: Path | None = None):
    s = script or next((p for p in (out / "script_final.txt", out / "final.txt") if p.exists()), None)
    if s is None:
        sys.exit(f"no script in {out}: pass --script")
    d = display or s.with_name(s.stem + "_display.txt")
    f = facts or next((p for p in (out / "facts.json", out / "facts.md") if p.exists()), None)
    ftext, fjson = "", []
    if f and f.suffix == ".json":
        raw = json.loads(f.read_text())
        fjson = raw.get("facts", [])
        from ..script_engine.author import FactBase, facts_md
        ftext = facts_md(FactBase.model_validate(raw))
    elif f:
        ftext = f.read_text()
        fjson = facts_from_markdown(ftext)
    return s.read_text(), d.read_text() if d.exists() else s.read_text(), ftext, fjson


def run_gate(out: Path, ledger, roles, llm, search, *, script=None, display=None, facts=None,
             cfg: GateConfig | None = None) -> GateReport:
    sp, dp, ftext, fjson = inputs(out, script, display, facts)
    return FactGate(llm, search, roles, ledger, out, cfg).run(sp, dp, ftext, fjson)


def main(argv=None) -> None:
    from ..script_engine.__main__ import EXIT, guarded, setup
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    ap = argparse.ArgumentParser(prog="studio.factcheck")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--script", type=Path)
    ap.add_argument("--display", type=Path)
    ap.add_argument("--facts", type=Path)
    ap.add_argument("--budget", type=float, default=None)
    ap.add_argument("--caps", default="")
    ap.add_argument("--models", type=Path)
    ap.add_argument("--no-weak", action="store_true", help="fix contradicted claims only")
    ap.add_argument("--no-preflight", action="store_true", help="skip the OpenRouter credit check (logged)")
    a = ap.parse_args(argv)
    ledger, roles, llm, search = setup(a)

    def go():
        rep = run_gate(a.out, ledger, roles, llm, search, script=a.script, display=a.display, facts=a.facts,
                       cfg=GateConfig(apply_weak=not a.no_weak))
        print(f"fact gate: {rep.status}; {rep.counts}; ${ledger.spent('factcheck'):.2f}")
        return rep.status, rep.blockers + rep.incomplete, "factcheck", {}
    st = guarded(a, ledger, "factcheck", go)
    sys.exit(EXIT.get(st["status"], 0))


if __name__ == "__main__":
    main()
