import shutil
import subprocess

import numpy as np
import pytest

from studio.editorial.filing import (capture_filing, locate_phrase, merge_line_rects, push_window,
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


def _playwright() -> bool:
    if not shutil.which("node"):
        return False
    return subprocess.run(["node", "-e", "require('playwright')"], capture_output=True, check=False).returncode == 0


@pytest.mark.skipif(not _playwright(), reason="needs node with the playwright module")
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


def test_end_window_slides_or_widens_so_no_label_is_cut():
    from studio.editorial.filing import clean_end_window
    W, H = 3200, 1800
    focus = (1500, 800, 300, 60)                      # the highlighted phrase, middle column
    boxes = [(1000, 700, 480, 50), (1820, 700, 480, 50), (1500, 800, 300, 60)]  # neighbouring diagram labels
    cw, cx = clean_end_window((W, H), focus, 333.0, boxes)
    x0, x1 = cx - cw / 2, cx + cw / 2
    assert x0 <= focus[0] and x1 >= focus[0] + focus[2]                     # the phrase stays in view
    assert not any(b[0] < e < b[0] + b[2] for b in boxes for e in (x0, x1))  # no edge through a label
    # a long body line is ignored: a push-in on prose always crops lines
    cw2, _ = clean_end_window((W, H), focus, 400.0, [(0, 800, 3200, 40), (1500, 800, 300, 60)])
    assert cw2 == 400.0


def test_the_push_settles_after_the_last_highlight_and_leaves_a_hold():
    from studio.editorial.filing import settle_fraction
    f = settle_fraction(8.0, [(0, 1, 1.0, 0.8), (1, 2, 3.0, 1.0)])     # last stroke ends at 4.0 s
    assert abs(f * 8.0 - 4.5) < 1e-6
    assert settle_fraction(4.0, [(0, 1, 3.0, 1.0)]) * 4.0 <= 2.5        # still 1.5 s to read
    assert settle_fraction(2.0, [(0, 1, 0.1, 0.2)]) >= 0.45             # never a snap


def test_dark_edge_bands_are_painted_paper_and_text_is_kept():
    from studio.editorial.filing import fill_dark_bands
    page = np.full((200, 300, 3), 250, np.uint8)
    page[100:104, 20:200] = 10            # a line of text
    page[-6:] = 30                        # a viewport strip at the bottom
    out = fill_dark_bands(page)
    assert out[-6:].min() > 200
    assert out[100:104, 20:200].max() < 50


def test_a_rule_cut_by_the_page_edge_is_painted_out():
    from studio.editorial.filing import fill_dark_bands
    page = np.full((200, 300, 3), 250, np.uint8)
    page[-5:, :160] = 0                   # half-width rule at the very edge
    assert fill_dark_bands(page)[-5:].min() > 200
