"""House treatment for real media: one light box for photos, video, documents and archive."""

import cv2
import numpy as np

from studio.treatment import (ARCHIVE, DOCUMENT, PHOTO, VIDEO, Grade, ffmpeg_filter, look_report, lut_apply, mount,
                              push_plan, treat)


def _ramp(h=32, w=256):
    g = np.tile(np.linspace(0, 255, w, dtype=np.float32), (h, 1))
    return np.stack([g, g, g], -1).astype(np.uint8)


def _photo(seed=0, h=270, w=480):
    rng = np.random.default_rng(seed)
    img = cv2.resize((rng.random((9, 16, 3)) * 255).astype(np.uint8), (w, h), interpolation=cv2.INTER_CUBIC)
    img[:20] = 255   # clipped sky
    img[-20:] = 0    # crushed shadow
    return img


def test_print_range_lifts_blacks_and_tames_whites():
    out = PHOTO.apply(_ramp())
    lab = cv2.cvtColor(out, cv2.COLOR_BGR2LAB)[..., 0].astype(float) * 100 / 255
    assert 3 < lab[:, 0].mean() < 14          # black becomes ink, not #000
    assert 88 < lab[:, -1].mean() < 96        # white becomes paper, not #FFF
    b = cv2.cvtColor(out, cv2.COLOR_BGR2LAB)[..., 2].astype(float) - 128
    assert b[:, -1].mean() > 2                # highlights are warm


def test_grade_is_monotonic_in_luminance():
    lum = cv2.cvtColor(PHOTO.apply(_ramp()), cv2.COLOR_BGR2GRAY)[0].astype(int)
    assert (np.diff(lum) >= -1).all()


def test_accent_hue_is_protected_others_desaturated():
    g = Grade(saturation=0.3, accent="#D9822B", accent_saturation=1.0, split=0.0, contrast=0.0,
              black="#000000", white="#FFFFFF")
    orange = np.array([[[0.85, 0.51, 0.17]]], np.float32)
    blue = np.array([[[0.2, 0.3, 0.8]]], np.float32)
    sat = lambda c: float(c.max() - c.min())  # noqa: E731
    assert sat(g.apply_rgb(orange)) > 0.9 * sat(orange)
    assert sat(g.apply_rgb(blue)) < 0.5 * sat(blue)


def test_archive_is_a_duotone():
    out = cv2.cvtColor(ARCHIVE.apply(_photo(1)), cv2.COLOR_BGR2RGB).astype(float) / 255
    # every pixel lies on the segment from ink to paper: two colours, no stray hues from the source
    ink = np.array([0x1E, 0x25, 0x30]) / 255
    paper = np.array([0xED, 0xE3, 0xCF]) / 255
    d = paper - ink
    t = ((out - ink) @ d) / (d @ d)
    resid = np.linalg.norm(out - (ink + t[..., None] * d), axis=-1)
    assert resid.max() < 0.02


def test_document_turns_white_page_into_paper():
    page = np.full((100, 100, 3), 255, np.uint8)
    page[40:60, 10:90] = 0
    out = DOCUMENT.apply(page)
    assert out[5, 5].tolist() != [255, 255, 255] and out[5, 5, 2] > out[5, 5, 0]   # warm paper (BGR)
    assert out[50, 50].max() < 80                                                  # ink stays dark


def test_cube_lut_reproduces_the_grade_for_video():
    rgb = cv2.cvtColor(_photo(2), cv2.COLOR_BGR2RGB).astype(np.float32) / 255
    direct = VIDEO.apply_rgb(rgb)
    via_lut = lut_apply(rgb, VIDEO.cube(33))
    assert np.abs(direct - via_lut).mean() < 0.006


def test_ffmpeg_filter_chain(tmp_path):
    lut = VIDEO.write_cube(tmp_path / "house.cube")
    vf = ffmpeg_filter(lut, "video", fps_out=30)
    assert vf.startswith("minterpolate=fps=30") and "lut3d=" in vf and "noise=" in vf and "framerate" not in vf
    assert lut.read_text().count("\n") == 33 ** 3 + 4


def test_treat_and_mount_are_deterministic_and_house_sized():
    img = _photo(3)
    a, b = treat(img, "photo", seed=4), treat(img, "photo", seed=4)
    assert np.array_equal(a, b)
    m = mount(a, "auto")
    assert m.shape == (1080, 1920, 3)
    # a small source is mounted as a print on the ground, not blown up to full bleed
    assert np.abs(m[5, 5].astype(int) - m[540, 960].astype(int)).sum() > 0
    assert mount(cv2.resize(a, (1920, 1080)), "auto").shape == (1080, 1920, 3)


def test_push_plan_settles_and_refuses_upscaling():
    p = push_plan(4000, 2600, 6.0)
    assert p["mount"] == "full" and abs(p["end"] - 1.09) < 1e-6 and p["move_seconds"] == 4.5
    assert push_plan(4000, 2600, 30.0)["end"] == 1.12      # capped
    small = push_plan(1024, 768, 5.0)
    assert small["mount"] == "print" and small["end"] == 1.0


def test_look_report_flags_untreated_and_passes_treated():
    rng = np.random.default_rng(5)  # a cool, clipped daylight photo: blue cast, #000 shadows, #FFF sky
    grey = cv2.resize((rng.random((9, 16)) * 255).astype(np.uint8), (480, 270), interpolation=cv2.INTER_CUBIC)
    raw = np.stack([np.clip(grey * 1.15, 0, 255), grey, grey * 0.85], -1).astype(np.uint8)  # BGR: blue cast
    raw[:20], raw[-20:] = 255, 0
    assert not look_report(raw)["ok"]
    assert look_report(treat(raw, "photo"))["ok"]
