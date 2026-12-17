"""Captions as an editorial decision (v1.3).

Accessibility is never optional: every video ships full closed captions (SRT for YouTube, WebVTT for
the web), phrase-grouped and timed to the words. What is burned into the picture is a separate
choice the editor makes per moment:

- off: the image breathes (most of a long-form documentary)
- emphasis: a key phrase or number set as styled kinetic type when it lands (sparing)
- subtitles: full on-screen subtitles in the property's preset (formats that call for it)
- word_highlight: Shorts-style captions with the spoken word lit (vertical/short formats)

Emphasis is suppressed where a graphic already shows the same thing (a number callout, a headline,
a chart), during deliberate silences, and too close to the previous emphasis.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

from .schemas.editorial import EditorialPurpose
from .schemas.shotlist import Beat, ShotList, ShotType
from .schemas.voice import WordAlignment

Mode = Literal["off", "emphasis", "subtitles", "word_highlight"]

NUMBER = re.compile(r"^(\$?\d[\d,.]*%?|\d+(st|nd|rd|th))$|^(million|billion|trillion|percent|thousand|hundred|half|"
                    r"twice|double|triple|one|two|three|four|five|six|seven|eight|nine|ten|twenty|thirty|forty|fifty|"
                    r"hundreds|thousands|millions|billions)$", re.I)
SCALE = {"million", "billion", "trillion", "percent", "thousand", "hundred"}
LEAD1 = {"about", "over", "almost", "nearly", "just", "only", "roughly", "around", "under"}
LEAD2 = {("more", "than"), ("less", "than"), ("fewer", "than"), ("at", "least"), ("up", "to"), ("as", "much"),
         ("as", "many")}
FUNCTION = {"the", "a", "an", "of", "to", "and", "or", "in", "on", "at", "for", "with", "its", "his", "her", "their", "your"}
SHOWS_TEXT = {"big_number", "number_callout", "headline", "news_card", "document", "ticker", "bar_chart", "line_chart",
              "title_card", "quote", "comparison", "timeline", "bullet_list",
              # v2.5 Stage
              "hero_number", "doc_quote", "name_wall", "portrait_frame", "portrait_roster"}


class EmphasisWord(BaseModel):
    text: str
    start: float
    end: float
    key: bool = False  # the word the treatment lands on (a number, the reveal word)


class Emphasis(BaseModel):
    beat_id: str
    start: float
    end: float
    kind: Literal["number", "reveal", "phrase"]
    words: list[EmphasisWord]
    position: Literal["lower_left", "lower_center", "center", "upper_left"] = "lower_left"
    why: str = ""

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)


class CaptionPlan(BaseModel):
    mode: Mode
    preset: str = Field(description="caption preset id from the style card (documentary, editorial, playful, clean, kinetic)")
    emphasis: list[Emphasis] = Field(default_factory=list)
    why: str = ""


def _clean(w: str) -> str:
    return w.strip(".,;:!?\"'()")


def _number_spans(words, lo: int, hi: int) -> list[tuple[int, int]]:
    """Index spans like 'about $22 billion', 'more than $7 billion', 'forty million dollars'."""
    out, i = [], lo
    while i <= hi:
        if NUMBER.match(_clean(words[i].word)) and not re.fullmatch(r"(19|20)\d\d", _clean(words[i].word)) \
                and _clean(words[i].word).lower() not in ("one", "two") or _clean(words[i].word).startswith("$"):
            a, b = i, i
            while b + 1 <= hi and (NUMBER.match(_clean(words[b + 1].word)) or _clean(words[b + 1].word).lower() in SCALE
                                   | {"dollars", "points", "miles", "jets"}):
                b += 1
            prev = [_clean(words[k].word).lower() for k in (a - 2, a - 1) if k >= lo]
            if len(prev) == 2 and tuple(prev) in LEAD2:
                a -= 2
            elif prev and prev[-1] in LEAD1:
                a -= 1
            if b > a or _clean(words[i].word).startswith("$") or _clean(words[b].word).lower() in SCALE:
                out.append((a, b))
            i = b + 1
        else:
            i += 1
    return out


def _covered_by_graphic(b: Beat) -> bool:
    comps = ([b.shot.graphic.component.value] if b.shot.graphic else []) + [o.graphic.component.value for o in b.shot.graphic_overlays]
    return b.shot.type == ShotType.motion_graphic or any(c in SHOWS_TEXT for c in comps)


def plan_captions(sl: ShotList, al: WordAlignment, *, preset: str = "documentary", fmt: str = "long",
                  media_strategy: str = "authentic_led", min_gap: float | None = None,
                  burn_in: bool | None = None) -> CaptionPlan:
    if fmt in ("short", "vertical"):
        return CaptionPlan(mode="word_highlight", preset=preset, why="short-form: viewers watch muted; every word on screen")
    if burn_in:
        return CaptionPlan(mode="subtitles", preset=preset, why="burn-in requested for this cut")
    gap = min_gap if min_gap is not None else (14.0 if media_strategy == "authentic_led" else 8.0)
    words = al.words
    out: list[Emphasis] = []
    last_end = -1e9
    for b in sl.beats:
        if _covered_by_graphic(b):
            continue  # the graphic already says it; captions would duplicate it
        purposes = set(b.editorial.purposes) if b.editorial else set()
        cands: list[tuple[str, int, int]] = [("number", a, z) for a, z in _number_spans(words, b.words.start, b.words.end)]
        if EditorialPurpose.reveal in purposes or b.role.value == "payoff":
            # the last clause of a reveal: from the last comma/colon, at most 6 words
            z = b.words.end
            a = max(b.words.start, z - 5)
            for k in range(z - 1, a - 1, -1):
                if words[k].word[-1:] in ",:;":
                    a = k + 1
                    break
            while a < z and _clean(words[a].word).lower() in FUNCTION | {"is", "was", "it", "that"}:
                a += 1
            cands.append(("reveal", a, z))
        for kind, a, z in cands:
            start = words[a].start
            if start - last_end < gap:
                continue
            tail = set()
            if kind == "reveal":  # the final noun phrase: trailing words up to a function word or verb
                k = z
                while k >= a and len(tail) < 3 and _clean(words[k].word).lower() not in FUNCTION | {"is", "was", "are", "were", "be"}:
                    tail.add(k)
                    k -= 1
            ws = [EmphasisWord(text=_clean(words[k].word) if k == z else words[k].word.rstrip(",;:"), start=words[k].start,
                               end=words[k].end, key=(kind == "number" and bool(NUMBER.match(_clean(words[k].word))))
                               or k in tail) for k in range(a, z + 1)]
            end = min(words[z].end + 1.6, (b.end or words[z].end + 1.6))
            out.append(Emphasis(beat_id=b.id, start=round(start, 3), end=round(max(end, words[z].end + 0.6), 3), kind=kind,
                                words=ws, position="center" if kind == "reveal" and preset in ("playful", "kinetic") else "lower_left",
                                why=f"{kind} in beat {b.id}: lands as it is spoken"))
            last_end = out[-1].end
            break  # at most one emphasis per beat
    return CaptionPlan(mode="emphasis", preset=preset, emphasis=out,
                       why=f"long-form {media_strategy.replace('_', '-')}: the picture carries the story; key numbers and "
                           f"reveals get styled type (min {gap:.0f}s apart); full captions ship as SRT/VTT")


# ---------- closed captions (accessibility) ----------

def break_ok(prev: str, nxt: str) -> bool:
    """Don't end a caption line on a function word ('the | airline')."""
    return _clean(prev).lower() not in FUNCTION


def vtt(alignment: WordAlignment) -> str:
    from .render import caption_cues

    def ts(t: float) -> str:
        ms = int(round(t * 1000))
        return f"{ms // 3600000:02d}:{ms % 3600000 // 60000:02d}:{ms % 60000 // 1000:02d}.{ms % 1000:03d}"
    return "WEBVTT\n\n" + "\n".join(f"{ts(a)} --> {ts(b)}\n" + "\n".join(lines) + "\n"
                                    for a, b, lines in caption_cues(alignment))


def time_display_words(display: list[str], spoken: list[tuple[str, float, float]]) -> list[tuple[str, float, float]]:
    """Time the words a viewer reads ("$21.9B") from the words the narrator says ("twenty-one point nine
    billion dollars"). Words that match take the spoken word's time; a run that differs (a numeral for a
    spoken number) shares the time of the spoken run it replaces, split by length. Both lists cover the
    same sentence."""
    import difflib
    key = lambda w: "".join(ch for ch in w.lower() if ch.isalnum())
    a, b = [key(w) for w in display], [key(w) for w, _, _ in spoken]
    out: list[tuple[str, float, float] | None] = [None] * len(display)
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            for k in range(i2 - i1):
                _, s0, e0 = spoken[j1 + k]
                out[i1 + k] = (display[i1 + k], s0, e0)
        elif i2 == i1:  # spoken-only words ("dollars"): the previous display word stays up through them
            if i1 and out[i1 - 1] is not None:
                w, s0, _ = out[i1 - 1]
                out[i1 - 1] = (w, s0, spoken[j2 - 1][2])
        else:
            if j2 > j1:
                t0, t1 = spoken[j1][1], spoken[j2 - 1][2]
            else:  # a display-only word: a zero-length moment at the boundary
                t0 = spoken[j1 - 1][2] if j1 else (spoken[0][1] if spoken else 0.0)
                t1 = t0
            tot = sum(len(display[k]) for k in range(i1, i2)) or 1
            at = t0
            for k in range(i1, i2):
                d = (t1 - t0) * len(display[k]) / tot
                out[k] = (display[k], at, at + d)
                at += d
    return [x for x in out if x is not None]
