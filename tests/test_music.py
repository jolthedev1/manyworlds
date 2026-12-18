"""v1.8: the music director. Offline and deterministic: synthetic click tracks and shot lists."""

from __future__ import annotations

import json

import numpy as np
import pytest

from studio.music import (LocalMusicLibrary, analyse_track, is_reveal, plan_score, render_score, snap_cuts)
from studio.providers.local import SAMPLE_RATE as SR, read_wav, write_wav
from studio.schemas.shotlist import ShotList
from studio.schemas.voice import Word, WordAlignment

from .test_judges_render import BIBLE


def click_track(path, bpm=96.0, seconds=20.0, offset=0.37, accent=True):
    """Clicks on every beat; the downbeat click is louder and higher (the bar's accent)."""
    x = np.zeros(int(seconds * SR))
    per, k = 60.0 / bpm, 0
    m = int(0.03 * SR)
    tt = np.arange(m) / SR
    downbeats = []
    while offset + k * per < seconds - 0.1:
        t = offset + k * per
        i = int(round(t * SR))
        f, a = (1600, 0.9) if (k % 4 == 0 and accent) else (1000, 0.45)
        x[i:i + m] += a * np.sin(2 * np.pi * f * tt) * np.exp(-tt / 0.008)
        if k % 4 == 0:
            downbeats.append(t)
        k += 1
    write_wav(path, x)
    return downbeats


# words: 24 words of 0.3 s; 0.08 s between words, 0.3 s between beats (a pause to cut in)
def _alignment(n_beats=6, per_beat=4):
    words, t = [], 0.3
    for i in range(n_beats * per_beat):
        words.append(Word(word=f"w{i}", start=round(t, 3), end=round(t + 0.3, 3)))
        t += 0.3 + (0.3 if (i + 1) % per_beat == 0 else 0.08)
    return WordAlignment(audio_file="vo.wav", duration=round(t + 0.3, 3), words=words, method="test")


def _shotlist(al, acts=None):
    spec = [  # (energy, role, purposes)
        ("normal", "hook", []),
        ("normal", "setup", ["anticipation"]),
        ("normal", "payoff", ["reveal"]),
        ("high", "escalation", []),
        ("high", "escalation", []),
        ("hold", "payoff", []),
    ]
    beats = []
    for i, (energy, role, purposes) in enumerate(spec):
        beats.append({"id": f"b{i}", "words": {"from": 4 * i, "to": 4 * i + 3}, "intent": "show the thing",
                      "shot": {"type": "ai_still", "prompt_or_query": f"q{i}"}, "energy": energy, "role": role,
                      "editorial": {"purposes": purposes} if purposes else None})
    acts = acts if acts is not None else [
        {"id": "a1", "name": "Cold open", "start_word": 0},
        {"id": "a2", "name": "Escalation", "start_word": 12},
        {"id": "a3", "name": "Payoff", "start_word": 20, "music": "resolve"},
    ]
    sl = ShotList.model_validate({"video_id": "v", "channel": "c", "vo": {"file": "vo.wav", "alignment": "w.json"},
                                  "beats": beats, "acts": acts})
    return sl.resolve_timing(al)


@pytest.fixture
def timed():
    al = _alignment()
    return _shotlist(al), al


@pytest.mark.parametrize("bpm", [96.0, 72.0, 128.0])
def test_click_track_tempo_and_downbeats(tmp_path, bpm):
    truth = click_track(tmp_path / "click.wav", bpm=bpm)
    tr = analyse_track(tmp_path / "click.wav", mood="tense")
    assert abs(tr.bpm - bpm) <= 2.0
    assert len(tr.downbeats) >= len(truth) - 1
    for d in truth:
        assert min(abs(d - x) for x in tr.downbeats) <= 0.05
    for d in tr.downbeats:  # and no downbeat off the bar
        assert min(abs(d - x) for x in truth) <= 0.05


def test_dropout_precedes_every_reveal_and_hold(timed):
    sl, _ = timed
    plan = plan_score(sl, BIBLE)
    reveals = [b for b in sl.beats if is_reveal(b)]
    assert {b.id for b in reveals} == {"b2", "b5"}
    for b in reveals:
        d = next(d for d in plan.dropouts if d.beat_id == b.id)
        assert d.end == pytest.approx(b.start) and 0.4 - 1e-6 <= d.length <= 1.0 + 1e-6
        assert (b.start, b.id) in plan.reentries
    # the re-entry lands hotter than the silence before it, and the anticipation beat builds
    b1 = next(i for i in plan.intensity if i.beat_id == "b1")
    assert b1.v1 > b1.v0 and any(x[2] == "b1" for x in plan.builds)
    b2 = next(i for i in plan.intensity if i.beat_id == "b2")
    assert b2.v0 > b2.v1


def test_each_act_end_has_a_button(timed):
    sl, _ = timed
    plan = plan_score(sl, BIBLE)
    ends = [a.start for a in sl.acts[1:]] + [sl.duration]
    assert [a.end for a in plan.acts] == pytest.approx(ends)
    for act, end in zip(plan.acts, ends, strict=True):
        btn = act.button
        assert btn.act_end == pytest.approx(end)
        assert 0 <= end - btn.at <= 2.0
        assert act.bars[-1] == pytest.approx(btn.at, abs=1e-3)  # the button lands on a downbeat
        assert act.bars[0] == pytest.approx(act.start)
    kinds = [a.button.kind for a in plan.acts]
    # a2 ends where the hold beat b5 begins: it stops for the drop-out; the others resolve
    assert kinds == ["cadence", "stop", "cadence"]
    assert plan.acts[1].button.at == pytest.approx(next(d.start for d in plan.dropouts if d.beat_id == "b5"))


def test_bar_grid_fits_acts_at_bar_lines():
    from studio.music import _fit_bars
    bpm, bars = _fit_bars(10.0, 61.3, 92.0)  # a real act: whole bars, tempo nudged a little
    assert abs(bpm - 92.0) / 92.0 <= 0.08 and bars[0] == 10.0 and bars[-1] == pytest.approx(71.3)
    assert np.allclose(np.diff(bars), np.diff(bars)[0], atol=1e-3)
    bpm, bars = _fit_bars(0.0, 1.7, 76.0)  # a very short act keeps its tempo; the last bar is short
    assert abs(bpm - 76.0) / 76.0 <= 0.2 and bars[-1] == pytest.approx(1.7)


def test_act_moods_fall_back_to_music_by_stage(timed):
    sl, _ = timed
    stage = BIBLE.sound.music_by_stage
    plan = plan_score(sl, BIBLE)
    assert [a.mood for a in plan.acts] == [stage["cold_open"], stage["escalation"], "resolve"]
    # and the sound plan's music cues agree with the score
    from studio.sound import plan_sound
    al = _alignment()
    assert [m.mood for m in plan_sound(sl, al, BIBLE).music] == [a.mood for a in plan.acts]


def _inside_word(t, words):
    return any(w.start < t < w.end for w in words)


def test_snapped_cuts_stay_in_word_gaps_and_within_max_shift(timed):
    sl, al = timed
    b3, b4 = sl.beats[3], sl.beats[4]
    cut = b3.end
    gap = (al.words[b3.words.end].end, al.words[b4.words.start].start)
    # a music beat inside the gap (should win), one inside the next word (must not), one too far
    grid = [gap[0] + 0.05, al.words[b4.words.start].start + 0.05, cut + 0.5]
    out, changes = snap_cuts(sl, al, grid, max_shift=0.12)
    assert [(c.beat_id, c.next_id) for c in changes] == [("b3", "b4")]
    c = changes[0]
    assert c.new == pytest.approx(gap[0] + 0.05, abs=1e-3) and abs(c.shift) <= 0.12
    # only cuts inside the high-energy run move; nothing else changes
    for a, b in zip(sl.beats, out.beats, strict=True):
        if a.id not in ("b3", "b4"):
            assert (a.start, a.end) == (b.start, b.end)
    # invariants of resolve_timing: contiguous, never inside a word, every beat >= min_beat
    for prev, nxt in zip(out.beats, out.beats[1:], strict=False):
        assert prev.end == nxt.start and not _inside_word(prev.end, al.words)
    assert all(b.duration >= 0.4 for b in out.beats)
    # a grid point only inside a word, or beyond max_shift, moves nothing
    _, none = snap_cuts(sl, al, [cut + 0.13], max_shift=0.12)
    assert none == []
    in_word = [al.words[b4.words.start].start + 0.05, al.words[b3.words.end].end - 0.05]
    _, none = snap_cuts(sl, al, in_word, max_shift=0.3)  # in reach, but inside a word
    assert none == []


def test_snap_cuts_with_the_plan_grid_obeys_limits(timed):
    sl, al = timed
    plan = plan_score(sl, BIBLE)
    for max_shift in (0.05, 0.12, 0.3):
        out, changes = snap_cuts(sl, al, plan, max_shift=max_shift)
        for c in changes:
            assert abs(c.new - c.old) <= max_shift + 1e-9 and not _inside_word(c.new, al.words)
            assert min(abs(c.new - g) for g in plan.beat_times()) <= 1e-3
        for prev, nxt in zip(out.beats, out.beats[1:], strict=False):
            assert not _inside_word(prev.end, al.words)


def _mixdown(parts, seconds):
    buf = np.zeros(int(seconds * SR) + SR * 4)
    for p, start, _ in parts:
        x, _ = read_wav(p)
        i = int(round(start * SR))
        buf[i:i + len(x)] += x
    return buf


def _rms(x):
    return float(np.sqrt(np.mean(x ** 2)) + 1e-12)


def test_rendered_score_is_silent_in_dropouts(timed, tmp_path):
    sl, _ = timed
    plan = plan_score(sl, BIBLE)
    parts = render_score(plan, tmp_path / "m", BIBLE)
    assert len(parts) == len(plan.acts) and all(g == BIBLE.sound.music_gain_db for *_, g in parts)
    assert parts[0][1] == 0.0
    mix = _mixdown(parts, sl.duration)
    whole = _rms(mix[: int(sl.duration * SR)])
    assert whole > 0.01
    for d in plan.dropouts:
        win = mix[int(d.start * SR):int(d.end * SR)]
        assert _rms(win) < whole * 10 ** (-40 / 20), d  # at least 40 dB down: near-silence
        after = mix[int(d.end * SR):int((d.end + 0.4) * SR)]
        assert _rms(after) > whole * 0.3  # and it comes back on the reveal


def test_intensity_drives_layers(tmp_path):
    """A busier bed is brighter (upper partials) and has the bass and kick layers a calm one lacks."""
    from studio.music import synth_bed
    lo = read_wav(synth_bed("tense", 6.0, tmp_path / "lo.wav", intensity=0.15))[0]
    hi = read_wav(synth_bed("tense", 6.0, tmp_path / "hi.wav", intensity=0.95))[0]

    def bands(x):
        p = np.abs(np.fft.rfft(x[SR:4 * SR].astype(float))) ** 2
        f = np.fft.rfftfreq(3 * SR, 1 / SR)
        return p[f > 300].sum() / p.sum(), p[f < 90].sum() / p.sum()
    (bright_lo, low_lo), (bright_hi, low_hi) = bands(lo), bands(hi)
    assert bright_hi > 2 * bright_lo
    assert low_hi > 0.1 and low_lo < 0.01


def _library(tmp_path):
    root = tmp_path / "lib"
    (root / "tense").mkdir(parents=True)
    click_track(root / "tense" / "calm.wav", bpm=90, seconds=8.0, offset=0.0)
    click_track(root / "tense" / "busy.wav", bpm=120, seconds=8.0, offset=0.0)
    click_track(root / "tense" / "pirated.wav", bpm=100, seconds=8.0)
    (root / "library.json").write_text(json.dumps({
        "calm.wav": {"license": "CC-BY 4.0, Test Composer", "intensity": 0.2, "license_type": "cc_by",
                     "source_url": "https://example.org/calm", "attribution": "Calm by Test Composer (CC BY 4.0)"},
        "busy.wav": {"license": "library licence #42", "intensity": 0.9, "source_url": "https://example.org/busy"}}))
    return root


def test_local_music_library_picks_licensed_tracks_by_mood_and_intensity(tmp_path):
    from studio.providers import music_provider
    from studio.providers.local import SynthMusic
    root = _library(tmp_path)
    lib = LocalMusicLibrary(root)
    assert {t.path.name for t in lib.tracks} == {"calm.wav", "busy.wav"}
    assert lib.skipped == {"pirated.wav": "no license record"}
    assert lib.pick("tense", 0.1).path.name == "calm.wav"
    assert lib.pick("tense", 0.8).path.name == "busy.wav"
    assert lib.pick("drive", 0.5) is None
    busy = lib.pick("tense", 0.8)
    assert abs(busy.bpm - 120) <= 2
    # fitted on downbeats: looped past the track's own length, cut on a downbeat
    y, cut = LocalMusicLibrary.fit(busy, 13.0)
    assert len(y) / SR == pytest.approx(13.6, abs=0.01)
    assert cut <= 13.0 and min(abs(cut - (k * 2.0)) for k in range(8)) <= 0.06
    media = lib.bed("tense", 5.0, tmp_path / "bed.wav", seed=0, intensity=0.9)
    assert media.generation.params["license"] == "library licence #42"
    # the provider registry hands it out, with the synth for moods the library lacks
    prov = music_provider(root)
    assert isinstance(prov, LocalMusicLibrary) and isinstance(prov.fallback, SynthMusic)
    assert prov.bed("drive", 3.0, tmp_path / "d.wav", seed=0).generation.provider == "synth-pad"
    assert isinstance(music_provider(), SynthMusic)


def test_render_sound_uses_the_library_and_keeps_dropouts(timed, tmp_path):
    from studio.sound import plan_sound, render_sound
    sl, al = timed
    root = _library(tmp_path)
    bible = BIBLE.model_copy(update={"sound": BIBLE.sound.model_copy(update={"music_library": str(root)})})
    plan = plan_sound(sl, al, bible)
    import pytest
    from studio.ledger import RenderBlocked, RightsLedger
    from studio.db import connect
    with pytest.raises(RenderBlocked, match="no rights ledger"):
        render_sound(plan, tmp_path / "snd0", bible, sl.duration)
    ledger = RightsLedger(connect(tmp_path / "s.db"))
    args = render_sound(plan, tmp_path / "snd", bible, sl.duration, ledger=ledger, video_id="v1")
    entries = ledger.for_video("v1")
    assert entries and all(e.source_url and e.license_detail for e in entries)
    assert all(e.review_note for e in entries)  # unverified licences are flagged for a person
    assert args["duck"]["ratio"] == bible.sound.duck_ratio
    mix = _mixdown(args["music"], sl.duration)
    whole = _rms(mix[: int(sl.duration * SR)])
    assert whole > 0.005
    for d in plan.score.dropouts:
        assert _rms(mix[int(d.start * SR):int(d.end * SR)]) < whole * 10 ** (-40 / 20)


def test_old_bible_and_shotlist_data_still_load():
    from studio.schemas.channel import SoundDesign
    s = SoundDesign.model_validate({"music_gain_db": -18})
    assert s.music_library is None and s.snap_cuts_to_music and s.duck_ratio == 8.0


def test_script_section_music_fills_empty_act_moods():
    from types import SimpleNamespace as NS
    from studio.music import section_moods
    script = NS(sections=[NS(music="curious", lines=[NS(text="one two three")]),
                          NS(music="ominous", lines=[NS(text="four five"), NS(text="six")])])
    acts = [NS(music="", start_word=0), NS(music="", start_word=4), NS(music="triumphant", start_word=5)]
    assert section_moods(NS(acts=acts), script) == 2
    assert [a.music for a in acts] == ["curious", "ominous", "triumphant"]


def test_library_track_sets_the_bar_grid_and_the_button(timed, tmp_path):
    from studio.music import LocalMusicLibrary
    sl, _ = timed
    lib = LocalMusicLibrary(_library(tmp_path))
    plan = plan_score(sl, BIBLE, library=lib)
    with_track = [a for a in plan.acts if a.track is not None]
    assert with_track, "no act picked the library's tense tracks"
    for a in with_track:
        bar = 4 * 60.0 / a.track.bpm
        gaps = np.diff(a.bars)
        assert np.allclose(gaps, bar, atol=0.03), (a.track.bpm, gaps[:4])
        assert a.button.at == a.bars[-1] <= a.end
    # the render plays the same track the plan was built on
    used = []
    render_score(plan, tmp_path / "r", BIBLE, library=lib, used=used)
    assert {t.path.name for t, *_ in used} == {a.track.path.name for a in with_track}


def test_downbeats_match_fit_layout_for_looped_tracks(tmp_path):
    from studio.music import LocalMusicLibrary
    lib = LocalMusicLibrary(_library(tmp_path))
    tr = lib.tracks[0]
    seconds = tr.duration * 2.5
    downs = LocalMusicLibrary.downbeats(tr, seconds)
    _, cut = LocalMusicLibrary.fit(tr, seconds)
    assert max(d for d in downs if d <= seconds + 1e-6) == pytest.approx(cut, abs=1e-3)
    assert downs[-1] > tr.duration  # it really looped


def test_music_attributions_reach_the_description_credits(timed, tmp_path):
    from studio.db import connect
    from studio.ledger import RightsLedger, description_credits
    from studio.sound import plan_sound, render_sound
    sl, al = timed
    root = _library(tmp_path)
    (root / "library.json").write_text(json.dumps({  # a CC-BY track with no attribution text of its own
        "calm.wav": {"license": "CC BY 4.0", "license_type": "cc_by", "creator": "Test Composer", "intensity": 0.5,
                     "source_url": "https://example.org/calm", "title": "Calm"}}))
    bible = BIBLE.model_copy(update={"sound": BIBLE.sound.model_copy(update={"music_library": str(root)})})
    ledger = RightsLedger(connect(tmp_path / "c.db"))
    render_sound(plan_sound(sl, al, bible), tmp_path / "snd", bible, sl.duration, ledger=ledger, video_id="v2")
    text = description_credits(ledger, "v2")
    assert "Music: Calm by Test Composer (CC BY 4.0)" in text
    assert description_credits(ledger, "nothing") == ""


@pytest.mark.parametrize("bpm", [72.0, 90.0, 120.0])
def test_a_downbeat_at_time_zero_is_found(tmp_path, bpm):
    p = tmp_path / "z.wav"
    click_track(p, bpm=bpm, seconds=8.0, offset=0.0)
    t = analyse_track(p)
    assert t.downbeats[0] == pytest.approx(0.0, abs=0.01)
    assert t.beats[0] == pytest.approx(0.0, abs=0.01)


def test_library_analysis_is_cached_and_redone_when_a_file_changes(tmp_path, monkeypatch):
    import studio.music as music
    root = _library(tmp_path)
    first = {t.path.name: (t.bpm, t.downbeats) for t in LocalMusicLibrary(root).tracks}
    assert (root / music.ANALYSIS_CACHE).exists()
    calls = []
    real = music.analyse_track
    monkeypatch.setattr(music, "analyse_track", lambda p, **kw: calls.append(p.name) or real(p, **kw))
    again = LocalMusicLibrary(root).tracks
    assert calls == [] and {t.path.name: (t.bpm, t.downbeats) for t in again} == first
    assert {t.path.name: t.intensity for t in again} == {"calm.wav": 0.2, "busy.wav": 0.9}  # record still wins
    click_track(root / "tense" / "calm.wav", bpm=100, seconds=6.0, offset=0.0)  # replaced file
    LocalMusicLibrary(root).tracks
    assert calls == ["calm.wav"]


def test_library_key_ignores_its_own_cache_file(tmp_path):
    import studio.music as music
    from studio.schemas.channel import ChannelBible
    root = _library(tmp_path)
    bible = ChannelBible.model_validate(json.loads(open("fixtures/channel_business.json").read()))
    bible.sound.music_library = str(root)
    a = music._library_for(bible)
    a.tracks  # writes the cache
    assert music._library_for(bible) is a
