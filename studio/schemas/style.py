"""Style cards: the artistic identities a property can draw on (v1.3).

A style card is practical production knowledge, not a template: what the style is for, how it looks
(palette, light, texture, composition, camera), how to make it (models, prompt recipe, consistency
mechanism, cost), how type, captions, graphics, motion and sound behave in it, and what it is bad at.
Agents may use a card as is, adapt it, blend two, or invent a new one from the vocabulary.

References are recorded with rights and polarity (positive example vs counterexample) and are for
understanding, never for copying a channel's house style or IP.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class StyleFamily(str, Enum):
    photographic = "photographic"
    illustration = "illustration"
    cartoon = "cartoon"
    craft = "craft"              # paper cutout, collage, stop-motion look
    dimensional = "dimensional"  # isometric, miniature, stylised 3D
    anime = "anime"
    data = "data"


class ConsistencyMechanism(str, Enum):
    prompt_recipe = "prompt_recipe"          # a fixed style prefix + palette words; cheapest, loosest
    style_reference = "style_reference"      # reference images per call (multi-ref edit, saved style id)
    pretrained_lora = "pretrained_lora"      # a commercially eligible LoRA someone else trained
    custom_lora = "custom_lora"              # train our own on 15-40 curated images
    character_sheet = "character_sheet"      # recurring characters from a reference sheet (multi-ref)
    post_process = "post_process"            # grade/texture pass in our compositor (never the only one)


class ModelChoice(BaseModel):
    role: str = Field(description="hero_still | bulk_still | edit | vector | text_in_image | i2v | cutout | depth")
    endpoint: str = Field(description="provider endpoint id, e.g. fal-ai/flux-2-pro")
    family: str = Field(description="prompt dialect: flux | recraft | ideogram | seedream | nano_banana | qwen_edit | gpt_image | kling | veo | hailuo | util")
    est_usd: float = Field(ge=0, description="per image, or per 5 s clip for i2v")
    why: str = ""
    verify: bool = Field(True, description="price/licence from research, not yet confirmed live")


class PromptRecipe(BaseModel):
    style_prefix: str = Field(description="what every image in this style shares, in the model's natural language")
    subject_template: str = Field("{subject}, {action}, {environment}",
                                  description="subject relationship and action before camera jargon")
    palette_words: str = ""
    light: str = ""
    texture: str = ""
    avoid: list[str] = Field(default_factory=list, description="things this style must not show")
    camera: str = Field("", description="default framing / lens language for this style")


class Typography(BaseModel):
    heading: str
    body: str
    numeric: str
    caption_preset: str = Field(description="id of a caption preset (renderer captions presets)")
    notes: str = ""


class GraphicsTreatment(BaseModel):
    background: str = Field(description="what graphics sit on: footage plate, paper texture, flat field ...")
    accent: str
    accent_2: str
    negative: str
    text: str
    muted: str
    surface: str
    line_weight: float = Field(3.0, description="px at 1080p for chart lines and rules")
    corner_radius: float = 6.0
    grain: float = Field(0.05, ge=0, le=0.3)
    motion: str = Field("", description="how graphics build: draw-on, slide, stamp, typewriter ...")
    notes: str = ""


class SoundCharacter(BaseModel):
    music: str
    sfx: str
    ambience: str = ""
    silence: str = ""


class ReferenceRecord(BaseModel):
    title: str
    creator: str = ""
    url: str = ""
    medium: str = ""
    rights: str = Field("study only", description="study only | licensed for conditioning | owned | public domain ...")
    positive: bool = Field(True, description="False marks a counterexample: what this style must not become")
    traits: str = ""
    why_it_works: str = ""


class StyleCard(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9-]+$")
    name: str
    family: StyleFamily
    summary: str = Field(description="one paragraph: what it is and what it feels like to watch")
    audience_experience: str
    suits: list[str] = Field(default_factory=list, description="formats and subjects it serves well")
    media_strategy: str = Field("balanced", description="which modality usually leads with this style")
    palette: dict[str, str] = Field(default_factory=dict, description="named hex colours")
    composition: str = ""
    camera_language: str = ""
    characters: str = Field("", description="how people and recurring characters are drawn and kept consistent")
    motion: str = Field("", description="animation and motion principles")
    combining: str = Field("", description="how generated imagery, footage and graphics work together in this style")
    recipe: PromptRecipe
    models: list[ModelChoice] = Field(default_factory=list)
    consistency: list[ConsistencyMechanism] = Field(default_factory=list, description="in order of preference")
    lora_notes: str = Field("", description="pretrained LoRA options (with licence status) and when to train one")
    typography: Typography
    graphics: GraphicsTreatment
    sound: SoundCharacter
    references: list[ReferenceRecord] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    est_usd_per_video: float = Field(0.0, ge=0, description="direct generation cost for a ~10 min video, typical use")
    parents: list[str] = Field(default_factory=list, description="cards this one was blended or adapted from")
    finish: dict | None = Field(None, description="v2.1: finishing pass for this style's stills "
                                                  "(studio.art.finish.Finish fields); a brand's finish wins")

    def model_for(self, role: str) -> ModelChoice | None:
        return next((m for m in self.models if m.role == role), None)
