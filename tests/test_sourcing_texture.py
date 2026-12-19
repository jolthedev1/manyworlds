"""Texture needs (studio.sourcing.texture), the era gate's dating fixes, and how the planner reads a texture picture."""
from __future__ import annotations

import json

from studio.schemas.ledger import LicenseType
from studio.sourcing import real_library as rl
from studio.sourcing.models import LicenseStatus, MediaKind, SourceCandidate
from studio.sourcing.needs_from_story import needs_from_architecture
from studio.sourcing.sources.loc import LibraryOfCongressSource
from studio.sourcing.texture import qualified_places, subject_hits, texture_needs

DIRECTED = {"sentences": [
    {"id": "P01.s1", "beat": "P01", "vo": "On Fridays in Bayonne, a custodian counted the oil in the tanks."},
    {"id": "P02.s1", "beat": "P02", "vo": "Bayonne, New Jersey, a Friday at the tank farm."},
    {"id": "P03.s1", "beat": "P03", "vo": "The Stock Exchange suspends a brokerage; banks lend on the receipts."},
    {"id": "P04.s1", "beat": "P04", "vo": "Allied bought soybean oil futures on the commodity exchange."},
    {"id": "P05.s1", "beat": "P05", "vo": "The tanks of the army rolled on."},  # no oil here: not oil tanks
    {"id": "P06.s1", "beat": "P06", "vo": "The warehouse receipts reached the banks."},
]}
ARCH = {"set_pieces": [{"id": "SP1", "where": "Bayonne tank farm", "when": "1963", "object": "The weekly inventory sheet",
                        "facts": []}], "characters": []}


def _c(title, *, date=None, tags=(), w=2400, h=1600, query="", provider="wikimedia", extra=None, desc=""):
    return SourceCandidate(provider=provider, provider_id=f"File:{title}.jpg", kind=MediaKind.photo, title=title,
                           description=desc, tags=list(tags), page_url="https://example.org/x", width=w, height=h,
                           date=date, license_type=LicenseType.public_domain, license_name="Public domain",
                           license_status=LicenseStatus.lead, query=query,
                           extra={"mime": "image/jpeg", **(extra or {})})


# ------------------------------------------------------------------ needs

def test_places_the_narration_qualifies_are_searched_under_their_full_name():
    assert qualified_places(DIRECTED) == {"Bayonne": "Bayonne, New Jersey"}
    needs = {n.id: n for n in needs_from_architecture(ARCH, DIRECTED)}
    sp = needs["SP-SP1"]
    assert sp.entities == ["Bayonne, New Jersey"]  # not the French city's "Category:Bayonne"
    assert all("Bayonne New Jersey" in q for q in sp.loc_queries)


def test_subjects_come_from_the_narrations_concrete_nouns():
    hits = {s.id: paras for s, paras, _ in subject_hits(DIRECTED)}
    assert hits["oil-tanks"] == ["P01", "P02"]  # "tanks" beside oil; the army's tanks in P05 are not oil tanks
    assert "P05" not in hits["oil-tanks"]
    assert {"stock-exchange-floor", "bank", "commodity-floor", "soybeans"} <= set(hits)
    assert "warehouse" not in hits  # "warehouse receipts" are paper, not a building to show


def test_texture_needs_are_generic_period_needs_with_wider_era():
    needs = {n.id: n for n in texture_needs(DIRECTED, (1963, 1963), arch=ARCH)}
    tanks = needs["TX-OIL-TANKS"]
    assert tanks.use == "texture" and tanks.entities == [] and tanks.label == "Oil storage tanks"
    assert tanks.era == (1963, 1963) and tanks.era_slack >= 5 and tanks.categories and tanks.loc_queries
    # timeless: a soybean looks much the same in any decade, but its photograph does not (a 2016 colour field under
    # 1963 narration reads as stock): a wide window, not none
    soy = needs["TX-SOYBEANS"]
    assert soy.era == (1963, 1963) and soy.era_slack >= 20 and soy.era_slack > tanks.era_slack
    place = needs["TX-BAYONNE"]
    assert place.entities == ["Bayonne, New Jersey"] and place.label == "Bayonne, New Jersey"


def test_texture_can_be_turned_off_and_is_capped():
    plain = needs_from_architecture(ARCH, DIRECTED, texture=False)
    assert not [n for n in plain if n.use == "texture"]
    capped = [n for n in needs_from_architecture(ARCH, DIRECTED, max_texture=2) if n.use == "texture"]
    assert len(capped) == 2


# ------------------------------------------------------------------ the gate for texture

TANKS = rl.Need(id="TX-OIL-TANKS", brief="Oil storage tanks", use="texture", era=(1963, 1963), era_slack=8,
                label="Oil storage tanks", terms=["oil tank", "storage tank", "tank farm"])


def test_texture_gate_takes_a_dated_period_picture_of_the_subject_from_a_nearby_year():
    assert rl.reject_reason(_c("Oil storage tanks, Linden", date="1958"), TANKS) is None
    assert rl.reject_reason(_c("Tanks at the terminal", date="1969", query="Category:Oil tanks"), TANKS) is None
    assert rl.reject_reason(_c("Oil storage tanks", date="1940"), TANKS).startswith("wrong era")


def test_texture_gate_refuses_undated_offsubject_people_and_documents():
    assert rl.reject_reason(_c("Oil storage tanks"), TANKS) == "undated (period texture)"
    assert rl.reject_reason(_c("A refinery at dusk", date="1962"), TANKS) == "does not name the subject (texture)"
    # a search query is not evidence of the subject (a category the file sits in is)
    assert rl.reject_reason(_c("Harbor view", date="1962", query="oil storage tanks", provider="loc"), TANKS) \
        == "does not name the subject (texture)"
    assert rl.reject_reason(_c("Senator Smith at the oil storage tanks", date="1962"), TANKS) == "names a person (texture)"
    assert rl.reject_reason(_c("Robert W. Haack beside a storage tank", date="1962"), TANKS) == "names a person (texture)"
    assert rl.reject_reason(_c("Warehouse receipt for oil tank storage", date="1962"), TANKS) == "a document (texture)"
    street = rl.Need(id="TX-WALL-STREET", brief="Wall Street", use="texture", era=(1963, 1963), era_slack=8,
                     label="Wall Street", terms=["wall street"])
    assert rl.reject_reason(_c("Wall Street, looking east", date="1961"), street) is None  # a place, not a person


def test_timeless_texture_needs_no_date():
    beans = rl.Need(id="TX-SOYBEANS", brief="Soybeans", use="texture", label="Soybeans", terms=["soybean"])
    assert rl.reject_reason(_c("Soybeans in a field"), beans) is None


# ------------------------------------------------------------------ dating

def test_a_dated_category_dates_an_upload_or_a_scan():
    upload = _c("Broad Street", date="2012-03-01 10:00", tags=["1963 in New York City"], extra={"date_is_upload": True})
    assert rl.year_of(upload) == 1963
    exif = _c("Broad Street", date="18 September 2014 (according to Exif data)", tags=["Wall Street in the 1960s"])
    assert rl.year_of(exif) == 1965
    real = _c("Broad Street", date="1970-05-01", tags=["1963 in New York City"])  # a capture date stands
    assert rl.year_of(real) == 1970
    built = _c("Bank", date="2015-01-01", tags=["Buildings completed in 1910"], extra={"date_is_upload": True})
    assert rl.year_of(built) == 2015  # the building's year, not the photo's
    titled = _c("Wall Street, 1962", date="2012-01-01", extra={"date_is_upload": True})
    assert rl.year_of(titled) == 1962
    camera = _c("Plaque for 1929", date="18 September 2014 (according to Exif data)")
    assert rl.year_of(camera) == 2014  # a camera's own date is the capture date: the title's year is the plaque's


def test_wikimedia_flags_an_upload_timestamp_used_as_the_date():
    from studio.sourcing.sources.wikimedia import WikimediaSource
    page = {"title": "File:X.jpg", "imageinfo": [{"mime": "image/jpeg", "width": 2000, "height": 1500, "url": "u",
                                                  "descriptionurl": "d", "extmetadata": {
                                                      "DateTime": {"value": "2012-01-01 10:00:00"},
                                                      "LicenseShortName": {"value": "Public domain"},
                                                      "License": {"value": "pd"}}}]}
    c = WikimediaSource()._candidate(page, MediaKind.photo, "q")
    assert c.date == "2012-01-01 10:00:00" and c.extra.get("date_is_upload") is True
    page["imageinfo"][0]["extmetadata"]["DateTimeOriginal"] = {"value": "1963"}
    assert "date_is_upload" not in WikimediaSource()._candidate(page, MediaKind.photo, "q").extra


def test_loc_accepts_the_fsa_wording_but_not_habs_caveat():
    src = LibraryOfCongressSource()
    fsa = src._licence("No known restrictions. For information, see U.S. Farm Security Administration/Office of War "
                       "Information Black & White Photographs", None)
    assert fsa["license_type"] == LicenseType.public_domain and fsa["license_status"] == LicenseStatus.lead
    habs = src._licence("No known restrictions on images made by the U.S. Government; images copied from other sources "
                        "may be restricted.", None)
    assert habs["license_type"] is None


def test_loc_search_passes_a_date_span():
    seen = {}

    class H:
        def get_json(self, url, params):
            seen.update(params)
            return {"results": []}
    LibraryOfCongressSource().search(H(), "oil tanks", MediaKind.photo, dates="1955/1971")
    assert seen["dates"] == "1955/1971"
    seen.clear()
    LibraryOfCongressSource().search(H(), "oil tanks", MediaKind.photo)
    assert "dates" not in seen  # unchanged for every other need (recorded cassettes stay valid)


# ------------------------------------------------------------------ manifest and planner

def test_texture_rows_carry_a_generic_caption_and_leave_plates_their_paragraphs(tmp_path):
    from studio.planner.inputs import load_manifest
    c = _c("Esso tanks at Linden, New Jersey, 1961", date="1961", tags=["Standard Oil", "Linden, New Jersey"])
    pick = rl.Pick(need="TX-OIL-TANKS", beats=["P01", "P02"], use="texture", score=0.8, candidate=c, why="",
                   file="01_tx.jpg", size=(2400, 1600), label="Oil storage tanks", terms=["oil tank", "tank farm"])
    rows = rl.manifest(rl.StageReport(picks=[pick]))
    r = rows[0]
    assert r["shows"] == "Oil storage tanks" and r["texture"] and r["beats"] == [] and r["texture_beats"] == ["P01", "P02"]
    assert r["title"].startswith("Esso")  # the credit keeps the archive's own title
    (tmp_path / "01_tx.jpg").write_bytes(b"x")
    (tmp_path / "manifest.json").write_text(json.dumps(rows))
    a = load_manifest(tmp_path / "manifest.json")[0]
    assert a.kind == "photo" and "Esso" not in a.text and "Linden" not in a.text and "Oil storage tanks" in a.text
    assert a.meta["shows"] == "Oil storage tanks"  # the photo_prop title the planner shows


def test_texture_gate_wants_a_photograph_from_the_storys_country():
    bank = rl.Need(id="TX-BANK", brief="A bank", use="texture", era=(1963, 1963), era_slack=8, label="A bank",
                   terms=["bank"], region="United States")
    assert rl.reject_reason(_c("Bank of New York, Wall Street", date="1962"), bank) is None
    assert rl.reject_reason(_c("Capitol city, State Bank left", date="1965", tags=["india", "banks"]), bank) \
        == "another country (texture)"
    assert rl.reject_reason(_c("Bank front", date="1965", tags=["architectural drawings", "banks"]), bank) \
        == "not a photograph (texture)"
    assert rl.reject_reason(_c("My last bank? -- cartoon", date="1965", tags=["editorial cartoons"]), bank) \
        == "not a photograph (texture)"
    typer = rl.Need(id="TX-TYPEWRITER", brief="A typewriter", use="texture", label="A typewriter", terms=["typewriter"])
    assert rl.reject_reason(_c("Lego typewriter", date="1965"), typer) == "not a photograph (texture)"


def test_story_region_comes_from_its_qualified_places():
    from studio.sourcing.texture import story_region
    assert story_region({"Bayonne": "Bayonne, New Jersey"}) == "United States"
    assert story_region({"Leeds": "Leeds, England"}) == "United Kingdom"
    assert story_region({}) == ""
    needs = {n.id: n for n in texture_needs(DIRECTED, (1963, 1963))}
    assert needs["TX-BANK"].region == "United States"  # a bank has a national look
    assert needs["TX-OIL-TANKS"].region == ""  # a 1963 tank farm in Queensland looks like one in New Jersey


def test_a_stale_copy_from_an_earlier_run_is_reused_not_refetched(tmp_path):
    from PIL import Image
    st = rl.RealLibraryStage(http=None, sources={}, workdir=tmp_path, sleep=lambda s: None, log=lambda *a: None)
    pick = rl.Pick(need="TX-OIL-TANKS", beats=[], use="texture", score=1.0, candidate=_c("Oil Tanks, Gladstone"), why="")
    (tmp_path / ".stale").mkdir(exist_ok=True)
    Image.new("RGB", (40, 30)).save(tmp_path / ".stale" / ("07_" + st._name(pick, 1).split("_", 1)[1]))
    assert st._have(pick, 3) and pick.file.startswith("03_") and (tmp_path / pick.file).exists()


def test_encyclopedia_plates_are_not_photographs():
    typer = rl.Need(id="TX-TYPEWRITER", brief="A typewriter", use="texture", label="A typewriter", terms=["typewriter"])
    assert rl.reject_reason(_c("Meyers Konversations-Lexikon Bd. 20 1900 typewriter"), typer) == "not a photograph (texture)"


def test_two_items_with_one_title_never_share_a_file(tmp_path):
    st = rl.RealLibraryStage(http=None, sources={}, workdir=tmp_path, sleep=lambda s: None, log=lambda *a: None)
    a = rl.Pick(need="TX-W", beats=[], use="texture", score=1, candidate=_c("Wall Street", provider="loc"), why="")
    b_c = _c("Wall Street", provider="loc").model_copy(update={"provider_id": "other"})
    b = rl.Pick(need="TX-W", beats=[], use="texture", score=1, candidate=b_c, why="")
    assert st._name(a, 1).split("_", 1)[1] != st._name(b, 2).split("_", 1)[1]


def test_texture_refuses_pictures_about_someone_and_subjects_only_a_description_mentions():
    court = rl.Need(id="TX-COURTHOUSE", brief="A courthouse", use="texture", era=(1963, 1963), era_slack=8,
                    label="A courthouse", terms=["courthouse"])
    look = _c("[Image from LOOK - Job 68-3894]", date="1968", provider="loc",
              tags=["courthouses", "reporters", "hanes, arthur j.", "united states"])
    assert rl.reject_reason(look, court) == "names a person (texture)"
    film = _c("[Image from LOOK - Job 59-8268]", date="1959", provider="loc",
              tags=["motion picture production & direction", "courthouses"])
    assert rl.reject_reason(film, court) == "not a photograph (texture)"
    place = _c("Courthouse square", date="1960", provider="loc", tags=["courthouses", "manhattan (new york, n.y.)"])
    assert rl.reject_reason(place, court) is None  # a place heading is not a person
    bank = rl.Need(id="TX-BANK", brief="A bank", use="texture", era=(1963, 1963), era_slack=8, label="A bank",
                   terms=["bank"])
    library = _c("Bird's-eye view of the Public Library", date="1959", provider="loc", tags=["buildings"],
                 desc="Bryant Park, with the Bank of Manhattan tower behind")
    assert rl.reject_reason(library, bank) == "does not name the subject (texture)"


def test_sourcing_asks_for_as_many_stills_of_a_subject_as_the_planner_may_show():
    """The planner caps a subject at subject_uses(paragraphs naming it); sourcing asks for that many (up to 6), so a
    subject named once fetches one still and one the narration keeps returning to fetches several."""
    from studio.sourcing.texture import subject_uses
    sents = [{"id": f"P{k:02}.s1", "beat": f"P{k:02}", "vo": "The banks lend on the receipts."} for k in range(1, 12)]
    sents.append({"id": "P12.s1", "beat": "P12", "vo": "Allied bought soybean oil futures."})
    needs = {n.id: n for n in texture_needs({"sentences": sents}, (1963, 1963))}
    assert needs["TX-BANK"].max_items == min(6, subject_uses(11)) == 6
    assert needs["TX-SOYBEANS"].max_items == subject_uses(1) == 1
    assert [subject_uses(n) for n in (0, 1, 2, 3, 4)] == [1, 1, 2, 2, 3]
