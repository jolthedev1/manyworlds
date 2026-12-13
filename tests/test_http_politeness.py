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
