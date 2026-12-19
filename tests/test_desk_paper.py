"""The Desk's page is the ground the component is drawn on (renderer/src/kit/worlds/grounds.tsx).

- The ground publishes its paper box and a content box inside it (margins), and lays the component's own 1920x1080
  layout into the content box (GroundContent): a comparison's bars no longer run past the page onto the folder and
  the wood (u110 "Opening the Tanks").
- The set dressing is placed from the content box: the paper clip grips the top edge above it (it crossed the "n" of
  "Opening"), the stamp is inked in the page's foot right of the captions (it covered a chart's top-right), the pen
  lies on the wood or across the foot under the content.

Geometry functions run through the renderer's esbuild, over many seeds and both caption bands.
"""
import json
import math
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "renderer/src/kit"
ESBUILD = ROOT / "renderer/node_modules/.bin/esbuild"

needs_node = pytest.mark.skipif(not shutil.which("node") or not ESBUILD.exists(),
                                reason="needs node and the renderer's node_modules")
SEEDS = [f"u{i:03d}" for i in range(160)] + ["desk", "comparison-a", "hero_number-b"]


def _run(tmp_path, expr: str):
    entry = tmp_path / "entry.ts"
    entry.write_text(f"import * as M from {json.dumps(str(KIT / 'worlds/grounds'))};\n"
                     f"console.log(JSON.stringify({expr}));\n")
    out = tmp_path / "e.cjs"
    subprocess.run([str(ESBUILD), str(entry), "--bundle", "--platform=node", "--format=cjs", "--log-level=error",
                    f"--outfile={out}"], check=True, cwd=ROOT / "renderer")
    return json.loads(subprocess.run(["node", str(out)], check=True, capture_output=True, text=True).stdout)


@pytest.fixture(scope="module")
def desk(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("desk")
    seeds = json.dumps(SEEDS)
    return _run(tmp, f"""{seeds}.map((seed) => {{
      const spec = {{name: 'desk', seed}};
      return {{seed, box: M.groundBox(spec), d840: M.deskDressing(spec, 840), d970: M.deskDressing(spec, 970),
               doc: M.deskDressing(spec, 970, {{doc: true}})}};
    }})""")


def _rot_box(x, y, w, h, rot, ox, oy):
    """Axis-aligned bounds of a w x h box at (x, y) rotated `rot` degrees about (x+ox, y+oy)."""
    a = math.radians(rot)
    pts = []
    for px, py in ((0, 0), (w, 0), (0, h), (w, h)):
        dx, dy = px - ox, py - oy
        pts.append((x + ox + dx * math.cos(a) - dy * math.sin(a), y + oy + dx * math.sin(a) + dy * math.cos(a)))
    return (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))


def _dressing_boxes(d):
    out = []
    for key in ("clip", "clip2"):
        c = d[key]
        if c:
            k = c.get("scale", 1)
            out.append((key, _rot_box(c["x"], c["y"], 60 * k, 170 * k, c["rot"], 30 * k, 34 * k)))
    if d["stamp"]:
        s = d["stamp"]
        r = 0.47 * s["size"]  # the ring (r 93 of the 200 box)
        cx, cy = s["x"] + s["size"] / 2, s["y"] + s["size"] / 2
        out.append(("stamp", (cx - r, cy - r, cx + r, cy + r)))
    if d["pen"]:
        p = d["pen"]
        out.append(("pen", _rot_box(p["x"], p["y"], 560, 70, p["rot"], 0, 35)))
    return out


def _layout_on_frame(box, bottom):
    """Where the component's layout (header left .. right edge, header top .. its bottom) lands on the frame."""
    k, tx, ty = box["k"], box["tx"], box["ty"]
    return (tx + k * 120, ty + k * 100, tx + k * 1800, ty + k * bottom)


@needs_node
def test_content_box_sits_inside_the_paper_with_margins(desk):
    for d in desk:
        b = d["box"]
        p, c = b["paper"], b["content"]
        assert p["x0"] >= 40 and p["x1"] <= 1810 and p["y0"] >= 20, d["seed"]
        assert c["x0"] - p["x0"] >= 39.9 and p["x1"] - c["x1"] >= 39.9 and c["y0"] - p["y0"] >= 63.9, d["seed"]
        # the layout lands inside the content box, never enlarged, and keeps nearly its full size
        for bottom in (840, 970):
            lx0, ly0, lx1, ly1 = _layout_on_frame(b, bottom)
            assert lx0 >= c["x0"] - 0.01 and lx1 <= c["x1"] + 0.01 and ly0 >= c["y0"] - 0.01, d["seed"]
            assert ly1 <= bottom + 1, d["seed"]  # the caption band stays clear
        assert 0.93 <= b["k"] <= 1, d["seed"]


@needs_node
def test_paper_box_is_inside_the_rotated_page(tmp_path):
    r = _run(tmp_path, "[-1.2, -0.45, 0, 0.3].map((rot) => M.pageInner({x0: 70, x1: 1800, y0: 40, rot}))")
    for rot, b in zip([-1.2, -0.45, 0, 0.3], r):
        a = math.radians(rot)
        w = 1730
        tl, tr = (70, 40), (70 + w * math.cos(a), 40 + w * math.sin(a))
        # each corner of the inner box is on the page side of every page edge
        def left_x(y): return 70 - (y - 40) * math.tan(a)
        def right_x(y): return tr[0] - (y - tr[1]) * math.tan(a)
        def top_y(x): return 40 + (x - 70) * math.tan(a)
        for x, y in ((b["x0"], b["y0"]), (b["x1"], b["y0"]), (b["x0"], 1080), (b["x1"], 1080)):
            assert x >= left_x(y) - 0.01 and x <= right_x(y) + 0.01 and y >= top_y(x) - 0.01, (rot, x, y)
        assert tl[1] == 40


@needs_node
def test_set_dressing_keeps_off_the_component(desk):
    stamps = 0
    for d in desk:
        b = d["box"]
        for bottom, dress in ((840, d["d840"]), (970, d["d970"]), (970, d["doc"])):
            lay = _layout_on_frame(b, bottom)
            for name, (x0, y0, x1, y1) in _dressing_boxes(dress):
                meets = x0 < lay[2] and x1 > lay[0] and y0 < lay[3] and y1 > lay[1]
                assert not meets, (d["seed"], bottom, name, (x0, y0, x1, y1), lay)
            if dress["stamp"]:
                stamps += 1
                s = dress["stamp"]
                # inked on the page, right of the captions' pill (centred, at most 1280 wide: it ends at 1612)
                assert s["x"] >= 1620 and s["x"] + s["size"] <= b["paper"]["x1"], d["seed"]
        # the top clip still grips the page: its foot reaches below the page's top edge
        c = d["d840"]["clip"]
        if c:
            assert c["y"] + 170 > b["paper"]["y0"] + 30, d["seed"]
    assert stamps > 100  # the stamp is still on most desks


def test_timeline_end_labels_and_glow_stay_inside_the_axis_span():
    # an alternating timeline's last label block (600 wide, centred on the last tick) ran past 1780 (onto the
    # folder on a desk: "Ever Given blocks Suez"); the line head's glow started 80 left of the axis at frame 0
    src = (KIT / "Timeline.tsx").read_text()
    assert "Math.min(X1 - labelW, Math.max(X0, x - labelW / 2))" in src
    assert "Math.max(X0, headX - 80)" in src and "Math.min(80, headX - X0)" in src


def test_ground_lays_the_component_in_its_box_and_tags_paper_and_dressing():
    src = (KIT / "worlds/grounds.tsx").read_text()
    frame = (KIT / "worlds/WorldFrame.tsx").read_text()
    assert "<GroundContent box={box}>" in frame and "groundBox(spec, {bare})" in frame
    assert 'data-qc="paper"' in src and src.count('data-qc="dressing"') >= 2  # the desk's props and the map's
    assert 'data-ground="content"' in src


@needs_node
def test_the_top_clip_stays_right_of_the_chapter_tag(desk):
    # salad u070: the clip landed over "FORTY-THREE" in the chapter tag (the tag's box is 42% opaque)
    for d in desk:
        for key in ("d840", "d970", "doc"):
            box = dict(_dressing_boxes(d[key])).get("clip")
            if box:
                assert box[0] >= 560, (d["seed"], key, box)
