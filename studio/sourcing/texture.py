"""Texture needs: the period and place pictures a documentary editor cuts to between the story's named moments.

The named needs (set pieces, portraits, institutions; needs_from_story.py) ask the archives for one place, one face,
one firm in one year. For a 1963 fraud in a New Jersey tank farm that finds almost nothing: no photographer stood in
Bayonne on the Friday of the count. What an editor actually cuts to is the texture of the story's world: oil storage
tanks, a 1960s trading floor, soybeans, a bank. Those exist in the public-domain archives in
quantity.

A texture need comes from the narration's own concrete nouns, matched against SUBJECTS: a vocabulary of things a
finance documentary can show (markets, banks, offices, industry, farms, transport, courts, the press). A subject is
asked for when the narration names it, its pictures are placed near the paragraphs that do, and the subjects the
narration returns to most come first. One more kind comes from the story's places: a place the narration qualifies
("Bayonne, New Jersey") is texture of itself, in a wider era than a set piece allows.

Honesty: a texture picture is shown under a generic caption (the subject's `label`, plus the picture's real year
where the planner shows one), never as the story's own place or event. It must be dated when the subject has a
period look; it must not be about a named person, nor be a document (another firm's receipt would read as the
story's evidence); real_library.texture_reason applies those rules. Its era is the story's, widened by `TEXTURE_SLACK`
years after and `TEXTURE_BACK` before (era.window): generic period texture may come from a nearby decade, and an
older picture shown with its real year is honest where a later one risks what did not exist yet. Timeless subjects
(soybeans, cattle) get `TIMELESS_SLACK` both ways; whatever the window, a digital photograph, a colourised print or a
replica is refused for a past era (era.modern_marker).
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from .real_library import Need

TEXTURE_SLACK = 8   # years either side of the story's era for period texture
TIMELESS_SLACK = 25  # a "timeless" subject (a soybean field) still carries its photograph's decade: a 2016 colour
                     # field under 1963 narration reads as stock, so it gets a wide window, not none
PLACE_SLACK = 10    # a named place's own pictures: the place is right, the year is shown beside it
TEXTURE_BACK = 15   # years BEFORE the era for period texture and places (Need.era_back): an older picture shown with
                    # its real year is honest texture (a 1949 trading pit under a 1963 story); a later one is where
                    # anachronisms live (screens on the floor, towers on the skyline), so the slack after stays narrow


@dataclass(frozen=True)
class Subject:
    id: str
    label: str                    # the caption: what it shows, never which one
    triggers: str                 # regex on a narration sentence
    terms: tuple[str, ...]        # a candidate must name one (title, categories, description)
    categories: tuple[str, ...]   # Commons categories to browse
    loc: tuple[str, ...]          # Library of Congress queries
    timeless: bool = False        # looks much the same in any decade: a wide era window (TIMELESS_SLACK)
    requires: str | None = None   # a second regex the same paragraph must also match ("tanks" only beside "oil")
    local: bool = True            # has a national look (a bank, a courthouse): only from the story's own country


SUBJECTS: tuple[Subject, ...] = (
    # markets
    Subject("stock-exchange-floor", "Stock exchange trading floor",
            r"\b(stock exchange|big board|stock market|wall street|brokerage|stockbrokers?)\b",
            ("stock exchange", "trading floor", "exchange floor", "trading post"),
            ("Category:New York Stock Exchange trading floor", "Category:Trading floors"),
            ("stock exchange trading floor", "stock exchange")),
    Subject("wall-street", "Wall Street", r"\b(wall street|financial district)\b",
            ("wall street", "financial district", "broad street"), ("Category:Wall Street",), ("wall street",)),
    Subject("commodity-floor", "Commodity exchange floor",
            r"\b(futures|commodit(y|ies)|board of trade|mercantile exchange|trading pit|cotton exchange)\b",
            ("board of trade", "trading floor", "exchange floor", "trading pit", "commodity exchange",
             "mercantile exchange", "produce exchange", "cotton exchange"),
            ("Category:Exchange floors of the Chicago Board of Trade", "Category:Exchange floors"),
            ("board of trade trading floor", "commodity exchange")),
    Subject("ticker", "Stock ticker", r"\b(ticker|quotation board|share prices|stock prices)\b",
            ("ticker", "quotation board", "stock quotation"), ("Category:Stock tickers",), ("stock ticker",)),
    Subject("bank", "A bank", r"\b(banks?|bankers?|lenders?)\b",
            ("bank", "bank building", "bank interior", "teller"), ("Category:Bank buildings in the United States",),
            ("bank interior", "bank building")),
    # paper and offices (objects; never documents: those would read as the story's evidence)
    Subject("office", "An office", r"\b(bookkeeping|books|ledgers?|clerks?|accountants?|accounting|auditors?|"
            r"paperwork|records)\b",
            ("office", "clerk", "bookkeeping", "accounting", "ledger", "adding machine", "typist"),
            ("Category:Offices in the United States",), ("office clerks", "accounting office")),
    Subject("newspapers", "Newspapers",
            r"\b(newspapers?|headlines?|the times|the press|front page|newsstands?)\b",
            ("newspaper", "newsstand", "news stand", "newsboy"), ("Category:Newsstands in the United States",),
            ("newsstand", "newspaper reading")),
    Subject("courthouse", "A courthouse", r"\b(court|courts|courthouse|judge|grand jury|indict(ed|ment)?|trial)\b",
            ("courthouse", "court house", "courtroom"), ("Category:Courthouses in the United States",),
            ("courthouse",)),
    # oil and industry
    Subject("oil-tanks", "Oil storage tanks", r"\b(tanks?|tank farms?)\b",
            ("oil tank", "storage tank", "tank farm", "oil storage", "petroleum storage", "fuel tank", "oil terminal"),
            ("Category:Oil tanks", "Category:Tank farms"), ("oil storage tanks", "tank farm"),
            requires=r"\b(oil|petroleum|fuel|gasoline|crude|tank farms?|storage)\b", local=False),
    Subject("refinery", "An oil refinery", r"\b(refiner(y|ies|s)?|refining|petroleum)\b",
            ("refinery",), ("Category:Oil refineries in the United States",), ("oil refinery",), local=False),
    Subject("tanker", "A tanker ship", r"\b(tankers?|oil ships?)\b", ("tanker",), ("Category:Tankers (ship type)",),
            ("tanker ship",), local=False),
    Subject("tank-car", "Railroad tank cars", r"\b(tank cars?|rail(road|way)s?|freight trains?)\b",
            ("tank car", "freight train", "railroad"), ("Category:Tank cars",), ("tank cars", "freight train"), local=False),
    Subject("tank-truck", "A tank truck", r"\b(tank trucks?|tanker trucks?|trucks?|lorr(y|ies))\b",
            ("tank truck", "tanker truck", "truck"), ("Category:Tank trucks",), ("tank truck",), local=False),
    Subject("waterfront", "Industrial waterfront", r"\b(harbou?r|waterfront|docks?|piers?|port of|wharf|shipyards?)\b",
            ("harbor", "harbour", "waterfront", "dock", "pier", "wharf", "port"), ("Category:Port Newark",),
            ("industrial waterfront", "harbor docks"), local=False),
    Subject("warehouse", "A warehouse", r"\bwarehouses?\b(?!\s+(receipts?|custodian|tanks?|ing))",
            ("warehouse",), ("Category:Warehouses in the United States",), ("warehouse interior",), local=False),
    Subject("factory", "A factory", r"\b(factor(y|ies)|plants?|mills?|assembly lines?)\b",
            ("factory", "assembly line", "mill", "plant"), ("Category:Factories in the United States",),
            ("factory workers", "assembly line"), requires=r"\b(manufactur|produc|workers?|industr|factor)", local=False),
    # farms and commodities
    Subject("soybeans", "Soybeans", r"\b(soy ?beans?|soya)\b", ("soybean", "soy bean", "soya"),
            ("Category:Soybeans", "Category:Soybean fields"), ("soybeans", "soybean field"), timeless=True, local=False),
    Subject("cotton", "Cotton", r"\b(cotton|cottonseed)\b", ("cotton",), ("Category:Cotton fields",),
            ("cotton field", "cotton harvest"), timeless=True, local=False),
    Subject("grain", "Grain", r"\b(grain|wheat|corn|maize|harvests?|silos?|elevators?)\b",
            ("grain", "wheat", "corn", "grain elevator", "silo", "harvest"), ("Category:Grain elevators in the United States",),
            ("grain elevator", "wheat harvest"), requires=r"\b(grain|wheat|corn|maize|farm|harvest|crop)", local=False),
    Subject("cattle", "Cattle", r"\b(cattle|livestock|cows?|ranch(es)?)\b", ("cattle", "livestock", "cow"),
            ("Category:Cattle in the United States",), ("cattle",), timeless=True, local=False),
    # transport and technology
    Subject("airliner", "An airliner", r"\b(airlines?|airliners?|jets?|aircraft|planes?|flights?)\b",
            ("airliner", "aircraft", "airplane", "jet"), ("Category:Airliners",), ("airliner",), local=False),
    Subject("airport", "An airport terminal", r"\b(airports?|terminals?)\b", ("airport", "terminal"),
            ("Category:Airport terminals",), ("airport terminal",), requires=r"\b(airport|flight|airline|plane|passenger)"),
    Subject("computer-room", "A computer room", r"\b(computers?|mainframes?|data processing)\b",
            ("computer", "mainframe", "data processing"), ("Category:Mainframe computers",), ("computer room",), local=False),
    Subject("telephone", "A telephone", r"\b(telephones?|phone calls?|switchboards?)\b", ("telephone", "switchboard"),
            ("Category:Telephone switchboards",), ("telephone switchboard",), local=False),
    Subject("gold", "Gold bars", r"\b(gold bars?|bullion|gold reserves?)\b", ("gold bar", "gold bullion", "bullion"),
            ("Category:Gold bars",), ("gold bars",), timeless=True, local=False),
)

# A place the narration qualifies with its state or country is a real place, and one the archives can tell apart
# from its namesakes ("Bayonne, New Jersey" is not Bayonne in France).
REGIONS = ("Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|Florida|Georgia|Hawaii|Idaho|"
           "Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|Minnesota|"
           "Mississippi|Missouri|Montana|Nebraska|Nevada|New Hampshire|New Jersey|New Mexico|New York|North Carolina|"
           "North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island|South Carolina|South Dakota|Tennessee|Texas|"
           "Utah|Vermont|Virginia|Washington|West Virginia|Wisconsin|Wyoming|England|Scotland|Wales|Ireland|France|"
           "Germany|Italy|Spain|Switzerland|Canada|Mexico|Japan|China|Australia")
QUALIFIED = re.compile(rf"\b((?:[A-Z][a-z]+)(?: [A-Z][a-z]+){{0,2}}), ({REGIONS})\b")
NOT_PLACE = re.compile(r"^(On|In|At|By|From|And|But|So|Then|The|A|An|Inc|Co|Company)$")


def qualified_places(directed: dict | None, arch: dict | None = None) -> dict[str, str]:
    """{"Bayonne": "Bayonne, New Jersey"}: places the narration (or the architecture) names with their region."""
    texts = [str(s.get("vo", "")) for s in (directed or {}).get("sentences", [])]
    if arch:
        a = arch.get("architecture", arch)
        texts += [str(sp.get(k, "")) for sp in a.get("set_pieces", []) for k in ("where", "visual")]
    out: dict[str, str] = {}
    for t in texts:
        for m in QUALIFIED.finditer(t):
            words = [w for w in m.group(1).split() if not NOT_PLACE.match(w)]
            if not words:
                continue
            short = " ".join(words)
            if short.lower() == m.group(2).lower():
                continue
            out.setdefault(short, f"{short}, {m.group(2)}")
    return out


COUNTRY_OF_REGION = {"England": "United Kingdom", "Scotland": "United Kingdom", "Wales": "United Kingdom"}


def story_region(places: dict[str, str]) -> str:
    """The country the story's qualified places are in ("United States" for "Bayonne, New Jersey"), or ""."""
    states = set(REGIONS.split("|")[:50])
    got = Counter()
    for full in places.values():
        r = full.split(", ", 1)[1]
        got["United States" if r in states else COUNTRY_OF_REGION.get(r, r)] += 1
    return got.most_common(1)[0][0] if got else ""


def _paragraph(s: dict) -> str:
    return str(s.get("beat") or str(s.get("id", "")).split(".")[0])


def subject_hits(directed: dict | None) -> list[tuple[Subject, list[str], int]]:
    """(subject, paragraphs, sentences) for each subject the narration names, most-named first."""
    sents = (directed or {}).get("sentences", [])
    para_text: dict[str, str] = {}
    for s in sents:
        para_text[_paragraph(s)] = para_text.get(_paragraph(s), "") + " " + str(s.get("vo", ""))
    out = []
    for sub in SUBJECTS:
        trig = re.compile(sub.triggers, re.I)
        req = re.compile(sub.requires, re.I) if sub.requires else None
        paras: list[str] = []
        n = 0
        for s in sents:
            vo = str(s.get("vo", ""))
            p = _paragraph(s)
            if trig.search(vo) and (req is None or req.search(para_text.get(p, ""))):
                n += 1
                if p not in paras:
                    paras.append(p)
        if n:
            out.append((sub, paras, n))
    out.sort(key=lambda t: (-t[2], SUBJECTS.index(t[0])))
    return out


def subject_uses(paragraphs: int) -> int:
    """How many times a film may show one texture subject: as often as the narration keeps naming it. The shot
    planner caps a subject at this (studio/planner/search.py) and sourcing asks for this many stills, up to a need's
    max_items, so neither fetches pictures the other cannot use nor caps below what was fetched."""
    return 1 + max(0, paragraphs) // 2


def texture_needs(directed: dict | None, era: tuple[int, int] | None, *, arch: dict | None = None,
                  max_needs: int = 10, min_sentences: int = 1, max_items: int = 6) -> list[Need]:
    """Texture needs for a story (see the module docstring): its qualified places first, then the subjects its
    narration names, most-named first."""
    needs: list[Need] = []
    sents = (directed or {}).get("sentences", [])
    places = qualified_places(directed, arch)
    region = story_region(places)
    counts = Counter()
    for short in places:
        counts[short] = sum(1 for s in sents if re.search(rf"\b{re.escape(short)}\b", str(s.get("vo", ""))))
    for short, n in counts.most_common():
        if n < 2:
            continue
        full = places[short]
        beats = list(dict.fromkeys(_paragraph(s) for s in sents if re.search(rf"\b{re.escape(short)}\b", str(s.get("vo", "")))))
        needs.append(Need(id=f"TX-{_slug(short)}", brief=f"{full}" + (f", {era[0]}-{era[1]}" if era else ""),
                          use="texture", beats=beats, entities=[full], era=era, era_slack=PLACE_SLACK, era_back=TEXTURE_BACK,
                          max_items=min(4, subject_uses(len(beats))), optional=True, label=full,
                          loc_queries=[full.replace(",", "")], region=region))
    for sub, paras, n in subject_hits(directed):
        if n < min_sentences:
            continue
        e = era
        needs.append(Need(id=f"TX-{_slug(sub.id)}", brief=f"{sub.label}" + (f", {e[0]}-{e[1]} (period texture)" if e else ""),
                          use="texture", beats=paras, entities=[], era=e,
                          era_slack=TIMELESS_SLACK if sub.timeless else TEXTURE_SLACK,
                          era_back=None if sub.timeless else TEXTURE_BACK,
                          categories=list(sub.categories), loc_queries=list(sub.loc),
                          max_items=min(max_items, subject_uses(len(paras))),
                          optional=True, label=sub.label, terms=list(sub.terms), region=region if sub.local else ""))
    return needs[:max_needs]


def _slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").upper()[:24] or "X"
