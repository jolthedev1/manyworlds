"""Fit a generated take to its cue, the way a music editor cuts library music to picture.

- The take's beat grid comes from `studio.music.analyse_track` (tempo, beats, downbeats).
- The cue starts on a downbeat of the take (the model's count-in or silence is skipped).
- A **hit** is a cut in the music: the take stops for the drop-out before the reveal, and re-enters on a
  downbeat placed exactly on the reveal word, so the downbeat *is* the hit.
- The **last cue** is cut from the take's end backwards, so the episode ends on the model's own ending
  rather than a fade.
- A take shorter than its cue loops on downbeats (a whole number of bars, short crossfade on the bar line).
- **Intensity**: with stems (drums / bass / other) the curve brings layers in and out, the way an editor
  uses library stems: drums only when the story moves, bass under tension, the melodic bed always; without
  stems it is gain only (about +-4 dB).

`render_cue` returns stereo audio from `cue.start - pre` to `cue.end + post` plus the time map
(segments of output time -> take time), which the QC uses to check that hits land on downbeats.
"""

from __future__ import annotations

import math
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import aio
from .cues import Cue
from .generate import Take

SR = aio.SR
STEM_RULES = {  # stem -> (intensity where it starts to come in, where it is full, floor gain)
    "drums": (0.42, 0.68, 0.0),
    "bass": (0.28, 0.5, 0.35),
    "other": (0.0, 0.0, 1.0),
    "vocals": (2.0, 3.0, 0.0),  # never: a stray "ooh" stays out
}


@dataclass
class Grid:
    bpm: float
    beats: list[float]
    downbeats: list[float]
    start: float           # first sounding downbeat
    end: float             # where the take stops sounding (trailing silence trimmed)


@dataclass
class Segment:
    out0: float            # absolute video time
    out1: float
    take0: float           # take time at out0
    fade_in: float = 0.0
    fade_out: float = 0.0


@dataclass
class FittedCue:
    cue_id: str
    audio: np.ndarray      # (n, 2)
    t0: float              # absolute time of audio[0]
    segments: list[Segment] = field(default_factory=list)
    grid: Grid | None = None
    notes: list[str] = field(default_factory=list)

    def take_time(self, t: float) -> float | None:
        for s in self.segments:
            if s.out0 <= t < s.out1:
                return s.take0 + (t - s.out0)
        return None


def _sounding(x: np.ndarray, thresh_db: float = -50.0) -> tuple[float, float]:
    m = np.abs(x).max(axis=1) if x.ndim == 2 else np.abs(x)
    frame = int(0.05 * SR)
    k = max(1, len(m) // frame)
    e = m[: k * frame].reshape(k, frame).max(axis=1)
    on = np.where(e > 10 ** (thresh_db / 20))[0]
    if not len(on):
        return 0.0, len(m) / SR
    return on[0] * frame / SR, (on[-1] + 1) * frame / SR


def take_grid(take_audio: np.ndarray, bpm_hint: float | None = None) -> Grid:
    from ..music import analyse_track
    from ..providers.local import write_wav
    first, last = _sounding(take_audio)
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "m.wav"
        write_wav(p, take_audio.mean(axis=1).astype(np.float32), SR)
        lo, hi = (bpm_hint * 0.8, bpm_hint * 1.25) if bpm_hint else (60.0, 180.0)
        tr = analyse_track(p, bpm_range=(lo, hi))
    downs = [d for d in tr.downbeats if first - 0.05 <= d <= last]
    start = downs[0] if downs else first
    return Grid(tr.bpm, tr.beats, tr.downbeats, round(start, 4), round(last, 4))


def _next_downbeat(grid: Grid, t: float, *, min_t: float = 0.0) -> float | None:
    c = [d for d in grid.downbeats if d >= max(t, min_t) - 1e-6 and d < grid.end - 1.0]
    return c[0] if c else None


def plan_segments(cue: Cue, grid: Grid, *, last: bool, pre: float = 0.0, post: float = 1.5) -> tuple[list[Segment], list[str]]:
    """Output-time -> take-time segments for the cue."""
    notes = []
    bar = 60.0 / max(grid.bpm, 1e-6) * 4
    cut_points = sorted(set([d[0] for d in cue.dropouts]))
    reentries = sorted(set([d[1] for d in cue.dropouts]))
    out_start, out_end = cue.start - pre, cue.end + post
    usable = grid.end - grid.start
    if last and usable >= cue.length + pre:
        # end on the take's own ending: line its last sound up with the video end
        take_at_start = grid.end - (out_end - out_start) + 0.0
        # keep the first sound on a downbeat if one is close
        d = min(grid.downbeats, key=lambda v: abs(v - take_at_start)) if grid.downbeats else take_at_start
        take_at_start = d if abs(d - take_at_start) < bar / 2 and d >= 0 else max(0.0, take_at_start)
        notes.append("ends on the take's own ending")
    else:
        take_at_start = grid.start - pre
    segs: list[Segment] = []
    t, tk = out_start, take_at_start
    events = sorted([(c, "cut") for c in cut_points] + [(r, "in") for r in reentries])
    for at, kind in events:
        if at <= t + 1e-6 or at >= out_end:
            if kind == "in" and at >= out_end:
                continue
            if kind == "in" and abs(at - t) < 1e-6 and not segs:
                # cue opens on a re-entry: put a downbeat on it
                d = _next_downbeat(grid, tk + 1e-3) if tk > grid.start + 1e-3 else grid.start
                tk = (d if d is not None else tk)
            continue
        if kind == "cut":
            segs.append(Segment(t, at, tk, fade_out=0.06))
            tk += at - t
            t = at
        else:  # re-entry on a downbeat placed on the reveal
            d = _next_downbeat(grid, tk, min_t=grid.start)
            if last and at == reentries[-1] and grid.downbeats:
                # the final stretch of the episode: pick the downbeat that lets the take's own ending land
                # on the video's end
                want = grid.end - (out_end - at)
                ok = [v for v in grid.downbeats if v >= grid.start - 1e-6 and v <= want + 0.5]
                if ok:
                    d = min(ok, key=lambda v: abs(v - want))
            if d is None:  # out of take: loop back to the first downbeat
                d = grid.start
                notes.append(f"looped at {at:.2f}s")
            t, tk = at, d
            notes.append(f"downbeat {d:.2f}s of the take on the reveal at {at:.2f}s")
    segs.append(Segment(t, out_end, tk))
    # loop any segment that runs off the end of the take, on downbeats
    final: list[Segment] = []
    for s in segs:
        while s.take0 + (s.out1 - s.out0) > grid.end - 0.05:
            room = grid.end - 0.05 - s.take0
            # cut at the last downbeat before the take runs out
            ds = [d for d in grid.downbeats if s.take0 + 1.0 < d <= s.take0 + room]
            if not ds:
                break
            cut = ds[-1]
            mid = s.out0 + (cut - s.take0)
            back = grid.downbeats[min(len(grid.downbeats) - 1, max(0, len(grid.downbeats) // 4))]
            back = back if back < cut - 2 * bar else grid.start
            final.append(Segment(s.out0, mid, s.take0, s.fade_in, 0.03))
            notes.append(f"loop at {mid:.2f}s: take {cut:.2f}s -> {back:.2f}s")
            s = Segment(mid, s.out1, back, 0.03, s.fade_out)
        final.append(s)
    # silence inside drop-outs: segments only cover sounding stretches
    return final, notes


def _smooth(e0: float, e1: float, v: np.ndarray) -> np.ndarray:
    if e1 <= e0:
        return np.ones_like(v)
    u = np.clip((v - e0) / (e1 - e0), 0, 1)
    return u * u * (3 - 2 * u)


def render_cue(take: Take, cue: Cue, *, last: bool = False, pre: float = 0.25, post: float = 1.5,
               fade_in: float = 0.4, use_stems: bool = True) -> FittedCue:
    x = aio.read(take.path)
    stems = {k: aio.read(p) for k, p in take.stems.items()} if (use_stems and take.stems) else {}
    for k in list(stems):
        n = min(len(stems[k]), len(x))
        stems[k] = np.pad(stems[k][:n], ((0, len(x) - n), (0, 0)))
    grid = take_grid(x, cue.bpm)
    segs, notes = plan_segments(cue, grid, last=last, pre=pre, post=post)
    t0 = cue.start - pre
    n = int(round((cue.end + post - t0) * SR))
    out = np.zeros((n, 2))
    tt = t0 + np.arange(n) / SR
    rel = tt - cue.start
    xs = [p[0] for p in cue.intensity]
    ys = [p[1] for p in cue.intensity]
    inten = np.interp(rel, xs, ys)
    if stems:
        sources = []
        for k, y in stems.items():
            a, b, floor = STEM_RULES.get(k, (0.0, 0.0, 1.0))
            g = floor + (1 - floor) * _smooth(a, b, inten)
            sources.append((y, g))
    else:
        sources = [(x, 10 ** ((inten - 0.5) * 8 / 20))]
    for s in segs:
        i0 = int(round((s.out0 - t0) * SR))
        i1 = int(round((s.out1 - t0) * SR))
        j0 = int(round(s.take0 * SR))
        k = min(i1 - i0, len(x) - j0)
        if k <= 0 or j0 < 0:
            continue
        env = np.ones(k)
        if s.fade_in:
            m = min(k, int(s.fade_in * SR))
            env[:m] *= np.linspace(0, 1, m)
        if s.fade_out:
            m = min(k, int(s.fade_out * SR))
            env[-m:] *= np.linspace(1, 0, m)
        else:
            m = min(k, int(0.012 * SR))  # declick every edit
            env[-m:] *= np.linspace(1, 0, m)
        m = min(k, int(0.004 * SR))
        env[:m] *= np.linspace(0, 1, m)
        for y, g in sources:
            out[i0:i0 + k] += y[j0:j0 + k] * (g[i0:i0 + k] * env)[:, None]
    # enter: fade in over `fade_in` from the start (unless the cue opens on a hit), leave: fade over `post`
    opens_on_hit = any(abs(h - cue.start) < 0.5 for h in cue.hits)
    if not opens_on_hit and fade_in > 0:
        m = int(fade_in * SR)
        out[:m] *= np.linspace(0, 1, m)[:, None]
    if not last:
        m = int(post * SR)
        out[-m:] *= np.linspace(1, 0, m)[:, None] ** 1.5
    else:
        m = int(min(post, 1.0) * SR)
        out[-m:] *= np.linspace(1, 0, m)[:, None]
    return FittedCue(cue.id, out, t0, segs, grid, notes)


def hits_on_downbeats(fc: FittedCue, hits: list[float], tol: float = 0.03) -> list[tuple[float, float | None]]:
    """For each hit: the distance (s) from the hit to the nearest downbeat of the music actually heard."""
    out = []
    for h in hits:
        tk = fc.take_time(h + 1e-4)
        if tk is None or fc.grid is None:
            out.append((h, None))
            continue
        d = min(fc.grid.downbeats, key=lambda v: abs(v - tk)) if fc.grid.downbeats else math.inf
        out.append((h, round(tk - d, 4)))
    return out
