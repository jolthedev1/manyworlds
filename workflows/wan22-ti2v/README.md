# wan22-ti2v: self-hosted image-to-video

**Model.** Wan 2.2 TI2V-5B. Apache-2.0 for the weights, text encoder and VAE. Files come from `Comfy-Org/Wan-2.2` on Hugging Face (`split_files/`).

**Graph.** Core ComfyUI nodes only:
UNETLoader → ModelSamplingSD3 → Wan22ImageToVideoLatent (start image) → KSampler → VAEDecode → CreateVideo → SaveVideo.

**Default clip.** 1280×704, 73 frames at 24 fps (3 s).

## Deploying on RunPod serverless

1. **Image:** the official `runpod/worker-comfyui:<version>-base` with no extra nodes. Avoid community "wan" forks.
2. **Network volume:** in the same data centre as the endpoint. Models go under `models/unet`, `models/clip` and `models/vae`: the folders worker-comfyui scans on the volume (it does not scan `diffusion_models`/`text_encoders`).
   - Easiest: the template's start command runs a small loader before `/start.sh`. It downloads any missing file, about 18 GB, in roughly 2 minutes on the first boot, then hands over to the worker. Later boots skip it.
   - Or fill it once from a short-lived pod with the volume mounted at `/workspace`.
3. **Endpoint:**
   - 24–48 GB GPUs;
   - `workersMin 0`, `workersMax 1`, short idle timeout, so it costs nothing when idle;
   - the volume attached.
4. **Studio:**

       STUDIO_VIDEO=comfyui:wan22-ti2v
       RUNPOD_COMFY_ENDPOINT=<endpoint id>

   The proxy injects the key for api.runpod.ai.

## Status and cost

- **Unverified.** Not yet run end to end: the serverless API key was refused (401) on the first attempt.
- **Estimated cost:** about 2–4 minutes of GPU time per 3 s clip, so about $0.02–0.05 per clip on a 24 GB card.
