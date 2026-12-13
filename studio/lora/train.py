"""Training plans, packaging and the approval gate.

`plan_training` picks a base model and trainer for the adapter kind and the property's licence
needs, with hyperparameters and a cost estimate. `package_dataset` writes the image+caption zip
trainers expect. `submit` refuses to start a paid job unless spending is enabled
(STUDIO_ALLOW_TRAINING=1) and a recorded approval covers the estimate. It never guesses.

Self-hosted training (Ostris ai-toolkit on a rented GPU) gets a config file too: at volume it is
usually cheaper per adapter than hosted trainers, and it trains bases hosted trainers don't offer.
"""

from __future__ import annotations

import os
import zipfile
from pathlib import Path

from pydantic import BaseModel, Field

from ..schemas.lora import AdapterKind, Dataset, TrainingConfig


class Base(BaseModel):
    id: str
    trainer: str
    inference: str
    licence: str
    commercial_ok: bool
    usd_per_1k_steps: float
    minutes_per_1k_steps: float
    good_for: list[str]
    min_steps: int = 0
    hosted_commercial_ok: bool = False  # commercial use allowed only through the licensed hosted endpoint
    notes: str = ""
    # self-hosted (ai-toolkit on a rented GPU; docs/research/SELF_HOSTED_MEDIA.md, estimates)
    hf_repo: str = ""
    selfhost_s_per_step: float = 0.0   # on a 48 GB L40S, qfloat8, 1024 px, rank 16
    download_gb: float = 0.0           # diffusers weights pulled on a fresh pod
    quality: dict[str, int] = Field(default_factory=dict, description="look -> 0..3, practitioner reports; test")


# Research figures (docs/research/LORA_TRAINING.md, Dec 2026): verify prices on the first keyed run.
# Portability matters: LoRAs on Apache bases are assets we can run anywhere; LoRAs on [dev]/Klein-9B
# bases are commercially usable only on a licensed host (fal, BFL) or under a paid BFL licence.
BASES: dict[str, Base] = {b.id: b for b in [
    Base(id="qwen-image-2512", trainer="fal-ai/qwen-image-2512-trainer-v2", inference="fal-ai/qwen-image-2512/lora",
         licence="Apache-2.0 weights and LoRA (portable, self-hostable, no revenue cap)", commercial_ok=True,
         usd_per_1k_steps=0.95, minutes_per_1k_steps=20, min_steps=500,
         good_for=["style", "character", "motif", "text"],
         notes="broadest style range of the commercially clean bases; strong adherence and in-image text; "
               "inference ~$0.02-0.035/MP on fal, ~$0.003-0.016 self-hosted",
         hf_repo="Qwen/Qwen-Image-2512", selfhost_s_per_step=2.2, download_gb=58,
         quality={"illustration": 3, "flat": 3, "ink": 3, "paper": 3, "isometric": 3, "photoreal": 2, "text": 3}),
    Base(id="flux-2-klein-4b", trainer="ai-toolkit (self-hosted)", inference="comfyui:klein-4b-lora",
         licence="Apache-2.0 (4B only; Klein 9B is non-commercial)", commercial_ok=True,
         usd_per_1k_steps=0.45, minutes_per_1k_steps=12, good_for=["style", "motif"],
         notes="cheap challenger: good flat/vector and semi-real, narrower range than Qwen",
         hf_repo="black-forest-labs/FLUX.2-klein-base-4B", selfhost_s_per_step=0.7, download_gb=16,
         quality={"illustration": 2, "flat": 3, "ink": 2, "paper": 2, "isometric": 2, "photoreal": 2, "text": 1}),
    Base(id="z-image", trainer="fal-ai/z-image-trainer", inference="comfyui:z-image-turbo-lora",
         licence="Apache-2.0", commercial_ok=True, usd_per_1k_steps=2.26, minutes_per_1k_steps=15,
         good_for=["style", "character", "photo"],
         notes="best photoreal/'non-AI' look of the clean bases; train on Base or De-Turbo, not Turbo",
         hf_repo="Tongyi-MAI/Z-Image", selfhost_s_per_step=0.8, download_gb=20,
         quality={"illustration": 1, "flat": 1, "ink": 1, "paper": 1, "isometric": 1, "photoreal": 3, "text": 2}),
    Base(id="flux-3-klein", trainer="blackforestlabs/flux-3/klein/base/trainer",
         inference="blackforestlabs/flux-3/klein/text-to-image/lora",
         licence="FLUX Kommunity: free commercial use under $5M annual revenue; on fal, fal's licence applies "
                 "(secondary sources: verify)", commercial_ok=True, usd_per_1k_steps=4.3, minutes_per_1k_steps=12,
         good_for=["style", "character", "motif"],
         notes="challenger / volume tier: cheapest inference (~$0.012/MP, up to 3 LoRAs)"),
    Base(id="flux-2-dev", trainer="fal-ai/flux-2-trainer", inference="fal-ai/flux-2/lora",
         licence="FLUX.2 [dev] non-commercial weights; outputs commercially usable only on fal-hosted endpoints; "
                 "self-hosting needs BFL licence ($999/month)", commercial_ok=False, hosted_commercial_ok=True,
         usd_per_1k_steps=6.4, minutes_per_1k_steps=15, good_for=["style", "character", "photo"],
         notes="photoreal tier; LoRA is locked to a licensed host"),
    Base(id="qwen-image", trainer="fal-ai/qwen-image-trainer", inference="fal-ai/qwen-image/lora",
         licence="Apache-2.0", commercial_ok=True, usd_per_1k_steps=4.0, minutes_per_1k_steps=20,
         good_for=["style", "character", "motif", "text"], notes="older Qwen-Image; superseded by 2512"),
    Base(id="wan-2.2", trainer="fal-ai/wan-trainer", inference="fal-ai/wan/v2.2-a14b/image-to-video/lora",
         licence="Apache-2.0", commercial_ok=True, usd_per_1k_steps=5.0, minutes_per_1k_steps=45,
         good_for=["video"], notes="motion/style LoRA for open i2v; inference ~$0.10/s",
         hf_repo="Wan-AI/Wan2.2-I2V-A14B", selfhost_s_per_step=2.5, download_gb=65),
]}

def select_base(look: str, kind: str = "style", *, require_portable: bool = True) -> tuple[str, str | None, str]:
    """(first choice, cheap challenger, why) chosen on expected quality for the look, then cost.

    Licence is a gate, not the ranking: a non-portable base is excluded only when the adapter must
    run self-hosted. Quality scores are practitioner reports; the experiment's blind eval decides.
    """
    if kind == "video":
        return "wan-2.2", None, "only open i2v base with LoRA support and an Apache licence"
    look = look.lower()
    key = next((k for k in ("photoreal", "ink", "paper", "isometric", "flat", "illustration", "text") if k in look),
               "illustration")
    pool = [b for b in BASES.values() if kind in b.good_for and b.quality
            and (b.commercial_ok if require_portable else (b.commercial_ok or b.hosted_commercial_ok))]
    ranked = sorted(pool, key=lambda b: (-b.quality.get(key, 0), b.usd_per_1k_steps))
    first = ranked[0]
    challenger = next((b for b in ranked[1:] if b.usd_per_1k_steps < first.usd_per_1k_steps), None)
    why = (f"'{key}' looks: {first.id} scores {first.quality.get(key)} of 3 on reported quality"
           + (f"; {challenger.id} ({challenger.quality.get(key)}/3) is the cheaper challenger" if challenger else ""))
    return first.id, challenger.id if challenger else None, why


DEFAULT_BASE = {"video": "wan-2.2"}  # everything else: qwen-image-2512 (photoreal properties: pass base="flux-2-dev")

DEFAULTS = {  # kind -> (steps, rank, lr, caption_dropout)
    AdapterKind.style: (1500, 16, 1e-4, 0.05),
    AdapterKind.character: (1200, 16, 1e-4, 0.0),
    AdapterKind.motif: (1000, 8, 1e-4, 0.0),
    AdapterKind.video: (1200, 32, 1e-4, 0.0),
}


def plan_training(ds: Dataset, *, base: str | None = None, require_commercial: bool = True,
                  hosted_only: bool = True) -> TrainingConfig:
    """`hosted_only`: the adapter will only ever run on the trainer's licensed hosted endpoint, which
    makes [dev]-class bases usable commercially (the LoRA is then not portable)."""
    if base is None:
        base = DEFAULT_BASE.get(ds.kind.value, "qwen-image-2512")
    b = BASES[base]
    if require_commercial and not (b.commercial_ok or (hosted_only and b.hosted_commercial_ok)):
        raise ValueError(f"{base}: {b.licence}; pick a commercially eligible base or clear the licence first")
    if ds.kind.value not in b.good_for:
        raise ValueError(f"{base} is not suited to {ds.kind.value} adapters ({', '.join(b.good_for)})")
    steps, rank, lr, drop = DEFAULTS[ds.kind]
    n = len(ds.usable())
    # more images -> more steps (about 60-80 steps per image for style), within sane bounds
    if ds.kind == AdapterKind.style and n:
        steps = max(1000, min(3000, n * 70))
    steps = max(steps, b.min_steps)
    return TrainingConfig(base_model=b.id, trainer=b.trainer, inference_endpoint=b.inference, kind=ds.kind,
                          trigger=ds.trigger, steps=steps, rank=rank, learning_rate=lr, caption_dropout=drop,
                          est_usd=round(b.usd_per_1k_steps * steps / 1000, 2),
                          est_minutes=round(b.minutes_per_1k_steps * steps / 1000, 1), licence_note=b.licence)


def package_dataset(ds: Dataset, out: Path, items=None) -> Path:
    """Images plus same-named .txt captions, the layout fal and ai-toolkit trainers both read."""
    items = items if items is not None else ds.usable()
    if not items:
        raise ValueError("no approved, trainable images to package")
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for k, it in enumerate(items):
            p = Path(it.path)
            name = f"{k:03d}{p.suffix.lower()}"
            z.write(p, name)
            if not it.caption:
                raise ValueError(f"{p.name}: no caption (run caption_dataset first)")
            z.writestr(f"{k:03d}.txt", it.caption)
    return out


def fal_arguments(cfg: TrainingConfig, zip_url: str) -> dict:
    args = {"images_data_url": zip_url, "steps": cfg.steps, "trigger_word": cfg.trigger,
            "learning_rate": cfg.learning_rate}
    if cfg.kind == AdapterKind.style:
        args["is_style"] = True
    return args


def ai_toolkit_config(cfg: TrainingConfig, dataset_dir: str, name: str) -> str:
    """YAML for Ostris ai-toolkit (self-hosted on a rented GPU). Field names follow its example
    configs; check them against the version you install."""
    return f"""job: extension
config:
  name: {name}
  process:
    - type: sd_trainer
      training_folder: output
      device: cuda:0
      trigger_word: "{cfg.trigger}"
      network: {{type: lora, linear: {cfg.rank}, linear_alpha: {cfg.rank}}}
      save: {{dtype: float16, save_every: {max(250, cfg.steps // 4)}, max_step_saves_to_keep: 4}}
      datasets:
        - folder_path: {dataset_dir}
          caption_ext: txt
          caption_dropout_rate: {cfg.caption_dropout}
          resolution: [512, 768, {cfg.resolution}]
          cache_latents_to_disk: true   # encode once; every step reuses the latents
      # text embeddings are cached too, so the trigger must be written into every caption (captions.py does)
      train: {{batch_size: {cfg.batch_size}, steps: {cfg.steps}, lr: {cfg.learning_rate}, optimizer: adamw8bit,
              gradient_checkpointing: true, noise_scheduler: flowmatch, dtype: bf16, cache_text_embeddings: true}}
      model: {{name_or_path: "{BASES[cfg.base_model].hf_repo if cfg.base_model in BASES and BASES[cfg.base_model].hf_repo else cfg.base_model}", quantize: true, qtype: qfloat8}}
      sample: {{sample_every: {max(250, cfg.steps // 4)}, sampler: flowmatch, prompts: ["{cfg.trigger}, a lighthouse on a cliff at dusk", "{cfg.trigger}, two people sharing an umbrella in rain"]}}
"""


class Approval(BaseModel):
    approved_by: str = Field(description="who approved (a name or role, not an email)")
    max_usd: float = Field(gt=0)
    scope: str = Field(description="what was approved, e.g. 'editorial-ink style LoRA experiment, 2 runs'")
    date: str


class NeedsApproval(RuntimeError):
    def __init__(self, est_usd: float, why: str):
        super().__init__(f"training needs approval: ~${est_usd:.2f} ({why})")
        self.est_usd = est_usd


def check_spend(cfg: TrainingConfig, approval: Approval | None, already_spent: float = 0.0) -> None:
    if os.environ.get("STUDIO_ALLOW_TRAINING") != "1":
        raise NeedsApproval(cfg.est_usd, "paid training is disabled (STUDIO_ALLOW_TRAINING is not 1)")
    if approval is None:
        raise NeedsApproval(cfg.est_usd, "no recorded approval")
    if already_spent + cfg.est_usd > approval.max_usd:
        raise NeedsApproval(cfg.est_usd, f"would exceed the approved ${approval.max_usd:.2f} "
                                         f"(${already_spent:.2f} already spent)")


def submit(cfg: TrainingConfig, zip_url: str, *, approval: Approval | None, client=None, already_spent: float = 0.0) -> dict:
    """Start a hosted training job. `client` is a fal-like object with .subscribe(endpoint, arguments=...)."""
    check_spend(cfg, approval, already_spent)
    if client is None:
        import fal_client as client  # noqa: F811  (only when actually training)
    return client.subscribe(cfg.trainer, arguments=fal_arguments(cfg, zip_url))
