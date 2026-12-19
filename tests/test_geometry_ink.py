"""geometry_qc judges a glyph by its ink, not its font box (round 9): ep02 u049's "∞" (160px, ink at y 98-178) was
flagged off frame because its em box ran past the top edge. The probe now measures each glyph's ink (canvas
actualBoundingBox, scaled to the drawn em box) and uses it for off-frame, clip and overlap samples. A real cut must
still be caught: a word cut by its parent's overflow (the old "$USPENDED") and a glyph past the frame edge."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from studio.editorial.geometry_qc import frame_findings

ROOT = Path(__file__).resolve().parents[1]
BROWSER = os.environ.get("REMOTION_BROWSER",
                         "/opt/pw-browsers/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell")

PAGE = """<html><body style="margin:0;width:1920px;height:1080px;background:#123;overflow:hidden">
<svg width="1920" height="1080" viewBox="0 0 1920 1080" style="position:absolute;left:0;top:0">
<text x="1500" y="125" font-family="DejaVu Sans" font-size="160" fill="#fff">&#8734;</text>
<text x="1860" y="600" font-family="DejaVu Sans" font-size="120" fill="#fff">S</text>
<defs><path id="ring" d="M 1000 900 A 160 160 0 0 1 1320 900" /></defs>
<text font-family="DejaVu Sans" font-weight="700" font-size="44" fill="#fff"><textPath href="#ring">STOPPED</textPath></text>
</svg>
<div style="position:absolute;left:300px;top:400px;width:250px;height:120px;overflow:hidden">
<div style="font:700 110px 'DejaVu Sans';color:#fff;white-space:nowrap">$USPEND</div></div>
<div style="position:absolute;left:300px;top:700px;font:700 80px 'DejaVu Sans';color:#fff">WHOLE</div>
</body></html>"""


def _beat():
    return {"id": "u049", "kind": "graphic", "start_frame": 0, "duration_frames": 200,
            "graphic": {"component": "spine_diagram", "props": {}}}


@pytest.mark.skipif(not shutil.which("node") or not Path(BROWSER).exists() or not (ROOT / "renderer/node_modules").exists(),
                    reason="needs node, the renderer's node_modules and a headless Chrome")
def test_probe_measures_ink_and_still_catches_real_cuts(tmp_path):
    page = tmp_path / "page.html"
    page.write_text(PAGE)
    out = subprocess.run(["node", "scripts/probe_html.mjs", str(page)], cwd=ROOT / "renderer", capture_output=True,
                         text=True, timeout=180, check=True).stdout
    geo = json.loads(out)
    by = {t["text"]: t for t in geo["texts"]}
    inf, s, sus, whole = by["\u221e"], by["S"], by["$USPEND"], by["WHOLE"]
    # the font box of the 160px "∞" runs above the frame; its ink does not
    assert inf["box"][1] < 0 < inf["ink"][1] and inf["ink"][3] < inf["box"][3]
    assert not inf.get("offframe")
    # every text's ink lies inside its font box (and is no wider than a few px past it)
    for t in geo["texts"]:
        assert t["ink"][1] >= t["box"][1] - 1 and t["ink"][3] <= t["box"][3] + 1, t
    # a real cut is still caught: the "S" past the right edge, the word its parent's overflow clips
    assert s.get("offframe") == "S"
    assert sus.get("clipped") and "D" in sus["clipped"] and "$" not in sus["clipped"]
    assert not whole.get("clipped") and not whole.get("offframe")
    # a word set along a path (a stamp's ring: its glyphs turned) is sampled in its glyph boxes, not cut
    assert not by["STOPPED"].get("clipped") and not by["STOPPED"].get("offframe")
    found = frame_findings(_beat(), geo, 120, fps=30)
    flagged = {(f.check, f.data.get("text")) for f in found}
    assert ("text_off_frame", "S") in flagged and ("text_clipped", "$USPEND") in flagged
    assert not any(f.data.get("text") == "\u221e" and f.check == "text_off_frame" for f in found)


def test_off_frame_and_unsafe_read_the_ink_box():
    # ep02 u049 as the old probe saw it: the em box from y -18, the ink from y 62
    geo = {"texts": [{"id": 0, "text": "\u221e", "role": "graphic", "name": "text", "px": 160, "opacity": 1,
                      "box": [1500, -18, 1660, 170], "ink": [1514, 62, 1648, 146], "n": 1, "g": "\u221e"}]}
    assert not frame_findings(_beat(), geo, 120, fps=30)
    geo["texts"][0]["ink"] = [1514, 10, 1648, 146]    # ink inside the frame but within 20px of its edge: unsafe only
    assert {(f.check, f.severity) for f in frame_findings(_beat(), geo, 120, fps=30)} == {("text_unsafe", "minor")}
