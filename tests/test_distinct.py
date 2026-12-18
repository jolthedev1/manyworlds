"""Visual distinctness QC (studio/editorial/distinct.py)."""
from __future__ import annotations

import numpy as np

from studio.editorial import distinct as D


def _frame(ground, *, box=None, ink=(235, 227, 207), seed=0, w=256, h=144):
    img = np.empty((h, w, 3), np.uint8)
    img[:] = ground
    rng = np.random.default_rng(seed)
    x0, y0 = box or (int(rng.integers(20, 120)), int(rng.integers(10, 60)))
    img[y0:y0 + 50, x0:x0 + 110] = ink
    img[y0 + 20:y0 + 24, 10:w - 10] = ink
    return img


def _cut(frames_per_shot, shot_frames):
    frames = np.stack([f for f in shot_frames for _ in range(frames_per_shot)])
    shots = [(i * frames_per_shot / 2, (i + 1) * frames_per_shot / 2, i * frames_per_shot / 2 + 0.3, f"b{i}")
             for i in range(len(shot_frames))]
    return frames, shots


def test_phash_and_distance_behave():
    a = _frame((14, 21, 32), seed=1)
    da, db = D.describe(a), D.describe(a.copy())
    assert D.distance(da, db) < 1e-6
    light = _frame((240, 231, 211), ink=(27, 26, 23), seed=2)
    assert D.distance(da, D.describe(light)) > 0.4
    assert D.phash(a).shape == D.phash(light).shape


def test_an_all_navy_cut_scores_high_sameness_and_ground_monopoly():
    frames, shots = _cut(4, [_frame((14, 21, 32), seed=i) for i in range(24)])
    findings, stats = D.distinctness(frames, 2.0, shots, designed={s[3] for s in shots})
    checks = {f.check for f in findings}
    assert "ground_monopoly" in checks and "luminance_range" in checks
    assert stats["ground_share"] > 0.9
    assert stats["light_share"] == 0
    assert stats["sameness_designed"] > 45


def test_a_varied_cut_passes():
    grounds = [((14, 21, 32), (235, 227, 207)), ((240, 231, 211), (27, 26, 23)), ((111, 76, 48), (250, 247, 240)),
               ((233, 228, 212), (30, 42, 51)), ((34, 57, 107), (240, 235, 225)), ((200, 102, 30), (20, 18, 16))]
    frames, shots = _cut(4, [_frame(*grounds[i % 6][:1], ink=grounds[i % 6][1], seed=i) for i in range(24)])
    findings, stats = D.distinctness(frames, 2.0, shots, designed={s[3] for s in shots})
    assert stats["sameness_designed"] < 30
    assert stats["light_share"] >= 0.3
    assert not [f for f in findings if f.check in ("ground_monopoly", "sameness_designed") and f.severity == "major"]


def test_rules_merge_the_yaml_over_the_defaults():
    r = D.rules({"range": {"distinct": {"sameness_max": 10}}})
    assert r["sameness_max"] == 10 and r["light_luma"] == D.DEFAULTS["light_luma"]
