"""Shot list -> RenderPlan -> Remotion render.

The rights-ledger gate runs here: a shot list with any beat lacking a ledger entry is
refused before a single frame is drawn.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from pathlib import Path

from .ledger import RightsLedger
from .schemas.channel import ChannelBible
from .schemas.ledger import ATTRIBUTION_REQUIRED
from .schemas.render_plan import (RenderAudio, RenderBackdrop, RenderBeat, RenderCamera, RenderCaption,
                                  RenderCaptionWord, RenderEmphasis, RenderEmphasisWord, RenderGraphicOverlay, RenderOverlay, RenderPlan, RenderSync,
                                  RenderTexture)
from .schemas.shotlist import ShotList
from .schemas.voice import WordAlignment

RENDERER = Path(__file__).resolve().parent.parent / "renderer"
VIDEO_EXT = {".mp4", ".mov", ".webm"}


def run_stage_id(video_id: str, run_dir: Path) -> str:
    """The staging folder name for one run of one video: `<video_id>-<hash of the run folder>`. Two runs that
    share a video id (make.py defaults to v-0001) stage into different folders of the shared public dir;
    a rerun in the same folder reuses its own staging."""
    return f"{video_id}-{hashlib.sha1(str(Path(run_dir).resolve()).encode()).hexdigest()[:10]}"


def _stage_file(src: Path, dst: Path) -> None:
    """Copy into the staging folder only when changed (size and mtime, which copy2 preserves), via a temporary
    name and an atomic rename, so a render reading the folder never sees a half-written file."""
    try:
        a, b = src.stat(), dst.stat()
        if a.st_size == b.st_size and a.st_mtime_ns == b.st_mtime_ns:
            return
    except FileNotFoundError:
        pass
    tmp = dst.with_name(f".{dst.name}.{os.getpid()}.tmp")
    shutil.copy2(src, tmp)
    os.replace(tmp, dst)


def _prune_stage(stage: Path, public_dir: Path, plan_json: str) -> int:
    """Remove staged files the new plan no longer references (left by an earlier build of the same run)."""
    n = 0
    for p in stage.rglob("*"):
        if p.is_file() and not p.name.startswith(".") and p.relative_to(public_dir).as_posix() not in plan_json:
            p.unlink(missing_ok=True)
            n += 1
    return n


def captions_from_alignment(alignment: WordAlignment, fps: int, max_words: int = 8, max_gap: float = 0.6,
                            with_words: bool = False) -> list[RenderCaption]:
    caps, cur = [], []
    for w in alignment.words:
        if cur and (len(cur) >= max_words or w.start - cur[-1].end > max_gap):
            caps.append(cur)
            cur = []
        cur.append(w)
        if w.word.endswith((".", "?", "!")):
            caps.append(cur)
            cur = []
    if cur:
        caps.append(cur)
    return [RenderCaption(start_frame=round(c[0].start * fps), end_frame=round(c[-1].end * fps) + 3,
                          text=" ".join(x.word for x in c),
                          words=[RenderCaptionWord(text=x.word, start_frame=round(x.start * fps),
                                                   end_frame=max(round(x.end * fps), round(x.start * fps) + 1))
                                 for x in c] if with_words else [])
            for c in caps]


# ---------- clean SRT for YouTube's caption upload ----------

MAX_LINE = 42


def _wrap2(text: str) -> list[str]:
    if len(text) <= MAX_LINE:
        return [text]
    words = text.split()
    best, best_cost = None, 1e9
    for k in range(1, len(words)):
        a, b = " ".join(words[:k]), " ".join(words[k:])
        if len(a) > MAX_LINE or len(b) > MAX_LINE:
            continue
        cost = abs(len(a) - len(b)) - (12 if words[k - 1][-1:] in ",;:" else 0) \
            + (20 if words[k - 1].lower().strip(".,;:") in ("the", "a", "an", "of", "to", "and", "in", "on", "its") else 0)
        if cost < best_cost:
            best, best_cost = [a, b], cost
    return best or [text[:MAX_LINE], text[MAX_LINE:]]


def caption_cues(alignment: WordAlignment, *, max_chars: int = 2 * MAX_LINE, max_s: float = 6.0,
                 min_s: float = 0.8, max_gap: float = 0.6) -> list[tuple[float, float, list[str]]]:
    """Readable cues: at most 2 lines of 42 chars, 0.8-6 s, broken at sentence ends, pauses and
    (when long) clause punctuation, never overlapping."""
    groups, cur = [], []
    for w in alignment.words:
        text = " ".join(x.word for x in cur + [w])
        if cur and (len(text) > max_chars or w.start - cur[-1].end > max_gap or w.end - cur[0].start > max_s
                    or (len(" ".join(x.word for x in cur)) >= MAX_LINE and cur[-1].word[-1:] in ",;:")):
            groups.append(cur)
            cur = []
        cur.append(w)
        if w.word[-1:] in ".?!":
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    cues = []
    for i, g in enumerate(groups):
        start, end = g[0].start, g[-1].end + 0.15
        nxt = groups[i + 1][0].start if i + 1 < len(groups) else None
        end = max(end, start + min_s)
        if nxt is not None:
            end = min(end, nxt - 0.04)
        cues.append((start, max(end, start + 0.3), _wrap2(" ".join(x.word for x in g))))
    return cues


def clean_srt(alignment: WordAlignment) -> str:
    def ts(t: float) -> str:
        ms = int(round(t * 1000))
        return f"{ms // 3600000:02d}:{ms % 3600000 // 60000:02d}:{ms % 60000 // 1000:02d},{ms % 1000:03d}"
    return "\n".join(f"{i}\n{ts(a)} --> {ts(b)}\n" + "\n".join(lines) + "\n"
                     for i, (a, b, lines) in enumerate(caption_cues(alignment), 1))


def srt(captions: list[RenderCaption], fps: int) -> str:
    def ts(f):
        s = f / fps
        return f"{int(s // 3600):02d}:{int(s % 3600 // 60):02d}:{int(s % 60):02d},{int(s % 1 * 1000):03d}"
    return "\n".join(f"{i}\n{ts(c.start_frame)} --> {ts(c.end_frame)}\n{c.text}\n" for i, c in enumerate(captions, 1))


def _focus(path: Path) -> tuple[float, float]:
    """The picture's centre of attention, so a push goes into the subject (centre if unreadable)."""
    from .art.composition import focus_point
    try:
        return focus_point(path)
    except Exception:  # noqa: BLE001  (an odd file must not stop a render)
        return 0.5, 0.5


def _backdrop_cam(b, index: int, src: Path, delay: int) -> RenderCamera:
    """Media under a graphic moves gently: the beat's own camera if it has one, else a slow push or
    pull alternating along the video, centred on the backdrop's subject."""
    c = b.shot.camera
    if c.move.value != "static":
        cam = _cam(c)
    elif index % 2:
        cam = RenderCamera(move="pull_out", start_scale=1.12, end_scale=1.04)
    else:
        cam = RenderCamera(move="push_in", start_scale=1.04, end_scale=1.12)
    cam.delay_frames = delay
    if cam.move in ("push_in", "pull_out") and src.suffix.lower() not in VIDEO_EXT:
        cam.focus_x, cam.focus_y = _focus(src)
    return cam


def _cam(c) -> RenderCamera:
    return RenderCamera(move=c.move.value, start_scale=c.start_scale, end_scale=c.end_scale, ease=c.ease)


def _mechanism_clip(b, props, bible, palette, typography, over_media, stage, public_dir, fps, width, height,
                    seconds, delay) -> str:
    """v2.0: render the beat's mechanism (Manim, transparent, cached by content) into the stage and
    return its public path. Self-made like every coded graphic, so it needs no ledger entry of its own."""
    from .mechanism.render import render_mechanism, theme_from
    theme = theme_from(bible, palette, typography, over_media=over_media)
    clip = render_mechanism({k: v for k, v in props.items() if k != "clip"}, theme, seconds, stage, delay=delay,
                            fps=fps, width=width, height=height)
    return clip.relative_to(public_dir).as_posix()


def build_plan(sl: ShotList, alignment: WordAlignment, bible: ChannelBible, ledger: RightsLedger, *,
               mixed_audio: Path, public_dir: Path, fps: int = 30, width: int = 1920, height: int = 1080,
               caption_style: str = "clean", burn_in: bool | None = None, caption_plan=None, style=None,
               chapters: list[tuple[float, str]] | None = None, stage_id: str | None = None) -> RenderPlan:
    """Stages the plan's media under public_dir/videos/<stage_id> (default: the video id) and returns the plan.
    Staging is incremental (unchanged files are not recopied; files the plan no longer uses are removed) and
    per run when the caller passes run_stage_id(...), so concurrent runs never clobber each other's media.
    caption_plan: a captions.CaptionPlan; its emphasis events are burned in as styled type (v1.2).
    style: the property's StyleCard; it themes graphics and fills palette/type the bible leaves at defaults.
    chapters: v2.5 (seconds, label) pairs for the Stage's chapter tag (used when the brand has a stage)."""
    from .stage import localise_media, render_stage
    from .art.theme import theme_for
    from .editorial.grammar import reveal_frame
    palette, typography, graphics = theme_for(bible, style)
    plan_stage = render_stage(bible.brand.stage if bible.brand else None, chapters, fps)
    if plan_stage is not None:  # one accent on screen: captions and kit overlays take the stage accent (T4)
        from .editorial.palette_qc import unify_palette
        palette = type(palette)(**unify_palette(palette.model_dump(), plan_stage.model_dump()))
    ledger.gate(sl)
    rel_stage = Path("videos") / (stage_id or sl.video_id)
    stage = public_dir / rel_stage
    stage.mkdir(parents=True, exist_ok=True)
    beats = []
    for b in sl.beats:
        start = round(b.start * fps)
        dur = max(1, round(b.end * fps) - start)
        entry = ledger.get(b.asset.ledger_id)
        credit = entry.attribution_text if entry and entry.license_type in ATTRIBUTION_REQUIRED else None
        rf = reveal_frame(b, fps)
        cam = _cam(b.shot.camera)
        cam.delay_frames = rf if cam.move != "static" else 0
        overlay = RenderOverlay(**b.shot.overlay.model_dump(mode="json")) if b.shot.overlay else None
        sync = [RenderSync(frame=min(dur - 1, round((sp.at or 0.0) * fps)), event=sp.event.value, target=sp.target)
                for sp in b.sync]
        overlays = [RenderGraphicOverlay(component=o.graphic.component.value, props=o.graphic.props,
                                         provenance=o.graphic.provenance.value if o.graphic.provenance else None,
                                         start_frame=min(dur - 1, max(rf, round((o.at or 0.0) * fps))),
                                         duration_frames=round(o.seconds * fps) if o.seconds else None)
                    for o in b.shot.graphic_overlays]
        common = dict(id=b.id, start_frame=start, duration_frames=dur, overlay=overlay, transition_in=b.transition_in.value,
                      credit=credit, camera=cam, sync=sync, graphic_overlays=overlays,
                      reveal_frame=rf)
        if b.asset.uri.startswith("graphic://"):
            if b.shot.graphic is None:
                raise ValueError(f"{b.id}: coded beat has no graphic")
            backdrop = None
            if b.backdrop_asset.uri and b.shot.backdrop:
                bsrc = Path(b.backdrop_asset.uri)
                brel = rel_stage / f"{b.id}_bg{bsrc.suffix}"
                _stage_file(bsrc, public_dir / brel)
                bentry = ledger.get(b.backdrop_asset.ledger_id)
                if bentry and bentry.license_type in ATTRIBUTION_REQUIRED:
                    common["credit"] = "; ".join(x for x in [credit, bentry.attribution_text] if x)
                backdrop = RenderBackdrop(kind="video" if bsrc.suffix.lower() in VIDEO_EXT else "image",
                                          src=brel.as_posix(), dim=b.shot.backdrop.dim, blur=b.shot.backdrop.blur,
                                          camera=_backdrop_cam(b, len(beats), bsrc, rf))
            graphic = b.shot.graphic.model_dump(mode="json")
            # v2.5: a Stage scene's own pictures (portraits, props, plates) travel with the plan
            graphic["props"] = localise_media(graphic["component"], graphic["props"], public_dir,
                                              rel_stage, f"{b.id}_m")
            if graphic["component"] == "mechanism":
                graphic["props"]["clip"] = _mechanism_clip(b, graphic["props"], bible, palette, typography, backdrop is not None,
                                                           stage, public_dir, fps, width, height, dur / fps, rf / fps)
            beats.append(RenderBeat(kind="graphic", graphic=graphic, backdrop=backdrop, **common))
            continue
        src = Path(b.asset.uri)
        rel = rel_stage / f"{b.id}{src.suffix}"
        _stage_file(src, public_dir / rel)
        kind = "video" if src.suffix.lower() in VIDEO_EXT else "image"
        if kind == "image" and cam.move in ("push_in", "pull_out", "static"):
            cam.focus_x, cam.focus_y = _focus(src)
        beats.append(RenderBeat(kind=kind, src=rel.as_posix(), **common))
    audio_rel = rel_stage / "mix.wav"
    _stage_file(mixed_audio, public_dir / audio_rel)
    total = round(sl.duration * fps)
    plan = RenderPlan(video_id=sl.video_id, fps=fps, width=width, height=height, duration_frames=total,
                      palette=palette, typography=typography, graphics=graphics, beats=beats,
                      captions=captions_from_alignment(alignment, fps, max_words=4 if caption_style == "word_highlight" else 8,
                                                       with_words=caption_style == "word_highlight"),
                      burn_in_captions=sl.captions.burn_in if burn_in is None else burn_in,
                      caption_style=caption_style,
                      caption_preset=caption_plan.preset if caption_plan else "documentary",
                      emphasis=[RenderEmphasis(start_frame=round(e.start * fps), end_frame=round(e.end * fps), kind=e.kind,
                                               position=e.position,
                                               words=[RenderEmphasisWord(text=w.text, start_frame=round(w.start * fps),
                                                                         end_frame=round(w.end * fps), key=w.key)
                                                      for w in e.words])
                                for e in (caption_plan.emphasis if caption_plan and caption_plan.mode == "emphasis" else [])],
                      texture=RenderTexture(**bible.texture.model_dump()),
                      brand=bible.brand,
                      stage=plan_stage,
                      audio=[RenderAudio(src=audio_rel.as_posix())])
    _prune_stage(stage, public_dir, plan.model_dump_json())
    return plan


def render(plan: RenderPlan, out: Path, *, public_dir: Path, plan_path: Path, scale: float | None = None,
           frames: tuple[int, int] | None = None) -> Path:
    """Render the plan. `scale` (e.g. 0.5) and `frames` (first, last) make fast previews for review loops."""
    plan_path.parent.mkdir(parents=True, exist_ok=True)
    plan_path.write_text(plan.model_dump_json(indent=2))
    out.parent.mkdir(parents=True, exist_ok=True)
    extra = (["--scale", str(scale)] if scale else []) + (["--frames", f"{frames[0]}-{frames[1]}"] if frames else [])
    subprocess.run(["node", str(RENDERER / "render.mjs"), str(plan_path), str(out), "--public", str(public_dir), *extra],
                   check=True, cwd=RENDERER)
    return out
