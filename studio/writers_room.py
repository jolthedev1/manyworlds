"""Creative half of the pipeline: opportunities -> directed script, every step versioned.

    python -m studio.writers_room --bible fixtures/channel_business.json --opportunities notes.md --out runs/x

Needs Claude credentials (`ant auth login`, or ANTHROPIC_API_KEY). With --dry-run it uses FakeLLM
fixtures, which only proves the wiring.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path

from .agents import creative
from .data_grounding import fetch_series, ground_dossier
from .costlog import CostLog
from .db import connect
from .llm import LLM
from .pipeline import VideoStateMachine
from .schemas.channel import ChannelBible
from .schemas.qc import Stage
from .schemas.voice import DirectedScript
from .store import ArtifactStore


@dataclass
class RoomResult:
    video_id: str
    script: DirectedScript | None
    log: list[str] = field(default_factory=list)
    stopped_at: str | None = None


def pick_idea(ideas):
    return max(ideas, key=lambda i: i.demand_score * 0.5 + i.novelty_score * 0.3 + i.fit_score * 0.2)


def run(llm: LLM, bible: ChannelBible, opportunities: str, *, out: Path, video_id: str, past_titles=(),
        reference_titles=(), reference_notes: str = "", max_revisions: int = 2,
        fetch=creative._page_text, data_resolver=None, thumb_grammar=None, thumb_card=None,
        engine: str = "legacy") -> RoomResult:
    """The script is written by the script lab in the channel's voice (bible.voice is required), or, with
    engine="story", by Story Engine v4 (studio.story.adapter; docs/STORY_ENGINE.md) from the same research.
    `thumb_grammar` (the property's ThumbnailGrammar) turns on the art-directed packaging stage after research;
    it renders only when image models and STUDIO_IMAGE_BUDGET_USD are set, otherwise it saves the art plan."""
    if bible.voice is None:
        raise ValueError(f"channel {bible.id!r} has no voice: the writers' room writes with the script lab, "
                         "which needs bible.voice (see fixtures/channel_business.json)")
    from .writing import lab
    out.mkdir(parents=True, exist_ok=True)
    conn = connect(out / "studio.db")
    store = ArtifactStore(conn, out)
    sm = VideoStateMachine(conn, store)
    res = RoomResult(video_id, None)
    if sm.start(video_id, bible.id, Stage.idea, by="writers_room"):  # a rerun starts the room again
        res.log.append("rerun: earlier artifacts superseded")

    ideas = creative.ideate(llm, bible, opportunities, list(past_titles))
    idea = pick_idea(ideas)
    store.put(video_id, "idea_card", idea, created_by="ideator", note=f"picked from {len(ideas)}")
    sm.advance(video_id, Stage.idea)

    concepts = creative.package(llm, idea, bible, list(reference_titles))
    concept, why = creative.choose_concept(llm, concepts, idea, bible, past_titles=list(past_titles), video_id=video_id)
    store.put(video_id, "packaging", concept, created_by="packager", note=why)
    sm.advance(video_id, Stage.packaging)

    dossier = creative.research(llm, idea, concept, video_id=video_id)
    dossier, vlog = creative.verify_quotes(dossier, fetch=fetch)
    res.log += vlog
    dossier, glog = ground_dossier(dossier, resolve=data_resolver or fetch_series)
    res.log += glog
    store.put(video_id, "dossier", dossier, created_by="researcher", note=f"{len(vlog)} dropped by verification")
    if len(dossier.claims) < 8:
        res.stopped_at = "research: fewer than 8 verified claims"
        return res
    sm.advance(video_id, Stage.research)
    if thumb_grammar is not None:  # v1.7: package from the verified story, not the topic
        from .packaging_stage import run as package_art
        pk = package_art(llm, idea, concept, dossier, grammar=thumb_grammar, card=thumb_card,
                         outdir=out / "videos" / video_id / "thumbnails", video_id=video_id)
        res.log.append(f"packaging: {pk.mode}, plan {pk.plan_path}" + (f"; {'; '.join(pk.notes[:3])}" if pk.notes else ""))

    if engine == "story":  # v4 replaces outline -> lab -> review loop -> direct_voice
        from .story.adapter import write_for_room
        ds, sr = write_for_room(bible, idea, concept, dossier, out=out, video_id=video_id)
        res.log += [f"story v4: {sr.status}"] + [f"story v4: {x}" for x in sr.reasons]
        if ds is None:
            res.stopped_at = f"script (story v4): {sr.status}: {'; '.join(sr.reasons)[:300]}"
            return res
        store.put(video_id, "directed_script", ds, created_by="story_v4", note=sr.status)
        sm.advance(video_id, Stage.script)
        sm.advance(video_id, Stage.fact_check)
        (out / "videos" / video_id / "directed_script.json").write_text(ds.model_dump_json(indent=2))
        res.script = ds
        return res

    ol = creative.outline(llm, idea, concept, dossier, bible, video_id=video_id)
    store.put(video_id, "outline", ol, created_by="writer.outline", note="; ".join(ol.arc_problems()) or "arc ok")

    best, rep = lab.write(llm, bible, ol, dossier, title=concept.title, video_id=video_id)
    store.put(video_id, "script_draft", best, created_by="writer.lab", note="; ".join(rep.log))
    res.log += [f"lab: {x}" for x in rep.log]

    for attempt in range(max_revisions + 1):
        review = creative.edit_review(llm, best, bible, reference_notes, video_id=video_id)
        banned = creative.banned_phrase_hits(best.text(), bible.banned_phrases)
        rules = creative.script_problems(best)
        fc = creative.fact_check(llm, best, dossier, video_id=video_id)
        store.put(video_id, "fact_check", fc, created_by="fact_checker", note=best.draft_id)
        if review.passed and fc.passed and not banned and not rules:
            break
        if attempt == max_revisions:
            res.stopped_at = f"script: not passing after {max_revisions} revisions (escalate to a person)"
            return res
        notes = review.line_edits + rules + [f"remove banned phrase '{b}'" for b in banned] + [
            f"fact check: '{v.script_text}' is {v.verdict}. {v.note}" for v in fc.verdicts if v.verdict != "supported"]
        best = lab.revise(llm, bible, best, dossier, notes, video_id=video_id, draft_id=f"{best.draft_id}r{attempt + 1}")
        store.put(video_id, "script_draft", best, created_by="writer.lab", note="revision")
    sm.advance(video_id, Stage.script)
    sm.advance(video_id, Stage.fact_check)

    ds = creative.direct_voice(llm, best, bible, video_id=video_id)
    store.put(video_id, "directed_script", ds, created_by="voice_director")
    (out / "videos" / video_id / "directed_script.json").write_text(ds.model_dump_json(indent=2))
    res.script = ds
    return res


def main():
    from .config import load_env
    load_env()  # .env on the owner's machine; never overrides what is already set
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--bible", type=Path, required=True)
    ap.add_argument("--opportunities", type=Path, required=True, help="Scout output or notes (text)")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--video-id", default="v-0001")
    a = ap.parse_args()
    from .llm import make_llm
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    llm = make_llm(CostLog(connect(out / "studio.db")))
    bible = ChannelBible.model_validate_json(a.bible.read_text())
    r = run(llm, bible, a.opportunities.read_text(), out=out, video_id=a.video_id)
    print(json.dumps({"stopped_at": r.stopped_at, "log": r.log,
                      "script": str(out / "videos" / a.video_id / "directed_script.json") if r.script else None}, indent=2))


if __name__ == "__main__":
    main()
