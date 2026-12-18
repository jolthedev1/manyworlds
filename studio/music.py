"""Music director: a score that follows the edit.

The sound director (`sound.plan_sound`) decides *where* music plays (one mood per act). This
module decides *how* it plays, beat by beat:

- `analyse_track` reads a music file's tempo and downbeats (onset envelope + autocorrelation,
  numpy only), so licensed tracks can be cut on bar lines;
- `plan_score` turns a timed shot list into a `ScorePlan`: per act a mood and a bar grid fitted
  to the act's length, an intensity curve from each beat's energy, editorial purposes, role and
  act, a short drop-out (silence) right before every reveal or `hold` beat with a re-entry on the
  reveal, and a "button" (a cadence, or a stop when a drop-out follows) on every act end;
- `render_score` renders the plan: synthesized (test-grade, deterministic) with chord changes on
  the plan's bars, intensity mapped to layering and brightness, drop-outs as silence with short
  fades and buttons as a final chord with a decay; or, when a licensed library is configured, the
  library's track for the mood cut at downbeats and shaped by the same plan;
- `snap_cuts` nudges cuts inside fast (`high` energy) runs onto music beats, only within the
  silence between words;
- `LocalMusicLibrary` is the `MusicProvider` for a folder of licensed WAVs.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

import numpy as np

from .providers.base import GeneratedMedia, MusicProvider, ProviderNotConfigured
from .providers.local import SAMPLE_RATE, _rng, read_wav, write_wav
from .schemas.channel import ChannelBible
from .schemas.editorial import EditorialPurpose
from .schemas.shotlist import Act, Beat, BeatRole, Energy, Generation, ShotList
from .schemas.voice import WordAlignment

SR = SAMPLE_RATE

# mood -> chord roots (Hz, one chord per bar), third (ratio), colour tone (ratio), tempo (bpm)
MOODS: dict[str, dict] = {
    "tense": {"roots": [110.0, 103.83, 98.0, 103.83], "third": 1.189, "colour": 2.38, "bpm": 84.0},
    "curious": {"roots": [146.83, 130.81, 164.81, 123.47], "third": 1.189, "colour": 2.52, "bpm": 92.0},
    "reveal": {"roots": [98.0, 130.81, 116.54, 87.31], "third": 1.26, "colour": 2.38, "bpm": 72.0},
    "drive": {"roots": [110.0, 110.0, 130.81, 98.0], "third": 1.189, "colour": 2.52, "bpm": 112.0},
    "resolve": {"roots": [130.81, 174.61, 196.0, 130.81], "third": 1.26, "colour": 2.52, "bpm": 76.0},
}
DEFAULT_MOOD = "tense"
BEATS_PER_BAR = 4

# intensity model (0..1): energy sets the base, role/purpose/act/mood move it
ENERGY_BASE = {Energy.normal: 0.5, Energy.high: 0.75, Energy.hold: 0.35}
ROLE_DELTA = {BeatRole.hook: 0.1, BeatRole.setup: -0.05, BeatRole.context: -0.05, BeatRole.evidence: 0.0,
              BeatRole.escalation: 0.15, BeatRole.open_loop: 0.05, BeatRole.payoff: 0.2,
              BeatRole.transition: -0.1, BeatRole.outro: -0.15}
PURPOSE_DELTA = {EditorialPurpose.emotion: 0.05, EditorialPurpose.explain: -0.05, EditorialPurpose.evidence: 0.0,
                 EditorialPurpose.establish: -0.05, EditorialPurpose.reinforce: 0.05}
MOOD_DELTA = {"drive": 0.1, "resolve": -0.1, "curious": -0.05, "reveal": 0.05, "tense": 0.0}
BUILD_RISE = 0.25      # anticipation: intensity climbs this much across the beat
REVEAL_LIFT = 0.25     # re-entry on a reveal lands this much hotter, then settles
DROPOUT_MIN, DROPOUT_MAX = 0.4, 1.0


def section_moods(sl, script) -> int:
    """Give each act with no mood the `music` of the script section its first word falls in (the
    writer's intent), in place. Returns how many acts were filled. Explicit act moods are kept."""
    from .text import tokens
    spans, k = [], 0
    for sec in script.sections:
        n = sum(len(tokens(ln.text)) for ln in sec.lines)
        spans.append((k, k + n - 1, sec.music))
        k += n
    filled = 0
    for act in sl.acts:
        if act.music:
            continue
        mood = next((m for a, b, m in spans if a <= act.start_word <= b and m), None)
        if mood:
            act.music, filled = mood, filled + 1
    return filled


def act_mood(act: Act, bible: ChannelBible) -> str:
    """An act's mood: its own `music`, else the bible's mood for its stage (by id, then by name)."""
    stage = bible.sound.music_by_stage
    return (act.music or stage.get(act.id) or stage.get(act.name.lower().replace(" ", "_")) or DEFAULT_MOOD)


def is_reveal(b: Beat) -> bool:
    """Beats the music clears the air for: editorial reveals and `hold` beats."""
    return b.energy == Energy.hold or bool(b.editorial and EditorialPurpose.reveal in b.editorial.purposes)


# ---------------------------------------------------------------- track analysis

@dataclass
class MusicTrack:
    path: Path | None
    bpm: float
    downbeats: list[float]
    duration: float
    mood: str = ""
    intensity: float = 0.5
    beats: list[float] = field(default_factory=list)
    beats_per_bar: int = BEATS_PER_BAR
    license: str = ""
    record: dict = field(default_factory=dict)  # the track's licence record (source, creator, license_type ...)


def _onset_envelope(x: np.ndarray, sr: int, n: int = 1024, hop: int = 256) -> tuple[np.ndarray, float]:
    """Half-wave rectified log-spectral flux. Returns (envelope, frame rate)."""
    if len(x) < n:
        x = np.pad(x, (0, n - len(x)))
    frames = np.lib.stride_tricks.sliding_window_view(x, n)[::hop]
    mag = np.log1p(100 * np.abs(np.fft.rfft(frames * np.hanning(n), axis=1)))
    flux = np.maximum(0.0, np.diff(mag, axis=0)).sum(axis=1)
    flux = np.concatenate([[0.0], flux])
    # remove the slow trend so sustained loudness doesn't read as onsets
    k = max(1, int(sr / hop * 0.5))
    trend = np.convolve(flux, np.ones(k) / k, mode="same")
    env = np.maximum(0.0, flux - trend)
    return env / (env.max() + 1e-12), sr / hop


def _frame_time(i: float, sr: int, n: int = 1024, hop: int = 256) -> float:
    # the flux peak trails the frame start: an onset reads strongest once it is well inside the Hann
    # window and the next frame no longer sees it rise (calibrated on click tracks: ~0.72 n)
    return (i * hop + 0.72 * n) / sr


ANALYSIS_PAD = 0.25  # seconds of silence ahead of the audio during analysis


def analyse_track(path: Path | str, *, mood: str = "", beats_per_bar: int = BEATS_PER_BAR,
                  bpm_range: tuple[float, float] = (60.0, 180.0)) -> MusicTrack:
    """Tempo, beats and downbeats of a WAV from its onset envelope (numpy only).

    Tempo: the autocorrelation peak of the onset envelope inside `bpm_range`, refined by a line
    fit through the onsets picked near the tracked grid. Downbeats: the phase (of `beats_per_bar`)
    whose beats carry the most onset strength (the accented beat).
    """
    path = Path(path)
    x, sr = read_wav(path)
    duration = len(x) / sr
    # a beat at t=0 has no earlier frame to rise from, so spectral flux would miss it: analyse
    # behind a short silence and shift the times back
    pad = int(ANALYSIS_PAD * sr)
    env, fps = _onset_envelope(np.concatenate([np.zeros(pad), x.astype(np.float64)]), sr)
    m = len(env)
    e = env - env.mean()
    ac = np.correlate(e, e, mode="full")[m - 1:]
    lo = max(1, int(math.floor(fps * 60 / bpm_range[1])))
    hi = min(m - 2, int(math.ceil(fps * 60 / bpm_range[0])))
    if hi <= lo + 1:
        bpm0 = 100.0
        period = fps * 60 / bpm0
    else:
        lags = np.arange(lo, hi + 1)
        # mild preference for ~120 bpm, so octave errors fall toward the usual tempo
        prior = np.exp(-0.5 * (np.log2(60 * fps / lags / 120.0) / 0.9) ** 2)
        score = ac[lo:hi + 1] * prior
        j = int(np.argmax(score))
        k = lo + j
        if 0 < j < len(lags) - 1:  # parabolic interpolation of the peak
            a, b, c = ac[k - 1], ac[k], ac[k + 1]
            den = a - 2 * b + c
            period = k + (0.5 * (a - c) / den if den else 0.0)
        else:
            period = float(k)
    # beat phase: the grid offset with the most onset strength
    phases = np.arange(0, int(math.ceil(period)))
    grid = lambda ph: np.arange(ph, m - 1, period)  # noqa: E731
    strengths = [np.interp(grid(ph), np.arange(m), env).sum() for ph in phases]
    phase = float(phases[int(np.argmax(strengths))])
    # refine: pick the local onset peak near each grid point, then fit a line (period, phase)
    picks, idx = [], []
    w = max(1, int(period / 6))
    for k, g in enumerate(grid(phase)):
        a, b = max(0, int(g) - w), min(m, int(g) + w + 1)
        if b - a < 2:
            continue
        seg = env[a:b]
        p = a + int(np.argmax(seg))
        if seg.max() > 0.1:
            idx.append(k)
            picks.append(p)
    if len(picks) >= 4:
        slope, icept = np.polyfit(np.array(idx, float), np.array(picks, float), 1)
        period, phase = float(slope), float(icept)
    while phase - period >= 0:
        phase -= period
    beat_frames = np.arange(phase, m, period)
    times = np.array([_frame_time(f, sr) - pad / sr for f in beat_frames])
    keep = (times > -0.02) & (times < duration)
    beat_frames, times = beat_frames[keep], np.maximum(times[keep], 0.0)
    beats = [round(float(t), 4) for t in times]
    # downbeats: the phase within a bar with the strongest onsets
    strength = np.interp(beat_frames, np.arange(m), env)
    acc = [strength[r::beats_per_bar].mean() if len(strength[r::beats_per_bar]) else 0 for r in range(beats_per_bar)]
    r0 = int(np.argmax(acc))
    downbeats = beats[r0::beats_per_bar]
    bpm = 60 * fps / period
    return MusicTrack(path, round(float(bpm), 2), downbeats, round(duration, 3), mood=mood,
                      intensity=_estimate_intensity(x, sr, env, fps), beats=beats, beats_per_bar=beats_per_bar)


def _estimate_intensity(x: np.ndarray, sr: int, env: np.ndarray, fps: float) -> float:
    """A rough 0..1 energy reading: loudness, onset density and brightness."""
    rms = float(np.sqrt(np.mean(x ** 2)) + 1e-12)
    loud = np.clip((20 * math.log10(rms) + 40) / 30, 0, 1)
    density = np.clip(float(np.mean(env > 0.3)) * fps / 8, 0, 1)
    n = min(len(x), 1 << 16)
    spec = np.abs(np.fft.rfft(x[:n]))
    f = np.fft.rfftfreq(n, 1 / sr)
    centroid = float((spec * f).sum() / (spec.sum() + 1e-12))
    bright = np.clip((centroid - 300) / 2500, 0, 1)
    return round(float(0.4 * loud + 0.3 * density + 0.3 * bright), 3)


# ---------------------------------------------------------------- score plan

@dataclass
class BeatIntensity:
    beat_id: str
    start: float
    end: float
    v0: float           # intensity at the beat's start
    v1: float           # ... and at its end (a build rises)
    why: str = ""


@dataclass
class Dropout:
    start: float
    end: float          # = the reveal/hold beat's start: the music re-enters here
    beat_id: str
    why: str = ""

    @property
    def length(self) -> float:
        return self.end - self.start


@dataclass
class Button:
    act: str | None
    at: float           # where the button lands
    act_end: float      # the act boundary it closes
    kind: str           # cadence (final chord with a decay) | stop (the music stops for a drop-out)
    why: str = ""


@dataclass
class ActScore:
    act: str | None
    mood: str
    start: float
    end: float          # the act boundary (next act's start, or the video's end)
    bpm: float          # fitted so the act's body is a whole number of bars
    bars: list[float]   # downbeats from start to the button (the button lands on the last one)
    button: Button
    enter_fade: float = 0.5  # crossfade centred on the act's first downbeat
    track: "MusicTrack | None" = None  # v1.7: the licensed track this act plays; its downbeats are the grid

    @property
    def beat_len(self) -> float:
        return 60.0 / self.bpm

    def beat_times(self) -> list[float]:
        out = []
        for a, b in zip(self.bars, self.bars[1:], strict=False):
            k = 0
            while a + k * self.beat_len < b - 1e-3:
                out.append(round(a + k * self.beat_len, 4))
                k += 1
        return out + self.bars[-1:]


@dataclass
class ScorePlan:
    duration: float
    acts: list[ActScore] = field(default_factory=list)
    intensity: list[BeatIntensity] = field(default_factory=list)
    dropouts: list[Dropout] = field(default_factory=list)
    reentries: list[tuple[float, str]] = field(default_factory=list)   # (time, beat id)
    builds: list[tuple[float, float, str]] = field(default_factory=list)  # (start, end, beat id)
    skipped: dict[str, str] = field(default_factory=dict)              # beat id -> why no drop-out

    @property
    def buttons(self) -> list[Button]:
        return [a.button for a in self.acts]

    def beat_times(self) -> list[float]:
        """The music's beat grid (every act), for snapping cuts."""
        return sorted({t for a in self.acts for t in a.beat_times()})

    def intensity_at(self, t: np.ndarray | float) -> np.ndarray:
        xs, ys = [], []
        for bi in self.intensity:
            ramp = min(0.15, (bi.end - bi.start) / 4)
            xs += [bi.start, max(bi.start, bi.end - ramp)]
            ys += [bi.v0, bi.v1]
        if not xs:
            return np.full(np.shape(t), 0.5)
        return np.interp(t, xs, ys)

    def dropout_mask(self, t: np.ndarray, fade_out: float = 0.05, fade_in: float = 0.02) -> np.ndarray:
        """1 where music may play, 0 inside drop-outs, with short fades outside the windows."""
        m = np.ones_like(t, dtype=np.float64)
        if not len(t):
            return m
        for d in self.dropouts:
            if d.end + fade_in < t[0] or d.start - fade_out > t[-1]:
                continue
            down = np.clip((d.start - t) / fade_out, 0, 1)
            up = np.clip((t - d.end) / fade_in, 0, 1)
            m = np.minimum(m, np.where(t < d.start, down, np.where(t >= d.end, up, 0.0)))
        return m


MAX_TEMPO_NUDGE = 0.08


def _fit_bars(start: float, body: float, bpm: float) -> tuple[float, list[float]]:
    """Bar lines from `start` to `start + body`, the last one landing exactly on the end.

    A whole number of bars when the tempo moves by at most 8% for it (any act longer than about
    six bars); otherwise a whole number of beats, the last bar cut short, so a short act keeps
    its mood's tempo. Returns (fitted bpm, bar lines)."""
    beat = 60.0 / bpm
    n = max(1, round(body / (beat * BEATS_PER_BAR)))
    if abs(body / (n * BEATS_PER_BAR) - beat) / beat <= MAX_TEMPO_NUDGE:
        return BEATS_PER_BAR * 60.0 * n / body, [round(start + k * body / n, 4) for k in range(n + 1)]
    nb = max(1, round(body / beat))
    fitted = 60.0 * nb / body
    lines = [start + k * body / nb for k in range(0, nb, BEATS_PER_BAR)] + [start + body]
    return fitted, [round(x, 4) for x in lines]


def _beat_intensity(b: Beat, mood: str, act_pos: float) -> BeatIntensity:
    base = ENERGY_BASE[b.energy] + ROLE_DELTA.get(b.role, 0.0) + MOOD_DELTA.get(mood, 0.0) + 0.1 * act_pos
    why = [f"energy {b.energy.value}", f"role {b.role.value}"]
    purposes = set(b.editorial.purposes) if b.editorial else set()
    for p in purposes:
        if p in PURPOSE_DELTA:
            base += PURPOSE_DELTA[p]
    v0 = v1 = base
    if EditorialPurpose.anticipation in purposes:
        v1 = base + BUILD_RISE
        why.append("build")
    if is_reveal(b):
        v0 = base + REVEAL_LIFT
        v1 = base + REVEAL_LIFT * 0.4
        why.append("re-entry")
    clip = lambda v: round(float(np.clip(v, 0.1, 1.0)), 3)  # noqa: E731
    return BeatIntensity(b.id, b.start, b.end, clip(v0), clip(v1), ", ".join(why))


def _spans(sl: ShotList, bible: ChannelBible) -> list[tuple[str | None, str, float, float]]:
    """(act id, mood, start, end) per music span. Same rules as the sound plan's music cues."""
    end = sl.duration
    if sl.acts:
        acts = sorted(sl.acts, key=lambda a: a.start or 0.0)
        out = []
        for i, act in enumerate(acts):
            a0 = 0.0 if i == 0 else (act.start or 0.0)
            a1 = (acts[i + 1].start or end) if i + 1 < len(acts) else end
            out.append((act.id, act_mood(act, bible), a0, a1))
        return out
    return [(None, m.track, m.start, m.end or end) for m in sl.music]


def plan_score(sl: ShotList, bible: ChannelBible, *, spans: Sequence[tuple[str | None, str, float, float]] | None = None,
               final_tail: float = 2.0, library: "LocalMusicLibrary | None" = None) -> ScorePlan:
    """The score for a timed shot list. `spans` overrides the act spans (act id, mood, start, end).

    With a licensed library (given, or the bible's `sound.music_library`), each act whose mood has
    a track plays it, and its bar grid is that track's measured downbeats, so cuts snapped to the
    grid and the act's button land on the music actually heard."""
    if library is None:
        library = _library_for(bible)
    spans = list(spans) if spans is not None else _spans(sl, bible)
    plan = ScorePlan(duration=sl.duration)
    if not spans:
        return plan
    beats = [b for b in sl.beats if b.start is not None and b.end is not None]
    nspan = len(spans)

    def span_of(t: float) -> int:
        for k, (_, _, a0, a1) in enumerate(spans):
            if a0 <= t < a1:
                return k
        return nspan - 1

    # intensity per beat
    for b in beats:
        k = span_of(b.start)
        bi = _beat_intensity(b, spans[k][1], k / max(1, nspan - 1))
        plan.intensity.append(bi)
        if bi.v1 > bi.v0 and "build" in bi.why:
            plan.builds.append((b.start, b.end, b.id))

    # drop-outs before reveals and holds (provisional: placed on the bar grid once acts are fitted)
    wanted = [b for b in beats if is_reveal(b)]

    # acts: body from start to button, a whole number of bars
    for k, (act_id, mood, a0, a1) in enumerate(spans):
        spec = MOODS.get(mood, MOODS[DEFAULT_MOOD])
        last = k == nspan - 1
        # an act that ends where a reveal begins stops for the drop-out instead of resolving
        stop_for = next((b for b in wanted if not last and abs(b.start - a1) < 1e-3), None)
        if stop_for is not None:
            d = _dropout_len(stop_for, a0, a1)
            at, kind, why = a1 - d, "stop", f"stops for the drop-out before {stop_for.id}"
        else:
            tail = min(final_tail, 0.25 * (a1 - a0)) if last else 0.0
            at, kind, why = a1 - tail, "cadence", "final chord, then a decay" + (" (video end)" if last else "")
        t = np.linspace(a0, a1, 64)
        track = library.pick(mood, float(np.mean(plan.intensity_at(t)))) if library else None
        if track is not None:
            downs = [d for d in LocalMusicLibrary.downbeats(track, at - a0) if d <= at - a0 + 1e-6]
            if downs and downs[-1] > 0.5 * (at - a0):
                bars = [round(a0 + d, 3) for d in downs]
                at, why = bars[-1], why + f" (on {track.path.name}'s last downbeat)"
                plan.acts.append(ActScore(act_id, mood, a0, a1, round(track.bpm, 2), bars,
                                          Button(act_id, round(at, 3), round(a1, 3), kind, why), track=track))
                continue
        bpm, bars = _fit_bars(a0, max(1e-3, at - a0), spec["bpm"])
        plan.acts.append(ActScore(act_id, mood, a0, a1, round(bpm, 2), bars,
                                  Button(act_id, round(at, 3), round(a1, 3), kind, why)))

    for b in wanted:
        if b.start < DROPOUT_MIN:
            plan.skipped[b.id] = "starts too early for a drop-out"
            continue
        act = plan.acts[span_of(b.start)]
        stop = next((a.button for a in plan.acts if a.button.kind == "stop" and abs(a.button.act_end - b.start) < 1e-3),
                    None)
        if stop is not None:
            d0 = stop.at
        else:
            d0 = b.start - _dropout_len(b, act.start, act.end, grid=act.beat_times())
        prev_end = plan.dropouts[-1].end + 0.1 if plan.dropouts else 0.0
        d0 = max(d0, prev_end)
        if b.start - d0 < DROPOUT_MIN - 1e-6:
            plan.skipped[b.id] = "too close to the previous drop-out"
            continue
        why = f"clears the air before {'hold' if b.energy == Energy.hold else 'reveal'} {b.id}"
        plan.dropouts.append(Dropout(round(d0, 3), round(b.start, 3), b.id, why))
        plan.reentries.append((round(b.start, 3), b.id))
    for act in plan.acts[1:]:
        if any(abs(d.end - act.start) < 1e-3 for d in plan.dropouts):
            act.enter_fade = 0.02  # the act starts on a re-entry: no pre-fade into the silence
    return plan


def _dropout_len(b: Beat, a0: float, a1: float, grid: Sequence[float] = ()) -> float:
    """0.4-1.0 s: a hold breathes longer; land the drop on a music beat when one is in range."""
    pref = 0.8 if b.energy == Energy.hold else 0.6
    room = b.start - a0 - 0.2  # leave the act some music before it drops
    cands = [b.start - g for g in grid if DROPOUT_MIN <= b.start - g <= DROPOUT_MAX]
    d = min(cands, key=lambda c: abs(c - pref)) if cands else pref
    return float(np.clip(min(d, max(room, DROPOUT_MIN)), DROPOUT_MIN, DROPOUT_MAX))


# ---------------------------------------------------------------- synthesis

def _smooth(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    u = np.clip((x - e0) / (e1 - e0), 0, 1)
    return u * u * (3 - 2 * u)


def _chord_stab(root: float, spec: dict, n: int, decay: float, rng, bright: float = 1.0) -> np.ndarray:
    t = np.arange(n) / SR
    env = np.minimum(1, t / 0.006) * np.exp(-t / decay)
    sig = np.zeros(n)
    for ratio, g in [(0.5, 0.4), (1, 0.5), (spec["third"], 0.3), (1.5, 0.35), (2, 0.25 * bright),
                     (3, 0.12 * bright), (4, 0.07 * bright)]:
        sig += g * np.sin(2 * np.pi * root * ratio * t + rng.uniform(0, 6))
    return sig * env


def _render_act(plan: ScorePlan, act: ActScore, t0: float, t1: float, rng) -> np.ndarray:
    spec = MOODS.get(act.mood, MOODS[DEFAULT_MOOD])
    roots = spec["roots"]
    n = int(round((t1 - t0) * SR))
    t = t0 + np.arange(n) / SR
    out = np.zeros(n)
    I = plan.intensity_at(t)
    btn = act.button
    nbars = len(act.bars) - 1
    beat_len = act.beat_len
    kick_from = 0.45 if act.mood == "drive" else 0.68
    kick_n = int(0.25 * SR)
    kick = np.sin(2 * np.pi * 52 * np.arange(kick_n) / SR) * np.exp(-np.arange(kick_n) / SR / 0.07)
    for k in range(nbars):
        b0, b1 = act.bars[k], act.bars[k + 1]
        cadence_bar = btn.kind == "cadence" and k == nbars - 1 and nbars > 1
        root = roots[0] * (1.5 if roots[0] * 1.5 < 200 else 0.75) if cadence_bar else roots[k % len(roots)]
        s0 = max(0, int(round((b0 - t0) * SR)))
        s1 = min(n, int(round((b1 + 0.15 - t0) * SR)))
        if s1 <= s0:
            continue
        tt = (np.arange(s0, s1) - s0) / SR
        ii = I[s0:s1]
        L = b1 - b0
        env = np.minimum(1, tt / 0.12) * np.clip((L + 0.15 - tt) / 0.15, 0, 1)
        dark = sum(g * np.sin(2 * np.pi * root * r * tt + rng.uniform(0, 6))
                   for r, g in [(1, 0.45), (spec["third"], 0.22), (1.5, 0.28), (2, 0.18)])
        bright = sum(g * np.sin(2 * np.pi * root * r * tt + rng.uniform(0, 6))
                     for r, g in [(3, 0.14), (4, 0.10), (spec["colour"] * 2, 0.08), (6, 0.05)])
        bass = 0.4 * np.sin(2 * np.pi * root * 0.5 * tt)
        seg = env * (dark * (0.55 + 0.45 * ii) + bright * _smooth(0.35, 0.9, ii) + bass * _smooth(0.3, 0.45, ii))
        # eighth-note arpeggio when the energy is up
        pulse_g = _smooth(0.5, 0.7, ii)
        if pulse_g.max() > 0:
            step = beat_len / 2
            tones = [1, spec["third"], 1.5, 2]
            for j in range(int(math.ceil(L / step))):
                p0 = int(j * step * SR)
                if p0 >= len(tt):
                    break
                pn = min(len(tt) - p0, int(step * SR))
                pt = np.arange(pn) / SR
                pluck = np.sin(2 * np.pi * root * 2 * tones[j % 4] * pt) * np.exp(-pt / 0.09) * np.minimum(1, pt / 0.003)
                seg[p0:p0 + pn] += 0.22 * pluck * pulse_g[p0:p0 + pn]
        # kick on the beats at high intensity
        for j in range(BEATS_PER_BAR):
            p0 = int(j * beat_len * SR)
            if p0 >= len(tt):
                break
            g = float(_smooth(kick_from, kick_from + 0.15, ii[p0:p0 + 1])[0])
            if g > 0:
                kn = min(kick_n, len(seg) - p0)
                seg[p0:p0 + kn] += 0.6 * g * kick[:kn]
        out[s0:s1] += seg
    # act edges: fade in centred on the first downbeat, pad cuts at the button
    fin = act.enter_fade
    edge_in = np.clip((t - (act.start - fin / 2)) / max(fin, 1e-3), 0, 1) if act.start > 0 else np.clip(t / 0.5, 0, 1)
    edge_out = np.clip((btn.at - t) / 0.03, 0, 1)
    out *= edge_in * edge_out
    # the button itself
    tonic = roots[0]
    if btn.kind == "cadence":
        stab = _chord_stab(tonic, spec, int(2.8 * SR), 0.9, rng, bright=0.5 + 0.5 * float(plan.intensity_at(btn.at)))
    else:  # stop: a short hit, then nothing
        stab = _chord_stab(tonic, spec, int(0.3 * SR), 0.07, rng)
    _add(out, stab * 0.9, btn.at - t0)
    # re-entries inside this act land with a bright stab
    for at, _ in plan.reentries:
        if act.start - 1e-3 <= at < act.end:
            _add(out, _chord_stab(roots[0], spec, int(1.6 * SR), 0.6, rng) * 0.8, at - t0)
    return out * plan.dropout_mask(t)


def _add(buf: np.ndarray, x: np.ndarray, at_s: float) -> None:
    i0 = int(round(at_s * SR))
    if i0 >= len(buf) or i0 + len(x) <= 0:
        return
    a = max(0, -i0)
    i0 = max(0, i0)
    k = min(len(x) - a, len(buf) - i0)
    buf[i0:i0 + k] += x[a:a + k]


def synth_bed(mood: str, seconds: float, out: Path, *, seed: int = 7, intensity: float = 0.5) -> Path:
    """A flat bed for one mood (no edit to follow): one act at a constant intensity."""
    plan = ScorePlan(duration=seconds, intensity=[BeatIntensity("bed", 0.0, seconds, intensity, intensity)])
    bpm, bars = _fit_bars(0.0, max(1e-3, seconds - 1.0), MOODS.get(mood, MOODS[DEFAULT_MOOD])["bpm"])
    plan.acts.append(ActScore(None, mood, 0.0, seconds, bpm, bars, Button(None, bars[-1], seconds, "cadence")))
    x = _render_act(plan, plan.acts[0], 0.0, seconds, _rng(mood, seed))
    edge = np.clip(np.minimum(np.arange(len(x)) / SR, seconds - np.arange(len(x)) / SR) / 0.8, 0, 1)
    write_wav(out, (x * edge / (np.abs(x).max() + 1e-9) * 0.35).astype(np.float32))
    return out


def render_score(plan: ScorePlan, workdir: Path, bible: ChannelBible, *,
                 library: "LocalMusicLibrary | None" = None,
                 used: list | None = None) -> list[tuple[Path, float, float]]:
    """Render the score: one file per act as (path, start seconds, gain dB), the shape mix() takes.

    Acts overlap only around their first downbeat (the crossfade) and in the button's decay.
    With a library, an act whose mood has a licensed track uses it (cut on its downbeats and
    shaped by the plan); otherwise the act is synthesized from the plan.
    """
    workdir.mkdir(parents=True, exist_ok=True)
    if library is None:
        library = _library_for(bible)
    gain = bible.sound.music_gain_db
    rendered: list[tuple[np.ndarray, float, str, str]] = []
    for i, act in enumerate(plan.acts):
        t0 = max(0.0, act.start - act.enter_fade / 2)
        tail = 3.0 if act.button.kind == "cadence" else 0.4
        t1 = act.button.at + tail
        rng = _rng(act.mood, 7 + i)
        track = act.track or (library.pick(act.mood, _mean_intensity(plan, act)) if library else None)
        if track is not None:
            x, src = _shape_track(plan, act, track, t0, t1), track.path.name
            if used is not None:
                used.append((track, act.mood, round(t0, 3), round(t1 - t0, 3)))
        else:
            x, src = _render_act(plan, act, t0, t1, rng), "synth"
        rendered.append((x, t0, act.mood, src))
    peak = max((float(np.abs(x).max()) for x, *_ in rendered), default=0.0) + 1e-9
    out = []
    for i, (x, t0, mood, src) in enumerate(rendered):
        p = workdir / f"music_{i:02d}_{mood}.wav"
        write_wav(p, (x / peak * 0.35).astype(np.float32))
        out.append((p, round(t0, 3), gain))
    return out


def _mean_intensity(plan: ScorePlan, act: ActScore) -> float:
    t = np.linspace(act.start, act.end, 64)
    return float(np.mean(plan.intensity_at(t)))


def _shape_track(plan: ScorePlan, act: ActScore, track: MusicTrack, t0: float, t1: float) -> np.ndarray:
    """A library track laid on the act: entered on a downbeat, cut on the downbeat nearest the
    button (a stop with a short decay), intensity as gain, drop-outs as silence."""
    body = act.button.at - act.start
    y, cut = LocalMusicLibrary.fit(track, body)
    lead = act.start - t0
    n = int(round((t1 - t0) * SR))
    x = np.zeros(n)
    _add(x, y, lead)
    t = t0 + np.arange(n) / SR
    end = act.start + cut
    decay = np.where(t < end, 1.0, np.exp(-(t - end) / 0.35))
    edge_in = np.clip((t - t0) / max(act.enter_fade, 1e-3), 0, 1)
    gain = 10 ** ((plan.intensity_at(t) - 0.5) * 8 / 20)  # +-4 dB around the track's own level
    return x * decay * edge_in * gain * plan.dropout_mask(t)


# ---------------------------------------------------------------- cuts on the beat

@dataclass
class CutChange:
    beat_id: str        # the outgoing beat (its end moves)
    next_id: str        # the incoming beat (its start moves)
    old: float
    new: float
    music_beat: float

    @property
    def shift(self) -> float:
        return round(self.new - self.old, 4)


def snap_cuts(sl: ShotList, alignment: WordAlignment, grid: Sequence[float] | ScorePlan, max_shift: float = 0.12,
              *, min_beat: float = 0.4, guard: float = 0.01) -> tuple[ShotList, list[CutChange]]:
    """Nudge cuts between two `high`-energy beats onto the nearest music beat.

    A cut moves only within the silence between the outgoing beat's last word and the incoming
    beat's first word (never inside a word, `guard` seconds clear), by at most `max_shift`, and
    only if both beats stay at least `min_beat` long. Cuts with a J/L offset and cuts where an act
    begins are left alone (the act's bar grid hangs on them). Word-anchored times in the moved
    beat (sync points, SFX, overlays) are re-derived. Returns (new shot list, changes).
    """
    times = np.array(sorted(grid.beat_times() if isinstance(grid, ScorePlan) else grid), dtype=float)
    out = sl.model_copy(deep=True)
    changes: list[CutChange] = []
    if not len(times):
        return out, changes
    words = alignment.words
    act_starts = {round(a.start, 3) for a in out.acts if a.start}
    for i in range(len(out.beats) - 1):
        a, b = out.beats[i], out.beats[i + 1]
        if a.energy != Energy.high or b.energy != Energy.high or a.end is None or b.start is None:
            continue
        if a.picture_offset or round(a.end, 3) in act_starts:
            continue
        cut = a.end
        lo = max(words[a.words.end].end + guard, cut - max_shift, a.start + min_beat)
        hi = min(words[b.words.start].start - guard, cut + max_shift, b.end - min_beat)
        if not lo <= cut <= hi:
            continue  # the cut isn't in the gap (or the beats are too tight to move)
        cands = times[(times >= lo) & (times <= hi)]
        if not len(cands):
            continue
        g = float(cands[np.argmin(np.abs(cands - cut))])
        new = float(np.clip(round(g, 3), lo, hi))
        if abs(new - cut) < 1e-3:
            continue
        a.end = b.start = new
        _rederive(b, words)
        changes.append(CutChange(a.id, b.id, round(cut, 3), new, round(g, 4)))
    return out, changes


def _rederive(beat: Beat, words) -> None:
    def rel(k: int) -> float:
        return round(max(0.0, words[k].start - beat.start), 3)
    for sp in beat.sync:
        sp.at = rel(sp.word)
    for fx in beat.sfx:
        if fx.at_word is not None:
            fx.offset = rel(fx.at_word)
    for ov in beat.shot.graphic_overlays:
        if ov.at_word is not None:
            ov.at = rel(ov.at_word)


# ---------------------------------------------------------------- licensed library

ANALYSIS_CACHE = ".analysis_cache.json"
ANALYSIS_VERSION = 2  # bump when analyse_track changes what it finds
AUDIO_EXT = (".wav", ".mp3", ".flac", ".m4a", ".aac", ".ogg")  # non-WAV is decoded by ffmpeg


class LocalMusicLibrary(MusicProvider):
    """Licensed tracks (WAV, MP3, FLAC, ...) in a folder, picked by mood and intensity.

    Each track needs a license record: a sidecar `<name>.json` ({"license": ..., "mood": ...,
    "intensity": 0..1}) or an entry in a folder-level `library.json` ({"<file name>": {...}}).
    Tracks without one are never used. Rendering also needs `source_url` (and `license_type`,
    `creator`, `attribution`, `verified` where they apply): `sound.render_sound` writes each track
    used into the rights ledger before the mix and refuses the render otherwise. Mood comes from the record, else the track's folder name
    (`root/tense/x.wav`), else the first word of the file name (`tense_01.wav`). Intensity comes
    from the record, else is estimated from the audio. Tempo and downbeats are analysed once and
    kept in `.analysis_cache.json` in the folder (redone when a file's size or time changes).
    """

    name = "local-library"

    def __init__(self, root: Path | str, fallback: MusicProvider | None = None):
        self.root = Path(root)
        self.fallback = fallback
        self.skipped: dict[str, str] = {}
        self._tracks: list[MusicTrack] | None = None

    @property
    def tracks(self) -> list[MusicTrack]:
        if self._tracks is None:
            self._tracks = self._index()
        return self._tracks

    def _index(self) -> list[MusicTrack]:
        if not self.root.is_dir():
            return []
        shared = {}
        if (self.root / "library.json").exists():
            shared = json.loads((self.root / "library.json").read_text())
        out = []
        cache = self._load_cache()
        for p in sorted(q for q in self.root.rglob("*") if q.suffix.lower() in AUDIO_EXT):
            rec = dict(shared.get(p.name, {}))
            side = p.with_suffix(".json")
            if side.exists():
                rec.update(json.loads(side.read_text()))
            if not rec.get("license"):
                self.skipped[p.name] = "no license record"
                continue
            mood = rec.get("mood") or (p.parent.name if p.parent != self.root else p.stem.split("_")[0].split("-")[0])
            try:
                tr = self._analysed(p, mood.lower(), cache)
            except Exception as e:  # noqa: BLE001
                self.skipped[p.name] = f"unreadable ({e.__class__.__name__})"
                continue
            if "intensity" in rec:
                tr.intensity = float(rec["intensity"])
            if rec.get("bpm"):
                tr.bpm = float(rec["bpm"])
            tr.license = str(rec["license"])
            tr.record = rec
            out.append(tr)
        self._save_cache(cache)
        return out

    # analysis is about a second per track: keep it beside the library, keyed by file state
    def _load_cache(self) -> dict:
        try:
            data = json.loads((self.root / ANALYSIS_CACHE).read_text())
        except (OSError, ValueError):
            return {"version": ANALYSIS_VERSION, "tracks": {}, "dirty": False}
        if data.get("version") != ANALYSIS_VERSION:
            return {"version": ANALYSIS_VERSION, "tracks": {}, "dirty": True}
        return {**data, "dirty": False}

    def _save_cache(self, cache: dict) -> None:
        if not cache.pop("dirty", False):
            return
        try:
            (self.root / ANALYSIS_CACHE).write_text(json.dumps(cache, separators=(",", ":")))
        except OSError:
            pass  # a read-only library still works, it just analyses every time

    def _analysed(self, p: Path, mood: str, cache: dict) -> MusicTrack:
        st = p.stat()
        key, stamp = p.relative_to(self.root).as_posix(), [st.st_size, st.st_mtime_ns]
        hit = cache["tracks"].get(key)
        if hit and hit.get("stamp") == stamp:
            a = hit["analysis"]
            return MusicTrack(path=p, bpm=a["bpm"], downbeats=a["downbeats"], duration=a["duration"], mood=mood,
                              intensity=a["intensity"], beats=a["beats"], beats_per_bar=a["beats_per_bar"])
        tr = analyse_track(p, mood=mood)
        cache["tracks"][key] = {"stamp": stamp, "analysis": {
            "bpm": tr.bpm, "downbeats": tr.downbeats, "duration": tr.duration, "intensity": tr.intensity,
            "beats": tr.beats, "beats_per_bar": tr.beats_per_bar}}
        cache["dirty"] = True
        return tr

    def pick(self, mood: str, intensity: float = 0.5, *, seed: int = 0) -> MusicTrack | None:
        cands = [t for t in self.tracks if t.mood == mood.lower()]
        if not cands:
            return None
        best = min(abs(t.intensity - intensity) for t in cands)
        near = [t for t in cands if abs(t.intensity - intensity) <= best + 0.05]
        return near[seed % len(near)]

    @staticmethod
    def downbeats(track: MusicTrack, seconds: float, *, tail: float = 0.6) -> list[float]:
        """The downbeats (track time) of `fit(track, seconds)`'s output, without reading the audio:
        the track's own, then the looped section's repeated, as `fit` lays them out."""
        db = [d for d in track.downbeats if d < track.duration]
        need = seconds + tail
        if track.duration >= need or len(db) < 2 or db[-1] - db[0] <= 0.12:
            return [d for d in db if d <= need]
        unit, unit_db = db[-1] - db[0], [d - db[0] for d in db[:-1]]
        downs, pos = list(db[:-1]), db[-1]
        while pos < need:
            downs += [pos + d for d in unit_db]
            pos += unit
        downs.append(pos)
        return [d for d in downs if d <= need]

    @staticmethod
    def fit(track: MusicTrack, seconds: float, *, tail: float = 0.6, xfade: float = 0.03) -> tuple[np.ndarray, float]:
        """The track laid over `seconds` (+ `tail` of ring-out), looped on downbeats if it is too
        short. Returns (audio, cut): `cut` is the last downbeat at or before `seconds`, where the
        caller stops the music. Loops repeat the bars between the first and last downbeat, joined
        with a short crossfade on the downbeat."""
        x, sr = read_wav(track.path, SR)  # library tracks are often 44.1 kHz; the mix is SR
        x = x.astype(np.float64)
        dur = len(x) / sr
        db = [d for d in track.downbeats if d < dur]
        downs = list(db)
        need = seconds + tail
        if dur < need and len(db) >= 2 and db[-1] - db[0] > 4 * xfade:
            s0, s1, k = int(round(db[0] * sr)), int(round(db[-1] * sr)), int(xfade * sr)
            unit, unit_db = x[s0:s1], [d - db[0] for d in db[:-1]]
            after = np.pad(x[s1:s1 + k], (0, max(0, k - len(x[s1:s1 + k]))))  # what rings past a downbeat
            y, pos, downs = np.concatenate([x[:s1], after]), s1, list(db[:-1])
            while len(y) / sr < need:  # each loop starts on the downbeat, crossfaded with the ring-out
                seg = np.concatenate([unit, after])
                seg[:k] = y[pos:pos + k] * np.linspace(1, 0, k) + seg[:k] * np.linspace(0, 1, k)
                y = np.concatenate([y[:pos], seg])
                downs += [pos / sr + d for d in unit_db]
                pos += len(unit)
            downs.append(pos / sr)
            x = y
        x = x[: int(round(min(len(x) / sr, need) * sr))]
        before = [d for d in downs if d <= seconds + 1e-6]
        cut = max(before) if before else min(seconds, len(x) / sr)
        return x, float(cut)

    def bed(self, mood: str, seconds: float, out: Path, *, seed: int, intensity: float = 0.5) -> GeneratedMedia:
        track = self.pick(mood, intensity, seed=seed)
        if track is None:
            if self.fallback is None:
                raise ProviderNotConfigured(f"no licensed track for mood '{mood}' in {self.root}")
            return self.fallback.bed(mood, seconds, out, seed=seed)
        y, cut = self.fit(track, seconds, tail=0.0)
        n = len(y)
        t = np.arange(n) / SR
        fade = np.clip(np.minimum(t / 0.05, (n / SR - t) / 0.5), 0, 1)
        write_wav(out, (y * fade).astype(np.float32))
        gen = Generation(provider=self.name, model=track.path.name, version="1", prompt=mood, seed=seed,
                         params={"license": track.license, "bpm": track.bpm, "intensity": track.intensity,
                                 "cut_at": round(cut, 3)})
        return GeneratedMedia(out, gen, 0.0, meta={"track": track})


_LIBRARIES: dict[tuple[str, float], "LocalMusicLibrary"] = {}


def _library_for(bible: ChannelBible) -> "LocalMusicLibrary | None":
    """The bible's library, analysed once per folder state (plan and render share it)."""
    root = bible.sound.music_library
    if not root or not Path(root).is_dir():
        return None
    key = (str(Path(root).resolve()), max((q.stat().st_mtime for q in Path(root).rglob("*") if q.name != ANALYSIS_CACHE),
                                           default=0.0))
    if key not in _LIBRARIES:
        _LIBRARIES[key] = LocalMusicLibrary(Path(root))
    return _LIBRARIES[key]


def music_library(root: Path | str | None) -> LocalMusicLibrary | None:
    return LocalMusicLibrary(root) if root and Path(root).is_dir() else None
