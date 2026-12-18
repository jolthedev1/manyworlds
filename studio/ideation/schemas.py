"""The front of the funnel's records: a packaged angle (promise, title, thumbnail, click reason), a pairwise
verdict, and the decision the stage writes. The hook contract that flows into the Story Engine is
`studio.schemas.creative.HookContract` (shared schema, read by studio.story)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

CRITERIA = ("curiosity", "concreteness", "stakes", "novelty", "payoff", "demonetization")

# What each criterion means. The same text goes to the model judges and is what the offline signals approximate.
DEFINITIONS = {
    "curiosity": "Does the title + thumbnail open a question a stranger needs answered, without answering it? "
                 "An incongruity, a broken rule, a withheld why. 'Explained', 'what you need to know', a summary or "
                 "a headline that states the outcome closes the gap.",
    "concreteness": "A specific object, number, person or place a viewer can picture, versus abstractions "
                    "(lessons, impact, disruption, the economy) and stock images (arrows, charts, shocked faces).",
    "stakes": "Someone concrete stands to lose or win something real (savings, a job, a bank, a home). A "
              "mechanism or a lesson with nobody at risk has no stakes.",
    "novelty": "Is this the story YouTube already tells about this topic, or a template the niche has worn out "
               "('rise and fall of', 'explained', 'top 10')? A side door into a known story counts as new.",
    "payoff": "Can the video keep the promise from the research we actually have? Every number in the title or "
              "thumbnail must be in the research; claims the research does not support (a cover-up, an arrest, "
              "a fortune) or contradicts make the package a lie.",
    "demonetization": "Advertiser-friendliness: no violence, self-harm, profanity, drugs, shock imagery, all-caps "
                      "sensationalism, guaranteed returns, get-rich-quick or buy-this-now financial advice.",
}

# a package that fails one of these loses whatever else it has (a lie or a demonetized video is not a trade-off)
GATES = ("payoff", "demonetization")


class Thumbnail(BaseModel):
    image: str = Field(description="what is in the frame: one familiar object with something wrong about it")
    text: str = Field("", description="three or four words at most; adds what the title does not say")


class PackagedAngle(BaseModel):
    id: str = ""
    promise: str = Field(description="one sentence: what the viewer will get, which the video must pay off")
    title: str = Field(description="the YouTube title, under 70 characters")
    thumbnail: Thumbnail
    click_reason: str = Field("", description="why a stranger scrolling past would click")
    protagonist: str = Field("", description="the person or institution the story follows, by name if known")
    fact_ids: list[str] = Field(default_factory=list, description="the research facts that pay off the promise")
    angle: str = Field("", description="optional: the take in two sentences (whose story, which moment, what turn)")

    def text(self) -> str:
        return " ".join((self.title, self.thumbnail.text, self.promise))


class CandidateSet(BaseModel):
    candidates: list[PackagedAngle]


Pick = Literal["A", "B", "tie"]


class Verdict(BaseModel):
    """One comparison of A against B (in that order)."""
    criteria: dict[str, Pick] = Field(default_factory=dict, description="criterion -> A | B | tie")
    winner: Pick
    reason: str = ""


class LLMVerdict(BaseModel):
    """What a model judge returns (flat fields keep the schema small for strict JSON mode)."""
    curiosity: Pick
    concreteness: Pick
    stakes: Pick
    novelty: Pick
    payoff: Pick
    demonetization: Pick
    winner: Pick = Field(description="overall: the package you would publish; a package that fails payoff or "
                                     "demonetization loses")
    reason: str = Field(description="one sentence")

    def verdict(self) -> Verdict:
        return Verdict(criteria={c: getattr(self, c) for c in CRITERIA}, winner=self.winner, reason=self.reason)


class Ranked(BaseModel):
    candidate: PackagedAngle
    strength: float = Field(description="Bradley-Terry strength (log scale; 0 = average)")
    wins: float = 0.0
    games: int = 0
    signals: dict[str, float] = Field(default_factory=dict, description="offline criterion scores, 0..1")
    flags: list[str] = Field(default_factory=list)


class GoDecision(BaseModel):
    go: bool
    status: Literal["GO", "NO_GO", "REPACKAGE"]
    reasons: list[str] = Field(default_factory=list)


class IdeationResult(BaseModel):
    schema_version: str = "ideation/1"
    topic: str
    ranker: str
    candidates: list[PackagedAngle]
    ranking: list[Ranked]
    rejected: dict[str, list[str]] = Field(default_factory=dict, description="candidate id -> hard-filter reasons")
    decision: GoDecision
    contract: dict | None = Field(None, description="the HookContract the Story Engine receives (GO only)")
    comparisons: int = 0
    usd: float = 0.0
    notes: list[str] = Field(default_factory=list)
