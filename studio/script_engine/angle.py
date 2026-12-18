"""Stage 1: angle discovery. Given a topic, find the angle nobody uses.

The ep02 process, as code:
1. saturation   search what already exists (YouTube videos and Shorts, explainers, press) and the story
                every one of them tells (no downloads: search results only)
2. candidates   the author pitches angles that are explicitly the part the existing coverage missed; each
                must be carried by a person (the people rule) and rest on a primary document
3. scores       judges of other families score freshness, people, documents, surprise, stakes, takeaway
4. taken?       the best few are searched again: is anybody already telling THIS angle?
5. decision     the best angle not already taken, with its rationale -> angle.json + angle.md

    python -m studio.script_engine angle --topic "how cash payers fund card rewards" --out DIR
"""

from __future__ import annotations

import json
import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from .engine import BudgetExceeded
from .runtime import Checkpoint, Citation, Roles, StageLedger, cap_tokens, norm_url, slugify

log = logging.getLogger("studio.pipeline.angle")


class ExistingWork(BaseModel):
    title: str
    outlet: str = Field(description="channel or publication")
    kind: Literal["youtube", "short", "article", "podcast", "paper", "other"]
    url: str = Field(description="a URL the search returned; never invented")
    views: str = Field(description="view count or reach if the search shows it, else 'unknown'")
    story: str = Field(description="the story or framing this piece uses, in one sentence")


class Saturation(BaseModel):
    works: list[ExistingWork]
    default_story: str = Field(description="the story nearly everyone tells about this topic")
    saturated: bool = Field(description="true if a big channel or a cluster of videos already owns the premise")
    gaps: list[str] = Field(description="what the existing coverage never shows: people, documents, mechanisms")


class AngleCandidate(BaseModel):
    id: str = Field(description="A1, A2, ...")
    title: str = Field(description="YouTube title, under 60 characters, a promise not a topic")
    thumbnail: str = Field(description="at most 4 words of text + the one image")
    angle: str = Field(description="the angle in 2-3 sentences: the story we tell and the turn")
    not_the_default: str = Field(description="how this differs from the default story and from the named works")
    person: str = Field(description="the named person or actor under pressure who carries it (the people rule)")
    primary_documents: list[str] = Field(description="the primary documents or official data that carry it")
    central_question: str
    midpoint_flip: str = Field(description="what the viewer believes at minute 4 and how it flips")
    takeaway: str = Field(description="what the viewer can now notice; a description, never advice")
    search_query: str = Field(description="a web search that would find anyone already telling this angle")
    risk: str


class AngleSet(BaseModel):
    candidates: list[AngleCandidate]


class AngleScore(BaseModel):
    id: str
    reasons: str = Field(description="two blunt sentences")
    freshness: int = Field(ge=1, le=10, description="1 = the existing coverage already tells it; 10 = nobody does")
    people: int = Field(ge=1, le=10, description="a named person or actor under pressure carries it")
    documents: int = Field(ge=1, le=10, description="primary documents or official data can prove it")
    surprise: int = Field(ge=1, le=10)
    stakes: int = Field(ge=1, le=10, description="including the viewer's own wallet or life")
    takeaway: int = Field(ge=1, le=10)
    packaging: int = Field(ge=1, le=10, description="would the title and thumbnail earn the click")


class AngleScores(BaseModel):
    scores: list[AngleScore]


class TakenCheck(BaseModel):
    already_told: bool = Field(description="true if the search found a video or article that tells THIS angle")
    closest: list[str] = Field(description="titles and URLs of the closest existing pieces")
    note: str


class AngleDecision(BaseModel):
    topic: str
    slug: str
    chosen: AngleCandidate
    rationale: str
    score: float
    ranking: list[dict]
    taken_checks: dict[str, dict]
    saturation: Saturation
    citations: list[Citation] = []


WEIGHTS = {"freshness": 1.6, "people": 1.2, "documents": 1.1, "surprise": 1.1, "stakes": 1.0, "takeaway": 1.0,
           "packaging": 1.0}

AUTHOR_SYSTEM = """You are the head writer of Line Item, a faceless finance-documentary YouTube channel in the
league of Modern MBA, WSJ's "The Economics Of" and Wendover, with Matt Levine's dry humour. Your videos are
carried by a person under pressure and a primary document (a court record, a filing, a Federal Reserve
paper), never by an explanation alone. The narrator is a storyteller reading documents, never an advisor."""


class AngleStage:
    def __init__(self, llm, search, roles: Roles, ledger: StageLedger, out: Path, *, n_candidates: int = 6,
                 check_top: int = 2, workers: int = 4, channel_notes: str = ""):
        self.llm, self.search, self.roles, self.ledger = llm, search, roles, ledger
        self.out = Path(out)
        self.ck = Checkpoint(self.out, "angle")
        self.n, self.check_top, self.workers = n_candidates, check_top, workers
        self.channel_notes = channel_notes

    def call(self, *, agent, schema, system, prompt, model, effort="medium", reserve=0.03, max_tokens=16000):
        agent = f"angle.{agent}"
        self.ledger.check(agent, reserve)
        cap_tokens(agent, max_tokens)
        return self.llm.structured(system=system, prompt=prompt, schema=schema, agent=agent, model=model,
                                   effort=effort)

    def ask(self, *, agent, schema, prompt, max_results=5):
        agent = f"angle.{agent}"
        self.ledger.check(agent, 0.02)
        return self.search.ask(prompt=prompt, schema=schema, agent=agent, max_results=max_results)

    # ---- 1. saturation

    def saturation(self, topic: str) -> tuple[Saturation, list[Citation]]:
        class Found(BaseModel):
            sat: Saturation
            citations: list[Citation]

        def run():
            asks = [
                ("saturation.youtube", f"Search YouTube (videos and Shorts) for videos about: {topic}. Include the "
                 "big business/finance explainer channels and any cluster of similar videos. For each, give title, "
                 "channel, URL, view count if the search shows it, and the story or framing it uses."),
                ("saturation.press", f"Search articles, explainers, papers and podcasts about: {topic}. For each, "
                 "give title, outlet, URL and the story or framing it uses. Note any primary documents (research "
                 "papers, filings, court records, official data) that the coverage relies on or ignores."),
            ]
            works, cites, defaults, gaps, sat = [], [], [], [], False
            for agent, q in asks:
                ans, cs = self.ask(agent=agent, schema=Saturation, prompt=q + "\nThen state the default story "
                                   "nearly everyone tells, whether the premise is saturated, and the gaps.")
                cites += cs
                if ans:
                    works += ans.works
                    defaults.append(ans.default_story)
                    gaps += ans.gaps
                    sat = sat or ans.saturated
            seen, uniq = set(), []
            for w in works:
                if w.url not in seen:
                    seen.add(w.url)
                    uniq.append(w)
            real = {norm_url(c.url) for c in cites}
            for w in uniq:  # a URL the search never returned is the model's guess: say so
                if real and norm_url(w.url) not in real:
                    w.views = w.views + " (URL not among search results)"
            return Found(sat=Saturation(works=uniq, default_story=" / ".join(d for d in defaults if d),
                                        saturated=sat, gaps=gaps), citations=cites)
        f = self.ck.step("01_saturation", Found, run)
        return f.sat, f.citations

    # ---- 2. candidates

    def candidates(self, topic: str, sat: Saturation) -> AngleSet:
        def run():
            return self.call(agent="candidates", schema=AngleSet, model=self.roles["author"], effort="medium",
                             system=AUTHOR_SYSTEM, max_tokens=24000, reserve=0.12, prompt=f"""TOPIC: {topic}

WHAT ALREADY EXISTS (search results; the saturation check)
{sat.model_dump_json(indent=1)}

{self.channel_notes}

Pitch {self.n} genuinely different angles on this topic for a 9-10 minute video. Each must be the part the
existing coverage missed, not a remake of the default story. Rules that won our last two blind tests:
- A named person or institution under pressure carries it, with a want and an obstacle (the people rule).
- A primary document or official data series proves the turn (court record, filing, Federal Reserve
  paper, regulator's data). Name it.
- A central question the viewer can't stop asking, and a midpoint flip.
- The takeaway is a description of how the business works, never advice.
- Name the existing works your angle is NOT, and give a search query that would find anyone already telling it.""")
        return self.ck.step("02_candidates", AngleSet, run)

    # ---- 3. scores

    def scores(self, topic: str, sat: Saturation, cands: AngleSet) -> AngleScores:
        listing = "\n\n".join(c.model_dump_json(indent=1) for c in cands.candidates)
        system = ("You are a ruthless YouTube development executive and a viewer who has seen every explainer on "
                  "this subject. Score every pitch 1-10 on each criterion; 7 is good, 9 is rare. 'freshness' "
                  "punishes anything the existing coverage already tells (listed below).")

        def one(i, m):
            return lambda: self.call(agent=f"score{i}", schema=AngleScores, model=m, effort="low", max_tokens=12000,
                                     system=system, prompt=f"TOPIC: {topic}\n\nEXISTING COVERAGE\n"
                                     f"{sat.model_dump_json(indent=1)}\n\nPITCHES\n{listing}")

        def run():
            with ThreadPoolExecutor(self.workers) as ex:
                res = [f.result() for f in [ex.submit(one(i, m)) for i, m in enumerate(self.roles.judges("angle_judges"))]]
            return AngleScores(scores=[s for r in res for s in r.scores])
        return self.ck.step("03_scores", AngleScores, run)

    @staticmethod
    def rank(scores: AngleScores) -> list[tuple[str, float, list[str]]]:
        acc: dict[str, list[float]] = {}
        why: dict[str, list[str]] = {}
        for s in scores.scores:
            v = sum(getattr(s, k) * w for k, w in WEIGHTS.items()) / sum(WEIGHTS.values())
            acc.setdefault(s.id, []).append(v)
            why.setdefault(s.id, []).append(s.reasons)
        return sorted(((k, round(sum(v) / len(v), 2), why[k]) for k, v in acc.items()), key=lambda x: -x[1])

    # ---- 4. is it taken?

    def taken(self, cands: AngleSet, ranked) -> dict[str, TakenCheck]:
        class Checks(BaseModel):
            checks: dict[str, TakenCheck]

        by = {c.id: c for c in cands.candidates}

        def run():
            out = {}
            for cid, _, _ in ranked[: self.check_top]:
                c = by.get(cid)
                if not c:
                    continue
                try:
                    self.ledger.check(f"angle.taken.{cid}", 0.04)
                except BudgetExceeded:
                    out[cid] = TakenCheck(already_told=False, closest=[], note="unchecked: angle budget spent")
                    continue
                ans, cites = self.ask(agent=f"taken.{cid}", schema=TakenCheck, max_results=4, prompt=(
                    f"Is anyone (YouTube or press) already telling this specific angle?\nANGLE: {c.title}. {c.angle}\n"
                    f"Search for: {c.search_query}\nAnswer already_told=true only if a piece tells this angle, "
                    "not merely the same topic."))
                out[cid] = ans or TakenCheck(already_told=False, closest=[], note="search unavailable: unchecked")
            return Checks(checks=out)
        return self.ck.step("04_taken", Checks, run).checks

    # ---- 5. decision

    def run(self, topic: str) -> AngleDecision:
        f = self.out / "angle.json"
        if f.exists():
            return AngleDecision.model_validate_json(f.read_text())
        sat, cites = self.saturation(topic)
        real = {norm_url(c.url) for c in cites}
        for w in sat.works:  # re-flag on every run, so a fix to URL matching reaches resumed runs too
            w.views = w.views.replace(" (URL not among search results)", "")
            if real and norm_url(w.url) not in real:
                w.views += " (URL not among search results)"
        cands = self.candidates(topic, sat)
        sc = self.scores(topic, sat, cands)
        ranked = self.rank(sc)
        checks = self.taken(cands, ranked)
        by = {c.id: c for c in cands.candidates}
        pick = next((r for r in ranked if r[0] in by and not checks.get(r[0], TakenCheck(
            already_told=False, closest=[], note="")).already_told), None) or ranked[0]
        chosen = by[pick[0]]
        skipped = [r[0] for r in ranked[: ranked.index(pick)] if r[0] in by]
        rationale = (f"Chosen {chosen.id} '{chosen.title}' (weighted score {pick[1]}). "
                     f"Default story in the existing coverage: {sat.default_story} "
                     f"This angle differs: {chosen.not_the_default} Carried by: {chosen.person}. "
                     f"Proven by: {'; '.join(chosen.primary_documents)}. "
                     + (f"Higher-ranked angles skipped because search found them already told: {', '.join(skipped)}. "
                        if skipped else "")
                     + "Judges: " + " | ".join(pick[2]))
        dec = AngleDecision(topic=topic, slug=slugify(topic), chosen=chosen, rationale=rationale, score=pick[1],
                            ranking=[{"id": k, "score": v, "title": by[k].title if k in by else "", "why": w}
                                     for k, v, w in ranked],
                            taken_checks={k: v.model_dump() for k, v in checks.items()}, saturation=sat,
                            citations=cites)
        f.write_text(dec.model_dump_json(indent=1))
        self.ck.write("angle.md", self.md(dec))
        return dec

    @staticmethod
    def md(d: AngleDecision) -> str:
        c = d.chosen
        L = [f"# Angle: {c.title}", "", f"**Topic:** {d.topic}", "", f"**Thumbnail:** {c.thumbnail}", "",
             f"**Angle.** {c.angle}", "", f"**Carried by:** {c.person}", "",
             f"**Primary documents:** " + "; ".join(c.primary_documents), "",
             f"**Central question:** {c.central_question}", "", f"**Midpoint flip:** {c.midpoint_flip}", "",
             f"**Takeaway:** {c.takeaway}", "", f"**Risk:** {c.risk}", "", "## Rationale", d.rationale, "",
             "## Saturation check", f"**Default story:** {d.saturation.default_story}", "",
             f"**Saturated:** {d.saturation.saturated}", "", "| Kind | Title | Outlet | Views | Story |",
             "|---|---|---|---|---|",
             *[f"| {w.kind} | [{w.title}]({w.url}) | {w.outlet} | {w.views} | {w.story} |" for w in d.saturation.works],
             "", "**Gaps:** " + "; ".join(d.saturation.gaps), "", "## Ranking",
             *[f"- {r['id']} ({r['score']}): {r['title']}" for r in d.ranking], "", "## Is it taken?",
             *[f"- {k}: already told = {v['already_told']}. {v['note']} Closest: {'; '.join(v['closest'])}"
               for k, v in d.taken_checks.items()]]
        return "\n".join(L)


def decision_brief(d: AngleDecision) -> str:
    """The angle as the author's brief for stage 2."""
    return json.dumps({"topic": d.topic, **d.chosen.model_dump(), "default_story_to_avoid": d.saturation.default_story,
                       "gaps_in_coverage": d.saturation.gaps}, indent=1)
