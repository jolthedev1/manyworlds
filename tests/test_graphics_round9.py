"""Round 9: a line that says a year and dates no event gets the year's page (and may bring it back once when a later
line goes back to that year); before the diagram's first state is fired, a line naming one of its actors previews
the scale with just that actor, and the state's own word brings the rest; one gate decides which actors a relight
or a preview may light."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from studio.editorial.variety import load_rules
from studio.planner.moves import DiagramState, diagram_candidates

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
    inp = _ep02(tmp_path_factory.mktemp("ep02r9"))
    units = make_units(inp)
    extract(inp, units)
    return inp, units


def _unit(units, text):
    return next(u for u in units if text in (u.display or u.text))


def test_a_line_saying_a_year_gets_the_years_page_unlabelled(ep02):
    from studio.planner.datecards import year_page_candidates
    inp, units = ep02
    u = _unit(units, "The pass was born in 1981")
    first, again = year_page_candidates(inp, units, u)
    assert first.component == "calendar" and first.props == {"mode": "year", "year": 1981}
    assert first.asset == "cal:1981" and first.stand_in and not first.texts
    assert first.syncs[0][0] == "land" and u.t0 <= first.syncs[0][2] < u.end
    # the same page again only as a reprise of the first showing (search._hard: shown, >= REPRISE_GAP_S before)
    assert again.reprise == "cal:1981" and again.asset != first.asset


def test_a_dated_event_or_a_months_year_is_not_a_bare_year_page(ep02):
    from studio.planner.datecards import year_page_candidates
    inp, units = ep02
    assert not year_page_candidates(inp, units, _unit(units, "He'd paid for it once, in 1987"))   # a timeline event
    assert not year_page_candidates(inp, units, _unit(units, "Heathrow in July 2008"))


def test_a_line_naming_the_first_states_actor_previews_it_alone(ep02):
    inp, units = ep02
    dm = inp.diagram
    u = _unit(units, "borrow from a customer")
    [c] = diagram_candidates(inp, units, u, DiagramState(), load_rules())
    assert c.props["state"] == dm.states[0].id and c.props["light"] == ["card"] and c.stand_in
    assert "card" not in c.props["hide"] and set(c.props["hide"]) == set(dm.states[0].adds) - {"card"}
    # the state's own word brings what the preview held back
    fire = units[u.idx + 1]
    d = DiagramState(shown=dm.states[0].id, hidden=tuple(c.props["hide"]), last_t=u.end, run=1)
    [b] = diagram_candidates(inp, units, fire, d, load_rules())
    assert set(b.props["reveal"]) == set(c.props["hide"]) and b.props["from_state"] == dm.states[0].id
    assert b.diagram["revealed"] and not b.diagram["hidden"]


def test_a_preview_never_prints_a_figure_not_said_yet(ep02):
    inp, units = ep02
    u = _unit(units, "wanted cash to grow")     # "cash" names the brick, which prints $250K (said two lines on)
    assert not diagram_candidates(inp, units, u, DiagramState(), load_rules())


def test_one_gate_decides_which_actors_a_relight_or_preview_lights(ep02, monkeypatch):
    from studio.planner import moves
    inp, units = ep02
    assert moves._relight_actors(inp.diagram, "S8", DiagramState(shown="S8", story="S8"))
    monkeypatch.setattr(moves, "relight_reads", lambda dm, story, actor: False)
    assert not moves._relight_actors(inp.diagram, "S8", DiagramState(shown="S8", story="S8"))
    assert not diagram_candidates(inp, units, _unit(units, "borrow from a customer"), DiagramState(), load_rules())


@pytest.fixture(scope="module")
def ep02_plan(tmp_path_factory):
    from studio.planner.plan import plan_shots
    inp = _ep02(tmp_path_factory.mktemp("ep02r9p"))
    return plan_shots(inp, beam=6, embed=False, say=lambda *a: None)[0]


def test_ep02_cold_open_and_quiet_lines_take_pages_and_the_preview(ep02_plan):
    shots = ep02_plan.shots
    assert sum(s.move == "text_card" for s in shots) / len(shots) < 0.2
    years = [s for s in shots if s.component == "calendar" and s.props.get("mode") == "year"]
    assert years and all("label" not in s.props for s in years)
    assert len({s.asset for s in years}) == len(years)


def test_the_gate_is_the_layouts_spot_check_and_a_relight_lights_on_the_cut(ep02):
    from studio.planner import moves
    from studio.schemas.diagram_layout import spot_reads
    inp, units = ep02
    dm = inp.diagram
    for a in ("brick", "bag", "latch"):
        assert moves.relight_reads(dm, "S9", a) == spot_reads(dm.spec, "S9", a)
    assert not moves.relight_reads(dm, "S9", "bag")      # a chip on the miniature: lit, it reads as a glow
    out = moves._relight_actors(dm, "S9", DiagramState(shown="S9", story="S9"))
    assert out and all(spot_reads(dm.spec, "S9", a) for a in out)
    # an actor the line does not name lights as the shot cuts in, not on a word that never comes
    seen = 0
    for u in units:
        if u.intent.mechanism is not None or u.t0 < 60:
            continue
        d = DiagramState(shown="S9", story="S9", focus=dm.rest_focus.get("S9", "all"), last_t=u.t0 - 8.0, run=1)
        cs = [c for c in diagram_candidates(inp, units, u, d, load_rules()) if (c.asset or "").startswith("relight:")]
        assert all(c.syncs == [("reveal", "0", u.start)] for c in cs)
        seen += len(cs)
    assert seen
