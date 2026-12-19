"""Round 8: a line inside a spine diagram's stretch that names nothing on screen lights one of the state's actors
again (a relight) instead of falling to a type card, once per actor per state, never stretching a run of diagram
shots past three, and never in place of a real picture the line still has."""
from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from studio.editorial.variety import load_rules
from studio.planner.moves import RELIGHT_RUN, Cand, DiagramState, _relight_actors

ROOT = Path(__file__).resolve().parents[1]


def _ep02(tmp_path):
    from studio.evals.freeze import synthetic_words
    from studio.planner.inputs import load_lab_episode
    lab = ROOT / "examples/ep02_aairpass/script_lab"
    (tmp_path / "words.json").write_text(json.dumps(synthetic_words((lab / "final.txt").read_text())))
    spec = json.loads((ROOT / "examples/ep02_aairpass/forever_scale.diagram.json").read_text())
    return load_lab_episode(lab, tmp_path, video_id="ep02", title="AAirpass", manifests=[], diagram=spec)


@pytest.fixture(scope="module")
def ep02(tmp_path_factory):
    from studio.planner.intent import extract
    from studio.planner.units import make_units
    inp = _ep02(tmp_path_factory.mktemp("ep02r8"))
    units = make_units(inp)
    extract(inp, units)
    return inp, units


def _quiet(ep02, story):
    """A unit whose line names nothing on `story`'s drawing (no actor, no bound noun) and fires no mechanism: inside
    the stretch its only diagram move is a relight."""
    from studio.planner.moves import diagram_candidates
    inp, units = ep02
    rest = inp.diagram.rest_focus.get(story, "all")
    for u in units:
        if u.intent.mechanism is None and u.t0 > 60:
            d = DiagramState(shown=story, story=story, focus=rest, last_t=u.t0 - 8.0, run=1)
            cs = diagram_candidates(inp, units, u, d, load_rules())
            if cs and all((c.asset or "").startswith("relight:") for c in cs):
                return u
    raise AssertionError("no quiet line")


def test_the_actors_to_relight_are_drawn_in_the_state_and_skip_the_last_lit_and_the_held_back(ep02):
    inp, _ = ep02
    dm = inp.diagram
    st = next(s for s in dm.states if s.id == "S8")
    out = _relight_actors(dm, "S8", DiagramState(shown="S8", story="S8"))
    assert out and len(out) == len(set(out))
    assert out[0] == (st.accent if st.accent in out else st.adds[0])
    for e in out:
        el = dm.elements[e]
        assert el.spot and (not el.shown_in or "S8" in el.shown_in)
    after = _relight_actors(dm, "S8", DiagramState(shown="S8", story="S8", lit=out[0], hidden=(out[1],)))
    assert out[0] not in after and out[1] not in after


def test_a_quiet_line_in_the_stretch_offers_each_actor_once_on_the_resting_camera(ep02):
    from studio.planner.moves import diagram_candidates
    inp, units = ep02
    u = _quiet(ep02, "S8")
    d = DiagramState(shown="S8", story="S8", focus=inp.diagram.rest_focus.get("S8", "all"), last_t=u.t0 - 8.0, run=1)
    cs = [c for c in diagram_candidates(inp, units, u, d, load_rules()) if (c.asset or "").startswith("relight:")]
    assert cs, "a quiet line inside the stretch gets a relight, not only a type card"
    assert len({c.asset for c in cs}) == len(cs) and all(c.asset.startswith("relight:S8:") for c in cs)
    for c in cs:
        assert c.props["state"] == c.props["from_state"] == "S8"
        assert c.props["light"] == [c.props["accent"]] and "spec" in c.props
    assert max(c.relevance for c in cs) < 0.2   # under every move that shows the line's own thing


def test_a_relight_never_makes_a_run_of_diagram_shots_longer_than_two(ep02):
    from studio.planner.moves import diagram_candidates
    inp, units = ep02
    u = _quiet(ep02, "S8")
    d = DiagramState(shown="S8", story="S8", focus=inp.diagram.rest_focus.get("S8", "all"), last_t=u.t0 - 0.1,
                     run=RELIGHT_RUN)
    assert not [c for c in diagram_candidates(inp, units, u, d, load_rules()) if (c.asset or "").startswith("relight:")]
    d = replace(d, run=RELIGHT_RUN - 1)
    assert [c for c in diagram_candidates(inp, units, u, d, load_rules()) if (c.asset or "").startswith("relight:")]


def test_a_relight_never_stands_in_for_a_real_picture_the_line_still_has(monkeypatch):
    from studio.planner import search
    rep = Cand("", "", "graphic", "spine_diagram", {}, "relight:S8:latch", [], 0.12, "", stand_in=True)
    photo = Cand("", "", "real", "photo_print", {}, "photo:1", [], 0.6, "", real=True)
    monkeypatch.setattr(search, "diagram_candidates", lambda *a: [rep])
    u = SimpleNamespace(idx=0)
    me = SimpleNamespace(inp=None, units=[], R={}, static={0: [photo]})
    st = search.State(d=DiagramState())
    assert search.Planner._cands(me, st, u) == [photo]
    st = replace(st, used=frozenset({"photo:1"}))   # nor when the picture went to another line
    assert search.Planner._cands(me, st, u) == [photo]
    me.static = {0: []}                               # a line with no picture: the relight, once
    assert search.Planner._cands(me, search.State(d=DiagramState()), u) == [rep]
    assert search.Planner._cands(me, replace(st, used=frozenset({rep.asset})), u) == []


@pytest.fixture(scope="module")
def ep02_plan(tmp_path_factory):
    from studio.planner.plan import plan_shots
    inp = _ep02(tmp_path_factory.mktemp("ep02r8p"))
    return plan_shots(inp, beam=6, embed=False, say=lambda *a: None)[0]


def test_ep02_relights_cut_the_type_cards_without_monotone_diagram_runs(ep02_plan):
    shots = ep02_plan.shots
    cards = [s for s in shots if s.move == "text_card"]
    assert len(cards) / len(shots) < 0.25          # 37.5% before relights (round 7)
    run = best = 0
    for s in shots:
        run = run + 1 if s.component == "spine_diagram" else 0
        best = max(best, run)
    assert best <= 4
    relights = [s for s in shots if (s.asset or "").startswith("relight:")]
    assert relights and len(relights) == len({s.asset for s in relights})   # each actor once per state
