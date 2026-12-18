"""The spoken script and its display twin, edited together.

`final.txt` is what the narrator says (numbers in words, no digits or symbols). `final_display.txt` is the same
sentences for the screen (numerals). Captions are timed sentence by sentence, so the two must always have the
same paragraphs and the same sentence count, and each display sentence must say the same words as its spoken
twin. Every automatic edit (lint repair, fact fixes) goes through `ScriptPair` so the twins cannot drift.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass

from . import text as T

DIGITS = re.compile(r"[\d$%£€¢]")
_PREP = r"(?:in|by|on|back in)"
_MONTHS = ("january|february|march|april|may|june|july|august|september|october|november|december|early|late|"
           "the spring of|the summer of|the fall of|the winter of")
# the house date_openers pattern (studio/craft/house_craft.yaml), anchored to a sentence start
DATE_OPENER = re.compile(rf"(?i)^{_PREP}\s+(?:(?:{_MONTHS})\s+)?(?:\d{{4}}|'\d\d|nineteen|twenty|two thousand)")


def paragraphs(text: str) -> list[list[str]]:
    return [T.sentences(p) for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]


def join(paras: list[list[str]]) -> str:
    return "\n\n".join(" ".join(s for s in p if s.strip()) for p in paras if any(s.strip() for s in p))


def _key(s: str) -> list[str]:
    return [w for w in (re.sub(r"[^a-z]", "", x.lower()) for x in s.split()) if w]


def aligned(spoken: str, display: str, min_ratio: float = 0.5) -> bool:
    """Same sentence count and the same words apart from how numbers are written."""
    return (len(T.sentences(spoken)) == len(T.sentences(display))
            and difflib.SequenceMatcher(None, _key(spoken), _key(display)).ratio() >= min_ratio)


@dataclass
class ScriptPair:
    spoken: list[list[str]]
    display: list[list[str]]

    @classmethod
    def from_text(cls, spoken: str, display: str | None = None) -> "ScriptPair":
        sp = paragraphs(spoken)
        dp = paragraphs(display) if display is not None else [list(p) for p in sp]
        pair = cls(sp, dp)
        pair.assert_parity()
        return pair

    def flat(self, which: str = "spoken") -> list[str]:
        return [s for p in (self.spoken if which == "spoken" else self.display) for s in p]

    def locate(self, i: int) -> tuple[int, int]:
        k = i
        for pi, p in enumerate(self.spoken):
            if k < len(p):
                return pi, k
            k -= len(p)
        raise IndexError(i)

    def assert_parity(self) -> None:
        if [len(p) for p in self.spoken] != [len(p) for p in self.display]:
            raise ValueError(f"spoken/display paragraphs or sentence counts differ: "
                             f"{[len(p) for p in self.spoken]} vs {[len(p) for p in self.display]}")

    def replace(self, i: int, spoken: str, display: str) -> bool:
        """Swap sentence i in both twins. The replacement may hold several sentences, or be empty (delete), as
        long as both sides split the same way. Returns False (and changes nothing) if they would drift."""
        spoken, display = spoken.strip(), display.strip()
        if bool(spoken) != bool(display) or (spoken and not aligned(spoken, display)):
            return False
        if spoken and DIGITS.search(spoken):
            return False
        pi, si = self.locate(i)
        self.spoken[pi][si:si + 1] = T.sentences(spoken) if spoken else []
        self.display[pi][si:si + 1] = T.sentences(display) if display else []
        self.spoken = [p for p in self.spoken if p] or [[]]
        self.display = [p for p in self.display if p] or [[]]
        self.assert_parity()
        return True

    def texts(self) -> tuple[str, str]:
        return join(self.spoken), join(self.display)


# ---------------------------------------------------------------- lint repair: the date-opener cap

def move_date_inside(sentence: str) -> str | None:
    """'In July two thousand eight, airline security handed Vroom a letter.' ->
    'Airline security handed Vroom a letter in July two thousand eight.' (the ep02 fix). None when the
    sentence is not a simple '<date phrase>, <clause>.' shape."""
    if not DATE_OPENER.match(sentence):
        return None
    parts = [x.strip() for x in sentence.split(",")]
    if len(parts) < 2:
        return None
    k = 1
    # "On the thirteenth of December, two thousand eight, a man..." : the year after a comma is still the date
    if len(parts) > 2 and re.match(r"(?i)^(?:\d{4}|nineteen|twenty|two thousand)\b", parts[1]) and len(parts[1].split()) <= 4:
        k = 2
    date = ", ".join(parts[:k])
    rest = ", ".join(parts[k:])
    if len(date.split()) > 8 or len(rest.split()) < 3:
        return None
    m = re.match(r"^(.*?)([.!?]['\"\u201d]?)$", rest)
    body, end = (m.group(1), m.group(2)) if m else (rest, ".")
    if body.endswith('"') or body.endswith("\u201d"):  # ends on a quotation: moving the date would break it
        return None
    date = date[0].lower() + date[1:]
    return body[0].upper() + body[1:] + " " + date + end


def repair_date_openers(pair: ScriptPair, cap: int) -> list[str]:
    """Keep the first `cap` date openers (the cold-open scene date is usually one) and move the date inside
    every later one, in the spoken and display twins together."""
    done = []
    sp = pair.flat("spoken")
    hits = [i for i, s in enumerate(sp) if DATE_OPENER.match(s)]
    for i in hits[cap:]:
        s_new = move_date_inside(pair.flat("spoken")[i])
        d_new = move_date_inside(pair.flat("display")[i])
        if s_new and d_new and pair.replace(i, s_new, d_new):
            done.append(f"[{i}] date opener moved inside: {s_new}")
    return done


def house_cap(pattern_id: str, default: int) -> int:
    try:
        from studio import craft as house
        return next(p["max"] for p in house.load()["banned_patterns"] if p["id"] == pattern_id)
    except Exception:
        return default
