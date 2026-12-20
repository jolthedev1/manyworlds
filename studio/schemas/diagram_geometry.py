"""Component-agnostic diagram checks: the rules the spine diagram's layout model grew (studio/schemas/diagram_layout.py),
on generic geometry, so any diagram component can be held to them: the spine (its layout model), the Money Pipe (an
analytic mirror of MoneyPipe.tsx, below), or any rendered frame (the stills probe's [data-part] / [data-qc="line"]
geometry, below).

The scene. A camera `f` = [x, y, zoom] maps the drawing's units to the 1920x1080 frame (to_screen: the point (x, y)
lands at the frame's middle). A scene is `{id: part}`, each part read by duck type, so the spine's own `Placed` is one:

- `id`, `kind` (a line part is "flow" or "arrow"; "group" and "beam" are structure, not ink)
- `shapes`: its icon's boxes, drawing units
- `words`: each with `box` (drawing units), `text`, `role` ("tag" is a spotlight's name tag) and `font`
- `lines`: [(points, half width)], drawing units
- `faint` (drawn as a ghost: not ink), `content` (counts toward the drawing), `muted` / `covered` (its words hidden)

`Part` and `Text` below are the plain records an adapter builds. The rules:

- cut / lit_cut: `framed_cut` (a part or its words not whole in the frame), `cut`, `inside_frame`, `seen`
- zones: `band_of` (the caption band and the chapter tag), `zone_of` (and the brand mark), `zone_hits`
- entry_path: `entry_breach` (a moving box crossing a zone or leaving the frame it rests in)
- line_from_off: `flows_from_off` (a line from nowhere: its source off the frame or faded)
- weak_spot: `spot_weak` (the lit actors too small to be the subject)
- dim_dominates: `dim_crop` / `dim_dominates` (the cropped dimmed parts are the picture)
- empty_plate: `inked` (a hollow face with nothing inside)
- adrift / orphan: `hang_gap` (an icon hung on a word floats off it), `orphaned` (a name without its icon, a line with
  no end in frame)
- balance / lopsided: `balance`, `lopsided`, `thirds`
- sync and pacing: `ShotEvent` (what a component's timing mirror reports), `SyncRow`, `event_rows` (each event against
  the word that names it), `row_issues`, `land_syncs` (the land syncs that put each change on its word); `said_at`.

Each component brings its events (its timing mirror: diagram_layout.shot_events, pipe_events here) and its parts'
names (diagram_layout.part_names, pipe_names here); the verdicts are shared.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

Box = tuple[float, float, float, float]
W, H = 1920.0, 1080.0

# ---------------------------------------------------------------- the frame and the film's chrome

BAND_GAP_PX = 24
# where the film draws over the picture: a one-line caption plate (bottom 96 + 82 px, up to 1500 px wide, centred)
# and the chapter tag (top left). A word there is hidden or crowded.
# the chapter tag's keep-out: the kit sets it at 22 px; the longest (salad "04 EIGHT THOUSAND AND FORTY-THREE") reaches
# about x 634, y 70, so the box covers that with a little air (down to DRAW's top, so a full-height drawing still fits)
BANDS = {"caption": (210.0, 902.0, 1710.0, 1080.0), "tag": (0.0, 0.0, 660.0, 82.0)}
BRAND = (1640.0, 1016.0, 1920.0, 1080.0)  # the channel bug, bottom right (Stage.tsx StageBug)


@dataclass
class Issue:
    """One measured layout problem, structured so code can fix it (studio.diagram_story's solver) and worded for a
    person or a model (`msg`). `push` (screen px) is the smallest move of `a` that clears `b` (collisions); `ratio` is
    how much larger a word must be drawn (small); `zoom` the state's camera zoom."""
    kind: str            # small | cut | fill | collide | own_path | covers | accent | through | overlap | lost | hole | orphan | loose | plate | lit | weak_spot | lit_cut | lopsided | adrift | dim_dominates | empty_plate | line_from_off | entry_path | sync | pacing
    state: str
    a: str = ""
    b: str = ""
    ratio: float = 0.0
    push: tuple[float, float] = (0.0, 0.0)
    zoom: float = 1.0
    msg: str = ""


@dataclass
class Text:
    """A word on a part (drawing units)."""
    text: str
    box: Box
    role: str = "text"
    px: float = 0.0
    font: str = "caps"


@dataclass
class Part:
    """A generic part: what an adapter builds for the rules (diagram_layout.Placed reads the same)."""
    id: str
    kind: str = "part"
    shapes: list[Box] = field(default_factory=list)
    words: list[Text] = field(default_factory=list)
    lines: list[tuple[list[tuple[float, float]], float]] = field(default_factory=list)
    faint: bool = False
    content: bool = True
    muted: bool = False
    covered: bool = False
    lit: bool = False
    ends: tuple[str, str] | None = None   # a line's (from, to) parts, when the component declares them
    hollow: Box | None = None             # a hollow face's inside (drawing units): empty_plate looks there
    filled: bool = False                  # a hollow face its own art fills (a tank's level)


def to_screen(box: Box, focus: list[float]) -> Box:
    fx, fy, z = focus
    return ((box[0] - fx) * z + 960, (box[1] - fy) * z + 540, (box[2] - fx) * z + 960, (box[3] - fy) * z + 540)


def union(boxes: list[Box]) -> Box | None:
    boxes = [b for b in boxes if b]
    if not boxes:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


def gap_box(a: Box, b: Box) -> float:
    """The clear gap between two boxes (negative: they overlap by that much)."""
    return max(b[0] - a[2], a[0] - b[2], b[1] - a[3], a[1] - b[3])


def cut(b: Box, pad: float = 2) -> bool:
    """Partly outside the frame (wholly outside is simply not in the picture)."""
    inside = b[0] >= -pad and b[1] >= -pad and b[2] <= 1920 + pad and b[3] <= 1080 + pad
    outside = b[2] < 0 or b[0] > 1920 or b[3] < 0 or b[1] > 1080
    return not inside and not outside


def seen(b: Box, pad: float = 0) -> bool:
    return not (b[2] < -pad or b[0] > 1920 + pad or b[3] < -pad or b[1] > 1080 + pad)


def inside_frame(b: Box, pad: float = 2) -> bool:
    return b[0] >= -pad and b[1] >= -pad and b[2] <= 1920 + pad and b[3] <= 1080 + pad


def band_of(b: Box) -> str | None:
    """The band a screen box intrudes on: the captions (or the BAND_GAP_PX above them), or the chapter tag."""
    if gap_box(b, BANDS["caption"]) < BAND_GAP_PX - 1 and b[2] > BANDS["caption"][0] and b[0] < BANDS["caption"][2]:
        return "caption"
    return "tag" if gap_box(b, BANDS["tag"]) < -1 else None  # (float slack: a drawing resting on DRAW's top)


def zone_of(b: Box) -> str | None:
    """band_of, and the brand mark: where the film's chrome would sit on the box."""
    return band_of(b) or ("brand" if gap_box(b, BRAND) < -1 else None)


def worded(p) -> bool:
    return bool(p.words) and not p.muted and not p.faint and not p.covered


def _ink_boxes(p) -> list[Box]:
    return list(p.shapes) + [w.box for w in p.words]


# ---------------------------------------------------------------- cut, lit_cut, zones, orphans

def framed_cut(placed: dict, ids, f) -> list[str]:
    """`cut` / `lit_cut`: the parts of `ids` the frame crops (an icon or a word not whole in it, 2 px slack)."""
    return [i for i in ids if i in placed and not placed[i].faint
            and any(not inside_frame(to_screen(b, f), 2) for b in _ink_boxes(placed[i]))]


def zone_hits(placed: dict, f, ids=None) -> list[tuple[str, str]]:
    """[(id, zone)]: a drawn part (an icon or a shown word) under the caption band, the chapter tag or the brand mark,
    while some of it is on screen."""
    out = []
    for p in placed.values():
        if p.faint or (ids is not None and p.id not in ids):
            continue
        boxes = list(p.shapes) + ([w.box for w in p.words] if worded(p) else [])
        for b in (to_screen(x, f) for x in boxes):
            z = zone_of(b) if seen(b) else None
            if z:
                out.append((p.id, z))
                break
    return out


def orphaned(p, f: list[float]) -> bool:
    """At camera `f`, a part's name is in frame but its icon is not wholly in it (salad_back el_customers_s3: Haupt's
    brick out of the top, 'HAUPT' left over the customers' seat, which then read 'HAUPT / CUSTOMERS'); or a line shows a
    stretch with neither end in frame (a fragment from nowhere to nowhere)."""
    if p.faint:
        return False
    if worded(p) and p.shapes and any(seen(to_screen(w.box, f)) for w in p.words):
        if any(not inside_frame(to_screen(sh, f)) for sh in p.shapes):
            return True
    for pts, _half in p.lines:
        sp = [to_screen((x, y, x, y), f)[:2] for x, y in pts]
        ends_in = [0 <= x <= 1920 and 0 <= y <= 1080 for x, y in (sp[0], sp[-1])] if sp else []
        if sp and not any(ends_in) and any(0 <= x <= 1920 and 0 <= y <= 1080 for x, y in sp):
            return True
    return False


# ---------------------------------------------------------------- entry_path

def entry_breach(b: Box, rest: Box, may_leave: bool) -> str | None:
    """An entering part's box `b` (screen) on its way to `rest` (screen): it crosses the chapter tag or the brand mark
    where it does not rest, or leaves the frame it rests in (unless `may_leave`: an unlit part with no words may cross
    the frame's edge on its way in). The reason, or None."""
    why = None
    for zn, z in (("the chapter tag", BANDS["tag"]), ("the brand mark", BRAND)):
        if gap_box(b, z) < 0 and not gap_box(rest, z) < 0:
            why = f"crosses {zn}"
    if why is None and not may_leave and cut(b) and not cut(rest):
        why = "leaves the frame"
    return why


# ---------------------------------------------------------------- weak_spot, dim_dominates

WEAK_SHARE = 0.0045           # a spotlight's lit actor (its icon and words) covers this share of the frame on screen...
WEAK_SIDE_PX = 160.0          # ... or runs this long on its longer side; else it is a weak spot (ep02 u083: the latch,
#                               132px in a wide hold, read as nothing at all)
DIM_CROP_SHARE = 0.10   # on a cut-in, the dimmed shapes the frame crops cover at most this share of the frame ...
DIM_CROP_LIT = 4.0      # ... or this many times the lit actors' own area; past both, the crop is the picture (ep02 u075:
#                         the post, beam and base in giant grey slabs, the lit seats small in the middle)


def lit_screen(placed: dict, ids, f) -> Box | None:
    # its icon and its own words; a spotlight's name tag only shows when the planner gives one (props.tags), so it
    # is not counted
    return union([to_screen(b, f) for i in ids if i in placed
                  for b in placed[i].shapes + [w.box for w in placed[i].words if w.role != "tag"]])


def spot_weak(placed: dict, ids, f) -> bool:
    """The lit actors too small on screen to be the shot's subject (WEAK_SHARE of the frame, or WEAK_SIDE_PX long)."""
    u = lit_screen(placed, ids, f)
    if u is None:
        return False
    return (u[2] - u[0]) * (u[3] - u[1]) / (1920 * 1080) < WEAK_SHARE and max(u[2] - u[0], u[3] - u[1]) < WEAK_SIDE_PX


def dim_crop(placed: dict, f: list[float], lit, kept=(), gone=()) -> tuple[float, float]:
    """On camera `f`: the on-screen area of the dimmed parts the frame's edge crops (each counted whole as the frame
    shows it: shapes and thick lines), as a share of the frame, and the lit actors' area (icons and words) as one."""
    frame = 1920.0 * 1080.0

    def clip(b: Box) -> float:
        return max(0.0, min(b[2], 1920) - max(b[0], 0)) * max(0.0, min(b[3], 1080) - max(b[1], 0))

    def cropped(b: Box) -> bool:
        return b[0] < 0 or b[1] < 0 or b[2] > 1920 or b[3] > 1080
    dim = 0.0
    for i, p in placed.items():
        if i in lit or i in kept or i in gone or p.faint or not p.content:
            continue
        area, cuts = 0.0, False  # a part the edge crops counts whole as the frame shows it (a cut scale: its post,
        for sh in p.shapes:      # beam and base together are the slab)
            b = to_screen(sh, f)
            cuts = cuts or (cropped(b) and clip(b) > 0)
            area += clip(b)
        for pts, half in p.lines:
            if half * 2 * f[2] < 12:
                continue
            for (x0, y0), (x1, y1) in zip(pts, pts[1:], strict=False):
                a, b = to_screen((x0, y0, x0, y0), f), to_screen((x1, y1, x1, y1), f)
                inside = [0 <= a[0] + (b[0] - a[0]) * t / 32 <= 1920 and 0 <= a[1] + (b[1] - a[1]) * t / 32 <= 1080
                          for t in range(33)]
                cuts = cuts or (any(inside) and not all(inside))
                area += math.hypot(b[0] - a[0], b[1] - a[1]) * sum(inside) / 33 * 2 * half * f[2]
        if cuts:
            dim += area
    u = lit_screen(placed, lit, f)
    return dim / frame, (clip(u) / frame if u else 0.0)


def dim_dominates(placed: dict, f: list[float], lit, kept=(), gone=()) -> bool:
    """A cut-in whose cropped dimmed shapes dominate the frame (DIM_CROP_SHARE of it, and DIM_CROP_LIT times the lit
    actors' area): dimmed parts may crop, but a crop must not be what the picture is of."""
    d, lt = dim_crop(placed, f, lit, kept, gone)
    return d > DIM_CROP_SHARE and d > DIM_CROP_LIT * lt


# ---------------------------------------------------------------- line_from_off

OFF_SHARE = 0.4      # a flow whose source is not on screen may show at most this share of its length
END_NEAR_PX = 64.0   # a flow's end is drawn when a part on screen lies this close to it
LINE_KINDS = ("flow", "arrow")


def end_drawn(placed: dict, fid: str, pt, f, gone) -> bool:
    """A flow's end is seen: on screen, and not at a part the camera fades (what it came from is gone with it)."""
    x, y = to_screen((pt[0], pt[1], pt[0], pt[1]), f)[:2]
    if not (0 <= x <= 1920 and 0 <= y <= 1080):
        return False

    def near(q) -> bool:
        for b in q.shapes + [w.box for w in q.words if w.role != "tag"]:
            sb = to_screen(b, f)
            if sb[0] - END_NEAR_PX <= x <= sb[2] + END_NEAR_PX and sb[1] - END_NEAR_PX <= y <= sb[3] + END_NEAR_PX:
                return True
        return False
    at = [q for q in placed.values() if q.id != fid and not q.faint and q.kind not in LINE_KINDS + ("group",) and near(q)]
    return not at or any(q.id not in gone for q in at)


def flows_from_off(placed: dict, f: list[float], gone=()) -> list[tuple[str, float]]:
    """Flows on camera `f` that come from nowhere: both ends off the frame (or at faded parts) with some of the line
    on screen, or the source so with over OFF_SHARE of their length on screen (salad S6: the rescue fund's pipe, its
    doc above the frame, a dashed scratch down to CUSTOMERS). [(id, on-screen share)]."""
    out = []
    for p in placed.values():
        if p.kind not in LINE_KINDS or p.id in gone or p.faint or not p.lines:
            continue
        pts = max(p.lines, key=lambda ln: len(ln[0]))[0]
        if len(pts) < 2:
            continue
        segs = list(zip(pts, pts[1:], strict=False))
        total = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in segs) or 1.0
        on = 0.0
        for a, b in segs:
            n = max(2, int(math.hypot(b[0] - a[0], b[1] - a[1]) // 20))
            for k in range(n):
                x, y = a[0] + (b[0] - a[0]) * (k + 0.5) / n, a[1] + (b[1] - a[1]) * (k + 0.5) / n
                sx, sy = to_screen((x, y, x, y), f)[:2]
                if 0 <= sx <= 1920 and 0 <= sy <= 1080:
                    on += math.hypot(b[0] - a[0], b[1] - a[1]) / n
        share = on / total
        if share <= 0.02:
            continue
        src, dst = end_drawn(placed, p.id, pts[0], f, gone), end_drawn(placed, p.id, pts[-1], f, gone)
        if (not src and not dst) or (not src and share > OFF_SHARE):
            out.append((p.id, share))
    return out


# ---------------------------------------------------------------- empty_plate, adrift

ADRIFT_SHARE = 0.35   # an icon hung on a word keeps within this share of its own height of the word's ink (ep02 S7:
#                       the lock under the infinity sign)


def inked(placed: dict, pid: str, inner: Box) -> bool:
    """`empty_plate`: another part drawn inside a hollow face `inner` (its icon's or its words' middle within it)."""
    for q in placed.values():
        if q.id == pid or q.faint or q.kind in ("beam", "group"):
            continue
        for b in q.shapes + [w.box for w in q.words if not (q.muted or q.covered) and w.role != "tag"]:
            cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
            if inner[0] <= cx <= inner[2] and inner[1] <= cy <= inner[3]:
                return True
    return False


def hang_gap(a: Box, b: Box, on_word: bool) -> tuple[float, float, float, float]:
    """`adrift`: an icon (screen box `a`) hung on a host (`b`: its shape, or a word's ink when `on_word`): the gaps
    across and down, how far its middle hangs to one side of the word's letters (0 within them), and the reach it
    may keep (ADRIFT_SHARE of its own height). It is adrift past the reach, or hung to one side."""
    dx, dy = max(b[0] - a[2], a[0] - b[2], 0.0), max(b[1] - a[3], a[1] - b[3], 0.0)
    reach = ADRIFT_SHARE * (a[3] - a[1])
    cx = (a[0] + a[2]) / 2
    side = 0.0 if not on_word else (b[0] - cx + 2 if cx < b[0] else b[2] - cx - 2 if cx > b[2] else 0.0)
    return dx, dy, side, reach


# ---------------------------------------------------------------- balance, lopsided

LOPSIDED_OFF = 0.12      # the drawing's ink centroid this far (share of the frame's width) off centre is lopsided...
LOPSIDED_MARGIN = 2.5    # ... and so is one side's empty margin this many times the other's
LIT_WEIGHT = 2.0         # a lit part (the state's accent, a part lit toward it, a spotlit actor) weighs this much more
THIRDS_PX = 0.08 * 1920  # a lit subject this near a third line, the drawing leaning its way, is a thirds placement


def balance(placed: dict, f: list[float], lit=()) -> tuple[float, float, float]:
    """How the drawing sits sideways in the frame: (its ink centroid's offset from centre, share of the frame's width;
    the left and right empty margins, px). Ink is each drawn icon and word's area on screen (clipped to the frame),
    lit parts LIT_WEIGHT times; faint and fallen parts are not counted."""
    w = cx = 0.0
    bs = []
    lit = set(lit)
    for p in placed.values():
        if p.faint or not (p.content or p.words):
            continue
        k = LIT_WEIGHT if p.id in lit else 1.0
        for b in p.shapes + [x.box for x in p.words if not (p.covered or p.muted)]:
            sb = to_screen(b, f)
            sb = (max(0.0, sb[0]), max(0.0, sb[1]), min(1920.0, sb[2]), min(1080.0, sb[3]))
            if sb[2] <= sb[0] or sb[3] <= sb[1]:
                continue
            a = (sb[2] - sb[0]) * (sb[3] - sb[1]) * k
            w += a
            cx += a * (sb[0] + sb[2]) / 2
            bs.append(sb)
    u = union(bs)
    if u is None or w <= 0:
        return 0.0, 0.0, 0.0
    return (cx / w - 960) / 1920, u[0], 1920 - u[2]


def lopsided(off: float, left: float, right: float) -> bool:
    return abs(off) > LOPSIDED_OFF or max(left, right) > LOPSIDED_MARGIN * max(min(left, right), 1.0)


def thirds(placed: dict, f: list[float], lit, off: float, left: float | None = None,
           right: float | None = None) -> bool:
    """A lit subject set on a third line, the drawing leaning its way: a deliberate placement, not a mis-framing.
    A drawing lopsided by its empty margins alone, crowding the edge away from the subject, is no thirds framing
    (salad S3: Friday at x 640, the weight 3% left, the margins 475px left and 172px right; geometry_qc agrees)."""
    u = union([to_screen(b, f) for i in lit if i in placed for b in placed[i].shapes])
    if u is None:
        return False
    x = (u[0] + u[2]) / 2
    if left is not None and right is not None and abs(off) <= LOPSIDED_OFF and (x - 960) * (left - right) < 0:
        return False  # lopsided by its margins alone, and they lean away from the subject
    return any(abs(x - t) <= THIRDS_PX and (x - 960) * off > 0 for t in (640.0, 1280.0))


# ---------------------------------------------------------------- sync and pacing: the drawing moves on its words

SYNC_LAG_F = 4        # frames: a change timed to a word reads as landed this long after the word's onset (TSX SYNC_LAG)
SYNC_TOL_S = 0.25     # a named change lands within this of its word ...
SYNC_LATE_S = 0.4     # ... and is late past this (a part landing 1.5 s after its word makes the film feel off)
SYNC_EARLY_F = 2      # frames: landing more than this before its word spoils it
CUT_GRACE_S = 0.5     # unnamed movement plays in the half second after the cut, or is small
TOGETHER_F = 3        # frames: two changes on different words landing this close land at once
FAST_PX, FAST_F = 300.0, 8  # a part travelling further than this (screen px) in fewer frames is too fast to follow
CAM_FREE_S = 1.0      # a camera move on no word ends by this
CAM_MIN_PX = 30.0     # a camera that moves less than this (screen px) does not move
SMALL_WHATS = ("light", "grey", "strength", "rate", "dir", "width", "lit", "weight")  # changes that move nothing far
RIPPLE_F = 3  # frames between the setup parts built one after another on the cut

SYNC_STOP = {"each", "year", "once", "with", "from", "that", "this", "have", "would", "still", "only", "time", "than",
             "into", "over", "case", "were", "what", "when", "they", "them", "their", "will", "anyway", "same", "always",
             "closed", "left", "right", "new", "name", "main", "title", "terms"}


@dataclass
class ShotEvent:
    """One visible change in a shot (frames from the shot's start), as a component's timing mirror reports it: what
    moves, when it starts, when it reads as landed, when it settles, and the word the planner timed it to (a land or
    reveal sync), if any."""
    id: str
    kind: str             # the part's kind; "camera" for the camera
    what: str             # enter | drop | stamp | draw | exit | light | <keys changed, '+'-joined>; camera: camera | pull | drift
    start: int
    land: int
    settle: int
    synced: int | None = None   # the sync frame it was timed to (its own land, the state's land, its reveal)
    travel: float = 0.0         # screen px it moves (a part moved, a pan cut away)
    first: bool = False         # the first change the state's land plays (the one the state's word names)
    setup: bool = False         # built on the cut by design (a component's build-in): no word times it


@dataclass
class SyncRow:
    """A shot event against the word that names it (frames from the shot's start): `word` is None when nothing in the
    shot (or the 3 s before it) names it; gaps in seconds, from its start and from its landing."""
    shot: str
    ev: ShotEvent
    word: int | None
    said: str = ""
    gap_start: float | None = None
    gap_land: float | None = None
    verdict: str = "ok"   # ok | loose | early | late | unnamed | wrong_word | together | slow | fast


def _num(tok: str) -> float | None:
    m = re.fullmatch(r"[~$]*(\d[\d,]*(?:\.\d+)?)([kmb%]?)\+?", tok.lower().strip(".,;:!?\"'()"))
    if not m:
        return None
    v = float(m.group(1).replace(",", ""))
    return v * {"k": 1e3, "m": 1e6, "b": 1e9}.get(m.group(2), 1.0)


def _toks(text: str) -> list[str]:
    return [t for t in re.split(r"[^\w$~.,%+]+|(?<=[a-z])[.,]|/", text.lower()) if t.strip(".,")]


def _says(word: str, key: str) -> bool:
    w = word.lower().strip(".,;:!?\"'()—-")
    if not w:
        return False
    nk = _num(key) if re.search(r"\d", key) else None
    if nk is not None:
        nw = _num(w)
        return nw is not None and abs(nw - nk) <= 1e-6 * max(1.0, abs(nk))
    if w == key:
        return True
    return len(w) >= 5 and len(key) >= 5 and w[:5] == key[:5] or w.rstrip("s") == key.rstrip("s") and len(key) >= 4


def said_at(words: list[tuple[str, int]], seqs: list[tuple[str, ...]]) -> list[int]:
    """The frames (word onsets) at which any of `seqs` is said in `words` [(text, onset frame)]."""
    hits = []
    spoken = None
    for q in seqs:
        for k in range(len(words) - len(q) + 1):
            if all(_says(words[k + j][0], q[j]) for j in range(len(q))):
                hits.append(words[k][1])
        nk = _num(q[0]) if len(q) == 1 and re.search(r"\d", q[0]) else None
        if nk is not None:  # a figure said in words: "thirty-seven million" is "$37M"
            if spoken is None:
                try:
                    from ..editorial.cut_qc import spoken_numbers
                    spoken = spoken_numbers([(t, float(f), float(f)) for t, f in words])
                except Exception:  # pragma: no cover
                    spoken = []
            hits += [int(n.start) for n in spoken if abs(n.value - nk) <= 1e-6 * max(1.0, abs(nk))]
    return sorted(set(hits))


def _small(ev: ShotEvent) -> bool:
    return all(k in SMALL_WHATS for k in ev.what.split("+"))


def event_rows(evs: list[ShotEvent], names: dict[str, list[tuple[str, ...]]], words: list[tuple[str, int]], dur: int,
               fps: int = 30, shot: str = "") -> list[SyncRow]:
    """Each event of a shot against its word: the first time the shot says its part's name (`names`: word sequences
    per part id), else the last time the 3 s before it did; a change with no name of its own that the state's land
    plays first takes the land's word; a light, its reveal's. `words`: [(text, onset frame from the shot's start)].
    Verdicts: a named change landing before its word (early), within SYNC_TOL_S (ok), within SYNC_LATE_S (loose), or
    past it (late); a change nothing names playing after the cut's first CUT_GRACE_S (unnamed); a timed change or a
    light on a word that does not name it (wrong_word); two changes on different words landing at once (together);
    a change running past its shot (slow) or travelling FAST_PX in under FAST_F frames (fast). Exits and small
    changes (SMALL_WHATS) are pacing only; a camera drift is no event."""
    rows = []
    for ev in evs:
        r = SyncRow(shot, ev, None)
        rows.append(r)
        if ev.kind == "camera":  # a drift is no event; a pull-out lands by its word; a move arrives with it or by 1 s
            if ev.what == "drift":
                continue
            if ev.synced is None:
                r.verdict = "unnamed" if ev.settle > CAM_FREE_S * fps else "ok"
                continue
            r.word = ev.synced
            r.said = next((t for t, fr in sorted(words, key=lambda x: abs(x[1] - ev.synced)) if abs(fr - ev.synced) <= 3), "")
            r.gap_start, r.gap_land = (ev.start - r.word) / fps, (ev.land - r.word) / fps
            on_cut = ev.start <= 2 and ev.land <= CUT_GRACE_S * fps
            if ev.what != "pull" and ev.land < r.word - SYNC_EARLY_F:
                r.verdict = "early"
            elif ev.land > r.word + SYNC_LATE_S * fps and not on_cut:
                r.verdict = "late"
            elif ev.land > r.word + SYNC_TOL_S * fps and not on_cut:
                r.verdict = "loose"
            continue
        if ev.what == "exit" or _small(ev) and ev.what != "light":
            continue  # the stage clearing at the land, a part greying or tilting: nothing a word names; pacing only
        if ev.setup:
            r.verdict = "unnamed" if ev.start > CUT_GRACE_S * fps else "ok"
            continue
        hits = said_at(words, names.get(ev.id, []))
        inside = [h for h in hits if -CUT_GRACE_S * fps <= h < dur]
        prev = [h for h in hits if -3 * fps <= h < -CUT_GRACE_S * fps]
        named = inside[0] if inside else prev[-1] if prev else None
        w = named
        if named is None and ev.synced is not None and ev.what != "light" and not ev.first:
            # timed, but nothing names it: setup (land_syncs builds it on the cut), on the cut or not
            r.verdict = "unnamed" if ev.start > CUT_GRACE_S * fps else "ok"
            continue
        if ev.synced is not None:
            w = ev.synced  # the word the planner timed it to
            if inside and (ev.what == "light" or not ev.first) and abs(named - ev.synced) > SYNC_LATE_S * fps:
                r.verdict = "wrong_word"
                r.said = f"its name is said at {named / fps:.2f}s, it was timed to {ev.synced / fps:.2f}s"
        r.word = w
        if w is None:
            r.verdict = "unnamed" if ev.start > CUT_GRACE_S * fps else "ok"
            continue
        r.said = r.said or next((t for t, fr in sorted(words, key=lambda x: abs(x[1] - w)) if abs(fr - w) <= 3), "")
        r.gap_start, r.gap_land = (ev.start - w) / fps, (ev.land - w) / fps
        if r.verdict != "ok":
            continue
        on_cut = ev.start <= 2 and (ev.land <= CUT_GRACE_S * fps or w <= 2)  # as early as the cut allows
        if w < -CUT_GRACE_S * fps:
            r.verdict = "ok" if ev.start <= CUT_GRACE_S * fps else "late"  # named in the shot before: on the cut, or late
        elif ev.land < w - SYNC_EARLY_F:
            r.verdict = "early"
        elif ev.land > w + SYNC_LATE_S * fps and not on_cut:
            r.verdict = "late"
        elif ev.land > w + SYNC_TOL_S * fps and not on_cut:
            r.verdict = "loose"
    # two changes on different words landing at once
    named = [r for r in rows if r.word is not None and r.word >= 0 and r.verdict in ("ok", "loose")]
    for a in named:
        for b in named:
            if a is not b and a.ev.id < b.ev.id and abs(a.ev.land - b.ev.land) <= TOGETHER_F and \
                    abs(a.word - b.word) >= SYNC_LATE_S * fps:
                b.verdict = "together"
    # pacing: a change that runs past its shot, or too fast to follow
    for r in rows:
        if r.verdict in ("ok", "loose", "unnamed", "late") and r.ev.settle > dur and r.ev.what != "light":
            r.verdict = "slow"
        elif r.ev.travel > FAST_PX and r.ev.settle - r.ev.start < FAST_F:
            r.verdict = "fast"
    return rows


def row_issues(rows: list[SyncRow], state: str, shot: str, dur: int, fps: int = 30) -> list[Issue]:
    """`sync` / `pacing` issues from event_rows' verdicts (ok and loose pass)."""
    errs = []
    for r in rows:
        v, ev = r.verdict, r.ev
        if v in ("ok", "loose"):
            continue
        at = f"{shot} {ev.id} ({ev.what})"
        if v == "early":
            msg = f"{at}: lands {-r.gap_land:.2f}s before \"{r.said}\" names it; land it on its word (a land sync on it)"
        elif v == "late":
            msg = (f"{at}: lands {r.gap_land:+.2f}s after \"{r.said}\"; land it on its word (a land sync on it)"
                   if r.word is not None and r.word >= -CUT_GRACE_S * fps else
                   f"{at}: named in the shot before (\"{r.said}\"), it plays {ev.start / fps:.2f}s into this one; play it on the cut")
        elif v == "unnamed":
            msg = f"{at}: a change nothing names plays {ev.start / fps:.2f}s into the shot; play it on the cut, or on a word"
        elif v == "wrong_word":
            msg = f"{at}: lit on a word that does not name it; {r.said}"
        elif v == "together":
            msg = f"{at}: lands with another change named on a different word; land each on its own"
        elif v == "slow":
            msg = f"{at}: settles {ev.settle / fps:.2f}s, past its {dur / fps:.2f}s shot"
        else:
            msg = f"{at}: travels {ev.travel:.0f}px in {ev.settle - ev.start} frames; too fast to follow"
        errs.append(Issue("pacing" if v in ("slow", "fast") else "sync", state, ev.id, shot, msg=msg))
    return errs


def land_syncs(evs: list[ShotEvent], names: dict[str, list[tuple[str, ...]]], sync: list[dict],
               words: list[tuple[str, int]], dur: int, fps: int = 30) -> list[dict]:
    """The land syncs a shot needs so its drawing moves on its words: each part said in the shot lands on its name;
    one named in the 3 s before plays on the cut; a big change nothing names (but the state's first, which carries
    the state's word) is setup, built on the cut, RIPPLE_F apart within CUT_GRACE_S, not seconds after it. Returns
    the shot's sync with those added (frames from the shot's start); a part the planner already timed keeps its own."""
    have = {str(s.get("target")) for s in sync if s.get("event") == "land" and s.get("target") not in (None, "")}
    add, setup = [], []
    for ev in evs:
        if ev.kind == "camera" or ev.id in have or ev.what in ("exit", "light") or _small(ev) or ev.setup:
            continue
        hits = said_at(words, names.get(ev.id, []))
        inside = [h for h in hits if -CUT_GRACE_S * fps <= h < dur]
        if inside:
            w = max(0, inside[0])
        elif any(-3 * fps <= h < 0 for h in hits):
            w = 0
        elif not (ev.first and ev.synced is not None) and ev.start > CUT_GRACE_S * fps:
            setup.append(ev)
            continue
        else:
            continue
        if abs(ev.land - (w + SYNC_LAG_F)) > SYNC_EARLY_F:
            add.append({"frame": w, "event": "land", "target": ev.id})
            have.add(ev.id)
    step = min(RIPPLE_F, CUT_GRACE_S * fps / max(1, len(setup)))
    for k, ev in enumerate(setup):
        add.append({"frame": round(k * step), "event": "land", "target": ev.id})
    return list(sync) + add


def p90(xs: list[float]) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(0.9 * len(xs)))] if xs else 0.0


# ---------------------------------------------------------------- the Money Pipe: an analytic adapter
#
# A mirror of renderer/src/kit/stage/MoneyPipe.tsx (not imported: tests/test_diagram_geometry.py pins the strings):
# its state table, its morph's timing and its camera; its parts' boxes are studio/planner/framing.PIPE_BOXES (the
# TSX PART_BOX, pinned there by tests/test_round13.py). From a money_pipe shot's props and syncs it gives the shot's
# events (pipe_events, for the sync verdicts) and, at any frame, its parts and pipes on camera (pipe_scene, for the
# geometry rules).

PIPE_STATES = ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9"]
PIPE_PART_KEY = {"flights": "flightsW", "partner": "partnerW", "outlet": "outletDir", "level": "level",
                 "contents": "contents", "exits": "exits", "box": "box", "valve": "valve", "ledger": "ledger",
                 "ledger_gone": "ledgerGone", "ownership": "ownership", "locks": "locks", "thread": "thread", "door": "door",
                 "dial": "dial", "cards": "cards", "grey": "grey", "gauge": "gauge"}
PIPE_ORDER = {"built": 0, "flightsW": 0.05, "partnerW": 0.15, "outletDir": 0.35, "level": 0.5, "contents": 0.15,
              "exits": 0.1, "box": 0, "valve": 0, "divert": 0.25, "ledger": 0.1, "ledgerGone": 0, "ownership": 0.55,
              "locks": 0.35, "thread": 0, "door": 0.45, "dial": 0, "cards": 0.4, "copies": 0, "grey": 0.35, "gauge": 0}
ORDER_SPAN, MORPH_W, MORPH_LAND, PIPE_SYNC_LAG = 0.55, 0.45, 0.78, 4   # the morph (MoneyPipe.tsx)
PIPE_SMALL = {"divert", "grey", "level", "flightsW", "partnerW"}  # thickness, fill, greying: nothing moves far
# the element a state-table key draws (its names: the planner's MONEY_PIPE_ELEMENTS aliases), and the part a land
# sync targets to time it (PART_KEY's inverse)
PIPE_KEY_EL = {"flightsW": "flights", "partnerW": "partner", "outletDir": "outlet", "level": "reservoir",
               "contents": "box", "exits": "exits", "box": "box", "valve": "valve", "divert": "valve", "ledger": "ledger",
               "ledgerGone": "ledger", "ownership": "ownership", "locks": "thread", "thread": "thread", "door": "door",
               "dial": "dial", "cards": "card", "copies": "counter", "grey": "box", "gauge": "gauge", "built": "card"}


def pipe_land_keys(name: str) -> list[str]:
    """The state-table keys a `land:<name>` sync times (MoneyPipe.tsx landKeys): its PIPE_PART_KEY key, or every key
    the element of that planner id draws (PIPE_KEY_EL: land:box the box, its contents and its greying)."""
    out = [PIPE_PART_KEY[name]] if name in PIPE_PART_KEY else []
    return out + [k for k, el in PIPE_KEY_EL.items() if el == name and k not in out]


PIPE_FOCI = {"all": [960, 470, 1], "machine": [941, 352, 1.02], "inlets": [600, 420, 1.4], "card": [330, 420, 1.9],
             "reservoir": [960, 410, 1.6], "exits": [960, 340, 1.55], "box": [980, 650, 1.55], "valve": [760, 520, 1.55],
             "ledger": [1420, 660, 1.6], "dial": [1340, 470, 1.35], "seal": [1500, 420, 1.55], "gauge": [960, 400, 1.75]}
PIPE_STATE_FOCUS = {"S1": "machine", "S2": "machine"}
PIPE_CLEAR = {"bottom": 880.0, "tag": (0.0, 0.0, 660.0, 82.0), "brand": (1640.0, 1016.0, 1920.0, 1080.0)}
PIPE_EDGE_FADE_PX = 12   # MoneyPipe.tsx EDGE_FADE_PX: a part fades over its last this-many px to the clear frame
PIPE_LEDGER_FADE = 0.15  # MoneyPipe.tsx LEDGER_FADE: the ledger leaving (S8) is gone by this share of its slide
MOTION_FRAMES = {"hard_cut": 0, "crossfade": 12, "dip_to_black": 9, "whip": 10, "push": 22, "slide": 16}
PIPE_EXITS = [(530, 214), (750, 214), (1130, 214), (1455, 214)]


def _ease_io(t: float) -> float:
    return 2 * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 2 / 2


def _clamp01(t: float) -> float:
    return max(0.0, min(1.0, t))


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def pipe_shape(s: str, exits_early: bool = False) -> dict:
    """MoneyPipe.tsx shapeOf: the drawing in state `s` (each state adds to the last)."""
    k = max(1, PIPE_STATES.index(s) + 1 if s in PIPE_STATES else 1)
    pandemic, lent = 2 <= k <= 7, 4 <= k <= 7
    return {"built": 1, "flightsW": 0.12 if pandemic else 1, "partnerW": 0.5 if pandemic else 1,
            "outletDir": -1 if pandemic else 1, "level": 0.42 if k == 1 else 0.7 if k >= 8 else 0.8,
            "contents": int(k >= 3), "exits": int(k >= 3 or exits_early), "box": int(k >= 3), "valve": int(k >= 4),
            "divert": int(lent), "ledger": int(k >= 4), "ledgerGone": int(k >= 8), "ownership": int(k >= 4),
            "locks": int(lent and k >= 5), "thread": int(lent and k >= 5), "door": int(k >= 5), "dial": int(k >= 6),
            "cards": int(k >= 6), "copies": int(k == 7), "grey": int(k >= 8), "gauge": int(k >= 9)}


@dataclass
class PipeTiming:
    """A money_pipe shot's morph as MoneyPipe.tsx runs it (frames from the shot's start)."""
    state: str
    build: bool
    fr: dict
    to: dict
    rev: set
    changed: list
    land_at: int | None
    m0: int
    mdur: int
    starts: dict          # key -> the frame its change starts
    own: dict             # key -> its own targeted land's word frame
    cam0: list
    cam1: list
    cam_end: int          # a from_focus drift ends here (else the camera moves with the morph)
    drift: bool


def pipe_timing(props: dict, sync: list[dict], dur: int, arr: int = 0, fps: int = 30) -> PipeTiming:
    """The morph: every key of the state table that differs between from_state and state (hide held back, reveal
    played first), one morph of mDur placed so its first key reads as landed (MORPH_LAND of its MORPH_W window)
    PIPE_SYNC_LAG after the land word, key k at ORDER[k] * ORDER_SPAN of it (no offsets when the word is on the cut;
    a part with its own targeted land lands on it); and the camera (from_cam / from_focus -> cam / focus)."""
    state = props.get("state") if props.get("state") in PIPE_STATES else "S1"
    build = not props.get("from_state")
    exits_from = props.get("exits") == "shown" or (bool(props.get("exits")) and props.get("from_state") != props.get("state"))
    to = pipe_shape(state, bool(props.get("exits")))
    fr = {**{k: 0 for k in to}, "outletDir": to["outletDir"]} if build else pipe_shape(props["from_state"], exits_from)
    for part in props.get("hide") or []:
        k = PIPE_PART_KEY.get(part)
        if k:
            to[k] = fr[k]
    rev = set()
    for part in props.get("reveal") or []:
        k = PIPE_PART_KEY.get(part)
        if k:
            fr[k] = 1 if k in ("outletDir", "flightsW", "partnerW") else 0.42 if k == "level" else 0
            rev.add(k)
    land_at = next((int(s["frame"]) for s in sync if s.get("event") == "land" and s.get("target") in (None, "")), None)
    mdur = round((2.4 if build else 1.3) * fps)
    changed = [k for k in to if fr[k] != to[k]]
    off = {k: 0 if k in rev else PIPE_ORDER[k] * ORDER_SPAN for k in to}
    first_off = min((off[k] for k in changed), default=0)
    lead = round(mdur * (first_off + MORPH_W * MORPH_LAND))
    on_cut = not build and land_at is not None and land_at + PIPE_SYNC_LAG < lead
    if build:
        m0 = 4 - arr - 24 if arr > 0 and 4 < arr + 24 else 4  # arrive(4, arr): done before the scene shows
    elif land_at is not None:
        m0 = max(0, land_at + PIPE_SYNC_LAG - lead)
    else:
        m0 = max(round(0.45 * fps), arr + 6)
    own, own_at = {}, {}
    if not build:  # a part landed on its own word (`land` targeted at a PART_KEY name or an element id) lands on it
        for s in sync:
            if s.get("event") != "land" or s.get("target") in (None, ""):
                continue
            at = max(0, int(s["frame"]) + PIPE_SYNC_LAG - round(mdur * MORPH_W * MORPH_LAND))
            for k in pipe_land_keys(str(s["target"])):
                if k in changed and (k not in own or at < own[k]):  # a key two names time lands on the earlier word
                    own[k], own_at[k] = at, int(s["frame"])
    starts = {k: own.get(k, m0 + (0 if on_cut else round(mdur * off[k]))) for k in to}
    focus1 = props.get("focus") or PIPE_STATE_FOCUS.get(state, "all")
    focus0 = props.get("from_focus") or (PIPE_STATE_FOCUS.get(props["from_state"], "all") if props.get("from_state") else focus1)
    cam0 = list(props.get("from_cam") or (props["cam"] if props.get("cam") and not props.get("from_focus") and not props.get("from_state")
                                          else PIPE_FOCI.get(focus0, PIPE_FOCI["all"])))
    cam1 = list(props.get("cam") or PIPE_FOCI.get(focus1, PIPE_FOCI["all"]))
    moving = cam0 != cam1
    cam_end = min(dur - 1, max(round(0.8 * fps), m0)) if props.get("from_focus") and not build and changed and land_at is not None \
        else dur - 1
    return PipeTiming(state, build, fr, to, rev, changed, land_at, m0, mdur, starts, own_at, cam0, cam1, cam_end,
                      bool(props.get("from_focus")) or not moving)


def pipe_events(props: dict, sync: list[dict], dur: int, arr: int = 0, fps: int = 30) -> list[ShotEvent]:
    """A money_pipe shot's changes as ShotEvents (pipe_timing), one per element (it lands when its first key does):
    the first key carries the state's land word, a part with its own land its own; a build is setup (the whole
    machine on the cut); lights on their reveal syncs; the camera with the morph (`camera`, on the land word), or a
    from_focus drift (to the change when one plays on a word, else across the shot)."""
    t = pipe_timing(props, sync, dur, arr, fps)
    mdur, fr, to = t.mdur, t.fr, t.to
    first = min(t.changed, key=lambda x: t.starts[x]) if t.changed else None
    out = []
    for k in t.changed:
        s0 = t.starts[k]
        what = "enter" if fr[k] == 0 and to[k] == 1 else "exit" if fr[k] == 1 and to[k] == 0 else "move"
        if k == "ledgerGone":
            what = "exit" if to[k] else "enter"  # the ledger slides off the frame
        if k in PIPE_SMALL:
            what = "grey"  # a small change (thickness, fill, greying): pacing only
        synced = t.own.get(k, t.land_at if k == first else None)
        out.append(ShotEvent(PIPE_KEY_EL.get(k, k), "pipe", what, s0, s0 + round(mdur * MORPH_W * MORPH_LAND),
                             s0 + round(mdur * MORPH_W), synced, 0.0, k == first, t.build))
    merged: dict[str, ShotEvent] = {}
    for e in out:
        m = merged.get(e.id)
        if m is None or e.land < m.land:
            merged[e.id] = ShotEvent(e.id, e.kind, e.what, e.start, e.land, max(e.settle, m.settle if m else 0),
                                     e.synced if e.synced is not None else m.synced if m else None, e.travel,
                                     e.first or bool(m and m.first), e.setup)
        else:
            m.settle, m.first = max(m.settle, e.settle), m.first or e.first
            m.synced = m.synced if m.synced is not None else e.synced
    out = list(merged.values())
    rs = {str(s.get("target")): int(s["frame"]) for s in sync if s.get("event") == "reveal"}
    for j, i in enumerate(props.get("light") or []):
        r = rs.get(str(j), t.m0 + mdur + round((0.5 + 0.7 * j) * fps))
        out.append(ShotEvent(i, "pipe", "light", r - 2, r + PIPE_SYNC_LAG, r + 4, rs.get(str(j))))
    f0, f1 = t.cam0, t.cam1
    travel = math.hypot(f1[0] - f0[0], f1[1] - f0[1]) * max(f0[2], f1[2]) + 960 * abs(f1[2] / f0[2] - 1)
    if travel >= CAM_MIN_PX:
        if props.get("from_focus"):
            out.append(ShotEvent("camera", "camera", "drift", 0, round(0.78 * t.cam_end), t.cam_end, None, travel))
        else:
            out.append(ShotEvent("camera", "camera", "camera", t.m0, t.m0 + round(0.78 * mdur), t.m0 + mdur, t.land_at,
                                 travel))
    return out


def pipe_names(labels: dict | None = None) -> dict[str, list[tuple[str, ...]]]:
    """What narration calls each pipe element: the planner's aliases (MONEY_PIPE_ELEMENTS) and the shot's labels."""
    from ..planner.inputs import MONEY_PIPE_ELEMENTS
    out = {}
    for eid, el in MONEY_PIPE_ELEMENTS.items():
        seqs = {tuple(a.lower().split()) for a in el.aliases}
        if labels and labels.get(eid):
            seqs |= {(t,) for t in _toks(str(labels[eid])) if len(t) >= 4 and t not in SYNC_STOP}
        out[eid] = sorted(seqs)
    out["exits"] = sorted({q for k in ("exit:0", "exit:1", "exit:2", "exit:3") for q in out.get(k, [])} |
                          {("exits",), ("fears",)})
    return out


def pipe_rows(props: dict, sync: list[dict], words: list[tuple[str, int]], dur: int, arr: int = 0, shot: str = "",
              fps: int = 30) -> list[SyncRow]:
    """The shared verdicts (event_rows) on a money_pipe shot."""
    return event_rows(pipe_events(props, sync, dur, arr, fps), pipe_names(props.get("labels")), words, dur, fps, shot)


def pipe_shape_at(t: PipeTiming, frame: int) -> dict:
    """The state table's values at `frame` (each key on its own start, easeIO over MORPH_W of the morph)."""
    return {k: _lerp(t.fr[k], t.to[k], _ease_io(_clamp01((frame - t.starts[k]) / (t.mdur * MORPH_W)))) for k in t.to}


def pipe_camera(t: PipeTiming, frame: int, dur: int) -> tuple[float, float, float]:
    """MoneyPipe.tsx's camera at `frame`: (cx, cy, zoom), clamped to the drawing (the frame's centre is (960, 470))."""
    if t.drift:
        ct = _ease_io(_clamp01(frame / max(1, t.cam_end)))
    else:
        ct = _ease_io(_clamp01((frame - t.m0) / t.mdur))
    cx, cy, cz = (_lerp(a, b, ct) for a, b in zip(t.cam0, t.cam1, strict=True))
    hw, hh = 960 / cz, 470 / cz
    return min(1920 - hw, max(hw, cx)), min(1080 - hh, max(hh - 40, cy)), cz


def pipe_shown(box: Box, cam: tuple[float, float, float], beat_scale: float = 1.0) -> float:
    """MoneyPipe.tsx partShown: a part's opacity under the camera by its margin to the clear frame (the frame above
    the caption band, off the chapter tag's corner and the brand mark): 1 at PIPE_EDGE_FADE_PX inside it, 0 touching
    it; under the beat camera's own scale (about (960, 0.46 * 1080), as pipe_focus; the TSX reads the beat camera's
    origin and shift, which the money_pipe beats leave at scale 1, so the mirror takes the scale alone)."""
    cx, cy, z = cam
    oy = 0.46 * 1080
    b = (((box[0] - cx) * z) * beat_scale + 960, ((box[1] - cy) * z + 470 - oy) * beat_scale + oy,
         ((box[2] - cx) * z) * beat_scale + 960, ((box[3] - cy) * z + 470 - oy) * beat_scale + oy)
    if b[2] <= 0 or b[0] >= 1920 or b[3] <= 0 or b[1] >= 1080:
        return 0.0
    m = min(b[0], 1920 - b[2], b[1], PIPE_CLEAR["bottom"] - b[3])
    for q in (PIPE_CLEAR["tag"], PIPE_CLEAR["brand"]):
        m = min(m, max(b[0] - q[2], q[0] - b[2], b[1] - q[3], q[1] - b[3]))
    return _clamp01(m / PIPE_EDGE_FADE_PX)


def pipe_focus(cam: tuple[float, float, float], beat_scale: float = 1.0) -> list[float]:
    """The pipe's camera (and the beat camera's scale about (960, 0.46 * 1080)) as a to_screen focus."""
    cx, cy, z = cam
    zz = z * beat_scale
    oy = 0.46 * 1080
    return [cx, cy - ((470 - oy) * beat_scale + oy - 540) / zz, zz]


def pipe_scene(props: dict, sync: list[dict], dur: int, frame: int, arr: int = 0, fps: int = 30,
               beat_scale: float = 1.0, fade: bool = True) -> tuple[dict, list[float], set, set]:
    """A money_pipe shot at `frame` as a generic scene: (parts in drawing units, the to_screen focus, the parts the
    camera fade hides (MoneyPipe partShown), the lit parts). Each part's box is its framing.PIPE_BOXES box (labels
    included); the pipes are `flow` parts between their parts. With fade=False nothing fades: what the planner's
    camera alone would show. S7's three copies: the main machine only, shrunk into its slot."""
    from ..planner.framing import PIPE_BOXES
    t = pipe_timing(props, sync, dur, arr, fps)
    sh = pipe_shape_at(t, frame)
    cam = pipe_camera(t, frame, dur)
    cop = sh["copies"]
    if cop > 0.01:  # S7 pulls the camera back to the copies
        cam = (_lerp(cam[0], 960, cop), _lerp(cam[1], 470, cop), _lerp(cam[2], 1, cop))
    f = pipe_focus(cam, beat_scale)
    sc, tx, ty = _lerp(1, 0.34, cop), _lerp(0, 330 - 960 * 0.34, cop), _lerp(0, 430 - 470 * 0.34, cop)

    def m(b):  # the main machine's own transform (S7 shrinks it into the first slot)
        return (b[0] * sc + tx, b[1] * sc + ty, b[2] * sc + tx, b[3] * sc + ty)
    b = sh["built"]

    def node(o):
        return _clamp01((b - o) / 0.3)
    lx = 900 * _ease_io(sh["ledgerGone"])
    vis = {"card": node(0), "partner": node(0.15), "flights": node(0.4), "reservoir": node(0.35), "seal": node(0.5),
           "coin2": node(0.35) * (1 - 0.6 * sh["divert"]) * (1 - sh["gauge"]), "coin1": node(0.65) * (1 - sh["gauge"]),
           "cash_label": node(0.6), "outlet_label": node(0.65), "box": sh["box"] * (1 - 0.45 * sh["grey"]),
           "valve": min(1.0, 2 * sh["valve"]), "ledger": sh["ledger"] * (1 - _clamp01(_ease_io(sh["ledgerGone"]) / PIPE_LEDGER_FADE)), "door": sh["door"],
           "dial": sh["dial"], "gauge": sh["gauge"], **{f"exit:{i}": sh["exits"] for i in range(4)}}
    shown = {i: (1.0 if cop > 0.01 or not fade or i not in PIPE_BOXES or i in ("cash_label", "outlet_label")
                 or i == "ledger" and sh["ledgerGone"] > 0.01  # the ledger sliding off: its own fade, not the camera's
                 else pipe_shown(PIPE_BOXES[i], cam, beat_scale)) for i in vis}
    lit = set(props.get("light") or [])
    accent = props.get("accent")
    if accent:
        lit.add(accent)
    parts: dict[str, Part] = {}
    faded = set()
    for i, o in vis.items():
        if o < 0.5 or i not in PIPE_BOXES:
            continue
        bx = PIPE_BOXES[i]
        if i == "ledger":
            bx = (bx[0] + lx, bx[1], bx[2] + lx, bx[3])
        if i == "box":
            bx = (bx[0], bx[1] + 30 * (1 - _ease_io(sh["box"])), bx[2], bx[3] + 30 * (1 - _ease_io(sh["box"])))
        if shown[i] < 0.5:
            faded.add(i)
        parts[i] = Part(i, "part", [m(bx)], lit=i in lit)
    tank = (845, 255, 230, 270)

    def pipe(pid, pts, w, src, dst, o):
        if o >= 0.5 and w > 0.2:
            parts[pid] = Part(pid, "flow", [], lines=[([m((x, y, x, y))[:2] for x, y in pts], (w + 14) / 2 * sc)],
                              ends=(src, dst), content=False)

    def to_(i):  # the pipe's opacity follows its part's fade (MoneyPipe pipeTo), unless it is the subject
        return 1.0 if accent == i else shown.get(i, 1.0)
    pipe("pipe:card", [(342, 380), (420, 380)], 20, "card", "partner",
         node(0.1) * min(to_("card"), shown["partner"]))
    pipe("pipe:partner", [(620, 380), (712, 380), (tank[0], 380)], 26 * max(0.05, sh["partnerW"]), "partner", "reservoir",
         node(0.25) * to_("partner"))
    pipe("pipe:flights", [(960, 212), (960, tank[1])], 22 * max(0.04, sh["flightsW"]), "flights", "reservoir",
         node(0.45) * to_("flights"))
    pipe("pipe:seal", [(tank[0] + tank[2], 330), (1570, 330)], 24, "reservoir", "seal", node(0.55) * to_("seal"))
    pipe("pipe:outlet", [(tank[0] + tank[2], 470), (1570, 470)], 22, "reservoir", "seal",
         node(0.6) * (1.0 if accent == "outlet" else shown["seal"]))
    pipe("pipe:valve", [(712, 380), (712, 725), (810, 725)], 22 * sh["divert"], "valve", "box",
         sh["valve"] * min(to_("valve"), shown["box"]))
    pipe("pipe:ledger", [(1110, 725), (1330 + lx, 725)], 22 * sh["divert"] * (1 - sh["ledgerGone"]), "box", "ledger",
         sh["ledger"] * min(to_("ledger"), shown["box"]))
    pipe("pipe:ownership", [(1070, 660), (1070, 640), (1772, 640), (1772, 400), (1736, 400)], 5, "box", "seal",
         sh["ownership"])
    for i, (x, y) in enumerate(PIPE_EXITS):
        pipe(f"wire:exit:{i}", [(x, y + 36), (min(tank[0] + tank[2] - 20, max(tank[0] + 20, x)), tank[1] - 4)], 3,
             f"exit:{i}", "reservoir", sh["exits"] * shown[f"exit:{i}"])  # the wire goes with its door
    return parts, f, faded, lit


PIPE_STEP_F = 6  # a pipe shot is judged every this many frames (a drift carries parts across the edge between)


def pipe_frames(t_dur: int, evs: list[ShotEvent]) -> list[int]:
    """The frames a pipe shot is judged at: 2 in, every PIPE_STEP_F, its last landing, its last."""
    lands = [e.settle for e in evs if 0 < e.settle < t_dur - 1 and e.kind != "camera"]
    return sorted({2, *range(2, t_dur - 1, PIPE_STEP_F), max(lands) if lands else t_dur // 2, t_dur - 1})


def scene_findings(parts: dict, f: list[float], gone=(), lit=()) -> list[tuple[str, str, str]]:
    """The geometry rules on one generic scene: [(rule, part, what)]. `gone`: parts faded (not drawn). Rules: `cut`
    (a drawn part the frame crops), `lit_cut` (a lit one), `zone` (under the caption band, the chapter tag or the
    brand mark), `orphan`, `line_from_off`, `weak_spot` (the lit parts too small to be the subject), `lopsided`."""
    shown = {i: p for i, p in parts.items() if i not in gone}
    out = []
    for i, p in shown.items():  # partly in the frame (wholly out is simply not in the picture)
        if p.kind not in LINE_KINDS and not p.faint and any(cut(to_screen(b, f)) for b in _ink_boxes(p)):
            out.append(("lit_cut" if i in lit else "cut", i, "the frame crops it"))
    for i, z in zone_hits({i: p for i, p in shown.items() if p.kind not in LINE_KINDS}, f):
        out.append(("zone", i, f"under the {z}"))
    for p in shown.values():
        if p.kind not in LINE_KINDS and orphaned(p, f):
            out.append(("orphan", p.id, "its name in frame without its icon"))
    for fid, share in flows_from_off(parts, f, set(gone)):
        out.append(("line_from_off", fid, f"{share:.0%} on screen, its source off the frame or faded"))
    lit_in = [i for i in lit if i in shown]
    if lit_in and spot_weak(shown, lit_in, f):
        out.append(("weak_spot", "+".join(sorted(lit_in)), "the lit parts are too small to be the subject"))
    off, left, right = balance(shown, f, lit_in)
    if lopsided(off, left, right) and not thirds(shown, f, lit_in, off, left, right):
        out.append(("lopsided", "", f"weight {off:+.0%}, margins {left:.0f}/{right:.0f}px"))
    return out


def plan_pipe_shots(plan: dict) -> list[dict]:
    """A render plan's money_pipe shots: [{id, props, sync, dur, arr, words: [(text, frame from the shot's start)],
    beat_scale}] (words from 3 s before the shot to its end)."""
    fps = int(plan.get("fps") or 30)
    words = [(w["text"], int(w["start_frame"])) for c in plan.get("captions") or [] for w in c.get("words") or []]
    out = []
    for b in plan.get("beats") or []:
        g = b.get("graphic") or {}
        if g.get("component") != "money_pipe":
            continue
        t0, n = int(b["start_frame"]), int(b["duration_frames"])
        kind = b.get("transition_in") or "hard_cut"
        arr = 0 if kind == "hard_cut" else int(b.get("transition_frames") or MOTION_FRAMES.get(kind, 0))
        cam = b.get("camera") or {}
        scale = float(cam.get("end_scale") or 1.0) if cam.get("move") in ("push_in", "pull_out") else float(cam.get("start_scale") or 1.0)
        out.append({"id": b.get("id", ""), "props": g.get("props") or {}, "sync": b.get("sync") or [], "dur": n, "arr": arr,
                    "beat_scale": scale, "words": [(t, f - t0) for t, f in words if t0 - 3 * fps <= f < t0 + n]})
    return out


def pipe_audit(shots: list[dict], fps: int = 30, fade: bool = True) -> dict:
    """The shared rules on money_pipe shots (plan_pipe_shots): {"rows": the sync rows, "geo": [(rule, shot, frame,
    part, what)], "faded": [(shot, frame, part)]: the parts the camera fade had to hide}."""
    rows, geo, faded = [], [], []
    for s in shots:
        evs = pipe_events(s["props"], s["sync"], s["dur"], s["arr"], fps)
        rows += event_rows(evs, pipe_names(s["props"].get("labels")), s["words"], s["dur"], fps, s["id"])
        for fr in pipe_frames(s["dur"], evs):
            parts, f, gone, lit = pipe_scene(s["props"], s["sync"], s["dur"], fr, s["arr"], fps, s.get("beat_scale", 1.0), fade)
            faded += [(s["id"], fr, i) for i in sorted(gone)]
            geo += [(r, s["id"], fr, i, w) for r, i, w in scene_findings(parts, f, gone, lit)]
    return {"rows": rows, "geo": geo, "faded": faded}


def replan_pipe_cams(shots: list[dict]) -> list[dict]:
    """The shots with the cameras today's planner would give them (studio/planner/plan.py: framing.pipe_cam for the
    focus, the last pipe shot's camera, or the from_focus fit, for where a chained scene opens), in place of the ones
    frozen in their props: what a re-plan changes."""
    from ..planner.framing import pipe_cam
    out, last = [], None
    for s in shots:
        props = {k: v for k, v in s["props"].items() if k not in ("cam", "from_cam")}
        c1 = pipe_cam(props)
        if c1 is not None:
            props["cam"] = list(c1)
            c0 = last if (props.get("from_state") or props.get("from_focus")) else None
            if c0 is None and props.get("from_focus"):
                c0 = pipe_cam(props, focus_key="from_focus")
            if c0 is not None:
                props["from_cam"] = list(c0)
            last = c1
        else:
            last = None
        out.append({**s, "props": props})
    return out


# ---------------------------------------------------------------- rendered frames: the probe adapter (a stub)

def probe_scene(fr: dict) -> tuple[dict, list[float], set, set]:
    """A probed frame (renderer stills/layout --geometry) as a generic scene in screen px (focus [960, 540, 1]):
    each [data-part] group a part (its box; `lit` when the probe marks it lit or accented), each graphic text a
    word on its owner (the text's `name` "text@owner#..." or a `part` key), each [data-qc="line"] a flow part between
    its data-from and data-to parts (`lines`: [{"from", "to", "pts" | "box"}]). A stub: the probe emits parts and
    texts today (a text inside a part's box is that part's); lines, `lit` and `owner` are read when it emits them (MoneyPipe.tsx carries data-qc="line" with
    data-from / data-to since kit round 13). Returns (parts, focus, gone, lit): texts under 0.3 opacity are gone."""
    parts: dict[str, Part] = {}
    lit: set[str] = set()
    for p in fr.get("parts") or []:
        pid = str(p.get("part"))
        q = parts.setdefault(pid, Part(pid))
        q.shapes.append(tuple(p["box"]))
        if p.get("lit") or p.get("accent"):
            q.lit = True
            lit.add(pid)
    for t in fr.get("texts") or []:
        if t.get("role") not in (None, "graphic") or t.get("opacity", 1) < 0.3:
            continue
        name = str(t.get("name") or "")
        owner = t.get("owner") or t.get("part") or (name.split("@")[1].split("#")[0] if "@" in name else None)
        box = tuple(t.get("ink") or t.get("box"))
        word = Text(str(t.get("text", "")), box, "text", float(t.get("px") or 0))
        if not owner:  # a word inside a part's group box is that part's (its label drawn in the group)
            cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            owner = next((q.id for q in parts.values() if q.shapes and any(
                b[0] <= cx <= b[2] and b[1] <= cy <= b[3] for b in q.shapes)), None)
        if owner:
            parts.setdefault(owner, Part(owner)).words.append(word)
        else:
            parts[f"text:{word.text}"] = Part(f"text:{word.text}", "label", words=[word])
    for k, ln in enumerate(fr.get("lines") or []):
        pts = ln.get("pts")
        if not pts and ln.get("box"):
            b = ln["box"]
            pts = [(b[0], (b[1] + b[3]) / 2), (b[2], (b[1] + b[3]) / 2)] if b[2] - b[0] >= b[3] - b[1] else \
                [((b[0] + b[2]) / 2, b[1]), ((b[0] + b[2]) / 2, b[3])]
        if pts:
            lid = f"line:{ln.get('from', '')}>{ln.get('to', '')}:{k}"
            parts[lid] = Part(lid, "flow", lines=[([tuple(x) for x in pts], float(ln.get("half", 4)))],
                              ends=(str(ln.get("from", "")), str(ln.get("to", ""))), content=False)
    return parts, [960.0, 540.0, 1.0], set(), lit
