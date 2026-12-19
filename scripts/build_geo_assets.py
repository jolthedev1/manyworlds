#!/usr/bin/env python3
"""Build the bundled geodata for the `route_map` graphic (renderer/public/geo/).

Sources (both public domain):
  * Natural Earth 1:50m vectors, and 1:10m (land, lakes, borders, admin-1 lines) for close frames,
    https://github.com/nvkelso/natural-earth-vector
    ("Natural Earth is public domain. No permission is needed to use it.")
  * OurAirports, https://github.com/davidmegginson/ourairports-data (public domain)
  * Natural Earth 1:10m populated places (places.json: the planner's city gazetteer, so "New York" is the city,
    not JFK)

Usage:
  python scripts/build_geo_assets.py --download DIR     # fetch raw files into an empty DIR, then build
  python scripts/build_geo_assets.py --src DIR          # build from files already in DIR
  python scripts/build_geo_assets.py --src DIR --places-only   # rebuild only places.json

The raw downloads are treated as data only: parsed with json/csv, never executed.
Geometry is simplified with Douglas-Peucker (pure Python; no shapely needed), quantised to
0.01 degree and delta-encoded, so the bundle stays well under 1.5 MB.

Close frames (under ~1,500 km across) draw from 1:10m detail tiles, d10/<lon>_<lat>.json, one per 10-degree
cell: land and lakes as rings clipped to the cell (the renderer strokes their edges as the coast, except along the
cell's border), borders and admin-1 lines as polylines clipped to it. Cells north of 70N and south of 60S are left
out. They are simplified to 0.0005 degree (about half a pixel
at a 15 km lens) and quantised to the same step (Q10); d10/index.json lists the cells that hold anything.

Encoded ring format (every *.json here): a flat int list [lon0, lat0, dlon1, dlat1, ...] in
hundredths of a degree; decode with a running sum. A "line" uses the same encoding.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "renderer" / "public" / "geo"
NE = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/"
AIRPORTS_URL = "https://raw.githubusercontent.com/davidmegginson/ourairports-data/main/airports.csv"
NE_FILES = [
    "ne_50m_land",
    "ne_50m_lakes",
    "ne_50m_admin_0_countries",
    "ne_50m_admin_0_boundary_lines_land",
    "ne_50m_admin_1_states_provinces_lakes",
    "ne_50m_admin_1_states_provinces_lines",
]
PLACES = "ne_10m_populated_places_simple"
PLACES_MIN_POP = 50_000  # a single-word town below this is too often a common word to match in prose
Q = 100  # quantisation: hundredths of a degree
NE10_FILES = [
    "ne_10m_land",
    "ne_10m_lakes",
    "ne_10m_admin_0_boundary_lines_land",
    "ne_10m_admin_1_states_provinces_lines",
]
Q10 = 2000  # detail tiles: 0.0005 degree
TOL10 = 0.0005
CELL = 10  # detail tile size, degrees
ADMIN1_COUNTRIES = {"USA", "CAN", "AUS", "BRA", "MEX"}  # sub-national lines/polygons we keep
# The city a viewer knows the airport by, where OurAirports' municipality is a suburb.
CITY_OVERRIDES = {
    "IAD": "Washington", "DCA": "Washington", "NRT": "Tokyo", "HND": "Tokyo", "FRA": "Frankfurt",
    "BRU": "Brussels", "DFW": "Dallas", "CDG": "Paris", "ORY": "Paris", "EWR": "Newark", "SYD": "Sydney",
    "GRU": "São Paulo", "EZE": "Buenos Aires", "PVG": "Shanghai", "OSL": "Oslo", "HNL": "Honolulu",
    "OGG": "Maui", "MSP": "Minneapolis", "KIX": "Osaka", "DEL": "Delhi", "LGW": "London", "STN": "London",
    "MXP": "Milan", "BER": "Berlin", "ICN": "Seoul", "TPE": "Taipei", "MNL": "Manila", "CGK": "Jakarta",
    "BKK": "Bangkok", "SFO": "San Francisco", "SJC": "San Jose", "OAK": "Oakland", "IAH": "Houston",
    "HOU": "Houston", "MDW": "Chicago", "ORD": "Chicago", "DTW": "Detroit", "FLL": "Fort Lauderdale",
}


# ---------------------------------------------------------------- geometry helpers

def _perp(p, a, b) -> float:
    (x, y), (x1, y1), (x2, y2) = p, a, b
    dx, dy = x2 - x1, y2 - y1
    if dx == 0 and dy == 0:
        return math.hypot(x - x1, y - y1)
    t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy)))
    return math.hypot(x - (x1 + t * dx), y - (y1 + t * dy))


def douglas_peucker(pts: list, tol: float) -> list:
    """Iterative Douglas-Peucker; keeps the first and last point."""
    n = len(pts)
    if n < 3:
        return list(pts)
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        i, j = stack.pop()
        if j <= i + 1:
            continue
        dmax, idx = -1.0, -1
        a, b = pts[i], pts[j]
        for k in range(i + 1, j):
            d = _perp(pts[k], a, b)
            if d > dmax:
                dmax, idx = d, k
        if dmax > tol:
            keep[idx] = True
            stack.append((i, idx))
            stack.append((idx, j))
    return [p for p, k in zip(pts, keep, strict=True) if k]


def ring_area(pts: list) -> float:
    s = 0.0
    for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1], strict=True):
        s += x1 * y2 - x2 * y1
    return abs(s) / 2


def encode(pts: list) -> list[int]:
    out: list[int] = []
    px = py = 0
    for i, (x, y) in enumerate(pts):
        qx, qy = round(x * Q), round(y * Q)
        if i and qx == px and qy == py:
            continue
        out += [qx, qy] if not out else [qx - px, qy - py]
        px, py = qx, qy
    return out


def simplify_ring(ring: list, tol: float, min_area: float, closed: bool = True) -> list[int] | None:
    pts = [(float(p[0]), float(p[1])) for p in ring]
    if closed and len(pts) > 3 and pts[0] == pts[-1]:
        pts = pts[:-1]
    if closed and ring_area(pts) < min_area:
        return None
    if closed and len(pts) > 4:
        # split the closed ring at its far point so DP keeps two anchors
        far = max(range(len(pts)), key=lambda k: (pts[k][0] - pts[0][0]) ** 2 + (pts[k][1] - pts[0][1]) ** 2)
        s = douglas_peucker(pts[: far + 1], tol)[:-1] + douglas_peucker(pts[far:] + [pts[0]], tol)[:-1]
    else:
        s = douglas_peucker(pts, tol)
    if closed and len(s) < 3:
        return None
    if not closed and len(s) < 2:
        return None
    enc = encode(s)
    return enc if len(enc) >= (6 if closed else 4) else None


def polygons(geom: dict) -> list[list]:
    if geom is None:
        return []
    if geom["type"] == "Polygon":
        return [geom["coordinates"]]
    if geom["type"] == "MultiPolygon":
        return geom["coordinates"]
    return []


def lines(geom: dict) -> list[list]:
    if geom is None:
        return []
    if geom["type"] == "LineString":
        return [geom["coordinates"]]
    if geom["type"] == "MultiLineString":
        return geom["coordinates"]
    return []


def load(src: Path, name: str) -> dict:
    return json.loads((src / f"{name}.geojson").read_text(encoding="utf-8"))


# ---------------------------------------------------------------- builders

def build_land(src: Path, tol: float = 0.02, min_area: float = 0.01) -> list[list[int]]:
    rings = []
    for f in load(src, "ne_50m_land")["features"]:
        for poly in polygons(f["geometry"]):
            for k, ring in enumerate(poly):
                r = simplify_ring(ring, tol, min_area)
                if r:
                    rings.append(r)
    return rings


def build_lakes(src: Path, tol: float = 0.03, min_area: float = 0.25) -> list[list[int]]:
    rings = []
    for f in load(src, "ne_50m_lakes")["features"]:
        for poly in polygons(f["geometry"]):
            r = simplify_ring(poly[0], tol, min_area)
            if r:
                rings.append(r)
    return rings


def build_lines(src: Path, name: str, tol: float, keep=lambda p: True) -> list[list[int]]:
    out = []
    for f in load(src, name)["features"]:
        if not keep(f["properties"]):
            continue
        for ln in lines(f["geometry"]):
            r = simplify_ring(ln, tol, 0, closed=False)
            if r:
                out.append(r)
    return out


def build_countries(src: Path, tol: float = 0.06, min_area: float = 0.02) -> list[dict]:
    out = []
    for f in load(src, "ne_50m_admin_0_countries")["features"]:
        p = f["properties"]
        codes = []
        for k in ("ISO_A2", "ISO_A2_EH", "ISO_A3", "ADM0_A3"):
            v = str(p.get(k) or "")
            if v and v != "-99" and v not in codes:
                codes.append(v)
        rings = []
        for poly in polygons(f["geometry"]):
            for ring in poly:
                r = simplify_ring(ring, tol, min_area)
                if r:
                    rings.append(r)
        if codes and rings:
            out.append({"c": codes, "n": p.get("NAME"), "r": rings})
    return out


def build_states(src: Path, tol: float = 0.03, min_area: float = 0.005) -> list[dict]:
    out = []
    for f in load(src, "ne_50m_admin_1_states_provinces_lakes")["features"]:
        p = f["properties"]
        if p.get("adm0_a3") not in ADMIN1_COUNTRIES:
            continue
        rings = []
        for poly in polygons(f["geometry"]):
            for ring in poly:
                r = simplify_ring(ring, tol, min_area)
                if r:
                    rings.append(r)
        if rings and p.get("iso_3166_2"):
            out.append({"c": [p["iso_3166_2"]], "n": p.get("name"), "r": rings})
    return out


def build_airports(src: Path) -> dict[str, list]:
    """IATA -> [lat, lon, name, city, iso_country, 'L'|'M'] for large/medium scheduled airports."""
    table: dict[str, list] = {}
    rank = {"large_airport": "L", "medium_airport": "M"}
    with (src / "airports.csv").open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            iata = (row.get("iata_code") or "").strip().upper()
            kind = rank.get(row.get("type", ""))
            if not kind or len(iata) != 3 or not iata.isalpha():
                continue
            if kind == "M" and row.get("scheduled_service") != "yes":
                continue
            try:
                lat, lon = round(float(row["latitude_deg"]), 4), round(float(row["longitude_deg"]), 4)
            except (TypeError, ValueError):
                continue
            prev = table.get(iata)
            if prev and prev[5] == "L" and kind == "M":
                continue  # a code shared by two fields: keep the large one
            city = CITY_OVERRIDES.get(iata) or (row.get("municipality") or "").split(" (")[0].split(",")[0].strip()
            table[iata] = [lat, lon, row.get("name", "")[:60], city[:40],
                           row.get("iso_country", ""), kind]
    return dict(sorted(table.items()))


def build_places(src: Path) -> dict:
    """The city gazetteer: {"fields": [...], "rows": [[name, lat, lon, iso_a3, admin1, pop_max], ...]}, the most
    populous first, for Natural Earth populated places with pop_max >= PLACES_MIN_POP (and every capital)."""
    data = json.loads((src / f"{PLACES}.geojson").read_text(encoding="utf-8"))
    rows = []
    for f in data["features"]:
        p = f.get("properties") or {}
        name = (p.get("name") or "").strip()
        try:
            lat, lon, pop = round(float(p["latitude"]), 4), round(float(p["longitude"]), 4), int(p.get("pop_max") or 0)
        except (KeyError, TypeError, ValueError):
            continue
        if not name or (pop < PLACES_MIN_POP and not p.get("adm0cap")):
            continue
        rows.append([name[:40], lat, lon, p.get("adm0_a3") or "", (p.get("adm1name") or "")[:40], pop])
    rows.sort(key=lambda r: (-r[5], r[0]))
    return {"fields": ["name", "lat", "lon", "iso_a3", "admin1", "pop_max"], "rows": rows}


# ---------------------------------------------------------------- 1:10m detail tiles

def clip_ring(pts: list, box: tuple) -> list:
    """Sutherland-Hodgman: a closed ring clipped to box (x0, y0, x1, y1); [] when nothing is inside."""
    x0, y0, x1, y1 = box
    edges = [(lambda p: p[0] >= x0, lambda a, b: (x0, a[1] + (b[1] - a[1]) * (x0 - a[0]) / (b[0] - a[0]))),
             (lambda p: p[0] <= x1, lambda a, b: (x1, a[1] + (b[1] - a[1]) * (x1 - a[0]) / (b[0] - a[0]))),
             (lambda p: p[1] >= y0, lambda a, b: (a[0] + (b[0] - a[0]) * (y0 - a[1]) / (b[1] - a[1]), y0)),
             (lambda p: p[1] <= y1, lambda a, b: (a[0] + (b[0] - a[0]) * (y1 - a[1]) / (b[1] - a[1]), y1))]
    out = list(pts)
    for inside, cut in edges:
        if not out:
            break
        src, out = out, []
        prev = src[-1]
        for cur in src:
            if inside(cur):
                if not inside(prev):
                    out.append(cut(prev, cur))
                out.append(cur)
            elif inside(prev):
                out.append(cut(prev, cur))
            prev = cur
    return out


def clip_line(pts: list, box: tuple) -> list[list]:
    """A polyline clipped to box: the runs inside it (Liang-Barsky per segment, joined where they touch)."""
    x0, y0, x1, y1 = box
    runs: list[list] = []
    cur: list = []
    for a, b in zip(pts, pts[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        t0, t1 = 0.0, 1.0
        ok = True
        for p, q in ((-dx, a[0] - x0), (dx, x1 - a[0]), (-dy, a[1] - y0), (dy, y1 - a[1])):
            if p == 0:
                if q < 0:
                    ok = False
                    break
                continue
            r = q / p
            if p < 0:
                t0 = max(t0, r)
            else:
                t1 = min(t1, r)
        if not ok or t0 > t1:
            if cur:
                runs.append(cur)
                cur = []
            continue
        pa = (a[0] + t0 * dx, a[1] + t0 * dy)
        pb = (a[0] + t1 * dx, a[1] + t1 * dy)
        if cur and cur[-1] == pa:
            cur.append(pb)
        else:
            if cur:
                runs.append(cur)
            cur = [pa, pb]
        if t1 < 1.0:
            runs.append(cur)
            cur = []
    if cur:
        runs.append(cur)
    return runs


def encode_q(pts: list, q: int) -> list[int]:
    out: list[int] = []
    px = py = 0
    for i, (x, y) in enumerate(pts):
        qx, qy = round(x * q), round(y * q)
        if out and qx == px and qy == py:
            continue
        out += [qx, qy] if not out else [qx - px, qy - py]
        px, py = qx, qy
    return out


def _bbox(pts: list) -> tuple:
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def _cells(b: tuple):
    for cx in range(int(math.floor(b[0] / CELL)) * CELL, int(math.floor(b[2] / CELL)) * CELL + 1, CELL):
        for cy in range(int(math.floor(b[1] / CELL)) * CELL, int(math.floor(b[3] / CELL)) * CELL + 1, CELL):
            if -180 <= cx < 180 and -60 <= cy < 70:  # no story is mapped closer than this in the polar seas
                yield cx, cy


def build_detail(src: Path) -> dict[tuple, dict]:
    """1:10m layers cut into CELL-degree tiles: {(lon, lat): {land, coast, lakes, shores, borders, admin1}}."""
    tiles: dict[tuple, dict] = {}

    def tile(c):
        return tiles.setdefault(c, {k: [] for k in ("land", "lakes", "borders", "admin1")})

    def box_of(c):
        return (c[0], c[1], c[0] + CELL, c[1] + CELL)

    # the coast and lake shores are not stored: the renderer strokes a ring's edges except those along its cell's
    # border (where the clip cut it), so the tiles carry each point once
    def add_rings(name, fill, min_area):
        for f in load(src, name)["features"]:
            for poly in polygons(f["geometry"]):
                for ring in poly:
                    pts = [(float(p[0]), float(p[1])) for p in ring]
                    if len(pts) < 4 or ring_area(pts) < min_area:
                        continue
                    if pts[0] == pts[-1]:
                        pts = pts[:-1]
                    far = max(range(len(pts)), key=lambda k: (pts[k][0] - pts[0][0]) ** 2 + (pts[k][1] - pts[0][1]) ** 2)
                    pts = douglas_peucker(pts[: far + 1], TOL10)[:-1] + douglas_peucker(pts[far:] + [pts[0]], TOL10)[:-1]
                    if len(pts) < 3:
                        continue
                    for c in _cells(_bbox(pts)):
                        b = box_of(c)
                        r = clip_ring(pts, b)
                        if len(r) >= 3 and ring_area(r) > 0:
                            e = encode_q(r, Q10)
                            if len(e) >= 6:
                                tile(c)[fill].append(e)

    def add_lines(name, key, keep=lambda p: True):
        for f in load(src, name)["features"]:
            if not keep(f["properties"]):
                continue
            for ln in lines(f["geometry"]):
                pts = douglas_peucker([(float(p[0]), float(p[1])) for p in ln], TOL10)
                for c in _cells(_bbox(pts)):
                    for run in clip_line(pts, box_of(c)):
                        e = encode_q(run, Q10)
                        if len(e) >= 4:
                            tile(c)[key].append(e)

    add_rings("ne_10m_land", "land", 1e-7)
    add_rings("ne_10m_lakes", "lakes", 1e-4)
    add_lines("ne_10m_admin_0_boundary_lines_land", "borders")
    add_lines("ne_10m_admin_1_states_provinces_lines", "admin1", keep=lambda p: p.get("ADM0_A3") in ADMIN1_COUNTRIES)
    return {c: t for c, t in tiles.items() if any(t.values())}


def write(name: str, obj) -> int:
    (OUT / name).parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(obj, separators=(",", ":"), ensure_ascii=False)
    (OUT / name).write_text(data, encoding="utf-8")
    return len(data.encode("utf-8"))


def download(dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for name in NE_FILES + NE10_FILES:
        subprocess.run(["curl", "-sSfL", "-o", str(dest / f"{name}.geojson"), f"{NE}{name}.geojson"], check=True)
    subprocess.run(["curl", "-sSfL", "-o", str(dest / "airports.csv"), AIRPORTS_URL], check=True)
    subprocess.run(["curl", "-sSfL", "-o", str(dest / f"{PLACES}.geojson"), f"{NE}{PLACES}.geojson"], check=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--download", type=Path, help="empty directory to download raw sources into")
    g.add_argument("--src", type=Path, help="directory holding already-downloaded raw sources")
    ap.add_argument("--detail-only", action="store_true", help="rebuild only the 1:10m detail tiles (d10/)")
    ap.add_argument("--places-only", action="store_true", help="rebuild only the city gazetteer (places.json)")
    a = ap.parse_args(argv)
    src = a.download or a.src
    if a.download:
        download(src)
    if a.places_only:
        print(f"{'places.json':14s} {write('places.json', build_places(src)) / 1024:8.1f} KB")
        return 0
    sizes = {} if a.detail_only else {
        "world.json": write("world.json", {
            "q": Q,
            "land": build_land(src),
            "lakes": build_lakes(src),
            "borders": build_lines(src, "ne_50m_admin_0_boundary_lines_land", 0.03),
            "admin1": build_lines(src, "ne_50m_admin_1_states_provinces_lines", 0.03,
                                  keep=lambda p: p.get("ADM0_A3") in ADMIN1_COUNTRIES),
        }),
        "regions.json": write("regions.json", {"q": Q, "countries": build_countries(src), "states": build_states(src)}),
        "airports.json": write("airports.json", build_airports(src)),
        "places.json": write("places.json", build_places(src)),
    }
    detail = build_detail(src)
    d10 = OUT / "d10"
    if d10.exists():
        for old in d10.glob("*.json"):
            old.unlink()
    for (cx, cy), t in sorted(detail.items()):
        sizes[f"d10/{cx}_{cy}.json"] = write(f"d10/{cx}_{cy}.json", {"q": Q10, **{k: v for k, v in t.items() if v}})
    sizes["d10/index.json"] = write("d10/index.json", {"cell": CELL, "q": Q10, "tiles": [f"{cx}_{cy}" for cx, cy in sorted(detail)]})
    d10_total = sum(v for k, v in sizes.items() if k.startswith("d10/"))
    print(f"{'d10 tiles':14s} {len(detail):8d} files {d10_total / 1024:8.1f} KB")
    for k, v in sizes.items():
        if k.startswith("d10/"):
            continue
        print(f"{k:14s} {v / 1024:8.1f} KB")
    print(f"{'total':14s} {sum(sizes.values()) / 1024:8.1f} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
