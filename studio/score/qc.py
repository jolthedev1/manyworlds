"""Listening proxies for music and the final mix, numpy only.

Nobody on the pipeline can listen, so a cue is judged by what can be measured about how it will sound:

- level: integrated loudness, true peak, loudness range (LRA), crest factor;
- tone: share of energy per band (sub, low, low-mid, presence, air), spectral centroid, stereo width;
- time: tempo and beat strength (onset autocorrelation), tempo drift against the requested bpm;
- harmony: key by chroma + Krumhansl-Kessler profiles, with a confidence, against the requested key;
- shape: short-term loudness over the cue (does it go somewhere, or sit flat?), section changes
  (novelty peaks), and "loopiness" (how alike its bars are: 1.0 is a copy-pasted loop);
- risks: vocal likelihood (syllable-rate modulation in the voice band), hiss, clipping, dead air.

`judge_cue()` turns these into flags and a verdict. Generic AI muzak has a signature: a flat loudness
contour, a bright mid-heavy spectrum with no low end, bars that are nearly identical, and a weak pulse.
The thresholds below came from measuring generated takes against each other (docs/research/MUSIC_SFX.md);
treat them as a gate for "obviously wrong", not as taste.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from scipy import signal

from .loudness import integrated_lufs, loudness_range, short_term_lufs, true_peak_db

PITCHES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
_FLAT = {"Db": "C#", "Eb": "D#", "Gb": "F#", "Ab": "G#", "Bb": "A#", "Cb": "B", "Fb": "E"}
# Krumhansl-Kessler key profiles
KK_MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
KK_MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
BANDS = [("sub", 20, 60), ("low", 60, 250), ("low_mid", 250, 2000), ("presence", 2000, 6000), ("air", 6000, 16000)]


def parse_key(key: str) -> tuple[int, str] | None:
    """'D minor' / 'Dm' / 'F# major' / 'Bb' -> (pitch class, 'major'|'minor')."""
    if not key:
        return None
    k = key.strip().replace("♯", "#").replace("♭", "b")
    root = k[:2] if len(k) > 1 and k[1] in "#b" else k[:1]
    rest = k[len(root):].strip().lower()
    root = _FLAT.get(root[0].upper() + root[1:], root[0].upper() + root[1:])
    if root not in PITCHES:
        return None
    mode = "minor" if rest.startswith("m") and not rest.startswith("maj") else "major"
    return PITCHES.index(root), mode


# conventional spelling: flats for the flat keys (Bb major, not A# major; F minor's relative is Ab major)
_FLAT_MAJOR = {1: "Db", 3: "Eb", 5: "F", 8: "Ab", 10: "Bb"}


def key_name(pc: int, mode: str) -> str:
    pc %= 12
    if mode == "major" and pc in _FLAT_MAJOR:
        return f"{_FLAT_MAJOR[pc]} major"
    if mode == "minor" and pc in (3, 10):  # Eb minor, Bb minor
        return f"{'Eb' if pc == 3 else 'Bb'} minor"
    return f"{PITCHES[pc]} {mode}"


def _stft_mag(x: np.ndarray, sr: int, n: int = 4096, hop: int = 1024) -> tuple[np.ndarray, np.ndarray]:
    if len(x) < n:
        x = np.pad(x, (0, n - len(x)))
    frames = np.lib.stride_tricks.sliding_window_view(x, n)[::hop]
    mag = np.abs(np.fft.rfft(frames * np.hanning(n), axis=1))
    return mag, np.fft.rfftfreq(n, 1 / sr)


def _chroma_from(mag: np.ndarray, f: np.ndarray) -> np.ndarray:
    sel = (f >= 55) & (f <= 2000)
    pc = (np.round(12 * np.log2(f[sel] / 440.0)) + 9) % 12
    m2 = mag[:, sel] ** 2
    C = np.stack([m2[:, pc == k].sum(axis=1) for k in range(12)], axis=1)
    return C / (C.sum(axis=1, keepdims=True) + 1e-12)


def chroma(x: np.ndarray, sr: int) -> np.ndarray:
    """(frames, 12) chroma from the 55 Hz - 2 kHz magnitude spectrum (log-frequency folding). A 16k-point
    FFT: at 4k points a bass note lands a semitone off and the key comes out wrong."""
    return _chroma_from(*_stft_mag(x, sr, 16384, 4096))


def estimate_key(x: np.ndarray, sr: int) -> tuple[str, float]:
    """(key name, confidence 0..1: correlation margin over the runner-up)."""
    c = chroma(x, sr).mean(axis=0)
    scores = []
    for pc in range(12):
        for mode, prof in (("major", KK_MAJOR), ("minor", KK_MINOR)):
            scores.append((float(np.corrcoef(np.roll(prof, pc), c)[0, 1]), pc, mode))
    scores.sort(reverse=True)
    best, second = scores[0], scores[1]
    return key_name(best[1], best[2]), round(max(0.0, best[0] - second[0]) * 5 + max(0.0, best[0]) * 0.5, 3)


def key_matches(found: str, wanted: str) -> bool:
    """Same key, or its relative major/minor (the profiles confuse the two often and they share notes)."""
    a, b = parse_key(found), parse_key(wanted)
    if not a or not b:
        return True
    if a == b:
        return True
    rel = (b[0] + 3) % 12 if b[1] == "minor" else (b[0] - 3) % 12
    return a[0] == rel and a[1] != b[1]


def _onset_env(x: np.ndarray, sr: int, hop: int = 512) -> tuple[np.ndarray, float]:
    n = 2048
    if len(x) < n:
        x = np.pad(x, (0, n - len(x)))
    frames = np.lib.stride_tricks.sliding_window_view(x, n)[::hop]
    mag = np.log1p(50 * np.abs(np.fft.rfft(frames * np.hanning(n), axis=1)))
    flux = np.maximum(0, np.diff(mag, axis=0)).sum(axis=1)
    flux = flux - np.convolve(flux, np.ones(16) / 16, mode="same")
    flux = np.maximum(flux, 0)
    return flux / (flux.max() + 1e-12), sr / hop


def tempo(x: np.ndarray, sr: int, lo: float = 55, hi: float = 190) -> tuple[float, float]:
    """(bpm, pulse strength 0..1: normalised autocorrelation at the beat period)."""
    env, fps = _onset_env(x, sr)
    e = env - env.mean()
    ac = np.correlate(e, e, mode="full")[len(e) - 1:]
    ac = ac / (ac[0] + 1e-12)
    a, b = int(fps * 60 / hi), min(len(ac) - 1, int(fps * 60 / lo))
    if b <= a + 2:
        return 0.0, 0.0
    lags = np.arange(a, b)
    prior = np.exp(-0.5 * (np.log2(60 * fps / lags / 110.0) / 1.0) ** 2)
    k = a + int(np.argmax(ac[a:b] * prior))
    return round(60 * fps / k, 1), round(float(max(0.0, ac[k])), 3)


def tempo_matches(found: float, wanted: float | None, tol: float = 0.06) -> bool:
    if not wanted or not found:
        return True
    return any(abs(found * m - wanted) / wanted <= tol for m in (0.5, 1.0, 2.0, 2 / 3, 1.5))


def bar_similarity(x: np.ndarray, sr: int, bpm: float, bars: int = 2) -> float:
    """Mean cosine similarity between consecutive `bars`-bar windows of chroma+band energy: ~1.0 is a
    loop pasted end to end; 0.6-0.9 is music that repeats with variation; low values are incoherent."""
    if not bpm:
        return float("nan")
    win = int(sr * 60 / bpm * 4 * bars)
    if len(x) < 2 * win:
        return float("nan")
    feats = []
    for i in range(0, len(x) - win + 1, win):
        seg = x[i:i + win]
        c = chroma(seg, sr).mean(axis=0)
        mag, f = _stft_mag(seg, sr, 2048, 2048)
        be = np.array([mag[:, (f >= lo) & (f < hi)].sum() for _, lo, hi in BANDS])
        be = be / (be.sum() + 1e-12)
        v = np.concatenate([c, be])
        feats.append(v / (np.linalg.norm(v) + 1e-12))
    sims = [float(np.dot(a, b)) for a, b in zip(feats, feats[1:], strict=False)]
    return round(float(np.mean(sims)), 4) if sims else float("nan")


def novelty_changes(x: np.ndarray, sr: int, min_gap: float = 4.0) -> list[float]:
    """Times (s) of section-like changes: peaks of a two-sided novelty on band energy + chroma."""
    hop = 4096
    mag, f = _stft_mag(x, sr, 16384, hop)
    if len(mag) < 8:
        return []
    be = np.stack([np.log1p(mag[:, (f >= lo) & (f < hi)].sum(axis=1)) for _, lo, hi in BANDS], axis=1)
    be = be / (np.linalg.norm(be, axis=1, keepdims=True) + 1e-9)
    feat = np.concatenate([be, _chroma_from(mag, f)], axis=1)
    fps = sr / hop
    w = max(2, int(2.0 * fps))
    nov = np.zeros(len(feat))
    for i in range(w, len(feat) - w):
        nov[i] = np.linalg.norm(feat[i:i + w].mean(axis=0) - feat[i - w:i].mean(axis=0))
    if nov.max() <= 0:
        return []
    peaks, _ = signal.find_peaks(nov, height=nov.mean() + 1.5 * nov.std(), distance=max(1, int(min_gap * fps)))
    return [round(p / fps, 2) for p in peaks]


def vocal_likelihood(x: np.ndarray, sr: int) -> float:
    """0..1: how much the 300-3400 Hz envelope moves at syllable rate (3-8 Hz) relative to its 0.5-20 Hz
    modulation, scaled. Singing and speech score high; pads, strings and pulses score low."""
    sos = signal.butter(4, [300, 3400], btype="band", fs=sr, output="sos")
    band = signal.sosfilt(sos, x)
    env = np.abs(signal.hilbert(band[: sr * 120])) if len(band) > sr else np.abs(band)
    env = signal.resample_poly(env, 1, sr // 100)  # 100 Hz envelope
    env = env - env.mean()
    if len(env) < 200:
        return 0.0
    spec = np.abs(np.fft.rfft(env * np.hanning(len(env)))) ** 2
    fm = np.fft.rfftfreq(len(env), 0.01)
    syl = spec[(fm >= 3) & (fm <= 8)].sum()
    tot = spec[(fm >= 0.5) & (fm <= 20)].sum() + 1e-12
    return round(float(np.clip((syl / tot - 0.25) / 0.35, 0, 1)), 3)


@dataclass
class MusicReport:
    seconds: float
    lufs: float
    true_peak: float
    lra: float
    crest_db: float
    bands: dict
    centroid_hz: float
    width: float
    bpm: float
    pulse: float
    key: str
    key_conf: float
    contour_range_lu: float
    contour_slope_lu_per_min: float
    loopiness: float
    changes: list[float]
    vocal: float
    hiss: float
    clipped: float
    dead_air_s: float
    flags: list[str] = field(default_factory=list)
    score: float = 0.0

    def as_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items()}


def analyse(x: np.ndarray, sr: int = 48000, *, bpm: float | None = None) -> MusicReport:
    """Measure a music clip ((n,) or (n, 2) float)."""
    x = np.asarray(x, dtype=np.float64)
    st = x if x.ndim == 2 else np.stack([x, x], axis=1)
    m = st.mean(axis=1)
    secs = len(m) / sr
    rms = float(np.sqrt(np.mean(m ** 2)) + 1e-12)
    mag, f = _stft_mag(m, sr, 4096, 2048)
    pw = (mag ** 2).sum(axis=0)
    tot = pw[(f >= 20) & (f < 16000)].sum() + 1e-12
    bands = {name: round(float(pw[(f >= lo) & (f < hi)].sum() / tot), 4) for name, lo, hi in BANDS}
    centroid = float((pw * f).sum() / (pw.sum() + 1e-12))
    side = (st[:, 0] - st[:, 1]) / 2
    width = float(np.sqrt(np.mean(side ** 2)) / (rms + 1e-12))
    found_bpm, pulse = tempo(m, sr)
    key, kc = estimate_key(m, sr)
    stl = short_term_lufs(st, sr, 1.0)
    stl = stl[stl > -60]
    rng = float(np.percentile(stl, 95) - np.percentile(stl, 5)) if len(stl) > 3 else 0.0
    slope = float(np.polyfit(np.arange(len(stl)) / 60.0, stl, 1)[0]) if len(stl) > 3 else 0.0
    hf = pw[(f >= 12000) & (f < 20000)].sum() / tot
    frame = int(0.3 * sr)
    k = len(m) // frame
    quiet = 0.0
    if k > 2:
        fr = np.sqrt((m[: k * frame].reshape(k, frame) ** 2).mean(axis=1))
        loud = np.flatnonzero(fr >= 10 ** (-60 / 20))
        # silence inside the cue only: a generated take often ends early and pads with silence,
        # which the fitter trims, so lead-in and tail silence are not dead air
        inner = fr[loud[0]:loud[-1] + 1] if len(loud) else fr[1:-1]
        quiet = float((inner < 10 ** (-60 / 20)).sum() * 0.3)
    return MusicReport(
        seconds=round(secs, 2), lufs=round(integrated_lufs(st, sr), 2), true_peak=round(true_peak_db(st, sr), 2),
        lra=round(loudness_range(st, sr), 2), crest_db=round(20 * math.log10(np.abs(m).max() / rms + 1e-12), 2),
        bands=bands, centroid_hz=round(centroid, 1), width=round(width, 3), bpm=found_bpm, pulse=pulse,
        key=key, key_conf=kc, contour_range_lu=round(rng, 2), contour_slope_lu_per_min=round(slope, 2),
        loopiness=bar_similarity(m, sr, bpm or found_bpm), changes=novelty_changes(m, sr), vocal=vocal_likelihood(m, sr),
        hiss=round(float(hf), 5), clipped=round(float(np.mean(np.abs(st) > 0.999)), 6), dead_air_s=round(quiet, 2))


def judge_cue(rep: MusicReport, *, bpm: float | None = None, key: str | None = None, wants_arc: bool = False,
              vocal_stem_share: float | None = None) -> MusicReport:
    """Flag a cue against its brief and against the muzak signature; sets `flags` and a 0..10 `score`.

    Vocals are judged from a source-separation stem when one is given (`vocal_stem_share`: the vocals
    stem's share of the cue's energy). The local `vocal` modulation number is too easily fooled by a
    pulsing 16th-note synth to gate on (it is reported, not flagged)."""
    flags = []
    if vocal_stem_share is not None and vocal_stem_share > 0.12:
        flags.append(f"vocals: {vocal_stem_share:.0%} of the energy is in the vocal stem (a singer/choir under narration)")
    if bpm and not tempo_matches(rep.bpm, bpm):
        flags.append(f"tempo {rep.bpm} vs brief {bpm}")
    if key and not key_matches(rep.key, key):
        flags.append(f"key {rep.key} vs brief {key}")
    if rep.bands["sub"] + rep.bands["low"] < 0.12:
        flags.append("thin: almost no low end (reads as cheap)")
    if rep.bands["presence"] + rep.bands["air"] > 0.35:
        flags.append("harsh/bright: competes with the voice band")
    if not math.isnan(rep.loopiness) and rep.loopiness > 0.985:
        flags.append(f"loop-pasted: consecutive bars {rep.loopiness:.3f} alike")
    if wants_arc and rep.contour_range_lu < 3.0:
        flags.append(f"flat contour ({rep.contour_range_lu} LU): goes nowhere")
    if rep.pulse < 0.08 and wants_arc:
        flags.append(f"weak pulse ({rep.pulse})")
    if rep.hiss > 0.02:
        flags.append(f"hiss/artefacts above 12 kHz ({rep.hiss:.3f})")
    if rep.clipped > 1e-4:
        flags.append("clipped")
    if rep.dead_air_s > 1.0:
        flags.append(f"{rep.dead_air_s:.1f}s of dead air inside the cue")
    rep.flags = flags
    s = 10.0 - 2.0 * len(flags)
    s += min(1.0, rep.contour_range_lu / 8.0) + min(1.0, rep.pulse * 3)
    rep.score = round(max(0.0, min(10.0, s)), 2)
    return rep


# ---------------------------------------------------------------- the final mix

def alignment_report(hits: list[float], targets: list[float], tol: float = 0.05) -> dict:
    """How well hit onsets land on their targets (reveal word onsets, land frames): each target's
    nearest hit and the offset."""
    out = []
    for t in targets:
        if not hits:
            out.append(None)
            continue
        h = min(hits, key=lambda v: abs(v - t))
        out.append(round(h - t, 3))
    ok = [o for o in out if o is not None and abs(o) <= tol]
    return {"targets": len(targets), "aligned": len(ok), "offsets": out,
            "max_abs_ms": round(1000 * max((abs(o) for o in out if o is not None), default=0.0), 1)}


def detect_onsets(x: np.ndarray, sr: int, *, min_gap: float = 0.08, thresh: float = 0.3) -> list[float]:
    """Onset times (s) from the spectral-flux envelope (512-sample hop): used to check that a placed
    hit is really in the bus where the plan says it is."""
    env, fps = _onset_env(np.asarray(x, dtype=np.float64), sr)
    peaks, _ = signal.find_peaks(env, height=thresh, distance=max(1, int(min_gap * fps)))
    return [round((p * 512 + 1024) / sr, 3) for p in peaks]


def voice_masking(vo: np.ndarray, music: np.ndarray, sr: int) -> dict:
    """Speech-to-music ratio in the voice band (300 Hz - 4 kHz) while the narrator speaks: the number a
    mix engineer watches. Under 12 dB the music starts to fight the words; 15-25 dB is the documentary range."""
    sos = signal.butter(4, [300, 4000], btype="band", fs=sr, output="sos")
    v = signal.sosfilt(sos, vo if vo.ndim == 1 else vo.mean(axis=1))
    mu = signal.sosfilt(sos, music if music.ndim == 1 else music.mean(axis=1))
    n = int(0.1 * sr)
    k = min(len(v), len(mu)) // n
    ve = np.sqrt((v[: k * n].reshape(k, n) ** 2).mean(axis=1)) + 1e-9
    me = np.sqrt((mu[: k * n].reshape(k, n) ** 2).mean(axis=1)) + 1e-9
    speaking = ve > ve.max() * 10 ** (-30 / 20)
    if not speaking.any():
        return {"median_db": float("nan"), "p10_db": float("nan")}
    r = 20 * np.log10(ve[speaking] / me[speaking])
    return {"median_db": round(float(np.median(r)), 1), "p10_db": round(float(np.percentile(r, 10)), 1),
            "share_under_12db": round(float(np.mean(r < 12)), 3)}
