"""What the models fill in. Field order matters: models write in schema order, so packaging comes before
the story it sells, and reasons come before verdicts."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


# ---------------------------------------------------------------- angles

class Angle(BaseModel):
    id: str = Field(description="A1, A2, ...")
    title: str = Field(description="the YouTube title, written FIRST; under 60 characters; a promise, not a topic")
    thumbnail: str = Field(description="the thumbnail concept: at most 4 words of text + the one image")
    logline: str = Field(description="one sentence: who wants what, what stands in the way, the surprise")
    central_question: str = Field(description="the question the viewer cannot stop asking")
    surprise: str = Field(description="what the viewer believes going in, and how the video flips it")
    stakes: str = Field(description="who wins or loses what, concretely; and why the viewer should care")
    protagonist: str = Field(description="who we follow (a person or an institution) and what they want")
    takeaway: str = Field(description="what the viewer can now see or notice that they could not before "
                                      "(never financial advice)")
    saturation: str = Field(description="what already exists on YouTube on this premise, and why this is not it")
    visual_engine: str = Field(description="the recurring visual device that carries the video")
    cold_open: str = Field(description="the first two spoken lines")
    shape: str = Field(description="the structure in 4-6 beats, each joined by 'but' or 'therefore'")
    risk: str = Field(description="the honest reason this angle might fail")


class Angles(BaseModel):
    angles: list[Angle]


class AngleScore(BaseModel):
    id: str
    reasons: str = Field(description="one or two blunt sentences")
    surprise: int = Field(ge=1, le=10)
    stakes: int = Field(ge=1, le=10)
    central_question: int = Field(ge=1, le=10, description="how strong and clear the question is")
    visualisability: int = Field(ge=1, le=10)
    takeaway: int = Field(ge=1, le=10, description="what the viewer walks away with")
    packaging: int = Field(ge=1, le=10, description="would the title + thumbnail earn the click")
    supportable: int = Field(ge=1, le=10, description="can the dossier actually deliver it without overclaiming")
    freshness: int = Field(ge=1, le=10, description="1 = a premise already owned by a big channel or a slop "
                                                    "cluster; 10 = nobody has told this")
    people: int = Field(ge=1, le=10, description="a person, rivalry or named actor under pressure carries it")


class AngleScores(BaseModel):
    scores: list[AngleScore]


class PairVerdict(BaseModel):
    reasoning: str = Field(description="compare the two as a viewer deciding what to click and finish")
    winner: Literal["A", "B"]
    margin: Literal["slight", "clear", "decisive"]


# ---------------------------------------------------------------- story bible

class Character(BaseModel):
    name: str
    kind: Literal["person", "institution", "market", "rule", "viewer"]
    want: str
    obstacle_or_argument: str


class Turn(BaseModel):
    id: str = Field(description="T1, T2, ...")
    at: str = Field(description="target time, m:ss")
    reveal: str
    why_it_reframes: str


class Loop(BaseModel):
    id: str = Field(description="L1 is the central question; L2, L3 ... are smaller loops")
    question: str
    opens_at: str = Field(description="m:ss")
    closes_at: str = Field(description="m:ss")


class Motif(BaseModel):
    motif: str
    appearances: list[str] = Field(description="m:ss and what it looks/sounds like each time, changing")


class Act(BaseModel):
    name: str
    span: str = Field(description="m:ss-m:ss")
    purpose: str
    beats: list[str]
    visual_idea: str = Field(description="the act's visual engine for the treatment: what we see and how it evolves")


class SpineState(BaseModel):
    act: str
    state: str = Field(description="what the spine diagram shows in this act: what is added, changed, removed")


class Spine(BaseModel):
    name: str = Field(description="the one evolving diagram of the episode")
    grammar: str = Field(description="how to read it: what nodes, flows, thickness, colours and marks mean")
    tokens: list[str] = Field(description="one token per actor, kept the whole episode (shape, colour, seal)")
    states: list[SpineState] = Field(description="one state per act; built once in act 1, modified after, never redrawn")


class FactUse(BaseModel):
    fact: str = Field(description="the dossier fact, with its confidence label")
    treatment: str = Field(description="how it is made tangible or dramatic on air")


class StoryBible(BaseModel):
    title: str
    thumbnail: str
    runtime_minutes: float = Field(description="the length this story earns")
    runtime_rationale: str = Field(description="why this length: material density, the number of turns, the audience")
    central_question: str
    narrator: str = Field(description="the narrator persona for this episode, in 3-4 sentences: who, how they sound, "
                                      "their opinion on this story, the kind of joke they make")
    characters: list[Character]
    stakes: str = Field(description="for the protagonist, and for the viewer")
    turns: list[Turn] = Field(description="4-7 turns or reveals with target times")
    loops: list[Loop]
    payoff: str = Field(description="the one-line answer to the central question")
    takeaway: str = Field(description="what the viewer can now see or notice (a storyteller's insight, never advice)")
    motifs: list[Motif]
    acts: list[Act]
    spine: Spine
    cold_open: str = Field(description="the plan for the first 30 seconds, beat by beat")
    ending: str = Field(description="the final image and the last line's job")
    facts_to_feature: list[FactUse]
    facts_to_leave_out: list[str] = Field(description="true but off-story details, cut on purpose")


# ---------------------------------------------------------------- writing

class Draft(BaseModel):
    script: str = Field(description="the full marked-up script")
    notes: str = Field(description="what you tried, in two or three sentences")


class Revision(BaseModel):
    changes: list[str] = Field(description="each change and why, briefly")
    script: str = Field(description="the full revised marked-up script")


class HookOption(BaseModel):
    lens: str
    text: str = Field(description="marked-up replacement for everything before [[/hook]], ending with [[/hook]]")


class HookOptions(BaseModel):
    options: list[HookOption]


class ChunkRewrite(BaseModel):
    id: str
    text: str = Field(description="the replacement marked-up text for this chunk")


class ChunkRewrites(BaseModel):
    diagnosis: str
    rewrites: list[ChunkRewrite]


# ---------------------------------------------------------------- the panel

class ChunkRead(BaseModel):
    id: str
    reaction: str = Field(description="your honest inner reaction while hearing it, a few words")
    curiosity: int = Field(ge=1, le=10, description="how much you want to hear what comes next")
    clarity: int = Field(ge=1, le=10, description="how easy to follow by ear")
    boredom: int = Field(ge=1, le=10, description="10 = reaching for the next video")
    p_leave: float = Field(ge=0, le=1, description="probability you click away during this chunk, if still watching")
    click_away: bool
    code: str = Field(description="if you'd leave or nearly leave, the exit reason code; else empty")
    reason: str = Field(description="if you'd leave or nearly leave, why; else what kept you")


class PersonaRead(BaseModel):
    chunks: list[ChunkRead]
    got_out_of_it: str = Field(description="what you would tell a friend you learned, one sentence")
    best_moment: str
    worst_moment: str
    would_recommend: bool


class DimensionScore(BaseModel):
    id: str
    why: str
    score: int = Field(ge=1, le=10)


class RubricScores(BaseModel):
    scores: list[DimensionScore]
    weakest_moment: str


class HookVote(BaseModel):
    reasoning: str
    ranking: list[int] = Field(description="candidate numbers, best first")
    keep_watching: list[float] = Field(description="per candidate in the order shown, 0-1")


# ---------------------------------------------------------------- facts and display

class Claim(BaseModel):
    sentence: int = Field(description="the sentence number")
    claim: str
    status: Literal["supported", "derived", "inference", "unsupported", "contradicted"]
    source: str = Field(description="the dossier section and a short verbatim quote; empty if none")
    note: str = Field(description="why, especially for derived/inference/unsupported/contradicted")
    fix: str = Field(description="for unsupported or contradicted: the corrected sentence, spoken form; else empty")


class FactReport(BaseModel):
    claims: list[Claim]


class DisplayLines(BaseModel):
    lines: list[str] = Field(description="one display sentence per input sentence, same order, same count")


class SentenceFixes(BaseModel):
    fixes: list[ChunkRewrite] = Field(description="id = the sentence number as a string; text = the replacement")


# ---------------------------------------------------------------- A/B

class ABVerdict(BaseModel):
    reasoning: str
    entertaining: Literal["1", "2", "tie"]
    clarity_for_the_ear: Literal["1", "2", "tie"]
    takeaway: Literal["1", "2", "tie"]
    originality: Literal["1", "2", "tie"]
    trust: Literal["1", "2", "tie"]
    retention_1: float = Field(ge=0, le=1, description="share of viewers still watching at the end of script 1")
    retention_2: float = Field(ge=0, le=1)
    overall: Literal["1", "2"]
    confidence: Literal["low", "medium", "high"]
