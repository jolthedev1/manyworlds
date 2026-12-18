"""Topic coverage on a new topic: question words are not anchors, and a many-part question may be answered by
several facts together (the salad-oil run stopped NEEDS_REPAIR over 49 good facts)."""
import re

from studio.script_engine import coverage as C

Q1 = C.TopicQuestion(id="Q1", question="Who did it and which firms fell?", anchors=[
    "who|mastermind|perpetrator", "American Express|AmEx", "Allied Crude|De Angelis", "brokerage|Ira Haupt"])
FACTS = [
    ("F01", "Anthony DeAngelis, president of Allied Crude, was indicted."),
    ("F10", "Ira Haupt & Co. advanced $37 million to Allied Crude against American Express warehouse receipts."),
    ("F90", "The weather in Bayonne was cold."),
]


def test_question_words_are_dropped_from_anchors():
    assert C.content_anchors(Q1) == ["American Express|AmEx", "Allied Crude|De Angelis", "brokerage|Ira Haupt"]
    only_meta = C.TopicQuestion(id="Q9", question="?", anchors=["who|how", "consequences|impact"])
    assert C.content_anchors(only_meta) == []
    assert C.check_facts(C.TopicQuestions(questions=[only_meta]), FACTS) == {"Q9": []}


def test_one_fact_holding_every_group_answers():
    assert C.check_facts(C.TopicQuestions(questions=[Q1]), FACTS)["Q1"] == ["F10"]


def test_facts_together_answer_a_many_part_question():
    q = C.TopicQuestion(id="Q5", question="What followed?", anchors=[
        "American Express|AmEx", "brokerage|Ira Haupt", "regulation|controls|oversight"])
    facts = [("A", "American Express shares fell a third after Ira Haupt failed."),
             ("B", "The scandal led to regulatory concern about futures concentration.")]
    assert C.check_facts(C.TopicQuestions(questions=[q]), facts)["Q5"] == ["A", "B"]
    # every group held, but no fact ties two together: not an answer, just words scattered over the research
    loose = [("A", "American Express."), ("B", "Ira Haupt."), ("C", "regulatory concern")]
    assert C.check_facts(C.TopicQuestions(questions=[q]), loose)["Q5"] == []


def test_four_part_question_needs_facts_that_each_tie_two_groups():
    q = C.TopicQuestion(id="Q4", question="?", anchors=["financing|loans", "receipt|receipts", "banks|lenders",
                                                         "futures|soybean oil"])
    weak = [("A", "loans"), ("B", "receipts"), ("C", "banks"), ("D", "futures")]
    assert C.check_facts(C.TopicQuestions(questions=[q]), weak)["Q4"] == []
    good = [("A", "Banks made loans to Allied."), ("B", "Receipts were margin for soybean oil futures.")]
    assert C.check_facts(C.TopicQuestions(questions=[q]), good)["Q4"] == ["A", "B"]


def test_term_matching_stems_and_joined_names():
    assert re.search(C.term_pattern("De Angelis"), "deangelis was")
    assert re.search(C.term_pattern("regulation"), "the regulatory concern")
    assert re.search(C.term_pattern("low income"), "lowest income")
    assert not re.search(C.term_pattern("price"), "precise")
