"""Creative half of the pipeline: opportunities -> directed script, every step versioned.

    python -m studio.writers_room --bible fixtures/channel_business.json --opportunities notes.md --out runs/x

Runs as the `room` stage of the make pipeline on the orchestrator (studio.run.make_pipeline): --out is the run
directory and a rerun resumes it. `run()` below is the stage's body.

Needs Claude credentials (`ant auth login`, or ANTHROPIC_API_KEY). With --dry-run it uses FakeLLM
fixtures, which only proves the wiring.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .agents import creative
from .data_grounding import fetch_series, ground_dossier
from .db import connect
from .llm import LLM
from .schemas.channel import ChannelBible
from .schemas.voice import DirectedScript
from .run.artifacts import ArtifactStore


@dataclass
class RoomResult:
    video_id: str
    script: DirectedScript | None
    log: list[str] = field(default_factory=list)
    stopped_at: str | None = None
    concept: Any = None  # the chosen packaging concept (title, thumbnail text), once the room got that far


# The artifact kinds the room writes (studio.run.artifacts); a rerun supersedes them.
ENGINES = ("story", "legacy")  # story = Story Engine v4 (default); legacy = the script lab, opt-in only
ROOM_KINDS = ["idea_card", "packaging", "dossier", "outline", "script_draft", "fact_check", "directed_script"]


def pick_idea(ideas):
    return max(ideas, key=lambda i: i.demand_score * 0.5 + i.novelty_score * 0.3 + i.fit_score * 0.2)


def run(llm: LLM, bible: ChannelBible, opportunities: str, *, out: Path, video_id: str, past_titles=(),
        reference_titles=(), reference_notes: str = "", max_revisions: int = 2,
        fetch=creative._page_text, data_resolver=None, thumb_grammar=None, thumb_card=None,
        engine: str = "story") -> RoomResult:
    """The script is written by Story Engine v4 (studio.story.adapter; docs/STORY_ENGINE.md) from the room's
    research (the default, engine="story"), or, only when asked for with engine="legacy", by the script lab in the
    channel's voice (which needs bible.voice). Any other engine name is refused (no silent fallback).
    `thumb_grammar` (the property's ThumbnailGrammar) turns on the art-directed packaging stage after research;
    it renders only when image models and STUDIO_IMAGE_BUDGET_USD are set, otherwise it saves the art plan."""
    if engine not in ENGINES:
        raise ValueError(f"unknown script engine {engine!r}: one of {', '.join(ENGINES)}")
    if engine == "legacy" and bible.voice is None:
        raise ValueError(f"channel {bible.id!r} has no voice: the legacy script lab needs bible.voice "
                         "(see fixtures/channel_business.json); the default engine (story) does not")
    out.mkdir(parents=True, exist_ok=True)
    conn = connect(out / "studio.db")
    store = ArtifactStore(conn, out)
    res = RoomResult(video_id, None)
    if store.supersede(video_id, ROOM_KINDS):  # a rerun starts the room again
        res.log.append("rerun: earlier artifacts superseded")

    ideas = creative.ideate(llm, bible, opportunities, list(past_titles))
    idea = pick_idea(ideas)
    store.put(video_id, "idea_card", idea, created_by="ideator", note=f"picked from {len(ideas)}")

    concepts = creative.package(llm, idea, bible, list(reference_titles))
    concept, why = creative.choose_concept(llm, concepts, idea, bible, past_titles=list(past_titles), video_id=video_id)
    store.put(video_id, "packaging", concept, created_by="packager", note=why)
    res.concept = concept

    dossier = creative.research(llm, idea, concept, video_id=video_id)
    dossier, vlog = creative.verify_quotes(dossier, fetch=fetch)
    res.log += vlog
    dossier, glog = ground_dossier(dossier, resolve=data_resolver or fetch_series)
    res.log += glog
    store.put(video_id, "dossier", dossier, created_by="researcher", note=f"{len(vlog)} dropped by verification")
    if len(dossier.claims) < 8:
        res.stopped_at = "research: fewer than 8 verified claims"
        return res
    # packaging first: the chosen title + thumbnail become a contract the hook must pay off by 30 s, bound to the
    # verified research (studio.ideation.contract; the Story Engine reads concept.hook_contract)
    from .ideation.contract import from_concept
    concept = res.concept = concept.model_copy(update={"hook_contract": from_concept(concept, dossier)})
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
        (out / "videos" / video_id / "directed_script.json").write_text(ds.model_dump_json(indent=2))
        res.script = ds
        return res

    from .writing import lab  # the legacy path: engine="legacy" only
    res.log.append("script: written by the legacy script lab (engine=legacy was asked for)")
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

    ds = creative.direct_voice(llm, best, bible, video_id=video_id)
    store.put(video_id, "directed_script", ds, created_by="voice_director")
    (out / "videos" / video_id / "directed_script.json").write_text(ds.model_dump_json(indent=2))
    res.script = ds
    return res


def main(argv: list[str] | None = None) -> int:
    """The room alone, as the `room` stage of the make pipeline on the orchestrator (resumable; --out is the run)."""
    from .config import load_env
    load_env()  # .env on the owner's machine; never overrides what is already set
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--bible", type=Path, required=True)
    ap.add_argument("--opportunities", type=Path, required=True, help="Scout output or notes (text)")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--video-id", default="v-0001")
    ap.add_argument("--engine", choices=list(ENGINES), default="story")
    a = ap.parse_args(argv)
    from .run.contracts import EXIT, RoomOut
    from .run.make_pipeline import load_output, run_make
    res, store = run_make(a.opportunities.read_text(), a.bible, a.out, video_id=a.video_id, engine=a.engine,
                          targets=["room"])
    room = load_output(store, "room", RoomOut)
    print(json.dumps({"status": res.status, "stopped_at": room.stopped_at if room else "; ".join(res.reasons),
                      "log": room.log if room else [],
                      "script": str(room.directed_script.resolve(store.dir)) if room and room.directed_script else None},
                     indent=2))
    return EXIT.get(res.status, 1)


if __name__ == "__main__":
    raise SystemExit(main())
