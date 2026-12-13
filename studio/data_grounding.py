"""Verified data inside the production workflow (not a side tool).

    research   ground_dossier: numeric claims that name a primary dataset (Claim.data_ref) are
               checked against it. Confirmed -> Claim.verified + the dataset as a source.
               Contradicted -> the claim is replaced by the dataset's value (revised, not kept).
               Dataset unreachable -> the quote-verified claim stays, logged as not data-checked.
    script     number_problems: every number spoken in a script line must match a number in the
               claims that line cites (within rounding); otherwise the fact check fails the line.
    charts     chart_for / graphic_figure_problems: charts built from datasets carry their
               citation; figures in on-screen graphics must be among the dossier's figures.
    packaging  figures(dossier): the numbers a title or thumbnail may show
               (AudienceProposition.verified_figures).

Owner directive: if a claim can't be verified, revise or remove it.
"""

from __future__ import annotations

import re
from typing import Callable

from . import verified_data as vd
from .schemas.creative import Claim, ClaimVerdict, DataRef, Dossier, ScriptDraft, Source, VerifiedValue

Resolver = Callable[[DataRef], list[vd.DataPoint]]


def fetch_series(ref: DataRef) -> list[vd.DataPoint]:
    src, series = ref.source.lower(), ref.series
    if src == "fred":
        return vd.fred_series(series)
    if src == "edgar":
        cik, concept = series.split(":", 1)
        return vd.edgar_annual(cik.zfill(10), concept)
    if src == "wikidata":
        q, p = series.split(":", 1)
        return vd.wikidata_quantity(q, p)
    if src == "worldbank":
        country, ind = series.split(":", 1)
        return vd.worldbank(country, ind)
    raise ValueError(f"unknown data source {ref.source}")


def pick(points: list[vd.DataPoint], period: str) -> vd.DataPoint | None:
    """The point for a period ('2023', '2023-06', 'FY ending 2023-..'), else the latest."""
    if not points:
        return None
    if not period:
        return max(points, key=lambda p: _year(p.period) or "")
    exact = [p for p in points if p.period.startswith(period) or period in p.period]
    if exact:
        return exact[-1]
    same_year = [p for p in points if _year(p.period) == period[:4]]
    return same_year[-1] if same_year else None


def _year(s: str) -> str | None:
    m = re.search(r"(19|20)\d\d", s)
    return m.group(0) if m else None


# ---------------------------------------------------------------- research

def ground_dossier(dossier: Dossier, resolve: Resolver = fetch_series) -> tuple[Dossier, list[str]]:
    log: list[str] = []
    claims: list[Claim] = []
    sources = {s.id: s for s in dossier.sources}
    cache: dict[str, list[vd.DataPoint]] = {}
    for c in dossier.claims:
        nums = numbers_in(c.text) if c.data_ref else []
        if not nums:
            claims.append(c)
            continue
        key = f"{c.data_ref.source}:{c.data_ref.series}"
        try:
            if key not in cache:
                cache[key] = resolve(c.data_ref)
            point = pick(cache[key], c.data_ref.period)
        except Exception as e:  # noqa: BLE001 - dataset down: keep the quote-verified claim
            log.append(f"claim {c.id}: data check unavailable ({type(e).__name__}); kept on its quoted source")
            claims.append(c)
            continue
        if point is None:
            log.append(f"claim {c.id}: no {c.data_ref.period or 'latest'} value in {key}; kept on its quoted source")
            claims.append(c)
            continue
        chk = vd.check_number(nums[0][0], point)  # the claim's figure, not a year that precedes it
        sid = f"data-{re.sub(r'[^a-z0-9]+', '-', key.lower())}"
        sources.setdefault(sid, Source(id=sid, url=point.url, title=f"{point.source}: {point.label or key}",
                                       publisher=point.source, fetched=True, fetched_at=point.retrieved_at,
                                       reliability="primary"))
        vv = VerifiedValue(value=point.value, unit=point.unit, period=point.period, source=point.source, url=point.url,
                           retrieved_at=point.retrieved_at, verdict=chk.verdict)
        if chk.verdict in ("supported", "rounded_ok"):
            claims.append(c.model_copy(update={"verified": vv, "source_ids": sorted(set(c.source_ids) | {sid})}))
        elif chk.verdict == "contradicted":
            log.append(f"claim {c.id} revised: '{c.text}' contradicts {point.citation()} ({chk.note})")
            claims.append(Claim(id=c.id, text=f"{point.label or key}: {vd.human(point.value, point.unit)} "
                                               f"({point.period}, {point.source})",
                                source_ids=[sid], supporting_quote=None, contested=c.contested, sensitive=c.sensitive,
                                data_ref=c.data_ref, verified=vv.model_copy(update={"verdict": "supported"})))
        else:
            log.append(f"claim {c.id}: number not checkable against {key}; kept on its quoted source")
            claims.append(c)
    return dossier.model_copy(update={"claims": claims, "sources": list(sources.values())}), log


# ---------------------------------------------------------------- script

_NUM = re.compile(r"\$?\d[\d,]*(?:\.\d+)?\s*(?:%|percent|thousand|million|billion|trillion|bn|mn|tn|[kmbt]\b)?", re.I)


def numbers_in(text: str) -> list[tuple[str, float]]:
    out = []
    for m in _NUM.finditer(text):
        raw = m.group(0).strip()
        v = vd.parse_number(raw)
        if v is None:
            continue
        if 1900 <= v <= 2100 and not re.search(r"[$%]|[a-z]", raw, re.I):  # a bare year is a date
            continue
        if v < 11 and not re.search(r"[$%.]|[a-z]", raw, re.I):  # small counts ("three", "2 airlines") aren't figures
            continue
        out.append((raw, v))
    return out


def claim_numbers(c: Claim) -> list[float]:
    nums = [v for _, v in numbers_in(c.text)]
    if c.verified:
        nums.append(c.verified.value)
    return nums


def _matches(v: float, allowed: list[float], tol: float = 0.03) -> bool:
    return any(abs(v - a) <= tol * max(abs(a), 1e-9) for a in allowed)


def number_problems(d: ScriptDraft, dossier: Dossier) -> list[ClaimVerdict]:
    by_id = {c.id: c for c in dossier.claims}
    out = []
    for s in d.sections:
        for ln in s.lines:
            nums = numbers_in(ln.text)
            if not nums:
                continue
            cited = [by_id[i] for i in ln.claim_ids if i in by_id]
            allowed = [n for c in cited for n in claim_numbers(c)]
            for raw, v in nums:
                if _matches(v, allowed):
                    continue
                anywhere = [c.id for c in dossier.claims if _matches(v, claim_numbers(c))]
                out.append(ClaimVerdict(
                    claim_id=anywhere[0] if anywhere else (ln.claim_ids[0] if ln.claim_ids else None),
                    script_text=ln.text, verdict="needs_source" if anywhere or not cited else "contradicted",
                    note=(f"'{raw}' is in claim {anywhere[0]}, which this line doesn't cite" if anywhere else
                          f"'{raw}' matches no number in the cited claims; use the sourced figure or cut it")))
    return out


# ---------------------------------------------------------------- charts and packaging

def figures(dossier: Dossier) -> list[str]:
    """Human-readable figures a package may show: every number in a verified claim."""
    out: list[str] = []
    for c in dossier.claims:
        if c.verified:
            out.append(vd.human(c.verified.value, c.verified.unit))
        out += [raw for raw, _ in numbers_in(c.text)]
    return list(dict.fromkeys(out))


def chart_for(ref: DataRef, title: str, *, start: str = "", annual: bool = True, resolve: Resolver = fetch_series,
              **kw):
    pts = [p for p in resolve(ref) if not start or (_year(p.period) or "") >= start[:4]]
    if annual and ref.source.lower() == "fred":
        pts = vd.annual(pts)
    return vd.line_chart(pts, title=title, **kw)


def graphic_figure_problems(props_list: list[tuple[str, str, dict]], allowed_figures: list[str]) -> list[str]:
    """(beat_id, component, props) -> problems for numbers on screen not among the dossier's figures.
    Charts built by chart_for are exempt: they carry their dataset citation."""
    allowed = [v for f in allowed_figures if (v := vd.parse_number(f)) is not None]
    out = []
    for beat, comp, props in props_list:
        if str(props.get("source", "")).startswith(("FRED", "SEC EDGAR", "Wikidata", "World Bank")):
            continue
        vals: list[float] = []
        if comp == "big_number" and isinstance(props.get("value"), (int, float)):
            vals.append(float(props["value"]))
        if comp == "bar_chart":
            vals += [float(b["value"]) for b in props.get("bars", []) if isinstance(b.get("value"), (int, float))]
        for v in vals:
            scaled = [v, v * 1e3, v * 1e6, v * 1e9]  # charts often show "22" with a "B" suffix
            if not any(_matches(x, allowed) for x in scaled):
                out.append(f"{beat}: {comp} shows {v:g}, which matches no verified figure in the dossier")
    return out


def ground_proposition(prop, dossier: Dossier):
    """Packaging may only show numbers the research checked: fill AudienceProposition.verified_figures."""
    return prop.model_copy(update={"verified_figures": list(dict.fromkeys(prop.verified_figures + figures(dossier)))})
