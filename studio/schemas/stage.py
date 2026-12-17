"""v2.5 Stage: the house scene grammar's style tokens (mirrors renderer/src/kit/stage/tokens.ts).

ONE designed stage (dark ink-navy textured backdrop), ONE accent and ONE secondary, THREE type roles
(heavy display sans for numbers and titles, italic serif for sub-lines, small tracked caps for labels), a
chapter tag top-left and a tiny channel bug bottom-right. Every picture, number and quote is placed as an
object inside it. Rules for what goes where: docs/STAGE.md.

`StageStyle` lives on the channel brand (`Brand.stage`); `RenderStage` is what a render plan carries (the
style plus the episode's chapters). Both are optional: a plan without `stage` renders exactly as before.
"""

from __future__ import annotations

import colorsys
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")

# House defaults: ink navy from the house treatment's shadow tint family, the ep01 / treatment accent
# (burnt orange; deliberately not a red), and the brand paper as the secondary.
STAGE_BASE = "#0E1520"
STAGE_ACCENT = "#D9822B"
STAGE_SECONDARY = "#EDE3CF"
STAGE_FONTS = {
    "display": "'Archivo Black', 'Arial Black', 'Helvetica Neue', sans-serif",
    "condensed": "'Oswald', 'Archivo Narrow', 'Arial Narrow', sans-serif",
    "serif": "'Playfair Display', Georgia, 'Times New Roman', serif",
    "label": "'DM Sans', 'Helvetica Neue', Arial, sans-serif",
}


def _lum(h: str) -> float:
    ch = [int(h[1 + i * 2:3 + i * 2], 16) / 255 for i in range(3)]
    ch = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in ch]
    return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]


def contrast(a: str, b: str) -> float:
    """WCAG contrast ratio of two #RRGGBB colours."""
    x, y = sorted((_lum(a), _lum(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def deep_accent(accent: str, cream: str = STAGE_SECONDARY) -> str:
    """The accent's deep shade (same hue, a touch redder, saturation >= 0.82), stepped darker until cream type
    on it reaches 4.5:1: the full-bleed hero field and the highlighter. Mirrors `deepen` in tokens.ts."""
    r, g, b = (int(accent[1 + i * 2:3 + i * 2], 16) / 255 for i in range(3))
    h, l0, s = colorsys.rgb_to_hls(r, g, b)
    h = (h - 0.012) % 1.0
    out, l_ = accent, l0
    while contrast(cream, out) < 4.5 and l_ > 0.2:
        l_ -= 0.01
        rr, gg, bb = colorsys.hls_to_rgb(h, l_, max(s, 0.82))
        out = "#" + "".join(f"{round(c * 255):02x}" for c in (rr, gg, bb))
    return out


class StageStyle(BaseModel):
    """The Stage's look: one base, one accent, one secondary. Fonts are fixed house roles (STAGE_FONTS)."""

    model_config = ConfigDict(extra="forbid")

    base: str = Field(STAGE_BASE, description="the stage colour (dark ink navy)")
    accent: str = Field(STAGE_ACCENT, description="the ONE accent: hero-number field, highlights, chapter numbers")
    secondary: str = Field(STAGE_SECONDARY, description="the ONE secondary: type, frames, mats, paper pills")
    muted: str | None = Field(None, description="label grey; default: base mixed 55% toward secondary")
    texture: Literal["ledger", "plain"] = Field("ledger", description="ledger: faint ruled lines (the house motif)")
    grain: float = Field(0.07, ge=0, le=0.3, description="the stage's own grain when the plan has no texture layer")
    drift: bool = Field(True, description="slow parallax drift of the backdrop layers and dust")
    bug: str | None = Field(None, description="channel bug text bottom-right; None = the brand name")
    show_bug: bool = True
    chapter_tag: Literal["stage", "always", "off"] = Field(
        "stage", description="stage: the chapter tag shows on stage scenes only; always: over footage too")
    charts: bool = Field(True, description="full-screen kit graphics (charts, title cards) sit on the stage too")

    @field_validator("base", "accent", "secondary", "muted")
    @classmethod
    def _hex(cls, v: str | None) -> str | None:
        if v is not None and not HEX.match(v):
            raise ValueError(f"{v!r} is not a #RRGGBB colour")
        return v

    @model_validator(mode="after")
    def _legible(self) -> "StageStyle":
        if _lum(self.base) > 0.06:
            raise ValueError(f"the stage must be dark (base {self.base} is too light)")
        if contrast(self.secondary, self.base) < 7:
            raise ValueError("secondary type on the stage must reach 7:1")
        if contrast(self.accent, self.base) < 4.5:
            raise ValueError("the accent must read on the stage (4.5:1)")
        if self.accent.lower() == self.secondary.lower():
            raise ValueError("one accent and one secondary: they must differ")
        return self

    @property
    def accent_deep(self) -> str:
        return deep_accent(self.accent, self.secondary)


class StageChapter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_frame: int = Field(ge=0)
    label: str = Field(min_length=1, max_length=32, description="short chapter name, e.g. 'The buyout'")
    number: int | str | None = Field(None, description="shown in the accent box, zero-padded")


class RenderStage(StageStyle):
    """What a render plan carries: the style plus this episode's chapters (plan frames)."""

    chapters: list[StageChapter] = Field(default_factory=list, max_length=24)

    @model_validator(mode="after")
    def _ordered(self) -> "RenderStage":
        starts = [c.start_frame for c in self.chapters]
        if starts != sorted(starts) or len(set(starts)) != len(starts):
            raise ValueError("stage chapters must be in order with distinct start frames")
        return self

    @classmethod
    def from_style(cls, style: StageStyle, chapters: list[StageChapter] | None = None) -> "RenderStage":
        return cls(**style.model_dump(), chapters=chapters or [])


__all__ = ["StageStyle", "StageChapter", "RenderStage", "deep_accent", "contrast", "STAGE_BASE", "STAGE_ACCENT",
           "STAGE_SECONDARY", "STAGE_FONTS"]
