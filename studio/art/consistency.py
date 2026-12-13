"""Choose the cheapest consistency mechanism that will actually hold a property's look together.

Not every property needs a LoRA. A photographic documentary style is held together by a prompt
recipe plus our own grade; an illustrated property with recurring characters needs reference sheets
and, once volume justifies it, a custom LoRA trained on approved images. The plan states the
mechanism, why, and what it costs up front and per video.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from ..schemas.style import ConsistencyMechanism as C, StyleCard

LORA_TRAIN_USD = 4.0       # two Qwen-Image-2512 runs (~$1.90 per 2k steps) so one retune fits (research: verify)
LORA_BOOTSTRAP_USD = 2.5   # ~75 Qwen-Image-Edit-2511 renders to grow a 30-image set (research: verify)
LORA_EVAL_USD = 1.5        # 12 held-out prompts x 4 scales on the LoRA endpoint (~$0.03 each)
LORA_IMAGE_USD = 0.03      # per image on fal-ai/qwen-image-2512/lora (fal pages say $0.02-0.035)
STYLE_REF_SETUP_USD = 0.05  # Recraft create-style or a handful of reference renders
MIN_TRAINING_IMAGES = 15


class ConsistencyPlan(BaseModel):
    style: str
    mechanisms: list[C]
    why: str
    setup_usd: float = Field(ge=0)
    per_image_delta_usd: float = Field(0.0, description="extra per image vs the plain model")
    steps: list[str] = Field(default_factory=list)
    lora_break_even_images: int | None = Field(None, description="images after which a LoRA is cheaper than "
                                                                 "per-call style references")


def plan_consistency(card: StyleCard, *, recurring_characters: int = 0, images_per_month: int = 40,
                     approved_images: int = 0, months: int = 3, reference_drift: float | None = None) -> ConsistencyPlan:
    """`reference_drift`: share of reference-conditioned trial images the art director or the style
    band rejected as off-look (studio.lora.evaluate). Above ~25% the look isn't holding by references
    alone, which justifies a LoRA whatever the volume."""
    fam = card.family.value
    steps: list[str] = []
    if fam == "photographic" and recurring_characters == 0:
        return ConsistencyPlan(style=card.id, mechanisms=[C.prompt_recipe, C.post_process],
                               why="photographic looks are held by a fixed recipe and our shared grade/grain pass; "
                                   "a LoRA would add cost and risk for no gain",
                               setup_usd=0.0, steps=["use the card recipe verbatim", "grade every still with the property LUT"])
    mech = [C.style_reference]
    setup = STYLE_REF_SETUP_USD
    steps.append("curate 6-10 approved reference images (generated, owned or licensed for conditioning)")
    if recurring_characters:
        mech.append(C.character_sheet)
        steps.append(f"generate a character sheet per recurring character ({recurring_characters}): turnaround + 6 poses")
    volume = images_per_month * months
    ref_model = card.model_for("hero_still")
    per_ref_image = ref_model.est_usd if ref_model else 0.035
    per_lora_image = LORA_IMAGE_USD
    lora_total = LORA_TRAIN_USD + LORA_BOOTSTRAP_USD + LORA_EVAL_USD
    saving = max(1e-6, per_ref_image - per_lora_image)
    break_even = int(lora_total / saving) if per_ref_image > per_lora_image else None
    # a LoRA pays off on cost (volume past break-even) or on consistency (recurring characters, which
    # references hold only loosely across hundreds of images)
    drifting = reference_drift is not None and reference_drift > 0.25
    lora_worth_it = (volume >= 150 or recurring_characters >= 2 or drifting
                     or (break_even is not None and volume >= break_even)) \
        and C.custom_lora in card.consistency
    if lora_worth_it:
        if approved_images >= MIN_TRAINING_IMAGES:
            mech.append(C.custom_lora)
            setup += LORA_TRAIN_USD + LORA_EVAL_USD
            steps.append(f"train a custom LoRA on the {approved_images} approved images (~${LORA_TRAIN_USD:.2f} + "
                         f"${LORA_EVAL_USD:.2f} eval; studio.lora); register it, promote after eval, "
                         "and bulk stills switch to the LoRA endpoint automatically")
        else:
            steps.append(f"bootstrap {MIN_TRAINING_IMAGES - approved_images}+ more approved images (synthetic, ~"
                         f"${LORA_BOOTSTRAP_USD:.2f}, or commissioned with a training grant), then train a custom "
                         f"LoRA (~${LORA_TRAIN_USD + LORA_EVAL_USD:.2f}): ~{volume} images over {months} months "
                         f"justifies it" + (f" (break-even ~{break_even} images)" if break_even else ""))
    mech.append(C.post_process)
    why = ("reference images keep palette and mark-making stable for cents; "
           + ("character sheets keep recurring figures on-model; " if recurring_characters else "")
           + (f"references drift ({reference_drift:.0%} off-look), so a LoRA is needed to hold the look; " if drifting else "")
           + ("a custom LoRA pays for itself at this volume" if lora_worth_it and not drifting
              else "" if lora_worth_it else "a LoRA isn't worth it at this volume yet"))
    return ConsistencyPlan(style=card.id, mechanisms=mech, why=why, setup_usd=round(setup, 2), steps=steps,
                           lora_break_even_images=break_even)
