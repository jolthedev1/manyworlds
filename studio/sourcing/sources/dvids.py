"""DVIDS, the US Defense Visual Information Distribution Service (https://api.dvidshub.net/docs).

Contemporary US military and government imagery and video: ships, aircraft, logistics, disaster relief,
defence industry. DVIDS states API media are free for commercial use; no implied DoD endorsement; credit
the service member/unit. Items crediting non-government third parties are excluded.

Auth: the key is an `api_key` QUERY parameter, which the environment's proxy cannot inject and which must
not be stored here. So calls go to a relay we own that appends it (same pattern as the Storyblocks relay):
DVIDS_RELAY_URL. Gated until that exists. Field names follow the public docs [secondary]; verify live.
"""

from __future__ import annotations

import os
import re

from ...schemas.ledger import LicenseType
from ..models import LicenseStatus, MediaKind, SourceCandidate
from .base import MediaSource, SourceUnavailable

TERMS = "https://api.dvidshub.net/docs/tos"
GOV = re.compile(r"\b(u\.?s\.?|army|navy|air force|marine|coast guard|space force|national guard|dod|department of|"
                 r"fema|noaa|usace|nasa|sgt|spc|pfc|cpl|lt|capt|maj|col|petty officer|airman|seaman|mc\d)\b", re.I)


class DvidsSource(MediaSource):
    name = "dvids"
    free = True
    kinds = (MediaKind.photo, MediaKind.video)
    terms_url = TERMS

    def __init__(self):
        base = os.environ.get("DVIDS_RELAY_URL")
        if not base:
            raise SourceUnavailable("dvids: its key is a query parameter, so it needs DVIDS_RELAY_URL (a relay we own "
                                    "that appends api_key); see OWNER_ACTIONS")
        self.base = base.rstrip("/")

    def search(self, http, query: str, kind: MediaKind, limit: int = 8) -> list[SourceCandidate]:
        data = http.get_json(f"{self.base}/search", {"q": query, "type": "video" if kind == MediaKind.video else "image",
                                                      "max_results": str(min(limit * 2, 50)), "sort": "score"})
        out = [c for r in data.get("results") or [] if (c := self._candidate(r, kind, query))]
        return out[:limit]

    def _candidate(self, r: dict, kind: MediaKind, query: str) -> SourceCandidate | None:
        credits = r.get("credit") or []
        names = " ".join(c.get("name", "") + " " + c.get("unit_name", "") if isinstance(c, dict) else str(c) for c in credits)
        if names.strip() and not GOV.search(names):
            return None  # third-party credit: not a government work
        thumb = r.get("thumbnail")
        thumb = thumb.get("url") if isinstance(thumb, dict) else thumb
        return SourceCandidate(
            provider=self.name, provider_id=str(r.get("id")), kind=kind, title=r.get("title") or "",
            description=(r.get("description") or r.get("short_description") or "")[:500], page_url=r.get("url") or "",
            preview_url=thumb, date=r.get("date") or r.get("date_published"), creator=names.strip() or None,
            license_type=LicenseType.public_domain, license_name="US government work via DVIDS",
            terms_url=TERMS, license_status=LicenseStatus.lead,
            license_note="DVIDS: free for commercial use; no implied DoD endorsement; credit the unit",
            attribution_text=f"{names.strip() or 'DVIDS'} (DVIDS)", restrictions=["no implied endorsement by DoD"],
            query=query, extra={"asset_id": r.get("id")})

    def resolve_download(self, http, c: SourceCandidate) -> str:
        data = http.get_json(f"{self.base}/asset", {"id": c.extra.get("asset_id") or c.provider_id})
        res = data.get("results") or data
        files = res.get("files") or []
        if files:
            best = max(files, key=lambda f: (f.get("width") or 0) if (f.get("width") or 0) <= 1920 else -1)
            return best.get("src") or best.get("url")
        if res.get("image"):
            return res["image"]
        raise ValueError(f"{c.key}: no downloadable file in DVIDS asset response")
