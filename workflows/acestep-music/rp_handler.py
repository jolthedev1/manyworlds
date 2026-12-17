"""RunPod serverless worker: ACE-Step 1.5 instrumental cues (+ optional Demucs stems).

Runs inside the ACE-Step 1.5 checkout (/ace) with its uv venv. Input (job["input"]):

    task          text2music (default) | repaint | cover
    caption       style prompt (instruments, mood, production)
    lyrics        structure tags for an instrumental, e.g. "[Intro - sparse]\n\n[Build]\n\n[Outro]"
    bpm, keyscale ("D minor"), timesignature ("4"), duration (s), seed, batch (1-4)
    steps (8 turbo), guidance (non-turbo only), shift, thinking (LM plans the piece), lm_temperature
    dit           acestep-v15-turbo (default) | acestep-v15-xl-turbo | ...
    src_audio_b64 (repaint/cover) + repaint_start/repaint_end, cover_strength
    stems         true: also return Demucs htdemucs stems (drums, bass, other) per take
    format        ogg (default, Vorbis q0.9) | flac

Output: {"takes": [{"seed", "audio_b64", "format", "sample_rate", "seconds", "meta", "stems": {...}}],
         "timing": {...}, "dit": ..., "lm": ...}
"""
import base64
import gc
import os
import subprocess
import tempfile
import time

import numpy as np
import runpod
import soundfile as sf

ROOT = os.environ.get("ACE_ROOT", "/ace")
LM_NAME = os.environ.get("ACE_LM", "acestep-5Hz-lm-1.7B")
STATE: dict = {}


def _load(dit: str, use_lm: bool):
    import torch
    from acestep.handler import AceStepHandler
    from acestep.llm_inference import LLMHandler
    if STATE.get("dit_name") != dit:
        if STATE.get("dit") is not None:
            STATE["dit"] = None
            gc.collect(); torch.cuda.empty_cache()
        h = AceStepHandler()
        msg, ok = h.initialize_service(project_root=ROOT, config_path=dit, device="cuda", offload_to_cpu=False)
        if not ok:
            raise RuntimeError(f"DiT init failed: {msg}")
        STATE["dit"], STATE["dit_name"] = h, dit
    if use_lm and STATE.get("lm") is None:
        lm = LLMHandler()
        msg, ok = lm.initialize(checkpoint_dir=os.path.join(ROOT, "checkpoints"), lm_model_path=LM_NAME,
                                backend=os.environ.get("ACE_LM_BACKEND", "pt"), device="cuda")
        if not ok:
            raise RuntimeError(f"LM init failed: {msg}")
        STATE["lm"] = lm
    return STATE["dit"], (STATE.get("lm") if use_lm else None)


def _encode(x: np.ndarray, sr: int, fmt: str, q: int = 8) -> str:
    """OGG Vorbis via ffmpeg (q8 ~ 256 kb/s, transparent for a bed under speech) or FLAC. Not libsndfile's
    Vorbis writer: it segfaults on long buffers, which took the whole worker down on any cue over ~40 s.
    Payloads stay small on purpose: a job result travels back inline through the RunPod API."""
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "in.wav")
        sf.write(src, x, sr, subtype="FLOAT")
        if fmt == "flac":
            dst = os.path.join(d, "out.flac")
            cmd = ["ffmpeg", "-v", "error", "-y", "-i", src, "-c:a", "flac", "-sample_fmt", "s16", dst]
        else:
            dst = os.path.join(d, "out.ogg")
            cmd = ["ffmpeg", "-v", "error", "-y", "-i", src, "-c:a", "libvorbis", "-q:a", str(q), dst]
        subprocess.run(cmd, check=True, capture_output=True)
        with open(dst, "rb") as f:
            return base64.b64encode(f.read()).decode()


def _stems(wav_path: str, fmt: str) -> dict:
    """Demucs htdemucs (MIT) in this process: one CUDA context, model kept between jobs."""
    import torch
    from demucs.apply import apply_model
    from demucs.pretrained import get_model
    if "demucs" not in STATE:
        STATE["demucs"] = get_model("htdemucs").cuda().eval()
    model = STATE["demucs"]
    x, sr = sf.read(wav_path, dtype="float32", always_2d=True)
    if sr != model.samplerate:
        import torchaudio
        wav = torchaudio.functional.resample(torch.from_numpy(x.T), sr, model.samplerate)
    else:
        wav = torch.from_numpy(x.T)
    if wav.shape[0] == 1:
        wav = wav.repeat(2, 1)
    ref = wav.mean(0)
    mean, std = ref.mean(), ref.std() + 1e-8
    with torch.no_grad():
        out = apply_model(model, ((wav - mean) / std)[None].cuda(), split=True, overlap=0.25, progress=False)[0]
    out = (out * std + mean).cpu().numpy()
    energy = {name: float(np.mean(y ** 2)) for name, y in zip(model.sources, out)}
    res = {"_vocal_share": round(energy.get("vocals", 0.0) / (sum(energy.values()) + 1e-12), 4)}
    for name, y in zip(model.sources, out):
        if name != "vocals":  # never used in the mix; its share is enough to reject a take that sings
            res[name] = _encode(y.T, model.samplerate, fmt, q=5)
    del out
    torch.cuda.empty_cache()
    return res


# default zero-shot labels when the caller sends none (the studio pipeline sends its own)
CLAP_LABELS = ["cinematic documentary underscore", "modern electronic pulse", "warm chamber strings",
               "generic stock corporate music", "elevator muzak", "a person singing", "harsh distorted noise"]

JUDGE_PY = r"""
import base64, json, os, sys, tempfile
import numpy as np, soundfile as sf, torch, librosa
from audiobox_aesthetics.infer import initialize_predictor
from transformers import ClapModel, ClapProcessor
inp = json.load(open(sys.argv[1]))
aes = initialize_predictor()
model = ClapModel.from_pretrained("laion/larger_clap_music_and_speech").cuda().eval()
proc = ClapProcessor.from_pretrained("laion/larger_clap_music_and_speech")
labels = inp["labels"]
with torch.no_grad():
    t = proc(text=labels, return_tensors="pt", padding=True)
    temb = model.get_text_features(**{k: v.cuda() for k, v in t.items()})
    temb = temb / temb.norm(dim=-1, keepdim=True)
out = []
work = tempfile.mkdtemp()
for k, b64 in enumerate(inp["audios"]):
    path = os.path.join(work, f"a{k}.ogg")
    open(path, "wb").write(base64.b64decode(b64))
    x, sr = sf.read(path, dtype="float32")
    x = x.mean(axis=1) if x.ndim > 1 else x
    a = aes.forward([{"path": path}])[0]
    y = librosa.resample(x, orig_sr=sr, target_sr=48000)
    win = 480000
    segs = [y[i:i + win] for i in range(0, max(1, len(y) - win // 2), win)] or [y]
    with torch.no_grad():
        try:
            f = proc(audio=segs, sampling_rate=48000, return_tensors="pt")
        except TypeError:
            f = proc(audios=segs, sampling_rate=48000, return_tensors="pt")
        if "input_features" not in f:
            f = proc(audios=segs, sampling_rate=48000, return_tensors="pt")
        e = model.get_audio_features(**{kk: v.cuda() for kk, v in f.items()}).mean(0, keepdim=True)
        e = e / e.norm(dim=-1, keepdim=True)
        sims = (e @ temb.T)[0].tolist()
    out.append({"aesthetics": {kk: round(float(v), 3) for kk, v in a.items()},
                "clap": {lab: round(s, 4) for lab, s in zip(labels, sims)}})
json.dump(out, open(sys.argv[2], "w"))
"""


def _judge(inp):
    """Listening proxies for a batch of clips: Meta audiobox-aesthetics (CE content enjoyment, CU content
    usefulness, PC production complexity, PQ production quality; 1-10) and LAION-CLAP zero-shot label
    similarities. Runs in its own venv (installed on first use) so it can never break the generator.
    Internal quality gate only: nothing here is published."""
    import json
    jv = "/judge-venv"
    if not os.path.exists(jv + "/bin/python"):
        subprocess.run(["uv", "venv", jv, "--python", "/usr/local/bin/python3.11", "-q"], check=True)
        subprocess.run(["uv", "pip", "install", "-q", "--python", jv + "/bin/python", "torch==2.8.0", "torchaudio==2.8.0",
                        "audiobox_aesthetics", "transformers>=4.51,<4.58", "librosa", "soundfile"], check=True)
    work = tempfile.mkdtemp()
    src, dst, prog = os.path.join(work, "in.json"), os.path.join(work, "out.json"), os.path.join(work, "judge.py")
    with open(src, "w") as f:
        json.dump({"audios": inp["audios"], "labels": inp.get("labels") or CLAP_LABELS}, f)
    with open(prog, "w") as f:
        f.write(JUDGE_PY)
    r = subprocess.run([jv + "/bin/python", prog, src, dst], capture_output=True, text=True)
    if r.returncode:
        return {"error": "judge failed: " + r.stderr[-1500:]}
    with open(dst) as f:
        return {"judged": json.load(f)}


def _diag() -> dict:
    out = {}
    for cmd in (["nvidia-smi", "--query-gpu=name,memory.used,memory.total", "--format=csv"], ["free", "-m"],
                ["tail", "-n", "60", "/var/log/ace/worker.log"], ["tail", "-n", "20", "/var/log/ace/boot.log"]):
        try:
            out[cmd[0] + " " + cmd[-1]] = subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout[-4000:]
        except Exception as e:  # noqa: BLE001
            out[cmd[0]] = repr(e)
    out["boot_error"] = STATE.get("boot_error", "")
    try:
        import torch
        out["torch"] = f"{torch.__version__} cuda={torch.version.cuda} available={torch.cuda.is_available()}"
    except Exception as e:  # noqa: BLE001
        out["torch"] = repr(e)
    return out


def handler(job):
    import traceback
    try:
        return _handle(job, lambda msg: runpod.serverless.progress_update(job, msg))
    except Exception:  # noqa: BLE001
        return {"error": traceback.format_exc()[-3000:]}


def _handle(job, progress=lambda msg: None):
    inp = job["input"]
    if inp.get("task") == "diag":
        return _diag()
    if STATE.get("boot_error") and STATE.get("dit") is None:
        _load(os.environ.get("ACE_DIT", "acestep-v15-turbo"), False)  # retry once, so the error is the real one
    from acestep.inference import GenerationConfig, GenerationParams, generate_music
    t0 = time.time()
    if inp.get("task") == "judge":
        return _judge(inp)
    if inp.get("warmup"):
        _load(inp.get("dit", "acestep-v15-turbo"), bool(inp.get("thinking", False)))
        return {"ok": True, "load_s": round(time.time() - t0, 1)}
    thinking = bool(inp.get("thinking", False))
    dit, lm = _load(inp.get("dit", "acestep-v15-turbo"), thinking)
    t_load = time.time() - t0
    work = tempfile.mkdtemp()
    src = None
    if inp.get("src_audio_b64"):
        src = os.path.join(work, "src." + inp.get("src_format", "wav"))
        with open(src, "wb") as f:
            f.write(base64.b64decode(inp["src_audio_b64"]))
    task = inp.get("task", "text2music")
    kw = dict(task_type=task, caption=inp.get("caption", ""), lyrics=inp.get("lyrics") or "[Instrumental]",
              instrumental=True, vocal_language="unknown", bpm=inp.get("bpm"), keyscale=inp.get("keyscale", ""),
              timesignature=str(inp.get("timesignature", "4")), duration=float(inp.get("duration", 30)),
              inference_steps=int(inp.get("steps", 8)), guidance_scale=float(inp.get("guidance", 7.0)),
              shift=float(inp.get("shift", 3.0)), seed=int(inp.get("seed", -1)), thinking=thinking,
              use_cot_caption=bool(inp.get("cot_caption", False)), use_cot_metas=thinking,
              use_cot_language=False, lm_temperature=float(inp.get("lm_temperature", 0.85)),
              enable_normalization=True, normalization_db=-1.0)
    if src and task in ("repaint", "lego", "complete", "extract"):
        kw.update(src_audio=src, repainting_start=float(inp.get("repaint_start", 0.0)),
                  repainting_end=float(inp.get("repaint_end", -1)))
    if src and task == "cover":
        kw.update(src_audio=src, audio_cover_strength=float(inp.get("cover_strength", 0.5)))
    if inp.get("reference_audio_b64"):
        ref = os.path.join(work, "ref.wav")
        with open(ref, "wb") as f:
            f.write(base64.b64decode(inp["reference_audio_b64"]))
        kw["reference_audio"] = ref
    batch = max(1, min(4, int(inp.get("batch", 1))))
    seeds = inp.get("seeds") or ([int(inp["seed"]) + k for k in range(batch)] if int(inp.get("seed", -1)) >= 0 else None)
    params = GenerationParams(**kw)
    cfg = GenerationConfig(batch_size=batch, use_random_seed=seeds is None, seeds=seeds, audio_format="wav")
    progress(f"generating {batch}x{kw['duration']:.0f}s thinking={thinking}")
    res = generate_music(dit, lm, params, cfg, save_dir=work)
    progress("generated; encoding")
    if not res.success:
        return {"error": res.error or res.status_message}
    fmt = inp.get("format", "ogg")
    takes = []
    for a in res.audios:
        x, sr = sf.read(a["path"], dtype="float32")
        take = {"seed": (a.get("params") or {}).get("seed"), "audio_b64": _encode(x, sr, fmt), "format": fmt,
                "sample_rate": sr, "seconds": round(len(x) / sr, 3),
                "meta": {k: v for k, v in (a.get("params") or {}).items()
                         if isinstance(v, (int, float, bool)) or (isinstance(v, str) and len(v) < 400)}}
        if inp.get("stems"):
            progress(f"stems for seed {take['seed']}")
            try:
                st = _stems(a["path"], fmt)
                take["vocal_share"] = st.pop("_vocal_share")
                take["stems"] = st
            except Exception as e:  # noqa: BLE001
                take["stems_error"] = repr(e)[:400]
        takes.append(take)
    lm_meta = (res.extra_outputs or {}).get("lm_metadata")
    return {"takes": takes, "dit": STATE["dit_name"], "lm": LM_NAME if thinking else None,
            "lm_metadata": lm_meta if isinstance(lm_meta, (dict, list, str)) else None,
            "timing": {"load_s": round(t_load, 1), "total_s": round(time.time() - t0, 1)}}


if __name__ == "__main__":
    # fetch the default checkpoints before taking jobs, so the first job does not time out on a download
    # never let a failed preload kill the container: RunPod would reboot it (another full install) in a loop,
    # and the error would be invisible. Serve anyway; `{"task": "diag"}` returns the error and the log tails.
    try:
        _load(os.environ.get("ACE_DIT", "acestep-v15-turbo"), os.environ.get("ACE_PRELOAD_LM", "1") == "1")
    except Exception:  # noqa: BLE001
        import traceback
        STATE["boot_error"] = traceback.format_exc()[-3000:]
        print(STATE["boot_error"], flush=True)
    runpod.serverless.start({"handler": handler})
