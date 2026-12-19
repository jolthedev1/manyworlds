"""Where lines cross, what slams in, and what every camera holds (diagram_layout.crossing_issues, the stamp flight of
entrance_issues, the band check on shapes and on punch-ins, auto_focus, planner.inputs.actor_closeups), and the
solver that bends a line (or moves the light part it leaves from) until it crosses clear. Each rule is seeded with the
salad_back defect it was written for and checked against the clean drawings."""
from __future__ import annotations

import copy
import json
from pathlib import Path

from studio import diagram_story as S
from studio.planner.inputs import actor_closeups
from studio.schemas import diagram_layout as L
from studio.schemas.diagram import DiagramSpec

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ["examples/ep01_airline_bank/money_pipe_subset.diagram.json", "examples/ep02_aairpass/forever_scale.diagram.json"]


def spec(elements: list[dict], states: list[dict] | None = None, **kw) -> DiagramSpec:
    return DiagramSpec.model_validate({"id": "t", "fit": False, "elements": elements, "states": states or [{"name": "S1"}], **kw})


def of(s: DiagramSpec, kind: str) -> list[L.Issue]:
    return [i for i in L.layout_issues(s) if i.kind == kind]


def test_the_examples_cross_clear_land_clear_and_keep_out_of_the_bands():
    for path in EXAMPLES + ["fixtures/e2e/diagram.json"]:
        found = L.layout_issues(DiagramSpec.model_validate(json.loads((ROOT / path).read_text())))
        assert not [i.msg for i in found if i.kind in ("cross", "enter", "band", "line")], path


# ---- two names stepped by less than a cap height still read as one line

def test_names_stepped_by_less_than_a_cap_height_read_as_one_line():
    def pair(dy: float) -> DiagramSpec:  # salad_back S6/S7: 'RESCUE FUND' beside 'EXCHANGE', a little higher
        return spec([{"id": "fund", "kind": "token", "glyph": "doc", "x": 900, "y": 400, "text": "RESCUE FUND"},
                     {"id": "exchange", "kind": "token", "glyph": "seal", "x": 1150, "y": 400 + dy, "label": "EXCHANGE"}])
    near = of(pair(-60), "line")  # the names' boxes 18px apart in height, less than a cap height
    assert near and "read as one line" in near[0].msg and "apart in height" in near[0].msg
    assert not of(pair(60), "line")  # a full cap height and more between them: two lines


# ---- lines may cross, but clear of arrowheads, stamps and words

ROW = {"id": "row", "kind": "flow", "style": "pipe", "from": [400, 540], "to": [1500, 540], "via": [950, 540]}


def _down(x: float, y0: float = 200, y1: float = 700) -> dict:
    return {"id": "v", "kind": "flow", "style": "pipe", "from": [x, y0], "to": [x, y1], "via": [x, (y0 + y1) / 2]}


def test_a_crossing_on_an_arrowhead_is_caught_and_a_clear_one_is_not():
    on_head = of(spec([ROW, _down(950)]), "cross")  # salad_back S6: the fund's pipe crossed the row on its chevron
    assert [(i.a, i.b) for i in on_head] == [("v", "row")] and "arrowhead" in on_head[0].msg
    assert not of(spec([ROW, _down(600)]), "cross")


def test_a_crossing_beside_a_stamp_or_a_word_is_caught():
    stamp = {"id": "st", "kind": "stamp", "style": "rect", "x": 760, "y": 520, "size": 0.8, "text": "SUSPENDED"}
    assert any("stamp of st" in i.msg for i in of(spec([ROW, _down(700), stamp]), "cross"))  # salad_back S7
    word = {"id": "lab", "kind": "label", "x": 770, "y": 585, "text": "LOAN"}
    assert any("'LOAN'" in i.msg for i in of(spec([ROW, _down(700), word]), "cross"))


def test_a_line_that_arrives_on_another_is_caught_and_a_branch_is_not():
    arrive = of(spec([ROW, _down(700, 200, 540)]), "cross")
    assert [(i.a, i.b) for i in arrive] == [("v", "row")] and "arrives on" in arrive[0].msg
    assert not of(spec([ROW, _down(700, 540, 200)]), "cross")  # ep01: the sweep leaves from the flow it splits


# ---- a stamp in flight

def _slam(label_x: float) -> DiagramSpec:
    return spec([{"id": "daily", "kind": "stamp", "style": "rect", "x": 960, "y": 540, "size": 0.7, "text": "DAILY",
                  "enter": "S2"},
                 {"id": "chase", "kind": "label", "x": label_x, "y": 540, "text": "CHASE"}],
                [{"name": "S1"}, {"name": "S2", "set": {"daily": {"at": 0.2, "dur": 1.0}}}])


def test_a_stamp_that_runs_over_a_word_as_it_slams_in_is_caught():
    # clear of the stamp at rest (no collision), under its plate at 1.5x its size on the way in
    assert not of(_slam(1140), "collide")
    hit = [i for i in of(_slam(1140), "enter") if "slams in" in i.msg]
    assert hit and hit[0].a == "daily" and "'CHASE'" in hit[0].msg
    assert not [i for i in of(_slam(1180), "enter") if "slams in" in i.msg]


# ---- every camera keeps the drawing whole and out of the caption band

def test_an_icon_under_the_captions_is_caught_not_only_its_words():
    s = spec([{"id": "cust", "kind": "token", "glyph": "seat", "x": 960, "y": 930, "size": 1.2},
              {"id": "a", "kind": "token", "glyph": "brick", "x": 500, "y": 400, "label": "A"}])
    assert any(i.a == "cust" and "under the captions" in i.msg for i in of(s, "band"))  # salad_back u022/u137


def _row_of_three(**foci) -> DiagramSpec:
    return spec([{"id": "haupt", "kind": "token", "glyph": "brick", "x": 700, "y": 400, "label": "HAUPT"},
                 {"id": "exchange", "kind": "token", "glyph": "seal", "x": 1100, "y": 220, "label": "EXCHANGE"},
                 {"id": "cust", "kind": "token", "glyph": "seat", "x": 700, "y": 640, "label": "CUSTOMERS"}],
                foci=foci)


def test_a_punch_in_that_cuts_the_drawing_is_caught_and_auto_focus_widens_until_it_does_not():
    tight = L.fit_box((560, 330, 840, 470), (0, L.DRAW[1], 1920, L.DRAW[3]), (0.5, 2.6))  # salad_back u013/u020
    placed = L.layout(_row_of_three(), "S1")
    assert L.camera_intruders(placed, tight)
    bad = of(_row_of_three(haupt=tight), "band")
    assert bad and bad[0].b == "haupt" and "punch-in" in bad[0].msg
    wide = L.auto_focus(placed, ["haupt"])
    assert not L.camera_intruders(placed, wide)
    assert not of(_row_of_three(haupt=wide), "band")


def test_a_close_up_is_kept_only_where_its_camera_holds_the_drawing():
    raw = json.loads((ROOT / EXAMPLES[1]).read_text())
    out, close, _ = actor_closeups(raw)
    model = DiagramSpec.model_validate(out)
    assert close
    for eid, by_state in close.items():
        for st, fn in by_state.items():
            assert not L.camera_intruders(L.layout(model, st), out["foci"][fn]), (eid, st)


# ---- the solver bends a line, or moves the light part it leaves from, until it crosses clear

def test_bend_clears_a_crossing_on_an_arrowhead():
    raw = spec([ROW, _down(950)]).model_dump(by_alias=True, exclude_none=True)
    fl = next(e for e in raw["elements"] if e["id"] == "v")
    S._bend(raw, fl, 1.0, {})
    assert not of(DiagramSpec.model_validate(raw), "cross")


def test_bend_moves_a_light_source_part_when_no_bend_is_clear():
    raw = spec([{"id": "a", "kind": "token", "glyph": "brick", "x": 400, "y": 540, "label": "A"},
                {"id": "b", "kind": "token", "glyph": "brick", "x": 1500, "y": 540, "label": "B"},
                {"id": "row", "kind": "flow", "style": "pipe", "from": "a", "to": "b", "via": [950, 540]},
                {"id": "fund", "kind": "token", "glyph": "doc", "x": 950, "y": 200, "text": "FUND"},
                {"id": "c", "kind": "token", "glyph": "seat", "x": 950, "y": 860, "label": "C"},
                {"id": "v", "kind": "flow", "style": "pipe", "from": [950, 290], "to": [950, 820], "via": [950, 555]}]
               ).model_dump(by_alias=True, exclude_none=True)
    fl = next(e for e in raw["elements"] if e["id"] == "v")
    tethers = {"v": [["from", "fund", [950.0, 200.0], "S1"], ["to", "c", [950.0, 860.0], "S1"]]}
    before = len([i for i in L.layout_issues(DiagramSpec.model_validate(raw)) if "v" in (i.a, i.b) and i.kind != "small"])
    keep = copy.deepcopy(raw)
    S._bend(raw, fl, 1.0, tethers, rigid={"fund": 1, "c": 10, "a": 10, "b": 10})
    after = len([i for i in L.layout_issues(DiagramSpec.model_validate(raw)) if "v" in (i.a, i.b) and i.kind != "small"])
    assert before and after < before
    assert raw != keep


# ---- in any camera, a name comes with its icon and a line with one of its ends

def _orphans() -> DiagramSpec:
    return spec([{"id": "haupt", "kind": "token", "glyph": "brick", "x": 700, "y": 400, "label": "HAUPT"},
                 {"id": "cust", "kind": "token", "glyph": "seat", "x": 700, "y": 640, "label": "CUSTOMERS"},
                 {"id": "fund", "kind": "token", "glyph": "doc", "x": 1300, "y": 200, "text": "FUND"},
                 {"id": "far", "kind": "token", "glyph": "brick", "x": 1300, "y": 900, "label": "FAR"},
                 {"id": "fl", "kind": "flow", "style": "pipe", "from": "fund", "to": "far", "via": [900, 560]}])


def test_a_name_in_frame_without_its_icon_is_caught():
    # salad_back el_customers_s3 / el_bayonne_s3: the brick (the Allied box) out of the top, 'HAUPT' ('ALLIED') left
    # over the seat (the tank), which then read as one two-line name
    placed = L.layout(_orphans(), "S1")
    hb, cb = placed["haupt"].words[0].box, placed["cust"].box
    f = L.fit_box((min(hb[0], cb[0]) - 20, hb[1] - 10, max(hb[2], cb[2]) + 20, cb[3] + 20), (0, L.DRAW[1], 1920, L.DRAW[3]), (0.5, 3))
    assert L._orphaned(placed["haupt"], f) and not L._orphaned(placed["cust"], f)
    assert "haupt" in L.camera_intruders(placed, f)
    bad = [i for i in L.layout_issues(spec(_orphans().model_dump(by_alias=True, exclude_none=True)["elements"], foci={"cust": f}))
           if i.kind == "band" and i.b == "cust"]
    assert bad and "a name without its icon" in bad[0].msg
    wide = L.auto_focus(placed, ["cust"])  # widens to take the brick in with its name
    assert not L.camera_intruders(placed, wide)


def test_a_line_fragment_with_no_end_in_frame_is_caught():
    placed = L.layout(_orphans(), "S1")
    mid = [1000.0, 520.0, 3.0]  # the fund's pipe crosses this close-up from edge to edge
    assert L._orphaned(placed["fl"], mid)
    assert not L._orphaned(placed["fl"], [960.0, 540.0, 1.0])
