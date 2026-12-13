from pathlib import Path

from studio import data_grounding as dg
from studio import verified_data as vd
from studio.schemas.creative import Claim, DataRef, Dossier, ScriptDraft, Source
from studio.schemas.packaging import AudienceProposition


def pt(v, period, unit="", label="Paris population"):
    return vd.DataPoint(value=v, period=period, unit=unit, label=label, source="Wikidata (CC0)",
                        url="https://www.wikidata.org/wiki/Q90", retrieved_at="2026-12-13T00:00:00Z")


SERIES = [pt(2_165_423, "2019"), pt(2_103_778, "2023")]


def dossier(*claims):
    return Dossier(idea_id="i1", summary="s", claims=list(claims),
                   sources=[Source(id="s1", url="https://example.org", title="t", fetched=True)])


REF = DataRef(source="wikidata", series="Q90:P1082", period="2023")


def claim(cid, text, ref=REF):
    return Claim(id=cid, text=text, source_ids=["s1"], supporting_quote="q", data_ref=ref)


def test_supported_claim_gets_verified_value_and_dataset_source():
    d, log = dg.ground_dossier(dossier(claim("c1", "In 2023 Paris had 2.1 million residents")), lambda r: SERIES)
    c = d.claims[0]
    assert c.verified and c.verified.verdict == "supported" and c.verified.period == "2023"
    assert any(s.startswith("data-") for s in c.source_ids)
    assert any(s.reliability == "primary" for s in d.sources)
    assert log == []


def test_contradicted_claim_is_revised_to_dataset_value():
    d, log = dg.ground_dossier(dossier(claim("c1", "In 2023 Paris had 3 million residents")), lambda r: SERIES)
    c = d.claims[0]
    assert "2.1 million" in c.text and c.verified.value == 2_103_778
    assert "revised" in log[0]


def test_dataset_down_keeps_quote_verified_claim():
    def boom(r):
        raise TimeoutError
    d, log = dg.ground_dossier(dossier(claim("c1", "Paris had 2.1 million residents")), boom)
    assert d.claims[0].verified is None and "unavailable" in log[0]


def test_claims_without_data_ref_untouched():
    c = Claim(id="c1", text="Paris has 20 arrondissements", source_ids=["s1"])
    d, log = dg.ground_dossier(dossier(c), lambda r: 1 / 0)
    assert d.claims[0] == c and log == []


def test_pick_period_and_latest():
    assert dg.pick(SERIES, "2019").value == 2_165_423
    assert dg.pick(SERIES, "").period == "2023"
    assert dg.pick(SERIES, "1990") is None


def draft(text, ids):
    return ScriptDraft.model_validate({"idea_id": "i1", "draft_id": "d1", "title": "T", "sections": [
        {"id": "s1", "title": "Open", "stage": "cold_open", "lines": [{"text": text, "claim_ids": ids}]}]})


def test_number_problems():
    dos = dossier(Claim(id="c1", text="Revenue was $1.8 billion in 2021", source_ids=["s1"]),
                  Claim(id="c2", text="Margins hit 12%", source_ids=["s1"]))
    assert dg.number_problems(draft("In 2021 it made about $1.8 billion.", ["c1"]), dos) == []
    bad = dg.number_problems(draft("It made $2.4 billion.", ["c1"]), dos)
    assert bad and bad[0].verdict == "contradicted"
    uncited = dg.number_problems(draft("Margins hit 12 percent.", ["c1"]), dos)
    assert uncited[0].verdict == "needs_source" and uncited[0].claim_id == "c2"
    assert dg.number_problems(draft("Three airlines tried it in 1999.", []), dos) == []


def test_number_check_accepts_verified_dataset_value():
    d, _ = dg.ground_dossier(dossier(claim("c1", "Paris had 2.1 million residents in 2023")), lambda r: SERIES)
    assert dg.number_problems(draft("Paris: 2,103,778 people.", ["c1"]), d) == []


def test_figures_and_proposition():
    d, _ = dg.ground_dossier(dossier(claim("c1", "Paris had 2.1 million residents in 2023")), lambda r: SERIES)
    figs = dg.figures(d)
    assert "2.1 million" in figs
    prop = dg.ground_proposition(AudienceProposition(thesis="t", audience="a", promise="p"), d)
    assert "2.1 million" in prop.verified_figures


def test_graphic_figure_problems():
    figs = ["$22 billion", "12%"]
    ok = [("b1", "big_number", {"value": 22, "source": "the filing"}), ("b2", "bar_chart", {"bars": [{"value": 12}]})]
    assert dg.graphic_figure_problems(ok, figs) == []
    bad = dg.graphic_figure_problems([("b3", "big_number", {"value": 31})], figs)
    assert bad and bad[0].startswith("b3")
    assert dg.graphic_figure_problems([("b4", "line_chart", {"source": "FRED, CPI"}),
                                       ("b5", "big_number", {"value": 31, "source": "World Bank Open Data"})], figs) == []


def test_chart_for_uses_dataset_points():
    props = dg.chart_for(REF, "Paris population", resolve=lambda r: SERIES)
    assert "Wikidata" in props.source


def test_fact_check_backstop_flags_unsourced_number():
    from studio.agents import creative
    from studio.llm import FakeLLM
    dos = dossier(Claim(id="c1", text="Revenue was $1.8 billion", source_ids=["s1"]))
    ok = {"draft_id": "d1", "passed": True, "verdicts": [{"claim_id": "c1", "script_text": "x", "verdict": "supported"}]}
    rep = creative.fact_check(FakeLLM({"fact_checker": [ok]}), draft("It made $9 billion.", ["c1"]), dos, video_id="v1")
    assert not rep.passed and any(v.verdict == "contradicted" for v in rep.verdicts)
