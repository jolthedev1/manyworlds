"""Generate procedural demo images, a short clip and a music bed into public/demo.

Usage: python3 scripts/make_demo_assets.py   (needs the studio's Python environment)
Needs Pillow and ffmpeg on PATH. Deterministic (fixed seeds).
"""

from __future__ import annotations

import math
import random
import subprocess
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parent.parent / "public" / "demo"
W, H = 2400, 1350


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def vgradient(stops):
    img = Image.new("RGB", (W, H))
    px = img.load()
    for y in range(H):
        t = y / (H - 1)
        for i in range(len(stops) - 1):
            t0, c0 = stops[i]
            t1, c1 = stops[i + 1]
            if t0 <= t <= t1:
                c = lerp(c0, c1, (t - t0) / (t1 - t0))
                break
        for x in range(W):
            px[x, y] = c
    return img


def glow(img, center, radius, color, strength=0.8):
    layer = Image.new("RGB", img.size, (0, 0, 0))
    d = ImageDraw.Draw(layer)
    cx, cy = center
    d.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=color)
    layer = layer.filter(ImageFilter.GaussianBlur(radius * 0.6))
    return Image.blend(img, ImageChops.screen(img, layer), strength)


def ridge(rng, base, amp, freq_count=4):
    phases = [rng.uniform(0, math.tau) for _ in range(freq_count)]
    freqs = [rng.uniform(0.5, 1.5) * (k + 1) for k in range(freq_count)]
    pts = []
    for x in range(0, W + 20, 20):
        y = base
        for k in range(freq_count):
            y += amp / (k + 1) * math.sin(x / W * math.tau * freqs[k] + phases[k])
        pts.append((x, y))
    return pts + [(W, H), (0, H)]


def grain(img, amount=10, seed=0):
    rng = random.Random(seed)
    noise = Image.effect_noise(img.size, amount).convert("RGB")
    return Image.blend(img, noise, 0.04 + rng.random() * 0.01)


def harbor():
    rng = random.Random(1)
    img = vgradient([(0, (24, 30, 52)), (0.45, (176, 98, 72)), (0.58, (236, 170, 96)), (1, (20, 22, 30))])
    img = glow(img, (1500, 740), 140, (255, 214, 150), 0.9)
    d = ImageDraw.Draw(img)
    for i, (base, col) in enumerate([(720, (70, 56, 70)), (770, (48, 40, 54)), (810, (30, 28, 38))]):
        d.polygon(ridge(rng, base, 50 - i * 10), fill=col)
    # water
    d.rectangle([0, 820, W, H], fill=(22, 26, 36))
    for k in range(140):
        y = 830 + k * 3.7
        w = rng.randint(30, 260)
        x = 1500 + rng.gauss(0, 120 + k * 3) - w / 2
        a = max(0, 1 - k / 140)
        d.line([(x, y), (x + w, y)], fill=lerp((22, 26, 36), (240, 180, 110), a * 0.8), width=2)
    # ship silhouettes + cranes
    for sx in (380, 900):
        d.polygon([(sx, 830), (sx + 360, 830), (sx + 330, 870), (sx + 30, 870)], fill=(14, 14, 20))
        d.rectangle([sx + 60, 770, sx + 300, 830], fill=(14, 14, 20))
        for c in range(4):
            d.rectangle([sx + 70 + c * 58, 740, sx + 118 + c * 58, 770], fill=(18 + c * 3, 18, 26))
    for cx in (200, 1900, 2150):
        d.line([(cx, 830), (cx, 560)], fill=(12, 12, 18), width=14)
        d.line([(cx - 40, 580), (cx + 260, 580)], fill=(12, 12, 18), width=12)
        d.line([(cx, 560), (cx + 200, 580)], fill=(12, 12, 18), width=4)
    return grain(img.filter(ImageFilter.GaussianBlur(0.8)), seed=1)


def skyline():
    rng = random.Random(2)
    img = vgradient([(0, (8, 12, 28)), (0.6, (28, 44, 78)), (0.82, (60, 70, 96)), (1, (10, 10, 16))])
    d = ImageDraw.Draw(img)
    for _ in range(220):
        x, y = rng.randint(0, W), rng.randint(0, 600)
        b = rng.randint(120, 230)
        d.point((x, y), fill=(b, b, b))
    img = glow(img, (600, 260), 70, (230, 230, 210), 0.7)
    d = ImageDraw.Draw(img)
    for layer, (col, hmin, hmax) in enumerate([((26, 32, 52), 300, 620), ((16, 20, 34), 200, 520), ((9, 11, 18), 120, 420)]):
        x = -40
        while x < W:
            bw = rng.randint(80, 220)
            bh = rng.randint(hmin, hmax)
            top = 1100 - bh - layer * 30
            d.rectangle([x, top, x + bw, H], fill=col)
            if layer > 0:
                for wy in range(top + 20, 1100, 26):
                    for wx in range(x + 12, x + bw - 12, 22):
                        if rng.random() < 0.28:
                            warm = rng.random() < 0.8
                            d.rectangle([wx, wy, wx + 9, wy + 13], fill=(250, 200, 120) if warm else (170, 210, 255))
            x += bw + rng.randint(4, 30)
    d.rectangle([0, 1100, W, H], fill=(8, 9, 14))
    return grain(img.filter(ImageFilter.GaussianBlur(0.6)), seed=2)


def desert():
    rng = random.Random(3)
    img = vgradient([(0, (232, 196, 140)), (0.5, (246, 222, 176)), (0.62, (214, 150, 92)), (1, (120, 70, 44))])
    img = glow(img, (1750, 420), 120, (255, 250, 230), 0.6)
    d = ImageDraw.Draw(img)
    for i, (base, col) in enumerate([(760, (196, 128, 80)), (860, (170, 104, 64)), (980, (140, 82, 50)), (1120, (104, 60, 38))]):
        d.polygon(ridge(rng, base, 70 - i * 8, 3), fill=col)
    # oil derricks
    for k, x in enumerate((420, 640, 1180)):
        base = 880 + k * 12
        h = 300 - k * 40
        c = (60, 36, 26)
        d.line([(x - 60, base), (x, base - h)], fill=c, width=8)
        d.line([(x + 60, base), (x, base - h)], fill=c, width=8)
        for j in range(1, 5):
            yy = base - h * j / 5
            off = 60 * (1 - j / 5)
            d.line([(x - off, yy), (x + off, yy)], fill=c, width=5)
    return grain(img.filter(ImageFilter.GaussianBlur(0.7)), seed=3)


def archive():
    """Sepia 'archival document' texture."""
    rng = random.Random(4)
    img = vgradient([(0, (186, 160, 118)), (1, (150, 122, 84))])
    d = ImageDraw.Draw(img)
    for _ in range(4000):
        x, y = rng.randint(0, W), rng.randint(0, H)
        r = rng.randint(1, 4)
        c = rng.randint(110, 170)
        d.ellipse([x, y, x + r, y + r], fill=(c, int(c * 0.85), int(c * 0.6)))
    for line in range(30):
        y = 160 + line * 38
        x = 260
        while x < 2100:
            ww = rng.randint(30, 140)
            d.rectangle([x, y, x + ww, y + 12], fill=(84, 64, 44))
            x += ww + rng.randint(14, 26)
    img = img.filter(ImageFilter.GaussianBlur(1.6))
    return grain(img, seed=4)


def bokeh():
    """v1.1 backdrop: out-of-focus screens and lights (abstract, procedural)."""
    rng = random.Random(5)
    img = vgradient([(0, (10, 14, 24)), (0.55, (18, 26, 40)), (1, (8, 9, 14))])
    layer = Image.new("RGB", img.size, (0, 0, 0))
    d = ImageDraw.Draw(layer)
    # rows of glowing "monitors"
    for row in range(3):
        y0 = 520 + row * 170
        x = rng.randint(-60, 40)
        while x < W:
            w, h = rng.randint(150, 260), rng.randint(90, 130)
            warm = rng.random() < 0.35
            c = (60, 150, 120) if rng.random() < 0.4 else ((210, 150, 70) if warm else (70, 110, 190))
            d.rectangle([x, y0, x + w, y0 + h], fill=tuple(int(v * (0.5 + 0.2 * row)) for v in c))
            x += w + rng.randint(30, 90)
    layer = layer.filter(ImageFilter.GaussianBlur(26))
    img = ImageChops.add(img, layer)
    disc = Image.new("RGB", img.size, (0, 0, 0))
    d = ImageDraw.Draw(disc)
    for _ in range(90):
        x, y = rng.randint(0, W), rng.randint(80, 900)
        r = rng.randint(18, 70)
        warm = rng.random() < 0.6
        b = rng.uniform(0.25, 0.7)
        col = (int(255 * b), int(190 * b), int(110 * b)) if warm else (int(120 * b), int(170 * b), int(255 * b))
        d.ellipse([x - r, y - r, x + r, y + r], fill=col)
    disc = disc.filter(ImageFilter.GaussianBlur(9))
    img = ImageChops.screen(img, disc)
    return grain(img, seed=5)


def mapplate():
    """v1.1 map plate stand-in: INVENTED landmasses from smoothed noise (no real geography)."""
    import numpy as np

    rs = np.random.RandomState(11)
    field = np.zeros((H, W), dtype=np.float32)
    for k, amp in enumerate((1.0, 0.5, 0.25, 0.12)):
        gw, gh = 6 * 2 ** k, 4 * 2 ** k
        small = Image.fromarray((rs.rand(gh, gw) * 255).astype("uint8"), "L")
        field += amp * np.asarray(small.resize((W, H), Image.BICUBIC), dtype=np.float32) / 255
    field /= field.max()
    land = field > 0.62
    ocean = np.array((22, 34, 48), dtype=np.float32)
    deep = np.array((14, 22, 33), dtype=np.float32)
    ground = np.array((86, 92, 84), dtype=np.float32)
    high = np.array((128, 126, 108), dtype=np.float32)
    t = np.clip((field - 0.62) / 0.3, 0, 1)[..., None]
    o = np.clip(field / 0.62, 0, 1)[..., None]
    rgb = np.where(land[..., None], ground + (high - ground) * t, deep + (ocean - deep) * o)
    img = Image.fromarray(rgb.astype("uint8"), "RGB")
    # coastline
    mask = Image.fromarray((land * 255).astype("uint8"), "L")
    edge = mask.filter(ImageFilter.FIND_EDGES).filter(ImageFilter.GaussianBlur(1.2))
    img = Image.composite(Image.new("RGB", img.size, (170, 180, 175)), img, edge.point(lambda v: min(255, v * 2)))
    d = ImageDraw.Draw(img)
    for x in range(0, W, 150):
        d.line([(x, 0), (x, H)], fill=(40, 54, 68), width=1)
    for y in range(0, H, 150):
        d.line([(0, y), (W, y)], fill=(40, 54, 68), width=1)
    return grain(img.filter(ImageFilter.GaussianBlur(0.6)), seed=6)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, fn in [("harbor", harbor), ("skyline", skyline), ("desert", desert), ("archive", archive),
                     ("bokeh", bokeh), ("mapplate", mapplate)]:
        path = OUT / f"{name}.jpg"
        fn().save(path, quality=90)
        print("wrote", path)

    clip = OUT / "harbor-drift.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", str(OUT / "harbor.jpg"),
            "-vf",
            "scale=3840:-2,zoompan=z='1.0+0.0012*on':x='iw/2-(iw/zoom/2)+on*1.4':y='ih/2-(ih/zoom/2)':d=180:s=1920x1080:fps=30,format=yuv420p",
            "-frames:v", "180", "-c:v", "libx264", "-crf", "20", "-preset", "fast", str(clip),
        ],
        check=True,
    )
    print("wrote", clip)

    bed = OUT / "music-bed.m4a"
    # Soft A-minor pad with slow tremolo, fades in/out. 40 s.
    expr = (
        "0.12*sin(2*PI*110*t)*(0.6+0.4*sin(2*PI*0.13*t))"
        "+0.09*sin(2*PI*130.81*t)*(0.6+0.4*sin(2*PI*0.11*t+1))"
        "+0.08*sin(2*PI*164.81*t)*(0.6+0.4*sin(2*PI*0.17*t+2))"
        "+0.05*sin(2*PI*220*t)*(0.5+0.5*sin(2*PI*0.07*t))"
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
            "-i", f"aevalsrc={expr}:s=48000:d=40",
            "-af", "afade=t=in:d=2,afade=t=out:st=36:d=4,lowpass=f=1800",
            "-c:a", "aac", "-b:a", "128k", str(bed),
        ],
        check=True,
    )
    print("wrote", bed)


if __name__ == "__main__":
    main()
