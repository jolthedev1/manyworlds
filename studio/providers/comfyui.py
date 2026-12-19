"""Self-hosted image generation through ComfyUI (direct server or RunPod serverless worker-comfyui).

    STUDIO_IMAGE=comfyui:<workflow>       e.g. comfyui:qwen2512-t2i
    STUDIO_VIDEO=comfyui:<workflow>       e.g. comfyui:wan22-ti2v (image-to-video; start image sent with the job)
    COMFYUI_URL=http://127.0.0.1:8188     direct server (private network / SSH tunnel only)
    RUNPOD_COMFY_ENDPOINT=<endpoint id>   or a RunPod serverless endpoint (key injected by the proxy
                                          for api.runpod.ai; RUNPOD_API_KEY may be a placeholder)
    STUDIO_COMFY_USD_PER_IMAGE=0.012      estimate for cost logs (research: $0.003-0.016)
    STUDIO_COMFY_USD_PER_VIDEO_S=0.02     estimate per second of generated video (24 GB GPU, ~2-4 min per 3 s clip)

Workflows are versioned files in `workflows/<name>/`: `workflow_api.json` (exported from ComfyUI in
API format) and `manifest.json` naming the input slots to patch, the output node, and every model
file with its licence. A workflow whose models aren't all commercially cleared is refused, so a
research-only checkpoint can't reach production by accident. The generation record carries the
workflow name and version, so every image can be reproduced.

The RunPod path is verified live (Dec 2026): a serverless worker-comfyui 5.10 endpoint on a network
volume ran workflows/wan22-ti2v end to end. A clip took 2-3 min on a 24-48 GB GPU, about $0.06 for 3 s.
Slow jobs come back from runsync as IN_QUEUE or IN_PROGRESS, so `_wait` polls /status. A finished
job's output expires within minutes, so collect it right away. The direct ComfyUI path follows
server.py (POST /prompt, GET /history/{id}, GET /view) but has not run against a live server here.
Security: never expose ComfyUI publicly (no auth); no ComfyUI-Manager, no custom nodes unless vetted.
"""

from __future__ import annotations

import base64
import copy
import json
import os
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Callable

from pydantic import BaseModel, Field

from ..schemas.shotlist import Generation
from .base import GeneratedMedia, ImageProvider, ProviderNotConfigured

WORKFLOWS = Path(__file__).resolve().parents[2] / "workflows"


class ModelFile(BaseModel):
    file: str
    licence: str
    commercial_ok: bool
    sha256: str = ""


class Manifest(BaseModel):
    name: str
    version: str
    purpose: str = ""
    inputs: dict[str, str] = Field(description="slot -> 'node_id.inputs.field' (prompt, seed, width, height, lora...)")
    output_node: str
    models: list[ModelFile]
    custom_nodes: list[str] = Field(default_factory=list, description="must be empty or vetted")
    notes: str = ""


def load_workflow(name: str, root: Path | None = None) -> tuple[Manifest, dict]:
    d = (root or WORKFLOWS) / name
    m = Manifest.model_validate_json((d / "manifest.json").read_text())
    graph = json.loads((d / "workflow_api.json").read_text())
    blocked = [f.file for f in m.models if not f.commercial_ok]
    if blocked:
        raise ProviderNotConfigured(f"workflow {name}: models not cleared for commercial use: {', '.join(blocked)}")
    for slot, path in m.inputs.items():
        node = path.split(".")[0]
        if node not in graph:
            raise ValueError(f"workflow {name}: input '{slot}' points at missing node {node}")
    return m, graph


def patch(graph: dict, manifest: Manifest, values: dict) -> dict:
    g = copy.deepcopy(graph)
    for slot, v in values.items():
        if v is None or slot not in manifest.inputs:
            continue
        node, _, field = manifest.inputs[slot].split(".", 2)
        g[node]["inputs"][field] = v
    return g


# ---------------------------------------------------------------- transports

class DirectComfy:
    """A ComfyUI server reachable on a private address."""

    def __init__(self, url: str, http: Callable | None = None, poll_s: float = 1.5, timeout_s: float = 600):
        self.url, self.poll_s, self.timeout_s = url.rstrip("/"), poll_s, timeout_s
        self.http = http or self._http

    def _http(self, method: str, path: str, body: dict | None = None) -> bytes:
        headers = {"Content-Type": "application/json"}
        if body is not None and body.get("_multipart"):  # /upload/image takes a multipart form
            b = uuid.uuid4().hex
            data = (f"--{b}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{body['name']}\"\r\n"
                    f"Content-Type: image/png\r\n\r\n").encode() + body["data"] + (
                    f"\r\n--{b}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n--{b}--\r\n").encode()
            headers = {"Content-Type": f"multipart/form-data; boundary={b}"}
        else:
            data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.url + path, data=data, method=method, headers=headers)
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.read()

    def run(self, graph: dict, output_node: str, images: dict[str, bytes] | None = None) -> list[bytes]:
        for name, data in (images or {}).items():  # input images go through ComfyUI's upload route
            self.http("POST", "/upload/image", {"_multipart": True, "name": name, "data": data})
        pid = str(uuid.uuid4())  # our id: idempotent resubmits and per-job cancel
        res = json.loads(self.http("POST", "/prompt", {"prompt": graph, "client_id": "studio", "prompt_id": pid}))
        if res.get("node_errors"):
            raise RuntimeError(f"ComfyUI rejected the workflow: {res['node_errors']}")
        deadline = time.time() + self.timeout_s
        while time.time() < deadline:
            hist = json.loads(self.http("GET", f"/history/{pid}"))
            if pid in hist:
                entry = hist[pid]
                if entry.get("status", {}).get("status_str") == "error":
                    raise RuntimeError(f"ComfyUI job failed: {entry['status'].get('messages')}")
                node = entry.get("outputs", {}).get(output_node, {})
                imgs = node.get("images", []) + node.get("videos", []) + node.get("gifs", [])
                return [self.http("GET", "/view?" + urllib.parse.urlencode(
                    {"filename": i["filename"], "subfolder": i.get("subfolder", ""), "type": i.get("type", "output")}))
                    for i in imgs]
            time.sleep(self.poll_s)
        self.http("POST", "/interrupt", {"prompt_id": pid})
        raise TimeoutError("ComfyUI job timed out")


class RunPodComfy:
    """RunPod serverless endpoint running worker-comfyui (images returned base64)."""

    def __init__(self, endpoint: str, http: Callable | None = None, poll: Callable | None = None, poll_s: float = 15,
                 timeout_s: float = 1800):
        self.endpoint, self.poll_s, self.timeout_s = endpoint, poll_s, timeout_s
        self.http = http or self._http
        self.poll = poll or self._status

    def _req(self, url: str, body: dict | None = None) -> dict:
        if body is not None:   # a job is the paid call; its status is free
            from ..spend import authorize
            authorize(f"runpod ({self.endpoint})")
        req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                     method="POST" if body is not None else "GET",
                                     headers={"Content-Type": "application/json", "Authorization":
                                              f"Bearer {os.environ.get('RUNPOD_API_KEY', 'proxy-injected')}"})
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.loads(r.read())

    def _http(self, body: dict) -> dict:
        return self._req(f"https://api.runpod.ai/v2/{self.endpoint}/runsync", body)

    def _status(self, job_id: str) -> dict:
        return self._req(f"https://api.runpod.ai/v2/{self.endpoint}/status/{job_id}")

    def _wait(self, res: dict) -> dict:
        """runsync returns after ~90 s with the job still IN_QUEUE/IN_PROGRESS (cold start, long video): keep
        polling /status until it finishes instead of treating that as a failure."""
        deadline = time.time() + self.timeout_s
        while res.get("status") in ("IN_QUEUE", "IN_PROGRESS") and res.get("id") and time.time() < deadline:
            time.sleep(self.poll_s)
            res = self.poll(res["id"])
        return res

    def run(self, graph: dict, output_node: str, images: dict[str, bytes] | None = None) -> list[bytes]:
        body: dict = {"workflow": graph}
        if images:  # worker-comfyui writes these into ComfyUI's input folder before queueing
            body["images"] = [{"name": n, "image": base64.b64encode(d).decode()} for n, d in images.items()]
        res = self._wait(self.http({"input": body}))
        if res.get("status") != "COMPLETED":
            raise RuntimeError(f"RunPod job {res.get('id')}: {res.get('status')} {res.get('error', '')}")
        out = res.get("output", {})
        # worker-comfyui returns every saved file (SaveImage and SaveVideo alike) in `images`; accept `videos` too
        items = out.get("images", []) + out.get("videos", [])
        return [base64.b64decode(i["data"]) for i in items if i.get("type") == "base64"]


def transport_from_env():
    if os.environ.get("RUNPOD_COMFY_ENDPOINT"):
        return RunPodComfy(os.environ["RUNPOD_COMFY_ENDPOINT"])
    if os.environ.get("COMFYUI_URL"):
        return DirectComfy(os.environ["COMFYUI_URL"])
    raise ProviderNotConfigured("set COMFYUI_URL or RUNPOD_COMFY_ENDPOINT for STUDIO_IMAGE=comfyui:*")


# ---------------------------------------------------------------- provider

class ComfyImageProvider(ImageProvider):
    def __init__(self, workflow: str, *, transport=None, usd_per_image: float | None = None, root: Path | None = None):
        self.manifest, self.graph = load_workflow(workflow, root)
        self.transport = transport or transport_from_env()
        self.usd = usd_per_image if usd_per_image is not None else float(os.environ.get("STUDIO_COMFY_USD_PER_IMAGE", "0.012"))
        self.name = f"comfyui:{workflow}@{self.manifest.version}"

    def estimate_usd(self, width, height):
        return self.usd

    def generate(self, prompt, out, *, width, height, seed, negative_prompt=None, style=None, lora=None,
                 lora_strength=None):
        g = patch(self.graph, self.manifest, {"prompt": prompt, "negative": negative_prompt, "seed": seed,
                                              "width": width, "height": height, "lora": lora,
                                              "lora_strength": lora_strength})
        images = self.transport.run(g, self.manifest.output_node)
        if not images:
            raise RuntimeError(f"{self.name}: no image returned")
        out = Path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(images[0])
        gen = Generation(provider="comfyui", model=f"{self.manifest.name}@{self.manifest.version}", prompt=prompt,
                         negative_prompt=negative_prompt, seed=seed,
                         params={"width": width, "height": height, "style": style, "lora": lora,
                                 "lora_strength": lora_strength,
                                 "models": [f"{m.file} ({m.licence})" for m in self.manifest.models]})
        return GeneratedMedia(out, gen, self.usd)


class ComfyVideoProvider:
    """Self-hosted image-to-video (e.g. Wan 2.2 TI2V-5B, Apache-2.0) on the same transports.

    The finished still is resized to the workflow's frame (multiples of 32), sent with the job, and the
    clip comes back as one MP4. Frame count is 4n+1 at the workflow's 24 fps, so `seconds` is rounded."""

    FPS = 24

    def __init__(self, workflow: str, *, transport=None, usd_per_second: float | None = None, root: Path | None = None,
                 width: int = 1280, height: int = 704):
        self.manifest, self.graph = load_workflow(workflow, root)
        for slot in ("image", "prompt", "frames"):
            if slot not in self.manifest.inputs:
                raise ValueError(f"workflow {workflow}: an image-to-video workflow needs a '{slot}' input")
        self.transport = transport or transport_from_env()
        self.usd = usd_per_second if usd_per_second is not None else float(
            os.environ.get("STUDIO_COMFY_USD_PER_VIDEO_S", "0.02"))
        self.width, self.height = width, height
        self.name = f"comfyui:{workflow}@{self.manifest.version}"

    def estimate_usd(self, seconds: float) -> float:
        return self.usd * seconds

    @classmethod
    def frames_for(cls, seconds: float) -> int:
        n = max(1, round((seconds * cls.FPS - 1) / 4))
        return 4 * n + 1

    def image_to_video(self, image, prompt, out, *, seconds, seed, negative_prompt=None):
        import io
        from PIL import Image, ImageOps
        from .base import GeneratedMedia
        with Image.open(image) as im:
            frame = ImageOps.fit(im.convert("RGB"), (self.width, self.height), Image.LANCZOS)
        buf = io.BytesIO()
        frame.save(buf, "PNG")
        name = f"start_{uuid.uuid4().hex[:8]}.png"
        frames = self.frames_for(seconds)
        g = patch(self.graph, self.manifest, {"prompt": prompt, "negative": negative_prompt, "seed": seed,
                                              "width": self.width, "height": self.height, "frames": frames,
                                              "image": name})
        files = self.transport.run(g, self.manifest.output_node, images={name: buf.getvalue()})
        if not files:
            raise RuntimeError(f"{self.name}: no video returned")
        out = Path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(files[0])
        secs = frames / self.FPS
        gen = Generation(provider="comfyui", model=f"{self.manifest.name}@{self.manifest.version}", prompt=prompt,
                         negative_prompt=negative_prompt, seed=seed,
                         params={"seconds": secs, "frames": frames, "width": self.width, "height": self.height,
                                 "source_image": str(image),
                                 "models": [f"{m.file} ({m.licence})" for m in self.manifest.models]})
        return GeneratedMedia(out, gen, self.estimate_usd(secs))
