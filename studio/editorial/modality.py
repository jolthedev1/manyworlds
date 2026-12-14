"""v2.0: the five media modalities, and the honesty rule for generated media.

The founder and director choose the mix per property and story, among:

- authentic: real footage, photographs, documents (stock, archival, editorial);
- generated_still: an original generated image, shown with a simple camera move;
- animated_still: a generated image brought to life (2.5D parallax, layered motion, atmospherics);
- generated_video: original generated footage (image-to-video);
- graphic: coded graphics, charts, maps and mechanism animations.

Generated media is always illustrative. It may show an idea, a mood or a reconstruction, but never stands
in as evidence or as real-world context, and never shows a real brand, place or person.
"""

from __future__ import annotations

from collections import Counter
from enum import Enum

from ..schemas.editorial import MediaRole
from ..schemas.qc import Issue, Severity, Stage
from ..schemas.shotlist import CODED_TYPES, REAL_MEDIA_TYPES, Beat, CameraMove, ShotList, ShotType


class Modality(str, Enum):
    authentic = "authentic"
    generated_still = "generated_still"
    animated_still = "animated_still"
    generated_video = "generated_video"
    graphic = "graphic"


GENERATED_MODALITIES = {Modality.generated_still, Modality.animated_still, Modality.generated_video}


def modality_of(beat: Beat) -> Modality | None:
    t = beat.shot.type
    if t in REAL_MEDIA_TYPES:
        return Modality.authentic
    if t in CODED_TYPES:
        return Modality.graphic
    if t == ShotType.ai_i2v:
        return Modality.generated_video
    if t == ShotType.ai_still:
        return Modality.animated_still if beat.shot.camera.move == CameraMove.parallax else Modality.generated_still
    return None  # avatar and future types


def modality_shares(sl: ShotList) -> dict[str, float]:
    """Share of runtime per modality (0..1)."""
    total = sum(b.duration for b in sl.beats) or 1.0
    acc: Counter = Counter()
    for b in sl.beats:
        m = modality_of(b)
        if m is not None:
            acc[m.value] += b.duration
    return {m.value: round(acc[m.value] / total, 3) for m in Modality}


def check_generated_honesty(sl: ShotList) -> list[Issue]:
    """A generated picture can illustrate; it can never be the evidence or the real-world context. (Generated
    shots of real brands, places and people are already refused by the shot-list schema.)"""
    issues = []
    for b in sl.beats:
        m = modality_of(b)
        if m not in GENERATED_MODALITIES:
            continue
        role = b.editorial.media_role if b.editorial else None
        if role in (MediaRole.authentic_evidence, MediaRole.contextual):
            issues.append(Issue(
                check="generated_honesty", severity=Severity.blocker, beat_id=b.id, at_seconds=b.start,
                send_back_to=Stage.shot_list,
                message=f"{b.id} is generated ({m.value}) but its role is {role.value}: generated media would pass "
                        f"as real {'evidence' if role == MediaRole.authentic_evidence else 'context'}",
                repair=f"source real media for {b.id}, explain it with a graphic, or make the beat illustrative "
                       f"(an idea or mood, not a claim about what the place or event looked like)"))
    return issues


# ---------------------------------------------------------------- production economics

# Estimated cost of one usable visual by modality (docs/research/AI_NATIVE_PRODUCTION.md, section 3): self-hosted
# stills ~$0.015 including rejects; a usable 5 s generated clip ~$0.25 at 720p-1080p on a rented 5090/H100;
# 2.5D animation of a still runs on our CPU; graphics and free/subscribed authentic media cost no per-video money.
USD_PER_USABLE = {Modality.authentic: 0.0, Modality.generated_still: 0.015, Modality.animated_still: 0.015,
                  Modality.generated_video: 0.25, Modality.graphic: 0.0}

# Default runtime mix by how much authentic material exists for a property's subjects. Illustrated looks move
# weight from photoreal generated video to animated stills; data looks move it to graphics.
_BASE = {
    "rich": {"authentic": .55, "graphic": .20, "animated_still": .15, "generated_still": .05, "generated_video": .05},
    "partial": {"authentic": .30, "graphic": .30, "animated_still": .25, "generated_still": .05, "generated_video": .10},
    "scarce": {"authentic": .10, "graphic": .35, "animated_still": .35, "generated_still": .05, "generated_video": .15},
    "none": {"authentic": .05, "graphic": .40, "animated_still": .35, "generated_still": .05, "generated_video": .15},
}


def plan_mix(evidence: str, family: str) -> dict[str, float]:
    mix = dict(_BASE[evidence])
    if family in ("illustration", "cartoon", "craft", "dimensional", "anime"):
        move = mix["generated_video"] * 0.5  # stylised looks animate better as layered stills than as i2v
        mix["generated_video"] -= move
        mix["animated_still"] += move
    elif family == "data":
        move = mix["animated_still"] * 0.5
        mix["animated_still"] -= move
        mix["graphic"] += move
    return {k: round(v, 3) for k, v in mix.items()}


def strategy_for(mix: dict[str, float]) -> str:
    generated = mix["generated_still"] + mix["animated_still"] + mix["generated_video"]
    lead = max((mix["authentic"], "authentic_led"), (mix["graphic"], "graphic_led"), (generated, "generated_led"))
    return lead[1] if lead[0] >= 0.4 else "balanced"


def media_cost(mix: dict[str, float], visuals: int, clip_seconds: float = 5.0, avg_shot_seconds: float = 5.0) -> float:
    """Generation spend for a video with `visuals` shots in this mix. Generated video is bought per clip."""
    usd = 0.0
    for m in Modality:
        n = visuals * mix.get(m.value, 0.0)
        if m == Modality.generated_video:
            n *= max(1.0, avg_shot_seconds / clip_seconds)
        usd += n * USD_PER_USABLE[m]
    return round(usd, 2)
