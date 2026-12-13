"""The style library: load, adapt, blend and invent style cards.

Cards in styles/*.json are starting points with real production knowledge. Agents can adapt one
(override a few decisions for a property), blend two (e.g. paper-cutout staging with editorial-ink
mark-making) or invent a new one from the artistic vocabulary; every derived card records its parents.
"""

from __future__ import annotations

from pathlib import Path

from ..schemas.style import StyleCard

ROOT = Path(__file__).resolve().parents[2]
STYLES = ROOT / "styles"


def load_styles(folder: Path = STYLES) -> dict[str, StyleCard]:
    return {c.id: c for c in (StyleCard.model_validate_json(p.read_text()) for p in sorted(folder.glob("*.json")))}


def get_style(style_id: str, folder: Path = STYLES) -> StyleCard:
    p = folder / f"{style_id}.json"
    if not p.exists():
        raise KeyError(f"no style card '{style_id}' in {folder} (have: {', '.join(load_styles(folder))})")
    return StyleCard.model_validate_json(p.read_text())


def adapt(card: StyleCard, *, id: str, name: str | None = None, **changes) -> StyleCard:
    """A property-specific variant: same craft knowledge, some decisions changed (palette, typography ...)."""
    data = card.model_dump()
    for k, v in changes.items():
        if isinstance(v, dict) and isinstance(data.get(k), dict):
            data[k] = {**data[k], **v}
        else:
            data[k] = v
    data.update(id=id, name=name or f"{card.name} ({id})", parents=[*card.parents, card.id])
    return StyleCard.model_validate(data)


# what each side of a blend contributes: "look" = how images are made; "world" = how the video behaves
LOOK = ("family", "palette", "recipe", "models", "consistency", "lora_notes", "characters")
WORLD = ("composition", "camera_language", "motion", "combining", "typography", "graphics", "sound", "media_strategy")


def blend(look: StyleCard, world: StyleCard, *, id: str, name: str, summary: str | None = None) -> StyleCard:
    """Take image-making from `look` and staging/motion/type/sound from `world`, e.g. editorial ink drawn
    as paper-cutout layers. The recipe merges: the look's prefix plus the world's staging words."""
    data = world.model_dump()
    for k in LOOK:
        data[k] = look.model_dump()[k]
    r = data["recipe"]
    r["style_prefix"] = f"{look.recipe.style_prefix}, staged as {world.recipe.style_prefix.split(',')[0]}"
    r["avoid"] = sorted(set(look.recipe.avoid) | set(world.recipe.avoid) - {"photorealism"} if look.family.value != "photographic"
                        else set(look.recipe.avoid) | set(world.recipe.avoid))
    data.update(id=id, name=name, summary=summary or f"{look.name} imagery staged with {world.name.lower()} staging and motion.",
                strengths=list(dict.fromkeys(look.strengths[:2] + world.strengths[:2])),
                weaknesses=list(dict.fromkeys(look.weaknesses[:2] + world.weaknesses[:2])),
                est_usd_per_video=round(max(look.est_usd_per_video, world.est_usd_per_video), 2),
                references=look.references[:2] + world.references[:2], parents=[look.id, world.id])
    return StyleCard.model_validate(data)


INVENT_PROMPT = """Invent an original visual style for a YouTube property. It must be ownable: not a copy of any
channel's house style or characters. Think like an art director: what the audience should feel, the medium's logic
(mark-making, materials, light), palette (hex), composition and camera language, how characters stay consistent,
how motion behaves, how generated imagery, real footage and graphics combine, type and captions, graphics treatment,
sound. Choose models per role from this list (endpoint, family, est_usd): {models}. Pick consistency mechanisms in
order of preference and say when a custom LoRA is worth training. Be honest about weaknesses and cost per video
(target about $5 or less).

Property: {property}
Existing cards you may learn from (not copy): {existing}"""


def invent(llm, *, property_brief: str, id: str, video_id: str | None = None) -> StyleCard:
    known = load_styles()
    models = sorted({(m.endpoint, m.family, m.est_usd) for c in known.values() for m in c.models})
    card = llm.structured(system="You are the art director of an autonomous YouTube studio.",
                          prompt=INVENT_PROMPT.format(models=models, property=property_brief,
                                                      existing=", ".join(f"{c.id}: {c.summary[:120]}" for c in known.values())),
                          schema=StyleCard, agent="art.invent", video_id=video_id)
    return card.model_copy(update={"id": id})
