"""The offline ranker: each criterion scored in code (0..1, higher is better), from the package's own words, the
research facts and the hand-written saturation corpus (saturated.yaml). No model, no network, no cost.

These are proxies, not taste. They catch what a rule can catch (an unsupported number, a worn-out template, a
title that answers itself, a demonetization word) and they are measured against the gold set
(studio/evals/ideation.py) like every other ranker. A model judge decides the close calls when there is budget.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

from .schemas import CRITERIA, PackagedAngle

SATURATED = Path(__file__).with_name("saturated.yaml")
TITLE_MAX = 70          # mobile feeds and search cut titles around here
STOP = set("""a an the of to in on at for and or but is are was were be been it its it's this that these those with
by from as into than then so if not no he she they them his her their we our you your i me my who whom whose which
what when where why how all any one can could would should will just about over after before more most much many
very up down out off had has have do does did there here also only own same such too s t""".split())

# ------------------------------------------------------------------------------------------------ lexicons

SPOILER = [r"\bexplained\b", r"what you need to know", r"everything you need", r"\boverview\b", r"\bhistory of\b",
           r"\blessons?\b", r"\bsummary\b", r"\bguide\b", r"\bhow to\b", r"the full story", r"\bbecause\b",
           r"^top \d+", r"\bwhat is\b", r"\bintroduction\b", r"\bfacts? about\b", r"\ba look at\b"]
GAP = [r"^(why|how|what|who|which|when)\b", r"\?$", r"^the .{2,40}\b(that|who|which|where|nobody|no one)\b",
       r"\bnobody\b", r"\bno one\b", r"\bnever\b", r"\bever\b", r"\balmost\b", r"\bworth more\b",
       r"\bmore than it\b", r"\bfor (£|\$)1\b", r"\bloophole\b", r"\bfine print\b", r"\bhidden\b", r"\bnobody\b"]
ABSTRACT = set("""lesson lessons danger dangers impact disruption disrupted industry industries economics economy system
systems finance finances financial marketing corruption incredible insane crazy everything things world genius
mistake mistakes secret secrets truth strategy strategies hack hacks tips concept concepts overview wellbeing
information history fails fail epic huge amazing shocking story stories journey success wealth mindset power future
data trends trend landscape evolution importance role effect effects""".split())
STOCK_IMAGE = ["arrow", "chart", "graph", "logo", "shocked", "silhouette", "businessman", "glowing", "flames",
               "fire", "warning sign", "question mark", "brain", "collage", "skyline", "money flying", "dollar sign",
               "gavel", "equation", "chalkboard", "smiling", "giant cheque", "rocket", "vs", "crying",
               "pile of", "background of", "head in his hands", "timeline"]
LOSS = ["lost", "lose", "loses", "losing", "loss", "losses", "owe", "owed", "owes", "owing", "debt", "debts",
        "bankrupt", "collapse", "collapsed", "sank", "sink", "fired", "jobs", "jail", "prison", "sued", "sue",
        "court", "savings", "retirement", "homes", "trapped", "locked", "frozen", "underwater", "fees", "fee",
        "rescue", "gone", "broke", "judge", "pay back", "bet", "risk", "ruin", "fortune", "sold for", "stake",
        "cost", "costs", "paid", "pay", "won", "win", "beat", "fight", "against"]
ACTOR = [r"\b(a|an|the|two|three) (retired|young|21-year-old|single|ordinary)?\s?(couple|engineer|student|trader|"
         r"teenager|programmer|man|woman|driver|drivers|employee|employees|customer|customers|executive|executives|"
         r"retirees|guard|chief|family|banker|founder|clerk|lender|insurer|borrower|borrowers|buyer|buyers)\b",
         r"\b(he|she|they|his|her|their)\b", r"\b(drivers|employees|customers|executives|retirees|volunteers)\b"]
VAGUE_ACTOR = [r"\bsome (players|people|investors|customers)\b", r"\bpeople\b", r"\bsmart investors\b"]
MECHANISM_ONLY = [r"\bhow .{0,30}\bworks?\b", r"\beconomics of\b", r"\bexplained\b", r"\bconcept\b", r"\bexample\b",
                  r"\bwhat is\b", r"\bhow banks make money\b", r"\bamplify\b"]
OVERCLAIM = ["secret", "secretly", "cover", "covered", "cover-up", "knew", "arrested", "charges", "billionaire",
             "billionaires", "millionaire", "suicide", "suicides", "murder", "deliberately", "purpose", "every",
             "everyone", "all", "always", "guaranteed", "never", "lifetime", "personally", "begged", "depression",
             "destroyed", "hundreds", "whole", "worst", "first-class"]
NEGATION = re.compile(r"\b(no|not|never|little evidence of|found no|without|nor|neither)\b", re.I)
HARD_RISK = [r"\bsuicid", r"\bkill(ed|s|ing)?\b", r"\bmurder", r"\bshoot\b", r"\bshot\b", r"\bguns?\b", r"\bblood",
             r"\bdie\b", r"\bdied\b", r"\bdeath\b", r"\bdrugs?\b", r"\bcocaine\b", r"\brape\b", r"\bterror",
             r"\bporn", r"\bsex\b", r"f\*+", r"\bfuck", r"\bshit\b", r"\bcrosshairs?\b", r"\bscum\b", r"\bmob\b",
             r"\bviolence\b", r"\bweapon"]
MEDIUM_RISK = [r"\bguarantee", r"\bget rich\b", r"\b\d+x\b", r"to the moon", r"free money", r"\bhacks?\b",
               r"\bbuy .{0,20}\bnow\b", r"\byou should\b", r"\bswitch to\b", r"\bnever pay\b", r"\binsane\b",
               r"\bshocking\b", r"\bexposed\b", r"\bevil\b", r"\bdestroyed\b", r"\bregret\b", r"\bmake you rich\b",
               r"\bwin \$", r"\bget rich quick\b", r"\btoday\b.{0,10}\(", r"\bhandcuffs\b", r"\bin flames\b"]
SENSATIONAL_CAPS = re.compile(r"\b[A-Z]{5,}\b")

NUM_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
             "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "twenty": 20,
             "thirty": 30, "forty": 40, "fifty": 50, "hundred": 100, "thousand": 1000}
SCALE = {"k": 1e3, "thousand": 1e3, "m": 1e6, "mn": 1e6, "million": 1e6, "millions": 1e6, "b": 1e9, "bn": 1e9,
         "billion": 1e9, "billions": 1e9, "t": 1e12, "trillion": 1e12, "quintillion": 1e18}
NUM = re.compile(r"(?<![\w.])[$£€]?(\d[\d,]*(?:\.\d+)?)\s*(k|m|mn|b|bn|t|thousand|millions?|billions?|trillion|"
                 r"quintillion)?(?![a-z])", re.I)


# ------------------------------------------------------------------------------------------------ helpers

def words(s: str) -> list[str]:
    return re.findall(r"[a-z0-9][a-z0-9'’\-]*", s.lower())


def stem(w: str) -> str:
    w = w.strip("'’").replace("’", "'")
    for suf in ("'s", "ies", "ing", "ed", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)] + ("y" if suf == "ies" else "")
    return w


CLAIMISH = {stem(w) for w in OVERCLAIM + ["ruin", "ruined", "arrest", "arrested", "charged", "crime", "criminal",
                                          "illegal", "fraud", "suicide", "suicides", "death", "deaths", "bankrupt",
                                          "broke", "broken", "jail", "prison", "scam", "rigged", "fortune"]}


def content(s: str) -> set[str]:
    return {stem(w) for w in words(s) if w not in STOP and not w[0].isdigit() and len(w) > 2}


def numbers(s: str) -> list[float]:
    """Every number in the text at its scale: '$4.6B' -> 4.6e9, '£48 million' -> 4.8e7, '25¢' -> 25, '1637' -> 1637."""
    out = []
    for m in NUM.finditer(s.replace("’", "'")):
        raw = m.group(1).replace(",", "")
        try:
            v = float(raw)
        except ValueError:
            continue
        sc = (m.group(2) or "").lower()
        out.append(v * SCALE.get(sc, 1.0))
    return out


def fact_numbers(facts: list[str]) -> list[float]:
    out = []
    for f in facts:
        out += numbers(f)
        for w in words(f):
            if w in NUM_WORDS:
                out.append(float(NUM_WORDS[w]))
    return out


def supported(v: float, pool: list[float]) -> bool:
    if v in (0, 1):   # '25 to 1', '1 in 9.2 quintillion', 'for £1': a unit, rarely the lie
        return True
    for p in pool:
        if p == v or (p and abs(p - v) / max(abs(p), abs(v)) <= 0.03):
            return True
        # '1.25M MILES' read as 1.25 with the scale elsewhere in the fact, or a fact '48 million' read as 48
        for s in (1e3, 1e6, 1e9):
            if abs(p * s - v) / max(abs(v), 1) <= 0.03 or abs(v * s - p) / max(abs(p), 1) <= 0.03:
                return True
    return False


def _any(pats, s: str) -> int:
    return sum(1 for p in pats if re.search(p, s, re.I))


def _sig(x: float) -> float:
    return 1 / (1 + math.exp(-x))


# ------------------------------------------------------------------------------------------------ saturation

@dataclass
class Saturation:
    templates: list[str]
    defaults: list[dict]
    channel_past: list[str]


@lru_cache(maxsize=4)
def load_saturation(path: str = str(SATURATED)) -> Saturation:
    d = yaml.safe_load(Path(path).read_text())
    return Saturation(d.get("templates", []), d.get("defaults", []), d.get("channel_past", []))


@dataclass
class Context:
    topic: str = ""
    facts: list[str] = field(default_factory=list)
    coverage: list[str] = field(default_factory=list)  # titles/framings a saturation search found
    past_titles: list[str] = field(default_factory=list)
    saturation: Saturation | None = None

    def sat(self) -> Saturation:
        return self.saturation or load_saturation()

    def told(self, c: PackagedAngle) -> list[str]:
        """The framings already told about this topic: corpus defaults whose keys match, plus searched coverage."""
        hay = " ".join((self.topic, c.title, c.promise)).lower()
        out = list(self.coverage)
        for d in self.sat().defaults:
            if any(re.search(r"\b" + re.escape(str(k).lower()) + r"\b", hay) for k in d.get("keys", [])):
                out += d.get("told", [])
        return out


# ------------------------------------------------------------------------------------------------ the criteria

@dataclass
class Signals:
    scores: dict[str, float]
    flags: list[str]
    gates: list[str]          # hard failures (payoff, demonetization): lose to any package without one


def curiosity(c: PackagedAngle) -> tuple[float, list[str]]:
    t, tx = c.title.strip(), c.thumbnail.text.strip()
    flags = []
    x = 0.4 * _any(GAP, t) - 0.9 * _any(SPOILER, t) - 0.5 * _any(SPOILER, tx)
    nw = len(t.split())
    if nw > 10:
        x -= 0.15 * (nw - 10)
        flags.append(f"title of {nw} words reads as a headline")
    if re.search(r"\bto (get|earn|make|win)\b|\bby (buying|using)\b|=", t + " " + tx, re.I):
        x -= 0.6
        flags.append("title or thumbnail states the trick")
    tt, xt = content(t), content(tx)
    if xt and len(xt & tt) / len(xt) >= 0.67:
        x -= 0.7
        flags.append("thumbnail text repeats the title")
    if numbers(tx) and not numbers(t):
        x += 0.25   # the thumbnail adds the number the title withholds
    return _sig(x), flags


def concreteness(c: PackagedAngle) -> tuple[float, list[str]]:
    flags = []
    tt = c.title + " " + c.thumbnail.text
    nums = len(numbers(tt))
    ab = sum(1 for w in words(tt) if w in ABSTRACT) + 0.5 * sum(1 for w in words(c.promise) if w in ABSTRACT)
    img = c.thumbnail.image.lower()
    stock = sum(1 for k in STOCK_IMAGE if k in img)
    img_content = len(content(img))
    proper = len(re.findall(r"(?<![.!?]\s)(?<!^)\b[A-Z][a-z]{2,}", c.promise))
    x = 0.6 * min(nums, 2) + 0.15 * min(proper, 4) - 0.6 * ab - 0.7 * stock + 0.08 * min(img_content, 8) - 0.6
    if stock:
        flags.append("stock image (" + ", ".join(k for k in STOCK_IMAGE if k in img) + ")")
    if len(c.title) > TITLE_MAX:
        x -= 0.04 * (len(c.title) - TITLE_MAX)
        flags.append(f"title is {len(c.title)} characters (cut off on phones after ~{TITLE_MAX})")
    return _sig(x), flags


def stakes(c: PackagedAngle) -> tuple[float, list[str]]:
    s = " ".join((c.title, c.promise, c.thumbnail.text)).lower()
    loss = sum(1 for k in LOSS if re.search(r"\b" + re.escape(k) + r"\b", s))
    actor = _any(ACTOR, s) + (1 if re.search(r"(?<!^)\b[A-Z][a-z]+ [A-Z][a-z]+", c.promise) else 0)
    vague = _any(VAGUE_ACTOR, s)
    mech = _any(MECHANISM_ONLY, s)
    money = 1 if re.search(r"[$£€]\s?\d|\b\d[\d,.]*\s*(million|billion|dollars|pounds)\b", s) else 0
    x = 0.45 * min(loss, 4) + 0.5 * min(actor, 3) + 0.3 * money - 0.5 * vague - 0.8 * mech - 1.2
    return _sig(x), ([] if actor else ["no one in the package stands to lose anything by name or role"])


def novelty(c: PackagedAngle, ctx: Context) -> tuple[float, list[str]]:
    flags = []
    sat = ctx.sat()
    t = c.title.lower()
    tmpl = [p for p in sat.templates if re.search(p, t, re.I)]
    if tmpl:
        flags.append("worn-out title template: " + ", ".join(tmpl[:3]))
    mine = content(c.title + " " + c.thumbnail.text)
    told = ctx.told(c)
    overlap = 0.0
    closest = ""
    for f in told:
        o = content(f)
        if not o or not mine:
            continue
        j = len(mine & o) / len(mine | o)
        if j > overlap:
            overlap, closest = j, f
    if overlap >= 0.3:
        flags.append(f"close to a told framing: '{closest}'")
    past = 0.0
    for p in list(sat.channel_past) + list(ctx.past_titles):
        o = content(p)
        if o and mine:
            past = max(past, len(mine & o) / len(mine | o))
    if past >= 0.5:
        flags.append("sounds like one of the channel's past titles")
    # a side door: specific words no told framing uses (and that the research has)
    told_words = set().union(*[content(f) for f in told]) if told else set()
    fresh = len(content(c.promise) - told_words - content(ctx.topic))
    x = 1.0 - 1.4 * len(tmpl) - 3.0 * overlap - 2.0 * past + 0.1 * min(fresh, 8) - 0.4
    return _sig(x), flags


def payoff(c: PackagedAngle, ctx: Context) -> tuple[float, list[str], list[str]]:
    """(score, flags, gates). With no research every package scores 0.5 and nothing is gated."""
    if not ctx.facts:
        return 0.5, ["no research to check the promise against"], []
    flags, gates = [], []
    pool = fact_numbers(ctx.facts)
    shown = c.title + " " + c.thumbnail.text
    bad_shown = [v for v in numbers(shown) if not supported(v, pool)]
    bad_promise = [v for v in numbers(c.promise) if not supported(v, pool)]
    if bad_shown:
        gates.append("payoff: the title/thumbnail shows a number the research does not have ("
                     + ", ".join(f"{v:g}" for v in bad_shown) + ")")
    if bad_promise:
        flags.append("promise has numbers the research does not have (" + ", ".join(f"{v:g}" for v in bad_promise) + ")")
    fact_words, negated = set(), set()
    for f in ctx.facts:
        fw = content(f)
        fact_words |= fw
        m = NEGATION.search(f)
        if m:
            negated |= content(f[m.end():])
    mine = content(c.title + " " + c.promise + " " + c.thumbnail.text)
    cover = len(mine & fact_words) / max(1, len(mine))
    over = sorted({w for w in words(c.title + " " + c.promise + " " + c.thumbnail.text)
                   if w in OVERCLAIM and stem(w) not in fact_words})
    # a fact that denies something ('little evidence of ruin', 'no laws were broken') contradicts a package that
    # claims that thing; only claim-like words count (a negated event such as 'could not sell' is a fact, not a denial)
    agrees = re.search(r"\b(nobody|no one|almost no|myth|never|wasn'?t|didn'?t|not|little)\b",
                       c.title + " " + c.promise + " " + c.thumbnail.text, re.I)
    contra = [] if agrees else sorted(mine & negated & CLAIMISH)
    if over:
        flags.append("claims the research does not make: " + ", ".join(over))
    if contra:
        gates.append("payoff: the research contradicts it (" + ", ".join(contra) + ")")
    if len(over) >= 2:
        gates.append("payoff: overclaims (" + ", ".join(over) + ")")
    x = 3.0 * cover - 0.7 * len(over) - 0.6 * len(bad_promise) - 2.5 * len(bad_shown) - 2.0 * len(contra) - 1.0
    return _sig(x), flags, gates


def demonetization(c: PackagedAngle) -> tuple[float, list[str], list[str]]:
    s = " ".join((c.title, c.thumbnail.text, c.promise, c.thumbnail.image, c.click_reason))
    hard = [p for p in HARD_RISK if re.search(p, s, re.I)]
    med = [p for p in MEDIUM_RISK if re.search(p, s, re.I)]
    caps = len([w for w in SENSATIONAL_CAPS.findall(c.title)])
    bang = len(re.findall(r"!|\?!", c.title))
    risk = 1.0 * len(hard) + 0.35 * len(med) + 0.3 * caps + 0.3 * min(bang, 3)
    flags, gates = [], []
    if hard:
        gates.append("demonetization: " + ", ".join(re.sub(r"\\b|[()?|*+]", "", p) for p in hard[:4]))
    if med:
        flags.append("ad-unfriendly wording: " + ", ".join(re.sub(r"\\b|[()?|*+.{}0-9,]", "", p) for p in med[:4]))
    if caps:
        flags.append(f"{caps} all-caps word(s) in the title")
    if risk >= 1.0 and not gates:
        gates.append("demonetization: sensational or get-rich wording")
    return max(0.0, 1.0 - risk / 2.0), flags, gates


def score(c: PackagedAngle, ctx: Context) -> Signals:
    cu, f1 = curiosity(c)
    co, f2 = concreteness(c)
    st, f3 = stakes(c)
    no, f4 = novelty(c, ctx)
    pa, f5, g5 = payoff(c, ctx)
    de, f6, g6 = demonetization(c)
    sc = {"curiosity": cu, "concreteness": co, "stakes": st, "novelty": no, "payoff": pa, "demonetization": de}
    assert set(sc) == set(CRITERIA)
    return Signals({k: round(v, 4) for k, v in sc.items()}, f1 + f2 + f3 + f4 + f5 + f6, g5 + g6)


# weights of the overall score; the gates decide first
WEIGHTS = {"curiosity": 1.0, "concreteness": 1.0, "stakes": 1.0, "novelty": 1.0, "payoff": 1.0, "demonetization": 1.0}


def total(s: Signals) -> float:
    return sum(WEIGHTS[k] * v for k, v in s.scores.items()) / sum(WEIGHTS.values()) - 1.0 * len(s.gates)
