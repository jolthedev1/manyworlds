"""Openverse (https://api.openverse.org/v1/): one search across ~800M openly licensed images, anonymous.

Search: GET /v1/images/?q=..&license_type=commercial,modification&page_size=N. Anonymous by default (tight
rate limits). With OPENVERSE_CLIENT_ID and OPENVERSE_CLIENT_SECRET (free registration) the source mints a
client-credentials token itself and renews it before it expires; the token is sent to the Openverse API
only, never to the upstream hosts the files come from. Only licences that
allow commercial use AND modification are requested: CC0, PDM, CC BY, CC BY-SA.
Openverse is an aggregator: its licence field is the upstream's metadata, not a cross-check, so every
hit is a *lead* until the landing page (foreign_landing_url) is checked. Files are served by the
upstream host (often live.staticflickr.com, upload.wikimedia.org), which must be allowlisted.
"""

from __future__ import annotations

import os
import threading
import time

from ...schemas.ledger import LicenseType
from ..models import LicenseStatus, MediaKind, SourceCandidate
from .base import MediaSource

API = "https://api.openverse.org/v1/images/"
TOKEN_URL = "https://api.openverse.org/v1/auth_tokens/token/"
TERMS = "https://docs.openverse.org/terms_of_service.html"
LICENSES = {"cc0": LicenseType.cc0, "pdm": LicenseType.public_domain, "by": LicenseType.cc_by,
            "by-sa": LicenseType.cc_by_sa}


def attribution(r: dict) -> str:
    lic = f"CC {r.get('license', '').upper()} {r.get('license_version') or ''}".strip()
    return f"\"{r.get('title') or 'Untitled'}\" by {r.get('creator') or 'unknown'}, {lic}, via {r.get('source') or 'Openverse'}"


class OpenverseSource(MediaSource):
    name = "openverse"
    max_queries = 2  # tight anonymous rate limit (registered clients get 4)
    free = True
    kinds = (MediaKind.photo,)
    terms_url = TERMS

    def __init__(self, client_id: str | None = None, client_secret: str | None = None):
        self.client_id = client_id or os.environ.get("OPENVERSE_CLIENT_ID")
        self.client_secret = client_secret or os.environ.get("OPENVERSE_CLIENT_SECRET")
        self._token: tuple[str, float] | None = None
        self._lock = threading.Lock()
        if self.client_id and self.client_secret:
            self.max_queries = 4

    def _auth(self, http) -> dict:
        """Bearer header for the Openverse API (registered clients), minted and renewed here; {} if anonymous."""
        if not (self.client_id and self.client_secret) or not hasattr(http, "post_form"):
            return {}
        with self._lock:
            if self._token is None or self._token[1] - time.time() < 300:
                d = http.post_form(TOKEN_URL, {"grant_type": "client_credentials", "client_id": self.client_id,
                                               "client_secret": self.client_secret})
                self._token = (d["access_token"], time.time() + float(d.get("expires_in", 3600)))
            return {"Authorization": f"Bearer {self._token[0]}"}

    def search(self, http, query: str, kind: MediaKind, limit: int = 8) -> list[SourceCandidate]:
        if kind != MediaKind.photo:
            return []
        try:
            auth = self._auth(http)
        except Exception:  # noqa: BLE001 - a failed token mint falls back to anonymous search
            auth = {}
        data = http.get_json(API, {"q": query, "license_type": "commercial,modification",
                                   "page_size": str(max(1, min(limit * 2, 50))), "mature": "false"},
                             headers=auth or None)
        out = [c for r in data.get("results") or [] if (c := self._candidate(r, query))]
        return out[:limit]

    def _candidate(self, r: dict, query: str) -> SourceCandidate | None:
        lt = LICENSES.get((r.get("license") or "").lower())
        if lt is None or not r.get("url"):
            return None  # NC/ND or unknown: never offered
        attr = attribution(r) if lt in (LicenseType.cc_by, LicenseType.cc_by_sa) else None
        restrictions = ["share-alike: our derivative must carry CC BY-SA"] if lt == LicenseType.cc_by_sa else []
        return SourceCandidate(
            provider=self.name, provider_id=r["id"], kind=MediaKind.photo, title=r.get("title") or "",
            tags=[t["name"] for t in (r.get("tags") or []) if t.get("name") and t.get("accuracy") in (None,)][:20],
            page_url=r.get("foreign_landing_url") or r["url"], preview_url=r.get("thumbnail"), download_url=r["url"],
            width=r.get("width"), height=r.get("height"), creator=r.get("creator"), creator_url=r.get("creator_url"),
            license_type=lt, license_name=f"{r.get('license')} {r.get('license_version') or ''}".strip(),
            license_url=r.get("license_url"), terms_url=TERMS, license_status=LicenseStatus.lead,
            license_note=f"aggregated from {r.get('source')}; verify the licence on the landing page before publishing",
            attribution_text=attr, restrictions=restrictions, query=query,
            extra={"upstream": r.get("source"), "provider_upstream": r.get("provider")})
