"""QC reports. Every issue names the stage a fix should go back to."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class Stage(str, Enum):
    """Per-video pipeline stages, in order."""

    idea = "idea"
    packaging = "packaging"
    research = "research"
    script = "script"
    fact_check = "fact_check"
    voice = "voice"
    shot_list = "shot_list"
    asset_plan = "asset_plan"
    assets = "assets"
    render = "render"
    final_qc = "final_qc"
    review = "review"
    publish = "publish"


STAGE_ORDER = list(Stage)


class Severity(str, Enum):
    blocker = "blocker"
    major = "major"
    minor = "minor"
    advisory = "advisory"  # guidance for the editor (ratios, pacing norms); never blocks


class Issue(BaseModel):
    check: str
    severity: Severity
    message: str
    send_back_to: Stage
    beat_id: str | None = None
    at_seconds: float | None = None
    repair: str | None = Field(None, description="a specific, economical fix, e.g. 're-source b12 with query ...'")


class QCReport(BaseModel):
    video_id: str
    stage: Stage
    passed: bool
    issues: list[Issue] = Field(default_factory=list)
    metrics: dict[str, float] = Field(default_factory=dict)

    @classmethod
    def from_issues(cls, video_id: str, stage: Stage, issues: list[Issue], metrics=None) -> "QCReport":
        passed = not any(i.severity in (Severity.blocker, Severity.major) for i in issues)
        return cls(video_id=video_id, stage=stage, passed=passed, issues=issues, metrics=metrics or {})


class AssetQC(BaseModel):
    beat_id: str
    passed: bool
    reasons: list[str] = Field(default_factory=list)
    checks: dict[str, float] = Field(default_factory=dict)


class ReviewDecision(BaseModel):
    """Your watch-through."""

    video_id: str
    approved: bool
    send_back_to: Stage | None = None
    note: str = ""
    quality_bar_scores: dict[str, int] = Field(
        default_factory=dict, description="criterion id -> 1..5"
    )
