"""The shape rules of the spine diagram's layout check: each seeds the defect it exists for (found in the salad_back
film and the two worked examples) and checks it fails `layout_errors`, while the clean drawings pass."""
from __future__ import annotations

import json
from pathlib import Path

from studio.diagram_story import DiagramStory, unnamed_actors
from studio.schemas import diagram_layout as L
from studio.schemas.diagram import DiagramSpec, check_spec

ROOT = Path(__file__).resolve().parent.parent
TSX = (ROOT / "renderer/src/kit/stage/SpineDiagram.tsx").read_text()
EXAMPLES = ["examples/ep01_airline_bank/money_pipe_subset.diagram.json", "examples/ep02_aairpass/forever_scale.diagram.json"]


def spec(elements: list[dict], states: list[dict] | None = None, **kw) -> DiagramSpec:
    return DiagramSpec.model_validate({"id": "t", "fit": False, "elements": elements, "states": states or [{"name": "S1"}], **kw})


def kinds(s: DiagramSpec) -> set[tuple[str, str, str]]:
    return {(i.kind, i.a, i.b) for i in L.layout_issues(s)}


def test_the_examples_pass_every_shape_rule():
    for p in EXAMPLES:
        s = DiagramSpec.model_validate(json.loads((ROOT / p).read_text()))
        assert not [i for i in L.layout_issues(s) if i.kind in ("overlap", "through", "lost", "cut", "band")], p


def test_two_solid_parts_on_top_of_each_other_are_flagged():
    # salad_back S7: the rescue fund's doc parked on the Haupt brick
    els = [{"id": "haupt", "kind": "token", "glyph": "brick", "x": 900, "y": 600, "text": "HAUPT"},
           {"id": "fund", "kind": "token", "glyph": "doc", "x": 980, "y": 590}]
    assert ("overlap", "haupt", "fund") in kinds(spec(els)) or ("overlap", "fund", "haupt") in kinds(spec(els))
    els[1]["x"] = 1300  # apart: fine
    assert not [k for k in kinds(spec(els)) if k[0] == "overlap"]
    # an overlay meant to lie on it is not an overlap
    els[1].update(x=980, covers=["haupt"])
    assert not [k for k in kinds(spec(els)) if k[0] == "overlap"]


def test_a_flow_through_a_part_it_does_not_connect_is_flagged():
    # salad_back S3: the cash pipe to Allied drawn straight through the Amex receipts
    els = [{"id": "cash", "kind": "flow", "style": "pipe", "from": [400, 600], "to": [1500, 600], "via": [950, 600]},
           {"id": "paper", "kind": "token", "glyph": "doc", "x": 950, "y": 640}]
    assert ("through", "paper", "cash") in kinds(spec(els))
    els[1]["y"] = 400  # above the pipe: fine
    assert not [k for k in kinds(spec(els)) if k[0] == "through"]
    # a pipe that ends in a part connects to it
    els[0]["to"] = [950, 400]
    assert not [k for k in kinds(spec(els)) if k[0] == "through"]


def test_a_part_on_stage_but_out_of_the_wide_view_is_lost():
    # the solver once "fixed" a crowded corner by pushing the rescue fund to y = -800, and the fit dropped it
    els = [{"id": "a", "kind": "token", "glyph": "brick", "x": 700, "y": 600, "text": "A"},
           {"id": "b", "kind": "token", "glyph": "brick", "x": 1200, "y": 600, "text": "B"},
           {"id": "far", "kind": "token", "glyph": "doc", "x": 960, "y": -2600}]
    s = DiagramSpec.model_validate({"id": "t", "fit": True, "elements": els, "states": [{"name": "S1"}],
                                    "subject": ["a", "b"], "foci": {"all": [960, 540, 1.0]}})
    assert ("lost", "far", "") in kinds(s)


def test_a_shape_the_frame_grazes_is_flagged_and_a_deliberate_crop_is_not():
    # money_pipe S3: the plane's nose 26 px off the top of a close-up
    els = [{"id": "plane", "kind": "token", "glyph": "plane", "x": 960, "y": 40},
           {"id": "box", "kind": "token", "glyph": "box", "x": 960, "y": 600, "text": "CAYMAN CO."}]
    assert ("cut", "plane", "") in kinds(spec(els, foci={"all": [960, 540, 1.0]}))
    els[0]["crop_ok"] = True
    assert ("cut", "plane", "") not in kinds(spec(els, foci={"all": [960, 540, 1.0]}))


def test_words_under_the_captions_or_on_the_chapter_tag_are_flagged():
    # salad_back u076: the caption band over the tank's BAYONNE label; u067: the "90%" crowding the chapter tag
    low = [{"id": "tank", "kind": "label", "x": 960, "y": 960, "text": "BAYONNE"}]
    assert ("band", "tank", "") in kinds(spec(low))
    high = [{"id": "share", "kind": "label", "x": 180, "y": 60, "text": "90%", "font": "display", "font_size": 80}]
    assert ("band", "share", "") in kinds(spec(high))
    ok = [{"id": "tank", "kind": "label", "x": 960, "y": 700, "text": "BAYONNE"}]
    assert not [k for k in kinds(spec(ok)) if k[0] == "band"]


def test_the_wide_view_keeps_the_drawing_above_the_captions():
    s = L.compile_spec(DiagramSpec.model_validate(json.loads((ROOT / EXAMPLES[1]).read_text())))
    for st in s.states:
        name, f = L.camera_of(s, st)
        if name.startswith("fit_"):
            box = L.to_screen(L.content_box(L.layout(s, st.name)), f)
            assert box[3] <= L.DRAW[3] + 6 and box[1] >= L.DRAW[1] - 6, (st.name, box)


def test_a_struck_figure_is_measured_where_it_is_left():
    # forever S6: the struck "$47K/YR" rises by its size and sat on the price tag, unseen by the checker
    els = [{"id": "interest", "kind": "counter", "x": 600, "y": 700, "text": "$47K/YR", "change": "strike"},
           {"id": "tag", "kind": "token", "glyph": "tag", "x": 600, "y": 640, "text": "$1M+"}]
    states = [{"name": "S1"}, {"name": "S2", "set": {"interest": {"text": "$15K/YR"}}}]
    s = spec(els, states)
    old = [w for w in L.layout(s, "S2")["interest"].words if w.role == "old"]
    assert old and old[0].text == "$47K/YR" and not [w for w in L.layout(s, "S1")["interest"].words if w.role == "old"]
    assert any(k[0] == "collide" and "interest" in k and "tag" in k for k in kinds(s))


def test_a_bare_actor_must_be_named():
    # salad_back: the banks, the exchange and the customers were bare bricks and seals
    story = {"id": "u", "parts": [
        {"id": "banks", "kind": "token", "glyph": "brick", "place": "row"},
        {"id": "fund", "kind": "token", "glyph": "doc", "place": "row", "label": "FUND"},
        {"id": "pay", "kind": "flow", "from": "banks", "to": "fund"}],
        "states": [{"name": "S1", "what": "Banks pay the fund.", "about": "banks"}]}
    assert [p for p, _ in unnamed_actors(DiagramStory.model_validate(story))] == ["banks"]
    story["parts"][0]["label"] = "BANKS"
    assert unnamed_actors(DiagramStory.model_validate(story)) == []
    # in a hand spec: a bare token at the end of a flow gets a note; a coin or a plane explains itself
    els = [{"id": "banks", "kind": "token", "glyph": "brick", "x": 500, "y": 600},
           {"id": "fund", "kind": "token", "glyph": "doc", "x": 1400, "y": 600, "label": "FUND"},
           {"id": "pay", "kind": "flow", "from": "banks", "to": "fund"}]
    assert any("banks" in n for n in check_spec(spec(els)))
    els[0]["glyph"] = "coin"
    assert not any("banks" in n and "label" in n for n in check_spec(spec(els)))


def test_the_hole_measure_finds_the_empty_corner():
    els = [{"id": "a", "kind": "token", "glyph": "brick", "x": 300, "y": 300, "text": "A"}]
    s = spec(els, foci={"all": [960, 540, 1.0]})
    assert L.hole_share(L.layout(s, "S1"), [960, 540, 1.0]) > 0.5  # one brick in a corner: most of the picture empty


def test_a_scene_with_no_from_state_never_opens_on_an_empty_frame():
    # salad_back u001 (0:00) opened on navy and built the whole drawing from nothing
    assert "const from = build ? openingTable(spec, k1, to) : tableOf(spec, k0);" in TSX
    assert "export const openingTable" in TSX


def test_an_untimed_exit_is_quick():
    # a half-faded figure left from the last sentence read as clutter (the ghost exits)
    assert "(leaving ? LEAVE_S : 0.5)" in TSX and "const LEAVE_S = 0.45;" in TSX and L.LEAVE_S == 0.45
    from studio import diagrams
    assert "0.45" in Path(diagrams.__file__).read_text()
