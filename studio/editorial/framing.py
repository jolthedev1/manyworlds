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
