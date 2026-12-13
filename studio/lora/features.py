"""Cheap local image descriptors (no model weights): a style vector and a structure vector.

style_vector: palette (Lab histogram), saturation, contrast, edge density and orientation, fine
texture energy. It is a proxy for a learned style descriptor (CSD/DINO), good enough to catch a
drifting palette, a collapsed look or a different medium, and free. The vision judge (when
credentials exist) is the real arbiter.

structure_vector: a tiny grayscale layout, used to measure content/composition diversity and to
detect memorised near-copies of training images.
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np


def _load(path: Path | str | np.ndarray, side: int = 256) -> np.ndarray:
    """Read (or take an already-decoded BGR array) and shrink so the long side is `side`."""
    img = path if isinstance(path, np.ndarray) else cv2.imread(str(path))
    if img is None:
        raise ValueError(f"unreadable image {path}")
    h, w = img.shape[:2]
    s = side / max(h, w)
    return cv2.resize(img, (max(8, int(w * s)), max(8, int(h * s))), interpolation=cv2.INTER_AREA)


def style_vector(path: Path | str | np.ndarray) -> np.ndarray:
    img = _load(path)
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    hist = cv2.calcHist([lab], [0, 1, 2], None, [4, 6, 6], [0, 256, 0, 256, 0, 256]).flatten()
    hist = hist / (hist.sum() + 1e-9)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    sat = hsv[..., 1] / 255.0
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    gx, gy = cv2.Sobel(gray, cv2.CV_32F, 1, 0), cv2.Sobel(gray, cv2.CV_32F, 0, 1)
    mag = np.hypot(gx, gy)
    edges = mag > 0.25
    ang = (np.arctan2(gy, gx)[edges] % np.pi)
    ori = np.histogram(ang, bins=6, range=(0, np.pi))[0].astype(np.float32)
    ori = ori / (ori.sum() + 1e-9)
    hf = gray - cv2.GaussianBlur(gray, (0, 0), 1.5)
    scalars = np.array([sat.mean(), sat.std(), gray.std(), edges.mean() * 4, np.abs(hf).mean() * 10,
                        float((gray > 0.85).mean()), float((gray < 0.15).mean())], dtype=np.float32)
    return np.concatenate([np.sqrt(hist) * 1.5, ori * 0.8, scalars])


def structure_vector(path: Path | str | np.ndarray) -> np.ndarray:
    g = cv2.cvtColor(_load(path, 64), cv2.COLOR_BGR2GRAY)
    g = cv2.resize(g, (16, 16), interpolation=cv2.INTER_AREA).astype(np.float32).flatten()
    g = g - g.mean()
    return g / (np.linalg.norm(g) + 1e-9)


def cos(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.dot(a, b) / ((np.linalg.norm(a) * np.linalg.norm(b)) or 1.0))


def style_similarity(vecs: list[np.ndarray], ref: list[np.ndarray]) -> list[float]:
    """Similarity of each vector to the reference set, 0..1, calibrated so the reference set's own
    spread maps to ~0.8-1.0."""
    if not ref:
        return [0.0] * len(vecs)
    c = np.mean(ref, axis=0)
    ref_d = np.array([np.linalg.norm(r - c) for r in ref])
    # z = distance in units of the reference set's own radius; with few refs the radius is
    # under-estimated, so inflate it (sqrt(n/(n-1))-style correction plus a floor)
    n = len(ref)
    radius = max(float(ref_d.mean() + ref_d.std()) * (1 + 1 / max(1, n - 1)), 1e-3)
    out = []
    for v in vecs:
        z = float(np.linalg.norm(v - c)) / radius
        out.append(max(0.0, 1.0 - 0.15 * z) if z <= 1 else max(0.0, 0.85 - 0.3 * (z - 1)))
    return out


def sharpness(path: Path | str | np.ndarray) -> float:
    g = cv2.cvtColor(_load(path, 512), cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(g, cv2.CV_64F).var())
