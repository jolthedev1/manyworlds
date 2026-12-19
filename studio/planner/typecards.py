"""The type card's house treatment (renderer/src/kit/stage/TypeCard.tsx), picked by what the card's line does.

| role         | the line                                                     | treatment                                   |
|--------------|--------------------------------------------------------------|---------------------------------------------|
| question     | the card's sentence asks ("Why would an airline sell that?") | turn: the question in large serif italic    |
| consequence  | a status word or participle ("SUSPENDED", "VOID", "NOT GUILTY") | stamp: stamped on a dimmed sheet of paper |
| statement    | a clause, the narration's own words ("It couldn't price ...") | typed: typed on the story's paper           |
| name / topic | a noun phrase ("THE HOLE", "HAUPT'S CUSTOMERS")              | slab: display caps on the ground (the card) |

One style -- the Stage's ground and faces, the world's paper and accent -- set four ways. Never three of one
treatment in a row (TYPE_RUN): the third falls to the role's next choice. The words are always the line's own:
`line` is the card's phrase as the display script writes it (its case), else the card's own words.
"""
from __future__ import annotations

import re

TREATMENTS = ("slab", "typed", "turn", "stamp")
TYPE_RUN = 3                 # never this many of one treatment in a row
STAMP_MAX_CHARS, STAMP_MAX_WORDS = 18, 2
_NEGATION = {"NOT", "NEVER", "NO", "UN"}
LINE_MAX = 90

# an outcome word: a stamp says what became of something
_OUTCOME = {"LOST", "GONE", "OVER", "DONE", "BROKE", "SOLD", "SHUT", "CAUGHT", "BANKRUPT", "GUILTY", "VOID", "EMPTY",
            "DEAD", "FREE", "WON", "PAID", "OWED", "INSOLVENT", "CLOSED", "FIRED", "DENIED", "UPHELD", "FORGED",
            "REVOKED", "CANCELLED", "CANCELED", "TERMINATED", "INDICTED", "CONVICTED", "SUSPENDED", "STOPPED",
            "ENDED", "COLLAPSED", "FAILED", "BANNED", "SEIZED", "SETTLED"}
_NOT_PAST = {"NEED", "SPEED", "FEED", "SEED", "BREED", "SHRED", "HUNDRED", "RED", "BED", "SHED", "WED", "BLED",
             "INDEED", "CREED", "GREED"}
# a finite verb: the phrase is a statement (a clause), not a name
_VERBS = {"is", "was", "are", "were", "be", "been", "had", "has", "have", "did", "does", "do", "could", "would",
          "will", "can", "should", "might", "must", "paid", "pays", "sold", "made", "took", "kept", "left", "went",
          "came", "got", "gave", "told", "said", "knew", "thought", "bought", "flew", "lost", "won", "ran", "owed",
          "owes", "means", "meant", "became", "stayed", "held", "began", "ended", "worked", "wanted", "needed"}


def _words(t: str) -> list[str]:
    return re.findall(r"[A-Za-z][A-Za-z'\u2019-]*", t or "")


def _status(x: str) -> bool:
    return x in _OUTCOME or (len(x) > 4 and x.endswith("ED") and x not in _NOT_PAST)


def is_outcome(text: str) -> bool:
    """Whether the card reads like a stamp: a status word or a participle on its own ("SUSPENDED", "DENIED", "PAID",
    "VOID"), or one negated ("NOT GUILTY"). Never a sentence with a subject ("HE STOPPED" is typed or slab) nor a
    noun phrase that holds a participle ("A SUSPENDED FIRM")."""
    w = [x.upper().replace("\u2019", "'") for x in _words(text)]
    if not w or len(w) > STAMP_MAX_WORDS or len(text.strip()) > STAMP_MAX_CHARS:
        return False
    if len(w) == 1:
        return _status(w[0])
    return w[0] in _NEGATION and _status(w[1])


_DET = {"a", "an", "the", "its", "his", "her", "their", "our", "my", "your", "this", "that", "these", "those", "one",
        "two", "every", "each", "no", "some", "any", "another", "own"}
_PRON = {"it", "he", "she", "they", "we", "you", "i", "who", "which", "that", "nobody", "everyone", "someone"}


def is_clause(text: str) -> bool:
    """A statement (a subject and its verb), not a name: a finite verb, a pronoun subject ("IT THREATENS ..."), a
    past form after a noun ("AN EMPLOYEE HANDED HIM ..."), or five words and more (a long name is set as a line)."""
    w = [x.lower().replace("\u2019", "'") for x in _words(text)]
    if len(w) < 3:
        return False
    if len(w) >= 5 or any(x in _VERBS or x.endswith("n't") or x.endswith("'d") for x in w):
        return True
    if w[0] in _PRON:
        return True
    return any(x.endswith("ed") and x.upper() not in _NOT_PAST and i > 0 and w[i - 1] not in _DET
               for i, x in enumerate(w))


def _sentence_with(display: str, phrase: str) -> str:
    """The display line's sentence that holds the phrase (else the one the line ends on)."""
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", display or "") if p.strip()]
    low = phrase.lower()
    return next((p for p in parts if low and low in p.lower()), parts[-1] if parts else "")


def own_case(display: str, phrase: str) -> str:
    """The phrase as the display script writes it ("It couldn't price its way out"), else in sentence case."""
    m = re.search(re.escape(phrase.strip()), display or "", re.I)
    t = m.group(0) if m else phrase.strip().lower()
    return t[:1].upper() + t[1:]


def role_of(text: str, display: str) -> str:
    sent = _sentence_with(display, text)
    if sent.endswith("?") and len(sent) <= LINE_MAX:
        return "question"
    if is_outcome(text):
        return "consequence"
    if is_clause(text):
        return "statement"
    return "name"


PREFER = {"question": ("turn", "typed", "slab"), "consequence": ("stamp", "slab", "turn"),
          "statement": ("typed", "slab", "turn"), "name": ("slab", "turn", "typed")}


def treat(text: str, display: str, recent: list[str]) -> tuple[str, dict]:
    """(treatment, extra props) for a type card; `recent` the treatments of the cards before it, latest last."""
    role = role_of(text, display)
    ok = []
    for t in PREFER[role]:
        if t == "typed" and len(_words(text)) < 2:
            continue      # a lone word typed on a sheet is a label, not a record
        if t == "stamp" and not is_outcome(text):
            continue      # a stamp only says an outcome
        ok.append(t)
    ok = ok or ["slab"]
    run = recent[-(TYPE_RUN - 1):]
    pick = next((t for t in ok if not (len(run) == TYPE_RUN - 1 and all(r == t for r in run))), None)
    if pick is None:
        pick = next(t for t in TREATMENTS if not all(r == t for r in run) and (t != "stamp" or is_outcome(text)))
    extra: dict = {}
    if pick == "turn" and role == "question":
        extra["line"] = _sentence_with(display, text)
    elif pick in ("typed", "turn"):
        line = own_case(display, text)
        if len(line) <= LINE_MAX:
            extra["line"] = line
    return pick, extra


def assign_treatments(shots, units) -> list[str]:
    """Set props.treatment (and line) on every type card of the plan, in order. Returns the treatments set."""
    by_id = {u.id: u for u in units}
    recent: list[str] = []
    for s in shots:
        p = s.props if isinstance(s.props, dict) else None
        if s.component != "hero_number" or p is None or not p.get("text") or p.get("value") is not None:
            continue
        u = by_id.get(s.unit)
        display = (u.display or u.text) if u is not None else ""
        t, extra = treat(str(p["text"]), display, recent)
        p.pop("line", None)
        p["treatment"] = t
        p.update(extra)
        recent.append(t)
    return recent
