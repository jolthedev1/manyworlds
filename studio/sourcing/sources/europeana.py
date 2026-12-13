"""Europeana (https://api.europeana.eu/record/v2/search.json): European museums, archives and libraries.

Key: an account API key sent as the `X-Api-Key` header (the `wskey` query parameter is deprecated), so the
environment's proxy injects it; nothing is held here. reusability=open keeps only PD mark, CC0, CC BY and
CC BY-SA items; we still map each item's own `rights` URL and drop anything else. The rights statement is
the providing institution's: a lead until a person checks it on the item page (guid).
"""

from __future__ import annotations

import os

from ...schemas.ledger import LicenseType
from ..models import LicenseStatus, MediaKind, SourceCandidate
from .base import MediaSource, SourceUnavailable

API = "https://api.europeana.eu/record/v2/search.json"
TERMS = "https://www.europeana.eu/en/rights"


def license_for(url: str) -> LicenseType | None:
    u = url.lower()
    if "publicdomain/mark" in u:
        return LicenseType.public_domain
    if "publicdomain/zero" in u:
        return LicenseType.cc0
    if "/licenses/by-sa/" in u:
        return LicenseType.cc_by_sa
    if "/licenses/by/" in u:
        return LicenseType.cc_by
    return None  # NC, ND, in-copyright or rightsstatements.org: never offered


def _first(v) -> str:
    return (v[0] if isinstance(v, list) and v else v) or ""


class EuropeanaSource(MediaSource):
    name = "europeana"
    free = True
    kinds = (MediaKind.photo, MediaKind.video)
    terms_url = TERMS

    def __init__(self):
        if os.environ.get("STUDIO_EUROPEANA") != "1":
            raise SourceUnavailable("europeana: set STUDIO_EUROPEANA=1 once its API key is saved as a network "
                                    "secret for api.europeana.eu (X-Api-Key header)")

    def search(self, http, query: str, kind: MediaKind, limit: int = 8) -> list[SourceCandidate]:
        params = {"query": query, "reusability": "open", "media": "true", "thumbnail": "true",
                  "qf": f"TYPE:{'VIDEO' if kind == MediaKind.video else 'IMAGE'}", "rows": str(min(limit * 2, 100)),
                  "profile": "rich"}
        data = http.get_json(API, params)
        out = [c for it in data.get("items") or [] if (c := self._candidate(it, kind, query))]
        return out[:limit]

    def _candidate(self, it: dict, kind: MediaKind, query: str) -> SourceCandidate | None:
        rights = _first(it.get("rights"))
        lt = license_for(rights)
        file = _first(it.get("edmIsShownBy"))
        if lt is None or not file:
            return None
        provider = _first(it.get("dataProvider")) or _first(it.get("provider"))
        title = _first(it.get("title"))
        attr = f"\"{title}\", {provider}, via Europeana ({rights})" if lt in (LicenseType.cc_by, LicenseType.cc_by_sa) else None
        return SourceCandidate(
            provider=self.name, provider_id=it["id"], kind=kind, title=title,
            description=_first(it.get("dcDescription"))[:500],
            page_url=it.get("guid") or f"https://www.europeana.eu/item{it['id']}", preview_url=_first(it.get("edmPreview")),
            download_url=file, date=_first(it.get("year")), creator=_first(it.get("dcCreator")) or None,
            license_type=lt, license_name=rights, license_url=rights, terms_url=TERMS, license_status=LicenseStatus.lead,
            license_note=f"rights statement from {provider}; confirm on the item page", attribution_text=attr,
            restrictions=["share-alike"] if lt == LicenseType.cc_by_sa else [], query=query,
            extra={"data_provider": provider, "country": _first(it.get("country"))})
