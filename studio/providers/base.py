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

    @abstractmethod
    def synthesize(self, text: str, out: Path, *, voice_id: str, direction: str = "") -> SpeechResult: ...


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
        self.root.mkdir(parents=True, exist_ok=True)
        self.hits = self.misses = 0

    def __getattr__(self, name):  # tagged(), estimate_usd() ... of the wrapped provider
        return getattr(self.inner, name)

    def _key(self, text: str, voice_id: str, direction: str) -> str:
        import hashlib
        return hashlib.sha256("\0".join([self.inner.name, self.inner.model, voice_id or "", direction, text]).encode()).hexdigest()[:32]

    def synthesize(self, text: str, out: Path, *, voice_id: str, direction: str = "") -> SpeechResult:
        import json
        import shutil
        k = self._key(text, voice_id, direction)
        wav, meta = self.root / f"{k}.wav", self.root / f"{k}.json"
        if wav.exists() and meta.exists():
            m = json.loads(meta.read_text())
            Path(out).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(wav, out)
            self.hits += 1
            return SpeechResult(path=Path(out), duration=m["duration"], cost_usd=0.0, provider=m["provider"],
                                model=m["model"], words=[tuple(w) for w in m["words"]] if m.get("words") is not None else None)
        self.misses += 1
        res = self.inner.synthesize(text, out, voice_id=voice_id, direction=direction)
        shutil.copy(res.path, wav.with_suffix(".tmp"))
        wav.with_suffix(".tmp").replace(wav)
        meta.write_text(json.dumps({"duration": res.duration, "provider": res.provider, "model": res.model,
                                    "words": [list(w) for w in res.words] if res.words is not None else None}))
        return res
