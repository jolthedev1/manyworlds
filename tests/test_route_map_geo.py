"""v2.2 geographic route_map: real Natural Earth land, airports by IATA code, projections, camera moves."""

from __future__ import annotations

import json
import math
import shutil
import subprocess
from pathlib import Path

import pytest
from pydantic import ValidationError

from studio.geo import GEO_DIR, VIEW_PRESETS, airport, region_codes
from studio.schemas.graphics import validate_props
from studio.schemas.shotlist import Graphic

ROOT = Path(__file__).resolve().parent.parent
KIT = ROOT / "renderer" / "src" / "kit"

UNITED = {
    "kicker": "United Airlines",
    "title": "Seven hubs, one network",
    "projection": "albers",
    "view": "conus",
    "hubs": [{"code": c} for c in ("ORD", "DEN", "IAH", "EWR", "SFO", "IAD", "LAX")],
    "routes": [{"from": "ORD", "to": "LGA"}, {"from": "DEN", "to": "SEA"}, {"from": "EWR", "to": "LHR", "delay_s": 2.5},
               {"from": 0, "to": 1, "weight": 1.5}],
}


# ---------- geodata assets ----------

def test_geo_assets_are_bundled_and_small():
    files = {p.name: p.stat().st_size for p in GEO_DIR.glob("*.json")}
    assert {"world.json", "regions.json", "airports.json"} <= set(files)
    assert sum(files.values()) < 1.5 * 1024 * 1024
    world = json.loads((GEO_DIR / "world.json").read_text())
    assert world["q"] == 100 and len(world["land"]) > 500 and world["lakes"] and world["borders"] and world["admin1"]
    # every ring is a flat, even-length int list (delta-encoded hundredths of a degree)
    assert all(len(r) % 2 == 0 and all(isinstance(v, int) for v in r[:10]) for r in world["land"][:50])


def test_decoded_land_is_real_geography():
    world = json.loads((GEO_DIR / "world.json").read_text())

    def decode(r):
        x = y = 0
        out = []
        for i in range(0, len(r), 2):
            x += r[i]
            y += r[i + 1]
            out.append((x / 100, y / 100))
        return out

    rings = [decode(r) for r in world["land"]]
    assert all(-180.01 <= lon <= 180.01 and -90.01 <= lat <= 90.01 for ring in rings[:200] for lon, lat in ring)
    # North America's ring spans Florida to Alaska
    biggest = max(rings, key=lambda r: (max(p[0] for p in r) - min(p[0] for p in r)) * (max(p[1] for p in r) - min(p[1] for p in r)))
    assert min(p[1] for p in biggest) < 10 or max(p[1] for p in biggest) > 70


def test_attribution_and_build_script_are_present():
    readme = (GEO_DIR / "README.md").read_text()
    assert "Natural Earth" in readme and "public domain" in readme and "OurAirports" in readme
    build = (ROOT / "scripts" / "build_geo_assets.py").read_text()
    assert "douglas_peucker" in build and "natural-earth-vector" in build


def test_build_script_simplifies_without_shapely():
    import importlib.util
    spec = importlib.util.spec_from_file_location("bga", ROOT / "scripts" / "build_geo_assets.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    line = [(i / 10, 0.001 * ((-1) ** i)) for i in range(100)]
    assert mod.douglas_peucker(line, 0.01) == [line[0], line[-1]]
    assert mod.encode([(1.0, 2.0), (1.5, 2.25), (1.5, 2.25)]) == [100, 200, 50, 25]


# ---------- airports ----------

def test_airport_lookup_by_iata():
    ord_ = airport("ord")
    assert ord_ and ord_.city == "Chicago" and ord_.large and abs(ord_.lat - 41.98) < 0.05 and abs(ord_.lon + 87.9) < 0.05
    assert airport("NRT").city == "Tokyo" and airport("IAD").city == "Washington"
    assert airport("LHR").country == "GB" and airport("FRA").lon > 8
    assert airport("ZZZ") is None and airport("") is None


# ---------- schema ----------

def test_geographic_route_map_validates_and_keeps_aliases():
    out = validate_props("route_map", UNITED)
    assert out["routes"][0]["from"] == "ORD" and out["hubs"][0]["code"] == "ORD"
    assert "points" not in out
    Graphic(component="route_map", props=UNITED)


def test_plate_route_map_contract_unchanged():
    legacy = {"points": [{"x": 0.2, "y": 0.4}, {"x": 0.7, "y": 0.5}], "routes": [{"from": 0, "to": 1}]}
    out = validate_props("route_map", legacy)
    assert out["routes"][0]["from"] == 0 and len(out["points"]) == 2
    with pytest.raises(ValidationError):
        validate_props("route_map", {"routes": [{"from": 0, "to": 1}]})  # neither points nor hubs


@pytest.mark.parametrize("bad", [
    {"hubs": [{"code": "XQX"}]},                                           # unknown airport
    {"routes": [{"from": "ORD", "to": "QQQ"}]},                            # unknown route end
    {"routes": [{"from": "ORD", "to": "ORD"}]},                            # self loop
    {"routes": [{"from": 0, "to": 9}]},                                    # hub index out of range
    {"view": "atlantis"},                                                  # unknown preset
    {"view": {"bbox": [-10, 50, 10, 40]}},                                 # south > north
    {"view": {"center": [0, 0], "bbox": [0, 0, 1, 1]}},                    # both forms
    {"projection": "robinson"},
    {"highlight_regions": ["XX-YY"]},
    {"hubs": [{"lat": 10, "lon": 20}]},                                    # a point needs a name
    {"points": [{"x": 0.1, "y": 0.1}, {"x": 0.2, "y": 0.2}]},              # plate points in geo mode
    {"label_mode": "everything"},
])
def test_geographic_route_map_rejects(bad):
    with pytest.raises(ValidationError):
        validate_props("route_map", {**UNITED, **bad})


def test_lat_lon_hubs_and_region_tints():
    props = {
        "hubs": [{"id": "port", "lat": 51.95, "lon": 4.14, "label": "Rotterdam"}, {"code": "JFK"}],
        "routes": [{"from": "port", "to": "JFK", "dashed": True}],
        "highlight_regions": ["NL", {"code": "US-NY", "tone": "accent"}],
        "view": {"center": [-30, 45], "zoom": 2.5},
        "view_to": "north_atlantic",
    }
    out = validate_props("route_map", props)
    assert out["highlight_regions"][1]["code"] == "US-NY"
    assert {"USA", "US", "US-TX", "JPN", "GB"} <= region_codes()


def test_view_presets_match_renderer():
    ts = (KIT / "geo" / "projection.ts").read_text()
    for name, box in VIEW_PRESETS.items():
        assert f"{name}: [{', '.join(f'{v:g}' for v in box)}]" in ts, name


# ---------- renderer ----------

def test_route_map_dispatches_to_geographic_mode():
    src = (KIT / "RouteMap.tsx").read_text()
    assert "isGeoRouteMap" in src and "<GeoRouteMap " in src and "<PlateRouteMap " in src
    geo = (KIT / "GeoRouteMap.tsx").read_text()
    # themed from the plan palette, lines that stay crisp under the camera, attribution by default
    assert "useTheme()" in geo and "<MapCanvas " in geo and "DEFAULT_MAP_SOURCE" in geo
    # strokes keep their screen width under the camera; Path2D parsed once, culled per frame
    canvas = (KIT / "geo" / "MapCanvas.tsx").read_text()
    assert "L.width / k" in canvas and "new Path2D" in canvas and "visiblePath" in geo
    assert "document.createElement('canvas').getContext" not in geo  # text metrics must not depend on font load state
    assert "interpolateCamera" in geo and "greatCircle" in geo
    assert "Math.random" not in geo  # deterministic frames
    assert "route_map: RouteMap" in (KIT / "index.tsx").read_text()


ESBUILD = ROOT / "renderer" / "node_modules" / ".bin" / "esbuild"


@pytest.mark.skipif(not shutil.which("node") or not ESBUILD.exists(), reason="needs node and the renderer's esbuild")
def test_projection_math(tmp_path):
    bundle = tmp_path / "proj.cjs"
    subprocess.run([str(ESBUILD), str(KIT / "geo" / "projection.ts"), "--format=cjs", f"--outfile={bundle}"],
                   check=True, capture_output=True)
    script = tmp_path / "t.cjs"
    script.write_text(f"""
const P = require({json.dumps(str(bundle))});
const ee = P.makeProjection({{name: 'equal_earth', lon0: 0}});
const al = P.makeProjection({{name: 'albers', lon0: -96, parallels: [29.5, 45.5]}});
const gc = P.greatCircle([-87.9, 41.98], [140.39, 35.77], 64);
const maxLat = Math.max(...gc.map(p => p[1]));
const cam = P.interpolateCamera({{cx: 0, cy: 0, s: 100}}, {{cx: 300, cy: 50, s: 600}});
const ring = P.projectPath(ee, [[170, 0], [-170, 0], [-170, 10], [170, 10]]);
console.log(JSON.stringify({{
  eeX: ee.raw(180, 0)[0] / P.WORLD, eeY: -ee.raw(0, 90)[1] / P.WORLD,
  alSym: [al.project([-106, 40])[0] + al.project([-86, 40])[0]],
  north: al.project([-96, 49])[1] < al.project([-96, 25])[1],
  gcEnds: [gc[0], gc[64]], maxLat,
  cam0: cam(0), cam1: cam(1), camMid: cam(0.5),
  seamCopies: ring.length,
  dist: P.gcDistance([0, 0], [90, 0]),
}}));
""")
    r = json.loads(subprocess.run(["node", str(script)], check=True, capture_output=True, text=True).stdout)
    assert abs(r["eeX"] - 2.7066) < 1e-3 and abs(r["eeY"] - 1.3173) < 1e-3   # Equal Earth reference extents
    assert abs(r["alSym"][0]) < 1e-6 and r["north"]                          # Albers symmetric about lon0, north up
    assert abs(r["gcEnds"][0][0] + 87.9) < 1e-6 and abs(r["gcEnds"][1][0] - 140.39) < 1e-6
    assert r["maxLat"] > 60                                                  # Chicago-Tokyo goes over Alaska
    assert r["cam0"] == pytest.approx({"cx": 0, "cy": 0, "s": 100}, abs=1e-6)
    assert r["cam1"] == pytest.approx({"cx": 300, "cy": 50, "s": 600}, rel=1e-6)
    assert r["camMid"]["s"] >= 100                                           # zooms out on the way
    assert r["seamCopies"] == 2                                              # a ring over the antimeridian is drawn twice
    assert abs(r["dist"] - math.pi / 2) < 1e-9
