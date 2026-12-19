"""Step 2 of VISUAL_AUDIT §4.2: what each unit is about, from deterministic matchers (every field cites the words
it came from). An optional, cached model pass (`llm.py`) adds short on-screen labels and the abstraction and
purpose where the rules are unsure; the plan is valid without it.

| field         | matcher                                                                                   |
|---------------|-------------------------------------------------------------------------------------------|
| figures       | `cut_qc.spoken_numbers` on the unit's words; sign from "fell/down/declined"; display form   |
| entities      | the episode's proper names (people, organisations, places) said in the unit                 |
| names_list    | >= 3 parallel proper names said as a list ("Goldman Sachs, Morgan Stanley and Barclays")    |
| quote         | the best evidence passage: READ (a verbatim run of >= 4 content words) or paraphrased       |
| mechanism     | the diagram state this unit fires: the author's cue, else the state's element named with    |
|               | one of its verbs, in the paragraphs the beat sheet put it in, in state order                |
| mentions      | diagram elements named (aliases), for punch-ins                                              |
| abstraction   | mechanism / magnitude / concrete / consequence / emotion / time                              |
"""
from __future__ import annotations

import difflib
import re

from ..editorial.cut_qc import spoken_numbers
from .inputs import norm
from .model import DatedEvent, Entity, Evidence, Figure, Inputs, Intent, MechEvent, QuoteMatch, Unit

DOWN = {"fell", "down", "declined", "dropped", "lost", "cut", "minus", "shrank", "halved", "lower", "fewer"}
STOP = set("""a an the of and or to in on at for by with from as is are was were be been it its this that these
those his her their our your you we they he she them than then so but not no all any per into over under up down
out off about after before more most less very just also only same such each other had has have do did does what
which who whom whose there here""".split())
# words that say nothing about what a picture shows (numbers, money words, fillers): never a picture match
VAGUE = set("""one two three four five six seven eight nine ten eleven twelve twenty thirty forty fifty sixty seventy
eighty ninety hundred thousand million billion trillion percent dollar dollars cent cents first second third last
nearly almost about around good back still even never ever really well like way make made got get new old time
said says say thing things something every much many""".split())
FEEL = {"scares", "worry", "fear", "asleep", "wreckage", "pawned", "pawnshop", "loud", "boast", "trust", "hint"}
TIME = {"day", "days", "month", "months", "year", "years", "summer", "spring", "july", "june", "may", "april",
        "march", "september", "early", "later", "clock", "minute", "minutes"}


def _content(tokens: list[str]) -> list[str]:
    return [t for t in tokens if len(t) >= 3 and t not in STOP]


# ---------------------------------------------------------------- figures

def _display(value: float, unit: str, scale: float) -> tuple[str, str, int, float, str]:
    """(prefix, suffix, decimals, display value, text) for a spoken figure."""
    v = abs(value)
    if unit == "$":
        if scale >= 1e9 or v >= 1e9:
            x, suf = v / 1e9, "B"
        elif scale >= 1e6 or v >= 1e6:
            x, suf = v / 1e6, "M"
        else:
            x, suf = v, ""
        dec = 0 if float(x).is_integer() else (1 if round(x, 1) == round(x, 2) else 2)
        return "$", suf, dec, x, f"${x:,.{dec}f}{suf}"
    if unit == "%":
        dec = 0 if float(v).is_integer() else 1
        return "", "%", dec, v, f"{v:.{dec}f}%"
    if unit == "¢":
        return "", "¢", 0, v, f"{v:g}¢"
    dec = 0 if float(v).is_integer() else 1
    return "", "", dec, v, f"{v:,.{dec}f}"


_MONEY = re.compile(r"\$\s?([\d,.]+)\s*(billion|million|thousand|[BMK]\b)?", re.I)
_SCALE = {"billion": 1e9, "b": 1e9, "million": 1e6, "m": 1e6, "thousand": 1e3, "k": 1e3}


def display_money(display: str) -> list[float]:
    """Dollar amounts written in the display script ("$11.5 billion" -> 11.5e9)."""
    out = []
    for m in _MONEY.finditer(display or ""):
        try:
            v = float(m.group(1).replace(",", "").rstrip("."))
        except ValueError:
            continue
        out.append(v * _SCALE.get((m.group(2) or "").lower(), 1.0))
    return out


def figures_of(words, i0: int, i1: int, display: str = "") -> list[Figure]:
    """Spoken figures in words[i0:i1]. A figure said without its unit ("eleven and a half billion") takes the
    unit the display script writes for it ("$11.5 billion")."""
    seg = words[i0:i1]
    money = display_money(display)
    out = []
    for sp in spoken_numbers(seg):
        if sp.year:
            continue
        unit = sp.unit
        if not unit and sp.scale >= 1e6 and any(abs(m - abs(sp.value)) <= 0.02 * abs(sp.value) for m in money):
            unit = "$"
        pre, suf, dec, x, disp = _display(sp.value, unit, sp.scale)
        k = next((j for j, (w, a, _) in enumerate(seg) if abs(a - sp.start) < 1e-3), 0)
        before = {norm(w) for w, _, _ in seg[max(0, k - 4):k]}
        sign = -1 if before & DOWN and unit == "%" else 1
        scale = abs(sp.value) / abs(x) if x else 1.0   # so that value * scale is the amount itself
        out.append(Figure(value=sign * x, unit=unit, scale=scale, prefix=pre, suffix=suf, decimals=dec,
                          display=("−" if sign < 0 else "") + disp, spoken=sp.text, t0=sp.start, t1=sp.end))
    return out


def is_key_figure(f: Figure) -> bool:
    """A figure worth a card: money, a percentage or cents (not a bare count like "one" or "twelve")."""
    return f.unit in ("$", "%", "¢") and f.magnitude > 0


# ---------------------------------------------------------------- quotes

def _qtokens(q: str) -> list[tuple[str, int, int]]:
    return [(norm(m.group(0)), m.start(), m.end()) for m in re.finditer(r"[\w$%.¢'’]+", q) if norm(m.group(0))]


def match_quote(ev: Evidence, words, i0: int, i1: int) -> QuoteMatch | None:
    """How much of the passage the narration says in [i0, i1): a verbatim read (a run of >= 4 content words in the
    passage's order) or a paraphrase (shared content words). Returns the spoken span and the highlight."""
    qt = _qtokens(ev.quote)
    q = [t for t, _, _ in qt]
    s = [norm(w) for w, _, _ in words[i0:i1]]
    if not q or not s:
        return None
    from ..editorial.cut_qc import number_matches, screen_numbers
    said_figs = [sp for sp in spoken_numbers(words[i0:i1]) if not sp.year]
    sm = difflib.SequenceMatcher(None, q, s, autojunk=False)
    blocks = [b for b in sm.get_matching_blocks() if b.size]
    best = max(blocks, key=lambda b: len(_content(q[b.a:b.a + b.size])), default=None)
    qc = _content(q)
    run = len(_content(q[best.a:best.a + best.size])) if best else 0
    if best and run >= 4 and (run >= 0.6 * len(qc) or run >= 6):
        a, b = qt[best.a][1], qt[best.a + best.size - 1][2]
        t0 = words[i0 + best.b][1]
        t1 = words[i0 + best.b + best.size - 1][2]
        return QuoteMatch(ev.id, round(run / max(1, len(qc)), 2), True, t0, t1, ev.quote[a:b].strip(" ,;:"))
    shared = set(qc) & set(_content(s))
    # a figure the narration says that the passage prints ("forty million dollars" / "$40 million"): the
    # highlight goes on the printed figure and the words after it
    fig_hit = None
    for m in re.finditer(r"[~$]?[\d][\d,.]*\s*(?:%|¢|billion|million|thousand|per)?", ev.quote):
        cands = screen_numbers(m.group(0))
        sp = next((x for x in said_figs if cands and number_matches(x, cands)), None)
        if sp is not None:
            fig_hit = (m.start(), sp)
            break
    if fig_hit is not None:
        a = fig_hit[0]
        tail = re.match(r"\S+(?:\s+\S+){0,3}", ev.quote[a:])
        hl = tail.group(0).strip(" ,;:") if tail else ev.quote[a:a + 20]
        sim = (len(shared) + 2) / max(1, len(set(qc)))
        return QuoteMatch(ev.id, round(min(sim, 0.79), 2), False, fig_hit[1].start, fig_hit[1].end, hl)
    if len(shared) < 2:
        return None
    sim = len(shared) / max(1, len(set(qc)))
    # the highlight: the shortest run of the passage holding the shared words that is <= 6 tokens
    pos = [k for k, t in enumerate(q) if t in shared]
    lo, hi = pos[0], pos[0]
    for k in pos[1:]:
        if k - lo <= 5:
            hi = k
    a, b = qt[lo][1], qt[hi][2]
    said = [i0 + j for j, t in enumerate(s) if t in shared]
    return QuoteMatch(ev.id, round(sim, 2), False, words[said[0]][1], words[said[-1]][2], ev.quote[a:b].strip(" ,;:"))


# ---------------------------------------------------------------- names and entities

_NAME = r"[A-Z][\w&’'.-]*(?:\s+[A-Z][\w&’'.-]*)*"


def names_list(text: str) -> list[str]:
    m = re.search(rf"({_NAME})((?:,\s*{_NAME})+),?\s+and\s+({_NAME})", text)
    if not m:
        return []
    names = [m.group(1)] + [x.strip() for x in m.group(2).split(",") if x.strip()] + [m.group(3)]
    return names if len(names) >= 3 else []


PLACE = re.compile(r"Islands?\b|Cayman|California|Chicago|Town\b|City\b|County\b|Street\b")


def entities_in(text: str, t0: float, names: list[str], people: set[str]) -> list[Entity]:
    """Proper names said in `text`. A person is a name a portrait in the library carries; a two-word person is
    also mentioned by surname alone ("Kirby")."""
    out = []
    low = text.lower()
    for n in names:
        hit = n.lower() in low
        if not hit and n in people and len(n.split()) >= 2:
            hit = re.search(rf"\b{re.escape(n.split()[-1].lower())}\b", low) is not None
        if hit:
            kind = "person" if n in people else ("place" if PLACE.search(n) else "org")
            out.append(Entity(n, kind, t0))
    return out


# ---------------------------------------------------------------- the diagram

def _alias_hits(text_tokens: list[tuple[str, float]], alias: str) -> float | None:
    parts = [norm(x) for x in re.split(r"[\s\-]+", alias) if norm(x)]
    n = len(parts)
    for k in range(len(text_tokens) - n + 1):
        if [t for t, _ in text_tokens[k:k + n]] == parts:
            return text_tokens[k][1]
    return None


def element_mentions(inp: Inputs, u: Unit) -> list[tuple[str, float, str]]:
    if inp.diagram is None:
        return []
    toks = [(norm(w), a) for w, a, _ in inp.words[u.i0:u.i1]]
    out = []
    for eid, el in inp.diagram.elements.items():
        for al in el.aliases:
            t = _alias_hits(toks, al)
            if t is not None:
                out.append((eid, t, al))
                break
    return sorted(out, key=lambda x: x[1])


def _state_element(st) -> str:
    """The element a state is about when the line names none: the first it adds, else its accent. A state that adds
    nothing (a change of emphasis, a `set` on what is already there) may have neither: ''."""
    return st.adds[0] if st.adds else (st.accent or "")


def assign_mechanisms(inp: Inputs, units: list[Unit]) -> None:
    """Place each diagram state on ONE unit, in order: the author's cue when the script has one (the first after the
    previous state's), else the FIRST unit
    in the state's paragraphs (>= 10 s after the previous state) that says one of the state's verbs or names one of
    its new (non-deferred) elements. A deferrable part (the outlet's reversal, the ownership line) lands later, on
    the word that names it, if that comes >= 6 s after the change."""
    dm = inp.diagram
    if dm is None:
        return
    cue = {s.id: s for s in inp.sentences if s.spine_cue}
    prev_t = -1e9
    for st in dm.states:
        deferred_el = {e for e, d in dm.elements.items() if d.part in st.deferrable}
        # an author's cue counts in story order only: a state cued twice (a cold open's flash-forward, then its place
        # in the body) lands on the cue after the previous state's, or the diagram is built from a later state and
        # its earlier ones can never play (the planner never steps a diagram backward)
        cued = [u for u in units if any(cue.get(sid) and cue[sid].spine_cue == st.id for sid in u.sentences)
                and u.t0 > prev_t and u.intent.mechanism is None]
        pool = cued or [u for u in units if (not st.paras or u.para in st.paras) and u.t0 >= prev_t + 10.0
                        and u.intent.mechanism is None]
        pick = None
        for u in pool:
            low = " " + " ".join(norm(w) for w in u.text.split()) + " "
            ms = [m for m in u.intent.mentions if m[0] in st.adds and m[0] not in deferred_el]
            verb = next((v for v in st.verbs if f" {' '.join(norm(x) for x in v.split())} " in low), None)
            if cued:
                sw = next((cue[sid].spine_word for sid in u.sentences if sid in cue and cue[sid].spine_word), "")
                t = next((a for w, a, _ in inp.words[u.i0:u.i1] if sw and norm(w) == norm(sw.split()[0])), None)
                el = ms[0][0] if ms else _state_element(st)
                pick = (u, el, sw or (ms[0][2] if ms else ""), t if t is not None else (ms[0][1] if ms else u.t0))
                break
            if verb:
                vt = next((a for w, a, _ in inp.words[u.i0:u.i1] if norm(w) == norm(verb.split()[0])), u.t0)
                el = ms[0][0] if ms else _state_element(st)
                pick = (u, el, verb, vt) if not ms or ms[0][1] >= vt else (u, ms[0][0], ms[0][2], ms[0][1])
                break
            if ms:
                pick = (u, ms[0][0], ms[0][2], ms[0][1])
                break
        if pick is None:
            continue
        u, el, word, t = pick
        u.intent.mechanism = MechEvent(st.id, el, word, t, "directed" if cued else "matched")
        prev_t = u.t0
        for el_id in sorted(deferred_el):
            part = dm.elements[el_id].part
            for v in units:
                if v.idx < u.idx or v.intent.mechanism is not None and v is not u:
                    continue
                if st.paras and v.para not in st.paras + [u.para]:
                    continue
                hit = next((m for m in v.intent.mentions if m[0] == el_id and m[1] - t >= 6.0), None)
                if hit is None:
                    continue
                if v is u:
                    break  # said in the change unit itself: no hold-back
                v.intent.mechanism = MechEvent(st.id, el_id, hit[2], hit[1], "reveal")
                v.intent.notes.append(f"reveal:{part}")
                u.intent.notes.append(f"hide:{part}")
                break


# ---------------------------------------------------------------- the whole pass

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]
_DATE = re.compile(r"\b(?:(?:the )?(?:\d{1,2}(?:st|nd|rd|th)? of )?(?P<m>" + "|".join(MONTHS) + r")(?: \d{1,2})?,? ?"
                   r"(?P<y1>(?:19|20)\d{2})?|(?:in |of )(?P<y2>(?:19|20)\d{2}))\b")
_DATE_LEAD = re.compile(r"^(?:on|in|at|by|that|the|next|end|of|and|,|\s)+", re.I)


def dated_events(inp: Inputs) -> list[tuple[str, DatedEvent]]:
    """(sentence id, event) for every sentence whose display text dates what it says (one event a sentence). A month
    without a year takes the year of the last month-and-year date ("That September" -> 2020; "The next March" ->
    the year after); a bare year ("earned in 2019") dates its own sentence but not the story's clock."""
    out = []
    year = None
    cut = re.compile(r"[,;:]|\.(?:\s|$)|\band\b|\bbut\b|\bpart\b|\bwhich\b")
    tail_stop = {"of", "the", "a", "an", "to", "in", "on", "at", "by", "for", "and", "its", "his", "her", "their"}
    for s in inp.sentences:
        d = s.display
        for m in _DATE.finditer(d):
            mon, y = m.group("m"), m.group("y1") or m.group("y2")
            if mon is None and y is None:
                continue
            if mon and y:
                year = int(y)
                yy = year
            elif mon:
                if year is None:
                    continue
                if re.search(r"next\s+$", d[:m.start()][-10:], re.I):
                    year += 1
                yy = year
            else:
                yy = int(y)
            date = f"{mon} {yy}" if mon else str(yy)
            rest = cut.split(d[m.end():].strip(" ,"))[0].strip()
            head = cut.split(_DATE_LEAD.sub("", d[:m.start()]).strip(" ,"))[-1].strip()
            head = _DATE_LEAD.sub("", head)
            clause = head if len(head.split()) >= 3 else rest
            words = clause.split()[:7]
            while words and (norm(words[-1]) in tail_stop or norm(words[-1]) in VAGUE):
                words.pop()
            if len(words) < 2:
                continue
            label = " ".join(words).rstrip(",.")
            key = norm(mon or "") or None
            t = next((a for w, a, _ in inp.words[s.i0:s.i1] if key and norm(w) == key), None)
            if t is None:
                t = next((a for w, a, _ in inp.words[s.i0:s.i1] if norm(w) in ("nineteen", "twenty", "two")), s.t0)
            out.append((s.id, DatedEvent(date=date, label=label[0].upper() + label[1:], t=t)))
            break
    for k, (_, e) in enumerate(out):
        e.order = k
    return out


def extract(inp: Inputs, units: list[Unit]) -> None:
    W = inp.words
    names = inp.characters
    people = {p for a in inp.assets if a.kind == "portrait" for p in a.people}
    names = sorted(set(names) | people, key=lambda x: (-len(x), x))
    sent = {s.id: s for s in inp.sentences}
    events = dated_events(inp)
    inp._dated = events   # the timeline candidates read the same objects (labels refined once, seen everywhere)
    for u in units:
        it = u.intent
        it.dates = [e for sid, e in events if u.t0 - 0.05 <= e.t < u.t1]
        disp = " ".join(sent[x].display for x in u.sentences if x in sent)
        it.figures = figures_of(W, u.i0, u.i1, disp)
        it.entities = entities_in(u.text if u.display == u.text else u.display, u.t0, names, people)
        said = {norm(w) for w in u.text.split()}
        it.names_list = [n for n in names_list(disp)] if all(norm(n.split()[0]) in said for n in names_list(disp)) else []
        it.mentions = element_mentions(inp, u)
        it.question = "?" in u.display
        low = f" {u.text.lower()} "
        it.you = any(f" {w} " in low for w in ("you", "your", "you're"))
        best = None
        for ev in inp.evidence:
            # a passage belongs to the paragraphs its facts cite, or is READ verbatim anywhere
            m = match_quote(ev, W, u.i0, u.i1)
            if m is None:
                continue
            near = not ev.paras or u.para in ev.paras
            if not (m.verbatim or (near and m.sim >= 0.34)):
                continue
            score = m.sim + (1.0 if m.verbatim else 0.0) + (0.2 if near else 0) + (0.1 if ev.capture else 0)
            if best is None or score > best[0]:
                best = (score, m)
        it.quote = best[1] if best else None
        toks = set(norm(w) for w in u.text.split())
        if it.mentions and any(v in low for st in (inp.diagram.states if inp.diagram else []) for v in st.verbs):
            it.abstraction = "mechanism"
        elif any(f.unit in ("$", "%", "¢") for f in it.figures):
            it.abstraction = "magnitude"
        elif it.entities:
            it.abstraction = "concrete"
        elif toks & FEEL or it.you:
            it.abstraction = "emotion" if toks & FEEL else "consequence"
        elif toks & TIME:
            it.abstraction = "time"
        else:
            it.abstraction = "consequence"
        it.purpose = {"hook": "question" if it.question else "establish", "setup": "establish", "evidence": "evidence",
                      "reveal": "reveal", "turn": "reveal", "payoff": "payoff", "callback": "payoff"}.get(u.role, "explain")
        if it.quote and it.quote.verbatim:
            it.purpose = "evidence"
        it.energy = {"hook": "high", "reveal": "hold", "turn": "hold", "payoff": "hold"}.get(u.role, "normal")
    assign_mechanisms(inp, units)
