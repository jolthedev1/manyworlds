"""Round 7 sweep of every spine unit (salad, ep02): each defect a picky motion designer found on the m/z stills, seeded
here so the check that now catches it fails on the drawing as it was."""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

from studio.planner.inputs import actor_closeups
from studio.schemas import diagram_layout as L
from studio.schemas.diagram import DiagramSpec

ROOT = Path(__file__).resolve().parent.parent
TSX = (ROOT / "renderer/src/kit/stage/SpineDiagram.tsx").read_text()
FOREVER = json.loads((ROOT / "examples/ep02_aairpass/forever_scale.diagram.json").read_text())


def spec(elements, states=None, **kw) -> DiagramSpec:
    return DiagramSpec.model_validate({"id": "t", "fit": False, "elements": elements, "states": states or [{"name": "S1"}],
                                       **kw})


# a cut-in that fades a part fades what hangs on it (salad u058: FRIDAYS floated where the faded tank had been, and
# the cash line ran to a faded Allied)
HUNG = [{"id": "allied", "kind": "token", "glyph": "brick", "x": 400, "y": 500, "label": "ALLIED"},
        {"id": "friday", "kind": "stamp", "style": "rect", "on": "allied", "dy": -60, "text": "FRIDAYS", "covers": ["allied"]},
        {"id": "haupt", "kind": "token", "glyph": "brick", "x": 1000, "y": 500, "label": "HAUPT"},
        {"id": "cash", "kind": "flow", "from": [900, 440], "to": [480, 440]},
        {"id": "exchange", "kind": "token", "glyph": "seal", "x": 1500, "y": 300, "label": "EXCHANGE"}]


def test_what_hangs_on_a_faded_part_fades_with_it():
    s = spec(HUNG)
    placed = L.layout(s, "S1")
    assert L.spot_orphans(s, placed, {"allied"}, kept={"exchange"}) == {"friday", "cash"}
    assert L.spot_orphans(s, placed, {"haupt"}, kept={"exchange"}) == {"cash"}
    assert not L.spot_orphans(s, placed, {"allied"}, kept={"friday", "cash"})  # a kept part never fades


def test_a_cut_in_that_leaves_a_part_floating_is_an_error():
    stale = spec(HUNG, foci={"spot_exchange_s1|out=allied": [1300, 400, 1.3]})
    issues = [(i.kind, i.a) for i in L.layout_issues(stale)]
    assert ("orphan", "friday") in issues and ("orphan", "cash") in issues
    whole = spec(HUNG, foci={"spot_exchange_s1|out=allied,cash,friday": [1300, 400, 1.3]})
    assert not [i for i in L.layout_issues(whole) if i.kind == "orphan"]


def test_computed_cut_ins_never_leave_an_orphan_and_replace_stale_ones():
    raw = json.loads(json.dumps(FOREVER))
    raw["foci"] = {**(raw.get("foci") or {}), "spot_card_s3|out=bogus": [960, 540, 1.2]}
    out = actor_closeups(raw)[0]
    fresh = [k for k in out["foci"] if L.spot_parse(k)[0] == "spot_card_s3"]
    assert fresh and "spot_card_s3|out=bogus" not in fresh, fresh  # one key, the one computed now
    assert not [i for i in L.layout_issues(DiagramSpec.model_validate(out)) if i.kind == "orphan"]


def test_a_dimmed_word_at_the_frame_edge_fades_on_a_cut_in():
    # ep02 u072: the dimmed "$1M+" sat 4px under the frame's top edge on the seats' cut-in
    p = L.Placed("bill", "counter", (900, 0, 1300, 160), 1.0, words=[L.Word("text", "$1M+", 120, True, (900, 10, 1300, 120))])
    cam = [[960, 540, 1.0]]
    gone, hushed = L._spot_fades({"bill": p}, set(), cam)
    assert "bill" in gone | hushed
    p.words[0].box = (900, 40, 1300, 150)
    assert L._spot_fades({"bill": p}, set(), cam) == (set(), set())


def test_a_dials_name_rides_a_plate_on_its_rim_out_of_the_needles_sweep():
    # ep02 u054-u062: at 6% the needle ran into PRIME, and the word crowded the face's ticks
    s = spec([{"id": "dial", "kind": "gauge", "x": 960, "y": 600, "size": 1.2, "min": 0, "max": 20, "suffix": "%",
               "label": "PRIME", "value": 6}])
    g = L.layout(s, "S1")["dial"]
    r = 120
    lab = next(w.box for w in g.words if w.role == "label")
    plate = g.shapes[-1]
    assert plate[0] <= lab[0] and lab[2] <= plate[2] and plate[1] <= lab[1] and lab[3] <= plate[3] + 1
    assert plate[1] < 600 - r < plate[3]  # on the rim
    lpx = L.TXT["gauge_label"] * 1.2
    tip = r - lpx * L.GAUGE_PLATE[0] / 2 - 14
    for v in range(0, 21):  # the needle, at every value, stays clear of the plate
        a = math.radians(-115 + 230 * v / 20)
        x, y = 960 + tip * math.sin(a), 600 - tip * math.cos(a)
        assert not (plate[0] - 4 <= x <= plate[2] + 4 and plate[1] - 4 <= y <= plate[3] + 4), v
    m = re.search(r"const GAUGE_PLATE = \{h: ([0-9.]+), pad: ([0-9.]+)\}", TSX)
    assert (float(m.group(1)), float(m.group(2))) == L.GAUGE_PLATE
    assert "const tip = label.trim() ? -r + ph / 2 + 14" in TSX


def test_the_untimed_changes_wait_for_the_untimed_exits():
    # salad u044: RECEIPTS came in over the fading "$37M LENT"
    s = spec([{"id": "lent", "kind": "label", "x": 600, "y": 300, "text": "$37M LENT", "exit": "S2"},
              {"id": "doc", "kind": "token", "glyph": "doc", "x": 600, "y": 320, "label": "RECEIPTS", "enter": "S2"}],
             [{"name": "S1"}, {"name": "S2"}])
    tl = L.timeline(s, "S2")
    assert tl["lent"] == (0.0, L.LEAVE_S) and tl["doc"][0] >= L.LEAVE_S
    assert "revealed.has(id) ? 0 : typeof ch.at === 'number' ? ch.at : leaving ? 0 : clear + n * stagger" in TSX


def test_renderer_fixes_from_the_sweep():
    # ep02 u083: a part hidden on a shot inside its own state still drew (props.hide reset only `to`)
    assert "const prior = k1 > 0 ? tableOf(spec, k1 - 1) : null;" in TSX
    hide = TSX[TSX.index("for (const id of props.hide ?? [])"):][:300]
    assert "from[id] = {...was};" in hide and "to[id] = {...was};" in hide
    # salad u025: a pull-out on the cut drifted over the whole shot, "$8M" under the caption for seconds
    assert "const pullOut = !spot && !build && fz1 < fz0 * 0.97;" in TSX and "const PULL_MIN = 0.6;" in TSX
    # ep02 u047: leaving together, the lower load kept hanging from the upper one; the string follows the glyph's squash
    assert "c.val(o.id, 'show') > 0.004)" in TSX and "p.y + dy - glyphH(e.glyph) * s * sy" in TSX
    # ep02 u079: a light on an actor that fell with its pan dimmed the whole drawing around nothing
    assert "Number(to[id]?.show ?? 0) > 0.5 && !severed(id)" in TSX
    # ep02 u076: an undrawn line left a round cap's blob
    assert "if (draw < 0.01) return null;" in TSX
    # geometry_qc read the spotlight's glow as a plate the name hung off (u048 "$47K/YR", salad u137 "CUSTOMERS")
    assert 'data-qc="terrain"' in TSX[TSX.index("const glow"):][:400]


def test_a_reveal_plays_on_its_shot_and_an_exiting_line_fades():
    # ep02 u094: UPHELD's `at` 6.0 s in S8 lay past the end of the reveal shot, so the reveal never showed it
    assert "const at = revealed.has(id) ? 0 :" in TSX
    # ep02 u076: the MILES -> SEATS line, retracting at the shot's end, read as a stray dash under the pan
    flow = TSX[TSX.index("const Flow: React.FC"):]
    assert flow.count("<g opacity={lineFade(draw)}>") == 2  # pipe and arrow (round 8: faded out by STUB)
