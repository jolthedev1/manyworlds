"""v1.9 delivery controls (beats, pace, emphasis) and the Fish narrator voice (docs/research/VOICE.md)."""
import types

import numpy as np
import pytest

from studio.agents.voice import BEAT_S, _beat_indices, _pace_runs, run_voice
from studio.providers.base import CachedTTS, ProviderNotConfigured, SpeechResult, TTSProvider
from studio.providers.hosted import FishTTS
from studio.providers.local import SAMPLE_RATE, read_wav, write_wav
from studio.schemas.voice import DirectedScript


def _script(**line2):
    return DirectedScript.model_validate({
        "video_id": "v", "channel": "c", "title": "T", "voice_id": "voice-1",
        "sections": [{"id": "s1", "title": "Open", "delivery": "wry", "lines": [
            {"text": "Multiply what it earned by twelve.", "pause_after": 0.5},
            {"text": "Not a plane. Not a ticket.", "pause_after": 0.5, **line2},
            {"text": "The frequent flyer program.", "pause_after": 0.3}]}]})


class Fake(TTSProvider):
    """Each spoken word is 0.3 s of tone, 0.05 s apart; [tags] are not spoken (like Fish)."""
    name, model = "fake", "fake-1"
    returns_timestamps = True
    supports_inline_tags = False

    def __init__(self, pace=False, marks=False):
        self.supports_pace, self.supports_marks = pace, marks
        self.calls = []

    def mark(self, text, *, emphasis=(), beats=()):
        return FishTTS.mark(text, emphasis=emphasis, beats=beats)

    def synthesize(self, text, out, *, voice_id, direction="", **kw):
        self.calls.append((text, kw))
        spoken = [w.strip(".,") for w in text.split() if not (w.startswith("[") or w.endswith("]"))]
        sr, t, chunks, words = SAMPLE_RATE, 0.1, [np.zeros(int(0.1 * SAMPLE_RATE), np.float32)], []
        for w in spoken:
            chunks += [0.3 * np.sin(np.arange(int(0.3 * sr)) / 8).astype(np.float32), np.zeros(int(0.05 * sr), np.float32)]
            words.append((w, t, t + 0.3))
            t += 0.35
        write_wav(out, np.concatenate(chunks))
        return SpeechResult(out, t, 0.0, self.name, self.model, words=words)


def _word(res, w):
    return next(x for x in res.alignment.words if x.word.strip(".,").lower() == w)


def test_pace_splits_the_section_and_goes_to_a_native_provider(tmp_path):
    tts = Fake(pace=True)
    run_voice(_script(pace=0.9), tts, tmp_path)
    assert [kw for _, kw in tts.calls] == [{}, {"pace": 0.9}, {}]  # three runs: normal, slower, normal
    assert _pace_runs(_script().sections[0].lines) == [_script().sections[0].lines]  # no pace: one call


def test_pace_without_native_support_time_stretches_the_unit(tmp_path):
    slow = run_voice(_script(pace=0.8), Fake(), tmp_path / "a")
    norm = run_voice(_script(), Fake(), tmp_path / "b")
    d_slow = _word(slow, "ticket").end - _word(slow, "not").start
    d_norm = _word(norm, "ticket").end - _word(norm, "not").start
    assert d_slow == pytest.approx(d_norm / 0.8, rel=0.05)
    y, sr = read_wav(slow.alignment.audio_file)
    assert sr == SAMPLE_RATE and abs(len(y) / sr - slow.alignment.duration) < 0.01


def test_beat_is_an_exact_silence_after_the_word(tmp_path):
    res = run_voice(_script(beats=["plane"]), Fake(), tmp_path)
    words = res.alignment.words
    i = next(k for k, w in enumerate(words) if w.word == "plane.")
    assert words[i + 1].start - words[i].end >= BEAT_S - 0.01
    assert _beat_indices(["Not", "a", "plane.", "Not", "a", "ticket."], ["ticket"]) == []  # never the last word


def test_marks_reach_a_marking_provider_with_one_emphasis_per_line(tmp_path):
    tts = Fake(marks=True)
    run_voice(_script(emphasis=["plane", "ticket"], beats=["plane"]), tts, tmp_path)
    text = tts.calls[0][0]
    assert "[emphasis] plane. [pause]" in text and "[emphasis] ticket" not in text


def test_fish_mark_syntax():
    assert FishTTS.mark("Multiply it by twelve. Answer: twenty-two billion.", emphasis=["Twelve"], beats=["twelve"]) == \
        "Multiply it by [emphasis] twelve. [pause] Answer: twenty-two billion."
    assert FishTTS.mark("No cues here.") == "No cues here."


def _fish_client(calls, tmp_path):
    def convert_with_timestamps(**kw):
        calls.update(kw)
        p = tmp_path / "src.wav"
        write_wav(p, np.zeros(4410, dtype=np.float32), rate=44100)
        return types.SimpleNamespace(audio=p.read_bytes(), segments=[types.SimpleNamespace(text="Hi", start=0.0, end=0.1)])
    return types.SimpleNamespace(tts=types.SimpleNamespace(convert_with_timestamps=convert_with_timestamps))


def test_fish_never_uses_a_random_voice(tmp_path, monkeypatch):
    calls = {}
    monkeypatch.delenv("FISH_VOICE_ID", raising=False)
    monkeypatch.delenv("FISH_ALLOW_RANDOM_VOICE", raising=False)
    tts = FishTTS("s3-pro", client=_fish_client(calls, tmp_path), speed=1.05)
    with pytest.raises(ProviderNotConfigured):
        tts.synthesize("Hi.", tmp_path / "a.wav", voice_id="REPLACE_WITH_FISH_VOICE_ID")
    monkeypatch.setenv("FISH_VOICE_ID", "narrator-1")
    tts.synthesize("Hi.", tmp_path / "a.wav", voice_id="REPLACE_WITH_FISH_VOICE_ID", pace=0.9)
    assert calls["reference_id"] == "narrator-1"
    assert calls["config"].prosody.speed == pytest.approx(0.945)  # FISH_SPEED x line pace
    tts.synthesize("Hi.", tmp_path / "a.wav", voice_id="script-voice")
    assert calls["reference_id"] == "script-voice" and calls["config"].prosody.speed == pytest.approx(1.05)
    monkeypatch.delenv("FISH_VOICE_ID")
    monkeypatch.setenv("FISH_ALLOW_RANDOM_VOICE", "1")
    tts.synthesize("Hi.", tmp_path / "a.wav", voice_id="")
    assert calls["reference_id"] is None


def test_cache_keys_rate_but_keeps_old_keys(tmp_path):
    inner = Fake(pace=True)
    c = CachedTTS(inner, tmp_path / "cache")
    legacy = c._key("Hello.", "v", "wry")
    assert c._key("Hello.", "v", "wry", None) == legacy and c._key("Hello.", "v", "wry", 0.9) != legacy
    c.synthesize("Hello there.", tmp_path / "a.wav", voice_id="v", pace=0.9)
    c.synthesize("Hello there.", tmp_path / "b.wav", voice_id="v", pace=0.9)
    c.synthesize("Hello there.", tmp_path / "c.wav", voice_id="v")
    assert [kw for _, kw in inner.calls] == [{"pace": 0.9}, {}]
    assert c.supports_pace and c.mark("a b", emphasis=["b"]) == "a [emphasis] b"
