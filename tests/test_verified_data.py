import json

import pytest

from studio import verified_data as vd


def fake(routes):
    def f(url):
        for k, v in routes.items():
            if k in url:
                return v if isinstance(v, bytes) else json.dumps(v).encode()
        raise AssertionError(url)
    return f


FRED = b"observation_date,X\n2023-01-01,10\n2023-06-01,12\n2024-01-01,.\n2024-02-01,20\n"
FACTS = {"entityName": "Acme", "units": {"USD": [
    {"start": "2023-01-01", "end": "2023-12-31", "val": 100e9, "form": "10-K", "filed": "2024-02-01", "accn": "0001-24-1"},
    {"start": "2023-01-01", "end": "2023-12-31", "val": 101e9, "form": "10-K/A", "filed": "2024-05-01", "accn": "0001-24-2"},
    {"start": "2023-10-01", "end": "2023-12-31", "val": 30e9, "form": "10-K", "filed": "2024-02-01", "accn": "0001-24-1"},
    {"start": "2024-01-01", "end": "2024-12-31", "val": 120e9, "form": "10-Q", "filed": "2025-01-01", "accn": "q"}]}}


def test_fred_parses_skips_missing_and_annualises():
    pts = vd.fred_series("X", fetch=fake({"fredgraph": FRED}))
    assert [p.value for p in pts] == [10, 12, 20] and pts[0].url.endswith("/series/X")
    yrs = vd.annual(pts)
    assert [(p.period, p.value) for p in yrs] == [("2023", 11.0), ("2024", 20.0)]


def test_edgar_full_year_only_latest_amendment_wins():
    pts = vd.edgar_annual("0000000001", "Revenues", fetch=fake({"companyconcept": FACTS}))
    assert len(pts) == 1 and pts[0].value == 101e9 and "10-K/A" in pts[0].note and "0001-24-2" in pts[0].note
    assert pts[0].source.startswith("SEC EDGAR")


def test_edgar_ticker_lookup_needs_owner_contact(monkeypatch):
    monkeypatch.delenv("STUDIO_HTTP_CONTACT", raising=False)
    with pytest.raises(RuntimeError, match="STUDIO_HTTP_CONTACT"):
        vd.edgar_cik("ACME")
    tick = {"0": {"cik_str": 42, "ticker": "ACME", "title": "Acme Corp"}}
    assert vd.edgar_cik("acme", fetch=fake({"company_tickers": tick})) == ("0000000042", "Acme Corp")


def test_user_agent_policy(monkeypatch):
    monkeypatch.setenv("STUDIO_HTTP_CONTACT", "ops@studio.example")
    assert "ops@studio.example" in vd.user_agent()


def test_wikidata_and_worldbank_shapes():
    ent = {"entities": {"Q1": {"labels": {"en": {"value": "Paris"}}, "claims": {"P1082": [
        {"rank": "deprecated", "mainsnak": {"datavalue": {"value": {"amount": "+1"}}}},
        {"rank": "preferred", "mainsnak": {"datavalue": {"value": {"amount": "+2100000", "unit": "1"}}},
         "qualifiers": {"P585": [{"datavalue": {"value": {"time": "+2023-01-01T00:00:00Z"}}}]}}]}}}}
    p = vd.wikidata_quantity("Q1", "P1082", fetch=fake({"EntityData": ent}))
    assert len(p) == 1 and p[0].value == 2.1e6 and p[0].period == "2023-01-01" and "CC0" in p[0].source
    wb = [{}, [{"date": "2024", "value": 5, "country": {"value": "France"}, "indicator": {"value": "Pop"}},
               {"date": "2023", "value": None, "country": {"value": "France"}, "indicator": {"value": "Pop"}}]]
    w = vd.worldbank("FR", "SP.POP.TOTL", fetch=fake({"worldbank": wb}))
    assert [x.period for x in w] == ["2024"] and "CC BY" in w[0].source


@pytest.mark.parametrize("claim,verdict", [
    ("revenue of $101 billion", "supported"),
    ("revenue of about $103bn", "rounded_ok"),
    ("revenue hit $120 billion", "contradicted"),
    ("revenue was enormous", "unverifiable"),
])
def test_check_number_verdicts(claim, verdict):
    ev = vd.DataPoint(value=101e9, unit="USD", period="FY2023", source="SEC EDGAR", url="u")
    c = vd.check_number(claim, ev)
    assert c.verdict == verdict
    if verdict == "contradicted":
        assert c.revision.startswith("$101 billion")
    if verdict == "unverifiable":
        assert c.revision == "REMOVE"


def test_no_evidence_means_remove():
    assert vd.check_number("Paris has 2.1 million people", None).revision == "REMOVE"


def test_parse_number_scales():
    assert vd.parse_number("$1.8B") == 1.8e9 and vd.parse_number("2,100,000 people") == 2.1e6
    assert vd.parse_number("up 7.5%") == 7.5


def test_line_chart_carries_source_and_thins():
    pts = [vd.DataPoint(value=i, period=f"{2000 + i}", source="FRED", url="u", label="CPI") for i in range(60)]
    ch = vd.line_chart(pts, title="t", max_points=20)
    assert len(ch.series[0].points) <= 21 and ch.x_labels[-1] == "2059" and ch.source.startswith("FRED; CPI")
    with pytest.raises(ValueError):
        vd.line_chart(pts[:1], title="t")
