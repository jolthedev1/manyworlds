"""Route-map framing (renderer/src/kit/GeoRouteMap.tsx): a map frames its marked places, not the region around them.

salad_back u015/u057 put New York as one dot in the whole Northeast (the planner's locator `view` zoom 7, ~3000 km
across); "Bayonne to New York" (about 10 km) cannot be parted by the base map at any honest zoom. The component now
frames the places with padding at no closer than the base map holds (MAP_MIN_SPAN_DEG), ignores a centre-and-zoom
view far wider than that, and draws places closer than LENS_SEP again, apart, in a lens with a scale bar.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "renderer/src/kit"
ESBUILD = ROOT / "renderer/node_modules/.bin/esbuild"

needs_node = pytest.mark.skipif(not shutil.which("node") or not ESBUILD.exists(),
                                reason="needs node and the renderer's node_modules")


def _run(tmp_path, expr: str):
    entry = tmp_path / "entry.ts"
    entry.write_text(f"import * as M from {json.dumps(str(KIT / 'GeoRouteMap'))};\n"
                     f"console.log(JSON.stringify({expr}));\n")
    out = tmp_path / "e.cjs"
    subprocess.run([str(ESBUILD), str(entry), "--bundle", "--platform=node", "--format=cjs", "--log-level=error",
                    "--loader:.json=json", f"--outfile={out}"], check=True, cwd=ROOT / "renderer")
    return json.loads(subprocess.run(["node", str(out)], check=True, capture_output=True, text=True).stdout)


@needs_node
def test_lens_clusters_group_close_places_only(tmp_path):
    r = _run(tmp_path, "[M.lensClusters([[947,582],[973,569],[1500,300]], 110), M.lensClusters([[100,100],[900,500]], 110),"
                       " M.LENS_SEP, M.MAP_MIN_SPAN_DEG]")
    assert r[0] == [[0, 1]] and r[1] == []
    assert r[2] >= 80 and 3 <= r[3] <= 6


@needs_node
def test_lens_layout_parts_bayonne_and_new_york_with_a_true_scale(tmp_path):
    panel = {"x0": 100, "y0": 500, "x1": 640, "y1": 840}
    r = _run(tmp_path, f"[M.lensLayout([[-74.1143, 40.6687], [-74.006, 40.7128]], {json.dumps(panel)}, 0.26),"
                       " [1, 2.3, 4.2, 7, 12, 0.3].map(M.niceKm)]")
    (a, b), kpp = r[0]["pts"], r[0]["kmPerPx"]
    for x, y in (a, b):
        assert panel["x0"] < x < panel["x1"] and panel["y0"] < y < panel["y1"]
    px = ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5
    assert px > 200  # apart in the lens
    assert 8.5 < px * kpp < 11  # Bayonne to lower Manhattan is ~10 km
    assert a[0] < b[0] and a[1] > b[1]  # west and south of New York, as on the map
    assert r[1] == [1, 2, 2, 5, 10, 0.2]


def test_component_frames_places_and_tags_them_for_the_probe():
    src = (KIT / "GeoRouteMap.tsx").read_text()
    assert "viewA.s > 2 * fitted.s ? fitted" in src  # a planner zoom far wider than the places is not used
    assert 'data-place="map"' in src and 'data-place="lens"' in src and "data-map=" in src
