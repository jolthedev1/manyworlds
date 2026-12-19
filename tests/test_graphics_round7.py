"""Round 7: split units show the display text, lab episodes cite the beat sheet's facts, table cells are never a
quoted passage, a timeline row never leads with a pronoun, a fact's figure label is a noun phrase."""
from __future__ import annotations

from pathlib import Path

import pytest

from studio.editorial.plan_lint import card_words
from studio.editorial.table_text import table_like
from studio.planner.inputs import Fact, beat_facts, lab_sentences, parse_facts
from studio.planner.intent import event_phrase
from studio.planner.labels import noun_phrase_ok

ROOT = Path(__file__).resolve().parents[1]


def _w(text: str):
    return [(w, 0.33 * i, 0.33 * i + 0.27) for i, w in enumerate(text.split())]


# ------------------------------------------------------------------------------------------- beat-sheet facts

BEATS = """### Chapter 1: The pass (0:00-0:30)

**P01 (0:00-0:15)** The receipt.
- `hero_number` 233509.93 (F16). Check against the court record first.

**P02 (0:15-0:30)** The rate.
- pill "PRIME RATE" (F11)
"""


def test_the_beat_sheet_names_each_paragraphs_facts():
    assert beat_facts(BEATS) == {"P01": ["F16"], "P02": ["F11"]}


def test_a_lab_sentence_cites_the_fact_its_paragraph_rests_on():
    facts = [Fact(id="F16", para="", claim="Exact price: $233,509.93 on Oct 1, 1987", status="PRIMARY", source=""),
             Fact(id="F11", para="", claim="Bank prime rate, annual average 1981: 18.87%", status="PRIMARY", source=""),
             Fact(id="F40", para="", claim="AAdvantage launched on May 1, 1981", status="PRESS", source="")]
    final = "He paid two hundred thousand dollars. The price was exact.\n\nThe prime rate was high that year."
    disp = "He paid $233,509.93. The price was exact.\n\nThe prime rate was high in 1981."
    ss = lab_sentences(final, disp, _w(final.replace("\n\n", " ")), [], facts, para_facts=beat_facts(BEATS))
    by = {s.id: s.facts for s in ss}
    assert "F16" in by["P01.s1"] or "F16" in by["P01.s2"]
    assert "F11" in by["P02.s1"]
    # a fact the beat sheet does not cite backs the sentence that writes its figure: none here does
    assert all("F40" not in f for f in by.values())


def test_the_ep02_lab_episode_cites_facts(tmp_path):
    import json
    from studio.evals.freeze import synthetic_words
    from studio.planner.inputs import load_lab_episode
    lab = ROOT / "examples/ep02_aairpass/script_lab"
    (tmp_path / "words.json").write_text(json.dumps(synthetic_words((lab / "final.txt").read_text())))
    inp = load_lab_episode(lab, tmp_path, video_id="ep02", title="AAirpass", manifests=[], diagram=None)
    cited = {f for s in inp.sentences for f in s.facts}
    assert {"F11", "F16"} <= cited
    assert sum(1 for s in inp.sentences if s.facts) >= 20


# ------------------------------------------------------------------------------------------------ table text

@pytest.mark.parametrize("text", ["Net cash flow ~$330 ~$590 ~80%", "Revenue 2019 $3.2B 2020 $1.1B", "Q1 2019: 4.5 5.1"])
def test_table_cells_are_table_text(text):
    assert table_like(text)


@pytest.mark.parametrize("text", ["Revenue rose 19% to $3.2 billion in 2019, the company said.",
                                  "\u2026many of the warehouse receipts were forged\u2026",
                                  "In 1987, he paid $233,509.93 for the pass."])
def test_sentences_with_figures_are_not_table_text(text):
    assert not table_like(text)


def test_a_facts_table_row_is_no_evidence_passage():
    md = '| 06 | Same two months: program net cash flow up about 80% | VERIFIED | PRES: "Net cash flow ~$330 ~$590 ~80%" (R32) |\n'
    facts, _ = parse_facts(md)
    assert facts and facts[0].quotes == []


def test_ep01_sets_no_table_as_a_quote():
    from studio.evals.plan import load_planner_inputs
    inp = load_planner_inputs()
    assert not [e.quote for e in inp.evidence if table_like(e.quote)]


def test_the_lint_flags_a_table_set_as_a_doc_quote():
    plan = {"fps": 30, "beats": [{"id": "u1", "start_frame": 0, "graphic": {"component": "doc_quote", "props": {
        "text": "Net cash flow ~$330 ~$590 ~80%\u2026", "source": "United Airlines, investor presentation"}}}]}
    found = card_words(plan)
    assert any(f.check == "quote_table" and f.severity == "major" for f in found)
    plan["beats"][0]["graphic"]["props"]["text"] = "The program's cash flow rose about 80%."
    assert not any(f.check == "quote_table" for f in card_words(plan))


# ------------------------------------------------------------------------------------------- labels and rows

def test_a_timeline_row_never_leads_with_a_pronoun():
    # ep01 u014/u024/u087: "It took what the program earned" on the calendar and the timeline
    assert event_phrase("It took what the program earned") == ""
    assert event_phrase("Delta borrowed $9 billion against SkyMiles") == "Delta borrowed $9 billion against SkyMiles"


def test_ep01_timelines_name_who():
    from studio.evals.plan import load_planner_inputs
    from studio.planner.intent import dated_events
    inp = load_planner_inputs()
    for _, e in dated_events(inp):
        assert not e.label or e.label.split()[0].lower() not in ("it", "he", "she", "they", "this", "that"), e.label


def test_a_verb_and_its_object_or_a_broken_number_is_no_label():
    # ep02 fact labels: "raised the price" over $600,000 (F07), "000 a year" ($47,000 split at its comma, F14)
    assert not noun_phrase_ok("raised the price")
    assert not noun_phrase_ok("000 a year")
    assert noun_phrase_ok("Haupt's capital")
    assert noun_phrase_ok("retained earnings")
    assert noun_phrase_ok("1981 average")


def test_a_pronoun_row_takes_the_name_the_sentence_before_leads_with():
    from studio.planner.intent import _named_antecedent
    before = "Now go back to 1981, because American sold a second promise that year."
    assert _named_antecedent("it launched AAdvantage", before) == "American launched AAdvantage"
    # no name leads the sentence before: no row ("United's first answer was a price tag." is not who "it" is)
    assert _named_antecedent("It took what the program earned", "United's first answer was a price tag.") == ""


def test_a_change_in_percent_is_labelled_by_what_changed():
    from studio.planner.labels import share_of
    # ep01 u026: "net cash flow went up. By about eighty percent." took a bare "About 80%"
    assert share_of(["Same two months: program net cash flow up about 80%"], "80%") == "program net cash flow up"
    assert share_of(["Allied bought about 90% of the cottonseed oil futures"], "90%") == "of the cottonseed oil futures"


def test_a_figure_closing_its_paragraph_holds_long_enough_for_a_card():
    from studio.evals.plan import load_planner_inputs
    from studio.planner.intent import extract
    from studio.planner.moves import ends_on_figure
    from studio.planner.units import make_units
    inp = load_planner_inputs()
    units = make_units(inp)
    extract(inp, units)
    u = next(x for x in units if "net cash flow went up" in x.text)
    assert ends_on_figure(inp, u, u.intent.figures[0])     # 0.93 s past the word, then the paragraph's breath


# ------------------------------------------------------------------------------------------- spine hold-backs

def _ep02(tmp_path):
    import json
    from studio.evals.freeze import synthetic_words
    from studio.planner.inputs import load_lab_episode
    lab = ROOT / "examples/ep02_aairpass/script_lab"
    (tmp_path / "words.json").write_text(json.dumps(synthetic_words((lab / "final.txt").read_text())))
    spec = json.loads((ROOT / "examples/ep02_aairpass/forever_scale.diagram.json").read_text())
    return load_lab_episode(lab, tmp_path, video_id="ep02", title="AAirpass", manifests=[], diagram=spec)


def test_a_stamp_that_enters_with_a_state_stays_hidden_until_its_line(tmp_path):
    from studio.planner.intent import extract
    from studio.planner.units import make_units
    inp = _ep02(tmp_path)
    s8 = next(s for s in inp.diagram.states if s.id == "S8")
    assert "upheld" in s8.deferrable and inp.diagram.elements["upheld"].part == "upheld"
    units = make_units(inp)
    extract(inp, units)
    change = next(u for u in units if u.intent.mechanism and u.intent.mechanism.state == "S8"
                  and u.intent.mechanism.source != "reveal")
    reveal = next(u for u in units if u.intent.mechanism and u.intent.mechanism.element == "upheld")
    assert "hide:upheld" in change.intent.notes and reveal.intent.mechanism.source == "reveal"
    assert "June twenty eleven" in reveal.text and reveal.idx > change.idx


def test_a_verdict_and_its_date_are_named_as_the_narrator_says_them():
    from studio.planner.inputs import said_aliases
    al = said_aliases("UPHELD JUNE 30, 2011")
    assert {"sided with", "june twenty eleven"} <= al


@pytest.fixture(scope="module")
def ep02_plan(tmp_path_factory):
    from studio.planner.plan import plan_shots
    inp = _ep02(tmp_path_factory.mktemp("ep02r7"))
    return plan_shots(inp, beam=6, embed=False, say=lambda *a: None)[0]


def test_every_spine_shot_of_the_state_keeps_the_held_part_hidden(ep02_plan):
    sp = ep02_plan
    shown_s8 = [s for s in sp.shots if s.component == "spine_diagram" and s.props.get("state") == "S8"]
    first_reveal = next((k for k, s in enumerate(shown_s8) if "upheld" in (s.props.get("reveal") or [])), len(shown_s8))
    assert shown_s8 and all("upheld" in (s.props.get("hide") or []) for s in shown_s8[:first_reveal])


# ------------------------------------------------------------------------------------------------ the ledger

def test_a_ledger_line_carries_its_qualifier_and_its_period_on_the_amount(ep02_plan):
    from studio.planner.inserts import PERIOD, PER_SUFFIX
    assert PERIOD.match("a year") and PER_SUFFIX["year"] == "/yr"
    for s in ep02_plan.shots:
        p = s.props or {}
        if s.component == "macro_insert" and p.get("kind") == "ledger" and p.get("value") == 15000:
            assert p.get("pill") == "about" and p.get("suffix") == "/yr" and p.get("label") != "a year"
