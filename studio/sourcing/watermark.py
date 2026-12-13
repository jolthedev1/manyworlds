"""Watermark detector for sourced media (deterministic; the vision ranker double-checks, and also
looks for prominent brand logos, which pixels alone can't tell from scenery).

Two signatures of stock watermarks:
- tiled: the same semi-transparent mark repeated across the frame. The high-pass residual's
  autocorrelation then has strong off-centre peaks with a regular period.
- stamped: a cluster of small, low-saturation, high-contrast text strokes in a corner or the
  centre band (agency name, (c) credit, "SAMPLE").
Scores are 0-1; `flagged` uses thresholds calibrated on synthetic marks and real photos
(tests/test_sourcing.py). False positives only cost a candidate; the ranker sees the rest.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass
class WatermarkResult:
    tiled: float
    stamped: float
    flagged: bool
    where: str = ""


def _load(img) -> np.ndarray:
    if isinstance(img, (str, Path)):
        img = cv2.imread(str(img))
    if img is None:
        raise ValueError("unreadable image")
    h, w = img.shape[:2]
    s = 768 / w
    return cv2.resize(img, (768, max(64, int(h * s))), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)


def _strokes(bgr: np.ndarray) -> np.ndarray:
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    k = cv2.getStructuringElement(cv2.MORPH_RECT, (9, 9))
    tophat = cv2.morphologyEx(g, cv2.MORPH_TOPHAT, k)
    blackhat = cv2.morphologyEx(g, cv2.MORPH_BLACKHAT, k)
    return ((np.maximum(tophat, blackhat) > 14) & (hsv[..., 1] < 70)).astype(np.uint8)


def text_lines(bgr: np.ndarray, min_glyphs: int = 4) -> list[tuple[float, float, float, int]]:
    """Rows of glyph-sized strokes: (x0, x1, y, n). Dots and texture rarely chain into rows."""
    h, w = bgr.shape[:2]
    n, _, stats, cent = cv2.connectedComponentsWithStats(_strokes(bgr), 8)
    gl = [(stats[i], cent[i]) for i in range(1, n)
          if h * 0.018 <= stats[i][3] <= h * 0.09 and 2 <= stats[i][2] <= h * 0.09
          and 0.15 <= stats[i][4] / (stats[i][2] * stats[i][3]) <= 0.8]
    gl.sort(key=lambda g: g[0][0])
    used, lines = set(), []
    for i, (si, ci) in enumerate(gl):
        if i in used:
            continue
        chain, last = [i], (si, ci)
        for j in range(i + 1, len(gl)):
            sj, cj = gl[j]
            ls, lc = last
            gap = sj[0] - (ls[0] + ls[2])
            if gap > ls[3] * 1.2:
                if sj[0] > ls[0] + ls[2] + ls[3] * 3:
                    break
                continue
            if abs(cj[1] - lc[1]) < ls[3] * 0.35 and 0.6 < sj[3] / ls[3] < 1.6 and j not in used:
                chain.append(j)
                last = (sj, cj)
        if len(chain) >= min_glyphs:
            used.update(chain)
            xs = [gl[k][0][0] for k in chain] + [gl[k][0][0] + gl[k][0][2] for k in chain]
            lines.append((min(xs) / w, max(xs) / w, float(np.mean([gl[k][1][1] for k in chain])) / h, len(chain)))
    return lines


def tiled_score(bgr: np.ndarray) -> float:
    """Repeated text across the frame: several glyph rows in different thirds of the image."""
    lines = text_lines(bgr)
    if len(lines) < 3:
        return 0.0
    cells = {(min(2, int(x0 * 3)), min(2, int(y * 3))) for x0, _, y, _ in lines}
    return float(np.clip((len(lines) - 2) / 6, 0, 1) * np.clip((len(cells) - 1) / 4, 0, 1))


def stamped_score(bgr: np.ndarray) -> tuple[float, str]:
    h, w = bgr.shape[:2]
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    tophat = cv2.morphologyEx(g, cv2.MORPH_TOPHAT, cv2.getStructuringElement(cv2.MORPH_RECT, (9, 9)))
    blackhat = cv2.morphologyEx(g, cv2.MORPH_BLACKHAT, cv2.getStructuringElement(cv2.MORPH_RECT, (9, 9)))
    strokes = ((np.maximum(tophat, blackhat) > 40) & (hsv[..., 1] < 60)).astype(np.uint8)
    zones = {"top-left": (0, 0, .3, .2), "top-right": (.7, 0, 1, .2), "bottom-left": (0, .8, .3, 1),
             "bottom-right": (.7, .8, 1, 1), "centre": (.25, .38, .75, .62)}
    best, where = 0.0, ""
    total = strokes.mean() + 1e-6
    for name, (x0, y0, x1, y1) in zones.items():
        z = strokes[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]
        if z.size == 0:
            continue
        n, _, stats, _ = cv2.connectedComponentsWithStats(z, 8)
        glyphs = [s for s in stats[1:] if 2 <= s[3] <= h * 0.06 and 1 <= s[2] <= w * 0.05 and s[4] >= 3]
        if len(glyphs) < 5:
            continue
        ys = np.array([s[1] + s[3] / 2 for s in glyphs])
        # text sits on a line: many glyph centres share a row
        hist = np.bincount((ys / max(2, h * 0.02)).astype(int))
        aligned = hist.max() / len(glyphs)
        concentration = z.mean() / total  # strokes concentrated here vs the whole frame
        sc = float(np.clip(aligned * min(1.0, len(glyphs) / 12) * min(1.0, concentration / 2.5), 0, 1))
        if sc > best:
            best, where = sc, name
    return best, where


def detect(img, *, tiled_th: float = 0.55, stamped_th: float = 0.5) -> WatermarkResult:
    bgr = _load(img)
    t = tiled_score(bgr)
    s, where = stamped_score(bgr)
    return WatermarkResult(round(t, 3), round(s, 3), t >= tiled_th or s >= stamped_th,
                           "tiled" if t >= tiled_th else where if s >= stamped_th else "")
