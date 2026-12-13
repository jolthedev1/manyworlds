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
