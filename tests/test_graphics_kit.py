"""v2.4 data-graphic kit: schema stays backward compatible and accepts negative bars; the kit source keeps
the frame-filling scale tokens (guards against a silent regression to skinny bars and tiny labels)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from studio.schemas.graphics import BarChartProps, validate_props

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "renderer" / "src" / "kit"


def test_negative_bars_validate():
    props = {"title": "How far revenue fell", "orientation": "vertical", "value_suffix": "%",
             "bars": [{"label": "United", "value": -19}, {"label": "MileagePlus", "value": -2, "highlight": True}]}
    out = validate_props("bar_chart", props)
    assert [b["value"] for b in out["bars"]] == [-19, -2]


def test_mixed_sign_bars_validate():
    m = BarChartProps.model_validate({"bars": [{"label": "2019", "value": 9.6}, {"label": "2020", "value": -42.0}]})
    assert m.bars[1].value == -42.0


def test_legacy_positive_bars_unchanged():
    """A pre-2.4 plan (non-negative values, the old '-' prefix idiom included) validates to the same props."""
    legacy = {"count": "pop", "kicker": "The 2008-09 recession", "title": "How far revenue fell",
              "bars": [{"label": "United", "value": 19}, {"label": "MileagePlus", "value": 2, "highlight": True}],
              "value_prefix": "-", "value_suffix": "%", "decimals": 0, "orientation": "vertical", "max": 20,
              "source": "MileagePlus investor presentation, June 2020"}
    out = validate_props("bar_chart", legacy)
    assert out["bars"][0] == {"label": "United", "value": 19, "highlight": False}
    assert out["value_prefix"] == "-" and out["max"] == 20


def test_bar_still_rejects_unknown_fields_and_missing_value():
    with pytest.raises(Exception):
        validate_props("bar_chart", {"bars": [{"label": "x"}]})
    with pytest.raises(Exception):
        validate_props("bar_chart", {"bars": [{"label": "x", "value": 1, "colour": "accent"}]})


def test_demo_plan_graphics_still_validate():
    plan = json.loads((ROOT / "renderer" / "public" / "demo" / "demo-plan.json").read_text())
    n = 0
    for b in plan.get("beats", []):
        g = b.get("graphic") or {}
        if g.get("component") in ("bar_chart", "big_number", "comparison", "timeline", "line_chart"):
            validate_props(g["component"], g["props"])
            n += 1
    assert n >= 1


# ---------------------------------------------------------------- scale tokens in the kit source

def _src(name: str) -> str:
    return (KIT / name).read_text()


def test_bar_chart_scale_tokens():
    s = _src("BarChart.tsx")
    # horizontal bars up to 170 px, never under 60; values 56-96 px; labels >= 40 px when stacked
    assert "stacked ? 170" in s and "stacked ? 60" in s
    assert "stacked ? 56" in s and "stacked ? 96" in s
    assert re.search(r"labelSize = stacked \? Math\.max\(40", s)
    # vertical columns 180-360 px wide
    assert "Math.min(360, colW * 0.6)" in s
    # negatives and the legacy "-" prefix
    assert "legacyNeg" in s and "b.value < 0" in s


def test_entry_is_never_blank():
    # header readable by frame 3; labels/axes start at frame 0
    assert "quick" in _src("Header.tsx")
    assert "progress(frame, 0, 6, easeOut)" in _src("BarChart.tsx")
    assert "progress(frame, 0, 6, easeOut)" in _src("Comparison.tsx")
    assert "ghost" in _src("Timeline.tsx")


def test_big_number_is_fitted_to_frame():
    s = _src("BigNumber.tsx")
    assert "Math.min(470, fit" in s and "estWidth(finalText" in s


def test_comparison_numeric_sides_draw_the_ratio():
    s = _src("Comparison.tsx")
    assert "RatioComparison" in s and "if (bothNumeric) return <RatioComparison" in s
