"""A quick fact list for packaging: one web-search call (OpenRouter's web plugin) returning short, sourced facts.

This is the research the payoff criterion checks a promise against at the ideation stage, before the full
research stage runs. The facts are search-derived and NOT quote-verified (the writers' room / Story Engine research
does that later); a package paid from them still has to survive the fact gate.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

SEARCH = [{"type": "web_search_20260318", "name": "web_search", "max_uses": 8}]


class Fact(BaseModel):
    text: str = Field(description="one atomic fact: a number, a date, a person, an event; plain words")
    source_url: str = Field(description="the page the search returned that states it")


class FactList(BaseModel):
    topic: str
    facts: list[Fact]


def tidy(fl: FactList) -> FactList:
    """Drop the markdown citation the web plugin appends to each fact ('([site](url))') and tracking parameters."""
    for f in fl.facts:
        f.text = re.sub(r"\s*\(\[[^\]]*\]\([^)]*\)\)", "", f.text).strip()
        f.source_url = re.sub(r"[?&]utm_[^#&]*", "", f.source_url)
    fl.facts = [f for f in fl.facts if f.text]
    return fl


def research(llm, topic: str, *, model: str, n: int = 14) -> FactList:
    return tidy(llm.structured(
        agent="ideation.research", schema=FactList, model=model, effort="low", tools=SEARCH,
        system=("You are a careful researcher for a finance-documentary channel. Use web search. Report only facts a "
                "page you found states; prefer primary sources, court records, regulators and reputable outlets."),
        prompt=(f"TOPIC: {topic}\n\nReturn {n} atomic facts that a video on this topic could show: the people and "
                "what each stood to lose or win, the exact numbers (amounts, dates, counts), the documents, the "
                "turn of events and the aftermath. One fact per item, under 35 words, with the URL of the page that "
                "states it. No fact you did not find on a page.")))
