"""Round 13: a Money Pipe beat whose camera travels across the whole beat is judged where the camera lands (ep01
u033: UNITED 20px from the right edge at 60% in, mid pull-back), and every beat's last frame is probed."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from studio.editorial.geometry_qc import camera_lands_last, geometry_findings, sample_frames, settled_at
from studio.editorial.layout_qc import settled_frame


def pipe(bid="u033", start=615, dur=158, **props):
    return {"id": bid, "kind": "graphic", "start_frame": start, "duration_frames": dur,
            "graphic": {"component": "money_pipe", "props": {"state": "S1", "from_state": "S1", "focus": "all", **props}}}


U033 = dict(from_focus="card", cam=[949.0, 416.3, 1.03], from_cam=[722.2, 396.5, 1.44])


def test_a_whole_beat_camera_move_settles_at_the_end():
    b = pipe(**U033)
    assert camera_lands_last(b) and settled_at(b, 30) == 615 + 156
    still = pipe(cam=[949.0, 416.3, 1.03])                               # no from_focus: the camera holds
    same = pipe(from_focus="card", cam=[949.0, 416.3, 1.03], from_cam=[949.0, 416.3, 1.03])
    spine = {**b, "graphic": {**b["graphic"], "component": "spine_diagram"}}
    for x in (still, same, spine):
        assert not camera_lands_last(x) and settled_at(x, 30) == settled_frame(x, 30)


def _unsafe_geo():
    t = {"id": 0, "text": "UNITED", "role": "graphic", "px": 30, "opacity": 1, "box": [1770, 590, 1920, 624],
         "ink": [1770, 594, 1900, 620], "n": 6}
    return {"texts": [t], "occluders": [], "hits": [], "backs": []}


def test_u033_mid_pull_back_is_not_judged_for_edges():
    plan = {"fps": 30, "width": 1920, "height": 1080, "beats": [pipe(**U033)]}
    old = settled_frame(plan["beats"][0], 30)
    assert old == 709
    found = geometry_findings(plan, {"width": 1920, "height": 1080, "frames": {str(old): _unsafe_geo()}})
    assert not [f for f in found if f.check == "text_unsafe"]
    # where the camera lands the same word at the edge is still a finding
    land = settled_at(plan["beats"][0], 30)
    found = geometry_findings(plan, {"width": 1920, "height": 1080, "frames": {str(land): _unsafe_geo()}})
    assert [f.check for f in found] == ["text_unsafe"]


def test_the_last_frame_is_probed_and_the_join_stays_the_incoming_beats():
    a = {**pipe("a", 0, 60), "graphic": {"component": "hero_number", "props": {"value": 1}}}
    b = {**pipe("b", 60, 60), "graphic": {"component": "hero_number", "props": {"value": 2}}}
    fr = sample_frames({"fps": 30, "beats": [a, b]})
    assert fr[59] == "b" and fr[60] == "b" and fr[119] == "b"


# ----------------------------------------------------------------------------------- the kit (ep01 census)

ROOT = Path(__file__).resolve().parents[1]
ESBUILD = ROOT / "renderer" / "node_modules" / ".bin" / "esbuild"
PIPE_PLAN = ROOT / "tests" / "fixtures" / "pipe_r13.plan.json"
needs_node = pytest.mark.skipif(not shutil.which("node") or not ESBUILD.exists(), reason="needs node + esbuild")


@needs_node
def test_pipe_copies_carry_their_own_airline_and_program(tmp_path):
    entry = tmp_path / "entry.ts"
    mod = ROOT / "renderer" / "src" / "kit" / "stage" / "MoneyPipe"
    entry.write_text(f"import {{copyLabels}} from {json.dumps(str(mod))};\n"
                     "console.log(JSON.stringify(['United', 'DELTA', 'AAdvantage', 'Frontier'].map(copyLabels)));\n")
    out = tmp_path / "e.cjs"
    subprocess.run([str(ESBUILD), str(entry), "--bundle", "--platform=node", "--format=cjs", "--log-level=error",
                    "--loader:.json=json", f"--outfile={out}"], check=True, cwd=ROOT / "renderer")
    got = json.loads(subprocess.run(["node", str(out)], check=True, capture_output=True, text=True).stdout)
    assert got == [{"airline": "UNITED", "program": "MILEAGEPLUS"}, {"airline": "DELTA", "program": "SKYMILES"},
                   {"airline": "AMERICAN", "program": "AADVANTAGE"}, {"airline": "FRONTIER", "program": ""}]


def _texts(xs):
    return [{"id": i, "role": "graphic", "opacity": 1, "n": len(t), **x} for i, (t, x) in enumerate(xs)]


def test_a_texts_line_box_is_not_its_ink():
    """ep01 u091: the pill "Almost" sat in the 738px "2"'s line box (from y 93), 100px clear of its ink."""
    from studio.editorial.geometry_qc import frame_findings
    texts = _texts([("2", {"text": "2", "px": 738, "box": [710, 134, 1180, 937], "ink": [745, 263, 1171, 782]}),
                    ("Almost", {"text": "Almost", "px": 86, "box": [715, 66, 967, 181], "ink": [707, 91, 971, 162]})])
    occ = [{"el": 0, "name": "div", "kind": "box", "role": "graphic", "box": [0, 0, 1920, 1080], "area": 1},
           {"el": 1, "name": "div", "kind": "text", "text": "2", "role": "graphic", "box": [710, 93, 1180, 979],
            "area": 0.2}]
    geo = {"texts": texts, "occluders": occ, "hits": [],
           "backs": [{"text": 1, "on": 1, "glyphs": 6, "chars": "Almost", "idx": list(range(6)),
                      "strong": list(range(6))}]}
    beat = {"id": "u091", "kind": "graphic", "start_frame": 0, "duration_frames": 139,
            "graphic": {"component": "hero_number", "props": {"value": 2, "pill": "Almost"}}}
    assert not [f for f in frame_findings(beat, geo, 83, fps=30) if f.check == "text_overlap"]
    texts[0]["ink"] = [745, 120, 1171, 782]      # ink that does reach the pill: still an overlap
    assert [f.check for f in frame_findings(beat, geo, 83, fps=30) if f.check == "text_overlap"] == ["text_overlap"]


@pytest.mark.render
@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_pipe_valuables_sit_on_a_plate_and_copies_name_their_airline(tmp_path):
    """Rendered: "Premier" in the tank is no longer crossed by the tank's ruled fill (ep01 u034..u049), the S7
    copies read DELTA / SKYMILES and AMERICAN / AADVANTAGE, not UNITED / MILEAGEPLUS (u082), and the hero's pill is
    not "drawn over" its figure (u091)."""
    from studio.editorial.geometry_qc import run_geometry
    from studio.evals.frames import _public
    plan = json.loads(PIPE_PLAN.read_text())
    frames = [settled_at(b, 30) for b in plan["beats"]]
    _, geo, _ = run_geometry(PIPE_PLAN, tmp_path, public=_public(tmp_path), frames=frames)
    found = geometry_findings(plan, geo)
    assert not [f for f in found if f.check in ("text_crossed", "text_overlap")], [f.detail for f in found]
    words = [t["text"] for t in geo["frames"][str(frames[1])]["texts"]]
    # each copy is headed by its airline (once: the seal's own name goes with the copies) over its own program
    assert words.count("UNITED") == 1 and words.count("MILEAGEPLUS") == 1
    assert "SKYMILES" in words and "AADVANTAGE" in words and words.count("DELTA") == 1
    assert not [f for f in found if f.check == "text_repeat"], [f.detail for f in found]
    # u047: with the exits' row up, the plane goes unnamed (FLIGHTS ran into "MOVE MONEY ... SHUT DOWN")
    assert not [f for f in found if f.check == "label_run"], [f.detail for f in found]
    assert "FLIGHTS" not in [t["text"] for t in geo["frames"][str(frames[3])]["texts"] if t.get("opacity", 1) > 0.3]


def test_staggered_caps_labels_side_by_side_run_together():
    from studio.editorial.geometry_qc import label_run_findings
    beat = {"id": "u047", "kind": "graphic", "start_frame": 0, "duration_frames": 110,
            "graphic": {"component": "money_pipe", "props": {}}}
    row = _texts([("MOVE MONEY", {"text": "MOVE MONEY", "px": 33, "box": [388, 205, 658, 240], "ink": [388, 210, 658, 235]}),
                  ("FLIGHTS", {"text": "FLIGHTS", "px": 34, "box": [715, 165, 885, 201], "ink": [715, 170, 885, 196]}),
                  ("SHUT DOWN", {"text": "SHUT DOWN", "px": 33, "box": [905, 205, 1144, 240], "ink": [905, 210, 1144, 235]})])
    for i, x in enumerate(row):
        x["grp"] = i
    got = label_run_findings(beat, {"texts": row}, 80, fps=30)
    assert [f.data["text"] for f in got] == ["FLIGHTS | SHUT DOWN"] and "half a line" in got[0].detail
    # a quote's words on two lines of one paragraph, or a label a full line clear of its neighbour, are not runs
    quote = [{**x, "text": x["text"].lower()} for x in row]
    assert label_run_findings(beat, {"texts": quote}, 80, fps=30) == []
    high = [{**x, "box": [715, 120, 885, 156], "ink": [715, 125, 885, 151]} if x["text"] == "FLIGHTS" else x for x in row]
    assert label_run_findings(beat, {"texts": high}, 80, fps=30) == []


def test_a_lens_still_drawing_in_is_not_a_wide_map():
    """salad u057: on the cut frame the lens that parts Bayonne and New York is declared but not drawn yet."""
    from studio.editorial.geometry_qc import map_findings
    beat = {"id": "u057", "kind": "graphic", "start_frame": 0, "duration_frames": 100,
            "graphic": {"component": "route_map", "props": {}}}
    m = {"span_km": 556, "lens": True, "places": [{"kind": "map", "c": [945.9, 515.6]}, {"kind": "map", "c": [974.1, 500.4]}]}
    assert map_findings(beat, {"maps": [m]}, 0, fps=30, settled=False) == []
    assert [f.severity for f in map_findings(beat, {"maps": [m]}, 60, fps=30, settled=True)] == ["major"]
    m2 = {**m, "places": m["places"] + [{"kind": "lens", "c": [300, 700]}, {"kind": "lens", "c": [200, 790]}]}
    assert map_findings(beat, {"maps": [m2]}, 60, fps=30, settled=True) == []


@pytest.mark.render
@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_signing_pen_stays_under_the_contract_text(tmp_path):
    """ep02 u095: the pen writing on the signature line reached up through "Lets a contract hand one side ..."."""
    from studio.editorial.geometry_qc import frame_findings, run_geometry
    from studio.evals.frames import _public
    plan = json.loads(PIPE_PLAN.read_text())
    b = next(x for x in plan["beats"] if x["id"] == "u095")
    frames = [b["start_frame"] + k for k in (0, 1, 6, 20, 40)]
    _, geo, _ = run_geometry(PIPE_PLAN, tmp_path, public=_public(tmp_path), frames=frames)
    for f in frames:
        got = frame_findings(b, geo["frames"][str(f)], f, fps=30, settled=True)
        assert not [x for x in got if x.check == "text_crossed"], [x.detail for x in got]


def test_a_declared_strike_through_is_not_a_crossing():
    """ep02 u057: SpineDiagram's change 'strike' crosses out the superseded "$47K/YR" on purpose; marked
    [data-qc="strike"] the line is not a defect (unmarked it still is)."""
    from studio.editorial.geometry_qc import frame_findings
    texts = _texts([("$47K/YR", {"text": "$47K/YR", "px": 40, "box": [980, 310, 1140, 350], "ink": [985, 318, 1135, 345]})])
    line = {"el": 1, "name": "path@interest", "kind": "stroke", "sw": 7.4, "role": "strike", "box": [975, 328, 1145, 336],
            "area": 0.001}
    geo = {"texts": texts, "occluders": [line], "hits": [{"text": 0, "by": 0, "chars": "$47K/YR"}], "backs": []}
    beat = {"id": "u057", "kind": "graphic", "start_frame": 0, "duration_frames": 100,
            "graphic": {"component": "spine_diagram", "props": {}}}
    assert not [f for f in frame_findings(beat, geo, 60, fps=30) if f.check == "text_crossed"]
    geo["occluders"] = [{**line, "role": "graphic"}]
    assert [f.check for f in frame_findings(beat, geo, 60, fps=30) if f.check == "text_crossed"] == ["text_crossed"]


def _crowd_geo(gap):
    pill_top = 900
    return {"texts": [
        {"text": "mile in seven never", "role": "caption", "box": [700, pill_top + 8, 1220, pill_top + 60], "opacity": 1},
        {"text": "miles never to be spent", "role": "graphic", "box": [640, 800, 1280, pill_top - gap + 6],
         "ink": [650, 810, 1270, pill_top - gap], "opacity": 1}]}


def test_graphic_text_hugging_the_caption_pill_is_flagged():
    """ep01 u032: the unit grid's label sat 10px over the caption pill after the push-in and read as subtitle."""
    from studio.editorial.geometry_qc import crowd_findings
    b = {"id": "u032", "start_frame": 0, "duration_frames": 168, "graphic": {"component": "unit_grid"}}
    assert [x.check for x in crowd_findings(b, _crowd_geo(10), 140, fps=30)] == ["caption_crowd"]
    assert not crowd_findings(b, _crowd_geo(30), 140, fps=30)
    assert not crowd_findings(b, _crowd_geo(10), 3, fps=30)       # still entering


GRID_PLAN = Path(__file__).parent / "fixtures" / "grid_r13.plan.json"


@pytest.mark.render
@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_unit_grid_label_clears_the_caption_pill(tmp_path):
    from studio.editorial.geometry_qc import crowd_findings, run_geometry
    from studio.evals.frames import _public
    plan = json.loads(GRID_PLAN.read_text())
    b = plan["beats"][0]
    frames = [b["duration_frames"] - 1, 120]
    _, geo, _ = run_geometry(GRID_PLAN, tmp_path, public=_public(tmp_path), frames=frames)
    for f in frames:
        g = geo["frames"][str(f)]
        assert [x for x in g["texts"] if x["role"] == "caption"], "fixture lost its caption"
        assert not crowd_findings(b, g, f, fps=30), f
