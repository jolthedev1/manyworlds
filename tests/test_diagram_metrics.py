"""The spine diagram measures words as the renderer draws them: one advance table, checked against the font files,
shared by the layout model (Python) and SpineDiagram.tsx. A flat 0.62 em per character once sized the SUSPENDED
stamp's plate 25% short, so the word ran off it ("$USPENDED") and the checker, using the same guess, saw nothing."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from studio.schemas import diagram_layout as L

ROOT = Path(__file__).resolve().parent.parent
TSX = (ROOT / "renderer/src/kit/stage/SpineDiagram.tsx").read_text()
FONTS = {"caps": "dm-sans-latin-700-normal.woff2", "display": "archivo-black-latin-400-normal.woff2",
         "serif": "playfair-display-latin-400-italic.woff2"}


def _ts_array(name: str) -> str:
    m = re.search(rf"export const {name}[^=]*= (\{{.*?\n\}});", TSX, re.S)
    assert m, name
    return m.group(1)


@pytest.mark.parametrize("font", sorted(FONTS))
def test_advances_match_the_font_files(font):
    ttlib = pytest.importorskip("fontTools.ttLib")
    f = ttlib.TTFont(str(ROOT / "renderer/public/fonts" / FONTS[font]))
    upm = f["head"].unitsPerEm
    cmap, hmtx = f.getBestCmap(), f["hmtx"]
    for k in range(32, 127):
        g = cmap.get(k)
        if g is None:
            continue  # the subset lacks it: the table's value is a stand-in
        assert abs(L.ADV[font][k - 32] - round(hmtx[g][0] * 1000 / upm)) <= 1, (font, chr(k))


def test_the_renderer_and_the_model_share_one_table():
    ts = _ts_array("ADV")
    for font in ("caps", "display", "serif"):
        row = re.search(rf"{font}: \[([\d,\s]+)\]", ts).group(1)
        assert [int(v) for v in row.replace("\n", "").split(",") if v.strip()] == L.ADV[font], font
    spans = re.search(r"export const GLYPH_SPAN[^=]*= \{(.*?)\};", TSX, re.S).group(1)
    for g, (lo, hi, m) in L.GLYPH_SPAN.items():
        assert re.search(rf"\b{g}: \[{lo}, {hi}, {m}\]", spans), g
    assert f"export const DOC_SUB_DY = {L.DOC_SUB_DY};" in TSX
    assert f"export const DOC_Y = {L.DOC_Y};" in TSX
    assert f"export const STAMP_PAD = {L.STAMP_PAD};" in TSX


def test_suspended_is_measured_at_its_drawn_width():
    w = L.text_w("SUSPENDED", 46, "display", 0.06)
    assert w > 9 * 46 * 0.75  # Archivo Black caps run ~0.8 em; the old guess was 0.62
    assert L.stamp_width("SUSPENDED") >= w + 2 * L.STAMP_PAD  # the plate is sized to the word, with its margin
    assert L.text_w("ab", 30, "caps") == L.text_w("AB", 30, "caps")  # caps are drawn upper-cased


def _stamp_on_pipe() -> dict:
    return {"id": "st", "fit": False, "elements": [
        {"id": "pipe", "kind": "flow", "style": "dots", "from": [500, 560], "to": [1400, 560]},
        {"id": "haupt", "kind": "token", "glyph": "brick", "x": 960, "y": 600, "text": "", "label": "HAUPT"},
        {"id": "sus", "kind": "stamp", "style": "rect", "x": 960, "y": 540, "text": "SUSPENDED", "covers": ["haupt"]}],
        "states": [{"name": "S1"}]}


def test_a_stamp_word_off_its_plate_is_caught(monkeypatch):
    """The seeded defect: the old plate width (34 px a letter). The word spills off the plate; the checker says so."""
    from studio.schemas.diagram import DiagramSpec
    spec = DiagramSpec.model_validate(_stamp_on_pipe())
    assert not [e for e in L.layout_errors(spec) if "sus" in e]
    monkeypatch.setattr(L, "stamp_width", lambda text, w=None: max(w or 0, 200, len(text) * 34))
    caught = [(i.kind, i.a, i.b) for i in L.layout_issues(spec) if "sus" in (i.a, i.b)]
    assert caught, "the seeded $USPENDED passed the checker"


def test_words_on_a_glyph_are_set_to_fit_it():
    from studio.schemas.diagram import DiagramSpec
    spec = DiagramSpec.model_validate({"id": "g", "fit": False, "elements": [
        {"id": "b", "kind": "token", "glyph": "brick", "x": 960, "y": 600, "text": "$250K PAID ONCE IN CASH"},
        {"id": "box", "kind": "token", "glyph": "box", "x": 960, "y": 300, "text": "CAYMAN CO.", "sub": "OWNED BY UNITED"}],
        "states": [{"name": "S1"}]})
    pl = L.layout(spec, "S1")
    brick, word = pl["b"].shapes[0], pl["b"].words[0]
    assert word.px < L.TXT["brick"] and brick[0] < word.box[0] and word.box[2] < brick[2]  # shrunk, inside the brick
    box = pl["box"].shapes[0]
    assert all(box[0] < w.box[0] and w.box[2] < box[2] for w in pl["box"].words)  # the box's border is never crossed


def test_a_doc_draws_its_second_line_below_the_first():
    from studio.schemas.diagram import DiagramSpec
    spec = DiagramSpec.model_validate({"id": "d", "fit": False, "elements": [
        {"id": "doc", "kind": "token", "glyph": "doc", "x": 960, "y": 500, "text": "8,043", "sub": "OF 10,273"}],
        "states": [{"name": "S1"}]})
    words = {w.text: w.box for w in L.layout(spec, "S1")["doc"].words}
    assert words["OF 10,273"][1] >= words["8,043"][3] - 2  # the sub is drawn (it was dropped) and does not overlap
    assert "DOC_SUB_DY" in TSX and "DOC_Y + DOC_SUB_DY" in TSX


def test_a_counter_is_drawn_in_the_face_the_model_measures():
    # the model measures a counter's figure in display (the schema's 'caps' default means "not chosen")
    assert "const font = e.font && e.font !== 'caps' ? e.font : 'display';" in TSX

