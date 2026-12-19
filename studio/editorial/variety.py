"""Variety lint on a render plan, before anything renders (checks V1 and V4 of docs/audit/VISUAL_AUDIT.md §6.2).

Every beat is mapped onto the shot-move vocabulary in studio/craft/variety.yaml (about 30 moves in 7 families:
evidence, mechanism, number, people, place_time, world, punctuation), then the cut is measured against the
budgets in the same file:

- per 60 s window: distinct moves and families (`variety_window`);
- the longest stretch with no real picture, and with no real moving footage (`variety_gap`), plus the moving
  footage share of the runtime;
- one family's share of any 2 min window (`variety_share`);
- hero-card inflation: accent-field cards closer than 45 s, more than one text-only card per act (`hero_spacing`);
- the same component back to back outside a diagram chain, a carry or a camera sequence (`back_to_back`);
- hold caps by move, and the "change every 6 s" rule for diagrams, from the plan's own change events (cut, sync
  events, state changes) (`hold_cap`, `change_cadence`);
- the same on-screen text shown twice unless it is a marked callback 90 s or more later with a new highlight
  (`text_repeat`, V4);
- the share of non-footage beats with a designed camera move (`camera_ratio`);
- ground changes per 60 s and the same left/right composition slot three beats in a row (minor).

`lint_plan(plan)` returns (findings, stats); it reads nothing but the plan (and clip sidecars when given), so it
runs in milliseconds and can gate a render. The shot planner should import `classify`, `load_rules` and the
budget functions and treat the same rules as hard constraints.
"""
from __future__ import annotations

import difflib
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from .cut_qc import GENERATED_KINDS, Finding

RULES_PATH = Path(__file__).resolve().parents[1] / "craft" / "variety.yaml"


@lru_cache(maxsize=4)
def _load(path: str) -> dict[str, Any]:
    import yaml
    data = yaml.safe_load(Path(path).read_text()) or {}
    for k in ("families", "components", "budgets", "holds", "sync", "pixels"):
        if k not in data:
            raise ValueError(f"{path}: missing section {k!r}")
    fam_of = {}
    for fam, moves in data["families"].items():
        for m in moves:
            if m in fam_of:
                raise ValueError(f"{path}: move {m!r} is in two families")
            fam_of[m] = fam
    data["_family_of"] = fam_of
    bad = [m for m in data["components"].values() if m not in fam_of]
    if bad:
        raise ValueError(f"{path}: components map to unknown moves {bad}")
    return data


def load_rules(path: Path | str | None = None) -> dict[str, Any]:
    """The parsed variety.yaml (cached). Pass a path to lint against another rule set."""
    return _load(str(path or RULES_PATH))


def mmss(t: float) -> str:
    return f"{int(t // 60)}:{int(t % 60):02d}"


# ------------------------------------------------------------------------------------------- classify

@dataclass
class Shot:
    """One plan beat as the lint sees it."""
    id: str
    start: float
    end: float
    component: str
    move: str
    family: str
    provenance: str            # "real" | "generated" | "coded"
    designed_camera: bool
    carry: bool
    sequence: str | None
    callback: bool
    changes: list[float]       # seconds from the beat start at which the picture changes (0 = the cut)
    texts: list[str] = field(default_factory=list)
    highlight: str = ""
    slot: str | None = None    # "left" | "right" | None
    ground: str = "stage"      # "stage" | "accent" | "picture" | "paper"
    props: dict = field(default_factory=dict)
    sync: list[dict] = field(default_factory=list)

    @property
    def dur(self) -> float:
        return self.end - self.start

    @property
    def treatment(self) -> str:
        """A type card's house treatment (TypeCard.tsx: typed, turn, stamp); '' for the plain slab and every other
        shot. A typed card after a slab card is a different picture, not a repeat."""
        t = (self.props or {}).get("treatment") if self.move == "text_card" else None
        return t if t in ("typed", "turn", "stamp") else ""

    @property
    def variant(self) -> str:
        """The move as the repeat checks (variety_window, back_to_back) count it: text_card:<treatment>."""
        return f"{self.move}:{self.treatment}" if self.treatment else self.move

    @property
    def look(self) -> str:
        """The component as back_to_back counts it: hero_number:<treatment> for a treated type card."""
        return f"{self.component}:{self.treatment}" if self.treatment else self.component


TEXT_KEYS = ("text", "title", "quote", "headline")


def classify(beat: dict, sidecar: dict | None = None, rules: dict | None = None) -> tuple[str, str]:
    """(move, family) for a plan beat. The component picks a default move; props refine it (a diagram with a new
    state is a `diagram_change`, one framed on a focus a `diagram_punch`; a hero card with words and no figure a
    `text_card`; generated media a `plate_motion`)."""
    R = rules or load_rules()
    g = beat.get("graphic") or {}
    p = g.get("props") or {}
    comp = g.get("component")
    if comp:
        move = R["components"].get(comp, "photo_print")
        if comp in ("money_pipe", "spine_diagram"):
            if p.get("copies"):
                move = "diagram_compare"
            elif p.get("from_state") and p.get("from_state") != p.get("state"):
                move = "diagram_change"
            elif p.get("focus") not in (None, "", "all") or (p.get("light") and p.get("from_state")):
                move = "diagram_punch"   # a close-up, or a spotlight on the drawing as it stands
            else:
                move = "diagram_full"
        elif comp == "hero_number":
            if p.get("value") is None and p.get("text"):
                move = "text_card"
            else:
                move = "hero_ink" if p.get("tone") == "ink" else "hero_field"
        elif comp == "photo_prop" and (p.get("preset") == "archive"):
            move = "archive_print"
        elif comp == "macro_insert":
            move = "macro_ledger" if p.get("kind") in ("ledger", "receipt") else "macro_paper"
        elif comp == "route_map" and p.get("hubs") and not p.get("routes"):
            move = "geo_locator"
        elif comp == "bar_chart" and len(p.get("bars") or []) > 3:
            move = "chart_trend"
        elif comp == "title_card" and beat.get("_last"):
            move = "end_card"
    else:
        kind = (sidecar or {}).get("kind") or beat.get("kind")
        if kind in GENERATED_KINDS:
            move = "plate_motion"
        elif kind in ("image", "still"):
            move = "photo_print" if beat.get("credit") or (sidecar or {}).get("src") else "plate_scene"
        elif kind == "evidence":
            move = "doc_page_scan"
        elif kind == "print":
            move = "archive_print"
        else:
            move = "footage_full"
    return move, R["_family_of"].get(move, "world")


def provenance(beat: dict, move: str, sidecar: dict | None = None) -> str:
    """real (licensed or public-domain material), generated (an image or video model made it) or coded (drawn by
    the renderer)."""
    if move in ("plate_scene", "plate_motion", "plate_object"):
        return "generated"
    kind = (sidecar or {}).get("kind")
    if kind in GENERATED_KINDS:
        return "generated"
    if move in ("footage_full", "footage_detail", "photo_print", "archive_print", "portrait_frame", "roster",
                "quote_with_face"):
        g = beat.get("graphic") or {}
        if g and not (g.get("props") or {}).get("src") and not (g.get("props") or {}).get("people"):
            return "coded"
        return "real"
    return "coded"


def _changes(beat: dict, move: str, fps: int, rules: dict) -> list[float]:
    """Change events inside the beat, seconds from its start: the cut, each sync event (the first one is the card's
    own entry for moves with `entry_sync`), and a diagram's state change (on its land, else early in the shot)."""
    hold = rules["holds"].get(move) or rules["holds"]["default"]
    ev = sorted({max(0.0, float(s.get("frame", 0)) / fps) for s in beat.get("sync") or []})
    if hold.get("entry_sync") and ev:
        ev = ev[1:]
    p = (beat.get("graphic") or {}).get("props") or {}
    if move == "diagram_change" and not ev:
        ev = [min(1.0, beat["duration_frames"] / fps / 3)]
    if p.get("from_focus") and p.get("focus") and p.get("from_focus") != p.get("focus") and not ev:
        ev = [min(1.0, beat["duration_frames"] / fps / 3)]
    return [0.0] + [t for t in ev if t > 0.0]


def _designed_camera(beat: dict, rules: dict, seq_of: dict) -> bool:
    cam = (beat.get("camera") or {}).get("move") or "static"
    if cam not in rules.get("ambient_camera", ["static"]):
        return True
    if beat.get("carry") or beat["id"] in seq_of:
        return True
    p = (beat.get("graphic") or {}).get("props") or {}
    return bool(p.get("from_focus") and p.get("focus") and p.get("from_focus") != p.get("focus"))


def _slot(comp: str | None, p: dict) -> str | None:
    if comp == "doc_quote":
        return "left"
    side = p.get("side") or p.get("position")
    return side if side in ("left", "right") else None


def _ground(move: str, beat: dict) -> str:
    if move == "hero_field":
        return "accent"
    if not beat.get("graphic") or move in ("plate_scene", "plate_motion"):
        return "picture"
    return "stage"


def shots(plan: dict, sidecars: dict | None = None, rules: dict | None = None) -> list[Shot]:
    R = rules or load_rules()
    fps = plan["fps"]
    sidecars = sidecars or {}
    seq_of = {}
    for sq in plan.get("sequences") or []:
        for bid in sq.get("beats") or []:
            seq_of[bid] = sq.get("id") or ",".join(sq["beats"])
    out = []
    ordered = sorted(plan["beats"], key=lambda x: x["start_frame"])
    for b in ordered:
        if b is ordered[-1]:
            b = {**b, "_last": True}
        g = b.get("graphic") or {}
        p = g.get("props") or {}
        move, fam = classify(b, sidecars.get(b["id"]), R)
        texts = [str(p[k]).strip() for k in TEXT_KEYS if isinstance(p.get(k), str) and p.get(k).strip()]
        out.append(Shot(b["id"], b["start_frame"] / fps, (b["start_frame"] + b["duration_frames"]) / fps,
                        g.get("component") or b.get("kind", "?"), move, fam,
                        provenance(b, move, sidecars.get(b["id"])), _designed_camera(b, R, seq_of),
                        bool(b.get("carry")), seq_of.get(b["id"]), bool(b.get("callback")),
                        _changes(b, move, fps, R), texts, str(p.get("highlight") or ""), _slot(g.get("component"), p),
                        _ground(move, b), p, list(b.get("sync") or [])))
    return out


# --------------------------------------------------------------------------------------------- helpers

def _overlap(s: Shot, a: float, b: float) -> float:
    return max(0.0, min(s.end, b) - max(s.start, a))


def _windows(total: float, size: float, step: float) -> list[tuple[float, float]]:
    if total <= size:
        return [(0.0, total)]
    out, w = [], 0.0
    while w + size <= total + 1e-6:
        out.append((w, w + size))
        w += step
    if out[-1][1] < total - 1e-6:
        out.append((total - size, total))
    return out


def _runs(flags: list[tuple[tuple[float, float], Any]]) -> list[tuple[float, float, list]]:
    """Merge consecutive failing windows: [(start, end, [payloads])]."""
    out: list[tuple[float, float, list]] = []
    for (a, b), payload in flags:
        if payload is None:
            continue
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], b, out[-1][2] + [payload])
        else:
            out.append((a, b, [payload]))
    return out


def _gaps(cover: list[tuple[float, float]], total: float) -> list[tuple[float, float]]:
    """Uncovered stretches of [0, total] given covered intervals."""
    out, t = [], 0.0
    for a, b in sorted(cover):
        if a > t:
            out.append((t, a))
        t = max(t, b)
    if t < total:
        out.append((t, total))
    return out


# ----------------------------------------------------------------------------------------------- checks

def window_variety(S: list[Shot], total: float, R: dict) -> list[Finding]:
    B = R["budgets"]
    flags = []
    for a, b in _windows(total, B["window_s"], B["window_step_s"]):
        on = [s for s in S if _overlap(s, a, b) >= 0.5]
        moves, fams = {s.variant for s in on}, {s.family for s in on}
        bad = []
        if len(moves) < B["min_distinct_moves"]:
            bad.append(f"{len(moves)} moves ({', '.join(sorted(moves))})")
        if len(fams) < B["min_distinct_families"]:
            bad.append(f"{len(fams)} families ({', '.join(sorted(fams))})")
        flags.append(((a, b), "; ".join(bad) if bad else None))
    out = []
    for a, b, notes in _runs(flags):
        worst = min(notes, key=len)
        out.append(Finding("variety_window", round(a, 2), f"{mmss(a)}-{mmss(b)}: a {B['window_s']}s window shows only "
                           f"{worst} (needs >= {B['min_distinct_moves']} moves and >= {B['min_distinct_families']} "
                           "families)", "swap a beat in this stretch for another family: real footage, a portrait, "
                           "a map, a ledger post or a chart", "major", data={"span": [round(a, 1), round(b, 1)]}))
    return out


def gap_rules(S: list[Shot], total: float, R: dict) -> list[Finding]:
    B = R["budgets"]
    out = []
    for name, moves, limit, fix in (
            ("real picture", set(R["real_picture_moves"]), B["real_picture_every_s"],
             "place a real photo, portrait or clip of what the line names"),
            ("moving real footage", set(R["moving_footage_moves"]), B["moving_footage_every_s"],
             "source a real clip (footage first) for a concrete noun in this stretch")):
        cover = [(s.start, s.end) for s in S if s.move in moves and s.provenance == "real"]
        for a, b in _gaps(cover, total):
            if b - a > limit:
                out.append(Finding("variety_gap", round(a, 2), f"{mmss(a)}-{mmss(b)}: {b - a:.0f}s with no {name} "
                                   f"(budget: one every {limit:.0f}s)", fix, "major",
                                   data={"what": name, "span": [round(a, 1), round(b, 1)]}))
    moving = sum(s.dur for s in S if s.move in R["moving_footage_moves"] and s.provenance == "real")
    if total > 0 and moving / total < B["moving_footage_share_min"]:
        out.append(Finding("variety_gap", 0.0, f"moving real footage is {moving / total:.0%} of the runtime (target "
                           f">= {B['moving_footage_share_min']:.0%} for a story about real companies)",
                           "run footage-first sourcing for every concrete noun phrase before planning", "minor",
                           data={"what": "footage share", "share": round(moving / total, 3)}))
    return out


def share_rules(S: list[Shot], total: float, R: dict) -> list[Finding]:
    B = R["budgets"]
    caps = B.get("family_share_max_by_family") or {}
    by_fam: dict[str, list] = defaultdict(list)
    for a, b in _windows(total, B["share_window_s"], B["share_window_step_s"]):
        share = Counter()
        for s in S:
            share[s.family] += _overlap(s, a, b)
        for fam in R["families"]:
            cap = caps.get(fam, B["family_share_max"])
            v = share[fam] / max(1e-6, b - a)
            by_fam[fam].append(((a, b), round(v, 2) if v > cap else None))
    out = []
    for fam, flags in by_fam.items():
        cap = caps.get(fam, B["family_share_max"])
        for a, b, vals in _runs(flags):
            out.append(Finding("variety_share", round(a, 2), f"{mmss(a)}-{mmss(b)}: {fam} fills up to {max(vals):.0%} "
                               f"of a {B['share_window_s'] // 60:.0f}-minute window (cap {cap:.0%})",
                               f"replace some {fam} beats in this stretch with another family", "major",
                               data={"family": fam, "max_share": max(vals), "span": [round(a, 1), round(b, 1)]}))
    return out


def hero_rules(S: list[Shot], plan: dict, R: dict) -> list[Finding]:
    B = R["budgets"]
    out = []
    fields = [s for s in S if s.move == "hero_field"]
    for a, b in zip(fields, fields[1:]):
        if b.start - a.start < B["hero_field_spacing_s"]:
            out.append(Finding("hero_spacing", round(b.start, 2), f"{b.id}: accent-field hero card {b.start - a.start:.0f}s "
                               f"after {a.id} (at most one per {B['hero_field_spacing_s']:.0f}s)",
                               "post the figure to the ledger, or make it an ink card or a chart; keep the orange "
                               "field for the act's biggest number", "major", b.id))
    fps = plan["fps"]
    acts = sorted(c["start_frame"] / fps for c in ((plan.get("stage") or {}).get("chapters") or []))
    act_of = lambda t: sum(1 for x in acts if x <= t + 1e-6)
    cards: dict[int, list[Shot]] = defaultdict(list)
    for s in S:
        if s.move == "text_card":
            cards[act_of(s.start)].append(s)
    for act, cs in cards.items():
        for s in cs[B["text_cards_per_act"]:]:
            out.append(Finding("hero_spacing", round(s.start, 2), f"{s.id}: text-only card #{cs.index(s) + 1} in act "
                               f"{act} ({', '.join(c.id for c in cs)}); at most {B['text_cards_per_act']} per act",
                               "give the word an object (a ledger entry, a document, a picture) or cut it", "major", s.id))
    return out


def back_to_back(S: list[Shot], R: dict) -> list[Finding]:
    allowed = set(R["budgets"]["back_to_back_allowed_families"])
    out = []
    for a, b in zip(S, S[1:]):
        if a.look != b.look or b.family in allowed:
            continue
        if b.carry or (a.sequence and a.sequence == b.sequence) or b.callback:
            continue
        out.append(Finding("back_to_back", round(b.start, 2), f"{b.id} is a second {b.component} straight after {a.id}",
                           "cut away between them, or join them with a carry or a camera sequence", "major", b.id))
    return out


def hold_rules(S: list[Shot], R: dict) -> list[Finding]:
    out = []
    relief = R.get("camera_relief", 1.0)
    for s in S:
        h = R["holds"].get(s.move) or R["holds"]["default"]
        cap = h["cap"] * (relief if s.designed_camera else 1.0)
        pts = sorted(set(s.changes)) + [s.dur]
        gaps = [(b - a, a) for a, b in zip(pts, pts[1:])]
        longest, at = max(gaps) if gaps else (s.dur, 0.0)
        every = h.get("change_every_s")
        if every:
            if s.dur > cap:
                out.append(Finding("hold_cap", round(s.start, 2), f"{s.id} ({s.move}) holds {s.dur:.1f}s (cap {cap:.1f}s)",
                                   "split it: end the shot on its change and cut away", "major", s.id,
                                   {"move": s.move, "hold": round(s.dur, 2), "cap": cap}))
            if longest > every * (relief if s.designed_camera else 1.0):
                out.append(Finding("change_cadence", round(s.start + at, 2), f"{s.id} ({s.move}): {longest:.1f}s with no "
                                   f"state, focus or accent change (needs one every {every:.0f}s)",
                                   "land a state change, a punch-in or an accent move on the next element the narration "
                                   "names, or cut away", "major", s.id, {"move": s.move, "gap": round(longest, 2)}))
        elif longest > cap:
            out.append(Finding("hold_cap", round(s.start + at, 2), f"{s.id} ({s.move}) holds {longest:.1f}s without a "
                               f"change (cap {cap:.1f}s)", "split the beat, add a second sweep or a build on the next "
                               "sentence, or give it a camera move", "major", s.id,
                               {"move": s.move, "hold": round(longest, 2), "cap": cap}))
    return out


def _norm_text(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9$%.¢ ]", " ", t.lower())).strip()


def text_repeat(S: list[Shot], R: dict) -> list[Finding]:
    """V4: the same on-screen text twice. Allowed only for a beat marked callback, >= callback_min_gap_s after the
    first showing and with a different highlight."""
    B = R["budgets"]
    seen: list[tuple[str, Shot]] = []
    out = []
    for s in S:
        for t in s.texts:
            n = _norm_text(t)
            if len(n) < B["repeat_text_min_chars"]:
                continue
            for m, first in seen:
                if first.id == s.id:
                    continue
                r = difflib.SequenceMatcher(None, m, n, autojunk=False).ratio()
                if r < B["repeat_text_ratio"]:
                    continue
                gap = s.start - first.start
                ok = s.callback and gap >= B["callback_min_gap_s"] and _norm_text(s.highlight) != _norm_text(first.highlight)
                if not ok:
                    why = ("not marked a callback" if not s.callback else
                           f"only {gap:.0f}s after it" if gap < B["callback_min_gap_s"] else "with the same highlight")
                    out.append(Finding("text_repeat", round(s.start, 2), f'{s.id} shows "{t[:60]}" again, first shown in '
                                       f"{first.id} at {mmss(first.start)} ({why})",
                                       "cut to a different picture; a deliberate callback needs >= "
                                       f"{B['callback_min_gap_s']:.0f}s and an evolved treatment", "major", s.id,
                                       {"first": first.id, "ratio": round(r, 2)}))
                break
            else:
                continue
            break
        for t in s.texts:
            n = _norm_text(t)
            if len(n) >= B["repeat_text_min_chars"]:
                seen.append((n, s))
    return out


def camera_ratio(S: list[Shot], R: dict) -> list[Finding]:
    want = R["budgets"]["designed_camera_share_min"]
    pool = [s for s in S if s.move not in R["moving_footage_moves"]]
    if not pool:
        return []
    share = sum(s.designed_camera for s in pool) / len(pool)
    if share >= want:
        return []
    return [Finding("camera_ratio", 0.0, f"{share:.0%} of the {len(pool)} non-footage beats have a designed camera move "
                    f"(push, pan, carry, sequence or diagram focus travel); target >= {want:.0%}",
                    "plan carries between beats that share a figure or face, sequences for same-topic runs, and a push "
                    "on each land word", "major", data={"share": round(share, 3), "beats": len(pool)})]


def ground_rules(S: list[Shot], total: float, R: dict) -> list[Finding]:
    B = R["budgets"]
    flags = []
    for a, b in _windows(total, B["window_s"], B["window_step_s"]):
        on = [s for s in S if _overlap(s, a, b) > 0]
        switches = sum(1 for x, y in zip(on, on[1:]) if x.ground != y.ground)
        flags.append(((a, b), switches if switches < B["ground_changes_per_window_min"] else None))
    return [Finding("ground_changes", round(a, 2), f"{mmss(a)}-{mmss(b)}: the ground (navy stage / accent field / "
                    f"full-bleed picture / paper) changes {min(v)} time(s) in a {B['window_s']}s window (needs >= "
                    f"{B['ground_changes_per_window_min']})", "alternate the stage with full-bleed pictures, the paper "
                    "desk or an accent moment", "minor", data={"span": [round(a, 1), round(b, 1)]})
            for a, b, v in _runs(flags)]


def slot_rules(S: list[Shot], R: dict) -> list[Finding]:
    mx = R["budgets"]["same_slot_run_max"]
    out, run = [], []
    for s in S:
        if s.slot and run and run[-1].slot == s.slot:
            run.append(s)
        else:
            run = [s] if s.slot else []
        if len(run) == mx + 1:
            out.append(Finding("composition_slot", round(s.start, 2), f"{', '.join(r.id for r in run)}: {len(run)} beats "
                               f"in a row weighted {s.slot}", "mirror one of them or use a centred / full-bleed layout",
                               "minor", s.id))
    return out


def stats(S: list[Shot], plan: dict, R: dict | None = None) -> dict:
    R = R or load_rules()
    total = plan["duration_frames"] / plan["fps"]
    fam, mv = Counter(), Counter()
    for s in S:
        fam[s.family] += s.dur
        mv[s.move] += 1
    pool = [s for s in S if s.move not in R["moving_footage_moves"]]
    return {"runtime_s": round(total, 1), "beats": len(S),
            "family_share": {k: round(v / total, 3) for k, v in fam.most_common()},
            "moves": dict(mv.most_common()),
            "provenance_share": {k: round(sum(s.dur for s in S if s.provenance == k) / total, 3)
                                 for k in ("real", "generated", "coded")},
            "transitions": dict(Counter(b.get("transition_in") or "hard_cut" for b in plan["beats"])),
            "cameras": dict(Counter((b.get("camera") or {}).get("move", "static") for b in plan["beats"])),
            "designed_camera_share": round(sum(s.designed_camera for s in pool) / max(1, len(pool)), 3),
            "carries": sum(s.carry for s in S), "sequences": len(plan.get("sequences") or [])}


def lint_plan(plan: dict, sidecars: dict | None = None, rules: dict | None = None) -> tuple[list[Finding], dict]:
    """All plan-level variety checks: (findings, stats)."""
    R = rules or load_rules()
    S = shots(plan, sidecars, R)
    total = plan["duration_frames"] / plan["fps"]
    out = (window_variety(S, total, R) + gap_rules(S, total, R) + share_rules(S, total, R) + hero_rules(S, plan, R)
           + back_to_back(S, R) + hold_rules(S, R) + text_repeat(S, R) + camera_ratio(S, R)
           + ground_rules(S, total, R) + slot_rules(S, R))
    return sorted(out, key=lambda f: f.at), stats(S, plan, R)
