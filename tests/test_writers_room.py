from pathlib import Path

import pytest

from studio import writers_room
from studio.agents import creative
from studio.llm import FakeLLM
from studio.schemas.channel import ChannelBible
from studio.schemas.creative import Dossier, Outline, ScriptDraft

BIBLE = ChannelBible.model_validate_json(
    (Path(__file__).resolve().parent.parent / "fixtures" / "channel_business.json").read_text())
ENGINE = {"lens": "the central irony", "protagonist": "United's treasurer", "central_irony": "the points beat the planes",
          "question": "what do lenders accept?", "turn": "the miles", "human_stakes": "jobs",
          "best_details": ["22 billion"], "why_fun": "nobody expects it"}

PAGE = " ".join(f"fact number {i} is documented here in full." for i in range(10)) + \
    " Headline: Airline pledges its loyalty program for cash."

STAGES = ["cold_open", "stakes", "mystery", "reveal", "escalation", "payoff", "exit"]


def outline(stages=STAGES, loops=None):
    return {"idea_id": "i1", "hook": "h", "payoff": "p",
            "sections": [{"id": f"s{i}", "purpose": st, "stage": st, "beats": ["b"], "scene": "a desk at 2 a.m."}
                         for i, st in enumerate(stages)],
            "loops": loops if loops is not None else [
                {"id": "L1", "question": "why?", "opens_in": "s0", "closes_in": "s3"},
                {"id": "L2", "question": "how big?", "opens_in": "s1", "closes_in": "s5"}]}


LINE = {"text": "Fact one is true.", "claim_ids": ["c1"], "visual_cue": "SHOW: the pledge headline"}


def fake(fact_check_passes=True, first_outline=None):
    idea = {"id": "i1", "channel": BIBLE.id, "working_title": "Airlines are banks", "premise": "p", "format": "deep dive",
            "demand_score": 0.9, "novelty_score": 0.5, "fit_score": 0.9, "angle": "the week United pledged miles",
            "emotional_promise": "you'll never see a boarding pass the same way"}
    claims = [{"id": f"c{i}", "text": f"fact {i}", "source_ids": ["s1"],
               "supporting_quote": f"fact number {i} is documented here"} for i in range(10)]
    vote = {"votes": [{"persona": 0, "keep_watching": [0.9], "favourite": 0, "why": "x"}]}
    fc_fail = {"draft_id": "d1", "passed": False, "verdicts": [{"claim_id": "c1", "script_text": "x", "verdict": "unsupported"}]}
    fc_ok = {"draft_id": "d1", "passed": True, "verdicts": [{"claim_id": "c1", "script_text": "x", "verdict": "supported"}]}
    review = {"passed": True, "scores": {"hook": 4}, "line_edits": [], "summary": "ok"}
    resp = {
        "ideator": [{"ideas": [idea]}],
        "packager": [{"concepts": [{"idea_id": "i1", "title": "T", "thumbnail_concept": "x", "promise": "p",
                                    "serves_emotional_promise": "the boarding pass as a credit card"}]}],
        "researcher": [{"idea_id": "i1", "summary": "s", "claims": claims,
                        "sources": [{"id": "s1", "url": "https://example.org", "title": "t"}],
                        "narrative": {"crisis_moment": "June 2020, an empty hub", "stakes": "the airline",
                                      "twist": "the miles were worth more than the planes", "claim_ids": ["c1", "c99"]},
                        "visual_evidence": [
                            {"id": "e1", "kind": "headline", "claim_id": "c1", "source_url": "https://example.org",
                             "text": "Airline pledges its loyalty program for cash"},
                            {"id": "e2", "kind": "headline", "claim_id": "c2", "source_url": "https://example.org",
                             "text": "An invented headline the page never had"}]}],
        "writer.outline": [first_outline or outline()] + ([outline()] if first_outline else []),
        # the script lab: one story, one cold open, the open section kept; later sections come back empty (skipped)
        "writer.engine": [{"engines": [ENGINE]}],
        "panel.vote": [vote, vote],
        "writer.open": [{"opens": [{"lens": "a", "lines": [LINE["text"]]}]}],
        "writer.section": [{"id": "s0", "title": "Open", "stage": "cold_open", "lines": [LINE]}]
                          + [{"variants": []} for _ in STAGES[1:]],
        "writer.punchup": [{"edits": []}],
        "panel.retention": [{"scores": []}],
        "writer.revise": [{"edits": []}],
        "script_editor": [review, review],
        "fact_checker": [fc_ok] if fact_check_passes else [fc_fail, fc_ok],
        "voice_director": [{"sections": [{"id": "s1", "delivery": "urgent, low"}],
                            "lines": [{"line": 0, "direction": "steady"}]}],
    }
    return FakeLLM(resp)


def test_room_produces_directed_script_with_cues(tmp_path):
    r = writers_room.run(fake(), BIBLE, "opps", out=tmp_path, video_id="v1", fetch=lambda u: PAGE, engine="legacy")
    assert r.stopped_at is None and r.script.plain_text() == "Fact one is true."
    assert r.script.all_lines()[0].visual_cue == "SHOW: the pledge headline"  # backstop copied the cue
    assert any("e2 dropped" in m for m in r.log)  # invented headline text never reaches the video


def test_room_rerun_in_the_same_folder_starts_again(tmp_path):
    first = writers_room.run(fake(), BIBLE, "opps", out=tmp_path, video_id="v1", fetch=lambda u: PAGE, engine="legacy")
    again = writers_room.run(fake(), BIBLE, "opps", out=tmp_path, video_id="v1", fetch=lambda u: PAGE, engine="legacy")
    assert first.stopped_at is None and again.stopped_at is None
    assert again.script.plain_text() == first.script.plain_text() and "rerun" in again.log[0]


def test_room_revises_after_failed_fact_check(tmp_path):
    llm = fake(False)
    r = writers_room.run(llm, BIBLE, "opps", out=tmp_path, video_id="v1", fetch=lambda u: PAGE, engine="legacy")
    assert r.script is not None
    revision = [c for c in llm.calls if c["agent"] == "writer.revise"][-1]
    assert "fact check" in revision["prompt"]


def test_outline_with_broken_arc_gets_a_corrective_pass(tmp_path):
    llm = fake(first_outline=outline(stages=["stakes", "cold_open", "payoff"]))
    writers_room.run(llm, BIBLE, "opps", out=tmp_path, video_id="v1", fetch=lambda u: PAGE, engine="legacy")
    fix = [c for c in llm.calls if c["agent"] == "writer.outline"][-1]
    assert "must open cold" in fix["prompt"] and "missing" in fix["prompt"]


def test_room_needs_a_channel_voice(tmp_path):
    with pytest.raises(ValueError, match="voice"):
        writers_room.run(fake(), BIBLE.model_copy(update={"voice": None}), "opps", out=tmp_path, video_id="v1",
                         engine="legacy")


def test_room_writes_with_the_story_engine_by_default_and_refuses_unknown_engines(tmp_path, monkeypatch):
    """INTEGRITY_2026-12 #1: the room's default was the legacy lab; the Story Engine is the default now, and a
    misspelt engine is an error, never a quiet fall back to another writer."""
    import inspect
    from studio.story import adapter
    assert inspect.signature(writers_room.run).parameters["engine"].default == "story"
    called = {}

    def fake_write(bible, idea, concept, dossier, *, out, video_id, mode=None):
        from studio.story.pipeline import Result
        called["yes"] = True
        return None, Result("NEEDS_REPAIR", ["stub"], "draft")
    monkeypatch.setattr(adapter, "write_for_room", fake_write)
    r = writers_room.run(fake(), BIBLE.model_copy(update={"voice": None}), "opps", out=tmp_path, video_id="v1",
                         fetch=lambda u: PAGE)
    assert called and r.stopped_at.startswith("script (story v4)")
    with pytest.raises(ValueError, match="unknown script engine"):
        writers_room.run(fake(), BIBLE, "opps", out=tmp_path, video_id="v1", engine="lab")


def test_room_stops_when_research_cannot_be_verified(tmp_path):
    r = writers_room.run(fake(), BIBLE, "opps", out=tmp_path, video_id="v1", fetch=lambda u: "nothing here", engine="legacy")
    assert r.stopped_at.startswith("research")


def test_arc_problems():
    assert Outline.model_validate(outline()).arc_problems() == []
    bad = Outline.model_validate(outline(loops=[
        {"id": "L1", "question": "q", "opens_in": "s0", "closes_in": "s5"},
        {"id": "L2", "question": "q", "opens_in": "s1", "closes_in": "s3"}]))
    assert any("order they were opened" in p for p in bad.arc_problems())
    assert any("closes before" in p for p in Outline.model_validate(outline(loops=[
        {"id": "L1", "question": "q", "opens_in": "s3", "closes_in": "s1"}])).arc_problems())


def test_script_rules():
    d = ScriptDraft.model_validate({"idea_id": "i", "draft_id": "d", "title": "T", "sections": [
        {"id": "s1", "title": "x", "lines": [
            {"text": "United borrowed $6.8 billion. Delta got $9 billion.", "visual_cue": "SHOW: x"},
            {"text": " ".join(["word"] * 30) + ".", "visual_cue": ""}]}]})
    probs = creative.script_problems(d)
    assert any("2 big numbers" in p for p in probs)
    assert any("long sentence" in p for p in probs)
    assert any("no visual cue" in p for p in probs)


def test_evidence_problems_flag_unknown_claims():
    d = Dossier.model_validate({"idea_id": "i", "summary": "s", "sources": [], "claims": [
        {"id": "c1", "text": "t", "source_ids": ["s1"]}],
        "narrative": {"crisis_moment": "m", "stakes": "s", "twist": "t", "claim_ids": ["c9"]},
        "visual_evidence": [{"id": "e1", "kind": "filing", "claim_id": "c7", "source_url": "u"}]})
    assert len(d.evidence_problems()) == 2
