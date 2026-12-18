"""Episode 01 v8, "The Day United Pawned Its Frequent Flyers": the flagship cut on the Stage.

    PYTHONPATH=. python examples/ep01_airline_bank/make_v8.py <work> [--stills a,b,c] [--score] [--render]

<work> holds:
  vo.wav, words.json      the narration of script_lab_v3/final.txt (the house TTS voice; pauses already in the read)
  sec/*                   saved copies of the SEC filings and the investor-presentation slide images
  real/manifest.json      licensed real photos and footage, one entry per file (licence, author, source page)
  plates/*.jpg            house illustration plates (styles/lamplight-vector.json) + plates/cost_log.jsonl
  evid/                   cache of filing captures (made here on first run)

Every shot is anchored to a spoken phrase. Its picture is one of:
  - a Stage scene (hero number, doc quote with a real page crop, portrait, photo print, chart, title);
  - the Money Pipe (one diagram, chained across scenes);
  - a real photo or film full-bleed (graded);
  - an illustration plate.
No picture appears twice; the one quote that returns (the line, at the end) comes back retypeset, without its
page. v7 stays reproducible with make.py.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

S = Path(sys.argv[1]).resolve()
HERE = Path(__file__).parent
LAB = HERE / "script_lab_v3"
PUB = S / "public"
FPS = 30
TAIL = 7.0  # after the last word: the end card holds while the score decays

# ---------------------------------------------------------------- narration and phrase anchors

WORDS = [tuple(w) for w in json.loads((S / "words.json").read_text())]
VO = S / "vo.wav"
END_WORDS = WORDS[-1][2]
DUR = round(END_WORDS + TAIL, 2)
norm = lambda w: re.sub(r"[^a-z0-9]", "", w.lower())


def find(words, phrase: str, after: float = -1.0) -> int:
    """Index of the word where `phrase` starts, at or after time `after` (token-joined match)."""
    want = "".join(norm(w) for w in phrase.split())
    flat, owner = "", []
    for i, (w, a, _) in enumerate(words):
        for ch in norm(w):
            flat += ch
            owner.append(i)
    start = 0
    while True:
        k = flat.find(want, start)
        if k < 0:
            raise LookupError(f"phrase not in narration: {phrase!r} after {after}")
        i = owner[k]
        if (k == 0 or owner[k - 1] != i) and words[i][1] >= after - 0.05:
            return i
        start = k + 1


_cursor = [0.0]


def at(phrase: str, lead: float = 0.08) -> float:
    """Cut time for a phrase: just before its first word. Phrases resolve in story order."""
    i = find(WORDS, phrase, _cursor[0])
    _cursor[0] = WORDS[i][1]
    return max(0.0, round(WORDS[i][1] - lead, 3))


def word_t(phrase: str, after: float) -> float:
    return WORDS[find(WORDS, phrase, after)][1]


# ---------------------------------------------------------------- the shot list

@dataclass
class Shot:
    id: str
    start: float
    kind: str                      # stage | pipe | doc | photo | real | footage | plate | chart
    component: str | None = None
    props: dict = field(default_factory=dict)
    src: str | None = None         # the asset (manifest id, plate name, capture key): never used twice
    sync: list = field(default_factory=list)  # [(event, target, phrase)]
    transition: str = "hard_cut"
    tframes: int | None = None
    carry: tuple | None = None     # (source slot, target slot)
    credit: str | None = None
    punch: bool = False
    offset: float = 0.0            # footage: seconds into the clip
    crop: str | None = None        # footage: ffmpeg crop before the cover fit
    focus: tuple = (0.5, 0.5)
    preset: str = "photo"
    page: str | None = None        # doc: the page crop shown beside the quote (thumbs())
    end: float = 0.0


SHOTS: list[Shot] = []
MANIFEST = {m["id"]: m for m in json.loads((S / "real" / "manifest.json").read_text())}

SEC_8K = "United Airlines · Form 8-K · June 15, 2020"
SEC_DECK = "MileagePlus investor presentation · June 2020"
SEC_Q2 = "United Q2 2020 earnings release · July 21, 2020"
SEC_10K = "United Airlines · Form 10-K for 2025"
SEC_DAL = "Delta Air Lines · Form 8-K · Sept 14, 2020"


def pc(mid: str) -> str:
    """On-screen credit for a real picture: author and licence."""
    m = MANIFEST[mid]
    who = re.sub(r"\s*\(.*?\)\s*", " ", m["author"].split("|")[0]).strip()
    lic = m["licence"]
    if lic.startswith("No known restrictions"):
        return "Library of Congress" if "Library of Congress" in who else f"{who} / Library of Congress"
    return f"{who} / {lic}" if lic.lower() != "public domain" else f"{who} / public domain"


def add(s: Shot) -> Shot:
    SHOTS.append(s)
    return s


def hero(id, phrase, land=None, lead=0.08, **props):
    return add(Shot(id, at(phrase, lead), "stage", "hero_number", props, sync=[("land", None, land)] if land else []))


def doc(id, phrase, cap, text, highlight, source, hl=None, hold=None, **kw):
    """A filing retypeset on the stage; `cap` names the page crop shown beside it as a paper prop (None: no page).
    hold: the page of the scene before, held for a second sweep of the highlighter (one shot, not a reuse)."""
    props = {"text": text, "highlight": highlight, "source": source, **kw}
    return add(Shot(id, at(phrase), "doc", "doc_quote", props, src=None if hold or not cap else f"cap:{cap}",
                    page=hold or cap, sync=[("highlight", None, hl)] if hl else []))


PIPE_LAST: dict = {}


def pipe(id, phrase, state, land=None, chain=True, **props):
    """A Money Pipe scene. Chained (default): it opens as the last pipe scene closed."""
    p = {"state": state, **props}
    if chain and PIPE_LAST:
        p.setdefault("from_state", PIPE_LAST["state"])
        if PIPE_LAST.get("focus") and "from_focus" not in p and p.get("focus") != PIPE_LAST.get("focus"):
            p["from_focus"] = PIPE_LAST["focus"]
    PIPE_LAST.clear()
    PIPE_LAST.update({"state": state, "focus": p.get("focus")})
    return add(Shot(id, at(phrase), "pipe", "money_pipe", p, sync=[("land", None, land)] if land else []))


def photo(id, phrase, mid, component="photo_prop", lead=0.08, **props):
    return add(Shot(id, at(phrase, lead), "photo", component, {"src": mid, **props}, src=mid, credit=pc(mid)))


def full(id, phrase, mid, lead=0.08, **kw):
    return add(Shot(id, at(phrase, lead), "real", None, {}, src=mid, credit=pc(mid), **kw))


def footage(id, phrase, mid, offset, **kw):
    return add(Shot(id, at(phrase), "footage", None, {}, src=mid, credit=pc(mid), offset=offset, **kw))


def plate(id, phrase, name, lights=(), lead=0.08, **props):
    return add(Shot(id, at(phrase, lead), "plate", "illustration_plate", {"lights": list(lights), **props}, src=f"plate:{name}",
                    credit="Illustration: Line Item"))


def chart(id, phrase, component, props, sync=()):
    return add(Shot(id, at(phrase), "chart", component, props, sync=list(sync)))


L = lambda x, y, r=4.0, kind="lamp": {"kind": kind, "x": x, "y": y, "r": r}

# ---- 1. Day 23
full("s01", "On the twentieth of May", "b01_ual_planes_ord_2020", focus=(0.5, 0.55))
photo("s02", "Scott Kirby became", "exec_kirby", component="portrait_frame", name="Scott Kirby", role="Chief executive, United Airlines",
      pills=[{"text": "CEO from May 20, 2020", "tone": "accent"}], position="left", focus_y=30)
photo("s03", "Most of his planes were parked", "b11_scla_parked", style="print", pill="March 2020", side="right",
      title="Victorville, California", subtitle="airliners parked for the pandemic")
hero("s04", "The airline was burning", land="forty million", value=40, prefix="$", suffix="M", pill="Cash burn · Q2 2020",
     sub="averaged, every day", source="United Q2 2020 earnings release")
hero("s05", "That's roughly", land="twenty-eight thousand", value=28000, prefix="$", decimals=0, pill="$40M ÷ 1,440",
     sub="every minute")
plate("s06", "including the minutes he spent asleep", "asleep", lead=0.25)
hero("s07", "Twenty-three days into the job", land="Twenty-three", text="Day 23", pill="June 12, 2020", tone="ink",
     sub="the commitment letter")
doc("s08", "Goldman Sachs, Morgan Stanley and Barclays", "commit",
    "…the Committed Lenders have committed to provide MPH and MIPA with, and the Lead Arrangers have agreed to arrange, "
    "a term loan facility of up to $5.0 billion…", "a term loan facility of up to $5.0 billion", SEC_8K, hl="five billion dollars",
    doc_label="Item 8.01", ghost="Goldman Sachs")
photo("s09", "secured by something that had never carried", "b07_kiosks_pvg", style="print", pill="not a plane, not a seat",
      side="left", title="MileagePlus", subtitle="the frequent flyer program")
doc("s10", "Its brand, the bank accounts", "members",
    "Data: Customer data generated or produced as part of the MileagePlus program (e.g. member name and contact "
    "information, MileagePlus numbers, … and accrual and redemption history)",
    "member name and contact information, MileagePlus numbers", SEC_DECK + " · slide 34", hl="names, member numbers",
    doc_label="What was pledged")
photo("s11", "If you had a United account that summer", "b07_checkin_lax_t7", style="print", side="right",
      pill="collateral", pill_tone="accent", title="Members", subtitle="United check-in, Los Angeles")

# ---- the question
full("s12", "So why would Goldman Sachs lend billions", "b15_goldman_200west", focus=(0.75, 0.4))
hero("s13", "and what did Kirby have to promise", text="What did he promise?", tone="ink", ghost="Goldman Sachs", lead=0.1)

# ---- 2. The price tag
doc("s14", "United's first answer was a price tag", "valuation",
    "Multiplying MPH 2019 EBITDA by a factor of 12 equates to a MileagePlus valuation of approximately $21.9 billion.",
    "approximately $21.9 billion", SEC_8K, hl="About twenty-two billion", doc_label="Item 8.01")
chart("s15", "On the day the banks signed", "comparison", {
    "kicker": "June 12, 2020", "title": "One program vs. all of United",
    "left": {"label": "MileagePlus, by United's math", "value": 21.9, "prefix": "$", "suffix": "B", "decimals": 1,
             "caption": "12 × 2019 EBITDA", "tone": "accent"},
    "right": {"label": "All United shares, June 12", "value": 11.5, "prefix": "$", "suffix": "B", "decimals": 1,
              "caption": "$39.66 × 290.4M shares"},
    "count": "pop", "source": "United 8-K and 424B5, June 2020"},
    sync=[("land", "right", "eleven and a half")])
hero("s16", "By United's own arithmetic", land="nearly twice", value=1.9, suffix="×", decimals=1, pill="$21.9B ÷ $11.5B",
     sub="by United's own arithmetic")
hero("s17", "Kirby needed that number to be big", text="The clock", tone="ink", pill="$40M a day", lead=0.1)
photo("s18", "down to selling twenty-two Boeing jets", "b03_ual_787_ewr_approach", style="print", side="right",
      pill="22 jets · sold, leased back", title="Boeing 787", subtitle="the type United sold and leased back")
hero("s19", "Every dollar was really a unit of time", land="four months", text="4 months", pill="$5B ÷ $40M a day",
     sub="about 125 days of cash")

# ---- the paradox
photo("s20", "And the program he was pledging", "b13_empty_flight_pek_lax", style="print", side="left",
      pill="April–May 2020", title="An empty cabin", subtitle="spring 2020")
hero("s21", "In April and May, miles earned", land="ninety-seven", value=-97, suffix="%", decimals=0, tone="ink",
     pill="Miles earned flying · Apr–May", sub="United's own flying", source="MileagePlus investor presentation, slide 27")
SHOTS[-1].start = at("fell about ninety-seven") - 0.9
hero("s22", "Over the same two months", land="eighty percent", value=80, prefix="+", suffix="%", decimals=0,
     pill="Program net cash flow", sub="same two months", source="MileagePlus investor presentation, slide 27")
SHOTS[-1].transition = "whip"

# ---- 3. The machine
pipe("s23", "To see how, follow one swipe", "S1", accent="card", note="how one swipe pays")
TWO = ("Partner buys 15K miles at $0.02 per mile … MPH buys seat from United for $0.01 per mile or $150 "
       "for a 50% profit")
doc("s24", "In United's own illustration", "twocents", TWO, "$0.02 per mile", SEC_DECK + " · slide 11", hl="two cents a mile",
    doc_label="Illustrative example")
doc("s24b", "The slide calls the difference", None, TWO, "a 50% profit", SEC_DECK + " · slide 11",
    hl="a fifty percent profit", doc_label="Illustrative example", hold="twocents")
pipe("s25", "And United expected about one mile in seven", "S1", accent="reservoir", breakage=True)
pipe("s26", "In the pandemic, that machine slowed down", "S2", land="slowed down faster", accent="partner", hide=["outlet"],
     focus="inlets")
hero("s26b", "though the cash coming in", land="about half", value=-50, suffix="%", decimals=0, tone="ink",
     pill="Cash in from partners", sub="about half, spring 2020", source="MileagePlus investor presentation (~$870M to ~$455M)")
photo("s27", "Almost nobody was cashing miles in", "b11_lone_checkin_aa", style="print", side="right",
      pill="March 2020", title="Nobody at the desk", subtitle="an airline check-in, March 2020")
pipe("s28", "And when award trips got cancelled", "S2", land="flowing the other way", accent="outlet", reveal=["outlet"])
chart("s29", "In the two thousand eight recession", "bar_chart", {
    "kicker": "The 2008–09 recession", "title": "How far revenue fell",
    "bars": [{"label": "United", "value": -19}, {"label": "MileagePlus", "value": -2, "highlight": True}],
    "value_suffix": "%", "decimals": 0, "orientation": "vertical", "max": 20, "count": "pop",
    "source": "MileagePlus investor presentation, June 2020"},
    sync=[("reveal", 0, "nineteen percent"), ("reveal", 1, "fell two")])
full("s30", "United had built itself a currency", "b10_printing_currency_1929", preset="archive", focus=(0.5, 0.5))
plate("s31", "A central bank, with a drinks cart", "drinks_bank", lead=0.2)

# ---- 4. The vault
plate("s32", "Now sit in Goldman's chair", "lender_chair")
hero("s33", "What scares you is the borrower", text="The borrower", tone="ink", pill="Goldman's worry",
     sub="it can do almost anything to it")
pipe("s33b", "It can make miles worth less", "S2", exits=True, reveal=["exits"], accent="none", focus="exits",
     light=["exit:0", "exit:1", "exit:2", "exit:3"])
SHOTS[-1].sync += [("reveal", 0, "worth less overnight"), ("reveal", 1, "move the money"), ("reveal", 2, "shut the program down"),
                   ("reveal", 3, "goes bankrupt")]
pipe("s34", "So the deal was built like a vault", "S3", land="went into", exits=True, accent="box")
doc("s35", "the name, the member data, even the word Premier", None,
    "Trademarks: trademarks, service marks, trade names, logos (e.g. \"MileagePlus\", \"Premier\")",
    "\"Premier\"", SEC_DECK + " · slide 34", hl="Premier", doc_label="Licensed IP")
photo("s36", "That company was built so a United bankruptcy", "b16_georgetown_harbour", style="print", side="left",
      pill="Cayman Islands", title="George Town", subtitle="Grand Cayman")
pipe("s37", "The program then had to rent all of it back", "S4", land="every day", exits=True, accent="valve", hide=["ownership"])
doc("s38", "They took their cut first", "swept",
    "…swept daily into a segregated collection account…", "swept daily", SEC_DECK + " · slide 31",
    hl="They took their cut first", doc_label="The rent")
plate("s39", "And who owned the company in the Caymans", "cayman_door")
pipe("s40", "United did", "S4", land="United did", exits=True, accent="ownership", reveal=["ownership"], focus="all")
SHOTS[-1].transition = "whip"
doc("s42", "Last, the tripwire", "exit",
    "Events of default: … Exit, termination or cancellation of the MileagePlus program",
    "Exit, termination or cancellation of the MileagePlus program", SEC_DECK + " · slide 33", hl="counted as a default",
    doc_label="Events of default")
pipe("s43", "Any new loyalty program", "S5", land="pledged to the same lenders", exits=True, accent="door")
plate("s44", "United had pawned its frequent flyers", "pawnshop")

# ---- 5. The line
pipe("s45", "Almost everything", "S6", land="Almost everything", exits=True, accent="dial", hide=["cards"], focus="dial",
     from_focus="all")
hero("s46", "It was a selling point", text="A selling point", tone="ink", pill="the pitch to the lenders")
doc("s47", "This is the line", "discretion",
    "MPH has full discretion to use various levers to change both the awards offered to program members and the "
    "value of these awards", "full discretion", SEC_DECK + " · slide 23", hl="full discretion", doc_label="The line")
doc("s48", "The value of these awards is what your miles can buy", None,
    "MPH has full discretion to use various levers to change both the awards offered to program members and the "
    "value of these awards", "the value of these awards", SEC_DECK + " · slide 23", hl="The value of these awards",
    doc_label="The line", hold="discretion")
pipe("s49", "In fairness, that lever moves both ways", "S6", exits=True, accent="dial", hide=["cards"], focus="dial")
doc("s50", "But on the page of reasons to lend", "nimbly",
    "Attractive business model with strong and stable margins with the ability to nimbly control redemption costs",
    "nimbly control redemption costs", SEC_DECK + " · slide 23", hl="nimbly control", doc_label="Key highlights")
photo("s51", "Redemption costs are your free flights", "b05_poster_hawaii_1949", style="print", aspect="portrait", side="right",
      pill="a redemption cost", title="Free flights", subtitle="United Air Lines poster, 1949")
hero("s52", "Nimbly is doing a lot", land="Nimbly", text="\u201cNimbly\u201d", pill="redemption costs")
pipe("s53", "So members show up in this deal twice", "S6", land="twice", exits=True, accent="card", reveal=["cards"], focus="all")
hero("s54", "No filing I've read says", text="On the list", tone="ink", pill="no filing says why")

# ---- 6. Yes
plate("s55", "The banks said yes", "signing")
hero("s56", "The five billion dollar commitment grew", land="six point eight", value=6.8, prefix="$",
     suffix="B", decimals=1, pill="Up from $5B · closed July 2", sub="part loan, part bonds at 6.5%", source="United 8-K, June 26, 2020")
hero("s57", "At forty million a day, that's", land="six months", text="170 days", pill="$6.8B ÷ $40M a day",
     sub="nearly six months of runway")
doc("s58", "Later that month, United reported", "quarter",
    "…the most difficult financial quarter in its 94-year history…", "the most difficult financial quarter in its 94-year history",
    SEC_Q2, hl="the most difficult financial quarter", doc_label="Q2 2020")
KIRBY = ("\"…completing the largest debt financing deal in aviation history…\" — Scott Kirby. … "
         "As of July 2, raised $6.8 billion in financings secured against MileagePlus Holdings")
doc("s59", "Kirby's statement still found room for a boast", "kirby", KIRBY,
    "completing the largest debt financing deal in aviation history", SEC_Q2, hl="completing the largest", doc_label="Same release")
doc("s60", "The first one his report lists is the miles", None, KIRBY,
    "$6.8 billion in financings secured against MileagePlus Holdings", SEC_Q2, hl="is the miles", doc_label="Same release",
    hold="kirby_b")  # the same release, held: the quote and the MileagePlus line share the frame

# ---- 7. Copies
doc("s61", "United pitched it as the first deal of its kind", "first",
    "First facility to unlock value of an airline loyalty program", "First facility", SEC_DECK + " · slide 13",
    hl="first deal of its kind", doc_label="The pitch")
pipe("s62", "Its rivals took the hint", "S7", exits=True, accent="none", copies=["United", "Delta", "American"])
doc("s63", "In the first half of the year, Delta's members", "amex",
    "…cash received from sales to American Express declined by less than 5% year over year to $1.9 billion…",
    "declined by less than 5%", SEC_DAL, hl="less than five percent", doc_label="Delta")
chart("s64", "Far fewer people were flying", "bar_chart", {
    "kicker": "Delta, first half of 2020", "title": "Flying fell. The cards didn't.",
    "bars": [{"label": "Miles redeemed", "value": -78}, {"label": "Cash from Amex", "value": -5, "highlight": True}],
    "value_suffix": "%", "decimals": 0, "orientation": "vertical", "max": 80, "count": "pop",
    "source": "Delta 8-K, Sept 14, 2020 (Amex: declined by less than 5%)"}, sync=[("reveal", 1, "the cards hardly")])
photo("s65", "The next March, American borrowed", "b06_aa_727_1981_mem", style="print", side="right",
      pill="March 2021 · $10B", title="American Airlines", subtitle="against AAdvantage")
pipe("s66", "Three airlines, three companies", "S7", land="twenty-six billion", exits=True, accent="counter",
     copies=["United", "Delta", "American"], copy_notes=["$6.8B", "$9.0B", "$10.0B"], counter=26)

# ---- 8. The other creditor
chart("s67", "United paid it all back early", "timeline", {
    "kicker": "The MileagePlus debt", "title": "Repaid almost two years early",
    "events": [{"date": "Jul 2020", "label": "$6.8B closes"}, {"date": "Jul 2024", "label": "term loan prepaid"},
               {"date": "Jul 7, 2025", "label": "last bonds redeemed"}, {"date": "Jun 2027", "label": "originally due"}],
    "highlight_index": 2})
doc("s68", "Its annual report closes the file", "repaid",
    "…all indebtedness secured by the MileagePlus assets have been fully repaid.", "have been fully repaid", SEC_10K,
    hl="fully repaid", doc_label="10-K for 2025")
pipe("s69", "What became of the company in the Caymans", "S8", land="won't guess", exits=True, accent="box", hide=["ledger_gone"],
     focus="box")
pipe("s70", "The lenders were paid first", "S8", land="went home", exits=True, accent="ledger", reveal=["ledger_gone"], focus="all")
plate("s71", "But that summer", "went_home")
plate("s72", "If you have miles, it's you", "phone_you")
footage("s73", "when you flew or when you swiped", "v_ual_737_takeoff_pdx", 34.0)
hero("s74", "On the balance sheet", text="A debt", tone="ink", pill="unspent miles")
hero("s75", "At the end of twenty twenty-five", land="seven point eight", value=7.8, prefix="$", suffix="B", decimals=1,
     pill="Owed to members · end 2025", sub="miles not yet spent", source="United 10-K for 2025 ($7,777M)")
chart("s76", "That's more than the lenders ever lent", "comparison", {
    "kicker": "MileagePlus", "title": "Who United owes more",
    "left": {"label": "Owed to members, end 2025", "value": 7.8, "prefix": "$", "suffix": "B", "decimals": 1, "tone": "accent"},
    "right": {"label": "Lent against the program, 2020", "value": 6.8, "prefix": "$", "suffix": "B", "decimals": 1},
    "count": "pop", "source": "United 10-K for 2025; 8-K, June 26, 2020"})
pipe("s77", "So here's what your miles actually are", "S9", land="An IOU", exits=True, accent="gauge")
pipe("s78", "The lenders got a company", "S9", exits=True, accent="none", light=["box", "valve", "exit:2"])
SHOTS[-1].sync += [("reveal", 0, "company in the Caymans"), ("reveal", 1, "a daily sweep"), ("reveal", 2, "a tripwire")]
doc("s79", "The members got a line in a pitch deck", None,
    "MPH has full discretion to use various levers to change both the awards offered to program members and the "
    "value of these awards", "full discretion", SEC_DECK + " · slide 23", hl="full discretion", doc_label="The line")
hero("s80", "On day twenty-three", land="twenty-three", text="Day 23", tone="ink", pill="June 12, 2020")
footage("s81", "It sells promises", "v_midway_1956", 35.4, crop="1707:1280:(iw-1707)/2:0", preset="archive")
pipe("s82", "The lenders have been paid back", "S9", exits=True, accent="card", focus="dial", from_focus="all")
add(Shot("end", round(END_WORDS + 1.0, 2), "stage", "title_card", {
    "kicker": "Line Item", "title": "The Day United Pawned Its Frequent Flyers",
    "subtitle": "Sources and photo credits in the description"}, transition="crossfade"))

SHOTS[0].start = 0.0
SHOTS.sort(key=lambda s: s.start)
for a_, b_ in zip(SHOTS, SHOTS[1:]):
    a_.end = b_.start
SHOTS[-1].end = DUR
_short = [(s.id, round(s.end - s.start, 2)) for s in SHOTS if s.end - s.start < 1.0]
assert not _short, f"shots under a second: {_short}"
if "--check" in sys.argv:
    from studio.schemas.graphics import validate_props as _vp
    for _s in SHOTS:
        if _s.component and _s.kind not in ("photo", "plate"):
            _vp(_s.component, _s.props)
_srcs = [s.src for s in SHOTS if s.src]
assert len(_srcs) == len(set(_srcs)), f"a picture is used twice: {[x for x in _srcs if _srcs.count(x) > 1]}"

CHAPTERS = [(0.0, "Day 23"), ("United's first answer", "The price tag"), ("To see how, follow", "The machine"),
            ("Now sit in Goldman's chair", "The vault"), ("Almost everything", "The line"), ("The banks said yes", "Yes"),
            ("United pitched it as the first", "Copies"), ("United paid it all back early", "The other creditor")]


def chapters() -> list[tuple[float, str]]:
    return [(c if isinstance(c, float) else max(0.0, word_t(c, 0) - 0.1), label) for c, label in CHAPTERS]


# ---------------------------------------------------------------- captures: filings -> page crops (paper props)

JOBS = {  # key: (kind, file, phrases) -- the phrase is searched on the page; a misquote stops here
    "commit": ("html", "tm2022354d3_8k.htm", ["a term loan facility of up to $5.0 billion"]),
    "members": ("img", "slide034.jpg", ["member name and contact information,MileagePlus numbers"]),
    "valuation": ("html", "tm2022354d3_8k.htm", ["Multiplying MPH 2019 EBITDA by a factor of 12 equates to a MileagePlus "
                                                 "valuation of approximately $21.9 billion."]),
    "twocents": ("img", "slide011.jpg", ["or$150fora50%profit"]),
    "swept": ("img", "slide031.jpg", ["swept daily into a segregated collection account"]),
    "exit": ("img", "slide033.jpg", ["Exit, termination or cancellation of the MileagePlus program"]),
    "discretion": ("img", "slide023.jpg", ["MPHhasfull discretiontousevariousleverstochangeboththe"]),
    "nimbly": ("img", "slide023.jpg", ["the ability to nimbly control redemption costs"]),
    "quarter": ("html", "q2_2020.htm", ["the most difficult financial quarter in its 94-year history"]),
    "kirby_q": ("html", "q2_2020.htm", ["completing the largest debt financing deal in aviation history"]),
    "kirby_b": ("html", "q2_2020.htm", ["raised $6.8 billion in financings secured against MileagePlus Holdings"]),
    "first": ("img", "slide013.jpg", ["First facility to unlock value of an airline loyalty program"]),
    "amex": ("html", "dal_8k_0914.htm", ["cash received from sales to American Express declined by less than 5%"]),
    "repaid": ("html", "ual-20251231.htm", ["all indebtedness secured by the MileagePlus assets have been fully repaid"]),
}
SOURCE_OF = {"commit": "8k_valuation", "valuation": "8k_valuation", "members": "slide_34", "twocents": "twocents",
             "swept": "slide_swept", "exit": "slide_exit", "discretion": "discretion", "nimbly": "discretion",
             "quarter": "q2_kirby", "kirby": "q2_kirby", "first": "slide_first", "amex": "amex", "repaid": "repaid"}
THUMB_W, THUMB_H = 412, 532


def captures() -> None:
    from studio.editorial.filing import capture_filing, capture_image
    E = S / "evid"
    E.mkdir(exist_ok=True)
    for name, (kind, f, phrases) in JOBS.items():
        cj = E / f"{name}.cap.json"
        if cj.exists():
            continue
        rects, cap = [], None
        for ph in phrases:
            cap = (capture_filing if kind == "html" else capture_image)(S / "sec" / f, ph, E, name=name)
            rects += cap.rects
        cj.write_text(json.dumps({"image": str(cap.image), "scale": cap.scale, "rects": rects, "phrases": phrases, "file": f}))


def _crop(name: str):
    """A deck slide as the paper prop: a printout, the slide cropped around the passage (whole lines kept) and set on
    a portrait sheet so the passage sits a little above the middle. Returns (BGR sheet, mark box as fractions)."""
    import cv2
    meta = json.loads((S / "evid" / f"{name}.cap.json").read_text())
    img = cv2.imread(meta["image"])
    H, W = img.shape[:2]
    r = np.array(meta["rects"], float)
    x0, y0 = r[:, 0].min(), r[:, 1].min()
    x1, y1 = (r[:, 0] + r[:, 2]).max(), (r[:, 1] + r[:, 3]).max()
    cw = min(W, max((x1 - x0) * 1.2, W * 0.62))
    left = int(np.clip((x0 + x1) / 2 - cw / 2, 0, W - cw))
    piece = img[:, left:left + int(cw)]
    SW, SH = THUMB_W * 3, THUMB_H * 3
    k = SW / piece.shape[1]
    piece = cv2.resize(piece, (SW, int(piece.shape[0] * k)), interpolation=cv2.INTER_AREA)
    sheet = np.full((SH, SW, 3), 250, np.uint8)
    top = int(np.clip(SH * 0.42 - (y0 + y1) / 2 * k, SH - piece.shape[0], 0)) if piece.shape[0] > SH else \
        int(np.clip(SH * 0.42 - (y0 + y1) / 2 * k, 0, SH - piece.shape[0]))
    a, b = max(0, top), min(SH, top + piece.shape[0])
    sheet[a:b] = piece[a - top:b - top]
    mx, my = (x0 - left) * k, y0 * k + top
    mark = {"x": max(0.0, (mx - 10) / SW), "y": max(0.0, (my - 8) / SH), "w": min(1.0, ((x1 - x0) * k + 20) / SW),
            "h": min(1.0, ((y1 - y0) * k + 16) / SH)}
    mark["w"] = min(mark["w"], 1.0 - mark["x"])
    return sheet, mark


def _page(name: str, size=(THUMB_W, THUMB_H)):
    """A filing page as the paper prop: the saved HTML laid out in a page-shaped window around the passage."""
    import cv2
    from studio.editorial.filing import capture_filing
    kind, f, phrases = JOBS[name]
    for k in (1, 2, 3):  # a fixed-width filing wider than the window: lay it out in a bigger window, smaller type
        cap = capture_filing(S / "sec" / f, phrases[0], S / "evid" / "pages", viewport=(size[0] * k, size[1] * k),
                             scale=3.0 / k, name=f"{name}_page")
        img = cv2.imread(str(cap.image))
        H, W = img.shape[:2]
        r = np.array(cap.rects, float)
        if (r[:, 0] + r[:, 2]).max() <= W:
            break
    x0, y0 = r[:, 0].min(), r[:, 1].min()
    x1, y1 = (r[:, 0] + r[:, 2]).max(), (r[:, 1] + r[:, 3]).max()
    mark = {"x": max(0.0, (x0 - 10) / W), "y": max(0.0, (y0 - 8) / H), "w": min(1.0, (x1 - x0 + 20) / W),
            "h": min(1.0, (y1 - y0 + 16) / H)}
    mark["w"] = min(mark["w"], 1.0 - mark["x"])
    return img, mark


def thumbs() -> dict[str, tuple[str, dict]]:
    """thumbs/<key>.jpg for every doc_quote with a page. HTML filings are laid out again in a page-shaped window;
    slides are cropped around the passage. Kirby's is the quote and the MileagePlus line of the same release,
    stacked on one sheet so they share the frame."""
    import cv2
    T = PUB / "thumbs"
    T.mkdir(parents=True, exist_ok=True)
    out = {}
    for key in ("commit", "members", "valuation", "twocents", "swept", "exit", "discretion", "nimbly", "quarter", "first",
                "amex", "repaid"):
        if JOBS[key][0] == "html":
            crop, mark = _page(key)
        else:
            crop, mark = _crop(key)
        crop = cv2.resize(crop, (THUMB_W * 3, THUMB_H * 3), interpolation=cv2.INTER_AREA)
        cv2.imwrite(str(T / f"{key}.jpg"), crop, [cv2.IMWRITE_JPEG_QUALITY, 90])
        out[key] = (f"thumbs/{key}.jpg", {k: round(float(v), 4) for k, v in mark.items()})
    a, ma = _page("kirby_q", (THUMB_W, THUMB_H // 2))
    b, mb = _page("kirby_b", (THUMB_W, THUMB_H - THUMB_H // 2))
    b = cv2.resize(b, (a.shape[1], b.shape[0] * a.shape[1] // b.shape[1]))
    sheet = np.vstack([a, b])
    cv2.line(sheet, (24, a.shape[0]), (sheet.shape[1] - 24, a.shape[0]), (170, 170, 170), 2)
    sheet = cv2.resize(sheet, (THUMB_W * 3, THUMB_H * 3), interpolation=cv2.INTER_AREA)
    cv2.imwrite(str(T / "kirby.jpg"), sheet, [cv2.IMWRITE_JPEG_QUALITY, 90])
    fa = a.shape[0] / (a.shape[0] + b.shape[0])
    rnd = lambda m: {k: round(float(v), 4) for k, v in m.items()}
    out["kirby"] = ("thumbs/kirby.jpg", rnd({**ma, "y": ma["y"] * fa, "h": ma["h"] * fa}))
    out["kirby_b"] = ("thumbs/kirby.jpg", rnd({**mb, "y": fa + mb["y"] * (1 - fa), "h": mb["h"] * (1 - fa)}))
    return out


# ---------------------------------------------------------------- real pictures: graded full-bleed clips, prints

V = PUB / "v"
LUT = PUB / "house_video.cube"


def real_clip(shot: Shot) -> None:
    import cv2
    from studio.parallax import render_parallax
    from studio.treatment import mount, treat
    m = MANIFEST[shot.src]
    out = V / f"{shot.id}.mp4"
    stamp = out.with_suffix(".json")
    key = json.dumps({"d": round(shot.end - shot.start, 3), "src": shot.src, "focus": shot.focus, "preset": shot.preset,
                      "offset": shot.offset, "crop": shot.crop, "v": 8})
    if out.exists() and stamp.exists() and stamp.read_text() == key:
        return
    d = shot.end - shot.start
    if shot.kind == "real":
        img = treat(cv2.imread(str(S / "real" / m["file"])), shot.preset)
        plate_ = mount(img, "full", focus=shot.focus)
        p = PUB / "plates_real" / f"{shot.id}.jpg"
        p.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(p), plate_, [cv2.IMWRITE_JPEG_QUALITY, 95])
        render_parallax(p, out, seconds=d + 0.3, fps=FPS, strength=0.0, zoom=(1.0, 1.0 + min(0.08, 0.016 * d)),
                        depth=np.ones((1080, 1920), np.float32))
    else:
        from studio.treatment import ffmpeg_filter
        pre = f"crop={shot.crop}," if shot.crop else ""
        vf = (pre + "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30,"
              + ffmpeg_filter(LUT, "video") + ",tpad=stop_mode=clone:stop_duration=0.5")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{shot.offset:.3f}", "-i", str(S / "real" / m["file"]),
                        "-vf", vf, "-t", f"{d + 0.3:.3f}", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
                        "-pix_fmt", "yuv420p", str(out)], check=True)
    stamp.write_text(key)


def stage_photo(shot: Shot) -> dict:
    """A real photo for a Stage print/portrait: the house grade, copied into public/, props pointed at it."""
    import cv2
    from studio.treatment import treat
    m = MANIFEST[shot.src]
    dst = PUB / "photos" / f"{shot.id}.jpg"
    dst.parent.mkdir(parents=True, exist_ok=True)
    if not dst.exists():
        img = treat(cv2.imread(str(S / "real" / m["file"])), "archive" if m["licence_type"] == "public_domain" and "19" in m.get("date", "")[:2] else "photo")
        cv2.imwrite(str(dst), img, [cv2.IMWRITE_JPEG_QUALITY, 93])
    return {**shot.props, "src": f"photos/{shot.id}.jpg"}


PLATE_LIGHTS = {  # practical lamps named by hand (% of frame): the flicker the plate's life rides on
    "asleep": [L(88.5, 53, 3.5)],
    "lender_chair": [L(51, 42, 3.0)],
    "drinks_bank": [L(26, 14, 5.0), L(98, 34, 3.0)],
    "cayman_door": [L(64, 28, 3.0)],
    "till": [L(66, 19, 4.0)],
    "pawnshop": [L(83, 65, 3.0)],
    "signing": [L(55, 48, 3.0)],
    "went_home": [L(50, 12, 3.0), L(80, 49, 6.0, "glow")],
    "phone_you": [L(80, 41, 3.5), L(80, 57, 1.5, "glow")],
}


def plate_scene(shot: Shot) -> dict:
    """Depth layers (the depth model) with the windows the splitter finds, plus the lamps named by hand."""
    from studio.plate_depth import plate_props
    name = shot.src.split(":", 1)[1]
    props = plate_props(S / "plates" / f"{name}.jpg", PUB, "plates", push="in")
    found = [x for x in props.get("lights") or [] if x.get("kind") == "window"]
    props["lights"] = (found[:30] + PLATE_LIGHTS.get(name, []))[:40]
    return props


# ---------------------------------------------------------------- captions

def captions():
    """Word-highlight captions from final_display.txt (numerals, as a viewer reads), timed by the spoken words."""
    from studio.captions import time_display_words
    from studio.schemas.render_plan import RenderCaption, RenderCaptionWord
    sent = lambda t: [x.strip() for x in re.split(r"(?<=[.?!])\s+", t.strip()) if x.strip()]
    spoken, shown = sent((LAB / "final.txt").read_text()), sent((LAB / "final_display.txt").read_text())
    assert len(spoken) == len(shown), (len(spoken), len(shown))
    toks = [t for x in spoken for t in x.split()]
    a, b = [norm(t) for t in toks], [norm(w) for w, *_ in WORDS]
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    times = [None] * len(toks)
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            times[blk.a + k] = (WORDS[blk.b + k][1], WORDS[blk.b + k][2])
    for i in range(len(times)):
        if times[i] is None:
            prev = times[i - 1] if i else (0.0, 0.0)
            times[i] = (prev[1], prev[1] + 0.2)
    f = lambda t: int(round(t * FPS))
    caps, k = [], 0
    for sp, sh in zip(spoken, shown):
        n = len(sp.split())
        said = [(tok, *times[k + i]) for i, tok in enumerate(sp.split())]
        k += n
        timed = time_display_words(sh.split(), said)
        lines, cur = [], []
        for w in timed:
            cur.append(w)
            if len(cur) >= 5 or (w[0][-1] in ",.?!;:" and len(cur) >= 2):
                lines.append(cur)
                cur = []
        if cur:
            if lines and len(cur) == 1 and len(lines[-1]) < 6:
                lines[-1] += cur
            else:
                lines.append(cur)
        for x in lines:
            caps.append(RenderCaption(start_frame=f(x[0][1]), end_frame=f(x[-1][2] + 0.15), text=" ".join(w for w, *_ in x),
                                      words=[RenderCaptionWord(text=w, start_frame=f(a0), end_frame=max(f(a0) + 1, f(a1)))
                                             for w, a0, a1 in x]))
    for x, y in zip(caps, caps[1:]):
        x.end_frame = min(x.end_frame, y.start_frame)
    return caps


# ---------------------------------------------------------------- the plan

def plan(caps, audio: str | None):
    from studio.motion import carry, house_motion, sequence, transition
    from studio.schemas.channel import ChannelBible
    from studio.schemas.graphics import validate_props
    from studio.schemas.render_plan import RenderAudio, RenderBeat, RenderPlan, RenderSync
    from studio.schemas.stage import StageStyle
    from studio.stage import render_stage
    f = lambda t: int(round(t * FPS))
    bible = ChannelBible.model_validate_json(Path("fixtures/channel_business.json").read_text())
    th = thumbs()
    beats = []
    for s in SHOTS:
        common = dict(id=s.id, start_frame=f(s.start), duration_frames=f(s.end) - f(s.start), transition_in=s.transition,
                      transition_frames=s.tframes, credit=s.credit)
        if s.kind in ("real", "footage"):
            beats.append(RenderBeat(kind="video", src=f"v/{s.id}.mp4", **common))
            continue
        props = dict(s.props)
        if s.kind == "photo":
            props = stage_photo(s)
        elif s.kind == "plate":
            props = {**plate_scene(s), **{k: v for k, v in s.props.items() if k != "lights"}}
        elif s.kind == "doc":
            key = s.page
            if key:
                props["thumb_src"], props["thumb_mark"] = th[key]
        props = validate_props(s.component, props)
        sync = [RenderSync(frame=max(0, f(word_t(ph, s.start) - s.start)), event=e, target=None if t is None else str(t))
                for e, t, ph in s.sync if ph]
        beats.append(RenderBeat(kind="graphic", graphic={"component": s.component, "props": props}, sync=sync, **common))
    rp = RenderPlan(video_id="ep01_v8", fps=FPS, duration_frames=f(DUR), palette=bible.palette, typography=bible.typography,
                    beats=beats, captions=caps, burn_in_captions=True, caption_style="word_highlight",
                    caption_preset="documentary", brand=bible.brand, stage=render_stage(StageStyle(), chapters()),
                    audio=[RenderAudio(src=audio)] if audio else [])
    rp = house_motion(rp)
    # continuity: a figure carried into the next figure; one camera move through the price-tag run
    rp = carry(rp, "s05", "figure", "figure")
    rp = carry(rp, "s57", "figure", "figure")
    rp = sequence(rp, ["s14", "s15", "s16"], direction="right")
    rp = sequence(rp, ["s46", "s47"], direction="right")
    rp = transition(rp, "s06", "iris")
    rp = transition(rp, "s31", "iris")
    return rp


# ---------------------------------------------------------------- sound: the score (studio/score) or VO only

SCORE_SECTIONS = [("cold", "hook", "On the twentieth of May"),
                  ("question", "question", "So why would Goldman Sachs"), ("pricetag", "explain", "United's first answer"),
                  ("paradox", "turn", "And the program he was pledging"),
                  ("machine", "discovery", "To see how, follow"),
                  ("vault", "doubt", "Now sit in Goldman's chair"), ("cage", "escalation", "So the deal was built like a vault"),
                  ("line", "turn", "Almost everything"), ("yes", "payoff", "The banks said yes"),
                  ("copies", "aftermath", "United pitched it as the first"), ("repaid", "question", "United paid it all back early"),
                  ("you", "coda", "If you have miles")]


def sound(pp: Path) -> Path | None:
    """Score with the committed score layer (the open-weight generator STUDIO_MUSIC_GEN names, 3 takes a cue, judged), SFX on the
    picture's moments, ducking and the master; returns the mix, or None to render with the narration only (the
    remix hook: rerun with --score once a generator is available; picks are cached in score/choices.json)."""
    spec = os.environ.get("STUDIO_MUSIC_GEN")
    if not spec:
        return None
    from studio.score.cues import sections_from_phrases
    from studio.score.generate import music_generator
    from studio.score.pipeline import score_episode
    out = S / "score"
    reuse = None  # the judged picks of the first run (choices_judged.json): a remix keeps the music
    judged = out / "choices_judged.json"
    if not judged.exists() and (out / "choices.json").exists():
        shutil.copy(out / "choices.json", judged)
    if judged.exists():
        reuse = {k: v[0]["take"] for k, v in json.loads(judged.read_text()).items() if isinstance(v, list) and v}
    sections = sections_from_phrases(WORDS, SCORE_SECTIONS, DUR)
    res = score_episode(VO, WORDS, json.loads(pp.read_text()), sections, out, generator=music_generator(spec),
                        style=os.environ.get("SCORE_STYLE", "noir_ledger"), script=(LAB / "final.txt").read_text(),
                        kit_root=None, video_id="ep01_v8", reuse=reuse)  # procedural SFX: the kit files are generator output whose licence needs registration
    dst = PUB / "a" / "mix.wav"
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(res["mix"], dst)
    return dst


# ---------------------------------------------------------------- rights: ledger and credits

def ledger():
    from studio.db import connect
    from studio.ledger import RightsLedger
    from studio.schemas.ledger import LedgerEntry, LicenseType
    db = S / "ledger.db"
    db.unlink(missing_ok=True)
    conn = connect(db)
    led = RightsLedger(conn)
    sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
    sources = json.loads((HERE / "sources.json").read_text())
    costs = {}
    for line in (S / "plates" / "cost_log.jsonl").read_text().splitlines():
        r = json.loads(line)
        costs[r["name"]] = r
    for s in SHOTS:
        if s.kind in ("real", "footage", "photo"):
            m = MANIFEST[s.src]
            path = S / "real" / m["file"]
            lt_ = {"cc_by": LicenseType.cc_by, "cc_by_sa": LicenseType.cc_by_sa, "cc0": LicenseType.cc0}.get(
                m["licence_type"], LicenseType.public_domain)
            wm = "wikimedia" in m["source_url"]
            led.add(LedgerEntry(id=f"ep01v8-{s.kind}-{s.src}", video_id="ep01_v8", beat_id=s.id, asset_uri=str(path),
                                source_url=m["source_url"], source_name="Wikimedia Commons" if wm else "Library of Congress",
                                license_type=lt_, license_detail=m["licence"], attribution_text=m["attribution"],
                                creator=m["author"], license_url=m.get("licence_url"), verified=True,
                                provider="wikimedia" if wm else "loc",
                                license_status="lead" if m["licence"].startswith("No known") else "confirmed",
                                restrictions=list(m.get("restrictions") or []) + (["share-alike: the graded picture is offered "
                                                                                   "under the same licence"] if m.get("share_alike") else []),
                                content_sha256=sha(path), notes=("graded and cropped; " + m["shows"])[:500]))
        elif s.kind == "plate":
            name = s.src.split(":", 1)[1]
            p = S / "plates" / f"{name}.jpg"
            r = costs.get(name, {})
            led.add(LedgerEntry(id=f"ep01v8-plate-{name}", video_id="ep01_v8", beat_id=s.id, asset_uri=str(p),
                                source_name="studio", license_type=LicenseType.generated,
                                license_detail=f"{r.get('model', 'image model')} (house style lamplight-vector, seed {r.get('seed')}); "
                                               "depth layers and lamp flicker by the studio",
                                content_sha256=sha(p), notes="illustrative: no real people, brands or events"))
        elif s.kind == "doc":
            key = (s.src or "").split(":", 1)[1] if s.src else None
            ev = sources["evidence"].get(SOURCE_OF.get(key or "", ""), {}) if key else {}
            if key and ev:
                img = json.loads((S / "evid" / f"{'kirby_q' if key == 'kirby' else key}.cap.json").read_text())["image"]
                led.add(LedgerEntry(id=f"ep01v8-ev-{key}", video_id="ep01_v8", beat_id=s.id, asset_uri=img, source_url=ev["url"],
                                    source_name="SEC EDGAR", license_type=LicenseType.fair_use_commentary,
                                    license_detail=ev["rights"], attribution_text=ev["credit"], verified=True, provider="sec",
                                    content_sha256=sha(img), commentary_use=True,
                                    restrictions=["shown in editorial context; trademarks appear as filed"],
                                    notes="a page crop shown as filed beside the retypeset quote"))
            led.add(LedgerEntry(id=f"ep01v8-quote-{s.id}", video_id="ep01_v8", beat_id=s.id, asset_uri=f"graphic:doc_quote",
                                source_name="studio", license_type=LicenseType.owned,
                                license_detail="quotation retypeset by the studio from a public filing (fair use: commentary)",
                                notes=s.props.get("source", "")))
        elif s.kind in ("stage", "chart", "pipe"):
            led.add(LedgerEntry(id=f"ep01v8-gfx-{s.id}", video_id="ep01_v8", beat_id=s.id, asset_uri=f"graphic:{s.component}",
                                source_name="studio", license_type=LicenseType.owned,
                                license_detail="rendered by the studio from figures in the cited filings",
                                notes=str(s.props.get("source") or "")))
    led.add(LedgerEntry(id="ep01v8-vo", video_id="ep01_v8", beat_id="audio", asset_uri=str(VO), source_name="Fish Audio",
                        license_type=LicenseType.generated, license_detail="Fish Audio TTS (designed voice), commercial use per plan",
                        content_sha256=sha(VO)))
    if (S / "score" / "ledger.db").exists():
        led.add(LedgerEntry(id="ep01v8-score", video_id="ep01_v8", beat_id="audio", asset_uri=str(S / "score" / "mix.wav"),
                            source_name="studio", license_type=LicenseType.generated,
                            license_detail="score: open-weight music model (outputs usable commercially); "
                                           "sound effects from the studio kit; per-cue entries in score/ledger.db"))
    conn.commit()
    return led


def credits() -> str:
    sources = json.loads((HERE / "sources.json").read_text())
    docs, pics, seen = [], [], set()
    for s in SHOTS:
        key = (s.src or "").split(":", 1)[1] if s.kind == "doc" and s.src else None
        ev = sources["evidence"].get(SOURCE_OF.get(key or "", "")) if key else None
        if ev and ev["url"] not in seen:
            seen.add(ev["url"])
            docs.append(f"- {ev['credit']}: {ev['url']}")
        elif s.kind in ("real", "footage", "photo") and s.src not in seen:
            seen.add(s.src)
            m = MANIFEST[s.src]
            pics.append(f"- {int(s.start // 60)}:{int(s.start % 60):02d} {m['shows']}. {m['attribution']}. Source: {m['source_url']}"
                        + (" (graded and cropped; this adaptation is offered under the same licence)" if m.get("share_alike")
                           else " (graded and cropped)"))
    graphics = sorted({str(s.props.get("source") or "") for s in SHOTS if s.kind in ("stage", "chart")} - {""})
    return "\n".join(["SOURCES (filings quoted as filed)", *docs, "", "FIGURE SOURCES", *[f"- {g}" for g in graphics], "",
                      "PHOTOS AND FOOTAGE", *pics, "",
                      "ILLUSTRATIONS: the night scenes are illustrations made for this video (AI-assisted, house style); "
                      "they show no real people, places or events.",
                      "Narration: synthetic voice. Music: original score (open-weight model). Graphics: Line Item.", "",
                      "THUMBNAIL: " + MANIFEST[THUMB_PHOTO]["attribution"] + ". Source: " + MANIFEST[THUMB_PHOTO]["source_url"]
                      + " (graded and cropped)"]) + "\n"


THUMB_PHOTO = "b03_ual_787_sfo_taxi"  # not used in the cut: the thumbnail has its own picture
THUMB_HTML = """<!doctype html><html><head><style>
@font-face{font-family:Fr;src:url(FONTS/fraunces-latin-600-normal.woff2)}
@font-face{font-family:DM;src:url(FONTS/dm-sans-latin-800-normal.woff2)}
body{margin:0;width:1280px;height:720px;overflow:hidden;background:#0E1520 url(bg.jpg);font-family:Fr}
.mark{position:absolute;left:46px;top:40px;font-family:DM;font-size:22px;letter-spacing:.32em;color:#EDE3CF}
.mark b{display:inline-block;width:30px;height:5px;background:#D9822B;vertical-align:middle;margin-right:14px}
.paper{position:absolute;left:44px;top:388px;width:600px;padding:24px 34px 28px;background:#EDE3CF;transform:rotate(-2.2deg);
 box-shadow:0 26px 60px rgba(0,0,0,.6);clip-path:polygon(0 3%,4% 0,18% 2%,33% 0,51% 2.5%,70% 0,88% 2%,100% 0,100% 97%,93% 100%,
 76% 98%,58% 100%,40% 97.5%,22% 100%,6% 98%,0 100%)}
.small{font-size:25px;line-height:1.3;color:#3a3a3a}
.hl{display:inline-block;font-size:84px;line-height:1.02;color:#111;margin:6px 0 4px;position:relative;isolation:isolate}
.hl:before{content:"";position:absolute;left:-10px;right:-14px;top:18%;bottom:4%;background:#D9822B;z-index:-1;transform:skew(-4deg)}
.src{position:absolute;left:62px;top:664px;font-family:DM;font-size:16px;letter-spacing:.2em;color:#b9ad97}
</style></head><body><div class="mark"><b></b>LINE ITEM</div>
<div class="paper"><div class="small">MPH has</div><div class="hl">full discretion</div>
<div class="small">to change … the value of these awards</div></div>
<div class="src">UNITED · MILEAGEPLUS INVESTOR PRESENTATION · 2020</div></body></html>"""


def thumbnail() -> Path:
    """The franchise lock-up: the LINE ITEM mark, the episode's line from the filing (2-4 words legible at 168 px),
    the real object behind it (a United 787 taxiing away), sunk into the stage navy."""
    import cv2
    d = S / "thumb"
    d.mkdir(exist_ok=True)
    img = cv2.imread(str(S / "real" / MANIFEST[THUMB_PHOTO]["file"]))
    c = cv2.resize(img[230:961, 0:1300], (1280, 720), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    c = c.mean(axis=2, keepdims=True) * 0.6 + c * 0.4
    c = np.clip((c - 0.35) * 1.5 + 0.35, 0, 1) ** 1.35
    c = c * 0.78 + np.array([0x20, 0x15, 0x0E], np.float32) / 255 * 0.55
    yy, xx = np.mgrid[0:720, 0:1280]
    vig = np.clip(1 - 0.7 * (((xx - 900) / 800) ** 2 + ((yy - 330) / 470) ** 2), 0.18, 1)
    cv2.imwrite(str(d / "bg.jpg"), (np.clip(c * vig[..., None], 0, 1) * 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 95])
    (d / "t.html").write_text(THUMB_HTML.replace("FONTS", (Path.cwd() / "renderer/public/fonts").as_uri()))
    js = ("const {chromium}=require('playwright');(async()=>{const b=await chromium.launch();"
          "const p=await b.newPage({viewport:{width:1280,height:720}});await p.goto(process.argv[1]);"
          "await p.waitForTimeout(400);await p.screenshot({path:process.argv[2]});await b.close();})();")
    out = d / "thumbnail_v8.png"
    root = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip()
    subprocess.run(["node", "-e", js, (d / "t.html").as_uri(), str(out)], check=True, env={**os.environ, "NODE_PATH": root})
    return out


def mix_share() -> dict:
    tot = {}
    for s in SHOTS:
        k = {"stage": "stage", "chart": "stage", "pipe": "pipe", "doc": "doc", "photo": "real", "real": "real",
             "footage": "real", "plate": "plate"}[s.kind]
        tot[k] = tot.get(k, 0) + (s.end - s.start)
    return {k: f"{v / DUR:.0%}" for k, v in sorted(tot.items())}


def master(src: Path, out: Path, lufs: float = -14.0, tp: float = -1.5, fade: float = 1.5) -> Path:
    probe = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(src), "-af", f"loudnorm=I={lufs}:TP={tp}:LRA=11:print_format=json",
                            "-f", "null", "-"], capture_output=True, text=True).stderr
    m = json.loads(probe[probe.rindex("{"):probe.rindex("}") + 1])
    af = (f"loudnorm=I={lufs}:TP={tp}:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
          f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)],
                               capture_output=True, text=True).stdout)
    af += f",afade=t=out:st={dur - fade:.3f}:d={fade}"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-c:v", "copy", "-af", af, "-ar", "48000",
                    "-c:a", "aac", "-b:a", "256k", str(out)], check=True)
    return out


if __name__ == "__main__":
    from concurrent.futures import ThreadPoolExecutor
    from studio.treatment import PRESETS
    if "--check" in sys.argv:
        print(json.dumps({"duration": DUR, "shots": len(SHOTS), "share": mix_share()}))
        for s in SHOTS:
            print(f"{s.start:7.2f} {s.end - s.start:5.2f}  {s.kind:8s} {s.id} {s.component or s.src}")
        sys.exit(0)
    V.mkdir(parents=True, exist_ok=True)
    PRESETS["video"].write_cube(LUT)
    captures()
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(real_clip, [s for s in SHOTS if s.kind in ("real", "footage")]))
    caps = captions()
    shutil.copytree(Path("renderer/public/fonts"), PUB / "fonts", dirs_exist_ok=True)
    pp = S / "plan.json"
    vo_rel = "a/vo.wav"
    (PUB / "a").mkdir(parents=True, exist_ok=True)
    shutil.copy(VO, PUB / vo_rel)
    mix = PUB / "a" / "mix.wav"
    audio = "a/mix.wav" if mix.exists() and "--vo-only" not in sys.argv else vo_rel
    rp = plan(caps, audio)
    pp.write_text(rp.model_dump_json(indent=1))
    if "--score" in sys.argv:
        got = sound(pp)
        if got:
            rp = plan(caps, "a/mix.wav")
            pp.write_text(rp.model_dump_json(indent=1))
    from studio.motion import check_motion
    for w in check_motion(rp):
        print("MOTION", w)
    ledger()
    from studio.render import render, srt
    (S / "ep01_v8.srt").write_text(srt(caps, FPS))
    (S / "ep01_v8_credits.txt").write_text(credits())
    print(json.dumps({"duration": DUR, "shots": len(SHOTS), "share": mix_share(), "audio": rp.audio[0].src if rp.audio else None}, indent=1))
    for s in SHOTS:
        print(f"{s.start:7.2f} {s.end - s.start:5.2f}  {s.kind:8s} {s.id} {s.component or s.src}")
    if "--stills" in sys.argv:
        fr = sys.argv[sys.argv.index("--stills") + 1]
        subprocess.run(["node", "stills.mjs", str(pp), str(S / "stills"), "--frames", fr, "--public", str(PUB)],
                       cwd="renderer", check=True)
    if "--render" in sys.argv:
        raw = render(rp, S / "ep01_v8_raw.mp4", public_dir=PUB, plan_path=pp)
        final = master(raw, S / "ep01_v8.mp4")
        from studio.editorial.cut_qc import check_cut
        kinds = {s.id: "punch" if s.punch else ("graphic" if s.kind in ("stage", "chart", "pipe", "doc", "photo", "plate") else s.kind)
                 for s in SHOTS}
        findings = check_cut(pp, final, PUB / rp.audio[0].src, kinds, words_json=S / "words.json")
        for x in findings:
            print(f"QC {x.check:12s} {x.at:6.1f}s  {x.detail}  -> {x.fix}")
        print(final, "QC clean" if not findings else f"{len(findings)} QC findings")
