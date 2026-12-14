"""Pixabay (https://pixabay.com/api/docs/).

Key: PIXABAY_API_KEY, sent as the `key` query param (excluded from cassette keys).
Photos: GET https://pixabay.com/api/   Videos: GET https://pixabay.com/api/videos/
Every item is under the Pixabay Content License. API terms: cache search results for 24h, and
don't hotlink permanently (download the file). per_page must be 3..200.
"""

from __future__ import annotations

import os

from ...schemas.ledger import LicenseType
from ..models import LicenseStatus, MediaKind, SourceCandidate
from .base import MediaSource, SourceUnavailable

API = "https://pixabay.com/api/"
TERMS = "https://pixabay.com/service/license-summary/"
NOTE = ("Pixabay Content License: free for commercial use, no attribution required. Not allowed: "
        "selling or distributing unaltered copies (incl. as stock/wallpaper), implying endorsement, "
        "using identifiable people/brands/logos in a misleading or offensive way.")
VIDEO_ORDER = ("large", "medium", "small", "tiny")  # large is usually 1920 wide (3840 for 4K sources)


def pick_video(videos: dict, max_width: int = 1920) -> tuple[str, dict] | None:
    have = [(n, videos[n]) for n in VIDEO_ORDER if (videos.get(n) or {}).get("url")]
    for n, v in have:
        if (v.get("width") or 0) <= max_width:
            return n, v
    return have[-1] if have else None


class PixabaySource(MediaSource):
    name = "pixabay"
    catalog = "stock"
    free = True
    kinds = (MediaKind.photo, MediaKind.video)
    terms_url = TERMS

    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or os.environ.get("PIXABAY_API_KEY")
        if not self.api_key:
            raise SourceUnavailable("pixabay: PIXABAY_API_KEY not set (free key: https://pixabay.com/api/docs/)")

    def _licence(self) -> dict:
        return dict(license_type=LicenseType.free_stock, license_name="Pixabay Content License", license_url=TERMS,
                    terms_url=TERMS, license_status=LicenseStatus.confirmed, license_note=NOTE,
                    attribution_text=None)

    def search(self, http, query: str, kind: MediaKind, limit: int = 8) -> list[SourceCandidate]:
        params = {"key": self.api_key, "q": query[:100], "safesearch": "true", "per_page": max(3, min(limit, 200)),
                  "page": 1}
        if kind == MediaKind.video:
            params["video_type"] = "film"
            data = http.get_json(API + "videos/", params)
            return [c for c in (self._video(h, query) for h in data.get("hits", [])[:limit]) if c]
        params.update(image_type="photo", orientation="horizontal")
        data = http.get_json(API, params)
        return [self._photo(h, query) for h in data.get("hits", [])[:limit]]

    @staticmethod
    def _tags(h: dict) -> list[str]:
        return [t.strip() for t in (h.get("tags") or "").split(",") if t.strip()]

    def _user(self, h: dict) -> tuple[str | None, str | None]:
        user = h.get("user")
        url = f"https://pixabay.com/users/{user}-{h['user_id']}/" if user and h.get("user_id") else None
        return user, url

    def _photo(self, h: dict, query: str) -> SourceCandidate:
        tags = self._tags(h)
        user, user_url = self._user(h)
        return SourceCandidate(
            provider=self.name, provider_id=str(h["id"]), kind=MediaKind.photo,
            title=", ".join(tags), description=", ".join(tags), tags=tags, page_url=h.get("pageURL") or "",
            preview_url=h.get("webformatURL"),  # 640px max side
            download_url=h.get("largeImageURL"),  # 1280px max side; full size needs full API access
            width=h.get("imageWidth"), height=h.get("imageHeight"), creator=user, creator_url=user_url,
            query=query, extra={"webformat": [h.get("webformatWidth"), h.get("webformatHeight")]}, **self._licence())

    def _video(self, h: dict, query: str) -> SourceCandidate | None:
        picked = pick_video(h.get("videos") or {})
        if not picked:
            return None
        name, v = picked
        tags = self._tags(h)
        user, user_url = self._user(h)
        thumbs = [(h.get("videos") or {}).get(n, {}).get("thumbnail") for n in ("small", "tiny", "medium", "large")]  # small ~640 wide
        return SourceCandidate(
            provider=self.name, provider_id=str(h["id"]), kind=MediaKind.video,
            title=", ".join(tags), description=", ".join(tags), tags=tags, page_url=h.get("pageURL") or "",
            preview_url=next((t for t in thumbs if t), None), download_url=v["url"],
            width=v.get("width"), height=v.get("height"),
            duration=float(h["duration"]) if h.get("duration") is not None else None,
            creator=user, creator_url=user_url, query=query, extra={"rendition": name}, **self._licence())
