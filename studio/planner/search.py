"""Step 4 of VISUAL_AUDIT §4.2: choose one candidate per unit by beam search.

score = sum(relevance) + continuity bonuses - variety penalties - budget pressure, under HARD constraints taken from
studio/craft/variety.yaml and evaluated exactly as `variety.lint_plan` evaluates them, window by window, as soon as a
window closes inside the planned prefix:

- no picture twice (asset keys), no on-screen text twice except a marked callback >= 90 s later;
- hold caps and the diagram's change cadence per shot (`moves.holds_ok`);
- >= 4 moves and >= 3 families in every 60 s lint window; one family <= 45 % of every 2 min window (mechanism 55 %);
- a real picture at least every 45 s, real moving footage at least every 90 s;
- accent-field hero cards >= 45 s apart, one text card per act, one plate per 2 min; a plate or texture still held back
  from lines before the starved line it was matched to (plate_hold);
- the same component back to back only as a diagram chain, a figure carry (hero -> hero) or a camera sequence.

When every state in the beam breaks a constraint at some unit, the constraint that blocks is relaxed for that unit
only and recorded: a missing real picture or footage becomes a sourcing request (send-back), anything else a
violation in the plan report. The search is deterministic: ties break on candidate order, which is fixed.
"""
from __future__ import annotations

import difflib
import math
import re
from dataclasses import dataclass, field, replace

from ..editorial.variety import TEXT_KEYS, _windows
from .model import Inputs, Unit
from .moves import (STAGE_WORLDABLE, Cand, DiagramState, Matcher, diagram_candidates, holds_ok, spine_cams_jump,
                    spine_follow, stands_in, unit_candidates)
from ..editorial.plan_lint import TYPE_RUN_N, TYPE_RUN_S
from .repair import FILM_WIDE_PICTURE_CHECKS

BEAM = 16


def same_figure(a, b) -> bool:
    """Whether two figures are one amount as the card shows it: value, scale, unit and suffix."""
    return a.key() == b.key() and a.scale == b.scale


@dataclass(frozen=True)
class Pick:
    unit: int
    cand: Cand
    start: float
    end: float
    join: str = ""          # "carry" | "sequence" | "chain" | ""
    score: float = 0.0


@dataclass
class State:
    score: float = 0.0
    picks: tuple = ()
    used: frozenset = frozenset()
    last_real: float = 0.0
    last_moving: float = 0.0
    last_field: float = -1e9
    cards: frozenset = frozenset()
    last_plate: float = -1e9
    d: DiagramState = field(default_factory=DiagramState)
    texts: tuple = ()        # (normalised text, start, highlight, callback)
    w60: int = 0
    w120: int = 0
    relaxed: tuple = ()
    clips: tuple = ()        # (clip asset, start) of every footage window used: one source, many offsets

    def sig(self) -> tuple:
        last = tuple(p.cand.move for p in self.picks[-3:])
        return (last, self.d.shown, self.d.focus, self.d.hidden, round(self.last_real / 9), round(self.last_moving / 18),
                self.picks[-1].cand.asset if self.picks else None)


def _norm_text(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9$%.¢ ]", " ", t.lower())).strip()


def _figs(c: Cand) -> list[str]:
    """The figures a candidate puts on screen, as keys ("fig:$5B")."""
    p = c.props or {}
    out = []
    if c.component == "hero_number" and p.get("value") is not None:
        out.append(f"fig:{p.get('prefix') or ''}{p['value']:g}{p.get('suffix') or ''}")
    for k in ("left", "right"):
        if isinstance(p.get(k), dict) and p[k].get("value") is not None:
            out.append(f"fig:{p[k].get('prefix') or ''}{p[k]['value']:g}{p[k].get('suffix') or ''}")
    return out


def _texts(c: Cand) -> list[str]:
    p = c.props or {}
    return [str(p[k]).strip() for k in TEXT_KEYS if isinstance(p.get(k), str) and p.get(k).strip()]


FALLBACK_TITLE_MAX = 56
FALLBACK_SENTENCE_MAX = 80   # a whole sentence, the fallback's last tier before a cut (up to three lines of the title)


def _whole_sentence(before: str, line: str) -> str:
    """A line that opens mid-sentence ("one you probably hold, was written very differently.", ep02 u012) with its
    sentence's head from the line before ("And the airline's other promise, the"): the whole sentence, its leading
    conjunction dropped; past FALLBACK_SENTENCE_MAX, without an aside set off by commas ("The airline's other promise
    was written very differently"). '' when that does not end a sentence or still does not fit."""
    head = re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", before).strip())[-1] if before.strip() else ""
    first = re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", line).strip())[0]
    if not head or not re.search(r"[.!?][\"')]*$", first) or re.search(r"[.!?][\"')]*$", head):
        return ""
    sent = re.sub(r"^(?:and|but|so|or|yet|then)\s+", "", f"{head} {first}".strip(), flags=re.I).rstrip(".")
    sent = sent[:1].upper() + sent[1:]
    if len(sent) <= FALLBACK_SENTENCE_MAX:
        return sent
    for m in re.finditer(r",\s[^,]{3,60},\s", sent):
        short = sent[:m.start()] + " " + sent[m.end():]
        if len(short) <= FALLBACK_SENTENCE_MAX and len(short.split()) >= 3:
            return short
    return ""


def fallback_title(line: str, before: str = "") -> str:
    """The words of a line no move fits, for its plain card: a whole short sentence of it ("Some of that is just
    what free does to people."), its leading conjunction dropped; else its strongest clause or phrase; else its words
    up to a comma or a phrase end. Never the line cut at 80 characters mid-word ("... in nineteen eig", ep02)."""
    from .inserts import card_text, clause_card
    from .moves import _clip
    flat = re.sub(r"\s+", " ", line).strip()
    if flat[:1].islower() and before:
        whole = _whole_sentence(before, flat)
        if whole:
            return whole
    for sent in re.split(r"(?<=[.!?])\s+", flat):
        bare = re.sub(r"^(?:and|but|so|or|yet|then)\s+", "", sent.strip(), flags=re.I)
        sent = bare[:1].upper() + bare[1:] if bare != sent.strip() else bare
        if sent[:1].isupper() and re.search(r"[.!?][\"')]*$", sent) and len(sent) <= FALLBACK_TITLE_MAX and \
                len(sent.split()) >= 3:
            return sent.rstrip(".")
    got = clause_card(flat) or card_text(flat)
    if got:
        return got
    # a whole sentence before any cut: _clip ends where a phrase may, not where the sentence does
    # ("Vroom says the money people paid him was mostly", ep02 u090)
    for sent in re.split(r"(?<=[.!?])\s+", flat):
        sent = sent.strip()
        if sent[:1].isupper() and re.search(r"[.!?][\"')]*$", sent) and len(sent) <= FALLBACK_SENTENCE_MAX:
            return sent.rstrip(".")
    return _clip(flat.strip(" ,;:"), FALLBACK_TITLE_MAX)


class Planner:
    def __init__(self, inp: Inputs, units: list[Unit], R: dict, *, beam: int = BEAM, end_card: tuple[float, float] | None = None,
                 banned: set[tuple[int, str]] | None = None, bias: dict | None = None, relevance=None,
                 repairs=None):
        self.inp, self.units, self.R, self.beam = inp, units, R, beam
        self.B = R["budgets"]
        self.banned = banned or set()
        # QC send-backs as constraints (studio/planner/repair.py Repairs): broken = the hard "repair" constraint
        self.repairs = repairs
        self.bias = bias or {}
        self.M = Matcher(inp, units)
        self.M.rel = relevance
        self.total = end_card[1] if end_card else units[-1].end
        self.end_card = end_card
        self.W60 = _windows(self.total, self.B["window_s"], self.B["window_step_s"])
        self.W120 = _windows(self.total, self.B["share_window_s"], self.B["share_window_step_s"])
        # the chapter's biggest figure per unit kind (hero_field goes to it alone)
        self.chapter_max: dict = {}
        for u in units:
            for f in u.intent.figures:
                k = (u.chapter, f.unit)
                self.chapter_max[k] = max(self.chapter_max.get(k, 0.0), f.magnitude)
        # words READ verbatim before each unit (callbacks)
        self.read_at: dict[str, tuple[float, str]] = {}
        self.static: list[list[Cand]] = []
        read: dict[str, tuple[float, str]] = {}
        for u in units:
            self.static.append(unit_candidates(inp, units, u, self.M, R, chapter_max=self.chapter_max,
                                               read_before=dict(read)))
            q = u.intent.quote
            if q and q.verbatim and q.evidence not in read:
                read[q.evidence] = (q.t0, q.highlight)
        self.log: list[str] = []
        self.real_pool = {c.asset for cs in self.static for c in cs if c.real and c.asset and not c.reprise}
        # A plate or a texture still is shown once. A left-to-right search spends each on the first line it fits, so they
        # all land in the opening minutes (24 salad-oil photos inside 160 s of a 722 s film, 16 of them on lines they
        # do not show). Match each to its best line first (best fit first; plates 60 s apart, one picture a line) and
        # hold it back from earlier lines: shown before its match it is spent where it fits worse.
        # stills sourced as generic period/place texture only: a story's own pictures keep their ordinary picks
        texture = {f"photo:{a.id}" for a in inp.assets if (a.meta or {}).get("suggested_use") == "texture"}
        # a texture subject (cotton fields, a bank hall) is one idea to a viewer however many stills sourcing found:
        # it is shown as often as the narration keeps naming it (1 + paragraphs naming it // 2), never twice close
        from studio.sourcing.texture import subject_uses
        self.tx_subject: dict[str, tuple[str, int]] = {}
        for a in inp.assets:
            m = a.meta or {}
            if m.get("suggested_use") == "texture" and m.get("need"):
                self.tx_subject[f"photo:{a.id}"] = (m["need"], subject_uses(len(m.get("texture_beats") or [])))

        def scarce(c: Cand) -> bool:
            return bool(c.asset) and (c.component == "illustration_plate" or c.asset in texture)

        def starved(k: int) -> bool:   # nothing but plates, stills and a type card (diagram moves aside)
            return not any(not scarce(c) and c.move != "text_card" for c in self.static[k])
        best: dict[tuple[str, int], float] = {}
        for u in units:
            if starved(u.idx):
                for c in self.static[u.idx]:
                    if scarce(c):
                        key = (c.asset, u.idx)
                        best[key] = max(best.get(key, -9.0), c.relevance)
        self.plate_home: dict[str, tuple[int, float]] = {}
        lines: set[int] = set()
        plate_t: list[float] = []
        for (aid, k), rel in sorted(best.items(), key=lambda kv: -kv[1]):
            plate = aid.startswith("plate:")
            if aid in self.plate_home or k in lines or (plate and any(abs(units[k].start - t) < 60 for t in plate_t)):
                continue
            self.plate_home[aid] = (k, rel)
            lines.add(k)
            if plate:
                plate_t.append(units[k].start)
        self._yield_cache: dict[tuple, list] = {}
        # units with candidates in one family only (and no diagram option): forced, for the share look-ahead
        self.only_family = []
        for u in units:
            fams = {c.family for c in self.static[u.idx]}
            diag = inp.diagram is not None and (u.intent.mechanism is not None or u.intent.mentions)
            self.only_family.append(next(iter(fams)) if len(fams) == 1 and not diag else None)

    # ------------------------------------------------------------ constraints

    def _fit_real(self, c: Cand) -> bool:
        """A real picture a budget may force: not literal-but-wrong, at or above the relevance floor."""
        return c.real and not c.literal_wrong and c.relevance >= self.B.get("real_relevance_floor", 0.0)

    def _real_yields(self, u: Unit, moving: bool = False, used: frozenset = frozenset()) -> bool:
        """The real-picture (or, `moving`, the footage) budget gives way at this unit: no fit option is left (every
        one is literal-but-wrong, under the floor, or already used). A coded move says the line better; the gap is
        reported as relaxed."""
        key = (u.idx, moving)
        if self._yield_cache.get(key) is None:
            self._yield_cache[key] = [c.asset for c in self.static[u.idx] if (c.moving if moving else c.real) and self._fit_real(c)]
        return all(a in used for a in self._yield_cache[key])

    def _gap_ok(self, st: State, c: Cand, u: Unit) -> list[str]:
        bad = []
        # a binding gap needs a FIT picture: a weak one does not satisfy it (and does not get forced by it)
        if not self._fit_real(c) and u.end - st.last_real > self.B["real_picture_every_s"] + 1e-6 and \
                not self._real_yields(u, False, st.used):
            bad.append("real_gap")
        if not (c.moving and self._fit_real(c)) and u.end - st.last_moving > self.B["moving_footage_every_s"] + 1e-6 and \
                not self._real_yields(u, True, st.used):
            bad.append("footage_gap")
        return bad

    def _hard(self, st: State, c: Cand, u: Unit) -> list[str]:
        """The hard constraints this candidate breaks after state `st` (empty = allowed)."""
        if c.literal_wrong:
            # a literal picture that does not show the line's idea: only when nothing else fits (relaxed and reported)
            return ["literal_wrong"] + self._hard_rest(st, c, u)
        return self._hard_rest(st, c, u)

    def _hard_rest(self, st: State, c: Cand, u: Unit) -> list[str]:
        bad = []
        if (u.idx, c.move) in self.banned or (u.idx, c.asset) in self.banned:
            bad.append("banned")
        if self.repairs:
            broke = self.repairs.broken(u, c)
            if broke:
                bad.append("repair")
            if any(b.startswith(tuple(f"{k}: picture" for k in FILM_WIDE_PICTURE_CHECKS)) for b in broke):
                # a picture from another era is never relaxed back in: a card is always better than an anachronism
                bad.append("era_banned")
        if c.asset and c.asset in st.used:
            bad.append("reuse")
        if c.component == "spine_diagram" and st.picks and st.picks[-1].cand.component == "spine_diagram" and \
                st.picks[-1].unit == u.idx - 1 and spine_cams_jump(
                    self.inp.diagram, st.picks[-1].cand.props,
                    spine_follow(self.inp.diagram, st.picks[-1].cand.props, c.props)):
            # the same drawing a little closer across a cut reads as a glitch (cut_qc join_jump); a spotlight after a
            # cut-in continues its camera (spine_follow, set on the plan by plan.follow_spine) and is no jump
            bad.append("jump")
        if getattr(c, "reprise", ""):
            # a picture's deliberate reprise (moves.REPRISE_GAP_S): only after the picture was shown, at least two
            # minutes before, on a line naming what that first line named; never relaxed (not in RELAX_ORDER)
            from .moves import REPRISE_GAP_S
            first = next((p for p in st.picks if p.cand.asset == c.reprise), None)
            if first is None or u.start - first.start < REPRISE_GAP_S or (
                    c.reprise_words and first.unit < len(self.units)
                    and not any(w in self.units[first.unit].text.lower() for w in c.reprise_words)):
                bad.append("reprise")
        if c.asset and "@" in c.asset:
            # the same clip at another offset is still the same picture to a viewer: not within a minute, and only
            # so many times per film (a thin footage library is a sourcing request, not a loop)
            base = c.asset.split("@")[0]
            seen = [t for b, t in st.clips if b == base]
            if any(u.start - t < self.B.get("clip_reuse_gap_s", 60) for t in seen):
                bad.append("clip_near")
            elif len(seen) >= self.B.get("clip_reuse_max", 3):
                bad.append("clip_cap")
        if c.asset in self.tx_subject:
            need, cap = self.tx_subject[c.asset]
            seen = [p.start for p in st.picks if self.tx_subject.get(p.cand.asset, ("",))[0] == need]
            if len(seen) >= cap:
                bad.append("subject_cap")
            elif any(u.start - t < self.B.get("texture_subject_gap_s", 90) for t in seen):
                bad.append("subject_near")
        ok, _ = holds_ok(c, u, self.R)
        if not ok:
            bad.append("hold")
        if c.real and c.asset:
            # the reserve: keep enough real pictures for the rest of the film (a real gap is a send-back, not a cut)
            left = len(self.real_pool - st.used - {c.asset})
            need = math.ceil(max(0.0, self.total - u.end - 8.0) / (0.8 * self.B["real_picture_every_s"]))
            if left < need and (u.end - st.last_real) < 0.7 * self.B["real_picture_every_s"]:
                bad.append("reserve")
        if c.move == "hero_field" and u.start - st.last_field < self.B["hero_field_spacing_s"]:
            bad.append("hero_spacing")
        if c.move == "text_card" and u.chapter in st.cards:
            bad.append("text_cards")
        if c.kind == "graphic" and c.component == "illustration_plate" and u.start - st.last_plate < 60:
            bad.append("plate_spacing")
        if c.asset in self.plate_home:
            k, best = self.plate_home[c.asset]
            if k > u.idx and best > c.relevance + 0.05:
                bad.append("plate_hold")   # matched to a later line it fits better (see __init__)
        prev = st.picks[-1] if st.picks else None
        if prev is not None:
            pc = prev.cand
            same = (pc.component or pc.kind) == (c.component or c.kind)
            if same and c.family != "mechanism" and not self._joinable(pc, c):
                bad.append("back_to_back")
        for f in _figs(c):
            if any(m == f and u.start - s0 < 120 and not (c.callback and u.start - s0 >= self.B["callback_min_gap_s"])
                   for m, s0, _hl, _cb in st.texts):
                bad.append("figure_repeat")
                break
        for t in _texts(c):
            n = _norm_text(t)
            if len(n) < self.B["repeat_text_min_chars"]:
                continue
            for m, s0, hl, _cb in st.texts:
                if difflib.SequenceMatcher(None, m, n, autojunk=False).ratio() >= self.B["repeat_text_ratio"]:
                    if not (c.callback and u.start - s0 >= self.B["callback_min_gap_s"] and _norm_text(c.highlight) != hl):
                        bad.append("text_repeat")
                    break
        return bad

    def _unit_of(self, f) -> "Unit | None":
        return next((u for u in self.units if any(g is f for g in u.intent.figures)), None) or \
            next((u for u in self.units if u.start - 0.05 <= f.t0 < u.end + 0.05), None)

    def _pair(self, fa, fb) -> dict | None:
        """The comparison card two back-to-back figures make (moves.pair_card), cached; None when they are no pair."""
        key = (id(fa), id(fb))
        cache = self.__dict__.setdefault("_pairs", {})
        if key not in cache:
            from .moves import pair_card
            ua, ub = self._unit_of(fa), self._unit_of(fb)
            cache[key] = pair_card(self.units, ua, fa, ub, fb) if ua is not None and ub is not None and \
                ub.idx == ua.idx + 1 else None
        return cache[key]

    def _joinable(self, a: Cand, b: Cand) -> str:
        if a.component == b.component == "hero_number" and a.figure is not None and b.figure is not None:
            # only the same figure carries (its value, scale and unit): the renderer hard-cuts a figure carried into
            # a different one (kit-fix3 e1c106d), so such a pair is no join at all -- two cards back to back. (Not a
            # camera sequence either: look.sequence_locks would hold both in the Vault, ep01 Vault 47% > 45%)
            if same_figure(a.figure, b.figure):
                return "carry"
            # two different figures the line sets against each other: one comparison card over both lines, each side
            # landing on its own word (plan._shots_of merges the pair); else no join
            return "merge" if self._pair(a.figure, b.figure) is not None else ""
        if a.component == b.component and a.component in STAGE_WORLDABLE and a.component != "doc_quote" \
                and a.move != "text_card" and b.move != "text_card":
            return "sequence"   # never two type cards: back to back they are the boilerplate look
        return ""

    def _windows_ok(self, picks: tuple, upto: float, i60: int, i120: int, final: bool) -> tuple[bool, int, int, str]:
        B = self.B
        while i60 < len(self.W60) and (self.W60[i60][1] <= upto + 1e-6 or final):
            a, b = self.W60[i60]
            on = [p for p in self._overlapping(picks, a, b) if min(p.end, b) - max(p.start, a) >= 0.5]
            if len({p.cand.move for p in on}) < B["min_distinct_moves"] or \
                    len({p.cand.family for p in on}) < B["min_distinct_families"]:
                return False, i60, i120, "window_variety"
            i60 += 1
        caps = B.get("family_share_max_by_family") or {}
        while i120 < len(self.W120) and (self.W120[i120][1] <= upto + 1e-6 or final):
            a, b = self.W120[i120]
            share: dict[str, float] = {}
            for p in self._overlapping(picks, a, b):
                share[p.cand.family] = share.get(p.cand.family, 0.0) + max(0.0, min(p.end, b) - max(p.start, a))
            for fam, v in share.items():
                if v / (b - a) > caps.get(fam, B["family_share_max"]) + 1e-9:
                    return False, i60, i120, "variety_share"
            i120 += 1
        if not final:
            # windows still open: a family already past its cap of the whole window can never come back under it
            j = i120
            while j < len(self.W120) and self.W120[j][0] < upto - 1e-6:
                a, b = self.W120[j]
                share = {}
                for p in self._overlapping(picks, a, b):
                    share[p.cand.family] = share.get(p.cand.family, 0.0) + max(0.0, min(p.end, b, upto) - max(p.start, a))
                for fam, v in share.items():
                    if (v + self._forced(fam, upto, b)) / (b - a) > caps.get(fam, B["family_share_max"]) + 1e-9:
                        return False, i60, i120, "variety_share"
                j += 1
        return True, i60, i120, ""

    def _forced(self, fam: str, a: float, b: float) -> float:
        """Seconds in [a, b) of units that can ONLY be shot in family `fam` (look-ahead for the share cap)."""
        return sum(max(0.0, min(u.end, b) - max(u.start, a)) for u in self.units
                   if self.only_family[u.idx] == fam and u.end > a and u.start < b)

    @staticmethod
    def _overlapping(picks: tuple, a: float, b: float) -> list[Pick]:
        out = []
        for p in reversed(picks):
            if p.end <= a:
                break
            if p.start < b:
                out.append(p)
        return out

    # ------------------------------------------------------------ scoring

    def _score(self, st: State, c: Cand, u: Unit) -> tuple[float, str, list[str]]:
        s = c.relevance + self.bias.get((u.idx, c.move), 0.0)
        notes = []
        if c.move == "text_card" and c.component == "hero_number":
            # a third type card in one style within a minute reads as one card set over and over (plan_lint
            # type_runs): anything else the line has goes first
            near = sum(1 for p in st.picks[::-1][:12] if p.cand.move == "text_card" and p.cand.component == "hero_number"
                       and u.start - p.start <= TYPE_RUN_S)
            if near >= TYPE_RUN_N - 1:
                s -= 0.6
                notes.append("type_run")
        prev = st.picks[-1].cand if st.picks else None
        join = ""
        if prev is not None:
            join = self._joinable(prev, c) if (prev.component or prev.kind) == (c.component or c.kind) else ""
            if c.family == prev.family and c.family != "mechanism":
                s -= 0.18
            if c.move == prev.move and c.family != "mechanism":
                s -= 0.2
            if prev.move == "diagram_change" and c.move == "doc_pull":
                s += 0.15
                notes.append("evidence sandwich: the document proves the change just drawn")
            if prev.move == "doc_pull" and c.family == "mechanism" and len(st.picks) >= 2 and \
                    st.picks[-2].cand.family == "mechanism":
                s += 0.1
                notes.append("back to the diagram with the change applied")
            if prev.component == "doc_quote" and c.component == "hero_number" and c.figure is not None and \
                    c.figure.display.lstrip("−").replace(",", "") in prev.highlight.replace(",", ""):
                s += 0.15
                join = "carry"
                notes.append("the quote's figure carries into the card")
            if join == "carry":
                s += 0.12
                notes.append("figure carried from the previous card")
            elif join == "merge":
                s += 0.12
                notes.append("set against the last card's figure: one comparison card over both lines")
            elif join == "sequence":
                s += 0.06
        # recent repetition (the 60 s window)
        recent = [p for p in st.picks if p.end > u.start - 45]
        if any(p.cand.move == c.move for p in recent) and c.family != "mechanism":
            s -= 0.08 * sum(1 for p in recent if p.cand.move == c.move)
        if c.component == "macro_insert":
            # inserts punctuate: the same kind of insert (a second ticket, a second stamp) within a minute is the
            # boilerplate this move exists to break, and any insert right after another is a stutter
            kind = (c.props or {}).get("kind")
            for p in reversed(st.picks):
                if p.end < u.start - 60:
                    break
                if p.cand.component == "macro_insert":
                    s -= 0.45 if (p.cand.props or {}).get("kind") == kind else 0.0
                    s -= 0.2 if p.end >= u.start - 15 else 0.0
        if c.move == "text_card":
            # type cards are the last resort; each one in the last minute makes the next dearer
            s -= 0.12 * sum(1 for p in st.picks[-12:] if p.cand.move == "text_card" and p.end > u.start - 60)
        if c.diagram is not None:
            # no ping-pong: a punch back to a focus one of the last two diagram shots rested on
            recent_f = [p.cand.diagram.get("focus") for p in st.picks[-6:] if p.cand.diagram][-2:]
            if c.move != "diagram_change" and c.diagram.get("focus") in recent_f:
                s -= 0.2
        if c.family == "mechanism":
            last = [p for p in st.picks if p.cand.family == "mechanism"]
            if last and c.move != "diagram_change" and u.start - last[-1].end < 8:
                s -= 0.25
        # budget pressure: as a gap nears its limit, real pictures and footage are worth more
        g_real = (u.end - st.last_real) / self.B["real_picture_every_s"]
        g_move = (u.end - st.last_moving) / self.B["moving_footage_every_s"]
        if c.real and not c.literal_wrong:
            s += 0.35 * max(0.0, g_real - 0.45)
            # scarcity: a real picture spent early as plain B-roll is one the last act will not have
            left = len(self.real_pool - st.used)
            need = (self.total - u.end) / (0.85 * self.B["real_picture_every_s"])
            if left and need > 0 and c.relevance < 0.4:
                s -= 0.25 * min(2.0, need / left) * max(0.0, 0.7 - g_real)

        if c.moving and not c.literal_wrong:
            s += 0.45 * max(0.0, g_move - 0.4) + 0.05
        s += self._window_pressure(st, c, u)
        if self.look is not None:
            # the look system's world dimension (studio/look.py WorldPressure, docs/LOOK.md)
            s += self.look.score(st.picks, c, u.start, u.end)
        if c.provenance == "generated":
            s -= 0.08
        if c.move == "hero_field":
            s -= 0.04
        return s, join, notes

    def _open_windows(self, st: State, u: Unit) -> tuple:
        """What the 60 s and 2 min windows that close soonest after this unit already hold (cached per state)."""
        cache = st.__dict__.setdefault("_wc", {})
        hit = cache.get(u.idx)
        if hit is not None:
            return hit
        B = self.B
        w = next((x for x in self.W60[st.w60:] if x[1] >= u.end - 1e-6 and x[0] < u.end), None)
        moves, fams, frac = set(), set(), 0.0
        if w:
            on = [p for p in self._overlapping(st.picks, *w) if min(p.end, w[1]) - max(p.start, w[0]) >= 0.5]
            moves, fams = {p.cand.move for p in on}, {p.cand.family for p in on}
            frac = (u.end - w[0]) / (w[1] - w[0])
        w2 = next((x for x in self.W120[st.w120:] if x[1] >= u.end - 1e-6 and x[0] < u.end), None)
        share: dict[str, float] = {}
        if w2:
            for p in self._overlapping(st.picks, *w2):
                share[p.cand.family] = share.get(p.cand.family, 0.0) + max(0.0, min(p.end, w2[1]) - max(p.start, w2[0]))
        out = (moves, fams, frac, share, (w2[1] - w2[0]) if w2 else 120.0, w2[0] if w2 else 0.0)
        cache[u.idx] = out
        return out

    def _window_pressure(self, st: State, c: Cand, u: Unit) -> float:
        """Look-ahead for the window budgets: a move or family the closing window still lacks is worth more the
        nearer the window is to closing; a family near its 2 min share cap is worth less."""
        B = self.B
        moves, fams, frac, share, span, w2a = self._open_windows(st, u)
        s = 0.0
        urgency = 0.5 + 1.5 * max(0.0, frac - 0.3)
        if c.move not in moves and len(moves) < B["min_distinct_moves"] + 1:
            s += 0.05 * urgency
        if c.family not in fams and len(fams) < B["min_distinct_families"] + 1:
            s += 0.09 * urgency
        cap = (B.get("family_share_max_by_family") or {}).get(c.family, B["family_share_max"])
        after = (share.get(c.family, 0.0) + u.dur) / span
        if after > 0.7 * cap:
            s -= 0.35 * (after - 0.7 * cap) / (0.3 * cap)
        # pace: the family's share of the window SO FAR (elapsed time), so the cap is kept from the start
        elapsed = u.end - w2a
        if elapsed > 20:
            pace = (share.get(c.family, 0.0) + u.dur) / elapsed
            if pace > 0.9 * cap:
                s -= 3.0 * (pace - 0.9 * cap)
        # the film-level diagram cap: the 2 min window may run a diagram chapter long, but over the film the diagram
        # is one voice among several. Past the cap's pace a number beat goes to its substitutes (a ledger line, a
        # scale, a unit grid, a macro insert), which the same beat already offers as candidates.
        film_cap = B.get("diagram_film_share_max")
        if film_cap and c.move in ("diagram_punch", "diagram_compare") and u.end > 60:
            # only the re-framings: a state change is the story's step and the full view its establishing shot,
            # shown whatever the pace (capping those too broke the chain into relaxed constraints on ep01)
            fc = st.__dict__.setdefault("_fs", {})
            mech = fc.get("m")
            if mech is None:
                mech = fc["m"] = sum(p.end - p.start for p in st.picks if p.cand.family == "mechanism")
            pace = (mech + u.dur) / u.end
            if pace > film_cap:
                s -= 0.1 + 2.0 * (pace - film_cap)
        return s

    # ------------------------------------------------------------ the search

    def _advance(self, st: State, c: Cand, u: Unit, s: float, join: str) -> State | None:
        picks = st.picks + (Pick(u.idx, c, u.start, u.end, join or ("chain" if c.family == "mechanism" and st.picks
                                                                    and st.picks[-1].cand.family == "mechanism" else ""), s),)
        ok, i60, i120, why = self._windows_ok(picks, u.end, st.w60, st.w120, False)
        if not ok:
            return None
        d = st.d
        if c.diagram:
            # a new state starts from its own held-back parts (the last state's are gone with it)
            held = () if c.diagram["state"] != d.shown else d.hidden
            hidden = tuple(dict.fromkeys(x for x in (held + tuple(c.diagram.get("hidden") or ()))
                                         if x not in (c.diagram.get("revealed") or ())))
            d = replace(d, shown=c.diagram["state"], focus=c.diagram["focus"], last_t=u.end, hidden=hidden,
                        lit=(c.props.get("light") or [None])[0],
                        run=d.run + 1 if u.start - d.last_t < 1.0 else 1,
                        last_change_t=u.start if c.move == "diagram_change" else d.last_change_t,
                        full_chapters=d.full_chapters + ((u.chapter,) if c.diagram["focus"] == "all" else ()))
        mech = u.intent.mechanism
        if mech is not None and mech.source != "reveal":
            d = replace(d, story=mech.state)
        texts = st.texts + tuple((_norm_text(t), u.start, _norm_text(c.highlight), c.callback) for t in _texts(c)) + \
            tuple((f, u.start, "", c.callback) for f in _figs(c))
        return State(score=st.score + s, picks=picks, used=st.used | ({c.asset} if c.asset else set()),
                     last_real=u.end if c.real else st.last_real, last_moving=u.end if c.moving else st.last_moving,
                     last_field=u.start if c.move == "hero_field" else st.last_field,
                     cards=st.cards | ({u.chapter} if c.move == "text_card" else set()),
                     last_plate=u.start if c.component == "illustration_plate" else st.last_plate,
                     d=d, texts=texts, w60=i60, w120=i120, relaxed=st.relaxed,
                     clips=st.clips + (((c.asset.split("@")[0], u.start),) if c.asset and "@" in c.asset else ()))

    def _cands(self, st: State, u: Unit) -> list[Cand]:
        """The unit's static candidates plus the diagram's, which depend on the chain so far. A stand-in diagram shot
        (a relight, or a spotlight straight after another diagram shot: moves.stands_in) takes only a type card's
        place: never on a line with a real picture of its own, used elsewhere or not (the pictures stay where the
        plan puts them), and each actor's relight once per state (never relaxed back)."""
        sc = self.static[u.idx]
        dc = diagram_candidates(self.inp, self.units, u, st.d, self.R)
        if any(c.real for c in sc):
            sc = [c for c in sc if not stands_in(c)]
            dc = [c for c in dc if not stands_in(c)]
        dc = [c for c in dc if not stands_in(c) or c.asset not in st.used]
        return sc + dc

    def evaluate(self, st: State, u: Unit) -> list[tuple[Cand, float, str, str]]:
        """Every candidate of `u` after state `st`: (candidate, score, join, why not or '')."""
        out = []
        for c in self._cands(st, u):
            bad = self._hard(st, c, u) + self._gap_ok(st, c, u)
            s, join, _ = self._score(st, c, u)
            if not bad and self._advance(st, c, u, s, join) is None:
                bad = ["window"]
            out.append((c, s, join, ", ".join(bad)))
        return out

    def replay(self, final: State) -> list[tuple[Pick, State]]:
        """The chosen path with the state BEFORE each pick (for the explanations)."""
        st = State()
        out = []
        for p in final.picks:
            out.append((p, st))
            u = self.units[p.unit]
            ns = self._advance(st, p.cand, u, p.score, p.join)
            if ns is None:
                i60, i120 = self._skip_windows(u.end, st.w60, st.w120)
                ns = self._advance(replace(st, w60=len(self.W60), w120=len(self.W120)), p.cand, u,
                                   p.score, p.join)
                ns.w60, ns.w120 = i60, i120
            st = ns
        return out

    def run(self) -> State:
        beam = [State()]
        for u in self.units:
            nxt: list[State] = []
            blocked: dict[str, int] = {}
            for st in beam:
                cands = self._cands(st, u)
                for c in cands:
                    bad = self._hard(st, c, u) + self._gap_ok(st, c, u)
                    s, join, notes = self._score(st, c, u)
                    if bad:
                        for b in bad:
                            blocked[b] = blocked.get(b, 0) + 1
                        continue
                    ns = self._advance(st, c, u, s, join)
                    if ns is None:
                        blocked["window"] = blocked.get("window", 0) + 1
                        continue
                    if not self._fit_real(c) and u.end - st.last_real > self.B["real_picture_every_s"] + 1e-6 and \
                            not any(b == "real_gap" and t >= st.last_real for t, b, _ in st.relaxed):
                        # the budget gave way (no fit real picture here): said, once per gap
                        ns.relaxed = st.relaxed + ((u.start, "real_gap", f"{u.id}: every real option is literal-but-wrong "
                                                                           f"or under the relevance floor"),)
                    if not (c.moving and self._fit_real(c)) and u.end - st.last_moving > self.B["moving_footage_every_s"] + 1e-6 and \
                            not any(b == "footage_gap" and t >= st.last_moving for t, b, _ in ns.relaxed):
                        ns.relaxed = ns.relaxed + ((u.start, "footage_gap", f"{u.id}: every footage option is literal-but-wrong "
                                                                             f"or under the relevance floor"),)
                    if notes:
                        c = replace(c, why=c.why + "; " + "; ".join(notes))
                        ns.picks = ns.picks[:-1] + (replace(ns.picks[-1], cand=c),)
                    nxt.append(ns)
            if not nxt:
                nxt = self._relax(beam, u, blocked)
            # dedupe by signature, keep the best of each, then the top `beam`
            best: dict = {}
            for st in sorted(nxt, key=lambda x: -x.score):
                best.setdefault(st.sig(), st)
            beam = sorted(best.values(), key=lambda x: -x.score)[: self.beam]
        # the end card closes the last windows
        final = []
        for st in beam:
            picks = st.picks
            if self.end_card:
                ec = self.end_cand
                picks = picks + (Pick(len(self.units), ec, self.end_card[0], self.end_card[1]),)
            ok, *_ = self._windows_ok(picks, self.total, st.w60, st.w120, True)
            gap_r = self.total - st.last_real > self.B["real_picture_every_s"]
            gap_m = self.total - st.last_moving > self.B["moving_footage_every_s"]
            pen = (0 if ok else 5) + (3 if gap_r else 0) + (3 if gap_m else 0)
            final.append((st.score - pen, st, ok, gap_r, gap_m))
        final.sort(key=lambda x: -x[0])
        _, st, ok, gap_r, gap_m = final[0]
        rel = list(st.relaxed)
        if not ok:
            rel.append((self.total, "window_variety", "the last windows (with the end card)"))
        if gap_r:
            rel.append((self.total, "real_gap", f"{st.last_real:.0f}s-{self.total:.0f}s"))
        if gap_m:
            rel.append((self.total, "footage_gap", f"{st.last_moving:.0f}s-{self.total:.0f}s"))
        st.relaxed = tuple(rel)
        return st

    end_cand: Cand | None = None
    look = None   # studio.look.WorldPressure: scores the world a candidate would sit in (None = off)

    # When nothing fits a unit, constraints give way cumulatively in this order (softest first). The plan lint's own
    # repair bans ("banned") and then QC send-back constraints ("repair") come late: they record a finding about this
    # very unit; then a texture subject shown again too soon or too often ("subject_near", "subject_cap": a third
    # cotton field in a salad-oil story is worse than one more type card); then a single-use picture held for the
    # later line it fits ("plate_hold": a lint ban on a type
    # card is no reason to spend a picture where it fits worse); a picture shown twice ("reuse") is the last to give. Every relaxation is reported.
    RELAX_ORDER = ("literal_wrong", "reserve", "window_variety", "variety_share", "real_gap", "footage_gap", "plate_spacing", "hero_spacing",
                   "back_to_back", "text_cards", "figure_repeat", "clip_cap", "hold", "text_repeat", "clip_near", "banned",
                   "subject_near", "subject_cap", "plate_hold",
                   "repair", "reuse", "jump")

    def _relax(self, beam: list[State], u: Unit, blocked: dict[str, int]) -> list[State]:
        """Nothing fits: allow the softest blocking constraints (cumulatively, in RELAX_ORDER) for this unit only,
        and record what was broken."""
        for k in range(1, len(self.RELAX_ORDER) + 1):
            allowed = set(self.RELAX_ORDER[:k])
            out: list[State] = []
            for st in beam:
                for c in self._cands(st, u):
                    bad = self._hard(st, c, u) + self._gap_ok(st, c, u)
                    if not set(bad) <= allowed:
                        continue
                    s, join, _ = self._score(st, c, u)
                    picks = st.picks + (Pick(u.idx, c, u.start, u.end, join),)
                    ok, _, _, why = self._windows_ok(picks, u.end, st.w60, st.w120, False)
                    if not ok:
                        if why not in allowed:
                            continue
                        bad.append(why)
                    ns = self._advance_force(st, c, u, s - 1.0 * len(bad), join)
                    ns.relaxed = st.relaxed + tuple((u.start, b, u.id) for b in dict.fromkeys(bad))
                    out.append(ns)
            if out:
                self.log.append(f"{u.id}: relaxed {sorted(allowed & set(b for st in out for _, b, _ in st.relaxed))}")
                return out
        return self._fallback(beam, u)

    def _fallback(self, beam: list[State], u: Unit) -> list[State]:
        """Past every relaxation (a constraint outside RELAX_ORDER, or a unit with no candidate at all): the best
        candidate ignoring every constraint, else a plain card of the line. Reported as `no_candidate`; never a
        crash."""
        from .moves import finish
        out: list[State] = []
        for st in beam:
            cands = self._cands(st, u)
            best = None
            for c in cands:
                s, join, _ = self._score(st, c, u)
                if best is None or s > best[1]:
                    best = (c, s, join)
            if best is None:
                # the line's strongest clause or phrase, else its words cut at a phrase end: never the sentence cut
                # at 80 characters mid-word ("... in nineteen eig", ep02 u036: ten such title cards)
                prev = self.units[u.idx - 1] if u.idx > 0 and self.units[u.idx - 1].para == u.para else None
                title = fallback_title(u.display or u.text, (prev.display or prev.text) if prev is not None else "")
                c = finish(Cand("", "", "graphic", "title_card", {"title": title}, None, [], 0.0,
                                "fallback: no candidate fits this line; a plain card of it", designed=False,
                                camera="none"), u, self.R)
                best = (c, 0.0, "")
            c, s, join = best
            ns = self._advance_force(st, c, u, s - 5.0, join)
            ns.relaxed = st.relaxed + ((u.start, "no_candidate", u.id),)
            out.append(ns)
        self.log.append(f"{u.id}: no candidate passes even with every constraint relaxed: fallback")
        return out

    def _advance_force(self, st: State, c: Cand, u: Unit, s: float, join: str) -> State:
        ns = self._advance(replace(st, w60=len(self.W60), w120=len(self.W120)), c, u, s, join)
        ns.w60, ns.w120 = self._skip_windows(u.end, st.w60, st.w120)
        return ns

    def _skip_windows(self, upto: float, i60: int, i120: int) -> tuple[int, int]:
        while i60 < len(self.W60) and self.W60[i60][1] <= upto + 1e-6:
            i60 += 1
        while i120 < len(self.W120) and self.W120[i120][1] <= upto + 1e-6:
            i120 += 1
        return i60, i120
