import shutil

import numpy as np
import pytest

from studio.editorial.filing import (FilingCapture, capture_filing, locate_phrase, merge_line_rects, push_window,
                                     render_filing_shot, sweep_mask)


def test_inline_boxes_on_one_line_merge_and_lines_stay_in_order():
    rects = [(300, 100, 50, 20), (10, 100, 280, 20), (10, 130, 120, 20)]
    assert merge_line_rects(rects) == [(10, 100, 340, 20), (10, 130, 120, 20)]


def test_sweep_fills_lines_in_reading_order():
    rects = [(10, 10, 100, 10), (10, 40, 100, 10)]
    half = sweep_mask((60, 200), rects, 0.5)
    assert half[15, 60] == 1 and half[45, 20] == 0          # first line done, second not started
    assert sweep_mask((60, 200), rects, 0.0).sum() == 0
    full = sweep_mask((60, 200), rects, 1.0)
    assert full[45, 100] == 1


def test_push_window_starts_on_the_page_and_ends_on_the_phrase():
    W, H = 3840, 2160
    x, y, cw, ch = push_window((W, H), (2000, 1500, 600, 60), 0.0)
    assert (x, y, cw, ch) == (0, 0, 3840, 2160)
    x, y, cw, ch = push_window((W, H), (2000, 1500, 600, 60), 1.0)
    assert cw < W and x <= 2000 and x + cw >= 2600 and y <= 1500 and y + ch >= 1560
    # two passages far apart: the end window still holds both
    x, y, cw, ch = push_window((W, H), (500, 400, 600, 900), 1.0)
    assert y <= 400 and y + ch >= 1300


def test_locate_phrase_spans_lines_and_tolerates_ocr_slips():
    lines = [("which account will be swept daity into a", (0, 0, 400, 20)),
             ("segregated collection account (the", (0, 30, 340, 20))]
    rects = locate_phrase(lines, "swept daily into a segregated collection account")
    assert len(rects) == 2 and rects[0][0] > 150 and rects[1][0] == 0
    assert locate_phrase(lines, "nothing like this at all here") is None


@pytest.mark.skipif(not shutil.which("node"), reason="needs node playwright")
def test_capture_finds_the_quote_and_refuses_a_misquote(tmp_path):
    html = tmp_path / "f.htm"
    html.write_text("<html><body><p>Intro text.</p><p>Multiplying MPH 2019 EBITDA by a factor of 12 equates "
                    "to a valuation of approximately $21.9 billion.</p><img src='http://example.com/x.png'>"
                    "</body></html>")
    cap = capture_filing(html, "approximately  $21.9 billion", tmp_path, viewport=(400, 225), scale=2)
    assert cap.image.exists() and cap.rects and all(r[2] > 0 for r in cap.rects)
    with pytest.raises(LookupError):
        capture_filing(html, "approximately $22 billion", tmp_path, viewport=(400, 225), scale=2)
    out = render_filing_shot(cap, tmp_path / "s.mp4", seconds=0.5, fps=10, width=320, height=180,
                             marks=[(0, len(cap.rects), 0.1, 0.2)])
    assert out.stat().st_size > 0
