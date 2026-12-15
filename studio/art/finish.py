"""v2.1 finishing pass: make every still in a video look like one batch from one hand.

Generated images from different seeds, days or models, and public-domain archive pictures, drift in
colour, contrast and surface. The finish removes that drift after the fact, for free, on the CPU:

- `engraving`: tone mapped onto the property's ink and paper colours (a duotone), one spot colour kept
  where the source had it, real paper fibre and a hair of ink bleed. Turns 19th-century engravings,
  banknote art and generated engraving-style plates into the same printed object.
- `film`: a grade toward the property's palette, film grain and a soft vignette, for photographic looks.
- `paint`: a gentle pull toward the palette plus paper tooth, for gouache/painterly looks.

The look is a pure function of (image, Finish), so re-running is deterministic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np


def hex_bgr(h: str) -> np.ndarray:
    h = h.lstrip("#")
    return np.array([int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16)], np.float32)


@dataclass
class Finish:
    mode: str = "film"                       # engraving | film | paint | none
    ink: str = "#1B1A17"
    paper: str = "#EFE6D2"
    spot: str | None = "#B3362B"             # engraving: the one colour kept from the source
    palette: list[str] = field(default_factory=list)  # film/paint: colours the grade pulls toward
    strength: float = 0.55                   # film/paint: how far toward the palette (0..1)
    grain: float = 0.035                     # film grain amplitude (0..0.1)
    texture: float = 0.6                     # paper fibre strength (0..1)
    contrast: float = 1.15
    seed: int = 7
    sourced: str | None = None               # mode for sourced stills (None = same as `mode`; "none" = leave them)
    trim: bool = True                        # crop archival mounts and captions off sourced stills first
    mount: bool = True                       # sourced stills we may not alter are shown as a print on the ground

    @classmethod
    def from_style(cls, card) -> "Finish":
        """Read a style card's `finish` block (dict) if it has one; otherwise infer from its family."""
        spec = dict(getattr(card, "finish", None) or {})
        if not spec:
            fam = getattr(getattr(card, "family", None), "value", "")
            pal = list(getattr(card, "palette", {}).values())
            spec = {"mode": "film" if fam == "photographic" else "paint", "palette": pal}
        return cls(**spec)


# Licences whose terms let us alter the picture. CC BY needs the change noted (the ledger note does that);
# BY-SA would put the derivative under share-alike, and editorial/fair-use pictures are shown as they are.
FINISHABLE = {"public_domain", "cc0", "cc_by", "generated", "owned", "free_stock", "stock_subscription",
              "stock_per_item"}


def may_finish(license_type, restrictions: list[str] | None = None) -> bool:
    lt = getattr(license_type, "value", license_type)
    if lt not in FINISHABLE:
        return False
    text = " ".join(restrictions or []).lower()
    return not any(k in text for k in ("no deriv", "no-deriv", "noderiv", "nd ", "unaltered", "no modification"))


def finish_for(bible=None, style=None) -> "Finish | None":
    """The property's finish: the brand's block wins, then the style card's; None when neither sets one."""
    spec = getattr(getattr(bible, "brand", None), "finish", None) or getattr(style, "finish", None)
    if not spec:
        return None
    f = Finish(**spec)
    return None if f.mode == "none" and (f.sourced in (None, "none")) else f


def _paper_texture(h: int, w: int, seed: int) -> np.ndarray:
    """Procedural rag paper: soft cloudy formation plus fine directional fibres. 1.0 = clean paper."""
    rng = np.random.default_rng(seed)
    tex = np.zeros((h, w), np.float32)
    for scale, amp in ((64, 0.5), (16, 0.3), (4, 0.2)):
        small = rng.standard_normal((max(2, h // scale), max(2, w // scale))).astype(np.float32)
        tex += amp * cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC)
    fibres = rng.standard_normal((h, w)).astype(np.float32)
    fibres = cv2.GaussianBlur(fibres, (0, 0), sigmaX=6, sigmaY=0.6)  # long thin horizontal fibres
    tex = 0.6 * tex / (np.abs(tex).max() + 1e-6) + 0.4 * fibres / (np.abs(fibres).max() + 1e-6)
    return 1.0 - 0.06 * (tex - tex.min()) / (tex.max() - tex.min() + 1e-6)


def _grain(h: int, w: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed + 1)
    g = rng.standard_normal((h, w)).astype(np.float32)
    return cv2.GaussianBlur(g, (0, 0), 0.7)


def _engraving(img: np.ndarray, f: Finish) -> np.ndarray:
    h, w = img.shape[:2]
    grey = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    lo, hi = np.percentile(grey, (1.5, 99))
    t = np.clip((grey - lo) / (hi - lo + 1e-6), 0, 1)
    t = np.clip((t - 0.5) * f.contrast + 0.5, 0, 1) ** 0.9            # t: 0 = ink, 1 = paper
    ink, paper = hex_bgr(f.ink), hex_bgr(f.paper)
    out = ink[None, None] * (1 - t[..., None]) + paper[None, None] * t[..., None]
    if f.spot:
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV).astype(np.float32)
        hue, sat = hsv[..., 0], hsv[..., 1] / 255.0
        spot_hue = cv2.cvtColor(hex_bgr(f.spot)[None, None].astype(np.uint8), cv2.COLOR_BGR2HSV)[0, 0, 0]
        d = np.minimum(np.abs(hue - spot_hue), 180 - np.abs(hue - spot_hue))
        mask = np.clip((sat - 0.35) / 0.3, 0, 1) * np.clip(1 - d / 12.0, 0, 1)
        mask = cv2.GaussianBlur(mask, (0, 0), 1.2)[..., None]
        spot = hex_bgr(f.spot)[None, None] * (0.55 + 0.45 * t[..., None])  # keep the engraved tone inside the red
        out = out * (1 - mask) + spot * mask
    out = cv2.GaussianBlur(out, (0, 0), 0.35)                            # ink bleed
    paper_tex = _paper_texture(h, w, f.seed)
    out = out * (1 - f.texture + f.texture * paper_tex[..., None])
    return out


def _palette_pull(img: np.ndarray, colours: list[str], strength: float) -> np.ndarray:
    """Soft-assign every pixel to the palette in Lab and blend toward it, keeping the pixel's lightness."""
    if not colours:
        return img.astype(np.float32)
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).astype(np.float32)
    pal = cv2.cvtColor(np.stack([hex_bgr(c) for c in colours])[None].astype(np.uint8), cv2.COLOR_BGR2LAB)[0]
    pal = pal.astype(np.float32)
    d = ((lab[..., None, 1:] - pal[None, None, :, 1:]) ** 2).sum(-1)       # chroma distance only
    wgt = np.exp(-d / 400.0)
    wgt /= wgt.sum(-1, keepdims=True) + 1e-6
    target_ab = (wgt[..., None] * pal[None, None, :, 1:]).sum(-2)
    lab[..., 1:] = lab[..., 1:] * (1 - strength) + target_ab * strength
    return cv2.cvtColor(np.clip(lab, 0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR).astype(np.float32)


def _vignette(h: int, w: int, amount: float = 0.22) -> np.ndarray:
    y, x = np.ogrid[:h, :w]
    r = np.sqrt(((x - w / 2) / (w / 2)) ** 2 + ((y - h / 2) / (h / 2)) ** 2) / np.sqrt(2)
    return (1 - amount * np.clip(r, 0, 1) ** 2).astype(np.float32)


def _film(img: np.ndarray, f: Finish) -> np.ndarray:
    h, w = img.shape[:2]
    out = _palette_pull(img, f.palette, f.strength)
    out = np.clip((out / 255.0 - 0.5) * f.contrast + 0.5, 0, 1)
    out = out * _vignette(h, w)[..., None]
    out = out + f.grain * _grain(h, w, f.seed)[..., None] * (0.4 + 0.6 * (1 - out))  # more grain in shadows
    return np.clip(out, 0, 1) * 255.0


def _paint(img: np.ndarray, f: Finish) -> np.ndarray:
    h, w = img.shape[:2]
    out = _palette_pull(img, f.palette, f.strength)
    out = out * (1 - f.texture * 0.5 + f.texture * 0.5 * _paper_texture(h, w, f.seed)[..., None])
    return out


def _longest_run(busy: np.ndarray, gap: int) -> tuple[int, int]:
    """Longest stretch of busy indexes, bridging quiet gaps up to `gap` long."""
    best, start, last = (0, len(busy)), None, None
    best_len = -1
    for i, b in enumerate(busy):
        if not b:
            continue
        if start is None or i - last > gap:
            start = i
        last = i
        if last - start > best_len:
            best_len, best = last - start, (start, last + 1)
    return best


def trim_margins(img: np.ndarray, *, gap: float = 0.03, pad: float = 0.005) -> np.ndarray:
    """Crop an archival scan to its picture: drops blank mount margins, scanner edges and a caption
    block set apart by white space (the picture is the longest busy run of rows and of columns)."""
    h, w = img.shape[:2]
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32) if img.ndim == 3 else img.astype(np.float32)
    edges = np.abs(cv2.Sobel(g, cv2.CV_32F, 1, 1, ksize=3))
    rows, cols = edges.mean(axis=1), edges.mean(axis=0)
    r0, r1 = _longest_run(rows > 0.35 * np.median(rows[rows > 0]) if (rows > 0).any() else rows > 0, int(gap * h))
    c0, c1 = _longest_run(cols > 0.35 * np.median(cols[cols > 0]) if (cols > 0).any() else cols > 0, int(gap * w))
    if (r1 - r0) < 0.4 * h or (c1 - c0) < 0.4 * w:  # not confident: leave the scan alone
        return img
    py, px = int(pad * h), int(pad * w)
    return img[max(0, r0 + py):min(h, r1 - py), max(0, c0 + px):min(w, c1 - px)]


def apply_finish(img: np.ndarray, f: Finish) -> np.ndarray:
    """BGR uint8 in, BGR uint8 out."""
    if f.mode == "none":
        return img
    fn = {"engraving": _engraving, "film": _film, "paint": _paint}[f.mode]
    return np.clip(fn(img, f), 0, 255).astype(np.uint8)


def finish_still(src: Path, dest: Path, f: Finish, *, sourced: bool) -> Path | None:
    """Finish one still for the edit; None when this kind of still is left alone. Sourced stills use
    `f.sourced` (default: the same mode) and are trimmed to the picture first."""
    mode = (f.sourced or f.mode) if sourced else f.mode
    if mode == "none":
        return None
    from dataclasses import replace
    return finish_file(src, dest, replace(f, mode=mode), trim=sourced and f.trim)


def finish_file(src: Path, dest: Path, f: Finish, *, trim: bool = False) -> Path:
    img = cv2.imread(str(src))
    if img is None:
        raise ValueError(f"cannot read {src}")
    if trim:
        img = trim_margins(img)
    dest.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(dest), apply_finish(img, f), [cv2.IMWRITE_JPEG_QUALITY, 94])
    return dest
