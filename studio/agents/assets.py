"""Asset production: runs the router's jobs through the job queue and fills every beat's
asset, ledger entry and generation record. Rejected assets are regenerated with new
seeds up to the job's retry cap, then the beat falls back to a cheaper shot type."""

from __future__ import annotations

import hashlib
import logging
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

from ..costlog import CostLog
from ..run.jobqueue import Job, JobQueue
from ..ledger import RightsLedger, new_id
from ..parallax import render_parallax
from ..providers.base import ImageProvider, VideoProvider
from ..schemas.channel import ChannelBible
from ..schemas.ledger import LedgerEntry, LicenseType
from ..schemas.shotlist import Asset, Beat, CameraMove, Energy, Generation, Graphic, GraphicComponent, ShotList, ShotType
from .archivist import LocalLibrary, find
from .router import RoutePlan
from .visual_qc import check_still

log = logging.getLogger("studio")


def stable_seed(*parts) -> int:
    """Seeds must be reproducible across runs (Python's hash() is not)."""
    return int.from_bytes(hashlib.sha256("|".join(map(str, parts)).encode()).digest()[:4], "big") % (2**31)


def fallback_graphic(beat: Beat) -> Graphic:
    """Used when no real media fits and generated images aren't allowed: a clean
    typographic card of the line being spoken."""
    text = beat.text or beat.intent
    return Graphic(component=GraphicComponent.quote, props={"text": text if len(text) <= 270 else text[:267] + "..."})


@dataclass
class AssetContext:
    video_id: str
    shotlist: ShotList
    bible: ChannelBible
    workdir: Path
    images: ImageProvider
    video: VideoProvider | None
    ledger: RightsLedger
    costs: CostLog
    libraries: list[LocalLibrary]
    fps: int = 30
    seen_hashes: dict[str, int] = field(default_factory=dict)
    log: list[str] = field(default_factory=list)
    sourcing: object | None = None  # v1.2: studio.sourcing.agent.SourcingAgent (None = local library only)
    fallbacks: list[dict] = field(default_factory=list)  # v1.2: every fallback with its reason
    flags: dict[str, str] = field(default_factory=dict)  # v1.2: beat id -> what a person must do
    style: object | None = None  # v1.3: studio.schemas.style.StyleCard (the property's artistic identity)
    story: object | None = None  # v1.3: StoryContext
    adapter: object | None = None  # v1.4: the property's active style LoRA (studio.schemas.lora.Adapter)
    adapter_for_hero: bool = False  # hero stills use the card's hero model unless the adapter is trusted for them
    data_resolver: object | None = None  # v1.7: DataRef -> points for data_ref charts (default: live fetch)
    brokered: dict = field(default_factory=dict)  # beat id -> LedgerEntry of a lane-B file placed there
    # A beat that failed only because hosts asked us to wait is held back, not given a fallback: after every
    # other beat, the run waits out what is left of the cooldown (at most this long) and sources it again.
    defer_wait_s: float = 0.0
    deferring: bool = False  # set during the first pass when defer_wait_s > 0
    generated: object | None = None  # v2.0: studio.generated_library.GeneratedLibrary (originality + collection)

    def beat(self, beat_id: str) -> Beat:
        return next(b for b in self.shotlist.beats if b.id == beat_id)


def _owned(ctx: AssetContext, beat: Beat, uri: str, note: str) -> LedgerEntry:
    return ctx.ledger.add(LedgerEntry(id=new_id(), video_id=ctx.video_id, beat_id=beat.id, asset_uri=uri,
                                      source_name="studio", license_type=LicenseType.owned, notes=note))


def _finished(ctx: AssetContext, beat: Beat, still: Path, *, sourced: bool, license_type=None,
              restrictions: list[str] | None = None) -> tuple[Path, str | None]:
    """v2.1: the property's finishing pass (one printed batch across archive and generated stills).
    Returns the file to use and a ledger note when the picture was altered."""
    from ..art.finish import finish_for, finish_still, may_finish
    f = finish_for(ctx.bible, ctx.style)
    if f is None or (license_type is not None and not may_finish(license_type, restrictions)):
        return still, None
    try:
        out = finish_still(still, still.with_name(f"{still.stem}_fin.jpg"), f, sourced=sourced)
    except Exception as exc:  # noqa: BLE001 - a still we can't finish is still usable as it is
        ctx.log.append(f"{beat.id}: finish skipped ({exc})")
        return still, None
    if out is None:
        return still, None
    return out, f"modified: {f.sourced or f.mode if sourced else f.mode} finish (tone, paper, crop)"


def _mount_if_unalterable(ctx: AssetContext, beat: Beat, src: Path, dest: Path, cand: dict) -> Path | None:
    """v2.2: a sourced still the house finish may not touch (BY-SA, editorial, no-derivatives) is mounted
    unaltered as a print on the property's paper ground, so it sits in the same world as finished plates.
    The picture itself is only scaled; the ledger keeps its licence and the render keeps its credit."""
    from ..art.finish import finish_for, may_finish
    from ..editorial.framing import mount_print
    f = finish_for(ctx.bible, ctx.style)
    lt = cand.get("license_type")
    if f is None or not f.mount or lt is None or may_finish(lt, cand.get("restrictions")):
        return None
    try:
        return mount_print(src, dest.with_suffix(".jpg"), ground=f.paper, ink=f.ink, seed=f.seed)
    except Exception as exc:  # noqa: BLE001 - fall back to the plain copy
        ctx.log.append(f"{beat.id}: mount skipped ({exc})")
        return None


def _parallax(ctx: AssetContext, beat: Beat, still: Path, seed: int) -> Path:
    clip = ctx.workdir / "clips" / f"{beat.id}.mp4"
    ids = [b.id for b in ctx.shotlist.beats]
    k = ids.index(beat.id) if beat.id in ids else seed  # alternate along the cut so stills don't all drift one way
    render_parallax(still, clip, seconds=beat.duration + 0.5, fps=ctx.fps,
                    direction="right" if k % 2 else "left")
    return clip


def _resolve_chart(ctx: AssetContext, beat: Beat) -> None:
    """A line chart that names a dataset gets its points from that dataset, with the citation in
    `source`; if the data can't be fetched the beat is flagged and keeps whatever series it had."""
    g = beat.shot.graphic
    ref = (g.props.get("data_ref") if g and g.component.value == "line_chart" else None)
    if not ref or g.props.get("series"):
        return
    from ..data_grounding import chart_for, fetch_series
    from ..schemas.creative import DataRef
    try:
        props = chart_for(DataRef(source=ref["source"], series=ref["series"]), g.props.get("title") or beat.intent,
                          start=ref.get("start", ""), resolve=ctx.data_resolver or fetch_series)
    except Exception as e:  # noqa: BLE001
        ctx.flags[beat.id] = f"chart data {ref['source']}:{ref['series']} could not be fetched ({e}); add series by hand"
        ctx.log.append(f"{beat.id}: chart data unavailable: {e}")
        return
    new = {**props.model_dump(by_alias=True, exclude_none=True), "data_ref": ref}
    for k in ("subtitle", "kicker", "y_prefix", "y_suffix", "decimals"):
        if k in g.props and k not in new:
            new[k] = g.props[k]
    g.props = new
    ctx.log.append(f"{beat.id}: chart plotted from {props.source}")


def _do_coded(ctx: AssetContext, beat: Beat) -> dict:
    _resolve_chart(ctx, beat)
    uri = f"graphic://{beat.id}"
    e = _owned(ctx, beat, uri, "coded motion graphic")
    return {"uri": uri, "ledger_id": e.id, "source": "coded", "final_type": beat.shot.type.value}


def style_prompt(bible: ChannelBible, query: str) -> tuple[str, str]:
    """Per-channel look for generated images: the bible's visual style, never brands or real people."""
    vs = bible.visual_style
    prompt = f"{query}. {vs.image_prompt}"
    negative = ", ".join(x for x in [vs.negative_prompt, *bible.banned_visuals] if x)
    return prompt, negative


def _do_generate_still(ctx: AssetContext, beat: Beat, job: dict, *, tag: str = "", query: str | None = None) -> dict:
    prompt, negative = style_prompt(ctx.bible, query or beat.shot.prompt_or_query or beat.intent)
    req, brief = None, None
    if ctx.style is not None:  # v1.3: brief first, then the request the chosen model wants
        from ..art.brief import brief_for
        from ..art.prompts import compile_request
        target = beat if not query else beat.model_copy(update={"shot": beat.shot.model_copy(update={"prompt_or_query": query})})
        ids = [b.id for b in ctx.shotlist.beats]  # v1.7: neighbours give the brief its fit and continuity
        k = ids.index(beat.id) if beat.id in ids else -1
        prev = ctx.shotlist.beats[k - 1] if k > 0 else None
        nxt = ctx.shotlist.beats[k + 1] if 0 <= k < len(ids) - 1 else None
        brief = brief_for(target, ctx.style, ctx.story, prev=prev, nxt=nxt)
        hero = beat.shot.type == ShotType.ai_i2v or beat.energy == Energy.hold or beat.role.value in ("hook", "payoff")
        adapter = ctx.adapter if (ctx.adapter is not None and (not hero or ctx.adapter_for_hero)) else None
        req = compile_request(brief, ctx.style, "hero_still" if hero else "bulk_still", adapter=adapter)
        prompt = req.prompt
    for attempt in range(job["max_retries"]):
        seed = stable_seed(ctx.video_id, beat.id, tag, attempt)
        out = ctx.workdir / "stills" / f"{beat.id}{tag}_a{attempt}.jpg"
        if req is not None and hasattr(ctx.images, "generate_request"):
            g = ctx.images.generate_request(req, out, seed=seed)
        else:
            g = ctx.images.generate(prompt, out, width=1920, height=1080, seed=seed, negative_prompt=negative,
                                    style=beat.shot.style_ref)
        if brief is not None:
            g.generation.params = {**g.generation.params, "style": ctx.style.id, "brief": brief.model_dump(),
                                   "planned_endpoint": req.endpoint, "planned_usd": req.est_usd,
                                   **({"adapter": adapter.ref} if adapter is not None else {})}
        ctx.costs.log(video_id=ctx.video_id, agent="generation", provider=g.generation.provider,
                      model=g.generation.model, unit="image", quantity=1, usd=g.cost_usd, beat=beat.id)
        qc = check_still(beat.id, g.path, seen_hashes=ctx.seen_hashes, intent=beat.intent)
        if not qc.passed:
            ctx.log.append(f"{beat.id}: still rejected ({'; '.join(qc.reasons)}), attempt {attempt + 1}")
            continue
        gen = g.generation
        if ctx.generated is not None and not _original(ctx, beat, g.path, gen, prompt, kind="still"):
            continue
        still, mod = _finished(ctx, beat, g.path, sourced=False)
        uri = str(still)
        if not tag and (job.get("then_parallax") or beat.shot.camera.move == CameraMove.parallax):
            uri = str(_parallax(ctx, beat, still, seed))
        e = ctx.ledger.add(LedgerEntry(id=new_id(), video_id=ctx.video_id, beat_id=beat.id, asset_uri=uri,
                                       source_name=gen.provider, license_type=LicenseType.generated,
                                       license_detail=f"{gen.provider}/{gen.model} output",
                                       notes=f"still {g.path.name}" + (f"; {mod}" if mod else "")))
        return {"uri": uri, "ledger_id": e.id, "source": gen.provider, "cost_usd": g.cost_usd,
                "generation": gen.model_dump(), "final_type": ShotType.ai_still.value}
    return {"failed": "all generated stills rejected"}


def _original(ctx: AssetContext, beat: Beat, path: Path, gen, prompt: str, *, kind: str) -> bool:
    """v2.0: refuse a picture that is the same shot as one already used in another video; record the rest
    in the studio's generated-media collection."""
    from ..generated_library import picture_hash
    h = picture_hash(path)
    if h is not None:
        same = ctx.generated.used_elsewhere(h, ctx.video_id)
        if same:
            ctx.log.append(f"{beat.id}: generated {kind} repeats {same[0].video_id}/{same[0].beat_id} "
                           f"(distance {same[0].distance}); not reused across videos")
            return False
    ctx.generated.record(channel=ctx.shotlist.channel, video_id=ctx.video_id, beat_id=beat.id, path=path, kind=kind,
                         prompt=prompt, provider=gen.provider, model=gen.model,
                         licence=f"{gen.provider}/{gen.model} output (generated, illustrative)",
                         params={k: v for k, v in (gen.params or {}).items() if k != "brief"}, phash=h)
    return True


def _do_i2v(ctx: AssetContext, beat: Beat, job: dict) -> dict:
    still = _do_generate_still(ctx, beat, {**job, "then_parallax": ctx.video is None})
    if "failed" in still or ctx.video is None:
        if "failed" not in still:
            ctx.fallbacks.append({"beat": beat.id, "from": "ai_i2v", "to": "ai_still+parallax",
                                  "reason": "no video provider (STUDIO_VIDEO/FAL_KEY not set)"})
            beat.shot.type = ShotType.ai_still
            return {**still, "note": "no video provider; still + parallax", "final_type": ShotType.ai_still.value}
        return still
    src = Path(still["uri"])
    for attempt in range(job["max_retries"]):
        seed = stable_seed(ctx.video_id, beat.id, "v", attempt)
        out = ctx.workdir / "clips" / f"{beat.id}_i2v_a{attempt}.mp4"
        try:
            g = ctx.video.image_to_video(src, beat.shot.prompt_or_query, out, seconds=beat.duration + 0.5, seed=seed)
        except Exception as exc:  # noqa: BLE001 - logged, then fall back
            ctx.log.append(f"{beat.id}: image-to-video failed ({exc})")
            break
        ctx.costs.log(video_id=ctx.video_id, agent="generation", provider=g.generation.provider,
                      model=g.generation.model, unit="video_second", quantity=beat.duration, usd=g.cost_usd,
                      beat=beat.id)
        if ctx.generated is not None and not _original(ctx, beat, g.path, g.generation, beat.shot.prompt_or_query,
                                                       kind="clip"):
            continue
        e = ctx.ledger.add(LedgerEntry(id=new_id(), video_id=ctx.video_id, beat_id=beat.id, asset_uri=str(g.path),
                                       source_name=g.generation.provider, license_type=LicenseType.generated,
                                       license_detail=g.generation.model))
        return {"uri": str(g.path), "ledger_id": e.id, "source": g.generation.provider, "cost_usd": g.cost_usd,
                "generation": g.generation.model_dump(), "final_type": ShotType.ai_i2v.value}
    clip = _parallax(ctx, beat, src, 0)
    e = ctx.ledger.add(LedgerEntry(id=new_id(), video_id=ctx.video_id, beat_id=beat.id, asset_uri=str(clip),
                                   source_name=still["source"], license_type=LicenseType.generated,
                                   license_detail="still + parallax fallback"))
    return {**still, "uri": str(clip), "ledger_id": e.id, "final_type": ShotType.ai_still.value}


AUDIO_PREROLL = 0.6  # seconds of a clip's own sound kept before the picture, for J-cuts


def fit_clip(src: Path, dest: Path, seconds: float, fps: int = 30, start: float | None = None,
             info: dict | None = None) -> Path:
    """A sourced video, cut to the beat: 1920x1080 fill, constant frame rate, no audio. Starts at
    `start` (the editor's chosen window), else a little in (skips leaders and title cards); loops a
    clip that is shorter than the beat. The clip's own sound is kept beside it as `<dest>.wav`."""
    import json as _json
    import subprocess
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(src)],
                           capture_output=True, text=True, check=False)  # unreadable: dur 0, start at 0
    try:
        dur = float(_json.loads(probe.stdout)["format"]["duration"])
    except (KeyError, ValueError):
        dur = 0.0
    need = seconds + 0.5
    if start is None:
        start = min(dur * 0.15, max(0.0, dur - need)) if dur else 0.0
    start = max(0.0, min(start, max(0.0, dur - need))) if dur else 0.0
    loop = ["-stream_loop", "-1"] if dur and dur < need else []
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *loop, "-ss", f"{start:.2f}", "-i", str(src), "-t", f"{need:.2f}",
                    "-vf", f"scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps={fps},format=yuv420p",
                    "-an", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", str(dest)], check=True)
    # authentic sound: keep the clip's own audio (if any) for the sound director; never mixed by default
    # the sound starts up to AUDIO_PREROLL before the picture, so a J-cut hears the place's own sound in sync
    pre = 0.0 if loop else min(AUDIO_PREROLL, start)
    if info is not None:
        info["preroll"] = round(pre, 3)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *loop, "-ss", f"{start - pre:.2f}", "-i", str(src),
                    "-t", f"{need + pre:.2f}", "-vn", "-ac", "2", "-ar", "48000", str(dest.with_suffix(".wav"))],
                   capture_output=True, check=False)  # optional: silent footage has no audio stream to keep
    return dest


def _do_source_real(ctx: AssetContext, beat: Beat, job: dict, *, tag: str = "") -> dict:
    kind = job.get("shot_type") or beat.shot.type.value
    if not tag and beat.id in ctx.brokered:  # lane B: a Claude session already placed licensed footage here
        return _do_brokered(ctx, beat, job, ctx.brokered[beat.id])
    if ctx.sourcing is not None:  # the agent searches the library first, with reuse/dedupe rules
        return _do_sourcing_agent(ctx, beat, job, tag=tag)
    cand = find(ctx.libraries, job["query"], kind)
    if cand is None:
        return {"failed": f"no {kind} match for '{job['query']}'"}
    dest = ctx.workdir / "sourced" / f"{beat.id}{tag}{cand.path.suffix}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(cand.path, dest)
    uri = str(dest)
    if not tag and job.get("then_parallax"):
        uri = str(_parallax(ctx, beat, dest, 1))
    e = ctx.ledger.add(LedgerEntry(id=new_id(), video_id=ctx.video_id, beat_id=beat.id, asset_uri=uri,
                                   source_url=cand.source_url, source_name=cand.source_name,
                                   license_type=cand.license_type, license_detail=cand.license_detail,
                                   attribution_text=cand.attribution_text, verified=cand.verified,
                                   clip_seconds_used=beat.duration))
    return {"uri": uri, "ledger_id": e.id, "source": cand.source_name, "match_score": cand.score,
            "final_type": kind}


def _do_brokered(ctx: AssetContext, beat: Beat, job: dict, src_entry: LedgerEntry) -> dict:
    """Cut a brokered file to the beat; the cut gets its own ledger entry carrying the source's licence."""
    src = Path(src_entry.asset_uri)
    is_video = src.suffix.lower() in (".mp4", ".mov", ".webm", ".mkv")
    dest = ctx.workdir / "sourced" / f"{beat.id}{'.mp4' if is_video else src.suffix.lower()}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    clip_in, clip_why, info = None, None, {}
    if is_video:
        from ..editorial.clips import best_window
        w = best_window(src, beat.duration)
        clip_in, clip_why = w.start, w.why
        fit_clip(src, dest, beat.duration, ctx.fps, start=w.start, info=info)
    else:
        shutil.copy(src, dest)
    uri = str(dest)
    if not is_video and job.get("then_parallax"):
        uri = str(_parallax(ctx, beat, dest, 1))
    e = ctx.ledger.add(src_entry.model_copy(update={
        "id": new_id(), "beat_id": beat.id, "asset_uri": uri, "clip_seconds_used": beat.duration,
        "notes": f"cut from ledger {src_entry.id}; {src_entry.notes}"}))
    ctx.costs.log(video_id=ctx.video_id, agent="sourcing", provider=e.provider or "brokered", model=e.license_type.value,
                  unit="asset", quantity=1, usd=0.0, beat=beat.id)
    return {"uri": uri, "ledger_id": e.id, "source": e.source_name, "match_score": None,
            "final_type": job.get("shot_type") or beat.shot.type.value, "sourced_by": "brokered",
            "why": "; ".join(x for x in [f"placed by a {e.provider} connector session", clip_why] if x), "clip_in": clip_in,
            "source_audio": str(dest.with_suffix(".wav")) if is_video and dest.with_suffix(".wav").exists() else None,
            "source_audio_preroll": info.get("preroll", 0.0)}


def _do_sourcing_agent(ctx: AssetContext, beat: Beat, job: dict, *, tag: str = "") -> dict:
    """v1.2: the sourcing agent searches, ranks, downloads; the ledger entry is captured from it."""
    target = beat
    if tag:  # a backdrop: search for the backdrop's own subject; it is context, not evidence
        from ..schemas.editorial import EditorialNote, MediaRole
        target = beat.model_copy(deep=True)
        target.id = beat.id + tag
        target.shot.prompt_or_query = job["query"]
        target.shot.search = []  # the beat's searches are for its own picture, not the backdrop
        target.visual_cue = job["query"]
        if target.editorial is not None:
            target.editorial = EditorialNote(purposes=target.editorial.purposes, media_role=MediaRole.contextual,
                                             subject=job["query"])
    out = ctx.sourcing.source(target)
    if out.status == "flagged":
        ctx.flags[beat.id] = out.reason
        return {"failed": out.reason, "flagged": True}
    if out.status not in ("sourced", "library"):
        if out.retry_after and ctx.deferring:
            return {"failed": f"sourcing: {out.reason}", "deferred": out.retry_after}
        return {"failed": f"sourcing: {out.reason}"}
    src = Path(out.path)
    is_video = src.suffix.lower() in (".mp4", ".mov", ".webm", ".ogv", ".mkv")
    dest = ctx.workdir / "sourced" / f"{beat.id}{tag}{'.mp4' if is_video else src.suffix.lower()}"
    clip_in, clip_why, clip_info, mod = None, None, {}, None
    if is_video:
        from ..editorial.clips import best_window
        w = best_window(src, beat.duration)
        clip_in, clip_why = w.start, w.why
        fit_clip(src, dest, beat.duration, ctx.fps, start=w.start, info=clip_info)
    else:
        dest.parent.mkdir(parents=True, exist_ok=True)
        cand = out.candidate if isinstance(out.candidate, dict) else {}
        src, mod = _finished(ctx, beat, src, sourced=True, license_type=cand.get("license_type"),
                             restrictions=cand.get("restrictions"))
        if mod:
            dest = dest.with_suffix(".jpg")
        from ..editorial.framing import frame_still, needs_framing
        try:
            from PIL import Image as _Image
            with _Image.open(src) as _im:
                size = _im.size
        except Exception:  # noqa: BLE001
            size = (0, 0)
        mounted = _mount_if_unalterable(ctx, beat, src, dest, cand) if not mod else None
        if mounted:
            dest, clip_why = mounted, "mounted: shown unaltered as a print on the house ground (licence forbids the finish)"
        elif needs_framing(*size):  # portrait or square: shown whole on a blurred plate, never cropped
            dest = dest.with_suffix(".jpg")
            frame_still(src, dest)
            clip_why = f"framed: a {size[0]}x{size[1]} photo shown whole on a blurred plate"
        else:
            shutil.copy(src, dest)
    uri = str(dest)
    if not tag and not is_video and job.get("then_parallax"):
        uri = str(_parallax(ctx, beat, dest, 1))
    e = ctx.sourcing.ledger_entry(beat, out, uri, new_id())
    if not is_video and mod:
        e = e.model_copy(update={"notes": f"{e.notes}; {mod}"})
    e = ctx.ledger.add(e)
    ctx.costs.log(video_id=ctx.video_id, agent="sourcing", provider=e.provider or "library",
                  model=e.license_type.value, unit="asset", quantity=1, usd=0.0, beat=beat.id)
    return {"uri": uri, "ledger_id": e.id, "source": e.source_name, "match_score": out.score,
            "final_type": job.get("shot_type") or beat.shot.type.value, "sourced_by": out.status,
            "depicts": out.depicts, "why": "; ".join(x for x in [out.why, clip_why] if x) or None, "clip_in": clip_in,
            "source_audio": str(dest.with_suffix(".wav")) if is_video and dest.with_suffix(".wav").exists() else None,
            "source_audio_preroll": clip_info.get("preroll", 0.0)}


def _no_image_model(ctx: AssetContext) -> bool:
    """Only the test stand-in generator is configured: a 'generated' beat would ship a stand-in plate."""
    return getattr(ctx.images, "name", "") == "placeholder" and ctx.sourcing is not None


def _stock_instead(ctx: AssetContext, beat: Beat, job: dict, *, tag: str = "") -> dict:
    """With no image model, a beat directed as a generated still gets real stock for the same idea:
    what documentary channels use for abstract lines (a loyalty card, coins, a boarding pass)."""
    if tag:
        return _do_source_real(ctx, beat, job, tag=tag)
    r = _do_sourcing_agent(ctx, beat, {**job, "shot_type": ShotType.stock.value})
    if "failed" not in r:
        ctx.fallbacks.append({"beat": beat.id, "from": beat.shot.type.value, "to": ShotType.stock.value,
                              "reason": "no image model configured: real stock for the same idea"})
        beat.shot.type = ShotType.stock
        r = {**r, "final_type": ShotType.stock.value}
    return r


def _do_backdrop(ctx: AssetContext, beat: Beat, job: dict) -> dict:
    """Media under a composited graphic: real media, else a stylised still, else none (flat)."""
    bd = beat.shot.backdrop
    if bd.type in (ShotType.stock, ShotType.editorial, ShotType.archival):
        r = _do_source_real(ctx, beat, job, tag="_bg")
        if "failed" not in r or "deferred" in r:
            return r
        ctx.log.append(f"{beat.id}: backdrop {r['failed']}")
    if job.get("allow_generated", True) and (bd.type in (ShotType.ai_still, ShotType.ai_i2v)
                                              or ShotType.ai_still.value in job.get("fallback", [])):
        if bd.type in (ShotType.ai_still, ShotType.ai_i2v) and _no_image_model(ctx) and bd.query:
            r = _stock_instead(ctx, beat, job, tag="_bg")
            if "failed" not in r or "deferred" in r:
                return r
        r = _do_generate_still(ctx, beat, job, tag="_bg", query=bd.query)
        if "failed" not in r:
            return r
    ctx.log.append(f"{beat.id}: no backdrop; graphic renders on flat background")
    return {"failed": "no backdrop"}


def _with_fallback(ctx: AssetContext, beat: Beat, job: dict) -> dict:
    kind = job["kind"]
    if kind == "backdrop":
        return _do_backdrop(ctx, beat, job)
    if kind in ("generate_still", "generate_i2v") and _no_image_model(ctx):
        r = _stock_instead(ctx, beat, job)
        if "failed" not in r or "deferred" in r:
            return r
        ctx.log.append(f"{beat.id}: no image model and no stock for the idea ({r['failed']})")
    res = {"coded_graphic": lambda: _do_coded(ctx, beat),
           "generate_still": lambda: _do_generate_still(ctx, beat, job),
           "generate_i2v": lambda: _do_i2v(ctx, beat, job),
           "source_real": lambda: _do_source_real(ctx, beat, job)}[kind]()
    if "failed" not in res or "deferred" in res:
        return res
    ctx.log.append(f"{beat.id}: {res['failed']}; trying fallback {job['fallback']}")
    reason = res["failed"]
    if not job.get("allow_generated", True):
        reason += "; real entity: generated images not allowed"
    frm = job.get("shot_type") or kind
    for fb in job["fallback"]:
        fb = ShotType(fb)
        if fb in (ShotType.motion_graphic, ShotType.map):
            ctx.fallbacks.append({"beat": beat.id, "from": frm, "to": fb.value, "reason": reason})
            beat.shot.graphic = beat.shot.graphic or fallback_graphic(beat)
            beat.shot.type = ShotType.motion_graphic
            return {**_do_coded(ctx, beat), "fell_back_to": fb.value, "graphic": beat.shot.graphic.model_dump()}
        if fb == ShotType.ai_still:
            if not job.get("allow_generated", True):
                continue
            ctx.fallbacks.append({"beat": beat.id, "from": frm, "to": fb.value, "reason": reason})
            r = _do_generate_still(ctx, beat, {**job, "then_parallax": True})
            if "failed" not in r:
                beat.shot.type = ShotType.ai_still
                return {**r, "fell_back_to": fb.value}
            frm, reason = fb.value, r["failed"]
    raise RuntimeError(f"{beat.id}: no asset after fallbacks ({res['failed']})")


def produce_assets(ctx: AssetContext, plan: RoutePlan, queue: JobQueue) -> ShotList:
    kinds = sorted({f"asset:{j.kind}" for j in plan.jobs})
    queue.abandon(video_id=ctx.video_id, kinds=kinds)  # a killed earlier attempt's jobs: not ours to run or count
    mine = {queue.enqueue(f"asset:{j.kind}", j.to_payload(), video_id=ctx.video_id, max_attempts=2) for j in plan.jobs}
    results: dict[str, dict] = {}

    backdrops: dict[str, dict] = {}

    deferred: list[tuple[dict, float]] = []

    def handler(job: Job) -> dict:
        beat = ctx.beat(job.payload["beat_id"])
        r = _with_fallback(ctx, beat, job.payload)
        if "deferred" in r:
            deferred.append((job.payload, time.monotonic() + float(r["deferred"])))
            ctx.log.append(f"{beat.id}: held back ({r['failed']}); retried after the other beats")
            log.info("%s: held back - a host asked us to wait %.0fs; retried after the other beats", beat.id,
                     float(r["deferred"]))
            return {"deferred": r["deferred"]}
        (backdrops if job.payload["kind"] == "backdrop" else results)[beat.id] = r
        return {k: v for k, v in r.items() if k != "generation"}

    ctx.deferring = ctx.defer_wait_s > 0 and ctx.sourcing is not None
    try:
        queue.run({k: handler for k in kinds})
    finally:
        ctx.deferring = False
    if deferred:  # second pass: hosts that asked us to wait have had the other beats' time to recover
        pause = min(ctx.defer_wait_s, max(0.0, max(t for _, t in deferred) - time.monotonic()))
        log.info("%d beat(s) held back for rate-limited hosts; retrying in %.0fs", len(deferred), pause)
        time.sleep(pause)
        for payload, _ in deferred:
            beat = ctx.beat(payload["beat_id"])
            r = _with_fallback(ctx, beat, payload)
            (backdrops if payload["kind"] == "backdrop" else results)[beat.id] = r
    dead = [d for d in queue.dead() if d["id"] in mine]
    if dead:
        raise RuntimeError(f"{len(dead)} asset jobs failed; first error:\n{dead[0]['error']}")
    out = ctx.shotlist.model_copy(deep=True)
    for b in out.beats:
        r = results[b.id]
        src_beat = ctx.beat(b.id)
        b.shot = src_beat.shot.model_copy(deep=True)
        b.asset = Asset(uri=r["uri"], source=r.get("source"), ledger_id=r["ledger_id"], cost_usd=r.get("cost_usd", 0.0),
                        generation=Generation(**r["generation"]) if r.get("generation") else None,
                        match_score=r.get("match_score"), depicts=r.get("depicts"), why=r.get("why"),
                        clip_in=r.get("clip_in"), source_audio=r.get("source_audio"),
                        source_audio_preroll=r.get("source_audio_preroll", 0.0))
        if b.id in ctx.flags:
            b.needs_review = ctx.flags[b.id]
        bd = backdrops.get(b.id)
        if bd and "failed" not in bd and b.shot.type == ShotType.motion_graphic:
            b.backdrop_asset = Asset(uri=bd["uri"], source=bd.get("source"), ledger_id=bd["ledger_id"],
                                     cost_usd=bd.get("cost_usd", 0.0),
                                     generation=Generation(**bd["generation"]) if bd.get("generation") else None,
                                     match_score=bd.get("match_score"), depicts=bd.get("depicts"), why=bd.get("why"),
                                     clip_in=bd.get("clip_in"))
    return out
