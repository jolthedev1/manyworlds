"""v2.8 Evolving diagrams: one declarative spec per episode, one renderer. The schema and its validator, the state table
(states are diffs; each adds to the last), the scene props and chaining helper, the LLM drafter's validation, the
renderer mirroring the schema, and a render: chained scenes meet frame-exact, and the beam tips by itself when the
weights on its pans change."""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from pydantic import ValidationError

from studio.diagrams import Chain, demo_plan, draft_spec, state_seconds, validate_draft
from studio.schemas.diagram import NUM_KEYS, TEXT_KEYS, DiagramSpec, check_spec, resolve
from studio.schemas.graphics import validate_props

ROOT = Path(__file__).resolve().parent.parent
SRC = (ROOT / "renderer/src/kit/stage/SpineDiagram.tsx").read_text()
FOREVER = json.loads((ROOT / "examples/ep02_aairpass/forever_scale.diagram.json").read_text())
PIPE = json.loads((ROOT / "examples/ep01_airline_bank/money_pipe_subset.diagram.json").read_text())
BROWSER = os.environ.get("REMOTION_BROWSER",
                         "/opt/pw-browsers/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell")


def mini(**over) -> dict:
    spec = {"id": "mini", "foci": {"pan": [600, 600, 1.5]},
            "elements": [{"id": "scale", "kind": "beam", "x": 960, "y": 330},
                         {"id": "cash", "kind": "token", "glyph": "brick", "on": "scale:left", "weight": 1, "drop": True},
                         {"id": "owed", "kind": "token", "glyph": "seat", "on": "scale:right", "weight": 1, "enter": "S2"},
                         {"id": "tag", "kind": "token", "glyph": "tag", "on": "cash", "dy": 60, "text": "$1", "change": "flip", "enter": "S2"}],
            "states": [{"name": "S1", "accent": "cash"},
                       {"name": "S2", "accent": "owed", "set": {"tag": {"text": "$2 | $3"}}},
                       {"name": "S3", "accent": "scale", "focus": "pan", "set": {"scale": {"cut_right": 1}, "*": {"grey": 1}}}]}
    spec.update(over)
    return spec


def test_both_example_spines_are_specs_only_and_validate():
    for raw in (FOREVER, PIPE):
        spec = DiagramSpec.model_validate(raw)
        assert check_spec(spec) == [], check_spec(spec)
    f = DiagramSpec.model_validate(FOREVER)
    assert f.state_names() == [f"S{k}" for k in range(1, 10)]  # beats.md S1-S9
    kinds = {e.kind for e in f.elements}
    assert {"beam", "token", "flow", "arrow", "counter", "label", "gauge", "stamp", "group"} <= kinds
    assert {e.kind for e in DiagramSpec.model_validate(PIPE).elements} >= {"flow", "token", "container", "stamp"}


@pytest.mark.parametrize("bad, why", [
    ({"elements": [{"id": "a", "kind": "token", "glyph": "seat"}, {"id": "a", "kind": "label", "text": "x"}]}, "duplicate"),
    ({"elements": [{"id": "a", "kind": "token", "glyph": "seat", "on": "nothing:left"}]}, "names nothing"),
    ({"elements": [{"id": "a", "kind": "token"}]}, "glyph"),
    ({"elements": [{"id": "f", "kind": "flow", "from": [0, 0]}]}, "from and to"),
    ({"elements": [{"id": "a", "kind": "label", "text": "x", "enter": "S9"}]}, "does not exist"),
    ({"elements": [{"id": "a", "kind": "label", "text": "x", "enter": "S2", "exit": "S1"}]}, "exit before enter"),
    ({"elements": [{"id": "a", "kind": "label", "text": "x", "on": "b"}, {"id": "b", "kind": "label", "text": "y", "on": "a"}]}, "loops"),
    ({"states": [{"name": "S1", "set": {"ghost": {"show": 1}}}]}, "unknown element"),
    ({"states": [{"name": "S1", "set": {"cash": {"colour": 1}}}]}, "unknown keys"),
    ({"states": [{"name": "S1", "set": {"cash": {"weight": "heavy"}}}]}, "a number"),
    ({"states": [{"name": "S1", "focus": "moon"}]}, "foci"),
    ({"states": [{"name": "S2"}, {"name": "S1"}]}, "in order"),
])
def test_validator_rejects_what_the_renderer_cannot_draw(bad, why):
    spec = mini()
    if "elements" in bad and "states" not in bad:
        spec = mini(elements=bad["elements"], states=[{"name": "S1"}, {"name": "S2"}])
    elif "states" in bad:
        spec = mini(states=bad["states"])
    with pytest.raises(ValidationError, match=why):
        DiagramSpec.model_validate(spec)


def test_soft_advice_flags_what_a_phone_loses():
    spec = DiagramSpec.model_validate(mini(elements=mini()["elements"] + [{"id": "tiny", "kind": "label", "text": "x", "font_size": 14}]))
    notes = check_spec(spec)
    assert any("tiny" in n and "phone" in n for n in notes)
    assert not any("S1: no accent" in n for n in notes)


def test_states_are_diffs_and_each_adds_to_the_last():
    spec = DiagramSpec.model_validate(mini())
    s1, s2, s3 = (resolve(spec, s) for s in ("S1", "S2", "S3"))
    assert s1["owed"]["show"] == 0 and s2["owed"]["show"] == 1 and s3["owed"]["show"] == 1
    assert s2["tag"]["text"] == "$3"  # a stepped text settles on its last step
    assert s3["scale"]["cut_right"] == 1 and s3["cash"]["grey"] == 1
    assert s2["cash"]["grey"] == 0
    f = DiagramSpec.model_validate(FOREVER)
    s8, s9 = resolve(f, "S8"), resolve(f, "S9")
    assert s8["scale"]["grey"] == 1 and s9["tbeam"]["grey"] == 0  # '*' touches only what is on stage (the twin enters in S9)
    assert s9["tbeam"]["show"] == 1 and s8["tbeam"]["show"] == 0  # a group narrows its members' window
    assert s8["latch"]["strength"] == 1 and resolve(f, "S1")["latch"]["strength"] < 0.3  # drawn faint from S1: the reveal


def test_scene_props_and_chaining():
    chain = Chain(mini())
    a = chain.scene("S1")
    b = chain.scene("S2", focus="pan")
    c = chain.scene("S3")
    assert "from_state" not in a and b["from_state"] == "S1" and c["from_state"] == "S2" and c["from_focus"] == "pan"
    with pytest.raises(ValidationError):
        validate_props("spine_diagram", {"spec": mini(), "state": "S7"})
    with pytest.raises(ValidationError):
        validate_props("spine_diagram", {"spec": mini(), "state": "S2", "hide": ["wings"]})
    with pytest.raises(ValidationError):
        validate_props("spine_diagram", {"spec": mini(), "state": "S2", "focus": "moon"})
    plan, marks = demo_plan(DiagramSpec.model_validate(FOREVER))
    assert [m[0] for m in marks] == [f"S{k}" for k in range(1, 10)] and plan.beats[1].sync[0].event == "land"
    assert state_seconds(DiagramSpec.model_validate(FOREVER), "S8", False) > 7  # the timed S8 sequence


def test_draft_is_validated_and_never_trusted():
    good, notes = validate_draft(mini())
    assert good is not None
    bad, errs = validate_draft({"id": "x", "elements": [{"id": "a", "kind": "token"}], "states": [{"name": "S1"}]})
    assert bad is None and errs

    class Fake:
        def __init__(self, raw):
            self.raw = raw
            self.body = None

        def _send(self, body):
            self.body = body
            return {"choices": [{"message": {"content": json.dumps(self.raw)}}], "usage": {"cost": 0.01}}

    llm = Fake(mini())
    spec, problems, meta = draft_spec("## The spine\nS1 ...", llm=llm)
    assert spec is not None and meta["usd"] == 0.01 and llm.body["response_format"] == {"type": "json_object"}
    spec, problems, _ = draft_spec("x", llm=Fake({"id": "x", "elements": [], "states": []}))
    assert spec is None and problems


def test_renderer_mirrors_the_schema():
    ts = lambda name: re.findall(r"'(\w+)'", re.search(rf"export const {name} = \[([^\]]+)\]", SRC).group(1))
    assert ts("NUM_KEYS") == list(NUM_KEYS) and ts("TEXT_KEYS") == list(TEXT_KEYS)
    from typing import get_args
    from studio.schemas.diagram import Glyph, Kind
    for g in get_args(Glyph):
        assert f"case '{g}':" in SRC, g
    for k in get_args(Kind):
        assert f"'{k}'" in SRC, k
    assert "spine_diagram: SpineDiagram" in (ROOT / "renderer/src/kit/index.tsx").read_text()
    assert "'spine_diagram'" in (ROOT / "renderer/scripts/common.mjs").read_text()
    # one accent; physics from the weights; flows on absolute time
    assert "c.accent === id" in SRC and "tiltFor(l, r" in SRC and "(t0 + frame) / fps" in SRC


def _plan():
    from studio.schemas.channel import ChannelBible
    from studio.schemas.render_plan import RenderBeat, RenderMotion, RenderPlan, RenderSync, RenderTexture
    from studio.schemas.stage import StageStyle
    from studio.stage import render_stage
    bible = ChannelBible.model_validate_json((ROOT / "fixtures/channel_business.json").read_text())
    chain = Chain(FOREVER)
    chain.last = {"state": "S5", "focus": None}
    a = {**chain.scene("S5")}
    a.pop("from_state")
    a["from_state"] = "S5"  # a scene that holds S5
    b = chain.scene("S6")
    beats = [RenderBeat(id="a", start_frame=0, duration_frames=60, kind="graphic", graphic={"component": "spine_diagram", "props": a}),
             RenderBeat(id="b", start_frame=60, duration_frames=210, kind="graphic", graphic={"component": "spine_diagram", "props": b},
                        sync=[RenderSync(frame=20, event="land")])]
    return RenderPlan(schema_version="1.2", video_id="spine", fps=30, duration_frames=270, palette=bible.palette,
                      typography=bible.typography, beats=beats, texture=RenderTexture(), brand=bible.brand,
                      stage=render_stage(StageStyle(), [(0.0, "Test")]), motion=RenderMotion())


@pytest.mark.skipif(not shutil.which("node") or not Path(BROWSER).exists() or not (ROOT / "renderer/node_modules").exists(),
                    reason="needs node, the renderer's node_modules and headless chromium")
def test_chained_scenes_meet_at_the_cut_and_the_beam_tips_by_weight(tmp_path):
    p = tmp_path / "plan.json"
    p.write_text(_plan().model_dump_json())
    subprocess.run(["node", "stills.mjs", str(p), str(tmp_path), "--frames", "59,60,79,269"], cwd=ROOT / "renderer",
                   check=True, capture_output=True)

    def ink(f):
        im = np.asarray(Image.open(tmp_path / f"frame-{f:05d}.png").convert("RGB").resize((960, 540))).astype(int)
        m = im.max(2) > 150
        m = np.asarray(Image.fromarray(m.astype(np.uint8) * 255).resize((240, 135), Image.BOX)) > 40
        m[:15] = False
        m[125:, 200:] = False
        m[:, 150:] = False  # the seat stream and the coins run on absolute time: compare the scale itself
        return m

    a, b = ink(59), ink(60)
    iou = (a & b).sum() / max(1, (a | b).sum())
    assert iou > 0.85, f"the chained scene does not open where the last one closed (IoU {iou:.2f})"

    def beam_left_tip_y(f):  # the beam's left tip: the topmost bright pixels left of the pivot
        im = np.asarray(Image.open(tmp_path / f"frame-{f:05d}.png").convert("RGB")).astype(int)
        col = im[150:450, 480:560].max(2).max(1)
        return 150 + int(np.argmax(col > 200))

    pre, post = beam_left_tip_y(79), beam_left_tip_y(269)
    # S6 spends the cash: the left pan lightens and the beam tips right by itself (its left tip rises)
    assert post < pre - 40, f"the beam did not tip right after the cash was spent ({pre} -> {post})"
    im = np.asarray(Image.open(tmp_path / "frame-00269.png").convert("RGB")).astype(int)
    accent = (im[..., 0] > 150) & (im[..., 0] - im[..., 2] > 70)
    accent[:120] = False
    ys, xs = np.nonzero(accent)
    assert len(xs) > 200 and abs(xs.mean() - 900) < 260, "the gauge and the new figure carry the accent"
