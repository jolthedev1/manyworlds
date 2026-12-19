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


@needs_node
def test_ledger_amount_is_written_from_the_cut_in_whole_glyphs(tmp_path):
    # u105: land at frame 63 (the line was empty for 2 s, then wiped through "4,00(")
    r = _run(tmp_path, "{a: M.ledgerInk(0, 63), b: M.ledgerInk(63, 63), c: M.ledgerInk(13, 2), "
                       "g: [0.1, 0.33, 0.5, 0.77].map((k) => Array.from({length: 9}, (_, i) => M.glyphInk(k, i, 9)))}")
    assert r["a"] > 0 and r["b"] == 1 and r["c"] > 0.95
    for row in r["g"]:
        assert sum(1 for x in row if 0 < x < 1) <= 1      # at most one glyph mid-stroke, never a cut glyph
        assert row == sorted(row, reverse=True)            # written left to right


def test_macro_insert_content_stays_inside_the_frame_at_the_shots_end():
    """With the beat's 4.5% push-in, a 6% creep carried the stamp line off the left edge and 8,043 off the right
    edge by the end frame (u083, u124, u131; u011, u041, u085, u146). Sheet x -> screen x at the end frame."""
    src = SRC.read_text()
    import re
    money_r = int(re.search(r"const MONEY_R = (\d+);", src).group(1))
    line_x = int(re.search(r"const lineX = (\d+);", src).group(1))
    push = 1.045

    def end_x(sheet_x, sheet_left, creep, origin):
        x = sheet_x + sheet_left
        x = origin + (x - origin) * creep          # the insert's creep
        return 960 + (x - 960) * push              # the beat's push-in
    assert end_x(money_r, -140, 1.03, 0.62 * 1920) <= 1920 - 120
    assert end_x(line_x, -160, 1.025, 0.50 * 1920) >= 120
