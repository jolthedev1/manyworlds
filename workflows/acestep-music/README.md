# acestep-music: self-hosted score cues

**Model.** ACE-Step 1.5 ([`ACE-Music/Ace-Step1.5`](https://huggingface.co/ACE-Music/Ace-Step1.5), MIT).
- The bundle holds three parts: the turbo DiT (8 steps), the 5 Hz planner LM 1.7B (fine-tuned from Qwen3-1.7B, Apache-2.0) and Qwen3-Embedding-0.6B.
- The card states that outputs may be used commercially. It says the training set is licensed, royalty-free/public-domain and synthetic (MIDI-rendered) music.
- Code: [`ace-step/ACE-Step-1.5`](https://github.com/ace-step/ACE-Step-1.5), pinned to a commit in `bootstrap.sh` and installed from its own lockfile.

**Stems.** Demucs `htdemucs` (MIT) runs in the same process. Each take comes back as drums / bass / other plus a vocal-energy share. The vocal stem itself is not sent; a take that sings is rejected.

**Judge (optional).** `{"task": "judge"}` scores clips in a separate venv, built on first use:
- Meta audiobox-aesthetics (CC-BY-4.0): content enjoyment / usefulness, production complexity / quality.
- LAION CLAP (`laion/larger_clap_music_and_speech`, Apache-2.0): zero-shot labels.

These are internal quality gates; nothing from them is published.

## Deploying on RunPod serverless

The repo stays the single source: no custom image, no volume.

1. **Template:**
   - image `python:3.11-slim`, container disk 60 GB;
   - start command `bash -c 'echo $BOOT_B64 | base64 -d > /boot.sh && bash /boot.sh'`;
   - env `BOOT_B64` = base64 of `bootstrap.sh`, `HANDLER_B64` = base64 of `rp_handler.py`.

   First boot takes 2–8 minutes (apt, `uv sync`, about 10 GB of weights from Hugging Face). A warm worker answers in seconds.
2. **Endpoint:**
   - 24 GB GPUs (`ADA_24,AMPERE_24`; about 10 GB is used);
   - `workersMin 0`, `workersMax 1`, idle timeout 5–10 min;
   - execution timeout 15 min.
3. **Studio:**

       STUDIO_MUSIC_GEN=acestep:<endpoint id>          # or acestep:<id>:acestep-v15-xl-turbo

   The proxy injects the key for api.runpod.ai.

## API

`{"input": {...}}`:

| field | meaning |
|---|---|
| `caption`, `lyrics` | style text, and structure tags (`[Intro - sparse]`, `[Build]`, ...); instrumental is forced |
| `bpm`, `keyscale`, `timesignature`, `duration` | conditioning; `duration` in seconds (10–600) |
| `seeds` / `seed`, `batch` | the client sends **one seed per job**: results return inline as base64, so jobs stay a few MB |
| `thinking` | let the LM plan the song (better long-form structure; costs a few seconds) |
| `stems` | Demucs split of every take |
| `task` | `text2music` (default), `repaint`, `cover`, `warmup`, `judge`, `diag` |

`diag` returns the GPU state, the startup error if any, and the tails of `/var/log/ace/{boot,worker}.log`. Pod HTTP ports are not reachable from the studio, so this is the only window into a worker.

A preload failure does not kill the container. Otherwise RunPod would reinstall it in a loop and the error would never be seen.

## Cost (measured Dec 2026, RTX 4090, about $0.00031–0.00044/s)

| job | execution | cost |
|---|---|---|
| 20 s cue, thinking, stems | 13.5 s | about $0.005 |
| 62 s cue, thinking, stems | 17.6 s | about $0.006 |
| an episode's score (7 cues × 3 takes) | about 4–5 min | about $0.09 |
| cold boot (paid while installing) | 2–8 min | $0.04–0.20 |

Encoding goes through ffmpeg, not libsndfile: libsndfile's Vorbis writer segfaults on long buffers, which killed the
worker (and triggered a full reinstall) on every cue over about 40 s.
