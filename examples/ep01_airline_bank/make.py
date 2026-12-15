"""Episode 01, "The Airline That Became a Bank": the whole edit from one file, every cut anchored to a
spoken phrase rather than a typed timestamp, so a re-voiced line moves its pictures with it.

    PYTHONPATH=. python examples/ep01_airline_bank/make.py <work> [--render]

<work> holds:
  vo.wav, words.json      the narration (Fish) and its word timings
  fin/*.jpg               the paint-finished generated stills
  motion/*.mp4            Wan 2.2 image-to-video clips made from those stills (self-hosted)
  sec/*                   saved copies of the SEC filings and the investor-presentation slide images
  plates/triptych.jpg ... mounted prints of the Library of Congress posters (from the v31 build)

Picture sources, by share of running time, are printed at the end with the rights ledger written to
<work>/ledger.db. Evidence (filings, slides, charts from filed numbers, real maps, archive posters) is
the spine; generated scenes are the connective tissue between pieces of evidence, never the proof.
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

PAUSES = [("About twenty-two billion", 0.55), ("It was a frequent flyer program", 0.45), ("The trip", 0.35),
          ("A coupon", 0.4), ("It went up", 0.7), ("The miles", 0.5), ("In return", 0.4)]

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
    kind: str                      # wan | still | print | evidence | graphic
    src: str | None = None         # asset name
    graphic: dict | None = None
    marks: list = field(default_factory=list)   # evidence: [(phrase, rect range)] highlights timed to words
    credit: str | None = None
    transition: str = "hard_cut"
    offset: float = 0.0            # wan: seconds into the clip to start
    direction: str = "right"
    start_frac: float = 1.0        # evidence: how much of the page the push starts on (1 = all of it)
    sync: list = field(default_factory=list)    # graphics: [(event, target, phrase)] animation moments on words
    punch: bool = False            # a rhythm beat read at a glance (cut QC allows it to be brief)
    end: float = 0.0


SEC_8K = "United Airlines Holdings 8-K, filed June 15, 2020 (SEC EDGAR)"
SEC_DECK = "MileagePlus investor presentation, Ex. 99.1 to 8-K, June 15, 2020 (SEC EDGAR)"
SEC_Q2 = "United Airlines Q2 2020 earnings release, Ex. 99.1 to 8-K, July 21, 2020 (SEC EDGAR)"
SEC_10K = "United Airlines Holdings 10-K for 2025, filed Feb 12, 2026 (SEC EDGAR)"
LOC = "Posters: United Air Lines, 1945-1960. Library of Congress"

SHOTS: list[Shot] = []
add = SHOTS.append

# --- hook: the number first, on the filing that published it
add(Shot("valuation", at("In June twenty twenty"), "evidence", "8k_valuation", credit=SEC_8K, start_frac=0.62,
         marks=[("put a price on one piece", None)]))
add(Shot("number", at("About twenty-two billion"), "graphic", graphic={"component": "big_number", "props": {
    "value": 21.9, "from": 21.9, "prefix": "$", "suffix": "B", "decimals": 1, "kicker": "June 2020",
    "label": "United's own price for one piece of itself",
    "context": "12 × that piece's 2019 earnings (EBITDA)", "source": "United Airlines 8-K, June 15, 2020"}},
    punch=True))
add(Shot("marketcap", at("As United made that number public"), "graphic", graphic={"component": "big_number", "props": {
    "value": 11.5, "from": 11.5, "prefix": "$", "suffix": "B", "decimals": 1, "kicker": "June 12, 2020",
    "label": "the stock market's price for all of United",
    "context": "$39.66 a share × 290.4 million shares",
    "source": "UAL prospectus supplement (424B5), June 15, 2020"}}))
add(Shot("compare", at("about eleven and a half billion"), "graphic", graphic={"component": "comparison", "props": {
    "kicker": "June 2020",
    "left": {"label": "One piece of United", "value": 21.9, "prefix": "$", "suffix": "B", "decimals": 1,
             "caption": "United's own valuation (12× 2019 EBITDA)", "tone": "accent"},
    "right": {"label": "All of United's shares", "value": 11.5, "prefix": "$", "suffix": "B", "decimals": 1,
              "caption": "market value, June 12"},
    "verdict": "1.9× the stock market value of the whole company",
    "source": "United 8-K and 424B5, June 2020"}}))
add(Shot("notplane", at("Not a plane"), "wan", "takeoff", offset=0.6))
add(Shot("notroute", at("Not a route"), "graphic", punch=True, graphic={"component": "route_map", "props": {
    "projection": "albers", "view": "conus", "label_mode": "none", "draw_seconds": 0.45,
    "hubs": [{"code": c} for c in ("ORD", "DEN", "IAH", "EWR", "SFO", "IAD", "LAX")],
    "routes": [{"from": a, "to": b, "delay_s": 0.05 * k} for k, (a, b) in enumerate(
        [("ORD", "LGA"), ("DEN", "SEA"), ("SFO", "EWR"), ("IAH", "ORD"), ("LAX", "IAD"), ("DEN", "IAH"),
         ("ORD", "SFO"), ("EWR", "MCO")])]}}))
add(Shot("program", at("It was a frequent flyer program"), "still", "card", transition="crossfade", direction="left"))

# --- history: what United sold for 55 years, then the coupon
add(Shot("airmail", at("Since its first mail flight"), "wan", "airmail", transition="crossfade"))
add(Shot("posters", at("United had mostly sold one thing"), "print", "triptych", credit=LOC))
add(Shot("counter", at("Then, in nineteen eighty-one"), "wan", "counter"))
add(Shot("y1981", at("American Airlines launched"), "graphic", graphic={"component": "timeline", "props": {
    "kicker": "1981", "title": "The loyalty race",
    "events": [{"date": "May 1, 1981", "label": "American launches AAdvantage"},
               {"date": "Days later", "label": "United launches Mileage Plus"},
               {"date": "1981", "label": "Delta's program follows"}],
    "highlight_index": 1}}))
add(Shot("coupon", at("Fly, earn miles"), "graphic", graphic={"component": "mechanism", "props": {
    "template": "cycle", "kicker": "1981", "title": "A coupon for flying",
    "steps": ["Fly", "Earn miles", "Get a free seat"]}}))

# --- the banks: the mechanism, on United's own slide
add(Shot("bankhall", at("Then the banks showed up"), "wan", "bankhall"))
add(Shot("swipe", at("Every time a Chase card"), "wan", "swipe"))
add(Shot("chasebuys", at("Chase has to buy those miles"), "graphic", graphic={"component": "mechanism", "props": {
    "template": "flow", "kicker": "Every swipe", "title": "Who pays for your miles",
    "nodes": [{"id": "you", "label": "You", "value": "spend $100"}, {"id": "chase", "label": "Chase",
              "value": "buys miles"}, {"id": "ua", "label": "United", "value": "gets cash"}],
    "edges": [{"from": "you", "to": "chase", "label": "card swipe"},
              {"from": "chase", "to": "ua", "label": "real money", "weight": 2.0}]}}))
add(Shot("twocents", at("In one example United showed lenders"), "evidence", "slide_2c1c", credit=SEC_DECK,
         marks=[("two cents a mile", (0, 1)), ("about one cent", (1, 2))]))
add(Shot("sales", at("In twenty nineteen, United sold"), "graphic",
         sync=[("reveal", 1, "five point three"), ("reveal", 0, "More than seventy percent")], graphic={"component": "bar_chart", "props": {
    "kicker": "2019", "title": "Cash from selling miles: $5.3 billion",
    "bars": [{"label": "Partners (mostly Chase)", "value": 3.8, "highlight": True},
             {"label": "United itself", "value": 1.5}],
    "value_prefix": "$", "value_suffix": "B", "decimals": 1,
    "source": "MileagePlus investor presentation, June 2020"}}))
add(Shot("breakage", at("And United expected about one mile in seven"), "graphic", graphic={
    "component": "big_number", "props": {
        "value": 14, "suffix": "%", "decimals": 0, "kicker": "Never spent",
        "label": "of miles United expected would never be redeemed",
        "source": "United 10-K for 2019, critical accounting estimates"}}))
add(Shot("vault", at("United was printing its own currency"), "wan", "vault"))

# --- spring 2020: the airline stops, the currency does not
add(Shot("terminal", at("Then came the spring"), "wan", "terminal", transition="crossfade"))
add(Shot("parked", at("The planes were parked"), "wan", "airfield"))
add(Shot("burn", at("United was burning through"), "evidence", "q2_burn", credit=SEC_Q2,
         marks=[("about forty million dollars of cash a day", None)]))
add(Shot("covid", at("In April and May"), "evidence", "slide_covid", credit=SEC_DECK,
         marks=[("ninety-seven percent", (0, 1))]))
add(Shot("cashflow", at("And the program's cash flow"), "graphic",
         sync=[("land", "left", "cash flow"), ("land", "right", "It went up")], graphic={"component": "comparison", "props": {
    "kicker": "MileagePlus net cash flow, April and May",
    "left": {"label": "2019", "value": 330, "prefix": "~$", "suffix": "M", "decimals": 0, "caption": "a normal spring"},
    "right": {"label": "2020", "value": 590, "prefix": "~$", "suffix": "M", "decimals": 0,
              "caption": "planes parked", "tone": "accent"},
    "verdict": "Up about 80%",
    "source": "MileagePlus investor presentation, slide 27 (8-K, June 15, 2020)"}}))
add(Shot("covid_b", at("Cash from selling miles fell by half"), "evidence", "slide_covid_b", credit=SEC_DECK,
         marks=[("almost no one was cashing", (0, 1)), ("cancelled award trips", (1, 2))]))

# --- the pitch: a recession test, a Cayman box, a daily sweep, a tripwire
add(Shot("recession", at("In the two thousand eight recession"), "graphic",
         sync=[("reveal", 0, "fell nineteen"), ("reveal", 1, "The program's fell two")], graphic={"component": "bar_chart", "props": {
    "kicker": "The 2008-09 recession", "title": "How far revenue fell",
    "bars": [{"label": "United", "value": 19}, {"label": "MileagePlus", "value": 2, "highlight": True}],
    "value_prefix": "-", "value_suffix": "%", "decimals": 0, "orientation": "vertical", "max": 20,
    "source": "MileagePlus investor presentation, June 2020"}}))
add(Shot("strange", at("So United offered lenders something strange"), "evidence", "slide_first", credit=SEC_DECK,
         start_frac=0.7, marks=[("something strange", None)]))
add(Shot("themiles", at("The miles"), "wan", "vault", offset=1.2))
add(Shot("cayman_map", at("It moved the MileagePlus brand"), "graphic", graphic={"component": "route_map", "props": {
    "projection": "mercator", "view": {"bbox": [-100, 12, -70, 46]}, "view_to": {"center": [-81.2, 19.4], "zoom": 14},
    "move_start_s": 2.2, "move_seconds": 2.6, "label_mode": "hubs", "draw_seconds": 1.4,
    "hubs": [{"code": "ORD", "label": "United, Chicago"}, {"code": "GCM", "label": "Cayman Islands", "size": 1.4}],
    "routes": [{"from": "ORD", "to": "GCM", "weight": 1.5}],
    "source": "Mileage Plus Intellectual Property Assets, Ltd.: a Cayman company (8-K, June 2020)"}}))
add(Shot("swept", at("Every dollar partners paid"), "evidence", "slide_swept", credit=SEC_DECK,
         marks=[("swept, daily", None)]))
add(Shot("tripwire", at("And if United ever shut the program down"), "evidence", "slide_exit", credit=SEC_DECK,
         marks=[("shut the program down", None)]))
add(Shot("walkaway", at("United could not walk away"), "still", "card"))

# --- the payoff
add(Shot("loan", at("In return"), "graphic", graphic={"component": "big_number", "props": {
    "value": 6.8, "prefix": "$", "suffix": "B", "decimals": 1, "kicker": "June 2020",
    "label": "borrowed against MileagePlus", "context": "$3.8B of notes + a $3.0B term loan",
    "source": "United 8-K, June 26, 2020"}}))
add(Shot("rivals", at("Delta followed"), "graphic",
         sync=[("reveal", 0, "Delta followed"), ("reveal", 1, "with nine billion"), ("reveal", 2, "American, ten")], graphic={"component": "bar_chart", "props": {
    "kicker": "June 2020 - March 2021", "title": "Borrowed against frequent flyer programs",
    "bars": [{"label": "United MileagePlus", "value": 6.8, "highlight": True}, {"label": "Delta SkyMiles", "value": 9.0},
             {"label": "American AAdvantage", "value": 10.0}],
    "value_prefix": "$", "value_suffix": "B", "decimals": 1,
    "source": "Company 8-K filings, 2020-2021"}}))
add(Shot("repaid", at("United paid its loan back"), "evidence", "repaid", credit=SEC_10K,
         marks=[("paid its loan back", None)]))
add(Shot("century", at("For almost a century"), "print", "triptych", credit=LOC, transition="crossfade"))
add(Shot("flying", at("United borrowed against the promise"), "wan", "takeoff", transition="crossfade"))
add(Shot("endcard", round(END_WORDS + 1.2, 2), "graphic", transition="crossfade", graphic={
    "component": "title_card", "props": {"kicker": "Line Item", "title": "The Airline That Became a Bank",
                                         "subtitle": "Sources in the description"}}))

SHOTS[0].start = 0.0  # no empty first frame
for a, b in zip(SHOTS, SHOTS[1:]):
    a.end = b.start
SHOTS[-1].end = DUR
from studio.schemas.graphics import validate_props as _vp  # noqa: E402  fail before any rendering
for _s in SHOTS:
    if _s.graphic:
        _vp(_s.graphic["component"], _s.graphic["props"])
assert all(s.end - s.start > 0.3 for s in SHOTS), [(s.id, round(s.end - s.start, 2)) for s in SHOTS if s.end - s.start <= 0.3]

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


def make_asset(shot: Shot) -> str:
    from studio.editorial.filing import FilingCapture, render_filing_shot
    from studio.parallax import render_parallax
    d = shot.end - shot.start
    out = V / f"{shot.id}.mp4"
    stamp = out.with_suffix(".json")
    key = json.dumps({"d": round(d, 3), "kind": shot.kind, "src": shot.src, "offset": shot.offset,
                      "marks": shot.marks, "dir": shot.direction, "sf": shot.start_frac, "v": 2}, default=str)
    if out.exists() and stamp.exists() and stamp.read_text() == key:
        return shot.id  # unchanged since the last build
    if shot.kind == "wan":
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
                            meta={"boxes": meta.get("boxes")})
        marks = []
        n = len(cap.rects)
        for phrase, rr in shot.marks:
            t0 = word_t(phrase, shot.start) - shot.start
            t1 = word_end(phrase, shot.start) - shot.start
            r0, r1 = rr if rr else (0, n)
            marks.append((r0, r1, max(0.15, t0 - 0.1), max(0.35, t1 - t0)))
        render_filing_shot(cap, out, seconds=d + 0.2, fps=FPS, marks=marks, start_frac=shot.start_frac)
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
        "slide_2c1c": ("img", "slide011.jpg", ["at $0.02 per mile", "United for $0.01 per mile"]),
        "slide_covid": ("img", "slide027.jpg", ["Miles earned on United are down ~97%",
                                                "Higher net cash flows for MPH over this period"]),
        "slide_covid_b": ("img", "slide027.jpg", ["~83% decline in miles redeemed",
                                                  "~126% increase in miles returned due to cancellations"]),
        "slide_first": ("img", "slide013.jpg", ["First facility to unlock value of an airline loyalty program"]),
        "slide_swept": ("img", "slide031.jpg", ["swept daily into a segregated collection account"]),
        "slide_exit": ("img", "slide033.jpg", ["Exit, termination or cancellation of the MileagePlus program"]),
    }
    for name, (kind, f, phrases) in jobs.items():
        cj = E / f"{name}.cap.json"
        if cj.exists():
            continue
        rects, cap = [], None
        for ph in phrases:
            cap = (capture_filing if kind == "html" else capture_image)(S / "sec" / f, ph, E, name=name)
            rects += cap.rects
        cj.write_text(json.dumps({"image": str(cap.image), "scale": cap.scale, "rects": rects, "phrases": phrases,
                                  "file": f, "boxes": cap.meta.get("boxes")}))


# ---------------------------------------------------------------- sound: score, drop-outs, hits

def sound() -> Path:
    from studio.audio import SfxPlacement, mix
    from studio.music import MOODS, ActScore, BeatIntensity, Button, Dropout, ScorePlan, _fit_bars, render_score
    from studio.schemas.channel import ChannelBible
    from studio.sound import synth_sfx
    A = PUB / "a"; A.mkdir(parents=True, exist_ok=True)
    s = {x.id: x for x in SHOTS}
    acts = [("hook", "tense", 0.0, s["airmail"].start, 0.55, 0.65),
            ("history", "curious", s["airmail"].start, s["bankhall"].start, 0.35, 0.45),
            ("banks", "drive", s["bankhall"].start, s["terminal"].start, 0.45, 0.6),
            ("crash", "tense", s["terminal"].start, s["recession"].start, 0.4, 0.7),
            ("pitch", "reveal", s["recession"].start, s["loan"].start, 0.5, 0.7),
            ("payoff", "resolve", s["loan"].start, DUR - 1.0, 0.6, 0.4)]
    plan = ScorePlan(duration=DUR)
    for name, mood, a, b, v0, v1 in acts:
        bpm, bars = _fit_bars(a, b - a, MOODS[mood]["bpm"])
        plan.acts.append(ActScore(name, mood, a, b, bpm, bars, Button(name, b, b, "cadence", "act end")))
        plan.intensity.append(BeatIntensity(name, a, b, v0, v1))
    # the music steps out just before the lines that should land in the clear
    for ph in ("About twenty-two billion", "It was a frequent flyer program", "The trip", "It went up", "The miles", "In return"):
        t = word_t(ph, 0)
        plan.dropouts.append(Dropout(t - 0.9, t, ph, "let the line land"))
    bible = ChannelBible.model_validate_json(Path("fixtures/channel_business.json").read_text())
    music = [(p, t0, -13.0) for p, t0, _ in render_score(plan, A / "score", bible)]
    hits = [("hit", word_t("About twenty-two billion", 0), -11), ("whoosh", s["compare"].start - 0.25, -18),
            ("sub_drop", s["parked"].start, -12), ("riser", word_t("It went up", 0) - 1.6, -18),
            ("hit", word_t("It went up", 0), -10), ("whoosh", s["cayman_map"].start + 2.0, -18),
            ("hit", word_t("shut the program down", s["tripwire"].start), -13),
            ("riser", s["loan"].start - 1.5, -18), ("hit", s["loan"].start + 0.06, -10),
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


def share():
    tot = {}
    for s in SHOTS:
        k = {"wan": "generated", "still": "generated"}.get(s.kind, "evidence/graphics/archive")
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
            beats.append(RenderBeat(kind="video", src=f"v/{s.id}.mp4", **common))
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
    print(json.dumps({"duration": DUR, "shots": len(SHOTS), "share": share()}, indent=1))
    for s in SHOTS:
        print(f"{s.start:7.2f} {s.end - s.start:5.2f}  {s.kind:9s} {s.id}")
    if "--render" in sys.argv:
        final = master(render(rp, S / "ep01_raw.mp4", public_dir=PUB, plan_path=pp), S / "ep01.mp4")
        from studio.editorial.cut_qc import check_cut
        kinds = {s.id: "punch" if s.punch else s.kind for s in SHOTS}
        findings = check_cut(pp, final, PUB / "a" / "mix.wav", kinds)
        for f in findings:
            print(f"QC {f.check:12s} {f.at:6.1f}s  {f.detail}  -> {f.fix}")
        print(final, "QC clean" if not findings else f"{len(findings)} QC findings")
    elif "--preview" in sys.argv:  # half resolution, for review passes
        print(render(rp, S / "ep01_preview.mp4", public_dir=PUB, plan_path=pp, scale=0.5))
