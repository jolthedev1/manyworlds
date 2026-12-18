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
    w = text_w(text, px, font)
    x0 = x - w / 2 if anchor == "middle" else x - w if anchor == "end" else x
    return (x0, y - 0.78 * px, x0 + w, y + 0.22 * px)


def layout(spec, state: str) -> dict[str, Placed]:
    """Every element on stage in `state`, at rest: world box, words, scale (the renderer's pos() and drawing, at rest)."""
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

    def group_chain(gid: str | None, depth: int = 0) -> list[tuple[float, float, float]]:
        if not gid or depth > 6:
            return []
        g = by[gid]
        return group_chain(g.parent, depth + 1) + [(num(gid, "x"), num(gid, "y"), num(gid, "scale"))]

    def to_world(box: Box, chain: list[tuple[float, float, float]]) -> Box:
        x0, y0, x1, y1 = box
        for gx, gy, gs in reversed(chain):  # innermost group first
            x0, y0, x1, y1 = gx + gs * x0, gy + gs * y0, gx + gs * x1, gy + gs * y1
        return (x0, y0, x1, y1)

    def cut_away(e) -> bool:
        """On a pan (or below the cut on a chain) whose chain is cut: it fell with the pan and is gone."""
        ref, _, anchor = (e.on or "").partition(":")
        if ref in beams and anchor:
            side = "left" if anchor.startswith("left") else "right"
            below = anchor in ("left", "right") or e.dy > by[ref].cut_at
            return below and num(ref, f"cut_{side}") > 0.99
        return bool(e.on) and ref in by and cut_away(by[ref])  # `on` chains never loop (spec_errors)

    out: dict[str, Placed] = {}
    for e in spec.elements:
        if e.kind == "group" or num(e.id, "show") < 0.5 or cut_away(e):
            continue
        v = vals[e.id]
        text, sub, label = str(v["text"]), str(v["sub"]), str(v["label"])
        words: list[Word] = []
        boxes: list[Box] = []
        content = True
        if e.kind == "beam":
            b = beams[e.id]
            x, y = b["pivot"]
            boxes.append((x - e.length - 20, y - (156 if e.base else 30), x + e.length + 20, y + 30))
            for side, tip in (("L", b["tipL"]), ("R", b["tipR"])):
                if b["drop" + side] < 600:
                    boxes.append((tip[0] - e.pan_width - 12, tip[1] - 14, tip[0] + e.pan_width + 12, tip[1] + e.hang + 42 + b["drop" + side]))
            if e.base:
                boxes.append((x - 330, y, x + 330, y + 622))
            if label:
                words.append(Word("label", label, TXT["beam_label"]))
                boxes.append(text_box(x, y - 180, label, TXT["beam_label"]))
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
            boxes.append((x + g[0] * s, y + g[1] * s, x + g[2] * s, y + g[3] * s))
            for role, t, px in _glyph_words(e.glyph, text, sub):
                words.append(Word(role, t, px * s, key=role == "text" and bool(KEY.search(t))))
            if label:
                lp = (e.font_size or TXT["token_label"]) * s
                words.append(Word("label", label, lp))
                boxes.append(text_box(x, y + (44 + 0.4 * (e.font_size or TXT["token_label"])) * s, label, lp))
            if num(e.id, "fall") > 0.02:
                content = False
        elif e.kind == "container":
            x, y = pos(e.id)
            w, h = e.w or 230, e.h or 270
            boxes.append((x - w / 2 - 10, y - h, x + w / 2 + 10, y))
            if label:
                lp = e.font_size or TXT["container_label"]
                words.append(Word("label", label, lp))
                boxes.append(text_box(x, y + 46, label, lp))
        elif e.kind in ("flow", "arrow"):
            content = False
            if label:
                words.append(Word("label", label, e.font_size or TXT["flow_label"]))
            boxes.append(_flow_box(spec, e, pos, beams, by))
        elif e.kind == "counter":
            x, y = pos(e.id)
            size = (e.font_size or TXT["counter"]) * float(v["scale"])
            main = text or f"{e.prefix}{float(v['value']):,.{e.decimals}f}{e.suffix}"
            words.append(Word("text", main, size, key=bool(KEY.search(main))))
            boxes.append(text_box(x, y, main, size, e.font if e.font != "caps" else "display", e.anchor))
            lp = max(TXT["counter_label"], size * 0.3)
            if label:
                words.append(Word("label", label, lp))
                boxes.append(text_box(x, y + size * 0.42 + 14, label, lp, "caps", e.anchor))
            if sub:
                words.append(Word("sub", sub, TXT["counter_sub"]))
                boxes.append(text_box(x, y + size * 0.42 + 22 + lp, sub, TXT["counter_sub"], "caps", e.anchor))
        elif e.kind == "label":
            x, y = pos(e.id)
            px = (e.font_size or TXT["label"]) * float(v["scale"])
            words.append(Word("text", text, px, key=bool(KEY.search(text))))
            boxes.append(text_box(x, y, text, px, e.font, e.anchor))
        elif e.kind == "gauge":
            x, y = pos(e.id)
            r = 100 * e.size
            boxes.append((x - r - 4, y - r - 4, x + r + 4, y + r + 4))
            if label:
                words.append(Word("label", label, TXT["gauge_label"] * e.size))
            words.append(Word("text", f"{e.prefix}{int(round(float(v['value'])))}{e.suffix}", TXT["gauge_value"] * e.size, key=True))
        elif e.kind == "stamp":
            x, y = pos(e.id)
            s = e.size
            if e.style == "rect":
                w = (e.w or max(200, len(text) * 34)) * s
                boxes.append((x - w / 2 - 12, y - 52 * s, x + w / 2 + 12, y + 52 * s))
                words.append(Word("text", text, TXT["stamp_rect"] * s))
            else:
                r = 90 * s
                boxes.append((x - r, y - r, x + r, y + r))
                words.append(Word("text", text, (TXT["stamp_round_long"] if len(text) > 7 else TXT["stamp_round"]) * s))
                if sub:
                    words.append(Word("sub", sub, TXT["stamp_sub"] * s))
                    boxes.append(text_box(x, y + 126 * s, sub, TXT["stamp_sub"] * s))
        words = [w for w in words if w.text.strip()]
        chain = group_chain(e.parent)
        gs = math.prod(c[2] for c in chain) if chain else 1.0
        local = _union(boxes) or (0, 0, 0, 0)
        if local[1] > 1480 or local[3] < -400:  # fallen: gone from the picture
            content = False
        box = to_world(local, chain)
        out[e.id] = Placed(e.id, e.kind, box, gs, words, muted=gs < GROUP_TEXT_MIN,
                           faint=float(v["strength"]) < 0.4, content=content, crop_ok=e.crop_ok)
    return out


def _glyph_words(glyph: str | None, text: str, sub: str) -> list[tuple[str, str, float]]:
    T = TXT
    table = {
        "brick": [("text", text, T["brick"]), ("sub", sub, T["brick_sub"])],
        "tag": [("text", text, T["tag_long"] if len(text) > 9 else T["tag"]), ("sub", sub, T["tag_sub"])],
        "card": [("text", text, T["card"]), ("sub", sub, T["card_sub"])],
        "box": [("text", text, T["box_long"] if len(text) > 6 else T["box"]), ("sub", sub, T["box_sub"])],
        "banknote": [("text", text, T["banknote"])], "chip": [("text", text, T["chip"])], "latch": [("text", text, T["latch"])],
        "gate": [("text", text, T["gate"])], "plate": [("text", text, T["plate"])], "doc": [("text", text, T["doc"])],
    }
    return [w for w in table.get(glyph or "", []) if w[1]]


def _flow_box(spec, e, pos, beams, by) -> Box:
    pts = []
    for r in (e.from_, e.to):
        if isinstance(r, list):
            pts.append((r[0], r[1]))
        elif r and ":" in r:
            b = beams.get(r.split(":")[0])
            if b:
                pts.append(b["tipL"] if r.endswith("left") else b["tipR"])
        elif r in by:
            pts.append(pos(r))
    if e.via:
        pts.append(tuple(e.via))
    if not pts:
        return (0, 0, 0, 0)
    return (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))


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
    return bool(p.words) and not p.muted and not p.faint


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
                foci[s.focus] = auto_focus(placed, a["on"], a.get("margin", 80), a.get("zoom_max", 2.2))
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
            placed = next((pl for pl in (layout(spec, st.name) for st in spec.states) if all(i in pl for i in a["on"])),
                          layout(spec, spec.states[-1].name))
            foci[k] = auto_focus(placed, a["on"], a.get("margin", 80), a.get("zoom_max", 2.2))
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


def layout_errors(spec) -> list[str]:
    """Hard: words too small as rendered, words cut by the frame, a wide view that leaves the frame empty. `spec` is
    compiled first (fit, auto foci)."""
    spec = compile_spec(spec) if spec.fit or any(isinstance(v, dict) for v in spec.foci.values()) else spec
    errs: list[str] = []
    small: dict[str, tuple[float, str]] = {}
    for s in spec.states:
        name, f = camera_of(spec, s)
        z = f[2]
        placed = layout(spec, s.name)
        for p in placed.values():
            if p.muted or p.faint:
                continue
            scr = to_screen(p.box, f)
            if scr[2] < 0 or scr[0] > 1920 or scr[3] < 0 or scr[1] > 1080:
                continue  # not in the picture
            for w in p.words:
                px = w.px * p.gscale * z
                need = MIN_KEY_PX if w.key else MIN_TEXT_PX
                if px < need - 0.5:
                    ratio = need / max(px, 1)
                    if p.id not in small or ratio > small[p.id][0]:
                        small[p.id] = (ratio, f"{s.name} {p.id}: '{w.text}' renders {px:.0f}px (min {need}{' for a key number' if w.key else ''}); "
                                       f"{_fix(spec.element(p.id), ratio)}")
            if _worded(p) and not p.crop_ok and _cut(scr):
                errs.append(f"{s.name} {p.id}: its words are cut by the frame at focus '{name}'; widen the focus "
                            f"(write it {{\"on\": [ids]}} to compute it) or mark the element crop_ok")
        if name.startswith("fit_") or name == "all":
            subj = _expand(spec, spec.subject) if spec.subject else None
            box = content_box(placed, subj)
            if box:
                scr = to_screen(box, f)
                fill = ((scr[2] - scr[0]) * (scr[3] - scr[1])) / ((SAFE[2] - SAFE[0]) * (SAFE[3] - SAFE[1]))
                if fill < FILL_MIN:
                    errs.append(f"{s.name}: the drawing fills {fill:.0%} of the safe area (min {FILL_MIN:.0%}); "
                                f"{'turn fit on' if not spec.fit and name == 'all' else 'lay it out wider/taller (16:9), or bring the side parts in'}")
    return [m for _, m in sorted(small.values(), key=lambda t: t[1])] + errs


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
    cspec = compile_spec(spec) if spec.fit or any(isinstance(v, dict) for v in spec.foci.values()) else spec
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
