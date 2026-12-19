"""Round 11 of the spine sweep: no jump cuts between spine shots. A spotlight's cut-in either holds the resting camera
(the light plays on the wide view) or reframes decisively (SPOT_PUSH, 1.4x or more), so neither the cut in nor the cut
back out lands in cut_qc's join_jump band (ep02 u047 > u048 at 1.12x, u075 > u076 at 0.80x); `cams_jump` is the same
rule on two cameras, for the planner to keep near-identical framings apart."""
from __future__ import annotations

import copy
import json
from pathlib import Path

from studio.editorial import cut_qc as Q
from studio.planner.inputs import actor_closeups
from studio.schemas import diagram_layout as L
from studio.schemas.diagram import DiagramSpec

ROOT = Path(__file__).resolve().parent.parent
FOREVER = json.loads((ROOT / "examples/ep02_aairpass/forever_scale.diagram.json").read_text())
PIPE = json.loads((ROOT / "examples/ep01_airline_bank/money_pipe_subset.diagram.json").read_text())
WORDS = [(x, y) for x in (700, 820, 960, 1100, 1220) for y in (460, 560)]


def _frame(cam, words):
    texts = []
    for n, (x, y) in enumerate(words):
        sx, sy, h = (x - cam[0]) * cam[2] + 960, (y - cam[1]) * cam[2] + 540, 40 * cam[2]
        texts.append({"role": "graphic", "text": f"word{n}", "box": [sx - 2 * h, sy - h / 2, sx + 2 * h, sy + h / 2]})
    return {"texts": texts}


def _join_jump(cam_a, cam_b, words=WORDS) -> bool:
    plan = {"fps": 30, "height": 1080, "beats": [
        {"id": "a", "start_frame": 0, "duration_frames": 30, "graphic": {"component": "spine_diagram"}},
        {"id": "b", "start_frame": 30, "duration_frames": 30, "graphic": {"component": "spine_diagram"}}]}
    geo = {"frames": {"29": _frame(cam_a, words), "30": _frame(cam_b, words)}}
    return any(f.check == "join_jump" for f in Q.join_findings(plan, geo))


def test_cams_jump_agrees_with_cut_qc():
    rest = [960.0, 510.0, 1.0]
    pairs = [(rest, rest),                                   # a hold: no cut to speak of
             (rest, [960.0, 510.0, 1.12]), (rest, [900.0, 540.0, 1.12]),  # u047 > u048: 1.12x, ~100px over
             (rest, [960.0, 510.0, 1.2]), ([960.0, 510.0, 1.25], rest),   # the old 10-25% push, in and back out
             (rest, [960.0, 510.0, 1.4]), ([960.0, 510.0, 1.4], rest),    # a decisive push, in and back out
             (rest, [1010.0, 510.0, 1.0]), (rest, [1400.0, 510.0, 1.0])]  # a small slide; a decisive one
    got = [(L.cams_jump(a, b, WORDS), _join_jump(a, b)) for a, b in pairs]
    assert all(c == q for c, q in got), got
    assert [c for c, _ in got] == [False, True, True, True, True, False, False, True, False]


def test_cams_jump_reads_cut_qc_numbers(monkeypatch):
    a, b = [960.0, 540.0, 1.0], [960.0, 540.0, 1.4]
    assert not L.cams_jump(a, b)
    monkeypatch.setattr(Q, "JUMP_ZOOM", (0.5, 2.0))
    assert L.cams_jump(a, b)  # one set of thresholds: widen cut_qc's band, and the camera rule follows


def test_no_cut_in_lands_in_the_jump_band():
    for d in (FOREVER, PIPE):
        cs = L._compiled(DiagramSpec.model_validate(actor_closeups(copy.deepcopy(d))[0]))
        names = {s.name.lower(): s for s in cs.states}
        n = 0
        for k, f in cs.foci.items():
            if not k.startswith("spot"):
                continue
            rest = L.camera_of(cs, names[L.spot_parse(k)[0].rsplit("_", 1)[1]])[1]
            f0 = [r + L.SPOT_FROM * (v - r) for r, v in zip(rest, f, strict=True)]
            assert not L.cams_jump(rest, f0) and not L.cams_jump(f, rest), k
            n += f[2] > rest[2] * 1.01
        assert d is PIPE or n  # ep02 still has its decisive cut-ins


def test_the_ep02_joins_no_longer_jump():
    # u047 (S3 > S4, at rest) > u048 (card and interest lit in S4) > u049 (the companion lit); u075 > u076 (S7 > S8)
    cs = L._compiled(DiagramSpec.model_validate(actor_closeups(copy.deepcopy(FOREVER))[0]))
    shots = {"u047": {"state": "S4", "from_state": "S3", "focus": "fit_s4", "from_focus": "fit_s3"},
             "u048": {"state": "S4", "from_state": "S4", "focus": "fit_s4", "light": ["card", "interest"]},
             "u049": {"state": "S4", "from_state": "S4", "focus": "fit_s4", "light": ["companion"]},
             "u075": {"state": "S7", "from_state": "S7", "focus": "fit_s7", "light": ["paid"]},
             "u076": {"state": "S8", "from_state": "S7", "focus": "fit_s8", "from_focus": "fit_s7"}}
    for a, b in (("u047", "u048"), ("u048", "u049"), ("u075", "u076")):
        assert not L.cams_jump(L.shot_cams(cs, shots[a])[1], L.shot_cams(cs, shots[b])[0]), (a, b)


def test_shot_cams_mirrors_the_renderer():
    tsx = (ROOT / "renderer/src/kit/stage/SpineDiagram.tsx").read_text()
    assert "(spot ? rest1.map((r, i) => lerp(r, spot[i], SPOT_FROM))" in tsx and "const [fx1, fy1, fz1] = spot ?? rest1;" in tsx
    cs = L._compiled(DiagramSpec.model_validate(actor_closeups(copy.deepcopy(FOREVER))[0]))
    key = next(k for k in cs.foci if k.split("|")[0] == "spot_interest+seat1_s3")
    first, last = L.shot_cams(cs, {"state": "S3", "from_state": "S3", "focus": "fit_s3", "light": ["interest", "seat1"]})
    assert last == cs.foci[key] and first[2] < last[2]
    assert L.shot_cams(cs, {"state": "S3", "from_state": "S2", "focus": "fit_s3"}) == (cs.foci["fit_s2"], cs.foci["fit_s3"])
