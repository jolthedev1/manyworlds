"""Round 13 of the spine sweep: an outlined face drawn empty (empty_plate) and the story that put a box's name under
it; a part's name half its size clear of another icon (EM_GAP); an icon hung under a word hangs from its letters,
not beside them; `stale` reports every hard rule a saved spec breaks; a drop never falls from above the frame; a
cut-in is judged inside CUTIN_LEAN_K of the kit's lean; shot_lean for the planner's held-back parts."""
from __future__ import annotations

import copy
import json
from pathlib import Path

from studio.diagram_story import DiagramStory, normalize
from studio.diagrams import stale_reasons
from studio.schemas import diagram_layout as L
from studio.schemas.diagram import DiagramSpec

ROOT = Path(__file__).resolve().parent.parent
FOREVER = json.loads((ROOT / "examples/ep02_aairpass/forever_scale.diagram.json").read_text())
SALAD = json.loads((ROOT / "fixtures/evals/diagram/salad_spot_pairs.json").read_text())


def _spec(elements, states=None) -> DiagramSpec:
    return L.compile_spec(DiagramSpec.model_validate({"id": "t", "fit": False, "elements": elements,
                                                      "states": states or [{"name": "S1"}]}))


def test_an_outlined_box_named_only_below_it_is_an_empty_plate():
    # salad S6: ALLIED, a 300px outlined box with its name under it and nothing inside
    bare = _spec([{"id": "a", "kind": "token", "glyph": "box", "x": 700, "y": 600, "label": "ALLIED"},
                  {"id": "b", "kind": "token", "glyph": "brick", "x": 1200, "y": 600, "label": "HAUPT"}])
    assert [(i.kind, i.a) for i in L.empty_plate_issues(bare)] == [("empty_plate", "a")]
    named = _spec([{"id": "a", "kind": "token", "glyph": "box", "x": 700, "y": 600, "text": "ALLIED"},
                   {"id": "b", "kind": "token", "glyph": "brick", "x": 1200, "y": 600, "label": "HAUPT"}])
    assert not L.empty_plate_issues(named)


def test_a_tank_is_empty_unless_it_fills_later():
    tank = {"id": "t", "kind": "container", "x": 700, "y": 800, "h": 300, "label": "TANK", "level": 0}
    other = {"id": "b", "kind": "token", "glyph": "brick", "x": 1200, "y": 600, "label": "HAUPT"}
    assert [i.a for i in L.empty_plate_issues(_spec([tank, other], [{"name": "S1"}, {"name": "S2"}]))] == ["t"]
    slot = _spec([tank, other], [{"name": "S1"}, {"name": "S2", "set": {"t": {"level": 0.6}}}])
    assert not L.empty_plate_issues(slot)  # a slot about to fill


def test_the_story_puts_a_box_name_on_its_face():
    story = DiagramStory.model_validate({"id": "s", "parts": [
        {"id": "allied", "kind": "token", "glyph": "box", "place": "row", "label": "ALLIED"},
        {"id": "haupt", "kind": "token", "glyph": "brick", "place": "row", "label": "HAUPT"}],
        "states": [{"name": "S1", "what": "two banks", "about": "allied"}]})
    parts = {p.id: p for p in normalize(story).parts}
    assert parts["allied"].text == "ALLIED" and parts["allied"].label is None
    assert parts["haupt"].label == "HAUPT" and not parts["haupt"].text  # a brick is no empty frame


def test_a_part_name_keeps_half_its_size_clear_of_another_icon():
    # the R of RECEIPTS against ALLIED's border: 14px clears MIN_GAP_PX but not half the name's size
    base = [{"id": "a", "kind": "token", "glyph": "box", "x": 600, "y": 600, "text": "ALLIED"},
            {"id": "d", "kind": "token", "glyph": "doc", "x": 900, "y": 560, "text": "RECEIPTS"}]
    spec = _spec(base)
    pl = L.layout(spec, "S1")
    w = next(w for w in pl["d"].words if w.text == "RECEIPTS")
    gap = w.box[0] - pl["a"].shapes[0][2]  # world = screen here (fit off, the camera at 1x)
    near = copy.deepcopy(base)
    near[1]["x"] = 900 + (14 - gap)  # its words 14px off the box's edge
    hits = [i for i in L.collision_issues(_spec(near)) if i.a == "d" and i.b == "a"]
    assert hits and w.px * L.EM_GAP > 14
    far = copy.deepcopy(base)
    far[1]["x"] = 900 + (L.ICON_GAP_PX + 4 - gap)
    assert not [i for i in L.collision_issues(_spec(far)) if i.a == "d" and i.b == "a"]


def test_a_lock_hung_under_a_word_hangs_from_its_letters_not_beside_them():
    # the story's lock_forever, slid 100px left of the infinity sign, under the bill
    word = {"id": "inf", "kind": "label", "x": 960, "y": 400, "text": "\u221e", "font": "serif", "font_size": 110}
    under = {"id": "lk", "kind": "token", "glyph": "lock", "on": "inf", "dx": 0, "dy": 60}
    aside = {**under, "dx": -110}
    assert not [i for i in L.adrift_issues(_spec([word, under])) if i.a == "lk"]
    hit = [i for i in L.adrift_issues(_spec([word, aside])) if i.a == "lk"]
    assert hit and hit[0].push[0] > 0


def test_stale_reports_every_hard_rule_a_saved_spec_breaks():
    # salad's run spec: RECEIPTS on ALLIED's edge and the S3 lean (u044) broke rules `stale` never looked at
    why = stale_reasons(SALAD["spec"])
    assert any("RECEIPTS" in w and "allied" in w for w in why)
    assert any("fit_s3" in w and "lopsided" in w for w in why)
    assert stale_reasons(FOREVER) == []


def test_a_drop_never_falls_from_above_the_frame():
    tsx = (ROOT / "renderer/src/kit/stage/SpineDiagram.tsx").read_text()
    assert f"const DROP_PX = {L.DROP_PX:g};" in tsx and f"const DROP_EDGE = {L.DROP_EDGE:g};" in tsx
    # round 14: the headroom also knows where the part lies across, to pass under the chapter tag
    assert "Math.min(DROP_PX, c.headroom(e.id, p.x + gb[0] * s, p.x + gb[2] * s, p.y - glyphH(e.glyph) * s))" in tsx
    assert "headroom: (id, x0, x1, y) =>" in tsx


def test_a_cut_in_is_judged_inside_the_kits_lean():
    assert 0 < L.CUTIN_LEAN_K < 1
    spec = L.compile_spec(DiagramSpec.model_validate(FOREVER))
    st = spec.states[6]
    f = L.camera_of(spec, st)[1]
    placed = L.layout(spec, st.name)
    dy = abs(L.ink_lean(placed, f)[1]["dy"])
    from studio.editorial import geometry_qc as G
    k = dy / G.BALANCE_OFF * 0.99
    assert L.ink_lean(placed, f, k=k)[0] == (dy > 0)


def test_holding_back_a_part_shows_in_the_shots_lean():
    # ep02 u090: S8 on its resting camera with the UPHELD stamp held back; the right third empties
    spec = L.compile_spec(DiagramSpec.model_validate(FOREVER))
    props = {"state": "S8", "from_state": "S8", "light": ["vbrick"]}
    shown = L.shot_lean(spec, props)[1]
    held = L.shot_lean(spec, {**props, "hide": ["upheld"]})[1]
    assert held["dx"] < shown["dx"] - 0.03 and held["margins"]["right"] > shown["margins"]["right"]
