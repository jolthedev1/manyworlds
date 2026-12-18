"""v1.9 channel brand outside the renderer: the thumbnail grammar a brand implies, and the paper-strip
thumbnail treatment (the same paper, ink and red pen as the video's graphics, so a thumbnail in a feed is
recognisably this channel before the title is read).

The video side lives in the renderer (renderer/src/kit/Brand.tsx, PaperPage and the pen marks in
common.tsx); `studio.brand_board` renders both sides on one sheet for review.
"""

from __future__ import annotations

import math
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .packaging import H, W, ThumbMeta, _cover, _hex, _rgb, _wrap, font_file
from .schemas.channel import ChannelBible
from .schemas.property import ThumbnailGrammar

BRAND_RULES = [
    "one subject, one idea: readable at phone size (168 px wide)",
    "words sit on the channel's paper strip, opposite the subject, never in the bottom-right corner (timestamp)",
    "the key word or number is circled in pen; nothing else is coloured",
    "the channel mark sits top-left on every thumbnail",
    "the title and the thumbnail say different things; together they make the promise",
]


def thumbnail_grammar(bible: ChannelBible) -> ThumbnailGrammar | None:
    """The grammar a paper brand implies (None without one: the property's own grammar applies)."""
    b = bible.brand
    if b is None or b.card != "paper":
        return None
    return ThumbnailGrammar(max_words=3, text_side="left", text_colour=b.paper.ink, highlight_colour=b.pen,
                            ground=b.paper.paper, font=bible.typography.heading,
                            rules=BRAND_RULES + list(b.thumbnail_rules), treatment=b.thumbnail,
                            paper=b.paper.paper, ink=b.paper.ink, pen=b.pen, mark=b.name if b.bug else None)


def _pen_ellipse(draw: ImageDraw.ImageDraw, box: tuple[float, float, float, float], colour, width: int, seed: int):
    """A hand-drawn ellipse (about 1.15 turns, slight wobble), like the renderer's PenCircle."""
    rnd = random.Random(seed)
    x0, y0, x1, y1 = box
    cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
    start = -2.2 + rnd.uniform(-0.2, 0.2)
    pts = []
    n = 90
    for i in range(n + 1):
        t = start + i / n * 1.15 * 2 * math.pi
        r = 1 + rnd.uniform(-0.025, 0.025) + i / n * 0.06
        pts.append((cx + math.cos(t) * rx * r, cy + math.sin(t) * ry * r))
    draw.line(pts, fill=colour, width=width, joint="curve")


def mark(img: Image.Image, name: str, ink, pen, *, paper=(238, 232, 220)) -> None:
    """Corner mark on an RGBA image: a small paper tab with the tick box and the channel name (top-left).
    Always on its own paper, so it reads the same on any picture."""
    d = ImageDraw.Draw(img)
    fpath, _ = font_file("'Libre Franklin', Inter, Arial, sans-serif", 800)
    f = ImageFont.truetype(fpath, 28) if fpath else ImageFont.load_default()
    label = " ".join(name.upper())
    x, y, s = 30, 26, 30
    tw = d.textlength(label, font=f)
    tab = [x - 12, y - 10, x + s + 14 + tw + 16, y + s + 10]
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rectangle([tab[0] + 3, tab[1] + 5, tab[2] + 3, tab[3] + 5], fill=(0, 0, 0, 110))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(6)))
    d = ImageDraw.Draw(img)
    d.rectangle(tab, fill=tuple(paper) + (255,))
    d.rectangle([x, y, x + s, y + s], outline=ink, width=4)
    d.line([(x + 7, y + 16), (x + 13, y + 23), (x + 26, y + 4)], fill=pen, width=6, joint="curve")
    d.text((x + s + 14, y + 1), label, font=f, fill=ink)


def paper_strip(image: Path | None, text: str, grammar: ThumbnailGrammar, out: Path, *, highlight: str | None = None,
                side: str | None = None, seed: int = 3) -> ThumbMeta:
    """The picture full-bleed; on the text side a torn paper strip with the words in ink, the key word circled in
    pen; the channel mark top-left. Returns the same ThumbMeta as the plain overlay so QC applies unchanged."""
    paper, ink, pen = _rgb(grammar.paper or "#EEE8DC"), _rgb(grammar.ink or "#17191E"), _rgb(grammar.pen or "#D8452B")
    side = side or grammar.text_side
    if image is not None and Path(image).exists():
        base = _cover(Image.open(image).convert("RGB"), side, 1.0)
        stand_in = False
    else:
        base = Image.new("RGB", (W, H), _rgb(grammar.ground))
        stand_in = True
    words = text.split()
    lines = _wrap(words) if len(words) > 1 else [words]
    hl = (highlight or "").lower().strip(".,!?")

    def hl_in(ln: list[str]) -> bool:  # a circled word not last on its line gets extra room after it
        return any(w.lower().strip(".,!?") == hl for w in ln[:-1])
    fpath, substituted = font_file(grammar.font, 800)
    probe = ImageDraw.Draw(base)
    max_w, max_h = int(W * 0.44), int(H * 0.46)
    size = 240
    while size > 30:
        f = ImageFont.truetype(fpath, size) if fpath else ImageFont.load_default()
        widths = [probe.textlength(" ".join(ln), font=f) + (probe.textlength(" ", font=f) * 0.9 if hl_in(ln) else 0)
                  for ln in lines]
        line_h = int(size * 1.02)
        if max(widths) <= max_w and line_h * len(lines) <= max_h:
            break
        size -= 6
    pad_x, pad_y = int(size * 0.42), int(size * 0.30)
    sw, sh = int(max(widths)) + 2 * pad_x + int(size * 0.25), line_h * len(lines) + 2 * pad_y
    # the strip on its own layer: torn right/left edge, pen margin, ink words, pen circle
    layer = Image.new("RGBA", (sw + 80, sh + 80), (0, 0, 0, 0))
    ox, oy = 40, 40
    rnd = random.Random(seed)
    torn_side = "right" if side == "left" else "left"
    edge = []
    for k in range(13):
        yy = oy + sh * k / 12
        jag = rnd.uniform(0, size * 0.10)
        edge.append(((ox + sw - jag) if torn_side == "right" else (ox + jag), yy))
    poly = ([(ox, oy)] + edge + [(ox, oy + sh)]) if torn_side == "right" else ([(ox + sw, oy)] + edge + [(ox + sw, oy + sh)])
    shadow = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).polygon([(x + 8, y + 14) for x, y in poly], fill=(0, 0, 0, 150))
    layer.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(14)))
    d = ImageDraw.Draw(layer)
    d.polygon(poly, fill=paper + (255,))
    # paper fibre: very light noise on the strip only
    noise = (np.random.default_rng(seed).normal(0, 5, (layer.size[1], layer.size[0], 1))).astype(np.float32)
    arr = np.asarray(layer).astype(np.float32)
    inside = arr[..., 3:4] > 200
    arr[..., :3] = np.where(inside, np.clip(arr[..., :3] + noise, 0, 255), arr[..., :3])
    layer = Image.fromarray(arr.astype(np.uint8), "RGBA")
    d = ImageDraw.Draw(layer)
    mx = ox + int(size * 0.16) if torn_side == "right" else ox + sw - int(size * 0.16)
    d.line([(mx, oy), (mx, oy + sh)], fill=pen + (200,), width=max(3, size // 40))
    y = oy + pad_y - int(size * 0.06)
    circled = None
    circled_word = None
    for ln, lw in zip(lines, widths, strict=True):
        x = ox + pad_x + int(size * 0.18) if torn_side == "right" else ox + sw - pad_x - lw - int(size * 0.18)
        for k, w in enumerate(ln):
            d.text((x, y), w, font=f, fill=ink + (255,))
            ww = d.textlength(w, font=f)
            if hl and w.lower().strip(".,!?") == hl and circled is None:
                bb = d.textbbox((x, y), w, font=f)
                circled = (bb[0] - size * 0.18, bb[1] - size * 0.22, bb[2] + size * 0.18, bb[3] + size * 0.20)
                circled_word = (id(ln), k)
            gap = d.textlength(" ", font=f) * (1.9 if circled is not None and circled_word == (id(ln), k) else 1)
            x += ww + (gap if k < len(ln) - 1 else 0)
        y += line_h
    if circled:
        _pen_ellipse(d, circled, pen + (240,), max(6, size // 16), seed)
    layer = layer.rotate(1.6 if side == "left" else -1.6, resample=Image.BICUBIC, expand=True)
    canvas = base.convert("RGBA")
    px = int(W * 0.035) - 40 if side == "left" else W - layer.size[0] - int(W * 0.035) + 40
    py = int((H - layer.size[1]) * 0.55)
    canvas.alpha_composite(layer, (max(-40, px), max(0, py)))
    box = (max(0, px + 40), max(0, py + 40), min(W, px + 40 + sw), min(H, py + 40 + sh))
    if grammar.mark:
        mark(canvas, grammar.mark, ink, pen, paper=paper)
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(out, quality=92)
    return ThumbMeta(path=str(out), text=text, highlight=highlight, side=side, font=Path(fpath).name if fpath else "default",
                     font_substituted=substituted, text_box=box, line_px=line_h, ground_under_text=_hex(paper),
                     text_colour=_hex(ink), stand_in=stand_in)


def ledger_plate(image: Path | None, text: str, grammar: ThumbnailGrammar, out: Path, *, highlight: str | None = None,
                 side: str | None = None, seed: int = 3) -> ThumbMeta:
    """v2.1 "Engraved Ledger" thumbnail: rag paper; the finished archival or engraved plate bleeding off the
    far edge at full height (local contrast lifted so it still reads at 168 px); two to four words stacked
    large in heavy serif on the paper, the key word in the pen colour; the channel mark top-left.
    One picture, one idea, one accent: the paper itself is the brand."""
    import cv2

    from .art.finish import _paper_texture

    paper, ink, pen = _rgb(grammar.paper or "#EEE8DC"), _rgb(grammar.ink or "#17191E"), _rgb(grammar.pen or "#D8452B")
    side = side or grammar.text_side
    tex = _paper_texture(H, W, seed)[..., None]
    ground = np.clip(np.array(paper, np.float32) * (0.93 + 0.07 * tex), 0, 255)
    canvas = ground.copy()
    # the text column is as wide as the words need at a phone-legible size (within 40-58% of the frame)
    words = text.split()
    lines = [[w] for w in words] if len(words) <= 3 else _wrap(words)
    fpath, substituted = font_file(grammar.font, 900)
    probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    want = ImageFont.truetype(fpath, 210) if fpath else ImageFont.load_default()
    need = max(probe.textlength(" ".join(ln), font=want) for ln in lines) + 120
    plate_x = int(min(W * 0.58, max(W * 0.40, need)))
    stand_in = True
    if image is not None and Path(image).exists():
        pic = np.asarray(Image.open(image).convert("RGB"))
        pw = W - plate_x
        s = max(pw / pic.shape[1], H / pic.shape[0]) * 1.18  # punch in: fewer, larger marks at phone size
        pic = cv2.resize(pic, (int(pic.shape[1] * s + 0.5), int(pic.shape[0] * s + 0.5)), interpolation=cv2.INTER_AREA)
        y0 = max(0, int((pic.shape[0] - H) * 0.55))
        x0 = max(0, (pic.shape[1] - pw) // 2)
        pic = pic[y0:y0 + H, x0:x0 + pw]
        lab = cv2.cvtColor(pic, cv2.COLOR_RGB2LAB)
        lab[..., 0] = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(4, 4)).apply(lab[..., 0])
        pic = cv2.cvtColor(lab, cv2.COLOR_LAB2RGB).astype(np.float32)
        region = canvas[:, plate_x:] if side == "left" else canvas[:, :W - plate_x]
        region[:] = region * (pic / 255.0)  # multiply: ink sits in the paper
        stand_in = False
    img = Image.fromarray(canvas.astype(np.uint8)).convert("RGBA")
    d = ImageDraw.Draw(img)
    edge = plate_x if side == "left" else W - plate_x
    d.line([(edge, 0), (edge, H)], fill=ink + (255,), width=4)
    d.line([(edge + (10 if side == "left" else -10), 0), (edge + (10 if side == "left" else -10), H)], fill=pen + (255,), width=3)
    hl = (highlight or "").lower().strip(".,!?")
    max_w, max_h = plate_x - 110, int(H * 0.70)
    size = 300
    while size > 30:
        f = ImageFont.truetype(fpath, size) if fpath else ImageFont.load_default()
        widths = [d.textlength(" ".join(ln), font=f) for ln in lines]
        line_h = int(size * 0.98)
        if max(widths) <= max_w and line_h * len(lines) <= max_h:
            break
        size -= 6
    block_h = line_h * len(lines)
    x0 = 62 if side == "left" else W - plate_x + 52
    y = int((H - block_h) * 0.58)
    top = y
    for ln in lines:
        x = x0
        for k, w in enumerate(ln):
            colour = pen if hl and w.lower().strip(".,!?") == hl else ink
            d.text((x, y - int(size * 0.12)), w, font=f, fill=colour + (255,))
            x += d.textlength(w + " ", font=f)
        y += line_h
    box = (x0, top, x0 + int(max(widths)), top + block_h)
    if grammar.mark:
        mark(img, grammar.mark, ink, pen, paper=paper)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out, quality=92)
    return ThumbMeta(path=str(out), text=text, highlight=highlight, side=side, font=Path(fpath).name if fpath else "default",
                     font_substituted=substituted, text_box=box, line_px=line_h, ground_under_text=_hex(paper),
                     text_colour=_hex(ink), stand_in=stand_in)
