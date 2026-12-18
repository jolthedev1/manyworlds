"""The script pipeline's command line. See docs/SCRIPT_PIPELINE.md.

    python -m studio.script_engine run    --topic "how cash payers fund card rewards" --out DIR   # stages 1-3
    python -m studio.script_engine angle  --topic "..." --out DIR                                 # stage 1
    python -m studio.script_engine script --out DIR [--topic T] [--facts facts.md|facts.json]     # stage 2 (default)
    python -m studio.factcheck --out DIR                                                          # stage 3

    python -m studio.script_engine script --committee --dossier DOSSIER.md --out DIR [--old OLD.txt] [--config C]
        the v2 writers' room (angle tournament, story bible, punch-up passes, persona panel). It lost blind
        tests 0-3 twice against the single-author process, so it only runs behind --committee.

A bare `python -m studio.script_engine --dossier D --out DIR` (the v2 form) now runs the single-author loop
with D as the facts file; add --committee for the old behaviour.

Every stage resumes from <out>/state/. Spend is capped per stage (--caps) and per run (--budget). Before a paid
run, the OpenRouter credit is read (free) and the run refuses to start if the account holds less than the run
may spend (--no-preflight overrides; every check is logged to <out>/preflight.jsonl).

Every command ends with one status, printed as a banner and written to <out>/STATUS.md and status.json:
LOCKED, BLOCKED (reasons), NEEDS_REPAIR (reasons) or BUDGET_EXHAUSTED (reasons); READY after a single stage
that finished. Exit codes: 0 LOCKED/READY, 2 BLOCKED, 3 NEEDS_REPAIR, 4 BUDGET_EXHAUSTED.
Providers: STUDIO_PIPELINE_LLM, STUDIO_PIPELINE_SEARCH, STUDIO_PIPELINE_MODEL_<ROLE> (see runtime.py).
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

SUBCOMMANDS = ("run", "angle", "script")


def _common(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--topic", default="")
    ap.add_argument("--budget", type=float, default=None, help="cap for the whole run in USD (default 3.0)")
    ap.add_argument("--caps", default="", help="per-stage caps, e.g. angle=0.45,script=1.85,factcheck=0.7")
    ap.add_argument("--models", type=Path, help="JSON file overriding model roles (see runtime.DEFAULT_ROLES)")
    ap.add_argument("--no-preflight", action="store_true", help="skip the OpenRouter credit check (logged)")


def parse(argv: list[str]) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="studio.script_engine")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in SUBCOMMANDS:
        p = sub.add_parser(name)
        _common(p)
        if name in ("run", "script"):
            p.add_argument("--margin", type=float, default=0.75, help="share of blind verdicts the draft must win")
            p.add_argument("--max-rounds", type=int, default=3)
            p.add_argument("--polish", type=int, default=0, help="extra revise-and-beat-the-champion rounds")
            p.add_argument("--judge-effort", default="medium", choices=("low", "medium", "high"))
            p.add_argument("--author-effort", default="medium", choices=("low", "medium", "high"))
            p.add_argument("--facts", type=Path, help="a facts file (facts.json from this pipeline, or markdown) "
                                                      "instead of the research step")
            p.add_argument("--brief", type=Path, help="angle brief text/JSON (default: <out>/angle.json)")
        if name == "script":
            p.add_argument("--committee", action="store_true", help="run the v2 writers' room instead")
            p.add_argument("--dossier", type=Path, help="committee: the dossier; single author: same as --facts")
            p.add_argument("--old", type=Path)
            p.add_argument("--config", type=Path)
            p.add_argument("--prior", default="")
            p.add_argument("--rounds", type=int, default=3)
            p.add_argument("--angles", type=int, default=12)
            p.add_argument("--channel", type=Path, default=Path("fixtures/channel_business.json"))
    if argv and argv[0] not in SUBCOMMANDS and not argv[0] in ("-h", "--help"):
        argv = ["script", *argv]  # the v2 form: flags only
    return ap.parse_args(argv)


EXIT = {"LOCKED": 0, "READY": 0, "BLOCKED": 2, "NEEDS_REPAIR": 3, "BUDGET_EXHAUSTED": 4}


def guarded(a, ledger, stage: str, fn) -> dict:
    """Preflight, run, and always end with one status (banner + STATUS.md + status.json)."""
    from .engine import BudgetExceeded
    from .runtime import BUDGET_EXHAUSTED, PipelineStop, preflight, write_status
    try:
        pf = preflight(a.out, ledger, skip=getattr(a, "no_preflight", False), stage=stage)
        status, reasons, reached, extra = fn()
        extra = {"preflight": pf, **extra}
    except PipelineStop as e:
        status, reasons, reached, extra = e.status, e.reasons, e.stage, {}
    except BudgetExceeded as e:
        status, reasons, reached, extra = BUDGET_EXHAUSTED, [str(e)], stage, {}
    st = write_status(a.out, status, reasons, reached, {**extra, "spend": ledger.summary()})
    return st


def setup(a: argparse.Namespace, stage_caps: bool = True):
    from .runtime import DEFAULT_CAPS, DEFAULT_TOTAL_CAP, Roles, StageLedger, make_llm, make_search
    caps = dict(DEFAULT_CAPS)
    for kv in filter(None, a.caps.split(",")):
        k, v = kv.split("=")
        caps[k.strip()] = float(v)
    total = a.budget if a.budget is not None else DEFAULT_TOTAL_CAP
    a.out.mkdir(parents=True, exist_ok=True)
    ledger = StageLedger(a.out / "costs.jsonl", caps, total)
    roles = Roles.from_env(json.loads(a.models.read_text()) if a.models else None)
    return ledger, roles, make_llm(ledger, a.out), make_search(ledger, roles, a.out)


def load_facts(path: Path):
    from .author import FactBase
    t = path.read_text()
    if path.suffix == ".json":
        return FactBase.model_validate_json(t), ""
    return FactBase(facts=[], do_not_say=[], conflicts=[]), t


def brief_for(a, out: Path) -> tuple[str, str]:
    """(topic, brief) from --brief, <out>/angle.json, or the topic alone."""
    from .angle import AngleDecision, decision_brief
    if a.brief:
        return a.topic, a.brief.read_text()
    f = out / "angle.json"
    if f.exists():
        d = AngleDecision.model_validate_json(f.read_text())
        return a.topic or d.topic, decision_brief(d)
    if not a.topic:
        sys.exit("no angle: run the angle stage first, or pass --topic/--brief")
    return a.topic, json.dumps({"topic": a.topic})


def script_config(a):
    from .author import ScriptConfig
    return ScriptConfig(margin=a.margin, max_rounds=a.max_rounds, polish_rounds=a.polish,
                        judge_effort=a.judge_effort, author_effort=a.author_effort)


def cmd_angle(a) -> dict:
    from .angle import AngleStage
    ledger, roles, llm, search = setup(a)

    def go():
        d = AngleStage(llm, search, roles, ledger, a.out).run(a.topic)
        print(f"angle: {d.chosen.id} '{d.chosen.title}' (score {d.score}); ${ledger.spent('angle'):.2f}; "
              f"see {a.out}/angle.md")
        return "READY", [], "angle", {"angle": d.chosen.id}
    return guarded(a, ledger, "angle", go)


def cmd_script(a) -> dict:
    if a.committee:
        return committee(a)
    from .author import ScriptStage
    ledger, roles, llm, search = setup(a)

    def go():
        topic, brief = brief_for(a, a.out)
        st = ScriptStage(llm, search, roles, ledger, a.out, script_config(a))
        facts = None
        src = a.facts or getattr(a, "dossier", None)
        if src:
            facts, st.facts_override = load_facts(src)
        res = st.run(topic, brief, facts)
        print(f"script: {res['champion']} ({res['stop']}), {res['words']} words, {res['minutes']} min; "
              f"${ledger.spent('script'):.2f}; see {a.out}/ab.md")
        return res["status"], res["status_reasons"], "script", {}
    return guarded(a, ledger, "script", go)


def cmd_run(a) -> dict:
    from ..factcheck.__main__ import run_gate
    from .angle import AngleStage, decision_brief
    from .author import ScriptStage
    ledger, roles, llm, search = setup(a)
    if not a.topic:
        sys.exit("--topic is required")
    summary: dict = {}

    def go():
        dec = AngleStage(llm, search, roles, ledger, a.out).run(a.topic)
        summary["angle"] = dec.chosen.model_dump()
        print(f"[1] angle: {dec.chosen.title} (${ledger.spent('angle'):.2f})")
        st = ScriptStage(llm, search, roles, ledger, a.out, script_config(a))
        facts = None
        if a.facts:
            facts, st.facts_override = load_facts(a.facts)
        res = st.run(a.topic, a.brief.read_text() if a.brief else decision_brief(dec), facts)
        summary["script"] = res
        print(f"[2] script: {res['champion']} ({res['stop']}), {res['words']} words (${ledger.spent('script'):.2f}); "
              f"{res['status']}")
        if res["status"] != "READY":  # the run ends here: fact-checking a script that must change wastes the budget
            return res["status"], res["status_reasons"], "script", {}
        rep = run_gate(a.out, ledger, roles, llm, search)
        summary["factcheck"] = {"status": rep.status, "locked": rep.locked, "counts": rep.counts,
                                "blockers": rep.blockers, "incomplete": rep.incomplete}
        print(f"[3] fact gate: {rep.status}; {rep.counts} (${ledger.spent('factcheck'):.2f})")
        return rep.status, rep.blockers + rep.incomplete, "factcheck", {}
    st = guarded(a, ledger, "run", go)
    summary |= {"status": st["status"], "status_reasons": st["reasons"], "stage_reached": st["stage"],
                "spend": ledger.summary()}
    (a.out / "run_summary.json").write_text(json.dumps(summary, indent=1))
    print(f"total ${ledger.spent():.2f} of ${ledger.total_cap:.2f}")
    return summary


def committee(a) -> dict:
    """The v2 writers' room, unchanged (kept for comparison; it lost the blind tests)."""
    from ..llm import OpenRouterLLM
    from .engine import EngineConfig, Ledger, ScriptEngine
    if not a.dossier:
        sys.exit("--committee needs --dossier")
    rc = json.loads(a.config.read_text()) if a.config else {}
    budget = float(rc.get("budget_usd", a.budget if a.budget is not None else 6.0))
    voice, channel = "", ""
    if a.channel.exists():
        from ..schemas.channel import ChannelBible
        from ..writing.lab import voice_brief
        bible = ChannelBible.model_validate(json.loads(a.channel.read_text()))
        voice = voice_brief(bible)
        channel = f"THE CHANNEL\n{bible.name}: {bible.niche}. {bible.angle}"
    cfg = EngineConfig(out_dir=a.out, budget_usd=budget, panel_rounds=a.rounds, n_angles=a.angles, voice=voice,
                       channel=channel, market=rc.get("market", ""), visual_brief=rc.get("visual_brief", ""))
    for k in ("pass_effort", "writer_effort", "panel_rounds", "hook_options", "n_angles", "max_rewrites"):
        if k in rc:
            setattr(cfg, k, rc[k])
    cfg.models.update(rc.get("models", {}))
    if a.models:
        cfg.models.update(json.loads(a.models.read_text()))
    ledger = Ledger(a.out / "costs.jsonl", budget)
    eng = ScriptEngine(OpenRouterLLM(costs=ledger), cfg, ledger=ledger)
    res = eng.run(a.dossier.read_text(), prior_angle=rc.get("prior", a.prior),
                  old_script=a.old.read_text() if a.old else None, topic=rc.get("topic", a.topic))
    print(f"done: {len(res['final'].split())} words, ${res['cost']:.2f}; see {a.out}/README.md")
    if res.get("ab"):
        print(f"A/B: new {res['ab'].wins_new} : old {res['ab'].wins_old}")
    return res


def main(argv=None) -> dict | None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    a = parse(list(sys.argv[1:] if argv is None else argv))
    r = {"angle": cmd_angle, "script": cmd_script, "run": cmd_run}[a.cmd](a)
    code = EXIT.get((r or {}).get("status", "READY"), 0)
    if code and argv is None:
        sys.exit(code)
    return r


if __name__ == "__main__":
    main()
