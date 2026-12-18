"""Wikimedia category browsing + busy retry, and LOC master-TIFF downloads (sourcing v2 additions)."""

from __future__ import annotations

import pytest

from studio.schemas.ledger import LicenseType
from studio.sourcing.http import HttpError
from studio.sourcing.models import LicenseStatus, MediaKind, SourceCandidate
from studio.sourcing.sources import wikimedia as wm
from studio.sourcing.sources.loc import LibraryOfCongressSource
from studio.sourcing.sources.wikimedia import SearchBusy, WikimediaSource


def _page(title, width=4000, mime="image/jpeg", lic="CC BY-SA 4.0"):
    return {"pageid": abs(hash(title)) % 10**6, "title": title, "imageinfo": [{
        "url": f"https://upload.wikimedia.org/wikipedia/commons/a/ab/{title[5:].replace(' ', '_')}",
        "descriptionurl": f"https://commons.wikimedia.org/wiki/{title.replace(' ', '_')}",
        "thumburl": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/x.jpg/640px-x.jpg",
        "width": width, "height": width * 2 // 3, "mime": mime,
        "extmetadata": {"LicenseShortName": {"value": lic}, "Artist": {"value": "Someone"},
                        "LicenseUrl": {"value": "https://creativecommons.org/licenses/by-sa/4.0"}}}]}


class CatHttp:
    """Answers categorymembers queries from a little category tree."""

    def __init__(self, tree: dict[str, dict]):
        self.tree, self.calls = tree, []

    def get_json(self, url, params=None, headers=None):
        self.calls.append(dict(params))
        if params.get("list") == "categorymembers":
            subs = self.tree.get(params["cmtitle"], {}).get("subcats", [])
            return {"query": {"categorymembers": [{"title": s} for s in subs]}}
        if params.get("generator") == "categorymembers":
            files = self.tree.get(params["gcmtitle"], {}).get("files", [])
            return {"query": {"pages": [_page(f) for f in files]}}
        raise AssertionError(params)


def test_browse_category_walks_subcategories_and_dedupes():
    tree = {"Category:United Airlines airport check-ins": {
                "files": ["File:A United counter in Terminal 7 of LAX.jpg", "File:Kiosks.jpg"],
                "subcats": ["Category:United Airlines check-ins at SFO"]},
            "Category:United Airlines check-ins at SFO": {"files": ["File:Kiosks.jpg", "File:SFO hall.jpg"]}}
    http = CatHttp(tree)
    out = WikimediaSource().browse_category(http, "United Airlines airport check-ins", depth=1)
    assert [c.provider_id for c in out] == ["File:A United counter in Terminal 7 of LAX.jpg", "File:Kiosks.jpg",
                                            "File:SFO hall.jpg"]
    assert all(c.license_type == LicenseType.cc_by_sa and c.license_status == LicenseStatus.lead for c in out)
    assert out[0].query == "Category:United Airlines airport check-ins"
    # depth 0 never asks for subcategories
    http0 = CatHttp(tree)
    assert len(WikimediaSource().browse_category(http0, "Category:United Airlines airport check-ins")) == 2
    assert not any(p.get("list") == "categorymembers" for p in http0.calls)


def test_browse_category_filters_small_files_and_wrong_kind():
    tree = {"Category:X": {"files": ["File:big.jpg", "File:small.jpg"]}}

    class Http(CatHttp):
        def get_json(self, url, params=None, headers=None):
            d = super().get_json(url, params, headers)
            for p in (d.get("query") or {}).get("pages") or []:
                if p["title"] == "File:small.jpg":
                    p["imageinfo"][0]["width"] = 800
            return d

    out = WikimediaSource().browse_category(Http(tree), "X", min_width=1920)
    assert [c.provider_id for c in out] == ["File:big.jpg"]
    assert WikimediaSource().browse_category(Http(tree), "X", kind=MediaKind.video) == []


def test_search_retries_when_cirrussearch_is_busy(monkeypatch):
    monkeypatch.setattr(wm.time, "sleep", lambda s: None)
    answers = [{"error": {"code": "cirrussearch-too-busy-error", "info": "Search is currently too busy"}},
               {"query": {"pages": [_page("File:United 787.jpg")]}}]

    class Http:
        def get_json(self, url, params=None, headers=None):
            return answers.pop(0)

    out = WikimediaSource().search(Http(), "United 787", MediaKind.photo)
    assert [c.provider_id for c in out] == ["File:United 787.jpg"] and not answers


def test_busy_retries_are_bounded_and_other_errors_are_not_retried(monkeypatch):
    monkeypatch.setattr(wm.time, "sleep", lambda s: None)
    calls = []

    class Busy:
        def get_json(self, url, params=None, headers=None):
            calls.append(1)
            return {"error": {"code": "cirrussearch-too-busy-error", "info": "busy"}}

    with pytest.raises(SearchBusy):
        WikimediaSource().search(Busy(), "q", MediaKind.photo)
    assert len(calls) == WikimediaSource.busy_retries + 1

    calls.clear()

    class Bad:
        def get_json(self, url, params=None, headers=None):
            calls.append(1)
            return {"error": {"code": "badvalue", "info": "nope"}}

    with pytest.raises(HttpError) as e:
        WikimediaSource().search(Bad(), "q", MediaKind.photo)
    assert not isinstance(e.value, SearchBusy) and len(calls) == 1


def _loc_candidate(width=1024):
    return SourceCandidate(provider="loc", provider_id="2014706990", kind=MediaKind.photo, title="Mail 'plane",
                           page_url="https://www.loc.gov/item/2014706990/", width=width, height=699,
                           download_url="https://tile.loc.gov/storage-services/service/pnp/ggbain/26800/26826v.jpg",
                           license_type=LicenseType.public_domain, license_status=LicenseStatus.lead,
                           extra={"item_url": "https://www.loc.gov/item/2014706990/"})


def _loc_item(tiff_size):
    files = [{"mimetype": "image/jpeg", "width": 640, "height": 437,
              "url": "https://tile.loc.gov/storage-services/service/pnp/ggbain/26800/26826r.jpg"},
             {"mimetype": "image/jpeg", "width": 1024, "height": 699,
              "url": "https://tile.loc.gov/storage-services/service/pnp/ggbain/26800/26826v.jpg"}]
    if tiff_size:
        files.append({"mimetype": "image/tiff", "width": 0, "height": 0, "size": tiff_size,
                      "url": "https://tile.loc.gov/storage-services/master/pnp/ggbain/26800/26826u.tif"})
    return {"item": {"rights_advisory": ["No known restrictions on publication."],
                     "reproduction_number": "LC-DIG-ggbain-26826"},
            "resources": [{"files": [files]}]}


class ItemHttp:
    def __init__(self, data):
        self.data = data

    def get_json(self, url, params=None, headers=None):
        return self.data


def test_loc_prefers_the_master_tiff_when_jpegs_are_too_small_for_a_frame():
    c = LibraryOfCongressSource().confirm_license(ItemHttp(_loc_item(16_409_074)), _loc_candidate())
    assert c.download_url.endswith("/master/pnp/ggbain/26800/26826u.tif")
    assert c.extra["master_tiff"] is True and c.extra["jpeg_width"] == 1024
    assert c.license_type == LicenseType.public_domain


def test_loc_keeps_the_jpeg_when_the_master_is_missing_or_too_big():
    c = LibraryOfCongressSource().confirm_license(ItemHttp(_loc_item(None)), _loc_candidate())
    assert c.download_url.endswith("26826v.jpg") and "master_tiff" not in c.extra
    c = LibraryOfCongressSource().confirm_license(ItemHttp(_loc_item(900_000_000)), _loc_candidate())
    assert c.download_url.endswith("26826v.jpg")


def test_youtube_cc_by_template_confirms_cc_by_video():
    text = ("== {{int:license-header}} ==\n{{YouTube CC-BY|SomeSpotter}}\n{{LicenseReview|site=youtube|date=2014}}\n"
            "[[Category:United Airlines]]")
    ok, why = wm.check_wikitext(text, LicenseType.cc_by)
    assert ok, why
    assert not wm.check_wikitext(text, LicenseType.cc_by_sa)[0]


def test_loc_set_items_keep_the_image_the_candidate_shows():
    """A 'Photographs of the ... Courthouse' item holds a file group per photo: the master of another photo
    (here a corridor, the smallest TIFF in the set) must not replace the courtroom the search showed."""
    base = "https://tile.loc.gov/storage-services"

    def grp(n, size):
        return [{"mimetype": "image/tiff", "url": f"{base}/master/pnp/pplot/13800/13822/{n}u.tif", "size": size},
                {"mimetype": "image/jpeg", "url": f"{base}/service/pnp/pplot/13800/13822/{n}_150px.jpg", "width": 150},
                {"mimetype": "image/jpeg", "url": f"{base}/service/pnp/pplot/13800/13822/{n}v.jpg", "width": 1024}]
    item = {"item": {"rights_advisory": ["No known restrictions on publication."]},
            "resources": [{"files": [grp("01738", 30_000_000), grp("01739", 9_000_000)]}]}
    c = SourceCandidate(provider="loc", provider_id="2006678355", kind=MediaKind.photo, title="Dirksen",
                        page_url="https://www.loc.gov/item/2006678355/",
                        preview_url=f"{base}/service/pnp/pplot/13800/13822/01738_150px.jpg",
                        download_url=f"{base}/service/pnp/pplot/13800/13822/01738_150px.jpg", width=150,
                        extra={"item_url": "https://www.loc.gov/item/2006678355/"})
    out = LibraryOfCongressSource().confirm_license(ItemHttp(item), c)
    assert out.download_url.endswith("/13822/01738u.tif")


def test_loc_image_id_ignores_rendition_suffixes():
    from studio.sourcing.sources.loc import _image_id
    a = _image_id("https://tile.loc.gov/storage-services/master/pnp/pplot/13800/13822/01738u.tif")
    assert a == _image_id("https://tile.loc.gov/storage-services/service/pnp/pplot/13800/13822/01738_150px.jpg#h=100")
    assert a == "pplot/13800/13822/01738" != _image_id("https://x/service/pnp/pplot/13800/13822/01739v.jpg")
    assert _image_id("https://tile.loc.gov/image-services/iiif/service:pnp:highsm:12200:12255/full/pct:50/0/default.jpg") \
        == "highsm/12200/12255"


def test_confirm_many_checks_a_shortlist_in_one_request():
    class H:
        def __init__(self):
            self.calls = []

        def get_json(self, url, params=None, headers=None):
            self.calls.append(params)
            return {"query": {"normalized": [{"from": "File:A_b.jpg", "to": "File:A b.jpg"}], "pages": [
                {"title": "File:A b.jpg", "revisions": [{"slots": {"main": {"content": "{{cc-by-sa-2.0}}"}}}]},
                {"title": "File:C.jpg", "revisions": [{"slots": {"main": {"content": "{{copyvio}}{{cc-by-sa-2.0}}"}}}]},
                {"title": "File:D.jpg", "missing": True}]}}

    def cand(t):
        return SourceCandidate(provider="wikimedia", provider_id=t, kind=MediaKind.photo, page_url="u",
                               license_type=LicenseType.cc_by_sa, license_name="CC BY-SA 2.0",
                               license_status=LicenseStatus.lead)
    h = H()
    got = WikimediaSource().confirm_many(h, [cand("File:A_b.jpg"), cand("File:C.jpg"), cand("File:D.jpg")])
    assert len(h.calls) == 1 and h.calls[0]["titles"] == "File:A_b.jpg|File:C.jpg|File:D.jpg"
    assert got["wikimedia:File:A_b.jpg"].license_status == LicenseStatus.confirmed
    assert got["wikimedia:File:C.jpg"].license_status == LicenseStatus.unconfirmed
    assert got["wikimedia:File:D.jpg"].license_status == LicenseStatus.unconfirmed
