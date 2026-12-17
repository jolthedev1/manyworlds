"""Provider interfaces. Every model sits behind one of these, so swapping a model or
moving between Runpod and a hosted endpoint is a config change, not a code change."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path

from ..schemas.shotlist import Generation


class ProviderNotConfigured(RuntimeError):
    """Raised when a provider needs a key or endpoint that isn't set."""


@dataclass
class GeneratedMedia:
    path: Path
    generation: Generation
    cost_usd: float
    meta: dict = field(default_factory=dict)


@dataclass
class SpeechResult:
    path: Path
    duration: float
    cost_usd: float
    provider: str
    model: str
    words: list[tuple[str, float, float]] | None = None  # provider word timings (seconds into `path`), if any


class ImageProvider(ABC):
    name: str

    @abstractmethod
    def generate(self, prompt: str, out: Path, *, width: int, height: int, seed: int,
                 negative_prompt: str | None = None, style: str | None = None) -> GeneratedMedia: ...

    def estimate_usd(self, width: int, height: int) -> float:
        return 0.0


class VideoProvider(ABC):
    name: str

    @abstractmethod
    def image_to_video(self, image: Path, prompt: str, out: Path, *, seconds: float, seed: int) -> GeneratedMedia: ...

    def estimate_usd(self, seconds: float) -> float:
        return 0.0


class TTSProvider(ABC):
    name: str
    model: str
    test_only: bool = False          # espeak: never ship a video with it
    returns_timestamps: bool = False  # word timings come back with the audio
    supports_inline_tags: bool = False  # acting direction as inline [tags] in the text
    supports_pace: bool = False  # v1.9: synthesize(..., pace=) sets the speaking rate natively (else run_voice time-stretches)
    supports_marks: bool = False  # v1.9: mark() writes emphasis and beat cues into the text the model reads

    @abstractmethod
    def synthesize(self, text: str, out: Path, *, voice_id: str, direction: str = "") -> SpeechResult:
        """Providers with `supports_pace` also take `pace: float | None` (1.0 = the narrator's normal rate)."""

    def mark(self, text: str, *, emphasis: list[str] | tuple = (), beats: list[str] | tuple = ()) -> str:
        """Delivery cues in the provider's own markup. Default: none (beats still become exact silences
        in run_voice; emphasis is dropped)."""
        return text


class MusicProvider(ABC):
    name: str

    @abstractmethod
    def bed(self, mood: str, seconds: float, out: Path, *, seed: int, intensity: float = 0.5) -> GeneratedMedia:
        """A music bed for `mood`, `seconds` long; `intensity` (0..1) picks a calmer or busier one."""


class CachedTTS(TTSProvider):
    """Reuses narration already paid for: a unit with the same provider, model, voice, text and direction
    is copied from disk at no cost. A rerun after a crash, or a re-cut that keeps the script, never pays the
    voice provider twice. Free test voices (espeak) are not cached."""

    def __init__(self, inner: TTSProvider, root: Path):
        self.inner, self.root = inner, Path(root)
        self.name, self.model = inner.name, inner.model
        self.test_only, self.returns_timestamps = inner.test_only, inner.returns_timestamps
        self.supports_inline_tags = inner.supports_inline_tags
        self.supports_pace, self.supports_marks = inner.supports_pace, inner.supports_marks
        self.root.mkdir(parents=True, exist_ok=True)
        self.hits = self.misses = 0

    def __getattr__(self, name):  # tagged(), estimate_usd() ... of the wrapped provider
        return getattr(self.inner, name)

    def mark(self, text, *, emphasis=(), beats=()):
        return self.inner.mark(text, emphasis=emphasis, beats=beats)

    def _key(self, text: str, voice_id: str, direction: str, pace: float | None = None) -> str:
        import hashlib
        parts = [self.inner.name, self.inner.model, voice_id or "", direction, text]
        # rate settings join the key only when not neutral, so narration cached before v1.9 is still found
        speed = getattr(self.inner, "speed", 1.0) or 1.0
        rate = speed * (pace or 1.0)
        if abs(rate - 1.0) > 1e-6:
            parts.append(f"rate={rate:.4f}")
        return hashlib.sha256("\0".join(parts).encode()).hexdigest()[:32]

    def synthesize(self, text: str, out: Path, *, voice_id: str, direction: str = "", pace: float | None = None) -> SpeechResult:
        import json
        import shutil
        k = self._key(text, voice_id, direction, pace)
        wav, meta = self.root / f"{k}.wav", self.root / f"{k}.json"
        if wav.exists() and meta.exists():
            m = json.loads(meta.read_text())
            Path(out).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(wav, out)
            self.hits += 1
            return SpeechResult(path=Path(out), duration=m["duration"], cost_usd=0.0, provider=m["provider"],
                                model=m["model"], words=[tuple(w) for w in m["words"]] if m.get("words") is not None else None)
        self.misses += 1
        kw = {"pace": pace} if pace is not None and self.inner.supports_pace else {}
        res = self.inner.synthesize(text, out, voice_id=voice_id, direction=direction, **kw)
        shutil.copy(res.path, wav.with_suffix(".tmp"))
        wav.with_suffix(".tmp").replace(wav)
        meta.write_text(json.dumps({"duration": res.duration, "provider": res.provider, "model": res.model,
                                    "words": [list(w) for w in res.words] if res.words is not None else None}))
        return res
