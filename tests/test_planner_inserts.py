"""The Map Room assignment, macro inserts, the type-card phrase and the film-level diagram cap (docs/LOOK.md)."""
from __future__ import annotations

import copy
import re
from dataclasses import replace
from pathlib import Path

import pytest
from pydantic import ValidationError

from studio.editorial.variety import classify, load_rules
from studio.planner.intent import extract
from studio.planner.inserts import (Places, _sentence_with, card_text, gazetteer, macro_candidates,
                                    place_candidates, quote_candidates)
from studio.planner.moves import Cand
from studio.planner.search import Planner
from studio.schemas.graphics import MacroInsertProps, RouteMapProps, validate_props
from tests.test_shot_planner import _units

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "renderer" / "src" / "kit"


@pytest.fixture(scope="module")
def ep(tmp_path_factory):
    return _units(tmp_path_factory.mktemp("ins"))


def _with(units, i, text, inp=None):
    """The episode's units with unit i saying `text`; given `inp`, the intents are extracted again (figures)."""
    out = copy.deepcopy(units) if inp is not None else list(units)
    out[i] = replace(out[i], text=text, display=text)
    if inp is not None:
        extract(inp, out)
    return out


# ------------------------------------------------------------------ the gazetteer and the Map Room

def test_the_gazetteer_resolves_a_city_to_its_largest_airport_and_a_distinctive_airport_name():
    G = gazetteer()
    assert G["chicago"][0] == "ORD"
    assert G["london"][0] == "LHR"
    assert G["o'hare"][0] == "ORD"


def test_a_line_that_flies_somewhere_gets_a_route_in_the_map_room(ep):
    inp, units = ep
    us = _with(units, 10, "He flew from Chicago to London the next morning.")
    P = Places(inp, us)
    cs = place_candidates(inp, us, us[10], P)
    routes = [c for c in cs if c.component == "route_map" and c.props.get("routes")]
    assert routes, cs
    c = routes[0]
    assert {h["id"] for h in c.props["hubs"]} >= {"ORD", "LHR"}
    validate_props("route_map", c.props)
    move, _fam = classify({"graphic": {"component": "route_map", "props": c.props}})
    assert move != "geo_locator"


def test_a_line_that_lands_somewhere_gets_a_locator_with_no_routes(ep):
    inp, units = ep
    us = _with(units, 10, "The office sat in Dallas, above a bank.")
    P = Places(inp, us)
    cs = place_candidates(inp, us, us[10], P)
    assert cs and all(not c.props.get("routes") for c in cs)
    validate_props("route_map", cs[0].props)
    move, _fam = classify({"graphic": {"component": "route_map", "props": cs[0].props}})
    assert move == "geo_locator"


def test_a_line_with_no_place_gets_no_map(ep):
    inp, units = ep
    us = _with(units, 10, "Nobody read the small print that year.")
    assert place_candidates(inp, us, us[10], Places(inp, us)) == []


def test_a_locator_validates_but_a_plate_still_needs_a_route():
    hubs = [{"id": "DFW", "lat": 32.9, "lon": -97.0, "label": "Dallas"}]
    assert RouteMapProps(hubs=hubs).routes == []
    with pytest.raises((ValidationError, ValueError)):
        validate_props("route_map", {"hubs": hubs, "mode": "plate"})


# ------------------------------------------------------------------ macro inserts

def _macros(ep, text):
    inp, units = ep
    us = _with(units, 12, text, inp)
    return macro_candidates(inp, us, us[12], Places(inp, us))


def test_a_cancelled_thing_is_a_stamp_with_the_clause_not_the_paragraph(ep):
    cs = _macros(ep, "After the audit, which took nine months of letters, the airline revoked his pass for good.")
    st = [c for c in cs if c.props["kind"] == "stamp"]
    assert st and st[0].props["word"] == "REVOKED"
    assert len(st[0].props["line"]) <= 44
    assert "revoked" in st[0].props["line"]
    MacroInsertProps(**st[0].props)


def test_money_that_moved_is_a_ledger_line(ep):
    # figures are read from the timed words, so this runs over the episode's own lines
    inp, units = ep
    P = Places(inp, units)
    led = [c for u in units for c in macro_candidates(inp, units, u, P) if c.props["kind"] in ("ledger", "receipt")]
    assert led
    for c in led:
        MacroInsertProps(**c.props)
        assert c.props["value"] is not None and c.syncs and c.syncs[0][0] == "land"
    move, fam = classify({"graphic": {"component": "macro_insert", "props": led[0].props}})
    assert (move, fam) == ("macro_ledger", "number")


def test_a_signed_thing_is_the_pen_on_the_line(ep):
    cs = _macros(ep, "He signed the contract on a Tuesday.")
    sig = [c for c in cs if c.props["kind"] == "signature"]
    assert sig
    move, fam = classify({"graphic": {"component": "macro_insert", "props": sig[0].props}})
    assert (move, fam) == ("macro_paper", "evidence")


def test_a_plain_line_gets_no_insert(ep):
    assert _macros(ep, "Nobody read the small print that year.") == []


def test_macro_insert_props_need_their_detail():
    with pytest.raises(ValidationError):
        MacroInsertProps(kind="stamp")
    with pytest.raises(ValidationError):
        MacroInsertProps(kind="ledger", label="paid")
    MacroInsertProps(kind="ledger", value=12.5, prefix="$", decimals=2, label="paid")
    MacroInsertProps(kind="ticket", title="PASS", fields=[["CLASS", "FIRST"]])


def test_the_insert_line_is_cut_to_the_clause_with_the_trigger():
    rx = re.compile("cancel", re.I)
    assert _sentence_with("He cancelled a few. Two thousand five hundred and twenty three were cancelled.", rx) \
        == "He cancelled a few."


# ------------------------------------------------------------------ the type card and the quote

@pytest.mark.parametrize("line", [
    "Cade's team pulled the records for every reservation he had made in four years.",
    "And so, with nothing left to lose, he called the airline one more time.",
    "It was, by any measure, the best deal in the history of air travel.",
])
def test_a_type_card_is_never_a_dangling_fragment(line):
    t = card_text(line)
    assert t and len(t) <= 40
    last = re.findall(r"[A-Za-z']+", t)[-1].lower()
    assert last not in {"the", "a", "an", "of", "to", "and", "his", "her", "he", "pulled", "with", "for", "by"}


def test_a_quoted_line_is_a_pull_quote(ep):
    inp, units = ep
    us = _with(units, 14, 'He told the paper, "I never thought they would actually take it away from me."')
    cs = quote_candidates(inp, us, us[14])
    assert cs and cs[0].component == "quote"
    assert "never thought" in cs[0].props["text"]


# ------------------------------------------------------------------ the search

def _card(move="text_card", comp="hero_number"):
    return Cand(move=move, family="type", kind="graphic", component=comp, props={"text": "X"}, asset=None, syncs=[],
                relevance=0.5, why="")


def test_two_type_cards_are_never_joined_into_a_camera_sequence(ep):
    inp, units = ep
    P = Planner(inp, units, load_rules(), beam=1)
    assert P._joinable(_card(), _card()) == ""


def test_the_film_diagram_cap_is_in_the_budgets():
    B = load_rules()["budgets"]
    assert 0 < B["diagram_film_share_max"] <= 0.3
    assert B["diagram_film_share_max"] < B["family_share_max_by_family"]["mechanism"]


# ------------------------------------------------------------------ the renderer

def test_macro_insert_is_a_registered_world_aware_component():
    src = (KIT / "MacroInsert.tsx").read_text()
    assert "useWorld()" in src
    assert "macro_insert" in (KIT / "index.tsx").read_text()
    assert "'macro_insert'" in (ROOT / "renderer" / "scripts" / "common.mjs").read_text()
    # its colours come from the world (paper, ink, accent), not from a fixed palette
    for k in ("w.paper", "w.ink", "w.accent"):
        assert k in src
    assert "ActiveWorld" in (KIT / "worlds" / "WorldFrame.tsx").read_text()


@pytest.mark.parametrize("line, bad", [
    # the line ends mid-sentence: its tail is a cut, not a sentence ("HAUPT'S OWN CAPITAL WAS" was set as a card)
    ("and Haupt advances huge sums against them. Haupt's own capital was", "Haupt's own capital was"),
    ("Most of one company's enormous bet, carried", "enormous bet, carried"),
    # a bare adverbial says nothing on its own
    ("In New York, meanwhile, a court took the measure of the damage at the Stock Exchange's own member firm.",
     "In New York"),
    ("the same oil moved from tank to tank and counted again. The government, for its part,", "for its part"),
])
def test_a_type_card_is_not_a_lines_cut_edge_nor_a_bare_adverbial(line, bad):
    assert card_text(line) and card_text(line) != bad


def test_a_date_clause_is_still_a_good_card():
    assert card_text("On November twentieth, nineteen sixty-three, it suspends") == "On November twentieth"
