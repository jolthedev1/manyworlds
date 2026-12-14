import json
from pathlib import Path

import pytest

from studio.schemas.ledger import LicenseType
from studio.sourcing.models import LicenseStatus, MediaKind
from studio.sourcing.sources import registry
from studio.sourcing.sources.base import SourceUnavailable
from studio.sourcing.sources.dvids import DvidsSource
from studio.sourcing.sources.europeana import EuropeanaSource, license_for
from studio.sourcing.sources.nara import NaraSource
from studio.sourcing.sources.openverse import OpenverseSource

FIX = Path(__file__).resolve().parent.parent / "fixtures" / "sourcing" / "json"


class Http:
    def __init__(self, *bodies):
        self.bodies, self.calls = list(bodies), []

    def get_json(self, url, params=None, headers=None):
        self.calls.append((url, params))
        return self.bodies.pop(0)


def test_registered():
    assert {"openverse", "europeana", "nara", "dvids"} <= set(registry())


def test_openverse_live_fixture_only_commercial_licences_as_leads():
    body = json.loads((FIX / "openverse_container_port.json").read_text())
    http = Http(body)
    cs = OpenverseSource().search(http, "container port", MediaKind.photo, limit=6)
    assert cs and http.calls[0][1]["license_type"] == "commercial,modification"
    for c in cs:
        assert c.license_status == LicenseStatus.lead and c.license_type in (
            LicenseType.cc0, LicenseType.public_domain, LicenseType.cc_by, LicenseType.cc_by_sa)
        if c.license_type in (LicenseType.cc_by, LicenseType.cc_by_sa):
            assert c.attribution_text and "CC" in c.attribution_text
    assert OpenverseSource().search(Http(), "x", MediaKind.video) == []


def test_openverse_drops_nc():
    r = {"id": "1", "url": "https://x/y.jpg", "license": "by-nc", "title": "t"}
    assert OpenverseSource()._candidate(r, "q") is None


def test_europeana_gated_and_maps_rights(monkeypatch):
    monkeypatch.delenv("STUDIO_EUROPEANA", raising=False)
    with pytest.raises(SourceUnavailable, match="X-Api-Key"):
        EuropeanaSource()
    monkeypatch.setenv("STUDIO_EUROPEANA", "1")
    assert license_for("http://creativecommons.org/publicdomain/mark/1.0/") == LicenseType.public_domain
    assert license_for("http://creativecommons.org/licenses/by-nc/4.0/") is None
    assert license_for("http://rightsstatements.org/vocab/InC/1.0/") is None
    body = {"items": [
        {"id": "/123/abc", "title": ["Steel works, 1950"], "rights": ["http://creativecommons.org/licenses/by-sa/4.0/"],
         "edmIsShownBy": ["https://media.example/steel.jpg"], "edmPreview": ["https://thumb/x.jpg"],
         "dataProvider": ["Museum X"], "guid": "https://www.europeana.eu/item/123/abc", "year": ["1950"]},
        {"id": "/9/nc", "title": ["NC"], "rights": ["http://creativecommons.org/licenses/by-nc/4.0/"],
         "edmIsShownBy": ["https://m/x.jpg"]}]}
    http = Http(body)
    [c] = EuropeanaSource().search(http, "steel works", MediaKind.photo)
    assert c.license_type == LicenseType.cc_by_sa and "Museum X" in c.attribution_text and "share-alike" in c.restrictions
    assert http.calls[0][1]["reusability"] == "open" and http.calls[0][1]["qf"] == "TYPE:IMAGE"
    assert "wskey" not in http.calls[0][1]  # key travels as a proxy-injected header


def test_nara_only_unrestricted_records(monkeypatch):
    monkeypatch.setenv("STUDIO_NARA", "1")
    rec = lambda nid, status, typ: {"_source": {"record": {  # noqa: E731
        "naId": nid, "title": f"Assembly line {nid}", "useRestriction": {"status": status},
        "productionDates": [{"year": 1943}],
        "digitalObjects": [{"objectType": typ, "objectUrl": f"https://s3.amazonaws.com/NARAprodstorage/{nid}.mp4"}]}}}
    body = {"body": {"hits": {"hits": [rec(1, "Unrestricted", "Video (MP4)"), rec(2, "Restricted - Fully", "Video (MP4)"),
                                       rec(3, "Unrestricted", "Image (JPG)")]}}}
    cs = NaraSource().search(Http(body), "assembly line", MediaKind.video)
    assert [c.provider_id for c in cs] == ["1"] and cs[0].date == "1943" and cs[0].license_status == LicenseStatus.lead
    assert cs[0].page_url == "https://catalog.archives.gov/id/1"


def test_dvids_needs_relay_and_excludes_third_party(monkeypatch):
    monkeypatch.delenv("DVIDS_RELAY_URL", raising=False)
    with pytest.raises(SourceUnavailable, match="relay"):
        DvidsSource()
    monkeypatch.setenv("DVIDS_RELAY_URL", "https://relay.example/dvids")
    body = {"results": [
        {"id": "video:1", "title": "USS ship underway", "url": "https://www.dvidshub.net/video/1",
         "credit": [{"name": "Petty Officer 2nd Class Jane Roe", "unit_name": "USS Example"}], "thumbnail": {"url": "https://t/1.jpg"}},
        {"id": "video:2", "title": "Contractor promo", "credit": [{"name": "Acme Defense Inc."}]}]}
    http = Http(body, {"results": {"files": [{"src": "https://cdn/4k.mp4", "width": 3840}, {"src": "https://cdn/hd.mp4", "width": 1920}]}})
    src = DvidsSource()
    [c] = src.search(http, "ship", MediaKind.video)
    assert c.provider_id == "video:1" and "endorsement" in c.restrictions[0]
    assert http.calls[0][0] == "https://relay.example/dvids/search" and "api_key" not in http.calls[0][1]
    assert src.resolve_download(http, c) == "https://cdn/hd.mp4"


def test_openverse_token_is_minted_renewed_and_sent_to_the_api_only(monkeypatch):
    from studio.sourcing.sources.openverse import API, TOKEN_URL, OpenverseSource
    import studio.sourcing.sources.openverse as ov

    class Http:
        def __init__(self):
            self.posts, self.gets = [], []

        def post_form(self, url, data, headers=None):
            self.posts.append((url, data["grant_type"]))
            return {"access_token": f"tok{len(self.posts)}", "expires_in": 3600}

        def get_json(self, url, params=None, headers=None):
            self.gets.append((url, headers))
            return {"results": [{"id": "a", "url": "https://live.staticflickr.com/1/a.jpg", "license": "by",
                                 "title": "Jet", "thumbnail": "https://api.openverse.org/v1/images/a/thumb/"}]}

    now = [1000.0]
    monkeypatch.setattr(ov.time, "time", lambda: now[0])
    src, http = OpenverseSource("id", "secret"), Http()
    assert src.max_queries == 4
    c = src.search(http, "jet", MediaKind.photo)[0]
    src.search(http, "jet 2", MediaKind.photo)
    assert http.posts == [(TOKEN_URL, "client_credentials")]  # one mint, reused
    assert all(u == API and h == {"Authorization": "Bearer tok1"} for u, h in http.gets)
    assert src.headers() == {}  # never attached to downloads from live.staticflickr.com
    assert c.download_url.startswith("https://live.staticflickr.com/")
    now[0] += 3400  # within five minutes of expiry: renewed
    src.search(http, "jet 3", MediaKind.photo)
    assert len(http.posts) == 2 and http.gets[-1][1] == {"Authorization": "Bearer tok2"}
    anon = OpenverseSource(None, None)
    monkeypatch.delenv("OPENVERSE_CLIENT_ID", raising=False)
    assert OpenverseSource().max_queries == 2 and anon._auth(http) == {}
