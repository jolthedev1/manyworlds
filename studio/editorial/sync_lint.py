"""Sync between what lands on screen and what the narration says, from the plan and the word timings alone
(checks S1 and D4 of docs/audit/VISUAL_AUDIT.md §6.2). No render and no OCR: the plan says what each sync event
lands and when; words.json says when it is spoken.

- `term_sync` (S1): every `land` / `highlight` / `reveal` sync with a resolvable target (a doc quote's highlight,
  a hero figure or word, a comparison side, a chart bar, a timeline event, a spine-diagram element) is matched to
  its mention in the narration (the mention nearest the sync, within the search window). Landing more than
  `lead_max_s` before the words is a spoiler; more than `lag_max_s` after them is late.
- `figure_spoiler` (D4): a figure that is visible before its land (a hero card's ghosted figure, the values of a
  chart with no reveal syncs) and is only spoken more than `figure_spoiler_s` later.

Thresholds live in studio/craft/variety.yaml (`sync`).
"""
from __future__ import annotations

import re

from .cut_qc import Finding, _norm, number_matches, props_numbers, screen_numbers, spoken_numbers
from .variety import load_rules, mmss

STOP = set("""a an the of and or to in on at for by with from as is are was were be been it its this that these those
his her their our your you we they he she them than then so but not no all any per via into over under up down out
off about after before more most less least very just also only same such each other""".split())

Words = list[tuple[str, float, float]]


def _content(text: str) -> list[str]:
    return [t for t in (_norm(w) for w in re.split(r"[\s\-—/·,.;:!?()\"“”‘’…]+", text)) if len(t) >= 3 and t not in STOP
            and not t.isdigit()]


def _window(words: Words, lo: float, hi: float) -> Words:
    return [w for w in words if lo <= w[1] <= hi]


def text_mentions(target: str, words: Words, lo: float, hi: float, min_share: float = 0.6) -> list[float]:
    """Times (word starts) in [lo, hi] at which the narration says `target`: a span of len(target)+3 words holding
    >= min_share of the target's content words (all of them for a one- or two-word target). Numbers in the target
    are matched separately (`figure_mentions`)."""
    want = _content(target)
    if not want:
        return []
    need = len(want) if len(want) <= 2 else max(2, int(round(min_share * len(want) + 1e-9)))
    seg = _window(words, lo, hi)
    toks = [_norm(w) for w, _, _ in seg]
    span = len(want) + 3
    out, i = [], 0
    stem = lambda t: t[:5]
    wset = {stem(t) for t in want}
    while i < len(toks):
        if stem(toks[i]) in wset:
            got = {stem(t) for t in toks[i:i + span]} & wset
            if len(got) >= need:
                # a lead-in word ("the program says ... full discretion ...") can open a qualifying window early:
                # the mention starts where the window holds the most of the target (earliest such start)
                best, n = i, len(got)
                for j in range(i + 1, min(i + span, len(toks))):
                    if stem(toks[j]) in wset:
                        k = len({stem(t) for t in toks[j:j + span]} & wset)
                        if k > n:
                            best, n = j, k
                out.append(seg[best][1])
                i = best + span
                continue
        i += 1
    return out


def figure_mentions(cands: list[tuple[float, float]], words: Words, lo: float, hi: float) -> list[float]:
    """Times in [lo, hi] at which a spoken number matches one of `cands` ((value, mantissa) pairs)."""
    if not cands:
        return []
    return [sp.start for sp in spoken_numbers(_window(words, lo - 2, hi)) if lo <= sp.start <= hi
            and number_matches(sp, cands)]


def mentions(target: dict, words: Words, lo: float, hi: float) -> list[float]:
    figs = target.get("figures") or []
    hits = figure_mentions(figs, words, lo, hi)
    if not hits and target.get("text"):
        hits = text_mentions(target["text"], words, lo, hi)
    return sorted(hits)


def _figures(text_or_props) -> list[tuple[float, float]]:
    if isinstance(text_or_props, str):
        return screen_numbers(text_or_props)
    return props_numbers(text_or_props)


def _element_text(spec: dict, eid: str | None) -> str:
    for e in (spec or {}).get("elements") or []:
        if e.get("id") == eid:
            return " ".join(str(e.get(k)) for k in ("text", "label", "sub") if e.get(k))
    return ""


def sync_targets(beat: dict) -> list[dict]:
    """[{event, frame (relative), text, figures}] for the beat's sync events whose target can be named."""
    g = beat.get("graphic") or {}
    comp, p = g.get("component"), g.get("props") or {}
    out = []
    for s in beat.get("sync") or []:
        ev, tgt, fr = s.get("event"), s.get("target"), int(s.get("frame", 0))
        t: dict = {"event": ev, "frame": fr, "text": "", "figures": []}
        if comp == "doc_quote" and ev == "highlight":
            t["text"] = str(p.get("highlight") or "")
            t["figures"] = _figures(t["text"])
        elif comp in ("hero_number", "big_number", "number_callout") and ev == "land":
            if p.get("value") is not None:
                t["figures"] = props_numbers({k: p.get(k) for k in ("value", "suffix", "prefix")})
            else:
                t["text"] = str(p.get("text") or "")
                t["figures"] = _figures(t["text"])
        elif comp == "comparison" and ev == "land" and tgt in ("left", "right") and isinstance(p.get(tgt), dict):
            side = p[tgt]
            t["figures"] = props_numbers({k: side.get(k) for k in ("value", "suffix", "prefix")})
            t["text"] = str(side.get("label") or "")
        elif comp == "bar_chart" and ev == "reveal" and str(tgt).isdigit():
            bars = p.get("bars") or []
            if int(tgt) < len(bars):
                bar = bars[int(tgt)]
                t["figures"] = props_numbers({"value": bar.get("value"), "suffix": p.get("value_suffix")})
                t["text"] = str(bar.get("label") or "")
        elif comp == "timeline" and ev == "reveal" and str(tgt).isdigit():
            evs = p.get("events") or []
            if int(tgt) < len(evs):
                t["text"] = str(evs[int(tgt)].get("label") or "")
                t["figures"] = _figures(t["text"])
        elif comp == "spine_diagram" and ev == "land" and tgt:
            t["text"] = _element_text(p.get("spec") or {}, tgt)
            t["figures"] = _figures(t["text"])
        if t["text"] or t["figures"]:
            out.append(t)
    return out


def _label(t: dict) -> str:
    if t["text"]:
        return f'"{t["text"][:50]}"'
    v, m = t["figures"][0]
    return f"the figure {m:g}"


def term_sync(plan: dict, words: Words, rules: dict | None = None) -> list[Finding]:
    """S1: landed text and figures against their spoken mention."""
    R = (rules or load_rules())["sync"]
    fps = plan["fps"]
    out = []
    for b in plan["beats"]:
        start, end = b["start_frame"] / fps, (b["start_frame"] + b["duration_frames"]) / fps
        for t in sync_targets(b):
            at = start + t["frame"] / fps
            hits = mentions(t, words, start - R["search_before_s"], end + R["search_after_s"])
            if not hits:
                out.append(Finding("term_sync", round(at, 2), f"{b['id']}: {t['event']} of {_label(t)} at {mmss(at)} is "
                                   f"never said within {R['search_before_s']:.0f}s of the beat",
                                   "show what the narration says (or have it say what is shown); a paraphrase over a "
                                   "verbatim quote gives the viewer two texts", "minor", b["id"],
                                   {"event": t["event"], "sync_t": round(at, 2)}))
                continue
            m = min(hits, key=lambda h: abs(h - at))
            d = at - m
            if d < -R["lead_max_s"]:
                out.append(Finding("term_sync", round(at, 2), f"{b['id']}: {_label(t)} lands {-d:.1f}s before it is said "
                                   f"(at {mmss(m)}): a spoiler", "move the sync onto the word, or cut to the beat later",
                                   "major", b["id"], {"event": t["event"], "lead": round(-d, 2), "said": round(m, 2)}))
            elif d > R["lag_max_s"]:
                out.append(Finding("term_sync", round(at, 2), f"{b['id']}: {_label(t)} lands {d:.1f}s after it is said "
                                   f"(at {mmss(m)})", "land it on the first spoken word of the phrase",
                                   "major" if d > 2 * R["lag_max_s"] + 0.4 else "minor", b["id"],
                                   {"event": t["event"], "lag": round(d, 2), "said": round(m, 2)}))
    return out


def visible_figures(beat: dict, fps: int, R: dict) -> list[tuple[float, list[tuple[float, float]], str]]:
    """(seconds from the beat start at which it is visible, figure candidates, label) for figures that are on
    screen BEFORE (or without) a sync that lands them."""
    g = beat.get("graphic") or {}
    comp, p = g.get("component"), g.get("props") or {}
    syncs = beat.get("sync") or []
    out = []
    if comp in ("hero_number", "big_number", "number_callout"):
        pop = p.get("count", "pop") == "pop"
        has_land = any(s.get("event") == "land" for s in syncs)
        if (comp in R["figure_visible_before_land"] and pop) or not has_land:
            if p.get("value") is not None:
                out.append((0.0, props_numbers({k: p.get(k) for k in ("value", "suffix", "prefix")}),
                            f"{p.get('prefix') or ''}{p.get('value')}{p.get('suffix') or ''}"))
            elif p.get("text"):
                out.append((0.0, screen_numbers(str(p["text"])), f'"{p["text"]}"'))
    elif comp == "comparison":
        landed = {s.get("target") for s in syncs if s.get("event") == "land"}
        for side in ("left", "right"):
            d = p.get(side)
            if isinstance(d, dict) and d.get("value") is not None and side not in landed:
                out.append((0.0, props_numbers({k: d.get(k) for k in ("value", "suffix", "prefix")}),
                            f"{d.get('prefix') or ''}{d.get('value')}{d.get('suffix') or ''}"))
    elif comp == "bar_chart":
        revealed = {str(s.get("target")) for s in syncs if s.get("event") == "reveal"}
        for i, bar in enumerate(p.get("bars") or []):
            if str(i) not in revealed and bar.get("value") is not None:
                out.append((0.0, props_numbers({"value": bar.get("value"), "suffix": p.get("value_suffix")}),
                            f"{bar.get('label')} {bar.get('value')}{p.get('value_suffix') or ''}"))
    return [x for x in out if x[1]]


def figure_spoiler(plan: dict, words: Words, rules: dict | None = None) -> list[Finding]:
    """D4: a figure on screen more than figure_spoiler_s before it is first said (and not said just before)."""
    R = (rules or load_rules())["sync"]
    fps = plan["fps"]
    out = []
    for b in plan["beats"]:
        start, end = b["start_frame"] / fps, (b["start_frame"] + b["duration_frames"]) / fps
        for dt, cands, label in visible_figures(b, fps, R):
            shown = start + dt
            hits = figure_mentions(cands, words, shown - R["search_before_s"], end + R["search_after_s"])
            if not hits or any(h <= shown + R["figure_spoiler_s"] for h in hits):
                continue
            first = min(hits)
            if first > end + 2.0:   # said long after the beat: a recap, not this beat's line
                continue
            out.append(Finding("figure_spoiler", round(shown, 2), f"{b['id']}: {label} is on screen {first - shown:.1f}s "
                               f"before the narration says it (at {mmss(first)})",
                               "hold the pill or kicker alone until the land word; open the card no more than ~1 s "
                               "before the figure is spoken", "major", b["id"],
                               {"lead": round(first - shown, 2), "said": round(first, 2)}))
    return out


def lint_sync(plan: dict, words: Words, rules: dict | None = None) -> list[Finding]:
    if not words:
        return []
    return sorted(term_sync(plan, words, rules) + figure_spoiler(plan, words, rules), key=lambda f: f.at)
