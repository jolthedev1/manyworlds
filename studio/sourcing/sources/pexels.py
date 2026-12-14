"""Pexels (https://www.pexels.com/api/documentation/).

Key: PEXELS_API_KEY, sent as the `Authorization` header with no prefix.
Photos: GET https://api.pexels.com/v1/search   Videos: GET https://api.pexels.com/videos/search
Every item is under the Pexels License (free to use, no attribution required), so the licence
is confirmed by the platform itself. The licence forbids selling unaltered copies, implying
endorsement by people/brands shown, and showing identifiable people in a bad light.
"""

from __future__ import annotations

import os

from ...schemas.ledger import LicenseType
from ..models import LicenseStatus, MediaKind, SourceCandidate
from .base import MediaSource, SourceUnavailable

API = "https://api.pexels.com"
TERMS = "https://www.pexels.com/license/"
NOTE = ("Pexels License: free for commercial use, no attribution required. Not allowed: selling "
        "unaltered copies, implying endorsement by people or brands shown, showing identifiable "
        "people in an offensive or bad light.")
MAX_VIDEO_WIDTH = 1920


def pick_video_file(files: list[dict], max_width: int = MAX_VIDEO_WIDTH) -> dict | None:
    """The widest mp4 rendition that is at most max_width wide (HD), else the narrowest mp4."""
    mp4 = [f for f in files if (f.get("file_type") or "").endswith("mp4") and f.get("link")]
    if not mp4:
        return None
    fit = [f for f in mp4 if (f.get("width") or 0) <= max_width]
    if fit:
        return max(fit, key=lambda f: ((f.get("width") or 0), f.get("quality") == "hd"))
    return min(mp4, key=lambda f: f.get("width") or 10**9)


def preview_640(src: dict) -> str | None:
    """A 640px-wide rendition: Pexels images take the same resize params its src URLs use."""
    if src.get("original"):
        return src["original"].split("?")[0] + "?auto=compress&cs=tinysrgb&w=640"
    return src.get("medium") or src.get("small")


class PexelsSource(MediaSource):
    name = "pexels"
    catalog = "stock"
    free = True
    kinds = (MediaKind.photo, MediaKind.video)
    terms_url = TERMS

    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or os.environ.get("PEXELS_API_KEY")
        if not self.api_key:
            raise SourceUnavailable("pexels: PEXELS_API_KEY not set (free key: https://www.pexels.com/api/)")

    def headers(self) -> dict:
        return {"Authorization": self.api_key}

    def _licence(self) -> dict:
        return dict(license_type=LicenseType.free_stock, license_name="Pexels License", license_url=TERMS,
                    terms_url=TERMS, license_status=LicenseStatus.confirmed, license_note=NOTE,
                    attribution_text=None)

    def search(self, http, query: str, kind: MediaKind, limit: int = 8) -> list[SourceCandidate]:
        params = {"query": query, "orientation": "landscape", "per_page": max(1, min(limit, 80)), "page": 1}
        if kind == MediaKind.video:
            data = http.get_json(f"{API}/videos/search", params, self.headers())
            return [c for c in (self._video(v, query) for v in data.get("videos", [])[:limit]) if c]
        data = http.get_json(f"{API}/v1/search", params, self.headers())
        return [self._photo(p, query) for p in data.get("photos", [])[:limit]]

    def _photo(self, p: dict, query: str) -> SourceCandidate:
        src = p.get("src") or {}
        name = p.get("photographer") or None
        return SourceCandidate(
            provider=self.name, provider_id=str(p["id"]), kind=MediaKind.photo,
            title=p.get("alt") or "", description=p.get("alt") or "", page_url=p.get("url") or "",
            preview_url=preview_640(src),
            download_url=src.get("original") or src.get("large2x"),
            width=p.get("width"), height=p.get("height"), creator=name, creator_url=p.get("photographer_url"),
            query=query, extra={"src": src, "avg_color": p.get("avg_color")}, **self._licence())

    def _video(self, v: dict, query: str) -> SourceCandidate | None:
        f = pick_video_file(v.get("video_files") or [])
        if not f:
            return None
        user = v.get("user") or {}
        # Pexels video search has no title: the page slug carries the description.
        slug = (v.get("url") or "").rstrip("/").rsplit("/", 1)[-1]
        title = " ".join(w for w in slug.split("-") if not w.isdigit()).strip().capitalize()
        return SourceCandidate(
            provider=self.name, provider_id=str(v["id"]), kind=MediaKind.video,
            title=title, description=title, tags=list(v.get("tags") or []), page_url=v.get("url") or "",
            preview_url=v.get("image"), download_url=f["link"],
            width=f.get("width") or v.get("width"), height=f.get("height") or v.get("height"),
            duration=float(v["duration"]) if v.get("duration") is not None else None,
            creator=user.get("name"), creator_url=user.get("url"), query=query,
            extra={"source_width": v.get("width"), "source_height": v.get("height"), "fps": f.get("fps"),
                   "quality": f.get("quality"), "file_id": f.get("id")},
            **self._licence())
