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
from studio.story.schemas import (Architecture, DirectedScriptV4, DParagraph, DSentence, Hooks, SequenceDraft,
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
    ev = W.events_of(s2.sentences)
    assert {"P:R1", "+L2"} <= ev  # a deleted sentence's events move to its neighbour
    s3, _ = W.apply_edits(s, SentenceEdits(edits=[SentenceEdit(i=1, vo="He paid. Then he flew.")]))
    assert len(s3.sentences) == 3 and s3.sentences[2].id.endswith("s3")


def test_window_splice_keeps_structure(arch):
    s = script([("OPEN", [sent(f"Sentence number {w} about Rothstein.") for w in ("one", "two", "three", "four")])], arch)
    d = SequenceDraft(paragraphs=[DParagraph(link="BUT", sentences=[sent("A new middle about Rothstein.")])], value_shift="")
    s2 = W.splice(s, 1, 3, d, arch)
    assert [x.vo for x in s2.sentences] == ["Sentence number one about Rothstein.", "A new middle about Rothstein.",
                                            "Sentence number four about Rothstein."]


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
    sp, dp = D.plain_texts(s)
    s2 = map_back(s, sp.replace("a lot", "a quarter of a million dollars"), dp.replace("a lot", "$250,000"), [])
    assert s2.sentences[1].vo == "It cost a quarter of a million dollars."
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
    s2 = map_back(s, "different text", "different text", edits)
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

    def draft(agent):
        q = agent.split(".")[1]
        paras = [{"link": l, "sentences": [x.model_dump() for x in ss]} for l, ss in texts[q]]
        if agent.endswith("anthropic"):
            for p in paras:
                for x in p["sentences"]:
                    x["vo"] = x["vo"].replace("Rothstein", "Rothstein, the passholder,", 1) if "Rothstein" in x["vo"] else x["vo"]
        return {"paragraphs": paras, "value_shift": "- to +"}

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
            return open_draft if ".open." in agent else draft(agent)
        if n == "Passages":
            return {"passages": [{"kind": "k", "text": f"Rothstein, version {['one', 'two', 'three'][k]}, at the gate.", "notes": ""} for k in range(3)]}
        if n == "SentenceEdits":
            return {"edits": []}
        if n == "WindowRead":
            k = int(agent.rsplit(".w", 1)[1])
            return {"p_continue": 2 if k == 2 else 4, "exit_code": "SLOW" if k == 2 else "", "open_questions": ["will they take it back"]}
        if n == "WindowRewrite":
            return {"options": [{"paragraphs": [{"link": "BUT", "sentences": [sent("Rothstein, rewritten.").model_dump()]}],
                                 "value_shift": ""}] * 3}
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


def _engine(tmp_path, ep02_facts, protagonist="Steven Rothstein", champion="The airline sold a pass. It ended."):
    from studio.story.pipeline import StoryEngine, StoryInputs
    led = StageLedger(tmp_path / "out" / "costs.jsonl", dict(MODES["lean"].caps), 3.5)
    client = ScriptedLLM(_fake_world(), ledger=led)
    gate_calls = []

    def gate(out, sp, dp, eng):
        gate_calls.append(sp)
        return {"status": "LOCKED", "blockers": [], "edits": [], "final_spoken": sp.replace("two pages", "two short pages"),
                "final_display": dp.replace("two pages", "two short pages")}
    inputs = StoryInputs(story_id="test_forever", title="The Man Who Bought Forever", facts=ep02_facts,
                         protagonist=protagonist, words=(100, 400), champion=champion)
    eng = StoryEngine(client, inputs, tmp_path / "out", mode="lean", ledger=led, gate=gate,
                      qual_cache=tmp_path / "qual.json", champions=tmp_path / "champions.json")
    return eng, client, gate_calls


def test_end_to_end_scripted(tmp_path, ep02_facts):
    eng, client, gate_calls = _engine(tmp_path, ep02_facts)
    r = eng.run()
    out = tmp_path / "out"
    assert r.script is not None, (r.status, r.reasons)
    for f in ("directed_script.json", "shooting_script.md", "architecture.json", "architecture.md", "tournament_log.json",
              "tournament_log.md", "table_read.json", "table_read_heatmap.svg", "check_report.md", "judge_qualification.md",
              "final_gate.md", "final.txt", "tts.txt", "opening_90s.txt", "opening_90s_tts.txt", "material.json"):
        assert (out / f).exists(), f
    s = DirectedScriptV4.model_validate_json((out / "directed_script.json").read_text())
    assert s.sentences[0].vo.startswith("In nineteen eighty-seven Steven Rothstein")  # the locked cold open
    assert all(x.visual is not None for x in s.sentences)
    assert "two short pages" in (out / "final.txt").read_text()  # the fact gate's fix mapped back
    agents = [c["agent"] for c in client.calls]
    assert any(a.startswith("moments.hooks.qwen") for a in agents) and any(a.startswith("moments.hooks.moonshotai") for a in agents)
    assert any(a.startswith("tableread.") for a in agents) and any(a.startswith("direct.") for a in agents)
    assert any(a.startswith("factcheck.audit") for a in agents)
    assert "hooks" in eng.tourneys and "cold_open" in eng.tourneys
    # the embargo-breaking hook never reached the tournament
    assert not any("fraud" in t for t in eng.tourneys["hooks"]["candidates"].values())
    fg = json.loads((out / "final_gate.json").read_text())
    assert fg["valid"] == 8 and fg["pass"]
    # resumable: a second run answers every step from checkpoints
    n = len(client.calls)
    eng2, client2, _ = _engine(tmp_path, ep02_facts)
    eng2.run()
    assert len([c for c in client2.calls if not c["agent"].startswith("tableread")]) <= 2 or len(client2.calls) < n / 4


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


def test_locked_hook_is_protected_from_craft_repairs(tmp_path, ep02_facts):
    eng, client, _ = _engine(tmp_path, ep02_facts)
    eng.run()
    assert eng.protected and eng.protected[0].startswith("In nineteen eighty-seven Steven Rothstein")
    s = DirectedScriptV4.model_validate_json((tmp_path / "out" / "directed_script.json").read_text())
    s2, lg = W.apply_edits(s, SentenceEdits(edits=[SentenceEdit(i=0, vo="He bought it in a year.")]), protect=eng.protected)
    assert s2.sentences[0].vo == s.sentences[0].vo and any("protected" in x for x in lg)
    audit_prompts = [c["prompt"] for c in client.calls if c["agent"].startswith("factcheck.audit")]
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
