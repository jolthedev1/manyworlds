"""Topic anchoring: the script must answer the TOPIC's core questions, not only the angle brief's.

The live acceptance run drifted: asked "how cash payers fund card rewards", it chose an angle about unspent
points, researched the angle, and never found the Boston Fed's per-household transfer. Nothing checked that
the facts, the beats or the script still answered the topic. This module is that check.

- `TopicQuestions`: 3-5 core questions any video on the topic must answer, written from the topic alone
  (before research, so the facts can't shape them). Each carries anchor groups: "cash payer|cash-paying|pays
  cash". A text answers the question only if it contains a term from EVERY group.
- `check_facts`: each question needs at least one fact that matches all its anchor groups.
- `check_beats`: each question needs a beat that claims to answer it (Beat.answers) AND uses a fact that
  matches its anchors; a beat that says "answers Q2" over facts that don't is not coverage.
- `check_script`: each question's anchors must all occur within one paragraph of the script.

All three are code: deterministic, free, and impossible for the author model to talk its way past.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, Field


class TopicQuestion(BaseModel):
    id: str = Field(description="Q1, Q2, ...")
    question: str
    anchors: list[str] = Field(description="2-3 anchor groups. Each group is 'term|synonym|synonym' (one or two "
                                           "words each). A fact that answers the question contains a term from "
                                           "EVERY group. Pick words the answer cannot avoid, e.g. for 'how much "
                                           "does a cash-paying household pay?': ['cash|cash-paying|pay cash', "
                                           "'household|households|family', 'dollar|dollars|$|a year|per year']")


class TopicQuestions(BaseModel):
    questions: list[TopicQuestion]


SYSTEM = ("You are the editor who holds a documentary to its title. Before any research, you write down the "
          "questions a viewer who clicked on this topic expects answered, whatever angle the writer picks.")


def prompt(topic: str) -> str:
    return (f"TOPIC: {topic}\n\nWrite the 3-5 core questions any video on exactly this topic must answer (who, "
            "how much, through what mechanism, so what). Not the angle's questions: the topic's. For each, give "
            "anchor groups as described in the schema.")


def _norm(s: str) -> str:
    s = s.lower().replace("\u2019", "'").replace("-", " ").replace("\u2014", " ").replace("\u2013", " ")
    return re.sub(r"\s+", " ", s)


def term_pattern(term: str) -> str:
    """Each word of the term matches as a word start, inflections allowed: 'low income' finds 'lowest-income'
    and 'lower income', 'price' finds 'prices'. (The v2 live run's first coverage check missed 'lowest-income
    cohort ... highest-income cohort ... retail prices' for 'low-income + high-income + price'.)"""
    n = _norm(term).strip()
    if not n[0].isalnum():
        return re.escape(n)
    return r"\b" + r"\s+".join(re.escape(w) + r"\w*" for w in n.split())


def group_hit(text: str, group: str) -> str | None:
    """The first term of 'a|b|c' found in text, or None."""
    t = _norm(text)
    for term in (x.strip() for x in group.split("|")):
        if term and re.search(term_pattern(term), t):
            return term
    return None


def answers(text: str, q: TopicQuestion) -> bool:
    return bool(q.anchors) and all(group_hit(text, g) for g in q.anchors)


def missing_groups(text: str, q: TopicQuestion) -> list[str]:
    return [g for g in q.anchors if not group_hit(text, g)]


def check_facts(tq: TopicQuestions, facts: list[tuple[str, str]]) -> dict[str, list[str]]:
    """{question id: ids of facts that answer it} for every question; [] = uncovered.
    `facts` is [(id, text)] where text is the fact and its supporting words."""
    return {q.id: [fid for fid, text in facts if answers(text, q)] for q in tq.questions}


def check_beats(tq: TopicQuestions, beats: list, fact_text: dict[str, str]) -> dict[str, list[str]]:
    """{question id: beat ids that answer it}. A beat counts if it lists the question in `answers` and one of
    its facts answers the question (or the beat's own purpose line does, for a beat with no fact ids)."""
    out = {}
    for q in tq.questions:
        hits = []
        for b in beats:
            if q.id not in (getattr(b, "answers", None) or []):
                continue
            texts = [fact_text.get(f, "") for f in b.facts] or [b.purpose]
            if any(answers(t, q) for t in texts):
                hits.append(b.id)
        out[q.id] = hits
    return out


def check_script(tq: TopicQuestions, paragraphs: list[str]) -> dict[str, list[int]]:
    """{question id: indexes of paragraphs where all its anchors occur}."""
    return {q.id: [i for i, p in enumerate(paragraphs) if answers(p, q)] for q in tq.questions}


def uncovered(result: dict[str, list]) -> list[str]:
    return [k for k, v in result.items() if not v]


def report_md(tq: TopicQuestions, facts: dict, beats: dict | None = None, script: dict | None = None) -> str:
    L = ["# Topic coverage", "", "The topic's core questions (written before research) and where each is answered. "
         "Anchor groups must all occur: in one fact, in a fact a beat uses, in one script paragraph.", "",
         "| Q | Question | Anchors | Facts | Beats | Script paragraphs |", "|---|---|---|---|---|---|"]
    for q in tq.questions:
        f = ", ".join(facts.get(q.id, [])) or "**none**"
        b = "n/a" if beats is None else (", ".join(beats.get(q.id, [])) or "**none**")
        s = "n/a" if script is None else (", ".join(map(str, script.get(q.id, []))) or "**none**")
        L.append(f"| {q.id} | {q.question} | {' + '.join(q.anchors)} | {f} | {b} | {s} |")
    return "\n".join(L)
