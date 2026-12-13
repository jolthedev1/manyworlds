"""v1.7: line charts that name a dataset are plotted from it at asset time, with the citation."""

from __future__ import annotations

from types import SimpleNamespace as NS

import pytest

from studio.agents.assets import _resolve_chart
from studio.schemas.shotlist import Beat
from studio.verified_data import DataPoint


def _beat(props):
    return Beat.model_validate({"id": "g1", "words": {"start": 0, "end": 3}, "intent": "show inflation since 2015",
                                "shot": {"type": "motion_graphic", "graphic": {"component": "line_chart", "props": props}}})


def _ctx(resolver):
    return NS(data_resolver=resolver, flags={}, log=[])


def test_data_ref_chart_is_plotted_from_the_dataset_with_its_citation():
    b = _beat({"title": "Prices", "data_ref": {"source": "fred", "series": "CPIAUCSL", "start": "2015"}})
    pts = [DataPoint(value=200 + i * 5, period=f"{y}-01-01", source="FRED", url="https://fred.stlouisfed.org",
                     series_id="CPIAUCSL") for i, y in enumerate(range(2010, 2025))]
    ctx = _ctx(lambda ref: pts)
    _resolve_chart(ctx, b)
    props = b.shot.graphic.props
    assert props["series"][0]["points"] and props["x_labels"][0] == "2015"
    assert props["source"].startswith("FRED") and props["data_ref"]["series"] == "CPIAUCSL"
    assert not ctx.flags


def test_unreachable_data_flags_the_beat_and_qc_blocks_the_empty_chart():
    b = _beat({"title": "Prices", "data_ref": {"source": "fred", "series": "CPIAUCSL"}})
    def boom(ref):
        raise ConnectionError("no route")
    ctx = _ctx(boom)
    _resolve_chart(ctx, b)
    assert "could not be fetched" in ctx.flags["g1"]
    from studio.agents.final_qc import check_empty_charts
    issues = check_empty_charts(NS(beats=[NS(id="g1", start=0.0, shot=b.shot)]))
    assert [(i.check, i.severity.value) for i in issues] == [("empty_chart", "blocker")]


def test_a_chart_needs_series_or_a_data_ref():
    with pytest.raises(Exception, match="series, or a data_ref"):
        _beat({"title": "Nothing"})
    assert _beat({"series": [{"points": [1, 2]}]}).shot.graphic.props["series"]
