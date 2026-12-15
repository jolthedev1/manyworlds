# Start-command loader for the RunPod serverless template: fetch the Wan 2.2 TI2V-5B files onto the
# network volume (once) where worker-comfyui looks for them, then the template runs /start.sh.
import json, os, shutil, time, urllib.request
BASE = "https://huggingface.co/Comfy-Org/Wan-2.2/resolve/main/split_files/"
# worker-comfyui's extra_model_paths.yaml scans models/unet, models/clip and models/vae on the volume
FILES = {"diffusion_models/wan2.2_ti2v_5B_fp16.safetensors": ("unet", "diffusion_models"),
         "text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors": ("clip", "text_encoders"),
         "vae/wan2.2_vae.safetensors": ("vae", "vae")}
root = "/runpod-volume/models"
log = open("/runpod-volume/wan22_loader.log", "a")
for rel, (sub, old) in FILES.items():
    name = os.path.basename(rel)
    dest = os.path.join(root, sub, name); os.makedirs(os.path.dirname(dest), exist_ok=True)
    legacy = os.path.join(root, old, name)
    if not os.path.exists(dest) and os.path.exists(legacy):
        shutil.move(legacy, dest); print("moved", legacy, "->", dest, file=log, flush=True)
    if os.path.exists(dest):
        continue
    t = time.time()
    with urllib.request.urlopen(BASE + rel, timeout=120) as r, open(dest + ".part", "wb") as f:
        while chunk := r.read(1 << 24):
            f.write(chunk)
    os.rename(dest + ".part", dest)
    print("got", dest, os.path.getsize(dest), round(time.time() - t), "s", file=log, flush=True)
