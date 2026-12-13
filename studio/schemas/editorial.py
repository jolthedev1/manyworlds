"""Editorial intelligence (v1.3): what the story is about, and what each moment is for.

The editor works from the whole narrative, not from nouns in one line. `StoryContext` is the
video-level subject model (who and what the story is about, when and where), so a beat that says
"the airline" means United Airlines in 2020, not "an airplane". Each beat may carry editorial
concepts: its purposes, the role its media plays, the specific subject that must be on screen,
and how it relates to the shot before. They are vocabulary for the editor, not mandatory fields.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class EntityKind(str, Enum):
    company = "company"
    person = "person"
    place = "place"
    product = "product"
    event = "event"
    organisation = "organisation"
    thing = "thing"


class Entity(BaseModel):
    name: str
    kind: EntityKind = EntityKind.thing
    aliases: list[str] = Field(default_factory=list, description="other names the narration or archives use")
    era: str | None = Field(None, description="when it matters in this story, e.g. '2020' or '1970s'")
    visual_signatures: list[str] = Field(
        default_factory=list,
        description="what makes it recognisable on screen, e.g. 'blue tail with gold globe', 'Willis Tower, Chicago'")
    real: bool = Field(True, description="real entities are shown with licensed media, never generated")

    def names(self) -> list[str]:
        return [self.name, *self.aliases]


class StoryContext(BaseModel):
    """What the whole video is about. Built once per video, read by the director, sourcer and critic."""

    subject: str = Field(description="the story's main subject, e.g. 'United Airlines'")
    logline: str = ""
    era: str | None = Field(None, description="the story's present, e.g. '2020'")
    places: list[str] = Field(default_factory=list)
    entities: list[Entity] = Field(default_factory=list)
    key_claims: list[str] = Field(default_factory=list)

    def entity(self, text: str | None) -> Entity | None:
        """The entity a phrase refers to (by name or alias, case-insensitive), if any."""
        if not text:
            return None
        t = text.lower()
        best = None
        for e in self.entities:
            for n in e.names():
                if n and n.lower() in t and (best is None or len(n) > len(best[1])):
                    best = (e, n)
        return best[0] if best else None


class EditorialPurpose(str, Enum):
    """What a moment is for. A beat can serve several; none is required."""

    evidence = "evidence"          # proves a claim: the document, the real thing, the record
    explain = "explain"            # makes a mechanism or number understood
    establish = "establish"        # sets place, time, environment
    introduce = "introduce"        # brings in a person, company or product
    anticipation = "anticipation"  # builds toward something; hold the payoff back
    reveal = "reveal"              # delivers it; give it room
    emotion = "emotion"            # makes the viewer feel the stakes
    humor = "humor"                # a gag, an ironic juxtaposition
    metaphor = "metaphor"          # illustrates an idea through an image
    transition = "transition"      # moves between ideas or places
    reinforce = "reinforce"        # lands an important point again


class MediaRole(str, Enum):
    """How the picture relates to the truth of the words. Drives how strict sourcing is."""

    authentic_evidence = "authentic_evidence"  # must actually show the named subject (that company, that place, that event)
    contextual = "contextual"                  # real-world context of the right era and place; need not show the subject itself
    illustrative = "illustrative"              # an image of an idea: metaphor, mood, a generated scene


class ShotRelation(str, Enum):
    """How a shot connects to the one before it (optional craft vocabulary)."""

    continuity = "continuity"      # same scene, next angle
    contrast = "contrast"          # deliberate visual or emotional opposite
    match_cut = "match_cut"        # shape, motion or colour carries across the cut
    escalation = "escalation"      # same idea, bigger
    conceptual = "conceptual"      # linked by idea, not by look
    new_scene = "new_scene"        # a deliberate change of place or time


class EditorialNote(BaseModel):
    """Optional per-beat editorial intent (lives on Beat.editorial)."""

    purposes: list[EditorialPurpose] = Field(default_factory=list)
    media_role: MediaRole | None = None
    subject: str | None = Field(None, description="the specific thing that must be on screen, e.g. 'United Airlines 777s parked'")
    relation: ShotRelation | None = None
    why: str = Field("", description="one line: why this picture here")
    reveal_delay: float = Field(0.0, ge=0, le=3.0, description="hold the visual payoff back this many seconds after the cut")
