"""Media source connectors, offline: every response comes from fixtures/sourcing/cassettes.

Real recordings: wikimedia, loc, nasa, archive. Synthetic (documented shape, no keys): pexels,
pixabay, and two hand-made Wikimedia file pages for the downgrade cases. See
fixtures/sourcing/README.md.
"""

from __future__ import annotations

import json

import pytest

from studio.schemas.ledger import LicenseType
from studio.sourcing.http import ROOT, BlockedHost, CassetteHttp, CassetteMiss
from studio.sourcing.models import LicenseStatus, MediaKind, SourceCandidate
from studio.sourcing.sources import registry, sources_from_env
from studio.sourcing.sources.archive import InternetArchiveSource, licence_for
from studio.sourcing.sources.base import SourceUnavailable
from studio.sourcing.sources.loc import LibraryOfCongressSource
from studio.sourcing.sources.nasa import NasaImagesSource, restrictions_for
from studio.sourcing.sources.paid import GettySource, Pond5Source, ShutterstockSource
from studio.sourcing.sources.pexels import PexelsSource, pick_video_file
from studio.sourcing.sources.pixabay import PixabaySource
from studio.sourcing.sources.wikimedia import WikimediaSource, check_wikitext, classify_license

CASSETTES = ROOT / "fixtures" / "sourcing" / "cassettes"
Q = "airport terminal night"


@pytest.fixture
def http():
    return CassetteHttp(CASSETTES, "replay")


@pytest.fixture
def no_keys(monkeypatch):
    for k in ("PEXELS_API_KEY", "PIXABAY_API_KEY", "STUDIO_ALLOW_PAID_SOURCES", "STORYBLOCKS_API_KEY",
              "POND5_API_KEY", "SHUTTERSTOCK_API_KEY", "GETTY_API_KEY"):
        monkeypatch.delenv(k, raising=False)


def _common(cs: list[SourceCandidate], provider: str, kind: MediaKind):
    assert cs, f"{provider}: no candidates"
    for c in cs:
        assert c.provider == provider and c.kind == kind and c.provider_id and c.page_url.startswith("https://")
        assert c.query
        if c.preview_url:
            assert c.preview_url.startswith("https://")


# ---------------------------------------------------------------- registry, blocked hosts, paid

def test_registry_has_all_connectors():
    reg = registry()
    assert set(reg) == {"pexels", "pixabay", "wikimedia", "loc", "nasa", "archive", "smithsonian",
                        "storyblocks", "pond5", "shutterstock", "getty", "openverse", "europeana", "nara", "dvids"}
    assert all(reg[n].free for n in ("pexels", "pixabay", "wikimedia", "loc", "nasa", "archive"))
    assert not any(reg[n].free for n in ("storyblocks", "pond5", "shutterstock", "getty"))


def test_sources_from_env_skips_keyless_and_paid(no_keys):
    srcs, skipped = sources_from_env("pexels,pixabay,wikimedia,loc,nasa,archive,getty,nope")
    assert [s.name for s in srcs] == ["wikimedia", "loc", "nasa", "archive"]
    assert "PEXELS_API_KEY" in skipped["pexels"] and "PIXABAY_API_KEY" in skipped["pixabay"]
    assert "subscription" in skipped["getty"] and skipped["nope"] == "unknown source"


@pytest.mark.parametrize("url", ["https://www.youtube.com/watch?v=abc", "https://i.ytimg.youtube.com/x.jpg",
                                 "https://youtu.be/abc", "https://vimeo.com/123"])
def test_blocked_hosts_never_fetched(http, url):
    with pytest.raises(BlockedHost):
        http.get_bytes(url)
    with pytest.raises(BlockedHost):
        CassetteHttp(CASSETTES, "record").get_bytes(url)  # record mode would go live: still refused


@pytest.mark.parametrize("cls", [Pond5Source, ShutterstockSource, GettySource])
def test_paid_sources_unavailable(cls, no_keys, monkeypatch):
    with pytest.raises(SourceUnavailable, match="needs a subscription — ask before adding"):
        cls()
    monkeypatch.setenv(cls.key_env, "x")  # a key alone is not enough
    with pytest.raises(SourceUnavailable):
        cls()
    monkeypatch.setenv("STUDIO_ALLOW_PAID_SOURCES", "1")
    src = cls()
    assert src.free is False
    with pytest.raises(NotImplementedError, match="subscription"):
        src.search(None, "x", MediaKind.photo)


# ---------------------------------------------------------------- pexels / pixabay (synthetic cassettes)

def test_pexels_needs_key(no_keys):
    with pytest.raises(SourceUnavailable, match="PEXELS_API_KEY"):
        PexelsSource()


def test_pexels_photos(http, monkeypatch):
    monkeypatch.setenv("PEXELS_API_KEY", "dummy")
    src = PexelsSource()
    assert src.headers() == {"Authorization": "dummy"}
    cs = src.search(http, Q, MediaKind.photo, 8)
    _common(cs, "pexels", MediaKind.photo)
    c = cs[0]
    assert c.provider_id == "9000001" and "synthetic-fixture" in c.page_url
    assert c.license_type == LicenseType.free_stock and c.license_name == "Pexels License"
    assert c.license_status == LicenseStatus.confirmed and c.terms_url == "https://www.pexels.com/license/"
    assert c.attribution_text is None and c.width == 6000 and c.height == 4000
    assert c.preview_url.endswith("w=640") and c.download_url.endswith(".jpeg")
    assert c.creator == "Synthetic Fixture A" and c.creator_url.startswith("https://www.pexels.com/@")


def test_pexels_videos_pick_hd(http):
    cs = PexelsSource(api_key="dummy").search(http, Q, MediaKind.video, 8)
    _common(cs, "pexels", MediaKind.video)
    c = cs[0]
    assert (c.width, c.height) == (1920, 1080) and c.download_url.endswith(".mp4") and "_1920_1080_" in c.download_url
    assert c.duration == 18 and c.title.lower().startswith("synthetic fixture airport terminal")
    assert c.license_type == LicenseType.free_stock and c.license_status == LicenseStatus.confirmed
    assert pick_video_file([{"file_type": "video/mp4", "width": 3840, "link": "a"}])["link"] == "a"


def test_pixabay_needs_key(no_keys):
    with pytest.raises(SourceUnavailable, match="PIXABAY_API_KEY"):
        PixabaySource()


def test_pixabay_photos_and_videos(http, monkeypatch):
    monkeypatch.setenv("PIXABAY_API_KEY", "dummy")
    src = PixabaySource()
    ps = src.search(http, Q, MediaKind.photo, 8)
    _common(ps, "pixabay", MediaKind.photo)
    p = ps[0]
    assert p.license_type == LicenseType.free_stock and p.license_name == "Pixabay Content License"
    assert p.license_status == LicenseStatus.confirmed and p.terms_url == "https://pixabay.com/service/license-summary/"
    assert p.tags == ["airport", "terminal", "night"] and p.preview_url.endswith("_640.jpg")
    assert p.creator == "synthetic_fixture_0" and p.creator_url == "https://pixabay.com/users/synthetic_fixture_0-8000201/"
    vs = src.search(http, Q, MediaKind.video, 8)
    _common(vs, "pixabay", MediaKind.video)
    v = vs[0]
    assert (v.width, v.height) == (1920, 1080) and v.extra["rendition"] == "medium"
    assert v.duration == 21 and v.preview_url.endswith("_small.jpg")


def test_pixabay_key_not_in_cassette_names():
    # the key is a query param; it must not reach recordings or their names
    for p in CASSETTES.glob("pixabay.com-*.json"):
        assert "dummy" not in p.read_text()


# ---------------------------------------------------------------- wikimedia

def test_wikimedia_license_mapping():
    assert classify_license("CC BY-SA 4.0", "cc-by-sa-4.0") == LicenseType.cc_by_sa
    assert classify_license("CC BY-SA 2.5,2.0,1.0") == LicenseType.cc_by_sa
    assert classify_license("CC BY 2.0", "cc-by-2.0") == LicenseType.cc_by
    assert classify_license("CC0", "cc0") == LicenseType.cc0
    assert classify_license("Public domain", "pd") == LicenseType.public_domain
    for bad in ("CC BY-NC-SA 2.0", "CC BY-ND 4.0", "CC BY-NC 3.0", "GFDL", "Fair use", "Attribution",
                "Copyrighted free use", "", "No restrictions"):
        assert classify_license(bad) is None, bad


def _wm_page(short, code="", nonfree=False):
    ext = {"LicenseShortName": {"value": short}, "License": {"value": code},
           "Artist": {"value": '<a href="//commons.wikimedia.org/wiki/User:Someone" title="User:Someone">Some&nbsp;One</a>'},
           "ObjectName": {"value": "Test file"}, "Restrictions": {"value": "trademarked|personality"}}
    if nonfree:
        ext["NonFree"] = {"value": "true"}
    return {"pageid": 1, "title": "File:Test file.jpg", "index": 1,
            "imageinfo": [{"mime": "image/jpeg", "url": "https://upload.wikimedia.org/x.jpg", "width": 4000, "height": 3000,
                           "thumburl": "https://upload.wikimedia.org/thumb/x.jpg/640px-x.jpg", "extmetadata": ext,
                           "descriptionurl": "https://commons.wikimedia.org/wiki/File:Test_file.jpg"}]}


def test_wikimedia_rejects_nc_and_unknown():
    src = WikimediaSource()
    for short, code in [("CC BY-NC-SA 2.0", "cc-by-nc-sa-2.0"), ("GFDL", "gfdl"), ("Fair use", ""), ("", "")]:
        c = src._candidate(_wm_page(short, code), MediaKind.photo, "q")
        assert c.license_status == LicenseStatus.unconfirmed and c.license_type is None, short
        assert "not an accepted free licence" in c.license_note
    c = src._candidate(_wm_page("CC BY-SA 4.0", "cc-by-sa-4.0", nonfree=True), MediaKind.photo, "q")
    assert c.license_status == LicenseStatus.unconfirmed
    c = src._candidate(_wm_page("CC BY-SA 4.0", "cc-by-sa-4.0"), MediaKind.photo, "q")
    assert c.license_type == LicenseType.cc_by_sa and c.license_status == LicenseStatus.lead
    assert c.creator == "Some One" and c.creator_url == "https://commons.wikimedia.org/wiki/User:Someone"
    assert c.attribution_text.startswith('"Test file" by Some One, CC BY-SA 4.0') and c.attribution_text.endswith(
        "via Wikimedia Commons")
    assert c.restrictions == ["trademarked", "personality"]


def test_wikimedia_wikitext_checks():
    ok, _ = check_wikitext("=={{int:license-header}}==\n{{self|cc-by-sa-4.0}}", LicenseType.cc_by_sa)
    assert ok
    assert check_wikitext("{{Information|permission={{cc-by-2.0}}}}", LicenseType.cc_by)[0]
    assert check_wikitext("{{Information|description=x|permission=CC BY-SA 3.0|other versions=}}", LicenseType.cc_by_sa)[0]
    assert check_wikitext("{{PD-USGov-NASA}}", LicenseType.public_domain)[0]
    assert check_wikitext("{{Cc-zero}}", LicenseType.cc0)[0]
    assert check_wikitext("{{self|GFDL|cc-by-sa-all|migration=redundant}}", LicenseType.cc_by_sa)[0]
    ok, why = check_wikitext("{{cc-by-sa-4.0}}\n{{copyvio|source is a news site}}", LicenseType.cc_by_sa)
    assert not ok and "copyvio" in why
    ok, why = check_wikitext("{{delete|reason=out of scope|subpage=File:X|year=2026}}\n{{cc-by-4.0}}", LicenseType.cc_by)
    assert not ok and "delete" in why
    assert not check_wikitext("{{No permission since|month=May|year=2026}}{{cc-by-4.0}}", LicenseType.cc_by)[0]
    ok, why = check_wikitext("{{cc-by-nc-sa-2.0}}", LicenseType.cc_by_sa)
    assert not ok and "nc/nd" in why
    assert not check_wikitext("{{Information|description=x}}", LicenseType.cc_by)[0]
    assert check_wikitext("<!-- {{copyvio}} -->{{cc-by-4.0}}", LicenseType.cc_by)[0]  # commented out: ignored


def test_wikimedia_search_photos(http):
    src = WikimediaSource()
    cs = src.search(http, "jet engine", MediaKind.photo, 8)
    _common(cs, "wikimedia", MediaKind.photo)
    for c in cs:
        assert c.provider_id.startswith("File:") and c.download_url.startswith("https://upload.wikimedia.org/")
        assert c.width and c.height
        if c.license_type is None:
            assert c.license_status == LicenseStatus.unconfirmed
        else:
            assert c.license_type in (LicenseType.public_domain, LicenseType.cc0, LicenseType.cc_by, LicenseType.cc_by_sa)
            assert c.license_status == LicenseStatus.lead and c.attribution_text.endswith("via Wikimedia Commons")
            assert c.preview_url.startswith("https://upload.wikimedia.org/") and "utm_" not in c.preview_url
            if c.license_type in (LicenseType.cc_by, LicenseType.cc_by_sa):
                assert c.license_url and c.creator


def test_wikimedia_confirm_upgrades_real_page(http):
    src = WikimediaSource()
    cs = [c for c in src.search(http, "jet engine", MediaKind.photo, 8) if c.license_status == LicenseStatus.lead]
    confirmed = [src.confirm_license(http, c) for c in cs[:4]]
    assert any(c.license_status == LicenseStatus.confirmed for c in confirmed)
    for c in confirmed:
        assert c.license_status in (LicenseStatus.confirmed, LicenseStatus.unconfirmed)
        if c.license_status == LicenseStatus.confirmed:
            assert "cross-checked" in c.license_note


def test_wikimedia_confirm_downgrades_synthetic_pages(http):
    src = WikimediaSource()
    base = src._candidate(_wm_page("CC BY-SA 4.0", "cc-by-sa-4.0"), MediaKind.photo, "q")
    for title, needle in [("File:Synthetic fixture copyvio.jpg", "copyvio"),
                          ("File:Synthetic fixture license mismatch.jpg", "cc_by_sa but file page has")]:
        c = src.confirm_license(http, base.model_copy(update={"provider_id": title}))
        assert c.license_status == LicenseStatus.unconfirmed and needle in c.license_note, c.license_note


def test_wikimedia_video(http):
    cs = WikimediaSource().search(http, "jet engine", MediaKind.video, 8)
    _common(cs, "wikimedia", MediaKind.video)
    assert all(c.extra["mime"].startswith(("video/", "application/ogg")) for c in cs)
    assert any(c.duration for c in cs)


# ---------------------------------------------------------------- loc

def test_loc_search(http):
    cs = LibraryOfCongressSource().search(http, Q, MediaKind.photo, 8)
    _common(cs, "loc", MediaKind.photo)
    for c in cs:
        assert c.preview_url.startswith("https://tile.loc.gov/") and c.download_url.startswith("https://tile.loc.gov/")
        if c.license_type is not None:
            assert c.license_type == LicenseType.public_domain and c.license_status == LicenseStatus.lead
            assert "verify" in c.license_note
        else:
            assert c.license_status == LicenseStatus.unconfirmed
    assert LibraryOfCongressSource().search(http, Q, MediaKind.video, 8) == []


def test_loc_confirm_license(http):
    src = LibraryOfCongressSource()
    cs = src.search(http, Q, MediaKind.photo, 8)
    leads = [c for c in cs[:4] if c.license_status == LicenseStatus.lead]
    assert leads
    c = src.confirm_license(http, leads[0])
    assert c.license_type == LicenseType.public_domain and c.license_status == LicenseStatus.lead
    assert c.license_note.startswith("LOC rights advisory: verify")
    assert c.attribution_text.startswith("Library of Congress")
    assert c.download_url.endswith(".jpg") and (c.width or 0) >= leads[0].width
    # an item whose advisory is anything else is refused
    bad = src.confirm_license(http, cs[0].model_copy(update={"extra": {"item_url": "https://www.loc.gov/item/synthetic-fixture-restricted/"}}))
    assert bad.license_type is None and bad.license_status == LicenseStatus.unconfirmed
    assert bad.license_note.startswith("not confirmed")


# ---------------------------------------------------------------- nasa

def test_nasa_search_and_resolve(http):
    src = NasaImagesSource()
    cs = src.search(http, "jet engine", MediaKind.photo, 8)
    _common(cs, "nasa", MediaKind.photo)
    for c in cs:
        assert c.license_type == LicenseType.public_domain and c.license_status == LicenseStatus.lead
        assert "NASA media guidelines" in c.license_note and c.page_url.startswith("https://images.nasa.gov/details/")
    url = src.resolve_download(http, cs[0])
    assert url.startswith("https://images-assets.nasa.gov/image/") and url.lower().endswith((".jpg", ".png", ".tif"))
    assert "~thumb" not in url and "~small" not in url


def test_nasa_video_resolve(http):
    src = NasaImagesSource()
    cs = src.search(http, "jet engine", MediaKind.video, 8)
    _common(cs, "nasa", MediaKind.video)
    url = src.resolve_download(http, cs[0])
    assert url.startswith("https://images-assets.nasa.gov/video/") and url.endswith(".mp4") and " " not in url


def test_nasa_restrictions():
    assert restrictions_for({"photographer": "NASA/Bill Ingalls", "title": "Launch"}) == []
    assert restrictions_for({"photographer": "Courtesy of Boeing", "title": "747"}) == ["third-party credit"]
    assert restrictions_for({"title": "NASA insignia on hangar", "keywords": []}) == ["insignia"]
    assert "insignia" in restrictions_for({"title": "x", "keywords": ["NASA logo"]})


# ---------------------------------------------------------------- archive

def test_archive_licence_filter():
    assert licence_for("http://creativecommons.org/publicdomain/zero/1.0/") == LicenseType.cc0
    assert licence_for("https://creativecommons.org/publicdomain/mark/1.0/") == LicenseType.public_domain
    assert licence_for("http://creativecommons.org/licenses/publicdomain/") == LicenseType.public_domain
    for bad in ("http://creativecommons.org/licenses/by-nc/3.0/", "http://creativecommons.org/licenses/by/4.0/", None, ""):
        assert licence_for(bad) is None


def test_archive_search_and_resolve(http):
    src = InternetArchiveSource()
    vs = src.search(http, "jet engine", MediaKind.video, 8)
    _common(vs, "archive", MediaKind.video)
    for c in vs:
        assert c.license_type in (LicenseType.public_domain, LicenseType.cc0) and c.license_status == LicenseStatus.lead
        assert "uploader-set" in c.license_note
        assert c.preview_url == f"https://archive.org/services/img/{c.provider_id}"
    url = src.resolve_download(http, vs[0])
    assert url.startswith(f"https://archive.org/download/{vs[0].provider_id}/") and url.endswith(".mp4")
    ps = src.search(http, "aircraft hangar", MediaKind.photo, 8)
    _common(ps, "archive", MediaKind.photo)
    assert src.resolve_download(http, ps[0]).lower().endswith((".jpg", ".jpeg", ".png"))


def test_archive_search_query_restricts_licence(http):
    # the recorded request itself carries the licence filter
    hits = [json.loads(p.read_text()) for p in CASSETTES.glob("archive.org-*.json")]
    searches = [h for h in hits if "responseHeader" in h]
    assert searches and all("licenseurl:(*publicdomain*)" in h["responseHeader"]["params"]["qin"] for h in searches)


def test_replay_miss_is_loud(http):
    with pytest.raises(CassetteMiss):
        NasaImagesSource().search(http, "never recorded query xyz", MediaKind.photo, 8)


def test_wikimedia_confirm_is_lenient_on_real_pages(http):
    # recorded real pages include {{self|...}}, {{Information}} + licence, PD-USGov and
    # {{Geograph from structured data}} (licence only in structured data): all should confirm
    src = WikimediaSource()
    for q, kind in [("airport terminal night", MediaKind.photo), ("jet engine", MediaKind.video)]:
        for c in src.search(http, q, kind, 8)[:2 if kind == MediaKind.video else 4]:
            assert src.confirm_license(http, c).license_status == LicenseStatus.confirmed, c.provider_id
