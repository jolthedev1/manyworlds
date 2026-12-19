"""salad_back QC findings cleared in the planner.

A directed script's sequence id ("Q3") is never put on screen as a chapter name.

salad_back: every card's kicker and pill, the comparison title (labels off) and the chapter chip read "Q2".."Q7",
the directed script's internal sequence keys. The chapter name is the architecture's sequence title."""
import json

from studio.planner.inputs import chapter_name, directed_sentences, sequence_titles


def _directed():
    return {"title": "T", "sentences": [
        {"id": "a", "vo": "The Exchange suspends Haupt.", "sequence": "Q1", "beat": "P01"},
        {"id": "b", "vo": "Haupt lends four dollars.", "sequence": "Q2", "beat": "P02"},
        {"id": "c", "vo": "The oil was never there.", "sequence": "Act Three", "beat": "P03"},
    ]}


WORDS = [(w, i * 0.4, i * 0.4 + 0.3) for i, w in enumerate(
    "The Exchange suspends Haupt. Haupt lends four dollars. The oil was never there.".split())]


def test_sequence_ids_are_not_chapter_names():
    sents, chapters = directed_sentences(_directed(), WORDS)
    assert [s.chapter_title for s in sents] == ["", "", "Act Three"]
    assert [c[1] for c in chapters] == ["", "", "Act Three"]


def test_architecture_titles_name_the_chapters():
    arch = {"sequences": [{"id": "Q1", "title": "The Notice"}, {"id": "Q2", "title": "Eight Million"}]}
    titles = sequence_titles(arch)
    sents, chapters = directed_sentences(_directed(), WORDS, titles)
    assert [s.chapter_title for s in sents] == ["The Notice", "Eight Million", "Act Three"]
    assert [c[1] for c in chapters] == ["The Notice", "Eight Million", "Act Three"]
    assert chapter_name("Q7") == "" and chapter_name("SEQ12") == "" and chapter_name("Q7", {"Q7": "The Last Hand"}) == "The Last Hand"
    assert chapter_name("Q2", {"Q2": "Eight Million, Thirty-Seven Million"}) == "Eight Million"
    assert sequence_titles(None) == {} and sequence_titles({"sequences": [{"id": "Q1"}]}) == {}


def test_captions_run_under_a_verbatim_document_read(tmp_path):
    """salad_back QC caption_gap (529 s, 562.9 s): the plan dropped every caption line under a doc pull that read
    four content words of its passage, leaving 3.2-3.5 s of narration uncaptioned."""
    from studio.planner.plan import realize
    from studio.run.contracts import ShotPlan
    sp = ShotPlan.model_validate({
        "shots": [{"id": "u001", "start": 0.0, "end": 4.0, "move": "doc_pull", "component": "doc_quote", "kind": "graphic",
                   "props": {"text": "the Exchange and the banks entered into an agreement", "highlight": "the Exchange", "source": "Court record"},
                   "captions_off": [0.2, 3.6]}],
        "duration_s": 4.0, "video_id": "t",
        "captions": [{"text": "the Exchange and the", "words": [["the", 0.2, 0.4], ["Exchange", 0.4, 0.9], ["and", 0.9, 1.0], ["the", 1.0, 1.1]]},
                     {"text": "banks make an arrangement.", "words": [["banks", 1.2, 1.7], ["make", 1.8, 2.2], ["an", 2.3, 2.4], ["arrangement.", 2.4, 3.6]]}]})
    rp = realize(sp, tmp_path / "public", dry=True)
    assert [c.text for c in rp.captions] == ["the Exchange and the", "banks make an arrangement."]


def test_a_place_the_story_is_already_in_gets_no_second_locator(tmp_path):
    """salad_back put the same "New York" locator map on screen three times (1:13, 4:34, 5:55): QC asset_reuse."""
    import copy
    from dataclasses import replace
    from studio.planner.inserts import Places, place_candidates
    from tests.test_planner_inserts import _units
    inp, units = _units(tmp_path)
    us = copy.deepcopy(units)
    for i, text in ((10, "Haupt was a firm in New York, and a busy one."), (11, "Nobody read the small print that year."),
                    (12, "It was a member of the New York Stock Exchange.")):
        us[i] = replace(us[i], text=text, display=text)
    P = Places(inp, us)
    first = place_candidates(inp, us, us[10], P)
    assert first and first[0].asset == "map:NEW_YORK"     # the locator carries a reuse key (the city, not JFK)
    assert place_candidates(inp, us, us[12], P) == []      # the story never left New York


def test_a_source_line_names_the_source_not_its_first_three_words():
    """salad_back's hero cards read "THE NEW YORKER," and "SETTLEMENTS SET IN" as their source lines."""
    from studio.planner.inputs import short_label
    cases = {"The New Yorker, 1964-11-14": "The New Yorker, 1964",
             "Seligson v. New York Produce Exchange, 378 F. Supp. 1076": "Seligson ruling",
             "Heimann v. American Express Co., New York Supreme Court, 1967": "Heimann v. American Express",
             "In Re Ira Haupt & Company, 304 F. Supp. 917": "In Re Ira Haupt",
             "Food\u2010Oil Checking Described as Weak - The New York Times": "The New York Times",
             "The Vanishing Salad Oil: A $100 Million Mystery": "The Vanishing Salad Oil",
             "United Airlines Holdings, Form 10-K for FY2019": "Form 10-K"}
    for credit, want in cases.items():
        assert short_label(credit) == want, credit
    assert short_label("SETTLEMENTS SET IN SALAD\u2010OIL SUITS") in ("Settlements Set", "Salad-Oil Suits")
    assert all(len(short_label(c)) <= 28 and not short_label(c).endswith(",") for c in cases)


def test_a_figure_card_pill_is_never_the_chapter_name():
    import inspect
    from studio.planner import moves
    src = inspect.getsource(moves.unit_candidates)
    # the figure's own pill label, else the narration's qualifier: "More than" for a floor (u024), "About" for an
    # estimate (moves.figure_pill)
    assert '"pill": _clip(u.intent.labels.get("pill:" + f.key()) or\n' \
           '                                   figure_pill(units, u, f), 30)' in src


def test_a_lower_case_label_keeps_the_narrations_names():
    """salad_back's ledger insert read "number beside haupt's name" (the label prompt asks for lower case)."""
    from studio.planner.llm import proper_case
    src = "Haupt lent. In the exchange's records, the number beside Haupt's name was 8,043."
    assert proper_case("number beside haupt's name", src) == "number beside Haupt's name"
    assert proper_case("the exchange's records", "The records. In the exchange's records, the Exchange kept it.") \
        == "the exchange's records"            # said in lower case too: not a name
    assert proper_case("in the records", "In the records it was.") == "in the records"   # sentence-initial only


def test_caption_lines_never_end_on_a_leaning_word_split_a_name_or_stand_alone():
    """film-eye on salad_back: "it suspends one of its", "a brokerage called Ira", "So the Exchange suspends a",
    "calls, the cash a futures", and one-word captions ("tanks.", "banks,")."""
    from studio.planner.plan import _LEANS, _bare, caption_lines
    lines = ["So the Exchange suspends a brokerage called Ira Haupt and Company.",
             "It suspends one of its own member firms for a rule about capital.",
             "Haupt cannot meet its margin calls, the cash a futures position demands.",
             "The oil was in the tanks.", "Then the banks.",
             "Forty million dollars of soybean oil sat in Bayonne, New Jersey, on paper."]
    for t in lines:
        out = [[w for w, *_ in x] for x in caption_lines([(w, 0.0, 0.1) for w in t.split()])]
        assert sum(out, []) == t.split()
        assert all(1 < len(x) <= 5 for x in out), out
        for x, nxt in zip(out, out[1:]):
            assert _bare(x[-1]) not in _LEANS, out
            assert not (x[-1][:1].isupper() and nxt[0][:1].isupper() and not x[-1].endswith(".")), out


def test_a_clipped_title_is_a_whole_phrase_never_an_ellipsis():
    """film-eye: "Floor of the New York Stock…" on a photo print (u002)."""
    from studio.planner.moves import _clip
    assert _clip("Floor of the New York Stock Exchange", 30) == "New York Stock Exchange"
    assert _clip("Eight Million, Thirty-Seven Million", 30) == "Eight Million"
    assert _clip("stated value of the oil in the tanks at Bayonne", 26) == "stated value of the oil"
    for t in ("A very long description of a photograph of a warehouse in New Jersey", "Supercalifragilistic words",
              "one two three four five six seven eight nine ten eleven"):
        c = _clip(t, 20)
        assert len(c) <= 20 and "…" not in c and c.split()[-1].lower() not in ("of", "the", "a", "in")


def test_a_type_card_offers_a_second_wording_from_another_clause():
    """salad_back repeated "AS GOOD AS CASH", "PAY HAUPT'S CUSTOMERS", "THE FRIDAY COUNT": one wording per line left
    the search nothing but a repeat. The replay now shows no type card twice (was 1-3)."""
    import inspect
    from studio.planner import moves
    src = inspect.getsource(moves.unit_candidates)
    assert "for k, t in enumerate([txt] + alts[:1])" in src
