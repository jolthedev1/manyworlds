"""The property's look, resolved for the renderer (v1.3).

The channel bible is the property's identity and wins wherever it says something of its own; the
style card fills what the bible leaves at the house defaults (a new property picking a style gets
that style's palette and type) and always supplies the graphics treatment: line weight, corner
radius, how graphics build.
"""

from __future__ import annotations

from ..schemas.channel import ChannelBible, Palette, Typography
from ..schemas.render_plan import RenderGraphics
from ..schemas.style import StyleCard

HEX = "#"


def _is_hex(v: str) -> bool:
    return isinstance(v, str) and v.startswith(HEX) and len(v) in (4, 7, 9)


def _rgb(h: str) -> tuple[int, int, int]:
    """'#RGB', '#RRGGBB' or '#RRGGBBAA' (alpha ignored) -> (r, g, b) 0-255."""
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _lum(h: str) -> float:
    r, g, b = (c / 255 for c in _rgb(h))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4  # noqa: E731
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contrast(a: str, b: str) -> float:
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def theme_for(bible: ChannelBible, card: StyleCard | None) -> tuple[Palette, Typography, RenderGraphics]:
    if card is None:
        return bible.palette, bible.typography, RenderGraphics()
    g = card.graphics
    palette = bible.palette
    if bible.palette == Palette():
        from_card = {k: getattr(g, k) for k in ("accent", "accent_2", "negative", "text", "muted", "surface")
                     if _is_hex(getattr(g, k))}
        # the ground is the card colour that reads best under the card's text colour
        grounds = [v for v in card.palette.values() if _is_hex(v)]
        if grounds and _is_hex(g.text):
            from_card["background"] = max(grounds, key=lambda v: contrast(v, g.text))
        palette = Palette(**{**bible.palette.model_dump(), **from_card})
    typography = bible.typography
    if bible.typography == Typography():
        typography = Typography(heading=card.typography.heading, body=card.typography.body,
                                numeric=card.typography.numeric)
    return palette, typography, RenderGraphics(line_weight=g.line_weight, corner_radius=g.corner_radius, motion=g.motion)
