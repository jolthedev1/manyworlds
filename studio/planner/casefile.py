"""The case file: the story's record as a file drawer that fills up through the film
(renderer/src/kit/stage/CaseFile.tsx).

| when the unit ...                                         | the case file                                          |
|-----------------------------------------------------------|--------------------------------------------------------|
| rests on a fact (a directed script ties each sentence to  | the sources cited so far as tabs (first-cited order),  |
| its facts) whose claim the narration has not run ahead of | this line's source pulled forward as an index card:    |
|                                                           | its name, its standing (court record / press) and the  |
|                                                           | story's verified fact from it                          |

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


# what may stand on screen as a record: primary documents and the press under a real title. A tertiary source (an
# encyclopedia, a web summary) or a part of something with no title of its own ("Chapter 4: In the Courtroom" from a
# firm's history site) is never shown as a source of record; a line resting only on one gets no case file.
RECORD_STATUS = {"PRIMARY", "PRESS"}
_TERTIARY = re.compile(r"wikipedia|wikiwand|britannica|investopedia|encyclopedia|fandom\.com|\.wiki\b|\bwiki\b|"
                       r"\bsummary\b|\bsummaries\b|\boverview\b", re.I)
_PART = re.compile(r"^(?:chapter|part|section|episode|appendix)\s+[\w.]+\b", re.I)
# a publication known by its site: (card name, tab name)
PUBLISHERS = {
    "nytimes.com": ("The New York Times", "NY Times"), "newyorker.com": ("The New Yorker", "New Yorker"),
    "wsj.com": ("The Wall Street Journal", "WSJ"), "washingtonpost.com": ("The Washington Post", "Wash. Post"),
    "latimes.com": ("Los Angeles Times", "LA Times"), "time.com": ("Time", "Time"), "ft.com": ("Financial Times", "FT"),
    "bloomberg.com": ("Bloomberg", "Bloomberg"), "reuters.com": ("Reuters", "Reuters"), "apnews.com": ("AP", "AP"),
    "theatlantic.com": ("The Atlantic", "Atlantic"), "economist.com": ("The Economist", "Economist"),
}
_MON3 = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _publisher(url: str) -> tuple[str, str] | None:
    m = re.match(r"^https?://(?:www\.)?([^/]+)", url or "")
    if not m:
        return None
    host = m.group(1).lower()
    return next((v for k, v in PUBLISHERS.items() if host == k or host.endswith("." + k)), None)


def _url_date(f: Fact) -> tuple[int, int, int] | None:
    m = re.search(r"/(1[6-9]\d{2}|20\d{2})/(\d{2})/(\d{2})/", f.source or "") or \
        re.search(r"\b(1[6-9]\d{2}|20\d{2})-(\d{2})-(\d{2})\b", f.source_key or "")
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def record_source(f: Fact) -> tuple[str, str, str] | None:
    """(card name, tab name, tab date) of a fact's source when it may stand on screen as a record, else None.
    A newspaper or magazine by its name and date ('The New York Times, Jan 6, 1964' / 'NY Times' / 'Jan 1964'), a
    court case by its caption and year ('Seligson v. New York Produce Exchange' / 'Seligson case' / '1974'), a book
    or report by its title."""
    if (f.status or "").upper() not in RECORD_STATUS:
        return None
    if _TERTIARY.search(f.source or "") or _TERTIARY.search(f.source_key or ""):
        return None
    pub = _publisher(f.source)
    if pub:
        d = _url_date(f)
        if d:
            y, mo, day = d
            return f"{pub[0]}, {_MON3[mo - 1]} {day}, {y}", pub[1], f"{_MON3[mo - 1]} {y}"
        y = _year(f.source_key) or _year(f.source)
        return (f"{pub[0]}, {y}" if y else pub[0]), pub[1], y
    name = source_name(f)
    if not name or _PART.match(name) or _TERTIARY.search(name) or len(name.split()) < 2:
        return None
    y = _year(f.source_key or "") or _year(f.source or "")
    return (f"{name}, {y}" if y and y not in name else name), tab_name(name), y


def standing(f: Fact, name: str) -> str:
    st = (f.status or "").upper()
    if st == "PRIMARY":
        return "COURT RECORD" if re.search(r"\bv\.\s|\bIn re\b|Court|F\. Supp", name, re.I) else "PRIMARY SOURCE"
    if st == "PRESS":
        return "PRESS"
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


WORDS_PER_S = 3.0     # what a viewer reads of a card while the narration runs on
CLAIM_MAX_WORDS = 22


def claim_budget(dur_s: float) -> int:
    """The most claim words a card may carry for a beat this long (about 3 a second, never over 22)."""
    return min(CLAIM_MAX_WORDS, int(WORDS_PER_S * max(0.0, dur_s)))


_AUX = re.compile(r"\b(?:[Ww]as|[Ww]ere|[Ii]s|[Aa]re|[Hh]ad|[Hh]as|[Hh]ave|did|does|took|used|found|held|bought|sold|"
                  r"lent|made|gave|said|says|became|went|ran|paid|owed|kept|left|met|[a-z]+ed)\b")
_VERB_HEAD = re.compile(r"^\s*(?:was|were|is|are|had|has|have|did|does|became|went|\w+ed)\b", re.I)


def fit_claim(claim: str, stems: set[str], dur_s: float) -> str:
    """The claim as the card can show it in `dur_s`: whole when it fits the reading budget (claim_budget), else
    its longest opening clause that fits (cut at a comma, semicolon, colon or dash; never inside a date, never
    between a subject and its verb, and only a clause with a verb of its own that shares a word with the line),
    else '' (no case file on this line). Never the middle of the claim: the subject stays on the card."""
    cap = claim_budget(dur_s)
    if len(claim.split()) <= cap:
        return claim
    best = ""
    for m in re.finditer(r"\s*(?:[;:\u2014]|,(?!\d{3}\b))\s*", claim):   # not the comma of "8,043"
        head, rest = claim[:m.start()].strip(), claim[m.end():]
        if re.match(r"\d{4}\b", rest) or _VERB_HEAD.match(rest) or \
                re.search(r"^[^.;]*?,\s*(?:was|were|is|are|had|has)\b", rest):
            continue                     # "November 20, | 1963"; "Anthony DeAngelis, ... New Jersey, | was indicted"
        n = len(head.split())
        if not 5 <= n <= cap or not _AUX.search(head):
            continue
        if not ({norm(w)[:5] for w in re.findall(r"[A-Za-z][\w'-]+", head)} & stems):
            continue
        best = head
    if not best:
        return ""
    if best.count('"') % 2 or best.count("\u201c") != best.count("\u201d"):
        best = best.replace('"', "").replace("\u201c", "").replace("\u201d", "")
    return best.rstrip(" ,;:") + "."


def claim_kicker(f: Fact, name: str) -> str:
    """The small label before the claim: it is what the source says, in our words, not a quotation of it."""
    st = (f.status or "").upper()
    return "REPORTED" if st == "PRESS" else "THE RECORD SHOWS" if st == "PRIMARY" else ""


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
    # the drawer: the record sources the film has cited up to this line, in first-cited order
    order: list[str] = []
    tabs: dict[str, tuple[str, str]] = {}
    for v in units[:u.idx + 1]:
        for fid in v.facts:
            f = by_id.get(fid)
            rec = record_source(f) if f is not None else None
            if rec and rec[0] not in order:
                order.append(rec[0])
                tabs[rec[0]] = (rec[1], rec[2])
    said = {norm(w)[:5] for w, _, _ in inp.words[u.i0:u.i1] if norm(w) not in STOP and norm(w) not in VAGUE
            and len(norm(w)) > 3}
    out = []
    for fid in u.facts:
        f = by_id.get(fid)
        if f is None:
            continue
        rec = record_source(f)
        claim = claim_text(f)
        if not rec or not claim or spoils_figure(inp, u, claim):
            continue
        name = rec[0]
        share = len({norm(w)[:5] for w in re.findall(r"[A-Za-z][\w'-]+", claim)} & said)
        if share < 2:          # one shared word ('Exchange') is a coincidence, not the line resting on the claim
            continue
        claim = fit_claim(claim, said, u.end - u.start)
        if not claim:
            continue           # too long to read in this beat, and no clause of it the line says
        k = order.index(name)
        lo = max(0, min(k - 2, len(order) - 5))
        files = order[lo:lo + 5]      # the drawer in first-cited order, a window of five around this source
        props = {"files": [{"source": n, "tab": tabs[n][0], **({"year": tabs[n][1]} if tabs[n][1] else {})}
                           for n in files],
                 "active": files.index(name), "claim": claim}
        tag = standing(f, name)
        if tag:
            props["standing"] = tag
        kick = claim_kicker(f, name)
        if kick:
            props["kicker"] = kick
        out.append(Cand("", "", "graphic", "case_file", props, f"case:{f.id}", [], 0.30 + 0.04 * min(4, share),
                        f"rests on {f.id} ({name}): the source pulled from the film's file drawer "
                        f"({len(files)} sources so far), the verified fact on its card", texts=[claim]))
    out.sort(key=lambda c: -c.relevance)
    return out[:1]


__all__ = ["case_file_candidates", "claim_budget", "claim_kicker", "claim_text", "fit_claim", "record_source", "source_name", "tab_name"]
