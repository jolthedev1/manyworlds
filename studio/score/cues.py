"""Cue sheet: what the music does, where, and why, derived from the story.

A documentary score is not wallpaper. It changes when the story changes (a new question, a turn, a
payoff), it gets out of the way before a line that must land, and it marks the landing. This module turns
three things we already have into that plan:

1. **sections**: stretches of the narration with a story role (hook, stakes, question, discovery,
   turn, escalation, payoff, coda), anchored to spoken phrases (so a re-voiced line moves its music);
2. **moments**: points the audio should mark, found in `words.json` (a reveal after a pause, a spoken
   number, a short punch line after a long sentence, a pivot word such as "But" or "So"), plus the
   picture's own events from the render plan (a number landing, a bar revealing), plus any phrase the
   writer flags;
3. a **style**: one musical identity for the whole episode (palette, tempo, key), so the cues sound like
   one score rather than a playlist.

Cues are cut where the role changes (consecutive sections with the same mood share a cue; very short
sections fold into a neighbour). Every cue carries a generation brief (caption, structure tags, bpm, key,
duration), an intensity curve over its own time, its hits, and its drop-outs. The sheet is JSON so the owner
or an editor can read and tweak it before anything is generated.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable, Sequence

Words = Sequence[tuple[str, float, float]]

# ---------------------------------------------------------------- story roles

# role -> (mood, intensity at start, intensity at end, structure tag)
ROLES: dict[str, tuple[str, float, float, str]] = {
    "hook": ("tense", 0.55, 0.7, "Intro - suspense"),
    "stakes": ("tense", 0.5, 0.65, "Verse - tension rising"),
    "question": ("suspend", 0.3, 0.4, "Breakdown - suspended"),
    "discovery": ("curious", 0.45, 0.6, "Verse - steady pulse"),
    "explain": ("curious", 0.4, 0.5, "Verse - light"),
    "turn": ("reveal", 0.6, 0.75, "Build - surprise"),
    "doubt": ("tense", 0.4, 0.55, "Breakdown - doubt"),
    "escalation": ("drive", 0.6, 0.85, "Build - rising"),
    "payoff": ("triumph", 0.75, 0.8, "Climax - full"),
    "aftermath": ("drive", 0.55, 0.6, "Verse - momentum"),
    "coda": ("resolve", 0.45, 0.25, "Outro - resolve"),
}
MIN_CUE_S = 14.0     # a cue shorter than this sounds like a jingle: fold it into a neighbour
CUE_TAIL_S = 4.0     # generate this much past the cue's end (ring-out and crossfade room)
LEAD_IN_S = 0.35     # music changes a moment before the section's first word

# ---------------------------------------------------------------- styles (one identity per episode)


@dataclass
class Style:
    id: str
    title: str
    reference: str          # what it should feel like (channels/editors), for humans
    palette: str            # instruments and production, shared by every cue
    bpm: int
    key: str                # home key; resolution cues go to the relative major
    moods: dict[str, str]   # mood -> how this palette plays it
    negative: str = "vocals, singing, choir, humming, lyrics, spoken word, applause, crowd noise"


STYLES: dict[str, Style] = {
    "ledger_pulse": Style(
        "ledger_pulse", "Modern explainer pulse",
        "business explainers (Modern MBA, Wendover, WSJ 'The Economics Of'): restrained, rhythmic, modern",
        "minimal modern documentary score, warm analog synth bass, muted felt piano, soft plucked synth "
        "arpeggio, subtle tape-saturated pads, tight soft kick, shaker, clean mix, instrumental",
        96, "D minor",
        {"tense": "low ostinato synth bass, ticking hi-hat, unresolved minor chords, restrained",
         "suspend": "sustained pad and single piano notes, no drums, held breath",
         "curious": "light plucked arpeggio, playful but serious, steady pulse",
         "reveal": "drums drop out then return, bright piano motif, lift",
         "drive": "driving sixteenth-note bass, fuller drums, building momentum",
         "triumph": "full arrangement, big chords, confident, wide",
         "resolve": "sparse felt piano and warm pad, reflective, settles to the tonic"}),
    "noir_ledger": Style(
        "noir_ledger", "Investigative noir",
        "investigative documentaries (Johnny Harris, WSJ investigations, Netflix finance docs): dark, tactile",
        "dark investigative documentary underscore, low cello ostinato, prepared piano, ticking clock "
        "percussion, sub bass swells, brushed snare, analog synth drone, cinematic, instrumental",
        84, "A minor",
        {"tense": "low cello ostinato, ticking percussion, uneasy, minor",
         "suspend": "drone and single prepared-piano notes, no percussion, suspense",
         "curious": "pizzicato cello and muted piano figure, investigative, steady",
         "reveal": "sudden stop then low brass and timpani hit, dark lift",
         "drive": "pounding low strings and taiko, urgent, relentless",
         "triumph": "full strings and brass swell, dark but triumphant",
         "resolve": "solo piano and cello, quiet, unresolved then resolving"}),
    "chamber_story": Style(
        "chamber_story", "Warm chamber story",
        "history and economics storytelling (Casual Economics, history channels): warm, human, curious",
        "warm chamber orchestra documentary score, pizzicato strings, piano, celesta, clarinet, light "
        "timpani, upright bass, intimate, instrumental",
        90, "G minor",
        {"tense": "pizzicato strings and low piano, cautious, minor",
         "suspend": "sustained strings, single celesta notes, suspended",
         "curious": "playful pizzicato and clarinet, curious, light",
         "reveal": "string swell and timpani, wonder",
         "drive": "spiccato strings, driving, building",
         "triumph": "full strings and horns, warm, triumphant",
         "resolve": "solo piano with soft strings, gentle, resolving"}),
}


def relative_major(key: str) -> str:
    from .qc import key_name, parse_key
    pk = parse_key(key)
    if not pk or pk[1] != "minor":
        return key
    return key_name(pk[0] + 3, "major")  # spelled as musicians (and captions) spell it: G minor -> Bb major


# ---------------------------------------------------------------- data


@dataclass
class Section:
    id: str
    role: str
    start: float
    end: float
    label: str = ""
    intensity: tuple[float, float] | None = None
    mood: str | None = None

    @property
    def mood_(self) -> str:
        return self.mood or ROLES.get(self.role, ROLES["explain"])[0]

    @property
    def levels(self) -> tuple[float, float]:
        r = ROLES.get(self.role, ROLES["explain"])
        return self.intensity or (r[1], r[2])


@dataclass
class Moment:
    t: float
    kind: str           # reveal | number | punch | turn | question | picture | flagged
    strength: float     # 0..1
    text: str = ""
    treat: str = ""     # hit | accent | drop | none (set by select_moments)
    why: str = ""


@dataclass
class Cue:
    id: str
    sections: list[str]
    mood: str
    start: float
    end: float
    bpm: int
    key: str
    caption: str
    structure: str              # ACE-Step "lyrics": structure tags for an instrumental
    intensity: list[tuple[float, float]]   # (seconds into the cue, 0..1)
    hits: list[float] = field(default_factory=list)          # absolute times
    dropouts: list[tuple[float, float]] = field(default_factory=list)  # absolute (start, end)
    seed: int = 0
    gen_seconds: float = 0.0

    @property
    def length(self) -> float:
        return self.end - self.start


@dataclass
class CueSheet:
    style: str
    duration: float
    bpm: int
    key: str
    cues: list[Cue]
    moments: list[Moment]
    sections: list[Section]

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=1)

    def save(self, path: Path | str) -> Path:
        Path(path).write_text(self.to_json())
        return Path(path)

    @classmethod
    def load(cls, path: Path | str) -> "CueSheet":
        d = json.loads(Path(path).read_text())
        return cls(style=d["style"], duration=d["duration"], bpm=d["bpm"], key=d["key"],
                   cues=[Cue(**{**c, "intensity": [tuple(p) for p in c["intensity"]],
                                "dropouts": [tuple(p) for p in c["dropouts"]]}) for c in d["cues"]],
                   moments=[Moment(**m) for m in d["moments"]],
                   sections=[Section(**{**s, "intensity": tuple(s["intensity"]) if s.get("intensity") else None})
                             for s in d["sections"]])

    def hit_times(self) -> list[float]:
        return sorted(t for c in self.cues for t in c.hits)

    def intensity_at(self, t: float) -> float:
        for c in self.cues:
            if c.start <= t < c.end:
                xs = [p[0] for p in c.intensity]
                ys = [p[1] for p in c.intensity]
                import numpy as np
                return float(np.interp(t - c.start, xs, ys))
        return 0.0


# ---------------------------------------------------------------- words

_norm = lambda w: re.sub(r"[^a-z0-9]", "", w.lower())  # noqa: E731
NUMBER_WORDS = set("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
                   "sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred "
                   "thousand million billion trillion percent half point".split())
BIG_UNITS = {"billion", "trillion", "million", "percent"}
PIVOTS = {"but", "so", "then", "yet", "instead", "except", "still", "and"}


def find_phrase(words: Words, phrase: str, after: float = -1.0) -> int:
    """Index of the word where `phrase` starts, at or after `after` seconds (joined-character match, so
    a TTS splitting "twenty-two" into two words does not matter)."""
    want = "".join(_norm(w) for w in phrase.split())
    flat, owner = "", []
    for i, (w, _, _) in enumerate(words):
        for ch in _norm(w):
            flat += ch
            owner.append(i)
    start = 0
    while True:
        k = flat.find(want, start)
        if k < 0:
            raise LookupError(f"phrase not in narration: {phrase!r}")
        i = owner[k]
        if (k == 0 or owner[k - 1] != i) and words[i][1] >= after:
            return i
        start = k + 1


def phrase_time(words: Words, phrase: str, after: float = -1.0) -> float:
    return float(words[find_phrase(words, phrase, after)][1])


def sentence_starts(words: Words, script: str | None = None, gap: float = 0.3) -> list[int]:
    """Word indices that begin a sentence: from the script's punctuation when given (aligned to the words
    by their joined characters), else from pauses of at least `gap` seconds."""
    if script:
        out = [0]
        sents = [s for s in re.split(r"(?<=[.?!])\s+", script.strip()) if s.strip()]
        after = -1.0
        for s in sents[1:]:
            head = " ".join(s.split()[:3])
            try:
                i = find_phrase(words, head, after)
            except LookupError:
                continue
            out.append(i)
            after = words[i][1]
        return sorted(set(out))
    return [0] + [i for i in range(1, len(words)) if words[i][1] - words[i - 1][2] >= gap]


def detect_moments(words: Words, script: str | None = None, *, flagged: Iterable[str] = ()) -> list[Moment]:
    """Candidate moments from the narration itself.

    - reveal: a short sentence (<= 6 words) after a pause of 0.4 s or more ("It went up.", "A coupon.")
    - number: a spoken figure with a big unit ("twenty-two billion", "ninety-seven percent")
    - punch: a sentence of <= 4 words after a long one, even without a long pause
    - question: a sentence that ends in "?" (the music suspends under it)
    - turn: a sentence opening with a pivot ("But", "So", "Then") after a pause
    - flagged: a phrase the writer marked
    """
    starts = sentence_starts(words, script)
    sent_text = []
    if script:
        sent_text = [s for s in re.split(r"(?<=[.?!])\s+", script.strip()) if s.strip()]
    out: list[Moment] = []
    bounds = starts + [len(words)]
    for k, (a, b) in enumerate(zip(bounds, bounds[1:], strict=False)):
        n = b - a
        gap = words[a][1] - words[a - 1][2] if a > 0 else 0.0
        prev_n = bounds[k] - bounds[k - 1] if k > 0 else 0
        text = " ".join(w for w, _, _ in words[a:b])
        stext = sent_text[k] if k < len(sent_text) else text
        t = float(words[a][1])
        has_figure = bool({_norm(w) for w, _, _ in words[a:b]} & BIG_UNITS)
        if a > 0 and n <= 6 and gap >= 0.4:
            st = 0.35 + gap * 0.6 + (0.15 if n <= 3 else 0) + (0.2 if has_figure else 0)
            out.append(Moment(t, "reveal", min(1.0, st), text,
                              why=f"{n}-word line after {gap:.2f}s" + (" with a figure" if has_figure else "")))
        elif a > 0 and n <= 4 and prev_n >= 12:
            out.append(Moment(t, "punch", 0.5, text, why=f"short line after a {prev_n}-word sentence"))
        if stext.strip().endswith("?"):
            out.append(Moment(t, "question", 0.4, text, why="question: suspend"))
        if a > 0 and _norm(words[a][0]) in PIVOTS and gap >= 0.45:
            out.append(Moment(t, "turn", 0.45 + min(0.3, gap * 0.3), text, why=f"pivot '{words[a][0]}' after {gap:.2f}s"))
    # spoken figures: the first number word of a run that ends in a big unit
    i = 0
    while i < len(words):
        if _norm(words[i][0]) in NUMBER_WORDS:
            j = i
            while j + 1 < len(words) and _norm(words[j + 1][0]) in NUMBER_WORDS | {"and", "a"}:
                j += 1
            units = {_norm(w) for w, _, _ in words[i:j + 1]} & BIG_UNITS
            if units:
                text = " ".join(w for w, _, _ in words[i:j + 1])
                out.append(Moment(float(words[i][1]), "number", 0.55 if "percent" in units else 0.6, text,
                                  why="spoken figure"))
            i = j + 1
        else:
            i += 1
    for ph in flagged:
        out.append(Moment(phrase_time(words, ph), "flagged", 1.0, ph, why="writer flagged"))
    return sorted(out, key=lambda m: m.t)


def picture_moments(plan: dict) -> list[Moment]:
    """Moments the picture makes: a number landing, a bar or a comparison revealing, a map drawing.
    `plan` is the render plan (plan.json). Times are where the eye gets the payoff."""
    fps = plan.get("fps", 30)
    out = []
    for b in plan.get("beats", []):
        t0 = b["start_frame"] / fps
        dur = b["duration_frames"] / fps
        g = b.get("graphic") or {}
        comp = g.get("component", "")
        for s in b.get("sync", []):
            if s.get("event") in ("land", "reveal", "hit"):
                out.append(Moment(t0 + s["frame"] / fps, "picture", 0.5, f"{b['id']}:{s['event']}", why=comp))
        if comp in ("big_number", "comparison", "hero_number") and not any(s.get("event") == "land" for s in b.get("sync", [])):
            out.append(Moment(t0 + min(0.3 * dur, 0.75), "picture", 0.45, f"{b['id']}:land", why=comp))
    return sorted(out, key=lambda m: m.t)


def select_moments(moments: list[Moment], *, hit_gap: float = 14.0, accent_gap: float = 4.0,
                   max_hits_per_min: float = 2.0, duration: float | None = None) -> list[Moment]:
    """Decide what each moment gets. Strongest first: a `hit` (drop-out before, impact and re-entry on the
    word) if no other hit is within `hit_gap` seconds and the per-minute budget allows; else an `accent`
    (a small lift) if nothing else is within `accent_gap`; else nothing. Questions always `drop` (suspend).
    Restraint is the point: a hit every few seconds is a trailer, not a documentary."""
    merged: list[Moment] = []
    for m in sorted(moments, key=lambda m: m.t):  # one moment per instant: keep the strongest, sum evidence
        if merged and abs(merged[-1].t - m.t) < 0.6:
            if "question" in (m.kind, merged[-1].kind):  # a question suspends; it is never a hit
                keep = m if m.kind == "question" else merged[-1]
            else:
                keep = merged[-1] if merged[-1].strength >= m.strength else m
            other = m if keep is merged[-1] else merged[-1]
            keep.strength = min(1.0, keep.strength + 0.25 * other.strength)
            keep.why = f"{keep.why}; +{other.kind}"
            merged[-1] = keep
        else:
            merged.append(m)
    budget = int((duration or (merged[-1].t if merged else 0)) / 60 * max_hits_per_min) + 1
    hits: list[float] = []
    accents: list[float] = []
    for m in sorted(merged, key=lambda m: -m.strength):
        if m.kind == "question":
            m.treat = "drop"
            continue
        if m.strength >= 0.75 and len(hits) < budget and all(abs(m.t - h) >= hit_gap for h in hits) and m.t > 3.0:
            m.treat = "hit"
            hits.append(m.t)
        elif m.strength >= 0.45 and all(abs(m.t - a) >= accent_gap for a in accents + hits):
            m.treat = "accent"
            accents.append(m.t)
        else:
            m.treat = "none"
    return sorted(merged, key=lambda m: m.t)


# ---------------------------------------------------------------- sections and cues


def sections_from_phrases(words: Words, spec: Sequence[tuple[str, str, str]], duration: float) -> list[Section]:
    """Sections from (id, role, first phrase) triples, in story order. The first section starts at 0; each
    later one a moment before its first word; the last runs to `duration`."""
    starts = []
    after = -1.0
    for sid, role, phrase in spec:
        t = 0.0 if not starts else max(0.0, phrase_time(words, phrase, after) - LEAD_IN_S)
        starts.append((sid, role, t))
        after = t
    out = []
    for k, (sid, role, t) in enumerate(starts):
        end = starts[k + 1][2] if k + 1 < len(starts) else duration
        out.append(Section(sid, role, round(t, 3), round(end, 3)))
    return out


def _structure_tags(levels: list[tuple[float, float]], length: float, has_hit: bool, last: bool) -> str:
    """ACE-Step structure for an instrumental cue: a few tags that follow the intensity curve."""
    v0, v1 = levels[0][1], levels[-1][1]
    tags = []
    tags.append("[Intro - sparse]" if v0 < 0.5 else "[Intro - steady]")
    if v1 > v0 + 0.1:
        tags.append("[Build - rising tension]")
        tags.append("[Chorus - full]" if v1 >= 0.7 else "[Verse - fuller]")
    elif v1 < v0 - 0.1:
        tags.append("[Verse - steady]")
        tags.append("[Breakdown - minimal]")
    else:
        tags.append("[Verse - steady pulse]")
        if length > 40:
            tags.append("[Bridge - variation]")
    if has_hit:
        tags.insert(2, "[Break - sudden stop]")
    tags.append("[Outro - resolve to tonic]" if last else "[Outro - sustain]")
    return "\n\n".join(tags)


def build_cue_sheet(words: Words, sections: list[Section], *, style: str = "ledger_pulse",
                    duration: float | None = None, script: str | None = None, plan: dict | None = None,
                    flagged: Iterable[str] = (), seed: int = 1) -> CueSheet:
    """The whole plan: moments (narration + picture), cues (sections grouped by mood, short ones folded),
    briefs, intensity curves, hits and drop-outs."""
    st = STYLES[style]
    duration = duration or (sections[-1].end if sections else float(words[-1][2]) + 4.0)
    moments = detect_moments(words, script, flagged=flagged)
    if plan:
        moments += picture_moments(plan)
    moments = select_moments(moments, duration=duration)
    # group sections into cues: same mood -> same cue; fold short groups into the previous one
    groups: list[list[Section]] = []
    for s in sections:
        if groups and groups[-1][-1].mood_ == s.mood_:
            groups[-1].append(s)
        else:
            groups.append([s])
    k = 0
    while k < len(groups):
        g = groups[k]
        length = g[-1].end - g[0].start
        if length < MIN_CUE_S and len(groups) > 1:
            if k == 0:
                groups[1] = g + groups[1]
            else:
                groups[k - 1] += g
            groups.pop(k)
            continue
        k += 1
    cues = []
    for i, g in enumerate(groups):
        start, end = g[0].start, g[-1].end
        mood = max(g, key=lambda s: s.end - s.start).mood_
        last = i == len(groups) - 1
        key = relative_major(st.key) if mood in ("resolve", "triumph") else st.key
        pts: list[tuple[float, float]] = []
        for s in g:
            a, b = s.levels
            pts += [(round(s.start - start, 3), a), (round(s.end - start - 0.01, 3), b)]
        hits = [m.t for m in moments if m.treat == "hit" and start <= m.t < end]
        drops = []
        for m in moments:
            if not start <= m.t < end:
                continue
            if m.treat == "hit":
                drops.append((round(max(start, m.t - 0.7), 3), round(m.t, 3)))
            elif m.treat == "drop":
                drops.append((round(max(start, m.t - 0.3), 3), round(min(end, m.t + 1.2), 3)))
        for h in hits:  # anticipation: intensity rises into the hit, lands hot, settles
            rel = h - start
            base = _interp(pts, rel)
            pts += [(round(max(0.0, rel - 3.0), 3), base), (round(max(0.0, rel - 0.75), 3), min(1.0, base + 0.15)),
                    (round(rel, 3), min(1.0, base + 0.25)), (round(rel + 4.0, 3), base)]
        pts = sorted({p[0]: p for p in pts}.values())
        caption = (f"{st.palette}, {st.moods.get(mood, '')}, {st.bpm} BPM, {key}, "
                   f"documentary underscore, no vocals")
        length = end - start
        cues.append(Cue(id=f"cue{i + 1:02d}_{mood}", sections=[s.id for s in g], mood=mood, start=round(start, 3),
                        end=round(end, 3), bpm=st.bpm, key=key, caption=caption,
                        structure=_structure_tags(pts, length, bool(hits), last), intensity=pts, hits=hits,
                        dropouts=drops, seed=seed * 1000 + i, gen_seconds=round(min(600.0, max(12.0, length + CUE_TAIL_S)), 1)))
    return CueSheet(style=style, duration=round(duration, 3), bpm=st.bpm, key=st.key, cues=cues, moments=moments,
                    sections=sections)


def _interp(pts: list[tuple[float, float]], t: float) -> float:
    import numpy as np
    p = sorted(pts)
    return float(np.interp(t, [a for a, _ in p], [b for _, b in p]))
