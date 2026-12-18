"""The fact-check gate. See the package docstring for the stages and the status rules."""

from __future__ import annotations

import hashlib
import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from ..script_engine import pairs as P
from ..script_engine.errors import BudgetExceeded
from ..script_engine.runtime import Checkpoint, Citation, Roles, StageLedger, cap_tokens, norm_url
from .net import NetLog, fetch as net_fetch, find, host, keyword_excerpts

log = logging.getLogger("studio.factcheck")

Status = Literal["VERIFIED-PRIMARY", "VERIFIED-SECONDARY", "SNIPPET-ONLY", "CONTRADICTED", "UNVERIFIABLE-HERE"]
ORDER = ["CONTRADICTED", "UNVERIFIABLE-HERE", "SNIPPET-ONLY", "VERIFIED-SECONDARY", "VERIFIED-PRIMARY"]

# Hosts whose own pages are the original record (official data, filings, courts, central banks, regulators).
PRIMARY_HOST = re.compile(r"(\.gov$|\.mil$|(^|\.)sec\.gov$|stlouisfed\.org$|federalreserve|(^|\.)frb|bostonfed\.org$|"
                          r"newyorkfed\.org$|philadelphiafed\.org$|clevelandfed\.org$|chicagofed\.org$|"
                          r"kansascityfed\.org$|dallasfed\.org$|richmondfed\.org$|atlantafed\.org$|frbsf\.org$|"
                          r"minneapolisfed\.org$|uscourts\.gov$|courtlistener\.com$|supremecourt\.gov$|bis\.org$|"
                          r"imf\.org$|worldbank\.org$|oecd\.org$|europa\.eu$|bankofengland\.co\.uk$|ecb\.europa\.eu$)")


def is_primary_host(h: str) -> bool:
    return bool(PRIMARY_HOST.search(h or ""))


def source_key(url: str) -> str:
    """Independence key: mirrors of one page count once (Wikipedia and its mirrors are one source)."""
    h = host(url)
    if any(w in h for w in ("wikipedia", "wikiwand", "wikimili", "wiki")):
        return "wikipedia"
    parts = h.split(".")
    return ".".join(parts[-3:]) if len(parts) > 2 and len(parts[-1]) == 2 and len(parts[-2]) <= 3 else ".".join(parts[-2:])


# ---------------------------------------------------------------- schemas

class Claim(BaseModel):
    id: str = Field(description="C01, C02, ...")
    sentence: int = Field(description="the sentence number in the numbered script")
    kind: Literal["number", "date", "quote", "attribution", "event", "causal", "comparison", "name"]
    claim: str = Field(description="the claim restated as one checkable statement")
    spoken_span: str = Field(description="the words in the spoken sentence that make the claim")
    display_span: str = Field(description="the same words in the display sentence (with numerals)")
    quote: str = Field(description="for quotes: the exact quoted words; else ''")
    on_screen: bool = Field(description="true for a direct quotation (shown on screen as a document quote)")
    fact_ids: list[str] = Field(description="ids of facts in the facts file that this claim relies on")
    priority: Literal["high", "normal"] = Field(description="high = load-bearing for the story, or a quote")
    subject: str = Field("", description="for a figure: the named thing it measures, as a source would name it "
                                         "(e.g. 'Membership Rewards liability', 'prime rate'); else ''")


class Claims(BaseModel):
    claims: list[Claim]


class FredRef(BaseModel):
    series_id: str
    period: str = Field(description="YYYY for an annual mean, or YYYY-MM-DD for a dated value")


class EdgarRef(BaseModel):
    cik: str
    concept: str
    fiscal_year: str


class ClaimPlan(BaseModel):
    id: str
    urls: list[str] = Field(description="source URLs to read directly: the facts file's source for this claim first")
    fred: list[FredRef]
    edgar: list[EdgarRef]
    query: str = Field(description="a web search that would confirm or contradict the claim")


class Plans(BaseModel):
    plans: list[ClaimPlan]


class Finding(BaseModel):
    id: str
    verdict: Literal["supports", "contradicts", "unclear"]
    correct_value: str = Field(description="if contradicted: what the source says instead; else ''")
    source_url: str = Field(description="a URL the search returned")
    source_words: str = Field(description="the exact words of the source")


class Findings(BaseModel):
    findings: list[Finding]


class Evidence(BaseModel):
    kind: Literal["official-data", "direct-read", "snippet", "search-answer"]
    url: str
    excerpt: str = ""
    signal: Literal["match", "supports", "contradicts", "unclear"] = "unclear"
    primary: bool = False
    note: str = ""


class Judgement(BaseModel):
    id: str
    status: Status
    correct_value: str = Field(description="for CONTRADICTED: the correct value or wording, with its source")
    supporting_urls: list[str] = Field(description="evidence URLs that support the claim as worded")
    settle_hosts: list[str] = Field(description="hosts whose pages would settle it if they could be read here")
    risk: Literal["high", "normal"] = Field(description="high = wrong or misleading if left as is")
    note: str


class Judgements(BaseModel):
    judgements: list[Judgement]


class Edit(BaseModel):
    claim_ids: list[str]
    sentence: int
    spoken: str = Field(description="the corrected spoken sentence (numbers in words), or '' to delete it")
    display: str = Field(description="the same sentence for the screen (numerals), or '' to delete it")
    why: str


class Edits(BaseModel):
    edits: list[Edit]


class ClaimResult(BaseModel):
    claim: Claim
    status: Status
    correct_value: str = ""
    evidence: list[Evidence] = []
    settle_hosts: list[str] = []
    risk: str = "normal"
    note: str = ""
    fixed: str = ""  # "applied", "rejected: ...", or ""


class GateReport(BaseModel):
    locked: bool
    blockers: list[str]
    counts: dict[str, int]
    claims: list[ClaimResult]
    edits: list[dict]
    settle_hosts: dict[str, list[str]]
    refused_hosts: dict[str, str]
    lint_after: list[str]
    notes: list[str] = []
    incomplete: list[str] = []  # checks the budget did not cover: not locked, status BUDGET_EXHAUSTED
    spend: dict = {}

    @property
    def status(self) -> str:
        return "BLOCKED" if self.blockers else "BUDGET_EXHAUSTED" if self.incomplete else "LOCKED"


@dataclass
class GateConfig:
    apply_weak: bool = True  # also soften UNVERIFIABLE-HERE claims the judge marks high-risk (ep02 cut one)
    search_batch: int = 10
    max_fetches: int = 24
    workers: int = 4


SYSTEM = ("You are the fact-checker at a documentary channel with a reputation to lose. You are strict about numbers, "
          "dates, attributions, quotes, causality and implied claims. You are not a style editor.")


class FactGate:
    def __init__(self, llm, search, roles: Roles, ledger: StageLedger, out: Path, cfg: GateConfig | None = None,
                 netlog: NetLog | None = None, fetch=None, fred=None, edgar=None):
        self.llm, self.search, self.roles, self.ledger = llm, search, roles, ledger
        self.out = Path(out)
        self.cfg = cfg or GateConfig()
        self.ck = Checkpoint(self.out, "factcheck")
        self.netlog = netlog or NetLog(self.out / "network.json")
        raw = fetch or (lambda u: net_fetch(u, self.netlog))
        cache: dict[str, object] = {}

        def once(u: str):  # each URL is read once per run (SEC asks automated clients to keep requests low)
            if u not in cache:
                cache[u] = raw(u)
            return cache[u]
        self._fetch = once
        self._fred, self._edgar = fred, edgar
        self.notes: list[str] = []

    def call(self, *, agent, schema, prompt, model, effort="low", reserve=0.03, max_tokens=16000, system=SYSTEM):
        agent = f"factcheck.{agent}"
        self.ledger.check(agent, reserve)
        cap_tokens(agent, max_tokens)
        return self.llm.structured(system=system, prompt=prompt, schema=schema, agent=agent, model=model, effort=effort)

    # ---- 1. extract

    EXTRACT_CHUNK = 45  # sentences per extraction call: a whole 1,900-word script overran 10k output tokens

    def extract(self, pair: P.ScriptPair, facts: str) -> Claims:
        """Claims in chunks of sentences (numbered globally, so a claim's sentence index needs no offset). A chunk
        that fails degrades to code-found claims for its sentences, and the gate is then INCOMPLETE, never LOCKED:
        the salad-oil run's one-call extraction hit max_tokens and the gate locked a script it had not read."""
        sp, dp = pair.flat("spoken"), pair.flat("display")

        def run():
            got: list[Claim] = []
            for a in range(0, len(sp), self.EXTRACT_CHUNK):
                b = min(len(sp), a + self.EXTRACT_CHUNK)
                try:
                    got += [c for c in self._extract_call(sp, dp, facts, a, b).claims if a <= c.sentence < b]
                except BudgetExceeded:
                    raise
                except Exception as e:  # degrade to code-found claims (every figure and quotation), and say so
                    self.notes.append(f"claim extraction failed for sentences {a}-{b - 1} ({str(e)[:160]}); claims "
                                      "there come from code coverage only")
            seen, uniq = set(), []
            for i, c in enumerate(got, 1):  # ids unique across chunks
                c = c.model_copy(update={"id": f"C{i:02d}"}) if c.id in seen else c
                seen.add(c.id)
                uniq.append(c)
            return Claims(claims=self.cover(uniq, sp, dp))
        return self.ck.step("01_claims", Claims, run)

    def _extract_call(self, sp, dp, facts, a: int = 0, b: int | None = None) -> Claims:
        b = len(sp) if b is None else b
        ctx = " ".join(sp[max(0, a - 3):a])
        return self.call(agent=f"extract.{a:03d}" if a or b < len(sp) else "extract", schema=Claims,
                         model=self.roles["extract"], effort="low", reserve=0.03,
                         max_tokens=16000, prompt=f"""Extract EVERY checkable claim in sentences {a}-{b - 1} of this narration: every number,
date, name-plus-role, quote, attribution ("X told the Times"), event, comparison and causal claim, including
implied ones ("first", "only", "more than"). One claim per checkable statement; a sentence can hold several.
Quotes: the exact quoted words; on_screen = true for every direct quotation. Link each claim to the ids of the
facts it relies on. Use the sentence numbers as given.
{f"{chr(10)}CONTEXT BEFORE (not to extract): {ctx}{chr(10)}" if ctx else ""}
SPOKEN (numbered sentences)
{chr(10).join(f'[{i}] {sp[i]}' for i in range(a, b))}

DISPLAY (same sentences, numerals)
{chr(10).join(f'[{i}] {dp[i]}' for i in range(a, min(b, len(dp))))}

FACTS FILE
{facts[:60000]}""")

    @staticmethod
    def cover(claims: list[Claim], sp: list[str], dp: list[str]) -> list[Claim]:
        """Every sentence with a figure or a quotation gets at least one claim; quotes are on screen."""
        out = [c for c in claims if 0 <= c.sentence < len(sp)]
        have = {c.sentence for c in out}
        n = len(out)
        for i, (s, d) in enumerate(zip(sp, dp)):
            fig = bool(re.search(r"\d", d))
            q = re.search(r"[\"\u201c]([^\"\u201d]{3,})[\"\u201d]", d)
            if (fig or q) and i not in have:
                n += 1
                out.append(Claim(id=f"CX{n:02d}", sentence=i, kind="quote" if q else "number", claim=d,
                                 spoken_span=s, display_span=d, quote=q.group(1) if q else "", on_screen=bool(q),
                                 fact_ids=[], priority="high" if q else "normal"))
        for c in out:
            q = re.search(r"[\"\u201c]([^\"\u201d]{3,})[\"\u201d]", dp[c.sentence])
            if c.kind == "quote" or (c.quote and q):
                c.on_screen = True
                c.quote = c.quote or (q.group(1) if q else "")
        return out

    # ---- 2. plan

    def plan(self, claims: Claims, facts_json: list[dict], facts: str) -> Plans:
        def run():
            try:
                p = self._plan_call(claims, facts)
            except BudgetExceeded:
                raise
            except Exception as e:  # degrade to a code plan: the facts file's sources, the claim as the query
                self.notes.append(f"check planning failed ({str(e)[:160]}); plan = the facts file's sources only")
                p = Plans(plans=[])
            # the facts file's own source for each linked fact always comes first
            by_fact = {f["id"]: f.get("source_url", "") for f in facts_json}
            by_id = {x.id: x for x in p.plans}
            for c in claims.claims:
                pl = by_id.get(c.id) or ClaimPlan(id=c.id, urls=[], fred=[], edgar=[], query=c.claim)
                urls = [by_fact[f] for f in c.fact_ids if by_fact.get(f)] + pl.urls
                pl.urls = list(dict.fromkeys(u for u in urls if u.startswith("http")))[:4]
                by_id[c.id] = pl
            return Plans(plans=[by_id[c.id] for c in claims.claims])
        return self.ck.step("02_plan", Plans, run)

    def _plan_call(self, claims: Claims, facts: str) -> Plans:
        return self.call(agent="plan", schema=Plans, model=self.roles["extract"], effort="low", reserve=0.02,
                         max_tokens=8000, prompt=f"""For each claim, plan how to check it against reachable sources:
- urls: the source URL(s) from the facts file for the facts it relies on (exactly as written there), plus any
  primary document URL you are sure of (a filing, a paper, a court record, an official page);
- fred: FRED series and period when the claim is a published US macro series (interest rates, CPI...);
- edgar: SEC XBRL (10-digit CIK, us-gaap concept, fiscal year) when it is a US-listed company's reported figure;
- query: one web search that would confirm or contradict it.

CLAIMS
{json.dumps([c.model_dump(include={'id', 'claim', 'kind', 'quote', 'fact_ids'}) for c in claims.claims], indent=1)}

FACTS FILE
{facts[:60000]}""")

    # ---- 3. evidence

    class Bundle(BaseModel):
        evidence: dict[str, list[Evidence]]
        citations: list[Citation] = []
        skipped: list[str] = []  # checks the budget did not cover (the gate is then incomplete, not locked)

    def evidence(self, claims: Claims, plans: Plans) -> "FactGate.Bundle":
        def run():
            ev: dict[str, list[Evidence]] = {c.id: [] for c in claims.claims}
            by = {c.id: c for c in claims.claims}
            plan_by = {p.id: p for p in plans.plans}
            # direct reads: each URL once, in plan order, up to the fetch cap
            urls = list(dict.fromkeys(u for p in plans.plans for u in p.urls))[: self.cfg.max_fetches]
            with ThreadPoolExecutor(self.cfg.workers) as ex:
                pages = dict(zip(urls, ex.map(self._fetch, urls)))
            for cid, pl in plan_by.items():
                c = by[cid]
                for u in pl.urls:
                    pg = pages.get(u)
                    if pg is None or not pg.ok:
                        continue
                    prim = is_primary_host(host(u)) or self._fact_primary(c, u)
                    needle = c.quote or ""
                    hit = find(pg.text, needle) if needle else None
                    if hit:
                        ev[cid].append(Evidence(kind="direct-read", url=u, excerpt=hit, signal="match", primary=prim,
                                                note="quoted words found verbatim on the page"))
                    elif not c.quote and (win := _figures_on_page(c.display_span, pg.text, c.claim + ' ' + c.spoken_span, c.subject)):
                        ev[cid].append(Evidence(kind="direct-read", url=u, primary=prim, signal="supports", excerpt=win,
                                                note="each figure, its unit and the subject found in one sentence or "
                                                     "table row of the page (code check)"))
                    else:
                        keys = _keys(c)
                        for x in keyword_excerpts(pg.text, keys, limit=2):
                            ev[cid].append(Evidence(kind="direct-read", url=u, excerpt=x, primary=prim,
                                                    note="page read; excerpt around the claim's key terms" +
                                                         ("; the quoted words were NOT found verbatim" if needle else "")))
            # official data
            for cid, pl in plan_by.items():
                for fr in pl.fred[:2]:
                    ev[cid] += self._fred_evidence(by[cid], fr)
                for ed in pl.edgar[:2]:
                    ev[cid] += self._edgar_evidence(by[cid], ed)
                    ev[cid] += self._filing_evidence(by[cid], ed)
            # search, in batches, for claims not settled by a primary match
            todo = [c for c in claims.claims if not any(e.primary and e.signal in ("match", "supports") for e in ev[c.id])]
            cites: list[Citation] = []
            groups = [todo[i:i + self.cfg.search_batch] for i in range(0, len(todo), self.cfg.search_batch)]
            skipped: list[str] = []

            def ask(gi_group):
                gi, g = gi_group
                agent = f"factcheck.search.g{gi}"
                try:
                    self.ledger.check(agent, 0.03 + 0.08)  # keep enough for the judge and the fixes
                except BudgetExceeded as e:
                    self.notes.append(f"{agent}: search skipped for {len(g)} claims ({str(e)[:120]})")
                    skipped.append(f"search for {len(g)} claims ({', '.join(c.id for c in g[:6])}"
                                   f"{', ...' if len(g) > 6 else ''}) skipped: budget")
                    return None, []
                try:
                    return self._search(agent, g, plan_by)
                except Exception as e:  # a provider failure: record it, keep the other evidence
                    self.notes.append(f"{agent}: search failed ({str(e)[:160]})")
                    return None, []

            with ThreadPoolExecutor(self.cfg.workers) as ex:
                results = list(ex.map(ask, enumerate(groups)))
            for ans, cs in results:
                cites += cs
                snip = {norm_url(c.url): c.snippet for c in cs}
                for f in (ans.findings if ans else []):
                    if f.id not in ev:
                        continue
                    returned = norm_url(f.source_url) in snip
                    ev[f.id].append(Evidence(kind="snippet" if returned else "search-answer", url=f.source_url,
                                             excerpt=(f.source_words + ("\n[engine excerpt] " + _clip(snip[norm_url(f.source_url)], f.source_words)
                                                                        if returned else ""))[:1500],
                                             signal=f.verdict, note=(f"correct value: {f.correct_value}. " if f.correct_value else "")
                                             + ("" if returned else "URL not among the search results")))
            return FactGate.Bundle(evidence=ev, citations=cites, skipped=skipped)
        return self.ck.step("03_evidence", FactGate.Bundle, run)

    def _search(self, agent: str, group: list[Claim], plan_by: dict) -> tuple:
        return self.search.ask(agent=agent, schema=Findings, max_results=4, prompt=(
            "Check each claim with web search. For each: supports / contradicts / unclear, the source URL "
            "(only URLs the search returned), the source's exact words, and if contradicted what the source "
            "says instead. Prefer original documents and official data over write-ups.\n\n" +
            json.dumps([{"id": c.id, "claim": c.claim, "quote": c.quote,
                         "search": plan_by[c.id].query} for c in group], indent=1)))

    def filing_url(self, cik: str, fiscal_year: str, form: str = "10-K") -> str | None:
        """The annual report itself on www.sec.gov (EDGAR's own copy, the record of filing), found through the
        submissions API. This is the planned primary source for a company's reported figures and wording; it is
        consulted because the claim names a filing, never as a stand-in for a host that was refused."""
        sub = self._fetch(f"https://data.sec.gov/submissions/CIK{cik.zfill(10)}.json")
        if not getattr(sub, "ok", False):
            return None
        try:
            r = json.loads(sub.text)["filings"]["recent"]
        except (ValueError, KeyError):
            return None
        for f, rep_, acc, doc in zip(r["form"], r["reportDate"], r["accessionNumber"], r["primaryDocument"]):
            if f == form and rep_.startswith(fiscal_year) and doc:
                return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/{doc}"
        return None

    def _filing_evidence(self, c: Claim, ed: EdgarRef) -> list[Evidence]:
        url = self.filing_url(ed.cik, ed.fiscal_year)
        if not url:
            return []
        pg = self._fetch(url)
        if not pg.ok:
            return [Evidence(kind="direct-read", url=url, note=f"filing read failed: {pg.error[:160]}")]
        if c.quote and (hit := find(pg.text, c.quote)):
            return [Evidence(kind="direct-read", url=url, excerpt=hit, signal="match", primary=True,
                             note="quoted words found verbatim in the filing")]
        if not c.quote and (win := _figures_on_page(c.display_span, pg.text, c.claim + ' ' + c.spoken_span, c.subject)):
            return [Evidence(kind="direct-read", url=url, primary=True, signal="supports", excerpt=win,
                             note="each figure, its unit and the subject found in one sentence or table row of "
                                  "the filing (code check)")]
        return [Evidence(kind="direct-read", url=url, excerpt=x, primary=True, note="filing read; excerpt around key terms")
                for x in keyword_excerpts(pg.text, _keys(c), limit=1)]

    def _fact_primary(self, c: Claim, url: str) -> bool:
        return any(f.get("source_url") == url and f.get("status") == "PRIMARY" for f in self._facts_json
                   if f.get("id") in c.fact_ids)

    def _fred_evidence(self, c: Claim, fr: FredRef) -> list[Evidence]:
        from .. import verified_data as vd
        url = f"https://fred.stlouisfed.org/series/{fr.series_id}"

        def getter(u: str) -> bytes:
            pg = self._fetch(u)
            if not pg.ok:
                raise RuntimeError(("refused by the network proxy: " if pg.refused else "") + pg.error)
            return pg.text.encode()
        try:
            pts = (self._fred or (lambda s: vd.fred_series(s, fetch=getter)))(fr.series_id)
        except Exception as e:
            return [Evidence(kind="official-data", url=url, note=f"FRED read failed: {str(e)[:200]}")]
        if len(fr.period) == 4:
            pts = [p for p in vd.annual(pts) if p.period == fr.period]
        else:
            pts = [p for p in pts if p.period <= fr.period][-1:]
        if not pts:
            return [Evidence(kind="official-data", url=url, note=f"no {fr.series_id} value for {fr.period}")]
        chk = vd.check_number(_number_text(c), pts[0])
        sig = {"supported": "supports", "rounded_ok": "supports", "contradicted": "contradicts"}.get(chk.verdict, "unclear")
        return [Evidence(kind="official-data", url=url, primary=True, signal=sig,
                         excerpt=f"{fr.series_id} {pts[0].period}: {pts[0].value:g} ({pts[0].note or 'value'})",
                         note=f"check_number: {chk.verdict}. {chk.note} {chk.revision}".strip())]

    def _edgar_evidence(self, c: Claim, ed: EdgarRef) -> list[Evidence]:
        from .. import verified_data as vd

        def getter(u: str) -> bytes:
            pg = self._fetch(u)
            if not pg.ok:
                raise RuntimeError(("refused by the network proxy: " if pg.refused else "") + pg.error)
            return pg.text.encode()
        try:
            pts = (self._edgar or (lambda cik, con: vd.edgar_annual(cik, con, fetch=getter)))(ed.cik.zfill(10), ed.concept)
        except Exception as e:
            return [Evidence(kind="official-data", url="https://data.sec.gov/", note=f"EDGAR read failed: {str(e)[:200]}")]
        pts = [p for p in pts if ed.fiscal_year in p.period]
        if not pts:
            return []
        chk = vd.check_number(_number_text(c), pts[-1])
        sig = {"supported": "supports", "rounded_ok": "supports", "contradicted": "contradicts"}.get(chk.verdict, "unclear")
        return [Evidence(kind="official-data", url=pts[-1].url, primary=True, signal=sig,
                         excerpt=f"{pts[-1].label} {pts[-1].period}: {pts[-1].value:,.0f}",
                         note=f"check_number: {chk.verdict}. {chk.note}")]

    # ---- 4. judge, then the status rules in code

    JUDGE_CHUNK = 30  # claims per judge call: 100+ claims overran the 12k output cap (salad-oil, live)

    def judge(self, claims: Claims, bundle: "FactGate.Bundle") -> Judgements:
        """Statuses from the evidence, in chunks of claims. A chunk the judge could not answer is recorded in
        self.judge_failed: without a judge no contradiction can be found, so the gate is then incomplete."""
        self.judge_failed: list[str] = getattr(self, "judge_failed", [])

        def run():
            items = []
            for c in claims.claims:
                items.append({"id": c.id, "claim": c.claim, "quote": c.quote, "sentence": c.display_span,
                              "evidence": [e.model_dump() | {"excerpt": e.excerpt[:700]} for e in bundle.evidence[c.id][:6]]})
            out: list[Judgement] = []
            for a in range(0, len(items), self.JUDGE_CHUNK):
                part = items[a:a + self.JUDGE_CHUNK]
                try:
                    out += self._judge_call(part, a, len(items)).judgements
                except BudgetExceeded:
                    raise
                except Exception as e:  # noqa: BLE001 - recorded; the gate will not lock on code statuses alone
                    msg = f"evidence judge failed for claims {part[0]['id']}..{part[-1]['id']} ({str(e)[:140]})"
                    self.judge_failed.append(msg)
                    self.notes.append(msg)
            return Judgements(judgements=out)
        return self.ck.step("04_judge", Judgements, run)

    def _judge_call(self, items: list[dict], a: int, n: int) -> Judgements:
        refused = sorted(self.netlog.refused)
        return self.call(agent="judge" if len(items) == n else f"judge.{a:03d}", schema=Judgements,
                         model=self.roles["verify"], effort="medium",
                         reserve=0.03, max_tokens=16000, prompt=f"""Give each claim a status from its evidence ONLY:
- VERIFIED-PRIMARY: the original document or official data, read directly here (kind direct-read with primary
  true, or official-data), says it; for a quote, the words were found verbatim (signal match).
- VERIFIED-SECONDARY: two or more independent sources support it (mirrors/syndications of one page count once).
- SNIPPET-ONLY: only search excerpts support it.
- CONTRADICTED: a source says otherwise. Give the correct value or wording in correct_value, with the source.
  Use this also when the claim's wording misstates what sources agree on (wrong timing, wrong basis, wrong
  attribution), not only for wrong numbers.
- UNVERIFIABLE-HERE: nothing here settles it. Name the hosts whose pages would settle it.
Mark risk high when the claim would be wrong or misleading on air if left as is. Rounding the way people
speak is fine. Hosts the network refused in this run: {', '.join(refused) or 'none'}.

{json.dumps(items, indent=1)}""")

    @staticmethod
    def finalize(c: Claim, j: Judgement | None, ev: list[Evidence]) -> tuple[str, str]:
        """The status rules, enforced in code whatever the judge said. Returns (status, why-downgraded)."""
        if j is None:  # no judge: the code's own evidence decides, and only upward from what it can prove
            want = "VERIFIED-PRIMARY" if ev else "UNVERIFIABLE-HERE"
        else:
            want = j.status
        prim_ok = [e for e in ev if e.primary and e.kind in ("direct-read", "official-data")
                   and (e.signal == "match" or (e.signal == "supports" and not c.quote)
                        # an excerpt the code could not match counts only when a judge read it and said so
                        or (j is not None and e.signal == "unclear" and e.kind == "direct-read" and e.excerpt
                            and not c.quote and want == "VERIFIED-PRIMARY"))]
        contra = [e for e in ev if e.signal == "contradicts"]
        if any(e.kind == "official-data" and e.signal == "contradicts" for e in ev):
            return "CONTRADICTED", "official data contradicts it"
        if want == "CONTRADICTED":
            return ("CONTRADICTED", "") if (contra or ev) else ("UNVERIFIABLE-HERE", "judge said contradicted with no evidence")
        if c.quote and any(e.signal == "match" and e.primary for e in ev):
            return "VERIFIED-PRIMARY", ""
        if want == "VERIFIED-PRIMARY" and prim_ok:
            return "VERIFIED-PRIMARY", ""
        support_urls = set(j.supporting_urls if j else []) & {e.url for e in ev}
        support = {e.url for e in ev if e.signal in ("supports", "match") and e.kind != "search-answer"} | support_urls
        indep = {source_key(u) for u in support if u}
        why = "" if want not in ("VERIFIED-PRIMARY",) else "no direct read of a primary source matched"
        if len(indep) >= 2 and want in ("VERIFIED-PRIMARY", "VERIFIED-SECONDARY"):
            return "VERIFIED-SECONDARY", why
        if indep and want in ("VERIFIED-PRIMARY", "VERIFIED-SECONDARY", "SNIPPET-ONLY"):
            return "SNIPPET-ONLY", why or ("only one independent source" if want == "VERIFIED-SECONDARY" else "")
        if want in ("VERIFIED-PRIMARY", "VERIFIED-SECONDARY", "SNIPPET-ONLY"):
            return "UNVERIFIABLE-HERE", "no supporting evidence in the bundle"
        return want, ""

    # ---- 5. fix

    def fix(self, pair: P.ScriptPair, results: list[ClaimResult]) -> Edits:
        need = [r for r in results if r.status == "CONTRADICTED"
                or (self.cfg.apply_weak and r.status == "UNVERIFIABLE-HERE" and r.risk == "high")]
        if not need:
            return Edits(edits=[])
        sp, dp = pair.flat("spoken"), pair.flat("display")
        idx = sorted({r.claim.sentence for r in need})

        def run():
            return self.call(agent="fix", schema=Edits, model=self.roles["fixer"], effort="medium", reserve=0.02,
                             max_tokens=6000, prompt=f"""Write MINIMAL edits for these claims. Contradicted: correct
the claim to what the sources say. High-risk unverifiable: soften or cut only the unsupported part. Change as
few words as possible and keep the voice and rhythm. Write each edit twice: the spoken sentence (numbers in
words, no digits or symbols) and the display sentence (numerals), saying the same words. Keep the sentence
count the same unless you delete the sentence (then both are ''). If a date-led sentence is needed, put the
date after the subject ("Airline security handed Vroom a letter in July two thousand eight.").

Golden example (ep02):
- spoken "He bought his pass in nineteen eighty-seven, and a companion pass with it." ->
  "He bought his pass in nineteen eighty-seven, and added a companion pass two years later."
  display "He bought his pass in 1987, and added a companion pass two years later."
- a sentence resting on an unverifiable legal standard ("as long as it's used in good faith") lost that clause.

CLAIMS TO FIX
{json.dumps([{'id': r.claim.id, 'sentence': r.claim.sentence, 'status': r.status, 'claim': r.claim.claim,
              'correct_value': r.correct_value, 'note': r.note} for r in need], indent=1)}

SENTENCES (spoken | display)
{chr(10).join(f'[{i}] {sp[i]} | {dp[i]}' for i in idx)}""")
        return self.ck.step("05_edits", Edits, run)

    # ---- the gate

    def run(self, spoken: str, display: str, facts: str = "", facts_json: list[dict] | None = None) -> GateReport:
        self._facts_json = facts_json or []
        pair = P.ScriptPair.from_text(spoken, display)
        orig_sp, orig_dp = pair.flat("spoken"), pair.flat("display")
        claims = self.extract(pair, facts)
        plans = self.plan(claims, self._facts_json, facts)
        bundle = self.evidence(claims, plans)
        incomplete = list(bundle.skipped)
        incomplete += [n for n in self.notes if n.startswith("claim extraction failed")]
        if not claims.claims and len(orig_sp) >= 5:
            incomplete.append(f"no claims extracted from {len(orig_sp)} sentences: nothing was checked")
        try:
            js = {j.id: j for j in self.judge(claims, bundle).judgements}
        except Exception as e:  # budget or provider failure: statuses then come from the code rules alone
            if isinstance(e, BudgetExceeded):
                incomplete.append(f"evidence judge skipped: budget ({str(e)[:120]})")
            log.warning("judge skipped: %s", e)
            self.notes.append(f"evidence judge skipped ({str(e)[:160]}); statuses come from the code rules alone")
            js = {}
        # a claim no judge read cannot be found contradicted: the gate is then incomplete, never locked (this
        # also holds on resume, where a cached partial judgement carries no failure note)
        unjudged = [c.id for c in claims.claims if c.id not in js]
        if unjudged and not any(x.startswith("evidence judge skipped: budget") for x in incomplete):
            incomplete.append(f"{len(unjudged)} of {len(claims.claims)} claims have no judgement "
                              f"({', '.join(unjudged[:8])}{'...' if len(unjudged) > 8 else ''}): no contradiction "
                              "can be found there")
        plan_by = {p.id: p for p in plans.plans}
        results = []
        for c in claims.claims:
            ev = bundle.evidence.get(c.id, [])
            j = js.get(c.id)
            st, why = self.finalize(c, j, ev)
            hosts = set(j.settle_hosts if j else [])
            if st != "VERIFIED-PRIMARY":
                hosts |= {host(u) for u in plan_by.get(c.id, ClaimPlan(id="", urls=[], fred=[], edgar=[], query="")).urls}
            results.append(ClaimResult(claim=c, status=st, correct_value=j.correct_value if j else "", evidence=ev,
                                       settle_hosts=sorted(h for h in hosts if h), risk=j.risk if j else "normal",
                                       note=((j.note if j else "no judgement (budget)") + (f" [code: {why}]" if why else ""))))
        # fixes, back to front so sentence numbers stay valid
        try:
            edits = self.fix(pair, results)
        except Exception as e:
            self.notes.append(f"fixes not written ({str(e)[:160]}); contradicted claims stay as blockers")
            edits = Edits(edits=[])
        applied = []
        by_claim = {r.claim.id: r for r in results}
        for e in sorted(edits.edits, key=lambda e: -e.sentence):
            ok = 0 <= e.sentence < len(orig_sp) and pair.replace(e.sentence, e.spoken, e.display)
            rec = {"sentence": e.sentence, "claims": e.claim_ids, "why": e.why, "applied": bool(ok),
                   "spoken_before": orig_sp[e.sentence] if 0 <= e.sentence < len(orig_sp) else "",
                   "display_before": orig_dp[e.sentence] if 0 <= e.sentence < len(orig_dp) else "",
                   "spoken_after": e.spoken, "display_after": e.display}
            applied.append(rec)
            for cid in e.claim_ids:
                if cid in by_claim:
                    by_claim[cid].fixed = "applied" if ok else "rejected: spoken/display would drift"
        repairs = P.repair_date_openers(pair, P.house_cap("date_openers", 3))
        applied += [{"lint_repair": r, "applied": True} for r in repairs]
        new_sp, new_dp = pair.texts()
        from studio.script_engine.craft import load_craft
        lint_after = load_craft().lint(new_sp)["problems"]

        blockers, settle = [], {}
        for r in results:
            if r.claim.on_screen and r.status != "VERIFIED-PRIMARY" and r.fixed != "applied":
                hs = r.settle_hosts or ["(no reachable source identified)"]
                blockers.append(f"{r.claim.id} on-screen quote \"{r.claim.quote[:80]}\" is {r.status}; would be settled "
                                f"by reading: {', '.join(hs)}")
            if r.status == "CONTRADICTED" and r.fixed != "applied":
                blockers.append(f"{r.claim.id} contradicted and not fixed: {r.claim.claim[:100]} -> {r.correct_value[:160]}")
            if r.status not in ("VERIFIED-PRIMARY",):
                for h in r.settle_hosts:
                    settle.setdefault(h, []).append(r.claim.id)
        counts = {s: sum(r.status == s for r in results) for s in ORDER}
        rep = GateReport(locked=not blockers and not incomplete, blockers=blockers, incomplete=incomplete, counts=counts, claims=results, edits=applied,
                         settle_hosts=settle, refused_hosts=dict(self.netlog.refused), lint_after=lint_after,
                         notes=self.notes, spend=self.ledger.summary())
        self.ck.write("final.txt", new_sp)
        self.ck.write("final_display.txt", new_dp)
        (self.out / "claims.json").write_text(rep.model_dump_json(indent=1))
        (self.out / "lock.json").write_text(json.dumps({"locked": rep.locked, "status": rep.status, "blockers": blockers,
                                                        "incomplete": incomplete,
                                                        "settle_hosts": settle, "refused_hosts": rep.refused_hosts}, indent=1))
        self.ck.write("factcheck.md", report_md(rep))
        self.ck.write("script_fixes.md", fixes_md(applied))
        return rep


def _keys(c: Claim) -> list[str]:
    ks = re.findall(r"\$?\d[\d,.]*%?", c.display_span) + re.findall(r"\b[A-Z][a-z]+(?:\s[A-Z][a-z]+)*", c.claim)
    return [k for k in ks if len(k) >= 3][:6]


STOP = set("""about after again against because before being between could their there these those which while
would where other every first never still since often under until again among much many most more less than that
this with from into over also only some such them they were what when your said says just like percent billion
million thousand hundred dollars dollar points point years year cents""".split())

SCALE = {"thousand": "thousand", "k": "thousand", "million": "million", "mn": "million", "m": "million",
         "billion": "billion", "bn": "billion", "b": "billion", "trillion": "trillion", "tn": "trillion"}
_FIG = re.compile(r"(?P<cur>\$|us\$|usd\s?)?\s?(?P<num>\d[\d,]*(?:\.\d+)?)\s?(?P<unit>%|percent|per cent|"
                  r"thousand|million|billion|trillion|bn|mn|tn|k\b|m\b|b\b|basis points|bps)?", re.I)


def figures(text: str) -> list[dict]:
    """Each figure in a text with its unit: {"num": "16.5", "cur": True, "unit": "billion"|"percent"|"", "raw"}.
    Years and other bare numbers keep unit ''. Single digits are ignored (counts like 'two cards' are words)."""
    out = []
    for m in _FIG.finditer(text):
        num = m.group("num").rstrip(",.")
        digits = re.sub(r"[.,]", "", num)
        if len(digits) < 2 and not m.group("cur") and not m.group("unit"):
            continue
        u = (m.group("unit") or "").lower()
        unit = "percent" if u in ("%", "percent", "per cent") else "bps" if u in ("basis points", "bps") else SCALE.get(u, "")
        out.append({"num": num.replace(",", ""), "cur": bool(m.group("cur")), "unit": unit, "raw": m.group(0).strip()})
    return out


def page_units(page: str) -> list[str]:
    """The page as sentences and table rows: a line is a row (html_to_text ends rows with a newline; pdftotext
    -layout keeps rows on one line); within a line, sentences split at . ! ? followed by a capital, but not
    after initials or common abbreviations (U.S., Inc., No.)."""
    units = []
    for line in page.splitlines():
        line = line.strip()
        if not line:
            continue
        start = 0
        for m in re.finditer(r"[.!?][\"'\u201d)]*\s+(?=[A-Z\"\u201c(])", line):
            prev = line[start:m.start() + 1].split()[-1] if line[start:m.start() + 1].split() else ""
            if re.fullmatch(r"(?:[A-Z]\.)+|Inc\.|Co\.|Corp\.|No\.|Mr\.|Ms\.|Mrs\.|Dr\.|St\.|vs\.|Jr\.|Ltd\.", prev):
                continue
            units.append(line[start:m.end()].strip())
            start = m.end()
        units.append(line[start:].strip())
    return [u for u in units if u]


def _num_in(unit_text: str, f: dict) -> bool:
    """The figure's number, with its unit (and $ if it had one), in this sentence or row."""
    for g in figures(unit_text):
        if g["num"] != f["num"]:
            continue
        if f["unit"] and g["unit"] != f["unit"]:
            continue
        if f["cur"] and not g["cur"]:
            continue
        return True
    return False


def _subject_terms(subject: str, context: str) -> tuple[list[str], int]:
    """Content words of the claim's subject (or, with no subject, of the claim) and how many must occur."""
    from .net import _norm
    src = subject or context
    words = list(dict.fromkeys(w for w in re.findall(r"[a-z][a-z&'-]{2,}", _norm(src)) if w not in STOP))
    if subject:
        return words, min(2, len(words))
    return [w for w in words if len(w) >= 5], 2


def _figures_on_page(display_span: str, page: str, context: str = "", subject: str = "") -> str | None:
    """Code check for a figure claim: ONE sentence or table row of the page holds every figure of the claim with
    its unit (and currency), and the claim's subject (the named thing the figure measures: two of its content
    words, or the claim's own content words when no subject is given). A '16.5' in one sentence and
    'Membership Rewards' in the next proves nothing; neither does '$16.5 million' for '$16.5 billion'."""
    from .net import _norm
    figs = figures(display_span)
    if not figs:
        return None
    terms, need = _subject_terms(subject, context or display_span)
    if not terms or need == 0:
        return None
    for u in page_units(page):
        if not all(_num_in(u, f) for f in figs):
            continue
        nu = _norm(u)
        if sum(re.search(rf"\b{re.escape(t)}", nu) is not None for t in terms) >= need:
            return u[:700]  # the sentence or row that proves it, kept as the excerpt
    return None


def _number_text(c: Claim) -> str:
    m = re.search(r"\$?\s*-?\d[\d,]*\.?\d*\s*(?:thousand|million|billion|trillion|%|percent)?", c.display_span, re.I)
    return m.group(0) if m else c.display_span


def _clip(snippet: str, words: str, n: int = 700) -> str:
    hit = find(snippet, words[:120]) if words else None
    return hit or snippet[:n]


def report_md(r: GateReport) -> str:
    L = ["# Fact check", "", f"**Gate status: {r.status}** (lock {'ALLOWED' if r.locked else 'refused'})", ""]
    if r.blockers:
        L += ["## Blockers", *[f"- {b}" for b in r.blockers], ""]
    if r.incomplete:
        L += ["## Not checked (budget)", *[f"- {b}" for b in r.incomplete], ""]
    if r.notes:
        L += ["## Run notes", *[f"- {n}" for n in r.notes], ""]
    L += ["## Status counts", *[f"- {k}: {v}" for k, v in r.counts.items()], "",
          "## Network", "Refused by the network proxy (recorded; no mirrors, caches or archive copies were used):",
          *([f"- {h}: {why[:160]}" for h, why in r.refused_hosts.items()] or ["- none"]), "",
          "Hosts that would settle the open items: " + (", ".join(f"{h} ({', '.join(v)})" for h, v in r.settle_hosts.items()) or "none"),
          "", "## Claims", "| ID | Sent. | Kind | Claim | Status | Evidence | Note | Fix |", "|---|---|---|---|---|---|---|---|"]
    for x in r.claims:
        ev = "; ".join(f"{e.kind}:{e.signal} {host(e.url)}" for e in x.evidence[:4]) or "none"
        note = (x.note + (f" Correct: {x.correct_value}" if x.correct_value else "")).replace("|", "/").replace("\n", " ")
        L.append(f"| {x.claim.id} | {x.claim.sentence} | {x.claim.kind}{' (on screen)' if x.claim.on_screen else ''} | "
                 f"{x.claim.claim.replace('|', '/')[:160]} | {x.status} | {ev} | {note[:300]} | {x.fixed} |")
    if r.lint_after:
        L += ["", "## House lint after fixes", *[f"- {p}" for p in r.lint_after]]
    return "\n".join(L)


def fixes_md(edits: list[dict]) -> str:
    L = ["# Fixes applied by the fact gate", "", "Each edit changes the spoken and display scripts together.", ""]
    for e in edits:
        if "lint_repair" in e:
            L.append(f"- lint repair: {e['lint_repair']}")
            continue
        L += [f"## Sentence {e['sentence']} ({', '.join(e['claims'])}): {'applied' if e['applied'] else 'REJECTED'}",
              e["why"], "", f"- **Now:** {e['spoken_before']}", f"- **Fixed:** {e['spoken_after'] or '(deleted)'}",
              f"- **Display:** {e['display_after'] or '(deleted)'}", ""]
    return "\n".join(L)


def facts_from_markdown(md: str) -> list[dict]:
    """A hand-written facts.md (ep02 style): rows '| F01 | fact | STATUS | source |' with URLs in the source."""
    out = []
    for line in md.splitlines():
        m = re.match(r"\|\s*(F\d+[a-z]?)\s*\|(.+)", line)
        if not m:
            continue
        urls = re.findall(r"https?://[^\s)|;,]+", line)
        st = "PRIMARY" if "PRIMARY" in line else "PRESS" if "PRESS" in line else "SECONDARY"
        out.append({"id": m.group(1), "fact": m.group(2)[:300], "status": st, "source_url": urls[0] if urls else ""})
    return out


def digest(*parts: str) -> str:
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()[:10]
