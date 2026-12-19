"""Chart titles that say what the chart shows.

A chart used to fall back to its chapter's name ("Opening the Tanks" over a chart of Haupt's capital against its
capital deficiency). The title is now built from the chart's own labels, which come from the narration or the
story's facts: the common owner they share and what each bar is ("Haupt: capital deficiency vs. capital"). It is
descriptive only. It never adds a ratio, a ranking or an adjective ("more than twice", "huge") the labels do not
carry: those would be claims the facts may not support.
"""
from __future__ import annotations

import re

_POSS = re.compile(r"^(.+?)['\u2019]s?\s+(.+)$")


def _owner(label: str) -> tuple[str, str]:
    """("Haupt", "capital deficiency") for "Haupt's capital deficiency"; ("", label) with no possessive."""
    m = _POSS.match(label.strip())
    if not m or len(m.group(1).split()) > 4 or not m.group(1)[:1].isupper() \
            or m.group(1).lower() in ("it", "that", "there", "here", "what", "who", "he", "she", "let"):
        return "", label.strip()
    return m.group(1).strip(), m.group(2).strip()


def _short_owner(a: str, b: str) -> str:
    """The owner two labels share ("Ira Haupt" and "Haupt" -> "Haupt"): the common last word(s)."""
    wa, wb = a.split(), b.split()
    k = 0
    while k < min(len(wa), len(wb)) and wa[-1 - k].lower() == wb[-1 - k].lower():
        k += 1
    return " ".join(wa[len(wa) - k:]) if k else ""


def versus_title(labels: list[str], limit: int = 40) -> str:
    """A neutral title for bars or a two-way comparison, from the bars' own labels: "Haupt: capital deficiency vs.
    capital" when they share an owner, else "A vs. B" (or "A, B and C"). '' when nothing fits `limit`."""
    labels = [x.strip() for x in labels if x and x.strip()]
    if len(labels) < 2:
        return ""
    # an article opening a later label is mid-title: "Warehouse receipts vs. a 1972 settlement", not "vs. A 1972 ...";
    # one opening a name stays ("vs. The New York Times")
    labels = labels[:1] + [re.sub(r"^(A|An|The)(?= (?![A-Z]))", lambda m: m.group(1).lower(), x) for x in labels[1:]]
    parts = [_owner(x) for x in labels]
    owner = parts[0][0]
    for o, _ in parts[1:]:
        owner = _short_owner(owner, o) if owner and o else ""
    if owner:
        rest = [r for _, r in parts]
        body = " vs. ".join(rest) if len(rest) == 2 else ", ".join(rest[:-1]) + " and " + rest[-1]
        t = f"{owner}: {body}"
        if len(t) <= limit:
            return t
    body = " vs. ".join(labels) if len(labels) == 2 else ", ".join(labels[:-1]) + " and " + labels[-1]
    if len(body) <= limit:
        return body[0].upper() + body[1:]
    return ""


def ledger_title(labels: list[str], total: bool, limit: int = 48) -> str:
    """A ledger's title: who is on it, or what it adds up ("The amounts and their total"), never the chapter."""
    t = versus_title(labels, limit)
    if t and not total:
        return t.replace(" vs. ", ", ")
    return "The amounts and their total" if total else "The amounts named so far"


def chart_title(given: str, labels: list[str], limit: int = 40, fallback: str = "") -> str:
    """The chart's title: the model's own (`given`, a headline written for this chart) when there is one, else one
    built from the labels, else `fallback` (a plain description, never the chapter name)."""
    return (given or "").strip()[:limit] or versus_title(labels, limit) or fallback


__all__ = ["chart_title", "ledger_title", "versus_title"]
