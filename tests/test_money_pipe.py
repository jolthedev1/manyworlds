"""v2.7 Money Pipe: one evolving diagram on the Stage. Schema guards, the renderer's state table (each state adds to
the last), and a render: a scene chained by `from_state` opens exactly as the previous one closed, then changes."""
import os
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from pydantic import ValidationError

from studio.motion import slot_ok
from studio.schemas.channel import ChannelBible
from studio.schemas.graphics import PIPE_ELEMENTS, PIPE_LABELS, validate_props
from studio.schemas.render_plan import RenderBeat, RenderMotion, RenderPlan, RenderSync, RenderTexture
from studio.schemas.shotlist import infer_provenance
from studio.schemas.stage import StageStyle
from studio.stage import render_stage

ROOT = Path(__file__).resolve().parent.parent
SRC = (ROOT / "renderer/src/kit/stage/MoneyPipe.tsx").read_text()
BIBLE = ChannelBible.model_validate_json((ROOT / "fixtures/channel_business.json").read_text())
BROWSER = os.environ.get("REMOTION_BROWSER",
                         "/opt/pw-browsers/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell")


def test_schema_accepts_every_state_and_guards_its_parts():
    for k in range(1, 10):
        validate_props("money_pipe", {"state": f"S{k}", **({"from_state": f"S{k - 1}"} if k > 1 else {})})
    ok = validate_props("money_pipe", {"state": "S7", "from_state": "S6", "copies": ["United", "Delta", "American"],
                                       "copy_notes": ["", "redemptions -78%", ""], "counter": 26})
    assert ok["counter"] == 26 and "focus" not in ok  # no focus -> the state's own resting camera
    with pytest.raises(ValidationError):
        validate_props("money_pipe", {"state": "S10"})
    with pytest.raises(ValidationError):
        validate_props("money_pipe", {"state": "S4", "light": ["valve", "spaceship"]})
    with pytest.raises(ValidationError):
        validate_props("money_pipe", {"state": "S4", "labels": {"colour": "red"}})
    with pytest.raises(ValidationError):
        validate_props("money_pipe", {"state": "S4", "labels": {"program": "x" * 29}})
    with pytest.raises(ValidationError):
        validate_props("money_pipe", {"state": "S5", "counter": 26})  # the counter belongs to S7
    with pytest.raises(ValidationError):
        validate_props("money_pipe", {"state": "S7", "copies": ["United", "Delta"]})
    assert infer_provenance("money_pipe", ok) is None  # a diagram of how it works, not a data chart


def test_hide_and_reveal_split_one_state_change_across_two_scenes():
    """hide holds a part at its from_state value (the next scene plays it); reveal plays a part from its base value
    in a scene that does not change state. Both name parts the renderer knows."""
    from typing import get_args
    from studio.schemas.graphics import PipePart
    ok = validate_props("money_pipe", {"state": "S4", "from_state": "S3", "hide": ["ownership"]})
    assert ok["hide"] == ["ownership"]
    ok = validate_props("money_pipe", {"state": "S4", "from_state": "S4", "reveal": ["ownership"]})
    assert ok["reveal"] == ["ownership"]
    with pytest.raises(ValidationError):
        validate_props("money_pipe", {"state": "S4", "hide": ["wings"]})
    keys = dict(re.findall(r"(\w+): '(\w+)'", re.search(r"const PART_KEY[^{]*\{([^}]+)\}", SRC).group(1)))
    assert set(keys) == set(get_args(PipePart))
    assert "for (const part of props.hide" in SRC and "for (const part of props.reveal" in SRC


def test_renderer_mirrors_the_schema():
    for k in PIPE_LABELS:
        assert f"'{k}':" in SRC or f" {k}:" in SRC, f"label {k} has no renderer default"
    states = re.search(r"PIPE_STATES: PipeStateName\[\] = \[([^\]]+)\]", SRC).group(1)
    assert [s.strip(" '") for s in states.split(",")] == [f"S{k}" for k in range(1, 10)]
    for el in PIPE_ELEMENTS:
        base = el.split(":")[0]
        assert base in SRC, el
    # one accent: every token is drawn in cream unless it is the subject
    assert "c.accent === " in SRC and "data-accent=" in SRC
    assert slot_ok("money_pipe", {}, "card") and slot_ok("money_pipe", {}, "dial")


def test_each_state_adds_to_the_last():
    """The table in shapeOf: what is present (box, valve, locks, dial, gauge) is switched on in order and never
    removed, except what the story removes (the ledger leaves at S8, the pandemic ends, the copies are S7 only)."""
    body = SRC[SRC.index("export const shapeOf"):SRC.index("/** Where each change sits")]
    for part, k in (("box: k >= 3", 3), ("valve: k >= 4", 4), ("door: k >= 5", 5), ("dial: k >= 6", 6),
                    ("grey: k >= 8", 8), ("gauge: k >= 9", 9), ("ledgerGone: k >= 8", 8)):
        assert part in body, part


def _plan() -> RenderPlan:
    a = validate_props("money_pipe", {"state": "S3", "from_state": "S2"})
    b = validate_props("money_pipe", {"state": "S4", "from_state": "S3", "accent": "box"})
    beats = [RenderBeat(id="a", start_frame=0, duration_frames=60, kind="graphic", graphic={"component": "money_pipe", "props": a}),
             RenderBeat(id="b", start_frame=60, duration_frames=90, kind="graphic", graphic={"component": "money_pipe", "props": b},
                        sync=[RenderSync(frame=30, event="land")])]
    return RenderPlan(schema_version="1.2", video_id="pipe", fps=30, duration_frames=150, palette=BIBLE.palette,
                      typography=BIBLE.typography, beats=beats, texture=RenderTexture(), brand=BIBLE.brand,
                      stage=render_stage(StageStyle(), [(0.0, "Test")]), motion=RenderMotion())


@pytest.mark.render
@pytest.mark.skipif(not shutil.which("node") or not Path(BROWSER).exists() or not (ROOT / "renderer/node_modules").exists(),
                    reason="needs node, the renderer's node_modules and headless chromium")
def test_chained_scenes_meet_at_the_cut_then_change_on_the_land(tmp_path):
    p = tmp_path / "plan.json"
    p.write_text(_plan().model_dump_json())
    subprocess.run(["node", "stills.mjs", str(p), str(tmp_path), "--frames", "59,60,88,149"], cwd=ROOT / "renderer",
                   check=True, capture_output=True)

    def ink(f):  # the drawing: bright strokes, the set's texture left out
        im = np.asarray(Image.open(tmp_path / f"frame-{f:05d}.png").convert("RGB").resize((960, 540))).astype(int)
        m = im.max(2) > 150
        m = np.asarray(Image.fromarray(m.astype(np.uint8) * 255).resize((240, 135), Image.BOX)) > 40  # dots flow: compare shapes
        m[:15] = False  # chapter tag
        m[125:, 200:] = False  # channel bug
        return m

    a, b, pre, post = ink(59), ink(60), ink(88), ink(149)
    iou = (a & b).sum() / max(1, (a | b).sum())
    assert iou > 0.8, f"the chained scene does not open where the last one closed (IoU {iou:.2f})"
    noise = (a ^ b).sum() / max(1, a.sum())
    assert noise < 0.05, f"the drawing jumps at the cut ({noise:.2f})"
    # S4 adds the DAILY valve and its sweep down the left of the reservoir: that region fills after the land
    reg = (slice(55, 92), slice(78, 100))  # 1080p: x 625-800, y 440-735
    assert post[reg].sum() > 3 * max(1, pre[reg].sum()), "the S4 change did not play after the land sync"
    im = np.asarray(Image.open(tmp_path / "frame-00149.png").convert("RGB")).astype(int)
    accent = (im[..., 0] > 150) & (im[..., 0] - im[..., 2] > 70)
    accent[:120] = False
    ys, xs = np.nonzero(accent)
    assert len(xs) > 200 and abs(ys.mean() - 700) < 120, "the box (under the reservoir) should carry the accent"
