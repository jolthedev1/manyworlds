"""Sound-effect kit: small, tasteful, in key.

Three sources, one interface (`kit.get(kind, seed=...) -> (n, 2) float at 48 kHz`):

1. **Procedural designs** (numpy, below): UI-scale sounds where synthesis beats samples because they
   must be exact and quiet: count-up ticks, number pops, a settle "ding" in the episode's key, lower-third
   blips, map-line zips, whooshes with a stereo sweep, risers that stop dead on the reveal, and a
   layered impact (sub boom + transient + a tonal stab on the cue's root + a short room).
2. **Stable Audio 3 small-sfx** takes (Stability Community License) for organic foley: paper, page
   turns, marker strokes. Generated once on CPU and kept in the kit folder with a sidecar.
3. **CC0 files** dropped in the kit folder with a licence sidecar (same rule as the music library).

`SfxKit(root)` looks in `root/<kind>/*.wav` first (sidecar `.json` with `license` required), then falls
back to the procedural design. Every design is deterministic for a seed.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from scipy import signal

from . import aio

SR = aio.SR


def _rng(kind: str, seed: int) -> np.random.Generator:
    return np.random.default_rng(sum(map(ord, kind)) * 7919 + seed)


def _t(sec: float) -> np.ndarray:
    return np.arange(int(round(sec * SR))) / SR


def _bp(x: np.ndarray, lo: float, hi: float, order: int = 2) -> np.ndarray:
    sos = signal.butter(order, [max(10, lo), min(hi, SR / 2 - 100)], btype="band", fs=SR, output="sos")
    return signal.sosfilt(sos, x)


def _hp(x: np.ndarray, f: float) -> np.ndarray:
    return signal.sosfilt(signal.butter(2, f, btype="high", fs=SR, output="sos"), x)


def _lp(x: np.ndarray, f: float) -> np.ndarray:
    return signal.sosfilt(signal.butter(2, f, btype="low", fs=SR, output="sos"), x)


def _norm(x: np.ndarray, peak: float = 0.9) -> np.ndarray:
    return x / (np.abs(x).max() + 1e-12) * peak


def _stereo(x: np.ndarray, pan: np.ndarray | float = 0.0, width: float = 0.0, seed: int = 0) -> np.ndarray:
    """Equal-power pan (-1..1, per sample allowed) with optional decorrelated width."""
    pan = np.broadcast_to(np.asarray(pan, dtype=float), x.shape)
    a = (pan + 1) * math.pi / 4
    L, R = x * np.cos(a), x * np.sin(a)
    if width > 0:
        d = int(0.011 * SR)
        R = (1 - width) * R + width * np.concatenate([np.zeros(d), R[:-d]]) if len(R) > d else R
    return np.stack([L, R], axis=1)


def room(x: np.ndarray, seconds: float = 0.9, mix: float = 0.18, seed: int = 0, bright: float = 4000) -> np.ndarray:
    """A small, dark room: convolution with exponentially decaying stereo noise."""
    rng = np.random.default_rng(seed + 99)
    t = _t(seconds)
    ir = rng.normal(0, 1, (len(t), 2)) * np.exp(-t * 6.9 / seconds)[:, None]
    ir = np.stack([_lp(ir[:, 0], bright), _lp(ir[:, 1], bright)], axis=1)
    ir /= np.sqrt((ir ** 2).sum(axis=0, keepdims=True)) + 1e-12
    x2 = x if x.ndim == 2 else np.stack([x, x], axis=1)
    wet = np.stack([signal.fftconvolve(x2[:, c], ir[:, c])[: len(x2) + len(t)] for c in range(2)], axis=1)
    dry = np.pad(x2, ((0, len(wet) - len(x2)), (0, 0)))
    return dry * (1 - mix) + wet * mix * 1.5


def note_hz(key: str, octave: int = 2) -> float:
    from .qc import parse_key
    pk = parse_key(key) or (2, "minor")
    return 440.0 * 2 ** ((pk[0] - 9) / 12 + (octave - 4))


# ---------------------------------------------------------------- designs


def tick(seed: int = 0, pitch: float = 3200.0, sec: float = 0.05) -> np.ndarray:
    """One counter tick: a 2 ms filtered click with a faint metallic ping."""
    rng = _rng("tick", seed)
    t = _t(sec)
    click = _bp(rng.normal(0, 1, len(t)), pitch * 0.6, pitch * 2.2, 2) * np.exp(-t / 0.0018)
    ping = np.sin(2 * np.pi * pitch * 1.01 * t) * np.exp(-t / 0.008) * 0.25
    return _stereo(_norm(click + ping, 0.8), pan=rng.uniform(-0.15, 0.15))


def tick_roll(seconds: float, *, seed: int = 0, start_rate: float = 28.0, end_rate: float = 7.0,
              settle: bool = True, key: str = "D minor") -> np.ndarray:
    """Ticks for a count-up of `seconds`: fast, slowing as the digits settle (the counter eases out),
    falling slightly in level, then a soft settle tone on the final value."""
    n = int(seconds * SR)
    out = np.zeros((n + int(0.6 * SR), 2))
    t, k = 0.0, 0
    while t < seconds - 0.02:
        u = t / max(seconds, 1e-3)
        rate = start_rate + (end_rate - start_rate) * u ** 1.6
        g = 0.55 + 0.45 * (1 - u) * 0.5 + 0.2 * u
        tk = tick(seed + k, pitch=2900 + 500 * (k % 3 == 0))
        aio.place(out, tk * g, t)
        t += 1.0 / rate
        k += 1
    if settle:
        aio.place(out, ding(seed, key=key) * 0.6, seconds)
    return out


def pop(seed: int = 0, pitch: float = 420.0) -> np.ndarray:
    """A number landing: a soft wooden 'thock' (pitch-dropping sine + tiny click)."""
    rng = _rng("pop", seed)
    t = _t(0.25)
    f = pitch * (0.55 + 0.45 * np.exp(-t / 0.012))
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.045)
    click = _bp(rng.normal(0, 1, len(t)), 1500, 5000) * np.exp(-t / 0.0012) * 0.12
    sub = np.sin(2 * np.pi * pitch / 4 * t) * np.exp(-t / 0.06) * 0.5
    return _stereo(_norm(body + click + sub, 0.85))


def ding(seed: int = 0, key: str = "D minor", octave: int = 5) -> np.ndarray:
    """A soft settle tone on the key's root: a struck bell/celesta (inharmonic partials, fast decay)."""
    f0 = note_hz(key, octave)
    t = _t(1.2)
    x = sum(g * np.sin(2 * np.pi * f0 * r * t) * np.exp(-t / d)
            for r, g, d in [(1, 1.0, 0.45), (2.01, 0.35, 0.25), (3.0, 0.12, 0.15), (4.16, 0.1, 0.08)])
    x *= np.minimum(1, t / 0.002)
    return room(_stereo(_norm(x, 0.6), width=0.2), 0.8, 0.2, seed)[: len(t)]


def blip(seed: int = 0, key: str = "D minor") -> np.ndarray:
    """Lower-third / callout entrance: two quiet sine blips a fifth apart."""
    f0 = note_hz(key, 5)
    t = _t(0.18)
    a = np.sin(2 * np.pi * f0 * t) * np.exp(-t / 0.03) * np.minimum(1, t / 0.003)
    b = np.sin(2 * np.pi * f0 * 1.5 * t) * np.exp(-t / 0.04) * np.minimum(1, t / 0.003)
    x = np.zeros(len(t) + int(0.06 * SR))
    x[: len(t)] += a
    x[int(0.06 * SR):] += b * 0.8
    return _stereo(_norm(x, 0.5), width=0.1)


def whoosh(seed: int = 0, sec: float = 0.55, direction: float = 1.0, low: float = 220, high: float = 3200) -> np.ndarray:
    """A transition whoosh: noise through a band-pass that sweeps up then down, a bell envelope peaking
    just past the middle (the cut), and a left-to-right pan sweep."""
    rng = _rng("whoosh", seed)
    t = _t(sec)
    u = t / sec
    noise = rng.normal(0, 1, len(t))
    # time-varying band: process in short overlapping blocks
    block = 512
    out = np.zeros(len(t))
    win = np.hanning(2 * block)
    for i in range(0, len(t) - 2 * block, block):
        c = low * (high / low) ** (math.sin(math.pi * min(1.0, (i + block) / len(t))) ** 1.5)
        seg = _bp(noise[i:i + 2 * block], c * 0.5, c * 1.8, 2)
        out[i:i + 2 * block] += seg * win
    env = np.sin(np.pi * np.clip(u, 0, 1)) ** 2 * (0.6 + 0.4 * u)
    pan = direction * (u * 2 - 1) * 0.7
    return _stereo(_norm(out * env, 0.8), pan=pan)


def zip_line(seconds: float, seed: int = 0) -> np.ndarray:
    """A route line drawing on a map: a thin, rising filtered-noise zip across `seconds`."""
    rng = _rng("zip", seed)
    t = _t(seconds)
    u = t / max(seconds, 1e-3)
    tone = np.sin(2 * np.pi * np.cumsum(600 + 900 * u) / SR) * 0.15
    hiss = _bp(rng.normal(0, 1, len(t)), 2500, 7000) * 0.5
    env = np.minimum(1, t / 0.05) * np.minimum(1, (seconds - t) / 0.08) * (0.5 + 0.5 * u)
    return _stereo(_norm((tone + hiss) * env, 0.5), pan=(u * 2 - 1) * 0.5)


def riser(seconds: float = 2.4, seed: int = 0, key: str = "D minor") -> np.ndarray:
    """Into a reveal: reversed-cymbal noise swelling with a rising tone on the key's fifth, ending in a
    hard stop (the silence before the hit does the rest)."""
    rng = _rng("riser", seed)
    t = _t(seconds)
    u = t / seconds
    raw = rng.normal(0, 1, len(t))
    # reversed-cymbal colour: a low-pass that opens from ~600 Hz to ~7 kHz as it swells
    noise = np.zeros(len(t))
    block = 1024
    for i in range(0, len(t), block):
        cut = 600 * (12 ** min(1.0, (i + block / 2) / len(t)))
        seg = raw[max(0, i - 256):i + block]
        noise[i:i + block] = _bp(seg, 300, cut, 2)[-min(block, len(t) - i):]
    noise *= np.exp((u - 1) * 4.5)
    f = note_hz(key, 3) * 1.5 * 2 ** (u * 1.0)
    tone = (np.sin(2 * np.pi * np.cumsum(f) / SR) + 0.3 * np.sin(2 * np.pi * np.cumsum(2 * f) / SR)) * u ** 3 * 0.35
    x = noise * 0.7 + tone
    x[-int(0.012 * SR):] *= np.linspace(1, 0, int(0.012 * SR))
    return _stereo(_norm(x, 0.8), width=0.35)


def impact(seed: int = 0, key: str = "D minor", weight: float = 1.0) -> np.ndarray:
    """The reveal hit: a sub boom (55 -> 38 Hz), a dense transient, and a low minor stab on the key's
    root (piano-ish additive partials), through a short dark room."""
    rng = _rng("impact", seed)
    t = _t(2.2)
    f = 38 + 20 * np.exp(-t / 0.08)
    boom = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / (0.55 * weight)) * np.minimum(1, t / 0.002)
    trans = _bp(rng.normal(0, 1, len(t)), 150, 6000) * np.exp(-t / 0.018) * 0.6
    r = note_hz(key, 2)
    stab = np.zeros(len(t))
    for ratio in (1, 1.189, 1.498, 2.0, 2.378):  # root, minor third, fifth, octave, minor tenth
        for h, g in ((1, 1.0), (2, 0.4), (3, 0.18), (4, 0.08)):
            stab += g / (1 + 0.6 * ratio) * np.sin(2 * np.pi * r * ratio * h * 1.0005 ** h * t + rng.uniform(0, 6))
    stab *= np.exp(-t / 0.9) * np.minimum(1, t / 0.004) * 0.35
    x = _stereo(boom * 1.0 + trans, width=0.0) + _stereo(stab, width=0.3)
    y = room(x, 1.4, 0.12, seed, bright=3000)[: len(t)]
    return _norm(y, 0.9)


def sub_drop(seed: int = 0) -> np.ndarray:
    t = _t(1.8)
    f = 28 + 45 * np.exp(-t / 0.25)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.6) * np.minimum(1, t / 0.01)
    return _stereo(_norm(x, 0.9))


def paper(seed: int = 0, sec: float = 0.7) -> np.ndarray:
    """A sheet sliding onto a desk: band-limited friction noise with crinkle micro-transients, a soft
    landing at the end."""
    rng = _rng("paper", seed)
    t = _t(sec)
    u = t / sec
    friction = _bp(rng.normal(0, 1, len(t)), 900, 7000) * (np.sin(np.pi * u) ** 0.7) * 0.5
    crinkle = np.zeros(len(t))
    idx = rng.choice(len(t), size=int(40 * sec), replace=False)
    crinkle[idx] = rng.normal(0, 1, len(idx))
    crinkle = _bp(crinkle, 2000, 9000) * 3.0 * (0.3 + 0.7 * np.sin(np.pi * u))
    land = np.zeros(len(t))
    k = int(0.85 * len(t))
    land[k:] = _lp(rng.normal(0, 1, len(t) - k), 600) * np.exp(-(t[k:] - t[k]) / 0.03) * 1.2
    return room(_stereo(_norm(friction + crinkle + land, 0.6), pan=(u - 0.5) * 0.4, width=0.2), 0.4, 0.12, seed)[: len(t)]


def marker(seed: int = 0, sec: float = 0.45) -> np.ndarray:
    """A highlighter stroke: felt-on-paper friction with a slight squeak."""
    rng = _rng("marker", seed)
    t = _t(sec)
    u = t / sec
    fr = _bp(rng.normal(0, 1, len(t)), 1500, 6000) * (np.sin(np.pi * u) ** 0.5)
    sq = np.sin(2 * np.pi * np.cumsum(1800 + 300 * u) / SR) * 0.08 * np.sin(np.pi * u)
    return _stereo(_norm(fr + sq, 0.5), pan=(u - 0.5) * 0.6)


DESIGNS = {
    "tick": lambda seed, key: tick(seed),
    "pop": lambda seed, key: pop(seed),
    "ding": lambda seed, key: ding(seed, key),
    "blip": lambda seed, key: blip(seed, key),
    "whoosh": lambda seed, key: whoosh(seed),
    "riser": lambda seed, key: riser(2.4, seed, key),
    "impact": lambda seed, key: impact(seed, key),
    "hit": lambda seed, key: impact(seed, key),
    "sub_drop": lambda seed, key: sub_drop(seed),
    "paper": lambda seed, key: paper(seed),
    "marker": lambda seed, key: marker(seed),
}


class SfxKit:
    """Files first (root/<kind>/*.wav with a licence sidecar), then the procedural design."""

    def __init__(self, root: Path | str | None = None, key: str = "D minor", prefer_files: tuple[str, ...] = ("paper", "pageturn", "riser")):
        self.root = Path(root) if root else None
        self.key = key
        self.prefer_files = set(prefer_files)
        self.used: list[dict] = []
        self._turn: dict[str, int] = {}

    def files(self, kind: str) -> list[Path]:
        if not self.root or not (self.root / kind).is_dir():
            return []
        out = []
        for p in sorted((self.root / kind).glob("*.wav")):
            side = p.with_suffix(".json")
            if side.exists() and json.loads(side.read_text()).get("license"):
                out.append(p)
        return out

    def get(self, kind: str, seed: int = 0, **kw) -> np.ndarray:
        files = self.files(kind) if kind in self.prefer_files or kind not in DESIGNS else []
        if files:  # rotate through the variants in placement order: the same riser seven times is audible
            n = self._turn.get(kind, 0)
            self._turn[kind] = n + 1
            p = files[n % len(files)]
            rec = json.loads(p.with_suffix(".json").read_text())
            self.used.append({"kind": kind, "file": str(p), **rec})
            return aio.read(p)
        if kind == "tick_roll":
            return tick_roll(kw.get("seconds", 0.9), seed=seed, key=self.key)
        if kind == "riser":
            return riser(kw.get("seconds", 2.4), seed, self.key)
        if kind == "zip":
            return zip_line(kw.get("seconds", 1.2), seed)
        if kind not in DESIGNS:
            raise KeyError(f"no SFX design or file for '{kind}'")
        return DESIGNS[kind](seed, self.key)
