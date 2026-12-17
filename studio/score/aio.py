"""Stereo audio in and out at the mix rate (48 kHz float). Any format ffmpeg reads comes in; WAV goes
out as 24-bit PCM (or float). Kept separate from `providers.local.read_wav`, which is mono by design."""

from __future__ import annotations

import subprocess
import wave
from pathlib import Path

import numpy as np

SR = 48000


def read(path: Path | str, sr: int = SR, channels: int = 2) -> np.ndarray:
    """(n, channels) float32 at `sr`, decoded and resampled by ffmpeg (mono is duplicated)."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-acodec", "pcm_f32le",
                        "-ac", str(channels), "-ar", str(sr), "-"], capture_output=True, check=True)
    x = np.frombuffer(r.stdout, dtype=np.float32).reshape(-1, channels)
    return x.copy()


def write(path: Path | str, x: np.ndarray, sr: int = SR, bits: int = 24) -> Path:
    """Write (n,) or (n, ch) float audio as PCM WAV (16 or 24 bit), clipped to [-1, 1]."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    x = np.asarray(x, dtype=np.float64)
    if x.ndim == 1:
        x = x[:, None]
    x = np.clip(x, -1.0, 1.0 - 1e-9)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(x.shape[1])
        w.setframerate(sr)
        if bits == 16:
            w.setsampwidth(2)
            w.writeframes((x * 32767).astype("<i2").tobytes())
        else:
            w.setsampwidth(3)
            v = (x * 8388607).astype("<i4").reshape(-1)
            b = v.view(np.uint8).reshape(-1, 4)[:, :3]
            w.writeframes(b.tobytes())
    return path


def duration(path: Path | str) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def mono(x: np.ndarray) -> np.ndarray:
    return x.mean(axis=1) if x.ndim > 1 else x


def place(bus: np.ndarray, clip: np.ndarray, at: float, gain_db: float = 0.0, sr: int = SR) -> None:
    """Add `clip` into `bus` starting at `at` seconds (clipped to the bus), in place."""
    i0 = int(round(at * sr))
    if clip.ndim == 1 and bus.ndim == 2:
        clip = np.repeat(clip[:, None], bus.shape[1], axis=1)
    a = max(0, -i0)
    i0 = max(0, i0)
    k = min(len(clip) - a, len(bus) - i0)
    if k > 0:
        bus[i0:i0 + k] += clip[a:a + k] * (10 ** (gain_db / 20))
