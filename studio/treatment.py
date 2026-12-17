"""House treatment for real media: one look for photos, video, documents and archive, applied in post.

`studio.art.finish` makes *stills* look like one printed batch. This module does the part a LoRA cannot:
it makes **sourced** material (press photos, Highsmith/FSA archive, filings, investor slides, stock video)
sit in the same light box as our cards, deterministically, for stills *and* video.

The grade is a pure per-pixel function, so it is exported as a 3D LUT (.cube) and ffmpeg's `lut3d`
applies exactly the same look to footage; spatial parts (grain, vignette, paper) are separate.

    Grade (per pixel, LUT-able)  ->  print range (ink black .. paper white), soft S-curve,
                                      saturation with the accent hue protected, split tone
    finish_spatial               ->  luma grain, gentle vignette
    mount                        ->  full-bleed | print (bordered photo on the ground) | document page
    look_stats / look_report     ->  QC: is a frame inside the house range?

Rights: grading is a derivative. Only call `treat` on media `studio.art.finish.may_finish` allows;
editorial / no-derivatives pictures get `mount` only (consistency then comes from the ground, border
and shadow, not from the pixels).

Defaults are the ep01 "gouache editorial" palette (cream / navy / burnt orange). Presets: PHOTO,
VIDEO, DOCUMENT, ARCHIVE (duotone), GENERATED.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

import cv2
import numpy as np

from .art.finish import _grain, _paper_texture, trim_margins

W, H = 1920, 1080


def _rgb01(h: str) -> np.ndarray:
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255.0


def _luma(rgb: np.ndarray) -> np.ndarray:
    return rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722


@dataclass(frozen=True)
class Grade:
    """A per-pixel look. All colours are hex; amounts are 0..1 unless noted."""
    black: str = "#15191F"        # what pure black becomes (navy-charcoal ink, L* ~8; ~11 after split tone): no crushed blacks
    white: str = "#F3ECDD"        # what pure white becomes (warm paper highlight, L* ~93): no clipped white
    contrast: float = 0.35        # soft S-curve strength (0 = linear)
    saturation: float = 0.72      # global saturation multiplier
    accent: str | None = "#D9822B"  # hue kept at `accent_saturation` (the one colour allowed to sing)
    accent_saturation: float = 1.0
    accent_width: float = 22.0    # degrees of hue around the accent that are protected
    shadow_tint: str = "#22344A"  # split tone: shadows lean navy...
    highlight_tint: str = "#E9DFC9"  # ...highlights lean cream
    split: float = 0.25           # split-tone strength
    ab_shift: tuple[float, float] = (0.0, 0.0)  # per-source white balance in Lab a*/b*, set by `balanced()`

    def apply_rgb(self, rgb: np.ndarray) -> np.ndarray:
        """float RGB 0..1 (any shape ...x3) -> float RGB 0..1. Pure, vectorised, LUT-able."""
        x = np.clip(rgb.astype(np.float32), 0, 1)
        if any(self.ab_shift):
            lab = cv2.cvtColor(x.reshape(-1, 1, 3), cv2.COLOR_RGB2LAB)  # float: L 0..100, a/b signed
            lab[..., 1] += self.ab_shift[0]
            lab[..., 2] += self.ab_shift[1]
            x = np.clip(cv2.cvtColor(lab, cv2.COLOR_LAB2RGB).reshape(x.shape), 0, 1)
        y = _luma(x)[..., None]
        sat = np.full(y.shape, self.saturation, np.float32)
        if self.accent and self.accent_saturation != self.saturation:
            hsv = cv2.cvtColor(x.reshape(-1, 1, 3), cv2.COLOR_RGB2HSV).reshape(x.shape)  # H in degrees 0..360
            acc = cv2.cvtColor(_rgb01(self.accent).reshape(1, 1, 3), cv2.COLOR_RGB2HSV)[0, 0, 0]
            d = np.abs(hsv[..., 0] - acc)
            d = np.minimum(d, 360 - d)[..., None]
            w = np.exp(-(d / self.accent_width) ** 2) * np.clip(hsv[..., 1:2] / 0.25, 0, 1)
            sat = sat + (self.accent_saturation - sat) * w
        x = y + sat * (x - y)
        s = x * x * (3 - 2 * x)                                  # smoothstep S-curve
        x = x + self.contrast * (s - x)
        lo, hi = _rgb01(self.black), _rgb01(self.white)
        x = lo + (hi - lo) * np.clip(x, 0, 1)                    # print range
        if self.split:
            y = _luma(x)[..., None]
            ts = _rgb01(self.shadow_tint) / max(float(_luma(_rgb01(self.shadow_tint))), 1e-3)
            th = _rgb01(self.highlight_tint) / max(float(_luma(_rgb01(self.highlight_tint))), 1e-3)
            ws, wh = (1 - y) ** 2, y ** 2
            x = x * (1 + self.split * (ws * (ts - 1) + wh * (th - 1)) * 0.5)
        return np.clip(x, 0, 1)

    def apply(self, bgr: np.ndarray) -> np.ndarray:
        """BGR uint8 -> BGR uint8."""
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        return cv2.cvtColor((self.apply_rgb(rgb) * 255 + 0.5).astype(np.uint8), cv2.COLOR_RGB2BGR)

    def cube(self, size: int = 33, title: str = "line-item house grade") -> str:
        """The grade as an Adobe/Resolve .cube 3D LUT (red varies fastest), for ffmpeg `lut3d`."""
        g = np.linspace(0, 1, size, dtype=np.float32)
        b, gg, r = np.meshgrid(g, g, g, indexing="ij")          # r fastest when flattened
        lattice = np.stack([r, gg, b], -1).reshape(-1, 3)
        out = self.apply_rgb(lattice)
        lines = [f'TITLE "{title}"', f"LUT_3D_SIZE {size}", "DOMAIN_MIN 0 0 0", "DOMAIN_MAX 1 1 1"]
        lines += [f"{v[0]:.6f} {v[1]:.6f} {v[2]:.6f}" for v in out]
        return "\n".join(lines) + "\n"

    def write_cube(self, path: Path, size: int = 33) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.cube(size))
        return path


def balanced(grade: "Grade", bgr: np.ndarray, strength: float = 0.7,
             target: tuple[float, float] = (1.0, 6.0)) -> "Grade":
    """The grade with this source's colour cast mostly removed first (grey-world on the mid-tones, in Lab,
    toward the house's slightly warm neutral `target` a*/b*),
    so a cool fluorescent press photo and a warm tungsten one land on the same paper. For video, measure
    one representative frame per clip and export that clip's own .cube: still one LUT per shot."""
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    L = lab[..., 0] * 100 / 255
    mid = (L > 20) & (L < 85)
    if mid.mean() < 0.05:
        return grade
    a, b = lab[..., 1][mid].mean() - 128, lab[..., 2][mid].mean() - 128
    return replace(grade, ab_shift=(strength * (target[0] - float(a)), strength * (target[1] - float(b))))


# Presets. Same black/white points everywhere: that shared light box is most of the consistency.
PHOTO = Grade()
VIDEO = Grade(contrast=0.30, saturation=0.75)
DOCUMENT = Grade(white="#EFE6D3", black="#1A2638", contrast=0.0, saturation=0.55, split=0.0,
                 accent="#E8B93A", accent_saturation=0.9, accent_width=30)  # keep the highlighter yellow
ARCHIVE = Grade(black="#1E2530", white="#EDE3CF", contrast=0.25, saturation=0.0, split=0.0, accent=None)  # duotone
GENERATED = Grade(contrast=0.10, saturation=0.92, split=0.12)
# Night illustration plates (style card `lamplight-vector`) sit on the dark ink-navy stage, not on paper: black
# lands on the stage base #0E1520 (renderer/src/kit/stage/tokens.ts; never #000, so the plate melts into the stage), highlights stay warm cream, the
# amber lamplight accent is protected and shadows stay cool. They are judged against NIGHT_RANGE below.
NIGHT = Grade(black="#0E1520", white="#F4E6CA", contrast=0.20, saturation=1.0, split=0.10,
              shadow_tint="#1B2636", highlight_tint="#F0D9B0")  # black = stage base, shadows = stage lift
# v2.5 Stage (docs/STAGE.md): the looks the renderer applies to real photos on the stage, for pre-baking.
# STAGE_MONO = a portrait's B&W: neutral ink black (never crushed), warm paper white, a soft S-curve.
# STAGE = colour photos on the stage: shadows lean ink navy, highlights cream, the burnt-orange accent kept.
STAGE_MONO = Grade(black="#17181B", white="#F2ECE1", contrast=0.30, saturation=0.0, split=0.0, accent=None)
STAGE = Grade(black="#0E1520", white="#EDE3CF", contrast=0.25, saturation=0.78, shadow_tint="#1B2A3E",
              highlight_tint="#EDE3CF", split=0.22)
PRESETS = {"photo": PHOTO, "video": VIDEO, "document": DOCUMENT, "archive": ARCHIVE, "generated": GENERATED,
           "night": NIGHT, "stage": STAGE, "stage_mono": STAGE_MONO}

# Spatial finish per preset: (grain amplitude, vignette depth). Grain is luma-only, scaled to 1080p.
SPATIAL = {"photo": (0.022, 0.10), "video": (0.018, 0.08), "document": (0.0, 0.0), "archive": (0.035, 0.12),
           "generated": (0.015, 0.06), "night": (0.0, 0.0),
           "stage": (0.02, 0.08), "stage_mono": (0.03, 0.06)}  # night: the renderer's IllustrationPlate adds the stage grain and vignette


def lut_apply(rgb: np.ndarray, cube_text: str) -> np.ndarray:
    """Trilinear lookup through a .cube text (what ffmpeg lut3d interp=trilinear does). For tests and QC."""
    rows = [ln for ln in cube_text.splitlines() if ln and (ln[0].isdigit() or ln[0] in "-.")]
    n = round(len(rows) ** (1 / 3))
    lut = np.array([[float(v) for v in ln.split()] for ln in rows], np.float32).reshape(n, n, n, 3)  # [b,g,r]
    p = np.clip(rgb, 0, 1) * (n - 1)
    i0 = np.floor(p).astype(int).clip(0, n - 2)
    f = p - i0
    out = np.zeros_like(rgb, dtype=np.float32)
    for dr in (0, 1):
        for dg in (0, 1):
            for db in (0, 1):
                w = ((f[..., 0] if dr else 1 - f[..., 0]) * (f[..., 1] if dg else 1 - f[..., 1])
                     * (f[..., 2] if db else 1 - f[..., 2]))
                out += w[..., None] * lut[i0[..., 2] + db, i0[..., 1] + dg, i0[..., 0] + dr]
    return out


def ffmpeg_filter(lut_path: Path, preset: str = "video", *, fps_out: int | None = None) -> str:
    """The same look for footage: LUT, then temporal luma grain and a vignette matched to `SPATIAL`.
    (Retime with `minterpolate` before this if the clip is not native `fps_out`; never blend frames.)"""
    grain, vig = SPATIAL[preset]
    parts = []
    if fps_out:
        parts.append(f"minterpolate=fps={fps_out}:mi_mode=mci")
    parts.append(f"lut3d=file='{Path(lut_path).as_posix()}':interp=tetrahedral")
    if grain:
        parts.append(f"noise=c0s={max(1, round(grain * 255 * 0.9))}:c0f=t")
    if vig:
        parts.append(f"vignette=angle={0.25 + vig:.2f}")
    return ",".join(parts)


def finish_spatial(bgr: np.ndarray, grain: float, vignette: float, seed: int = 7) -> np.ndarray:
    """Luma grain (heavier in mid-shadows) and a soft vignette. Deterministic for a seed."""
    if not grain and not vignette:
        return bgr
    h, w = bgr.shape[:2]
    x = bgr.astype(np.float32) / 255.0
    if vignette:
        yy, xx = np.ogrid[:h, :w]
        r = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2) / np.sqrt(2)
        x = x * (1 - vignette * np.clip((r - 0.35) / 0.65, 0, 1) ** 2)[..., None]
    if grain:
        scale = max(1.0, h / 1080)                              # grain size is fixed relative to 1080p
        g = _grain(int(h / scale) + 1, int(w / scale) + 1, seed)
        g = cv2.resize(g, (w, h), interpolation=cv2.INTER_LINEAR)
        y = _luma(x[..., ::-1])[..., None]
        x = x + grain * g[..., None] * (0.35 + 0.65 * (1 - np.abs(2 * y - 0.8)).clip(0, 1))
    return (np.clip(x, 0, 1) * 255 + 0.5).astype(np.uint8)


def treat(bgr: np.ndarray, preset: str = "photo", *, seed: int = 7, trim: bool = False,
          grade: Grade | None = None) -> np.ndarray:
    """Grade + spatial finish for one still (BGR uint8). Only for media we may alter."""
    if trim:
        bgr = trim_margins(bgr)
    g = grade or PRESETS[preset]
    if grade is None and preset in ("photo", "video"):
        g = balanced(g, bgr)
    grain, vig = SPATIAL[preset]
    return finish_spatial(g.apply(bgr), grain, vig, seed)


def _cover(img: np.ndarray, w: int, h: int, focus: tuple[float, float] = (0.5, 0.5)) -> np.ndarray:
    s = max(w / img.shape[1], h / img.shape[0])
    r = cv2.resize(img, (round(img.shape[1] * s), round(img.shape[0] * s)), interpolation=cv2.INTER_AREA
                   if s < 1 else cv2.INTER_LANCZOS4)
    x0 = int((r.shape[1] - w) * focus[0])
    y0 = int((r.shape[0] - h) * focus[1])
    return r[y0:y0 + h, x0:x0 + w]


def _ground(paper: str, seed: int) -> np.ndarray:
    base = (_rgb01(paper)[::-1] * 255).astype(np.float32)
    tex = _paper_texture(H, W, seed)[..., None]
    return base[None, None] * (0.94 + 0.06 * tex)


def mount(bgr: np.ndarray, kind: str = "auto", *, paper: str = "#E9DFC9", border: str = "#F6F0E4",
          tilt: float = 0.0, seed: int = 7, focus: tuple[float, float] = (0.5, 0.5),
          fill: float = 0.86) -> np.ndarray:
    """Place a picture in a 1920x1080 house frame.
    - full: cover-crop full bleed (only when the source has the pixels: >= 1600 px wide after crop)
    - print: the photo with a paper border and a soft contact shadow on the card ground, filling ~90%
      of the height (never a small picture floating in beige; never upscaled past 1.6x: super-resolve first), optional tilt (|tilt| <= 1.5 deg reads as handled, more as gimmick)
    - document: a page on the ground, no border, larger soft shadow, no tilt
    auto = full when the source is big enough and landscape, otherwise print."""
    h, w = bgr.shape[:2]
    if kind == "auto":
        kind = "full" if (w >= 1600 and w / h >= 1.4) else "print"
    if kind == "full":
        return _cover(bgr, W, H, focus)
    ground = _ground(paper, seed)
    max_w, max_h = W * (fill + 0.06), H * fill
    s = min(max_w / w, max_h / h, 1.6)
    pic = cv2.resize(bgr, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LANCZOS4)
    bw = 0 if kind == "document" else max(10, round(min(pic.shape[:2]) * 0.025))
    card = np.empty((pic.shape[0] + 2 * bw, pic.shape[1] + 2 * bw, 3), np.float32)
    card[:] = (_rgb01(border)[::-1] * 255)
    card[bw:bw + pic.shape[0], bw:bw + pic.shape[1]] = pic
    ch, cw = card.shape[:2]
    alpha = np.ones((ch, cw), np.float32)
    pad = 60
    big = np.zeros((ch + 2 * pad, cw + 2 * pad, 3), np.float32)
    big_a = np.zeros((ch + 2 * pad, cw + 2 * pad), np.float32)
    big[pad:pad + ch, pad:pad + cw] = card
    big_a[pad:pad + ch, pad:pad + cw] = alpha
    if tilt and kind != "document":
        m = cv2.getRotationMatrix2D((big.shape[1] / 2, big.shape[0] / 2), tilt, 1.0)
        big = cv2.warpAffine(big, m, big.shape[1::-1], flags=cv2.INTER_LINEAR)
        big_a = cv2.warpAffine(big_a, m, big_a.shape[1::-1], flags=cv2.INTER_LINEAR)
    x0, y0 = (W - big.shape[1]) // 2, (H - big.shape[0]) // 2
    # shadow: a tight contact shadow plus a wide soft one, offset down (one light, from above)
    sh = np.zeros((H, W), np.float32)
    ys, xs = slice(max(0, y0), min(H, y0 + big.shape[0])), slice(max(0, x0), min(W, x0 + big.shape[1]))
    crop_a = big_a[ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0]
    sh[ys, xs] = crop_a
    soft = 0.30 if kind == "document" else 0.24
    shadow = (0.5 * cv2.GaussianBlur(np.roll(sh, 4, 0), (0, 0), 3)
              + soft * cv2.GaussianBlur(np.roll(sh, 16, 0), (0, 0), 22))
    out = ground * (1 - np.clip(shadow, 0, 0.6)[..., None])
    a = np.zeros((H, W), np.float32)
    a[ys, xs] = crop_a
    layer = np.zeros((H, W, 3), np.float32)
    layer[ys, xs] = big[ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0]
    out = out * (1 - a[..., None]) + layer * a[..., None]
    return np.clip(out, 0, 255).astype(np.uint8)


def push_plan(src_w: int, src_h: int, seconds: float, *, out_w: int = W, settle: float = 1.5,
              rate: float = 0.02, cap: float = 0.12, max_upscale: float = 1.25) -> dict:
    """House Ken Burns rule for a still: a slow linear-eased push of `rate` per second (2%/s), capped at
    +12%, ending `settle` seconds before the cut so the picture is read still; never past `max_upscale`
    of the source's own pixels (if a push would need it, mount as a print instead)."""
    move = max(0.0, seconds - settle)
    end = 1.0 + min(cap, rate * move)
    base_scale = out_w / src_w                     # scale at which the source just fills the width
    ok = base_scale * end <= max_upscale
    return {"start": 1.0, "end": round(end, 4) if ok else 1.0, "move_seconds": round(move, 3),
            "mount": "full" if ok else "print", "source_upscale": round(base_scale * end, 3)}


# ---- QC: is a frame inside the house light box? ----------------------------------------------

HOUSE_RANGE = {
    "black_L": (6.0, 22.0),    # 1st-percentile L*: no crushed blacks; navy card ink (L* ~21) is the ceiling
    "white_L": (86.0, 95.0),   # 99th-percentile L*: no clipped #FFFFFF, no muddy paper
    "chroma": (2.5, 22.0),     # mean C*ab (a treated B&W archive print sits ~5-7)
    "warmth": (2.0, 16.0),     # mean b*: warm paper; a cool (negative) frame is off-brand
}


# The night stage's light box: lifted navy blacks, warm-cream (not paper-white) highlights, cool overall
# (a navy night is legitimately b* < 0) but never blue-cold, and colour concentrated in the one amber accent.
NIGHT_RANGE = {
    "black_L": (6.0, 16.0),
    "white_L": (80.0, 95.0),   # low-key: the lamp is the brightest thing; below ~80 the plate reads muddy
    "chroma": (6.0, 22.0),
    "warmth": (-9.0, 8.0),
}


def look_stats(bgr: np.ndarray) -> dict:
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    L = lab[..., 0] * 100 / 255
    a, b = lab[..., 1] - 128, lab[..., 2] - 128
    return {"black_L": float(np.percentile(L, 1)), "white_L": float(np.percentile(L, 99)),
            "chroma": float(np.hypot(a, b).mean()), "warmth": float(b.mean())}


def look_report(bgr: np.ndarray, house: dict | None = None) -> dict:
    """{'stats', 'off': [names outside the range], 'ok'}. Low-ink frames (a page, a poster on the ground)
    are exempt from the black-point ceiling; everything else must sit in the shared light box."""
    st = look_stats(bgr)
    rng = house or HOUSE_RANGE
    L = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)[..., 0].astype(np.float32) * 100 / 255
    low_ink = float((L < 35).mean()) < 0.03          # a page or poster on paper: its darkest 1% is not "black"
    off = [k for k, (lo, hi) in rng.items()
           if not lo <= st[k] <= hi and not (k == "black_L" and low_ink and st[k] > hi)]
    return {"stats": {k: round(v, 1) for k, v in st.items()}, "off": off, "ok": not off}


def treat_illustration(bgr: np.ndarray, spec, *, seed: int = 7) -> tuple[np.ndarray, dict]:
    """A house illustration plate (a StyleCard's `illustration` spec): its treatment preset, then QC against its
    own look range. Returns (graded BGR, look_report); a plate that fails is regenerated, not graded harder."""
    out = treat(bgr, spec.treatment, seed=seed)
    rng = {k: tuple(v) for k, v in (spec.look_range or {}).items()} or None
    return out, look_report(out, rng)


def treat_file(src: Path, dest: Path, preset: str = "photo", *, kind: str = "auto", trim: bool = False,
               seed: int = 7, tilt: float = 0.0) -> Path:
    img = cv2.imread(str(src))
    if img is None:
        raise ValueError(f"cannot read {src}")
    out = mount(treat(img, preset, seed=seed, trim=trim), kind, seed=seed, tilt=tilt)
    dest.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(dest), out, [cv2.IMWRITE_JPEG_QUALITY, 94])
    return dest


__all__ = ["Grade", "balanced", "PRESETS", "PHOTO", "VIDEO", "DOCUMENT", "ARCHIVE", "GENERATED", "STAGE", "STAGE_MONO", "SPATIAL", "treat", "mount",
           "finish_spatial", "ffmpeg_filter", "lut_apply", "push_plan", "look_stats", "look_report", "treat_file",
           "NIGHT", "NIGHT_RANGE", "treat_illustration"]
