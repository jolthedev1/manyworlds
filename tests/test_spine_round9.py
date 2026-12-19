"""Round 9 of the spine sweep (ep02): spotlights that hold the wide view must still make their actor the subject, a
lit part is never cropped, captions say what they name (`of`), and a saved spec the rules have moved past is reported
stale. Each seeded so the check fails on the drawing as it was."""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import pytest

from studio.diagrams import stale_reasons, stale_specs
from studio.schemas import diagram_layout as L
from studio.schemas.diagram import DiagramSpec

ROOT = Path(__file__).resolve().parent.parent
TSX = (ROOT / "renderer/src/kit/stage/SpineDiagram.tsx").read_text()
FOREVER = json.loads((ROOT / "examples/ep02_aairpass/forever_scale.diagram.json").read_text())


def compiled(d=None) -> DiagramSpec:
    return L._compiled(DiagramSpec.model_validate(copy.deepcopy(d or FOREVER)))


def test_a_weak_spot_on_a_wide_hold_grows_its_actor():
    # ep02 u083: the latch spotlight held the wide view (round 8's plate rule) and the lit latch was 132x62px in the
    # top-right corner of an 85% grey frame: nothing said where to look
    spec = compiled()
    rest = L.camera_of(spec, spec.states[7])[1]
    placed = L.layout(spec, "S8", spot=("latch",))
    assert L.spot_weak(placed, ("latch",), rest)  # as it was: a weak spot
    seeded = compiled()
    seeded.foci["spot_latch_s8"] = list(rest)
    assert any(i.kind == "weak_spot" and i.a == "latch" for i in L.layout_issues(seeded))
    (name, f), = L.spot_foci(spec, "S8", [("latch",)]).items()
    g = L.spot_grow(name)
    assert g is not None and 1.3 <= g[0] <= 1.6 and all(abs(a - b) < 0.06 for a, b in zip(f, rest, strict=True))
    assert not L.spot_weak(L.grown_layout(spec, placed, ("latch",), g), ("latch",), f)
    spec.foci[name] = f
    assert not L.weak_spot_issues(spec)
    # calibrated on ep02 and salad: the seats on a pan (89x116px, orange on grey) read; the latch did not
    seat = L.layout(spec, "S3")
    assert not L.spot_weak({"s": dataclass_box(seat, (0, 0, 89, 116))}, ("s",), [960, 540, 1])
    assert L.spot_weak({"s": dataclass_box(seat, (0, 0, 132, 62))}, ("s",), [960, 540, 1])


def dataclass_box(placed, box):
    p = copy.copy(next(iter(placed.values())))
    p.shapes, p.words, p.box = [box], [], box
    return p


def test_the_renderer_grows_the_lit_actor_as_it_lights_and_brings_it_forward():
    assert "x.startsWith('grow=')" in TSX
    assert "const k = 1 + (growS - 1) * litC(growRoot.id)" in TSX
    assert "<g transform={growT(e)}>" in TSX
    assert ".sort((a, b) => Number(!!growT(a)) - Number(!!growT(b)))" in TSX  # drawn last: in front
    g = re.search(r"SPOT_GROW = \(([\d., ]+)\)", (ROOT / "studio/schemas/diagram_layout.py").read_text()).group(1)
    assert max(float(x) for x in g.split(",")) <= 1.6


def test_a_spotlight_that_cannot_read_is_not_offered():
    # the key (40x82px; 59x119 grown) is too small to be the subject even grown: no spotlight focus, and the
    # planner is told (weak_lights / spot_reads)
    spec = compiled()
    assert not L.spot_foci(spec, "S2", [("key",)])
    spec.foci.update(L.spot_foci(spec, "S2", [("card",)]))
    assert L.weak_lights(spec, "S2", ("key",)) and not L.weak_lights(spec, "S2", ("card",))
    assert not L.spot_reads(FOREVER, "S7", "key")
    # the ~20px latch on the shrunk main scale of S9 (graphics-designer's bottom-right tile): refused on a short
    # push; since round 11 a cut-in pushes 1.4x or more, and there, grown, it reads
    assert L.spot_reads(FOREVER, "S9", "latch")
    assert L.spot_reads(FOREVER, "S8", "latch") and L.spot_reads(FOREVER, "S3", "card")


def test_a_lit_part_and_what_hangs_with_it_are_never_cropped():
    # graphics-designer r9: the lit ¶12 with its lock cut by the frame's top
    assert "lock_chain" in L.spot_framed(compiled(), ("latch",))
    spec = compiled()
    spec.foci["spot_latch_s8"] = [946.8, 740.0, 0.952]  # the camera low: the lock runs off the top
    cut = [i for i in L.lit_cut_issues(spec) if i.kind == "lit_cut"]
    assert cut and {"lock_chain"} <= {i.a for i in cut}
    # every spotlight the planner gets keeps its actor and what hangs with it whole
    from studio.planner.inputs import actor_closeups
    cs = compiled(actor_closeups(copy.deepcopy(FOREVER))[0])
    assert not L.lit_cut_issues(cs) and not L.weak_spot_issues(cs)


def test_a_caption_says_what_it_names():
    d = copy.deepcopy(FOREVER)
    assert DiagramSpec.model_validate(d)  # an old spec, no `of`, still validates
    vn = next(e for e in d["elements"] if e["id"] == "vroom_name")
    vn["of"] = "vroom_g"
    assert L.caption_ties(DiagramSpec.model_validate(d)) == {"vroom_name": "vroom_g"}
    vn["of"] = "nothing_here"
    with pytest.raises(ValueError, match="of 'nothing_here' names nothing"):
        DiagramSpec.model_validate(d)
    # the story fills it for its titles and captions: each names its own scale's group, no guessing
    from studio import diagram_story as D
    story = json.loads((ROOT / "examples/ep02_aairpass/forever_scale.story.json").read_text())
    spec, _ = D.build(story)
    assert spec.element("vroom_name").of == "g_vbeam" and spec.element("twin_title").of == "g_tbeam"
    assert L.caption_ties(spec)["main_title"] == "g_scale"


def test_a_saved_spec_the_rules_moved_past_is_reported_stale(tmp_path):
    # runs/ ep02: planned before rounds 8-9, its miniature off its caption, its brick out-reading the lit part and its
    # cut-ins across the caption plate; reported, never rewritten
    assert stale_reasons(FOREVER) == []
    old = copy.deepcopy(FOREVER)
    next(e for e in old["elements"] if e["id"] == "vroom_g")["y"] = 60
    next(s for s in old["states"] if s["name"] == "S6")["set"]["brick"]["grey"] = 0.85
    why = stale_reasons(old)
    assert any("vroom_name" in w for w in why) and any("brick" in w for w in why)
    plan = {"beats": [{"id": "u094", "graphic": {"component": "spine_diagram", "props": {"spec": old}}},
                      {"id": "u095", "graphic": {"component": "spine_diagram", "props": {"spec": FOREVER}}}]}
    (tmp_path / "run").mkdir()
    f = tmp_path / "run" / "plan.json"
    f.write_text(json.dumps(plan))
    before = f.read_text()
    found = stale_specs([tmp_path])
    assert [w for w, _ in found] == [f"{f} u094"] and f.read_text() == before
