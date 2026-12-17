"""The delivery mix: voice on top, score under it, effects on the picture, mastered for YouTube.

Done in numpy rather than an ffmpeg filter graph because every move here is planned from the story and
must be exact to the sample:

- **Look-ahead ducking.** The music is pulled down *before* each phrase (80 ms look-ahead), held while the
  narrator speaks and released in the gaps, so music swells in the pauses and never fights a word. The
  depth is `duck_db` (broadband) plus an extra `carve_db` cut in the voice band (300 Hz - 4 kHz) of the
  music only, so the score keeps its low end and air under speech instead of just getting quieter.
- **Drop-outs and hits** are already in the fitted cues (`fit.render_cue`); the impacts sit on the SFX bus,
  aligned to the reveal word onset.
- **SFX bus** ducked lightly (`sfx_duck_db`) under speech; risers and impacts are exempt (they land in
  the silence the drop-out makes).
- **Room tone** under everything, so a drop-out is never digital zero.
- **Master** (`loudness.master`): integrated -14 LUFS, true peak -1.5 dBTP.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy import signal

from . import aio
from .loudness import TARGET_LUFS, TRUE_PEAK_DB, integrated_lufs, master
from .place import Placement
from .sfx import SfxKit

SR = aio.SR


@dataclass
class MixSettings:
    music_rel_lu: float = -7.0      # score loudness against the voice, before ducking (LU)
    duck_db: float = -9.0           # broadband dip under speech
    carve_db: float = -6.0          # extra voice-band dip under speech
    lookahead: float = 0.08
    attack: float = 0.06
    release: float = 0.45
    sfx_db: float = 0.0
    sfx_duck_db: float = -4.0
    room_db: float = -52.0
    lufs: float = TARGET_LUFS
    true_peak: float = TRUE_PEAK_DB
    end_fade: float = 1.5


@dataclass
class MixResult:
    mix: np.ndarray
    buses: dict[str, np.ndarray]
    report: dict = field(default_factory=dict)


def speech_envelope(vo: np.ndarray, *, threshold_db: float = -38.0, hold: float = 0.18) -> np.ndarray:
    """0..1 per sample: 1 while the narrator speaks (10 ms RMS above threshold relative to the VO's peak
    level, with a short hold so syllable gaps don't pump)."""
    m = vo.mean(axis=1) if vo.ndim == 2 else vo
    n = int(0.01 * SR)
    k = int(np.ceil(len(m) / n))
    mm = np.pad(m, (0, k * n - len(m)))
    rms = np.sqrt((mm.reshape(k, n) ** 2).mean(axis=1)) + 1e-9
    ref = np.percentile(rms, 99)
    on = (20 * np.log10(rms / ref) > threshold_db).astype(float)
    h = int(hold / 0.01)
    if h > 0:
        from scipy.ndimage import maximum_filter1d
        on = maximum_filter1d(on, size=2 * h + 1)
    return np.repeat(on, n)[: len(m)]


def duck_gain(active: np.ndarray, depth_db: float, *, lookahead: float, attack: float, release: float) -> np.ndarray:
    """Gain curve (linear) that falls to `depth_db` ahead of speech and recovers after it."""
    step = 64
    a = active[::step]
    la = int(lookahead * SR / step)
    if la > 0:
        a = np.concatenate([a[la:], np.zeros(la)])  # see the future: the dip starts before the word
    # asymmetric one-pole on the control signal
    ca = np.exp(-step / (attack * SR))
    cr = np.exp(-step / (release * SR))
    y = np.empty_like(a)
    cur = 0.0
    for i, v in enumerate(a):
        c = ca if v > cur else cr
        cur = v + (cur - v) * c
        y[i] = cur
    g = 10 ** (depth_db * y / 20)
    return np.interp(np.arange(len(active)), np.arange(len(y)) * step, g)


def _voice_band(x: np.ndarray) -> np.ndarray:
    sos = signal.butter(2, [300, 4000], btype="band", fs=SR, output="sos")
    return signal.sosfiltfilt(sos, x, axis=0)


def build_mix(vo: np.ndarray, music: list[tuple[np.ndarray, float]], sfx: list[Placement], kit: SfxKit,
              duration: float, settings: MixSettings | None = None) -> MixResult:
    """`vo` (n,2) at 48 kHz starting at 0; `music` is [(audio (n,2), start seconds)] from the fitted cues;
    `sfx` the placements. Returns the mastered mix, the pre-master buses and a report."""
    s = settings or MixSettings()
    n = int(round(duration * SR))
    vo2 = np.zeros((n, 2))
    vo2[: min(n, len(vo))] = vo[:n]
    active = speech_envelope(vo2)
    # music bus
    mus = np.zeros((n, 2))
    for audio, at in music:
        aio.place(mus, audio, at)
    if np.any(mus):
        # level the score against the voice by loudness, not by peak: generated takes differ a lot
        vo_l = integrated_lufs(vo2, SR)
        mus *= 10 ** ((vo_l + s.music_rel_lu - integrated_lufs(mus, SR)) / 20)
    g = duck_gain(active, s.duck_db, lookahead=s.lookahead, attack=s.attack, release=s.release)
    gc = duck_gain(active, s.carve_db, lookahead=s.lookahead, attack=s.attack, release=s.release)
    band = _voice_band(mus)
    mus_d = (mus + band * (gc[:, None] - 1.0)) * g[:, None]
    # sfx bus
    fx = np.zeros((n, 2))
    fx_exempt = np.zeros((n, 2))
    for p in sfx:
        kw = {"seconds": p.seconds} if p.seconds else {}
        clip = kit.get(p.kind, seed=p.seed, **kw)
        at = p.at
        if p.kind == "riser" and p.seconds:  # the riser's end is the target, whatever the clip's length
            at = p.at + p.seconds - len(clip) / SR
        aio.place(fx_exempt if p.kind in ("impact", "riser", "sub_drop") else fx, clip, at, p.gain_db + s.sfx_db)
    gs = duck_gain(active, s.sfx_duck_db, lookahead=0.03, attack=0.03, release=0.3)
    fx_d = fx * gs[:, None] + fx_exempt
    # room tone: pink-ish noise, constant, under everything
    rng = np.random.default_rng(7)
    w = rng.normal(0, 1, (n, 2))
    room = signal.sosfilt(signal.butter(1, 400, btype="low", fs=SR, output="sos"), w, axis=0)
    room = room / (np.sqrt(np.mean(room ** 2)) + 1e-12) * 10 ** (s.room_db / 20)
    pre = vo2 + mus_d + fx_d + room
    if s.end_fade > 0:
        k = int(s.end_fade * SR)
        pre[-k:] *= np.linspace(1, 0, k)[:, None] ** 2
    mixed, rep = master(pre, SR, lufs=s.lufs, true_peak=s.true_peak)
    rep["music_lufs_pre"] = round(integrated_lufs(mus_d, SR), 2) if np.any(mus_d) else None
    rep["vo_lufs_pre"] = round(integrated_lufs(vo2, SR), 2)
    return MixResult(mixed, {"vo": vo2, "music": mus_d, "sfx": fx_d, "music_raw": mus}, rep)
