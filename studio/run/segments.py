"""Per-beat segment rendering: a one-beat fix re-renders that beat's segment, not the whole video.

    rep = render_segmented(plan_json, public_dir, out_mp4, audio=mix_wav)
    rep.rendered, rep.reused, rep.seconds

1. Group beats into segments. A boundary may only fall on a hard cut between independent scenes: beats joined by
   a carry, by any transition other than a hard cut (crossfade, push, whip, iris, slide, dip: the renderer draws
   both scenes across the boundary), by a camera sequence (`plan.sequences`, a continuous-camera world) or by a
   diagram chain (consecutive spine_diagram / money_pipe beats of one diagram, whose states animate one into the
   next) share a segment. Each segment covers whole frames [first, last]; together they tile the video.
2. Key each segment: sha256 of the renderer bundle (every file under renderer/src plus the render scripts and the
   lockfile), the plan's global props, the segment's beats, the interface fields of the beats in the segments either
   side (NEIGHBOUR_FIELDS: what a beat reads from its prev/next), the sequences that touch it, the captions and emphasis that overlap its frames, the bytes of every media
   file those beats reference, the frame range and the encode settings.
3. Render the misses in one renderer process (one bundle): each is the FULL composition rendered over its frame
   range (Remotion frameRange), so every frame is computed exactly as a full render computes it; the joined video
   matches a full render frame for frame. Segments are muted. Finished segments are adopted into the content cache
   (kind "segment") as they complete, so a killed render keeps what it finished.
4. Join with ffmpeg's concat demuxer (stream copy, no re-encode), then mux the mixed audio once (AAC).
5. Check the joins (studio/editorial/cut_qc.join_check): every frame within 3 frames of each join, for a black
   flash, a frozen frame or a torn frame. A segment next to a bad frame is dropped from the cache and rendered
   again once; what survives that is reported (`SegmentReport.seam_findings`) and QC routes it to this stage.
   `refresh` (frames, from a QC send-back) forces the segments holding those frames to render again.

The key uses absolute frames, so a fix that changes a beat's length re-renders the segments after it (their
frames moved); a fix inside a beat (a prop, a picture, a sync, a caption) re-renders one segment.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from ..cache import ContentCache, cache, content_key, file_sha

RENDERER = Path(__file__).resolve().parents[2] / "renderer"
SEGMENT_VERSION = "1"
CHAIN_COMPONENTS = ("spine_diagram", "money_pipe")
MEDIA_PROP_KEYS = ("background_src", "map_src", "clip", "src", "thumb_src")  # = renderer/scripts/common.mjs
GLOBAL_EXCLUDE = ("beats", "captions", "emphasis", "audio", "sequences")


@dataclass
class Segment:
    id: str
    beats: list[str]
    first: int
    last: int
    key: str = ""

    @property
    def frames(self) -> int:
        return self.last - self.first + 1


@dataclass
class SegmentReport:
    video: Path
    segments: list[Segment]
    rendered: list[str] = field(default_factory=list)
    reused: list[str] = field(default_factory=list)
    seconds: float = 0.0
    render_seconds: float = 0.0
    timings: dict[str, float] = field(default_factory=dict)
    seam_findings: list[dict] = field(default_factory=list)   # join defects left after the one re-render
    rejoined: list[str] = field(default_factory=list)         # segments re-rendered for a bad join

    def summary(self) -> dict:
        return {"segments": len(self.segments), "rendered": len(self.rendered), "reused": len(self.reused),
                "seconds": round(self.seconds, 1), "render_seconds": round(self.render_seconds, 1),
                "rendered_ids": self.rendered, "rejoined": self.rejoined, "seam_findings": self.seam_findings}


# ---------------------------------------------------------------- grouping

def _diagram_id(b: dict) -> str | None:
    g = b.get("graphic") or {}
    if b.get("kind") != "graphic" or g.get("component") not in CHAIN_COMPONENTS:
        return None
    p = g.get("props") or {}
    spec = p.get("spec") or p.get("diagram") or {}
    ident = (spec.get("id") or spec.get("name") or spec.get("title")) if isinstance(spec, dict) else spec
    return f"{g['component']}:{ident or p.get('id') or p.get('chain') or ''}"


def group_beats(plan: dict) -> list[list[dict]]:
    """Beats in time order, split only where state is reconstructible without the previous scene."""
    beats = sorted(plan.get("beats") or [], key=lambda b: b["start_frame"])
    seq_of: dict[str, str] = {}
    for s in plan.get("sequences") or []:
        for bid in s.get("beats") or []:
            seq_of[bid] = s.get("id", "")
    groups: list[list[dict]] = []
    for i, b in enumerate(beats):
        p = beats[i - 1] if i else None
        joined = p is not None and (
            bool(b.get("carry"))
            or (b.get("transition_in") or "hard_cut") != "hard_cut"
            or (seq_of.get(b["id"]) is not None and seq_of.get(b["id"]) == seq_of.get(p["id"]))
            or (_diagram_id(b) is not None and _diagram_id(b) == _diagram_id(p)))
        if joined:
            groups[-1].append(b)
        else:
            groups.append([b])
    return groups


def plan_segments(plan: dict) -> list[Segment]:
    groups = group_beats(plan)
    total = int(plan["duration_frames"])
    segs = []
    for i, g in enumerate(groups):
        first = 0 if i == 0 else g[0]["start_frame"]
        last = (groups[i + 1][0]["start_frame"] - 1) if i + 1 < len(groups) else total - 1
        if last < first:
            continue
        segs.append(Segment(id=f"seg{i:03d}-{g[0]['id']}", beats=[b["id"] for b in g], first=first, last=last))
    return segs


# ---------------------------------------------------------------- keys

_BUNDLE: dict[str, str] = {}


def bundle_hash(renderer: Path = RENDERER) -> str:
    """Hash of everything that decides what a frame looks like: renderer/src, the render scripts, the lockfile."""
    files = sorted(p for p in (renderer / "src").rglob("*") if p.is_file())
    files += [renderer / n for n in ("render_segments.mjs", "package-lock.json", "remotion.config.ts")
              if (renderer / n).exists()]
    files += [renderer / "scripts" / "common.mjs"]
    sig = "|".join(f"{p}:{p.stat().st_size}:{p.stat().st_mtime_ns}" for p in files)
    if sig in _BUNDLE:
        return _BUNDLE[sig]
    h = hashlib.sha256()
    for p in files:
        h.update(str(p.relative_to(renderer)).encode() + b"\0" + p.read_bytes() + b"\0")
    _BUNDLE[sig] = h.hexdigest()
    return _BUNDLE[sig]


def media_refs(b: dict) -> list[str]:
    out = []
    if b.get("src"):
        out.append(b["src"])
    if (b.get("backdrop") or {}).get("src"):
        out.append(b["backdrop"]["src"])
    for g in [b.get("graphic") or {}] + list(b.get("graphic_overlays") or []):
        props = g.get("props") or {}
        out += [props[k] for k in MEDIA_PROP_KEYS if isinstance(props.get(k), str) and props.get(k)]
        out += [p["src"] for p in props.get("people") or [] if isinstance(p, dict) and p.get("src")]
        if isinstance(props.get("portrait"), dict) and props["portrait"].get("src"):
            out.append(props["portrait"]["src"])
        out += [x["src"] for x in props.get("layers") or [] if isinstance(x, dict) and x.get("src")]
    return out


def _overlaps(item: dict, first: int, last: int) -> bool:
    return item.get("start_frame", 0) <= last and item.get("end_frame", item.get("start_frame", 0)) >= first


# What a beat reads from the beats around it (renderer/src/beats/Beat.tsx, motion/MotionBeat.tsx, motion/world.ts):
# timing (contiguity), the transition and carry fields, and what makes a scene "worldable". A neighbour's CONTENT
# is drawn only during a transition or a carry, and those join the neighbour into the same segment. A guard test
# (tests/test_run_segments.py) fails if the renderer starts reading another field of prev/next.
NEIGHBOUR_FIELDS = ("id", "start_frame", "duration_frames", "kind", "transition_in", "transition_frames", "carry")


def neighbour_view(b: dict) -> dict:
    v = {k: b.get(k) for k in NEIGHBOUR_FIELDS}
    v["component"] = (b.get("graphic") or {}).get("component")
    v["backdrop"] = bool((b.get("backdrop") or {}).get("src"))
    return v


def segment_key(plan: dict, seg: Segment, public_dir: Path, settings: dict, bundle: str,
                neighbours: list[str] = ()) -> str:
    """`neighbours`: ids of the beats in the segments either side (their interface fields enter the key)."""
    beats = {b["id"]: b for b in plan["beats"]}
    own = [beats[x] for x in seg.beats]
    ids = set(seg.beats)
    seqs = [x for x in plan.get("sequences") or [] if ids & set(x.get("beats") or [])]
    nb = [neighbour_view(beats[x]) for x in neighbours if x in beats and x not in ids]
    media = sorted({m for b in own for m in media_refs(b)})
    hashes = []
    for m in media:
        if m.startswith(("http:", "https:", "data:")):
            hashes.append((m, m))
            continue
        p = Path(public_dir) / m
        hashes.append((m, file_sha(p) if p.exists() else "missing"))
    glob = {k: v for k, v in plan.items() if k not in GLOBAL_EXCLUDE}
    caps = [c for c in plan.get("captions") or [] if _overlaps(c, seg.first, seg.last)]
    emph = [e for e in plan.get("emphasis") or [] if _overlaps(e, seg.first, seg.last)]
    return content_key("segment", SEGMENT_VERSION, bundle, json.dumps(glob, sort_keys=True),
                       json.dumps(own, sort_keys=True), json.dumps(nb, sort_keys=True), json.dumps(seqs, sort_keys=True),
                       json.dumps(caps, sort_keys=True), json.dumps(emph, sort_keys=True), json.dumps(hashes),
                       seg.first, seg.last, json.dumps(settings, sort_keys=True))


def keyed_segments(plan: dict, public_dir: Path, settings: dict, bundle: str) -> list[Segment]:
    segs = plan_segments(plan)
    for i, s in enumerate(segs):
        nbrs = (segs[i - 1].beats if i else []) + (segs[i + 1].beats if i + 1 < len(segs) else [])
        s.key = segment_key(plan, s, public_dir, settings, bundle, nbrs)
    return segs


# ---------------------------------------------------------------- render, join, mux

def _ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args], check=True)


def count_frames(video: Path) -> int:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                        "stream=nb_read_packets", "-of", "csv=p=0", str(video)], capture_output=True, text=True,
                       check=True)
    return int(r.stdout.strip().split(",")[0])


def read_grey(video: Path, frames, width: int = 160, height: int = 90) -> dict:
    """{index: small greyscale frame} for the frame indices asked for (one decode, selected frames only)."""
    import numpy as np
    want = sorted({int(f) for f in frames if f >= 0})
    if not want:
        return {}
    runs, a = [], want[0]
    for x, y in zip(want, want[1:] + [None]):
        if y != x + 1:
            runs.append((a, x))
            a = y
    sel = "+".join(f"between(n\\,{lo}\\,{hi})" for lo, hi in runs)
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(video), "-vf",
                          f"select='{sel}',scale={width}:{height}", "-fps_mode", "passthrough", "-f", "rawvideo",
                          "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
    arr = np.frombuffer(raw, np.uint8).reshape(-1, height, width)
    return dict(zip(want, arr))


def check_joins(video: Path, plan: dict, segs: list[Segment]) -> list:
    """cut_qc.join_check on the joined video, at the joins of `segs`."""
    from ..editorial.cut_qc import join_check, seam_window
    seams = [s.first for s in segs[1:]]
    if not seams:
        return []
    frames = read_grey(video, seam_window(seams, int(plan["duration_frames"])))
    return join_check(frames, seams, int(plan["fps"]))


def _join(segs: list[Segment], store: ContentCache, work: Path) -> Path:
    lst = work / "concat.txt"
    lst.write_text("".join(f"file '{store.path(s.key, '.mp4')}'\n" for s in segs))
    video_only = work / "video.mp4"
    _ffmpeg("-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(video_only))
    return video_only


def _holding(segs: list[Segment], frames) -> list[Segment]:
    return [s for s in segs if any(s.first <= f <= s.last for f in frames)]


def render_segmented(plan_json: Path, public_dir: Path, out: Path, *, audio: Path | None = None,
                     concurrency: int | None = None, crf: int = 18, scale: float | None = None,
                     store: ContentCache | None = None, say: Callable[[str], None] = print,
                     runner: Callable[[Path], Callable] | None = None, refresh=(),
                     check: bool = True) -> SegmentReport:
    """Render `plan_json` to `out` through the segment cache. `runner` (tests) replaces the node renderer: it gets
    the job file and returns nothing; it must write every listed segment's `out` file. `refresh`: frame indices
    whose segments render again even when cached (a QC join send-back). `check`: inspect the joins."""
    t0 = time.time()
    plan_json, public_dir, out = Path(plan_json), Path(public_dir), Path(out)
    plan = json.loads(plan_json.read_text())
    store = store or cache("segment")
    settings = {"crf": crf, "scale": scale or 1, "codec": "h264", "pix": "yuv420p", "jpeg": 92}
    bundle = bundle_hash() if runner is None else "test-runner"
    segs = keyed_segments(plan, public_dir, settings, bundle)
    rep = SegmentReport(video=out, segments=segs)
    forced = {s.id for s in _holding(segs, refresh)}
    missing = []
    for s in segs:  # a cached segment must still be a whole video of its frame count (a torn or rotted file re-renders)
        if s.id not in forced and store.lookup(s.key, ".mp4", valid=lambda f, n=s.frames: count_frames(f) == n) is not None:
            rep.reused.append(s.id)
        else:
            missing.append(s)
    if forced:
        say(f"[segments] re-rendering {sorted(forced)} for a bad join")
    say(f"[segments] {len(segs)} segments, {len(rep.reused)} cached, {len(missing)} to render "
        f"({sum(s.frames for s in missing)} of {int(plan['duration_frames'])} frames)")
    if missing:
        r0 = time.time()
        _render_missing(plan_json, public_dir, missing, store, settings, concurrency, rep, say, runner)
        rep.render_seconds = time.time() - r0
    # join (stream copy), check the joins, then mux the mixed track
    work = out.parent / f".{out.stem}.segments"
    work.mkdir(parents=True, exist_ok=True)
    video_only = _join(segs, store, work)
    if check:
        bad = check_joins(video_only, plan, segs)
        if bad:  # a segment next to a bad frame is rendered once more; a bad frame the renderer draws stays bad
            redo = _holding(segs, [f.data["frame"] for f in bad])
            say(f"[segments] {len(bad)} bad frame(s) at joins: re-rendering {[s.id for s in redo]}")
            rep.rejoined = [s.id for s in redo]
            r0 = time.time()
            ids = {s.id for s in redo}
            rep.rendered = [x for x in rep.rendered if x not in ids]
            rep.reused = [x for x in rep.reused if x not in ids]
            _render_missing(plan_json, public_dir, redo, store, settings, concurrency, rep, say, runner)
            rep.render_seconds += time.time() - r0
            video_only = _join(segs, store, work)
            bad = check_joins(video_only, plan, segs)
        rep.seam_findings = [f.as_dict() for f in bad]
        for f in bad:
            say(f"[segments] join still bad after a re-render: {f.detail}")
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(f".{out.name}.tmp.mp4")
    seconds = int(plan["duration_frames"]) / int(plan["fps"])
    if audio is not None and Path(audio).exists():
        _ffmpeg("-i", str(video_only), "-i", str(audio), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
                "-c:a", "aac", "-b:a", "320k", "-t", f"{seconds:.3f}", "-movflags", "+faststart", str(tmp))
    else:
        _ffmpeg("-i", str(video_only), "-c", "copy", "-movflags", "+faststart", str(tmp))
    tmp.replace(out)
    rep.seconds = time.time() - t0
    say(f"[segments] {out.name}: rendered {len(rep.rendered)}, reused {len(rep.reused)} in {rep.seconds:.1f}s")
    return rep


def _render_missing(plan_json, public_dir, missing, store, settings, concurrency, rep, say, runner) -> None:
    store.root.mkdir(parents=True, exist_ok=True)
    tmp_of = {s.id: store.root / f".{s.key}.{os.getpid()}.part.mp4" for s in missing}
    job = {"plan": str(plan_json.resolve()), "public": str(public_dir.resolve()), "crf": settings["crf"],
           "scale": settings["scale"],
           "segments": [{"id": s.id, "frames": [s.first, s.last], "out": str(tmp_of[s.id])} for s in missing]}
    if concurrency:
        job["concurrency"] = concurrency
    jf = store.root / f".job-{os.getpid()}-{int(time.time() * 1000)}.json"
    jf.write_text(json.dumps(job, indent=1))
    by_id = {s.id: s for s in missing}

    def adopt(sid: str, secs: float | None = None) -> None:
        s = by_id[sid]
        if tmp_of[sid].exists() and s.id not in rep.rendered:
            store.put_file(s.key, tmp_of[sid], ".mp4", move=True)
            rep.rendered.append(s.id)
            if secs is not None:
                rep.timings[s.id] = secs
    try:
        if runner is not None:
            try:
                runner(jf)
            finally:  # keep whatever it finished, even if it died
                for s in missing:
                    adopt(s.id)
        else:
            proc = subprocess.Popen(["node", str(RENDERER / "render_segments.mjs"), str(jf)], cwd=RENDERER,
                                    stdout=subprocess.PIPE, text=True)
            assert proc.stdout is not None
            for line in proc.stdout:
                try:
                    ev = json.loads(line)
                except ValueError:
                    say(line.rstrip())
                    continue
                if ev.get("event") == "segment":
                    adopt(ev["id"], ev.get("seconds"))  # kept even if a later segment fails
                    say(f"[segments] {ev['id']} frames {ev['frames'][0]}-{ev['frames'][1]} in {ev['seconds']}s")
                elif ev.get("event") == "bundled":
                    say(f"[segments] bundled in {ev['t']}s")
            if proc.wait() != 0:
                raise RuntimeError(f"segment render failed (exit {proc.returncode}); finished segments are cached")
        left = [s.id for s in missing if s.id not in rep.rendered]
        if left:
            raise RuntimeError(f"renderer wrote no file for {left}")
    finally:
        jf.unlink(missing_ok=True)
        for p in tmp_of.values():
            p.unlink(missing_ok=True)
