"""Framing a still that isn't 16:9.

Archive photos of people, documents and many news pictures are portrait or square. A cover-crop to 16:9
cuts off heads and headlines, which is why these photos used to be rejected outright. Explainer channels
show them whole instead: the photo fitted to the frame, with a soft shadow, over a blurred and darkened
copy of itself. The result is an ordinary 1920x1080 plate, so camera moves and the rest of the render
treat it like any other still.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageFilter

W, H = 1920, 1080
FRAME_BELOW_ASPECT = 1.3  # wider than this (4:3 is 1.33) is cover-cropped as usual; narrower is framed
PHOTO_HEIGHT = 0.86  # share of the frame's height the photo fills


def needs_framing(width: int | None, height: int | None) -> bool:
    return bool(width and height and width / height < FRAME_BELOW_ASPECT)


def frame_still(src: Path, dest: Path) -> Path:
    """A 16:9 plate: the whole photo, centred, over a blurred, darkened copy of itself."""
    with Image.open(src) as im:
        photo = im.convert("RGB")
    r = max(W / photo.width, H / photo.height)
    bg = photo.resize((int(photo.width * r) + 1, int(photo.height * r) + 1))
    x, y = (bg.width - W) // 2, (bg.height - H) // 2
    bg = bg.crop((x, y, x + W, y + H)).filter(ImageFilter.GaussianBlur(28))
    bg = Image.blend(bg, Image.new("RGB", (W, H), (0, 0, 0)), 0.55)
    s = min(H * PHOTO_HEIGHT / photo.height, W * 0.9 / photo.width)
    fg = photo.resize((max(1, int(photo.width * s)), max(1, int(photo.height * s))), Image.LANCZOS)
    px, py = (W - fg.width) // 2, (H - fg.height) // 2
    shadow = Image.new("L", (W, H), 0)
    shadow.paste(150, (px + 6, py + 10, px + fg.width + 6, py + fg.height + 10))
    shadow = shadow.filter(ImageFilter.GaussianBlur(18))
    bg.paste(Image.new("RGB", (W, H), (0, 0, 0)), (0, 0), shadow)
    bg.paste(fg, (px, py))
    dest.parent.mkdir(parents=True, exist_ok=True)
    bg.save(dest, quality=92)
    return dest


# ---------------------------------------------------------------- mounted print (v2.2)
# A real photo whose licence doesn't let us alter it (CC BY-SA, editorial) can't go through the house
# finish, so next to finished plates it looks like a different video. Instead it is shown as an object in
# the house style: the whole photo, unaltered apart from scaling, as a print with a white border, laid on
# the property's paper ground with a soft contact shadow and an optional typed caption below it. The ground
# carries the style; the photo stays exactly what the photographer made. That is MagnatesMedia's "archive
# photo on a desk" grammar, kept straight (no rotation, which would resample and could read as altered).

MOUNT_PHOTO_HEIGHT = 0.70  # share of the frame's height the photo itself fills
MOUNT_PORTRAIT_HEIGHT = 0.84  # a single portrait print (poster, document) fills more of the height
MOUNT_BORDER = 0.018       # white print border, share of frame height


def _hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _ground(colour: str, seed: int) -> Image.Image:
    import numpy as np
    rng = np.random.default_rng(seed)
    base = np.array(_hex_rgb(colour), np.float32)
    cloud = Image.fromarray((rng.random((H // 24, W // 24)) * 255).astype("uint8")).resize((W, H), Image.BICUBIC)
    cloud = np.asarray(cloud.filter(ImageFilter.GaussianBlur(30)), np.float32) / 255.0 - 0.5
    fibre = rng.normal(0, 1, (H, W)).astype(np.float32)
    tone = 1.0 + 0.05 * cloud + 0.012 * fibre
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    vig = 1.0 - 0.06 * (((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
    return Image.fromarray(np.clip(base[None, None, :] * (tone * vig)[..., None], 0, 255).astype("uint8"))


def mount_print(src: Path, dest: Path, *, ground: str = "#EFE6D2", ink: str = "#1B1A17",
                caption: str | None = None, seed: int = 7) -> Path:
    """A 1920x1080 plate: the unaltered photo as a bordered print on the style's paper ground."""
    return mount_prints([src], dest, ground=ground, ink=ink, caption=caption, seed=seed)


def mount_prints(srcs: list[Path], dest: Path, *, ground: str = "#EFE6D2", ink: str = "#1B1A17",
                 caption: str | None = None, seed: int = 7, gap: float = 0.035) -> Path:
    """One print, or a row of them at equal height (a triptych of archive posters, say), on the ground."""
    photos = []
    for src in srcs:
        with Image.open(src) as im:
            photos.append(im.convert("RGB"))
    cap_h = int(H * 0.06) if caption else 0
    border = int(H * MOUNT_BORDER)
    g = int(W * gap)
    # one common photo height: limited by the frame's height and by the row fitting 80-90% of its width
    widths_per_h = sum(p.width / p.height for p in photos)
    max_w = W * (0.80 if len(photos) == 1 else 0.90) - len(photos) * 2 * border - (len(photos) - 1) * g
    tall = len(photos) == 1 and photos[0].height > photos[0].width  # a lone portrait print can fill more height
    ph_ = min(H * (MOUNT_PORTRAIT_HEIGHT if tall else MOUNT_PHOTO_HEIGHT), max_w / widths_per_h,
              H * 0.92 - cap_h - 2 * border)
    fgs = [p.resize((max(1, round(p.width * ph_ / p.height)), max(1, round(ph_))), Image.LANCZOS) for p in photos]
    row_w = sum(f.width + 2 * border for f in fgs) + (len(fgs) - 1) * g
    ph = fgs[0].height + 2 * border
    x, py = (W - row_w) // 2, (H - ph - cap_h) // 2
    plate = _ground(ground, seed)
    shadow = Image.new("L", (W, H), 0)
    boxes = []
    for f in fgs:
        boxes.append((x, f))
        shadow.paste(110, (x + 8, py + 14, x + f.width + 2 * border + 8, py + ph + 14))
        x += f.width + 2 * border + g
    plate.paste(Image.new("RGB", (W, H), (20, 18, 15)), (0, 0), shadow.filter(ImageFilter.GaussianBlur(16)))
    for bx, f in boxes:
        plate.paste(Image.new("RGB", (f.width + 2 * border, ph), (250, 248, 242)), (bx, py))
        plate.paste(f, (bx + border, py + border))
    if caption:
        from PIL import ImageDraw, ImageFont
        d = ImageDraw.Draw(plate)
        font = None
        for name in ("DejaVuSerif-Italic.ttf", "DejaVuSerif.ttf", "DejaVuSans.ttf"):
            try:
                font = ImageFont.truetype(name, int(H * 0.022))
                break
            except OSError:
                continue
        font = font or ImageFont.load_default()
        text = caption if len(caption) <= 110 else caption[:107] + "..."
        tw = d.textlength(text, font=font)
        d.text(((W - tw) / 2, py + ph + int(H * 0.022)), text, fill=_hex_rgb(ink), font=font)
    dest.parent.mkdir(parents=True, exist_ok=True)
    plate.save(dest, quality=94)
    return dest
