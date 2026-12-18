"""Deterministic text measures for spoken narration: figures, years, names, concrete and abstract words, hedges,
narrated verification, narrator credentials, advice, chronology openers. No model calls."""

from __future__ import annotations

import re

from ..script_engine import text as T

WPM = 155  # the narrator's measured pace (Fish s3 at the channel's delivery); house_craft.yaml narration_wpm

NUM = T.NUMBER_WORDS | {"and", "a"}
UNITS = {"dollars", "dollar", "cents", "cent", "percent", "miles", "mile", "million", "billion", "trillion", "thousand",
         "hundred", "times", "seats", "years", "reservations", "flights", "days", "pounds", "euros", "members"}
MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november",
          "december")
YEAR = re.compile(r"^(?:nineteen(?: hundred)?(?: [a-z-]+)?|two thousand(?: and)?(?: [a-z-]+)?|twenty [a-z-]+)$")
STOP = set("""a an the and or but so of to in on at by for with from as is was were be been are it its it's this that these
those he she they them his her their there here then than not no yes do did does done have has had i you we our your
my me us what which who whom whose when where why how all any some one two very just also only even into out up down
over under again more most less such own same other each few both if because while about against between through
during before after above below off once would could should can will may might must shall""".split())

CONCRETE = set("""counter letter card wallet seat seats ticket tickets receipt contract paragraph page desk plane planes airport
envelope lounge booking bookings reservation reservations pass passes court judge courtroom phone cash check cheque
office team name names clause signature stamp tray meal suitcase luggage gate jet runway cabin aisle window notebook
file files docket ledger screen dollar dollars cents miles flight flights seat-back boarding headline newspaper
counterclaim lawsuit lawyer lawyers banker passenger passengers customer customers agent agents security employee
memo email form forms terms chart charts plaque photo sticker cards chair table door room street city bank banks
coin coins bill bills note notes award awards program company airline airlines terminal hall""".split())

ABSTRACT = set("""system systems mechanism mechanisms value values structure structures process processes model models concept
concepts framework frameworks dynamic dynamics factor factors aspect aspects landscape strategy strategies approach
approaches element elements notion notions phenomenon reality nature issue issues incentive incentives economics
logic principle principles paradigm ecosystem complexity implications implication context perspective""".split())

HEDGE = re.compile(r"(?i)\b(?:the record(?: I've seen| we have)? (?:doesn't|does not|never) say|nobody knows|no one knows|"
                   r"it(?:'s| is) not clear|it is unclear|it's unclear|unclear whether|we don't know|we do not know|"
                   r"in fairness|to be fair|to be clear|fairness to|caveat|admittedly|it's worth noting|"
                   r"as far as (?:the record|anyone|we) (?:shows?|knows?|can tell)|can't be sure|cannot be sure|"
                   r"the record is silent|no record (?:says|shows)|reportedly|allegedly|purportedly|is said to|was said to|"
                   r"by (?:his|her|their|the|one|some) (?:own )?(?:reported )?accounts?|by most accounts|"
                   r"according to (?:some|one|his|her|their) (?:accounts?|reports?|telling))\b")
VERIFY = re.compile(r"(?i)\b(?:third[- ]party transcript|secondhand|second-hand|worth checking|we checked|I checked|"
                    r"fact[- ]check|search (?:results?|excerpts?|snippets?)|couldn't (?:verify|confirm)|could not "
                    r"(?:verify|confirm)|unverified|one source says|sources disagree|according to (?:a|one) "
                    r"(?:snippet|excerpt)|I (?:could|can)n't find)\b")
CREDENTIAL = re.compile(r"(?i)\b(?:I(?:'ve| have)? (?:read|seen|reviewed|covered|studied|worked|spent)\b|in my (?:years|"
                        r"experience|career)|as an? (?:former |ex-)?(?:analyst|banker|lawyer|trader|insider|accountant)|"
                        r"when I worked|my (?:clients|readers|years))")
ADVICE = re.compile(r"(?i)\b(?:you should|you need to|you must|make sure (?:you|to)|my advice|consider (?:buying|selling|"
                    r"switching|moving|cancel+ing)|don't (?:buy|sign|sell)|we recommend|I recommend|before you sign|"
                    r"check your (?:own )?(?:card|terms|account|statement))\b")
CHRONO = re.compile(r"(?i)^(?:and )?(?:then|next|later|after that|afterwards|years later|a (?:year|decade|month) later|"
                    r"fast forward|in (?:nineteen|twenty|two thousand)|by (?:nineteen|twenty|two thousand)|"
                    r"in (?:" + "|".join(MONTHS) + r")\b|on the [a-z]+ of (?:" + "|".join(MONTHS) + r"))\b")
CONVERSION = re.compile(r"(?i)\b(?:that's|that is|which is|a day|a year|a month|a week|a minute|an hour|per|each|every|"
                        r"times|as much as|the same as|enough to|worth|more than|less than|about the|the moon|around the|"
                        r"for every|out of every|back)\b")
COMPARISON = re.compile(r"(?i)\b(?:than|versus|vs|compared|not|instead|from|to|against|while|whereas|but)\b")


def sentences(text: str) -> list[str]:
    return T.sentences(text)


def norm_words(text: str) -> list[str]:
    return [w for w in (re.sub(r"[^a-z0-9'-]", "", x.lower()) for x in text.split()) if w]


def figures(sentence: str) -> list[dict]:
    """Spoken figures in a sentence: {start, text, year, big}. Years ('nineteen eighty-one', 'two thousand
    eight') are dates, not figures, unless a unit follows."""
    ws = sentence.split()
    clean = [re.sub(r"[^a-z-]", "", w.lower()) for w in ws]
    out, i = [], 0
    while i < len(clean):
        parts = [p for p in clean[i].split("-") if p]
        if clean[i] and parts and all(p in T.NUMBER_WORDS for p in parts):
            j = i
            while j + 1 < len(clean) and clean[j + 1] and all(p in NUM for p in clean[j + 1].split("-") if p) \
                    and not (clean[j + 1] in ("and", "a") and (j + 2 >= len(clean) or not all(
                        p in T.NUMBER_WORDS for p in clean[j + 2].split("-") if p))):
                j += 1
            run = " ".join(clean[i:j + 1])
            nxt = clean[j + 1] if j + 1 < len(clean) else ""
            single_small = j == i and clean[i] in T.SMALL | {"half", "zero"}
            if not single_small:
                is_year = bool(YEAR.match(run)) and nxt not in UNITS
                big = any(w in ("million", "billion", "trillion") for w in clean[i:j + 2])
                out.append({"start": i, "text": run, "year": is_year, "big": big})
            i = j + 1
        else:
            i += 1
    return out


def spoken_figures(sentence: str) -> list[dict]:
    return [f for f in figures(sentence) if not f["year"]]


def proper_nouns(sentence: str) -> list[str]:
    ws = sentence.split()
    out = []
    for k, w in enumerate(ws):
        c = re.sub(r"^[^A-Za-z]+|[^A-Za-z']+$", "", w)
        if not c or c == "I" or not c[0].isupper():
            continue
        if k == 0 or ws[k - 1].endswith((".", "?", "!", ":", '"', "\u201c")):
            continue  # sentence-initial capital tells us nothing
        out.append(c)
    return out


def concrete_count(sentence: str) -> int:
    n = len(proper_nouns(sentence)) + len(figures(sentence))
    n += len(re.findall(r"[\"\u201c][^\"\u201d]{2,}[\"\u201d]", sentence))
    n += sum(w in CONCRETE for w in norm_words(sentence))
    n += sum(w in MONTHS for w in norm_words(sentence))
    return n


def abstract_count(sentence: str) -> int:
    return sum(w in ABSTRACT for w in norm_words(sentence))


def ngrams(text: str, n: int = 5) -> set[tuple[str, ...]]:
    ws = norm_words(re.sub(r"[\"\u201c][^\"\u201d]*[\"\u201d]", " ", text))  # quotes are the record's words
    grams = set()
    for i in range(len(ws) - n + 1):
        g = tuple(ws[i:i + n])
        if sum(w in STOP for w in g) >= n - 1:
            continue
        grams.add(g)
    return grams


def content_words(text: str) -> set[str]:
    return {w for w in norm_words(text) if w not in STOP and len(w) > 2}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0
