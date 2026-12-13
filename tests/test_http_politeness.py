"""Rate-limit manners: a 429 cools the whole host down for as long as it asks, and slow hosts are
spaced out. Being blocked by Wikimedia cost most of a sourcing run."""
import email.message
import io
import time
import urllib.error

import studio.sourcing.http as h


def _err(code, retry_after=None):
    hdrs = email.message.Message()
    if retry_after is not None:
        hdrs["Retry-After"] = str(retry_after)
    return urllib.error.HTTPError("https://commons.wikimedia.org/w/api.php", code, "Too Many Requests", hdrs, io.BytesIO())


class _Resp(io.BytesIO):
    headers = {}

    def geturl(self):
        return "https://commons.wikimedia.org/w/api.php"

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_429_cools_the_host_and_honours_retry_after(monkeypatch):
    calls, slept = [], []
    seq = [_err(429, retry_after=7), None]

    def fake_open(req, timeout, context):
        calls.append(req.full_url)
        e = seq.pop(0)
        if e:
            raise e
        return _Resp(b"{}")

    monkeypatch.setattr(h.urllib.request, "urlopen", fake_open)
    monkeypatch.setattr(h.time, "sleep", lambda s: slept.append(s))
    http = h.LiveHttp()
    t0 = time.monotonic()
    assert http._fetch("https://commons.wikimedia.org/w/api.php", None, None, None) == b"{}"
    assert len(calls) == 2 and 7.0 in slept
    assert http._last["commons.wikimedia.org"] >= t0 + 7.0  # every thread waits, not just this one


def test_wikimedia_is_spaced_more_than_other_hosts():
    http = h.LiveHttp()
    assert http._interval("commons.wikimedia.org") == 1.0
    assert http._interval("upload.wikimedia.org") == 1.0
    assert http._interval("api.openverse.org") == http.min_interval


def test_a_long_penalty_fails_fast_instead_of_sleeping(monkeypatch):
    import pytest
    slept = []

    def fake_open(req, timeout, context):
        raise _err(429, retry_after=600)

    monkeypatch.setattr(h.urllib.request, "urlopen", fake_open)
    monkeypatch.setattr(h.time, "sleep", lambda s: slept.append(s))
    http = h.LiveHttp()
    url = "https://upload.wikimedia.org/wikipedia/commons/f/fa/x.jpg"
    with pytest.raises(h.HttpError, match="600"):
        http._fetch(url, None, None, None)
    with pytest.raises(h.HttpError, match="asked us to wait"):  # the next request does not queue for 10 minutes
        http._fetch(url, None, None, None)
    assert not any(s > h.MAX_RETRY_AFTER for s in slept)


def test_wikimedia_downloads_the_1920_rendition_of_large_photos():
    from studio.sourcing.sources.wikimedia import _rendition
    orig = "https://upload.wikimedia.org/wikipedia/commons/f/fa/Airliners_(04).jpg"
    assert _rendition(orig, 6000, "image/jpeg") == (
        "https://upload.wikimedia.org/wikipedia/commons/thumb/f/fa/Airliners_(04).jpg/1920px-Airliners_(04).jpg")
    assert _rendition(orig, 1600, "image/jpeg") == orig  # already small enough
    assert _rendition(orig, 6000, "image/tiff") == orig  # no simple rendition path


def test_contact_goes_only_to_hosts_that_ask_for_it(monkeypatch):
    seen = {}

    def fake_open(req, timeout, context):
        seen[req.host] = req.get_header("User-agent")
        return _Resp(b"{}")

    monkeypatch.setenv("STUDIO_HTTP_CONTACT", "someone@example.org")
    monkeypatch.setattr(h.urllib.request, "urlopen", fake_open)
    http = h.LiveHttp(min_interval=0)
    monkeypatch.setattr(http, "_interval", lambda host: 0)
    http._fetch("https://commons.wikimedia.org/w/api.php", None, None, None)
    http._fetch("https://images-api.nasa.gov/search", None, None, None)
    assert "someone@example.org" in seen["commons.wikimedia.org"]
    assert "someone@example.org" not in seen["images-api.nasa.gov"]
