"""Where the eye goes in a picture, so the camera pushes into the subject instead of the frame centre.

A centre-surround contrast map on a small greyscale copy, its weighted
centroid pulled halfway back to the centre. Cheap (milliseconds), deterministic, no model.
The result is a transform origin: scaling >= 1 about any point inside the frame never shows an edge.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

CENTRE_PULL = 0.5   # 0 = trust saliency fully, 1 = always centre
LIMIT = (0.25, 0.75)


def _box(a: np.ndarray, r: int) -> np.ndarray:
    """Mean filter of radius r via an integral image (edges replicated)."""
    p = np.pad(a, r + 1, mode="edge")
    c = p.cumsum(0).cumsum(1)
    k = 2 * r + 1
    h, w = a.shape
    return (c[k:k + h, k:k + w] - c[:h, k:k + w] - c[k:k + h, :w] + c[:h, :w]) / (k * k)


def saliency(gray: np.ndarray) -> np.ndarray:
    """Centre-surround contrast (a fine-minus-coarse difference of box blurs) plus local edge
    energy, normalised to 0..1. Picks out the region that differs from its surroundings."""
    fine, coarse = _box(gray, 1), _box(gray, max(3, gray.shape[0] // 4))
    cs = np.abs(fine - coarse)
    gy, gx = np.gradient(_box(gray, 1))
    edges = _box(np.hypot(gx, gy), 3)
    s = _box(cs / (cs.max() + 1e-12) + 0.5 * edges / (edges.max() + 1e-12), 2)
    s -= s.min()
    return s / (s.max() + 1e-12)


def focus_point(image: Path | str | np.ndarray) -> tuple[float, float]:
    """(x, y) in 0..1 of the picture's centre of attention, kept away from the edges."""
    if isinstance(image, np.ndarray):
        g = image.astype(np.float64)
        if g.ndim == 3:
            g = g[..., :3].mean(axis=2)
    else:
        from PIL import Image
        with Image.open(image) as im:
            g = np.asarray(im.convert("L").resize((96, 54)), dtype=np.float64)
    if g.std() < 1e-6:
        return 0.5, 0.5
    s = saliency(g / 255.0 if g.max() > 1.5 else g)
    s = np.where(s >= np.quantile(s, 0.9), s, 0.0)  # only the strongest regions vote
    ys, xs = np.mgrid[0:s.shape[0], 0:s.shape[1]]
    w = s.sum()
    if w <= 0:
        return 0.5, 0.5
    cx, cy = (xs * s).sum() / w / (s.shape[1] - 1), (ys * s).sum() / w / (s.shape[0] - 1)
    fx = 0.5 + (cx - 0.5) * (1 - CENTRE_PULL)
    fy = 0.5 + (cy - 0.5) * (1 - CENTRE_PULL)
    lo, hi = LIMIT
    return round(float(np.clip(fx, lo, hi)), 3), round(float(np.clip(fy, lo, hi)), 3)
