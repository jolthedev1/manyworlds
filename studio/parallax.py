"""2.5D parallax: move a still with a virtual camera, using an estimated depth map.

Depth model, best available first (STUDIO_DEPTH_MODEL overrides with a path):
- Depth Anything 3 Mono-Large (Apache-2.0; ONNX fp16 build with the sky head folded in,
  data/da3mono_large_fp16.onnx): sharp object edges, correct floors and skies. About 5 s per still
  at 518 px on 4 CPU cores. Its depth is snapped to the picture's edges with a guided filter, and
  the foreground is grown slightly so a moving edge carries its own pixels instead of tearing the
  background.
- MiDaS v2.1 small (MIT, data/midas_small.onnx): fast and soft; blurred so edges never tear.

Near pixels move more than far ones. Sampling is backward-mapped, so there are no holes, and the
amplitude is kept small so stretching stays invisible. There is no warping or flicker, which is the
point: motion that reads as documentary camera work, not AI video.
"""

from __future__ import annotations

import os
import subprocess
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

DATA = Path(__file__).resolve().parent.parent / "data"
MODEL = DATA / "midas_small.onnx"
DA3 = DATA / "da3mono_large_fp16.onnx"
DA3_URL = ("https://huggingface.co/Jens-Duttke/Depth-Anything-3-MONO-ONNX/resolve/main/"
           "da-v3-mono-large_fp16_opset21_optimized.onnx")
DA3_SHA256 = "33f7e4e609bb13ba7874edcc274a92a6ca5cbea8d1c54abeb1dbb2e7441fb764"
DA3_SIZES = (252, 364, 518, 728, 1036)  # the only input sizes the DA3 build accepts


def depth_model() -> Path | None:
    """The depth model parallax will use: STUDIO_DEPTH_MODEL, else DA3 Mono-Large, else MiDaS small."""
    env = os.environ.get("STUDIO_DEPTH_MODEL")
    if env:
        return Path(env)
    return next((m for m in (DA3, MODEL) if m.is_file()), None)


@lru_cache(maxsize=2)
def _session(path: str):
    import onnxruntime as ort
    so = ort.SessionOptions()
    # STUDIO_ONNX_THREADS caps the threads (parallel test workers or renders would oversubscribe the CPU)
    so.intra_op_num_threads = int(os.environ.get("STUDIO_ONNX_THREADS") or 0) or os.cpu_count() or 4
    return ort.InferenceSession(path, so, providers=["CPUExecutionProvider"])


def _is_da3(path: Path) -> bool:
    return "da3" in path.name.lower() or "depth-anything-3" in path.name.lower()


def _infer(sess, img_bgr: np.ndarray, size: int) -> np.ndarray:
    inp = sess.get_inputs()[0]
    rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    x = cv2.resize(rgb, (size, size), interpolation=cv2.INTER_AREA)
    x = (x - np.array([0.485, 0.456, 0.406])) / np.array([0.229, 0.224, 0.225])
    dtype = np.float16 if "float16" in inp.type else np.float32
    x = x.transpose(2, 0, 1)[None].astype(dtype)
    out = sess.run(None, {inp.name: x})[0].squeeze().astype(np.float32)
    return cv2.resize(out, (img_bgr.shape[1], img_bgr.shape[0]), interpolation=cv2.INTER_CUBIC)


def guided_filter(guide: np.ndarray, src: np.ndarray, radius: int, eps: float = 1e-3) -> np.ndarray:
    """He et al. guided filter (grey guide): smooths src inside regions, keeps the guide's edges."""
    g = guide.astype(np.float32)
    s = src.astype(np.float32)
    k = (2 * radius + 1, 2 * radius + 1)
    box = lambda a: cv2.boxFilter(a, -1, k, borderType=cv2.BORDER_REFLECT)  # noqa: E731
    mg, ms = box(g), box(s)
    a = (box(g * s) - mg * ms) / (box(g * g) - mg * mg + eps)
    b = ms - a * mg
    return box(a) * g + box(b)


def refine_depth(near: np.ndarray, img_bgr: np.ndarray) -> np.ndarray:
    """Snap a sharp depth map to the picture's edges and grow the foreground a few pixels, so a near
    edge drags its own pixels when the camera moves rather than smearing the background behind it."""
    w = img_bgr.shape[1]
    grow = max(1, w // 320)
    near = cv2.dilate(near, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * grow + 1, 2 * grow + 1)))
    guide = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    near = guided_filter(guide, near, radius=max(2, w // 160), eps=2e-3)
    return np.clip(near, 0.0, 1.0)


DEPTH_VERSION = "1"  # bump when _estimate's maths change: every cached depth map becomes a miss


def estimate_depth(img_bgr: np.ndarray, model: Path | None = None) -> np.ndarray:
    """Returns nearness in [0, 1] (1 = closest), same size as the image. Cached by content (studio.cache, kind
    "depth"): the picture's pixels, the model file (name and size), the DA3 input size and DEPTH_VERSION. A rerun
    of a video, a thumbnail of a plate already split, or a test suite pays DA3's 5-18 s per still once."""
    model = model or depth_model()
    if model is None or not Path(model).is_file():
        raise FileNotFoundError(f"no depth model: put DA3 Mono-Large at {DA3} (python -m studio.parallax fetch) "
                                f"or MiDaS small at {MODEL}")
    import io

    from .cache import cache
    c = cache("depth")
    m = Path(model)
    key = c.key("depth", DEPTH_VERSION, m.name, m.stat().st_size, os.environ.get("STUDIO_DEPTH_SIZE", "518"),
                str(img_bgr.shape), str(img_bgr.dtype), np.ascontiguousarray(img_bgr).tobytes())

    def make() -> bytes:
        buf = io.BytesIO()
        np.save(buf, np.asarray(_estimate(img_bgr, m)))
        return buf.getvalue()
    return np.load(io.BytesIO(c.get_or_make_bytes(key, make, ".npy")))


def _estimate(img_bgr: np.ndarray, model: Path) -> np.ndarray:
    sess = _session(str(model))
    if _is_da3(Path(model)):
        size = int(os.environ.get("STUDIO_DEPTH_SIZE", "518"))
        size = min(DA3_SIZES, key=lambda s: abs(s - size))
        out = _infer(sess, img_bgr, size)
        lo, hi = np.percentile(out, (1, 99.5))  # disparity 0..5, sky 0: robust range, not a stray pixel
        near = np.clip((out - lo) / (hi - lo + 1e-9), 0.0, 1.0)
        return refine_depth(near, img_bgr)
    inp = sess.get_inputs()[0]
    out = _infer(sess, img_bgr, inp.shape[2] if isinstance(inp.shape[2], int) else 256)
    out = (out - out.min()) / (out.max() - out.min() + 1e-9)
    # soften edges so foreground objects don't tear
    return cv2.GaussianBlur(out, (0, 0), sigmaX=max(2, img_bgr.shape[1] / 400))


def fetch_da3(dest: Path = DA3) -> Path:
    """Download DA3 Mono-Large (Apache-2.0, ~690 MB) from Hugging Face and verify its checksum."""
    import hashlib
    import urllib.request
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    urllib.request.urlretrieve(DA3_URL, tmp)
    digest = hashlib.sha256(tmp.read_bytes()).hexdigest()
    if digest != DA3_SHA256:
        tmp.unlink()
        raise RuntimeError(f"DA3 checksum mismatch ({digest}); not installed")
    tmp.replace(dest)
    return dest


def _ease(t: np.ndarray | float) -> float:
    return 0.5 - 0.5 * np.cos(np.pi * t)


def render_parallax(image: Path, out: Path, *, seconds: float, fps: int = 30, width: int = 1920,
                    height: int = 1080, direction: str = "right", strength: float = 0.025,
                    zoom: tuple[float, float] = (1.06, 1.12), depth: np.ndarray | None = None) -> Path:
    src = cv2.imread(str(image))
    if src is None:
        raise ValueError(f"cannot read {image}")
    # cover-fit to the output frame
    scale = max(width / src.shape[1], height / src.shape[0])
    src = cv2.resize(src, (int(np.ceil(src.shape[1] * scale)), int(np.ceil(src.shape[0] * scale))),
                     interpolation=cv2.INTER_LANCZOS4)
    y0, x0 = (src.shape[0] - height) // 2, (src.shape[1] - width) // 2
    src = src[y0:y0 + height, x0:x0 + width]
    near = estimate_depth(src) if depth is None else cv2.resize(depth, (width, height))
    dx_sign = {"right": 1, "left": -1}.get(direction, 1)
    gx, gy = np.meshgrid(np.arange(width, dtype=np.float32), np.arange(height, dtype=np.float32))
    cx, cy = width / 2, height / 2
    # centred grids and nearness in float32: each frame's map is then one fused, multithreaded
    # cv2.addWeighted (a * gx + b * near + c) instead of float64 numpy temporaries (~1e-4 px apart)
    gx, gy, near = gx - cx, gy - cy, near.astype(np.float32)
    n = max(1, int(round(seconds * fps)))
    out.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{width}x{height}",
         "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p",
         str(out)], stdin=subprocess.PIPE)  # an intermediate (the renderer re-encodes): fast preset, low CRF
    try:
        for i in range(n):
            p = _ease(i / max(1, n - 1))
            z = zoom[0] + (zoom[1] - zoom[0]) * p
            shift = dx_sign * (p - 0.5) * strength * width  # camera translation in px at nearness 1
            # backward map: where in the source does each output pixel come from
            mx = cv2.addWeighted(gx, 1 / z, near, -shift, cx)
            my = cv2.addWeighted(gy, 1 / z, near, -0.25 * abs(shift) * (p - 0.5), cy)
            frame = cv2.remap(src, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
            proc.stdin.write(frame.tobytes())
    finally:
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg failed encoding parallax clip")
    return out


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["fetch"]:
        print(fetch_da3())
    else:
        print("usage: python -m studio.parallax fetch   # download DA3 Mono-Large depth (Apache-2.0)")
