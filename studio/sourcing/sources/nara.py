"""US National Archives Catalog API v2 (https://catalog.archives.gov/api/v2/, docs:
github.com/usnationalarchives/Catalog-API). Federal records: newsreels, agency films, photographs.

Key: `x-api-key` header (request from Catalog_API@nara.gov; 10,000 queries/month), injected by the proxy.
Most federal records are public domain, but donated collections can carry rights: only records whose
useRestriction status is "Unrestricted" are offered, and still as a *lead* (a person confirms).
Response field names follow the v2 record format (naId, title, digitalObjects[objectUrl, objectType],
productionDates, useRestriction); verify against a live response once the key exists.
"""

from __future__ import annotations

import os

from ...schemas.ledger import LicenseType
from ..models import LicenseStatus, MediaKind, SourceCandidate
from .base import MediaSource, SourceUnavailable

API = "https://catalog.archives.gov/api/v2/records/search"
TERMS = "https://www.archives.gov/research/order/order-online"  # NARA reproduction/rights guidance
WANT = {MediaKind.photo: ("image", "jpg", "jpeg", "tif"), MediaKind.video: ("video", "mp4", "mov")}


class NaraSource(MediaSource):
    name = "nara"
    free = True
    kinds = (MediaKind.photo, MediaKind.video)
    terms_url = TERMS

    def __init__(self):
        if os.environ.get("STUDIO_NARA") != "1":
            raise SourceUnavailable("nara: set STUDIO_NARA=1 once its API key is saved as a network secret for "
                                    "catalog.archives.gov (x-api-key header)")

    def search(self, http, query: str, kind: MediaKind, limit: int = 8) -> list[SourceCandidate]:
        data = http.get_json(API, {"q": query, "availableOnline": "true", "limit": str(min(limit * 3, 100)),
                                   "typeOfMaterials": "Moving Images" if kind == MediaKind.video else "Photographs and other Graphic Materials"})
        hits = (((data.get("body") or data).get("hits") or {}).get("hits")) or []
        out = [c for h in hits if (c := self._candidate((h.get("_source") or {}).get("record") or {}, kind, query))]
        return out[:limit]

    def _candidate(self, rec: dict, kind: MediaKind, query: str) -> SourceCandidate | None:
        status = ((rec.get("useRestriction") or {}).get("status") or "").lower()
        if status and status != "unrestricted":
            return None
        objs = [o for o in rec.get("digitalObjects") or []
                if any(w in f"{o.get('objectType', '')} {o.get('objectFilename', '')}".lower() for w in WANT[kind])]
        if not rec.get("naId") or not objs:
            return None
        o = objs[0]
        year = next((str(d.get("year")) for d in rec.get("productionDates") or [] if d.get("year")), None)
        return SourceCandidate(
            provider=self.name, provider_id=str(rec["naId"]), kind=kind, title=rec.get("title") or "",
            description=(rec.get("scopeAndContentNote") or "")[:500], page_url=f"https://catalog.archives.gov/id/{rec['naId']}",
            preview_url=o.get("objectUrl") if kind == MediaKind.photo else None, download_url=o.get("objectUrl"),
            date=year, license_type=LicenseType.public_domain, license_name="US federal record (public domain unless noted)",
            terms_url=TERMS, license_status=LicenseStatus.lead,
            license_note="federal records are generally public domain; donated material may not be: check the record",
            restrictions=[] if status == "unrestricted" else ["use restriction not stated: check the record"], query=query,
            extra={"object_type": o.get("objectType")})
