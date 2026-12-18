"""Provider registry: which implementation backs each job type, chosen by config/env.

STUDIO_IMAGE   = placeholder | fal:<model-id> | fal:auto | comfyui:<workflow> | openrouter:<model-id>
STUDIO_VIDEO   = none | fal:<model-id> | comfyui:<workflow>   (self-hosted, e.g. comfyui:wan22-ti2v)
STUDIO_TTS     = fish | espeak (default: fish when FISH_API_KEY is set, else espeak as a test fallback)
                 fish reads FISH_VOICE_ID (the channel narrator), FISH_MODEL (s3-pro), FISH_SPEED (1.05)
STUDIO_ALIGNER = provider | whisperx   (forced alignment; default: the TTS's own timestamps)
STUDIO_MUSIC_LIBRARY = a folder of licensed music WAVs (each with a license record); unset: synth
Prices for hosted models come from STUDIO_IMAGE_USD / STUDIO_VIDEO_USD_PER_S.
"""

from __future__ import annotations

import os
from pathlib import Path

from .base import (GeneratedMedia, ImageProvider, MusicProvider, ProviderNotConfigured, SpeechResult,
                   TTSProvider, VideoProvider)
from .local import EspeakTTS, PlaceholderImageProvider, SynthMusic


def image_provider(grade: str = "teal-amber", spec: str | None = None) -> ImageProvider:
    """The image model STUDIO_IMAGE names (or `spec`, same syntax: the plates stage passes STUDIO_PLATES)."""
    spec = spec or os.environ.get("STUDIO_IMAGE", "placeholder")
    if spec == "placeholder":
        return PlaceholderImageProvider(grade)
    if spec == "fal:auto":  # v1.3: the style card picks the endpoint per image (hero, bulk, edit ...)
        from .hosted import FalRoutedImageProvider
        return FalRoutedImageProvider()
    if spec.startswith("fal:"):
        from .hosted import FalImageProvider
        return FalImageProvider(spec[4:], float(os.environ.get("STUDIO_IMAGE_USD", "0.03")))
    if spec.startswith("comfyui:"):  # self-hosted ComfyUI / RunPod serverless (providers/comfyui.py)
        from .comfyui import ComfyImageProvider
        return ComfyImageProvider(spec[8:])
    if spec.startswith("openrouter:"):  # v1.7: OpenRouter Images API, budget-guarded
        from .openrouter_image import OpenRouterImageProvider
        return OpenRouterImageProvider(spec[11:])
    raise ValueError(f"unknown STUDIO_IMAGE {spec}")


def video_provider() -> VideoProvider | None:
    spec = os.environ.get("STUDIO_VIDEO", "none")
    if spec == "none":
        return None
    if spec.startswith("fal:"):
        from .hosted import FalVideoProvider
        return FalVideoProvider(spec[4:], float(os.environ.get("STUDIO_VIDEO_USD_PER_S", "0.10")))
    if spec.startswith("comfyui:"):
        from .comfyui import ComfyVideoProvider
        return ComfyVideoProvider(spec[8:])
    raise ValueError(f"unknown STUDIO_VIDEO {spec}")


def tts_provider(model: str | None = None) -> TTSProvider:
    spec = os.environ.get("STUDIO_TTS") or ("fish" if os.environ.get("FISH_API_KEY") else "espeak")
    if spec == "espeak":
        return EspeakTTS()
    if spec == "fish":
        from .base import CachedTTS
        from .hosted import FishTTS
        tts = FishTTS(os.environ.get("FISH_MODEL") or model or "s3-pro")
        if os.environ.get("STUDIO_TTS_CACHE", "1") == "0":
            return tts
        root = os.environ.get("STUDIO_TTS_CACHE_DIR") or Path(__file__).resolve().parents[2] / "data" / "tts_cache"
        return CachedTTS(tts, root)  # paid narration is never bought twice
    raise ValueError(f"unknown STUDIO_TTS {spec}")


def music_provider(library: str | os.PathLike | None = None) -> MusicProvider:
    """Licensed tracks from a local library when one is configured (synth for moods it lacks),
    else the synth. The score itself is planned and shaped by `studio.music`."""
    root = library or os.environ.get("STUDIO_MUSIC_LIBRARY")
    if root and os.path.isdir(root):
        from ..music import LocalMusicLibrary  # lazy: studio.music imports the providers
        return LocalMusicLibrary(root, fallback=SynthMusic())
    return SynthMusic()


__all__ = ["GeneratedMedia", "ImageProvider", "MusicProvider", "ProviderNotConfigured", "SpeechResult",
           "TTSProvider", "VideoProvider", "image_provider", "music_provider", "tts_provider", "video_provider"]
