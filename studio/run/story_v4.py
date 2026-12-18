"""The `story` stage on Story Engine v4 (studio/story/; docs/STORY_ENGINE.md): the orchestrator's script writer.

    run_story(ctx, angle) -> StoryOut

What it maps, in order:
- the packaging contract: AngleOut.hook_contract (run.promise), or `stages.story.hook_contract` (a hook_contract.json),
  becomes StoryInputs.hook_contract; its title, thumbnail text and promise fill the inputs the overrides leave empty.
  It enters the engine directory's key only when there is one (a run without a contract keeps its key).
- facts: `stages.story.facts` (+ `verified`, `fixes`) when given; then the angle stage's research for this angle
  (AngleOut.research, written there so the package is paid from the same facts); otherwise the script engine's research step
  (topic questions, research, coverage) writes a FactBase facts.json, in a directory keyed by topic + brief so a new
  brief never replays old research. The engine reads either through studio.story.facts.load.
- send-backs: the fact gate's blockers (ctx.issues) become fix rules (the engine compiles fixes into hard rules fed
  to every writing call). Every engine checkpoint lives under a directory keyed by those notes, because the
  engine's own checkpoint names do not carry its inputs: a rerun with notes must write again, not replay.
- money: the engine gets its own StageLedger (its per-stage caps, rolls and the two-revision reserve work as
  designed) whose every row is also written to the run's ledger as `story.<agent>`, and whose headroom is never
  more than the run's: the run's total and `budget.caps.story` bound the engine.
- the engine's own fact gate (studio.factcheck, the same gate the factcheck stage runs) checks the final narration
  and its fixes go in through the engine's deterministic fact patch, so the DirectedScriptV4 and final.txt stay one
  text. Its result is bound to the sha of final.txt (`StoryOut.gate`); the factcheck stage accepts it for that
  exact text only, so the gate is paid for once.
- status: the engine's LOCKED is READY; a fact-gate-only failure is READY too (the factcheck stage routes the
  blockers back here); hard-check failures and a lost champion gate are NEEDS_REPAIR (fail closed); a stop before
  the script (carry-through, budget) keeps the engine's status.

Tests inject the model client and the gate through `CLIENT_FACTORY` / `GATE_FN`.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any, Callable

from ..cache import file_sha
from ..script_engine.runtime import StageLedger
from .contracts import BUDGET_EXHAUSTED, NEEDS_REPAIR, READY, AngleOut, StoryOut

# (ledger, out_dir, roles) -> a client with .call/.chat (studio.story.client.make_client by default)
CLIENT_FACTORY: Callable[..., Any] | None = None
# (gate_out, spoken, display, engine) -> gate dict (studio.story.pipeline.run_factgate by default)
GATE_FN: Callable[..., dict] | None = None

def _h(*parts: str) -> str:
    return hashlib.sha256("\x00".join(parts).encode()).hexdigest()[:12]


class ForwardingLedger(StageLedger):
    """The engine's ledger: its own caps (which the engine moves between its stages), every row also logged to the
    run's ledger under `<prefix>.<agent>`, and never more headroom than the run has left for `prefix`."""

    def __init__(self, path: Path, caps: dict[str, float], total: float, parent: StageLedger | None,
                 prefix: str = "story"):
        super().__init__(path, caps, total)
        self.parent, self.prefix = parent, prefix

    def log(self, *, agent, **kw):
        super().log(agent=agent, **kw)
        if self.parent is not None:
            self.parent.log(agent=f"{self.prefix}.{agent}", **kw)

    def remaining(self, stage: str) -> float:
        own = super().remaining(stage)
        if self.parent is None:
            return own
        return round(min(own, self.parent.remaining(self.prefix)), 4)


def engine_ledger(work: Path, mode, parent: StageLedger | None, budget: float | None = None,
                  prefix: str = "story") -> ForwardingLedger:
    """Mode caps scaled to what the run can still give the `prefix` stage (plus what this engine already spent,
    on a resume)."""
    path = work / "costs.jsonl"
    already = StageLedger(path, {}, 1e9).spent() if path.exists() else 0.0
    total = float(budget) if budget is not None else mode.total
    if parent is not None:
        total = min(total, round(parent.remaining(prefix) + already, 4))
    total = max(total, 0.0)
    scale = total / mode.total if mode.total else 0.0
    caps = {k: round(v * scale, 4) for k, v in mode.caps.items()}
    return ForwardingLedger(path, caps, total, parent, prefix)


def affordable_minimum(mode, roles) -> float:
    """What a script costs at the least in this mode: the design, the moments, one draft, the two revision passes
    the engine reserves before drafting, and the fact gate (checked before anything is paid for)."""
    from ..story.models import pass_estimate
    c = mode.caps
    return round(c.get("architect", 0) + c.get("moments", 0) + c.get("draft", 0) + c.get("factcheck", 0)
                 + 2 * pass_estimate(roles["lead"]), 2)


def notes_of(ctx) -> list[str]:
    return [f"[{i.check}] {i.message}" + (f" Fix: {i.repair}" if i.repair else "") for i in ctx.issues]


def research_facts(ctx, angle: AngleOut, ledger) -> Path:
    """The script engine's research step alone (no drafting): a FactBase facts.json for this topic and brief."""
    from ..script_engine.author import ScriptConfig, ScriptStage
    from ..script_engine.runtime import Roles, make_llm, make_search
    d = ctx.work / "research" / _h(angle.topic, angle.brief)  # a new brief never replays old research
    d.mkdir(parents=True, exist_ok=True)
    f = d / "facts.json"
    if f.exists():
        return f
    roles = Roles.from_env(ctx.overrides.get("models"))
    st = ScriptStage(make_llm(ledger, d), make_search(ledger, roles, d), roles, ledger, d, ScriptConfig())
    tq = st.topic_questions(angle.topic)
    fb = st.research(angle.brief, angle.topic, tq)
    if tq.questions:
        fb = st.cover_facts(angle.topic, angle.brief, tq, fb, researched=True)
    f.write_text(fb.model_dump_json(indent=1))
    return f


def _words(v: Any) -> tuple[int, int]:
    if isinstance(v, (list, tuple)) and len(v) == 2:
        return int(v[0]), int(v[1])
    if isinstance(v, str) and re.fullmatch(r"\d+-\d+", v.strip()):
        a, b = v.strip().split("-")
        return int(a), int(b)
    return 1500, 2300


def story_id_of(ctx, angle: AngleOut) -> str:
    from .store import slug
    return str(ctx.overrides.get("story_id") or slug(angle.topic or ctx.run_dir.name))


def run_story(ctx, angle: AngleOut) -> StoryOut:
    from ..script_engine.runtime import PipelineStop, preflight
    from ..story import facts as F
    from ..story.models import MODES, StoryRoles
    from ..story.pipeline import CHAMPIONS, StoryEngine, StoryInputs
    ov = ctx.overrides
    mode_name = str(ov.get("mode") or os.environ.get("STUDIO_STORY_MODE") or "lean")
    mode = MODES[mode_name]
    notes = notes_of(ctx)

    facts = Path(ov["facts"]) if ov.get("facts") else ctx.path(angle.research) if angle.research else None
    contract = hook_contract_of(ctx, angle)
    if facts is None:
        rdir = ctx.work / "research" / _h(angle.topic, angle.brief)
        rdir.mkdir(parents=True, exist_ok=True)
        rled = engine_ledger(rdir, MODES[mode_name], ctx.ledger, float(ov.get("research_budget_usd", 1.0)))
        try:
            preflight(rdir, rled, skip=bool(ov.get("no_preflight")), stage="research")
        except PipelineStop as e:
            return _stopped(ctx, rdir, e.status, e.reasons)
        facts = research_facts(ctx, angle, rled)
    fixes = Path(ov["fixes"]) if ov.get("fixes") else None
    verified = Path(ov["verified"]) if ov.get("verified") else None
    sid = story_id_of(ctx, angle)
    champions = Path(ov.get("champions") or os.environ.get("STUDIO_STORY_CHAMPIONS") or CHAMPIONS)
    champ = Path(ov["champion"]) if ov.get("champion") else champion_in(champions, sid)
    champion = champ.read_text() if champ and champ.exists() else ""
    brief = angle.brief + ("\n\nEDITOR NOTES (sent back by a later check; fix every one):\n"
                           + "\n".join(f"- {n}" for n in notes) if notes else "")
    title = str(ov.get("title") or (contract.title if contract else "") or angle.title or angle.topic)
    thumbnail = str(ov.get("thumbnail") or (contract.thumbnail_text if contract else ""))
    promise = str(ov.get("promise") or (contract.promise if contract else ""))
    roles = StoryRoles.for_mode(mode_name, ov.get("roles"))
    # The engine's checkpoints are named (02_material, 08_author_draft...), not keyed by what they were made
    # from, so its directory is keyed by every input it reads: new facts, a new brief or a send-back's notes
    # write again instead of replaying the old script.
    sig = _h(*(file_sha(x) if x and x.exists() else "" for x in (facts, verified, fixes)), brief, title, champion,
             json.dumps({k: str(ov.get(k) or "") for k in ("protagonist", "thumbnail", "promise", "series", "words",
                                                           "polish", "engine_skip_factgate")}, sort_keys=True),
             mode_name, json.dumps(roles.models, sort_keys=True), *notes,
             *([contract.model_dump_json()] if contract else []))
    out = ctx.work / "engine" / sig
    out.mkdir(parents=True, exist_ok=True)
    ledger = engine_ledger(out, mode, ctx.ledger, ov.get("budget_usd"))
    need = affordable_minimum(mode, roles)
    if ledger.total_cap - ledger.spent() + 1e-9 < need:  # the engine would pay for a design it cannot draft
        return _stopped(ctx, out, BUDGET_EXHAUSTED, [
            f"story: ${ledger.total_cap - ledger.spent():.2f} is left for the Story Engine ({mode_name} mode); a "
            f"script needs at least ${need:.2f} (design, moments, one draft, two revision passes, the fact gate). "
            "Raise the run's budget (--budget, budget.total / budget.caps.story)"])
    try:
        preflight(out, ledger, skip=bool(ov.get("no_preflight")), stage="story")
    except PipelineStop as e:
        return _stopped(ctx, out, e.status, e.reasons)
    if notes:  # the send-back's blockers, as fixes the engine compiles into hard rules
        prior = fixes.read_text() if fixes and fixes.exists() else ""
        fixes = out / "sendback_fixes.md"
        fixes.write_text(prior + "\n\n## Sent back by a later check (fix every one)\n\n"
                         + "\n".join(f"- {n}" for n in notes) + "\n")
    fs = F.load(facts, verified, fixes)
    inputs = StoryInputs(story_id=sid, title=title, facts=fs,
                         protagonist=str(ov.get("protagonist") or ""), thumbnail=thumbnail,
                         promise=promise, brief=brief, series=str(ov.get("series") or ""),
                         words=_words(ov.get("words")), champion=champion, video_id=ctx.run_dir.name,
                         hook_contract=contract)
    if CLIENT_FACTORY is not None:
        client = CLIENT_FACTORY(ledger, out, roles)
    else:
        from ..story.client import make_client
        client = make_client(ledger, out, roles)
    qual = ov.get("qual_cache") or os.environ.get("STUDIO_STORY_QUAL_CACHE")
    eng = StoryEngine(client, inputs, out, mode=mode, roles=roles, ledger=ledger, gate=GATE_FN,
                      qual_cache=Path(qual) if qual else None, champions=champions,
                      skip_factgate=bool(ov.get("engine_skip_factgate")), polish=int(ov.get("polish", 0)))
    r = eng.run()
    (out / "engine_result.json").write_text(json.dumps({"status": r.status, "reasons": r.reasons, "stage": r.stage,
                                                        "spend": ledger.summary()}, indent=1, default=str))
    if r.script is None:
        return _stopped(ctx, out, r.status, r.reasons or [f"story engine stopped at {r.stage}"])
    return to_story_out(ctx, out, r, facts, angle)


def hook_contract_of(ctx, angle: AngleOut):
    """The packaging contract the story pays: `stages.story.hook_contract` (a file) over AngleOut.hook_contract."""
    from ..schemas.creative import HookContract
    f = ctx.overrides.get("hook_contract")
    if f:
        d = json.loads(Path(f).read_text())
        return HookContract.model_validate(d.get("contract") if "decision" in d and "candidates" in d else d)
    return HookContract.model_validate(angle.hook_contract) if angle.hook_contract else None


def champion_in(registry: Path, story_id: str) -> Path | None:
    """The current champion script for this story in the given registry (studio.story.pipeline.champion_for reads
    only the repo's registry)."""
    reg = json.loads(registry.read_text()) if registry.exists() else {}
    p = (reg.get(story_id) or {}).get("path")
    return Path(p) if p and Path(p).exists() else None


def _stopped(ctx, out: Path, status: str, reasons: list[str]) -> StoryOut:
    p = out / "NO_SCRIPT.txt"
    p.write_text("the story engine ended without a script\n")
    return StoryOut(engine="story_v4", status=status, reasons=list(reasons) or [status], script=ctx.artifact(p))


def gate_summary(out: Path, gate: dict, script: Path, display: Path | None) -> Path:
    f = out / "story_gate.json"
    f.write_text(json.dumps({"status": gate.get("status", ""), "blockers": [str(b) for b in gate.get("blockers") or []],
                             "incomplete": [str(b) for b in gate.get("incomplete") or []],
                             "counts": gate.get("counts") or {}, "patch_log": gate.get("patch_log") or [],
                             "notes": [str(n) for n in gate.get("notes") or []],
                             "script_sha": file_sha(script),
                             "display_sha": file_sha(display) if display and display.exists() else None},
                            indent=1, default=str))
    return f


def to_story_out(ctx, out: Path, r, facts: Path, angle: AngleOut) -> StoryOut:
    """The engine's Result and files -> StoryOut (the schema the factcheck, voice, diagram and planner read)."""
    script, display, directed = out / "final.txt", out / "final_display.txt", out / "directed_script.json"
    gate = (r.extra or {}).get("fact_gate") or {}
    gfile = gate_summary(out, gate, script, display)
    beats = out / "architecture.md"
    # the facts the engine wrote from, as the run's copy (a FactBase JSON or the given facts.md)
    fcopy = out / ("facts" + facts.suffix)
    if facts.resolve() != fcopy.resolve():
        fcopy.write_bytes(facts.read_bytes())
    other = [x for x in r.reasons if not x.startswith("fact gate")]
    if not other:
        status, reasons = READY, []
    elif r.status == BUDGET_EXHAUSTED:
        status, reasons = BUDGET_EXHAUSTED, other
    else:
        status, reasons = NEEDS_REPAIR, other
    notes = [f"story v4 ({r.status}): fact gate {gate.get('status', 'not run')}"]
    rep = out / "contract_report.json"
    if rep.exists():
        d = json.loads(rep.read_text())
        notes.append("packaging contract " + ("kept" if d.get("kept") else "BROKEN: " + "; ".join(d.get("problems", []))))
    return StoryOut(engine="story_v4", status=status, reasons=reasons, notes=notes,
                    title=str(ctx.overrides.get("title") or angle.title or r.script.title or ""),
                    script=ctx.artifact(script), display=ctx.artifact(display) if display.exists() else None,
                    directed=ctx.artifact(directed), facts=ctx.artifact(fcopy),
                    beats=ctx.artifact(beats) if beats.exists() else None, gate=ctx.artifact(gfile),
                    words=len(script.read_text().split()))


def directed_text(directed: Path) -> str:
    """The spoken narration of a DirectedScriptV4 file, as final.txt holds it."""
    from ..story import directed as D
    from ..story.schemas import DirectedScriptV4
    return D.plain_texts(DirectedScriptV4.model_validate_json(directed.read_text()))[0]


def same_text(a: str, b: str) -> bool:
    return " ".join(a.split()) == " ".join(b.split())
