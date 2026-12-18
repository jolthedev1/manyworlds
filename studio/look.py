"""The Look system: worlds and range (docs/LOOK.md).

The style DNA (faces, type scale, line, accent grammar, grain, chrome, motion, captions, sound) is fixed in
studio/craft/brand_tokens.json. What varies is the WORLD a shot is set in:

    vault      the house Stage, dark navy: mechanism and diagram moments only
    desk       top-down walnut desk, white paper, clip, stamp, highlighter, a lamp: documents and evidence
    archive    cream engraved ledger paper, ink and red: history, timelines, tallies
    map        light cartographic paper, contours, neatline, compass: places, routes, jurisdictions
    street     full-bleed real footage and photographs with the house grade and the house type
    spotlight  hero numbers and quotes on a bold colour field whose colour follows the act's temperature

This module:
- `world_rules()`            the `range` block of studio/craft/variety.yaml (affinity, windows, shares, arc);
- `temperatures(chapters)`   each act's temperature from the arc (the story's emotional shape in colour);
- `assign_worlds(shots)`     a beam search over worlds, one per shot, under the range rules: >= 3 worlds per 2 min,
                             no world over 40% of any 2 min (Vault 45%), >= 30% of the runtime on a light ground,
                             no non-Vault world held over 24 s, one set piece per act. Deterministic. Shots are
                             dicts (id, start, end, move, component, kind, [set_piece], [chapter]) or PlannedShots;
- `world_spec(name, ...)`    the RenderBeat.world dict the renderer reads (renderer/src/kit/worlds);
- `apply_worlds(plan, ...)`  writes the worlds into a RenderPlan dict;
- `lint_worlds(plan)`        the same rules measured on a RenderPlan (Findings), plus composition and scale rotation;
- `composition_of`, `scale_of`  the composition (centred / thirds / split / full_bleed / layered) and scale
                             (macro / mid / wide) of a shot, for the lint and for the shot planner.

The world search runs AFTER the shot search (it is a second beam over the chosen shots), so it never changes which
moves were picked; a move's affinity table decides which worlds it may sit in. See docs/LOOK.md for why.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Iterable

from .editorial.cut_qc import Finding
from .editorial.variety import load_rules, mmss

WORLDS = ("vault", "desk", "archive", "map", "street", "spotlight")
LIGHT_FIELDS = {"bone"}


def world_rules(R: dict | None = None) -> dict:
    R = R or load_rules()
    rr = R.get("range")
    if not rr:
        raise ValueError("variety.yaml has no `range` block (docs/LOOK.md)")
    return rr


def look_tokens() -> dict:
    from .tokens import load
    return load()["look"]


# ------------------------------------------------------------------------------------------------ temperature

def run_cap(w: str, rules: dict | None = None) -> float:
    """How long one world may hold the screen without a cut to another (the Vault: a diagram chain, longer)."""
    rr = world_rules() if rules is None else rules
    if w in (rr.get("same_world_run_exempt") or []):
        return float("inf")
    return float((rr.get("same_world_run_max_by_world") or {}).get(w, rr["same_world_run_max_s"]))


def arc_at(x: float, arc: list) -> float:
    """The temperature at act position x (0..1) on the piecewise-linear arc."""
    pts = sorted((float(a), float(b)) for a, b in arc)
    if x <= pts[0][0]:
        return pts[0][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / max(1e-9, x1 - x0)
    return pts[-1][1]


def temperatures(chapters: list, rules: dict | None = None) -> list[float]:
    """One temperature per chapter (-1 cool .. +1 hot), from the arc in variety.yaml."""
    rr = world_rules() if rules is None else rules
    n = len(chapters)
    if n <= 1:
        return [arc_at(0.0, rr["temperature_arc"])] * n
    return [round(arc_at(i / (n - 1), rr["temperature_arc"]), 3) for i in range(n)]


def field_for(temp: float, last_act: bool = False) -> str:
    """The Spotlight's colour field: bone for the resolution, else by temperature (mirrors looks.ts fieldFor)."""
    if last_act:
        return "bone"
    return "cobalt" if temp <= -0.55 else "bottle" if temp < 0 else "amber" if temp < 0.6 else "oxblood"


def is_light(world: str, fld: str | None = None, rules: dict | None = None) -> bool:
    rr = world_rules() if rules is None else rules
    return world in rr["light_worlds"] or (world == "spotlight" and fld in LIGHT_FIELDS)


# ------------------------------------------------------------------------------------------------ shots

def _get(s: Any, k: str, d=None):
    return s.get(k, d) if isinstance(s, dict) else getattr(s, k, d)


@dataclass(frozen=True)
class LShot:
    id: str
    start: float
    end: float
    move: str
    component: str
    kind: str
    chapter: int = 0
    set_piece: bool = False
    props: dict = field(default_factory=dict, compare=False, hash=False)

    @property
    def dur(self) -> float:
        return max(0.0, self.end - self.start)

    def composition_in(self, world: str) -> str:
        """How this shot is composed in `world` (world_composition)."""
        return world_composition(world, self.component, self.props, self.dur, self.kind)


def world_composition(world: str, component: str, props: dict | None = None, dur_s: float = 4.0,
                      kind: str = "graphic", compose: str | None = None) -> str:
    """The composition a shot has INSIDE its world, for rotation within a world: the world-native composition it is
    shot as (desk_page, desk_print, macro_figure ...), else the component drawn on the world's set. Coarser than
    `composition_of`, which calls every Desk shot "layered"."""
    if compose:
        return compose
    if kind in ("image", "video"):
        return f"{kind}"
    return compose_for(world, component, props, dur_s, (props or {}).get("src")) or (component or kind)


def _shots(shots: Iterable, chapters: list | None) -> list[LShot]:
    starts = [float(c[0]) for c in (chapters or [])]
    out = []
    for s in shots:
        a, b = float(_get(s, "start")), float(_get(s, "end"))
        ch = _get(s, "chapter")
        if ch is None:
            ch = max([i for i, t in enumerate(starts) if t <= a + 1e-6], default=0)
        out.append(LShot(str(_get(s, "id")), a, b, str(_get(s, "move") or ""), str(_get(s, "component") or ""),
                         str(_get(s, "kind") or "graphic"), int(ch), bool(_get(s, "set_piece", False)),
                         dict(_get(s, "props") or {})))
    return out


def rotation_rules(rr: dict) -> tuple[set[str], float]:
    """The worlds whose consecutive shots must change composition, and how far apart two shots of one world still
    count as consecutive (variety.yaml range.world_compose_rotation / world_compose_gap_s)."""
    return set(rr.get("world_compose_rotation") or []), float(rr.get("world_compose_gap_s", 60.0))


def film_cap(w: str, rr: dict) -> float:
    """The most of the whole film one world may hold (range.world_film_share_max_by_world; 1.0 = no cap)."""
    return float((rr.get("world_film_share_max_by_world") or {}).get(w, 1.0))


def options(s: LShot, rules: dict | None = None) -> dict[str, float]:
    """The worlds a shot may be set in, with their affinity. Real footage and stills are the Street; a move the
    table does not know sits in the Vault."""
    rr = world_rules() if rules is None else rules
    if s.kind in ("video",) or (s.kind == "image" and s.move not in ("doc_page_scan",)):
        return {"street": 1.0}
    aff = rr["affinity"].get(s.move)
    if aff:
        return {w: float(v) for w, v in aff.items() if w in WORLDS}
    if s.component in ("route_map", "map_pins"):
        return {"map": 1.0}
    return {"vault": 1.0}


# ------------------------------------------------------------------------------------------------ the search

@dataclass
class WState:
    score: float = 0.0
    picks: tuple = ()               # world per shot so far
    light: float = 0.0              # light seconds so far
    viol: tuple = ()                # (t, rule, detail)
    run_world: str = ""
    run_start: float = 0.0
    wi: int = 0                     # index of the next 2 min window to close
    last_comp: tuple = ()           # ((world, composition, end), ...): the last shot in each rotation world
    secs: tuple = ()                # ((world, seconds), ...) so far, for the film share caps

    def sig(self) -> tuple:
        return (self.picks[-2:], self.run_world, round(self.light / 10), tuple(x[:2] for x in self.last_comp))


def _windows(total: float, w: float, step: float) -> list[tuple[float, float]]:
    if total <= w:
        return [(0.0, max(total, 1e-3))]
    out, a = [], 0.0
    while a + w <= total + 1e-6:
        out.append((a, a + w))
        a += step
    if out[-1][1] < total - 1e-6:
        out.append((total - w, total))
    return out


def _share(S: list[LShot], picks: tuple, a: float, b: float) -> dict[str, float]:
    sh: dict[str, float] = {}
    for s, w in zip(S, picks):
        o = min(s.end, b) - max(s.start, a)
        if o > 0:
            sh[w] = sh.get(w, 0.0) + o
    return sh


def _light_in(S, picks, a, b, rr, fields) -> float:
    return sum(max(0.0, min(s.end, b) - max(s.start, a)) for s, w in zip(S, picks) if is_light(w, fields.get(s.chapter), rr))


def assign_worlds(shots: Iterable, chapters: list | None = None, *, rules: dict | None = None, beam: int = 24,
                  R: dict | None = None, temps: list[float] | None = None,
                  fixed: dict[str, str] | None = None) -> tuple[dict[str, str], dict]:
    """One world per shot. Returns ({shot id: world}, report). The report holds the world shares, the light share,
    the act temperatures and Spotlight fields, the set pieces and any rule the search could not keep. `fixed` pins
    shots to a world (see `sequence_locks`)."""
    rr = rules or world_rules(R)
    chapters = chapters or [(0.0, "")]
    S = _shots(shots, chapters)
    if not S:
        return {}, {"world_share": {}, "light_share": 0.0, "violations": []}
    total = max(s.end for s in S)
    # `temps`: the acts' temperatures when the shots are an excerpt (the arc belongs to the whole film)
    excerpt = temps is not None
    temps = list(temps) if excerpt else temperatures(chapters, rr)
    # the resolution act's Spotlight is the light bone field (a whole film of 3+ acts only)
    last = -1 if excerpt or len(chapters) <= 2 else len(chapters) - 1
    fields = {i: field_for(t, last_act=(i == last)) for i, t in enumerate(temps)}
    W = _windows(total, rr["window_s"], rr["window_step_s"])
    cap = lambda w: (rr.get("world_share_max_by_world") or {}).get(w, rr["world_share_max"])
    cap_run = lambda w: run_cap(w, rr)
    # `fixed`: shots whose world is already decided (a camera sequence the shot search joined is one Vault set)
    opts = [{fixed[s.id]: 1.0} if fixed and s.id in fixed else options(s, rr) for s in S]
    rotate, gap = rotation_rules(rr)

    def close_windows(st: WState, upto: float, final: bool) -> tuple[int, list]:
        bad, wi = [], st.wi
        while wi < len(W) and (W[wi][1] <= upto + 1e-6 or final):
            a, b = W[wi]
            n_shots = sum(1 for s in S[:len(st.picks)] if min(s.end, b) - max(s.start, a) > 0.5)
            sh = _share(S, st.picks, a, b)
            span = b - a
            # a window whose shots can only be shot one way cannot be blamed (forced)
            forced = all(len(o) == 1 for s, o in zip(S, opts) if min(s.end, b) - max(s.start, a) > 0.5)
            if not forced:
                if n_shots >= 4 and len(sh) < rr["min_worlds_per_window"]:
                    bad.append((a, "world_window", f"{mmss(a)}-{mmss(b)}: {len(sh)} world(s)"))
                for w, v in sh.items():
                    if v / span > cap(w) + 1e-9:
                        bad.append((a, "world_share", f"{mmss(a)}-{mmss(b)}: {w} {v / span:.0%} (cap {cap(w):.0%})"))
                lt = _light_in(S, st.picks, a, b, rr, fields)
                if lt / span < rr["light_window_min"] - 1e-9:
                    bad.append((a, "light_window", f"{mmss(a)}-{mmss(b)}: {lt / span:.0%} on a light ground"))
            wi += 1
        return wi, bad

    beamset = [WState()]
    for i, s in enumerate(S):
        nxt: list[WState] = []
        for st in beamset:
            for w, aff in opts[i].items():
                sc = aff
                prev = st.picks[-1] if st.picks else None
                run_world, run_start = (st.run_world, st.run_start) if prev == w else (w, s.start)
                viol = list(st.viol)
                if prev is not None and prev != w:
                    sc += 0.18                                  # rotation: a cut to a new world reads as a new place
                if s.end - run_start > cap_run(w) + 1e-6:
                    sc -= 1.5
                    viol.append((s.start, "world_run", f"{s.id}: {w} held {s.end - run_start:.0f}s (cap {cap_run(w):.0f}s)"))
                light = st.light + (s.dur if is_light(w, fields.get(s.chapter), rr) else 0.0)
                # light pressure: behind the 30% pace, light worlds are worth more
                pace = light / max(1.0, s.end)
                if is_light(w, fields.get(s.chapter), rr) and pace < rr["light_share_min"] + 0.05:
                    sc += 0.35 * (rr["light_share_min"] + 0.05 - pace) / rr["light_share_min"]
                # share pressure inside the open window
                a = max(0.0, s.end - rr["window_s"])
                sh = _share(S, st.picks + (w,), a, s.end)
                frac = sh.get(w, 0.0) / max(1.0, s.end - a)
                if frac > 0.8 * cap(w) and len(opts[i]) > 1:
                    sc -= 1.2 * (frac - 0.8 * cap(w)) / cap(w)
                # rotation inside a world (the Desk must not become boilerplate): the next shot in the same world
                # may not repeat the last one's composition
                lc = dict((x[0], x[1:]) for x in st.last_comp)
                if w in rotate:
                    comp = s.composition_in(w)
                    if w in lc and lc[w][0] == comp and s.start - lc[w][1] <= gap + 1e-6:
                        sc -= 1.5
                        viol.append((s.start, "world_composition", f"{s.id}: a second {comp} in a row in the {w}"))
                    lc[w] = (comp, s.end)
                secs = dict(st.secs)
                secs[w] = secs.get(w, 0.0) + s.dur
                if secs[w] / max(1.0, s.end) > film_cap(w, rr) and s.end > 0.25 * total and len(opts[i]) > 1:
                    sc -= 0.8 * (secs[w] / s.end - film_cap(w, rr)) / film_cap(w, rr)
                ns = WState(score=st.score + sc, picks=st.picks + (w,), light=light, viol=tuple(viol),
                            run_world=run_world, run_start=run_start, wi=st.wi,
                            last_comp=tuple(sorted((k, *v) for k, v in lc.items())), secs=tuple(sorted(secs.items())))
                wi, bad = close_windows(ns, s.end, False)
                ns.wi = wi
                if bad:
                    ns.score -= 3.0 * len(bad)
                    ns.viol = ns.viol + tuple(bad)
                nxt.append(ns)
        best: dict = {}
        for st in sorted(nxt, key=lambda x: (-x.score, len(x.viol))):
            best.setdefault(st.sig(), st)
        beamset = sorted(best.values(), key=lambda x: (len(x.viol), -x.score))[:beam]
    finals = []
    for st in beamset:
        wi, bad = close_windows(st, total, True)
        v = st.viol + tuple(bad)
        light_share = st.light / total
        if light_share < rr["light_share_min"]:
            v = v + ((0.0, "light_share", f"{light_share:.0%} of the runtime on a light ground (floor {rr['light_share_min']:.0%})"),)
        for w, x in st.secs:
            if x / total > film_cap(w, rr) + 1e-9:
                v = v + ((0.0, "world_film_share", f"{w} {x / total:.0%} of the film (cap {film_cap(w, rr):.0%})"),)
        finals.append((len(v), -st.score, st, v))
    finals.sort(key=lambda x: (x[0], x[1]))
    _, _, st, viol = finals[0]
    assign = {s.id: w for s, w in zip(S, st.picks)}
    # set pieces: one per act, the flagged shot, else the strongest candidate of the act
    pieces = []
    for ci in range(len(chapters)):
        sh = [s for s in S if s.chapter == ci]
        flagged = [s for s in sh if s.set_piece]
        cand = flagged or [s for s in sh if s.move in rr["set_piece_moves"]] or \
            [s for s in sh if assign[s.id] in ("desk", "map") and s.dur >= 6]
        if cand:
            pieces.append(max(cand, key=lambda s: (s.set_piece, s.dur)).id)
    shares = {}
    for s, w in zip(S, st.picks):
        shares[w] = shares.get(w, 0.0) + s.dur
    report = {
        "world_share": {w: round(v / total, 3) for w, v in sorted(shares.items(), key=lambda x: -x[1])},
        "light_share": round(st.light / total, 3),
        "temperatures": temps, "fields": [fields[i] for i in range(len(chapters))],
        "set_pieces": pieces,
        "violations": [f"{mmss(t)} {rule}: {d}" for t, rule, d in viol],
        "chapter_of": {s.id: s.chapter for s in S},
    }
    return assign, report


# ------------------------------------------------------------------------------------------------ the shot search hook

class WorldPressure:
    """The world dimension inside the SHOT planner's beam (studio/planner/search.py `Planner.look`).

    `assign_worlds` runs after the shots are chosen and can only choose among the worlds each chosen move allows; it
    cannot stop the shot search from filling two minutes with footage (Street) or diagram (Vault). This term scores a
    candidate move by the world it would most likely sit in (its own `world` if a world pass set one, else its best
    affinity): over-full worlds in the open 2 min window cost, a light world is worth more while the cut is behind
    its light pace, and a fourth shot in the same non-Vault world costs. It is a soft term: the hard rules are kept by
    `assign_worlds` and measured by `lint_worlds`."""

    def __init__(self, R: dict | None = None, weight: float = 0.35):
        R = R or load_rules()
        self.rr = world_rules(R)
        self.floor = float((R.get("budgets") or {}).get("real_relevance_floor", 0.0))
        try:
            from .planner.moves import STAGE_WORLDABLE
            self.joinable = set(STAGE_WORLDABLE)
        except ImportError:   # pragma: no cover
            self.joinable = set()
        self.w = weight
        self._cache: dict = {}

    def world_of(self, c) -> str:
        w = getattr(c, "world", None)
        if w in WORLDS:
            return w
        s = LShot("", 0.0, 0.0, getattr(c, "move", "") or "", getattr(c, "component", "") or "", getattr(c, "kind", "graphic") or "graphic")
        o = options(s, self.rr)
        return max(o.items(), key=lambda kv: kv[1])[0]

    def _world_after(self, prev, c) -> str:
        """The world `c` will sit in after `prev`: a pair the shot search joins as a camera sequence is drawn on the
        Vault set (studio.look.sequence_locks), whatever its own affinity."""
        if prev is not None and getattr(c, "component", None) and getattr(prev, "component", None) == c.component \
                and c.component in self.joinable and c.component != "doc_quote" and not getattr(c, "carry", False) \
                and not (_text_card(prev) or _text_card(c)):
            return "vault"
        return self.world_of(c)

    @staticmethod
    def _comp(c, world: str, dur: float) -> str:
        return world_composition(world, getattr(c, "component", "") or "", getattr(c, "props", None) or {}, dur,
                                 getattr(c, "kind", "graphic") or "graphic")

    def _profile(self, picks: tuple, upto: float) -> tuple:
        key = (id(picks), len(picks), round(upto, 2))
        hit = self._cache.get(key)
        if hit is not None and hit[0] is picks:     # the cache holds `picks`, so its id cannot be reused meanwhile
            return hit[1]
        a = upto - self.rr["window_s"]
        sh: dict[str, float] = {}
        light = 0.0
        run_w, run_start = "", upto
        ws = [self._world_after(picks[i - 1].cand if i else None, p.cand) for i, p in enumerate(picks)]
        rotate, _gap = rotation_rules(self.rr)
        last_comp: dict[str, tuple[str, float]] = {}
        for p, w in zip(picks, ws):
            if w in rotate:
                last_comp[w] = (self._comp(p.cand, w, p.end - p.start), p.end)
        for p, w in zip(picks, ws):
            if w in self.rr["light_worlds"]:
                light += p.end - p.start
            o = min(p.end, upto) - max(p.start, a)
            if o > 0:
                sh[w] = sh.get(w, 0.0) + o
        for p, w in zip(reversed(picks), reversed(ws)):
            if run_w and w != run_w:
                break
            run_w, run_start = w, p.start
        out = (sh, light, run_w, run_start, last_comp)
        if len(self._cache) > 200000:
            self._cache.clear()
        self._cache[key] = (picks, out)
        return out

    def score(self, picks: tuple, c, start: float, end: float) -> float:
        rr = self.rr
        if getattr(c, "real", False) and (getattr(c, "literal_wrong", False) or getattr(c, "relevance", 1.0) < self.floor):
            # the look never pays for a weak picture: a coded move in a world says the line better
            return -1.2 * self.w
        w = self._world_after(picks[-1].cand if picks else None, c)
        sh, light, run_w, run_start, last_comp = self._profile(picks, start)
        span = min(rr["window_s"], max(20.0, end))
        # only the per-world caps listed for the shot search steer it (the Vault's); the Desk's caps and rotation
        # are kept by the world search, which decides the world (steering the shot search with them only moved the
        # overflow into other worlds' windows on the ep01 eval)
        steer = set(rr.get("world_caps_in_shot_search", ["vault"]))
        cap = (rr.get("world_share_max_by_world") or {}).get(w, rr["world_share_max"]) if w in steer \
            else rr["world_share_max"]
        frac = (sh.get(w, 0.0) + (end - start)) / span
        s = 0.0
        if frac > 0.85 * cap:
            s -= 1.2 * (frac - 0.85 * cap) / cap   # 0.8 let ep01's Street overflow a window by 1% once inserts landed
        pace = light / max(1.0, start)
        if w in rr["light_worlds"] and start > 15 and pace < rr["light_share_min"] + 0.05:
            s += 0.3 * (rr["light_share_min"] + 0.05 - pace) / rr["light_share_min"]
        cap_w = run_cap(w, rr)
        if w == run_w and end - run_start > 0.75 * cap_w:
            # past three quarters of the world's run cap: the longer the run, the dearer one more shot in it
            s -= 0.25 + 0.75 * min(1.0, (end - run_start - 0.75 * cap_w) / cap_w)
        if run_w and w != run_w:
            s += 0.04
        rotate, gap = rotation_rules(rr)
        if w in rotate and w in last_comp:
            # rotation inside a world: the same composition twice in a row in the Desk is the boilerplate look; the
            # world search (assign_worlds) then has to move one of them out, so steer the shot search off it here
            comp, t = last_comp[w]
            if comp == self._comp(c, w, end - start) and start - t <= gap:
                s -= float(rr.get("world_compose_steer", 0.0))
        fc = film_cap(w, rr)
        if fc < 1.0 and start > 30 and rr.get("world_film_steer", False):
            mine = sum(p.end - p.start for i, p in enumerate(picks)
                       if self._world_after(picks[i - 1].cand if i else None, p.cand) == w) if len(picks) < 400 else 0.0
            if (mine + end - start) / end > fc:
                s -= 0.6 * ((mine + end - start) / end - fc) / fc
        return self.w * s


# ------------------------------------------------------------------------------------------------ to the renderer

def _text_card(s) -> bool:
    """A hero card of words (no figure): never filmed as a camera sequence (two type cards in a row are the
    boilerplate look this system exists to stop)."""
    p = _get(s, "props") or {}
    return _get(s, "component") == "hero_number" and p.get("value") is None and bool(p.get("text"))


def sequence_locks(shots: Iterable, joinable: set[str], exclude: Iterable[str] = ("doc_quote",)) -> dict[str, str]:
    """Shots the shot search placed back to back on the promise of a camera sequence (same component, a component
    the Stage can film as one set). The sequence is drawn on the Vault set, so both shots stay in the Vault: in any
    other world realize would not join them and the pair would be a back_to_back."""
    out: dict[str, str] = {}
    L = list(shots)
    ex = set(exclude)
    for a, b in zip(L, L[1:]):
        ca, cb = _get(a, "component"), _get(b, "component")
        if ca and ca == cb and ca in joinable and ca not in ex and not _get(b, "carry") \
                and not (_text_card(a) or _text_card(b)):
            out[str(_get(a, "id"))] = out[str(_get(b, "id"))] = "vault"
    return out


def world_spec(name: str, *, temp: float = 0.0, field: str | None = None, set_piece: bool = False, seed: str | None = None,
               photo: str | None = None, kicker: str | None = None, title: str | None = None, props: list | None = None,
               compose: str | None = None) -> dict:
    """The RenderBeat.world dict (renderer/src/types.ts RenderWorld)."""
    if name not in WORLDS:
        raise ValueError(f"unknown world {name!r}")
    out: dict = {"name": name, "temp": round(float(temp), 3)}
    if name == "spotlight":
        out["field"] = field or field_for(temp)
    if compose is not None and compose not in COMPOSITIONS:
        raise ValueError(f"unknown composition {compose!r}")
    for k, v in (("photo", photo), ("kicker", kicker), ("title", title), ("props", props), ("seed", seed), ("compose", compose)):
        if v:
            out[k] = v
    if set_piece:
        out["set_piece"] = True
    return out


def specs_for(assign: dict[str, str], report: dict) -> dict[str, dict]:
    """World specs per shot id from an assignment and its report (temperature and field from the shot's act)."""
    temps, fields, ch = report.get("temperatures") or [0.0], report.get("fields") or ["amber"], report.get("chapter_of") or {}
    pieces = set(report.get("set_pieces") or [])
    out = {}
    for sid, w in assign.items():
        c = ch.get(sid, 0)
        out[sid] = world_spec(w, temp=temps[min(c, len(temps) - 1)], field=fields[min(c, len(fields) - 1)],
                              set_piece=sid in pieces, seed=sid)
    return out


# world-native compositions (renderer/src/kit/worlds/compositions.tsx WORLD_KIT): a world SHOOTS the moment its own
# way rather than reskinning the card. (world, component) -> composition; each takes the component's own props.
COMPOSE = {
    ("desk", "doc_quote"): "desk_page",
    ("desk", "photo_prop"): "desk_print",
    ("archive", "comparison"): "ledger_entries",
    ("archive", "hero_number"): "engraved_number",
    ("spotlight", "hero_number"): "spot_bleed",
    ("spotlight", "comparison"): "spot_split",
    ("spotlight", "doc_quote"): "spot_words",
    ("street", "hero_number"): "street_paint",
}
MACRO_MAX_S = 2.4     # a figure shot this short is a macro insert (the cents, close)
COMPOSITIONS = set(COMPOSE.values()) | {"macro_figure", "macro_stamp", "macro_signature", "spot_type"}


def compose_for(world: str, component: str, props: dict | None = None, dur_s: float = 4.0, photo: str | None = None) -> str | None:
    """The composition a moment is shot as in its world, or None (the component draws itself on the world's set).
    A hero figure held under MACRO_MAX_S on paper is a macro insert; the Street paints a figure only into a photo."""
    p = props or {}
    if component == "hero_number" and world in ("archive", "desk") and dur_s <= MACRO_MAX_S and not p.get("text"):
        return "macro_figure"
    c = COMPOSE.get((world, component))
    if c == "street_paint" and not photo:
        return None
    if c in ("ledger_entries", "spot_split") and not (p.get("left") and p.get("right")):
        return None
    if c in ("engraved_number", "spot_bleed", "street_paint") and p.get("text"):
        # a type card (words, not a figure): never cropped; in the Spotlight the words fill the frame
        return "spot_type" if world == "spotlight" else None
    if c == "desk_print" and not p.get("src"):
        return None
    return c


def apply_worlds(plan: dict, specs: dict[str, dict], *, compose: bool = True) -> dict:
    """Write each beat's world into a RenderPlan dict (beats without a spec keep the Stage, as before), with the
    world-native composition each moment is shot as (`compose_for`)."""
    fps = plan.get("fps", 30) or 30
    for b in plan.get("beats", []):
        spec = specs.get(b["id"])
        if not spec:
            continue
        w = dict(spec)
        g = b.get("graphic") or {}
        if compose and b.get("kind") == "graphic" and g.get("component") and not w.get("compose"):
            c = compose_for(w["name"], g["component"], g.get("props") or {}, (b.get("duration_frames") or 0) / fps, w.get("photo"))
            if c:
                w["compose"] = c
        b["world"] = w
    return plan


# ------------------------------------------------------------------------------------------------ composition and scale

def composition_of(component: str, props: dict | None = None, kind: str = "graphic", world: str | None = None,
                   compose: str | None = None) -> str:
    p = props or {}
    if compose:
        return {"desk_page": "layered", "desk_print": "layered", "spot_type": "centred", "ledger_entries": "ledger", "engraved_number": "centred", "spot_bleed": "bleed",
                "spot_split": "split", "spot_words": "bleed", "street_paint": "full_bleed"}.get(compose, "macro")
    if component == "macro_insert":
        return "macro"
    if kind in ("image", "video") or component == "illustration_plate" or world == "street":
        return "full_bleed"
    if world in ("desk", "map") or component in ("route_map", "map_pins"):
        return "layered"
    if component in ("comparison", "bar_chart", "portrait_roster", "scale_chart") or (component == "portrait_frame" and p.get("position") in ("left", "right")):
        return "split"
    if component in ("doc_quote",) and p.get("thumb_src") or component == "photo_prop" and p.get("side") in ("left", "right"):
        return "thirds"
    return "centred"


def scale_of(component: str, props: dict | None = None, kind: str = "graphic", move: str = "") -> str:
    p = props or {}
    if component in ("money_pipe", "spine_diagram"):
        return "wide" if (p.get("focus") or "all") == "all" else "macro"
    if component in ("hero_number", "number_callout", "big_number", "macro_insert") or move in ("signature_close", "footage_detail", "macro_paper", "macro_ledger"):
        return "macro"
    if kind in ("video", "image") or component in ("route_map", "map_pins", "illustration_plate", "name_wall", "timeline"):
        return "wide"
    return "mid"


# ------------------------------------------------------------------------------------------------ the lint

def lint_worlds(plan: dict, R: dict | None = None) -> tuple[list[Finding], dict]:
    """The range rules on a RenderPlan: world windows and shares, light share, world runs, one set piece per act,
    composition runs and rotation, scale rotation and macro inserts. Beats without a world count as the Vault."""
    from .editorial.variety import classify
    R = R or load_rules()
    rr = world_rules(R)
    fps = plan.get("fps", 30)
    S, worlds, comp, scale, fields, pieces, wcomp = [], [], [], [], [], [], []
    chap = sorted(c["start_frame"] / fps for c in ((plan.get("stage") or {}).get("chapters") or []))
    for b in plan.get("beats", []):
        g = b.get("graphic") or {}
        c = g.get("component") or ""
        w = (b.get("world") or {}).get("name") or ("street" if b.get("kind") in ("image", "video") else "vault")
        a = b["start_frame"] / fps
        e = a + b["duration_frames"] / fps
        move = classify(b, None, R)[0]
        S.append(LShot(b["id"], a, e, move, c, b.get("kind", "graphic"),
                       max([i for i, t in enumerate(chap) if t <= a + 1e-6], default=0)))
        worlds.append(w)
        fields.append((b.get("world") or {}).get("field"))
        comp.append(composition_of(c, g.get("props"), b.get("kind", "graphic"), w, (b.get("world") or {}).get("compose")))
        wcomp.append(world_composition(w, c, g.get("props"), b["duration_frames"] / fps, b.get("kind", "graphic"),
                                       (b.get("world") or {}).get("compose")))
        scale.append(scale_of(c, g.get("props"), b.get("kind", "graphic"), S[-1].move))
        if str((b.get("world") or {}).get("compose") or "").startswith("macro"):
            scale[-1] = "macro"
        pieces.append(bool((b.get("world") or {}).get("set_piece")))
    out: list[Finding] = []
    if not S:
        return out, {}
    total = max(s.end for s in S)
    cap = lambda w: (rr.get("world_share_max_by_world") or {}).get(w, rr["world_share_max"])
    light = lambda i: is_light(worlds[i], fields[i], rr)
    for a, b in _windows(total, rr["window_s"], rr["window_step_s"]):
        on = [i for i, s in enumerate(S) if min(s.end, b) - max(s.start, a) > 0.5]
        sh: dict[str, float] = {}
        lt = 0.0
        for i in on:
            o = min(S[i].end, b) - max(S[i].start, a)
            sh[worlds[i]] = sh.get(worlds[i], 0.0) + o
            lt += o if light(i) else 0.0
        if len(on) >= 4 and len(sh) < rr["min_worlds_per_window"]:
            out.append(Finding("world_window", round(a, 2), f"{mmss(a)}-{mmss(b)}: {len(sh)} world(s) (floor "
                               f"{rr['min_worlds_per_window']})", "set a stretch in another world (docs/LOOK.md)", "major"))
        for w, v in sh.items():
            if v / (b - a) > cap(w) + 1e-9:
                out.append(Finding("world_share", round(a, 2), f"{mmss(a)}-{mmss(b)}: {w} holds {v / (b - a):.0%} (cap "
                                   f"{cap(w):.0%})", f"move shots out of the {w}", "major", data={"world": w}))
        if lt / (b - a) < rr["light_window_min"]:
            out.append(Finding("light_window", round(a, 2), f"{mmss(a)}-{mmss(b)}: {lt / (b - a):.0%} on a light ground",
                               "put a document on the Desk or a tally in the Archive", "minor"))
    light_total = sum(S[i].dur for i in range(len(S)) if light(i))
    if light_total / total < rr["light_share_min"]:
        out.append(Finding("light_share", 0.0, f"{light_total / total:.0%} of the runtime on a light ground (floor "
                           f"{rr['light_share_min']:.0%})", "documents to the Desk, history to the Archive, places to "
                           "the Map Room", "major"))
    # runs of one world, composition runs, rotation and scale
    run0 = 0
    for i in range(1, len(S) + 1):
        if i == len(S) or worlds[i] != worlds[run0]:
            dur = S[i - 1].end - S[run0].start
            if dur > run_cap(worlds[run0], rr) + 1e-6:
                out.append(Finding("world_run", round(S[run0].start, 2), f"{S[run0].id}..{S[i - 1].id}: {worlds[run0]} "
                                   f"for {dur:.0f}s (cap {run_cap(worlds[run0], rr):.0f}s)", "cut to another world", "minor",
                                   data={"world": worlds[run0]}))
            run0 = i
    k = 0
    for i in range(1, len(S) + 1):
        if i == len(S) or comp[i] != comp[k]:
            if i - k > rr["composition_run_max"]:
                out.append(Finding("composition_run", round(S[k].start, 2), f"{S[k].id}..{S[i - 1].id}: {i - k} {comp[k]} "
                                   f"shots in a row (cap {rr['composition_run_max']})", "vary the composition", "minor"))
            k = i
    for a, b in _windows(total, 60.0, 10.0):
        on = [i for i, s in enumerate(S) if min(s.end, b) - max(s.start, a) > 0.5]
        if len(on) >= 4 and len({comp[i] for i in on}) < rr["compositions_per_60s_min"]:
            out.append(Finding("composition_window", round(a, 2), f"{mmss(a)}-{mmss(b)}: {len({comp[i] for i in on})} "
                               "composition(s)", "centred, thirds, split, full bleed, layered: rotate", "minor"))
        if len(on) >= 4 and len({scale[i] for i in on}) < rr["scales_per_60s_min"]:
            out.append(Finding("scale_window", round(a, 2), f"{mmss(a)}-{mmss(b)}: one scale", "add a macro insert or a "
                               "wide", "minor"))
    last = 0.0
    for i, s in enumerate(S):
        if scale[i] == "macro":
            if s.start - last > rr["macro_every_s"]:
                out.append(Finding("macro_gap", round(last, 2), f"{mmss(last)}-{mmss(s.start)}: no macro insert for "
                                   f"{s.start - last:.0f}s", "a stamp, a number, a signature, a punch-in", "minor"))
            last = s.end
    n_acts = max(1, len(chap))
    acts_with = {S[i].chapter for i in range(len(S)) if pieces[i]}
    if any(b.get("world") for b in plan.get("beats", [])) and len(acts_with) < n_acts:
        miss = sorted(set(range(n_acts)) - acts_with)
        out.append(Finding("set_piece", 0.0, f"{len(miss)} act(s) without a set piece: {[m + 1 for m in miss]}",
                           "flag one bigger moment per act in the directed script", "minor"))
    # rotation inside a world: two consecutive shots of a rotation world (the Desk) in the same composition
    rotate, gap = rotation_rules(rr)
    last: dict[str, int] = {}
    for i, s in enumerate(S):
        w = worlds[i]
        if w not in rotate:
            continue
        j = last.get(w)
        if j is not None and wcomp[j] == wcomp[i] and s.start - S[j].end <= gap + 1e-6:
            out.append(Finding("world_composition", round(s.start, 2), f"{S[j].id} and {s.id}: two {w} shots in a row "
                               f"as {wcomp[i]}", f"rotate the {w}'s compositions (docs/LOOK.md), or set one of them "
                               "in another world", "major", s.id, {"world": w, "composition": wcomp[i],
                                                                   "beats": [S[j].id, s.id]}))
        last[w] = i
    shares: dict[str, float] = {}
    for i, s in enumerate(S):
        shares[worlds[i]] = shares.get(worlds[i], 0.0) + s.dur
    for w, v in shares.items():
        if v / total > film_cap(w, rr) + 1e-9:
            out.append(Finding("world_film_share", 0.0, f"the {w} holds {v / total:.0%} of the film (cap "
                               f"{film_cap(w, rr):.0%})", f"set fewer shots in the {w}", "major",
                               data={"world": w, "share": round(v / total, 3)}))
    stats = {"world_share": {w: round(v / total, 3) for w, v in sorted(shares.items(), key=lambda x: -x[1])},
             "light_share": round(light_total / total, 3),
             "composition_share": _share_of(comp, S, total), "scale_share": _share_of(scale, S, total)}
    return out, stats


def lint_world_caps(plan: dict, R: dict | None = None) -> list[Finding]:
    """The world rules the plan lint (studio/editorial/plan_lint.py) enforces before a render: rotation inside a
    world, film share caps, and the window share and run caps of the worlds in `range.world_lint_in_plan` (the
    Desk). Plans without worlds have nothing to lint."""
    R = R or load_rules()
    rr = world_rules(R)
    if not any(b.get("world") for b in plan.get("beats", [])):
        return []
    watch = set(rr.get("world_lint_in_plan") or [])
    found, _ = lint_worlds(plan, R)
    return [f for f in found if f.check in ("world_composition", "world_film_share")
            or (f.check in ("world_share", "world_run") and (f.data or {}).get("world") in watch)]


def _share_of(tags: list[str], S: list[LShot], total: float) -> dict[str, float]:
    d: dict[str, float] = {}
    for t, s in zip(tags, S):
        d[t] = d.get(t, 0.0) + s.dur
    return {k: round(v / total, 3) for k, v in sorted(d.items(), key=lambda x: -x[1])}


__all__ = ["WorldPressure", "WORLDS", "world_rules", "world_composition", "lint_world_caps", "rotation_rules", "film_cap", "temperatures", "field_for", "is_light", "options", "assign_worlds", "world_spec",
           "specs_for", "apply_worlds", "composition_of", "scale_of", "lint_worlds", "arc_at"]
