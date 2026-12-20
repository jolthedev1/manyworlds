"""Step 3 of VISUAL_AUDIT §4.2: candidate moves per unit, each with an eligibility predicate, a relevance score and
the reason it was considered. This module IS the decision table (docs/SHOT_PLANNER.md lists it row by row):

| when the unit ...                                              | move                       | never                           |
|----------------------------------------------------------------|----------------------------|---------------------------------|
| reads a document verbatim (a run of >= 4 content words)        | doc_pull, highlight on the | a doc pull for a loose          |
|                                                                | spoken words, captions off | paraphrase (two texts at once)  |
| paraphrases a passage that is on file                          | doc_pull, highlight on the | -                               |
|                                                                | key noun / printed figure  |                                 |
| fires a diagram state (mechanism event)                        | diagram_change, land on    | a state change anywhere else    |
|                                                                | the element's word         |                                 |
| names a diagram element after the diagram is built             | diagram_punch (focus there)| the same frame twice            |
| speaks a key figure (money, %, ¢) <= 1.2 s into the unit       | hero_ink; hero_field only  | a hero card that opens > 1.2 s  |
|                                                                | for the chapter's biggest  | before its number (spoiler)     |
| speaks a figure comparable to one said just before             | chart_versus (comparison)  | delta bars from a baseline      |
| speaks 2-3 percentages of different things                     | chart_versus (bars, horiz.)|                                 |
| names a person with a portrait in the library                  | portrait_frame             | a plate                         |
| shares words with a licensed photo / clip                      | photo_print / photo_full / | a plate (generated honesty)     |
|                                                                | footage_full               |                                 |
| is abstract (no figure, no mechanism, no document)             | plate_scene (metaphor      | a plate for a figure or a       |
|                                                                | family first), <= 1 / 2 min| mechanism                       |
| repeats a line READ >= 90 s earlier                            | callback (doc, new         | the same highlight again        |
|                                                                | highlight, no page)        |                                 |
| asks the film's question                                       | text_card (<= 1 per act)   | a text card held > 4.5 s        |

Every candidate is built as the render-plan beat it would become, then classified with `variety.classify`, so the
planner and the lint can never disagree about what a shot IS.
"""
from __future__ import annotations

import difflib
import math
import re
from collections import Counter
from dataclasses import dataclass, field, replace

from ..editorial.variety import classify, load_rules
from .inputs import norm, screen_credit
from .charttitles import chart_title, ledger_title
from .intent import STOP, VAGUE, is_key_figure
from .model import Asset, Evidence, Figure, Inputs, Unit

PAST_WORDS = re.compile(r"\b(history|historic|decades?|century|founded|since the|in the (?:19|20)\d0s|"
                        r"old|vintage|originally|back then|for years)\b", re.I)
DOC_WORDS = re.compile(r"\b(annual report|filing|10-K|8-K|earnings release|press release|investor presentation|"
                       r"presentation|quarterly report|prospectus|the paperwork|the contract|the deal documents?)\b", re.I)

STAGE_WORLDABLE = {"hero_number", "photo_prop", "portrait_frame", "doc_quote", "comparison", "bar_chart", "timeline",
                   "portrait_roster", "name_wall"}


LITERAL_WRONG = "a literal picture that does not show the line's idea"


@dataclass
class Cand:
    move: str
    family: str
    kind: str                       # graphic | image | video
    component: str | None
    props: dict
    asset: str | None               # the reuse key ("photo:<id>", "clip:<id>@<offset>", "ev:<id>", "plate:<name>")
    syncs: list[tuple[str, str | None, float]]
    relevance: float
    why: str
    provenance: str = "coded"
    real: bool = False
    moving: bool = False
    texts: list[str] = field(default_factory=list)
    highlight: str = ""
    credit: str | None = None
    media: dict = field(default_factory=dict)
    camera: str = "push"            # push | none | focus
    designed: bool = True           # the realised beat will carry a designed camera move
    callback: bool = False
    figure: Figure | None = None
    diagram: dict | None = None     # {state, from_state, focus, from_focus, hidden: [...]} for the chain
    captions_off: tuple[float, float] | None = None
    slot: str | None = None
    ground: str = "stage"
    # the look system's world (Vault, Desk, Archive, Map Room, Street, Spotlight; studio/look.py when it lands):
    # None = the component's default ground. Set per candidate by a world pass; the search can score rotation on it.
    world: str | None = None
    metaphor: bool = False
    # a real picture CLIP says does not show the line's idea (literal-but-wrong): never forced by a budget or a world
    literal_wrong: bool = False
    # a deliberate second showing of a picture ("photo:<id>", the key of its first use): the search allows it only
    # >= REPRISE_GAP_S after that first use, on a line naming what the first line named (reprise_words), once
    reprise: str = ""
    reprise_words: tuple = ()
    # a diagram shot offered only so a line does not fall to a type card (a relight, or a spotlight straight after
    # another diagram shot on a line whose card says something): the search never lets it take a real picture's place
    stand_in: bool = False

    @property
    def label(self) -> str:
        return self.move


# ---------------------------------------------------------------- text similarity (assets <-> narration)


def _beat_fit(units, u, beats) -> float:
    """Relevance nudge for a plate drawn for named paragraphs: +0.12 on one of them, +0.04 next to one, -0.08 elsewhere
    (0 when the plate names none). Without it scarce plates land on the first line that fits, not where they belong."""
    if not beats:
        return 0.0
    beats = {str(b) for b in beats}
    if u.para in beats:
        return 0.12
    order = list(dict.fromkeys(v.para for v in units))
    pos = {p: k for k, p in enumerate(order)}
    k = pos.get(u.para)
    if k is not None and any(abs(pos[b] - k) == 1 for b in beats if b in pos):
        return 0.04
    return -0.08

def _stem(t: str) -> str:
    t = norm(t)
    return t[:6] if len(t) > 6 else t


def _bag(text: str) -> list[str]:
    return [_stem(w) for w in re.split(r"[\s\-—/,.;:!?()\"“”'’]+", text) if len(norm(w)) >= 3 and norm(w) not in STOP
            and norm(w) not in VAGUE]


LEDGER_VERBS = re.compile(r"\b(borrow(?:ed|ing)?|rais(?:ed|ing)|lent|lend|loans?|secured|financ(?:ing|ed)|pledged|"
                          r"owe[ds]?|debt)\b", re.I)
RATE = re.compile(r"\b(a|per|every|each)\s+(day|minute|hour|week|month|year|second)\b", re.I)
TOTAL_WORDS = re.compile(r"\b(total|combined|together|in all|altogether|all told|three airlines|between them)\b", re.I)
_NUMW = {"one": 1, "a": 1, "an": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
         "nine": 9, "ten": 10, "twelve": 12, "twenty": 20, "hundred": 100, "a hundred": 100}
ONE_IN_N = re.compile(r"\b(one|a|an|two|three|four|five|\d+)\s+((?:[a-z]+\s+){0,2}?)(in|out of)\s+"
                      r"(two|three|four|five|six|seven|eight|nine|ten|twelve|twenty|a hundred|\d+)\b", re.I)


LENDERS = re.compile(r"goldman|morgan stanley|barclays|citi|jpmorgan|bank", re.I)


def _subject(units: list[Unit], v: Unit) -> str | None:
    """The company a money line is about: an organisation named in the line or the one before it in the paragraph
    (lenders are the counterparty, not the subject)."""
    for w in (v, units[v.idx - 1] if v.idx > 0 and units[v.idx - 1].para == v.para else None):
        if w is None:
            continue
        orgs = [e.name for e in w.intent.entities if e.kind == "org" and not LENDERS.search(e.name)]
        if orgs:
            return orgs[0]
    return None


def _rate(text: str) -> str:
    """'day' for "a day", '' for a stock (a per-minute and a per-day figure are not one scale)."""
    m = RATE.search(text)
    return m.group(2).lower() if m else ""


def _count_word(w: str) -> int | None:
    w = w.strip().lower()
    return int(w) if w.isdigit() else _NUMW.get(w)


# ---------------------------------------------------------------- named entities (picture <-> line)

# Capitalised words that do not name anyone: sentence furniture, calendar words, and the generic halves of names
# ("United Airlines" and "Delta Air Lines" are told apart by United / Delta, not by Airlines).
NOT_NAMES = {"the", "a", "an", "and", "but", "or", "so", "in", "on", "at", "of", "for", "to", "by", "with", "from",
             "i", "it", "its", "this", "that", "these", "those", "he", "she", "they", "we", "you", "his", "her",
             "their", "our", "your", "if", "when", "then", "now", "no", "not", "yes", "one", "two", "three",
             "january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
             "november", "december", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
             "airlines", "airline", "air", "lines", "bank", "banks", "inc", "corp", "corporation", "company", "co",
             "group", "holdings", "hq", "headquarters", "building", "tower", "plc", "llc", "ltd", "file", "photo",
             "image", "street", "avenue", "city", "state", "states", "united states", "us", "usa", "u.s."}
_TOK = re.compile(r"[A-Za-z][A-Za-z.&'’-]*")
# Places do not decide a mismatch (a harbour in the Caymans may illustrate a line about the lenders' company there):
# the named-entity rule is about who (a company, a person). A capitalised run after in/at/near/from is a place, and so
# are these.
PLACES = {"new", "york", "chicago", "hare", "o'hare", "washington", "london", "hawaii", "california", "texas", "florida",
          "delaware", "cayman", "caymans", "islands", "island", "georgetown", "denver", "houston", "newark", "atlanta",
          "dallas", "san", "francisco", "los", "angeles", "boston", "seattle", "america", "europe", "asia", "paris",
          "tokyo", "desert", "mojave", "arizona", "virginia"}


def _places(text: str) -> set[str]:
    out = {m.lower() for m in re.findall(r"\b(?:in|at|near|from|over)\s+((?:[A-Z][\w'’-]*\s*)+)", text or "")
           for m in m.split()}
    return {re.sub(r"['’]s$", "", w).strip(".,") for w in out}


def _name_tokens(text: str, proper: set[str] | None = None) -> set[str]:
    """The proper-name tokens of `text` (lowercased, possessives cut): capitalised words not at a sentence start,
    and a sentence-initial one when `proper` (the narration's own names) knows it or the next word is a name too."""
    out: set[str] = set()
    for sent in re.split(r"(?<=[.!?:;])\s+|\n+|\s+[-—–]\s+|[(\"“”]", text or ""):
        toks = _TOK.findall(sent)
        for k, t in enumerate(toks):
            w = re.sub(r"['’]s$", "", t).strip(".'’-")
            low = w.lower()
            if not w or not w[0].isupper() or low in NOT_NAMES or len(low) < 3 or "'" in low or "’" in low:
                continue
            if k == 0:
                nxt = toks[1] if len(toks) > 1 else ""
                if not ((proper and low in proper) or (nxt[:1].isupper() and nxt.lower() not in NOT_NAMES)):
                    continue
            out.add(low)
    return out


class Matcher:
    """IDF-weighted overlap between a unit's words (and its paragraph's, at half weight) and an asset's text."""

    def __init__(self, inp: Inputs, units: list[Unit]):
        # named entities: the narration's own proper names, the facts that link two names (a picture of one may
        # illustrate a line about the other only through such a link)
        script = " ".join(u.display for u in units)
        lower_words = {w for w in re.findall(r"[a-z][a-z'’-]*", script) if w[0].islower()}
        self.proper = {n for n in _name_tokens(script) if n not in lower_words}   # a name is never said lowercase
        self._facts = [(f.para, " ".join([f.claim] + list(f.quotes)).lower()) for f in inp.facts]
        self.unit_people = {u.idx: {t.lower() for e in u.intent.entities if e.kind == "person" for t in e.name.split()}
                            for u in units}
        self.unit_names = {u.idx: ((_name_tokens(u.display, self.proper) & self.proper) |
                                   {t.lower() for e in u.intent.entities if e.kind != "place" for t in e.name.split()
                                    if t.lower() not in NOT_NAMES}) - PLACES
                           for u in units}
        self.asset_names = {a.id: _name_tokens(a.text, self.proper) - PLACES - _places(a.text) for a in inp.assets}
        docs = [_bag(a.text) for a in inp.assets] + [_bag(u.text) for u in units]
        df = Counter(t for d in docs for t in set(d))
        n = len(docs)
        self.idf = {t: math.log((n + 1) / (c + 1)) + 0.5 for t, c in df.items()}
        self.abag = {a.id: set(_bag(a.text)) for a in inp.assets}
        para: dict[str, list[str]] = {}
        for u in units:
            para.setdefault(u.para, []).extend(_bag(u.text))
        self.para = {k: set(v) for k, v in para.items()}
        self.rel = None   # embed.Relevance, set by the planner when the model is available

    def entity_conflict(self, u: Unit, a: Asset) -> str:
        """'' when the picture may illustrate the line; else why not: the picture names someone (a company, a person,
        a place) and the line names someone else, and no fact links the two. The link must be one the line's own
        paragraph rests on (its facts): that Goldman lent to United somewhere in the film does not make a Goldman
        HQ photo a picture of "a United bankruptcy". A person is linked through any fact (Kirby is United's chief
        executive in every paragraph)."""
        mine = self.unit_names.get(u.idx) or set()
        theirs = self.asset_names.get(a.id) or set()
        if not mine or not theirs or mine & theirs:
            return ""
        people = (self.unit_people.get(u.idx) or set()) | {t.lower() for p in a.people for t in p.split()}
        anywhere = bool((mine | theirs) & people)
        for para, text in self._facts:
            if not (anywhere or para == u.para):
                continue
            if any(re.search(rf"\b{re.escape(x)}\b", text) for x in mine) and \
                    any(re.search(rf"\b{re.escape(y)}\b", text) for y in theirs):
                return ""
        return (f"the picture names {', '.join(sorted(theirs))}; the line names {', '.join(sorted(mine))} "
                "(no fact links them)")

    def score(self, u: Unit, a: Asset) -> tuple[float, list[str]]:
        own = set(_bag(u.text + " " + " ".join(e.name for e in u.intent.entities)))
        ctx = self.para.get(u.para, set()) - own
        ab = self.abag.get(a.id, set())
        hit = own & ab
        w = sum(self.idf.get(t, 1.0) for t in hit) + 0.4 * sum(self.idf.get(t, 1.0) for t in ctx & ab)
        norm_ = math.sqrt(sum(self.idf.get(t, 1.0) for t in ab) + 1.0) * 1.6
        return min(1.0, w / norm_), sorted(hit)[:4]


# ---------------------------------------------------------------- building a candidate as a beat

def beat_of(c: Cand, start: float, end: float, fps: int = 30) -> dict:
    """The render-plan beat a candidate becomes (enough of it for classify / the lint)."""
    b = {"id": "x", "start_frame": int(round(start * fps)), "duration_frames": max(1, int(round(end * fps)) - int(round(start * fps))),
         "kind": c.kind, "credit": c.credit, "sync": [{"frame": max(0, int(round((t - start) * fps))), "event": e, "target": tg}
                                                       for e, tg, t in c.syncs]}
    if c.component:
        b["graphic"] = {"component": c.component, "props": c.props}
    else:
        b["src"] = "x"
    if c.callback:
        b["callback"] = True
    return b


def finish(c: Cand, u: Unit, R: dict) -> Cand:
    """Fill move/family from the beat the candidate becomes, and the derived flags."""
    b = beat_of(c, u.start, u.end)
    mt = (c.media or {}).get("type")
    side = ({"kind": "evidence"} if mt == "page" else {"kind": "print", "src": c.asset} if mt == "print"
            else {"kind": "still", "src": c.asset} if c.kind == "image"
            else {"kind": "footage", "src": c.asset} if c.kind == "video" else None)
    c.move, c.family = classify(b, side, R)
    c.real = c.move in R["real_picture_moves"] and c.provenance == "real"
    c.moving = c.move in R["moving_footage_moves"] and c.provenance == "real"
    p = c.props or {}
    c.slot = "left" if c.component == "doc_quote" else (p.get("side") or p.get("position")
                                                        if (p.get("side") or p.get("position")) in ("left", "right") else None)
    c.ground = "accent" if c.move == "hero_field" else ("picture" if not c.component or c.move in ("plate_scene", "plate_motion") else "stage")
    return c


def fix_syncs(c: Cand, u: Unit, words, R: dict) -> Cand | None:
    """Put every nameable sync on the spoken mention the term-sync lint will find for it (studio.editorial
    .sync_lint: the mention nearest the sync, within the lint's search span). A mention before the shot starts
    cannot be landed: an optional land (a comparison's earlier side, an earlier timeline node) is dropped, any
    other makes the candidate ineligible (None)."""
    from ..editorial.sync_lint import mentions, sync_targets
    S = R["sync"]
    keep = []
    for ev, tg, t in c.syncs:
        b = beat_of(replace(c, syncs=[(ev, tg, t)]), u.start, u.end)
        tt = sync_targets(b)
        if not tt or not words:
            keep.append((ev, tg, t))
            continue
        hits = mentions(tt[0], words, u.start - S["search_before_s"], u.end + S["search_after_s"])
        if not hits:
            keep.append((ev, tg, t))
            continue
        m = min(hits, key=lambda h: abs(h - t))
        if u.start - 0.05 <= m <= u.end - 0.25:
            keep.append((ev, tg, max(u.start, m)))
        elif m < u.start and m >= u.start - S["lag_max_s"]:
            keep.append((ev, tg, u.start))
        elif c.component == "timeline" and u.start - 0.05 <= t <= u.end - 0.25:
            # the node's date is said in the line (the dated event's own word time): its figures ("7" of "Jul 7,
            # 2025") may also be heard outside the shot, which is no reason to drop the reveal (ep01 u126)
            keep.append((ev, tg, t))
        elif (c.component == "comparison" and tg == "left") or c.component == "timeline":
            continue
        else:
            return None
    c.syncs = keep
    return c


def changes(c: Cand, u: Unit, R: dict) -> list[float]:
    """Change times inside the shot, as variety._changes counts them."""
    hold = R["holds"].get(c.move) or R["holds"]["default"]
    ev = sorted({max(0.0, t - u.start) for _, _, t in c.syncs})
    if hold.get("entry_sync") and ev:
        ev = ev[1:]
    p = c.props or {}
    if c.move == "diagram_change" and not ev:
        ev = [min(1.0, u.dur / 3)]
    if p.get("from_focus") and p.get("focus") and p.get("from_focus") != p.get("focus") and not ev:
        ev = [min(1.0, u.dur / 3)]
    return [0.0] + [t for t in ev if t > 0.0]


def holds_ok(c: Cand, u: Unit, R: dict) -> tuple[bool, str]:
    """The lint's hold cap (and diagram change cadence) for this candidate over this unit."""
    h = R["holds"].get(c.move) or R["holds"]["default"]
    relief = R.get("camera_relief", 1.0) if c.designed else 1.0
    cap = h["cap"] * relief
    pts = sorted(set(changes(c, u, R))) + [u.dur]
    longest = max(b - a for a, b in zip(pts, pts[1:]))
    every = h.get("change_every_s")
    if every:
        if u.dur > cap:
            return False, f"holds {u.dur:.1f}s > cap {cap:.1f}s"
        if longest > every * relief:
            return False, f"{longest:.1f}s without a change (every {every * relief:.1f}s)"
        return True, ""
    if longest > cap:
        return False, f"{longest:.1f}s without a change > cap {cap:.1f}s"
    return True, ""


# ---------------------------------------------------------------- labels

def fig_label(u: Unit, f: Figure, n: int = 4) -> str:
    """A short label for a figure: the model's when it gave one, else the words after the figure ("of cash a day"),
    else before it."""
    lab = u.intent.labels.get(f.key())
    if lab:
        return lab
    words = [w for w in u.text.split()]
    after = re.split(r"\b(?:" + "|".join(re.escape(x) for x in f.spoken.split()[-1:]) + r")\b", u.text, maxsplit=1)
    tail = after[1] if len(after) > 1 else ""
    tail = re.sub(r"^\s*(dollars|percent|cents?|billion|million)\b", "", tail).strip()
    tail = re.split(r"[.!?;:]", tail, maxsplit=1)[0]   # the figure's own clause, never the next sentence
    tw = [w for w in tail.split() if w.lower() not in ("that's", "that", "and", "the")][:n]
    if tw:
        return " ".join(tw).strip(" ,;:.")[:30]
    k = u.text.find(f.spoken.split()[0]) if f.spoken else -1
    if k == 0:
        return ""    # the figure opens the line: nothing before it, and the next sentence is not its label (ep02 u039)
    head = re.split(r"(?<=[.!?;:])\s+", u.text[:k] if k > 0 else u.text)
    return " ".join(head[-1].split()[:n]).strip(" ,;:.")[:30]


REPRISE_GAP_S = 120.0  # a picture's reprise comes at least this long after its first showing


WEAK_CARD_COST = 1.5   # a weak type card (inserts.weak_card) scores this far under a type card that says something
CLAUSE_ONLY_COST = 1.0  # a clause card on a line with no card phrase: for the line nothing else fits


def fig_tail(u: Unit, f: Figure, n: int = 7) -> str:
    """The narration's words right after a figure, up to its clause's end and at most `n` words, as said (no words
    dropped, no characters clipped: fig_label's short label is neither)."""
    last = f.spoken.split()[-1:] if f.spoken else []
    if not last:
        return ""
    after = re.split(r"\b" + re.escape(last[0]) + r"\b", u.text, maxsplit=1)
    tail = after[1] if len(after) > 1 else ""
    tail = re.sub(r"^\s*(dollars|percent|cents?|billion|million)\b", "", tail).strip()
    parts = re.split(r"[.!?;:,\u2014]", tail, maxsplit=1)
    if len(parts) > 1 and re.match(r"\s*(?:for (?:every|each)|per|a (?:day|week|month|year|share|pound))\b", parts[1]):
        # "$4 of financing for one oil company, for every dollar of Haupt's own capital": a rate. Its first half alone
        # is a lie ($4 in all); the rate's own clause is what the figure is ("for every dollar of Haupt's own capital")
        rate = re.split(r"[.!?;:,\u2014]", parts[1], maxsplit=1)[0].split()
        return " ".join(rate) if len(rate) <= n else ""
    return " ".join(parts[0].split()[:n])


def more_than(units: list[Unit], u: Unit, f: Figure) -> bool:
    """Whether the narration says the figure as a floor ("More than four dollars ...", the "More than" ending the line
    before): the card then says so too, or "$4" understates what the source gives ($37M on $8M, salad_back u024)."""
    first = f.spoken.split()[0] if f.spoken else ""
    if not first:
        return False
    i = u.text.lower().find(first.lower())
    before = u.text[:max(0, i)]
    if not before.strip() and u.idx > 0 and units[u.idx - 1].para == u.para:
        before = units[u.idx - 1].text
    return bool(re.search(r"\b(?:more than|over|upwards of)\s*$", before.strip(), re.I))


def _object_cut(line: str, phrase: str) -> bool:
    """Whether `phrase` starts right after a verb of `line` with a demonstrative or pronoun head: an object whose
    verb and subject the card drops ("sold | this man forever")."""
    from .inserts import _VERBS
    from .inserts import _NP_HEAD
    i = line.lower().find(phrase.lower())
    if i <= 0:
        return False
    head = phrase.split()[0]
    # a demonstrative or pronoun object, or a bare noun one ("lost | money the year before", ep02 u014)
    bare = head[:1].islower() and norm(head) not in _NP_HEAD | {"a", "an", "the"} and head.isalpha()
    if norm(head) not in ("this", "that", "these", "those", "him", "them", "it") and not bare:
        return False
    prev = line[:i].split()
    w = norm(prev[-1]) if prev else ""
    return bool(w) and prev[-1][-1:].isalpha() and (w in _VERBS or w.endswith("ed"))


_NUMBER_WORD = re.compile(r"\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\w+teen|twenty|"
                          r"thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|billion|percent)\b|\d",
                          re.I)
_PCT_VERB = re.compile(r"\s+(?:fell|rose|grew|dropped|declined|increased|climbed|jumped|slid|shrank|was|were|is|are|"
                       r"went up|went down|came to|stood at)(?:\s+(?:by|to|about|nearly|almost|only|just))?\s*$", re.I)


_CHANGE_VERB = re.compile(r"\b(fell|rose|grew|dropped|declined|increased|climbed|jumped|slid|shrank|went up|went down|"
                          r"soared|plunged|doubled|halved)\b", re.I)


def change_subject(units: list[Unit], u: Unit, f: Figure) -> tuple[str, str]:
    """(what changed, how) for a figure the narration says as a change ("miles earned by flying United fell | about
    ninety seven percent", "the program's net cash flow went up. By about eighty percent"): the last clause before
    the figure, in its unit or the one before in its paragraph, that holds a change verb, split at the verb. ('', '')
    when the narration names no such subject."""
    at = re.search(r"(?<![\w'])" + re.escape(f.spoken) + r"(?![\w'])", u.text, re.I) if f.spoken else None
    before = u.text[:at.start()] if at else ""
    if u.idx > 0 and units[u.idx - 1].para == u.para:
        before = units[u.idx - 1].text + " " + before
    for clause in reversed([c.strip() for c in re.split(r"[,;:.]\s*", before) if c.strip()]):
        m = _CHANGE_VERB.search(clause)
        if not m:
            continue
        subj = re.sub(r"^(?:and|but|while|so|then)\s+", "", clause[:m.start()].strip(), flags=re.I)
        ws = subj.split()
        if not 1 <= len(ws) <= 6 or _NUMBER_WORD.search(subj) or norm(ws[0]) in ("it", "they", "he", "she", "that"):
            return "", ""
        return subj, m.group(1).lower()
    return "", ""


def pair_card(units: list[Unit], ua: Unit, fa: Figure, ub: Unit, fb: Figure) -> dict | None:
    """Two different figures said back to back that the line sets against each other (each a change of something the
    narration names: ep01 u025 > u026, miles from flying fell 97% while the program's net cash flow went up 80%), as
    one comparison card: each side labelled with its own subject and verb, each landing on its own word. None when
    either side's subject cannot be read, they are not the same kind of figure, or one would be a sliver."""
    if fa.unit != fb.unit or fa.key() == fb.key() or ua.para != ub.para or fb.t0 - fa.t0 > 12:
        return None
    if not 0.15 <= fa.magnitude / max(1e-9, fb.magnitude) <= 6.5:
        return None
    (sa, va), (sb, vb) = change_subject(units, ua, fa), change_subject(units, ub, fb)
    if not sa or not sb or sa.lower() == sb.lower():
        return None

    def side(f: Figure, subj: str, verb: str) -> dict:
        d = {"label": _clip(subj[:1].upper() + subj[1:], 40), "value": f.value, "prefix": f.prefix or None,
             "suffix": f.suffix or None, "decimals": f.decimals, "caption": verb}
        return {k: x for k, x in d.items() if x is not None}
    return {"left": side(fa, sa, va), "right": side(fb, sb, vb), "count": "pop"}


def pct_subjects(units: list[Unit], pct: list) -> list[str]:
    """What each percentage of a bar chart is the share of: the subject the narration puts before its verb ("In the
    2008 recession, United's revenue fell | nineteen percent, and the program's fell two" -> "United's revenue",
    "the program's revenue"). ep01 u041 labelled the bars with the words AFTER each figure, so 19% read "program's
    fell" and 2% read "nineteen percent". '' for a share whose subject cannot be read: then no chart."""
    out = []
    for v, g in pct:
        first = g.spoken.split()[0] if g.spoken else ""
        at = re.search(r"(?<![\w'])" + re.escape(g.spoken) + r"(?![\w'])", v.text, re.I) if g.spoken else None
        before = v.text[:at.start()] if at else ""
        if not before.strip() and v.idx > 0 and units[v.idx - 1].para == v.para:
            before = units[v.idx - 1].text
        clause = re.split(r"[,;:.]\s*|\s+and\s+|\s+but\s+", before.strip())[-1]
        clause = re.sub(r"^(?:and|but|while|whereas|so)\s+", "", clause.strip(), flags=re.I)
        m = _PCT_VERB.search(" " + clause)
        subj = clause[:m.start() - 1].strip() if m and first else ""
        ws = subj.split()
        if not (1 <= len(ws) <= 4) or _NUMBER_WORD.search(subj) or norm(ws[0]) in ("it", "they", "he", "she", "that"):
            out.append("")
            continue
        out.append(subj)
    # an elided noun ("the program's [revenue]") takes the noun of the share it is set against
    nouns = [re.search(r"'s\s+(\w+)$", x) for x in out]
    noun = next((n.group(1) for n in nouns if n), "")
    return [f"{x} {noun}" if x.endswith("'s") and noun else x for x in out]


_APPROX = {"about": "About", "roughly": "Roughly", "around": "About", "nearly": "Nearly", "almost": "Almost",
           "approximately": "About", "close to": "Nearly", "just under": "Nearly", "just over": "Just over"}


def figure_pill(units: list[Unit], u: Unit, f: Figure) -> str:
    """The word the narration puts before a figure that the bare number would drop: a floor ("More than") or a
    round figure ("About $47,000", "Nearly 3 times", ep02: the derived $47,000 and $15,000 are estimates and the
    script says so; the card must not print them as exact)."""
    if more_than(units, u, f):
        return "More than"
    first = f.spoken.split()[0] if f.spoken else ""
    if not first:
        return ""
    # the figure's own words, whole ("a million dollars" is not the "a" of "and", ep02 u061)
    at = re.search(r"(?<![\w'])" + re.escape(f.spoken) + r"(?![\w'])", u.text, re.I) or \
        re.search(r"(?<![\w'])" + re.escape(first) + r"(?![\w'])", u.text, re.I)
    before = u.text[:at.start()] if at else ""
    if not before.strip() and u.idx > 0 and units[u.idx - 1].para == u.para:
        before = units[u.idx - 1].text
    if re.search(r"\b(?:more than|over|upwards of)\s*$", before.strip(), re.I):
        return "More than"
    m = re.search(r"\b(about|roughly|around|nearly|almost|approximately|close to|just under|just over)\s*$",
                  before.strip(), re.I)
    if not m:
        return ""
    w = m.group(1).lower()
    # "a story about ..." / "worried about ...": a preposition, not an estimate
    prev = re.findall(r"[A-Za-z']+", before.strip()[:m.start()])
    if w in ("about", "around") and prev and prev[-1].lower() not in ("is", "was", "were", "are", "be", "been", "of",
                                                                       "cost", "costs", "paid", "pays", "for", "at",
                                                                       "to", "by", "charged", "owed", "earned", "logged",
                                                                       "and", "or", "than", "spent", "worth", "flew"):
        return ""
    return _APPROX[w]


def single_date_card(u: Unit, e, t: float) -> list:
    """The film's first dated event: one dot on a timeline is a weak chart. A day is the calendar page
    (studio/planner/datecards.py offers it); a month alone is the month's page with no day ringed; a year alone is the
    year's page, the year written in on the date's word (a word card would hold the year from the cut: a spoiler)."""
    from .intent import parse_date_text
    y, m, d = parse_date_text(e.date)
    lab = _clip(e.label, 60)
    if y and m and d:
        return []
    if y and m:
        props = {"mode": "month", "year": y, "month": m, **({"label": lab} if lab else {})}
        return [Cand("", "", "graphic", "calendar", props, f"cal:{y}-{m:02d}", [("land", None, t)], 0.55,
                     f"dates the line ({e.date}), the film's first date: the month's page, not a one-dot timeline",
                     texts=[lab] if lab else [])]
    if y:
        props = {"mode": "year", "year": y, **({"label": lab} if lab else {})}
        return [Cand("", "", "graphic", "calendar", props, f"cal:{y}", [("land", None, t)], 0.5,
                     f"dates the line ({e.date}), the film's first date: the year's page, the year written in on its "
                     "word, not a one-dot timeline", texts=[lab] if lab else [])]
    return []


def fig_label_ok(u: Unit, f: Figure, n: int = 4) -> str:
    """fig_label through the noun-phrase gate (studio/planner/labels.py): the narration's words next to the figure
    when they read as a label, else the line's subject phrase, else '' ("on oil valued at" and "One part" are not
    labels)."""
    from .labels import gated_label
    lab = gated_label(u.intent.labels.get(f.key()) or "")     # a model's label passes the same gate
    return lab if lab else gated_label(fig_label(u, f, n), u.text, f.spoken)


_PREP = r"of|in|at|on|from|with|for|near|by|to|during|after|before|under|over"
_TAIL_LEAN = {"a", "an", "the", "of", "in", "at", "on", "from", "with", "for", "near", "by", "to", "and", "or", "its",
              "his", "her", "their", "during", "after", "before", "under", "over", "as", "that"}


def _norm_card(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


def card_pill(u) -> str:
    """A type card's kicker: the chapter's title, unless the title is a figure ("Eight Million", salad_back) -- over a
    line of words a number reads as the card's own value, a non-sequitur ("EIGHT MILLION" / "ITS OWN BORROWING")."""
    t = _clip(u.chapter_title or "", 30)
    return "" if _NUMBER_WORD.search(t) else t


def _clip(s: str, n: int) -> str:
    """`s` cut to at most n characters as a whole phrase, never with an ellipsis: a title on screen reads
    "Floor of the New York Stock…" as broken (salad_back u002). Candidates are the clause before a comma or colon,
    the phrase before a preposition and the phrase after one ("New York Stock Exchange"); the longest that fits
    wins, else the words that fit with no dangling "of", "the" or "and" at the end."""
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) <= n:
        return s
    cands = []
    for part in re.split(r"\s*[,;:\u2014]\s*|\s+-\s+", s):
        cands.append(part)
    for m in re.finditer(rf"\s+(?:{_PREP})\s+", s, flags=re.I):
        cands.append(s[:m.start()])
        tail = s[m.end():]
        cands.append(re.sub(r"^(?:the|a|an)\s+", "", tail, flags=re.I))
    def tidy(c: str) -> str:
        ws = c.strip(" ,;:-").split()
        while ws and ws[-1].lower().strip(",;:") in _TAIL_LEAN:
            ws.pop()
        return " ".join(ws)
    ok = [tidy(c) for c in cands]
    ok = [c for c in ok if c and len(c) <= n and len(c.split()) >= 2]
    head = tidy(cands[0]) if cands else ""
    if head in ok and cands[0] != s:
        return head     # the first clause ("Eight Million, Thirty-Seven Million" -> "Eight Million")
    if ok:
        return max(ok, key=len)
    out = ""
    for w in s.split():
        if len(out) + len(w) + (1 if out else 0) > n:
            break
        out = f"{out} {w}".strip()
    return tidy(out) or s[:n].rstrip()


def spoils_figure(inp: Inputs, u: Unit, text: str) -> bool:
    """Whether a passage prints a figure the narration has not said by the end of this line (a source shown early
    gives away the next line's number: "8,043 were held for it by Haupt" over "there's a number beside Haupt's
    name", salad_back u010). Years and figures under 10 do not count."""
    from ..editorial.cut_qc import number_matches, screen_numbers, spoken_numbers
    shown = [(v, m) for v, m in screen_numbers(text) if abs(v) >= 10 and not (1800 <= abs(v) <= 2100 and v == int(v))]
    if not shown:
        return False
    cache = inp.__dict__.setdefault("_said_upto", {})
    said = cache.get(u.i1)
    if said is None:
        said = cache[u.i1] = [sp for sp in spoken_numbers(inp.words[:u.i1]) if not sp.year]
    return any(not any(number_matches(sp, [c]) for sp in said) for c in shown)


_AMOUNT_LEAD = re.compile(r"\s+(?:was|were|is|are|came to|totall?ed|stood at|reached|of|at|as|to|for)\s+[\"\u201c]?"
                          r"(?:about|some|approximately|roughly|nearly|almost|around|more than|over|only)?\s*$", re.I)
_AMOUNT_IN = re.compile(r"^\s*(?:million|billion|thousand)?\s*in\s+([a-z][a-z ,-]*?)(?=[\"\u201d.,;:]|\s+(?:for|to|that|which|"
                        r"in|on|at|by|from)\b|$)", re.I)


def fact_figure_label(inp: Inputs, units: list[Unit], u: Unit, f: Figure, n: int = 3) -> str:
    """What a figure is, in the words of a fact the line (or the line before) rests on that writes that amount:
    'The court described Haupt's capital deficiency at the time as about $20 million' -> "Haupt's capital
    deficiency"; 'Haupt's capital in early November 1963 was about $8 million' -> "Haupt's capital". '' if none."""
    from .intent import fact_amounts
    cited = set(u.facts) | (set(units[u.idx - 1].facts) if u.idx > 0 else set())
    for fact in inp.facts:
        if fact.id not in cited:
            continue
        for m in re.finditer(r"\$\s?[\d,.]+[\s-]*(?:billion|million|thousand|[BMK]\b)?|\d+(?:\.\d+)?\s*(?:%|percent\b)",
                             fact.claim):
            amt = fact_amounts(m.group(0).replace("-", " "))     # "$39-million" (F27) is $39M, not $39
            if len(amt) != 1 or amt[0][0] != f.unit or abs(amt[0][1] - f.magnitude) > 1e-6 * max(1.0, f.magnitude):
                continue
            # "$136,000,000 in valid and forged warehouse receipts": what the amount is in, when the fact says it
            after = _AMOUNT_IN.match(fact.claim[m.end():])
            if after and 2 <= len(after.group(1).split()) <= 5 and label_fits_unit(after.group(1), f.unit):
                return after.group(1).strip(" ,")
            head = fact.claim[:m.start()]
            lead = _AMOUNT_LEAD.search(head)
            if not lead:
                continue
            if re.search(r"[.;:!?][\"')\u201d*]*\s*$", head[:lead.start()]):
                continue    # the lead word opens a new sentence ("... a year in interest. At 6% it costs"): no subject
            # its own clause (a comma inside a number, "$47,000", is not a clause break; a sentence end is)
            x = re.split(r"(?<!\d),\s*|,\s+|[.;:!?]\s+", head[:lead.start()])[-1].strip(" \"\u201c:")
            x = re.sub(r"^.*?\b(?:reported|reports|said|says|noted|found|wrote)\s+(?:that\s+)?", "", x)   # its source
            q = _QUANTITY_OF.search(x)
            if q and f.unit == "$":
                # a sum of money labelled as a quantity ("quantity of oil" over $6M): what the quantity is OF, by
                # value ("oil that remained, by value"), or no label when that is not short
                thing = re.split(r"\s+(?:in|at|on|during|by|from|for)\s+", x[q.end():])[0].strip(" ,")
                return f"{thing}, by value" if 1 <= len(thing.split()) <= 4 else ""
            x = re.split(r"\s+(?:that|which|who)\s+", x)[0]
            x = re.split(r"\s+(?:in|at|on|during|by|from|for|with|through|after|under)\s+", x)[-1 if
                         re.search(r"\s(?:with|through|after|under)\s", x) else 0]   # "Haupt's capital in early November"
            ws = [w for w in x.split() if w][-n:]
            while ws and norm(ws[0]) in _TAIL_LEAN | {"described", "said", "reported", "found"}:
                ws.pop(0)
            if len(ws) < 2 and _MONEY_NOUNS.search(x):
                # "A 1972 settlement ended part of the litigation with a payment of $750,000": "a payment" says
                # nothing; the one who paid it does ("litigation with a payment" read as junk, salad_back u154)
                from .labels import subject_phrase
                subj = subject_phrase(fact.claim)
                if subj and len(subj.split()) <= 4:
                    return subj
            if len(ws) >= 2:
                lab = " ".join(ws).strip(" ,;:.")
                return lab if label_fits_unit(lab, f.unit) and _np_ok(lab) else ""
    return ""


_QUANTITY_OF = re.compile(r"\b(?:quantity|quantities|amount|volume|number|tons?|pounds?|gallons?|barrels?|bushels?)"
                          r"\s+of\s+", re.I)
_COUNT_NOUNS = re.compile(r"\b(?:quantity|quantities|volume|number|tons?|pounds?|gallons?|barrels?|bushels?|"
                          r"contracts|tanks|shares|units|people|customers|firms|institutions)\b", re.I)
_MONEY_NOUNS = re.compile(r"\b(?:capital|debt|loans?|losses?|value|cost|price|fund|payment|settlement|claims?|"
                          r"assets|deficiency|cash|sum|bill|fine|receipts|collateral|worth|revenue|profit)\b", re.I)


def label_fits_unit(label: str, unit: str) -> bool:
    """Whether a label can stand under a figure of this unit: a dollar sum is not labelled as a quantity or a count
    ("quantity of oil", "contracts") unless the label also names a value ("value of the oil", "by value")."""
    if unit == "$":
        return not _COUNT_NOUNS.search(label) or bool(_MONEY_NOUNS.search(label)) or "by value" in label
    if unit == "%":
        return True
    return not _MONEY_NOUNS.search(label) or bool(_COUNT_NOUNS.search(label))


def ends_on_figure(inp: Inputs, u: Unit, f: Figure, tail_words: int = 3, hold_s: float = 1.0,
                   para_end_hold_s: float = 0.9) -> bool:
    """Whether the line ends on this figure: at most `tail_words` words after it, and the shot holds at least
    `hold_s` past the word (time for the number to land and be read). The figure that closes its paragraph ("...
    went up. By about eighty percent.", ep01 u026) has the paragraph's breath after it as well: 0.9 s is enough."""
    after = [w for w, a, _ in inp.words[u.i0:u.i1] if a > f.t1 - 1e-3]
    last = units_para_end(inp, u)
    return len(after) <= tail_words and u.end - f.t1 >= (para_end_hold_s if last else hold_s)


def units_para_end(inp: Inputs, u: Unit) -> bool:
    """Whether the unit closes its paragraph (its last sentence is the paragraph's last)."""
    sents, mine = getattr(inp, "sentences", None) or [], getattr(u, "sentences", None) or []
    ids = [s.id for s in sents if s.para == getattr(u, "para", None)]
    return bool(ids) and bool(mine) and mine[-1] == ids[-1]


def cited_highlight(quote: str, stems: set[str], limit: int = 70) -> str:
    """The clause of a source passage that shares the most words with the line citing it (a whole clause, cut at
    punctuation, at most `limit` characters as a whole phrase)."""
    best, best_n = "", 0
    for part in re.split(r"(?<=[.;:!?])\s+|,\s+|\s[—–]\s|[“”\"]", quote):
        part = part.strip(" ,;:.…")
        if len(part) < 12:
            continue
        if len(part) > limit:
            part = _clip(part, limit)
        ws = part.split()
        while ws and norm(ws[0]) in ("and", "but", "or", "so", "that", "which"):
            ws.pop(0)
        while len(ws) > 2 and norm(ws[-1]) in _TAIL_LEAN | {"or", "were", "was", "is", "are", "had", "has"}:
            ws.pop()
        part = " ".join(ws)
        if len(part) < 12 or part not in quote:
            continue
        n = len({norm(w)[:5] for w in re.findall(r"[A-Za-z][\w'-]+", part)} & stems)
        if n > best_n:
            best, best_n = part, n
    return best


_MONEY_GLUED = re.compile(r"(\$[\d.,]*\d)(million|billion|thousand|trillion)\b", re.I)
_OPENQ, _CLOSEQ = "\u201c\"\u00ab", "\u201d\"\u00bb"


def clean_quote(s: str) -> str:
    """A passage's words as the card sets them: the doc card draws its own quote mark, so the text's outer marks go
    (salad_back u006: '\u201c\u201cBoth Ira Haupt'), a stray closing mark with none opened goes, and a figure the
    source glued to its scale gets its space ('$82million' -> '$82 million')."""
    s = _MONEY_GLUED.sub(r"\1 \2", (s or "").strip())
    while s[:1] in _OPENQ:
        s = s[1:].lstrip()
    opens = sum(s.count(c) for c in "\u201c\u00ab")
    closes = sum(s.count(c) for c in "\u201d\u00bb")
    while s[-1:] in _CLOSEQ and (closes > opens or s[-1:] == '"' and s.count('"') % 2):
        s = s[:-1].rstrip()
        closes -= 1
    return s


_VIEW_LEAD = re.compile(r"^(?:(?:street |aerial |general |exterior |interior )?views? (?:of|showing)|exterior of|"
                        r"interior of|photograph of|photo of|picture of|image of|(?:the )?floor of)\s+(?:the\s+)?", re.I)


def picture_title(meta: dict, limit: int = 32) -> str:
    """The print's caption: the picture's own title when it names something (the whole title when it fits, 'Oil
    Tanks, Gladstone'; else its first clause, its 'View of' lead dropped: 'The Bank of New York'), else what it
    shows when that names something ('Bayonne, New Jersey'), else no caption. Never a generic class word ('A bank',
    'Newspapers', 'An office': salad_back), which tells the viewer nothing the picture does not."""
    t = re.sub(r"\[(?:exterior|interior)\]\.?", "", meta.get("title") or "", flags=re.I)
    t = re.sub(r"\s+", " ", t.replace("[", "").replace("]", "")).strip(" .")
    whole = _VIEW_LEAD.sub("", t).strip(" .")
    first = _VIEW_LEAD.sub("", re.split(r"[,;(:]|\.\s|\s[-\u2013\u2014]\s", t)[0].strip(" .")).strip()

    def named(x: str) -> bool:
        ws = x.split()
        return len(ws) >= 2 and len(x) >= 5 and any(w[:1].isupper() for w in ws[1:]) and \
            not re.search(r"\d{4,}u\b|\.(?:jpg|png|tif)\b|\b[A-Z]\.[A-Z]$", x)

    first = re.sub(r"\b(Co|Inc|Corp|Ltd|Bros)$", r"\1.", first)
    for x in (whole, first, (meta.get("shows") or "").strip()):
        if x and len(x) <= limit and named(x):
            return x[0].upper() + x[1:]
    return ""


def tertiary_evidence(ev: Evidence) -> bool:
    """A passage from an encyclopedia or a later summary ('Wikipedia summary', salad_back u053/u134/u136): it may
    inform the narration but is never shown as the document (studio/planner/casefile.py, the same rule)."""
    from .casefile import _TERTIARY
    return bool(_TERTIARY.search(f"{ev.label} {ev.credit}"))


def mark_cuts(text: str) -> str:
    """An ellipsis where the passage is cut mid-sentence: a head that starts lower-case, a tail that stops without
    its sentence's end ('…the indictment by a Federal grand jury…')."""
    t = text.strip()
    if t and t[0].islower() and not t.startswith("\u2026"):
        t = "\u2026" + t
    if t and not t.endswith("\u2026") and not re.search(r"[.!?][\u201d\"')\]]*$", t):
        t = t.rstrip(" ,;:\u2014-") + "\u2026"
    return t


def doc_text(ev: Evidence, highlight: str, limit: int = 220) -> str:
    """The passage, cut to the doc_quote's 2-4 lines around the highlight, its outer quote marks off and every cut
    marked with an ellipsis (clean_quote, mark_cuts); '' when the passage holds an OCR misread
    (studio.editorial.ocr.garbles: salad u009 'how le would'), which is never set as the document's words."""
    from studio.editorial.ocr import garbles
    text = mark_cuts(clean_quote(_doc_window(ev.quote, highlight, limit)))
    return "" if garbles(text) else text


def _doc_window(q: str, highlight: str, limit: int) -> str:
    if len(q) <= limit:
        return q
    k = q.find(highlight) if highlight else 0
    k = max(0, k)
    a = max(0, k - (limit - len(highlight)) // 2)
    b = min(len(q), a + limit)
    a = max(0, b - limit)
    piece = q[a:b]
    if a > 0:
        piece = "…" + piece.split(" ", 1)[-1]
    if b < len(q):
        piece = piece.rsplit(" ", 1)[0] + "…"
    return piece


# ---------------------------------------------------------------- the static candidates of one unit

def _events(inp: Inputs):
    ev = getattr(inp, "_dated", None)
    if ev is None:
        from .intent import dated_events
        ev = dated_events(inp)
        inp._dated = ev
    return ev


def month_only_dropped(events: list) -> list:
    """A month-only date ("November 1963") among day dates of that month ("Nov 14, 1963") would sort before them as
    if it came first, which nothing says: it is left off (a line whose own event it is gets no timeline)."""
    days = {(y, m) for y, m, d in (_date_key(x.date) for x in events) if m and d}
    out = []
    for x in events:
        y, m, d = _date_key(x.date)
        if not (m and not d and (y, m) in days):
            out.append(x)
    return out


def _date_key(d: str) -> tuple[int, int, int]:
    """(year, month, day) of a timeline date ('May 2020', 'Nov 20, 1963', '1972')."""
    from .intent import parse_date_text
    return parse_date_text(d)


def unit_candidates(inp: Inputs, units: list[Unit], u: Unit, M: Matcher, R: dict, *, chapter_max: dict,
                    read_before: dict[str, tuple[float, str]]) -> list[Cand]:
    """Every non-diagram move this unit is eligible for, with its relevance and reason. (Diagram moves depend on
    the chain so far and are generated during the search: `diagram_candidates`.)"""
    it = u.intent
    out: list[Cand] = []
    ev_of = {e.id: e for e in inp.evidence}
    # --- evidence
    q = it.quote
    if q is not None:
        ev = ev_of[q.evidence]
        # an encyclopedia's summary is not a document: never set as a quoted page (the case file's rule)
        if q.highlight and q.highlight in ev.quote and not tertiary_evidence(ev):
            # a line that reads or closely paraphrases a filing the evidence holds: the document is the shot
            rel = 0.95 if q.verbatim else (0.86 if q.sim >= 0.6 else 0.62 if q.sim >= 0.5 else 0.42)
            why = (f"reads {ev.label} verbatim (sim {q.sim:.2f}): the highlighter sweeps the spoken words" if q.verbatim
                   else f"paraphrases {ev.label} (sim {q.sim:.2f}): highlight on \"{_clip(q.highlight, 30)}\"")
            text, hl = doc_text(ev, q.highlight), clean_quote(q.highlight)
            if hl and hl in text:
                props = {"text": text, "highlight": hl, "source": screen_credit(ev.credit), "doc_label": ev.label}
                c = Cand("", "", "graphic", "doc_quote", props, f"ev:{ev.id}", [("highlight", None, q.t0)], rel, why,
                         texts=[text], highlight=hl,
                         media={"type": "thumb", "evidence": ev.id} if (ev.capture or ev.page) else {},
                         captions_off=(q.t0, q.t1) if q.verbatim else None)
                out.append(c)
    # the document the paragraph cites: a captured passage whose fact sits in this paragraph, shown on the line
    # that shares the most with it (the passage, not the narration, is the proof: "counted as a default" over
    # "Exit, termination or cancellation of the MileagePlus program")
    if q is None or not q.verbatim:
        said_w = [(norm(w), t0) for w, t0, _ in inp.words[u.i0:u.i1]]
        for ev in inp.evidence:
            if (q is not None and q.evidence == ev.id) or tertiary_evidence(ev):
                continue
            captured = bool(ev.capture or ev.page)
            # the line's own citation (a directed script ties each sentence to its facts): the source passage of the
            # claim the line makes is the proof, typeset, even with no page captured (it is the real source text)
            cited = bool(set(ev.facts) & set(u.facts))
            if not ((u.para in ev.paras and captured) or cited):
                continue
            want = {norm(w)[:5] for w in re.findall(r"[A-Za-z][\w'-]+", ev.quote) if norm(w) not in STOP and len(norm(w)) > 3}
            hits = [(w, t) for w, t in said_w if w[:5] in want and w not in STOP and w not in VAGUE]
            if not want or not hits or len(ev.quote) < 40:
                continue
            share = len({w[:5] for w, _ in hits}) / len(want)
            hl = cited_highlight(ev.quote, {w[:5] for w, _ in hits}) if cited and not captured else (
                _clip(ev.quote, 70) if len(ev.quote) <= 70 else next(
                    (x.strip() for x in re.split(r"[,;:…]", ev.quote) if len(x.strip()) > 12), _clip(ev.quote, 70)))
            if not hl or hl not in ev.quote:
                continue
            text, hl = doc_text(ev, hl), clean_quote(hl)
            if not hl or hl not in text or (not captured and spoils_figure(inp, u, text)):
                continue
            rel = (0.52 if captured else 0.34) + 0.6 * min(0.5, share)
            props = {"text": text, "highlight": hl, "source": screen_credit(ev.credit), "doc_label": ev.label}
            out.append(Cand("", "", "graphic", "doc_quote", props, f"ev:{ev.id}", [], rel,   # not said: no word to land on
                            (f"the paragraph cites {ev.label}: the passage itself on screen" if captured else
                             f"the line rests on {', '.join(sorted(set(ev.facts) & set(u.facts)))}: the source passage "
                             f"({ev.label}) typeset, the clause it shares highlighted")
                            + (f" (shares {', '.join(dict.fromkeys(w for w, _ in hits))})" if hits else ""),
                            texts=[text], highlight=hl, media={"type": "thumb", "evidence": ev.id} if captured else {}))
    # a page scan: the whole page of a document the line quotes or names, the camera pushing to the passage
    page_ev = None
    if q is not None and ev_of[q.evidence].page and not tertiary_evidence(ev_of[q.evidence]):
        page_ev, rel, why = ev_of[q.evidence], (0.8 if q.verbatim else 0.6), "the page the line quotes"
    elif DOC_WORDS.search(u.text):
        named = [e for e in inp.evidence if e.page and not tertiary_evidence(e)]
        ahead = [e for e in named if e.paras and min(e.paras) >= u.para]
        cand_ev = sorted(ahead, key=lambda e: min(e.paras))[:1] or named[-1:]
        if cand_ev:
            page_ev, rel, why = cand_ev[0], 0.62, f"names a document (\"{DOC_WORDS.search(u.text).group(0)}\")"
    if page_ev is not None:
        out.append(Cand("", "", "image", None, {}, f"page:{page_ev.id}", [], rel,
                        f"{why}: {page_ev.label}, the full page, pushing to the passage", credit=page_ev.credit,
                        media={"type": "page", "evidence": page_ev.id}, camera="push"))
    # a callback: words READ >= 90 s earlier come back
    low = " ".join(norm(w) for w in u.text.split())
    for eid, (t_read, hl) in read_before.items():
        head = " ".join(norm(w) for w in hl.split()[:2])
        if len(head) >= 8 and head in low and u.t0 - t_read >= R["budgets"]["callback_min_gap_s"]:
            ev = ev_of[eid]
            k = low.find(head)
            # the highlight: the passage's next words this time (a new treatment), else the old head
            # the new highlight: the passage's words this line says again (a shorter, different span), else the
            # passage's next clause
            qw = ev.quote.split()
            said = [norm(w) for w in u.text.split()]
            sm = difflib.SequenceMatcher(None, [norm(w) for w in qw], said, autojunk=False)
            blk = max(sm.get_matching_blocks(), key=lambda b: b.size)
            new_hl = " ".join(qw[blk.a:blk.a + blk.size]).strip(" ,.;:…") if blk.size >= 2 else ""
            if not new_hl or norm(new_hl) == norm(hl) or new_hl not in ev.quote:
                new_hl = next((s for s in re.split(r"[,.;:]", ev.quote) if s.strip() and norm(s.split()[0]) not in head
                               and len(s.strip()) > 6), "").strip()
            if not new_hl or new_hl == hl or new_hl not in ev.quote:
                continue
            words = [w for w, _, _ in inp.words[u.i0:u.i1]]
            t = next((a for w, a, _ in inp.words[u.i0:u.i1] if norm(w) == head.split()[0]), u.t0)
            del k, words
            text, new_hl = doc_text(ev, new_hl), clean_quote(new_hl)
            props = {"text": text, "highlight": new_hl, "source": screen_credit(ev.credit),
                     "doc_label": ev.label}
            if tertiary_evidence(ev) or new_hl not in props["text"]:
                continue
            out.append(Cand("", "", "graphic", "doc_quote", props, f"callback:{ev.id}", [("highlight", None, t)], 0.8,
                            f"calls back to {ev.label}, read {u.t0 - t_read:.0f}s ago; a new highlight this time",
                            texts=[props["text"]], highlight=new_hl, callback=True))
    # --- figures
    figs = [f for f in it.figures if is_key_figure(f)]
    if figs:
        f = figs[0]
        lead = f.t0 - u.start
        # a line that ENDS on its figure ("... about twenty million dollars short, carrying", salad_back u145): the
        # figure is the line's point even when it comes late. The card rolls (blurred wheels, no digit readable)
        # until the word and locks on it, so nothing on screen says the number before the narration does.
        late = lead > 1.2 and ends_on_figure(inp, u, f)
        if lead <= 1.2 or late:
            biggest = chapter_max.get((u.chapter, f.unit), 0) <= f.magnitude + 1e-9
            tone = "accent" if biggest and f.unit in ("$",) else "ink"
            from .labels import gated_label
            label = (gated_label(fact_figure_label(inp, units, u, f, 4)) or fig_label_ok(u, f)) if late else \
                fig_label_ok(u, f)
            if not label:
                # a bare figure says nothing of what it is (salad_back u068 "90%", u079 "$8M", u134 "$60M"): the fact
                # that states it names it, else the narration's own words when they read on from the figure
                from .labels import lead_phrase, passive_clause, share_of
                claims = [x.claim for x in inp.facts if x.id in u.facts]
                said = fact_figure_label(inp, units, u, f, 4)
                label = gated_label(said) or passive_clause(said) or \
                    (share_of(claims, f.display) if f.unit == "%" else "") or lead_phrase(fig_tail(u, f, 7))
            # the source line names the fact that writes this amount when one does (u145's $20M is F47's, the
            # court's, not F39's, the first fact the line cites), else the line's first fact
            from .intent import fact_amounts
            mine = [x for x in inp.facts if x.id in u.facts]
            fact = next((x for x in mine if any(a[0] == f.unit and abs(a[1] - f.magnitude) <= 1e-6 * max(1.0, f.magnitude)
                                                for a in fact_amounts(x.claim))), mine[0] if mine else None)
            props = {"value": f.value, "prefix": f.prefix or None, "suffix": f.suffix or None, "decimals": f.decimals,
                     "count": "roll", "tone": tone, "sub": _clip(label, 58),
                     # the figure's own pill label only: the chapter name is on the chapter chip already, and over a
                     # figure it reads as a second figure ("Eight Million, Thirty-Seven..." over "$4", salad_back)
                     "pill": _clip(u.intent.labels.get("pill:" + f.key()) or
                                   figure_pill(units, u, f), 30)}
            # the card's source line: the document behind this unit's fact, as the evidence stage names it
            ev_src = next((e for e in inp.evidence if fact and fact.id in e.facts and not tertiary_evidence(e)), None)
            if ev_src is not None:
                props["source"] = _clip(ev_src.label, 60)
            props = {k: v for k, v in props.items() if v not in (None, "")}
            out.append(Cand("", "", "graphic", "hero_number", props, None, [("land", None, f.t0)],
                            (0.78 if tone == "accent" else 0.66) - (0.1 if late else 0.0),
                            f"speaks {f.display} {lead:.1f}s into the unit" + (" (the chapter's biggest figure: accent field)"
                                                                               if tone == "accent" else "")
                            + (" and ends on it: the wheels roll until the word" if late else ""),
                            texts=[], figure=f))
        # comparison: this figure against a comparable one said in the previous 12 s of the same paragraph
        prev = [(v, g) for v in units[max(0, u.idx - 3):u.idx] if v.para == u.para for g in v.intent.figures
                if is_key_figure(g) and g.unit == f.unit and g.t0 >= f.t0 - 12 and g.key() != f.key()]
        if prev:
            v, g = prev[-1]
            ratio = g.magnitude / max(1e-9, f.magnitude)
            if 0.15 <= ratio <= 6.5:
                fl_l, fl_r = fact_figure_label(inp, units, v, g), fact_figure_label(inp, units, u, f)
                lab_l = v.intent.labels.get(g.key()) or fl_l or fig_label_ok(v, g, 3)
                lab_r = u.intent.labels.get(f.key()) or fl_r or fig_label_ok(u, f, 3)
                left = {"label": _clip(lab_l, 40), "value": g.value,
                        "prefix": g.prefix or None, "suffix": g.suffix or None, "decimals": g.decimals,
                        "tone": "accent" if g.magnitude >= f.magnitude else None}
                right = {"label": _clip(lab_r, 40), "value": f.value,
                         "prefix": f.prefix or None, "suffix": f.suffix or None, "decimals": f.decimals,
                         "tone": "accent" if f.magnitude > g.magnitude else None}
                # with no title of its own the chart is titled by its chapter: then the chapter is not its kicker too
                # the title says what the two bars are (from their labels), never the chapter's name
                props = {"title": chart_title(u.intent.title, [fl_l, fl_r] if fl_l and fl_r else [], 40,
                                              f"{g.display} vs. {f.display}"),
                         "kicker": _clip(u.chapter_title, 30) if u.intent.title else "",
                         "left": {k: x for k, x in left.items() if x is not None},
                         "right": {k: x for k, x in right.items() if x is not None}, "count": "pop"}
                if lab_l and lab_r and lab_l != lab_r:     # two bars that say what they are, or no chart
                    out.append(Cand("", "", "graphic", "comparison", props, None,
                                    [("land", "left", max(u.start + 0.2, g.t0)), ("land", "right", f.t0)], 0.86,
                                    f"{f.display} lands against {g.display} said {f.t0 - g.t0:.0f}s earlier: two "
                                    "magnitudes, side by side", texts=[props["title"]]))
        # scale: this figure against one said in the last minute of the chapter that is >= 10x bigger or smaller -
        # two bars would make the small one a sliver; nested area-true squares make the gap the picture
        far = [(v, g) for v in units[max(0, u.idx - 14):u.idx] if v.chapter == u.chapter for g in v.intent.figures
               if is_key_figure(g) and g.unit == f.unit == "$" and f.t0 - g.t0 <= 60 and g.magnitude > 0
               and not 0.1 < f.magnitude / g.magnitude < 10 and _rate(v.text) == _rate(u.text)
               # two sums of money of one story, not a price against a total: '$4 of financing for one' against
               # '$8M' made a 2,000,000x chart of nothing (a square a pixel wide beside one 1,400 wide)
               and min(f.magnitude, g.magnitude) >= 1000 and max(f.magnitude, g.magnitude) / min(f.magnitude, g.magnitude) <= 1000]
        if far:
            v, g = far[-1]
            ratio = max(f.magnitude, g.magnitude) / min(f.magnitude, g.magnitude)
            flabs = [fact_figure_label(inp, units, w, x) for w, x in ((v, g), (u, f))]
            items = [{"label": _clip(w.intent.labels.get(x.key()) or fl or fig_label_ok(w, x, 4), 44), "value": x.value,
                      "prefix": x.prefix or None, "suffix": x.suffix or None, "decimals": x.decimals,
                      "magnitude": x.magnitude} for (w, x), fl in zip(((v, g), (u, f)), flabs)]
            props = {"items": [{k: y for k, y in i.items() if y is not None} for i in items],
                     # a "vs." title only from labels the facts give (what each amount is); otherwise the amounts
                     "title": chart_title(u.intent.title, flabs if all(flabs) else [], 48,
                                          f"{g.display} and {f.display}, to scale")}
            if all(i["label"] for i in items) and items[0]["label"] != items[1]["label"]:
                out.append(Cand("", "", "graphic", "scale_chart", props, None,
                                [("reveal", "0", u.start + 0.2), ("reveal", "1", f.t0)], 0.84,
                                f"{f.display} against {g.display} said {f.t0 - g.t0:.0f}s earlier: {ratio:,.0f}x "
                                "apart, so area-true squares, not bars", texts=[]))
        # the ledger: the film's tally of money moved (borrowed, raised, lent ...). When the line says a total and the
        # latest entries add up to it, the entries are on the page and the total counts up on the word; otherwise a
        # new entry by a named company writes in under the earlier ones
        if f.unit == "$" and f.scale >= 1e6:
            led = []
            for v in units[:u.idx + 1]:
                near = [w for w in units[max(0, v.idx - 1):v.idx + 2] if w.para == v.para and w.idx <= u.idx]
                if not any(LEDGER_VERBS.search(w.text) for w in near):
                    continue   # the money moved in this sentence or the ones either side of it
                for g in v.intent.figures:
                    if g.unit == "$" and is_key_figure(g) and 0.05 <= g.magnitude / f.magnitude <= 20 and g.key() != f.key():
                        led.append((v, g, _subject(units, v)))
            unit_b = 1e9 if f.magnitude >= 1e9 else 1e6
            sfx = "B" if unit_b == 1e9 else "M"

            def _row(w, x, who):
                val = round(x.magnitude / unit_b, 2)
                return {"label": _clip(who or w.intent.labels.get(x.key()) or fig_label_ok(w, x, 3), 40),
                        "value": val, "prefix": "$", "suffix": sfx, "decimals": 0 if val == int(val) else 1}
            fval = round(f.magnitude / unit_b, 2)
            done = False
            prev_u = units[u.idx - 1] if u.idx > 0 and units[u.idx - 1].para == u.para else None
            if TOTAL_WORDS.search(u.text) or (prev_u is not None and TOTAL_WORDS.search(prev_u.text)):
                for k in range(2, min(5, len(led)) + 1):
                    tail = led[-k:]
                    tot = sum(round(x.magnitude / unit_b, 2) for _, x, _ in tail)
                    if abs(tot - fval) <= 0.04 * fval:
                        rows = [_row(*r) for r in tail]
                        if not all(r["label"] for r in rows):
                            break       # a row that cannot say what it is: no ledger
                        props = {"rows": rows, "title": (u.intent.title or "")[:48] or
                                 ledger_title([r["label"] for r in rows], True),
                                 "total": {"label": "Total", "value": round(tot, 2), "prefix": "$", "suffix": sfx,
                                           "decimals": 0 if round(tot, 2) == int(tot) else 1, "from": rows[0]["value"]},
                                 "new_index": len(rows) - 1}
                        out.append(Cand("", "", "graphic", "running_ledger", props, None, [("land", None, f.t0)], 0.92,
                                        f"the line totals the film's ledger ({' + '.join(r['label'] for r in rows)} = "
                                        f"{f.display}): the entries on the page, the total counts up on the word",
                                        texts=[props["title"]], figure=f))
                        done = True
                        break
            who = _subject(units, u)
            named = [r for r in led if r[2]]
            if not done and who and LEDGER_VERBS.search(u.text) and len({r[2] for r in named} - {who}) >= 1 \
                    and f.t0 - u.start <= 1.5:
                rows = ([_row(*r) for r in named if r[2] != who][-3:] + [_row(u, f, who)])
                if all(r["label"] for r in rows):
                    props = {"rows": rows,
                             "title": (u.intent.title or "")[:48] or ledger_title([r["label"] for r in rows], False)}
                    out.append(Cand("", "", "graphic", "running_ledger", props, None, [("land", None, f.t0)], 0.68,
                                    f"{who} joins the film's ledger ({len(rows) - 1} entries before it): the new line "
                                    "writes in on the word", texts=[props["title"]], figure=f))
        # bars: 2-3 percentages of different things in this unit and the next (same paragraph)
        pct = [(u, g) for g in figs if g.unit == "%"]
        nxt = units[u.idx + 1] if u.idx + 1 < len(units) and units[u.idx + 1].para == u.para else None
        if nxt is not None:
            pct += [(nxt, g) for g in nxt.intent.figures if g.unit == "%" and g.t0 - u.t0 < 9]
        labels = pct_subjects(units, pct[:3])
        bars = [{"label": _clip(lab, 24), "value": round(g.value, 1),
                 "highlight": k == len(pct) - 1} for k, ((v, g), lab) in enumerate(zip(pct[:3], labels))]
        if len(pct) >= 2 and pct[0][1].t0 - u.start <= 1.2 and pct[-1][1].t0 < u.end and all(b["label"] for b in bars):
            props = {"title": chart_title(u.intent.title, [b["label"] for b in bars], 40, "Shares compared"),
                     "bars": bars, "orientation": "horizontal",
                     "value_suffix": "%", "decimals": 0, "count": "pop"}
            out.append(Cand("", "", "graphic", "bar_chart", props, None,
                            [("reveal", str(k), g.t0) for k, (_, g) in enumerate(pct[:3])], 0.8,
                            f"{len(bars)} percentages of different things: horizontal bars, each revealed on its word",
                            texts=[props["title"]]))
    # counts: "twenty-three days", "twenty-two Boeing jets", "five years" (a count with its noun, not a price)
    if not figs:
        for f in it.figures:
            if f.unit or f.year or abs(f.value) < 2:
                continue
            # a count said late counts only when the line ends on it ("he flew close to thirty eight million
            # miles.", ep02 u046: the card was "HIS OWN COUNT"): the wheels roll until the word
            if f.t0 - u.start > 1.4 and not re.search(re.escape(f.spoken.split()[-1]) + r"\s+[A-Za-z]+[.!?]?\s*$",
                                                      u.text.rstrip(), re.I):
                continue
            # the line as said, case kept ("22 Boeing jets", not "boeing jets", ep01 u020)
            tail = re.split(r"\b" + re.escape(f.spoken.split()[-1]) + r"\b", u.text, maxsplit=1, flags=re.I)
            k0 = u.text.lower().find(f.spoken.split()[0].lower())
            head = u.text[:k0] if k0 > 0 else ""
            if re.search(r"\b(?:the|these|those|both)\s*$", head, re.I):
                continue    # "the two contracts side by side" (ep02 u105): a count the viewer already has
            noun = re.match(r"\s*((?:[A-Za-z]+ )?(?:days?|weeks?|months?|years?|jets?|planes?|airlines?|companies|banks?|"
                            r"times|members|miles|seats|deals?|institutions|firms|customers|contracts|tanks|receipts|claimants|accounts|"
                            r"brokers|lenders))\b", tail[1] if len(tail) > 1 else "", re.I)
            if not noun:
                continue
            if re.match(r"\s*(?:later|earlier|ago|before|after|on)\b", tail[1][noun.end():], re.I) and \
                    re.search(r"(?:days?|weeks?|months?|years?)$", noun.group(1), re.I):
                continue    # "Five months later" (ep02 u091) says when, not how many: no number card
            follow = []
            if not re.match(r"\s*[,.;:!?]", tail[1][noun.end():]):
                for w in tail[1][noun.end():].split()[:4]:
                    if norm(w) in ("it", "that", "which", "who", "and", "but", "his", "her", "its", "their") or "'" in w \
                            or not norm(w):
                        break
                    follow.append(w.rstrip(",.;:!?"))
                    if w[-1:] in ",.;:!?":
                        break    # the clause ends here ("years ahead of schedule.", ep01 u091)
            from .labels import gated_label as _gate
            raw = " ".join([noun.group(1)] + follow)
            # clipped first, then gated: the clip may stop on "left" ("financial institutions left [with bad loans]")
            label = (_gate(_clip(raw, 40).strip()) or noun.group(1)).strip(" ,.;:")
            props = {"value": f.value, "decimals": 0, "count": "roll", "tone": "ink", "sub": label,
                     "pill": figure_pill(units, u, f) or _clip(u.chapter_title, 30)}
            out.append(Cand("", "", "graphic", "hero_number", props, None, [("land", None, f.t0)], 0.52,
                            f"a count with its noun (\"{f.spoken} {noun.group(1)}\"): the number lands on its word",
                            texts=[], figure=f))
            break
    # --- proportions: "one mile in seven", "86% of members": a grid of tokens, the counted ones lighting on the word
    m = ONE_IN_N.search(u.text)
    if m and re.match(r"[\s-]+(?:one|two|three|four|five|six|seven|eight|nine|years?|months?|weeks?|days?|hours?|"
                      r"minutes?|decades?)\b", u.text[m.end():], re.I):
        m = None     # "bought one in twenty one years" (ep02 u003) is a span of time, not one in twenty
    if m:
        k, n = _count_word(m.group(1)), _count_word(m.group(4))
        if k and n and 2 <= n <= 100 and k < n:
            t = next((a for w, a, _ in inp.words[u.i0:u.i1] if norm(w) == norm(m.group(4).split()[-1])), u.t0)
            noun = (m.group(2) or "").strip()
            rest = " ".join(w for w in u.text[m.end():].split()[:5] if norm(w) not in ("at", "all"))
            label = _clip(" ".join(x for x in (noun + ("s" if noun and not noun.endswith("s") else ""), rest) if x), 60)
            props = {"total": n, "count": k, "headline": f"{k} in {n}", "label": label or None, "icon": "dot"}
            out.append(Cand("", "", "graphic", "unit_grid", {x: y for x, y in props.items() if y is not None}, None,
                            [("land", None, t)], 0.86,
                            f"says a proportion (\"{m.group(0).strip()}\"): {n} tokens, {k} lit on the word", texts=[]))
    for g in it.figures:
        if g.unit == "%" and 1 <= g.value <= 99 and abs(g.value - round(g.value)) < 1e-6 and \
                re.search(re.escape(g.spoken.split()[-1]) + r"\s+of\b", u.text.lower()):
            props = {"total": 100, "count": int(round(g.value)), "headline": g.display, "icon": "square",
                     "label": _clip(fig_label_ok(u, g, 5), 60)}
            if not props["label"]:
                del props["label"]
            out.append(Cand("", "", "graphic", "unit_grid", props, None, [("land", None, g.t0)], 0.64,
                            f"{g.display} OF a whole: a hundred squares, {int(round(g.value))} lit on the word", texts=[],
                            figure=g))
            break
    # --- a dated event: the timeline so far (said events only, in date order), this one lit on its word
    if it.dates and it.dates[0].t <= u.end - 1.0:
        e = it.dates[0]
        # the story's events so far, one per date (a date said twice is one event: its first telling)
        seen: dict[str, object] = {}
        for _, x in _events(inp):
            if x.order <= e.order and x.date not in seen and x.label:   # a label-less date is a page only
                seen[x.date] = x
        known = sorted(seen.values(), key=lambda x: (_date_key(x.date), x.order))
        known = month_only_dropped(known)
        t_land = e.t
        e = seen.get(e.date, e)
        k = known.index(e) if e in known else -1
        lo = max(0, min(k - 2, len(known) - 4))
        shown = known[lo:lo + 4]
        # a label printing a figure the narration has not said yet gives the next line away: not this timeline
        spoiler = k < 0 or any(spoils_figure(inp, u, x.label) for x in shown)
        if not e.label:
            # "It took what the program earned in 2019" (ep01): no row says who; the year's page, unlabelled
            out += single_date_card(u, e, t_land)
        elif not spoiler and len(shown) >= 2:
            props = {"events": [{"date": x.date, "label": _clip(x.label, 60)} for x in shown],
                     "highlight_index": shown.index(e), "kicker": "The dates so far"}
            out.append(Cand("", "", "graphic", "timeline", props, None, [("reveal", str(shown.index(e)), t_land)], 0.6,
                            f"dates the line ({e.date}): the timeline so far, this event lit on its word",
                            texts=[]))
        elif not spoiler:
            out += single_date_card(u, e, t_land)
    # --- a calendar: the day or weekday the line says (studio/planner/datecards.py)
    from .datecards import calendar_candidates, year_page_candidates
    out += calendar_candidates(inp, units, u)
    if not any(c.component == "calendar" for c in out):
        out += year_page_candidates(inp, units, u)
    # --- the case file: the line's source pulled from the film's file drawer (studio/planner/casefile.py)
    from .casefile import case_file_candidates
    out += case_file_candidates(inp, units, u)
    # --- people
    for e in it.entities:
        if e.kind != "person":
            continue
        a = next((x for x in inp.assets if x.kind == "portrait" and e.name in x.people), None)
        if a is None:
            continue
        role = _clip(re.sub(re.escape(e.name), "", a.meta.get("shows") or "").replace("portrait", "").strip(" ,·-") or
                     u.intent.labels.get("role:" + e.name, ""), 38)
        # centred: alone on the stage a portrait set left leaves the right half empty (ep01 u001, kit-fix3 census)
        props = {"src": a.id, "name": e.name, "position": "center", "treatment": "bw"}
        if role:
            props["role"] = role
        out.append(Cand("", "", "graphic", "portrait_frame", props, f"photo:{a.id}", [], 0.84,
                        f"names {e.name}; a licensed portrait is in the library", provenance="real", credit=a.credit,
                        media={"type": "photo", "asset": a.id}, texts=[]))
    # --- real pictures and footage
    # relevance = what CLIP sees in the picture (and its caption) against the line, with the tag overlap as a weak
    # prior (embed.py). Without the model: tags alone, as before.
    concrete = not (it.quote and it.quote.verbatim) and it.mechanism is None
    abstract = it.abstraction in ("emotion", "consequence", "time") and not figs and it.quote is None and \
        it.mechanism is None
    named_real = any(e.kind in ("person", "org", "place") for e in it.entities)
    coded_line = abstract or (it.abstraction == "concrete" and not named_real)

    def sem_of(key: str) -> tuple[float, str]:
        if M.rel is None:
            return 0.0, ""
        im, cp, comb = M.rel.score(u.idx, key)
        sem = max(-1.0, min(1.0, (comb - 0.55) / 0.35))
        return sem, f"CLIP {comb:.2f} (picture {im:.2f}, caption {cp:.2f})"

    def real_rel(tag: float, sem: float, note: str, base_rel: float, tag_w: float) -> tuple[float, str]:
        if M.rel is None:
            return base_rel + tag_w * tag, ""
        r = 0.30 + 0.45 * sem + 0.25 * tag
        extra = ""
        if sem < 0.15 and (abstract or not named_real):
            # literal-but-wrong: the line is about an idea and this picture shows something else; a coded move
            # (plate, diagram, number) says it better, unless the real-picture budget needs it
            r -= 0.18
            extra = "; " + LITERAL_WRONG
        return r, f" [{note}{extra}]"
    for a in inp.assets:
        if a.kind not in ("photo", "video"):
            continue
        if M.entity_conflict(u, a):
            continue   # a named-entity mismatch rules the picture out (no budget may force it)
        s, hit = M.score(u, a)
        base = s
        if a.kind == "video":
            if not concrete:
                continue
            for off, ln in a.windows:
                sem, note = sem_of(f"{a.id}@{off:g}")
                rel, tail = real_rel(base, sem, note, 0.18, 0.75)
                why = (f"real footage of what the line names ({', '.join(hit)})" if hit and sem >= 0 else
                       "real footage that matches the line" if sem >= 0.4 else
                       "real moving footage (B-roll under the line): the footage budget") + tail
                out.append(Cand("", "", "video", None, {}, f"clip:{a.id}@{off:g}", [], rel, why, provenance="real",
                                credit=a.credit, media={"type": "clip", "asset": a.id, "offset": off}, camera="none",
                                designed=False, literal_wrong=LITERAL_WRONG in tail))
            continue
        sem, note = sem_of(a.id)
        if base < 0.06 and not concrete and sem < 0.3:
            continue
        rel, tail = real_rel(base, sem, note, 0.15, 0.8)
        if a.meta and a.meta.get("texture"):  # period texture (sourcing/texture.py): near the paragraphs naming it
            rel += _beat_fit(units, u, a.meta.get("texture_beats"))
        why = (f"licensed photo of what the line names ({', '.join(hit)})" if hit and sem >= 0 else
               "licensed photo that matches the line" if sem >= 0.4 else "licensed photo (B-roll)") + tail
        title = picture_title(a.meta or {})
        props = {"src": a.id, "style": "print", "side": "right", **({"title": title} if title else {}),
                 "treatment": "bw" if a.archive else "color"}
        if a.year:
            props["pill"] = str(a.year)
        out.append(Cand("", "", "graphic", "photo_prop", props, f"photo:{a.id}", [], rel, why, provenance="real",
                        credit=a.credit, media={"type": "photo", "asset": a.id}, texts=[title] if title else [], literal_wrong=LITERAL_WRONG in tail))
        if a.archive and hit and sem >= 0.4 and LITERAL_WRONG not in tail:
            # a reprise: the archive picture again, as a detail of it (a portrait print cut from the landscape frame,
            # no caption: it is the picture already captioned), when the line names what it shows once more
            # (centred: no focus_x/focus_y -- the desk world's print reads them as 0-1, the schema as 0-100)
            rp = {"src": a.id, "style": "print", "side": "left", "aspect": "portrait",
                  "treatment": props["treatment"], "reprise": True}
            out.append(Cand("", "", "graphic", "photo_prop", rp, f"reprise:photo:{a.id}", [], rel - 0.2,
                            why + f": a reprise, a detail of the picture shown {REPRISE_GAP_S:.0f}+ s earlier",
                            provenance="real", credit=a.credit, media={"type": "photo", "asset": a.id},
                            reprise=f"photo:{a.id}", reprise_words=tuple(norm(h) for h in hit)))
        past = any(_date_key(x.date)[0] < 1990 for x in it.dates) or bool(PAST_WORDS.search(u.text))
        if a.archive and (base >= 0.1 or past or sem >= 0.4):
            out.append(Cand("", "", "image", None, {}, f"photo:{a.id}", [], rel + 0.06,
                            why + f": an archive print ({a.year}), paper and grain", provenance="real", credit=a.credit,
                            media={"type": "print", "asset": a.id}, literal_wrong=LITERAL_WRONG in tail))
        elif a.width >= 1500 and (base >= 0.12 or sem >= 0.4):
            out.append(Cand("", "", "image", None, {}, f"photo:{a.id}", [], rel + 0.04, why + ", full-bleed",
                            provenance="real", credit=a.credit, media={"type": "still", "asset": a.id},
                            literal_wrong=LITERAL_WRONG in tail))
    # --- plates: abstract lines first (metaphor family first); a named line only when no real picture shows its idea
    best_real = max((sem_of(f"{a.id}@{off:g}" if a.kind == "video" else a.id)[0]
                     for a in inp.assets if a.kind in ("photo", "video")
                     for off, _ in (a.windows if a.kind == "video" else [(0, 0)])), default=0.0) if M.rel else 1.0
    plate_ok = abstract and not named_real or (M.rel is not None and not figs and it.quote is None
                                               and it.mechanism is None and best_real < 0.3)
    if plate_ok:
        fam = [w for w in re.findall(r"[a-z]+", (inp.metaphor_family or "").lower()) if len(w) > 3]
        for a in inp.assets:
            if a.kind != "plate":
                continue
            s, hit = M.score(u, a)
            meta = any(w[:5] in a.text.lower() for w in fam)
            sem, note = sem_of(a.id)
            if M.rel is None:
                rel = 0.22 + 0.7 * s + (0.12 if meta else 0)
                if s < 0.05 and not meta:
                    continue
            else:
                rel = 0.30 + 0.35 * sem + 0.3 * s + (0.1 if meta else 0) - (0.08 if named_real else 0)
                if sem < -0.2 and s < 0.05 and not meta:
                    continue
            # a plate the plates stage drew FOR some paragraphs belongs there: pull it to them, push it off the rest
            rel += _beat_fit(units, u, a.meta.get("beats") if a.meta else None)
            why = (f"an abstract line ({it.abstraction}); the house plate " if abstract else
                   "no real picture shows this line's idea; the house plate ") + \
                f"'{a.id.split(':')[1]}' maps it" + (f" (the {inp.metaphor_family} family)" if meta else "") + \
                (f": {', '.join(hit)}" if hit else "") + (f" [{note}]" if note else "")
            out.append(Cand("", "", "graphic", "illustration_plate", {"src": a.id, "push": "in"}, a.id, [], rel, why,
                            provenance="generated", credit=a.credit, media={"type": "plate", "asset": a.id},
                            metaphor=meta))
    # --- the Map Room and macro inserts (studio/planner/inserts.py): what a line with no picture can still SHOW
    from .inserts import Places, macro_candidates, place_candidates, pronoun_led, quote_candidates
    P = inp.__dict__.get("_places")
    if P is None or P[0] is not units:
        P = (units, Places(inp, units))
        inp.__dict__["_places"] = P
    out += place_candidates(inp, units, u, P[1])
    out += macro_candidates(inp, units, u, P[1])
    out += quote_candidates(inp, units, u)
    # --- the question
    if it.question and u.intent.labels.get("card") and not pronoun_led(u.intent.labels["card"]):
        txt = _clip(u.intent.labels["card"], 28)
        out.append(Cand("", "", "graphic", "hero_number", {"text": txt, "tone": "ink", "pill": card_pill(u)},
                        None, [], 0.5, "asks the film's question: one text card for the act", texts=[txt]))
    # the last resort: the line's own words as a type card (one per act; a relaxation past that), only a phrase that
    # stands on its own (inserts.card_phrases: a sentence, a clause, or the noun phrase that closes one). A line with
    # none gets no type card: a fragment ("SAID FORGED RECEIPTS SHOWED") is worse than another kind of shot
    from .inserts import card_phrases, clause_card, weak_card
    prev_text = " ".join(v.display or v.text for v in units[max(0, u.idx - 2):u.idx])
    line = u.display or u.text
    phrases = card_phrases(line, context=prev_text)
    # a card of two words or fewer with no figure and no name ("THE RECEIPTS", "A BANK", "THE HOLE") tells the viewer
    # nothing new: the line's strongest whole clause up to 36 characters stands in when it has one, and a card that
    # stays weak scores under every other visual, so it is set only when nothing else fits the line
    clause_only = not phrases
    if not phrases or weak_card(phrases[0], line):
        # a line with no phrase of its own still may hold a whole clause ("IT COULDN'T PRICE ITS WAY OUT", ep02 u067):
        # with neither, the search's fallback set the whole sentence as a title (ten of them in ep02). Such a card
        # scores a little under the others: it is there for the line nothing else fits (salad_back took two more
        # cards in place of pictures at an even score)
        whole = clause_card(line, prev_text)
        if whole:
            phrases = [whole] + [c for c in phrases if not weak_card(c, line)]
    if phrases and not weak_card(phrases[0], line) and _object_cut(line, phrases[0]):
        # a verb's object cut off its clause ("THIS MAN FOREVER" of "American had sold this man forever", ep02 u010):
        # the whole clause when it fits says who did what
        whole = clause_card(line, prev_text)
        if whole and whole.lower().endswith(phrases[0].lower()) and len(whole) > len(phrases[0]):
            phrases = [whole] + phrases
    txt = phrases[0] if phrases else ""
    if u.intent.labels.get("type") and not pronoun_led(u.intent.labels["type"]):
        txt = u.intent.labels["type"]     # the model's pick of the line's own words that stand alone (llm.type_card_ok)
    if u.intent.labels.get("card") and not pronoun_led(u.intent.labels["card"]):
        txt = u.intent.labels["card"]
    # a second wording: when the first repeats a card already shown (the narration echoes its own phrases: "as good
    # as cash" at 2:37 and 7:53, salad_back), the search takes this one instead of relaxing text_repeat
    alts = [c for c in phrases if c and _norm_card(c) != _norm_card(txt)]
    # a card holding a number or year the voice has not said yet gives it away ("THE PASS WAS BORN IN 1981" on the
    # cut, 1.7 s before "nineteen eighty one", ep02 u013: plan_lint figure_spoiler): a wording without it goes first
    said_at = next((a for w, a, _ in inp.words[u.i0:u.i1] if _NUMBER_WORD.search(w)), None)
    if said_at is not None and said_at - u.start > 1.2 and re.search(r"\d", txt) and \
            not u.intent.labels.get("type") and not u.intent.labels.get("card"):
        clean = [c for c in phrases if not re.search(r"\d", c) and not weak_card(c, line)]
        if clean:
            txt = clean[0]
            alts = [c for c in phrases if c and _norm_card(c) != _norm_card(txt)]
    for k, t in enumerate([txt] + alts[:1]):
        if len(t) < 6:
            continue
        out.append(Cand("", "", "graphic", "hero_number", {"text": t.upper().rstrip(","), "tone": "ink",
                                                           "pill": card_pill(u)},
                        # the words are the card's asset: once per film ("HAUPT'S CUSTOMERS" at 5:07 and again at
                        # 9:30, salad_back u065/u123 -- 4 minutes apart, outside the text_repeat window)
                        f"card:{_norm_card(t)}", [], -1.5 - 0.05 * k - (WEAK_CARD_COST if weak_card(t, line) else 0.0)
                        - (CLAUSE_ONLY_COST if clause_only else 0.0),
                        "nothing in the library fits this line: its own words, set as a type card"
                        + (" (a second wording)" if k else "") + (" (a weak card: two words, no figure, no name)"
                                                                 if weak_card(t, line) else ""), texts=[t.upper()]))
    out = [fix_syncs(c, u, inp.words, R) for c in out]
    return [finish(c, u, R) for c in out if c is not None]


# ---------------------------------------------------------------- diagram candidates (depend on the chain)

@dataclass
class DiagramState:
    shown: str | None = None        # the last state put on screen
    focus: str | None = None        # where its camera rested
    story: str | None = None        # the latest state the narration has fired
    hidden: tuple[str, ...] = ()    # parts held back for a later word
    last_t: float = -1e9            # end of the last diagram shot
    last_change_t: float = -1e9
    exits: bool = False
    full_chapters: tuple[int, ...] = ()
    lit: str | None = None          # the actor the last diagram shot spotlit
    run: int = 0                    # diagram shots back to back up to the last one


RELIGHT_WINDOW_S = 75.0   # a relight of a state's actor is offered this long after the last diagram shot
RELIGHT_REL = 0.12        # under every move that shows the line's own thing; over any type card


RELIGHT_ACTORS = 6        # actors offered per line (each once per state: its asset key)
RELIGHT_RUN = 2           # a relight never makes a run of diagram shots longer than this (a spotlight: this + 1)


PREVIEW_WINDOW_S = 20.0   # a line naming the first state's actor this soon before the state's own word previews it
PREVIEW_REL = 0.3


_READS: dict[tuple, bool] = {}


def relight_reads(dm, story: str, actor: str) -> bool:
    """Whether lighting `actor` on `story`'s resting camera reads on screen: whole in frame and no weak spot
    (diagram_layout.spot_reads, ~0.1 s a call, cached). The single legibility gate for relights, previews and
    spotlights straight after another diagram shot (ep02: a 20px chip on the miniature lit to a glow)."""
    if dm.spec is None or dm.component != "spine_diagram":
        return True
    key = (id(dm.spec), story, actor)
    if key not in _READS:
        from studio.schemas.diagram_layout import spot_reads
        try:
            _READS[key] = bool(spot_reads(dm.spec, story, actor))
        except Exception:      # a spec the layout cannot compile reads as nothing to light
            _READS[key] = False
    return _READS[key]


_COMPILED: dict[int, object] = {}


def _spine_compiled(dm):
    """The spine spec as the renderer gets it (validate_props compiles it), and a props normaliser: the planner's
    focus "all" is the state's rest (fit_sX) there. None when the spec does not compile."""
    if dm is None or dm.spec is None or dm.component != "spine_diagram":
        return None
    key = id(dm.spec)
    if key not in _COMPILED:
        try:
            from studio.schemas.diagram import DiagramSpec
            from studio.schemas.diagram_layout import compile_spec
            _COMPILED[key] = compile_spec(DiagramSpec.model_validate(dm.spec))
        except Exception:
            _COMPILED[key] = None
    spec = _COMPILED[key]
    if spec is None:
        return None
    rest = {st.name: st.focus for st in spec.states}

    def norm(p: dict) -> dict:
        p = dict(p)
        if p.get("focus") == "all":
            p["focus"] = rest.get(p.get("state"))
        if p.get("from_focus") == "all" and p.get("from_state"):
            p["from_focus"] = rest.get(p["from_state"])
        return p
    return spec, norm


def spine_follow(dm, a: dict, b: dict) -> dict:
    """B's props chained after A on the drawing (diagram_layout.spot_follow): a spotlight in the state A ended on with
    a cut-in continues from A's camera (from_focus = A's spot focus) instead of opening from the rest, so two
    neighbouring pushes are one move, not a jump cut (salad u063 > u064, u116 > u117). Else B unchanged."""
    got = _spine_compiled(dm)
    if got is None or not b.get("light"):
        return b
    spec, norm = got
    try:
        from studio.schemas.diagram_layout import spot_follow
        fb = spot_follow(spec, norm(a), norm(b))
    except Exception:
        return b
    return {**b, "from_focus": fb["from_focus"]} if fb.get("from_focus") != norm(b).get("from_focus") else b


def spine_cams_jump(dm, a: dict, b: dict) -> bool:
    """Whether two adjacent spine shots (props a then b, b as spine_follow leaves it) would cut badly: between
    near-identical cameras, a small zoom or shift of the same drawing (diagram_layout.cams_jump on shot_cams: A's last
    camera, B's first; cut_qc join_jump), or from a light on the drawing to the same state unlit on the same camera
    (ep02 u030 > u031: the grown "+$150K" snapped back across the cut)."""
    got = _spine_compiled(dm)
    if got is None:
        return False
    spec, norm = got
    try:
        from studio.schemas.diagram_layout import cams_jump, shot_cams
        last_a, first_b = shot_cams(spec, norm(a))[1], shot_cams(spec, norm(b))[0]
    except Exception:
        return False
    if a.get("light") and not b.get("light") and a.get("state") == b.get("state") == b.get("from_state") and \
            not b.get("reveal") and all(abs(x - y) < 1e-6 for x, y in zip(last_a, first_b)):
        return True
    return bool(cams_jump(last_a, first_b))


HIDE_EMPTIES = (1.6, 160.0)    # a held-back part that grows its side's margin this much (x, and px) carried the side


def spine_hide_leans(dm, props: dict) -> bool:
    """Whether holding back props.hide empties a side of the shot's settled frame (diagram_layout.shot_lean, the kit's
    `lopsided`) where the shot with every part shown would not: ep02 u090, S8's resting camera framed to hold UPHELD,
    held back on a lit wide hold -- the right third empty, its margin 240 px to 480 px. Such a hold is not planned;
    the line takes another shot (the part's own word still lands it)."""
    if not props.get("hide"):
        return False
    got = _spine_compiled(dm)
    if got is None:
        return False
    spec, norm = got
    try:
        from studio.schemas.diagram_layout import shot_lean
        p = norm(props)
        (lean, st), (lean0, st0) = shot_lean(spec, p), shot_lean(spec, {**p, "hide": []})
    except Exception:
        return False
    if lean0:
        return False     # leans with every part shown: the hold-back is not what tips it
    if lean:
        return True
    if not st or not st0:
        return False
    # under the kit's verdict yet: the part was the weight of its side (u090: 240 px -> 480 px, the kit's dx -0.19
    # where the layout model reads -0.11)
    m, m0 = st["margins"], st0["margins"]
    grow, px = HIDE_EMPTIES
    return any(m[k] >= grow * max(m0[k], 1.0) and m[k] - m0[k] >= px for k in ("left", "right"))


def _preview(inp: Inputs, units: list[Unit], u: Unit, d: "DiagramState", R: dict) -> list[Cand]:
    """Before the diagram's first state is fired: a line naming one of its actors, shortly before the state's own word,
    shows the scale with just the actors named so far (the rest hidden); the next such line adds its actor; the
    state's word brings the rest (the build-completion branch of diagram_candidates). The cold open's lines get a
    picture of what they are about, drawn only from the story's own diagram, instead of a row of type cards."""
    dm = inp.diagram
    first = dm.states[0]
    fire = next((v for v in units[u.idx + 1:] if v.intent.mechanism is not None
                 and v.intent.mechanism.source != "reveal"), None)
    if fire is None or fire.intent.mechanism.state != first.id or not 0 < fire.t0 - u.t0 <= PREVIEW_WINDOW_S:
        return []
    if d.shown not in (None, first.id) or (d.shown == first.id and not d.hidden):
        return []
    from .intent import bound_mentions
    words = {e["id"]: " ".join(str(e.get(k) or "") for k in ("text", "sub", "label"))
             for e in ((dm.spec or {}).get("elements") or [])}
    # an actor printing a figure the narration has not said yet would give the next line away
    pool = [e for e in first.adds if dm.elements.get(e) and dm.elements[e].spot and relight_reads(dm, first.id, e)
            and not spoils_figure(inp, u, words.get(e, ""))]
    if d.shown is not None:
        pool = [e for e in pool if e in d.hidden]
    said = sorted(list(u.intent.mentions) + list(bound_mentions(inp, u)), key=lambda m: m[1])
    named = list(dict.fromkeys(m[0] for m in said if m[0] in pool))[:2]
    if not named:
        return []
    rest = dm.rest_focus.get(first.id, "all")
    held = [e for e in first.adds if e not in named and (d.shown is None or e in d.hidden)]
    props = {"state": first.id, "focus": rest, "accent": named[0], "light": named, "hide": held}
    if d.shown is not None:
        props.update({"from_state": first.id, "from_focus": d.focus or rest, "reveal": named})
    if dm.spec is not None:
        props["spec"] = dm.spec
    t = {m[0]: m[1] for m in reversed(said)}
    syncs = [("reveal", str(k), t[e]) for k, e in enumerate(named)]
    why = (f"names \"{next(m[2] for m in said if m[0] == named[0])}\" before {first.id} is fired: the "
           f"{named[0].replace('_', ' ')} on the scale alone, the rest of the drawing still to come")
    c = Cand("", "", "graphic", "spine_diagram", props, f"preview:{first.id}:{'+'.join(named)}", syncs, PREVIEW_REL,
             why, camera="focus", designed=False, stand_in=True,
             diagram={"state": first.id, "focus": rest, "hidden": tuple(held), "revealed": tuple(named)})
    return [finish(c, u, R)]


def stands_in(c: Cand) -> bool:
    """Whether `c` only stands in for a type card (Cand.stand_in)."""
    return c.stand_in


def _relight_actors(dm, story: str, d) -> list[str]:
    """The actors to light again in a state, in order: its accent, the actors it brought in, then the others drawn
    in it; never the actor the last diagram shot lit (that would be the same shot twice) or a held-back part."""
    st = next((x for x in dm.states if x.id == story), None)
    if st is None:
        return []
    out = []
    for eid in [st.accent] + list(st.adds) + list(dm.elements):
        el = dm.elements.get(eid or "")
        if el is None or not el.spot or eid == d.lit or (eid or "") in d.hidden or eid in out or \
                not relight_reads(dm, story, eid):
            continue
        if el.shown_in and story not in el.shown_in:
            continue
        out.append(eid)
    return out


SPOT_GAP_S = 6.0   # a spotlight never follows a diagram shot this closely (it would read as the same shot, twice)


def _labelled(dm, eid: str) -> bool:
    """Whether a spine element carries its own name on screen (a label, or a token's text)."""
    e = next((x for x in (dm.spec or {}).get("elements") or [] if x.get("id") == eid), None)
    return bool(e and (e.get("label") or e.get("text")))


def _since(u: Unit, d: "DiagramState") -> str:
    gap = u.t0 - d.last_t
    return " (the chain continues)" if gap < 1.0 else f" ({gap:.0f}s after the last diagram shot)"


_WEAK_LINE: dict[tuple, bool] = {}


def card_is_weak(units: list[Unit], u: Unit) -> bool:
    """Whether the line's own type card would be weak (inserts.weak_card) or missing, with no whole clause to stand
    in (inserts.clause_card): only such a line takes a spotlight straight after another diagram shot."""
    key = (id(units), u.idx, u.display or u.text)
    if key not in _WEAK_LINE:
        from .inserts import card_phrases, clause_card, weak_card
        prev = " ".join(v.display or v.text for v in units[max(0, u.idx - 2):u.idx])
        line = u.display or u.text
        ps = card_phrases(line, context=prev)
        _WEAK_LINE[key] = not ps or (weak_card(ps[0], line) and not clause_card(line, prev))
    return _WEAK_LINE[key]


def diagram_candidates(inp: Inputs, units: list[Unit], u: Unit, d: DiagramState, R: dict) -> list[Cand]:
    dm = inp.diagram
    if dm is None:
        return []
    it = u.intent
    mech = it.mechanism
    out = []
    comp = dm.component
    order = [s.id for s in dm.states]
    story = d.story
    if mech is not None and mech.source != "reveal":
        story = mech.state
    if story is None:
        return _preview(inp, units, u, d, R) if comp == "spine_diagram" and mech is None else []
    rest = dm.rest_focus.get(story, "all")
    base: dict = {"state": story}
    if d.shown is not None:
        base["from_state"] = d.shown
    elif mech is None:
        return []   # the diagram is first BUILT on a mechanism event, never opened cold
    pre_s3 = order.index(story) < order.index("S3") if comp == "money_pipe" and "S3" in order else False

    # a state whose own change shot went to a picture is still owed its change: the next diagram shot plays it from
    # the drawing last on screen, rather than cutting to the new drawing cold
    behind = d.shown if (d.shown in order and order.index(d.shown) < order.index(story)) else story

    def el_focus(eid: str, state: str | None = None) -> str | None:
        el = dm.elements.get(eid)
        return (el.foci.get(state or story) or el.focus) if el else None

    syncs: list = []
    props = dict(base)
    why = ""
    rel = 0.0
    stand_in = False
    if comp == "spine_diagram" and mech is not None and mech.source != "reveal" and d.shown == mech.state and \
            d.story is None and d.hidden:
        # the first state's own word after a preview (_preview): what the preview held back arrives on it
        st = dm.states[order.index(mech.state)]
        note_hide = [n.split(":", 1)[1] for n in it.notes if n.startswith("hide:")]
        props.update({"state": story, "from_state": story, "from_focus": d.focus or rest, "focus": rest,
                      "accent": st.accent, "reveal": [h for h in d.hidden if h not in note_hide]})
        if note_hide:
            props["hide"] = note_hide
        # all of them land together (a revealed part keeps no `at` of its own): on the line's first word, so the
        # last of them is not still arriving as the shot cuts (ep02 u019's state word, "forever", ends the line)
        syncs.append(("land", None, u.t0))
        why = f"fires {mech.state} ({st.what.split(':')[0]}) on its line: the parts the preview held back arrive"
        rel = 0.97
    elif mech is not None and mech.source != "reveal" and (d.shown is None or order.index(mech.state) > order.index(d.shown)):
        # diagram_change: the state lands on its word
        st = dm.states[order.index(mech.state)]
        props["accent"] = (dm.elements.get(mech.element).accent if dm.elements.get(mech.element) else None) or st.accent
        hide = [n.split(":", 1)[1] for n in it.notes if n.startswith("hide:")]
        if hide:
            props["hide"] = hide
        syncs.append(("land", None, mech.t))
        foc = el_focus(mech.element)
        if d.shown is None:
            # first appearance: built element by element on the words that name them (C6)
            lit = [m for m in it.mentions if dm.elements.get(m[0]) and dm.elements[m[0]].accent and m[1] > mech.t][:4]
            if lit:
                props["light"] = [m[0] for m in lit]
                syncs += [("reveal", str(k), m[1]) for k, m in enumerate(lit)]
            props["focus"] = rest if rest != "all" else (foc or "all")
        else:
            props["from_focus"] = d.focus or "all"
            props["focus"] = foc or rest
        why = (f"fires {mech.state} ({st.what.split(':')[0]}) on \"{mech.word}\""
               + (" - the diagram's first build" if d.shown is None else f", from {d.shown}"))
        rel = 0.97
    elif mech is not None and mech.source == "reveal" and mech.element and \
            (dm.elements[mech.element].part or "") in d.hidden:
        part = dm.elements[mech.element].part
        props.update({"state": d.shown, "from_state": d.shown, "reveal": [part], "from_focus": d.focus or "all",
                      "focus": el_focus(mech.element) or "all",
                      "accent": dm.elements[mech.element].accent or None})
        syncs.append(("land", None, mech.t))
        why = f"lands the held-back {part} on \"{mech.word}\" (it was hidden when {d.shown} first played)"
        rel = 0.95
    elif comp == "spine_diagram" and d.hidden and _owed_reveal(dm, units, u, d) is not None:
        # the line that named a held-back part went to another shot: the part lands on the next spine shot of its
        # state, early in it, rather than never (ep02 u093 "she sided with American" took the signature insert)
        v = _owed_reveal(dm, units, u, d)
        el = v.intent.mechanism.element
        part = dm.elements[el].part
        props.update({"state": d.shown, "from_state": d.shown, "reveal": [part], "from_focus": d.focus or "all",
                      "focus": el_focus(el) or "all", "accent": dm.elements[el].accent or None})
        syncs.append(("land", None, min(u.end - 0.8, u.start + 0.6)))
        why = f"lands the held-back {part}, named on \"{v.intent.mechanism.word}\" {u.t0 - v.t0:.0f}s ago"
        rel = 0.7
    elif (not d.hidden or comp == "spine_diagram") and d.shown is not None:
        # (a spine's held-back stamp stays hidden through these shots: props.hide below; the money pipe's reversal
        # holds every other diagram shot until it lands)
        # a punch-in on an element the line names (never the same frame as the last diagram shot)
        upto = order.index(story) + 1
        on_screen = {e for st_ in dm.states[:upto] for e in st_.adds}
        known = [m for m in it.mentions if dm.elements.get(m[0]) and (el_focus(m[0]) or dm.elements[m[0]].group)
                 and (m[0] in on_screen or dm.elements[m[0]].group or dm.elements[m[0]].foci.get(story))]
        # an actor on screen with no close-up worth taking (a dense drawing): it can still be spotlit
        # ... named by its alias, or by a noun the story binds to it ("the oil tanks" -> Bayonne, "a suspended firm"
        # -> Haupt: intent.story_bindings), so a line naming an actor never falls to a weak type card
        from .intent import bound_mentions
        named = sorted(list(it.mentions) + [b for b in bound_mentions(inp, u)
                                             if not any(m[0] == b[0] for m in it.mentions)], key=lambda m: m[1])
        spot = [m for m in named if dm.elements.get(m[0]) and dm.elements[m[0]].spot and not el_focus(m[0])
                and (story in dm.elements[m[0]].shown_in if dm.elements[m[0]].shown_in else m[0] in on_screen)]
        grp = [m for m in it.mentions if dm.elements.get(m[0]) and dm.elements[m[0]].group]
        props["from_state"] = behind
        props["state"] = story
        if len(grp) >= 2 and comp == "money_pipe":
            props["light"] = [m[0] for m in grp][:6]
            syncs += [("reveal", str(k), m[1]) for k, m in enumerate(grp[:6])]
            props["focus"] = el_focus(grp[0][0]) or "exits"
            props["from_focus"] = d.focus or "all"
            if pre_s3:
                props["exits"] = True
            why = f"names {len(grp)} {dm.elements[grp[0][0]].group}: each lights on its word"
            rel = 0.82
        elif known:
            eid, t, word = known[0]
            foc = el_focus(eid)
            if foc and foc != d.focus:
                props["focus"] = foc
                props["from_focus"] = d.focus or "all"
                if dm.elements[eid].accent:
                    props["accent"] = dm.elements[eid].accent
                if comp == "money_pipe" and eid == "counter" and story == "S7":
                    figs = [f for f in it.figures if f.unit == "$"]
                    if figs:
                        props["counter"] = round(figs[-1].value, 1)
                        syncs.append(("land", None, figs[-1].t0))
                why = f"names \"{word}\": a punch-in to the {foc}" + (_since(u, d)
                                                                       if d.last_t > 0 else "")
                rel = 0.5 if u.t0 - d.last_t >= 12 else 0.3
        spot = [m for m in spot if m[0] != d.lit]
        # inside SPOT_GAP_S a spotlight reads as the last diagram shot again unless it lights another actor; it is
        # still offered (low) so a line naming an actor is never left to a weak type card
        soon = u.t0 - d.last_t < SPOT_GAP_S
        if soon and not card_is_weak(units, u):
            # a stand-in for a card that says something: only an actor that reads lit on the resting camera
            spot = [m for m in spot if relight_reads(dm, story, m[0])]
        if soon and d.run > RELIGHT_RUN and not card_is_weak(units, u):
            spot = []    # a line naming an on-screen actor prefers it over a type card even this soon (at 0.1, never
            #              the actor the last shot lit), but not as the fourth diagram shot in a row unless its own
            #              card would be weak
        if not why and spot and comp == "spine_diagram":
            # the named actor takes the accent and flashes on its word (one or two of them), on the state's resting
            # camera (from a close-up that is a pull-out, so the actor is surely in frame)
            lit = list(dict.fromkeys(m[0] for m in spot))[:2]
            props["from_focus"] = d.focus or rest
            props["focus"] = rest
            props["accent"] = lit[0]
            props["light"] = lit
            said = {m[0]: m[2] for m in reversed(spot)}
            tags = {e: said[e].upper()[:18] for e in lit if not _labelled(dm, e) and said.get(e)}
            # a name tag only where it has room on the state's resting camera (else the actor lights untagged)
            from studio.schemas.diagram_layout import spotlight_tag_fits
            tags = {e: w for e, w in tags.items() if dm.spec is not None and spotlight_tag_fits(dm.spec, story, e, w)}
            if tags:
                props["tags"] = tags   # an actor drawn as a bare shape is named as it lights
            first = {m[0]: m[1] for m in reversed(spot)}
            syncs += [("reveal", str(k), first[e]) for k, e in enumerate(lit)]
            why = f"names \"{spot[0][2]}\": the {lit[0].replace('_', ' ')} lights up in the machine" + (
                _since(u, d) if d.last_t > 0 else "")
            rel = 0.42 if u.t0 - d.last_t >= 12 else 0.26 if not soon else 0.1
            stand_in = soon and not card_is_weak(units, u)
            if soon:
                why += f"; a new actor lit {u.t0 - d.last_t:.0f}s after the last diagram shot"
        if not why and u.last_in_chapter and d.shown and u.chapter not in d.full_chapters and d.focus not in (None, "all"):
            props.update({"focus": "all", "from_focus": d.focus})
            why = "the chapter's recap: a pull-out to the whole diagram"
            rel = 0.55
    if not why and d.shown is not None and (not d.hidden or comp == "spine_diagram") and mech is None and \
            u.t0 - d.last_t <= 75:
        # still inside the diagram's stretch: re-frame (whole <-> the story's rest focus) as a low-relevance option
        to = "all" if (d.focus or "all") != "all" else (rest if rest != "all" else None)
        if to:
            props = {"state": story, "from_state": behind, "from_focus": d.focus or "all", "focus": to}
            why = ("back to the whole machine" if to == "all" else f"a punch-in to the {to}") + \
                _since(u, d)
            rel = 0.22
    if not why and comp == "spine_diagram" and d.shown is not None and d.shown == story and mech is None and \
            u.t0 - d.last_t <= RELIGHT_WINDOW_S and not (u.t0 - d.last_t < 1.0 and d.run >= RELIGHT_RUN):
        # a line inside the diagram's stretch that names nothing on it: one of the state's actors lit again on the
        # resting camera (what the stretch is about, the drawing as the story has built it), not a type card of the
        # line's words (ep02: 45 cards, 28 of them on lines with no picture-free move at all). Each actor once per
        # state (its asset key), never the one the last diagram shot lit
        from .intent import bound_mentions
        drawn = {m[0] for m in list(it.mentions) + list(bound_mentions(inp, u)) if dm.elements.get(m[0]) and
                 (story in dm.elements[m[0]].shown_in if dm.elements[m[0]].shown_in else True)}
        if drawn:
            return []   # a line naming an actor on this drawing is that actor's (spotlight) or its own card's, never
            #             another actor's relight
        out = []
        for k, a in enumerate(_relight_actors(dm, story, d)[:RELIGHT_ACTORS]):
            pr = {"state": story, "from_state": story, "from_focus": d.focus or rest, "focus": rest,
                  "accent": a, "light": [a]}
            if d.hidden:
                pr["hide"] = list(d.hidden)
            if dm.spec is not None:
                pr["spec"] = dm.spec
            if spine_hide_leans(dm, pr):
                continue    # the held-back part carries the frame's weight (ep02 u090): another actor, or no relight
            # the line does not name it: it lights on the cut, not 1.2 s in waiting for a word (ep02 u083)
            c = Cand("", "", "graphic", comp, pr, f"relight:{story}:{a}", [("reveal", "0", u.start)],
                     RELIGHT_REL - 0.02 * k,
                     f"the stretch's actor ({a.replace('_', ' ')}) lit again on the whole drawing" + _since(u, d),
                     diagram={"state": story, "focus": rest, "hidden": tuple(pr.get("hide") or ()), "revealed": ()},
                     camera="focus", designed=bool(pr["from_focus"] != pr["focus"]), stand_in=True)
            out.append(finish(c, u, R))
        return [c for c in out if c is not None]
    if not why:
        return []
    if props.get("from_state") == behind != story and props.get("state") == story:
        why += f"; plays {story}, owed since its own change went to another shot"
    if comp == "money_pipe":
        if pre_s3 and any(m[0].startswith("exit:") for m in it.mentions):
            props["exits"] = True
        if props.get("state") == "S7" and "copies" not in props:
            names, notes = copies_for(inp, units, u)
            props["copies"] = names
            if notes and len(notes) == len(names):
                props["copy_notes"] = notes
        if props.get("state") != "S7":
            for k in ("copies", "copy_notes", "counter"):
                props.pop(k, None)
    if comp == "spine_diagram" and d.hidden and not props.get("reveal") and not props.get("hide") and \
            props.get("state") == d.shown:
        # a part held back for a later word stays hidden in every shot of its state until that word (ep02 S8:
        # UPHELD / JUNE 30, 2011 waits for "in June twenty eleven she sided with American")
        props["hide"] = list(d.hidden)
        if spine_hide_leans(dm, props):
            return []   # a hold with the weight-bearing part held back leans (ep02 u090): the line takes another shot
    props = {k: v for k, v in props.items() if v not in (None, [], "")}
    if comp == "spine_diagram" and dm.spec is not None:
        # the renderer draws the diagram from its DiagramSpec: every spine shot carries it (validate_props needs it)
        props["spec"] = dm.spec
    if comp == "money_pipe" and props.get("state") == props.get("from_state") and not (
            props.get("light") or props.get("reveal") or props.get("counter")):
        # a re-frame whose two foci resolve to the same camera is a held frame, not a move
        from studio.planner.framing import pipe_cam
        if pipe_cam(props) == pipe_cam(props, focus_key="from_focus"):
            return []
    c = Cand("", "", "graphic", comp, props, None, syncs, rel, why, stand_in=stand_in,
             diagram={"state": props.get("state"), "focus": props.get("focus") or props.get("from_focus") or rest,
                      "hidden": tuple(props.get("hide") or ()), "revealed": tuple(props.get("reveal") or ())},
             camera="focus", designed=bool(props.get("from_focus") and props.get("focus") and
                                           props["from_focus"] != props["focus"]))
    return [finish(c, u, R)]


def copies_for(inp: Inputs, units: list[Unit], u: Unit) -> tuple[list[str], list[str]]:
    """S7 copies: the diagram's own company plus the organisations that 'borrowed' in this chapter, with their
    figures as notes."""
    names, notes = [], []
    seal = "United"
    for v in units:
        if v.chapter != u.chapter:
            continue
        for m in re.finditer(r"\b([A-Z][a-z]+)\s+(?:borrowed|took|raised)\b", v.display if v.display != v.text else
                             v.text):
            n = m.group(1)
            if n not in names and n not in ("That", "The", "Its", "Three"):
                names.append(n)
                f = next((g for g in v.intent.figures if g.unit == "$" and g.t0 >= v.t0), None)
                if f is None:
                    nxt = units[v.idx + 1] if v.idx + 1 < len(units) else None
                    f = next((g for g in (nxt.intent.figures if nxt else []) if g.unit == "$"), None)
                notes.append(f.display if f else "")
    names = [seal] + [n for n in names if n != seal]
    notes = [""] + notes
    if not all(notes[1:]) or len(names) > 3:
        return names[:3], []
    # the company's own figure: the largest $ figure said for it earlier
    own = max((f for v in units if v.idx < u.idx for f in v.intent.figures if f.unit == "$" and f.scale >= 1e9
               and v.chapter == u.chapter - 2), key=lambda f: f.magnitude, default=None)
    notes[0] = own.display if own else ""
    return names[:3], notes[:3] if all(notes[:3]) else []


def load(rules: dict | None = None) -> dict:
    return rules or load_rules()


def _np_ok(label: str) -> bool:
    from .labels import noun_phrase_ok
    return noun_phrase_ok(label)


def _owed_reveal(dm, units: list[Unit], u: Unit, d) -> Unit | None:
    """The earlier line that named a part still held back in the state on screen (its reveal went to another shot)."""
    for v in units[:u.idx]:
        m = v.intent.mechanism
        if m is not None and m.source == "reveal" and m.state == d.shown and m.element in dm.elements and \
                (dm.elements[m.element].part or "") in d.hidden:
            return v
    return None
