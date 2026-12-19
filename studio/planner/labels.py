"""A quality gate for labels taken from the narration's words.

A figure's label is the narration's words next to the number (studio.planner.moves.fig_label). Cut out of their
sentence they can read as junk under a figure: "on oil valued at" ($4M, salad_back u105), "One part" ($750,000,
u154). A label must read as a noun phrase: no leading preposition or conjunction, no article on its own, no trailing
preposition, conjunction, article or participle, and at least one content noun. A label that fails is not shown;
the line's subject stands in when the figure is what its verb says the subject is, paid, owed or held.
"""
from __future__ import annotations

import re

from .inputs import norm

PREPS = {"of", "in", "on", "at", "to", "for", "from", "by", "with", "about", "after", "before", "into", "over",
         "under", "than", "per", "as", "like", "during", "against", "between", "through"}
CONJ = {"and", "or", "but", "so", "that", "which", "who", "whose", "while", "because", "if", "then", "nor", "yet"}
DETS = {"a", "an", "the", "this", "that", "these", "those", "its", "his", "her", "their", "our", "your", "my", "some",
        "any", "each", "every", "no", "all", "most", "more", "less", "much", "many", "few", "another", "other"}
PRONOUNS = {"it", "he", "she", "they", "we", "you", "i", "that's", "it's", "there", "here", "what", "this", "these",
            "them", "him", "us", "one"}
AUX = {"is", "are", "was", "were", "be", "been", "being", "has", "have", "had", "do", "does", "did", "will", "would",
       "can", "could", "should", "may", "might", "must", "shall", "s"}
# nouns too empty to say what a figure is
VAGUE_NOUNS = {"part", "thing", "things", "way", "lot", "bit", "kind", "sort", "one", "ones", "much", "some", "stuff",
               "number", "amount", "figure", "total", "point", "case", "time", "times"}
_NUM = re.compile(r"^(?:\$?[\d,.]+%?|zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|"
                  r"thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|billion)$", re.I)


def _w(word: str) -> str:
    return norm(word.strip(" ,.;:!?\"'\u201c\u201d\u2018\u2019()"))


_IRREGULAR_PARTICIPLES = {"left", "held", "paid", "made", "built", "kept", "lost", "sold", "taken", "given", "done",
                          "gone", "seen", "known", "shown", "owed", "lent", "spent", "brought", "bought", "caught",
                          "found", "told", "won", "drawn", "written", "set"}


_EED_PARTICIPLES = {"agreed", "freed", "decreed", "guaranteed", "refereed", "disagreed"}


def _participle(w: str) -> bool:
    if w.endswith("eed") and w not in _EED_PARTICIPLES:
        return False        # "cottonseed", "speed", "greed": nouns, not participles
    return (len(w) > 4 and (w.endswith("ed") or w.endswith("ing")) and w not in ("thing", "things", "building",
                                                                                "holdings", "proceeds", "savings")) \
        or w in _IRREGULAR_PARTICIPLES


def content_nouns(label: str) -> list[str]:
    """The words of a label that can be what it names: not function words, numbers, verbs-by-form or vague nouns."""
    out = []
    for raw in label.split():
        w = _w(raw)
        if not w or w in PREPS | CONJ | DETS | PRONOUNS | AUX | VAGUE_NOUNS or _NUM.match(w) or _participle(w):
            continue
        out.append(w)
    return out


def _collateral(label: str) -> bool:
    """"against SkyMiles": what a loan was raised against, a name. The one prepositional label that reads on a
    ledger row on its own."""
    ws = label.strip(" ,").split()
    return 2 <= len(ws) <= 4 and ws[0].lower() == "against" and ws[1][:1].isupper()


def noun_phrase_ok(label: str) -> bool:
    """Whether a label reads as a noun phrase on its own ("Haupt's capital", "warehouse receipts", "of cash a day"
    fails: it starts on a preposition)."""
    ws = [_w(w) for w in label.split() if _w(w)]
    if not ws or "," in label.strip(" ,"):
        return False        # a comma inside: the label runs across a clause break ("fewer miles, cash")
    if _collateral(label):
        return True
    if ws[0] in PREPS | CONJ | AUX or ws[0] in ("thats", "theres", "heres", "whats", "hes", "shes", "theyre") or \
            (ws[0] == "its" and len(ws) > 1 and ws[1] in AUX | PREPS | {"about", "a", "the", "not", "just", "only"}):
        return False
    if all(w in DETS | PREPS | CONJ for w in ws):
        return False
    if len(ws) > 1 and (_participle(ws[0]) or ws[0] in _IRREGULAR_PARTICIPLES | {"took", "gave", "bought", "got",
                                                                              "went", "ran"}) and ws[1] in DETS:
        return False        # a verb and its object ("raised the price", "took the cash"): a predicate, not a name
    if re.match(r"^\d", label.strip()) and not re.match(r"^\d{4}\b|^\d+(?:st|nd|rd|th)\b", label.strip()):
        return False        # a broken number leads it ("000 a year": "$47,000" split at its comma)
    if any(w in AUX - {"s"} for w in ws[1:]):
        return False        # a verb inside: a clause, not a name ("capital is short", "those receipts had")
    last = ws[-1]
    if last in PREPS | CONJ | DETS | AUX or _participle(last):
        return False
    return bool(content_nouns(label))


_VERB_AT = re.compile(r"\s(?:is|are|was|were|has|had|have|will|would|could|can|did|does|do|says|said|gets|got|goes|went|"
                      r"takes|took|pays|paid|owes|owed|holds|held|lends|lent|makes|made|[a-z]{3,}ed)\s")


def subject_phrase(text: str, max_words: int = 5) -> str:
    """The line's subject noun phrase by a simple rule: the words before its first verb in the first clause, when
    they start with a name or a determiner and pass noun_phrase_ok ("American Express's warehousing subsidiaries
    were charged ..." -> "American Express's warehousing subsidiaries"). '' when the rule finds none."""
    clause = re.split(r"[,;:.!?\u2014]", text.strip(), maxsplit=1)[0]
    m = _VERB_AT.search(" " + clause + " ")
    if not m:
        return ""
    head = (" " + clause + " ")[:m.start()].strip()
    ws = head.split()
    if not ws or len(ws) > max_words:
        return ""
    first = ws[0]
    if not (first[:1].isupper() and _w(first) not in PRONOUNS | CONJ | PREPS) and _w(first) not in DETS - {"that"}:
        return ""
    if _w(first) in ("but", "so", "and", "then", "still", "yet"):
        return ""
    return head if noun_phrase_ok(head) else ""


_VALUE_VERB = re.compile(r"^(?:is|are|was|were|cost|costs|totaled|totalled|came to|comes to|paid|pays|owed|owes|lost|"
                         r"loses|raised|borrowed|lent|held|holds|reached|ran to|amounted to)\b", re.I)


def subject_of_figure(text: str, spoken: str) -> str:
    """The line's subject when the figure is what the subject's verb says it is, paid, owed or held ("A 1972
    settlement paid seven hundred fifty thousand dollars" -> "A 1972 settlement"); '' otherwise. A subject that is
    merely in the same line ("The tanks held oil valued at four million": the figure is the oil's value, not the
    tanks') is not the figure's label."""
    subj = subject_phrase(text)
    first = (spoken or "").split()[:1]
    if not subj or not first:
        return ""
    rest = text.strip()[len(subj):].strip()
    m = _VALUE_VERB.match(rest)
    if not m:
        return ""
    after = [_w(w) for w in rest[m.end():].split()[:4]]
    lead = [w for w in after[:3] if w in ("about", "nearly", "almost", "some", "over", "roughly", "just", "a", "the")]
    return subj if len(after) > len(lead) and after[len(lead)] == _w(first[0]) else ""


def gated_label(label: str, line_text: str = "", spoken: str = "") -> str:
    """The label when it reads as a noun phrase, else its words before a comma when those do, else a named noun
    phrase after a leading "of" ("of Allied's futures"), else the line's subject when the figure (its `spoken`
    words) is what that subject's verb says (subject_of_figure), else ''."""
    if label and noun_phrase_ok(label):
        return label
    head = label.split(",")[0].strip() if label else ""
    if head and head != label.strip() and noun_phrase_ok(head):
        return head         # "against SkyMiles, its" -> "against SkyMiles"
    ws = (head or "").split()
    if len(ws) >= 3 and _participle(_w(ws[-1])) and noun_phrase_ok(" ".join(ws[:-1])):
        return " ".join(ws[:-1])    # "financial institutions left [with bad loans]" -> "financial institutions"
    rest = re.sub(r"^of\s+", "", head or "", flags=re.I)
    if rest != head and rest[:1].isupper() and noun_phrase_ok(rest):
        return rest         # "of Allied's futures" (8,043 of Allied's futures contracts) -> "Allied's futures"
    return subject_of_figure(line_text, spoken) if line_text else ""


def count_noun(claims: list[str], display: str, max_words: int = 4) -> str:
    """What a bare count counts, from the facts that state it ("8,043 of Allied's futures contracts were held"
    -> "Allied's futures contracts"; "carrying 8,043 contracts" -> "contracts"); '' when no fact names it."""
    digits = re.sub(r"\D", "", display.split(".")[0])
    if not digits:
        return ""
    num = ",?".join(digits)      # "8043" or "8,043", as either side writes it
    for claim in claims:
        for m in re.finditer(r"(?<![\d,.$])" + num + r"(?![\d,.%])\s+(of\s+)?([^.;:,()]+)", claim or ""):
            words = []
            for w in m.group(2).split()[:max_words + 2]:
                lw = _w(w)
                if lw in AUX or lw in CONJ or (lw in PREPS and words) or lw in ("them", "it", "those", "these"):
                    break
                words.append(w)
            phrase = " ".join(words[:max_words]).strip()
            if phrase and noun_phrase_ok(phrase):
                return phrase
            # "Allied had 10,273 futures contracts, with 8,043 held for it by Haupt": the count is a part of a
            # counted whole named just before it in the same sentence; it counts the same thing
            head = re.split(r"[.;]", claim[:m.start()])[-1]
            whole = list(re.finditer(r"(?<![\d$])\d[\d,]*\s+([a-z][a-z'-]*(?:\s+[a-z][a-z'-]*){0,2})", head))
            if whole:
                ws = []
                for w in whole[-1].group(1).split():
                    if _w(w) in AUX | CONJ | PREPS:
                        break
                    ws.append(w)
                phrase = " ".join(ws)
                if phrase and noun_phrase_ok(phrase):
                    return phrase
    return ""


def share_of(claims: list[str], display: str, max_words: int = 5) -> str:
    """What a bare percentage is a share of, from the facts that state it ("Allied bought about 90% of the cottonseed
    oil futures traded on the Exchange" -> "of the cottonseed oil futures"); '' when no fact names it."""
    m0 = re.match(r"\s*([\d.]+)\s*%", display or "")
    if not m0:
        return ""
    for claim in claims:
        for m in re.finditer(r"(?<![\d.])" + re.escape(m0.group(1)) + r"\s*(?:%|percent)\s+of\s+([^.;:,()]+)", claim or ""):
            words = []
            for w in m.group(1).split()[:max_words + 2]:
                lw = _w(w)
                if lw in AUX or lw in CONJ or (lw in PREPS and words) or lw in PRONOUNS or (_participle(lw) and words):
                    break
                words.append(w)
            phrase = " ".join(words[:max_words]).strip()
            if phrase and noun_phrase_ok(phrase):
                return "of " + phrase
    # a change, not a share: "program net cash flow up about 80%" -> "program net cash flow up" (ep01 u026)
    for claim in claims:
        for m in re.finditer(r"([^.;:,()]+?)\s+(up|down|rose|fell|grew|jumped|dropped|climbed)\s+(?:by\s+)?"
                             r"(?:about|nearly|almost|roughly|some|approximately|around)?\s*" + re.escape(m0.group(1)) +
                             r"\s*(?:%|percent)", claim or ""):
            ws = m.group(1).split()[-max_words:]
            while ws and (_w(ws[0]) in PREPS | CONJ | AUX or ws[0][:1].isdigit()):
                ws = ws[1:]
            phrase = " ".join(ws).strip()
            if phrase and noun_phrase_ok(phrase):
                way = "up" if m.group(2).lower() in ("up", "rose", "grew", "jumped", "climbed") else "down"
                return f"{phrase} {way}"
    return ""


def passive_clause(label: str) -> str:
    """A fact's own short passive clause about what a sum is ("warehouse receipts had been forged" under $39M, F27):
    a noun phrase, a passive verb, a participle and nothing after it. '' otherwise."""
    m = re.match(r"^(.+?) (?:had been|has been|have been|were|was) (\w+)$", (label or "").strip())
    if not m or len(label.split()) > 6 or not noun_phrase_ok(m.group(1)) or not _participle(_w(m.group(2))):
        return ""
    return label.strip()


def lead_phrase(label: str) -> str:
    """A figure's narration words that open on "of" or a purpose "to": under a big figure they read on from it
    ("$4 / of financing for one oil company"; "$60M / to settle claimants' losses"), where gated_label wants a bare
    noun phrase. The rest must be a noun phrase, not a pronoun ("of them") nor a name after "to" ("to Haupt")."""
    ws = (label or "").split(",")[0].strip().split()
    if len(ws) < 2:
        return ""
    first = _w(ws[0])
    if first == "of":
        rest = " ".join(ws[1:])
        return label.split(",")[0].strip() if _w(ws[1]) not in PRONOUNS and noun_phrase_ok(rest) else ""
    if first == "for" and len(ws) >= 3 and _w(ws[1]) in ("every", "each"):
        return label.split(",")[0].strip() if noun_phrase_ok(" ".join(ws[2:])) else ""   # a rate's own clause
    if first == "to" and len(ws) >= 3:
        verb = _w(ws[1])
        if not ws[1][:1].isalpha() or ws[1][:1].isupper() or verb in DETS | PRONOUNS | PREPS | AUX | CONJ or \
                _participle(verb) or verb.endswith("s") or _w(ws[2]) in PRONOUNS:
            return ""
        return label.split(",")[0].strip() if noun_phrase_ok(" ".join(ws[2:])) else ""
    return ""


__all__ = ["content_nouns", "count_noun", "gated_label", "lead_phrase", "passive_clause", "share_of", "noun_phrase_ok", "subject_of_figure", "subject_phrase"]
