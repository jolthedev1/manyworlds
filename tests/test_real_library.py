"""Real-image library stage (studio.sourcing.real_library): needs parsing, editorial rules, pick, outputs."""

from __future__ import annotations

import io
import json

from PIL import Image, ImageDraw

from studio.schemas.ledger import LicenseType
from studio.sourcing import real_library as rl
from studio.sourcing.models import LicenseStatus, MediaKind, SourceCandidate
from studio.sourcing.sources.loc import LibraryOfCongressSource
from studio.sourcing.sources.wikimedia import WikimediaSource, bucket_url

VISUALS = """# Visual needs

| Beat | Time | Stage component | Real photo (licensed) | Plate (generated, no people or brands) | Spine |
|---|---|---|---|---|---|
| P01 | 0:00 | full-bleed photo (≥1600 px) or `photo_prop` | Chicago O'Hare terminal or concourse interior. Search Commons for "O'Hare Terminal 3". CC BY-SA is fine. | — | — |
| P02 | 0:17 | `illustration_plate` | — | A leather wallet holding a cream pass card. | — |
| P05 | 0:54 | `portrait_frame` (Crandall) **only if licensed** | Robert Crandall portrait (check Commons; a CC event photo may exist). Federal Reserve H.15 table page as a `doc_quote` thumb (public domain). | — | — |
| P11 | 3:06 | `photo_prop` (aircraft) | An American Airlines aircraft from 1985–2000 in the polished-metal livery: an MD-80, DC-10 or 767. Commons has many CC BY-SA spotter photos (e.g. the Jon Proctor collection, CC BY-SA 2.0). | A tray table. | S3 |
| P12 | 3:23 | ForeverScale | Optional: a Dallas skyline from the late 1980s (Commons or LoC) as a `photo_prop` | — | S3 |
| P27 | 7:48 | pill | AMR Chapter 11 press release page (Nov 29, 2011) as a `doc_quote` thumb. It is a company document; use a small thumb plus a retypeset line only. | — | S8 |
| P32 | 9:17 | P01 photo returns | Same as P01 | — | S9 |
"""


def test_parse_visuals_reads_photo_needs_and_routes_documents_and_plates():
    needs, other = rl.parse_visuals(VISUALS)
    by = {n.id: n for n in needs}
    assert set(by) == {"P01", "P05", "P11", "P12"}  # P02 is plate-only, P27 a document
    assert by["P01"].use == "backdrop" and by["P01"].beats == ["P01", "P32"]
    assert "O'Hare Terminal 3" in by["P01"].entities
    assert by["P05"].use == "portrait" and by["P05"].person == "Robert Crandall" and by["P05"].max_items == 1
    assert by["P11"].era == (1985, 2000)
    assert by["P11"].entities == ["American Airlines", "MD-80", "DC-10", "767"]  # no "Commons", "CC BY", "Jon Proctor" aside
    assert by["P12"].optional and by["P12"].era == (1985, 1989)
    kinds = {(o["beat"], o["kind"]) for o in other}
    assert ("P02", "plate") in kinds and ("P11", "plate") in kinds
    assert ("P05", "document") in kinds and ("P27", "document") in kinds


def test_entities_drop_workflow_words_and_contained_phrases():
    e = rl.entities_of("An American Airlines 767 at London Heathrow. Search Commons; CC BY-SA is fine. American jets.")
    assert e == ["American Airlines", "London Heathrow", "767"]


def test_era_and_year_parsing():
    assert rl.era_of("from 1985–2000") == (1985, 2000)
    assert rl.era_of("the late 1980s") == (1985, 1989)
    assert rl.era_of("1990s") == (1990, 1999)

    def c(title, date=None):
        return SourceCandidate(provider="wikimedia", provider_id=f"File:{title}", kind=MediaKind.photo, title=title,
                               page_url="u", date=date)
    assert rl.year_of(c("12aq - American Airlines Airbus A300-605R, N7083A@MIA,24.01.1998 - Flickr")) == 1998
    assert rl.year_of(c("AA MD-80 departing SFO 3-31-09")) == 2009
    assert rl.year_of(c("N14061 A300 MIA 03JUN94")) is None or rl.year_of(c("N14061 A300 MIA 03JUN94")) == 1994
    assert rl.year_of(c("x", date="1981-10-07")) == 1981
    assert rl.year_of(c("plain name")) is None


def test_duplicate_reuploads_share_a_stem():
    def c(pid):
        return SourceCandidate(provider="wikimedia", provider_id=pid, kind=MediaKind.photo, page_url="u")
    assert rl.stem(c("File:A tale of two (2735757295) (3).jpg")) == rl.stem(c("File:Other name (2735757295).jpg"))
    assert rl.stem(c("File:EM AA (2).jpg")) == rl.stem(c("File:EM AA.jpg"))


def _cand(title, w=3000, h=2000, lic=LicenseType.cc_by_sa, date=None, creator="Ann", provider="wikimedia", query="",
          status=LicenseStatus.lead):
    return SourceCandidate(provider=provider, provider_id=f"File:{title}.jpg", kind=MediaKind.photo, title=title,
                           page_url=f"https://commons.wikimedia.org/wiki/File:{title}.jpg",
                           preview_url=f"https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/{title}.jpg/640px-x.jpg",
                           download_url=f"https://upload.wikimedia.org/wikipedia/commons/a/ab/{title}.jpg",
                           width=w, height=h, date=date, creator=creator, license_type=lic,
                           license_name="CC BY-SA 2.0" if lic == LicenseType.cc_by_sa else "Public domain",
                           license_status=status, query=query, extra={"mime": "image/jpeg"},
                           attribution_text=f'"{title}" by {creator}')


def test_editorial_rules_reject_what_a_person_rejected():
    plane = rl.Need(id="P11", brief="American Airlines MD-80 1985-2000", entities=["American Airlines", "MD-80"],
                    era=(1985, 2000))
    assert rl.reject_reason(_cand("American MD-80 being scrapped at Roswell"), plane).startswith("subject")
    assert rl.reject_reason(_cand("American Airlines Flight 11 memorial"), plane).startswith("subject")
    assert rl.reject_reason(_cand("AA MD-80", w=800, h=600), plane).startswith("too small")
    assert rl.reject_reason(_cand("AA MD-80 2019", date="2019-05-01"), plane).startswith("wrong era")
    assert rl.reject_reason(_cand("AA MD-80", lic=None, status=LicenseStatus.unconfirmed), plane).startswith("licence")
    assert rl.reject_reason(_cand("AA MD-80", date="1992-01-01"), plane) is None
    hall = rl.Need(id="P01", brief="O'Hare terminal", use="backdrop", entities=["O'Hare"])
    assert rl.reject_reason(_cand("O'Hare terminal", w=1500, h=2400), hall) == "not landscape (backdrop)"
    face = rl.Need(id="P05", brief="Robert Crandall portrait", use="portrait", person="Robert Crandall")
    assert rl.reject_reason(_cand("Robert L. Crandall 01", w=402, h=490), face) is None
    assert rl.reject_reason(_cand("Some executive", w=402, h=490), face) == "does not name the person"


def test_score_prefers_in_era_relevant_landscape():
    need = rl.Need(id="P11", brief="American Airlines MD-80", entities=["American Airlines", "MD-80"], era=(1985, 2000))
    good = _cand("American Airlines MD-80 at DFW", date="1990-01-01")
    late = _cand("American Airlines MD-80 at DFW", date="2003-01-01")
    vague = _cand("Airport scene", date="1990-01-01")
    assert rl.score(good, need) > rl.score(late, need) > 0
    assert rl.score(good, need) > rl.score(vague, need)


def _jpeg(seed: int) -> bytes:
    im = Image.new("RGB", (64, 48), (seed * 37 % 255, seed * 91 % 255, seed * 53 % 255))
    d = ImageDraw.Draw(im)
    for i in range(seed % 7 + 1):
        d.rectangle([(i * 9 + seed) % 60, (i * 5) % 40, (i * 9 + seed) % 60 + 6, (i * 5) % 40 + 20], fill=(255, 255, 255))
    if seed % 2:
        im = im.transpose(Image.FLIP_LEFT_RIGHT)
    b = io.BytesIO()
    im.save(b, "JPEG")
    return b.getvalue()


class FakeHttp:
    def __init__(self, same=()):
        self.urls, self.same = [], set(same)

    def get_bytes(self, url, headers=None, max_bytes=None):
        self.urls.append(url)
        if any(s in url for s in self.same):
            return _jpeg(1)
        return _jpeg(abs(hash(url)) % 997 + 2)


class FakeWiki:
    def __init__(self, cats: dict[str, list[SourceCandidate]], index: dict[str, list[str]]):
        self.cats, self.index, self.browsed = cats, index, []

    def find_categories(self, http, text, limit=10):
        return self.index.get(text, [])

    def subcategories(self, http, cat, limit=50):
        return []

    def browse_category(self, http, cat, kind, limit=50, depth=0, min_width=0, oldest_first=False):
        self.browsed.append(cat)
        return [c.model_copy(update={"query": cat}) for c in self.cats.get(cat, [])]

    def confirm_license(self, http, c):
        if "nopage" in c.title:
            return c.model_copy(update={"license_status": LicenseStatus.unconfirmed})
        return c.model_copy(update={"license_status": LicenseStatus.confirmed})


def test_stage_plans_picks_dedupes_and_writes_ledger_ready_outputs(tmp_path):
    cats = {
        "Category:McDonnell Douglas MD-80 of American Airlines": [
            _cand("American Airlines MD-80 DFW 1990", date="1990-03-01", creator="Ann"),
            _cand("American Airlines MD-80 BOS 1991", date="1991-03-01", creator="Ann"),  # same photographer
            _cand("American Airlines MD-80 LAX 1995", date="1995-03-01", creator="Bob"),
            _cand("American Airlines MD-80 scrapped", date="2014-03-01", creator="Cy"),
            _cand("American Airlines MD-80 nopage 1992", date="1992-03-01", creator="Dee"),
        ],
        "Category:American Airlines Flight 191": [_cand("wreck")],
    }
    index = {"MD-80 American Airlines": ["Category:McDonnell Douglas MD-80 of American Airlines",
                                         "Category:American Airlines Flight 191"],
             "American Airlines": ["Category:McDonnell Douglas MD-80 of American Airlines"]}
    wiki = FakeWiki(cats, index)
    http = FakeHttp()
    stage = rl.RealLibraryStage(http, {"wikimedia": wiki}, workdir=tmp_path, log=lambda *_: None, sleep=lambda s: None)
    plane = rl.Need(id="P11", brief="An American Airlines aircraft from 1985–2000: an MD-80",
                    entities=["American Airlines", "MD-80"], era=(1985, 2000), max_items=3)
    court = rl.Need(id="P25", brief="Dirksen courthouse", entities=["Dirksen"])
    plan = stage.plan(plane)
    assert plan["categories"] == ["Category:McDonnell Douglas MD-80 of American Airlines"]  # accident category dropped
    report = stage.run([plane, court], [{"beat": "P02", "kind": "plate", "brief": "wallet"}], video_id="ep")
    titles = [p.candidate.title for p in report.picks]
    assert titles[0] in ("American Airlines MD-80 DFW 1990", "American Airlines MD-80 BOS 1991")
    assert "American Airlines MD-80 LAX 1995" in titles
    assert sum(t.endswith(("DFW 1990", "BOS 1991")) for t in titles) == 1  # one per photographer
    assert not any("scrapped" in t or "nopage" in t for t in titles)
    assert {g["need"] for g in report.gaps} == {"P25", "P02"}
    # downloads go to the thumbnail tier, never the original
    assert all("/thumb/" in u for u in http.urls if "upload.wikimedia.org" in u)
    rows = rl.write_outputs(report, tmp_path, "ep")
    assert {"manifest.json", "credits_draft.txt", "ledger_draft.json", "notes.md", "real_sheet.jpg"} <= {
        p.name for p in tmp_path.iterdir()}
    m = json.loads((tmp_path / "manifest.json").read_text())
    assert m[0]["suggested_use"] == "prop" and m[0]["license_type"] == "cc_by_sa" and m[0]["file"].endswith(".jpg")
    ledger = json.loads((tmp_path / "ledger_draft.json").read_text())
    assert len(ledger) == len(rows) and all(e["attribution_text"] and e["source_url"] for e in ledger)
    notes = (tmp_path / "notes.md").read_text()
    assert "P25" in notes and "plate" in notes and "Share-alike" in notes
    cmp = rl.compare(rows, [f"wikimedia:{p.candidate.provider_id}" for p in report.picks] + ["loc:missing"])
    assert cmp["matched"] == len(rows) and cmp["missed"] == ["loc:missing"]


def test_near_duplicate_previews_are_dropped(tmp_path):
    cats = {"Category:Admirals Club": [_cand("Admirals Club lounge A", creator="A"), _cand("Admirals Club lounge B", creator="B"),
                           _cand("Admirals Club lounge C", creator="C")]}
    http = FakeHttp(same=("Admirals Club lounge A", "Admirals Club lounge B"))
    stage = rl.RealLibraryStage(http, {"wikimedia": FakeWiki(cats, {"Admirals Club": ["Category:Admirals Club"]})},
                                workdir=tmp_path, log=lambda *_: None, sleep=lambda s: None)
    need = rl.Need(id="X", brief="Admirals Club lounge", entities=["Admirals Club"], max_items=3)
    report = stage.run([need], download=False)
    assert len(report.picks) == 2 and report.rejected.get("near-duplicate") == 1


def test_pins_skip_editorial_rules_but_not_the_licence_gate(tmp_path):
    class PinWiki(FakeWiki):
        def file_candidates(self, http, titles):
            return [_cand(t.removeprefix("File:").removesuffix(".jpg"), w=616, h=931) for t in titles]
    stage = rl.RealLibraryStage(FakeHttp(), {"wikimedia": PinWiki({}, {})}, workdir=tmp_path, log=lambda *_: None, sleep=lambda s: None)
    need = rl.Need(id="X-AD", brief="ad", use="backdrop", pins=["wikimedia:File:Think of her.jpg",
                                                                  "wikimedia:File:nopage.jpg"])
    report = stage.run([need], download=False)
    assert [p.candidate.title for p in report.picks] == ["Think of her"]  # small + portrait, but a person chose it


def test_load_needs_merges_pins_into_visuals_needs(tmp_path):
    needs, _ = rl.parse_visuals(VISUALS)
    p = tmp_path / "n.yaml"
    p.write_text("- id: P05\n  pins: ['wikimedia:File:Robert L. Crandall 01.png']\n"
                 "- id: X-CLUB\n  brief: American Airlines Admirals Club lounge\n  era: [2000, 2012]\n")
    out = rl.load_needs(p, needs)
    by = {n.id: n for n in out}
    assert by["P05"].pins == ["wikimedia:File:Robert L. Crandall 01.png"] and by["P05"].person == "Robert Crandall"
    assert by["X-CLUB"].era == (2000, 2012) and "Admirals Club" in " ".join(by["X-CLUB"].entities)


def test_wikimedia_bucket_url_never_asks_for_an_original():
    u = "https://upload.wikimedia.org/wikipedia/commons/a/ab/X.jpg"
    assert bucket_url(u, 6000, "image/jpeg") == ("https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/X.jpg/1920px-X.jpg", 1920)
    assert bucket_url(u, 1800, "image/jpeg") == ("https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/X.jpg/1280px-X.jpg", 1280)
    assert bucket_url(u, 100, "image/jpeg") == (u, 100)
    assert bucket_url(u, 6000, "image/tiff") == (u, 6000)


def test_wikimedia_find_categories_and_file_candidates():
    class H:
        def __init__(self):
            self.params = []

        def get_json(self, url, params=None, headers=None):
            self.params.append(params)
            if params.get("list") == "search":
                return {"query": {"search": [{"title": "Category:Admirals Club"}]}}
            t = params["titles"].split("|")[0]
            return {"query": {"pages": [{"title": t, "imageinfo": [{
                "url": "https://upload.wikimedia.org/wikipedia/commons/a/ab/A.jpg", "thumburl": None, "width": 3000,
                "height": 2000, "mime": "image/jpeg", "extmetadata": {"LicenseShortName": {"value": "CC BY 2.0"}}}]}]}}
    h, w = H(), WikimediaSource()
    assert w.find_categories(h, "Admirals Club") == ["Category:Admirals Club"]
    assert h.params[0]["srnamespace"] == "14"
    cs = w.file_candidates(h, ["A.jpg"])
    assert cs[0].provider_id == "File:A.jpg" and cs[0].license_type == LicenseType.cc_by


def test_loc_item_builds_a_candidate_from_the_item_page():
    class H:
        def get_json(self, url, params=None, headers=None):
            assert url == "https://www.loc.gov/item/2011630452/"
            return {"item": {"title": "O'Hare airport terminal", "date": "1980-01-01",
                             "image_url": ["https://tile.loc.gov/x/full/pct:50/0/default.jpg#h=2237&w=3000"],
                             "rights_advisory": "No known restrictions on publication.",
                             "contributor_names": ["Highsmith, Carol M., 1946-, photographer"]}}
    c = LibraryOfCongressSource().item(H(), "2011630452")
    assert c.width == 3000 and c.license_type == LicenseType.public_domain and c.provider_id == "2011630452"


def test_category_ranking_keeps_the_subject_and_drops_namesakes(tmp_path):
    st = rl.RealLibraryStage(None, {}, workdir=tmp_path, log=lambda *_: None, sleep=lambda s: None)
    sky = rl.Need(id="P12", brief="a Dallas skyline from the late 1980s", entities=["Dallas"])
    got = st._rank_categories(["Category:Dallas", "Category:Josh Dallas", "Category:Dallas skylines",
                               "Category:Dallas College", "Category:Dallas Streetcar", "Category:Atlanta skylines"], sky)
    assert got == ["Category:Dallas skylines", "Category:Dallas"]
    jet = rl.Need(id="P11", brief="American Airlines aircraft", entities=["American Airlines", "MD-80"])
    got = st._rank_categories(["Category:American Airlines Flight 191", "Category:American Airlines",
                               "Category:McDonnell Douglas MD-80 of American Airlines"], jet)
    assert got == ["Category:McDonnell Douglas MD-80 of American Airlines", "Category:American Airlines"]


def test_throttled_downloads_get_one_retry_after_the_penalty_and_existing_files_are_kept(tmp_path):
    from studio.sourcing.http import HttpError

    class Flaky(FakeHttp):
        def __init__(self):
            super().__init__()
            self.fails = {"Lounge B"}

        def get_bytes(self, url, headers=None, max_bytes=None):
            for f in list(self.fails):
                if f"/{f}.jpg/" in url and "1920px" in url:
                    self.fails.discard(f)
                    raise HttpError("429 Your request does not comply with our robot policy")
            return super().get_bytes(url, headers, max_bytes)

    slept = []
    cats = {"Category:Admirals Club": [_cand("Lounge A", creator="a"), _cand("Lounge B", creator="b")]}
    http = Flaky()
    stage = rl.RealLibraryStage(http, {"wikimedia": FakeWiki(cats, {"Admirals Club": ["Category:Admirals Club"]})},
                                workdir=tmp_path, log=lambda *_: None, sleep=slept.append)
    need = rl.Need(id="X", brief="Admirals Club lounge", entities=["Admirals Club"], max_items=2)
    report = stage.run([need])
    assert all(p.file for p in report.picks) and not report.errors and 620.0 in slept
    n_before = len(http.urls)
    report2 = rl.RealLibraryStage(http, stage.sources, workdir=tmp_path, log=lambda *_: None,
                                  sleep=lambda s: None).run([need])
    full = [u for u in http.urls[n_before:] if "1920px" in u]
    assert not full and [p.file for p in report2.picks] == [p.file for p in report.picks]


def test_shrunk_commons_files_are_upgraded_to_the_original_once_and_stop_on_refusal(tmp_path):
    from studio.sourcing.http import HttpError

    class H(FakeHttp):
        def get_bytes(self, url, headers=None, max_bytes=None):
            if "/thumb/" not in url and "Refused" in url:
                self.urls.append(url)
                raise HttpError("429 robot policy")
            if "/thumb/" not in url:
                self.urls.append(url)
                im = Image.new("RGB", (917, 1640), "white")
                b = io.BytesIO()
                im.save(b, "JPEG")
                return b.getvalue()
            return super().get_bytes(url, headers, max_bytes)

    cats = {"Category:Boarding passes": [_cand("Pass Refused", w=917, h=1640, creator="a"),
                                         _cand("Pass Small", w=917, h=1640, creator="b"),
                                         _cand("Pass Big", w=5000, h=3000, creator="c")]}
    http = H()
    stage = rl.RealLibraryStage(http, {"wikimedia": FakeWiki(cats, {"Boarding pass": ["Category:Boarding passes"]})},
                                workdir=tmp_path, log=lambda *_: None, sleep=lambda s: None)
    need = rl.Need(id="X", brief="boarding pass", entities=["Boarding pass"], max_items=3)
    report = stage.run([need])
    originals = [u for u in http.urls if "/thumb/" not in u]
    assert len(originals) == 1  # the first refusal stops the pass; the 5000px file never needed it
    assert any("refused, kept" in e for e in report.errors)


def test_construction_shots_are_rejected_unless_the_brief_asks_for_them():
    hall = rl.Need(id="P24", brief="London Heathrow terminal interior", entities=["London Heathrow"])
    assert rl.reject_reason(_cand("Heathrow Terminal 2 under construction"), hall).startswith("subject")
    site = rl.Need(id="X", brief="Heathrow Terminal 2 construction site", entities=["Heathrow"])
    assert rl.reject_reason(_cand("Heathrow Terminal 2 under construction"), site) is None
    inside = _cand("Heathrow Terminal 3 departures interior")
    outside = _cand("Heathrow Terminal 3 car park")
    assert rl.relevance(inside, hall) > rl.relevance(outside, hall)


def test_vision_is_optional_and_a_failing_ranker_falls_back_to_the_heuristic_once(tmp_path):
    from studio.sourcing.http import HttpError
    cats = {"Category:Admirals Club": [_cand("Admirals Club lounge 2009", w=4000, h=2600, creator="a"),
                                       _cand("Admirals Club", w=1000, h=1400, creator="b")]}
    calls = []

    def broke(need, rows):
        calls.append(len(rows))
        raise HttpError("402 Payment Required for https://openrouter.ai/api/v1/chat/completions")
    wiki = FakeWiki(cats, {"Admirals Club": ["Category:Admirals Club"]})
    need = rl.Need(id="X", brief="Admirals Club lounge", entities=["Admirals Club"], max_items=1)
    plain = rl.RealLibraryStage(FakeHttp(), {"wikimedia": wiki}, workdir=tmp_path / "a", log=lambda *_: None,
                                sleep=lambda s: None).run([need], download=False)
    failing = rl.RealLibraryStage(FakeHttp(), {"wikimedia": wiki}, workdir=tmp_path / "b", log=lambda *_: None,
                                  sleep=lambda s: None, vision=broke).run([need], download=False)
    assert calls == [2]  # asked once, never retried
    assert [p.candidate.title for p in failing.picks] == [p.candidate.title for p in plain.picks] == [
        "Admirals Club lounge 2009"]  # heuristic: bigger, landscape, matches the subject
    assert any("vision ranking skipped" in e for e in failing.errors)


def test_entity_phrases_reject_namesakes_and_numbers_match_word_by_word(tmp_path):
    st = rl.RealLibraryStage(None, {}, workdir=tmp_path, log=lambda *_: None)
    jet = rl.Need(id="P11", brief="American Airlines aircraft", entities=["American Airlines", "MD-80"])
    got = st._rank_categories(["Category:North American Airlines", "Category:American Eagle Airlines",
                               "Category:American Overseas Airlines", "Category:American Airlines",
                               "Category:McDonnell Douglas MD-80 of American Airlines"], jet)
    assert got == ["Category:McDonnell Douglas MD-80 of American Airlines", "Category:American Airlines"]
    hall = rl.Need(id="P01", brief="Chicago O'Hare terminal interior", entities=["O'Hare Terminal 3", "Chicago O'Hare"])
    got = st._rank_categories(["Category:Terminal 2 (O'Hare International Airport)",
                               "Category:Terminal 3 (O'Hare International Airport)"], hall)
    assert got[0] == "Category:Terminal 3 (O'Hare International Airport)"
    assert rl.entity_match("Dallas", "Josh Dallas") == 0.0 and rl.entity_match("Dallas", "Dallas skylines") == 1.0


def test_openrouter_vision_respects_budget_and_never_retries(tmp_path):
    p = tmp_path / "a.jpg"
    p.write_bytes(_jpeg(3))
    need = rl.Need(id="X", brief="Admirals Club lounge", entities=["Admirals Club"])
    rows = [(_cand("A"), p), (_cand("B"), p)]
    bodies = []

    def ok(body):
        bodies.append(body)
        return {"choices": [{"message": {"content": 'Sure: {"scores": [0.2, 0.9]}'}}],
                "usage": {"cost": 0.004}}
    v = rl.OpenRouterVision(0.05, model="m", transport=ok, log=lambda *_: None)
    got = v(need, rows)
    assert got == {"wikimedia:File:A.jpg": 0.2, "wikimedia:File:B.jpg": 0.9} and v.spent == 0.004
    assert sum(1 for c in bodies[0]["messages"][0]["content"] if c["type"] == "image_url") == 2
    v.spent = 0.045  # the next call could pass the cap: not made
    import pytest
    with pytest.raises(rl.VisionUnavailable, match="budget"):
        v(need, rows)
    assert len(bodies) == 1

    calls = []

    def no_credit(body):
        calls.append(1)
        return {"error": {"code": 402, "message": "Insufficient credits"}}
    v = rl.OpenRouterVision(0.5, transport=no_credit, log=lambda *_: None)
    for _ in range(3):
        with pytest.raises(rl.VisionUnavailable):
            v(need, rows)
    assert calls == [1]  # disabled after the first failure, never retried
    assert rl.OpenRouterVision(0.0, transport=ok).budget == 0.0


def test_vision_scores_reorder_the_shortlist(tmp_path):
    cats = {"Category:Admirals Club": [_cand("Admirals Club lounge 2009", w=4000, h=2600, creator="a"),
                                       _cand("Admirals Club bar", w=3000, h=2000, creator="b")]}

    def prefers_bar(need, rows):
        return {c.key: (1.0 if "bar" in c.title else 0.0) for c, _ in rows}
    stage = rl.RealLibraryStage(FakeHttp(), {"wikimedia": FakeWiki(cats, {"Admirals Club": ["Category:Admirals Club"]})},
                                workdir=tmp_path, log=lambda *_: None, sleep=lambda s: None, vision=prefers_bar)
    need = rl.Need(id="X", brief="Admirals Club lounge", entities=["Admirals Club"], max_items=1)
    assert [p.candidate.title for p in stage.run([need], download=False).picks] == ["Admirals Club bar"]


def test_thin_categories_open_a_few_subcategories_within_the_need_time_budget(tmp_path):
    class SubWiki(FakeWiki):
        def subcategories(self, http, cat, limit=50):
            return ["Category:N844AA (aircraft)", "Category:American Airlines Flight 191", "Category:N6837 (aircraft)"]
    cats = {"Category:Boeing 727 of American Airlines": [],
            "Category:N844AA (aircraft)": [_cand("N844AA American 727 1981", date="1981-10-07", creator="t")],
            "Category:N6837 (aircraft)": [_cand("N6837 727-223 American", creator="u")]}
    wiki = SubWiki(cats, {})
    need = rl.Need(id="P11", brief="American Airlines 727", entities=["American Airlines", "727"], era=(1981, 1995),
                   categories=["Category:Boeing 727 of American Airlines"], max_items=3)
    st = rl.RealLibraryStage(FakeHttp(), {"wikimedia": wiki}, workdir=tmp_path, log=lambda *_: None,
                             sleep=lambda s: None)
    report = st.run([need], download=False)
    assert "Category:American Airlines Flight 191" not in wiki.browsed
    assert {p.candidate.title for p in report.picks} == {"N844AA American 727 1981", "N6837 727-223 American"}
    st0 = rl.RealLibraryStage(FakeHttp(), {"wikimedia": SubWiki(cats, {})}, workdir=tmp_path / "z", log=lambda *_: None,
                              sleep=lambda s: None, need_seconds=0)
    r0 = st0.run([need], download=False)
    assert not r0.picks and any("budget spent" in e for e in r0.errors)


def test_a_place_name_extended_by_another_proper_noun_is_a_namesake():
    assert rl.entity_match("Fort Worth", "Fort Worth Zoo") == 0.0
    assert rl.entity_match("Fort Worth", "Fort Worth Star-Telegram") == 0.0
    assert rl.entity_match("London Heathrow", "London Heathrow Airport") == 1.0
    assert rl.entity_match("Fort Worth", "Buildings in Fort Worth") == 1.0


def test_rules_from_the_first_acceptance_run():
    jets = rl.Need(id="P11", brief="American Airlines aircraft: MD-80, DC-10 or 767",
                   entities=["American Airlines", "MD-80", "DC-10", "767"], era=(1985, 2000))
    oslo = _cand("Oslo Airport, Gardermoen international concourse in 2000", query="Category:American Airlines")
    assert rl.reject_reason(oslo, jets) == "not one of the named types"
    ok = _cand("N320AA B767 American BHX 08-02-87", query="Category:Boeing 767-200 of American Airlines")
    assert rl.reject_reason(ok, jets) is None
    t7 = rl.Need(id="X-777", brief="American Airlines Boeing 777", entities=["Boeing 777", "American Airlines", "777"])
    assert rl.reject_reason(_cand("Boeing-777-300 chassis", query="Category:Boeing 777"), t7) == \
        "does not name the organisation"
    assert rl.reject_reason(_cand("Jet airliner's tire arrangement 777", query="Category:Boeing 777"), t7).startswith("subject")
    sky = rl.Need(id="P12", brief="a Dallas skyline", entities=["Dallas"])
    assert rl.reject_reason(_cand("Devon in Pennsylv'a, the seat of Mr. Dallas"), sky) in (
        "namesake of Dallas", "does not show the subject (skyline)")
    assert rl.reject_reason(_cand("Devon, the seat of Mr. Dallas, skyline"), sky) == "namesake of Dallas"
    hall = rl.Need(id="P24", brief="London Heathrow terminal interior", entities=["London Heathrow"])
    assert rl.reject_reason(_cand("Anti Heathrow expansion protesters 1"), hall).startswith("subject")
    ad = rl.Need(id="X-AD", brief="American Airlines print advertisement", entities=["American Airlines"])
    assert rl.reject_reason(_cand("Dowell, Hjalmarsson, and Bolland"), ad) == "people photo for a non-person need"
    out = rl.Need(id="P25", brief="Dirksen U.S. Courthouse, Chicago, exterior", entities=["Dirksen"])
    room = _cand("Photographs of the Everett M. Dirksen Courthouse").model_copy(update={"tags": ["Courtrooms"]})
    assert rl.reject_reason(room, out) == "interior view for an exterior need"
    inside = rl.Need(id="X", brief="Courtroom interior in the Dirksen Courthouse", entities=["Dirksen"])
    plaza = _cand("Chicago Federal Center, Dirksen Courthouse and plaza")
    assert rl.reject_reason(plaza, inside) == "exterior view for an interior need"


def test_rules_from_the_second_acceptance_run():
    court = rl.Need(id="X-COURTROOM", brief="Courtroom interior in the Dirksen U.S. Courthouse, Chicago",
                    entities=["Dirksen", "courtroom", "Chicago"])
    assert rl.reject_reason(_cand("Pike County Courthouse (Arkansas) 009"), court) == "names none of the need's entities"
    assert rl.reject_reason(_cand("Dirksen courtroom 2006"), court) is None
    ad = rl.Need(id="X-AD", brief="American Airlines print advertisement", entities=["American Airlines"])
    assert rl.reject_reason(_cand("Leddy, Brouwer, Stalberg, and Frolik (5441792235)"), ad) == \
        "people photo for a non-person need"
    djvu = _cand("United States Reports, Volume 2").model_copy(update={"extra": {"mime": "image/vnd.djvu"}})
    assert rl.reject_reason(djvu, court) == "not a photo file"


def test_rules_from_the_third_acceptance_run():
    sky = rl.Need(id="P12", brief="a Dallas skyline from the late 1980s", entities=["Dallas"], era=(1985, 1989))
    assert rl.reject_reason(_cand("Alexander James Dallas NYPL"), sky).startswith("does not show the subject")
    assert rl.reject_reason(_cand("Dusk view of the skyline, Dallas, Texas", date="1987"), sky) is None
    hall = rl.Need(id="P24", brief="London Heathrow terminal interior", entities=["London Heathrow"])
    assert rl.reject_reason(_cand("London Heathrow Terminal 5 Panorama", w=1920, h=383), hall) == "panorama strip"
    court = rl.Need(id="X", brief="Courtroom interior in the Dirksen U.S. Courthouse, Chicago",
                    entities=["Dirksen", "courtroom", "Chicago"])
    assert rl.reject_reason(_cand("Custom House and Post Office, Chicago and vicinity"), court).startswith(
        "does not show the subject")


def test_era_needs_browse_the_oldest_uploads_first(tmp_path):
    class W(FakeWiki):
        def browse_category(self, http, cat, kind, limit=50, depth=0, min_width=0, oldest_first=False):
            self.order = oldest_first
            return []
    w = W({}, {})
    st = rl.RealLibraryStage(FakeHttp(), {"wikimedia": w}, workdir=tmp_path, log=lambda *_: None, sleep=lambda s: None)
    st.run([rl.Need(id="A", brief="x", categories=["Category:X"], era=(1985, 2000))], download=False)
    assert w.order is True
    st.run([rl.Need(id="B", brief="x", categories=["Category:X"])], download=False)
    assert w.order is False


def test_rules_from_the_fourth_acceptance_run():
    court = rl.Need(id="X-COURTROOM", brief="Courtroom interior in the Everett McKinley Dirksen U.S. Courthouse, Chicago",
                    entities=["Dirksen", "courtroom", "Chicago"])
    envoy = _cand("Embajador Herbert von Dirksen", w=1920, h=2687, lic=LicenseType.public_domain, date="1938")
    assert rl.reject_reason(envoy, court).startswith("namesake of Dirksen")
    room = _cand("Courtroom, Everett M. Dirksen U.S. Courthouse, Chicago", date="2006")
    assert rl.reject_reason(room, court) is None
    # a livery dates the look: era_slack narrows the tolerance a need allows
    t7 = rl.Need(id="X-777", brief="American Airlines Boeing 777", entities=["Boeing 777", "American Airlines", "777"],
                 era=(1999, 2012))
    late = _cand("American Airlines Boeing 777 N733AR", date="2016-05-01")
    assert rl.reject_reason(late, t7) is None
    t7.era_slack = 0
    assert rl.reject_reason(late, t7).startswith("wrong era")
