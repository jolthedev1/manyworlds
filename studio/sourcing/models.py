"""Shapes shared by the sourcing agent and every media source connector."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field

from ..schemas.ledger import LicenseType


class LicenseStatus(str, Enum):
    """How sure we are of the license, before a person checks it.

    confirmed: the source's own license covers the whole catalogue (Pexels, Pixabay), or an
               authoritative field was cross-checked against a second source (Wikimedia
               metadata matched against the file page's license template).
    lead:      a metadata field says so but nothing has cross-checked it yet (LOC rights
               advisory, NASA guidelines, Internet Archive uploader-set licence). Usable for a
               draft render; must be verified by a person before publishing.
    unconfirmed: unknown or not reusable. Never downloaded.
    """

    confirmed = "confirmed"
    lead = "lead"
    unconfirmed = "unconfirmed"


class MediaKind(str, Enum):
    photo = "photo"
    video = "video"


class SourceCandidate(BaseModel):
    """One search hit: enough to judge it from a preview, before downloading the full file."""

    provider: str
    provider_id: str
    kind: MediaKind
    title: str = ""
    description: str = ""
    tags: list[str] = Field(default_factory=list)
    page_url: str = Field(description="human-readable page for the item (the ledger's source_url)")
    preview_url: str | None = None
    download_url: str | None = Field(None, description="full-size file; None = resolve on download")
    width: int | None = None
    height: int | None = None
    duration: float | None = None
    date: str | None = Field(None, description="capture/creation date as the source gives it")
    creator: str | None = None
    creator_url: str | None = None
    license_type: LicenseType | None = None
    license_name: str = ""
    license_url: str | None = None
    terms_url: str | None = None
    license_status: LicenseStatus = LicenseStatus.unconfirmed
    license_note: str = ""
    attribution_text: str | None = None
    restrictions: list[str] = Field(default_factory=list, description="e.g. trademarked, personality rights")
    query: str = ""
    extra: dict = Field(default_factory=dict, description="connector-private fields needed to download")

    @property
    def key(self) -> str:
        return f"{self.provider}:{self.provider_id}"

    def text(self) -> str:
        return " ".join([self.title, self.description, " ".join(self.tags)])


class CandidateScore(BaseModel):
    """Ranking of one candidate against its beat (0-1 per criterion)."""

    index: int = Field(description="position in the candidate list shown")
    intent: float = Field(ge=0, le=1, description="matches the beat's intent and spoken words")
    era_place: float = Field(ge=0, le=1, description="right era and place (no modern jets in a 1970s beat)")
    style: float = Field(ge=0, le=1, description="fits the channel's visual style")
    quality: float = Field(ge=0, le=1, description="resolution, focus, no compression damage")
    variety: float = Field(ge=0, le=1, description="different from the other shots in the video")
    watermark_or_logo: bool = Field(False, description="a watermark, stock-site stamp, broadcaster or channel bug, burned-in caption/lower third or other overlay added on top of the picture. Logos that are part of the real scene (aircraft livery, shop signs, products, the subject's own branding) are NOT overlays")
    wrong_entity: bool = Field(False, description="shows a different real company, place or person than the words")
    why: str = ""


class RankBatch(BaseModel):
    scores: list[CandidateScore]


class QuerySet(BaseModel):
    queries: list[str] = Field(min_length=1, max_length=5)
    stock_queries: list[str] = Field(default_factory=list, max_length=5, description=
        "2-4 queries of 1-3 common words, the way a stock library tags the clip ('parked airplanes desert', "
        "'airplane graveyard'): no proper nouns, no dates, no brand names")
    era: str | None = None
    place: str | None = None
    shot_type: str | None = None
    mood: str | None = None
    # v1.3 editorial: how strict to be, and about what
    role: str | None = Field(None, description="media role: authentic_evidence | contextual | illustrative")
    must_show: list[str] = Field(default_factory=list, description="names of the real subject (evidence beats must show it)")
    subject_terms: list[str] = Field(default_factory=list, description="head nouns of the subject the picture must contain")
    story_era: str | None = Field(None, description="the story's present; context shots far from it are anachronisms")
