"""What keeps the spine diagram's words readable while it moves (ep02 review, u041-u103): a hung load's string never
runs over another part's words, the dial's needle runs under its words, a dial between two stated figures never shows
a third, and a word dimmed by a spotlight keeps 4.5:1 against the ground."""
from __future__ import annotations

import json
import re
from pathlib import Path

from studio.schemas import diagram_layout as L
from studio.schemas.diagram import DiagramSpec
from studio.schemas.stage import STAGE_ACCENT, STAGE_BASE, STAGE_SECONDARY, contrast

ROOT = Path(__file__).resolve().parent.parent
TSX = (ROOT / "renderer/src/kit/stage/SpineDiagram.tsx").read_text()
FOREVER = json.loads((ROOT / "examples/ep02_aairpass/forever_scale.diagram.json").read_text())


def two_plates(**second) -> DiagramSpec:
    els = [{"id": "scale", "kind": "beam", "x": 960, "y": 300, "length": 470, "hang": 300, "chain": 150, "pan_width": 175},
           {"id": "upper", "kind": "token", "glyph": "plate", "on": "scale:right", "dx": 40, "dy": 120, "size": 1.2,
            "text": "ROTHSTEIN · 30M+ MI", "swing": True},
           {"id": "lower", "kind": "token", "glyph": "plate", "on": "scale:right", "dx": 40, "dy": 195, "size": 1.2,
            "text": "VROOM · 38M MI", "swing": True, **second}]
    return DiagramSpec.model_validate({"id": "t", "fit": False, "elements": els, "states": [{"name": "S1"}]})


def crossings(s: DiagramSpec) -> list[tuple[str, str]]:
    return [(i.a, i.b) for i in L.layout_issues(s) if i.kind == "collide"]


def test_a_load_hung_below_another_hangs_from_it(monkeypatch):
    # forever_scale S3: VROOM's string ran from the pan straight through ROTHSTEIN's plate
    s = two_plates()
    assert L.hang_from(s, s.element("lower"), lambda i: True).id == "upper"
    assert not crossings(s)
    # seeded: the string from the pan anchor, as it was drawn, is caught over the upper plate's words
    monkeypatch.setattr(L, "hang_from", lambda spec, e, shown: None)
    assert ("upper", "lower") in crossings(s)


def test_the_hung_string_is_a_line_the_word_checks_see():
    placed = L.layout(two_plates(), "S1")
    (pts, _), = placed["lower"].lines
    assert placed["lower"].host == "upper"
    # it starts at the upper plate's foot, not on the pan above it
    assert abs(pts[0][1] - placed["upper"].shapes[0][3]) < 4 and pts[0][1] > placed["scale"].lines[0][0][0][1] + 300


def test_a_tag_hung_from_a_dial_hangs_from_its_rim_not_its_figure():
    # rebuilt forever_scale S5: the tag's string ran from the dial's centre across "19%"
    els = [{"id": "dial", "kind": "gauge", "x": 960, "y": 600, "size": 1.2, "min": 0, "max": 20, "suffix": "%",
            "label": "PRIME", "value": 19},
           {"id": "tag", "kind": "token", "glyph": "tag", "on": "dial", "dx": 300, "dy": 200, "text": "$250K",
            "swing": True}]
    s = DiagramSpec.model_validate({"id": "t", "fit": False, "elements": els, "states": [{"name": "S1"}]})
    (pts, _), = L.layout(s, "S1")["tag"].lines
    x0, y0 = pts[0]
    assert abs(((x0 - 960) ** 2 + (y0 - 600) ** 2) ** 0.5 - 100 * 1.2) < 2
    assert not crossings(s)
    assert "from a dial, the string leaves its rim" in TSX


def test_the_worked_example_hangs_clean_in_every_state():
    s = DiagramSpec.model_validate(FOREVER)
    assert not L.layout_errors(s)


def test_dimmed_words_keep_their_contrast_floor():
    dim_ink = L._mix(STAGE_BASE, STAGE_SECONDARY, L.DIM_INK)
    for ink in (STAGE_SECONDARY, dim_ink, STAGE_ACCENT):
        assert contrast(ink, STAGE_BASE) >= L.WORD_CONTRAST, ink  # every word ink reads undimmed
        for d in (0.3, 0.6, 1.0):
            k = L.dim_word_factor(ink, STAGE_BASE, d)
            assert contrast(L.dim_word(ink, STAGE_BASE, d), STAGE_BASE) >= L.WORD_CONTRAST - 0.02, (ink, d)
            assert 1 - (1 - L.SPOT_DIM) * d <= k <= 1, (ink, d)  # lifted only as far as the floor needs
    # the art itself still goes down to SPOT_DIM: only the words are floored
    assert contrast(L._mix(STAGE_BASE, STAGE_SECONDARY, L.SPOT_DIM), STAGE_BASE) < L.WORD_CONTRAST
    # u103: "may change at any time" (a dim sub line, dimmed again) read 1.6:1
    assert contrast(L._mix(STAGE_BASE, L._mix(STAGE_BASE, STAGE_SECONDARY, 0.5), L.SPOT_DIM), STAGE_BASE) < 2


def test_the_renderer_mirrors_the_floor_and_dims_by_palette():
    num = lambda name: float(re.search(rf"const {name} = ([0-9.]+);", TSX).group(1))  # noqa: E731
    assert num("WORD_CONTRAST") == L.WORD_CONTRAST and num("SPOT_DIM") == L.SPOT_DIM and num("DIM_INK") == L.DIM_INK
    # every word is drawn through c.word (the floor); no raw ink fill on a <text>
    assert "fill={c.word(col)}" in TSX
    assert not re.search(r"<text[^>]*fill=\{ink\}", TSX)
    # dimming shades the palette instead of a see-through group (the stand rod showed through the dial and card)
    assert not re.search(r"opacity=\{[^}]*dimOf\(", TSX)
    assert "shaded(e)" in TSX


def test_the_dial_draws_its_needle_under_haloed_words_and_snaps_its_figure():
    g = TSX[TSX.index("const Gauge"):]
    g = g[:g.index("\nconst ", 10)]
    assert g.index("needle") < g.index("halo={c.C.base}")  # u041: the needle crossed "PRIME"
    # u054: 15% flashed between 6% and 19%: the figure shows the state's start value until the needle settles
    assert "c.ends(e.id, 'value')" in g and "settled" in g
    assert "hangFrom" in TSX
