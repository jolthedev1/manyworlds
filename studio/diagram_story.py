"""v2.9 Story-level diagrams: the model writes the story, code does the geometry.

A drafted DiagramSpec asks a language model for pixel positions, sizes, flow paths and camera numbers, and it gets
them wrong (words collide, figures shrink, drawings sprawl). A `DiagramStory` asks only for what a writer knows:

- the parts: what each one is (a glyph, a counter, a label, a gauge, a stamp, a flow), its words, its weight on a
  scale, when it enters and leaves, and WHERE IT BELONGS in words: `place` ("right_pan", "pivot", "below",
  "on", ...) and `of` (the part it belongs to);
- the states: the sentence (`what`), the part it is `about` (the accent), the non-geometric changes (weights, values,
  texts, cuts, greys, timings) and an optional `close_up` (ids the camera moves to).

`compile_story` places every part on its anchor or beside the part it belongs to (measured from the layout model, not
guessed), sizes words for a phone, routes flows between parts, lays out the groups (a miniature scale, a twin), and
writes the foci as computed close-ups. `solve` then measures the result with the hard layout rules
(`diagram_layout.layout_issues`) and fixes what they find, deterministically: a word too small grows, a word that
collides is pushed clear (the lighter part moves), a flow's label slides off its path. What is left after the solver
is a story-level problem (too much on stage at once), reported back to the writer in its own terms.
"""
from __future__ import annotations

import json
import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .schemas.diagram import ID, NUM_KEYS, SELF_EVIDENT, TEXT_KEYS, TIMING_KEYS, DiagramSpec, Font, Glyph, check_spec
from .schemas.diagram_layout import HOLLOW_GLYPHS, Box, Issue, _compiled, _union, end_part, layout, layout_issues

ScalePlace = Literal["left_pan", "right_pan", "pivot", "chain", "chain_left", "pillar", "base"]
NearPlace = Literal["below", "above", "left_of", "right_of", "on"]
FramePlace = Literal["top_left", "top_right", "bottom_left", "bottom_right"]
Place = Literal["left_pan", "right_pan", "pivot", "chain", "chain_left", "pillar", "base",
                "below", "above", "left_of", "right_of", "on", "row", "top_left", "top_right", "bottom_left", "bottom_right",
                "title", "caption"]
STORY_KEYS = tuple(k for k in NUM_KEYS if k not in ("x", "y", "scale")) + TEXT_KEYS + TIMING_KEYS
GAP = 26.0                      # between a part and the part it belongs to (drawing units)
HUNG_GAP = 18.0                 # between an icon hung on a word and the word's letters (adrift_issues)
BEAM = {"x": 960.0, "y": 300.0, "length": 470.0, "hang": 300.0, "chain": 150.0, "pan_width": 175.0, "cut_at": 140.0}
MINI = (-20.0, 60.0, 0.36)      # a miniature scale's group (top left, read by shape)
TWIN_MAIN = (-52.0, 165.0, 0.45)  # when a twin enters, the main scale moves left and shrinks...
TWIN = (482.0, 90.0, 0.8)       # ...and the twin stands beside it
CORNERS = {"top_left": (380.0, 150.0), "top_right": (1480.0, 150.0), "bottom_left": (380.0, 840.0),
           "bottom_right": (1540.0, 840.0)}
ROW_SPANS = (1800.0, 1950.0, 2100.0, 2250.0, 2400.0)  # wider rows `build` tries when the default leaves problems
ROW_Y = 400.0                   # a pipeline's stations sit on this line, spread across the frame
SIZE = {"brick": 1.35, "tag": 1.35, "card": 1.2, "plate": 1.1, "box": 1.4, "seat": 1.3, "chip": 1.3, "lock": 1.3,
        "latch": 1.25, "dial": 1.3, "key": 1.2, "seal": 1.0, "banknote": 1.0, "coin": 1.0, "doc": 1.0, "plane": 1.0,
        "gate": 1.0}
LABEL_PX = {"normal": 40, "big": 72, "huge": 150}
COUNTER_PX = {"normal": 84, "big": 110, "huge": 150}
RIGID = {"scale": 100, "overlay": 90, "row": 60, "pan": 50, "near": 10, "corner": 20, "title": 15, "flow": 5}


class StoryScale(BaseModel):
    """A balance scale. `main` is the spine; a `mini` is a small one at the frame's edge, read by its shape (its parts'
    words drop: name it with a `caption`); a `twin` enters beside the main one, which moves aside and shrinks."""
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=ID)
    role: Literal["main", "mini", "twin"] = "main"
    enter: str | None = None
    exit: str | None = None


class StoryPart(BaseModel):
    """One part of the drawing, placed by code: `place` says where it belongs, `of` what it belongs to."""
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    id: str = Field(pattern=ID)
    kind: Literal["token", "counter", "label", "gauge", "stamp", "flow", "arrow", "container"]
    glyph: Glyph | None = None
    place: Place | None = Field(None, description="where it belongs (flows: omit; they run from -> to)")
    of: str | None = Field(None, description="a scale id (scale places, title, caption), a part id, or a scale "
                           "anchor '<scale>:left|right|left_chain|right_chain|pivot' (below/above/left_of/right_of/on)")
    text: str | None = Field(None, max_length=40)
    sub: str | None = Field(None, max_length=40)
    label: str | None = Field(None, max_length=48)
    font: Font = "caps"
    emphasis: Literal["normal", "big", "huge"] = "normal"
    weight: float = 0
    value: float = 0
    min: float = 0
    max: float = 100
    prefix: str = ""
    suffix: str = ""
    level: float = 0
    rate: float = 1
    width: float = 1
    style: Literal["pipe", "dots", "glyphs", "arrow", "round", "rect"] | None = None
    from_: str | None = Field(None, alias="from", description="a flow's start: a part id, '<scale>:left|right', or off_right|off_left|off_top|off_bottom")
    to: str | None = None
    loop: bool = Field(False, description="an arrow that comes round from below and back into `to` (a feedback loop)")
    dotted: bool = False
    drop: bool = False
    swing: bool = False
    change: Literal["fade", "flip", "strike", "roll"] = "fade"
    drift: bool = False
    strength: float = Field(1, ge=0, le=1)
    enter: str | None = None
    exit: str | None = None
    dx: float | None = Field(None, ge=-1200, le=1200, description="place 'on' an anchor ('<scale>:left' or a part): "
                             "an author's fixed offset from it, in drawing units (it hangs there, tipping with it)")
    dy: float | None = Field(None, ge=-1200, le=1200)

    @model_validator(mode="after")
    def _ok(self) -> "StoryPart":
        if self.kind in ("flow", "arrow"):
            if not self.from_ and not (self.loop and self.to):
                raise ValueError(f"{self.id}: a {self.kind} needs from (or loop: true) and to")
            if not self.to:
                raise ValueError(f"{self.id}: a {self.kind} needs to")
        elif not self.place:
            raise ValueError(f"{self.id}: needs a place")
        if self.kind == "token" and not self.glyph:
            raise ValueError(f"{self.id}: a token needs a glyph")
        if self.kind in ("label", "stamp") and not self.text:
            raise ValueError(f"{self.id}: a {self.kind} needs text")
        if self.place in ("below", "above", "left_of", "right_of", "on", "title", "caption") and not self.of:
            raise ValueError(f"{self.id}: place '{self.place}' needs `of` (what it belongs to)")
        if (self.dx is not None or self.dy is not None) and self.place != "on":
            raise ValueError(f"{self.id}: dx/dy anchor a part placed 'on' something (place: on, of: '<scale>:left')")
        return self


class Move(BaseModel):
    """A part that goes elsewhere in a state (lifted into a box): where to, in words; code computes where that is."""
    model_config = ConfigDict(extra="forbid")
    place: NearPlace
    of: str
    at: float | None = Field(None, ge=0, le=20)
    dur: float | None = Field(None, gt=0, le=6)


class StoryState(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(pattern=r"^S\d{1,2}$")
    what: str = Field(max_length=200, description="the state's sentence, with its figures")
    about: str = Field(description="the part (or scale) the sentence is about: the accent")
    changes: dict[str, dict[str, float | str]] = Field(default_factory=dict)
    order: list[str] = Field(default_factory=list)
    stagger: float = Field(0.6, ge=0, le=4)
    close_up: list[str] | None = Field(None, description="ids (or scale anchors) the camera closes in on")
    close_up_at: float = Field(0, ge=0, le=20)
    moves: dict[str, Move] = Field(default_factory=dict, description="a part that goes somewhere else in this state")

    @model_validator(mode="after")
    def _keys(self) -> "StoryState":
        for pid, ch in self.changes.items():
            bad = [k for k in ch if k not in STORY_KEYS]
            if bad:
                raise ValueError(f"{self.name} changes[{pid}]: {bad} are not story keys (positions and sizes are the "
                                 f"layout's; allowed: {', '.join(STORY_KEYS)})")
        return self


class DiagramStory(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=ID)
    title: str | None = Field(None, max_length=80)
    short_title: str | None = Field(None, max_length=24)
    scales: list[StoryScale] = Field(default_factory=list, max_length=4)
    parts: list[StoryPart] = Field(min_length=1, max_length=100)
    states: list[StoryState] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def _refs(self) -> "DiagramStory":
        errs = story_errors(self)
        if errs:
            raise ValueError("; ".join(errs[:12]))
        return self


def story_errors(story: DiagramStory) -> list[str]:
    errs = []
    scales = {s.id for s in story.scales}
    ids = [p.id for p in story.parts] + list(scales)
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        errs.append(f"duplicate ids {dup}")
    idset = set(ids)
    names = [s.name for s in story.states]
    if [s.role for s in story.scales].count("main") > 1:
        errs.append("at most one main scale")
    if story.scales and not any(s.role == "main" for s in story.scales):
        errs.append("a scale story needs one scale with role main")

    def ref_ok(r: str) -> bool:
        if r in ("off_right", "off_left", "off_top", "off_bottom"):
            return True
        if ":" in r:
            b, a = r.split(":", 1)
            return b in scales and a in ("left", "right", "left_chain", "right_chain", "pivot")
        return r in idset
    for p in story.parts:
        if p.place in ScalePlace.__args__ and not scales:
            errs.append(f"{p.id}: place '{p.place}' needs a scale (add one to scales)")
        if p.place in ScalePlace.__args__ + ("title", "caption") and p.of and p.of not in scales:
            errs.append(f"{p.id}: of '{p.of}' is not a scale")
        if p.place in NearPlace.__args__ and p.of and not ref_ok(p.of):
            errs.append(f"{p.id}: of '{p.of}' names nothing")
        if p.of == p.id:
            errs.append(f"{p.id}: belongs to itself")
        for r in (p.from_, p.to):
            if r and not ref_ok(r):
                errs.append(f"{p.id}: endpoint '{r}' names nothing")
        for s in (p.enter, p.exit):
            if s and s not in names:
                errs.append(f"{p.id}: state {s} does not exist")
    for s in story.states:
        if s.about not in idset:
            errs.append(f"{s.name}: about '{s.about}' is not a part")
        for k, mv in s.moves.items():
            if k not in idset or not ref_ok(mv.of):
                errs.append(f"{s.name}: moves {k} to '{mv.of}': names nothing")
        for k in list(s.changes) + s.order + (s.close_up or []):
            if k != "*" and not ref_ok(k):
                errs.append(f"{s.name}: names unknown part '{k}'")
    return errs


def lenient(raw: dict) -> tuple[dict, list[str]]:
    """Drop what a story may not say (a geometry key in a state's changes, an unknown field on a part) instead of
    refusing the whole draft: each drop is reported, and the rest of the story is still compiled and measured."""
    if not isinstance(raw, dict):
        return raw, []
    raw = json.loads(json.dumps(raw))
    notes = []
    fields = set(StoryPart.model_fields) | {"from"}
    for p in raw.get("parts") or []:
        if isinstance(p, dict):
            for k in [k for k in p if k not in fields]:
                notes.append(f"{p.get('id')}: '{k}' is not a part field (code does the geometry); dropped")
                del p[k]
    for st in raw.get("states") or []:
        for pid, ch in (st.get("changes") or {}).items() if isinstance(st, dict) else ():
            if isinstance(ch, dict):
                for k in [k for k in ch if k not in STORY_KEYS]:
                    notes.append(f"{st.get('name')} changes[{pid}].{k}: not a story key; dropped (allowed: {', '.join(STORY_KEYS)})")
                    del ch[k]
    return raw, notes


# ---------------------------------------------------------------- compiling

def _window(story: DiagramStory, enter: str | None, exit_: str | None) -> tuple[int, int]:
    names = [s.name for s in story.states]
    return (names.index(enter) if enter else 0, names.index(exit_) if exit_ else len(names))


def _overlap(a: tuple[int, int], b: tuple[int, int]) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def _measure(el: dict, shape: bool = False, ink: bool = False) -> Box:
    """An element's box relative to its own origin (the layout model, at rest, alone on stage); `shape`: its solid
    shape only (what a pipe connects to, what an overlay is centred on), not its words; `ink`: a bare word's letters,
    not its line box (what an icon hung on it keeps near: adrift_issues)."""
    e = {k: v for k, v in el.items() if k not in ("on", "parent", "dx", "dy", "enter", "exit", "covers", "from", "to", "via")}
    if e["kind"] in ("flow", "arrow"):
        return (-20, -20, 20, 20)
    e.update(x=0, y=0)
    spec = DiagramSpec.model_validate({"id": "m", "fit": False, "elements": [e], "states": [{"name": "S1"}]})
    p = layout(spec, "S1").get(e["id"])
    if p is None:
        return (-20, -20, 20, 20)
    b = (_union(p.shapes) or p.box) if shape else p.box
    if ink and not p.shapes and p.words:
        from .schemas.diagram_layout import word_ink
        b = _union([word_ink(w) for w in p.words]) or b
    if e["kind"] == "counter" and e.get("change") == "strike":  # the struck old figure rises above it (by its size)
        from .schemas.diagram_layout import TXT
        size = e.get("font_size") or TXT["counter"]
        b = (b[0], min(b[1], -size * 1.35), b[2], b[3])
    return b


def _longest_texts(story: DiagramStory, p: StoryPart) -> dict:
    """The longest words a part ever shows (a tag that flips to '$1M+' is measured at its widest)."""
    out = {}
    for k in ("text", "sub", "label"):
        vals = [getattr(p, k) or ""]
        for s in story.states:
            v = s.changes.get(p.id, {}).get(k)
            if isinstance(v, str):
                vals += v.split(" | ")
        best = max(vals, key=len)
        if best:
            out[k] = best
    return out


def compile_story(story: DiagramStory) -> DiagramSpec:
    """The story placed (see `place_story`), before the solver."""
    return place_story(story)[0]


def normalize(story: DiagramStory) -> DiagramStory:
    """What the writer said, made placeable: a token on a scale keeps no label of its own (it would sit on the pan or
    the chain): its label becomes a part below the pan (or beside it); a scale place that is taken at the same time
    (two things on the pillar) puts the newcomer beside the one already there."""
    if getattr(story, "_normal", False):
        return story
    parts: list[StoryPart] = []
    states = [st.model_copy(deep=True) for st in story.states]
    taken: dict[tuple[str, str], list[StoryPart]] = {}
    main = next((s.id for s in story.scales if s.role == "main"), None)
    ids = {p.id for p in story.parts} | {s.id for s in story.scales}
    # a bare actor (a station, a corner part, an end of a flow) is named by its id when the id is a name: the writer
    # chose "banks", "exchange", "customers" (salad_back); a viewer cannot read a bare brick as anyone
    named = {pid: actor_name(pid) for pid, _ in unnamed_actors(story) if actor_name(pid)}
    for p in story.parts:
        if p.id in named:
            p = p.model_copy(update={"label": named[p.id]})
        if p.kind == "token" and p.glyph in HOLLOW_GLYPHS and not p.text and p.label and \
                not any("text" in (st.changes.get(p.id) or {}) for st in states):
            # a box named only below it is an empty outlined frame (salad S6: ALLIED): its name goes on its face
            p = p.model_copy(update={"text": p.label, "label": None})
            for st in states:
                ch = st.changes.get(p.id)
                if ch and "label" in ch:
                    ch["text"] = ch.pop("label")
        if p.place in ("pivot", "pillar", "base", "chain", "chain_left"):
            key = (p.of or main or "", p.place)
            w = _window(story, p.enter, p.exit)
            here = [q for q in taken.get(key, []) if _overlap(_window(story, q.enter, q.exit), w)]
            taken.setdefault(key, []).append(p)
            if here:
                p = p.model_copy(update={"place": "right_of" if len(here) % 2 else "left_of", "of": here[-1].id})
        if p.kind == "token" and p.label and p.place in ScalePlace.__args__:
            sid = p.of if p.of in {s.id for s in story.scales} else main
            lid = (p.id[:27] + "_lbl")
            while lid in ids:
                lid = "x" + lid[:31]
            ids.add(lid)
            side = {"left_pan": "left", "right_pan": "right"}.get(p.place)
            parts.append(p.model_copy(update={"label": None}))
            parts.append(StoryPart(id=lid, kind="label", place="below" if side else "right_of",
                                   of=f"{sid}:{side}" if side else p.id, text=p.label, enter=p.enter, exit=p.exit))
            for st in states:
                ch = st.changes.get(p.id)
                if ch and "label" in ch:
                    st.changes.setdefault(lid, {})["text"] = ch.pop("label")
                    for k in ("at", "dur"):
                        if k in ch:
                            st.changes[lid].setdefault(k, ch[k])
            continue
        parts.append(p)
    # a stamp stays on what it is stamped on: that is what it says. A move that lifts it off its host is dropped
    # (salad_back S7: SUSPENDED was moved off the Haupt brick to float beside the fund); a move onto another host is kept
    stamped = {p.id: p.of for p in parts if p.kind == "stamp" and p.place == "on" and p.of}
    for st in states:
        for k in [k for k, mv in st.moves.items() if k in stamped and not (mv.place == "on" and mv.of)]:
            del st.moves[k]
    out = story.model_copy(update={"parts": parts, "states": states})
    object.__setattr__(out, "_normal", True)
    return out


def story_notes(story: DiagramStory) -> list[str]:
    """Story mistakes that compile but say nothing: a weight set on a scale (weights belong to what is on its pans)."""
    scales = {s.id for s in story.scales}
    out = []
    for st in story.states:
        for k, ch in st.changes.items():
            if k in scales and "weight" in ch:
                out.append(f"{st.name} changes[{k}].weight: a scale has no weight of its own; change the weights of the parts on its pans to tip it")
    twin = next((s for s in story.scales if s.role == "twin"), None)
    for m in (s for s in story.scales if s.role == "mini" and twin):
        if _overlap(_window(story, m.enter, m.exit), _window(story, twin.enter, twin.exit)):
            out.append(f"{m.id}: the mini scale is still on stage when the twin {twin.id} enters (two scales fill the frame); "
                       f"give it exit: \"{twin.enter or story.states[0].name}\"")
    out += [f"{pid}: {why}; give it a label (its name, e.g. \"BANKS\") so the viewer knows who it is" for pid, why in unnamed_actors(story)]
    for p in story.parts:  # a counter with no text and no value shows a big "0"
        if p.kind == "counter" and not p.text and not p.value and not any("text" in st.changes.get(p.id, {}) or "value" in st.changes.get(p.id, {}) for st in story.states):
            out.append(f"{p.id}: a counter with no text and no value shows a big 0; give it its figure as text")
    return out


def actor_name(pid: str) -> str | None:
    """A part id that reads as a name ("banks", "rescue_fund"): letters and underscores, 3-18 characters."""
    import re
    return pid.replace("_", " ").upper() if re.fullmatch(r"[a-z]{3,}(_[a-z]+)*", pid) and len(pid) <= 18 else None


def unnamed_actors(story: DiagramStory) -> list[tuple[str, str]]:
    """Tokens that stand for a party (a station in a row, a part in a frame corner, an end of a flow) yet carry no
    words: a bare brick, seal or seat reads as nobody (salad_back: the banks, the exchange and the customers)."""
    ends = {r.split(":")[0] for p in story.parts if p.kind in ("flow", "arrow") for r in (p.from_, p.to) if r}
    scale_places = set(ScalePlace.__args__)
    out = []
    for p in story.parts:
        if p.kind != "token" or p.glyph in SELF_EVIDENT or p.label or p.text or p.place in scale_places:
            continue
        named_later = any(st.changes.get(p.id, {}).get(k) for st in story.states for k in ("label", "text"))
        if named_later:
            continue
        why = ("a station in the row" if p.place == "row" else "a part in a frame corner" if p.place in CORNERS
               else "an end of a flow" if p.id in ends else "")
        if why:
            out.append((p.id, f"a bare {p.glyph} that is {why}"))
    return out


def place_story(story: DiagramStory, row_span: float = 1520.0) -> tuple[DiagramSpec, dict[str, int]]:
    """Place every part (scales, anchors, beside what it belongs to, pipeline rows, frame corners), size its words for
    a phone, route flows, lay out mini and twin groups, and turn close-ups into computed foci. The result passes the
    structural checks; `solve` then makes it pass the layout rules. Returns the spec and each element's rigidity (how
    reluctant the solver is to move it: a beam never, a pan's load sideways only, a label beside a part freely)."""
    story = normalize(story)
    names = [s.name for s in story.states]
    scales = {s.id: s for s in story.scales}
    main = next((s for s in story.scales if s.role == "main"), None)
    twin = next((s for s in story.scales if s.role == "twin"), None)
    group_of = {s.id: f"g_{s.id}" for s in story.scales}
    els: dict[str, dict] = {}
    meta: dict[str, dict] = {}   # per element: rigidity, measured local box
    # groups and beams
    for s in story.scales:
        g = {"id": group_of[s.id], "kind": "group", "x": 0.0, "y": 0.0}
        if s.role == "mini":
            g.update(x=MINI[0], y=MINI[1], scale=MINI[2])
        elif s.role == "twin":
            g.update(x=TWIN[0], y=TWIN[1], scale=TWIN[2])
        for k in ("enter", "exit"):
            if getattr(s, k):
                g[k] = getattr(s, k)
        els[g["id"]] = g
        meta[g["id"]] = {"rigid": RIGID["scale"]}
        b = {"id": s.id, "kind": "beam", "parent": g["id"], **BEAM}
        if s.role == "mini":
            b.update(length=420.0, y=330.0, pan_width=150.0)
        els[s.id] = b
        meta[s.id] = {"rigid": RIGID["scale"]}

    def scale_of(p: StoryPart) -> str | None:
        if p.place in ScalePlace.__args__:
            return p.of if p.of in scales else (main.id if main else None)
        ref = (p.of or "").split(":")[0]
        if ref in scales:
            return ref
        if ref in els:
            par = els[ref].get("parent")
            return next((sid for sid, gid in group_of.items() if gid == par), None)
        return None

    def base(p: StoryPart) -> dict:
        d: dict = {"id": p.id, "kind": p.kind}
        for k in ("glyph", "text", "sub", "label"):
            if getattr(p, k):
                d[k] = getattr(p, k)
        if p.font != "caps":
            d["font"] = p.font
        for k, dflt in (("weight", 0), ("value", 0), ("level", 0), ("rate", 1), ("width", 1), ("strength", 1)):
            if getattr(p, k) != dflt:
                d[k] = getattr(p, k)
        for k in ("dotted", "drop", "swing", "drift"):
            if getattr(p, k):
                d[k] = True
        if p.change != "fade":
            d["change"] = p.change
        for k in ("enter", "exit"):
            if getattr(p, k):
                d[k] = getattr(p, k)
        if p.kind == "gauge":
            d.update(min=p.min, max=p.max, suffix=p.suffix, prefix=p.prefix)
        if p.kind == "counter":
            d.update(prefix=p.prefix, suffix=p.suffix, font_size=float(COUNTER_PX[p.emphasis]))
        if p.kind == "label":
            d["font_size"] = float(LABEL_PX[p.emphasis] * (1.6 if len(p.text or "") <= 2 and p.emphasis != "normal" else 1))
        if p.kind == "token":
            d["size"] = SIZE.get(p.glyph or "", 1.0) * {"normal": 1, "big": 1.2, "huge": 1.45}[p.emphasis]
        if p.kind == "stamp":
            d["style"] = p.style if p.style in ("round", "rect") else "rect"
            d["size"] = 1.1 if d["style"] == "rect" else 1.25
        if p.kind == "gauge":
            d["size"] = 1.0
        if p.kind in ("flow", "arrow"):
            d["style"] = p.style or ("glyphs" if p.glyph else "pipe" if p.kind == "flow" else "arrow")
            if p.glyph:
                d["size"] = 0.6
        if p.kind == "container":
            d["h"] = 350.0
        return d

    win = {p.id: _window(story, p.enter, p.exit) for p in story.parts}
    for s in story.scales:
        win[s.id] = _window(story, s.enter, s.exit)

    # 1. parts on a scale: pans (spread), pivot, chains, pillar, base
    for sid in scales:
        for side in ("left", "right"):
            on_pan = [p for p in story.parts if p.place == f"{side}_pan" and scale_of(p) == sid and p.kind == "token"]
            boxes = [_measure({**base(p), **_longest_texts(story, p)}) for p in on_pan]
            widths = [b[2] - b[0] for b in boxes]
            pw = els[sid]["pan_width"]
            rows: list[list[int]] = [[]]
            for i, w in enumerate(widths):  # fill a row up to the pan's width, then stack a row above
                if rows[-1] and sum(widths[j] for j in rows[-1]) + 10 * len(rows[-1]) + w > 2 * pw + 40:
                    rows.append([])
                rows[-1].append(i)
            if len(rows) == 1 and widths and sum(widths) + 10 * (len(widths) - 1) > 2 * pw - 30:
                els[sid]["pan_width"] = min(320.0, (sum(widths) + 10 * len(widths)) / 2 + 20)
            lift = 0.0
            for row in (r for r in rows if r):
                total = sum(widths[j] for j in row) + 10 * (len(row) - 1)
                x = -total / 2
                for j in row:
                    p, b = on_pan[j], boxes[j]
                    d = base(p)
                    d.update(on=f"{sid}:{side}", parent=group_of[sid], dx=round(x - b[0], 1), dy=round(-lift, 1))
                    x += widths[j] + 10
                    els[p.id] = d
                    meta[p.id] = {"rigid": RIGID["pan"], "box": b}
                lift += max(boxes[j][3] - boxes[j][1] for j in row) * 0.55
        for p in story.parts:
            if scale_of(p) != sid or p.place not in ("pivot", "chain", "chain_left", "pillar", "base"):
                continue
            d = base(p)
            d["parent"] = group_of[sid]
            be = els[sid]
            if p.place == "pivot":
                d.update(on=f"{sid}:pivot", dy=200.0)
                d.setdefault("swing", True)
            elif p.place in ("chain", "chain_left"):
                side = "right" if p.place == "chain" else "left"
                prior = [q for q in els.values() if q.get("on") == f"{sid}:{side}_chain" and _overlap(win.get(q["id"], (0, 99)), win[p.id])]
                d.update(on=f"{sid}:{side}_chain", dy=128.0 - 62 * len(prior), dx=30.0 * len(prior))
            elif p.place == "pillar":
                d.update(x=be["x"], y=be["y"] + (420 if p.kind == "gauge" else 470))
            else:
                d.update(x=be["x"], y=be["y"] + 700)
                if p.glyph == "gate":
                    d["w"] = 620.0
            els[p.id] = d
            meta[p.id] = {"rigid": RIGID["pan"]}

    # 2. a pipeline row: stations spread across the frame, their middles on one line
    row = [p for p in story.parts if p.place == "row"]
    if row:
        boxes = [_measure({**base(p), **_longest_texts(story, p)}) for p in row]
        shapes = [_measure(base(p), shape=True) for p in row]
        widths = [b[2] - b[0] for b in boxes]
        span = row_span
        free = max(60.0, (span - sum(widths)) / max(1, len(row) - 1))
        x = 960.0 - max(span, sum(widths) + 60 * (len(row) - 1)) / 2 if len(row) > 1 else 960.0 - widths[0] / 2
        for p, b, sh, w in zip(row, boxes, shapes, widths, strict=True):
            d = base(p)
            d.update(x=round(x - b[0], 1), y=round(ROW_Y - (sh[1] + sh[3]) / 2, 1))
            els[p.id] = d
            meta[p.id] = {"rigid": RIGID["row"], "box": b}
            x += w + free

    # 3. frame corners (in the main scale's frame while it stands alone; in the world once a twin is on stage)
    twin_win = win[twin.id] if twin else (99, 99)
    stacks: dict[str, list[str]] = {}

    def body_at(k: int) -> Box | None:
        """A pipeline's row as it stands in state k (the stations on stage then; all of them if none is)."""
        if not row or scales:
            return None
        on = [q for q in row if win[q.id][0] <= k < win[q.id][1]] or row
        return _union([(els[q.id]["x"] + meta[q.id]["box"][0], els[q.id]["y"] + meta[q.id]["box"][1],
                        els[q.id]["x"] + meta[q.id]["box"][2], els[q.id]["y"] + meta[q.id]["box"][3]) for q in on])
    follow: dict[int, dict[str, dict]] = {}   # state index -> a corner part's new place as the row grows
    for p in story.parts:
        if p.place not in CORNERS:
            continue
        d = base(p)
        if main and not _overlap(win[p.id], twin_win) and p.of != "world":
            d["parent"] = group_of[main.id]
        b = _measure({**d, **_longest_texts(story, p)})
        cx, cy = CORNERS[p.place]
        body = body_at(win[p.id][0])

        def beside(bd: Box) -> tuple[float, float]:
            # a pipeline's side figure stands just above the end of the row as it stands, not in the frame's far
            # corner: a fixed corner left one seal floating top right of an empty frame (salad_back S1)
            x_ = bd[2] + 2 * GAP + (b[2] - b[0]) / 2 if p.place == "top_right" else bd[0] - 2 * GAP - (b[2] - b[0]) / 2
            return x_, bd[1] - (b[3] - b[1]) / 2
        if body is not None and p.place.startswith("top"):
            cx, cy = beside(body)
            # ...and moves along when a station enters beyond it (salad_back S2: the banks arrived under the seal)
            last = body
            for k in range(win[p.id][0] + 1, min(win[p.id][1], len(names))):
                bk = body_at(k)
                if bk is not None and bk != last:
                    nx, ny = beside(bk)
                    follow.setdefault(k, {})[p.id] = {"x": round(nx - (b[0] + b[2]) / 2, 1), "y": round(ny - (b[1] + b[3]) / 2, 1)}
                    last = bk
        y = cy - (b[1] + b[3]) / 2
        for q in stacks.get(p.place, []):  # stack under whatever shares the corner at the same time
            if _overlap(win[q], win[p.id]) and els[q].get("parent") == d.get("parent"):
                qb = meta[q]["box"]
                y = max(y, els[q]["y"] + qb[3] + GAP - b[1])
        anchor_x = cx - (b[0] + b[2]) / 2
        d.update(x=round(anchor_x, 1), y=round(y, 1))
        els[p.id] = d
        meta[p.id] = {"rigid": RIGID["corner"], "box": b}
        stacks.setdefault(p.place, []).append(p.id)

    def els_at(k: int) -> dict:
        """The parts as they stand in state k: a side figure that followed the row is where it went."""
        view = dict(els)
        for kk in sorted(follow):
            if kk <= k:
                for pid, xy in follow[kk].items():
                    view[pid] = {**view[pid], **xy}
        return view

    # 4. beside what it belongs to (in dependency order; flows first resolved when a part belongs to a flow)
    pending = [p for p in story.parts if p.place in NearPlace.__args__]
    flows = [p for p in story.parts if p.kind in ("flow", "arrow")]
    near_stack: dict[tuple[str, str], list[str]] = {}
    lanes: dict[str, tuple[int, int]] = {}  # flows between the same two parts run side by side
    pairs: dict[frozenset, list[str]] = {}
    for f in flows:
        if f.from_ and f.to:
            pairs.setdefault(frozenset((f.from_, f.to)), []).append(f.id)
    for fl in pairs.values():
        for j, fid in enumerate(fl):
            lanes[fid] = (j, len(fl))
    for _ in range(len(pending) + len(flows) + 2):
        progressed = False
        for p in list(pending):
            ref = p.of.split(":")[0]
            if ref not in scales and ref not in els:
                continue
            _place_near(story, p, base(p), els, meta, win, scales, group_of, near_stack)
            pending.remove(p)
            progressed = True
        for f in list(flows):
            ends = [r for r in (f.from_, f.to) if r]
            if all(r.startswith("off_") or r.split(":")[0] in scales or r in els for r in ends):
                # routed between its ends where they stand when it enters (a side figure may have moved by then)
                view = els_at(win[f.id][0])
                _route(f, base(f), view, meta, win, scales, group_of, lanes.get(f.id, (0, 1)))
                els[f.id] = view[f.id]
                flows.remove(f)
                progressed = True
        if not progressed:
            break
    for p in pending + flows:  # a cycle of belongings: place it in the middle; the solver moves it
        d = base(p)
        if p.kind in ("flow", "arrow"):
            d.update({"from": [700, 540], "to": [1200, 540]})
        else:
            d.update(x=960.0, y=540.0)
        els[p.id] = d
        meta[p.id] = {"rigid": RIGID["near"]}

    # 5. titles and captions: outside the scale's group (a miniature has no words of its own)
    for p in story.parts:
        if p.place not in ("title", "caption"):
            continue
        d = base(p)
        s = scales[p.of]
        k0 = win[p.id][0]
        gx, gy, gs = _group_at(story, s, k0, twin)
        be = els[s.id]
        ob = _measure({**d, **_longest_texts(story, p)})
        gbox = _group_box(els, names, k0, group_of[s.id], twin_state=twin.enter if twin else None, main_gid=group_of[main.id] if main else None)
        top = min(gy + gs * (be["y"] - 156), gbox[1]) if gbox else gy + gs * (be["y"] - 156)
        bottom = max(gy + gs * (be["y"] + 622), gbox[3]) if gbox else gy + gs * (be["y"] + 622)
        d["of"] = group_of[s.id]  # what it names: the layout keeps it with that group (diagram_layout.caption_ties)
        if p.place == "title":
            d.update(x=round(gx + gs * be["x"], 1), y=round(top - GAP - ob[3], 1))
        else:
            d.update(x=round(gx + gs * be["x"], 1), y=round(bottom + GAP - ob[1], 1))
        els[p.id] = d
        meta[p.id] = {"rigid": RIGID["title"]}

    # 6. states: changes, the twin's entrance, close-ups, moves
    moving = {k for st in story.states for k in st.moves}
    for k in moving:  # a part that moves is placed by number (it no longer rides on what it belonged to)
        d = els[k]
        if d.get("on") and ":" not in d["on"]:
            d["x"], d["y"] = (round(v, 1) for v in _origin(k, els))
            for key in ("on", "dx", "dy"):
                d.pop(key, None)
            d.pop("covers", None)
    states, foci = [], {}
    for i, st in enumerate(story.states):
        set_: dict[str, dict] = {k: dict(v) for k, v in st.changes.items()}
        for k, xy in follow.get(i, {}).items():
            ch = set_.setdefault(k, {})
            ch.update(xy)
            ch.setdefault("at", 0)  # it makes room first: the station that enters lands where it stood
        for s in story.scales:  # a scale that enters: its timing moves to its group
            if s.enter == st.name and s.id in set_:
                tim = {k: v for k, v in set_[s.id].items() if k in TIMING_KEYS}
                rest = {k: v for k, v in set_[s.id].items() if k not in TIMING_KEYS}
                if not rest:  # only timing: it is the entrance's
                    set_[group_of[s.id]] = tim
                    del set_[s.id]
        if twin and main and twin.enter == st.name:
            set_[group_of[main.id]] = {"x": TWIN_MAIN[0], "y": TWIN_MAIN[1], "scale": TWIN_MAIN[2], "at": 0, "dur": 1.6}
            set_.setdefault(group_of[twin.id], {"at": 0.6, "dur": 1.0})
        out = {"name": st.name, "what": st.what, "accent": st.about, "set": set_, "stagger": st.stagger}
        if st.order:
            out["order"] = st.order
        for k, mv in st.moves.items():
            tb = _world_box(mv.of, els_at(i), meta) if ":" not in mv.of else None
            ob = meta.get(k, {}).get("box") or _measure(els[k])
            if tb is None:
                continue
            tcx, tcy = (tb[0] + tb[2]) / 2, (tb[1] + tb[3]) / 2
            ocx, ocy = (ob[0] + ob[2]) / 2, (ob[1] + ob[3]) / 2
            x, y = {"below": (tcx - ocx, tb[3] + GAP - ob[1]), "above": (tcx - ocx, tb[1] - GAP - ob[3]),
                    "right_of": (tb[2] + GAP - ob[0], tcy - ocy), "left_of": (tb[0] - GAP - ob[2], tcy - ocy),
                    "on": (tcx - ocx, tcy - ocy)}[mv.place]
            ch = set_.setdefault(k, {})
            ch.update(x=round(x, 1), y=round(y, 1))
            if mv.at is not None:
                ch["at"] = mv.at
            if mv.dur is not None:
                ch["dur"] = mv.dur
        if st.close_up:
            foci[f"close_{st.name.lower()}"] = {"on": list(st.close_up), "margin": 80}
            out.update(focus=f"close_{st.name.lower()}", focus_at=st.close_up_at)
        states.append(out)
    subject = ([main.id] + [group_of[s.id] for s in story.scales if s.role != "main"]) if main else []
    order_ids = list(els)
    # draw order: groups and beams first, then parts as the story lists them, overlays last
    rank = {p.id: i for i, p in enumerate(story.parts)}
    order_ids.sort(key=lambda k: (0 if els[k]["kind"] in ("group", "beam") else 2 if els[k]["kind"] == "stamp" else 1,
                                  rank.get(k, -1)))
    raw = {"id": story.id, "title": story.title, "short_title": story.short_title, "fit": True, "subject": subject,
           "foci": foci, "elements": [els[k] for k in order_ids], "states": states}
    spec = DiagramSpec.model_validate({k: v for k, v in raw.items() if v is not None})
    if row and row_span == 1520.0:  # a pipeline wider than 16:9 leaves the frame empty above and below: draw it narrower
        from .schemas.diagram_layout import content_box
        box = _union([content_box(layout(spec, n)) for n in names])
        if box and (box[2] - box[0]) / max(1, box[3] - box[1]) > 16 / 9 * 1.05:
            return place_story(story, row_span=max(600.0, 1520.0 - ((box[2] - box[0]) - 16 / 9 * (box[3] - box[1]))))
    return spec, {k: v.get("rigid", 10) for k, v in meta.items()}


def _group_box(els: dict, names: list[str], k: int, gid: str, twin_state: str | None = None,
               main_gid: str | None = None) -> Box | None:
    """Where a scale's group is drawn (world) in state k: everything placed in it so far, at rest."""
    try:
        states = [{"name": n} for n in names]
        if twin_state and main_gid and twin_state in names:
            states[names.index(twin_state)]["set"] = {main_gid: {"x": TWIN_MAIN[0], "y": TWIN_MAIN[1], "scale": TWIN_MAIN[2]}}
        spec = DiagramSpec.model_validate({"id": "g", "fit": False, "elements": [e for e in els.values() if e["kind"] not in ("flow", "arrow") or isinstance(e.get("from"), list) or ":" in str(e.get("from"))],
                                           "states": states})
    except Exception:  # noqa: BLE001 - half-placed: fall back to the beam's own extent
        return None
    pl = layout(spec, names[k])
    members = {e["id"] for e in els.values() if e.get("parent") == gid}
    return _union([p.box for p in pl.values() if p.id in members and p.content])


def _group_at(story: DiagramStory, s: StoryScale, k: int, twin: StoryScale | None) -> tuple[float, float, float]:
    if s.role == "mini":
        return MINI
    if s.role == "twin":
        return TWIN
    if twin and _window(story, twin.enter, twin.exit)[0] <= k:
        return TWIN_MAIN
    return (0.0, 0.0, 1.0)


def _anchor_box(els: dict, ref: str) -> Box:
    """What sits at a scale anchor, relative to the anchor's point: a pan (its rim and what stands on it), a chain."""
    b, a = ref.split(":", 1)
    pw = els[b]["pan_width"]
    if a in ("left", "right"):
        return (-pw - 12, -150, pw + 12, 42)
    if a == "pivot":
        return (-50, -50, 50, 50)
    return (-20, 0, 20, 140)


def _place_near(story, p: StoryPart, d: dict, els, meta, win, scales, group_of, near_stack) -> None:
    """Beside what it belongs to, measured: below (centred under it), above, left_of, right_of, or on (an overlay
    centred on it; a stamp covers it). It rides on its target (`on`), so it moves, tips and falls with it."""
    ref = p.of
    rid = ref.split(":")[0]
    if ":" in ref:
        d["parent"] = group_of[rid]
        tb = _anchor_box(els, ref)
    else:
        t = els[rid]
        if t.get("parent"):
            d["parent"] = t["parent"]
        tb = meta.get(rid, {}).get("box") or _measure({**t, **{k: v for k, v in _longest_texts_any(story, rid).items()}})
        meta.setdefault(rid, {})["box"] = tb
    if t_is_flow := (":" not in ref and els[rid]["kind"] in ("flow", "arrow")):
        pts = _flow_pts(els[rid], els)
        mx, my = pts[len(pts) // 2]
    ob = _measure({**d, **_longest_texts(story, p)})
    rig = RIGID["near"]
    # several parts below (or beside) the same thing at the same time stack outward
    key = (ref, p.place)
    for q in near_stack.get(key, []):
        if _overlap(win[q], win[p.id]):
            qb = meta[q]["box"]
            if p.place == "below":
                tb = (tb[0], tb[1], tb[2], max(tb[3], els[q]["dy"] + qb[3]))
            elif p.place == "above":
                tb = (tb[0], min(tb[1], els[q]["dy"] + qb[1]), tb[2], tb[3])
            elif p.place == "right_of":
                tb = (tb[0], tb[1], max(tb[2], els[q]["dx"] + qb[2]), tb[3])
            elif p.place == "left_of":
                tb = (min(tb[0], els[q]["dx"] + qb[0]), tb[1], tb[2], tb[3])
    if p.kind == "token" and p.place in ("below", "above") and ":" not in ref and els[rid]["kind"] == "label" \
            and not near_stack.get(key):  # an icon hung on a word hangs from its letters (adrift_issues)
        ib = _measure({**els[rid], **_longest_texts_any(story, rid)}, ink=True)
        tb = (tb[0], ib[1], tb[2], ib[3])
        hung = True
    else:
        hung = False
    tcx, tcy = (tb[0] + tb[2]) / 2, (tb[1] + tb[3]) / 2
    ocx, ocy = (ob[0] + ob[2]) / 2, (ob[1] + ob[3]) / 2
    if p.place == "on" and ":" not in ref and not t_is_flow:
        sb = _measure(els[rid], shape=True)
        tcx, tcy = (sb[0] + sb[2]) / 2, (sb[1] + sb[3]) / 2
    # a pipe between the two needs room to be seen
    gap = 100.0 if any(f.kind in ("flow", "arrow") and {f.from_, f.to} == {p.id, rid} for f in story.parts) else (
        HUNG_GAP if hung else GAP)
    if p.place == "below":
        dx, dy = tcx - ocx, tb[3] + gap - ob[1]
    elif p.place == "above":
        dx, dy = tcx - ocx, tb[1] - gap - ob[3]
    elif p.place in ("right_of", "left_of"):
        dx = tb[2] + gap - ob[0] if p.place == "right_of" else tb[0] - gap - ob[2]
        dy = tcy - ocy
        # a pipe that enters the part on this side runs where the newcomer would stand (salad_back: the receipts
        # parked on the Haupt -> Allied pipe): stand above it instead, clear of the pipe
        if gap == GAP and _pipe_on_side(story, rid, p.place, els, win[p.id], win):
            dy = tcy - PIPE_CLEAR - ob[3]
    else:  # on
        if p.glyph == "lock":  # a lock is fixed to the side of what it locks
            dx, dy = tb[0] - ob[2] + 6, tcy - ocy
        else:
            dx, dy = tcx - ocx, tcy - ocy
        if p.kind == "stamp" and not t_is_flow:
            d["covers"] = [rid]
            rig = RIGID["overlay"]  # an overlay stays on what it covers: what touches it moves
    if p.place == "on" and (p.dx is not None or p.dy is not None):
        # the author's anchor: hung at a fixed offset from it ("the $250K tag hangs from scale:left at -260/215"),
        # held there by the solver (what touches it moves)
        dx = p.dx if p.dx is not None else dx
        dy = p.dy if p.dy is not None else dy
        d.pop("covers", None)
        rig = RIGID["overlay"]
    if t_is_flow:
        d.update(x=round(mx + dx, 1), y=round(my + dy, 1))
    else:
        d.update(on=ref, dx=round(dx, 1), dy=round(dy, 1))
    els[p.id] = d
    meta[p.id] = {"rigid": rig, "box": ob}
    near_stack.setdefault(key, []).append(p.id)


PIPE_CLEAR = 34.0  # a part beside a pipe's mouth stands this far above the pipe's line


def _pipe_on_side(story, rid: str, side: str, els: dict, w: tuple[int, int], win: dict) -> bool:
    """A flow (on stage with `w`) that joins `rid` from the side `side` (right_of: from a part to its right)."""
    if rid not in els or "x" not in els[rid]:
        return False
    x0 = _origin(rid, els)[0]
    for f in story.parts:
        if f.kind not in ("flow", "arrow") or not _overlap(win.get(f.id, (0, 99)), w):
            continue
        other = f.to if f.from_ == rid else f.from_ if f.to == rid else None
        if not other or other.startswith("off_") or ":" in other or other not in els:
            continue
        ox = _origin(other, els)[0]
        if (ox > x0) == (side == "right_of"):
            return True
    return False


def _longest_texts_any(story, pid: str) -> dict:
    p = next((q for q in story.parts if q.id == pid), None)
    return _longest_texts(story, p) if p else {}


def _flow_pts(f: dict, els: dict) -> list[tuple[float, float]]:
    from .schemas.diagram_layout import _quad
    def pt(r) -> list[float]:
        if isinstance(r, list):
            return r
        ref, _, a = r.partition(":")
        if a:
            be = els[ref]
            x = be["x"] + (-1 if a.startswith("left") else 1) * be["length"] if a != "pivot" else be["x"]
            return [x + (be["pan_width"] + 8 if a == "right" else 0), be["y"] + (be["hang"] - 14 if a in ("left", "right") else 0)]
        return list(_origin(ref, els))
    a, b = pt(f["from"]), pt(f["to"])
    via = f.get("via") or [(a[0] + b[0]) / 2, max(a[1], b[1]) + 30]
    return _quad(a, via, b)


def _route(p: StoryPart, d: dict, els, meta, win, scales, group_of, lane: tuple[int, int] = (0, 1)) -> None:
    """A flow between two parts: from the edge of one that faces the other to the facing edge of the other; a loop
    comes round from below and back in; `off_*` runs out of the frame."""
    def frame(r: str) -> str | None:
        rid = r.split(":")[0]
        if rid in scales:
            return group_of[rid]
        return els[rid].get("parent") if rid in els else None
    refs = [r for r in (p.from_, p.to) if r and not r.startswith("off_")]
    frames = {frame(r) for r in refs}
    parent = frames.pop() if len(frames) == 1 else None
    if parent:
        d["parent"] = parent

    def centre(r: str) -> tuple[float, float, Box]:
        """A part's box and middle, in the flow's frame (scale anchors: the pan's middle)."""
        rid = r.split(":")[0]
        if ":" in r:
            be = els[rid]
            side = r.split(":")[1]
            x = be["x"] + (-1 if side.startswith("left") else 1) * be["length"] if side != "pivot" else be["x"]
            y = be["y"] + be["hang"] if side in ("left", "right") else be["y"]
            return x, y, (x - be["pan_width"], y - 60, x + be["pan_width"], y + 42)
        if els[rid]["kind"] in ("flow", "arrow"):  # from a flow: its middle
            pts = _flow_pts(els[rid], els)
            x, y = pts[len(pts) // 2]
            return x, y, (x - 1, y - 1, x + 1, y + 1)
        box = _world_box(rid, els, meta, shape=True)
        return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2, box

    def under(r: str, sb: Box) -> float:
        """Where a line leaving a part downward starts: below its words, not through them (a doc's name is printed
        under it: salad_back S6, the rescue fund's pipe ran out through 'RESCUE FUND')."""
        rid = r.split(":")[0]
        if ":" in r or rid not in els or els[rid]["kind"] in ("flow", "arrow"):
            return sb[3]
        full = _world_box(rid, els, meta)
        return max(sb[3], full[3])

    def edge(r: str, toward: tuple[float, float]) -> list[float] | str:
        if ":" in r:
            return r  # the renderer resolves a pan anchor (and it tips with the beam)
        x, y, box = centre(r)
        dx, dy = toward[0] - x, toward[1] - y
        ends = [centre(q)[2] for q in (p.from_, p.to) if q and not q.startswith("off_")]
        span = min(min(b[3] - b[1] for b in ends), min(b[2] - b[0] for b in ends))
        off = (lane[0] - (lane[1] - 1) / 2) * min(140.0, 0.7 * span)  # side-by-side lanes, within both ends
        # a stream of glyphs stops a glyph's width short of the part, so the last coin does not sit on its words
        m = 14 + (40 * d.get("size", 0.6) if d.get("style") == "glyphs" else 0)
        if d.get("style", "pipe") == "pipe":  # the pipe's own half width: its side stays off a line-drawn icon (a seat)
            m += (22 * d.get("width", 1.0) + 14) / 2
        if abs(dx) * (box[3] - box[1]) >= abs(dy) * (box[2] - box[0]):
            return [round(box[2] + m if dx > 0 else box[0] - m, 1), round(y + off, 1)]
        return [round(x + off, 1), round(under(r, box) + m if dy > 0 else box[1] - m, 1)]

    to_c = centre(p.to) if not p.to.startswith("off_") else None
    if p.loop:
        x, y, box = to_c
        start = [round(box[2] + 60 if ":" in p.to else x + 290, 1), round(box[3] + 250, 1)]
        d.update({"from": start, "to": p.to, "via": [start[0] - 140, start[1] + 20]})
        d.setdefault("glyph", "chip")
    else:
        fr_c = centre(p.from_) if not p.from_.startswith("off_") else None
        a_pt = fr_c[:2] if fr_c else None
        b_pt = to_c[:2] if to_c else None
        elbow = (fr_c and to_c and ":" not in p.from_ and ":" not in p.to and lane[1] == 1
                 and not to_c[2][0] - 20 <= fr_c[0] <= to_c[2][2] + 20 and not fr_c[2][1] - 20 <= to_c[1] <= fr_c[2][3] + 20)
        if elbow:  # down (or up) out of one, then across into the other's side
            sx, sy, sb = fr_c
            tx, ty, tb = to_c
            frm = [round(sx, 1), round(under(p.from_, sb) + 14 if ty > sy else sb[1] - 14, 1)]
            to = [round(tb[0] - 14 if tx > sx else tb[2] + 14, 1), round(ty, 1)]
            d.update({"from": frm, "to": to, "via": [frm[0], to[1]]})
            if _crosses(d, els, meta, win, p, {p.from_, p.to}):
                # down-then-across runs through a part in between (salad_back: the rescue fund's pipe through the
                # Haupt brick): try across-then-down, then the route round the far side
                alts = [([round(sb[2] + 14 if tx > sx else sb[0] - 14, 1), round(sy, 1)],
                         [round(tx, 1), round(tb[1] - 14 if ty > sy else tb[3] + 14, 1)], None)]
                alts[0] = (alts[0][0], alts[0][1], [alts[0][1][0], alts[0][0][1]])
                for af, at, av in alts:
                    trial = {**d, "from": af, "to": at, "via": av}
                    if not _crosses(trial, els, meta, win, p, {p.from_, p.to}):
                        d.update(trial)
                        break
        elif a_pt is None:
            a_pt = _off(p.from_, b_pt)
            frm = [round(a_pt[0], 1), round(a_pt[1], 1)]
        else:
            frm = edge(p.from_, b_pt or _off(p.to, a_pt))
        if b_pt is None:
            b_pt = _off(p.to, a_pt)
            to = [round(b_pt[0], 1), round(b_pt[1] + (40 if ":" in p.from_ else 0), 1)]
        if not elbow:
            to = edge(p.to, a_pt) if to_c else to
            d.update({"from": frm, "to": to})
            fa = frm if isinstance(frm, list) else list(a_pt)
            ta = to if isinstance(to, list) else list(b_pt)
            if isinstance(frm, str) and isinstance(to, list) and abs(fa[1] - ta[1]) > 80:
                d["via"] = [round((fa[0] + ta[0]) / 2 + (40 if ta[0] > fa[0] else -40), 1), round(max(fa[1], ta[1]) - 10, 1)]
    if not p.loop and isinstance(d.get("from"), list) and isinstance(d.get("to"), list) and _crosses(d, els, meta, win, p, {p.from_, p.to}):
        # still through a part in between: bow the pipe round it (the nearest bend that clears every part)
        fa, ta = d["from"], d["to"]
        mx, my = (fa[0] + ta[0]) / 2, (fa[1] + ta[1]) / 2
        nx, ny = -(ta[1] - fa[1]), ta[0] - fa[0]
        n = math.hypot(nx, ny) or 1.0
        for k in (160, -160, 260, -260, 380, -380):
            via = [round(mx + nx / n * k * 2, 1), round(my + ny / n * k * 2, 1)]
            if not (0 <= via[0] <= 1920 and 0 <= via[1] <= 1080):
                continue  # a bow out of the picture is no route
            trial = {**d, "via": via}
            if not _crosses(trial, els, meta, win, p, {p.from_, p.to}):
                d.update(trial)
                break
    if p.label and p.loop:
        d["dy"] = 150.0  # under the loop, where nothing else is
    if p.glyph and p.kind == "arrow":
        d["glyph"] = p.glyph
    els[p.id] = d
    meta[p.id] = {"rigid": RIGID["flow"]}


def _crosses(d: dict, els: dict, meta: dict, win: dict, p: StoryPart, ends: set) -> bool:
    """Does a routed flow run through a solid part (on stage with it) that is neither of its ends?"""
    from .schemas.diagram_layout import _gap_line
    pts = _flow_pts(d, els)
    for k, e in els.items():
        if k in ends or e.get("kind") not in ("token", "container", "gauge") or e.get("parent") != d.get("parent"):
            continue
        if not _overlap(win.get(k, (0, 99)), win.get(p.id, (0, 99))) or (e.get("on") or "").split(":")[0] in ends:
            continue
        try:
            b = _world_box(k, els, meta, shape=True)
        except (KeyError, ValueError):
            continue
        inner = (b[0] + 6, b[1] + 6, b[2] - 6, b[3] - 6)
        if inner[2] > inner[0] and inner[3] > inner[1] and _gap_line(inner, pts, 0) <= 0:
            return True
    return False


def _off(r: str, toward: tuple[float, float] | None) -> tuple[float, float]:
    y = toward[1] if toward else 540
    x = toward[0] if toward else 960
    return {"off_right": (2100, y), "off_left": (-180, y), "off_top": (x, -160), "off_bottom": (x, 1240)}[r]


def _world_box(rid: str, els: dict, meta: dict, shape: bool = False) -> Box:
    """A placed part's box in its own frame (its parent group's), following its `on` chain (pan anchors: the pan)."""
    d = els[rid]
    if shape:
        b = _measure(d, shape=True)
    else:
        b = meta.get(rid, {}).get("box") or _measure(d)
        meta.setdefault(rid, {})["box"] = b
    x, y = _origin(rid, els)
    return (x + b[0], y + b[1], x + b[2], y + b[3])


def _origin(rid: str, els: dict, depth: int = 0, states: list | None = None, upto: str | None = None) -> tuple[float, float]:
    """A part's origin; with `states` and `upto`, where it stands in that state (a part a state moves by number:
    salad_back's exchange went to the corner in S2, and the rescue fund riding on it went along)."""
    d = els[rid]
    on = d.get("on")
    if on and depth < 10:
        ref, _, a = on.partition(":")
        if a:
            be = els[ref]
            tipx = be["x"] + (-1 if a.startswith("left") else 1) * be["length"] if a != "pivot" else be["x"]
            if a in ("left", "right"):
                y = be["y"] + be["hang"] + d.get("dy", 0)
            elif a == "pivot":
                y = be["y"] + d.get("dy", 0)
            else:
                y = be["y"] + d.get("dy", 0)
            return tipx + d.get("dx", 0), y
        x, y = _origin(ref, els, depth + 1, states, upto)
        return x + d.get("dx", 0), y + d.get("dy", 0)
    x, y = d.get("x", 960), d.get("y", 540)
    if states and upto:
        names = [st["name"] for st in states]
        for st in reversed(states[: names.index(upto) + 1] if upto in names else []):
            ch = (st.get("set") or {}).get(rid)
            if ch and ("x" in ch or "y" in ch):
                return float(ch.get("x", x)), float(ch.get("y", y))
    return x, y


# ---------------------------------------------------------------- solving the layout

def solve(spec: DiagramSpec, rigid: dict[str, int] | None = None, rounds: int = 40) -> tuple[DiagramSpec, list[Issue]]:
    """Fix what the hard layout rules measure, by moving and sizing (never by hiding or covering): a word too small
    grows, a collision pushes the lighter part clear (flows move their label), a word cut by the frame is pulled in,
    a sparse frame pulls its side parts in. Returns the best spec and what could not be fixed."""
    rigid = dict(rigid or {})
    raw = spec.model_dump(by_alias=True, exclude_none=True)
    tethers = _tethers(spec, raw)
    best = (spec, layout_issues(spec))
    issues = best[1]
    seen: dict[tuple[str, str, str], int] = {}  # a pair that keeps colliding is pushed harder each round
    for r in range(rounds):
        if not issues:
            break
        by = {e["id"]: e for e in raw["elements"]}
        cs = _compiled(DiagramSpec.model_validate(raw))
        gs_cache: dict[str, dict] = {}

        def gscale(state: str, eid: str) -> float:
            if state not in gs_cache:
                gs_cache[state] = {k: v.gscale for k, v in layout(cs, state).items()}
            return gs_cache[state].get(eid, 1.0) or 1.0
        moved: set[str] = set()
        stuck: dict[str, Issue] = {}  # pushed back and forth: search the places around it instead
        for i in issues:
            if i.kind == "small":
                e = by[i.a]
                grow = min(1.6, i.ratio * 1.03)
                if e["kind"] in ("token", "gauge", "stamp"):
                    e["size"] = round(min(3.2, e.get("size", 1) * grow), 3)
                elif e["kind"] in ("label", "counter", "flow", "arrow", "container"):
                    from .schemas.diagram_layout import TXT
                    dflt = {"label": TXT["label"], "counter": TXT["counter"], "container": TXT["container_label"]}.get(e["kind"], TXT["flow_label"])
                    e["font_size"] = round(min(240, (e.get("font_size") or dflt) * grow), 1)
            elif i.kind == "through":  # a line through a part it does not connect: the part steps off it, or the line bends
                a, b = by.get(i.a), by.get(i.b)
                if a is None or b is None:
                    continue
                n = seen[("through", i.a, i.b)] = seen.get(("through", i.a, i.b), 0) + 1
                if _snap(b, a, i.state, tethers, cs, by, raw):
                    moved.add(b["id"])  # it ran into an icon it connects to: its end is back at the icon's edge
                    continue
                bendable = b.get("via") or (isinstance(b.get("from"), list) and isinstance(b.get("to"), list))
                if rigid.get(i.a, 10) < RIGID["row"] and a["id"] not in moved and (n <= 3 or not bendable):
                    k = 1.1 / (i.zoom * gscale(i.state, a["id"]))
                    _move(a, i.push[0] * k, i.push[1] * k, raw, i.state)
                    moved.add(a["id"])
                elif b["id"] not in moved and bendable:  # the part keeps coming back onto it: the line bows round
                    fa, ta = b.get("from"), b.get("to")
                    via = b.get("via") or [(fa[0] + ta[0]) / 2, max(fa[1], ta[1]) + 30]
                    k = 1.6 * (1 + 0.5 * max(0, n - 4)) / i.zoom
                    b["via"] = [round(via[0] - i.push[0] * k, 1), round(via[1] - i.push[1] * k, 1)]
                    moved.add(b["id"])
            elif i.kind == "cross":  # a crossing on an arrowhead, a stamp or a word: the later line bends round
                fl = by.get(i.a)
                if fl is None or fl["id"] in moved or not isinstance(fl.get("from"), list) or not isinstance(fl.get("to"), list):
                    continue
                n = seen[("cross", i.a, i.b)] = seen.get(("cross", i.a, i.b), 0) + 1
                if n <= 4:
                    _bend(raw, fl, i.zoom, tethers, rigid)
                    moved.add(fl["id"])
            elif i.kind == "loose":  # a caption pushed off its miniature: the miniature follows it (never the other way:
                g = by.get(i.b)          # the caption moved for a reason; ep02 u094 'VROOM · CUT 2008')
                if g is None or g["id"] in moved:
                    continue
                _move(g, i.push[0] / i.zoom, i.push[1] / i.zoom, raw, i.state)
                moved.add(g["id"])
            elif i.kind in ("host", "adrift"):
                # a stamp lifted off its host, an icon drifted off its word (once nothing clashes): back on it
                e = by.get(i.a)
                if e is None or e["id"] in moved:
                    continue
                k = 1.0 / (i.zoom * gscale(i.state, e["id"]))
                _move(e, i.push[0] * k, i.push[1] * k, raw, i.state)
                moved.add(e["id"])
            elif i.kind in ("collide", "own_path", "overlap", "tag", "line"):
                a, b = by.get(i.a), by.get(i.b)
                if a is None or b is None:
                    continue
                if i.kind == "collide" and b["kind"] in ("flow", "arrow") and b["id"] not in moved \
                        and seen.get(("snap", i.a, i.b), 0) < 2 and _snap(b, a, i.state, tethers, cs, by, raw):
                    # a line over the words of the part it leaves from (the doc's name grew): back to its edge port
                    seen[("snap", i.a, i.b)] = seen.get(("snap", i.a, i.b), 0) + 1
                    moved.add(b["id"])
                    continue
                if i.kind == "own_path" or (a["kind"] in ("flow", "arrow") and rigid.get(i.b, 10) > RIGID["flow"]):
                    mover, sign = a, 1  # a flow's label slides off what it hits
                else:
                    ra, rb = rigid.get(i.a, 10), rigid.get(i.b, 10)
                    if b["kind"] in ("flow", "arrow"):
                        rb = 1000  # a word that touches a line moves off it (a line does not move for a word)
                    mover, sign = (a, 1) if ra <= rb else (b, -1)
                    # what rides on the other moves (moving the one it rides on carries it along: they never part)
                    if _rides(by, b["id"], a["id"]):
                        mover, sign = b, -1
                    elif _rides(by, a["id"], b["id"]):
                        mover, sign = a, 1
                    ref = str(mover.get("on") or ":")
                    host = by.get(ref) if mover["kind"] == "token" and ":" not in ref else None
                    if host is not None and host["kind"] == "label" and host["id"] not in (a["id"], b["id"]):
                        mover = host  # an icon hung on a word travels with it (pushed off alone, it was left adrift)
                n = seen[(i.a, i.b, i.state)] = seen.get((i.a, i.b, i.state), 0) + 1
                esc = 1 + 0.5 * (n - 1)
                if mover is a and rigid.get(i.a, 10) >= RIGID["pan"] and b["kind"] in ("flow", "arrow") and b["id"] not in moved:
                    # a pan's load does not move for a flow: the flow bends away from it
                    k = esc * 1.6 / (i.zoom * gscale(i.state, b["id"]))
                    if not b.get("via"):
                        fa, ta = b["from"], b["to"]
                        if isinstance(fa, list) and isinstance(ta, list):
                            b["via"] = [(fa[0] + ta[0]) / 2, max(fa[1], ta[1]) + 30]
                    if b.get("via"):
                        b["via"] = [round(b["via"][0] - i.push[0] * k, 1), round(b["via"][1] - i.push[1] * k, 1)]
                        moved.add(b["id"])
                    continue
                if mover["id"] in moved or rigid.get(mover["id"], 10) >= RIGID["scale"]:
                    continue
                on_pan = mover["kind"] == "token" and str(mover.get("on", "")).endswith((":left", ":right"))
                if on_pan and rigid.get(mover["id"], 10) >= RIGID["pan"]:
                    push = (i.push[0] * sign, 0.0) if abs(i.push[0]) > 0 else (math.copysign(abs(i.push[1]), mover.get("dx", 0) or 1) * sign, 0.0)
                else:
                    push = (i.push[0] * sign, i.push[1] * sign)
                k = 1.0 / (i.zoom * gscale(i.state, mover["id"]))
                if n >= 3 and rigid.get(mover["id"], 10) < RIGID["pan"]:
                    stuck.setdefault(mover["id"], i)
                    moved.add(mover["id"])
                    other = b if mover is a else a
                    if n >= 5 and other["kind"] not in ("flow", "arrow") and rigid.get(other["id"], 10) < RIGID["pan"]:
                        stuck.setdefault(other["id"], i)  # the lighter one found no place: the other looks too
                        moved.add(other["id"])
                    continue
                k *= esc
                dx, dy = push[0] * k * 1.1 + math.copysign(3, push[0]) * (push[0] != 0), push[1] * k * 1.1 + math.copysign(3, push[1]) * (push[1] != 0)
                if on_pan:  # a pan's load never leaves its pan
                    pw = by[mover["on"].split(":")[0]].get("pan_width", 150)
                    dx = max(-pw - mover.get("dx", 0), min(pw - mover.get("dx", 0), dx))
                _move(mover, dx, dy, raw, i.state)
                moved.add(mover["id"])
            elif i.kind in ("cut", "accent", "lost", "band"):
                e = by.get(i.a)
                if e is not None and "runs off the frame" in i.msg and e["id"] not in moved:
                    fa, ta, via = e.get("from"), e.get("to"), e.get("via")
                    if isinstance(fa, list) and isinstance(ta, list) and via:  # a bend off the frame: halve it
                        mx, my = (fa[0] + ta[0]) / 2, (fa[1] + ta[1]) / 2
                        e["via"] = [round((via[0] + mx) / 2, 1), round((via[1] + my) / 2, 1)]
                        moved.add(e["id"])
                    continue
                if e is None or e["id"] in moved or rigid.get(e["id"], 10) >= RIGID["pan"]:
                    continue
                k = 1.0 / (i.zoom * gscale(i.state, e["id"]))
                _move(e, i.push[0] * k * 1.1, i.push[1] * k * 1.1, raw, i.state)
                moved.add(e["id"])
            elif i.kind == "fill":
                _pull_in(raw, cs, i.state, rigid, moved)
            elif i.kind == "enter" and i.a not in moved:
                _retime(raw, i)
                moved.add(i.a)
            elif i.kind == "lopsided" and i.a.startswith("fit_") and not any(j.kind in CLASH for j in issues):
                # no camera balances it: the parts spread, once nothing clashes (a spread that runs ahead of
                # the collisions only gives them more to undo: forever_scale's story)
                _rebalance(raw, cs, i, rigid, moved)
            elif i.kind == "compose" and all(j.kind in ("compose", "fill") for j in issues):
                _spread(raw, cs, i, rigid, moved)  # last: the frame is filled once everything is apart
        for mid, i in list(stuck.items())[:3]:
            _search(raw, by[mid], i.zoom * gscale(i.state, mid))
            seen = {k: v for k, v in seen.items() if mid not in k[:2]}
        _follow(raw, tethers)
        _reattach(raw, tethers)
        try:
            cand = DiagramSpec.model_validate(raw)
        except Exception:  # noqa: BLE001 - a move broke a bound: stop with the best so far
            break
        issues = layout_issues(cand)
        if len(issues) < len(best[1]):
            best = (cand, issues)
    return best


def _rides(by: dict, a: str, b: str) -> bool:
    """Part `a` rides on part `b` (its `on` chain reaches b)."""
    e, n = by.get(a), 0
    while e is not None and e.get("on") and n < 10:
        ref = str(e["on"]).split(":")[0]
        if ref == b:
            return True
        e, n = by.get(ref), n + 1
    return False


def _snap(fl: dict, part: dict, state: str, tethers: dict, cs: DiagramSpec, by: dict, raw: dict) -> bool:
    """Put a flow's ends fastened to `part` back on the part's edge port (diagram_layout.port_pt): on the outline,
    on the side facing the line's bend, below a doc's name. Salad_back S6: the solver grew the customers' seat and
    the rescue fund's doc, and the pipe's ends, kept at their old offsets, ran into the seat and over 'RESCUE FUND'."""
    from .schemas.diagram_layout import line_half, port_pt
    fast = [t for t in tethers.get(fl["id"], []) if t[1] == part["id"]]
    if not fast or fl.get("parent"):
        return False
    placed = layout(cs, state)
    at = placed[part["id"]].at if part["id"] in placed else None
    done = False
    for t in fast:
        other = fl.get("to") if t[0] == "from" else fl.get("from")
        toward = fl.get("via") or (other if isinstance(other, list) else None)
        if at is None or toward is None or not isinstance(fl.get(t[0]), list):
            continue
        lines = bool(str(part.get("text") or "").strip()) + bool(str(part.get("sub") or "").strip())
        pad = line_half(cs.element(fl["id"])) if cs.element(fl["id"]) else 0.0
        new = [round(v, 1) for v in port_pt(part.get("glyph"), part.get("size", 1.0), at, tuple(toward), lines, pad)]
        if new != fl[t[0]]:
            fl[t[0]] = new
            t[2] = _origin(part["id"], by, 0, raw["states"], t[3])
            done = True
    return done


def _reattach(raw: dict, tethers: dict) -> None:
    """A flow's end that has drifted off the part it is fastened to (the part grew, rode away with what it is on, or
    the end was pushed) goes back to the part's edge port. Salad_back S6: the rescue fund's pipe began inside the banks'
    brick, under DEFERRED, while the fund sat above it; nothing measured it, as a line may start in a part."""
    try:
        cs = _compiled(DiagramSpec.model_validate(raw))
    except Exception:  # noqa: BLE001
        return
    by = {e["id"]: e for e in raw["elements"]}
    cache: dict[str, dict] = {}
    for fid, ends in tethers.items():
        fl = by.get(fid)
        if fl is None or fl.get("parent"):
            continue
        for key, pid, _o, st in ends:
            if pid not in by or not isinstance(fl.get(key), list) or by[pid]["kind"] != "token":
                continue
            if st not in cache:
                cache[st] = layout(cs, st)
            p = cache[st].get(pid)
            if p is None or not p.shapes:
                continue
            b = p.shapes[0]
            x, y = fl[key]
            reach = 60.0 * by[pid].get("size", 1.0) + 30.0
            if not (b[0] - reach <= x <= b[2] + reach and b[1] - reach <= y <= b[3] + reach):
                _snap(fl, by[pid], st, {fid: [t for t in ends if t[0] == key]}, cs, by, raw)


def _tethers(spec: DiagramSpec, raw: dict) -> dict[str, list]:
    """Which part each end of a flow is fastened to: a flow's ends are numbers (the placer routes them edge to edge),
    so when the solver moves a part its flows must move with it, or they dangle (salad_back S6: the rescue fund was
    pushed away and its pipe kept running out of the Haupt brick). Per flow: [end key, part id, the part's origin]."""
    by = {e["id"]: e for e in raw["elements"]}
    out: dict[str, list] = {}
    for e in spec.elements:
        if e.kind not in ("flow", "arrow"):
            continue
        st = e.enter or spec.states[0].name
        placed = layout(spec, st)
        for key, ref in (("from", e.from_), ("to", e.to)):
            if not isinstance(ref, list):
                continue
            # a part the line leaves from first (a pipe stops a margin and its half width off the icon), a word only
            # when no part is there: a label above a pipe is not where the pipe goes (salad_back S2: '$37M LENT'
            # pushed up, the pipe followed it off the row)
            solid = [(p.id, p.shapes + [p.box]) for p in placed.values()
                     if p.kind in ("token", "container", "gauge") and p.gscale == 1]
            words = [(p.id, [p.box]) for p in placed.values() if p.kind in ("counter", "label") and p.gscale == 1]
            bid = end_part((ref[0], ref[1]), solid, 60.0) or end_part((ref[0], ref[1]), words, 34.0)
            if bid is not None:
                out.setdefault(e.id, []).append([key, bid, _origin(bid, by, 0, raw["states"], st), st])
    return out


def _follow(raw: dict, tethers: dict[str, list]) -> None:
    """Move each flow's fastened ends (and its bend) by as much as the parts they are fastened to moved."""
    by = {e["id"]: e for e in raw["elements"]}
    for fid, ends in tethers.items():
        f = by.get(fid)
        if f is None:
            continue
        shift = [0.0, 0.0]
        for t in ends:
            key, pid, o0, st = t
            if pid not in by or not isinstance(f.get(key), list):
                continue
            o = _origin(pid, by, 0, raw["states"], st)
            d = (o[0] - o0[0], o[1] - o0[1])
            if d == (0, 0):
                continue
            f[key] = [round(f[key][0] + d[0], 1), round(f[key][1] + d[1], 1)]
            t[2] = o
            shift = [shift[0] + d[0] / 2, shift[1] + d[1] / 2]
        if f.get("via") and shift != [0.0, 0.0]:
            f["via"] = [round(f["via"][0] + shift[0], 1), round(f["via"][1] + shift[1], 1)]


def _bend(raw: dict, fl: dict, zoom: float, tethers: dict, rigid: dict | None = None) -> None:
    """Try bends of a flow (its via pushed across its chord, 4 distances each way, in screen px), its ends going back
    to their parts' edge ports facing each new bend, and keep the one that leaves the fewest problems involving it.
    With `rigid`, when no bend clears it, the light part it leaves from moves too (salad_back S6: the rescue fund sat
    right above the banks, and no bend of its pipe crossed the row clear of the chevron and SUSPENDED)."""
    by = {e["id"]: e for e in raw["elements"]}

    def snap_ends() -> None:
        try:
            cs = _compiled(DiagramSpec.model_validate(raw))
        except Exception:  # noqa: BLE001
            return
        for t in tethers.get(fl["id"], []):
            if t[1] in by and by[t[1]]["kind"] == "token":
                _snap(fl, by[t[1]], t[3], {fl["id"]: [list(t)]}, cs, by, raw)

    def score() -> tuple[int, int]:
        try:
            iss = layout_issues(DiagramSpec.model_validate(raw))
        except Exception:  # noqa: BLE001
            return (10 ** 6, 10 ** 6)
        return (sum(1 for i in iss if fl["id"] in (i.a, i.b) and i.kind != "small"), len(iss))
    fa, ta = list(fl["from"]), list(fl["to"])
    v0 = fl.get("via") or [(fa[0] + ta[0]) / 2, max(fa[1], ta[1]) + 30]
    nx, ny = -(ta[1] - fa[1]), ta[0] - fa[0]
    n = math.hypot(nx, ny) or 1.0
    best = (score(), 0.0, (fl.get("via"), fa, ta))
    ux, uy = (ta[0] - fa[0]) / n, (ta[1] - fa[1]) / n  # along the chord: where the bend crosses what it crosses
    for d in (60, -60, 120, -120, 200, -200, 300, -300):
        for along in (0, -150, 150):
            fl["from"], fl["to"] = list(fa), list(ta)
            fl["via"] = [round(v0[0] + (nx / n * d + ux * along) / zoom, 1), round(v0[1] + (ny / n * d + uy * along) / zoom, 1)]
            snap_ends()
            sc = score()
            if (sc, abs(d) + abs(along)) < (best[0], abs(best[1])):
                best = (sc, abs(d) + abs(along), (fl["via"], list(fl["from"]), list(fl["to"])))
        if best[0][0] == 0:
            break
    via, fl["from"], fl["to"] = best[2]
    if via is None:
        fl.pop("via", None)
    else:
        fl["via"] = via
    for t in tethers.get(fl["id"], []):
        if t[1] in by:
            t[2] = _origin(t[1], by, 0, raw["states"], t[3])
    src = next((t for t in tethers.get(fl["id"], []) if t[0] == "from" and t[1] in by), None)
    if rigid is None or not best[0][0] or not src or rigid.get(src[1], 10) >= RIGID["row"] or by[src[1]]["kind"] != "token":
        return
    part = by[src[1]]
    kx, ky = ("dx", "dy") if part.get("on") else ("x", "y")

    def snap() -> tuple:
        return (part.get(kx, 0), part.get(ky, 0), {k: fl.get(k) for k in ("from", "to", "via")},
                [list(t) for t in tethers.get(fl["id"], [])])

    def put(st: tuple) -> None:
        part[kx], part[ky] = st[0], st[1]
        fl.update({k: v for k, v in st[2].items() if v is not None})
        if st[2].get("via") is None:
            fl.pop("via", None)
        tethers[fl["id"]] = [list(t) for t in st[3]]
    keep = snap()
    top = (best[0], keep)
    # sideways first; then across the line it crosses (salad_back S6: between SUSPENDED and DEFERRED no crossing of
    # the row keeps clear of both stamps and the chevron, so the fund goes below the row and does not cross it)
    for mx, my in ((-120, 0), (120, 0), (-240, 0), (240, 0), (-360, 0), (0, 300), (0, 450), (120, 450), (-120, 450), (0, 600)):
        part[kx] = round(keep[0] + mx / zoom, 1)
        part[ky] = round(keep[1] + my / zoom, 1)
        _follow(raw, {fl["id"]: tethers.get(fl["id"], [])})
        _bend(raw, fl, zoom, tethers)
        sc = score()
        if sc < top[0]:
            top = (sc, snap())
        put(keep)  # back to where it was before the next try
        if top[0][0] == 0:
            break
    put(top[1])

def _search(raw: dict, e: dict, zoom: float) -> None:
    """Try the places around a part (8 directions, 4 distances, in screen px) and keep the one that leaves the fewest
    problems involving it (the nearest, among equals)."""
    def score() -> tuple[int, int]:
        try:
            iss = layout_issues(DiagramSpec.model_validate(raw))
        except Exception:  # noqa: BLE001
            return (10 ** 6, 10 ** 6)
        return (sum(1 for i in iss if e["id"] in (i.a, i.b) and i.kind != "small"), len(iss))
    keys = ("dx", "dy") if e.get("on") or e["kind"] in ("flow", "arrow") else ("x", "y")
    start = (e.get(keys[0], 0 if keys[0] == "dx" else 960), e.get(keys[1], 0 if keys[1] == "dy" else 540))
    best = (score(), 0.0, start)
    for d in (50, 100, 170, 260):
        for ux, uy in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (-1, 1), (1, -1), (-1, -1)):
            e[keys[0]], e[keys[1]] = round(start[0] + ux * d / zoom, 1), round(start[1] + uy * d / zoom, 1)
            sc = score()
            if (sc, d) < (best[0], best[1]):
                best = (sc, d, (e[keys[0]], e[keys[1]]))
        if best[0][0] == 0:
            break
    e[keys[0]], e[keys[1]] = best[2]


def _move(e: dict, dx: float, dy: float, raw: dict | None = None, state: str | None = None) -> None:
    """Move a part by (dx, dy) in its own frame. A part a state moves by number (a side figure that follows the row)
    is moved where it stands in `state`: that state's (or the latest earlier state's) x, y."""
    if raw is not None and state is not None and "x" in e and not e.get("on"):
        names = [st["name"] for st in raw["states"]]
        k = names.index(state) if state in names else -1
        for st in reversed(raw["states"][: k + 1]):
            ch = (st.get("set") or {}).get(e["id"])
            if ch and ("x" in ch or "y" in ch):
                ch["x"] = round(float(ch.get("x", e.get("x", 960))) + dx, 1)
                ch["y"] = round(float(ch.get("y", e.get("y", 540))) + dy, 1)
                return
    if e["kind"] in ("flow", "arrow"):
        e["dx"], e["dy"] = round(e.get("dx", 0) + dx, 1), round(e.get("dy", 0) + dy, 1)
    elif e.get("on"):
        e["dx"], e["dy"] = round(e.get("dx", 0) + dx, 1), round(e.get("dy", 0) + dy, 1)
    else:
        e["x"], e["y"] = round(e.get("x", 960) + dx, 1), round(e.get("y", 540) + dy, 1)


def _pull_in(raw: dict, cs: DiagramSpec, state: str, rigid: dict, moved: set) -> None:
    """A wide view the subject does not fill: the free side parts farthest out come a fifth of the way in."""
    from .schemas.diagram_layout import _expand
    placed = layout(cs, state)
    subj = _expand(cs, cs.subject) if cs.subject else set(placed)
    sb = _union([p.box for p in placed.values() if p.id in subj and p.content])
    if not sb:
        return
    cx, cy = (sb[0] + sb[2]) / 2, (sb[1] + sb[3]) / 2
    from .schemas.diagram_layout import DRAW
    w, h = sb[2] - sb[0], sb[3] - sb[1]
    beams = any(p.kind == "beam" for p in placed.values())  # a scale is tall by nature: its loads come in, as before
    if h > 0 and not beams and w / h < 0.9 * (DRAW[2] - DRAW[0]) / (DRAW[3] - DRAW[1]):
        # taller than the frame is wide (salad_back S1: Haupt over its customers, the exchange beside them): the camera
        # fits the height and leaves the sides empty, and pulling in only makes it narrower. The free part farthest
        # out goes a fifth of the width further out instead
        side = [(abs((p.box[0] + p.box[2]) / 2 - cx), e, p) for e in raw["elements"] if (p := placed.get(e["id"])) is not None
                and e["id"] not in moved and rigid.get(e["id"], 10) < RIGID["pan"] and p.content and p.gscale == 1
                and e["kind"] not in ("flow", "arrow", "group", "stamp", "beam")]
        if side:
            _, e, p = max(side, key=lambda t: t[0])
            _move(e, math.copysign(0.2 * w, (p.box[0] + p.box[2]) / 2 - cx or 1.0), 0.0, raw, state)
            moved.add(e["id"])
        return
    for e in raw["elements"]:
        p = placed.get(e["id"])
        if p is None or e["id"] in subj or e["id"] in moved or rigid.get(e["id"], 10) >= RIGID["pan"] or e["kind"] in ("flow", "arrow", "group"):
            continue
        b = p.box
        if b[0] < sb[0] or b[2] > sb[2] or b[1] < sb[1] or b[3] > sb[3]:
            px, py = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
            _move(e, (cx - px) * 0.2 / max(p.gscale, 0.1), (cy - py) * 0.2 / max(p.gscale, 0.1), raw, state)
            moved.add(e["id"])


def _retime(raw: dict, i: Issue) -> None:
    """A part that lands on another before that one has moved away enters later instead: at the end of one of the
    state's other changes, the first after which it lands clear (forever_scale S8: the Vroom miniature waits for the
    main scale's chain to be cut and its brick to swing down). Its place stays the writer's."""
    from .schemas.diagram_layout import entrance_issues, timeline
    st = next((s for s in raw["states"] if s["name"] == i.state), None)
    if st is None:
        return
    spec = DiagramSpec.model_validate(raw)
    tl = timeline(spec, i.state)
    if i.a not in tl:
        return
    at0, _ = tl[i.a]
    ch = st.setdefault("set", {}).setdefault(i.a, {})
    old = ch.get("at")
    for t in sorted({a + d for a, d in tl.values() if a + d > at0 + 1e-6}):
        ch["at"] = round(t, 2)
        try:
            left = entrance_issues(DiagramSpec.model_validate(raw))
        except Exception:  # noqa: BLE001
            break
        if not any(j.a == i.a and j.state == i.state for j in left):
            return
    if old is None:
        ch.pop("at", None)
    else:
        ch["at"] = old


def _spread(raw: dict, cs: DiagramSpec, i: Issue, rigid: dict, moved: set) -> None:
    """A wide view with a hole (or an empty quarter): the free side part nearest the hole moves a third of the way into
    it (a figure or a note, never a station or a pan's load), so the drawing holds the frame."""
    from .schemas.diagram_layout import DRAW, camera_of, to_screen
    st = next(s for s in cs.states if s.name == i.state)
    _, f = camera_of(cs, st)
    placed = layout(cs, i.state)
    hx = (DRAW[0] + DRAW[2]) / 2 + i.push[0]
    hy = (DRAW[1] + DRAW[3]) / 2 + i.push[1]
    by = {e["id"]: e for e in raw["elements"]}
    best = None
    for p in placed.values():
        e = by.get(p.id)
        if e is None or p.id in moved or e["kind"] in ("flow", "arrow", "group", "beam", "stamp") or not p.content:
            continue
        if rigid.get(p.id, 10) >= RIGID["row"] or p.gscale != 1:
            continue
        b = to_screen(p.box, f)
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        d = math.hypot(hx - cx, hy - cy)
        if best is None or d < best[0]:
            best = (d, e, cx, cy)
    if best is None:
        return
    _, e, cx, cy = best
    k = 0.33 / f[2]
    _move(e, (hx - cx) * k, (hy - cy) * k, raw, i.state)
    moved.add(e["id"])


CLASH = ("collide", "through", "overlap", "cross", "cut", "covers", "own_path", "small")  # what a rebalance waits on


def _rebalance(raw: dict, cs: DiagramSpec, i: Issue, rigid: dict, moved: set) -> None:
    """A wide view no camera can balance (diagram_layout.lopsided_issues): its weight sits to one side of its drawn
    bounds. The heaviest free part on the heavy side moves a third of the way toward the middle of the bounds (the
    bounds shrink from that side, the camera re-centres them, the weight comes to the middle); a station or a pan's
    load never moves."""
    from .schemas.diagram_layout import content_box
    placed = layout(cs, i.state)
    box = content_box(placed)
    if box is None:
        return
    mid = (box[0] + box[2]) / 2
    heavy = -1 if i.push[0] > 0 else 1  # the push points at the light side
    by = {e["id"]: e for e in raw["elements"]}
    best = None
    for p in placed.values():
        e = by.get(p.id)
        if e is None or p.id in moved or e["kind"] in ("flow", "arrow", "group", "beam", "stamp") or not p.content:
            continue
        if rigid.get(p.id, 10) >= RIGID["row"] or p.gscale != 1 or str(e.get("on", "")).endswith((":left", ":right")):
            continue
        cx = (p.box[0] + p.box[2]) / 2
        if (cx - mid) * heavy <= 0:
            continue
        w = (p.box[2] - p.box[0]) * (p.box[3] - p.box[1])
        if best is None or w > best[0]:
            best = (w, e, cx)
    if best is None:
        return
    _, e, cx = best
    _move(e, (mid - cx) / 3, 0.0, raw, i.state)
    moved.add(e["id"])


# ---------------------------------------------------------------- the whole pass

def build(story: DiagramStory | dict, figures: dict[str, list[str]] | None = None) -> tuple[DiagramSpec, list[str]]:
    """Story -> placed, solved spec, and the problems left in the writer's terms ([] = it passes every rule)."""
    from .schemas.diagram_layout import figure_notes
    story = story if isinstance(story, DiagramStory) else DiagramStory.model_validate(story)
    spec, left = solve(*place_story(story))
    if left and any(p.place == "row" for p in story.parts):
        # a pipeline's stations crowd their side parts when the row is drawn narrow: try it wider (the camera pulls
        # back, the solver grows the words) and keep the layout that leaves the fewest problems
        for span in ROW_SPANS:
            s2, l2 = solve(*place_story(story, row_span=span))
            if len(l2) < len(left):
                spec, left = s2, l2
            if not left:
                break
    problems = story_notes(normalize(story)) + [_story_terms(i) for i in left] + check_spec(spec) + (figure_notes(spec, figures) if figures else [])
    return spec, problems


def _story_terms(i: Issue) -> str:
    """An unsolved layout problem, said to the writer (who cannot move anything by number)."""
    if i.kind == "small":
        return f"{i.state} {i.a}: its words cannot be drawn large enough here ({i.msg.split(';')[0].split(': ', 1)[1]}); shorten them"
    if i.kind in ("collide", "own_path"):
        return (f"{i.state}: {i.a} and {i.b} could not be placed apart (too much in one place at once); give one of them "
                "another place, let one exit earlier, or shorten its words")
    if i.kind == "fill":
        return f"{i.state}: the drawing is too spread out to fill the frame; fewer side parts at once, or place them nearer"
    if i.kind in ("cut", "accent"):
        return f"{i.state} {i.a}: it falls outside the frame; place it nearer to what it belongs to"
    if i.kind == "spill":
        return i.msg
    return i.msg
