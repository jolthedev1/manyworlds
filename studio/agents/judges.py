"""Vision judges on the render (Claude vision through the LLM interface).

- relevance: does each shot show what its beat intends and what the narrator is saying?
  One mid-beat frame per beat, batched. Replaces the old vlm_pass stub.
- watchability: pairwise, the render's contact sheet + script vs each reference video in the
  bible (their contact sheets, or notes when no sheet exists). Pairwise, never absolute.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from pydantic import BaseModel, Field

from ..llm import LLM
from ..schemas.channel import ChannelBible
from ..schemas.creative import PairwiseVerdict
from ..schemas.shotlist import ShotList


class ShotVerdict(BaseModel):
    beat_id: str
    score: float = Field(ge=0, le=1, description="1 = clearly shows what the words and intent need")
    matches_words: bool
    reads_as_slide: bool = Field(description="full-screen text on a flat background")
    watermark_or_logo: bool = Field(False, description="v1.2: a watermark, stock-site stamp, broadcaster or channel bug, burned-in caption/lower third or other overlay added on top of the picture. Logos that are part of the real scene (aircraft livery, shop signs, products, the subject's own branding) are NOT overlays")
    problems: list[str] = Field(default_factory=list)


class RelevanceBatch(BaseModel):
    verdicts: list[ShotVerdict]


def frame_at(video: Path, t: float, out: Path, width: int = 768) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1",
                    "-vf", f"scale={width}:-2", "-q:v", "3", str(out)], check=True)
    return out


def relevance(llm: LLM, video: Path, sl: ShotList, workdir: Path, *, batch: int = 6) -> dict[str, ShotVerdict]:
    """Score every beat's picture against its intent and words. Frame at 60% of the beat, after
    entrances have settled."""
    out: dict[str, ShotVerdict] = {}
    beats = list(sl.beats)
    for k in range(0, len(beats), batch):
        group = beats[k:k + batch]
        frames = [frame_at(video, b.start + 0.6 * b.duration, workdir / f"rel_{b.id}.jpg") for b in group]
        listing = "\n".join(
            f"Image {i + 1} = beat {b.id} [{(b.source_class.value if b.source_class else '?')}, {b.shot.type.value}]: "
            f"words \"{b.text}\" | intent: {b.intent}"
            + (f" | script cue: {b.visual_cue}" if b.visual_cue else "") for i, b in enumerate(group))
        res = llm.structured(
            agent="qc.relevance", schema=RelevanceBatch, video_id=sl.video_id, images=frames, effort="low",
            system=("You are a documentary editor checking a rough cut frame by frame. Judge each frame only "
                    "against its beat: does the picture show what the narrator is saying and what the beat "
                    "intends? Sourced B-roll (stock/editorial/archival) must show the actual thing being said, the right "
                    "era and place, not just a loosely related image. Stand-in plates labelled STAND-IN count as "
                    "placeholders: judge their composition and intent, not their art. Flag frames that read as a slide "
                    "(text on a flat background), and any overlay added on top of the picture (watermark, stock stamp, channel bug, burned-in caption); logos that belong to the real scene, such as an aircraft's livery, are not overlays."),
            prompt=f"{listing}\n\nReturn one verdict per image, beat_id as given.")
        for v in res.verdicts:
            out[v.beat_id] = v
    return out


def watchability(llm: LLM, contact_sheet: Path, script_text: str, bible: ChannelBible, *, video_id: str) -> list[PairwiseVerdict]:
    refs = bible.reference_videos
    verdicts = []
    for ref in refs:
        images = [contact_sheet] + ([Path(ref.contact_sheet)] if ref.contact_sheet and Path(ref.contact_sheet).exists() else [])
        ref_desc = (f"Image 2 is the contact sheet of the reference '{ref.title}'." if len(images) == 2
                    else f"The reference '{ref.title}' has no contact sheet; its notes: {ref.notes or ref.why}")
        verdicts.append(llm.structured(
            agent="qc.watchability", schema=PairwiseVerdict, video_id=video_id, images=images,
            system=("You judge whether a viewer would keep watching. Compare a rough cut with a reference video from "
                    "the channel's quality bar: evidence on screen, visual variety, sense of story, polish. Be "
                    "honest: preferring the rough cut means it would hold attention as well as the reference."),
            prompt=(f"Image 1 is the contact sheet of the rough cut (A). {ref_desc} (B).\n\nRough cut script:\n"
                    f"{script_text[:6000]}\n\nSet judge='watchability-judge', criterion='watchability', "
                    f"candidate_a='{video_id}', candidate_b='{ref.title}'.")))
    return verdicts
