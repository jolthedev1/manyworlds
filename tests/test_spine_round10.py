"""Round 10 of the spine sweep: a camera never leaves the drawing lopsided in the frame (its weight off centre, or one
side's empty margin far wider than the other's), unless a spotlight pushes toward its actor or a lit subject sits on a
third. Each seeded so the check fails on the drawing as it was."""
from __future__ import annotations

import copy
import json
from pathlib import Path

from studio.diagram_story import solve
from studio.schemas import diagram_layout as L
from studio.schemas.diagram import DiagramSpec

ROOT = Path(__file__).resolve().parent.parent
FOREVER = json.loads((ROOT / "examples/ep02_aairpass/forever_scale.diagram.json").read_text())
PIPE = json.loads((ROOT / "examples/ep01_airline_bank/money_pipe_subset.diagram.json").read_text())


def row(*parts, fit=True, **kw) -> dict:
    """Bricks on one row: (x, size) each; the big ones weigh the drawing to their side."""
    return {"id": "t", "fit": fit, "elements": [
        {"id": f"e{i}", "kind": "token", "glyph": "brick", "x": x, "y": 560, "size": s, "text": "AB"}
        for i, (x, s) in enumerate(parts)], "states": [{"name": "S1"}], **kw}


def old_camera(placed, box, lit=()):
    return L.balance_camera(placed, box, L.fit_box(box, L.DRAW))


def test_balance_measures_weight_and_margins():
    spec = L.compile_spec(DiagramSpec.model_validate(row((300, 3.0), (700, 2.6), (1600, 0.6))))
    f = L.camera_of(spec, spec.states[0])[1]
    off, left, right = L.balance(L.layout(spec, "S1"), f)
    assert off < 0 and left > 0 and right > 0  # two big bricks on the left: the weight leans left
    # a lit part weighs more: lighting the small brick on the right pulls the weight right
    assert L.balance(L.layout(spec, "S1"), f, {"e2"})[0] > off


def test_a_resting_camera_balances_the_drawing_it_can(monkeypatch):
    # salad S3: the tank's weight held the drawing against the right edge (291px empty left, 96px right)
    d = {"id": "t", "fit": True, "states": [{"name": "S1"}], "elements": [
        {"id": f"e{i}", "kind": "token", "glyph": "brick", "x": x, "y": y, "size": s, "text": "AB"}
        for i, (x, y, s) in enumerate([(500, 560, 3.0), (1300, 200, 0.6), (1300, 900, 0.6)])]}
    monkeypatch.setattr(L, "rest_camera", old_camera)
    before = L.compile_spec(DiagramSpec.model_validate(d))
    assert [i.kind for i in L.lopsided_issues(before)] == ["lopsided"]
    monkeypatch.undo()
    after = L.compile_spec(DiagramSpec.model_validate(d))
    assert not L.lopsided_issues(after)
    f = L.camera_of(after, after.states[0])[1]
    off, left, right = L.balance(L.layout(after, "S1"), f)
    assert abs(off) <= L.LOPSIDED_OFF and max(left, right) <= L.LOPSIDED_MARGIN * min(left, right)
    assert f[2] == L.camera_of(before, before.states[0])[1][2]  # never pulled out: that would shrink the words


def test_when_no_camera_can_the_solver_spreads_the_parts():
    d = row((200, 3.4), (1300, 0.7), (1700, 0.7))
    spec = DiagramSpec.model_validate(d)
    assert any(i.kind == "lopsided" for i in L.layout_issues(spec))  # the heavy brick alone at the left
    out, left = solve(spec, {})
    assert not any(i.kind == "lopsided" for i in left)
    assert out.element("e0").x > 200  # the heavy part came in toward the middle


def test_deliberate_placements_pass():
    # a cut-in pushed toward its actor crops one side on purpose: never judged
    spec = L._compiled(DiagramSpec.model_validate(copy.deepcopy(FOREVER)))
    rest = L.camera_of(spec, spec.states[0])[1]
    spec.foci["spot_brick_s1"] = [rest[0] - 300, rest[1], rest[2] * 1.25]
    # (round 12: a cut-in is judged as geometry_qc reads it, ink_lean, never by the wide view's margins)
    assert all("cut-in leans" in i.msg for i in L.lopsided_issues(spec) if i.a.startswith("spot_"))
    # a wide hold on the resting camera is the rest's framing (judged there): its lit actors may lean it
    spec.foci["spot_brick_s1"] = list(rest)
    assert not [i for i in L.lopsided_issues(spec) if i.a.startswith("spot_")]
    # a wide hold that shifts the drawing off centre is judged
    spec.foci["spot_brick_s1"] = [rest[0] + 420, rest[1], rest[2]]
    assert [i for i in L.lopsided_issues(spec) if i.a == "spot_brick_s1"]
    # a lit subject on a third, the drawing leaning its way: a thirds placement
    placed = {"a": L.Placed("a", "token", (560, 500, 720, 620), 1.0, shapes=[(560, 500, 720, 620)])}
    assert L._thirds(placed, [960, 540, 1.0], {"a"}, -0.15)
    assert not L._thirds(placed, [960, 540, 1.0], {"a"}, 0.15)


def test_the_example_drawings_sit_balanced():
    # calibrated on salad, ep02 and money_pipe: every resting camera and wide hold passes as built
    from studio.planner.inputs import actor_closeups
    for d in (FOREVER, PIPE):
        cs = L._compiled(DiagramSpec.model_validate(actor_closeups(copy.deepcopy(d))[0]))
        assert not L.lopsided_issues(cs)
