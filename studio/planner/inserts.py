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

The gazetteer is the renderer's own geodata: towns (TOWNS) and Natural Earth populated places
(renderer/public/geo/places.json) as the city itself, then the airport table (airports.json, OurAirports) for cities
only it knows and for airport names ("O'Hare"). Every hub carries its lat/lon, so the renderer draws any of them. Places are matched only as capitalised words the narration never says in lower case, and never inside a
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


# towns the Natural Earth table leaves out (or places where a story needs the exact point): name -> (lat, lon)
TOWNS: dict[str, tuple[float, float]] = {
    "New York": (40.7128, -74.0060),
    "Bayonne": (40.6687, -74.1143),
}
BIG_CITY_POP = 1_000_000   # a one-word city smaller than this needs a place preposition before it ("in Mobile")


@lru_cache(maxsize=1)
def _cities() -> list[list]:
    """Natural Earth populated places (renderer/public/geo/places.json, scripts/build_geo_assets.py): rows of
    [name, lat, lon, iso_a3, admin1, pop_max], the most populous first."""
    from ..geo import GEO_DIR
    import json
    path = GEO_DIR / "places.json"
    return json.loads(path.read_text(encoding="utf-8"))["rows"] if path.exists() else []


def _place_id(name: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "_", name.upper()).strip("_")[:24]


@lru_cache(maxsize=1)
def gazetteer() -> dict[str, tuple[str, float, float, str, int]]:
    """lowercased place name -> (hub id, lat, lon, display name, population; 0 for an airport, -1 for a curated
    town). A city is the city (TOWNS, then Natural Earth populated places, the most populous of a name), never its
    airport: "New York" sits in Manhattan, not at JFK. Then a city only the airport table knows, by its largest
    airport, and the distinctive word of a large airport's name ("O'Hare", "Heathrow"), by IATA code."""
    from ..geo import _airports
    out: dict[str, tuple[str, float, float, str, int]] = {}
    for name, (lat, lon) in TOWNS.items():
        out[name.lower()] = (_place_id(name), lat, lon, name, -1)
    for name, lat, lon, _cc, _adm, pop in _cities():
        out.setdefault(name.lower(), (_place_id(name), float(lat), float(lon), name, int(pop) or 1))
    rows = _airports()
    # large airports win a city the place table lacks; among equals the first in the table
    for want in ("L", "M"):
        for code, (lat, lon, name, city, _cc, kind) in rows.items():
            if kind != want or not city:
                continue
            k = city.lower()
            if k not in out:
                out[k] = (code, float(lat), float(lon), city, 0)
    seen: dict[str, int] = {}
    alias: dict[str, tuple[str, float, float, str, int]] = {}
    for code, (lat, lon, name, city, _cc, kind) in rows.items():
        if kind != "L":
            continue
        for w in re.findall(r"[A-Z][\w'’]+", name or ""):
            lw = w.lower()
            if lw in _GENERIC or lw in out or len(lw) < 4 or lw == (city or "").lower():
                continue
            seen[lw] = seen.get(lw, 0) + 1
            alias[lw] = (code, float(lat), float(lon), w, 0)
    for k, v in alias.items():
        if seen[k] == 1:
            out.setdefault(k, v)
    return out


_PLACE_PREP = {"in", "to", "from", "at", "near", "outside", "into", "across", "through", "via", "of", "between",
               "toward", "towards", "around", "and"}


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
            code, lat, lon, label, pop = G[k]
            if n == 1 and pop != -1 and (not before or before[-1] in ".!?\"“") and \
                    k not in ("chicago", "london", "dallas", "paris", "tokyo", "houston", "denver"):
                continue
            # a smaller one-word city is a place only after a place preposition ("in Mobile", not "Mobile said")
            prev_w = (before.split() or [""])[-1].lower().strip(",")
            if n == 1 and 0 < pop < BIG_CITY_POP and prev_w not in _PLACE_PREP:
                continue
            # part of a longer name ("the New York Stock Exchange", "Bayonne Naval Supply Depot"): an institution
            if re.match(r"\s+[A-Z][a-z]", display[m.end():]) and not display[m.end():m.end() + 1] == ",":
                continue
            out.append((k, code, lat, lon, name if len(name) <= 24 else label, m.start()))
            taken.update(range(m.start(), m.end()))
    out = sorted(out, key=lambda x: x[-1])
    # a city and its airport said together ("Chicago O'Hare", ep02) are one place: the airport, named as said
    merged: list = []
    for p in out:
        if merged:
            q = merged[-1]
            between = display[q[-1] + len(q[4]):p[-1]]
            if not between.strip() and _same_place(q, p):
                label = f"{q[4]} {p[4]}"
                merged[-1] = (p[0], p[1], p[2], p[3], label if len(label) <= 24 else p[4], q[-1])
                continue
        merged.append(p)
    return tuple(merged)


SAME_PLACE_KM = 60.0   # an airport this close to a named city is that city's airport: one stop on a map


def _same_place(a: tuple, b: tuple) -> bool:
    """Whether two named places are one stop: the same hub, or a city and its airport ("Chicago" and "O'Hare", ep02).
    Two towns, however close, stay two (Bayonne to New York is salad_back's route)."""
    if a[1] == b[1]:
        return True
    G = gazetteer()
    airport = any((G.get(x[0]) or ("", 0, 0, "", -1))[4] == 0 for x in (a, b))
    return airport and _km(a[2], a[3], b[2], b[3]) < SAME_PLACE_KM


def _km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    from math import asin, cos, radians, sin, sqrt
    a = sin(radians(lat2 - lat1) / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(radians(lon2 - lon1) / 2) ** 2
    return 2 * 6371.0 * asin(sqrt(min(1.0, a)))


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


_NOT_HEAD = {"and", "or", "but", "to", "in", "on", "at", "by", "for", "from", "with", "of", "is", "was", "were",
             "are", "had", "has", "said", "says", "that", "where", "when", "which", "who", "then", "after", "before",
             "until", "into", "through", "via", "itself", "too", "again", "once"}


def _modifier(text: str, p) -> bool:
    """Whether the place is used as a modifier ("a Dallas marketing executive", "a New York firm"): its name runs
    straight into a word it describes, with no punctuation or function word between."""
    off = p[5] if len(p) > 5 else -1
    m = re.compile(r"\b" + re.escape(p[4]) + r"\b", re.I).search(text, max(0, off)) if off >= 0 else None
    m = m or re.compile(r"\b" + re.escape(p[4]) + r"\b", re.I).search(text)
    if m is None:
        return False
    nxt = re.match(r"\s+([A-Za-z][\w-]*)", text[m.end():])
    prev = re.search(r"([A-Za-z]+)\s+$", text[:m.start()])
    # "a Dallas marketing executive", "the New York Stock Exchange": a determiner, the place, then what it describes
    # ("a federal grand jury in Newark indicted" is a place: no determiner before it)
    return bool(nxt) and nxt.group(1).lower() not in _NOT_HEAD and bool(prev) and \
        prev.group(1).lower() in ("a", "an", "the", "his", "her", "its", "their", "our", "this", "that")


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
        # the same place again, or the same city by its airport ("Chicago" then "O'Hare"): not a leg of a route
        if not path or not _same_place(path[-1], p):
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
        if here is not None and _same_place(here, p):
            # the story is already there: a locator for the place it never left is the same map again (salad_back
            # put "New York" on screen three times, at 1:13, 4:34 and 5:55, for "a New York firm", "Bayonne to New
            # York" and "the New York Stock Exchange")
            return out
        if _modifier(text, p):
            # "a Dallas marketing executive" (ep02 u044): the place describes someone, the story does not go there
            return out
        # no view: the component frames its places itself (GeoRouteMap); its pin names the place, so no title
        # saying it again ("Dallas" over a "DALLAS" pin and nothing else, ep02 u044)
        props = {"hubs": [dict(hubs[-1], size=1.4)], "routes": [], "label_mode": "hubs"}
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
    (r"overdue", "OVERDUE"), (r"paid in full", "PAID"), (r"stopped selling", "STOPPED"),
]
# the insert's stamp sets at most this many letters on its band (renderer/src/kit/MacroInsert.tsx cuts a longer word:
# "DISCONTINUED" printed as "DISCONTINUE", ep02 u051)
STAMP_WORD_MAX = 11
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


def signature_lines(text: str, head: str) -> list[str]:
    """A signature insert's typed lines: its head, and the clause naming the contract. A clause whose subject the cut
    left behind ("lets a contract hand one side that kind of power", ep02 u095: the law of Texas lets ...) types no
    line: the pen signs under the head alone."""
    from .moves import _clip
    typed = _sentence_with(text, SIGN)
    k = text.lower().find(typed.lower())
    raw = text[k:k + len(typed)] if k >= 0 else typed
    orphan = bool(raw.split()) and raw[:1].islower() and not _opens_phrase(raw.split()[0])
    return [head] if orphan else [head, _clip(typed, 64)]


def _sentence_with(text: str, rx: re.Pattern, limit: int = 44) -> str:
    """The words around a trigger that a close-up can carry: the shortest sentence naming it, cut to the clause
    naming it when the sentence is longer than ``limit`` (a stamp over a paragraph is a slide, not an insert)."""
    hits = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if rx.search(s)]
    if not hits:
        return text.strip()
    best = min(hits, key=len)
    if len(best) <= limit:
        return best.rstrip(" ,;:")     # a line cut mid-sentence ends on its comma ("the banks signed,", ep01 u015)
    parts = [c.strip() for c in re.split(r"[,;:\u2014]\s*|\s+-\s+", best)]
    # a list of names is one subject: "Goldman Sachs, Morgan Stanley and Barclays agreed to lend United" (ep01 u006)
    # lost Goldman Sachs when cut at its first comma
    merged: list[str] = []
    for c in parts:
        if merged and re.fullmatch(r"(?:[A-Z][\w&.'-]*\s*)+", merged[-1]) and c[:1].isupper():
            merged[-1] = f"{merged[-1]}, {c}"
        else:
            merged.append(c)
    clauses = [c for c in merged if c and rx.search(c)]
    clause = min(clauses, key=len) if clauses else best
    return (clause[0].upper() + clause[1:]).rstrip(" ,;:") if clause else best


PERIOD = re.compile(r"^\s*(a|an|per|each|every)\s+(year|month|week|day|hour)\s*$", re.I)
PER_SUFFIX = {"year": "/yr", "month": "/mo", "week": "/wk", "day": "/day", "hour": "/hr"}
# a counted thing's unit: said right after the figure ("thirty million miles"), it is the amount's own word, not a
# description ("miles ......... 30,000,000", ep02 u118): the amount reads "30,000,000 miles", centred
UNIT_NOUNS = {"miles", "seats", "passes", "shares", "barrels", "gallons", "tons", "acres", "tickets", "flights",
              "trips", "points", "votes", "copies", "units", "contracts", "receipts", "bonds", "certificates",
              "customers", "members", "people", "accounts", "loans", "cars", "planes", "years", "months", "days",
              "hours", "pounds", "ounces", "bushels", "cases", "boxes", "reservations", "passengers"}


def unit_suffix(text: str, f: Figure, lab: str) -> str | None:
    """The amount's suffix (" miles") when the label is a lone unit noun the narration says right after the
    figure, else None."""
    w = (lab or "").strip().lower()
    if w not in UNIT_NOUNS or not f.spoken:
        return None
    # straight after it: "thirty million frequent miles" or "thirty million, in miles" is not the unit alone
    return " " + w if re.search(re.escape(f.spoken) + r"\s+" + re.escape(w) + r"\b", text, re.I) else None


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
        line = _sentence_with(text, re.compile(pat, re.I))
        # the line under the stamp is a whole sentence or clause: the line's open tail ("Reports at the time said
        # forged receipts showed", salad_back u059) runs on into the next line and is left off
        if not re.search(r"[.!?][\"'\u201d)]*$", line.strip()) and text.strip().endswith(line.strip()):
            line = ""
        props = {"kind": "stamp", "word": word, **({"line": _clip(line, 70)} if line else {})}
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
        props = {"kind": "signature", "lines": signature_lines(text, head)}
        if kicker:
            props["kicker"] = kicker
        # the same pen on the same CONTRACT is one picture whatever line it types (ep02 set it four times, two of
        # them 11 s apart): once a chapter
        out.append(Cand("", "", "graphic", "macro_insert", props, f"sign:{head}:{u.chapter}",
                        [("hit", None, max(u.start + 0.2, t - 0.3))], 0.66,
                        f"says \"{m.group(0)}\": the pen on the line, very close", texts=[]))
    # the ledger line: a money figure that moved (paid, owed, cost ...), or a big counted thing
    fig = money[0] if money and LEDGER.search(text) else (counts[0] if counts and counts[0].value >= 100 else None)
    if fig is not None and fig.t0 - u.start <= 2.4:
        lab = fig_label_ok(u, fig, 4)
        lab = lab if fig.unit else re.sub(r"[^\w\s'-]", "", lab).strip()
        if not lab and not fig.unit:
            # a bare count takes its noun from the fact that states it ("8,043" -> "Allied's futures contracts")
            from .labels import count_noun
            mine = [f.claim for f in inp.facts if f.id in u.facts]
            lab = count_noun(mine + [f.claim for f in inp.facts if f.id not in u.facts], fig.display)
        # a label that fails the noun-phrase gate is not shown: the line carries the figure alone
        fp = _figure_props(fig)
        per = PERIOD.match(lab or "")
        if per and fig.unit == "$" and not fp.get("suffix"):
            # "a year" is no description: it belongs to the amount ("$15,000 a year", ep02 u056 read
            # "a year ......... $15,000"); the description column stays empty
            fp["suffix"] = PER_SUFFIX[per.group(2).lower()]   # the amount's suffix holds 4 characters: "/yr"
            lab = ""
        elif not fig.unit and not fp.get("suffix") and unit_suffix(u.text, fig, lab):
            fp["suffix"] = unit_suffix(u.text, fig, lab)     # "30,000,000 miles", centred; no description
            lab = ""
        props = {"kind": "ledger", **({"label": _clip(lab, 34)} if lab else {}), **fp}
        from .moves import figure_pill
        qual = figure_pill(units, u, fig)
        if qual:
            props["pill"] = qual.lower()    # the qualifier as said, written over the amount ("about / $15,000")
        if kicker:
            props["kicker"] = kicker
        # one ledger line per figure per film: the same '8,043' inked three times is one picture shown three times
        out.append(Cand("", "", "graphic", "macro_insert", props, f"ledger:{fig.display}", [("land", None, fig.t0)],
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
        if re.search(r"\b(?:spend|spends|spent|spending|redeem\w*|cash(?:es|ed)? in|pay|pays|paid)\b[^.]{0,24}\bmiles\b|"
                     r"\bmiles\b[^.]{0,12}\b(?:on|for) (?:a|the|your|his|her) (?:seat|ticket|flight)", low):
            fields.append(["FARE", "MILES"])   # "when you spend those miles on a seat" (ep01): an award seat
        # a count of the tickets themselves ("three thousand and nine reservations"), never another count the line
        # says ("He hadn't bought one in twenty one years" printed COUNT 21 on a ticket, ep02 u003)
        tc = next((c for c in counts if c.spoken and re.search(
            re.escape(c.spoken) + r"\s+(?:[a-z]+\s+)?(?:tickets?|reservations?|bookings?|seats?|boarding passes|"
                                  r"passes|flights?)\b", u.text, re.I)), None)
        if tc is not None:
            fields.append(["COUNT", f"{tc.value:,.0f}"])
        word = m.group(0).lower()
        noun = ("RESERVATION" if word.startswith(("reserv", "book")) else "PASS" if word.startswith("pass")
                else "BOARDING PASS" if "boarding" in word else "TICKET")
        props = {"kind": "ticket", "title": noun, "fields": fields[:4]}
        if kicker:
            props["kicker"] = kicker
        if t - u.start <= max(2.5, 0.6 * u.dur) and fields:
            # a ticket with nothing on it but its name says nothing (ep02 u003 TICKET, u071 RESERVATION): only a
            # ticket the line fills in (a class, a place, a seat, a count) is offered. The same face twice is one
            # picture: keyed by what it says
            key = "ticket:" + "|".join(v for _, v in fields[:4])   # TICKET or RESERVATION, the same SEAT COMPANION
            out.append(Cand("", "", "graphic", "macro_insert", props, key, [("hit", None, t)],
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


# a type card is a self-standing phrase (studio/editorial/plan_lint.card_words): a whole sentence, a whole clause, or
# the noun phrase / clause that closes a clause, cut only where the narration's own grammar allows: after a clause
# conjunction, a preposition or a verb, never after a determiner or a noun (salad_back: 'SAID FORGED RECEIPTS SHOWED',
# 'OUT TO BE CONNECTION ENOUGH', 'SIZE LANDS ON SOMEBODY' after 'that', 'SUBSIDIARIES HAD ISSUED SOME')
_CLAUSE_CONJ = {"and", "but", "so", "because", "when", "while", "until", "after", "before", "if", "though",
                "although", "since", "where", "yet", "or", "once", "unless", "whether"}
_VERBS = {"is", "are", "was", "were", "be", "been", "has", "had", "have", "do", "does", "did", "gives", "gave", "takes",
          "took", "makes", "made", "holds", "held", "pays", "paid", "owes", "owed", "says", "said", "shows", "showed",
          "gets", "got", "keeps", "kept", "leaves", "left", "builds", "built", "puts", "put", "finds", "found",
          "becomes", "became", "means", "meant", "calls", "call", "explain", "explains", "covers", "cover", "carries",
          "count", "counts", "need", "needs", "wanted", "wants", "lends", "lent", "issues", "sells", "sold", "buys",
          "bought", "enforce", "enforces", "help", "helps", "build", "pay", "hold", "take", "give", "make", "show",
          "advances", "borrows", "borrow", "signs", "owns", "lose", "loses", "lost", "spends", "spent"}
_NP_HEAD = {"the", "a", "an", "this", "these", "those", "his", "her", "its", "their", "our", "every", "each", "some",
            "no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "most", "all", "half",
            "another", "other", "many", "much", "more", "such", "both", "few", "several"}
_PRONOUN_SUBJ = {"it", "he", "she", "they", "we", "you", "i", "there", "nobody", "somebody", "everyone", "everything",
                 "nothing", "someone"}
_CUT_PREPS = _PREP | {"as", "against", "to", "about", "toward", "towards", "without", "within", "onto", "upon", "per"}
_DETERMINERS = {"the", "a", "an", "that", "this", "these", "those", "its", "his", "her", "their", "our", "my", "your",
                "every", "each", "no", "any", "some", "whose"}
_PARTICLES = {"out", "up", "off", "down", "away", "back"}
# a clause after these is not a fact the line states: it had not happened ("before he could fly"), it may not
# ("if American determines", "unless ...") or it is an open question ("whether ...")
_IRREALIS = {"before", "if", "unless", "whether"}
# verbs that take a wh-clause as their object: "saw where this was going and raised the price" is no clause of its
# own after "where" (ep02 u049)
_WH = {"where", "what", "how", "why", "whether", "if", "who"}
_WH_EVER = {"whatever", "whoever", "whichever", "wherever", "whenever", "however", "whatsoever"}
_WH_VERBS = {"saw", "see", "sees", "seen", "know", "knew", "knows", "known", "ask", "asked", "asks", "wonder",
             "wondered", "understood", "understand", "learned", "learnt", "realised", "realized", "decide", "decided",
             "showed", "show", "told", "tell", "explain", "explained", "found", "find", "figure", "figured", "matter"}
_OBJ_PRONOUN = {"it", "him", "them", "us", "me"}
# a figure's qualifier: the card never starts just after one ("more than | a million dollars a year" is not "A
# MILLION DOLLARS A YEAR", ep02 u061)
_QUALIFIERS = {"than", "about", "nearly", "almost", "roughly", "around", "over", "under", "approximately", "some"}
# a reporting clause set off by commas ("Paragraph twelve, she found, was ...", ep02 u094) is no card
_REPORTING = re.compile(r"^(?:he|she|they|it|we|i|you|[A-Z][a-z]+)\s+(?:said|says|found|finds|wrote|writes|added|adds|"
                        r"argued|argues|noted|notes|thinks|thought|believed|believes|claimed|claims|admitted|recalled|"
                        r"told \w+|explained|insisted)$")
_POSSESSIVE = {"its", "his", "her", "their", "our", "my", "your"}
_FIRST_PERSON = re.compile(r"^i(?:'(?:ve|m|d|ll))?$", re.I)


# a card never leads with a possessive or an object pronoun: its antecedent is in the narration, not on the card, so
# "ITS NEW PRESIDENT" (ep02 u014) and "ITS OWN BORROWING" (salad_back u026) read as fragments. A card cannot name the
# antecedent before its first word, so the rule has no exception; the line's clause or another shot stands in
_PRONOUN_LEAD = {"its", "his", "her", "their", "them", "him", "theirs", "hers"}
# verbs that take two objects: a card cut just after one starts on the indirect object ("hand | one side that kind of
# power", ep02 u095)
_DITRANS = {"give", "gives", "gave", "given", "giving", "hand", "hands", "handed", "sell", "sells", "sold", "send",
            "sends", "sent", "offer", "offers", "offered", "show", "shows", "showed", "tell", "tells", "told", "owe",
            "owes", "owed", "lend", "lends", "lent", "grant", "grants", "granted", "pay", "pays", "paid", "promise",
            "promised", "promises", "cost", "costs", "buy", "buys", "bought", "get", "gets", "got", "leave", "leaves",
            "left", "bring", "brings", "brought", "teach", "taught", "deny", "denied", "allow", "allowed", "award",
            "awarded"}
_DEMONSTRATIVE = {"that", "this", "these", "those"}


def pronoun_led(card: str) -> bool:
    """Whether a card's first word is a possessive or object pronoun whose antecedent is off the card."""
    ws = card.split()
    return bool(ws) and norm(ws[0]) in _PRONOUN_LEAD


def _indirect_object(prev: str, sub: list[str]) -> bool:
    """After a verb of two objects, whether the words open on the indirect object and run straight into the direct one
    ('one side that kind of power' of 'hand one side that kind of power'): the first object is no phrase of its own.
    A relative clause ('the bank that lent the money') has a verb after its 'that'."""
    if norm(prev) not in _DITRANS or len(sub) < 4 or any(w[-1:] in ",;:" for w in sub[:2]):
        return False
    a, b, c, d = (norm(x) for x in sub[:4])
    return (a in _NP_HEAD or a in _DETERMINERS) and b.isalpha() and b not in _VERBS | _CUT_PREPS | _CLAUSE_CONJ and \
        c in _DEMONSTRATIVE | _POSSESSIVE | {"the", "a", "an"} and d.isalpha() and d not in _VERBS and \
        not d.endswith(("ed", "ing")) and d not in _PRONOUN_SUBJ | _CUT_PREPS


def _double_object(sub: list[str]) -> bool:
    """Whether the words hold two noun phrases back to back, the indirect object and the object of a verb the cut
    left behind ('the airline its argument' of 'give the airline its argument', 'it the expensive way' of 'learn
    it the expensive way', ep02)."""
    if len(sub) < 3 or sub[0][-1:] in ",;:" or sub[1][-1:] in ",;:":
        return False
    a, b, c = norm(sub[0]), norm(sub[1]), norm(sub[2])
    # the head itself is the first object: a verb inside the span ("handed him a letter") is fine
    if a in _OBJ_PRONOUN and b in {"the", "a", "an"} | _POSSESSIVE:
        return True
    return a in _DETERMINERS and c in _POSSESSIVE and b.isalpha() and \
        b not in _CUT_PREPS | _VERBS | _CLAUSE_CONJ | _LEAD | _DETERMINERS and not b.endswith(("ed", "ing", "ly"))


def _may_cut_before(prev: str, first_raw: str) -> bool:
    """Whether a card may start at `first_raw` with the narration's `prev` word dropped: after a clause conjunction
    (the rest is a clause), or after a preposition or a verb when what follows opens a noun phrase."""
    p, f = norm(prev), norm(first_raw)
    if p in _DETERMINERS or f in _PARTICLES or prev.endswith("'s"):
        return False
    if p in _IRREALIS:
        return False     # "Before he could fly": the clause after it did not happen ('HE COULD FLY', ep02)
    opens_np = f in _NP_HEAD or first_raw[:1].isupper() or first_raw[:1].isdigit()
    if p in _CLAUSE_CONJ or p == "then":
        # after "and"/"because" (or "and then"): a clause (its subject first), not a verb whose subject the card drops
        return prev[-1:].isalpha() and (opens_np or f in _PRONOUN_SUBJ)
    verbish = p in _VERBS or (len(p) > 4 and (p.endswith("ed") or p.endswith("ing")))
    # after a verb, a bare noun or adjective opens its object too ("advances huge sums against them")
    bare = f.isalpha() and f not in _VERBS | _CUT_PREPS | _CLAUSE_CONJ | _DETERMINERS | _PRONOUN_SUBJ | _LEAD | \
        {"itself", "themselves", "himself", "herself", "them", "him", "us", "me", "sure", "out", "up"} and \
        not f.endswith("ly") and not f.endswith("ing") and not f.endswith("ed")
    bare = bare and (p in _VERBS or p.endswith("ed"))   # "its filing told ...": an -ing word may be the noun
    # after a copula a bare word is a predicate with its subject cut off ("[a receipt is] worth the oil")
    bare = bare and p not in {"is", "are", "was", "were", "be", "been", "has", "had", "have", "do", "does", "did"}
    return (opens_np and p in _CUT_PREPS) or (verbish and (opens_np or bare))


def _opens_phrase(first_raw: str) -> bool:
    """Whether a comma-separated part starts like a clause or a noun phrase (not a verb or participle: 'rests on the
    receipts', 'added into a single total' continue a subject the card would not show)."""
    f = norm(first_raw)
    return (f in _NP_HEAD or f in _CLAUSE_CONJ or f in _LEAD or f in _PRONOUN_SUBJ or f in _CUT_PREPS or
            first_raw[:1].isupper() or first_raw[:1].isdigit())


def _after_colon(sent: str, part: str) -> bool:
    """Whether `part` is what a colon introduces ("a name for this: adverse selection"): a phrase of its own."""
    i = sent.find(part)
    return i > 0 and sent[:i].rstrip().endswith(":")


_NAMES_TERM = re.compile(r"(?:\b(?:called|named|known as|termed|dubbed)|:)\s*[\"']?$", re.I)


def card_phrases(text: str, limit: int = 28, context: str = "", open_np: bool = False) -> list[str]:
    """The line's self-standing phrases that fit a type card, best first (see card_text). `context`: the narration
    around the line (the lines before), so a modifier the narration also says inside a longer noun phrase is seen
    as lifted out of it ('VALID AND FORGED' of 'valid and forged warehouse receipts', salad_back u095)."""
    from .intent import STOP, VAGUE
    text = re.sub(r"\s+", " ", text.replace("“", '"').replace("”", '"')).strip()
    scored: dict[str, float] = {}
    sentences = [x.strip() for x in re.split(r"(?<=[.!?])\s+", text) if x.strip()]
    for k, sent in enumerate(sentences):
        # a line is often cut from a longer sentence: its last sentence may run on into the next line and its first
        # may be the tail of the last; such an edge is a cut, not a phrase's own end or head
        open_end = k == len(sentences) - 1 and not re.search(r"[.!?][\"')\]]*$", sent)
        open_head = k == 0 and sent[:1].islower()
        parts = [c.strip(" ,;:-—\"'") for c in re.split(r"[,;:—]|\s-\s|\"", sent)]
        parts = [c for c in parts if c]
        whole = sent.strip(" .!?\"'")
        units = [(whole, 2.4, not open_end, not open_head)] + \
            [(c.strip(" .!?"), 1.4, not (open_end and n == len(parts) - 1),
              not (open_head and n == 0) and (n == 0 or _opens_phrase(c.split()[0]) or _after_colon(sent, c)))
             for n, c in enumerate(parts) if len(parts) > 1]
        for phrase, bonus, end_ok, head_ok in units:
            ws = phrase.split()
            if not end_ok or len(ws) < 2:
                continue
            for i in range(len(ws) - 1):
                # open_np: a line cut from a longer sentence may still open on a whole noun phrase ("the fund
                # arranged with the banks", salad_back u141); clause_card asks for it, the type card's first pick not
                if i == 0 and (not (head_ok or (open_np and norm(ws[0]) in ("the", "a", "an"))) or
                               norm(ws[0]) in _CLAUSE_CONJ | _LEAD):
                    continue    # "and the oil is in Bayonne": the clause without its conjunction is the card
                weak_head = False
                if i > 0 and ws[i - 1][:1].isupper() and ws[i][:1].isupper():
                    continue    # inside a name ("Stock | Exchange's own member firm")
                if i > 0 and norm(ws[i - 1]) in _QUALIFIERS and (norm(ws[i]) in ("a", "an", "one") or
                                                                    ws[i][:1].isdigit() or norm(ws[i]) in _NP_HEAD):
                    continue    # "more than | a million dollars": the amount without its qualifier misstates it
                if i == 0 and _REPORTING.match(phrase):
                    continue    # "she found": a reporting aside, not a statement
                if i > 0 and not _may_cut_before(ws[i - 1], ws[i]):
                    # the last tier: a head cut the narration's punctuation allows (not off a determiner, a
                    # possessive or a particle's verb), used only when the line has no better phrase
                    p0 = ws[i - 1]
                    if norm(p0) in _DETERMINERS or p0.endswith("'s") or norm(ws[i]) in _PARTICLES or \
                            norm(p0) in {"is", "are", "was", "were", "be", "been"}:
                        continue
                    f0 = norm(ws[i])
                    if not (f0 in _NP_HEAD | _PRONOUN_SUBJ or ws[i][:1].isupper() or
                            (norm(p0) in ("and", "or") and not f0.endswith(("ing", "ed")))):
                        continue    # a verb or adverb head is a predicate with no subject ("cost more each year")
                    weak_head = True
                if i > 0 and norm(ws[i]) not in _NP_HEAD and not ws[i][:1].isupper() and \
                        any(norm(w) in _PRONOUN_SUBJ for w in ws[i + 1:i + 3]):
                    continue    # "made sure it was on the list": a clause opens inside, the card would split it
                if weak_head and (norm(ws[i]) in _PRONOUN_SUBJ | _OBJ_PRONOUN or _FIRST_PERSON.match(ws[i])):
                    continue    # "IT THE EXPENSIVE WAY", "I'VE SEEN DOESN'T SAY" (ep02): a pronoun the cut orphaned
                if i >= 2 and norm(ws[i - 1]) in _WH and norm(ws[i - 2]) in _WH_VERBS:
                    continue    # "saw where | this was going": the clause is the verb's object, not a statement
                if i > 0 and norm(ws[i - 1]) in _WH_EVER:
                    continue    # "whatever | the way out allows" (ep02 u115): the clause is the wh-word's, not a statement
                sub = ws[i:]
                if norm(sub[0]) in _PRONOUN_LEAD:
                    continue    # "ITS NEW PRESIDENT": the antecedent is off the card
                if i > 0 and _indirect_object(ws[i - 1], sub):
                    continue    # "hand | one side that kind of power": two objects with their verb cut off
                if any(w[-1:] in ":;" for w in sub[:-1]) or _double_object(sub):
                    continue    # across a colon ('THIS: ADVERSE SELECTION'), or two objects with their verb cut off
                span = " ".join(sub)
                if len(span) > limit:
                    continue
                last, first = norm(sub[-1]), norm(sub[0])
                closes = (last in ("it", "them") and len(sub) >= 4) or \
                    (last == "kind" and len(sub) >= 3 and norm(sub[-2]) in _DETERMINERS) or \
                    (last in _PARTICLES | {"in"} and len(sub) >= 3 and (first in _NP_HEAD or sub[0][:1].isupper()))
                if (last in _WEAK_END and not closes) or \
                        (last in VAGUE and len(sub) < 3):
                    continue
                content = [w for w in sub if norm(w) not in STOP and norm(w) not in VAGUE and len(norm(w)) > 2]
                if not content:
                    continue
                sc = 0.55 * len(content) + (bonus if i == 0 else 0.0)
                sc -= 0.8 if first in _LEAD else 0.0
                if first in _CUT_PREPS and len(sub) <= 4 and not any(ch.isdigit() for ch in span) and \
                        not _MONTH.search(span) and not (first == "as" and "as" in map(norm, sub[2:])):
                    continue    # a bare adverbial says nothing on its own ("IN NEW YORK", "FOR ITS PART")
                sc -= 0.6 if i > 0 else 0.0
                sc -= 0.4 if len(sub) < 3 else 0.0
                sc -= 6.0 if weak_head else 0.0
                span = span.strip(" ,.;:").rstrip("'\"")
                scored[span] = max(scored.get(span, -1e9), sc)
    said = re.sub(r"\s+", " ", f"{context} {text}").lower()
    G = gazetteer()

    def lifted(p: str) -> bool:
        # said elsewhere straight into more words of a noun phrase: the card is that phrase's modifier
        return bool(re.search(r"(?<![\w'])" + re.escape(p.lower()) + r" (?!and\b|or\b|but\b|to\b|of\b)[a-z]", said))

    def bare_place(p: str) -> bool:
        # a place name alone says nothing a map does not ('NEW YORK', salad_back u108)
        return re.sub(r"^the ", "", p.lower()) in G

    scored = {p: sc for p, sc in scored.items() if not lifted(p) and not bare_place(p)}
    ranked = sorted(scored.items(), key=lambda x: -x[1])
    best = [p for p, sc in ranked if sc > -3.0]
    return best or [p for p, _ in ranked][:1]     # the weak tier (one phrase) only when nothing stands on its own


def card_text(text: str, limit: int = 28, context: str = "") -> str:
    """The words of a line that work as a type card on their own: a short complete sentence, else a whole clause,
    else the noun phrase or clause that closes a clause, cut where the grammar allows (_may_cut_before). Never a
    dangling fragment ("CADE'S TEAM PULLED", "SUBSIDIARIES HAD ISSUED SOME"); '' when the line has none."""
    ps = card_phrases(text, limit, context)
    return ps[0] if ps else ""


WEAK_CARD_WORDS = 2      # a card of this many words or fewer (articles aside), with no figure and no name, says nothing
CLAUSE_CARD_LIMIT = 40   # how long a whole clause may run on a type card (two balanced lines of the display face)


def _at_sentence_start(text: str, i: int) -> bool:
    return i == 0 or bool(re.search(r"[.!?][\"')\]]*\s*$", text[:i]))


def weak_card(phrase: str, text: str = "") -> bool:
    """Whether a type card tells the viewer nothing new: two words or fewer (articles aside), no figure, no name
    ("THE RECEIPTS", "A BANK", "THE HOLE", salad_back). A word capitalised mid-sentence in `text` is a name
    ("Haupt's customers", "American Express")."""
    ws = [w for w in phrase.split() if norm(w) not in ("a", "an", "the")]
    if len(ws) > WEAK_CARD_WORDS or re.search(r"\d", phrase):
        return False
    i = text.lower().find(phrase.lower()) if text else -1
    if i > 0 and _NAMES_TERM.search(text[:i]):
        return False     # the term the line names ("a name for this: adverse selection", "a department called ...")
    for k, w in enumerate(phrase.split()):
        if w[:1].isupper() and not (k == 0 and (i < 0 or _at_sentence_start(text, i))):
            return False
    return True


def clause_card(text: str, context: str = "") -> str:
    """The strongest whole clause of the line that fits CLAUSE_CARD_LIMIT and is not weak: a phrase that opens where a
    clause opens (the sentence's start, after a comma or a clause conjunction), so its subject comes with it ("THE
    FIRST LINE COUNTS THE PAPER", "THE LOSS SAT BETWEEN THE TWO COUNTS"); never one cut after a preposition ("NEWARK
    INDICTED ANTHONY DEANGELIS" of "a grand jury in Newark indicted ..."). '' when there is none."""
    flat = re.sub(r"\s+", " ", text.replace("\u201c", '"').replace("\u201d", '"')).strip()
    for p in card_phrases(flat, CLAUSE_CARD_LIMIT, context, open_np=True):
        if weak_card(p, flat):
            continue
        i = flat.lower().find(p.lower())
        if i < 0:
            continue
        before = flat[:i].rstrip()
        prev = norm(before.split()[-1]) if before.split() else ""
        if _at_sentence_start(flat, i) or before.endswith((",", ";", ":", "\u2014")) or prev in _CLAUSE_CONJ | _LEAD:
            return p
    return ""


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


__all__ = ["Places", "gazetteer", "place_candidates", "macro_candidates", "quote_candidates", "card_text", "card_phrases", "pronoun_led", "MOVE_VERBS"]
