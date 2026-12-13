from studio import thumbnail_concepts as tc
from studio.llm import FakeLLM
from studio.schemas.packaging import CRITERIA, AudienceProposition, ThumbConcept

PROP = AudienceProposition(
    thesis="A retailer's loyalty scheme quietly became its most profitable bank.",
    audience="curious viewers of business explainers who like hidden-mechanism stories",
    promise="see the hidden bank inside a coffee chain",
    must_deliver=["balance chart", "store interior"], must_not_imply=["company bankruptcy collapse"],
    verified_figures=["$1.8 billion"])


def C(id, arch, prop, title, text="", route="generated", **kw):
    return dict(id=id, archetype=arch, proposition=prop, title=title, thumbnail_text=text, visual="one cup",
                asset_route=route, delivers_in_cut=kw.pop("cut", "balance chart at 2:10"), **kw)


CONCEPTS = [
    C("c1", "A02", "the chart reveals a bank hiding in plain sight", "The Coffee Chain That Became a Bank", "$1.8B",
      route="chart"),
    C("c2", "A09", "an impossible number held by customers", "Why Customers Lend This Company Billions", "$1.8B",
      route="typographic"),
    C("c3", "A10", "your coffee cup is secretly a deposit slip", "Your Latte Is a Loan", "DEPOSIT", route="generated"),
    C("c4", "A12", "the chain is collapsing into bankruptcy", "The Company Bankruptcy Collapse Nobody Saw", "",
      route="authentic_photo"),
    C("c5", "A07", "the document proving the chain is a bank", "The Coffee Chain That Became a Bank", "bank"),
    C("c6", "A01", "a giant cup towering over Wall Street", "How Coffee Outgrew a Real Bank", "", cut=""),
]


def score(cid, total_each=2, **over):
    return {"concept_id": cid, "scores": {k: over.get(k, total_each) for k in CRITERIA}}


def good_review(**kw):
    return {"scores": [score(c["id"]) for c in CONCEPTS], "favourite": "c3", **kw}


def test_code_checks_catch_dishonesty_overlap_and_missing_payoff():
    cs = {c["id"]: ThumbConcept(**c) for c in CONCEPTS}
    hard, flags = tc.check(cs["c4"], PROP)
    assert "truthfulness" in hard  # implies a collapse the video doesn't deliver
    hard, flags = tc.check(cs["c5"], PROP)
    assert any("repeats the title" in f for f in flags)
    hard, _ = tc.check(cs["c6"], PROP)
    assert "truthfulness" in hard  # nothing in the cut pays it off
    hard, flags = tc.check(ThumbConcept(**C("x", "A08", "p", "A real CEO reacts to the number", route="generated",
                                            real_person_likeness=True)), PROP)
    assert "feasibility" in hard


def test_staleness_flag_and_originality_cap():
    cs = [ThumbConcept(**c) for c in CONCEPTS[:3]]
    from studio.schemas.packaging import CriticReview
    r = tc.merge(CriticReview(**good_review()), cs, PROP, None, ["A10"])
    s3 = next(s for s in r.scores if s.concept_id == "c3")
    assert any("last 3 uploads" in f for f in s3.flags) and s3.scores["originality"] == 1


def test_run_shortlists_three_different_propositions_favourite_first():
    llm = FakeLLM({"packaging_concepts": [{"concepts": CONCEPTS}], "packaging_critic": [good_review()]})
    slate = tc.run(llm, PROP, video_id="v1")
    assert slate.verdict == "approve" and slate.rounds == 1
    assert slate.shortlist[0] == "c3"
    picked = [c for c in slate.concepts if c.id in slate.shortlist]
    assert len(picked) == 3
    assert len({tc.family(c.archetype) for c in picked}) == 3
    assert "c4" not in slate.shortlist and "c6" not in slate.shortlist  # hard fails from code
    assert "c5" not in slate.shortlist  # same proposition/title territory as c1, weaker
    # prompts carry the archetype vocabulary and the thesis
    assert "A15" in llm.calls[0]["prompt"] and PROP.thesis in llm.calls[0]["prompt"]


def test_critic_rejects_all_then_new_direction_round_then_escalation():
    weak = {"scores": [score(c["id"], 1) for c in CONCEPTS], "reject_all": True,
            "missing_proposition": "no concept shows stakes for the viewer", "suggested_archetypes": ["A08", "A18"]}
    llm = FakeLLM({"packaging_concepts": [{"concepts": CONCEPTS}, {"concepts": CONCEPTS}],
                   "packaging_critic": [weak, weak]})
    slate = tc.run(llm, PROP)
    assert slate.verdict == "reject_all" and slate.rounds == 2 and not slate.shortlist
    assert "stakes for the viewer" in llm.calls[2]["prompt"] and "A08" in llm.calls[2]["prompt"]


def test_escalate_when_thesis_cannot_be_packaged():
    llm = FakeLLM({"packaging_concepts": [{"concepts": CONCEPTS}],
                   "packaging_critic": [{"scores": [], "reject_all": True, "escalate_thesis": True}]})
    assert tc.run(llm, PROP).verdict == "escalate"


def test_paraphrased_propositions_never_both_shortlisted():
    twins = [C("a", "A02", "the chart shows the chain is secretly a bank", "Inside the Coffee Bank Machine", route="chart"),
             C("b", "A07", "the chain is secretly a bank, the chart shows", "Where Your Coffee Money Really Goes",
               route="document")]
    from studio.schemas.packaging import CriticReview
    cs = [ThumbConcept(**c) for c in twins]
    r = tc.merge(CriticReview(scores=[score("a"), score("b")]), cs, PROP, None, None)
    assert len(tc.shortlist(cs, r)) == 1


def test_asset_plans_route_to_existing_stages_and_require_ledger():
    for c in CONCEPTS:
        plan = tc.asset_plan(ThumbConcept(**c))
        assert plan["ledger_required"] and plan["stage"]
    assert tc.asset_plan(ThumbConcept(**CONCEPTS[0]))["stage"] == "graphics"


def test_archetype_catalogue_loads_all_families():
    ids = set(tc.archetypes())
    assert len(ids) == 20
    assert set().union(*tc.FAMILIES.values()) == ids


def test_unverified_figures_are_a_hard_fail_and_verified_ones_pass():
    c = ThumbConcept(**C("x", "A09", "absurd number", "Your Miles Matter More Than Your Ticket", "$22B vs $9B"))
    hard, flags = tc.check(c, PROP)
    assert "truthfulness" in hard and any("$22B" in f for f in flags)
    ok = PROP.model_copy(update={"verified_figures": ["$22 billion", "$9.0 billion"]})
    assert tc.check(c, ok)[0] == []
    year = ThumbConcept(**C("y", "A14", "then vs now", "What Changed at the Airline in 2020", ""))
    assert tc.check(year, PROP)[0] == []
