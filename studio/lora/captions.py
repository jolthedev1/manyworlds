"""Captions for LoRA training.

The rule that makes adapters controllable: caption what should stay *promptable*, leave out what
the adapter should *absorb*.
- style: describe the content (subject, action, setting, composition, light) and the trigger; never
  the style itself (no "ink", "watercolour", palette words), so the look binds to the trigger.
- character: the trigger names the character; describe pose, expression, clothing changes, setting
  and framing, never fixed identity traits (face shape, signature colours), which the adapter learns.
- motif: the trigger names the object; describe its context.

Captions come from tags (free) or a vision model (when credentials exist), then a scrubber removes
style words that slipped in.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

from ..schemas.lora import AdapterKind, Dataset, DatasetItem
from ..schemas.style import StyleCard

GENERIC_STYLE_WORDS = {
    "illustration", "illustrated", "drawing", "drawn", "painting", "painted", "watercolor", "watercolour", "ink",
    "inked", "sketch", "sketchy", "linework", "line art", "cartoon", "anime", "vector", "flat", "cel-shaded", "3d",
    "render", "rendered", "isometric", "clay", "paper cutout", "collage", "texture", "textured", "grain", "grainy",
    "halftone", "stylized", "stylised", "style", "palette", "pastel", "muted", "vibrant", "cinematic", "artwork",
    "digital art", "hand-drawn", "brush", "brushstrokes", "gouache", "lithograph", "woodcut", "engraving",
}


def style_words(card: StyleCard | None) -> set[str]:
    words = set(GENERIC_STYLE_WORDS)
    if card:
        r = card.recipe
        for text in (r.style_prefix, r.palette_words, r.texture, r.light):
            for chunk in re.split(r"[,;]", text or ""):
                chunk = chunk.strip().lower()
                if 2 < len(chunk) <= 30:
                    words.add(chunk)
        words |= {k.replace("_", " ") for k in card.palette}
    return words


def scrub(caption: str, banned: set[str]) -> str:
    out = caption
    for w in sorted(banned, key=len, reverse=True):
        out = re.sub(rf"(?i)(?<![\w-]){re.escape(w)}(?![\w-])", "", out)
    out = re.sub(r"\s+,", ",", re.sub(r"\s{2,}", " ", out))
    out = re.sub(r"(,\s*){2,}", ", ", out).strip(" ,.")
    out = re.sub(r"\b(in|with|a|an|the|of)\s*,", ",", out)
    out = re.sub(r"\s+(in|with|of)\s*$", "", out)
    return out.strip(" ,.")


def caption_from_tags(item: DatasetItem, ds: Dataset) -> str:
    t = item.tags
    parts = [t.get("subject"), t.get("action"), t.get("setting") and f"in {t['setting']}", t.get("composition"),
             t.get("light") and f"{t['light']} light", t.get("expression"), t.get("outfit")]
    body = ", ".join(p for p in parts if p)
    if ds.kind == AdapterKind.character:
        return f"{ds.trigger}, {body}" if body else ds.trigger
    if ds.kind == AdapterKind.motif:
        return f"{ds.trigger}, {body}" if body else ds.trigger
    return f"{body}, {ds.trigger}" if body else ds.trigger


class _Caption(BaseModel):
    caption: str = Field(description="one line, content only")


CAPTION_SYSTEM = {
    AdapterKind.style: ("Caption a training image for a STYLE adapter. Describe only the content: subject, what it is "
                        "doing, setting, framing/composition, time of day/light direction. Never describe the "
                        "artistic style, medium, technique, palette or texture. One line, under 40 words."),
    AdapterKind.character: ("Caption a training image for a CHARACTER adapter. Call the character '{trigger}'. Describe "
                            "pose, expression, action, any clothing that differs from usual, setting and framing. Never "
                            "describe their fixed identity (face, body shape, signature colours). One line, under 40 words."),
    AdapterKind.motif: ("Caption a training image for an OBJECT adapter. Call the object '{trigger}'. Describe where it is, "
                        "what surrounds it, angle and framing. Never describe the object's own fixed design. One line."),
    AdapterKind.video: "Caption a training clip's first frame: content, motion, framing. Never the style. One line.",
}


def caption_dataset(ds: Dataset, card: StyleCard | None = None, *, llm=None, overwrite: bool = False) -> Dataset:
    """Fill captions for every trainable item: vision LLM when given, else from tags; always scrubbed."""
    banned = style_words(card) if ds.kind in (AdapterKind.style, AdapterKind.video) else set()
    for item in ds.items:
        if not item.trainable or (item.caption and not overwrite):
            if item.caption and banned:
                item.caption = _with_trigger(scrub(_drop_trigger(item.caption, ds), banned), ds)
            continue
        if llm is not None:
            res = llm.structured(agent="lora.caption", schema=_Caption, images=[item.path], effort="low",
                                 system=CAPTION_SYSTEM[ds.kind].format(trigger=ds.trigger),
                                 prompt=f"Tags known for this image: {item.tags}")
            cap = res.caption
        else:
            cap = caption_from_tags(item, ds)
        item.caption = _with_trigger(scrub(_drop_trigger(cap, ds), banned) if banned else cap, ds)
    return ds


def _with_trigger(cap: str, ds: Dataset) -> str:
    if ds.trigger.lower() in cap.lower():
        return cap
    return f"{ds.trigger}, {cap}" if ds.kind != AdapterKind.style else f"{cap}, {ds.trigger}"


def _drop_trigger(cap: str, ds: Dataset) -> str:
    return re.sub(rf"(?i)\s*,?\s*{re.escape(ds.trigger)}\s*,?", ", ", cap).strip(" ,")
