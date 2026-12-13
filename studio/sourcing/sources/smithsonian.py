"""Smithsonian Open Access (https://www.si.edu/openaccess/devtools), CC0 images only.

Search: GET https://api.si.edu/openaccess/api/v1.0/search?q=<query AND filters>&rows=N
The api.data.gov key goes in the X-Api-Key header. In the cloud environment the network proxy
injects it, so SMITHSONIAN_API_KEY may hold any placeholder there; locally it holds the real key.
Each row: id, title, content.descriptiveNonRepeating (record_link, unit_code, data_source,
online_media.media[] with usage.access, width/height, resources[] with "High-resolution JPEG"),
content.indexedStructured.date, content.freetext.notes. Media files are served from ids.si.edu.

Only media marked usage.access == "CC0" is returned. Objects can still show trademarks (airline
logos on a timetable) or identifiable people: flagged from the text as restrictions.
Verified live 2026-12-13.
"""

from __future__ import annotations

import os
import re

from ...schemas.ledger import LicenseType
from ..models import LicenseStatus, MediaKind, SourceCandidate
from .base import MediaSource, SourceUnavailable

SEARCH = "https://api.si.edu/openaccess/api/v1.0/search"
TERMS = "https://www.si.edu/openaccess/faq"
CC0 = "https://creativecommons.org/publicdomain/zero/1.0/"
TRADEMARK = re.compile(r"\b(airlines?|airways|logo|brand|trademark|advertis\w*|poster|label|packag\w*)\b", re.I)
PEOPLE = re.compile(r"\b(portrait|photograph of|man|woman|men|women|people|crowd|child|children)\b", re.I)


def _first(xs):
    return xs[0] if isinstance(xs, list) and xs else xs


class SmithsonianSource(MediaSource):
    name = "smithsonian"
    free = True
    kinds = (MediaKind.photo,)
    terms_url = TERMS

    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or os.environ.get("SMITHSONIAN_API_KEY")
        if not self.api_key:
            raise SourceUnavailable("smithsonian: SMITHSONIAN_API_KEY not set (free key: https://api.data.gov/signup/; "
                                    "in the cloud environment set it to 'proxy-injected')")

    def headers(self) -> dict:
        return {"X-Api-Key": self.api_key}

    def search(self, http, query: str, kind: MediaKind, limit: int = 8) -> list[SourceCandidate]:
        if kind != MediaKind.photo:
            return []
        # the API ORs bare words; require each one so a two-word query doesn't match plant specimens
        words = [w for w in re.findall(r"[\w'-]+", query) if w.upper() not in ("AND", "OR", "NOT")]
        q = f'({" AND ".join(words) or query}) AND online_media_type:"Images" AND media_usage:"CC0"'
        data = http.get_json(SEARCH, {"q": q, "rows": str(max(1, min(limit * 2, 100)))}, headers=self.headers())
        out = []
        for row in ((data.get("response") or {}).get("rows") or []):
            c = self._candidate(row, query)
            if c:
                out.append(c)
            if len(out) >= limit:
                break
        return out

    def _candidate(self, row: dict, query: str) -> SourceCandidate | None:
        content = row.get("content") or {}
        dn = content.get("descriptiveNonRepeating") or {}
        media = [m for m in ((dn.get("online_media") or {}).get("media") or [])
                 if m.get("type") == "Images" and (m.get("usage") or {}).get("access") == "CC0"]
        if not media:
            return None
        m = media[0]
        res = {r.get("label"): r for r in m.get("resources") or []}
        hi = res.get("High-resolution JPEG") or res.get("Screen Image")
        if not hi or not hi.get("url"):
            return None
        free = content.get("freetext") or {}
        notes = " ".join(n.get("content", "") for n in free.get("notes") or [])
        title = row.get("title") or dn.get("title", {}).get("content", "")
        text = f"{title} {notes} {m.get('extDescrAccessibility', '')}"
        restrictions = (["trademark"] if TRADEMARK.search(text) else []) + \
                       (["identifiable people"] if PEOPLE.search(text) else [])
        unit = dn.get("data_source") or dn.get("unit_code") or "Smithsonian"
        date = _first((content.get("indexedStructured") or {}).get("date"))
        return SourceCandidate(
            provider=self.name, provider_id=row.get("id") or m.get("idsId"), kind=MediaKind.photo, title=title,
            description=notes[:2000], tags=[t for t in [unit, date] if t],
            page_url=dn.get("record_link") or dn.get("guid") or f"https://collections.si.edu/search?q={m.get('idsId')}",
            preview_url=(res.get("Screen Image") or {}).get("url") or m.get("thumbnail"),
            download_url=hi["url"], width=hi.get("width") or m.get("width"), height=hi.get("height") or m.get("height"),
            date=str(date) if date else None, creator=unit, license_type=LicenseType.cc0, license_name="CC0 1.0",
            license_url=CC0, terms_url=TERMS, license_status=LicenseStatus.confirmed,
            license_note="Smithsonian Open Access: media usage marked CC0 in the API record"
                         + (f"; flagged: {', '.join(restrictions)}" if restrictions else ""),
            attribution_text=f"Courtesy of the {unit}, Smithsonian (CC0)", restrictions=restrictions, query=query,
            extra={"ids_id": m.get("idsId"), "unit": dn.get("unit_code")})
