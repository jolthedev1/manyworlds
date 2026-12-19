"""Music generators: one interface, three back ends, chosen by `STUDIO_MUSIC_GEN`.

    STUDIO_MUSIC_GEN = acestep:<runpod endpoint id>[:<dit>]   ACE-Step 1.5 (MIT) on our RunPod worker
                       sa3[:medium|sm-music]                   Stable Audio 3 (Stability Community) on CPU
                       synth                                   the test-grade numpy score (default)

Every take is written as WAV with a sidecar JSON (model, licence, prompt, seed, cost) and can be turned
into a rights-ledger entry (`ledger_entry`). Generation is cached by brief + seed + model, so re-running a
build never pays twice for the same cue.

Licences (checked 2026-12-17, see docs/research/MUSIC_SFX.md):
- ACE-Step 1.5 weights: MIT (https://huggingface.co/ACE-Music/Ace-Step1.5); the model card says outputs
  may be used commercially and that training data was licensed, royalty-free/public-domain, or synthetic.
- Stable Audio 3 small/medium: Stability AI Community License (https://stability.ai/license): commercial
  use free under USD 1M annual revenue, registration required; outputs owned by the user.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import subprocess
import time
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from . import aio
from .cues import STYLES, Cue

CACHE_DIR = Path(os.environ.get("STUDIO_MUSIC_CACHE", Path(__file__).resolve().parents[2] / "data" / "music_cache"))

LICENCES = {
    "acestep": {"license_detail": "ACE-Step 1.5 weights, MIT; outputs commercial per model card",
                "license_url": "https://huggingface.co/ACE-Music/Ace-Step1.5",
                "source_name": "ACE-Step 1.5 (self-hosted, RunPod)"},
    "sa3": {"license_detail": "Stable Audio 3, Stability AI Community License (free < USD 1M revenue; register)",
            "license_url": "https://stability.ai/license",
            "source_name": "Stable Audio 3 (self-hosted, CPU)"},
    "synth": {"license_detail": "own synthesis (numpy)", "license_url": None, "source_name": "studio synth"},
}


@dataclass
class Brief:
    """What to generate: the musical part of a cue, independent of where it sits in the video."""
    caption: str
    structure: str = "[Instrumental]"
    bpm: int | None = None
    key: str = ""
    seconds: float = 30.0
    negative: str = ""
    mood: str = ""

    @classmethod
    def from_cue(cls, cue: Cue, style: str | None = None) -> "Brief":
        neg = STYLES[style].negative if style in STYLES else ""
        return cls(caption=cue.caption, structure=cue.structure, bpm=cue.bpm, key=cue.key, seconds=cue.gen_seconds,
                   negative=neg, mood=cue.mood)

    def digest(self, model: str, seed: int) -> str:
        return hashlib.sha256(json.dumps([asdict(self), model, seed], sort_keys=True).encode()).hexdigest()[:24]


@dataclass
class Take:
    path: Path
    seed: int
    provider: str
    model: str
    brief: Brief
    seconds: float
    cost_usd: float = 0.0
    gen_s: float = 0.0
    stems: dict[str, Path] = field(default_factory=dict)
    meta: dict = field(default_factory=dict)

    def sidecar(self) -> Path:
        return self.path.with_suffix(".json")

    def save_sidecar(self) -> Path:
        d = {"seed": self.seed, "provider": self.provider, "model": self.model, "brief": asdict(self.brief),
             "seconds": self.seconds, "cost_usd": self.cost_usd, "gen_s": self.gen_s,
             "stems": {k: str(v) for k, v in self.stems.items()}, "meta": self.meta,
             "licence": LICENCES.get(self.provider, {})}
        self.sidecar().write_text(json.dumps(d, indent=1))
        return self.sidecar()

    @classmethod
    def load(cls, path: Path) -> "Take":
        d = json.loads(Path(path).with_suffix(".json").read_text())
        return cls(Path(path), d["seed"], d["provider"], d["model"], Brief(**d["brief"]), d["seconds"],
                   d.get("cost_usd", 0.0), d.get("gen_s", 0.0), {k: Path(v) for k, v in d.get("stems", {}).items()},
                   d.get("meta", {}))


class MusicGenerator(ABC):
    provider: str
    model: str

    @abstractmethod
    def _generate(self, brief: Brief, out_dir: Path, seeds: list[int], stems: bool) -> list[Take]: ...

    def generate(self, brief: Brief, out_dir: Path | str, *, seeds: list[int], stems: bool = False,
                 cache: Path | None = CACHE_DIR) -> list[Take]:
        """Takes for `brief`, one per seed; cached takes are reused (copied into `out_dir`)."""
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        have, need = [], []
        for s in seeds:
            hit = self._cached(brief, s, stems, cache)
            if hit:
                have.append(self._copy(hit, out_dir))
            else:
                need.append(s)
        new = self._generate(brief, out_dir, need, stems) if need else []
        for t in new:
            t.save_sidecar()
            if cache:
                self._store(t, cache)
        return sorted(have + new, key=lambda t: seeds.index(t.seed) if t.seed in seeds else 99)

    # cache: <cache>/<digest>/take.wav (+ stems, sidecar)
    def _cdir(self, brief: Brief, seed: int, cache: Path) -> Path:
        return cache / brief.digest(f"{self.provider}:{self.model}", seed)

    def _cached(self, brief: Brief, seed: int, stems: bool, cache: Path | None) -> Take | None:
        if not cache:
            return None
        p = self._cdir(brief, seed, cache) / "take.wav"
        if p.exists() and p.with_suffix(".json").exists():
            t = Take.load(p)
            if stems and not t.stems:
                return None
            t.cost_usd = 0.0
            return t
        return None

    def _store(self, t: Take, cache: Path) -> None:
        d = self._cdir(t.brief, t.seed, cache)
        d.mkdir(parents=True, exist_ok=True)
        c = Take(d / "take.wav", t.seed, t.provider, t.model, t.brief, t.seconds, t.cost_usd, t.gen_s, {}, t.meta)
        shutil.copy(t.path, c.path)
        for k, p in t.stems.items():
            shutil.copy(p, d / f"stem_{k}.wav")
            c.stems[k] = d / f"stem_{k}.wav"
        c.save_sidecar()

    def _copy(self, t: Take, out_dir: Path) -> Take:
        stem = f"{t.brief.mood or 'cue'}_{self.provider}_s{t.seed}"
        dst = Take(out_dir / f"{stem}.wav", t.seed, t.provider, t.model, t.brief, t.seconds, 0.0, t.gen_s, {}, t.meta)
        shutil.copy(t.path, dst.path)
        for k, p in t.stems.items():
            q = out_dir / f"{stem}_{k}.wav"
            shutil.copy(p, q)
            dst.stems[k] = q
        dst.save_sidecar()
        return dst


# ---------------------------------------------------------------- ACE-Step 1.5 on RunPod serverless

# RunPod flex price for the 24 GB pool (ADA_24 / AMPERE_24), USD per second of worker time
RUNPOD_24GB_USD_S = float(os.environ.get("STUDIO_RUNPOD_USD_PER_S", "0.00031"))


class AceStepRunPod(MusicGenerator):
    """ACE-Step 1.5 behind our RunPod serverless worker (workflows/acestep-music). The API key is injected
    by the network proxy for api.runpod.ai; RUNPOD_API_KEY may be a placeholder."""

    provider = "acestep"

    def __init__(self, endpoint: str, dit: str = "acestep-v15-turbo", *, thinking: bool = True, timeout: float = 900,
                 per_job: int = 1, transport=None):
        self.endpoint, self.model, self.thinking, self.timeout = endpoint, dit, thinking, timeout
        self.per_job = max(1, min(4, per_job))  # seeds per job; 1 keeps each inline result a few MB
        self._transport = transport or self._http

    def _http(self, path: str, body: dict | None = None) -> dict:
        if body is not None:   # a job is the paid call; its status is free
            from ..spend import authorize
            authorize(f"runpod ({self.endpoint})")
        req = urllib.request.Request(
            f"https://api.runpod.ai/v2/{self.endpoint}/{path}",
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {os.environ.get('RUNPOD_API_KEY', 'proxy-injected')}"})
        return json.loads(urllib.request.urlopen(req, timeout=120).read())

    def call(self, inp: dict, poll: float = 3.0) -> dict:
        job = self._transport("run", {"input": inp})
        t0 = time.time()
        while True:
            st = self._transport(f"status/{job['id']}")
            if st.get("status") in ("COMPLETED", "FAILED", "CANCELLED", "TIMED_OUT"):
                break
            if time.time() - t0 > self.timeout:
                raise TimeoutError(f"ACE-Step job {job['id']} still {st.get('status')} after {self.timeout}s")
            time.sleep(poll)
        out = st.get("output") or {}
        if st.get("status") != "COMPLETED" or "error" in out:
            raise RuntimeError(f"ACE-Step job failed: {st.get('status')} {str(out.get('error') or st)[:400]}")
        out["_execution_ms"] = st.get("executionTime", 0)
        return out

    def _generate(self, brief: Brief, out_dir: Path, seeds: list[int], stems: bool) -> list[Take]:
        takes = []
        for k in range(0, len(seeds), self.per_job):  # small jobs: results come back inline
            chunk = seeds[k:k + self.per_job]
            inp = {"caption": brief.caption, "lyrics": brief.structure, "bpm": brief.bpm, "keyscale": brief.key,
                   "duration": round(brief.seconds, 1), "seeds": chunk, "batch": len(chunk), "seed": chunk[0],
                   "dit": self.model, "thinking": self.thinking, "stems": stems, "format": "ogg"}
            t0 = time.time()
            out = self.call(inp)
            cost = out["_execution_ms"] / 1000 * RUNPOD_24GB_USD_S
            for seed, tk in zip(chunk, out["takes"], strict=False):
                stem = f"{brief.mood or 'cue'}_acestep_s{seed}"
                raw = out_dir / f"{stem}.ogg"
                raw.write_bytes(base64.b64decode(tk["audio_b64"]))
                wav = out_dir / f"{stem}.wav"
                aio.write(wav, aio.read(raw))
                raw.unlink()
                st = {}
                for name, b64 in (tk.get("stems") or {}).items():
                    q = out_dir / f"{stem}_{name}.ogg"
                    q.write_bytes(base64.b64decode(b64))
                    st[name] = aio.write(out_dir / f"{stem}_{name}.wav", aio.read(q))
                    q.unlink()
                takes.append(Take(wav, seed, self.provider, self.model, brief, tk["seconds"],
                                  round(cost / len(chunk), 5), round(time.time() - t0, 1), st,
                                  {"lm": out.get("lm"), "lm_metadata": out.get("lm_metadata"),
                                   "thinking": self.thinking, "vocal_share": tk.get("vocal_share")}))
        return takes

    def judge(self, paths: list[Path], labels: list[str] | None = None) -> list[dict]:
        """Listening proxies from the worker: audiobox-aesthetics (CE/CU/PC/PQ) and CLAP label scores."""
        b64 = []
        for p in paths:
            tmp = Path(p).with_suffix(".judge.ogg")
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(p), "-c:a", "libvorbis", "-q:a", "6", str(tmp)],
                           check=True)
            b64.append(base64.b64encode(tmp.read_bytes()).decode())
            tmp.unlink()
        out = self.call({"task": "judge", "audios": b64, "format": "ogg", **({"labels": labels} if labels else {})})
        return out["judged"]


# ---------------------------------------------------------------- Stable Audio 3 on CPU (LiteRT)


class StableAudio3Local(MusicGenerator):
    """Stable Audio 3 small/medium through Stability's LiteRT CPU runtime (`optimized/tflite` of
    github.com/Stability-AI/stable-audio-3), weights from the ungated `stabilityai/stable-audio-3-optimized`
    repo. STUDIO_SA3_DIR points at that folder, STUDIO_SA3_PYTHON at a Python with ai_edge_litert."""

    provider = "sa3"

    def __init__(self, dit: str = "medium", *, root: str | None = None, python: str | None = None,
                 threads: int | None = None, runner=None):
        self.model = dit
        self.root = Path(root or os.environ.get("STUDIO_SA3_DIR", ""))
        self.python = python or os.environ.get("STUDIO_SA3_PYTHON", "python3")
        self.threads = threads or os.cpu_count() or 4
        self._run = runner or self._subprocess

    def _subprocess(self, args: list[str]) -> None:
        if not (self.root / "scripts" / "sa3_tflite.py").exists():
            from ..providers.base import ProviderNotConfigured
            raise ProviderNotConfigured("STUDIO_SA3_DIR must point at stable-audio-3/optimized/tflite")
        env = {**os.environ, "HF_HUB_DISABLE_XET": "1"}
        subprocess.run([self.python, str(self.root / "scripts" / "sa3_tflite.py"), *args], cwd=self.root, env=env,
                       check=True, capture_output=True, stdin=subprocess.DEVNULL)

    def prompt(self, brief: Brief) -> str:
        parts = [brief.caption]
        if brief.bpm and "BPM" not in brief.caption:
            parts.append(f"{brief.bpm} BPM")
        return ", ".join(parts)

    def _generate(self, brief: Brief, out_dir: Path, seeds: list[int], stems: bool) -> list[Take]:
        takes = []
        for seed in seeds:
            out = out_dir / f"{brief.mood or 'cue'}_sa3_s{seed}.wav"
            t0 = time.time()
            args = ["--dit", self.model, "--decoder", "same-s", "--precision", "w8a8", "--prompt", self.prompt(brief),
                    "--seconds", f"{brief.seconds:.1f}", "--seed", str(seed), "--threads", str(self.threads),
                    "--out", str(out)]
            if brief.negative:
                args += ["--negative-prompt", brief.negative, "--cfg", "2.0"]
            self._run(args)
            aio.write(out, aio.read(out))  # normalise to 48 kHz stereo 24-bit
            takes.append(Take(out, seed, self.provider, self.model, brief, round(aio.duration(out), 3), 0.0,
                              round(time.time() - t0, 1)))
        return takes


# ---------------------------------------------------------------- synth (test-grade, no network)


class SynthGenerator(MusicGenerator):
    provider, model = "synth", "synth-score-v2"

    def _generate(self, brief: Brief, out_dir: Path, seeds: list[int], stems: bool) -> list[Take]:
        from ..music import synth_bed
        mood = {"suspend": "tense", "triumph": "drive"}.get(brief.mood, brief.mood or "tense")
        takes = []
        for seed in seeds:
            p = out_dir / f"{brief.mood or 'cue'}_synth_s{seed}.wav"
            synth_bed(mood, brief.seconds, p, seed=seed)
            aio.write(p, aio.read(p))
            takes.append(Take(p, seed, self.provider, self.model, brief, brief.seconds))
        return takes


class PooledGenerator(MusicGenerator):
    """Takes from several models for the same brief; the picker chooses across them. Models have different
    signatures (ACE-Step: tight tempo and stems, reads as production music; Stable Audio 3: more cinematic,
    loose on key), so the best take per cue comes from whichever suits that cue."""
    provider, model = "pool", "pool"

    def __init__(self, members: list[MusicGenerator]):
        self.members = members
        self.model = "+".join(f"{m.provider}:{m.model}" for m in members)

    def generate(self, brief: Brief, out_dir: Path | str, *, seeds: list[int], stems: bool = False,
                 cache: Path | None = CACHE_DIR) -> list[Take]:
        return [t for m in self.members for t in m.generate(brief, out_dir, seeds=seeds, stems=stems, cache=cache)]

    def _generate(self, brief: Brief, out_dir: Path, seeds: list[int], stems: bool) -> list[Take]:
        raise NotImplementedError  # generate() delegates

    def judge(self, paths: list[Path], labels: list[str] | None = None) -> list[dict]:
        for m in self.members:
            if hasattr(m, "judge"):
                return m.judge(paths, labels=labels)
        from ..providers.base import ProviderNotConfigured
        raise ProviderNotConfigured("no member can judge")


def music_generator(spec: str | None = None) -> MusicGenerator:
    """`synth` | `acestep:<endpoint>[:dit]` | `sa3[:dit]`, or several joined by `+` (pooled best-of)."""
    spec = spec or os.environ.get("STUDIO_MUSIC_GEN", "synth")
    if "+" in spec:
        return PooledGenerator([music_generator(p) for p in spec.split("+")])
    if spec == "synth":
        return SynthGenerator()
    if spec.startswith("acestep:"):
        parts = spec.split(":")
        return AceStepRunPod(parts[1], *(parts[2:3] or []))
    if spec.startswith("sa3"):
        return StableAudio3Local(spec.split(":")[1] if ":" in spec else "medium")
    raise ValueError(f"unknown STUDIO_MUSIC_GEN {spec}")


def ledger_entry(take: Take, video_id: str, *, cue_id: str, seconds_used: float):
    """A rights-ledger entry for a generated cue: model, licence, prompt, seed."""
    from ..ledger import new_id
    from ..schemas.ledger import LedgerEntry, LicenseType
    lic = LICENCES.get(take.provider, LICENCES["synth"])
    notes = json.dumps({"cue": cue_id, "model": take.model, "seed": take.seed, "caption": take.brief.caption,
                        "structure": take.brief.structure, "bpm": take.brief.bpm, "key": take.brief.key,
                        "cost_usd": take.cost_usd}, ensure_ascii=False)
    review = None
    if take.provider == "sa3":
        review = "Stability Community License: register the channel's business at stability.ai/community-license"
    return LedgerEntry(id=new_id(), video_id=video_id, asset_uri=str(take.path), source_name=lic["source_name"],
                       license_type=LicenseType.owned if take.provider == "synth" else LicenseType.generated,
                       license_detail=lic["license_detail"], license_url=lic["license_url"],
                       clip_seconds_used=round(seconds_used, 2), verified=take.provider != "sa3",
                       notes=notes, provider=take.provider, provider_asset_id=f"{take.model}:seed{take.seed}",
                       content_sha256=hashlib.sha256(Path(take.path).read_bytes()).hexdigest(), review_note=review)


def mix_stems(take: Take) -> np.ndarray | None:
    """The stems summed (sanity check that separation kept the take whole)."""
    if not take.stems:
        return None
    xs = [aio.read(p) for p in take.stems.values()]
    n = min(len(x) for x in xs)
    return sum(x[:n] for x in xs)
