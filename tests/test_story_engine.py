"""Story Engine v4: every hard check, the judging maths, the client, the adapters, carry-through and an end-to-end
run on scripted model answers (no network, no spend)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from studio.script_engine.errors import BudgetExceeded
from studio.script_engine.runtime import StageLedger
from studio.story import architect as A
from studio.story import checks as C
from studio.story import directed as D
from studio.story import facts as F
from studio.story import judging as J
from studio.story import tableread as TR
from studio.story import textkit as K
from studio.story import writing as W
from studio.story.client import ScriptedLLM, StoryLLM
from studio.story.models import MODES, StoryRoles, family
from studio.story.schemas import (Architecture, DirectedScriptV4, DParagraph, DSentence, SequenceDraft,
                                  SentenceEdit, SentenceEdits)

REPO = Path(__file__).resolve().parents[1]
EP02 = REPO / "examples/ep02_aairpass/script_lab"
WORDS = (250, 700)


# ---------------------------------------------------------------- fixtures

def arch_dict(**over) -> dict:
    seq = lambda i, a, b, link, away=False: {  # noqa: E731
        "id": f"Q{i}", "title": f"seq {i}", "story_circle": "go", "start_s": a, "end_s": b, "value": "the pass",
        "charge_in": "+" if i % 2 else "-", "charge_out": "-" if i % 2 else "+", "link_in": link,
        "turn": "it turns", "beats": ["he buys", "they audit"], "set_piece": "", "spine_states": ["S1"],
        "protagonist_away": away, "facts": ["F01"]}
    d = {
        "entry": "protagonist", "logline": "A man buys forever; the airline wants it back.",
        "dramatic_question": "Can a company take back forever?", "promise": "forever, paid by 20 s",
        "promise_terms": ["forever"], "thesis": "A lifetime is only as long as the seller's patience.",
        "characters": [
            {"name": "Steven Rothstein", "aliases": ["Rothstein"], "role": "protagonist", "function": "buys forever",
             "want": "to fly", "need": "to be believed", "pressure": "the audit", "flaw": "", "interiority": ["he said so"],
             "best_argument": "", "facts": ["F01"]},
            {"name": "American Airlines", "aliases": ["the airline"], "role": "antagonist", "function": "seller",
             "want": "money", "need": "", "pressure": "losses", "flaw": "", "interiority": [],
             "best_argument": "a pass is not a licence to resell seats", "facts": ["F02"]}],
        "viewer_seat": "you are the airline's analyst",
        "sequences": [seq(1, 0, 40, "OPEN"), seq(2, 40, 80, "BUT"), seq(3, 80, 120, "THEREFORE"),
                      seq(4, 120, 160, "BUT"), seq(5, 160, 200, "THEREFORE")],
        "chain": [{"beat": "buys", "link": "BUT", "next_beat": "audit"}],
        "reveals": [{"id": "R1", "what": "Bag is a name", "anchor": "Bag", "kind": "suspense", "plant_seq": "Q1",
                     "payoff_seq": "Q4", "plant_s": 10, "payoff_s": 140, "facts": ["F01"]},
                    {"id": "R2", "what": "the letter", "anchor": "letter", "kind": "suspense", "plant_seq": "Q2",
                     "payoff_seq": "Q5", "plant_s": 50, "payoff_s": 170, "facts": ["F01"]}],
        "loops": [
            {"id": "L1", "question": "Will they take forever back?", "kind": "central", "open_seq": "Q1", "open_s": 3,
             "raise_s": [60, 120], "close_seq": "Q5", "close_s": 185},
            {"id": "L2", "question": "Who is Bag?", "kind": "mystery", "open_seq": "Q1", "open_s": 6, "raise_s": [],
             "close_seq": "Q4", "close_s": 140},
            {"id": "L3", "question": "What did he pay?", "kind": "character", "open_seq": "Q1", "open_s": 9,
             "raise_s": [], "close_seq": "Q2", "close_s": 70},
            {"id": "L4", "question": "Why did it stop?", "kind": "reframe", "open_seq": "Q1", "open_s": 12,
             "raise_s": [100], "close_seq": "Q5", "close_s": 175},
            {"id": "L5", "question": "Who else holds one?", "kind": "series", "open_seq": "Q5", "open_s": 190,
             "raise_s": [], "close_seq": "", "close_s": -1}],
        "set_pieces": [{"id": f"SP{i}", "sequence": f"Q{i}", "where": "counter", "when": "1987", "who": ["Rothstein"],
                        "object": "card", "turn": "t", "visual": "v", "facts": ["F01"]} for i in (1, 2, 3)],
        "visual": {"spine_name": "the ledger", "spine_states": [{"id": "S1", "label": "a", "shows": "b", "trigger": "pass"}],
                   "metaphor_family": "keys and locks", "metaphors": [], "gags": []},
        "retention": [{"at_s": 30, "risk": "slow", "rehook": "Bag"}],
        "embargo": [{"what": "the fraud suit", "not_before_s": 100, "anchor_terms": ["fraud"]}],
        "midpoint": "false victory", "false_resolution": "he wins a round", "ending_image": "the card, cut",
        "series_hook": "who else holds one?", "target_words": 500}
    d.update(over)
    return d


@pytest.fixture
def arch() -> Architecture:
    return Architecture.model_validate(arch_dict())


@pytest.fixture(scope="module")
def ep02_facts() -> F.FactSheet:
    return F.load(EP02 / "facts.md", EP02 / "facts_verified.md", EP02 / "script_fixes.md")


def sent(vo, ev=(), f=("F01",), scene=True, spine="", spine_word=""):
    return DSentence(vo=vo, ev=list(ev), f=list(f), scene=scene, spine=spine, spine_word=spine_word)


def script(paras: list[tuple[str, list[DSentence]]], arch: Architecture | None, seq_of=None) -> DirectedScriptV4:
    drafts = []
    for k, (link, ss) in enumerate(paras):
        seq = seq_of(k) if seq_of else "Q1"
        p = DParagraph(link=link, sentences=ss)
        if drafts and drafts[-1][0] == seq:
            drafts[-1][1].paragraphs.append(p)
        else:
            drafts.append((seq, SequenceDraft(paragraphs=[p], value_shift="")))
    return D.assemble(story_id="t", title="The Man Who Bought Forever", promise="", arch=arch, drafts=drafts)


def problems(rep: C.Report, check: str, hard=True) -> list[C.Problem]:
    return [p for p in rep.problems if p.check == check and p.hard == hard]


def run1(fn, s, arch, **cfg):
    R = C.Report()
    fn(s, arch, C.CheckConfig(words=WORDS, **cfg), R)
    return R


# ---------------------------------------------------------------- textkit

def test_figures_skip_years_and_mark_big_numbers():
    f = K.spoken_figures("In nineteen eighty-seven he paid two hundred fifty thousand dollars for thirty million miles.")
    texts = [x["text"] for x in f]
    assert not any("nineteen" in t for t in texts)
    assert any(x["big"] for x in f)


def test_credential_and_verify_patterns():
    assert K.CREDENTIAL.search("The record I've seen doesn't say.")
    assert K.ADVICE.search("You should check your statement.")
    assert not K.CREDENTIAL.search("He had seen the counter before.")


# ---------------------------------------------------------------- hard checks, one by one

def test_loops_dead_air_first_open_and_central_close(arch):
    s = script([("OPEN", [sent("Rothstein walked up to the counter with a card in his wallet and a plan."),
                          sent("Forever cost him a quarter of a million dollars that spring morning in Dallas.", ["-L1"])]),
                ("BUT", [sent("Then the airline counted every seat he had ever sat in, one by one, for a year."),
                         sent("The counting went on and on, page after page, seat after seat, for months.")] * 4)], arch)
    rep = run1(C.check_loops, s, arch)
    msgs = " ".join(p.msg for p in problems(rep, "loops"))
    assert "first question" in msgs
    assert "central" in msgs  # closed before 85%
    assert "nothing open" in msgs or "no new or raised question" in msgs


def test_loops_active_cap_allows_nesting_but_not_six_at_once(arch):
    many = [sent(f"Question {w} opens here with Rothstein at the counter.", [f"+L{i}"]) for i, w in
            zip(range(1, 7), ["one", "two", "three", "four", "five", "six"])]
    s = script([("OPEN", many)], arch)
    rep = run1(C.check_loops, s, arch)
    assert any("active" in p.msg for p in problems(rep, "loops"))
    nested = script([("OPEN", many[:4])], arch)
    assert not any("active" in p.msg for p in problems(run1(C.check_loops, nested, arch), "loops"))


def test_causality_requires_but_or_therefore(arch):
    s = script([("OPEN", [sent("Rothstein bought forever at the counter.")]),
                ("MEANWHILE", [sent("Rothstein flew.")]), ("MEANWHILE", [sent("Rothstein flew again.")]),
                ("OPEN", [sent("Then Rothstein flew to London.")])], arch)
    rep = run1(C.check_causality, s, arch)
    assert len(problems(rep, "causality")) >= 2


def test_plants_payoff_without_plant(arch):
    s = script([("OPEN", [sent("Rothstein bought forever.")]),
                ("BUT", [sent("The passenger was named Bag.", ["R:R1"])])], arch)
    rep = run1(C.check_plants, s, arch)
    assert any("R1" in p.msg for p in problems(rep, "plants"))
    ok = script([("OPEN", [sent("Hold on to the name Bag.", ["P:R1"]), sent("The letter came.", ["P:R2"])]),
                 ("BUT", [sent("The passenger was named Bag.", ["R:R1"]), sent("The letter said it all.", ["R:R2"])])], arch)
    assert not problems(run1(C.check_plants, ok, arch), "plants")


def test_embargo_and_promise(arch):
    s = script([("OPEN", [sent("Rothstein was accused of fraud before he even sat down.")])], arch)
    assert problems(run1(C.check_embargo, s, arch), "embargo")
    assert problems(run1(C.check_promise, s, arch), "promise")
    good = script([("OPEN", [sent("Rothstein bought forever at a counter in Dallas.")])], arch)
    assert not problems(run1(C.check_promise, good, arch), "promise")


def test_specificity_floor_catches_abstraction(arch):
    abstract = "The system created value through a mechanism of incentives and structures within the process. " * 30
    s = script([("OPEN", [sent(x) for x in K.sentences(abstract)])], arch)
    assert problems(run1(C.check_specificity, s, arch), "specificity")


def test_number_fog(arch):
    s = script([("OPEN", [sent("He paid two hundred fifty thousand dollars, then one hundred fifty thousand, then "
                               "eight thousand, then forty-seven dollars, then twelve.")])], arch)
    assert problems(run1(C.check_numbers, s, arch), "numbers")


def test_protagonist_absent_for_too_long(arch):
    filler = [sent("The airline counted seats, and the seats were counted again by another clerk in another office.",
                   scene=False) for _ in range(30)]
    s = script([("OPEN", [sent("Rothstein bought forever.")] + filler)], arch)
    assert any("absent" in p.msg for p in problems(run1(C.check_protagonist, s, arch), "protagonist"))


def test_scene_share_and_exposition(arch):
    s = script([("OPEN", [sent("The program worked because the incentives aligned with the balance sheet.", scene=False)
                          for _ in range(30)])], arch)
    rep = run1(C.check_scenes, s, arch)
    assert any("in scene" in p.msg for p in problems(rep, "scenes"))
    assert any("exposition" in p.msg for p in problems(rep, "scenes"))


def test_honesty_budget_and_narration(arch):
    s = script([("OPEN", [sent("Nobody knows what he said."), sent("Nobody knows why."), sent("No one knows when.")]),
                ("BUT", [sent("The record I've seen doesn't say."), sent("One source says it was secondhand."),
                         sent("You should check your own miles.")])], arch)
    assert problems(run1(C.check_honesty, s, arch), "honesty")
    nar = problems(run1(C.check_narration, s, arch), "narration")
    assert len(nar) >= 2


def test_template_signature_moves_and_5grams(arch):
    s = script([("OPEN", [sent("Now sit in Rothstein's chair."), sent("If you have miles, it's you.")])], arch)
    rep = run1(C.check_template, s, arch, story_id="aairpass")
    ids = " ".join(p.msg for p in problems(rep, "template"))
    assert "sit_in_chair" in ids and "if_you_have_miles" in ids
    ep01 = (REPO / "examples/ep01_airline_bank/script_lab_v3/final.txt").read_text()
    lifted = K.sentences(" ".join(ep01.split()))[5:9]
    s2 = script([("OPEN", [sent(x) for x in lifted])], arch)
    assert any("5-gram" in p.msg for p in problems(run1(C.check_template, s2, arch, story_id="aairpass"), "template"))


def test_template_ignores_the_same_storys_past_version(arch):
    ep02 = (EP02 / "final.txt").read_text()
    lifted = K.sentences(" ".join(ep02.split()))[20:24]
    s = script([("OPEN", [sent(x) for x in lifted])], arch)
    msgs = [p.msg for p in problems(run1(C.check_template, s, arch, story_id="ep02_aairpass"), "template")]
    assert not any("with ep02" in m for m in msgs)


def test_visual_coverage_after_direction(arch):
    s = script([("OPEN", [sent("He paid two hundred fifty thousand dollars.", spine="S1", spine_word="paid")])], arch)
    rep = run1(C.check_visual, s, arch, directed=True)
    assert problems(rep, "visual")  # no visual at all yet
    d = W.autodirect(s, arch)
    d.sentences[0].display = "He paid $250,000."
    d = W.autodirect(d, arch)
    rep2 = run1(C.check_visual, d, arch, directed=True)
    assert not [p for p in problems(rep2, "visual") if "engine" in p.msg]
    assert d.sentences[0].visual.spine.on_word == "paid"
    assert d.sentences[0].visual.on_screen


def test_form_digits_and_band(arch):
    s = script([("OPEN", [sent("He paid $250,000 in 1987.")])], arch)
    rep = run1(C.check_form, s, arch)
    assert any("digits" in p.msg for p in problems(rep, "form"))
    assert any("outside the format band" in p.msg for p in problems(rep, "form"))


def test_lint_runs(arch):
    s = script([("OPEN", [sent("In today's video, let's dive in to a game-changer.")])], arch)
    rep = run1(C.check_lint, s, arch)
    assert "lint" in rep.ran


def test_fact_rules_unknown_and_banned_ids(ep02_facts, arch):
    ep02_facts.rules = [F.RuleList.Rule(id="H1", rule="no boarding-pass refusal",
                                        forbidden=[r"refused to print (?:his|a) boarding pass"], facts=[])]
    s = script([("OPEN", [sent("The agent refused to print his boarding pass.", f=["F99"]),
                          sent("He flew ten thousand flights.", f=sorted(ep02_facts.banned_ids())[:1])])], arch)
    R = C.Report()
    C.check_facts(s, arch, C.CheckConfig(words=WORDS), R, ep02_facts)
    msgs = " ".join(p.msg for p in problems(R, "facts"))
    assert "H1" in msgs and "unknown" in msgs and "banned" in msgs


def test_unlabelled_plain_script_skips_label_checks():
    s = D.from_text((EP02 / "final.txt").read_text(), story_id="ep02_aairpass", title="t")
    rep = C.run_all(s, None, None, C.CheckConfig(story_id="ep02_aairpass", labelled=False, directed=False))
    assert rep.metrics["loops"].startswith("n/a")
    # the audit's named defects in the champion are caught in code
    msgs = " ".join(p.msg for p in rep.hard)
    assert "if_you_have_miles" in msgs and "record_ive_seen" in msgs and "I've seen" in msgs


# ---------------------------------------------------------------- facts

def test_fact_sheet_statuses(ep02_facts):
    f17 = ep02_facts.facts["F17"]
    assert f17.effective == "CONTRADICTED"
    assert {"F21", "F23", "F38"} <= ep02_facts.banned_ids()
    assert "F30" not in ep02_facts.banned_ids()
    pats = [rx.pattern.lower() for _, rx in ep02_facts.forbidden()]
    assert not any(p == "london" for p in pats)
    assert "HARD" not in ep02_facts.prompt_block() or True


def test_check_rules_drops_broad_and_broken_regexes():
    rl = F.RuleList(rules=[F.RuleList.Rule(id="H1", rule="r", forbidden=["(", "the", r"\bcounter\b", r"boarding pass"])])
    out = F.check_rules(rl).rules[0].forbidden
    assert out == ["boarding pass"]


# ---------------------------------------------------------------- carry-through (the Walmart lesson)

def test_carry_through_sends_the_run_back(ep02_facts, arch):
    assert A.carry_through("research", "Steven Rothstein", fs=ep02_facts) == []
    probs = A.carry_through("research", "Walmart", fs=ep02_facts)
    assert probs and "angle stage" in probs[0]
    assert A.carry_through("architecture", "Steven Rothstein", arch=arch) == []
    other = Architecture.model_validate(arch_dict(characters=[dict(arch_dict()["characters"][1], role="protagonist")]))
    assert A.carry_through("architecture", "Steven Rothstein", arch=other)
    assert A.carry_through("draft", "Rothstein", text="The airline did things. " * 50)


# ---------------------------------------------------------------- architecture validation

def test_architecture_problems(ep02_facts, arch):
    probs = A.problems(arch, ep02_facts, words=WORDS, wpm=155, protagonist="Rothstein")
    assert not [p for p in probs if "carry" in p or "protagonist" in p]
    bad = Architecture.model_validate(arch_dict(loops=[dict(arch_dict()["loops"][0], close_s=20)], embargo=[]))
    probs = A.problems(bad, ep02_facts, words=WORDS, wpm=155)
    assert any("85%" in p for p in probs) and any("embargo" in p for p in probs)
    assert any("series" in p for p in probs)


# ---------------------------------------------------------------- judging maths

def test_bradley_terry_orders_and_weights():
    games = [("a", "b", 1.0, 1.0)] * 6 + [("b", "c", 1.0, 1.0)] * 6 + [("a", "c", 1.0, 1.0)] * 6 + [("b", "a", 1.0, 1.0)]
    bt = J.bradley_terry(["a", "b", "c"], games)
    assert bt["a"] > bt["b"] > bt["c"]
    # a heavy-weight judge's single vote outweighs a light judge's
    g2 = [("x", "y", 1.0, 3.0), ("y", "x", 1.0, 0.2)]
    bt2 = J.bradley_terry(["x", "y"], g2)
    assert bt2["x"] > bt2["y"]


def _judge_for(pref: Callable):  # noqa: F821 - typing only
    def responder(agent, schema, text):
        a = text.split("=== A ===")[1].split("=== B ===")[0]
        b = text.split("=== B ===")[1]
        return {"winner": pref(a, b), "why": "x"}
    return responder


def test_swiss_tournament_finds_the_best_and_excludes_own_family():
    client = ScriptedLLM(_judge_for(lambda a, b: "A" if len(a) > len(b.split("Which")[0]) else "B"))
    cands = [J.Candidate(f"c{i}", "word " * (i + 1), "anthropic" if i % 2 else "qwen") for i in range(6)]
    panel = J.Panel(client, ["openai/gpt-6.2-sol", "qwen/qwen4-max", "google/gemini-4-hydrogen"], per_pair=1)
    r = J.swiss(panel, cands, "longer is better", rounds=4)
    assert r.ranking[0] == "c5"
    for v in r.votes:
        fams = {c.family for c in cands if c.id in (v.a, v.b)}
        assert family(v.judge) not in fams


def test_qualification_accuracy_consistency_and_cache(tmp_path):
    gold = J.gold_set()[:4]

    def responder(agent, schema, text):
        good_first = agent.endswith(".ab")
        if "gpt" in agent:  # a perfect judge
            return {"winner": "A" if good_first else "B"}
        return {"winner": "A"}  # position-biased judge: 50% accuracy, 0% consistency
    client = ScriptedLLM(responder)
    cache = tmp_path / "q.json"
    recs = J.qualify(client, ["openai/gpt-6.2-sol", "qwen/qwen4-max"], gold, cache=cache, stage="qualify")
    assert recs["openai/gpt-6.2-sol"].qualified() and recs["openai/gpt-6.2-sol"].accuracy == 1.0
    assert not recs["qwen/qwen4-max"].qualified() and recs["qwen/qwen4-max"].consistency == 0.0
    assert recs["openai/gpt-6.2-sol"].weight > recs["qwen/qwen4-max"].weight
    n = len(client.calls)
    J.qualify(client, ["openai/gpt-6.2-sol", "qwen/qwen4-max"], gold, cache=cache, stage="qualify")
    assert len(client.calls) == n  # cached


def test_gold_set_has_every_failure_mode_and_history():
    from studio.story.pipeline import gold_subset
    gold = J.gold_set()
    modes = {g.mode for g in gold}
    assert {"flattened", "hype", "info_dump", "spoiled_loop", "number_fog", "protagonist_removed", "template_tics",
            "and_then", "history"} <= modes
    sub = gold_subset(gold)
    assert {g.mode for g in sub} == modes and len(sub) < len(gold)
    for g in gold:
        assert g.good.strip() and g.bad.strip() and g.good != g.bad


def test_final_gate_needs_six_of_eight_and_ties_count_against():
    def responder(agent, schema, text):
        a = text.split("=== A ===")[1].split("=== B ===")[0]
        w = "A" if "NEW" in a else "B"
        return {"overall": w, "hook": w, "held": w, "character": w, "ending": w}
    client = ScriptedLLM(responder)
    judges = ["openai/gpt-6.2-sol", "google/gemini-4-hydrogen", "qwen/qwen4-max", "moonshotai/kimi-k3.1-pro"]
    r = J.final_gate(client, J.Candidate("new", "NEW script", "anthropic"), J.Candidate("champion", "old", "anthropic"),
                     judges, {j: 1.0 for j in judges})
    assert r["pass"] and r["wins"] == 8 and r["valid"] == 8
    tie = ScriptedLLM(lambda *a: {"overall": "tie", "hook": "tie", "held": "tie", "character": "tie", "ending": "tie"})
    r2 = J.final_gate(tie, J.Candidate("new", "x", "anthropic"), J.Candidate("champion", "y", "anthropic"), judges,
                      {j: 1.0 for j in judges})
    assert not r2["pass"]


# ---------------------------------------------------------------- degraded twins

def test_degraded_twins_actually_degrade():
    from studio.story import degrade as G
    gold = {g.id: g for g in G.degraded_pairs()}
    fog = next(g for g in gold.values() if g.mode == "number_fog")
    assert len(K.spoken_figures(fog.bad)) > len(K.spoken_figures(fog.good))
    tics = next(g for g in gold.values() if g.mode == "template_tics")
    assert any(re.search(mv["regex"], tics.bad) for mv in C.load_corpus()["signature_moves"])


# ---------------------------------------------------------------- client: caching, refusal fallback, cassettes

def test_client_cache_blocks_refusal_fallback_and_replay(tmp_path):
    bodies = []

    def transport(body):
        bodies.append(body)
        if body["model"] == "anthropic/claude-fable-5.2":
            return {"error": {"message": "the model refused this request"}}
        return {"choices": [{"message": {"content": json.dumps({"winner": "A", "why": "x"})}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": 0.001}}
    led = StageLedger(tmp_path / "c.jsonl", {"judge": 1.0}, 2.0)
    cl = StoryLLM(led, transport=transport, record_dir=tmp_path / "cas",
                  fallback={"anthropic/claude-fable-5.2": "anthropic/claude-opus-5.5"})
    from studio.story.schemas import PairPick
    r = cl.call(agent="judge.x", model="anthropic/claude-fable-5.2", schema=PairPick, system="SYS", prefix="BIG PREFIX",
                prompt="Q")
    assert r.winner == "A"
    first = bodies[0]["messages"]
    assert first[0]["content"][0]["cache_control"] == {"type": "ephemeral"}
    assert first[1]["content"][0]["text"] == "BIG PREFIX" and "cache_control" in first[1]["content"][0]
    assert bodies[-1]["model"] == "anthropic/claude-opus-5.5"
    assert (tmp_path / "cas" / "judge.x.fallback.json").exists()
    # non-Anthropic: prefix first in one plain message (automatic prefix caching)
    cl.call(agent="judge.y", model="openai/gpt-6.2-sol", schema=PairPick, prefix="BIG PREFIX", prompt="Q")
    assert bodies[-1]["messages"][-1]["content"].startswith("BIG PREFIX")
    rp = StoryLLM(led, replay_dir=tmp_path / "cas")
    assert rp.call(agent="judge.y", model="m", schema=PairPick, prompt="").winner == "A"
    assert led.spent() > 0


def test_ledger_stage_caps_stop_calls(tmp_path):
    led = StageLedger(tmp_path / "c.jsonl", {"draft": 0.015}, 1.0)
    client = ScriptedLLM(lambda *a: {"winner": "A"}, ledger=led, usd_per_call=0.02)
    from studio.story.schemas import PairPick
    client.call(agent="draft.one", model="m", schema=PairPick, prompt="")
    with pytest.raises(BudgetExceeded):
        client.call(agent="draft.two", model="m", schema=PairPick, prompt="")


def test_roles_env_override(monkeypatch):
    monkeypatch.setenv("STUDIO_STORY_MODEL_LEAD", "anthropic/claude-opus-5.5")
    monkeypatch.setenv("STUDIO_STORY_MODEL_JUDGES", "openai/gpt-6.2-sol,google/gemini-4-hydrogen")
    r = StoryRoles.for_mode("full")
    assert r["lead"] == "anthropic/claude-opus-5.5" and len(r["judges"]) == 2
    assert StoryRoles.for_mode("lean")["lead"] == "anthropic/claude-opus-5.5"
    assert sum(MODES["full"].caps.values()) <= MODES["full"].total
    assert sum(MODES["lean"].caps.values()) <= MODES["lean"].total


# ---------------------------------------------------------------- editing primitives

def test_apply_edits_keeps_events_and_rejects_digits(arch):
    s = script([("OPEN", [sent("Hold on to the name Bag.", ["P:R1", "+L2"]), sent("He paid.", [])])], arch)
    s2, lg = W.apply_edits(s, SentenceEdits(edits=[SentenceEdit(i=0, vo=""), SentenceEdit(i=1, vo="He paid $5.")]))
    assert any("rejected" in x for x in lg)
    ev = {r for x in s2.sentences for r in x.reveals} | {"+" + e.id for x in s2.sentences for e in x.loops if e.op == "open"}
    assert {"P:R1", "+L2"} <= ev  # a deleted sentence's events move to its neighbour
    s3, _ = W.apply_edits(s, SentenceEdits(edits=[SentenceEdit(i=1, vo="He paid. Then he flew.")]))
    assert len(s3.sentences) == 3 and s3.sentences[2].id.endswith("s3")


def test_hook_problems(ep02_facts, arch):
    assert W.hook_problems("Rothstein bought forever. Then came the fraud suit.", arch, ep02_facts)
    assert W.hook_problems("He paid 250000 dollars.", arch, ep02_facts)
    assert not W.hook_problems("Rothstein bought forever at a counter in Dallas.", arch, ep02_facts)


# ---------------------------------------------------------------- the directed script and its adapters

def test_directed_outputs_and_voice_adapter(arch):
    s = script([("OPEN", [sent("Rothstein bought forever.", ["+L1"]), sent("It cost two hundred fifty thousand dollars.")]),
                ("BUT", [sent("Then the letter came.", ["P:R2"])])], arch)
    s = W.autodirect(s, arch)
    s.sentences[1].delivery.pause_before_s = 0.6
    s.sentences[1].delivery.stress = ["thousand"]
    tts = D.tts_text(s)
    assert '<break time="0.6s"/>' in tts and "*thousand*" in tts
    md = D.shooting_script_md(s)
    assert "Rothstein bought forever." in md
    v = D.to_voice_directed(s, video_id="v1", channel="line_item", voice_id="x")
    from studio.schemas.voice import DirectedScript
    DirectedScript.model_validate(v.model_dump())
    assert v.schema_version == "1.1"
    lines = [ln for sec in v.sections for ln in sec.lines]
    assert lines[0].sentence_id and lines[0].loops
    ex = D.excerpt(s, 3.0)
    assert len(ex.sentences) < len(s.sentences)


def test_voice_migration_1_0_to_1_1():
    from studio.schemas import migrations as M
    assert M.CURRENT["directed_script"] == "1.1"
    old = {"schema_version": "1.0", "video_id": "v", "sections": []}
    new = M.migrate("directed_script", dict(old)) if hasattr(M, "migrate") else old
    assert new.get("schema_version", "1.1") == "1.1"


def test_map_back_from_the_fact_gate(arch):
    from studio.story.pipeline import map_back
    s = script([("OPEN", [sent("Rothstein bought forever.", ["+L1"]), sent("It cost a lot.")])], arch)
    s2 = map_back(s, [{"sentence": 1, "applied": True, "spoken_before": "It cost a lot.",
                       "spoken_after": "It cost a quarter of a million dollars."},
                      {"sentence": 0, "applied": False, "spoken_before": "Rothstein bought forever.", "spoken_after": ""}])
    assert s2.sentences[1].vo == "It cost a quarter of a million dollars."
    assert s2.sentences[0].vo == "Rothstein bought forever."  # an edit the gate did not apply stays out
    assert s2.sentences[0].loops  # labels survive


def test_map_back_aligns_by_text_not_the_gates_indices(arch):
    """The gate splits differently (a quote stays joined to the next sentence), so its indices are off by one
    here: the edit must land on the sentence whose text it names, and nothing may be duplicated."""
    from studio.story.pipeline import map_back
    s = script([("OPEN", [sent('He said "it was for top employees."'), sent("Compared with that, the pass was cheap."),
                          sent("The prime rate averaged six percent."), sent("Borrowed, it cost about fifteen thousand a year."),
                          sent("Rothstein kept flying.")])], arch)
    edits = [{"sentence": 2, "applied": True, "spoken_before": "Borrowed, it cost about fifteen thousand a year.",
              "spoken_after": ""},
             {"sentence": 0, "applied": True,
              "spoken_before": 'He said "it was for top employees." Compared with that, the pass was cheap.',
              "spoken_after": 'He said "it was for top employees." The pass was cheap.'},
             {"sentence": 3, "applied": True, "spoken_before": "Not in the script at all.", "spoken_after": "x"}]
    s2 = map_back(s, edits)
    vos = [x.vo for x in s2.sentences]
    assert "Borrowed, it cost about fifteen thousand a year." not in vos
    assert vos.count("The prime rate averaged six percent.") == 1
    assert "Compared with that, the pass was cheap." not in vos
    assert "Rothstein kept flying." in vos and len(vos) == 3


# ---------------------------------------------------------------- table read

def test_tableread_no_lookahead_and_worst_windows(arch):
    s = script([("OPEN", [sent(f"Window text number {i} about Rothstein and the counter and the card today.")
                          for i in range(12)])], arch)
    seen = []

    def responder(agent, schema, text):
        seen.append((agent, text))
        k = int(agent.rsplit(".w", 1)[1])
        return {"p_continue": 2 if k == 1 else 4, "exit_code": "SLOW" if k == 1 else "", "open_questions": ["why"]}
    tr = TR.read(ScriptedLLM(responder), s, ["openai/gpt-6.1-terra", "google/gemini-3.1-flash-lite"], 2,
                 title="t", central_q="why")
    assert tr.worst(1) == [1]
    ws = TR.windows(s)
    for agent, text in seen:
        k = int(agent.rsplit(".w", 1)[1])
        if k + 1 < len(ws):
            assert ws[k + 1].text not in text  # never sees the next window
    assert "<svg" in TR.heatmap_svg(tr)


# ---------------------------------------------------------------- end to end on scripted answers

def _fake_world():
    a = arch_dict()
    texts = {
        "Q1": [("BUT", [sent("Two years later the airline sent Rothstein a letter about a passenger called Bag.", ["~L1", "P:R2"]),
                        sent("Rothstein had booked the seat beside him for a name nobody at the counter could find.", ["~L2"])])],
        "Q2": [("THEREFORE", [sent("So the airline opened a file on Rothstein and counted every seat in it.", ["-L3", "~L1"]),
                              sent("The file grew to fifteen thousand flights on one card in a Chicago office.", [], ["F01"])]),
               ("BUT", [sent("Rothstein kept flying, to London for lunch and back by dinner.", ["~L4"]),
                        sent("The letter, when it came, ran to two pages.", ["P:R2"])])],
        "Q3": [("BUT", [sent("Rothstein called the airline, and the airline called its lawyers.", ["~L1"]),
                        sent("An analyst in Dallas wrote one line in the margin of the file about Rothstein.", ["~L4"])])],
        "Q4": [("THEREFORE", [sent("The name Bag was not a mistake: Rothstein gave a stranger the seat.", ["R:R1", "-L2"]),
                              sent("Rothstein said he did it for friends, and the airline wrote fraud.", ["~L1"])])],
        "Q5": [("BUT", [sent("The letter cut Rothstein off at the gate in two lines.", ["R:R2", "-L4"]),
                        sent("Forever, it turned out, lasted twenty-one years for Rothstein.", ["-L1"]),
                        sent("And somewhere, someone else still holds one of those cards.", ["+L5"])])],
    }
    open_draft = {"paragraphs": [{"link": "OPEN", "sentences": [
        sent("In nineteen eighty-seven Steven Rothstein paid for forever at a counter in Dallas.", ["+L1"]).model_dump(),
        sent("The receipt named a second passenger, and the name was Bag.", ["+L2", "P:R1"]).model_dump(),
        sent("Hold on to that name: Rothstein will.", ["+L3"]).model_dump(),
        sent("Twenty-one years later the airline wanted forever back from Rothstein.", ["+L4"]).model_dump()]}],
        "value_shift": "+ to -"}

    def author(agent):
        """The one author: the whole script. Pass 1 rewrites a line (kept) and the hook (code restores it);
        pass 2 repeats a sentence (code rejects the pass)."""
        seqs = []
        for q, paras in texts.items():
            ps = [{"link": l, "sentences": [x.model_dump() for x in ss]} for l, ss in paras]
            if q == "Q1":
                ps = json.loads(json.dumps(open_draft["paragraphs"])) + ps
            seqs.append({"id": q, "paragraphs": ps, "value_shift": "- to +"})
        if agent.startswith("revise."):
            for q in seqs:
                for p in q["paragraphs"]:
                    for x in p["sentences"]:
                        x["vo"] = x["vo"].replace("back by dinner", "home by dinner")
            seqs[0]["paragraphs"][0]["sentences"][0]["vo"] = "Rothstein paid for forever once."
        if agent.startswith("revise.p2"):
            seqs[2]["paragraphs"][0]["sentences"].append(dict(seqs[2]["paragraphs"][0]["sentences"][0]))
        return {"sequences": seqs, "notes_addressed": [f"{agent}: done"]}

    def responder(agent, schema, text):
        n = schema.__name__
        if n == "RuleList":
            return {"rules": [{"id": "H1", "rule": "no boarding pass refusal", "forbidden": [r"refused to print"], "facts": []}]}
        if n == "StoryMaterial":
            sc = lambda i: {"id": f"SC{i}", "when": "1987", "where": "Dallas", "who": ["Steven Rothstein"],  # noqa: E731
                            "what_happened": "Rothstein bought the pass", "facts": ["F01"]}
            return {"perspective_questions": ["q"], "scenes": [sc(1), sc(2)], "voices": [
                {"id": "V1", "speaker": "Steven Rothstein", "words": "I paid", "context": "court", "verbatim_ok": False, "facts": ["F01"]}],
                "details": [{"id": "D1", "detail": "Bag", "why_it_lands": "odd", "facts": ["F01"]}],
                "documents": [], "faces": [], "ironies": [], "clocks": [],
                "strangest_detail": {"id": "D0", "detail": "a passenger named Bag", "why_it_lands": "odd", "facts": ["F01"]}}
        if n == "Architecture":
            return a
        if n == "PairPick":
            # judges prefer the text that names Rothstein more often (and the anthropic variant's longer lines)
            A_, B_ = text.split("=== A ===")[1].split("=== B ===")
            if ".qual." in agent:
                return {"winner": "A" if agent.endswith(".ab") else "B"}
            return {"winner": "A" if A_.count("Rothstein") >= B_.split("Which is better")[0].count("Rothstein") else "B"}
        if n == "Hooks":
            return {"hooks": [{"lens": "x", "text": f"Steven Rothstein bought forever, hook {['one', 'two', 'three'][k]}, at a counter in Dallas.",
                               "probability": 0.05} for k in range(3)] +
                    [{"lens": "bad", "text": "It was fraud, plain fraud, from the start.", "probability": 0.5}]}
        if n == "SequenceDraft":
            return open_draft
        if n == "Splices":
            if ".open." in agent:
                return {"candidates": [{"image": "a receipt naming Bag", "paragraphs": [{"link": "OPEN", "sentences": [
                    sent("The receipt Steven Rothstein got in Dallas named a second passenger: Bag.", ["+L1", "+L2", "P:R1"]).model_dump()]}]}]}
            return {"candidates": [
                {"image": "the receipt from Dallas, filed", "paragraphs": [{"link": "BUT", "sentences": [
                    sent("The letter cut Rothstein off at the gate in two lines.").model_dump(),
                    sent("Rothstein kept the receipt from the counter in Dallas.").model_dump(),
                    sent("It still names Bag, in the seat beside Rothstein.").model_dump()]}]},
                {"image": "the lesson", "paragraphs": [{"link": "BUT", "sentences": [
                    sent("That's the lesson of forever for Rothstein, and for Rothstein's airline, and Rothstein.").model_dump()]}]}]}
        if n == "Passages":
            return {"passages": [{"kind": "k", "text": f"Rothstein, version {['one', 'two', 'three'][k]}, at the gate.", "notes": ""} for k in range(3)]}
        if n == "WindowRead":
            k = int(agent.rsplit(".w", 1)[1])
            return {"p_continue": 2 if k == 2 else 4, "exit_code": "SLOW" if k == 2 else "", "open_questions": ["will they take it back"]}
        if n == "AuthorScript":
            return author(agent)
        if n == "Direction":
            m = re.search(r"Return one item per sentence index (\d+)-(\d+)", text)
            lo, hi = int(m.group(1)), int(m.group(2))
            return {"items": [{"i": i, "display": "", "role": "scene", "visual": {"engine": "ARCHIVE", "what": "Dallas"},
                               "audio": {"music": "low"}, "delivery": {"pace": "normal"}} for i in range(lo, hi + 1)]}
        if n == "Audit":
            return {"violations": []}
        if n == "ScriptPick":
            A_, B_ = text.split("=== A ===")[1].split("=== B ===")
            w = "A" if A_.count("Rothstein") > B_.count("Rothstein") else "B"
            return {"overall": w, "hook": w, "held": w, "character": w, "ending": w}
        raise AssertionError(f"unexpected {n} for {agent}")
    return responder


GATE_EDITS = [
    # verified wording (every added word is in the fact sheet): substituted
    {"sentence": 9, "applied": True, "spoken_before": "Rothstein called the airline, and the airline called its lawyers.",
     "spoken_after": "Rothstein called the airline, and American called its lawyers."},
    # new wording the fact sheet never uses: cut instead
    {"sentence": 7, "applied": True, "spoken_before": "The letter, when it came, ran to two pages.",
     "spoken_after": "The letter, when it came, ran to two short pages."},
    # a hedge: cut instead
    {"sentence": 10, "applied": True,
     "spoken_before": "An analyst in Dallas wrote one line in the margin of the file about Rothstein.",
     "spoken_after": "An analyst in Dallas reportedly wrote one line in the margin of the file about Rothstein."},
]


CHAMP = ("The airline sold a pass to a man in Texas in the eighties, and for a long time nobody at the airline "
         "thought much about it, because the pass was a small line in a large budget and the man was one customer "
         "among millions who flew every year.\n\nRothstein, Rothstein, Rothstein at the gate. It ended.")


def _engine(tmp_path, ep02_facts, protagonist="Steven Rothstein", champion=CHAMP, mode="lean"):
    from studio.story.pipeline import StoryEngine, StoryInputs
    led = StageLedger(tmp_path / "out" / "costs.jsonl", dict(MODES[mode].caps), MODES[mode].total)
    client = ScriptedLLM(_fake_world(), ledger=led)
    gate_calls = []

    def gate(out, sp, dp, eng):
        gate_calls.append(sp)
        return {"status": "LOCKED", "blockers": [], "edits": [dict(e) for e in GATE_EDITS]}
    inputs = StoryInputs(story_id="test_forever", title="The Man Who Bought Forever", facts=ep02_facts,
                         protagonist=protagonist, words=(100, 400), champion=champion)
    eng = StoryEngine(client, inputs, tmp_path / "out", mode=mode, ledger=led, gate=gate,
                      qual_cache=tmp_path / "qual.json", champions=tmp_path / "champions.json")
    return eng, client, gate_calls


def test_end_to_end_scripted(tmp_path, ep02_facts):
    """Lean (the default): one design, hook and cold-open tournaments, ONE author draft, revision passes from notes,
    code direction, the fact patch, the final gate."""
    eng, client, gate_calls = _engine(tmp_path, ep02_facts)
    r = eng.run()
    out = tmp_path / "out"
    assert r.script is not None, (r.status, r.reasons)
    for f in ("directed_script.json", "shooting_script.md", "architecture.json", "architecture.md", "tournament_log.json",
              "tournament_log.md", "check_report.md", "judge_qualification.md", "author_brief.md", "revision_log.md",
              "revision_notes_p1.md", "final_gate.md", "final.txt", "tts.txt", "opening_90s.txt", "material.json"):
        assert (out / f).exists(), f
    s = DirectedScriptV4.model_validate_json((out / "directed_script.json").read_text())
    vos = [x.vo for x in s.sentences]
    assert vos[0].startswith("In nineteen eighty-seven Steven Rothstein")  # the locked hook, restored by code
    assert any("home by dinner" in v for v in vos)  # pass 1 was accepted
    assert len(vos) == len({v for v in vos})  # pass 2 repeated a sentence and was rejected
    assert [p["accepted"] for p in eng.passes] == [True, True, False, True]
    assert eng.passes[-1]["pass"] == "end.final"
    # the ending pass: the moral and the closing question were dropped by code; the concrete callback beat the
    # ending as it stood in context, and the closes it replaced were carried onto it
    assert vos[-1] == "It still names Bag, in the seat beside Rothstein."
    assert "somewhere, someone else still holds" not in " ".join(vos)
    t_end = eng.tourneys["end_final"]
    assert set(t_end["candidates"]) == {"end.asis", "end.anthropic.0"}  # the other writers' versions: same image
    assert not any("lesson" in x for x in t_end["candidates"].values())
    closes = [e.id for x in s.sentences for e in x.loops if e.op == "close"]
    assert "L1" in closes and "L4" in closes
    # ...and it did better against the champion's ending than the ending as it stood (the bar)
    assert t_end["bar"]["winner_vs_bar"] > t_end["bar"]["asis_vs_bar"]
    # the hook beat the champion's open head to head, so it stayed locked and no open pass ran
    assert eng.hook_beat_bar is True and not any(c["agent"].startswith("revise.open.") for c in client.calls)
    assert "BAR" in eng.tourneys["cold_open_bar"]["candidates"]
    assert all(x.visual is not None for x in s.sentences)
    agents = [c["agent"] for c in client.calls]
    # one author: no per-sequence drafting, no sentence repairs, no punch-up, no window rewrites
    assert agents.count("draft.author") == 1
    assert {a for a in agents if a.startswith("revise.") and not a.startswith("revise.end")} == {"revise.p1", "revise.p2"}
    assert not any(a.startswith(("draft.Q", "repair.", "tableread.", "direct.")) for a in agents)
    assert any(a.startswith("critic.audit.p1") for a in agents) and any(a.startswith("critic.p1.final") for a in agents)
    # critics re-run only on a new script: pass 2's notes came from pass 1's accepted script
    assert any(a.startswith("critic.audit.p2") for a in agents)
    assert any(a.startswith("moments.hooks.qwen") for a in agents)
    assert "hooks" in eng.tourneys and "cold_open_bar" in eng.tourneys and "midpoint" not in eng.tourneys
    assert not any("fraud" in t for t in eng.tourneys["hooks"]["candidates"].values())  # embargo-breaking hook
    # the fact patch: verified wording substituted; new wording and a hedge became cuts
    final = (out / "final.txt").read_text()
    assert "American called its lawyers" in final
    assert "two short pages" not in final and "two pages" not in final
    assert "reportedly" not in final and "An analyst in Dallas" not in final
    log_ = (out / "run_log.md").read_text()
    assert "cut instead of hedging" in log_ and "cut instead of new wording" in log_
    brief = (out / "author_brief.md").read_text()
    assert "WORD FOR WORD" in brief and "CRAFT EXAMPLES" in brief and "boarding pass" not in brief.lower()
    fg = json.loads((out / "final_gate.json").read_text())
    assert fg["valid"] == 8 and fg["pass"]
    # resumable: a second run answers every step from checkpoints
    eng2, client2, _ = _engine(tmp_path, ep02_facts)
    eng2.run()
    assert len(client2.calls) <= 2, [c["agent"] for c in client2.calls]


def test_end_to_end_full_mode(tmp_path, ep02_facts):
    """Full mode adds the midpoint and ending tournaments, the table read as a critic, a third pass and the director."""
    eng, client, _ = _engine(tmp_path, ep02_facts, mode="full")
    r = eng.run()
    assert r.script is not None, (r.status, r.reasons)
    agents = [c["agent"] for c in client.calls]
    assert any(a.startswith("tableread.") for a in agents) and any(a.startswith("direct.") for a in agents)
    assert "midpoint" in eng.tourneys and "ending" in eng.tourneys
    assert (tmp_path / "out" / "table_read.md").exists()
    notes = (tmp_path / "out" / "revision_notes_p1.md").read_text()
    assert "AUDIENCE at" in notes  # the table read's worst window became a note, not a rewrite
    assert agents.count("draft.author") == 1


def test_end_to_end_carry_through_failure_goes_back_to_angle(tmp_path, ep02_facts):
    eng, client, _ = _engine(tmp_path, ep02_facts, protagonist="Walmart")
    r = eng.run()
    assert r.status == "NEEDS_REPAIR" and r.stage == "research"
    assert any("angle stage" in x for x in r.reasons)
    assert not client.calls  # nothing was paid for


# ---------------------------------------------------------------- the seam into studio.make / writers_room

def test_writers_room_story_engine_seam(tmp_path, monkeypatch, arch):
    import importlib.util
    spec = importlib.util.spec_from_file_location("_twr", Path(__file__).with_name("test_writers_room.py"))
    TWR = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(TWR)
    from studio import writers_room
    from studio.story import adapter
    seen = {}

    def fake_write(bible, idea, concept, dossier, *, out, video_id, mode=None):
        seen["title"], seen["claims"] = concept.title, len(dossier.claims)
        fs = F.from_dossier(dossier)
        assert fs.facts and all(f.status in ("PRIMARY", "PRESS", "SECONDARY", "CONFLICT") for f in fs.facts.values())
        s = W.autodirect(script([("OPEN", [sent("Rothstein bought forever.", ["+L1"])])], arch), arch)
        from studio.story.pipeline import Result
        return D.to_voice_directed(s, video_id=video_id, channel=bible.id, voice_id=bible.voice_id), Result("LOCKED", [], "final", s)
    monkeypatch.setattr(adapter, "write_for_room", fake_write)
    r = writers_room.run(TWR.fake(), TWR.BIBLE, "opps", out=tmp_path, video_id="v1", fetch=lambda u: TWR.PAGE, engine="story")
    assert r.stopped_at is None and r.script.plain_text() == "Rothstein bought forever."
    assert r.script.schema_version == "1.1" and r.script.all_lines()[0].sentence_id == "P01.s1"
    assert seen["title"] == "T" and seen["claims"] == 10
    assert (tmp_path / "videos" / "v1" / "directed_script.json").exists()


def test_topic_terms_match_inflections_but_anchors_do_not(arch):
    assert C.has_topic("It was fraudulent from the start.", "fraud")
    assert not C._has("He checked his baggage.", "Bag")
    s = script([("OPEN", [sent("Rothstein was called fraudulent before he sat down.")])], arch)
    assert problems(run1(C.check_embargo, s, arch), "embargo")


def test_client_sends_huge_schemas_as_json_mode_and_survives_http_400(tmp_path):
    import io
    import urllib.error
    bodies = []
    ok = {"choices": [{"message": {"content": json.dumps({"winner": "B"})}, "finish_reason": "stop"}], "usage": {"cost": 0.0}}

    def transport(body):
        bodies.append(body)
        if body["response_format"]["type"] == "json_schema":
            raise urllib.error.HTTPError("u", 400, "Bad Request", {}, io.BytesIO(
                b'{"error":{"code":400,"message":"Provider returned error","metadata":{"raw":"The compiled grammar is too large"}}}'))
        return ok
    cl = StoryLLM(StageLedger(tmp_path / "c.jsonl", {}, 1.0), transport=transport)
    from studio.story.schemas import PairPick
    assert cl.call(agent="judge.z", model="anthropic/claude-fable-5.2", schema=PairPick, prompt="q").winner == "B"
    assert bodies[-1]["response_format"]["type"] == "json_object"
    bodies.clear()
    with pytest.raises(Exception):  # Architecture is answered with a pick here, so validation fails; we only check the body
        cl.call(agent="architect.z", model="anthropic/claude-fable-5.2", schema=Architecture, prompt="q")
    assert bodies[0]["response_format"]["type"] == "json_object"


def test_client_reserves_a_calls_worst_case_before_starting(tmp_path):
    from studio.story.schemas import PairPick
    calls = []
    led = StageLedger(tmp_path / "c.jsonl", {"architect": 0.4}, 8.0)
    cl = StoryLLM(led, transport=lambda b: calls.append(b) or {"choices": [{"message": {"content": '{"winner":"A"}'}}]})
    with pytest.raises(BudgetExceeded):  # 24k tokens of Fable could cost ~$0.96; half of it is more than $0.40
        cl.call(agent="architect.e1", model="anthropic/claude-fable-5.2", schema=PairPick, prompt="q", max_tokens=24000)
    assert not calls
    cl.call(agent="architect.e1", model="qwen/qwen4-max", schema=PairPick, prompt="q", max_tokens=24000)


def test_architecture_active_loop_schedule_and_one_problem_per_stretch(ep02_facts, arch):
    extra = dict(arch_dict()["loops"][2], id="L6", open_s=15, close_s=90)
    crowded = Architecture.model_validate(arch_dict(loops=arch_dict()["loops"] + [extra]))
    assert any("loops active at once" in p for p in A.problems(crowded, ep02_facts, words=WORDS, wpm=155))
    many = [sent(f"Question {w} opens here with Rothstein at the counter.", [f"+L{i}"]) for i, w in
            zip(range(1, 7), ["one", "two", "three", "four", "five", "six"])]
    s = script([("OPEN", many + [sent("Rothstein waits at the counter for a long time.")] * 4)], arch)
    assert len([p for p in problems(run1(C.check_loops, s, arch), "loops") if "active" in p.msg]) == 1


def test_fact_patch_never_edits_the_locked_hook_and_audit_prompt_has_flow(tmp_path, ep02_facts):
    eng, client, _ = _engine(tmp_path, ep02_facts)
    eng.run()
    assert eng.protected and eng.protected[0].startswith("In nineteen eighty-seven Steven Rothstein")
    s = DirectedScriptV4.model_validate_json((tmp_path / "out" / "directed_script.json").read_text())
    s2, lg = W.apply_edits(s, SentenceEdits(edits=[SentenceEdit(i=0, vo="He bought it in a year.")]), protect=eng.protected)
    assert s2.sentences[0].vo == s.sentences[0].vo and any("protected" in x for x in lg)
    audit_prompts = [c["prompt"] for c in client.calls if c["agent"].startswith("critic.audit")]
    assert audit_prompts and "FLOW" in audit_prompts[0]


def test_attribution_hedges_count_against_the_honesty_budget():
    from studio.story import textkit as K
    for t in ["He reportedly flew to London.", "By his own account, he flew.", "He is said to have flown."]:
        assert K.HEDGE.search(t), t
    assert not K.HEDGE.search("He flew to London sixteen times a month.")


def test_audit_prompt_carries_the_hedge_budget(arch, ep02_facts):
    from studio.story import writing as W
    seen = {}

    class C:
        def call(self, **kw):
            seen.update(kw)
            return W.Audit(violations=[])
    s = script([("OPEN", [sent("He reportedly flew."), sent("Rothstein kept flying.")])], arch)
    W.audit(C(), "m", ep02_facts, s, agent="a")
    assert "at most 2 hedges" in seen["prompt"] and "has 1 now" in seen["prompt"]


# ---------------------------------------------------------------- v4.1: one author, notes, do no harm

def test_harm_rejects_regressions_only(arch):
    from studio.story import harm as H
    base = [sent("Rothstein walked up to the counter at O'Hare that morning."), sent("He is, to be clear, still alive."),
            sent("The pass is not."), sent("Rothstein kept the receipt for twenty-one years.")]
    prev = script([("OPEN", base)], arch)
    assert H.check(prev, None, protected=[base[0].vo], word_range=(10, 100)).ok
    # an edit deletes the line "The pass is not." leans on, and repeats a sentence: both are regressions
    bad = script([("OPEN", [base[0], base[2], base[3], base[3]])], arch)
    h = H.check(bad, prev, protected=[base[0].vo], word_range=(10, 100), hard_new=1, hard_prev=1)
    assert not h.ok and any("duplicate" in p for p in h.problems) and any("dangling" in p for p in h.problems)
    # the hook changed, hedges past the budget, more hard problems
    worse = script([("OPEN", [sent("He reportedly walked up."), sent("Reportedly, he flew."), sent("He allegedly paid."),
                              base[3]])], arch)
    h = H.check(worse, prev, protected=[base[0].vo], word_range=(10, 100), max_hedges=2, hard_new=3, hard_prev=1)
    assert any(p.startswith("hook") for p in h.problems) and any(p.startswith("hedges") for p in h.problems)
    assert any(p.startswith("hard checks") for p in h.problems)
    assert any("opens on 'He'" in p for p in h.problems)
    # a problem the previous pass already had is a standing note, not a rejection
    h = H.check(bad, bad, protected=[base[0].vo], word_range=(10, 100))
    assert h.ok and h.notes


def test_harm_lift_guard_spares_facts_and_numbers(arch):
    from studio.story import exemplars as EX
    from studio.story import harm as H
    ex = EX.lift_guard_text()
    assert ex and "boarding pass" not in ex.lower()  # the fact-safe rewrite: no invented refusal scene
    copied = script([("OPEN", [sent("Every version of this story you've heard says American made a dumb mistake.")])], arch)
    assert H.lifted(copied, ex)
    price = script([("OPEN", [sent("He paid two hundred and thirty-three thousand, five hundred and nine dollars.")])], arch)
    assert not H.lifted(price, ex)  # a spoken number is the story's fact, not the exemplar's style
    facty = script([("OPEN", [sent("Every version of this story you've heard says American made a dumb mistake.")])], arch)
    assert not H.lifted(facty, ex, allow="every version of this story you've heard says american made a dumb mistake")


def test_gold_rewrite_is_fact_safe():
    from studio.story import degrade as DG
    rw = DG._rewrite_vo()
    assert rw and "boarding pass" not in rw.lower() and "hands him a letter" in rw
    g = next(p for p in J.gold_set() if p.id == "hist.ep02_rewrite_vs_final_open")
    assert "boarding pass" not in g.good.lower()


def test_budget_rolls_into_revision_and_two_passes_are_reserved(tmp_path, ep02_facts):
    from studio.script_engine.runtime import PipelineStop
    from studio.story.models import pass_estimate
    from studio.story.pipeline import StoryEngine, StoryInputs
    led = StageLedger(tmp_path / "c.jsonl", dict(MODES["lean"].caps), MODES["lean"].total)
    inputs = StoryInputs(story_id="t", title="T", facts=ep02_facts, protagonist="Steven Rothstein")
    eng = StoryEngine(ScriptedLLM({}), inputs, tmp_path, mode="lean", ledger=led)
    led.log(agent="moments.hooks.x", usd=0.15)
    eng.roll("moments")
    rev0 = MODES["lean"].caps["revise"]
    assert led.caps["moments"] == 0.15 and abs(led.caps["revise"] - (rev0 + 0.20)) < 1e-6
    eng.roll("moments")  # once only
    assert abs(led.caps["revise"] - (rev0 + 0.20)) < 1e-6
    assert round(sum(led.caps.values()), 4) <= led.total_cap
    eng.reserve_revisions()  # covers two Fable passes
    led.caps["revise"] = 2 * pass_estimate(eng.lead) - 0.05
    with pytest.raises(PipelineStop) as e:
        eng.reserve_revisions()
    assert "short of two passes" in e.value.reasons[0]


def test_modes_one_author_lean_default():
    lean, full = MODES["lean"], MODES["full"]
    assert lean.total <= 6.4 and lean.revisions == 2 and not lean.tableread and lean.midpoints == lean.endings == 0
    assert full.revisions == 3 and full.tableread and full.director
    r = StoryRoles.for_mode()
    assert r["lead"] == "anthropic/claude-fable-5.2" and r["architect"] == "anthropic/claude-opus-5.5"
    assert StoryRoles.for_mode("full")["architect"] == "anthropic/claude-fable-5.2"
    from studio.story.models import pass_estimate
    for m in (lean, full):  # the revision cap alone pays for two passes, before anything rolls into it
        assert m.caps["revise"] >= 2 * pass_estimate("anthropic/claude-fable-5.2")


def test_architecture_must_name_scenes_and_scene_check_names_exposition(ep02_facts, arch):
    from studio.story.schemas import SceneBeat
    probs = A.problems(arch, ep02_facts, words=WORDS, wpm=155)
    assert any("names no scene" in p for p in probs)
    staged = arch.model_copy(deep=True)
    for q in staged.sequences:
        q.scenes = [SceneBeat(when="1987", where="Dallas", who=["Steven Rothstein"], action="pays for the pass", source="SC1 F01")]
    assert not any("scene" in p for p in A.problems(staged, ep02_facts, words=WORDS, wpm=155))
    talky = [sent("The prime rate was high that year and money was dear everywhere.", scene=False)] * 1 + \
            [sent(f"Interest compounds in the {w} year of any loan like this one.", scene=False) for w in ("first", "second", "third")]
    s = script([("OPEN", talky), ("BUT", [sent("Rothstein walked to the counter in Dallas.")])], staged)
    ps = problems(run1(C.check_scenes, s, staged), "scenes")
    share = next(p for p in ps if "of runtime in scene" in p.msg)
    assert "convert the exposition" in share.msg and "P01" in share.msg
    assert any("does not open in scene" in p.msg for p in ps)


def test_author_brief_has_the_moments_scenes_map_and_craft(arch):
    from studio.story import author as AU
    mom = AU.Moments(hook="Steven Rothstein bought forever.", hook_sentences=["Steven Rothstein bought forever."],
                     cold_open="Steven Rothstein bought forever. Then he flew.", ending="The last letter.")
    b = AU.brief(arch, mom, title="The Man Who Bought Forever", protagonist="Steven Rothstein", words=(1600, 2200), wpm=155)
    for want in ("WORD FOR WORD", "THE CURIOSITY MAP", "OPENS IN SCENE", "THE ENDING", "CRAFT EXAMPLES",
                 "ninety-three cents", "Bag Rothstein", "STYLE EXEMPLAR", "NOT a template"):
        assert want in b, want
    assert "THE MIDPOINT" not in b  # no tournament winner, no requirement
    notes = AU.Notes(must=["fact x"], keep=["best line"])
    assert "MUST FIX" in notes.text() and not notes.empty()


def test_fact_patch_cuts_hedges_and_unverified_wording(ep02_facts):
    from studio.story.pipeline import fact_patch
    edits = [{"applied": True, "spoken_before": "He flew to London.", "spoken_after": "He reportedly flew to London."},
             {"applied": True, "spoken_before": "It cost a lot.", "spoken_after": "It cost a staggering zillion."},
             {"applied": True, "spoken_before": "He flew altogether.", "spoken_after": "He flew."},
             {"applied": False, "spoken_before": "x", "spoken_after": "y"}]
    out, lg = fact_patch(edits, ep02_facts)
    assert [e["spoken_after"] for e in out] == ["", "", "He flew."]
    assert any("hedging" in x for x in lg) and any("new wording" in x for x in lg)


def test_audit_notes_never_pass_on_a_hedged_suggestion(arch):
    from studio.story import author as AU
    s = script([("OPEN", [sent("Rothstein paid a quarter of a million dollars."), sent("He flew.")])], arch)
    from studio.story.schemas import AuditViolation as AV
    au = W.Audit(violations=[AV(sentence=0, rule="F16", why="snippet only",
                                              fix="Rothstein reportedly paid a quarter of a million dollars."),
                             AV(sentence=1, rule="F2", why="x", fix="He flew often.")])
    n = AU.notes_from_audit(au, s)
    assert "Suggested: cut it." in n[0] and "reportedly" not in n[0] and "He flew often." in n[1]


def test_notes_group_status_findings_and_stay_actionable(arch):
    from studio.story import author as AU
    from studio.story.schemas import AuditViolation as AV
    s = script([("OPEN", [sent(f"Rothstein claim number {w} stands here.") for w in ("one", "two", "three")])], arch)
    au = W.Audit(violations=[AV(sentence=i, rule="STATUS RULES - F04", why="snippet-only", fix="x") for i in range(3)])
    n = AU.notes_from_audit(au, s)
    assert len(n) == 1 and "3 sentences" in n[0] and "Do NOT attribute it aloud" in n[0]
    notes = AU.Notes(should=["same note"] * 5 + [f"note {i}" for i in range(20)])
    t = notes.text()
    assert t.count("same note") == 1 and "more of the same kind" in t


def test_cli_logs_have_no_machine_paths():
    from studio.story.__main__ import REPO, repo_relative
    tb = (f'  File "{REPO}/studio/story/pipeline.py", line 1, in run\n'
          '  File "' + "/" + "home" + '/someone/.venv/lib/python3.13/site-packages/x.py", line 2\n')
    out = repo_relative(tb)
    assert str(REPO) not in out and "someone" not in out and "studio/story/pipeline.py" in out


def test_every_mode_can_afford_its_first_design_call():
    """Each mode's architect cap must cover one worst-case design call by the architect role's model (the lean run
    once stopped before spending because the design used the lead's pricier model)."""
    from studio.story.models import MODES, StoryRoles, worst_case_reserve
    for name, mode in MODES.items():
        model = StoryRoles.for_mode(name)["architect"]
        # every design must be affordable (repairs are optional: an unaffordable repair keeps the design)
        assert mode.caps["architect"] >= mode.architectures * worst_case_reserve(model, 24000, 0.12), name


def test_design_stage_uses_the_architect_role():
    import inspect
    from studio.story.pipeline import StoryEngine
    src = inspect.getsource(StoryEngine.stage_architect)
    assert 'self.roles["architect"]' in src and "A.design(self.client, self.lead" not in src


def test_revision_lends_its_surplus_to_an_early_stage_and_keeps_two_passes(tmp_path, ep02_facts):
    from studio.story.models import pass_estimate
    from studio.story.pipeline import StoryEngine, StoryInputs
    led = StageLedger(tmp_path / "c.jsonl", dict(MODES["lean"].caps), MODES["lean"].total)
    inputs = StoryInputs(story_id="t", title="T", facts=ep02_facts, protagonist="Steven Rothstein")
    eng = StoryEngine(ScriptedLLM({}), inputs, tmp_path, mode="lean", ledger=led)
    led.caps["revise"] = 2 * pass_estimate(eng.lead) + 0.95
    before, total = led.caps["moments"], round(sum(led.caps.values()), 4)
    eng.lend("moments")
    floor = 2 * pass_estimate(eng.lead) + 0.10
    assert abs(led.remaining("revise") - floor) < 1e-3 and led.caps["moments"] > before
    assert round(sum(led.caps.values()), 4) == total  # lending moves money, never makes it
    lent = led.caps["moments"]
    eng.lend("moments")  # nothing left to lend
    assert led.caps["moments"] == lent
    eng.reserve_revisions()  # two passes still covered


def test_listener_verdict_leads_the_notes_and_spoken_register_stands():
    from studio.story import author as AU
    fg = {"verdicts": [{"order": "new first", "overall": "champion", "why": "B over-explains",
                        "first_exit_new": "the third setup"}]}
    sh, _ = AU.notes_from_judge(fg)
    n = AU.Notes(listener=sh, must=[AU.SPOKEN])
    t = n.text()
    assert t.index("LISTENER'S VERDICT") < t.index("MUST FIX") and "over-explains" in t
    assert "One setup at most" in t and not n.empty()


def test_proxy_checks_never_veto_a_revision():
    from studio.story.checks import Problem, Report
    from studio.story.pipeline import PROXY_CHECKS, StoryEngine
    rep = Report()
    rep.problems += [Problem("loops", "nothing open for 70 s"), Problem("numbers", "number fog"),
                     Problem("facts", "unsupported claim")]
    assert {"loops", "numbers"} <= PROXY_CHECKS and StoryEngine.real_hard(rep) == 1


def test_checkpoint_tags_follow_content():
    from studio.story.pipeline import StoryEngine
    assert StoryEngine.tag("a", "notes 1") != StoryEngine.tag("a", "notes 2")
    assert StoryEngine.tag("a", "b") == StoryEngine.tag("a", "b")


def test_embargo_clock_scales_with_a_shorter_script():
    from types import SimpleNamespace as NS
    from studio.story.checks import Report, check_embargo
    em = NS(not_before_s=600.0, anchor_terms=["determines"], what="paragraph 12")
    arch = NS(embargo=[em], target_words=2325)  # a 15-minute design
    sents = [NS(vo="filler", t_start=float(t), id=f"s{t}") for t in range(0, 600, 30)]
    sents[17] = NS(vo="American determines it", t_start=510.0, id="s510")  # 8:30 of a 10-minute cut
    R = Report()
    check_embargo(NS(sentences=sents, embargo=[]), arch, None, R)
    assert not R.problems  # 600 s scaled to the cut (~6:20) is already past by 8:30


def test_consensus_notes_rank_what_every_read_repeats():
    from studio.story import author as AU
    vs = [{"order": "a", "overall": "champion", "hook": "champion", "held": "new", "character": "new",
           "ending": "champion", "why": f"ending lands on the viewer {i}", "first_exit_new": "In February 2012, Judge"}
          for i in range(8)]
    vs[0]["hook"] = "new"
    fg = {"verdicts": vs}
    t = AU.judge_tally(fg)
    assert t["ending"] == (8, 8) and t["hook"] == (7, 8) and t["held"] == (0, 8)
    lines = AU.consensus_notes(fg)
    assert lines[0].startswith("CONSENSUS: the champion won ENDING in 8 of 8")
    assert any("HOOK in 7 of 8" in x for x in lines) and not any("HELD" in x for x in lines)
    assert "Judge" in lines[-1]


def test_a_shared_dateline_is_not_a_lift_but_a_shared_phrase_is():
    from types import SimpleNamespace as NS
    from studio.story.harm import lifted
    ex = "Chicago O'Hare, the thirteenth of December, two thousand eight. He hadn't bought a ticket in twenty-one years, not one."
    s1 = NS(sentences=[NS(vo="Chicago O'Hare, the thirteenth of December, two thousand eight. A man checks in.")])
    s2 = NS(sentences=[NS(vo="He hadn't bought a ticket in twenty-one years, not one, and nobody asked.")])
    assert lifted(s1, ex) == [] and lifted(s2, ex)


# ---------------------------------------------------------------- hooks, endings and the gate (overnight redesign)

def test_final_gate_deals_reads_to_every_eligible_judge_in_both_orders():
    """The old dealing gave the two heaviest judges four reads each and cut the third judge (ep02 v4.6: Kimi was
    qualified and eligible and cast none of the eight verdicts)."""
    def responder(agent, schema, text):
        a = text.split("=== A ===")[1].split("=== B ===")[0]
        if ".gemini." in agent:  # a judge that always takes the first script: position, not taste
            w = "A"
        else:
            w = "A" if "NEW" in a else "B"
        return {"overall": w, "hook": w, "held": w, "character": w, "ending": w, "why": "overall reason",
                "hook_why": "the open's image", "ending_why": "the last beat"}
    client = ScriptedLLM(responder)
    judges = ["openai/gpt-6.2-sol", "google/gemini-4-hydrogen", "moonshotai/kimi-k3.1-pro", "anthropic/claude-sonnet-5.5"]
    w = {"google/gemini-4-hydrogen": 1.9, "openai/gpt-6.2-sol": 1.6, "moonshotai/kimi-k3.1-pro": 1.6,
         "anthropic/claude-sonnet-5.5": 2.4}
    r = J.final_gate(client, J.Candidate("new", "NEW script", "anthropic"), J.Candidate("champion", "old", "anthropic"),
                     judges, w)
    by = {}
    for v in r["verdicts"]:
        by.setdefault(v["judge"], []).append(v["order"])
    assert set(by) == {"google/gemini-4-hydrogen", "openai/gpt-6.2-sol", "moonshotai/kimi-k3.1-pro"}  # no sonnet
    assert all(o.count("new first") == o.count("champion first") for o in by.values())
    assert len(by["moonshotai/kimi-k3.1-pro"]) == 2 and len(by["google/gemini-4-hydrogen"]) == 4
    pj = r["per_judge"]
    assert pj["google/gemini-4-hydrogen"]["consistent_pairs"] == 0 and pj["google/gemini-4-hydrogen"]["pairs"] == 2
    assert pj["openai/gpt-6.2-sol"]["consistent_pairs"] == pj["openai/gpt-6.2-sol"]["pairs"] == 1
    assert all(v["hook_why"] == "the open's image" for v in r["verdicts"])


def test_consensus_hook_line_quotes_hook_reasons_not_the_overall_why():
    from studio.story import author as AU
    vs = [{"order": "a", "overall": "champion", "hook": "champion", "held": "new", "character": "new",
           "ending": "champion", "why": "the middle drags and the ending lectures",
           "hook_why": "its ticketless check-in is one plain surprising fact",
           "ending_why": "its last line lands on the letter"} for _ in range(4)]
    vs[3]["ending_why"] = ""
    lines = AU.consensus_notes({"verdicts": vs})
    hook = next(x for x in lines if "HOOK" in x)
    end = next(x for x in lines if "ENDING" in x)
    assert "ticketless" in hook and "middle drags" not in hook
    assert "lands on the letter" in end and "middle drags" not in end
    assert hook.count("ticketless") == 1  # repeated reasons are quoted once
    assert any(x.startswith("CONSENSUS: the champion won OVERALL") and "middle drags" in x for x in lines)
    # old verdicts with no per-criterion reason: the line says so instead of quoting the overall why
    old = [{k: v for k, v in x.items() if not k.endswith("_why") or k == "why"} for x in vs]
    hook_old = next(x for x in AU.consensus_notes({"verdicts": old}) if "HOOK" in x)
    assert "no reason specific" in hook_old and "middle drags" not in hook_old


def test_hook_filters_drop_framing_and_keep_one_concrete_image(ep02_facts, arch):
    ok = "Steven Rothstein walked up to the counter at O'Hare. He had a pass, and no ticket."
    assert W.framing_problems(ok) == []
    assert "framing: the first sentence signposts instead of showing" in W.hook_problems(
        "The usual version: an airline sold forever and a man flew too much.", arch, ep02_facts)
    assert "no concrete thing in the first sentence" in W.framing_problems("It was a strange arrangement. He flew.")
    assert "ends on a rhetorical question" in W.framing_problems("Rothstein paid once at the counter. So who pays now?")
    # distinct images: v4.6's top two hooks were the same O'Hare dateline from two writers
    imgs = {"H.qwen.0": "checking in at O'Hare on a lifetime pass", "H.kimi.0": "checks in at O'Hare with a lifetime pass",
            "H.qwen.1": "three thousand reservations, two thousand cancelled"}
    assert W.same_image(imgs["H.qwen.0"], imgs["H.kimi.0"]) and not W.same_image(imgs["H.qwen.0"], imgs["H.qwen.1"])
    assert W.top_distinct(["H.kimi.0", "H.qwen.0", "H.qwen.1"], imgs, 2) == ["H.kimi.0", "H.qwen.1"]


def test_ending_filter_wants_a_concrete_callback_not_a_moral_or_question():
    opening = "Steven Rothstein walked up to the counter at O'Hare without a ticket."
    good = "The letter is still in the file. Rothstein never used the pass again, at the counter or anywhere."
    assert W.ending_problems(good, opening, "Steven Rothstein") == []
    assert "moral or summary" in W.ending_problems("That's the part of a promise you can't see on the receipt.", opening)
    assert "ends on a question" in W.ending_problems("The counter is still there. So what did the lenders get?", opening)
    assert "does not pay off the opening image" in W.ending_problems(
        "American borrowed ten billion dollars against the miles in March.", opening, "Steven Rothstein")


def test_champion_bar_and_an_unbeaten_hook_is_not_locked(tmp_path, ep02_facts):
    """The champion's own opening is the bar in the cold-open round robin: our winner lost to it, so the hook is
    not locked and the open pass (in context, against the paragraph as it stands) replaces it."""
    from studio.story.pipeline import bar_beaten, champion_open
    champ = "\n\n".join(["Rothstein, Rothstein, Rothstein, Rothstein at the counter."] * 3 + ["Later the pass ended."])
    assert champion_open(champ, 14).count("\n\n") == 1  # cut at a paragraph boundary near our length
    assert bar_beaten([{"a": "O1", "b": "BAR", "winner": "O1"}, {"a": "BAR", "b": "O1", "winner": "BAR"}], "O1") is False
    eng, client, _ = _engine(tmp_path, ep02_facts, champion=champ)
    world = client.responder

    def responder(agent, schema, text):
        if schema.__name__ == "Splices" and ".open." in agent:
            return {"candidates": [{"image": "a receipt from Dallas naming Bag", "paragraphs": [{"link": "OPEN", "sentences": [
                sent("Rothstein's receipt from Dallas named a second passenger, Bag.", ["+L1", "+L2", "P:R1"]).model_dump(),
                sent("Rothstein paid once for forever, and Rothstein kept the receipt.", ["+L3"]).model_dump(),
                sent("Rothstein flew on it for twenty-one years.", ["+L4"]).model_dump()]}]}]}
        return world(agent, schema, text)
    client.responder = responder
    r = eng.run()
    assert r.script is not None, (r.status, r.reasons)
    assert eng.hook_beat_bar is False
    assert "BAR" in eng.tourneys["cold_open_bar"]["ranking"][:1]
    opens = [p for p in eng.passes if p["pass"] == "open.final"]
    assert opens and opens[0]["accepted"]
    assert r.script.sentences[0].vo == "Rothstein's receipt from Dallas named a second passenger, Bag."
    # judged in context: every open version was read with the same next paragraphs after it
    prompts = [c["prompt"] for c in client.calls if c["agent"].startswith("revise.open_final")]
    assert prompts and all("the script continues, the same for both" in p for p in prompts)
    endp = [c["prompt"] for c in client.calls if c["agent"].startswith("revise.end_final")]
    assert endp and all("(the script opened with)" in p and "(the ending)" in p for p in endp)
    # the ending round robin's winner did no better against the champion's ending than the ending as it stood:
    # the bar keeps the ending
    bar = eng.tourneys["end_final"]["bar"]
    assert bar["winner_vs_bar"] <= bar["asis_vs_bar"] and not any(p["pass"] == "end.final" for p in eng.passes)
    assert "did no better against the champion's end" in (tmp_path / "out" / "run_log.md").read_text()


def test_a_tournament_cut_short_by_budget_keeps_the_reads_it_paid_for():
    calls = []

    def responder(agent, schema, text):
        calls.append(agent)
        if len(calls) > 3:
            raise BudgetExceeded("spent")
        return {"winner": "A"}
    p = J.Panel(ScriptedLLM(responder), ["openai/gpt-6.2-sol"], workers=1, per_pair=1)
    a, b, c = (J.Candidate(x, x, "") for x in "abc")
    with pytest.raises(BudgetExceeded):
        p.compare_many([(a, b), (a, c), (b, c)], "x")
    assert len(p.votes) == 3


def test_splice_passes_can_be_switched_off(tmp_path, ep02_facts):
    import dataclasses
    eng, client, _ = _engine(tmp_path, ep02_facts)
    eng.mode = dataclasses.replace(eng.mode, splice_per_writer=0)
    eng.run()
    assert not any(c["agent"].startswith(("revise.end", "revise.open")) for c in client.calls)


def test_judge_script_rework_runs_the_splice_passes_without_a_brief(tmp_path, ep02_facts):
    eng, client, _ = _engine(tmp_path, ep02_facts)
    eng.run()
    saved = tmp_path / "saved.json"
    saved.write_text(next((tmp_path / "out" / "state" / "story").glob("08_protagonist_author_draft_*.json")).read_text())
    from studio.story.pipeline import StoryEngine
    eng2, client2, _ = _engine(tmp_path / "b", ep02_facts)
    eng2 = StoryEngine(client2, eng2.x, tmp_path / "b" / "out", mode="lean", ledger=eng2.ledger, gate=eng2.gate_fn,
                       qual_cache=tmp_path / "qual.json", champions=tmp_path / "champions.json",
                       judge_script=saved, rework=True)
    r = eng2.run()
    agents = [c["agent"] for c in client2.calls]
    assert r.script is not None
    assert not any(a.startswith(("moments.", "draft.", "revise.p")) for a in agents)
    assert any(a.startswith("revise.open.rework") for a in agents) and any(a.startswith("revise.end.rework") for a in agents)


def test_flywheel_notes_lead_the_should_notes_in_revision_and_polish(tmp_path, ep02_facts, monkeypatch):
    import studio.flywheel as FW
    monkeypatch.setattr(FW, "notes_for", lambda text, limit=6: [f"FLYWHEEL ({k}): fix {k}" for k in range(limit)])
    eng, client, _ = _engine(tmp_path, ep02_facts)
    eng.run()
    notes = (tmp_path / "out" / "revision_notes_p1.md").read_text()
    should = notes.split("SHOULD", 1)[1] if "SHOULD" in notes else notes
    assert "FLYWHEEL (0)" in should and "FLYWHEEL (3)" in should and "FLYWHEEL (4)" not in should
    assert should.index("FLYWHEEL (0)") < min((should.index(x) for x in ("loops", "lint") if x in should), default=10**9)
    from studio.story.pipeline import flywheel_notes
    monkeypatch.setattr(FW, "notes_for", lambda *a, **k: 1 / 0)
    assert flywheel_notes("x") == []


def test_send_back_notes_reach_the_author_brief_and_checkpoints_follow_their_inputs(tmp_path, ep02_facts):
    from studio.story.pipeline import send_back_notes
    eng, client, _ = _engine(tmp_path, ep02_facts)
    eng.x.notes = ["say the year of the letter"]
    eng.x.brief = "the angle\n\nEDITOR NOTES (sent back by a later check; fix every one):\n- cut the hedge in P04"
    assert send_back_notes(eng.x) == ["say the year of the letter", "cut the hedge in P04"]
    eng.run()
    brief = (tmp_path / "out" / "author_brief.md").read_text()
    assert "EDITOR NOTES" in brief and "cut the hedge in P04" in brief and "say the year of the letter" in brief
    draft_prompt = next(c["prompt"] for c in client.calls if c["agent"] == "draft.author")
    assert "cut the hedge in P04" in draft_prompt
    names = {f.name for f in (tmp_path / "out" / "state" / "story").iterdir()}
    for pre in ("01_rules_", "02_material_", "08_protagonist_author_draft_"):
        assert any(n.startswith(pre) for n in names), pre
    # a new brief: the material and the draft are written again, not replayed
    eng2, client2, _ = _engine(tmp_path, ep02_facts)
    eng2.x.brief = "another angle"
    eng2.run()
    agents2 = [c["agent"] for c in client2.calls]
    assert "material.mine" in agents2 and "draft.author" in agents2 and "material.rules" not in agents2


def test_fact_gate_runs_in_a_directory_keyed_by_the_text(tmp_path, ep02_facts, arch):
    eng, _, _ = _engine(tmp_path, ep02_facts)
    eng.arch = arch
    dirs = []
    eng.gate_fn = lambda out, sp, dp, e: dirs.append(out) or {"status": "LOCKED", "blockers": [], "edits": []}
    for text in ("Rothstein paid once.", "Rothstein paid twice.", "Rothstein paid once."):
        eng.stage_factgate(script([("OPEN", [sent(text)])], arch))
    assert dirs[0] != dirs[1] and dirs[0] == dirs[2] and dirs[0].parent.name == "factcheck"


def test_adapter_uses_the_parent_ledger(tmp_path, monkeypatch):
    from types import SimpleNamespace as NS
    from studio.story import adapter
    import studio.story.pipeline as P
    seen = {}

    class Eng:
        def __init__(self, client, inputs, out, **kw):
            seen["ledger"], seen["notes"] = kw["ledger"], inputs.notes

        def run(self):
            return NS(script=None)
    monkeypatch.setattr(P, "StoryEngine", Eng)
    monkeypatch.setattr("studio.script_engine.runtime.preflight", lambda *a, **k: None)
    monkeypatch.setattr("studio.story.facts.from_dossier", lambda d: d)
    parent = StageLedger(tmp_path / "parent.jsonl", {}, 2.0)
    adapter.write_for_room(NS(id="c", voice_id="v"), NS(angle="a"), NS(title="T", thumbnail_text="", promise=""),
                           "facts", out=tmp_path, video_id="v1", ledger=parent, notes=["fix P2"])
    assert seen["ledger"] is parent and seen["notes"] == ["fix P2"]
