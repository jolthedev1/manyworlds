"""The target pipeline: the stage list `studio run` executes, with adapters for the stages that work today and
contract stubs for the ones still being built.

    angle -> story -> factcheck -> tts -> sourcing -> diagram -> shots -> plan -> render -> qc -> package

| stage     | today                                                         | contract (output)  |
|-----------|---------------------------------------------------------------|--------------------|
| angle     | script_engine.angle.AngleStage (or a brief in the overrides)   | AngleOut           |
| story     | v4 Story Engine (studio.story.engine.run_story) when present, | StoryOut           |
|           | else script_engine.author.ScriptStage                         |                    |
| factcheck | factcheck.run_gate; blockers are SENT BACK to story           | FactGateOut        |
| tts       | agents.voice.run_voice over the locked script                 | VoiceOut           |
| sourcing  | sourcing.real_library.RealLibraryStage (needs from overrides) | SourcingOut        |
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
from .orchestrator import DAG
from .stage import NotBuilt, Stage, StageContext, StageFailed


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
        if ctx.overrides.get("brief"):
            return AngleOut(topic=ctx.topic, brief=str(ctx.overrides["brief"]), title=ctx.overrides.get("title", ""))
        from ..script_engine.angle import AngleStage, decision_brief
        roles, llm, search = _script_engine(ctx)
        d = AngleStage(llm, search, roles, ctx.ledger, ctx.work).run(ctx.topic)
        f = ctx.work / "angle.json"
        if not f.exists():
            f.write_text(d.model_dump_json(indent=1))
        return AngleOut(topic=ctx.topic, angle_id=d.chosen.id, title=d.chosen.title, brief=decision_brief(d),
                        decision=ctx.artifact(f))


# ---------------------------------------------------------------- story

class Story(Stage):
    """The v4 Story Engine's interface (built in studio/story/): a module `studio.story.engine` exposing

        run_story(topic: str, brief: str, out: Path, ledger: StageLedger, *, notes: list[str]) -> dict
          {"status": READY | NEEDS_REPAIR | ..., "reasons": [...], "title": str,
           "script": Path (final.txt), "display": Path | None, "directed": Path (DirectedScriptV4 JSON) | None,
           "facts": Path | None, "beats": Path | None}

    engine = "v4" requires it, "script_engine" uses the single-author loop, "auto" (default) prefers v4."""
    name = "story"
    version = "1"
    needs = {"angle": AngleOut}
    output = StoryOut
    paid = True
    contract = "brief -> narration (final.txt) + DirectedScriptV4 + facts + beat sheet"

    def config(self):
        return {"pipeline_llm": os.environ.get("STUDIO_PIPELINE_LLM", "openrouter")}

    def run(self, ctx):
        angle: AngleOut = ctx.inputs["angle"]
        engine = ctx.overrides.get("engine", "auto")
        v4 = None
        if engine in ("auto", "v4"):
            try:
                from ..story import engine as v4mod  # type: ignore[attr-defined]
                v4 = getattr(v4mod, "run_story", None)
            except ImportError:
                v4 = None
            if v4 is None and engine == "v4":
                raise NotBuilt("story: the v4 Story Engine has no studio.story.engine.run_story yet "
                               "(engine=script_engine runs the single-author loop)")
        notes = [f"[{i.check}] {i.message}" for i in ctx.issues]
        if v4 is not None:
            r = v4(angle.topic, angle.brief, ctx.work, ctx.ledger, notes=notes)
            return StoryOut(engine="story_v4", status=r.get("status", READY), reasons=r.get("reasons", []),
                            title=r.get("title", angle.title), script=ctx.artifact(r["script"]),
                            display=ctx.artifact(r["display"]) if r.get("display") else None,
                            directed=ctx.artifact(r["directed"]) if r.get("directed") else None,
                            facts=ctx.artifact(r["facts"]) if r.get("facts") else None,
                            beats=ctx.artifact(r["beats"]) if r.get("beats") else None,
                            words=len(Path(r["script"]).read_text().split()))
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
    claim and the fix) instead of ending the run: the orchestrator reruns the story with them attached."""
    name = "factcheck"
    needs = {"story": StoryOut}
    output = FactGateOut
    paid = True
    contract = "script + facts -> LOCKED script (claims verified) or blockers routed to story"

    def run(self, ctx):
        skip = ctx.overrides.get("skip")
        if skip:
            # the dev override: an explicit reason is required, and the run's status and the package carry it
            if not isinstance(skip, str) or not skip.strip():
                raise StageFailed("factcheck: `skip` needs a reason (a non-empty string), e.g. "
                                  "--skip-factcheck 'layout test, not for publishing'")
            return FactGateOut(locked=False, skipped=skip.strip(),
                               notes=[f"UNCHECKED: the fact gate was skipped by a dev override ({skip.strip()})"])
        from ..factcheck.__main__ import run_gate
        story: StoryOut = ctx.inputs["story"]
        roles, llm, search = _script_engine(ctx)
        rep = run_gate(ctx.work, ctx.ledger, roles, llm, search, script=ctx.path(story.script),
                       display=ctx.path(story.display), facts=ctx.path(story.facts))
        final = ctx.work / "final.txt"
        report = next((p for p in (ctx.work / "factcheck.md", ctx.work / "factcheck.json") if p.exists()), None)
        out = FactGateOut(locked=bool(rep.locked), counts=dict(rep.counts or {}),
                          report=ctx.artifact(report) if report else None)
        if rep.locked:
            if final.exists():
                out.notes.append("final.txt is the locked script")
            return out
        if rep.blockers:  # claims the script must change: the story stage owns the fix
            out.issues = [SendBack(check="factcheck", severity="blocker", message=str(b)[:500], send_back_to="story")
                          for b in rep.blockers]
            return out
        out.status = rep.status if rep.status in (BLOCKED, NEEDS_REPAIR, BUDGET_EXHAUSTED) else BLOCKED
        out.reasons = list(rep.blockers) + list(rep.incomplete)
        return out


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
    override, which marks the run and its package UNCHECKED."""
    name = "tts"
    needs = {"story": StoryOut, "factcheck": FactGateOut}
    output = VoiceOut
    paid = True
    contract = "locked script -> vo.wav + words.json (WordAlignment)"

    def config(self):
        return {"tts": os.environ.get("STUDIO_TTS") or ("fish" if os.environ.get("FISH_API_KEY") else "espeak"),
                "aligner": os.environ.get("STUDIO_ALIGNER", "provider")}

    def run(self, ctx):
        from ..agents.voice import run_voice
        from ..providers import tts_provider
        story: StoryOut = ctx.inputs["story"]
        gate: FactGateOut | None = ctx.input("factcheck")
        locked = ctx.run_dir / "stages" / "factcheck" / "work" / "final.txt"
        vid = ctx.run_dir.name
        if story.directed is not None:
            ds = directed_v4_to_directed(json.loads(ctx.path(story.directed).read_text()), vid)
        else:
            text = (locked if gate and gate.locked and locked.exists() else ctx.path(story.script)).read_text()
            ds = script_to_directed(text, story.title, vid)
        res = run_voice(ds, tts_provider(), ctx.work)
        words = ctx.work / "words.json"
        words.write_text(res.alignment.model_dump_json(indent=1))
        out = VoiceOut(vo=ctx.artifact(ctx.work / "vo.wav"), words=ctx.artifact(words), duration=res.alignment.duration)
        out.notes += [f"voice QC: {x}" for x in getattr(res.qc, "issues", [])][:20]
        return out


# ---------------------------------------------------------------- sourcing

class Sourcing(Stage):
    """Real, licensed pictures for the needs: overrides `needs` (YAML/JSON) and/or `visuals` (visuals.md with a
    per-beat Real photo column). With the v4 engine the needs will come from DirectedScriptV4 visuals."""
    name = "sourcing"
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
        if not needs:
            return SourcingOut(notes=["no visual needs given (overrides stages.sourcing.needs / visuals)"])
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
                           notes=[str(e) for e in rep.errors][:30])


# ---------------------------------------------------------------- diagram

class Diagram(Stage):
    name = "diagram"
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
        from ..diagrams import draft_spec
        from ..llm import OpenRouterLLM
        beats_md = ctx.path(story.beats).read_text() + _issue_notes(ctx)
        raw = ctx.work / "draft_raw.json"
        resume = json.loads(raw.read_text()) if raw.exists() else None
        spec, problems, meta = draft_spec(beats_md, llm=OpenRouterLLM(costs=ctx.ledger), resume=resume,
                                          budget_usd=float(ctx.overrides.get("budget_usd", 0.25)))
        if meta.get("raw") is not None:
            raw.write_text(json.dumps(meta["raw"], indent=1))
        if spec is None:
            return DiagramOut(status=NEEDS_REPAIR, reasons=["diagram draft did not validate"] + problems[:10],
                              problems=problems)
        dst = ctx.work / "spec.json"
        dst.write_text(spec.model_dump_json(by_alias=True, exclude_none=True, indent=1))
        return DiagramOut(spec=ctx.artifact(dst), problems=problems)


# ---------------------------------------------------------------- shot planner and plan (studio/planner)

class Shots(Stage):
    """The shot planner (docs/audit/VISUAL_AUDIT.md §4.2): visual units from words.json, intent extraction,
    candidate moves with eligibility and relevance, beam search with variety budgets and continuity bonuses,
    realised syncs, and a reason per shot. Inputs below; output a ShotPlan. Send-backs from QC (asset reuse,
    template repetition, number sync, shot length) arrive in ctx.issues."""
    name = "shots"
    version = "1"
    needs = {"story": StoryOut, "tts": VoiceOut, "sourcing": SourcingOut, "diagram": DiagramOut}
    output = ShotPlanOut
    contract = ("ShotPlan from story (beats, roles), words.json, facts/evidence, sourcing manifest, diagram spec, "
                "style library and channel bible (VISUAL_AUDIT §4.2)")

    def run(self, ctx):
        from ..planner.stage import run_shots
        return run_shots(ctx)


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

    def run(self, ctx):
        from .segments import render_segmented
        plan: PlanOut = ctx.inputs["plan"]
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
}
SEVERITY = {"critical": "blocker", "major": "major", "minor": "minor"}


class QC(Stage):
    name = "qc"
    needs = {"render": RenderOut, "plan": PlanOut}
    wants = {"tts": VoiceOut}
    output = QCOut
    contract = "video + plan -> findings, each routed to the stage that owns the fix"

    def run(self, ctx):
        from ..editorial.cut_qc import check_cut
        plan: PlanOut = ctx.inputs["plan"]
        video: RenderOut = ctx.inputs["render"]
        voice: VoiceOut | None = ctx.input("tts")
        found = check_cut(ctx.path(plan.render_plan), ctx.path(video.video),
                          ctx.path(plan.audio) if plan.audio else None,
                          words_json=ctx.path(voice.words) if voice else None, public_dir=Path(plan.public_dir),
                          ocr=bool(ctx.overrides.get("ocr", False)))
        route = ctx.overrides.get("route", True)
        issues = [SendBack(check=f.check, severity=SEVERITY.get(f.severity, "minor"), message=f.detail[:400],
                           send_back_to=CHECK_OWNER.get(f.check) if route else None, beat_id=f.beat or None,
                           at_seconds=f.at, repair=f.fix) for f in found]
        ignore = set(ctx.overrides.get("ignore", []))
        issues = [i for i in issues if i.check not in ignore]
        rep = ctx.work / "qc_report.json"
        rep.write_text(json.dumps([i.model_dump() for i in issues], indent=1))
        counts: dict[str, int] = {}
        for i in issues:
            counts[i.severity] = counts.get(i.severity, 0) + 1
        return QCOut(report=ctx.artifact(rep), counts=counts, issues=issues)


# ---------------------------------------------------------------- package

class Package(Stage):
    name = "package"
    needs = {"render": RenderOut, "qc": QCOut}
    wants = {"plan": PlanOut, "tts": VoiceOut, "sourcing": SourcingOut, "story": StoryOut, "factcheck": FactGateOut}
    output = PackageOut
    contract = "the publish folder: MP4, SRT, credits, QC report, description with chapters (thumbnail: next)"

    def run(self, ctx):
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
    return DAG([Angle(), Story(), FactGate(), Voice(), Sourcing(), Diagram(), Shots(), Plan(), Render(), QC(), Package()])


STAGES = tuple(target_dag().order)
