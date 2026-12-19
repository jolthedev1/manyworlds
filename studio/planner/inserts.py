"""Two shot families the planner used to lack: the Map Room and the macro insert (docs/LOOK.md).

Before this module a line with no picture, no document and no diagram cue had one shot left: its own words as a
type card. On the ep02 champion script that was 119 of 168 shots, 26 of them in a row. These candidates give such
lines something to SHOW:

| when the unit ...                                              | move          | component      | world        |
|----------------------------------------------------------------|---------------|----------------|--------------|
| moves the story between two places ("flew to London",          | route         | route_map      | Map Room     |
| "from Dallas to Chicago"), places the gazetteer knows           |               | (geographic)   |              |
| names a place the story has not been to yet                    | geo_locator   | route_map      | Map Room     |
|                                                                |               | (hubs only)    |              |
| says a decision on paper (cancelled, revoked, settled ...)     | macro_insert  | macro_insert   | Desk/Archive |
|                                                                |               | kind=stamp     |              |
| says something was signed / agreed / a contract                | macro_insert  | kind=signature |              |
| talks tickets, seats, reservations, bookings, the pass         | macro_insert  | kind=ticket    |              |
| says a money figure that was paid / owed / cost / spent        | macro_insert  | kind=ledger    |              |
|   (or a counted thing: "three thousand and nine reservations") |               |                |              |
| says cents, a fee, a refund, a charge with a figure            | macro_insert  | kind=receipt   |              |

A macro insert is an extreme close-up of one physical detail: the stamp coming down, the pen on the line, the
perforated edge of a ticket, one inked ledger line, the torn edge of a receipt. It is illustrative (a generated
prop, never a facsimile of a real document): it carries the narration's own words and figure and nothing else, no
names, no logos, no invented record numbers.

The gazetteer is the renderer's own airport table (renderer/public/geo/airports.json, OurAirports, public domain):
a city resolves to its largest scheduled airport, so every place the planner puts on the map is one the renderer
can draw. Places are matched only as capitalised words the narration never says in lower case, and never inside a
person's name.
"""
from __future__ import annotations

import re
from functools import lru_cache

from .inputs import norm
from .model import Figure, Inputs, Unit

# ---------------------------------------------------------------- the gazetteer

_GENERIC = {"international", "airport", "regional", "municipal", "county", "city", "field", "air", "base", "national",
            "intercontinental", "metropolitan", "executive", "memorial", "airfield", "the", "of", "and", "de", "del",
            "la", "le", "el", "st", "saint", "san", "santa", "new", "north", "south", "east", "west", "port", "fort",
            "lake", "island", "islands", "general", "jet", "center", "centre", "airpark", "heliport", "station"}


_MAIN_HUB = {"chicago": "ORD", "new york": "JFK", "london": "LHR", "paris": "CDG", "tokyo": "HND", "houston": "IAH",
             "dallas": "DFW", "washington": "IAD", "moscow": "SVO", "milan": "MXP", "rome": "FCO", "osaka": "KIX",
             "sao paulo": "GRU", "seoul": "ICN", "shanghai": "PVG", "beijing": "PEK", "berlin": "BER"}


@lru_cache(maxsize=1)
def gazetteer() -> dict[str, tuple[str, float, float, str]]:
    """lowercased place name -> (IATA code, lat, lon, display name). Cities first (largest airport), then the
    distinctive word of a large airport's name ("O'Hare", "Heathrow")."""
    from ..geo import _airports
    rows = _airports()
    out: dict[str, tuple[str, float, float, str]] = {}
    # large airports win a city; among equals the first in the table
    for want in ("L", "M"):
        for code, (lat, lon, name, city, _cc, kind) in rows.items():
            if kind != want or not city:
                continue
            k = city.lower()
            if k not in out:
                out[k] = (code, float(lat), float(lon), city)
    # the table has no traffic figures: a city with two large airports gets its main hub by name
    for k, code in _MAIN_HUB.items():
        r = rows.get(code)
        if r:
            out[k] = (code, float(r[0]), float(r[1]), r[3] or k.title())
    seen: dict[str, int] = {}
    alias: dict[str, tuple[str, float, float, str]] = {}
    for code, (lat, lon, name, city, _cc, kind) in rows.items():
        if kind != "L":
            continue
        for w in re.findall(r"[A-Z][\w'’]+", name or ""):
            lw = w.lower()
            if lw in _GENERIC or lw in out or len(lw) < 4 or lw == (city or "").lower():
                continue
            seen[lw] = seen.get(lw, 0) + 1
            alias[lw] = (code, float(lat), float(lon), w)
    for k, v in alias.items():
        if seen[k] == 1:
            out.setdefault(k, v)
    return out


MOVE_VERBS = re.compile(r"\b(fl(?:ew|y|ies|ying|own)|moved?|moving|drove|driven|sailed|shipped|sent|wired|"
                        r"transferr?(?:ed|ing)?|travell?(?:ed|ing)|commut(?:ed|ing)|headed|went|returned|came back|"
                        r"walked up to|landed|arrived|routed?|across the|over the|to and from|between)\b", re.I)


@lru_cache(maxsize=4096)
def _places_in(display: str, lower_said: frozenset, people: frozenset) -> tuple[tuple[str, str, float, float, str, int], ...]:
    """(key, code, lat, lon, label, char offset) for each place named in `display`, in order."""
    G = gazetteer()
    out = []
    taken: set[int] = set()
    # two-word names first ("New York", "Los Angeles", "George Town"), then one word
    for n in (3, 2, 1):
        for m in re.finditer(r"\b[A-Z][\w'’.-]*(?:\s+[A-Z][\w'’.-]*){%d}" % (n - 1), display):
            if any(i in taken for i in range(m.start(), m.end())):
                continue
            name = m.group(0).rstrip(".")
            name = re.sub(r"['’]s$", "", name)
            k = name.lower()
            if k not in G:
                continue
            words = k.split()
            if any(w in lower_said for w in words if len(words) == 1) or any(w in people for w in words):
                continue   # said in lower case somewhere ("mobile"), or part of a person's name
            # sentence-initial single words are too often not places ("Reading", "Mobile"): need a preposition before
            before = display[:m.start()].rstrip()
            if n == 1 and (not before or before[-1] in ".!?\"“") and k not in ("chicago", "london", "dallas", "paris",
                                                                                "tokyo", "houston", "denver"):
                continue
            code, lat, lon, label = G[k]
            out.append((k, code, lat, lon, name if len(name) <= 24 else label, m.start()))
            taken.update(range(m.start(), m.end()))
    return tuple(sorted(out, key=lambda x: x[-1]))


class Places:
    """The places each unit names, and where the story is before each unit (the last place named)."""

    def __init__(self, inp: Inputs, units: list[Unit]):
        script = " ".join(u.display or u.text for u in units)
        lower = frozenset(w for w in re.findall(r"\b[a-z][a-z'’-]*", script))
        people = frozenset(t.lower() for u in units for e in u.intent.entities if e.kind == "person"
                           for t in e.name.split())
        self.of: dict[int, list] = {}
        self.before: dict[int, tuple | None] = {}
        here = None
        for u in units:
            self.before[u.idx] = here
            ps = list(_places_in(u.display or u.text, lower, people))
            self.of[u.idx] = ps
            if ps:
                here = ps[-1]


def place_candidates(inp: Inputs, units: list[Unit], u: Unit, P: Places) -> list:
    """The Map Room: a route when the story moves between places, a locator when it lands somewhere new."""
    from .moves import Cand, _clip
    ps = P.of.get(u.idx) or []
    if not ps:
        return []
    out = []
    text = u.display or u.text
    moving = MOVE_VERBS.search(text)
    here = P.before.get(u.idx)
    seq = ([here] if here is not None and here[1] != ps[0][1] else []) + ps
    # dedupe consecutive codes
    path = []
    for p in seq:
        if not path or path[-1][1] != p[1]:
            path.append(p)
    path = path[-4:]
    hubs = [{"id": p[1], "lat": round(p[2], 4), "lon": round(p[3], 4), "label": _clip(p[4], 24),
             "size": 1.3 if k == len(path) - 1 else 1.0} for k, p in enumerate(path)]
    kicker = _clip(u.chapter_title, 30) or None
    if len(path) >= 2 and (moving or len(ps) >= 2):
        routes = [{"from": a[1], "to": b[1], "tone": "accent" if k == len(path) - 2 else None}
                  for k, (a, b) in enumerate(zip(path, path[1:]))]
        routes = [{k: v for k, v in r.items() if v is not None} for r in routes]
        title = _clip(" to ".join(p[4] for p in path[-2:]), 40)
        props = {"hubs": hubs, "routes": routes, "title": title, "label_mode": "hubs",
                 "draw_seconds": round(max(0.8, min(2.2, u.dur * 0.4)), 2)}
        if kicker:
            props["kicker"] = kicker
        out.append(Cand("", "", "graphic", "route_map", props, "map:" + ">".join(p[1] for p in path), [],
                        0.78 if moving else 0.62,
                        f"the story moves {' -> '.join(p[4] for p in path)}"
                        + (f" (\"{moving.group(0)}\")" if moving else "") + ": the route on the map", texts=[]))
    else:
        p = path[-1]
        if here is not None and here[1] == p[1]:
            # the story is already there: a locator for the place it never left is the same map again (salad_back
            # put "New York" on screen three times, at 1:13, 4:34 and 5:55, for "a New York firm", "Bayonne to New
            # York" and "the New York Stock Exchange")
            return out
        props = {"hubs": [dict(hubs[-1], size=1.4)], "routes": [], "label_mode": "hubs",
                 "view": {"center": [round(p[3], 3), round(p[2], 3)], "zoom": 7}, "title": _clip(p[4], 40)}
        if kicker:
            props["kicker"] = kicker
        out.append(Cand("", "", "graphic", "route_map", props, f"map:{p[1]}", [], 0.5,
                        f"names {p[4]}: where the story is, on the map", texts=[]))
    return out


# ---------------------------------------------------------------- macro inserts

STAMPS = [
    (r"cancell?(?:ed|ing|ation)", "CANCELLED"), (r"revok(?:ed|ing)", "REVOKED"), (r"terminat(?:ed|ing)", "TERMINATED"),
    (r"denied", "DENIED"), (r"rejected", "REJECTED"), (r"refused", "REFUSED"), (r"approved", "APPROVED"),
    (r"settled", "SETTLED"), (r"dismissed", "DISMISSED"), (r"suspend(?:s|ed|ing)?", "SUSPENDED"),
    (r"void(?:ed)?", "VOID"), (r"indict(?:s|ed|ment)", "INDICTED"), (r"forged", "FORGED"), (r"deferred", "DEFERRED"),
    (r"pledged", "PLEDGED"), (r"liquidat(?:ed|ion)", "LIQUIDATION"), (r"bankruptcy", "BANKRUPTCY"),
    (r"banned", "BANNED"), (r"no refund", "NO REFUND"), (r"filed", "FILED"), (r"received", "RECEIVED"),
    (r"overdue", "OVERDUE"), (r"paid in full", "PAID"), (r"stopped selling", "DISCONTINUED"),
]
SIGN = re.compile(r"\b(signed|signs|signing|signature|agreed to|agreement|contract|settlement|put (?:his|her|their) "
                  r"name)\b", re.I)
TICKET = re.compile(r"\b(tickets?|boarding pass(?:es)?|reservations?|bookings?|booked|seats?|first[- ]class|"
                    r"companion|fares?|flights?)\b", re.I)
# "the pass" is the subject of a whole episode about a pass: a ticket insert only when the line does something TO it
PASS_ACT = re.compile(r"\b(?:his|the|a|lifetime|unlimited)\s+pass(?:es)?\b.{0,40}\b(revok\w*|cancel\w*|bought|sold|"
                      r"paid|cost|issued|stamped|kept working|stayed|ended|took|handed)\b|\b(bought|sold|revok\w*|"
                      r"cancel\w*|paid for|handed)\b.{0,30}\bpass(?:es)?\b", re.I)
LEDGER = re.compile(r"\b(paid|pays?|cost|costs|price|owed|owes?|spent|spend|charged|bill|lost|bought|sold|borrow\w*|"
                    r"lent|loan|debt|worth|came to|totall?ed|in interest)\b", re.I)
RECEIPT = re.compile(r"\b(cents?|fee|fees|refund\w*|receipt|charged|invoice|typed)\b", re.I)


def _word_time(inp: Inputs, u: Unit, pattern: str) -> float | None:
    """When the narration says the first word of `pattern` in this unit."""
    rx = re.compile(pattern, re.I)
    for w, a, _b in inp.words[u.i0:u.i1]:
        if rx.fullmatch(norm(w)) or rx.match(norm(w)):
            return a
    return None


def _sentence_with(text: str, rx: re.Pattern, limit: int = 44) -> str:
    """The words around a trigger that a close-up can carry: the shortest sentence naming it, cut to the clause
    naming it when the sentence is longer than ``limit`` (a stamp over a paragraph is a slide, not an insert)."""
    hits = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if rx.search(s)]
    if not hits:
        return text.strip()
    best = min(hits, key=len)
    if len(best) <= limit:
        return best
    clauses = [c.strip() for c in re.split(r"[,;:\u2014]\s*|\s+-\s+", best) if rx.search(c)]
    clause = min(clauses, key=len) if clauses else best
    return clause[0].upper() + clause[1:] if clause else best


def _figure_props(f: Figure) -> dict:
    return {k: v for k, v in {"value": f.value, "prefix": f.prefix or None, "suffix": f.suffix or None,
                              "decimals": f.decimals}.items() if v is not None}


def macro_candidates(inp: Inputs, units: list[Unit], u: Unit, P: Places | None = None) -> list:
    """Extreme close-ups of one physical detail the line names (see the module table)."""
    from .intent import is_key_figure
    from .moves import Cand, _clip, fig_label_ok
    text = u.display or u.text
    low = u.text.lower()
    out = []
    kicker = _clip(u.chapter_title, 30) or None
    money = [f for f in u.intent.figures if is_key_figure(f) and f.unit == "$"]
    cents = [f for f in u.intent.figures if f.unit in ("¢",) or (f.unit == "$" and f.decimals == 2)]
    counts = [f for f in u.intent.figures if not f.unit and not f.year and f.value >= 10]
    # the stamp: a decision on paper, landing on its word
    for pat, word in STAMPS:
        m = re.search(r"\b" + pat + r"\b", low)
        if not m:
            continue
        t = _word_time(inp, u, pat.split()[0].replace("(?:", "(")) or u.t0
        if t - u.start > max(2.2, 0.6 * u.dur):
            break
        props = {"kind": "stamp", "word": word, "line": _clip(_sentence_with(text, re.compile(pat, re.I)), 70)}
        if counts:
            props.update({"value": counts[0].value, "decimals": 0})
        if kicker:
            props["kicker"] = kicker
        # one stamp per word per film (keyed like a picture): FORGED twice in eight seconds reads as a loop
        out.append(Cand("", "", "graphic", "macro_insert", props, f"stamp:{word}", [("hit", None, t)], 0.74,
                        f"says \"{m.group(0)}\": the stamp comes down on the word, very close", texts=[word]))
        break
    # the signature
    m = SIGN.search(text)
    if m:
        t = _word_time(inp, u, re.escape(norm(m.group(0).split()[0]))) or u.t0
        head = {"contract": "CONTRACT", "settlement": "SETTLEMENT", "agreement": "AGREEMENT"}.get(m.group(0).lower(),
                                                                                                  "AGREEMENT")
        props = {"kind": "signature", "lines": [head, _clip(_sentence_with(text, SIGN), 64)]}
        if kicker:
            props["kicker"] = kicker
        out.append(Cand("", "", "graphic", "macro_insert", props, None, [("hit", None, max(u.start + 0.2, t - 0.3))],
                        0.66, f"says \"{m.group(0)}\": the pen on the line, very close", texts=[]))
    # the ledger line: a money figure that moved (paid, owed, cost ...), or a big counted thing
    fig = money[0] if money and LEDGER.search(text) else (counts[0] if counts and counts[0].value >= 100 else None)
    if fig is not None and fig.t0 - u.start <= 2.4:
        lab = fig_label_ok(u, fig, 4)
        lab = lab if fig.unit else re.sub(r"[^\w\s'-]", "", lab).strip()
        # a label that fails the noun-phrase gate is not shown: the line carries the figure alone
        props = {"kind": "ledger", **({"label": _clip(lab, 34)} if lab else {}), **_figure_props(fig)}
        if kicker:
            props["kicker"] = kicker
        out.append(Cand("", "", "graphic", "macro_insert", props, None, [("land", None, fig.t0)],
                        0.72 if fig.unit else 0.64,
                        f"{fig.display} on one ledger line, the pen inking it on the word: the figure as a record, "
                        "not a chart", texts=[], figure=fig))
    # the receipt: cents, a fee, a refund, with the figure
    rf = cents[0] if cents else (money[0] if money and RECEIPT.search(text) else None)
    if rf is not None and rf.t0 - u.start <= 2.4 and rf is not fig:
        rlab = fig_label_ok(u, rf, 3)
        props = {"kind": "receipt", **({"label": _clip(rlab, 28)} if rlab else {}), **_figure_props(rf)}
        if kicker:
            props["kicker"] = kicker
        out.append(Cand("", "", "graphic", "macro_insert", props, None, [("land", None, rf.t0)], 0.7,
                        f"{rf.display}: the torn edge of a receipt, the line printing on the word", texts=[],
                        figure=rf))
    # the ticket: seats, reservations, bookings, the pass (fields only from what the line says)
    m = TICKET.search(text) or PASS_ACT.search(text)
    if m and not TICKET.search(text):
        m = re.search(r"\bpass(?:es)?\b", text, re.I) or m
    if m:
        t = _word_time(inp, u, re.escape(norm(m.group(0).split()[0]))) or u.t0
        fields = []
        if re.search(r"first[- ]class", low):
            fields.append(["CLASS", "FIRST"])
        ps = (P.of.get(u.idx) if P else None) or []
        if len(ps) >= 2:
            fields += [["FROM", ps[0][4].upper()[:14]], ["TO", ps[-1][4].upper()[:14]]]
        elif len(ps) == 1:
            fields.append(["TO", ps[0][4].upper()[:14]])
        if "companion" in low:
            fields.append(["SEAT", "COMPANION"])
        if counts:
            fields.append(["COUNT", f"{counts[0].value:,.0f}"])
        word = m.group(0).lower()
        noun = ("RESERVATION" if word.startswith(("reserv", "book")) else "PASS" if word.startswith("pass")
                else "BOARDING PASS" if "boarding" in word else "TICKET")
        props = {"kind": "ticket", "title": noun, "fields": fields[:4]}
        if kicker:
            props["kicker"] = kicker
        if t - u.start <= max(2.5, 0.6 * u.dur):
            out.append(Cand("", "", "graphic", "macro_insert", props, None, [("hit", None, t)],
                            0.5 + 0.06 * min(3, len(fields)),
                            f"says \"{m.group(0)}\": the perforated edge of the {noun.lower()}, very close", texts=[]))
    return out


# ---------------------------------------------------------------- type cards and pull quotes

_LEAD = {"and", "but", "so", "which", "meanwhile", "then", "or", "because", "yet", "still", "now", "that", "who"}
_WEAK_END = {"the", "a", "an", "of", "to", "in", "on", "at", "for", "by", "with", "from", "and", "or", "but", "his",
             "her", "its", "their", "was", "were", "had", "would", "could", "is", "are", "be", "that", "this", "as",
             "about", "into", "than", "who", "which", "what", "one", "two", "it", "he", "she", "they", "we", "you",
             "not", "no", "so", "very", "more", "most", "each", "every", "said", "says", "kind", "named"}


_BAD_HEAD = {"to", "of", "in", "on", "at", "for", "by", "with", "from", "was", "were", "is", "are", "had", "would",
             "could", "and", "or", "but", "into", "than", "as"}


_PREP = {"in", "on", "at", "for", "by", "with", "from", "until", "after", "before", "during", "since", "under", "over",
         "into", "across", "through", "behind", "between", "among", "like", "of"}


_MONTH = re.compile(r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\b")


def card_text(text: str, limit: int = 28) -> str:
    """The words of a line that work as a type card on their own: a short complete sentence, else a short clause,
    else the densest phrase that ends on a content word. Never a dangling fragment ("CADE'S TEAM PULLED")."""
    from .intent import STOP, VAGUE
    text = re.sub(r"\s+", " ", text.replace("“", '"').replace("”", '"')).strip()
    best, best_s = "", -1e9
    sentences = [x.strip() for x in re.split(r"(?<=[.!?])\s+", text) if x.strip()]
    for k, sent in enumerate(sentences):
        # a line is often cut from a longer sentence: its last sentence may run on into the next line ("Haupt's own
        # capital was") and its first may be the tail of the last ("and the Exchange said Haupt's had"); such an
        # edge is a cut, not a sentence's own end or head
        open_end = k == len(sentences) - 1 and not re.search(r"[.!?][\"')\]]*$", sent)
        open_head = k == 0 and (sent[:1].islower() or norm(sent.split()[0]) in _LEAD)
        clauses = [c.strip(" ,;:-—\"'") for c in re.split(r"[,;:—]|\s-\s|\"", sent)]
        whole = sent.strip(" .!?\"'")
        cands = [(whole, 0.0 if open_end or open_head else 2.4, True)] + \
            [(c.strip(" .!?"), 1.4, c is clauses[-1]) for c in clauses if c]
        for phrase, bonus, at_end in cands:
            cut_end = open_end and at_end
            ws = phrase.split()
            # every word-aligned window of the phrase that fits
            for i in range(len(ws)):
                for j in range(len(ws), i, -1):
                    span = " ".join(ws[i:j])
                    if len(span) > limit:
                        continue
                    sub = ws[i:j]
                    if len(sub) < 2:
                        break
                    last, first = norm(sub[-1]), norm(sub[0])
                    content = [w for w in sub if norm(w) not in STOP and norm(w) not in VAGUE and len(norm(w)) > 2]
                    sc = 0.55 * len(content) + (bonus if (i == 0 and j == len(ws)) else 0.0)
                    sc -= 1.2 if last in _WEAK_END or last in VAGUE else 0.0
                    sc -= 0.8 if first in _LEAD else 0.0
                    sc -= 1.0 if i > 0 and first in _BAD_HEAD else 0.0
                    sc -= 1.6 if j < len(ws) or cut_end else 0.0    # cut before its end, a phrase dangles ("TEAM PULLED")
                    if first in _PREP and len(sub) <= 4 and not any(ch.isdigit() for ch in span) and not _MONTH.search(span):
                        sc -= 1.2   # a bare adverbial says nothing on its own ("IN NEW YORK", "FOR ITS PART")
                    sc -= 0.6 if i > 0 else 0.0           # cut at its head it still reads
                    sc -= 0.4 if len(sub) < 3 else 0.0
                    if sc > best_s:
                        best, best_s = span, sc
                    break   # the longest window from i that fits
    return best.strip(" ,.;:").rstrip("'\"")


QUOTE = re.compile(r'"([^"]{24,240}?)[.,!?]?"')


def quote_candidates(inp: Inputs, units: list[Unit], u: Unit) -> list:
    """A line that quotes someone (a run of >= 24 characters in quotation marks): the words set as a pull quote with
    who said it, not as a type card of the first words."""
    from .moves import Cand
    text = (u.display or u.text).replace("“", '"').replace("”", '"')
    m = QUOTE.search(text)
    if not m:
        return []
    who = None
    for v in (u, units[u.idx - 1] if u.idx > 0 and units[u.idx - 1].para == u.para else None):
        if v is None:
            continue
        ppl = [e.name for e in v.intent.entities if e.kind == "person"]
        if ppl:
            who = ppl[-1]
            break
    q = m.group(1).strip()
    props = {"text": q[:280]}
    if who:
        props["author"] = who
    return [Cand("", "", "graphic", "quote", props, None, [], 0.58 if who else 0.46,
                 f"quotes {who or 'someone'}: the words themselves, set as a pull quote", texts=[q])]


__all__ = ["Places", "gazetteer", "place_candidates", "macro_candidates", "quote_candidates", "card_text", "MOVE_VERBS"]
