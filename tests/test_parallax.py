"""2.5D parallax: a still becomes a clip of the right length that moves, near pixels more than far."""
import subprocess

import cv2
import numpy as np

from studio.parallax import render_parallax


def _frames(path, w, h):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                       capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.uint8).reshape(-1, h, w).astype(np.float32)


def test_parallax_moves_near_more_than_far(tmp_path):
    w, h = 320, 180
    rng = np.random.default_rng(1)
    img = cv2.GaussianBlur((rng.random((h, w, 3)) * 255).astype(np.uint8), (0, 0), 2)
    cv2.imwrite(str(tmp_path / "in.png"), img)
    depth = np.zeros((h, w), np.float32)
    depth[:, : w // 2] = 1.0  # left half near, right half far
    out = render_parallax(tmp_path / "in.png", tmp_path / "out.mp4", seconds=1.0, fps=10, width=w, height=h,
                          strength=0.08, zoom=(1.0, 1.0), depth=depth)
    f = _frames(out, w, h)
    assert len(f) == 10
    diff = np.abs(f[-1] - f[0])
    near, far = diff[20:-20, 20 : w // 2 - 20].mean(), diff[20:-20, w // 2 + 20 : -20].mean()
    assert near > 3 * far + 1
