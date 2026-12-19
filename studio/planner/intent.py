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
from dataclasses import replace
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


def _joined_amounts(seg, sps: list, money: list[float]) -> list:
    """An amount said in parts with commas the speech parser stops at: "two hundred and thirty three thousand, five
    hundred and nine dollars, and ninety three cents" is $233,509.93 when the display script writes that amount
    (ep02 u038: it read 233,000, $509 and 93 cents, three wrong figures)."""
    from ..editorial.cut_qc import SpokenNumber
    sps = sorted(sps, key=lambda x: x.start)
    out, k = [], 0
    while k < len(sps):
        a = sps[k]
        run, total = [a], a.value
        j = k + 1
        while j < len(sps) and not run[-1].year:
            b = sps[j]
            gap = [w for w, s0, _ in seg if run[-1].end - 1e-6 < s0 < b.start - 1e-6]
            if any(norm(w) not in ("and",) for w in gap) or b.year:
                break
            if b.unit == "\u00a2" and b.value < 100:
                nxt = total + b.value / 100
            elif not run[-1].unit and total >= 1000 and total % 1000 == 0 and b.value < 1000 and b.unit in ("", "$"):
                nxt = total + b.value
            else:
                break
            run.append(b)
            total = nxt
            j += 1
        # the display's amount (a line may stop before the cents: "... nine dollars, and | ninety three cents")
        m = next((m for m in money if -0.005 < m - total < (1.0 if run[-1].unit != "\u00a2" else 0.005)), None)
        if len(run) > 1 and m is not None:
            out.append(SpokenNumber(value=m, unit="$", scale=1.0, year=False, start=a.start, end=run[-1].end,
                                    text=" ".join(x.text for x in run)))
            k = j
            continue
        out.append(a)
        k += 1
    return out


_FRACTION = {"quarter": 0.25, "half": 0.5, "third": 1 / 3}


def _fractions(seg, money: list[float]) -> list:
    """"a quarter of a million dollars", "half a billion": a fraction of a scale word, which the speech parser does not
    read as a number (ep02 u007: the line had no figure, and the film's price fell to a sentence-long title card)."""
    from ..editorial.cut_qc import SpokenNumber
    toks = [(norm(w), s0, e0) for w, s0, e0 in seg]
    out = []
    for i, (t, s0, _) in enumerate(toks):
        if t == "a" and i + 1 < len(toks) and toks[i + 1][0] in ("million", "billion") and \
                not (i > 0 and toks[i - 1][0] in set(_FRACTION) | {"of"}):
            # "more than a million dollars a year" (ep02 u061): one million, said with an article
            n_end, scale_w = i + 1, toks[i + 1][0]
            value = 1e6 if scale_w == "million" else 1e9
            dollars = n_end + 1 < len(toks) and toks[n_end + 1][0] in ("dollars", "dollar")
            end = toks[n_end + 1][2] if dollars else toks[n_end][2]
            unit = "$" if dollars or any(abs(m - value) <= 0.02 * value for m in money) else ""
            said = " ".join(w for w, _, _ in seg[i:(n_end + 2 if dollars else n_end + 1)])
            out.append(SpokenNumber(value=value, unit=unit, scale=value, year=False, start=s0, end=end,
                                    text=re.sub(r"[^\w]+$", "", said)))
            continue
        if t not in _FRACTION:
            continue
        rest = [x[0] for x in toks[i + 1:i + 4]]
        if rest[:2] == ["of", "a"] and len(rest) > 2 and rest[2] in ("million", "billion"):
            n_end, scale_w = i + 3, rest[2]
        elif t == "half" and rest[:2] == ["a", "million"] or t == "half" and rest[:2] == ["a", "billion"]:
            n_end, scale_w = i + 2, rest[1]
        else:
            continue
        start = toks[i - 1][1] if i > 0 and toks[i - 1][0] in ("a", "one") else s0
        value = _FRACTION[t] * (1e6 if scale_w == "million" else 1e9)
        dollars = n_end + 1 < len(toks) and toks[n_end + 1][0] in ("dollars", "dollar")
        end = toks[n_end + 1][2] if dollars else toks[n_end][2]
        unit = "$" if dollars or any(abs(m - value) <= 0.02 * value for m in money) else ""
        said = " ".join(w for w, _, _ in seg[i - (1 if start != s0 else 0):(n_end + 2 if dollars else n_end + 1)])
        # scale 1: the card writes the amount out ("$250,000"), not "$0.25M"
        out.append(SpokenNumber(value=value, unit=unit, scale=1.0, year=False, start=start, end=end,
                                text=re.sub(r"[^\w]+$", "", said)))
    return out


def figures_of(words, i0: int, i1: int, display: str = "") -> list[Figure]:
    """Spoken figures in words[i0:i1]. A figure said without its unit ("eleven and a half billion") takes the
    unit the display script writes for it ("$11.5 billion")."""
    seg = words[i0:i1]
    money = display_money(display)
    out = []
    for sp in sorted(_joined_amounts(seg, spoken_numbers(seg), money) + _fractions(seg, money), key=lambda x: x.start):
        if sp.year:
            continue
        k = next((j for j, (w, a, _) in enumerate(seg) if abs(a - sp.start) < 1e-3), 0)
        if k >= 1 and norm(seg[k - 1][0]) in ("hundred", "and") and \
                "hundred" in {norm(w) for w, _, _ in seg[max(0, k - 2):k]}:
            # "another hundred and fifty thousand" read as 50,000 (ep02 u025, its display "$150,000"): the hundred the
            # reader left off is taken back only where the display script writes the whole amount, else no figure
            whole = next((m for m in money for e in (0, 3, 6, 9) if abs(m - (abs(sp.value) + 100 * 10 ** e)) < 0.5
                          and 100 * 10 ** e > abs(sp.value)), None)
            if whole is None:
                continue
            h = next(j for j in range(max(0, k - 2), k) if norm(seg[j][0]) == "hundred")
            sp = replace(sp, value=whole, unit=sp.unit or "$", start=seg[h][1],
                         text=" ".join(w for w, _, _ in seg[h:k]) + " " + sp.text)
        unit = sp.unit
        if not unit and (sp.scale >= 1e3 or abs(sp.value) >= 1e3) and \
                any(abs(m - abs(sp.value)) <= 0.02 * abs(sp.value) for m in money):
            unit = "$"   # "about fifteen thousand a year" the display writes "$15,000" (ep02 u056)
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


_HL_STOP = {"the", "a", "an", "of", "to", "in", "on", "at", "for", "by", "with", "from", "and", "or", "but", "that",
            "which", "who", "was", "were", "is", "are", "had", "has", "its", "his", "her", "their", "some", "as"}


def figure_highlight(quote: str, a: int, max_words: int = 5) -> str:
    """The highlight on a printed figure: the figure and the words that finish its phrase ("20 times its net
    capital", "51 financial institutions"), never across a comma, a closing quote or a new clause, never ending
    on "the" / "and that" ("$4million and that some", salad_back u105)."""
    mon = re.search(r"\b(?:" + "|".join(MONTHS) + r")\.?\s+$", quote[:a])
    if mon:   # a day of a month: the date is the phrase ("November 14, 1963", not "14")
        d = re.match(r"\d{1,2}(?:,?\s+\d{4})?", quote[a:])
        if d:
            return quote[mon.start():a + d.end()]
    seg = re.split(r"[;:”\"()]|,\s|\.\s|\.$|\s(?:and|but|which|that|while)\s", quote[a:], maxsplit=1)[0]
    ws = seg.split()[:max_words]
    while len(ws) > 1 and norm(ws[-1]) in _HL_STOP:
        ws.pop()
    hl = " ".join(ws).strip(" ,;:.”\"")
    return hl if hl and hl in quote else quote[a:a + 20].strip()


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
        hl = figure_highlight(ev.quote, fig_hit[0])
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


_BIND_STOP = {"the", "a", "an", "and", "its", "his", "her", "their", "was", "were", "is", "are", "oil", "stored",
              "kept", "held", "located", "based", "money", "said", "that", "this", "these", "those", "some"}
_BINDINGS: dict[int, dict[str, list[str]]] = {}


def story_bindings(inp: Inputs) -> dict[str, list[str]]:
    """Nouns the story binds to a diagram actor that its aliases do not name (cached per Inputs), from the facts:
    - a place drawn as a container takes what the facts keep in it ("the oil tanks at Bayonne" -> bayonne: "tanks");
    - a stamp's word goes to the actor the facts say it happened to ("Ira Haupt & Co. was suspended by the
      Exchange" -> haupt: "suspended"), so a line saying "a suspended firm" can light Haupt.
    Used for spotlights only: element_mentions (and the states' mechanisms) never see these."""
    key = id(inp)
    if key in _BINDINGS:
        return _BINDINGS[key]
    out: dict[str, list[str]] = {}
    dm = inp.diagram
    if dm is None or not dm.spec:
        _BINDINGS[key] = out
        return out
    els = {e["id"]: e for e in dm.spec.get("elements") or []}
    claims = [f.claim or "" for f in inp.facts]
    for eid, e in els.items():
        if e.get("kind") == "container" and e.get("label"):
            place = re.escape(str(e["label"]).title())
            for c in claims:
                for m in re.finditer(r"\b([a-z]{4,})\s+(?:at|in)\s+" + place + r"\b", c):
                    w = m.group(1).lower()
                    if w not in _BIND_STOP and w.endswith("s"):
                        out.setdefault(eid, []).append(w)
        if e.get("kind") == "stamp" and e.get("text"):
            word = str(e["text"]).lower()
            tokens = [(x, dm.elements[x].aliases) for x, ee in els.items()
                      if ee.get("kind") == "token" and x in dm.elements and dm.elements[x].spot]
            for c in claims:
                m = re.search(r"\b(?:was|were|had been)\s+" + re.escape(word) + r"\b", c, re.I)
                if not m:
                    continue
                subj = c[:m.start()].lower()
                first = min(((subj.find(a), x) for x, al in tokens for a in al if len(a) >= 4 and a in subj),
                            default=None)
                if first is not None:
                    out.setdefault(first[1], []).append(word)
                    break
        # a token drawn as a stock glyph stands for what that glyph pictures: the seat glyphs are the seats owed,
        # the card the pass, the chips the miles (ep02's Forever Scale names none of them in a label, so "the
        # passes", "every seat", "thirty million miles" lit nothing and fell to type cards)
        words = GLYPH_WORDS.get(str(e.get("glyph") or ""), ())
        if e.get("kind") in ("token", "flow") and words:
            taken = {a for x, el in dm.elements.items() if x != eid for a in el.aliases}
            out.setdefault(eid, []).extend(w for w in words if w not in taken)
    out = {k: list(dict.fromkeys(v)) for k, v in out.items() if v}
    _BINDINGS[key] = out
    return out


# what a stock glyph of the spine kit pictures, as the narration says it (studio/planner/intent.story_bindings)
GLYPH_WORDS: dict[str, tuple[str, ...]] = {
    "seat": ("seat", "seats", "ticket", "tickets"),
    "card": ("pass", "passes", "card", "cards"),
    "chip": ("miles", "mile", "points"),
    "brick": ("cash",),
    "coin": ("interest",),
    "key": ("lounge", "lounges"),
    "latch": ("paragraph", "clause"),
    "tag": ("price",),
    "lock": (),
    "tank": ("tank", "tanks"),
    "receipt": ("receipt", "receipts"),
}


def bound_mentions(inp: Inputs, u: Unit) -> list[tuple[str, float, str]]:
    """The line's words that name a diagram actor by a noun the story binds to it (story_bindings), as mentions."""
    if inp.diagram is None:
        return []
    toks = [(norm(w), a) for w, a, _ in inp.words[u.i0:u.i1]]
    out = []
    for eid, words in story_bindings(inp).items():
        for w in words:
            t = _alias_hits(toks, w)
            if t is not None:
                out.append((eid, t, w))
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
_DATE = re.compile(r"\b(?:(?:the )?(?:(?P<d2>\d{1,2})(?:st|nd|rd|th)? of )?(?P<m>" + "|".join(MONTHS) +
                   r")(?: (?P<d>\d{1,2})(?!\d))?,? ?"
                   r"(?P<y1>(?:19|20)\d{2})?|(?:in |of )(?P<y2>(?:19|20)\d{2}))\b")
_DATE_LEAD = re.compile(r"^(?:on|in|at|by|that|the|next|end|of|and|,|\s)+", re.I)


_ORD = {w: i for i, w in enumerate("_ first second third fourth fifth sixth seventh eighth ninth tenth eleventh "
                                  "twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth "
                                  "nineteenth twentieth".split()) if i}
_ORD["thirtieth"] = 30
_MON_ABBR = {m: m[:3] for m in MONTHS}
_PRONOUN_HEAD = {"it", "he", "she", "they", "this", "that", "these", "those", "its", "his", "her", "their", "so",
                 "and", "but", "then", "which", "who", "what", "there", "one", "some", "at", "in", "on", "by", "of",
                 "to", "for", "from", "with", "now", "early", "late"}
_WEAK_LABEL_END = {"of", "the", "a", "an", "to", "in", "on", "at", "by", "for", "and", "its", "his", "her", "their",
                   "was", "were", "is", "are", "had", "has", "with", "that", "from", "as", "or"}


def date_text(mon: str | None, day: int | None, year: int) -> str:
    """The on-screen form of a date: 'Nov 20, 1963' with a day, 'November 1963' without, '1972' bare."""
    if mon and day:
        return f"{_MON_ABBR[mon]} {day}, {year}"
    return f"{mon} {year}" if mon else str(year)


def parse_date_text(d: str) -> tuple[int, int, int]:
    """(year, month 0-12, day 0-31) of a date_text() string (the timeline's sort key; a calendar's page)."""
    m = re.match(r"^(?:([A-Za-z]+)\.?\s+)?(?:(\d{1,2}),?\s+)?(\d{4})$", d.strip())
    if not m:
        return (0, 0, 0)
    mon = 0
    if m.group(1):
        mon = next((k for k, x in enumerate(MONTHS, 1) if x.lower().startswith(m.group(1).lower()[:3])), 0)
    return (int(m.group(3)), mon, int(m.group(2) or 0))


class _Year:
    def __init__(self, value: int, start: float):
        self.value, self.start = value, start


_U = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                 "fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_T = {w: 10 * i for i, w in enumerate("_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()) if i > 1}


def _spoken_years(words) -> list[_Year]:
    """Years said in words, never across a comma ("in nineteen seventy-two, one part of it" is 1972, not the 92
    `spoken_numbers` reads across the comma): "nineteen sixty-three", "nineteen oh five", "two thousand and eight"."""
    out = []
    raw = list(words)
    for i, (w, a, _) in enumerate(raw):
        first = norm(w)
        if first not in ("nineteen", "eighteen", "seventeen", "twenty", "two") or re.search(r"[,.;:]$", w):
            continue
        rest = []
        for w2, _, _ in raw[i + 1:i + 4]:
            rest += [p for p in w2.split("-") if norm(p)]
            if re.search(r"[,.;:!?]$", w2):
                break
        r = [norm(x) for x in rest]
        if first == "two" and r[:1] == ["thousand"]:
            k = 1 + (r[1:2] == ["and"])
            v = _U.get(r[k], 0) if k < len(r) else 0
            if k < len(r) and r[k] in _T:
                v = _T[r[k]] + (_U.get(r[k + 1], 0) if k + 1 < len(r) and _U.get(r[k + 1], 99) < 10 else 0)
            if 0 < v < 100:
                out.append(_Year(2000 + v, a))
            continue
        if first == "two":
            continue
        cent = {"nineteen": 1900, "eighteen": 1800, "seventeen": 1700, "twenty": 2000}[first]
        if not r:
            continue
        if r[0] in _T:
            v = _T[r[0]] + (_U[r[1]] if len(r) > 1 and r[1] in _U and 0 < _U[r[1]] < 10 else 0)
        elif r[0] in _U and 10 <= _U[r[0]] <= 19:
            v = _U[r[0]]
        elif r[0] in ("oh", "o") and len(r) > 1 and r[1] in _U and _U[r[1]] < 10:
            v = _U[r[1]]
        else:
            continue
        out.append(_Year(cent + v, a))
    return out


def _spoken_date(words) -> tuple[str | None, int | None, int | None, float, int, int] | None:
    """A date said in words ("November twentieth, nineteen sixty-three", "in nineteen seventy-two", "By November
    fourteenth"): (month, day, year or None, time said, first token, last token) or None. The script a voice reads
    spells its dates out, so the display text has no digits for _DATE to find (salad_back said six dates; the
    timeline saw none)."""
    toks = [(norm(p), a) for w, a, _ in words for p in w.split("-") if norm(p)]
    years = _spoken_years(words)
    low = [t for t, _ in toks]
    mons = {m.lower(): m for m in MONTHS}
    for i, t in enumerate(low):
        if t not in mons:
            continue
        j, day = i + 1, None
        if j < len(low) and low[j] in _ORD:
            day, j = _ORD[low[j]], j + 1
        elif j + 1 < len(low) and low[j] in ("twenty", "thirty") and low[j + 1] in _ORD and _ORD[low[j + 1]] < 10:
            day, j = (20 if low[j] == "twenty" else 30) + _ORD[low[j + 1]], j + 2
        t_after = toks[j][1] if j < len(toks) else 1e9
        yr = next((sp for sp in years if sp.start >= toks[i][1] and
                   sum(1 for _, a in toks[j:] if a < sp.start) <= 1 and sp.start <= t_after + 0.05), None)
        if t in ("may", "march") and day is None and yr is None:
            continue    # "may" the verb, "march" the walk
        if day is None and yr is None and not (i > 0 and low[i - 1] in ("that", "in", "by", "early", "late", "of")):
            continue
        return mons[t], day, int(yr.value) if yr else None, toks[i][1], i, j
    for sp in years:
        k = next((n for n, (_, a) in enumerate(toks) if abs(a - sp.start) < 1e-3), None)
        if k is not None and k > 0 and low[k - 1] in ("in", "by", "of", "since", "until"):
            e = k + 1
            while e < len(low) and (low[e] in _U or low[e] in _T or low[e] in ("thousand", "and", "oh")) and e < k + 5:
                e += 1
            return None, None, int(sp.value), sp.start, k - 1, e
    return None


def _label_from(text: str, limit: int = 44) -> str:
    """A timeline label from a sentence with its date taken out: whole words, a named subject, no dangling end."""
    from .moves import _clip
    text = re.sub(r"\s+", " ", text).strip(" ,.;:\"“”")
    lab = _clip(text, limit).strip(" ,.;:\"“”")
    ws = lab.split()
    while ws and norm(ws[-1]) in _WEAK_LABEL_END:
        ws.pop()
    if len(ws) >= 5 and len(text) > len(" ".join(ws)) + 1 and \
            norm(ws[-2]) in ("while", "when", "after", "before", "until", "as", "because"):
        ws = ws[:-2]        # a clause cut after its conjunction's first word ("... AAirpass while working")
    if len(ws) < 3 or norm(ws[0]) in _PRONOUN_HEAD:
        return ""
    lab = " ".join(ws)
    if limit < 56 and _is_action(ws[-1]) and len(text) > len(lab) + 1:
        # cut right after its verb ("American's parent company filed | for bankruptcy", ep02): a little longer
        longer = _label_from(text, 56)
        if longer and not _is_action(longer.split()[-1]):
            return longer
    # a share cut off before what it is a share of ('the buyer in approximately 90%' + ' of the futures'): longer
    if re.search(r"\d%?$", lab) and re.match(r"\s*of\s", text[len(lab):]):
        more = []
        for w in text.split():
            if len(" ".join(more + [w])) > 60:
                break
            more.append(w)
        while more and norm(more[-1]) in _WEAK_LABEL_END | {"of", "the", "a", "an", "in", "on", "to"}:
            more.pop()
        if len(" ".join(more)) > len(lab) and not re.search(r"\d%?$", more[-1]):
            lab = " ".join(more).strip(" ,.;:")
    return lab[0].upper() + lab[1:]


def _fact_label(inp: Inputs, s, year: int, mon: str | None, day: int | None) -> str:
    """The label the story's own facts give a dated event: the fact (claim or source quote) of this sentence that
    prints the same date, with the date taken out ("Ira Haupt & Co. was suspended")."""
    if mon and day:
        pats = [rf"(?:\b(?:on|by|of)\s+)?{mon[:3]}[a-z]*\.?\s+{day}(?:st|nd|rd|th)?,?\s+{year},?"]
    elif mon:
        pats = [rf"(?:\b(?:in|by|of)\s+)?(?:early\s+|late\s+)?{mon}\s+{year},?"]
    else:
        pats = [rf"(?:\b(?:in|by)\s+)?{year},?"]
    want = set(s.facts)
    best, best_s = "", -1e9
    for f in inp.facts:
        if f.id not in want:
            continue
        for text in [f.claim] + list(f.quotes):
            for p in pats:
                m = re.search(p, text, re.I)
                if not m or re.match(r"\s*by\b", m.group(0), re.I):
                    continue      # "by November 14": what had piled up by then, not what happened that day
                cut = (text[:m.start()] + " " + text[m.end():]).replace(" ,", ",")
                cut = re.sub(r"\s+", " ", cut).strip(" ,\"“”")
                # the subject's own clause: up to ", but ..." / "; ...", without "X reported that"
                cut = re.split(r",\s+(?:but|and|while|which|so)\b|;\s|\s[—–]\s", cut)[0]
                cut = re.sub(r"^(?:\S+\s+){0,6}?(?:reported|reports|said|says|say|described|explained|noted|wrote)"
                             r"\s+(?:that\s+)?", "", cut, count=1)
                lab = _label_from(cut)
                if len(lab.split()) < 5:
                    lab = _label_from(cut, 60) or lab   # a whole short clause beats a three-word stub
                if lab:
                    # a named subject first ("Allied was the buyer ..."), a figure, then length
                    head = next((w for w in cut.split() if lab.split()[0].lower() == w.lower().strip(",.")), "")
                    sc = (2.0 if head[:1].isupper() and head.lower() not in ("the", "a", "an", "this", "that") else 0.0) \
                        + (1.0 if re.search(r"\d", lab) else 0.0) + 0.1 * min(8, len(lab.split()))
                    if sc > best_s:
                        best, best_s = lab, sc
                break
    return best


# what happened on a date: an action in the past tense. A standing fact ("Haupt's capital was about $8 million",
# "Allied was the buyer in approximately 90% of the futures") is true over a span, so a date pinned to it reads as
# if it happened that day: it never goes on a timeline or a calendar.
_ACTION_IRREG = {"sold", "paid", "went", "fell", "broke", "began", "took", "lost", "won", "bought", "struck", "shut",
                 "sent", "led", "ran", "left", "came", "gave", "froze", "rose", "sank", "quit", "hid", "stole", "spent",
                 "lent", "split", "wrote", "brought", "caught", "fled", "found"}
_STATE_PARTICIPLE = {"based", "located", "valued", "estimated", "owned", "connected", "interconnected", "described",
                     "considered", "known", "worth", "listed", "used", "supposed", "believed", "reported", "said",
                     "expected", "related", "involved", "concerned", "implicated", "exposed", "limited", "required",
                     "needed", "allowed", "entitled", "allied"}
_BE = {"was", "were", "is", "are", "had", "has", "have", "been", "be"}


def _is_action(w: str) -> bool:
    w = norm(w)
    if w in _STATE_PARTICIPLE:
        return False
    return w in _ACTION_IRREG or (len(w) > 4 and w.endswith("ed") and not w.endswith("eed"))


PAGE_ONLY = "\x00page"   # a dated line whose clause names nobody: its date is a page, not a timeline row


def _pronoun_led(label: str) -> bool:
    """A label that leads with a pronoun or a contraction of one ("It took ...", "He'd paid ...")."""
    first = re.split(r"['\u2019]", (label.split() or [""])[0])[0]
    return norm(first) in _PRONOUN_HEAD - {"at", "in", "on", "by", "of", "to", "for", "from", "with", "now", "early",
                                           "late", "one", "some", "so", "and", "but", "then"} or \
        norm(first) in ("it", "he", "she", "they", "we", "you", "i")


_SUBJ_PRONOUN = {"it", "he", "she", "they"}


def _named_antecedent(label: str, before: str | None) -> str:
    """The label with its subject pronoun put back as the name the sentence before leads with, when that subject is
    a name ("American sold a second promise that year." + "it launched AAdvantage" -> "American launched
    AAdvantage"); '' when the sentence before leads with no name ("United's first answer was a price tag.")."""
    ws = label.split()
    if not ws or not before or norm(ws[0]) not in _SUBJ_PRONOUN:
        return ""
    # the last name in it that a past-tense action follows ("..., because American sold ...")
    bw = before.replace("\u2019", "'").split()
    subj = ""
    for i in range(len(bw) - 1):
        if not _is_action(bw[i + 1]) or not bw[i][:1].isupper() or bw[i][-1:] in ",;:":
            continue
        j = i
        while j > 0 and bw[j - 1][:1].isupper() and bw[j - 1][-1:] not in ",;:." and i - j < 2:
            j -= 1
        name = [w for w in bw[j:i + 1]]
        if j == 0 and norm(name[0]) in _PRONOUN_HEAD | {"the", "a", "an", "now", "then", "so"}:
            name = name[1:]
        if name and norm(name[0]) not in _PRONOUN_HEAD:
            subj = " ".join(name)
    return " ".join([subj] + ws[1:]) if subj else ""


def event_phrase(label: str, max_words: int = 8) -> str:
    """The label as an event, headline style, or '' when it states a standing fact. The verb must be an action in
    the past tense ("A settlement ended part of the ...", "Ira Haupt & Co. was suspended"); a passive drops its
    "was" ("Ira Haupt & Co. suspended"); at most `max_words` words, cut at a phrase end, never mid-name."""
    # "a man named Steve Rothstein walked up": the name is the subject ('Man named Steve Rothstein walked up', ep02)
    label = re.sub(r"^(?:[Aa]n?|[Tt]he|[Oo]ne)\s+(?:[a-z]+\s+){0,2}?(?:named|called)\s+(?=[A-Z])", "", label.strip())
    ws = label.replace("\u2019", "'").split()
    if _pronoun_led(label):
        return ""          # "It took what the program earned": the row would not say who (ep01)
    k = next((i for i, w in enumerate(ws) if i > 0 and _is_action(w) and not w[:1].isupper()), None)
    if k is None:
        return ""
    if norm(ws[k - 1]) in ("was", "were") and k >= 2:
        ws = ws[:k - 1] + ws[k:]
        k -= 1
    elif norm(ws[k - 1]) in _BE:
        return ""          # "had borrowed", "has been": a perfect tense is a span, not a day
    if ws and norm(ws[0]) in ("a", "an", "the") and len(ws) > 3:
        ws = ws[1:]
        k -= 1
    if k >= max_words - 1:
        return ""          # the subject alone is the label's length: not a headline
    # the longest prefix that ends at a phrase boundary (before a preposition, or the label's end), verb included
    preps = {"by", "in", "of", "on", "at", "for", "with", "after", "before", "from", "to", "during", "over", "under"}
    ends = [i for i in range(k + 1, len(ws)) if norm(ws[i]) in preps] + [len(ws)]
    out = []
    for e in ends:
        cand = ws[:e]
        # a phrasal verb's particle is not its end ("walked up | to the counter"): two words more for its object
        if len(cand) > max_words + (2 if out and norm(out[-1]) in ("up", "out", "off", "down", "back", "in") else 0):
            break
        if norm(cand[-1]) in ("part", "some", "most", "much", "all") and e < len(ws):
            continue          # "Settlement ended part": the object is still to come
        out = cand
    if not out:
        return ""
    phrase = " ".join(out).strip(" ,.;:")
    return phrase[0].upper() + phrase[1:] if phrase else ""


def dated_events(inp: Inputs) -> list[tuple[str, DatedEvent]]:
    """(sentence id, event) for every sentence whose display text dates what it says (one event a sentence). A month
    without a year takes the year of the last month-and-year date ("That September" -> 2020; "The next March" ->
    the year after); a bare year ("earned in 2019") dates its own sentence but not the story's clock. A date the
    narration spells out ("November twentieth, nineteen sixty-three") counts the same; its label is the story's
    fact for that sentence when the narration's own clause leads with a pronoun ("it suspends ...")."""
    out = []
    year = None
    cut = re.compile(r"[,;:]|\.(?:\s|$)|\band\b|\bbut\b|\bpart\b|\bwhich\b")
    tail_stop = {"of", "the", "a", "an", "to", "in", "on", "at", "by", "for", "and", "its", "his", "her", "their"}
    said_year: tuple[str, int] | None = None   # (paragraph, the last year it said, bare or not)
    prev = None
    prev_sent = {b.id: a.display for a, b in zip(inp.sentences, inp.sentences[1:]) if a.para == b.para}
    for s in inp.sentences:
        if prev is not None:
            ys = [int(y) for y in re.findall(r"\b(1[6-9]\d{2}|20\d{2})\b", prev.display)] or \
                [y.value for y in _spoken_years(inp.words[prev.i0:prev.i1])]
            if ys:
                said_year = (prev.para, ys[-1])
        prev = s
        if said_year is not None and said_year[0] != s.para:
            said_year = None
        d = s.display
        found = False
        for m in _DATE.finditer(d):
            mon, y = m.group("m"), m.group("y1") or m.group("y2")
            if mon is None and y is None:
                continue
            if mon and not y and not re.search(r"\d", d):
                continue    # a month in a spelled-out sentence: the spoken parse below reads its day and year
            if mon and y:
                year = int(y)
                yy = year
            elif mon:
                if said_year is not None and said_year[0] == s.para:
                    # "Now go back to 1981 ... On May 1, it launched AAdvantage" (ep02): the paragraph's own year,
                    # not the story's clock (2011 put AAdvantage's launch thirty years late)
                    yy = said_year[1]
                else:
                    if year is None:
                        continue
                    if re.search(r"next\s+$", d[:m.start()][-10:], re.I):
                        year += 1
                    yy = year
            else:
                yy = int(y)
            day = m.group("d") or m.group("d2")
            # the day too: "On December 13, 2008" is a calendar page, not a month (ep02)
            date = date_text(mon, int(day), yy) if mon and day and 1 <= int(day) <= 31 else \
                (f"{mon} {yy}" if mon else str(yy))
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
            if _pronoun_led(label):
                # "It took what the program earned" (ep01): a pronoun names nobody on a timeline row. The story's
                # fact for the sentence when it prints the date; else the name the sentence before leads with
                # ("American sold a second promise that year. On May 1, it launched AAdvantage"); else no event
                label = _fact_label(inp, s, yy, mon, int(day) if day else None) or \
                    _named_antecedent(label, prev_sent.get(s.id))
                if not label:
                    # the date stays a page with no label (a calendar on its word), never a timeline row
                    label = PAGE_ONLY
            key = norm(mon or "") or None
            t = next((a for w, a, _ in inp.words[s.i0:s.i1] if key and norm(w) == key), None)
            if t is None:
                t = next((a for w, a, _ in inp.words[s.i0:s.i1] if norm(w) in ("nineteen", "twenty", "two")), s.t0)
            out.append((s.id, DatedEvent(date=date, label=label[0].upper() + label[1:], t=t)))
            found = True
            break
        if found or re.search(r"\b(?:19|20)\d{2}\b", d):
            continue
        sd = _spoken_date(inp.words[s.i0:s.i1])
        if sd is None:
            continue
        mon, day, yr, t, k0, k1 = sd
        if mon and yr:
            year = yr
        elif mon:
            if said_year is not None:
                yr = said_year[1]    # the paragraph's own year (see above)
            elif year is None:
                continue
            else:
                yr = year
        if yr is None:
            continue
        # the narration's clause around the date, else the fact's
        toks = [w for w, _, _ in inp.words[s.i0:s.i1]]
        flat = [p for w in toks for p in w.split("-")]
        before = " ".join(flat[:k0])
        after = " ".join(flat[k1:])
        before = re.sub(r"\b(?:on|in|by|of|that|early|late|the)\s*$", "", before.strip(" ,"), flags=re.I)
        rest = cut.split(after.strip(" ,"))[0].strip()
        head = cut.split(_DATE_LEAD.sub("", before).strip(" ,"))[-1].strip() if before else ""
        own = _label_from(head if len(head.split()) >= 3 else rest)
        label = _fact_label(inp, s, yr, mon, day) or own
        if not label:
            continue
        out.append((s.id, DatedEvent(date=date_text(mon, day, yr), label=label, t=t)))
    # events only: a standing fact is not dated by the day it was true on
    kept = []
    for sid, e in out:
        if e.label == PAGE_ONLY:
            e.label = ""
            kept.append((sid, e))
            continue
        ph = event_phrase(e.label)
        if ph:
            e.label = ph
            kept.append((sid, e))
    out = kept
    for k, (_, e) in enumerate(out):
        e.order = k
    return out


def evidence_near(ev: Evidence, u: Unit, by_facts: bool) -> bool:
    """Whether a passage belongs to this line: the line cites one of its facts, or sits in a paragraph its facts
    name. A passage with no paragraph at all belongs everywhere only when no line cites facts (an undirected
    script); when lines do cite facts, the citation is the link."""
    paras = [p for p in ev.paras if p]
    if set(ev.facts) & set(u.facts):
        return True
    if paras:
        return u.para in paras
    return not by_facts


_PCT = re.compile(r"(\d+(?:\.\d+)?)\s*(?:%|percent\b)", re.I)


def fact_amounts(text: str) -> list[tuple[str, float]]:
    """('$', amount) and ('%', points) written in a fact's claim ("about $8 million" -> ('$', 8e6))."""
    return [("$", m) for m in display_money(text)] + [("%", float(m.group(1))) for m in _PCT.finditer(text or "")]


def _closes_clause(words, f: Figure) -> bool:
    last = [k for k, (w, a, b) in enumerate(words) if f.t0 - 1e-3 <= a and b <= f.t1 + 1e-3]
    if not last:
        return False
    k = last[-1]
    if re.search(r"[,.;:!?\u2014]$", words[k][0]):
        return True
    return k + 1 >= len(words) or norm(words[k + 1][0]) in ("and", "but", "or", "so", "then")


def lift_bare_figures(figs: list[Figure], fact_texts: list[str], words=None) -> list[Figure]:
    """A bare number the narration says ("a firm whose capital had been reported at about eight") takes its unit
    from a fact the line rests on when that fact writes exactly one amount of that value ("about $8 million": $8M).
    Conservative: the same value at a whole scale (1, thousand, million, billion), one amount only, never a year;
    otherwise the figure stays bare. The unit is the fact's, never a guess. With `words`, only a number that closes
    its clause (punctuation after it, or a conjunction) is lifted: "two papers" counts papers, it is no $2 million."""
    amounts = [a for t in fact_texts for a in fact_amounts(t)]
    out = []
    for f in figs:
        if f.unit or f.year or f.value <= 0 or (words is not None and not _closes_clause(words, f)):
            out.append(f)
            continue
        hits = set()
        for unit, m in amounts:
            for sc in ((1.0,) if unit == "%" else (1.0, 1e3, 1e6, 1e9)):
                if abs(m - f.value * sc) <= 1e-6 * max(1.0, m):
                    hits.add((unit, m))
        if len(hits) != 1:
            out.append(f)
            continue
        unit, m = hits.pop()
        pre, suf, dec, x, disp = _display(m, unit, 1e6 if unit == "$" and m >= 1e6 else 1.0)
        scale = m / x if x else 1.0
        out.append(Figure(value=x, unit=unit, scale=scale, prefix=pre, suffix=suf, decimals=dec, display=disp,
                          spoken=f.spoken, t0=f.t0, t1=f.t1))
    return out


def extract(inp: Inputs, units: list[Unit]) -> None:
    W = inp.words
    names = inp.characters
    people = {p for a in inp.assets if a.kind == "portrait" for p in a.people}
    names = sorted(set(names) | people, key=lambda x: (-len(x), x))
    sent = {s.id: s for s in inp.sentences}
    events = dated_events(inp)
    inp._dated = events   # the timeline candidates read the same objects (labels refined once, seen everywhere)
    # a directed script ties each sentence to the facts it rests on: a passage is near the lines citing its facts.
    # (Facts with no paragraph give their evidence paras [''], which matched no line: salad_back's 46 passages were
    # never offered for a paraphrase, and 52 of 156 lines fell to type cards.)
    by_facts = any(u.facts for u in units)
    for u in units:
        it = u.intent
        it.dates = [e for sid, e in events if u.t0 - 0.05 <= e.t < u.t1]
        disp = " ".join(sent[x].display for x in u.sentences if x in sent)
        it.figures = figures_of(W, u.i0, u.i1, disp)
        if any(not f.unit for f in it.figures):
            cited = set(u.facts) | (set(units[u.idx - 1].facts) if u.idx > 0 else set())
            it.figures = lift_bare_figures(it.figures, [f.claim for f in inp.facts if f.id in cited], W[u.i0:u.i1])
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
            near = evidence_near(ev, u, by_facts)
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
