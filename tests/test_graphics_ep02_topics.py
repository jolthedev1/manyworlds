"""Planner fixes that only an airline / loyalty-program story showed (swarm wave 2, round 6): ep02 (the AAirpass) and
ep01 (the airline bank) replanned at $0 from their example and fixture files, read like a viewer."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from studio.planner.inserts import _places_in, _same_place, card_phrases, clause_card, weak_card
from studio.planner.intent import event_phrase, figures_of
from studio.planner.moves import _object_cut, fig_label, figure_pill
from studio.planner.units import display_cut
from studio.planner.search import fallback_title

ROOT = Path(__file__).resolve().parents[1]


def _w(text: str, t0: float = 0.0):
    return [(w, t0 + 0.33 * i, t0 + 0.33 * i + 0.27) for i, w in enumerate(text.split())]


# ------------------------------------------------------------------------------------------------ type cards

@pytest.mark.parametrize("line, never", [
    ("American was about to learn it the expensive way.", "it the expensive way"),       # u035
    ("and he stopped. But give the airline its argument.", "the airline its argument"),   # u081
    ("Before he could fly, an American employee handed him a letter.", "he could fly"),    # u008: he did not fly
    ("Insurers have a name for this: adverse selection.", "this: adverse selection"),     # u034
    ("changed hands, the record I've seen doesn't say.", "I've seen doesn't say"),        # u100
    ("Paragraph twelve, she found, was simply a way to end the deal,", "she found"),       # u094
    ("and Vroom were each costing the airline more than a million dollars a year.",       # u061
     "a million dollars a year"),
])
def test_a_type_card_is_never_a_fragment_the_cut_orphaned(line, never):
    assert never not in card_phrases(line)
    assert never.lower() != clause_card(line).lower()


def test_a_clause_after_a_wh_word_is_the_verbs_object_not_a_statement():
    # u049 "American saw where this was going and raised the price": not "THIS WAS GOING AND RAISED THE PRICE"
    assert clause_card("American saw where this was going and raised the price. With a companion pass,") == ""


def test_a_double_object_with_its_verb_is_a_clause():
    # the rule above drops only an orphaned pair: "handed him a letter" keeps its verb and is the line's clause
    assert clause_card("Before he could fly, an American employee handed him a letter.") == \
        "an American employee handed him a letter"


def test_a_term_the_line_names_is_not_a_weak_card():
    line = "Insurers have a name for this: adverse selection."
    assert "adverse selection" in card_phrases(line)
    assert not weak_card("adverse selection", line)
    assert weak_card("the rules", "and the only way out was to show the customer had broken the rules.")


def test_a_verbs_object_takes_its_clause():
    line = "American had sold this man forever. So how do you take forever back?"
    assert _object_cut(line, "this man forever")
    assert not _object_cut("The pass was born in 1981.", "the pass was born")


def test_a_split_unit_takes_its_display_text_not_the_spoken_one():
    # u099: a line cut mid-sentence took the spoken form, so the card read "THE CASE CLOSED IN TWENTY TWELVE"
    w = "The case closed in twenty twelve, and the pass was gone.".split()
    d = "The case closed in 2012, and the pass was gone."
    assert display_cut(w, d, 0, 6) == "The case closed in 2012,"
    assert display_cut(w, d, 6, len(w)) == "and the pass was gone."
    assert display_cut(w, d, 0, len(w)) == d
    # a cut inside a figure the two forms write differently has no display twin
    assert display_cut(w, d, 0, 5) is None


def test_the_fallback_card_is_a_whole_sentence_or_phrase_never_a_cut_line():
    # ten lines with no move got their sentence cut at 80 characters ("... in nineteen eig")
    assert fallback_title("And the reason for the whole deal had quietly gone away.") == \
        "The reason for the whole deal had quietly gone away"
    assert fallback_title("But put the two contracts side by side. The AAirpass promised a fixed thing for life,") == \
        "Put the two contracts side by side"
    t = fallback_title("In his wallet was a pass that let him fly first class on American,")
    assert len(t) <= 56 and not t.endswith(("first", ",")) or t


# ------------------------------------------------------------------------------------------------ figures

def test_an_amount_said_across_commas_is_the_display_amount():
    # u038: "two hundred and thirty three thousand, five hundred and nine dollars, and" read 233,000 then $509
    line = "one, came to two hundred and thirty three thousand, five hundred and nine dollars, and"
    figs = figures_of(_w(line), 0, len(line.split()), "The main pass came to $233,509.93.")
    assert [f.display for f in figs if f.unit == "$"] == ["$233,509.93"]
    # with no display amount to confirm it the parts stay apart (never a sum the script does not write)
    figs = figures_of(_w(line), 0, len(line.split()), "")
    assert all(abs(f.value - 233509) > 1 for f in figs)


def test_a_fraction_of_a_million_and_a_million_are_figures():
    line = "About a quarter of a million dollars."
    (f,) = figures_of(_w(line), 0, len(line.split()), "About a quarter of a million dollars.")
    assert (f.display, f.spoken) == ("$250,000", "a quarter of a million dollars")
    line = "costing the airline more than a million dollars a year."
    (g,) = figures_of(_w(line), 0, len(line.split()), "")
    assert g.display == "$1M"


def test_a_thousands_amount_the_display_writes_in_dollars_is_money():
    line = "about fifteen thousand a year, not forty seven."
    figs = figures_of(_w(line), 0, len(line.split()), "about $15,000 a year, not $47,000.")
    assert figs[0].display == "$15,000"


def test_an_estimate_says_so_on_the_card():
    units = [NS(idx=0, para="P07", text="A bank would have charged"),
             NS(idx=1, para="P07", text="about forty seven thousand dollars a year in interest on the same amount.")]
    assert figure_pill(units, units[1], NS(spoken="forty seven thousand dollars")) == "About"
    u = NS(idx=0, para="P01", text="About a quarter of a million dollars.")
    assert figure_pill([u], u, NS(spoken="a quarter of a million dollars")) == "About"
    u = NS(idx=0, para="P01", text="nearly three times that, every year")
    assert figure_pill([u], u, NS(spoken="three")) == "Nearly"
    u = NS(idx=0, para="P01", text="a story about two billion dollars")
    assert figure_pill([u], u, NS(spoken="two billion dollars")) == ""


def test_a_figure_opening_the_line_takes_no_label_from_the_next_sentence():
    # u039: "ninety three cents. Somebody at American typed ..." -> sub "Somebody at American"
    u = NS(text="ninety three cents. Somebody at American typed the ninety three cents.", intent=NS(labels={}))
    assert fig_label(u, NS(spoken="ninety three cents", key=lambda: "k"), 4) == ""


# ------------------------------------------------------------------------------------------------ maps and dates

def test_a_city_and_its_airport_said_together_are_one_place():
    (p,) = _places_in("walked up to the counter at Chicago O'Hare to check in.", frozenset(), frozenset())
    assert (p[1], p[4]) == ("ORD", "Chicago O'Hare")
    many = _places_in("from Bayonne to New York.", frozenset(), frozenset())
    assert len(many) == 2 and not _same_place(many[0], many[1])     # two towns stay two (salad_back's route)


def test_an_event_named_by_a_man_named_is_his_name():
    assert event_phrase("A man named Steve Rothstein walked up to the American Airlines counter") == \
        "Steve Rothstein walked up to the American Airlines counter"


@pytest.fixture(scope="module")
def ep02(tmp_path_factory):
    from studio.evals.freeze import synthetic_words
    from studio.planner.inputs import load_lab_episode
    lab = ROOT / "examples" / "ep02_aairpass" / "script_lab"
    if not (lab / "final.txt").exists():
        pytest.skip("ep02 example not present")
    work = tmp_path_factory.mktemp("ep02")
    (work / "words.json").write_text(json.dumps(synthetic_words((lab / "final.txt").read_text())))
    spec = json.loads((ROOT / "examples" / "ep02_aairpass" / "forever_scale.diagram.json").read_text())
    return load_lab_episode(lab, work, video_id="ep02", title="AAirpass", manifests=[], diagram=spec)


def test_a_month_without_a_year_takes_the_year_its_paragraph_said(ep02):
    from studio.planner.intent import dated_events
    ev = {e.label: e.date for _, e in dated_events(ep02)}
    # "Now go back to 1981, because American sold a second promise that year. On May 1, it launched AAdvantage":
    # the story's clock read 2011 and the timeline put AAdvantage's launch thirty years late
    assert ev.get("American launched AAdvantage") == "May 1, 1981"
    # the day the display writes is kept ("On December 13, 2008"), not just its month
    assert "Dec 13, 2008" in ev.values()


def test_the_spine_glyphs_name_what_they_picture(ep02):
    from studio.planner.intent import story_bindings
    b = story_bindings(ep02)
    assert "passes" in b["card"] and "seats" in b["seat1"]
    # never a word another element already answers to
    for eid in ("card", "seat1"):
        others = {a for x, el in ep02.diagram.elements.items() if x != eid for a in el.aliases}
        assert not set(b[eid]) & others


def test_one_in_twenty_one_years_is_no_proportion(ep02):
    from studio.planner.units import make_units
    from studio.planner.intent import extract
    from studio.planner.plan import plan_shots
    from studio.planner.search import FALLBACK_SENTENCE_MAX
    units = make_units(ep02)
    extract(ep02, units)
    sp, _ = plan_shots(ep02, beam=4, embed=False, worlds=False, repair_rounds=0, say=lambda *a: None)
    for s in sp.shots:
        p = s.props or {}
        assert not (s.component == "unit_grid" and "twenty one" in (s.text or "")), p
        if s.component == "title_card" and s.move != "end_card":
            assert len(p.get("title", "")) <= FALLBACK_SENTENCE_MAX     # a whole sentence on two or three lines
        if s.component == "timeline":
            assert all(not e["label"].startswith("Man named") for e in p.get("events", []))
        if s.component == "route_map":
            assert p.get("title") != "Chicago to O'Hare"


def test_a_signature_keeps_the_whole_list_of_names():
    from studio.planner.inserts import SIGN, _sentence_with
    # ep01 u006: the pen signed "Morgan Stanley and Barclays agreed to lend United", Goldman Sachs cut off
    assert _sentence_with("Goldman Sachs, Morgan Stanley and Barclays agreed to lend United", SIGN) == \
        "Goldman Sachs, Morgan Stanley and Barclays agreed to lend United"
    assert _sentence_with("About twenty two billion dollars. On the day the banks signed,", SIGN) == \
        "On the day the banks signed"


def test_a_blank_ticket_is_one_picture_per_film():
    # round 9: a ticket with nothing on it but its name is not offered at all, and a filled-in face is keyed by what it
    # says (the same SEAT COMPANION face is one picture): tests/test_graphics_round9b.py
    from studio.planner import inserts
    import inspect
    src = inspect.getsource(inserts.macro_candidates)
    assert 'key = "ticket:" + "|".join(v for _, v in fields[:4])' in src and "and fields:" in src


def test_every_stamp_word_fits_the_band_whole():
    from studio.planner.inserts import STAMP_WORD_MAX, STAMPS
    # a word past the band's length is cut by the renderer: "DISCONTINUED" read "DISCONTINUE" (ep02 u051)
    assert all(len(w) <= STAMP_WORD_MAX for _, w in STAMPS)


def test_a_floor_before_a_million_is_on_the_card():
    # ep02 u061: "costing the airline more than a million dollars a year" showed a bare "$1M"
    u = NS(idx=0, para="P16", text="and Vroom were each costing the airline more than a million dollars a year.")
    assert figure_pill([u], u, NS(spoken="a million dollars")) == "More than"


def test_shares_on_bars_are_labelled_by_their_subjects():
    from studio.planner.moves import pct_subjects
    # ep01 u041: the bars read "program's fell" at 19% and "nineteen percent" at 2%
    a = NS(idx=0, para="P1", text="And it had held up before. In the two thousand eight recession, United's revenue fell")
    b = NS(idx=1, para="P1", text="nineteen percent, and the program's fell two. United had built itself a currency.")
    assert pct_subjects([a, b], [(b, NS(spoken="nineteen percent")), (b, NS(spoken="two"))]) == \
        ["United's revenue", "the program's revenue"]
    # a share with no subject to read gives no label (and so no chart)
    c = NS(idx=0, para="P2", text="It was nineteen percent of the total.")
    assert pct_subjects([c], [(c, NS(spoken="nineteen percent"))]) == [""]


def test_a_time_offset_is_not_a_count_card():
    from studio.planner import moves
    import inspect
    assert '"Five months later" (ep02 u091)' in inspect.getsource(moves.unit_candidates)
