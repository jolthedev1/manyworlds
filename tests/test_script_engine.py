"""Script Engine v2: markup, chunking and diagnostics in code; craft loading; the budget; and the whole
writers' room end to end on a scripted fake model."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from studio.script_engine import text as T
from studio.script_engine.craft import BUILTIN_RULES, load_craft
from studio.script_engine.engine import BudgetExceeded, EngineConfig, Ledger, ScriptEngine, replace_sentence
from studio.script_engine.voice import CallableReader, EstimateReader

MARKED = """# ACT 1: The coupon
In June twenty twenty, United put a price on its frequent flyer program. [[open:L1]] Why would anyone believe it?
{{the 8-K, highlighted}} About twenty-two billion dollars. [[/hook]]

# ACT 2: The swipe
[[open:L2]] Every swipe of a card buys miles. The bank pays real money for them. [[close:L2]]
[[turn:T1]] That is not a coupon anymore. It is a currency.

The lenders said yes. [[close:L1]] The end."""


def test_spoken_strips_markup_and_keeps_paragraphs():
    sp = T.spoken(MARKED)
    assert "[[" not in sp and "{{" not in sp and "ACT" not in sp
    assert sp.count("\n\n") == 2
    assert sp.startswith("In June twenty twenty, United")
    assert "Why would anyone believe it? About twenty-two" in sp


def test_tags_have_times():
    tg = T.tags(MARKED, wpm=60)  # one word a second
    kinds = [(t.kind, t.id) for t in tg]
    assert kinds[0] == ("open", "L1") and ("/hook", None) in kinds
    hook = next(t for t in tg if t.kind == "/hook")
    assert hook.word == len(T.spoken(MARKED.split("[[/hook]]")[0]).split())


def test_chunks_roundtrip_and_cover_every_word():
    long = "\n\n".join(" ".join(f"w{i}x{j}." for j in range(30)) for i in range(6))
    ch = T.chunk(long, wpm=150, seconds=20)
    assert len(ch) >= 3
    assert T.spoken(T.join_chunks(ch)).split() == T.spoken(long).split()
    assert ch[0].start == 0 and all(a.end == pytest.approx(b.start) for a, b in zip(ch, ch[1:]))


def test_chunk_keeps_headings_with_their_paragraph():
    ch = T.chunk(MARKED, wpm=155, seconds=10)
    assert all(not c.marked.strip().endswith("ACT 2: The swipe") for c in ch)
    assert T.spoken(T.join_chunks(ch)) == T.spoken(MARKED)


def test_diagnose_finds_digits_banned_loops_and_gaps():
    bad = ("It cost $5 billion in 2020. Let that sink in. [[open:L1]] [[open:L2]] [[open:L3]] [[open:L4]] "
           + "word " * 200 + "[[close:L3]] [[close:L2]] [[close:L4]] Done.")
    d = T.diagnose(bad, wpm=155, banned=["let that sink in"])
    text = "\n".join(d.problems)
    assert "digits" in text and "symbols" in text and "let that sink in" in text
    assert "loops open at once" in text
    assert "L3 closes before L2" in text
    assert "L1 never closes" in text
    assert "no [[/hook]] marker" in text
    assert "no turn, open or close between" in text


def test_diagnose_clean_script_and_central_loop_closes_last():
    d = T.diagnose(MARKED, wpm=155, banned=["let that sink in"])
    assert not any("closes before" in p or "never closes" in p or "digits" in p for p in d.problems)
    assert d.hook_ends is not None


def test_number_density():
    s = "It was twenty-two billion, then eleven billion, then forty million a day. " + "calm words here. " * 40
    d = T.diagnose(s + "[[/hook]]", wpm=155, banned=[])
    assert any("three figures" in p for p in d.problems)


def test_house_craft_yaml_feeds_lint_rubric_and_prompts():
    from studio.script_engine.craft import HOUSE_CRAFT
    if not HOUSE_CRAFT.exists():
        pytest.skip("no studio/craft/house_craft.yaml")
    c = load_craft()
    assert c.source == "house_craft.yaml" and c.path is not None
    block = c.prompt_block()
    # nothing is truncated: the monetisation and audio sections and the banned patterns reach the writer
    assert "numbered_answers" in block and "MONETIZATION GUARDRAILS" in block and "AUDIO" in block
    assert "contrastive_negation" in block and "(?i)" not in block  # pattern ids and reasons, not regexes
    assert c.rubric and c.exit_codes and len(c.personas) >= 4
    lt = c.lint("It wasn't a coupon. It was a currency. It wasn't a loan. It was a cage. Let that sink in.")
    assert any("contrastive_negation" in h for h in lt["hard"]) and any("let that sink in" in h for h in lt["hard"])
    d = T.diagnose("It wasn't a coupon. It was a currency. It wasn't a loan. It was a cage. [[/hook]]",
                   wpm=c.wpm, banned=c.banned, extra=c.lint("It wasn't a coupon. It was a currency. It wasn't a loan. "
                                                            "It was a cage.")["problems"])
    assert any(p.startswith("house lint: contrastive_negation") for p in d.problems)


def test_craft_falls_back_and_reads_any_yaml_shape(tmp_path):
    c = load_craft(tmp_path / "missing.yaml")
    assert c.source == "built-in" and c.rules == BUILTIN_RULES and "NON-NEGOTIABLES" in c.prompt_block()
    y = tmp_path / "house_craft.yaml"
    y.write_text("hooks:\n  rules:\n    - Confirm the click in 5 seconds\npacing:\n  narration_wpm: 162\n"
                 "language:\n  banned_phrases: [smash that like, In this essay]\n"
                 "panel:\n  personas:\n    - name: Ana\n      who: a nurse on night shift\n")
    c = load_craft(y)
    assert c.source == "house_craft.yaml" and c.wpm == 162
    assert "smash that like" in c.banned and "in this essay" in c.banned
    assert "Confirm the click in 5 seconds" in c.rules and BUILTIN_RULES in c.rules
    assert c.personas and "nurse" in c.personas[0]


def test_ledger_caps_and_persists(tmp_path):
    lg = Ledger(tmp_path / "c.jsonl", cap=0.05)
    lg.log(agent="engine.draft", provider="openrouter", model="m", unit="tokens", quantity=1, usd=0.03)
    lg.check("engine.x")
    lg.log(agent="engine.panel.r0.p1", provider="openrouter", model="m", unit="tokens", quantity=1, usd=0.03)
    with pytest.raises(BudgetExceeded):
        lg.check("engine.x")
    again = Ledger(tmp_path / "c.jsonl", cap=1.0)
    assert again.total == pytest.approx(0.06) and again.by_stage() == {"draft": 0.03, "panel": 0.03}


def test_replace_sentence_across_markup():
    m = "First line. Every swipe [[open:L2]] buys {{card}} miles. Last line."
    out = replace_sentence(m, "Every swipe buys miles.", "Each swipe buys miles from the airline.")
    assert "Each swipe buys miles from the airline. [[open:L2]]" in out and "First line." in out


def test_readers(tmp_path):
    r = EstimateReader(wpm=120).read("one two three\n\nfour", tmp_path)
    assert r.seconds == pytest.approx(4 * 0.5 + 0.5) and not r.measured
    r2 = CallableReader(lambda t, p: 12.34).read("x", tmp_path)
    assert r2.measured and r2.seconds == 12.3 and r2.audio == "table_read.wav"


# ---------------------------------------------------------------- end to end on a fake model

ANGLE = {"title": "The Coupon Worth Two Airlines", "thumbnail": "$22B vs $11.5B", "logline": "l",
         "central_question": "why?", "surprise": "s", "stakes": "st", "protagonist": "United", "takeaway": "t",
         "saturation": "nobody has told the loan itself",
         "visual_engine": "v", "cold_open": "c", "shape": "sh", "risk": "r"}

DRAFT = """# ACT 1: Hook
United priced its frequent flyer program at about twenty-two billion dollars. [[open:L1]] The whole airline's stock
was worth about eleven and a half. [[/hook]]

# ACT 2: Swipe
[[turn:T1]] Every swipe of a card buys miles, and the bank pays cash for them. That is a currency.

[[turn:T2]] In the spring of twenty twenty, flying stopped, and the cash still came in. The lenders lent anyway.

[[close:L1]] It was never a coupon. It was a bank."""


class ScriptedLLM:
    """Answers by agent prefix; records calls (agent, model)."""

    def __init__(self, n_personas: int):
        self.calls: list[tuple[str, str]] = []
        self.n = n_personas

    def structured(self, *, system, prompt, schema, agent, video_id=None, effort=None, tools=None, model=None, images=None):
        self.calls.append((agent, model))
        a = agent.removeprefix("engine.")
        if a == "angles.generate":
            out = {"angles": [{**ANGLE, "id": f"A{i}", "title": f"Title {i}"} for i in range(1, 4)]}
        elif a.startswith("angles.score"):
            out = {"scores": [{"id": f"A{i}", "reasons": "ok", "surprise": 5 + i, "stakes": 5, "central_question": 5,
                               "visualisability": 5, "takeaway": 5, "packaging": 5, "supportable": 5,
                               "freshness": 6, "people": 5} for i in range(1, 4)]}
        elif a.startswith("angles.pair"):
            out = {"reasoning": "A is better", "winner": "A", "margin": "clear"}
        elif a == "bible":
            out = {"title": "The Coupon", "thumbnail": "$22B", "runtime_minutes": 0.5, "runtime_rationale": "tiny test",
                   "central_question": "why?", "narrator": "dry", "stakes": "s", "payoff": "p", "takeaway": "t",
                   "characters": [{"name": "United", "kind": "institution", "want": "cash", "obstacle_or_argument": "o"}],
                   "turns": [{"id": "T1", "at": "0:10", "reveal": "r", "why_it_reframes": "w"}],
                   "loops": [{"id": "L1", "question": "q", "opens_at": "0:03", "closes_at": "0:40"}],
                   "motifs": [{"motif": "coupon", "appearances": ["0:05 a coupon"]}],
                   "acts": [{"name": "1", "span": "0:00-0:30", "purpose": "p", "beats": ["b"], "visual_idea": "v"}],
                   "spine": {"name": "Money Pipe", "grammar": "flow = thickness", "tokens": ["United: blue seal"],
                             "states": [{"act": "1", "state": "swipe to Chase to MileagePlus"}]},
                   "cold_open": "c", "ending": "e", "facts_to_feature": [{"fact": "f", "treatment": "t"}],
                   "facts_to_leave_out": []}
        elif a == "draft":
            out = {"script": DRAFT, "notes": "n"}
        elif a.startswith("pass."):
            out = {"changes": [f"{a} change"], "script": DRAFT.replace("That is a currency.", "That is a currency, printed in Chicago.")
                   if a == "pass.voice" else DRAFT}
        elif a == "hook.options":
            out = {"options": [{"lens": "document", "text": "\"Twelve times.\" That is the line in the filing. United said its "
                                                            "miles were worth about twenty-two billion dollars. [[open:L1]] [[/hook]]"}]}
        elif a.startswith("hook.vote"):
            import re
            blocks = re.findall(r"CANDIDATE (\d+)\n(.*?)(?=\n\nCANDIDATE|\n\nRank)", prompt, re.S)
            best = [int(k) for k, t in blocks if "Twelve times" in t]
            rest = [int(k) for k, t in blocks if "Twelve times" not in t]
            out = {"reasoning": "the document one", "ranking": best + rest,
                   "keep_watching": [0.8 if "Twelve times" in t else 0.6 for _, t in blocks]}
        elif a.startswith("panel.r"):
            # parse the chunk ids from the prompt; round 0 is bored by C01, later rounds are fine
            import re
            ids = re.findall(r"^(C\d\d) \[", prompt, re.M)
            bored = a.startswith("panel.r0")
            out = {"chunks": [{"id": c, "reaction": "meh", "curiosity": 3 if (bored and c == "C01") else 7, "clarity": 7,
                               "boredom": 8 if (bored and c == "C01") else 3, "p_leave": 0.3 if (bored and c == "C01") else 0.02,
                               "click_away": bored and c == "C01", "reason": "slow",
                               "code": "SLOW" if (bored and c == "C01") else ""} for c in ids],
                   "got_out_of_it": "miles are money", "best_moment": "b", "worst_moment": "w", "would_recommend": True}
        elif a.startswith("rewrite.r"):
            out = {"diagnosis": "slow start", "rewrites": [{"id": "C01", "text": "# ACT 1: Hook\nTwenty-two billion dollars. "
                   "[[open:L1]] That is what United said its miles were worth. [[/hook]]"}]}
        elif a.startswith("facts.gate"):
            n_gate = sum(1 for c, _ in self.calls if c.startswith("engine.facts.gate"))
            claims = [{"sentence": 0, "claim": "c", "status": "supported", "source": "8-K", "note": "", "fix": ""}]
            if n_gate == 1:
                claims.append({"sentence": 1, "claim": "lenders", "status": "unsupported", "source": "", "note": "n",
                               "fix": "That is what United said its miles were worth, by its own math."})
            out = {"claims": claims}
        elif a == "display":
            import re
            lines = re.findall(r"^\[\d+\] (.*)$", prompt, re.M)
            out = {"lines": [re.sub("twenty-two billion dollars", "$22 billion", ln, flags=re.I) for ln in lines]}
        elif a.startswith("ab.judge"):
            new_first = prompt.index("by its own math") < prompt.index("SCRIPT 2")
            w, l = ("1", "2") if new_first else ("2", "1")
            out = {"reasoning": "the new one is livelier", "entertaining": w, "clarity_for_the_ear": l, "takeaway": w,
                   "originality": w, "trust": "tie", "retention_1": 0.5 if new_first else 0.3,
                   "retention_2": 0.3 if new_first else 0.5, "overall": w, "confidence": "medium"}
        else:
            raise AssertionError(f"unexpected agent {agent}")
        return schema.model_validate(out)


def test_engine_end_to_end(tmp_path):
    personas = ["p0 analyst", "p1 dad"]
    cfg = EngineConfig(out_dir=tmp_path / "lab", n_angles=3, shortlist=2, panel_rounds=2, personas=personas,
                       chunk_seconds=8, hook_options=1, workers=2,
                       models={"writer": "w", "angle_critics": ["c1"], "pair_judges": ["j1", "j2"], "panel": ["p"],
                               "facts": "f", "display": "d", "ab_judges": ["x1", "x2", "x3"]})
    llm = ScriptedLLM(len(personas))
    eng = ScriptEngine(llm, cfg, craft=load_craft(tmp_path / "none.yaml"))
    res = eng.run("DOSSIER TEXT", prior_angle="The Airline That Became a Bank", old_script="Old script. It was fine.")
    out = cfg.out_dir
    # the room ran every stage, writing on the writer model and judging on others
    agents = [a for a, _ in llm.calls]
    assert agents[0] == "engine.angles.generate"
    assert {m for a, m in llm.calls if a.startswith("engine.angles.pair")} == {"j1", "j2"}
    assert all(m == "w" for a, m in llm.calls if a.split(".")[1] in ("draft", "bible", "pass"))
    assert [a for a in agents if a.startswith("engine.pass.")] == [
        "engine.pass.specificity", "engine.pass.voice", "engine.pass.rhythm", "engine.pass.loops"]
    # the tournament picked the angle with the best rubric among winners in both orders
    assert res["tournament"].winner in ("A3", "A2")
    # the hook tournament swapped in the document open (ranked first by both personas)
    assert res["hook"].winner == 1 and "Twelve times" in (out / "drafts/05_hook.txt").read_text()
    # round 0 flagged C01, it was rewritten, round 1 passed and was kept
    assert not res["rounds"][0].passed and res["rounds"][0].failing[0] == "C01"
    assert res["rounds"][1].passed
    # the fact gate fixed the unsupported sentence and re-checked
    assert "by its own math" in res["final"]
    assert "unsupported" not in {c.status for c in res["facts"].claims}
    # final and display: same sentences, numbers in words vs numerals
    fin, disp = (out / "final.txt").read_text(), (out / "final_display.txt").read_text()
    assert "[[" not in fin and "{{" not in fin and not any(ch.isdigit() for ch in fin)
    assert len(T.sentences(fin)) == len(T.sentences(disp))
    assert "$22 billion" in disp
    # blind A/B mapped back to old/new whatever the order
    assert res["ab"].wins_new == 3 and {v["order"] for v in res["ab"].verdicts} <= {"new first", "old first"}
    assert all(v["retention_new"] == 0.5 and v["criteria"]["clarity_for_the_ear"] == "old" for v in res["ab"].verdicts)
    for f in ("angles.md", "story_bible.md", "panel.md", "facts.md", "ab.md", "README.md", "diagnostics.md",
              "hook_tournament.md", "final_marked.txt"):
        assert (out / f).exists(), f
    # resume: a second run loads every stage from state/ and calls nothing
    n = len(llm.calls)
    ScriptEngine(llm, cfg, craft=load_craft(tmp_path / "none.yaml")).run(
        "DOSSIER TEXT", prior_angle="x", old_script="Old script. It was fine.")
    assert len(llm.calls) == n


def test_engine_stops_at_budget(tmp_path):
    cfg = EngineConfig(out_dir=tmp_path / "lab", budget_usd=0.01, models={"writer": "w"})
    lg = Ledger(tmp_path / "lab" / "costs.jsonl", 0.01)
    lg.log(agent="engine.x", provider="p", model="m", unit="t", quantity=1, usd=0.02)
    eng = ScriptEngine(ScriptedLLM(1), cfg, ledger=lg, craft=load_craft(tmp_path / "none.yaml"))
    with pytest.raises(BudgetExceeded):
        eng.angles("d")


class HouseScriptedLLM(ScriptedLLM):
    """ScriptedLLM plus the house-craft stages: the editor's rubric and the lint fixes. The last pass
    plants a banned phrase so the lint gate has something to block."""

    def structured(self, *, system, prompt, schema, agent, video_id=None, effort=None, tools=None, model=None, images=None):
        import re
        a = agent.removeprefix("engine.")
        if a.startswith("rubric.r"):
            self.calls.append((agent, model))
            ids = re.findall(r"^- (\w+): ", prompt, re.M)
            return schema.model_validate({"scores": [{"id": i, "why": "ok", "score": 8} for i in ids],
                                          "weakest_moment": "none"})
        if a.startswith("lint."):
            self.calls.append((agent, model))
            sents = dict(re.findall(r"^\[(\d+)\] (.*)$", prompt, re.M))
            fixes = [{"id": k, "text": v.replace(" Let that sink in.", "").replace("Let that sink in.", "Chase kept paying.")}
                     for k, v in sents.items() if "sink in" in v.lower()]
            return schema.model_validate({"fixes": fixes})
        out = super().structured(system=system, prompt=prompt, schema=schema, agent=agent, model=model)
        if a == "pass.loops":  # the last pass, so the plant survives into the panel and the lint gate
            out.script = out.script.replace("That is a currency.", "That is a currency. Let that sink in.")
        return out


def test_engine_with_house_craft_gates(tmp_path):
    from studio.script_engine.craft import HOUSE_CRAFT
    if not HOUSE_CRAFT.exists():
        pytest.skip("no studio/craft/house_craft.yaml")
    cfg = EngineConfig(out_dir=tmp_path / "lab", n_angles=3, shortlist=2, panel_rounds=2, personas=["p0", "p1"],
                       chunk_seconds=8, hook_options=1, workers=2, market="Wendover owns 'airlines are banks'.",
                       visual_brief="The Money Pipe.",
                       models={"writer": "w", "angle_critics": ["c1"], "pair_judges": ["j1"], "panel": ["p"],
                               "facts": "f", "display": "d", "ab_judges": ["x1"], "rubric": "r"})
    llm = HouseScriptedLLM(2)
    res = ScriptEngine(llm, cfg, craft=load_craft()).run("DOSSIER", old_script="Old. Fine.")
    agents = [a for a, _ in llm.calls]
    # the market notes reach the angle room and its critics; the visual brief reaches the bible
    gen = next(c for c in llm.calls if c[0] == "engine.angles.generate")
    assert gen and any(a.startswith("engine.rubric.r") for a in agents)
    assert res["rounds"][0].rubric["total"] == 8.0 and "passed" in res["rounds"][0].rubric
    # the planted banned phrase was blocked by the lint gate and fixed
    assert any(a.startswith("engine.lint.") for a in agents)
    assert "sink in" not in res["final"].lower() and not res["lint"]["hard"]
    assert (cfg.out_dir / "lint.md").exists() and "Money Pipe" in (cfg.out_dir / "story_bible.md").read_text()


class LosingFirstLLM(ScriptedLLM):
    """The first blind A/B goes to the old script; the revision written from the judges' reasons wins."""

    def structured(self, *, system, prompt, schema, agent, video_id=None, effort=None, tools=None, model=None, images=None):
        a = agent.removeprefix("engine.")
        if a.startswith("abrevise.r"):
            self.calls.append((agent, model))
            assert "preferred the other script" in prompt and "Old script" not in prompt  # reasons, never the rival
            return schema.model_validate({"changes": ["set up the image first"],
                                          "script": DRAFT.replace("That is a currency.", "That is a currency now, revised.")})
        if a == "facts.gater1":
            self.calls.append((agent, model))
            return schema.model_validate({"claims": [{"sentence": 0, "claim": "c", "status": "supported", "source": "s",
                                                      "note": "", "fix": ""}]})
        if a.startswith("ab.judge"):
            self.calls.append((agent, model))
            revised = "revised" in prompt
            new_first = prompt.index("United") < prompt.index("Old script")
            pick_new = "1" if new_first else "2"
            pick = pick_new if revised else ("2" if new_first else "1")
            return schema.model_validate({"reasoning": "r", "entertaining": pick, "clarity_for_the_ear": pick,
                                          "takeaway": pick, "originality": pick, "trust": pick, "retention_1": 0.4,
                                          "retention_2": 0.4, "overall": pick, "confidence": "low"})
        return super().structured(system=system, prompt=prompt, schema=schema, agent=agent, model=model)


def test_engine_revises_after_losing_the_ab(tmp_path):
    cfg = EngineConfig(out_dir=tmp_path / "lab", n_angles=3, shortlist=2, panel_rounds=1, personas=["p0"],
                       chunk_seconds=8, hook_options=1, workers=2,
                       models={"writer": "w", "angle_critics": ["c1"], "pair_judges": ["j1"], "panel": ["p"],
                               "facts": "f", "display": "d", "ab_judges": ["x1", "x2", "x3"]})
    res = ScriptEngine(LosingFirstLLM(1), cfg, craft=load_craft(tmp_path / "none.yaml")).run(
        "DOSSIER", old_script="Old script. It was fine.")
    rounds = res["ab_rounds"]
    assert (rounds[0].wins_new, rounds[1].wins_new) == (0, 3)
    out = cfg.out_dir
    assert "revised" in (out / "final.txt").read_text() and "revised" not in (out / "revisions/r0_final.txt").read_text()
    assert "round 1" in (out / "ab.md").read_text()
    assert len(T.sentences((out / "final.txt").read_text())) == len(T.sentences((out / "final_display.txt").read_text()))
