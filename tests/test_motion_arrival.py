"""v2.7 motion fixes: a scene arriving through a transition arrives composed (its entrances that would run
during the transition are already done), and an iris opens from the outgoing scene's accent element."""
import os
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from studio.schemas.channel import ChannelBible
from studio.schemas.render_plan import RenderBeat, RenderMotion, RenderPlan, RenderTexture
from studio.schemas.stage import StageStyle
from studio.stage import render_stage

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "renderer" / "src"
BIBLE = ChannelBible.model_validate_json((ROOT / "fixtures/channel_business.json").read_text())
BROWSER = os.environ.get("REMOTION_BROWSER",
                         "/opt/pw-browsers/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell")


def test_arrive_rule_is_wired_into_every_stage_entrance():
    ctx = (SRC / "motion/context.tsx").read_text()
    assert "export const arrive = (delay: number, arrival: number): number =>" in ctx and "ARRIVAL_SETTLE = 24" in ctx
    assert "ArrivalProvider frames={arrival}" in (SRC / "motion/MotionBeat.tsx").read_text()
    for rel in ("kit/common.tsx", "kit/stage/parts.tsx", "kit/stage/PortraitRoster.tsx", "kit/stage/PortraitFrame.tsx",
                "kit/stage/PhotoProp.tsx", "kit/stage/DocQuote.tsx", "kit/stage/NameWall.tsx", "kit/stage/HeroNumber.tsx"):
        assert "arrive(" in (SRC / rel).read_text(), rel


def test_iris_origin_prefers_the_accent_element():
    iris = (SRC / "motion/iris.tsx").read_text()
    assert "IRIS_ORIGIN_SELECTORS = ['[data-accent]', '[data-carry~=\"highlight\"]', '[data-carry~=\"figure\"]']" in iris
    assert "data-accent={tone === 'accent'" in (SRC / "kit/stage/parts.tsx").read_text()
    assert "<IrisOrigin" in (SRC / "motion/MotionBeat.tsx").read_text()


def _plan(transition: str) -> RenderPlan:
    people = [{"src": "demo/archive.jpg", "name": "A. Archive", "role": "CEO"},
              {"src": "demo/harbor.jpg", "name": "B. Harbor", "role": "CFO"},
              {"src": "demo/desert.jpg", "name": "C. Desert", "role": "COO"},
              {"src": "demo/skyline.jpg", "name": "D. Skyline", "role": "CTO"}]
    beats = [RenderBeat(id="hero", start_frame=0, duration_frames=40, kind="graphic",
                        graphic={"component": "hero_number", "props": {"text": "The people", "pill": "Act two"}}),
             RenderBeat(id="roster", start_frame=40, duration_frames=60, kind="graphic", transition_in=transition,
                        graphic={"component": "portrait_roster", "props": {"people": people}}),
             RenderBeat(id="frame", start_frame=100, duration_frames=40, kind="graphic",
                        graphic={"component": "portrait_frame", "props": {
                            "src": "demo/archive.jpg", "name": "A. Archive", "role": "CEO",
                            "pills": [{"text": "far right", "tone": "accent"}], "position": "left"}}),
             RenderBeat(id="end", start_frame=140, duration_frames=40, kind="graphic", transition_in="iris",
                        graphic={"component": "title_card", "props": {"title": "Next"}})]
    return RenderPlan(schema_version="1.2", video_id="arrival", fps=30, duration_frames=180, palette=BIBLE.palette,
                      typography=BIBLE.typography, beats=beats, texture=RenderTexture(), brand=BIBLE.brand,
                      stage=render_stage(StageStyle(), [(0.0, "Test")]), motion=RenderMotion())


@pytest.mark.render
@pytest.mark.skipif(not shutil.which("node") or not Path(BROWSER).exists() or not (ROOT / "renderer/node_modules").exists(),
                    reason="needs node, the renderer's node_modules and headless chromium")
def test_whip_arrival_is_composed_and_iris_follows_the_accent(tmp_path):
    p = tmp_path / "plan.json"
    p.write_text(_plan("whip").model_dump_json())
    # the whip lasts 10 frames: at its end (frame 50) every roster portrait must already be in
    subprocess.run(["node", "stills.mjs", str(p), str(tmp_path), "--frames", "50,146"], cwd=ROOT / "renderer",
                   check=True, capture_output=True)
    roster = np.asarray(Image.open(tmp_path / "frame-00050.png").convert("L").resize((480, 270))).astype(float)
    # the 4th portrait (staggered last, 20 frames in without the fix) sits in the right quarter of the row
    right = roster[80:200, 330:460]
    assert right.std() > 25, f"4th portrait not composed at arrival (std {right.std():.1f})"
    # iris at frame 146 (6 frames in): the accent disc sits around the accent pill, not the frame centre
    iris = np.asarray(Image.open(tmp_path / "frame-00146.png").convert("RGB").resize((480, 270))).astype(int)
    accentish = (iris[..., 0] > 140) & (iris[..., 0] - iris[..., 2] > 60)
    ys, xs = np.nonzero(accentish)
    assert len(xs) > 50
    assert xs.mean() < 240, f"iris centred at x={xs.mean():.0f}, expected left of centre (the pill)"
