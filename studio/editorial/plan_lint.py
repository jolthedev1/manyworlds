"""Plan-level QC that runs before a render, in about a second: variety budgets and hold caps (V1), repeated text (V4),
landed-text and figure sync against the words (S1, D4) and palette / typeface discipline (T4).

    python -m studio.editorial.plan_lint plan.json [--words words.json] [--public DIR] [--rules variety.yaml]
        [--json out.json] [--block-on major|critical|none]

Exit status 1 when any finding is at or above the block severity (variety.yaml `block_on`, default major), so a
build script can refuse to render a plan that breaks the budgets.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

from .cut_qc import SEVERITY_RANK, Finding, load_sidecars, load_words
from .ocr import garbles
from .table_text import table_like
from .palette_qc import lint_palette
from .sync_lint import lint_sync
from .variety import lint_plan as lint_variety, load_rules, mmss


def lint(plan: dict, words=None, sidecars: dict | None = None, rules: dict | None = None) -> tuple[list[Finding], dict]:
    R = rules or load_rules()
    found, stats = lint_variety(plan, sidecars, R)
    found += lint_sync(plan, words or [], R)
    found += lint_palette(plan)
    from ..look import lint_world_caps   # the Desk's caps and rotation inside a world (docs/LOOK.md)
    found += lint_world_caps(plan, R)
    return sorted(found, key=lambda f: (SEVERITY_RANK.get(f.severity, 3), f.at)), stats


# ------------------------------------------------------------------------------------- two chapter tags on one card

# Mirrors renderer/src/kit/stage/Chrome.tsx: the stage draws its chapter tag ("05 Q5") over a graphic beat on the stage
# (no backdrop picture) when chapter_tag is 'always', or 'stage' and the component is a stage scene (or the stage draws
# the charts); never on the closing run (the outro title_card and the card before it).
STAGE_SCENES = {"hero_number", "portrait_frame", "portrait_roster", "photo_prop", "doc_quote", "name_wall",
                "illustration_plate", "money_pipe", "spine_diagram", "running_ledger", "scale_chart", "unit_grid",
                "macro_insert"}
# where a component sets its own chapter-like label: the Header kicker sits right under the tag (top-left), the rest
# elsewhere on the card (a hero card's pill, a stage chart's corner label). macro_insert takes a kicker and draws none.
HEADER_KICKER = {"comparison", "route_map", "map", "geo_route_map", "map_pins", "bar_chart", "line_chart", "timeline",
                 "bullet_list", "mechanism"}
LABEL_PROPS = ("kicker", "pill", "eyebrow")
NOT_DRAWN = {("macro_insert", "kicker")}


def _norm_label(x) -> str:
    """Chrome.tsx's norm: upper case, letters and digits only ("Q-5" and "q 5" both say "Q5")."""
    return re.sub(r"[^A-Z0-9]+", "", str(x if x is not None else "").upper())


def _chapter_at(chapters: list[dict], frame: int) -> dict | None:
    cur = None
    for c in chapters:
        if frame >= c.get("start_frame", 0):
            cur = c
    return cur


def _tag_shown(plan: dict, beats: list[dict], i: int) -> bool:
    st = plan.get("stage") or {}
    b = beats[i]
    g = b.get("graphic") or {}
    comp = g.get("component") or ""
    mode = st.get("chapter_tag", "stage")
    if not st.get("chapters") or b.get("kind") != "graphic" or not comp or (b.get("backdrop") or {}).get("src"):
        return False
    end = {beats[-1]["id"]} if beats else set()
    if beats and comp_of(beats[-1]) == "title_card" and len(beats) > 1:
        end.add(beats[-2]["id"])
    if b["id"] in end:
        return False
    return mode == "always" or (mode == "stage" and (comp in STAGE_SCENES or bool(st.get("charts"))))


def comp_of(b: dict) -> str:
    return (b.get("graphic") or {}).get("component") or ""


def chapter_tag_twice(plan: dict, tag_stands_down: bool = True) -> list[Finding]:
    """A card that writes its chapter's label ("Q5") while the stage's chapter tag ("05 Q5") is up shows the chapter
    twice; under a Header the kicker sits right below the tag (salad_back u015/u057/u075/u132 route maps, u106
    comparison: "Q2" stacked on "02 Q2"), on a hero card it is a second pill. One finding per component, the beats
    listed (data['beats']): the fix is the card's label, so it is reported, not re-planned.

    tag_stands_down mirrors the current renderer (Chrome.tsx cardNamesChapter): a card whose kicker, pill or chapter
    prop names the chapter in effect keeps its label and the tag stands down, so "twice" can no longer happen. What is
    left is (a) a card label naming a *different* chapter under the current one's tag ("02 Q2" over "Q1": stale label),
    and (b) a label the component never draws (macro_insert's kicker) that still stands the tag down, leaving the card
    with no chapter mark at all. tag_stands_down=False scores renders from before that change (the stored salad_back
    film, tests/fixtures/qc_truth_salad_back.json)."""
    st = plan.get("stage") or {}
    fps = plan.get("fps", 30)
    chapters = sorted(st.get("chapters") or [], key=lambda c: c.get("start_frame", 0))
    labels = {_norm_label(c.get("label")) for c in chapters if c.get("label")} - {""}
    beats = plan.get("beats") or []
    keys = LABEL_PROPS + (("chapter",) if tag_stands_down else ())
    by: dict[tuple[str, str], list[tuple[dict, str, str]]] = {}
    for i, b in enumerate(beats):
        comp = comp_of(b)
        props = (b.get("graphic") or {}).get("props") or {}
        named = [k for k in keys if isinstance(props.get(k), str) and _norm_label(props[k]) in labels]
        if not named or not _tag_shown(plan, beats, i):
            continue
        if not tag_stands_down:
            hit = next((k for k in named if (comp, k) not in NOT_DRAWN), None)
            if hit is not None:
                by.setdefault(("twice", comp), []).append((b, hit, props[hit]))
            continue
        cur = _norm_label((_chapter_at(chapters, b.get("start_frame", 0)) or {}).get("label"))
        same = [k for k in named if _norm_label(props[k]) == cur]
        if same:
            if all((comp, k) in NOT_DRAWN for k in same):
                by.setdefault(("lost", comp), []).append((b, same[0], props[same[0]]))
            continue
        hit = next((k for k in named if (comp, k) not in NOT_DRAWN), None)
        if hit is not None:
            by.setdefault(("stale", comp), []).append((b, hit, props[hit]))
    out = []
    for (kind, comp), hits in by.items():
        b0, key, val = hits[0]
        header = comp in HEADER_KICKER
        ids = f"{', '.join(h[0]['id'] for h in hits[:6])}{'...' if len(hits) > 6 else ''}"
        if kind == "twice":
            where = ("its kicker sits under the stage's chapter tag" if header
                     else f"its {key} repeats the stage's chapter tag")
            detail = f"{len(hits)} {comp} card(s) show the chapter label twice: {where} ('{val}'; {ids})"
            fix = f"drop the {key} or give it the card's own words; the chapter tag already names the chapter"
            sev = "major" if header else "minor"
        elif kind == "stale":
            detail = (f"{len(hits)} {comp} card(s) carry another chapter's label as their {key} under this chapter's "
                      f"tag ('{val}'; {ids})")
            fix = f"set the {key} to this chapter's label or to the card's own words"
            sev = "major" if header else "minor"
        else:
            detail = (f"{len(hits)} {comp} card(s) name the chapter in a {key} the card never draws, so the stage tag "
                      f"stands down and the card shows no chapter mark ('{val}'; {ids})")
            fix = f"drop the {key} (it is not drawn) so the stage tag stays up"
            sev = "minor"
        out.append(Finding("chapter_tag_twice", round(b0["start_frame"] / fps, 2), detail, fix, sev, b0["id"],
                           {"beats": [h[0]["id"] for h in hits], "component": comp, "prop": key, "kind": kind}))
    return out


# ------------------------------------------------------------------------------------ words set on a card, read as text

# Read off the current-code replan of salad_back (tests/fixtures/qc_truth_salad_back.json "current"): type cards cut
# from the narration mid-clause ("SUBSIDIARIES HAD ISSUED SOME", "SAID FORGED RECEIPTS SHOWED"), cut through a noun
# phrase ("[that] SIZE LANDS ON SOMEBODY", "[the] CAPITAL RULE AND WALK OFF") or a phrasal verb ("[turned] OUT TO BE
# CONNECTION ENOUGH"); hero figures whose sub is a lone hedge ("about" under $8M) or half a clause ("of those receipts
# had"); doc quotes that carry their own quote marks under DocQuote's drawn one ('““Both Ira Haupt'), cut mid-sentence
# with no ellipsis, or sourced to an encyclopedia summary. No pixel or geometry check can read any of these.
_END_PUNCT = re.compile(r"[.,;:?!\u2014\u2013\"\u201d)\]]$")
DETERMINERS = {"THE", "A", "AN", "THAT", "THIS", "THESE", "THOSE", "ITS", "HIS", "HER", "THEIR", "OUR", "MY", "YOUR",
               "EVERY", "EACH", "NO", "ANY"}
PARTICLES = {"OUT", "UP", "OFF", "DOWN", "AWAY", "BACK"}
HEDGES = {"ABOUT", "NEARLY", "ALMOST", "AROUND", "ROUGHLY", "SOME", "OVER", "UNDER", "JUST", "APPROXIMATELY",
          "MORETHAN", "LESSTHAN", "ONLY", "UPTO"}
# a sub that stops mid-clause reads as half a phrase when its last word or the narration's next is a function word
# ("of those receipts had [been]", "of capital is short [on]"); a noun phrase whose clause goes on with a verb
# ("Haupt's capital deficiency [came]") still reads as a label
FUNCTION_WORDS = DETERMINERS | {"OF", "TO", "IN", "ON", "AT", "BY", "FOR", "FROM", "WITH", "ONE", "SOME", "HAD", "HAS",
                                "HAVE", "IS", "ARE", "WAS", "WERE", "BE", "BEEN", "AND", "OR", "BUT", "THAN", "AS"}
OPEN_QUOTES = "\u201c\"\u00ab"
CLOSE_QUOTES = "\u201d\"\u00bb"
ENCYCLOPEDIA = re.compile(r"\bwiki(pedia)?\b|\bencyclop", re.I)


def _tok(w: str) -> str:
    return re.sub(r"[^A-Z0-9$%]", "", w.upper())


def _said_at(words: list, phrase: str, near_s: float) -> tuple[int, int] | None:
    """The word span [i, j] of the narration that says `phrase`, the one nearest `near_s`; None if never said."""
    t = [x for x in map(_tok, phrase.split()) if x]
    if not t or not words:
        return None
    toks = [_tok(w[0]) for w in words]
    hits = [i for i in range(len(toks) - len(t) + 1) if toks[i:i + len(t)] == t]
    if not hits:
        return None
    i = min(hits, key=lambda k: abs(words[k][1] - near_s))
    return i, i + len(t) - 1


def _cut_faults(words: list, span: tuple[int, int]) -> list[str]:
    i, j = span
    prev = words[i - 1][0] if i else "."
    first, last = _tok(words[i][0]), words[j][0]
    out = []
    if j + 1 < len(words) and not _END_PUNCT.search(last):
        out.append(f"stops mid-clause (the narration goes on '{last} {words[j + 1][0]}')")
    if i and not _END_PUNCT.search(prev):
        if _tok(prev) in DETERMINERS:
            out.append(f"cuts its noun phrase off its '{prev}'")
        elif first in PARTICLES:
            out.append(f"opens on '{words[i][0]}', the particle of '{prev} {words[i][0]}'")
    return out


def card_words(plan: dict, words: list | None = None) -> list[Finding]:
    """The words a card sets, read as text: type-card and hero-sub fragments (against the narration's punctuation,
    so they need the word timings), doc-quote marks, unmarked cuts and sources. One finding per beat and fault."""
    fps = plan.get("fps", 30)
    words = words or []
    out = []

    def add(check, b, detail, fix, sev):
        out.append(Finding(check, round(b.get("start_frame", 0) / fps, 2), detail, fix, sev, b["id"]))

    for b in plan.get("beats") or []:
        comp, props = comp_of(b), (b.get("graphic") or {}).get("props") or {}
        t0 = b.get("start_frame", 0) / fps
        if comp == "hero_number" and "value" not in props and isinstance(props.get("text"), str):
            span = _said_at(words, props["text"], t0)
            faults = _cut_faults(words, span) if span else []
            if faults:
                add("card_fragment", b, f"type card '{props['text']}' {'; '.join(faults)}",
                    "set a whole clause the narration says (end on its punctuation), or a noun phrase with its head",
                    "major")
        if comp == "hero_number" and "value" in props and isinstance(props.get("sub"), str) and props["sub"].strip():
            sub = props["sub"].strip()
            if _tok("".join(sub.split())) in HEDGES or _tok(sub) in HEDGES:
                add("card_fragment", b, f"hero figure's sub is the lone hedge '{sub}': it reads as a label",
                    "put the hedge on the figure ('~', 'about' before it) and give the sub what the figure counts",
                    "major")
            else:
                span = _said_at(words, sub, t0)
                faults = [f for f in (_cut_faults(words, span) if span else []) if f.startswith("stops")]
                if faults and (_tok(words[span[1]][0]) in FUNCTION_WORDS or _tok(words[span[1] + 1][0]) in FUNCTION_WORDS):
                    add("card_fragment", b, f"hero figure's sub '{sub}' {faults[0]}",
                        "end the sub on a whole phrase", "minor")
        if comp == "doc_quote" and isinstance(props.get("text"), str) and props["text"].strip():
            txt = props["text"].strip()
            if txt[0] in OPEN_QUOTES or txt[-1] in CLOSE_QUOTES:
                opens, closes = sum(txt.count(c) for c in "\u201c\u00ab"), sum(txt.count(c) for c in "\u201d\u00bb")
                if txt[0] in OPEN_QUOTES:
                    add("quote_marks", b, f"doc quote text opens on its own quote mark under the card's drawn one "
                        f"('\u201c{txt[:24]}')", "strip the outer quote marks from the text", "major")
                elif opens < closes:
                    add("quote_marks", b, f"doc quote text closes a quote it never opened ('...{txt[-24:]}')",
                        "strip the stray closing mark", "minor")
            bare = txt.strip(OPEN_QUOTES + CLOSE_QUOTES + " ")
            if bare and (bare[0].islower() or (bare[-1].isalnum() and not bare.endswith("\u2026"))):
                add("quote_cut", b, f"doc quote is cut mid-sentence with no ellipsis ('{bare[:18]}...{bare[-18:]}')",
                    "cut on the sentence, or mark the cut with an ellipsis", "minor")
            if table_like(bare):
                add("quote_table", b, f"doc quote is a table's cells, not a sentence ('{bare[:40]}')",
                    "quote a sentence of the document; show its figures as a chart or a hero number", "major")
            bad = garbles(bare)
            if bad:
                add("quote_garbled", b, f"doc quote carries a scanning error ({', '.join(repr(w) for w in bad[:3])}): "
                    f"'{bare[:40]}'", "quote a clean passage (or the document's printed text), never the OCR's misreads",
                    "major")
            src = f"{props.get('source', '')} {props.get('doc_label', '')}"
            if ENCYCLOPEDIA.search(src):
                add("quote_source", b, f"an encyclopedia summary is set as a quoted document ('{props.get('source')}')",
                    "quote the primary document the summary cites, or say it in the narration", "major")
    return out


# ------------------------------------------------------------------------------------- the same card set again

# the props that only dress a card (its chapter kicker, its caption-like line): two cards that differ only there are
# the same picture. salad_back current code: the '8,043' ledger insert three times (u011, u041, u085), the same FRI
# weekday strip three times (u046, u069, u148), the same five-file case file four times (u018, u035, u070, u146).
DRESS_PROPS = {"kicker", "pill", "eyebrow", "chapter", "label", "line", "lines", "tag", "sub", "source", "tone",
               "count", "active", "index", "highlight", "treatment"}
REPEAT_COMPONENTS = {"macro_insert", "calendar", "case_file", "scale_chart", "timeline", "comparison", "route_map"}
REPEAT_MIN = 3


def repeated_cards(plan: dict, min_n: int = REPEAT_MIN) -> list[Finding]:
    """A card the film sets min_n+ times with the same substance (props other than DRESS_PROPS): minor, one finding
    per card, its beats in data['beats']. A diagram's states are not repeats (spine_diagram is not judged)."""
    fps = plan.get("fps", 30)
    by: dict[str, list[dict]] = {}
    for b in plan.get("beats") or []:
        comp = comp_of(b)
        if comp not in REPEAT_COMPONENTS:
            continue
        props = (b.get("graphic") or {}).get("props") or {}
        if props.get("reprise"):
            continue     # a picture's deliberate reprise, marked as one (planner: a detail, >= 2 min later)
        key = comp + json.dumps({k: v for k, v in props.items() if k not in DRESS_PROPS}, sort_keys=True, default=str)
        by.setdefault(key, []).append(b)
    out = []
    for key, bs in by.items():
        if len(bs) < min_n:
            # twice close together is a repeat too (ep02: the SEAT COMPANION ticket at 1:50 and 2:47)
            # (an insert or a type card, whose words are the picture; a calendar page or a diagram set again is
            # the story returning to its date or its drawing)
            near = [(a, b) for a, b in zip(bs, bs[1:]) if (b["start_frame"] - a["start_frame"]) / fps < NEAR_REPEAT_S
                    and comp_of(a) in NEAR_REPEAT_COMPS]
            if near:
                a, b = near[0]
                comp = comp_of(a)
                out.append(Finding("repeated_card", round(b["start_frame"] / fps, 2),
                                   f"the same {comp} is set again {(b['start_frame'] - a['start_frame']) / fps:.0f}s "
                                   f"after itself ({a['id']}, {b['id']}): only its dressing changes",
                                   "give the later line what has changed, or another kind of shot", "minor", b["id"],
                                   {"beats": [a["id"], b["id"]], "component": comp}))
            continue
        comp = comp_of(bs[0])
        out.append(Finding("repeated_card", round(bs[0]["start_frame"] / fps, 2),
                           f"the same {comp} is set {len(bs)} times ({', '.join(b['id'] for b in bs[:6])}"
                           f"{'...' if len(bs) > 6 else ''}): only its dressing changes",
                           "keep the first; give the later beats what has changed since (a new figure, the next "
                           "file, the day's outcome) or another kind of shot", "minor", bs[0]["id"],
                           {"beats": [b["id"] for b in bs], "component": comp}))
    return out


NEAR_REPEAT_S = 90.0      # the same card twice this close reads as a repeat (a planned reprise waits >= 120 s)
NEAR_REPEAT_COMPS = {"macro_insert", "hero_number", "text_card"}
TYPE_RUN_N, TYPE_RUN_S = 3, 60.0


def _type_only(b: dict) -> bool:
    p = (b.get("graphic") or {}).get("props") or {}
    return comp_of(b) == "hero_number" and bool(p.get("text")) and p.get("value") is None


def type_runs(plan: dict, n: int = TYPE_RUN_N, span_s: float = TYPE_RUN_S) -> list[Finding]:
    """n+ type-only hero cards (the same style: words set on the ground, no figure) within span_s: minor, one finding
    per run. Consecutive or not, three of them in a minute read as one card set over and over (ep02 cold open)."""
    fps = plan.get("fps", 30)
    cards = [b for b in plan.get("beats") or [] if _type_only(b)]
    out, k = [], 0
    while k + n - 1 < len(cards):
        j = k + n - 1
        if (cards[j]["start_frame"] - cards[k]["start_frame"]) / fps <= span_s:
            while j + 1 < len(cards) and (cards[j + 1]["start_frame"] - cards[k]["start_frame"]) / fps <= span_s:
                j += 1
            run = cards[k:j + 1]
            out.append(Finding("type_run", round(run[0]["start_frame"] / fps, 2),
                               f"{len(run)} type cards in the same style within {span_s:.0f}s "
                               f"({', '.join(b['id'] for b in run)})",
                               "give some of these lines a picture, a page or the diagram", "minor", run[0]["id"],
                               {"beats": [b["id"] for b in run]}))
            k = j + 1
        else:
            k += 1
    return out


# ------------------------------------------------------------------------------------------ one finding per root cause

_AFTER = re.compile(r"is a second (\S+) straight after (\S+)")
_ACT = re.compile(r"text-only card #\d+ in act (\d+) .*at most (\d+) per act")
FOLD_MIN = 3   # this many findings of one root cause read as one summary


def _key(f: Finding) -> tuple[str, str] | None:
    if f.check == "back_to_back":
        m = _AFTER.search(f.detail)
        return ("back_to_back", m.group(1)) if m else None
    if f.check == "hero_spacing":
        return ("hero_spacing", "text_card" if _ACT.search(f.detail) else "hero_field")
    return None


def _runs(fs: list[Finding]) -> list[list[str]]:
    """Chains of back-to-back findings: [head, b1, b2, ...] where each b follows the one before it."""
    runs: list[list[str]] = []
    for f in sorted(fs, key=lambda x: x.at):
        a = _AFTER.search(f.detail).group(2)
        if runs and runs[-1][-1] == a:
            runs[-1].append(f.beat)
        else:
            runs.append([a, f.beat])
    return runs


def fold_root_causes(found: list[Finding], min_n: int = FOLD_MIN) -> list[Finding]:
    """back_to_back and hero_spacing say one thing many times (salad_back: 78 + 92 findings for one plan that sets
    105 type cards in a row). Each root cause (back_to_back per component; hero_spacing's text-only cards per act, and
    its accent-field spacing) becomes one summary that names the worst offenders. Nothing is lost: data['beats'] has
    every beat (worst first) and data['items'] every original finding, which `unfold` restores one per beat for the
    shot planner's repair (studio/planner/repair.py reads one beat id per send-back)."""
    groups: dict[tuple[str, str], list[Finding]] = {}
    for f in found:
        k = _key(f)
        if k is not None:
            groups.setdefault(k, []).append(f)
    folded = {id(f) for k, fs in groups.items() if len(fs) >= min_n for f in fs}
    out = [f for f in found if id(f) not in folded]
    for (check, what), fs in groups.items():
        if len(fs) < min_n:
            continue
        fs = sorted(fs, key=lambda x: x.at)
        if check == "back_to_back":
            runs = sorted(_runs(fs), key=lambda r: -len(r))
            worst = [f"{r[0]}-{r[-1]} ({len(r)} in a row)" for r in runs[:4]]
            order = [b for r in runs for b in r[1:]]
            detail = (f"{len(fs)} {what} shots straight after another {what}, in {len(runs)} run(s); longest: "
                      + ", ".join(worst))
            fix = f"break the {what} runs: cut to a picture, a document or another drawing between them (longest first)"
            data = {"runs": [[r[0], r[-1], len(r)] for r in runs]}
        elif what == "text_card":
            acts: dict[str, list[Finding]] = {}
            cap = "1"
            for f in fs:
                m = _ACT.search(f.detail)
                acts.setdefault(m.group(1), []).append(f)
                cap = m.group(2)
            ranked = sorted(acts.items(), key=lambda kv: -len(kv[1]))
            order = [f.beat for _, a in ranked for f in a]
            detail = (f"{len(fs)} text-only cards over the cap of {cap} per act; worst: "
                      + ", ".join(f"act {a} {len(x) + int(cap)} cards ({x[0].beat}-{x[-1].beat})" for a, x in ranked[:4]))
            fix = "give the words an object (a ledger entry, a document, a picture) or cut them, busiest act first"
            data = {"acts": {a: [f.beat for f in x] for a, x in ranked}}
        else:
            order = [f.beat for f in fs]
            detail = (f"{len(fs)} accent-field hero cards closer than the spacing to the one before ("
                      + ", ".join(order[:6]) + ("..." if len(order) > 6 else "") + ")")
            fix = fs[0].fix
            data = {}
        sev = min((f.severity for f in fs), key=lambda x: SEVERITY_RANK.get(x, 3))
        at = next(f.at for f in fs if f.beat == order[0])
        out.append(Finding(check, at, detail, fix, sev, order[0],
                           {**data, "folded": len(fs), "beats": order, "root": what,
                            "items": [[f.beat, f.at, f.detail, f.fix, f.severity] for f in fs]}))
    return sorted(out, key=lambda f: (SEVERITY_RANK.get(f.severity, 3), f.at))


def unfold(found: list[Finding]) -> list[Finding]:
    """The per-beat findings behind each summary of fold_root_causes (for routing to the shot planner)."""
    out = []
    for f in found:
        items = f.data.get("items") if f.data.get("folded") else None
        if not items:
            out.append(f)
            continue
        out += [Finding(f.check, at, detail, fix, sev, beat) for beat, at, detail, fix, sev in items]
    return out


def blocked(findings: list[Finding], block_on: str) -> bool:
    if block_on == "none":
        return False
    lim = SEVERITY_RANK[block_on]
    return any(SEVERITY_RANK.get(f.severity, 3) <= lim for f in findings)


def render_text(findings: list[Finding], stats: dict) -> str:
    sev = Counter(f.severity for f in findings)
    lines = [f"plan lint: {sev.get('critical', 0)} critical, {sev.get('major', 0)} major, {sev.get('minor', 0)} minor",
             "by check: " + ", ".join(f"{k} {v}" for k, v in Counter(f.check for f in findings).most_common()),
             "family share: " + ", ".join(f"{k} {v:.0%}" for k, v in stats.get("family_share", {}).items()),
             f"designed camera share: {stats.get('designed_camera_share', 0):.0%}; transitions {stats.get('transitions')}"]
    for f in findings:
        lines.append(f"  {f.severity:<8} {mmss(f.at):>5} {f.beat:<6} {f.check:<18} {f.detail}")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m studio.editorial.plan_lint", description=__doc__.split("\n")[0])
    ap.add_argument("plan", type=Path)
    ap.add_argument("--words", type=Path, help="word timings json (S1/D4 need it)")
    ap.add_argument("--public", type=Path, help="render public dir (clip sidecars: generated vs real)")
    ap.add_argument("--rules", type=Path, help="variety rules yaml (default studio/craft/variety.yaml)")
    ap.add_argument("--json", type=Path, help="write findings and stats here")
    ap.add_argument("--block-on", choices=["critical", "major", "minor", "none"], help="default: the rules' block_on")
    a = ap.parse_args(argv)
    plan = json.loads(a.plan.read_text())
    R = load_rules(a.rules)
    pub = a.public or (a.plan.parent / "public")
    side = load_sidecars(plan["beats"], pub if pub.is_dir() else None)
    found, stats = lint(plan, load_words(a.words), side, R)
    found += chapter_tag_twice(plan) + card_words(plan, load_words(a.words)) + repeated_cards(plan) + type_runs(plan)
    print(render_text(fold_root_causes(found), stats))
    if a.json:
        a.json.write_text(json.dumps({"stats": stats, "findings": [f.as_dict() for f in found]}, indent=1, default=str))
    return 1 if blocked(found, a.block_on or R.get("block_on", "major")) else 0


if __name__ == "__main__":
    sys.exit(main())
