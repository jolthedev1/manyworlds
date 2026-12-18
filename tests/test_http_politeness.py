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
    assert http._interval("images-api.nasa.gov") == http.min_interval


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


def test_wikimedia_preview_of_a_small_file_stays_on_the_thumbnail_tier():
    from studio.sourcing.models import MediaKind
    from studio.sourcing.sources.wikimedia import WikimediaSource, _preview
    orig = "https://upload.wikimedia.org/wikipedia/commons/8/8e/Menem_with_Robert_Crandall.jpg"
    thumb = "https://upload.wikimedia.org/wikipedia/commons/thumb/8/8e/Menem_with_Robert_Crandall.jpg/"
    # Commons answers a 640px thumbnail request for a 460px file with the original's URL (robot-policy 429s)
    assert _preview(orig, 460, "image/jpeg") == thumb + "330px-Menem_with_Robert_Crandall.jpg"
    assert _preview(orig, 500, "image/jpeg") == thumb + "330px-Menem_with_Robert_Crandall.jpg"  # bucket < width
    assert _preview(orig, 100, "image/jpeg") == orig  # nothing smaller to ask for
    assert _preview(orig, 460, "image/tiff") == orig
    real = thumb + "640px-Menem_with_Robert_Crandall.jpg"
    assert _preview(real, 3000, "image/jpeg") == real  # already a thumbnail
    page = {"title": "File:Menem with Robert Crandall.jpg", "imageinfo": [{
        "url": orig, "thumburl": orig, "width": 460, "height": 353, "mime": "image/jpeg",
        "extmetadata": {"LicenseShortName": {"value": "CC BY 2.0"}}}]}
    c = WikimediaSource()._candidate(page, MediaKind.photo, "q")
    assert c.preview_url == thumb + "330px-Menem_with_Robert_Crandall.jpg" and c.download_url == orig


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


def test_a_failing_host_is_skipped_after_repeated_failures(monkeypatch):
    import pytest
    calls = []

    def fake_open(req, timeout, context):
        calls.append(req.host)
        raise urllib.error.HTTPError(req.full_url, 503, "Service Unavailable", email.message.Message(), io.BytesIO())

    monkeypatch.setattr(h.urllib.request, "urlopen", fake_open)
    monkeypatch.setattr(h.time, "sleep", lambda s: None)
    http = h.LiveHttp(min_interval=0, retries=1)
    monkeypatch.setattr(http, "_interval", lambda host: 0)
    for _ in range(h.BREAKER_FAILURES):
        with pytest.raises(h.HttpError, match="503"):
            http._fetch("https://www.loc.gov/photos/", None, None, None)
    n = len(calls)
    with pytest.raises(h.HostDown):
        http._fetch("https://www.loc.gov/photos/", None, None, None)
    assert len(calls) == n  # not even attempted
    assert "www.loc.gov" in http.health()
    assert "images-api.nasa.gov" not in http.health()  # other hosts unaffected


def test_a_missing_item_does_not_count_against_the_host(monkeypatch):
    import pytest

    def fake_open(req, timeout, context):
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", email.message.Message(), io.BytesIO())

    monkeypatch.setattr(h.urllib.request, "urlopen", fake_open)
    http = h.LiveHttp(min_interval=0)
    monkeypatch.setattr(http, "_interval", lambda host: 0)
    for _ in range(h.BREAKER_FAILURES + 1):
        with pytest.raises(h.HttpError, match="404"):
            http._fetch("https://images-api.nasa.gov/asset/x", None, None, None)
    assert http.health() == {}


def test_rate_limited_hosts_get_one_request_at_a_time(monkeypatch):
    import threading
    live, peak, lock = [0], [0], threading.Lock()

    def fake_open(req, timeout, context):
        with lock:
            live[0] += 1
            peak[0] = max(peak[0], live[0])
        time.sleep(0.02)
        with lock:
            live[0] -= 1
        return _Resp(b"{}")

    monkeypatch.setattr(h.urllib.request, "urlopen", fake_open)
    http = h.LiveHttp(min_interval=0)
    monkeypatch.setattr(http, "_interval", lambda host: 0)
    ts = [threading.Thread(target=http._fetch, args=("https://commons.wikimedia.org/w/api.php", {"q": i}, None, None))
          for i in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert peak[0] == 1


def test_search_responses_are_cached_on_disk_with_an_expiry(tmp_path):
    class Live:
        n = 0

        def get_json(self, url, params=None, headers=None):
            Live.n += 1
            return {"n": Live.n}

    c = h.CachedHttp(Live(), tmp_path, ttl_days=1)
    a = c.get_json("https://api.example.org/search", {"q": "jets", "api_key": "SECRET"})
    b = c.get_json("https://api.example.org/search", {"q": "jets", "api_key": "OTHER"})
    assert a == b == {"n": 1} and c.hits == 1
    assert not any("SECRET" in f.read_text() or "SECRET" in f.name for f in tmp_path.iterdir())
    import os
    f = next(tmp_path.iterdir())
    os.utime(f, (time.time() - 2 * 86400,) * 2)  # expired
    assert c.get_json("https://api.example.org/search", {"q": "jets"}) == {"n": 2}


def test_rate_limits_never_trip_the_breaker(monkeypatch):
    """A 429 means the host is up and has set a pace: the cooldown handles it, the host stays in the run."""
    import pytest

    def fake_open(req, timeout, context):
        raise _err(429, retry_after=600)

    monkeypatch.setattr(h.urllib.request, "urlopen", fake_open)
    monkeypatch.setattr(h.time, "sleep", lambda s: None)
    http = h.LiveHttp(min_interval=0)
    for _ in range(h.BREAKER_FAILURES + 2):
        with pytest.raises(h.HttpError):
            http._fetch("https://api.openverse.org/v1/images/", None, None, None)
    assert http.health() == {}
    assert http._max_wait("commons.wikimedia.org") > http._max_wait("api.openverse.org")  # worth waiting for


def test_unavailable_for_reports_long_penalties_and_outages_only():
    http = h.LiveHttp()
    url = "https://upload.wikimedia.org/x.jpg"
    assert http.unavailable_for(url) == 0.0
    http._cool("upload.wikimedia.org", 20)  # a short pace we would queue for: still worth trying
    assert http.unavailable_for(url) == 0.0
    http._cool("upload.wikimedia.org", 600)  # a penalty longer than we wait: skip
    assert 500 < http.unavailable_for(url) <= 600
    for _ in range(h.BREAKER_FAILURES):
        http._failed("images-api.nasa.gov")
    assert http.unavailable_for("https://images-api.nasa.gov/search") > 0


def test_background_work_yields_a_host_to_the_foreground(monkeypatch):
    """Seen live: three cache-warming threads queued on Wikimedia's single slot while the beat being
    worked on waited behind them for its licence check."""
    import threading
    import pytest
    http = h.LiveHttp()
    host = "commons.wikimedia.org"
    sem = http._slot(host)
    sem.acquire()  # someone (background) is using the only slot
    got = []
    fg = threading.Thread(target=lambda: got.append(http._acquire(host)))
    fg.start()
    for _ in range(50):
        if http._fg_waiting.get(host):
            break
        time.sleep(0.01)
    with http.background():  # a new background request sees the queued foreground one and steps aside
        with pytest.raises(h.YieldedToForeground):
            http._acquire(host)
    sem.release()
    fg.join(2)
    assert got and not http._fg_waiting.get(host)  # the foreground request got the slot
    got[0].release()
    with http.background():  # nobody waiting: background work proceeds normally
        http._acquire(host).release()


def test_background_work_does_not_sleep_on_a_rate_limit(monkeypatch):
    import pytest
    slept = []
    monkeypatch.setattr(h.urllib.request, "urlopen", lambda req, timeout, context: (_ for _ in ()).throw(_err(429, 30)))
    monkeypatch.setattr(h.time, "sleep", lambda s: slept.append(s))
    http = h.LiveHttp()
    with http.background(), pytest.raises(h.YieldedToForeground):
        http._fetch("https://commons.wikimedia.org/w/api.php", None, None, None)
    assert not [s for s in slept if s >= 5]  # it let go of the host instead of waiting out the 429
    assert http._last["commons.wikimedia.org"] > time.monotonic() + 20  # but the host's cooldown is honoured


def test_a_search_past_its_deadline_lets_go_of_a_busy_host():
    """Seen live: at a beat's deadline the stragglers kept queueing on Wikimedia's only slot, into the
    next beats, until no Wikimedia search finished at all. With a deadline they give up instead."""
    import pytest
    http = h.LiveHttp()
    host = "commons.wikimedia.org"
    sem = http._slot(host)
    sem.acquire()  # busy
    t0 = time.monotonic()
    with http.deadline(time.monotonic() + 0.2), pytest.raises(h.DeadlinePassed):
        http._acquire(host)
    assert time.monotonic() - t0 < 1.0 and not http._fg_waiting.get(host)
    sem.release()
    http._last[host] = time.monotonic() + 30  # paced: next request allowed in 30s
    with http.deadline(time.monotonic() + 5), pytest.raises(h.DeadlinePassed):
        http._wait(host)
    with http.deadline(time.monotonic() + 5):  # a free host within the deadline works as usual
        http._acquire("images-api.nasa.gov").release()
