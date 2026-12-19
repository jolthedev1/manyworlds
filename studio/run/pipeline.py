"""The target pipeline: the stage list `studio run` executes, with adapters for the stages that work today and
contract stubs for the ones still being built.

    angle -> story -> factcheck -> tts -> sourcing -> plates -> diagram -> shots -> plan -> render -> qc -> package

| stage     | today                                                         | contract (output)  |
|-----------|---------------------------------------------------------------|--------------------|
| angle     | script_engine.angle.AngleStage (or a brief in the overrides),  | AngleOut           |
|           | then run.promise: research, packages, tournament, go / no-go  | (+ hook_contract)  |
| story     | Story Engine v4 via run.story_v4.run_story (the default);     | StoryOut           |
|           | script_engine.author.ScriptStage only with engine=script_engine|                    |
| factcheck | the v4 engine's in-run gate for that exact text, else          | FactGateOut        |
|           | factcheck.run_gate; blockers are SENT BACK to story           |                    |
| tts       | agents.voice.run_voice over the locked script                 | VoiceOut           |
| sourcing  | sourcing.real_library.RealLibraryStage (needs from overrides) | SourcingOut        |
| plates    | plates.stage.run_plates: house illustration plates where real | PlatesOut          |
|           | pictures are missing (no-op unless STUDIO_PLATES is set)       | (a SourcingOut)    |
| diagram   | diagrams.draft_spec from the beat sheet, or a given spec      | DiagramOut         |
| shots     | STUB: the shot planner (docs/audit/VISUAL_AUDIT.md §4.2)       | ShotPlanOut        |
| plan      | STUB: ShotPlan -> RenderPlan realisation                      | PlanOut            |
| render    | run.segments.render_segmented (per-beat segment cache)        | RenderOut          |
| qc        | editorial.cut_qc.check_cut; findings routed by CHECK_OWNER    | QCOut              |
| package   | final MP4, SRT, credits, QC report, description with chapters | PackageOut         |

Any stage's output can be `provide`d in the overrides (a person's script, a hand-made plan), which is how ep02
runs end to end before the planner exists.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

from .contracts import (BLOCKED, BUDGET_EXHAUSTED, NEEDS_REPAIR, READY, AngleOut, DiagramOut, FactGateOut, PackageOut,
                        PlanOut, QCOut, RenderOut, SendBack, ShotPlanOut, SourcingOut, StoryOut, VoiceOut)
from ..cache import content_key
from .orchestrator import DAG
from ..plates.stage import PlatesOut
from .stage import Stage, StageContext, StageFailed


def _script_engine(ctx: StageContext):
    """The script pipeline's providers on the run's ledger (STUDIO_PIPELINE_LLM / _SEARCH / _MODEL_<ROLE>)."""
    from ..script_engine.runtime import Roles, make_llm, make_search, preflight
    roles = Roles.from_env(ctx.overrides.get("models"))
    preflight(ctx.work, ctx.ledger, skip=bool(ctx.overrides.get("no_preflight")), stage=ctx.stage)
    return roles, make_llm(ctx.ledger, ctx.work), make_search(ctx.ledger, roles, ctx.work)


def _issue_notes(ctx: StageContext) -> str:
    if not ctx.issues:
        return ""
    return ("\n\nEDITOR NOTES (sent back by a later check; fix every one):\n"
            + "\n".join(f"- [{i.check}] {i.message}" + (f" Fix: {i.repair}" if i.repair else "") for i in ctx.issues))


# ---------------------------------------------------------------- angle

class Angle(Stage):
    name = "angle"
    output = AngleOut
    paid = True
    contract = "topic -> the chosen angle and the brief the story is written to"

    def run(self, ctx):
        """The angle, then the package that sells it (run.promise): research for the chosen angle, packaged angles,
        the ideation tournament and go / no-go; the winner's HookContract rides on AngleOut to the story stage.
        `packaging: off` is the angle stage as it was; a `brief` override packages only through a given
        `hook_contract` (a file from `python -m studio.ideation run`)."""
        from . import promise
        if ctx.overrides.get("brief"):
            out = AngleOut(topic=ctx.topic, brief=str(ctx.overrides["brief"]), title=ctx.overrides.get("title", ""))
            return promise.given(ctx, out, ctx.overrides["hook_contract"]) if ctx.overrides.get("hook_contract") else out
        from ..script_engine.angle import AngleStage, decision_brief
        roles, llm, search = _script_engine(ctx)
        d = AngleStage(llm, search, roles, ctx.ledger, ctx.work).run(ctx.topic)
        f = ctx.work / "angle.json"
        f.write_text(d.model_dump_json(indent=1))  # always this run's decision, never a stale one
        out = AngleOut(topic=ctx.topic, angle_id=d.chosen.id, title=d.chosen.title, brief=decision_brief(d),
                       decision=ctx.artifact(f))
        if ctx.overrides.get("hook_contract"):
            return promise.given(ctx, out, ctx.overrides["hook_contract"])
        if str(ctx.overrides.get("packaging") or "auto") == "off":
            return out
        return promise.package(ctx, out, d)


# ---------------------------------------------------------------- story

class Story(Stage):
    """The script writer. The default (and `engine: story_v4`, aliases v4 / auto / story) is Story Engine v4 through
    run.story_v4.run_story. `engine: script_engine` (alias legacy) is the earlier single-author loop, kept for runs
    and fixtures made with it; choosing it is recorded as a note.

    Nothing falls back silently: if the v4 engine cannot be loaded, the stage stops BLOCKED, unless the overrides
    name a fallback (`fallback: script_engine`) AND allow it (`allow_fallback: true`, or the run's
    `allow_fallbacks`); an allowed fallback is recorded in StoryOut.fallbacks, events.jsonl and status.json."""
    name = "story"
    version = "2"
    needs = {"angle": AngleOut}
    output = StoryOut
    paid = True
    contract = "brief (+ facts) -> narration (final.txt) + DirectedScriptV4 + facts + beat sheet + in-run fact gate"

    state_overrides = frozenset({"champions", "qual_cache"})  # the engine updates these registries itself
    ENGINES = {"story_v4": "story_v4", "v4": "story_v4", "auto": "story_v4", "story": "story_v4",
               "script_engine": "script_engine", "legacy": "script_engine"}

    # every environment setting that changes what the engines write (providers, mode, each role's model)
    ENV = ("STUDIO_STORY_LLM", "STUDIO_STORY_MODE", "STUDIO_STORY_MODEL_", "STUDIO_STORY_CHAMPIONS",
           "STUDIO_STORY_QUAL_CACHE", "STUDIO_PIPELINE_LLM", "STUDIO_PIPELINE_SEARCH", "STUDIO_PIPELINE_MODEL_")

    def config(self):
        return {k: v for k, v in sorted(os.environ.items()) if k.startswith(self.ENV)}

    def run(self, ctx):
        angle: AngleOut = ctx.inputs["angle"]
        asked = str(ctx.overrides.get("engine") or "story_v4")
        engine = self.ENGINES.get(asked)
        if engine is None:
            raise StageFailed(f"story: unknown engine {asked!r} (one of {', '.join(sorted(self.ENGINES))})")
        if engine == "story_v4":
            try:
                from .story_v4 import run_story
            except ImportError as e:
                fb = ctx.overrides.get("fallback")
                why = f"the v4 Story Engine could not be loaded ({type(e).__name__}: {str(e)[:200]})"
                if fb != "script_engine" or not ctx.fallback_allowed():
                    raise StageFailed(f"story: {why}; no fallback allowed (stages.story.fallback: script_engine "
                                      "with allow_fallback: true runs the single-author loop instead)") from e
                ctx.record("fallback", detail=why, to="script_engine")
                out = self.script_engine(ctx, angle)
                out.fallbacks.append(f"{why}: the script was written by script_engine instead")
                return out
            return run_story(ctx, angle)
        out = self.script_engine(ctx, angle)
        out.notes.append("engine=script_engine was chosen by the overrides (the default is story_v4)")
        return out

    @staticmethod
    def script_engine(ctx, angle: AngleOut) -> StoryOut:
        from ..script_engine.__main__ import load_facts
        from ..script_engine.author import ScriptConfig, ScriptStage
        roles, llm, search = _script_engine(ctx)
        cfg = ScriptConfig(**{k: v for k, v in ctx.overrides.items() if k in ScriptConfig.__dataclass_fields__})
        st = ScriptStage(llm, search, roles, ctx.ledger, ctx.work, cfg)
        facts = None
        if ctx.overrides.get("facts"):
            facts, st.facts_override = load_facts(Path(ctx.overrides["facts"]))
        # the notes key the drafting checkpoints (ScriptStage.run): a send-back writes again with them
        res = st.run(angle.topic, angle.brief, facts,
                     notes=[f"[{i.check}] {i.message}" + (f" Fix: {i.repair}" if i.repair else "") for i in ctx.issues])
        w = ctx.work
        script = next((p for p in (w / "script_final.txt", w / "final.txt") if p.exists()), None)
        if script is None:
            return StoryOut(status=res.get("status", NEEDS_REPAIR), reasons=res.get("status_reasons", ["no script"]),
                            script=ctx.artifact(_placeholder(w)))
        disp = script.with_name(script.stem + "_display.txt")
        return StoryOut(engine="script_engine", status=res.get("status", READY), reasons=res.get("status_reasons", []),
                        title=angle.title, script=ctx.artifact(script),
                        display=ctx.artifact(disp) if disp.exists() else None,
                        facts=ctx.artifact(w / "facts.json") if (w / "facts.json").exists() else None,
                        beats=ctx.artifact(w / "beats.md") if (w / "beats.md").exists() else None,
                        words=res.get("words", len(script.read_text().split())))


def _placeholder(d: Path) -> Path:
    p = d / "NO_SCRIPT.txt"
    p.write_text("the story stage ended without a script\n")
    return p


# ---------------------------------------------------------------- fact gate

class FactGate(Stage):
    """Every claim, number and quote against its evidence. Blockers go back to the story stage (with the
    claim and the fix) instead of ending the run: the orchestrator reruns the story with them attached.

    A v4 story arrives with the engine's own run of this same gate (studio.factcheck) bound to the sha of its
    final.txt: accepted for that exact text (the gate is paid once), its blockers sent back. Otherwise the gate
    runs here, in a directory keyed by the script, display and facts it checks (the gate's checkpoints are named,
    not keyed: a rerun on new text in the same directory would replay the old text's claims and verdicts). A gate
    that changes the narration of a directed (v4) script sends the change back to the story stage rather than
    letting the voice record text the DirectedScriptV4 does not hold."""
    name = "factcheck"
    version = "2"
    needs = {"story": StoryOut}
    output = FactGateOut
    paid = True
    contract = "script + facts -> LOCKED script (claims verified) or blockers routed to story"

    def config(self):
        return {k: v for k, v in sorted(os.environ.items()) if k.startswith(("STUDIO_PIPELINE_LLM", "STUDIO_PIPELINE_SEARCH",
                                                                                 "STUDIO_PIPELINE_MODEL_"))}

    def run(self, ctx):
        skip = ctx.overrides.get("skip")
        if skip:
            # the dev override: an explicit reason is required, and the run's status and the package carry it
            if not isinstance(skip, str) or not skip.strip():
                raise StageFailed("factcheck: `skip` needs a reason (a non-empty string), e.g. "
                                  "--skip-factcheck 'layout test, not for publishing'")
            return FactGateOut(locked=False, skipped=skip.strip(),
                               notes=[f"UNCHECKED: the fact gate was skipped by a dev override ({skip.strip()})"])
        story: StoryOut = ctx.inputs["story"]
        if story.gate is not None:
            g = json.loads(ctx.path(story.gate).read_text())
            if g.get("script_sha") != story.script.sha256:
                ctx.say("[factcheck] the story's in-run gate result is for other text; running the gate here")
            elif g.get("status") == "LOCKED":
                return FactGateOut(locked=True, counts=dict(g.get("counts") or {}), report=story.gate,
                                   script=story.script, by="story_v4", fallbacks=degraded(g.get("notes") or []),
                                   notes=["locked by the story engine's in-run fact gate (studio.factcheck) on this "
                                          "exact final.txt"] + [f"fact patch: {x}" for x in g.get("patch_log", [])][:20]
                                   + [f"gate: {n}" for n in g.get("notes") or []][:20])
            elif g.get("blockers"):
                return FactGateOut(locked=False, report=story.gate, by="story_v4", counts=dict(g.get("counts") or {}),
                                   issues=[SendBack(check="factcheck", severity="blocker", message=str(b)[:500],
                                                    send_back_to="story") for b in g["blockers"]])
        from ..factcheck.__main__ import run_gate
        from ..cache import file_sha
        roles, llm, search = _script_engine(ctx)
        sp, dp, fp = ctx.path(story.script), ctx.path(story.display), ctx.path(story.facts)
        gdir = ctx.work / ("gate_" + content_key("gate", file_sha(sp), file_sha(dp) if dp else "",
                                                 file_sha(fp) if fp else "")[:12])
        gdir.mkdir(parents=True, exist_ok=True)
        rep = run_gate(gdir, ctx.ledger, roles, llm, search, script=sp, display=dp, facts=fp)
        final = gdir / "final.txt"
        report = next((p for p in (gdir / "factcheck.md", gdir / "factcheck.json") if p.exists()), None)
        out = FactGateOut(locked=bool(rep.locked), counts=dict(rep.counts or {}), by="factcheck",
                          report=ctx.artifact(report) if report else None,
                          notes=[f"gate: {n}" for n in (getattr(rep, "notes", None) or [])][:20])
        if rep.locked:
            out.fallbacks = degraded(getattr(rep, "notes", None) or [])
        if rep.locked:
            locked = final if final.exists() else sp
            if story.directed is not None:
                from .story_v4 import directed_text, same_text
                if not same_text(locked.read_text(), directed_text(ctx.path(story.directed))):
                    # the directed script is the one source of the narration: the story engine writes the fix in
                    out.locked = False
                    out.issues = [SendBack(check="factcheck", severity="blocker", send_back_to="story",
                                           message=(f"the fact gate changed \"{e.get('spoken_before', '')}\" to "
                                                    f"\"{e.get('spoken_after', '')}\" ({e.get('why', '')})")[:500])
                                  for e in (rep.edits or [])[:12] if isinstance(e, dict) and e.get("applied")] or [
                        SendBack(check="factcheck", severity="blocker", send_back_to="story",
                                 message="the fact gate changed the narration of the directed script")]
                    return out
            out.script = ctx.artifact(locked)
            out.notes.append(f"{locked.name} is the locked script")
            return out
        if rep.blockers:  # claims the script must change: the story stage owns the fix
            out.issues = [SendBack(check="factcheck", severity="blocker", message=str(b)[:500], send_back_to="story")
                          for b in rep.blockers]
            return out
        out.status = rep.status if rep.status in (BLOCKED, NEEDS_REPAIR, BUDGET_EXHAUSTED) else BLOCKED
        out.reasons = list(rep.blockers) + list(rep.incomplete)
        return out


# The gate's degraded paths (studio/factcheck/gate.py): it still LOCKs, on a far weaker check. A lock on one of
# them is a fallback (loud, and BLOCKED unless allowed), not a pass.
DEGRADED = ("claim extraction failed", "evidence judge skipped")


def degraded(notes: list[str]) -> list[str]:
    return [f"the fact gate locked on a degraded check: {n}" for n in notes if any(d in n for d in DEGRADED)]


# ---------------------------------------------------------------- voice

def script_to_directed(text: str, title: str, video_id: str, voice_id: str = ""):
    """The narration as a DirectedScript (one section per paragraph, one line per sentence): the bridge from the
    script pipeline's final.txt to the voice stage until the v4 engine's DirectedScriptV4 carries delivery."""
    from ..schemas.voice import DirectedLine, DirectedScript, DirectedSection
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip() and not p.strip().startswith("#")]
    secs = []
    for i, p in enumerate(paras):
        sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", " ".join(p.split())) if s.strip()]
        secs.append(DirectedSection(id=f"P{i + 1:02d}", title=f"P{i + 1:02d}",
                                    lines=[DirectedLine(text=s, pause_after=0.25 if k + 1 < len(sents) else 0.6)
                                           for k, s in enumerate(sents)]))
    return DirectedScript(video_id=video_id, channel="line_item", title=title or video_id,
                          voice_id=voice_id or os.environ.get("FISH_VOICE_ID", ""), sections=secs)


def directed_v4_to_directed(raw: dict, video_id: str, voice_id: str = ""):
    """DirectedScriptV4 (timed sentences with delivery) -> the voice stage's DirectedScript."""
    from ..schemas.voice import DirectedLine, DirectedScript, DirectedSection
    pace = {"slow": 0.92, "normal": None, "brisk": 1.08}
    secs: list = []
    for s in raw.get("sentences", []):
        d = s.get("delivery") or {}
        ln = DirectedLine(text=s["vo"], direction=d.get("note", ""), pause_after=min(3.0, d.get("pause_after_s", 0.25)),
                          emphasis=d.get("stress", []), pace=pace.get(d.get("pace", "normal")))
        if secs and secs[-1].id == s.get("beat"):
            secs[-1].lines.append(ln)
        else:
            secs.append(DirectedSection(id=s.get("beat") or f"P{len(secs) + 1:02d}", title=s.get("beat") or "", lines=[ln]))
    return DirectedScript(video_id=video_id, channel="line_item", title=raw.get("title", video_id),
                          voice_id=voice_id or os.environ.get("FISH_VOICE_ID", ""), sections=secs)


class Voice(Stage):
    """The narration is recorded from the script the fact gate locked. The gate is a `needs` (not a `wants`): a
    run to package can never leave it out; a dev run skips it only by the explicit `stages.factcheck.skip`
    override, which marks the run and its package UNCHECKED.

    A v4 story is voiced from its DirectedScriptV4 (delivery per sentence) only when that script says exactly
    what the gate locked; otherwise the stage stops (the gate sends such a change back to the story, so this is a
    contract breach, not a case to paper over). TTS spend is logged to the run's ledger (stage `tts`)."""
    name = "tts"
    version = "2"
    needs = {"story": StoryOut, "factcheck": FactGateOut}
    output = VoiceOut
    paid = True
    contract = "locked script -> vo.wav + words.json (WordAlignment)"

    def config(self):
        return {"tts": os.environ.get("STUDIO_TTS") or ("fish" if os.environ.get("FISH_API_KEY") else "espeak"),
                "aligner": os.environ.get("STUDIO_ALIGNER", "provider"),
                "voice_id": os.environ.get("FISH_VOICE_ID", ""), "model": os.environ.get("FISH_MODEL", "")}

    def run(self, ctx):
        from ..agents.voice import run_voice
        from ..providers import tts_provider
        story: StoryOut = ctx.inputs["story"]
        gate: FactGateOut | None = ctx.input("factcheck")
        vid = ctx.run_dir.name
        if gate is not None and gate.locked and gate.script is not None:
            locked = ctx.path(gate.script)
        elif gate is not None and gate.locked:  # a FactGateOut saved before `script` existed (migration)
            old = ctx.run_dir / "stages" / "factcheck" / "work" / "final.txt"
            locked = old if old.exists() else ctx.path(story.script)
        else:
            locked = ctx.path(story.script)  # the dev skip: the run is marked UNCHECKED
        if story.directed is not None:
            from .story_v4 import directed_text, same_text
            if not same_text(locked.read_text(), directed_text(ctx.path(story.directed))):
                raise StageFailed("tts: the directed script does not say what the fact gate locked; the story stage "
                                  "must write the gate's fixes into it (rerun --from story)")
            ds = directed_v4_to_directed(json.loads(ctx.path(story.directed).read_text()), vid)
        else:
            ds = script_to_directed(locked.read_text(), story.title, vid)
        res = run_voice(ds, tts_provider(), ctx.work)
        if res.cost_usd and ctx.ledger is not None:
            ctx.ledger.log(agent="tts.narration", provider=os.environ.get("STUDIO_TTS", ""), usd=float(res.cost_usd))
        words = ctx.work / "words.json"
        words.write_text(res.alignment.model_dump_json(indent=1))
        out = VoiceOut(vo=ctx.artifact(ctx.work / "vo.wav"), words=ctx.artifact(words), duration=res.alignment.duration)
        out.notes += [f"voice QC: {x}" for x in getattr(res.qc, "issues", [])][:20]
        return out


# ---------------------------------------------------------------- sourcing

class Sourcing(Stage):
    """Real, licensed pictures for the needs: overrides `needs` (YAML/JSON) and/or `visuals` (visuals.md with a
    per-beat Real photo column). With neither, a v4 story's architecture gives them (sourcing.needs_from_story:
    set pieces, public figures checked on Wikidata, the institutions the narration keeps naming)."""
    name = "sourcing"
    version = "2"
    needs = {"story": StoryOut}
    output = SourcingOut
    paid = False
    contract = "visual needs -> licensed real pictures + manifest + ledger entries"

    def config(self):
        return {"vision_budget": float(os.environ.get("STUDIO_SOURCING_VISION_USD", "0"))}

    def run(self, ctx):
        from ..sourcing import real_library as RL
        needs, other = [], []
        if ctx.overrides.get("visuals"):
            needs, other = RL.parse_visuals(Path(ctx.overrides["visuals"]).read_text())
        if ctx.overrides.get("needs"):
            needs = RL.load_needs(Path(ctx.overrides["needs"]), needs)
        auto = []
        if not needs and not ctx.overrides.get("no_auto_needs"):
            needs, auto = self.story_needs(ctx)
        if not needs:
            return SourcingOut(notes=["no visual needs given (overrides stages.sourcing.needs / visuals), and none "
                                      "derived from the story (a v4 story's architecture.json)"])
        from ..sourcing.http import http_from_env
        from ..sourcing.sources.loc import LibraryOfCongressSource
        from ..sourcing.sources.wikimedia import WikimediaSource
        root = ctx.work / "real"
        root.mkdir(parents=True, exist_ok=True)
        vb = self.config()["vision_budget"]
        vision = RL.OpenRouterVision(vb) if vb > 0 else None
        stage = RL.RealLibraryStage(http_from_env(), {"wikimedia": WikimediaSource(), "loc": LibraryOfCongressSource()},
                                    workdir=root, vision=vision)
        rep = stage.run(needs, other, video_id=ctx.run_dir.name, use_pins=not ctx.overrides.get("no_pins"))
        rows = RL.write_outputs(rep, root, ctx.run_dir.name)
        return SourcingOut(manifest=ctx.artifact(root / "manifest.json"), ledger=ctx.artifact(root / "ledger_draft.json"),
                           root=str(root.relative_to(ctx.run_dir)), picks=len(rows), gaps=len(rep.gaps),
                           notes=(auto + [str(e) for e in rep.errors])[:30])

    @staticmethod
    def story_needs(ctx):
        """Needs derived from a v4 story's architecture (set pieces, public figures, institutions): see
        sourcing.needs_from_story. Wikidata decides who is a public figure unless `person_check: false`."""
        import json as _json
        from ..sourcing import needs_from_story as NS
        story: StoryOut = ctx.inputs["story"]
        if story.directed is None:
            return [], []
        dpath = story.directed.resolve(ctx.run_dir)
        apath = dpath.parent / "architecture.json"
        if not apath.is_file():
            return [], [f"auto needs: no architecture.json beside {dpath.name}"]
        check = NS.wikidata_person_check() if ctx.overrides.get("person_check", True) else None
        needs = NS.needs_from_architecture(_json.loads(apath.read_text()), _json.loads(dpath.read_text()),
                                           person_check=check)
        return needs, [f"auto needs from the story: {len(needs)} ({', '.join(n.id for n in needs)})"]


# ---------------------------------------------------------------- plates (studio/plates)

class Plates(Stage):
    """House-style illustration plates for the stretches sourcing left bare (studio/plates/stage.py). A no-op
    unless STUDIO_PLATES (or overrides `provider`) names a provider; a paid one also needs a per-run cap
    (STUDIO_PLATES_USD / overrides `max_usd`). Its output is sourcing's manifest and ledger plus the plates, which
    the shot planner and the package stage read in place of sourcing's (`with_plates`)."""
    name = "plates"
    version = "1"
    needs = {"story": StoryOut, "sourcing": SourcingOut}
    output = PlatesOut
    contract = "sourcing gaps + story -> illustration plates + merged manifest + ledger entries"

    def config(self):
        from ..plates.stage import settings
        st = settings({})
        return {"provider": st["provider"], "cap": st["cap"]}

    def run(self, ctx):
        from ..plates.stage import run_plates
        return run_plates(ctx)


# ---------------------------------------------------------------- diagram

class Diagram(Stage):
    name = "diagram"
    version = "2"  # draft_story first, the solver on what is left
    needs = {"story": StoryOut}
    output = DiagramOut
    paid = True
    contract = "beat sheet (spine + states) -> a validated DiagramSpec (layout rules pass)"

    def run(self, ctx):
        from ..schemas.diagram import DiagramSpec
        if ctx.overrides.get("spec"):
            src = Path(ctx.overrides["spec"])
            try:
                spec = DiagramSpec.model_validate_json(src.read_text())
            except Exception as e:  # noqa: BLE001
                raise StageFailed(f"diagram: {src} is not a valid DiagramSpec: {str(e)[:300]}") from e
            # the renderer's layout rules, here and not three stages later in the shot planner's props check
            from ..schemas.diagram_layout import compile_spec, layout_errors
            errs = layout_errors(compile_spec(spec))
            if errs:
                raise StageFailed(f"diagram: {src} breaks the layout rules: " + "; ".join(errs[:6]))
            dst = ctx.work / "spec.json"
            shutil.copyfile(src, dst)
            return DiagramOut(spec=ctx.artifact(dst))
        story: StoryOut = ctx.inputs["story"]
        if story.beats is None:
            return DiagramOut(notes=["no beat sheet: this episode has no spine diagram"])
        from ..diagrams import draft_spec, draft_story
        from ..llm import OpenRouterLLM
        beats_md = ctx.path(story.beats).read_text() + _issue_notes(ctx)
        # the model writes the diagram's story and code does the geometry (draft_story); the older path, where the
        # model writes coordinates, is the fallback (overrides: {"format": "spec"} to use it first)
        order = [("story", draft_story), ("spec", draft_spec)]
        if ctx.overrides.get("format") == "spec":
            order.reverse()
        budget = float(ctx.overrides.get("budget_usd", 0.25))
        spec, problems, notes = None, ["no draft"], []
        for fmt, draft in order:
            # the saved draft resumes only the same beat sheet and format: a new story never repairs the old story's diagram
            raw = ctx.work / f"draft_raw_{fmt}_{content_key('diagram', beats_md)[:12]}.json"
            resume = json.loads(raw.read_text()) if raw.exists() else None
            try:
                s, p, meta = draft(beats_md, llm=OpenRouterLLM(costs=ctx.ledger), resume=resume, budget_usd=budget)
            except RuntimeError as e:  # the provider refused: try the other path
                notes.append(f"{fmt} draft failed: {str(e)[:200]}")
                continue
            # draft_* sends its requests itself (llm._send), past the client's cost log: its spend is logged here
            if meta.get("usd") and ctx.ledger is not None:
                ctx.ledger.log(agent=f"diagram.{fmt}", model=meta.get("model"), usd=float(meta["usd"]),
                               input_tokens=meta.get("input_tokens"), output_tokens=meta.get("output_tokens"))
            if meta.get("raw") is not None:
                raw.write_text(json.dumps(meta["raw"], indent=1))
            if s is not None and p:
                s, p = _solved(s, p)
            if s is not None and (spec is None or len(p) < len(problems)):
                spec, problems = s, p
            notes.append(f"{fmt} draft: {'passes every rule' if s is not None and not p else f'{len(p)} problems left'}"
                         f" (${meta.get('usd', 0):.3f})")
            if spec is not None and not problems:
                break
        if spec is None:
            return DiagramOut(status=NEEDS_REPAIR, reasons=["diagram draft did not validate"] + problems[:10],
                              problems=problems, notes=notes)
        if problems:  # a spec that breaks the layout rules crashes the shot planner three stages later
            return DiagramOut(status=NEEDS_REPAIR, problems=problems,
                              reasons=["the drafted diagram breaks the layout rules (rerun --from diagram, or provide "
                                       "a spec / an empty diagram)"] + problems[:10], notes=notes)
        dst = ctx.work / "spec.json"
        dst.write_text(spec.model_dump_json(by_alias=True, exclude_none=True, indent=1))
        return DiagramOut(spec=ctx.artifact(dst), problems=problems, notes=notes)


def _solved(spec, problems: list[str]):
    """The layout solver (diagram_story.solve: words grow, collisions push apart, cut words pull in) on a draft that
    still breaks rules; its result is re-validated and kept only when it leaves fewer problems."""
    from ..diagram_story import solve
    from ..diagrams import validate_draft
    try:
        solved, _ = solve(spec)
        s2, p2 = validate_draft(solved.model_dump(by_alias=True, exclude_none=True))
    except Exception:  # noqa: BLE001 - the solver is a bonus: the unsolved draft stands
        return spec, problems
    return (s2, p2) if s2 is not None and len(p2) < len(problems) else (spec, problems)


# ---------------------------------------------------------------- shot planner and plan (studio/planner)

class Shots(Stage):
    """The shot planner (docs/audit/VISUAL_AUDIT.md §4.2): visual units from words.json, intent extraction,
    candidate moves with eligibility and relevance, beam search with variety budgets and continuity bonuses,
    realised syncs, and a reason per shot. Inputs below; output a ShotPlan. Send-backs from QC (asset reuse,
    template repetition, number sync, shot length) arrive in ctx.issues."""
    name = "shots"
    version = "1"
    # plates: a need, so every run reaches it (a no-op without STUDIO_PLATES); a want is run only when needed
    needs = {"story": StoryOut, "tts": VoiceOut, "sourcing": SourcingOut, "diagram": DiagramOut, "plates": PlatesOut}
    wants = {"factcheck": FactGateOut}   # the locked narration (what words.json was recorded from)
    output = ShotPlanOut
    contract = ("ShotPlan from story (beats, roles), words.json, facts/evidence, sourcing manifest, diagram spec, "
                "style library and channel bible (VISUAL_AUDIT §4.2)")

    def run(self, ctx):
        from ..planner.stage import run_shots
        from ..plates.stage import with_plates
        return run_shots(with_plates(ctx))


class Plan(Stage):
    """ShotPlan -> RenderPlan: stage placement, treatment, captions, chapters, edit grammar (carries, sequences,
    transitions), the score and the mixed audio. Writes media into the run's own public dir."""
    name = "plan"
    version = "1"
    needs = {"shots": ShotPlanOut, "tts": VoiceOut}
    wants = {"sourcing": SourcingOut, "diagram": DiagramOut}
    output = PlanOut
    contract = "ShotPlan + words + assets -> RenderPlan JSON in <run>/public, mixed audio"

    def run(self, ctx):
        from ..planner.stage import run_plan
        return run_plan(ctx)


# ---------------------------------------------------------------- render

class Render(Stage):
    name = "render"
    version = "1"
    needs = {"plan": PlanOut}
    output = RenderOut
    contract = "RenderPlan -> MP4 via per-beat segments (content-cached), ffmpeg concat, audio muxed once"

    def config(self):
        from .segments import SEGMENT_VERSION, bundle_hash
        return {"bundle": bundle_hash(), "segment_version": SEGMENT_VERSION}

    def key_extra(self, inputs, run_dir):
        """The media the plan puts on screen: PlanOut names the public dir but not its files, so a re-sourced
        picture under the same name would otherwise reuse the old video."""
        plan = inputs.get("plan")
        if plan is None:
            return {}
        return {"media": plan_media_shas(plan.render_plan.resolve(run_dir), Path(plan.public_dir))}

    def run(self, ctx):
        from .segments import render_segmented
        plan: PlanOut = ctx.inputs["plan"]
        _, missing = plan_media(ctx.path(plan.render_plan), Path(plan.public_dir))
        if missing:  # a frame with a hole in it is never rendered
            raise StageFailed(f"render: the plan names media missing from its public dir: {missing[:10]}")
        out = ctx.work / "video.mp4"
        fps = int(json.loads(ctx.path(plan.render_plan).read_text())["fps"])
        # a QC join finding (seam_join) re-renders the segments around the bad frame instead of reusing them
        refresh = [round(i.at_seconds * fps) for i in ctx.issues if i.check == "seam_join" and i.at_seconds is not None]
        rep = render_segmented(ctx.path(plan.render_plan), Path(plan.public_dir), out,
                               audio=ctx.path(plan.audio) if plan.audio else None,
                               concurrency=ctx.overrides.get("concurrency"), crf=int(ctx.overrides.get("crf", 18)),
                               say=ctx.say, refresh=refresh)
        (ctx.work / "segments.json").write_text(json.dumps({**rep.summary(), "timings": rep.timings,
                                                            "segments": [s.__dict__ for s in rep.segments]}, indent=1))
        notes = [f"join re-rendered: {', '.join(rep.rejoined)}"] if rep.rejoined else []
        notes += [f"bad join left: {f['detail']}" for f in rep.seam_findings]
        return RenderOut(video=ctx.artifact(out), segments=len(rep.segments), rendered=len(rep.rendered),
                         reused=len(rep.reused), seconds=round(rep.seconds, 1), notes=notes)


# ---------------------------------------------------------------- QC

# Which stage owns the fix for each cut_qc check. None = reported, not routed.
# A finding whose fix is another shot goes to the shot planner, which turns it into repair constraints
# (studio/planner/repair.py); one the realisation can clear (captions, the first frame, the tail) goes to the plan
# stage (planner/stage.plan_repairs), which passes anything it cannot clear on to the shot planner.
CHECK_OWNER = {
    "asset_reuse": "shots", "visual_reuse": "shots", "too_short": "shots", "document_hold": "shots",
    "number_sync": "shots", "template_repetition": "shots",
    "empty_graphic": "shots", "blank_entry": "shots", "legibility": "shots", "skinny_bars": "shots",
    "graphic_fill": "shots", "motion_artifacts": "shots",
    # the pixel checks (studio/editorial/pixel_qc.py): measured on the frames, so news to the planner. The plan
    # lint's budget checks (variety_*, hero_spacing, hold_cap, back_to_back, text_repeat, term_sync,
    # figure_spoiler) are not routed: the planner runs the same lint on the same plan before it ships it, so what
    # QC finds there the search already relaxed and reported (ShotPlan.violations, sourcing requests)
    "darkspace": "shots", "static_hold": "shots", "change_cadence": "shots", "monotony_window": "shots",
    "diagram_no_change": "shots",
    "captions": "plan", "caption_sync": "plan", "caption_gap": "plan", "caption_reading": "plan",
    "black_open": "plan", "silent_tail": "plan",
    "seam_join": "render",   # a bad frame at a segment join: the segments either side render again
    "script_drift": "tts",
    # blank_cut (a card whose cut frame is near-empty) is not routed: the component draws the cut frame, so a
    # re-plan cannot fix it; it is reported for the renderer's owner, worst first (qc_report.rank)
}
from ..editorial.geometry_qc import OWNER as _GEO_OWNER  # noqa: E402

CHECK_OWNER.update(_GEO_OWNER)   # text_* (geometry_qc): the shot's graphic is re-planned
# era_mismatch (era_qc): a placed picture from another era is banned at its unit and the shot re-planned. Its minor
# grade (undated, saturated colour) is a hint, not evidence: reported, never routed.
CHECK_OWNER["era_mismatch"] = "shots"
UNROUTED_MINOR = {"era_mismatch"}


def _owner(f, route: bool) -> str | None:
    """The stage a finding is sent back to (None: reported only)."""
    if not route or (f.check in UNROUTED_MINOR and f.severity == "minor"):
        return None
    return CHECK_OWNER.get(f.check)
SEVERITY = {"critical": "blocker", "major": "major", "minor": "minor"}


class QC(Stage):
    name = "qc"
    needs = {"render": RenderOut, "plan": PlanOut}
    wants = {"tts": VoiceOut}
    output = QCOut
    contract = "video + plan -> findings, each routed to the stage that owns the fix"

    def run(self, ctx):
        from ..editorial.cut_qc import Finding, check_cut
        plan: PlanOut = ctx.inputs["plan"]
        video: RenderOut = ctx.inputs["render"]
        voice: VoiceOut | None = ctx.input("tts")
        # the renderer's own geometry (studio/editorial/geometry_qc.py): every drawn word's glyph boxes and what the
        # browser paints over and under them, at each graphic beat's settled frame. Pixel checks on a downscaled
        # cut cannot see a line through a stamp's first letter ("$USPENDED"); this can. Never sinks QC.
        lay_json, geo_found = None, []
        if ctx.overrides.get("geometry", True):
            try:
                from ..editorial.geometry_qc import geometry_findings, run_geometry
                _, geo, secs = run_geometry(ctx.path(plan.render_plan), ctx.work / "geometry",
                                            public=Path(plan.public_dir))
                lay = ctx.work / "geometry" / "layout_probe.json"
                lay_json = lay if lay.exists() else None
                geo_found = geometry_findings(json.loads(ctx.path(plan.render_plan).read_text()), geo)
                ctx.say(f"geometry probe: {len(geo_found)} finding(s) in {secs:.0f}s")
            except Exception as e:  # noqa: BLE001
                geo_found = [Finding("geometry_probe", 0.0, f"geometry probe did not run: {e}"[:300],
                                     "check renderer/layout.mjs --geometry", "minor")]
        try:  # placed pictures whose own era evidence contradicts the film's era (studio/editorial/era_qc.py)
            from ..editorial.era_qc import era_findings_for_run
            geo_found += era_findings_for_run(ctx.path(plan.render_plan), Path(plan.public_dir), ctx.run_dir)
        except Exception as e:  # noqa: BLE001 - never sinks QC
            geo_found.append(Finding("era_probe", 0.0, f"era check did not run: {e}"[:300],
                                     "check studio/editorial/era_qc.py", "minor"))
        found = check_cut(ctx.path(plan.render_plan), ctx.path(video.video),
                          ctx.path(plan.audio) if plan.audio else None,
                          words_json=ctx.path(voice.words) if voice else None, public_dir=Path(plan.public_dir),
                          ocr=bool(ctx.overrides.get("ocr", False)), layout_json=lay_json) + geo_found
        route = ctx.overrides.get("route", True)
        issues = [SendBack(check=f.check, severity=SEVERITY.get(f.severity, "minor"), message=f.detail[:400],
                           send_back_to=_owner(f, route), beat_id=f.beat or None,
                           at_seconds=f.at, repair=f.fix) for f in found]
        ignore = set(ctx.overrides.get("ignore", []))
        issues = [i for i in issues if i.check not in ignore]
        rep = ctx.work / "qc_report.json"
        # the report folds a root cause said many times (back_to_back, hero_spacing) into one summary; `issues`
        # stay one per beat, since the shot planner's repair reads one beat id per send-back
        from ..editorial.plan_lint import fold_root_causes
        folded = [f for f in fold_root_causes(found) if f.check not in ignore]
        rep.write_text(json.dumps([SendBack(check=f.check, severity=SEVERITY.get(f.severity, "minor"),
                                            message=f.detail[:400], send_back_to=None if f.data.get("folded") else _owner(f, route), beat_id=f.beat or None,
                                            at_seconds=f.at, repair=f.fix).model_dump() for f in folded], indent=1))
        counts: dict[str, int] = {}
        for i in issues:
            counts[i.severity] = counts.get(i.severity, 0) + 1
        return QCOut(report=ctx.artifact(rep), counts=counts, issues=issues)


# ---------------------------------------------------------------- package

class Package(Stage):
    name = "package"
    needs = {"render": RenderOut, "qc": QCOut}
    wants = {"plan": PlanOut, "tts": VoiceOut, "sourcing": SourcingOut, "story": StoryOut, "factcheck": FactGateOut,
             "plates": PlatesOut}
    output = PackageOut
    contract = "the publish folder: MP4, SRT, credits, QC report, description with chapters (thumbnail: next)"

    def run(self, ctx):
        from ..plates.stage import with_plates
        ctx = with_plates(ctx)   # the plates' ledger and credits are sourcing's plus the plates
        plan_in: PlanOut | None = ctx.input("plan")
        if plan_in is not None:
            bad = rights_problems(ctx, plan_in, ctx.input("tts"), ctx.input("sourcing"))
            if bad:  # nothing is packaged for publishing with an unlicensed asset in it
                return PackageOut(status=NEEDS_REPAIR, dir="", reasons=["rights: " + b for b in bad[:20]])
        d = ctx.run_dir / "package"
        d.mkdir(parents=True, exist_ok=True)
        rid = ctx.run_dir.name
        files = []
        video: RenderOut = ctx.inputs["render"]
        mp4 = d / f"{rid}.mp4"
        shutil.copyfile(ctx.path(video.video), mp4)
        files.append(mp4)
        qc: QCOut = ctx.inputs["qc"]
        if qc.report:
            files.append(Path(shutil.copyfile(ctx.path(qc.report), d / "qc_report.json")))
        voice: VoiceOut | None = ctx.input("tts")
        if voice:
            from ..render import clean_srt
            from ..schemas.voice import WordAlignment
            srt = d / f"{rid}.srt"
            srt.write_text(clean_srt(WordAlignment.model_validate_json(ctx.path(voice.words).read_text())))
            files.append(srt)
        src: SourcingOut | None = ctx.input("sourcing")
        if src and src.root and (ctx.run_dir / src.root / "credits_draft.txt").exists():
            files.append(Path(shutil.copyfile(ctx.run_dir / src.root / "credits_draft.txt", d / "credits.txt")))
        plan: PlanOut | None = ctx.input("plan")
        desc = [f"# {(ctx.input('story').title if ctx.input('story') else '') or ctx.topic or rid}", ""]
        if plan:
            p = json.loads(ctx.path(plan.render_plan).read_text())
            chapters = ((p.get("stage") or {}).get("chapters") or [])
            if chapters:
                desc += ["Chapters"] + [f"{_ts(c['start_frame'] / p['fps'])} {c['label']}" for c in chapters] + [""]
        desc.append("Thumbnail: the packaging stage (CODE_AUDIT #15) is not wired yet.")
        unchecked = fact_gate_state(ctx.input("factcheck"))
        notes = []
        if unchecked["state"] != "LOCKED":
            # a package built without a locked fact gate is marked where a person will see it: a file at the top
            # of the folder and the first line of the description
            why = unchecked["detail"]
            (d / "UNCHECKED.txt").write_text(f"NOT FOR PUBLISHING: the fact gate {why}.\n")
            files.append(d / "UNCHECKED.txt")
            desc = [f"> UNCHECKED, NOT FOR PUBLISHING: the fact gate {why}.", ""] + desc
            notes.append(f"UNCHECKED: the fact gate {why}")
        (d / "description.md").write_text("\n".join(desc) + "\n")
        files.append(d / "description.md")
        return PackageOut(dir=str(d.relative_to(ctx.run_dir)), files=[ctx.artifact(f) for f in files], notes=notes)


# ---------------------------------------------------------------- media and rights (render, package)

MEDIA_REF = re.compile(r'"((?:[\w.-]+/)*[\w.-]+\.(?:jpe?g|png|webp|gif|svg|mp4|mov|webm|wav|mp3|m4a|aac|flac))"', re.I)


def plan_media(plan_json: Path, public: Path) -> tuple[list[str], list[str]]:
    """(present, missing): the media files the render plan names, relative to its public dir (fonts and map data aside)."""
    refs = sorted({r for r in MEDIA_REF.findall(Path(plan_json).read_text()) if not r.startswith(("fonts/", "geo/", "http"))})
    present = [r for r in refs if (public / r).is_file()]
    return present, [r for r in refs if r not in present]


def plan_media_shas(plan_json: Path, public: Path) -> dict[str, str]:
    from ..cache import file_sha
    present, missing = plan_media(plan_json, public)
    return {**{r: file_sha(public / r) for r in present}, **{r: "missing" for r in missing}}


def rights_problems(ctx, plan: PlanOut, voice: VoiceOut | None, src: SourcingOut | None) -> list[str]:
    """Every picture, clip or music take the cut uses needs a rights-ledger entry: the sourcing ledger
    (license_status confirmed), the score's ledger, or a ledger JSON the overrides name (`ledgers`). The run's own
    narration needs none."""
    from ..schemas.ledger import LedgerEntry
    plan_json = ctx.path(plan.render_plan)
    used, _ = plan_media(plan_json, Path(plan.public_dir))
    ok: set[str] = set()
    problems: list[str] = []
    entries: list[LedgerEntry] = []
    if src is not None and src.ledger is not None:
        entries += [LedgerEntry.model_validate(e) for e in json.loads(ctx.path(src.ledger).read_text())]
    for f in ctx.overrides.get("ledgers") or []:
        entries += [LedgerEntry.model_validate(e) for e in json.loads(Path(f).read_text())]
    for e in entries:
        if e.license_status in (None, "confirmed"):
            ok.add(Path(e.asset_uri).name)
        else:
            problems.append(f"{Path(e.asset_uri).name}: licence is {e.license_status!r}, not confirmed")
    music = False
    db = plan_json.parent / "score" / "ledger.db"
    if db.exists():
        from ..db import connect
        from ..ledger import RightsLedger
        vid = json.loads(plan_json.read_text()).get("video_id", "")
        takes = {Path(e.asset_uri).name for e in RightsLedger(connect(db)).for_video(vid)}
        ok |= takes
        music = bool(takes)
    narration = {Path(voice.vo.path).name} if voice else set()
    for r in used:
        name = Path(r).name
        if name in narration or (name == "mix.wav" and (music or not db.exists())):
            continue  # the run's own voice; the mix of it with ledgered takes
        if name not in ok:
            problems.append(f"{r}: on screen or on the soundtrack with no rights-ledger entry")
    return problems


def fact_gate_state(gate: FactGateOut | None) -> dict:
    """LOCKED, SKIPPED (the dev override, with its reason) or NOT_RUN / NOT_LOCKED, with a phrase for people."""
    if gate is None:
        return {"state": "NOT_RUN", "detail": "did not run in this run"}
    if gate.skipped:
        return {"state": "SKIPPED", "detail": f"was skipped by a dev override ({gate.skipped})"}
    if not gate.locked:
        return {"state": "NOT_LOCKED", "detail": "did not lock the script"}
    return {"state": "LOCKED", "detail": "locked the script"}


def _ts(s: float) -> str:
    s = int(s)
    return f"{s // 60}:{s % 60:02d}" if s < 3600 else f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


def target_dag() -> DAG:
    return DAG([Angle(), Story(), FactGate(), Voice(), Sourcing(), Plates(), Diagram(), Shots(), Plan(), Render(), QC(),
                Package()])


STAGES = tuple(target_dag().order)
