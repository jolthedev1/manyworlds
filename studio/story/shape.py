"""Story-shape checks: the failures of the first fresh-topic script (the 1963 salad oil swindle), made checkable.

The independent critique of that script (docs/audit/critiques/salad_oil_v1.md) graded it "C- as a story, B+ as a
fact-safe memo". Its failures were structural, so they are checked here, in code, for every future topic, on plain
narration (paragraphs separated by blank lines), with the fact sheet and the design when they exist:

    cold_open          the first 60 words: a person, a place, a date, a physical object, a money figure, a question
                       (implied counts: something missing, a "no" where a "yes" was expected); 5 of 6 wanted
    opening_contrast   the starkest contrast in the facts (the design's, or code's top pick) said in the first ~150
                       words; without facts: two figures, one of them money, in the first 150 words
    opening_mechanism  the design's most visual mechanism said in the first ~150 words (needs the design)
    tease              every tease ("it's the hinge", "unexplained", "will matter") paid within ~300 words, and the
                       payoff more vivid than the setup (a bare integer as the payoff is not)
    recap              no paragraph that mostly re-says what was said, before 70% of the runtime
    repetition         no non-name phrase of 3+ words, and no weekday, month or spoken figure, more than 3 times
    new_figures        at most 2 NEW figures in a paragraph
    figure_conflict    two different values for the same quantity (the same thing counted) said in the script
    entity_label       look-alike entities ("the Stock Exchange", "a commodity exchange") and a bare "the exchange"
    ending             the last paragraph brings back the opening's person and image, and does not land on the
                       smallest money figure in the script
    spine              people, not institutions, are the subjects of the sentences (the institution-as-protagonist
                       failure)

Fact-sheet side (used by the architect, the author brief and the research step):

    salience(fs)          the most vivid material in the facts AND their supporting quotes: names, nicknames, human
                          counts, short vivid verbatim phrases; the author sees these first
    contrasts(fs)         candidate stark contrasts: two money values in one fact or one source, by ratio
    mechanisms(fs)        candidate visual mechanisms: facts dense in physical things and actions
    value_conflicts(fs)   different values for the same quantity across facts (one canonical value must be chosen)
    lookalikes(text)      entities that share a head noun ("New York Stock Exchange", "New York Produce Exchange")
    protagonist_material  named people, their words and roles in the facts: the research minimum

Which of these may veto and which are advice is decided by measurement, not taste: docs/STORY_ENGINE.md, "Story
shape", has each rule's agreement with the paid judges on the gold pairs (studio.flywheel). All are pure functions,
no model calls.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

from . import textkit as K

# ---------------------------------------------------------------- vocabularies

PERSON_ROLES = set("""man woman men women boy girl custodian inspector inspectors president clerk clerks trader traders banker
bankers broker brokers judge judges lawyer lawyers investigator investigators auditor auditors chairman chairwoman founder
officer officers employee employees worker workers partner partners customer customers passenger passengers owner
manager accountant reporter detective prosecutor prosecutors senator senators governor mayor treasurer cashier teller
salesman saleswoman engineer driver pilot captain guard guards farmer widow father mother son daughter wife husband
brother sister priest doctor nurse teacher student analyst analysts executive executives director directors secretary
attorney agent agents spokesman spokeswoman witness witnesses buyer seller tenant landlord neighbour neighbor
foreman superintendent warden sheriff deputy officer chief boss heir heiress""".split())

PRONOUN_PERSON = {"he", "she", "him", "her", "his", "hers", "himself", "herself"}

INSTITUTION_HEADS = set("""exchange exchanges company companies corporation corporations corp bank banks firm firms
brokerage brokerages court courts government subsidiary subsidiaries association fund funds commission board committee
department agency administration inc ltd co trust union bureau ministry treasury council authority institute
institution institutions airline airlines insurer insurers lender lenders regulator regulators congress senate
partnership group conglomerate""".split())

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")

PLACE_NOUNS = set("""warehouse warehouses farm tank tanks counter office airport street city town river port dock docks
waterfront courtroom court floor vault bank refinery factory plant mill mine harbor harbour station lobby room desk
building tower terminal""".split())

OBJECT_NOUNS = K.CONCRETE | set("""tank tanks oil pipe pipes water barrel barrels drum drums receipt receipts paper papers
truck trucks ship ships crate crates box boxes key keys gold bar bars coin coins vault safe ledger ledgers sheet
sheets notice notices stamp seal valve valves ladder dipstick bottle bottles gun car cars house houses""".split())

PHYSICAL = set("""pipe pipes piped water seawater tank tanks compartment compartments hidden siphon siphoned pumped pump
moved moving counted count inspector inspectors ladder valve valves dipstick barrel barrels truck trucks ship ships
forged forgery forged shredded burned buried vault crate crates container containers maze filled empty weld welded
floating painted stamped printed carried smuggled""".split())

TEASE = re.compile(
    r"\b(?:the hinge|the key to (?:the|this|it)|unexplained|will matter|(?:it|that|this) matters (?:later|in)|"
    r"we(?:'ll| will) (?:come back|get to|return)|(?:it|that|this|they) (?:comes?|will come) back|hold on to|"
    r"park (?:it|that|this)|remember (?:it|that|this)|keep (?:it|that|this) in mind|more on (?:that|this) later|"
    r"(?:is|was|are) still sitting|there'?s a (?:number|name|word|line|detail|figure)|one (?:number|name|word|line|"
    r"detail|figure) (?:will|that)|(?:it|this|that) looks like [^,.;]{3,40}, (?:and|but) it(?:'s| is)|"
    r"(?:a|the) (?:number|name|word|line) (?:that|which) (?:will|would) (?:matter|decide|explain))\b", re.I)

RECAP = re.compile(r"(?i)^(?:(?:so|and) )?(?:everything,? then|so far|to recap|in short|in other words|to sum up|"
                   r"put simply|again,|once more|as we(?:'ve)? (?:saw|seen)|remember,|let'?s recap|that'?s the setup)\b")

GAP = re.compile(r"(?i)\?|\b(?:why|how come|where (?:was|were|did|had|is)|what happened|who (?:was|had|knew)|"
                 r"no one|nobody|nothing|never|missing|vanished|disappeared|gone|empty|"
                 r"(?:did|does|had|was|were|is|could)(?:n't| not)|had no|was no|were no|without)\b")

MONEY_UNIT = re.compile(r"(?i)^(?:dollars?|cents?|bucks)$")
SCALE = {"hundred": 100, "thousand": 1_000, "million": 1_000_000, "billion": 1_000_000_000, "trillion": 10 ** 12}
UNITS_W = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
           "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
           "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40,
           "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}


FULL_WORDS = 800  # shorter texts are passages (an opening, a scene): they have no ending to judge


@dataclass
class Finding:
    rule: str
    msg: str
    para: int = -1          # paragraph index (0-based), -1 = the whole script
    text: str = ""          # the offending sentence or phrase

    def line(self) -> str:
        where = f"[P{self.para + 1}] " if self.para >= 0 else ""
        quote = f" e.g. \"{self.text[:110]}\"" if self.text else ""
        return f"{self.rule}: {where}{self.msg}{quote}"


class Script:
    """Plain narration as the ear gets it: paragraphs of sentences, with word offsets."""

    def __init__(self, text: str):
        self.text = text.strip()
        self.paras: list[list[str]] = []
        for p in re.split(r"\n\s*\n", self.text):
            ss = [s.strip() for s in K.sentences(" ".join(p.split())) if s.strip()]
            if ss:
                self.paras.append(ss)
        self.para_text = [" ".join(p) for p in self.paras]
        self.starts: list[int] = []
        n = 0
        for p in self.para_text:
            self.starts.append(n)
            n += len(p.split())
        self.words = max(1, n)

    @property
    def full(self) -> bool:
        """A whole script, not a passage: endings, unpaid teases and recaps are only judged on these."""
        return self.words >= FULL_WORDS

    def head(self, n: int) -> str:
        return " ".join(self.text.split()[:n])

    def sentences(self) -> list[tuple[int, int, str]]:
        """(paragraph, word offset, sentence) in order."""
        out, off = [], 0
        for k, p in enumerate(self.paras):
            for s in p:
                out.append((k, off, s))
                off += len(s.split())
        return out


# ---------------------------------------------------------------- numbers

def spoken_value(run: str) -> float | None:
    """'one hundred and thirty-six million' -> 136e6; 'eight thousand and forty-three' -> 8043. None if not a number."""
    total, cur, seen = 0.0, 0.0, False
    for w in re.split(r"[\s-]+", run.lower()):
        if not w or w in ("and", "a"):
            continue
        if w in UNITS_W:
            cur += UNITS_W[w]
            seen = True
        elif w == "hundred":
            cur = (cur or 1) * 100
            seen = True
        elif w in SCALE:
            total += (cur or 1) * SCALE[w]
            cur = 0
            seen = True
        elif w == "half":
            cur += 0.5
            seen = True
        else:
            return None
    return total + cur if seen else None


def money_figures(sentence: str) -> list[dict]:
    """Spoken money figures in a sentence: {text, value, start}. A figure followed by 'dollars' (or 'cents', in
    which case the value is in dollars) within two words."""
    ws = [re.sub(r"[^a-z-]", "", w.lower()) for w in sentence.split()]
    out = []
    for f in K.figures(sentence):
        if f["year"]:
            continue
        end = f["start"] + len(f["text"].split())
        nxt = ws[end:end + 2]
        unit = next((w for w in nxt if MONEY_UNIT.match(w or "")), "")
        if not unit:
            continue
        v = spoken_value(f["text"])
        if v is None:
            continue
        if unit.startswith("cent"):
            v /= 100
        out.append({"text": f["text"], "value": v, "start": f["start"]})
    return out


DIGIT_MONEY = re.compile(r"\$\s?(\d[\d,]*(?:\.\d+)?)(?:[\s-]*(million|billion|thousand|m\b|bn\b))?", re.I)


def digit_money(text: str) -> list[dict]:
    """'$136,000,000', '$82 million', '$39-million' in a fact sheet -> {value, start (char), text}."""
    out = []
    for m in DIGIT_MONEY.finditer(text):
        try:
            v = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        sc = (m.group(2) or "").lower()
        v *= {"million": 1e6, "m": 1e6, "billion": 1e9, "bn": 1e9, "thousand": 1e3}.get(sc, 1)
        out.append({"value": v, "start": m.start(), "end": m.end(), "text": m.group(0)})
    for m in WORD_MONEY.finditer(text):  # '136 million dollars' (a design written without the sign)
        if any(o["start"] <= m.start() < o["end"] for o in out):
            continue
        v = float(m.group(1).replace(",", "")) * {"million": 1e6, "billion": 1e9, "thousand": 1e3}.get(
            (m.group(2) or "").lower(), 1)
        out.append({"value": v, "start": m.start(), "end": m.end(), "text": m.group(0)})
    return out


WORD_MONEY = re.compile(r"(?<![\d$])(\d[\d,]*(?:\.\d+)?)\s*(million|billion|thousand)?\s+dollars\b", re.I)


def close(a: float, b: float, tol: float = 0.12) -> bool:
    return a > 0 and b > 0 and abs(a - b) / max(a, b) <= tol


def fmt_money(v: float) -> str:
    if v >= 1e9:
        return f"${v / 1e9:g} billion"
    if v >= 1e6:
        return f"${v / 1e6:g} million"
    if v >= 1e3:
        return f"${v:,.0f}"
    return f"${v:g}"


# ---------------------------------------------------------------- people, places, institutions

def name_tokens(text: str) -> set[str]:
    """Words the text capitalises mid-sentence more often than not: names (people, firms, places)."""
    caps, low = Counter(), Counter()
    for s in K.sentences(" ".join(text.split())):
        ws = s.split()
        for k, w in enumerate(ws):
            c = re.sub(r"^[^A-Za-z]+|[^A-Za-z']+$", "", w)
            if not c:
                continue
            c = re.sub(r"'s$", "", c)
            if k and c[0].isupper() and not ws[k - 1].endswith((".", "?", "!", ":", '"', "\u201c")):
                caps[c.lower()] += 1
            elif c[0].islower():
                low[c.lower()] += 1
    return {w for w, n in caps.items() if n > low.get(w, 0) and w not in WEEKDAYS and w not in K.MONTHS}


def has_person(text: str, people: list[str] | None = None) -> str:
    """The first person in the text: a known name, a role noun ('the custodian'), or a capitalised two-word name that
    is not an institution ('Steve Rothstein'). '' when there is none."""
    low = text.lower()
    for p in people or []:
        if p and re.search(r"(?<![a-z])" + re.escape(p.lower()) + r"(?![a-z])", low):
            return p
    for m in re.finditer(r"\b([A-Z][a-z]+(?:\s+(?:[A-Z]\.|[A-Z][a-z']+)){1,2})\b", text):
        words = [w.lower().strip(".") for w in m.group(1).split()]
        after = text[m.end():m.end() + 30].split()[:2]
        if after and re.sub(r"[^a-z&]", "", after[0].lower()) in INSTITUTION_HEADS | {"&", "express", "airlines"}:
            continue
        if not set(words) & INSTITUTION_HEADS and not set(words) & PLACEISH and words[0] not in ("the", "on", "in", "at", "by", "but", "and"):
            if words[0] not in WEEKDAYS and words[0] not in K.MONTHS and not set(words) & {"new", "york", "jersey"}:
                return m.group(1)
    for w in K.norm_words(text):
        if w in PERSON_ROLES:
            return w
    if re.search(r"\b(?:he|she)\b", low):
        return "he/she"
    return ""


def has_place(text: str) -> str:
    m = re.search(r"\b(?:in|at|on|from|across|outside|near|inside)\s+(?:the\s+)?((?:[A-Z][a-zA-Z'.]+\s?){1,4})", text)
    if m and m.group(1).strip().lower() not in WEEKDAYS + K.MONTHS and not m.group(1).strip().lower().startswith(WEEKDAYS):
        return m.group(1).strip()
    for w in K.norm_words(text):
        if w in PLACE_NOUNS:
            return w
    return ""


def has_date(text: str) -> str:
    low = text.lower()
    m = re.search(r"\b(?:nineteen|twenty|two thousand)[a-z -]*", low)
    for f in K.figures(text):
        if f["year"]:
            return f["text"]
    m = re.search(r"\b(?:" + "|".join(K.MONTHS) + r")\b", low)
    if m:
        return m.group(0)
    m = re.search(r"\b1[6-9]\d\d\b|\b20\d\d\b", text)
    return m.group(0) if m else ""


def has_object(text: str) -> str:
    for w in K.norm_words(text):
        if w in OBJECT_NOUNS and w not in ("dollar", "dollars", "cents", "name", "names", "team", "company", "city",
                                           "program", "terms", "bank", "banks", "office"):
            return w
    return ""


def has_money(text: str) -> str:
    for s in K.sentences(text) or [text]:
        mf = money_figures(s)
        if mf:
            return mf[0]["text"]
    m = DIGIT_MONEY.search(text)
    return m.group(0) if m else ""


def has_question(text: str) -> str:
    m = GAP.search(text)
    return m.group(0) if m else ""


# ---------------------------------------------------------------- the checks on a script

def cold_open(text: str, n: int = 60, people: list[str] | None = None) -> tuple[int, dict[str, str]]:
    """The cold-open checklist on the first `n` spoken words: (score 0-6, what was found for each item). Only
    whole sentences heard by word `n` count (a date cut off mid-sentence at word 60 has not been heard yet)."""
    head, used = [], 0
    for s in K.sentences(" ".join(text.split())):
        w = len(s.split())
        if head and used + w > n:
            break
        head.append(s)
        used += w
    head = " ".join(head)
    got = {"person": has_person(head, people), "place": has_place(head), "date": has_date(head),
           "object": has_object(head), "money": has_money(head), "question": has_question(head)}
    return sum(bool(v) for v in got.values()), got


def check_cold_open(sc: Script, people=None, need: int = 5) -> list[Finding]:
    score, got = cold_open(sc.text, people=people)
    if score >= need:
        return []
    miss = [k for k, v in got.items() if not v]
    return [Finding("cold_open", f"the first 60 words have {score} of 6 (person, place, date, object, money, question); "
                                 f"missing: {', '.join(miss)}", 0, sc.paras[0][0] if sc.paras else "")]


def said_values(text: str) -> list[float]:
    out = []
    for s in K.sentences(text) or [text]:
        out += [m["value"] for m in money_figures(s)]
    return out


def check_opening_contrast(sc: Script, contrast: tuple[float, float] | None = None, n: int = 150) -> list[Finding]:
    """With a contrast (two money values from the facts or the design): both said in the first `n` words. Without
    one: at least two spoken figures in the first `n` words, one of them money."""
    head = sc.head(n)
    vals = said_values(head)
    if contrast:
        a, b = contrast
        miss = [fmt_money(v) for v in (a, b) if not any(close(v, x) for x in vals)]
        if miss:
            where = next((k for k, t in enumerate(sc.para_text) if any(close(v, x) for v in (a, b) for x in said_values(t))), -1)
            late = f"; it first comes at paragraph {where + 1} of {len(sc.paras)}" if where >= 0 else "; it is never said"
            return [Finding("opening_contrast", f"the starkest contrast in the facts ({fmt_money(max(a, b))} against "
                                                f"{fmt_money(min(a, b))}) is not in the first {n} words (missing "
                                                f"{', '.join(miss)}){late}")]
        return []
    figs = sum(len(K.spoken_figures(s)) for s in K.sentences(head))
    if not vals or figs < 2:
        return [Finding("opening_contrast", f"the first {n} words set no money figure against another "
                                            f"({figs} figures, {len(vals)} money)")]
    return []


def check_opening_mechanism(sc: Script, anchors: list[str], n: int = 150) -> list[Finding]:
    if not anchors:
        return []
    head = sc.head(n).lower()
    hit = [a for a in anchors if re.search(r"(?<![a-z])" + re.escape(a.lower()), head)]
    if hit:
        return []
    return [Finding("opening_mechanism", f"the most visual mechanism ({', '.join(anchors[:4])}) is not in the first "
                                         f"{n} words")]


def _anchor(sent: str, prev: str) -> str:
    """What a tease points at: a spoken figure in the tease or the sentence before it, else its rarest concrete or
    proper noun."""
    for s in (sent, prev):
        figs = K.spoken_figures(s)
        if figs:
            return figs[-1]["text"]
    cands = [w for w in K.norm_words(sent + " " + prev) if w not in K.STOP and len(w) > 4 and (w in OBJECT_NOUNS or
             any(c.lower() == w for c in K.proper_nouns(sent + " " + prev)))]
    return cands[0] if cands else ""


def vivid(sentence: str) -> float:
    """How much a sentence gives the ear: concrete tokens, plus a comparison or a conversion (a body)."""
    v = K.concrete_count(sentence)
    if K.CONVERSION.search(sentence) or re.search(r"(?i)\b(?:out of|of every|percent|in every|nine in|four of)\b", sentence):
        v += 2
    return v


def check_teases(sc: Script, max_gap: int = 300) -> list[Finding]:
    out = []
    ss = sc.sentences()
    for i, (k, off, s) in enumerate(ss):
        if not TEASE.search(s):
            continue
        prev = ss[i - 1][2] if i else ""
        anc = _anchor(s, prev)
        if not anc:
            continue
        end = off + len(s.split())
        pay = None
        for k2, off2, s2 in ss[i + 1:]:
            if anc.lower() in s2.lower() and not TEASE.search(s2):
                pay = (k2, off2, s2)
                break
        if pay is None:
            if sc.full:  # in a passage the payoff may simply lie beyond its end
                out.append(Finding("tease", f"the tease on '{anc}' is never paid", k, s))
            continue
        gap = pay[1] - end
        if gap > max_gap:
            out.append(Finding("tease", f"the tease on '{anc}' is paid {gap} words later (at most {max_gap})", k, s))
        elif K.spoken_figures(anc) or anc.split()[0] in K.NUM:
            if vivid(pay[2]) < vivid(s) + 1 and not K.CONVERSION.search(pay[2]):
                out.append(Finding("tease", f"the payoff of the tease on '{anc}' is a bare figure, weaker than the "
                                            "setup: give it a body (a share, a comparison, a picture)", pay[0], pay[2]))
    return out


def check_recaps(sc: Script, before: float = 0.70, novelty: float = 0.30) -> list[Finding]:
    """A paragraph before `before` of the runtime that mostly re-says earlier paragraphs (under `novelty` of its
    content words new), or opens on a recap marker."""
    out = []
    seen: set[str] = set()
    for k, p in enumerate(sc.para_text):
        cw = K.content_words(p)
        if k and sc.starts[k] < before * sc.words:
            new = len(cw - seen) / max(1, len(cw))
            if len(cw) >= 10 and new < novelty:
                out.append(Finding("recap", f"paragraph {k + 1} re-says what came before ({new:.0%} of its words "
                                            f"are new) at {sc.starts[k] / sc.words:.0%} of the runtime", k, sc.paras[k][0]))
            elif RECAP.search(sc.paras[k][0]):
                out.append(Finding("recap", f"paragraph {k + 1} opens on a recap", k, sc.paras[k][0]))
        seen |= cw
    return out


def check_repetition(sc: Script, max_times: int = 3) -> list[Finding]:
    """Non-name phrases of 3+ words said more than `max_times` times (the longest phrase reported), and the same
    weekday, month or spoken figure said more than `max_times` times."""
    names = name_tokens(sc.text)
    plain = re.sub(r"[\"\u201c][^\"\u201d]*[\"\u201d]", " ", sc.text)
    ws = K.norm_words(plain)
    out, taken = [], []
    for n in (6, 5, 4, 3):
        grams = Counter(tuple(ws[i:i + n]) for i in range(len(ws) - n + 1))
        for g, c in grams.most_common():
            if c <= max_times:
                break
            content = [w for w in g if w not in K.STOP]
            if all(all(p in K.NUM for p in w.split("-")) for w in content):
                continue  # figures (and years) are counted whole, below, not as fragments
            if not content or all(w in names or w in INSTITUTION_HEADS for w in content) or \
                    sum(w in K.STOP for w in g) >= n - 1:
                continue
            if any(" ".join(g) in t for t in taken):
                continue
            taken.append(" ".join(g))
            out.append(Finding("repetition", f"'{' '.join(g)}' is said {c} times (at most {max_times})"))
    motif = Counter()
    for s in K.sentences(" ".join(plain.split())):
        low = s.lower()
        for w in WEEKDAYS:
            motif[w] += len(re.findall(r"\b" + w + r"s?\b", low))
        for f in K.spoken_figures(s):
            if len(f["text"].split()) >= 2 or f["text"] not in K.T.NUMBER_WORDS:
                motif[f["text"]] += 1
    for w, c in motif.most_common():
        if c <= max_times:
            break
        if any(w in t for t in taken):
            continue
        out.append(Finding("repetition", f"'{w}' is said {c} times (at most {max_times}): a motif repeated until it is "
                                         "a tic"))
    return out


def check_new_figures(sc: Script, max_new: int = 2) -> list[Finding]:
    out, said = [], set()
    for k, p in enumerate(sc.paras):
        new = []
        for s in p:
            for f in K.spoken_figures(s):
                key = spoken_value(f["text"]) or f["text"]
                if key not in said and f["text"] not in ("one hundred", "a hundred"):
                    new.append(f["text"])
                    said.add(key)
        if len(new) > max_new:
            out.append(Finding("new_figures", f"{len(new)} new figures in one paragraph (at most {max_new}): "
                                              f"{', '.join(new[:7])}", k, p[0]))
    return out


def quantity_heads(sentence: str, before: int = 6, after: int = 6) -> list[tuple[float, set[str]]]:
    """Each money figure with the quantity it counts: the QUANTITY_NOUNS word nearest to it (within `before` words
    before or `after` words after), as a one-element set ('' when none)."""
    ws = [re.sub(r"[^a-z]", "", w.lower()) for w in sentence.split()]
    out = []
    for m in money_figures(sentence):
        a = m["start"]
        b = a + len(m["text"].split()) + 1
        near = [(a - i, w) for i, w in enumerate(ws[max(0, a - before):a], start=max(0, a - before)) if w in QUANTITY_NOUNS]
        near += [(i - b + 1, w) for i, w in enumerate(ws[b:b + after], start=b) if w in QUANTITY_NOUNS]
        out.append((m["value"], {min(near)[1]} if near else set()))
    return out


QUANTITY_NOUNS = set("""receipts receipt oil losses loss capital claims claim loans loan deficiency deficit debt assets fund
settlement fine damages revenue revenues sales profit profits price cost costs bill value stock shares contracts
deposits collateral""".split())


def check_figure_conflicts(sc: Script) -> list[Finding]:
    """Two different money values for the same quantity noun ('receipts', 'oil', 'losses'): the number fog of
    conflicting totals side by side."""
    by: dict[str, list[tuple[float, int, str]]] = {}
    for k, off, s in sc.sentences():
        for v, heads in quantity_heads(s):
            if v < 1000:  # headline amounts only: 'four cents of oil' is a ratio, not a total
                continue
            for h in heads & QUANTITY_NOUNS:
                by.setdefault(h, []).append((v, k, s))
    out, done = [], set()
    for h, xs in by.items():
        vals = []
        for v, k, s in xs:
            if not any(close(v, u, 0.25) for u, _, _ in vals):
                vals.append((v, k, s))
        if len(vals) >= 2:
            key = tuple(sorted(round(v) for v, _, _ in vals))
            if key in done:
                continue
            done.add(key)
            out.append(Finding("figure_conflict", f"{len(vals)} different values for the {h}: "
                                                  f"{', '.join(fmt_money(v) for v, _, _ in vals[:5])}; say one "
                                                  "canonical value", vals[1][1], vals[1][2]))
    return out


LOOKALIKE = re.compile(r"\b((?:[A-Z][a-z]+\s+){0,3}[A-Z][a-z]+|[a-z]+(?:-[a-z]+)?)\s+(Exchange|Bank|Court|"
                       r"Commission|Fund|Board|Agency|exchange|bank|court|commission|fund|board|agency)\b")
LOWER_QUALIFIERS = set("""commodity commodities futures stock stocks produce cotton grain mercantile options federal central
state district appeals appellate bankruptcy supreme county city investment savings merchant reserve mutual hedge
pension index crypto""".split())
QUALIFIER_SKIP = {"the", "a", "an", "its", "his", "her", "their", "that", "this", "own", "same", "other", "one", "on",
                  "in", "at", "of", "by", "to", "from", "and", "or", "but", "every", "each", "whole"}


def lookalikes(text: str) -> dict[str, set[str]]:
    """{head noun: qualified forms} for heads the text qualifies two or more ways ('Stock Exchange', 'Produce
    Exchange', 'commodity exchange')."""
    out: dict[str, set[str]] = {}
    for m in LOOKALIKE.finditer(text):
        qual = m.group(1).split()
        last = qual[-1].lower()
        if last in QUALIFIER_SKIP or last in K.STOP or len(last) < 3:
            continue
        if qual[-1][0].islower() and last not in LOWER_QUALIFIERS:
            continue
        head = m.group(2).lower()
        out.setdefault(head, set()).add(qual[-1].lower())
    return {h: q for h, q in out.items() if len(q) >= 2}


def check_entities(sc: Script, facts_text: str = "") -> list[Finding]:
    """Look-alike entities need fixed, distinct labels: with two kinds of exchange in play, a bare 'the exchange'
    leaves the listener guessing which."""
    out = []
    look = lookalikes(sc.text)
    for h, q in lookalikes(facts_text).items():
        look.setdefault(h, set()).update(q)
    for head, quals in look.items():
        if len(quals) < 2:
            continue
        bare = []
        for k, off, s in sc.sentences():
            for m in re.finditer(r"\b[Tt]he " + head + r"(?:'s)?\b", s):
                pre = s[:m.start()].split()
                if pre and pre[-1].lower() in quals:
                    continue
                bare.append((k, s))
        if bare:
            out.append(Finding("entity_label", f"{len(bare)} bare 'the {head}' with {len(quals)} different {head}s in "
                                               f"play ({', '.join(sorted(quals))}): give each a fixed label and use it "
                                               "every time", bare[0][0], bare[0][1]))
    return out


def opening_person(sc: Script, people=None) -> str:
    return has_person(sc.para_text[0] if sc.paras else "", people) if sc.paras else ""


def check_ending(sc: Script, people=None) -> list[Finding]:
    """The last paragraph brings back the opening's person and image, and lands on the largest consequence, not
    the smallest money figure."""
    if len(sc.paras) < 3 or not sc.full:
        return []
    out = []
    first, last = sc.para_text[0], sc.para_text[-1]
    who = opening_person(sc, people)
    if who and who != "he/she":
        terms = [w for w in K.content_words(who) if w not in ("man", "woman")] or [who.split()[-1].lower()]
        if not any(re.search(r"(?<![a-z])" + re.escape(t), last.lower()) for t in terms):
            out.append(Finding("ending", f"the last paragraph never brings back the opening's person ({who})",
                               len(sc.paras) - 1, sc.paras[-1][-1]))
    img = {w for w in K.content_words(first) if w in OBJECT_NOUNS | PLACE_NOUNS | PHYSICAL and
           w not in INSTITUTION_HEADS and w not in K.UNITS and w not in ("dollar", "company", "program", "city")}
    if img and not img & K.content_words(last):
        out.append(Finding("ending", f"the last paragraph never brings back the opening image ({', '.join(sorted(img)[:4])})",
                           len(sc.paras) - 1, sc.paras[-1][-1]))
    allv = said_values(sc.text)
    endv = said_values(last)
    if len(set(allv)) >= 3 and endv:
        lastv = endv[-1]
        med = sorted(allv)[len(allv) // 2]
        if lastv <= min(allv) or lastv < med / 4:
            out.append(Finding("ending", f"the ending lands on {fmt_money(lastv)}, one of the smallest money figures "
                                         f"in the script (median {fmt_money(med)}): land on the largest or most human "
                                         "consequence", len(sc.paras) - 1, sc.paras[-1][-1]))
    return out


def subject_kind(sentence: str, people: set[str], institutions: set[str]) -> str:
    """'person', 'institution' or '' for a sentence's grammatical subject (its first noun phrase, after an opening
    conjunction or a fronted phrase that ends in a comma)."""
    s = re.sub(r"^(?:and|but|so|then|yet|still|now|meanwhile)\b[ ,]*", "", sentence.strip(), flags=re.I)
    if "," in s[:60] and re.match(r"(?i)(?:in|on|at|by|after|before|when|once|across|for|with|until|from)\b", s):
        s = s.split(",", 1)[1].strip()
    head = s.split()[:5]
    words = [re.sub(r"[^a-z&'-]", "", w.lower()).removesuffix("'s") for w in head]
    for w in words[:4]:
        if w in PRONOUN_PERSON or w in PERSON_ROLES or w in people:
            return "person"
        if w in INSTITUTION_HEADS or w in institutions or w == "&":
            return "institution"
        if w in ("it", "they", "this", "that", "there", "what", "which"):
            return ""
    return ""


def check_spine(sc: Script, people: list[str] | None = None, institutions: list[str] | None = None,
                min_inst: int = 6) -> list[Finding]:
    """People, not institutions, carry the story: count which kind is the subject of the sentences."""
    pp = {w.lower() for n in people or [] for w in n.split() if len(w) > 2}
    ii = {w.lower() for n in institutions or [] for w in n.split() if len(w) > 2 and w.lower() not in pp}
    c = Counter(subject_kind(s, pp, ii) for _, _, s in sc.sentences())
    if c["institution"] >= min_inst and c["institution"] > c["person"]:
        return [Finding("spine", f"institutions are the subject of {c['institution']} sentences, people of "
                                 f"{c['person']}: the story has no one to follow; give the spine to a person")]
    return []


ALL = ("cold_open", "opening_contrast", "opening_mechanism", "tease", "recap", "repetition", "new_figures",
       "figure_conflict", "entity_label", "ending", "spine")


def check(text: str, *, people: list[str] | None = None, institutions: list[str] | None = None,
          contrast: tuple[float, float] | None = None, mechanism: list[str] | None = None,
          facts_text: str = "", only: tuple[str, ...] = ALL) -> list[Finding]:
    """Every story-shape check on plain narration. `people` / `institutions`: names from the design or the facts;
    `contrast`: the two money values the open must set side by side; `mechanism`: words of the visual mechanism."""
    sc = Script(text)
    if not sc.paras:
        return []
    out: list[Finding] = []
    runs = {"cold_open": lambda: check_cold_open(sc, people),
            "opening_contrast": lambda: check_opening_contrast(sc, contrast),
            "opening_mechanism": lambda: check_opening_mechanism(sc, mechanism or []),
            "tease": lambda: check_teases(sc),
            "recap": lambda: check_recaps(sc),
            "repetition": lambda: check_repetition(sc),
            "new_figures": lambda: check_new_figures(sc),
            "figure_conflict": lambda: check_figure_conflicts(sc),
            "entity_label": lambda: check_entities(sc, facts_text),
            "ending": lambda: check_ending(sc, people),
            "spine": lambda: check_spine(sc, people, institutions)}
    for r in only:
        out += runs[r]()
    return out


# ---------------------------------------------------------------- the fact sheet side

def _fact_rows(fs) -> list:
    return [f for f in fs.facts.values() if not f.banned]


def _dns_blocked(fs, text: str) -> bool:
    """A fact the do-not-say list warns about (shares 3+ content words with one item): not a headline candidate."""
    cw = K.content_words(text)
    return any(len(cw & K.content_words(d)) >= 3 and re.search(r"(?i)\bexact|definitive|specific amount|unless", d)
               for d in fs.do_not_say)


STATUS_W = {"VERIFIED-PRIMARY": 1.0, "PRIMARY": 1.0, "PRESS": 0.9, "VERIFIED-SECONDARY": 0.8, "DERIVED": 0.8,
            "SNIPPET-ONLY": 0.7, "SECONDARY": 0.6, "UNVERIFIABLE-HERE": 0.6, "CONFLICT": 0.3}


@dataclass
class Contrast:
    big: float
    small: float
    facts: list[str]
    why: str

    @property
    def ratio(self) -> float:
        return self.big / self.small if self.small else 0.0

    def line(self) -> str:
        return (f"{fmt_money(self.big)} against {fmt_money(self.small)} (about {self.ratio:.0f} to 1) "
                f"[{', '.join(self.facts)}]: {self.why}")


def contrasts(fs, top: int = 3) -> list[Contrast]:
    """Candidate stark contrasts: two money values in one fact, or in two facts from the same source, ranked by
    log ratio times the weaker fact's status weight. Facts the do-not-say list warns about are skipped."""
    rows = []
    for f in _fact_rows(fs):
        blob = f"{f.text} {getattr(f, 'quote', '')}"
        if _dns_blocked(fs, f.text):
            continue
        vals = {round(m["value"]): m for m in digit_money(blob)}
        rows.append((f, list(vals)))
    cands = []
    for i, (f, vs) in enumerate(rows):
        pool = [(v, f) for v in vs]
        for g, ws in rows[i + 1:]:
            if g.source and g.source.split("#")[0] == f.source.split("#")[0]:
                pool += [(v, g) for v in ws]
        for a in range(len(pool)):
            for b in range(a + 1, len(pool)):
                (va, fa), (vb, fb) = pool[a], pool[b]
                if fa.id != f.id and fb.id != f.id:
                    continue
                hi, lo = max(va, vb), min(va, vb)
                if lo <= 0 or hi / lo < 3:
                    continue
                w = min(STATUS_W.get(fa.effective, 0.6), STATUS_W.get(fb.effective, 0.6))
                ids = sorted({fa.id, fb.id})
                cands.append((math.log(hi / lo) * w, Contrast(hi, lo, ids, (fa.text if fa.id == fb.id else
                                                                            f"{fa.text} / {fb.text}")[:240])))
    cands.sort(key=lambda x: -x[0])
    out, seen = [], set()
    for _, c in cands:
        k = (round(c.big), round(c.small))
        if k not in seen:
            seen.add(k)
            out.append(c)
        if len(out) == top:
            break
    return out


def mechanisms(fs, top: int = 3) -> list[tuple[str, list[str], str]]:
    """Candidate visual mechanisms: facts (with their supporting words) densest in physical things and actions.
    (fact id, the physical words, the fact). A secondary source does not demote a fact here: attribution is
    wording, not structure."""
    scored = []
    for f in _fact_rows(fs):
        blob = f"{f.text} {getattr(f, 'quote', '')}".replace("-", " ")
        ws = [w for w in K.norm_words(blob) if w in PHYSICAL]
        uniq = list(dict.fromkeys(ws))
        if len(uniq) >= 2:
            scored.append((len(uniq), f.id, uniq, f.text))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [(fid, ws, t) for _, fid, ws, t in scored[:top]]


QUOTE_SPAN = re.compile(r"[\"\u201c]([^\"\u201d]{6,140})[\"\u201d]")
NICK = re.compile(r"\b([A-Z][a-z]+)\s+[\"\u201c]([A-Z][a-z]+)[\"\u201d]\s+((?:De |Mc|Mac|O')?[A-Z][a-zA-Z']+)")
HUMAN_COUNT = re.compile(r"(?i)\b((?:approximately |about |more than |nearly |some |over )?[\d,]+(?: thousand| million)?|"
                         r"(?:a |one )?(?:hundred|thousand|dozen))\s+((?:[a-z]+ ){0,2}(?:customers|investors|accounts|"
                         r"people|employees|workers|depositors|passengers|families|institutions|banks|tanks|firms|"
                         r"members|clients|shareholders|victims|creditors|traders|brokers|homes|stores))\b")
PERSON_NAME = re.compile(r"\b(?:Mr|Mrs|Ms|Dr|Judge|Justice|President|Senator|Governor|Chairman)\.?\s+[A-Z][a-zA-Z'-]+"
                         r"(?:\s+(?:Mc|Mac|O')?[A-Z][a-zA-Z'-]+)?|"
                         r"\b[A-Z][a-z]+(?:\s+[A-Z]\.)?\s+(?:De\s?|Mc|Mac|O')?[A-Z][a-zA-Z'-]+\b")
PLACEISH = set("""new york jersey bayonne american express allied crude stock exchange produce united states federal
supreme court bank america chase manhattan wall street times reserve district southern national city corporation
company the a in of oil refining vegetable warehousing field airlines airline chicago washington london
storage tank tanks terminal harbor port alabama alaska arizona arkansas california colorado connecticut delaware florida
georgia hawaii idaho illinois indiana iowa kansas kentucky louisiana maine maryland massachusetts michigan minnesota
mississippi missouri montana nebraska nevada hampshire mexico carolina dakota ohio oklahoma oregon pennsylvania rhode
island tennessee texas utah vermont virginia wisconsin wyoming continental""".split())
# OCR slips of the institution heads in scanned sources ('Companv', 'Corporatlon')
OCR_HEAD = re.compile(r"(?i)^(?:compan[vy]|corporat[il1]on|exchang[ce]|bank)")


@dataclass
class Salient:
    kind: str       # name | nickname | count | phrase
    text: str
    facts: list[str]
    score: float

    def line(self) -> str:
        return f"- {self.kind}: {self.text} [{', '.join(self.facts)}]"


def _people(blob: str) -> list[str]:
    out = []
    for m in PERSON_NAME.finditer(blob):
        n = m.group(0).strip()
        ws = [w.lower().strip(".").removesuffix("'s") for w in n.split()]
        # 'Harbor Tank Storage Company': an institution head within the next two words
        after = blob[m.end():m.end() + 40].split()[:2]
        if any(re.sub(r"[^a-z&]", "", a.lower()) in INSTITUTION_HEADS | {"&"} or OCR_HEAD.match(a) for a in after):
            continue
        if any(OCR_HEAD.match(w) for w in n.split()):
            continue
        if set(ws) & INSTITUTION_HEADS or any(w in PLACEISH for w in ws) or ws[0] in WEEKDAYS + K.MONTHS:
            continue
        if ws[0] in K.STOP or ws[0] in ("after", "before", "when", "both"):
            continue
        out.append(n)
    return out


def salience(fs, top: int = 12) -> list[Salient]:
    """The most vivid material in the facts and their supporting quotes, ranked: people's names (titles such as
    'Mr. McLarney' included), nicknames ("Tino"), human counts ('20 thousand customers', 'more than 100 tanks'),
    and short vivid verbatim phrases ('a maze of pipes', 'no better than the integrity of the custodian'). The
    supporting quotes hold what the fact rows paraphrase away, so they are read first."""
    items: dict[str, Salient] = {}

    def add(kind, text, fid, score):
        k = text.lower()
        if k in items:
            items[k].facts = sorted(set(items[k].facts) | {fid})
            items[k].score += 0.5
        else:
            items[k] = Salient(kind, text, [fid], score)

    name_count = Counter()
    for f in _fact_rows(fs):
        for n in _people(f"{f.text} {getattr(f, 'quote', '')}"):
            name_count[n.split()[-1]] += 1
    for f in _fact_rows(fs):
        q = getattr(f, "quote", "") or ""
        blob = f"{f.text} {q}"
        w = STATUS_W.get(f.effective, 0.6)
        for m in NICK.finditer(blob):
            add("nickname", f"{m.group(1)} \"{m.group(2)}\" {m.group(3).strip()}", f.id, 4.0 * w)
        for n in _people(blob):
            in_quote_only = n in q and n not in f.text
            sur = n.split()[-1].replace(" ", "")
            known = next((k for k, it in items.items() if it.kind == "name" and
                          it.text.replace(" ", "").lower().endswith(sur.lower())), None)
            if known:
                items[known].facts = sorted(set(items[known].facts) | {f.id})
                continue
            add("name", n, f.id, (3.0 if in_quote_only else 2.0) * w + 0.2 * name_count[n.split()[-1]])
        for m in HUMAN_COUNT.finditer(blob):
            add("count", f"{m.group(1)} {m.group(2)}".strip(), f.id, 2.0 * w)
        for m in QUOTE_SPAN.finditer(blob):
            add("phrase", f"\"{m.group(1).strip()}\"", f.id, (1.0 + 0.3 * sum(x in PHYSICAL | OBJECT_NOUNS for x in
                                                                            K.norm_words(m.group(1)))) * w)
        for sent in re.split(r"(?<=[.;:])\s+", q):
            sw = K.norm_words(sent)
            phys = sum(x in PHYSICAL for x in sw)
            if 4 <= len(sw) <= 22 and (phys >= 2 or re.search(r"(?i)\bno better than|as good as|nothing but|"
                                                                r"more than (?:a|an|the)\b", sent)):
                add("phrase", f"\"{sent.strip().rstrip('.;:')}\"", f.id, (1.5 + 0.5 * phys) * w)
    ranked = sorted(items.values(), key=lambda s: -s.score)
    # one per kind first, so names and counts are not crowded out by phrases
    out, seen_kind = [], Counter()
    for s in ranked:
        if seen_kind[s.kind] < max(2, top // 3):
            out.append(s)
            seen_kind[s.kind] += 1
    rest = [s for s in ranked if s not in out]
    return (out + rest)[:top]


def value_conflicts(fs) -> list[tuple[str, list[tuple[float, str]]]]:
    """Different money values for the same quantity across facts: [(quantity noun, [(value, fact id), ...])].
    One canonical value must be chosen for each; the others are not said."""
    by: dict[str, list[tuple[float, str]]] = {}
    for f in _fact_rows(fs):
        t = f.text
        for m in digit_money(t):
            after = K.content_words(t[m["end"]:m["end"] + 50])
            before = K.content_words(t[max(0, m["start"] - 40):m["start"]])
            for h in (after | before) & QUANTITY_NOUNS:
                by.setdefault(h, []).append((m["value"], f.id))
    out = []
    for h, xs in sorted(by.items()):
        vals: list[tuple[float, str]] = []
        for v, fid in xs:
            if not any(close(v, u, 0.25) for u, _ in vals):
                vals.append((v, fid))
        if len(vals) >= 2 and len({fid for _, fid in vals}) >= 2:
            out.append((h, vals))
    return out


def person_key(name: str) -> str:
    """One key per person however the source spells them: 'Anthony DeAngelis', 'Mr. DeAngelis' and 'De Angelis'
    are all 'DeAngelis'."""
    ws = [w for w in name.replace(".", " ").split() if w.lower() not in ("mr", "mrs", "ms", "dr", "judge", "justice",
                                                                          "president", "senator", "governor", "chairman")]
    if len(ws) >= 2 and ws[-2].lower() in ("de", "di", "van", "von", "le", "la", "du", "mc", "mac", "o'"):
        return ws[-2].capitalize() + ws[-1][:1].upper() + ws[-1][1:]
    return ws[-1] if ws else name


def protagonist_material(fs) -> dict:
    """The research minimum for a person protagonist: named people in the facts and quotes, quotes in a person's
    own words, and roles. {'people': {name: [fact ids]}, 'quotes': [fact ids with a person's words], 'roles': [...]}"""
    people: dict[str, set[str]] = {}
    quotes, roles = set(), set()
    for f in _fact_rows(fs):
        blob = f"{f.text} {getattr(f, 'quote', '')}"
        for n in _people(blob):
            people.setdefault(person_key(n), set()).add(f.id)
        if re.search(r"(?i)\b(?:said|told|testified|wrote|recalled|conceded|described|admitted|asked)\b", blob) and \
                re.search(r"(?i)\b(?:he|she|mr|mrs|ms)\b", blob):
            quotes.add(f.id)
        for w in K.norm_words(blob):
            if w in PERSON_ROLES:
                roles.add(w)
    return {"people": {k: sorted(v) for k, v in people.items()}, "quotes": sorted(quotes), "roles": sorted(roles)}


def material_gaps(pm: dict, *, min_people: int = 3, min_quotes: int = 2) -> list[str]:
    gaps = []
    named = [n for n, ids in pm["people"].items()]
    if len(named) < min_people:
        gaps.append(f"only {len(named)} named people in the facts (want {min_people}+): {', '.join(named) or 'none'}")
    if len(pm["quotes"]) < min_quotes:
        gaps.append(f"only {len(pm['quotes'])} facts carry a person's own words (want {min_quotes}+)")
    return gaps


def institutional(name: str) -> bool:
    """A protagonist name that is an institution, not a person ('New York Stock Exchange', 'Ira Haupt & Co.')."""
    ws = [re.sub(r"[^a-z&]", "", w.lower()) for w in name.split()]
    return bool(set(ws) & INSTITUTION_HEADS) or "&" in name or bool(re.search(r"(?i)\b(?:inc|ltd|llc|plc|corp)\b", name))


def brief_block(fs, *, people_hint: list[str] | None = None) -> str:
    """The fact-sheet side for prompts: the most vivid material, the contrast and mechanism candidates, the values
    to make canonical and the look-alike entities. '' when there is nothing to say."""
    L = []
    sal = salience(fs)
    if sal:
        L += ["MOST VIVID MATERIAL IN THE RECORD (from the facts and their supporting quotes; use these first, and say "
              "a strong primary phrase verbatim):"] + [s.line() for s in sal]
    cs = contrasts(fs)
    if cs:
        L += ["", "STARKEST CONTRASTS (the first one belongs in the first ~150 words):"] + [f"- {c.line()}" for c in cs]
    ms = mechanisms(fs)
    if ms:
        L += ["", "MOST VISUAL MECHANISMS (show one in the first ~150 words; a secondary source is said with "
              "attribution, 'later accounts say', never demoted to a list or the back half):"]
        L += [f"- {fid} ({', '.join(ws[:6])}): {t[:200]}" for fid, ws, t in ms]
    vc = value_conflicts(fs)
    if vc:
        L += ["", "VALUES THAT DISAGREE (pick ONE canonical value per quantity and say only it; if the choice matters, "
              "say once that accounts differ):"]
        L += [f"- {h}: " + "; ".join(f"{fmt_money(v)} [{fid}]" for v, fid in vals) for h, vals in vc]
    if getattr(fs, "conflicts", None):
        L += ["", "CONFLICTS THE RESEARCH FOUND:"] + [f"- {c[:300]}" for c in fs.conflicts]
    la = lookalikes(" ".join(f"{f.text} {getattr(f, 'quote', '')} {f.source}" for f in _fact_rows(fs)))
    if la:
        L += ["", "LOOK-ALIKE ENTITIES (give each a fixed, distinct label and use it every time; never a bare "
              "'the " + next(iter(la)) + "'):"]
        L += [f"- {h}: " + ", ".join(sorted(q)) for h, q in la.items()]
    return "\n".join(L)


# ---------------------------------------------------------------- the design and the facts as check inputs

# Measured on the gold pairs (studio.flywheel: 30 judged + 27 built; mine.table(items, rules=SHAPE_RULES); the
# table is in docs/STORY_ENGINE.md, "Story shape"). A rule may veto only with 10+ decisive votes and a 95% lower
# bound of 0.70 or more; the rest are advice, ordered here by agreement (the author's notes are capped).
VETO = frozenset({"repetition"})                     # 11 of 11 agree (95% CI 74-100%)
RANK = {"repetition": 0, "ending": 1,                # 7 of 8 (53-98%)
        "cold_open": 2,                              # 10 of 13 (50-92%)
        "figure_conflict": 3, "tease": 4,            # 4 of 4, 2 of 2: too few votes to say more
        "opening_contrast": 5, "opening_mechanism": 5,  # 9 of 14 (39-84%) on the plain-text fallback
        "recap": 6,                                  # 6 of 10 (31-83%)
        "entity_label": 7, "spine": 7,               # never fire on the gold (no institution story there): untested
        "new_figures": 9}                            # 10 of 18 (34-75%): chance; prompt guidance, last in the notes


def parse_contrast(text: str) -> tuple[float, float] | None:
    vals = [m["value"] for m in digit_money(text)]
    for s in K.sentences(text) or [text]:
        vals += [m["value"] for m in money_figures(s)]
    vals = sorted({v for v in vals if v > 0})
    return (vals[-1], vals[0]) if len(vals) >= 2 and vals[-1] / vals[0] >= 2 else None


GENERIC_ACTS = {"moved", "moving", "count", "counted", "filled", "carried", "printed", "stamped", "inspector",
                "inspectors", "tank", "tanks"}


def distinctive_words(fs, words: list[str], max_facts: int = 2) -> list[str]:
    """The mechanism words few facts use ('pipes', 'compartments', 'water'), not the ones every fact uses ('tanks')
    or plain verbs any open says ('counted')."""
    rows = [K.content_words(f"{f.text} {f.quote}".replace("-", " ")) for f in _fact_rows(fs)]
    return [w for w in words if w not in GENERIC_ACTS and sum(w in r for r in rows) <= max_facts]


def inputs(arch=None, fs=None) -> dict:
    """check() keyword arguments from the design and the fact sheet: who is a person and who an institution, the
    contrast the open must set side by side, the mechanism words it must say, and the facts' entity names."""
    people, inst = [], []
    for c in (arch.characters if arch is not None else []):
        (inst if institutional(c.name) else people).extend([c.name, *c.aliases])
    contrast = parse_contrast(arch.contrast) if arch is not None and getattr(arch, "contrast", "") else None
    mech = [w.lower() for w in (getattr(arch, "mechanism_words", []) or [])] if arch is not None else []
    facts_text = ""
    if fs is not None and fs.facts:
        if contrast is None:
            cs = contrasts(fs, 1)
            contrast = (cs[0].big, cs[0].small) if cs else None
        if not mech:
            ms = mechanisms(fs, 1)
            mech = distinctive_words(fs, ms[0][1])[:4] if ms else []
        facts_text = " ".join(f"{f.text} {f.quote}" for f in _fact_rows(fs))
        if not people:
            pm = protagonist_material(fs)
            people = list(pm["people"])
    return {"people": [p for p in people if p], "institutions": [i for i in inst if i], "contrast": contrast,
            "mechanism": mech, "facts_text": facts_text}
