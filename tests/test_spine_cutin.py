"""A spotlight on the resting camera reads as a cut-in, not a recolour: the camera pushes toward the lit actor (the
largest push that cuts nothing, diagram_layout.spot_foci), its name grows, the rest dims (SpineDiagram.tsx)."""
from __future__ import annotations

import json
import re
from pathlib import Path

from studio.planner.inputs import actor_closeups
from studio.schemas import diagram_layout as L
from studio.schemas.diagram import DiagramSpec
from studio.schemas.graphics import validate_props

ROOT = Path(__file__).resolve().parents[1]
TSX = (ROOT / "renderer/src/kit/stage/SpineDiagram.tsx").read_text()
FOREVER = json.loads((ROOT / "examples/ep02_aairpass/forever_scale.diagram.json").read_text())


def small(**kw) -> DiagramSpec:
    """Three named parts in the middle of a wide frame: room to push in."""
    return DiagramSpec.model_validate({"id": "s", "fit": False, "elements": [
        {"id": "a", "kind": "token", "glyph": "brick", "x": 700, "y": 520, "label": "ALPHA"},
        {"id": "b", "kind": "token", "glyph": "brick", "x": 1220, "y": 520, "label": "BETA"},
        {"id": "c", "kind": "token", "glyph": "seat", "x": 960, "y": 700, **kw}],
        "states": [{"name": "S1"}]})


def test_a_cut_in_pushes_toward_the_lit_actor_and_cuts_nothing():
    spec = L.compile_spec(small(label="GAMMA"))
    got = L.spot_foci(spec, "S1", [("a",)])
    f = got[L.spot_key(("a",), "S1")]
    assert f[2] >= 1.15 and f[0] < 960  # a real push, toward ALPHA on the left
    placed = L.layout(spec, "S1", spot=("a",))
    assert not L.camera_intruders(placed, f) and L._framed(placed, f)
    f0 = [r + L.SPOT_FROM * (v - r) for r, v in zip([960, 540, 1], f)]
    assert not L.camera_intruders(placed, f0)  # the frame the beat opens on is clean too


def test_a_drawing_as_tall_as_the_frame_grows_the_name_in_place():
    spec = L.compile_spec(DiagramSpec.model_validate(FOREVER))
    st = spec.states[0]
    got = L.spot_foci(spec, st.name, [("card",)])
    assert got == {L.spot_key(("card",), st.name): [round(v, 1) if k < 2 else round(v, 3)
                                                     for k, v in enumerate(L.camera_of(spec, st)[1])]}


def test_a_lit_name_grows_from_its_top():
    spec = L.compile_spec(small(label="GAMMA"))
    plain = next(w for w in L.layout(spec, "S1")["a"].words if w.role == "label")
    big = next(w for w in L.layout(spec, "S1", spot=("a",))["a"].words if w.role == "label")
    assert abs(big.px - plain.px * L.SPOT_NAME_SCALE) < 0.01
    assert abs(big.box[1] - plain.box[1]) < 0.06 * big.px  # same top: it grows down, away from its icon


def test_a_name_with_no_room_to_grow_keeps_its_size_on_the_cut_in():
    spec = L.compile_spec(DiagramSpec.model_validate({"id": "s", "fit": False, "elements": [
        {"id": "a", "kind": "token", "glyph": "brick", "x": 900, "y": 520, "label": "ALPHA"},
        {"id": "n", "kind": "label", "x": 1010, "y": 622, "text": "NOTE"}], "states": [{"name": "S1"}]}))
    got = L.spot_foci(spec, "S1", [("a",)])
    assert list(got) == [L.spot_key(("a",), "S1", grow=False)]


def test_the_planner_spec_carries_the_cut_ins_and_still_validates():
    spec, _, _ = actor_closeups(FOREVER)
    keys = [k for k in spec["foci"] if k.startswith(("spot_", "spotn_"))]
    assert keys and all(re.fullmatch(r"spotn?_[a-z0-9_+]+_s\d+", k) for k in keys)
    assert any("+" in k for k in keys)  # two actors lit together have theirs
    validate_props("spine_diagram", {"spec": spec, "state": "S1", "from_state": "S1", "light": ["card"]})


def test_the_renderer_mirrors_the_cut_in():
    assert f"const SPOT_NAME = {L.SPOT_NAME_SCALE};" in TSX and f"const SPOT_FROM = {L.SPOT_FROM};" in TSX
    assert "const SPOT_DIM = 0.35;" in TSX
    assert "`${grow ? 'spot_' : 'spotn_'}${[...ids].sort().join('+')}_${state.toLowerCase()}`" in TSX
    assert L.spot_key(("b", "a"), "S3") == "spot_a+b_s3"
