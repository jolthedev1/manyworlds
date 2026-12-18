"""Artifacts passed between the front-of-pipeline agents (Phase 1, second half).

Scout -> NicheCase / Opportunity, Ideator -> IdeaCard, Packager -> PackagingConcept,
Researcher -> Dossier, Writer -> Outline / ScriptDraft, judges -> PairwiseVerdict,
fact checker -> FactCheckReport.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class NicheScore(BaseModel):
    rpm_estimate_usd: float | None = Field(None, description="estimated creator revenue per 1,000 views")
    demand: float = Field(ge=0, le=1)
    gap: float = Field(ge=0, le=1, description="how underserved by existing channels")
    style_fit: float = Field(ge=0, le=1)
    media_availability: float = Field(ge=0, le=1)
    rights_risk: float = Field(ge=0, le=1, description="1 = highest risk")


class NicheCase(BaseModel):
    niche: str
    angle: str = Field(description="the gap this channel fills and its twist")
    score: NicheScore
    benchmark_channels: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list, description="outlier videos, search data, links")
    risks: list[str] = Field(default_factory=list)


class Opportunity(BaseModel):
    video_url: str
    title: str
    channel: str
    views: int
    channel_subscribers: int | None = None
    outlier_ratio: float | None = Field(None, description="views / channel median views")
    published_at: str | None = None


class IdeaCard(BaseModel):
    id: str
    channel: str
    working_title: str
    premise: str
    format: str = Field(description="deep dive, countdown, what if, timeline, debate ...")
    demand_score: float = Field(ge=0, le=1)
    novelty_score: float = Field(ge=0, le=1)
    fit_score: float = Field(ge=0, le=1)
    evidence: list[str] = Field(default_factory=list)
    # v1.1: story first
    angle: str = Field("", description="the specific take: whose story, which moment, what twist")
    emotional_promise: str = Field("", description="one line: what the viewer will feel or realise by the end")


class HookContract(BaseModel):
    """Packaging first: the chosen title and thumbnail are a promise, and the hook must pay it off within
    `payoff_by_s` seconds of narration. Written by studio.ideation (the front of the funnel); read by the Story
    Engine as a constraint on the hook and the cold open. `studio.ideation.contract.hook_problems` checks a
    narration against it in code."""
    title: str
    thumbnail_text: str = ""
    thumbnail_image: str = Field("", description="the thumbnail's one picture; the open should show or say it")
    promise: str = Field(description="one sentence the video must pay off")
    click_reason: str = Field("", description="why a stranger clicked: the open must satisfy this first")
    promise_terms: list[str] = Field(default_factory=list,
                                     description="1-3 lower-case words from the title/thumbnail the narration must "
                                                 "say by payoff_by_s (the specific ones: a number, a name, the object)")
    payoff_by_s: float = Field(30.0, description="seconds of narration by which the promise is paid")
    payoff_facts: list[str] = Field(default_factory=list, description="research facts (verbatim) that pay it off")
    fact_ids: list[str] = Field(default_factory=list)
    must_not_imply: list[str] = Field(default_factory=list, description="what the package must not be read to promise")
    source: str = Field("ideation", description="what produced it (ideation/<ranker>)")


class PackagingConcept(BaseModel):
    idea_id: str
    title: str
    thumbnail_concept: str = Field(description="one idea, readable at phone size")
    thumbnail_text: str = Field("", max_length=40, description="three words or fewer")
    promise: str = Field(description="what the viewer is promised; the script must pay this off")
    serves_emotional_promise: str = Field("", description="v1.1: how title + thumbnail sell the idea's emotional promise")
    hook_contract: HookContract | None = Field(None, description="the packaging-first contract the hook must pay "
                                                                 "off (studio.ideation); None on older runs")


class Source(BaseModel):
    id: str
    url: str
    title: str
    publisher: str | None = None
    fetched: bool = False
    fetched_at: str | None = None
    reliability: str = Field("unrated", description="primary, reputable_secondary, weak, unrated")


class DataRef(BaseModel):
    """Where a numeric claim can be checked in a primary dataset (studio.verified_data)."""
    source: str = Field(description="fred | edgar | wikidata | worldbank")
    series: str = Field(description="fred: series id (CPIAUCSL); edgar: CIK:Concept (0000320193:Revenues); "
                                    "wikidata: Qid:Pid (Q90:P1082); worldbank: COUNTRY:INDICATOR (FR:SP.POP.TOTL)")
    period: str = Field("", description="YYYY or YYYY-MM-DD the claim refers to; '' = latest")


class VerifiedValue(BaseModel):
    value: float
    unit: str = ""
    period: str = ""
    source: str
    url: str
    retrieved_at: str = ""
    verdict: str = Field(description="supported | rounded_ok")


class Claim(BaseModel):
    id: str
    text: str
    source_ids: list[str] = Field(min_length=1)
    supporting_quote: str | None = Field(None, description="passage from a fetched source that supports the claim")
    contested: bool = False
    sensitive: bool = Field(False, description="politics or a real, living person")
    data_ref: DataRef | None = Field(None, description="v1.6: primary dataset that can confirm this number")
    verified: VerifiedValue | None = Field(None, description="v1.6: value confirmed against data_ref by code")


class Actor(BaseModel):
    name: str
    role: str = Field(description="who they are in this story")
    want: str = Field("", description="what they were trying to do")
    claim_ids: list[str] = Field(default_factory=list)
    real_person: bool = Field(True, description="real, living people get extra scrutiny and are never generated")


class StoryEvent(BaseModel):
    date: str
    what: str
    claim_ids: list[str] = Field(default_factory=list)


class Narrative(BaseModel):
    """v1.1: the story the facts tell, so the writer has scenes, not a fact list."""

    actors: list[Actor] = Field(default_factory=list)
    crisis_moment: str = Field(description="the scene to open on: a specific moment, place and person")
    stakes: str = Field(description="what could be lost, and for whom")
    mystery: str = Field("", description="the question the viewer can't stop asking")
    twist: str = Field(description="the reveal that reframes everything")
    timeline: list[StoryEvent] = Field(default_factory=list)
    claim_ids: list[str] = Field(default_factory=list, description="claims the narrative rests on")


class EvidenceKind(str, Enum):
    headline = "headline"
    filing = "filing"
    earnings_call = "earnings_call"
    report = "report"
    chart_data = "chart_data"
    photo_lead = "photo_lead"
    footage_lead = "footage_lead"
    map = "map"


class EvidenceItem(BaseModel):
    """v1.1: something the viewer can SEE that proves a claim (on-screen evidence)."""

    id: str
    kind: EvidenceKind
    claim_id: str
    source_url: str
    text: str = Field("", description="exact headline / filing passage / quote, verbatim from the source")
    description: str = Field("", description="for photo/footage leads: what it shows, where to license it")
    publication: str | None = None
    date: str | None = None
    license_note: str = Field("", description="who owns it; Wikimedia/other licenses are leads to verify")


class Dossier(BaseModel):
    idea_id: str
    summary: str
    claims: list[Claim]
    sources: list[Source]
    narrative: Narrative | None = None
    visual_evidence: list[EvidenceItem] = Field(default_factory=list)

    def evidence_problems(self) -> list[str]:
        """Evidence must point at a known claim; verbatim text must come from a fetched source."""
        ids = {c.id for c in self.claims}
        out = [f"evidence {e.id}: unknown claim {e.claim_id}" for e in self.visual_evidence if e.claim_id not in ids]
        if self.narrative:
            refs = set(self.narrative.claim_ids) | {i for a in self.narrative.actors for i in a.claim_ids} \
                | {i for t in self.narrative.timeline for i in t.claim_ids}
            out += [f"narrative: unknown claim {i}" for i in sorted(refs - ids)]
        return out

    def unsupported(self) -> list[Claim]:
        fetched = {s.id for s in self.sources if s.fetched}
        return [
            c for c in self.claims
            if not c.supporting_quote or not any(sid in fetched for sid in c.source_ids)
        ]


class ArcStage(str, Enum):
    """v1.1: the story arc every outline follows, in this order."""

    cold_open = "cold_open"    # in the middle of the action
    stakes = "stakes"
    mystery = "mystery"
    reveal = "reveal"
    escalation = "escalation"
    payoff = "payoff"
    exit = "exit"              # short; point to the next video


ARC_ORDER = list(ArcStage)


class OpenLoop(BaseModel):
    id: str
    question: str
    opens_in: str = Field(description="section id")
    closes_in: str = Field(description="section id")


class OutlineSection(BaseModel):
    id: str
    purpose: str = Field(description="hook, open loop, escalation, payoff ...")
    beats: list[str]
    claim_ids: list[str] = Field(default_factory=list)
    stage: ArcStage | None = Field(None, description="v1.1 arc stage")
    scene: str = Field("", description="v1.1: the specific scene, person and moment this section shows")


class Outline(BaseModel):
    idea_id: str
    hook: str
    sections: list[OutlineSection]
    open_loops: list[str] = Field(default_factory=list)
    payoff: str
    loops: list[OpenLoop] = Field(default_factory=list, description="v1.1: structured open loops")

    def arc_problems(self) -> list[str]:
        """Deterministic structure checks (v1.1). Empty = sound."""
        out = []
        stages = [s.stage for s in self.sections if s.stage]
        if not stages:
            return ["no arc stages on sections"]
        missing = [st.value for st in ARC_ORDER if st not in stages]
        if missing:
            out.append(f"arc is missing: {', '.join(missing)}")
        order = [ARC_ORDER.index(st) for st in stages]
        if order != sorted(order):
            out.append("arc stages out of order (cold open, stakes, mystery, reveal, escalation, payoff, exit)")
        if stages[0] != ArcStage.cold_open:
            out.append("must open cold, in the middle of the action")
        pos = {s.id: i for i, s in enumerate(self.sections)}
        for lp in self.loops:
            if lp.opens_in not in pos or lp.closes_in not in pos:
                out.append(f"loop {lp.id}: unknown section")
            elif pos[lp.closes_in] <= pos[lp.opens_in]:
                out.append(f"loop {lp.id} closes before it opens")
        valid = [lp for lp in self.loops if lp.opens_in in pos and lp.closes_in in pos]
        opened = sorted(valid, key=lambda lp: pos[lp.opens_in])
        closed = sorted(valid, key=lambda lp: pos[lp.closes_in])
        if [lp.id for lp in opened] != [lp.id for lp in closed]:
            out.append("open loops must close in the order they were opened")
        return out


class ScriptLine(BaseModel):
    text: str
    claim_ids: list[str] = Field(default_factory=list)
    visual_cue: str = Field("", description="v1.1: 'SHOW: ...' what the viewer sees on these words")
    evidence_ids: list[str] = Field(default_factory=list, description="v1.1: visual evidence shown")


class ScriptSection(BaseModel):
    id: str
    title: str
    lines: list[ScriptLine]
    stage: ArcStage | None = None
    delivery: str = Field("", description="v1.1: how the narrator plays this section")


class ScriptDraft(BaseModel):
    idea_id: str
    draft_id: str
    title: str
    sections: list[ScriptSection]

    def text(self) -> str:
        return "\n".join(ln.text for s in self.sections for ln in s.lines)

    def word_count(self) -> int:
        return len(self.text().split())


class Preference(str, Enum):
    a = "a"
    b = "b"
    tie = "tie"


class PairwiseVerdict(BaseModel):
    """Side-by-side judgment; judges compare, they don't give absolute scores."""

    judge: str
    criterion: str
    candidate_a: str
    candidate_b: str
    preferred: Preference
    confidence: float = Field(ge=0, le=1)
    reasons: list[str] = Field(default_factory=list)


class ClaimVerdict(BaseModel):
    claim_id: str | None
    script_text: str
    verdict: str = Field(description="supported, unsupported, contradicted, needs_source")
    note: str = ""


class FactCheckReport(BaseModel):
    draft_id: str
    passed: bool
    verdicts: list[ClaimVerdict]
