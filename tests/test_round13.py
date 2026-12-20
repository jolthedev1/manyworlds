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


# ------------------------------------------------------------------ parts off the frame, parts under the chrome

def _part_geo(parts, texts=()):
    return {"texts": [{"text": "03", "role": "chrome", "box": [50, 43, 78, 60], "opacity": 1}, *texts], "parts": parts}


def test_a_part_hanging_off_the_edge_or_under_the_chrome_is_flagged():
    """ep01 Money Pipe (spine-comp's pipe_parity audit): the UNITED seal 9-32% off the frame mid-drift, FLIGHTS under
    the chapter tag, CAYMAN CO. under the caption. geometry_qc saw none of it: no check looked at parts or labels
    against the frame's edge and chrome."""
    from studio.editorial.geometry_qc import part_findings
    b = {"id": "u034", "start_frame": 0, "duration_frames": 139, "graphic": {"component": "money_pipe"}}
    seal = {"part": "seal", "box": [1882, 380, 2112, 609]}
    got = part_findings(b, _part_geo([seal]), 80, fps=30, settled=False, drift=True)
    assert [(f.check, f.severity) for f in got] == [("part_cut", "major")]
    assert part_findings(b, _part_geo([seal]), 30, fps=30, settled=False)[0].severity == "minor"   # a quick move
    assert not part_findings(b, _part_geo([{"part": "seal", "box": [1500, 380, 1730, 609]}]), 80, fps=30)
    assert not part_findings(b, _part_geo([{"part": "exit:0", "box": [-66, 197, 0.1, 299]}]), 80, fps=30)  # gone
    flights = {"text": "FLIGHTS", "role": "graphic", "px": 30, "ink": [413, 48, 620, 80], "box": [413, 40, 620, 84]}
    got = part_findings(b, _part_geo([], [flights]), 138, fps=30)
    assert [(f.check, f.data["zone"]) for f in got] == [("under_chrome", "the chapter tag")]
    cap = {"text": "and it started", "role": "caption", "box": [700, 905, 1200, 950], "opacity": 1}
    cayman = {"text": "CAYMAN CO.", "role": "graphic", "px": 28, "ink": [785, 907, 1034, 931], "box": [785, 900, 1034, 935]}
    got = part_findings(b, _part_geo([], [cap, cayman]), 120, fps=30)
    assert [(f.check, f.data["zone"]) for f in got] == [("under_chrome", "the caption")]
    # a hero number's 900px glyph is held to the tag's words, not its corner; the join frame is the beat before's
    hero = {"text": "1¢", "role": "graphic", "px": 926, "ink": [447, 55, 1530, 837], "box": [440, 40, 1540, 840]}
    assert not part_findings(b, _part_geo([], [hero]), 60, fps=30)
    assert not part_findings({**b, "start_frame": 10}, _part_geo([seal]), 9, fps=30)


def _pipe_exports(tmp_path, code):
    entry = tmp_path / "entry.ts"
    mod = ROOT / "renderer" / "src" / "kit" / "stage" / "MoneyPipe"
    entry.write_text(f"import {{PART_BOX, PIPE_CLEAR, partShown}} from {json.dumps(str(mod))};\n{code}\n")
    out = tmp_path / "e.cjs"
    subprocess.run([str(ESBUILD), str(entry), "--bundle", "--platform=node", "--format=cjs", "--log-level=error",
                    "--loader:.json=json", f"--outfile={out}"], check=True, cwd=ROOT / "renderer")
    return json.loads(subprocess.run(["node", str(out)], check=True, capture_output=True, text=True).stdout)


@needs_node
def test_the_pipe_fades_a_part_the_camera_carries_off_and_framing_mirrors_its_boxes(tmp_path):
    from studio.planner import framing as F
    got = _pipe_exports(tmp_path, "console.log(JSON.stringify({box: PART_BOX, clear: PIPE_CLEAR, s: ["
                        "partShown(PART_BOX.seal, [831, 388.6, 1.206]),"      # u034 mid-drift: the seal at the edge
                        "partShown(PART_BOX.seal, [751, 360.4, 1.342]),"      # u034's end: wholly out
                        "partShown(PART_BOX.seal, [961, 481.1, 1.08]),"       # u049's end: whole
                        "partShown(PART_BOX.flights, [1234, 377.9, 1.606]),"  # u037's end: under the chapter tag
                        "partShown(PART_BOX.box, [1020, 411.8, 1.201])]}));")  # u049 mid-drift: under the caption
    for k, v in got["box"].items():
        assert tuple(v) == F.PIPE_BOXES[k], k
    assert tuple(got["clear"]["tag"]) == F.CHROME[0] and tuple(got["clear"]["brand"]) == F.CHROME[1]
    assert got["clear"]["bottom"] == F.CAPTION_TOP
    s = got["s"]
    assert s[0] == 0 and s[1] == 0 and s[2] == 1 and s[3] == 0 and s[4] == 0


def test_framing_keeps_the_chapter_tags_corner_clear():
    """u037: the planner's reservoir cam put FLIGHTS at x 413..620 under the tag's corner (its zone was the tag's words)."""
    from studio.planner import framing as F
    props = {"state": "S2", "from_state": "S2", "focus": "reservoir", "accent": "outlet", "reveal": ["outlet"]}
    cam = F.pipe_cam(props)
    assert not F.clash(cam, F.visible("S2"))
    assert F.clash((1234.0, 377.9, 1.606), F.visible("S2")) == ["flights"]


PIPE_CUTS = ROOT / "tests" / "fixtures" / "pipe_cuts.plan.json"


@pytest.mark.render
@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_pipe_drifts_leave_no_part_hanging_or_under_the_chrome(tmp_path):
    """ep01 u034 (the seal at the edge mid-drift), u040 (CHASE 40% off), u049 (the box rising under the caption on its
    own word): the kit fades a part the camera carries past an edge, and a drift with a change lands first."""
    from studio.editorial.geometry_qc import frame_findings, run_geometry
    from studio.evals.frames import _public
    plan = json.loads(PIPE_CUTS.read_text())
    beats = {b["id"]: b for b in plan["beats"]}
    frames = {238: "u034", 296: "u034", 376: "u040", 455: "u040", 528: "u049", 549: "u049", 614: "u049"}
    _, geo, _ = run_geometry(PIPE_CUTS, tmp_path, public=_public(tmp_path), frames=sorted(frames))
    for f, bid in frames.items():
        g = geo["frames"][str(f)]
        got = frame_findings(beats[bid], g, f, fps=30, settled=True)
        assert not [x for x in got if x.check in ("part_cut", "under_chrome")], [x.detail for x in got]
        if bid == "u049" and f >= 528:
            assert "box" in {p["part"] for p in g["parts"]}, f    # the subject is on screen on its word
    # the probe names the pipes (data-qc="line": from, to, points) and the lit part (diagram_geometry.probe_scene)
    from studio.schemas.diagram_geometry import probe_scene
    g = geo["frames"]["614"]
    assert {(x["from"], x["to"]) for x in g["lines"]} >= {("partner", "reservoir"), ("reservoir", "seal")}
    assert all(len(x["pts"]) == 8 and x["half"] > 0 for x in g["lines"])
    assert [p["part"] for p in g["parts"] if p.get("lit")] == ["box"]          # u049's accent
    parts, _f, _gone, lit = probe_scene(g)
    assert lit == {"box"} and any(p.kind == "flow" for p in parts.values())
    # the planner's element ids are parts too: the outlet (chevron and name, not the pipe) and the four exits together
    names = {p["part"] for p in g["parts"]}
    assert "outlet" in names and ("exits" in names) == any(n.startswith("exit:") for n in names), names


def test_a_land_on_an_element_id_times_every_key_it_draws():
    """graphics-designer r11 targets the pipe's `land` syncs at the planner's element ids (outlet, exits, box, valve,
    ledger, ownership, thread, door, dial, card, counter, gauge): each times every key its element draws (land:card
    was dropped: PART_KEY knew only `cards`), and a key two names time lands on the earlier word."""
    from studio.schemas import diagram_geometry as G
    for el in ("outlet", "exits", "box", "valve", "ledger", "ownership", "thread", "door", "dial", "card", "counter", "gauge"):
        assert G.pipe_land_keys(el), el
    assert set(G.pipe_land_keys("box")) == {"box", "contents", "grey"}
    assert set(G.pipe_land_keys("card")) == {"cards", "built"} and G.pipe_land_keys("counter") == ["copies"]
    assert set(G.pipe_land_keys("thread")) == {"thread", "locks"} and G.pipe_land_keys("cards") == ["cards"]
    # ep01 u062: the dial on the cut, the cards on their own word 40 frames on (the plan's 3 frames would clamp)
    t = G.pipe_timing({"state": "S6", "from_state": "S5"}, [{"frame": 2, "event": "land"}, {"frame": 2, "event": "land", "target": "dial"},
                                                         {"frame": 42, "event": "land", "target": "card"}], 120)
    assert t.own["cards"] == 42 and t.starts["cards"] == 42 + G.PIPE_SYNC_LAG - round(t.mdur * G.MORPH_W * G.MORPH_LAND)
    assert t.starts["dial"] == 0
    # ep01 u059: thread and its locks on "tripwire"; an earlier land:locks wins for the locks
    sy = [{"frame": 40, "event": "land", "target": "thread"}, {"frame": 30, "event": "land", "target": "locks"}]
    t = G.pipe_timing({"state": "S5", "from_state": "S4"}, sy, 120)
    assert t.starts["locks"] == t.starts["thread"] - 10


def test_a_diagram_that_drops_its_parts_at_the_cut_is_flagged():
    """ep01 u046 > u047: the same pipe, held, lost its four exits at the cut and built them again (u047's `exits` with
    from_state == state rebuilds them; `exits: "shown"` opens with them up). A dimmed label is an accent passing on."""
    from studio.editorial.cut_qc import join_findings

    def t(s, box, o=1):
        return {"text": s, "role": "graphic", "opacity": o, "box": box, "ink": box}
    plan = {"fps": 30, "height": 1080, "beats": [
        {"id": "u046", "start_frame": 0, "duration_frames": 98, "graphic": {"component": "money_pipe"}},
        {"id": "u047", "start_frame": 98, "duration_frames": 110, "graphic": {"component": "money_pipe"}}]}
    a = [t("CHASE", [60, 560, 250, 600]), t("MILEAGEPLUS", [600, 700, 1000, 735]), t("UNITED", [1500, 650, 1700, 690]),
         t("DEVALUE", [330, 135, 490, 160]), t("MOVE MONEY", [550, 135, 790, 160])]
    side = {"frames": {"97": {"texts": a}, "98": {"texts": a[:3]}}}
    got = [f for f in join_findings(plan, side) if f.check == "join_drop"]
    assert len(got) == 1 and got[0].data["dropped"] == ["devalue", "move money"]
    side["frames"]["98"]["texts"] = a[:3] + [t("DEVALUE", [330, 135, 490, 160], 0.42), t("MOVE MONEY", [550, 135, 790, 160], 0.42)]
    assert not [f for f in join_findings(plan, side) if f.check == "join_drop"]


def test_pipe_exits_shown_open_with_the_exits_up():
    import importlib.util
    spec = importlib.util.spec_from_file_location("pipe_parity", ROOT / "tools" / "pipe_parity.py")
    P = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(P)
    built = {e.id for e in P.pipe_events({"state": "S2", "from_state": "S2", "exits": True}, [], 110)}
    shown = {e.id for e in P.pipe_events({"state": "S2", "from_state": "S2", "exits": "shown"}, [], 110)}
    assert "exits" in built and "exits" not in shown
    tsx = (ROOT / "renderer/src/kit/stage/MoneyPipe.tsx").read_text()
    assert "props.exits === 'shown' ||" in tsx


def test_a_scrap_of_a_mark_at_the_frame_edge_is_a_sliver():
    """ep02 u062 / u034 / u104 punch-ins: a scale beam 75% past the edge leaves a fragment (the probe's
    balance.slivers; a map's routes and a data-qc="bleed" mark are not listed)."""
    from studio.editorial.geometry_qc import sliver_findings
    b = {"id": "u062", "start_frame": 0, "duration_frames": 120, "graphic": {"component": "spine_diagram"}}
    geo = {"balance": {"slivers": [{"name": "path@scale", "box": [899, -102, 1032, 31], "on": 0.23, "w": 210}]}}
    got = sliver_findings(b, geo, 100, fps=30)
    assert [(f.check, f.severity) for f in got] == [("edge_sliver", "minor")] and "23%" in got[0].detail
    assert not sliver_findings(b, {"balance": {}}, 100, fps=30)
    src = (ROOT / "renderer" / "geometry_qc.mjs").read_text()
    assert "!e.closest('[data-map]') && roleOf(e) !== 'bleed'" in src
    # drawn marks only: no HTML panel parked past the edge (ep01 u017), no <line> hairline (a map's compass, ep02 u002)
    assert "past && v.svgShape && ((v.fa > 0 && e.tagName.toLowerCase() !== 'line') || v.sw > 2)" in src
