"""HTTP for media sources, with record/replay so sourcing can be tested without network.

STUDIO_SOURCING_HTTP = live (default) | record (live, and save every response) | replay
STUDIO_SOURCING_CASSETTES = directory of recorded responses (default fixtures/sourcing/cassettes)

Keys never reach a cassette: request keys are built from the URL and the params minus any
param named in SECRET_PARAMS, and headers are not part of the key. Email addresses in recorded JSON
(archive.org uploader metadata, descriptions) are replaced with REDACTED_EMAIL: cassettes are committed.
"""

from __future__ import annotations

import contextlib
import hashlib
import http.client
import json
import os
import re
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SECRET_PARAMS = {"key", "api_key", "apikey", "token", "access_token", "hmac", "expires"}  # signed params vary per call
REDACTED_EMAIL = "redacted@example.invalid"
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
USER_AGENT = "studio-sourcing/0.2 (automated media research; python-urllib)"
# hosts that ask automated clients to go slowly (Wikimedia: serial requests, robot policy w.wiki/4wJS)
HOST_INTERVAL = {"wikimedia.org": 1.0, "wikipedia.org": 1.0, "loc.gov": 1.0, "openverse.org": 2.0}
# hosts that rate-limit parallel clients hard: one request in flight at a time (others wait their turn)
HOST_CONCURRENCY = {"wikimedia.org": 1, "wikipedia.org": 1, "loc.gov": 1, "openverse.org": 1}
DEFAULT_CONCURRENCY = 4
# a host that keeps failing (5xx, timeouts, refused connections) is skipped for a while instead of retried.
# Rate limits (429) don't count: the host is up and has said how long to wait, which the cooldown honours.
BREAKER_FAILURES, BREAKER_SECONDS = 3, 300.0
CONTACT_HOSTS = ("wikimedia.org", "wikipedia.org")
MAX_RETRY_AFTER = 30.0  # longer asked-for waits fail the request (the host stays cooled)
# hosts worth waiting longer for: Wikimedia is the richest free source and asks for 10-60 s pauses
HOST_MAX_RETRY_AFTER = {"wikimedia.org": 75.0}
# Platforms whose terms forbid downloading their media: never fetched, whatever a source returns.
BLOCKED_HOSTS = ("youtube.com", "youtu.be", "googlevideo.com", "tiktok.com", "instagram.com", "facebook.com",
                 "fbcdn.net", "twitter.com", "x.com", "twimg.com", "vimeo.com", "dailymotion.com")


class HttpError(RuntimeError):
    pass


class DeadlinePassed(Exception):
    """The caller's deadline passed before the request could be made (not a host failure)."""


class YieldedToForeground(Exception):
    """A background request stepped aside for foreground work on the same host (not an error)."""


class HostDown(HttpError):
    pass


class CassetteMiss(HttpError):
    pass


class BlockedHost(HttpError):
    pass


def check_host(url: str) -> None:
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if any(host == h or host.endswith("." + h) for h in BLOCKED_HOSTS):
        raise BlockedHost(f"{host}: terms forbid downloading; never fetched")


def request_key(url: str, params: dict | None) -> str:
    p = {k: v for k, v in sorted((params or {}).items()) if k.lower() not in SECRET_PARAMS}
    u = urllib.parse.urlsplit(url)
    q = [(k, v) for k, v in urllib.parse.parse_qsl(u.query) if k.lower() not in SECRET_PARAMS]
    canon = urllib.parse.urlunsplit((u.scheme, u.netloc, u.path, urllib.parse.urlencode(sorted(q)), "")) + "?" + json.dumps(p, default=str)
    return hashlib.sha256(canon.encode()).hexdigest()[:24]


class LiveHttp:
    """urllib through the environment's proxy; polite per-host spacing and retry on 429/5xx."""

    def __init__(self, min_interval: float = 0.35, timeout: float = 30.0, retries: int = 3):
        self.min_interval, self.timeout, self.retries = min_interval, timeout, retries
        self._last: dict[str, float] = {}
        self._lock = threading.Lock()
        self._slots: dict[str, threading.Semaphore] = {}
        self._fails: dict[str, int] = {}
        self._down_until: dict[str, float] = {}
        self._fg_waiting: dict[str, int] = {}  # foreground requests queued per host (background yields to them)
        self._local = threading.local()
        # Wikimedia's robot policy asks automated clients for a contact; the owner's address goes to the
        # hosts that ask for it (CONTACT_HOSTS) and to no one else
        contact = os.environ.get("STUDIO_HTTP_CONTACT")
        self.ua = USER_AGENT
        self.contact_ua = USER_AGENT.replace("python-urllib", f"python-urllib; {contact}") if contact else USER_AGENT
        cafile = os.environ.get("SSL_CERT_FILE") or ("/root/.ccr/ca-bundle.crt" if Path("/root/.ccr/ca-bundle.crt").exists() else None)
        self.ctx = ssl.create_default_context(cafile=cafile) if cafile else ssl.create_default_context()

    def _interval(self, host: str) -> float:
        return max(self.min_interval, next((v for k, v in HOST_INTERVAL.items() if host.endswith(k)), 0.0))

    def _max_wait(self, host: str) -> float:
        return next((v for k, v in HOST_MAX_RETRY_AFTER.items() if host.endswith(k)), MAX_RETRY_AFTER)

    def _slot(self, host: str) -> threading.Semaphore:
        with self._lock:
            if host not in self._slots:
                n = next((v for k, v in HOST_CONCURRENCY.items() if host.endswith(k)), DEFAULT_CONCURRENCY)
                self._slots[host] = threading.Semaphore(n)
            return self._slots[host]

    @contextlib.contextmanager
    def background(self):
        """Requests made inside this block are background work (cache warming): they never make a
        foreground request wait for a host slot. While anything in the foreground is queued for a host,
        background requests to it give up at once (YieldedToForeground) instead of taking the slot."""
        prev = getattr(self._local, "bg", False)
        self._local.bg = True
        try:
            yield
        finally:
            self._local.bg = prev

    @contextlib.contextmanager
    def deadline(self, at: float):
        """Requests made inside this block give up (DeadlinePassed) rather than queue for a host slot or
        a pacing gap past monotonic time `at`. A search the caller has stopped waiting for must not keep
        a slow host's only slot busy for the next beat."""
        prev = getattr(self._local, "deadline", None)
        self._local.deadline = at
        try:
            yield
        finally:
            self._local.deadline = prev

    def _left(self) -> float | None:
        at = getattr(self._local, "deadline", None)
        return None if at is None else at - time.monotonic()

    def _acquire(self, host: str) -> threading.Semaphore:
        sem = self._slot(host)
        left = self._left()
        if left is not None:  # foreground with a deadline: wait for the slot only while it still matters
            with self._lock:
                self._fg_waiting[host] = self._fg_waiting.get(host, 0) + 1
            try:
                if left <= 0 or not sem.acquire(timeout=left):
                    raise DeadlinePassed(f"{host}: deadline passed while queued")
            finally:
                with self._lock:
                    self._fg_waiting[host] -= 1
            return sem
        if getattr(self._local, "bg", False):
            while True:
                if self._fg_waiting.get(host, 0):
                    raise YieldedToForeground(host)
                if sem.acquire(timeout=0.2):
                    if self._fg_waiting.get(host, 0):  # someone arrived while we were getting it
                        sem.release()
                        raise YieldedToForeground(host)
                    return sem
        with self._lock:
            self._fg_waiting[host] = self._fg_waiting.get(host, 0) + 1
        try:
            sem.acquire()
        finally:
            with self._lock:
                self._fg_waiting[host] -= 1
        return sem

    def _check_up(self, host: str) -> None:
        until = self._down_until.get(host, 0.0)
        if until > time.monotonic():
            raise HostDown(f"{host} is failing; skipped for {until - time.monotonic():.0f}s more")

    def _failed(self, host: str) -> None:
        with self._lock:
            self._fails[host] = self._fails.get(host, 0) + 1
            if self._fails[host] >= BREAKER_FAILURES:
                self._down_until[host] = time.monotonic() + BREAKER_SECONDS

    def _ok(self, host: str) -> None:
        with self._lock:
            self._fails[host] = 0

    def health(self) -> dict[str, str]:
        """Hosts currently skipped by the circuit breaker (for the run summary)."""
        now = time.monotonic()
        return {h: f"down {t - now:.0f}s more" for h, t in self._down_until.items() if t > now}

    def unavailable_for(self, url: str) -> float:
        """Seconds this URL's host will refuse us without trying: down (breaker) or in a long cooldown
        it asked for (a 429 penalty longer than we are willing to queue). 0 means: worth trying now."""
        host = urllib.parse.urlparse(url).hostname or ""
        now = time.monotonic()
        down = self._down_until.get(host, 0.0) - now
        cool = self._last.get(host, 0.0) - now
        return max(0.0, down, cool if cool > self._max_wait(host) else 0.0)

    def _cool(self, host: str, seconds: float) -> None:
        with self._lock:
            self._last[host] = max(self._last.get(host, 0), time.monotonic() + seconds)

    def _wait(self, host: str) -> None:
        gap = self._interval(host)
        with self._lock:
            now = time.monotonic()
            wait = self._last.get(host, 0) + gap - now
            if wait > self._max_wait(host):  # the host is in a long cooldown it asked for: don't queue behind it
                raise HttpError(f"{host} asked us to wait {wait:.0f}s more")
            left = self._left()
            if left is not None and wait > left:
                raise DeadlinePassed(f"{host}: next request allowed in {wait:.0f}s, after the deadline")
            self._last[host] = max(now, self._last.get(host, 0) + gap)
        if wait > 0:
            time.sleep(wait)

    def _fetch(self, url: str, params: dict | None, headers: dict | None, max_bytes: int | None) -> bytes:
        check_host(url)
        if params:
            url = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        host = urllib.parse.urlparse(url).hostname or ""
        self._check_up(host)
        sem = self._acquire(host)
        try:
            self._check_up(host)  # it may have gone down while we queued
            try:
                data = self._attempts(url, host, headers, max_bytes)
            except HttpError as e:
                if _outage(e):
                    self._failed(host)
                raise
            self._ok(host)
            return data
        finally:
            sem.release()

    def _attempts(self, url: str, host: str, headers: dict | None, max_bytes: int | None) -> bytes:
        err = None
        for attempt in range(self.retries):
            self._wait(host)
            ua = self.contact_ua if host.endswith(CONTACT_HOSTS) else self.ua
            req = urllib.request.Request(url, headers={"User-Agent": ua, **(headers or {})})
            try:
                with urllib.request.urlopen(req, timeout=self.timeout, context=self.ctx) as r:
                    check_host(r.geturl())  # a redirect may not land on a blocked platform
                    data = r.read(max_bytes + 1 if max_bytes else -1)
                    if max_bytes and len(data) > max_bytes:
                        raise HttpError(f"{url}: larger than {max_bytes} bytes")
                    want = r.headers.get("Content-Length")
                    if want and want.isdigit() and int(want) != len(data) and r.headers.get("Content-Encoding") in (None, "identity"):
                        raise http.client.IncompleteRead(data, int(want) - len(data))  # retried below
                    return data
            except urllib.error.HTTPError as e:
                err = HttpError(f"{e.code} {e.reason} for {url.split('?')[0]}")
                if e.code not in (429, 500, 502, 503, 504):
                    raise err from e
                pause = min(8.0, 1.5 * 2 ** attempt)
                if e.code == 429:  # the whole host cools down, not just this thread, as long as it asks
                    after = (e.headers.get("Retry-After") or "") if e.headers else ""
                    pause = float(after) if after.isdigit() else max(pause, 5.0 * 2 ** attempt)
                    self._cool(host, pause)
                    if getattr(self._local, "bg", False):  # warm-up work never sleeps on a slot: let it go
                        raise YieldedToForeground(f"{host}: rate limited ({pause:.0f}s)") from e
                    if pause > self._max_wait(host):  # a long penalty: give up on this one, try other candidates
                        raise HttpError(f"429 for {url.split('?')[0]}: host asks to wait {pause:.0f}s") from e
                time.sleep(pause)
            except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.IncompleteRead) as e:
                err = HttpError(f"{getattr(e, 'reason', e)} for {url.split('?')[0]}")
                time.sleep(min(4.0, 1.0 * 2 ** attempt))
        raise err or HttpError(url)

    def get_json(self, url: str, params: dict | None = None, headers: dict | None = None):
        body = self._fetch(url, params, headers, None)
        try:
            return json.loads(body)
        except ValueError as e:
            raise HttpError(f"not JSON from {url.split('?')[0]}: {body[:120]!r}") from e

    def get_bytes(self, url: str, headers: dict | None = None, max_bytes: int | None = 200_000_000) -> bytes:
        return self._fetch(url, None, headers, max_bytes)

    def post_form(self, url: str, data: dict, headers: dict | None = None) -> dict:
        """A form POST answered with JSON (token endpoints). Not cached, not retried."""
        check_host(url)
        req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), method="POST",
                                     headers={"User-Agent": self.ua, "Content-Type": "application/x-www-form-urlencoded",
                                              **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=self.ctx) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            raise HttpError(f"{e.code} {e.reason} for {url}") from e


def _outage(e: HttpError) -> bool:
    """Is the host down (5xx, timeout, refused)? A 4xx is about the request; a 429 is a pace the host set."""
    m = str(e)
    if m[:3].isdigit():
        return m[0] == "5"
    return "asked us to wait" not in m and "host asks to wait" not in m



def scrub_emails(data):
    """A copy of decoded JSON with every email address in a string replaced (for committed recordings)."""
    if isinstance(data, str):
        return EMAIL.sub(REDACTED_EMAIL, data) if "@" in data else data
    if isinstance(data, list):
        return [scrub_emails(x) for x in data]
    if isinstance(data, dict):
        return {k: scrub_emails(v) for k, v in data.items()}
    return data

class CassetteHttp:
    """record: live + save; replay: only what was saved (CassetteMiss otherwise);
    cache: replay what was saved, go live (and save) only on a miss."""

    def __init__(self, root: Path, mode: str = "replay", live: LiveHttp | None = None):
        self.root, self.mode = Path(root), mode
        self.live = live or (LiveHttp() if mode in ("record", "cache") else None)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, url, params, ext):
        return self.root / f"{urllib.parse.urlparse(url).hostname}-{request_key(url, params)}{ext}"

    def get_json(self, url, params=None, headers=None):
        p = self._path(url, params, ".json")
        if self.mode == "cache" and p.exists():
            return json.loads(p.read_text())
        if self.mode == "replay":
            if not p.exists():
                raise CassetteMiss(f"no recording for {url.split('?')[0]} {params or ''}")
            return json.loads(p.read_text())
        data = self.live.get_json(url, params, headers)
        text = json.dumps(scrub_emails(data), indent=1)
        if len(text) <= 5_000_000:  # never write a truncated (unparseable) recording
            p.write_text(text)
        return data

    def get_bytes(self, url, headers=None, max_bytes=200_000_000):
        check_host(url)
        p = self._path(url, None, ".bin")
        if self.mode == "cache" and p.exists():
            return p.read_bytes()
        if self.mode == "replay":
            if not p.exists():
                raise CassetteMiss(f"no recording for {url}")
            return p.read_bytes()
        data = self.live.get_bytes(url, headers, max_bytes)
        if len(data) <= 8_000_000:  # keep previews and small files; big downloads are not recorded
            p.write_bytes(data)
        return data


class CachedHttp:
    """Live HTTP with a disk cache for search responses (JSON only) that expires after `ttl_days`.

    Re-running a video, or a second video on a nearby subject, asks the archives nothing they already answered
    this week: fewer rate-limit penalties and much faster runs. Media bytes are not cached here (the media
    library keeps what was chosen). Keys exclude secret params, as cassettes do."""

    def __init__(self, live: LiveHttp, root: Path, ttl_days: float = 7.0):
        from ..cache import cache
        self.live, self.root, self.ttl = live, Path(root), ttl_days * 86400
        # the shared content cache (kind "http"): atomic writes, TTL from the write, LRU size cap
        self.store = cache("http", ttl_s=self.ttl, root=self.root)
        self.store.ttl = self.ttl
        self.hits = self.misses = 0

    def get_json(self, url, params=None, headers=None):
        name = f"{urllib.parse.urlparse(url).hostname}-{request_key(url, params)}"
        raw = self.store.get_bytes(name, ".json")
        if raw is not None:
            try:
                data = json.loads(raw)
                self.hits += 1
                return data
            except ValueError:
                pass
        self.misses += 1
        data = self.live.get_json(url, params, headers)
        text = json.dumps(data)
        if len(text) <= 5_000_000:
            self.store.put_bytes(name, text.encode(), ".json")  # atomic: a parallel reader never sees half a file
        return data

    def get_bytes(self, url, headers=None, max_bytes=200_000_000):
        return self.live.get_bytes(url, headers, max_bytes)

    def post_form(self, url, data, headers=None):
        return self.live.post_form(url, data, headers)

    def health(self) -> dict[str, str]:
        return self.live.health()

    def unavailable_for(self, url: str) -> float:
        return self.live.unavailable_for(url)

    def background(self):
        return getattr(self.live, "background", contextlib.nullcontext)()

    def deadline(self, at: float):
        f = getattr(self.live, "deadline", None)
        return f(at) if f else contextlib.nullcontext()


def http_from_env():
    """STUDIO_SOURCING_HTTP: live (default; search responses cached on disk for STUDIO_HTTP_CACHE_DAYS, 0 = off),
    record | replay | cache (cassettes, for tests)."""
    mode = os.environ.get("STUDIO_SOURCING_HTTP", "live")
    root = Path(os.environ.get("STUDIO_SOURCING_CASSETTES", ROOT / "fixtures" / "sourcing" / "cassettes"))
    if mode != "live":
        return CassetteHttp(root, mode)
    days = float(os.environ.get("STUDIO_HTTP_CACHE_DAYS", "7"))
    if days <= 0:
        return LiveHttp()
    return CachedHttp(LiveHttp(), Path(os.environ.get("STUDIO_HTTP_CACHE", ROOT / "data" / "http_cache")), days)
