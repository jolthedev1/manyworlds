"""The ellipsis check: a reversal after a linking verb is not dangling; a bare 'It isn't.' after no copula is."""
from studio.story import harm as H
from studio.story.schemas import DirectedScriptV4, DirectedSentence


def _s(*vs):
    vs = ("Allied Crude sold oil in Bayonne.",) + vs  # a real first sentence, so only the ellipsis is under test
    return DirectedScriptV4(story_id="x", title="t", promise="p", sentences=[
        DirectedSentence(id=f"P01.s{i}", t_start=i, t_end=i + 1, vo=v, display=v, beat="P01", sequence="Q1")
        for i, v in enumerate(vs)])


def test_reversal_after_a_linking_verb_is_not_dangling():
    assert H.dangling(_s("It looks like bookkeeping.", "It isn't.")) == []
    assert H.dangling(_s("It's a rule about books.", "It isn't.")) == []
    assert H.dangling(_s("He paid in full.", "He did.")) == []
    assert H.dangling(_s("They'd signed it.", "They had.")) == []


def test_ellipsis_with_nothing_to_lean_on_is_still_caught():
    assert H.dangling(_s("The money went to Bayonne.", "It isn't."))
    assert H.dangling(_s("The money went to Bayonne.", "They had."))
