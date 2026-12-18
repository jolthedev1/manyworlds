#!/usr/bin/env python3
"""Build the bundled geodata for the `route_map` graphic (renderer/public/geo/).

Sources (both public domain):
  * Natural Earth 1:50m vectors, https://github.com/nvkelso/natural-earth-vector
    ("Natural Earth is public domain. No permission is needed to use it.")
  * OurAirports, https://github.com/davidmegginson/ourairports-data (public domain)

Usage:
  python scripts/build_geo_assets.py --download DIR     # fetch raw files into an empty DIR, then build
  python scripts/build_geo_assets.py --src DIR          # build from files already in DIR

The raw downloads are treated as data only: parsed with json/csv, never executed.
Geometry is simplified with Douglas-Peucker (pure Python; no shapely needed), quantised to
0.01 degree and delta-encoded, so the bundle stays well under 1.5 MB.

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
Q = 100  # quantisation: hundredths of a degree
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


def write(name: str, obj) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    data = json.dumps(obj, separators=(",", ":"), ensure_ascii=False)
    (OUT / name).write_text(data, encoding="utf-8")
    return len(data.encode("utf-8"))


def download(dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for name in NE_FILES:
        subprocess.run(["curl", "-sSfL", "-o", str(dest / f"{name}.geojson"), f"{NE}{name}.geojson"], check=True)
    subprocess.run(["curl", "-sSfL", "-o", str(dest / "airports.csv"), AIRPORTS_URL], check=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--download", type=Path, help="empty directory to download raw sources into")
    g.add_argument("--src", type=Path, help="directory holding already-downloaded raw sources")
    a = ap.parse_args(argv)
    src = a.download or a.src
    if a.download:
        download(src)
    sizes = {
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
    }
    for k, v in sizes.items():
        print(f"{k:14s} {v / 1024:8.1f} KB")
    print(f"{'total':14s} {sum(sizes.values()) / 1024:8.1f} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
