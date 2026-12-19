"""Round 11: the leftover lopsided frames. A quote set flush left in a 1350px column left the right third empty
(ep02 u028, ep01 u067: the right margin 3.2x the left); the column now fits its longest set line and the block is
centred. The Money Pipe camera balances the drawn nodes within its zoom limits (ep01 u029 leaned left). A scale chart's
lean is its data (salad u113: the reference square is the big one) and is declared."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from studio.editorial.geometry_qc import BALANCE_INTENTS, balance_box, balance_findings, balance_stats
from studio.planner import framing as F

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "renderer" / "src" / "kit"
ESBUILD = ROOT / "renderer" / "node_modules" / ".bin" / "esbuild"
QUOTES = json.loads((ROOT / "tests" / "fixtures" / "quote_column_r11.json").read_text())
needs_node = pytest.mark.skipif(not shutil.which("node") or not ESBUILD.exists(), reason="needs node + esbuild")


def _run(tmp_path, rel: str, expr: str):
    entry = tmp_path / "entry.ts"
    entry.write_text(f"import * as M from {json.dumps(str((KIT / rel).with_suffix('')))};\n"
                     f"console.log(JSON.stringify({expr}));\n")
    out = tmp_path / "e.cjs"
    subprocess.run([str(ESBUILD), str(entry), "--bundle", "--platform=node", "--format=cjs", "--log-level=error",
                    "--loader:.json=json", f"--outfile={out}"], check=True, cwd=ROOT / "renderer")
    return json.loads(subprocess.run(["node", str(out)], check=True, capture_output=True, text=True).stdout)


def quote_beat(bid):
    return {"id": bid, "kind": "graphic", "start_frame": 0, "duration_frames": 200,
            "graphic": {"component": "quote", "props": {}}}


# ----------------------------------------------------------------------------------- 1. the quote column

@needs_node
def test_quote_lines_fill_greedily_to_the_column(tmp_path):
    r = _run(tmp_path, "Quote.tsx",
             "{a: M.quoteLines('aa bb cc dd ee'.split(' '), (s) => s.length * 10, 50), "
             "one: M.quoteLines(['averyveryverylongword', 'x'], (s) => s.length * 10, 50), hang: M.QUOTE_MARK_HANG}")
    assert r["a"] == ["aa bb", "cc dd", "ee"]          # 'aa bb' is 50 wide: fits; 'aa bb cc' does not
    assert r["one"] == ["averyveryverylongword", "x"]   # a word wider than the column stands alone, never dropped
    assert r["hang"] > 0


def test_quote_column_is_its_longest_line_and_the_block_is_centred():
    src = (KIT / "Quote.tsx").read_text()
    assert "const colW = Math.min(maxW, Math.max(...lines.map(widthOf))" in src
    assert "<div style={{width: colW * u}}>" in src
    assert "alignItems: plate ? 'flex-start' : 'center'" in src
    assert "whiteSpace: 'nowrap'" in src                 # the lines are set as measured, the browser rewraps nothing
    assert "maxWidth: 1350" not in src


def test_quote_frames_before_and_after():
    """The probe's geometry at ep02 u028 and ep01 u067's settled frames: flush left, the right margin 3.2x the left
    (lopsided); in the fitted column, centred (passes)."""
    for film, bid in (("ep02", "u028"), ("ep01", "u067")):
        before, after = QUOTES[f"before_{film}"], QUOTES[f"after_{film}"]
        assert [f.check for f in balance_findings(quote_beat(bid), before, 100, fps=30)] == ["lopsided"]
        assert balance_findings(quote_beat(bid), after, 100, fps=30) == []
        mb = balance_stats(before["balance"], *balance_box(before, 1920, 1080))["margins"]
        ma = balance_stats(after["balance"], *balance_box(after, 1920, 1080))["margins"]
        assert mb["right"] >= 3 * mb["left"]
        assert ma["right"] < 1.5 * ma["left"]


# ----------------------------------------------------------------------------------- 2. the Money Pipe camera

def test_imbalance_reads_the_drawn_nodes_centre():
    vis = [e for e in F.visible("S1") if e in F.PIPE_BOXES]
    centred = F.imbalance((960.0, 470.0, 1.0), vis)
    left = F.imbalance((1300.0, 470.0, 1.0), vis)        # camera right of the drawing: the picture leans left
    assert left > centred
    assert F.imbalance((960.0, 470.0, 1.0), []) == 0.0


def test_pipe_cam_balances_within_the_tightest_zoom():
    """S1 with the seal accented: the same zoom (1.262) and the same x, but the camera no longer sits high on the
    machine (imbalance 0.098 -> 0.052); the accent is still title-safe and no neighbour is cut."""
    props = {"state": "S1", "accent": "seal"}
    cam = F.pipe_cam(props)
    vis = [e for e in F.visible("S1") if e in F.PIPE_BOXES]
    assert cam[2] == pytest.approx(1.262, abs=0.002)
    assert F.imbalance(cam, vis) < 0.06
    assert F.accent_safe(cam, "seal")
    assert not F.clash(cam, vis)


def test_balance_never_gives_up_zoom():
    """Every Money Pipe camera is at least as tight as the tightest one that holds its targets (the balance term only
    chooses among the shifts at that zoom)."""
    for state in ("S1", "S2", "S3", "S4"):
        vis = tuple(F.visible(state))
        for focus in F.FOCUS_ON:
            targets = tuple(t for t in F.FOCUS_ON[focus] if t in vis) or vis
            F.fit.cache_clear()
            cam = F.fit(targets, vis)
            z = round(cam[2] + 0.04, 3)
            if z > F.ZOOM[1] + 1e-9:
                continue
            # one step tighter holds nothing: the fit stopped at the tightest zoom that holds its targets
            assert F.fit(targets, vis, zmax=z)[2] <= cam[2] + 1e-9


def test_u029_card_punch_in_is_held_by_the_drawing_edge():
    """ep01 u029 (S1, the card in focus and accented): at 1.44 the clamp on the drawing's left edge and the
    cash_label clash leave the camera 20px of play; it takes the best balanced of them. Its lean is the drawing's."""
    cam = F.pipe_cam({"state": "S1", "focus": "card", "accent": "card"})
    assert cam[2] == pytest.approx(1.44)
    assert F.accent_safe(cam, "card")
    vis = [e for e in F.visible("S1") if e in F.PIPE_BOXES]
    assert F.imbalance(cam, vis) < 0.04


# ----------------------------------------------------------------------------------- 3. the scale chart

def test_scale_chart_lean_is_declared():
    src = (KIT / "stage" / "NumberMoves.tsx").read_text()
    assert '<div data-balance="scale" style={{display: \'none\'}} />' in src
    assert "scale" in BALANCE_INTENTS


# ----------------------------------------------------------------------------------- 4. ink on screen

INK = json.loads((ROOT / "tests" / "fixtures" / "onscreen_ink_r11.json").read_text())
BROWSER = os.environ.get("REMOTION_BROWSER",
                         "/opt/pw-browsers/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell")
needs_chrome = pytest.mark.skipif(not shutil.which("node") or not Path(BROWSER).exists()
                                  or not (ROOT / "renderer/node_modules").exists(),
                                  reason="needs node, the renderer's node_modules and a headless Chrome")


def spine_beat(bid):
    return {"id": bid, "kind": "graphic", "start_frame": 0, "duration_frames": 200,
            "graphic": {"component": "spine_diagram", "props": {}}}


def test_u062_cut_in_weighs_only_the_ink_on_screen():
    """ep02 u062 (the S6 prime cut-in): the scale's beam, one path whose box ran 140px above the frame, was weighed as
    a filled slab over the top rows (28% top-heavy, flagged); weighed where its paint is, on screen, and as a line, the
    picture passes. The r10 latch cut-in framed high (u074) stays flagged."""
    old, new = INK["u062_r10_probe"], INK["u062_onscreen"]
    assert [f.check for f in balance_findings(spine_beat("u062"), old, 100, fps=30)] == ["lopsided"]
    assert balance_findings(spine_beat("u062"), new, 100, fps=30) == []
    assert balance_stats(old["balance"], *balance_box(old, 1920, 1080))["dy"] < -0.25
    assert abs(balance_stats(new["balance"], *balance_box(new, 1920, 1080))["dy"]) < 0.15
    assert [f.check for f in balance_findings(spine_beat("u074"), INK["u074_r10plan_onscreen"], 100, fps=30)] == ["lopsided"]


SHAPES = """<html><body style="margin:0;width:1920px;height:1080px;background:#123;overflow:hidden">
<svg width="1920" height="1080" style="position:absolute;left:0;top:0">
  <rect id="box" x="100" y="100" width="400" height="400" fill="#fff"/>
  <path id="tri" d="M 1000 100 L 1400 100 L 1000 500 Z" fill="#fff"/>
  <path id="beam" d="M 0 -900 L 1900 300" fill="none" stroke="#fff" stroke-width="4"/>
  <path id="bar" d="M 200 800 L 1000 800" fill="none" stroke="#fff" stroke-width="40"/>
</svg>
<div id="rule" style="position:absolute;left:600px;top:700px;width:1000px;height:4px;background:#fff"></div>
</body></html>"""


@needs_chrome
def test_probe_weighs_shapes_where_their_paint_is(tmp_path):
    page = tmp_path / "page.html"
    page.write_text(SHAPES)
    out = subprocess.run(["node", "scripts/probe_html.mjs", str(page)], cwd=ROOT / "renderer", capture_output=True,
                         text=True, timeout=180, check=True).stdout
    heavy = {h["name"].split("#")[-1]: h["w"] for h in json.loads(out)["balance"]["heavy"]}
    # a filled shape by its fill, not its box: the triangle is half its box
    assert heavy["tri"] == pytest.approx(heavy["box"] / 2, rel=0.12)
    # a thin stroke by its length on screen, as a line (half weight): the beam is 2250px long, 1/2.25 of it in frame
    on = 2250 * (300 / 1200)
    assert heavy["beam"] == pytest.approx(on * 4 * 0.5, rel=0.2)
    # a thick stroke (a bar) weighs all of its ink; a 4px HTML rule weighs half
    assert heavy["bar"] == pytest.approx(800 * 40, rel=0.05)
    assert heavy["rule"] == pytest.approx(1000 * 4 * 0.5, rel=0.05)


# ----------------------------------------------------------------------------------- 5. the motion pass

@needs_node
def test_receipt_amount_reads_whole_on_the_cut(tmp_path):
    """ep02 u039: the receipt printed its amount top-down from the cut, so the cut frame showed three dashes for
    '93¢'. The whole amount is on the slip from frame 0 in faded ink; the print darkens it."""
    r = _run(tmp_path, "MacroInsert.tsx", "{latent: M.RECEIPT_LATENT}")
    assert 0.2 <= r["latent"] <= 0.5
    src = (KIT / "MacroInsert.tsx").read_text()
    assert "color: alpha(w.ink, RECEIPT_LATENT * (1 - printed))" in src
