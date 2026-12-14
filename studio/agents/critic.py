"""The critic (v1.3): a selective, perceptual second look at a cut, with timestamped, economical repairs.

It never reviews every frame. A cheap local triage picks the moments most likely to be wrong
(sourced shots with weak matches or that fell back, evidence beats without the real subject, long
static holds, runs of the same kind of picture, style drift, QC findings); only those frames go to
the vision model, a handful per video. Without a vision model the triage's own findings are reported
with templated repairs, so a run without credentials still gets a useful edit list.

Each note says where (seconds), what is wrong, why it matters to the viewer, and the cheapest fix
from a fixed menu, with its direct cost.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from .. import knowledge
from ..schemas.editorial import MediaRole
from ..schemas.qc import Issue, Severity
from ..schemas.shotlist import Beat, Energy, ShotList, ShotType

Repair = Literal["keep", "trim", "reorder", "use_better_window", "re_source", "swap_to_graphic", "regenerate",
                 "animate_still", "add_emphasis", "verify_data", "cut"]
REPAIR_USD = {"keep": 0.0, "trim": 0.0, "reorder": 0.0, "use_better_window": 0.0, "re_source": 0.0,
              "swap_to_graphic": 0.0, "regenerate": 0.04, "animate_still": 0.35, "add_emphasis": 0.0, "verify_data": 0.0, "cut": 0.0}
REAL = {ShotType.stock, ShotType.editorial, ShotType.archival}
STILL = {ShotType.ai_still}


class Suspect(BaseModel):
    beat_id: str
    at_seconds: float
    reasons: list[str]
    qc_repair: str | None = None
    weight: float = Field(description="how likely a viewer notices; higher = review first")


class Note(BaseModel):
    beat_id: str
    at_seconds: float
    problem: str
    why_it_matters: str
    repair: Repair
    repair_detail: str = Field(description="concrete: the query, the trim, the new brief line ...")
    est_usd: float = 0.0
    severity: Literal["fix", "consider"] = "consider"
    seen: bool = Field(False, description="True when a vision model looked at the frame")


class CriticNotes(BaseModel):
    notes: list[Note]


def _is_generated(b: Beat) -> bool:
    return b.asset.generation is not None


def triage(sl: ShotList, issues: list[Issue] = (), *, style_id: str | None = None, max_suspects: int = 10) -> list[Suspect]:
    """Cheap, local: which moments deserve a look?"""
    beats = list(sl.beats)
    avg = sum(b.duration for b in beats) / len(beats) if beats else 4.0
    found: dict[str, Suspect] = {}

    def flag(b: Beat, reason: str, w: float, at: float | None = None):
        s = found.setdefault(b.id, Suspect(beat_id=b.id, at_seconds=round(at if at is not None else b.start + 0.5 * b.duration, 2),
                                           reasons=[], weight=0.0))
        s.reasons.append(reason)
        s.weight += w

    for i, b in enumerate(beats):
        planned_real = (b.source_class is not None and b.source_class.value == "real_broll") or b.shot.type in REAL
        evidence = b.editorial is not None and b.editorial.media_role == MediaRole.authentic_evidence
        if planned_real and _is_generated(b) and not evidence:
            flag(b, "planned as real footage, a generated stand-in is on screen", 0.5)
        if b.asset.match_score is not None and b.asset.match_score < 0.55 and not _is_generated(b):
            flag(b, f"weak source match ({b.asset.match_score:.2f})", 0.8)
        ed = b.editorial
        if ed and ed.media_role == MediaRole.authentic_evidence:
            subj = (ed.subject or "").split(":")[0].strip().lower()
            shows = (b.asset.depicts or "").lower()
            if _is_generated(b):
                flag(b, "evidence beat shows a generated image", 1.2)
            elif subj and shows and not any(t in shows for t in subj.split() if len(t) > 3):
                flag(b, f"evidence beat; footage doesn't name '{ed.subject}'", 0.9)
        if b.duration > max(6.0, 2.2 * avg) and b.energy != Energy.hold and b.shot.type in STILL | {ShotType.stock}:
            if b.shot.camera.move.value == "static" or b.shot.type in STILL:
                flag(b, f"{b.duration:.1f}s on one {'still' if b.shot.type in STILL else 'shot'}", 0.6,
                     at=b.start + min(b.duration - 0.5, 5.0))
        if i >= 3 and len({x.shot.type for x in beats[i - 3:i + 1]}) == 1 and b.shot.type != ShotType.motion_graphic:
            flag(b, f"fourth {b.shot.type.value} in a row", 0.4)
        gen = b.asset.generation
        if style_id and gen and gen.params.get("style") and gen.params["style"] != style_id:
            flag(b, f"made in style '{gen.params['style']}', the property uses '{style_id}'", 0.7)
    by_id = {b.id: b for b in beats}
    for iss in issues:
        if iss.beat_id in by_id and iss.severity in (Severity.blocker, Severity.major, Severity.minor):
            flag(by_id[iss.beat_id], f"QC {iss.check}: {iss.message[:90]}",
                 1.1 if iss.severity != Severity.minor else 0.5, at=iss.at_seconds)
            if iss.repair:
                found[iss.beat_id].qc_repair = iss.repair
    return sorted(found.values(), key=lambda s: -s.weight)[:max_suspects]


def _template(b: Beat, s: Suspect) -> Note:
    r = " ".join(s.reasons)
    query = re.sub(r"(,\s*no (logos|text|people|watermarks?))+\s*$", "", b.shot.prompt_or_query, flags=re.I)
    ent = b.editorial.subject.split(":")[0] if b.editorial and b.editorial.subject and ":" in b.editorial.subject else None
    subj = f"{ent} {query}" if ent and ent.lower() not in query.lower() else query
    if s.reasons[0].startswith("QC ") and s.qc_repair:
        return Note(beat_id=b.id, at_seconds=s.at_seconds, problem=s.reasons[0][3:],
                    why_it_matters="an unsourced figure on screen is a claim the channel can't stand behind"
                    if "provenance" in s.reasons[0] else "flagged by final QC",
                    repair="verify_data" if "provenance" in s.reasons[0] else "re_source", repair_detail=s.qc_repair,
                    severity="fix")
    if "stand-in" in r:
        return Note(beat_id=b.id, at_seconds=s.at_seconds, problem=s.reasons[0],
                    why_it_matters="fine for mood; real footage of the place or thing would ground the story",
                    repair="re_source", repair_detail=f"with a keyed stock source: '{query}'")
    if "evidence beat" in r:
        return Note(beat_id=b.id, at_seconds=s.at_seconds, problem=s.reasons[0],
                    why_it_matters="a claim about a real company or event reads as invented when shown with "
                                   "generated imagery", repair="re_source",
                    repair_detail=f"search keyed stock/editorial sources for '{subj}'; if none, swap to a sourced "
                                  f"graphic (document highlight or number) rather than a generic image",
                    severity="fix")
    if "weak source match" in r or "doesn't name" in r:
        return Note(beat_id=b.id, at_seconds=s.at_seconds, problem=s.reasons[0],
                    why_it_matters="generic footage under a specific claim breaks trust", repair="re_source",
                    repair_detail=f"re-source with the subject first: '{subj}'")
    if "s on one" in r:
        return Note(beat_id=b.id, at_seconds=s.at_seconds, problem=s.reasons[0],
                    why_it_matters="a long static hold without a reveal reads as a slide",
                    repair="animate_still" if b.shot.type == ShotType.ai_still else "trim",
                    repair_detail="i2v a 5s move on the hero still" if b.shot.type == ShotType.ai_still
                    else "split at the next sentence and add a second angle",
                    est_usd=REPAIR_USD["animate_still"] if b.shot.type == ShotType.ai_still else 0.0)
    if "in a row" in r:
        return Note(beat_id=b.id, at_seconds=s.at_seconds, problem=s.reasons[0],
                    why_it_matters="same kind of picture for too long flattens the rhythm", repair="reorder",
                    repair_detail="interleave a graphic or real footage beat here")
    if "style" in r and "property uses" in r:
        return Note(beat_id=b.id, at_seconds=s.at_seconds, problem=s.reasons[0],
                    why_it_matters="mismatched art direction looks like a different channel", repair="regenerate",
                    repair_detail="regenerate with the property's style card", est_usd=REPAIR_USD["regenerate"])
    return Note(beat_id=b.id, at_seconds=s.at_seconds, problem=s.reasons[0], why_it_matters="flagged by QC",
                repair="keep", repair_detail="review by eye")


CRITIC_SYSTEM = (
    "You are a senior documentary editor giving notes on a rough cut. You see only the frames the "
    "triage picked, with what each beat is meant to do. For each: is there a real problem a viewer would "
    "notice (irrelevant or generic footage, wrong era or place, off-brief or off-style image, ugly or "
    "cluttered graphic, a hold that drags, a picture that fights the words)? If not, say repair 'keep'. "
    "If so, give the cheapest repair from the menu that fixes it, with a concrete detail (the search "
    "query, the trim point, the brief change). Prefer re-sourcing, trimming, reordering and graphics "
    "(free) over regeneration ($0.04) and animation ($0.35). Be specific and brief; no praise.")


def critique(sl: ShotList, suspects: list[Suspect], *, llm=None, video: Path | None = None,
             workdir: Path | None = None, max_frames: int = 8) -> list[Note]:
    by_id = {b.id: b for b in sl.beats}
    look = suspects[:max_frames] if llm is not None and video is not None else []
    notes: dict[str, Note] = {}
    if look:
        from .judges import frame_at
        frames = [frame_at(video, s.at_seconds, (workdir or video.parent) / "critic" / f"{s.beat_id}.jpg") for s in look]
        listing = "\n".join(
            f"Image {i + 1} = beat {s.beat_id} at {s.at_seconds:.1f}s: words \"{by_id[s.beat_id].text}\" | intent: "
            f"{by_id[s.beat_id].intent}" + (f" | purpose: {', '.join(p.value for p in by_id[s.beat_id].editorial.purposes)}"
                                             f" | role: {by_id[s.beat_id].editorial.media_role.value}"
                                             if by_id[s.beat_id].editorial else "")
            + f" | shows: {by_id[s.beat_id].asset.depicts or by_id[s.beat_id].shot.type.value} | triage: {'; '.join(s.reasons)}"
            for i, s in enumerate(look))
        try:
            res = llm.structured(agent="qc.critic", schema=CriticNotes, video_id=sl.video_id, images=frames, effort="low",
                                 system=CRITIC_SYSTEM + knowledge.brief("critic", tags=["b-roll", "contrast"]),
                                 prompt=f"Story: {(sl.story.subject + ". " + sl.story.logline) if sl.story else ''}\n\n{listing}\n\n"
                                        f"Return one note per image (beat_id and at_seconds as given).")
        except Exception:  # noqa: BLE001 - a finished render is never lost to the critic: template notes below
            res = CriticNotes(notes=[])
        for n in res.notes:
            if n.beat_id in by_id:
                n.seen = True
                n.est_usd = REPAIR_USD.get(n.repair, n.est_usd)
                notes[n.beat_id] = n
    for s in suspects:
        if s.beat_id not in notes:
            notes[s.beat_id] = _template(by_id[s.beat_id], s)
    return sorted((n for n in notes.values() if n.repair != "keep"), key=lambda n: n.at_seconds)


def _ts(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:04.1f}"


def notes_markdown(notes: list[Note], video_id: str) -> str:
    total = sum(n.est_usd for n in notes)
    lines = [f"# Critic notes: {video_id}", "",
             f"{len(notes)} notes; fixing all costs about ${total:.2f} direct. "
             f"Seen = a vision model looked at the frame; otherwise the note comes from local triage.", "",
             "| time | beat | problem | why it matters | repair | cost | seen |", "|---|---|---|---|---|---|---|"]
    for n in notes:
        lines.append(f"| {_ts(n.at_seconds)} | {n.beat_id} | {n.problem} | {n.why_it_matters} | **{n.repair}**: "
                     f"{n.repair_detail} | ${n.est_usd:.2f} | {'yes' if n.seen else 'no'} |")
    return "\n".join(lines) + "\n"
