"""Airport lookup and map views for the geographic `route_map` graphic.

The table is the renderer's own bundled asset (renderer/public/geo/airports.json, built from
OurAirports, public domain, by scripts/build_geo_assets.py), so the studio validates exactly the
codes the renderer can draw.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

GEO_DIR = Path(__file__).resolve().parent.parent / "renderer" / "public" / "geo"

# Named map views (lon_west, lat_south, lon_east, lat_north); mirrors VIEW_PRESETS in
# renderer/src/kit/geo/projection.ts. "world" is centred on the network by the renderer.
VIEW_PRESETS: dict[str, tuple[float, float, float, float]] = {
    "world": (-180, -56, 180, 80),
    "conus": (-125, 24, -66.5, 49.5),
    "usa": (-125, 24, -66.5, 49.5),
    "north_america": (-140, 12, -52, 62),
    "north_atlantic": (-110, 20, 30, 62),
    "europe": (-12, 35, 35, 61),
    "east_asia": (95, 15, 150, 50),
    "pacific": (120, -15, 250, 60),
    "south_america": (-85, -56, -33, 13),
    "middle_east": (25, 12, 63, 42),
    "africa": (-20, -36, 53, 38),
    "oceania": (110, -48, 180, -8),
}


class Airport(NamedTuple):
    code: str
    lat: float
    lon: float
    name: str
    city: str
    country: str
    large: bool


@lru_cache(maxsize=1)
def _airports() -> dict[str, list]:
    path = GEO_DIR / "airports.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def airport(code: str) -> Airport | None:
    """A large or medium scheduled-service airport by IATA code (case-insensitive), or None."""
    row = _airports().get(str(code).strip().upper())
    if not row:
        return None
    lat, lon, name, city, country, kind = row
    return Airport(str(code).strip().upper(), lat, lon, name, city, country, kind == "L")


def is_airport_code(ref: str) -> bool:
    return airport(ref) is not None


@lru_cache(maxsize=1)
def region_codes() -> frozenset[str]:
    """Country (ISO A2/A3) and sub-national (ISO 3166-2, e.g. US-TX) codes the map can tint."""
    path = GEO_DIR / "regions.json"
    if not path.exists():
        return frozenset()
    data = json.loads(path.read_text(encoding="utf-8"))
    return frozenset(c.upper() for r in data["countries"] + data["states"] for c in r["c"])
