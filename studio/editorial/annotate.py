"""Fill in editorial intent the director didn't state, from the beat's role, cue and the story context.

The director (or a person) may set any of it explicitly; this only fills gaps, and never forces a
purpose onto a beat. What it gives sourcing is the important part: the specific subject that must be
on screen and how strict to be about it (media role).
"""

from __future__ import annotations

import re

from ..schemas.editorial import EditorialNote, EditorialPurpose as P, MediaRole, StoryContext
from ..schemas.shotlist import Beat, BeatRole, Energy, ShotList, SourceClass

ROLE_PURPOSES = {
    BeatRole.hook: [P.anticipation, P.emotion],
    BeatRole.setup: [P.establish],
    BeatRole.context: [P.explain],
    BeatRole.evidence: [P.evidence],
    BeatRole.escalation: [P.emotion],
    BeatRole.open_loop: [P.anticipation],
    BeatRole.payoff: [P.reveal],
    BeatRole.transition: [P.transition],
    BeatRole.outro: [P.reinforce],
}
GENERIC_REF = re.compile(r"\b(the (airline|carrier|company|bank|firm|lender|business)|its|it's)\b", re.I)


def _subject_phrase(beat: Beat) -> str:
    """The concrete thing the picture should show: the SHOW cue first, then the director's query."""
    cue = beat.visual_cue or ""
    q = re.split(r",\s*no (logos|text)", beat.shot.prompt_or_query or "")[0]
    return (cue or q or beat.intent).strip()[:120]


def annotate_beat(beat: Beat, story: StoryContext | None, prev: Beat | None = None) -> EditorialNote:
    note = beat.editorial.model_copy() if beat.editorial else EditorialNote()
    if not note.purposes:
        ps = list(ROLE_PURPOSES.get(beat.role, []))
        if beat.energy == Energy.hold and P.reveal not in ps:
            ps.append(P.reveal)
        if beat.source_class == SourceClass.evidence and P.evidence not in ps:
            ps.insert(0, P.evidence)
        note.purposes = ps
    entity = None
    if story is not None:
        text = " ".join([beat.visual_cue, beat.shot.prompt_or_query, beat.text, beat.intent])
        entity = story.entity(text)
        if entity is None and GENERIC_REF.search(beat.text or "") and beat.shot.real_entity:
            entity = story.entity(story.subject)
    if note.subject is None:
        phrase = _subject_phrase(beat)
        if entity and entity.name.lower() not in phrase.lower():
            phrase = f"{entity.name}: {phrase}"
        note.subject = phrase or None
    if note.media_role is None:
        sc = beat.source_class
        if sc in (SourceClass.ai_still, SourceClass.ai_video):
            note.media_role = MediaRole.illustrative
        elif sc in (SourceClass.graphic, SourceClass.evidence):
            note.media_role = MediaRole.authentic_evidence if sc == SourceClass.evidence else MediaRole.illustrative
        elif entity is not None and entity.real and (beat.shot.real_entity or P.evidence in note.purposes
                                                     or P.introduce in note.purposes):
            note.media_role = MediaRole.authentic_evidence
        else:
            note.media_role = MediaRole.contextual
    return note


def annotate(sl: ShotList, story: StoryContext | None = None) -> ShotList:
    """Return a copy with every beat's editorial note filled in (explicit values are kept)."""
    out = sl.model_copy(deep=True)
    story = story or out.story
    out.story = story
    prev = None
    for b in out.beats:
        b.editorial = annotate_beat(b, story, prev)
        prev = b
    return out


def entity_for(beat: Beat, story: StoryContext | None):
    if story is None or beat.editorial is None:
        return None
    return story.entity(beat.editorial.subject or "") or story.entity(" ".join([beat.visual_cue, beat.shot.prompt_or_query]))
