"""v2.8 Evolving diagrams: where things land on screen, and whether they read on a phone.

A layout model of renderer/src/kit/stage/SpineDiagram.tsx at rest (the end of every state): each element's position
(beam tilt from the weights on its pans, anchors, groups) and bounding box, each word's rendered size, and the camera.
It is what the platform uses to

- **fit** (`spec.fit`, default on): every wide state's camera is computed so the drawing fills the safe area;
- **auto-focus**: a focus written as `{"on": [ids], "margin": 80}` is computed from those elements' boxes and widened
  until no word is cut by the frame;
- **check** (`layout_errors`, hard): every word >= 32 px at 1080p and key numbers ($, %) >= 64 px, as rendered
  (size x group scale x zoom); no word cut by the frame at a state's camera (unless the element says `crop_ok`); the
  wide view fills >= 60% of the safe area. And (`density_notes`, soft): <= 4 new worded elements per state, <= 7 on
  screen at once.

A group drawn smaller than GROUP_TEXT_MIN drops its members' words (renderer and model agree): a miniature is read by
shape, never by squinting. `compile_spec` turns a spec into what the renderer is given (numeric foci only).
"""
from __future__ import annotations

import copy
import dataclasses
import math
import re
from dataclasses import dataclass, field

# mirrors TXT in SpineDiagram.tsx (test_spine_diagram checks they agree)
TXT = {
    "label": 36, "token_label": 32, "beam_label": 34, "container_label": 34, "flow_label": 32,
    "counter": 96, "counter_label": 32, "counter_sub": 28, "gauge_label": 30, "gauge_value": 64,
    "stamp_rect": 46, "stamp_round": 34, "stamp_round_long": 26, "stamp_sub": 32,
    "brick": 56, "brick_sub": 24, "tag": 54, "tag_long": 30, "tag_sub": 24, "card": 28, "card_sub": 32,
    "box": 62, "box_long": 40, "box_sub": 26, "banknote": 28, "chip": 22, "latch": 32, "gate": 38, "plate": 28, "doc": 32,
}
GROUP_TEXT_MIN = 0.75
DOC_Y = 40            # a doc's name: its baseline this far below the doc, in the house label face (caps)
DOC_SUB_DY = 38       # a doc's second line (its sub) sits this far below its first (mirrors SpineDiagram.tsx)
MIN_TEXT_PX = 32       # any word, as rendered at 1080p
MIN_TEXT_H = 22.0      # and its letters at least this tall on screen (cap height; x-height for lower case)
CAP_H = {"caps": 0.70, "display": 0.72, "serif": 0.708}   # cap height (em) of the vendored faces
X_H = {"caps": 0.70, "display": 0.54, "serif": 0.514}     # x-height (em); caps are drawn upper-cased
MIN_KEY_PX = 64        # a key number: a money figure or a percentage
FILL_MIN = 0.60        # the wide view: the subject's box over the safe area
MAX_NEW_TEXT = 4       # worded elements that appear (or change words) in one state
MAX_VISIBLE_TEXT = 7   # worded elements on screen at once
MIN_GAP_PX = 12        # between a word and any other word, solid shape or line (screen px)
ICON_GAP_PX = 20       # between a figure and another part's icon or words (salad_back S5: $6M crowding the tank)
EM_GAP = 0.5           # ... and a word keeps half its own size (on screen, up to ICON_GAP_PX) from another part's icon
#                        (salad S6: the R of RECEIPTS against ALLIED's border)
SAFE = (96.0, 54.0, 1824.0, 1026.0)  # 90% title-safe area of the 1920x1080 frame
# where a wide view puts the drawing: title-safe at the sides, and above a one-line burned-in caption (its plate's top
# is at 1080 - 96 - 82 = 902) by BAND_GAP_PX, so a caption never covers it nor sits flush under it (salad_back S3/S4:
# 'BAYONNE' on the band's top edge). The top moved up by the same 24px so a fitted drawing keeps its height (and its
# words their size); the chapter tag (top-left, BANDS["tag"]) is kept clear by the band check, not by the area
BAND_GAP_PX = 24
CONTAINER_LABEL_DY = 60  # a tank's name baseline below its floor (SpineDiagram.tsx; salad_back S5: at 46 it ran into it)
DRAW = (96.0, 82.0, 1824.0, 902.0 - BAND_GAP_PX)
FIT_ZOOM = (0.5, 3.0)
KEY = re.compile(r"[$€£¥]\s?~?\d|\d\s?%")

# glyph boxes at size 1, origin at the bottom centre (as drawn)
GLYPH_BOX = {
    "brick": (-122, -128, 122, 0), "seat": (-28, -76, 30, 0), "card": (-100, -124, 100, 0), "coin": (-21, -37, 21, 0),
    "chip": (-30, -56, 30, 0), "seal": (-50, -100, 50, 0), "lock": (-24, -56, 24, 0), "tag": (-108, -116, 104, 0),
    "box": (-150, -186, 156, 0), "banknote": (-96, -104, 96, 0), "plane": (-40, -64, 40, 4), "latch": (-96, -52, 15, 0),
    "dial": (-56, -108, 56, 4), "key": (-15, -61, 15, 0), "doc": (-50, -140, 50, 30),
}
# Advance widths (1/1000 em) of printable ASCII (32-126) in the vendored fonts the renderer draws with
# (renderer/public/fonts): caps = DM Sans 700, display = Archivo Black, serif = Playfair Display italic. Mirrored by
# ADV in SpineDiagram.tsx; tests/test_diagram_metrics.py checks both against the font files. (A flat 0.62 em per
# character drew "SUSPENDED" 25% narrower than it is: the stamp's plate was sized to it and the word ran off it.)
ADV = {
    "caps": [235, 309, 367, 857, 604, 902, 781, 197, 405, 405, 513, 579, 246, 576, 252, 427, 704, 364, 577, 603, 650, 622, 634, 537,
             633, 635, 254, 278, 579, 579, 579, 538, 1046, 709, 638, 738, 707, 583, 556, 778, 714, 272, 541, 653, 558, 886, 729, 784,
             614, 784, 631, 604, 597, 685, 706, 1018, 670, 635, 577, 377, 427, 377, 677, 725, 235, 586, 655, 607, 655, 602, 371, 596,
             618, 274, 274, 578, 267, 941, 617, 610, 655, 655, 409, 532, 433, 616, 565, 820, 571, 604, 490, 470, 272, 470, 579],
    "display": [333, 333, 500, 660, 667, 1000, 889, 278, 389, 389, 556, 660, 333, 333, 333, 278, 667, 667, 667, 667, 667, 667, 667, 667,
                667, 667, 333, 333, 660, 660, 660, 611, 740, 778, 778, 778, 778, 722, 667, 833, 833, 389, 667, 833, 667, 944, 833, 833,
                722, 833, 778, 722, 722, 833, 778, 1000, 778, 778, 722, 389, 278, 389, 660, 500, 333, 667, 667, 667, 667, 667, 389, 667,
                667, 333, 333, 667, 333, 1000, 667, 667, 667, 667, 444, 611, 444, 667, 611, 944, 667, 611, 556, 389, 278, 389, 660],
    "serif": [253, 263, 296, 639, 551, 766, 817, 187, 361, 361, 495, 585, 252, 504, 244, 468, 565, 342, 503, 485, 515, 459, 527, 487,
              544, 513, 278, 287, 602, 663, 602, 438, 848, 629, 632, 670, 725, 610, 566, 705, 755, 341, 636, 675, 586, 868, 770, 729,
              589, 781, 664, 554, 659, 682, 632, 902, 699, 670, 652, 300, 492, 300, 535, 744, 320, 523, 504, 432, 542, 429, 321, 449,
              536, 302, 276, 515, 277, 809, 580, 488, 551, 507, 426, 381, 336, 567, 533, 685, 526, 481, 445, 306, 318, 306, 649],
}
TRACK = {"caps": 0.12, "display": 0.0, "serif": 0.0}   # letter-spacing (em) of the renderer's Text for each font
STAMP_TRACK = {"rect": 0.06, "round": 0.04}
STAMP_PAD = 28         # a rect stamp's plate reaches this far past its word on each side (at size 1)
STAMP_TILT = {"rect": -9.0, "round": -10.0}  # degrees; the drawn plate is the rotated rectangle
Box = tuple[float, float, float, float]
SELF_EVIDENT_GLYPHS = frozenset({"plane", "coin", "banknote", "lock", "key", "chip", "dial"})  # mirrors diagram.SELF_EVIDENT


TAG_PX = 36.0  # a spotlight's name is never drawn smaller than this (world units; a small doc's own label size is ~13)


def tag_slot(e) -> bool:
    """Whether the renderer prints a spotlight's name under this element (mirrors `tagSlot` in SpineDiagram.tsx): a
    token that is not a pictogram and does not hang on a scale (a pan's load would have its name drawn on the pan's
    rim; the scale's story names it)."""
    return e.kind == "token" and e.glyph not in SELF_EVIDENT_GLYPHS and ":" not in (e.on or "")


def tag_name(eid: str) -> str:
    """The name a spotlight prints under a bare actor, as the planner writes it (its id is one of its aliases; capped
    at 18 characters like graphics.SpineDiagramProps.tags)."""
    return eid.replace("_", " ").upper()[:18]


@dataclass
class Word:
    role: str
    text: str
    px: float          # nominal, in the element's frame (after its own size)
    key: bool = False
    box: Box | None = None   # world (after groups)
    backed: bool = False     # drawn on its own opaque shape (only what is drawn above it can hide it)
    spill: bool = False      # meant to sit on its own shape but wider than it: it runs off the glyph
    font: str = "caps"


@dataclass
class Placed:
    id: str
    kind: str
    box: Box                  # world (after groups), before the camera
    gscale: float             # product of its groups' scales
    words: list[Word] = field(default_factory=list)
    muted: bool = False
    faint: bool = False
    content: bool = True      # counts toward the drawing's extent (flows and fallen things do not)
    crop_ok: bool = False
    order: int = 0            # drawing order (later is on top)
    shapes: list[Box] = field(default_factory=list)                       # solid parts, world
    lines: list[tuple[list[tuple[float, float]], float]] = field(default_factory=list)  # (points, half width), world
    covers: list[str] = field(default_factory=list)
    covered: bool = False     # an overlay that `covers` it is on stage: its words are hidden
    hushed: bool = False      # covered, but its name below it stays (only its on-glyph words are hidden)
    at: tuple[float, float] | None = None  # a token's origin (bottom centre), world
    host: str | None = None   # a hung token: the part its string starts from (its words may sit by the string's top)


def tilt_for(left: float, right: float, mx: float = 20) -> float:
    return 0.0 if left + right < 1e-3 else mx * math.tanh((right - left) / (0.55 * (left + right) + 0.05))


def _union(boxes: list[Box]) -> Box | None:
    boxes = [b for b in boxes if b]
    if not boxes:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


def text_w(text: str, px: float, font: str = "caps", track: float | None = None) -> float:
    """A word's drawn width: the font's advances plus its letter-spacing (caps are drawn upper-cased)."""
    adv = ADV.get(font, ADV["caps"])
    t = text.upper() if font == "caps" else text
    tr = TRACK.get(font, 0.0) if track is None else track
    return px * sum((adv[ord(c) - 32] if 32 <= ord(c) < 127 else 800) / 1000 + tr for c in t)


def text_height(text: str, px: float, font: str = "caps") -> float:
    """How tall a word's letters stand: cap height when it is all capitals (or set in caps), else x-height."""
    lower = font != "caps" and text != text.upper()
    return px * (X_H if lower else CAP_H).get(font, 0.7)


def min_text_px(text: str, font: str = "caps") -> float:
    """The smallest size a (non-key) word may render at, 1080p: MIN_TEXT_PX, and letters MIN_TEXT_H tall."""
    return max(float(MIN_TEXT_PX), MIN_TEXT_H / max(text_height(text, 1.0, font), 0.3))


def text_box(x: float, y: float, text: str, px: float, font: str = "caps", anchor: str = "middle", track: float | None = None) -> Box:
    """A word's box from its baseline: caps have no descenders; serif and display may."""
    w = text_w(text, px, font, track)
    x0 = x - w / 2 if anchor == "middle" else x - w if anchor == "end" else x
    return (x0, y - 0.74 * px, x0 + w, y + (0.06 if font == "caps" else 0.2) * px)


GAUGE_PLATE = (1.3, 0.9)  # the dial's name plate on its rim: height and side padding, in label px (TSX GAUGE_PLATE)
GLYPH_H = {"brick": 128, "seat": 72, "card": 124, "coin": 32, "chip": 52, "seal": 100, "lock": 46, "tag": 116, "box": 142,
           "banknote": 104, "plane": 60, "latch": 50, "dial": 104, "gate": 92, "plate": 54, "key": 60, "doc": 140}


PORT_BOX = {**GLYPH_BOX, "doc": (-50, -140, 50, 0)}   # an icon's own outline (a doc's name below it is not)
PORT_M = 24.0          # a line ends this far outside an icon's outline (mirrors SpineDiagram.tsx)


def line_half(e) -> float:
    """Half a flow's drawn width at rest (world): what must clear an icon besides the line's middle."""
    style = e.style or ("arrow" if e.kind == "arrow" else "pipe")
    w = e.width if e.width is not None else 1.0
    return {"pipe": (22 * w + 14) / 2, "dots": 4.0, "arrow": max(4 * w, 13.0 if e.glyph else 0.0)}.get(style, 40 * (e.size or 0.56))


def port_pt(glyph: str | None, size: float, origin: tuple[float, float], toward: tuple[float, float],
            lines: int = 0, pad: float = 0.0) -> tuple[float, float]:
    """Where a line meets an icon it connects to: on the icon's outline, on the side that faces `toward` (its bend,
    or its other end), PORT_M outside it, never at the glyph's middle (salad_back S6, ep02 S4: lines ran into the seat
    and across it). Mirrors portPt in SpineDiagram.tsx."""
    g = PORT_BOX.get(glyph or "", (-20, -40, 20, 0))
    if glyph == "doc" and lines:  # a doc's name is printed under it: a line leaves below its words, not through them
        g = (g[0], g[1], g[2], DOC_Y + 8 + (lines - 1) * DOC_SUB_DY)
    cx, cy = origin[0] + (g[0] + g[2]) / 2 * size, origin[1] + (g[1] + g[3]) / 2 * size
    hw, hh = (g[2] - g[0]) / 2 * size, (g[3] - g[1]) / 2 * size
    dx, dy = toward[0] - cx, toward[1] - cy
    n = math.hypot(dx, dy)
    if n < 1e-6:
        return (cx, cy)
    m = PORT_M * size + pad  # the margin, and the line's own half width: its side stays off the icon
    if glyph == "doc" and lines and toward[1] > cy + hh:  # below a doc's name: straight down from under it (its words
        return (cx, cy + hh + m)                             # are wider than the doc: a slant would graze them)
    t = min(hw / abs(dx) if dx else 1e18, hh / abs(dy) if dy else 1e18)
    return (cx + dx * t + m * dx / n, cy + dy * t + m * dy / n)


def _glyph_words(glyph: str | None, text: str, sub: str) -> list[tuple[str, str, float, float, float, str, bool, float | None]]:
    """(role, text, px, x, y, font, backed, tracking) at size 1, origin at the glyph's bottom centre (as drawn)."""
    T = TXT
    table = {
        "brick": [("text", text, T["brick"], 22, -50, "display", True, None), ("sub", sub, T["brick_sub"], 22, -18, "caps", True, 0.14)],
        "tag": [("text", text, T["tag_long"] if len(text) > 9 else T["tag"], 14, -46, "display", True, None),
                ("sub", sub, T["tag_sub"], 14, -14, "caps", True, 0.14)],
        "card": [("text", text, T["card"], 8, -70, "caps", True, 0.14), ("sub", sub, T["card_sub"], 8, -28, "serif", True, None)],
        "box": [("sub", sub, T["box_sub"], 0, -106, "caps", True, 0.14),
                ("text", text, T["box_long"] if len(text) > 6 else T["box"], 0, -36, "display", True, None)],
        "banknote": [("text", text, T["banknote"], 0, -42, "display", True, None)],
        "chip": [("text", text, T["chip"], 0, -18, "caps", True, 0.0)],
        "latch": [("text", text, T["latch"], -59, -14, "serif", True, None)],
        "gate": [("text", text.upper(), T["gate"], 0, -32, "display", True, 0.04)],
        "plate": [("text", text, T["plate"], 0, -17, "caps", True, 0.08)],
        "doc": [("text", text, T["doc"], 0, DOC_Y, "caps", False, None), ("sub", sub, T["doc"], 0, DOC_Y + DOC_SUB_DY, "caps", False, None)],
    }
    return [w for w in table.get(glyph or "", []) if w[1]]


# the span (glyph-local x) a word printed on a glyph must stay inside, and its margin: a longer word is set smaller
# until it fits (mirrors GLYPH_SPAN in SpineDiagram.tsx); "CAYMAN CO." on a box ran over the box's border
GLYPH_SPAN = {"brick": (-122, 122, 10), "tag": (-74, 104, 10), "card": (-84, 100, 8), "box": (-150, 150, 24),
              "banknote": (-84, 84, 8), "chip": (-26, 26, 4), "latch": (-92, -26, 6)}


def glyph_fit_px(glyph: str | None, text: str, px: float, x: float, font: str, track: float | None, w: float | None = None) -> float:
    """The size a word printed at glyph-local x is drawn at: its nominal `px`, shrunk to fit the glyph's span."""
    if glyph == "gate":
        lo, hi, m = -(w or 600) / 2, (w or 600) / 2, 20
    elif glyph in GLYPH_SPAN:
        lo, hi, m = GLYPH_SPAN[glyph]
    else:
        return px
    avail = 2 * min(x - lo, hi - x) - 2 * m
    tw = text_w(text, px, font, track)
    return px if tw <= avail or tw <= 0 else px * avail / tw


def stamp_width(text: str, w: float | None = None) -> float:
    """A rect stamp's plate width at size 1: wide enough for its word and a margin, never narrower than `w` (mirrors
    stampWidth in SpineDiagram.tsx)."""
    return max(w or 0.0, 200.0, text_w(text.upper(), TXT["stamp_rect"], "display", STAMP_TRACK["rect"]) + 2 * STAMP_PAD)


def stamp_round_px(text: str) -> float:
    """A round stamp's word size at size 1: its nominal size, shrunk until the word fits inside the inner ring (mirrors
    stampRoundPx in SpineDiagram.tsx)."""
    px = TXT["stamp_round_long"] if len(text) > 7 else TXT["stamp_round"]
    fit = 2 * 68 - 24  # the inner ring's diameter, less a margin
    w = text_w(text.upper(), px, "display", STAMP_TRACK["round"])
    return px if w <= fit else px * fit / w


def _rot_box(b: Box, deg: float, cx: float, cy: float) -> Box:
    """The bounds of box `b` turned `deg` degrees about (cx, cy)."""
    a = math.radians(deg)
    c, s_ = math.cos(a), math.sin(a)
    pts = [(x, y) for x in (b[0], b[2]) for y in (b[1], b[3])]
    rp = [(cx + (x - cx) * c - (y - cy) * s_, cy + (x - cx) * s_ + (y - cy) * c) for x, y in pts]
    return (min(p[0] for p in rp), min(p[1] for p in rp), max(p[0] for p in rp), max(p[1] for p in rp))


def _quad(a, v, b, n: int = 24) -> list[tuple[float, float]]:
    return [((1 - u) ** 2 * a[0] + 2 * (1 - u) * u * v[0] + u * u * b[0], (1 - u) ** 2 * a[1] + 2 * (1 - u) * u * v[1] + u * u * b[1])
            for u in (i / n for i in range(n + 1))]


def hang_from(spec, e, shown) -> object | None:
    """The load a hung token's string starts from (SpineDiagram.tsx hangFrom): the lowest token above it on the same
    beam anchor (a smaller dy) that is on screen, so a string never runs over another load's words (forever_scale S3:
    VROOM's string crossed ROTHSTEIN's plate); None: from the anchor itself."""
    up = [o for o in spec.elements if o.id != e.id and o.on == e.on and o.kind == "token" and o.dy < e.dy and shown(o.id)]
    return max(up, key=lambda o: o.dy) if up else None


def layout(spec, state: str, vals: dict | None = None, probe_tags: bool | dict = False, spot=()) -> dict[str, Placed]:
    """Every element on stage in `state`, at rest: its words (with boxes), solid shapes and lines, in world coordinates
    (the renderer's pos() and drawing, at rest). `vals` replaces the state's resolved table (a moment inside a change:
    `moment_table`). `probe_tags`: a bare actor (a token with no label and no text) gets the name a spotlight would
    print in its label slot (SpineDiagram.tsx `tag`), so the slot is measured before any shot asks for it. `spot`: the
    actors a spotlight cut-in lights, their names set SPOT_NAME_SCALE larger (top kept where it was)."""
    from .diagram import resolve
    vals = vals or resolve(spec, state)
    names = spec.state_names()
    k = names.index(state) if state in names else -1
    before = resolve(spec, names[k - 1]) if k > 0 else None  # a strike leaves the old figure on screen
    by = {e.id: e for e in spec.elements}
    num = lambda i, k: float(vals[i][k])  # noqa: E731
    # beams at rest: tilt toward the weights on their pans
    beams: dict[str, dict] = {}
    for b in (e for e in spec.elements if e.kind == "beam"):
        def load(side: str) -> float:
            if num(b.id, f"cut_{side}") > 0.02:
                return 0.0
            tot = 0.0
            for e in spec.elements:
                if e.on == f"{b.id}:{side}" or (e.on == f"{b.id}:{side}_chain" and e.dy > b.cut_at):
                    if num(e.id, "show") > 0.5 and num(e.id, "fall") <= 0.02:
                        tot += num(e.id, "weight")
            return tot
        th = max(-26.0, min(26.0, tilt_for(load("left"), load("right"), b.max_tilt)))
        a = math.radians(th)
        px, py = num(b.id, "x"), num(b.id, "y")
        beams[b.id] = {"pivot": (px, py), "tipL": (px - b.length * math.cos(a), py - b.length * math.sin(a)),
                       "tipR": (px + b.length * math.cos(a), py + b.length * math.sin(a)),
                       "dropL": 1300 * num(b.id, "cut_left") ** 2, "dropR": 1300 * num(b.id, "cut_right") ** 2}
    cache: dict[str, tuple[float, float]] = {}

    def pos(i: str, depth: int = 0) -> tuple[float, float]:
        if i in cache:
            return cache[i]
        e = by[i]
        p = (num(i, "x"), num(i, "y"))
        if e.on and depth < 12:
            ref, _, anchor = e.on.partition(":")
            if anchor and ref in beams:
                b, be = beams[ref], by[ref]
                tip = b["tipL"] if anchor.startswith("left") else b["tipR"]
                if anchor in ("left", "right"):
                    p = (tip[0], tip[1] + be.hang)
                elif anchor.endswith("_chain"):
                    p = (tip[0], tip[1] + e.dy)
                else:
                    p = b["pivot"]
                side = "L" if anchor.startswith("left") else "R"
                if anchor in ("left", "right") or (anchor.endswith("_chain") and e.dy > be.cut_at):
                    p = (p[0], p[1] + b["drop" + side])
                p = (p[0] + e.dx, p[1] + (0 if anchor.endswith("_chain") else e.dy))
            elif ref in by:
                q = pos(ref, depth + 1)
                p = (q[0] + e.dx, q[1] + e.dy)
        fall = num(i, "fall")
        if fall > 0:
            p = (p[0], p[1] + 1300 * fall * fall)
        cache[i] = p
        return p

    def ref_pt(r, e) -> tuple[float, float]:
        """A flow's endpoint (the renderer's refPt)."""
        if isinstance(r, list):
            return (r[0], r[1])
        ref, _, anchor = r.partition(":")
        if anchor and ref in beams:
            b, be = beams[ref], by[ref]
            if anchor == "left":
                return (b["tipL"][0] + (be.pan_width + 8 if e.from_ == r else -be.pan_width - 8), b["tipL"][1] + be.hang - 14 + b["dropL"])
            if anchor == "right":
                return (b["tipR"][0] + be.pan_width + 8, b["tipR"][1] + be.hang - 14 + b["dropR"])
            return b["tipL"] if anchor == "left_chain" else b["tipR"] if anchor == "right_chain" else b["pivot"]
        q, t = pos(ref), by[ref]
        if t.kind != "token":
            return q
        other = e.to if e.from_ == r else e.from_
        if e.via:
            toward = (e.via[0], e.via[1])
        elif isinstance(other, list):
            toward = (other[0], other[1])
        else:
            oref = (other or "").partition(":")[0]
            toward = pos(oref) if oref in by and oref not in beams else (q[0], q[1] + 1000)
        vt = vals[ref]
        return port_pt(t.glyph, t.size, q, toward, bool(str(vt["text"]).strip()) + bool(str(vt["sub"]).strip()), line_half(e))

    def group_chain(gid: str | None, depth: int = 0) -> list[tuple[float, float, float]]:
        if not gid or depth > 6:
            return []
        g = by[gid]
        return group_chain(g.parent, depth + 1) + [(num(gid, "x"), num(gid, "y"), num(gid, "scale"))]

    def cut_away(e) -> bool:
        """On a pan (or below the cut on a chain) whose chain is cut: it fell with the pan and is gone."""
        ref, _, anchor = (e.on or "").partition(":")
        if ref in beams and anchor:
            side = "left" if anchor.startswith("left") else "right"
            below = anchor in ("left", "right") or e.dy > by[ref].cut_at
            return below and num(ref, f"cut_{side}") > 0.99
        return bool(e.on) and ref in by and cut_away(by[ref])  # `on` chains never loop (spec_errors)

    out: dict[str, Placed] = {}
    for order, e in enumerate(spec.elements):
        if e.kind == "group" or num(e.id, "show") < 0.5 or cut_away(e):
            continue
        v = vals[e.id]
        text, sub, label = str(v["text"]), str(v["sub"]), str(v["label"])
        words: list[Word] = []
        host: str | None = None
        shapes: list[Box] = []
        lines: list[tuple[list[tuple[float, float]], float]] = []
        extent: list[Box] = []
        content = True
        own_plate = None  # a stamp: (its plate, tilt, cx, cy, its word's unturned box)

        def word(role, t, px, x, y, font="caps", anchor="middle", key=None, backed=False, track=None, rot=None):
            if t and t.strip():
                b = text_box(x, y, t, px, font, anchor, track)
                if rot is not None:  # drawn turned about (rot[1], rot[2]): its box is the turned box's bounds
                    b = _rot_box(b, *rot)
                words.append(Word(role, t, px, bool(KEY.search(t)) if key is None else key, b, backed, font=font))
                extent.append(b)

        if e.kind == "beam":
            b = beams[e.id]
            x, y = b["pivot"]
            lines.append(([b["tipL"], b["tipR"]], 10))
            shapes.append((x - 50, y - 50, x + 50, y + 50))
            if e.base:
                by_ = y + 550
                shapes += [(x - 330, by_, x + 330, by_ + 72), (x - 22, y + 30, x + 22, by_), (x - 60, y - 156, x + 60, y - 100)]
            for side, tip in (("L", b["tipL"]), ("R", b["tipR"])):
                d = b["drop" + side]
                if d < 600:
                    ring = (tip[0], tip[1] + e.chain + d)
                    lines.append(([tip, ring], 7))
                    pan_y = tip[1] + e.hang + d
                    lines += [([ring, (tip[0] - e.pan_width + 8, pan_y)], 5), ([ring, (tip[0] + e.pan_width - 8, pan_y)], 5)]
                    shapes.append((tip[0] - e.pan_width - 12, pan_y - 4, tip[0] + e.pan_width + 12, pan_y + 42))
            extent += shapes + [(min(p[0] for ln, _ in lines for p in ln), min(p[1] for ln, _ in lines for p in ln),
                                 max(p[0] for ln, _ in lines for p in ln), max(p[1] for ln, _ in lines for p in ln))]
            word("label", label, TXT["beam_label"], x, y - 180)
        elif e.kind == "token":
            x, y = pos(e.id)
            s = e.size * float(v["scale"])
            if e.glyph == "gate":
                gw = e.w or 600
                g = (-gw / 2, -96, gw / 2, 4)
            elif e.glyph == "plate":
                pw = e.w or max(240, text_w(text, TXT["plate"], "caps", 0.08) + 56)
                g = (-pw / 2, -56, pw / 2, 2)
            else:
                g = GLYPH_BOX.get(e.glyph or "", (-20, -40, 20, 0))
            shapes.append((x + g[0] * s, y + g[1] * s, x + g[2] * s, y + g[3] * s))
            extent += shapes
            if e.swing and e.on:  # its string (SpineDiagram.tsx anchorOf): from the load above it, else its anchor
                ref, _, anchor = e.on.partition(":")
                if anchor:
                    above = hang_from(spec, e, lambda i: num(i, "show") > 0.5)
                    a = pos(above.id) if above else (x - e.dx, y - e.dy)
                else:
                    a = pos(ref) if ref in by else None
                    if a is not None and by[ref].kind == "gauge":  # from a dial's rim, toward the load (TSX anchorOf)
                        end = (x, y - GLYPH_H.get(e.glyph or "", 60) * s)
                        d = math.hypot(end[0] - a[0], end[1] - a[1]) or 1.0
                        r = 100 * by[ref].size
                        a = (a[0] + (end[0] - a[0]) * r / d, a[1] + (end[1] - a[1]) * r / d)
                if a is not None:
                    lines.append(([a, (x, y - GLYPH_H.get(e.glyph or "", 60) * s)], 2.0))
                    # a token's origin is its bottom edge: a string from it starts clear of its words
                    host = above.id if anchor and above else (ref if not anchor and ref in by and by[ref].kind == "token" else None)
            for role, t, px, ox, oy, font, backed, tr in _glyph_words(e.glyph, text, sub):
                px = glyph_fit_px(e.glyph, t, px, ox, font, tr, e.w)
                word(role, t, px * s, x + ox * s, y + oy * s, font, key=role == "text" and bool(KEY.search(t)), backed=backed, track=tr)
            f = e.font_size or TXT["token_label"]
            k = SPOT_NAME_SCALE if e.id in spot else 1.0  # a cut-in's lit name grows down from its top (TSX `grow`)
            word("label", label, f * s * k, x, y + (44 + 0.4 * f) * s + (k - 1) * f * s * 0.74, key=False)
            if probe_tags and tag_slot(e) and not label.strip() and not text.strip():
                tp = max(f * s, TAG_PX)
                word("tag", probe_tags.get(e.id, tag_name(e.id)) if isinstance(probe_tags, dict) else tag_name(e.id), tp * k, x,
                     y + (44 + 0.4 * f) * s + max(0.0, TAG_PX - f * s) * 0.74 + (k - 1) * tp * 0.74, key=False)
            if num(e.id, "fall") > 0.02:
                content = False
        elif e.kind == "container":
            x, y = pos(e.id)
            w, h = e.w or 230, e.h or 270
            shapes.append((x - w / 2 - 10, y - h, x + w / 2 + 10, y))
            extent += shapes
            word("label", label, e.font_size or TXT["container_label"], x, y + CONTAINER_LABEL_DY, key=False)
        elif e.kind in ("flow", "arrow"):
            content = False
            a, bpt = ref_pt(e.from_, e), ref_pt(e.to, e)
            via = tuple(e.via) if e.via else ((a[0] + bpt[0]) / 2, max(a[1], bpt[1]) + 30)
            pts = _quad(a, via, bpt)
            style = e.style or ("arrow" if e.kind == "arrow" else "pipe")
            wv = float(v["width"])
            half = {"pipe": (22 * wv + 14) / 2, "dots": 4, "arrow": max(4 * wv, 13 if e.glyph else 0)}.get(
                style, 40 * (e.size or 0.56) / 0.56 * 0.56)
            lines.append((pts, half))
            if style == "glyphs" and float(v["rate"]) >= 1.5:
                for ldy in (-62, 58)[: 1 if float(v["rate"]) < 2.5 else 2]:
                    lines.append((_quad(a, (via[0], via[1] + 0.6 * ldy), (bpt[0], bpt[1] + ldy)), half))
            extent.append(_union([(p[0], p[1], p[0], p[1]) for p in pts]))
            if label:
                mid = pts[len(pts) // 2]
                word("label", label, e.font_size or TXT["flow_label"], mid[0] + e.dx, mid[1] - 22 * wv - 26 + e.dy, key=False)
        elif e.kind == "counter":
            x, y = pos(e.id)
            size = (e.font_size or TXT["counter"]) * float(v["scale"])
            main = text or f"{e.prefix}{float(v['value']):,.{e.decimals}f}{e.suffix}"
            word("text", main, size, x, y, e.font if e.font != "caps" else "display", e.anchor)
            if e.change == "strike" and before is not None and before[e.id]["text"] != v["text"]:
                chain = [str(before[e.id]["text"]).split(" | ")[-1]] + str(v["text"]).split(" | ")
                if chain[-2] and float(before[e.id]["show"]) >= 0.5:  # struck: lifted by its size, at 0.6
                    word("old", chain[-2], size * 0.6, x, y - size, e.font if e.font != "caps" else "display", e.anchor, key=False)
            lp = max(TXT["counter_label"], size * 0.3)
            word("label", label, lp, x, y + size * 0.42 + 14, "caps", e.anchor, key=False)
            word("sub", sub, TXT["counter_sub"], x, y + size * 0.42 + 22 + lp, "caps", e.anchor, key=False)
        elif e.kind == "label":
            x, y = pos(e.id)
            word("text", text, (e.font_size or TXT["label"]) * float(v["scale"]), x, y, e.font, e.anchor)
        elif e.kind == "gauge":
            x, y = pos(e.id)
            r = 100 * e.size
            shapes.append((x - r - 4, y - r - 4, x + r + 4, y + r + 4))
            extent += shapes
            if label and label.strip():  # its name on a plate on the rim, out of the needle's sweep (TSX GAUGE_PLATE)
                lpx = TXT["gauge_label"] * e.size
                pw, ph = text_w(label, lpx, "caps", None) + lpx * GAUGE_PLATE[1], lpx * GAUGE_PLATE[0]
                shapes.append((x - pw / 2, y - r - ph / 2, x + pw / 2, y - r + ph / 2))  # its name (below) is in the extent
                word("label", label, lpx, x, y - r + 0.37 * lpx, key=False, backed=True)
            word("text", f"{e.prefix}{int(round(float(v['value'])))}{e.suffix}", TXT["gauge_value"] * e.size, x, y + r * 0.72,
                 "display", key=True, backed=True)
        elif e.kind == "stamp":
            x, y = pos(e.id)
            s = e.size
            up = text.upper()
            if e.style == "rect":
                w = stamp_width(up, e.w) * s
                th = STAMP_TILT["rect"]
                # the plate (stroke included), turned as drawn
                shapes.append(_rot_box((x - w / 2 - 3 * s, y - 39 * s, x + w / 2 + 3 * s, y + 39 * s), th, x, y))
                plate = (x - w / 2 + 8 * s, y - 30 * s, x + w / 2 - 8 * s, y + 30 * s)  # inside its border
                word("text", up, TXT["stamp_rect"] * s, x, y + 17 * s, "display", key=False, backed=True,
                     track=STAMP_TRACK["rect"], rot=(th, x, y))
                own_plate = (plate, th, x, y, text_box(x, y + 17 * s, up, TXT["stamp_rect"] * s, "display", "middle", STAMP_TRACK["rect"]))
            else:
                r = 90 * s
                shapes.append((x - r, y - r, x + r, y + r))
                px = stamp_round_px(up)
                word("text", up, px * s, x, y + 13 * s, "display", key=False, backed=True, track=STAMP_TRACK["round"],
                     rot=(STAMP_TILT["round"], x, y))
                ring = 68 * s  # the inner ring's radius
                own_plate = ((x - ring, y - ring, x + ring, y + ring), 0.0, x, y,
                             text_box(x, y + 13 * s, up, px * s, "display", "middle", STAMP_TRACK["round"]))
                word("sub", sub, TXT["stamp_sub"] * s, x, y + 126 * s, key=False)
            extent += shapes
        chain = group_chain(e.parent)
        gs = math.prod(c[2] for c in chain) if chain else 1.0

        def wb(box: Box) -> Box:
            x0, y0, x1, y1 = box
            for gx, gy, g in reversed(chain):  # innermost group first
                x0, y0, x1, y1 = gx + g * x0, gy + g * y0, gx + g * x1, gy + g * y1
            return (x0, y0, x1, y1)

        def wp(p: tuple[float, float]) -> tuple[float, float]:
            return wb((p[0], p[1], p[0], p[1]))[:2]

        if e.kind == "token" and shapes:  # a word wider than the glyph it is printed on runs off it (and is not backed)
            own = _union(shapes)
            tol = 4 * e.size
            for w in words:
                if w.backed and (w.box[0] < own[0] - tol or w.box[2] > own[2] + tol):
                    w.backed, w.spill = False, True
        if own_plate is not None:  # a stamp's word must lie inside its plate (else it runs onto what is under it)
            pl, _, _, _, tb = own_plate
            for w in words:
                if w.role == "text" and (tb[0] < pl[0] - 1 or tb[2] > pl[2] + 1 or tb[1] < pl[1] - 1 or tb[3] > pl[3] + 1):
                    w.backed, w.spill = False, True
        local = _union(extent) or (0, 0, 0, 0)
        if num(e.id, "fall") > 0.02 and (local[1] > 1480 or local[3] < -400):  # fallen: gone from the picture
            content = False
        for w in words:
            w.box = wb(w.box)
        out[e.id] = Placed(e.id, e.kind, wb(local), gs, words, muted=gs < GROUP_TEXT_MIN,
                           faint=float(v["strength"]) < 0.4, content=content, crop_ok=e.crop_ok, order=order,
                           shapes=[wb(b) for b in shapes], lines=[([wp(p) for p in ln], h * gs) for ln, h in lines],
                           covers=list(e.covers), at=wp(pos(e.id)) if e.kind == "token" else None, host=host)
    if probe_tags:  # a part inside a tank has no name slot: its name would cross the tank's walls (SpineDiagram `inTank`)
        tanks = [p.shapes[0] for p in out.values() if p.kind == "container" and p.shapes]
        for p in out.values():
            if any(w.role == "tag" for w in p.words) and p.at is not None:
                o = p.at
                if any(t[0] <= o[0] <= t[2] and t[1] <= o[1] <= t[3] for t in tanks):
                    p.words = [w for w in p.words if w.role != "tag"]
    for p in out.values():  # an overlay on stage hides the words of what it covers, but a part keeps its name below
        for c in p.covers:  # it (the stamp lies on the glyph: salad_back's HAUPT lost its name under SUSPENDED)
            if c in out and not out[c].covered:
                q = out[c]
                q.covered = True
                if q.kind in ("token", "container") and not q.muted:
                    names = [w for w in q.words if w.role in ("label", "tag")]  # a spotlight's name tag too (S6
                    # banks: lit under DEFERRED, it must still say who it is)
                    if names:
                        q.words, q.covered = names, False
                        q.hushed = True
    return out


def spotlight_tag_fits(spec, state: str, eid: str, text: str | None = None) -> bool:
    """Whether a spotlight may print a name tag for `eid` in `state` (the planner's spine spotlight, props.tags): the
    renderer prints it only for a bare token with a label slot (tag_slot: not a self-evident glyph, not a pan load,
    not inside a tank), at >= TAG_PX, in the slot under the glyph; here it must also clear every other part's words,
    shapes and lines by MIN_GAP_PX on the state's resting camera. `spec` is a DiagramSpec or its dict; `text` the
    tag's words (default: the id, upper-cased). When it does not fit, light the actor without a tag."""
    from .diagram import DiagramSpec
    if isinstance(spec, dict):
        spec = DiagramSpec.model_validate(spec)
    spec = _compiled(spec)
    st = next((x for x in spec.states if x.name == state), None)
    e = spec.element(eid)
    if st is None or e is None or not tag_slot(e):
        return False
    words = (text or tag_name(eid)).upper()[:18]
    placed = layout(spec, state, probe_tags={eid: words})
    me = placed.get(eid)
    tag = next((w for w in (me.words if me else []) if w.role == "tag"), None)
    if tag is None:
        return False  # it has its own name already, or sits in a tank: nothing is printed
    _, f = camera_of(spec, st)
    z = f[2]
    wbox = to_screen(tag.box, f)
    if wbox[0] < DRAW[0] or wbox[2] > DRAW[2] or wbox[1] < DRAW[1] or wbox[3] > DRAW[3]:
        return False
    for b in placed.values():
        if b.id == eid or b.faint or eid in b.covers:
            continue
        if any(_gap_box(wbox, to_screen(ow.box, f)) < MIN_GAP_PX for ow in (b.words if not b.covered and not b.muted else [])
               if ow.role != "tag"):
            return False
        if any(_gap_box(wbox, to_screen(sh, f)) < MIN_GAP_PX for sh in b.shapes):
            return False
        for pts, half in b.lines:
            if _gap_line(wbox, [to_screen((x, y, x, y), f)[:2] for x, y in pts], half * z) < MIN_GAP_PX:
                return False
    return True


# ---------------------------------------------------------------- the camera

def to_screen(box: Box, focus: list[float]) -> Box:
    fx, fy, z = focus
    return ((box[0] - fx) * z + 960, (box[1] - fy) * z + 540, (box[2] - fx) * z + 960, (box[3] - fy) * z + 540)


def fit_box(box: Box, area: Box = SAFE, zoom: tuple[float, float] = FIT_ZOOM) -> list[float]:
    """The camera [x, y, zoom] that fits `box` (world) into `area` (screen)."""
    w, h = max(1.0, box[2] - box[0]), max(1.0, box[3] - box[1])
    z = min((area[2] - area[0]) / w, (area[3] - area[1]) / h)
    z = max(zoom[0], min(zoom[1], z))
    # centre the box on the area's centre
    acx, acy = (area[0] + area[2]) / 2, (area[1] + area[3]) / 2
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    return [round(cx - (acx - 960) / z, 1), round(cy - (acy - 540) / z, 1), round(z, 3)]


def content_box(placed: dict[str, Placed], ids: set[str] | None = None) -> Box | None:
    return _union([p.box for p in placed.values() if p.content and (ids is None or p.id in ids)])


def _cut(b: Box, pad: float = 2) -> bool:
    """Partly outside the frame (wholly outside is simply not in the picture)."""
    inside = b[0] >= -pad and b[1] >= -pad and b[2] <= 1920 + pad and b[3] <= 1080 + pad
    outside = b[2] < 0 or b[0] > 1920 or b[3] < 0 or b[1] > 1080
    return not inside and not outside


def _worded(p: Placed) -> bool:
    return bool(p.words) and not p.muted and not p.faint and not p.covered


def _intrudes(p: Placed, f: list[float]) -> bool:
    """At camera `f`, a part (its words, or a solid part's icon) is cut by the frame, or lies under the captions or the
    chapter tag, or is orphaned (_orphaned: its name in frame without its icon, a line with no end in frame): a
    close-up must take it in, or leave it wholly out (salad_back u013: a punch-in on Haupt cut the
    exchange's seal at the top of the frame and put the customers' seat under the caption)."""
    if p.faint:
        return False
    boxes = [w.box for w in p.words] if _worded(p) else []
    if p.kind in SOLID + ("stamp", "beam") and p.content:  # a scale's beam assembly is never cropped either
        boxes += p.shapes
    for b in (to_screen(x, f) for x in boxes):
        if b[2] < 0 or b[0] > 1920 or b[3] < 0 or b[1] > 1080:
            continue
        if _cut(b) or _band_of(b):
            return True
    return _orphaned(p, f)


def _seen(b: Box, pad: float = 0) -> bool:
    return not (b[2] < -pad or b[0] > 1920 + pad or b[3] < -pad or b[1] > 1080 + pad)


def _orphaned(p: Placed, f: list[float]) -> bool:
    """At camera `f`, a part's name is in frame but its icon is not wholly in it (salad_back el_customers_s3: Haupt's
    brick out of the top, 'HAUPT' left over the customers' seat, which then read 'HAUPT / CUSTOMERS'); or a line shows a
    stretch with neither end in frame (a fragment from nowhere to nowhere)."""
    if p.faint:
        return False
    if _worded(p) and p.shapes and any(_seen(to_screen(w.box, f)) for w in p.words):
        if any(not _inside_frame(to_screen(sh, f)) for sh in p.shapes):
            return True
    for pts, _half in p.lines:
        sp = [to_screen((x, y, x, y), f)[:2] for x, y in pts]
        ends_in = [0 <= x <= 1920 and 0 <= y <= 1080 for x, y in (sp[0], sp[-1])] if sp else []
        if sp and not any(ends_in) and any(0 <= x <= 1920 and 0 <= y <= 1080 for x, y in sp):
            return True
    return False


def _inside_frame(b: Box, pad: float = 2) -> bool:
    return b[0] >= -pad and b[1] >= -pad and b[2] <= 1920 + pad and b[3] <= 1080 + pad


def camera_intruders(placed: dict[str, Placed], f: list[float], skip: set[str] | frozenset = frozenset()) -> list[str]:
    """The parts that camera `f` cuts at the frame edge or puts under the captions or the chapter tag (_intrudes)."""
    return [p.id for p in placed.values() if p.id not in skip and not p.crop_ok and _intrudes(p, f)]


def auto_focus(placed: dict[str, Placed], on: list[str], margin: float = 80, zoom_max: float = 2.2) -> list[float]:
    """A close-up on `on`: their boxes plus a margin, widened until nothing is cut by the frame or sits under the
    captions or the chapter tag (_intrudes)."""
    ids = {i for i in on if i in placed}
    for _ in range(8):
        box = _union([placed[i].box for i in ids])
        if box is None:
            return [960, 540, 1]
        box = (box[0] - margin, box[1] - margin, box[2] + margin, box[3] + margin)
        f = fit_box(box, (0, DRAW[1], 1920, DRAW[3]), (0.5, zoom_max))  # pulls back when what it must hold is tall
        cut = set(camera_intruders(placed, f, ids))
        if not cut:
            return f
        ids |= cut
    return f


def compile_spec(spec):
    """The spec as the renderer gets it: every focus a number triple. With `fit`, each wide state (no focus, or
    'all') gets a camera that fits its drawing to the safe area (a state reuses the last one when they barely differ,
    so the camera only moves when the drawing does); a focus written {"on": [...]} is computed at the first state that
    uses it."""
    from .diagram import DiagramSpec
    raw = spec.model_dump(by_alias=True, exclude_none=True)

    def targets(on: list[str]) -> list[str]:  # a beam anchor means what sits there (else the beam)
        out = []
        for r in on:
            if ":" in r:
                b, a = r.split(":", 1)
                here = [e.id for e in spec.elements if e.on == r or (a in ("left", "right") and e.on == f"{b}:{a}_chain")]
                out += here or [b]
            else:
                out.append(r)
        return out
    foci: dict[str, list[float]] = {k: v for k, v in raw.get("foci", {}).items() if isinstance(v, list)}
    autos = {k: v for k, v in raw.get("foci", {}).items() if isinstance(v, dict)}
    last: list[float] | None = None
    last_name = None
    for i, s in enumerate(spec.states):
        placed = None
        if s.focus in autos:
            if s.focus not in foci:
                placed = layout(spec, s.name)
                a = autos[s.focus]
                foci[s.focus] = auto_focus(placed, targets(a["on"]), a.get("margin", 80), a.get("zoom_max", 2.2))
            continue
        if spec.fit and (s.focus is None or s.focus == "all") and "all" not in raw.get("foci", {}):
            placed = placed or layout(spec, s.name)
            box = content_box(placed)
            f = rest_camera(placed, box, state_lit(spec, s.name)) if box else [960, 540, 1]
            sb = to_screen(box, last) if box and last else None  # reused only while the last camera still holds it
            held = sb is not None and sb[0] >= DRAW[0] - 4 and sb[1] >= DRAW[1] - 4 and sb[2] <= DRAW[2] + 4 and sb[3] <= DRAW[3]
            if held and abs(f[2] / last[2] - 1) < 0.06 and abs(f[0] - last[0]) * f[2] < 40 and abs(f[1] - last[1]) * f[2] < 40:
                name = last_name
            else:
                name, last = f"fit_{s.name.lower()}", f
                foci[name] = f
            last_name = name
            raw["states"][i]["focus"] = name
    for k, a in autos.items():  # a focus only a scene names: computed in the first state that shows all its targets
        if k not in foci:
            on = targets(a["on"])
            placed = next((pl for pl in (layout(spec, st.name) for st in spec.states) if all(i in pl for i in on)),
                          layout(spec, spec.states[-1].name))
            foci[k] = auto_focus(placed, on, a.get("margin", 80), a.get("zoom_max", 2.2))
    raw["foci"] = foci
    raw["fit"] = False
    return DiagramSpec.model_validate(raw)


SPOT_PUSH = (1.5, 1.45, 1.4)  # a spotlight's cut-in past the resting camera: the largest that holds. Never less: it
#   opens SPOT_FROM into its push, and a cut from the resting camera to under ~1.3x (or back out) is a jump cut
#   (cut_qc join_jump; ep02 u047 > u048 at 1.12x, u075 > u076 at 0.80x). With none, the light plays on the rest.
SPOT_NAME_SCALE = 1.3  # the lit actor's name on a cut-in (SpineDiagram.tsx SPOT_NAME)
RELEASE_S = 0.3  # a spotlight on the wide view gives its grown names back over its shot's last 0.3s (TSX RELEASE_S)
DROP_PX, DROP_EDGE = 380.0, 24.0  # a dropped part falls from at most this far above, its top never past this inside the frame (TSX)
SPOT_EDGE_PX = 24  # on a cut-in, the lit actors (and what sits on them) keep this far inside the frame's edges
SPOT_WORD_EDGE_PX = 16  # a dimmed word left on a cut-in keeps this far inside the frame, else it fades (u072: "$1M+")
SPOT_FROM = 0.8  # the cut-in opens this far into its push and drifts the rest of the way over the beat (TSX SPOT_FROM)
SPOT_DIM = 0.35  # a dimmed part's art is mixed this far from the ground toward its ink (TSX SPOT_DIM)
WORD_CONTRAST = 4.5  # ... but its words never read below this against the ground (TSX WORD_CONTRAST)
DIM_INK = 0.55  # the secondary words' ink: cream this far over the ground (TSX DIM_INK; 0.5 read 4.4:1)


def _mix(a: str, b: str, t: float) -> str:
    """tokens.ts mix: `a` toward `b` by t, rounded per channel."""
    pa = [int(a[1 + i * 2:3 + i * 2], 16) for i in range(3)]
    pb = [int(b[1 + i * 2:3 + i * 2], 16) for i in range(3)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(pa, pb, strict=False))


def dim_word_factor(ink: str, ground: str, d: float = 1.0) -> float:
    """How far a dimmed word's colour sits from the ground toward its ink (SpineDiagram.tsx liftTo): the art's
    1 - (1 - SPOT_DIM) * d, lifted to the least mix that still reads at WORD_CONTRAST against the ground."""
    from .stage import contrast
    k = 1 - (1 - SPOT_DIM) * d
    if contrast(_mix(ground, ink, k), ground) >= WORD_CONTRAST:
        return k
    lo, hi = k, 1.0
    for _ in range(12):
        m = (lo + hi) / 2
        lo, hi = (lo, m) if contrast(_mix(ground, ink, m), ground) >= WORD_CONTRAST else (m, hi)
    return hi


def dim_word(ink: str, ground: str, d: float = 1.0) -> str:
    """A dimmed word's colour as drawn (#rrggbb)."""
    return _mix(ground, ink, dim_word_factor(ink, ground, d))


def spot_key(ids, state: str, grow: bool = True) -> str:
    """The focus a spotlight on `ids` in `state` cuts in to (SpineDiagram.tsx spotKey): ids sorted, joined by '+';
    `spot_` when the lit names grow SPOT_NAME_SCALE on it, `spotn_` when they keep their size (no room to grow). A
    cut-in that fades parts carries them after the key: `|out=a,b` (gone whole), `|hush=c` (its words gone)."""
    return ("spot_" if grow else "spotn_") + "+".join(sorted(ids)) + "_" + state.lower()


def spot_parse(name: str) -> tuple[str, list[str], list[str]]:
    """A spot focus name -> (its spot_key, the parts faded whole, the parts whose words fade)."""
    key, *rest = name.split("|")
    lists = {k: [x for x in v.split(",") if x] for k, _, v in (r.partition("=") for r in rest)}
    return key, lists.get("out", []), lists.get("hush", [])


def _names_clear(placed: dict[str, Placed], ids, z: float) -> bool:
    """The lit actors' (enlarged) names keep MIN_GAP_PX on screen at zoom `z` from every other part's words, icons and
    lines (what sits on or covers the actor aside)."""
    for i in ids:
        names = [w.box for w in placed[i].words if w.role in ("label", "tag")]
        for q in placed.values():
            if q.id in ids or q.faint or i in q.covers:
                continue
            boxes = [w.box for w in q.words if not (q.covered or q.muted) and w.role != "tag"] + q.shapes
            for nb in names:
                if any(_gap_box(nb, b) * z < MIN_GAP_PX for b in boxes):
                    return False
                if any(_gap_line(nb, pts, half) * z < MIN_GAP_PX for pts, half in q.lines):
                    return False
    return True


def spot_framed(spec, ids) -> set[str]:
    """What a spotlight's camera keeps whole in the frame: what it keeps lit (spot_kept) and what hangs with a lit part
    on the same chain (ep02: the latch's lock, cut by the frame's top over the lit ¶12)."""
    out = spot_kept(spec, ids)
    ons = {spec.element(i).on for i in ids if spec.element(i) is not None and (spec.element(i).on or "").endswith("_chain")}
    return out | {e.id for e in spec.elements if e.on in ons}


def spot_kept(spec, ids) -> set[str]:
    """What a spotlight keeps in the light (SpineDiagram.tsx onLit): the lit actors, what sits on them (`on`, through
    any chain) and what covers them."""
    by = {e.id: e for e in spec.elements}
    ids = set(ids)

    def on_lit(e, depth=0) -> bool:
        if e.id in ids or ids & set(e.covers):
            return True
        ref = (e.on or "").split(":")[0]
        return depth < 12 and ref in by and on_lit(by[ref], depth + 1)
    return {e.id for e in spec.elements if on_lit(e)}


SPOT_TIE_PX = 30.0  # world px: a line whose end lies this near a faded part's shape is tied to it


def spot_orphans(spec, placed: dict[str, Placed], out, kept=()) -> set[str]:
    """What a cut-in must fade with the parts it fades whole (`out`), never a kept one: what sits on them (`on`, any
    chain), what covers them, and a line with an end tied to one. Left on screen they float on nothing (salad u058: the
    FRIDAYS stamp stayed where the Bayonne tank had faded, the cash line ran to a faded Allied)."""
    gone, kept = set(out), set(kept)
    ties = caption_ties(spec)
    grew = True
    while grew:
        grew = False
        for e in spec.elements:
            if e.id in gone or e.id in kept or e.id not in placed:
                continue
            p = placed[e.id]
            tied = (e.on or "").split(":")[0] in gone or bool(gone & set(e.covers))
            g = ties.get(e.id)  # a caption whose group has faded whole
            tied = tied or (g is not None and (g in gone or not (_members(spec, g) - {g} - gone) & placed.keys()))
            if not tied and p.kind in ("flow", "arrow") and p.lines:
                pts, t = p.lines[0][0], SPOT_TIE_PX
                tied = any(sh[0] - t <= x <= sh[2] + t and sh[1] - t <= y <= sh[3] + t
                           for g in gone if g in placed for sh in placed[g].shapes for x, y in (pts[0], pts[-1]))
            if tied:
                gone.add(e.id)
                grew = True
    return gone - set(out)


def spot_plate_issues(spec) -> list["Issue"]:
    """Each cut-in focus that puts a dimmed part's shapes under the caption plate (plate_straddlers), its faded parts
    aside: a pill across the lines of a part reads as clutter (forever_scale u083: the base truss under 'said')."""
    errs = []
    names = {x.name.lower(): x.name for x in spec.states}
    for name, f in (spec.foci or {}).items():
        key, out, _ = spot_parse(name)
        if not key.startswith("spot") or not isinstance(f, list):
            continue
        state = names.get(key.rsplit("_", 1)[-1])
        if state is None:
            continue
        bad = plate_straddlers(layout(spec, state), f, out)
        if bad:
            errs.append(Issue("plate", state, bad[0], name, zoom=f[2], msg=(
                f"{state} {bad[0]}: the cut-in '{name.split('|')[0]}' puts its shapes under the caption plate; keep them "
                f"whole above it or crop them off the frame's bottom (recompute the spotlight foci)")))
    return errs


GREY_INK = "#626a75"  # a closed part's grey (TSX GREY)
LIT_CONTRAST = 3.0    # the lit part reads at least this against the ground


def state_inks(spec, state: str) -> dict[str, tuple[str, str]]:
    """Each on-stage part's ink at rest in `state` as SpineDiagram.tsx inkOf draws it, with its role: 'lit' (the
    state's accent, or a part lit toward it), 'dim' (greyed), or 'plain'."""
    from .diagram import resolve
    from .stage import STAGE_ACCENT, STAGE_SECONDARY
    st = next(x for x in spec.states if x.name == state)
    out = {}
    for i, v in resolve(spec, state).items():
        if not v["show"]:
            continue
        g, lit = float(v["grey"]), float(v["lit"])
        if st.accent == i and g < 0.5:
            out[i] = (STAGE_ACCENT, "lit")
            continue
        base = _mix(STAGE_SECONDARY, GREY_INK, 0.7 * g)
        if lit > 0:
            out[i] = (_mix(base, STAGE_ACCENT, lit), "lit" if lit >= 0.5 else "plain")
        else:
            out[i] = (base, "dim" if g > 0 else "plain")
    return out


def lit_issues(spec) -> list["Issue"]:
    """The lit part leads: it reads LIT_CONTRAST against the ground, and every greyed part on stage with it stays darker
    than it (ep02 u094: the orange UPHELD over a greyed scale, 6.8:1 against 6.0:1)."""
    from .stage import STAGE_BASE, _lum, contrast
    errs = []
    for st in spec.states:
        inks = state_inks(spec, st.name)
        lit = {i: c for i, (c, r) in inks.items() if r == "lit"}
        for i, c in lit.items():
            if contrast(c, STAGE_BASE) < LIT_CONTRAST:
                errs.append(Issue("lit", st.name, i, msg=(
                    f"{st.name} {i}: lit, it reads {contrast(c, STAGE_BASE):.1f}:1 against the ground (needs "
                    f"{LIT_CONTRAST:g}:1); light it fully or drop its grey")))
            for j, (d, r) in inks.items():
                if r == "dim" and _lum(d) >= _lum(c):
                    errs.append(Issue("lit", st.name, j, i, msg=(
                        f"{st.name} {j}: greyed, it is as bright as {i}, the lit part ({contrast(d, STAGE_BASE):.1f}:1 "
                        f"against {contrast(c, STAGE_BASE):.1f}:1); grey it further or light {i}")))
    return errs


def spot_grow(name: str) -> tuple[float, float, float] | None:
    """A spot focus name's `|grow=scale,x,y`, or None."""
    g = next((r[5:] for r in name.split("|")[1:] if r.startswith("grow=")), None)
    return tuple(float(v) for v in g.split(",")) if g else None  # type: ignore[return-value]


def weak_spot_issues(spec) -> list["Issue"]:
    """Each spotlight focus whose lit actor, grown as the focus says, is still too small on screen to be the shot's
    subject (spot_weak): a light on a 132px latch in an 85% grey wide view shows the viewer nowhere to look."""
    errs = []
    names = {x.name.lower(): x.name for x in spec.states}
    for name, f in (spec.foci or {}).items():
        key = spot_parse(name)[0]
        if not key.startswith("spot") or not isinstance(f, list):
            continue
        state = names.get(key.rsplit("_", 1)[-1])
        if state is None:
            continue
        ids = tuple(key.split("_", 1)[1].rsplit("_", 1)[0].split("+"))
        placed = layout(spec, state, spot=ids if key.startswith("spot_") else ())
        if any(i not in placed for i in ids):
            continue
        placed = grown_layout(spec, placed, ids, spot_grow(name))
        if spot_weak(placed, ids, f):
            u = _lit_screen(placed, ids, f)
            errs.append(Issue("weak_spot", state, ids[0], name, zoom=f[2], msg=(
                f"{state} {'+'.join(ids)}: lit on '{key}', it is {u[2] - u[0]:.0f}x{u[3] - u[1]:.0f}px on screen (needs "
                f"{WEAK_SHARE:.1%} of the frame or {WEAK_SIDE_PX:.0f}px long) and does not read as the subject; push "
                f"in, grow it (recompute the spotlight foci), or give it room to grow")))
    return errs


def _framed_cut(placed: dict[str, Placed], ids, f) -> list[str]:
    return [i for i in ids if i in placed and not placed[i].faint
            and any(not _inside_frame(to_screen(b, f), 2) for b in placed[i].shapes + [w.box for w in placed[i].words])]


def lit_cut_issues(spec) -> list["Issue"]:
    """A lit part is never cropped by the frame, nor what hangs with it (only the dimmed rest may crop): on each
    spotlight focus, and on each state's resting camera for its accent and the parts it lights (ep02 u094: the lit
    ¶12 and its lock cut by the frame's top)."""
    from .diagram import resolve
    errs = []
    names = {x.name.lower(): x.name for x in spec.states}
    for name, f in (spec.foci or {}).items():
        key = spot_parse(name)[0]
        if not key.startswith("spot") or not isinstance(f, list):
            continue
        state = names.get(key.rsplit("_", 1)[-1])
        if state is None:
            continue
        ids = tuple(key.split("_", 1)[1].rsplit("_", 1)[0].split("+"))
        placed = grown_layout(spec, layout(spec, state, spot=ids if key.startswith("spot_") else ()), ids, spot_grow(name))
        for i in _framed_cut(placed, spot_framed(spec, ids), f):
            errs.append(Issue("lit_cut", state, i, name, zoom=f[2], msg=(
                f"{state} {i}: the frame cuts it on the spotlight '{key}', which lights it or what it hangs with; a lit "
                f"part stays whole (recompute the spotlight foci)")))
    for st in spec.states:
        _, f = camera_of(spec, st)
        vals = resolve(spec, st.name)
        lit = [i for i, v in vals.items() if v["show"] and (i == st.accent or float(v["lit"]) >= 0.5)]
        placed = layout(spec, st.name)
        for i in _framed_cut(placed, spot_framed(spec, lit), f):
            errs.append(Issue("lit_cut", st.name, i, zoom=f[2], msg=(
                f"{st.name} {i}: lit (or hung with what is lit) and cut by the frame on the resting camera; bring it "
                f"into the picture")))
    return errs


def spot_reads(spec, state: str, actor: str, focus: str | None = None) -> bool:
    """Whether lighting `actor` in `state` makes it the shot's subject: on the spotlight the renderer takes on the
    resting camera (its cut-in or wide hold, grown when weak), or on `focus` when the shot holds another camera, the
    actor and what hangs with it are whole in the frame and it is not a weak spot (WEAK_SHARE / WEAK_SIDE_PX). A
    relight should only offer actors for which this is true (ep02: a 20px chip on the miniature lit to a glow)."""
    from .diagram import DiagramSpec
    cs = _compiled(spec if isinstance(spec, DiagramSpec) else DiagramSpec.model_validate(spec))
    st = next((x for x in cs.states if x.name == state), None)
    if st is None or cs.element(actor) is None:
        return False
    rest_name, rest = camera_of(cs, st)
    ids = (actor,)
    grow = None
    if focus is None or focus == rest_name:
        spots = spot_foci(cs, state, [ids])
        name, f = next(iter(spots.items()), (None, rest))
        key = spot_parse(name)[0] if name else ""
        placed = layout(cs, state, spot=ids if key.startswith("spot_") else ())
        grow = spot_grow(name) if name else None
    else:
        f = cs.foci.get(focus)
        if not isinstance(f, list):
            return False
        placed = layout(cs, state)
    if actor not in placed or placed[actor].faint or not placed[actor].content:
        return False
    placed = grown_layout(cs, placed, ids, grow)
    return not _framed_cut(placed, spot_framed(cs, ids), f) and not spot_weak(placed, ids, f)


LABEL_TIE_CAPS = 2.0  # a caption stays this many of its cap heights (screen) from the group it names


def caption_ties(spec) -> dict[str, str]:
    """The group each caption names: its `of` (diagram_story fills it for titles and captions). A spec without one (a
    miniature's caption lives outside it, so nothing else ties them) is read from the stage window: a label in no group
    and on nothing that enters and exits with exactly one group, which no other such label does (a twin's two titles
    name no one)."""
    by = {e.id: e for e in spec.elements}
    out = {e.id: e.of for e in spec.elements if e.kind == "label" and e.of and by.get(e.of) is not None
           and by[e.of].kind == "group"}  # said in the spec (`of`): first
    free = [e for e in spec.elements if e.kind == "label" and not e.parent and not e.on and e.enter and not e.of]
    groups = [e for e in spec.elements if e.kind == "group" and e.enter and e.id not in out.values()]
    for lb in free:
        gs = [g for g in groups if (g.enter, g.exit) == (lb.enter, lb.exit)]
        rivals = [x for x in free if (x.enter, x.exit) == (lb.enter, lb.exit)]
        if len(gs) == 1 and len(rivals) == 1:
            out[lb.id] = gs[0].id
    return out


def _group_extent(spec, placed: dict[str, Placed], gid: str) -> Box | None:
    return _union([placed[i].box for i in _members(spec, gid) if i in placed and i != gid and not placed[i].faint
                   and placed[i].kind != "group"])


def loose_issues(spec) -> list["Issue"]:
    """A caption apart from what it names floats on nothing (ep02 u094: 'VROOM · CUT 2008', pushed off the main
    scale's chain, sat 88px under the miniature and read as a label for empty space): in every state both are on
    stage it keeps within LABEL_TIE_CAPS of its cap height of the group. The solver carries the group along."""
    spec = _compiled(spec)
    ties = caption_ties(spec)
    found: dict[str, Issue] = {}
    if not ties:
        return []
    for st in spec.states:
        _, f = camera_of(spec, st)
        placed = layout(spec, st.name)
        for lid, gid in ties.items():
            lp = placed.get(lid)
            gb = _group_extent(spec, placed, gid) if lp is not None and not lp.faint and not lp.muted else None
            if gb is None or not lp.words:
                continue
            a, b = to_screen(lp.box, f), to_screen(gb, f)
            w = lp.words[0]
            cap = w.px * lp.gscale * f[2] * CAP_H.get(w.font, 0.7)
            dx = max(b[0] - a[2], a[0] - b[2], 0.0)
            dy = max(b[1] - a[3], a[1] - b[3], 0.0)
            tie = LABEL_TIE_CAPS * cap
            if max(dx, dy) <= tie:
                continue
            # the group's smallest move that brings it within reach (the solver moves the group: the caption moved
            # for a reason)
            mx = 0.0 if dx <= tie else (dx - tie + 2) * (1 if a[0] > b[2] else -1)
            my = 0.0 if dy <= tie else (dy - tie + 2) * (1 if a[1] > b[3] else -1)
            found.setdefault(lid, Issue("loose", st.name, lid, gid, push=(mx, my), zoom=f[2], msg=(
                f"{st.name} {lid}: '{w.text}' sits {max(dx, dy):.0f}px from {gid}, the group it names (keep within "
                f"{tie:.0f}px, {LABEL_TIE_CAPS:g} cap heights); a caption apart from its part floats on nothing: move "
                f"{gid} to it, or the caption back")))
    return list(found.values())


def spot_orphan_issues(spec) -> list["Issue"]:
    """Each cut-in focus (`|out=` on its name) that fades a part but leaves what hangs on it (spot_orphans)."""
    errs = []
    names = {x.name.lower(): x.name for x in spec.states}
    for name in spec.foci or {}:
        key, out, _ = spot_parse(name)
        if not out or not key.startswith("spot"):
            continue
        state = names.get(key.rsplit("_", 1)[-1])
        if state is None:
            continue
        ids = key.split("_", 1)[1].rsplit("_", 1)[0].split("+")
        placed = layout(spec, state)
        for o in sorted(spot_orphans(spec, placed, out, spot_kept(spec, ids))):
            errs.append(Issue("orphan", state, o, name, msg=(
                f"{state} {o}: the cut-in '{name.split('|')[0]}' fades what it hangs on ({', '.join(out)}) but leaves "
                f"it floating; fade it too (recompute the spotlight foci)")))
    return errs


CAPTION_SHADOW_PX = 22.0  # the caption plate's shadow (Captions.tsx: 0 6px 28px) darkens ~22px above its box


def _whole_in(b: Box, pad: float) -> bool:
    """Whole, `pad` inside the frame, clear of the chapter tag, and BAND_GAP_PX above the caption as it is seen: its
    plate plus the shadow over it (salad u117: a lit CUSTOMERS grown on a cut-in sat 30px over the plate's box but
    ~10px over its shadow)."""
    cap = BANDS["caption"]
    over_cap = b[2] > cap[0] and b[0] < cap[2] and b[3] > cap[1] - CAPTION_SHADOW_PX - BAND_GAP_PX
    return b[0] >= pad and b[1] >= pad and b[2] <= 1920 - pad and b[3] <= DRAW[3] + 1 and not _band_of(b) and not over_cap


PLATE_BOTTOM = 1080.0 - 96  # the caption plate's bottom edge on screen (its top: BANDS["caption"][1])


def _under_plate(b: Box) -> bool:
    """A dimmed shape the caption plate (or its shadow) would sit on: in the band's width, its bottom past the shadow's
    top, its top still in the frame (forever_scale u083/u094: the scale's base truss ran under the pill)."""
    cap = BANDS["caption"]
    return b[2] > cap[0] and b[0] < cap[2] and b[3] > cap[1] - CAPTION_SHADOW_PX and b[1] < PLATE_BOTTOM


def plate_straddlers(placed: dict[str, Placed], f: list[float], skip=()) -> list[str]:
    """The parts (shapes, not words: the band rule has those) that a camera puts under the caption plate. A cut-in keeps
    a dimmed part's shapes whole above the plate or crops them off the frame's bottom past the plate, never with the pill across them."""
    return [p.id for p in placed.values() if p.id not in skip and not p.faint and p.content and p.kind != "stamp"
            and any(_under_plate(to_screen(b, f)) for b in p.shapes)]


def _spot_fades(placed: dict[str, Placed], kept: set[str], cams) -> tuple[set[str], set[str]] | None:
    """Over the cut-in's cameras: None when a kept part (a lit actor, what sits on it) is not whole and SPOT_EDGE_PX
    inside the frame; else (parts faded whole, parts whose words fade). A dimmed part's icon and lines may crop at the
    frame, but its words are never cut: a word cut by the frame, under a band, or left in frame while its icon is cut
    fades, and the icon with it when the icon is cut too (salad_back: no "EIPTS", no "$USPENDED")."""
    out: set[str] = set()
    hush: set[str] = set()
    for p in placed.values():
        if p.faint:
            continue
        words = [w.box for w in p.words] if _worded(p) else []
        for f in cams:
            sw = [to_screen(b, f) for b in words]
            ss = [to_screen(b, f) for b in p.shapes] if p.content else []
            if p.id in kept:
                if any(not _whole_in(b, SPOT_EDGE_PX) for b in sw + ss):
                    return None
                continue
            seen = [b for b in sw if _seen(b)]
            icon_cut = any(_cut(b) or (_seen(b) and _band_of(b)) for b in ss)
            if any(_cut(b) or _band_of(b) or not _inside_frame(b, -SPOT_WORD_EDGE_PX) for b in seen) or (seen and any(not _inside_frame(b) for b in ss)):
                (out if icon_cut or not (p.shapes or p.lines) else hush).add(p.id)  # a line keeps its stroke
    hush -= out
    return out, hush


SPOT_OUT_MAX = 0.4      # a cut-in fades whole at most this share of the drawing's other parts
DIM_CROP_SHARE = 0.10   # on a cut-in, the dimmed shapes the frame crops cover at most this share of the frame ...
DIM_CROP_LIT = 4.0      # ... or this many times the lit actors' own area; past both, the crop is the picture (ep02 u075:
#                         the post, beam and base in giant grey slabs, the lit seats small in the middle)


def dim_crop(placed: dict[str, Placed], f: list[float], lit, kept=(), gone=()) -> tuple[float, float]:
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
        area, cut = 0.0, False  # a part the edge crops counts whole as the frame shows it (a cut scale: its post,
        for sh in p.shapes:     # beam and base together are the slab)
            b = to_screen(sh, f)
            cut = cut or (cropped(b) and clip(b) > 0)
            area += clip(b)
        for pts, half in p.lines:
            if half * 2 * f[2] < 12:
                continue
            for (x0, y0), (x1, y1) in zip(pts, pts[1:], strict=False):
                a, b = to_screen((x0, y0, x0, y0), f), to_screen((x1, y1, x1, y1), f)
                inside = [0 <= a[0] + (b[0] - a[0]) * t / 32 <= 1920 and 0 <= a[1] + (b[1] - a[1]) * t / 32 <= 1080
                          for t in range(33)]
                cut = cut or (any(inside) and not all(inside))
                area += math.hypot(b[0] - a[0], b[1] - a[1]) * sum(inside) / 33 * 2 * half * f[2]
        if cut:
            dim += area
    u = _lit_screen(placed, lit, f)
    return dim / frame, (clip(u) / frame if u else 0.0)


def dim_dominates(placed: dict[str, Placed], f: list[float], lit, kept=(), gone=()) -> bool:
    """A cut-in whose cropped dimmed shapes dominate the frame (DIM_CROP_SHARE of it, and DIM_CROP_LIT times the lit
    actors' area): dimmed parts may crop, but a crop must not be what the picture is of."""
    d, lt = dim_crop(placed, f, lit, kept, gone)
    return d > DIM_CROP_SHARE and d > DIM_CROP_LIT * lt


def cutin_lean(spec, state: str, ids, grow: bool, f: list[float], gone=()) -> tuple[bool, dict | None]:
    """A spotlight cut-in on camera `f` as drawn (its faded parts gone, the rest dimmed), judged by ink_lean."""
    placed = layout(spec, state, probe_tags={i: tag_name(i) for i in ids}, spot=tuple(ids) if grow else ())
    kept = spot_kept(spec, ids)
    return ink_lean({i: q for i, q in placed.items() if i not in gone}, f, set(ids), {i for i in placed if i not in kept},
                    CUTIN_LEAN_K)


CUTIN_LEAN_K = 0.85  # a cut-in is judged inside this share of geometry_qc's lean: the model reads a push's ink a little
#                      lower than the render does (salad u045: model dy -0.146, render -0.16), and a refused push only
#                      holds the wide view


def shot_lean(spec, props: dict) -> tuple[bool, dict | None]:
    """A spine shot's settled frame as geometry_qc's `lopsided` reads it (ink_lean): its last camera (shot_cams), its
    lights, and the parts it holds back (props.hide) left out. For the planner: holding back a part that carries the
    state's weight empties its side of the resting camera (ep02 u090: S8 with the UPHELD stamp held back, the right
    third empty, the kit's dx -0.19)."""
    names = [x.name for x in spec.states]
    state = props.get("state") if props.get("state") in names else names[-1]
    lights = tuple(props.get("light") or ())
    key = shot_spot(spec, props)
    f = shot_cams(spec, props)[1]
    gone = set(props.get("hide") or ())
    if key is not None:
        _, out, _ = spot_parse(key)
        gone |= set(out)
        ids = tuple(key.split("|")[0].split("_", 1)[1].rsplit("_", 1)[0].split("+"))
        placed = grown_layout(spec, layout(spec, state, spot=ids if key.startswith("spot_") else ()), ids, spot_grow(key))
        dim = {i for i in placed if i not in spot_kept(spec, ids)}
    else:
        placed, dim = layout(spec, state), set()
    return ink_lean({i: q for i, q in placed.items() if i not in gone}, f, set(lights), dim)


def spot_foci(spec, state: str, id_sets) -> dict[str, list[float]]:
    """Spotlight cut-ins in `state` (a compiled spec), {name: [x, y, zoom]}, for each tuple of actor ids in `id_sets`:
    the resting camera pushed SPOT_PUSH (the largest that holds) toward the lit actors. The lit actors, their names
    (SPOT_NAME_SCALE larger, or at their size under a spotn_ name when larger would crowd a neighbour) and what sits
    on them stay whole, SPOT_EDGE_PX inside the frame, at the cut-in and at the frame it opens on (SPOT_FROM); the
    dimmed rest may crop at the frame, its cut words faded (_spot_fades: `|out=`/`|hush=` on the name). With no push
    that holds, a spot_ name on the resting camera itself still grows the names in place."""
    st = next((x for x in spec.states if x.name == state), None)
    if st is None:
        return {}
    rest = camera_of(spec, st)[1]
    out: dict[str, list[float]] = {}
    for ids in id_sets:
        ids = tuple(ids)
        placed = layout(spec, state, probe_tags={i: tag_name(i) for i in ids}, spot=ids)
        if any(i not in placed or placed[i].faint or not placed[i].content for i in ids):
            continue
        grow = _names_clear(placed, ids, rest[2] * SPOT_PUSH[-1])
        if not grow:  # no room for larger names: the cut-in alone
            placed = layout(spec, state, probe_tags={i: tag_name(i) for i in ids})
        kept = spot_kept(spec, ids) & set(placed)
        framed = spot_framed(spec, ids) & set(placed)
        tgt = _union([b for i in kept for b in placed[i].shapes + [w.box for w in placed[i].words]])
        if tgt is None:
            continue
        tc = ((tgt[0] + tgt[2]) / 2, (tgt[1] + tgt[3]) / 2)
        mid_y = (DRAW[1] + DRAW[3]) / 2
        n_rest = sum(1 for i, q in placed.items() if i not in kept and not q.faint and q.content)
        r0 = to_screen(tgt, rest)
        off0 = math.hypot((r0[0] + r0[2]) / 2 - 960, (r0[1] + r0[3]) / 2 - mid_y)
        found = None
        for push in SPOT_PUSH:
            z = rest[2] * push
            best = None
            for t in (1.0, 0.8, 0.6, 0.4, 0.2, 0.0):
                for ox, oy in ((0, 0), (-90, 0), (90, 0), (0, -60), (0, 60)):
                    f = [rest[0] + t * (tc[0] - rest[0]) + ox / z, rest[1] + t * (tc[1] - rest[1]) + oy / z, z]
                    # a cut-in frames part of the resting view, never past it (no empty floor beyond the drawing)
                    f[0] = min(max(f[0], rest[0] - 960 / rest[2] + 960 / z), rest[0] + 960 / rest[2] - 960 / z)
                    f[1] = min(max(f[1], rest[1] - 540 / rest[2] + 540 / z), rest[1] + 540 / rest[2] - 540 / z)
                    f = [round(f[0], 1), round(f[1], 1), round(f[2], 3)]  # checked as the renderer gets it
                    f0 = [r + SPOT_FROM * (v - r) for r, v in zip(rest, f, strict=True)]
                    # the opening frame, the cut-in and the drift between (the name grows on the word, mid-drift)
                    cams = [[a + k * (b - a) for a, b in zip(f0, f, strict=True)] for k in (0.0, 0.25, 0.5, 0.75, 1.0)]
                    fades = _spot_fades(placed, framed, cams)
                    if fades is None or any(plate_straddlers(placed, c, fades[0]) for c in cams):
                        continue
                    if cams_jump(rest, f0) or cams_jump(f, rest):
                        continue  # the cut in (or back out to the rest) would read as a jump, not a cut
                    if dim_dominates(placed, f, set(ids), kept, fades[0]):
                        continue  # the cropped dimmed rest would be the picture, the lit actors small in it
                    if len(fades[0]) > SPOT_OUT_MAX * n_rest:
                        continue  # it would fade most of the drawing: the subject alone on the ground (salad u029:
                        #           "$8M CAPITAL" in an empty frame), an isolation, not a cut-in
                    if ink_lean({i: q for i, q in placed.items() if i not in fades[0]}, f, set(ids),
                                {i for i in placed if i not in kept}, CUTIN_LEAN_K)[0]:
                        continue  # the picture would lean, as geometry_qc reads it (kit-fix3 r10: 22 cut-ins
                        #           framed high, the top cropped)
                    b = to_screen(tgt, f)
                    off = math.hypot((b[0] + b[2]) / 2 - 960, (b[1] + b[3]) / 2 - mid_y)
                    if off > off0 + 1:  # a cut-in moves toward its actor, never away (ep02 u083: held clear of the
                        continue        # caption plate, the latch push went down to the empty middle)
                    score = (len(fades[0]) + 0.5 * len(fades[1]), off)
                    if best is None or score < best[0]:
                        best = (score, f, fades)
            if best is not None:
                found = best
                break
        if found is not None:
            _, f, (gone, hushed) = found
            gone = gone | spot_orphans(spec, placed, gone, kept)
            gone |= {i for i, _ in flows_from_off(placed, f, gone)}  # a line from nowhere fades with its source
            hushed = hushed - gone
            if len(gone) > SPOT_OUT_MAX * n_rest or cutin_lean(spec, state, ids, grow, f, gone)[0]:
                found = None  # as drawn (its orphans gone too), it fades most of the drawing or leans: the wide view
        if found is None:  # no push holds: the wide view, the names grown in place when they have room
            f, gone, hushed = [round(rest[0], 1), round(rest[1], 1), round(rest[2], 3)], set(), set()
        cams = [[r + k * SPOT_FROM * (v - r) for r, v in zip(rest, f, strict=True)] for k in (1.0, 1.25)] if found else [f]
        up = spot_part_grow(spec, state, placed, ids, kept, gone, cams)
        if found is None and not grow and up is None:
            continue  # nothing to show the actor by: the light alone
        if spot_weak(grown_layout(spec, placed, ids, up), ids, f):
            continue  # too small to be the subject even grown: no spotlight to cut to (weak_lights tells the planner)
        name = spot_key(ids, state, grow) + (f"|out={','.join(sorted(gone))}" if gone else "") + (
            f"|hush={','.join(sorted(hushed))}" if hushed else "") + (
            f"|grow={up[0]:g},{up[1]:.1f},{up[2]:.1f}" if up else "")
        out[name] = [round(f[0], 1), round(f[1], 1), round(f[2], 3)]
    return out


def _jump_limits() -> tuple[tuple[float, float], float, float, float]:
    from studio.editorial import cut_qc as Q  # one set of numbers: what cut_qc's join_jump flags, a camera avoids
    return Q.JUMP_ZOOM, Q.JUMP_MIN_ZOOM, Q.JUMP_MIN_MOVE, Q.JUMP_MOVE_MAX


def cams_jump(cam_a: list[float], cam_b: list[float], points=None) -> bool:
    """Two cameras on the same drawing, cut one to the other, that read as a jump cut (cut_qc join_jump): the zoom
    inside JUMP_ZOOM and the picture moved no more than JUMP_MOVE_MAX px, yet changed (JUMP_MIN_ZOOM, or
    JUMP_MIN_MOVE px). The move is the median screen shift of `points` (world; default a grid over A's drawing area)
    seen by both cameras, as join_jump takes it from the shared labels. Identical cameras (a lean, a hold) and a
    decisive reframe (a zoom past JUMP_ZOOM, or a shift past JUMP_MOVE_MAX) are not jumps. For the planner: two spine
    shots back to back must not jump (ep02 u047 > u048: the scale 1.12x, 108 px over)."""
    zr, zmin, mmin, mmax = _jump_limits()
    (ax, ay, az), (bx, by, bz) = cam_a, cam_b
    zoom = bz / az
    if points is None:
        points = [(ax + (DRAW[0] + (DRAW[2] - DRAW[0]) * u - 960) / az, ay + (DRAW[1] + (DRAW[3] - DRAW[1]) * v - 540) / az)
                  for u in (0.15, 0.32, 0.5, 0.68, 0.85) for v in (0.2, 0.5, 0.8)]
    moves = []
    for x, y in points:
        sa = ((x - ax) * az + 960, (y - ay) * az + 540)
        sb = ((x - bx) * bz + 960, (y - by) * bz + 540)
        if all(0 <= s[0] <= 1920 and 0 <= s[1] <= 1080 for s in (sa, sb)):
            moves.append(math.hypot(sb[0] - sa[0], sb[1] - sa[1]))
    if len(moves) < 2:
        return False  # they share too little of the picture: a new framing
    move = sorted(moves)[len(moves) // 2] if len(moves) % 2 else sum(sorted(moves)[len(moves) // 2 - 1:len(moves) // 2 + 1]) / 2
    return zr[0] <= zoom <= zr[1] and move <= mmax and (abs(zoom - 1) >= zmin or move >= mmin)


CARRY_S = 0.5  # a spotlight continuing the last cut-in hands its light, names and faded parts over (SpineDiagram.tsx)


def shot_spot(spec, props: dict) -> str | None:
    """The spot focus a spine shot's spotlight resolves to (SpineDiagram.tsx spotN), or None: lights on stage, on
    the state's resting camera, with no change of state."""
    names = [x.name for x in spec.states]
    foci = {"all": [960.0, 540.0, 1.0], **{k: v for k, v in (spec.foci or {}).items() if isinstance(v, list)}}
    k1 = names.index(props["state"]) if props.get("state") in names else len(names) - 1
    rest_of = lambda k: (spec.states[k].focus or "all") if k >= 0 else "all"  # noqa: E731
    build = props.get("from_state") not in names
    k0 = -1 if build else names.index(props["from_state"])
    focus1 = props["focus"] if props.get("focus") in foci else rest_of(k1)
    lights = list(props.get("light") or [])
    if not lights or build or k0 != k1 or focus1 != rest_of(k1):
        return None
    from .diagram import resolve
    show = resolve(spec, names[k1])
    lights = [i for i in lights if float(show.get(i, {}).get("show", 0) or 0) > 0.5]
    for grow in (True, False):
        base = spot_key(lights, names[k1], grow) if lights else None
        key = next((k for k in foci if base and k.split("|")[0] == base), None)
        if key:
            return key
    return None


def _continues(spec, props: dict, spot: str | None, rest1: list[float]) -> list[float] | None:
    # the cut-in a spotlight continues (from_focus names one on its state: spot_follow), as SpineDiagram.tsx prevN
    k = props.get("from_focus")
    f = (spec.foci or {}).get(k) if isinstance(k, str) else None
    if spot is None or not isinstance(f, list) or not k.startswith("spot") or f[2] <= rest1[2] * 1.01:
        return None
    return list(f) if k.split("|")[0].endswith("_" + str(props.get("state", "")).lower()) else None


def shot_cams(spec, props: dict) -> tuple[list[float], list[float]]:
    """A spine shot's first and last camera (a compiled spec and the shot's props), as SpineDiagram.tsx runs it: from
    from_focus (or where the previous state rested) to its focus; a spotlight on the resting camera opens SPOT_FROM
    into its cut-in and drifts the rest of the way, or, continuing the last shot's cut-in (spot_follow), opens on
    that camera. For cams_jump across a cut: (A's last, B's first)."""
    names = [x.name for x in spec.states]
    foci = {"all": [960.0, 540.0, 1.0], **{k: v for k, v in (spec.foci or {}).items() if isinstance(v, list)}}
    k1 = names.index(props["state"]) if props.get("state") in names else len(names) - 1
    rest_of = lambda k: (spec.states[k].focus or "all") if k >= 0 else "all"  # noqa: E731
    build = props.get("from_state") not in names
    k0 = -1 if build else names.index(props["from_state"])
    focus1 = props["focus"] if props.get("focus") in foci else rest_of(k1)
    rest1 = foci.get(focus1, foci["all"])
    key = shot_spot(spec, props)
    if key is not None:
        spot = foci[key]
        prev = _continues(spec, props, key, rest1)
        return (prev if prev is not None else [r + SPOT_FROM * (v - r) for r, v in zip(rest1, spot, strict=True)]), list(spot)
    focus0 = props["from_focus"] if props.get("from_focus") in foci else (focus1 if build else rest_of(k0))
    return list(foci.get(focus0, foci["all"])), list(rest1)


def spot_follow(spec, a: dict, b: dict) -> dict:
    """Shot B's props, chained after shot A on the same drawing: when B is a spotlight on the state A ended on with a
    cut-in, B continues that cut-in as a move (from_focus = A's spot focus: SpineDiagram.tsx opens on A's last camera
    and pans or pushes to its own, A's light handing over in CARRY_S), instead of opening from the resting camera,
    which reads as a jump cut between two neighbouring pushes (salad u063 > u064, u116 > u117). Else B unchanged."""
    ka = shot_spot(spec, a)
    if ka is None or shot_spot(spec, b) is None or a.get("state") != b.get("state"):
        return b
    last = shot_cams(spec, a)[1]
    rest = shot_cams(spec, {**a, "light": []})[1]
    if last[2] <= rest[2] * 1.01:
        return b  # A held the wide view: B opens from it as usual
    return {**b, "from_focus": ka}


SPOT_GROW = (1.6, 1.45, 1.3)  # a weak lit actor grows on its anchor by the largest of these that keeps clear
WEAK_SHARE = 0.0045           # a spotlight's lit actor (its icon and words) covers this share of the frame on screen...
WEAK_SIDE_PX = 160.0          # ... or runs this long on its longer side; else it is a weak spot (ep02 u083: the latch,
#                               132px in a wide hold, read as nothing at all)


def _lit_screen(placed: dict[str, Placed], ids, f) -> Box | None:
    # its icon and its own words; a spotlight's name tag only shows when the planner gives one (props.tags), so it
    # is not counted
    return _union([to_screen(b, f) for i in ids if i in placed
                   for b in placed[i].shapes + [w.box for w in placed[i].words if w.role != "tag"]])


def spot_weak(placed: dict[str, Placed], ids, f) -> bool:
    """The lit actors too small on screen to be the shot's subject (WEAK_SHARE of the frame, or WEAK_SIDE_PX long)."""
    u = _lit_screen(placed, ids, f)
    if u is None:
        return False
    return (u[2] - u[0]) * (u[3] - u[1]) / (1920 * 1080) < WEAK_SHARE and max(u[2] - u[0], u[3] - u[1]) < WEAK_SIDE_PX


def grow_anchor(spec, placed: dict[str, Placed], eid: str) -> tuple[float, float] | None:
    """Where a lit actor grows from (world): what holds it stays put. A load on a pan, its foot; a part hung on a
    chain or a string, the top of its icon; anything else, its middle."""
    e, p = spec.element(eid), placed.get(eid)
    if e is None or p is None or not p.shapes:
        return None
    u = _union(p.shapes)
    anchor = (e.on or "").partition(":")[2]
    if p.at is not None and anchor in ("left", "right"):
        return p.at
    if p.host or anchor.endswith("chain") or (e.on and ":" not in e.on):
        return ((p.at or _centre(u))[0], u[1])
    return _centre(u)


def _grown(p: Placed, s: float, a: tuple[float, float]) -> Placed:
    sc = lambda b: (a[0] + s * (b[0] - a[0]), a[1] + s * (b[1] - a[1]), a[0] + s * (b[2] - a[0]), a[1] + s * (b[3] - a[1]))  # noqa: E731
    q = copy.copy(p)
    q.box, q.shapes = sc(p.box), [sc(b) for b in p.shapes]
    q.words = [dataclasses.replace(w, box=sc(w.box), px=w.px * s) for w in p.words]
    q.lines = [([(a[0] + s * (x - a[0]), a[1] + s * (y - a[1])) for x, y in pts], h * s) for pts, h in p.lines]
    return q


def grown_layout(spec, placed: dict[str, Placed], ids, grow) -> dict[str, Placed]:
    """`placed` with a spot's grown actor (its `grow` = (scale, x, y) local anchor) and what sits on it in its frame
    scaled about the anchor, as SpineDiagram.tsx draws it once lit."""
    if not grow or len(ids) != 1:
        return placed
    root = spec.element(ids[0])
    a = grow_anchor(spec, placed, ids[0])
    if root is None or a is None:
        return placed
    kept = spot_kept(spec, ids)
    out = dict(placed)
    for i in kept:
        e = spec.element(i)
        if i in out and e is not None and e.parent == root.parent:
            out[i] = _grown(out[i], grow[0], a)
    return out


def spot_part_grow(spec, state: str, placed, ids, kept, gone, cams) -> tuple[float, float, float] | None:
    """A weak spot's growth: (scale, anchor x, y in the actor's own frame) for the largest SPOT_GROW that keeps the
    grown actor whole SPOT_EDGE_PX inside the frame, off the caption plate, and no nearer anything on stage than it
    was (or MIN_GAP_PX); None when it is not weak, is two actors, or no growth holds."""
    if len(ids) != 1 or not spot_weak(placed, ids, cams[-1]):
        return None
    root = spec.element(ids[0])
    a = grow_anchor(spec, placed, ids[0])
    if root is None or a is None:
        return None
    mine = {i for i in kept if i in placed and spec.element(i).parent == root.parent}
    host = (root.on or "").partition(":")[0] or placed[ids[0]].host
    others = [q for q in placed.values() if q.id not in mine and q.id not in gone and not q.faint]

    def boxes(p: Placed) -> list[Box]:
        return p.shapes + [w.box for w in p.words if not (p.covered or p.muted)]
    for s in SPOT_GROW:
        g = {i: _grown(placed[i], s, a) for i in mine}
        ok = True
        for f in cams:
            z = f[2]
            for i in mine:
                if any(not _whole_in(to_screen(b, f), SPOT_EDGE_PX) or _under_plate(to_screen(b, f)) for b in boxes(g[i])):
                    ok = False
                # drawn in front of the dimmed rest, it may lie over their icons and lines, never near a word: its
                # words keep clear of everything, and every word on stage keeps clear of it
                wo = [w.box for w in placed[i].words]
                wg = [w.box for w in g[i].words]
                for q in others:
                    qw = [w.box for w in q.words if not (q.covered or q.muted)]
                    pairs = [(b0, b1, c) for b0, b1 in zip(wo, wg, strict=True) for c in q.shapes + qw]
                    pairs += [(b0, b1, c) for b0, b1 in zip(placed[i].shapes + wo, g[i].shapes + wg, strict=True) for c in qw]
                    if any(_gap_box(b1, c) * z < min(_gap_box(b0, c) * z, MIN_GAP_PX) - 0.5 for b0, b1, c in pairs):
                        ok = False
                    for pts, half in ([] if q.id == host else q.lines):
                        if any(_gap_line(b1, pts, half) * z < min(_gap_line(b0, pts, half) * z, MIN_GAP_PX) - 0.5
                               for b0, b1 in zip(wo, wg, strict=True)):
                            ok = False
                if not ok:
                    break
            if not ok:
                break
        if ok:
            chain = []
            gid = root.parent
            while gid:
                ge = spec.element(gid)
                chain.append(ge)
                gid = ge.parent
            x, y = a
            from .diagram import resolve
            vals = resolve(spec, state)
            for ge in reversed(chain):  # outermost first: world -> the actor's own frame
                gv = vals[ge.id]
                x, y = (x - float(gv["x"])) / float(gv["scale"]), (y - float(gv["y"])) / float(gv["scale"])
            return (s, round(x, 1), round(y, 1))
    return None


def weak_lights(spec, state: str, ids) -> bool:
    """A light the drawing cannot make the subject of the shot: no spotlight focus for it in `state` (a spec whose
    foci actor_closeups computed), as when even grown it stays too small (spot_weak). The planner should name it,
    or light what holds it, rather than light it alone (ep02: the key, 59x119px grown)."""
    base = spot_key(tuple(ids), state)
    alt = spot_key(tuple(ids), state, False)
    return not any(spot_parse(k)[0] in (base, alt) for k in spec.foci or {})


def spot_focus(spec, state: str, ids) -> list[float] | None:
    """One spotlight's cut-in (spot_foci), or None."""
    return next(iter(spot_foci(spec, state, [tuple(ids)]).values()), None)


def camera_of(spec, state) -> tuple[str, list[float]]:
    """A compiled spec's resting camera in `state`."""
    name = state.focus or "all"
    return name, (spec.foci.get(name) if isinstance(spec.foci.get(name), list) else [960.0, 540.0, 1.0])


# ---------------------------------------------------------------- the checks

def _expand(spec, ids: list[str]) -> set[str]:
    """A subject: groups bring their members, anything brings what sits on it."""
    out = set(ids)
    for _ in range(6):
        for e in spec.elements:
            ref = (e.on or "").split(":")[0]
            if e.parent in out or ref in out:
                out.add(e.id)
    return out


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


def _push(a: Box, b: Box, gap: float = MIN_GAP_PX) -> tuple[float, float]:
    """The smallest axis move of box `a` that leaves `gap` between it and box `b`."""
    opts = [(b[2] + gap - a[0], 0.0), (b[0] - gap - a[2], 0.0), (0.0, b[3] + gap - a[1]), (0.0, b[1] - gap - a[3])]
    return min(opts, key=lambda v: abs(v[0]) + abs(v[1]))


def _near_line(box: Box, pts: list[tuple[float, float]], half: float) -> Box:
    """The box of a line's point nearest to `box` (its thickness included): what a word must clear."""
    best, bp = 1e18, pts[0]
    dense = []
    for (x0, y0), (x1, y1) in zip(pts, pts[1:], strict=False):
        n = max(1, int(math.hypot(x1 - x0, y1 - y0) / 6))
        dense += [(x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n) for k in range(n)]
    for x, y in dense + pts[-1:]:
        d = math.hypot(max(box[0] - x, 0, x - box[2]), max(box[1] - y, 0, y - box[3]))
        if d < best:
            best, bp = d, (x, y)
    return (bp[0] - half, bp[1] - half, bp[0] + half, bp[1] + half)


def _compiled(spec):
    return compile_spec(spec) if spec.fit or any(isinstance(v, dict) for v in spec.foci.values()) else spec


def layout_issues(spec) -> list[Issue]:
    """Every hard layout problem, structured: words too small as rendered, words cut by the frame, a wide view that
    leaves the frame empty, collisions (`collision_issues`). `spec` is compiled first (fit, auto foci)."""
    spec = _compiled(spec)
    errs: list[Issue] = []
    small: dict[str, Issue] = {}
    spilled: set[tuple[str, str]] = set()
    for s in spec.states:
        name, f = camera_of(spec, s)
        z = f[2]
        placed = layout(spec, s.name)
        for p in placed.values():
            if p.muted or p.faint or p.covered:
                continue
            scr = to_screen(p.box, f)
            if scr[2] < 0 or scr[0] > 1920 or scr[3] < 0 or scr[1] > 1080:
                continue  # not in the picture
            for w in p.words:
                px = w.px * p.gscale * z
                need = MIN_KEY_PX if w.key else min_text_px(w.text, w.font)
                if px < need - 0.5:
                    ratio = need / max(px, 1)
                    if p.id not in small or ratio > small[p.id].ratio:
                        small[p.id] = Issue("small", s.name, p.id, ratio=ratio, zoom=z, msg=(
                            f"{s.name} {p.id}: '{w.text}' renders {px:.0f}px (min {need:.0f}{' for a key number' if w.key else f', letters {MIN_TEXT_H:.0f}px tall'}); "
                            f"{_fix(spec.element(p.id), ratio)}"))
            for w in p.words:
                if w.spill and (p.id, w.text) not in spilled:
                    spilled.add((p.id, w.text))
                    errs.append(Issue("spill", s.name, p.id, msg=(
                        f"{s.name} {p.id}: '{w.text}' is wider than its {spec.element(p.id).glyph} and runs off it; shorten it")))
            if _worded(p) and not p.crop_ok and _cut(scr):
                errs.append(Issue("cut", s.name, p.id, zoom=z, push=_into(scr), msg=(
                    f"{s.name} {p.id}: its words are cut by the frame at focus '{name}'; widen the focus "
                    f"(write it {{\"on\": [ids]}} to compute it) or mark the element crop_ok")))
        if name.startswith("fit_") or name == "all":
            subj = _expand(spec, spec.subject) if spec.subject else None
            box = content_box(placed, subj)
            if box:
                scr = to_screen(box, f)
                fill = ((scr[2] - scr[0]) * (scr[3] - scr[1])) / ((DRAW[2] - DRAW[0]) * (DRAW[3] - DRAW[1]))
                if fill < FILL_MIN:
                    errs.append(Issue("fill", s.name, ratio=fill, zoom=z, msg=(
                        f"{s.name}: the drawing fills {fill:.0%} of the drawing area (min {FILL_MIN:.0%}); "
                        f"{'turn fit on' if not spec.fit and name == 'all' else 'lay it out wider/taller (16:9), or bring the side parts in'}")))
                else:
                    ci = composition_issue(s.name, composition(placed, f), z)
                    if ci is not None:
                        errs.append(ci)
    return sorted(small.values(), key=lambda i: i.msg) + errs + collision_issues(spec) + shape_issues(spec) + attachment_issues(spec) + crossing_issues(spec) + entrance_issues(spec) + spot_orphan_issues(spec) + spot_plate_issues(spec) + loose_issues(spec) + lit_issues(spec) + weak_spot_issues(spec) + lit_cut_issues(spec) + lopsided_issues(spec) + adrift_issues(spec) + dim_dominates_issues(spec) + empty_plate_issues(spec) + line_from_off_issues(spec) + entry_path_issues(spec)


def _into(b: Box, pad: float = 8) -> tuple[float, float]:
    """The move (screen px) that brings a box cut by the frame back inside it."""
    dx = (-b[0] + pad) if b[0] < 0 else (1920 - pad - b[2]) if b[2] > 1920 else 0.0
    dy = (-b[1] + pad) if b[1] < 0 else (1080 - pad - b[3]) if b[3] > 1080 else 0.0
    return (dx, dy)


def layout_errors(spec) -> list[str]:
    """Hard: words too small as rendered, words cut by the frame, a wide view that leaves the frame empty, collisions.
    `spec` is compiled first (fit, auto foci)."""
    return [i.msg for i in layout_issues(spec)]


def _gap_box(a: Box, b: Box) -> float:
    """The gap between two boxes (negative: they overlap)."""
    return max(b[0] - a[2], a[0] - b[2], b[1] - a[3], a[1] - b[3])


def _gap_line(box: Box, pts: list[tuple[float, float]], half: float) -> float:
    """The gap between a box and a thick polyline (sampled densely enough at 24 steps per curve)."""
    best = 1e9
    dense = []
    for (x0, y0), (x1, y1) in zip(pts, pts[1:], strict=False):
        n = max(1, int(math.hypot(x1 - x0, y1 - y0) / 6))
        dense += [(x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n) for k in range(n)]
    dense += pts[-1:]
    for x, y in dense:
        dx = max(box[0] - x, 0, x - box[2])
        dy = max(box[1] - y, 0, y - box[3])
        best = min(best, math.hypot(dx, dy) - half)
    return best


def collision_issues(spec) -> list[Issue]:
    """Hard: a word must keep MIN_GAP_PX (screen) from every other word, solid shape and line. A word drawn on its own
    opaque shape (a brick's figure) is only hidden by what is drawn above it; a flow's label must also clear its own
    path. An overlay meant to cover something says `covers: [id]`: the covered element's words are hidden and the pair
    is not checked (and an overlay may only cover what it lies on). The state's accent is never cut by the frame."""
    spec = _compiled(spec)
    found: dict[tuple[str, str, str], Issue] = {}
    for s in spec.states:
        name, f = camera_of(spec, s)
        z = f[2]
        placed = layout(spec, s.name, probe_tags=True)
        # a miniature's words drop, but its shapes are still drawn: what is placed over them is hidden all the same
        solid = [p for p in placed.values() if not p.faint]
        live = [p for p in solid if not p.muted]
        scr = lambda b: to_screen(b, f)  # noqa: E731
        for a in live:
            if a.covered:
                continue
            for w in a.words:
                wbox = scr(w.box)
                if wbox[2] < 0 or wbox[0] > 1920 or wbox[3] < 0 or wbox[1] > 1080:
                    continue
                for b in solid:
                    if b.id == a.id:
                        if a.kind in ("flow", "arrow"):
                            for pts, half in b.lines:
                                spts = [scr((x, y, x, y))[:2] for x, y in pts]
                                if _gap_line(wbox, spts, half * z) < MIN_GAP_PX:
                                    found.setdefault((a.id, w.text, b.id), Issue(
                                        "own_path", s.name, a.id, b.id, zoom=z, push=_push(wbox, _near_line(wbox, spts, half * z)),
                                        msg=f"{s.name} {a.id}: '{w.text}' sits on its own path; "
                                            "move the label off it (dx, dy on a flow move its label)"))
                        continue
                    if (a.id in b.covers or b.id in a.covers) and not (a.hushed and a.id in b.covers):
                        continue  # an overlay and what it lies on (but a covered part's name must clear the stamp)
                    if w.backed and b.order < a.order:
                        continue  # behind the opaque shape the word is drawn on
                    hit: tuple[str, Box, float] | None = None
                    for ow in b.words if not b.covered and not b.muted else []:
                        if ow.role == "tag":
                            continue  # a probe is checked from its own side (kind "tag"), once
                        ob = scr(ow.box)
                        need = MIN_GAP_PX
                        if (b.order > a.order or not w.backed) and _gap_box(wbox, ob) < need:
                            hit = (f"the words '{ow.text}'", ob, need)
                            break
                    if hit is None:
                        for sh in b.shapes:
                            # a figure keeps more room from another part's icon, but not from the one it is pinned on
                            # (forever_scale S2: the companion's +$150K price under its seat)
                            pinned = (spec.element(a.id).on or "").split(":")[0] == b.id
                            need = ICON_GAP_PX if w.key and b.kind == "container" and not pinned else MIN_GAP_PX
                            # an icon hung on a word keeps clear of its ink, not its line box (adrift_issues: the lock
                            # under the infinity sign, whose box runs 32px below the sign)
                            hung = (spec.element(b.id).on or "").split(":")[0] == a.id
                            if not (pinned or hung or w.role == "tag" or w.key) and w.font == "caps" and a.kind == "token" and \
                                    b.kind not in ("beam", "flow", "arrow"):
                                need = max(need, min(ICON_GAP_PX, EM_GAP * w.px * a.gscale * z))
                            if _gap_box(scr(word_ink(w)) if hung else wbox, scr(sh)) < need:
                                hit = ("its shape", scr(sh), need)
                                break
                    if hit is None:
                        for pts, half in (b.lines if b.host != a.id else []):  # a string starts at its host's edge
                            spts = [scr((x, y, x, y))[:2] for x, y in pts]
                            if _gap_line(wbox, spts, half * z) < MIN_GAP_PX:
                                hit = ("its line", _near_line(wbox, spts, half * z), MIN_GAP_PX)
                                break
                    if hit and w.role == "tag":
                        key = (a.id, "tag", b.id)
                        found.setdefault(key, Issue("tag", s.name, a.id, b.id, zoom=z, push=_push(wbox, hit[1]), msg=(
                            f"{s.name} {a.id}: a bare {spec.element(a.id).glyph} has no room for the name a spotlight "
                            f"prints under it ('{w.text}' would touch {b.id}: {hit[0]}); give it a label, or move one apart")))
                        continue
                    if hit:
                        key = (a.id, w.text, b.id)
                        if key in found or any(k[0] == b.id and k[2] == a.id for k in found):
                            continue
                        found[key] = Issue("collide", s.name, a.id, b.id, zoom=z, push=_push(wbox, hit[1], hit[2]), msg=(
                            f"{s.name} {a.id}: '{w.text}' collides with {b.id} ({hit[0]}; gap < {hit[2]:.0f}px); "
                            f"move one apart, or if {b.id} is meant to cover it, give {b.id} covers: [\"{a.id}\"]"))
    # an overlay may only cover what it actually lies on (covers is not a way to silence the rule)
    for e in spec.elements:
        if not e.covers:
            continue
        if e.kind not in ("stamp", "token"):
            found[(e.id, "covers", "")] = Issue("covers", "", e.id, msg=f"{e.id}: only a stamp or a token can cover something (it is a {e.kind}); drop covers")
            continue
        for c in e.covers:
            if not any(_overlaps(spec, st.name, e.id, c) for st in spec.states):
                found[(e.id, "covers", c)] = Issue("covers", "", e.id, c, msg=f"{e.id}: covers {c} but never lies on it; drop covers and move the two apart")
    # the state's subject is never cut by the frame
    for st in spec.states:
        if not st.accent or st.accent == "none":
            continue
        name, f = camera_of(spec, st)
        p = layout(spec, st.name).get(st.accent)
        if p is not None and p.kind not in ("flow", "arrow", "beam") and not p.crop_ok and _cut(to_screen(p.box, f)):
            found[(st.accent, "accent", st.name)] = Issue("accent", st.name, st.accent, zoom=f[2], push=_into(to_screen(p.box, f)), msg=(
                f"{st.name} {st.accent}: the accent (what the sentence is about) is cut by the frame at '{name}'"))
    return list(found.values())


def collisions(spec) -> list[str]:
    """The collision rule's messages (see `collision_issues`)."""
    return [i.msg for i in collision_issues(spec)]


def _overlaps(spec, state: str, a: str, b: str) -> bool:
    pl = layout(spec, state)
    if a not in pl or b not in pl:
        return False
    sa = _union(pl[a].shapes) or pl[a].box
    return _gap_box(sa, pl[b].box) < 0


FIGURE = re.compile(r"[$€£]\s?\d[\d,.]*\s?[KMB]?|\d+(?:\.\d+)?\s?%")


def _core(t: str) -> str:
    return re.sub(r"[\s~+,]", "", t).upper()


def shown_words(spec, state: str, f: list[float] | None = None) -> str:
    """Every word on screen at a state's rest (and the steps of stepped texts, and a struck figure), joined."""
    names = spec.state_names()
    st = spec.states[names.index(state)]
    if f is None:
        f = camera_of(spec, st)[1]
    out = []
    for p in layout(spec, state).values():
        if not _worded(p):
            continue
        b = to_screen(p.box, f)
        if b[2] < 0 or b[0] > 1920 or b[3] < 0 or b[1] > 1080:
            continue
        out += [w.text for w in p.words]
    for eid, ch in st.set.items():  # steps ("a | b") and the old figure a strike leaves on screen
        for k, v in ch.items():
            if isinstance(v, str):
                out += v.split(" | ")
    return " ".join(out)


def figure_notes(spec, figures: dict[str, list[str]]) -> list[str]:
    """The figures the narration says in each state (from the beat sheet) must be on screen at its start or its end:
    a diagram that drops its numbers to pass the other rules says nothing."""
    cspec = _compiled(spec)
    names = cspec.state_names()
    notes = []
    for i, n in enumerate(names):
        want = figures.get(n) or []
        if not want:
            continue
        seen = _core(shown_words(cspec, n) + " " + (shown_words(cspec, names[i - 1]) if i else ""))
        miss = [w for w in want if _core(w) not in seen]
        if miss:
            notes.append(f"{n}: the beat says {miss} but the diagram never shows it; put each figure on screen (a counter, a tag, a label)")
    return notes


def blank_notes(spec) -> list[str]:
    """A tag, a box or a plate with no words says nothing."""
    cspec = _compiled(spec)
    notes, seen = [], set()
    for st in cspec.states:
        for p in layout(cspec, st.name).values():
            e = cspec.element(p.id)
            if e.kind == "token" and e.glyph in ("tag", "box", "plate") and not p.words and not p.muted and not p.covered and p.id not in seen:
                seen.add(p.id)
                notes.append(f"{st.name} {p.id}: a blank {e.glyph} says nothing; give it text or use a shape that needs none")
    return notes


def _fix(e, ratio: float) -> str:
    if e is None:
        return "enlarge it"
    if e.kind in ("token", "gauge", "stamp"):
        return f"raise size to >= {math.ceil(e.size * ratio * 20) / 20:g}"
    if e.kind == "beam":
        return "drop the beam label"
    base = e.font_size or {"label": TXT["label"], "counter": TXT["counter"], "container": TXT["container_label"]}.get(e.kind, TXT["flow_label"])
    return f"raise font_size to >= {math.ceil(base * ratio)}"


def density_notes(spec) -> list[str]:
    """Soft: too many words at once. <= MAX_NEW_TEXT worded elements new (or re-worded) per state, <= MAX_VISIBLE_TEXT
    on screen."""
    cspec = _compiled(spec)
    notes: list[str] = []
    prev_words: dict[str, tuple] = {}
    for s in cspec.states:
        _, f = camera_of(cspec, s)
        placed = layout(cspec, s.name)
        on_screen = {}
        for p in placed.values():
            scr = to_screen(p.box, f)
            if _worded(p) and not (scr[2] < 0 or scr[0] > 1920 or scr[3] < 0 or scr[1] > 1080):
                on_screen[p.id] = tuple(w.text for w in p.words)
        new = [i for i, ws in on_screen.items() if i not in prev_words or prev_words[i] != ws]
        # a stepped text ("a | b") is one change
        if len(new) > MAX_NEW_TEXT:
            notes.append(f"{s.name}: {len(new)} worded elements appear or change at once (max {MAX_NEW_TEXT}): {sorted(new)}; "
                         "cut words, move some to another state, or let shapes carry them")
        # a part's name the viewer has already read (a token or tank label, unchanged since the last state) is a known
        # symbol, not more reading: a cast of six named parties is a drawing, not a wall of words
        known = {i for i, ws in on_screen.items() if prev_words.get(i) == ws and placed[i].kind in ("token", "container")
                 and all(w.role == "label" for w in placed[i].words)}
        reading = {i: ws for i, ws in on_screen.items() if i not in known}
        if len(reading) > MAX_VISIBLE_TEXT:
            notes.append(f"{s.name}: {len(reading)} worded elements on screen (max {MAX_VISIBLE_TEXT}, names already read "
                         f"not counted): {sorted(reading)}; let old words exit")
        prev_words = on_screen
    return notes


# ---------------------------------------------------------------- shapes: what words-only rules never saw

SOLID = ("token", "container", "gauge")
OVERLAP_PX = 6        # two solid shapes may touch, not overlap by more than this (screen px)
LOCK_BITE_PX = 12     # a lock fixed to what it locks may reach this far into its box (a tag's eyelet tip), no further:
#                       past it the icon bites into the plate (ep02 S7: the price lock 46px into the $1M+ tag)
ADRIFT_SHARE = 0.35   # an icon hung on a word keeps within this share of its own height of the word's ink (ep02 S7:
#                       the lock under the infinity sign, 64px below its ink, floated on nothing)
THROUGH_PX = 4         # a line may graze a shape it does not connect, not cross into it by more than this
CUT_SHAPE_PX = 8       # a shape may graze the frame edge by this much
GRAZE_PX = 64          # a close-up that crops a part by less than this (and shows most of it) looks like an accident
# where the film draws over the picture: a one-line caption plate (bottom 96 + 82 px, up to 1500 px wide, centred)
# and the chapter tag (top left). A word there is hidden or crowded.
# the chapter tag's keep-out: the kit sets it at 22 px; the longest (salad "04 EIGHT THOUSAND AND FORTY-THREE") reaches
# about x 634, y 70, so the box covers that with a little air (down to DRAW's top, so a full-height drawing still fits)
BANDS = {"caption": (210.0, 902.0, 1710.0, 1080.0), "tag": (0.0, 0.0, 660.0, 82.0)}
BRAND = (1640.0, 1016.0, 1920.0, 1080.0)  # the channel bug, bottom right (Stage.tsx StageBug)


def _band_of(b: Box) -> str | None:
    """The band a screen box intrudes on: the captions (or the BAND_GAP_PX above them), or the chapter tag."""
    if _gap_box(b, BANDS["caption"]) < BAND_GAP_PX - 1 and b[2] > BANDS["caption"][0] and b[0] < BANDS["caption"][2]:
        return "caption"
    return "tag" if _gap_box(b, BANDS["tag"]) < -1 else None  # (float slack: a drawing resting on DRAW's top)
HOLE_MAX = 0.24       # (soft) the wide view: the largest empty rectangle, as a share of the picture area (the lone corner)
PICTURE = (SAFE[0], 0.08 * 1080, SAFE[2], (1 - 0.22) * 1080)  # what the eye reads: below the chapter tag, above captions
HOLE_GRID = (48, 27)


def end_part(pt: tuple[float, float], parts: list[tuple[str, list[Box]]], reach: float) -> str | None:
    """The part a line's end belongs to: the one whose edge it stops just outside of (within `reach`), else one it lies
    inside, else none."""
    near, inside = None, None
    for pid, shapes in parts:
        for b in shapes:
            gap = max(b[0] - pt[0], pt[0] - b[2], b[1] - pt[1], pt[1] - b[3])
            if 0 < gap <= reach and (near is None or gap < near[0]):
                near = (gap, pid)
            elif gap <= 0 and inside is None:
                inside = pid
    return near[1] if near else inside


def _inlaid(a: Box, b: Box) -> bool:
    """One box lies (almost) wholly inside the other, clearly the smaller: an inlay (a doc in its tank), not a clash.
    Only a container holds an inlay; a part inside another token (a seal on a box) is a clash."""
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    areas = sorted(((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1])))
    # the inlay is clearly the smaller (a part stacked on its twin is a clash, not an inlay)
    return areas[0] > 0 and ix >= 0.9 * areas[0] and areas[0] <= 0.5 * areas[1]


def _solid(p: Placed) -> bool:
    return p.kind in SOLID and bool(p.shapes) and p.content and not p.faint


def _ends(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
    return [pts[0], pts[-1]]


OPEN_GLYPHS = {"seat", "plane", "key"}   # drawn in strokes only: a line under them shows through
PORT_PX = 18.0         # a line that connects to an icon may lie on it for this far (screen) from its end


def _trim(pts: list[tuple[float, float]], head: bool, length: float) -> list[tuple[float, float]]:
    """A polyline with `length` (along it) cut off its first point's end (head) or its last."""
    seq = list(pts if head else reversed(pts))
    left = length
    while len(seq) >= 2:
        (x0, y0), (x1, y1) = seq[0], seq[1]
        d = math.hypot(x1 - x0, y1 - y0)
        if d > left:
            t = left / d
            seq[0] = (x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
            break
        left -= d
        seq.pop(0)
    return seq if head else list(reversed(seq))


def _inside(pt: tuple[float, float], b: Box, pad: float) -> bool:
    return b[0] - pad <= pt[0] <= b[2] + pad and b[1] - pad <= pt[1] <= b[3] + pad


def _largest_empty(grid: list[list[bool]]) -> int:
    """Cells in the largest all-empty rectangle of a boolean grid (rows of columns; True = occupied)."""
    h = [0] * len(grid[0])
    best = 0
    for row in grid:
        h = [0 if occ else hh + 1 for occ, hh in zip(row, h, strict=True)]
        stack: list[int] = []  # column indices with increasing heights
        for i, hh in enumerate(h + [0]):
            while stack and h[stack[-1]] >= hh:
                top = h[stack.pop()]
                left = stack[-1] + 1 if stack else 0
                best = max(best, top * (i - left))
            stack.append(i)
    return best


def hole_share(placed: dict[str, Placed], f: list[float]) -> float:
    """The largest empty rectangle inside the picture area (chapter tag and caption band excluded) at camera `f`, as a
    share of it: what a viewer sees as an empty quarter of the frame (salad_back S1: Haupt bottom left, one seal top
    right, the rest dark)."""
    gw, gh = HOLE_GRID
    x0, y0, x1, y1 = PICTURE
    cw, ch = (x1 - x0) / gw, (y1 - y0) / gh
    grid = [[False] * gw for _ in range(gh)]

    def mark(b: Box) -> None:
        i0, i1 = max(0, int((b[0] - x0) // cw)), min(gw - 1, int((b[2] - x0) // cw))
        j0, j1 = max(0, int((b[1] - y0) // ch)), min(gh - 1, int((b[3] - y0) // ch))
        for j in range(j0, j1 + 1):
            for i in range(i0, i1 + 1):
                grid[j][i] = True
    for p in placed.values():
        if p.faint:
            continue
        boxes = [to_screen(b, f) for b in p.shapes] + [to_screen(w.box, f) for w in p.words if not p.muted and not p.covered]
        for pts, half in p.lines:
            for x, y in pts[:: max(1, len(pts) // 12)] + pts[-1:]:
                boxes.append(to_screen((x - half, y - half, x + half, y + half), f))
        for b in boxes:
            if b[2] >= x0 and b[0] <= x1 and b[3] >= y0 and b[1] <= y1:
                mark(b)
    return _largest_empty(grid) / (gw * gh)


def word_ink(w: Word) -> Box:
    """A word's ink (world): from its baseline up its letters' height (text_height), not its line box. A serif sign
    ("\u221e") draws inside the box's middle: its box ran 32px past it."""
    b = w.box
    base = b[3] - (0.06 if w.font == "caps" else 0.2) * (b[3] - b[1]) / (0.80 if w.font == "caps" else 0.94)
    px = (b[3] - b[1]) / (0.80 if w.font == "caps" else 0.94)
    return (b[0], base - text_height(w.text, px, w.font), b[2], base)


def adrift_issues(spec) -> list[Issue]:
    """An icon hung on a word (`on` a label), or a lock on what it locks, floats when it sits farther from the word's
    ink (the part's shape) than ADRIFT_SHARE of its own height: attached to nothing the eye can see (ep02 S7: the
    lock under the infinity sign; the story's price lock, solved 230px off its tag)."""
    spec = _compiled(spec)
    found: dict[str, Issue] = {}
    for st in spec.states:
        _, f = camera_of(spec, st)
        placed = layout(spec, st.name)
        for e in spec.elements:
            p = placed.get(e.id)
            ref = (e.on or "").split(":")[0]
            h = placed.get(ref)
            if e.kind != "token" or p is None or p.faint or not p.shapes or h is None or h.faint or ":" in (e.on or ""):
                continue
            if h.shapes and e.glyph != "lock" or not h.shapes and not h.words:
                continue  # an icon hung on a word, or a lock on what it locks (a doc parked by a bank is not hung)
            a = to_screen(_union(p.shapes), f)
            b = to_screen(_union(h.shapes) if h.shapes else _union([word_ink(w) for w in h.words]), f)
            dx, dy = max(b[0] - a[2], a[0] - b[2], 0.0), max(b[1] - a[3], a[1] - b[3], 0.0)
            reach = ADRIFT_SHARE * (a[3] - a[1])
            # hung under (or over) a word, it hangs from the word's letters: its middle within their span, not off to
            # one side under the next part (the story's lock_forever, slid 100px left of the infinity sign)
            cx = (a[0] + a[2]) / 2
            side = 0.0 if h.shapes else (b[0] - cx + 2 if cx < b[0] else b[2] - cx - 2 if cx > b[2] else 0.0)
            if (max(dx, dy) <= reach and not side) or e.id in found:
                continue
            mx = side if side else 0.0 if dx <= reach else (dx - reach + 2) * (1 if a[2] < b[0] else -1)
            my = 0.0 if dy <= reach else (dy - reach + 2) * (1 if a[3] < b[1] else -1)
            far = f"sits {max(dx, dy):.0f}px from" if max(dx, dy) > reach else f"hangs {abs(side):.0f}px to one side of"
            found[e.id] = Issue("adrift", st.name, e.id, ref, push=(mx, my), zoom=f[2], msg=(
                f"{st.name} {e.id}: hung on {ref}, it {far} {'its shape' if h.shapes else 'the word'} (keep within "
                f"{reach:.0f}px, {ADRIFT_SHARE:.0%} of its height, its middle under the word); bring it up to the word, "
                f"or it floats on nothing"))
    return list(found.values())


def shape_issues(spec) -> list[Issue]:
    """Hard rules on shapes (the word rules never looked at them):
    - `overlap`: two solid parts (tokens, tanks, gauges) overlap, and neither is meant to cover the other (a doc
      drawn on top of a box, a seat pushed onto a brick);
    - `through`: a flow or arrow runs through a solid part that is not one of its ends (a pipe drawn under a brick it
      has nothing to do with, or over a doc parked on it);
    - `lost`: a part on stage that the wide view does not show at all (pushed out of the picture);
    Overlays (stamps), faint parts and parts that fall are exempt."""
    spec = _compiled(spec)
    found: dict[tuple, Issue] = {}
    for st in spec.states:
        name, f = camera_of(spec, st)
        z = f[2]
        placed = layout(spec, st.name)
        solids = [p for p in placed.values() if _solid(p)]
        scr = lambda b: to_screen(b, f)  # noqa: E731
        glyph = {e.id: e.glyph for e in spec.elements}
        host_of = {e.id: (e.on or "").split(":")[0] for e in spec.elements}
        anchor_of = {e.id: e.on or f"-{e.id}" for e in spec.elements}
        for i, a in enumerate(solids):
            for b in solids[i + 1:]:
                if a.id in b.covers or b.id in a.covers:
                    continue  # an overlay (a stamp that covers)
                lock = next((x for x, y in ((a, b), (b, a)) if glyph.get(x.id) == "lock" and (
                    host_of.get(x.id) == y.id or anchor_of.get(x.id) == anchor_of.get(y.id))), None)  # (or what hangs with it)
                allow = LOCK_BITE_PX if lock is not None else OVERLAP_PX  # a lock touches what it locks, never bites it
                for sa in a.shapes:
                    hit = next((sb for sb in b.shapes if _gap_box(scr(sa), scr(sb)) < -allow
                                and not ("container" in (a.kind, b.kind) and _inlaid(sa, sb))), None)
                    if hit is not None:
                        key = ("overlap",) + tuple(sorted((a.id, b.id)))
                        mover, other = (a, b) if a.order < b.order else (b, a)
                        if lock is not None:  # the lock moves off the plate it bit (its host holds still)
                            mover, other = lock, (b if lock is a else a)
                        found.setdefault(key, Issue("overlap", st.name, mover.id, other.id, zoom=z,
                                                    push=_push(scr(_union(mover.shapes)), scr(_union(other.shapes))), msg=(
                            f"{st.name} {mover.id}: the lock bites into {other.id} (past {LOCK_BITE_PX}px); hang it off "
                            f"the edge of what it locks" if lock is not None else
                            f"{st.name} {a.id}: its shape overlaps {b.id}'s; move one apart (or, if one is meant to lie "
                            f"on the other, make it a stamp or give it covers)")))
                        break
        for fl in (p for p in placed.values() if p.kind in ("flow", "arrow") and not p.faint):
            for pts, half in fl.lines[:1]:
                spts = [scr((x, y, x, y))[:2] for x, y in pts]
                ends = _ends(spts)
                for s in solids:
                    for sh in s.shapes:
                        b = scr(sh)
                        inner = (b[0] + THROUGH_PX, b[1] + THROUGH_PX, b[2] - THROUGH_PX, b[3] - THROUGH_PX)
                        if not (inner[2] > inner[0] and inner[3] > inner[1]):
                            continue
                        at = [k for k, e in enumerate(ends) if _inside(e, b, 2)]
                        if at and s.kind != "token":
                            continue  # it ends in this part (a pipe into a tank's mouth): it connects to it
                        # a line that connects to an icon leaves from (or arrives at) its edge port: only its last
                        # PORT_PX may lie on the glyph (salad_back S6: the fund's pipe ran into the seat and across it)
                        path = spts
                        for k in at:  # tucked under a filled icon's edge is hidden: it may run to that edge, PORT_PX on;
                            # an open (line-drawn) icon hides nothing: the line must stop at its outline
                            depth = min(ends[k][0] - b[0], b[2] - ends[k][0], ends[k][1] - b[1], b[3] - ends[k][1])
                            path = _trim(path, k == 0, 0.0 if glyph.get(s.id) in OPEN_GLYPHS else max(0.0, depth) + PORT_PX)
                        open_hit = bool(at) and glyph.get(s.id) in OPEN_GLYPHS and _gap_line(b, spts, half * z) < 0
                        if open_hit or (len(path) >= 2 and _gap_line(inner, path, 0) <= 0):
                            msg = (f"{st.name} {fl.id}: the line runs through {s.id}, which it does not connect; move "
                                   f"{s.id} off its path or route the flow around it") if not at else (
                                f"{st.name} {fl.id}: the line runs into {s.id}'s icon and across it; a line leaves from "
                                f"(and arrives at) the edge of the part that faces the other end, not its glyph")
                            found.setdefault(("through", fl.id, s.id), Issue(
                                "through", st.name, s.id, fl.id, zoom=z, push=_push(b, _near_line(b, path, half * z)),
                                msg=msg))
                            break
        for p in placed.values():  # words or an icon under the burned-in caption, or on the chapter tag
            if p.faint or p.crop_ok:
                continue
            items = [(f"'{w.text}'", w.box) for w in (p.words if not p.covered else [])]
            if p.kind in SOLID + ("stamp", "beam") and p.content:  # salad_back u022/u137: the caption pill over the seat icon; a scale's base too
                items += [(f"its {p.kind}", sh) for sh in p.shapes]
            for what, box in items:
                b = scr(box)
                zone = _band_of(b)
                if zone and not (b[2] < 0 or b[0] > 1920 or b[3] < 0 or b[1] > 1080):
                    push = (0.0, BANDS[zone][1] - BAND_GAP_PX - b[3] - 6) if zone == "caption" else (0.0, BANDS[zone][3] - b[1] + 6)
                    where = (f"under the captions, or within {BAND_GAP_PX}px above them" if zone == "caption"
                             else "on the chapter tag")
                    found.setdefault(("band", p.id, zone), Issue("band", st.name, p.id, zoom=z, push=push, msg=(
                        f"{st.name} {p.id}: {what} sits {where}"
                        f"; keep the drawing between y {DRAW[1]:.0f} and {DRAW[3]:.0f} on screen (move it, or the focus)")))
                    break
        # a punch-in the planner may take in this state (a focus named after a part here): the drawing must stay out of
        # the caption band and whole in the frame on it too, not only at rest (salad_back u013/u020: a close-up on
        # Haupt cut the exchange's seal at the top and put the customers' seat under the captions)
        for fn, ff in spec.foci.items():
            if not isinstance(ff, list):
                continue
            if fn == name:  # the resting camera: cuts and bands have their own checks; an orphan has not
                bad = [p.id for p in placed.values() if not p.crop_ok and _orphaned(p, ff)]
            elif fn in placed and placed[fn].content:
                bad = camera_intruders(placed, ff)
            else:
                continue
            if bad:
                found.setdefault(("band", fn, "punch"), Issue("band", st.name, bad[0], fn, zoom=ff[2], msg=(
                    f"{st.name} {fn}: the punch-in on it (focus '{fn}') cuts {', '.join(bad[:3])} at the frame edge, puts "
                    f"it under the captions or the chapter tag, or shows a name without its icon or a line with no "
                    f"end; widen that focus to take them in, or drop it")))
        for p in placed.values():  # a shape the frame cuts (a plane with its nose off the top): the word rule never saw it
            if not p.shapes or not p.content or p.faint or p.crop_ok:
                continue
            b = scr(_union(p.shapes))
            over = max(-b[0], -b[1], b[2] - 1920, b[3] - 1080)
            seen_share = (max(0, min(b[2], 1920) - max(b[0], 0)) * max(0, min(b[3], 1080) - max(b[1], 0))
                          / max(1.0, (b[2] - b[0]) * (b[3] - b[1])))
            # a close-up may crop what it is not about, but not graze it; a scale's beam, post and base are one
            # assembly: cropping any of it (forever_scale el_brick_s1: the beam's arm and the post) is a cut
            wide = name.startswith("fit_") or name == "all" or p.kind == "beam"
            if CUT_SHAPE_PX < over and seen_share > 0 and (wide or (over <= GRAZE_PX and seen_share > 0.5)):
                found.setdefault(("cut", p.id), Issue("cut", st.name, p.id, zoom=z, push=_into(b), msg=(
                    f"{st.name} {p.id}: the frame cuts its shape ({round(over)}px off); bring it into the picture")))
        if name.startswith("fit_") or name == "all":
            for p in placed.values():  # a wide view shows every line whole (salad_back S6: a bend looped off the top)
                if p.kind not in ("flow", "arrow") or not p.lines or p.faint or p.crop_ok:
                    continue
                spts = [scr((x, y, x, y))[:2] for x, y in p.lines[0][0]]
                hz = p.lines[0][1] * z
                over = max(max(-x + hz, -y + hz, x + hz - 1920, y + hz - 1080) for x, y in spts)
                ends_in = all(0 <= x <= 1920 and 0 <= y <= 1080 for x, y in _ends(spts))  # else it leaves on purpose
                if over > CUT_SHAPE_PX and ends_in:
                    found.setdefault(("cut", p.id), Issue("cut", st.name, p.id, zoom=z, msg=(
                        f"{st.name} {p.id}: the line runs off the frame ({round(over)}px); bend it less, or route it "
                        f"inside the drawing")))
            for p in placed.values():
                if p.kind in ("flow", "arrow", "beam") or not (p.content or p.words) or p.crop_ok:
                    continue
                b = scr(p.box)
                if b[2] < 0 or b[0] > 1920 or b[3] < 0 or b[1] > 1080:
                    found.setdefault(("lost", p.id), Issue("lost", st.name, p.id, zoom=z, push=_into(b), msg=(
                        f"{st.name} {p.id}: it is on stage but outside the picture; bring it back near what it belongs to")))
    return list(found.values())


# ---------------------------------------------------------------- moments inside a change

LEAVE_S = 0.45  # an untimed exit's length; the state's other untimed changes start once it is done (TSX LEAVE_S)


def timeline(spec, state: str) -> dict[str, tuple[float, float]]:
    """When each element's change plays in `state` (seconds after the land, and its length), as SpineDiagram.tsx times
    it: timed changes at their `at`, untimed exits first (0.45 s), the other untimed changes one `stagger` apart in
    `order`. Only elements whose values change are listed."""
    from .diagram import NUM_KEYS, TEXT_KEYS, resolve
    names = spec.state_names()
    k = names.index(state)
    st = spec.states[k]
    a = resolve(spec, names[k - 1]) if k else None
    b = resolve(spec, state)
    order = list(st.order) + [e.id for e in spec.elements if e.id not in st.order]
    by = {e.id: e for e in spec.elements}
    out: dict[str, tuple[float, float]] = {}
    n = 0
    # the untimed changes wait for the untimed exits (salad u044: RECEIPTS came in over the fading "$37M LENT")
    clear = LEAVE_S if a is not None and any(i in b and a[i]["show"] == 1 and b[i]["show"] == 0 and "at" not in st.set.get(i, {})
                                             for i in order) else 0.0
    for i in order:
        if i not in b:
            continue
        ch = st.set.get(i, {})
        moved = a is None or any(a[i][x] != b[i][x] for x in NUM_KEYS + TEXT_KEYS)
        if not moved:
            continue
        leaving = a is not None and a[i]["show"] == 1 and b[i]["show"] == 0
        if "at" in ch:
            at = float(ch["at"])
        elif leaving:
            at = 0.0
        else:
            at = clear + n * (min(0.12, st.stagger) if a is None else st.stagger)
            n += 1
        e = by[i]
        dur = float(ch["dur"]) if "dur" in ch else LEAVE_S if leaving else 0.5 if (e.drop and a is not None and a[i]["show"] == 0) else 0.9
        out[i] = (at, dur)
    return out


def moment_table(spec, state: str, t: float) -> dict:
    """Every element's values `t` seconds after the land of `state` (the previous state's values where a change has
    not begun, the new ones where it has ended, in between: numbers eased linearly, words switched half way). Keys a
    '*' change sets (the whole drawing greys) follow its own timing."""
    from .diagram import NUM_KEYS, TEXT_KEYS, resolve
    names = spec.state_names()
    k = names.index(state)
    b = resolve(spec, state)
    if not k:
        return b
    a = resolve(spec, names[k - 1])
    tl = timeline(spec, state)
    star = spec.states[k].set.get("*", {})
    s_at, s_dur = float(star.get("at", 0)), float(star.get("dur", 0.9))
    out = {}
    for i, new in b.items():
        old = a[i]
        v = dict(new)
        if i in tl:
            at, dur = tl[i]
            own = spec.states[k].set.get(i, {})
            for key in NUM_KEYS + TEXT_KEYS:
                if old[key] == new[key]:
                    continue
                t0, d = (s_at, s_dur) if key in star and key not in own else (at, dur)
                r = min(1.0, max(0.0, (t - t0) / max(d, 1e-3)))
                if key in TEXT_KEYS:
                    v[key] = new[key] if r >= 0.5 else old[key]
                else:
                    v[key] = float(old[key]) + (float(new[key]) - float(old[key])) * r
        out[i] = v
    return out


def _members(spec, gid: str) -> set[str]:
    out = {gid}
    for _ in range(6):
        out |= {e.id for e in spec.elements if e.parent in out}
    return out


def _frame_of(spec, eid: str) -> str | None:
    """The outermost group an element is drawn in (None: the world)."""
    e = spec.element(eid)
    seen = 0
    while e is not None and e.parent and seen < 8:
        e = spec.element(e.parent)
        seen += 1
    return e.id if e is not None and e.kind == "group" else None


LINE_STACK = 1.0        # ...and stepped one under the other, a full cap height between them
LINE_GAP = 3.0          # two actors' names on one baseline need this many cap heights between them (salad_back S1:
#                         HAUPT and EXCHANGE, 2.0 cap heights apart, still read as one name)


def _centre(b: Box) -> tuple[float, float]:
    return (b[0] + b[2]) / 2, (b[1] + b[3]) / 2


def _name_words(p: Placed, glyph: str | None) -> list[Word]:
    """The words that name an actor: a part's label, or a doc's own name printed under it."""
    if p.kind not in SOLID or p.faint or p.muted or p.covered:
        return []
    return [w for w in p.words if w.role == "label" or (glyph == "doc" and w.role in ("text", "sub"))]


def attachment_issues(spec) -> list[Issue]:
    """Hard rules on what belongs together:
    - `host`: a stamp stays on what it is stamped on (its `on`, else the part under its middle when it lands): its
      middle must lie inside that part's shape in every state they share. A stamp lifted off its host says nothing
      (salad_back S7: SUSPENDED floated between HAUPT and DEFERRED). Move the host, or the parts around it, or make
      the stamp smaller; never the stamp alone.
    - `line`: the names of two different actors must not read as one line of text: side by side (their heights
      overlap at all) they keep LINE_GAP cap heights apart (salad_back S1: 'HAUPT EXCHANGE'; S6/S7: 'RESCUE FUND
      EXCHANGE', baselines 15px apart)."""
    spec = _compiled(spec)
    found: dict[tuple, Issue] = {}
    glyph = {e.id: e.glyph for e in spec.elements}
    hosts: dict[str, str] = {}
    for e in spec.elements:
        if e.kind == "stamp" and e.on and ":" not in e.on:
            hosts[e.id] = e.on
    for st in spec.states:
        name, f = camera_of(spec, st)
        z = f[2]
        scr = lambda b: to_screen(b, f)  # noqa: E731
        placed = layout(spec, st.name)
        for p in placed.values():
            if p.kind != "stamp" or p.faint or not p.shapes:
                continue
            c = _centre(_union(p.shapes))
            if p.id not in hosts:  # the part under its middle where it first lands is its host
                under = [q for q in placed.values() if q.id != p.id and _solid(q) and q.kind != "stamp"
                         and any(_inside(c, sh, 0) for sh in q.shapes)]
                area = lambda q: (_union(q.shapes)[2] - _union(q.shapes)[0]) * (_union(q.shapes)[3] - _union(q.shapes)[1])  # noqa: E731
                hosts[p.id] = min(under, key=area).id if under else ""  # the smallest: the brick, not the tank behind it
                continue
            host = placed.get(hosts[p.id])
            if not hosts[p.id] or host is None or not host.shapes or host.faint:
                continue
            hb = _union(host.shapes)
            if not _inside(c, hb, 0):
                tgt = _centre(hb)
                sc, st_ = scr((c[0], c[1], c[0], c[1])), scr((tgt[0], tgt[1], tgt[0], tgt[1]))
                found.setdefault(("host", p.id), Issue(
                    "host", st.name, p.id, host.id, zoom=z, push=(st_[0] - sc[0], st_[1] - sc[1]), msg=(
                        f"{st.name} {p.id}: the stamp has left {host.id}, the part it is stamped on (its middle is off "
                        f"{host.id}'s shape); a stamp stays on its host: move {host.id} or the parts around it, or make "
                        f"the stamp smaller, never the stamp alone")))
        names = [(p, w, scr(w.box), w.px * p.gscale * z * CAP_H.get(w.font, 0.7)) for p in placed.values() for w in _name_words(p, glyph.get(p.id))]
        for i, (pa, wa, ba, ca) in enumerate(names):
            for pb, wb_, bb, cb in names[i + 1:]:
                if pa.id == pb.id:
                    continue
                cap = max(ca, cb)
                vgap = max(bb[1] - ba[3], ba[1] - bb[3])
                if vgap >= LINE_STACK * cap:
                    continue  # clearly one above the other: two lines
                # side by side, or stepped down by less than a line (salad_back S6/S7: 'RESCUE FUND' over 'EXCHANGE',
                # 19px between them and their ends overlapping, read 'RESCUE FUND EXCHANGE')
                gap = max(bb[0] - ba[2], ba[0] - bb[2])
                if gap >= LINE_GAP * cap:
                    continue
                left = ba[0] <= bb[0]
                need_x = LINE_GAP * cap - gap + 2
                need_y = LINE_STACK * cap - vgap + 2
                push = (-need_x if left else need_x, 0.0) if need_x <= need_y else \
                    (0.0, -need_y if _centre(ba)[1] <= _centre(bb)[1] else need_y)
                found.setdefault(("line",) + tuple(sorted((pa.id, pb.id))), Issue(
                    "line", st.name, pa.id, pb.id, zoom=z, push=push, msg=(
                        f"{st.name} {pa.id}: '{wa.text}' and {pb.id}'s '{wb_.text}' sit {max(gap, 0):.0f}px apart side by side, {max(vgap, 0):.0f}px apart in height, "
                        f"and read as one line ('{wa.text if left else wb_.text} {wb_.text if left else wa.text}'); "
                        f"keep different parts' names {LINE_GAP:g} cap heights apart side by side, or a cap height apart in height")))
    return list(found.values())


CROSS_PX = 40.0         # two lines may cross, but not this near (screen) to an arrowhead, a stamp or a word
CROSS_STAMP_PX = 80.0   # ... and this far from a stamp (salad_back S6/S7: a crossing 50px from SUSPENDED read as crowded)


def _seg_cross(p1, p2, q1, q2) -> tuple[float, float] | None:
    """Where segment p1-p2 crosses segment q1-q2, if it does."""
    d = (p2[0] - p1[0]) * (q2[1] - q1[1]) - (p2[1] - p1[1]) * (q2[0] - q1[0])
    if abs(d) < 1e-9:
        return None
    t = ((q1[0] - p1[0]) * (q2[1] - q1[1]) - (q1[1] - p1[1]) * (q2[0] - q1[0])) / d
    u = ((q1[0] - p1[0]) * (p2[1] - p1[1]) - (q1[1] - p1[1]) * (p2[0] - p1[0])) / d
    return (p1[0] + t * (p2[0] - p1[0]), p1[1] + t * (p2[1] - p1[1])) if 0 <= t <= 1 and 0 <= u <= 1 else None


def crossings(a: list[tuple[float, float]], b: list[tuple[float, float]]) -> list[tuple[float, float]]:
    return [c for p1, p2 in zip(a, a[1:], strict=False) for q1, q2 in zip(b, b[1:], strict=False)
            if (c := _seg_cross(p1, p2, q1, q2)) is not None]


def heads(spec, p: Placed, pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Where a flow draws its arrowhead (mirrors SpineDiagram.tsx Flow): a pipe's chevron at its middle, an arrow's
    head at its end; dots and glyph streams have none."""
    e = spec.element(p.id)
    style = e.style or ("arrow" if e.kind == "arrow" else "pipe")
    return [pts[len(pts) // 2]] if style == "pipe" else [pts[-1]] if style == "arrow" else []


def crossing_issues(spec) -> list[Issue]:
    """Hard: two lines may cross, but not within CROSS_PX of an arrowhead (either line's), a stamp or a word: there a
    crossing reads as one line feeding the other, or scratches out what is written (salad_back S6/S7: the rescue fund's
    pipe crossed the Haupt-to-banks pipe on its chevron and grazed SUSPENDED). Lines that meet at a shared end (two
    pipes into one port) are not a crossing."""
    spec = _compiled(spec)
    found: dict[tuple, Issue] = {}
    for st in spec.states:
        name, f = camera_of(spec, st)
        z = f[2]
        placed = layout(spec, st.name)
        scr = lambda b: to_screen(b, f)  # noqa: E731
        flows = [(p, [scr((x, y, x, y))[:2] for x, y in p.lines[0][0]], p.lines[0][1] * z) for p in placed.values()
                 if p.kind in ("flow", "arrow") and p.lines and not p.faint and not p.muted]
        marks = [(q.id, "the stamp", scr(_union(q.shapes))) for q in placed.values() if q.kind == "stamp" and q.shapes and not q.faint]
        marks += [(q.id, f"the words '{w.text}'", scr(w.box)) for q in placed.values() if not (q.faint or q.muted or q.covered)
                  for w in q.words if w.role != "tag"]
        for pf, lf, hf in flows:  # a line never runs over a stamp, away from its own ends (salad_back S6: the fund's
            # pipe dodged the crossing rule by slipping over SUSPENDED's corner where the row pipe starts)
            mid = [pt for pt in lf if min(math.hypot(pt[0] - e[0], pt[1] - e[1]) for e in _ends(lf)) > CROSS_PX]
            for mid_id, what, b in marks:
                if what != "the stamp" or len(mid) < 2 or any(_gap_box((e[0], e[1], e[0], e[1]), b) < 0 for e in _ends(lf)):
                    continue  # it leaves from (or arrives at) the part the stamp is on: under its edge is its port
                hosts = set(placed[mid_id].covers) | {(spec.element(mid_id).on or "").split(":")[0]}
                inner = [(x0 + (x1 - x0) / 8, y0 + (y1 - y0) / 8, x1 - (x1 - x0) / 8, y1 - (y1 - y0) / 8)
                         for h in hosts if h in placed for x0, y0, x1, y1 in (scr(sh) for sh in placed[h].shapes)]
                if any(_gap_line(ib, mid, 1) < 0 for ib in inner):
                    continue  # the line runs through the middle of the part the stamp marks (a pipe through its station)
                if _gap_line(b, mid, hf) < 0:
                    found.setdefault(("over", pf.id, mid_id), Issue("cross", st.name, pf.id, mid_id, zoom=z, msg=(
                        f"{st.name} {pf.id}: the line runs over the stamp of {mid_id}; route it clear of stamps "
                        f"(bend it, or move what it leaves from)")))
        def shared(c) -> bool:  # both end here: two pipes into one port, not a crossing
            return any(math.hypot(c[0] - e[0], c[1] - e[1]) < 30 for e in _ends(la)) and \
                any(math.hypot(c[0] - e[0], c[1] - e[1]) < 30 for e in _ends(lb))
        for i, (pa, la, ha) in enumerate(flows):
            for pb, lb, hb in flows[i + 1:]:
                for (fx, lx, _hx), (fy, ly, hy) in (((pa, la, ha), (pb, lb, hb)), ((pb, lb, hb), (pa, la, ha))):
                    # a line that arrives on another reads as feeding it (salad_back S6: the fund's pipe stopped on the
                    # row's chevron); one that leaves from another's middle is a branch (ep01's sweep off the inflow)
                    for e in _ends(lx)[1:]:
                        if shared(e) or _gap_line((e[0], e[1], e[0], e[1]), ly, hy) >= MIN_GAP_PX:
                            continue
                        found.setdefault(("cross",) + tuple(sorted((pa.id, pb.id))), Issue(
                            "cross", st.name, fx.id, fy.id, zoom=z, msg=(  # the line that arrives is the one to bend
                                f"{st.name} {fx.id}: it arrives on {fy.id}'s line, as if it fed it; end it at its own part, "
                                f"clear of other lines (bend it, or move what it leaves from)")))
                for c in crossings(la, lb):
                    if shared(c) or any(math.hypot(c[0] - e[0], c[1] - e[1]) < 8 for e in _ends(la) + _ends(lb)):
                        continue  # a line that starts on another is a branch, one that ends on it is the arrive rule's
                    why = None
                    for fl, ln in ((pa, la), (pb, lb)):
                        for h in heads(spec, fl, ln):
                            if math.hypot(c[0] - h[0], c[1] - h[1]) < CROSS_PX:
                                why = f"{fl.id}'s arrowhead"
                    if why is None:
                        for mid, what, b in marks:
                            if _gap_box((c[0], c[1], c[0], c[1]), b) < (CROSS_STAMP_PX if what == "the stamp" else CROSS_PX):
                                why = f"{what} of {mid}"
                                break
                    if why is None:
                        continue
                    names = [x.name for x in spec.states]
                    late = lambda q: (names.index(spec.element(q.id).enter) if spec.element(q.id).enter in names else 0, q.order)  # noqa: E731
                    mover, other = (pa, pb) if late(pa) > late(pb) else (pb, pa)  # the line that came later bends
                    found.setdefault(("cross",) + tuple(sorted((pa.id, pb.id))), Issue(
                        "cross", st.name, mover.id, other.id, zoom=z, msg=(
                            f"{st.name} {mover.id}: it crosses {other.id} too near {why} (under {CROSS_PX:.0f}px from an arrowhead "
                            f"or a word, {CROSS_STAMP_PX:.0f}px from a stamp); lines may cross, but clear of arrowheads, stamps and words: bend one (its via) or move what it leaves from")))
    return list(found.values())


def entrance_issues(spec) -> list[Issue]:
    """Hard: what enters must not land on what is still there. A part (or a group: a miniature scale) that enters while
    another part has not yet moved away is drawn over it for the seconds in between (forever_scale S8: the Vroom
    miniature arrived at 2.0 s over the AAirpass brick, which only swung down when the main chain was cut at 4.4 s).
    Measured at the moment each entrance lands (`moment_table`), the scales tipped by the weights on their pans then:
    the entering parts' shapes must not overlap another part's, and no word may be hidden under a shape."""
    spec = _compiled(spec)
    found: dict[tuple, Issue] = {}
    names = spec.state_names()
    for k, st in enumerate(spec.states):
        if not k:
            continue
        name, f = camera_of(spec, st)
        z = f[2]
        tl = timeline(spec, st.name)
        before = resolve_show(spec, names[k - 1])
        # every part that enters, at its own landing (a group's members land on their own clocks)
        tops = [i for i in tl if not before.get(i)]
        rest0 = None
        for eid in tops:  # a stamp slams in from 1.8x its size: its word must not pass over other words on the way
            if spec.element(eid).kind != "stamp":
                continue
            at, dur = tl[eid]
            rest0 = rest0 or layout(spec, st.name)
            for u in (0.17, 0.25, 0.35, 0.5, 0.7):
                t = at + u * max(dur, 0.05)
                vals = moment_table(spec, st.name, t)
                vals[eid] = {**vals[eid], "show": 1.0}  # drawn from a third of the way in (opacity 3x its show)
                placed = layout(spec, st.name, vals=vals)
                a = placed.get(eid)
                if a is None or not a.words:
                    continue
                land = 1.8 + (1.0 - 1.8) * (1 - (1 - u) ** 3)  # SpineDiagram.tsx Stamp: lerp(1.8, 1, easeOut(show))
                cx, cy = _centre(_union(a.shapes) or a.box)
                # its word and its plate (drawn 90% opaque: what passes under it is blotted out)
                wb = [(cx + (b[0] - cx) * land, cy + (b[1] - cy) * land, cx + (b[2] - cx) * land,
                       cy + (b[3] - cy) * land) for b in [w.box for w in a.words] + a.shapes]
                hit = next(((b, ow) for b in placed.values() if b.id != eid and not (b.faint or b.muted or b.covered)
                            and eid not in b.covers and (b.id not in a.covers or b.hushed) for ow in b.words if ow.role != "tag"
                            and any(_gap_box(to_screen(x, f), to_screen(ow.box, f)) < 0 for x in wb)), None)
                if hit and _clear_at_rest(rest0, eid, hit[0].id, f):
                    found.setdefault(("flight", eid, hit[0].id, st.name), Issue(
                        "enter", st.name, eid, hit[0].id, zoom=z, ratio=t, msg=(
                            f"{st.name} {eid}: as it slams in (at {t:.1f}s, {land:.1f}x its size) it runs over "
                            f"'{hit[1].text}' of {hit[0].id}; place it further from {hit[0].id}'s words, or time it "
                            f"before {hit[0].id}'s words arrive")))
                    break
        for eid in tops:
            at, dur = tl[eid]
            t = at + dur
            if all(t >= x[0] + x[1] - 1e-6 for x in tl.values()):
                continue  # it lands last: the rest are already where the state leaves them (the rest rules)
            placed = layout(spec, st.name, vals=moment_table(spec, st.name, t))
            rest = layout(spec, st.name)
            mine = _members(spec, eid) if spec.element(eid).kind == "group" else {eid}
            mine = {i for i in mine if i in placed}
            for aid in mine:
                a = placed[aid]
                for b in placed.values():
                    if b.id in mine or b.faint or a.faint:
                        continue
                    if aid in b.covers or b.id in a.covers:
                        continue
                    hit = None
                    # solid parts and scales (an overlay stamp may lie on things: only words under it count)
                    sa_list = a.shapes if a.kind in SOLID + ("beam",) else []
                    sb_list = b.shapes if b.kind in SOLID + ("beam",) else []
                    if _related(spec, aid, b.id):
                        sa_list = sb_list = []
                    for sa in sa_list:
                        hit = next((sb for sb in sb_list if _gap_box(to_screen(sa, f), to_screen(sb, f)) < -OVERLAP_PX
                                    and not ("container" in (a.kind, b.kind) and _inlaid(sa, sb))), None)
                        if hit is not None:
                            break
                    words = [] if hit is not None else [
                        (w, sh) for x, y in ((a, b), (b, a)) if not x.muted and not x.covered
                        for w in x.words for sh in y.shapes if not (w.backed and y.order < x.order)
                        and not _related(spec, x.id, y.id) and _gap_box(to_screen(w.box, f), to_screen(sh, f)) < 0]
                    if (hit is not None or words) and _clear_at_rest(rest, aid, b.id, f):
                        what = f"the words '{words[0][0].text}' run under a shape" if words else "their shapes overlap"
                        found.setdefault(("enter", eid, b.id, st.name), Issue(
                            "enter", st.name, eid, b.id, zoom=z, ratio=t, msg=(
                                f"{st.name} {eid}: it lands at {t:.1f}s on {b.id}, which is still there then ({what}); "
                                f"time it after {b.id} has moved (its `at`), or place it clear of where {b.id} was")))
                        break
    return list(found.values())


def _clear_at_rest(rest: dict[str, Placed], a: str, b: str, f: list[float]) -> bool:
    """Two parts that are apart once the state has settled (an entrance check reports only what the rest rules cannot
    see: a clash that exists only while the change plays)."""
    if a not in rest or b not in rest:
        return True
    pa, pb = rest[a], rest[b]
    for x, y in ((pa, pb), (pb, pa)):
        for sh in y.shapes:
            sb = to_screen(sh, f)
            if any(_gap_box(to_screen(s2, f), sb) < 0 for s2 in x.shapes if x.kind in SOLID + ("beam",) and y.kind in SOLID + ("beam",)):
                return False
            if any(_gap_box(to_screen(w.box, f), sb) < 0 for w in x.words):
                return False
    return True


def resolve_show(spec, state: str) -> dict[str, bool]:
    from .diagram import resolve
    return {i: float(v["show"]) >= 0.5 for i, v in resolve(spec, state).items()}


def _related(spec, a: str, b: str) -> bool:
    """Parts drawn on one another by design: one sits on the other (`on` chain), or both hang on one scale."""
    def chain(i: str) -> set[str]:
        out, e, n = set(), spec.element(i), 0
        while e is not None and e.on and n < 10:
            ref = e.on.split(":")[0]
            out.add(ref)
            e = spec.element(ref)
            n += 1
        return out
    ea, eb = spec.element(a), spec.element(b)
    if ea is None or eb is None:
        return False
    ca, cb = chain(a), chain(b)
    if b in ca or a in cb or (ca & cb):
        return True
    # a part and the scale of its own frame (a gauge on the pillar, a card under the pivot)
    if "beam" in (ea.kind, eb.kind) and _frame_of(spec, a) == _frame_of(spec, b):
        return True
    return False


# ---------------------------------------------------------------- composition: a drawing that holds the frame

COMP_GRID = (48, 24)   # cells over the drawing area (40 x 33 px)
HOLE_DRAW_MAX = 0.22   # the largest empty rectangle, as a share of the drawing area (salad_back S1-S6: 0.22-0.35;
                       # the worked examples: 0.07-0.18)
QUAD_MIN = 0.08        # every quarter of the drawing area holds at least this share of drawn cells (salad: 0.01-0.07;
                       # the examples: 0.19-0.34): no empty quadrant
CENTRE_MAX = (0.12, 0.16)  # the drawn cells' centroid, off the drawing area's centre (share of its width, height)


def coverage(placed: dict[str, Placed], f: list[float], area: Box = DRAW) -> list[list[bool]]:
    """Which cells of the drawing area hold something drawn (a shape, a word, a line) at camera `f`."""
    gw, gh = COMP_GRID
    x0, y0, x1, y1 = area
    cw, ch = (x1 - x0) / gw, (y1 - y0) / gh
    grid = [[False] * gw for _ in range(gh)]
    for p in placed.values():
        if p.faint:
            continue
        boxes = [to_screen(b, f) for b in p.shapes] + [to_screen(w.box, f) for w in p.words if not p.muted and not p.covered]
        for pts, half in p.lines:
            dense = []
            for (ax, ay), (bx, by_) in zip(pts, pts[1:], strict=False):  # a beam is two points: sample along it
                n = max(1, int(math.hypot(bx - ax, by_ - ay) * f[2] / (0.5 * cw)))
                dense += [(ax + (bx - ax) * k / n, ay + (by_ - ay) * k / n) for k in range(n)]
            boxes += [to_screen((x - half, y - half, x + half, y + half), f) for x, y in dense + pts[-1:]]
        for b in boxes:
            if b[2] < x0 or b[0] > x1 or b[3] < y0 or b[1] > y1:
                continue
            i0, i1 = max(0, int((b[0] - x0) // cw)), min(gw - 1, int((b[2] - x0) // cw))
            j0, j1 = max(0, int((b[1] - y0) // ch)), min(gh - 1, int((b[3] - y0) // ch))
            for j in range(j0, j1 + 1):
                for i in range(i0, i1 + 1):
                    grid[j][i] = True
    return grid


@dataclass
class Composition:
    cover: float     # share of the drawing area's cells with something drawn
    cx: float        # the drawn cells' centroid off the centre, as a share of the area's width (+ right)
    cy: float        # ... and height (+ down)
    hole: float      # the largest empty rectangle, as a share of the area
    quad: float      # the emptiest quarter's drawn share
    hole_box: Box    # that rectangle (screen)


def composition(placed: dict[str, Placed], f: list[float], area: Box = DRAW) -> Composition:
    """How a wide view holds the frame: coverage, balance, the largest hole and the emptiest quarter."""
    g = coverage(placed, f, area)
    gw, gh = COMP_GRID
    cells = [(i, j) for j, row in enumerate(g) for i, v in enumerate(row) if v]
    n = len(cells)
    cx = (sum(i for i, _ in cells) / n / (gw - 1) - 0.5) if n else 0.0
    cy = (sum(j for _, j in cells) / n / (gh - 1) - 0.5) if n else 0.0
    quads = []
    for qi, qj in ((0, 0), (1, 0), (0, 1), (1, 1)):
        sub = [g[j][i] for j in range(qj * gh // 2, (qj + 1) * gh // 2) for i in range(qi * gw // 2, (qi + 1) * gw // 2)]
        quads.append(sum(sub) / len(sub))
    # the largest empty rectangle, and where it is
    best, where = 0, (0, 0, 0, 0)
    h = [0] * gw
    for j, row in enumerate(g):
        h = [0 if occ else hh + 1 for occ, hh in zip(row, h, strict=True)]
        stack: list[int] = []
        for i, hh in enumerate(h + [0]):
            while stack and h[stack[-1]] >= hh:
                top = h[stack.pop()]
                left = stack[-1] + 1 if stack else 0
                if top * (i - left) > best:
                    best, where = top * (i - left), (left, j - top + 1, i, j + 1)
            stack.append(i)
    cw, ch = (area[2] - area[0]) / gw, (area[3] - area[1]) / gh
    hb = (area[0] + where[0] * cw, area[1] + where[1] * ch, area[0] + where[2] * cw, area[1] + where[3] * ch)
    return Composition(n / (gw * gh), cx, cy, best / (gw * gh), min(quads), hb)


def composition_issue(state: str, c: Composition, z: float) -> Issue | None:
    """A wide view that leaves a hole, an empty quarter or its weight off to one side (the measured targets above)."""
    why = []
    if c.hole > HOLE_DRAW_MAX:
        why.append(f"one empty rectangle covers {c.hole:.0%} of it (max {HOLE_DRAW_MAX:.0%})")
    if c.quad < QUAD_MIN:
        why.append(f"a quarter of it is all but empty ({c.quad:.0%} drawn, min {QUAD_MIN:.0%})")
    if abs(c.cx) > CENTRE_MAX[0] or abs(c.cy) > CENTRE_MAX[1]:
        why.append(f"its weight sits off centre ({c.cx:+.0%} across, {c.cy:+.0%} down; max {CENTRE_MAX[0]:.0%}, {CENTRE_MAX[1]:.0%})")
    if not why:
        return None
    hb = c.hole_box
    toward = ((hb[0] + hb[2]) / 2 - (DRAW[0] + DRAW[2]) / 2, (hb[1] + hb[3]) / 2 - (DRAW[1] + DRAW[3]) / 2)
    return Issue("compose", state, push=toward, ratio=c.hole, zoom=z, msg=(
        f"{state}: the drawing does not hold the frame: {'; '.join(why)}; spread the parts across the frame "
        "(a side part into the empty side, stations in two rows), or fewer, larger parts"))


def balance_camera(placed: dict[str, Placed], box: Box, f: list[float], area: Box = DRAW) -> list[float]:
    """A fitted camera nudged, within the slack the fit leaves, so the drawing's weight (its drawn cells' centroid) sits
    on the area's centre rather than its bounding box: a heavy left half and one small part far right read as a
    lopsided frame even when the box is centred."""
    z = f[2]
    sb = to_screen(box, f)
    c = composition(placed, f, area)
    # sideways by its weight; up and down by its box, centred, so a drawing with room to spare never hugs the band
    # over the captions with the space above it empty (BAND_GAP_PX is a floor, not where it rests)
    want = (-c.cx * (area[2] - area[0]), (area[1] + area[3]) / 2 - (sb[1] + sb[3]) / 2)
    lo = (area[0] - sb[0], area[1] - sb[1])
    hi = (area[2] - sb[2], area[3] - sb[3])
    dx = max(min(want[0], hi[0]), lo[0]) if lo[0] <= hi[0] else 0.0
    dy = max(min(want[1], hi[1]), lo[1]) if lo[1] <= hi[1] else 0.0
    return [round(f[0] - dx / z, 1), round(f[1] - dy / z, 1), f[2]]


LOPSIDED_OFF = 0.12      # the drawing's ink centroid this far (share of the frame's width) off centre is lopsided...
LOPSIDED_MARGIN = 2.5    # ... and so is one side's empty margin this many times the other's
LIT_WEIGHT = 2.0         # a lit part (the state's accent, a part lit toward it, a spotlit actor) weighs this much more
THIRDS_PX = 0.08 * 1920  # a lit subject this near a third line, the drawing leaning its way, is a thirds placement
REST_PULL = (1.0,)  # zooms a resting camera may try to balance the drawing; it never pulls out (that shrinks words into `small`)


def balance(placed: dict[str, Placed], f: list[float], lit=()) -> tuple[float, float, float]:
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
    u = _union(bs)
    if u is None or w <= 0:
        return 0.0, 0.0, 0.0
    return (cx / w - 960) / 1920, u[0], 1920 - u[2]


INK_SHAPE, INK_WORD, INK_LINE = 0.35, 0.6, 1.0  # the share of a shape's box, a word's box, a line's run that is ink
INK_LIT, INK_DIM = 1.3, 0.9  # a lit part's ink (its colour on the dark ground), a dimmed part's (still drawn, greyed)
INK_KIND = {"token": 0.9, "beam": 0.06}  # a token's glyph is filled (a card, a brick); a scale's truss and post are lines


def ink_grid(placed: dict[str, Placed], f: list[float], lit=(), dim=(), cell: int = 40) -> dict:
    """The drawing's ink on camera `f` as geometry_qc reads a rendered frame's `balance` grid ({cell, w, m: [[i,
    weight]]}, weights in ink px): icons, words and lines at their ink share (INK_*), lit parts INK_LIT times,
    dimmed parts INK_DIM times; faint and fallen parts are not drawn. Calibrated on 22 rendered ep02 and salad frames
    (geometry_qc's own grid) and 26 of their r10 versions: 34 of 48 verdicts agree (the renders lean higher)."""
    gw, gh = 1920 // cell, 1080 // cell
    m: dict[int, float] = {}
    lit, dim = set(lit), set(dim)

    def put(b: Box, k: float) -> None:
        b = (max(0.0, b[0]), max(0.0, b[1]), min(1920.0, b[2]), min(1080.0, b[3]))
        if b[2] <= b[0] or b[3] <= b[1]:
            return
        for j in range(int(b[1] // cell), min(gh - 1, int(b[3] // cell)) + 1):
            for i in range(int(b[0] // cell), min(gw - 1, int(b[2] // cell)) + 1):
                ov = (min(b[2], (i + 1) * cell) - max(b[0], i * cell)) * (min(b[3], (j + 1) * cell) - max(b[1], j * cell))
                if ov > 0:
                    m[j * gw + i] = m.get(j * gw + i, 0.0) + k * ov
    for p in placed.values():
        if p.faint or not (p.content or p.words):
            continue
        k = INK_LIT if p.id in lit else INK_DIM if p.id in dim else 1.0
        for b in p.shapes:
            put(to_screen(b, f), k * INK_KIND.get(p.kind, INK_SHAPE))
        for w in p.words:
            if not (p.covered or p.muted):
                put(to_screen(w.box, f), k * INK_WORD)
        for pts, half in p.lines:
            for (x0, y0), (x1, y1) in zip(pts, pts[1:], strict=False):
                a, b = to_screen((x0, y0, x0, y0), f), to_screen((x1, y1, x1, y1), f)
                n = max(1, int(math.hypot(b[0] - a[0], b[1] - a[1]) // (cell / 2)))
                t = max(1.0, 2 * half * f[2])
                for q in range(n):
                    x, y = a[0] + (b[0] - a[0]) * (q + 0.5) / n, a[1] + (b[1] - a[1]) * (q + 0.5) / n
                    put((x - t / 2, y - cell / 4, x + t / 2, y + cell / 4), k * INK_LINE * min(1.0, t / cell))
    return {"cell": cell, "w": gw, "m": [[i, round(v, 4)] for i, v in sorted(m.items())]}


def ink_lean(placed: dict[str, Placed], f: list[float], lit=(), dim=(), k: float = 1.0) -> tuple[bool, dict | None]:
    """geometry_qc's `lopsided` verdict (its balance_stats and thresholds, one set of numbers) on the drawing as the
    layout model draws it on camera `f`: (lopsided, stats). The caption band's top is the foot, as on screen."""
    from studio.editorial import geometry_qc as G
    st = G.balance_stats(ink_grid(placed, f, lit, dim), (0.0, 0.0, 1920.0, 1080.0), DRAW[3] + BAND_GAP_PX)
    if not st or st["mass"] < G.BALANCE_MIN_MASS:
        return False, st
    if abs(st["dx"]) > G.BALANCE_OFF * k or abs(st["dy"]) > G.BALANCE_OFF * k:
        return True, st
    m, W = st["margins"], 1920.0
    for a, b in (("left", "right"), ("right", "left")):
        if m[b] >= G.BALANCE_EDGE and m[a] >= G.BALANCE_MARGIN_MIN * W and m[a] >= G.BALANCE_MARGIN * m[b]:
            return True, st
    return False, st


def _lopsided(off: float, left: float, right: float) -> bool:
    return abs(off) > LOPSIDED_OFF or max(left, right) > LOPSIDED_MARGIN * max(min(left, right), 1.0)


def _thirds(placed: dict[str, Placed], f: list[float], lit, off: float, left: float | None = None,
            right: float | None = None) -> bool:
    """A lit subject set on a third line, the drawing leaning its way: a deliberate placement, not a mis-framing.
    A drawing lopsided by its empty margins alone, crowding the edge away from the subject, is no thirds framing
    (salad S3: Friday at x 640, the weight 3% left, the margins 475px left and 172px right; geometry_qc agrees)."""
    u = _union([to_screen(b, f) for i in lit if i in placed for b in placed[i].shapes])
    if u is None:
        return False
    x = (u[0] + u[2]) / 2
    if left is not None and right is not None and abs(off) <= LOPSIDED_OFF and (x - 960) * (left - right) < 0:
        return False  # lopsided by its margins alone, and they lean away from the subject
    return any(abs(x - t) <= THIRDS_PX and (x - 960) * off > 0 for t in (640.0, 1280.0))


def state_lit(spec, state: str) -> set[str]:
    from .diagram import resolve
    st = next(x for x in spec.states if x.name == state)
    return {i for i, v in resolve(spec, state).items() if v["show"] and (i == st.accent or float(v["lit"]) >= 0.5)}


def rest_camera(placed: dict[str, Placed], box: Box, lit=()) -> list[float]:
    """A wide state's resting camera: fitted to its drawn bounds and nudged by weight (balance_camera); when that
    still leaves the drawing lopsided (balance), the sideways place within the fit's slack, pulling out as far as
    REST_PULL, that balances it best, its weight and its margins together (salad S3: the tank's weight held the drawing against the right
    edge, 291px empty on the left, 96px on the right)."""
    f = balance_camera(placed, box, fit_box(box, DRAW))
    off, l, r = balance(placed, f, lit)
    if not _lopsided(off, l, r) or _thirds(placed, f, lit, off, l, r):
        return f
    for pull in REST_PULL:
        z = round(f[2] * pull, 3)
        sb = to_screen(box, [f[0], f[1], z])
        lo, hi = DRAW[0] - sb[0], DRAW[2] - sb[2]  # screen shifts that keep the box in the drawing area
        if lo > hi:
            continue
        dy = (DRAW[1] + DRAW[3]) / 2 - (sb[1] + sb[3]) / 2
        best = None
        n = 24
        for k in range(n + 1):
            dx = lo + (hi - lo) * k / n
            g = [round(f[0] - dx / z, 1), round(f[1] - dy / z, 1), z]
            o2, l2, r2 = balance(placed, g, lit)
            if not _lopsided(o2, l2, r2):
                d = max(abs(o2) / LOPSIDED_OFF, max(l2, r2) / max(min(l2, r2), 1.0) / LOPSIDED_MARGIN)
                if best is None or d < best[0]:
                    best = (d, g)
        if best is not None:
            return best[1]
    return f


def lopsided_issues(spec) -> list["Issue"]:
    """A camera that leaves the drawing lopsided (balance): its ink centroid over LOPSIDED_OFF of the width off centre,
    or one side's empty margin LOPSIDED_MARGIN times the other's. On each resting camera, and on each spotlight that
    holds the wide view; a cut-in pushed toward its actor, and a lit subject set on a third, are deliberate."""
    errs = []
    names = {x.name.lower(): x.name for x in spec.states}
    seen = set()
    for st in spec.states:
        name, f = camera_of(spec, st)
        lit = state_lit(spec, st.name)
        placed = layout(spec, st.name)
        cams = [(name, f, lit, placed)]
        for k, sf in (spec.foci or {}).items():
            key, gone, _ = spot_parse(k)
            if not key.startswith("spot") or not isinstance(sf, list) or names.get(key.rsplit("_", 1)[-1]) != st.name:
                continue
            if sf[2] > f[2] * 1.01:  # a push toward its actor: its crop is deliberate, but not a lean (ink_lean)
                ids = tuple(key.split("_", 1)[1].rsplit("_", 1)[0].split("+"))
                lean, stt = cutin_lean(spec, st.name, ids, key.startswith("spot_"), sf, set(gone))
                if lean and (k, st.name) not in seen:
                    seen.add((k, st.name))
                    errs.append(Issue("lopsided", st.name, k.split("|")[0], zoom=sf[2], ratio=abs(stt["dy"]), push=(0.0, 0.0), msg=(
                        f"{st.name} {k.split('|')[0]}: the cut-in leans (its ink {stt['dx']:+.0%} across, {stt['dy']:+.0%} "
                        f"down from the optical centre, as geometry_qc reads it); push less, or hold the wide view")))
                continue
            if all(abs(a - b) <= t for a, b, t in zip(sf, f, (2.0, 2.0, 0.005), strict=True)):
                continue  # it holds the resting camera (checked above): the lean its lit actors add is the spotlight's
            ids = tuple(key.split("_", 1)[1].rsplit("_", 1)[0].split("+"))
            pl = grown_layout(spec, layout(spec, st.name, spot=ids if key.startswith("spot_") else ()), ids, spot_grow(k))
            cams.append((k, sf, set(ids), {i: p for i, p in pl.items() if i not in gone}))
        for cname, cf, clit, pl in cams:
            off, left, right = balance(pl, cf, clit)
            if (cname, st.name) in seen or not _lopsided(off, left, right) or _thirds(pl, cf, clit, off, left, right):
                continue
            seen.add((cname, st.name))
            toward = (-math.copysign((DRAW[2] - DRAW[0]) / 3, off if abs(off) > 1e-6 else right - left), 0.0)
            errs.append(Issue("lopsided", st.name, cname.split("|")[0], zoom=cf[2], ratio=abs(off), push=toward, msg=(
                f"{st.name} {cname.split('|')[0]}: the drawing sits lopsided in the frame (its weight {off:+.0%} of the "
                f"width off centre, empty margins {left:.0f}px left and {right:.0f}px right; keep within "
                f"{LOPSIDED_OFF:.0%} and {LOPSIDED_MARGIN:g}x); centre the camera on it, or spread the parts")))
    return errs


STAMP_FROM = 1.8   # a stamp slams in from this size (SpineDiagram.tsx STAMP_FROM), or less (stamp_from)
SAFE_PX = 8.0      # ... staying this far inside the frame
ENTRY_STEP_S = 2 / 30  # entrances are checked every 2 frames


def stamp_from(b: Box) -> float:
    """The size a stamp (screen box `b` at rest) slams in from: STAMP_FROM, or the largest that keeps it SAFE_PX in the
    frame and off the chapter tag and the brand mark (SpineDiagram.tsx stampFrom)."""
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    hw, hh = max((b[2] - b[0]) / 2, 1.0), max((b[3] - b[1]) / 2, 1.0)
    m = min(STAMP_FROM, (cx - SAFE_PX) / hw, (1920 - SAFE_PX - cx) / hw, (cy - SAFE_PX) / hh, (1080 - SAFE_PX - cy) / hh)
    for z in (BANDS["tag"], BRAND):
        lim = max((cx - z[2]) / hw if z[2] <= cx - hw else 0.0, (z[0] - cx) / hw if z[0] >= cx + hw else 0.0,
                  (cy - z[3]) / hh if z[3] <= cy - hh else 0.0, (z[1] - cy) / hh if z[1] >= cy + hh else 0.0)
        if lim > 0:
            m = min(m, lim)
    return max(1.0, m)


def drop_fall(b: Box, k: float) -> float:
    """How far (screen px) a dropped part (screen box `b` at rest; `k` local px -> screen px) falls from: DROP_PX, or
    its headroom: DROP_EDGE inside the frame's top, below the chapter tag where it passes under it (TSX headroom)."""
    edge = BANDS["tag"][3] + DROP_EDGE if b[0] < BANDS["tag"][2] else DROP_EDGE
    return max(0.0, min(DROP_PX * k, b[1] - edge))


def _ease_out(u: float) -> float:
    return 1 - (1 - u) ** 3


def entry_path_issues(spec) -> list["Issue"]:
    """`entry_path`: an entering part's path, as SpineDiagram.tsx draws it every ENTRY_STEP_S (a drop falling, a stamp
    slamming in from stamp_from, a part growing in, a group sliding in on its x/y), crosses the chapter tag or the
    brand mark, or (when it is lit or carries words) leaves the frame, while it is visible (ep02 u019: the $250K
    brick fell through the chapter tag). Measured on the state's resting camera."""
    from .diagram import resolve
    spec = _compiled(spec)
    names = spec.state_names()
    errs, seen = [], set()
    for k, st in enumerate(spec.states):
        _, f = camera_of(spec, st)
        tl = timeline(spec, st.name)
        before = resolve_show(spec, names[k - 1]) if k else {}
        after = resolve(spec, st.name)
        rest = layout(spec, st.name)
        lit = state_lit(spec, st.name)
        enter = [i for i, (at, dur) in tl.items() if not before.get(i) and float(after[i]["show"]) > 0.5 and i in rest]
        cache: dict[float, dict[str, Placed]] = {}
        for eid in enter:
            e = spec.element(eid)
            if e.kind not in ("token", "stamp", "label", "counter", "container", "gauge"):
                continue
            at, dur = tl[eid]
            dur = max(dur, 1e-3)
            r = rest[eid]
            rb = _union([to_screen(b, f) for b in r.shapes + [w.box for w in r.words]])
            if rb is None:
                continue
            fall = drop_fall(_union([to_screen(b, f) for b in r.shapes]) or rb, r.gscale * f[2]) if e.drop else 0.0
            grow0 = stamp_from(_union([to_screen(b, f) for b in r.shapes]) or rb) if e.kind == "stamp" else 1.0
            n = max(1, int(dur / ENTRY_STEP_S))
            for q in range(n + 1):
                u = q / n
                show = u * u if e.drop else _ease_out(u)
                opacity = min(1.0, show * (4 if e.drop else 3 if e.kind == "stamp" else 1.6))
                if opacity < 0.15:
                    continue
                t = round(at + u * dur, 3)
                if t not in cache:
                    cache[t] = layout(spec, st.name, vals=moment_table(spec, st.name, t))
                p = cache[t].get(eid) or r  # not yet laid out (half shown): it enters at its place
                b = _union([to_screen(x, f) for x in p.shapes + [w.box for w in p.words]])
                if b is None:
                    continue
                if e.drop:
                    b = (b[0], b[1] - fall * (1 - show), b[2], b[3] - fall * (1 - show))
                elif e.kind == "stamp":
                    g = grow0 + (1 - grow0) * _ease_out(show)
                    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
                    b = (cx + (b[0] - cx) * g, cy + (b[1] - cy) * g, cx + (b[2] - cx) * g, cy + (b[3] - cy) * g)
                why = None
                for zn, z in (("the chapter tag", BANDS["tag"]), ("the brand mark", BRAND)):
                    if _gap_box(b, z) < 0 and not _gap_box(rb, z) < 0:
                        why = f"crosses {zn}"
                if why is None and (eid in lit or p.words) and _cut(b) and not _cut(rb):
                    why = "leaves the frame"
                if why and (eid, st.name) not in seen:
                    seen.add((eid, st.name))
                    kind = "drop" if e.drop else "stamp" if e.kind == "stamp" else "entrance"
                    errs.append(Issue("entry_path", st.name, eid, zoom=f[2], msg=(
                        f"{st.name} {eid}: its {kind} {why} {t - at:.2f}s into its entrance; bring it in from "
                        f"nearer its place, or place it clear")))
    return errs


OFF_SHARE = 0.4      # a flow whose source is not on screen may show at most this share of its length
END_NEAR_PX = 64.0   # a flow's end is drawn when a part on screen lies this close to it


def _end_drawn(placed: dict[str, Placed], fid: str, pt, f, gone) -> bool:
    """A flow's end is seen: on screen, and not at a part the camera fades (what it came from is gone with it)."""
    x, y = to_screen((pt[0], pt[1], pt[0], pt[1]), f)[:2]
    if not (0 <= x <= 1920 and 0 <= y <= 1080):
        return False

    def near(q: Placed) -> bool:
        for b in q.shapes + [w.box for w in q.words if w.role != "tag"]:
            sb = to_screen(b, f)
            if sb[0] - END_NEAR_PX <= x <= sb[2] + END_NEAR_PX and sb[1] - END_NEAR_PX <= y <= sb[3] + END_NEAR_PX:
                return True
        return False
    at = [q for q in placed.values() if q.id != fid and not q.faint and q.kind not in ("flow", "arrow", "group") and near(q)]
    return not at or any(q.id not in gone for q in at)


def flows_from_off(placed: dict[str, Placed], f: list[float], gone=()) -> list[tuple[str, float]]:
    """Flows on camera `f` that come from nowhere: both ends off the frame (or at faded parts) with some of the line
    on screen, or the source so with over OFF_SHARE of their length on screen (salad S6: the rescue fund's pipe, its
    doc above the frame, a dashed scratch down to CUSTOMERS). [(id, on-screen share)]."""
    out = []
    for p in placed.values():
        if p.kind not in ("flow", "arrow") or p.id in gone or p.faint or not p.lines:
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
        src, dst = _end_drawn(placed, p.id, pts[0], f, gone), _end_drawn(placed, p.id, pts[-1], f, gone)
        if (not src and not dst) or (not src and share > OFF_SHARE):
            out.append((p.id, share))
    return out


def line_from_off_issues(spec) -> list["Issue"]:
    """`line_from_off`: on each resting camera and each spotlight focus, a flow that comes from nowhere (flows_from_off).
    A cut-in fades such a flow (spot_foci); on a resting camera, frame its source or route it shorter."""
    errs, seen = [], set()
    names = {x.name.lower(): x.name for x in spec.states}
    for st in spec.states:
        _, f = camera_of(spec, st)
        for fid, share in flows_from_off(layout(spec, st.name), f):
            if (fid, st.name) not in seen:
                seen.add((fid, st.name))
                errs.append(Issue("line_from_off", st.name, fid, zoom=f[2], msg=(
                    f"{st.name} {fid}: the line comes from nowhere on the resting camera ({share:.0%} of it on screen, "
                    f"nothing drawn where it starts); frame its source, or route it shorter")))
    for name, f in (spec.foci or {}).items():
        key, gone, _ = spot_parse(name)
        state = names.get(key.rsplit("_", 1)[-1]) if key.startswith("spot") else None
        if state is None or not isinstance(f, list):
            continue
        ids = tuple(key.split("_", 1)[1].rsplit("_", 1)[0].split("+"))
        placed = grown_layout(spec, layout(spec, state, spot=ids if key.startswith("spot_") else ()), ids, spot_grow(name))
        for fid, share in flows_from_off(placed, f, set(gone)):
            if (fid, name) not in seen:
                seen.add((fid, name))
                errs.append(Issue("line_from_off", state, fid, name, zoom=f[2], msg=(
                    f"{state} {fid}: the line comes from nowhere on the spotlight '{key}' ({share:.0%} of it on screen, "
                    f"its source cropped or faded); fade it on the cut-in (recompute the spotlight foci)")))
    return errs


HOLLOW_GLYPHS = ("box", "plate")  # outlined faces drawn empty: their words are what fills them (a banknote has its inner frame)
EMPTY_LEVEL = 0.1                             # a tank filled less than this reads as empty (a 0.05 sliver is no ink)
DRAINED = 0.25                                # ... unless it stood this much higher before: it shows its high-water
#                                               mark (SpineDiagram.tsx), the drain is the news (salad S5: BAYONNE)


def _inked(placed: dict[str, Placed], pid: str, inner: Box) -> bool:
    # another part drawn inside it (its icon's or its words' middle within the face)
    for q in placed.values():
        if q.id == pid or q.faint or q.kind in ("beam", "group"):
            continue
        for b in q.shapes + [w.box for w in q.words if not (q.muted or q.covered) and w.role != "tag"]:
            cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
            if inner[0] <= cx <= inner[2] and inner[1] <= cy <= inner[3]:
                return True
    return False


def empty_plate_issues(spec) -> list["Issue"]:
    """`empty_plate`: a hollow face (a box, a plate: HOLLOW_GLYPHS) or a tank drawn with nothing inside
    in a state: no words on its face, no fill, no part within. An empty frame reads as a broken render (salad S6:
    ALLIED, a 300px outlined box named only below it). A slot about to fill is no defect: a later state gives it its
    words, raises its level or puts a part in it. A tank drained DRAINED below its high-water mark is no empty glass: it
    shows the mark (salad S5-S6: BAYONNE, 0.8 down to 0.05); a sliver under EMPTY_LEVEL that never stood higher is."""
    from .diagram import resolve
    spec = _compiled(spec)
    names = [x.name for x in spec.states]
    errs, seen, empty, filled, peak = [], set(), {}, {}, {}
    for st in spec.states:
        placed = layout(spec, st.name)
        vals = resolve(spec, st.name)
        empty[st.name], filled[st.name] = set(), set()
        for i, v in vals.items():  # the highest level each tank has held on stage so far
            if float(v.get("show", 0) or 0) > 0.5:
                peak[i] = max(peak.get(i, 0.0), float(v.get("level", 0) or 0))
        for p in placed.values():
            e = spec.element(p.id)
            hollow = e.kind == "token" and e.glyph in HOLLOW_GLYPHS
            if not (hollow or e.kind == "container") or p.faint or p.covered or not p.shapes:
                continue
            level = float(vals.get(p.id, {}).get("level", 0) or 0)
            if (hollow and any(w.role in ("text", "sub") and w.text.strip() for w in p.words)) or (
                    e.kind == "container" and (level > EMPTY_LEVEL or peak.get(p.id, 0.0) - level >= DRAINED)) or \
                    _inked(placed, p.id, p.shapes[0]):
                filled[st.name].add(p.id)
            else:
                empty[st.name].add(p.id)
    for k, n in enumerate(names):
        for pid in sorted(empty[n]):
            if pid in seen or any(pid in filled[m] for m in names[k + 1:]):
                continue  # a slot that fills later
            seen.add(pid)
            e = spec.element(pid)
            what = f"{e.glyph} face" if e.kind == "token" else "tank"
            errs.append(Issue("empty_plate", n, pid, push=(0.0, 0.0), msg=(
                f"{n} {pid}: its {what} is drawn empty (no words on it, no fill, nothing inside): an empty frame reads "
                f"as a broken render; print its name on it (text), give it a level or what it holds, or use a shape "
                f"that needs none")))
    return errs


def dim_dominates_issues(spec) -> list["Issue"]:
    """`dim_dominates`: a spotlight's cut-in whose cropped dimmed parts dominate the frame (dim_dominates). spot_foci
    refuses such a push; a hand-set or stale cut-in is flagged."""
    errs = []
    names = {x.name.lower(): x for x in spec.states}
    for k, f in (spec.foci or {}).items():
        key, gone, _ = spot_parse(k)
        st = names.get(key.rsplit("_", 1)[-1]) if key.startswith("spot") else None
        if st is None or not isinstance(f, list) or f[2] <= camera_of(spec, st)[1][2] * 1.01:
            continue
        ids = tuple(key.split("_", 1)[1].rsplit("_", 1)[0].split("+"))
        placed = layout(spec, st.name, spot=ids if key.startswith("spot_") else ())
        d, lt = dim_crop(placed, f, set(ids), spot_kept(spec, ids) & set(placed), set(gone))
        if d > DIM_CROP_SHARE and d > DIM_CROP_LIT * lt:
            errs.append(Issue("dim_dominates", st.name, key, zoom=f[2], ratio=d, msg=(
                f"{st.name} {key}: the dimmed parts the cut-in crops cover {d:.0%} of the frame, {d / max(lt, 1e-4):.0f}x "
                f"the lit actors (keep under {DIM_CROP_SHARE:.0%} or {DIM_CROP_LIT:g}x); push less, or hold the wide view")))
    return errs


def hole_notes(spec) -> list[str]:
    """Soft, and advisory only (not part of check_spec): a wide view that leaves one empty rectangle over HOLE_MAX of
    the picture (see `hole_share`). Measured, it does not separate an awkward drawing (a lone seal in a corner, 34%)
    from a plain row of stations (32%), so it is not fed back to the writer."""
    cspec = _compiled(spec)
    notes = []
    for st in cspec.states:
        name, f = camera_of(cspec, st)
        if name.startswith("fit_") or name == "all":
            hole = hole_share(layout(cspec, st.name), f)
            if hole > HOLE_MAX:
                notes.append(f"{st.name}: {hole:.0%} of the picture is one empty rectangle (max {HOLE_MAX:.0%}); place the "
                             "side parts nearer the drawing, or give that side something to hold")
    return notes


# ---------------------------------------------------------------- sync and pacing: the drawing moves on its words

SYNC_LAG_F = 4        # frames: a change timed to a word reads as landed this long after the word's onset (TSX SYNC_LAG)
SYNC_TOL_S = 0.25     # a named change lands within this of its word ...
SYNC_LATE_S = 0.4     # ... and is late past this (a part landing 1.5 s after its word makes the film feel off)
SYNC_EARLY_F = 2      # frames: landing more than this before its word spoils it
CUT_GRACE_S = 0.5     # unnamed movement plays in the half second after the cut, or is small
TOGETHER_F = 3        # frames: two changes on different words landing this close land at once
SHOT_TAIL_S = 0.3     # a state's untimed changes settle this long before the shot ends (TSX SHOT_TAIL) ...
MIN_STAGGER_S = 0.25  # ... their stagger squeezed to no less than this (TSX MIN_STAGGER)
FAST_PX, FAST_F = 300.0, 8  # a part travelling further than this (screen px) in fewer frames is too fast to follow
CAM_S, CAM_LAND, CAM_FREE_S = 1.4, 0.78, 1.0  # a camera move on a word, where it reads as arrived; one on none ends by 1 s (TSX)
PULL_MIN_S = 0.6     # a pull-out to a wider state lands no later than this when the change starts on the cut (TSX PULL_MIN)
CAM_MIN_PX = 30.0     # a camera that moves less than this (screen px) does not move
SMALL_WHATS = ("light", "grey", "strength", "rate", "dir", "width", "lit", "weight")  # changes that move nothing far

SYNC_STOP = {"each", "year", "once", "with", "from", "that", "this", "have", "would", "still", "only", "time", "than",
             "into", "over", "case", "were", "what", "when", "they", "them", "their", "will", "anyway", "same", "always",
             "closed", "left", "right", "new", "name", "main", "title", "terms"}


@dataclass
class ShotEvent:
    """One visible change in a spine shot (frames from the shot's start): what moves, when it starts, when it reads as
    landed (land_frac), when it settles, and the word the planner timed it to (a land or reveal sync), if any."""
    id: str
    kind: str
    what: str             # enter | drop | stamp | draw | exit | light | <keys changed, '+'-joined>
    start: int
    land: int
    settle: int
    synced: int | None = None   # the sync frame it was timed to (its own land, the state's land, its reveal)
    travel: float = 0.0         # screen px it moves (a part moved, a pan cut away)
    first: bool = False         # the first change the state's land plays (the one the state's word names)


def land_frac(e, a: dict, b: dict) -> float:
    """Where in its length a change reads as landed (its ease ~90% of the way; SpineDiagram.tsx landFrac): a drop at
    its impact, a fade-in or a stamp's slam (easeOut) early, a move or a needle (easeIO) late, a word swap half way."""
    from .diagram import NUM_KEYS
    if float(b["show"]) > float(a["show"]):
        return 1.0 if e.drop else 0.54
    return 0.78 if any(a[k] != b[k] for k in NUM_KEYS if k != "show") else 0.5


def _base_table(spec) -> dict:
    return {e.id: {"show": 0.0, "x": e.x, "y": e.y, "value": e.value, "weight": e.weight, "grey": 0.0, "fall": 0.0,
                   "rate": e.rate, "dir": 1.0, "width": e.width, "level": e.level, "scale": e.scale, "rot": 0.0,
                   "cut_left": 0.0, "cut_right": 0.0, "strength": e.strength, "lit": 0.0, "text": e.text or "",
                   "sub": e.sub or "", "label": e.label or ""} for e in spec.elements}


def shot_events(spec, props: dict, sync: list[dict], dur: int, fps: int = 30) -> list[ShotEvent]:
    """Every visible change of a spine shot, timed as SpineDiagram.tsx times it: the change from `from_state` (or the
    opening table of a build) to `state`, with props.hide held back and props.reveal played on the land, each change
    landing on its word (its own targeted land, else the state's land for the first change, the rest `stagger` after,
    squeezed to settle SHOT_TAIL_S before the end), and props.light lit on its reveal syncs."""
    from .diagram import NUM_KEYS, TEXT_KEYS, resolve
    spec = _compiled(spec)
    names = spec.state_names()
    k1 = names.index(props["state"]) if props.get("state") in names else 0
    build = props.get("from_state") not in names
    to = resolve(spec, names[k1])
    if not build:
        fr = resolve(spec, props["from_state"])
    elif k1 > 0:
        fr = resolve(spec, names[k1 - 1])
        for i in fr:
            if fr[i]["show"] == 1 and to[i]["show"] == 0:
                fr[i] = dict(to[i])
    else:
        fr = _base_table(spec)
        for i in fr:
            if to[i]["show"] == 1 and "at" not in spec.states[k1].set.get(i, {}):
                fr[i] = dict(to[i])
    prior = resolve(spec, names[k1 - 1]) if k1 > 0 else None
    for i in props.get("hide") or []:
        if i in to:
            was = dict(prior[i]) if prior else {**to[i], "show": 0.0}
            fr[i], to[i] = dict(was), dict(was)
    rev = set(props.get("reveal") or [])
    before = prior if prior is not None else _base_table(spec)
    for i in rev:
        if i in fr:
            fr[i] = dict(before[i])
    st = spec.states[k1]
    by = {e.id: e for e in spec.elements}
    order = list(st.order) + [e.id for e in spec.elements if e.id not in st.order]
    keys = NUM_KEYS + TEXT_KEYS
    changed = {i: [k for k in keys if fr[i][k] != to[i][k]] for i in order if i in to}
    land_at = next((int(s["frame"]) for s in sync if s.get("event") == "land" and s.get("target") in (None, "")), None)
    own = {str(s["target"]): int(s["frame"]) for s in sync if s.get("event") == "land" and s.get("target") not in (None, "")}

    def leaving(i):
        return fr[i]["show"] == 1 and to[i]["show"] == 0
    clear = 0.0 if build else LEAVE_S if any(i in to and leaving(i) and "at" not in st.set.get(i, {}) for i in order) else 0.0
    d: dict[str, int] = {}
    for i in changed:
        ch, e = st.set.get(i, {}), by[i]
        d[i] = round((float(ch["dur"]) if "dur" in ch else (LEAVE_S if leaving(i) else 0.5)
                      if (e.drop and fr[i]["show"] == 0) or leaving(i) else 0.9) * fps)

    def untimed(i):
        return bool(changed.get(i)) and "at" not in st.set.get(i, {}) and i not in rev and not leaving(i)
    n_un = sum(1 for i in order if untimed(i))
    first = next((i for i in order if i in rev and changed.get(i)), None) or next((i for i in order if untimed(i)), None)

    def lead0(i):
        return round(land_frac(by[i], fr[i], to[i]) * d[i]) if i is not None else 0
    # a word on the cut leaves no time to clear the stage first: the exits and the new parts cross (salad u044)
    if land_at is not None and first is not None and first not in rev and land_at + SYNC_LAG_F - lead0(first) < round(clear * fps):
        clear = 0.0

    def lead(i):
        return lead0(i) + (0 if i is None or i in rev else round(clear * fps))
    if build:
        m0 = 4
    elif land_at is not None:
        m0 = max(0, land_at + SYNC_LAG_F - lead(first))
    else:
        m0 = max(round(0.45 * fps), 6)
    tail = dur - round(SHOT_TAIL_S * fps) - m0 - round(clear * fps) - round(0.9 * fps)
    s0 = min(0.12, st.stagger) if build else st.stagger
    stagger = s0 if build or n_un < 2 else max(min(s0, MIN_STAGGER_S), min(s0, tail / fps / (n_un - 1)))
    _, f = camera_of(spec, st)
    out, n = [], 0
    for i in order:
        if i not in changed:
            continue
        ch, e = st.set.get(i, {}), by[i]
        at = 0.0 if i in rev else float(ch["at"]) if "at" in ch else 0.0 if leaving(i) else clear + n * stagger
        if untimed(i):
            n += 1
        if not changed[i]:
            continue
        lf = round(land_frac(e, fr[i], to[i]) * d[i])
        if i in own:
            s, synced = max(0, own[i] + SYNC_LAG_F - lf), own[i]
        else:  # settled SHOT_TAIL_S before the cut, not cut off half way (TSX)
            s = max(0, min(m0 + round(at * fps), dur - round(SHOT_TAIL_S * fps) - d[i]))
            synced = land_at if i == first and land_at is not None else None
        a, b = fr[i], to[i]
        what = (("drop" if e.drop else "stamp" if e.kind == "stamp" else "draw" if e.kind in ("flow", "arrow") else "enter")
                if b["show"] > a["show"] else "exit" if leaving(i) else "+".join(changed[i]))
        travel = math.hypot(float(b["x"]) - float(a["x"]), float(b["y"]) - float(a["y"])) * f[2] if b["show"] and a["show"] else 0.0
        if any(k in changed[i] for k in ("cut_left", "cut_right")):
            travel = max(travel, 1300.0 * f[2])
        out.append(ShotEvent(i, e.kind, what, s, s + lf, s + d[i], synced, travel, i == first))
    rs = {str(s.get("target")): int(s["frame"]) for s in sync if s.get("event") == "reveal"}
    for j, i in enumerate(props.get("light") or []):
        if i in to and float(to[i]["show"]) > 0.5 and i in by:
            r = rs.get(str(j), m0 + round((1.2 + 0.7 * j) * fps))
            out.append(ShotEvent(i, by[i].kind, "light", r - 2, r + SYNC_LAG_F, r + 4, rs.get(str(j))))
    cam = _camera_event(spec, props, land_at, m0, dur, fps)
    if cam is not None:
        out.append(cam)
    return out


def _camera_event(spec, props: dict, land_at: int | None, m0: int, dur: int, fps: int) -> ShotEvent | None:
    """The shot's camera move, timed as SpineDiagram.tsx runs it: a pull-out to a wider state lands by the change
    (`pull`); a spotlight, a continued move (from_focus) or a hold drifts over the whole shot (`drift`); any other move
    (`camera`) arrives with the state's word, or with none, within CAM_FREE_S of the cut."""
    c0, c1 = shot_cams(spec, props)
    travel = math.hypot(c1[0] - c0[0], c1[1] - c0[1]) * max(c0[2], c1[2]) + 960.0 * abs(c1[2] / max(c0[2], 1e-3) - 1)
    if travel < CAM_MIN_PX:
        return None
    names = spec.state_names()
    k1 = names.index(props["state"]) if props.get("state") in names else 0
    build = props.get("from_state") not in names
    spot = shot_spot(spec, props) is not None
    if not spot and not build and c1[2] < c0[2] * 0.97:
        end = max(m0, round(PULL_MIN_S * fps))
        return ShotEvent("camera", "camera", "pull", 0, round(CAM_LAND * end), end, land_at, travel)
    if spot or props.get("from_focus") or c0 == c1:
        return ShotEvent("camera", "camera", "drift", 0, round(CAM_LAND * (dur - 1)), dur - 1, None, travel)
    fa = round((spec.states[k1].focus_at or 0) * fps)
    n = round((CAM_S if land_at is not None else CAM_FREE_S) * fps)
    s0 = max(0, land_at + SYNC_LAG_F + fa - round(CAM_LAND * n)) if land_at is not None else fa
    return ShotEvent("camera", "camera", "camera", s0, s0 + round(CAM_LAND * n), s0 + n, land_at, travel)


def _num(tok: str) -> float | None:
    m = re.fullmatch(r"[~$]*(\d[\d,]*(?:\.\d+)?)([kmb%]?)\+?", tok.lower().strip(".,;:!?\"'()"))
    if not m:
        return None
    v = float(m.group(1).replace(",", ""))
    return v * {"k": 1e3, "m": 1e6, "b": 1e9}.get(m.group(2), 1.0)


def _toks(text: str) -> list[str]:
    return [t for t in re.split(r"[^\w$~.,%+]+|(?<=[a-z])[.,]|/", text.lower()) if t.strip(".,")]


def part_names(spec, aliases: dict[str, list[str]] | None = None) -> dict[str, list[tuple[str, ...]]]:
    """What narration calls each part, as word sequences to find in the words: its label's, text's and sub's content
    words (a figure by its value: "$250K" is "$250,000"), a verdict's said forms ("UPHELD": "sided with"), its id's
    words ("seat1": "seat", "name_vroom": "vroom"), a group's or its title's names, and `aliases` (the story's: the
    planner's bindings). Never its glyph alone: a bare seat glyph is not every seat said (ep02 u076: "the companion
    seat" landed Vroom's seats); a part nothing names is setup (named_lands builds it on the cut)."""
    try:
        from ..planner.inputs import said_aliases
    except Exception:  # pragma: no cover - the planner is optional here
        def said_aliases(_t):
            return set()
    out = {}
    for e in spec.elements:
        words = " ".join(str(getattr(e, k)) for k in ("label", "text", "sub") if getattr(e, k))
        seqs: set[tuple[str, ...]] = set()
        for t in _toks(words):
            t = t.strip(".,")
            if _num(t) is not None and re.search(r"\d", t):
                seqs.add((t,))
            elif len(t) >= 4 and t.isalpha() and t not in SYNC_STOP:
                seqs.add((t,))
        for a in said_aliases(words):
            seqs.add(tuple(a.split()))
        for t in re.split(r"[_\d]+", e.id.lower()):
            if len(t) >= 4 and t not in SYNC_STOP:
                seqs.add((t,))
        for a in (aliases or {}).get(e.id, []):
            if a.strip():
                seqs.add(tuple(a.lower().split()))
        out[e.id] = seqs
    for e in spec.elements:  # a title names the group it is `of`; a group's name names its members
        if e.of and e.of in out:
            out[e.of] |= out[e.id]
    for e in spec.elements:
        g, n = e.parent, 0
        while g and g in out and n < 6:
            out[e.id] |= out[g]
            g, n = spec.element(g).parent if spec.element(g) else None, n + 1
    return {i: sorted(v) for i, v in out.items()}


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


def sync_rows(spec, props: dict, sync: list[dict], words: list[tuple[str, int]], dur: int, fps: int = 30,
              shot: str = "", aliases: dict[str, list[str]] | None = None) -> list[SyncRow]:
    """Each event of a spine shot against its word: the first time the shot says its part's name (part_names), else
    the last time the 3 s before it did; a change with no name of its own that the state's land plays first takes
    the land's word; a light, its reveal's. `words`: [(text, onset frame from the shot's start)]."""
    spec = _compiled(spec)
    names = part_names(spec, aliases)
    evs = shot_events(spec, props, sync, dur, fps)
    rows = []
    for ev in evs:
        small = all(k in SMALL_WHATS for k in ev.what.split("+"))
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
        if ev.what == "exit" or small and ev.what != "light":
            continue  # the stage clearing at the land, a part greying or tilting: nothing a word names; pacing only
        hits = said_at(words, names.get(ev.id, []))
        inside = [h for h in hits if -CUT_GRACE_S * fps <= h < dur]
        prev = [h for h in hits if -3 * fps <= h < -CUT_GRACE_S * fps]
        named = inside[0] if inside else prev[-1] if prev else None
        w = named
        if named is None and ev.synced is not None and ev.what != "light" and not ev.first:
            # timed, but nothing names it: setup (named_lands builds it on the cut), on the cut or not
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


def sync_issues(spec, props: dict, sync: list[dict], words: list[tuple[str, int]], dur: int, fps: int = 30,
                shot: str = "", aliases: dict[str, list[str]] | None = None) -> list["Issue"]:
    """`sync` / `pacing`: a spine shot whose drawing does not move on its words (sync_rows): a named change landing
    before its word (a spoiler) or past SYNC_LATE_S after it, a big change nothing names playing after the cut's
    first CUT_GRACE_S, two changes on different words landing at once, a light on a word that does not name it; or
    a change running past its shot, or a part travelling FAST_PX in under FAST_F frames."""
    errs = []
    state = props.get("state") or ""
    for r in sync_rows(spec, props, sync, words, dur, fps, shot, aliases):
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


RIPPLE_F = 3  # frames between the setup parts built one after another on the cut


def named_lands(spec, props: dict, sync: list[dict], words: list[tuple[str, int]], dur: int, fps: int = 30,
                aliases: dict[str, list[str]] | None = None) -> list[dict]:
    """The land syncs a spine shot needs so its drawing moves on its words (what the planner passes; sync_rows
    measures it): each part said in the shot lands on its name; one named in the 3 s before plays on the cut; a big
    change nothing names (but the state's first, which carries the state's word) is setup, built on the cut, RIPPLE_F
    apart within CUT_GRACE_S, not seconds after it. Returns the shot's sync with those added (frames from the shot's
    start); a part the planner already timed keeps its own. `aliases`: the story's names for parts (part_names)."""
    spec = _compiled(spec)
    names = part_names(spec, aliases)
    have = {str(s.get("target")) for s in sync if s.get("event") == "land" and s.get("target") not in (None, "")}
    add, setup = [], []
    for ev in shot_events(spec, props, sync, dur, fps):
        if ev.kind == "camera" or ev.id in have or ev.what in ("exit", "light") or \
                all(k in SMALL_WHATS for k in ev.what.split("+")):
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
