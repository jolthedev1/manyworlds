"""Macro inserts open with their subject on screen, and the insert's stamp never runs ring text through its word.

salad_back QC (blank_entry): the stamp inserts u083, u124, u131 were a bare ruled sheet for 0.8-1.7 s after the cut
(the line faded in from 0 and the stamp only appeared on a late `hit`), and the signature insert u071 was an empty
line under two blurred lines until its hit at 3.2 s (empty_graphic). In the close-up the shared stamp ran the ring
text and the inner circle through the band word ("$USPENDED"). These tests run the component's own exported
timing and geometry functions (bundled with the renderer's esbuild) and check the source for the frame-0 rules.
"""
import json
import math
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "renderer/src/kit/MacroInsert.tsx"
ESBUILD = ROOT / "renderer/node_modules/.bin/esbuild"

needs_node = pytest.mark.skipif(not shutil.which("node") or not ESBUILD.exists(),
                                reason="needs node and the renderer's node_modules")


def _run(tmp_path, expr: str):
    entry = tmp_path / "entry.ts"
    entry.write_text(f"import * as M from {json.dumps(str(SRC.with_suffix('')))};\n"
                     f"console.log(JSON.stringify({expr}));\n")
    out = tmp_path / "e.cjs"
    subprocess.run([str(ESBUILD), str(entry), "--bundle", "--platform=node", "--format=cjs", "--log-level=error",
                    f"--outfile={out}"], check=True, cwd=ROOT / "renderer")
    return json.loads(subprocess.run(["node", str(out)], check=True, capture_output=True, text=True).stdout)


@needs_node
def test_stamp_is_in_shot_from_the_cut_and_slams_on_the_hit(tmp_path):
    # u131: hit at frame 52 of 115; u083: 24; an early hit at 3
    r = _run(tmp_path, "[52, 24, 3].map((h) => ({h, a: M.stampPhase(0, h), b: M.stampPhase(15, h), "
                       "pre: M.stampPhase(h - 1, h), on: M.stampPhase(h, h)}))")
    for x in r:
        assert x["a"]["opacity"] >= 0.3 and x["b"]["opacity"] >= 0.3, x   # never an empty sheet after the cut
        assert x["on"] == {"scale": 1, "opacity": 0.9, "blur": 0}, x      # the slam lands on the word
        assert x["pre"]["opacity"] < x["on"]["opacity"], x
        # the hovering stamp may not grow over the typed line (line ends 60 px left of a 780 px stamp at 920)
        assert all(p["scale"] <= 1 + 2 * 60 / 780 + 1e-9 for p in (x["a"], x["b"], x["pre"])), x


@needs_node
def test_stamp_word_band_is_clear_of_ring_text_and_inner_circle(tmp_path):
    r = _run(tmp_path, "['SUSPENDED', 'RECEIVED', 'PAID', 'INSOLVENCY1'].map((w) => [w.length, M.stampGeometry(w)])")
    for n, g in r:
        b0, b1 = g["band"]
        half = b1 - 100
        # the word's ends stay inside the outer ring's inner edge (r 90) at the band's edge
        assert g["wordLen"] / 2 <= math.sqrt(90 ** 2 - half ** 2), (n, g)
        # each ring arc ends above/below the band, ring glyphs included (14 units tall)
        for r_base, inward in ((72, False), (84, True)):
            y_end = r_base * math.sin(math.radians(g["clear"]))
            glyph_edge = y_end - 14 if inward else y_end
            assert glyph_edge >= half, (n, g, r_base)
    src = SRC.read_text()
    assert "mask={`url(#${id}m)`}" in src            # the inner circle is knocked out under the band
    assert "from './worlds/grounds'" not in src      # not the shared stamp that runs its ring through the word


@needs_node
def test_signature_pen_is_on_paper_on_the_cut_frame(tmp_path):
    # u071: hit at frame 96 of 141 (the old insert wrote nothing until 3.2 s)
    r = _run(tmp_path, "[M.signatureProgress(0, 96, 141), M.signatureProgress(15, 96, 141), "
                       "M.signatureProgress(44, 96, 141), M.signatureProgress(10, 8, 60)]")
    assert r[0] > 0 and r[1] >= 0.5 and r[2] == 1 and r[3] > 0.3, r


def test_stamp_line_is_typed_on_the_cut_frame():
    src = SRC.read_text()
    stamp = src[src.index("const StampInsert"):src.index("the signature")]
    assert "opacity: typed" not in stamp and "const typed" not in stamp
