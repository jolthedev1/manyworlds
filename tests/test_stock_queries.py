"""Stock libraries are tagged with everyday words; archives are captioned with names. Each gets its own queries."""
from studio.sourcing.models import QuerySet
from studio.sourcing.queries import heuristic_queries, make_queries, proper_nouns, queries_for
from studio.sourcing.sources.pixabay import PixabaySource
from studio.sourcing.sources.wikimedia import WikimediaSource
from studio.sourcing.sources.base import MediaSource

from .test_sourcing import FakeSource, a_beat, cand, files_for, make_agent


def test_stock_queries_are_plain_words_without_names():
    b = a_beat(query="aerial view of airliners packed wingtip to wingtip on a desert airfield, no logos, no text",
               cue="jets parked at Victorville")
    b.shot.search = ["Victorville airport aerial", "Pinal Airpark stored aircraft"]
    qs = heuristic_queries(b)
    assert qs.queries[0] == "Victorville airport aerial"           # archives still get the named search first
    assert qs.stock_queries and qs.stock_queries[0] == "airplanes desert airport"
    joined = " ".join(qs.stock_queries)
    assert "victorville" not in joined and "pinal" not in joined and "logos" not in joined


def test_proper_nouns_keep_sentence_starts_but_catch_names_and_acronyms():
    assert proper_nouns("Hundreds of jets sit at Pinal Airpark") == {"pinal", "airpark"}
    assert "scla" in proper_nouns("SCLA holds the jets")
    assert "hundreds" not in proper_nouns("Hundreds of jets")


def test_each_catalog_gets_its_own_queries():
    qs = QuerySet(queries=["Pinal Airpark stored aircraft", "aircraft boneyard aerial"],
                  stock_queries=["parked airplanes desert", "airplane graveyard"])

    class Stock(FakeSource):
        catalog = "stock"
    assert PixabaySource.catalog == "stock" and WikimediaSource.catalog == "archive" and MediaSource.catalog == "archive"
    assert queries_for(qs, Stock([]))[:2] == ["parked airplanes desert", "airplane graveyard"]
    assert queries_for(qs, FakeSource([])) == qs.queries
    assert queries_for(qs.model_copy(update={"stock_queries": []}), Stock([])) == qs.queries  # nothing better: as is


def test_the_agent_sends_a_stock_library_the_plain_word_queries(tmp_path):
    cands = [cand("1", "airplanes parked in the desert", tags=["airplane", "desert", "parked"])]
    ag, src, *_ = make_agent(tmp_path, cands, files_for(cands))
    src.catalog = "stock"
    b = a_beat()
    b.shot.search = ["Pinal Airpark stored aircraft"]
    ag.source(b)
    assert src.searched and "Pinal Airpark stored aircraft" not in src.searched[:2]
    assert any("airplanes" in q for q in src.searched)


class StockLLM:
    def structured(self, *, schema, **kw):
        return schema(queries=["grounded airliners desert storage"], stock_queries=["Airplane Graveyard", "parked planes"])


def test_llm_stock_queries_lead_and_the_heuristic_ones_back_them_up():
    qs = make_queries(a_beat(), llm=StockLLM())
    assert qs.stock_queries[:2] == ["airplane graveyard", "parked planes"]
    assert len(qs.stock_queries) > 2


def test_a_stock_clip_is_scored_on_the_plain_words_it_was_found_by():
    from studio.sourcing.rank import heuristic_score
    c = cand("1", "parked airplanes desert", tags=["airplane", "desert"])
    archive_only = QuerySet(queries=["Pinal Airpark stored aircraft"])
    both = archive_only.model_copy(update={"stock_queries": ["parked airplanes desert"]})
    lo = heuristic_score(0, c, {}, archive_only, "", "neutral").intent
    hi = heuristic_score(0, c, {}, both, "", "neutral").intent
    assert hi > lo and hi >= 0.7


def test_an_unjudged_pick_is_flagged_on_the_sheet_and_in_the_summary(tmp_path):
    import json
    from PIL import Image
    from studio.sourcing.contact import sheet
    assets = tmp_path / "v" / "work" / "assets"
    (assets / "sourcing").mkdir(parents=True)
    img = assets / "a.jpg"
    Image.new("RGB", (640, 360), (90, 90, 90)).save(img)
    for bid, method in (("b1", "vision"), ("b2", "heuristic (vision failed: HTTP Error 402: Payment Required)")):
        (assets / "sourcing" / f"{bid}.json").write_text(json.dumps({
            "beat_id": bid, "status": "sourced", "method": method, "path": str(img), "score": 0.8,
            "candidate": {"provider": "pixabay", "title": "t", "license_name": "Pixabay Content License"}}))
    out = sheet(assets, tmp_path / "sheet.jpg")
    assert out["found"] == 2 and out["unjudged"] == 1
