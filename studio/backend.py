"""Back end, end to end: directed script -> voice -> shot list -> assets -> sound -> render ->
final QC, with every artifact versioned and every cost logged.

    python -m studio.backend fixtures/airlines_v2 --bible fixtures/channel_business.json --out runs/airlines_v2

Fixture beats are written against text spans, not word indices:
- each beat has "span" (its words, in order);
- inside a beat, sync points, SFX and overlays name the word they land on with "on";
- acts name the beat they start on with "start_beat".
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import time
from pathlib import Path

from .agents.archivist import LocalLibrary
from .agents.assets import AssetContext, produce_assets
from .agents.final_qc import final_qc
from .agents.router import route
from .agents.voice import run_voice
from .audio import mix
from .costlog import CostLog
from .db import connect
from .generated_library import GeneratedLibrary
from .jobqueue import JobQueue
from .ledger import RightsLedger
from .pipeline import VideoStateMachine
from .providers import image_provider, tts_provider, video_provider
from .render import RENDERER, build_plan, clean_srt, render
from .schemas.channel import ChannelBible
from .schemas.qc import Stage
from .schemas.shotlist import ShotList
from .schemas.voice import DirectedScript
from .sourcing.library import MediaLibrary
from .sound import plan_sound, render_sound
from .store import ArtifactStore
from .text import SpanCursor, norm, tokens

ROOT = Path(__file__).resolve().parent.parent


def _word_in(toks: list[str], start: int, end: int, on: str, what: str) -> int:
    want = [norm(w) for w in tokens(on)]
    for k in range(start, end + 1):
        if [norm(w) for w in toks[k:k + len(want)]] == want:
            return k
    raise ValueError(f"{what}: '{on}' not found in words {start}-{end}")


def shotlist_from_spans(spec: dict, script: DirectedScript) -> ShotList:
    toks = tokens(script.plain_text())
    cur = SpanCursor(toks)
    beats, starts = [], {}
    for b in spec["beats"]:
        start, end = cur.take(b["span"])
        starts[b["id"]] = start
        nb = {k: v for k, v in b.items() if k != "span"} | {"words": {"from": start, "to": end}}
        nb["sync"] = [{k: v for k, v in sp.items() if k != "on"} | {"word": _word_in(toks, start, end, sp["on"], b["id"])}
                      for sp in b.get("sync", [])]
        nb["sfx"] = [{k: v for k, v in fx.items() if k != "on"}
                     | ({"at_word": _word_in(toks, start, end, fx["on"], b["id"])} if "on" in fx else {})
                     for fx in b.get("sfx", [])]
        shot = dict(b["shot"])
        shot["graphic_overlays"] = [{k: v for k, v in o.items() if k != "on"}
                                    | ({"at_word": _word_in(toks, start, end, o["on"], b["id"])} if "on" in o else {})
                                    for o in shot.get("graphic_overlays", [])]
        nb["shot"] = shot
        beats.append(nb)
    if not cur.done():
        raise ValueError(f"beats stop at word {cur.pos} of {len(cur.toks)}")
    acts = [{k: v for k, v in a.items() if k != "start_beat"} | {"start_word": starts[a["start_beat"]]}
            for a in spec.get("acts", [])]
    sl = ShotList.model_validate({"video_id": script.video_id, "channel": script.channel,
                                  "vo": {"file": "vo.wav", "alignment": "words.json"},
                                  "music": spec.get("music", []), "acts": acts, "beats": beats})
    return carry_cues(sl, script)


def carry_cues(sl: ShotList, script: DirectedScript) -> ShotList:
    """Copy each script line's SHOW cue onto the beats covering it, unless the beat set its own.

    A line the director split into several beats ("Planes. Engines. Landing slots.") has one cue for all
    of them; a beat there that carries its own direction (a query or searches) keeps it, or every beat of
    the line would hunt for the same picture. Seen live: 'runway approach lights' searched as 'hangar'."""
    from .agents.director import line_ranges
    for a, b, cue in line_ranges(script):
        covering = [bt for bt in sl.beats if bt.words.start <= b and bt.words.end >= a]
        for bt in covering:
            if not cue or bt.visual_cue or bt.cue_override:
                continue
            own = re.split(r",\s*no (?:logos|text)", bt.shot.prompt_or_query or "")[0].strip() or \
                (bt.shot.search[0] if bt.shot.search else "")
            bt.visual_cue = own if (len(covering) > 1 and own) else cue
    return sl


def contact_sheet(video: Path, out: Path, n: int = 12, at: list[float] | None = None) -> Path:
    """n frames tiled 4 wide. By default evenly spaced; pass `at` (seconds) to pick moments."""
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                str(video)], capture_output=True, text=True, check=True).stdout)
    if at is None:
        fps = n / dur
        vf = f"fps={fps:.5f},scale=480:-1,tile=4x{(n + 3) // 4}"
    else:
        n = len(at)
        sel = "+".join(f"eq(n\\,{round(t * 30)})" for t in at)
        vf = f"select='{sel}',scale=480:-1,tile=4x{(n + 3) // 4}"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-vf", vf, "-frames:v", "1",
                    "-vsync", "0", str(out)], check=True)
    return out


def _vision_llm(costs: CostLog):
    """A client for the vision judges, only when a provider is configured (never prompts)."""
    if not (os.environ.get("STUDIO_LLM_PROVIDER") == "openrouter" or os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
            or Path.home().joinpath(".config/anthropic").exists()):
        return None
    from .llm import make_llm
    return make_llm(costs)


COST_CATEGORIES = [("voice_director", None, "voice"), ("generation", "image", "ai_stills"),
                   ("generation", "video_second", "ai_video"), ("sourcing", None, "stock_media"),
                   ("sourcing.", None, "llm_sourcing"), ("qc.", None, "llm_qc")]


def cost_by_category(breakdown: list[dict]) -> dict[str, float]:
    out: dict[str, float] = {}
    for r in breakdown:
        cat = "llm_other"
        for agent, unit, name in COST_CATEGORIES:
            if (r["agent"] == agent or (agent.endswith(".") and r["agent"].startswith(agent))) and (unit is None or r["unit"] == unit):
                cat = name
                break
        out[cat] = round(out.get(cat, 0.0) + (r["usd"] or 0.0), 4)
    out["total"] = round(sum(v for k, v in out.items()), 4)
    return out


def make_sourcing_agent(bible: ChannelBible, vid: str, workdir: Path, library, costs, vision: bool, story=None):
    """Sources from STUDIO_MEDIA_SOURCES; HTTP live/record/replay from STUDIO_SOURCING_HTTP; Claude
    vision ranks previews when credentials exist (else metadata + pixels)."""
    from .sourcing.agent import SourcingAgent
    from .sourcing.http import http_from_env
    from .sourcing.sources import sources_from_env
    sources, skipped = sources_from_env()
    llm = _vision_llm(costs) if vision else None
    return SourcingAgent(sources=sources, http=http_from_env(), library=library, workdir=workdir, bible=bible,
                         video_id=vid, llm=llm, costs=costs, story=story), skipped


def run(fixture: Path, bible_path: Path, out: Path, *, budget_usd: float = 25.0, shotlist_mode: str = "fixture",
        beats_file: str = "beats.json", caption_style: str = "clean", burn_in: bool | None = None,
        vision: bool = True, sourcing: bool = True, plan_only: bool = False) -> dict:
    """The whole pipeline. plan_only stops after the render plan and captions (no video render, QC or
    critic): every editorial, asset, sound and plan decision is made, in seconds rather than minutes."""
    t0 = time.time()
    out, fixture, bible_path = out.resolve(), fixture.resolve(), bible_path.resolve()
    timings: dict[str, float] = {}
    out.mkdir(parents=True, exist_ok=True)
    conn = connect(out / "studio.db")
    store, ledger, costs = ArtifactStore(conn, out), RightsLedger(conn), CostLog(conn)
    queue, sm = JobQueue(conn), VideoStateMachine(conn, store)
    bible = ChannelBible.model_validate_json(bible_path.read_text())
    script = DirectedScript.model_validate_json((fixture / "directed_script.json").read_text())
    vid = script.video_id
    work = out / "videos" / vid / "work"
    try:
        sm.create(vid, bible.id, start=Stage.voice)
    except Exception:  # noqa: BLE001 - rerun of an existing video: start the voice stage again
        sm.send_back(vid, Stage.voice, "re-run", by="backend")
    store.put(vid, "channel_bible", bible, created_by="fixture")
    store.put(vid, "directed_script", script, created_by="fixture")

    # Voice
    t = time.time()
    tts = tts_provider(bible.tts_model)
    voice = run_voice(script, tts, work / "voice", extra_pronunciations=bible.pronunciations)
    store.put(vid, "alignment", voice.alignment, created_by="voice_director",
              note="; ".join(voice.qc.issues) or "voice QC passed")
    costs.log(video_id=vid, agent="voice_director", provider=tts.name, model=getattr(tts, "model", tts.name),
              unit="seconds", quantity=voice.alignment.duration, usd=voice.cost_usd)
    (work / "words.json").write_text(voice.alignment.model_dump_json(indent=1))
    if not voice.qc.passed:
        raise RuntimeError(f"voice QC failed: {voice.qc.issues}")
    sm.advance(vid, Stage.voice)
    timings["voice"] = time.time() - t

    # Shot list
    t = time.time()
    # Editorial layer: what the whole story is about, and what each beat is for (explicit values kept)
    from .editorial.annotate import annotate
    from .editorial.context import build_story_context
    from .schemas.editorial import StoryContext
    story_file = fixture / "story.json"
    story = (StoryContext.model_validate_json(story_file.read_text()) if story_file.exists() else
             build_story_context(" ".join(ln.text for ln in script.all_lines()), title=script.title,
                                 llm=_vision_llm(costs) if vision else None, video_id=vid))
    if shotlist_mode == "fixture":
        sl = shotlist_from_spans(json.loads((fixture / beats_file).read_text()), script)
        by = "fixture (hand-directed)"
    else:
        from .agents.director import VARIANTS, direct, pick_shot_list
        from .llm import make_llm
        llm = make_llm(costs)
        from .editorial.grammar import realize
        # STUDIO_DIRECTOR_VARIANTS=1 directs once and skips the comparison (about a third of the cost)
        n = 1 if os.environ.get("STUDIO_DIRECTOR_VARIANTS") == "1" else len(VARIANTS)
        cands = [realize(annotate(direct(llm, voice.alignment, bible, video_id=vid, title=script.title, variant=v,
                                         script=script, story=story), story))[0] for v in VARIANTS[:n]]
        sl, by = (pick_shot_list(llm, *cands, video_id=vid) if n > 1 else cands[0]), "director"
    sl = sl.resolve_timing(voice.alignment)
    sl = annotate(sl, sl.story or story)
    from .music import section_moods
    section_moods(sl, script)  # the writer's per-section music, where the director left an act's mood empty
    from .editorial.grammar import realize
    sl, edit_decisions = realize(sl)  # fills only what the director left unset
    sl = sl.resolve_timing(voice.alignment)  # J/L offsets move the cuts
    v_sl = store.put(vid, "shot_list", sl, created_by=by, parents={"alignment": store.latest_version(vid, "alignment")})
    sm.advance(vid, Stage.shot_list, note=f"{by}; edit grammar made {len(edit_decisions)} decisions")
    timings["shot_list"] = time.time() - t

    # Asset plan
    images, video = image_provider(bible.visual_style.grade), video_provider()
    plan = route(sl, budget_usd=budget_usd, still_usd=images.estimate_usd(1920, 1080),
                 i2v_usd_per_s=video.estimate_usd(1) if video else 0.0, i2v_available=video is not None,
                 max_i2v_beats=bible.source_mix.ai_video_max_beats, max_i2v_usd=bible.source_mix.ai_video_max_usd)
    sm.advance(vid, Stage.asset_plan, note=f"est ${plan.est_total_usd:.2f}; downgraded {plan.downgraded}")

    # Assets
    t = time.time()
    library = MediaLibrary(Path(os.environ.get("STUDIO_LIBRARY", ROOT / "library")))
    agent, skipped = (None, {}) if not sourcing else make_sourcing_agent(bible, vid, work / "assets", library, costs, vision,
                                                                                  story=sl.story)
    style = None
    if bible.style:
        from .art.library import get_style
        style = get_style(bible.style)
    adapter = None
    if style is not None:
        from .lora.registry import Registry
        adapter = Registry().active_for(style.id, property_id=bible.id)
    ctx = AssetContext(video_id=vid, shotlist=sl, bible=bible, workdir=work / "assets", images=images, video=video,
                       ledger=ledger, costs=costs, libraries=[LocalLibrary(library.root)], sourcing=agent,
                       style=style, story=sl.story, adapter=adapter,
                       defer_wait_s=float(os.environ.get("STUDIO_DEFER_WAIT_S", "660")),
                       generated=GeneratedLibrary(ledger.conn))
    if sourcing:  # lane B: footage a Claude session fetched through a vendor connector (inbox/<video_id>/)
        from .sourcing import brokered
        brokered.write_work_order(sl, vid)
        ctx.brokered, rejected = brokered.collect(vid, ledger)
        ctx.log += [f"brokered handoff rejected: {r}" for r in rejected]
        if ctx.brokered:
            print(f"lane B: {len(ctx.brokered)} beat(s) placed from the inbox", flush=True)
    warm = None
    if agent is not None:  # search for the beats to come while each beat is judged (caches only; nothing chosen)
        from .schemas.shotlist import REAL_MEDIA_TYPES
        warm = agent.prefetch([b for b in sl.beats if b.shot.type in REAL_MEDIA_TYPES and b.id not in ctx.brokered])
    try:
        sl_assets = produce_assets(ctx, plan, queue)
    finally:
        if warm is not None:
            warm.shutdown(wait=False, cancel_futures=True)
    sourcing_sheet = None
    if agent is not None and (work / "assets" / "sourcing").is_dir():  # what was found, and why not where nothing was
        from .sourcing.contact import sheet as sourcing_contact
        try:
            sourcing_sheet = sourcing_contact(work / "assets", out / "videos" / vid / "sourcing_contact.jpg", title=vid)
        except Exception as e:  # noqa: BLE001 - a review aid; never fails the run
            sourcing_sheet = {"error": str(e)[:200]}
        if "found" in (sourcing_sheet or {}):
            import logging
            sh = sourcing_sheet
            if sh.get("unjudged"):
                logging.getLogger("studio").error(
                    "sourcing: %d pick(s) were NOT checked by the picture judge (it failed); review the sheet "
                    "before rendering, or re-run once the model is reachable", sh["unjudged"])
            logging.getLogger("studio").info(
                "sourcing: real pictures for %d of %d beats %s; why not elsewhere: %s; sheet: %s", sh["found"], sh["beats"],
                sh["by_source"], ", ".join(f"{k} x{n}" for k, n in sh.get("misses", {}).items()) or "-", sh["sheet"])
    v_assets = store.put(vid, "shot_list", sl_assets, created_by="asset_production", parents={"shot_list": v_sl},
                         note="assets filled")
    sm.advance(vid, Stage.assets)
    timings["assets"] = time.time() - t

    # Sound design + mix + render
    t = time.time()
    if bible.sound.snap_cuts_to_music:  # fast cuts land on the music's beats (only inside word gaps)
        from .music import plan_score, snap_cuts
        snapped, moves = snap_cuts(sl_assets, voice.alignment, plan_score(sl_assets, bible))
        if moves:
            sl_assets = snapped
            store.put(vid, "shot_list", sl_assets, created_by="music_director", parents={"shot_list": v_assets},
                      note=f"{len(moves)} cut(s) snapped to music beats: "
                           + ", ".join(f"{m.beat_id}|{m.next_id} {m.shift:+.3f}s" for m in moves))
    snd = plan_sound(sl_assets, voice.alignment, bible)
    mixed = mix(Path(voice.alignment.audio_file), work / "audio" / "mix.wav", duration=sl_assets.duration,
                **render_sound(snd, work / "audio", bible, sl_assets.duration, ledger=ledger, video_id=vid))
    public = RENDERER / "public"
    # Captions are an editorial decision: full CC always ships as SRT/VTT; what is burned in is chosen here
    from .captions import plan_captions, vtt
    cplan = plan_captions(sl_assets, voice.alignment, preset=style.typography.caption_preset if style else "documentary",
                          fmt="short" if caption_style == "word_highlight" else "long",
                          media_strategy=bible.media_strategy.value, burn_in=burn_in)
    rplan = build_plan(sl_assets, voice.alignment, bible, ledger, mixed_audio=mixed, public_dir=public,
                       caption_style=caption_style, burn_in=burn_in, caption_plan=cplan,
                       style=style)
    store.put(vid, "render_plan", rplan, created_by="render")
    (out / "videos" / vid / "captions.srt").write_text(clean_srt(voice.alignment))
    (out / "videos" / vid / "captions.vtt").write_text(vtt(voice.alignment))
    if plan_only:
        (work / "render_plan.json").write_text(rplan.model_dump_json(indent=1))
        timings["total"] = time.time() - t0
        return {"plan_only": True, "render_plan": str(work / "render_plan.json"),
                "edit_decisions": edit_decisions, "beats": len(sl_assets.beats),
                "duration_s": round(sl_assets.duration, 2),
                "music": [(m.mood, round(m.start, 2), round(m.end, 2)) for m in snd.music],
                "ledger": [e.model_dump(mode="json") for e in ledger.for_video(vid)],
                "cost_usd": costs.video_total(vid), "sourcing_contact": sourcing_sheet,
                "hosts_down": agent.http.health() if agent and hasattr(agent.http, "health") else {},
                "timings_s": {k: round(v, 1) for k, v in timings.items()}}
    video_out = out / "videos" / vid / f"{vid}.mp4"
    render(rplan, video_out, public_dir=public, plan_path=work / "render_plan.json")
    sm.advance(vid, Stage.render)
    timings["render"] = time.time() - t

    # Final QC (vision judges only with credentials)
    llm = _vision_llm(costs) if vision else None
    figs = None  # v1.7: on-screen numbers must be ones the research verified, when the dossier is available
    if (fixture / "dossier.json").exists():
        from .data_grounding import figures as verified_figures
        from .schemas.creative import Dossier
        figs = verified_figures(Dossier.model_validate_json((fixture / "dossier.json").read_text()))
    report = final_qc(video_out, sl_assets, voice.alignment, bible, ledger, script=script, llm=llm,
                      workdir=work / "qc", library=library, figures=figs)
    store.put(vid, "qc_report", report, created_by="final_qc")
    if report.passed:
        sm.advance(vid, Stage.final_qc)
    sheet = contact_sheet(video_out, out / "videos" / vid / "contact_sheet.jpg")
    beat_sheet = contact_sheet(video_out, out / "videos" / vid / "contact_sheet_beats.jpg",
                               at=[b.start + 0.6 * b.duration for b in sl_assets.beats][:24])
    watch = []
    if llm is not None and bible.reference_videos:
        from .agents.judges import watchability
        try:
            watch = [v.model_dump(mode="json") for v in watchability(llm, sheet, script.plain_text(), bible, video_id=vid)]
        except Exception as e:  # noqa: BLE001 - advisory judge: record why it is missing, keep the run
            watch = [{"error": str(e)[:200]}]
    # The critic: a selective second look (vision only on the triaged moments) with timestamped repairs
    from .agents.critic import critique, notes_markdown, triage
    notes = critique(sl_assets, triage(sl_assets, report.issues, style_id=bible.style), llm=llm, video=video_out,
                     workdir=work / "qc")
    (out / "videos" / vid / "critic_notes.md").write_text(notes_markdown(notes, vid))
    from .ledger import description_credits
    credits = description_credits(ledger, vid)
    credits_file = out / "videos" / vid / "description_credits.txt"
    if credits:
        credits_file.write_text(credits)
    else:  # no empty file to paste, and no stale credits from an earlier render
        credits_file.unlink(missing_ok=True)
    timings["total"] = time.time() - t0
    summary = {
        "description_credits": credits or "none required",
        "video": str(video_out), "contact_sheet": str(sheet), "contact_sheet_beats": str(beat_sheet),
        "captions_srt": str(out / "videos" / vid / "captions.srt"),
        "captions_vtt": str(out / "videos" / vid / "captions.vtt"),
        "critic_notes": {"file": str(out / "videos" / vid / "critic_notes.md"), "count": len(notes),
                         "seen_by_vision": sum(n.seen for n in notes), "fix_usd": round(sum(n.est_usd for n in notes), 2)},
        "caption_plan": {"mode": cplan.mode, "preset": cplan.preset, "why": cplan.why,
                         "emphasis": [f"{e.start:.1f}s {e.kind}: {e.text}" for e in cplan.emphasis]},
        "ambience": [x.why for x in snd.ambience], "ambience_skipped": snd.skipped_ambience,
        "duration_s": round(sl_assets.duration, 2), "beats": len(sl_assets.beats),
        "voice": {"provider": tts.name, "method": voice.alignment.method, "test_only": voice.qc.test_only_voice},
        "qc_passed": report.passed,
        "qc_issues": [i.model_dump(mode="json") for i in report.issues], "qc_metrics": report.metrics,
        "relevance_run": llm is not None, "watchability": watch or "not run (needs credentials and reference videos)",
        "sound": {"music": [(m.mood, round(m.start, 2), round(m.end, 2)) for m in snd.music],
                  "sfx": [(c.kind, round(c.at, 2), c.why) for c in snd.sfx], "silences": snd.silences},
        "cost_usd": costs.video_total(vid), "cost_breakdown": costs.breakdown(vid),
        "route": {"est_usd": plan.est_total_usd, "downgraded": plan.downgraded, "reasons": plan.reasons},
        "cost_by_category": cost_by_category(costs.breakdown(vid)),
        "fallbacks": ctx.fallbacks, "needs_review": ctx.flags,
        "sourcing": {"enabled": agent is not None, "sources": [s.name for s in agent.sources] if agent else [],
                     "skipped_sources": skipped, "http": os.environ.get("STUDIO_SOURCING_HTTP", "live"),
                     "hosts_down": agent.http.health() if agent and hasattr(agent.http, "health") else {},
                     "contact_sheet": sourcing_sheet,
                     "outcomes": [o.to_json() for o in agent.outcomes] if agent else []},
        "ledger": [e.model_dump(mode="json") for e in ledger.for_video(vid)],
        "asset_log": ctx.log, "timings_s": {k: round(v, 1) for k, v in timings.items()},
        "state": sm.state(vid)["stage"].value,
        "final_types": {b.id: b.shot.type.value + (f"/{b.shot.graphic.component.value}" if b.shot.graphic else "")
                        + ("+backdrop" if b.backdrop_asset.uri else "") for b in sl_assets.beats},
    }
    (out / "videos" / vid / "run_summary.json").write_text(json.dumps(summary, indent=2))
    return summary


def setup_logging() -> None:
    """Progress lines on stderr (the JSON summary stays alone on stdout). STUDIO_LOG_LEVEL=WARNING quiets it."""
    import logging
    import sys
    level = os.environ.get("STUDIO_LOG_LEVEL", "INFO").upper()
    logging.basicConfig(level=getattr(logging, level, logging.INFO), stream=sys.stderr,
                        format="%(asctime)s %(levelname).1s %(message)s", datefmt="%H:%M:%S")
    for noisy in ("urllib3", "PIL", "httpx"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def main():
    from .config import load_env
    load_env()  # .env on the owner's machine; never overrides what is already set
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("fixture", type=Path)
    ap.add_argument("--bible", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=ROOT / "runs" / "latest")
    ap.add_argument("--budget", type=float, default=25.0)
    ap.add_argument("--shotlist", choices=["fixture", "director"], default="fixture")
    ap.add_argument("--beats", default="beats.json", help="fixture beats file")
    ap.add_argument("--captions", choices=["clean", "word_highlight"], default="clean",
                    help="word_highlight = Shorts-style burned-in captions")
    ap.add_argument("--burn-in", action="store_true", help="burn captions into the picture (off for long-form)")
    ap.add_argument("--no-vision", action="store_true", help="skip the Claude vision judges")
    ap.add_argument("--no-sourcing", action="store_true", help="local library only (no sourcing agent)")
    ap.add_argument("--plan-only", action="store_true", help="stop at the render plan: no video render, QC or critic")
    a = ap.parse_args()
    setup_logging()
    print(json.dumps(run(a.fixture, a.bible, a.out, budget_usd=a.budget, shotlist_mode=a.shotlist,
                         beats_file=a.beats, caption_style=a.captions, burn_in=a.burn_in or None,
                         vision=not a.no_vision, sourcing=not a.no_sourcing, plan_only=a.plan_only), indent=2))


if __name__ == "__main__":
    main()
