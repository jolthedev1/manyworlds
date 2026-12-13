"""Image briefs: before any picture is generated, say what it must communicate and why an image is right.

A brief carries the idea, the subject/action/environment, the composition (where the focal point
sits and where the quiet zone for type or graphics is), the layering plan for animation (subject
cutout over a background plate), how it moves, and what must stay consistent (recurring characters,
palette). The prompt compiler turns a brief into a model-specific request; the critic checks the
result against the brief, not against a vibe.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

from ..schemas.editorial import EditorialPurpose as P, StoryContext
from ..schemas.shotlist import Beat, CameraMove, Energy
from ..schemas.style import StyleCard


class ImageBrief(BaseModel):
    beat_id: str
    communicates: str = Field(description="the idea the viewer must get from this picture in under two seconds")
    why_image: str = Field(description="why a generated image is the right medium here (not footage or a graphic)")
    subject: str
    action: str = ""
    environment: str = ""
    focal_point: str = Field("right third", description="where the eye lands")
    quiet_zone: str = Field("left third", description="clear area for captions, labels or a composited graphic")
    shot_size: str = Field("medium", description="wide | medium | close | detail")
    layers: list[str] = Field(default_factory=lambda: ["background plate", "subject"],
                              description="separate layers to generate or cut out, back to front")
    motion: str = Field("slow push-in", description="parallax, push-in, i2v action, or hold")
    continuity: list[str] = Field(default_factory=list, description="recurring characters/locations/props to keep consistent")
    avoid: list[str] = Field(default_factory=list)
    fits: str = Field("", description="how it sits between the shots before and after")


QUIET = {"right third": "left third", "left third": "right third", "centre": "top band"}


def _split_subject(text: str) -> tuple[str, str, str]:
    """'a boardroom at night where lenders study a contract' -> subject / action / environment (rough)."""
    t = re.sub(r",\s*no (logos|text).*$", "", text.strip())
    env = ""
    m = re.search(r"\b(in|at|inside|on|over|across)\b (.+)$", t)
    if m:
        env, t = m.group(0), t[: m.start()].strip()
    m = re.search(r"\b(\w+ing)\b(.*)$", t)
    action = ""
    if m and m.start() > 0:
        action, t = m.group(0).strip(), t[: m.start()].strip()
    return t or text, action, env


def brief_for(beat: Beat, card: StyleCard, story: StoryContext | None = None, *, prev: Beat | None = None,
              nxt: Beat | None = None, llm=None, video_id: str | None = None) -> ImageBrief:
    note = beat.editorial
    base_text = beat.shot.prompt_or_query or beat.visual_cue or beat.intent
    subject, action, env = _split_subject(base_text)
    purposes = set(note.purposes) if note else set()
    focal = "centre" if (beat.energy == Energy.hold or P.reveal in purposes) else "right third"
    size = "wide" if P.establish in purposes else "close" if (P.emotion in purposes or P.reveal in purposes) else "medium"
    motion = ("hold, then a slow push-in" if beat.energy == Energy.hold else
              "i2v: one clear physical action" if beat.shot.type.value == "ai_i2v" else
              "depth parallax drift" if beat.shot.camera.move == CameraMove.parallax else
              f"{beat.shot.camera.move.value.replace('_', ' ')} via our compositor")
    why = (note.why if note and note.why else
           "no camera captured this moment; a styled reconstruction shows it without faking evidence"
           if card.family.value == "photographic" else f"this property's primary medium is {card.name.lower()} imagery")
    avoid = list(card.recipe.avoid)
    if story:
        avoid += [f"any real {e.kind.value} identity ({e.name})" for e in story.entities if e.real and e.kind.value in ("company", "person")][:3]
    b = ImageBrief(beat_id=beat.id, communicates=beat.intent, why_image=why, subject=subject, action=action,
                   environment=env, focal_point=focal, quiet_zone=QUIET[focal], shot_size=size, motion=motion,
                   continuity=[], avoid=avoid,
                   fits=(f"after '{prev.intent[:50]}'" if prev else "opening image") + (f"; before '{nxt.intent[:50]}'" if nxt else ""))
    if llm is None:
        return b
    try:
        return llm.structured(system=f"You are the art director. Style: {card.name}. {card.summary}",
                              prompt=(f"Write the image brief for this beat. Narration: \"{beat.text}\". Intent: {beat.intent}. "
                                      f"Editorial: {note.model_dump() if note else '-'}. Story: {story.subject if story else '-'}. "
                                      f"Neighbours: {b.fits}. Start from this draft and improve it:\n{b.model_dump_json()}"),
                              schema=ImageBrief, agent="art.brief", video_id=video_id, effort="low")
    except Exception:  # noqa: BLE001 - the deterministic brief is always usable
        return b
