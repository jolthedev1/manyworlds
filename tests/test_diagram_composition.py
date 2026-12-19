"""The spine diagram's composition and moment rules (diagram_layout): a wide view must hold the frame (no big hole,
no empty quarter, its weight near the centre), a spotlight's name needs room in its slot, a miniature's shapes hide
what is placed over them, and what enters must not land on what is still there. Each rule is seeded with the defect
it was written for (salad_back, the two worked examples) and checked against the clean drawings."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from studio.diagram_story import actor_name, build, normalize, unnamed_actors, DiagramStory
from studio.schemas import diagram_layout as L
from studio.schemas.diagram import DiagramSpec

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ["examples/ep01_airline_bank/money_pipe_subset.diagram.json", "examples/ep02_aairpass/forever_scale.diagram.json"]
FOREVER = json.loads((ROOT / EXAMPLES[1]).read_text())


def spec(elements: list[dict], states: list[dict] | None = None, **kw) -> DiagramSpec:
    return DiagramSpec.model_validate({"id": "t", "elements": elements, "states": states or [{"name": "S1"}], **kw})


def issues(s: DiagramSpec, kind: str) -> list[L.Issue]:
    return [i for i in L.layout_issues(s) if i.kind == kind]


@pytest.mark.parametrize("path", EXAMPLES)
def test_the_examples_hold_the_frame_in_every_wide_view(path):
    s = L.compile_spec(DiagramSpec.model_validate(json.loads((ROOT / path).read_text())))
    for st in s.states:
        name, f = L.camera_of(s, st)
        if name.startswith("fit_"):
            c = L.composition(L.layout(s, st.name), f)
            assert c.hole <= L.HOLE_DRAW_MAX and c.quad >= L.QUAD_MIN, (path, st.name, c)
            assert abs(c.cx) <= L.CENTRE_MAX[0] and abs(c.cy) <= L.CENTRE_MAX[1], (path, st.name, c)
    assert not [i for i in L.layout_issues(s) if i.kind in ("compose", "tag", "enter")]


def test_a_lone_part_in_one_corner_does_not_hold_the_frame():
    # salad_back S1 as filmed: Haupt's brick on the left, one seal far top right, the rest dark
    els = [{"id": "haupt", "kind": "token", "glyph": "brick", "x": 500, "y": 700, "size": 1.3, "label": "HAUPT"},
           {"id": "seal", "kind": "token", "glyph": "seal", "x": 1500, "y": 260, "label": "EXCHANGE"}]
    [c] = issues(spec(els), "compose")
    assert "empty" in c.msg and c.push[0] != 0          # it points at the hole (the solver moves a part into it)
    # the same two parts side by side, at one height: the fit fills the frame with them
    els[1].update(x=900, y=700)
    assert not issues(spec(els), "compose")


def test_the_camera_balances_the_drawing_inside_the_slack_of_the_fit():
    # a heavy left (a brick and its words) and one thin line to the right: the box is centred, the weight is not
    els = [{"id": "a", "kind": "token", "glyph": "brick", "x": 500, "y": 600, "size": 1.6, "text": "$8M", "label": "CAPITAL"},
           {"id": "b", "kind": "token", "glyph": "seat", "x": 760, "y": 600, "label": "CUSTOMERS"}]
    s = L.compile_spec(spec(els))
    name, f = L.camera_of(s, s.states[0])
    placed = L.layout(s, "S1")
    box = L.content_box(placed)
    plain = L.fit_box(box, L.DRAW)
    assert abs(L.composition(placed, f).cx) <= abs(L.composition(placed, plain).cx) + 1e-9
    sb = L.to_screen(box, f)
    assert sb[0] >= L.DRAW[0] - 1 and sb[2] <= L.DRAW[2] + 1 and sb[1] >= L.DRAW[1] - 1 and sb[3] <= L.DRAW[3] + 1


def test_a_bare_actor_needs_room_for_its_spotlight_name():
    # the name prints in the label slot (SpineDiagram.tsx tag): a counter just under the seat would be overprinted
    els = [{"id": "customers", "kind": "token", "glyph": "seat", "x": 960, "y": 500},
           {"id": "cap", "kind": "counter", "x": 960, "y": 610, "text": "$8M", "label": "CAPITAL"}]
    [t] = issues(spec(els), "tag")
    assert t.a == "customers" and t.b == "cap" and "CUSTOMERS" in t.msg
    els[1]["y"] = 760
    assert not issues(spec(els), "tag")
    # a named part has no tag; a pictogram needs none; a pan's load gets none (its slot is the pan's rim)
    els[1]["y"] = 610
    assert not issues(spec([dict(els[0], label="CUSTOMERS"), dict(els[1], y=700)]), "tag")
    assert not issues(spec([dict(els[0], glyph="coin"), els[1]]), "tag")
    beam = {"id": "scale", "kind": "beam", "x": 960, "y": 300}
    assert not issues(spec([beam, {"id": "s", "kind": "token", "glyph": "seat", "on": "scale:right"}]), "tag")
    # a tag is never drawn smaller than TAG_PX, however small its part
    placed = L.layout(spec([dict(els[0], size=0.4)]), "S1", probe_tags=True)
    assert [w.px for w in placed["customers"].words if w.role == "tag"] == [L.TAG_PX]


def test_a_miniatures_shapes_hide_what_is_placed_over_them():
    # forever_scale story S8: "VROOM · CUT 2008" drawn across the miniature's brick (its words drop, its shapes don't)
    els = [{"id": "g", "kind": "group", "x": 100, "y": 100, "scale": 0.36},
           {"id": "vb", "kind": "beam", "parent": "g", "x": 960, "y": 330},
           {"id": "vbrick", "kind": "token", "glyph": "brick", "parent": "g", "on": "vb:left", "text": "$356K", "weight": 1},
           {"id": "name", "kind": "label", "x": 350, "y": 260, "text": "VROOM · CUT 2008", "font_size": 36}]
    s = spec(els, fit=False)
    assert L.layout(s, "S1")["vbrick"].muted
    assert any(i.a == "name" and i.b in ("vb", "vbrick") for i in L.collision_issues(s))


def test_what_enters_must_not_land_on_what_is_still_there():
    # forever_scale S8 as written: the Vroom miniature arrived at 2.0 s over the AAirpass brick, which swung down only
    # when the main chain was cut at 4.4 s (clean at rest, so only a moment check sees it)
    raw = json.loads(json.dumps(FOREVER))
    s8 = next(s for s in raw["states"] if s["name"] == "S8")
    s8["set"].update({"vroom_g": {"at": 2.0}, "vroom_name": {"at": 2.0}, "vbeam": {"cut_right": 1, "at": 3.0, "dur": 1.0},
                      "scale": {"cut_right": 1, "at": 4.4, "dur": 1.1}, "loop": {"show": 0, "at": 4.4},
                      "stream": {"show": 0, "at": 4.6}, "infinity": {"show": 0, "at": 4.6}})
    found = {(i.a, i.b) for i in L.entrance_issues(DiagramSpec.model_validate(raw))}
    assert ("vbeam", "brick") in found and any(a == "vroom_name" for a, _ in found)
    assert not L.entrance_issues(DiagramSpec.model_validate(FOREVER))       # as fixed: the mini lands after the swing
    # the moment table: before a change starts the old value, after it the new one
    t = L.moment_table(DiagramSpec.model_validate(raw), "S8", 3.0)
    assert t["scale"]["cut_right"] == 0 and t["vbeam"]["cut_right"] == 0 and t["vroom_g"]["show"] == 1


def test_the_story_solver_retimes_an_entrance_that_lands_too_early():
    story = json.loads((ROOT / "examples/ep02_aairpass/forever_scale.story.json").read_text())
    from studio.diagrams import beat_figures
    beats = (ROOT / "examples/ep02_aairpass/script_lab/beats.md").read_text()
    spec_, problems = build(story, beat_figures(beats))
    assert problems == [], problems
    assert not L.entrance_issues(spec_)


def test_a_bare_actor_is_named_by_its_id_when_the_id_is_a_name():
    assert actor_name("banks") == "BANKS" and actor_name("rescue_fund") == "RESCUE FUND"
    assert actor_name("box2") is None and actor_name("a") is None
    st = DiagramStory.model_validate({"id": "t", "parts": [
        {"id": "haupt", "kind": "token", "glyph": "brick", "place": "row", "label": "HAUPT"},
        {"id": "banks", "kind": "token", "glyph": "brick", "place": "row"}],
        "states": [{"name": "S1", "what": "x", "about": "haupt"}]})
    assert unnamed_actors(st) and not unnamed_actors(normalize(st))
    assert next(p for p in normalize(st).parts if p.id == "banks").label == "BANKS"
