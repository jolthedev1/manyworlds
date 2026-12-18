"""Local providers that need no keys. They exist so the whole pipeline runs end to end
before real models are connected. Output is clearly placeholder quality."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from ..schemas.shotlist import Generation
from .base import GeneratedMedia, ImageProvider, MusicProvider, ProviderNotConfigured, SpeechResult, TTSProvider

SAMPLE_RATE = 48000


def _rng(*parts) -> np.random.Generator:
    h = hashlib.sha256("|".join(map(str, parts)).encode()).digest()
    return np.random.default_rng(int.from_bytes(h[:8], "big"))


GRADES = {
    "teal-amber": ((14, 32, 40), (36, 70, 78), (226, 160, 82), (250, 214, 150)),
    "cold": ((10, 18, 30), (34, 52, 74), (150, 180, 210), (225, 235, 245)),
    "warm": ((30, 16, 10), (74, 42, 26), (230, 140, 60), (255, 220, 170)),
}

INTERIOR = ("office", "desk", "room", "cabin", "terminal", "interior", "bank", "boardroom", "lobby", "hall", "ledger", "vault")
CITY = ("city", "skyline", "street", "tower", "headquarters", "downtown", "building")


class PlaceholderImageProvider(ImageProvider):
    """Deterministic graded stand-in plates (no key needed), labelled STAND-IN.

    Not art: a moody, colour-graded plate in the channel's grade (light source, haze, bokeh,
    silhouettes, depth layers for parallax) so edits, compositing, texture and QC can be judged
    before a real image model is connected. The motif loosely follows the prompt (interior,
    city, open horizon).
    """

    name = "placeholder"

    def __init__(self, grade: str = "teal-amber"):
        self.grade = GRADES.get(grade, GRADES["teal-amber"])

    def generate(self, prompt, out, *, width, height, seed, negative_prompt=None, style=None):
        rng = _rng(prompt, seed)
        deep, mid, warm, hot = (np.array(c, dtype=np.float32) for c in self.grade)
        low = prompt.split(". ")[0].lower()  # the subject query, not the appended channel style
        motif = "interior" if any(k in low for k in INTERIOR) else "city" if any(k in low for k in CITY) else "horizon"
        h, w = height, width
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        yn, xn = yy / h, xx / w
        # graded sky/wall: deep at the top, mid in the middle, warm light low and to one side
        lx, ly = rng.uniform(0.1, 0.9), rng.uniform(0.3, 0.72)
        dist = np.sqrt(((xn - lx) * 1.6) ** 2 + (yn - ly) ** 2)
        glow = np.exp(-(dist ** 2) / 0.06)[..., None]
        base = deep * (1 - yn[..., None]) + mid * yn[..., None]
        px = base * (1 - glow * 0.9) + warm * glow * 0.9 + hot * np.exp(-(dist ** 2) / 0.004)[..., None] * 0.6
        img = Image.fromarray(np.clip(px, 0, 255).astype(np.uint8))
        d = ImageDraw.Draw(img, "RGBA")
        sil = tuple(int(v) for v in deep * 0.45)
        horizon = ly + rng.uniform(0.02, 0.08)
        if motif == "interior":
            # window wall with mullions, the light coming through it, a desk edge in the foreground
            x0, x1, y0, y1 = w * 0.08, w * 0.92, h * 0.12, h * 0.72
            for k in range(7):
                x = x0 + (x1 - x0) * k / 6
                d.rectangle([x - w * 0.006, y0, x + w * 0.006, y1], fill=sil + (235,))
            d.rectangle([x0, y0 - h * 0.012, x1, y0 + h * 0.006], fill=sil + (235,))
            d.rectangle([x0, y1, x1, y1 + h * 0.012], fill=sil + (235,))
            d.polygon([(0, h * 0.8), (w, h * 0.74), (w, h), (0, h)], fill=sil + (255,))
        elif motif == "city":
            x = 0.0
            while x < w:
                bw, bh = w * rng.uniform(0.03, 0.08), h * rng.uniform(0.12, 0.42)
                d.rectangle([x, horizon * h - bh, x + bw, h], fill=sil + (245,))
                for _ in range(int(bh / h * 30)):  # lit windows
                    wx, wy = rng.uniform(x + 3, x + bw - 6), rng.uniform(horizon * h - bh + 6, h * 0.95)
                    d.rectangle([wx, wy, wx + 4, wy + 6], fill=tuple(int(v) for v in hot) + (int(rng.uniform(60, 180)),))
                x += bw + w * rng.uniform(0.002, 0.012)
        else:
            d.rectangle([0, horizon * h, w, h], fill=sil + (255,))
            for k in range(40):  # converging lights along a horizon line
                t = k / 40
                px_ = w * (lx + (t - 0.5) * 1.4 * t)
                py_ = horizon * h + (h - horizon * h) * t ** 2
                r = 2 + 10 * t ** 2
                d.ellipse([px_ - r, py_ - r, px_ + r, py_ + r], fill=tuple(int(v) for v in hot) + (200,))
        # a large out-of-focus subject silhouette, placed per seed, so plates for similar prompts
        # differ in composition (and the duplicate check judges real near-duplicates only)
        cx, cy = w * rng.uniform(0.15, 0.85), h * rng.uniform(0.35, 0.75)
        if any(k in low for k in ("engine", "fan", "turbine", "wheel", "coin", "card", "lens")):
            R = h * rng.uniform(0.22, 0.4)
            d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=tuple(int(v) for v in warm) + (210,), width=int(R * 0.08))
            d.ellipse([cx - R * 0.25, cy - R * 0.25, cx + R * 0.25, cy + R * 0.25], fill=sil + (250,))
        elif any(k in low for k in ("cockpit", "window", "windshield")):
            d.polygon([(0, 0), (w, 0), (w, h * 0.3), (cx, h * 0.18), (0, h * 0.35)], fill=sil + (250,))
            d.rectangle([cx - w * 0.01, h * 0.18, cx + w * 0.01, h * 0.62], fill=sil + (250,))
            d.rectangle([0, h * 0.62, w, h], fill=sil + (255,))
        elif any(k in low for k in ("truck", "jet", "airliner", "aircraft", "plane", "hangar")):
            span = w * rng.uniform(0.35, 0.6)
            d.polygon([(cx - span / 2, cy), (cx + span / 2, cy - h * 0.04), (cx + span / 2, cy + h * 0.02),
                       (cx - span / 2, cy + h * 0.06)], fill=sil + (245,))
            d.polygon([(cx - span * 0.1, cy), (cx + span * 0.15, cy - h * 0.2), (cx + span * 0.22, cy - h * 0.2),
                       (cx + span * 0.12, cy + h * 0.02)], fill=sil + (245,))
        else:
            bw_, bh_ = w * rng.uniform(0.12, 0.3), h * rng.uniform(0.25, 0.55)
            d.rectangle([cx - bw_ / 2, h - bh_, cx + bw_ / 2, h], fill=sil + (235,))
        if rng.uniform(0, 1) < 0.5:
            img = img.transpose(Image.FLIP_LEFT_RIGHT)
        img = img.filter(ImageFilter.GaussianBlur(2.2))
        # bokeh in front, out of focus
        bok = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        bd = ImageDraw.Draw(bok)
        for _ in range(int(rng.uniform(14, 30))):
            r = rng.uniform(h * 0.01, h * 0.05)
            cx, cy = rng.uniform(0, w), rng.uniform(h * 0.3, h * 0.9)
            bd.ellipse([cx - r, cy - r, cx + r, cy + r], fill=tuple(int(v) for v in hot) + (int(rng.uniform(25, 70)),))
        img = Image.alpha_composite(img.convert("RGBA"), bok.filter(ImageFilter.GaussianBlur(6))).convert("RGB")
        # foreground out-of-focus edge for depth
        fg = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(fg).ellipse([-w * 0.3, h * 0.82, w * rng.uniform(0.3, 0.6), h * 1.5], fill=sil + (255,))
        img = Image.alpha_composite(img.convert("RGBA"), fg.filter(ImageFilter.GaussianBlur(28))).convert("RGB")
        # vignette + grain
        arr = np.asarray(img).astype(np.float32)
        vig = 1 - 0.55 * np.clip(np.sqrt((xn - 0.5) ** 2 + (yn - 0.5) ** 2) / 0.72, 0, 1)[..., None] ** 2
        arr = arr * vig + rng.normal(0, 5, arr.shape)
        img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
        d = ImageDraw.Draw(img)
        font = _font(int(h * 0.016))
        d.text((w * 0.015, h * 0.965), f"STAND-IN · {prompt.split('.')[0][:80]}", fill=(255, 255, 255), font=font)
        out.parent.mkdir(parents=True, exist_ok=True)
        img.save(out, quality=92)
        gen = Generation(provider=self.name, model=f"stand-in-plate-{motif}", version="2", prompt=prompt,
                         negative_prompt=negative_prompt, seed=seed, params={"width": width, "height": height,
                                                                              "style": style})
        return GeneratedMedia(out, gen, 0.0)


def _font(size: int):
    for p in ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"]:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


class EspeakTTS(TTSProvider):
    test_only = True
    """espeak-ng placeholder narration. Robotic, but timing-accurate, which is what the
    back end needs until Fish is connected."""

    name = "espeak-ng"
    model = "espeak-ng-en-us"

    def __init__(self, words_per_minute: int = 150, voice: str = "en-us"):
        if not shutil.which("espeak-ng"):
            raise ProviderNotConfigured("espeak-ng is not installed (apt-get install espeak-ng)")
        self.wpm, self.voice = words_per_minute, voice

    def synthesize(self, text, out, *, voice_id, direction=""):
        out.parent.mkdir(parents=True, exist_ok=True)
        raw = out.with_suffix(".raw.wav")
        subprocess.run(["espeak-ng", "-v", self.voice, "-s", str(self.wpm), "-w", str(raw), text],
                       check=True, capture_output=True)
        # resample to 48 kHz mono so everything downstream shares one format
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-ar", str(SAMPLE_RATE), "-ac", "1",
                        str(out)], check=True)
        raw.unlink(missing_ok=True)
        return SpeechResult(out, wav_duration(out), 0.0, self.name, self.model)


class SynthMusic(MusicProvider):
    """A synthesized bed for one mood (test-grade). The same synth as the music director's score
    (`studio.music`), without an edit to follow."""

    name = "synth-pad"

    def bed(self, mood, seconds, out, *, seed, intensity: float = 0.5):
        from ..music import synth_bed  # lazy: studio.music imports this module
        synth_bed(mood, seconds, out, seed=seed, intensity=intensity)
        gen = Generation(provider=self.name, model="synth-score", version="2", prompt=mood, seed=seed,
                         params={"intensity": intensity})
        return GeneratedMedia(out, gen, 0.0)


def write_wav(path: Path, samples: np.ndarray, rate: int = SAMPLE_RATE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(samples, -1, 1) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())


DECODE_RATE = 48000


def read_wav(path: Path, rate: int | None = None) -> tuple[np.ndarray, int]:
    """Mono float32 samples and the sample rate. PCM WAV of 8/16/24/32-bit is read directly; any
    other file (MP3, FLAC, AAC, float WAV) is decoded by ffmpeg. With `rate`, the result is at that
    rate (ffmpeg resamples when the file's own rate differs)."""
    path = Path(path)
    if path.suffix.lower() == ".wav":
        try:
            with wave.open(str(path), "rb") as w:
                file_rate, n, ch, width = w.getframerate(), w.getnframes(), w.getnchannels(), w.getsampwidth()
                raw = w.readframes(n)
        except (wave.Error, EOFError):
            return _decode(path, rate or DECODE_RATE)
        if rate and file_rate != rate:
            return _decode(path, rate)
        data = _pcm(raw, width)
        if ch > 1:
            data = data.reshape(-1, ch).mean(axis=1)
        return data, file_rate
    return _decode(path, rate or DECODE_RATE)


def _pcm(raw: bytes, width: int) -> np.ndarray:
    if width == 1:  # 8-bit WAV is unsigned
        return (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128) / 128
    if width == 2:
        return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768
    if width == 3:  # little-endian 24-bit: widen to int32 with the sign in the top byte
        b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
        v = (b[:, 0] << 8) | (b[:, 1] << 16) | (b[:, 2] << 24)
        return (v >> 8).astype(np.float32) / 8388608
    if width == 4:
        return np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648
    raise ValueError(f"unsupported WAV sample width {width}")


def _decode(path: Path, rate: int = DECODE_RATE) -> tuple[np.ndarray, int]:
    import subprocess
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(rate),
                        "-f", "f32le", "-"], capture_output=True, check=False)
    if r.returncode != 0:
        raise ValueError(f"cannot decode {path.name}: {r.stderr.decode(errors='replace')[:200]}")
    return np.frombuffer(r.stdout, dtype=np.float32).copy(), rate


def wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / w.getframerate()
