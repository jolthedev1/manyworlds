"""Thumbnails from the property's packaging grammar, and a phone-size QC.

`render_thumbnail` composes a 1280x720 thumbnail from a hero still and at most a few words, in the
property's type and colours: text opposite the subject, a ground gradient behind it only as strong
as legibility needs, one highlighted word. `variants` makes the 2-3 alternatives YouTube's native
Test & Compare takes. `qc_thumbnail` judges what a viewer sees at 168 px wide: word count, text
size at that scale, contrast, the timestamp corner and clutter.

Fonts come from renderer/public/fonts (SIL OFL), the same files the video renderer loads, so the
thumbnail and the video share one typeface.
"""

from __future__ import annotations

import re
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from pydantic import BaseModel, Field

from .art.theme import _rgb, contrast  # _rgb re-exported for thumbnail_render
from .schemas.property import ThumbnailGrammar
from .schemas.qc import Issue, Severity, Stage

W, H = 1280, 720
PREVIEW_W = 168            # YouTube's smallest common thumbnail width (mobile lists, sidebars)
MIN_PREVIEW_LINE_PX = 13   # a line of type must be at least this tall at preview size to read
TIMESTAMP = (0.80, 0.82)   # bottom-right zone (x, y fractions) covered by the duration badge
BOTTOM_SAFE = 0.06         # bottom strip under progress bars / watched indicators
MAX_BYTES = 2_000_000      # YouTube's thumbnail upload limit (mobile); desktop allows more
FONTS = Path(__file__).resolve().parent.parent / "renderer" / "public" / "fonts"
FALLBACK = ["/usr/share/fonts/opentype/inter/Inter-Bold.otf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]


class ThumbMeta(BaseModel):
    path: str
    text: str
    highlight: str | None = None
    side: str
    font: str
    font_substituted: bool = False
    text_box: tuple[int, int, int, int] = Field(description="x0, y0, x1, y1 at 1280x720")
    line_px: int
    ground_under_text: str = Field(description="mean colour behind the text, after the gradient")
    text_colour: str
    stand_in: bool = False


# system names with a metric-compatible OFL twin we vendor
ALIASES = {"georgia": "gelasio"}
SERIF_FALLBACK = ["/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"]


def font_file(stack: str, weight: int = 700) -> tuple[str, bool]:
    """Vendored file for the first family in a CSS stack we have, nearest weight; else a system bold
    of the same generic kind (substituted=True). Cached per fonts-folder state."""
    stamp = FONTS.stat().st_mtime_ns if FONTS.exists() else 0
    key = (stack, weight, stamp)
    if key not in _FONT_CACHE:
        _FONT_CACHE[key] = _font_file(stack, weight)
    return _FONT_CACHE[key]


_FONT_CACHE: dict[tuple[str, int, int], tuple[str, bool]] = {}


def _font_file(stack: str, weight: int) -> tuple[str, bool]:
    fams = [f.strip().strip("'\"") for f in stack.split(",") if f.strip()]
    for fam in fams:
        slug = re.sub(r"\s+", "-", fam.lower())
        slug = ALIASES.get(slug, slug)
        files = sorted(FONTS.glob(f"{slug}-latin-*-normal.woff2"))
        if files:
            best = min(files, key=lambda p: abs(int(p.name.split("-latin-")[1].split("-")[0]) - weight))
            return str(best), False
    serif = any(f.lower() == "serif" for f in fams)
    for f in (SERIF_FALLBACK + FALLBACK) if serif else FALLBACK:
        if Path(f).exists():
            return f, True
    return "", True


def _hex(rgb) -> str:
    return "#" + "".join(f"{int(c):02X}" for c in rgb[:3])


def _cover(img: Image.Image, side: str, zoom: float) -> Image.Image:
    """Fill the frame; shift the crop so the image's centre of interest sits away from the text."""
    s = max(W / img.width, H / img.height) * zoom
    im = img.resize((int(img.width * s + 0.5), int(img.height * s + 0.5)), Image.LANCZOS)
    spare = im.width - W
    x = int(spare * (0.15 if side == "right" else 0.85)) if spare > 0 else 0
    y = max(0, (im.height - H) // 2)
    return im.crop((x, y, x + W, y + H))


def _wrap(words: list[str]) -> list[list[str]]:
    """One or two lines, split where the two lines are closest in length."""
    if len(words) <= 1:
        return [words]
    best = min(range(1, len(words)), key=lambda k: abs(len(" ".join(words[:k])) - len(" ".join(words[k:]))))
    return [words[:best], words[best:]]


def _busy(gray: np.ndarray, box: tuple[int, int, int, int]) -> float:
    x0, y0, x1, y1 = box
    r = gray[max(0, y0):y1, max(0, x0):x1]
    if r.size == 0:
        return 9.0
    edges = float((cv2.Canny(r, 60, 140) > 0).mean())
    return edges * 4 + float(r.std()) / 255


def _anchors(bw: int, bh: int, side: str | None) -> list[tuple[str, tuple[int, int, int, int]]]:
    m = int(W * 0.05)
    out = []
    for sd in ([side] if side else ["left", "right"]):
        x0 = m if sd == "left" else W - m - bw
        for yf in (0.06, 0.22, 0.40):
            y0 = int(H * yf)
            box = (x0, y0, x0 + bw, y0 + bh)
            if box[3] > H * 0.94 or (box[2] > W * TIMESTAMP[0] and box[3] > H * TIMESTAMP[1]):
                continue
            out.append((sd, box))
    return out


def render_thumbnail(image: Path | None, text: str, grammar: ThumbnailGrammar, out: Path, *,
                     highlight: str | None = None, side: str | None = None, zoom: float = 1.0,
                     min_contrast: float = 4.5) -> ThumbMeta:
    """`side=None` lets the image decide: text goes to the calmest region (sky, wall, shadow)."""
    ground = _rgb(grammar.ground)
    if image is not None and Path(image).exists():
        base = _cover(Image.open(image).convert("RGB"), side or grammar.text_side, zoom)
        stand_in = False
    else:
        base = Image.new("RGB", (W, H), ground)
        stand_in = True
    words = text.split()
    lines = _wrap(words)
    font_path, substituted = font_file(grammar.font, 800)
    draw = ImageDraw.Draw(base)
    max_w, max_h = int(W * 0.56), int(H * 0.56)
    size = 260
    while size > 24:
        f = ImageFont.truetype(font_path, size) if font_path else ImageFont.load_default()
        widths = [draw.textlength(" ".join(l), font=f) for l in lines]
        line_h = int(size * 1.0)
        if max(widths) <= max_w and line_h * len(lines) <= max_h:
            break
        size -= 6
    bw, bh = int(max(widths)), line_h * len(lines) + int(size * 0.2)
    gray = cv2.cvtColor(np.asarray(base), cv2.COLOR_RGB2GRAY)
    side_used, box = min(_anchors(bw, bh, side), key=lambda t: _busy(gray, t[1]))
    # a soft ground shadow behind the block, only as dark as the contrast target needs
    arr = np.asarray(base).astype(np.float32)
    mask = np.zeros((H, W), np.float32)
    pad = int(size * 0.45)
    cv2.rectangle(mask, (box[0] - pad, box[1] - pad), (box[2] + pad, box[3] + pad), 1.0, -1)
    mask = cv2.GaussianBlur(mask, (0, 0), sigmaX=size * 0.45)
    g = np.array(ground, np.float32)[None, None, :]
    x0, y0, x1, y1 = box
    for strength in (0.0, 0.25, 0.4, 0.55, 0.7, 0.85):
        mixed = arr * (1 - mask[..., None] * strength) + g * (mask[..., None] * strength)
        under = mixed[y0:y1, x0:x1].reshape(-1, 3).mean(axis=0)
        if contrast(grammar.text_colour, _hex(under)) >= min_contrast:
            break
    canvas = Image.fromarray(mixed.clip(0, 255).astype(np.uint8))
    draw = ImageDraw.Draw(canvas)
    hl = (highlight or "").lower().strip(".,!?")
    stroke = max(2, size // 18)
    y = y0
    for line, lw in zip(lines, widths, strict=True):
        x = x0 if side_used == "left" else x1 - lw
        for k, w in enumerate(line):
            colour = grammar.highlight_colour if hl and w.lower().strip(".,!?") == hl else grammar.text_colour
            draw.text((x, y), w, font=f, fill=_rgb(colour), stroke_width=stroke, stroke_fill=ground)
            x += draw.textlength(w + (" " if k < len(line) - 1 else ""), font=f)
        y += line_h
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out, quality=92)
    return ThumbMeta(path=str(out), text=text, highlight=highlight, side=side_used, font=Path(font_path).name,
                     font_substituted=substituted, text_box=box, line_px=line_h, ground_under_text=_hex(under),
                     text_colour=grammar.text_colour, stand_in=stand_in)


def variants(image: Path | None, text: str, grammar: ThumbnailGrammar, outdir: Path, *,
             alt_texts: list[str] | None = None) -> list[ThumbMeta]:
    """Three meaningfully different options for Test & Compare: the grammar's default, the mirror
    composition with a tighter crop, and an alternative wording (or the other highlight)."""
    words = [w for w in text.split() if len(w) > 2] or text.split()
    hl_a = max(words, key=len)
    hl_b = words[-1] if words[-1] != hl_a else words[0]
    texts = alt_texts or []
    a = render_thumbnail(image, text, grammar, outdir / "thumb_a.jpg", highlight=hl_a)
    other = "right" if a.side == "left" else "left"
    return [a, render_thumbnail(image, text, grammar, outdir / "thumb_b.jpg", highlight=hl_b, side=other, zoom=1.15),
            render_thumbnail(image, texts[0] if texts else text, grammar, outdir / "thumb_c.jpg",
                             highlight=(max(texts[0].split(), key=len) if texts else hl_b), zoom=1.05)]


def _issue(check: str, sev: Severity, msg: str, repair: str) -> Issue:
    return Issue(check=check, severity=sev, message=msg, send_back_to=Stage.assets, repair=repair)


def qc_thumbnail(meta: ThumbMeta, grammar: ThumbnailGrammar) -> list[Issue]:
    issues: list[Issue] = []
    n = len(meta.text.split())
    if n > grammar.max_words + 1:
        issues.append(_issue("thumb.words", Severity.major, f"{n} words; the property allows {grammar.max_words}",
                             "cut to the one idea the title doesn't already say"))
    elif n > grammar.max_words:
        issues.append(_issue("thumb.words", Severity.minor, f"{n} words (grammar: {grammar.max_words})", "cut a word"))
    preview = meta.line_px * PREVIEW_W / W
    if preview < MIN_PREVIEW_LINE_PX:
        issues.append(_issue("thumb.legibility", Severity.major,
                             f"type is {preview:.1f}px tall at {PREVIEW_W}px wide (need {MIN_PREVIEW_LINE_PX})",
                             "fewer words so the type can grow"))
    c = contrast(meta.text_colour, meta.ground_under_text)
    if c < 3.0:
        issues.append(_issue("thumb.contrast", Severity.major, f"text contrast {c:.1f}:1 over the image",
                             "move text to the calmer side or strengthen the ground gradient"))
    x0, y0, x1, y1 = meta.text_box
    if x1 > W * TIMESTAMP[0] and y1 > H * TIMESTAMP[1]:
        issues.append(_issue("thumb.timestamp", Severity.major, "text runs under the duration badge (bottom right)",
                             "raise the text block or move it left"))
    if y1 > H * (1 - BOTTOM_SAFE):
        issues.append(_issue("thumb.bottom_edge", Severity.minor, "text touches the bottom 6% (player chrome, progress bar)",
                             "raise the text block"))
    try:
        size = Path(meta.path).stat().st_size
    except OSError:
        size = 0
    if size > MAX_BYTES:
        issues.append(_issue("thumb.filesize", Severity.major, f"{size / 1e6:.1f} MB; YouTube's limit is 2 MB",
                             "re-export as JPEG at lower quality"))
    img = cv2.imread(meta.path, cv2.IMREAD_GRAYSCALE)
    if img is not None:
        small = cv2.resize(img, (PREVIEW_W * 2, int(PREVIEW_W * 2 * H / W)), interpolation=cv2.INTER_AREA)
        edges = float((cv2.Canny(small, 80, 160) > 0).mean())
        if edges > 0.16:
            issues.append(_issue("thumb.clutter", Severity.minor, f"busy at phone size (edge density {edges:.2f})",
                                 "a tighter crop on one subject, or a simpler hero image"))
    if meta.font_substituted:
        issues.append(_issue("thumb.font", Severity.minor, f"property font '{grammar.font}' not vendored; used {meta.font}",
                             "add the OFL font to renderer/public/fonts"))
    if meta.stand_in:
        issues.append(_issue("thumb.stand_in", Severity.blocker, "no hero image: layout stand-in only",
                             "generate the hero still from the thumbnail concept"))
    return issues
