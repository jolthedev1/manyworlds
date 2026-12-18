"""Story-shape checks (studio.story.shape): the salad-oil critique's failures, caught in code for every topic.

The salad-oil v1 script (docs/audit/critiques/salad_oil_v1_script.txt) must trip every one of the nine failures
the critique lists; the ep02 champion (examples/ep02_aairpass/script_lab/final.txt) must pass the ones that veto.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from studio.story import architect as A
from studio.story import facts as F
from studio.story import shape as S
from studio.story import writing as W

ROOT = Path(__file__).resolve().parents[1]
V1 = ROOT / "docs" / "audit" / "critiques" / "salad_oil_v1_script.txt"
FACTS = ROOT / "fixtures" / "evals" / "script" / "salad_oil_v1" / "facts.json"
CHAMP = ROOT / "examples" / "ep02_aairpass" / "script_lab" / "final.txt"


@pytest.fixture(scope="module")
def fs():
    return F.load(FACTS)


@pytest.fixture(scope="module")
def v1_findings(fs):
    return S.check(V1.read_text(), **S.inputs(None, fs))


def rules(found):
    return {f.rule for f in found}


# ---------------------------------------------------------------- numbers and the checklist

def test_spoken_value():
    assert S.spoken_value("one hundred and thirty-six million") == 136e6
    assert S.spoken_value("eight thousand and forty-three") == 8043
    assert S.spoken_value("seven hundred fifty thousand") == 750e3
    assert S.spoken_value("salad") is None
    assert [m["value"] for m in S.money_figures("It sold for six million dollars, about four cents a dollar.")] == [6e6, 0.04]
    assert [m["value"] for m in S.digit_money("$136,000,000 and $82 million and $39-million")] == [136e6, 82e6, 39e6]


def test_cold_open_checklist():
    score, got = S.cold_open(V1.read_text())
    assert score == 4 and not got["money"] and not got["date"]   # the critique: no money, no year
    score, got = S.cold_open(CHAMP.read_text())
    assert score >= 5 and got["person"] == "Steve Rothstein" and got["date"]
    good = ("In November nineteen sixty-three, a man from American Express walked the Bayonne tank farm and counted "
            "the salad oil. His count became a hundred and thirty-six million dollars of paper. Where was the oil?")
    assert S.cold_open(good)[0] == 6


def test_hook_selection_by_checklist():
    assert W.keep_cold_opens({"a": 6, "b": 5, "c": 3}) == {"a", "b"}
    assert W.keep_cold_opens({"a": 4, "b": 3, "c": 3}) == {"a", "b", "c"}   # fewer than two pass: the best ones
    assert W.keep_cold_opens({"a": 4, "b": 4, "c": 2}) == {"a", "b"}
    assert W.cold_open_problems(V1.read_text()) and not W.cold_open_problems(CHAMP.read_text())


# ---------------------------------------------------------------- the nine failures of salad-oil v1

def test_v1_wrong_spine(v1_findings):
    assert "spine" in rules(v1_findings)


def test_v1_best_material_buried(v1_findings):
    msg = next(f.msg for f in v1_findings if f.rule == "opening_contrast")
    assert "$136 million" in msg and "$6 million" in msg and "paragraph 20" in msg
    assert "opening_mechanism" in rules(v1_findings)


def test_v1_cold_open(v1_findings):
    assert "cold_open" in rules(v1_findings)


def test_v1_teases(v1_findings):
    t = [f for f in v1_findings if f.rule == "tease"]
    assert t and all("eight thousand and forty-three" in f.msg for f in t)


def test_v1_friday_and_motifs(v1_findings):
    rep = " ".join(f.msg for f in v1_findings if f.rule == "repetition")
    assert "'friday' is said 8 times" in rep and "eight thousand and forty-three" in rep


def test_v1_recaps(v1_findings):
    assert sum(f.rule == "recap" for f in v1_findings) >= 3
    assert any("Everything, then" in f.text for f in v1_findings if f.rule == "recap")


def test_v1_number_fog(v1_findings):
    assert any(f.rule == "new_figures" for f in v1_findings)
    c = next(f.msg for f in v1_findings if f.rule == "figure_conflict" and "receipts" in f.msg)
    assert "$136 million" in c and "$82 million" in c


def test_v1_entity_confusion(v1_findings):
    e = next(f for f in v1_findings if f.rule == "entity_label")
    assert "exchange" in e.msg and "commodity" in e.msg and "stock" in e.msg


def test_v1_ending(v1_findings):
    end = [f.msg for f in v1_findings if f.rule == "ending"]
    assert any("$750,000" in m for m in end) and any("custodian" in m for m in end)


def test_champion_passes_the_veto_and_the_open():
    found = S.check(CHAMP.read_text())
    assert not [f for f in found if f.rule in S.VETO]
    assert not rules(found) & {"cold_open", "opening_contrast", "tease", "ending", "spine", "entity_label"}


def test_passages_have_no_ending_to_judge():
    short = "\n\n".join(["Steve Rothstein walked up to the counter in Chicago in two thousand eight."] * 3)
    assert not [f for f in S.check(short) if f.rule == "ending"]


# ---------------------------------------------------------------- the fact-sheet side

def test_quotes_and_conflicts_reach_the_fact_sheet(fs):
    assert "McLarney" in fs.facts["F32"].quote and len(fs.conflicts) == 3
    block = fs.prompt_block()
    assert "maze of pipes" in block and "WHERE SOURCES DISAGREE" in block


def test_salience_harvest(fs):
    sal = " ".join(s.text for s in S.salience(fs))
    for want in ("McLarney", "Tino", "maze of pipes", "20 thousand customers", "more than 100 tanks"):
        assert want in sal, want


def test_contrasts_mechanisms_conflicts(fs):
    c = S.contrasts(fs)[0]
    assert (c.big, c.small) == (136e6, 6e6) and c.facts == ["F25", "F26"]
    assert S.mechanisms(fs)[0][0] == "F17"   # secondary, and still the most visual: never demoted
    vc = dict(S.value_conflicts(fs))
    assert {round(v) for v, _ in vc["receipts"]} >= {136_000_000, 82_000_000}
    block = S.brief_block(fs)
    assert "STARKEST CONTRASTS" in block and "VALUES THAT DISAGREE" in block


def test_lookalikes():
    t = "The Stock Exchange suspended Haupt. On the commodity exchange, Allied bought. The exchange's records show it."
    assert S.lookalikes(t) == {"exchange": {"stock", "commodity"}}
    assert S.check_entities(S.Script(t))


def test_protagonist_material(fs):
    pm = S.protagonist_material(fs)
    assert "McLarney" in pm["people"] and "custodian" in pm["roles"]
    assert S.material_gaps({"people": {"X": ["F1"]}, "quotes": [], "roles": []})
    assert S.institutional("New York Stock Exchange") and S.institutional("Ira Haupt & Co.")
    assert not S.institutional("Steve Rothstein")


# ---------------------------------------------------------------- the architect

def _arch(fs, **kw):
    from studio.story.schemas import Architecture
    base = Architecture.model_validate_json(
        (ROOT / "fixtures" / "evals" / "script" / "champion_ep02" / "architecture.json").read_text())
    return base.model_copy(update=kw)


def test_architect_shape_problems(fs):
    a = _arch(fs)
    prot = a.protagonist()
    inst = a.model_copy(update={"characters": [c.model_copy(update={"name": "New York Stock Exchange"})
                                               if c is prot else c for c in a.characters]})
    probs = A.shape_problems(inst, fs)
    assert any("is an institution" in p for p in probs)
    assert any("no `contrast`" in p for p in probs) and any("no `mechanism`" in p for p in probs)
    assert any("no `canonical`" in p for p in probs)
    ok = inst.model_copy(update={"person_note": "the record names no one", "contrast": "$136 million against $6 million [F25, F26]",
                                 "mechanism": "water-filled tanks [F17]", "mechanism_words": ["water"],
                                 "canonical": ["receipts: $136 million [F25]"]})
    probs = A.shape_problems(ok, fs)
    assert not any("institution" in p for p in probs)
    assert any("does not hold the contrast" in p for p in probs)          # Q1 of the ep02 design has no such figures
    assert any("does not show the mechanism" in p for p in probs)


def test_carry_through_lets_a_person_carry_an_institutions_angle(fs):
    a = _arch(fs)
    prot = a.protagonist()
    from studio.story.schemas import Character
    nyse = Character(name="New York Stock Exchange", aliases=["the Stock Exchange"], role="supporting", function="arena",
                     want="", need="", pressure="", interiority=[], facts=[])
    a2 = a.model_copy(update={"characters": [*a.characters, nyse]})
    assert not A.carry_through("architecture", "New York Stock Exchange", arch=a2)
    assert A.carry_through("architecture", "New York Stock Exchange", arch=a)   # the institution left the cast
    assert prot is not None
    assert "give the spine to the PERSON" in A.protagonist_line("New York Stock Exchange")


def test_ending_problems_person_and_smallest_figure():
    p = W.ending_problems("In nineteen seventy-two, one part ended for seven hundred fifty thousand dollars.",
                          "On Fridays a custodian counted the tanks.", person="custodian",
                          values=[136e6, 6e6, 750e3, 20e6])
    assert any("opening's person" in x for x in p) and any("smallest money figure" in x for x in p)


def test_embargo_may_not_hide_the_contrast(fs):
    """The live salad-oil design embargoed '$6M of oil against $136M of paper' until 7:10; that is now a repair."""
    from studio.story.schemas import Embargo
    a = _arch(fs)
    em = Embargo(what="The $6M of oil against $136M of paper", not_before_s=430, anchor_terms=["six million", "136"])
    probs = A.shape_problems(a.model_copy(update={"embargo": [*a.embargo, em]}), fs)
    assert any("embargo holds back" in p for p in probs)
    assert not any("embargo holds back" in p for p in A.shape_problems(a, fs))


def test_people_are_people_and_one_person_is_one_key():
    """Was (salad-oil v2 research): 'Harbor Tank', 'Storage Companv' (an OCR'd 'Company') and 'Continental Illinois'
    counted as named people, and 'De Angelis' / 'DeAngelis' as two, so the protagonist minimum looked met."""
    from studio.story.shape import _people, person_key
    t = ("Allied Crude held oil in tanks operated by American Express Field Warehousing and the Harbor Tank Storage "
         "Companv. Brokers borrowed from Chase Manhattan and Continental Illinois. Staff kept close ties to De Angelis.")
    got = {person_key(n) for n in _people(t)}
    assert got == {"DeAngelis"}, got
    assert person_key("Mr. DeAngelis") == person_key("Anthony DeAngelis") == "DeAngelis"
