"""v2.8 Evolving diagrams: ONE declarative spec per episode, rendered by one component (`spine_diagram`).

An episode's spine (ep01's Money Pipe, ep02's Forever Scale, ...) is data, not a new component: a list of
primitives (a beam/scale, tokens, containers with a level, flows/pipes, arrows, counters, labels, gauges,
stamps, groups) and states S1..Sn written as diffs over them. The renderer (renderer/src/kit/stage/SpineDiagram.tsx)
interpolates two states with physical transitions: a beam tips toward the weights actually drawn on its pans as a
damped spring (it overshoots and settles), gauge needles spring, dropped tokens fall with gravity, hung tags swing,
flows run on absolute time. A scene that names `from_state` opens exactly as the previous scene closed (frame-exact
chaining, as the Money Pipe), and plays the change on its `land` sync; a `land` sync targeted at an element id lands
that element on its own word. See docs/STAGE.md "Evolving diagrams".
"""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Kind = Literal["beam", "token", "container", "flow", "arrow", "counter", "label", "gauge", "stamp", "group"]
Glyph = Literal["brick", "seat", "card", "coin", "chip", "seal", "lock", "tag", "box", "banknote", "plane", "latch", "dial",
                "gate", "plate", "key", "doc"]
FlowStyle = Literal["pipe", "dots", "glyphs", "arrow"]
Font = Literal["caps", "serif", "display"]

# what a state may change on an element (numbers interpolate; text keys swap at the midpoint, a flip or a strike)
NUM_KEYS = ("show", "x", "y", "value", "weight", "grey", "fall", "rate", "dir", "width", "level", "scale", "rot",
            "cut_left", "cut_right", "strength", "lit")
TEXT_KEYS = ("text", "sub", "label")
TIMING_KEYS = ("at", "dur")
ANCHORS = ("left", "right", "left_chain", "right_chain", "pivot")
ID = r"^[a-z][a-z0-9_]{0,31}$"
FRAME = (-400.0, 2320.0, -400.0, 1480.0)  # where an element may be placed (off frame is allowed, a little)
SELF_EVIDENT = frozenset({"plane", "coin", "banknote", "lock", "key", "chip", "dial"})  # pictograms that need no name
MAX_CHANGES_UNTIMED = 12  # a state that changes more than this without `at` times is a slideshow, not a beat

Ref = str | list[float]


class DiagramElement(BaseModel):
    """One primitive. Static fields describe it; a state's `set` changes its animatable keys (NUM_KEYS, TEXT_KEYS)."""
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    id: str = Field(pattern=ID)
    kind: Kind
    glyph: Glyph | None = Field(None, description="token: its shape; flow 'glyphs': what travels")
    x: float = 960
    y: float = 540
    on: str | None = Field(None, description="'<beam>:left|right|left_chain|right_chain|pivot' or an element id: "
                           "placed relative to it (dx, dy) and moving with it")
    dx: float = 0
    dy: float = 0
    parent: str | None = Field(None, description="a group: the element is drawn in the group's frame")
    size: float = Field(1, gt=0.1, le=4)
    w: float | None = Field(None, gt=0, le=2400)
    h: float | None = Field(None, gt=0, le=1400)
    text: str | None = Field(None, max_length=40)
    sub: str | None = Field(None, max_length=40)
    label: str | None = Field(None, max_length=48)
    font: Font = "caps"
    font_size: float | None = Field(None, ge=12, le=240)
    anchor: Literal["start", "middle", "end"] = "middle"
    from_: Ref | None = Field(None, alias="from")
    to: Ref | None = None
    via: list[float] | None = Field(None, min_length=2, max_length=2)
    style: FlowStyle | Literal["round", "rect"] | None = None
    # beam
    length: float = Field(420, gt=40, le=900, description="beam: half its length (pivot to tip)")
    hang: float = Field(290, gt=40, le=700, description="beam: tip to the pan's rim")
    chain: float = Field(150, gt=10, le=600, description="beam: tip to the ring the pan's V hangs from")
    pan_width: float = Field(150, gt=20, le=400, description="beam: half a pan")
    max_tilt: float = Field(20, gt=0, le=40)
    cut_at: float = Field(112, gt=0, le=600, description="beam: where on the chain a cut parts it (from the tip)")
    base: bool = Field(True, description="beam: draw the pillar, the plinth and the pointer arc")
    # counters and gauges
    min: float = 0
    max: float = 100
    prefix: str = ""
    suffix: str = ""
    decimals: int = Field(0, ge=0, le=3)
    # behaviour
    dotted: bool = False
    drop: bool = Field(False, description="enters by falling (its weight counts on impact)")
    swing: bool = Field(False, description="hangs on a string from its `on` anchor and swings when it changes")
    change: Literal["fade", "flip", "strike", "roll"] = "fade"
    drift: bool = Field(False, description="dial: turns freely on its own")
    enter: str | None = Field(None, description="the state it appears in (default: the first)")
    exit: str | None = Field(None, description="the state it is gone in")
    # animatable base values
    weight: float = 0
    value: float = 0
    rate: float = 1
    width: float = 1
    level: float = 0
    scale: float = 1
    strength: float = Field(1, ge=0, le=1, description="opacity at rest (a part drawn faint that nobody looks at)")
    crop_ok: bool = Field(False, description="the frame may cut it (a deliberate bleed); words are never cut otherwise")
    covers: list[str] = Field(default_factory=list, max_length=6,
                              description="an overlay meant to cover these elements (a stamp on a brick): their words hide")
    of: str | None = Field(None, description="a title or caption: the part or group it names (a miniature's caption lives "
                           "outside the miniature, so nothing else ties them); the layout keeps it with that part")

    @model_validator(mode="after")
    def _kind_fields(self) -> "DiagramElement":
        if self.kind == "token" and not self.glyph:
            raise ValueError(f"{self.id}: a token needs a glyph")
        if self.kind in ("flow", "arrow") and (self.from_ is None or self.to is None):
            raise ValueError(f"{self.id}: a {self.kind} needs from and to")
        if self.kind == "flow" and self.style == "glyphs" and not self.glyph:
            raise ValueError(f"{self.id}: a glyph flow needs a glyph")
        if self.kind in ("label", "stamp") and not self.text:
            raise ValueError(f"{self.id}: a {self.kind} needs text")
        if self.kind == "gauge" and self.max <= self.min:
            raise ValueError(f"{self.id}: gauge max must exceed min")
        return self


class DiagramState(BaseModel):
    """A state: a diff over the previous one. `set` maps element id (or '*' for all) to the keys it changes, plus
    optional timing: `at` (s after the land) and `dur` (s)."""
    model_config = ConfigDict(extra="forbid")

    name: str = Field(pattern=r"^S\d{1,2}$")
    what: str | None = Field(None, max_length=200, description="what the viewer should understand (the beat)")
    set: dict[str, dict[str, float | str]] = Field(default_factory=dict)
    focus: str | None = None
    focus_at: float = Field(0, ge=0, le=20, description="s after the land when the camera moves to `focus`")
    accent: str | None = None
    stagger: float = Field(0.6, ge=0, le=4, description="s between untimed changes, in element order")
    order: list[str] = Field(default_factory=list, description="the order untimed changes play in")

    @field_validator("set")
    @classmethod
    def _keys(cls, v: dict) -> dict:
        for eid, ch in v.items():
            bad = [k for k in ch if k not in NUM_KEYS + TEXT_KEYS + TIMING_KEYS]
            if bad:
                raise ValueError(f"set[{eid}]: unknown keys {bad}")
            for k, val in ch.items():
                if k in TEXT_KEYS and not isinstance(val, str):
                    raise ValueError(f"set[{eid}].{k}: text")
                if k not in TEXT_KEYS and isinstance(val, str):
                    raise ValueError(f"set[{eid}].{k}: a number")
        return v


class AutoFocus(BaseModel):
    """A focus computed from elements' boxes (studio.schemas.diagram_layout.auto_focus), widened until no word is cut."""
    model_config = ConfigDict(extra="forbid")

    on: list[str] = Field(min_length=1, max_length=12, description="element ids, or beam anchors ('scale:right': what sits there)")
    margin: float = Field(80, ge=0, le=400)
    zoom_max: float = Field(2.2, ge=1, le=4)


class DiagramSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=ID)
    title: str | None = Field(None, max_length=80)
    short_title: str | None = Field(None, max_length=24, description="the chapter tag (default: the title, shortened)")
    fit: bool = Field(True, description="each wide state's camera fits the drawing to the safe area")
    subject: list[str] = Field(default_factory=list, description="what must fill the wide view (default: the whole drawing)")
    foci: dict[str, list[float] | AutoFocus] = Field(
        default_factory=dict, description='camera targets: name -> [x, y, zoom], or {"on": [ids], "margin": 80} (computed)')
    elements: list[DiagramElement] = Field(min_length=1, max_length=120)
    states: list[DiagramState] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def _references(self) -> "DiagramSpec":
        errs = spec_errors(self)
        if errs:
            raise ValueError("; ".join(errs[:12]))
        return self

    def state_names(self) -> list[str]:
        return [s.name for s in self.states]

    def element(self, eid: str) -> DiagramElement | None:
        return next((e for e in self.elements if e.id == eid), None)


def _ref_ok(ref, ids: set[str], beams: set[str]) -> bool:
    if isinstance(ref, list):
        return len(ref) == 2
    if ":" in ref:
        b, a = ref.split(":", 1)
        return b in beams and a in ANCHORS
    return ref in ids


def spec_errors(spec: DiagramSpec) -> list[str]:
    """Hard errors: a spec the renderer cannot draw. (Soft advice: `check_spec`.)"""
    errs: list[str] = []
    ids = [e.id for e in spec.elements]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        errs.append(f"duplicate element ids {dup}")
    idset = set(ids)
    beams = {e.id for e in spec.elements if e.kind == "beam"}
    groups = {e.id for e in spec.elements if e.kind == "group"}
    names = [s.name for s in spec.states]
    if len(set(names)) != len(names):
        errs.append("duplicate state names")
    if names != sorted(names, key=lambda n: int(n[1:])):
        errs.append("states must run in order (S1, S2, ...)")
    for name, f in spec.foci.items():
        if isinstance(f, AutoFocus):
            bad = [i for i in f.on if not _ref_ok(i, idset, beams) or isinstance(i, list)]
            if bad:
                errs.append(f"focus {name}: on names unknown elements {bad} (list element ids, or a beam anchor like "
                            f"'<beam>:right' for what sits on that pan)")
        elif len(f) != 3 or not 0.3 <= f[2] <= 4:
            errs.append(f"focus {name}: [x, y, zoom] with zoom 0.3-4")
    bad = [i for i in spec.subject if i not in idset]
    if bad:
        errs.append(f"subject names unknown elements {bad}")
    for e in spec.elements:
        if e.on and not _ref_ok(e.on, idset - {e.id}, beams):
            errs.append(f"{e.id}: on '{e.on}' names nothing")
        if e.parent and e.parent not in groups:
            errs.append(f"{e.id}: parent '{e.parent}' is not a group")
        for r in (e.from_, e.to):
            if r is not None and not _ref_ok(r, idset, beams):
                errs.append(f"{e.id}: endpoint {r!r} names nothing")
        if e.of is not None and (e.of not in idset or e.of == e.id):
            errs.append(f"{e.id}: of '{e.of}' names nothing")
        bad = [c for c in e.covers if c not in idset or c == e.id]
        if bad:
            errs.append(f"{e.id}: covers unknown elements {bad}")
        for s in (e.enter, e.exit):
            if s and s not in names:
                errs.append(f"{e.id}: state {s} does not exist")
        if e.enter and e.exit and names.index(e.exit) <= names.index(e.enter):
            errs.append(f"{e.id}: exit before enter")
    # `on` chains must not loop
    on = {e.id: e.on for e in spec.elements if e.on and ":" not in e.on}
    for start in on:
        seen, cur = set(), start
        while cur in on:
            if cur in seen:
                errs.append(f"{start}: `on` loops")
                break
            seen.add(cur)
            cur = on[cur]
    for s in spec.states:
        for eid in s.set:
            if eid != "*" and eid not in idset:
                errs.append(f"{s.name}: set names unknown element '{eid}'")
        for eid in s.order:
            if eid not in idset:
                errs.append(f"{s.name}: order names unknown element '{eid}'")
        if s.focus and s.focus != "all" and s.focus not in spec.foci:
            errs.append(f"{s.name}: focus '{s.focus}' is not in foci")
        if s.accent and s.accent != "none" and s.accent not in idset:
            errs.append(f"{s.name}: accent '{s.accent}' is not an element")
    return errs


def check_spec(spec: DiagramSpec) -> list[str]:
    """Soft advice for a spec that renders but may not read: too many words at once (a per-state budget), a state
    that changes nothing or too much at once, an element placed far off frame, nothing marked as the subject. (The
    hard layout rules, words too small or cut and an empty frame, are `diagram_layout.layout_errors`.)"""
    from .diagram_layout import blank_notes, density_notes
    notes: list[str] = []
    for e in spec.elements:
        if not e.on and not e.parent and not (FRAME[0] <= e.x <= FRAME[1] and FRAME[2] <= e.y <= FRAME[3]):
            notes.append(f"{e.id}: placed far off frame ({e.x:.0f}, {e.y:.0f})")
    prev_enter = {e.id for e in spec.elements if not e.enter or e.enter == spec.states[0].name}
    for i, s in enumerate(spec.states):
        entering = {e.id for e in spec.elements if e.enter == s.name} if i else prev_enter
        changed = entering | {k for k in s.set if k != "*"}
        if i and not changed:
            notes.append(f"{s.name}: changes nothing")
        untimed = [k for k in changed if "at" not in s.set.get(k, {})]
        if i and len(untimed) > MAX_CHANGES_UNTIMED:  # S1 builds: its untimed parts arrive together
            notes.append(f"{s.name}: {len(untimed)} untimed changes; time them (`at`) or split the state")
        if not s.accent:
            notes.append(f"{s.name}: no accent (what is the sentence about?)")
    # an actor drawn as a bare shape: a token at either end of a flow, not on a scale, with no words of its own
    ends = {r.split(":")[0] for e in spec.elements if e.kind in ("flow", "arrow") for r in (e.from_, e.to) if isinstance(r, str)}
    beams = {e.id for e in spec.elements if e.kind == "beam"}
    named = {k for s in spec.states for k, ch in s.set.items() if ch.get("label") or ch.get("text")}
    for e in spec.elements:
        if (e.kind == "token" and e.id in ends and e.glyph not in SELF_EVIDENT and not (e.label or e.text) and e.id not in named
                and (e.on or "").split(":")[0] not in beams):
            notes.append(f"{e.id}: a bare {e.glyph} at the end of a flow says nobody; give it a label (its name)")
    return notes + density_notes(spec) + blank_notes(spec)


def window(spec: DiagramSpec, e: DiagramElement, depth: int = 0) -> tuple[int, int]:
    """The state indices [enter, exit) an element is on stage in: its own, narrowed by its groups'."""
    names = spec.state_names()
    ei = names.index(e.enter) if e.enter else 0
    xi = names.index(e.exit) if e.exit else 10 ** 6
    parent = spec.element(e.parent) if e.parent else None
    if parent is not None and depth < 6:
        pe, px = window(spec, parent, depth + 1)
        ei, xi = max(ei, pe), min(xi, px)
    return ei, xi


def resolve(spec: DiagramSpec, state: str) -> dict[str, dict[str, float | str]]:
    """Every element's animatable values in `state` (the renderer's tableOf, mirrored for tests and tools)."""
    names = spec.state_names()
    k = names.index(state)
    out: dict[str, dict[str, float | str]] = {}
    for e in spec.elements:
        v: dict[str, float | str] = {"show": 0.0, "x": e.x, "y": e.y, "value": e.value, "weight": e.weight, "grey": 0.0,
                                     "fall": 0.0, "rate": e.rate, "dir": 1.0, "width": e.width, "level": e.level,
                                     "scale": e.scale, "rot": 0.0, "cut_left": 0.0, "cut_right": 0.0,
                                     "strength": e.strength, "lit": 0.0, "text": e.text or "", "sub": e.sub or "",
                                     "label": e.label or ""}
        ei, xi = window(spec, e)
        v["show"] = 1.0 if ei <= k < xi else 0.0
        for i, s in enumerate(spec.states[: k + 1]):
            # '*' (the whole diagram, e.g. it greys) touches only what is on stage in that state
            for key in ("*", e.id) if ei <= i < xi else (e.id,):
                for kk, val in s.set.get(key, {}).items():
                    if kk not in TIMING_KEYS:
                        v[kk] = val.split(" | ")[-1] if isinstance(val, str) else val
        out[e.id] = v
    return out


def spec_json_schema() -> dict:
    return DiagramSpec.model_json_schema(by_alias=True)


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9_]", "_", text.lower())[:32].strip("_") or "d"
