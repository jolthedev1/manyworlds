"""v1.7 composition-aware camera: pushes go into the picture's subject, never past an edge."""

from __future__ import annotations

import numpy as np
from PIL import Image

from studio.art.composition import LIMIT, focus_point


def test_focus_moves_toward_the_subject_and_stays_inside():
    img = np.full((54, 96), 0.2); img[8:20, 70:86] = 0.95  # subject top-right
    fx, fy = focus_point(img)
    assert fx > 0.55 and fy < 0.45
    img = np.full((54, 96), 0.8); img[36:50, 2:14] = 0.05  # dark subject bottom-left, at the edge
    fx, fy = focus_point(img)
    assert LIMIT[0] <= fx < 0.45 and 0.55 < fy <= LIMIT[1]


def test_flat_or_noisy_pictures_keep_the_centre():
    assert focus_point(np.full((54, 96), 0.5)) == (0.5, 0.5)
    fx, fy = focus_point(np.random.default_rng(1).random((54, 96)))
    assert abs(fx - 0.5) < 0.15 and abs(fy - 0.5) < 0.15


def test_reads_image_files(tmp_path):
    a = np.full((360, 640, 3), 30, np.uint8); a[40:140, 420:560] = (240, 200, 60)
    Image.fromarray(a).save(tmp_path / "x.png")
    fx, fy = focus_point(tmp_path / "x.png")
    assert fx > 0.55 and fy < 0.45


def test_render_camera_defaults_to_centre():
    from studio.schemas.render_plan import RenderCamera
    c = RenderCamera(move="push_in")
    assert (c.focus_x, c.focus_y) == (0.5, 0.5)


def test_backdrop_camera_alternates_and_respects_the_beat(tmp_path):
    from types import SimpleNamespace as NS
    from studio.render import _backdrop_cam
    from studio.schemas.shotlist import Camera, CameraMove
    a = np.full((180, 320, 3), 20, np.uint8); a[20:70, 220:300] = 230
    Image.fromarray(a).save(tmp_path / "bg.png")
    still = NS(shot=NS(camera=Camera()))
    c0, c1 = _backdrop_cam(still, 0, tmp_path / "bg.png", 0), _backdrop_cam(still, 1, tmp_path / "bg.png", 12)
    assert {c0.move, c1.move} == {"push_in", "pull_out"} and c1.delay_frames == 12
    assert c0.focus_x > 0.55
    panned = NS(shot=NS(camera=Camera(move=CameraMove.pan_left, start_scale=1.2, end_scale=1.2)))
    assert _backdrop_cam(panned, 0, tmp_path / "bg.png", 0).move == "pan_left"
