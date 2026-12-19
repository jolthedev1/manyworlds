"""Round 9 (kit-fix3's ep02 pass): an insert that says only its own kind is not offered, a place used as a modifier
gets no map and a locator does not name its city twice, the same insert face is one picture, and the plan lint
counts a card set twice close together and a run of type cards in one style."""
from __future__ import annotations

import pytest

from studio.editorial.plan_lint import repeated_cards, type_runs
from studio.planner.inserts import Places, _modifier, macro_candidates, place_candidates
from tests.test_planner_inserts import _with
from tests.test_shot_planner import _units


@pytest.fixture(scope="module")
def ep(tmp_path_factory):
    return _units(tmp_path_factory.mktemp("ins9"))


def _macros(ep, text):
    inp, units = ep
    us = _with(units, 10, text, inp)
    return macro_candidates(inp, us, us[10], Places(inp, us))


def test_a_ticket_with_only_its_name_on_it_is_not_offered(ep):
    assert not [c for c in _macros(ep, "He hadn't bought a ticket in years.") if c.props["kind"] == "ticket"]
    [t] = [c for c in _macros(ep, "He booked the companion seat in first class.") if c.props["kind"] == "ticket"]
    assert ["SEAT", "COMPANION"] in t.props["fields"] and t.asset == "ticket:FIRST|COMPANION"
    [t] = [c for c in _macros(ep, "When you spend those miles on a seat, the program pays.") if c.props["kind"] == "ticket"]
    assert t.props["fields"] == [["FARE", "MILES"]]       # the line says how the seat is paid for


def test_the_same_contract_insert_is_one_picture_a_chapter(ep):
    inp, units = ep
    sig = [c for c in _macros(ep, "It read the contract on a Tuesday.") if c.props["kind"] == "signature"]
    assert [c.asset for c in sig] == [f"sign:CONTRACT:{units[10].chapter}"]


def test_a_place_that_describes_someone_is_not_a_map(ep):
    inp, units = ep
    us = _with(units, 10, "In 1989, a Dallas marketing executive paid for the same pair of passes.")
    assert place_candidates(inp, us, us[10], Places(inp, us)) == []
    assert _modifier("a Dallas marketing executive", ("dallas", "DFW", 0, 0, "Dallas", 2))
    assert not _modifier("The office sat in Dallas, above a bank.", ("dallas", "DFW", 0, 0, "Dallas", 18))
    assert not _modifier("He flew to Dallas and back.", ("dallas", "DFW", 0, 0, "Dallas", 11))
    assert not _modifier("A federal grand jury in Newark indicted him.", ("newark", "EWR", 0, 0, "Newark", 24))


def test_a_locator_names_its_city_once(ep):
    inp, units = ep
    us = _with(units, 10, "The office sat in Dallas, above a bank.")
    [c] = place_candidates(inp, us, us[10], Places(inp, us))
    assert "title" not in c.props and c.props["hubs"][0]["label"]


def _beat(i, t, comp, props):
    return {"id": f"u{i:03d}", "start_frame": int(t * 30), "graphic": {"component": comp, "props": props}}


def test_the_same_card_twice_close_together_is_a_repeat():
    tk = {"kind": "ticket", "title": "TICKET", "fields": [["SEAT", "COMPANION"]]}
    plan = {"fps": 30, "beats": [_beat(1, 110, "macro_insert", tk), _beat(2, 130, "hero_number", {"value": 3}),
                                 _beat(3, 167, "macro_insert", dict(tk, kicker="x"))]}
    [f] = repeated_cards(plan)
    assert f.data["beats"] == ["u001", "u003"]
    plan["beats"][2]["start_frame"] = 30 * 260      # past the window: one showing each, not a repeat
    assert not repeated_cards(plan)


def test_three_type_cards_in_a_minute_are_a_run():
    card = lambda w: {"text": w, "tone": "ink"}
    beats = [_beat(1, 0, "hero_number", card("A")), _beat(2, 20, "hero_number", {"value": 19.0}),
             _beat(3, 30, "hero_number", card("B")), _beat(4, 50, "hero_number", card("C")),
             _beat(5, 200, "hero_number", card("D"))]
    [f] = type_runs({"fps": 30, "beats": beats})
    assert f.data["beats"] == ["u001", "u003", "u004"]
    assert not type_runs({"fps": 30, "beats": beats[:3]})


def test_adjacent_spine_shots_on_jumping_cameras_are_refused(ep, monkeypatch):
    from types import SimpleNamespace
    from studio.editorial.variety import load_rules
    from studio.planner import moves, search
    from studio.planner.moves import Cand, DiagramState
    inp, units = ep
    assert moves.spine_cams_jump(inp.diagram, {}, {}) is False    # props it cannot read are no jump
    u = units[5]
    a = Cand("diagram_punch", "mechanism", "graphic", "spine_diagram", {"state": "S1"}, None, [], 0.5, "")
    b = Cand("diagram_punch", "mechanism", "graphic", "spine_diagram", {"state": "S1", "light": ["x"]}, None, [], 0.5, "")
    me = SimpleNamespace(inp=inp, units=units, banned=set(), repairs=None, B=load_rules()["budgets"], tx_subject={},
                         R=load_rules(), plate_home={}, real_pool=set(), total=units[-1].end, _joinable=lambda a, b: True)
    st = search.State(picks=(search.Pick(u.idx - 1, a, u.start - 3, u.start),), d=DiagramState())
    assert "jump" not in search.Planner._hard_rest(me, st, b, u)
    monkeypatch.setattr(search, "spine_cams_jump", lambda dm, x, y: True)
    assert "jump" in search.Planner._hard_rest(me, st, b, u)
    assert "jump" in search.Planner.RELAX_ORDER     # relaxed (and reported) only when nothing else fits


def test_a_third_type_card_in_a_minute_scores_under_anything_else(ep):
    from studio.editorial.variety import load_rules
    from studio.planner import search
    from studio.planner.moves import Cand, DiagramState
    inp, units = ep
    P = search.Planner(inp, units, load_rules(), beam=2)
    u = units[12]
    card = lambda: Cand("text_card", "type", "graphic", "hero_number", {"text": "X"}, None, [], 0.4, "")
    one = (search.Pick(u.idx - 2, card(), u.start - 20, u.start - 16),)
    two = one + (search.Pick(u.idx - 1, card(), u.start - 10, u.start - 6),)
    s1, _, n1 = P._score(search.State(picks=one, d=DiagramState()), card(), u)
    s2, _, n2 = P._score(search.State(picks=two, d=DiagramState()), card(), u)
    assert "type_run" in n2 and "type_run" not in n1


def spot_pairs(dm):
    """Every pair of single-actor spotlights back to back in one state of a spine model's compiled spec (the cut-ins
    spine-comp compiles, spot_/spotn_<id>_<state>), as the planner's props: (state, A, B)."""
    import re

    from studio.planner.moves import _spine_compiled
    spec, _ = _spine_compiled(dm)
    singles: dict[str, set] = {}
    for k in spec.foci or {}:
        m = re.match(r"spotn?_([^+|]+)_(s\d+)(?:\||$)", k)
        if m:
            singles.setdefault(m.group(2), set()).add(m.group(1))
    lit = lambda st, who: {"state": st, "from_state": st, "from_focus": "all", "focus": "all",  # noqa: E731
                           "accent": who, "light": [who]}
    for st in (x.name for x in spec.states):
        ids = sorted(singles.get(st.lower(), ()))
        for x in ids:
            yield st, {"state": st, "from_state": st, "from_focus": "all", "focus": "all"}, lit(st, x)
            for y in ids:
                if x != y:
                    yield st, lit(st, x), lit(st, y)


def test_the_jump_check_reads_the_cameras_the_renderer_gets():
    """Two spotlights on one spine state back to back: their cut-ins can be near neighbours (cut_qc join_jump). The
    planner's props say focus "all", which validate_props hands the renderer as the state's fit camera, so the check
    reads them the same way (else every shot was [960, 540, 1] and none jumped). No camera pair is pinned (spine-comp
    tunes the cut-ins: S3 Rothstein > Vroom stopped jumping at d3f9650, S4 prime > interest at 926cbc6): over every
    adjacent pair the compiled spec offers, the planner's spine_cams_jump agrees with cams_jump(shot_cams ...), some
    pair jumps, and every jumping pair spine_follow chains (diagram_layout.spot_follow) no longer does."""
    import json
    from pathlib import Path

    from studio.planner.inputs import spine_model
    from studio.planner.moves import _spine_compiled, spine_cams_jump, spine_follow
    from studio.schemas.diagram_layout import cams_jump, shot_cams
    dm = spine_model(json.loads(Path("examples/ep02_aairpass/forever_scale.diagram.json").read_text()))
    assert dm.component == "spine_diagram"     # its spec carries the spotlight cut-ins (actor_closeups)
    spec, norm = _spine_compiled(dm)
    n = jumps = mended = 0
    for _, a, b in spot_pairs(dm):
        raw = bool(cams_jump(shot_cams(spec, norm(a))[1], shot_cams(spec, norm(b))[0]))
        assert spine_cams_jump(dm, a, b) is raw, (a, b)
        n += 1
        if raw:
            jumps += 1
            fb = spine_follow(dm, a, b)
            if fb is not b:
                assert fb["light"] == b["light"] and spine_cams_jump(dm, a, fb) is False, (a, b)     # lights kept
                mended += 1
        elif "from_state" in a and not a.get("light"):
            assert spine_follow(dm, a, b) is b      # from the wide: nothing to continue
    assert n > 100 and jumps >= 1 and mended >= 1, (n, jumps, mended)


def _said(text, display=None):
    from studio.planner.intent import figures_of
    w = [(x, 0.3 * i, 0.3 * i + 0.25) for i, x in enumerate(text.split())]
    return figures_of(w, 0, len(w), display or text)


def test_a_counted_unit_said_after_the_figure_is_the_amounts_suffix():
    """ep02 u118 inked "miles ......... 30,000,000": the word after the figure is its unit, not a description. It
    goes on the amount ("30,000,000 miles", centred, no label); a word between, or a noun that is no unit, stays."""
    from studio.planner.inserts import unit_suffix
    from studio.schemas.graphics import MacroInsertProps
    text = "It lasted twenty-one years and thirty million miles, and it ended at a check-in counter."
    f = next(f for f in _said(text) if f.value == 30_000_000)
    assert unit_suffix(text, f, "miles") == " miles"
    assert unit_suffix("thirty million frequent miles", f, "miles") is None
    assert unit_suffix(text, f, "counter") is None
    MacroInsertProps.model_validate({"kind": "ledger", "value": 3e7, "decimals": 0, "suffix": " miles"})


def test_a_hundred_the_reader_left_off_is_taken_back_only_from_the_display():
    """ep02 u025 "For another hundred and fifty thousand" was read as 50,000 and inked as a bare "50,000" ledger
    line; the display script writes "$150,000"."""
    said = "For another hundred and fifty thousand, you could add a companion pass"
    [f] = _said(said, "For another $150,000, you could add a companion pass")
    assert (f.value, f.unit, f.display) == (150_000, "$", "$150,000") and f.spoken.startswith("hundred")
    assert _said(said) == []     # no display to say what the whole amount is: no figure, never a wrong one
