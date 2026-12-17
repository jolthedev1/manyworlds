"""Model-specific prompt compiler: one image brief + one style card -> the request a given model wants.

Models speak different dialects. FLUX reads a descriptive paragraph and ignores negative prompts
(so avoidances become positive constraints). Recraft wants a short prompt plus a saved style id.
Ideogram takes a negative prompt and a style type. GPT Image follows exact staging but defaults to its
most expensive quality, so quality is always set. Edit models (Seedream, Nano Banana) take reference
images and an instruction. Image-to-video models want motion only: what moves and how the camera
behaves, never a re-description of the picture.

UNTESTED against the live endpoints (no FAL_KEY here): argument names follow the fal model pages as
researched (docs/research/GENERATION_MODELS.md) and must be checked before first paid use.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from ..schemas.style import ModelChoice, StyleCard
from .brief import ImageBrief


class Request(BaseModel):
    endpoint: str
    family: str
    prompt: str
    arguments: dict = Field(default_factory=dict)
    est_usd: float = 0.0


def _composition(b: ImageBrief) -> str:
    return (f"{b.shot_size} shot, focal point on the {b.focal_point}, keep the {b.quiet_zone} calm and uncluttered "
            f"for on-screen text")


def _positive_avoid(avoid: list[str]) -> str:
    """FLUX-style models don't take negatives; state the clean version instead."""
    m = {"text": "no lettering anywhere", "logos": "unbranded objects", "brand liveries": "plain unbranded liveries",
         "recognisable real people": "anonymous figures seen from behind or out of focus",
         "real people's likeness": "generic anonymous figures"}
    out = [m.get(a, "") for a in avoid]
    return ", ".join(dict.fromkeys(x for x in out if x))


def compile_request(brief: ImageBrief, card: StyleCard, role: str = "hero_still", *, width: int = 1920,
                    height: int = 1080, seed: int | None = None, refs: list[str] | None = None,
                    style_id: str | None = None, lora_url: str | None = None, source_image: str | None = None,
                    seconds: float = 5.0, adapter=None, model: ModelChoice | None = None) -> Request:
    """`model` overrides the card's choice for the role (e.g. a training-safe bootstrap model)."""
    if adapter is not None and role not in ("i2v", "edit", "vector", "cutout", "depth"):
        return _adapter_request(brief, card, adapter, width=width, height=height, seed=seed)
    m: ModelChoice | None = model or card.model_for(role) or card.model_for("hero_still")
    if m is None:
        raise ValueError(f"style {card.id} names no model for {role}")
    r = card.recipe
    scene = r.subject_template.format(subject=brief.subject, action=brief.action or "", environment=brief.environment or "")
    scene = ", ".join(s.strip() for s in scene.split(",") if s.strip())
    fam = m.family
    if fam == "flux":
        prompt = (f"{r.style_prefix}. {scene}. {_composition(brief)}. "
                  + (f"Palette: {r.palette_words}. " if r.palette_words else "")
                  + (f"Light: {r.light}. " if r.light else "") + (f"Texture: {r.texture}. " if r.texture else "")
                  + (f"Camera: {r.camera}. " if r.camera else "")
                  + (_positive_avoid(brief.avoid or r.avoid) + "." if _positive_avoid(brief.avoid or r.avoid) else ""))
        args = {"prompt": prompt, "image_size": {"width": width, "height": height}, "num_images": 1, "output_format": "jpeg"}
        if lora_url:
            args["loras"] = [{"path": lora_url, "scale": 1.0}]
    elif fam == "recraft":
        prompt = f"{scene}. {_composition(brief)}"[:900]
        args = {"prompt": prompt, "image_size": {"width": width, "height": height}}
        if style_id:
            args["style_id"] = style_id
        else:
            prompt = f"{r.style_prefix}. {prompt}"[:900]
            args["prompt"] = prompt
    elif fam == "ideogram":
        prompt = f"{r.style_prefix}. {scene}. {_composition(brief)}. {r.palette_words}"
        args = {"prompt": prompt, "negative_prompt": ", ".join(brief.avoid or r.avoid), "image_size": {"width": width, "height": height},
                "rendering_speed": "BALANCED"}
    elif fam == "gpt_image":
        prompt = (f"{r.style_prefix}. Draw exactly this: {scene}. {_composition(brief)}. "
                  f"Do not include: {', '.join(brief.avoid or r.avoid)}.")
        args = {"prompt": prompt, "quality": "medium", "image_size": "1536x1024", "num_images": 1}
    elif fam in ("seedream", "nano_banana", "qwen_edit") and card.illustration is not None:
        spec = card.illustration  # v2.2: a house illustration style sends its exact recipe, nothing improvised
        if spec.refused(scene):
            raise ValueError(f"style {card.id} refuses this scene: {', '.join(spec.refused(scene))}")
        prompt = spec.prompt(scene, quiet_zone=brief.quiet_zone, with_references=bool(refs))
        args = {"prompt": prompt, "num_images": 1, "negative_prompt": ", ".join(dict.fromkeys(spec.negative + brief.avoid))}
        if refs:
            args["image_urls"] = refs[: spec.max_references]
        if fam in ("seedream", "qwen_edit"):
            args["image_size"] = {"width": width, "height": height}
        else:
            args["aspect_ratio"] = "16:9"
        seed = spec.seed if seed is None else seed
    elif fam in ("seedream", "nano_banana", "qwen_edit"):
        prompt = (f"{r.style_prefix}. {scene}. {_composition(brief)}. Keep the style, palette and recurring elements of the "
                  f"reference images." if refs else f"{r.style_prefix}. {scene}. {_composition(brief)}.")
        args = {"prompt": prompt, "num_images": 1}
        if refs:
            args["image_urls"] = refs[:10]
        if fam in ("seedream", "qwen_edit"):
            args["image_size"] = {"width": width, "height": height}
        else:
            args["aspect_ratio"] = "16:9"
    elif fam in ("kling", "veo", "hailuo"):
        motion = brief.motion.replace("i2v:", "").strip()
        prompt = (f"{motion}. Subtle, physically plausible motion; the camera {('holds still' if 'hold' in motion else 'moves slowly')}; "
                  f"keep the {card.name.lower()} look; no new objects, no text.")
        args = {"prompt": prompt, "image_url": source_image or ""}
        if fam == "kling":
            args["duration"] = "10" if seconds > 7 else "5"
        elif fam == "hailuo":
            args["duration"] = "10" if seconds > 8 else "6"
        else:
            args["duration"] = "8s" if seconds > 6 else "6s" if seconds > 4 else "4s"
            args["generate_audio"] = False
    else:
        prompt = f"{r.style_prefix}. {scene}"
        args = {"prompt": prompt}
    if seed is not None and fam not in ("gpt_image",):
        args["seed"] = seed
    return Request(endpoint=m.endpoint, family=fam, prompt=args.get("prompt", prompt), arguments=args, est_usd=m.est_usd)


def _adapter_request(brief: ImageBrief, card: StyleCard, adapter, *, width: int, height: int, seed: int | None) -> Request:
    """A property LoRA carries the look, so the prompt carries the trigger and the content, not a long
    style description (which would fight the adapter). Light and composition still steer."""
    r = card.recipe
    scene = r.subject_template.format(subject=brief.subject, action=brief.action or "", environment=brief.environment or "")
    scene = ", ".join(x.strip() for x in scene.split(",") if x.strip())
    clean = _positive_avoid(brief.avoid or r.avoid)
    prompt = (f"{adapter.trigger}, {scene}. {_composition(brief)}." + (f" Light: {r.light}." if r.light else "")
              + (f" {clean}." if clean else ""))
    args = {"prompt": prompt, "image_size": {"width": width, "height": height}, "num_images": 1, "output_format": "jpeg",
            "loras": [{"path": adapter.weights_url or "", "scale": adapter.recommended_scale}]}
    if seed is not None:
        args["seed"] = seed
    est = _ADAPTER_INFER_USD.get(adapter.base_model, 0.02)  # research figures: verify
    return Request(endpoint=adapter.inference_endpoint, family="lora", prompt=prompt, arguments=args, est_usd=est)


# per ~1MP image with a LoRA (docs/research/LORA_TRAINING.md; fal pages conflict for Qwen: $0.02-0.035)
_ADAPTER_INFER_USD = {"qwen-image-2512": 0.03, "qwen-image": 0.025, "flux-3-klein": 0.012, "flux-2-dev": 0.024,
                      "z-image-turbo": 0.01}
