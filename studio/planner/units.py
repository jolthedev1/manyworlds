"""Step 1 of VISUAL_AUDIT §4.2: visual units.

The narration is cut into units of about 2.2-7.5 s, each of which will get one shot. Cuts fall where an editor
would put them: on sentence starts, then clause boundaries (punctuation, a breath of >= 180 ms), and just BEFORE a
spoken figure (so a number card opens no more than ~1 s before its number is said, rule D4). Paragraphs are hard
boundaries. A dynamic programme per paragraph picks the boundaries with the lowest cost; the cost prefers units of
about 4.5 s (Wendover's explain cadence) and never allows one under 2.2 s unless the paragraph itself is shorter.
"""
from __future__ import annotations

import difflib

from ..editorial.cut_qc import spoken_numbers
from .inputs import align, norm, tokens
from .model import Inputs, Unit

LEAD = 0.08          # a cut lands just before its first word
MIN_U, MAX_U = 2.2, 7.5
TARGET = 4.5
CONJ = {"and", "but", "so", "which", "because", "though", "when", "while", "then", "or"}
ROLE_RANK = ["reveal", "turn", "hook", "evidence", "callback", "payoff", "setup", "scene", "button", "explain"]


def _boundary_costs(inp: Inputs) -> dict[int, float]:
    """word index -> cost of starting a unit there (absent = not a boundary)."""
    W = inp.words
    cost: dict[int, float] = {}
    for s in inp.sentences:
        cost[s.i0] = 0.0
        toks = tokens(s.text)
        idx = align(toks, W[s.i0:s.i1])
        for k, t in enumerate(toks[:-1]):
            j = s.i0 + idx[k] + 1
            if s.i0 < j < s.i1 and (t[-1:] in ",;:—–" or t.endswith(("—", ":", ",\"", ",”"))):
                cost[j] = min(cost.get(j, 9), 0.25)
    for i in range(1, len(W)):
        gap = W[i][1] - W[i - 1][2]
        if gap >= 0.18:
            cost[i] = min(cost.get(i, 9), 0.35)
        if norm(W[i][0]) in CONJ:
            cost[i] = min(cost.get(i, 9), 0.55)
    # before a figure with a unit ($, %, ¢) a cut is a REWARD: a number card may open no more than ~1 s before
    # its number is said (D4), so the unit has to start there; the word before it ("about") is better still
    starts = {round(sp.start, 3): sp for sp in spoken_numbers(W) if not sp.year}
    for i, (_, a, _) in enumerate(W):
        sp = starts.get(round(a, 3))
        if sp is None:
            continue
        c = -0.3 if sp.unit in ("$", "%", "¢") else 0.2
        j = i - 1 if i > 0 and norm(W[i - 1][0]) in ("about", "roughly", "nearly", "almost", "by", "to", "at") else i
        cost[j] = min(cost.get(j, 9), c)
    return cost


def _segment(lo: int, hi: int, t_end: float, inp: Inputs, cost: dict[int, float]) -> list[int]:
    """Boundaries (word indices, first = lo) for words [lo, hi) that minimise the DP cost."""
    W = inp.words
    t = lambda i: W[i][1] if i < hi else t_end
    cands = [i for i in range(lo + 1, hi) if i in cost]
    pts = [lo] + cands + [hi]
    best = {lo: (0.0, None)}
    for j in pts[1:]:
        for i in pts:
            if i >= j or i not in best:
                continue
            d = t(j) - t(i)
            if d > MAX_U + 2.5:
                continue
            c = best[i][0] + (cost.get(j, 0.0) if j < hi else 0.0) + 0.08 * (d - TARGET) ** 2
            if d < MIN_U:
                c += 6.0
            elif d > MAX_U:
                c += 3.0 + (d - MAX_U)
            if j not in best or c < best[j][0] - 1e-9:
                best[j] = (c, i)
    out, j = [], hi
    while j is not None and j != lo:
        j = best[j][1]
        if j is not None:
            out.append(j)
    return sorted(out) or [lo]


def display_cut(words: list[str], display: str, a: int, b: int) -> str | None:
    """The display text for spoken words [a, b) of a sentence whose spoken words are `words` and whose display form
    is `display` ("nineteen eighty one" is "1981" there). The cut points are mapped through the words both forms
    share; None when a cut falls inside a stretch the two forms write differently (a figure, a date)."""
    if a <= 0 and b >= len(words):
        return display
    dt = display.split()
    sa = [norm(w) for w in words]
    sb = [norm(t) for t in dt]
    pos: dict[int, int] = {}
    for blk in difflib.SequenceMatcher(None, sa, sb, autojunk=False).get_matching_blocks():
        for k in range(blk.size):
            pos[blk.a + k] = blk.b + k
    def at(i: int) -> int | None:
        if i <= 0:
            return 0
        if i >= len(sa):
            return len(dt)
        return pos.get(i)  # the first word after the cut must be one both forms share
    x, y = at(a), at(b)
    if x is None or y is None or y <= x:
        return None
    return " ".join(dt[x:y])


def _split_display(W, ss, i0: int, i1: int, text: str) -> str:
    parts = []
    for s in ss:
        words = [w for w, _, _ in W[s.i0:s.i1]]
        d = display_cut(words, s.display or s.text, max(i0, s.i0) - s.i0, min(i1, s.i1) - s.i0)
        if d is None:
            return text
        parts.append(d)
    return " ".join(parts)


def make_units(inp: Inputs) -> list[Unit]:
    W = inp.words
    cost = _boundary_costs(inp)
    paras: list[list] = []
    for s in inp.sentences:
        if paras and paras[-1][-1].para == s.para:
            paras[-1].append(s)
        else:
            paras.append([s])
    # paragraphs shorter than a unit join the next one (a one-line question, "Almost everything.")
    merged: list[list] = []
    for p in paras:
        if merged and (merged[-1][-1].t1 - merged[-1][0].t0) < MIN_U:
            merged[-1] += p
        else:
            merged.append(p)
    bounds: list[int] = []
    for k, p in enumerate(merged):
        lo, hi = p[0].i0, p[-1].i1
        t_end = merged[k + 1][0].t0 if k + 1 < len(merged) else W[hi - 1][2] + 0.6
        bounds += _segment(lo, hi, t_end, inp, cost)
    bounds = sorted(set(bounds))
    sent_of = {}
    for s in inp.sentences:
        for i in range(s.i0, s.i1):
            sent_of[i] = s
    units: list[Unit] = []
    end_words = W[-1][2] + 0.6
    for k, i0 in enumerate(bounds):
        i1 = bounds[k + 1] if k + 1 < len(bounds) else len(W)
        ss = []
        for i in range(i0, i1):
            s = sent_of.get(i)
            if s is not None and (not ss or ss[-1] is not s):
                ss.append(s)
        if not ss:
            continue
        start = 0.0 if not units else max(units[-1].start + 0.5, round(W[i0][1] - LEAD, 3))
        text = " ".join(w for w, _, _ in W[i0:i1])
        # the display twin of the span: the sentences' display text when the unit holds whole sentences
        # (for a span that splits a sentence: that part of the sentence's display text, mapped through the words
        # both forms share, so a card shows "1981" rather than "nineteen eighty one")
        disp = " ".join(s.display for s in ss) if (ss[0].i0 >= i0 and ss[-1].i1 <= i1) else _split_display(W, ss, i0, i1, text)
        role = min((s.role for s in ss), key=lambda r: ROLE_RANK.index(r) if r in ROLE_RANK else 99)
        u = Unit(id=f"u{len(units) + 1:03d}", idx=len(units), para=ss[0].para, chapter=ss[0].chapter,
                 chapter_title=ss[0].chapter_title, sentences=[s.id for s in ss], i0=i0, i1=i1, t0=W[i0][1],
                 t1=W[i1 - 1][2], start=start, end=0.0, text=text, display=disp, role=role,
                 facts=sorted({f for s in ss for f in s.facts}))
        units.append(u)
    for a, b in zip(units, units[1:]):
        a.end = b.start
    if units:
        units[-1].end = round(end_words, 3)
    for k, u in enumerate(units):
        u.first_in_chapter = k == 0 or units[k - 1].chapter != u.chapter
        u.last_in_chapter = k == len(units) - 1 or units[k + 1].chapter != u.chapter
        u.first_in_para = k == 0 or units[k - 1].para != u.para
    return units
