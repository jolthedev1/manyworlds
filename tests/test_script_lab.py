"""The script lab: options at the moments that matter, a panel that picks, targeted punch-ups, a
retention pass, and liveliness measured in code. Claim ids must survive every pass."""
import json
from pathlib import Path

from studio.llm import FakeLLM
from studio.schemas.channel import ChannelBible
from studio.schemas.creative import Dossier, Outline, ScriptDraft, ScriptLine, ScriptSection
from studio.writing import lab

BIBLE = ChannelBible.model_validate(json.loads(Path("fixtures/channel_business.json").read_text()))

DOSSIER = Dossier.model_validate({
    "idea_id": "i1", "summary": "United borrowed against its miles in 2020.",
    "claims": [{"id": "c1", "text": "United raised $6.8B secured by MileagePlus in June 2020.", "source_ids": ["s1"]},
               {"id": "c2", "text": "MileagePlus was appraised at about $22B.", "source_ids": ["s1"]}],
    "sources": [{"id": "s1", "url": "https://example.org/8k", "title": "8-K"}]})

OUTLINE = Outline.model_validate({
    "idea_id": "i1", "hook": "jets in the desert", "payoff": "a bank with wings",
    "sections": [{"id": "open", "purpose": "cold open", "beats": ["jets parked"], "stage": "cold_open"},
                 {"id": "reveal", "purpose": "the collateral", "beats": ["miles"], "stage": "reveal"}]})

ENGINE = {"lens": "the central irony", "protagonist": "United's treasurer", "central_irony": "the points beat the planes",
          "question": "what do lenders accept?", "turn": "the miles", "human_stakes": "jobs",
          "best_details": ["22 billion"], "why_fun": "nobody expects it"}


def vote(n, best):
    return {"votes": [{"persona": p, "keep_watching": [0.9 if i == best else 0.3 for i in range(n)], "favourite": best,
                       "why": "x"} for p in range(3)]}


def section(sid, lines, claims=None):
    return {"id": sid, "title": sid, "stage": "reveal",
            "lines": [{"text": t, "claim_ids": (claims or {}).get(i, []), "visual_cue": f"SHOW: {t}"} for i, t in enumerate(lines)]}


def make_llm():
    return FakeLLM({
        "writer.engine": [{"engines": [{**ENGINE, "lens": "a person under pressure"}, ENGINE]}],
        "panel.vote": [vote(2, 1), vote(3, 2), vote(2, 0)],
        "writer.open": [{"opens": [{"lens": "a", "lines": ["Open A."]}, {"lens": "b", "lines": ["Open B."]},
                                   {"lens": "c", "lines": ["June 2020.", "The jets sit still."]}]}],
        "writer.section": [section("open", ["IGNORED", "IGNORED"]),
                           {"variants": [section("reveal", ["The collateral is the miles.", "Worth about twenty-two billion."],
                                                 {1: ["c2"]}),
                                         section("reveal", ["Variant two line."])]}],
        "writer.punchup": [{"edits": [{"line": 2, "new_text": "The collateral? Miles.", "why": "rhythm"},
                                      {"line": 99, "new_text": "out of range", "why": "x"}]}],
        "panel.retention": [{"scores": [{"line": 0, "attention": 8}, {"line": 1, "attention": 7},
                                        {"line": 2, "attention": 8}, {"line": 3, "attention": 3, "note": "number without a body"}]}],
        "writer.alternatives": [{"lines": [{"line": 3, "options": ["Twenty-two billion. More than the airline.", "b", "c"]}]}],
        "panel.choose": [{"choices": [{"line": 3, "pick": 1}]}],
    })


def test_the_lab_picks_with_the_panel_and_keeps_claim_ids_through_every_pass():
    llm = make_llm()
    d, rep = lab.write(llm, BIBLE, OUTLINE, DOSSIER, title="The bank with wings", video_id="v1", n_opens=3)
    texts = [ln.text for s in d.sections for ln in s.lines]
    assert rep.engine.lens == "the central irony"                       # the panel's pick, not the first
    assert texts[:2] == ["June 2020.", "The jets sit still."]            # the winning open, words kept exactly
    assert texts[2] == "The collateral? Miles."                          # punch-up applied by global line number
    assert texts[3] == "Twenty-two billion. More than the airline."      # the weak line replaced by the panel's choice
    assert d.sections[1].lines[1].claim_ids == ["c2"]                    # facts stay traceable
    assert rep.punch_edits == 1 and rep.weak_lines == 1 and rep.replaced_lines == 1
    agents = [c["agent"] for c in llm.calls]
    assert agents.count("panel.vote") == 3


def test_the_writer_hears_the_voice_not_just_rules():
    llm = make_llm()
    lab.write(llm, BIBLE, OUTLINE, DOSSIER, title="t", video_id="v1", n_opens=3)
    system = [c for c in llm.calls if c["agent"] == "writer.open"][0]["system"]
    assert "reads the documents" in system and "Costco" in system and "The receipt" in system
    panel = [c for c in llm.calls if c["agent"] == "panel.vote"][0]["system"]
    assert "1.25x" in panel


def test_creative_calls_go_to_the_top_model_and_the_panel_to_the_mid_tier(monkeypatch):
    from studio import llm as L
    for v in ("STUDIO_CREATIVE_MODEL", "STUDIO_PANEL_MODEL"):
        monkeypatch.delenv(v, raising=False)
    assert L._route("writer.punchup", None) == "claude-fable-5-2"
    assert L._route("panel.retention", None) == "claude-sonnet-5-5"


def test_liveliness_catches_monotone_rhythm_repeated_openers_and_ai_tells():
    flat = ScriptDraft(idea_id="i", draft_id="d", title="t", sections=[ScriptSection(id="s", title="s", lines=[
        ScriptLine(text=t) for t in ["So the plan was simple and clear.", "So the bank said yes to it.",
                                     "So the miles became the key.", "This was a pivotal moment for them.",
                                     "The loan was very large indeed.", "The airline was in real trouble.",
                                     "The lenders wanted some collateral.", "The answer was the miles program."]])])
    lv = lab.liveliness(flat)
    assert any("monotone" in p for p in lv.problems)
    assert any("so" in p for p in lv.problems if "in a row" in p)
    assert "pivotal" in lv.ai_tells
    varied = flat.model_copy(deep=True)
    varied.sections[0].lines = [ScriptLine(text=t) for t in [
        "Collateral.", "Normally that means planes, engines, the slots at the gates that airlines guard like family silver.",
        "Not this time.", "This time the lenders looked at something nobody had ever parked in a hangar: a promise, "
        "sold by the million to banks, measured in miles.", "Twenty-two billion dollars of it.", "Roughly.",
        "Which is more than the airline itself was worth that week on the stock market, planes included.", "Then it got weirder."]]
    assert lab.liveliness(varied).problems == []


def test_the_writers_room_uses_the_lab_when_the_channel_has_a_voice(tmp_path):
    """Wiring: with a voice, the room's drafting step is the lab (FakeLLM fails loudly on any classic draft call)."""
    src = Path("tests/test_writers_room.py").read_text()
    assert "writer.lab" in Path("studio/writers_room.py").read_text() and "lab.revise" in Path("studio/writers_room.py").read_text()
    assert BIBLE.voice is not None and "model_copy(update={\"voice\": None})" in src


def test_the_budget_follows_the_channel_runtime():
    short = BIBLE.model_copy(update={"pacing": BIBLE.pacing.model_copy(update={"runtime_minutes": (3.0, 4.0)})})
    total, per = lab.word_budget(short, 9)
    assert total == round(3.5 * lab.WPM) and per == round(total / 9)
    assert lab.word_budget(BIBLE, 9)[0] > total  # a 12-20 minute channel gets a long-form budget


def test_an_overlong_draft_is_tightened_to_length_before_polish():
    short = BIBLE.model_copy(update={"pacing": BIBLE.pacing.model_copy(update={"runtime_minutes": (0.05, 0.05)})})
    llm = make_llm()  # budget: round(0.05 * WPM) = 8 words; the draft has ~16
    llm.responses["writer.tighten"] = [{"edits": [{"line": 3, "new_text": "", "why": "restates"},
                                                  {"line": 2, "new_text": "Collateral: miles.", "why": "shorter"}]}]
    llm.responses["writer.punchup"] = [{"edits": []}]
    d, rep = lab.write(llm, short, OUTLINE, DOSSIER, title="t", video_id="v1", n_opens=3)
    texts = [ln.text for s in d.sections for ln in s.lines]
    assert "Worth about twenty-two billion." not in texts and "Collateral: miles." in texts
    assert any(x.startswith("tighten:") for x in rep.log) and rep.target_words == 8
    agents = [c["agent"] for c in llm.calls]
    assert agents.index("writer.tighten") < agents.index("writer.punchup")
    sec_prompt = [c for c in llm.calls if c["agent"] == "writer.section"][-1]["prompt"]
    assert "LENGTH: each variant about" in sec_prompt


def test_a_draft_within_budget_is_not_cut():
    llm = make_llm()
    d, rep = lab.write(llm, BIBLE, OUTLINE, DOSSIER, title="t", video_id="v1", n_opens=3)
    assert "writer.tighten" not in [c["agent"] for c in llm.calls] and rep.final_words == lab.words(d)


def test_narrator_persona_claims_no_invented_credentials():
    # YouTube's AI-persona rules: the narrator must not pose as a finance professional.
    import json, re
    from pathlib import Path
    ch = json.loads(Path(__file__).resolve().parents[1].joinpath("fixtures/channel_business.json").read_text())
    text = json.dumps(ch).lower()
    for bad in ("former credit analyst", "years reading other people's annual reports",
                "former banker", "former analyst", "former trader", "cfa", "certified financial"):
        assert bad not in text, bad
