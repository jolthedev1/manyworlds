"""Episode 01, "The Airline That Became a Bank": the whole edit from one file, every cut anchored to a
spoken phrase rather than a typed timestamp, so a re-voiced line moves its pictures with it.

    PYTHONPATH=. python examples/ep01_airline_bank/make.py <work> [--render]

<work> holds:
  vo.wav, words.json      the narration (Fish) and its word timings
  sec/*                   saved copies of the SEC filings and the investor-presentation slide images
  real/manifest.json      licensed real photos and footage (Wikimedia Commons, Library of Congress), one
                          entry per file with its licence, author, attribution and source page
  real/*.jpg|mp4          those files

v7: every picture is real (licensed photos and footage in the house grade), a filing shown as filed,
or a chart from filed numbers. No picture appears twice. Picture sources, by share of running time,
are printed at the end with the rights ledger written to <work>/ledger.db.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import re
import shutil
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

S = Path(sys.argv[1]).resolve()
HERE = Path(__file__).parent
PUB = S / "public"
FPS = 30
TAIL = 8.0  # after the last word: the end card holds (YouTube end screens need 5 s) while the score decays

# ---------------------------------------------------------------- narration: pauses, then anchors

PAUSES = [("about twenty-two billion", 0.45), ("The frequent flyer program", 0.35), ("It was asking", 0.3),
          ("The second answer sounds wrong", 0.55), ("It went up", 0.6), ("So United built a cage", 0.55),
          ("Then the rivals followed", 0.45), ("The bank, though", 0.4), ("For most of its", 0.5)]

norm = lambda w: re.sub(r"[^a-z0-9]", "", w.lower())


def find(words, phrase: str, after: float = -1.0) -> int:
    """Index of the word where `phrase` starts, at or after time `after` (token-joined match, so the
    TTS splitting "twenty-two" into two words does not matter)."""
    want = "".join(norm(w) for w in phrase.split())
    flat, owner = "", []
    for i, (w, a, _) in enumerate(words):
        for ch in norm(w):
            flat += ch; owner.append(i)
    start = 0
    while True:
        k = flat.find(want, start)
        if k < 0:
            raise LookupError(f"phrase not in narration: {phrase!r} after {after}")
        i = owner[k]
        if (k == 0 or owner[k - 1] != i) and words[i][1] >= after:
            return i
        start = k + 1


def narration():
    from studio.audio import insert_pauses
    raw = [tuple(w) for w in json.loads((S / "words.json").read_text())]
    out = S / "vo_paced.wav"
    idx = [(find(raw, p), secs) for p, secs in PAUSES]
    words = insert_pauses(S / "vo.wav", out, raw, idx)
    (S / "words_paced.json").write_text(json.dumps(words))
    return out, words


VO, WORDS = narration()
END_WORDS = WORDS[-1][2]
DUR = round(END_WORDS + TAIL, 2)
_cursor = [0.0]


def at(phrase: str, lead: float = 0.06) -> float:
    """Cut time for a phrase: just before its first word (picture leads sound by a couple of frames).
    Phrases are looked up in order, so a repeated phrase resolves to its next occurrence."""
    i = find(WORDS, phrase, _cursor[0])
    _cursor[0] = WORDS[i][1]
    return max(0.0, round(WORDS[i][1] - lead, 3))


def word_t(phrase: str, after: float) -> float:
    return WORDS[find(WORDS, phrase, after)][1]


def word_end(phrase: str, after: float) -> float:
    i = find(WORDS, phrase, after)
    n = len("".join(norm(w) for w in phrase.split()))
    j, got = i, 0
    while got < n:
        got += len(norm(WORDS[j][0])); j += 1
    return WORDS[j - 1][2]


# ---------------------------------------------------------------- the shot list

@dataclass
class Shot:
    id: str
    start: float
    kind: str                      # real | footage | evidence | graphic   (wan | still | print: v6 generated media)
    src: str | None = None         # asset name (real/footage: the manifest id)
    graphic: dict | None = None
    marks: list = field(default_factory=list)   # evidence: [(spoken phrase, selector)] highlights timed to words
    credit: str | None = None
    transition: str = "hard_cut"
    offset: float = 0.0            # footage / wan: seconds into the clip to start
    direction: str = "right"
    start_frac: float = 1.0        # evidence: how much of the page the push starts on (1 = all of it)
    sync: list = field(default_factory=list)    # graphics: [(event, target, phrase)] animation moments on words
    punch: bool = False            # a rhythm beat read at a glance (cut QC allows it to be brief)
    end: float = 0.0
    # v7: real media
    mount: str = "auto"            # full | print | auto (treatment.mount)
    focus: tuple = (0.5, 0.5)      # cover-crop focus for full-bleed stills
    preset: str = "photo"          # treatment preset: photo | archive
    trim: bool = False             # cut scan / negative borders first
    crop: str | None = None        # footage: ffmpeg crop before the cover fit (pillarboxed archive film)
    overlays: list = field(default_factory=list)  # [(component, props, phrase or None)] lower thirds / callouts
    boxes: bool = True             # evidence: let the end crop avoid cutting OCR boxes
    cropf: tuple | None = None     # real: (left, top, right, bottom) fractions to cut before the grade


SEC_8K = "United Airlines Holdings 8-K, filed June 15, 2020 (SEC EDGAR)"
SEC_DECK = "MileagePlus investor presentation, Ex. 99.1 to 8-K, June 15, 2020 (SEC EDGAR)"
SEC_Q2 = "United Airlines Q2 2020 earnings release, Ex. 99.1 to 8-K, July 21, 2020 (SEC EDGAR)"
SEC_10K = "United Airlines Holdings 10-K for 2025, filed Feb 12, 2026 (SEC EDGAR)"
SEC_DAL = "Delta Air Lines 8-K, filed Sept 14, 2020 (SEC EDGAR)"

MANIFEST = {m["id"]: m for m in json.loads((S / "real" / "manifest.json").read_text())}


def pc(mid: str) -> str:
    """On-screen credit for a real picture: author and licence (the full line is in the description)."""
    m = MANIFEST[mid]
    who = m["author"].split("|")[0].strip()
    who = re.sub(r"\s*\(.*?\)\s*", " ", who).strip()
    lic = m["licence"]
    if lic.startswith("No known restrictions"):
        return "Library of Congress" if "Library of Congress" in who else f"{who} / Library of Congress"
    return f"{who} / {lic}" if lic.lower() != "public domain" else f"{who} / public domain"


def lt(title: str, subtitle: str | None = None, phrase: str | None = None):
    return ("lower_third", {"title": title, **({"subtitle": subtitle} if subtitle else {})}, phrase)


def callout(value, label, phrase=None, prefix=None, suffix=None, decimals=None, position="right", tone=None):
    p = {"value": value, "from": value, "label": label, "position": position}  # no count-up through false values
    for k, v in (("prefix", prefix), ("suffix", suffix), ("decimals", decimals), ("tone", tone)):
        if v is not None:
            p[k] = v
    return ("number_callout", p, phrase)


SHOTS: list[Shot] = []
add = SHOTS.append


def real(id, phrase, src, lead=0.06, **kw):
    add(Shot(id, at(phrase, lead), "real", src, credit=kw.pop("credit", pc(src)), **kw))


def footage(id, phrase, src, offset, **kw):
    add(Shot(id, at(phrase), "footage", src, offset=offset, credit=kw.pop("credit", pc(src)), **kw))


# --- hook: the math, on the filing that published it
footage("open", "In June twenty twenty", "v_ual_777_ld3_loading", 1.0)
add(Shot("valuation", at("Take one part of the company"), "evidence", "8k_valuation", credit=SEC_8K, start_frac=0.62,
         marks=[("Multiply what it earned", None)]))
add(Shot("number", at("Answer"), "graphic", punch=True, graphic={"component": "big_number", "props": {
    "value": 21.9, "prefix": "$", "suffix": "B", "decimals": 1, "kicker": "June 2020",
    "label": "United's price for one part of itself",
    "context": "12 × that part's 2019 earnings (EBITDA)", "source": "United Airlines 8-K, June 15, 2020"}}))
add(Shot("marketcap", at("Days before"), "graphic", graphic={"component": "big_number", "props": {
    "value": 11.5, "prefix": "$", "suffix": "B", "decimals": 1, "kicker": "June 12, 2020", "tone": "text",
    "label": "the stock market's price for every share of United",
    "context": "$39.66 a share × 290.4 million shares",
    "source": "UAL prospectus supplement (424B5), June 15, 2020"}}))
add(Shot("compare", at("One piece, priced by United"), "graphic", graphic={"component": "comparison", "props": {
    "kicker": "June 2020",
    "left": {"label": "One part of United", "value": 21.9, "prefix": "$", "suffix": "B", "decimals": 1,
             "caption": "priced by United (12× 2019 EBITDA)", "tone": "accent"},
    "right": {"label": "All of United's stock", "value": 11.5, "prefix": "$", "suffix": "B", "decimals": 1,
              "caption": "market value, June 12"},
    "verdict": "1.9× the whole company's stock",
    "source": "United 8-K and 424B5, June 2020"}}))
real("notplane", "Not a plane", "b03_ual_787_ewr_approach", lead=0.35, punch=True, focus=(0.5, 0.45))
real("notticket", "Not a ticket", "b07_checkin_lax_t7", punch=True)
add(Shot("program", at("The frequent flyer program"), "graphic", punch=True, graphic={"component": "big_number", "props": {
    "value": 100, "prefix": "", "suffix": "M+", "decimals": 0, "kicker": "MileagePlus",
    "label": "members of United's frequent flyer program",
    "source": "MileagePlus investor presentation, slide 6 (June 2020)"}}))
real("y1981", "A scheme from nineteen eighty-one", "b06_ual_dc10_1980",
     overlays=[lt("United, 1980", "Mileage Plus launched the next year")])
add(Shot("coupon", at("fly enough"), "graphic", graphic={"component": "mechanism", "props": {
    "template": "cycle", "kicker": "1981", "title": "A coupon for flying",
    "steps": ["Fly", "Earn miles", "Get a free seat"]}}))

# --- the stakes: it was asking
real("asking", "And United wasn't bragging", "b01_ual_planes_ord_2020",
     overlays=[lt("United jets parked at O'Hare", "2020", "The planes were parked")])
add(Shot("burn", at("the airline was burning"), "evidence", "q2_burn", credit=SEC_Q2,
         marks=[("about forty million dollars", None)]))
add(Shot("borrow", at("and it needed to borrow"), "evidence", "fin5b", credit=SEC_DECK, start_frac=0.8,
         marks=[("borrow billions", None)]))
add(Shot("data", at("If you had a MileagePlus account"), "graphic", graphic={"component": "document", "props": {
    "title": "MPH License: summary of key terms",
    "issuer": "MileagePlus investor presentation", "page_label": "Slide 34, June 2020",
    "lines": ["IPCO grants to MPH an exclusive, royalty-bearing, worldwide license to use intellectual property "
              "required to operate the MileagePlus program, including:",
              "Data: Customer data generated or produced as part of the MileagePlus program (e.g. member name and "
              "contact information, MileagePlus numbers, communication and promotion opt-ins, and accrual and "
              "redemption history)",
              "Domain Names: the domain names associated with the MileagePlus program",
              "Trademarks: trademarks, service marks, trade names, logos (e.g. \"MileagePlus\", \"Premier\")",
              "Software: software related to the MileagePlus Program, including the MileagePlus X Mobile App"],
    "highlight": {"line": 1, "text": "member name and contact information, MileagePlus numbers"},
    "source": "MileagePlus investor presentation, slide 34 (Ex. 99.1 to 8-K, June 15, 2020)"}},
    sync=[("highlight", None, "your name")]))

# --- the lender's seat
add(Shot("lender", at("So put yourself across the table"), "graphic", graphic={"component": "title_card", "props": {
    "kicker": "You're the lender", "title": "Why would you take that bet?"}}))
real("chase", "The first answer is in the swipe", "b08_chase_miami",
     overlays=[lt("Chase", "the bank behind the United card", "the bank behind it"),
               callout(2, "a mile, paid by a partner (United's example)", "with real money", suffix="¢", decimals=0,
                       position="right")])
add(Shot("twocents", at("In United's illustrative example"), "evidence", "twocents", credit=SEC_DECK,
         marks=[("two cents a mile", 0), ("one cent a mile", 1), ("fifty percent profit", 2)]))
add(Shot("sales", at("In twenty nineteen, selling miles"), "graphic",
         graphic={"component": "bar_chart", "props": {
             "kicker": "2019: $5.3B from selling miles", "title": "Over 70% came from partners",
             "bars": [{"label": "Partners (mostly Chase)", "value": 3.8, "highlight": True},
                      {"label": "United itself", "value": 1.5}],
             "value_prefix": "$", "value_suffix": "B", "decimals": 1,
             "source": "MileagePlus investor presentation, June 2020 (71% of cash flow from sales)"}}))
add(Shot("breakage", at("And United expected about one mile in seven"), "graphic", graphic={
    "component": "big_number", "props": {
        "value": 7, "prefix": "1 in ", "decimals": 0, "kicker": "Never spent",
        "label": "miles United expected would never be redeemed",
        "context": "about 14% (\"breakage\")", "source": "United 10-K for 2019, critical accounting estimates"}}))
real("currency", "That's not a coupon anymore", "b10_printing_currency_1929", preset="archive", trim=True, cropf=(0.06, 0.06, 0.16, 0.13), mount="full", focus=(0.5, 0.55),
     overlays=[lt("Printing money", "Bureau of Engraving and Printing, 1929")])
add(Shot("discretion", at("and kept what it called"), "evidence", "discretion", credit=SEC_DECK,
         marks=[("full discretion", 0), ("to change what the rewards", 1)]))
real("drinks", "A central bank, with a drinks cart", "b03_ual_787_narita", punch=True,
     overlays=[lt("Catering a United 787", "Tokyo Narita")])

# --- answer 2: the crash
real("answer2", "The second answer sounds wrong", "b11_scla_parked", punch=True,
     overlays=[lt("Victorville, California", "March 11, 2020")])
real("cabin", "In April and May of twenty twenty", "b13_empty_flight_pek_lax",
     overlays=[callout(-97, "miles earned flying United, April-May 2020", "ninety-seven percent", suffix="%",
                       decimals=0, tone="negative")])
add(Shot("cashflow", at("And the program's cash flow"), "graphic",
         graphic={"component": "comparison", "props": {
             "kicker": "MileagePlus net cash flow, April and May",
             "left": {"label": "2019", "value": 330, "prefix": "~$", "suffix": "M", "decimals": 0,
                      "caption": "a normal spring"},
             "right": {"label": "2020", "value": 590, "prefix": "~$", "suffix": "M", "decimals": 0,
                       "caption": "planes parked", "tone": "accent"},
             "verdict": "Up about 80%",
             "source": "MileagePlus investor presentation, slide 27 (8-K, June 15, 2020)"}}))
add(Shot("yoy", at("Cash from selling miles fell by half"), "graphic",
         sync=[("reveal", 1, "redemptions collapsed")],
         graphic={"component": "bar_chart", "props": {
             "kicker": "April-May 2020 vs. 2019", "title": "Money in fell. Money out fell further.",
             "orientation": "vertical",
             "bars": [{"label": "Cash from selling miles", "value": -48},
                      {"label": "Miles redeemed", "value": -83, "highlight": True}],
             "value_suffix": "%", "decimals": 0, "max": 100,
             "source": "MileagePlus investor presentation, slide 27 (~$870M to ~$455M; ~83% decline)"}}))
add(Shot("waterfall", at("And, honest footnote"), "graphic",
         sync=[("reveal", 1, "United itself"), ("reveal", 2, "cancelled award trips")],
         graphic={"component": "bar_chart", "props": {
             "kicker": "April-May 2020", "title": "Where the ~$590M came from",
             "bars": [{"label": "Cash from selling miles", "value": 455},
                      {"label": "United refunding cancelled awards (net)", "value": 165, "highlight": True},
                      {"label": "Net cash flow", "value": 590, "color": "text"}],
             "value_prefix": "~$", "value_suffix": "M", "decimals": 0,
             "source": "MileagePlus investor presentation, slide 27 (redemption cost ~-$165M; costs ~$10M)"}}))

# --- answer 3: history
real("history", "The third answer is history", "b05_boeing247_nasm", focus=(0.45, 0.5),
     overlays=[lt("United Air Lines Boeing 247, 1933", "Smithsonian National Air and Space Museum")])
add(Shot("recession", at("In the two thousand eight recession"), "graphic",
         sync=[("reveal", 1, "The program's fell two")],
         graphic={"component": "bar_chart", "props": {
             "kicker": "The 2008-09 recession", "title": "How far revenue fell",
             "bars": [{"label": "United", "value": -19}, {"label": "MileagePlus", "value": -2, "highlight": True}],
             "value_suffix": "%", "decimals": 0, "orientation": "vertical", "max": 20,
             "source": "MileagePlus investor presentation, June 2020"}}))

# --- the objection and the cage
real("worst", "You're almost convinced", "b15_goldman_200west", focus=(0.8, 0.35),
     overlays=[lt("Goldman Sachs, New York", "the lenders' structuring agent")])
add(Shot("fear", at("What stops United"), "graphic", graphic={"component": "title_card", "props": {
    "kicker": "The lender's fear", "title": "Move the money? Kill the program?"}}))
add(Shot("cage", at("So United built a cage"), "graphic", graphic={"component": "route_map", "props": {
    "projection": "mercator", "view": {"bbox": [-100, 12, -70, 46]}, "view_to": {"center": [-81.2, 19.4], "zoom": 14},
    "move_start_s": 1.6, "move_seconds": 2.4, "label_mode": "hubs", "draw_seconds": 1.2,
    "hubs": [{"code": "ORD", "label": "United, Chicago"}, {"code": "GCM", "label": "Cayman Islands", "size": 1.4}],
    "routes": [{"from": "ORD", "to": "GCM", "weight": 1.5}],
    "source": "Mileage Plus Intellectual Property Assets, Ltd.: a Cayman company (8-K, June 2020)"}}))
real("cayman", "set up to stand apart", "b16_georgetown_harbour", mount="print",
     overlays=[lt("Mileage Plus Intellectual Property Assets, Ltd.",
                  "a new, bankruptcy-remote Cayman company (slide 30)")])
add(Shot("swept", at("Every dollar the program took in"), "evidence", "slide_swept", credit=SEC_DECK,
         marks=[("swept, daily", None)]))
add(Shot("tripwire", at("And if United ever shut the program down"), "evidence", "slide_exit", credit=SEC_DECK,
         marks=[("shut the program down", None)]))
real("walkaway", "The airline could no longer walk away", "b07_kiosks_pvg")

# --- the payoff
add(Shot("loan", at("The banks said yes"), "graphic", sync=[("land", "right", "six point eight")],
         graphic={"component": "comparison", "props": {
             "kicker": "June 2020",
             "left": {"label": "Commitment, June 15", "value": 5.0, "prefix": "$", "suffix": "B", "decimals": 1,
                      "caption": "a term loan"},
             "right": {"label": "Raised, June 25", "value": 6.8, "prefix": "$", "suffix": "B", "decimals": 1,
                       "caption": "$3.8B of notes + a $3.0B term loan", "tone": "accent"},
             "verdict": "Borrowed against MileagePlus",
             "source": "United 8-K, June 26, 2020"}}))
real("kirby", "That July, United's new chief executive", "exec_kirby", mount="portrait", focus=(0.68, 0.5),
     overlays=[lt("Scott Kirby", "United CEO since May 2020")])
add(Shot("quote", at("told investors"), "evidence", "q2_kirby", credit=SEC_Q2,
         marks=[("the largest debt financing deal", None)]))
add(Shot("delta", at("Delta borrowed nine billion"), "graphic", graphic={"component": "big_number", "props": {
    "value": 9.0, "prefix": "$", "suffix": "B", "decimals": 1, "kicker": "September 2020", "tone": "text",
    "label": "borrowed by Delta against SkyMiles", "source": "Delta Air Lines Ex. 99.1, Sept 17, 2020"}}))
add(Shot("amex", at("noting that its cash"), "evidence", "amex", credit=SEC_DAL,
         marks=[("cash from American Express", None)]))
real("american", "American borrowed ten", "b11_lone_checkin_aa", mount="full", focus=(0.5, 0.62),
     overlays=[callout(10, "American, against AAdvantage (March 2021)", None, prefix="$", suffix="B", decimals=0)])
add(Shot("rivals", at("In about nine months"), "graphic",
         sync=[("reveal", 3, "twenty-six billion")], graphic={"component": "bar_chart", "props": {
             "kicker": "June 2020 - March 2021", "title": "Lent against frequent flyer programs",
             "bars": [{"label": "United MileagePlus", "value": 6.8}, {"label": "Delta SkyMiles", "value": 9.0},
                      {"label": "American AAdvantage", "value": 10.0},
                      {"label": "Total", "value": 25.8, "highlight": True}],
             "value_prefix": "$", "value_suffix": "B", "decimals": 1,
             "source": "Company 8-K filings and releases, 2020-2021"}}))
add(Shot("repaid", at("United paid every dollar back"), "evidence", "repaid", credit=SEC_10K,
         marks=[("paid every dollar back", None)]))
real("neverclosed", "The bank, though, never closed", "b03_ual_787_sfo_taxi")
add(Shot("owed", at("At the end of twenty twenty-five"), "graphic", graphic={"component": "big_number", "props": {
    "value": 7.8, "prefix": "$", "suffix": "B", "decimals": 1, "kicker": "December 31, 2025",
    "label": "of miles United still owes its members",
    "context": "frequent flyer deferred revenue: $7,777 million",
    "source": "United Airlines Holdings 10-K for 2025"}}))
real("seats", "A debt it can repay in seats", "b05_poster_hawaii_1949", mount="portrait", focus=(0.66, 0.5),
     overlays=[lt("Selling seats", "United Air Lines poster, 1949")])
footage("tickets", "For most of its ninety-four years", "v_midway_1956", 35.4, crop="1707:1280:(iw-1707)/2:0",
        transition="crossfade", overlays=[lt("Chicago Midway, 1956")])
footage("flying", "When the trips stopped", "v_ual_737_takeoff_pdx", 35.0)
add(Shot("endcard", round(END_WORDS + 1.2, 2), "graphic", transition="crossfade", graphic={
    "component": "title_card", "props": {"kicker": "Line Item", "title": "The Airline That Became a Bank",
                                         "subtitle": "Sources and photo credits in the description"}}))

SHOTS[0].start = 0.0  # no empty first frame
for a, b in zip(SHOTS, SHOTS[1:]):
    a.end = b.start
SHOTS[-1].end = DUR
from studio.schemas.graphics import validate_props as _vp  # noqa: E402  fail before any rendering
for _s in SHOTS:
    if _s.graphic:
        _vp(_s.graphic["component"], _s.graphic["props"])
    for _c, _p, _ph in _s.overlays:
        _vp(_c, _p)
assert all(s.end - s.start > 0.3 for s in SHOTS), [(s.id, round(s.end - s.start, 2)) for s in SHOTS if s.end - s.start <= 0.3]
_srcs = [(s.kind, s.src) for s in SHOTS if s.src]
assert len(_srcs) == len(set(_srcs)), "a picture is used twice"


# ---------------------------------------------------------------- assets

V = PUB / "v"
PAL = ["#E9DFC9", "#22344A", "#D9822B", "#6E8B74", "#1E1E1E"]


def wan_fit(src: Path, out: Path, seconds: float, offset: float = 0.0) -> Path:
    """A 3 s Wan clip to a shot of any length: trimmed if the shot is shorter, slowed (frame-blended,
    at most 2.2x) if longer, cover-fit to 1920x1080."""
    clip = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                 str(src)], capture_output=True, text=True).stdout)
    avail = max(0.5, clip - offset)
    slow = min(1.35, max(1.0, seconds / avail))
    vf = (f"trim=start={offset},setpts=(PTS-STARTPTS)*{slow:.4f},"
          "fps=30,"
          "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,"
          f"tpad=stop_mode=clone:stop_duration={max(0.0, seconds - avail * slow) + 0.2:.3f}")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-vf", vf, "-t", f"{seconds + 0.2:.3f}",
                    "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", str(out)],
                   check=True)
    return out


LUT = PUB / "house_video.cube"


def real_plate(shot: Shot) -> Path:
    """A real photo in the house look: graded (studio.treatment), then full-bleed or mounted as a print."""
    import cv2
    from studio.treatment import mount, treat
    m = MANIFEST[shot.src]
    img = cv2.imread(str(S / "real" / m["file"]))
    kind = shot.mount
    if kind == "auto":
        h, w = img.shape[:2]
        kind = "full" if (w >= 1600 and w / h >= 1.3) else "print"
    if shot.cropf:  # scan borders the trim leaves (negative edges, handwritten captions)
        h, w = img.shape[:2]
        l, tp, r, b = shot.cropf
        img = img[int(h * tp):int(h * (1 - b)), int(w * l):int(w * (1 - r))]
    img = treat(img, shot.preset, trim=shot.trim)
    if kind == "portrait":  # a tall picture: the print over its own blurred, darkened enlargement, no empty paper
        from studio.treatment import _cover
        h, w = img.shape[:2]
        bg = cv2.GaussianBlur(_cover(img, 1920, 1080), (0, 0), 38).astype(np.float32) * 0.42
        s = 1000 / h
        pic = cv2.resize(img, (round(w * s), 1000), interpolation=cv2.INTER_LANCZOS4)
        bw = 12
        x0 = int(1920 * shot.focus[0] - pic.shape[1] / 2) - bw
        y0 = 40 - bw
        sh = np.zeros((1080, 1920), np.float32)
        sh[y0:y0 + pic.shape[0] + 2 * bw, x0:x0 + pic.shape[1] + 2 * bw] = 1
        bg *= (1 - 0.55 * cv2.GaussianBlur(np.roll(sh, 14, 0), (0, 0), 20))[..., None]
        bg[y0:y0 + pic.shape[0] + 2 * bw, x0:x0 + pic.shape[1] + 2 * bw] = (246, 240, 228)
        bg[y0 + bw:y0 + bw + pic.shape[0], x0 + bw:x0 + bw + pic.shape[1]] = pic
        plate = np.clip(bg, 0, 255).astype(np.uint8)
    else:
        plate = mount(img, kind, focus=shot.focus)
    out = PUB / "plates" / f"{shot.id}.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), plate, [cv2.IMWRITE_JPEG_QUALITY, 95])
    return out, kind


def footage_fit(shot: Shot, out: Path, seconds: float) -> Path:
    """A window of a real clip, cover-fit to 1920x1080 at 30 fps, in the house look (the treatment LUT)."""
    from studio.treatment import ffmpeg_filter
    m = MANIFEST[shot.src]
    pre = f"crop={shot.crop}," if shot.crop else ""
    vf = (pre + "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30,"
          + ffmpeg_filter(LUT, "video") + f",tpad=stop_mode=clone:stop_duration=0.5")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{shot.offset:.3f}", "-i", str(S / "real" / m["file"]),
                    "-vf", vf, "-t", f"{seconds + 0.2:.3f}", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
                    "-pix_fmt", "yuv420p", str(out)], check=True)
    return out


def make_asset(shot: Shot) -> str:
    from studio.editorial.filing import FilingCapture, render_filing_shot, settle_fraction
    from studio.parallax import render_parallax
    d = shot.end - shot.start
    out = V / f"{shot.id}.mp4"
    stamp = out.with_suffix(".json")
    key = json.dumps({"d": round(d, 3), "kind": shot.kind, "src": shot.src, "offset": shot.offset,
                      "marks": shot.marks, "dir": shot.direction, "sf": shot.start_frac, "v": 4, "mount": shot.mount,
                      "focus": shot.focus, "preset": shot.preset, "trim": shot.trim, "crop": shot.crop,
                      "boxes": shot.boxes}, default=str)
    if out.exists() and stamp.exists() and stamp.read_text() == key:
        return shot.id  # unchanged since the last build
    if shot.kind == "real":
        plate, kind = real_plate(shot)
        push = min(0.10, 0.018 * d) if kind in ("full", "portrait") else min(0.05, 0.010 * d)
        render_parallax(plate, out, seconds=d + 0.2, fps=FPS, strength=0.0, zoom=(1.0, 1.0 + push),
                        depth=np.ones((1080, 1920), np.float32))
    elif shot.kind == "footage":
        footage_fit(shot, out, d)
    elif shot.kind == "wan":
        wan_fit(S / "motion" / f"{shot.src}.mp4", out, d, shot.offset)
    elif shot.kind == "still":
        render_parallax(S / "fin" / f"{shot.src}.jpg", out, seconds=d + 0.2, fps=FPS, direction=shot.direction,
                        strength=0.03, zoom=(1.04, 1.12))
    elif shot.kind == "print":
        render_parallax(S / "plates" / f"{shot.src}.jpg", out, seconds=d + 0.2, fps=FPS, strength=0.0,
                        zoom=(1.0, 1.06), depth=np.ones((1080, 1920), np.float32))
    elif shot.kind == "evidence":
        meta = json.loads((S / "evid" / f"{shot.src}.cap.json").read_text())
        cap = FilingCapture(image=Path(meta["image"]), scale=meta["scale"], rects=[tuple(r) for r in meta["rects"]],
                            meta={"boxes": meta.get("boxes") if shot.boxes else None})
        marks = []
        n = len(cap.rects)
        counts = meta.get("counts") or [n]
        for phrase, rr in shot.marks:
            t0 = word_t(phrase, shot.start) - shot.start
            t1 = word_end(phrase, shot.start) - shot.start
            if isinstance(rr, int):  # the k-th quoted phrase on the page
                r0 = sum(counts[:rr]); r1 = r0 + counts[rr]
            else:
                r0, r1 = rr if rr else (0, n)
            marks.append((r0, r1, max(0.15, t0 - 0.1), max(0.35, t1 - t0)))
        # land the push early enough that the marked line is read still for 2 s (cut QC: document_hold)
        sec = d + 0.2
        push = (0.0, max(0.35, min(settle_fraction(sec, marks), (sec - 2.2) / sec)))
        render_filing_shot(cap, out, seconds=sec, fps=FPS, marks=marks, start_frac=shot.start_frac, push=push)
    else:
        return shot.id
    stamp.write_text(key)
    return shot.id



def captures():
    """Find each quote on its page once (cached): the HTML filings in the browser, the slides by OCR."""
    from studio.editorial.filing import capture_filing, capture_image
    E = S / "evid"; E.mkdir(exist_ok=True)
    jobs = {
        "q2_burn": ("html", "q2_2020.htm", ["averaged $40 million a day"]),
        "8k_valuation": ("html", "tm2022354d3_8k.htm", ["Multiplying MPH 2019 EBITDA by a factor of 12 equates to "
                                                        "a MileagePlus valuation of approximately $21.9 billion."]),
        "repaid": ("html", "ual-20251231.htm", ["all indebtedness secured by the MileagePlus assets have been fully repaid"]),
        "slide_swept": ("img", "slide031.jpg", ["swept daily into a segregated collection account"]),
        "slide_exit": ("img", "slide033.jpg", ["Exit, termination or cancellation of the MileagePlus program"]),
        "fin5b": ("img", "slide006.jpg", ["United intends to execute a $5.0B strategic financing for MPH"]),
        "discretion": ("img", "slide023.jpg", ["MPH has full discretion to use various levers to change both the",
                                               "awards offered to program members and the value of these awards"]),
        "twocents": ("img", "slide011.jpg", ["at $0.02 per mile", "United for $0.01 per mile", "or $150 for a 50% profit"]),
        "q2_kirby": ("html", "q2_2020.htm", ["largest debt financing deal in aviation history"]),
        "amex": ("html", "dal_8k_0914.htm", ["cash received from sales to American Express declined by less than 5% "
                                             "year over year to $1.9 billion"]),
    }
    for name, (kind, f, phrases) in jobs.items():
        cj = E / f"{name}.cap.json"
        if cj.exists():
            continue
        rects, counts, cap = [], [], None
        for ph in phrases:
            cap = (capture_filing if kind == "html" else capture_image)(S / "sec" / f, ph, E, name=name)
            rects += cap.rects; counts.append(len(cap.rects))
        cj.write_text(json.dumps({"image": str(cap.image), "scale": cap.scale, "rects": rects, "phrases": phrases,
                                  "counts": counts,
                                  "file": f, "boxes": cap.meta.get("boxes")}))


# ---------------------------------------------------------------- sound: score, drop-outs, hits

def sound() -> Path:
    from studio.audio import SfxPlacement, mix
    from studio.music import MOODS, ActScore, BeatIntensity, Button, Dropout, ScorePlan, _fit_bars, render_score
    from studio.schemas.channel import ChannelBible
    from studio.sound import synth_sfx
    A = PUB / "a"; A.mkdir(parents=True, exist_ok=True)
    s = {x.id: x for x in SHOTS}
    acts = [("hook", "tense", 0.0, s["asking"].start, 0.55, 0.65),
            ("stakes", "tense", s["asking"].start, s["chase"].start, 0.4, 0.55),
            ("swipe", "drive", s["chase"].start, s["answer2"].start, 0.45, 0.6),
            ("crash", "curious", s["answer2"].start, s["worst"].start, 0.4, 0.6),
            ("cage", "reveal", s["worst"].start, s["loan"].start, 0.5, 0.7),
            ("payoff", "resolve", s["loan"].start, DUR - 1.0, 0.6, 0.4)]
    plan = ScorePlan(duration=DUR)
    for name, mood, a, b, v0, v1 in acts:
        bpm, bars = _fit_bars(a, b - a, MOODS[mood]["bpm"])
        plan.acts.append(ActScore(name, mood, a, b, bpm, bars, Button(name, b, b, "cadence", "act end")))
        plan.intensity.append(BeatIntensity(name, a, b, v0, v1))
    # the music steps out just before the lines that should land in the clear
    for ph in ("about twenty-two billion", "The frequent flyer program", "It was asking", "It went up",
               "So United built a cage", "The bank, though"):
        t = word_t(ph, 0)
        plan.dropouts.append(Dropout(t - 0.9, t, ph, "let the line land"))
    bible = ChannelBible.model_validate_json(Path("fixtures/channel_business.json").read_text())
    music = [(p, t0, -13.0) for p, t0, _ in render_score(plan, A / "score", bible)]
    hits = [("hit", word_t("about twenty-two billion", 0), -11), ("whoosh", s["compare"].start - 0.25, -18),
            ("sub_drop", s["asking"].start, -12), ("riser", word_t("It went up", 0) - 1.6, -18),
            ("hit", word_t("It went up", 0), -10), ("whoosh", s["cage"].start + 1.4, -18),
            ("hit", word_t("shut the program down", s["tripwire"].start), -13),
            ("riser", s["loan"].start - 1.5, -18), ("hit", word_t("six point eight", s["loan"].start), -10),
            ("sub_drop", s["endcard"].start, -14)]
    sfx = [SfxPlacement(synth_sfx(k, A / f"sfx_{i}_{k}.wav", seed=i), round(t, 3), g) for i, (k, t, g) in enumerate(hits)]
    room = synth_sfx("room_tone", A / "room.wav")
    return mix(VO, A / "mix.wav", music=music, sfx=sfx, duration=DUR, room_tone=(room, -40.0),
               duck={"threshold": 0.025, "ratio": 10.0, "attack": 15.0, "release": 350.0})


# ---------------------------------------------------------------- captions, ledger, plan

def captions():
    """Captions read the way a viewer reads, with numerals ("$22 billion"), timed by the spoken script:
    script_display.txt has the same sentences as script.txt, so each display sentence takes its spoken
    sentence's span and is broken into short lines timed in proportion to their length."""
    from studio.schemas.render_plan import RenderCaption
    sent = lambda t: [x.strip() for x in re.split(r"(?<=[.?!])\s+", t.strip()) if x.strip()]
    spoken, shown = sent((HERE / "script.txt").read_text()), sent((HERE / "script_display.txt").read_text())
    assert len(spoken) == len(shown), (len(spoken), len(shown))
    toks = [t for x in spoken for t in x.split()]
    a, b = [norm(t) for t in toks], [norm(w) for w, *_ in WORDS]
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    times = [None] * len(toks)
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            times[blk.a + k] = (WORDS[blk.b + k][1], WORDS[blk.b + k][2])
    for i in range(len(times)):  # unmatched tokens (numbers the TTS split) borrow their neighbours' times
        if times[i] is None:
            prev = times[i - 1] if i else (0.0, 0.0)
            times[i] = (prev[1], prev[1] + 0.2)
    f = lambda t: int(round(t * FPS))
    from studio.captions import time_display_words
    from studio.schemas.render_plan import RenderCaptionWord
    caps, k = [], 0
    for sp, sh in zip(spoken, shown):
        n = len(sp.split())
        said = [(tok, *times[k + i]) for i, tok in enumerate(sp.split())]; k += n
        timed = time_display_words(sh.split(), said)
        lines, cur = [], []
        for w in timed:  # short lines for big captions: at most 5 words, break after punctuation
            cur.append(w)
            if len(cur) >= 5 or (w[0][-1] in ",.?!;:" and len(cur) >= 2):
                lines.append(cur); cur = []
        if cur:
            if lines and len(cur) == 1 and len(lines[-1]) < 6:
                lines[-1] += cur
            else:
                lines.append(cur)
        fast = []  # a line read faster than 21 characters a second splits in two
        for x in lines:
            cps = len(" ".join(w for w, *_ in x)) / max(0.2, x[-1][2] + 0.15 - x[0][1])
            if cps > 21 and len(x) >= 3:
                half = (len(x) + 1) // 2  # (not k: k is the token cursor of the sentence loop)
                fast += [x[:half], x[half:]]
            else:
                fast.append(x)
        lines = fast
        for x in lines:
            caps.append(RenderCaption(start_frame=f(x[0][1]), end_frame=f(x[-1][2] + 0.15), text=" ".join(w for w, *_ in x),
                                      words=[RenderCaptionWord(text=w, start_frame=f(a0), end_frame=max(f(a0) + 1, f(a1)))
                                             for w, a0, a1 in x]))
    for x, y in zip(caps, caps[1:]):
        x.end_frame = min(x.end_frame, y.start_frame)
    return caps


def ledger():
    from studio.db import connect
    from studio.ledger import RightsLedger
    from studio.schemas.ledger import LedgerEntry, LicenseType
    db = S / "ledger.db"
    db.unlink(missing_ok=True)
    conn = connect(db); led = RightsLedger(conn)
    sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
    sources = json.loads((HERE / "sources.json").read_text())
    used = {}
    for sh in SHOTS:
        used.setdefault((sh.kind, sh.src), []).append(sh.id)
    for (kind, src), ids in used.items():
        if kind in ("wan", "still"):
            path = S / ("motion" if kind == "wan" else "fin") / f"{src}.{'mp4' if kind == 'wan' else 'jpg'}"
            led.add(LedgerEntry(id=f"ep01-{kind}-{src}", video_id="ep01", beat_id=",".join(ids), asset_uri=str(path),
                                source_name="studio", license_type=LicenseType.generated,
                                license_detail=("Seedream 5.5 still via OpenRouter; " +
                                                ("animated with Wan 2.2 TI2V-5B (Apache-2.0) on our own RunPod endpoint"
                                                 if kind == "wan" else "paint finish and depth parallax")),
                                content_sha256=sha(path), notes="illustrative: no real people, brands or events"))
        elif kind == "evidence":
            meta = sources["evidence"][src]
            img = json.loads((S / "evid" / f"{src}.cap.json").read_text())["image"]
            led.add(LedgerEntry(id=f"ep01-ev-{src}", video_id="ep01", beat_id=",".join(ids), asset_uri=img,
                                source_url=meta["url"], source_name="SEC EDGAR", license_type=LicenseType.fair_use_commentary,
                                license_detail=meta["rights"], attribution_text=meta["credit"], verified=True,
                                provider="sec", content_sha256=sha(img), commentary_use=True,
                                restrictions=["shown in editorial context; trademarks appear as filed"],
                                notes="page shown as filed; the only change is a highlighter mark on the quoted words"))
        elif kind in ("real", "footage"):
            m = MANIFEST[src]
            path = S / "real" / m["file"]
            lt_ = {"cc_by": LicenseType.cc_by, "cc_by_sa": LicenseType.cc_by_sa, "cc0": LicenseType.cc0}.get(
                m["licence_type"], LicenseType.public_domain)
            led.add(LedgerEntry(id=f"ep01-{kind}-{src}", video_id="ep01", beat_id=",".join(ids), asset_uri=str(path),
                                source_url=m["source_url"], source_name="Wikimedia Commons" if "wikimedia" in m["source_url"]
                                else "Library of Congress", license_type=lt_, license_detail=m["licence"],
                                attribution_text=m["attribution"], creator=m["author"], license_url=m.get("licence_url"),
                                verified=True, provider="wikimedia" if "wikimedia" in m["source_url"] else "loc",
                                license_status="lead" if m["licence"].startswith("No known") else "confirmed",
                                restrictions=list(m.get("restrictions") or []) + (["share-alike: the graded still is "
                                                                                   "offered under the same licence"]
                                                                                  if m.get("share_alike") else []),
                                clip_seconds_used=None, content_sha256=sha(path),
                                notes=("graded with the house LUT/grade and cropped; " + m["shows"])[:500],
                                review_note=("Library of Congress rights advisory: confirm before publishing"
                                             if m["licence"].startswith("No known") else None)))
        elif kind == "print":
            for k, meta in sources["posters"].items():
                led.add(LedgerEntry(id=f"ep01-loc-{k}", video_id="ep01", beat_id=",".join(ids),
                                    asset_uri=str(S / "posters" / f"{k}.jpg"), source_url=meta["loc_item"],
                                    source_name="Library of Congress, Prints & Photographs Division",
                                    license_type=LicenseType.public_domain,
                                    license_detail="No known restrictions on publication.",
                                    attribution_text=f"{meta['title']} ({meta['date']}). Library of Congress",
                                    verified=True, provider="loc", provider_asset_id=meta["call_number"],
                                    restrictions=["trademark: United Air Lines marks in editorial context only"],
                                    content_sha256=sha(S / "posters" / f"{k}.jpg"), notes="shown unaltered as mounted prints"))
    for g in (x for x in SHOTS if x.kind == "graphic"):
        led.add(LedgerEntry(id=f"ep01-gfx-{g.id}", video_id="ep01", beat_id=g.id, asset_uri=f"graphic:{g.graphic['component']}",
                            source_name="studio", license_type=LicenseType.owned,
                            license_detail="rendered by the studio from figures in the cited filings"
                            + ("; map geometry Natural Earth (public domain), airports OurAirports (public domain)"
                               if g.graphic["component"] == "route_map" else ""),
                            notes=g.graphic["props"].get("source") or ""))
    for p in sorted((PUB / "a").glob("*.wav")) + sorted((PUB / "a" / "score").glob("*.wav")):
        led.add(LedgerEntry(id=f"ep01-audio-{p.stem}", video_id="ep01", beat_id="audio", asset_uri=str(p),
                            source_name="studio", license_type=LicenseType.owned,
                            license_detail="synthesized by the studio (score engine / sfx synth)"))
    led.add(LedgerEntry(id="ep01-vo", video_id="ep01", beat_id="audio", asset_uri=str(VO), source_name="Fish Audio",
                        license_type=LicenseType.generated, license_detail="Fish Audio s3 TTS, commercial use per plan",
                        content_sha256=sha(VO)))
    conn.commit()
    return led


def credits() -> str:
    """The description's sources and photo credits: every filing quoted and every real picture, in order of
    appearance, with the attribution its licence asks for."""
    sources = json.loads((HERE / "sources.json").read_text())
    docs, pics, seen = [], [], set()
    for s in SHOTS:
        if s.kind == "evidence" and s.src not in seen:
            seen.add(s.src); e = sources["evidence"][s.src]
            docs.append(f"- {e['credit']}: {e['url']}")
        elif s.kind in ("real", "footage") and s.src not in seen:
            seen.add(s.src); m = MANIFEST[s.src]
            pics.append(f"- {int(s.start // 60)}:{int(s.start % 60):02d} {m['shows']}. {m['attribution']}. Source: {m['source_url']}"
                        + (" (graded and cropped; this adaptation is offered under the same licence)" if m.get("share_alike")
                           else " (graded and cropped)"))
    graphics = sorted({(s.graphic["props"].get("source") or "") for s in SHOTS if s.graphic} - {""})
    return "\n".join(["SOURCES (filings shown as filed)", *docs, "", "CHART SOURCES", *[f"- {g}" for g in graphics], "",
                      "PHOTOS AND FOOTAGE", *pics, "",
                      "Maps: Natural Earth and OurAirports (public domain). Narration, music, sound and graphics: Line Item.",
                      "No AI-generated pictures appear in this video."]) + "\n"


def share():
    tot = {}
    for s in SHOTS:
        k = {"wan": "generated", "still": "generated", "real": "real photo", "footage": "real footage",
             "evidence": "documents", "graphic": "graphics"}.get(s.kind, "archive")
        tot[k] = tot.get(k, 0) + (s.end - s.start)
    return {k: f"{v / DUR:.0%}" for k, v in tot.items()}


def plan(caps):
    from studio.schemas.channel import ChannelBible, Palette
    from studio.schemas.graphics import validate_props
    from studio.schemas.render_plan import RenderAudio, RenderBeat, RenderPlan
    f = lambda t: int(round(t * FPS))
    bible = ChannelBible.model_validate_json(Path("fixtures/channel_business.json").read_text())
    pal = Palette(background="#E9DFC9", surface="#DED2B8", text="#22344A", muted="#5E6A72", accent="#D9822B",
                  accent_2="#6E8B74", negative="#A63D2F")
    beats = []
    for s in SHOTS:
        common = dict(id=s.id, start_frame=f(s.start), duration_frames=f(s.end) - f(s.start),
                      transition_in=s.transition, credit=s.credit)
        if s.kind == "graphic":
            props = validate_props(s.graphic["component"], s.graphic["props"])
            graphic = s.graphic
            if s.graphic["component"] in ("big_number", "comparison", "bar_chart"):
                # evidence first: a frame never shows a number nobody said (no count-up through false values)
                graphic = {**graphic, "props": {"count": "pop", **graphic["props"]}}
            if s.graphic["component"] == "mechanism":  # Manim draws the diagram into a transparent clip
                from studio.mechanism.render import render_mechanism, theme_from
                clip = render_mechanism(props, theme_from(bible, pal, bible.typography), s.end - s.start,
                                        PUB / "mech", delay=0.25, fps=FPS)
                graphic = {**s.graphic, "props": {**s.graphic["props"], "clip": clip.relative_to(PUB).as_posix()}}
            from studio.schemas.render_plan import RenderSync
            sync = [RenderSync(frame=max(0, f(word_t(ph, s.start) - s.start)), event=e, target=str(t))
                    for e, t, ph in s.sync]
            beats.append(RenderBeat(kind="graphic", graphic=graphic, sync=sync, **common))
        else:
            from studio.schemas.render_plan import RenderGraphicOverlay
            ov = []
            for comp, props, ph in s.overlays:
                st = max(0, f(word_t(ph, s.start) - s.start - 0.1)) if ph else 6
                ov.append(RenderGraphicOverlay(component=comp, props=validate_props(comp, props), start_frame=st,
                                               duration_frames=max(30, f(s.end) - f(s.start) - st - 2)))
            beats.append(RenderBeat(kind="video", src=f"v/{s.id}.mp4", graphic_overlays=ov, **common))
    bible = ChannelBible.model_validate_json(Path("fixtures/channel_business.json").read_text())
    pal = Palette(background="#E9DFC9", surface="#DED2B8", text="#22344A", muted="#5E6A72", accent="#D9822B",
                  accent_2="#6E8B74", negative="#A63D2F")
    return RenderPlan(video_id="ep01", fps=FPS, duration_frames=f(DUR), palette=pal, typography=bible.typography,
                      beats=beats, captions=caps, burn_in_captions=True, caption_style="word_highlight", caption_preset="documentary",
                      audio=[RenderAudio(src="a/mix.wav")])


def master(src: Path, out: Path, lufs: float = -14.0, tp: float = -1.5, fade: float = 1.5) -> Path:
    """Two-pass EBU R128 loudness normalisation of the delivered file (video stream copied), with the
    last `fade` seconds faded to silence so the film ends on a decay, not a cut."""
    probe = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(src), "-af",
                            f"loudnorm=I={lufs}:TP={tp}:LRA=11:print_format=json", "-f", "null", "-"],
                           capture_output=True, text=True).stderr
    m = json.loads(probe[probe.rindex("{"):probe.rindex("}") + 1])
    af = (f"loudnorm=I={lufs}:TP={tp}:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
          f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                str(src)], capture_output=True, text=True).stdout)
    af += f",afade=t=out:st={dur - fade:.3f}:d={fade}"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-c:v", "copy", "-af", af, "-ar", "48000",
                    "-c:a", "aac", "-b:a", "256k", str(out)], check=True)
    return out


if __name__ == "__main__":
    V.mkdir(parents=True, exist_ok=True)
    from studio.treatment import PRESETS
    PRESETS["video"].write_cube(LUT)
    captures()
    with ProcessPoolExecutor(4) as ex:
        print(list(ex.map(make_asset, SHOTS)))
    sound()
    caps = captions()
    rp = plan(caps)
    pp = S / "plan.json"; pp.write_text(rp.model_dump_json(indent=1))
    shutil.copytree(Path("renderer/public/fonts"), PUB / "fonts", dirs_exist_ok=True)
    shutil.copytree(Path("renderer/public/geo"), PUB / "geo", dirs_exist_ok=True)
    ledger()
    from studio.render import render, srt
    (S / "ep01.srt").write_text(srt(caps, FPS))
    (S / "credits.txt").write_text(credits())
    print(json.dumps({"duration": DUR, "shots": len(SHOTS), "share": share()}, indent=1))
    for s in SHOTS:
        print(f"{s.start:7.2f} {s.end - s.start:5.2f}  {s.kind:9s} {s.id}")
    if "--render" in sys.argv:
        final = master(render(rp, S / "ep01_raw.mp4", public_dir=PUB, plan_path=pp), S / "ep01.mp4")
        from studio.editorial.cut_qc import check_cut
        kinds = {s.id: "punch" if s.punch else s.kind for s in SHOTS}
        findings = check_cut(pp, final, PUB / "a" / "mix.wav", kinds, words_json=S / "words_paced.json")
        for f in findings:
            print(f"QC {f.check:12s} {f.at:6.1f}s  {f.detail}  -> {f.fix}")
        print(final, "QC clean" if not findings else f"{len(findings)} QC findings")
    elif "--preview" in sys.argv:  # half resolution, for review passes
        print(render(rp, S / "ep01_preview.mp4", public_dir=PUB, plan_path=pp, scale=0.5))
