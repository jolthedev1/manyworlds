"""Concept-first packaging: title and thumbnail developed together from the editorial thesis.

Extends the idea-stage `PackagingConcept` (schemas/creative.py), which stays as the cheap
one-line packaging check during ideation. A `PackagingSlate` is the per-video record that the
packaging stage produces before any thumbnail is rendered.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

ASSET_ROUTES = ("generated", "authentic_photo", "isolated_composite", "illustration", "typographic",
                "chart", "map", "document", "frame_from_cut")


class AudienceProposition(BaseModel):
    thesis: str = Field(description="the video's editorial thesis in one sentence")
    audience: str = Field(description="who this video will satisfy (the qualified click)")
    promise: str = Field(description="what they get by clicking, in 12 words or fewer")
    must_deliver: list[str] = Field(default_factory=list,
                                    description="scenes/facts in the cut that any package may promise")
    must_not_imply: list[str] = Field(default_factory=list, description="things the video does not deliver")
    verified_figures: list[str] = Field(default_factory=list,
                                        description="numbers checked against primary sources (studio.verified_data); "
                                                    "the only numbers a title or thumbnail may show")


class ThumbConcept(BaseModel):
    id: str
    archetype: str = Field(description="A01-A20 from knowledge/thumbnail_archetypes.json")
    proposition: str = Field(description="why click, in 12 words or fewer; differs per concept")
    title: str
    thumbnail_text: str = Field("", description="optional; must add information the title lacks")
    visual: str = Field(description="what is in the frame, the focal point and what the eye reads first")
    asset_route: str = Field(description="|".join(ASSET_ROUTES))
    asset_needs: list[str] = Field(default_factory=list)
    delivers_in_cut: str = Field(description="which scene or fact in the video pays this off")
    risks: list[str] = Field(default_factory=list)
    real_person_likeness: bool = Field(False, description="a recognisable real person would appear")
    generated_text_in_image: bool = Field(False, description="the image model would have to render words")


class ConceptSet(BaseModel):
    concepts: list[ThumbConcept]


CRITERIA = ("thesis_fidelity", "truthfulness", "proposition_clarity", "single_idea", "tension",
            "title_complementarity", "audience_fit", "originality", "feasibility", "channel_grammar",
            "small_size")
HARD = ("thesis_fidelity", "truthfulness", "feasibility")


class ConceptScore(BaseModel):
    concept_id: str
    scores: dict[str, int] = Field(description="criterion -> 0..2 for each of CRITERIA")
    notes: str = ""
    hard_fails: list[str] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list, description="deterministic findings from code checks")

    @property
    def total(self) -> int:
        return sum(max(0, min(2, self.scores.get(c, 0))) for c in CRITERIA)


class CriticReview(BaseModel):
    scores: list[ConceptScore]
    reject_all: bool = False
    missing_proposition: str = ""
    suggested_archetypes: list[str] = Field(default_factory=list)
    escalate_thesis: bool = Field(False, description="the thesis itself can't be packaged: send back to director")
    favourite: str = ""


class PackagingSlate(BaseModel):
    schema_version: str = "1.0"
    video_id: str = ""
    proposition: AudienceProposition
    rounds: int = 1
    concepts: list[ThumbConcept]
    review: CriticReview
    shortlist: list[str] = Field(default_factory=list, description="up to 3 concept ids, upload order")
    verdict: str = Field("approve", description="approve | reject_all | escalate")
    new_direction: str = ""
