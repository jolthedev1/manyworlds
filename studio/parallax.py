"""2.5D parallax: move a still with a virtual camera, using an estimated depth map.

Depth comes from MiDaS v2.1 small (MIT license, ONNX, data/midas_small.onnx). Near
pixels move more than far ones; sampling is backward-mapped so there are no holes, and
amplitude is kept small so stretching stays invisible. No warping or flicker, which is
the point: motion that reads as documentary camera work, not AI video.
"""

from __future__ import annotations

import subprocess
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

MODEL = Path(__file__).resolve().parent.parent / "data" / "midas_small.onnx"


@lru_cache(maxsize=1)
def _session():
    import onnxruntime as ort
    if not MODEL.exists():
        raise FileNotFoundError(f"{MODEL} missing; download model-small.onnx from the MiDaS v2_1 GitHub release")
    return ort.InferenceSession(str(MODEL), providers=["CPUExecutionProvider"])


def estimate_depth(img_bgr: np.ndarray) -> np.ndarray:
    """Returns nearness in [0, 1] (1 = closest), same size as the image."""
    sess = _session()
    inp = sess.get_inputs()[0]
    size = inp.shape[2] if isinstance(inp.shape[2], int) else 256
    rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    x = cv2.resize(rgb, (size, size), interpolation=cv2.INTER_CUBIC)
    x = (x - np.array([0.485, 0.456, 0.406])) / np.array([0.229, 0.224, 0.225])
    x = x.transpose(2, 0, 1)[None].astype(np.float32)
    out = sess.run(None, {inp.name: x})[0].squeeze()
    out = cv2.resize(out, (img_bgr.shape[1], img_bgr.shape[0]), interpolation=cv2.INTER_CUBIC)
    out = (out - out.min()) / (out.max() - out.min() + 1e-9)
    # soften edges so foreground objects don't tear
    return cv2.GaussianBlur(out, (0, 0), sigmaX=max(2, img_bgr.shape[1] / 400))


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
