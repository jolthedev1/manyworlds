"""Rights ledger: one record per asset used in a video."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, model_validator


class LicenseType(str, Enum):
    public_domain = "public_domain"
    cc0 = "cc0"
    cc_by = "cc_by"
    cc_by_sa = "cc_by_sa"
    stock_subscription = "stock_subscription"
    stock_per_item = "stock_per_item"
    editorial = "editorial"
    fair_use_commentary = "fair_use_commentary"
    generated = "generated"
    owned = "owned"  # coded graphics, our own renders, our own voice/music
    free_stock = "free_stock"  # v1.2: a platform licence covering its whole catalogue (Pexels License, Pixabay Content License)


ATTRIBUTION_REQUIRED = {LicenseType.cc_by, LicenseType.cc_by_sa}


class LedgerEntry(BaseModel):
    id: str
    video_id: str
    beat_id: str | None = None
    asset_uri: str
    source_url: str | None = None
    source_name: str
    license_type: LicenseType
    license_detail: str = Field("", description="license name/version, plan, or model license")
    attribution_text: str | None = None
    clip_seconds_used: float | None = None
    commentary_use: bool = False
    verified: bool = Field(False, description="license checked on the source page, not just metadata")
    notes: str = ""
    # v1.2: captured automatically by the sourcing agent (all optional; older entries load unchanged)
    provider: str | None = Field(None, description="media source connector, e.g. wikimedia, pexels")
    provider_asset_id: str | None = None
    creator: str | None = None
    license_url: str | None = None
    terms_url: str | None = Field(None, description="the provider's licence/terms page")
    license_status: str | None = Field(None, description="confirmed | lead (see studio/sourcing/models.py)")
    restrictions: list[str] = Field(default_factory=list, description="trademark, personality rights, ...")
    content_sha256: str | None = None
    retrieved_at: str | None = None
    review_note: str | None = Field(None, description="what a person must check before publishing")
    # v1.6: who holds the licence and how the file was obtained (brokered MCP sessions, API, web)
    licensee: str | None = Field(None, description="legal entity named on the licence/plan")
    access_route: str | None = Field(None, description="api | mcp:claude.ai-connector | mcp:claude-code-connector | ...")

    @model_validator(mode="after")
    def _rules(self) -> "LedgerEntry":
        if self.license_type in ATTRIBUTION_REQUIRED and not self.attribution_text:
            raise ValueError(f"{self.license_type.value} needs attribution_text")
        if self.license_type == LicenseType.fair_use_commentary and not self.commentary_use:
            raise ValueError("fair-use entries must be commentary use")
        if self.license_type not in (LicenseType.owned, LicenseType.generated) and not self.source_url:
            raise ValueError("third-party assets need a source_url")
        if self.license_status == "unconfirmed":
            raise ValueError("assets whose licence can't be confirmed are never used")
        return self
