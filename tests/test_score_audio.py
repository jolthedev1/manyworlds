"""The audio layer (studio/score): loudness, cue sheet, generation providers (mocked), fitting, SFX kit
and placer, mix and QC. Offline and deterministic: synthetic signals, a fake RunPod transport, a fake
Stable Audio runner."""

from __future__ import annotations

import base64
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from studio.score import aio, qc
from studio.score.cues import (Cue, CueSheet, Section, build_cue_sheet, detect_moments, find_phrase,
                               picture_moments, relative_major, sections_from_phrases, select_moments)
from studio.score.fit import hits_on_downbeats, render_cue
from studio.score.generate import (AceStepRunPod, Brief, StableAudio3Local, SynthGenerator, Take, ledger_entry,
                                   music_generator)
from studio.score.loudness import integrated_lufs, limit, master, true_peak_db
from studio.score.mix import MixSettings, build_mix, duck_gain, speech_envelope
from studio.score.place import Placement, place_sfx
from studio.score.sfx import DESIGNS, SfxKit, note_hz

SR = aio.SR
HAS_FFMPEG = shutil.which("ffmpeg") is not None
needs_ffmpeg = pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")


def tone(seconds: float, f: float = 1000.0, amp: float = 0.5, stereo: bool = True) -> np.ndarray:
    t = np.arange(int(seconds * SR)) / SR
    x = amp * np.sin(2 * np.pi * f * t)
    return np.stack([x, x], axis=1) if stereo else x


def click_take(seconds=30.0, bpm=96.0, offset=0.5, chord_hz=(146.83, 174.61, 220.0)) -> np.ndarray:
    """A synthetic 'take': accented downbeats every bar, a D-minor pad under it."""
    n = int(seconds * SR)
    t = np.arange(n) / SR
    x = 0.08 * sum(np.sin(2 * np.pi * f * t) for f in chord_hz)
    per = 60.0 / bpm
    m = int(0.03 * SR)
    tt = np.arange(m) / SR
    k = 0
    while offset + k * per < seconds - 0.1:
        i = int(round((offset + k * per) * SR))
        f, a = (1600, 0.9) if k % 4 == 0 else (1000, 0.4)
        x[i:i + m] += a * np.sin(2 * np.pi * f * tt) * np.exp(-tt / 0.008)
        k += 1
    return np.stack([x, x], axis=1) * 0.6


# ---------------------------------------------------------------- loudness

def test_k_weighted_loudness_of_a_1k_sine_matches_the_spec():
    # BS.1770: a 0 dBFS 1 kHz sine in one channel reads -3.01 LUFS
    x = tone(5.0, amp=1.0, stereo=False)
    assert integrated_lufs(x, SR) == pytest.approx(-3.01, abs=0.05)
    # the same sine in both channels is 3 dB louder
    assert integrated_lufs(np.stack([x, x], 1), SR) == pytest.approx(0.0, abs=0.06)


def test_gating_ignores_silence():
    x = np.concatenate([tone(4.0, amp=0.1), np.zeros((4 * SR, 2))])
    # silence is gated out; only the 400 ms blocks straddling the edge pull it down slightly
    assert integrated_lufs(x, SR) == pytest.approx(integrated_lufs(tone(4.0, amp=0.1), SR), abs=0.25)


def test_master_lands_on_target_with_a_true_peak_ceiling():
    rng = np.random.default_rng(0)
    x = rng.normal(0, 0.05, (10 * SR, 2))
    x[SR * 3:SR * 3 + 200] += 0.9  # a spike the limiter must catch
    y, rep = master(x, SR, lufs=-14.0, true_peak=-1.5)
    assert rep["lufs"] == pytest.approx(-14.0, abs=0.1)
    assert true_peak_db(y, SR) <= -1.45


def test_limiter_is_transparent_below_the_ceiling():
    x = tone(1.0, amp=0.2)
    assert np.allclose(limit(x, SR, -1.5), x)


@needs_ffmpeg
def test_loudness_agrees_with_ffmpeg(tmp_path):
    rng = np.random.default_rng(1)
    x = np.stack([rng.normal(0, 0.1, 6 * SR), rng.normal(0, 0.05, 6 * SR)], 1)
    p = aio.write(tmp_path / "n.wav", x)
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(p), "-af", "ebur128", "-f", "null", "-"],
                         capture_output=True, text=True, check=True).stderr
    ff = float([ln for ln in err.splitlines() if ln.strip().startswith("I:")][-1].split()[1])
    assert integrated_lufs(aio.read(p), SR) == pytest.approx(ff, abs=0.15)


# ---------------------------------------------------------------- cue sheet

WORDS = [("In", 0.0, 0.2), ("June", 0.2, 0.5), ("the", 0.5, 0.6), ("airline", 0.6, 1.0), ("did", 1.0, 1.2),
         ("some", 1.2, 1.4), ("math", 1.4, 1.7), ("in", 1.7, 1.8), ("public", 1.8, 2.2), ("and", 2.2, 2.3),
         ("the", 2.3, 2.4), ("answer", 2.4, 2.8), ("was", 2.8, 3.0), ("large", 3.0, 3.4),
         ("It", 4.3, 4.5), ("went", 4.5, 4.7), ("up", 4.7, 5.0),
         ("About", 5.6, 5.9), ("twenty", 5.9, 6.2), ("two", 6.2, 6.4), ("billion", 6.4, 6.9), ("dollars", 6.9, 7.3),
         ("Why", 7.8, 8.0), ("would", 8.0, 8.2), ("you", 8.2, 8.3), ("lend", 8.3, 8.6),
         ("So", 9.5, 9.7), ("they", 9.7, 9.9), ("built", 9.9, 10.2), ("a", 10.2, 10.3), ("cage", 10.3, 10.8)]
SCRIPT = ("In June the airline did some math in public and the answer was large. It went up. "
          "About twenty two billion dollars. Why would you lend? So they built a cage.")


def test_phrase_search_ignores_tts_splits():
    assert find_phrase(WORDS, "twenty-two billion") == 18
    with pytest.raises(LookupError):
        find_phrase(WORDS, "not in the narration")


def test_moments_from_the_narration():
    ms = detect_moments(WORDS, SCRIPT)
    kinds = {(m.kind, m.text.split()[0]) for m in ms}
    assert ("reveal", "It") in kinds          # three words after a 0.9 s pause
    assert ("number", "twenty") in kinds      # a spoken figure with a big unit
    assert ("question", "Why") in kinds
    assert ("turn", "So") in kinds
    rev = next(m for m in ms if m.kind == "reveal" and m.text.startswith("About"))
    assert "figure" in rev.why                # a reveal with a figure in it is stronger


def test_selection_keeps_hits_apart_and_suspends_on_questions():
    ms = select_moments(detect_moments(WORDS, SCRIPT), hit_gap=3.0, duration=60)
    hits = [m.t for m in ms if m.treat == "hit"]
    assert hits and all(b - a >= 3.0 for a, b in zip(hits, hits[1:], strict=False))
    assert next(m for m in ms if m.kind == "question").treat == "drop"


def test_picture_moments_from_the_render_plan():
    plan = {"fps": 30, "beats": [
        {"id": "n", "start_frame": 30, "duration_frames": 90, "kind": "graphic", "graphic": {"component": "big_number"}, "sync": []},
        {"id": "b", "start_frame": 120, "duration_frames": 90, "kind": "graphic", "graphic": {"component": "bar_chart"},
         "sync": [{"frame": 15, "event": "reveal", "target": "1"}]}]}
    ms = picture_moments(plan)
    assert [round(m.t, 2) for m in ms] == [1.75, 4.5]


def test_cue_sheet_groups_folds_and_round_trips(tmp_path):
    secs = [Section("hook", "hook", 0, 20), Section("stakes", "stakes", 20, 40), Section("q", "question", 40, 45),
            Section("find", "discovery", 45, 80), Section("end", "coda", 80, 110)]
    cs = build_cue_sheet(WORDS, secs, style="ledger_pulse", duration=110, script=SCRIPT)
    assert [c.sections for c in cs.cues] == [["hook", "stakes", "q"], ["find"], ["end"]]  # 5 s question folded
    assert cs.cues[-1].key == relative_major("D minor") == "F major"
    assert all(c.gen_seconds >= c.length for c in cs.cues)
    assert "[Outro - resolve to tonic]" in cs.cues[-1].structure
    p = cs.save(tmp_path / "cs.json")
    again = CueSheet.load(p)
    assert again.cues[0].intensity == cs.cues[0].intensity and again.sections[0].id == "hook"


def test_sections_anchor_to_phrases():
    secs = sections_from_phrases(WORDS, [("a", "hook", "In June"), ("b", "turn", "It went up"), ("c", "coda", "So they")], 12.0)
    assert secs[0].start == 0 and secs[1].start == pytest.approx(4.3 - 0.35) and secs[-1].end == 12.0


# ---------------------------------------------------------------- generation (mocked)

def _ogg_b64(x: np.ndarray, tmp: Path) -> str:
    w = aio.write(tmp / "src.wav", x)
    o = tmp / "src.ogg"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(w), "-c:a", "libvorbis", "-q:a", "6", str(o)], check=True)
    return base64.b64encode(o.read_bytes()).decode()


@needs_ffmpeg
def test_acestep_provider_with_a_fake_runpod(tmp_path):
    b64 = _ogg_b64(click_take(6.0), tmp_path)
    calls = []

    def transport(path, body=None):
        calls.append((path, body))
        if path == "run":
            return {"id": "job1"}
        seeds = [c for c in calls if c[0] == "run"][-1][1]["input"]["seeds"]
        return {"status": "COMPLETED", "executionTime": 12000,
                "output": {"takes": [{"seed": s, "audio_b64": b64, "format": "ogg", "seconds": 6.0, "vocal_share": 0.01,
                                      "stems": {"drums": b64, "other": b64}} for s in seeds], "lm": None, "timing": {}}}

    gen = AceStepRunPod("ep", transport=transport)
    brief = Brief("tense synth", "[Intro]", 96, "D minor", 6.0, mood="tense")
    takes = gen.generate(brief, tmp_path / "out", seeds=[5, 6], stems=True, cache=tmp_path / "cache")
    runs = [c[1]["input"] for c in calls if c[0] == "run"]
    assert [r["seeds"] for r in runs] == [[5], [6]]  # one seed per job keeps inline results small
    inp = runs[0]
    assert inp["bpm"] == 96 and inp["keyscale"] == "D minor" and inp["stems"]
    assert [t.seed for t in takes] == [5, 6] and all(t.path.exists() and t.stems["drums"].exists() for t in takes)
    assert takes[0].cost_usd > 0 and takes[0].meta["vocal_share"] == 0.01
    side = json.loads(takes[0].sidecar().read_text())
    assert side["licence"]["license_url"].endswith("Ace-Step1.5") and side["brief"]["caption"] == "tense synth"
    # the cache answers the second time: no new job, no cost
    n = len(calls)
    again = gen.generate(brief, tmp_path / "out2", seeds=[5], stems=True, cache=tmp_path / "cache")
    assert len(calls) == n and again[0].cost_usd == 0 and again[0].stems


def test_acestep_failure_is_an_error():
    def transport(path, body=None):
        return {"id": "j"} if path == "run" else {"status": "FAILED", "error": "boom"}
    with pytest.raises(RuntimeError, match="FAILED"):
        AceStepRunPod("ep", transport=transport).call({})


def test_stable_audio_provider_runs_the_cli(tmp_path):
    seen = []

    def runner(args):
        seen.append(args)
        aio.write(Path(args[args.index("--out") + 1]), click_take(3.0))

    gen = StableAudio3Local("medium", runner=runner)
    t = gen.generate(Brief("dark cello", bpm=84, seconds=3.0, negative="vocals", mood="tense"), tmp_path,
                     seeds=[3], cache=None)[0]
    a = seen[0]
    assert a[a.index("--dit") + 1] == "medium" and "84 BPM" in a[a.index("--prompt") + 1]
    assert a[a.index("--negative-prompt") + 1] == "vocals" and t.provider == "sa3"


def test_generator_from_env(monkeypatch):
    monkeypatch.setenv("STUDIO_MUSIC_GEN", "acestep:abc:acestep-v15-xl-turbo")
    g = music_generator()
    assert isinstance(g, AceStepRunPod) and g.endpoint == "abc" and g.model == "acestep-v15-xl-turbo"
    assert isinstance(music_generator("synth"), SynthGenerator)
    assert music_generator("sa3:sm-music").model == "sm-music"
    with pytest.raises(ValueError):
        music_generator("musicgen")


def test_ledger_entry_records_model_licence_prompt_seed(tmp_path):
    p = aio.write(tmp_path / "t.wav", click_take(1.0))
    t = Take(p, 42, "acestep", "acestep-v15-turbo", Brief("noir cello", "[Intro]", 84, "A minor", 30), 30.0)
    e = ledger_entry(t, "ep01", cue_id="cue01", seconds_used=28.5)
    notes = json.loads(e.notes)
    assert e.license_type.value == "generated" and "MIT" in e.license_detail
    assert notes["seed"] == 42 and notes["caption"] == "noir cello" and notes["model"] == "acestep-v15-turbo"
    assert e.content_sha256 and e.clip_seconds_used == 28.5


# ---------------------------------------------------------------- fitting

def _take(tmp_path, seconds=30.0, stems=False) -> Take:
    x = click_take(seconds)
    p = aio.write(tmp_path / "take.wav", x)
    st = {}
    if stems:
        st = {"drums": aio.write(tmp_path / "d.wav", x * 0.5), "other": aio.write(tmp_path / "o.wav", x * 0.5)}
    return Take(p, 1, "synth", "x", Brief("x", bpm=96, key="D minor", seconds=seconds), seconds, stems=st)


def test_reveal_reentry_lands_on_a_downbeat(tmp_path):
    take = _take(tmp_path, 40.0)
    cue = Cue("c", ["s"], "tense", 10.0, 40.0, 96, "D minor", "", "", [(0, 0.4), (29.9, 0.6)],
              hits=[22.0], dropouts=[(21.3, 22.0)])
    fc = render_cue(take, cue)
    (h, off), = hits_on_downbeats(fc, cue.hits)
    assert off is not None and abs(off) < 0.03
    # the drop-out is silent
    i0, i1 = int((21.45 - fc.t0) * SR), int((21.95 - fc.t0) * SR)
    assert np.abs(fc.audio[i0:i1]).max() < 1e-6


def test_short_take_loops_on_downbeats(tmp_path):
    take = _take(tmp_path, 12.0)
    cue = Cue("c", ["s"], "tense", 0.0, 40.0, 96, "D minor", "", "", [(0, 0.5), (39.9, 0.5)])
    fc = render_cue(take, cue)
    assert any("loop" in n for n in fc.notes)
    tail = fc.audio[int(30 * SR):int(38 * SR)]
    assert np.abs(tail).max() > 0.05  # still playing after the take ran out


def test_stems_follow_the_intensity_curve(tmp_path):
    take = _take(tmp_path, 40.0, stems=True)
    cue = Cue("c", ["s"], "tense", 0.0, 30.0, 96, "D minor", "", "", [(0, 0.1), (14.9, 0.1), (15.0, 0.9), (29.9, 0.9)])
    fc = render_cue(take, cue)
    q = np.sqrt(np.mean(fc.audio[int(4 * SR):int(12 * SR)] ** 2))
    loud = np.sqrt(np.mean(fc.audio[int(17 * SR):int(27 * SR)] ** 2))
    assert loud > q * 1.4  # drums came in


# ---------------------------------------------------------------- sfx

def test_every_design_is_finite_stereo_and_deterministic():
    for kind, fn in DESIGNS.items():
        a, b = fn(3, "D minor"), fn(3, "D minor")
        assert a.ndim == 2 and a.shape[1] == 2 and np.isfinite(a).all(), kind
        assert np.abs(a).max() <= 1.0 + 1e-6, kind
        assert np.array_equal(a, b), kind


def test_tonal_sfx_are_in_key():
    assert note_hz("A minor", 4) == pytest.approx(440.0)
    assert note_hz("D minor", 2) == pytest.approx(73.42, abs=0.01)


def test_kit_uses_only_licensed_files(tmp_path):
    (tmp_path / "paper").mkdir()
    aio.write(tmp_path / "paper" / "a.wav", tone(0.3, 500, 0.3))
    kit = SfxKit(tmp_path)
    procedural = kit.get("paper", seed=0)
    assert not kit.used  # no sidecar: never used
    (tmp_path / "paper" / "a.json").write_text(json.dumps({"license": "CC0"}))
    got = kit.get("paper", seed=0)
    assert kit.used and kit.used[0]["license"] == "CC0" and len(got) != len(procedural)


PLAN = {"fps": 30, "beats": [
    {"id": "open", "start_frame": 0, "duration_frames": 120, "kind": "video", "transition_in": "hard_cut", "graphic_overlays": []},
    {"id": "num", "start_frame": 120, "duration_frames": 90, "kind": "graphic", "transition_in": "hard_cut",
     "graphic": {"component": "big_number", "props": {"count": "pop"}}, "sync": []},
    {"id": "roll", "start_frame": 210, "duration_frames": 90, "kind": "graphic", "transition_in": "hard_cut",
     "graphic": {"component": "big_number", "props": {"count": "roll"}}, "sync": [{"frame": 27, "event": "land"}]},
    {"id": "doc", "start_frame": 300, "duration_frames": 150, "kind": "graphic", "transition_in": "hard_cut",
     "graphic": {"component": "document", "props": {}}, "sync": [{"frame": 60, "event": "highlight"}]},
    {"id": "bars", "start_frame": 450, "duration_frames": 150, "kind": "graphic", "transition_in": "hard_cut",
     "graphic": {"component": "bar_chart", "props": {}}, "sync": [{"frame": 30, "event": "reveal"}, {"frame": 60, "event": "reveal"}]},
    {"id": "map", "start_frame": 600, "duration_frames": 150, "kind": "graphic", "transition_in": "hard_cut",
     "graphic": {"component": "route_map", "props": {"draw_seconds": 1.0, "move_start_s": 2.0}}, "sync": []},
    {"id": "foot", "start_frame": 750, "duration_frames": 150, "kind": "video", "transition_in": "crossfade",
     "graphic_overlays": [{"component": "lower_third", "start_frame": 6}]},
    {"id": "endcard", "start_frame": 900, "duration_frames": 150, "kind": "graphic", "transition_in": "crossfade",
     "graphic": {"component": "title_card", "props": {}}, "sync": []}]}


def test_placer_reads_the_render_plan():
    pl = place_sfx(PLAN, None, whoosh_gap=4.0)
    kinds = [(p.kind, round(p.at, 2)) for p in pl]
    assert ("pop", 4.75) in kinds                      # pop count lands at min(0.3 * dur, 0.75 s)
    roll = next(p for p in pl if p.kind == "tick_roll")
    assert roll.at + roll.seconds == pytest.approx(7.9, abs=0.01)  # ticks end on the land frame
    assert ("paper", 10.05) in kinds and ("marker", 12.0) in kinds
    assert [round(p.at, 2) for p in pl if p.kind == "pop" and p.at > 14] == [16.0, 17.0]  # one per bar reveal
    assert any(p.kind == "zip" for p in pl) and any(p.kind == "blip" for p in pl)
    assert any(p.kind == "sub_drop" and p.at == 30.0 for p in pl)
    whooshes = [p.at for p in pl if p.kind == "whoosh" and "move" not in p.why]
    assert all(b - a >= 4.0 for a, b in zip(whooshes, whooshes[1:], strict=False))


def test_placer_hits_come_with_risers_and_win_clashes():
    sheet = CueSheet("ledger_pulse", 40, 96, "D minor", [Cue("c", [], "tense", 0, 40, 96, "D minor", "", "", [(0, .5)],
                                                            hits=[4.75])], [], [])
    pl = place_sfx(PLAN, sheet)
    at475 = [p.kind for p in pl if abs(p.at - 4.75) < 0.2]
    assert "impact" in at475 and "pop" not in at475
    assert any(p.kind == "riser" and p.at + p.seconds == pytest.approx(4.75) for p in pl)


# ---------------------------------------------------------------- mix

def test_ducking_starts_before_the_word():
    active = np.zeros(4 * SR)
    active[2 * SR:3 * SR] = 1
    g = duck_gain(active, -10.0, lookahead=0.08, attack=0.03, release=0.3)
    assert 20 * np.log10(g[int(1.99 * SR)]) < -3     # already dipping before speech
    assert 20 * np.log10(g[int(2.5 * SR)]) == pytest.approx(-10, abs=0.2)
    assert g[int(1.5 * SR)] == pytest.approx(1.0, abs=1e-3)


def test_mix_puts_music_under_speech_and_masters(tmp_path):
    vo = np.zeros((12 * SR, 2))
    vo[2 * SR:6 * SR] = tone(4.0, 220, 0.3)
    music = [(tone(12.0, 110, 0.3), 0.0)]
    pl = [Placement("impact", 8.0, -9.0, 1), Placement("riser", 5.8, -19.0, 2, seconds=2.2)]
    res = build_mix(vo, music, pl, SfxKit(), 12.0, MixSettings(end_fade=0.5))
    assert res.report["lufs"] == pytest.approx(-14.0, abs=0.15) and res.report["true_peak_db"] <= -1.45
    m = res.buses["music"]
    under = np.sqrt(np.mean(m[int(3 * SR):int(5 * SR)] ** 2))
    free = np.sqrt(np.mean(m[int(9 * SR):int(11 * SR)] ** 2))
    assert 20 * np.log10(free / under) > 8
    env = speech_envelope(vo)
    assert env[int(4 * SR)] == 1 and env[int(9 * SR)] == 0


# ---------------------------------------------------------------- qc

def test_key_and_tempo_estimates():
    x = click_take(20.0).mean(axis=1)
    key, conf = qc.estimate_key(x, SR)
    assert qc.key_matches(key, "D minor")
    bpm, pulse = qc.tempo(x, SR)
    assert qc.tempo_matches(bpm, 96) and pulse > 0.2
    assert qc.parse_key("Bb major") == (10, "major") and qc.parse_key("F#m") == (6, "minor")


def test_judge_flags_a_loop_pasted_thin_cue():
    bar = click_take(60 / 96 * 4, offset=0.0, chord_hz=(1500.0, 1800.0, 2200.0)).mean(axis=1)
    x = np.tile(bar, 12)
    rep = qc.judge_cue(qc.analyse(x, SR, bpm=96), bpm=96, wants_arc=True, vocal_stem_share=0.3)
    text = " ".join(rep.flags)
    assert "loop-pasted" in text and "thin" in text and "vocals" in text and "flat contour" in text
    assert rep.score < 5


def test_alignment_report():
    r = qc.alignment_report([1.0, 5.02, 9.3], [1.0, 5.0, 9.0])
    assert r["aligned"] == 2 and r["max_abs_ms"] == pytest.approx(300.0)


def test_keys_are_spelled_conventionally():
    assert relative_major("G minor") == "Bb major" and relative_major("C minor") == "Eb major"
    assert relative_major("A minor") == "C major" and relative_major("F# minor") == "A major"
    assert qc.parse_key("Bb major") == qc.parse_key("A# major")


def test_take_scoring_sinks_hard_flags_and_reads_clap_as_probabilities():
    from studio.score.pipeline import BAD, GOOD, clap_probs, take_score
    x = click_take(20.0).mean(axis=1)
    rep = qc.judge_cue(qc.analyse(x, SR, bpm=96), bpm=96, key="D minor")
    clean = qc.MusicReport(**{**rep.__dict__, "flags": []})
    dead = qc.MusicReport(**{**rep.__dict__, "flags": ["2.7s of dead air inside the cue"]})
    off_key = qc.MusicReport(**{**rep.__dict__, "flags": ["key A minor vs brief D minor"]})
    assert take_score(dead, None)[0] < take_score(clean, None)[0] - 9
    assert take_score(clean, None)[0] - take_score(off_key, None)[0] == pytest.approx(0.3)
    film = {GOOD[0]: 0.40, **{b: 0.10 for b in BAD}, GOOD[1]: 0.2}
    stock = {GOOD[0]: 0.10, **{b: 0.10 for b in BAD}, BAD[0]: 0.45, GOOD[1]: 0.1}
    g, b = clap_probs(film)
    assert g > 0.9 and b == pytest.approx(1 - g)
    assert take_score(clean, {"aesthetics": {"CE": 7, "PQ": 8}, "clap": film})[0] > \
        take_score(clean, {"aesthetics": {"CE": 7, "PQ": 8}, "clap": stock})[0] + 4


def test_pooled_generator_draws_from_every_member(tmp_path):
    from studio.score.generate import PooledGenerator

    def runner(args):
        aio.write(Path(args[args.index("--out") + 1]), click_take(2.0))

    pool = music_generator("synth+sa3:medium")
    assert isinstance(pool, PooledGenerator) and [m.provider for m in pool.members] == ["synth", "sa3"]
    pool.members[1]._run = runner
    takes = pool.generate(Brief("x", bpm=96, seconds=2.0, mood="tense"), tmp_path, seeds=[1, 2], cache=None)
    assert sorted(t.provider for t in takes) == ["sa3", "sa3", "synth", "synth"]
    assert len({t.path for t in takes}) == 4


def test_kit_rotates_file_variants(tmp_path):
    (tmp_path / "riser").mkdir()
    for k in range(2):
        aio.write(tmp_path / "riser" / f"r{k}.wav", tone(0.2 + 0.1 * k, 500, 0.3))
        (tmp_path / "riser" / f"r{k}.json").write_text(json.dumps({"license": "CC0"}))
    kit = SfxKit(tmp_path)
    # placement seeds of risers are all even (impact, riser, impact, riser, ...): still alternate
    lens = [len(kit.get("riser", seed=s)) for s in (2, 4, 6, 8)]
    assert lens[0] != lens[1] and lens[0] == lens[2] and lens[1] == lens[3]


def test_pick_takes_can_reuse_earlier_choices(tmp_path):
    from studio.score.pipeline import pick_takes
    sheet = CueSheet("ledger_pulse", 30, 96, "D minor", [Cue("c1", [], "tense", 0, 30, 96, "D minor", "", "", [(0, .5)])],
                     [], [])
    takes = []
    for s in (1, 2):
        p = aio.write(tmp_path / f"t{s}.wav", click_take(8.0))
        takes.append(Take(p, s, "synth", "x", Brief("x", bpm=96, seconds=8), 8.0))
    chosen, log = pick_takes(sheet, {"c1": takes}, None, judge=False, reuse={"c1": "t2.wav"})
    assert chosen["c1"].seed == 2 and log["c1"][0]["reused"]
