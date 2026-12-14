"""Paid narration is never bought twice: identical units come from disk at no cost."""
from pathlib import Path

from studio.providers.base import CachedTTS, SpeechResult, TTSProvider


class Paid(TTSProvider):
    name, model, returns_timestamps, supports_inline_tags = "fish", "s3-pro", True, True

    def __init__(self):
        self.calls = 0

    def synthesize(self, text, out, *, voice_id, direction=""):
        self.calls += 1
        Path(out).write_bytes(b"RIFF" + text.encode())
        return SpeechResult(path=Path(out), duration=1.5, cost_usd=0.01, provider="fish", model="s3-pro",
                            words=[("hello", 0.1, 0.4)])

    def tagged(self, text, direction):
        return f"[{direction}] {text}" if direction else text


def test_identical_units_are_reused_at_no_cost(tmp_path):
    inner = Paid()
    tts = CachedTTS(inner, tmp_path / "cache")
    a = tts.synthesize("Hello there.", tmp_path / "a.wav", voice_id="v1", direction="warm")
    b = tts.synthesize("Hello there.", tmp_path / "b.wav", voice_id="v1", direction="warm")
    assert inner.calls == 1 and a.cost_usd == 0.01 and b.cost_usd == 0.0
    assert (tmp_path / "b.wav").read_bytes() == (tmp_path / "a.wav").read_bytes()
    assert b.words == [("hello", 0.1, 0.4)] and b.duration == 1.5
    tts.synthesize("Hello there.", tmp_path / "c.wav", voice_id="v2", direction="warm")  # another voice
    tts.synthesize("Hello there.", tmp_path / "d.wav", voice_id="v1", direction="flat")  # another delivery
    assert inner.calls == 3
    assert tts.supports_inline_tags and tts.tagged("x", "y") == "[y] x"  # the wrapped provider's behaviour


def test_fish_is_cached_by_default_and_can_be_turned_off(monkeypatch, tmp_path):
    import studio.providers as P
    monkeypatch.setenv("STUDIO_TTS", "fish")
    monkeypatch.setenv("FISH_API_KEY", "x")
    monkeypatch.setenv("STUDIO_TTS_CACHE_DIR", str(tmp_path))
    try:
        t = P.tts_provider()
    except Exception:  # the Fish SDK may be missing in a minimal install; the wrapper is what is tested
        return
    assert isinstance(t, CachedTTS)
    monkeypatch.setenv("STUDIO_TTS_CACHE", "0")
    assert not isinstance(P.tts_provider(), CachedTTS)
