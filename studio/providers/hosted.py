"""Hosted providers. UNTESTED: written against the providers' public API shapes but
never run, because this environment has no keys and their hosts are not on its network
allowlist. Verify each against current docs before first use.

- FalImageProvider / FalVideoProvider: fal.ai queue API (one key, many models: hosted
  Qwen-Image, FLUX, Seedance, Kling, Veo, LTX ...). Model ids are config.
- FishTTS: Fish Audio via its official SDK (structure verified against the SDK source; the
  live API itself is still unrun here).
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.request
from pathlib import Path

from ..schemas.shotlist import Generation
from .base import GeneratedMedia, ImageProvider, ProviderNotConfigured, SpeechResult, TTSProvider, VideoProvider
from .local import wav_duration


def _http(method: str, url: str, headers: dict, body: dict | None = None, timeout: int = 120) -> dict:
    if method == "POST":   # a submission is the paid call; polling its status is free
        from ..spend import authorize
        authorize(f"fal.ai ({url.rsplit('/', 1)[-1]})")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def _download(url: str, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url, timeout=300) as r, open(out, "wb") as f:
        f.write(r.read())


class _Fal:
    base = "https://queue.fal.run"

    def __init__(self, model_id: str, usd_per_unit: float):
        self.key = os.environ.get("FAL_KEY")
        if not self.key:
            raise ProviderNotConfigured("set FAL_KEY to use fal.ai models")
        self.model_id, self.usd_per_unit = model_id, usd_per_unit

    def run(self, args: dict, poll_seconds: float = 2.0, timeout_s: float = 900) -> dict:
        h = {"Authorization": f"Key {self.key}"}
        sub = _http("POST", f"{self.base}/{self.model_id}", h, args)
        status_url, result_url = sub["status_url"], sub["response_url"]
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            st = _http("GET", status_url, h)
            if st.get("status") == "COMPLETED":
                return _http("GET", result_url, h)
            if st.get("status") in ("FAILED", "ERROR"):
                raise RuntimeError(f"fal job failed: {st}")
            time.sleep(poll_seconds)
        raise TimeoutError(f"fal job {self.model_id} timed out")


class FalImageProvider(ImageProvider):
    def __init__(self, model_id: str, usd_per_image: float):
        self.fal = _Fal(model_id, usd_per_image)
        self.name = f"fal:{model_id}"

    def estimate_usd(self, width, height):
        return self.fal.usd_per_unit

    def generate(self, prompt, out, *, width, height, seed, negative_prompt=None, style=None):
        args = {"prompt": prompt, "image_size": {"width": width, "height": height}, "seed": seed,
                "num_images": 1}
        if negative_prompt:
            args["negative_prompt"] = negative_prompt
        res = self.fal.run(args)
        _download(res["images"][0]["url"], out)
        gen = Generation(provider="fal", model=self.fal.model_id, prompt=prompt, negative_prompt=negative_prompt,
                         seed=res.get("seed", seed), params={"width": width, "height": height, "style": style})
        return GeneratedMedia(out, gen, self.fal.usd_per_unit)


class FalRoutedImageProvider(ImageProvider):
    """v1.3: send a compiled request (studio.art.prompts.Request) to whichever fal endpoint the style
    card chose for that image. UNTESTED live, like the rest of this module."""

    name = "fal:auto"

    def __init__(self):
        if not os.environ.get("FAL_KEY"):
            raise ProviderNotConfigured("set FAL_KEY to use fal.ai models")

    def estimate_usd(self, width, height):
        return 0.045  # the default hero model; actual cost is logged per request

    def generate_request(self, req, out: Path, *, seed: int | None = None) -> GeneratedMedia:
        fal = _Fal(req.endpoint, req.est_usd)
        args = dict(req.arguments)
        if seed is not None and "seed" not in args and req.family != "gpt_image":
            args["seed"] = seed
        res = fal.run(args)
        img = (res.get("images") or [res.get("image")])[0]
        _download(img["url"], out)
        gen = Generation(provider="fal", model=req.endpoint, prompt=req.prompt, negative_prompt=args.get("negative_prompt"),
                         seed=res.get("seed", seed), params={k: v for k, v in args.items() if k != "prompt"})
        return GeneratedMedia(out, gen, req.est_usd)

    def generate(self, prompt, out, *, width, height, seed, negative_prompt=None, style=None):
        from ..art.prompts import Request
        return self.generate_request(Request(endpoint="fal-ai/flux-2-pro", family="flux", prompt=prompt,
                                             arguments={"prompt": prompt, "image_size": {"width": width, "height": height}},
                                             est_usd=0.045), out, seed=seed)


class FalVideoProvider(VideoProvider):
    """Image-to-video on fal. Upload of the source image uses a data URI; large images
    should go through fal storage instead."""

    def __init__(self, model_id: str, usd_per_second: float):
        self.fal = _Fal(model_id, usd_per_second)
        self.name = f"fal:{model_id}"

    def estimate_usd(self, seconds):
        return self.fal.usd_per_unit * seconds

    def image_to_video(self, image, prompt, out, *, seconds, seed):
        import base64
        uri = "data:image/jpeg;base64," + base64.b64encode(Path(image).read_bytes()).decode()
        res = self.fal.run({"prompt": prompt, "image_url": uri, "duration": round(seconds), "seed": seed})
        _download(res["video"]["url"], out)
        gen = Generation(provider="fal", model=self.fal.model_id, prompt=prompt, seed=seed,
                         params={"seconds": seconds, "source_image": str(image)})
        return GeneratedMedia(out, gen, self.estimate_usd(seconds))


class FishTTS(TTSProvider):
    """Fish Audio TTS through Fish's official SDK (fish-audio-sdk, Apache-2.0), with word timestamps.

    Verified 2026-12-11 against the SDK source (v1.14.1) and Fish's fish-speech README, because
    docs.fish.audio is not reachable from the build sandbox:
    - models: "s3-pro" (SDK default), "drama-3", "s2.1-pro", ...; "s1" is deprecated (retired 2026-12-31).
    - acting direction: inline natural-language tags in square brackets, anywhere in the text,
      e.g. "[whisper]", "[excited]", "[angry]", "[laughing]", "[pause]". Tags are not timed words.
    - `tts.convert_with_timestamps(...)` returns the audio plus per-word segments (punctuation
      excluded) in seconds from the start of the audio.
    Pricing is per UTF-8 byte of input and varies by model: set FISH_USD_PER_M_BYTES.

    v1.9 (voice bake-off, docs/research/VOICE.md):
    - the narrator is a voice designed for the channel (Fish voice-design-1, no real person's likeness),
      saved as a private Fish voice; its id comes from the script's `voice_id` or FISH_VOICE_ID. With no
      reference Fish picks a different voice on every call, so a video changed narrator between sections:
      that now raises unless FISH_ALLOW_RANDOM_VOICE=1 (tests, quick drafts).
    - delivery: `pace` per call (Prosody speed x FISH_SPEED), and `mark()` puts "[emphasis]" before a
      stressed word and "[pause]" after a beat word. Both measured live on s3-pro and drama-3: the
      emphasised word is held ~0.08 s longer, "[pause]" gives ~0.4 s and "[long pause]" ~0.9 s.
      Heavy markup made the read sound more mechanical in the blind panel, so run_voice sends at most
      one emphasis per line.
    """

    name = "fish"
    returns_timestamps = True
    supports_inline_tags = True
    supports_pace = True
    supports_marks = True

    def __init__(self, model: str = "s3-pro", usd_per_million_bytes: float | None = None, client=None,
                 speed: float | None = None):
        self.key = os.environ.get("FISH_API_KEY")
        # delivery pace: top explainer channels read at ~160-180 wpm; Fish's default lands near 130-145
        self.speed = speed if speed is not None else float(os.environ.get("FISH_SPEED", "1.0"))
        if not self.key and client is None:
            raise ProviderNotConfigured("set FISH_API_KEY to use Fish Audio")
        self.model = model
        self.rate = usd_per_million_bytes if usd_per_million_bytes is not None else float(
            os.environ.get("FISH_USD_PER_M_BYTES", "15"))
        self._client = client

    @property
    def client(self):
        if self._client is None:
            from fishaudio import FishAudio
            self._client = FishAudio(api_key=self.key)
        return self._client

    @staticmethod
    def tagged(text: str, direction: str) -> str:
        d = direction.strip().strip("[]()").strip()
        return f"[{d}] {text}" if d else text

    @staticmethod
    def mark(text: str, *, emphasis=(), beats=()) -> str:
        """Fish markup for stress and beats: "[emphasis] word" and "word, [pause]" (first match of each,
        case-insensitive, punctuation kept). Tags are not spoken and are not returned as timed words."""
        def norm(w):
            return re.sub(r"[^\w']", "", w.lower())
        toks = text.split(" ")
        emph, beat = {norm(w) for w in emphasis if norm(w)}, {norm(w) for w in beats if norm(w)}
        for i, t in enumerate(toks):
            k = norm(t)
            if k in emph:
                toks[i] = f"[emphasis] {t}"
                emph.discard(k)
            if k in beat and i < len(toks) - 1:
                toks[i] = f"{toks[i]} [pause]"
                beat.discard(k)
        return " ".join(toks)

    def voice(self, voice_id: str | None) -> str | None:
        v = voice_id if voice_id and not voice_id.startswith("REPLACE") else os.environ.get("FISH_VOICE_ID") or None
        if v is None and os.environ.get("FISH_ALLOW_RANDOM_VOICE") != "1":
            raise ProviderNotConfigured(
                "no narrator voice: set FISH_VOICE_ID (or the bible's voice_id) to the channel's Fish voice. Without "
                "one Fish picks a different voice on every call (FISH_ALLOW_RANDOM_VOICE=1 allows it for drafts)")
        return v

    def synthesize(self, text, out, *, voice_id, direction="", pace: float | None = None):
        from fishaudio import TTSConfig
        from fishaudio.types import Prosody
        body = self.tagged(text, direction)
        speed = round(min(2.0, max(0.5, self.speed * (pace or 1.0))), 3)
        cost = 0.0 if self.model.endswith("-free") else len(body.encode()) / 1e6 * self.rate
        if type(self.client).__module__.startswith("fishaudio"):   # an injected test client never spends
            from ..spend import authorize, record
            authorize(f"fish audio ({self.model})", cost)
            record(cost)
        res = self.client.tts.convert_with_timestamps(
            text=body, reference_id=self.voice(voice_id),
            format="wav", language="en", model=self.model,
            # Fish WAV accepts 8/16/24/32/44.1 kHz only (HTTP 400 on 48 kHz); we resample to 48 kHz after
            config=TTSConfig(format="wav", sample_rate=44100, latency="normal", normalize=True,
                             prosody=Prosody(speed=speed) if speed != 1.0 else None))
        out.parent.mkdir(parents=True, exist_ok=True)
        raw = out.with_suffix(".fish.wav")
        raw.write_bytes(res.audio)
        _to_48k_mono(raw, out)
        words = [(sg.text, float(sg.start), float(sg.end)) for sg in res.segments]
        return SpeechResult(out, wav_duration(out), cost, self.name, self.model,
                            words=words or None)


def _to_48k_mono(src: Path, dst: Path) -> None:
    import subprocess
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-ac", "1", "-ar", "48000",
                    "-c:a", "pcm_s16le", str(dst)], check=True)
