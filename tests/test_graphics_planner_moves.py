"""House graphics from the story's own facts (swarm wave 2): spoken dates, the calendar and the case file, the
highlight on a printed figure, the passage a line cites, spoiler guards and once-per-film stamps."""
from __future__ import annotations

import re
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from studio.planner.casefile import _case_for, claim_text, record_source, source_name, tab_name
from studio.planner.inserts import STAMPS
from studio.planner.intent import (_label_from, _spoken_date, _spoken_years, date_text, evidence_near,
                                   figure_highlight, parse_date_text)
from studio.planner.model import Evidence, Fact
from studio.planner.moves import cited_highlight, spoils_figure
from studio.schemas.graphics import PROPS, CalendarProps, CaseFileProps


def _words(text: str, t0: float = 0.0):
    return [(w, t0 + 0.3 * i, t0 + 0.3 * i + 0.25) for i, w in enumerate(text.split())]


# ------------------------------------------------------------------------------------------------ spoken dates

def test_spoken_year_never_reads_across_a_comma():
    ys = _spoken_years(_words("in nineteen seventy-two, one part of the litigation ended"))
    assert [int(y.value) for y in ys] == [1972]


def test_spoken_years_forms():
    assert [int(y.value) for y in _spoken_years(_words("by nineteen sixty-three"))] == [1963]
    assert [int(y.value) for y in _spoken_years(_words("in two thousand and eight"))] == [2008]


def test_spoken_full_date():
    mon, day, year, *_ = _spoken_date(_words("on November twentieth, nineteen sixty-three, the Exchange"))
    assert (mon, day, year) == ("November", 20, 1963)


def test_spoken_bare_year_needs_a_preposition():
    assert _spoken_date(_words("In nineteen seventy-two a settlement"))[2] == 1972
    assert _spoken_date(_words("nineteen seventy-two people waited")) is None


def test_may_the_verb_is_not_a_month():
    assert _spoken_date(_words("the bank may lose its money")) is None


def test_date_text_round_trip():
    assert date_text("November", 20, 1963) == "Nov 20, 1963"
    assert date_text("November", None, 1963) == "November 1963"
    assert parse_date_text("Nov 20, 1963") == (1963, 11, 20)
    assert parse_date_text("November 1963") == (1963, 11, 0)
    assert parse_date_text("1972") == (1972, 0, 0)


def test_label_keeps_what_a_share_is_of():
    lab = _label_from("Allied was the buyer in approximately 90% of the futures contracts traded on the Exchange")
    assert not re.search(r"\d%$", lab) and "of the futures" in lab


def test_label_rejects_pronoun_heads():
    assert _label_from("it was suspended by the exchange") == ""


# ------------------------------------------------------------------------------------------------ highlights

@pytest.mark.parametrize("quote,fig,want", [
    ("a limit of 20 times its net capital, and the rule", "20", "20 times its net capital"),
    ("some $82million in warehouse receipts for edible oils", "$82", "$82million in warehouse receipts"),
    ("By November 14, 1963, Allied was the buyer", "14", "November 14, 1963"),
])
def test_figure_highlight_finishes_the_phrase(quote, fig, want):
    assert figure_highlight(quote, quote.index(fig)) == want


def test_figure_highlight_never_ends_on_a_conjunction():
    q = "it had lent $4million and that some of it was gone"
    hl = figure_highlight(q, q.index("$4"))
    assert not re.search(r"\b(and|that|the)$", hl)


def test_cited_highlight_is_a_clause_of_the_quote():
    q = "The custodian took inventories weekly, usually on Fridays, and the tanks were connected by pipes."
    hl = cited_highlight(q, {"inven", "weekl"})
    assert hl and hl in q and "inventor" in hl and not hl.lower().startswith("and ")


# ------------------------------------------------------------------------------------------------ evidence

def _unit(**kw):
    base = dict(facts=[], para="P01", i0=0, i1=0)
    base.update(kw)
    return SimpleNamespace(**base)


def test_evidence_near_by_cited_fact():
    ev = Evidence(id="ev1", quote="q", credit="c", label="l", facts=["F44"], paras=[""])
    assert evidence_near(ev, _unit(facts=["F44"]), True)
    assert not evidence_near(ev, _unit(facts=["F01"]), True)


def test_evidence_without_paragraph_is_everywhere_only_in_an_undirected_script():
    ev = Evidence(id="ev1", quote="q", credit="c", label="l", facts=[], paras=[""])
    assert evidence_near(ev, _unit(), False)
    assert not evidence_near(ev, _unit(facts=["F01"]), True)


# ------------------------------------------------------------------------------------------------ spoilers

def test_spoils_figure_until_the_narration_says_it():
    words = _words("there is a number beside his name and it is eight thousand and forty-three contracts")
    inp = SimpleNamespace(words=words)
    early = _unit(i1=6)
    late = _unit(i1=len(words))
    text = "8,043 were held for it by Haupt"
    assert spoils_figure(inp, early, text)
    assert not spoils_figure(SimpleNamespace(words=words), late, text)


def test_years_and_small_numbers_never_spoil():
    inp = SimpleNamespace(words=_words("nothing said yet"))
    assert not spoils_figure(inp, _unit(i1=1), "In 1963 two firms failed")


# ------------------------------------------------------------------------------------------------ stamps

def _stamp(line: str):
    return next((w for rx, w in STAMPS if re.search(rf"\b{rx}\b", line, re.I)), None)


@pytest.mark.parametrize("line,word", [
    ("The Exchange suspended Haupt", "SUSPENDED"), ("the Exchange suspends trading", "SUSPENDED"),
    ("DeAngelis was indicted in Newark", "INDICTED"), ("forged warehouse receipts", "FORGED"),
    ("bank claims were deferred", "DEFERRED"), ("receipts pledged to banks", "PLEDGED"),
    ("the firm went into liquidation", "LIQUIDATION"),
])
def test_stamp_words(line, word):
    assert _stamp(line) == word


def test_a_stamp_word_is_one_asset_per_film():
    src = open("studio/planner/inserts.py", encoding="utf-8").read()
    assert 'f"stamp:{word}"' in src


# ------------------------------------------------------------------------------------------------ calendar

def test_calendar_props():
    assert "calendar" in PROPS and "case_file" in PROPS
    CalendarProps(mode="month", year=1963, month=11, day=20, label="Ira Haupt & Co. was suspended")
    CalendarProps(mode="week", weekday="FRI", tag="COUNT")
    with pytest.raises(ValidationError):
        CalendarProps(mode="month", year=1963, month=11, day=31)      # November has thirty days
    with pytest.raises(ValidationError):
        CalendarProps(mode="week")                                     # a week strip rings a weekday


# ------------------------------------------------------------------------------------------------ case file

def _fact(claim: str, key: str = "The Vanishing Salad Oil: A $100 Million Mystery - The New York Times",
          status: str = "PRESS") -> Fact:
    return Fact(id="F1", para="P01", claim=claim, status=status, source="https://example.org/x", source_key=key)


def test_source_name_uses_the_key_not_the_url():
    assert source_name(_fact("x")) == "The Vanishing Salad Oil: A $100 Million Mystery"
    assert source_name(_fact("x", key="Seligson v. New York Produce Exchange, 378 F. Supp. 1076 (S.D.N.Y. 1974)")) \
        == "Seligson v. New York Produce Exchange"
    assert source_name(_fact("x", key="Food\u2010Oil Checking Described as Weak")) == "Food-Oil Checking Described as Weak"


@pytest.mark.parametrize("name,tab", [
    ("The Vanishing Salad Oil: A $100 Million Mystery", "Vanishing Salad Oil"),
    ("Seligson v. New York Produce Exchange", "Seligson case"),
    ("In Re Ira Haupt & Company", "In re Haupt"),
    ("Settlements Set In Salad-Oil Suits", "Settlements"),
    ("Wikipedia summary", "Wikipedia"),
])
def test_tab_names_fit_a_tab(name, tab):
    assert tab_name(name) == tab and len(tab) <= 20


def test_claim_text_drops_a_reporting_lead():
    assert claim_text(_fact("The New Yorker reported that Haupt's capital was about $8 million.")) \
        == "Haupt's capital was about $8 million."
    # the speaker stays when the sentence is theirs
    assert claim_text(_fact("The exchange said the brokerages violated its rule.")).startswith("The exchange said")


def test_claim_text_too_long_is_empty():
    assert claim_text(_fact("word " * 60)) == ""


def test_case_file_props():
    CaseFileProps(files=[{"source": "New York Times", "tab": "New York Times", "year": "1964"}], active=0,
                  claim="Ira Haupt & Co. was suspended.", standing="PRESS")
    with pytest.raises(ValidationError):
        CaseFileProps(files=[{"source": "New York Times"}], active=3, claim="Ira Haupt & Co. was suspended.")


# ------------------------------------------------------------------------------------------------ the record only

def _src(key: str, url: str, status: str, claim: str = "Ira Haupt & Co. was suspended by the exchange.") -> Fact:
    return Fact(id="F9", para="P01", claim=claim, status=status, source=url, source_key=key)


def test_tertiary_sources_never_stand_as_a_record():
    assert record_source(_src("Wikipedia summary", "https://en.wikipedia.org/wiki/Salad_oil_scandal", "SECONDARY")) is None
    # even when marked press, an encyclopedia is not a record
    assert record_source(_src("Salad oil scandal", "https://en.wikipedia.org/wiki/Salad_oil_scandal", "PRESS")) is None
    assert record_source(_src("Britannica overview", "https://www.britannica.com/x", "PRESS")) is None


def test_a_chapter_without_its_book_is_not_a_source_name():
    assert record_source(_src("Chapter 4: In the Courtroom", "https://history.example.com/chapter-4", "PRIMARY")) is None
    assert record_source(_src("Chapter 4: In the Courtroom", "https://history.example.com/chapter-4", "SECONDARY")) is None


def test_a_newspaper_is_named_with_its_date():
    rec = record_source(_src("The Vanishing Salad Oil: A $100 Million Mystery",
                             "https://www.nytimes.com/1964/01/06/archives/the-vanishing-salad-oil.html", "PRESS"))
    assert rec == ("The New York Times, Jan 6, 1964", "NY Times", "Jan 1964")
    rec = record_source(_src("The New Yorker, 1964-11-14", "https://www.newyorker.com/magazine/1964/11/14/x", "PRESS"))
    assert rec == ("The New Yorker, Nov 14, 1964", "New Yorker", "Nov 1964")


def test_a_court_case_is_named_by_caption_and_year():
    rec = record_source(_src("Seligson v. New York Produce Exchange, 378 F. Supp. 1076 (S.D.N.Y. 1974) :: Justia",
                             "https://law.justia.com/cases/x", "PRIMARY"))
    assert rec == ("Seligson v. New York Produce Exchange, 1974", "Seligson case", "1974")


def _case_inputs(fact: Fact):
    text = "Ira Haupt was suspended by the exchange that week"
    words = _words(text)
    inp = SimpleNamespace(facts=[fact], words=words)
    u = SimpleNamespace(id="u001", idx=0, facts=[fact.id], i0=0, i1=len(words), start=0.0, end=4.0, chapter=0)
    return inp, [u], u


def test_a_line_resting_only_on_a_tertiary_source_gets_no_case_file():
    inp, units, u = _case_inputs(_src("Wikipedia summary", "https://en.wikipedia.org/wiki/x", "SECONDARY"))
    assert _case_for(inp, units, u) == []


def test_a_line_resting_on_the_press_gets_a_case_file_with_record_tabs_only():
    inp, units, u = _case_inputs(_src("The Vanishing Salad Oil", "https://www.nytimes.com/1964/01/06/a.html", "PRESS"))
    (c,) = _case_for(inp, units, u)
    CaseFileProps(**c.props)
    assert c.props["files"][c.props["active"]]["source"] == "The New York Times, Jan 6, 1964"
    assert c.props["standing"] == "PRESS"
    assert not any("wiki" in f["source"].lower() for f in c.props["files"])


# ------------------------------------------------------------------------------------------------ reading load

from studio.planner.casefile import claim_budget, claim_kicker, fit_claim  # noqa: E402


def test_claim_budget_is_three_words_a_second_capped_at_22():
    assert claim_budget(4.0) == 12 and claim_budget(6.5) == 19 and claim_budget(12.0) == 22


def test_a_long_claim_keeps_its_opening_clause_or_is_dropped():
    long = ("The warehouse custodian took weekly inventories of the oil tanks at Bayonne, usually on Fridays, which "
            "could be used to match paper receipts rather than continuous physical monitoring.")
    assert fit_claim(long, {"inven", "custo"}, 4.0) == \
        "The warehouse custodian took weekly inventories of the oil tanks at Bayonne."
    # never a subject cut from its verb, never a date cut from its year
    indicted = ("Anthony DeAngelis, president of Allied Crude Oil Refining Corporation of Bayonne, New Jersey, was "
                "indicted by a federal grand jury in Newark after the scandal broke.")
    assert fit_claim(indicted, {"deang", "indic"}, 4.0) == ""
    assert fit_claim("Ira Haupt & Co. was suspended by the New York Stock Exchange on November 20, 1963.",
                     {"haupt", "suspe"}, 3.0) == ""


def test_a_claim_is_never_cut_inside_a_figure():
    # u084 (salad_back): the card read "... had 10,273 futures contracts, with 8." -- cut at the comma of 8,043
    c = ("The exchange's records show Allied had 10,273 futures contracts, with 8,043 held for it by Haupt, "
         "the largest single position on the exchange.")
    got = fit_claim(c, {"contr", "excha"}, 3.5)
    assert got == "The exchange's records show Allied had 10,273 futures contracts."
    assert not re.search(r"\d,?\.$", got)


def test_a_short_claim_is_whole():
    c = "Many of the warehouse receipts were forged."
    assert fit_claim(c, set(), 3.0) == c


def test_the_claim_is_labelled_as_ours_not_a_quote():
    assert claim_kicker(_fact("x", status="PRESS"), "The New York Times") == "REPORTED"
    assert claim_kicker(_fact("x", status="PRIMARY"), "Seligson v. New York Produce Exchange") == "THE RECORD SHOWS"


# ------------------------------------------------------------------------------------------------ figures from facts

from studio.planner.intent import lift_bare_figures  # noqa: E402
from studio.planner.model import Figure  # noqa: E402
from studio.planner.moves import ends_on_figure, fact_figure_label  # noqa: E402


def _bare(v: float, t0: float = 1.0) -> Figure:
    return Figure(value=v, unit="", scale=1.0, prefix="", suffix="", decimals=0, display=f"{v:g}", spoken="eight",
                  t0=t0, t1=t0 + 0.3)


def test_a_bare_number_takes_its_unit_from_the_cited_fact():
    (f,) = lift_bare_figures([_bare(8)], ["Haupt's capital in early November 1963 was about $8 million."])
    assert (f.unit, f.display, f.magnitude) == ("$", "$8M", 8e6)
    (p,) = lift_bare_figures([_bare(90)], ["Allied held about 90% of the futures."])
    assert (p.unit, p.display) == ("%", "90%")


def test_no_unit_is_invented():
    assert lift_bare_figures([_bare(8)], ["The tanks were interconnected."])[0].unit == ""
    # two amounts of that value: no telling which
    assert lift_bare_figures([_bare(8)], ["$8 million in loans and $8,000 in fees."])[0].unit == ""
    # a count ("two papers"), not a clause-closing number
    words = [("two", 1.0, 1.3), ("papers", 1.3, 1.7)]
    assert lift_bare_figures([_bare(2)], ["A $2 million loan."], words)[0].unit == ""
    words = [("about", 0.7, 1.0), ("eight.", 1.0, 1.3)]
    assert lift_bare_figures([_bare(8)], ["capital was about $8 million"], words)[0].unit == "$"


def test_a_line_that_ends_on_its_figure():
    words = _words("The point was its own member firm about twenty million dollars short carrying")
    inp = SimpleNamespace(words=words)
    f = Figure(value=20, unit="$", scale=1e6, prefix="$", suffix="M", decimals=0, display="$20M",
               spoken="twenty million dollars", t0=words[7][1], t1=words[9][2])
    u = _unit(i0=0, i1=len(words), end=words[-1][2] + 1.2, start=0.0)
    assert ends_on_figure(inp, u, f)
    u_short = _unit(i0=0, i1=len(words), end=words[-1][2] + 0.1, start=0.0)
    assert not ends_on_figure(inp, u_short, f, hold_s=1.5)
    mid = Figure(value=20, unit="$", scale=1e6, prefix="$", suffix="M", decimals=0, display="$20M",
                 spoken="twenty", t0=words[2][1], t1=words[2][2])
    assert not ends_on_figure(inp, u, mid)


def test_a_figure_is_labelled_from_the_fact_that_writes_it():
    facts = [Fact(id="F47", para="", claim="The court described Haupt's capital deficiency at the time as about "
                  "$20 million.", status="PRIMARY", source=""),
             Fact(id="F11", para="", claim="Haupt's capital in early November 1963 was about $8 million, but it had "
                  "borrowed enough.", status="PRESS", source="")]
    inp = SimpleNamespace(facts=facts)
    u0 = SimpleNamespace(idx=0, facts=["F47"])
    u1 = SimpleNamespace(idx=1, facts=["F11"])
    twenty = Figure(value=20, unit="$", scale=1e6, prefix="$", suffix="M", decimals=0, display="$20M", spoken="",
                    t0=0, t1=0)
    eight = Figure(value=8, unit="$", scale=1e6, prefix="$", suffix="M", decimals=0, display="$8M", spoken="",
                   t0=0, t1=0)
    assert fact_figure_label(inp, [u0, u1], u0, twenty) == "Haupt's capital deficiency"
    assert fact_figure_label(inp, [u0, u1], u1, eight) == "Haupt's capital"
    assert fact_figure_label(inp, [u0, u1], u0, eight) == ""      # F11 is not cited by u0 or the line before


# ------------------------------------------------------------------------------------------------ chart titles

from studio.planner.charttitles import chart_title, ledger_title, versus_title  # noqa: E402


def test_a_comparison_title_says_what_the_bars_are():
    assert versus_title(["Haupt\u2019s capital deficiency", "Haupt's capital"]) == "Haupt: capital deficiency vs. capital"
    assert versus_title(["Ira Haupt's capital", "Haupt's debts"]) == "Haupt: capital vs. debts"
    assert versus_title(["quantity of oil", "warehouse receipts"]) == "Quantity of oil vs. warehouse receipts"


def test_a_title_adds_no_claim_the_labels_do_not_carry():
    t = versus_title(["Haupt's capital deficiency", "Haupt's capital"])
    assert not any(w in t.lower() for w in ("twice", "times", "more", "less", "huge", "only", "%"))


def test_no_title_from_a_pronoun_or_too_long_labels():
    assert versus_title(["It's a lot", "It's more"]) == "It's a lot vs. It's more"
    assert versus_title(["a" * 30, "b" * 30]) == ""
    assert chart_title("", ["a" * 30, "b" * 30], 40, "$20M vs. $8M") == "$20M vs. $8M"
    assert chart_title("Who lent to Allied", ["x", "y"]) == "Who lent to Allied"


def test_ledger_titles_are_plain():
    assert ledger_title(["Bank of America", "Chase"], True) == "The amounts and their total"
    assert ledger_title(["Bank of America", "Chase"], False) == "Bank of America, Chase"


def test_the_planner_never_titles_a_chart_with_its_chapter():
    src = open("studio/planner/moves.py", encoding="utf-8").read()
    assert "u.intent.title or u.chapter_title" not in src
    for comp in ("scale_chart", "unit_grid", "timeline"):
        # their headers no longer carry the chapter name
        assert '"kicker": _clip(u.chapter_title, 30)}' not in src


def test_amount_labels_from_facts():
    def lab(claim, v):
        inp = SimpleNamespace(facts=[Fact(id="F", para="", claim=claim, status="", source="")])
        u = SimpleNamespace(idx=0, facts=["F"])
        f = Figure(value=v / 1e6, unit="$", scale=1e6, prefix="$", suffix="M", decimals=0, display="", spoken="",
                   t0=0, t1=0)
        return fact_figure_label(inp, [u], u, f)
    assert lab('there were "$136,000,000 in valid and forged warehouse receipts" in circulation.', 136e6) == \
        "valid and forged warehouse receipts"
    assert lab("The New Yorker reported that Haupt's capital in early November 1963 was about $8 million.", 8e6) \
        == "Haupt's capital"


# ------------------------------------------------------------------------------------------------ events, not states

from studio.planner.intent import event_phrase  # noqa: E402
from studio.planner.moves import label_fits_unit, month_only_dropped  # noqa: E402


@pytest.mark.parametrize("label,want", [
    ("Ira Haupt & Co. was suspended", "Ira Haupt & Co. suspended"),
    ("A settlement ended part of the American Express litigation",
     "Settlement ended part of the American Express litigation"),
    ("Anthony DeAngelis was indicted by a federal grand jury in Newark",
     "Anthony DeAngelis indicted by a federal grand jury"),
    ("The brokerage firm filed for bankruptcy", "Brokerage firm filed for bankruptcy"),
])
def test_an_event_is_a_past_action_in_a_short_headline(label, want):
    assert event_phrase(label) == want
    assert len(event_phrase(label).split()) <= 8


@pytest.mark.parametrize("state", [
    "Haupt's capital was about $8 million",
    "Allied was the buyer in approximately 90% of the futures",
    "The tanks were interconnected",
    "Allied had borrowed heavily",
    "Allied held 10,273 futures contracts",
])
def test_a_standing_fact_is_never_an_event(state):
    assert event_phrase(state) == ""


def test_a_month_without_a_day_does_not_sort_before_that_months_days():
    ev = [SimpleNamespace(date="November 1963"), SimpleNamespace(date="Nov 14, 1963"),
          SimpleNamespace(date="Nov 20, 1963"), SimpleNamespace(date="1972")]
    assert [e.date for e in month_only_dropped(ev)] == ["Nov 14, 1963", "Nov 20, 1963", "1972"]
    lone = [SimpleNamespace(date="October 1963"), SimpleNamespace(date="Nov 20, 1963")]
    assert len(month_only_dropped(lone)) == 2


def test_a_sum_of_money_is_not_labelled_as_a_quantity():
    assert not label_fits_unit("quantity of oil", "$")
    assert not label_fits_unit("futures contracts", "$")
    assert label_fits_unit("oil that remained, by value", "$")
    assert label_fits_unit("Haupt's capital", "$")
    assert label_fits_unit("warehouse receipts", "$")
    assert not label_fits_unit("Haupt's capital", "")        # a count is not labelled as money


def test_the_oil_left_is_labelled_by_value():
    inp = SimpleNamespace(facts=[Fact(id="F", para="", claim='When the fraud was discovered, "the relatively small '
                                      'quantity of oil that remained in the warehouse tanks" sold for "$6,000,000".',
                                      status="", source="")])
    u = SimpleNamespace(idx=0, facts=["F"])
    f = Figure(value=6, unit="$", scale=1e6, prefix="$", suffix="M", decimals=0, display="$6M", spoken="", t0=0, t1=0)
    assert fact_figure_label(inp, [u], u, f) == "oil that remained, by value"


# ------------------------------------------------------------------------- label gate (studio/planner/labels.py)
from studio.planner.labels import gated_label, noun_phrase_ok, subject_phrase  # noqa: E402


@pytest.mark.parametrize("label", ["on oil valued at",          # $4M, salad_back u105: a preposition both ends
                                   "One part",                  # $750,000, u154: a vague noun only
                                   "contracts in a",            # 8,043, u146: ends on an article
                                   "of cash a day", "in valid", "That's about four cents", "short, carrying",
                                   "fewer miles, cash", "about", "and the",
                                   # salad_back r30 hero subs and ledger lines the gate now drops
                                   "It looks like", "is still sitting", "of financing for one", "of them",
                                   "of those receipts had", "of capital is short"])
def test_narration_fragments_are_not_labels(label):
    assert not noun_phrase_ok(label)


@pytest.mark.parametrize("label", ["Haupt's capital", "warehouse receipts", "potential total losses",
                                   "months of runway", "against SkyMiles"])
def test_noun_phrases_are_labels(label):
    assert noun_phrase_ok(label)


def test_the_subject_noun_phrase_stands_in():
    assert subject_phrase("American Express's warehousing subsidiaries were charged in the suit.") == \
        "American Express's warehousing subsidiaries"
    assert subject_phrase("A 1972 settlement paid the claimants.") == "A 1972 settlement"
    assert subject_phrase("It was worth four million dollars.") == ""
    assert subject_phrase("But the tanks held seawater.") == ""
    assert gated_label("on oil valued at", "The tanks held oil valued at four million.") == ""
    # the subject stands in only when the figure is what its verb says it is, paid, owed or held
    assert gated_label("One part", "A 1972 settlement paid about seven hundred fifty thousand dollars.",
                       "seven hundred fifty thousand dollars") == "A 1972 settlement"
    assert gated_label("on oil valued at", "The tanks held oil valued at four million.", "four million") == ""
    assert gated_label("One part", "A 1972 settlement paid one part of it.", "seven hundred") == ""
    assert gated_label("against SkyMiles, its", "") == "against SkyMiles"
    assert gated_label("warehouse receipts", "anything") == "warehouse receipts"
    assert gated_label("of Allied's futures", "") == "Allied's futures"
    assert gated_label("of them", "") == "" and gated_label("of capital is short", "") == ""


def test_a_figure_label_from_the_narration_is_gated():
    from studio.planner.moves import fig_label_ok
    f = Figure(value=4, unit="$", scale=1e6, prefix="$", suffix="M", decimals=0, display="$4M",
               spoken="four million dollars", t0=1.0, t1=1.6)
    u = SimpleNamespace(intent=SimpleNamespace(labels={}), text="four million dollars on oil valued at")
    import studio.planner.moves as M
    orig = M.fig_label
    try:
        M.fig_label = lambda *_a, **_k: "on oil valued at"
        assert fig_label_ok(u, f) == ""
        u.intent.labels[f.key()] = "Salad oil"
        assert fig_label_ok(u, f) == "Salad oil"       # a label the model wrote is not the narration's fragment
        u.intent.labels[f.key()] = "financial institutions left"
        assert fig_label_ok(u, f) == "financial institutions"   # ... but it passes the same gate
    finally:
        M.fig_label = orig


# ------------------------------------------------------------------ a single date: never a one-dot timeline
def test_a_single_month_is_the_months_page():
    from studio.planner.moves import single_date_card
    u = SimpleNamespace(start=10.0)
    e = SimpleNamespace(date="Nov 1963", label="The exchange suspended Haupt", t=10.4)
    c, = single_date_card(u, e, e.t)
    assert c.component == "calendar" and c.props == {"mode": "month", "year": 1963, "month": 11,
                                                     "label": "The exchange suspended Haupt"}
    CalendarProps(**c.props)
    assert c.syncs == [("land", None, 10.4)]


def test_a_single_day_is_left_to_the_calendar_move_and_a_year_gets_the_years_page():
    from studio.planner.moves import single_date_card
    u = SimpleNamespace(start=10.0)
    assert single_date_card(u, SimpleNamespace(date="Nov 20, 1963", label="x", t=10.4), 10.4) == []
    c, = single_date_card(u, SimpleNamespace(date="1963", label="Haupt failed", t=12.4), 12.4)
    assert c.component == "calendar" and c.props == {"mode": "year", "year": 1963, "label": "Haupt failed"}
    assert c.syncs == [("land", None, 12.4)]      # the year is written in on its word, not shown from the cut
    CalendarProps(**c.props)


def test_calendar_year_page_takes_the_year_alone():
    CalendarProps(mode="year", year=1963)
    with pytest.raises(ValidationError):
        CalendarProps(mode="year", year=1963, month=11)
    with pytest.raises(ValidationError):
        CalendarProps(mode="year")


# ------------------------------------------------- type cards are self-standing phrases (plan_lint.card_words)
from studio.planner.inserts import card_phrases, card_text  # noqa: E402


@pytest.mark.parametrize("line, bad", [
    # salad_back current-code cards the critic caught (qc_truth): cut mid-clause, or cut off a determiner/subject
    ("Reports at the time said forged receipts showed", "said forged receipts showed"),
    ("Its member firm borrowed on it, and that turned out to be connection enough.", "out to be connection enough"),
    ("American Express's warehousing subsidiaries had issued some", "subsidiaries had issued some"),
    ("A loss that size lands on somebody.", "size lands on somebody"),
    ("Somebody in that line gets left with the hole.", "line gets left with the hole"),
    ("enforce the capital rule and walk off, or stand between the hole and the customers.",
     "capital rule and walk off"),
    ("The first job is to pay Haupt's customers.", "The first job is to pay"),
    ("the cash a futures position demands when the market turns against it.", "the cash a futures position"),
    ("Its warehousing subsidiaries were charged with issuing", "Its warehousing subsidiaries"),
    ("The record gives the gap in two lines.", "gives the gap in two lines"),
    ("Everything, then, rests on the receipts.", "rests on the receipts"),
])
def test_a_type_card_never_cuts_a_clause(line, bad):
    assert bad.lower() not in [p.lower() for p in card_phrases(line)]


@pytest.mark.parametrize("line, want", [
    ("the cash a futures position demands when the market turns against it.", "the market turns against it"),
    ("A receipt is worth the oil behind it, and the oil is in Bayonne.", "the oil is in Bayonne"),
    ("United pitched it as the first deal of its kind.", "the first deal of its kind"),
    ("As good as cash, give or take most of it.", "As good as cash"),
    ("It enforced its rule, and then it helped cover the people standing behind the firm that broke it.",
     "It enforced its rule"),
])
def test_a_type_card_is_a_clause_or_the_noun_phrase_that_closes_one(line, want):
    assert card_text(line) == want


def test_a_line_with_no_standing_phrase_gets_no_type_card():
    assert card_text("Reports at the time said forged receipts showed") == ""


# ------------------------------------------------------------------- doc quotes: clean text, cuts marked
from studio.planner.moves import clean_quote, mark_cuts, picture_title, tertiary_evidence  # noqa: E402


def test_a_doc_quote_loses_its_outer_marks_and_marks_its_cuts():
    assert mark_cuts(clean_quote("\u201cBoth Ira Haupt and Williston were suspended on Nov. 20")) == \
        "Both Ira Haupt and Williston were suspended on Nov. 20\u2026"
    assert mark_cuts(clean_quote("some $82million in receipts were forged.")) == \
        "\u2026some $82 million in receipts were forged."
    assert clean_quote("\u2026issued by the subsidiaries\u201d") == "\u2026issued by the subsidiaries"
    # a passage that stops short is marked even when it ends on its highlight (geometry_qc exempts doc_quote runs)
    assert mark_cuts("the unit cost of the penny was 3.69 cents") == \
        "\u2026the unit cost of the penny was 3.69 cents\u2026"
    assert clean_quote("\u201cHe said \u201cno\u201d to them.\u201d") == "He said \u201cno\u201d to them."


def test_an_encyclopedia_summary_is_never_a_quoted_document():
    ev = Evidence(id="e1", quote="x" * 60, credit="Wikipedia", label="Wikipedia summary")
    assert tertiary_evidence(ev)
    assert not tertiary_evidence(Evidence(id="e2", quote="x", credit="The New York Times", label="NYT, Jan 6, 1964"))


# --------------------------------------------------------------- picture captions name the picture or nothing
@pytest.mark.parametrize("meta, want", [
    ({"title": "[Street view showing the Bank of New York]", "shows": "A bank"}, "Bank of New York"),
    ({"title": "Oil Tanks, Gladstone", "shows": "Oil storage tanks"}, "Oil Tanks, Gladstone"),
    ({"title": "Floor of the New York Stock Exchange"}, "New York Stock Exchange"),
    ({"title": "[Young man reading newspaper]", "shows": "Newspapers"}, ""),
    ({"title": "[Women, including African Americans, working at punching cards]", "shows": "An office"}, ""),
    ({"title": "Bayonne Naval Supply Depot with USS Enterprise (CV-6) in July 1953", "shows": "Bayonne, New Jersey"},
     "Bayonne, New Jersey"),
])
def test_a_print_caption_names_the_picture_or_is_left_off(meta, want):
    assert picture_title(meta) == want


# ------------------------------------------------------------------------ one card per construct per film
def test_the_same_ledger_line_and_weekday_strip_are_one_asset_per_film():
    import inspect
    from studio.planner import datecards, inserts
    assert 'f"ledger:{fig.display}"' in inspect.getsource(inserts.macro_candidates)
    assert 'f"cal:{day}"' in inspect.getsource(datecards.calendar_candidates)


def test_a_stamp_never_carries_the_lines_open_tail(tmp_path):
    """salad_back u059: 'FORGED' with the line 'Reports at the time said forged receipts showed' under it."""
    from studio.planner.inserts import Places, macro_candidates
    from tests.test_planner_inserts import _with
    from tests.test_shot_planner import _units
    inp, units = _units(tmp_path)
    us = _with(units, 10, "Reports at the time said forged receipts showed")
    cs = [c for c in macro_candidates(inp, us, us[10], Places(inp, us)) if c.props.get("kind") == "stamp"]
    assert cs and cs[0].props["word"] == "FORGED" and "line" not in cs[0].props
    us = _with(units, 10, "The receipts were forged.")
    cs = [c for c in macro_candidates(inp, us, us[10], Places(inp, us)) if c.props.get("kind") == "stamp"]
    assert cs and cs[0].props["line"] == "The receipts were forged."


def test_a_passage_with_an_ocr_misread_is_never_set_as_a_doc_quote():
    from studio.planner.moves import doc_text
    bad = Evidence(id="e1", quote="Mr. McLarney described how le would take weekly inventories of the tanks.",
                   credit="NYT", label="NYT")
    ok = Evidence(id="e2", quote="Mr. McLarney described how he would take weekly inventories of the tanks.",
                  credit="NYT", label="NYT")
    assert doc_text(bad, "weekly inventories") == ""
    assert doc_text(ok, "weekly inventories") == ok.quote


def test_a_lifted_modifier_or_a_bare_place_is_not_a_type_card():
    # u095: 'Valid and forged' is the modifier of 'valid and forged warehouse receipts' said just before
    ps = card_phrases("and forged warehouse receipts. Valid and forged, added into a single total.",
                      context="the count that mattered took valid")
    assert "Valid and forged" not in ps
    # u108: a place name alone, on screen already as a map
    assert card_phrases("In New York, meanwhile, a court took the measure of the damage at the Stock Exchange's "
                        "own member firm.") == []


def test_a_bare_count_takes_its_noun_from_the_fact():
    from studio.planner.labels import count_noun
    claims = ["8,043 was still sitting in the commodity ledger, unexplained", "8,043 of them were held for it by Haupt",
              "8,043 of Allied's futures contracts were held for it by Ira Haupt and Company"]
    assert count_noun(claims, "8,043") == "Allied's futures contracts"
    assert count_noun(claims[:2], "8,043") == ""
    assert count_noun(["That firm was carrying 8,043 contracts"], "8,043") == "contracts"
    assert count_noun(["It cost $8,043 in all"], "8,043") == ""
    # the part of a counted whole (salad_back F39)
    assert count_noun(["The exchange's records show Allied had 10,273 futures contracts, with 8,043 held for it by "
                       "Haupt."], "8,043") == "futures contracts"


def test_a_bare_percentage_takes_what_it_is_a_share_of_from_the_fact():
    from studio.planner.labels import share_of
    # salad_back u068 "about ninety percent of them": the hero read a bare "90%"
    f38 = ("The control of the futures market became extreme because Allied bought about 90% of the cottonseed oil "
           "futures traded on the Exchange by November 14, 1963.")
    assert share_of([f38], "90%") == "of the cottonseed oil futures"     # "cottonseed" is no participle
    assert share_of(["Allied bought 90% of them"], "90%") == ""
    assert share_of([f38], "80%") == ""


def test_a_figure_label_may_read_on_from_the_figure():
    from studio.planner.labels import lead_phrase
    assert lead_phrase("to settle claimants' losses") == "to settle claimants' losses"   # u134 "$60M"
    assert lead_phrase("of financing for one oil company") == "of financing for one oil company"
    for bad in ("of them", "to Haupt", "to the banks", "about", "of capital is short", "to"):
        assert lead_phrase(bad) == "", bad


def test_a_rate_is_never_cut_to_its_first_half():
    from types import SimpleNamespace as NS
    from studio.planner.moves import fig_tail
    # u024: "$4 of financing for one oil company" alone says $4 in all; the line says $4 per $1 of capital
    u = NS(text="four dollars of financing for one oil company, for every dollar of Haupt's own capital.")
    assert fig_tail(u, NS(spoken="four dollars"), 7) == "for every dollar of Haupt's own capital"
    u = NS(text="sixty million dollars to settle claimants' losses. They say its stock dropped")
    assert fig_tail(u, NS(spoken="sixty million dollars"), 7) == "to settle claimants' losses"


def test_a_type_card_is_keyed_by_its_words_so_it_is_set_once_per_film(tmp_path):
    # salad_back u065 and u123 both set "HAUPT'S CUSTOMERS", four minutes apart (outside the text_repeat window)
    from studio.planner.moves import Matcher, unit_candidates
    from studio.editorial.variety import load_rules
    from tests.test_shot_planner import _units
    inp, units = _units(tmp_path)
    R, M = load_rules(), Matcher(inp, units)
    seen = 0
    for u in units:
        for c in unit_candidates(inp, units, u, M, R, chapter_max={}, read_before={}):
            if c.move == "text_card" and "set as a type card" in c.why:
                seen += 1
                assert c.asset == "card:" + re.sub(r"[^a-z0-9]+", " ", c.props["text"].lower()).strip()
    assert seen


def test_a_payment_of_a_sum_is_labelled_by_who_paid_it():
    from types import SimpleNamespace as NS
    from studio.planner.moves import fact_figure_label
    # salad_back u154: the hero's sub read "litigation with a payment" under $750,000
    fact = NS(id="F42", claim="A 1972 settlement ended part of the American Express litigation with a payment of $750,000.")
    u = NS(idx=0, facts=["F42"])
    f = NS(unit="$", magnitude=750000.0)
    assert fact_figure_label(NS(facts=[fact]), [u], u, f, 4) == "A 1972 settlement"


def test_an_article_inside_a_chart_title_is_lowercase_unless_it_opens_a_name():
    from studio.planner.charttitles import versus_title
    # salad_back u154 read "Warehouse receipts vs. A 1972 settlement"
    assert versus_title(["warehouse receipts", "A 1972 settlement"], 60) == "Warehouse receipts vs. a 1972 settlement"
    assert versus_title(["Allied", "The New York Times"], 60) == "Allied vs. The New York Times"


def test_a_floor_is_said_on_the_card_and_a_rate_by_its_own_clause():
    from types import SimpleNamespace as NS
    from studio.planner.labels import lead_phrase
    from studio.planner.moves import more_than
    # u024: "... More than | four dollars of financing for one oil company, for every dollar of Haupt's own capital"
    # (F11: $37M on $8M of capital): the card says MORE THAN over "$4", "for every dollar of Haupt's own capital" under
    prev = NS(idx=0, para=1, text="It had borrowed enough to supply Allied with about thirty-seven million. More than")
    u = NS(idx=1, para=1, text="four dollars of financing for one oil company, for every dollar of Haupt's own capital.")
    f = NS(spoken="four dollars")
    assert more_than([prev, u], u, f)
    assert not more_than([prev, NS(idx=1, para=2, text=u.text)], NS(idx=1, para=2, text=u.text), f)
    assert lead_phrase("for every dollar of Haupt's own capital") == "for every dollar of Haupt's own capital"


def test_a_hyphenated_sum_in_a_fact_is_read_whole_and_its_passive_clause_labels_it():
    from types import SimpleNamespace as NS
    from studio.planner.labels import passive_clause
    from studio.planner.moves import fact_figure_label
    # u106 "$39M" (F27: "$39-million in warehouse receipts had been forged") was read as $39 and stood bare
    fact = NS(id="F27", claim='A later report said "$39-million in warehouse receipts had been forged."')
    u = NS(idx=0, facts=["F27"])
    said = fact_figure_label(NS(facts=[fact]), [u], u, NS(unit="$", magnitude=39e6), 4)
    assert passive_clause(said) == "warehouse receipts had been forged"
    assert passive_clause("those receipts had") == "" and passive_clause("the oil was in Bayonne") == ""


def test_a_picture_marked_as_a_reprise_is_not_a_repeated_card():
    from studio.editorial.plan_lint import repeated_cards

    def g(i, at, **p):
        return {"id": i, "start_frame": at * 30, "duration_frames": 120,
                "graphic": {"component": "macro_insert", "props": {"kind": "ledger", "value": 8043, **p}}}
    beats = [g("a", 0), g("b", 150), g("c", 300)]
    assert repeated_cards({"fps": 30, "beats": beats})
    beats = [g("a", 0), g("b", 150, reprise=True), g("c", 300, reprise=True)]
    assert not repeated_cards({"fps": 30, "beats": beats})


def _planner_and_reprise(tmp_path):
    from studio.editorial.variety import load_rules
    from studio.planner.search import Planner
    from tests.test_shot_planner import _units
    inp, units = _units(tmp_path)
    P = Planner(inp, units, load_rules(), beam=2)
    first = next(c for cs in P.static for c in cs if c.asset and c.asset.startswith("photo:"))
    from studio.planner.moves import Cand
    rep = Cand("photo_print", "", "graphic", "photo_prop", {"src": "x", "reprise": True}, "reprise:" + first.asset, [],
               0.5, "a reprise", reprise=first.asset, reprise_words=())
    return P, units, first, rep


def test_a_reprise_needs_the_picture_shown_two_minutes_before(tmp_path):
    from studio.planner.search import Pick, State
    P, units, first, rep = _planner_and_reprise(tmp_path)
    late = next(u for u in units if u.start > units[0].start + 130)
    near = next(u for u in units if u.start > units[0].start + 30)
    assert "reprise" in P._hard_rest(State(), rep, late)                      # never shown: no reprise
    st = State(picks=(Pick(0, first, units[0].start, units[0].end),), used=frozenset({first.asset}))
    assert "reprise" not in P._hard_rest(st, rep, late)
    assert "reprise" in P._hard_rest(st, rep, near)                           # under two minutes
    st2 = State(picks=st.picks, used=st.used | {rep.asset})
    assert "reuse" in P._hard_rest(st2, rep, late)                            # one reprise per picture
    assert "reprise" not in P.RELAX_ORDER                                     # never relaxed


def test_the_story_binds_a_container_s_contents_and_a_stamp_s_subject_to_actors():
    from types import SimpleNamespace as NS
    from studio.planner.intent import story_bindings
    spec = {"elements": [{"id": "bayonne", "kind": "container", "label": "BAYONNE"},
                         {"id": "haupt", "kind": "token", "label": "HAUPT"},
                         {"id": "exchange", "kind": "token"},
                         {"id": "suspension", "kind": "stamp", "text": "SUSPENDED"}]}
    els = {"bayonne": NS(aliases=["bayonne"], spot=True), "haupt": NS(aliases=["haupt"], spot=True),
           "exchange": NS(aliases=["exchange"], spot=True), "suspension": NS(aliases=["suspended"], spot=False)}
    facts = [NS(claim="The custodian took weekly inventories of the oil tanks at Bayonne."),
             NS(claim="Ira Haupt & Co. was suspended by the New York Stock Exchange on November 20, 1963.")]
    inp = NS(diagram=NS(spec=spec, elements=els), facts=facts)
    # salad_back u045 "THE OIL TANKS" and u117 "A SUSPENDED FIRM" fell to weak cards: no alias named the actor
    assert story_bindings(inp) == {"bayonne": ["tanks"], "haupt": ["suspended"]}
