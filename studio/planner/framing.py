"""Diagram cameras from the drawing's own bounds: punch-ins that never cut an element at the frame edge, and wide
shots zoomed to fill.

The spine diagram has a full layout model (`studio.schemas.diagram_layout`: auto-focus `{"on": [ids]}` is
computed there and widened until no word is cut). The Money Pipe is a bespoke component with hand-tuned named foci
(MoneyPipe.tsx `FOCI`); some of them crop a neighbour in half (the card at the frame's left edge in a box
punch-in). This module is the Money Pipe's bounds export: each element's box at rest in diagram units (1920x1080,
mirroring the geometry `G` in MoneyPipe.tsx, labels included), which elements are on screen in each state, and a fit
that the renderer takes as an explicit camera (`cam: [cx, cy, zoom]`, `from_cam`).

The fit, for a set of target elements:
  1. the targets' union box plus a margin must sit inside the screen's safe area (captions and chrome kept clear);
  2. every other visible element must be either wholly in the clear frame (above the caption band, off the chrome)
     or wholly out of frame - never cut, never under the caption or the chrome (`clash`);
  3. among the frames that satisfy (1) and (2), the tightest zoom wins, and at that zoom the best balanced frame
     (`imbalance`: the on-screen nodes' centre on the picture's; the smaller shift breaks ties).
The camera model is MoneyPipe's own: screen = (p - c) * z + (960, 470), with the same clamp that keeps the frame on
the drawing.
"""
from __future__ import annotations

from functools import lru_cache

Box = tuple[float, float, float, float]

# element boxes at rest, diagram units (labels included); see MoneyPipe.tsx G and the draw code
PIPE_BOXES: dict[str, Box] = {
    "card": (150, 318, 350, 500),     # MoneyPipe G.card.x 250 (was 200): YOUR CARD title-safe under the beat push
    "partner": (410, 318, 632, 528),
    "flights": (890, 100, 1030, 216),
    "reservoir": (828, 240, 1092, 588),
    "seal": (1532, 296, 1748, 560),
    "outlet": (1076, 300, 1572, 532),
    # the exits: a door each, its tracked-caps word above it (BANKRUPTCY is ~250 units wide)
    # (MoneyPipe G.exits x 530/750/1130/1455: the words 1.5 em apart; DEFAULT, exit:2's tripwire word, runs right)
    "exit:0": (440, 120, 620, 252),
    "exit:1": (630, 120, 870, 252),
    "exit:2": (1020, 120, 1410, 262),
    "exit:3": (1330, 120, 1580, 252),
    # small parts that read as words: the coins and the pipe labels
    "coin2": (782, 290, 842, 350),
    "coin1": (1120, 370, 1180, 430),
    "cash_label": (1236, 290, 1344, 322),
    "outlet_label": (1096, 500, 1264, 534),
    "box": (798, 598, 1124, 842),
    "valve": (614, 284, 822, 450),   # the DAILY stamp sits left of the valve, clear of the 2¢ coin
    "ledger": (1296, 648, 1484, 842),
    "ownership": (1076, 400, 1784, 664),   # the return wire runs at x 1772 (was 1800: in the margin)
    "door": (1528, 680, 1752, 832),
    "dial": (1228, 400, 1572, 624),
    "gauge": (801, 318, 1119, 452),   # the gauge box widened for its 24px label
}
EXITS = ("exit:0", "exit:1", "exit:2", "exit:3")
# connectors: pipes and wires run between nodes; a frame may cut them (a cut line reads as "continues"), never a node.
# A connector that stays in frame must not end in the margin outside title safe (a line run along the frame's edge)
CROP_OK = {"outlet", "ownership"}
# which elements each state puts on screen (cumulative), as the state table in MoneyPipe.tsx draws them
PIPE_STATE_ADDS = {
    "S1": ("card", "partner", "reservoir", "seal", "outlet", "flights", "coin2", "coin1", "cash_label", "outlet_label"),
    "S2": (),
    "S3": ("box",) + EXITS,
    "S4": ("valve", "ledger", "ownership"),
    "S5": ("door",),
    "S6": ("dial",),
    "S7": (),
    "S8": (),
    "S9": ("gauge",),
}
# a named focus -> the elements it is about (the planner's foci; the renderer's FOCI names)
FOCUS_ON = {
    "machine": ("card", "partner", "reservoir", "seal", "flights"),
    "inlets": ("partner", "flights", "reservoir"),
    "card": ("card",),
    "reservoir": ("reservoir",),
    "exits": EXITS,
    "box": ("box",),
    "valve": ("valve",),
    "ledger": ("ledger",),
    "dial": ("dial",),
    "seal": ("seal",),
    "gauge": ("gauge",),
}
# the screen area a diagram may use: title-safe sides, the chapter chrome above, the caption band below
SAFE: Box = (96.0, 96.0, 1824.0, 880.0)
SAFE_WIDE: Box = (60.0, 64.0, 1860.0, 880.0)   # a wide shot may use more of the frame's sides (its words are big)
# what no element may touch on screen unless it is wholly out of frame: the caption band (a one-line pill's top is ~902;
# 880 leaves its padding) and the chrome, the chapter tag top-left and the "by Line Item" mark bottom-right. Was: only
# the frame's edge was checked, so ep01 set "Premier" and CAYMAN CO. under the caption (u062, u063), NEW PROGRAM under
# "by Line Item" (u062) and DEVALUE against the chapter tag (u063, u098, u101)
CAPTION_TOP = 880.0
# The zones are the layout model's (diagram_layout BANDS["tag"], BRAND), which MoneyPipe's camera fade also keeps clear.
# Was: the tag's own words (36..300) and the bug's (1750..1900), so FLIGHTS sat in the tag's corner at x 413..620
# (ep01 u037, u040, u045, u046) and MOVE MONEY in u053, u056
CHROME: tuple[Box, ...] = ((0.0, 0.0, 660.0, 82.0), (1640.0, 1016.0, 1920.0, 1080.0))
ZOOM = (1.0, 2.2)
MARGIN = 48.0


def visible(state: str, *, exits: bool = False, hidden: tuple[str, ...] = ()) -> list[str]:
    order = list(PIPE_STATE_ADDS)
    k = order.index(state) if state in order else 0
    out: list[str] = []
    for s in order[:k + 1]:
        out += PIPE_STATE_ADDS[s]
    if exits:
        out += EXITS
    if state == "S8":
        out = [e for e in out if e != "ledger"]
    part_of = {"ownership": "ownership", "ledger": "ledger", "door": "door", "dial": "dial"}
    out = [e for e in dict.fromkeys(out) if part_of.get(e) not in hidden]
    return out


def _clamp(cx: float, cy: float, z: float) -> tuple[float, float]:
    """MoneyPipe keeps the frame on the drawing: the same clamp, so the prediction is what renders."""
    hw, hh = 960 / z, 470 / z
    return min(1920 - hw, max(hw, cx)), min(1080 - hh, max(hh - 40, cy))


def to_screen(b: Box, cam: tuple[float, float, float]) -> Box:
    cx, cy, z = cam
    return ((b[0] - cx) * z + 960, (b[1] - cy) * z + 470, (b[2] - cx) * z + 960, (b[3] - cy) * z + 470)


def _inside(b: Box, a: Box, tol: float = 0.5) -> bool:
    return b[0] >= a[0] - tol and b[1] >= a[1] - tol and b[2] <= a[2] + tol and b[3] <= a[3] + tol


def _outside(b: Box, a: Box) -> bool:
    return b[2] <= a[0] or b[0] >= a[2] or b[3] <= a[1] or b[1] >= a[3]


def cut(cam: tuple[float, float, float], elements: list[str], frame: Box = (0, 0, 1920, 1080)) -> list[str]:
    """Elements the frame cuts (partly in, partly out)."""
    out = []
    for e in elements:
        s = to_screen(PIPE_BOXES[e], cam)
        if not _inside(s, frame) and not _outside(s, frame):
            out.append(e)
    return out


def _hits(b: Box, a: Box) -> bool:
    return not _outside(b, a)


def clash(cam: tuple[float, float, float], elements: list[str]) -> list[str]:
    """Elements on screen (after the beat push) that the frame edge cuts, that reach into the caption band, or that
    touch the chrome. An element wholly out of frame is fine."""
    frame = (0.0, 0.0, 1920.0, 1080.0)
    clear = (0.0, 0.0, 1920.0, CAPTION_TOP)
    out = []
    for e in elements:
        r = to_screen(PIPE_BOXES[e], cam)
        s = pushed(r)
        if _outside(r, frame) and _outside(s, frame):
            continue
        if e in CROP_OK:
            # with and without the push (a pipe beat may hold still): a line cut by the frame either way, or inside
            if in_margin(r) or in_margin(s):
                out.append(e)
            continue
        if not _inside(s, clear) or any(_hits(s, c) for c in CHROME):
            out.append(e)
    return out


def in_margin(s: Box) -> bool:
    """A connector's side edge inside the frame but outside title safe: the line runs along the frame's edge (cut
    by the frame, it reads as "continues", which is fine)."""
    return SAFE[2] < s[2] <= 1920.0 or 0.0 <= s[0] < SAFE[0]


def union(ids) -> Box:
    bs = [PIPE_BOXES[i] for i in ids if i in PIPE_BOXES]
    return (min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs))


@lru_cache(maxsize=512)
def fit(targets: tuple[str, ...], on_screen: tuple[str, ...], zmax: float = ZOOM[1], wide: bool = False,
        accent: str | None = None) -> tuple[float, float, float]:
    """The best balanced of the tightest cameras that hold `targets` in the safe area and cut no element of
    `on_screen`; of those, one that keeps `accent` title-safe after the beat push if any does (balance never frames
    the accent out)."""
    targets = tuple(t for t in targets if t in PIPE_BOXES and t in on_screen) or tuple(on_screen)
    SAFE = SAFE_WIDE if wide else globals()["SAFE"]
    MARGIN = 12.0 if wide else globals()["MARGIN"]
    tb = union(targets)
    tb = (tb[0] - MARGIN, tb[1] - MARGIN, tb[2] + MARGIN, tb[3] + MARGIN)
    sw, sh = SAFE[2] - SAFE[0], SAFE[3] - SAFE[1]
    scx, scy = (SAFE[0] + SAFE[2]) / 2, (SAFE[1] + SAFE[3]) / 2
    z_hi = min(zmax, sw / (tb[2] - tb[0]), sh / (tb[3] - tb[1]))
    z = max(ZOOM[0], z_hi)
    others = [e for e in on_screen if e in PIPE_BOXES]
    best = None
    while z >= ZOOM[0] - 1e-9:
        # centre the targets in the safe area, then try small shifts that push a cut neighbour wholly out or in
        cx0 = (tb[0] + tb[2]) / 2 - (scx - 960) / z
        cy0 = (tb[1] + tb[3]) / 2 - (scy - 470) / z
        # every shift that holds the targets and cuts nothing; the best balanced wins (the shift's size breaks ties).
        # Was: the first (smallest) shift, so a card punch-in at the drawing's left edge kept the machine piled left
        # with the right third empty (ep01 u029: right margin 3.7x the left)
        seen = set()
        for dx, dy in _shifts():
            cx, cy = _clamp(cx0 + dx / z, cy0 + dy / z, z)
            cam = (round(cx, 1), round(cy, 1), round(z, 3))
            if cam in seen:
                continue
            seen.add(cam)
            if not _inside(to_screen(tb, cam), (SAFE[0] - MARGIN, SAFE[1] - MARGIN, SAFE[2] + MARGIN, SAFE[3] + MARGIN)):
                continue
            if clash(cam, others):
                continue
            score = imbalance(cam, others) + BALANCE_SHIFT * (abs(dx) + abs(dy)) / 1920
            if accent and accent in PIPE_BOXES and not accent_safe(cam, accent):
                score += 10.0
            if best is None or score < best[0] - 1e-9:
                best = (score, cam)
        if best:
            return best[1]
        z = round(z - 0.04, 3)
    # nothing at any zoom keeps every neighbour whole: the whole drawing
    cx, cy = _clamp(960, 470, 1.0)
    return (cx, cy, 1.0)


BALANCE_SHIFT = 0.05   # a fit's shift (share of the frame) costs this much balance: the nearest of equally balanced frames


def imbalance(cam: tuple[float, float, float], elements: list[str]) -> float:
    """How far the drawn nodes on screen lean: the offset of their area-weighted centre (clipped to the frame above
    the caption band) from the picture's centre, as a share of the frame across, plus half of it down. Connectors that
    may run off (CROP_OK) and nodes wholly out of frame are not counted. 0 for a centred picture."""
    tot = sx = sy = 0.0
    for e in elements:
        if e in CROP_OK or e not in PIPE_BOXES:
            continue
        b = to_screen(PIPE_BOXES[e], cam)
        b = (max(0.0, b[0]), max(0.0, b[1]), min(1920.0, b[2]), min(CAPTION_TOP, b[3]))
        a = (b[2] - b[0]) * (b[3] - b[1])
        if b[2] > b[0] and b[3] > b[1]:
            tot += a
            sx += a * (b[0] + b[2]) / 2
            sy += a * (b[1] + b[3]) / 2
    if not tot:
        return 0.0
    return abs(sx / tot - 960.0) / 1920.0 + 0.5 * abs(sy / tot - CAPTION_TOP / 2) / CAPTION_TOP


@lru_cache(maxsize=1)
def _shifts() -> list[tuple[float, float]]:
    pts = [(dx, dy) for dx in range(-720, 721, 40) for dy in range(-400, 401, 40)]
    return sorted(pts, key=lambda p: (abs(p[0]) + abs(p[1]), p))


# the accent (MoneyPipe DEFAULT_ACCENT / props.accent) -> the element it lights; names that are elements map to themselves
DEFAULT_ACCENT = {"S1": "card", "S2": "reservoir", "S3": "box", "S4": "valve", "S5": "thread", "S6": "dial", "S7": "counter",
                  "S8": "card", "S9": "card"}
ACCENT_ON = {"thread": "exit:2", "flights": "flights", "partner": "partner", "outlet": "outlet_label"}
# the beat camera's push (renderer beats/Camera.tsx push_in: 1.045 about (0.5, 0.46) of the frame) scales the picture
# after the diagram's own camera: the accent must still be title-safe at its end
BEAT_PUSH = (1.045, 960.0, 0.46 * 1080)


def accent_element(props: dict, state: str) -> str | None:
    a = props.get("accent") or DEFAULT_ACCENT.get(state)
    e = ACCENT_ON.get(a, a) if a else None
    # a connector (the ownership wire runs to the seal at the drawing's edge) may run on past the frame like any pipe
    return e if e in PIPE_BOXES and e not in CROP_OK else None


def pushed(b: Box, push: tuple[float, float, float] = BEAT_PUSH) -> Box:
    k, ox, oy = push
    return ((b[0] - ox) * k + ox, (b[1] - oy) * k + oy, (b[2] - ox) * k + ox, (b[3] - oy) * k + oy)


def accent_safe(cam: tuple[float, float, float], element: str) -> bool:
    """The accented element wholly inside the title-safe area, after the beat camera's push."""
    return _inside(pushed(to_screen(PIPE_BOXES[element], cam)), SAFE)


def _keep_accent(cam: tuple[float, float, float], acc: str | None, core: tuple[str, ...], vis: tuple[str, ...],
                 wide: bool) -> tuple[float, float, float]:
    """A camera that frames the accent out (S1 "machine" with the card accented put the card wholly off the left
    edge) is refitted with the accent among its targets, pulled back step by step until the accent is title-safe
    after the beat push; every step is still a fit (no neighbour cut)."""
    if acc is None or acc not in vis or accent_safe(cam, acc):
        return cam
    targets = tuple(dict.fromkeys(core + (acc,)))
    others = [e for e in vis if e in PIPE_BOXES]
    for w in ((wide, False) if wide else (False,)):
        z = ZOOM[1]
        while z >= ZOOM[0] - 1e-9:
            c = fit(targets, vis, zmax=round(z, 3), wide=w, accent=acc)
            if accent_safe(c, acc) and not clash(c, others):
                return c
            z = min(round(z - 0.02, 3), c[2] - 0.02) if c[2] < z else round(z - 0.02, 3)
    # the whole drawing, shifted (inside the clamp) to bring the accent in
    for dy in range(0, 81, 10):
        for sgn in (1, -1):
            cx, cy = _clamp(960, 470 + sgn * dy, 1.0)
            c = (cx, round(cy, 1), 1.0)
            if accent_safe(c, acc):
                return c
    return cam


def pipe_cam(props: dict, *, focus_key: str = "focus") -> tuple[float, float, float] | None:
    """The camera for a Money Pipe beat's focus (or from_focus) from the bounds model; None for S7 (copies). The
    accented element is never framed out: it is kept wholly inside the title-safe area (accent_safe)."""
    state = props.get("from_state" if focus_key == "from_focus" else "state") or props.get("state") or "S1"
    if state == "S7":
        return None
    hidden = tuple(props.get("hide") or ()) if focus_key == "focus" else ()
    vis = visible(state, exits=bool(props.get("exits")), hidden=hidden)
    if focus_key == "focus" and props.get("reveal"):
        vis = list(dict.fromkeys(vis + [r for r in props["reveal"] if r in PIPE_BOXES]))
    name = props.get(focus_key) or ("all" if state not in ("S1", "S2") else "machine")
    acc = accent_element(props, state)
    if name == "all":
        # the wide shot: the machine, filled; the small card sidecar may fall wholly out of frame (never cut) unless
        # it is the accent
        core = tuple(e for e in vis if e != "card") if len(vis) > 6 else tuple(vis)
        return _keep_accent(fit(core, tuple(vis), wide=True, accent=acc), acc, core, tuple(vis), True)
    if name == "machine":
        # the base machine is wider than the safe area with its card: frame the rest, wide, and let the card go whole
        # unless it is the accent
        core = tuple(t for t in FOCUS_ON["machine"] if t in vis and t != "card") or tuple(vis)
        return _keep_accent(fit(core, tuple(vis), wide=True, accent=acc), acc, core, tuple(vis), True)
    targets = tuple(t for t in FOCUS_ON.get(name, ()) if t in vis) or tuple(vis)
    return _keep_accent(fit(targets, tuple(vis), accent=acc), acc, targets, tuple(vis), False)


__all__ = ["PIPE_BOXES", "visible", "fit", "cut", "clash", "pipe_cam", "to_screen", "union"]
