"""The shot planner end to end: `plan_shots` (inputs -> ShotPlan with a reason and the rejected alternatives per
shot) and `realize` (ShotPlan -> RenderPlan, media in the public dir).

    inp = load_lab_episode(...)              # or load_directed_episode(...)
    shotplan, report = plan_shots(inp)       # deterministic; the LLM pass is optional (llm=...)
    rp = realize(shotplan, public_dir)       # RenderPlan (render/build_plan's format), media made on the way

The repair loop: after the search, the realised plan is linted exactly as `python -m studio.editorial.plan_lint`
lints it. A finding the search could not see (a camera-share shortfall, a term that lands late) bans the offending
(unit, move) and the search runs again, up to `repair_rounds` times. What still breaks a budget after that is
either a sourcing request (no real picture or footage left: `send_back_to="sourcing"`) or a reported violation.
"""
from __future__ import annotations

import copy
import json
import re
from dataclasses import replace
from pathlib import Path

from ..editorial.variety import load_rules
from ..run.contracts import PlannedShot, SendBack, ShotPlan
from .intent import extract
from .model import Inputs, Unit
from .moves import Cand, finish
from .search import Pick, Planner, State
from .units import make_units

FPS = 30
END_CARD_S = 6.0


# ---------------------------------------------------------------- captions (port of the v8 recipe, generic)

# a caption line never ends on a word that leans on the next one ("one of its", "suspends a", "the cash a")
_LEANS = {"a", "an", "the", "of", "to", "in", "on", "at", "by", "for", "from", "with", "into", "onto", "and", "or",
          "but", "nor", "as", "than", "that", "its", "his", "her", "their", "our", "my", "your", "this", "these",
          "those", "which", "who", "whose", "is", "was", "were", "are", "be", "been", "had", "has", "have", "not",
          "no", "every", "each", "some", "about", "over", "under", "between", "per", "if", "so", "called", "named",
          "mr.", "mrs.", "dr.", "st."}


def _bare(w: str) -> str:
    return w.lower().strip("\"“”‘’()[]")


def caption_lines(timed: list, max_words: int = 5, max_chars: int = 34) -> list[list]:
    """One sentence's timed words grouped into caption lines (<= max_words): the cheapest set of breaks, where a
    break after punctuation is good, a break after a leaning word ("of", "a", "its") or inside a name ("Ira |
    Haupt") is bad, and a one-word line is worst ("tanks."). The greedy grouping it replaces cut "it suspends one of
    its", "a brokerage called Ira", and left one-word lines (salad_back)."""
    words = [w[0] for w in timed]
    n = len(words)
    if n == 0:
        return []

    def brk(i: int) -> float:          # the cost of ending a line after word i (not the sentence's last)
        w, nxt = words[i], words[i + 1]
        if w[-1] in ",;:\u2014" or w.endswith("--"):
            return 2.0 if w[:1].isupper() and nxt[:1].isupper() else -1.0   # "Bayonne, | New Jersey" is one name
        if _bare(w) in _LEANS:
            return 6.0
        if w[:1].isupper() and nxt[:1].isupper() and i > 0:
            return 6.0                  # inside a name
        if nxt[:1] in "(\u2014" or _bare(nxt) in {"percent", "million", "billion", "dollars", "cents"}:
            return 4.0
        return 1.0

    def line(a: int, b: int) -> float:  # words a..b-1 on one line
        k = b - a
        chars = sum(len(w) for w in words[a:b]) + k - 1
        c = {1: 9.0, 2: 1.5}.get(k, 0.0) if n > 1 else 0.0
        # a clause boundary inside a line ("its margin calls, the cash"): two thoughts on one line
        c += 2.0 * sum(1 for w, nx in zip(words[a:b - 1], words[a + 1:b])
                       if w[-1] in ",;:" and not (w[:1].isupper() and nx[:1].isupper()))
        return c + (3.0 if chars > max_chars else 0.0)

    best = [0.0] + [float("inf")] * n
    back = [0] * (n + 1)
    for b in range(1, n + 1):
        for a in range(max(0, b - max_words), b):
            c = best[a] + line(a, b) + (brk(b - 1) if b < n else 0.0)
            if c < best[b]:
                best[b], back[b] = c, a
    cuts, b = [], n
    while b > 0:
        cuts.append((back[b], b))
        b = back[b]
    return [timed[a:b] for a, b in reversed(cuts)]


def build_captions(inp: Inputs) -> list[dict]:
    """Word-highlight caption lines from the display script (numerals, as a viewer reads), timed by the spoken
    words: <= 5 words a line, broken at punctuation."""
    from ..captions import time_display_words
    out = []
    for s in inp.sentences:
        said = [(w, a, b) for w, a, b in inp.words[s.i0:s.i1]]
        if not said:
            continue
        shown = s.display.split() or s.text.split()
        timed = time_display_words(shown, said)
        for x in caption_lines(timed):
            out.append({"text": " ".join(w for w, *_ in x), "words": [[w, round(a, 3), round(b, 3)] for w, a, b in x]})
    return out


# ---------------------------------------------------------------- the end card

def end_candidate(inp: Inputs, units: list[Unit], R: dict) -> tuple[Cand, tuple[float, float]]:
    span = (units[-1].end, units[-1].end + END_CARD_S)
    c = Cand("", "", "graphic", "title_card", {"kicker": "Line Item", "title": inp.title[:80],
                                                  "subtitle": "Sources and photo credits in the description"},
             None, [], 1.0, "the end card under the end screen", designed=False, camera="none")
    u = copy.copy(units[-1])
    u.start, u.end = span
    c = finish(c, u, R)
    c.move = "end_card"    # the lint classifies the plan's last beat as the end card
    return c, span


# ---------------------------------------------------------------- explanations

def _why_not(bad: str) -> str:
    return {"reuse": "picture already used", "hold": "would hold past its cap", "hero_spacing": "accent card < 45 s ago",
            "text_cards": "the act's text card is spent", "plate_spacing": "a plate < 60 s ago",
            "back_to_back": "same component as the shot before", "text_repeat": "repeats on-screen text",
            "figure_repeat": "this figure was just on screen", "real_gap": "would leave > 45 s without a real picture",
            "footage_gap": "would leave > 90 s without footage", "window": "breaks a 60 s / 2 min variety window",
            "reserve": "spends a real picture the last act needs", "banned": "banned by the lint repair",
            "clip_near": "the same clip < 60 s ago (another offset)", "clip_cap": "this clip has carried its share of the film",
            "literal_wrong": "a literal picture that does not show the line's idea (last resort only)",
            "repair": "breaks a QC send-back repair for this shot", "no_candidate": "nothing fits this line"}.get(bad, bad)


def _alternatives(P: Planner, st: State, u: Unit, chosen: Cand, n: int = 2) -> list[dict]:
    rows = P.evaluate(st, u)
    seen = {(chosen.move, chosen.asset)}
    best = sorted(rows, key=lambda r: (bool(r[3]), -r[1]))
    mine = next((r[1] for r in rows if (r[0].move, r[0].asset) == (chosen.move, chosen.asset)), None)
    out = []
    for c, s, _join, bad in best:
        k = (c.move, c.asset)
        if k in seen:
            continue
        seen.add(k)
        why = ", ".join(_why_not(b) for b in bad.split(", ")) if bad else (
            (f"scored {s:.2f} vs {mine:.2f} (relevance net of pace/variety pressure)" if s < mine else
             f"scored {s:.2f} vs {mine:.2f} locally but lost in the beam: the shots after it fit worse")
            if mine is not None
            else "scored lower in sequence")
        out.append({"move": c.move, "component": c.component or c.kind, "asset": c.asset, "score": round(s, 2),
                    "why": c.why[:120], "why_not": why})
        if len(out) >= n:
            break
    return out


# ---------------------------------------------------------------- plan_shots

def _shots_of(P: Planner, final: State, units: list[Unit], end: tuple[Cand, tuple[float, float]]) -> list[PlannedShot]:
    shots = []
    for p, before in P.replay(final):
        u = units[p.unit]
        c = p.cand
        if p.join == "merge" and shots and shots[-1].component == "hero_number":
            # two figures the line sets against each other (search._joinable "merge"): the last card becomes one
            # comparison over both lines, each side landing on its own word; no second card back to back
            a = shots[-1]
            fa = next((g for g in units[[x.id for x in units].index(a.unit)].intent.figures
                       if g.value == (a.props or {}).get("value")), None)
            pair = P._pair(fa, c.figure) if fa is not None and c.figure is not None else None
            if pair is not None:
                a.end = round(p.end, 3)
                a.component, a.move = "comparison", "chart_versus"
                a.family = P.R["_family_of"].get("chart_versus", a.family)
                a.props = pair
                a.syncs = [{"event": "land", "target": "left", "t": round(fa.t0, 3)},
                           {"event": "land", "target": "right", "t": round(c.figure.t0, 3)}]
                a.asset = None
                a.carry, a.sequence = None, None
                a.reason = (f"{pair['left']['label']} {pair['left'].get('caption', '')} against "
                            f"{pair['right']['label']} {pair['right'].get('caption', '')}: one comparison card over "
                            f"{a.unit} and {u.id}, each figure on its word")
                a.text = f"{a.text} {u.text}".strip()
                continue
        shots.append(PlannedShot(
            id=u.id, start=round(p.start, 3), end=round(p.end, 3), move=c.move, family=c.family,
            component=c.component or "", kind=c.kind, props=c.props,
            syncs=[{"event": e, "target": t, "t": round(x, 3)} for e, t, x in c.syncs],
            carry={"join": p.join} if p.join == "carry" else None,
            sequence="join" if p.join == "sequence" else None,
            camera={"style": c.camera, "designed": c.designed}, asset=c.asset,
            reason=c.why + (f"; {note}" if (note := (P.repairs.note(u) if P.repairs else "")) else ""),
            alternatives=_alternatives(P, before, u, c),
            costs={"score": round(p.score, 3), "relevance": round(c.relevance, 3)},
            media=dict(c.media), credit=c.credit, callback=c.callback,
            captions_off=list(c.captions_off) if c.captions_off else None, unit=u.id, text=u.text))
    ec, (a, b) = end
    shots.append(PlannedShot(id="end", start=round(a, 3), end=round(b, 3), move=ec.move, family=ec.family,
                             component=ec.component, props=ec.props, reason=ec.why, unit="end",
                             camera={"style": "none", "designed": False}))
    return shots


def _media_files(inp: Inputs, shots: list[PlannedShot]) -> None:
    """Resolve each shot's media to files (the plan stage reads only the ShotPlan)."""
    assets = {a.id: a for a in inp.assets}
    evs = {e.id: e for e in inp.evidence}
    for s in shots:
        m = s.media
        if not m:
            continue
        if m.get("asset") in assets:
            a = assets[m["asset"]]
            m.update({"file": str(a.file), "archive": a.archive, "kind": a.kind})
        if m.get("evidence") in evs:
            e = evs[m["evidence"]]
            m.update({"capture": str(e.capture) if e.capture else None, "rects": e.rects or None,
                      "page": str(e.page) if e.page else None, "page_rects": e.page_rects or None})
        if s.kind == "video":
            m["seconds"] = round(s.end - s.start, 3)


def plan_shots(inp: Inputs, *, rules: dict | None = None, beam: int = 16, repair_rounds: int = 3, llm=None,
               public_dir: Path | None = None, embed: bool = True, worlds: bool = True, issues=(),
               previous: list[dict] | None = None, repairs_store: Path | None = None,
               say=print) -> tuple[ShotPlan, dict]:
    """The whole planner: units, intents (+ the optional model pass), candidates, beam search, the lint repair
    loop. Returns the ShotPlan and a report (rounds, relaxations, lint counts, spend).

    `issues`: QC findings sent back to the planner (SendBack), with `previous` the plan QC saw (its shots as
    dicts): each becomes repair constraints on its unit(s) (studio/planner/repair.py), hard in the search."""
    R = rules or load_rules()
    units = make_units(inp)
    extract(inp, units)
    repairs = None
    if issues:
        from .repair import from_issues
        repairs = from_issues(issues, units, R, previous=previous, store=repairs_store)
        say(f"shot planner: {len(issues)} QC send-back(s) -> {len(repairs.items)} repair constraint(s)")
    spend = 0.0
    if llm is not None:
        from .llm import label_units
        spend = label_units(inp, units, llm, say=say)
    ec, span = end_candidate(inp, units, R)
    relevance = None
    if embed:
        from .embed import Relevance
        relevance = Relevance.load(inp, units, say=say)
        say("picture relevance: " + ("CLIP (picture + caption), tags as a prior" if relevance else "tags only"))
    banned: set = set()
    rounds = []
    best = None
    for rnd in range(repair_rounds + 1):
        P = Planner(inp, units, R, beam=beam, end_card=span, banned=banned, relevance=relevance, repairs=repairs)
        P.end_cand = ec
        if worlds:
            from ..look import WorldPressure
            P.look = WorldPressure(R)
        final = P.run()
        shots = _shots_of(P, final, units, (ec, span))
        from .typecards import assign_treatments
        assign_treatments(shots, units)      # each type card's house treatment, by its line's role
        follow_spine(inp, shots)
        name_spine_lands(inp, shots)         # each part lands on its word (diagram_layout.named_lands)
        keep_pipe_exits(shots)               # the exits stay once shown (before the pipe's lands are named)
        name_pipe_lands(inp, shots)          # ... and each Money Pipe part
        _media_files(inp, shots)
        sp = _shotplan(inp, units, shots, final, R)
        found, stats = lint_shotplan(sp, inp, R, public_dir=public_dir)
        major = [f for f in found if f.severity in ("critical", "major")]
        rounds.append({"round": rnd + 1, "major": len(major), "relaxed": len(final.relaxed),
                       "checks": sorted({f.check for f in major})})
        say(f"shot planner round {rnd + 1}: {len(shots)} shots, {len(major)} blocking lint findings, "
            f"{len(final.relaxed)} relaxations")
        if best is None or len(major) < best[2]:
            best = (sp, final, len(major), found, stats)
        if not major:
            break
        new = set()
        by_id = {s.id: s for s in shots}
        for f in major:
            s = by_id.get(f.beat)
            if s is None or s.id == "end":
                continue
            new.add((int(s.unit[1:]) - 1, s.move))
        if not new - banned:
            break
        banned |= new
    sp, final, n_major, found, stats = best
    if worlds:
        # the look system: one world per shot under the range rules (studio/look.py); realize writes them
        from ..look import assign_worlds, sequence_locks, specs_for
        from .moves import STAGE_WORLDABLE
        assign, wrep = assign_worlds(sp.shots, [tuple(c) for c in sp.chapters] or None, R=R,
                                     fixed=sequence_locks(sp.shots, STAGE_WORLDABLE))
        sp.stats["world_specs"] = specs_for(assign, wrep)
        sp.stats["worlds"] = {k: v for k, v in wrep.items() if k != "chapter_of"}
        say(f"worlds: {wrep['world_share']}, light {wrep['light_share']:.0%}, {len(wrep['violations'])} range violation(s)")
    sp.stats.update({"rounds": rounds, "lint": {"major": n_major, "by_check": _count(found)},
                     "family_share": stats.get("family_share"), "designed_camera_share":
                         stats.get("designed_camera_share"), "llm_usd": round(spend, 4),
                     "picture_relevance": "clip" if relevance is not None else "tags"})
    if repairs:
        sp.stats["repairs"] = repairs.summary()
    return sp, {"rounds": rounds, "relaxed": list(final.relaxed), "spend": spend, "findings": found, "stats": stats}


def follow_spine(inp: Inputs, shots) -> int:
    """A spotlight right after a cut-in on the same spine state continues that camera (moves.spine_follow sets its
    from_focus to the cut-in): the renderer pans on from A's camera instead of cutting back to the rest and pushing
    in again (salad u063 > u064). Returns how many shots it set."""
    from .moves import spine_follow
    n = 0
    for a, b in zip(shots, shots[1:]):
        if a.component == b.component == "spine_diagram" and abs(a.end - b.start) < 0.05:
            nb = spine_follow(inp.diagram, a.props, b.props)
            if nb is not b.props:
                b.props = nb
                n += 1
    return n


def _spoils(spec: dict, y: dict, at: float, start: float, end: float, said, R: dict) -> bool:
    """Whether a land named_lands would add reads, to the plan lint's term_sync, as a spoiler (the part's words said
    more than lead_max_s later) or a major lag: a part nothing in the shot names that ripples in on the state's word
    while the narration names it seconds on (ep02 u022 EMPTY ANYWAY 10 s early) keeps its own staggered timing."""
    from ..editorial.sync_lint import _element_text, _figures, mentions
    text = _element_text(spec, y.get("target"))
    if not text or not said:
        return False
    hits = mentions({"text": text, "figures": _figures(text)}, said, start - R["search_before_s"], end + R["search_after_s"])
    if not hits:
        return False
    d = at - min(hits, key=lambda h: abs(h - at))
    return d < -R["lead_max_s"] or d > 2 * R["lag_max_s"] + 0.4


def name_spine_lands(inp: Inputs, shots, fps: int = 30) -> int:
    """Each spine shot lands its parts on their words (spine-comp 48ee62a: the renderer lands a word-timed change
    SYNC_LAG_F after its word): diagram_layout.named_lands adds a land targeted at each part the line names, one the
    3 s before named plays on the cut (ep02 u057 SPENT), the big unnamed changes ripple from the state's word. A
    state change with no land of its own takes the cut as its word (ep02 u103 S8 > S9). The words are the captions'
    (what `python -m studio.diagrams sync` reads). Returns how many syncs it added."""
    from ..schemas import diagram_layout as L
    from ..schemas.diagram import DiagramSpec
    words = [(str(w[0]), round(float(w[1]) * fps)) for c in build_captions(inp) for w in c.get("words") or []]
    said = list(getattr(inp, "words", None) or [])
    R = load_rules()["sync"]
    cache: dict[int, object] = {}
    names_of: dict[int, dict] = {}
    added = 0
    for s in shots:
        p = s.props if isinstance(s.props, dict) else None
        if s.component != "spine_diagram" or p is None or not isinstance(p.get("spec"), dict):
            continue
        key = id(p["spec"])
        if key not in cache:
            try:
                cache[key] = L.compile_spec(DiagramSpec.model_validate(p["spec"]))
            except Exception:
                cache[key] = None
        spec = cache[key]
        if spec is None:
            continue
        f0 = round(s.start * fps)
        n = round(s.end * fps) - f0
        if p.get("from_state") and p.get("from_state") != p.get("state") and \
                not any(y["event"] == "land" and not y.get("target") for y in s.syncs):
            s.syncs.append({"event": "land", "target": None, "t": round(s.start, 3)})   # the change plays on the cut
            added += 1
        old = [{"frame": max(0, round((float(y["t"]) - s.start) * fps)), "event": y["event"], "target": y.get("target")}
               for y in s.syncs]
        ws = [(t, f - f0) for t, f in words if f0 - 3 * fps <= f < f0 + n]
        try:
            new = L.named_lands(spec, p, old, ws, n, fps)[len(old):]
        except Exception:
            continue
        names = names_of.setdefault(key, L.part_names(spec))
        # a land on a word the shot says is the part's own (u022 interest on "bank"); only a rippled one, or one on
        # the cut, is kept off a spoiler
        new = [y for y in new if y["frame"] in L.said_at(ws, names.get(y["target"], []))
               or not _spoils(p["spec"], y, s.start + y["frame"] / fps, s.start, s.end, said, R)]
        for y in new:
            s.syncs.append({"event": "land", "target": y["target"], "t": round(s.start + y["frame"] / fps, 3)})
        added += len(new)
    return added


# the Money Pipe's parts as MoneyPipe.tsx's state table draws them (tools/pipe_parity.py shape_of), by element id (the
# ids the pipe already keys its accent and data-part on): each part's value in state k (1..9); a part whose value
# changes between from_state and state enters or moves in the shot
PIPE_PARTS = {"outlet": lambda k, x: -1 if 2 <= k <= 7 else 1, "exits": lambda k, x: int(k >= 3 or x),
              "box": lambda k, x: int(k >= 3), "valve": lambda k, x: int(k >= 4), "ledger": lambda k, x: int(4 <= k < 8),
              "ownership": lambda k, x: int(k >= 4), "thread": lambda k, x: int(5 <= k <= 7),
              "door": lambda k, x: int(k >= 5), "dial": lambda k, x: int(k >= 6), "card": lambda k, x: int(k >= 6),
              "counter": lambda k, x: int(k == 7), "gauge": lambda k, x: int(k >= 9)}


def pipe_part_names() -> dict[str, list[tuple[str, ...]]]:
    """What the narration calls each pipe part (MONEY_PIPE_ELEMENTS aliases; the exits by any exit's words)."""
    from .inputs import MONEY_PIPE_ELEMENTS
    out = {e: sorted({tuple(a.lower().split()) for a in el.aliases}) for e, el in MONEY_PIPE_ELEMENTS.items()}
    out["exits"] = sorted({q for k in out if k.startswith("exit:") for q in out[k]} | {("exits",), ("fears",)})
    return out


def pipe_changes(props: dict) -> list[str]:
    """The pipe parts that enter or move in a shot (not a build, not a part leaving): from_state's table to state's,
    props.hide held back, props.reveal played."""
    names = [f"S{i}" for i in range(1, 10)]
    st, fr = props.get("state"), props.get("from_state")
    if st not in names or fr not in names:
        return []
    k1, k0 = names.index(st) + 1, names.index(fr) + 1
    x1 = bool(props.get("exits"))
    x0 = props.get("exits") == "shown" or (x1 and fr != st)   # 'shown': on screen already (MoneyPipe exitsFrom)
    hide, rev = set(props.get("hide") or ()), set(props.get("reveal") or ())
    out = []
    for e, f in PIPE_PARTS.items():
        a, b = f(k0, x0), f(k1, x1)
        if e in hide:
            continue
        if e in rev or (a != b and (b != 0 or e == "outlet")):
            out.append(e)
    return out


def keep_pipe_exits(shots) -> int:
    """The exits stay once on screen: a later Money Pipe scene that opens before S3 (where the state table has no
    exits) says `exits: "shown"`, so they are drawn on the cut and never build in again. Was: ep01 u047 (S2 -> S2)
    dropped the exits u046 had just lit and rebuilt them, and u049 (S2 -> S3) made them enter again on "vault"
    (kit-fix3 census, join_drop). Returns how many scenes it marked."""
    names = [f"S{i}" for i in range(1, 10)]
    seen, n = False, 0
    for s in shots:
        p = s.props if isinstance(s.props, dict) else None
        if s.component != "money_pipe" or p is None or p.get("state") not in names:
            continue
        fr = p.get("from_state") if p.get("from_state") in names else p["state"]
        if seen and names.index(fr) < 2 and p.get("exits") != "shown":
            p["exits"] = "shown"
            n += 1
        seen = seen or bool(p.get("exits")) or names.index(p["state"]) >= 2
    return n


def name_pipe_lands(inp: Inputs, shots, fps: int = 30) -> int:
    """Each Money Pipe part lands on its word, as name_spine_lands does for the spine (spine-comp's pipe audit,
    tools/pipe_parity.py: ep01 u046's exits landed 0.4 s before "worth less", timed to the state's word): a land
    targeted at the part (its element id, the key MoneyPipe.tsx's sync.targetFrame('land', part) reads) on the first
    time the shot says its name; named in the 3 s before, on the cut; named nowhere near, RIPPLE_F apart from the
    state's own land. Returns how many it added."""
    from ..schemas import diagram_layout as L
    words = [(str(w[0]), round(float(w[1]) * fps)) for c in build_captions(inp) for w in c.get("words") or []]
    names = pipe_part_names()
    added = 0
    for s in shots:
        p = s.props if isinstance(s.props, dict) else None
        if s.component != "money_pipe" or p is None:
            continue
        parts = pipe_changes(p)
        if not parts:
            continue
        f0 = round(s.start * fps)
        n = round(s.end * fps) - f0
        ws = [(t, f - f0) for t, f in words if f0 - 3 * fps <= f < f0 + n]
        have = {y.get("target") for y in s.syncs if y["event"] == "land" and y.get("target")}
        state = next((y for y in s.syncs if y["event"] == "land" and not y.get("target")), None)
        ripple = 0
        taken = [round(float(y["t"]) * fps) for y in s.syncs if y["event"] == "land" and y.get("target")]
        for e in parts:
            if e in have:
                continue
            hits = L.said_at(ws, names.get(e, []))
            inside = [h for h in hits if -L.CUT_GRACE_S * fps <= h < n]
            if inside:
                t = s.start + max(0, inside[0]) / fps
            else:
                if any(-3 * fps <= h < 0 for h in hits):
                    t = s.start
                elif state is not None:
                    t, ripple = float(state["t"]) + ripple / fps, ripple + L.RIPPLE_F
                else:
                    continue
                # an unnamed part keeps RIPPLE_F frames from every land already placed, in whole frames: ep01
                # u059's door ripple sat 0.007 s after the thread's word land, the same frame (kit-fix3 census)
                f = round(t * fps)
                while any(abs(f - g) < L.RIPPLE_F for g in taken) and f + L.RIPPLE_F < f0 + n:
                    f = max(g for g in taken if abs(f - g) < L.RIPPLE_F) + L.RIPPLE_F
                t = f / fps
            taken.append(round(t * fps))
            s.syncs.append({"event": "land", "target": e, "t": round(t, 3)})
            added += 1
    return added


def _count(found) -> dict:
    out: dict[str, int] = {}
    for f in found:
        if f.severity in ("critical", "major"):
            out[f.check] = out.get(f.check, 0) + 1
    return out


def _shotplan(inp: Inputs, units: list[Unit], shots: list[PlannedShot], final: State, R: dict) -> ShotPlan:
    sendbacks, violations = [], []
    for t, what, where in final.relaxed:
        if what in ("real_gap", "footage_gap", "reserve"):
            kind = "moving footage" if what == "footage_gap" else "real pictures"
            sendbacks.append(SendBack(
                check="asset_scarcity", severity="major", send_back_to="sourcing", at_seconds=round(t, 1),
                beat_id=where if where.startswith("u") else None,
                message=f"not enough {kind} for the budget at {t:.0f}s ({where}): the planner relaxed {what}",
                repair=f"source more licensed {kind} for the stretch around {t:.0f}s", best_effort=True))
        else:
            violations.append(f"{t:.1f}s {where}: relaxed {what}")
    clips: dict[str, list[str]] = {}
    for s in shots:
        if s.kind == "video" and s.media.get("asset"):
            clips.setdefault(s.media["asset"], []).append(s.id)
    thin = {k: v for k, v in clips.items() if len(v) > 2}
    if thin:
        sendbacks.append(SendBack(
            check="footage_variety", severity="advisory", send_back_to="sourcing",
            message="the footage budget leans on few clips: " + ", ".join(f"{k} x{len(v)}" for k, v in thin.items()),
            repair="source more licensed moving footage (different subjects) so no clip carries more than two shots"))
    chapters = []
    seen = set()
    for u in units:
        if u.chapter not in seen and u.chapter_title:
            seen.add(u.chapter)
            chapters.append([round(max(0.0, u.start), 3), u.chapter_title])
    return ShotPlan(shots=shots, budgets=dict(R["budgets"]), violations=violations, video_id=inp.video_id,
                    title=inp.title, duration_s=round(shots[-1].end, 3), chapters=chapters,
                    captions=build_captions(inp), sendbacks=sendbacks)


def lint_shotplan(sp: ShotPlan, inp: Inputs | None, R: dict, *, public_dir: Path | None = None):
    """Realise without media (paths and sidecars only) and run the plan lint on it."""
    import tempfile
    from ..editorial.cut_qc import load_sidecars
    from ..editorial.plan_lint import lint
    with tempfile.TemporaryDirectory() as td:
        pub = Path(td)
        rp = realize(sp, pub, dry=True)
        plan = json.loads(rp.model_dump_json())
        side = load_sidecars(plan["beats"], pub)
        words = inp.words if inp is not None else []
        return lint(plan, words, side, R)


# ---------------------------------------------------------------- realize: ShotPlan -> RenderPlan

# Realisation repairs: QC findings the plan stage owns and can clear without choosing other shots
# (studio/planner/stage.run_plan maps each send-back to these).
REALIZE_REPAIRS = {
    "caption_reading": "caption_split",   # lines of <= 3 words, so no line reads faster than the house rate
    "caption_gap": "caption_all",         # caption every spoken line, also where the words are on screen
    "caption_sync": "caption_tight",      # each line up on its first word and held to its last
    "captions": "caption_all",
    "black_open": "hard_open",            # the first shot opens on frame 0 with no transition or entry delay
}


def realize(sp: ShotPlan, public_dir: Path, *, audio: str | None = None, dry: bool = False,
            bible_path: Path = Path("fixtures/channel_business.json"), fps: int = FPS,
            repairs: set[str] | frozenset = frozenset()):
    """The RenderPlan for a ShotPlan: media made (unless `dry`), frames, syncs, cameras, carries, sequences,
    chapter transitions, captions, the stage, the one-accent palette and the house motion. `repairs`: realisation
    repairs from QC send-backs (REALIZE_REPAIRS values)."""
    from ..editorial.palette_qc import unify_palette
    from ..motion import carry, house_motion, sequence
    from ..schemas.channel import ChannelBible
    from ..schemas.graphics import validate_props
    from ..schemas.render_plan import (RenderAudio, RenderBeat, RenderCamera, RenderCaption, RenderCaptionWord,
                                       RenderPlan, RenderSync)
    from ..schemas.stage import StageStyle
    from ..stage import render_stage
    from .media import Media

    M = Media(public_dir, fps=fps, dry=dry)
    f = lambda t: int(round(t * fps))
    beats = []
    chapter_starts = {round(c[0], 3) for c in sp.chapters[1:]}
    last_pipe_cam = None
    for i, s in enumerate(sp.shots):
        start = f(s.start)
        dur = max(1, f(s.end) - start)
        m = s.media or {}
        sync = [RenderSync(frame=min(dur - 1, max(0, f(x["t"]) - start)), event=x["event"],
                           target=None if x.get("target") is None else str(x["target"])) for x in s.syncs]
        cam = RenderCamera()
        common = dict(id=s.id, start_frame=start, duration_frames=dur, credit=s.credit, sync=sync, callback=s.callback)
        if s.kind == "video":
            src = M.clip(Path(m["file"]), m["asset"], float(m.get("offset", 0.0)), s.end - s.start,
                         archive=bool(m.get("archive")))
            beats.append(RenderBeat(kind="video", src=src, camera=cam, **common))
            continue
        if s.kind == "image":
            t = m.get("type")
            if t == "page":
                rel, (fx, fy) = M.page(Path(m["page"]) if m.get("page") else Path("/nonexistent"),
                                       m.get("page_rects") or [], m["evidence"])
                cam = RenderCamera(move="push_in", start_scale=1.0, end_scale=1.32, ease="easeInOut",
                                   delay_frames=f(0.4), focus_x=fx, focus_y=fy)
            elif t == "print":
                rel = M.print_(Path(m["file"]), m["asset"])
                cam = RenderCamera(move="push_in", start_scale=1.0, end_scale=1.07, ease="easeInOut")
            else:
                rel = M.still(Path(m["file"]), m["asset"], archive=bool(m.get("archive")))
                cam = RenderCamera(move="push_in", start_scale=1.02, end_scale=1.1, ease="easeInOut")
            beats.append(RenderBeat(kind="image", src=rel, camera=cam, **common))
            continue
        props = dict(s.props)
        comp = s.component
        t = m.get("type")
        if t == "photo":
            props["src"] = M.photo(Path(m["file"]), m["asset"], archive=bool(m.get("archive")))
        elif t == "plate":
            props = {**M.plate(Path(m["file"])), **{k: v for k, v in props.items() if k not in ("src",)}}
        elif t == "thumb" and comp == "doc_quote":
            th = M.thumb(m["evidence"], capture=m.get("capture"), rects=m.get("rects"), page=m.get("page"),
                         page_rects=m.get("page_rects"))
            if th:
                props["thumb_src"], props["thumb_mark"] = th
        if comp == "money_pipe":
            # the camera from the drawing's bounds (framing.py): no node cut at the frame edge, wide shots filled;
            # a chained scene opens exactly where the last pipe scene closed
            from .framing import pipe_cam
            c1 = pipe_cam(props)
            if c1 is not None:
                props["cam"] = list(c1)
                c0 = last_pipe_cam if (props.get("from_state") or props.get("from_focus")) else None
                if c0 is None and props.get("from_focus"):
                    c0 = pipe_cam(props, focus_key="from_focus")
                if c0 is not None:
                    props["from_cam"] = list(c0)
                last_pipe_cam = c1
            else:
                last_pipe_cam = None
        props = validate_props(comp, props)
        style = (s.camera or {}).get("style")
        if style == "push" and comp not in ("money_pipe", "spine_diagram"):
            land = min((x.frame for x in sync), default=0)
            cam = RenderCamera(move="push_in", start_scale=1.0, end_scale=1.045 if comp != "illustration_plate" else 1.03,
                               ease="easeInOut", delay_frames=min(land, max(0, dur - 30)), focus_x=0.5, focus_y=0.46)
        beats.append(RenderBeat(kind="graphic", graphic={"component": comp, "props": props}, camera=cam, **common))
    # transitions: a chapter opens on a dip (not into a carry or the first shot)
    for b, s in zip(beats, sp.shots):
        if round(s.start, 3) in chapter_starts and not s.carry:
            b.transition_in = "dip_to_black"
            b.transition_frames = 12
    bible = ChannelBible.model_validate_json(Path(bible_path).read_text())
    stage = render_stage(StageStyle(), [(c[0], c[1]) for c in sp.chapters], fps=fps)
    palette = unify_palette(bible.palette.model_dump() if hasattr(bible.palette, "model_dump") else dict(bible.palette),
                            stage.model_dump() if stage is not None else None)
    caps = []
    lines = sp.captions
    if "caption_split" in repairs:
        lines = [{"text": " ".join(w[0] for w in c["words"][k:k + 3]), "words": c["words"][k:k + 3]}
                 for c in sp.captions for k in range(0, len(c["words"]), 3)]
    tail = 0.0 if "caption_tight" in repairs else 0.15
    for c in lines:
        ws = c["words"]
        a, b = ws[0][1], ws[-1][2]
        # Every spoken line is captioned, also while a document is read verbatim (shot.captions_off marks that
        # span). Dropping those lines left 3.2-3.5 s of narration uncaptioned under salad_back's doc pulls (QC
        # caption_gap, 529 s and 562.9 s): the burned-in track vanished mid-sentence, and a "verbatim" read only
        # needs four shared content words ("...creditor banks make an arrangement" over "...entered into an
        # agreement"). The `caption_all` repair is now the default.
        caps.append(RenderCaption(start_frame=f(a), end_frame=max(f(a) + 1, f(b + tail) + (1 if tail == 0 else 0)),
                                  text=c["text"],
                                  words=[RenderCaptionWord(text=w, start_frame=f(x), end_frame=max(f(x) + 1, f(y)))
                                         for w, x, y in ws]))
    for x, y in zip(caps, caps[1:]):
        x.end_frame = max(x.start_frame + 1, min(x.end_frame, y.start_frame))
    rp = RenderPlan(video_id=sp.video_id or "planned", fps=fps, duration_frames=f(sp.duration_s), palette=palette,
                    typography=bible.typography, beats=beats, captions=caps, burn_in_captions=True,
                    caption_style="word_highlight", caption_preset="documentary", brand=bible.brand, stage=stage,
                    audio=[RenderAudio(src=audio)] if audio else [])
    rp = house_motion(rp)
    if "hard_open" in repairs and rp.beats:
        b0 = rp.beats[0]
        b0.transition_in = "hard_cut"
        b0.transition_frames = None
        if b0.camera is not None and getattr(b0.camera, "delay_frames", 0):
            b0.camera.delay_frames = 0
    # continuity: carries the planner chose, then camera worlds over runs of contiguous stage scenes
    order = [s for s in sp.shots]
    for k, s in enumerate(order):
        if s.carry and k:
            prev = order[k - 1]
            src = "highlight" if prev.component == "doc_quote" else "figure"
            try:
                rp = carry(rp, s.id, src, "figure")
            except ValueError:
                pass
    # the look system: the worlds the planner chose (studio/look.py); a camera world (sequence) is one navy set, so
    # only Vault scenes may join one
    world_specs = (sp.stats or {}).get("world_specs") or {}
    runs, cur = [], []
    carried = {s.id for s in order if s.carry} | {order[k - 1].id for k, s in enumerate(order) if s.carry and k}
    for b, s in zip(rp.beats, order):
        ok = (b.kind == "graphic" and s.component in WORLD_COMPONENTS and s.id not in carried
              and b.transition_in == "hard_cut" and world_specs.get(s.id, {}).get("name", "vault") == "vault")
        if ok and cur and (len(cur) < 3 or (s.sequence and len(cur) < 5)):
            cur.append(b.id)
        elif ok:
            if len(cur) >= 2:
                runs.append(cur)
            cur = [b.id]
        else:
            if len(cur) >= 2:
                runs.append(cur)
            cur = []
    if len(cur) >= 2:
        runs.append(cur)
    for run in runs:
        rp = sequence(rp, run, direction="right")
        data = rp.model_dump()
        for b in data["beats"]:
            if b["id"] in run:
                b["camera"] = RenderCamera().model_dump()   # the world's camera films them
        rp = RenderPlan.model_validate(data)
    if world_specs:
        from ..look import apply_worlds
        rp = RenderPlan.model_validate(apply_worlds(rp.model_dump(), world_specs))
    return rp


# Stage scenes that may share one camera world (not the diagram: its chain carries its own focus travel; not
# plates or the end card)
WORLD_COMPONENTS = {"hero_number", "photo_prop", "portrait_frame", "doc_quote", "comparison", "bar_chart", "timeline",
                    "portrait_roster", "name_wall"}


def shotlist_md(sp: ShotPlan, report: dict | None = None) -> str:
    """The human-readable shot list: one row per shot with its reason and the top rejected alternatives."""
    from ..editorial.variety import mmss
    lines = [f"# {sp.title or sp.video_id}: shot list ({len(sp.shots)} shots, {mmss(sp.duration_s)})", "",
             "Planned by `studio.planner` from the narration, words.json, facts/evidence, the asset manifests and the "
             "diagram model: no hand shot list. Each shot: the move, why, and the two best rejected alternatives.", ""]
    if sp.sendbacks:
        lines += ["## Sourcing requests", ""] + [f"- {x.message} -> {x.send_back_to}: {x.repair}" for x in sp.sendbacks] + [""]
    if sp.violations:
        lines += ["## Relaxed constraints", ""] + [f"- {v}" for v in sp.violations] + [""]
    chap = {round(c[0], 3): c[1] for c in sp.chapters}
    lines += ["## Shots", ""]
    for s in sp.shots:
        if round(s.start, 3) in chap:
            lines += ["", f"### {chap[round(s.start, 3)]}", ""]
        what = s.asset or ""
        p = s.props or {}
        if s.component == "hero_number":
            v = p.get('value', p.get('text', ''))
            if isinstance(v, float):
                v = f"{v:,.{int(p.get('decimals', 0))}f}"
            what = f"{p.get('prefix', '')}{v}{p.get('suffix', '')}".strip()
        elif s.component == "doc_quote":
            what = f"\"{(p.get('highlight') or '')[:50]}\""
        elif s.component in ("money_pipe", "spine_diagram"):
            what = f"{p.get('from_state', '')}->{p.get('state')} focus {p.get('from_focus', '')}->{p.get('focus', 'all')}"
        join = " (carry)" if s.carry else (" (world)" if s.sequence else "")
        lines.append(f"- **{mmss(s.start)} {s.id}** `{s.move}`{join} {what}  \n"
                     f"  _\"{s.text[:90]}\"_  \n  why: {s.reason}")
        if s.alternatives:
            alts = "; ".join(f"`{a['move']}` {(a.get('asset') or '')} ({a['why_not']})" for a in s.alternatives)
            lines.append(f"  not: {alts}")
    return "\n".join(lines) + "\n"


__all__ = ["plan_shots", "realize", "lint_shotplan", "shotlist_md", "build_captions", "end_candidate"]
