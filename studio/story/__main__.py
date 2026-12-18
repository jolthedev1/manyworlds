"""CLI for Story Engine v4. See docs/STORY_ENGINE.md."""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
import traceback
from pathlib import Path


def _ledger(out: Path, mode, budget: float | None, caps_arg: str = ""):
    from ..script_engine.runtime import StageLedger
    total = budget if budget is not None else mode.total
    caps = {k: round(v * total / mode.total, 4) for k, v in mode.caps.items()}
    for kv in filter(None, (caps_arg or "").split(",")):
        k, v = kv.split("=")
        caps[k.strip()] = float(v)
    return StageLedger(out / "costs.jsonl", caps, total)


def cmd_run(a) -> int:
    from ..script_engine.runtime import BUDGET_EXHAUSTED, PipelineStop, preflight, write_status
    from . import facts as F
    from .client import make_client
    from .models import MODES, StoryRoles
    from .pipeline import StoryEngine, StoryInputs, champion_for
    mode = MODES[a.mode]
    if a.splice is not None:
        import dataclasses
        mode = dataclasses.replace(mode, splice_per_writer=a.splice)
    a.out.mkdir(parents=True, exist_ok=True)
    ledger = _ledger(a.out, mode, a.budget, a.caps)
    roles = StoryRoles.for_mode(a.mode, json.loads(a.models.read_text()) if a.models else None)
    try:
        pf = preflight(a.out, ledger, skip=a.no_preflight, stage="story")
    except PipelineStop as e:
        if e.status == BUDGET_EXHAUSTED and a.mode == "full" and a.auto_lean:
            print(f"credit short for full mode ({e.reasons[0]}); running LEAN mode instead")
            a.mode, mode = "lean", MODES["lean"]
            ledger = _ledger(a.out, mode, None if a.budget is None else min(a.budget, mode.total))
            roles = StoryRoles.for_mode("lean", json.loads(a.models.read_text()) if a.models else None)
            try:
                pf = preflight(a.out, ledger, skip=a.no_preflight, stage="story")
            except PipelineStop as e2:
                write_status(a.out, e2.status, e2.reasons, e2.stage, {"spend": ledger.summary()})
                return 4
        else:
            write_status(a.out, e.status, e.reasons, e.stage, {"spend": ledger.summary()})
            return 4
    fs = F.load(a.facts, a.verified, a.fixes)
    champ_path = champion_for(a.story_id, a.champion)
    inputs = StoryInputs(story_id=a.story_id, title=a.title, facts=fs, protagonist=a.protagonist or "",
                         thumbnail=a.thumbnail or "", promise=a.promise or "",
                         brief=a.brief.read_text() if a.brief else "", series=a.series or "",
                         words=tuple(int(x) for x in a.words.split("-")),
                         champion=champ_path.read_text() if champ_path and champ_path.exists() else "")
    client = make_client(ledger, a.out, roles)
    eng = StoryEngine(client, inputs, a.out, mode=mode, roles=roles, ledger=ledger, qualify_force=a.requalify,
                      gold_subset=not a.full_gold, skip_factgate=a.no_factgate, polish=a.polish,
                      judge_script=a.judge_script, rework=a.rework)
    r = eng.run()
    extra = {"mode": a.mode, "preflight": {k: v for k, v in (pf or {}).items() if "credit" not in k and "remaining" not in k}, "spend": ledger.summary(), **{k: v for k, v in r.extra.items() if k != "fact_gate"}}
    write_status(a.out, r.status, r.reasons, r.stage, extra)
    return {"LOCKED": 0, "BLOCKED": 2, "NEEDS_REPAIR": 3, "BUDGET_EXHAUSTED": 4}.get(r.status, 1)


def cmd_qualify(a) -> int:
    from . import judging as J
    from .client import make_client
    from .models import MODES, StoryRoles
    from .pipeline import gold_subset
    mode = MODES["full"]
    a.out.mkdir(parents=True, exist_ok=True)
    ledger = _ledger(a.out, mode, a.budget)
    roles = StoryRoles.for_mode("full", json.loads(a.models.read_text()) if a.models else None)
    gold = J.gold_set()
    gold = gold if a.full_gold else gold_subset(gold)
    recs = J.qualify(make_client(ledger, a.out, roles), list(roles["judges"]), gold, force=a.requalify, stage="qualify")
    md = J.qualification_md(recs, gold)
    (a.out / "judge_qualification.md").write_text(md)
    print(md)
    print(f"spend ${ledger.spent():.2f}")
    return 0


def cmd_check(a) -> int:
    from . import checks as C
    from . import facts as F
    from .directed import from_text
    from .schemas import DirectedScriptV4
    p = Path(a.script)
    if p.suffix == ".json":
        s = DirectedScriptV4.model_validate_json(p.read_text())
        directed = True
    else:
        s = from_text(p.read_text(), story_id=a.story_id, title=a.title or p.stem)
        directed = False
    arch = None
    if a.architecture:
        from .schemas import Architecture
        arch = Architecture.model_validate_json(a.architecture.read_text())
    fs = F.load(a.facts, a.verified, a.fixes) if a.facts else None
    rep = C.run_all(s, arch, fs, C.CheckConfig(story_id=a.story_id, directed=directed, labelled=directed,
                                               words=tuple(int(x) for x in a.words.split("-"))))
    print(rep.markdown())
    return 0 if rep.ok else 3


def main(argv=None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    ap = argparse.ArgumentParser(prog="studio.story")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="write a script end to end")
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--facts", type=Path, required=True, help="facts.md (ep02 style) or facts.json")
    r.add_argument("--verified", type=Path, help="facts_verified.md: fact-check statuses (hard rules)")
    r.add_argument("--fixes", type=Path, help="script_fixes.md")
    r.add_argument("--title", required=True, help="the packaging promise (an input the open must pay)")
    r.add_argument("--thumbnail", default="")
    r.add_argument("--promise", default="")
    r.add_argument("--protagonist", default="", help="the angle's protagonist; carried through every stage")
    r.add_argument("--brief", type=Path, help="angle brief text")
    r.add_argument("--series", default="", help="The Fine Print, Collateral, The Declaration, 72 Hours")
    r.add_argument("--story-id", default="story")
    r.add_argument("--champion", type=Path, help="the current champion script (the final gate's opponent)")
    r.add_argument("--words", default="1500-2300", help="narrated-word band, e.g. 1900-2500 for The Fine Print")
    r.add_argument("--mode", choices=("full", "lean"), default="lean")
    r.add_argument("--auto-lean", action="store_true", help="drop to lean mode if credit is short for full")
    r.add_argument("--budget", type=float, default=None, help="total cap (default: the mode's)")
    r.add_argument("--caps", default="", help="per-stage caps, e.g. architect=1.5,moments=2.2 (override the mode's)")
    r.add_argument("--models", type=Path, help="JSON role overrides")
    r.add_argument("--no-preflight", action="store_true")
    r.add_argument("--no-factgate", action="store_true")
    r.add_argument("--judge-script", type=Path, help="a saved AuthorScript checkpoint (state/story/*.json) to put "
                   "through the fact gate and the final gate as it stands, without drafting or revising")
    r.add_argument("--rework", action="store_true", help="with --judge-script: run the open and ending splice "
                   "passes (in-context pairwise round robins against the paragraph as it stands) before the gates")
    r.add_argument("--splice", type=int, default=None, help="open/ending splice versions per writer (0 = no splice "
                   "passes; default: the mode's)")
    r.add_argument("--polish", type=int, default=0,
                   help="after a lost final gate, N polish rounds from the judges' consensus (about $1.7 each)")
    r.add_argument("--requalify", action="store_true", help="ignore the judge-qualification cache")
    r.add_argument("--full-gold", action="store_true", help="qualify on the whole gold set, not the stratified subset")
    q = sub.add_parser("qualify", help="qualify the judges on the gold set")
    q.add_argument("--out", type=Path, default=Path("studio/story/gold/qualify_run"))
    q.add_argument("--budget", type=float, default=1.0)
    q.add_argument("--models", type=Path)
    q.add_argument("--requalify", action="store_true")
    q.add_argument("--full-gold", action="store_true")
    c = sub.add_parser("check", help="run the hard checks on a script")
    c.add_argument("script")
    c.add_argument("--architecture", type=Path)
    c.add_argument("--facts", type=Path)
    c.add_argument("--verified", type=Path)
    c.add_argument("--fixes", type=Path)
    c.add_argument("--story-id", default="")
    c.add_argument("--title", default="")
    c.add_argument("--words", default="1200-2600")
    a = ap.parse_args(argv)
    try:
        code = {"run": cmd_run, "qualify": cmd_qualify, "check": cmd_check}[a.cmd](a)
    except Exception:  # noqa: BLE001 - print the traceback with repo-relative paths, then fail
        print(repo_relative(traceback.format_exc()), file=sys.stderr)
        code = 1
    sys.exit(code)


REPO = Path(__file__).resolve().parents[2]


def repo_relative(text: str) -> str:
    """Logs that may be kept next to a run: no machine paths (the repo root, the home directory)."""
    text = text.replace(str(REPO) + "/", "")
    return re.sub(r"(?<![\w.])/(?:home|root|Users|tmp)/[^\s\"']*?/(site-packages|lib/python[\d.]+)/", r"<env>/\1/", text)


if __name__ == "__main__":
    main()
