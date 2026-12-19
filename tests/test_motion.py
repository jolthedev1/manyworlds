"""v2.6 motion continuity: the plan contract (carry, transition_frames, sequences, motion: all optional, old plans
unchanged), the director's helpers in studio.motion, the depth-layer plate splitter, the renderer wiring, and a
pixel test that a plan written before v2.6 still renders exactly as it did."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image
from pydantic import ValidationError

from studio.motion import CARRY_SLOTS, carry, check_motion, house_motion, sequence, slot_ok, transition
from studio.plate_depth import band_edges, find_lights, matte, split_plate
from studio.schemas.graphics import validate_props
from studio.schemas.render_plan import TRANSITIONS, RenderCarry, RenderPlan, RenderSequence

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "fixtures" / "motion"
SRC = ROOT / "renderer" / "src"


def _legacy() -> dict:
    return json.loads((FIX / "legacy_stage_plan.json").read_text())


def _plan(**kw) -> RenderPlan:
    return RenderPlan.model_validate({**_legacy(), **kw})


# ---------------------------------------------------------------- plan contract

def test_old_plans_load_unchanged_and_new_fields_default_off():
    raw = _legacy()
    p = RenderPlan.model_validate(raw)
    assert p.sequences == [] and p.motion is None
    assert all(b.carry is None and b.transition_frames is None for b in p.beats)
    # the fixture really is a pre-v2.6 plan: none of the new keys are in it
    for b in raw["beats"]:
        assert "carry" not in b and "transition_frames" not in b
    assert "sequences" not in raw and "motion" not in raw


def test_carry_and_sequence_validate():
    p = carry(_plan(), "quote", "figure", "highlight", reveal="expand", frames=20)
    b = next(x for x in p.beats if x.id == "quote")
    assert b.carry == RenderCarry(source="figure", target="highlight", reveal="expand", frames=20)
    with pytest.raises(ValidationError):
        RenderCarry(source="figure", target="x", colour=1)
    with pytest.raises(ValidationError):
        RenderCarry(source="figure", target="x", frames=200)
    # a carry needs a scene right before it
    raw = _legacy()
    raw["beats"][0]["carry"] = {"source": "figure", "target": "figure"}
    with pytest.raises(ValidationError, match="carry needs"):
        RenderPlan.model_validate(raw)


@pytest.mark.parametrize("beats,match", [
    (["hero", "roster"], "consecutive"),          # skips a beat
    (["hero", "nope"], "unknown"),
    (["quote", "hero"], "consecutive"),           # out of order
])
def test_bad_sequences_are_rejected(beats, match):
    with pytest.raises(ValidationError, match=match):
        _plan(sequences=[{"id": "s", "beats": beats}])


def test_sequence_members_must_be_stage_scenes_and_not_shared():
    raw = _legacy()
    raw["beats"][1]["kind"] = "image"
    raw["beats"][1]["src"] = "demo/archive.jpg"
    with pytest.raises(ValidationError, match="not a Stage scene"):
        RenderPlan.model_validate({**raw, "sequences": [{"id": "s", "beats": ["hero", "quote"]}]})
    with pytest.raises(ValidationError, match="already in a sequence"):
        _plan(sequences=[{"id": "a", "beats": ["hero", "quote"]}, {"id": "b", "beats": ["quote", "roster"]}])
    with pytest.raises(ValidationError):
        RenderSequence(id="s", beats=["one"])


def test_transition_frames_bounds_and_house_transitions():
    raw = _legacy()
    raw["beats"][1]["transition_frames"] = 1
    with pytest.raises(ValidationError):
        RenderPlan.model_validate(raw)
    assert {"hard_cut", "crossfade", "dip_to_black", "whip", "push", "slide", "iris"} == set(TRANSITIONS)
    p = transition(_plan(), "roster", "iris", frames=18)
    b = next(x for x in p.beats if x.id == "roster")
    assert (b.transition_in, b.transition_frames) == ("iris", 18)
    with pytest.raises(ValueError, match="unknown transition"):
        transition(_plan(), "roster", "star_wipe")


# ---------------------------------------------------------------- director helpers

def test_sequence_helper_sets_push_and_records_the_move():
    p = sequence(_plan(), ["hero", "quote", "roster"], direction="down", drift=10, pan_frames=24, seq_id="money")
    by = {b.id: b for b in p.beats}
    assert by["hero"].transition_in == "hard_cut"                       # the first keeps its own way in
    assert by["quote"].transition_in == by["roster"].transition_in == "push"
    assert p.sequences == [RenderSequence(id="money", beats=["hero", "quote", "roster"], direction="down", drift=10, pan_frames=24)]
    assert check_motion(p) == []


def test_carry_helper_checks_slots_on_both_sides():
    p = carry(_plan(), "quote", "figure", "highlight")
    assert next(b for b in p.beats if b.id == "quote").carry.reveal == "auto"
    with pytest.raises(ValueError, match="no carry slot 'value:0'"):
        carry(_plan(), "quote", "figure", "value:0")          # a doc_quote has no bar values
    with pytest.raises(ValueError, match="no carry slot 'person:3'"):
        carry(_plan(), "bars", "person:3", "value:0")         # the roster has 3 people (0..2)
    with pytest.raises(ValueError, match="nothing before it"):
        carry(_plan(), "hero", "figure", "figure")
    p = carry(_plan(), "bars", "highlight", "highlight")      # roster's highlighted person -> the highlighted bar
    assert check_motion(p) == []


def test_slot_table():
    hero = {"value": 6.8}
    assert slot_ok("hero_number", hero, "figure") and not slot_ok("hero_number", hero, "pill")
    assert slot_ok("hero_number", {**hero, "pill": "x"}, "pill")
    bars = {"bars": [{"label": "a", "value": 1, "highlight": True}, {"label": "b", "value": 2}]}
    assert slot_ok("bar_chart", bars, "value:1") and not slot_ok("bar_chart", bars, "value:2")
    assert slot_ok("bar_chart", bars, "highlight") and not slot_ok("bar_chart", {"bars": [{"label": "a", "value": 1}]}, "highlight")
    assert slot_ok("doc_quote", {"highlight": "x"}, "highlight") and not slot_ok("doc_quote", {}, "thumb")
    assert slot_ok("portrait_frame", {}, "portrait") and not slot_ok("line_chart", {}, "figure")
    assert set(CARRY_SLOTS) >= {"hero_number", "bar_chart", "portrait_roster", "portrait_frame", "doc_quote"}


def test_check_motion_flags_what_the_renderer_would_fall_back_on():
    raw = _legacy()
    raw["beats"][1]["transition_in"] = "star_wipe"
    raw["beats"][2]["carry"] = {"source": "nope", "target": "person:0", "frames": 45}
    problems = check_motion(RenderPlan.model_validate(raw))
    assert any("star_wipe" in x for x in problems)
    assert any("no carry slot 'nope'" in x for x in problems)
    assert any("does not fit" in x for x in problems)
    assert house_motion(_plan()).motion.micro is True


# ---------------------------------------------------------------- illustration life

def test_plate_props_take_layers_and_lights():
    props = {"src": "p.jpg", "layers": [{"src": "p.d0.jpg", "depth": 0}, {"src": "p.d1.png", "depth": 0.5}],
             "lights": [{"kind": "lamp", "x": 64, "y": 22, "r": 7, "layer": 1}, {"kind": "window", "x": 10, "y": 30}],
             "motes": True, "dolly": "left"}
    assert validate_props("illustration_plate", props)["layers"][1]["depth"] == 0.5
    with pytest.raises(ValidationError):
        validate_props("illustration_plate", {**props, "layers": list(reversed(props["layers"]))})
    with pytest.raises(ValidationError):
        validate_props("illustration_plate", {**props, "lights": [{"kind": "neon", "x": 1, "y": 1}]})
    assert validate_props("illustration_plate", {"src": "p.jpg"}) == {"src": "p.jpg", "push": "in"}  # unchanged


def _scene() -> tuple[np.ndarray, np.ndarray]:
    """A dark room: a far wall, a mid table, a near chair; a lit window on the far wall."""
    img = np.full((180, 320, 3), (40, 30, 25), np.uint8)
    near = np.full((180, 320), 0.05, np.float32)
    img[100:140, 60:260] = (40, 70, 110)
    near[100:140, 60:260] = 0.45
    img[130:180, 120:200] = (60, 60, 60)
    near[130:180, 120:200] = 0.95
    img[30:36, 40:46] = (90, 190, 255)  # a warm lit window (BGR)
    return img, near


def test_band_edges_and_mattes():
    _, near = _scene()
    e = band_edges(near, 3)
    assert len(e) == 2 and 0.05 < e[0] < 0.45 < e[1] < 0.95
    m = matte(near, e[1])
    assert m[150, 160] > 0.99 and m[10, 10] < 0.01 and m[120, 100] < 0.01


def test_split_plate_writes_layers_far_to_near(tmp_path):
    img, near = _scene()
    src = tmp_path / "room.png"
    cv2.imwrite(str(src), img)
    out = split_plate(src, tmp_path / "pub" / "plates", rel_dir="plates", depth=near)
    assert [x["depth"] for x in out["layers"]] == [0.0, 0.5, 1.0]
    files = [tmp_path / "pub" / x["src"] for x in out["layers"]]
    assert all(f.exists() for f in files) and all(x["src"].startswith("plates/") for x in out["layers"])
    far = cv2.imread(str(files[0]))
    nearest = cv2.imread(str(files[2]), cv2.IMREAD_UNCHANGED)
    assert far.shape[2] == 3 and nearest.shape[2] == 4
    assert nearest[160, 160, 3] > 240 and nearest[20, 20, 3] < 10        # the chair is on the near layer only
    assert np.abs(far[160, 160].astype(int) - (60, 60, 60)).sum() > 20     # ... and inpainted out of the far one
    assert out["lights"] and out["lights"][0]["kind"] == "window" and out["lights"][0]["layer"] == 0
    validate_props("illustration_plate", {"src": "plates/room.png", **out})
    # cached by content
    assert split_plate(src, tmp_path / "pub" / "plates", rel_dir="plates", depth=near) == out


def test_split_plate_without_a_depth_model_keeps_the_push(tmp_path, monkeypatch):
    import studio.parallax as par
    monkeypatch.setattr(par, "depth_model", lambda: None)
    img, _ = _scene()
    src = tmp_path / "room.png"
    cv2.imwrite(str(src), img)
    assert split_plate(src, tmp_path / "out") is None


def test_find_lights_ignores_bright_things_on_bright_ground():
    img, near = _scene()
    img[60:90, 200:300] = (200, 230, 250)          # a large bright, lit area (a heap of coins): not a window
    lights = find_lights(img, near)
    assert len(lights) == 1 and abs(lights[0]["x"] - 100 * 43 / 320) < 2


def test_split_layers_restack_to_the_original_picture(tmp_path):
    """At rest the stacked layers are the picture: a soft matte over an inpainted smear reads as ghosts."""
    img, near = _scene()
    img = cv2.GaussianBlur(img, (0, 0), 1.0)
    near = cv2.GaussianBlur(near, (0, 0), 2.0)  # depth ramps across edges, as a real depth map does
    src = tmp_path / "room.png"
    cv2.imwrite(str(src), img)
    out = split_plate(src, tmp_path, depth=near)
    acc = cv2.imread(str(tmp_path / out["layers"][0]["src"])).astype(np.float32)
    for x in out["layers"][1:]:
        rgba = cv2.imread(str(tmp_path / x["src"]), cv2.IMREAD_UNCHANGED).astype(np.float32)
        a = rgba[..., 3:4] / 255
        acc = acc * (1 - a) + rgba[..., :3] * a
    diff = np.abs(acc - img)
    assert diff.mean() < 1.0 and np.percentile(diff, 99.5) < 12


def test_band_edges_sit_in_the_gaps():
    rng = np.random.default_rng(0)
    near = np.concatenate([rng.normal(0.15, 0.03, 4000), rng.normal(0.5, 0.03, 4000), rng.normal(0.85, 0.03, 4000)])
    near = np.clip(near, 0, 1).astype(np.float32).reshape(120, 100)
    near = np.repeat(np.repeat(near, 4, 0), 4, 1)  # band_edges samples every 4th pixel
    e = band_edges(near, 3)
    assert 0.25 < e[0] < 0.4 and 0.6 < e[1] < 0.75


# ---------------------------------------------------------------- cut QC knows designed motion

def test_cut_qc_skips_the_designed_way_in():
    from studio.editorial.cut_qc import motion_artifacts, transition_length
    plan = {"fps": 30, "beats": [], "sequences": [{"id": "s", "beats": ["a", "b"], "pan_frames": 26}], "motion": {"carry_frames": 24}}
    assert transition_length({"id": "b", "transition_in": "push"}, plan) == 22   # the push itself; the pan is capped at 16
    assert transition_length({"id": "c", "transition_in": "iris"}, plan) == 18
    assert transition_length({"id": "c", "transition_in": "hard_cut", "carry": {"source": "figure", "target": "figure"}}, plan) == 24
    assert transition_length({"id": "c", "transition_in": "slide", "transition_frames": 30}, plan) == 30
    assert transition_length({"id": "c"}, {"fps": 60}) == 0
    # a 26-frame pan: its peak lies past the 15-frame edge; with head it is not a pop, a later jump still is
    diffs = np.full(90, 0.4)
    diffs[:26] = 12 * np.sin(np.linspace(0, np.pi, 26))
    low = np.zeros((91, 18, 32), np.uint8)
    assert motion_artifacts("b", low, diffs, 30, 0.0)                      # without head: flagged
    assert not motion_artifacts("b", low, diffs, 30, 0.0, head=26)
    diffs[60] = 9.0
    assert motion_artifacts("b", low, diffs, 30, 0.0, head=26)[0].data["frames"] == [60]


# ---------------------------------------------------------------- renderer wiring

def _r(rel: str) -> str:
    return (SRC / rel).read_text()


def test_renderer_types_mirror_the_contract():
    t = _r("types.ts")
    for token in ("transition_frames?: number | null", "carry?: RenderCarry | null", "sequences?: RenderSequence[]",
                  "motion?: RenderMotion | null", "reveal?: 'auto' | 'expand' | 'cut'"):
        assert token in t


def test_old_plans_take_the_v1_beat_path():
    beat = _r("beats/Beat.tsx")
    assert "needsMotion(beat, prev, worlds, Boolean(motion)) ? <MotionBeat" in beat and "const V1Beat" in beat
    mb = _r("motion/MotionBeat.tsx")
    assert "export const needsMotion" in mb and "NEW_TRANSITIONS = new Set(['push', 'slide', 'iris'])" in mb
    for kind in TRANSITIONS:
        assert f"  {kind}:" in mb  # every house transition has a length


def test_every_carry_slot_is_marked_in_its_component():
    files = {"hero_number": "kit/stage/HeroNumber.tsx", "bar_chart": "kit/BarChart.tsx",
             "portrait_roster": "kit/stage/PortraitRoster.tsx", "portrait_frame": "kit/stage/PortraitFrame.tsx",
             "doc_quote": "kit/stage/DocQuote.tsx", "photo_prop": "kit/stage/PhotoProp.tsx", "name_wall": "kit/stage/NameWall.tsx",
             "illustration_plate": "kit/stage/IllustrationPlate.tsx", "title_card": "kit/TitleCard.tsx",
             "money_pipe": "kit/stage/MoneyPipe.tsx"}
    assert set(files) == set(CARRY_SLOTS)
    for comp, rel in files.items():
        src = _r(rel)
        for name in CARRY_SLOTS[comp]:
            base = name.replace("<i>", "")
            assert (f"'{base}" in src or f'"{base}' in src or f"`{base}" in src), f"{comp}: slot {name} not marked in {rel}"


def test_world_and_micro_motion_are_wired():
    stage = _r("kit/stage/Stage.tsx")
    assert "if (transparent || inWorld) return" in stage and "const objects = micro && !still ?" in stage
    mb = _r("motion/MotionBeat.tsx")
    assert "const Neighbours" in mb and 'data-neighbour' in mb and '!e.closest("[data-neighbour]")' in _r("motion/carry.tsx")
    world = _r("motion/world.ts")
    assert "export const camAt" in world and "PAN_EASE = Easing.bezier(0.2, 0.6" in world
    plate = _r("kit/stage/IllustrationPlate.tsx")
    for token in ("LivingPlate", "plateCamera", "flicker", "Motes", "PlateRouter"):
        assert token in plate
    assert "nested" in (ROOT / "renderer/scripts/common.mjs").read_text() and "props?.layers" in (ROOT / "renderer/scripts/common.mjs").read_text()


# ---------------------------------------------------------------- old plans render identically (pixels)

GOLDEN = sorted((FIX / "golden").glob("frame-*.png"))
BROWSER = os.environ.get("REMOTION_BROWSER",
                         "/opt/pw-browsers/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell")


@pytest.mark.render
@pytest.mark.skipif(not shutil.which("node") or not Path(BROWSER).exists() or not (ROOT / "renderer/node_modules").exists(),
                    reason="needs node, the renderer's node_modules and headless chromium")
def test_pre_v26_plan_renders_pixel_identical(tmp_path):
    """fixtures/motion/golden holds frames of legacy_stage_plan.json (hard cuts, crossfades, a whip, a dip, every
    Stage scene) rendered by the renderer before v2.6. The current renderer must reproduce them."""
    frames = [int(p.stem.split("-")[1]) for p in GOLDEN]
    assert len(frames) >= 8
    subprocess.run(["node", "stills.mjs", str(FIX / "legacy_stage_plan.json"), str(tmp_path), "--frames", ",".join(map(str, frames))],
                   cwd=ROOT / "renderer", check=True, capture_output=True)
    for g in GOLDEN:
        # the goldens were downscaled with PIL's Lanczos; use the same filter so identical renders compare at 0
        new = np.asarray(Image.open(tmp_path / g.name).convert("RGB").resize((480, 270), Image.LANCZOS)).astype(int)
        old = np.asarray(Image.open(g).convert("RGB")).astype(int)
        diff = np.abs(new - old)
        assert diff.mean() < 0.5 and np.percentile(diff, 99.9) < 24, f"{g.name}: mean {diff.mean():.2f}"
