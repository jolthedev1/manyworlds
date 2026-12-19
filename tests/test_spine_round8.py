"""Round 8 of the spine sweep (ep02): what was still visible on the stills after round 7, each seeded here so the
check that now catches it fails on the drawing as it was."""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

from studio.planner.inputs import actor_closeups
from studio.schemas import diagram_layout as L
from studio.schemas.diagram import DiagramSpec
from studio.schemas.stage import STAGE_BASE, _lum, contrast

ROOT = Path(__file__).resolve().parent.parent
TSX = (ROOT / "renderer/src/kit/stage/SpineDiagram.tsx").read_text()
FOREVER = json.loads((ROOT / "examples/ep02_aairpass/forever_scale.diagram.json").read_text())


def forever(**edits) -> DiagramSpec:
    d = copy.deepcopy(FOREVER)
    for e in d["elements"]:
        for k, v in edits.get(e["id"], {}).items():
            e[k] = v
    return DiagramSpec.model_validate(d)


def test_a_line_cut_mid_exit_leaves_no_stub():
    # ep02 u076_z: the loop arrow, cut 10% drawn on its way out, left a 40px dash under the bag at 25% opacity
    stub = float(re.search(r"const STUB = ([\d.]+);", TSX).group(1))
    span = float(re.search(r"const lineFade = \(draw: number\) => clamp01\(\(draw - STUB\) / ([\d.]+)\);", TSX).group(1))
    fade = lambda d: max(0.0, min(1.0, (d - stub) / span))  # noqa: E731
    assert fade(0.10) == 0 and fade(0.15) == 0  # the stub on the cut: not drawn
    assert fade(0.5) == 1 and fade(1.0) == 1    # a line half drawn is at full ink
    flow = TSX[TSX.index("const Flow: React.FC"):]
    assert flow.count("<g opacity={lineFade(draw)}>") == 2 and "clamp01(draw * 2.5)" not in flow


def test_a_caption_stays_with_the_miniature_it_names():
    # ep02 u094: 'VROOM · CUT 2008', pushed off the main scale's chain by the solver, sat 88px under the miniature
    assert L.caption_ties(forever()) == {"vroom_name": "vroom_g"}  # the twin's titles name no one: no tie
    before = forever(vroom_g={"y": 60})
    loose = [i for i in L.layout_issues(before) if i.kind == "loose"]
    assert loose and loose[0].a == "vroom_name" and loose[0].b == "vroom_g" and loose[0].push[1] > 0
    assert any("vroom_name" in m and "names" in m for m in L.layout_errors(before))
    assert not [i for i in L.layout_issues(forever()) if i.kind == "loose"]


def test_the_solver_carries_the_miniature_to_its_caption():
    from studio import diagram_story as D
    story = json.loads((ROOT / "examples/ep02_aairpass/forever_scale.story.json").read_text())
    spec, _ = D.build(story)
    assert not L.loose_issues(spec)
    assert spec.element("g_vbeam").y > 60  # it moved down to the caption (it was placed at 60)


def test_a_cut_in_that_fades_a_miniature_fades_its_caption():
    spec = L._compiled(forever())
    placed = L.layout(spec, "S8")
    members = L._members(spec, "vroom_g") - {"vroom_g"}
    assert "vroom_name" in L.spot_orphans(spec, placed, members & set(placed))
    assert "vroom_name" not in L.spot_orphans(spec, placed, {"vbrick"})  # half of it still there: it still names it


def test_a_cut_in_never_puts_the_caption_plate_across_a_dimmed_part():
    # ep02 u083 m/z: the latch cut-in put the scale's base truss under the caption pill
    spec = L._compiled(forever())
    placed = L.layout(spec, "S8")
    old = [1093.5, 481.6, 1.219]  # the cut-in round 7 rendered
    assert "scale" in L.plate_straddlers(placed, old)
    seeded = L._compiled(forever())
    seeded.foci["spot_latch_s8"] = old
    assert any(i.kind == "plate" and i.a == "scale" for i in L.spot_plate_issues(seeded))
    # recomputed, every cut-in keeps the base whole above the plate or off the bottom
    cs = L._compiled(DiagramSpec.model_validate(actor_closeups(copy.deepcopy(FOREVER))[0]))
    assert not L.spot_plate_issues(cs)
    new = L.spot_focus(spec, "S8", ("latch",))
    assert new is not None and not L.plate_straddlers(placed, new, L.spot_parse(next(iter(
        L.spot_foci(spec, "S8", [("latch",)]))))[1])
    # held clear of the plate, the latch push went down to the empty middle, away from the latch: a cut-in moves
    # toward its actor or holds the wide view (the names still grow, the rest still dims)
    rest = L.camera_of(spec, next(s for s in spec.states if s.name == "S8"))[1]
    assert [round(v, 1) for v in new[:2]] == [round(v, 1) for v in rest[:2]] and abs(new[2] - rest[2]) < 1e-3
    # a box in the band's width: across the plate is a straddle; wholly above its shadow or below it is not
    assert L._under_plate((700, 860, 1300, 930)) and L._under_plate((700, 950, 1300, 1080))
    assert not L._under_plate((700, 780, 1300, 870)) and not L._under_plate((700, 990, 1300, 1080))


def test_the_band_rule_sees_a_scales_base_at_rest():
    low = forever()
    low.foci = {"fit_s1": [960, 380, 1.0]}
    for st in low.states:
        st.focus = "fit_s1"
    issues = [i for i in L.shape_issues(low) if i.kind == "band" and i.a == "scale"]
    assert issues and "its beam" in issues[0].msg


def test_the_lit_part_leads_and_the_greyed_parts_stay_under_it():
    # ep02 S6/S7: the spent brick at grey 0.85 (6.6:1) was brighter than the lit PRIME, bill and latch (6.3:1)
    d = copy.deepcopy(FOREVER)
    s6 = next(s for s in d["states"] if s["name"] == "S6")
    s6["set"]["brick"]["grey"] = 0.85
    before = [i for i in L.lit_issues(DiagramSpec.model_validate(d))]
    assert before and before[0].a == "brick" and before[0].kind == "lit"
    assert not L.lit_issues(forever())
    inks = L.state_inks(forever(), "S6")
    lit = [c for c, r in inks.values() if r == "lit"]
    assert lit and all(contrast(c, STAGE_BASE) >= L.LIT_CONTRAST for c in lit)
    assert all(_lum(c) < min(_lum(x) for x in lit) for c, r in inks.values() if r == "dim")
    # the spotlight's dimmed words stay under the accent too
    from studio.schemas.stage import STAGE_ACCENT, STAGE_SECONDARY
    assert _lum(L.dim_word(STAGE_SECONDARY, STAGE_BASE)) < _lum(STAGE_ACCENT)
