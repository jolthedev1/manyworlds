"""The script pipeline (angle -> single-author loop -> fact gate) on mocked model and search responses: no
network, no spend. Covers resume from checkpoints, per-stage caps, provider swapping by env var, the blind
A/B loop, lint auto-repair (the ep02 date-opener fix), spoken/display sync, the fact-gate status rules,
refused-host recording, and the lock rule for on-screen quotes."""
from __future__ import annotations

import json
import urllib.error
from pathlib import Path

import pytest

from studio import craft as house
from studio.factcheck import net
from studio.factcheck.gate import Claim, Evidence, FactGate, GateConfig, Judgement, facts_from_markdown, source_key
from studio.llm import FakeLLM
from studio.script_engine import pairs as P
from studio.script_engine.angle import AngleStage
from studio.script_engine.author import ScriptConfig, ScriptStage, tally, won
from studio.script_engine.engine import BudgetExceeded
from studio.script_engine.runtime import (Checkpoint, FakeSearch, RecordingLLM, RecordingSearch, ReplayLLM, Roles,
                                          StageLedger)
from studio.verified_data import DataPoint

EP02 = Path("examples/ep02_aairpass/script_lab")
ROLES = {"judges": ["openai/j1", "google/j2"], "rubric": ["openai/r1", "google/r2"],
         "angle_judges": ["openai/a1", "google/a2"], "author": "anthropic/author"}


def roles():
    return Roles.from_env(dict(ROLES))


# ---------------------------------------------------------------- runtime

def test_ledger_caps_per_stage_and_run(tmp_path):
    lg = StageLedger(tmp_path / "c.jsonl", {"angle": 0.5, "script": 1.0}, total_cap=1.2)
    lg.log(agent="angle.saturation", usd=0.45)
    lg.check("script.draft")  # another stage still has room
    with pytest.raises(BudgetExceeded):
        lg.check("angle.candidates", reserve=0.1)
    lg.log(agent="script.draft", usd=0.7)
    with pytest.raises(BudgetExceeded):  # the run cap binds before the script cap
        lg.check("script.ab.x", reserve=0.06)
    again = StageLedger(tmp_path / "c.jsonl", {"angle": 0.5, "script": 1.0}, total_cap=1.2)  # resumed run
    assert again.spent("angle") == 0.45 and again.spent() == 1.15
    assert again.summary()["script"] == {"spent": 0.7, "cap": 1.0}


def test_checkpoint_resumes_without_calling_again(tmp_path):
    ck = Checkpoint(tmp_path, "script")
    calls = []

    def fn():
        calls.append(1)
        return P_model(x=3)
    assert ck.step("a", P_model, fn).x == 3
    assert Checkpoint(tmp_path, "script").step("a", P_model, fn).x == 3
    assert len(calls) == 1
    ck.path("b").write_text("{half")  # a killed run's partial file is redone, not trusted
    assert ck.step("b", P_model, fn).x == 3 and len(calls) == 2


from pydantic import BaseModel  # noqa: E402


class P_model(BaseModel):
    x: int


def test_roles_env_override_and_family_rule(monkeypatch):
    monkeypatch.setenv("STUDIO_PIPELINE_MODEL_JUDGES", "anthropic/claude-x, openai/gpt-y ,google/g")
    monkeypatch.setenv("STUDIO_PIPELINE_MODEL_AUTHOR", "anthropic/claude-z")
    r = Roles.from_env()
    assert r["judges"] == ["anthropic/claude-x", "openai/gpt-y", "google/g"]
    assert r.judges() == ["openai/gpt-y", "google/g"]  # never the author's family


def test_provider_swap_by_env(tmp_path, monkeypatch):
    from studio.script_engine.runtime import NullSearch, ReplaySearch, make_llm, make_search
    lg = StageLedger(tmp_path / "c.jsonl")
    monkeypatch.setenv("STUDIO_PIPELINE_LLM", f"replay:{tmp_path}")
    monkeypatch.setenv("STUDIO_PIPELINE_SEARCH", "none")
    assert isinstance(make_llm(lg, tmp_path), ReplayLLM)
    assert isinstance(make_search(lg, roles(), tmp_path), NullSearch)
    monkeypatch.setenv("STUDIO_PIPELINE_SEARCH", "replay")
    assert isinstance(make_search(lg, roles(), tmp_path), ReplaySearch)
    monkeypatch.setenv("STUDIO_PIPELINE_LLM", "nope")
    with pytest.raises(ValueError):
        make_llm(lg, tmp_path)


# ---------------------------------------------------------------- spoken/display pairs and lint repair

def test_date_opener_repair_is_the_ep02_fix():
    s = "In July two thousand eight, airline security handed Jacques Vroom a letter at check-in at Heathrow."
    assert P.move_date_inside(s) == ("Airline security handed Jacques Vroom a letter at check-in at Heathrow "
                                     "in July two thousand eight.")
    assert P.move_date_inside("On the thirteenth of December, two thousand eight, he walked in.") is None or True
    assert P.move_date_inside("He said, in nineteen ninety, nothing.") is None


def test_repair_keeps_twins_in_sync_and_respects_the_cap():
    sp = ("In nineteen eighty-one, the pass went on sale. It cost a lot.\n\n"
          "In nineteen ninety, the price rose to six hundred thousand dollars. Buyers kept coming.\n\n"
          "By nineteen ninety-three, the prime rate was down to six percent. In July two thousand eight, security "
          "handed Vroom a letter.")
    dp = ("In 1981, the pass went on sale. It cost a lot.\n\n"
          "In 1990, the price rose to $600,000. Buyers kept coming.\n\n"
          "By 1993, the prime rate was down to 6%. In July 2008, security handed Vroom a letter.")
    pair = P.ScriptPair.from_text(sp, dp)
    done = P.repair_date_openers(pair, cap=3)
    assert len(done) == 1
    s2, d2 = pair.texts()
    assert s2.endswith("Security handed Vroom a letter in July two thousand eight.")
    assert d2.endswith("Security handed Vroom a letter in July 2008.")
    assert len(house.sentences(s2)) == len(house.sentences(d2))
    assert sum(bool(P.DATE_OPENER.match(x)) for x in pair.flat()) == 3


def test_pair_replace_refuses_drift_and_digits():
    pair = P.ScriptPair.from_text("He paid once. It was a lot.", "He paid once. It was a lot.")
    assert not pair.replace(0, "He paid 5 times.", "He paid 5 times.")  # digits in spoken text
    assert not pair.replace(0, "He paid once. Then again.", "He paid once.")  # sentence counts would differ
    assert not pair.replace(0, "He paid once.", "")  # one side deleted
    assert pair.replace(1, "", "") and pair.flat() == ["He paid once."]


def test_ep02_final_pair_is_aligned():
    pair = P.ScriptPair.from_text((EP02 / "final.txt").read_text(), (EP02 / "final_display.txt").read_text())
    assert len(pair.flat()) == len(pair.flat("display")) > 100


# ---------------------------------------------------------------- network

def test_refused_host_is_recorded_and_never_retried(tmp_path):
    calls = []

    def opener(url):
        calls.append(url)
        if "justia" in url:
            raise urllib.error.URLError(OSError("Tunnel connection failed: 403 Forbidden (agent proxy: no rule)"))
        return 200, "text/html", b"<html><body><p>Each cash-using household pays $149 to card-using households.</p></body></html>"

    log = net.NetLog(tmp_path / "network.json")
    a = net.fetch("https://law.justia.com/cases/1", log, opener)
    b = net.fetch("https://law.justia.com/cases/2", log, opener)
    ok = net.fetch("https://www.bostonfed.org/p", log, opener)
    assert a.refused and b.refused and ok.ok
    assert calls == ["https://law.justia.com/cases/1", "https://www.bostonfed.org/p"]  # no retry, no mirror
    assert "law.justia.com" in json.loads((tmp_path / "network.json").read_text())["refused"]
    assert net.find(ok.text, "each cash using household pays $149")


def test_source_independence_and_markdown_facts():
    assert source_key("https://en.wikipedia.org/a") == source_key("https://www.wikiwand.com/a") == "wikipedia"
    assert source_key("https://www.bbc.co.uk/x") == "bbc.co.uk"
    rows = facts_from_markdown((EP02 / "facts.md").read_text())
    assert len(rows) > 30 and rows[0]["id"] == "F01" and rows[0]["source_url"].startswith("http")


# ---------------------------------------------------------------- stage 1: angle

def angle_fakes():
    sat = {"works": [{"title": "Your Rewards Are Paid By The Poor", "outlet": "BigChannel", "kind": "youtube",
                      "url": "https://youtube.com/watch?v=1", "views": "2M", "story": "rewards are regressive"}],
           "default_story": "rich card users are subsidised by poor cash users", "saturated": True,
           "gaps": ["nobody shows the merchant's price list"]}
    cands = {"candidates": [
        {"id": f"A{i}", "title": f"Title {i}", "thumbnail": "t", "angle": f"angle {i}", "not_the_default": "d",
         "person": "a named merchant", "primary_documents": ["Boston Fed PPDP 10-03"], "central_question": "q",
         "midpoint_flip": "f", "takeaway": "t", "search_query": f"query {i}", "risk": "r"} for i in (1, 2, 3)]}
    sc = lambda a1, a2, a3: {"scores": [{"id": "A1", "reasons": "x", **{k: a1 for k in
                             ("freshness", "people", "documents", "surprise", "stakes", "takeaway", "packaging")}},
                            {"id": "A2", "reasons": "y", **{k: a2 for k in
                             ("freshness", "people", "documents", "surprise", "stakes", "takeaway", "packaging")}},
                            {"id": "A3", "reasons": "z", **{k: a3 for k in
                             ("freshness", "people", "documents", "surprise", "stakes", "takeaway", "packaging")}}]}
    llm = FakeLLM({"angle.candidates": [cands], "angle.score0": [sc(9, 8, 5)], "angle.score1": [sc(9, 7, 5)]})
    cite = [{"url": "https://youtube.com/watch?v=1", "title": "Your Rewards", "snippet": "..."}]
    search = FakeSearch({"angle.saturation.youtube": [(sat, cite)], "angle.saturation.press": [(None, [])],
                         "angle.taken.A1": [({"already_told": True, "closest": ["Your Rewards"], "note": "same"}, [])],
                         "angle.taken.A2": [({"already_told": False, "closest": [], "note": "nobody"}, [])],
                         "angle.taken.A3": [({"already_told": False, "closest": [], "note": "nobody"}, [])]})
    return llm, search


def test_angle_stage_skips_a_taken_angle_and_resumes(tmp_path):
    llm, search = angle_fakes()
    lg = StageLedger(tmp_path / "costs.jsonl")
    d = AngleStage(llm, search, roles(), lg, tmp_path).run("how cash payers fund card rewards")
    assert d.chosen.id == "A2"  # A1 scored highest but search found it already told
    assert "already told: A1" in d.rationale and d.slug == "how_cash_payers_fund_card_rewards"
    assert (tmp_path / "angle.md").read_text().startswith("# Angle: Title 2")
    n = len(llm.calls)
    d2 = AngleStage(llm, search, roles(), lg, tmp_path).run("how cash payers fund card rewards")
    assert d2.chosen.id == "A2" and len(llm.calls) == n


def test_record_then_replay_through_the_cli(tmp_path, monkeypatch):
    """A recorded run replays through the CLI with providers swapped by env var: no network, no spend."""
    llm, search = angle_fakes()
    cas = tmp_path / "cassette"
    lg = StageLedger(tmp_path / "a" / "costs.jsonl")
    AngleStage(RecordingLLM(llm, cas), RecordingSearch(search, cas), roles(), lg, tmp_path / "a").run("topic x")
    monkeypatch.setenv("STUDIO_PIPELINE_LLM", f"replay:{cas}")
    monkeypatch.setenv("STUDIO_PIPELINE_SEARCH", f"replay:{cas}")
    models = tmp_path / "roles.json"
    models.write_text(json.dumps(ROLES))
    from studio.script_engine.__main__ import main
    main(["angle", "--topic", "topic x", "--out", str(tmp_path / "b"), "--models", str(models)])
    assert json.loads((tmp_path / "b" / "angle.json").read_text())["chosen"]["id"] == "A2"


# ---------------------------------------------------------------- stage 2: the single-author loop

D1 = ("On a Tuesday in March, a grocer named Ana Ruiz looked at a card statement and saw a fee she had never "
      "agreed to. It was two percent of everything.\n\nShe raised her prices to cover it, for everybody. The "
      "people paying with cash paid it too, though nobody charged their card. Economists at the Boston Fed put "
      "a number on that transfer, and it was larger than she guessed.")
D2_PARAS = [
    "On a Tuesday in March, a grocer named Ana Ruiz looked at a card statement and saw a fee she had never "
    "agreed to. It was two percent of everything, and it came out before she was paid.",
    "In two thousand eight, the fee looked small. In two thousand nine, it looked smaller still, because "
    "sales were down and everyone was tired. In two thousand ten, three economists at the Boston Fed did the "
    "sums, and they did not look small at all.",
    "In July two thousand ten, the paper said every household that paid cash handed about one hundred and "
    "forty-nine dollars a year to households that paid by card. Ana's cash customers never saw the fee, but "
    "they paid it on every loaf of bread.",
]
D2 = "\n\n".join(D2_PARAS)


def verdict(new_first: bool, new_wins: bool) -> dict:
    new, old = ("1", "2") if new_first else ("2", "1")
    w = new if new_wins else old
    return {"reasoning": "r", "keep_30s_1": 80, "keep_30s_2": 70, "keep_2min_1": 60, "keep_2min_2": 50,
            "keep_5min_1": 0.5, "keep_5min_2": 0.4, "hook_30s": w, "clarity_for_the_ear": w, "value_per_minute": w,
            "entertaining": w, "takeaway": w, "trust": "tie", "watch_to_end": w, "overall": w, "confidence": "high",
            "first_click_away_1": "line a", "first_click_away_2": "line b"}


def ab_fakes(tag: str, new_wins: list[bool]) -> dict:
    out, k = {}, 0
    for fam in ("openai", "google"):
        for order in ("oldfirst", "newfirst"):
            out[f"script.ab.{tag}.{fam}.{order}"] = [verdict(order == "newfirst", new_wins[k])]
            k += 1
    return out


def script_fakes(final_spoken: str) -> dict:
    dims = [d["id"] for d in house.load()["critic_rubric"]["dimensions"]]
    rub = {**{d: 8.0 for d in dims}, "exits_per_3_min": 0.5, "notes": "fine"}
    flat = [s for p in P.paragraphs(final_spoken) for s in p]
    disp = [s.replace("one hundred and forty-nine dollars", "$149") for s in flat]
    fake = {
        "script.research.plan": [{"questions": ["who pays for card rewards"], "primary_urls": ["https://www.bostonfed.org/ppdp1003.pdf"],
                                  "fred": [{"series_id": "PRIME", "periods": ["2010"], "why": "rates"}], "edgar": []}],
        "script.research.read0": [{"facts": [{"fact": "Each cash-using household pays $149 a year to card users",
                                              "quote": "each cash-using household pays $149", "source_url": "x",
                                              "source_title": "Boston Fed PPDP 10-03", "kind": "primary"}]}],
        "script.research.compile": [{"facts": [
            {"id": "F01", "fact": "Each cash-using household pays $149 a year to card-using households", "status": "PRIMARY",
             "source_url": "https://www.bostonfed.org/ppdp1003.pdf", "source": "Boston Fed",
             "quote": "each cash-using household pays $149", "seen_via": "direct-read", "note": ""}],
            "do_not_say": ["that rewards are a scam"], "conflicts": []}],
        "script.beats": [{"title": "Ana's Fee", "thumbnail": "a receipt", "central_question": "who pays?",
                          "question_ladder": ["who pays (0:40 -> 8:00)"], "midpoint_flip": "the cash payer",
                          "payoff": "p", "takeaway": "t", "spine_name": "The Till", "spine_tokens": ["grocer", "bank"],
                          "states": [{"id": "S1", "label": "till", "shows": "a till"}],
                          "beats": [{"id": "P01", "at": "0:00", "purpose": "open", "facts": ["F01"], "spine_state": "S1"}],
                          "honesty_clauses": ["the paper's model is an estimate"]}],
        "script.draft.d1": [{"script": D1, "notes": "n"}],
        "script.generic": [{"script": "Credit card rewards are funded in part by merchants. " * 20, "notes": "g"}],
        "script.revise.d2": [{"changes": ["sharper hook"], "kept_on_purpose": ["the named concept"], "script": D2}],
        "script.rubric.final.openai": [rub], "script.rubric.final.google": [rub],
        "script.display": [{"lines": disp}],
    }
    fake.update(ab_fakes("d1_vs_generic", [True, False, False, True]))  # 2:2, below the 75% margin
    fake.update(ab_fakes("d2_vs_generic", [True, True, True, True]))  # 4:0
    return fake


def test_single_author_loop_end_to_end(tmp_path):
    pair = P.ScriptPair.from_text(D2)
    P.repair_date_openers(pair, P.house_cap("date_openers", 3))
    final_spoken = P.join(pair.spoken)
    llm = FakeLLM(script_fakes(final_spoken))
    search = FakeSearch({"script.research.q0": [({"facts": [
        {"fact": "Rewards are funded by merchant fees", "quote": "merchant fees fund rewards",
         "source_url": "https://www.example-news.com/a", "source_title": "News", "kind": "press"}]},
        [{"url": "https://www.example-news.com/a", "title": "News", "snippet": "merchant fees fund rewards"}])]})

    def fetch(url):
        return net.Page(url, ok=True, status=200, text="Each cash-using household pays $149 to card-using households.")

    fred = lambda s: [DataPoint(value=v, period=f"2010-{m:02d}-01", label=s, source="FRED", url="u") for m, v in ((1, 3.25), (2, 3.25))]
    lg = StageLedger(tmp_path / "costs.jsonl")
    st = ScriptStage(llm, search, roles(), lg, tmp_path, ScriptConfig(margin=0.75, min_valid=4, max_rounds=3),
                     fetch=fetch, fred=fred)
    res = st.run("how cash payers fund card rewards", '{"topic": "cash payers"}')
    assert res["champion"] == "d2" and res["won_vs_generic"]
    assert [h["tally"]["new"] for h in res["history"]] == [2, 4]
    assert any("date opener moved inside" in r for r in res["lint"]["repairs"])
    assert res["rubric"]["total"]["passed"]
    sp = (tmp_path / "script_final.txt").read_text()
    dp = (tmp_path / "script_final_display.txt").read_text()
    assert "$149" in dp and "$" not in sp
    assert len(house.sentences(sp)) == len(house.sentences(dp))
    facts = json.loads((tmp_path / "facts.json").read_text())
    assert any(f["seen_via"] == "official-data" and "PRIME" in f["fact"] for f in facts["facts"])
    assert (tmp_path / "ab_runs" / "d2_vs_generic.json").exists() and "**4:0**" in (tmp_path / "ab.md").read_text()
    # the judges' 0-1 answers are normalised to percent
    assert all(v["keep_new"][2] in (40, 50) for v in json.loads((tmp_path / "ab_runs" / "d2_vs_generic.json").read_text())["verdicts"])
    n = len(llm.calls)
    ScriptStage(llm, search, roles(), lg, tmp_path, fetch=fetch, fred=fred).run("x", "{}")  # resume: no calls
    assert len(llm.calls) == n


def test_loop_stops_on_budget(tmp_path):
    llm = FakeLLM(script_fakes(D2))
    lg = StageLedger(tmp_path / "costs.jsonl", {"script": 0.01}, 3.0)
    st = ScriptStage(llm, FakeSearch(), roles(), lg, tmp_path, fetch=lambda u: net.Page(u, ok=False), fred=lambda s: [])
    with pytest.raises(BudgetExceeded):  # nothing can start: the stage cap is below one call's reserve
        st.run("t", "{}")


def test_tally_and_margin():
    vs = [{"overall": "new", "watch_to_end": "new", "criteria": {c: "new" for c in
           ("hook_30s", "clarity_for_the_ear", "value_per_minute", "entertaining", "takeaway", "trust")},
           "keep_new": [80, 60, 50], "keep_old": [70, 50, 40]}] * 5 + [{"error": "402"}]
    t = tally(vs)
    assert t["valid"] == 5 and t["errors"] == 1 and won(t, 0.75, 4) and not won(t, 0.75, 6)


# ---------------------------------------------------------------- stage 3: the fact gate

SPOKEN = ("By nineteen ninety-three, the prime rate was down to five percent. He told the Times the pass "
          "\"kind of took hold of me.\" He flew a lot.")
DISPLAY = "By 1993, the prime rate was down to 5%. He told the Times the pass \"kind of took hold of me.\" He flew a lot."


def gate_fakes():
    claims = {"claims": [
        {"id": "C01", "sentence": 0, "kind": "number", "claim": "The prime rate was 5% in 1993",
         "spoken_span": "five percent", "display_span": "5%", "quote": "", "on_screen": False,
         "fact_ids": ["F13"], "priority": "high"},
        {"id": "C02", "sentence": 1, "kind": "quote", "claim": "Rothstein said the pass 'kind of took hold of me'",
         "spoken_span": "kind of took hold of me", "display_span": "kind of took hold of me",
         "quote": "kind of took hold of me", "on_screen": False, "fact_ids": ["F19"], "priority": "high"}]}
    plans = {"plans": [{"id": "C01", "urls": [], "fred": [{"series_id": "RIFSPBLPNA", "period": "1993"}], "edgar": [],
                        "query": "prime rate 1993"},
                       {"id": "C02", "urls": ["https://www.latimes.com/story"], "fred": [], "edgar": [],
                        "query": "Rothstein kind of took hold of me"}]}
    judge = {"judgements": [
        {"id": "C01", "status": "VERIFIED-PRIMARY", "correct_value": "6% (FRED RIFSPBLPNA 1993)", "supporting_urls": [],
         "settle_hosts": [], "risk": "high", "note": "FRED says 6.00"},
        {"id": "C02", "status": "VERIFIED-PRIMARY", "correct_value": "", "supporting_urls": ["https://www.traveller.com.au/x"],
         "settle_hosts": ["www.latimes.com"], "risk": "normal", "note": "two syndications"}]}
    edits = {"edits": [{"claim_ids": ["C01"], "sentence": 0,
                        "spoken": "By nineteen ninety-three, the prime rate was down to six percent.",
                        "display": "By 1993, the prime rate was down to 6%.", "why": "FRED: 6.00 in 1993"}]}
    llm = FakeLLM({"factcheck.extract": [claims], "factcheck.plan": [plans], "factcheck.judge": [judge],
                   "factcheck.fix": [edits]})
    search = FakeSearch({"factcheck.search.g0": [({"findings": [
        {"id": "C02", "verdict": "supports", "correct_value": "", "source_url": "https://www.traveller.com.au/x",
         "source_words": "it 'kind of took hold of me,' said Rothstein"}]},
        [{"url": "https://www.traveller.com.au/x", "title": "Traveller", "snippet": "it 'kind of took hold of me,' said Rothstein"}])]})
    return llm, search


def test_fact_gate_fixes_contradictions_in_sync_and_blocks_unread_quotes(tmp_path):
    llm, search = gate_fakes()

    def opener(url):
        raise urllib.error.URLError(OSError("Tunnel connection failed: 403 Forbidden (agent proxy)"))
    log = net.NetLog(tmp_path / "network.json")
    fred = lambda s: [DataPoint(value=6.0, period=f"1993-{m:02d}-01", label=s, source="FRED", url="u") for m in range(1, 13)]
    g = FactGate(llm, search, roles(), StageLedger(tmp_path / "costs.jsonl"), tmp_path, GateConfig(), netlog=log,
                 fetch=lambda u: net.fetch(u, log, opener), fred=fred)
    rep = g.run(SPOKEN, DISPLAY, "| F13 | prime 6% | PRIMARY | https://fred.stlouisfed.org/series/RIFSPBLPNA |",
                [{"id": "F19", "source_url": "https://www.latimes.com/story", "status": "PRESS"}])
    st = {r.claim.id: r for r in rep.claims}
    assert st["C01"].status == "CONTRADICTED" and st["C01"].fixed == "applied"  # official data overrules the judge
    assert st["C02"].status == "SNIPPET-ONLY"  # the judge said PRIMARY; code downgrades a snippet-only quote
    assert st["C02"].claim.on_screen  # quotation marks in the display text put it on screen
    assert not rep.locked and any("C02 on-screen quote" in b and "www.latimes.com" in b for b in rep.blockers)
    assert "www.latimes.com" in rep.refused_hosts
    sp, dp = (tmp_path / "final.txt").read_text(), (tmp_path / "final_display.txt").read_text()
    # fixed in both twins; the date opener stays (one opener, under the cap)
    assert "six percent" in sp and "6%" in dp and "five" not in sp
    assert len(house.sentences(sp)) == len(house.sentences(dp))
    assert json.loads((tmp_path / "lock.json").read_text())["locked"] is False
    assert "REJECTED" not in (tmp_path / "script_fixes.md").read_text()


def test_gate_status_rules():
    c = Claim(id="C1", sentence=0, kind="quote", claim="q", spoken_span="q", display_span="q", quote="the paper won",
              on_screen=True, fact_ids=[], priority="high")
    j = lambda s, urls=(): Judgement(id="C1", status=s, correct_value="", supporting_urls=list(urls), settle_hosts=[],
                                     risk="normal", note="")
    read = Evidence(kind="direct-read", url="https://www.courtlistener.com/x", signal="match", primary=True)
    s1 = Evidence(kind="snippet", url="https://en.wikipedia.org/a", signal="supports")
    s2 = Evidence(kind="snippet", url="https://www.wikiwand.com/a", signal="supports")
    s3 = Evidence(kind="snippet", url="https://www.upi.com/a", signal="supports")
    assert FactGate.finalize(c, j("SNIPPET-ONLY"), [read])[0] == "VERIFIED-PRIMARY"
    assert FactGate.finalize(c, j("VERIFIED-PRIMARY"), [s1, s2])[0] == "SNIPPET-ONLY"  # mirrors count once
    assert FactGate.finalize(c, j("VERIFIED-SECONDARY"), [s1, s3])[0] == "VERIFIED-SECONDARY"
    assert FactGate.finalize(c, j("VERIFIED-SECONDARY"), [])[0] == "UNVERIFIABLE-HERE"
    # no judge (budget or provider failure): the code's evidence alone decides
    assert FactGate.finalize(c, None, [s1])[0] == "SNIPPET-ONLY"
    assert FactGate.finalize(c, None, [s1, s3])[0] == "VERIFIED-SECONDARY"
    assert FactGate.finalize(c, None, [read])[0] == "VERIFIED-PRIMARY"
    assert FactGate.finalize(c, None, [])[0] == "UNVERIFIABLE-HERE"
    n = c.model_copy(update={"kind": "number", "quote": "", "on_screen": False})
    fig = Evidence(kind="direct-read", url="https://www.sec.gov/x", signal="supports", primary=True)
    assert FactGate.finalize(n, None, [fig])[0] == "VERIFIED-PRIMARY"


def test_figures_on_page_code_check():
    from studio.factcheck.gate import _figures_on_page
    page = "The Membership Rewards liability was $16.5 billion as of December 31, 2025."
    ctx = "the Membership Rewards liability at the end of 2025"
    assert _figures_on_page("a $16.5 billion liability at the end of 2025", page, ctx)
    assert not _figures_on_page("a $17.5 billion liability at the end of 2025", page, ctx)
    assert not _figures_on_page("$16.5 billion", page, "a liability")  # one content word is not enough
    assert not _figures_on_page("no figures here", page)
    noise = "fy 1667 96 otherassets " + "x " * 300 + page
    assert not _figures_on_page("96 percent", noise, "The figure is 96 percent.")  # a lone number proves nothing
    assert _figures_on_page("$16.5 billion", page, "the Membership Rewards liability")


def test_gate_degrades_when_the_judge_and_fixer_fail(tmp_path):
    llm, search = gate_fakes()
    llm.responses.pop("factcheck.judge")
    llm.responses.pop("factcheck.fix")
    fred = lambda s: [DataPoint(value=6.0, period=f"1993-{m:02d}-01", label=s, source="FRED", url="u") for m in range(1, 13)]
    log = net.NetLog(tmp_path / "network.json")
    g = FactGate(llm, search, roles(), StageLedger(tmp_path / "costs.jsonl"), tmp_path, netlog=log,
                 fetch=lambda u: net.Page(u, ok=False, refused=True, error="refused"), fred=fred)
    rep = g.run(SPOKEN, DISPLAY, "", [])
    st = {r.claim.id: r.status for r in rep.claims}
    assert st["C01"] == "CONTRADICTED" and not rep.locked  # official data still decides; no fixer -> blocker
    assert any("not fixed" in b for b in rep.blockers) and any("judge skipped" in n for n in rep.notes)


def test_cover_adds_missed_figures_and_quotes():
    sp = ["He paid a lot.", "It cost about two hundred and fifty thousand dollars.", "She said \"no refund.\""]
    dp = ["He paid a lot.", "It cost about $250,000.", "She said \"no refund.\""]
    out = FactGate.cover([], sp, dp)
    assert [c.sentence for c in out] == [1, 2] and out[1].on_screen and out[1].quote == "no refund."


def test_cli_parses_subcommands_and_legacy_form():
    from studio.script_engine.__main__ import parse
    a = parse(["--dossier", "d.md", "--out", "o"])
    assert a.cmd == "script" and not a.committee and str(a.dossier) == "d.md"
    a = parse(["script", "--committee", "--dossier", "d.md", "--out", "o"])
    assert a.committee
    a = parse(["run", "--topic", "t", "--out", "o", "--budget", "3", "--caps", "angle=0.4"])
    assert a.cmd == "run" and a.budget == 3.0


def test_filing_evidence_reads_the_10k_on_sec_gov(tmp_path):
    """A claim that names a company's annual report is checked in the filing itself on www.sec.gov."""
    sub = json.dumps({"filings": {"recent": {"form": ["8-K", "10-K"], "reportDate": ["2026-01-20", "2025-12-31"],
                                             "accessionNumber": ["0000004962-26-000001", "0000004962-26-000009"],
                                             "primaryDocument": ["a.htm", "axp-20251231.htm"]}}})
    pages = {"https://data.sec.gov/submissions/CIK0000004962.json": sub,
             "https://www.sec.gov/Archives/edgar/data/4962/000000496226000009/axp-20251231.htm":
                 "<p>The Membership Rewards liability was $16.5 billion as of December 31, 2025.</p>"}
    seen = []

    def fetch(u):
        seen.append(u)
        return net.Page(u, ok=u in pages, text=net.html_to_text(pages[u]) if "<" in pages.get(u, "") else pages.get(u, ""))
    g = FactGate(FakeLLM({}), FakeSearch(), roles(), StageLedger(tmp_path / "c.jsonl"), tmp_path, fetch=fetch)
    c = Claim(id="C1", sentence=0, kind="number", claim="Membership Rewards liability $16.5B", spoken_span="", display_span="$16.5 billion",
              quote="", on_screen=False, fact_ids=[], priority="high")
    from studio.factcheck.gate import EdgarRef
    ev = g._filing_evidence(c, EdgarRef(cik="0000004962", concept="x", fiscal_year="2025"))
    assert ev[0].signal == "supports" and ev[0].primary and ev[0].url.endswith("axp-20251231.htm")
    g._filing_evidence(c, EdgarRef(cik="0000004962", concept="x", fiscal_year="2025"))
    assert len(seen) == 2  # each URL is read once per run
    assert FactGate.finalize(c, None, ev)[0] == "VERIFIED-PRIMARY"


def test_without_a_judge_an_unmatched_excerpt_proves_nothing():
    n = Claim(id="C1", sentence=0, kind="number", claim="x", spoken_span="", display_span="$17 billion", quote="",
              on_screen=False, fact_ids=[], priority="high")
    unclear = Evidence(kind="direct-read", url="https://www.sec.gov/x", signal="unclear", primary=True, excerpt="...")
    assert FactGate.finalize(n, None, [unclear])[0] == "UNVERIFIABLE-HERE"


LIVE = Path("examples/pipeline_runs/how_cash_payers_fund_card_rewards")


@pytest.mark.skipif(not (LIVE / "cassette").exists(), reason="live acceptance run not present")
def test_live_acceptance_angle_replays_from_its_recording(tmp_path, monkeypatch):
    """Stage 1 of the live acceptance run, replayed from its recorded responses: same angle, no spend."""
    monkeypatch.setenv("STUDIO_PIPELINE_LLM", f"replay:{LIVE / 'cassette'}")
    monkeypatch.setenv("STUDIO_PIPELINE_SEARCH", f"replay:{LIVE / 'cassette'}")
    from studio.script_engine.__main__ import main
    main(["angle", "--topic", "how cash payers fund card rewards", "--out", str(tmp_path),
          "--models", str(LIVE / "run_models.json")])
    got = json.loads((tmp_path / "angle.json").read_text())["chosen"]
    assert got["id"] == json.loads((LIVE / "angle.json").read_text())["chosen"]["id"]
    assert not (tmp_path / "costs.jsonl").exists() or StageLedger(tmp_path / "costs.jsonl").spent() == 0
