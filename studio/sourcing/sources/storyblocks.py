"""Storyblocks API (lane A of docs/research/MEDIA_ACCESS_ARCHITECTURE.md).

Not the Storyblocks MCP: that is for Claude/ChatGPT sessions (lane B, studio.sourcing.brokered).

Auth is an HMAC over the URL path, keyed with the private key + EXPIRES, carried in the query string.
The environment's proxy injects headers, so it can't make this signature, and the private key must
never live in this runtime, its env vars or files. So every call goes to a signing relay WE own
(tools/storyblocks_relay.py, deployed on the owner's infrastructure with the key in its secret store):
we send `Authorization: Bearer <relay token>` (proxy-injected, never seen here); the relay adds
APIKEY/EXPIRES/HMAC and forwards to api.storyblocks.com.

Gates (all required): STUDIO_ALLOW_PAID_SOURCES=1, STORYBLOCKS_RELAY_URL, STORYBLOCKS_PROJECT_ID,
STORYBLOCKS_USER_ID (our own non-personal ids: one user id per channel; never a name or email).

Search is free and unlimited. resolve_download() is the licensed download event: called only for a clip
that is placed in a cut (the agent downloads per placed shot), never to pre-harvest. Its URL expires in
~30 minutes and is never cached. Response field names follow open-source clients of the v2 API
[secondary]; check them against the official docs with the test keys before relying on them.
"""

from __future__ import annotations

import hashlib
import hmac
import os

from ...schemas.ledger import LicenseType
from ..models import LicenseStatus, MediaKind, SourceCandidate
from .base import MediaSource, SourceUnavailable

TERMS = "https://www.storyblocks.com/license/business-license"
NOTE = ("Storyblocks Business licence via the API (plan as contracted). No ML/AI training use; no stockpiling: "
        "download only clips used. Check is_editorial (no ads/brands) and talent releases per clip.")
PATHS = {MediaKind.video: "/api/v2/videos", MediaKind.photo: "/api/v2/images"}


def hmac_sign(private_key: str, expires: int, path: str) -> str:
    """Reference signature for the relay: hex HMAC-SHA256, key = private key + EXPIRES, message = URL path."""
    return hmac.new((private_key + str(expires)).encode(), path.encode(), hashlib.sha256).hexdigest()


class StoryblocksApiSource(MediaSource):
    name = "storyblocks"
    catalog = "stock"
    free = False
    kinds = (MediaKind.video, MediaKind.photo)
    terms_url = TERMS

    def __init__(self):
        need = {k: os.environ.get(k) for k in ("STORYBLOCKS_RELAY_URL", "STORYBLOCKS_PROJECT_ID", "STORYBLOCKS_USER_ID")}
        if os.environ.get("STUDIO_ALLOW_PAID_SOURCES") != "1" or not all(need.values()):
            missing = [k for k, v in need.items() if not v]
            raise SourceUnavailable("storyblocks: paid source; needs STUDIO_ALLOW_PAID_SOURCES=1 and "
                                    f"{', '.join(missing) or 'an approved plan'} (see OWNER_ACTIONS)")
        self.base = need["STORYBLOCKS_RELAY_URL"].rstrip("/")
        self.ids = {"project_id": need["STORYBLOCKS_PROJECT_ID"], "user_id": need["STORYBLOCKS_USER_ID"]}

    def search(self, http, query: str, kind: MediaKind, limit: int = 8) -> list[SourceCandidate]:
        params = {"keywords": query, "results_per_page": min(limit, 250), "extended": 1, **self.ids}
        if kind == MediaKind.video:
            params |= {"content_type": "footage", "quality": "HD"}
        body = http.get_json(self.base + PATHS[kind] + "/search", params=params)
        return [self._candidate(r, kind, query) for r in (body.get("results") or [])[:limit]]

    def _candidate(self, r: dict, kind: MediaKind, query: str) -> SourceCandidate:
        sid = str(r.get("id"))
        restrictions = (["editorial use only: no ads or brand content"] if r.get("is_editorial") else []) + \
                       ([] if r.get("has_talent_released", True) else ["people shown without a talent release"])
        preview = r.get("thumbnail_url") or (r.get("preview_urls") or {}).get("_480p")
        return SourceCandidate(
            provider=self.name, provider_id=sid, kind=kind, title=r.get("title", ""),
            tags=list(r.get("keywords") or [])[:30], query=query,
            page_url=r.get("details_url") or f"https://www.storyblocks.com/video/stock/{sid}",
            preview_url=preview, duration=r.get("duration"),
            license_type=LicenseType.stock_subscription, license_name="Storyblocks Business licence (API)",
            license_url=TERMS, terms_url=TERMS, license_status=LicenseStatus.confirmed, license_note=NOTE,
            restrictions=restrictions, extra={"stock_item_id": sid})

    def resolve_download(self, http, c: SourceCandidate) -> str:
        """The licensed download event (counts against the plan). Call only for a placed shot."""
        body = http.get_json(f"{self.base}{PATHS[c.kind]}/stock-item/download/{c.extra.get('stock_item_id', c.provider_id)}",
                             params=self.ids)
        urls = {k: v for k, v in body.items() if isinstance(v, str) and v.startswith("http")}
        pick = next((urls[k] for k in ("MP4_HD", "MP4_1080P", "_1080p", "JPG", "url") if k in urls), None)
        if not pick and urls:
            pick = next(iter(urls.values()))
        if not pick:
            raise ValueError(f"{c.key}: download response had no file URL")
        return pick
