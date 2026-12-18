"""The front of the funnel (studio.ideation): signals, pairwise tournament, go/no-go, the hook contract the Story
Engine reads, and the gold-set eval."""
import json

import pytest

from studio.ideation import contract as K
from studio.ideation import signals as S
from studio.ideation.generate import clean, from_concepts, generate
from studio.ideation.schemas import CRITERIA, LLMVerdict, PackagedAngle, Thumbnail
from studio.ideation.stage import decide, hard_filter, rank, run
from studio.ideation.tournament import (Cassette, HeuristicJudge, LLMJudge, ReplayMiss, bradley_terry, pairings,
                                        run_tournament)
from studio.llm import FakeLLM
from studio.schemas.creative import Claim, Dossier, HookContract, PackagingConcept, Source

FACTS = [
    "In 1992 Hoover's UK arm offered two free return flights to anyone who spent at least 100 pounds on Hoover products.",
    "The cheapest qualifying vacuum cleaner cost about 119 pounds, less than the price of the flights.",
    "More than 200,000 customers flew on the promotion.",
    "The promotion cost the company an estimated 48 million pounds.",
    "Parent company Maytag dismissed three senior Hoover executives in 1993.",
]
CTX = S.Context(topic="Hoover's 1992 free flights promotion", facts=FACTS)


def pkg(title, promise, image="a vacuum cleaner on an airport baggage carousel", text="", click="", pid="P1", **kw):
    return PackagedAngle(id=pid, title=title, promise=promise, thumbnail=Thumbnail(image=image, text=text),
                         click_reason=click, **kw)


GOOD = pkg("The Vacuum Cleaner That Came With a Free Flight",
           "How a vacuum cleaner sale handed 200,000 people free flights and cost Hoover 48 million pounds.",
           text="£48 MILLION", pid="G")
BAD = pkg("Hoover's Free Flights Promotion Explained", "An overview of Hoover's 1992 promotion and what went wrong.",
          image="the Hoover logo next to a plane", text="1992", pid="B")


# ------------------------------------------------------------------------------------------------ signals

def test_numbers_are_read_at_their_scale():
    assert S.numbers("$4.6B rescue") == [4.6e9]
    assert S.numbers("£48 million") == [48e6]
    assert S.numbers("1.25M MILES") == [1.25e6]
    assert S.numbers("$170K CAP") == [170e3]
    assert S.numbers("12,150 cups for 25¢") == [12150, 25]
    assert S.supported(48e6, S.fact_numbers(FACTS))
    assert S.supported(200_000, S.fact_numbers(FACTS))
    assert S.supported(3, S.fact_numbers(FACTS))           # 'three senior executives'
    assert not S.supported(500_000, S.fact_numbers(FACTS))
    assert S.supported(1, [])                              # '25 to 1', 'for £1'


def test_payoff_gates_numbers_and_claims_the_research_lacks():
    lie = pkg("500,000 Free Flights, Paid For by a Vacuum", "Half a million people flew free.", text="£100 MILLION")
    sc = S.score(lie, CTX)
    assert any(g.startswith("payoff:") and "500000" in g for g in sc.gates)
    over = pkg("Hoover Knew and Covered It Up", "Executives secretly knew the promotion would fail and covered it up.")
    assert any("overclaims" in g for g in S.score(over, CTX).gates)
    assert not S.score(GOOD, CTX).gates


def test_payoff_respects_negated_facts():
    ctx = S.Context(topic="tulips", facts=["Historians found little evidence of widespread ruin or suicides.",
                                           "Prices collapsed in February 1637.", "Bulbs traded in taverns."])
    p = pkg("The Crash That Ended in Ruin", "Tulip mania drove merchants to ruin and suicide.", image="a tulip")
    assert any("contradicts" in g for g in S.score(p, ctx).gates)


def test_no_research_neither_rewards_nor_gates():
    sc = S.score(GOOD, S.Context(topic="x"))
    assert sc.scores["payoff"] == 0.5 and not [g for g in sc.gates if g.startswith("payoff")]


def test_demonetization():
    risky = pkg("Payday Lenders Are EVIL (She Wanted to Die)", "One viewer wanted to die.", image="a gun")
    sc = S.score(risky, CTX)
    assert sc.scores["demonetization"] < 0.5 and any(g.startswith("demonetization") for g in sc.gates)
    hype = pkg("SHOCKING!!! The INSANE Deal", "A deal.", image="a vacuum")
    assert any(g.startswith("demonetization") for g in S.score(hype, CTX).gates)
    assert S.score(GOOD, CTX).scores["demonetization"] == 1.0


def test_novelty_flags_templates_and_told_framings():
    sc = S.score(pkg("The Rise and Fall of Enron", "Enron's story.", image="a logo"), S.Context(topic="Enron"))
    assert sc.scores["novelty"] < 0.3
    assert any("template" in f for f in sc.flags)
    side = pkg("The Paperwork Freeze That Trapped Enron's Employees",
               "Employees were frozen out of their own 401(k)s.", image="a frozen filing cabinet")
    assert S.score(side, S.Context(topic="Enron")).scores["novelty"] > sc.scores["novelty"] + 0.3
    past = pkg("The Man Who Bought Forever Again", "x", image="y")
    assert any("past titles" in f for f in S.score(past, S.Context(topic="z")).flags)


def test_curiosity_prefers_a_gap_to_a_summary_and_flags_a_repeat():
    assert S.curiosity(GOOD)[0] > S.curiosity(BAD)[0]
    rep = pkg("He Tried to Buy a Fighter Jet From Pepsi", "p", text="FIGHTER JET FROM PEPSI")
    assert "thumbnail text repeats the title" in S.curiosity(rep)[1]


def test_concreteness_and_stakes():
    vague = pkg("The Marketing Mistake That Changed Everything", "How a mistake hurt a company.",
                image="a businessman with his head in his hands", text="HUGE MISTAKE")
    assert S.concreteness(GOOD)[0] > S.concreteness(vague)[0]
    mech = pkg("How Derivatives Amplify Losses", "Derivatives can amplify losses.", image="a diagram")
    who = pkg("The Free Flights That Cost Three Executives Their Jobs",
              "A promotion cost Hoover 48 million pounds and three executives their jobs.")
    assert S.stakes(who)[0] > S.stakes(mech)[0]


# ------------------------------------------------------------------------------------------------ tournament

def test_heuristic_judge_is_symmetric_and_gates_first():
    j = HeuristicJudge()
    assert j.compare(GOOD, BAD, CTX).winner == "A" and j.compare(BAD, GOOD, CTX).winner == "B"
    lie = GOOD.model_copy(update={"id": "L", "title": "500,000 Free Flights From a Vacuum"})
    v = j.compare(BAD, lie, CTX)
    assert v.winner == "A" and "gate" in v.reason
    assert set(v.criteria) == set(CRITERIA)


def test_bradley_terry_orders_a_transitive_chain():
    s = bradley_terry(3, [(0, 1, 1.0), (1, 2, 1.0), (0, 2, 1.0)])
    assert s[0] > s[1] > s[2] and abs(sum(s)) < 1e-6


def test_round_robin_and_swiss():
    assert len(pairings(5, 8, 1)) == 10
    sw = pairings(10, 8, 3, strengths=list(range(10)))
    flat = [i for p in sw for i in p]
    assert len(sw) == 5 and len(set(flat)) == 10
    cands = [pkg(f"Title {i}", "p", pid=f"P{i}") for i in range(10)]
    s, log = run_tournament(cands, HeuristicJudge(), CTX, rr_max=8)
    pairs = {(g["a"], g["b"]) for g in log}
    assert len(pairs) == len(log)          # Swiss never repeats a pairing
    assert len(s) == 10


def _verdict(w):
    return LLMVerdict(**{c: w for c in CRITERIA}, winner=w, reason="r").model_dump()


def test_llm_judge_reads_both_orders_and_replays(tmp_path):
    cas = tmp_path / "c.json"
    llm = FakeLLM({"ideation.judge": [_verdict("A"), _verdict("B")]})   # consistent: A, then (swapped) B
    j = LLMJudge(llm, "m", cassette=Cassette(cas))
    v = j.compare(GOOD, BAD, CTX)
    assert v.winner == "A" and v.criteria["curiosity"] == "A" and j.calls == 2
    j2 = LLMJudge(None, "m", cassette=Cassette(cas, replay_only=True))
    assert j2.compare(GOOD, BAD, CTX).winner == "A" and j2.replayed == 2 and j2.calls == 0
    with pytest.raises(ReplayMiss):
        LLMJudge(None, "other-model", cassette=Cassette(cas, replay_only=True)).compare(GOOD, BAD, CTX)


def test_llm_judge_position_bias_is_a_tie_and_code_gates_override():
    llm = FakeLLM({"ideation.judge": [_verdict("A"), _verdict("A")]})   # always picks the first shown
    v = LLMJudge(llm, "m", gates=False).compare(GOOD, BAD, CTX)
    assert v.winner == "tie" and v.criteria["stakes"] == "tie"
    lie = GOOD.model_copy(update={"id": "L", "title": "500,000 Free Flights From a Vacuum"})
    llm = FakeLLM({"ideation.judge": [_verdict("A"), _verdict("B")]})   # the judge prefers the lie
    v = LLMJudge(llm, "m").compare(lie, BAD, CTX)
    assert v.winner == "B" and "code gate" in v.reason


def test_llm_judge_records_a_runaway_answer_as_a_tie(tmp_path):
    class Runaway:
        def structured(self, **kw):
            raise RuntimeError("ideation.judge: hit max_tokens (8000 output tokens)")
    j = LLMJudge(Runaway(), "m", cassette=Cassette(tmp_path / "c.json"), gates=False)
    v = j.compare(GOOD, BAD, CTX)
    assert v.winner == "tie" and j.failed == 2 and j.calls == 4
    assert LLMJudge(None, "m", cassette=Cassette(tmp_path / "c.json", replay_only=True)).compare(GOOD, BAD, CTX).winner == "tie"


# ------------------------------------------------------------------------------------------------ stage

CANDS = [GOOD, BAD,
         pkg("The Free Flights That Cost Three Executives Their Jobs",
             "A promotion meant to clear vacuums cost Hoover 48 million pounds and three executives their jobs.",
             image="three empty office chairs facing a window with a plane overhead", text="FIRED", pid="P3"),
         pkg("500,000 Free Flights From One Vacuum", "Half a million people flew.", text="£100 MILLION", pid="P4")]


def test_rank_puts_the_gated_and_the_generic_last():
    ranked, log = rank(CANDS, CTX)
    ids = [r.candidate.id for r in ranked]
    assert ids[-1] == "P4" and ids.index("G") < ids.index("B")
    assert len(log) == 6 and all(r.games == 3 for r in ranked)


def test_rank_with_a_model_judge_reorders_only_the_top_k():
    # the model prefers whichever is shown second? no: it prefers P3 always (consistent in both orders)
    class Pref:
        name = "pref"

        def compare(self, a, b, ctx):
            from studio.ideation.schemas import Verdict
            w = "A" if a.id == "P3" else "B" if b.id == "P3" else "tie"
            return Verdict(winner=w)
    ranked, _ = rank(CANDS, CTX, Pref(), top_k=2)
    assert ranked[0].candidate.id == "P3"
    assert {r.candidate.id for r in ranked[:2]} == {"G", "P3"}


def test_decide():
    ranked, _ = rank(CANDS, CTX)
    d = decide(ranked, CTX)
    assert d.go and d.status == "GO"
    assert decide(ranked, S.Context(topic="x", facts=FACTS[:2])).status == "NO_GO"
    lies, _ = rank([CANDS[3]], CTX)
    assert decide(lies, CTX).status in ("NO_GO", "REPACKAGE") and not decide(lies, CTX).go


def test_hard_filter():
    assert hard_filter(GOOD) == []
    assert hard_filter(pkg("x" * 120, "p"))
    assert hard_filter(pkg("t", "p", text="one two three four five six"))


def test_run_writes_the_decision_and_the_contract(tmp_path):
    res = run("Hoover's 1992 free flights promotion", FACTS, tmp_path, cands=CANDS)
    assert res.decision.status == "GO" and res.contract
    for f in ("ideation.json", "ideation.md", "tournament.json", "hook_contract.json"):
        assert (tmp_path / f).exists()
    hc = HookContract.model_validate_json((tmp_path / "hook_contract.json").read_text())
    assert hc.payoff_by_s == 30 and hc.title == res.ranking[0].candidate.title and hc.promise_terms
    assert "PACKAGING CONTRACT" in (tmp_path / "ideation.md").read_text()


def test_generate_and_clean():
    llm = FakeLLM({"ideation.generate": [{"candidates": [
        GOOD.model_dump() | {"fact_ids": ["3", "F4"]}, GOOD.model_dump(), BAD.model_dump() | {"title": "  New  title "}]}]})
    out = generate(llm, CTX, n=3)
    assert [c.id for c in out] == ["P1", "P2"] and out[0].fact_ids == ["F3", "F4"] and out[1].title == "New title"
    assert "Write 3 packages" in llm.calls[0]["prompt"] and "F3. More than 200,000" in llm.calls[0]["prompt"]
    assert clean([]) == []


def test_coverage_from_saturation_feeds_novelty():
    from studio.ideation.generate import coverage_from_saturation
    from studio.script_engine.angle import ExistingWork, Saturation
    sat = Saturation(works=[ExistingWork(title="The Vacuum That Gave Away Flights", outlet="x", kind="youtube",
                                         url="u", views="1M", story="Hoover's free flights fiasco")],
                     default_story="a promotion that backfired", saturated=True, gaps=[])
    cov = coverage_from_saturation(sat)
    assert "The Vacuum That Gave Away Flights" in cov and "a promotion that backfired" in cov
    copy = pkg("The Vacuum That Gave Away Free Flights", "Hoover gave away flights.")
    assert S.score(copy, S.Context(topic="t", facts=FACTS, coverage=cov)).scores["novelty"] < \
        S.score(copy, S.Context(topic="t", facts=FACTS)).scores["novelty"] - 0.2


def test_from_concepts():
    c = PackagingConcept(idea_id="i", title="T", thumbnail_concept="img", thumbnail_text="TXT", promise="p")
    p = from_concepts([c])[0]
    assert (p.id, p.thumbnail.image, p.thumbnail.text) == ("C1", "img", "TXT")


# ------------------------------------------------------------------------------------------------ contract

def test_promise_terms_are_specific_words_not_numbers():
    terms = K.promise_terms(GOOD, FACTS)
    assert terms and all(not t[0].isdigit() for t in terms)
    assert "vacuum" in terms and "free" not in terms and "the" not in terms


def test_contract_for_uses_fact_ids_or_overlap():
    c = K.contract_for(GOOD.model_copy(update={"fact_ids": ["F3", "F4"]}), FACTS)
    assert c.payoff_facts == [FACTS[2], FACTS[3]]
    c2 = K.contract_for(GOOD, FACTS)
    assert FACTS[3] in c2.payoff_facts


def test_hook_problems_checks_the_first_thirty_seconds():
    c = K.contract_for(GOOD, FACTS)
    good_open = ("In nineteen ninety-two a vacuum cleaner came with two free flights. More than two hundred thousand "
                 "people took the deal, and Hoover paid for every seat. ") + "filler " * 200
    assert K.hook_problems(c, good_open) == []
    late = "filler " * 120 + "the vacuum cleaner flight promotion"
    probs = K.hook_problems(c, late)
    assert probs and "promise terms" in probs[0]


def test_brief_block_and_from_concept():
    c = K.contract_for(GOOD, FACTS)
    b = K.brief_block(c)
    assert GOOD.title in b and "30 s" in b and "Promise:" in b
    concept = PackagingConcept(idea_id="i", title=GOOD.title, thumbnail_concept=GOOD.thumbnail.image,
                               thumbnail_text="£48M", promise=GOOD.promise)
    dossier = Dossier(idea_id="i", summary="s", sources=[Source(id="s1", url="u", title="t")],
                      claims=[Claim(id=f"c{i}", text=t, source_ids=["s1"]) for i, t in enumerate(FACTS)])
    hc = K.from_concept(concept, dossier)
    assert hc.source == "writers_room" and hc.fact_ids and all(i.startswith("c") for i in hc.fact_ids)


def test_packaging_concept_carries_the_contract_and_reads_old_json():
    old = PackagingConcept.model_validate({"idea_id": "i", "title": "t", "thumbnail_concept": "x", "promise": "p"})
    assert old.hook_contract is None
    new = old.model_copy(update={"hook_contract": K.contract_for(GOOD, FACTS)})
    back = PackagingConcept.model_validate_json(new.model_dump_json())
    assert back.hook_contract.payoff_by_s == 30


# ------------------------------------------------------------------------------------------------ gold set + eval

def test_gold_set_is_well_formed():
    from studio.evals.ideation import load_gold, split
    ctxs, pairs = load_gold()
    assert len(pairs) >= 50 and len({p["id"] for p in pairs}) == len(pairs)
    assert {p["criterion"] for p in pairs} >= set(CRITERIA)
    assert {split(p["id"]) for p in pairs} == {"dev", "test"}
    for p in pairs:
        assert p["topic"] in ctxs and p["reason"]
        # the good side never shows a number its own research lacks (else the label teaches lying)
        g = S.score(p["good_pkg"], ctxs[p["topic"]])
        assert not [x for x in g.gates if x.startswith("payoff")], (p["id"], g.gates)


def test_ideation_suite_runs_offline_and_beats_the_legacy_rules():
    from studio.evals.ideation import run
    cases = {c.id: c.values() for c in run(rankers=("legacy", "offline"))}
    assert cases["gold_offline"]["accuracy"] >= 0.9
    assert cases["gold_offline"]["accuracy"] > cases["gold_legacy"]["accuracy"] + 0.2
    assert cases["gold_offline"]["unrecorded"] == 0


def test_recorded_model_rankers_replay_without_network():
    from studio.evals.ideation import RECORDED, run
    have = [k for k, p in RECORDED.items() if p.exists()]
    if not have:
        pytest.skip("no recorded model verdicts")
    cases = {c.id: c.values() for c in run(rankers=tuple(have))}
    for k, v in cases.items():
        assert v["unrecorded"] == 0, k
        if k.startswith("gold_"):
            assert v["accuracy"] > 0.5
    if "live_offline_vs_paid" in cases:
        assert cases["live_offline_vs_paid"]["decisive"] > 0


def test_cli_runs_offline_on_given_candidates(tmp_path):
    from studio.ideation.__main__ import main
    from studio.ideation.schemas import CandidateSet
    (tmp_path / "c.json").write_text(CandidateSet(candidates=CANDS).model_dump_json())
    (tmp_path / "f.json").write_text(json.dumps(FACTS))
    rc = main(["run", "--topic", "Hoover", "--facts", str(tmp_path / "f.json"), "--candidates",
               str(tmp_path / "c.json"), "--out", str(tmp_path / "o")])
    assert rc == 0 and (tmp_path / "o" / "hook_contract.json").exists()
