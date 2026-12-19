"""The route map's 1:10m base (renderer/public/geo/d10, renderer/src/kit/geo/detail.ts, scripts/build_geo_assets.py).

At 550 km across the 1:50m coast (0.02 degree) strays 2+ px and reads jagged; a lens on Bayonne and New York (~10 km)
was a blank card. Frames under DETAIL_KM now draw Natural Earth 1:10m from 10-degree tiles, Douglas-Peucker simplified
to half a pixel, and the lens draws the harbour from the same tiles. Two seams the tiles could open are pinned here:
simplifying across a cut parted neighbouring fills, and a cut along a parallel drawn as one chord on a conic map left a
sea-coloured wedge along 40N.
"""
import importlib.util
import json
import math
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from studio.editorial.geometry_qc import frame_findings

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "renderer/src/kit"
D10 = ROOT / "renderer/public/geo/d10"
ESBUILD = ROOT / "renderer/node_modules/.bin/esbuild"

needs_node = pytest.mark.skipif(not shutil.which("node") or not ESBUILD.exists(),
                                reason="needs node and the renderer's node_modules")


def _run(tmp_path, expr: str):
    entry = tmp_path / "entry.ts"
    entry.write_text(f"import * as D from {json.dumps(str(KIT / 'geo/detail'))};\n"
                     f"import * as P from {json.dumps(str(KIT / 'geo/projection'))};\n"
                     f"console.log(JSON.stringify({expr}));\n")
    out = tmp_path / "e.cjs"
    subprocess.run([str(ESBUILD), str(entry), "--bundle", "--platform=node", "--format=cjs", "--log-level=error",
                    "--external:remotion", "--external:react", f"--outfile={out}"], check=True, cwd=ROOT / "renderer")
    return json.loads(subprocess.run(["node", str(out)], check=True, capture_output=True, text=True,
                                     env={**os.environ, "NODE_PATH": str(ROOT / "renderer/node_modules")}
                                     ).stdout)


def _build():
    spec = importlib.util.spec_from_file_location("build_geo_assets", ROOT / "scripts/build_geo_assets.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _decode(enc, q):
    x = y = 0
    out = []
    for i in range(0, len(enc) - 1, 2):
        x += enc[i]
        y += enc[i + 1]
        out.append((x / q, y / q))
    return out


def _inside(p, ring):
    x, y = p
    c = False
    for i in range(len(ring)):
        (x1, y1), (x2, y2) = ring[i], ring[i - 1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


# ---- the build: rings and lines cut to cells

def test_build_clips_rings_and_lines_to_a_cell():
    b = _build()
    square = [(-5, -5), (15, -5), (15, 5), (-5, 5)]
    r = b.clip_ring(square, (0, 0, 10, 10))
    xs, ys = [p[0] for p in r], [p[1] for p in r]
    assert min(xs) == 0 and max(xs) == 10 and min(ys) == 0 and max(ys) == 5
    runs = b.clip_line([(-5, 5), (5, 5), (5, 15), (8, 15), (8, 5), (12, 5)], (0, 0, 10, 10))
    assert len(runs) == 2 and runs[0][0] == (0, 5) and runs[-1][-1] == (10, 5)
    assert b.Q10 >= 1000 and b.CELL == 10 and b.TOL10 <= 0.001


# ---- the assets: small, listed, and the harbour is in them

def test_detail_tiles_are_listed_and_small():
    idx = json.loads((D10 / "index.json").read_text())
    assert idx["cell"] == 10 and idx["q"] >= 1000 and len(idx["tiles"]) > 200
    files = sorted(D10.glob("*.json"))
    assert {f.stem for f in files} == set(idx["tiles"]) | {"index"}
    total = sum(f.stat().st_size for f in files)
    assert total < 5_000_000, f"1:10m tiles are {total / 1e6:.1f} MB"
    assert max(f.stat().st_size for f in files) < 250_000


def test_new_york_and_bayonne_are_on_1_10m_land():
    t = json.loads((D10 / "-80_40.json").read_text())
    rings = [_decode(r, t["q"]) for r in t["land"]]
    for p in [(-74.006, 40.7128), (-74.1143, 40.6687)]:
        assert sum(_inside(p, r) for r in rings) % 2 == 1
    # the Upper Bay between them is water at 1:10m (it was one land blob at 1:50m)
    assert sum(_inside((-74.045, 40.66), r) for r in rings) % 2 == 0


# ---- the renderer's tile geometry

@needs_node
def test_cells_and_shore_runs(tmp_path):
    r = _run(tmp_path, "["
             "D.cellsFor([-75.2, 39.5, -73.1, 41.0]),"
             # a land ring cut at the cell's top (y=40): the cut edge is not coast
             "D.shoreRuns([[-75,39],[-74,39.5],[-74,40],[-75,40]], [-80,30,-70,40], 1e-6),"
             "D.shoreRuns([[1,1],[2,1],[2,2]], [0,0,10,10]),"
             "D.DETAIL_KM]")
    assert sorted(r[0]) == ["-80_30", "-80_40"]
    assert r[1] == [[[-75, 40], [-75, 39], [-74, 39.5], [-74, 40]]]
    assert r[2] == [[[1, 1], [2, 1], [2, 2], [1, 1]]]
    assert 1000 <= r[3] <= 2000


@needs_node
def test_fill_simplification_keeps_the_cut_and_follows_the_curve(tmp_path):
    # a wiggly coast between two points on the cell's top edge, and the long cut edge along y=40 between them
    r = _run(tmp_path, "(() => {"
             "const ring = [[-75, 40], [-74.9, 39.99], [-74.5, 39.995], [-74.2, 39.99], [-74, 40]];"
             "const s = D.simplifyCellRing(ring, [-80, 30, -70, 40], 0.05, 1e-6);"
             "const d = D.densify([[-80, 40], [-74, 40], [-74, 39]], 0.05);"
             "return [s, d.length, d.filter((p) => p[1] === 40).length];"
             "})()")
    s = r[0]
    assert [-75, 40] in s and [-74, 40] in s  # the cut's ends are never simplified away
    assert len(s) < 5  # the wiggle between them is
    assert r[1] > 100 and r[2] >= 120  # the 6-degree cut along 40N is laid as points every 0.05 degree


@needs_node
def test_invert_round_trips_the_projection(tmp_path):
    r = _run(tmp_path, "(() => {"
             "const p = P.makeProjection({name: 'albers', lon0: -74, parallels: [35, 45]});"
             "const ll = [-74.006, 40.7128];"
             "return P.invert(p, p.project(ll), [-70, 38]);"
             "})()")
    assert math.isclose(r[0], -74.006, abs_tol=1e-6) and math.isclose(r[1], 40.7128, abs_tol=1e-6)


# ---- the map: which coast it draws, and the lens's harbour

def test_route_map_picks_the_coast_by_span_and_credits_the_data():
    src = (KIT / "GeoRouteMap.tsx").read_text()
    assert "spanKm < DETAIL_KM" in src and "export const MAP_TOL_PX = 0.5" in src
    assert "tol * pxPerDeg <= MAP_TOL_PX" in src  # the 1:50m ladder also holds half a pixel
    assert "coast: ten ? '10m' : '50m'" in src  # published to the probe's data-map
    assert "Natural Earth (public domain)" in src and "OurAirports" in src
    assert 'data-qc="terrain"' in src and "lensGeo" in src
    readme = (ROOT / "renderer/public/geo/README.md").read_text()
    assert "d10/" in readme and "1:10m" in readme and "public domain" in readme


def test_terrain_under_a_map_label_is_not_its_plate():
    # the lens's land under "BAYONNE": a label on its map's ground, not a word hanging off a stamp
    canvas = {"el": 0, "name": "div#remotion-canvas", "kind": "box", "role": "graphic", "box": [0, 0, 1920, 1080],
              "area": 1}
    land = {"el": 1, "name": "path", "kind": "fill", "role": "terrain", "box": [70, 570, 630, 910], "area": 0.05}
    coast = {**land, "kind": "stroke", "sw": 1.2}
    text = {"id": 0, "text": "BAYONNE", "role": "graphic", "name": "text", "svg": True, "px": 25, "opacity": 1,
            "box": [150, 830, 300, 860], "n": 7, "g": "BAYONNE"}
    back = lambda on, idx: {"text": 0, "on": on, "glyphs": len(idx), "chars": "", "first": idx[0], "idx": idx,
                            "strong": idx}
    geo = {"texts": [text], "occluders": [canvas, land, coast], "hits": [],
           "backs": [back(1, [1, 2, 3, 4, 5]), back(0, [0, 6]), back(2, [3])]}
    beat = {"id": "m1", "kind": "graphic", "start_frame": 0, "duration_frames": 200,
            "graphic": {"component": "route_map", "props": {}}}
    assert [f.check for f in frame_findings(beat, geo, 120, fps=30)] == []
    # the same shapes as a graphic's plate are still judged
    geo["occluders"] = [canvas, {**land, "role": "graphic"}, {**coast, "role": "graphic"}]
    assert "text_overhang" in [f.check for f in frame_findings(beat, geo, 120, fps=30)]
