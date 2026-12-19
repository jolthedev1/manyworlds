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
                     sequence_titles, spine_model)
from .plan import plan_shots, realize, shotlist_md


def _words_json(ctx, tts) -> Path:
    from ..editorial.cut_qc import load_words
    words = load_words(ctx.path(tts.words))
    dst = ctx.work / "words.json"
    dst.write_text(json.dumps([[w, a, b] for w, a, b in words]))
    return dst


def locked_script(ctx, gate) -> Path | None:
    """The narration the fact gate locked (FactGateOut.script), when the gate ran and locked a text."""
    if gate is None or not getattr(gate, "locked", False) or getattr(gate, "script", None) is None:
        return None
    p = ctx.path(gate.script)
    return p if p.exists() else None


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
        dpath = ctx.path(story.directed)
        directed = json.loads(dpath.read_text())
        apath = dpath.parent / "architecture.json"
        titles = sequence_titles(json.loads(apath.read_text())) if apath.exists() else {}
        facts, keys = parse_facts(ctx.path(story.facts).read_text()) if story.facts else ([], {})
        sources = json.loads(Path(ov["sources"]).read_text()) if ov.get("sources") else {}
        evidence = build_evidence(facts, keys, Path(ov["captures"]) if ov.get("captures") else None, sources)
        assets = [a for m in manifests for a in load_manifest(m, cache_dir=cache_dir)]
        assets = in_era(assets, manifests, getattr(ctx, "run_dir", None), say=getattr(ctx, "say", None))
        dm = money_pipe_model() if diagram == "money_pipe" else (spine_model(diagram) if isinstance(diagram, dict) else None)
        return load_directed_episode(directed, load_words(words_json), video_id=video_id, assets=assets,
                                     evidence=evidence, facts=facts, diagram=dm, titles=titles)
    lab = ctx.work / "lab"
    lab.mkdir(parents=True, exist_ok=True)
    for name, a in (("final.txt", story.script), ("final_display.txt", story.display), ("beats.md", story.beats),
                    ("facts.md", story.facts)):
        if a is not None:
            shutil.copyfile(ctx.path(a), lab / name)
    # the voice recorded the text the fact gate LOCKED (words.json), which may differ from the story's draft: plan
    # against the locked text, and when it differs, show it too (the draft's display text no longer matches it)
    gate = ctx.input("factcheck") if hasattr(ctx, "input") else ctx.inputs.get("factcheck")
    locked = locked_script(ctx, gate)
    if locked is not None:
        text = locked.read_text()
        if story.script is None or ctx.path(story.script).read_text().strip() != text.strip():
            (lab / "final.txt").write_text(text)
            (lab / "final_display.txt").write_text(text)
    return load_lab_episode(lab, ctx.work, video_id=video_id, title=story.title or video_id, manifests=manifests,
                            plates=Path(ov["plates"]) if ov.get("plates") else None,
                            captures=Path(ov["captures"]) if ov.get("captures") else None,
                            sources=Path(ov["sources"]) if ov.get("sources") else None,
                            diagram=diagram, cache_dir=cache_dir)


def in_era(assets: list, manifests: list[Path], run_dir: Path | None, say=None) -> list:
    """Pictures whose own era evidence contradicts the film's (studio/editorial/era_qc.py assess: digital,
    colourised, replica, or a year outside the window) never reach the planner. QC checks the cut for the same
    thing (era_mismatch); refusing them here saves a send-back round per anachronism. Undated pictures stay."""
    from ..editorial.era_qc import assess, film_era_of_run
    rows: list[dict] = []
    for m in manifests:
        try:
            rows += [r for r in json.loads(Path(m).read_text()) if isinstance(r, dict)]
        except (OSError, ValueError):
            continue
    if not rows:
        return assets
    era = film_era_of_run(Path(run_dir), rows) if run_dir is not None else None
    if not era and not any(r.get("era") for r in rows):
        return assets
    bad = {}
    for r in rows:
        got = assess(r, era) if r.get("file") else None
        if got and got[0] in ("critical", "major"):
            bad[Path(r["file"]).name] = got[1]
    keep = [a for a in assets if Path(a.file).name not in bad]
    if say and len(keep) < len(assets):
        say(f"shots: {len(assets) - len(keep)} picture(s) from another era left out: "
            + "; ".join(list(bad.values())[:3]))
    return keep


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
    if ov.get("labels", True):  # figure labels, chart titles, cards from one cheap call per chapter (cap $0.50)
        from ..llm import OpenRouterLLM
        llm = OpenRouterLLM(costs=ctx.ledger)
    issues = [i for i in (ctx.issues or []) if i.send_back_to in (None, "shots")]
    previous = _previous_shots(ctx) if issues else []
    sp, rep = plan_shots(inp, beam=int(ov.get("beam", 16)), repair_rounds=int(ov.get("repair_rounds", 3)), llm=llm,
                         issues=issues, previous=previous, repairs_store=ctx.work / "repairs.json", say=ctx.say)
    out = ctx.work / "shotplan.json"
    out.write_text(sp.model_dump_json(indent=1))
    (ctx.work / "shotlist.md").write_text(shotlist_md(sp))
    lint = sp.stats.get("lint", {})
    fams: dict[str, int] = {}
    for x in sp.shots:
        fams[x.move] = fams.get(x.move, 0) + 1
    top = ", ".join(f"{k} {v}" for k, v in sorted(fams.items(), key=lambda kv: -kv[1])[:4])
    notes = [f"{len(sp.shots)} shots ({top}); unresolved lint majors {lint.get('major')}"
             + (f" ({', '.join(f'{k} {v}' for k, v in sorted(lint.get('by_check', {}).items(), key=lambda kv: -kv[1]))})"
                if lint.get("major") else "")
             + f"; {len(sp.violations)} relaxed constraints; {len(sp.sendbacks)} sourcing requests"]
    if issues:
        changed = _diff(previous, [s.model_dump() for s in sp.shots])
        (ctx.work / "repair_diff.md").write_text(changed + "\n")
        notes.append(f"QC send-back: {len(issues)} finding(s) -> {len(sp.stats.get('repairs', []))} repair "
                     f"constraint(s); {changed.count(chr(10)) + 1 if changed else 0} shot(s) changed")
    return ShotPlanOut(plan=ctx.artifact(out), shots=len(sp.shots), issues=list(sp.sendbacks), notes=notes)


def _previous_shots(ctx) -> list[dict]:
    """The shots of the plan QC saw: this stage's previous output (read before it is overwritten)."""
    prev = getattr(ctx, "previous", None)
    try:
        if prev is not None and getattr(prev, "plan", None) is not None:
            return [s.model_dump() for s in ShotPlan.model_validate_json(ctx.path(prev.plan).read_text()).shots]
    except (OSError, ValueError):
        pass
    return []


def _diff(before: list[dict], after: list[dict]) -> str:
    """One line per unit whose shot changed: `u003: photo_print photo:x -> photo_prop photo:y`."""
    old = {s.get("id"): s for s in before}
    lines = []
    for s in after:
        o = old.get(s["id"])
        a = f"{s['move']} {s.get('asset') or s.get('component') or ''}".strip()
        b = f"{o['move']} {o.get('asset') or o.get('component') or ''}".strip() if o else "(none)"
        if a != b or (o and round(o["start"], 2) != round(s["start"], 2)):
            lines.append(f"{s['id']}: {b} -> {a}")
    return "\n".join(lines)


# The renderer's own static data that components load with staticFile() whatever the plan says: the vendored fonts
# (fonts.ts) and the map data (kit/geo/data.ts: world, regions, airports). A render's public dir is the run's own,
# so it needs a copy (was: the first Map Room insert in a real run failed the render with geo/world.json: HTTP 404).
SHARED_STATIC = ("fonts", "geo")


def shared_static(pub: Path) -> None:
    root = Path(__file__).resolve().parents[2] / "renderer" / "public"
    for d in SHARED_STATIC:
        if (root / d).is_dir():
            # merged, not skipped when present: a run made before an asset was added (geo/d10, the 1:10m map tiles)
            # gets it on its next plan
            shutil.copytree(root / d, pub / d, dirs_exist_ok=True)


def run_plan(ctx) -> PlanOut:
    shots: ShotPlanOut = ctx.inputs["shots"]
    tts = ctx.inputs["tts"]
    sp = ShotPlan.model_validate_json(ctx.path(shots.plan).read_text())
    pub = ctx.work / "public"
    (pub / "a").mkdir(parents=True, exist_ok=True)
    vo = ctx.path(tts.vo)
    shutil.copyfile(vo, pub / "a" / vo.name)
    shared_static(pub)
    fixes, escalate, notes = plan_repairs(ctx, sp)
    rp = realize(sp, pub, audio=f"a/{vo.name}", repairs=fixes)
    audio = pub / "a" / vo.name
    ov = ctx.overrides or {}
    if ov.get("score", True) or "score_tail" in fixes:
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
                   duration_s=sp.duration_s, issues=escalate, notes=notes)


def plan_repairs(ctx, sp: ShotPlan) -> tuple[set[str], list, list[str]]:
    """The plan stage's answer to its send-backs: (realisation repairs, issues escalated to the shot planner, notes).

    A finding the realisation can clear (captions, the first frame, a silent tail) becomes a repair in `realize`.
    A finding about a shot's content (a graphic that reads badly, a picture) needs a different shot: it goes on to
    `shots`, once. When the shot QC flagged has changed since (the planner already answered), it is not escalated
    again; QC checks the new cut."""
    from ..run.contracts import SendBack
    from .plan import REALIZE_REPAIRS
    fixes: set[str] = set()
    escalate, notes = [], []
    prev_beats = _previous_beats(ctx)
    by_id = {s.id: s for s in sp.shots}
    for i in ctx.issues or []:
        if i.check in REALIZE_REPAIRS:
            fixes.add(REALIZE_REPAIRS[i.check])
            notes.append(f"QC {i.check}: realisation repair {REALIZE_REPAIRS[i.check]}")
        elif i.check == "silent_tail":
            fixes.add("score_tail")
            notes.append("QC silent_tail: the score runs under the end card")
        else:
            s = by_id.get(i.beat_id or "")
            if s is not None and prev_beats.get(s.id) not in (None, _sig(s)):
                notes.append(f"QC {i.check} at {s.id}: the shot planner already replaced the shot")
                continue
            escalate.append(SendBack(check=i.check, severity=i.severity, message=i.message, send_back_to="shots",
                                     beat_id=i.beat_id, at_seconds=i.at_seconds, repair=i.repair))
            notes.append(f"QC {i.check}: needs another shot, sent on to the shot planner")
    if ctx.issues:
        (ctx.work / "shot_sigs.json").write_text(json.dumps({s.id: _sig(s) for s in sp.shots}))
    return fixes, escalate, notes


def _sig(s) -> str:
    return json.dumps([s.move, s.component, s.asset, s.props], sort_keys=True, default=str)


def _previous_beats(ctx) -> dict:
    f = ctx.work / "shot_sigs.json"
    try:
        return json.loads(f.read_text()) if f.exists() else {}
    except ValueError:
        return {}


__all__ = ["inputs_from_run", "run_shots", "run_plan"]
