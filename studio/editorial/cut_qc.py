"""Checks on a rendered cut that catch what a human critic caught on episode 01, so they cannot recur.

First round (v1-v4 critiques):
- a graphic that rendered near-empty (a mechanism with no diagram showed 3.8 s of blank page);
- a shot too short to read (a 1.8 s timeline, a 1 s archive print);
- a black first frame;
- a silent tail (the mix ended with the voice and the end card played in dead air);
- ghosting in a slowed motion clip (frame blending shows a double-exposed hand).

Second round (the owner's v6 review: "tons of white space, tiny skinny bars, reused graphics, no captions"):
- asset_reuse: one source plate, clip, print or graphic shown in two beats (callbacks may be allowed);
- captions: burned-in captions present (OCR in the lower third) and in step with the words spoken;
- graphic_fill / legibility / skinny_bars: how much of the frame a chart's body uses, the smallest
  essential text in px at 1080p, and bar thickness against bar pitch;
- blank_entry / blank_cut: a graphic still near-empty 0.5 s after the cut, or one whose cut frame is bare ground
  (one finding per beat; precision and recall are scored against eye labels in tests/test_qc_truth.py);
- number_sync: a number in the narration that is not on screen when it is spoken;
- document_hold: a document that never holds still long enough to read;
- motion_artifacts: morphing / melting in generated clips (sudden changes that motion can't explain,
  non-rigid flow). Best effort; see `motion_artifacts`.

Joins: seam_join inspects every frame within 3 frames of each segment join (a one-frame black flash, a frozen
frame, a torn frame); blackdetect alone needs half a second of black.

Each check returns findings with a time, a severity and a plain fix. `check_cut(plan_json, video, audio)`
runs them all; `studio.editorial.qc_report` adds the vision-model pass and writes the report.
Every threshold below was tuned on the ep01 v6 cut (1080p, beige paper look); they are named constants.
"""
from __future__ import annotations

import json
import re
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

# seconds a viewer needs, by kind. A "punch" is a deliberate rhythm beat: one word or one number the
# narration is saying at that moment, so it is read at a glance; it still needs more than a flash.
READ_MIN = {"graphic": 2.5, "evidence": 3.0, "print": 2.0, "punch": 1.2}
SEVERITY_RANK = {"critical": 0, "major": 1, "minor": 2}


@dataclass
class Finding:
    check: str
    at: float
    detail: str
    fix: str
    severity: str = "major"
    beat: str = ""
    data: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return asdict(self)


# ----------------------------------------------------------------------------------------- frame access

def frame_at(video: Path, t: float, width: int = 480) -> np.ndarray | None:
    import cv2
    cap = cv2.VideoCapture(str(video))
    cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
    ok, im = cap.read()
    cap.release()
    if not ok:
        return None
    return cv2.resize(im, (width, int(im.shape[0] * width / im.shape[1])))


def video_size(video: Path) -> tuple[int, int]:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                          "-of", "csv=p=0", str(video)], capture_output=True, text=True, check=True).stdout
    w, h = map(int, out.strip().split(",")[:2])
    return w, h


def grab(video: Path, frames, keep) -> dict:
    """Decode `video` once and call keep(index, bgr_frame) for each frame index in `frames`, at full
    resolution; returns {index: keep(...)}. Streams, so memory stays at one frame plus what keep returns."""
    want = sorted({int(f) for f in frames if f >= 0})
    if not want:
        return {}
    w, h = video_size(video)
    sel = "+".join(f"eq(n\\,{f})" for f in want)
    p = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", str(video), "-vf", f"select='{sel}'",
                          "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                         stdout=subprocess.PIPE)
    out, size = {}, w * h * 3
    try:
        for idx in want:
            buf = p.stdout.read(size)
            if len(buf) < size:
                break
            out[idx] = keep(idx, np.frombuffer(buf, np.uint8).reshape(h, w, 3))
    finally:
        p.stdout.close()
        p.wait()
    return out


def low_stream(video: Path, width: int = 320, height: int = 180) -> np.ndarray:
    """Every frame, small and grey: (n, height, width) uint8. ep01 (165 s) is 285 MB and 16 s to decode."""
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(video), "-vf", f"scale={width}:{height}",
                          "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, height, width)


def frame_diffs(low: np.ndarray) -> np.ndarray:
    """Mean absolute grey difference between consecutive frames (0-255). Grain and drift on a held
    graphic read ~0.3; a slow push-in ~0.7; a scroll or crash zoom 5-25."""
    out = np.empty(max(0, len(low) - 1), np.float32)
    for i in range(0, len(low) - 1, 256):
        a = low[i:i + 257].astype(np.int16)
        out[i:i + len(a) - 1] = np.abs(np.diff(a, axis=0)).mean((1, 2))
    return out


# ------------------------------------------------------------------------------- first-round checks

def content_score(im: np.ndarray) -> float:
    """Share of pixels on an edge: a blank page with only a title scores near 0.01, a chart 0.04+."""
    import cv2
    g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    return float((cv2.Canny(g, 60, 160) > 0).mean())


EMPTY_INK_MAX = 0.02     # ... and under this share of the picture is strong ink (residual > EMPTY_INK_STRONG)
EMPTY_INK_STRONG = 48
EMPTY_PICTURE = 0.74     # both are measured above the caption band (a burned-in caption box is neither edges nor content)


def empty_measures(im: np.ndarray) -> tuple[float, float]:
    """(edge share, strong-ink share) of the picture above the caption band."""
    top = im[: int(im.shape[0] * EMPTY_PICTURE)]
    return content_score(top), float((bg_residual(top) > EMPTY_INK_STRONG).mean())


def is_empty_frame(edge: float, ink: float, min_content: float = 0.018) -> bool:
    """Few edges AND little strong ink. Edges alone call a big-type card empty: a 330 px "$4" or "DEANGELIS
    INDICTED" has long smooth strokes and scores 0.016 (salad_back u024, u137: false blockers); their strong ink
    is 0.065-0.07. A page of defocused lines over a bare signature rule (u071, a real near-empty insert) is 0.006."""
    return edge < min_content and ink < EMPTY_INK_MAX


def empty_graphics(beats: list[dict], fps: int, video: Path, min_content: float = 0.018,
                   measured: dict | None = None) -> list[Finding]:
    """measured, when given, is filled with {beat id: (t, edge share, ink share)}."""
    out = []
    for b in beats:
        if b.get("kind") != "graphic":
            continue
        t = (b["start_frame"] + b["duration_frames"] * 0.6) / fps
        im = frame_at(video, t)
        if im is None:
            continue
        c, ink = empty_measures(im)
        if measured is not None:
            measured[b["id"]] = (round(t, 2), round(c, 4), round(ink, 4))
        if is_empty_frame(c, ink, min_content):
            comp = (b.get("graphic") or {}).get("component", "?")
            out.append(Finding("empty_graphic", round(t, 2), f"{b['id']} ({comp}) is near-empty mid-shot (edge share "
                               f"{c:.3f}, strong ink {ink:.3f})",
                               "check the component's required inputs (a mechanism needs its rendered clip)",
                               "critical", b["id"]))
    return out


def short_shots(shots: list[tuple[str, str, float]], starts: dict[str, float] | None = None) -> list[Finding]:
    """shots: (id, kind, seconds); kinds without a minimum are ignored."""
    return [Finding("too_short", (starts or {}).get(i, 0.0), f"{i} is a {k} on screen {d:.2f} s (needs {READ_MIN[k]} s)",
                    "anchor the shot to an earlier phrase or merge it with its neighbour",
                    "minor" if d >= 0.9 * READ_MIN[k] else "major", i)
            for i, k, d in shots if k in READ_MIN and d < READ_MIN[k]]


def black_open(video: Path) -> list[Finding]:
    im = frame_at(video, 0.0)
    if im is not None and float(im.mean()) < 8:
        return [Finding("black_open", 0.0, "the first frame is black", "start the first shot at frame 0", "major")]
    return []


# ------------------------------------------------------------------------------------- segment joins

SEAM_RADIUS = 3          # frames either side of a join that are inspected
SEAM_DARK_Y = 24.0       # grey mean under this, with almost no spread, is a black frame (video black is Y 16)
SEAM_DARK_STD = 6.0
SEAM_FLASH_MAX = 3       # a black run this short next to lit frames is a flash, not a black card the plan asked for
SEAM_SAME = 0.02         # mean grey difference under this: the same picture (a decoded duplicate reads 0)
SEAM_MOVING = 1.0        # ... while the frames either side move more than this: a frozen frame
SEAM_CUT = 8.0           # a change this big in one frame is a cut
SEAM_TORN_BANDS = 12


def seam_frames(plan: dict) -> list[int]:
    """The first frame of every segment after the first (studio/run/segments.plan_segments): where a segmented
    render joins two files. Each one is a hard cut between independent scenes by construction."""
    from ..run.segments import plan_segments
    return [s.first for s in plan_segments(plan)[1:]]


def seam_window(seams, total: int, radius: int = SEAM_RADIUS) -> list[int]:
    """The frame indices `join_check` needs: the inspected window plus room to see past a short black run."""
    want = set()
    for s in seams:
        want.update(range(max(0, s - radius - SEAM_FLASH_MAX - 1), min(total, s + radius + SEAM_FLASH_MAX + 2)))
    return sorted(want)


def _dark(a: np.ndarray) -> bool:
    return float(a.mean()) < SEAM_DARK_Y and float(a.std()) < SEAM_DARK_STD


def _d(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.abs(a.astype(np.int16) - b.astype(np.int16)).mean())


def _torn(a: np.ndarray, f: np.ndarray, b: np.ndarray) -> bool:
    """f is made of a's rows in one part and b's in another (a frame torn between two pictures)."""
    if _d(a, b) < SEAM_CUT or min(_d(f, a), _d(f, b)) < 1.0:
        return False
    rows = np.array_split(np.arange(f.shape[0]), SEAM_TORN_BANDS)
    lab = []
    for r in rows:
        ea, eb = _d(f[r], a[r]), _d(f[r], b[r])
        if max(ea, eb) < SEAM_CUT / 2:          # a band where a and b agree says nothing
            continue
        if min(ea, eb) > 0.35 * max(ea, eb):    # a band like neither
            return False
        lab.append("a" if ea < eb else "b")
    switches = sum(1 for x, y in zip(lab, lab[1:]) if x != y)
    return switches == 1 and lab.count("a") >= 2 and lab.count("b") >= 2


def join_check(frames: dict[int, np.ndarray], seams, fps: int, beat_at=None,
               radius: int = SEAM_RADIUS) -> list[Finding]:
    """Every frame within `radius` frames of each segment join (`seam_frames`), from greyscale frames by index:
    - black: a run of at most SEAM_FLASH_MAX black frames between lit frames (a one-frame black flash);
    - frozen: a frame identical to the one before while the picture moves on both sides, or a join where the cut
      lands a frame late or early (the old scene repeated over the join);
    - torn: a frame whose rows come partly from the frame before and partly from the frame after.
    `beat_at(frame)` names the beat for the finding. A designed dip to black never sits on a join: transitions
    keep their beats in one segment."""
    out: list[Finding] = []
    seen: set[tuple[str, int]] = set()
    F = frames

    def add(kind: str, f: int, s: int, what: str) -> None:
        if (kind, f) in seen:
            return
        seen.add((kind, f))
        out.append(Finding("seam_join", round(f / fps, 3), f"{kind} frame at {f / fps:.2f}s (frame {f}), "
                           f"{f - s:+d} from the segment join at frame {s}: {what}",
                           "re-render the segments either side of the join", "major",
                           beat_at(f) if beat_at else "", {"kind": kind, "frame": f, "seam": s}))
    for s in seams:
        win = [f for f in range(s - radius, s + radius + 1) if f in F]
        # black flashes
        for f in win:
            if not _dark(F[f]) or ("black", f) in seen:
                continue
            a, b = f, f
            while a - 1 in F and _dark(F[a - 1]) and f - a < SEAM_FLASH_MAX:
                a -= 1
            while b + 1 in F and _dark(F[b + 1]) and b - a < SEAM_FLASH_MAX:
                b += 1
            n = b - a + 1
            lo, hi = F.get(a - 1), F.get(b + 1)
            if n > SEAM_FLASH_MAX or lo is None or hi is None or _dark(lo) or _dark(hi):
                continue
            y = max(float(F[x].mean()) for x in range(a, b + 1))
            if float(lo.mean()) >= y + 8 and float(hi.mean()) >= y + 8:
                for x in range(a, b + 1):
                    add("black", x, s, f"{n} black frame(s) between lit frames")
        # frozen
        for f in win:
            if f - 2 not in F or f + 1 not in F:
                continue
            d0, d1, d2 = _d(F[f - 2], F[f - 1]), _d(F[f - 1], F[f]), _d(F[f], F[f + 1])
            if d1 < SEAM_SAME and d0 > SEAM_MOVING and d2 > SEAM_MOVING:
                add("frozen", f, s, "the frame repeats the one before while the picture moves")
        if s - 1 in F and s in F and _d(F[s - 1], F[s]) < SEAM_SAME:
            late = [f for f in range(s + 1, s + radius + 1) if f in F and f - 1 in F and _d(F[f - 1], F[f]) > SEAM_CUT]
            if late:
                add("frozen", s, s, f"the cut lands {late[0] - s} frame(s) late: the old picture repeats over the join")
        # torn
        for f in win:
            if f - 1 in F and f + 1 in F and _torn(F[f - 1], F[f], F[f + 1]):
                add("torn", f, s, "its rows come from two different frames")
    return sorted(out, key=lambda x: x.at)


# ------------------------------------------------------------------------------- joins between shots
# At each hard cut between two beats, the outgoing last frame against the incoming first frame (round 9, ep02):
# - join_flash: one side is a near-blank frame (the ground alone) and the other is not: the quote's cut frame drew its
#   words at 0.12 and no mark, so ep02 u027 > u028 flashed bare green for a frame;
# - join_jump: the same component on both sides, the same picture moved a little (a zoom within JUMP_ZOOM, a shift
#   under JUMP_MOVE_MAX px): it reads as a glitch, not a cut (ep02 u047 > u048: the scale at 1.12x, 108 px over);
# - join_pop: one element on both sides in a different place while the rest of the picture holds.
# A carry (the incoming beat opens on the outgoing picture by design) is not a jump; a cut to or from a designed
# black (both sides blank) is not a flash.
JOIN_BLANK_EDGE = 0.004   # edge share (empty_measures, 480 px wide) under this ...
JOIN_BLANK_INK = 0.006    # ... and strong ink under this: the frame is its ground alone (the quote cut read 0 / 0)
JUMP_ZOOM = (0.78, 1.28)  # a zoom inside this range on the same picture is a jump, not a reframe
JUMP_MIN_ZOOM = 0.02      # ... if the zoom changes at least this much,
JUMP_MIN_MOVE = 12.0      # ... or the picture moves at least this far (px at 1080p),
JUMP_MOVE_MAX = 320.0     # ... and no farther than this (past it, a new framing)
JUMP_FIT = 24.0           # the shared elements fit one zoom + shift to within this (px): it is the same picture
JUMP_RATIO_TOL = 0.08     # labels whose height ratios across a cut agree within this share move with one camera
DROP_IN = (40.0, 40.0, 1880.0, 880.0)   # a dropped label is judged where the held picture would put it: in this frame
POP_MOVE = 40.0           # an element off that fit by more than this (and half its height) jumped on its own


def join_blank(im: np.ndarray) -> bool:
    """A near-blank frame: the ground alone (empty_measures on a 480 px wide frame)."""
    import cv2
    if im.shape[1] != 480:
        im = cv2.resize(im, (480, int(im.shape[0] * 480 / im.shape[1])), interpolation=cv2.INTER_AREA)
    edge, ink = empty_measures(im)
    return edge < JOIN_BLANK_EDGE and ink < JOIN_BLANK_INK


def _join_texts(geo: dict, k: float) -> dict[str, tuple[float, float, float]]:
    """{word: (cx, cy, height)} of a geometry frame's graphic texts drawn once (ink boxes, px at 1080p)."""
    seen: dict[str, list] = {}
    for t in geo.get("texts") or []:
        if t.get("role") != "graphic" or t.get("opacity", 1) < 0.5 or t.get("hidden"):
            continue
        key = re.sub(r"\s+", " ", (t.get("text") or "").strip().lower())
        if len(key) < 2 or not any(ch.isalnum() for ch in key):
            continue
        b = t.get("ink") or t["box"]
        seen.setdefault(key, []).append(((b[0] + b[2]) / 2 * k, (b[1] + b[3]) / 2 * k, (b[3] - b[1]) * k))
    return {key: v[0] for key, v in seen.items() if len(v) == 1}


def join_findings(plan: dict, sidecar: dict | None = None, images: dict | None = None) -> list[Finding]:
    """The joins between consecutive beats: `sidecar` (geometry frames, renderer/geometry_qc.mjs) at the outgoing last
    frame and the incoming first frame gives jumps and pops; `images` ({frame: BGR}) at the same frames gives flashes.
    Either may be missing."""
    fps = plan["fps"]
    k = 1080 / float(plan.get("height") or 1080)
    geo = {int(f): v for f, v in ((sidecar or {}).get("frames") or {}).items()}
    ims = images or {}
    beats = sorted(plan["beats"], key=lambda b: b["start_frame"])
    comp = lambda b: (b.get("graphic") or {}).get("component", b.get("kind"))  # noqa: E731
    out: list[Finding] = []
    for a, b in zip(beats, beats[1:]):
        s = b["start_frame"]
        if a["start_frame"] + a["duration_frames"] != s:
            continue
        where = f"{a['id']} > {b['id']} at {s / fps:.2f}s"
        if s - 1 in ims and s in ims:
            ba, bb = join_blank(ims[s - 1]), join_blank(ims[s])
            if ba != bb:
                side = b if bb else a
                out.append(Finding("join_flash", round(s / fps, 2), f"{where}: the {'incoming first' if bb else 'outgoing last'}"
                                   f" frame ({side['id']}, {comp(side)}) is near-blank, the ground alone: a flash at the cut",
                                   "put the component on its cut (and last) frame: an entrance from a floor, not from nothing",
                                   "major", side["id"], {"frame": s if bb else s - 1, "send_back_to": "shots"}))
        if b.get("carry") or comp(a) != comp(b) or s - 1 not in geo or s not in geo:
            continue
        ta, tb = _join_texts(geo[s - 1], k), _join_texts(geo[s], k)
        shared = [key for key in ta if key in tb]
        if len(shared) < 2:
            continue
        # the zoom the most labels agree on: a label that changes size on its own (a lit name grows 1.3x) is not the
        # camera. Was the median of every ratio: with two shared labels, one lit, the mean of 1.00 and 0.79 read as a
        # 0.89x jump on identical cameras (salad u022 > u023)
        ratio = {x: tb[x][2] / max(1.0, ta[x][2]) for x in shared}
        agree_with = lambda r: [x for x in shared if abs(ratio[x] / r - 1) <= JUMP_RATIO_TOL]  # noqa: E731
        agree = agree_with(ratio[max(shared, key=lambda x: (len(agree_with(ratio[x])), -abs(ratio[x] - 1)))])
        zoom = float(np.median([ratio[x] for x in agree]))
        tx = float(np.median([tb[x][0] - zoom * ta[x][0] for x in agree]))
        ty = float(np.median([tb[x][1] - zoom * ta[x][1] for x in agree]))
        res = {x: float(np.hypot(tb[x][0] - (zoom * ta[x][0] + tx), tb[x][1] - (zoom * ta[x][1] + ty))) for x in shared}
        move = float(np.median([np.hypot(tb[x][0] - ta[x][0], tb[x][1] - ta[x][1]) for x in agree]))
        fits = [x for x in agree if res[x] <= JUMP_FIT]
        popped = [x for x in shared if res[x] > max(POP_MOVE, 0.5 * ta[x][2])]
        if len(fits) >= 2 and popped:
            x = popped[0]
            out.append(Finding("join_pop", round(s / fps, 2), f'{where} ({comp(b)}): "{x[:30]}" is on both sides of the '
                               f"cut but jumps {res[x]:.0f}px on its own while the picture holds",
                               "keep a shared element where it was across the cut, or move it on screen (a carry)",
                               "major", b["id"], {"frame": s, "text": x[:80], "send_back_to": "shots"}))
        # a label on the outgoing frame that the same picture, held, should still show on the incoming frame, and that
        # is gone: the diagram dropped a part at the cut (ep01 u046 > u047: the four exits vanished and rebuilt)
        if len(fits) >= 2:
            here = {re.sub(r"\s+", " ", (t.get("text") or "").strip().lower()) for t in geo[s].get("texts") or []
                    if t.get("role") == "graphic" and t.get("opacity", 1) >= 0.1}   # dimmed is not dropped (an accent passing on)
            dropped = [x for x in ta if x not in here and DROP_IN[0] <= zoom * ta[x][0] + tx <= DROP_IN[2]
                       and DROP_IN[1] <= zoom * ta[x][1] + ty <= DROP_IN[3]]
            if dropped:
                out.append(Finding("join_drop", round(s / fps, 2), f'{where} ({comp(b)}): "{dropped[0][:30]}"'
                                   + (f" and {len(dropped) - 1} more" if len(dropped) > 1 else "")
                                   + " drop out at the cut while the picture holds: the same diagram loses its parts",
                                   "open the shot as the last one closed (its parts already up), then change on a word",
                                   "major", b["id"], {"frame": s, "text": dropped[0][:80], "dropped": dropped[:8],
                                                      "send_back_to": "shots"}))
        if len(fits) >= max(2, len(shared) // 2) and JUMP_ZOOM[0] <= zoom <= JUMP_ZOOM[1] and move <= JUMP_MOVE_MAX \
                and (abs(zoom - 1) >= JUMP_MIN_ZOOM or move >= JUMP_MIN_MOVE):
            out.append(Finding("join_jump", round(s / fps, 2), f"{where} ({comp(b)}): the same picture cuts to itself "
                               f"{zoom:.2f}x and {move:.0f}px over ({len(shared)} shared labels): a jump, not a cut",
                               "open the shot on the outgoing framing and move from there (from_cam / a carry), or reframe "
                               "decisively (a much closer or wider shot)", "major", b["id"],
                               {"frame": s, "zoom": round(zoom, 3), "move_px": round(move), "send_back_to": "shots"}))
    return out


def join_frames(plan: dict) -> list[int]:
    """The frames join_findings reads: each beat's first frame and the frame before it."""
    out = set()
    for b in plan["beats"]:
        if b["start_frame"] > 0:
            out |= {b["start_frame"] - 1, b["start_frame"]}
    return sorted(out)


def silent_tail(samples: np.ndarray, rate: int, seconds: float = 2.0, floor_db: float = -50.0) -> list[Finding]:
    tail = samples[-int(seconds * rate):]
    db = 20 * np.log10(np.sqrt(np.mean(tail.astype(np.float64) ** 2)) + 1e-12)
    if db < floor_db:
        return [Finding("silent_tail", round(len(samples) / rate - seconds, 2),
                        f"the last {seconds:.0f} s average {db:.0f} dBFS",
                        "pad the voice to the video length in the mix and let the score's cadence ring out", "major")]
    return []


def ghosting(frames: list[np.ndarray], thresh: float = 0.55) -> float:
    """Share of consecutive frame pairs that look like cross-dissolves rather than cuts or motion: a frame
    that is close to the average of its neighbours but far from each. Frame-blended slow motion scores
    high; native motion and duplicated frames score low."""
    if len(frames) < 3:
        return 0.0
    f = [x.astype(np.float32) for x in frames]
    hits = 0
    for a, b, c in zip(f, f[1:], f[2:]):
        mid = np.abs(b - (a + c) / 2).mean()
        side = min(np.abs(b - a).mean(), np.abs(b - c).mean())
        if side > 2.0 and mid < thresh * side:
            hits += 1
    return hits / (len(f) - 2)


# ------------------------------------------------------------------------------------- asset reuse

def _graphic_identity(g: dict) -> str:
    props = {k: v for k, v in (g.get("props") or {}).items() if k not in ("count", "draw_seconds")}
    title = props.get("title")
    if props.get("src"):   # a picture graphic is its picture: two texture photos both titled "Newspapers" are two
        return f"{g.get('component')}:{props['src']}"
    return f"{g.get('component')}:{title}" if title else f"{g.get('component')}:{json.dumps(props, sort_keys=True)}"


def asset_keys(beats: list[dict], sidecars: dict[str, dict]) -> dict[str, str]:
    """beat id -> the source it shows. A rendered clip (v/<id>.mp4) is traced to the plate, take or
    document it was cut from through its sidecar json ({"kind", "src", "offset", ...}); a graphic is
    identified by component and title (or all its props when it has no title)."""
    out = {}
    for b in beats:
        side = sidecars.get(b["id"]) or {}
        if side.get("src"):
            out[b["id"]] = f"{side.get('kind', 'media')}:{side['src']}"
        elif b.get("src"):
            out[b["id"]] = f"file:{b['src']}"
        elif b.get("graphic"):
            out[b["id"]] = "graphic:" + _graphic_identity(b["graphic"])
        if b.get("backdrop") and isinstance(b["backdrop"], dict) and b["backdrop"].get("src"):
            out[b["id"] + "#backdrop"] = f"file:{b['backdrop']['src']}"
    return out


def asset_reuse(beats: list[dict], sidecars: dict[str, dict], fps: int, callbacks=()) -> list[Finding]:
    """The same source in two or more beats. `callbacks` names beat ids (or source keys) allowed to repeat
    an earlier shot on purpose; a beat with "callback": true in the plan is allowed too."""
    allowed = set(callbacks) | {b["id"] for b in beats if b.get("callback")}
    starts = {b["id"]: b["start_frame"] / fps for b in beats}
    groups: dict[str, list[str]] = {}
    for bid, key in asset_keys(beats, sidecars).items():
        groups.setdefault(key, []).append(bid)
    out = []
    for key, ids in groups.items():
        ids = sorted(ids, key=lambda i: starts.get(i.split("#")[0], 0))
        repeats = [i for i in ids[1:] if i.split("#")[0] not in allowed and key not in allowed]
        if not repeats:
            continue
        src = key.split(":", 1)[1]
        for r in repeats:
            out.append(Finding("asset_reuse", round(starts[r.split("#")[0]], 2),
                               f"{r} reuses {src!r} already shown in {ids[0]} at {starts[ids[0].split('#')[0]]:.1f}s",
                               "source a distinct shot for the second line (a different angle, a real photo, a "
                               "different document page); mark it a callback only if the script calls back to it",
                               "major", r.split("#")[0], {"source": key, "beats": ids}))
    return out


def visual_reuse(thumbs: dict[str, list[int]], starts: dict[str, float], max_bits: int = 6,
                 already: set[frozenset] = frozenset()) -> list[Finding]:
    """thumbs: beat id -> dHashes of a few frames. Two beats whose closest frames differ by <= max_bits of
    64 show the same picture even when no metadata says so (a re-exported plate, a duplicated file)."""
    from ..agents.visual_qc import hamming
    ids = sorted(thumbs, key=lambda i: starts.get(i, 0))
    out = []
    for k, a in enumerate(ids):
        for b in ids[k + 1:]:
            if frozenset((a, b)) in already:
                continue
            d = min(hamming(x, y) for x in thumbs[a] for y in thumbs[b])
            if d <= max_bits:
                out.append(Finding("asset_reuse", round(starts[b], 2),
                                   f"{b} looks like the same picture as {a} (frame hash distance {d}/64)",
                                   "replace one of the two with a distinct shot", "major", b, {"beats": [a, b], "bits": d}))
    return out


# ------------------------------------------------------------------------------------------ captions

_TOKEN = re.compile(r"[A-Za-z][A-Za-z']*")


def _norm(w: str) -> str:
    return re.sub(r"[^a-z']", "", w.lower()).replace("'s", "")


def align_captions(captions: list[dict], words: list[tuple[str, float, float]], fps: int):
    """Map each caption to the spoken words it shows: [(caption, first_word_start, last_word_end)], None
    when it can't be placed. Captions write numbers as digits ("$22 billion"), the words spell them out,
    so only the alphabetic tokens are aligned (difflib over the whole film), then each caption's span is
    extended to the number words around its matched ones."""
    import difflib
    cap_tok, owner = [], []
    for ci, c in enumerate(captions):
        for m in _TOKEN.finditer(c["text"]):
            cap_tok.append(_norm(m.group(0)))
            owner.append(ci)
    spoken = [_norm(w[0]) for w in words]
    sm = difflib.SequenceMatcher(None, cap_tok, spoken, autojunk=False)
    hit: dict[int, list[int]] = {}
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            hit.setdefault(owner[blk.a + k], []).append(blk.b + k)
    out = []
    for ci, c in enumerate(captions):
        idx = hit.get(ci)
        if not idx:
            out.append((c, None, None))
            continue
        lo, hi = min(idx), max(idx)
        prev_hi = max(hit.get(ci - 1) or [-1])
        nxt_lo = min(hit.get(ci + 1) or [len(words)])
        text = c["text"]
        if re.match(r"\W*[$\d]", text):  # caption opens with a number: take the number words before
            while lo - 1 > prev_hi and spoken_number_word(words[lo - 1][0]):
                lo -= 1
        if re.search(r"[\d%¢]\W*$", text) or re.search(r"\d\s*(billion|million)\W*$", text):
            while hi + 1 < nxt_lo and (spoken_number_word(words[hi + 1][0]) or _norm(words[hi + 1][0]) in UNIT_WORDS):
                hi += 1
        out.append((c, words[lo][1], words[hi][2]))
    return out


def caption_timing(captions: list[dict], words: list[tuple[str, float, float]], fps: int, *,
                   lead_max: float = 0.30, lag_max: float = 0.25, gap_max: float = 1.0, cps_max: float = 22.0,
                   chars_max: int = 84) -> list[Finding]:
    """Captions against the words: each must come up within lag_max of its first word (not more than
    lead_max early), stay up until its last word ends, read at <= cps_max characters a second; and no
    stretch of speech longer than gap_max may go uncaptioned."""
    out = []
    if not captions:
        if words:
            out.append(Finding("captions", 0.0, "the plan has no captions at all", "build captions from the word "
                               "alignment (studio.render.captions_from_alignment) and burn them in", "critical"))
        return out
    late, early_end, fast = [], [], []
    for c, w0, w1 in align_captions(captions, words, fps):
        s, e = c["start_frame"] / fps, c["end_frame"] / fps
        if w0 is None:
            continue
        if s - w0 > lag_max or w0 - s > lead_max:
            late.append((s, c["text"], s - w0))
        if e < w1 - 0.1:
            early_end.append((e, c["text"], w1 - e))
        if len(c["text"]) / max(0.05, e - s) > cps_max or len(c["text"]) > chars_max:
            fast.append((s, c["text"], len(c["text"]) / max(0.05, e - s)))
    off = late + [(e, text, -d) for e, text, d in early_end if (e, text) not in {(x[0], x[1]) for x in late}]
    if off:
        worst = max(late or off, key=lambda x: abs(x[2]))
        n_off = len({x[1] for x in off})
        out.append(Finding("caption_sync", round(worst[0], 2),
                           f"{n_off} of {len(captions)} captions are out of step with the voice: {len(late)} start more "
                           f"than {lag_max:.2f}s late or {lead_max:.2f}s early, {len(early_end)} leave before their last "
                           f'word; worst "{worst[1]}" by {abs(worst[2]):.2f}s',
                           "rebuild caption timing from the final (paced) word alignment, not the pre-pacing one",
                           "major" if n_off > 0.2 * len(captions) else "minor",
                           data={"examples": [(round(a, 2), t, round(d, 2)) for a, t, d in sorted(off, key=lambda x: -abs(x[2]))[:8]]}))
    for s, text, r in fast[:8]:
        out.append(Finding("caption_reading", round(s, 2), f'caption "{text}" needs {r:.0f} characters/s',
                           f"split it: captions read at <= {cps_max:.0f} chars/s", "minor"))
    spans = sorted((c["start_frame"] / fps, c["end_frame"] / fps) for c in captions)
    run_start, last_end = None, None
    gaps = []
    for w, ws, we in words:
        mid = (ws + we) / 2
        covered = any(a - 0.05 <= mid <= b + 0.05 for a, b in spans)
        if not covered:
            run_start = ws if run_start is None else run_start
            last_end = we
        elif run_start is not None:
            if last_end - run_start > gap_max:
                gaps.append((run_start, last_end))
            run_start = None
    if run_start is not None and last_end - run_start > gap_max:
        gaps.append((run_start, last_end))
    for a, b in gaps:
        out.append(Finding("caption_gap", round(a, 2), f"{b - a:.1f}s of narration has no caption",
                           "caption every spoken line", "major"))
    return out


def _sim(a: str, b: str) -> float:
    import difflib
    k = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
    a, b = k(a), k(b)
    if not a or not b:
        return 0.0
    m = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return sum(x.size for x in m.get_matching_blocks()) / len(a)


def caption_burn(burn_in: bool, samples: list[tuple[float, str, str]], *, min_sim: float = 0.6,
                 min_share: float = 0.8) -> list[Finding]:
    """samples: (t, caption text that should be up, text OCR read in the lower third at t). Burned-in
    captions must be readable in >= min_share of the samples."""
    if not samples:
        return []
    ok = [s for s in samples if _sim(s[1], s[2]) >= min_sim]
    share = len(ok) / len(samples)
    if share >= min_share:
        return []
    miss = [s for s in samples if s not in ok]
    head = "burn_in_captions is false in the plan, and " if not burn_in else ""
    return [Finding("captions", round(miss[0][0], 2),
                    f"{head}burned-in captions are visible in {len(ok)} of {len(samples)} sampled caption windows "
                    f'(e.g. at {miss[0][0]:.1f}s "{miss[0][1]}" is not on screen)',
                    "set burn_in_captions (shot list captions.burn_in) and re-render; the .srt alone is not enough "
                    "for a sound-off viewer", "critical", data={"visible": len(ok), "sampled": len(samples)})]


# ------------------------------------------------------------------------------- spoken numbers

_UNITS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                     "fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {w: 10 * i for i, w in enumerate("_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()) if i > 1}
_SCALES = {"hundred": 100, "thousand": 1e3, "million": 1e6, "billion": 1e9, "trillion": 1e12}
UNIT_WORDS = {"percent": "%", "dollars": "$", "dollar": "$", "cents": "¢", "cent": "¢"}


def spoken_number_word(w: str) -> bool:
    w = _norm(w)
    return w in _UNITS or w in _TENS or w in _SCALES or w == "point"


@dataclass
class SpokenNumber:
    value: float
    unit: str          # "%", "$", "¢" or ""
    scale: float       # 1, 1e3, 1e6, 1e9 (what the speaker said, for mantissa matching)
    year: bool
    start: float
    end: float
    text: str


def _bigger_ahead(toks, j: int, scale: float) -> bool:
    """Whether the number words from j on start a second number rather than continuing this one across an 'and':
    they reach the same scale ("three thousand and two thousand", "one hundred and two hundred"), or a bigger one
    after a thousand or more. After 'hundred' a bigger scale continues: "one hundred and thirty-six million" is
    136 million (the hundred multiplies inside the million group)."""
    while j < len(toks) and (toks[j][0] in _UNITS or toks[j][0] in _TENS or toks[j][0] in _SCALES):
        s = _SCALES.get(toks[j][0], 0)
        if s == scale or (s > scale and scale >= 1e3):
            return True
        j += 1
    return False


def spoken_numbers(words: list[tuple[str, float, float]]) -> list[SpokenNumber]:
    """Numbers in spelled-out narration: "twenty two billion dollars" -> 22e9 $, "eleven and a half
    billion" -> 11.5e9, "ninety seven percent" -> 97 %, "nineteen eighty one" -> 1981 (year),
    "two thousand eight" -> 2008 (year), "five point three billion" -> 5.3e9."""
    toks, stop = [], []   # stop[k]: punctuation follows token k ("nineteen seventy-two, one" is 1972 then 1, not 92)
    for w, s, e in words:
        parts = [p for p in w.split("-") if _norm(p)]
        for q, p in enumerate(parts):
            toks.append((_norm(p), s, e))
            stop.append(bool(_PUNCT_END.search(p)) or (q == len(parts) - 1 and bool(_PUNCT_END.search(w))))
    num = lambda t: t in _UNITS or t in _TENS
    out, i, N = [], 0, len(toks)
    while i < N:
        if not num(toks[i][0]):
            i += 1
            continue
        n = next((q + 1 for q in range(i, N) if stop[q]), N)   # a number never runs across punctuation
        j = i
        total, cur, scale_seen, k = 0.0, 0.0, 1.0, i
        while j < n:
            t = toks[j][0]
            if num(t):
                cur += _UNITS.get(t, _TENS.get(t, 0))
            elif t == "point" and j + 1 < n and toks[j + 1][0] in _UNITS:
                digits = ""
                while j + 1 < n and toks[j + 1][0] in _UNITS and _UNITS[toks[j + 1][0]] < 10:
                    digits += str(_UNITS[toks[j + 1][0]])
                    j += 1
                cur += float("0." + digits)
            elif t == "and" and j + 2 < n and toks[j + 1][0] == "a" and toks[j + 2][0] == "half":
                cur += 0.5
                j += 2
            elif t == "and" and j > i and toks[j - 1][0] in ("hundred", "thousand") and j + 1 < n and num(toks[j + 1][0]) \
                    and not _bigger_ahead(toks[:n], j + 1, _SCALES[toks[j - 1][0]]):
                # "eight thousand and forty-three", "two hundred and seventy-three": one number, not 8,000 then 43
                # ("three thousand and two thousand" stays two numbers)
                pass
            elif t == "hundred":
                cur = (cur or 1) * 100
            elif t in _SCALES:
                total += (cur or 1) * _SCALES[t]
                cur, scale_seen = 0.0, max(scale_seen, _SCALES[t])
                ahead = [x for x, _, _ in toks[j + 1:min(j + 5, n)]]
                # "two thousand eight" continues; "eleven and a half billion. One piece" does not
                if t != "thousand" and not any(x in _SCALES and _SCALES[x] < _SCALES[t] for x in ahead):
                    j += 1
                    break
            else:
                break
            j += 1
        seq = [t for t, _, _ in toks[i:j]]
        value, year = total + cur, False
        # "nineteen eighty one", "twenty twenty five": two pairs, the first 10-20, the second >= 10
        pairs, q = [], 0
        while q < len(seq) and num(seq[q]):
            v = _UNITS.get(seq[q], _TENS.get(seq[q], 0))
            if seq[q] in _TENS and q + 1 < len(seq) and seq[q + 1] in _UNITS and 0 < _UNITS[seq[q + 1]] < 10:
                v += _UNITS[seq[q + 1]]
                q += 1
            pairs.append(v)
            q += 1
        if q == len(seq) and len(pairs) == 2 and 10 <= pairs[0] <= 20 and pairs[1] >= 10:
            value, year = pairs[0] * 100 + pairs[1], True
        elif seq[:2] == ["two", "thousand"] and 2000 <= value < 2100 and value == int(value):
            year = True
        unit, k = "", j
        if k < n and toks[k][0] in UNIT_WORDS:
            unit = UNIT_WORDS[toks[k][0]]
            k += 1
        out.append(SpokenNumber(float(value), unit, scale_seen, year, toks[i][1], toks[k - 1][2],
                                " ".join(t for t, _, _ in toks[i:k])))
        i = max(k, i + 1)
    return out


_PUNCT_END = re.compile(r"[,.;:!?\u2026\u2014\u2013)\]\"']$")


# a digit run glued to a letter ("S4" a diagram state, "Q3" a chapter pill, "fit_s1" a focus) is a name, not a figure
_SCREEN_NUM = re.compile(r"(?<![A-Za-z_\d.,])(\d[\d,]*(?:\.\d+)?)\s*(billion|million|bn|[BMK](?![a-z])|%|¢)?")
_SCALE_SUFFIX = {"B": 1e9, "billion": 1e9, "bn": 1e9, "M": 1e6, "million": 1e6, "K": 1e3}
# "June 26, 2020", "Jun 15": a day of the month is not a figure the narration could be saying
_DATE = re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s*\d{1,2}\b", re.I)


def screen_numbers(text: str) -> list[tuple[float, float]]:
    """(value, mantissa) for numbers in OCR or prop text: "$21.9B" -> (21.9e9, 21.9), "97%" -> (97, 97)."""
    out = []
    for m in _SCREEN_NUM.finditer(_DATE.sub(" ", text)):
        raw = m.group(1).replace(",", "")
        try:
            v = float(raw)
        except ValueError:
            continue
        scale = _SCALE_SUFFIX.get(m.group(2) or "", 1.0)
        out.append((v * scale, v))
    return out


def _suffix_scale(suffix) -> float:
    s = str(suffix or "").strip()
    return _SCALE_SUFFIX.get(s, _SCALE_SUFFIX.get(s[:1], 1.0) if s[:1] in "BMK" else 1.0)


# prop keys whose strings never reach the screen: names, references, states, narration notes, style switches
UNSHOWN_KEYS = {"id", "name", "what", "state", "from_state", "focus", "from_focus", "accent", "enter", "exit", "on",
                "foci", "kind", "glyph", "font", "anchor", "change", "style", "tone", "count", "subject", "set", "order",
                "hide", "reveal", "light", "src", "clip", "image", "asset", "href", "path", "layout", "look", "world"}


def props_numbers(props) -> list[tuple[float, float]]:
    """Numbers a graphic is meant to show: "value" fields scaled by their suffix (or the chart's
    value_suffix), and numbers written in its strings (titles, labels). Layout numbers (delays, zoom,
    coordinates, dates), names and references (UNSHOWN_KEYS) are ignored."""
    out = []

    def walk(x, suffix=None):
        if isinstance(x, dict):
            suffix = x.get("value_suffix", suffix)
            v = x.get("value")
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                scale = _suffix_scale(x.get("suffix", suffix))
                out.append((float(v) * scale, float(v)))
            for k, y in x.items():
                if k != "value" and k not in UNSHOWN_KEYS:
                    walk(y, suffix)
        elif isinstance(x, list):
            for y in x:
                walk(y, suffix)
        elif isinstance(x, str):
            out.extend(screen_numbers(x))
    walk(props or {})
    return out


def _spine_numbers(props: dict) -> list[tuple[float, float]]:
    """A spine diagram shows only the elements alive in the beat's state (entered at or before it, not yet exited);
    its spec holds every state's numbers and each state's narration ("what"), most of which this shot never shows
    (salad_back u097, state S6, was matched to "four cents" through an element that enters at "S4")."""
    spec = props.get("spec") or {}
    order = [st.get("name") for st in spec.get("states") or []]
    pos = {n: i for i, n in enumerate(order)}
    states = [x for x in (props.get("state"), props.get("from_state")) if x in pos]
    if not states:
        return props_numbers({"title": spec.get("title")})
    out = []
    for e in spec.get("elements") or []:
        a = pos.get(e.get("enter"), 0)
        z = pos.get(e.get("exit"), len(order))
        if not any(a <= pos[s] < z for s in states):
            continue
        for k in ("label", "text", "sub", "note"):
            if isinstance(e.get(k), str):
                out += screen_numbers(e[k])
        if e.get("kind") == "counter" and e.get("value"):
            sc = _suffix_scale(e.get("suffix"))
            out.append((float(e["value"]) * sc, float(e["value"])))
    return out


def shown_numbers(graphic: dict) -> list[tuple[float, float]]:
    """Numbers a graphic beat puts on screen, by component."""
    props = graphic.get("props") or {}
    if graphic.get("component") == "spine_diagram" and isinstance(props.get("spec"), dict):
        return _spine_numbers(props)
    return props_numbers(props)


def number_matches(sp: SpokenNumber, cands: list[tuple[float, float]], rel: float = 0.06) -> bool:
    """Spoken vs shown, within `rel` ("about twenty two billion" matches $21.9B). Years match exactly.
    When only one side carries a scale ("American, ten" over "$10.0B"), mantissas are compared."""
    v = abs(sp.value)
    mant = v / sp.scale if sp.scale > 1 else v
    for full, m in cands:
        full, m = abs(full), abs(m)
        if sp.year:
            if full == v:
                return True
            continue
        if v == 0:
            if full == 0:
                return True
            continue
        if abs(full - v) <= rel * v:
            return True
        one_scaled = (sp.scale > 1) != (full != m)
        if one_scaled and abs(m - mant) <= rel * mant:
            return True
        if sp.unit == "¢" and abs(full - v / 100) <= rel * v / 100:  # "2 cents" shown as "$0.02"
            return True
    return False


def number_plan(numbers: list[SpokenNumber], beats: list[dict], fps: int) -> list[tuple[SpokenNumber, dict]]:
    """Which graphic is meant to show each spoken number: the graphic beat on screen when it is spoken if
    its props hold the number, else the nearest graphic whose props hold it (within 12 s). Years and bare
    small numbers ("one mile in seven") are only checked against the graphic on screen."""
    graphics = [b for b in beats if b.get("graphic")]
    pn = {b["id"]: shown_numbers(b["graphic"]) for b in graphics}
    out = []
    for sp in numbers:
        t = sp.start + 0.15
        on = next((b for b in graphics if b["start_frame"] / fps <= t < (b["start_frame"] + b["duration_frames"]) / fps), None)
        if on is not None and number_matches(sp, pn[on["id"]]):
            out.append((sp, on))
            continue
        if sp.year or (sp.value < 10 and not sp.unit and sp.scale == 1):
            continue
        near = [b for b in graphics if number_matches(sp, pn[b["id"]])]
        near = [b for b in near if min(abs(b["start_frame"] / fps - t),
                                       abs((b["start_frame"] + b["duration_frames"]) / fps - t)) < 12]
        if near:
            out.append((sp, min(near, key=lambda b: abs(b["start_frame"] / fps - t))))
    return out


def number_sync(pairs: list[tuple[SpokenNumber, dict]], fps: int, seen: dict[tuple[str, float], float | None],
                lead_ok: float = 0.35) -> list[Finding]:
    """pairs from number_plan; seen[(beat id, spoken start)] = seconds after the word starts at which OCR
    first read the number on screen (None: never while that beat was up). The number should be visible
    by the time it is said (lead_ok of slack)."""
    out = []
    for sp, b in pairs:
        s, e = b["start_frame"] / fps, (b["start_frame"] + b["duration_frames"]) / fps
        label = f'"{sp.text}" ({sp.value:g}{sp.unit})'
        if sp.start + 0.15 < s - lead_ok:
            out.append(Finding("number_sync", round(sp.start, 2), f"{label} is spoken {s - sp.start:.1f}s before "
                               f"{b['id']} shows it", "cut to the graphic on the number, or move the line", "major", b["id"]))
            continue
        if sp.start > e:
            out.append(Finding("number_sync", round(sp.start, 2), f"{label} is spoken {sp.start - e:.1f}s after "
                               f"{b['id']} (which shows it) has left the screen", "hold the graphic through the line",
                               "major", b["id"]))
            continue
        lag = seen.get((b["id"], sp.start), "missing")
        if lag == "missing":
            continue
        if lag is None:
            out.append(Finding("number_sync", round(sp.start, 2), f"{label} is spoken over {b['id']} but OCR never "
                               "reads it on screen during the beat", "check the graphic draws that value (and that "
                               "it is large enough to read)", "major", b["id"]))
        elif lag > lead_ok:
            out.append(Finding("number_sync", round(sp.start, 2), f"{label} only becomes readable {lag:.1f}s after it "
                               f"is spoken ({b['id']})", "start the reveal before the word (pop, not a slow count)",
                               "major" if lag > 1.0 else "minor", b["id"], {"lag": round(lag, 2)}))
    return out


# --------------------------------------------------------------------------- graphic fill & legibility

def bg_residual(img: np.ndarray) -> np.ndarray:
    """Per-pixel distance from a smooth background (a quadratic surface per channel fitted robustly, so
    paper colour, vignette and gradients are background and type, marks and pictures are not)."""
    import cv2
    h, w = img.shape[:2]
    s = cv2.resize(img, (160, 90), interpolation=cv2.INTER_AREA).astype(np.float32).reshape(-1, 3)
    yy, xx = np.mgrid[0:90, 0:160]
    x, y = (xx / 160 - .5).ravel(), (yy / 90 - .5).ravel()
    A = np.stack([np.ones_like(x), x, y, x * x, y * y, x * y], 1)
    # Start from the ground, not from every pixel: the commonest colour (coarse bins) and what is near it. A figure that
    # covers a third of the frame (a spot_bleed "$40M" on an orange field) otherwise pulls the first fit halfway to
    # its own colour, and the robust loop then keeps the glyphs and drops half the field (salad_back u061: the whole
    # lower half read as one ink blob, the figure as 48 px).
    q = (s // 24).astype(np.int32)
    code = q[:, 0] * 4096 + q[:, 1] * 64 + q[:, 2]
    vals, counts = np.unique(code, return_counts=True)
    mode = s[code == vals[counts.argmax()]].mean(0)
    keep = np.abs(s - mode).max(1) < 40
    if keep.mean() < 0.15:  # no dominant ground (a photo): fit everything, as before
        keep = np.ones(len(x), bool)
    for _ in range(4):
        coef, *_ = np.linalg.lstsq(A[keep], s[keep], rcond=None)
        res = np.abs(s - A @ coef).max(1)
        keep = res < max(8.0, float(np.percentile(res[keep], 60)))
    X = (np.arange(w, dtype=np.float32) / w - .5)[None, :]
    Y = (np.arange(h, dtype=np.float32) / h - .5)[:, None]
    out = np.zeros((h, w), np.float32)
    for c in range(3):
        a = coef[:, c]
        bg = a[0] + a[1] * X + a[2] * Y + a[3] * X * X + a[4] * Y * Y + a[5] * X * Y
        out = np.maximum(out, np.abs(img[..., c].astype(np.float32) - bg))
    return out


INK_THRESHOLD = 24  # residual (0-255) above which a pixel is content, not paper


HERO_INK_STRONG = 48  # residual above which a pixel is a glyph's body, not its soft shadow


def _open2(m: np.ndarray) -> np.ndarray:
    import cv2
    return cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))


def ink_mask(img: np.ndarray) -> np.ndarray:
    return _open2((bg_residual(img) > INK_THRESHOLD).astype(np.uint8))


def ink_share(img: np.ndarray) -> float:
    return float(ink_mask(img).mean())


CAPTION_TOP = 0.74     # burned-in captions sit below this share of the height ...
CAPTION_SIDE = 0.20    # ... and inside the middle (1 - 2 x this) of the width


def picture_mask(h: int, w: int) -> np.ndarray:
    """The frame minus the caption box's zone: everything above CAPTION_TOP, and the bottom band's outer fifths (a
    bleed figure rising from the bottom edge shows there; a caption, centred, does not)."""
    m = np.ones((h, w), bool)
    m[int(h * CAPTION_TOP):, int(w * CAPTION_SIDE):int(w * (1 - CAPTION_SIDE))] = False
    return m


def picture_ink(img: np.ndarray) -> float:
    """Ink share over picture_mask: what a card shows, without the caption that happens to be up. A caption box on a
    cut frame made an empty card read 20-50% of its settled ink (salad_back u017, u052), and its word-by-word
    arrival moved the entry series."""
    m = picture_mask(*img.shape[:2])
    return float(ink_mask(img)[m].mean())


CARD_COMPONENTS = {"big_number", "title_card", "quote", "number_callout", "lower_third", "ticker", "hero_number"}
# v2.5 Stage scenes place objects (portraits, prints, a quote, a name wall, a plate) on the stage: they are not
# charts, so the chart-body fill rule does not apply; their labels are the stage's tracked caps (chrome class).
# Stage CHARTS (bar_chart, comparison drawn on the stage) are not in this set: the fill, sliver and skinny-bar rules
# apply to them against the stage ground (D2). Type size on every component is layout_qc's job (T1).
STAGE_OBJECT_SCENES = {"portrait_frame", "portrait_roster", "photo_prop", "doc_quote", "name_wall", "illustration_plate",
                       "money_pipe", "spine_diagram"}
BODY_MIN = 0.25         # chart body (title, kicker and source line removed) must cover >= 25% of the frame
HERO_MIN_PX = 160       # a big-number card's number must stand >= 160 px (box height at 1080p)
HERO_WORD_MIN_PX = 84   # a phrase card's glyphs: the one-line cards that were wrong stood ~75 px, two-line ones 94-122 px
                        # (salad_back u091 "RECEIPTS AGAINST THE TANKS" reads 94 px and is a full card)
TEXT_MAJOR_PX = 30      # essential text: OCR box height at 1080p (glyph cap height is ~0.7 of it)
TEXT_MINOR_PX = 34
CHROME_MIN_PX = 24      # kicker and source lines
BAR_RATIO_MIN = 0.40    # bar thickness / bar pitch
BAR_AREA_MIN = 0.25     # D2: the bars' joint box over the frame (a 2-3 bar "versus" chart should fill it)
SLIVER_RATIO = 0.12     # D2: a bar shorter than this share of the longest reads as a sliver, not a value


def chrome_lines(lines, H: int):
    """OCR lines that are frame furniture: the kicker and title block at the top, the source at the bottom."""
    return [(t, bb) for t, bb in lines if bb[1] + bb[3] > 0.9 * H or bb[1] < 0.16 * H or _is_kicker(t, bb[3] * 1080 / H)]


def _is_kicker(text: str, h_px: float) -> bool:
    """Small letter-spaced capitals ("JUNE 2020", "NEVER SPENT"): a kicker or a column tag, set small on
    purpose; reported with the furniture, not as an essential label."""
    letters = [c for c in text if c.isalpha()]
    return h_px < 40 and len(letters) >= 3 and sum(c.isupper() for c in letters) / len(letters) > 0.9


def layout_metrics(img: np.ndarray, lines, *, component: str = "") -> dict:
    """img: a full-resolution frame of a graphic; lines: ocr_lines(img). Returns body_share (bbox of the
    content once title/kicker/source are removed, as a share of the frame), hero_px (tallest OCR text),
    hero_ink_px (tallest glyph-like ink blob: display numerals OCR misses),
    min_text_px / min_chrome_px (smallest essential / furniture text) and bars (rectangles found)."""
    import cv2
    H, W = img.shape[:2]
    scale = 1080 / H
    small = cv2.resize(img, (960, int(960 * H / W)))
    res = bg_residual(small)
    m = cv2.resize(_open2((res > INK_THRESHOLD).astype(np.uint8)), (W, H), interpolation=cv2.INTER_NEAREST)
    # glyph heights are read on strong ink only: a soft drop shadow (residual ~24-48) welds a line of dark capitals
    # into one solid run, which the glyph test then skips as a panel (salad_back u107 read 44 px for 90 px capitals)
    strong = cv2.resize(_open2((res > HERO_INK_STRONG).astype(np.uint8)), (W, H), interpolation=cv2.INTER_NEAREST)
    chrome = chrome_lines(lines, H)
    body_lines = [(t, bb) for t, bb in lines if (t, bb) not in chrome]
    pad = int(6 / scale)
    for _, (x, y, w, h) in chrome:
        m[max(0, int(y) - pad):int(y + h) + pad, max(0, int(x) - pad):int(x + w) + pad] = 0
        strong[max(0, int(y) - pad):int(y + h) + pad, max(0, int(x) - pad):int(x + w) + pad] = 0
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    strong = cv2.morphologyEx(strong, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    ys, xs = np.nonzero(m)
    if len(xs) > 50:
        x0, x1 = np.percentile(xs, [1, 99])
        y0, y1 = np.percentile(ys, [1, 99])
        body = float((x1 - x0) * (y1 - y0) / (W * H))
    else:
        body = 0.0
    heights = [bb[3] * scale for _, bb in body_lines if re.search(r"[A-Za-z0-9]", _)]
    chrome_h = [bb[3] * scale for _, bb in chrome if re.search(r"[A-Za-z0-9]", _)]
    return {"body_share": round(body, 3), "hero_px": round(max(heights + chrome_h, default=0), 1),
            "hero_ink_px": round(hero_ink_px(strong, scale), 1),
            "min_text_px": round(min(heights, default=0), 1), "min_chrome_px": round(min(chrome_h, default=0), 1),
            "small_text": [t for t, bb in body_lines if bb[3] * scale < TEXT_MINOR_PX][:4],
            "bars": find_bars(img, m, scale), "scale": scale}


HERO_GLYPH_FILL_MAX = 0.75  # a glyph covers well under its box; a bar, panel or rule covers nearly all of it


def hero_ink_px(m: np.ndarray, scale: float) -> float:
    """Height (px at 1080p) of the tallest glyph-like ink blob in a body mask (chrome already removed).
    OCR reads a display numeral of ~470 px poorly or not at all, so a big-number card can look as if it
    had no number; the ink itself does not lie. Solid blocks (bars, panels, rules, a photo) are skipped
    by their fill: a glyph, or a run of glyphs merged by a glow, covers well under 3/4 of its box."""
    import cv2
    H = m.shape[0]
    n, _lab, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=8)
    best = 0.0
    for i in range(1, n):
        x, y, w, h, a = st[i]
        if h * scale < 40 or h > 0.85 * H or w < 4:
            continue
        if a / float(w * h) < HERO_GLYPH_FILL_MAX:
            best = max(best, h * scale)
    return best


BAR_FILL_MIN = 0.85     # a bar's outline covers >= 85% of its bounding box (holes - text set in it - count)
BAR_SOLID_MIN = 0.55    # and >= 55% of its pixels sit near its median colour (a photo panel does not)


def find_bars(img: np.ndarray, m: np.ndarray, scale: float) -> list[tuple[int, int, int, int]]:
    """Solid filled rectangles in the ink mask m (full resolution, chrome removed): bars of a bar chart or a
    comparison, horizontal or vertical, above or below a baseline. Text is not cut out first: a value set
    inside a thick bar would split it; instead an opening removes strokes, axes and grid lines (~3 px),
    the outline is taken whole (text inside is a hole and does not count against it), and the blob must be
    near-rectangular and of one colour."""
    import cv2
    H, W = m.shape[:2]
    k = max(3, int(round(9 / scale)))  # axis and grid lines (~3 px) and type strokes go, bars (>= 10 px) stay
    mb = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, np.ones((k, k), np.uint8))
    contours, _ = cv2.findContours(mb, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    lab = cv2.cvtColor(np.ascontiguousarray(img), cv2.COLOR_BGR2LAB).astype(np.float32)
    bars = []
    for c in contours:
        x, y, w, h = cv2.boundingRect(c)
        area = cv2.contourArea(c)
        if min(w, h) <= 6 or area < 0.0015 * W * H or area / float(w * h) < BAR_FILL_MIN:
            continue
        if w * h > 0.5 * W * H:  # a full panel, not a bar
            continue
        if x <= 1 or y <= 1 or x + w >= W - 1 or y + h >= H - 1:  # frame edges, vignette bands: not a bar
            continue
        px = lab[y:y + h, x:x + w][mb[y:y + h, x:x + w] > 0]
        if len(px) > 4000:
            px = px[:: len(px) // 4000]
        med = np.median(px, 0)
        if (np.abs(px - med).max(1) < 18).mean() < BAR_SOLID_MIN:
            continue
        bars.append((int(x), int(y), int(w), int(h)))
    return sorted(bars, key=lambda b: (b[1], b[0]))


def _stacked(bars, lo: int, ext: int) -> float:
    """Share of neighbouring bars (sorted along one axis) that do not overlap along it: 1.0 when the bars
    are laid out one after another on that axis (rows stack along y, columns along x)."""
    s = sorted(bars, key=lambda b: b[lo])
    tol = [0.1 * min(a[ext], b[ext]) for a, b in zip(s, s[1:])]
    return float(np.mean([b[lo] >= a[lo] + a[ext] - t for (a, b), t in zip(zip(s, s[1:]), tol)]))


def _spread(v) -> float:
    v = np.asarray(v, float)
    return float(v.std() / max(1.0, v.mean()))


def bar_geometry(bars: list[tuple[int, int, int, int]]) -> dict | None:
    """Thickness against pitch for a run of parallel bars (horizontal or vertical). The orientation comes from
    the layout, not each bar's shape (a short bar of a vertical chart, or one hanging below the baseline for a
    negative value, can be wider than tall): rows of horizontal bars do not overlap in y, columns of vertical
    bars do not overlap in x; if both or neither hold, the thickness is the dimension the bars share."""
    if len(bars) < 2:
        return None
    rows, cols = _stacked(bars, 1, 3), _stacked(bars, 0, 2)
    if rows != cols:
        horiz = rows > cols
    else:
        sw, sh = _spread([b[2] for b in bars]), _spread([b[3] for b in bars])
        horiz = sh < sw if abs(sh - sw) > 0.05 else np.median([w / max(1, h) for x, y, w, h in bars]) >= 1
    if horiz:
        centres = sorted(b[1] + b[3] / 2 for b in bars)
        thick = np.median([b[3] for b in bars])
    else:
        centres = sorted(b[0] + b[2] / 2 for b in bars)
        thick = np.median([b[2] for b in bars])
    pitch = np.median(np.diff(centres))
    return {"orientation": "horizontal" if horiz else "vertical", "thickness": float(thick), "pitch": float(pitch),
            "ratio": float(thick / pitch) if pitch > 0 else 1.0}


BAR_THICK_SPREAD = 0.6  # a chart's bars share one thickness: a blob thinner than 0.6x (or thicker than 1/0.6x) the main bar's
                        # is not one of them


def chart_bars(bars: list[tuple[int, int, int, int]]) -> list[tuple[int, int, int, int]]:
    """The bars of one chart among the solid blobs find_bars returns: those as thick as the biggest bar, across its
    length. A heavy title glyph is solid enough to pass find_bars (salad_back u106: the "M" of "$39M of receipts
    were forged", 72x58 px, read as a 72 px bar against 1726 px, a false sliver); a real sliver is short along the
    bar but exactly as thick as its neighbours."""
    if len(bars) < 2:
        return list(bars)
    big = max(bars, key=lambda b: b[2] * b[3])

    def same(k):  # k = 3: rows (thickness is the height); k = 2: columns
        return [b for b in bars if BAR_THICK_SPREAD * big[k] <= b[k] <= big[k] / BAR_THICK_SPREAD]
    rows, cols = same(3), same(2)
    if len(rows) != len(cols):  # the bars of a chart vary along their length, never across it
        return rows if len(rows) > len(cols) else cols
    return rows if big[2] >= big[3] else cols


def graphic_layout_findings(beat: dict, metrics: dict, t: float) -> list[Finding]:
    g = beat.get("graphic") or {}
    comp = g.get("component", "?")
    props = g.get("props") or {}
    out, bid = [], beat["id"]
    if comp in CARD_COMPONENTS:
        # OCR misses display numerals (~470 px); the tallest glyph-like ink blob stands in for them
        hero = max(metrics["hero_px"], metrics.get("hero_ink_px", 0))
        # a word card ("VALID AND FORGED RECEIPTS", two lines) cannot stand as tall as a lone number, nor should it
        word = props.get("text") and props.get("value") in (None, "")
        floor = HERO_WORD_MIN_PX if word else HERO_MIN_PX
        if comp in ("big_number", "hero_number") and hero and hero < floor:
            what = "the words stand" if word else "the number stands"
            out.append(Finding("graphic_fill", t, f"{bid} ({comp}): {what} {hero:.0f}px, under {floor}px",
                               "set the " + ("words" if word else "number") + " larger; it is the whole card", "major", bid,
                               {"hero_px": round(hero, 1), "floor": floor}))
    elif comp not in ("route_map", "map") and comp not in STAGE_OBJECT_SCENES and metrics["body_share"] < BODY_MIN:
        out.append(Finding("graphic_fill", t, f"{bid} ({comp}): the chart body covers {metrics['body_share']:.0%} of "
                           f"the frame (title and source excluded); the rest is empty paper",
                           "scale the diagram up to fill the safe area (>= 45% bbox), or give it more data / a "
                           "picture panel", "major", bid, {"body_share": metrics["body_share"]}))
    stage_obj = comp in STAGE_OBJECT_SCENES
    if metrics["min_text_px"] and metrics["min_text_px"] < (CHROME_MIN_PX if stage_obj else TEXT_MINOR_PX):
        sev = "minor" if stage_obj or metrics["min_text_px"] >= TEXT_MAJOR_PX else "major"
        out.append(Finding("legibility", t, f"{bid} ({comp}): smallest label is {metrics['min_text_px']:.0f}px high at "
                           f"1080p ({', '.join(repr(s) for s in metrics['small_text'][:3])})",
                           f"labels >= {TEXT_MINOR_PX}px box (~26px cap height); phones shrink 1080p ~3x", sev, bid,
                           {"min_text_px": metrics["min_text_px"]}))
    if comp == "bar_chart":
        want = len(props.get("bars") or [])
        geo = bar_geometry(chart_bars(metrics["bars"]))
        if want and len(metrics["bars"]) < want:
            out.append(Finding("graphic_fill", t, f"{bid}: {len(metrics['bars'])} of {want} bars are visible late in "
                               "the shot", "check small values still draw a visible bar (min length) and that every "
                               "bar has finished animating by mid-shot", "major", bid))
    elif comp == "comparison":
        # the kit draws a comparison as two stacked horizontal bars on a track (the "display" form has none)
        geo = bar_geometry(chart_bars(metrics["bars"]))
        if geo and geo["orientation"] != "horizontal":
            geo = None
    else:
        geo = None
    if comp in ("bar_chart", "comparison") and metrics.get("bars"):
        # D2 (Stage charts included): bars that fill too little of the frame, and slivers
        bars = chart_bars(metrics["bars"])
        H, W = 1080 / metrics["scale"], 1920 / metrics["scale"]
        x0, y0 = min(b[0] for b in bars), min(b[1] for b in bars)
        x1, y1 = max(b[0] + b[2] for b in bars), max(b[1] + b[3] for b in bars)
        area = (x1 - x0) * (y1 - y0) / float(W * H)
        want_n = len(props.get("bars") or []) if comp == "bar_chart" else 2
        if area < BAR_AREA_MIN and len(bars) <= max(3, want_n):
            out.append(Finding("graphic_fill", t, f"{bid} ({comp}): the bars fill {area:.0%} of the frame",
                               "a 2-3 value comparison is a 'versus': horizontal bars from a zero line, >= 120px thick, "
                               "values >= 96px, filling >= 60% of the safe area (or a true-scale comparison)", "major",
                               bid, {"bar_area": round(area, 3)}))
        g2 = bar_geometry(bars)
        if g2 and len(bars) >= 2:
            along = [b[2] if g2["orientation"] == "horizontal" else b[3] for b in bars]
            if min(along) < SLIVER_RATIO * max(along):
                out.append(Finding("skinny_bars", t, f"{bid} ({comp}): the smallest bar is {min(along) * metrics['scale']:.0f}px "
                                   f"against {max(along) * metrics['scale']:.0f}px: a sliver the eye cannot read as a value",
                                   "label the small value in large type at the bar, give it a minimum stub, or show the "
                                   "two magnitudes as a true-scale comparison", "major", bid,
                                   {"min_px": min(along), "max_px": max(along)}))
    if geo and geo["ratio"] < BAR_RATIO_MIN:
        out.append(Finding("skinny_bars", t, f"{bid}: bars are {geo['thickness'] * metrics['scale']:.0f}px thick on a "
                           f"{geo['pitch'] * metrics['scale']:.0f}px pitch ({geo['ratio']:.0%})",
                           "bars should fill ~60-70% of their row; widen them and put the value label inside or "
                           "at the bar end in large type", "major", bid, geo))
    return out


def blank_entry(beat_id: str, series: list[tuple[float, float]], settled: float, t0: float, *,
                frac: float = 0.35, check_at: float = 0.5) -> list[Finding]:
    """series: (seconds after the cut, picture ink share), from the cut frame. Still under `frac` of the settled
    content at check_at s: a slow card the viewer watches build from nothing. (An empty cut frame that fills within
    check_at is blank_cut's; one finding per beat, never both.)"""
    if settled <= 0.004:
        return []
    by = [(dt, v) for dt, v in series if dt <= check_at + 1e-6]
    if not by or by[-1][1] >= frac * settled:
        return []
    half = next((dt for dt, v in series if dt >= 0.1 and v >= 0.5 * settled), None)
    sev = "major" if half is None or half >= 1.0 else "minor"
    when = (f"reaches half its content {half:.1f}s after the cut" if half is not None
            else f"is still under half its content {series[-1][0]:.1f}s after the cut")
    return [Finding("blank_entry", round(t0, 2), f"{beat_id} is near-empty for its first {check_at:.1f}s and {when}",
                    "start the card with its main element already drawn (pop the number, draw the axis and the first "
                    "bar on frame 0), or cut to it later", sev, beat_id, {"t_half": half})]


# A macro insert's stamp, signature or ledger figure is a HIT: the line is set first and the hit lands on its word
# (~1 s in). Measured against the settled frame (the stamp is most of its ink) the set-up reads "near-empty", but the
# viewer is reading the line: salad_back u083/u124/u131 were three false blank_entry findings. The cut frame itself
# must still not be empty (blank_cut), and a hit that never comes is empty_graphic's.
HIT_INSERTS = {"stamp", "signature", "ledger"}
HIT_SETUP_S = 0.6   # a hit insert's set-up is drawn by now; its hit lands on its word (~1 s in)


def is_hit_insert(graphic: dict) -> bool:
    return graphic.get("component") == "macro_insert" and (graphic.get("props") or {}).get("kind") in HIT_INSERTS


BLANK_CUT_FIRST = 0.25   # picture ink on the cut frame under this share of the settled card: an empty field (a ruled
                         # paper ground alone reads 0.15-0.20 of a settled type card; a card's set-up line or a bleed
                         # figure's top already on the cut frame read 0.28+)
BLANK_CUT_NEXT = 0.60    # filled to this share 0.1 s later: a one-frame blank (a flash), not a slow fade
BLANK_CUT_MANY = 5       # this many in one film is a habit of a component, not one slow card


# What the cut frame is missing against the settled card, pixel by pixel (caption box excluded). The ink-share ratio
# above misses a card on a ground that is itself ink (ruled paper: its lines read 0.027 of the picture, a quarter of a
# small settled card) and a route map whose frame and compass are up before the map draws (0.018 against 0.03):
# salad_back u021/u035/u052/u057/u064/u075/u091/u104/u109/u110/u132/u135/u142. Measured instead: the settled card's
# ink that is absent on the cut frame (missing), the new elements already drawn there (drawn), and the cut frame's own
# picture ink (cut_ink: a bleed figure rising from the bottom edge, salad_back u061/u079, reads 0.06-0.13).
VS_MISSING = 0.60   # this share of the settled card's ink is absent on the cut frame (true blank cuts 0.69-0.98;
                    # a card whose first element is up, 0.03-0.54)
VS_DRAWN = 0.20     # under this share of the new elements is drawn at >= 1/5 of its contrast (blank cuts <= 0.17)
VS_CUT_INK = 0.033  # and the cut frame's picture ink is under this (paper ground and map frame alone, <= 0.028; a
                    # number fading up on its paper card, salad_back u068, 0.037)
VS_DIFF = 20        # grey levels: a settled pixel this far from the cut frame's is not drawn yet
VS_DRAWN_AT = 0.2   # a new element showing this share of its settled contrast on the cut frame is "drawn"
VS_BLOB_MIN = 150   # px (at 640 wide): smaller new elements are noise (grain, a glint)


def cut_vs_settled(m0: np.ndarray, g0: np.ndarray, mS: np.ndarray, gS: np.ndarray) -> dict | None:
    """Compare the cut frame (ink mask m0, grey g0) with the settled frame (mS, gS), both at 640 wide, over
    picture_mask. Returns {missing, drawn, cut_ink} (shares) or None for a settled frame with no picture ink."""
    import cv2
    pm = picture_mask(*g0.shape[:2])
    m0, mS = m0.astype(bool), mS.astype(bool)
    S = mS & pm
    if S.sum() < 0.004 * pm.sum():
        return None
    g0f, gSf = g0.astype(np.float32), gS.astype(np.float32)
    bgS = float(np.median(gSf[pm & ~mS])) if (pm & ~mS).any() else float(np.median(gSf))
    bg0 = float(np.median(g0f[pm & ~m0])) if (pm & ~m0).any() else float(np.median(g0f))
    dS, d0 = gSf - bgS, g0f - bg0
    new = S & (np.abs(gSf - g0f) > VS_DIFF)
    missing = float((new & ~m0).sum() / S.sum())
    shown = np.clip(d0 / np.where(np.abs(dS) < 1, 1, dS), 0, 1)
    w = np.abs(dS)
    n, lab = cv2.connectedComponents(cv2.dilate(new.astype(np.uint8), np.ones((3, 3), np.uint8), iterations=4))
    drawn = tot = 0
    for i in range(1, n):
        c = (lab == i) & S
        a = int(c.sum())
        if a < VS_BLOB_MIN:
            continue
        tot += a
        if float((shown[c] * w[c]).sum() / max(1e-6, w[c].sum())) >= VS_DRAWN_AT:
            drawn += a
    return {"missing": round(missing, 3), "drawn": round(drawn / max(1, tot), 3),
            "cut_ink": round(float((m0 & pm).sum() / pm.sum()), 4)}


def blank_by_vs(vs: dict | None) -> bool:
    return bool(vs) and vs["missing"] >= VS_MISSING and vs["drawn"] < VS_DRAWN and vs["cut_ink"] < VS_CUT_INK


def blank_cut(beat_id: str, series: list[tuple[float, float]], settled: float, t0: float,
              vs: dict | None = None) -> list[Finding]:
    """The cut lands on an empty frame: the card fills in within blank_entry's 0.5 s, so blank_entry passes it, but
    the cut shows bare ground before the content. Was: the Spotlight type cards of the salad-oil film each opened on
    an empty colour field (text faded up from opacity 0), and every photo prop on an empty stage (the photo faded
    up from 0: on the navy stage that frame also read as a "black frame" at the segment join). One blank frame
    before a full card is a visible flash, so it counts too (its data says so: one_frame).
    series: (seconds after the cut, picture ink share), starting at the cut frame (0.0)."""
    if settled <= 0.004 or not series or series[0][0] > 1e-6:
        return []
    first = series[0][1]
    nxt = next((v for dt, v in series[1:] if dt <= 0.12), None)
    if first >= BLANK_CUT_FIRST * settled:
        if not blank_by_vs(vs):
            return []
        return [Finding("blank_cut", round(t0, 2), f"{beat_id} cuts in before its card is drawn ({vs['missing']:.0%} "
                        "of the settled picture is missing on the cut frame; only its ground or frame is up)",
                        "draw the card's main element on the cut frame (arrive from >= 40% opacity, never from 0)",
                        "minor", beat_id, {"first": round(first / settled, 3), "next": round((nxt or 0) / settled, 3),
                                           "one_frame": False, "vs": vs})]
    flash = nxt is not None and nxt >= BLANK_CUT_NEXT * settled
    return [Finding("blank_cut", round(t0, 2), f"{beat_id} cuts in on a near-empty frame ({first / settled:.0%} of its "
                    f"settled content on the cut frame, {(nxt or 0) / settled:.0%} 0.1s later)",
                    "draw the card's main element on the cut frame (arrive from >= 40% opacity, never from 0)",
                    "minor", beat_id, {"first": round(first / settled, 3), "next": round((nxt or 0) / settled, 3),
                                       "one_frame": flash})]


def entry_findings(beat_id: str, series, settled: float, t0: float, *, hit: bool = False, lead: float = 0.0,
                   cuts: list | None = None, vs: dict | None = None) -> list[Finding]:
    """blank_entry, or else blank_cut (appended to `cuts`, which blank_cut_summary folds): one finding per beat.
    lead: seconds of a designed dip or dissolve at the head of the beat (its first frames are black, or the shot
    before; salad_back u015/u090/u121/u140 open on a dip's black): the card's own entry starts after it."""
    if lead > 0:
        series = [(round(dt - lead, 3), v) for dt, v in series if dt >= lead - 1e-6]
        t0 += lead
    slow = [] if hit else blank_entry(beat_id, series, settled, t0)
    if not slow and cuts is not None:
        if hit:
            # a hit insert's cut frame is judged against its set-up (the line before the hit lands), not the settled
            # card the hit dominates: salad_back u041/u060/u085 show their ledger line and outlined figure on the cut
            setup = max((v for dt, v in series if dt <= HIT_SETUP_S), default=0.0)
            cuts += blank_cut(beat_id, series, setup or settled, t0, None)
        else:
            cuts += blank_cut(beat_id, series, settled, t0, vs)
    return slow


def drop_seam_blacks_at_blank_cuts(found: list[Finding], cuts: list[Finding], beats: list[dict],
                                   fps: int) -> list[Finding]:
    """A photo that fades up from 0 on the navy stage reads as a 'black frame' at the segment join on its cut frame:
    that is the beat's blank cut, reported once (as blank_cut)."""
    starts = {b["id"]: b["start_frame"] for b in beats}
    blank = {starts[f.beat] for f in cuts if f.beat in starts}
    return [f for f in found if not (f.check == "seam_join" and f.data.get("kind") == "black"
                                     and f.data.get("frame") in blank)]


HERO_CLEAR_PX = 2 * HERO_MIN_PX  # a card figure standing this tall is not "a small figure in an empty frame"


def clear_big_figures(found: list[Finding], layout: dict[str, dict]) -> list[Finding]:
    """darkspace judges a hero card by its content box only; a lone figure 300+ px tall with a one-line sub spans
    19% of the picture and is a full card (salad_back u024: a 344 px "$4"), while the ep01 v8 sparse phrase cards
    (box 0.11-0.19) stood well under it. The glyph height graphic_layout_findings measured settles it."""
    def big(f: Finding) -> bool:
        m = layout.get(f.beat) or {}
        return max(m.get("hero_ink_px", 0), m.get("hero_px", 0)) >= HERO_CLEAR_PX
    return [f for f in found if not (f.check == "darkspace" and f.data.get("hero") and big(f))]


CAP_HEIGHT = 0.7   # a display face's capitals and figures stand ~0.7 of its CSS size


def clear_probed_heroes(found: list[Finding], plan: dict, probe: dict) -> list[Finding]:
    """graphic_fill's hero height is read off the pixels (OCR, then ink blobs), and both fail on the biggest figures:
    a 795px "$8M" filling the frame is subtracted as background, a hatched "$39M" breaks into strips (salad_back
    current code u023 read 65px, u106 134px). The layout probe's renderer-measured size of the beat's figure (or
    word card) settles it: a hero whose drawn text stands over the floor is not reported."""
    k = 1080 / float(probe.get("height") or plan.get("height") or 1080)
    frames = {int(f): v for f, v in (probe.get("frames") or {}).items()}
    spans = {b["id"]: (b["start_frame"], b["start_frame"] + b["duration_frames"]) for b in plan.get("beats") or []}

    def tall(f: Finding) -> bool:
        s, e = spans.get(f.beat, (0, -1))
        px = [x.get("px", 0) * k * CAP_HEIGHT for fr, xs in frames.items() if s <= fr < e for x in xs
              if x.get("role") == "graphic" and x.get("opacity", 1) >= 0.3 and re.search(r"[A-Za-z0-9]", x.get("text", ""))]
        return bool(px) and max(px) >= f.data.get("floor", HERO_MIN_PX)
    return [f for f in found if not (f.check == "graphic_fill" and "hero_px" in f.data and tall(f))]


def blank_cut_summary(found: list[Finding], comps: dict[str, str]) -> list[Finding]:
    """Many blank cuts from one component are one root cause: report it once, major, naming the component."""
    by: dict[str, list[Finding]] = {}
    for f in found:
        by.setdefault(comps.get(f.beat, "?"), []).append(f)
    out = []
    for comp, fs in by.items():
        if len(fs) >= BLANK_CUT_MANY:
            out.append(Finding("blank_cut", fs[0].at, f"{len(fs)} {comp} shots open on a near-empty frame "
                               f"({', '.join(f.beat for f in fs[:6])}{'...' if len(fs) > 6 else ''})",
                               f"the {comp} component (or its world composition) must draw its words on the cut frame",
                               "major", data={"beats": [f.beat for f in fs], "component": comp}))
        else:
            out += fs
    return out


# --------------------------------------------------------------------------------- documents & motion

def longest_run(mask: np.ndarray) -> tuple[int, int]:
    """(length, start index) of the longest run of True."""
    best, best_at, cur, at = 0, 0, 0, 0
    for i, v in enumerate(mask):
        if v:
            if cur == 0:
                at = i
            cur += 1
            if cur > best:
                best, best_at = cur, at
        else:
            cur = 0
    return best, best_at


HOLD_STILL = 1.0   # frame diff under which a document is readable (a slow push-in is ~0.7)
HOLD_MIN = 1.5     # seconds


def document_hold(beat_id: str, diffs: np.ndarray, fps: int, t0: float, after: float = 0.0) -> list[Finding]:
    """diffs: frame-to-frame differences across the beat. The document must hold still for HOLD_MIN s at
    some point after `after` s (the highlight)."""
    skip = int(max(after, 0.3) * fps)
    seg = diffs[skip:max(skip, len(diffs) - 2)]
    if len(seg) >= 5:  # one-frame blips (a highlight pulse, grain) don't break a hold
        from scipy.ndimage import median_filter
        seg = median_filter(seg, size=5, mode="nearest")
    n, at = longest_run(seg < HOLD_STILL)
    if n / fps >= HOLD_MIN:
        return []
    moving = float(np.median(diffs)) if len(diffs) else 0.0
    return [Finding("document_hold", round(t0 + (skip + at) / fps, 2),
                    f"{beat_id}: the document never holds still {HOLD_MIN:.1f}s to be read (longest still {n / fps:.1f}s, "
                    f"median motion {moving:.1f})", "land the camera move, then hold the highlighted line >= 1.5 s "
                    "before the cut", "major" if n / fps < 1.0 else "minor", beat_id, {"still_s": round(n / fps, 2)})]


SPIKE_MIN, SPIKE_X = 3.0, 6.0   # an interior frame diff above max(3, 6x the clip median) is a jump
DEFORM_MAX = 0.18               # 99th pct of |divergence| or |curl| of the flow field at 320x180


def flow_stats(a: np.ndarray, b: np.ndarray) -> tuple[float, float]:
    import cv2
    f = cv2.calcOpticalFlowFarneback(a, b, None, 0.5, 3, 15, 3, 5, 1.2, 0)
    div = np.gradient(f[..., 0], axis=1) + np.gradient(f[..., 1], axis=0)
    curl = np.gradient(f[..., 1], axis=1) - np.gradient(f[..., 0], axis=0)
    return float(np.percentile(np.abs(div), 99)), float(np.percentile(np.abs(curl), 99))


# v2.6 house transitions drawn inside the incoming beat (frames at 30 fps; see renderer/src/motion/MotionBeat.tsx)
TRANSITION_FRAMES = {"hard_cut": 0, "crossfade": 12, "dip_to_black": 9, "whip": 10, "push": 22, "slide": 16, "iris": 18}


PAN_FRAMES = 14      # a sequence pan's default length (renderer and planner, fe866af) ...
MAX_PAN_FRAMES = 16  # ... and the renderer's cap on it (renderer/src/motion/world.ts MAX_PAN_FRAMES)


def transition_length(beat: dict, plan: dict) -> int:
    """Frames at the head of `beat` taken by its way in (transition, carry flight or camera pan): designed
    motion that the jump checks must not read as a pop."""
    n = TRANSITION_FRAMES.get(beat.get("transition_in") or "hard_cut", 0)
    carry = beat.get("carry") or {}
    if carry:
        n = max(n, ((plan.get("motion") or {}).get("carry_frames") or 20))
    for sq in plan.get("sequences") or []:
        if beat["id"] in (sq.get("beats") or [])[1:]:
            n = max(n, min(sq.get("pan_frames") or PAN_FRAMES, MAX_PAN_FRAMES))  # the pan actually drawn
    n = carry.get("frames") or beat.get("transition_frames") or n
    return int(round(n * plan.get("fps", 30) / 30))


def motion_artifacts(beat_id: str, low: np.ndarray, diffs: np.ndarray, fps: int, t0: float,
                     edge: int = 15, head: int | None = None) -> list[Finding]:
    """Best-effort morph/melt detection for generated clips (low: the beat's grey frames at 320x180).

    - jumps: an interior frame whose change is far above the clip's typical motion (a melt, a pop, a loop
      seam). Transitions in the first/last `edge` frames (0.5 s; crossfades run 10-12 frames) are ignored;
      `head` widens the start for a longer designed way in (a camera pan, a carry: `transition_length`).
    - non-rigid flow: dense optical flow that stretches and swirls (99th percentile divergence or curl);
      camera moves and rigid object motion keep these low, morphing hands and faces raise them.
    - ghosting: blended frames (see `ghosting`).
    Limits: it cannot tell an intended transformation (smoke, water, a dissolve inside the clip) from a
    morph, misses slow warps under ~1% of the frame per frame, and says nothing about anatomy or text
    garbling in a still-looking frame; the vision pass covers those."""
    out = []
    lead = max(edge, (head or 0) + 2)
    inner = diffs[lead:len(diffs) - edge]
    if len(inner) < 6:
        return out
    med = float(np.median(inner))
    spikes = np.nonzero(inner > max(SPIKE_MIN, SPIKE_X * med))[0]
    if len(spikes):
        at = t0 + (lead + int(spikes[0])) / fps
        out.append(Finding("motion_artifacts", round(at, 2), f"{beat_id}: {len(spikes)} sudden frame changes mid-clip "
                           f"(peak {float(inner.max()):.1f} vs typical {med:.1f}): a melt, pop or loop seam",
                           "trim the clip before the jump, regenerate the take, or hold a still", "major", beat_id,
                           {"frames": [int(s) + lead for s in spikes[:10]]}))
    idx = list(range(edge, len(low) - edge - 1, 3))
    st = np.array([flow_stats(low[i], low[i + 1]) for i in idx]) if idx else np.zeros((0, 2))
    if len(st):
        d, c = float(np.median(st[:, 0])), float(np.median(st[:, 1]))
        if max(d, c) > DEFORM_MAX:
            out.append(Finding("motion_artifacts", round(t0, 2), f"{beat_id}: non-rigid motion (flow divergence "
                               f"{d:.2f}, curl {c:.2f}; rigid moves stay under {DEFORM_MAX})",
                               "check for warping hands/objects; prefer a parallax still or a real clip", "minor",
                               beat_id, {"div99": round(d, 3), "curl99": round(c, 3)}))
    g = ghosting([x for x in low[edge:len(low) - edge]])
    if g > 0.3:
        out.append(Finding("motion_artifacts", round(t0, 2), f"{beat_id}: {g:.0%} of frames look blended (ghosting)",
                           "use the native frame rate or optical-flow interpolation, not frame blending", "major", beat_id))
    return out


# ------------------------------------------------------------------------------------------- runner

def load_sidecars(beats: list[dict], public_dir: Path | None) -> dict[str, dict]:
    out = {}
    if public_dir is None:
        return out
    for b in beats:
        if b.get("src"):
            f = Path(public_dir) / Path(b["src"]).with_suffix(".json")
            try:
                out[b["id"]] = json.loads(f.read_text())
            except (OSError, ValueError):
                pass
    return out


def load_words(words_json: Path | None) -> list[tuple[str, float, float]]:
    """[[word, start, end], ...] or a WordAlignment json ({"words": [{"word", "start", "end"}]})."""
    if words_json is None:
        return []
    d = json.loads(Path(words_json).read_text())
    if isinstance(d, dict):
        d = d.get("words", [])
    return [(w["word"], float(w["start"]), float(w["end"])) if isinstance(w, dict) else (w[0], float(w[1]), float(w[2]))
            for w in d]


def editorial_kind(b: dict, sidecars: dict, kinds: dict | None) -> str:
    if kinds and b["id"] in kinds:
        return kinds[b["id"]]
    side = sidecars.get(b["id"]) or {}
    return side.get("kind") or b["kind"]


GENERATED_KINDS = {"wan", "ai_video", "generated", "kling", "veo"}
FADE_INS = {"dip_to_black", "crossfade"}  # ways in whose first frames are designed to be black or the shot before


def check_cut(plan_json: Path, video: Path, audio: Path | None = None, kinds: dict[str, str] | None = None, *,
              words_json: Path | None = None, public_dir: Path | None = None, callbacks=(), ocr: bool = True,
              pixels: bool = True, plan_lint: bool = True, layout_json: Path | None = None, stats: dict | None = None,
              log=None) -> list[Finding]:
    """All deterministic checks. kinds maps beat id -> editorial kind (graphic/evidence/print/wan/punch...)
    when the plan alone can't tell; otherwise sidecars next to rendered clips (public/v/<id>.json) are
    read. public_dir defaults to <plan dir>/public. ocr=False skips the OCR checks (captions, legibility,
    number sync) for a fast pass.

    v2.9: plan_lint adds the pre-render plan checks (variety budgets, hold caps, text repeats, term sync, figure
    spoilers, palette; studio.editorial.plan_lint); pixels adds the sampled pixel checks (darkspace, static holds,
    monotony, unchanged diagrams, off-palette colour; studio.editorial.pixel_qc); layout_json applies the type
    floor, caption collision and hierarchy rules to a renderer layout sidecar (studio.editorial.layout_qc).
    `stats`, when given, is filled with the variety and pixel statistics."""
    import cv2

    from ..agents.visual_qc import dhash
    say = log or (lambda *_: None)
    plan_json, video = Path(plan_json), Path(video)
    plan = json.loads(plan_json.read_text())
    fps = plan["fps"]
    beats = plan["beats"]
    if public_dir is None and (plan_json.parent / "public").is_dir():
        public_dir = plan_json.parent / "public"
    sidecars = load_sidecars(beats, public_dir)
    words = load_words(words_json)
    k = {b["id"]: editorial_kind(b, sidecars, kinds) for b in beats}
    starts = {b["id"]: round(b["start_frame"] / fps, 2) for b in beats}

    measure: dict = {"empty": {}, "entry": {}, "layout": {}}  # what the pixel verdicts below were made from
    out = black_open(video) + empty_graphics(beats, fps, video, measured=measure["empty"])
    out += short_shots([(b["id"], k[b["id"]], b["duration_frames"] / fps) for b in beats], starts)
    if audio is not None:
        from ..providers.local import read_wav
        x, r = read_wav(audio)
        out += silent_tail(x, r)

    # reuse by metadata
    reuse = asset_reuse(beats, sidecars, fps, callbacks)
    out += reuse
    say("low-res pass")
    low = low_stream(video)
    diffs = frame_diffs(low)
    seams = seam_frames(plan)
    if seams:
        def beat_at(f: int) -> str:
            return next((b["id"] for b in beats if b["start_frame"] <= f < b["start_frame"] + b["duration_frames"]), "")
        out += join_check({f: low[f] for f in seam_window(seams, len(low))}, seams, fps, beat_at)
    # flashes at every join between beats (jumps and pops need the geometry probe: geometry_qc runs them)
    out += join_findings(plan, None, grab(video, join_frames(plan), lambda i, im: cv2.resize(
        im, (480, int(im.shape[0] * 480 / im.shape[1])), interpolation=cv2.INTER_AREA)))

    # reuse by picture, media beats only (graphics share a template by design)
    thumbs = {}
    for b in beats:
        if b.get("graphic") or b["duration_frames"] < 6:
            continue
        s, n = b["start_frame"], b["duration_frames"]
        thumbs[b["id"]] = [dhash(low[min(len(low) - 1, s + int(n * q))]) for q in (0.3, 0.5, 0.7)]
    known = {frozenset(f.data["beats"][:2]) for f in reuse if len(f.data.get("beats", [])) >= 2}
    known |= {frozenset((a, f.beat)) for f in reuse for a in f.data.get("beats", [])}
    vis = visual_reuse(thumbs, starts, already=known)
    out += vis

    # documents and generated clips
    for b in beats:
        s, n = b["start_frame"], b["duration_frames"]
        kind = k[b["id"]]
        seg = diffs[s:s + n - 1]
        if kind == "evidence":
            after = 0.0
            marks = (sidecars.get(b["id"]) or {}).get("marks") or []
            if marks and words:
                first = _phrase_time(marks[0][0], words, s / fps, (s + n) / fps)
                after = max(0.0, first - s / fps) if first is not None else 0.0
            out += document_hold(b["id"], seg, fps, s / fps, after)
        if kind in GENERATED_KINDS or (kind == "video" and b["id"] not in sidecars):
            out += motion_artifacts(b["id"], low[s:s + n], seg, fps, s / fps, head=transition_length(b, plan))

    # graphics: entry, fill, legibility (full-resolution frames)
    gbeats = [b for b in beats if b.get("graphic")]
    entry_offsets = [0, 3, 6, 9, 12, 15, 21, 30, 45, 60]
    want: dict[int, list] = {}
    for b in gbeats:
        s, n = b["start_frame"], b["duration_frames"]
        for o in entry_offsets:
            if o < n:
                want.setdefault(s + o, []).append(("entry", b["id"], o))
        for q in (0.5, 0.7, 0.9):
            want.setdefault(s + int(n * q), []).append(("settled", b["id"], q))
        want.setdefault(s + int(n * 0.8), []).append(("layout", b["id"], 0.8))
        lead_f = transition_length(b, plan) if b.get("transition_in") in FADE_INS else 0
        if lead_f < n:
            want.setdefault(s + lead_f, []).append(("vs", b["id"], 0))
            want.setdefault(s + int(n * 0.7), []).append(("vs", b["id"], 0.7))

    # captions: sample lower thirds inside caption windows
    caps = plan.get("captions") or []
    cap_samples = []
    if ocr and caps:
        pick = caps if plan.get("burn_in_captions") else caps[::max(1, len(caps) // 12)]
        for c in pick:
            f = (c["start_frame"] + c["end_frame"]) // 2
            want.setdefault(f, []).append(("caption", c["text"], f))
    # numbers
    numbers = spoken_numbers(words) if words else []
    npairs = number_plan(numbers, beats, fps) if numbers else []
    if ocr:
        for sp, b in npairs:
            s, e = b["start_frame"], b["start_frame"] + b["duration_frames"]
            for dt in (0.15, 0.5, 1.0, 2.0):
                f = int((sp.start + dt) * fps)
                if s + 2 <= f < e:
                    want.setdefault(f, []).append(("number", b["id"], sp.start, dt))

    say(f"full-res pass: {len(want)} frames")
    from .filing import ocr_lines

    def keep(idx, img):
        res = {}
        H, W = img.shape[:2]
        for job in want[idx]:
            if job[0] in ("entry", "settled"):
                res.setdefault("ink", picture_ink(cv2.resize(img, (640, int(640 * H / W)))))
            elif job[0] == "vs" and "vs" not in res:
                sm = cv2.resize(img, (640, int(640 * H / W)), interpolation=cv2.INTER_AREA)
                res["vs"] = (ink_mask(sm).astype(bool), cv2.cvtColor(sm, cv2.COLOR_BGR2GRAY))
            elif job[0] == "layout":
                lines = ocr_lines(img) if ocr else []
                res["layout"] = (lines, layout_metrics(img, lines,
                                                       component=next(x for x in gbeats if x["id"] == job[1])["graphic"].get("component", "")))
            elif job[0] == "caption":
                crop = img[int(H * 0.66):, :]
                res["caption"] = " ".join(t for t, _ in ocr_lines(crop))
            elif job[0] == "number":
                if "numtext" not in res:
                    sm = cv2.resize(img, (960, int(960 * H / W)))
                    sm = sm[: int(sm.shape[0] * 0.85)]  # captions (bottom 15%) would trivially "show" the number
                    lines = ocr_lines(sm)
                    res["numtext"] = " ".join(t for t, _ in lines) + " | " + "".join(t for t, _ in lines)
        return res

    got = grab(video, list(want), keep)
    say("full-res pass done")

    tiny = []
    cuts: list[Finding] = []
    for b in gbeats:
        s, n = b["start_frame"], b["duration_frames"]
        series = [(o / fps, got[s + o]["ink"]) for o in entry_offsets if o < n and s + o in got and "ink" in got[s + o]]
        settled = [got[s + int(n * q)].get("ink", 0) for q in (0.5, 0.7, 0.9) if s + int(n * q) in got]
        lead = transition_length(b, plan) / fps if b.get("transition_in") in FADE_INS else 0.0
        if series and settled and b["graphic"].get("component") != "title_card":  # an end card may fade in
            med = float(np.median(settled))
            lead_f = transition_length(b, plan) if b.get("transition_in") in FADE_INS else 0
            a, z = (got.get(s + lead_f) or {}).get("vs"), (got.get(s + int(n * 0.7)) or {}).get("vs")
            vs = cut_vs_settled(a[0], a[1], z[0], z[1]) if a is not None and z is not None else None
            measure["entry"][b["id"]] = {"t0": round(s / fps, 3), "series": [(round(dt, 3), round(v, 4)) for dt, v in series],
                                         "settled": round(med, 4), "hit": is_hit_insert(b["graphic"]), "lead": round(lead, 3),
                                         "vs": vs}
            out += entry_findings(b["id"], series, med, s / fps, hit=is_hit_insert(b["graphic"]), lead=lead, cuts=cuts,
                                  vs=vs)
        lay = (got.get(s + int(n * 0.8)) or {}).get("layout")
        if lay:
            measure["layout"][b["id"]] = {"t": round((s + n * 0.8) / fps, 2),
                                          **{k: v for k, v in lay[1].items() if k != "small_text"}}
            out += graphic_layout_findings(b, lay[1], round((s + n * 0.8) / fps, 2))
            if 0 < lay[1]["min_chrome_px"] < CHROME_MIN_PX:
                tiny.append((b["id"], lay[1]["min_chrome_px"], round(s / fps, 2)))
    out += blank_cut_summary(cuts, {b["id"]: b["graphic"].get("component", "?") for b in gbeats})
    out = drop_seam_blacks_at_blank_cuts(out, cuts, beats, fps)
    if tiny:
        out.append(Finding("legibility", tiny[0][2], f"kicker/source lines are {min(x[1] for x in tiny):.0f}-"
                           f"{max(x[1] for x in tiny):.0f}px high on {len(tiny)} graphics ({', '.join(x[0] for x in tiny[:6])}"
                           f"{'...' if len(tiny) > 6 else ''})", f"set kickers and source lines >= {CHROME_MIN_PX}px "
                           "box (~18px caps); they carry the date and the source", "minor",
                           data={"beats": [x[0] for x in tiny]}))

    if ocr and caps:
        samples = [(f / fps, text, got[f].get("caption", "")) for j in want.values() for (kind, text, f) in
                   [x for x in j if x[0] == "caption"] if f in got]
        out += caption_burn(bool(plan.get("burn_in_captions")), sorted(samples))
    if words:
        out += caption_timing(caps, words, fps)
    measure["numbers"] = {"spoken": [(sp.text, sp.value, sp.unit, sp.scale, sp.year, round(sp.start, 2))
                                      for sp in numbers],
                          "pairs": [(round(sp.start, 2), b["id"]) for sp, b in npairs]}
    if stats is not None:
        stats["measure"] = measure
    if npairs:
        seen: dict = {}
        if ocr:
            for sp, b in npairs:
                s, e = b["start_frame"], b["start_frame"] + b["duration_frames"]
                checks = [(dt, int((sp.start + dt) * fps)) for dt in (0.15, 0.5, 1.0, 2.0)]
                checks = [(dt, f) for dt, f in checks if s + 2 <= f < e and f in got]
                if not checks:
                    continue
                lag = next((dt for dt, f in checks if number_matches(sp, screen_numbers(got[f].get("numtext", "")))), None)
                seen[(b["id"], sp.start)] = lag
        out += number_sync(npairs, fps, seen)

    if plan_lint:
        from .plan_lint import card_words, chapter_tag_twice, lint, repeated_cards
        found, vstats = lint(plan, words, sidecars)
        # label and card-text faults, reported here only (the planner's lint loop re-plans)
        out += found + chapter_tag_twice(plan) + card_words(plan, words) + repeated_cards(plan)
        if stats is not None:
            stats["variety"] = vstats
    if pixels:
        from .pixel_qc import check_pixels
        say("pixel samples")
        found, pstats = check_pixels(plan, video, sidecars=sidecars, log=say)
        out += found
        if stats is not None:
            stats["pixels"] = pstats
    out = clear_big_figures(out, measure["layout"])
    if layout_json is not None:
        from .layout_qc import caption_cover_findings, layout_findings, regrade_caption_collision
        probe = json.loads(Path(layout_json).read_text())
        out = clear_probed_heroes(out, plan, probe)
        lay = layout_findings(plan, probe, words)
        geo_json = Path(layout_json).with_name("geometry.json")   # geometry_qc.run_geometry writes both
        if geo_json.exists():
            covers = caption_cover_findings(plan, json.loads(geo_json.read_text()))
            lay = regrade_caption_collision(lay, covers) + covers
        out += lay
    return sorted(out, key=lambda f: (SEVERITY_RANK.get(f.severity, 3), f.at))


def _phrase_time(phrase: str, words: list[tuple[str, float, float]], lo: float, hi: float) -> float | None:
    want = [_norm(w) for w in re.split(r"[\s-]+", phrase) if _norm(w)]
    toks = [(_norm(w), s) for w, s, _ in words if lo - 1 <= s <= hi]
    for i in range(len(toks) - len(want) + 1):
        if [t for t, _ in toks[i:i + len(want)]] == want:
            return toks[i][1]
    return None


def script_vs_words(script: str, words: list[tuple[str, float, float]], min_run: int = 3) -> list[Finding]:
    """The voice against the script: runs of >= min_run script words the voice never says (a dropped
    line, a TTS skip) or says that the script doesn't have. Numbers are compared as words on both sides,
    so the script should be the spoken form (as script.txt is)."""
    import difflib
    a = [_norm(t) for t in re.split(r"[\s\-—]+", script) if _norm(t)]
    b = [_norm(w) for w, _, _ in words]
    out = []
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op in ("delete", "replace") and i2 - i1 >= min_run:
            at = words[min(j1, len(words) - 1)][1] if words else 0.0
            out.append(Finding("script_drift", round(at, 2), f'the voice skips "{" ".join(a[i1:i2])[:120]}"',
                               "re-voice the line or fix the alignment", "major"))
        if op in ("insert", "replace") and j2 - j1 >= min_run:
            out.append(Finding("script_drift", round(words[j1][1], 2), f'the voice says "{" ".join(b[j1:j2])[:120]}", '
                               "which is not in the script", "re-voice the line or update the script", "minor"))
    return out
