"""Provider registry: which implementation backs each job type, chosen by config/env.

STUDIO_IMAGE   = placeholder | fal:<model-id> | fal:auto | comfyui:<workflow> | openrouter:<model-id>
STUDIO_VIDEO   = none | fal:<model-id>
STUDIO_TTS     = fish | espeak (default: fish when FISH_API_KEY is set, else espeak as a test fallback)
STUDIO_ALIGNER = provider | whisperx   (forced alignment; default: the TTS's own timestamps)
Prices for hosted models come from STUDIO_IMAGE_USD / STUDIO_VIDEO_USD_PER_S.
"""

from __future__ import annotations

import os

from .base import (GeneratedMedia, ImageProvider, MusicProvider, ProviderNotConfigured, SpeechResult,
                   TTSProvider, VideoProvider)
from .local import EspeakTTS, PlaceholderImageProvider, SynthMusic


def image_provider(grade: str = "teal-amber") -> ImageProvider:
    spec = os.environ.get("STUDIO_IMAGE", "placeholder")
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
    raise ValueError(f"unknown STUDIO_VIDEO {spec}")


def tts_provider(model: str | None = None) -> TTSProvider:
    spec = os.environ.get("STUDIO_TTS") or ("fish" if os.environ.get("FISH_API_KEY") else "espeak")
    if spec == "espeak":
        return EspeakTTS()
    if spec == "fish":
        from .hosted import FishTTS
        return FishTTS(os.environ.get("FISH_MODEL") or model or "s3-pro")
    raise ValueError(f"unknown STUDIO_TTS {spec}")


def music_provider() -> MusicProvider:
    return SynthMusic()


__all__ = ["GeneratedMedia", "ImageProvider", "MusicProvider", "ProviderNotConfigured", "SpeechResult",
           "TTSProvider", "VideoProvider", "image_provider", "music_provider", "tts_provider", "video_provider"]
