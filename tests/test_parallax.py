"""2.5D parallax: a still becomes a clip of the right length that moves, near pixels more than far."""
import subprocess

import cv2
import numpy as np
import pytest

from studio.parallax import MODEL, depth_model, render_parallax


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


def test_depth_model_prefers_env_then_da3_then_midas(tmp_path, monkeypatch):
    from studio import parallax as px
    monkeypatch.setattr(px, "DA3", tmp_path / "da3mono_large_fp16.onnx")
    monkeypatch.setattr(px, "MODEL", tmp_path / "midas_small.onnx")
    monkeypatch.delenv("STUDIO_DEPTH_MODEL", raising=False)
    assert px.depth_model() is None
    px.MODEL.write_bytes(b"x")
    assert px.depth_model() == px.MODEL
    px.DA3.write_bytes(b"x")
    assert px.depth_model() == px.DA3
    monkeypatch.setenv("STUDIO_DEPTH_MODEL", str(tmp_path / "other.onnx"))
    assert px.depth_model() == tmp_path / "other.onnx"


def test_refined_depth_keeps_the_pictures_edges_and_grows_the_foreground():
    import numpy as np
    from studio.parallax import refine_depth
    img = np.zeros((180, 320, 3), np.uint8)
    img[:, 160:] = 255                                  # a hard edge in the picture at x=160
    near = np.zeros((180, 320), np.float32)
    near[:, 160:] = 1.0                                 # the bright half is near
    near += np.random.default_rng(0).normal(0, 0.05, near.shape).astype(np.float32)  # model noise
    out = refine_depth(near, img)
    assert out.min() >= 0 and out.max() <= 1
    assert out[:, 150].mean() < 0.2 and out[:, 170].mean() > 0.8     # the edge stays sharp
    assert out[:, 40:120].std() < near[:, 40:120].std() / 2           # noise inside regions is smoothed


def test_doctor_suggests_the_sharper_depth_model(monkeypatch, tmp_path):
    from studio import doctor, parallax as px
    midas = tmp_path / "midas_small.onnx"
    midas.write_bytes(b"x")
    monkeypatch.setattr(px, "depth_model", lambda: midas)
    c = next(c for c in doctor.check_tools() if c.name == "depth model")
    assert c.status == doctor.WARN and "studio.parallax fetch" in c.fix
    monkeypatch.setattr(px, "depth_model", lambda: None)
    c = next(c for c in doctor.check_tools() if c.name == "depth model")
    assert c.status == doctor.WARN and "missing" in c.detail


@pytest.mark.model
@pytest.mark.skipif(depth_model() is None and not MODEL.is_file(), reason="no depth model in data/")
def test_real_depth_model_returns_nearness_in_range():
    """The one test that runs the real ONNX depth model (MiDaS small by default; STUDIO_DEPTH_MODEL picks another).
    Everything else gets a stub from conftest; run with `pytest -m model`."""
    import studio.parallax as px
    h, w = 120, 200
    img = np.zeros((h, w, 3), np.uint8)
    img[h // 2:] = (60, 120, 60)  # a ground plane under a sky
    img[: h // 2] = (220, 180, 120)
    near = px.estimate_depth(img)
    assert near.shape == (h, w) and 0.0 <= float(near.min()) and float(near.max()) <= 1.0
    assert px.estimate_depth.__module__ == "studio.parallax"  # the real one, not conftest's stub
