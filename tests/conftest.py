import os

import pytest

from studio.db import connect
from studio.schemas.shotlist import ShotList
from studio.schemas.voice import Word, WordAlignment
from studio.run.artifacts import ArtifactStore


@pytest.fixture
def conn(tmp_path):
    return connect(tmp_path / "t.db")


@pytest.fixture
def store(conn, tmp_path):
    return ArtifactStore(conn, tmp_path)


def make_alignment(n=12, gap_every=4):
    words, t = [], 0.3
    for i in range(n):
        words.append(Word(word=f"w{i}", start=t, end=t + 0.3))
        t += 0.3 + (0.4 if (i + 1) % gap_every == 0 else 0.05)
    return WordAlignment(audio_file="vo.wav", duration=t + 0.2, words=words, method="test")


def make_shotlist(spans=((0, 3), (4, 7), (8, 11)), types=("ai_still", "motion_graphic", "stock")):
    beats = []
    for i, ((a, b), t) in enumerate(zip(spans, types, strict=True)):
        shot = {"type": t, "prompt_or_query": f"query {i}"}
        if t == "motion_graphic":
            shot["graphic"] = {"component": "big_number", "props": {"value": 6.8, "label": "borrowed"}}
        beats.append({"id": f"b{i}", "words": {"from": a, "to": b}, "intent": "show the thing", "shot": shot})
    return ShotList.model_validate({"video_id": "v1", "channel": "c", "vo": {"file": "vo.wav", "alignment": "w.json"},
                                    "beats": beats})


# ---------------------------------------------------------------- speed: no real depth model, no retry pauses
#
# Markers (pyproject [tool.pytest.ini_options]): `render` spawns node/Remotion, Manim or a real ffmpeg encode;
# `model` runs a real ONNX model. Both are deselected by default. Run them with
#     PYTHONPATH=. pytest -m "render or model"           # only those
#     PYTHONPATH=. pytest -m ""                          # everything
# and in parallel with `-n 4` (pytest-xdist).


if os.environ.get("PYTEST_XDIST_WORKER_COUNT"):  # under pytest-xdist: share the cores between workers
    os.environ.setdefault("STUDIO_ONNX_THREADS",
                          str(max(1, (os.cpu_count() or 4) // int(os.environ["PYTEST_XDIST_WORKER_COUNT"]))))


def _depth_stub(img_bgr, model=None):
    """A cheap, deterministic stand-in for parallax.estimate_depth: nearness rises toward the bottom of the
    frame (the usual ground plane) with a little of the picture's own brightness, in [0, 1], same size."""
    import numpy as np

    h, w = img_bgr.shape[:2]
    ramp = np.linspace(0.15, 0.85, h, dtype=np.float32)[:, None]
    lum = img_bgr[..., :3].mean(axis=2, dtype=np.float32) / 255.0 if img_bgr.ndim == 3 else img_bgr / 255.0
    return np.clip(0.8 * ramp + 0.2 * lum, 0.0, 1.0).astype(np.float32)


def _small_parallax(real):
    """render_parallax at 384x216 unless the caller asks for a size (the pipeline's 1080p clips cost ~8 s each)."""
    def render_parallax(image, out, *, width=None, height=None, **kw):
        return real(image, out, width=width or 384, height=height or 216, **kw)
    return render_parallax


@pytest.fixture(autouse=True)
def _fast_test_defaults(request, monkeypatch):
    """Every test runs without the 656 MB depth model, with small parallax clips and without real retry sleeps.
    A test marked `model` gets the real depth estimate (MiDaS small unless STUDIO_DEPTH_MODEL says otherwise);
    a test marked `render` gets full-size parallax."""
    from studio import llm, parallax
    from studio.agents import assets

    if request.node.get_closest_marker("model") is None:
        monkeypatch.setattr(parallax, "estimate_depth", _depth_stub)
    if request.node.get_closest_marker("render") is None:  # tests check plans, not pixels: draw parallax small
        small = _small_parallax(parallax.render_parallax)
        monkeypatch.setattr(parallax, "render_parallax", small)
        monkeypatch.setattr(assets, "render_parallax", small)
    elif not os.environ.get("STUDIO_DEPTH_MODEL") and parallax.MODEL.is_file():
        monkeypatch.setenv("STUDIO_DEPTH_MODEL", str(parallax.MODEL))
    zero = lambda pauses: tuple(0.0 for _ in pauses)  # same retry count, no waiting
    monkeypatch.setattr(llm, "RETRY_PAUSES", zero(llm.RETRY_PAUSES))
    for obj in vars(llm).values():
        if isinstance(obj, type) and "RETRY_PAUSES" in vars(obj):
            monkeypatch.setattr(obj, "RETRY_PAUSES", zero(obj.RETRY_PAUSES))
