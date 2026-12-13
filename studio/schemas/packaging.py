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
    # v1.7 art direction (optional; docs/research/THUMBNAIL_CRAFT.md). Empty on concepts from older runs.
    move: str = Field("", description="M1-M14 from knowledge/thumbnail_moves.json; the visual idea, not a layout")
    familiar_object: str = Field("", description="the everyday thing the viewer already knows that carries the idea")
    violation: str = Field("", description="what is wrong, impossible or surprising about it")
    art_register: str = Field("", description="editorial_photo|toy_3d|ink_illustration|paper_collage|cinematic_still|graphic_poster")
    key: str = Field("", description="high|mid|low, chosen from the punchline's feeling")
    lighting_meaning: str = Field("", description="what the light says about the story")
    decode_5_words: str = Field("", description="what a viewer gets from the picture alone, without the title, in five words")
    title_job: str = Field("", description="what the title adds that the picture can't show")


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


# ---------------------------------------------------------------- v1.7 thumbnail art direction

class ArtBrief(BaseModel):
    """What the image model must make, and how our compositor finishes it."""
    build: str = Field("single", description="single: one image is the whole scene | layered: a background plate plus a "
                                             "transparent subject that our compositor places, scales and shadows")
    scene: str = Field(description="the full picture in plain words: subject, setting, the violation, what is lit")
    subject: str = Field("", description="layered only: the protagonist alone, to be cut out")
    plate: str = Field("", description="layered only: the background without the protagonist")
    subject_side: str = Field("right", description="left|right|center: where the protagonist sits")
    subject_scale: float = Field(0.55, ge=0.15, le=0.95, description="protagonist height as a fraction of the frame")
    identifiers: list[str] = Field(default_factory=list, description="2-4 visual features (shapes, not words) that make the "
                                   "familiar object unmistakable at phone size, e.g. a credit card's chip, rounded corners, magnetic stripe")
    camera: str = Field("", description="lens, angle and crop")
    palette: list[str] = Field(default_factory=list, description="two or three named colours; one accent reserved for the violation")
    must_not: list[str] = Field(default_factory=list)


class ArtIdea(BaseModel):
    concept: ThumbConcept
    punchline: str = Field(description="the feeling plus the fact the viewer should get")
    why_only_this_video: str = Field(description="why a competitor's video on the same topic couldn't use this picture")
    brief: ArtBrief


class ArtIdeaSet(BaseModel):
    ideas: list[ArtIdea]


ART_CRITERIA = ("idea", "surprise", "decode", "specificity", "title_partnership", "truth", "silhouette",
                "light_colour", "craft", "register_identity", "feed_presence")


class ArtScore(BaseModel):
    draft_id: str
    scores: dict[str, int] = Field(description="criterion -> 0..3 for each of ART_CRITERIA")
    seen_in_5_words: str = Field("", description="what the critic actually decodes at phone size, before reading the title")
    fix: str = Field("", description="the single change that would most improve it")
    flags: list[str] = Field(default_factory=list)

    @property
    def total(self) -> int:
        return sum(max(0, min(3, self.scores.get(c, 0))) for c in ART_CRITERIA)

    @property
    def passes(self) -> bool:
        return self.total >= 22 and self.scores.get("idea", 0) >= 2 and self.scores.get("decode", 0) >= 2


class ArtReview(BaseModel):
    scores: list[ArtScore]
    favourite: str = ""
    slate_note: str = Field("", description="what the slate as a whole is missing")
