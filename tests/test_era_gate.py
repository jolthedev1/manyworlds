"""Era evidence (studio/sourcing/era.py) and the sourcing gate that uses it."""
from studio.sourcing import era as ERA
from studio.sourcing import real_library as rl
from studio.sourcing.models import LicenseStatus, MediaKind, SourceCandidate
from studio.schemas.ledger import LicenseType


def _c(title="x", date=None, tags=(), description="", provider="wikimedia", extra=None) -> SourceCandidate:
    return SourceCandidate(provider=provider, provider_id=f"File:{title}.jpg", kind=MediaKind.photo, title=title,
                           description=description, tags=list(tags), page_url="https://example.org/p", date=date,
                           width=2000, height=1300, license_type=LicenseType.public_domain,
                           license_status=LicenseStatus.lead, extra={"mime": "image/jpeg", **(extra or {})})


ERA63 = (1963, 1963)


# ------------------------------------------------------------------ capture year

def test_a_wide_date_range_dates_the_series_not_the_picture():
    assert ERA.capture_year(_c("Panama Canal Zone - Balboa", date="1917 – 1964")) is None
    assert ERA.capture_year(_c("Balboa", date="1917 – 1964", tags=["Photographs taken on 1936-10-27"])) == 1936
    assert ERA.capture_year(_c("x", date="1920-01-01/1920-12-31")) == 1920
    assert ERA.capture_year(_c("x", date="between circa 1960 and circa 1966")) == 1963


def test_iso_dates_and_commons_wikidata_dates_are_not_ranges():
    assert ERA.capture_year(_c("x", date="1963-09-26")) == 1963
    assert ERA.capture_year(_c("x", date="1963date QS:P571,+1963-00-00T00:00:00Z/9")) == 1963
    assert ERA.capture_year(_c("x", date="2014-09-20 16:48:25")) == 2014


def test_more_category_forms_date_a_scan():
    up = {"date_is_upload": True}
    assert ERA.capture_year(_c("x", date="2020-04-24 15:14:52", tags=["May 1962 in New Jersey"], extra=up)) == 1962
    assert ERA.capture_year(_c("x", date="2014-12-08 21:00:13", tags=["1942-02-27"], extra=up)) == 1942
    assert ERA.capture_year(_c("x", date="2015-01-01", tags=["People of the United States in 1949"], extra=up)) == 1949
    # a series' span is not the picture's year
    assert ERA.category_year(_c("x", tags=["US National Archives series: DOCUMERICA, compiled 1972 - 1977"])) is None


def test_a_model_year_is_not_the_photographs_year():
    shot = _c("1963 Ford Falcon at a car show", date="2018-07-01 10:00", extra={"date_is_upload": True})
    assert ERA.capture_year(shot) == 2018
    assert ERA.capture_year(_c("Wall Street, 1962", date="2012-01-01", extra={"date_is_upload": True})) == 1962


def test_the_description_dates_an_undated_picture():
    assert ERA.capture_year(_c("Oil tanks", description="Photograph taken in 1961 by the port authority.")) == 1961
    assert ERA.capture_year(_c("Oil tanks", description="The refinery was built in 1921.")) is None


# ------------------------------------------------------------------ modern markers

def test_modern_markers():
    assert ERA.modern_marker(_c("Soybeans", tags=["digital photographs", "color"], provider="loc")) == "digital photograph"
    assert ERA.modern_marker(_c("Wall Street 1963 (colorized)")) == "colorized"
    assert ERA.modern_marker(_c("Ticker", description="A replica of the 1960s stock ticker")) == "replica"
    assert ERA.modern_marker(_c("Recreation center, Bayonne")) is None  # a building, not a re-creation
    assert ERA.modern_marker(_c("Floor", tags=["film negatives"], provider="loc")) is None


def test_era_reason_refuses_a_digital_photo_whatever_its_date_says():
    c = _c("Cotton field", date="1963", tags=["digital photographs"], provider="loc")
    assert ERA.era_reason(c, ERA63, 25).startswith("wrong era (digital photograph")
    assert ERA.era_reason(c.model_copy(update={"date": "2016"}), (2015, 2020), 5) is None  # a 2016 story may show it


def test_the_window_is_wider_before_the_era_than_after():
    assert ERA.window(ERA63, 8, 15) == (1948, 1971)
    floor49 = _c("Chicago Board of Trade traders", date="1949")
    floor78 = _c("NY Stock Exchange", date="1978")
    assert ERA.era_reason(floor49, ERA63, 8, 15) is None
    assert ERA.era_reason(floor49, ERA63, 8) is not None  # symmetric: refused
    assert ERA.era_reason(floor78, ERA63, 8, 15) is not None


# ------------------------------------------------------------------ the gate

def test_reject_reason_uses_the_needs_back_window():
    floor = rl.Need(id="TX-COMMODITY-FLOOR", brief="Commodity exchange floor", use="texture", era=ERA63, era_slack=8,
                    era_back=15, label="Commodity exchange floor", terms=["board of trade"])
    assert rl.reject_reason(_c("Chicago Board of Trade traders", date="1949"), floor) is None
    assert rl.reject_reason(_c("Chicago Board of Trade traders", date="1945"), floor).startswith("wrong era")
    assert rl.reject_reason(_c("Chicago Board of Trade (colorized)", date="1960"), floor) == "wrong era (colorized)"


def test_texture_needs_carry_the_back_window():
    from studio.sourcing.texture import TEXTURE_BACK, texture_needs
    directed = {"sentences": [{"id": "P1.1", "vo": "Soybean oil futures traded on the Board of Trade."},
                              {"id": "P1.2", "vo": "Soybean prices fell."}]}
    needs = {n.id: n for n in texture_needs(directed, ERA63)}
    assert needs["TX-COMMODITY-FLOOR"].era_back == TEXTURE_BACK
    assert needs["TX-SOYBEANS"].era_back is None  # timeless: its slack is already wide both ways


def test_manifest_rows_carry_the_era_window():
    c = _c("Floor", date="1963")
    pick = rl.Pick(need="TX-X", beats=[], use="texture", score=1.0, candidate=c, why="", file="01_x.jpg",
                   era=ERA63, era_window=(1948, 1971))
    rep = rl.StageReport(picks=[pick])
    row = rl.manifest(rep)[0]
    assert row["era"] == [1963, 1963] and row["era_window"] == [1948, 1971]


def test_the_per_beat_gate_refuses_a_digital_or_colourised_picture_for_a_past_beat():
    from studio.sourcing.models import QuerySet
    from studio.sourcing.rank import editorial_gate
    ctx = QuerySet(queries=["cotton field"], role="contextual", era="1963")
    digital = _c("Cotton field near Friars Point", date="1963", tags=["digital photographs"], provider="loc")
    assert editorial_gate(digital, ctx) == "anachronism (digital photograph for a 1963 beat)"
    assert editorial_gate(_c("Wall Street (colorized)", date="1963"), ctx).startswith("anachronism (colorized")
    assert editorial_gate(_c("Cotton field", date="1963", tags=["film negatives"], provider="loc"), ctx) is None
    now = QuerySet(queries=["cotton field"], role="contextual", era="2016")
    assert editorial_gate(digital.model_copy(update={"date": "2016"}), now) is None


# ------------------------------------------------------------------ the truth set

def _truth_candidate(t) -> SourceCandidate:
    c = t["candidate"]
    return SourceCandidate(provider=c["provider"], provider_id=c["provider_id"], kind=MediaKind.photo,
                           title=c["title"] or "", description=c.get("description") or "", tags=c["tags"] or [],
                           page_url="https://example.org/p", date=c["date"], query=c.get("query") or "",
                           extra={"date_is_upload": True} if c.get("date_is_upload") else {})


def era_gate_refuses(t) -> bool:
    """The era part of the sourcing gate on one truth item: era.era_reason, plus 'undated' for period texture."""
    c, n = _truth_candidate(t), t["need"]
    if ERA.era_reason(c, tuple(n["era"]), n["slack"], n["back"]):
        return True
    return n["use"] == "texture" and ERA.capture_year(c) is None


def test_era_gate_on_the_salad_oil_truth_set():
    """111 pictures from the 1963 test film's sourcing, labelled by eye (tests/fixtures/era_truth_salad.json).
    Measured when the fixture was made: precision 0.86, recall 0.96 (before era.py: 0.82 / 0.96). The misses are
    two 1938 mule-drawn hay wagons inside a timeless subject's 25-year window; the false refusals are 1974 aerials
    and a 1953 aerial under a set piece's 3-year slack, two undatable pictures, and a 1945 landscape."""
    import json
    from pathlib import Path
    items = json.loads(Path("tests/fixtures/era_truth_salad.json").read_text())["items"]
    tp = sum(era_gate_refuses(t) and t["label"] == "anachronistic" for t in items)
    fp = sum(era_gate_refuses(t) and t["label"] != "anachronistic" for t in items)
    fn = sum(not era_gate_refuses(t) and t["label"] == "anachronistic" for t in items)
    assert tp / (tp + fp) >= 0.85 and tp / (tp + fn) >= 0.95
    placed = [t for t in items if t["group"] == "placed"]  # what reached the screen: every modern one refused now
    assert all(era_gate_refuses(t) == (t["label"] == "anachronistic") for t in placed)
    floors = [t for t in items if "Board of Trade" in t["candidate"]["title"] and t["label"] == "period"]
    assert floors and not any(era_gate_refuses(t) for t in floors)  # the 1949 pits a 1963 story can show


def test_story_needs_ask_loc_for_their_accepted_years_only(tmp_path):
    """LoC's 'New York Stock Exchange' gave 1 picture of 25 inside 1953-1968 undated (1900s prints, 1978-80 floors
    of screens), 19 of 19 with the dates filter: story-derived and texture needs send it; hand-written briefs keep
    their recorded searches."""
    seen = []

    class Loc:
        def search(self, http, q, kind, limit=8, **kw):
            seen.append(kw.get("dates"))
            return []
    stage = rl.RealLibraryStage(object(), {"loc": Loc()}, workdir=tmp_path, log=lambda *a: None)
    rep = rl.StageReport()
    auto = rl.Need(id="X-NYSE", brief="New York Stock Exchange", era=ERA63, era_slack=5, era_back=10, loc_dates=True)
    hand = rl.Need(id="B1", brief="New York Stock Exchange", era=ERA63, era_slack=5)
    stage.gather(auto, {"categories": [], "loc": ["New York Stock Exchange"]}, rep)
    stage.gather(hand, {"categories": [], "loc": ["New York Stock Exchange"]}, rep)
    assert seen == ["1953/1968", None]


def test_story_derived_needs_set_loc_dates_and_the_firm_back_window():
    from studio.sourcing.needs_from_story import needs_from_architecture
    arch = {"set_pieces": [{"id": "SP1", "where": "Bayonne, New Jersey", "when": "1963", "object": "the tank farm"}],
            "characters": []}
    directed = {"sentences": [{"id": "P1.1", "vo": "American Express owned the warehouse."},
                              {"id": "P1.2", "vo": "American Express lost money."},
                              {"id": "P1.3", "vo": "American Express paid."}]}
    needs = {n.id: n for n in needs_from_architecture(arch, directed, texture=False)}
    assert needs["SP-SP1"].loc_dates and needs["SP-SP1"].era == ERA63
    x = next(n for k, n in needs.items() if k.startswith("X-"))
    assert x.loc_dates and x.era_back == 10


def test_more_period_candidates_do_not_let_in_strangers():
    """A dated LoC search widens the pool; a record must name the need itself (not just answer our query) and be a
    photograph (LoC's 'travel posters' heading) for a named need."""
    nyse = rl.Need(id="X-NYSE", brief="New York Stock Exchange, 1963-1963", entities=["New York Stock Exchange"],
                   era=ERA63, era_slack=5, era_back=10)
    ranch = _c("Wyoming Dude Ranch A-L, Choice", date="1955", tags=["star valley ranch", "wyoming"], provider="loc")
    assert rl.reject_reason(ranch.model_copy(update={"query": "New York Stock Exchange"}), nyse) == \
        "names none of the need's entities"
    floor = _c("Floor of the New York Stock Exchange", date="1963", tags=["film negatives"], provider="loc")
    assert rl.reject_reason(floor, nyse) is None
    ny = rl.Need(id="SP-SP4", brief="New York, after the collapse", entities=["New York"], era=ERA63, era_slack=3)
    poster = _c("American Airlines - New York", date="1964", tags=["posters", "travel", "new york"], provider="loc")
    assert rl.reject_reason(poster, ny) == "not a photograph"
