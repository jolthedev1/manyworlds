"""The calendar move: the date or the weekday a line says, drawn as a calendar (renderer/src/kit/stage/CalendarPage.tsx).

| when the unit ...                                            | the calendar                                       |
|--------------------------------------------------------------|----------------------------------------------------|
| says a day of a month ("On November twentieth, nineteen      | month page (the month's real weekday layout), the  |
| sixty-three") that the narration dates (intent.dated_events) | day ringed on its word; the event's fact as label  |
| names a weekday ("counted ... usually on a Friday")          | week strip, that day ringed on its word            |
| says the rhythm of an earlier-named weekday ("once a week",  | week strip, the weekday the film named last (within|
| "one day of the week", "on this day")                        | 150 s) ringed on the rhythm's word                 |

No chapter kicker: the chapter tag is already on screen. A calendar is a fact the viewer can check: the renderer computes the month's layout from the year and month, and
the planner writes only the line's own date or weekday, never an event in another day. It classifies as
timeline_scrub (place_time), so it rotates with the timeline, the map and archive prints.
"""
from __future__ import annotations

import re

from .inputs import norm
from .model import Inputs, Unit

WEEKDAY = re.compile(r"\b(Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day(s)?\b", re.I)
RHYTHM = re.compile(r"\b(once a week|every week|each week|weekly|day of the week|on this day|that day of the week)\b",
                    re.I)
TAGS = {"count": "COUNT", "counted": "COUNT", "counts": "COUNT", "inventory": "INVENTORY", "inventories": "INVENTORY",
        "inspected": "INSPECTION", "inspection": "INSPECTION", "audit": "AUDIT", "audited": "AUDIT",
        "checked": "CHECK", "check": "CHECK", "deadline": "DEADLINE", "payday": "PAYDAY", "settled": "SETTLEMENT"}
RHYTHM_GAP_S = 150.0


def _word_time(inp: Inputs, u: Unit, word: str) -> float | None:
    w0 = norm(word)
    for w, a, _ in inp.words[u.i0:u.i1]:
        if norm(w).startswith(w0):
            return a
    return None


def _sentence_label(text: str, rx: re.Pattern, limit: int = 60) -> str:
    """The sentence naming the day, cut to a whole clause; '' when the line holds only a fragment of it."""
    from .moves import _clip
    for s in re.split(r"(?<=[.!?;])\s+", text.strip()):
        if not rx.search(s):
            continue
        s = s.strip().rstrip(".;!?")
        if not s or not s[0].isupper():
            return ""   # the tail of a sentence the last line began: no label of its own
        lab = _clip(s, limit)
        return lab if len(lab.split()) >= 3 else ""
    return ""


def _tag(text: str) -> str | None:
    for w in re.findall(r"[a-z]+", text.lower()):
        if w in TAGS:
            return TAGS[w]
    return None


def calendar_candidates(inp: Inputs, units: list[Unit], u: Unit) -> list:
    from .intent import parse_date_text
    from .moves import Cand, _clip
    out = []
    text = u.display or u.text
    # a day of a month
    for e in u.intent.dates:
        y, m, d = parse_date_text(e.date)
        if not (y and m and d) or e.t > u.end - 0.8:
            continue
        props = {"mode": "month", "year": y, "month": m, "day": d, "label": _clip(e.label, 60)}
        if not props["label"]:
            del props["label"]    # a date whose clause names nobody: the page alone (intent.PAGE_ONLY)
        out.append(Cand("", "", "graphic", "calendar", props, f"cal:{y}-{m:02d}-{d:02d}", [("land", None, e.t)], 0.66,
                        f"says a date ({e.date}): the month's page, the day ringed on its word",
                        texts=[props["label"]] if props.get("label") else []))
        break
    # a weekday, said or carried
    m = WEEKDAY.search(text)
    day, t, why, rel = None, None, "", 0.0
    if m:
        day = m.group(1)[:3].upper()
        t = _word_time(inp, u, m.group(0)[:5])
        why, rel = f"names a weekday (\"{m.group(0)}\"): the week, that day ringed on its word", 0.6
        rx = WEEKDAY
    else:
        r = RHYTHM.search(text)
        if r:
            for v in reversed(units[:u.idx]):
                if u.t0 - v.t1 > RHYTHM_GAP_S:
                    break
                mm = WEEKDAY.search(v.display or v.text)
                if mm:
                    day = mm.group(1)[:3].upper()
                    t = _word_time(inp, u, r.group(0).split()[-1])
                    why, rel = (f"says the rhythm (\"{r.group(0)}\") of the {mm.group(0)} named {u.t0 - v.t0:.0f}s ago: "
                                "the week, that day ringed"), 0.5
                    rx = RHYTHM
                    break
    if day and t is not None and t <= u.end - 0.6:
        props = {"mode": "week", "weekday": day}
        tag = _tag(text)
        if tag:
            props["tag"] = tag
        label = _sentence_label(text, rx)
        if label:
            props["label"] = label
        # one week strip per weekday per film: a motif the narration repeats ("the Friday count", six times in
        # salad_back) is said again, not drawn again (per chapter it was set three times: plan_lint.repeated_cards)
        out.append(Cand("", "", "graphic", "calendar", props, f"cal:{day}", [("land", None, t)], rel, why,
                        texts=[label] if label else []))
    return out


__all__ = ["calendar_candidates", "WEEKDAY", "RHYTHM"]


YEAR_PAGE_REL = 0.35


def year_page_candidates(inp: Inputs, units: list[Unit], u: Unit) -> list:
    """A line that says a year and dates no event ("The pass was born in 1981", "The case closed in 2012"): the
    year's page, unlabelled, the year written in on its word. Nothing on it the narration does not say. A later line
    saying the same year again ("Now go back to 1981") may bring the same page back once (a reprise, >= two minutes
    on: search._hard). Offered only where a line would otherwise fall to a type card (Cand.stand_in)."""
    from .intent import _spoken_years
    from .moves import Cand
    if u.intent.dates:
        return []
    ys = [y for y in _spoken_years(inp.words[u.i0:u.i1]) if 1600 <= y.value <= 2099 and y.start <= u.end - 0.8]
    if not ys or not re.search(rf"\b{ys[0].value}\b", u.display or ""):
        return []
    y = ys[0]
    if re.search(rf"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+(?:\d{{1,2}},?\s+)?{y.value}\b",
                 u.display or ""):
        return []   # a month's year belongs to the month's page (dated_events / calendar_candidates)
    props = {"mode": "year", "year": y.value}
    why = f"says {y.value}: the year's page, written in on its word"
    return [Cand("", "", "graphic", "calendar", props, f"cal:{y.value}", [("land", None, y.start)], YEAR_PAGE_REL, why,
                 texts=[], stand_in=True),
            Cand("", "", "graphic", "calendar", props, f"cal:{y.value}#again", [("land", None, y.start)],
                 YEAR_PAGE_REL - 0.05, why + " again (the line goes back to it)", texts=[], stand_in=True,
                 reprise=f"cal:{y.value}")]
