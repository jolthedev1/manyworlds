"""Which part of a sourced clip to use.

Stock and archive clips often open on a leader or a slate, contain an internal cut, or drift out of
focus. We sample the clip at a few frames per second (tiny greyscale frames, one ffmpeg call), then
score every window as long as the beat: sharp, steady-but-alive motion, no hard cut inside it, away
from the first and last moments. With a vision model, the top windows' middle frames could also be
judged against the beat's subject; the cheap pass already removes the common failures.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np

W, H = 96, 54


@dataclass
class Window:
    start: float
    score: float
    sharpness: float
    motion: float
    has_cut: bool
    why: str


def probe_duration(path: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
                       capture_output=True, text=True)
    try:
        return float(json.loads(r.stdout)["format"]["duration"])
    except (KeyError, ValueError):
        return 0.0


def sample_frames(path: Path, fps: float = 4.0, max_seconds: float = 120.0) -> np.ndarray:
    r = subprocess.run(["ffmpeg", "-v", "error", "-t", f"{max_seconds}", "-i", str(path), "-vf",
                        f"fps={fps},scale={W}:{H},format=gray", "-f", "rawvideo", "-"], capture_output=True)
    buf = np.frombuffer(r.stdout, dtype=np.uint8)
    n = buf.size // (W * H)
    return buf[: n * W * H].reshape(n, H, W).astype(np.float32)


def frame_stats(frames: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Per-frame sharpness (gradient energy) and motion (mean abs difference from the previous frame)."""
    gy, gx = np.gradient(frames, axis=(1, 2))
    sharp = np.sqrt(gx ** 2 + gy ** 2).mean(axis=(1, 2))
    diff = np.zeros(len(frames))
    if len(frames) > 1:
        diff[1:] = np.abs(frames[1:] - frames[:-1]).mean(axis=(1, 2))
    return sharp, diff


def best_window(path: Path, seconds: float, *, fps: float = 4.0) -> Window:
    dur = probe_duration(path)
    need = seconds + 0.5
    if not dur or dur <= need:
        return Window(0.0, 0.0, 0.0, 0.0, False, "clip shorter than the beat: used whole (looped)")
    frames = sample_frames(path, fps)
    if len(frames) < 3:
        return Window(min(dur * 0.15, dur - need), 0.0, 0.0, 0.0, False, "could not sample frames")
    sharp, diff = frame_stats(frames)
    cut_thresh = max(18.0, float(np.median(diff[1:]) * 6 + 4))
    cuts = diff > cut_thresh
    span = max(1, int(round(need * fps)))
    s_norm = sharp / (sharp.max() + 1e-6)
    best = None
    for i in range(0, max(1, len(frames) - span + 1)):
        j = i + span
        t0 = i / fps
        win_cut = bool(cuts[i + 1:j].any())
        motion = float(np.median(diff[i + 1:j])) if j - i > 1 else 0.0
        # alive but steady: some motion is good; shaky/whip pans are not
        m_score = 1.0 - min(1.0, abs(motion - 3.0) / 9.0)
        edge = 0.15 if (t0 < dur * 0.06 or t0 + need > dur * 0.97) else 0.0
        score = 0.55 * float(s_norm[i:j].mean()) + 0.35 * m_score - (0.6 if win_cut else 0.0) - edge
        if best is None or score > best.score:
            best = Window(round(t0, 2), round(score, 3), round(float(sharp[i:j].mean()), 2), round(motion, 2), win_cut,
                          "")
    best.why = (f"window at {best.start:.1f}s of {dur:.1f}s: sharpness {best.sharpness}, motion {best.motion}"
                + ("; contains a cut (no clean window)" if best.has_cut else "; no internal cut"))
    return best
