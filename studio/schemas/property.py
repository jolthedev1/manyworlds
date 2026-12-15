"""A media property's founding identity (v1.4).

The property founder turns a premise into one coherent identity that every downstream step reads:
the look (style card), how the look is held together (consistency plan, LoRA adapters planned),
typography and caption treatment, sound character, recurring elements, and the packaging grammar
thumbnails and titles follow. It records why each choice was made and what is still undecided.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from .lora import AdapterKind
from .style import ConsistencyMechanism


class PropertyBrief(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9-]+$")
    name: str
    premise: str = Field(description="what the property is about and why anyone would watch it")
    audience: str = ""
    tone: list[str] = Field(default_factory=list, description="e.g. wry, calm, urgent, warm")
    subjects: list[str] = Field(default_factory=list, description="typical topics, e.g. airlines, banking history")
    formats: list[str] = Field(default_factory=list, description="e.g. long-form explainer, company history")
    recurring_characters: list[str] = Field(default_factory=list, description="short descriptions of recurring figures")
    videos_per_month: int = Field(4, ge=1)
    images_per_video: int = Field(40, ge=0)
    budget_usd_per_video: float = Field(5.0, gt=0)
    approved_refs: int = Field(0, ge=0, description="approved images that define the look (owned, commissioned, generated)")
    must_not_resemble: list[str] = Field(default_factory=list, description="channels or works to keep clear of")
    style_hint: str | None = Field(None, description="a style card id the owner prefers, if any")
    # v2.0
    evidence: Literal["rich", "partial", "scarce", "none"] = Field(
        "partial", description="how much authentic footage and imagery of the typical subjects can be obtained "
                               "free or under our subscriptions: rich (well-filmed modern subjects), partial, scarce "
                               "(little or poor footage), none (pre-photographic or abstract subjects)")


class PlannedAdapter(BaseModel):
    kind: AdapterKind
    subject: str = Field(description="the style, or the character's description")
    trigger: str
    base_model: str
    stage: str = Field(description="experiment stage it belongs to (docs/LORA_EXPERIMENT_PLAN.md)")
    est_usd: float = Field(ge=0)
    needs: list[str] = Field(default_factory=list)


class ThumbnailGrammar(BaseModel):
    max_words: int = 3
    text_side: str = Field("left", description="left | right: text sits opposite the subject")
    text_colour: str
    highlight_colour: str
    ground: str = Field(description="colour behind text when the image is busy")
    font: str
    subject_scale: str = Field("one subject, filling 40-60% of the frame")
    rules: list[str] = Field(default_factory=list)
    # v1.9 brand treatment: "overlay" = words straight on the picture; "paper_strip" = the channel's paper
    # strip with ink words, the key word circled in pen, and the channel mark in a corner
    treatment: str = Field("overlay", description="overlay | paper_strip | ledger_plate (v2.1)")
    paper: str | None = None
    ink: str | None = None
    pen: str | None = None
    mark: str | None = Field(None, description="channel name for the corner mark; None = no mark")


class MediaPlan(BaseModel):
    """v2.0: how a property's videos are made visible, and what that costs. Guidance for the director, not a quota."""

    strategy: str = Field(description="authentic_led | generated_led | graphic_led | balanced")
    shares: dict[str, float] = Field(description="share of runtime per modality (authentic, generated_still, "
                                                 "animated_still, generated_video, graphic)")
    est_media_usd_per_video: float = Field(ge=0, description="generation spend for the planned mix (GPU estimate)")
    advantage: str = Field(description="why this mix is a strength for this property, or the risk it carries")
    why: str


class PropertyIdentity(BaseModel):
    schema_version: str = "1.0"
    property_id: str
    name: str
    premise: str
    style_id: str
    style_why: str
    alternatives: list[str] = Field(default_factory=list, description="other cards considered, with the reason they lost")
    consistency: list[ConsistencyMechanism]
    consistency_why: str
    adapters: list[PlannedAdapter] = Field(default_factory=list)
    caption_preset: str
    heading_font: str
    body_font: str
    palette: dict[str, str] = Field(default_factory=dict)
    sound: str
    recurring_elements: list[str] = Field(default_factory=list)
    packaging: ThumbnailGrammar
    est_usd_per_video: float = Field(ge=0)
    setup_usd: float = Field(0.0, ge=0)
    distinctiveness: list[str] = Field(default_factory=list, description="how it stays clear of named channels")
    open_decisions: list[str] = Field(default_factory=list)
    media_plan: MediaPlan | None = Field(None, description="v2.0: modality mix and production economics")
