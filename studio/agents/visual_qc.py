"""Visual QC for single assets: cheap, deterministic checks that run on every asset.

A vision-language model check (artifacts, hands and text, off-style, matches the beat
intent) plugs in through `vlm_check` once a VLM provider is configured; until then
those checks are reported as not run, never as passed.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

import cv2
import numpy as np

from ..schemas.qc import AssetQC


def dhash(img: np.ndarray, size: int = 8) -> int:
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    g = cv2.resize(g, (size + 1, size), interpolation=cv2.INTER_AREA)
    bits = (g[:, 1:] > g[:, :-1]).flatten()
    return int("".join("1" if b else "0" for b in bits), 2)


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def check_still(beat_id: str, path: Path, *, min_w: int = 1600, min_h: int = 900, seen_hashes: dict[str, int],
                intent: str = "", vlm_check: Callable[[Path, str], tuple[bool, list[str]]] | None = None) -> AssetQC:
    img = cv2.imread(str(path))
    if img is None:
        return AssetQC(beat_id=beat_id, passed=False, reasons=["unreadable image"])
    reasons, checks = [], {}
    h, w = img.shape[:2]
    checks["width"], checks["height"] = w, h
    if w < min_w or h < min_h:
        reasons.append(f"too small: {w}x{h}")
    std = float(img.std())
    checks["pixel_std"] = std
    if std < 8:
        reasons.append("near-blank image")
    sharp = float(cv2.Laplacian(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var())
    checks["sharpness"] = sharp
    if sharp < 5:
        reasons.append("very blurry")
    hsh = dhash(img)
    for other_id, other in seen_hashes.items():
        if other_id != beat_id and hamming(hsh, other) <= 4:
            reasons.append(f"near-duplicate of {other_id}")
            break
    seen_hashes[beat_id] = hsh
    if vlm_check is not None:
        ok, why = vlm_check(path, intent)
        checks["vlm_pass"] = float(ok)
        if not ok:
            reasons += why
    else:
        checks["vlm_pass"] = -1.0  # not run
    return AssetQC(beat_id=beat_id, passed=not reasons, reasons=reasons, checks=checks)
