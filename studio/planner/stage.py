"""The shot planner as two stages of `python -m studio run` (studio/run/pipeline.py: `shots` and `plan`).

shots: story (script, display, beats, facts, directed script) + tts (words) + sourcing (manifest) + diagram (spec)
       -> ShotPlan JSON (+ a readable shot list). Scarcity the planner could not plan around (no real picture or
       footage left for a stretch) comes back as a send-back to `sourcing`.
plan:  ShotPlan -> RenderPlan JSON with its media in <run>/plan/public, the narration as the audio.

Overrides (`studio run --set shots.<key>=...`): captures (evidence captures dir), sources (sources.json), plates
(house plates dir), diagram_model ("money_pipe" for the coded Money Pipe), labels (true: the model label pass),
beam, repair_rounds.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from ..run.contracts import PlanOut, ShotPlan, ShotPlanOut
from .inputs import (build_evidence, load_lab_episode, load_manifest, load_directed_episode, parse_facts,
                     spine_model)
from .plan import plan_shots, realize, shotlist_md


def _words_json(ctx, tts) -> Path:
    from ..editorial.cut_qc import load_words
    words = load_words(ctx.path(tts.words))
    dst = ctx.work / "words.json"
    dst.write_text(json.dumps([[w, a, b] for w, a, b in words]))
    return dst


def inputs_from_run(ctx):
    """The planner's Inputs from the upstream stage outputs (and the overrides above)."""
    story = ctx.inputs["story"]
    tts = ctx.inputs["tts"]
    src = ctx.input("sourcing") if hasattr(ctx, "input") else ctx.inputs.get("sourcing")
    dg = ctx.input("diagram") if hasattr(ctx, "input") else ctx.inputs.get("diagram")
    ov = ctx.overrides or {}
    manifests = []
    if src is not None and src.manifest is not None:
        manifests.append(ctx.path(src.manifest))
    spec = json.loads(ctx.path(dg.spec).read_text()) if dg is not None and dg.spec is not None else None
    diagram = ov.get("diagram_model") or spec
    words_json = _words_json(ctx, tts)
    video_id = ov.get("video_id") or ctx.topic or story.title or "episode"
    cache_dir = ctx.work / "cache"
    if story.directed is not None and not ov.get("lab_format"):
        from .inputs import load_words, money_pipe_model
        directed = json.loads(ctx.path(story.directed).read_text())
        facts, keys = parse_facts(ctx.path(story.facts).read_text()) if story.facts else ([], {})
        sources = json.loads(Path(ov["sources"]).read_text()) if ov.get("sources") else {}
        evidence = build_evidence(facts, keys, Path(ov["captures"]) if ov.get("captures") else None, sources)
        assets = [a for m in manifests for a in load_manifest(m, cache_dir=cache_dir)]
        dm = money_pipe_model() if diagram == "money_pipe" else (spine_model(diagram) if isinstance(diagram, dict) else None)
        return load_directed_episode(directed, load_words(words_json), video_id=video_id, assets=assets,
                                     evidence=evidence, facts=facts, diagram=dm)
    lab = ctx.work / "lab"
    lab.mkdir(parents=True, exist_ok=True)
    for name, a in (("final.txt", story.script), ("final_display.txt", story.display), ("beats.md", story.beats),
                    ("facts.md", story.facts)):
        if a is not None:
            shutil.copyfile(ctx.path(a), lab / name)
    return load_lab_episode(lab, ctx.work, video_id=video_id, title=story.title or video_id, manifests=manifests,
                            plates=Path(ov["plates"]) if ov.get("plates") else None,
                            captures=Path(ov["captures"]) if ov.get("captures") else None,
                            sources=Path(ov["sources"]) if ov.get("sources") else None,
                            diagram=diagram, cache_dir=cache_dir)


def run_shots(ctx) -> ShotPlanOut:
    from ..editorial.cut_qc import load_words
    from ..run.stage import StageFailed
    tts = ctx.inputs["tts"]
    inp = inputs_from_run(ctx) if load_words(ctx.path(tts.words)) else None
    if inp is None or not inp.words or not inp.sentences:
        raise StageFailed("shots: no word timings to plan against (tts produced no words, or the script did not "
                          "align to them)")
    ov = ctx.overrides or {}
    llm = None
    if ov.get("labels"):
        from ..llm import OpenRouterLLM
        llm = OpenRouterLLM(costs=ctx.ledger)
    sp, rep = plan_shots(inp, beam=int(ov.get("beam", 16)), repair_rounds=int(ov.get("repair_rounds", 3)), llm=llm,
                         say=ctx.say)
    out = ctx.work / "shotplan.json"
    out.write_text(sp.model_dump_json(indent=1))
    (ctx.work / "shotlist.md").write_text(shotlist_md(sp))
    notes = [f"{len(sp.shots)} shots; lint majors {sp.stats.get('lint', {}).get('major')}; "
             f"{len(sp.violations)} relaxed constraints; {len(sp.sendbacks)} sourcing requests"]
    return ShotPlanOut(plan=ctx.artifact(out), shots=len(sp.shots), issues=list(sp.sendbacks), notes=notes)


def run_plan(ctx) -> PlanOut:
    shots: ShotPlanOut = ctx.inputs["shots"]
    tts = ctx.inputs["tts"]
    sp = ShotPlan.model_validate_json(ctx.path(shots.plan).read_text())
    pub = ctx.work / "public"
    (pub / "a").mkdir(parents=True, exist_ok=True)
    vo = ctx.path(tts.vo)
    shutil.copyfile(vo, pub / "a" / vo.name)
    fonts = Path(__file__).resolve().parents[2] / "renderer" / "public" / "fonts"
    if fonts.is_dir() and not (pub / "fonts").exists():
        shutil.copytree(fonts, pub / "fonts")
    rp = realize(sp, pub, audio=f"a/{vo.name}")
    audio = pub / "a" / vo.name
    ov = ctx.overrides or {}
    if ov.get("score", True):
        # the score and the master: cue sheet from this plan, takes from the music library (no generation)
        from ..editorial.cut_qc import load_words
        from ..schemas.render_plan import RenderAudio
        from .scoring import score_plan
        spec = None
        if ov.get("score_sections"):
            spec = json.loads(Path(ov["score_sections"]).read_text())
        try:
            res = score_plan(json.loads(rp.model_dump_json()), vo, load_words(ctx.path(tts.words)), ctx.work / "score",
                             chapters=[(c[0], c[1]) for c in sp.chapters], spec=spec,
                             style=ov.get("score_style", "noir_ledger"), video_id=sp.video_id, say=ctx.say)
        except Exception as e:  # noqa: BLE001 (the VO alone still makes a cut; the reason is in the notes)
            ctx.say(f"score: failed ({type(e).__name__}: {str(e)[:120]}); the VO ships alone")
            res = None
        if res and res.get("mix"):
            shutil.copyfile(res["mix"], pub / "a" / "mix.wav")
            audio = pub / "a" / "mix.wav"
            rp.audio = [RenderAudio(src="a/mix.wav")]
    out = ctx.work / "plan.json"
    out.write_text(rp.model_dump_json(indent=1))
    return PlanOut(render_plan=ctx.artifact(out), public_dir=str(pub), audio=ctx.artifact(audio),
                   duration_s=sp.duration_s)


__all__ = ["inputs_from_run", "run_shots", "run_plan"]
