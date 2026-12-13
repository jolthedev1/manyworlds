"""Frame-level visual checks on the rendered video (deterministic, no model needed).

- Slide detector: full-screen text on a flat background (what made v1 look like a deck).
  A frame is a slide when most of it is flat (after blurring away film grain) AND it carries
  many small edge components (letters). Footage, stand-in plates and graphics composited over
  media have texture across the frame, so they don't qualify.
- Dead-frame detector: near-empty or very dark frames, reported as runs.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass
class FrameStats:
    t: float
    luma: float          # mean, 0-255
    flat_share: float    # share of grid blocks with no structure
    text_marks: int      # small edge components (letter-like)
    slide: bool
    dead: bool


def sample_frames(video: Path, fps: float = 4.0, width: int = 480) -> list[tuple[float, np.ndarray]]:
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                            "-of", "csv=p=0", str(video)], capture_output=True, text=True, check=True)
    w0, h0 = map(int, probe.stdout.strip().split(",")[:2])
    h = int(round(h0 * width / w0 / 2) * 2)
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(video), "-vf", f"fps={fps},scale={width}:{h}",
                          "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True, check=True).stdout
    n = len(raw) // (width * h * 3)
    arr = np.frombuffer(raw[: n * width * h * 3], dtype=np.uint8).reshape(n, h, width, 3)
    return [(i / fps, arr[i]) for i in range(n)]


def analyse(img: np.ndarray, t: float = 0.0, *, grid: tuple[int, int] = (16, 9), flat_std: float = 3.5,
            slide_flat: float = 0.62, slide_marks: int = 12, dark_luma: float = 14.0) -> FrameStats:
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    luma = float(gray.mean())
    smooth = cv2.GaussianBlur(gray, (0, 0), 2.0)  # remove film grain before judging flatness
    h, w = gray.shape
    gx, gy = grid
    flat = 0
    for j in range(gy):
        for i in range(gx):
            blk = smooth[j * h // gy:(j + 1) * h // gy, i * w // gx:(i + 1) * w // gx]
            if blk.std() < flat_std:
                flat += 1
    flat_share = flat / (gx * gy)
    edges = cv2.Canny(smooth, 40, 120)
    n, _, stats, _ = cv2.connectedComponentsWithStats(edges, connectivity=8)
    small = int(sum(1 for k in range(1, n) if 4 <= stats[k, cv2.CC_STAT_AREA] <= 0.004 * h * w
                    and stats[k, cv2.CC_STAT_HEIGHT] <= h * 0.12))
    # many letters on a mostly flat frame, or a little (large) type on an almost entirely flat frame
    slide = (flat_share >= slide_flat and small >= slide_marks) or (flat_share >= 0.75 and small >= 3)
    dead = luma < dark_luma or (flat_share >= 0.93 and small <= 4)
    return FrameStats(round(t, 3), round(luma, 1), round(flat_share, 3), small, slide, dead)


def runs(flags: list[tuple[float, bool]], step: float) -> list[tuple[float, float]]:
    out, start = [], None
    for t, f in flags:
        if f and start is None:
            start = t
        elif not f and start is not None:
            out.append((start, t))
            start = None
    if start is not None:
        out.append((start, flags[-1][0] + step))
    return out


def scan(video: Path, fps: float = 4.0) -> dict:
    stats = [analyse(img, t) for t, img in sample_frames(video, fps)]
    step = 1 / fps
    dead_runs = runs([(s.t, s.dead) for s in stats], step)
    slide_runs = runs([(s.t, s.slide) for s in stats], step)
    return {
        "frames": stats,
        "slide_share": round(sum(s.slide for s in stats) / max(1, len(stats)), 3),
        "slide_runs": slide_runs,
        "dead_runs": dead_runs,
        "longest_dead_s": round(max((b - a for a, b in dead_runs), default=0.0), 2),
    }
