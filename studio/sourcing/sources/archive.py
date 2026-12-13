"""Internet Archive (https://archive.org/advancedsearch.php, https://archive.org/metadata/<id>), no key.

Search is restricted server-side to items whose uploader-set `licenseurl` is a public-domain
mark/dedication or CC0 (creativecommons.org/publicdomain/{mark,zero}/ and the retired
licenses/publicdomain/). The licence is set by whoever uploaded the item, so it is a *lead*.
Preview: https://archive.org/services/img/<id> (item thumbnail, ~180px; served by archive.org).
Download: https://archive.org/download/<id>/<file>, which redirects to an ia*.us.archive.org
storage node (not on every proxy's allow list).
"""

from __future__ import annotations

import re
import urllib.parse

from ...schemas.ledger import LicenseType
from ..http import HttpError
from ..models import LicenseStatus, MediaKind, SourceCandidate
from .base import MediaSource

SEARCH = "https://archive.org/advancedsearch.php"
TERMS = "https://archive.org/about/terms.php"
FIELDS = "identifier,title,description,creator,date,year,subject,licenseurl,mediatype,collection,runtime"
# Matches publicdomain/mark, publicdomain/zero (CC0) and the retired licenses/publicdomain/; anything
# else that slips through is dropped by licence_for(). (Explicit OR-lists with slashes made the
# search backend error out.)
LICENSE_Q = "licenseurl:(*publicdomain*)"
NOTE_PD = "Internet Archive: uploader-set licence (public domain mark); verify the source before publishing"
NOTE_CC0 = "Internet Archive: uploader-set licence (CC0 dedication); verify the uploader holds the rights"
VIDEO_FORMATS = ("h.264", "h.264 hd", "mpeg4", "512kb mpeg4", "h.264 ia")
IMAGE_FORMATS = ("jpeg", "jpg", "png", "jpeg 2000")


def licence_for(url: str | None) -> LicenseType | None:
    u = (url or "").lower()
    if "publicdomain/zero" in u:
        return LicenseType.cc0
    if "publicdomain/mark" in u or u.rstrip("/").endswith("licenses/publicdomain"):
        return LicenseType.public_domain
    return None


def _text(v) -> str:
    if isinstance(v, list):
        v = " ".join(str(x) for x in v)
    v = re.sub(r"<[^>]+>", " ", str(v or ""))
    return re.sub(r"\s+", " ", v).strip()


def _runtime(v) -> float | None:
    if v is None:
        return None
    v = str(v[0] if isinstance(v, list) else v).strip()
    try:
        parts = [float(x) for x in v.split(":")]
    except ValueError:
        return None
    sec = 0.0
    for p in parts:
        sec = sec * 60 + p
    return sec


class InternetArchiveSource(MediaSource):
    name = "archive"
    free = True
    kinds = (MediaKind.photo, MediaKind.video)
    terms_url = TERMS

    def search(self, http, query: str, kind: MediaKind, limit: int = 8) -> list[SourceCandidate]:
        mt = "movies" if kind == MediaKind.video else "image"
        q = f"({query}) AND mediatype:({mt}) AND {LICENSE_Q}"
        params = {"q": q, "fl": FIELDS, "rows": str(max(1, min(limit, 100))), "page": "1", "output": "json"}
        data = http.get_json(SEARCH, params)
        if data.get("error"):
            raise HttpError(f"archive.org search: {str(data['error'])[:200]}")
        out = []
        for d in (data.get("response") or {}).get("docs") or []:
            c = self._candidate(d, kind, query)
            if c:
                out.append(c)
        return out[:limit]

    def _candidate(self, d: dict, kind: MediaKind, query: str) -> SourceCandidate | None:
        ident = d.get("identifier")
        lt = licence_for(d.get("licenseurl"))
        if not ident or lt is None:  # belt and braces: the query already filters on licenseurl
            return None
        subj = d.get("subject") or []
        subj = [subj] if isinstance(subj, str) else subj
        tags = [t.strip() for s in subj for t in str(s).split(";") if t.strip()][:30]
        creator = _text(d.get("creator")) or None
        title = _text(d.get("title")) or ident
        lname = "CC0 1.0" if lt == LicenseType.cc0 else "Public Domain Mark"
        return SourceCandidate(
            provider=self.name, provider_id=ident, kind=kind, title=title, description=_text(d.get("description"))[:2000],
            tags=tags, page_url=f"https://archive.org/details/{ident}",
            preview_url=f"https://archive.org/services/img/{ident}", download_url=None,
            duration=_runtime(d.get("runtime")), date=str(d.get("date") or d.get("year") or "") or None,
            creator=creator, license_type=lt, license_name=lname, license_url=d.get("licenseurl"), terms_url=TERMS,
            license_status=LicenseStatus.lead, license_note=NOTE_CC0 if lt == LicenseType.cc0 else NOTE_PD,
            attribution_text=f"\"{title}\"{' by ' + creator if creator else ''}, via Internet Archive ({lname})",
            query=query, extra={"collection": d.get("collection")})

    def pick_file(self, files: list[dict], kind: MediaKind) -> dict | None:
        def num(f, k):
            try:
                return float(f.get(k) or 0)
            except (TypeError, ValueError):
                return 0.0

        if kind == MediaKind.video:
            vids = [f for f in files if f.get("name", "").lower().endswith(".mp4")
                    and (f.get("format") or "").lower() in VIDEO_FORMATS]
            vids = vids or [f for f in files if f.get("name", "").lower().endswith(".mp4")]
            fit = [f for f in vids if num(f, "width") <= 1920]
            # largest HD-or-smaller rendition; h.264 derivatives before originals of the same width
            return max(fit or vids, key=lambda f: (num(f, "width"), (f.get("format") or "").lower().startswith("h.264"),
                                                   -num(f, "size")), default=None)
        imgs = [f for f in files if (f.get("format") or "").lower() in IMAGE_FORMATS
                and f.get("source") != "metadata" and "thumb" not in f.get("name", "").lower()
                and not f.get("name", "").lower().endswith(("_thumb.jpg", "__ia_thumb.jpg"))]
        return max(imgs, key=lambda f: (f.get("source") == "original", num(f, "size")), default=None)

    def resolve_download(self, http, c: SourceCandidate) -> str:
        meta = http.get_json(f"https://archive.org/metadata/{c.provider_id}")
        md = meta.get("metadata") or {}
        lt = licence_for(md.get("licenseurl"))
        if lt is None:
            raise ValueError(f"{c.key}: item licence is now {md.get('licenseurl')!r}; not downloading")
        f = self.pick_file(meta.get("files") or [], c.kind)
        if not f:
            raise ValueError(f"{c.key}: no {'mp4' if c.kind == MediaKind.video else 'image'} file in item")
        return f"https://archive.org/download/{c.provider_id}/{urllib.parse.quote(f['name'])}"
