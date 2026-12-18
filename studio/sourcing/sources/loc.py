"""Library of Congress photos (https://www.loc.gov/apis/json-and-yaml/), no key. Photos only.

Search: GET https://www.loc.gov/photos/?q=...&fo=json&c=N (fa= facets, at= trims the response).
Each result carries image_url renditions (#h=..&w=.. hints: 150px, 640px "r.jpg", 1024px "v.jpg")
and, for Prints & Photographs items, item.rights_advisory.
LOC does not license anything: "No known restrictions on publication" is the Library's own
rights advisory, which is a strong *lead* (public domain or rights released), never a licence a
person shouldn't double-check. Every other advisory ("Rights status not evaluated", "Publication
may be restricted", the HABS/HAER "No known restrictions on images made by the U.S. Government;
images copied from other sources may be restricted", ...) stays unconfirmed.
"""

from __future__ import annotations

import html
import re

from ...schemas.ledger import LicenseType
from ..models import LicenseStatus, MediaKind, SourceCandidate
from .base import MediaSource

SEARCH = "https://www.loc.gov/photos/"
TERMS = "https://www.loc.gov/legal/understanding-copyright/"
ACCEPT = "no known restrictions on publication"
FULL_FRAME_WIDTH = 1920
MASTER_MAX_BYTES = 60_000_000  # the agent's photo download cap
NOTE = "LOC rights advisory: verify (\"No known restrictions on publication\" is the Library's advisory, not a licence)"


def _size_hint(u: str) -> tuple[int, int]:
    m = dict(re.findall(r"([hw])=(\d+)", u.split("#", 1)[1])) if "#" in u else {}
    return int(m.get("w", 0)), int(m.get("h", 0))


def _first(v):
    if isinstance(v, list):
        return v[0] if v else None
    return v


def _https(u: str | None) -> str | None:
    if not u:
        return u
    u = "https:" + u if u.startswith("//") else u
    return re.sub(r"^http://", "https://", u)


def rights_text(d: dict) -> str:
    item = d.get("item") if isinstance(d.get("item"), dict) else {}
    parts = []
    for src in (item, d):
        for k in ("rights_advisory", "rights_information", "rights"):
            v = src.get(k)
            if isinstance(v, list):
                parts += [str(x) for x in v]
            elif v:
                parts.append(str(v))
    text = re.sub(r"<[^>]+>", " ", " ".join(parts))
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def _image_id(u: str | None) -> str | None:
    """'.../pnp/pplot/13800/13822/01738v.jpg' -> 'pplot/13800/13822/01738' (rendition suffix dropped)."""
    if not u:
        return None
    m = re.search(r"/pnp/(.+?/\d+)(?:_\d+px|[a-z])?\.(?:jpg|gif|tif)", u.split("#")[0])
    if m:
        return m.group(1)
    m = re.search(r"service:pnp:([^/]+)", u)
    return m.group(1).replace(":", "/") if m else None


def _own_group(data: dict, c: SourceCandidate) -> list[dict]:
    """The file group (all renditions of one image) that the candidate's preview/download shows; the first
    group when nothing matches."""
    groups = [[f for f in grp if isinstance(f, dict)] for res in data.get("resources") or []
              for grp in res.get("files") or [] if isinstance(grp, list)]
    if not groups:
        return []
    want = {i for i in (_image_id(c.download_url), _image_id(c.preview_url)) if i}
    for g in groups:
        if want & {_image_id(f.get("url")) for f in g}:
            return g
    return groups[0]


class LibraryOfCongressSource(MediaSource):
    name = "loc"
    max_queries = 2  # tight anonymous rate limit
    free = True
    kinds = (MediaKind.photo,)
    terms_url = TERMS

    def search(self, http, query: str, kind: MediaKind, limit: int = 8, dates: str | None = None) -> list[SourceCandidate]:
        """`dates` ("1955/1971") keeps items dated inside that span (loc.gov's own date filter)."""
        if kind != MediaKind.photo:
            return []
        params = {"q": query, "fo": "json", "c": str(max(1, min(limit, 100))),
                  "fa": "online-format:image|access-restricted:false", "at": "results,pagination"}
        if dates:
            params["dates"] = dates
        data = http.get_json(SEARCH, params)
        out = []
        for r in data.get("results") or []:
            c = self._candidate(r, query)
            if c:
                out.append(c)
        return out[:limit]

    def _licence(self, rights: str, repro: str | None) -> dict:
        low = rights.lower()
        # FSA/OWI and other government collections say it shorter: "No known restrictions. For information, see ..."
        # (HABS's "No known restrictions on images made by the U.S. Government; images copied ... may be restricted"
        # stays out)
        if ACCEPT in low or (re.search(r"\bno known restrictions\.", low) and "may be restricted" not in low):
            m = re.search(r"https?://\S+?(?=[\"\)\s]|$)", rights)
            credit = "Library of Congress, Prints & Photographs Division" + (f", {repro}" if repro else "")
            name = "No known restrictions on publication (LOC)" if ACCEPT in low else "No known restrictions (LOC)"
            return dict(license_type=LicenseType.public_domain, license_name=name,
                        license_url=_https(m.group(0)) if m else None, terms_url=TERMS,
                        license_status=LicenseStatus.lead, license_note=NOTE, attribution_text=credit)
        why = rights.strip()[:300] or "no rights information in the result"
        return dict(license_type=None, license_name="", license_url=None, terms_url=TERMS,
                    license_status=LicenseStatus.unconfirmed, license_note=f"LOC rights: {why}", attribution_text=None)

    def _candidate(self, r: dict, query: str) -> SourceCandidate | None:
        if r.get("access_restricted"):
            return None  # only a 150px thumbnail is served off-site
        imgs = [u for u in (r.get("image_url") or []) if u]
        if not imgs:
            return None
        sized = sorted(((_size_hint(u), u.split("#")[0]) for u in imgs), key=lambda x: x[0][0])
        preview = next((u for (w, h), u in sized if w >= 600), sized[-1][1])
        (w, h), full = sized[-1]
        item = r.get("item") if isinstance(r.get("item"), dict) else {}
        page = _https(r.get("url") or r.get("id") or "")
        repro = item.get("reproduction_number")
        desc = r.get("description")
        creator = _first(r.get("contributor") or item.get("contributor_names") or item.get("creators"))
        if isinstance(creator, dict):
            creator = creator.get("title") or creator.get("name")
        return SourceCandidate(
            provider=self.name, provider_id=(page or "").rstrip("/").rsplit("/", 1)[-1], kind=MediaKind.photo,
            title=(r.get("title") or "").strip(), description=" ".join(desc) if isinstance(desc, list) else (desc or ""),
            tags=[s for s in (r.get("subject") or []) if isinstance(s, str)][:30], page_url=page,
            preview_url=_https(preview), download_url=_https(full), width=w or None, height=h or None,
            date=r.get("date") or item.get("date"), creator=creator.title() if isinstance(creator, str) else None,
            query=query, extra={"item_url": page, "reproduction_number": repro},
            **self._licence(rights_text(r), repro))

    def item(self, http, item_url: str) -> SourceCandidate | None:
        """The candidate for one known item page (https://www.loc.gov/item/<id>/), e.g. a hand-picked pin."""
        if not item_url.startswith("http"):
            item_url = f"https://www.loc.gov/item/{item_url.strip('/')}/"
        data = http.get_json(item_url, {"fo": "json", "at": "item,resources"})
        r = dict(data.get("item") or {})
        if not r:
            return None
        r.setdefault("url", item_url)
        return self._candidate(r, item_url)

    def confirm_license(self, http, c: SourceCandidate) -> SourceCandidate:
        url = c.extra.get("item_url") or c.page_url
        data = http.get_json(url, {"fo": "json", "at": "item,resources"})
        item = data.get("item") or {}
        lic = self._licence(rights_text(data), item.get("reproduction_number"))
        upd = dict(lic)
        if lic["license_type"] is None:
            upd["license_note"] = "not confirmed: " + lic["license_note"]
        else:
            # The item record lists every rendition of every image; a set ("Photographs of the ... Courthouse")
            # has one file group per photo. Use only the group of the image this candidate shows.
            group = _own_group(data, c)
            files = [f for f in group if f.get("mimetype") == "image/jpeg" and f.get("url")]
            if files:
                best = max(files, key=lambda f: f.get("width") or 0)
                if (best.get("width") or 0) >= (c.width or 0):
                    upd.update(download_url=_https(best["url"]), width=best.get("width") or c.width,
                               height=best.get("height") or c.height)
            # Prints & Photographs serve JPEGs only up to 1024px; the master TIFF (scanned from the
            # original negative, typically 3-6k px) is what a 1080p frame needs. Take it when the JPEG
            # tier is too small for a full frame and the master is a sane size to fetch.
            jpeg_w = upd.get("width") or c.width or 0
            masters = [f for f in group if f.get("mimetype") == "image/tiff" and f.get("url")
                       and 0 < (f.get("size") or 0) <= MASTER_MAX_BYTES]
            if masters and jpeg_w < FULL_FRAME_WIDTH:
                m = min(masters, key=lambda f: f.get("size") or 0)
                upd.update(download_url=_https(m["url"]),
                           extra={**c.extra, "master_tiff": True, "jpeg_width": jpeg_w, "master_bytes": m.get("size")})
        return c.model_copy(update=upd)
