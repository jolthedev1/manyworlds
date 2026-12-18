"""Stage 2: the single-author script loop (the process that won ep01 v3 and ep02 blind tests; the committee
path in engine.py lost 0-3 twice and now sits behind --committee).

    anchor     the TOPIC's core questions, written before research with anchor terms (coverage.py); facts,
               beats and the final script must each answer every one (code check), or the run stops NEEDS_REPAIR
    research   facts file with source URLs: a research plan, web search with citations, direct reads of
               primary documents where the network allows, official series (FRED, SEC EDGAR) through
               studio.verified_data; compiled with status labels and a do-not-say list   -> facts.md/json
    beats      beat sheet: question ladder, ONE evolving diagram and its states S1..Sn, a state per beat -> beats.md
    draft      one strong author draft, written for the ear                                     -> drafts/d1.txt
    generic    a "competent generic" baseline from the same facts, another model family    -> drafts/generic.txt
    blind A/B  judges of several families, none the author's, each reads BOTH orders with hidden labels;
               hook, ear, value per minute, keep-watching (30 s / 2 min / 5 min), trust, takeaway, overall
    loop       revise from the judges' reasons and re-test until the draft wins by the margin, or the round
               or budget cap is hit                                                         -> ab_runs/, ab.md
    lint       the house lint with automatic repair (date-opener cap moved inside the sentence; LLM sentence
               fixes for banned phrases and patterns; digits spelled)                            -> lint.json
    rubric     the house critic rubric by two judges; when it fails the repair pass is MANDATORY: if it can't be
               afforded, or the repaired script still fails, the stage ends NEEDS_REPAIR (never "done")
    display    final_display.txt (numerals), sentence-aligned with final.txt                -> final*.txt

Every step is checkpointed under <out>/state/script/. Every call is costed under the "script" stage cap.
"""

from __future__ import annotations

import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, create_model

from . import coverage as COV
from . import pairs as P
from . import text as T
from .craft import load_craft
from .errors import BudgetExceeded
from .runtime import (BLOCKED, BUDGET_EXHAUSTED, NEEDS_REPAIR, READY, Checkpoint, Citation, PipelineStop, Roles,
                      StageLedger, cap_tokens, norm_url)
from .schemas import DisplayLines, SentenceFixes

log = logging.getLogger("studio.pipeline.script")

WPM = 155

# ---------------------------------------------------------------- schemas

Status = Literal["PRIMARY", "PRESS", "SECONDARY", "CONFLICT"]


class FredAsk(BaseModel):
    series_id: str = Field(description="a FRED series id, e.g. PRIME, CPIAUCSL")
    periods: list[str] = Field(description="years (YYYY) the script will cite")
    why: str


class EdgarAsk(BaseModel):
    cik: str = Field(description="10-digit SEC CIK if known, else ''")
    ticker: str = Field(description="ticker if CIK unknown, else ''")
    concept: str = Field(description="us-gaap XBRL concept, e.g. Revenues")
    fiscal_years: list[str]
    why: str


class ResearchPlan(BaseModel):
    questions: list[str] = Field(description="4-6 specific research questions; each becomes one web search")
    primary_urls: list[str] = Field(description="URLs of primary documents to read directly (papers, filings, "
                                                "court records, official pages); only URLs you are sure exist")
    fred: list[FredAsk]
    edgar: list[EdgarAsk]


class FoundFact(BaseModel):
    fact: str = Field(description="one checkable fact: who, what, number, date")
    quote: str = Field(description="the exact words from the source that support it")
    source_url: str = Field(description="a URL the search returned")
    source_title: str
    kind: Literal["primary", "press", "secondary"] = Field(
        description="primary = the original document or official data; press = contemporaneous reporting; "
                    "secondary = later write-ups, blogs, aggregators")


class FoundFacts(BaseModel):
    facts: list[FoundFact]


class Fact(BaseModel):
    id: str = Field(description="F01, F02, ...")
    fact: str
    status: Status
    source_url: str
    source: str = Field(description="short name of the source")
    quote: str = Field(description="supporting words from the source (verbatim where available)")
    seen_via: Literal["search-excerpt", "direct-read", "official-data"] = "search-excerpt"
    note: str = ""


class FactBase(BaseModel):
    facts: list[Fact]
    do_not_say: list[str] = Field(description="claims that are unsupported, conflicting or misleading; keep out")
    conflicts: list[str] = Field(description="where sources disagree, and the safe wording")


def _story_facts(fb: "FactBase"):
    """A FactBase as the story engine's FactSheet (for studio.story.shape's measures)."""
    from ..story import facts as SF
    fs = SF.FactSheet(do_not_say=list(fb.do_not_say), conflicts=list(fb.conflicts))
    for f in fb.facts:
        fs.facts[f.id] = SF.Fact(id=f.id, text=f.fact, status=f.status, note=f.note, source=f.source_url, quote=f.quote)
    return fs


class SpineState(BaseModel):
    id: str = Field(description="S1, S2, ...")
    label: str
    shows: str = Field(description="what the diagram shows in this state; each state adds to or changes the last")


class Beat(BaseModel):
    id: str = Field(description="P01, P02, ... one per paragraph")
    at: str = Field(description="target time m:ss at 155 wpm")
    purpose: str
    facts: list[str] = Field(description="fact ids used")
    spine_state: str = Field(description="the diagram state on screen: S1..Sn")
    answers: list[str] = Field(default_factory=list, description="ids of the topic's core questions (Q1..) this "
                                                                 "beat answers, if any")


class BeatSheet(BaseModel):
    title: str
    thumbnail: str
    central_question: str
    question_ladder: list[str] = Field(description="the questions the viewer wants answered, in order, each with "
                                                   "where it is opened and closed")
    midpoint_flip: str
    payoff: str
    takeaway: str
    spine_name: str = Field(description="the ONE evolving diagram: built once, then only modified, never redrawn")
    spine_tokens: list[str] = Field(description="a token per actor")
    states: list[SpineState]
    beats: list[Beat]
    honesty_clauses: list[str] = Field(description="where the evidence is weakest and the script says so aloud")


class Draft(BaseModel):
    script: str = Field(description="the full narration: plain paragraphs separated by blank lines; spoken words "
                                    "only, numbers in words, no digits, symbols, headings or stage directions")
    notes: str = Field(description="what you did and why, in 3-6 sentences")


class Revision(BaseModel):
    changes: list[str] = Field(description="each change and the judge reason it answers")
    kept_on_purpose: list[str] = Field(description="judge complaints you did NOT act on, and why")
    script: str


Pick = Literal["1", "2", "tie"]


class Verdict(BaseModel):
    """The ep02 judge sheet (examples/ep02_aairpass/script_lab/ab.py)."""
    reasoning: str = Field(description="6-10 sentences: what works and what loses you in each, quoting specific lines")
    keep_30s_1: float = Field(ge=0, le=100, description="percent of viewers still listening to script 1 at 30 seconds")
    keep_30s_2: float = Field(ge=0, le=100)
    keep_2min_1: float = Field(ge=0, le=100, description="percent still listening to script 1 at 2 minutes")
    keep_2min_2: float = Field(ge=0, le=100)
    keep_5min_1: float = Field(ge=0, le=100, description="percent still listening to script 1 at 5 minutes")
    keep_5min_2: float = Field(ge=0, le=100)
    hook_30s: Pick = Field(description="which first 30 seconds makes you more likely to keep listening")
    clarity_for_the_ear: Pick = Field(description="which is easier to follow heard once, aloud, with no rewind")
    value_per_minute: Pick = Field(description="value delivered per minute of the viewer's time, normalising for length")
    entertaining: Pick
    takeaway: Pick = Field(description="which leaves the viewer understanding something about how the business works")
    trust: Pick
    watch_to_end: Literal["1", "2"] = Field(description="which one would YOU personally watch to the end")
    overall: Literal["1", "2"]
    confidence: Literal["low", "medium", "high"]
    first_click_away_1: str = Field(description="the first line where you would be most tempted to click away from script 1, and why")
    first_click_away_2: str


CRITERIA = ("hook_30s", "clarity_for_the_ear", "value_per_minute", "entertaining", "takeaway", "trust")


class ABRun(BaseModel):
    tag: str
    new_words: int
    old_words: int
    verdicts: list[dict]
    tally: dict


# ---------------------------------------------------------------- prompts

AUTHOR_SYSTEM = """You are the one author of Line Item, a faceless finance-documentary YouTube channel in the
league of Modern MBA, WSJ's "The Economics Of", Wendover Productions and Patrick Boyle, with the dry financial
humour of Matt Levine. People finish your videos and send them to a friend: each has a person under pressure,
a real question, a turn they didn't see coming, a narrator with a personality, and something they now
understand about how the business works. You write for the EAR: it is heard once, at about 155 words a
minute, with no rewind. You never invent a fact: every number, date, name and quote comes from the facts file
you are given, and you respect its do-not-say list. The narrator is a storyteller reading documents, never an
advisor: no financial, legal or investment advice, no "you should"."""

EAR_RULES = """EAR RULES (what won our blind tests; follow them)
- Length: 1,350-1,550 words (about nine to ten minutes). It must clear eight minutes. Earn it with scenes,
  people and turns, never padding or more mechanism.
- Open on a scene: a date, a person, a place or object, and a clock running. The central question by ~0:45,
  and a second question that puts the viewer's own wallet or life at stake.
- Numbers in words ("about one hundred and fifty dollars", "two thousand ten"). Never more than three
  figures in any ~fifty words. Round the way people speak. Make one number tangible with a before-and-after
  instead of a list of statistics.
- Sentences average nine to fourteen words with real variety: some long, rolling sentences; never more than
  two fragments in a row; at most one question in a row.
- Quotes: only words a fact in the facts file quotes, with its source. Attribute them aloud. If a quote's
  wording came from a search excerpt (seen_via search-excerpt), paraphrase it in the narration and say whose
  words they are ("as the paper puts it"); verbatim quotes go on screen only after the fact check.
- Keep the one named concept (the textbook term for the mechanism) and explain it in one line: judges call it
  friction and then reward it as the takeaway. Removing it lost a blind test 3:5.
- Keep one honesty clause where the evidence is weakest ("the record I've seen doesn't say"): it buys trust.
  Do not hedge everything: the generic baseline hedges everything and judges leave it.
- A midpoint flip around 55%. Something turns at least every forty-five seconds.
- One evolving diagram carries the video: write so each paragraph moves it to its next state, and so the
  narration is followable audio-only.
- At most three sentences that open on a date ("In nineteen eighty-one, ..."); put the date later in the
  sentence instead.
- The takeaway is a description of how the business works, never advice.
- Output plain paragraphs separated by blank lines. No headings, no stage directions, no markup."""

JUDGE_SYSTEM = ("You are a senior YouTube editor who has studied thousands of retention curves on documentary and "
                "business channels (Modern MBA, WSJ The Economics Of, Wendover), and also a demanding viewer who leaves "
                "the moment a video stops earning attention. You compare two narration scripts for a faceless documentary "
                "video on the same material. You HEAR them read aloud by a narrator at about 155 words a minute, once, "
                "with no rewinding; you don't read them. Judge value per minute: do not reward length, and do not reward "
                "a script for being shorter either.")


def _pct(xs: list[float]) -> list[float]:
    """Some judges answer 0-1 despite the 0-100 schema (sometimes for one field only); a retention estimate of
    one percent or less is never meant, so any value <= 1 is read as a share."""
    return [x * 100 if x <= 1 else x for x in xs]


def tally(verdicts: list[dict]) -> dict:
    ok = [v for v in verdicts if "error" not in v]
    n = max(len(ok), 1)
    avg = lambda key: [round(sum(v[key][i] for v in ok) / n) for i in range(3)] if ok else [0, 0, 0]
    t = {"valid": len(ok), "errors": len(verdicts) - len(ok),
         "new": sum(v["overall"] == "new" for v in ok), "old": sum(v["overall"] == "old" for v in ok),
         "watch_new": sum(v["watch_to_end"] == "new" for v in ok),
         "keep_new": avg("keep_new"), "keep_old": avg("keep_old"), "criteria": {}}
    for c in CRITERIA:
        t["criteria"][c] = {k: sum(v["criteria"][c] == k for v in ok) for k in ("new", "old", "tie")}
    return t


def won(t: dict, margin: float, min_valid: int) -> bool:
    return t["valid"] >= min_valid and t["new"] >= margin * t["valid"] and t["new"] > t["old"]


@dataclass
class ScriptConfig:
    margin: float = 0.75  # share of valid blind verdicts the draft must win (6 of 8)
    min_valid: int = 4
    max_rounds: int = 3  # A/B rounds against the generic baseline
    polish_rounds: int = 0  # after a win: revise and keep the revision only if it beats the champion
    rubric_repair: int = 1
    lint_rounds: int = 2
    workers: int = 4  # parallel judges (OpenRouter reserves credit per in-flight call)
    judge_effort: str = "medium"
    author_effort: str = "medium"
    research_questions: int = 4
    seed: int = 11


class ScriptStage:
    def __init__(self, llm, search, roles: Roles, ledger: StageLedger, out: Path, cfg: ScriptConfig | None = None,
                 netlog=None, fetch=None, fred=None):
        from ..factcheck.net import NetLog
        self.llm, self.search, self.roles, self.ledger = llm, search, roles, ledger
        self.out = Path(out)
        self.cfg = cfg or ScriptConfig()
        self.ck = Checkpoint(self.out, "script")
        # the steps that write from the brief (beats, drafts, revisions, blind tests, rubric repair); a send-back's
        # notes key them apart (run(notes=...)), so a rerun with notes writes again instead of replaying the old draft
        self.ckd = self.ck
        self.craft = load_craft()
        self.netlog = netlog or NetLog(self.out / "network.json")
        self._fetch = fetch  # injectable page fetcher (tests)
        self._fred = fred  # injectable FRED reader (tests)
        self.notes: list[str] = []
        self._core = ""  # the topic's core questions as a prompt block, once known

    # ---- plumbing

    facts_override: str = ""  # a hand-made facts file (markdown) used verbatim in prompts instead of facts_md

    def ftext(self, fb: "FactBase") -> str:
        return self.facts_override or facts_md(fb)

    def call(self, *, agent, schema, system, prompt, model, effort="medium", reserve=0.03, max_tokens=16000):
        agent = f"script.{agent}"
        self.ledger.check(agent, reserve)
        cap_tokens(agent, max_tokens)
        return self.llm.structured(system=system, prompt=prompt, schema=schema, agent=agent, model=model,
                                   effort=effort)

    def author(self, agent, schema, prompt, *, effort=None, reserve=0.15, max_tokens=16000):
        return self.call(agent=agent, schema=schema, system=AUTHOR_SYSTEM, prompt=prompt, model=self.roles["author"],
                         effort=effort or self.cfg.author_effort, reserve=reserve, max_tokens=max_tokens)

    # ---- research: the facts file

    def topic_questions(self, topic: str) -> COV.TopicQuestions:
        if not topic.strip():
            return COV.TopicQuestions(questions=[])
        return self.ck.step("00_topic_questions", COV.TopicQuestions, lambda: self.call(
            agent="topic_questions", schema=COV.TopicQuestions, model=self.roles["research"], effort="low",
            reserve=0.02, max_tokens=4000, system=COV.SYSTEM, prompt=COV.prompt(topic)))

    def research(self, brief: str, topic: str = "", tq: COV.TopicQuestions | None = None) -> FactBase:
        tq = tq or COV.TopicQuestions(questions=[])
        core = _core(topic, tq)
        nq = max(self.cfg.research_questions, len(tq.questions))

        def plan():
            return self.call(agent="research.plan", schema=ResearchPlan, model=self.roles["research"], effort="low",
                             reserve=0.03, max_tokens=8000,
                             system="You plan research for a finance documentary. Primary documents and official "
                                    "data first: Federal Reserve papers and series, SEC filings, court records, "
                                    "regulators' reports.",
                             prompt=f"{core}ANGLE BRIEF\n{brief}\n\nPlan the research. Up to {nq} questions (each one "
                                    "web search: specific names, numbers, dates, quotes), at least one per core "
                                    "question of the topic, and at least one about the PEOPLE (who they were by "
                                    "name and role, what they said in their own words: testimony, interviews, "
                                    "quotes; and the moment the truth came out), "
                                    "primary document URLs to read directly, FRED series and SEC XBRL concepts "
                                    "the script may cite (only if they really fit; empty lists are fine).")
        rp = self.ck.step("01_research_plan", ResearchPlan, plan)

        class Gathered(BaseModel):
            found: list[FoundFact]
            citations: list[Citation]
            official: list[Fact]
            direct: list[FoundFact]

        def gather():
            found, cites = [], []
            for i, q in enumerate(rp.questions[: nq]):
                try:
                    self.ledger.check(f"script.research.q{i}", 0.03 + 0.75 * self.ledger.caps.get("script", 1.0))
                except BudgetExceeded:
                    self.notes.append(f"research stopped after {i} searches to keep the drafting budget")
                    break
                ans, cs = self._ask(f"research.q{i}", FoundFacts,
                                    f"{core}ANGLE BRIEF\n{brief}\n\nRESEARCH QUESTION\n{q}\n\nSearch the web. Return every "
                                    "checkable fact you find that bears on the question, each with the exact "
                                    "supporting words, the URL and the source kind. Prefer primary documents and "
                                    "official data; then contemporaneous press. Never invent a URL.")
                cites += cs
                if ans:
                    found += ans.facts
            return Gathered(found=found, citations=cites, official=self._official(rp), direct=self._direct(rp, brief))
        g = self.ck.step("02_research_gather", Gathered, gather)

        def compile_():
            real = {norm_url(c.url) for c in g.citations} | {norm_url(f.source_url) for f in g.direct}
            # with no citations at all (a provider that returns none), "not returned" would drop every finding
            listing = [f.model_dump() | {"url_returned_by_search": (norm_url(f.source_url) in real) if real else "unknown"}
                       for f in g.found]
            fb = self.call(agent="research.compile", schema=FactBase, model=self.roles["research"], effort="low",
                           reserve=0.04, max_tokens=24000,
                           system="You compile a documentary's fact base. You are strict: a fact is only as good as "
                                  "its source.",
                           prompt=f"""{core}ANGLE BRIEF
{brief}

Compile these findings into a numbered fact base (F01, F02...). Merge duplicates (keep the best source URL and
the exact supporting words). Status: PRIMARY = the original document or official data; PRESS =
contemporaneous reporting; SECONDARY = later write-ups (colour only, never load-bearing); CONFLICT = sources
disagree (state the safe wording in conflicts). seen_via: direct-read for DIRECT READS, official-data for
OFFICIAL DATA, else search-excerpt. Drop findings whose URL was not returned by the search
(url_returned_by_search false) unless another source confirms them; keep the others ("unknown" counts as
returned), noting an unconfirmed URL in note. Put claims that are unsupported,
contradicted or misleading on the do-not-say list.

SEARCH FINDINGS
{json.dumps(listing, indent=1)}

DIRECT READS (pages read in full)
{json.dumps([f.model_dump() for f in g.direct], indent=1)}

OFFICIAL DATA (fetched from the series; keep these exactly)
{json.dumps([f.model_dump() for f in g.official], indent=1)}""")
            if not fb.facts and g.found:  # never hand the author an empty facts file: keep the findings as found
                fb.facts = [Fact(id=f"F{i + 1:02d}", fact=f.fact, source_url=f.source_url, source=f.source_title,
                                 quote=f.quote, status={"primary": "PRIMARY", "press": "PRESS"}.get(f.kind, "SECONDARY"),
                                 seen_via="search-excerpt", note="kept as found: the compile step returned no facts")
                            for i, f in enumerate(g.found)]
            # official data is exact: keep those rows as fetched, whatever the compiler did with them
            ids = {f.id for f in fb.facts}
            n = len(fb.facts)
            for f in g.official:
                if not any(f.source_url == x.source_url and f.fact == x.fact for x in fb.facts):
                    n += 1
                    fb.facts.append(f.model_copy(update={"id": f"F{n:02d}" if f"F{n:02d}" not in ids else f"FO{n}"}))
            return fb
        fb = self.ck.step("03_facts", FactBase, compile_)
        fb = self.people_material(fb, brief, topic)
        self.ck.write("facts.md", facts_md(fb))
        (self.out / "facts.json").write_text(fb.model_dump_json(indent=1))
        return fb

    # ---- the protagonist-material minimum (the salad-oil lesson: no person had words, so an institution got the spine)

    PEOPLE_SEARCHES = 2

    def people_material(self, fb: FactBase, brief: str, topic: str) -> FactBase:
        """Named people, their words and their roles are the material a person protagonist is built from. When the
        facts are thin on them (studio.story.shape.material_gaps), report the gap and run up to PEOPLE_SEARCHES
        targeted searches for them; the report (protagonist_material.md) says what was found and what is still
        missing, so a design that falls back to an institution says why."""
        from ..story import shape as SH
        pm = SH.protagonist_material(_story_facts(fb))
        gaps = SH.material_gaps(pm)
        added: list[Fact] = []
        skipped: list[str] = []
        if gaps:
            who = ", ".join(list(pm["people"])[:6]) or "none named yet"
            roles = ", ".join(pm["roles"][:8]) or "none"
            qs = [f"Who were the people at the centre of this story, by name and role (the people who did it, the "
                  f"people who checked it, the people who found out), and what did they say in their own words "
                  f"(testimony, interviews, quotes)? Named so far: {who}. Roles mentioned: {roles}.",
                  "The moment it was discovered: who found out, when, where, and what they saw or said."]

            class Added(BaseModel):
                facts: list[Fact]
                skipped: list[str]

            def run():
                n, out, skip = len(fb.facts), [], []
                for i, q in enumerate(qs[: self.PEOPLE_SEARCHES]):
                    try:
                        ans, _ = self._ask(f"research.people{i}", FoundFacts,
                                           f"TOPIC: {topic}\n\nANGLE BRIEF\n{brief}\n\nRESEARCH QUESTION\n{q}\n\n"
                                           "Search the web. Return every checkable fact about these people (names, "
                                           "roles, what they did, their exact words), each with the exact supporting "
                                           "words, the URL and the source kind. Never invent a URL.")
                    except BudgetExceeded as e:
                        skip.append(f"people search {i}: {e}")
                        continue
                    for f in (ans.facts if ans else []):
                        n += 1
                        out.append(Fact(id=f"F{n:02d}", fact=f.fact, source_url=f.source_url, source=f.source_title,
                                        quote=f.quote, seen_via="search-excerpt",
                                        status={"primary": "PRIMARY", "press": "PRESS"}.get(f.kind, "SECONDARY"),
                                        note="added for the protagonist-material minimum"))
                return Added(facts=out, skipped=skip)
            a = self.ck.step("03c_people", Added, run)
            added, skipped = a.facts, a.skipped
            if added:
                fb = fb.model_copy(update={"facts": [*fb.facts, *added]})
        after = SH.protagonist_material(_story_facts(fb))
        left = SH.material_gaps(after)
        self.notes += [f"protagonist material: {g}" for g in left] + skipped
        L = ["# Protagonist material", "", "The research minimum for a person protagonist: named people, their own "
             "words and their roles (studio.story.shape.protagonist_material).", "",
             f"- named people: {', '.join(f'{k} ({len(v)} facts)' for k, v in after['people'].items()) or 'none'}",
             f"- facts with a person's own words: {', '.join(after['quotes']) or 'none'}",
             f"- roles: {', '.join(after['roles']) or 'none'}", "",
             f"Gaps before the people searches: {'; '.join(gaps) or 'none'}",
             f"Facts added by them: {len(added)}", f"Gaps left: {'; '.join(left) or 'none'}"]
        if left:
            L += ["", "The design must still prefer a person (a role-described one counts: 'the custodian'); if it "
                      "falls back to an institution it must say why (Architecture.person_note)."]
        self.ck.write("protagonist_material.md", "\n".join(L) + "\n")
        return fb

    def _ask(self, agent, schema, prompt, max_results=4):
        agent = f"script.{agent}"
        # a search call reads every result page's text as input (~$0.04-0.10 each), so research is the
        # cheapest place to run out: keep the drafting and blind-test budget (cap share below) untouched
        self.ledger.check(agent, 0.03 + 0.75 * self.ledger.caps.get("script", 1.0))
        return self.search.ask(prompt=prompt, schema=schema, agent=agent, max_results=max_results)

    def _official(self, rp: ResearchPlan) -> list[Fact]:
        from .. import verified_data as vd
        from ..factcheck.net import fetch as net_fetch
        out = []

        def getter(url: str) -> bytes:
            page = (self._fetch or (lambda u: net_fetch(u, self.netlog)))(url)
            if not page.ok:
                raise RuntimeError(page.error or "fetch failed")
            return page.text.encode()

        for a in rp.fred[:4]:
            try:
                pts = (self._fred or (lambda s: vd.fred_series(s, fetch=getter)))(a.series_id)
            except Exception as e:
                self.notes.append(f"FRED {a.series_id}: {str(e)[:160]}")
                continue
            for y in vd.annual(pts):
                if y.period in a.periods:
                    out.append(Fact(id="FO", fact=f"{a.series_id} averaged {y.value:g} in {y.period} ({a.why})",
                                    status="PRIMARY", source_url=f"https://fred.stlouisfed.org/series/{a.series_id}",
                                    source="FRED, Federal Reserve Bank of St. Louis",
                                    quote=f"{a.series_id} {y.period} annual mean {y.value:g}", seen_via="official-data",
                                    note=y.note))
        for a in rp.edgar[:3]:
            try:
                cik = a.cik.strip() or vd.edgar_cik(a.ticker, fetch=getter)[0]
                pts = vd.edgar_annual(cik.zfill(10), a.concept, fetch=getter)
            except Exception as e:
                self.notes.append(f"EDGAR {a.cik or a.ticker} {a.concept}: {str(e)[:160]}")
                continue
            for p in pts:
                if any(y in p.period for y in a.fiscal_years):
                    out.append(Fact(id="FO", fact=f"{p.label}: {p.value:,.0f} {p.unit}, {p.period} ({a.why})",
                                    status="PRIMARY", source_url=p.url, source="SEC EDGAR", quote=p.note,
                                    seen_via="official-data"))
        return out

    def _direct(self, rp: ResearchPlan, brief: str) -> list[FoundFact]:
        from ..factcheck.net import fetch as net_fetch
        out = []
        for i, url in enumerate(rp.primary_urls[:2]):
            page = (self._fetch or (lambda u: net_fetch(u, self.netlog)))(url)
            if not page.ok:
                self.notes.append(f"direct read {url}: {'refused by the network proxy' if page.refused else page.error}")
                continue
            try:
                r = self.call(agent=f"research.read{i}", schema=FoundFacts, model=self.roles["extract"], effort="low",
                              reserve=0.03, max_tokens=8000,
                              system="You extract facts from a primary document, quoting it exactly.",
                              prompt=f"ANGLE BRIEF\n{brief}\n\nDOCUMENT ({url})\n{page.text[:60000]}\n\nList the facts in "
                                     "this document that bear on the angle, each with the exact words (verbatim), "
                                     f"source_url {url}, kind primary.")
                out += [f.model_copy(update={"source_url": url}) for f in r.facts]
            except BudgetExceeded:
                raise
            except Exception as e:
                self.notes.append(f"direct read {url}: extraction failed: {str(e)[:160]}")
        return out

    # ---- beats

    def beats(self, brief: str, fb: FactBase, topic: str = "", tq: COV.TopicQuestions | None = None,
              missing: str = "") -> BeatSheet:
        tq = tq or COV.TopicQuestions(questions=[])
        name = "04_beats" + ("_r2" if missing else "")

        def run():
            return self.author("beats" + ("_r2" if missing else ""), BeatSheet, max_tokens=14000, effort="low",
                               prompt=f"""{_core(topic, tq)}ANGLE BRIEF
{brief}

FACTS FILE
{self.ftext(fb)}

Write the beat sheet for a nine-to-ten minute video: one beat per paragraph (P01...), with target times at
155 words a minute. Plan ONE evolving diagram (the spine) that is built once and then only modified: a token
per actor and 6-9 states (S1..), each adding to or changing the last, and give each beat the state on screen.
Lay out the question ladder (central question by ~0:45, a second question with the viewer's stake, a
midpoint flip around 55%, the payoff), and name where the script will say aloud that the evidence is thin.
The angle is how we tell it; the topic's core questions are what the viewer clicked for: every one of them
is answered by a beat that lists it in `answers` and uses a fact that answers it.{missing}""")
        bs = self.ckd.step(name, BeatSheet, run)
        self.ck.write("beats.md", beats_md(bs))
        return bs

    # ---- draft, generic, A/B, revise

    def draft(self, brief: str, fb: FactBase, bs: BeatSheet) -> str:
        def run():
            return self.author("draft.d1", Draft, max_tokens=10000, prompt=f"""{self.craft.prompt_block()}

{EAR_RULES}

{self._core}ANGLE BRIEF
{brief}

BEAT SHEET
{beats_md(bs)}

FACTS FILE
{self.ftext(fb)}

Write the full narration now, one paragraph per beat. Answer every core question of the topic plainly, each in
one paragraph, with its fact.""")
        d = self.ckd.step("05_draft_d1", Draft, run)
        self.ck.write("drafts/d1.txt", d.script)
        return d.script.strip()

    def generic(self, topic: str, fb: FactBase) -> str:
        def run():
            return self.call(agent="generic", schema=Draft, model=self.roles["generic"], effort="medium",
                             reserve=0.08, max_tokens=8000,
                             system="You are a professional scriptwriter for a business explainer YouTube channel.",
                             prompt=f"Write a narration script (about 1,400 words, 9 minutes) for a faceless "
                                    f"business-documentary YouTube video about: {topic}. Use ONLY facts from the fact "
                                    "base below and respect its do-not-say list. Write it the way a competent, "
                                    "professional explainer channel would: a clear hook, chronological structure, "
                                    "smooth transitions, accurate numbers, a balanced conclusion. Plain narration only, "
                                    "no stage directions, no headings, numbers written as words. Do not invent quotes."
                                    f"\n\n{self.ftext(fb)}")
        g = self.ck.step("06_generic", Draft, run)
        self.ck.write("drafts/generic.txt", g.script)
        return g.script.strip()

    def ab(self, tag: str, new: str, old: str, topic: str) -> ABRun:
        judges = self.roles.judges()
        jobs = [(m, flip) for m in judges for flip in (False, True)]  # flip=True: new is script 1

        def one(job):
            m, flip = job
            one_, two = (new, old) if flip else (old, new)
            w1, w2 = len(one_.split()), len(two.split())
            agent = f"ab.{tag}.{m.split('/')[0]}.{'newfirst' if flip else 'oldfirst'}"
            try:
                v = self.call(agent=agent, schema=Verdict, model=m, effort=self.cfg.judge_effort, reserve=0.04,
                              max_tokens=8000, system=JUDGE_SYSTEM,
                              prompt=f"Topic: {topic}\n\nSCRIPT 1 ({w1} words, about {w1 / WPM:.1f} min)\n{one_}\n\n"
                                     f"SCRIPT 2 ({w2} words, about {w2 / WPM:.1f} min)\n{two}\n\n"
                                     "For each script, estimate the share of viewers still listening at 30 seconds, 2 "
                                     "minutes and 5 minutes. Then judge: which first 30 seconds hooks harder; which is "
                                     "clearer for the ear; which gives more value per minute; which is more "
                                     "entertaining; which leaves a better takeaway about how the business works; which "
                                     "you trust more; which you would personally watch to the end. Then pick the one "
                                     "more viewers would watch to the end, enjoy, and come away from with something "
                                     "worth having.")
            except BudgetExceeded:
                raise
            except Exception as e:  # report, don't hide
                return {"judge": m, "order": "new first" if flip else "old first", "error": str(e)[:300]}
            ni, oi = ("1", "2") if flip else ("2", "1")
            pick = lambda x: "tie" if x == "tie" else ("new" if x == ni else "old")
            d = v.model_dump()
            return {"judge": m, "order": "new first" if flip else "old first", "overall": pick(v.overall),
                    "watch_to_end": pick(v.watch_to_end), "confidence": v.confidence,
                    "criteria": {k: pick(d[k]) for k in CRITERIA},
                    "keep_new": _pct([d[f"keep_{t}_{ni}"] for t in ("30s", "2min", "5min")]),
                    "keep_old": _pct([d[f"keep_{t}_{oi}"] for t in ("30s", "2min", "5min")]),
                    "click_away_new": d[f"first_click_away_{ni}"], "click_away_old": d[f"first_click_away_{oi}"],
                    "reasoning": v.reasoning}

        def run():
            with ThreadPoolExecutor(self.cfg.workers) as ex:
                res = list(ex.map(one, jobs))
            for i, r in enumerate(res):  # one sequential retry for transient failures (402 bursts, timeouts)
                if "error" in r:
                    res[i] = one((r["judge"], r["order"] == "new first"))
            return ABRun(tag=tag, new_words=len(new.split()), old_words=len(old.split()), verdicts=res, tally=tally(res))
        r = self.ckd.step(f"ab_{tag}", ABRun, run)
        (self.out / "ab_runs").mkdir(exist_ok=True)
        (self.out / "ab_runs" / f"{tag}.json").write_text(r.model_dump_json(indent=1))
        return r

    def revise(self, k: int, brief: str, fb: FactBase, bs: BeatSheet, cur: str, run: ABRun) -> str:
        ok = [v for v in run.verdicts if "error" not in v]
        fb_lines = "\n\n".join(f"JUDGE {i + 1} ({v['order']}; picked {v['overall']}): {v['reasoning']}\n"
                               f"First click-away in the draft: {v['click_away_new']}" for i, v in enumerate(ok))

        def go():
            return self.author(f"revise.d{k}", Revision, max_tokens=10000, prompt=f"""{self.craft.prompt_block()}

{EAR_RULES}

ANGLE BRIEF
{brief}

BEAT SHEET
{beats_md(bs)}

FACTS FILE
{self.ftext(fb)}

YOUR CURRENT DRAFT
{cur}

BLIND JUDGES (the draft was compared with a competent generic script on the same facts; "new" = your draft)
Tally: {json.dumps(run.tally)}
{fb_lines}

Revise the draft to win the next blind test. Act on what the judges VALUE (hook, ear, value per minute,
keep-watching, trust, takeaway), not on every complaint: a judge who calls the named concept or an honesty
clause "friction" usually rewards it in takeaway and trust. Fix each first-click-away line you agree with.
Keep what works. Same facts only; same length band.""")
        r = self.ckd.step(f"07_revise_d{k}", Revision, go)
        self.ck.write(f"drafts/d{k}.txt", r.script)
        return r.script.strip()

    # ---- lint with automatic repair

    class LintReport(BaseModel):
        before: list[str]
        after: list[str]
        repairs: list[str]
        rhythm: dict
        spoken: str

    def lint(self, spoken: str, tag: str = "final") -> "ScriptStage.LintReport":
        def run():
            pair = P.ScriptPair.from_text(spoken)
            before = self.craft.lint(P.join(pair.spoken))["problems"]
            repairs = P.repair_date_openers(pair, P.house_cap("date_openers", 3))
            for k in range(self.cfg.lint_rounds):
                sp = P.join(pair.spoken)
                lt = self.craft.lint(sp)
                ss = pair.flat()
                hard = list(lt.get("hard", [])) + [f"digits or symbols in sentence [{i}]" for i, s in enumerate(ss)
                                                   if P.DIGITS.search(s)]
                if not hard:
                    break
                fx = self.call(agent=f"lint.{tag}{k}", schema=SentenceFixes, model=self.roles["author"], effort="low",
                               reserve=0.05, max_tokens=12000, system=AUTHOR_SYSTEM,
                               prompt=f"""The house lint blocks this script:
{chr(10).join('- ' + x for x in hard)}

Rewrite only the sentences that cause these hits (a banned phrase; a pattern beyond its allowed count: keep
the best instance and rewrite the others; digits or symbols: spell them as spoken). Same facts, same voice.
Do not touch other sentences. id = the sentence number; text = the new sentence(s).

{chr(10).join(f'[{i}] {s}' for i, s in enumerate(ss))}""")
                for f in sorted(fx.fixes, key=lambda f: -_int(f.id)):  # back to front: indices stay valid
                    i = _int(f.id)
                    if 0 <= i < len(ss) and f.text.strip() and f.text.strip() != ss[i]:
                        if pair.replace(i, f.text.strip(), f.text.strip()):
                            repairs.append(f"[{i}] {ss[i]} -> {f.text.strip()}")
                repairs += P.repair_date_openers(pair, P.house_cap("date_openers", 3))
            final = P.join(pair.spoken)
            lt = self.craft.lint(final)
            return ScriptStage.LintReport(before=before, after=lt["problems"], repairs=repairs, rhythm=lt.get("rhythm", {}),
                                          spoken=final)
        return self.ck.step(f"08_lint_{tag}_{_h(spoken)}", ScriptStage.LintReport, run)

    # ---- house rubric

    class RubricResult(BaseModel):
        judges: dict
        avg: dict
        exits_per_3_min: float
        total: dict

    def rubric(self, spoken: str, title: str, tag: str) -> "ScriptStage.RubricResult":
        from studio import craft as house
        cr = house.load()
        dims = [d["id"] for d in cr["critic_rubric"]["dimensions"]]
        Scores = create_model("Scores", **{d: (float, Field(ge=1, le=10)) for d in dims},
                              exits_per_3_min=(float, Field(ge=0, description="average click-away moments per 3 "
                                                                              "minutes, per persona")),
                              notes=(str, ...))
        rub = json.dumps({k: cr["critic_rubric"][k] for k in ("instructions", "exit_reason_codes", "dimensions")}, indent=1)
        personas = json.dumps(cr["personas"], indent=1)

        def run():
            def one(m):
                return lambda: self.call(agent=f"rubric.{tag}.{m.split('/')[0]}", schema=Scores, model=m,
                                         effort="low", reserve=0.04, max_tokens=8000,
                                         system="You are a demanding editor for a faceless business documentary channel.",
                                         prompt=f"Rubric:\n{rub}\n\nPersonas:\n{personas}\n\nTitle: {title}\n\nScript "
                                                f"(narrated at ~155 wpm):\n{spoken}\n\nScore every dimension 1-10 "
                                                "honestly; 7 is good, 9 is rare.")
            def safe(m):
                try:
                    return one(m)()
                except BudgetExceeded:
                    raise
                except Exception as e:  # a judge's provider error must not cost the other judges' scores
                    self.notes.append(f"rubric judge {m} failed: {str(e)[:160]}")
                    return None
            with ThreadPoolExecutor(self.cfg.workers) as ex:
                ms = self.roles.judges("rubric")
                res = dict(zip(ms, ex.map(safe, ms)))
            res = {m: r.model_dump() for m, r in res.items() if r is not None}
            if not res:
                raise RuntimeError("every rubric judge failed")
            avg = {d: round(sum(v[d] for v in res.values()) / len(res), 2) for d in dims}
            ex_ = round(sum(v["exits_per_3_min"] for v in res.values()) / len(res), 2)
            return ScriptStage.RubricResult(judges=res, avg=avg, exits_per_3_min=ex_,
                                            total=house.rubric_total(avg, exits_per_3_min=ex_))
        return self.ck.step(f"09_rubric_{tag}_{_h(spoken)}", ScriptStage.RubricResult, run)

    def rubric_fix(self, brief: str, fb: FactBase, spoken: str, rr: "ScriptStage.RubricResult") -> str:
        weak = sorted(rr.avg, key=rr.avg.get)[:3]
        notes = "\n".join(f"- {m}: {v['notes']}" for m, v in rr.judges.items())

        def go():
            return self.author("rubric_fix", Revision, max_tokens=10000, prompt=f"""{EAR_RULES}

ANGLE BRIEF
{brief}

FACTS FILE
{self.ftext(fb)}

SCRIPT
{spoken}

The house rubric failed (total {rr.total}). Weakest dimensions: {', '.join(f'{w} {rr.avg[w]}' for w in weak)}.
Editors' notes:
{notes}

{self._core}Make the smallest set of changes that lifts the weakest dimensions without losing what already works.""")
        return self.ckd.step(f"10_rubric_fix_{_h(spoken)}", Revision, go).script.strip()

    # ---- display twin

    def display(self, spoken: str) -> str:
        flat = [s for p in P.paragraphs(spoken) for s in p]

        def run():
            return self.call(agent="display", schema=DisplayLines, model=self.roles["display"], effort="low",
                             reserve=0.03, max_tokens=8000, system="You prepare on-screen captions for a documentary.",
                             prompt=f"""Rewrite each sentence for reading, not hearing: numbers as numerals with units the
way a newspaper writes them ("$149", "$1.1 billion", "1981", "2.5%"). Change NOTHING else: same words, same
order, same punctuation, one output line per input line ({len(flat)} lines). Keep every punctuation mark
where it is, quotes included: captions are timed sentence by sentence, so sentence breaks must not move.

{chr(10).join(f'[{i}] {s}' for i, s in enumerate(flat))}""")
        try:
            dl = self.ck.step(f"11_display_{_h(spoken)}", DisplayLines, run)
        except BudgetExceeded as e:  # the spoken text is a valid (if digit-free) display text: never lose the script
            self.notes.append(f"display twin not made ({e}); final_display.txt repeats the spoken text")
            dl = DisplayLines(lines=flat)
        out, k = [], 0
        for para in P.paragraphs(spoken):
            row = []
            for s in para:
                d = re.sub(r"^\[\d+\]\s*", "", dl.lines[k].strip()) if k < len(dl.lines) else s
                if not P.aligned(s, d):
                    self.notes.append(f"display sentence {k} fell back to the spoken text")
                    d = s
                row.append(d)
                k += 1
            out.append(row)
        disp = P.join(out)
        P.ScriptPair.from_text(spoken, disp)  # asserts parity
        return disp

    # ---- topic coverage (the anchor against drift)

    def fact_rows(self, fb: FactBase) -> list[tuple[str, str]]:
        if fb.facts:
            return [(f.id, f"{f.fact} {f.quote}") for f in fb.facts]
        rows = [ln for ln in self.facts_override.splitlines() if ln.startswith("|") and not ln.startswith("|--")]
        return [((ln.split("|")[1].strip() or f"L{i}"), ln) for i, ln in enumerate(rows)]

    def cover_facts(self, topic: str, brief: str, tq: COV.TopicQuestions, fb: FactBase, researched: bool) -> FactBase:
        got = COV.check_facts(tq, self.fact_rows(fb))
        miss = COV.uncovered(got)
        if miss and researched:  # one targeted search per uncovered question, then check again

            class Added(BaseModel):
                facts: list[Fact]
                skipped: list[str]

            def run():
                by, added, skipped = {q.id: q for q in tq.questions}, [], []
                n = len(fb.facts)
                for qid in miss:
                    q = by[qid]
                    try:
                        ans, _ = self._ask(f"research.cover.{qid}", FoundFacts, f"TOPIC: {topic}\n\nCORE QUESTION "
                                           f"{qid}: {q.question}\n\nThe research so far missed this question. Search "
                                           "the web for the facts that answer it directly (names, numbers, dates; "
                                           "primary documents and official data first), each with the exact "
                                           "supporting words and the URL. Never invent a URL.")
                    except BudgetExceeded as e:
                        skipped.append(f"{qid}: {e}")
                        continue
                    for f in (ans.facts if ans else []):
                        n += 1
                        added.append(Fact(id=f"F{n:02d}", fact=f.fact, source_url=f.source_url, source=f.source_title,
                                          quote=f.quote, seen_via="search-excerpt",
                                          status={"primary": "PRIMARY", "press": "PRESS"}.get(f.kind, "SECONDARY"),
                                          note=f"added for topic question {qid}"))
                return Added(facts=added, skipped=skipped)
            a = self.ck.step("03b_coverage_repair", Added, run)
            if a.facts:
                fb = fb.model_copy(update={"facts": [*fb.facts, *a.facts]})
                self.ck.write("facts.md", facts_md(fb))
                (self.out / "facts.json").write_text(fb.model_dump_json(indent=1))
            self.notes += [f"coverage repair search skipped: {x}" for x in a.skipped]
            got = COV.check_facts(tq, self.fact_rows(fb))
            miss = COV.uncovered(got)
        self._cov = {"facts": got}
        self.ck.write("coverage.md", COV.report_md(tq, got))
        if miss:
            by = {q.id: q for q in tq.questions}
            raise PipelineStop(NEEDS_REPAIR, [f"topic question {k} ({by[k].question}) is answered by no fact; the "
                                              f"facts lack {' + '.join(by[k].anchors)}" for k in miss], "script")
        return fb

    def cover_beats(self, brief, fb, topic, tq) -> BeatSheet:
        bs = self.beats(brief, fb, topic, tq)
        if not tq.questions:
            return bs
        ftext = dict(self.fact_rows(fb))
        got = COV.check_beats(tq, bs.beats, ftext)
        miss = COV.uncovered(got)
        if miss:
            by = {q.id: q for q in tq.questions}
            why = "\n".join(f"- {k}: {by[k].question} (facts that answer it: {', '.join(self._cov['facts'][k])})"
                             for k in miss)
            bs = self.beats(brief, fb, topic, tq, missing=f"\n\nYOUR LAST BEAT SHEET LEFT THESE CORE QUESTIONS "
                            f"UNANSWERED. Give each a beat that lists it in `answers` and uses one of its facts:\n{why}")
            got = COV.check_beats(tq, bs.beats, ftext)
            miss = COV.uncovered(got)
        self._cov["beats"] = got
        self.ck.write("coverage.md", COV.report_md(tq, self._cov["facts"], got))
        if miss:
            raise PipelineStop(NEEDS_REPAIR, [f"topic question {k} is answered by no beat (after one re-plan)"
                                              for k in miss], "script")
        return bs

    # ---- the loop

    def run(self, topic: str, brief: str, facts: FactBase | None = None, notes: list[str] | None = None) -> dict:
        """Returns the stage result with `status`: READY (fact gate may run), NEEDS_REPAIR, BLOCKED or
        BUDGET_EXHAUSTED, and `status_reasons`. Raises PipelineStop when a gate before drafting fails.

        `notes`: a send-back's editor notes (fact-gate blockers, later checks). They are added to the brief, and
        the steps that write from the brief are checkpointed under a key of the notes (state/script/notes_<h>/):
        research, facts and the generic baseline are reused, the beats, drafts, blind tests and repairs are redone
        with the notes. Without notes the checkpoints are where they always were (a resume repays nothing)."""
        if notes:
            brief = brief.rstrip() + "\n\nEDITOR NOTES (sent back by a later check; fix every one):\n" + \
                "\n".join(f"- {n}" for n in notes)
            self.ckd = Checkpoint(self.out, f"script/notes_{_h(chr(10).join(notes))}")
        else:
            self.ckd = self.ck
        tq = self.topic_questions(topic)
        self._core = _core(topic, tq)
        fb = facts or self.research(brief, topic, tq)
        self._cov = {"facts": {}}
        if tq.questions:
            fb = self.cover_facts(topic, brief, tq, fb, researched=facts is None)
        bs = self.cover_beats(brief, fb, topic, tq)
        cur = self.draft(brief, fb, bs)
        gen = self.generic(topic, fb)
        history: list[dict] = []
        best, best_share, best_k, k = cur, -1.0, 1, 1
        stop, budget_stop = "max rounds", False
        for r in range(1, self.cfg.max_rounds + 1):
            try:
                run = self.ab(f"d{k}_vs_generic", cur, gen, topic)
            except BudgetExceeded as e:
                stop, budget_stop = f"budget: {e}", True
                break
            t = run.tally
            share = t["new"] / max(t["valid"], 1)
            history.append({"round": r, "draft": f"d{k}", "vs": "generic", "tally": t})
            if share > best_share:
                best, best_share, best_k = cur, share, k
            if won(t, self.cfg.margin, self.cfg.min_valid):
                stop = f"d{k} won {t['new']}:{t['old']} of {t['valid']} (margin {self.cfg.margin:.0%})"
                break
            if r == self.cfg.max_rounds:
                break
            try:
                k += 1
                cur = self.revise(k, brief, fb, bs, cur, run)
            except BudgetExceeded as e:
                stop, budget_stop = f"budget: {e}", True
                break
        champion, champ_k = best, best_k
        for p in range(self.cfg.polish_rounds):
            try:
                last = self.ckd.path(f"ab_d{champ_k}_vs_generic")
                prev = ABRun.model_validate_json(last.read_text()) if last.exists() else None
                if prev is None:
                    break
                k += 1
                cand = self.revise(k, brief, fb, bs, champion, prev)
                h2h = self.ab(f"d{k}_vs_d{champ_k}", cand, champion, topic)
            except BudgetExceeded as e:
                self.notes.append(f"polish stopped: {e}")
                break
            history.append({"round": f"polish{p + 1}", "draft": f"d{k}", "vs": f"d{champ_k}", "tally": h2h.tally})
            if won(h2h.tally, self.cfg.margin, self.cfg.min_valid):
                champion, champ_k = cand, k
        won_generic = any(h["vs"] == "generic" and won(h["tally"], self.cfg.margin, self.cfg.min_valid)
                          for h in history)

        status, reasons = READY, []
        if not won_generic:
            if budget_stop or not history:
                status = BUDGET_EXHAUSTED
                reasons.append(f"the blind test did not finish: {stop}")
            else:
                status = NEEDS_REPAIR
                reasons.append(f"the draft never beat the generic baseline by the margin in {len(history)} round(s)")

        lr = self.lint(champion, "final")
        spoken = lr.spoken
        rr = None
        try:
            rr = self.rubric(spoken, bs.title, "final")
        except BudgetExceeded as e:
            status = _worse(status, BUDGET_EXHAUSTED)
            reasons.append(f"house rubric not scored: {str(e)[:160]}")
        except RuntimeError as e:
            status = _worse(status, BLOCKED)
            reasons.append(f"house rubric not scored: {str(e)[:160]}")
        if rr is not None and not rr.total["passed"]:
            # the repair pass is mandatory when the rubric fails
            first = rr.total["total"]
            try:
                fixed = self.rubric_fix(brief, fb, spoken, rr)
                lr2 = self.lint(fixed, "rubric_fix")
                rr2 = self.rubric(lr2.spoken, bs.title, "rubric_fix")
                if rr2.total["total"] > rr.total["total"]:
                    spoken, lr, rr = lr2.spoken, lr2, rr2
                    self.notes.append("rubric repair kept (total improved)")
                else:
                    self.notes.append("rubric repair discarded (total did not improve)")
                if not rr.total["passed"]:
                    status = _worse(status, NEEDS_REPAIR)
                    reasons.append(f"house rubric failed ({first}) and still fails after the repair pass "
                                   f"({rr2.total['total']}); weakest: {_weakest(rr)}")
            except (BudgetExceeded, RuntimeError) as e:
                status = _worse(status, NEEDS_REPAIR)
                reasons.append(f"house rubric failed ({first}; weakest: {_weakest(rr)}) and the mandatory repair "
                               f"pass could not run: {str(e)[:160]}")
        if tq.questions:
            got = COV.check_script(tq, [" ".join(x) for x in P.paragraphs(spoken)])
            self._cov["script"] = got
            self.ck.write("coverage.md", COV.report_md(tq, self._cov["facts"], self._cov.get("beats"), got))
            for q in tq.questions:
                if not got[q.id]:
                    status = _worse(status, NEEDS_REPAIR)
                    reasons.append(f"the script never answers topic question {q.id} ({q.question}): no paragraph "
                                   f"holds {' + '.join(q.anchors)}")
        display = self.display(spoken)
        self.ck.write("script_final.txt", spoken)  # stage 3 reads these and writes final.txt / final_display.txt
        self.ck.write("script_final_display.txt", display)
        res = {"status": status, "status_reasons": reasons, "champion": f"d{champ_k}", "stop": stop,
               "won_vs_generic": won_generic, "history": history,
               "lint": lr.model_dump(exclude={"spoken"}), "rubric": rr.model_dump() if rr else None,
               "coverage": self._cov, "words": len(spoken.split()), "minutes": round(len(spoken.split()) / WPM, 2),
               "notes": self.notes, "spend": self.ledger.summary()}
        (self.out / "script_result.json").write_text(json.dumps(res, indent=1))
        self.ck.write("ab.md", ab_md(history, self.out))
        return res


SEVERITY = {READY: 0, "LOCKED": 0, BLOCKED: 1, NEEDS_REPAIR: 2, BUDGET_EXHAUSTED: 3}


def _worse(a: str, b: str) -> str:
    """The status a run reports when two things are wrong: the one that needs the most to fix it."""
    return a if SEVERITY.get(a, 0) >= SEVERITY.get(b, 0) else b


def _weakest(rr) -> str:
    return ", ".join(f"{k} {rr.avg[k]}" for k in sorted(rr.avg, key=rr.avg.get)[:2])


def _core(topic: str, tq: COV.TopicQuestions) -> str:
    if not tq.questions:
        return f"TOPIC: {topic}\n\n" if topic else ""
    return (f"TOPIC: {topic}\nTHE TOPIC'S CORE QUESTIONS (the viewer clicked for these; the angle must not drop "
            "them)\n" + "\n".join(f"- {q.id}: {q.question}" for q in tq.questions) + "\n\n")


def _h(text: str) -> str:
    """Checkpoint key part: a step on different input text is a different step (a resumed run whose champion
    changed must not reuse the lint, rubric or display of the old one)."""
    import hashlib
    return hashlib.sha256(text.strip().encode()).hexdigest()[:8]


def _int(s: str) -> int:
    try:
        return int(str(s).strip("[] "))
    except ValueError:
        return -1


# ---------------------------------------------------------------- markdown

def facts_md(fb: FactBase) -> str:
    L = ["# Facts file", "", "| ID | Fact | Status | Seen via | Source | Supporting words |", "|---|---|---|---|---|---|"]
    for f in fb.facts:
        q = f.quote.replace("|", "/").replace("\n", " ")[:300]
        L.append(f"| {f.id} | {f.fact.replace('|', '/')} | {f.status} | {f.seen_via} | [{f.source}]({f.source_url}) | {q} |")
    L += ["", "## Conflicts", *[f"- {c}" for c in fb.conflicts], "", "## Do not say", *[f"- {c}" for c in fb.do_not_say]]
    return "\n".join(L)


def beats_md(b: BeatSheet) -> str:
    L = [f"# Beat sheet: {b.title}", "", f"**Thumbnail:** {b.thumbnail}", "", f"**Central question:** {b.central_question}",
         "", "## Question ladder", *[f"- {q}" for q in b.question_ladder], "", f"**Midpoint flip:** {b.midpoint_flip}",
         "", f"**Payoff:** {b.payoff}", "", f"**Takeaway:** {b.takeaway}", "", f"## The spine: {b.spine_name}",
         "Tokens: " + "; ".join(b.spine_tokens), "", "| State | Label | What it shows |", "|---|---|---|",
         *[f"| {s.id} | {s.label} | {s.shows} |" for s in b.states], "", "## Beats", "| Beat | At | State | Facts | Purpose |",
         "|---|---|---|---|---|", *[f"| {x.id} | {x.at} | {x.spine_state} | {', '.join(x.facts)} | {x.purpose} |" for x in b.beats],
         "", "## Said aloud where the evidence is thin", *[f"- {h}" for h in b.honesty_clauses]]
    return "\n".join(L)


def ab_md(history: list[dict], out: Path) -> str:
    L = ["# Blind A/B record", "", "Judges of several model families, none the author's; each reads both orders with "
         "hidden labels ('script 1 / script 2'). Raw verdicts with reasons and click-away lines: `ab_runs/<tag>.json`.",
         "", "| Round | New vs | Overall new:old (valid) | Watch to end | Hook | Ear | Value/min | Entertaining | "
         "Takeaway | Trust | Keep 30s/2m/5m new | Keep baseline |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for h in history:
        t = h["tally"]
        c = lambda k: f"{t['criteria'][k]['new']}-{t['criteria'][k]['old']}" + (
            f" ({t['criteria'][k]['tie']} tie)" if t["criteria"][k]["tie"] else "")
        L.append(f"| {h['round']} | {h['draft']} vs {h['vs']} | **{t['new']}:{t['old']}** ({t['valid']}) | "
                 f"{t['watch_new']}/{t['valid']} | {c('hook_30s')} | {c('clarity_for_the_ear')} | {c('value_per_minute')} | "
                 f"{c('entertaining')} | {c('takeaway')} | {c('trust')} | {' / '.join(map(str, t['keep_new']))} | "
                 f"{' / '.join(map(str, t['keep_old']))} |")
    return "\n".join(L)
