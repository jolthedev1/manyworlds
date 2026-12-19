"""Round 10: a picture's balance. ep02 u038's "$233,509.93" sat on the caption band with the top 57% of the frame
empty green: clear of the caption, but a fallen picture. The spotlight bleed now centres its figure on the frame's
optical centre, and geometry_qc's `lopsided` check weighs every settled frame's ink (contrast with the ground, no
chrome, captions, dressing, terrain or ground surfaces): its centroid off the optical centre, or one margin 3x its
opposite, is flagged unless the placement is declared (data-balance, a map, a desk's paper)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from studio.editorial.geometry_qc import (BALANCE_EDGE, BALANCE_INTENTS, balance_box, balance_findings, balance_stats,
                                          frame_findings)

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "renderer" / "src" / "kit"
FIX = json.loads((ROOT / "tests" / "fixtures" / "lopsided_ep02.json").read_text())
ESBUILD = ROOT / "renderer" / "node_modules" / ".bin" / "esbuild"
BROWSER = os.environ.get("REMOTION_BROWSER",
                         "/opt/pw-browsers/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell")
needs_node = pytest.mark.skipif(not shutil.which("node") or not ESBUILD.exists(), reason="needs node + esbuild")


def beat(comp="hero_number", bid="u038"):
    return {"id": bid, "kind": "graphic", "start_frame": 0, "duration_frames": 200,
            "graphic": {"component": comp, "props": {}}}


def grid(*boxes, cell=40, w=1920, h=1080, intent=()):
    """A balance grid like the probe's: each (x0, y0, x1, y1, mass) spread over the cells it covers."""
    gw, gh = -(-w // cell), -(-h // cell)
    m = [0.0] * (gw * gh)
    for x0, y0, x1, y1, wt in boxes:
        area = (x1 - x0) * (y1 - y0)
        for j in range(int(y0 // cell), min(gh, -(-int(y1) // cell))):
            oy = min(y1, (j + 1) * cell) - max(y0, j * cell)
            for i in range(int(x0 // cell), min(gw, -(-int(x1) // cell))):
                ox = min(x1, (i + 1) * cell) - max(x0, i * cell)
                if ox > 0 and oy > 0:
                    m[j * gw + i] += wt * ox * oy / area
    return {"cell": cell, "w": gw, "h": gh, "m": [[i, round(v)] for i, v in enumerate(m) if v >= 1],
            "intent": list(intent)}


CAPTION = {"text": "came to", "role": "caption", "opacity": 1, "box": [680, 906, 1248, 976], "ink": [680, 916, 1248, 966]}


def checks(geo, comp="hero_number"):
    return [f for f in frame_findings(beat(comp), geo, 100, fps=30, settled=True) if f.check == "lopsided"]


# ----------------------------------------------------------------------------------- the check, on real frames

def test_u038_bleed_on_the_caption_band_is_lopsided_and_centred_is_not():
    """The probe's grid at ep02 u038's settled frame, before (baseline on the caption band) and after (the figure on
    the optical centre)."""
    before, after = FIX["u038_before"], FIX["u038_after"]
    f = balance_findings(beat(), before, 100, fps=30)
    assert len(f) == 1 and f[0].check == "lopsided" and f[0].severity == "minor"
    assert f[0].data["dy"] > 0.15 and "below" in f[0].detail
    assert f[0].data["send_back_to"] == "shots"
    assert balance_findings(beat(), after, 100, fps=30) == []


def test_deliberate_layouts_pass():
    """Real settled frames of deliberate layouts: a spot-type hero set left of centre with its label, a ledger line
    and a calendar (ep02) all pass."""
    for k in FIX["deliberate"]:
        assert balance_findings(beat(FIX["deliberate"][k]["comp"], k), FIX["deliberate"][k]["geo"], 100, fps=30) == [], k


# ----------------------------------------------------------------------------------- the rule

def test_centroid_and_margin_rules():
    centred = {"balance": grid((560, 330, 1360, 560, 50000)), "texts": []}
    assert checks(centred) == []
    low = {"balance": grid((60, 620, 1800, 870, 120000)), "texts": [CAPTION]}
    f = checks(low)
    assert f and "below" in f[0].detail
    right = {"balance": grid((1200, 300, 1800, 600, 60000)), "texts": []}
    assert "right of centre" in checks(right)[0].detail
    # a block hard against one side, centroid inside the limit: the margin rule
    margin = {"balance": grid((180, 300, 1180, 600, 60000)), "texts": []}
    st = balance_stats(margin["balance"], (0, 0, 1920, 1080))
    assert abs(st["dx"]) <= 0.15
    assert any("right margin" in f.detail for f in checks(margin))


def test_bottom_margin_runs_to_the_caption_band():
    """The centroid is judged on the whole frame's optical centre; the bottom margin runs to the caption band (every
    layout keeps it clear): a layout set on y 420 over a caption passes."""
    geo = {"balance": grid((360, 200, 1560, 640, 80000)), "texts": [CAPTION]}
    box, foot = balance_box(geo)
    assert box[3] == 1080 and foot < 916 and checks(geo) == []


def test_a_crop_is_not_a_margin():
    """Ink that reaches the frame's edge (a print the camera is close on) has no margin there: the opposite margin is
    not compared with it. Its centroid still counts."""
    geo = {"balance": grid((0, 250, 1500, 750, 90000)), "texts": [CAPTION]}
    st = balance_stats(geo["balance"], *balance_box(geo))
    assert st["margins"]["left"] < BALANCE_EDGE and st["margins"]["right"] >= 400
    assert checks(geo) == []
    far = {"balance": grid((0, 250, 900, 750, 90000)), "texts": [CAPTION]}
    assert "left of centre" in checks(far)[0].detail


def test_declared_intent_maps_and_paper():
    off = (1200, 300, 1800, 600, 60000)
    for intent in sorted(BALANCE_INTENTS):
        assert checks({"balance": grid(off, intent=[intent]), "texts": []}) == [], intent
    assert checks({"balance": grid(off), "texts": [], "maps": [{"span_km": 900, "places": []}]}) == []
    # a desk's sheet: judged on its paper (here the content is centred on a paper set right on the desk)
    on_paper = {"balance": grid((1100, 300, 1700, 560, 60000)), "texts": [], "paper": [[900, 60, 1900, 1200]]}
    assert checks(on_paper) == []
    assert balance_box(on_paper)[0] == (900, 60, 1900, 1080)


def test_too_little_ink_is_not_judged():
    assert checks({"balance": grid((1500, 100, 1520, 120, 50)), "texts": []}) == []


# ----------------------------------------------------------------------------------- the probe

PAGE = """<html><body style="margin:0;width:1920px;height:1080px;background:#123;overflow:hidden">
<div style="position:absolute;left:-200px;top:-100px;width:1500px;height:900px;background:#eee"></div>
<div style="position:absolute;left:1300px;top:500px;width:300px;height:200px;background:#fff"></div>
<div style="position:absolute;left:200px;top:500px;width:300px;height:200px;background:#142434"></div>
<div data-qc="chrome" style="position:absolute;left:1700px;top:1000px;width:200px;height:60px;background:#fff"></div>
<div data-qc="caption" style="position:absolute;left:800px;top:940px;font:700 50px 'DejaVu Sans';color:#fff">caption</div>
<div style="position:absolute;left:300px;top:200px;font:700 100px 'DejaVu Sans';color:#fff">INK</div>
<div data-balance="thirds" style="display:none"></div>
</body></html>"""


@pytest.mark.skipif(not shutil.which("node") or not Path(BROWSER).exists() or not (ROOT / "renderer/node_modules").exists(),
                    reason="needs node, the renderer's node_modules and a headless Chrome")
def test_probe_weighs_ink_by_contrast_and_skips_ground_chrome_and_captions(tmp_path):
    page = tmp_path / "page.html"
    page.write_text(PAGE)
    out = subprocess.run(["node", "scripts/probe_html.mjs", str(page)], cwd=ROOT / "renderer", capture_output=True,
                         text=True, timeout=180, check=True).stdout
    bal = json.loads(out)["balance"]
    assert bal["intent"] == ["thirds"] and bal["cell"] == 40
    cells = dict((i, w) for i, w in bal["m"])
    at = lambda x, y: cells.get((y // 40) * bal["w"] + x // 40, 0)
    assert at(1400, 600) > 0                      # the white box
    assert at(1400, 600) > 5 * at(300, 600)       # the dark box on the dark ground barely weighs
    assert at(1800, 1020) == 0                    # chrome
    assert at(900, 960) == 0                      # the caption
    assert at(700, 150) == 0                      # the light sheet past two frame edges is a surface, not content
    assert at(380, 260) > 0                       # the type
    assert [h for h in bal["heavy"] if h["box"][0] >= 1299][0]["w"] > 0


# ----------------------------------------------------------------------------------- the kit

def _run(tmp_path, rel: str, expr: str):
    entry = tmp_path / "entry.ts"
    entry.write_text(f"import * as M from {json.dumps(str((KIT / rel).with_suffix('')))};\n"
                     f"console.log(JSON.stringify({expr}));\n")
    out = tmp_path / "e.cjs"
    subprocess.run([str(ESBUILD), str(entry), "--bundle", "--platform=node", "--format=cjs", "--log-level=error",
                    "--loader:.json=json", f"--outfile={out}"], check=True, cwd=ROOT / "renderer")
    return json.loads(subprocess.run(["node", str(out)], check=True, capture_output=True, text=True).stdout)


@needs_node
def test_spot_bleed_centres_its_figure_and_keeps_the_floor(tmp_path):
    r = _run(tmp_path, "worlds/compositions.tsx",
             "{c: M.SPOT_BLEED_CENTRE, ink: M.SPOT_INK, floor: M.SPOT_BLEED_BASELINE, "
             "long: M.spotBleedBase(832, 0.81 * 264, 0.14 * 264), big: M.spotBleedBase(832, 0.81 * 900, 0.14 * 900), "
             "qual: M.spotBleedBase(732, 0.86 * 600 + 8 + 92 * 1.15, 0.14 * 600), "
             "gut: [M.spotBleedGutter(1000), M.spotBleedGutter(1900)], margin: M.SPOT_BLEED_MARGIN}")
    # u038: a 264px figure's ink (its '$' 0.81 up, 0.14 down) is centred on the optical centre, not on the floor
    mid = r["long"] - 0.81 * 264 + (0.81 + 0.14) * 264 / 2
    assert abs(mid - r["c"]) < 1 and r["long"] < 650
    assert 480 <= r["c"] <= 520
    # a max-size figure centres too (its ink 0.81 up / 0.14 down about 497); a group too tall to centre (a qualifier
    # over a sub-raised floor) stands on its floor
    assert abs(r["big"] - (r["c"] + 0.67 * 900 / 2)) < 1 and r["big"] <= r["floor"] == 832
    assert r["qual"] == 732
    # across: a figure narrower than the frame is centred (salad u079: "$8M" hugged the left); a wide one keeps its gutter
    assert r["gut"] == [460, r["margin"]]


@needs_node
def test_unlabelled_receipt_amount_is_centred(tmp_path):
    r = _run(tmp_path, "MacroInsert.tsx", "{w: M.RECEIPT_W, bare: M.receiptAmount('', 400), lab: M.receiptAmount('FEE', 400)}")
    assert r["bare"]["left"] + r["bare"]["right"] == r["w"]          # centred on the slip (ep02 u039: "93¢")
    assert r["lab"]["right"] == r["w"] - 140                          # under a label: the amount column


def test_deliberate_placements_are_declared():
    """The layouts that sit off-centre on purpose say so (data-balance, read by the probe): a desk's sheet or print
    (paper), a ticket and a labelled ledger line (close-ups the frame crops: bleed), a print set on one side with its
    words on the other and the flush-left spot-words poster (thirds). An unlabelled ledger amount is centred and
    judged."""
    comp = (KIT / "worlds" / "compositions.tsx").read_text()
    assert "desk_page: {C: DeskPage, bare: true, balance: 'paper'}" in comp
    assert "desk_print: {C: DeskPrint, bare: true, balance: 'paper'}" in comp
    assert "data-balance={comp.balance}" in (KIT / "worlds" / "WorldFrame.tsx").read_text()
    assert comp.count('data-balance="thirds"') == 1                                   # SpotWords
    macro = (KIT / "MacroInsert.tsx").read_text()
    assert macro.count('data-balance="bleed"') == 2
    assert '{label ? <div data-balance="bleed"' in macro
    assert "side !== 'center' ? <div data-balance=\"thirds\"" in (KIT / "stage" / "PhotoProp.tsx").read_text()
    assert {"paper", "bleed", "thirds"} <= BALANCE_INTENTS
