"""Candidate generation: many packaged angles per topic, each a one-sentence promise, a title, a thumbnail concept
and the reason a stranger would click. One model call; code numbers and cleans what comes back.

Also adapters from the packages the platform already makes (script_engine.angle candidates, the writers' room's
PackagingConcepts), so those can enter the same tournament.
"""

from __future__ import annotations

import re

from .schemas import CandidateSet, PackagedAngle, Thumbnail
from .signals import Context

GEN_SYSTEM = """You develop videos for Line Item, a faceless finance-documentary YouTube channel in the league of
Modern MBA and Wendover, with Matt Levine's dry humour. Every video is carried by a person or institution under
pressure and a document, never by an explanation alone. You write packages before the script: the title and the
thumbnail are the promise, and the video exists to pay it off. Never promise what the research cannot show."""


def gen_prompt(ctx: Context, n: int, angle: str = "") -> str:
    facts = "\n".join(f"F{i + 1}. {f}" for i, f in enumerate(ctx.facts)) or "(no research yet)"
    sample = ctx.told(PackagedAngle(promise="", title="", thumbnail=Thumbnail(image="")))
    told = "\n".join(f"- {t}" for t in sample) or "(nothing known; avoid the obvious explainer)"
    past = "\n".join(f"- {t}" for t in list(ctx.sat().channel_past) + list(ctx.past_titles))
    return f"""TOPIC: {ctx.topic}

RESEARCH WE HAVE (numbered; the only facts a package may promise)
{facts}

WHAT YOUTUBE ALREADY TELLS ABOUT THIS (do not remake these)
{told}

OUR PAST TITLES (do not sound like them)
{past}

{_spread(n, angle)} For each:
- promise: ONE sentence stating what the viewer will find out, as a fact about the story ("A warehouse full of
  water was certified as oil, and..."), not a description of the video ("Explains...", "Walks through...");
  concrete (a person, a number, an object) and true to the research.
- title: under 60 characters; opens a question it does not answer; no "explained", "rise and fall", "top 10",
  "the truth about", no all-caps, no clickbait the research cannot pay.
- thumbnail.image: one familiar object with something wrong or surprising about it, readable at phone size; no
  stock arrows, charts, logos or shocked faces; no real person's likeness.
- thumbnail.text: at most four words that ADD what the title does not say (often the number); may be empty.
- click_reason: why a stranger scrolling past would stop, in one sentence.
- protagonist: who the story follows (by name if the research names them).
- fact_ids: the research facts (F1, F2...) that pay off the promise. Every number in the title or thumbnail must be in
  one of them.
No violence, self-harm, drugs, profanity, guaranteed returns or buy/sell advice. Spread the {n} across different
entry points: the person, the document, the number, the mechanism, the other side of the deal, the aftermath."""


def _spread(n: int, angle: str) -> str:
    if not angle:
        return (f"Write {n} packages. Each is a genuinely different ANGLE (a different person, moment, document or "
                "turn), not the\nsame angle with another title.")
    return (f"THE STORY IS CHOSEN (the angle stage picked it; the research above is for it):\n{angle}\n\nWrite {n} "
            "packages of THIS story. Each is a genuinely different WAY IN (the person, the document, the number, the "
            "object,\nthe moment, the other side), not a different story and not the same package with another title.")


def generate(llm, ctx: Context, *, n: int = 12, model: str | None = None, effort: str = "medium",
             angle: str = "") -> list[PackagedAngle]:
    """`angle`: the story is already chosen (studio run's angle stage): package it n ways instead of proposing n
    stories."""
    out = llm.structured(system=GEN_SYSTEM, prompt=gen_prompt(ctx, n, angle), schema=CandidateSet, agent="ideation.generate",
                         model=model, effort=effort)
    return clean(out.candidates)


def clean(cands: list[PackagedAngle]) -> list[PackagedAngle]:
    """Ids P1..Pn, whitespace trimmed, exact duplicate titles dropped, fact ids normalised to F<n>."""
    seen, out = set(), []
    for c in cands:
        t = re.sub(r"\s+", " ", c.title).strip()
        if not t or t.lower() in seen:
            continue
        seen.add(t.lower())
        fids = []
        for f in c.fact_ids:
            m = re.search(r"(\d+)", str(f))
            if m:
                fids.append(f"F{int(m.group(1))}")
        out.append(c.model_copy(update={"id": f"P{len(out) + 1}", "title": t, "promise": c.promise.strip(),
                                        "fact_ids": fids}))
    return out


def from_angle_candidates(cands) -> list[PackagedAngle]:
    """script_engine.angle.AngleCandidate -> PackagedAngle (its thumbnail field is 'text + the one image')."""
    out = []
    for c in cands:
        out.append(PackagedAngle(id=c.id, promise=(c.angle.split(". ")[0].rstrip(".") + "."), title=c.title,
                                 thumbnail=Thumbnail(image=c.thumbnail, text=""), click_reason=c.central_question,
                                 protagonist=c.protagonist, angle=c.angle))
    return out


def from_concepts(concepts) -> list[PackagedAngle]:
    """The writers' room's PackagingConcepts -> PackagedAngles (same order, ids C1..)."""
    return [PackagedAngle(id=f"C{i + 1}", promise=c.promise, title=c.title,
                          thumbnail=Thumbnail(image=c.thumbnail_concept, text=c.thumbnail_text),
                          click_reason=c.serves_emotional_promise) for i, c in enumerate(concepts)]


def coverage_from_saturation(sat) -> list[str]:
    """script_engine.angle.Saturation (what a web search found already told) -> Context.coverage: each existing
    work's title and framing, plus the default story. This is the novelty criterion's live data when the angle
    stage's saturation search has run; without it, novelty uses the hand-written corpus only."""
    out = [x for w in getattr(sat, "works", []) for x in (w.title, w.story) if x]
    if getattr(sat, "default_story", ""):
        out += [s.strip() for s in sat.default_story.split(" / ") if s.strip()]
    return out
