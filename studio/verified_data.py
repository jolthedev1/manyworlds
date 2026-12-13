"""Verified data: read-only connectors to reputable primary sources, claim checks, and chart data
that carries its provenance.

Sources (authorised by the owner for read-only use; all free, no keys):
  FRED        fred.stlouisfed.org/graph/fredgraph.csv   (keyless CSV; the JSON API needs a URL key)
  SEC EDGAR   data.sec.gov XBRL company facts + www.sec.gov ticker map. SEC asks automated clients
              to send a descriptive User-Agent with contact details and to stay under 10 req/s:
              STUDIO_HTTP_CONTACT supplies the contact (owner decides; never inferred from the user).
  Wikidata    Special:EntityData JSON (CC0)
  World Bank  api.worldbank.org v2 indicators (CC BY 4.0)

Every value comes back as a `DataPoint` with source, URL and retrieval time, so a chart or a
script claim can always show where its number came from. `check_number` compares a claim with a
point and returns a verdict plus a revision; the script stage revises or removes a claim that
can't be verified (owner directive), it never keeps an unverified figure.
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import time
import urllib.request
from typing import Callable, Literal

from pydantic import BaseModel, Field

from .schemas.graphics import LineChartProps, Series

Fetch = Callable[[str], bytes]
MIN_INTERVAL_S = 0.15  # stay well under SEC's 10 requests/second
_last = [0.0]


def user_agent() -> str:
    contact = os.environ.get("STUDIO_HTTP_CONTACT", "").strip()
    return f"ManyworldsStudio/1.5 research{f' ({contact})' if contact else ''}"


def _fetch(url: str) -> bytes:
    # SEC and Wikimedia require a descriptive User-Agent; FRED's edge drops custom agents, so FRED
    # gets the library default (truthful, not disguised).
    headers = {} if "stlouisfed.org" in url else {"User-Agent": user_agent()}
    wait = MIN_INTERVAL_S - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.time()
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class DataPoint(BaseModel):
    value: float
    unit: str = ""
    period: str = Field("", description="date or fiscal period the value describes")
    label: str = ""
    source: str
    url: str
    retrieved_at: str = Field(default_factory=_now)
    series_id: str = ""
    note: str = ""

    def citation(self) -> str:
        return f"{self.source}, {self.label or self.series_id} ({self.period}); retrieved {self.retrieved_at[:10]}"


# ---------------------------------------------------------------- FRED

def fred_series(series_id: str, *, start: str = "", fetch: Fetch = _fetch) -> list[DataPoint]:
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
    rows = list(csv.reader(io.StringIO(fetch(url).decode())))
    out = []
    for date, val in rows[1:]:
        if date < start or val in (".", ""):
            continue
        out.append(DataPoint(value=float(val), period=date, label=series_id, source="FRED, Federal Reserve Bank of St. Louis",
                             url=f"https://fred.stlouisfed.org/series/{series_id}", series_id=series_id))
    return out


def annual(points: list[DataPoint], how: Literal["last", "mean"] = "mean") -> list[DataPoint]:
    """Collapse monthly/quarterly points to calendar years (for charts)."""
    by: dict[str, list[DataPoint]] = {}
    for p in points:
        by.setdefault(p.period[:4], []).append(p)
    out = []
    for y, ps in sorted(by.items()):
        v = ps[-1].value if how == "last" else sum(p.value for p in ps) / len(ps)
        out.append(ps[-1].model_copy(update={"value": round(v, 4), "period": y,
                                             "note": f"{how} of {len(ps)} observations"}))
    return out


# ---------------------------------------------------------------- SEC EDGAR

def edgar_cik(ticker: str, *, fetch: Fetch = _fetch) -> tuple[str, str]:
    """(10-digit CIK, company name) for a ticker."""
    if fetch is _fetch and not os.environ.get("STUDIO_HTTP_CONTACT"):
        raise RuntimeError("www.sec.gov requires a contact in the User-Agent: set STUDIO_HTTP_CONTACT (owner's "
                           "choice of address), or pass the CIK directly to edgar_annual")
    data = json.loads(fetch("https://www.sec.gov/files/company_tickers.json"))
    for row in data.values():
        if row["ticker"].upper() == ticker.upper():
            return f"{int(row['cik_str']):010d}", row["title"]
    raise KeyError(f"ticker {ticker} not found in SEC ticker map")


def edgar_annual(cik: str, concept: str, *, unit: str = "USD", taxonomy: str = "us-gaap",
                 fetch: Fetch = _fetch) -> list[DataPoint]:
    """Full-fiscal-year values from 10-K filings, one per fiscal year (latest filing wins)."""
    url = f"https://data.sec.gov/api/xbrl/companyconcept/CIK{cik}/{taxonomy}/{concept}.json"
    d = json.loads(fetch(url))
    by_end: dict[str, dict] = {}
    for f in d.get("units", {}).get(unit, []):
        if f.get("form") not in ("10-K", "10-K/A", "20-F", "40-F") or "start" not in f:
            continue
        days = (_date(f["end"]) - _date(f["start"])) / 86400
        if not 350 <= days <= 380:  # full fiscal year only, not quarters reported inside a 10-K
            continue
        if f["end"] not in by_end or f.get("filed", "") > by_end[f["end"]].get("filed", ""):
            by_end[f["end"]] = f
    name = d.get("entityName", cik)
    return [DataPoint(value=float(f["val"]), unit=unit, period=f"FY ending {end}", label=f"{name} {concept}",
                      source="SEC EDGAR (XBRL company facts)", series_id=f"{cik}:{concept}",
                      url=f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{f['accn'].replace('-', '')}/",
                      note=f"{f['form']} filed {f.get('filed', '')}, accession {f['accn']}")
            for end, f in sorted(by_end.items())]


def _date(s: str) -> float:
    return time.mktime(time.strptime(s, "%Y-%m-%d"))


# ---------------------------------------------------------------- Wikidata / World Bank

def wikidata_quantity(qid: str, pid: str, *, fetch: Fetch = _fetch) -> list[DataPoint]:
    """Quantity claims (e.g. P1082 population) with their point-in-time qualifiers, best rank first."""
    url = f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json"
    ent = json.loads(fetch(url))["entities"][qid]
    label = ent.get("labels", {}).get("en", {}).get("value", qid)
    out = []
    for c in ent.get("claims", {}).get(pid, []):
        if c.get("rank") == "deprecated":
            continue
        v = c["mainsnak"].get("datavalue", {}).get("value", {})
        if "amount" not in v:
            continue
        t = (c.get("qualifiers", {}).get("P585") or [{}])[0].get("datavalue", {}).get("value", {}).get("time", "")
        out.append(DataPoint(value=float(v["amount"]), unit=v.get("unit", "").rsplit("/", 1)[-1], period=t[1:11],
                             label=f"{label} {pid}", source="Wikidata (CC0)", series_id=f"{qid}:{pid}",
                             url=f"https://www.wikidata.org/wiki/{qid}#{pid}",
                             note="preferred" if c.get("rank") == "preferred" else ""))
    return sorted(out, key=lambda p: (p.note != "preferred", p.period), reverse=False)


def worldbank(country: str, indicator: str, *, fetch: Fetch = _fetch, years: int = 30) -> list[DataPoint]:
    url = f"https://api.worldbank.org/v2/country/{country}/indicator/{indicator}?format=json&per_page={years}"
    body = json.loads(fetch(url))
    rows = body[1] if len(body) > 1 and body[1] else []
    return sorted((DataPoint(value=float(r["value"]), period=r["date"], label=f"{r['country']['value']} {r['indicator']['value']}",
                             source="World Bank Open Data (CC BY 4.0)", series_id=f"{country}:{indicator}",
                             url=f"https://data.worldbank.org/indicator/{indicator}?locations={country}")
                   for r in rows if r.get("value") is not None), key=lambda p: p.period)


# ---------------------------------------------------------------- claim checks

class NumberCheck(BaseModel):
    claim: str
    claimed: float | None
    verdict: Literal["supported", "rounded_ok", "contradicted", "unverifiable"]
    evidence: DataPoint | None = None
    revision: str = Field("", description="suggested replacement wording, or '' to keep; 'REMOVE' when unsupported")
    note: str = ""


_SCALE = {"thousand": 1e3, "k": 1e3, "million": 1e6, "m": 1e6, "mn": 1e6, "billion": 1e9, "bn": 1e9, "b": 1e9,
          "trillion": 1e12, "tn": 1e12, "t": 1e12, "%": 1, "percent": 1}


def parse_number(text: str) -> float | None:
    m = re.search(r"\$?\s*(-?\d[\d,]*\.?\d*)\s*(thousand|million|billion|trillion|bn|mn|tn|[kmbt]\b|%|percent)?", text, re.I)
    if not m:
        return None
    v = float(m.group(1).replace(",", ""))
    return v * _SCALE.get((m.group(2) or "").lower(), 1)


def human(v: float, unit: str = "") -> str:
    pre = "$" if unit.upper() == "USD" else ""
    for s, n in ((1e12, "trillion"), (1e9, "billion"), (1e6, "million")):
        if abs(v) >= s:
            return f"{pre}{v / s:.1f} {n}".replace(".0 ", " ")
    return f"{pre}{v:,.0f}" if abs(v) >= 100 else f"{pre}{v:.2f}"


def check_number(claim: str, evidence: DataPoint | None, *, tolerance: float = 0.01, rounding: float = 0.03) -> NumberCheck:
    """Compare the first number in `claim` with the evidence point.

    supported: within `tolerance`; rounded_ok: within `rounding` (fine for narration, say "about");
    contradicted: further off (revision states the sourced figure); unverifiable: no evidence (REMOVE
    unless another source is found).
    """
    claimed = parse_number(claim)
    if evidence is None:
        return NumberCheck(claim=claim, claimed=claimed, verdict="unverifiable", revision="REMOVE",
                           note="no primary-source value found; revise to a sourced figure or cut the claim")
    if claimed is None:
        return NumberCheck(claim=claim, claimed=None, verdict="unverifiable", evidence=evidence, revision="REMOVE",
                           note="claim has no checkable number")
    rel = abs(claimed - evidence.value) / max(abs(evidence.value), 1e-9)
    sourced = human(evidence.value, evidence.unit)
    if rel <= tolerance:
        return NumberCheck(claim=claim, claimed=claimed, verdict="supported", evidence=evidence)
    if rel <= rounding:
        return NumberCheck(claim=claim, claimed=claimed, verdict="rounded_ok", evidence=evidence,
                           note=f"{rel:.1%} from {sourced}; narrate as 'about'")
    return NumberCheck(claim=claim, claimed=claimed, verdict="contradicted", evidence=evidence,
                       revision=f"{sourced} ({evidence.period}, {evidence.source})",
                       note=f"claim is {rel:.0%} off the sourced value")


# ---------------------------------------------------------------- charts

def line_chart(points: list[DataPoint], *, title: str, max_points: int = 24, y_prefix: str | None = None,
               y_suffix: str | None = None, scale: float = 1.0, highlight_last: bool = True) -> LineChartProps:
    """LineChartProps with the citation in `source`; thins long series to readable density."""
    if len(points) < 2:
        raise ValueError("a line chart needs at least two verified points")
    step = max(1, -(-len(points) // max_points))
    pts = points[::step]
    if pts[-1] is not points[-1]:
        pts.append(points[-1])
    src = points[-1]
    props = dict(title=title, series=[Series(points=[round(p.value / scale, 3) for p in pts])],
                 x_labels=[p.period[:4] if len(p.period) >= 4 and p.period[:4].isdigit() else p.period for p in pts],
                 y_prefix=y_prefix, y_suffix=y_suffix,
                 source=f"{src.source}; {src.label or src.series_id}; retrieved {src.retrieved_at[:10]}")
    if highlight_last:
        props["annotations"] = [{"index": len(pts) - 1, "label": human(pts[-1].value, pts[-1].unit)
                                 if not scale or scale == 1 else f"{pts[-1].value / scale:,.1f}"}]
    return LineChartProps.model_validate(props)
