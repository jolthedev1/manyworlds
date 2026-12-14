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
    value: Num = Field(ge=0)
    highlight: bool = False
    color: Tone | None = None


class BarChartProps(_Sourced):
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
    from_: int = Field(alias="from")
    to: int
    tone: Tone | None = None
    dashed: bool = False
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class RouteMapProps(_Header):
    """Route lines drawn over a real map plate (map_src) or a stylised fallback."""
    map_src: str | None = None
    points: list[RoutePoint] = Field(min_length=2, max_length=16)
    routes: list[Route] = Field(min_length=1)
    region_label: str | None = None
    source: str | None = None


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


class GraphicLayer(str, Enum):
    card = "card"          # full-screen text card when on a flat background
    chart = "chart"        # data visual
    evidence = "evidence"  # documents, headlines, transcripts, tickers, maps
    overlay = "overlay"    # drawn over footage, never full screen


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
}


def validate_props(component: str, props: dict) -> dict:
    """Validate and normalise props (aliases kept, unset optionals dropped)."""
    model, _ = PROPS[component]
    return model.model_validate(props).model_dump(by_alias=True, exclude_none=True, exclude_defaults=False)


def layer(component: str) -> GraphicLayer:
    return PROPS[component][1]
