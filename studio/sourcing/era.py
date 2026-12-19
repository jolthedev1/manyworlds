"""Era evidence for a picture: when was it taken, and does anything say it cannot be of the story's time?

The sourcing gate (real_library.reject_reason) and the placed-asset QC check (editorial/era_qc.py) read the same
evidence, from metadata only (the archives' own words; no model, no network):

- a capture year: the provider's date field, the title, the description's "taken in 1962" / "circa 1962", and the
  Commons categories that date what a picture shows ("1963 in New York City", "Photographs taken on 1936-10-27",
  "May 1974 in New Jersey"). A date that is only an upload's or a scan's timestamp is not a capture date; a date
  RANGE wider than `MAX_RANGE` years ("1917 - 1964", a NARA series' span) dates the series, not the picture; a year
  in front of a vehicle make ("1965 Ford Mustang") is the car's model year, not the photograph's.
- modern markers that override any year: a digital photograph (LoC's genre heading for born-digital pictures), a
  colourised print, a replica, a re-enactment. A 1963 story never shows a 2016 digital photo, a colourised 1963
  street, or a replica ticker in a museum, whatever year the caption gives the subject.

`window(need)` is asymmetric: a picture a few years OLDER than the story can still be honest period texture (a 1949
trading pit under a 1963 story, shown with its real year), while one from after the story risks things that did
not exist yet (screens on the trading floor, the Twin Towers on the skyline). Measured on the salad-oil truth set
(tests/fixtures/era_truth_salad.json).
"""
from __future__ import annotations

import re

from .models import SourceCandidate

YEAR = re.compile(r"(?<!\d)(18[4-9]\d|19\d\d|20[0-3]\d)(?!\d)")
DMY = re.compile(r"(?<!\d)\d{1,2}[.\-/]\d{1,2}[.\-/](\d{2}|\d{4})(?!\d)")
MONTHY = re.compile(r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s?(\d{2})\b", re.I)
# "1917 – 1964", "between circa 1930 and circa 1945", "1920-01-01/1920-12-31", "1960s-1970s"
RANGE = re.compile(r"(?<!\d)(1[89]\d\d|20[0-3]\d)(?:s)?(?:-\d\d(?:-\d\d)?)?\s*(?:[–—/]|-(?!\d\d(?:\D|$))|\bto\b|\band\b(?:\s+circa)?)"
                   r"\s*(?:circa\s+|ca\.\s*|c\.\s*)?(1[89]\d\d|20[0-3]\d)(?!\d)", re.I)
MAX_RANGE = 15  # a date span wider than this dates a series or a collection, not one picture
SCAN_DATE = re.compile(r"upload|digiti[sz]|scann", re.I)
# a year right before a make is a model year: "1965 Ford Mustang" was photographed at a 2018 car show
MODEL_YEAR = re.compile(r"(?<!\d)(?:19|20)\d\d\s+(?:Ford|Chevrolet|Chevy|Buick|Cadillac|Pontiac|Oldsmobile|Plymouth|"
                        r"Dodge|Chrysler|Lincoln|Mercury|Studebaker|Rambler|AMC|Packard|Hudson|Nash|DeSoto|Edsel|"
                        r"Volkswagen|VW|Mercedes|Jaguar|Porsche|Ferrari|Austin|Morris|Triumph|MG|Fiat|Renault|"
                        r"Citro[eë]n|Peugeot|Volvo|Saab|Toyota|Datsun|Honda|Harley|Indian|Jeep|International|GMC|"
                        r"Mack|Kenworth|Peterbilt|Boeing|Douglas|Lockheed|Cessna|Piper)\b")
# Commons categories that date what a picture shows. Not "Built in 1910" or "Buildings completed in 1910" (the
# building, not the photo), nor a series' "compiled 1972 - 1977".
CAT_YEAR = re.compile(r"(?:^|:)(1[89]\d\d|20[0-3]\d)(s?) (?:in|photographs)\b|\bin the (1[89]\d0|20[0-3]0)s\b", re.I)
CAT_DATE = re.compile(r"(?:^|taken on |:)(1[89]\d\d|20[0-3]\d)-\d\d(?:-\d\d)?$"            # "Photographs taken on 1936-10-27"
                      r"|^(?:January|February|March|April|May|June|July|August|September|October|November|December)"
                      r" (1[89]\d\d|20[0-3]\d) (?:in|photographs)\b"                       # "May 1974 in New Jersey"
                      r"|\bin (1[89]\d\d|20[0-3]\d)$", re.I)                             # "People of the US in 1949"
CAT_SKIP = re.compile(r"\b(built|completed|established|founded|opened|births|deaths|disestablished|compiled|"
                      r"ships? built|launched|introduced|manufactured|works by|published)\b", re.I)
# the description's own dating words: "taken in 1962", "photographed circa 1960", "ca. 1958"
DESC_YEAR = re.compile(r"\b(?:taken|photographed|photo(?:graph)? (?:made|from)|circa|ca\.|c\.)\s+(?:in\s+|on\s+|about\s+)?"
                       r"(?:(?:\d{1,2}\s+)?[A-Z][a-z]+\.?\s+(?:\d{1,2},?\s+)?)?(1[89]\d\d|20[0-3]\d)(?!\d)", re.I)
# What says the picture cannot be of a past era, whatever year its caption gives the subject.
MODERN = (
    ("digital photograph", re.compile(r"\b(digital photographs?|born[- ]digital)\b", re.I)),
    ("colorized", re.compile(r"\b(colori[sz](?:ed|ation)|colouri[sz](?:ed|ation)|hand[- ]colou?red digitally)\b", re.I)),
    ("replica", re.compile(r"\b(replicas?|re-?enact(?:ed|ments?|ors?)|living history|recreation of|re-creation)\b",
                           re.I)),
)
DIGITAL_FROM = 1990  # no digital photograph shows a story set before this


def _range(text: str) -> tuple[int, int] | None:
    m = RANGE.search(text or "")
    if not m:
        return None
    a, b = int(m.group(1)), int(m.group(2))
    return (a, b) if a <= b else None


def _year_in(text: str, *, model_years: bool = False) -> int | None:
    t = text or ""
    if not model_years:
        t = MODEL_YEAR.sub(" ", t)
    m = YEAR.search(t)
    if m:
        return int(m.group(1))
    m = DMY.search(t) or MONTHY.search(t)
    if m:
        y = int(m.group(1))
        return y if y > 1900 else (1900 + y if y > 30 else 2000 + y)
    return None


def date_year(c: SourceCandidate) -> int | None:
    """The provider date field's year; a range's midpoint when the range is narrow; None for a wide range (a series'
    span), for no date, and for nothing parseable."""
    d = c.date or ""
    r = _range(d)
    if r:
        return round((r[0] + r[1]) / 2) if r[1] - r[0] <= MAX_RANGE else None
    return _year_in(d, model_years=True)


def text_year(c: SourceCandidate) -> int | None:
    """A year from the title or the file name (Aero Icarus style '24.01.1998', '3-31-09', 'Nov92'), model years aside."""
    for text in (c.title, c.provider_id):
        r = _range(text)
        if r and r[1] - r[0] > MAX_RANGE:
            continue
        y = _year_in(text)
        if y is not None:
            return y
    return None


def description_year(c: SourceCandidate) -> int | None:
    m = DESC_YEAR.search(c.description or "")
    return int(m.group(1)) if m else None


def category_year(c: SourceCandidate) -> int | None:
    """The year (a decade's middle for "1960s") that a candidate's Commons categories say it shows, if they agree on
    one decade; else None."""
    years = []
    for t in c.tags:
        if CAT_SKIP.search(t):
            continue
        m = CAT_YEAR.search(t)
        if m and m.group(1):
            years.append(int(m.group(1)) + (5 if m.group(2) else 0))  # "1960s in ...": the decade's middle
            continue
        if m:
            years.append(int(m.group(3)) + 5)
            continue
        m = CAT_DATE.search(t.strip())
        if m:
            years.append(int(next(g for g in m.groups() if g)))
    if not years or max(years) - min(years) > 9:
        return None
    return round(sum(years) / len(years))


def upload_only(c: SourceCandidate) -> bool:
    """The date field is an upload's or a scan's timestamp, not when the picture was taken."""
    return bool((c.extra or {}).get("date_is_upload")) or bool(SCAN_DATE.search(c.date or ""))


def capture_year(c: SourceCandidate) -> int | None:
    """Best capture year. The date field first (a wide range does not count), else the title, else the description's
    dating words, else a dated category. A dated category also beats a date field that is only an upload's, a
    scan's or a camera's Exif date (on a copy of an old print), and the title or the description beat an upload's
    or a scan's, when they are earlier: a 1963 print scanned in 2014 shows 1963."""
    d = date_year(c)
    copy_date = upload_only(c) or "exif" in (c.date or "").lower()
    cy = category_year(c)
    if cy is not None and (d is None or (cy < d and copy_date)):
        if d is None:
            t = text_year(c)
            return t if t is not None else cy
        return cy
    if d is not None and upload_only(c):  # not a camera's Exif date: "Plaque for 1929" shot in 2014 is 2014
        for y in (text_year(c), description_year(c)):
            if y is not None and y < d:
                return y
    if d is not None:
        return d
    t = text_year(c)
    if t is not None:
        return t
    return description_year(c)


def modern_marker(c: SourceCandidate) -> str | None:
    """'digital photograph', 'colorized' or 'replica' when the picture's own metadata says so, else None."""
    head = " ".join([c.title, c.provider_id, " ".join(c.tags)])
    for name, rx in MODERN:
        if rx.search(head) or (name != "digital photograph" and rx.search(c.description or "")):
            return name
    return None


def window(era: tuple[int, int], slack: int, back: int | None = None) -> tuple[int, int]:
    """Years a picture may come from: `back` years before the era (default `slack`), `slack` after."""
    return era[0] - (slack if back is None else max(back, slack)), era[1] + slack


def era_reason(c: SourceCandidate, era: tuple[int, int] | None, slack: int, back: int | None = None,
               year: int | None = None) -> str | None:
    """Why `c` cannot serve a story set in `era`, or None. `year` defaults to capture_year(c)."""
    if not era:
        return None
    mark = modern_marker(c)
    if mark == "digital photograph" and era[1] < DIGITAL_FROM:
        return f"wrong era (digital photograph vs {era[0]}-{era[1]})"
    if mark in ("colorized", "replica"):
        return f"wrong era ({mark})"
    y = capture_year(c) if year is None else year
    lo, hi = window(era, slack, back)
    if y is not None and not lo <= y <= hi:
        return f"wrong era ({y} vs {era[0]}-{era[1]})"
    return None
