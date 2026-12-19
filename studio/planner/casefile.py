"""The case file: the story's record as a file drawer that fills up through the film
(renderer/src/kit/stage/CaseFile.tsx).

| when the unit ...                                         | the case file                                          |
|-----------------------------------------------------------|--------------------------------------------------------|
| rests on a fact (a directed script ties each sentence to  | the sources cited so far as tabs (first-cited order),  |
| its facts) whose claim the narration has not run ahead of | this line's source pulled forward as an index card:    |
|                                                           | its name, its standing (court record / press / later   |
|                                                           | summary) and the story's verified fact from it         |

The card carries the fact sheet's own claim (what the fact gate checked against that source), with the reporting
lead-in cut ("The New Yorker reported that ..." -> the source is on the card). It is never a quotation and never a
facsimile of the document. A claim that prints a figure the narration has not said yet is not shown (a spoiler),
and each fact is shown once (keyed like a picture). It classifies as doc_stack: the evidence family, so it rotates
with document pulls under the evidence share caps.
"""
from __future__ import annotations

import re

from .inputs import norm
from .intent import STOP, VAGUE
from .model import Fact, Inputs, Unit

_LEAD = re.compile(r"^(?:\S+\s+){0,6}?(?:reported|reports|said|says|say)\s+(that\s+)?", re.I)
_TRAIL = re.compile(r"\s*(?:,\s*)?according to .*$", re.I)


def _year(text: str) -> str:
    m = re.search(r"\b(1[6-9]\d{2}|20\d{2})\b", text or "")
    return m.group(1) if m else ""


def source_name(f: Fact) -> str:
    """The source as a tab and a card header can show it: no site suffix (':: Justia', '- The New York Times')."""
    raw = f.source_key if f.source_key and not f.source_key.startswith("http") else f.source
    if not raw or raw.startswith("http"):
        return ""
    s = re.sub(r"\s*::\s*.*$", "", raw.replace("\u2010", "-").replace("\u2011", "-")).strip()
    s = re.sub(r"\s+-\s+The New York Times$", "", s)
    s = re.sub(r",?\s*\d{4}-\d{2}-\d{2}$", "", s)
    if re.search(r"\bv\.\s|^In [Rr]e\b", s):   # a case: its name, not the reporter cite
        s = s.split(",")[0]
    if s.isupper():
        s = s.title()
    if len(s) > 48:
        from .moves import _clip
        s = _clip(s, 48)
    return s.strip(" ,;:")


def tab_name(name: str, limit: int = 20) -> str:
    """The source as a drawer tab can carry it: a case by its first party, a book or article by its title before the
    subtitle, at most `limit` characters cut at a word ('The Vanishing Salad Oil: A $100 Million Mystery' ->
    'Vanishing Salad Oil'; 'Seligson v. New York Produce Exchange' -> 'Seligson case'; 'In Re Ira Haupt & Company'
    -> 'In re Haupt')."""
    s = name.strip()
    m = re.match(r"^In [Rr]e\s+(?:Ira\s+)?(.+?)(?:\s*&\s*(?:Co\.?|Company))?$", s)
    if m:
        s = "In re " + m.group(1).split()[0]
    elif " v. " in s:
        s = s.split(" v. ")[0] + " case"
    s = s.split(":")[0].strip()
    s = re.sub(r"^The\s+(?=\S+\s+\S)", "", s)
    s = re.sub(r"\s+summary$", "", s, flags=re.I)
    if len(s) > limit:
        words, out = s.split(), ""
        for w in words:
            if len(f"{out} {w}".strip()) > limit:
                break
            out = f"{out} {w}".strip()
        s = out or s[:limit]
        s = re.sub(r"(?:\s+(?:in|of|on|at|to|for|the|a|an|and|as|by|set))+$", "", s, flags=re.I)
    return s.strip(" ,;:-")


def standing(f: Fact, name: str) -> str:
    st = (f.status or "").upper()
    if st == "PRIMARY":
        return "COURT RECORD" if re.search(r"\bv\.\s|\bIn re\b|Court|F\. Supp", name, re.I) else "PRIMARY SOURCE"
    if st == "PRESS":
        return "PRESS"
    if st == "SECONDARY":
        return "LATER SUMMARY"
    return ""


def claim_text(f: Fact, limit: int = 200) -> str:
    """The fact sheet's claim without its reporting lead-in, as a sentence; '' when it will not fit a card."""
    c = re.sub(r"\s+", " ", f.claim or "").strip()
    m = _LEAD.match(c)
    if m:
        rest = c[m.end():]
        # only a reported sentence comes off whole ("X reported that Haupt's capital ..."; "summaries say American
        # Express offered ..."): "The exchange said the brokerages violated its rule" keeps its speaker
        if m.group(1) or rest[:1].isupper() or rest[:1].isdigit():
            c = rest.replace(" and that ", " and ")
    c = _TRAIL.sub("", c).strip()
    if not c:
        return ""
    c = c[0].upper() + c[1:]
    if len(c) > limit:
        cut = re.split(r"(?<=[.;])\s+", c)[0]
        if len(cut) > limit:
            return ""
        c = cut
    return c if c.endswith((".", "!", "?", "”", '"')) else c + "."


CASE_GAP_S = 60.0    # variety.yaml world_compose_gap_s: two case files closer than this read as one composition twice


def case_file_candidates(inp: Inputs, units: list[Unit], u: Unit) -> list:
    """The case file for this line, when the line is one the film offers it on: the lines that could carry one are
    thinned in story order so that no two offered lines start within CASE_GAP_S of each other (the desk is the
    case file's only world, and the plan lint holds two desk shots in a row to different compositions)."""
    cache = inp.__dict__.setdefault("_case_lines", {})
    key = tuple(v.id for v in units)
    plan = cache.get(key)
    if plan is None:
        # in story order, each line that can carry one and starts CASE_GAP_S after the last offered
        plan, last = set(), -1e9
        for v in units:
            if v.start - last >= CASE_GAP_S and _case_for(inp, units, v):
                plan.add(v.idx)
                last = v.start
        cache[key] = plan
    return _case_for(inp, units, u) if u.idx in plan else []


def _case_for(inp: Inputs, units: list[Unit], u: Unit) -> list:
    from .moves import Cand, spoils_figure
    if not u.facts:
        return []
    by_id = {f.id: f for f in inp.facts}
    # the drawer: the sources the film has cited up to this line, in first-cited order
    order: list[str] = []
    years: dict[str, str] = {}
    for v in units[:u.idx + 1]:
        for fid in v.facts:
            f = by_id.get(fid)
            if f is None:
                continue
            name = source_name(f)
            if name and name not in order:
                order.append(name)
                years[name] = _year(f.source_key or "") or _year(f.source or "")
    said = {norm(w)[:5] for w, _, _ in inp.words[u.i0:u.i1] if norm(w) not in STOP and norm(w) not in VAGUE
            and len(norm(w)) > 3}
    out = []
    for fid in u.facts:
        f = by_id.get(fid)
        if f is None:
            continue
        name = source_name(f)
        claim = claim_text(f)
        if not name or not claim or spoils_figure(inp, u, claim):
            continue
        share = len({norm(w)[:5] for w in re.findall(r"[A-Za-z][\w'-]+", claim)} & said)
        if share < 2:          # one shared word ('Exchange') is a coincidence, not the line resting on the claim
            continue
        k = order.index(name)
        lo = max(0, min(k - 2, len(order) - 5))
        files = order[lo:lo + 5]      # the drawer in first-cited order, a window of five around this source
        props = {"files": [{"source": n, "tab": tab_name(n), **({"year": years[n]} if years.get(n) else {})}
                           for n in files],
                 "active": files.index(name), "claim": claim}
        tag = standing(f, name)
        if tag:
            props["standing"] = tag
        out.append(Cand("", "", "graphic", "case_file", props, f"case:{f.id}", [], 0.30 + 0.04 * min(4, share),
                        f"rests on {f.id} ({name}): the source pulled from the film's file drawer "
                        f"({len(files)} sources so far), the verified fact on its card", texts=[claim]))
    out.sort(key=lambda c: -c.relevance)
    return out[:1]


__all__ = ["case_file_candidates", "claim_text", "source_name", "tab_name"]
