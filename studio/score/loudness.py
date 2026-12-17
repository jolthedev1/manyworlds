"""Loudness and peaks in numpy: ITU-R BS.1770-4 integrated loudness (K-weighting, 400 ms blocks, absolute
and relative gates), short-term loudness, oversampled true peak, and a mastering stage that lands a mix on
a loudness target with a true-peak ceiling.

`master()` is what the delivery mix goes through: gain to the target, then a look-ahead true-peak limiter
(4x oversampled detection, smooth gain, no clipping), then a re-measure and a final trim so the result sits
on the target within a few hundredths of a dB. ffmpeg's `ebur128` filter agrees with these numbers to
about 0.1 LU (checked in tests against an ffmpeg measurement when ffmpeg is present).
"""

from __future__ import annotations

import math

import numpy as np
from scipy import signal

TARGET_LUFS = -14.0
TRUE_PEAK_DB = -1.5


def _as_2d(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, dtype=np.float64)
    return x[:, None] if x.ndim == 1 else x


def _k_filter(sr: int) -> tuple[np.ndarray, np.ndarray]:
    """BS.1770 K-weighting (high shelf + RLB high-pass) as one cascaded filter, for any sample rate."""
    # stage 1: high shelf (+4 dB above ~1.5 kHz)
    f0, G, Q = 1681.974450955533, 3.999843853973347, 0.7071752369554196
    K = math.tan(math.pi * f0 / sr)
    Vh = 10 ** (G / 20)
    Vb = Vh ** 0.4996667741545416
    a0 = 1 + K / Q + K * K
    b1 = [(Vh + Vb * K / Q + K * K) / a0, 2 * (K * K - Vh) / a0, (Vh - Vb * K / Q + K * K) / a0]
    a1 = [1.0, 2 * (K * K - 1) / a0, (1 - K / Q + K * K) / a0]
    # stage 2: RLB high-pass (~38 Hz)
    f0, Q = 38.13547087602444, 0.5003270373238773
    K = math.tan(math.pi * f0 / sr)
    a0 = 1 + K / Q + K * K
    b2 = [1.0, -2.0, 1.0]
    a2 = [1.0, 2 * (K * K - 1) / a0, (1 - K / Q + K * K) / a0]
    return np.convolve(b1, b2), np.convolve(a1, a2)


def _block_power(x: np.ndarray, sr: int, block: float, step: float) -> np.ndarray:
    """Mean-square K-weighted power per block, summed over channels (L/R weight 1)."""
    x = _as_2d(x)
    b, a = _k_filter(sr)
    y = signal.lfilter(b, a, x, axis=0)
    n, h = int(round(block * sr)), int(round(step * sr))
    if len(y) < n:
        return np.zeros(0)
    sq = np.cumsum(np.concatenate([np.zeros((1, y.shape[1])), y ** 2]), axis=0)
    starts = np.arange(0, len(y) - n + 1, h)
    return ((sq[starts + n] - sq[starts]) / n).sum(axis=1)


def _lufs(p: np.ndarray | float) -> np.ndarray | float:
    return -0.691 + 10 * np.log10(np.maximum(p, 1e-12))


def integrated_lufs(x: np.ndarray, sr: int) -> float:
    """Gated integrated loudness (LUFS). A mono signal is measured as one channel (as ffmpeg does)."""
    p = _block_power(x, sr, 0.4, 0.1)
    if not len(p):
        return -70.0
    p = p[_lufs(p) > -70.0]
    if not len(p):
        return -70.0
    rel = _lufs(p.mean()) - 10.0
    p = p[_lufs(p) > rel]
    return float(_lufs(p.mean())) if len(p) else -70.0


def short_term_lufs(x: np.ndarray, sr: int, step: float = 0.5) -> np.ndarray:
    """3 s short-term loudness every `step` seconds."""
    return _lufs(_block_power(x, sr, 3.0, step))


def loudness_range(x: np.ndarray, sr: int) -> float:
    """EBU R128 LRA (LU): spread of gated short-term loudness, 10th to 95th percentile."""
    st = short_term_lufs(x, sr, 0.1)
    st = st[st > -70]
    if not len(st):
        return 0.0
    st = st[st > 10 * np.log10(np.mean(10 ** (st / 10))) - 20]
    return float(np.percentile(st, 95) - np.percentile(st, 10)) if len(st) else 0.0


def true_peak_db(x: np.ndarray, sr: int, oversample: int = 4) -> float:
    """Peak of the 4x oversampled signal (dBTP)."""
    x = _as_2d(x)
    y = signal.resample_poly(x, oversample, 1, axis=0)
    return float(20 * np.log10(max(np.abs(y).max(), 1e-12)))


def limit(x: np.ndarray, sr: int, ceiling_db: float = TRUE_PEAK_DB, lookahead: float = 0.005,
          release: float = 0.08, oversample: int = 4, block: int = 16) -> np.ndarray:
    """Look-ahead peak limiter on the oversampled envelope: the gain falls ahead of each peak (so nothing
    exceeds the ceiling) and recovers with a smooth release. Transparent when nothing exceeds the ceiling.
    The gain is computed on `block`-sample frames (a 0.3 ms grid at 48 kHz) and interpolated."""
    from scipy.ndimage import minimum_filter1d
    x2 = _as_2d(x)
    n = len(x2)
    ceil = 10 ** (ceiling_db / 20) * 0.99  # margin for inter-block interpolation
    up = signal.resample_poly(x2, oversample, 1, axis=0)
    env = np.abs(up).max(axis=1)
    nb = int(math.ceil(n / block))
    env = np.pad(env, (0, nb * block * oversample - len(env)))[: nb * block * oversample]
    peak = env.reshape(nb, block * oversample).max(axis=1)
    need = np.minimum(1.0, ceil / np.maximum(peak, 1e-12))
    if need.min() >= 1.0:
        return np.asarray(x, dtype=np.float64).copy()
    la = max(1, int(round(lookahead * sr / block)))
    g = minimum_filter1d(need, size=2 * la + 1, mode="nearest")
    a = math.exp(-block / max(1.0, release * sr))
    out = np.empty_like(g)
    cur = 1.0
    for i, v in enumerate(g):
        cur = v if v < cur else v + (cur - v) * a
        out[i] = cur
    k = np.hanning(2 * la + 3)[1:-1]
    k /= k.sum()
    out = np.minimum(out, np.convolve(np.pad(out, la, mode="edge"), k, mode="valid"))
    t = (np.arange(nb) + 0.5) * block
    gain = np.interp(np.arange(n), t, out)
    # interpolation can sit a hair above a block's need at its edges: take the block minimum there too
    gain = np.minimum(gain, np.repeat(out, block)[:n])
    y = x2 * gain[:, None]
    return y[:, 0] if np.asarray(x).ndim == 1 else y


def master(x: np.ndarray, sr: int, *, lufs: float = TARGET_LUFS, true_peak: float = TRUE_PEAK_DB,
           passes: int = 6) -> tuple[np.ndarray, dict]:
    """Gain to `lufs`, true-peak limit to `true_peak`, re-measure, trim. Returns (audio, report)."""
    y = np.asarray(x, dtype=np.float64)
    before = integrated_lufs(y, sr)
    for _ in range(passes):
        cur = integrated_lufs(y, sr)
        y = y * 10 ** ((lufs - cur) / 20)
        y = limit(y, sr, true_peak)
        if abs(integrated_lufs(y, sr) - lufs) < 0.03:
            break
    rep = {"input_lufs": round(before, 2), "lufs": round(integrated_lufs(y, sr), 2),
           "true_peak_db": round(true_peak_db(y, sr), 2), "lra": round(loudness_range(y, sr), 1)}
    return y, rep
