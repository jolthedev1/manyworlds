"""Direct page and data fetches for the fact gate, with an honest record of what the network refused.

Rules (from the ep02 fact check):
- Fetch exactly the URL a source names. When the network proxy refuses a host, record the host and the
  reason and stop there: no mirrors, caches, archive copies or alternative hosts are tried for it. A refused
  host is not retried within the run.
- A page read here is a direct read. A search engine's excerpt of a page is not (see runtime.Search).

`NetLog` persists to <out>/network.json so a resumed run remembers refused hosts.
"""

from __future__ import annotations

import html as _html
import json
import re
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse

MAX_BYTES = 16_000_000  # a 10-K in inline XBRL runs to several MB


def host(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


@dataclass
class Page:
    url: str
    ok: bool
    status: int | None = None
    text: str = ""
    content_type: str = ""
    refused: bool = False  # the network proxy refused the host
    error: str = ""


def is_proxy_refusal(err: BaseException | str) -> bool:
    s = str(err)
    return ("Tunnel connection failed: 403" in s or "agent proxy" in s or "connect_rejected" in s
            or "network settings don't allow" in s)


class NetLog:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else None
        self.lock = threading.Lock()
        self.refused: dict[str, str] = {}
        self.fetched: list[dict] = []
        if self.path and self.path.exists():
            d = json.loads(self.path.read_text())
            self.refused, self.fetched = d.get("refused", {}), d.get("fetched", [])

    def note(self, url: str, page: Page) -> None:
        with self.lock:
            if page.refused:
                self.refused.setdefault(host(url), page.error[:300])
            self.fetched.append({"url": url, "ok": page.ok, "status": page.status, "refused": page.refused,
                                 "chars": len(page.text), "error": page.error[:200]})
            self.save()

    def save(self) -> None:
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"refused": self.refused, "fetched": self.fetched}, indent=1))


def html_to_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</tr>|</h\d>", "\n", raw)
    t = _html.unescape(re.sub(r"<[^>]+>", " ", raw))
    return re.sub(r"[ \t\r\f\v]+", " ", re.sub(r"\n\s*\n+", "\n\n", t)).strip()


def pdf_to_text(data: bytes) -> str:
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(data)
        f.flush()
        try:
            return subprocess.run(["pdftotext", "-layout", f.name, "-"], capture_output=True, timeout=120,
                                  check=False).stdout.decode("utf-8", "replace")
        except (OSError, subprocess.SubprocessError):
            return ""


Opener = Callable[[str], tuple[int, str, bytes]]  # url -> (status, content-type, body)

_last: dict[str, float] = {}


def _default_open(url: str) -> tuple[int, str, bytes]:
    from ..verified_data import user_agent
    h = host(url)
    wait = 0.15 - (time.time() - _last.get(h, 0.0))  # polite: SEC asks for < 10 requests a second
    if wait > 0:
        time.sleep(wait)
    _last[h] = time.time()
    # SEC requires a contact in the User-Agent (the owner's setting); every other host gets a plain agent, so
    # the contact is never sent to sites that didn't ask for it. FRED's edge drops custom agents.
    ua = user_agent() if h.endswith("sec.gov") else "ManyworldsStudio/1.5 research"
    headers = {} if "stlouisfed.org" in h else {"User-Agent": ua}
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=45) as r:
        return r.status, r.headers.get("Content-Type", ""), r.read(MAX_BYTES)


def fetch(url: str, netlog: NetLog | None = None, opener: Opener | None = None) -> Page:
    """Read one URL directly. Never substitutes another host for a refused one."""
    netlog = netlog or NetLog()
    h = host(url)
    if not url.startswith(("http://", "https://")) or not h:
        return Page(url, ok=False, error="not an http(s) URL")
    if h in netlog.refused:
        return Page(url, ok=False, refused=True, error=f"host refused earlier in this run: {netlog.refused[h]}")
    try:
        status, ctype, body = (opener or _default_open)(url)
    except urllib.error.HTTPError as e:
        page = Page(url, ok=False, status=e.code, refused=is_proxy_refusal(e), error=f"HTTP {e.code}")
    except Exception as e:  # URLError, timeouts, proxy CONNECT refusals
        page = Page(url, ok=False, refused=is_proxy_refusal(e), error=f"{type(e).__name__}: {e}"[:400])
    else:
        if "pdf" in ctype.lower() or body[:5] == b"%PDF-":
            text = pdf_to_text(body)
        else:
            raw = body.decode("utf-8", "replace")
            text = html_to_text(raw) if "<" in raw[:2000] else raw
        page = Page(url, ok=200 <= status < 300 and bool(text.strip()), status=status, text=text, content_type=ctype,
                    error="" if text.strip() else "empty body")
    netlog.note(url, page)
    return page


# ---------------------------------------------------------------- finding text in a page

def _norm(s: str) -> str:
    s = s.lower().replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    s = s.replace("\u2014", "-").replace("\u2013", "-").replace("\u00a0", " ")
    s = re.sub(r"(?<=\d)[.,](?=\d)", "", s)  # 1,133 / 6.00 compare as digits
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9$% ]", " ", s)).strip()  # punctuation never blocks a match


def find(text: str, needle: str, window: int = 350) -> str | None:
    """The page excerpt around `needle` (case, quotes and whitespace normalised), or None."""
    if not needle.strip():
        return None
    nt, nn = _norm(text), _norm(needle)
    if len(nn) < 4:
        return None
    i = nt.find(nn)
    if i < 0:
        return None
    return nt[max(0, i - window): i + len(nn) + window]


def keyword_excerpts(text: str, keys: list[str], window: int = 300, limit: int = 3) -> list[str]:
    """Excerpts around the rarest of `keys` (numbers, names), for a judge to read when no exact match."""
    nt = _norm(text)
    out = []
    for k in sorted({_norm(k) for k in keys if len(k) >= 3}, key=lambda k: nt.count(k) or 10**9):
        i = nt.find(k)
        if i >= 0:
            out.append(nt[max(0, i - window): i + len(k) + window])
        if len(out) >= limit:
            break
    return out
