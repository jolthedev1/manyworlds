"""Choosing among the packager's concepts: local rule checks, then one editor pick among the survivors."""
from pathlib import Path

from studio.agents import creative
from studio.llm import FakeLLM
from studio.schemas.channel import ChannelBible
from studio.schemas.creative import IdeaCard, PackagingConcept

BIBLE = ChannelBible.model_validate_json(
    (Path(__file__).resolve().parent.parent / "fixtures" / "channel_business.json").read_text())
IDEA = IdeaCard.model_validate({"id": "i1", "channel": BIBLE.id, "working_title": "Airlines are banks", "premise": "p",
                                "format": "deep dive", "demand_score": 0.9, "novelty_score": 0.5, "fit_score": 0.9})


def c(title, text="", concept="a boarding pass printed like a credit card"):
    return PackagingConcept(idea_id="i1", title=title, thumbnail_concept=concept, thumbnail_text=text, promise="p")


def test_rule_checks():
    assert creative.concept_problems(c("Why Airlines Are Really Banks", "MILES = MONEY")) == []
    long = c("The Incredible Hidden Story Of How Every Major American Airline Quietly Became A Bank")
    assert any("characters" in p for p in creative.concept_problems(long))
    assert any("three words" in p for p in creative.concept_problems(c("Airlines are banks", "this is too many words")))
    assert any("repeats the title" in p for p in creative.concept_problems(c("Airlines Are Banks", "AIRLINES BANKS")))
    assert any("past video" in p for p in creative.concept_problems(c("Why airlines are banks"), ["Why Airlines Are Banks"]))


def test_single_survivor_needs_no_model():
    llm = FakeLLM({})  # any call would fail: there is no response for the judge
    concepts = [c("The Incredible Hidden Story Of How Every Major American Airline Quietly Became A Bank"),
                c("The $22 billion loyalty program", "NOT PLANES")]
    got, note = creative.choose_concept(llm, concepts, IDEA, BIBLE)
    assert got is concepts[1] and "1 dropped" in note


def test_editor_picks_among_survivors_and_failure_falls_back():
    concepts = [c("Airlines are banks", "MILES"), c("The loan backed by frequent flyers", "NOT PLANES"),
                c("Airlines are banks now", "too many words in here")]
    llm = FakeLLM({"packaging_judge": [{"index": 1, "why": "a concrete, surprising collateral"}]})
    got, note = creative.choose_concept(llm, concepts, IDEA, BIBLE)
    assert got is concepts[1] and "concrete" in note and "picked from 2" in note
    got, note = creative.choose_concept(FakeLLM({}), concepts, IDEA, BIBLE)
    assert got is concepts[0] and "judge unavailable" in note
