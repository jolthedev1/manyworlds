"""NASA Image and Video Library (https://images.nasa.gov/docs/images.nasa.gov_api_docs.pdf), no key.

Search: GET https://images-api.nasa.gov/search?q=..&media_type=image|video&page_size=N
Each item has data[0] (title, description, keywords, photographer, secondary_creator, center,
date_created, nasa_id) and links (image renditions ~thumb/~small 640px, ~medium, ~large 1920px,
~orig with sizes; for video only a preview jpg). The full asset list is the item's
collection.json (resolve_download).
NASA media is generally not copyrighted (https://www.nasa.gov/nasa-brand-center/images-and-media/),
but items can carry third-party material, the NASA insignia/logos (not free to use as
endorsement) and identifiable people: a *lead*, with restrictions flagged from the metadata.
"""

from __future__ import annotations

import re
import urllib.parse

from ...schemas.ledger import LicenseType
from ..models import LicenseStatus, MediaKind, SourceCandidate
from .base import MediaSource

SEARCH = "https://images-api.nasa.gov/search"
ASSETS = "https://images-assets.nasa.gov"
TERMS = "https://www.nasa.gov/nasa-brand-center/images-and-media/"
NOTE = ("NASA media guidelines: generally not copyrighted; check for third-party credit, NASA insignia "
        "and identifiable people")
MAX_IMAGE_WIDTH = 4000
NASA_WORDS = re.compile(r"\b(nasa|jpl|jet propulsion laboratory|ames|langley|glenn|goddard|marshall|kennedy|"
                        r"johnson|armstrong|dryden|stennis|ksc|jsc|msfc|gsfc|larc|grc|afrc|arc|ssc|"
                        r"u\.?s\.? (air force|army|navy)|usaf)\b", re.I)
INSIGNIA = re.compile(r"\b(logo|logos|insignia|emblem|meatball|worm logo|patch|seal|badge)\b", re.I)


def _https(u: str) -> str:
    u = re.sub(r"^http://", "https://", u)
    parts = urllib.parse.urlsplit(u)
    return urllib.parse.urlunsplit(parts._replace(path=urllib.parse.quote(urllib.parse.unquote(parts.path))))


def restrictions_for(d: dict) -> list[str]:
    out = []
    credits = [d.get("photographer"), d.get("secondary_creator")]
    for cr in credits:
        if cr and not NASA_WORDS.search(cr) and re.search(r"[/©]|\b(courtesy|copyright|inc|corp|ltd|university|"
                                                         r"getty|ap photo|reuters|esa|boeing|airbus|spacex)\b",
                                                         cr, re.I):
            out.append("third-party credit")
            break
    text = " ".join([d.get("title") or "", " ".join(d.get("keywords") or [])])
    if INSIGNIA.search(text):
        out.append("insignia")
    desc = d.get("description") or ""
    if re.search(r"\b(courtesy of|©|copyright)\b", desc, re.I) and "third-party credit" not in out:
        out.append("third-party credit")
    return out


class NasaImagesSource(MediaSource):
    name = "nasa"
    free = True
    kinds = (MediaKind.photo, MediaKind.video)
    terms_url = TERMS

    def search(self, http, query: str, kind: MediaKind, limit: int = 8) -> list[SourceCandidate]:
        params = {"q": query, "media_type": "video" if kind == MediaKind.video else "image",
                  "page_size": str(max(1, min(limit, 100)))}
        data = http.get_json(SEARCH, params)
        out = []
        for it in ((data.get("collection") or {}).get("items") or [])[:limit]:
            c = self._candidate(it, kind, query)
            if c:
                out.append(c)
        return out

    def _candidate(self, it: dict, kind: MediaKind, query: str) -> SourceCandidate | None:
        d = (it.get("data") or [{}])[0]
        nid = d.get("nasa_id")
        if not nid:
            return None
        links = it.get("links") or []
        by = {}
        for ln in links:
            href = ln.get("href") or ""
            m = re.search(r"~(\w+)\.\w+$", href)
            if m:
                by[m.group(1)] = ln
        preview = (by.get("small") or by.get("thumb") or next((ln for ln in links if ln.get("rel") == "preview"), None))
        orig = by.get("orig") or {}
        width, height = orig.get("width"), orig.get("height")
        photographer = d.get("photographer") or d.get("secondary_creator")
        restrictions = restrictions_for(d)
        note = NOTE + (f"; flagged: {', '.join(restrictions)}" if restrictions else "")
        mt = "video" if kind == MediaKind.video else "image"
        credit = f"NASA{'/' + photographer if photographer and photographer.upper() != 'NASA' else ''}"
        return SourceCandidate(
            provider=self.name, provider_id=nid, kind=kind, title=d.get("title") or "",
            description=(d.get("description") or d.get("description_508") or "")[:2000],
            tags=list(d.get("keywords") or [])[:30],
            page_url=f"https://images.nasa.gov/details/{urllib.parse.quote(nid)}",
            preview_url=_https(preview["href"]) if preview else None, download_url=None,
            width=width, height=height, date=d.get("date_created"), creator=photographer,
            license_type=LicenseType.public_domain, license_name="NASA media (generally not copyrighted)",
            license_url=TERMS, terms_url=TERMS, license_status=LicenseStatus.lead, license_note=note,
            attribution_text=f"Credit: {credit}", restrictions=restrictions, query=query,
            extra={"collection": _https(it.get("href") or f"{ASSETS}/{mt}/{nid}/collection.json"),
                   "center": d.get("center"), "renditions": {k: [v.get("width"), v.get("height")] for k, v in by.items()}})

    def resolve_download(self, http, c: SourceCandidate) -> str:
        files = http.get_json(c.extra["collection"])
        files = [_https(f) for f in files if isinstance(f, str)]
        name = lambda f: f.rsplit("/", 1)[-1].lower()  # noqa: E731
        if c.kind == MediaKind.video:
            order = ["~large.mp4", "~medium.mp4", "~orig.mp4", "~small.mp4", "~mobile.mp4"]
        else:
            orig_w = (c.extra.get("renditions", {}).get("orig") or [None])[0] or c.width
            order = ["~orig.jpg", "~large.jpg", "~medium.jpg"] if orig_w and orig_w <= MAX_IMAGE_WIDTH \
                else ["~large.jpg", "~orig.jpg", "~medium.jpg"]
            order += [o.replace(".jpg", ".png") for o in order] + [o.replace(".jpg", ".tif") for o in order]
        for suffix in order:
            for f in files:
                if name(f).endswith(suffix):
                    return f
        ext = (".mp4", ".mov") if c.kind == MediaKind.video else (".jpg", ".jpeg", ".png")
        for f in files:
            if name(f).endswith(ext) and "~thumb" not in name(f):
                return f
        raise ValueError(f"{c.key}: no usable file in {c.extra['collection']}")
