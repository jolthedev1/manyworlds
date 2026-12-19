"""Kit motion pass: the in-between frames of each component's first second (every 3rd frame, phone size).

- formatNumber(countTo): a count keeps the final figure's unit ("$0.2B .. $2.4B"); it stepped down to "$228M",
  "$817M" on the way and BigNumber's count ran wider than the frame.
- BarChart / LineChart: a value label waits at the bar's or line's final end (the ghost's end) and counts there; it
  rode the growing tip across the ghost and, on the line, over the x-axis labels.
- Comparison (ratio): a figure set inside its bar shows only once the bar is under it; the growing bar's edge sliced
  through it ("$4.6|2").
- RunningLedger: the total counts from the total before the new row when the rows add up (it said the final "$39.5M"
  through the whole write-in of the "$1.5M" row) and keeps the final decimals while it counts.
- ScaleChart: the big square is at full size from the cut; growing from 0.6, its top edge swept down through its own
  figure and label.

The planner's ep01/ep02 viewer pass:
- MacroInsert stamp: a long word is set smaller to fit the band, never cut ("DISCONTINUED" was "DISCONTINUE").
- MacroInsert ledger line: the figure's qualifier (`pill`, "about") is written over the amount (ep02 u056).
- HeroNumber on a ground's paper: the figure's whole text box stays on the sheet and the land does not slam it past
  the edge (ep01 u091's "5" ran 7 px past the Desk's page).
"""
import json
import math
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "renderer/src/kit"
ESBUILD = ROOT / "renderer/node_modules/.bin/esbuild"

needs_node = pytest.mark.skipif(not shutil.which("node") or not ESBUILD.exists(),
                                reason="needs node and the renderer's node_modules")


def _run(tmp_path, rel: str, expr: str):
    entry = tmp_path / "entry.ts"
    entry.write_text(f"import * as M from {json.dumps(str((KIT / rel).with_suffix('')))};\n"
                     f"console.log(JSON.stringify({expr}));\n")
    out = tmp_path / "e.cjs"
    subprocess.run([str(ESBUILD), str(entry), "--bundle", "--platform=node", "--format=cjs", "--log-level=error",
                    f"--outfile={out}"], check=True, cwd=ROOT / "renderer")
    return json.loads(subprocess.run(["node", str(out)], check=True, capture_output=True, text=True).stdout)


def _src(rel: str) -> str:
    return (KIT / rel).read_text()


@needs_node
def test_count_keeps_final_unit(tmp_path):
    steps = [0, 0.05, 0.1, 0.34, 0.5, 0.9, 1.0]
    r = _run(tmp_path, "common.tsx",
             f"{json.dumps(steps)}.map((t) => M.formatNumber(2.4 * t, 1, '$', 'B', 2.4))")
    assert r[0] == "$0.0B" and r[-1] == "$2.4B"
    assert all(s.endswith("B") and s.startswith("$") for s in r), r
    assert max(len(s) for s in r) == len("$2.4B")
    # without countTo the settled-figure rules are unchanged: a fraction steps down, zero drops the unit
    plain = _run(tmp_path, "common.tsx", "[M.formatNumber(0.228, 3, '$', 'B'), M.formatNumber(0, 1, '$', 'M')]")
    assert plain == ["$228M", "$0.0"]


@needs_node
def test_ledger_total_counts_from_before_the_new_row(tmp_path):
    rows = [{"label": "Ira Haupt", "value": 38, "prefix": "$", "suffix": "M"},
            {"label": "Williston & Beane", "value": 1.5, "prefix": "$", "suffix": "M"}]
    total = {"value": 39.5, "prefix": "$", "suffix": "M"}
    r = _run(tmp_path, "stage/NumberMoves.tsx",
             f"[M.ledgerTotalFrom({json.dumps(rows)}, 1, {json.dumps(total)}),"
             f" M.ledgerTotalFrom({json.dumps(rows)}, 1, {json.dumps({**total, 'from': 30})}),"
             f" M.ledgerTotalFrom({json.dumps(rows)}, 1, {json.dumps({**total, 'value': 50})})]")
    assert r == [38, 30, 50]
    counts = _run(tmp_path, "stage/NumberMoves.tsx",
                  f"[38, 38.37, 38.9, 39.5].map((v) => M.fmtCount({json.dumps(total)}, v))")
    assert counts == ["$38.0M", "$38.4M", "$38.9M", "$39.5M"]
    assert "fmtCount(props.total, totalFrom" in _src("stage/NumberMoves.tsx")


@needs_node
def test_scale_chart_reference_square_does_not_grow(tmp_path):
    r = _run(tmp_path, "stage/NumberMoves.tsx",
             "[M.scaleSquareSide(0, 700, 0), M.scaleSquareSide(0, 700, 1), M.scaleSquareSide(1, 100, 0),"
             " M.scaleSquareSide(1, 100, 1)]")
    assert r == [700, 700, 60, 100]
    assert "scaleSquareSide(k," in _src("stage/NumberMoves.tsx")


def test_counting_components_pass_count_to():
    assert "formatNumber(b.value * (pop ? 1 : p), decimals, prefix, suffix, b.value)" in _src("BarChart.tsx")
    assert _src("Comparison.tsx").count("str(s.suffix), v)") == 2
    for rel in ("BigNumber.tsx", "NumberCallout.tsx"):
        assert ", value)" in _src(rel) and "formatNumber(" in _src(rel), rel


def test_value_labels_wait_at_the_final_end():
    bar = _src("BarChart.tsx")
    assert "const tipX = neg ? baseX - w : baseX + w;" in bar
    assert "top: (neg ? endY + 12 : endY - V * 1.15 - 8) * u" in bar
    line = _src("LineChart.tsx")
    assert "const last = pts[pts.length - 1];" in line and "x: last[0], y: last[1]" in line


def test_inside_figure_waits_for_its_bar():
    c = _src("Comparison.tsx")
    assert "const under = inside ?" in c
    assert "const figOpacity = (pop ? popIn : Math.min(1, t * 3)) * under;" in c


# ------------------------------------------------------------------ the planner's ep01/ep02 viewer pass

@needs_node
def test_stamp_word_is_never_cut_and_fits_its_band(tmp_path):
    words = ["PAID", "SUSPENDED", "DISCONTINUED", "MISAPPROPRIATED"]
    r = _run(tmp_path, "MacroInsert.tsx", f"[{json.dumps(words)}.map((w) => M.stampGeometry(w)), M.STAMP_ADVANCE]")
    geos, adv = r
    for w, g in zip(words, geos):
        half = g["band"][1] - 100
        chord = 2 * math.sqrt(88 ** 2 - half ** 2) - 8
        # the word is set at a size whose own width fits the band: never squeezed narrower than its face
        assert len(w) * g["wordSize"] * adv <= chord + 0.5, (w, g)
        assert abs(g["wordLen"] - len(w) * g["wordSize"] * adv) < 0.5, (w, g)
        assert g["ringSize"] <= 15
    assert geos[0]["wordSize"] == 32 and geos[2]["wordSize"] < 26          # a long word is set smaller
    src = _src("MacroInsert.tsx")
    assert "slice(0, 11)" not in src and "word={word}" in src             # "DISCONTINUED" was cut to "DISCONTINUE"


@needs_node
def test_ledger_line_writes_its_qualifier_over_the_amount(tmp_path):
    r = _run(tmp_path, "MacroInsert.tsx", "[M.ledgerPillSize(250), M.ledgerPillSize(100), M.ledgerPillTop(760, 250, M.ledgerPillSize(250))]")
    size, small, top = r
    assert 44 <= small <= size <= 92
    assert top + size * 1.15 <= 760 - 250 * 0.86 - 11                     # clear of the amount's cap height
    src = _src("MacroInsert.tsx")
    assert 'data-qc="ledger-pill"' in src and "pill?: string;" in src
    from studio.schemas.graphics import MacroInsertProps
    assert MacroInsertProps(kind="ledger", value=15000, prefix="$", pill="about").pill == "about"   # ep02 u056


@needs_node
def test_hero_figure_stays_on_the_paper(tmp_path):
    r = _run(tmp_path, "stage/HeroNumber.tsx",
             "[M.heroFigureMax({pill: false, sub: true, captionSafe: false}), "
             "M.heroFigureMax({pill: false, sub: true, captionSafe: false, onPaper: true}), M.HERO_TEXT_BOX, "
             "M.heroPopScale(0, false), M.heroPopScale(0, true), M.heroPopScale(1, true)]")
    stage, paper, box, slam, press0, press1 = r
    # on the paper the figure's whole text box (ascent + descent) fits the room the 1.0 em line had: ep01 u091's "5"
    # ran 7 px past the Desk's page
    assert paper * (box + 0.12) <= stage * (1 + 0.12) + 1 and box >= 1.08 and paper < stage
    assert slam > 1 and press0 == 1 and press1 == 1                        # no slam past the sheet on a ground
    src = _src("stage/HeroNumber.tsx")
    assert "useGroundBox() !== null" in src and "onPaper})" in src
