"""Custom LoRA adapters as a first-class, versioned, rights-tracked asset (v1.4).

A property's adapter is made from a curated dataset whose every image has a training right on
record, trained with a pinned base model and config, evaluated on a held-out prompt suite, then
registered under a version and promoted only when it passes. Image direction asks the registry
for the active adapter of a style; nothing else hard-codes weights URLs.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class AdapterKind(str, Enum):
    style = "style"          # the property's illustration language: marks, palette, texture, lighting
    character = "character"  # one recurring character, on-model across poses and settings
    motif = "motif"          # a recurring object/prop/emblem of the property
    video = "video"          # motion style for an open i2v model (e.g. Wan)


class DataSource(str, Enum):
    """Where a training image came from. The training right follows from this plus the record."""

    owned = "owned"                # made by us by hand or in our compositor
    commissioned = "commissioned"  # an artist's work under a contract that grants ML training rights
    generated = "generated"        # synthetic: output of a model whose terms allow training on outputs
    public_domain = "public_domain"
    cc0 = "cc0"
    cc_by = "cc_by"                # legally arguable; needs a person's review before use
    stock = "stock"                # stock licences almost always forbid ML training
    unknown = "unknown"


TRAINABLE = {DataSource.owned, DataSource.commissioned, DataSource.generated, DataSource.public_domain, DataSource.cc0}
NEEDS_REVIEW = {DataSource.cc_by}


class DatasetItem(BaseModel):
    path: str
    sha256: str
    width: int
    height: int
    source: DataSource
    rights_note: str = Field("", description="contract id, generator + its terms URL, PD justification ...")
    generator: str | None = Field(None, description="model endpoint, when synthetic")
    caption: str = ""
    tags: dict[str, str] = Field(default_factory=dict, description="subject / setting / composition / light ...")
    dhash: str = ""
    sharpness: float = 0.0
    approved: bool = Field(False, description="a person (or the art director with vision) accepted it as on-style")
    rejected_reason: str | None = None

    @property
    def trainable(self) -> bool:
        return self.source in TRAINABLE and self.rejected_reason is None


class Dataset(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9-]+$")
    property_id: str
    style_id: str | None = None
    kind: AdapterKind
    trigger: str = Field(description="rare token the captions and prompts use, e.g. 'mwink style'")
    items: list[DatasetItem] = Field(default_factory=list)
    notes: str = ""
    created_at: str = Field(default_factory=_now)

    def usable(self) -> list[DatasetItem]:
        return [i for i in self.items if i.trainable and i.approved]


class TrainingConfig(BaseModel):
    base_model: str = Field(description="family + version, e.g. 'qwen-image-2512', 'flux-3-klein', 'wan-2.2'")
    trainer: str = Field(description="endpoint or tool, e.g. 'fal-ai/qwen-image-2512-trainer-v2' or 'ai-toolkit'")
    inference_endpoint: str = Field(description="where the adapter is used")
    kind: AdapterKind
    trigger: str
    steps: int = Field(gt=0)
    rank: int = Field(16, gt=0)
    learning_rate: float = Field(1e-4, gt=0)
    resolution: int = 1024
    batch_size: int = 1
    caption_dropout: float = Field(0.05, ge=0, le=1)
    est_usd: float = Field(ge=0)
    est_minutes: float = Field(ge=0)
    licence_note: str = Field("", description="commercial terms of base model and trainer")
    verify: bool = Field(True, description="prices/endpoints from research, not confirmed live")


class EvalPrompt(BaseModel):
    id: str
    prompt: str
    subject: str
    setting: str
    composition: str
    held_out: bool = Field(True, description="subject not present in the training set")


class EvalSample(BaseModel):
    prompt_id: str
    scale: float
    path: str
    style_score: float = Field(ge=0, le=1, description="similarity to the property's reference look")
    adherence: float | None = Field(None, ge=0, le=1, description="does it show the prompt (vision judge)")
    memorized: bool = Field(False, description="near-copy of a training image")


class EvalReport(BaseModel):
    adapter_id: str
    samples: list[EvalSample] = Field(default_factory=list)
    style_consistency: float = 0.0
    adherence: float | None = None
    diversity: float = Field(0.0, description="mean pairwise distance between outputs; low = collapse")
    memorized_share: float = 0.0
    best_scale: float | None = None
    passed: bool = False
    notes: list[str] = Field(default_factory=list)


class AdapterStatus(str, Enum):
    planned = "planned"
    training = "training"
    candidate = "candidate"   # trained, awaiting or failing eval
    active = "active"         # the one image direction uses for its style/character
    retired = "retired"


class Adapter(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9-]+$", description="<property>-<kind>-<name>")
    version: int = Field(1, ge=1)
    property_id: str
    style_id: str | None = None
    character: str | None = None
    kind: AdapterKind
    trigger: str
    base_model: str
    inference_endpoint: str
    weights_url: str | None = None
    dataset_id: str
    config: TrainingConfig
    eval: EvalReport | None = None
    recommended_scale: float = Field(1.0, gt=0, le=2)
    status: AdapterStatus = AdapterStatus.planned
    rights: str = Field("", description="summary of the dataset's training rights")
    cost_usd: float = 0.0
    parent: str | None = Field(None, description="'<id>@v<n>' this version was retrained from")
    created_at: str = Field(default_factory=_now)
    notes: str = ""

    @property
    def ref(self) -> str:
        return f"{self.id}@v{self.version}"

    @field_validator("weights_url")
    @classmethod
    def _no_secrets(cls, v):
        if v and any(k in v.lower() for k in ("token=", "key=", "signature=")):
            raise ValueError("weights_url must not carry credentials; store a stable URL or a path")
        return v


Decision = Literal["prompt_recipe", "style_reference", "character_sheet", "custom_lora"]
