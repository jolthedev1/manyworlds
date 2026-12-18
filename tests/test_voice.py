"""Voice: section synthesis with provider timestamps, inline tags, exact pauses; espeak fallback; aligners."""
import sys
import types

import numpy as np

from studio.agents.voice import run_voice
from studio.align import map_to_tokens
from studio.providers import tts_provider
from studio.providers.base import SpeechResult, TTSProvider
from studio.providers.hosted import FishTTS
from studio.providers.local import SAMPLE_RATE, write_wav
from studio.schemas.voice import DirectedScript

SCRIPT = DirectedScript.model_validate({
    "video_id": "v", "channel": "c", "title": "T", "voice_id": "voice-1",
    "sections": [{"id": "s1", "title": "Open", "delivery": "urgent, low", "lines": [
        {"text": "United borrowed $6.8 billion.", "pause_after": 1.0, "direction": "let it land"},
        {"text": "Against its miles.", "pause_after": 0.3}]}]})


class FakeTimestampTTS(TTSProvider):
    """Speaks each word as 0.3 s of tone with 0.1 s gaps; '$6.8' comes back as three spoken words."""
    name, model = "fake", "fake-1"
    returns_timestamps = supports_inline_tags = True

    def __init__(self):
        self.texts = []

    tagged = staticmethod(FishTTS.tagged)

    def synthesize(self, text, out, *, voice_id, direction=""):
        self.texts.append(text)
        spoken = []
        for w in text.replace("[", " [").split():
            if w.startswith("[") or w.endswith("]") or ";" in w:
                continue
            spoken += ["six", "point", "eight"] if w == "$6.8" else [w.strip(".,")]
        sr, t, chunks, words = SAMPLE_RATE, 0.2, [np.zeros(int(0.2 * SAMPLE_RATE))], []
        for w in spoken:
            chunks += [0.3 * np.sin(np.arange(int(0.3 * sr)) / 8), np.zeros(int(0.1 * sr))]
            words.append((w, t, t + 0.3))
            t += 0.4
        write_wav(out, np.concatenate(chunks).astype(np.float32))
        return SpeechResult(out, t, 0.01, self.name, self.model, words=words)


def test_section_mode_uses_tags_timestamps_and_exact_pauses(tmp_path):
    tts = FakeTimestampTTS()
    res = run_voice(SCRIPT, tts, tmp_path)
    assert len(tts.texts) == 1  # one call per section
    assert tts.texts[0].startswith("[urgent, low; let it land] United")
    w = res.alignment.words
    assert [x.word for x in w] == ["United", "borrowed", "$6.8", "billion.", "Against", "its", "miles."]
    # pause between "billion." and "Against" is at least the directed 1.0 s
    assert w[4].start - w[3].end >= 0.99
    assert "timestamps" in res.alignment.method and not res.qc.test_only_voice


def test_espeak_is_test_only_fallback(tmp_path, monkeypatch):
    monkeypatch.delenv("FISH_API_KEY", raising=False)
    monkeypatch.delenv("STUDIO_TTS", raising=False)
    tts = tts_provider()
    assert tts.name.startswith("espeak") and tts.test_only
    res = run_voice(SCRIPT, tts, tmp_path)
    assert res.qc.test_only_voice and "syllable-weight" in res.alignment.method


def test_fish_is_default_when_key_set(monkeypatch):
    monkeypatch.setenv("FISH_API_KEY", "k")
    monkeypatch.delenv("STUDIO_TTS", raising=False)
    assert tts_provider().name == "fish"


def test_fish_request_shape(tmp_path, monkeypatch):
    """The SDK call FishTTS makes (fake client): model, tags, a sample rate Fish accepts (verified live
    2026-12-13: 48 kHz WAV is an HTTP 400), resampled to our 48 kHz master, timestamps used."""
    calls = {}

    class Res:
        segments = [types.SimpleNamespace(text="Hello", start=0.1, end=0.4)]

        def __init__(self, audio):
            self.audio = audio

    def convert_with_timestamps(**kw):
        calls.update(kw)
        p = tmp_path / "src.wav"
        write_wav(p, np.zeros(SAMPLE_RATE // 2, dtype=np.float32), rate=24000)
        return Res(p.read_bytes())

    client = types.SimpleNamespace(tts=types.SimpleNamespace(convert_with_timestamps=convert_with_timestamps))
    tts = FishTTS("s3-pro", client=client)
    r = tts.synthesize(FishTTS.tagged("Hello.", "wry"), tmp_path / "o.wav", voice_id="abc")
    assert calls["text"] == "[wry] Hello." and calls["model"] == "s3-pro" and calls["reference_id"] == "abc"
    assert calls["config"].sample_rate in (8000, 16000, 24000, 32000, 44100) and calls["format"] == "wav"
    assert r.words == [("Hello", 0.1, 0.4)]
    import wave
    with wave.open(str(r.path)) as w:
        assert w.getframerate() == 48000
    assert r.cost_usd > 0
    free = FishTTS("s2.1-pro-free", client=client).synthesize("Hello.", tmp_path / "f.wav", voice_id="abc")
    assert free.cost_usd == 0.0


def test_map_to_tokens_interpolates_unmatched():
    toks = ["Mileage", "Plus", "was", "worth", "$22", "billion."]
    timed = [("Mileage", 0.0, 0.3), ("Plus", 0.3, 0.5), ("was", 0.6, 0.7), ("worth", 0.7, 0.9),
             ("twenty", 1.0, 1.2), ("two", 1.2, 1.4), ("billion", 1.5, 1.9)]
    t = map_to_tokens(toks, timed)
    assert t[4][0] >= 0.9 and t[4][1] <= 1.5 and t[5] == (1.5, 1.9)
    assert all(b[0] >= a[1] for a, b in zip(t, t[1:], strict=False))


def test_whisperx_aligner_is_used_when_selected(tmp_path, monkeypatch):
    fake = types.ModuleType("whisperx")
    fake.load_audio = lambda p: np.zeros(16000 * 10)
    fake.load_align_model = lambda language_code, device: ("m", {})
    fake.align = lambda segs, m, meta, wav, device, return_char_alignments: {"word_segments": [
        {"word": w, "start": 1.0 + i, "end": 1.5 + i} for i, w in enumerate(segs[0]["text"].split())]}
    monkeypatch.setitem(sys.modules, "whisperx", fake)
    res = run_voice(SCRIPT, FakeTimestampTTS(), tmp_path, aligner="whisperx")
    assert res.alignment.method.endswith("+whisperx")
    assert res.alignment.words[0].start == 1.0
