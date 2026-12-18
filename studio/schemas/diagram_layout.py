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

import math
import re
from dataclasses import dataclass, field

# mirrors TXT in SpineDiagram.tsx (test_spine_diagram checks they agree)
TXT = {
    "label": 36, "token_label": 32, "beam_label": 34, "container_label": 34, "flow_label": 32,
    "counter": 96, "counter_label": 32, "counter_sub": 28, "gauge_label": 30, "gauge_value": 64,
    "stamp_rect": 46, "stamp_round": 34, "stamp_round_long": 26, "stamp_sub": 32,
    "brick": 56, "brick_sub": 24, "tag": 54, "tag_long": 30, "tag_sub": 24, "card": 28, "card_sub": 32,
    "box": 62, "box_long": 40, "box_sub": 26, "banknote": 28, "chip": 22, "latch": 32, "gate": 38, "plate": 28, "doc": 30,
}
GROUP_TEXT_MIN = 0.75
MIN_TEXT_PX = 32       # any word, as rendered at 1080p
MIN_KEY_PX = 64        # a key number: a money figure or a percentage
FILL_MIN = 0.60        # the wide view: the subject's box over the safe area
MAX_NEW_TEXT = 4       # worded elements that appear (or change words) in one state
MAX_VISIBLE_TEXT = 7   # worded elements on screen at once
MIN_GAP_PX = 12        # between a word and any other word, solid shape or line (screen px)
SAFE = (96.0, 54.0, 1824.0, 1026.0)  # 90% title-safe area of the 1920x1080 frame
FIT_ZOOM = (0.5, 3.0)
KEY = re.compile(r"[$€£¥]\s?~?\d|\d\s?%")

# glyph boxes at size 1, origin at the bottom centre (as drawn)
GLYPH_BOX = {
    "brick": (-122, -128, 122, 0), "seat": (-28, -76, 30, 0), "card": (-100, -124, 100, 0), "coin": (-21, -37, 21, 0),
    "chip": (-30, -56, 30, 0), "seal": (-50, -100, 50, 0), "lock": (-24, -56, 24, 0), "tag": (-108, -116, 104, 0),
    "box": (-150, -186, 156, 0), "banknote": (-96, -104, 96, 0), "plane": (-40, -64, 40, 4), "latch": (-96, -52, 15, 0),
    "dial": (-56, -108, 56, 4), "key": (-15, -61, 15, 0), "doc": (-50, -140, 50, 30),
}
CHAR_W = {"caps": 0.74, "serif": 0.5, "display": 0.62}
Box = tuple[float, float, float, float]


@dataclass
class Word:
    role: str
    text: str
    px: float          # nominal, in the element's frame (after its own size)
    key: bool = False
    box: Box | None = None   # world (after groups)
    backed: bool = False     # drawn on its own opaque shape (only what is drawn above it can hide it)
    spill: bool = False      # meant to sit on its own shape but wider than it: it runs off the glyph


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


def tilt_for(left: float, right: float, mx: float = 20) -> float:
    return 0.0 if left + right < 1e-3 else mx * math.tanh((right - left) / (0.55 * (left + right) + 0.05))


def _union(boxes: list[Box]) -> Box | None:
    boxes = [b for b in boxes if b]
    if not boxes:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


def text_w(text: str, px: float, font: str = "caps") -> float:
    return len(text) * px * CHAR_W.get(font, 0.7)


def text_box(x: float, y: float, text: str, px: float, font: str = "caps", anchor: str = "middle") -> Box:
    """A word's box from its baseline: caps have no descenders; serif and display may."""
    w = text_w(text, px, font)
    x0 = x - w / 2 if anchor == "middle" else x - w if anchor == "end" else x
    return (x0, y - 0.74 * px, x0 + w, y + (0.06 if font == "caps" else 0.2) * px)


GLYPH_H = {"brick": 128, "seat": 72, "card": 124, "coin": 32, "chip": 52, "seal": 100, "lock": 46, "tag": 116, "box": 142,
           "banknote": 104, "plane": 60, "latch": 50, "dial": 104, "gate": 92, "plate": 54, "key": 60, "doc": 140}


def _glyph_words(glyph: str | None, text: str, sub: str) -> list[tuple[str, str, float, float, float, str, bool]]:
    """(role, text, px, x, y, font, backed) at size 1, origin at the glyph's bottom centre (as drawn)."""
    T = TXT
    table = {
        "brick": [("text", text, T["brick"], 22, -50, "display", True), ("sub", sub, T["brick_sub"], 22, -18, "caps", True)],
        "tag": [("text", text, T["tag_long"] if len(text) > 9 else T["tag"], 14, -46, "display", True),
                ("sub", sub, T["tag_sub"], 14, -14, "caps", True)],
        "card": [("text", text, T["card"], 8, -70, "caps", True), ("sub", sub, T["card_sub"], 8, -28, "serif", True)],
        "box": [("sub", sub, T["box_sub"], 0, -106, "caps", True), ("text", text, T["box_long"] if len(text) > 6 else T["box"], 0, -36, "display", True)],
        "banknote": [("text", text, T["banknote"], 0, -42, "display", True)], "chip": [("text", text, T["chip"], 0, -18, "caps", True)],
        "latch": [("text", text, T["latch"], -59, -14, "serif", True)], "gate": [("text", text, T["gate"], 0, -32, "display", True)],
        "plate": [("text", text, T["plate"], 0, -17, "caps", True)], "doc": [("text", text, T["doc"], 0, 24, "serif", False)],
    }
    return [w for w in table.get(glyph or "", []) if w[1]]


def _quad(a, v, b, n: int = 24) -> list[tuple[float, float]]:
    return [((1 - u) ** 2 * a[0] + 2 * (1 - u) * u * v[0] + u * u * b[0], (1 - u) ** 2 * a[1] + 2 * (1 - u) * u * v[1] + u * u * b[1])
            for u in (i / n for i in range(n + 1))]


def layout(spec, state: str) -> dict[str, Placed]:
    """Every element on stage in `state`, at rest: its words (with boxes), solid shapes and lines, in world coordinates
    (the renderer's pos() and drawing, at rest)."""
    from .diagram import resolve
    vals = resolve(spec, state)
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
        return (q[0], q[1] - GLYPH_H.get(t.glyph or "", 60) * t.size * 0.5) if t.kind == "token" else q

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
        shapes: list[Box] = []
        lines: list[tuple[list[tuple[float, float]], float]] = []
        extent: list[Box] = []
        content = True

        def word(role, t, px, x, y, font="caps", anchor="middle", key=None, backed=False):
            if t and t.strip():
                b = text_box(x, y, t, px, font, anchor)
                words.append(Word(role, t, px, bool(KEY.search(t)) if key is None else key, b, backed))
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
                pw = e.w or max(240, len(text) * TXT["plate"] * 0.72 + 56)
                g = (-pw / 2, -56, pw / 2, 2)
            else:
                g = GLYPH_BOX.get(e.glyph or "", (-20, -40, 20, 0))
            shapes.append((x + g[0] * s, y + g[1] * s, x + g[2] * s, y + g[3] * s))
            extent += shapes
            for role, t, px, ox, oy, font, backed in _glyph_words(e.glyph, text, sub):
                word(role, t, px * s, x + ox * s, y + oy * s, font, key=role == "text" and bool(KEY.search(t)), backed=backed)
            f = e.font_size or TXT["token_label"]
            word("label", label, f * s, x, y + (44 + 0.4 * f) * s, key=False)
            if num(e.id, "fall") > 0.02:
                content = False
        elif e.kind == "container":
            x, y = pos(e.id)
            w, h = e.w or 230, e.h or 270
            shapes.append((x - w / 2 - 10, y - h, x + w / 2 + 10, y))
            extent += shapes
            word("label", label, e.font_size or TXT["container_label"], x, y + 46, key=False)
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
            word("label", label, TXT["gauge_label"] * e.size, x, y - r * 0.36, key=False, backed=True)
            word("text", f"{e.prefix}{int(round(float(v['value'])))}{e.suffix}", TXT["gauge_value"] * e.size, x, y + r * 0.72,
                 "display", key=True, backed=True)
        elif e.kind == "stamp":
            x, y = pos(e.id)
            s = e.size
            if e.style == "rect":
                w = (e.w or max(200, len(text) * 34)) * s
                shapes.append((x - w / 2 - 12, y - 52 * s, x + w / 2 + 12, y + 52 * s))
                word("text", text, TXT["stamp_rect"] * s, x, y + 17 * s, "display", key=False, backed=True)
            else:
                r = 90 * s
                shapes.append((x - r, y - r, x + r, y + r))
                word("text", text, (TXT["stamp_round_long"] if len(text) > 7 else TXT["stamp_round"]) * s, x, y + 13 * s, "display",
                     key=False, backed=True)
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
        local = _union(extent) or (0, 0, 0, 0)
        if local[1] > 1480 or local[3] < -400:  # fallen: gone from the picture
            content = False
        for w in words:
            w.box = wb(w.box)
        out[e.id] = Placed(e.id, e.kind, wb(local), gs, words, muted=gs < GROUP_TEXT_MIN,
                           faint=float(v["strength"]) < 0.4, content=content, crop_ok=e.crop_ok, order=order,
                           shapes=[wb(b) for b in shapes], lines=[([wp(p) for p in ln], h * gs) for ln, h in lines],
                           covers=list(e.covers))
    for p in out.values():  # an overlay on stage hides the words of what it covers
        for c in p.covers:
            if c in out:
                out[c].covered = True
    return out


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


def auto_focus(placed: dict[str, Placed], on: list[str], margin: float = 80, zoom_max: float = 2.2) -> list[float]:
    """A close-up on `on`: their boxes plus a margin, widened until no word is cut by the frame."""
    ids = {i for i in on if i in placed}
    for _ in range(8):
        box = _union([placed[i].box for i in ids])
        if box is None:
            return [960, 540, 1]
        box = (box[0] - margin, box[1] - margin, box[2] + margin, box[3] + margin)
        f = fit_box(box, (0, 0, 1920, 1080), (1.0, zoom_max))
        cut = {p.id for p in placed.values() if p.id not in ids and _worded(p) and not p.crop_ok and _cut(to_screen(p.box, f))}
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
            f = fit_box(box) if box else [960, 540, 1]
            if last and abs(f[2] / last[2] - 1) < 0.06 and abs(f[0] - last[0]) * f[2] < 40 and abs(f[1] - last[1]) * f[2] < 40:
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
    kind: str            # small | cut | fill | collide | own_path | covers | accent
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
                need = MIN_KEY_PX if w.key else MIN_TEXT_PX
                if px < need - 0.5:
                    ratio = need / max(px, 1)
                    if p.id not in small or ratio > small[p.id].ratio:
                        small[p.id] = Issue("small", s.name, p.id, ratio=ratio, zoom=z, msg=(
                            f"{s.name} {p.id}: '{w.text}' renders {px:.0f}px (min {need}{' for a key number' if w.key else ''}); "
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
                fill = ((scr[2] - scr[0]) * (scr[3] - scr[1])) / ((SAFE[2] - SAFE[0]) * (SAFE[3] - SAFE[1]))
                if fill < FILL_MIN:
                    errs.append(Issue("fill", s.name, ratio=fill, zoom=z, msg=(
                        f"{s.name}: the drawing fills {fill:.0%} of the safe area (min {FILL_MIN:.0%}); "
                        f"{'turn fit on' if not spec.fit and name == 'all' else 'lay it out wider/taller (16:9), or bring the side parts in'}")))
    return sorted(small.values(), key=lambda i: i.msg) + errs + collision_issues(spec)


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
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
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
        placed = layout(spec, s.name)
        live = [p for p in placed.values() if not p.muted and not p.faint]
        scr = lambda b: to_screen(b, f)  # noqa: E731
        for a in live:
            if a.covered:
                continue
            for w in a.words:
                wbox = scr(w.box)
                if wbox[2] < 0 or wbox[0] > 1920 or wbox[3] < 0 or wbox[1] > 1080:
                    continue
                for b in live:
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
                    if a.id in b.covers or b.id in a.covers:
                        continue
                    if w.backed and b.order < a.order:
                        continue  # behind the opaque shape the word is drawn on
                    hit: tuple[str, Box] | None = None
                    for ow in b.words if not b.covered else []:
                        ob = scr(ow.box)
                        if (b.order > a.order or not w.backed) and _gap_box(wbox, ob) < MIN_GAP_PX:
                            hit = (f"the words '{ow.text}'", ob)
                            break
                    if hit is None:
                        for sh in b.shapes:
                            if _gap_box(wbox, scr(sh)) < MIN_GAP_PX:
                                hit = ("its shape", scr(sh))
                                break
                    if hit is None:
                        for pts, half in b.lines:
                            spts = [scr((x, y, x, y))[:2] for x, y in pts]
                            if _gap_line(wbox, spts, half * z) < MIN_GAP_PX:
                                hit = ("its line", _near_line(wbox, spts, half * z))
                                break
                    if hit:
                        key = (a.id, w.text, b.id)
                        if key in found or any(k[0] == b.id and k[2] == a.id for k in found):
                            continue
                        found[key] = Issue("collide", s.name, a.id, b.id, zoom=z, push=_push(wbox, hit[1]), msg=(
                            f"{s.name} {a.id}: '{w.text}' collides with {b.id} ({hit[0]}; gap < {MIN_GAP_PX}px); "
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
    prev: dict[str, Placed] = {}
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
        if len(on_screen) > MAX_VISIBLE_TEXT:
            notes.append(f"{s.name}: {len(on_screen)} worded elements on screen (max {MAX_VISIBLE_TEXT}): {sorted(on_screen)}; "
                         "let old words exit")
        prev, prev_words = placed, on_screen
    return notes
