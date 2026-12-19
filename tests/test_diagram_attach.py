"""What belongs together on the spine diagram stays together (diagram_layout.attachment_issues, the port rule of the
`through` check, the house label face): a stamp stays on its host, two actors' names never read as one line, a line
meets an icon at its edge, never across its glyph, and every name is set in the label face, tall enough to read.
Each rule is seeded with the salad_back defect it was written for and checked against the clean drawings."""
from __future__ import annotations

import json
import re
from pathlib import Path

from studio.diagram_story import DiagramStory, normalize
from studio.schemas import diagram_layout as L
from studio.schemas.diagram import DiagramSpec

ROOT = Path(__file__).resolve().parent.parent
TSX = (ROOT / "renderer/src/kit/stage/SpineDiagram.tsx").read_text()
EXAMPLES = ["examples/ep01_airline_bank/money_pipe_subset.diagram.json", "examples/ep02_aairpass/forever_scale.diagram.json"]


def spec(elements: list[dict], states: list[dict] | None = None, **kw) -> DiagramSpec:
    return DiagramSpec.model_validate({"id": "t", "fit": False, "elements": elements, "states": states or [{"name": "S1"}], **kw})


def kinds(s: DiagramSpec) -> dict[str, list[L.Issue]]:
    out: dict[str, list[L.Issue]] = {}
    for i in L.layout_issues(s):
        out.setdefault(i.kind, []).append(i)
    return out


def test_the_examples_keep_stamps_names_and_lines_in_place():
    for path in EXAMPLES:
        found = kinds(DiagramSpec.model_validate(json.loads((ROOT / path).read_text())))
        assert not {k: v for k, v in found.items() if k in ("host", "line", "through", "small")}, path


# ---- a stamp stays on its host

def _stamped(move_to: tuple[float, float] | None) -> DiagramSpec:
    states = [{"name": "S1"}, {"name": "S2"}]
    if move_to:
        states[1]["set"] = {"st": {"x": move_to[0], "y": move_to[1]}}
    return spec([{"id": "haupt", "kind": "token", "glyph": "brick", "x": 700, "y": 560, "label": "HAUPT"},
                 {"id": "banks", "kind": "token", "glyph": "brick", "x": 1300, "y": 560, "label": "BANKS"},
                 {"id": "st", "kind": "stamp", "style": "rect", "x": 700, "y": 500, "size": 0.8, "text": "SUSPENDED"}], states)


def test_a_stamp_lifted_off_its_host_is_caught():
    found = kinds(_stamped((1000, 300)))  # salad_back S7: SUSPENDED floated off the Haupt brick
    assert [(i.state, i.a, i.b) for i in found.get("host", [])] == [("S2", "st", "haupt")]
    assert not kinds(_stamped(None)).get("host")


def test_a_story_move_never_lifts_a_stamp_off_its_host():
    story = DiagramStory.model_validate({
        "id": "s", "title": "t", "short_title": "t",
        "parts": [{"id": "haupt", "kind": "token", "glyph": "brick", "place": "row", "label": "HAUPT"},
                  {"id": "fund", "kind": "token", "glyph": "doc", "place": "top_right", "text": "FUND"},
                  {"id": "st", "kind": "stamp", "style": "rect", "place": "on", "of": "haupt", "text": "SUSPENDED"}],
        "states": [{"name": "S1", "what": "a", "about": "st"}, {"name": "S2", "what": "b", "about": "st", "moves": {"st": {"place": "left_of", "of": "fund"}}}]})
    assert not normalize(story).states[1].moves


def test_a_covered_part_keeps_its_name_below_the_stamp():
    s = spec([{"id": "haupt", "kind": "token", "glyph": "brick", "x": 900, "y": 560, "text": "HAUPT & CO", "label": "HAUPT"},
              {"id": "st", "kind": "stamp", "style": "rect", "on": "haupt", "dy": -60, "size": 0.8, "text": "SUSPENDED",
               "covers": ["haupt"]}])
    words = [w.text for w in L.layout(s, "S1")["haupt"].words]
    assert words == ["HAUPT"]  # the brick's own figure is under the stamp; its name below is not
    assert "named && k === 'label' ? txt(id, k) : ''" in TSX


# ---- two actors' names never read as one line

def _pair(gap_x: float) -> DiagramSpec:
    return spec([{"id": "haupt", "kind": "token", "glyph": "brick", "x": 700, "y": 520, "label": "HAUPT"},
                 {"id": "exchange", "kind": "token", "glyph": "seal", "x": 700 + gap_x, "y": 520, "label": "EXCHANGE"}])


def test_two_names_on_one_baseline_must_keep_apart():
    near = kinds(_pair(230)).get("line", [])  # salad_back S1: 'HAUPT EXCHANGE', two cap heights apart
    assert near and "read as one line" in near[0].msg
    assert not kinds(_pair(700)).get("line")


# ---- a line meets an icon at its edge

def test_a_line_into_a_line_drawn_icon_is_caught_and_a_port_is_not():
    parts = [{"id": "fund", "kind": "token", "glyph": "doc", "x": 1300, "y": 300, "text": "FUND"},
             {"id": "cust", "kind": "token", "glyph": "seat", "x": 800, "y": 700, "size": 1.5, "label": "CUSTOMERS"}]
    into = spec(parts + [{"id": "fl", "kind": "flow", "from": [1300, 380], "to": [800, 660], "via": [1100, 500]}])
    assert [i.a for i in kinds(into).get("through", [])] == ["cust"]  # salad_back S6: ran into the seat, across it
    to_port = spec(parts + [{"id": "fl", "kind": "flow", "from": "fund", "to": "cust", "via": [1100, 500]}])
    assert not kinds(to_port).get("through")


def test_a_line_that_starts_in_the_middle_of_an_icon_it_does_not_reach_is_caught():
    s = spec([{"id": "banks", "kind": "token", "glyph": "brick", "x": 1300, "y": 560, "label": "BANKS"},
              {"id": "cust", "kind": "token", "glyph": "seat", "x": 700, "y": 760, "label": "CUSTOMERS"},
              {"id": "fl", "kind": "flow", "from": [1250, 520], "to": [760, 720], "via": [1000, 300]}])
    assert [i.a for i in kinds(s).get("through", [])][:1] == ["banks"]


def test_a_port_is_on_the_outline_facing_the_bend_and_below_a_docs_name():
    x, y = L.port_pt("seat", 1.0, (0.0, 0.0), (500.0, -38.0))
    assert x >= 30 + L.PORT_M and abs(y + 38) < 1  # the seat's right side, a margin out
    x, y = L.port_pt("doc", 1.0, (0.0, 0.0), (0.0, 900.0), lines=1)
    assert y >= L.DOC_Y + 8 + L.PORT_M and x == 0  # straight down, under its name
    assert f"export const PORT_M = {L.PORT_M:g};" in TSX
    for g, box in L.PORT_BOX.items():
        assert re.search(rf"\b{g}: \[{box[0]}, {box[1]}, {box[2]}, {box[3]}\]", TSX), g


# ---- the house label face, tall enough to read

def test_a_docs_name_is_set_in_the_label_face():
    s = spec([{"id": "fund", "kind": "token", "glyph": "doc", "x": 960, "y": 400, "text": "Rescue fund", "sub": "of 10,273"}])
    assert {w.font for w in L.layout(s, "S1")["fund"].words} == {"caps"}
    assert "fontFamily={C.font} fontWeight={700} letterSpacing=\"0.12em\" fontSize={TXT.doc}" in TSX
    assert L.TXT["doc"] >= L.TXT["token_label"]


def test_every_word_has_letters_tall_enough_to_read():
    assert L.text_height("CUSTOMERS", 32, "caps") >= L.MIN_TEXT_H
    assert L.min_text_px("for life", "serif") > L.MIN_TEXT_PX  # lower case is read at its x-height
    s = spec([{"id": "card", "kind": "token", "glyph": "card", "x": 960, "y": 500, "size": 1.0, "text": "PASS", "sub": "for life"}])
    assert any("letters 22px tall" in i.msg for i in kinds(s).get("small", []))


# ---- the planner's spotlight asks before it prints a name

def test_a_spotlight_tag_is_printed_only_where_it_fits():
    ep01 = json.loads((ROOT / EXAMPLES[0]).read_text())
    assert L.spotlight_tag_fits(ep01, "S3", "valuables", "valuables")
    crowded = json.loads(json.dumps(ep01))
    s3 = next(st for st in crowded["states"] if st["name"] == "S3")
    s3["set"]["valuables"]["x"] = 655  # where it stood: the slot under it touched the Cayman box
    assert not L.spotlight_tag_fits(crowded, "S3", "valuables", "valuables")
    assert not L.spotlight_tag_fits(ep01, "S3", "chase", "chase")  # it has its own name: nothing is printed
