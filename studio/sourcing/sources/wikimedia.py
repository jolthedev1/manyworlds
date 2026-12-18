"""Wikimedia Commons (https://commons.wikimedia.org/w/api.php), no key.

Search: action=query generator=search (namespace 6 = File:) with `filetype:bitmap` (photos) or
`filetype:video`, prop=imageinfo with extmetadata and a 640px thumbnail.
The licence comes from extmetadata (LicenseShortName / License / LicenseUrl), which Commons
derives from the file page's licence templates: search therefore gives a *lead*, and
confirm_license() cross-checks the page wikitext for a matching licence template and for any
deletion / copyvio / missing-permission tag before calling it *confirmed*.
Only public domain, CC0, CC BY and CC BY-SA (any version) are accepted; NC/ND, GFDL-only,
fair use and anything unrecognised stay *unconfirmed*.
Commons video is WebM/Ogg (no MP4); the renderer must transcode.

browse_category() lists the files in a Commons category (and optionally its subcategories) with
generator=categorymembers. Categories are curated ("United Airlines check-in counters", "Boeing 777
of United Airlines", "COVID-19 pandemic impact on aviation") so they are far more precise than full-text
search, and they don't go through CirrusSearch, which answers "too busy" under load. search()
retries that busy error a few times before giving up.
"""

from __future__ import annotations

import html
import re
import time
import urllib.parse

from ...schemas.ledger import LicenseType
from ..http import HttpError
from ..models import LicenseStatus, MediaKind, SourceCandidate
from .base import MediaSource

API = "https://commons.wikimedia.org/w/api.php"
TERMS = "https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia"
LICENSE_NAMES = {LicenseType.public_domain: "Public domain", LicenseType.cc0: "CC0 1.0",
                 LicenseType.cc_by: "CC BY", LicenseType.cc_by_sa: "CC BY-SA"}
CC0_URL = "https://creativecommons.org/publicdomain/zero/1.0/"

# Source templates that carry their licence inside them (no separate licence template on the page).
WRAPPER_TEMPLATES = {"geograph": LicenseType.cc_by_sa, "geograph-from-structured-data": LicenseType.cc_by_sa,
                     "kremlin.ru": LicenseType.cc_by, "mil.ru": LicenseType.cc_by,
                     "agência-brasil": LicenseType.cc_by, "agencia-brasil": LicenseType.cc_by,
                     # {{YouTube CC-BY}}: imported from a channel that marked the video "Creative Commons
                     # Attribution" (CC BY 3.0). The file is fetched from Commons, never from YouTube.
                     "youtube-cc-by": LicenseType.cc_by}

# Templates on a file page that mean "don't use this (yet)".
PROBLEM_TEMPLATES = ("copyvio", "delete", "deletion request", "speedy", "speedydelete", "speedy delete",
                     "db-", "no permission", "no license", "no source", "nld", "npd", "nsd",
                     "dw no source", "fair use", "non-free", "nonfree", "copyright violation",
                     "subst:nsd", "subst:npd", "subst:nld", "missing permission", "otrs pending",
                     "permission pending", "vrt pending", "license review needed")


def strip_html(s: str | None) -> str:
    if not s:
        return ""
    s = re.sub(r"<br\s*/?>", " ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def _meta(ext: dict, k: str) -> str:
    v = (ext.get(k) or {}).get("value")
    return v if isinstance(v, str) else ("" if v is None else str(v))


def classify_license(short: str, code: str = "", url: str = "") -> LicenseType | None:
    """extmetadata LicenseShortName (+ License code, LicenseUrl) -> accepted LicenseType or None."""
    s = " ".join([short, code, url]).lower().replace("_", "-")
    s_short = short.lower().strip()
    # Restrictive or not-free variants first, so "CC BY-NC-SA" never maps to cc_by_sa.
    if re.search(r"\b(nc|nd)\b|-nc|-nd|noncommercial|non-commercial|noderiv|fair use|non-free|nonfree", s):
        return None
    if re.search(r"\bcc0\b|cc-zero|publicdomain/zero|cc-0", s):
        return LicenseType.cc0
    if re.search(r"cc[- ]by[- ]sa|by-sa|licenses/by-sa", s):
        return LicenseType.cc_by_sa
    if re.search(r"cc[- ]by\b|cc-by-\d|licenses/by/", s):
        return LicenseType.cc_by
    if (s_short in ("public domain", "pd", "pdm", "public domain mark") or s_short.startswith("pd-")
            or re.search(r"^pd(\b|-)|publicdomain/mark|\bpublic domain\b", s)):
        return LicenseType.public_domain
    return None  # GFDL-only, "Attribution", "Copyrighted free use", "No restrictions", unknown...


# ---------------------------------------------------------------- file page wikitext checks

def _strip_comments(text: str) -> str:
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    return re.sub(r"<nowiki>.*?</nowiki>", "", text, flags=re.S | re.I)


def template_names(text: str) -> list[str]:
    return [n.strip().lower().replace("_", " ") for n in re.findall(r"\{\{\s*([^|{}\n]+)", text)]


def template_tokens(text: str) -> list[str]:
    """Template names and positional params ({{self|cc-by-sa-4.0|GFDL}} -> self, cc-by-sa-4.0, gfdl)."""
    toks = re.findall(r"(?:\{\{|\|)\s*([A-Za-z0-9][A-Za-z0-9 _\-.]*?)\s*(?=\||\}\})", text)
    return [t.lower().replace("_", "-").replace(" ", "-") for t in toks]


def _token_type(t: str) -> LicenseType | str | None:
    if re.search(r"-nc\b|-nc-|-nd\b|-nd-", t) and t.startswith("cc-"):
        return "nc/nd"
    if t.startswith("cc-by-sa") or t.startswith("cc-sa"):
        return LicenseType.cc_by_sa
    if t.startswith("cc-by"):
        return LicenseType.cc_by
    if t in ("cc-zero", "cc0", "cc-0", "cc0-1.0") or t.startswith("cc-zero"):
        return LicenseType.cc0
    if t in ("pd", "public-domain", "pdm", "cc-pd", "cc-pd-mark", "pd-mark") or t.startswith("pd-"):
        return LicenseType.public_domain
    if t in WRAPPER_TEMPLATES:
        return WRAPPER_TEMPLATES[t]
    if t.startswith("flickr-public-domain-mark") or t.startswith("flickr-no-known-copyright"):
        return LicenseType.public_domain if t.startswith("flickr-public-domain-mark") else None
    return None


def wikitext_licenses(text: str) -> set:
    text = _strip_comments(text)
    found = {x for x in (_token_type(t) for t in template_tokens(text)) if x}
    # {{Information|...|permission=CC BY-SA 4.0}}: licence written as text in the permission field
    for perm in re.findall(r"\|\s*permission\s*=\s*([^|\n]*)", text, flags=re.I):
        lt = classify_license(re.sub(r"[{}]", " ", perm))
        if lt:
            found.add(lt)
    return found


def wikitext_problems(text: str) -> list[str]:
    text = _strip_comments(text)
    out = []
    for n in template_names(text):
        if any(n == p or n.startswith(p + " ") or n.startswith(p + "|") or (p.endswith("-") and n.startswith(p))
               or n.startswith(p + " since") for p in PROBLEM_TEMPLATES):
            out.append(n)
    return out


def check_wikitext(text: str, expected: LicenseType) -> tuple[bool, str]:
    problems = wikitext_problems(text)
    if problems:
        return False, f"file page carries {', '.join('{{' + p + '}}' for p in sorted(set(problems)))}"
    found = wikitext_licenses(text)
    if expected in found:
        return True, f"file page licence template matches ({expected.value})"
    # PD and CC0 are both "no conditions"; a CC0 dedication on a PD-marked page (or vice versa) still holds.
    if {expected} <= {LicenseType.public_domain, LicenseType.cc0} and found & {LicenseType.public_domain,
                                                                               LicenseType.cc0}:
        return True, f"file page has {', '.join(sorted(x.value for x in found if isinstance(x, LicenseType)))}"
    shown = sorted(x.value if isinstance(x, LicenseType) else x for x in found) or ["no recognised licence template"]
    return False, f"metadata says {expected.value} but file page has {', '.join(shown)}"


def _thumb(u: str | None) -> str | None:
    """Commons now returns thumbnails on thumb.wikimedia.org (and in standard width buckets, so a
    640px request comes back as 960px). upload.wikimedia.org serves the same /thumb/ paths and is
    the host most allow lists know, so use it. The utm_* tracking params are dropped."""
    if u and "utm_" in u:
        u = u.split("?", 1)[0]  # tracking params only
    if u and u.startswith("https://thumb.wikimedia.org/"):
        return "https://upload.wikimedia.org/" + u[len("https://thumb.wikimedia.org/"):]
    return u


RENDITION_WIDTH = 1920  # a standard thumbnail bucket: all a 1080p frame needs
_RENDERABLE = {"image/jpeg", "image/png", "image/webp"}


def _rendition(url: str | None, width: int | None, mime: str | None) -> str | None:
    """The original file's standard 1920px rendition. Originals are large and Commons rate-limits
    automated downloads of them hard (429, Retry-After 600); the thumbnail tier serves us normally."""
    if not url or not width or width <= RENDITION_WIDTH or mime not in _RENDERABLE:
        return url
    prefix = "https://upload.wikimedia.org/wikipedia/commons/"
    if not url.startswith(prefix) or "/thumb/" in url:
        return url
    rest = url[len(prefix):]  # e.g. f/fa/Name.jpg
    name = rest.rsplit("/", 1)[-1]
    return f"{prefix}thumb/{rest}/{RENDITION_WIDTH}px-{name}"


THUMB_BUCKETS = (120, 250, 330, 500, 960, 1280, 1920)  # widths upload.wikimedia.org renders (others: 400)


def _preview(thumb: str | None, width: int | None, mime: str | None, want: int = 640) -> str | None:
    """A preview on the thumbnail tier. For a file narrower than the requested 640px, Commons answers
    `thumburl` with the *original* file's URL, and upload.wikimedia.org gives originals fetched by bots a
    429 with a 600-second penalty (robot policy) while it still serves thumbnails. Ask for the largest
    standard bucket narrower than the file instead (a bucket at or above the file's width is refused)."""
    prefix = "https://upload.wikimedia.org/wikipedia/commons/"
    if not thumb or not width or mime not in _RENDERABLE or not thumb.startswith(prefix) or "/thumb/" in thumb:
        return thumb
    fits = [b for b in THUMB_BUCKETS if b < width and b <= want]
    if not fits:
        return thumb
    rest = thumb[len(prefix):]
    return f"{prefix}thumb/{rest}/{fits[-1]}px-{rest.rsplit('/', 1)[-1]}"


def bucket_url(url: str | None, width: int | None, mime: str | None, want: int = RENDITION_WIDTH) -> tuple[str | None, int | None]:
    """(URL, width) of the best file the thumbnail tier will serve a bot: the 1920px rendition of a
    larger file, else the largest standard bucket narrower than the file. Originals are only returned
    when no bucket fits (tiny files, TIFF/SVG), because upload.wikimedia.org answers bot fetches of
    originals with a 429 and a 600-second penalty."""
    prefix = "https://upload.wikimedia.org/wikipedia/commons/"
    if not url or not width or mime not in _RENDERABLE or not url.startswith(prefix) or "/thumb/" in url:
        return url, width
    fits = [b for b in THUMB_BUCKETS if b < width and b <= want]
    if not fits:
        return url, width
    rest = url[len(prefix):]
    return f"{prefix}thumb/{rest}/{fits[-1]}px-{rest.rsplit('/', 1)[-1]}", fits[-1]


class SearchBusy(HttpError):
    """CirrusSearch said 'too busy': transient, worth a retry after a short pause."""


def _check(data: dict) -> dict:
    if isinstance(data, dict) and data.get("error"):
        e = data["error"]
        cls = SearchBusy if "too-busy" in str(e.get("code", "")) else HttpError
        raise cls(f"commons API error {e.get('code')}: {e.get('info', '')[:200]}")
    return data


def _category_title(name: str) -> str:
    name = name.strip().replace("_", " ")
    return name if name.lower().startswith("category:") else f"Category:{name}"


IMAGEINFO = {"prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": "640",
             "iiextmetadatalanguage": "en"}


class WikimediaSource(MediaSource):
    name = "wikimedia"
    free = True
    kinds = (MediaKind.photo, MediaKind.video)
    terms_url = TERMS
    busy_retries = 3
    busy_pause = 4.0

    def _get(self, http, params: dict) -> dict:
        for attempt in range(self.busy_retries + 1):
            try:
                return _check(http.get_json(API, params))
            except SearchBusy:
                if attempt == self.busy_retries:
                    raise
                time.sleep(self.busy_pause * (attempt + 1))
        raise AssertionError("unreachable")

    def search(self, http, query: str, kind: MediaKind, limit: int = 8) -> list[SourceCandidate]:
        ft = "filetype:video" if kind == MediaKind.video else "filetype:bitmap"
        params = {"action": "query", "format": "json", "formatversion": "2", "generator": "search",
                  "gsrsearch": f"{query} {ft}", "gsrnamespace": "6", "gsrlimit": str(max(1, min(limit, 50))),
                  **IMAGEINFO, "maxlag": "5"}
        data = self._get(http, params)
        pages = sorted((data.get("query") or {}).get("pages") or [], key=lambda p: p.get("index", 0))
        out = []
        for p in pages:
            c = self._candidate(p, kind, query)
            if c:
                out.append(c)
        return out[:limit]

    def subcategories(self, http, category: str, limit: int = 50) -> list[str]:
        params = {"action": "query", "format": "json", "formatversion": "2", "list": "categorymembers",
                  "cmtitle": _category_title(category), "cmtype": "subcat", "cmlimit": str(max(1, min(limit, 500))),
                  "maxlag": "5"}
        data = self._get(http, params)
        return [m["title"] for m in (data.get("query") or {}).get("categorymembers") or []]

    def file_candidates(self, http, titles: list[str], kind: MediaKind = MediaKind.photo) -> list[SourceCandidate]:
        """Candidates for known file titles ("File:Name.jpg"), e.g. hand-picked pins, in the order given."""
        out: list[SourceCandidate] = []
        for i in range(0, len(titles), 40):
            chunk = [t if t.startswith("File:") else f"File:{t}" for t in titles[i:i + 40]]
            params = {"action": "query", "format": "json", "formatversion": "2", "titles": "|".join(chunk),
                      **IMAGEINFO, "maxlag": "5"}
            data = self._get(http, params)
            by_title = {p.get("title"): p for p in (data.get("query") or {}).get("pages") or []}
            for t in chunk:
                c = self._candidate(by_title[t], kind, t) if t in by_title else None
                if c:
                    out.append(c)
        return out

    def find_categories(self, http, text: str, limit: int = 10) -> list[str]:
        """Category titles whose name matches `text` (namespace 14 search), best first. The entry point
        from a script entity ("Dirksen courthouse", "MD-80 American Airlines") to a curated category."""
        params = {"action": "query", "format": "json", "formatversion": "2", "list": "search",
                  "srsearch": text, "srnamespace": "14", "srlimit": str(max(1, min(limit, 50))),
                  "srprop": "", "maxlag": "5"}
        data = self._get(http, params)
        return [r["title"] for r in (data.get("query") or {}).get("search") or [] if r.get("title")]

    def browse_category(self, http, category: str, kind: MediaKind = MediaKind.photo, limit: int = 50,
                        depth: int = 0, min_width: int = 0, oldest_first: bool = False) -> list[SourceCandidate]:
        """Files in a Commons category (depth>0 also walks subcategories, breadth-first), newest
        uploads first within a category. Candidates are built exactly as search() builds them."""
        out: list[SourceCandidate] = []
        seen: set[str] = set()
        queue, visited = [(_category_title(category), 0)], set()
        while queue and len(out) < limit:
            cat, d = queue.pop(0)
            if cat in visited:
                continue
            visited.add(cat)
            params = {"action": "query", "format": "json", "formatversion": "2", "generator": "categorymembers",
                      "gcmtitle": cat, "gcmtype": "file", "gcmlimit": str(max(1, min(limit, 500))),
                      "gcmsort": "timestamp", "gcmdir": "asc" if oldest_first else "desc", **IMAGEINFO, "maxlag": "5"}
            data = self._get(http, params)
            for p in (data.get("query") or {}).get("pages") or []:
                c = self._candidate(p, kind, cat)
                if c and c.key not in seen and (c.width or 0) >= min_width:
                    seen.add(c.key)
                    out.append(c)
            if d < depth:
                queue.extend((sub, d + 1) for sub in self.subcategories(http, cat))
        return out[:limit]

    def _candidate(self, p: dict, kind: MediaKind, query: str) -> SourceCandidate | None:
        ii = (p.get("imageinfo") or [None])[0]
        if not ii:
            return None
        mime = ii.get("mime") or ""
        if kind == MediaKind.photo and not mime.startswith("image/"):
            return None
        if kind == MediaKind.video and not mime.startswith("video/") and "ogg" not in mime:
            return None
        ext = ii.get("extmetadata") or {}
        title = p.get("title", "")
        object_name = strip_html(_meta(ext, "ObjectName")) or re.sub(r"\.\w+$", "", title.removeprefix("File:"))
        artist_html = _meta(ext, "Artist")
        artist = strip_html(artist_html) or None
        m = re.search(r'href="([^"]+)"', artist_html or "")
        creator_url = None
        if m:
            creator_url = m.group(1)
            creator_url = "https:" + creator_url if creator_url.startswith("//") else creator_url
            creator_url = urllib.parse.urljoin("https://commons.wikimedia.org/", creator_url)
        short = strip_html(_meta(ext, "LicenseShortName"))
        code = _meta(ext, "License")
        lurl = _meta(ext, "LicenseUrl") or None
        lt = classify_license(short, code, lurl or "")
        nonfree = _meta(ext, "NonFree").lower() == "true"
        restrictions = [r for r in _meta(ext, "Restrictions").split("|") if r.strip()]
        cats = [c for c in _meta(ext, "Categories").split("|") if c.strip()]
        if lt is None or nonfree:
            status, note = LicenseStatus.unconfirmed, (
                f"licence '{short or code or 'unknown'}' is not an accepted free licence (need PD, CC0, CC BY, CC BY-SA)")
            lt = None
        else:
            status = LicenseStatus.lead
            note = f"Commons metadata licence: {short}; confirm against the file page before use"
        if lt == LicenseType.cc0 and not lurl:
            lurl = CC0_URL
        attribution = None
        if lt in (LicenseType.cc_by, LicenseType.cc_by_sa, LicenseType.cc0, LicenseType.public_domain):
            attribution = f'"{object_name}" by {artist or "unknown author"}, {short or LICENSE_NAMES[lt]}'
            if lurl and lt in (LicenseType.cc_by, LicenseType.cc_by_sa):
                attribution += f" ({lurl})"
            attribution += ", via Wikimedia Commons"
        original = strip_html(_meta(ext, "DateTimeOriginal"))
        # DateTime is the upload's timestamp, not when the picture was taken: kept as the date only when nothing
        # better exists, and flagged, so a title or a dated category can still date an old scan
        date = original or strip_html(_meta(ext, "DateTime")) or None
        desc = strip_html(_meta(ext, "ImageDescription"))
        return SourceCandidate(
            provider=self.name, provider_id=title, kind=kind, title=object_name, description=desc[:2000],
            tags=cats[:30], page_url=ii.get("descriptionurl") or f"https://commons.wikimedia.org/wiki/{title}",
            preview_url=_preview(_thumb(ii.get("thumburl")), ii.get("width"), mime),
            download_url=_rendition(_thumb(ii.get("url")), ii.get("width"), mime),
            width=ii.get("width"), height=ii.get("height"),
            duration=float(ii["duration"]) if ii.get("duration") else None, date=date,
            creator=artist, creator_url=creator_url, license_type=lt,
            license_name=short or (LICENSE_NAMES.get(lt, "") if lt else code),
            license_url=lurl, terms_url=TERMS, license_status=status, license_note=note,
            attribution_text=attribution, restrictions=restrictions, query=query,
            extra={"pageid": p.get("pageid"), "mime": mime, **({"date_is_upload": True} if date and not original else {}), "license_code": code, "size": ii.get("size"),
                   "usage_terms": strip_html(_meta(ext, "UsageTerms"))})

    def confirm_many(self, http, cands: list[SourceCandidate]) -> dict[str, SourceCandidate]:
        """confirm_license() for many files in one request per 50 (prop=revisions takes a title list):
        under Commons' rate limits a shortlist costs one API call instead of one per file."""
        todo = [c for c in cands if c.license_type is not None and c.license_status != LicenseStatus.unconfirmed]
        out = {c.key: c for c in cands if c not in todo}
        for i in range(0, len(todo), 50):
            chunk = todo[i:i + 50]
            params = {"action": "query", "format": "json", "formatversion": "2", "prop": "revisions",
                      "rvprop": "content", "rvslots": "main", "titles": "|".join(c.provider_id for c in chunk),
                      "maxlag": "5"}
            data = self._get(http, params)
            norm = {n.get("from"): n.get("to") for n in (data.get("query") or {}).get("normalized") or []}
            pages = {p.get("title"): p for p in (data.get("query") or {}).get("pages") or []}
            for c in chunk:
                out[c.key] = self._judge(c, pages.get(norm.get(c.provider_id, c.provider_id)))
        return out

    def _judge(self, c: SourceCandidate, page: dict | None) -> SourceCandidate:
        text = ""
        if page and not page.get("missing"):
            revs = page.get("revisions") or []
            if revs:
                text = ((revs[0].get("slots") or {}).get("main") or {}).get("content") or revs[0].get("content") or ""
        if not text:
            return c.model_copy(update={"license_status": LicenseStatus.unconfirmed,
                                        "license_note": "file page not found or empty; licence not confirmed"})
        ok, why = check_wikitext(text, c.license_type)
        if ok:
            return c.model_copy(update={"license_status": LicenseStatus.confirmed,
                                        "license_note": f"Commons metadata ({c.license_name}) cross-checked: {why}"})
        return c.model_copy(update={"license_status": LicenseStatus.unconfirmed, "license_note": f"not confirmed: {why}"})

    def confirm_license(self, http, c: SourceCandidate) -> SourceCandidate:
        if c.license_type is None or c.license_status == LicenseStatus.unconfirmed:
            return c
        params = {"action": "query", "format": "json", "formatversion": "2", "prop": "revisions",
                  "rvprop": "content", "rvslots": "main", "titles": c.provider_id, "maxlag": "5"}
        data = self._get(http, params)
        pages = (data.get("query") or {}).get("pages") or []
        text = ""
        if pages and not pages[0].get("missing"):
            revs = pages[0].get("revisions") or []
            if revs:
                text = ((revs[0].get("slots") or {}).get("main") or {}).get("content") or revs[0].get("content") or ""
        if not text:
            return c.model_copy(update={"license_status": LicenseStatus.unconfirmed,
                                        "license_note": "file page not found or empty; licence not confirmed"})
        ok, why = check_wikitext(text, c.license_type)
        if ok:
            return c.model_copy(update={"license_status": LicenseStatus.confirmed,
                                        "license_note": f"Commons metadata ({c.license_name}) cross-checked: {why}"})
        return c.model_copy(update={"license_status": LicenseStatus.unconfirmed, "license_note": f"not confirmed: {why}"})
