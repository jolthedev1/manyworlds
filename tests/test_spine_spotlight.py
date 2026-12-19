"""A line that names one of the spine diagram's actors can go back to the diagram: a close-up where the drawing leaves
room for one (studio.planner.inputs.actor_closeups), else a spotlight (the actor takes the accent and flashes on its
word, named by a tag when it is drawn as a bare shape). Measured on a real back half: 68 of 99 type-card lines named
an actor, and the diagram had no close-ups at all. The episode is ep01 with the synthetic library."""
from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from studio.editorial.variety import classify, load_rules
from studio.planner.inputs import CLOSEUP_GAIN, actor_closeups, spine_model
from studio.planner.moves import SPOT_GAP_S, DiagramState, diagram_candidates
from studio.planner.units import make_units
from studio.schemas.diagram import DiagramSpec
from studio.schemas.diagram_layout import camera_of, compile_spec
from studio.schemas.graphics import validate_props
from tests.test_shot_planner import episode

ROOT = Path(__file__).resolve().parents[1]
PIPE = json.loads((ROOT / "examples/ep01_airline_bank/money_pipe_subset.diagram.json").read_text())
FOREVER = json.loads((ROOT / "examples/ep02_aairpass/forever_scale.diagram.json").read_text())
R = load_rules()


@pytest.mark.parametrize("raw", [PIPE, FOREVER], ids=["pipe", "forever"])
def test_closeups_really_zoom_and_belong_to_a_state(raw):
    spec, close, shown = actor_closeups(raw)
    # forever_scale's actors all sit on or by a scale: a close-up widened to its whole beam assembly gains too
    # little zoom, so they are spotlit instead; the money pipe's stations get close-ups
    assert close or raw is FOREVER, "an example spine with roomy actors gets close-ups"
    compiled = compile_spec(DiagramSpec.model_validate(spec))   # the extra foci are numbers: they pass through
    rest = {s.name: camera_of(compiled, s)[1][2] for s in compiled.states}
    for eid, by_state in close.items():
        for state, name in by_state.items():
            assert name.startswith(f"el_{eid}_") and name in compiled.foci
            assert compiled.foci[name][2] >= rest[state] * CLOSEUP_GAIN - 1e-6, (eid, state)
            assert state in shown[eid]                             # a close-up only where the actor is drawn
    assert raw.get("foci", {}).items() <= spec["foci"].items()     # the spec's own foci are kept as written


def test_a_spec_the_renderer_rejects_gets_no_closeups():
    bad = {**PIPE, "elements": PIPE["elements"] + [PIPE["elements"][0]]}   # a duplicate id
    assert actor_closeups(bad) == (bad, {}, {})


def _setup(tmp_path, raw, *, drop_foci=True):
    """ep01's units with a spine model of `raw`; close-ups dropped (as in a dense drawing), so a named actor can only
    be spotlit."""
    inp = episode(tmp_path)
    dm = spine_model(raw)
    if drop_foci:
        dm.elements = {k: replace(e, foci={}) for k, e in dm.elements.items()}
    inp.diagram = dm
    units = make_units(inp)
    u = units[20]
    u.intent.mechanism = None
    return inp, units, u, dm


def _unlabelled_actor(dm, state):
    return next(e.id for e in dm.elements.values() if e.spot and state in e.shown_in and
                not any(x.get(k) for x in dm.spec["elements"] if x["id"] == e.id for k in ("label", "text")))


def _taggable_actor(dm, state, words="LENDERS"):
    """An unlabelled actor whose name tag has room on the state's resting camera (spotlight_tag_fits)."""
    from studio.schemas.diagram_layout import spotlight_tag_fits
    return next(e.id for e in dm.elements.values() if e.spot and state in e.shown_in and
                not any(x.get(k) for x in dm.spec["elements"] if x["id"] == e.id for k in ("label", "text")) and
                spotlight_tag_fits(dm.spec, state, e.id, words))


def test_a_named_actor_with_no_room_for_a_closeup_is_spotlit_and_tagged(tmp_path):
    inp, units, u, dm = _setup(tmp_path, PIPE)
    state = dm.states[-1].id
    eid = _taggable_actor(dm, state)
    u.intent.mentions = [(eid, u.t0 + 0.4, "lenders")]
    d = DiagramState(shown=state, story=state, focus="all", last_t=u.t0 - 30)
    [c] = diagram_candidates(inp, units, u, d, R)
    p = c.props
    assert p["light"] == [eid] and p["accent"] == eid and p["tags"] == {eid: "LENDERS"}
    assert p["state"] == p["from_state"] == state
    assert ("reveal", "0", u.t0 + 0.4) in c.syncs                 # it flashes on its word
    assert classify({"graphic": {"component": "spine_diagram", "props": p}})[0] == "diagram_punch"  # film cap counts it
    validate_props("spine_diagram", p)                             # the renderer's contract accepts it


def test_a_spotlight_never_follows_a_diagram_shot_closely_nor_repeats_its_actor(tmp_path):
    inp, units, u, dm = _setup(tmp_path, PIPE)
    state = dm.states[-1].id
    eid = _unlabelled_actor(dm, state)
    u.intent.mentions = [(eid, u.t0 + 0.4, "lenders")]
    # inside SPOT_GAP_S it is offered only low (a line naming an actor is never left to a weak type card), and
    # never on the actor the last diagram shot lit
    soon = diagram_candidates(inp, units, u, DiagramState(shown=state, story=state, focus="all",
                                                          last_t=u.t0 - SPOT_GAP_S / 2), R)
    assert all(c.relevance <= 0.1 for c in soon)
    assert not diagram_candidates(inp, units, u, DiagramState(shown=state, story=state, focus="all",
                                                              last_t=u.t0 - SPOT_GAP_S / 2, lit=eid), R)
    again = diagram_candidates(inp, units, u, DiagramState(shown=state, story=state, focus="all",
                                                           last_t=u.t0 - 30, lit=eid), R)
    assert all(eid not in (c.props.get("light") or []) for c in again)


def test_a_spotlight_from_a_closeup_pulls_back_so_the_actor_is_in_frame(tmp_path):
    inp, units, u, dm = _setup(tmp_path, PIPE)
    state = dm.states[-1].id
    eid = _unlabelled_actor(dm, state)
    u.intent.mentions = [(eid, u.t0 + 0.4, "lenders")]
    [c] = diagram_candidates(inp, units, u, DiagramState(shown=state, story=state, focus="el_card_s1",
                                                         last_t=u.t0 - 30), R)
    assert c.props["from_focus"] == "el_card_s1" and c.props.get("focus", "all") != "el_card_s1"


def test_a_named_actor_with_room_gets_a_punch_in_to_its_own_closeup(tmp_path):
    inp, units, u, dm = _setup(tmp_path, PIPE, drop_foci=False)
    eid, state = next((e.id, s) for e in dm.elements.values() for s in e.foci)
    u.intent.mentions = [(eid, u.t0 + 0.4, eid)]
    [c] = diagram_candidates(inp, units, u, DiagramState(shown=state, story=state, focus="all", last_t=u.t0 - 30), R)
    assert c.props["focus"] == dm.elements[eid].foci[state] and c.props["from_focus"] == "all"
    assert c.props["focus"] in c.props["spec"]["foci"]             # the renderer gets the camera it names
    validate_props("spine_diagram", c.props)


def test_the_renderer_draws_the_tag_only_when_lit_and_only_for_a_bare_shape():
    src = (ROOT / "renderer/src/kit/stage/SpineDiagram.tsx").read_text()
    assert "tags?: Record<string, string>" in src
    assert "txt(id, 'label') || !tagSlot(byId[id]) || inTank(id) ? '' : props.tags?.[id]" in src  # its own name wins
    assert "o={c.lit(e.id)}" in src                                 # appears as the actor lights, not before
    # the slot the model measures (diagram_layout.tag_slot / TAG_PX) is the one the renderer draws in
    from studio.schemas import diagram_layout as L
    assert f"const TAG_PX = {L.TAG_PX:g};" in src
    assert "!(e.on ?? '').includes(':')" in src                    # never a pan's load: its slot is the pan's rim


def test_a_state_whose_change_went_to_a_picture_plays_it_on_the_next_diagram_shot(tmp_path):
    inp, units, u, dm = _setup(tmp_path, PIPE)
    s1, s2 = dm.states[-2].id, dm.states[-1].id
    eid = _unlabelled_actor(dm, s2)
    u.intent.mentions = [(eid, u.t0 + 0.4, "lenders")]
    [c] = diagram_candidates(inp, units, u, DiagramState(shown=s1, story=s2, focus="all", last_t=u.t0 - 30), R)
    assert (c.props["from_state"], c.props["state"]) == (s1, s2)      # not a cut to the new drawing cold
    validate_props("spine_diagram", c.props)


def test_a_spotlight_asks_for_a_name_tag_only_where_it_has_room(tmp_path):
    """The planner checks studio.schemas.diagram_layout.spotlight_tag_fits before it writes props.tags: a tag with no
    room on the state's resting camera is dropped and the actor lights untagged (PIPE S4: the plane's tag would
    collide; the valuables' fits)."""
    from studio.schemas.diagram_layout import spotlight_tag_fits
    inp, units, u, dm = _setup(tmp_path, PIPE)
    state = dm.states[-1].id
    cramped = _unlabelled_actor(dm, state)
    assert not spotlight_tag_fits(dm.spec, state, cramped, "LENDERS")
    u.intent.mentions = [(cramped, u.t0 + 0.4, "lenders")]
    d = DiagramState(shown=state, story=state, focus="all", last_t=u.t0 - 30)
    [c] = diagram_candidates(inp, units, u, d, R)
    assert "tags" not in c.props and c.props["light"] == [cramped]     # still lit, just not named
    validate_props("spine_diagram", c.props)
