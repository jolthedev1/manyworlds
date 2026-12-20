"""Typed props for every motion-graphics component (mirrors renderer/KIT.md).

`Graphic.props` stays a plain dict on the wire (shot list and render plan), but it is
validated against the model registered here, so a typo or a missing prop fails at the
shot-list stage instead of rendering a broken card.
"""

from __future__ import annotations

from enum import Enum
from typing import Literal, Union

from pydantic import BaseModel, ConfigDict, Field, model_validator

Tone = str  # "accent" | "accent_2" | "negative" | "text" | "muted" | "#RRGGBB"
Num = Union[float, int]


class _Props(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Header(_Props):
    kicker: str | None = None
    title: str | None = None
    subtitle: str | None = None


class _Sourced(_Header):
    source: str | None = None
    pen_note: str | None = Field(None, max_length=40, description="v1.9: short handwritten note by the pen mark "
                                 "on the key figure (brands with pen marks only)")


# ---------- original kit ----------

class TitleCardProps(_Props):
    title: str
    subtitle: str | None = None
    kicker: str | None = None
    align: Literal["center", "left"] = "center"
    background_src: str | None = None


class BigNumberProps(_Props):
    count: Literal["roll", "pop"] | None = Field(None, description="roll counts up from 0; pop shows only the true value (no false numbers on screen)")
    value: Num
    from_: Num | None = Field(None, alias="from")
    prefix: str | None = None
    suffix: str | None = None
    decimals: int | None = None
    label: str
    kicker: str | None = None
    context: str | None = None
    source: str | None = None
    tone: Tone | None = None
    pen_note: str | None = Field(None, max_length=40, description="v1.9: handwritten note by the pen mark")
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class Bar(_Props):
    label: str
    # v2.4: negative values are allowed (a drop hangs below / left of the baseline); plans written
    # before 2.4 (all values >= 0) validate unchanged
    value: Num = Field(description="the bar's value; negative values hang from the baseline (a fall, a loss)")
    highlight: bool = False
    color: Tone | None = None


class BarChartProps(_Sourced):
    count: Literal["roll", "pop"] | None = Field(None, description="roll counts up from 0; pop shows only the true value (no false numbers on screen)")
    bars: list[Bar] = Field(min_length=1, max_length=12)
    orientation: Literal["horizontal", "vertical"] = "horizontal"
    value_prefix: str | None = None
    value_suffix: str | None = None
    decimals: int | None = None
    max: Num | None = None


class Series(_Props):
    name: str | None = None
    points: list[Num] = Field(min_length=2)
    color: Tone | None = None


class Annotation(_Props):
    index: Num
    label: str


class ChartDataRef(_Props):
    """v1.7: plot a primary dataset instead of typed-in numbers (resolved by code at asset time)."""

    source: str = Field(description="fred | edgar | wikidata | worldbank")
    series: str = Field(description="as in studio.schemas.creative.DataRef")
    start: str = Field("", description="first year to plot, YYYY")


class LineChartProps(_Sourced):
    series: list[Series] = Field(default_factory=list, max_length=4,
                                 description="the lines; may be left empty when data_ref is given")
    data_ref: ChartDataRef | None = Field(None, description="v1.7: verified dataset to plot; code fills series")
    x_labels: list[str] | None = None
    y_prefix: str | None = None
    y_suffix: str | None = None
    decimals: int | None = None
    y_min: Num | None = None
    y_max: Num | None = None
    annotations: list[Annotation] | None = None

    @model_validator(mode="after")
    def _series_or_ref(self) -> "LineChartProps":
        if not self.series and self.data_ref is None:
            raise ValueError("a line chart needs series, or a data_ref to plot")
        return self


class TimelineEvent(_Props):
    date: str
    label: str
    detail: str | None = None


class TimelineProps(_Header):
    events: list[TimelineEvent] = Field(min_length=1, max_length=8)
    highlight_index: int | None = None


class QuoteProps(_Props):
    text: str = Field(max_length=280)
    author: str | None = None
    role: str | None = None
    year: str | int | None = None
    background_src: str | None = None


class Side(_Props):
    label: str
    value: Num | None = None
    display: str | None = None
    prefix: str | None = None
    suffix: str | None = None
    decimals: int | None = None
    caption: str | None = None
    tone: Tone | None = None


class ComparisonProps(_Sourced):
    count: Literal["roll", "pop"] | None = Field(None, description="roll counts up from 0; pop shows only the true value (no false numbers on screen)")
    left: Side
    right: Side
    verdict: str | None = None


class Pin(_Props):
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    label: str
    sublabel: str | None = None
    emphasis: bool = False
    label_side: Literal["left", "right", "top", "bottom"] | None = None


class Arc(_Props):
    from_: int = Field(alias="from")
    to: int
    tone: Tone | None = None
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class MapPinsProps(_Header):
    pins: list[Pin] = Field(min_length=1, max_length=12)
    arcs: list[Arc] | None = None
    background_src: str | None = None
    region_label: str | None = None


class BulletItem(_Props):
    text: str
    detail: str | None = None


class BulletListProps(_Header):
    items: list[Union[str, BulletItem]] = Field(min_length=1, max_length=7)
    numbered: bool = True
    focus_latest: bool = True


# ---------- evidence kit ----------

class HeadlineProps(_Props):
    """A recreated headline. `publication` is set in generic type: never a real masthead or logo."""
    publication: str
    headline: str = Field(max_length=160)
    deck: str | None = None
    date: str | None = None
    byline: str | None = None
    style: Literal["newspaper", "web", "wire"] = "newspaper"
    highlight: str | None = Field(None, description="substring of headline/deck to mark; lands on a 'highlight' sync")
    source: str | None = None


class DocHighlight(_Props):
    line: int = Field(ge=0, description="index into lines")
    text: str | None = Field(None, description="substring of that line; whole line if omitted")


class DocumentProps(_Props):
    """A filing/report page: zooms to and marks the key passage."""
    title: str
    issuer: str | None = None
    page_label: str | None = None
    lines: list[str] = Field(min_length=1, max_length=14)
    highlight: DocHighlight | None = None
    zoom_to_highlight: bool = True
    source: str | None = None


class NewsCardProps(_Props):
    """Earnings-call transcript line, wire item, or social post, in a neutral card style."""
    kind: Literal["transcript", "wire", "post"] = "transcript"
    outlet: str | None = None
    speaker: str | None = None
    role: str | None = None
    text: str = Field(max_length=320)
    date: str | None = None
    highlight: str | None = None
    source: str | None = None


class TickerProps(_Props):
    symbol: str
    name: str | None = None
    price: Num
    change: Num | None = None
    change_pct: Num | None = None
    currency_prefix: str = "$"
    points: list[Num] | None = Field(None, description="sparkline, oldest first")
    date: str | None = None
    source: str | None = None


class RoutePoint(_Props):
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    label: str | None = None


class Route(_Props):
    from_: int | str = Field(alias="from", description="plate mode: index into points; geographic mode: a hub "
                             "id/code, an IATA airport code, or an index into hubs")
    to: int | str
    tone: Tone | None = None
    dashed: bool = False
    delay_s: float | None = Field(None, ge=0, description="v2.2 geographic: start drawing this many seconds into the beat")
    weight: float | None = Field(None, gt=0, le=3, description="v2.2 geographic: line weight multiplier")
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class MapHub(_Props):
    """v2.2: a hub marker on the geographic route map: an airport by IATA code, or any lat/lon."""
    code: str | None = Field(None, description="IATA airport code, e.g. 'ORD' (looked up in OurAirports)")
    id: str | None = Field(None, max_length=24, description="name routes use for a lat/lon point")
    lat: float | None = Field(None, ge=-90, le=90)
    lon: float | None = Field(None, ge=-180, le=180)
    label: str | None = Field(None, max_length=32, description="defaults to the airport's city")
    size: float = Field(1.0, ge=0.5, le=2.5, description="relative marker size (the network's biggest hub ~1.4)")
    label_side: Literal["left", "right", "top", "bottom"] | None = None

    @model_validator(mode="after")
    def _located(self) -> "MapHub":
        from studio.geo import is_airport_code
        if self.lat is not None and self.lon is not None:
            if not (self.id or self.code or self.label):
                raise ValueError("a lat/lon hub needs an id, code or label")
            return self
        if self.lat is not None or self.lon is not None:
            raise ValueError("give both lat and lon, or neither")
        if not self.code:
            raise ValueError("a hub needs an IATA code or lat/lon")
        if not is_airport_code(self.code):
            raise ValueError(f"unknown IATA airport code {self.code!r} (large/medium scheduled airports only); "
                             "give lat/lon instead")
        return self


class MapView(_Props):
    """v2.2: what the map frames: a bbox [west, south, east, north] in degrees, or a centre and zoom
    (zoom 1 = the whole world across the frame)."""
    bbox: list[float] | None = Field(None, min_length=4, max_length=4)
    center: list[float] | None = Field(None, min_length=2, max_length=2, description="[lon, lat]")
    zoom: float | None = Field(None, ge=0.5, le=200)

    @model_validator(mode="after")
    def _one(self) -> "MapView":
        if (self.bbox is None) == (self.center is None):
            raise ValueError("a view needs exactly one of bbox or center")
        if self.bbox is not None:
            w, s_, e, n = self.bbox
            if not (-90 <= s_ < n <= 90) or not (-180 <= w <= 360 and -180 <= e <= 360) or w == e:
                raise ValueError(f"bad bbox {self.bbox}: [west, south, east, north] in degrees")
        return self


class RegionTint(_Props):
    code: str = Field(description="ISO country (US, USA, JPN) or ISO 3166-2 subdivision (US-TX, CA-ON)")
    tone: Tone | None = None


ViewSpec = Union[str, MapView]


class RouteMapProps(_Header):
    """Route lines over a map. Two modes:
    plate (v1.1): `points` in 0..1 frame space over a map plate (map_src) or a stylised fallback;
    geographic (v2.2): real Natural Earth land in a proper projection, `hubs` by IATA code or lat/lon,
    routes drawn on as great-circle arcs, an optional camera move from `view` to `view_to`."""
    map_src: str | None = None
    points: list[RoutePoint] | None = Field(None, min_length=2, max_length=16)
    routes: list[Route] = Field(default_factory=list, max_length=80,
                                description="geographic mode may have none: a locator (hubs only)")
    region_label: str | None = None
    source: str | None = None
    # v2.2 geographic mode
    projection: Literal["equal_earth", "natural_earth", "albers", "mercator"] | None = Field(
        None, description="world: equal_earth/natural_earth; a country or region: albers; omitted: chosen from the view")
    view: ViewSpec | None = Field(None, description="preset name (world, conus, north_america, north_atlantic, europe, "
                                  "east_asia, pacific, ...) or {bbox} / {center, zoom}; omitted: fit the network")
    view_to: ViewSpec | None = Field(None, description="camera move target (same forms as view)")
    move_start_s: float | None = Field(None, ge=0)
    move_seconds: float | None = Field(None, gt=0, le=20)
    center_lon: float | None = Field(None, ge=-180, le=180, description="central meridian; default: centred on the network")
    hubs: list[MapHub] | None = Field(None, max_length=40)
    draw_seconds: float | None = Field(None, gt=0, le=60, description="time over which the routes draw on")
    arc_height: float | None = Field(None, ge=0, le=0.6, description="how far arcs bow above the great circle")
    label_mode: Literal["hubs", "all", "codes", "none"] | None = None
    highlight_regions: list[Union[str, RegionTint]] | None = Field(None, max_length=60)

    def is_geographic(self) -> bool:
        return any(v is not None for v in (self.hubs, self.projection, self.view, self.view_to, self.highlight_regions))

    @model_validator(mode="after")
    def _mode(self) -> "RouteMapProps":
        if not self.is_geographic():
            if not self.points:
                raise ValueError("route_map needs points (plate mode) or hubs/view/projection (geographic mode)")
            if not self.routes:
                raise ValueError("a plate-mode route_map needs at least one route")
            return self
        from studio.geo import VIEW_PRESETS, is_airport_code, region_codes
        if self.points:
            raise ValueError("geographic route_map takes hubs (IATA code or lat/lon), not 0..1 points")
        for v in (self.view, self.view_to):
            if isinstance(v, str) and v not in VIEW_PRESETS:
                raise ValueError(f"unknown view {v!r}; one of {sorted(VIEW_PRESETS)} or {{bbox}} / {{center, zoom}}")
        hubs = self.hubs or []
        names = {str(x).upper() for h in hubs for x in (h.id, h.code) if x}
        bad = []
        for r in self.routes:
            for ref in (r.from_, r.to):
                if isinstance(ref, int) or str(ref).isdigit():
                    if int(ref) >= len(hubs):
                        bad.append(str(ref))
                elif str(ref).upper() not in names and not is_airport_code(str(ref)):
                    bad.append(str(ref))
            if str(r.from_).upper() == str(r.to).upper():
                raise ValueError(f"route from {r.from_!r} to itself")
        if bad:
            raise ValueError(f"route ends that are neither a hub nor a known IATA airport: {sorted(set(bad))}")
        known = region_codes()
        tints = [t if isinstance(t, str) else t.code for t in self.highlight_regions or []]
        unknown = [t for t in tints if known and t.upper() not in known]
        if unknown:
            raise ValueError(f"unknown highlight_regions {unknown}: use ISO country codes (US, JPN) or ISO 3166-2 (US-TX)")
        return self


class LowerThirdProps(_Props):
    title: str
    subtitle: str | None = None
    tone: Tone | None = None


class NumberCalloutProps(_Props):
    value: Num
    from_: Num | None = Field(None, alias="from")
    prefix: str | None = None
    suffix: str | None = None
    decimals: int | None = None
    label: str | None = None
    position: Literal["left", "right", "center"] = "right"
    tone: Tone | None = None
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


# ---------- mechanism kit (v2.0): animated explanations rendered by Manim ----------

class MechNode(_Props):
    id: str = Field(min_length=1, max_length=24)
    label: str = Field(min_length=1, max_length=28)
    value: str | None = Field(None, max_length=16, description="shown under the label, e.g. '$12bn'")


class MechEdge(_Props):
    from_: str = Field(alias="from")
    to: str
    label: str | None = Field(None, max_length=24, description="what moves: 'fares', 'jet fuel', '$4 per seat'")
    weight: float = Field(1.0, gt=0, le=10, description="relative size of the flow: thicker line, more tokens")
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class MechPart(_Props):
    label: str = Field(min_length=1, max_length=28)
    value: Num = Field(gt=0)
    highlight: bool = False


class MechCurve(_Props):
    label: str = Field(min_length=1, max_length=16, description="'Demand', 'Supply'")
    slope: Literal["up", "down"]
    shift: float = Field(0.0, ge=-0.5, le=0.5, description="how far the curve moves (fraction of the axis); 0 = static")


MECH_TEMPLATES = ("flow", "breakdown", "cycle", "transform", "curve_shift")


class MechanismProps(_Sourced):
    """How something works, animated: money or goods moving between parties (flow), a whole splitting
    into its parts (breakdown), a reinforcing loop (cycle), an expression rearranging step by step
    (transform), or curves shifting to a new equilibrium (curve_shift). The director fills a template
    with data; it never writes animation code."""

    template: Literal["flow", "breakdown", "cycle", "transform", "curve_shift"]
    nodes: list[MechNode] = Field(default_factory=list, max_length=7, description="flow and cycle: the parties or stages")
    edges: list[MechEdge] = Field(default_factory=list, max_length=10, description="flow: what moves between nodes")
    whole_label: str | None = Field(None, max_length=32, description="breakdown: what is being split, e.g. 'One $100 ticket'")
    unit: str | None = Field(None, max_length=6, description="breakdown: value prefix such as '$'")
    parts: list[MechPart] = Field(default_factory=list, max_length=7, description="breakdown: the parts of the whole")
    steps: list[str] = Field(default_factory=list, max_length=6, description="cycle: the stages, in order; transform: each "
                             "line of the expression as it rearranges, e.g. 'Revenue - Costs = Profit'")
    x_label: str | None = Field(None, max_length=16, description="curve_shift: e.g. 'Seats'")
    y_label: str | None = Field(None, max_length=16, description="curve_shift: e.g. 'Price'")
    curves: list[MechCurve] = Field(default_factory=list, max_length=3, description="curve_shift")

    @model_validator(mode="after")
    def _template_data(self) -> "MechanismProps":
        t = self.template
        if t == "flow":
            ids = {n.id for n in self.nodes}
            if len(self.nodes) < 2 or not self.edges:
                raise ValueError("flow needs at least 2 nodes and 1 edge")
            bad = [e for e in self.edges if e.from_ not in ids or e.to not in ids or e.from_ == e.to]
            if bad:
                raise ValueError(f"flow edges must join two different known nodes: {[(e.from_, e.to) for e in bad]}")
        elif t == "breakdown" and (len(self.parts) < 2 or not self.whole_label):
            raise ValueError("breakdown needs whole_label and at least 2 parts")
        elif t == "cycle" and not 3 <= len(self.steps or self.nodes) <= 6:
            raise ValueError("cycle needs 3-6 steps")
        elif t == "transform" and len(self.steps) < 2:
            raise ValueError("transform needs at least 2 steps")
        elif t == "curve_shift" and (not self.curves or not any(c.shift for c in self.curves)):
            raise ValueError("curve_shift needs at least one curve that shifts")
        return self

    def has_figures(self) -> bool:
        """True when the template shows numbers (then it is held to the sourcing rules of data graphics)."""
        import re
        return bool(self.parts) or any(n.value and re.search(r"\d", n.value) for n in self.nodes) \
            or any(e.label and re.search(r"\d", e.label) for e in self.edges)


# ---------- v2.5 Stage: the house scene grammar (renderer/src/kit/stage, docs/STAGE.md) ----------

Treatment = Literal["bw", "duotone", "color", "none"]
PillTone = Literal["ink", "accent", "paper"]


class StagePill(_Props):
    text: str = Field(min_length=1, max_length=40)
    tone: PillTone | None = None


StagePillSpec = Union[str, StagePill]


def _pill_lengths(pills: list) -> None:
    for p in pills or []:
        t = p if isinstance(p, str) else p.text
        if not 1 <= len(t) <= 40:
            raise ValueError(f"pill {t!r}: 1-40 characters (a tag, not a sentence)")


class HeroNumberProps(_Props):
    """ONE number (or ONE short phrase) on a full-bleed accent field."""
    value: Num | None = Field(None, description="the figure; omit and give `text` for a chapter/phrase card")
    from_: Num | None = Field(None, alias="from")
    prefix: str | None = Field(None, max_length=3)
    suffix: str | None = Field(None, max_length=4, description="'B', 'M', '%', 'x'")
    decimals: int | None = Field(None, ge=0, le=3)
    text: str | None = Field(None, max_length=40, description="a short phrase in caps instead of a number (a whole clause: two balanced lines)")
    count: Literal["pop", "roll"] = Field("pop", description="pop: only the true value, popping in on the land "
                                          "sync; roll: counts up and lands on it")
    pill: str | None = Field(None, max_length=32, description="the label above: who/when ('Apollo + TPG', 'LBO · 2005')")
    sub: str | None = Field(None, max_length=60, description="the italic line below: what the number is")
    label: str | None = Field(None, max_length=28)
    bar: dict | None = Field(None, description="{value: 0..1, label}: a share bar under the figure")
    tone: Literal["accent", "ink"] = "accent"
    ghost: str | None = Field(None, max_length=20)
    source: str | None = None
    treatment: Literal["slab", "typed", "turn", "stamp"] | None = Field(
        None, description="a word card's house treatment (TypeCard.tsx; studio/planner/typecards.py picks it by the "
        "line's role): slab = display caps on the ground, typed = the words typed on the story's paper, turn = a "
        "question in large serif italic, stamp = a short consequence stamped on a dimmed sheet")
    line: str | None = Field(None, max_length=90, description="typed / turn: the words in the narration's own case")
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @model_validator(mode="after")
    def _one_thing(self) -> "HeroNumberProps":
        if (self.value is None) == (self.text is None):
            raise ValueError("hero_number shows ONE thing: give value or text, not both")
        if (self.treatment or self.line) and self.text is None:
            raise ValueError("hero_number treatment / line: a word card's only (give text)")
        if self.bar is not None:
            v = self.bar.get("value")
            if not isinstance(v, (int, float)) or not 0 <= v <= 1 or set(self.bar) - {"value", "label"}:
                raise ValueError("bar is {value: 0..1, label?}")
        return self


class PortraitFrameProps(_Props):
    src: str
    name: str = Field(min_length=1, max_length=32)
    role: str | None = Field(None, max_length=40)
    treatment: Treatment = "bw"
    setting: Literal["stage", "wall"] = "stage"
    position: Literal["left", "center", "right"] = "center"
    size: Literal["small", "medium", "large"] | None = None
    focus_x: float | None = Field(None, ge=0, le=100)
    focus_y: float | None = Field(None, ge=0, le=100)
    pills: list[StagePillSpec] = Field(default_factory=list, max_length=3)
    badge: str | None = Field(None, max_length=16, description="a short org mark in a paper pill ('KKR'); set in type, never a logo")
    plaque: str | None = Field(None, max_length=48)
    ghost: str | None = Field(None, max_length=20)

    @model_validator(mode="after")
    def _pills(self) -> "PortraitFrameProps":
        _pill_lengths(self.pills)
        return self


class RosterPerson(_Props):
    src: str
    name: str = Field(min_length=1, max_length=24)
    role: str | None = Field(None, max_length=32)
    highlight: bool = False
    focus_x: float | None = Field(None, ge=0, le=100)
    focus_y: float | None = Field(None, ge=0, le=100)


class PortraitRosterProps(_Props):
    people: list[RosterPerson] = Field(min_length=2, max_length=6)
    title: str | None = Field(None, max_length=48)
    pills: list[StagePillSpec] = Field(default_factory=list, max_length=3)
    treatment: Treatment = "bw"
    ghost: str | None = Field(None, max_length=20)

    @model_validator(mode="after")
    def _one_highlight(self) -> "PortraitRosterProps":
        if sum(p.highlight for p in self.people) > 1:
            raise ValueError("at most one highlighted person in a roster")
        _pill_lengths(self.pills)
        return self


class PhotoPropProps(_Props):
    src: str
    style: Literal["polaroid", "print"] = "polaroid"
    aspect: Literal["landscape", "portrait", "square"] = "landscape"
    rotate: float | None = Field(None, ge=-6, le=6, description="degrees; |rotate| > 6 reads as a gimmick")
    side: Literal["left", "right", "center"] | None = None
    title: str | None = Field(None, max_length=32)
    subtitle: str | None = Field(None, max_length=40)
    caption: str | None = Field(None, max_length=32, description="written on the polaroid strip")
    pill: str | None = Field(None, max_length=32)
    pill_tone: PillTone | None = None
    treatment: Treatment = "color"
    focus_x: float | None = Field(None, ge=0, le=100)
    focus_y: float | None = Field(None, ge=0, le=100)
    ghost: str | None = Field(None, max_length=20)
    reprise: bool | None = Field(None, description="a deliberate second showing of a picture (a detail of it, "
                                 ">= 2 min after its first): plan_lint.repeated_cards accepts it")


class ThumbMark(_Props):
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    w: float = Field(gt=0, le=1)
    h: float = Field(gt=0, le=1)


DOCQUOTE_MAX_CHARS = 230  # ~4 lines of the serif at the column width


class DocQuoteProps(_Props):
    """An excerpt of a filing retypeset on the stage (replaces full-frame crops of the page)."""
    text: str = Field(min_length=8, max_length=DOCQUOTE_MAX_CHARS, description="2-4 lines; use '…' for cuts")
    highlight: str | None = Field(None, max_length=120, description="substring of text; the highlighter sweeps it "
                                  "on the 'highlight' sync")
    source: str = Field(min_length=4, max_length=80, description="'United Airlines · Form 8-K · June 15, 2020'")
    doc_label: str | None = Field(None, max_length=28)
    thumb_src: str | None = Field(None, description="a real crop of the page, shown small as a paper prop")
    thumb_mark: ThumbMark | None = Field(None, description="the passage on the thumbnail (0..1 of the crop)")
    thumb_focus_y: float | None = Field(None, ge=0, le=1)
    ghost: str | None = Field(None, max_length=20)

    @model_validator(mode="after")
    def _highlight_in_text(self) -> "DocQuoteProps":
        if self.highlight and self.highlight.lower() not in self.text.lower():
            raise ValueError(f"highlight {self.highlight!r} is not in the quoted text")
        if self.thumb_mark and not self.thumb_src:
            raise ValueError("thumb_mark needs thumb_src")
        return self


class WallPortrait(_Props):
    src: str
    name: str = Field(min_length=1, max_length=28)
    role: str | None = Field(None, max_length=28)
    treatment: Treatment = "bw"
    focus_y: float | None = Field(None, ge=0, le=100)


class NameWallProps(_Props):
    names: list[str] = Field(min_length=6, max_length=48)
    highlight: str | None = Field(None, description="one of names; lights up in the accent on the highlight sync")
    rows: int | None = Field(None, ge=2, le=5)
    label: str | None = Field(None, max_length=48)
    sub: str | None = Field(None, max_length=60)
    portrait: WallPortrait | None = None

    @model_validator(mode="after")
    def _highlight_listed(self) -> "NameWallProps":
        if any(not 1 <= len(n) <= 24 for n in self.names):
            raise ValueError("names on a wall: 1-24 characters each")
        if self.highlight and self.highlight.upper() not in {n.upper() for n in self.names}:
            raise ValueError(f"highlight {self.highlight!r} is not one of the names")
        return self


class PlateLayer(_Props):
    """v2.6: one depth layer of a plate (studio.plate_depth): far = 0 (opaque), near = 1 (a soft matte)."""

    src: str
    depth: float = Field(ge=0, le=1)


class PlateLight(_Props):
    """v2.6: a practical light in a plate, in % of the frame. lamp: a warm glow that flickers; window: a small lit
    window that twinkles; glow: a steady soft glow (a moon, a screen)."""

    kind: Literal["lamp", "window", "glow"] = "lamp"
    x: float = Field(ge=0, le=100)
    y: float = Field(ge=0, le=100)
    r: float = Field(4.0, gt=0, le=40, description="glow radius, % of the frame width")
    w: float | None = Field(None, ge=0, le=100)
    h: float | None = Field(None, ge=0, le=100)
    layer: int | None = Field(None, ge=0, le=7, description="the depth layer it rides (default: the far one)")


class IllustrationPlateProps(_Props):
    src: str
    push: Literal["in", "out", "none"] = "in"
    focus_x: float | None = Field(None, ge=0, le=100)
    focus_y: float | None = Field(None, ge=0, le=100)
    caption: str | None = Field(None, max_length=40)
    grade: float | None = Field(None, ge=0, le=1, description="strength of the stage grade over the plate (1 = house)")
    # v2.6 illustration life
    layers: list[PlateLayer] | None = Field(None, min_length=2, max_length=6,
                                            description="depth layers far to near (studio.plate_depth.split_plate): "
                                            "the plate gets a 2.5D dolly instead of the flat push")
    lights: list[PlateLight] | None = Field(None, max_length=40)
    motes: bool | None = Field(None, description="dust motes drifting in the light (default: on when there are lamps)")
    dolly: Literal["in", "out", "left", "right"] | None = Field(None, description="the 2.5D camera move (default: push)")

    @model_validator(mode="after")
    def _layers_far_to_near(self) -> "IllustrationPlateProps":
        if self.layers and [x.depth for x in self.layers] != sorted(x.depth for x in self.layers):
            raise ValueError("plate layers go far to near (depth ascending)")
        return self


# ---------- v2.7 Money Pipe: one evolving diagram (renderer/src/kit/stage/MoneyPipe.tsx, docs/STAGE.md) ----------

PipeState = Literal["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9"]
PipeFocus = Literal["all", "machine", "inlets", "card", "reservoir", "exits", "box", "valve", "ledger", "dial", "seal", "gauge"]
PipePart = Literal["flights", "partner", "outlet", "level", "contents", "exits", "box", "valve", "ledger", "ledger_gone",
                   "ownership", "locks", "thread", "door", "dial", "cards", "grey", "gauge"]
PIPE_ELEMENTS = ("card", "partner", "flights", "reservoir", "seal", "outlet", "box", "valve", "ledger", "ownership",
                 "thread", "door", "dial", "gauge", "counter", "exit:0", "exit:1", "exit:2", "exit:3")
PIPE_LABELS = ("card", "partner", "partner_sub", "flights", "program", "airline", "cash", "outlet", "box", "valve",
               "lenders", "thread", "door", "dial", "dial_sub", "gauge", "gauge_value", "counter", "counter_label",
               "exit:0", "exit:1", "exit:2", "exit:3")


class MoneyPipeProps(_Props):
    """ONE diagram, built once and then only modified: a member's card swipe flows through a card partner into
    the loyalty program (a reservoir) and on to the airline (a seal). States S1-S9 each add to the last (see
    docs/STAGE.md "Money Pipe"). Tokens are told apart by shape in cream; the ONE accent marks the subject.
    Consecutive pipe beats chain by `from_state`/`from_focus` = the previous beat's `state`/`focus`, so the
    viewer learns the symbols once and every change happens on the same drawing."""
    state: PipeState = "S1"
    from_state: PipeState | None = Field(None, description="the state the scene opens in; the change to `state` "
                                         "plays on the `land` sync. Omit to build the diagram from nothing")
    accent: Literal["card", "partner", "flights", "reservoir", "seal", "outlet", "box", "valve", "ledger",
                    "ownership", "thread", "door", "dial", "gauge", "counter", "none"] | None = \
        Field(None, description="what the sentence is about (default per state)")
    focus: PipeFocus | None = Field(None, description="where the camera ends (default: the state's rest)")
    from_focus: PipeFocus | None = Field(None, description="where the camera starts (a slow move across the scene)")
    cam: tuple[float, float, float] | None = Field(None, description="an explicit camera [cx, cy, zoom] in diagram "
                                                   "units (the planner's bounds fit); overrides the named focus")
    from_cam: tuple[float, float, float] | None = Field(None, description="the camera the scene opens on")
    exits: bool | Literal["shown"] | None = Field(None, description="show the four exits before S3 (they are always "
                                                  "shown from S3); 'shown': already on screen when the scene opens")
    light: list[str] = Field(default_factory=list, max_length=6, description="elements that light in turn, one "
                             "per `reveal` sync (target = index)")
    hide: list[PipePart] = Field(default_factory=list, description="parts of this state's change held back (they "
                                 "stay as in from_state): to land them on a later word, in the next pipe scene")
    reveal: list[PipePart] = Field(default_factory=list, description="parts that play their change in this scene "
                                   "although from_state already has them (the next scene after a `hide`)")
    breakage: bool | None = Field(None, description="a row of seven miles: six flow on, one never moves")
    labels: dict[str, str] = Field(default_factory=dict, description="label overrides (keys in PIPE_LABELS)")
    copies: list[str] = Field(default_factory=list, max_length=3, description="S7: the three programs' names")
    copy_notes: list[str] = Field(default_factory=list, max_length=3, description="S7: a short note under each copy")
    counter: Num | None = Field(None, description="S7: the total ($B) the counter lands on (land sync)")
    note: str | None = Field(None, max_length=40, description="a small tag top-right ('illustrative')")
    source: str | None = Field(None, max_length=80)

    @model_validator(mode="after")
    def _known_parts(self) -> "MoneyPipeProps":
        bad = [x for x in self.light if x not in PIPE_ELEMENTS]
        if bad:
            raise ValueError(f"money_pipe light: unknown elements {bad} (known: {list(PIPE_ELEMENTS)})")
        bad = [k for k in self.labels if k not in PIPE_LABELS]
        if bad:
            raise ValueError(f"money_pipe labels: unknown keys {bad} (known: {list(PIPE_LABELS)})")
        if any(not 1 <= len(v) <= 28 for v in self.labels.values()):
            raise ValueError("money_pipe labels: 1-28 characters (a tag on a diagram, not a sentence)")
        if (self.copies or self.copy_notes or self.counter is not None) and self.state != "S7":
            raise ValueError("copies, copy_notes and counter belong to state S7")
        if self.copies and len(self.copies) != 3:
            raise ValueError("S7 shows three copies: give three names")
        if any(len(n) > 32 for n in self.copy_notes):
            raise ValueError("copy_notes: at most 32 characters each")
        return self


# ---------- v2.8 Spine diagram: any episode's evolving diagram from a declarative spec (studio/schemas/diagram.py) ----------

class SpineDiagramProps(_Props):
    """ONE evolving diagram from a declarative spec (primitives + states as diffs; see studio/schemas/diagram.py and
    docs/STAGE.md "Evolving diagrams"). Chain scenes by `from_state`/`from_focus` = the previous scene's
    `state`/`focus`: the scene opens exactly as the last one closed and plays the change on its `land` sync (a land
    sync targeted at an element id lands that element on its own word)."""
    spec: dict = Field(description="a DiagramSpec (studio.schemas.diagram)")
    state: str = "S1"
    from_state: str | None = None
    focus: str | None = None
    from_focus: str | None = None
    accent: str | None = Field(None, description="element id the sentence is about (default: the state's), or none")
    hide: list[str] = Field(default_factory=list, description="elements whose change is held back for a later scene")
    reveal: list[str] = Field(default_factory=list, description="elements whose last change plays again here")
    light: list[str] = Field(default_factory=list, max_length=6, description="elements that flash in turn on `reveal` syncs")
    tags: dict[str, str] = Field(default_factory=dict, description="lit actors with no label of their own: a name shown "
                                 "under each from the moment it lights (the word the narrator says)")
    note: str | None = Field(None, max_length=40)
    source: str | None = Field(None, max_length=80)

    @model_validator(mode="after")
    def _against_spec(self) -> "SpineDiagramProps":
        from .diagram import DiagramSpec
        from .diagram_layout import compile_spec, layout_errors
        spec = compile_spec(DiagramSpec.model_validate(self.spec))  # fit and auto foci -> numbers
        errs = layout_errors(spec)
        if errs:
            raise ValueError("spine_diagram layout: " + "; ".join(errs[:8]))
        names = spec.state_names()
        for s in (self.state, self.from_state):
            if s is not None and s not in names:
                raise ValueError(f"spine_diagram: state {s} is not in the spec ({names})")
        ids = {e.id for e in spec.elements}
        for k in ("hide", "reveal", "light", "tags"):
            bad = [x for x in getattr(self, k) if x not in ids]
            if bad:
                raise ValueError(f"spine_diagram {k}: unknown elements {bad}")
        if any(not 0 < len(v) <= 18 for v in self.tags.values()) or any(k not in self.light for k in self.tags):
            raise ValueError("spine_diagram tags: a name of 1-18 characters, for a lit element only")
        if self.accent and self.accent != "none" and self.accent not in ids:
            raise ValueError(f"spine_diagram accent: unknown element {self.accent}")
        rest = {n: st.focus for n, st in zip(names, spec.states, strict=True)}
        if self.focus == "all":
            self.focus = rest[self.state]
        if self.from_focus == "all" and self.from_state:
            self.from_focus = rest[self.from_state]
        for f in (self.focus, self.from_focus):
            if f and f != "all" and f not in spec.foci:
                raise ValueError(f"spine_diagram focus: {f} is not in the spec's foci")
        self.spec = spec.model_dump(by_alias=True, exclude_none=True)
        return self


# ---------- v2.9 number moves: renderer/src/kit/stage/NumberMoves.tsx ----------

class _Fig(_Props):
    value: Num
    prefix: str | None = Field(None, max_length=3)
    suffix: str | None = Field(None, max_length=3)
    decimals: int | None = Field(None, ge=0, le=2)


class LedgerRow(_Fig):
    label: str = Field(min_length=1, max_length=40)
    note: str | None = Field(None, max_length=32)


class LedgerTotal(_Fig):
    label: str | None = Field(None, max_length=24)
    from_: Num | None = Field(None, alias="from")
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class RunningLedgerProps(_Props):
    """The episode's tally: earlier entries already on the page, the new one (`new_index`, default the last) writes
    in on its `land` sync; a `total` re-counts on the same beat (only when the rows add up to it)."""
    title: str | None = Field(None, max_length=48)
    kicker: str | None = Field(None, max_length=30)
    rows: list[LedgerRow] = Field(min_length=2, max_length=5)
    new_index: int | None = Field(None, ge=0, le=4)
    total: LedgerTotal | None = None
    tone: Literal["ink", "accent"] | None = Field(None, description="the ground (a look system sets it per world)")
    source: str | None = Field(None, max_length=80)

    @model_validator(mode="after")
    def _total_adds_up(self) -> "RunningLedgerProps":
        if self.new_index is not None and self.new_index >= len(self.rows):
            raise ValueError("running_ledger new_index: past the last row")
        if self.total is not None:
            s = sum(float(r.value) for r in self.rows)
            if abs(s - float(self.total.value)) > 0.06 * max(abs(s), 1e-9):
                raise ValueError(f"running_ledger total {self.total.value} is not the sum of the rows ({s:g})")
        return self


class ScaleItem(_Fig):
    label: str = Field(min_length=1, max_length=44)
    magnitude: Num | None = Field(None, description="the size in base units for the area (default: value), when the "
                                  "items are written in different units ($40M and $28,000)")


class ScaleChartProps(_Props):
    """Magnitudes 10x+ apart as nested area-true squares sharing a corner; each grows in on its `reveal` sync."""
    title: str | None = Field(None, max_length=48)
    kicker: str | None = Field(None, max_length=30)
    items: list[ScaleItem] = Field(min_length=2, max_length=3)
    tone: Literal["ink", "accent"] | None = Field(None, description="the ground (a look system sets it per world)")
    source: str | None = Field(None, max_length=80)

    @model_validator(mode="after")
    def _ratio(self) -> "ScaleChartProps":
        v = sorted(abs(float(i.magnitude if i.magnitude is not None else i.value)) for i in self.items)
        if v[0] <= 0 or v[-1] / v[0] < 5:
            raise ValueError("scale_chart is for magnitudes >= 5x apart (use comparison for close ones)")
        return self


class UnitGridProps(_Props):
    """'1 in 7' / '86%': `total` tokens, the first `count` lighting on the `land` sync, under a display headline."""
    total: int = Field(ge=2, le=100)
    count: int = Field(ge=0, le=100)
    headline: str = Field(min_length=1, max_length=12)
    label: str | None = Field(None, max_length=60)
    kicker: str | None = Field(None, max_length=30)
    icon: Literal["dot", "square", "mile"] | None = None
    tone: Literal["ink", "accent"] | None = Field(None, description="the ground (a look system sets it per world)")
    source: str | None = Field(None, max_length=80)

    @model_validator(mode="after")
    def _count(self) -> "UnitGridProps":
        if self.count > self.total:
            raise ValueError("unit_grid: count > total")
        return self


class MacroInsertProps(_Props):
    """v3.2 Look: a macro insert, an extreme close-up of ONE physical detail the line names (studio/planner/inserts.py).
    Drawn in the active world's paper, ink and accent. Illustrative props only: the narration's own words and figure,
    never a name, logo or record number it did not say.
    stamp: `word` comes down on `line` on the hit sync; signature: a pen line written under `lines`;
    ticket: the perforated edge of a ticket / pass with up to four `fields`; ledger: one inked ledger line, `label` and
    the figure; receipt: the torn edge of a receipt, the figure printing on the land sync."""
    kind: Literal["stamp", "signature", "ticket", "ledger", "receipt"]
    word: str | None = Field(None, max_length=16, description="stamp: the stamped word (CANCELLED, FILED ...)")
    line: str | None = Field(None, max_length=80, description="stamp: the typed line under the stamp")
    lines: list[str] | None = Field(None, max_length=4, description="signature: typed lines above the signature")
    title: str | None = Field(None, max_length=24, description="ticket: TICKET, PASS, RESERVATION")
    fields: list[list[str]] | None = Field(None, max_length=4, description="ticket: [[LABEL, VALUE], ...]")
    label: str | None = Field(None, max_length=40, description="ledger / receipt: what the figure is")
    value: Num | None = None
    prefix: str | None = Field(None, max_length=3)
    suffix: str | None = Field(None, max_length=12, description="'/yr', or a counted unit said after the figure "
                               "(' miles': inserts.unit_suffix)")
    decimals: int | None = Field(None, ge=0, le=3)
    kicker: str | None = Field(None, max_length=30)
    pill: str | None = Field(None, max_length=24,
                             description="ledger: the figure's qualifier as said ('about', 'more than'), written over it")

    @model_validator(mode="after")
    def _kind(self) -> "MacroInsertProps":
        if self.kind == "stamp" and not self.word:
            raise ValueError("macro_insert stamp needs a word")
        if self.kind in ("ledger", "receipt") and self.value is None:
            raise ValueError(f"macro_insert {self.kind} needs a value")
        for f in self.fields or []:
            if len(f) != 2 or not all(isinstance(x, str) and 0 < len(x) <= 16 for x in f):
                raise ValueError("ticket fields are [LABEL, VALUE] pairs of short strings")
        return self


WEEKDAYS = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")


class CalendarProps(_Props):
    """v3.3: the date a line says, as a calendar (renderer/src/kit/stage/CalendarPage.tsx). month: the month's page in
    its real weekday layout (computed by the renderer from year and month), `day` ringed on the `land` sync. week: the
    seven days, `weekday` ringed on `land`, `tag` written under the ring. year (additive): a line that says only a
    year; the twelve months laid out, the year written in on `land` (never before it is said). Only the line's (or
    its fact's) date: no events are written into other days."""
    mode: Literal["month", "week", "year"] = "month"
    year: int | None = Field(None, ge=1600, le=2200)
    month: int | None = Field(None, ge=1, le=12)
    day: int | None = Field(None, ge=1, le=31)
    weekday: Literal["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"] | None = None
    tag: str | None = Field(None, max_length=12)
    label: str | None = Field(None, max_length=60)
    kicker: str | None = Field(None, max_length=30)
    tone: Literal["ink", "accent"] | None = Field(None, description="the ground (a look system sets it per world)")
    source: str | None = Field(None, max_length=80)

    @model_validator(mode="after")
    def _date(self) -> "CalendarProps":
        if self.mode == "month":
            if self.year is None or self.month is None:
                raise ValueError("calendar month page needs year and month")
            if self.day is not None:
                import calendar as _cal
                if self.day > _cal.monthrange(self.year, self.month)[1]:
                    raise ValueError(f"calendar: {self.year}-{self.month:02d} has no day {self.day}")
        elif self.mode == "year":
            if self.year is None or self.month is not None or self.day is not None:
                raise ValueError("calendar year page takes the year alone (a month or a day is the month page)")
        elif self.weekday is None:
            raise ValueError("calendar week strip needs the weekday it rings")
        return self


class CaseFileEntry(_Props):
    source: str = Field(min_length=2, max_length=64)
    tab: str | None = Field(None, max_length=24)      # the short name the drawer tab carries ('Seligson case')
    year: str | None = Field(None, max_length=8)


class CaseFileProps(_Props):
    """v3.3: the story's record as a file drawer (renderer/src/kit/stage/CaseFile.tsx). `files`: the sources the
    narration has rested on so far, in the order first cited; `active`: the one this line rests on, pulled forward
    as an index card carrying `claim`, the story's verified fact from it (the fact sheet's words, never a quotation
    or a facsimile of the document), and `standing` (COURT RECORD, PRESS, LATER SUMMARY)."""
    files: list[CaseFileEntry] = Field(min_length=1, max_length=6)
    active: int | None = Field(None, ge=0, le=5)
    claim: str = Field(min_length=12, max_length=200)
    standing: str | None = Field(None, max_length=24)
    kicker: str | None = Field(None, max_length=24)   # REPORTED / THE RECORD SHOWS: the claim is our words, not a quote

    @model_validator(mode="after")
    def _active(self) -> "CaseFileProps":
        if self.active is not None and self.active >= len(self.files):
            raise ValueError("case_file active: past the last file")
        return self


STAGE_COMPONENTS = ("hero_number", "portrait_frame", "portrait_roster", "photo_prop", "doc_quote", "name_wall",
                    "illustration_plate", "money_pipe", "spine_diagram", "running_ledger", "scale_chart", "unit_grid", "macro_insert")


class GraphicLayer(str, Enum):
    card = "card"          # full-screen text card when on a flat background
    chart = "chart"        # data visual
    evidence = "evidence"  # documents, headlines, transcripts, tickers, maps
    overlay = "overlay"    # drawn over footage, never full screen
    plate = "plate"        # v2.5: a full-frame picture placed by a graphic (illustration plate)


PROPS: dict[str, tuple[type[_Props], GraphicLayer]] = {
    "title_card": (TitleCardProps, GraphicLayer.card),
    "big_number": (BigNumberProps, GraphicLayer.card),
    "quote": (QuoteProps, GraphicLayer.card),
    "bullet_list": (BulletListProps, GraphicLayer.card),
    "bar_chart": (BarChartProps, GraphicLayer.chart),
    "line_chart": (LineChartProps, GraphicLayer.chart),
    "timeline": (TimelineProps, GraphicLayer.chart),
    "comparison": (ComparisonProps, GraphicLayer.chart),
    "map_pins": (MapPinsProps, GraphicLayer.chart),
    "headline": (HeadlineProps, GraphicLayer.evidence),
    "document": (DocumentProps, GraphicLayer.evidence),
    "news_card": (NewsCardProps, GraphicLayer.evidence),
    "ticker": (TickerProps, GraphicLayer.evidence),
    "route_map": (RouteMapProps, GraphicLayer.evidence),
    "lower_third": (LowerThirdProps, GraphicLayer.overlay),
    "number_callout": (NumberCalloutProps, GraphicLayer.overlay),
    "mechanism": (MechanismProps, GraphicLayer.chart),
    # v2.5 Stage
    "hero_number": (HeroNumberProps, GraphicLayer.card),
    "portrait_frame": (PortraitFrameProps, GraphicLayer.evidence),
    "portrait_roster": (PortraitRosterProps, GraphicLayer.evidence),
    "photo_prop": (PhotoPropProps, GraphicLayer.evidence),
    "doc_quote": (DocQuoteProps, GraphicLayer.evidence),
    "name_wall": (NameWallProps, GraphicLayer.evidence),
    "illustration_plate": (IllustrationPlateProps, GraphicLayer.plate),
    # v2.7
    "money_pipe": (MoneyPipeProps, GraphicLayer.chart),
    # v2.8
    "spine_diagram": (SpineDiagramProps, GraphicLayer.chart),
    # v2.9
    "running_ledger": (RunningLedgerProps, GraphicLayer.chart),
    "scale_chart": (ScaleChartProps, GraphicLayer.chart),
    "unit_grid": (UnitGridProps, GraphicLayer.chart),
    # v3.2 Look
    "macro_insert": (MacroInsertProps, GraphicLayer.evidence),
    # v3.3
    "calendar": (CalendarProps, GraphicLayer.chart),
    "case_file": (CaseFileProps, GraphicLayer.evidence),
}


def validate_props(component: str, props: dict) -> dict:
    """Validate and normalise props (aliases kept, unset optionals dropped)."""
    model, _ = PROPS[component]
    return model.model_validate(props).model_dump(by_alias=True, exclude_none=True, exclude_defaults=False)


def layer(component: str) -> GraphicLayer:
    return PROPS[component][1]
