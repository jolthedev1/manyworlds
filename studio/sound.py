"""Sound design: the layer under the voice that makes it feel like a documentary.

`plan_sound` turns a timed shot list into cues:
- music per act (each act's mood from the shot list, else the bible's mood for its stage),
  with short crossfades at act changes;
- risers into each act break, hits on reveals (sync land/hit/reveal, hold beats), whooshes on
  whip/crossfade transitions, explicit beat SFX;
- room tone under everything, so silences are never digital zero;
- deliberate silences (long pauses in the narration) where the music dips too;
- v1.3: the real sound of sourced footage as ambience under its shot (judged per clip: silent, clipped
  or music-like audio is left out), pre-lapped a little into the cut (a J-cut) when the shot
  establishes a place, and lifted where the narration pauses so the footage can breathe.

The SFX here are synthesized locally (test-grade). The music is the music director's
(`studio/music.py`): a score planned from the edit (intensity, drop-outs before reveals, buttons on
act ends) and rendered by the synth, or from a licensed library when the bible names one.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .music import MOODS, ScorePlan, act_mood, plan_score, render_score, synth_bed  # noqa: F401 (re-exported)
from .providers.local import SAMPLE_RATE, _rng, write_wav
from .schemas.channel import ChannelBible
from .schemas.shotlist import Energy, ShotList, SyncEvent, Transition
from .schemas.voice import WordAlignment

SR = SAMPLE_RATE


@dataclass
class Cue:
    kind: str          # hit | riser | whoosh | sub_drop | <sfx id>
    at: float          # seconds
    gain_db: float
    why: str = ""


@dataclass
class MusicCue:
    mood: str
    start: float
    end: float
    act: str | None = None


@dataclass
class AmbienceCue:
    path: Path
    at: float          # seconds (may start before the picture: a J-cut)
    gain_db: float
    fade_in: float
    fade_out: float
    beat_id: str
    why: str = ""
    skip: float = 0.0  # seconds to drop from the start of the file so the sound lines up with the picture


@dataclass
class SoundPlan:
    music: list[MusicCue] = field(default_factory=list)
    sfx: list[Cue] = field(default_factory=list)
    silences: list[tuple[float, float]] = field(default_factory=list)
    room_tone_db: float | None = -42.0
    ambience: list[AmbienceCue] = field(default_factory=list)
    skipped_ambience: dict[str, str] = field(default_factory=dict)
    score: ScorePlan | None = None  # the music director's plan; `music` lists its acts


def plan_sound(sl: ShotList, alignment: WordAlignment, bible: ChannelBible, *, min_gap: float = 2.5,
               silence_s: float = 1.2) -> SoundPlan:
    snd = bible.sound
    plan = SoundPlan(room_tone_db=snd.room_tone_db if sl.room_tone else None)
    plan.score = plan_score(sl, bible)
    for a in plan.score.acts:
        plan.music.append(MusicCue(a.mood, a.start, a.end, a.act))
    if sl.acts and snd.act_risers:
        for a in plan.score.acts[1:]:
            plan.sfx.append(Cue("riser", max(0.0, a.start - 2.4), snd.sfx_gain_db - 4, f"into act {a.act}"))
            plan.sfx.append(Cue("sub_drop", a.start, snd.sfx_gain_db - 2, f"act {a.act} lands"))
    last_hit = -99.0
    for b in sl.beats:
        for fx in b.sfx:
            plan.sfx.append(Cue(fx.id, b.start + fx.offset, fx.gain_db, f"{b.id} declared"))
        if snd.transition_whooshes and b.transition_in in (Transition.whip, Transition.crossfade) and b.start > 0:
            plan.sfx.append(Cue("whoosh", max(0.0, b.start - 0.25), snd.sfx_gain_db - 3, f"{b.id} {b.transition_in.value}"))
        if snd.reveal_hits:
            moments = [b.start + (sp.at or 0.0) for sp in b.sync if sp.event in (SyncEvent.land, SyncEvent.hit, SyncEvent.reveal)]
            if b.energy == Energy.hold:
                moments.append(b.start)
            for t in moments[:1]:
                if t - last_hit >= min_gap and not any(abs(c.at - t) < 0.3 for c in plan.sfx):
                    plan.sfx.append(Cue("hit", t, snd.sfx_gain_db, f"{b.id} reveal"))
                    last_hit = t
    words = alignment.words
    for a, b in zip(words, words[1:], strict=False):
        if b.start - a.end >= silence_s:
            plan.silences.append((round(a.end + 0.1, 3), round(b.start - 0.05, 3)))
    if snd.source_audio:
        _plan_ambience(plan, sl, snd)
    plan.sfx.sort(key=lambda c: c.at)
    return plan


def judge_source_audio(path: Path) -> tuple[bool, str]:
    """Is a clip's own sound worth hearing? Cheap local judgement, no model call."""
    from .providers.local import read_wav
    try:
        x, _ = read_wav(path)
    except Exception as e:  # noqa: BLE001
        return False, f"unreadable ({e.__class__.__name__})"
    if x.ndim > 1:
        x = x.mean(axis=1)
    if len(x) < SR // 4:
        return False, "too short"
    rms = float(np.sqrt(np.mean(x ** 2)) + 1e-12)
    db = 20 * math.log10(rms)
    if db < -55:
        return False, f"near-silent ({db:.0f} dBFS)"
    if float(np.mean(np.abs(x) > 0.98)) > 0.002:
        return False, "clipped"
    # music-like: a few strong stable spectral peaks across the clip (tonal, not ambience)
    n = 4096
    frames = [x[i:i + n] for i in range(0, len(x) - n, n)][:24]
    if frames:
        spec = np.mean([np.abs(np.fft.rfft(f * np.hanning(n))) for f in frames], axis=0)
        flat = float(np.exp(np.mean(np.log(spec + 1e-9))) / (np.mean(spec) + 1e-9))
        if flat < 0.02:
            return False, f"tonal/music-like (flatness {flat:.3f}): would fight the score"
    return True, f"ambience at {db:.0f} dBFS"


def _plan_ambience(plan: SoundPlan, sl: ShotList, snd) -> None:
    from .schemas.editorial import EditorialPurpose
    for i, b in enumerate(sl.beats):
        src = b.asset.source_audio
        if not src or not Path(src).exists():
            continue
        ok, why = judge_source_audio(Path(src))
        if not ok:
            plan.skipped_ambience[b.id] = why
            continue
        purposes = set(b.editorial.purposes) if b.editorial else set()
        prev = sl.beats[i - 1] if i else None
        # J-cut: hear the place a moment before we see it, when the shot establishes it
        lead = 0.0
        if EditorialPurpose.establish in purposes or b.picture_offset or (prev and prev.asset.source_audio is None
                                                                          and b.duration >= 3):
            lead = min(0.6, b.start, b.asset.source_audio_preroll)  # only as much lead as the clip's own pre-roll
        gain = snd.source_audio_db
        breath = [s for s in plan.silences if s[0] < b.end and s[1] > b.start]
        if breath:
            gain += 8  # the narration pauses: let the footage speak
        plan.ambience.append(AmbienceCue(Path(src), round(b.start - lead, 3), gain, fade_in=max(0.15, lead),
                                         skip=round(b.asset.source_audio_preroll - lead, 3),
                                         fade_out=0.25, beat_id=b.id,
                                         why=f"{b.id}: {why}" + (f", J-cut {lead:.1f}s" if lead else "")
                                             + (", lifted in a pause" if breath else "")))


# ---------- synthesis (test-grade, deterministic) ----------

def _env(n: int, attack: float, release: float) -> np.ndarray:
    t = np.arange(n) / SR
    return np.minimum(1, t / max(attack, 1e-3)) * np.exp(-t / max(release, 1e-3))


def _bandnoise(n: int, rng, lo: float, hi: float) -> np.ndarray:
    spec = np.fft.rfft(rng.normal(0, 1, n))
    f = np.fft.rfftfreq(n, 1 / SR)
    spec[(f < lo) | (f > hi)] = 0
    x = np.fft.irfft(spec, n)
    return x / (np.abs(x).max() + 1e-9)


def synth_sfx(kind: str, out: Path, *, seed: int = 0) -> Path:
    rng = _rng(kind, seed)
    if kind == "hit":
        n = int(1.6 * SR)
        t = np.arange(n) / SR
        boom = np.sin(2 * np.pi * (55 * np.exp(-t * 2.2) + 38) * t) * _env(n, 0.003, 0.45)
        click = _bandnoise(n, rng, 1500, 6000) * _env(n, 0.001, 0.02) * 0.5
        x = boom + click
    elif kind == "sub_drop":
        n = int(2.0 * SR)
        t = np.arange(n) / SR
        x = np.sin(2 * np.pi * (70 * np.exp(-t * 1.5) + 28) * t) * _env(n, 0.01, 0.8)
    elif kind == "riser":
        n = int(2.4 * SR)
        t = np.arange(n) / SR
        prog = t / t[-1]
        noise = _bandnoise(n, rng, 400, 9000) * prog ** 2.5
        tone = np.sin(2 * np.pi * (180 + 520 * prog ** 2) * t) * prog ** 3 * 0.4
        x = (noise * 0.7 + tone) * np.minimum(1, (t[-1] - t) / 0.03)
    elif kind == "whoosh":
        n = int(0.7 * SR)
        t = np.arange(n) / SR
        shape = np.sin(np.pi * t / t[-1]) ** 2
        x = _bandnoise(n, rng, 300, 5000) * shape
    elif kind == "room_tone":
        n = int(10 * SR)
        white = rng.normal(0, 1, n)
        spec = np.fft.rfft(white) / np.sqrt(np.maximum(np.fft.rfftfreq(n, 1 / SR), 20))
        x = np.fft.irfft(spec, n)
        x = x / (np.abs(x).max() + 1e-9) * 0.5
    else:
        raise ValueError(f"unknown sfx '{kind}'")
    write_wav(out, (x / (np.abs(x).max() + 1e-9) * 0.9).astype(np.float32))
    return out


def synth_music(mood: str, seconds: float, out: Path, *, seed: int = 7, fade: float = 0.8) -> Path:
    """A flat bed for one mood (kept for callers; the score itself comes from `music.render_score`)."""
    return synth_bed(mood, seconds, out, seed=seed)


def _fade(src: Path, out: Path, fade_in: float, fade_out: float, skip: float = 0.0) -> Path:
    from .providers.local import read_wav
    x, _ = read_wav(src, SR)
    x = x.astype(np.float32)
    if x.ndim > 1:
        x = x.mean(axis=1)
    if skip > 0:
        x = x[int(skip * SR):]
    n = len(x)
    a, b = min(n, int(fade_in * SR)), min(n, int(fade_out * SR))
    if a:
        x[:a] *= np.linspace(0, 1, a)
    if b:
        x[n - b:] *= np.linspace(1, 0, b)
    write_wav(out, x)
    return out


def _ledger_tracks(used: list, ledger, video_id: str | None) -> list:
    from .ledger import RenderBlocked, new_id
    from .schemas.ledger import ATTRIBUTION_REQUIRED, LedgerEntry, LicenseType
    if ledger is None or not video_id:
        raise RenderBlocked([f"music: licensed track {t.path.name} used with no rights ledger" for t, *_ in used])
    entries = []
    for track, mood, at, seconds in used:
        rec = track.record or {}
        lt = rec.get("license_type", "stock_subscription")
        try:
            lt = LicenseType(lt)
        except ValueError:
            raise RenderBlocked([f"music: {track.path.name} has unknown license_type '{lt}'"]) from None
        if not rec.get("source_url"):
            raise RenderBlocked([f"music: {track.path.name} has no source_url in its licence record"])
        entries.append(ledger.add(LedgerEntry(
            id=new_id(), video_id=video_id, asset_uri=str(track.path), source_url=rec.get("source_url"),
            source_name=rec.get("source", "local music library"), license_type=lt, license_detail=track.license,
            creator=rec.get("creator"), license_url=rec.get("license_url"), clip_seconds_used=seconds,
            attribution_text=rec.get("attribution") or (
                f"{rec.get('title') or track.path.stem} by {rec.get('creator') or 'unknown artist'} ({track.license})"
                if lt in ATTRIBUTION_REQUIRED else None),
            verified=bool(rec.get("verified", False)),
            notes=f"music bed, mood {mood}, from {at:.1f}s",
            review_note=None if rec.get("verified") else "confirm the music licence covers this channel and platform")))
    return entries


def render_sound(plan: SoundPlan, workdir: Path, bible: ChannelBible, duration: float, *,
                 ledger=None, video_id: str | None = None) -> dict:
    """Synthesize the plan's assets. Returns mix() arguments: music, sfx, room_tone, dips.

    Licensed library tracks are third-party assets: each one used gets a rights-ledger entry here,
    before the mix, and a render that uses one without a ledger is refused."""
    from .audio import SfxPlacement

    workdir.mkdir(parents=True, exist_ok=True)
    score = plan.score
    if score is None and plan.music:  # a hand-built plan: score its music cues as acts
        score = plan_score(_NoBeats(duration), bible, spans=[(m.act, m.mood, m.start, m.end) for m in plan.music])
    used: list = []
    music = render_score(score, workdir, bible, used=used) if score else []
    if used:
        _ledger_tracks(used, ledger, video_id)
    cache: dict[str, Path] = {}
    sfx = []
    for c in plan.sfx:
        if c.kind not in cache:
            cache[c.kind] = synth_sfx(c.kind, workdir / f"sfx_{c.kind}.wav")
        sfx.append(SfxPlacement(cache[c.kind], c.at, c.gain_db))
    for k, a in enumerate(plan.ambience):
        faded = workdir / f"amb_{k:02d}_{a.beat_id}.wav"
        _fade(a.path, faded, a.fade_in, a.fade_out, a.skip)
        sfx.append(SfxPlacement(faded, max(0.0, a.at), a.gain_db))
    room = None
    if plan.room_tone_db is not None:
        room = (synth_sfx("room_tone", workdir / "room_tone.wav"), plan.room_tone_db)
    snd = bible.sound
    duck = {"threshold": snd.duck_threshold, "ratio": snd.duck_ratio, "attack": snd.duck_attack_ms,
            "release": snd.duck_release_ms}
    return {"music": music, "sfx": sfx, "room_tone": room, "music_dips": plan.silences, "duck": duck}


@dataclass
class _NoBeats:
    """Stands in for a shot list when only music cues are known."""
    duration: float
    beats: tuple = ()
