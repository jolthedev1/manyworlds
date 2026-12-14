"""v1.3 critic: local triage picks few moments; vision only on those; notes carry time, reason, cheapest repair."""

from __future__ import annotations

from studio.agents.critic import CriticNotes, Note, critique, notes_markdown, triage
from studio.llm import FakeLLM
from studio.schemas.editorial import EditorialNote
from studio.schemas.qc import Issue, Severity, Stage
from studio.schemas.shotlist import Generation

from .conftest import make_alignment, make_shotlist


def _sl():
    sl = make_shotlist(spans=((0, 1), (2, 3), (4, 5), (6, 7), (8, 9), (10, 11)),
                       types=("stock", "stock", "ai_still", "ai_still", "ai_still", "ai_still")).resolve_timing(make_alignment())
    gen = Generation(provider="fal", model="m", prompt="p", params={"style": "editorial-ink"})
    sl.beats[0].asset.generation = gen  # planned stock, fell back
    sl.beats[0].shot.prompt_or_query = "parked airliners in desert storage, no logos, no text"
    sl.beats[1].asset.generation = gen
    sl.beats[1].editorial = EditorialNote(purposes=["evidence"], media_role="authentic_evidence",
                                          subject="United Airlines: a 777 at the gate")
    sl.beats[2].asset.match_score = 0.3
    return sl


def test_triage_is_selective_and_ranked():
    sl = _sl()
    qc = [Issue(check="graphic_provenance", severity=Severity.major, beat_id="b4", at_seconds=7.0,
                message="number_callout shows data with no source", send_back_to=Stage.shot_list, repair="verify and cite")]
    sus = triage(sl, qc, style_id="cinematic-documentary", max_suspects=4)
    assert len(sus) == 4 and sus[0].beat_id == "b1"  # evidence shown as a generated image ranks first
    reasons = {s.beat_id: " ".join(s.reasons) for s in sus}
    assert "stand-in" in reasons["b0"] and "editorial-ink" in reasons["b0"]
    assert "QC graphic_provenance" in reasons["b4"]
    assert next(s for s in sus if s.beat_id == "b4").at_seconds == 7.0


def test_without_vision_the_notes_come_from_triage_with_concrete_repairs():
    sl = _sl()
    qc = [Issue(check="graphic_provenance", severity=Severity.major, beat_id="b4", at_seconds=7.0,
                message="number_callout shows data with no source", send_back_to=Stage.shot_list, repair="verify and cite")]
    notes = {n.beat_id: n for n in critique(sl, triage(sl, qc))}
    assert notes["b1"].repair == "re_source" and "United Airlines" in notes["b1"].repair_detail and notes["b1"].severity == "fix"
    assert notes["b0"].repair_detail.endswith("'parked airliners in desert storage'")  # generation suffixes stripped
    assert notes["b4"].repair == "verify_data" and notes["b4"].repair_detail == "verify and cite"
    assert not any(n.seen for n in notes.values())
    md = notes_markdown(list(notes.values()), "v1")
    assert "| time | beat |" in md and "re_source" in md


def test_vision_reviews_only_the_triaged_frames(tmp_path, monkeypatch):
    sl = _sl()
    sus = triage(sl)
    import studio.agents.judges as judges
    monkeypatch.setattr(judges, "frame_at", lambda video, t, out, width=768: out)
    seen = CriticNotes(notes=[Note(beat_id="b1", at_seconds=sus[0].at_seconds, problem="a generic jet, not United",
                                   why_it_matters="evidence must show the subject", repair="re_source",
                                   repair_detail="United 777 at O'Hare gate"),
                              Note(beat_id="b2", at_seconds=1.0, problem="fine", why_it_matters="", repair="keep",
                                   repair_detail="")])
    llm = FakeLLM({"qc.critic": [seen]})
    notes = critique(sl, sus, llm=llm, video=tmp_path / "v.mp4", max_frames=2)
    assert len(llm.calls) == 1 and len(llm.calls[0]["images"]) == 2  # selective: only two frames
    by = {n.beat_id: n for n in notes}
    assert by["b1"].seen and "O'Hare" in by["b1"].repair_detail
    assert "b2" not in by  # the critic said keep
    assert any(not n.seen for n in notes)  # the rest still get triage notes


def test_a_failed_vision_call_never_loses_the_render(tmp_path, monkeypatch):
    sl = _sl()
    sus = triage(sl, [])
    import studio.agents.judges as judges
    monkeypatch.setattr(judges, "frame_at", lambda video, t, out, width=768: out)

    class Broke:
        def structured(self, **kw):
            raise RuntimeError("model budget spent")

    notes = critique(sl, sus, llm=Broke(), video=tmp_path / "v.mp4", max_frames=2)
    assert notes and not any(n.seen for n in notes)  # template notes for every suspect, nothing claimed as seen
