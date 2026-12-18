"""S7: the hard checks, in code. No model calls; each failure names the sentence and the time.

    run_all(script, arch, facts, cfg) -> Report

Checks (thresholds are initial values, to be calibrated on real retention curves; see docs/STORY_ENGINE.md):
  loops        question ledger: never 20 s with nothing open; a new or raised question every 60 s; the central
               question not closed before 85%; every loop closes (series hook excepted); no loop closed within
               10 s unless micro; at most 4 ACTIVE loops (opened or re-armed in the last 120 s; replaces the house
               cap of 2, which forbade nesting); a loop held open longer than 180 s is re-armed at least every 180 s
  causality    every paragraph after the first links BUT or THEREFORE (one MEANWHILE allowed); sequence links match
               the architecture; at most 10% of paragraphs open on chronology ("Then", "In nineteen ...")
  plants       every suspense reveal is planted before its payoff, with its anchor word in both; a reveal paid after
               50% has its anchor said before the payoff paragraph
  embargo      nothing on the "must not reveal before minute N" list is said early
  promise      the title promise is paid in the first 20 s
  specificity  concrete tokens per 100 words, and no 150-word window under the floor; abstraction ceiling
  numbers      number fog: <=3 spoken figures per 52 words, <=1 per sentence unless a comparison, and every headline
               figure (a million or more) converted within two sentences
  protagonist  named or unambiguously referred to in every 90 s window (one declared away-sequence <=120 s excepted);
               every sequence has a named person
  scenes       >=30% of runtime in scene (names the exposition to convert); <=90 s of exposition with nobody in
               it; each sequence the design stages opens in scene
  honesty      at most 2 hedges, never a hedge paragraph, never a hedge ending a sequence in the last 20%
  narration    no narrated fact-checking, no narrator credentials, no advice
  template     no signature move, no shared 5-gram with another story's script, no past thesis or ending, and a
               structure fingerprint that differs from the previous episode's in >=2 of 4
  visual       (directed scripts) every sentence has a visual engine; long sentences have builds; every spoken figure
               is on screen; quoted words have a document quote; spine changes fire on a word that is said
  lint         the house lint (banned phrases and patterns are hard; rhythm is advice)
  form         runtime within the format band; no digits in the voice-over; display twin aligned
  facts        known fact ids only, no banned facts, no forbidden wording, every figure cites a fact
  repetition   (studio.story.shape) no non-name phrase of 3+ words, weekday or spoken figure said more than 3
               times: the one story-shape rule that may veto (13 of 13 decisive judged/gold pairs agree)
  shape        (studio.story.shape, advice) the salad-oil critique's rules: the cold-open checklist, the starkest
               contrast and the visual mechanism in the first ~150 words, teases paid within ~300 words, no recap
               before 70%, at most 2 new figures a paragraph, one value per quantity, distinct labels for
               look-alike entities, an ending on the opening's person and image, people (not institutions) as the
               sentences' subjects
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from . import textkit as K
from .facts import FactSheet
from .schemas import Architecture, DirectedScriptV4, DirectedSentence

CORPUS = Path(__file__).with_name("corpus.yaml")
REPO = Path(__file__).resolve().parents[2]


@dataclass
class Problem:
    check: str
    msg: str
    sid: str = ""
    t: float | None = None
    hard: bool = True

    def line(self) -> str:
        where = f"[{self.sid} {K.T.mmss(self.t)}] " if self.sid and self.t is not None else (f"[{self.sid}] " if self.sid else "")
        return f"{self.check}: {where}{self.msg}"


@dataclass
class Report:
    problems: list[Problem] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)
    ran: list[str] = field(default_factory=list)

    @property
    def hard(self) -> list[Problem]:
        return [p for p in self.problems if p.hard]

    @property
    def ok(self) -> bool:
        return not self.hard

    def by_check(self) -> dict[str, list[Problem]]:
        out: dict[str, list[Problem]] = {c: [] for c in self.ran}
        for p in self.problems:
            out.setdefault(p.check, []).append(p)
        return out

    def summary(self) -> dict:
        return {c: {"ok": not any(p.hard for p in ps), "hard": sum(p.hard for p in ps), "advice": sum(not p.hard for p in ps)}
                for c, ps in self.by_check().items()}

    def markdown(self) -> str:
        L = ["# Hard-check report", "", f"**{'PASS' if self.ok else 'FAIL'}**: {len(self.hard)} hard problems, "
             f"{len(self.problems) - len(self.hard)} advisories", "", "| Check | Result | Hard | Advice |", "|---|---|---|---|"]
        for c, s in self.summary().items():
            L.append(f"| {c} | {'pass' if s['ok'] else 'FAIL'} | {s['hard']} | {s['advice']} |")
        L += ["", "## Problems"]
        L += [f"- {'HARD' if p.hard else 'advice'} {p.line()}" for p in self.problems] or ["- none"]
        L += ["", "## Metrics", "```", yaml.safe_dump(self.metrics, sort_keys=False, width=120).strip(), "```"]
        return "\n".join(L)

    def feedback(self, limit: int = 30) -> str:
        return "\n".join(f"- {p.line()}" for p in self.hard[:limit])


@dataclass
class CheckConfig:
    story_id: str = ""
    words: tuple[int, int] = (1500, 2300)
    directed: bool = True  # run the visual checks (only after the direction pass)
    corpus: Path = CORPUS
    min_concrete_per_100: float = 11.0
    min_window_concrete: float = 9.0
    max_abstract_per_100: float = 1.5
    max_hedges: int = 2
    max_figures_per_52: int = 3
    first_open_by_s: float = 10.0
    dead_air_s: float = 20.0
    new_question_s: float = 60.0
    central_close_frac: float = 0.85
    max_active: int = 4
    active_window_s: float = 120.0
    rearm_s: float = 180.0
    presence_s: float = 90.0
    scene_share: float = 0.30
    max_exposition_s: float = 90.0
    fingerprint: dict | None = None  # this episode's structure fingerprint (open, midpoint, ending, stake)
    labelled: bool = True  # False for a plain-text script (no author labels): label-based checks are skipped
    # the packaging contract (studio.schemas.creative.HookContract) and the facts that may be said (its picture's
    # words are grounded in them): check_promise holds the script's first payoff_by_s seconds to it
    contract: Any = None
    contract_facts: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- helpers

def retime(script: DirectedScriptV4) -> DirectedScriptV4:
    """t_start/t_end from words at the script's pace, plus the delivery pauses."""
    t = 0.0
    for s in script.sentences:  # the measured pace already includes ordinary breaths; only extra silence adds time
        t += s.delivery.pause_before_s
        s.t_start = round(t, 2)
        t += len(s.vo.split()) * 60.0 / script.wpm
        s.t_end = round(t, 2)
        t += max(0.0, s.delivery.pause_after_s - 0.25)
    return script


def has_topic(text: str, term: str) -> bool:
    """Topic words (embargo terms, title-promise terms) match with inflections ('fraud' finds 'fraudulent',
    'forever' finds 'forevers'): the script_engine.coverage matcher from the v2 gate calibration (3926c06).
    Names and reveal anchors use _has (exact), so the anchor 'Bag' never matches 'baggage'."""
    from ..script_engine import coverage as COV
    return bool(term.strip()) and bool(re.search(COV.term_pattern(term), COV._norm(text)))


def _has(text: str, term: str) -> bool:
    return bool(re.search(r"(?<![A-Za-z])" + re.escape(term.lower()) + r"(?![A-Za-z])", text.lower()))


def loop_kinds(arch: Architecture | None, script: DirectedScriptV4) -> dict[str, str]:
    kinds = {lp.id: lp.kind for lp in (arch.loops if arch else script.loops)}
    return kinds


# ---------------------------------------------------------------- checks

def check_loops(s: DirectedScriptV4, arch: Architecture | None, cfg: CheckConfig, R: Report) -> None:
    if not cfg.labelled:
        R.metrics["loops"] = "n/a: unlabelled script"
        return
    R.ran.append("loops")
    kinds = loop_kinds(arch, s)
    total = s.runtime_s() or 1.0
    opened: dict[str, float] = {}
    last_touch: dict[str, float] = {}
    closed: dict[str, float] = {}
    events_t: list[float] = []  # opens and raises
    empty_since: float | None = 0.0
    over_cap = False
    first_open = None
    max_active = 0
    for x in s.sentences:
        for e in x.loops:
            if e.op == "open":
                if e.id in opened:
                    R.problems.append(Problem("loops", f"{e.id} opened twice", x.id, x.t_start))
                    continue
                opened[e.id] = last_touch[e.id] = x.t_start
                events_t.append(x.t_start)
                first_open = first_open if first_open is not None else x.t_start
            elif e.op == "raise":
                if e.id not in opened or e.id in closed:
                    R.problems.append(Problem("loops", f"{e.id} raised but not open", x.id, x.t_start))
                    continue
                last_touch[e.id] = x.t_start
                events_t.append(x.t_start)
            elif e.op == "close":
                if e.id not in opened or e.id in closed:
                    R.problems.append(Problem("loops", f"{e.id} closed but never opened", x.id, x.t_start))
                    continue
                dt = x.t_end - opened[e.id]
                if dt < 10 and kinds.get(e.id) != "micro":
                    R.problems.append(Problem("loops", f"{e.id} closed {dt:.0f} s after it opened (only micro loops "
                                                       "may close inside 10 s: the mystery is answered at once)", x.id, x.t_start))
                gap = x.t_start - last_touch[e.id]
                if dt > cfg.rearm_s and gap > cfg.rearm_s:
                    R.problems.append(Problem("loops", f"{e.id} paid off after {gap:.0f} s untouched (re-arm a long loop "
                                                       f"every {cfg.rearm_s:.0f} s)", x.id, x.t_start))
                closed[e.id] = x.t_end
        open_now = [i for i in opened if i not in closed]
        active = [i for i in open_now if x.t_start - last_touch[i] <= cfg.active_window_s]
        max_active = max(max_active, len(active))
        if len(active) > cfg.max_active:
            if not over_cap:  # one problem per stretch over the cap, at the sentence where it starts
                R.problems.append(Problem("loops", f"{len(active)} active questions at once ({', '.join(active)}); "
                                                   f"the cap is {cfg.max_active} (park one or close one)", x.id, x.t_start))
            over_cap = True
        else:
            over_cap = False
        if open_now:
            if empty_since is not None and x.t_start - empty_since > cfg.dead_air_s and empty_since > 0:
                R.problems.append(Problem("loops", f"nothing open for {x.t_start - empty_since:.0f} s", x.id, x.t_start))
            empty_since = None
        elif empty_since is None:
            empty_since = x.t_end
    if empty_since is not None and total - empty_since > cfg.dead_air_s:
        R.problems.append(Problem("loops", f"nothing open for the last {total - empty_since:.0f} s"))
    for i, t0 in opened.items():
        if i not in closed and kinds.get(i) != "series":
            R.problems.append(Problem("loops", f"{i} opened at {K.T.mmss(t0)} and never closes (only the series hook may stay open)"))
    if first_open is None or first_open > cfg.first_open_by_s:
        R.problems.append(Problem("loops", f"the first question opens at {K.T.mmss(first_open or total)} (by "
                                           f"{cfg.first_open_by_s:.0f} s)"))
    ts = [0.0] + sorted(events_t) + [min(total, max(closed.values(), default=total))]
    for a, b in zip(ts, ts[1:]):
        if b - a > cfg.new_question_s:
            R.problems.append(Problem("loops", f"no new or raised question between {K.T.mmss(a)} and {K.T.mmss(b)} "
                                               f"({b - a:.0f} s; max {cfg.new_question_s:.0f})"))
    central = [i for i, k in kinds.items() if k == "central"]
    if not central:
        R.problems.append(Problem("loops", "the architecture names no central question"))
    for c in central:
        if c not in opened:
            R.problems.append(Problem("loops", f"the central question {c} never opens"))
        elif c in closed and closed[c] < cfg.central_close_frac * total:
            R.problems.append(Problem("loops", f"the central question {c} closes at {K.T.mmss(closed[c])}, before "
                                               f"{int(cfg.central_close_frac * 100)}% ({K.T.mmss(cfg.central_close_frac * total)})"))
        elif c in opened and opened[c] > 90:
            R.problems.append(Problem("loops", f"the central question {c} opens late ({K.T.mmss(opened[c])})", hard=False))
    R.metrics["loops"] = {"opened": len(opened), "closed": len(closed), "max_active": max_active,
                          "opened_first_90s": sum(t <= 90 for t in opened.values())}


def check_causality(s: DirectedScriptV4, arch: Architecture | None, cfg: CheckConfig, R: Report) -> None:
    if not cfg.labelled:
        R.metrics["causality"] = "n/a: unlabelled script"
        return
    R.ran.append("causality")
    paras = s.paragraphs()
    meanwhile = 0
    chrono = 0
    seq_first: dict[str, DirectedSentence] = {}
    for k, p in enumerate(paras):
        head = p[0]
        seq_first.setdefault(head.sequence, head)
        link = head.link or "OPEN"
        if k == 0:
            continue
        if link == "OPEN":
            R.problems.append(Problem("causality", "paragraph has no BUT/THEREFORE link ('and then' structure)", head.id, head.t_start))
        if link == "MEANWHILE":
            meanwhile += 1
        if K.CHRONO.match(head.vo.strip()):
            chrono += 1
    if meanwhile > 1:
        R.problems.append(Problem("causality", f"{meanwhile} MEANWHILE links (at most one)"))
    if paras and chrono > max(1, round(0.10 * len(paras))):
        R.problems.append(Problem("causality", f"{chrono} of {len(paras)} paragraphs open on chronology (at most 10%)"))
    if arch:
        for q in arch.sequences[1:]:
            h = seq_first.get(q.id)
            if h and q.link_in in ("BUT", "THEREFORE") and h.link not in ("BUT", "THEREFORE"):
                R.problems.append(Problem("causality", f"sequence {q.id} should enter on {q.link_in}; its first "
                                                       f"paragraph is labelled {h.link}", h.id, h.t_start))
    R.metrics["causality"] = {"paragraphs": len(paras), "chronology_openers": chrono, "meanwhile": meanwhile,
                              "but": sum((p[0].link == "BUT") for p in paras), "therefore": sum((p[0].link == "THEREFORE") for p in paras)}


def check_plants(s: DirectedScriptV4, arch: Architecture | None, cfg: CheckConfig, R: Report) -> None:
    if not cfg.labelled:
        R.metrics["plants"] = "n/a: unlabelled script"
        return
    R.ran.append("plants")
    reveals = arch.reveals if arch else s.reveals
    total = s.runtime_s() or 1.0
    idx = {x.id: i for i, x in enumerate(s.sentences)}
    for rv in reveals:
        plants = [x for x in s.sentences if f"P:{rv.id}" in x.reveals]
        pays = [x for x in s.sentences if f"R:{rv.id}" in x.reveals]
        if not pays:
            R.problems.append(Problem("plants", f"reveal {rv.id} ({rv.what[:60]}) is never paid off"))
            continue
        pay = pays[0]
        para = [x for x in s.sentences if x.beat == pay.beat]
        if not any(_has(x.vo, rv.anchor) for x in para):
            R.problems.append(Problem("plants", f"reveal {rv.id}'s payoff paragraph never says its anchor '{rv.anchor}'", pay.id, pay.t_start))
        if rv.kind == "suspense":
            if not plants or idx[plants[0].id] >= idx[pay.id]:
                R.problems.append(Problem("plants", f"suspense reveal {rv.id} ('{rv.anchor}') is not planted before its payoff",
                                          pay.id, pay.t_start))
            elif not _has(plants[0].vo, rv.anchor):
                R.problems.append(Problem("plants", f"the plant for {rv.id} does not say its anchor '{rv.anchor}'",
                                          plants[0].id, plants[0].t_start))
        if pay.t_start > 0.5 * total:
            first = next((x for x in s.sentences if _has(x.vo, rv.anchor)), None)
            if first is None or first.beat == pay.beat:
                R.problems.append(Problem("plants", f"'{rv.anchor}' first appears at its own payoff after the midpoint "
                                                    f"(reveal {rv.id} is unplanted)", pay.id, pay.t_start))
    R.metrics["plants"] = {"reveals": len(reveals), "suspense": sum(r.kind == "suspense" for r in reveals)}


def check_embargo(s: DirectedScriptV4, arch: Architecture | None, cfg: CheckConfig, R: Report) -> None:
    R.ran.append("embargo")
    # embargo times are set for the design's length; a script cut shorter keeps each reveal at the same point in
    # the story, so the clock scales with it (a cut must never read as "revealing early")
    scale = 1.0
    if arch and getattr(arch, "target_words", 0) and s.sentences:
        designed = arch.target_words / 155 * 60  # the house read, 155 wpm
        actual = max(x.t_start for x in s.sentences)
        if designed > 0 and actual > 0:
            scale = min(1.0, actual / designed)
    for em in (arch.embargo if arch else s.embargo):
        limit = em.not_before_s * scale
        for x in s.sentences:
            if x.t_start >= limit:
                break
            hit = [t for t in em.anchor_terms if t.strip() and has_topic(x.vo, t)]
            if hit:
                R.problems.append(Problem("embargo", f"says '{hit[0]}' before {K.T.mmss(limit)} "
                                                     f"(embargoed: {em.what[:80]})", x.id, x.t_start))
                break


def check_promise(s: DirectedScriptV4, arch: Architecture | None, cfg: CheckConfig, R: Report) -> None:
    R.ran.append("promise")
    c = cfg.contract
    if c is not None:
        # the packaging contract: its words and something the viewer clicked on inside payoff_by_s (hard), and the
        # thumbnail picture's grounded words (advice: the design and the opens are held to it before this)
        from ..ideation.contract import hook_problems, image_problems
        said = " ".join(x.vo for x in s.sentences)
        for m in hook_problems(c, said):
            R.problems.append(Problem("promise", f"packaging contract: {m}"))
        window = " ".join(said.split()[: int(c.payoff_by_s * 155 / 60)])
        gone = image_problems(c, window, cfg.contract_facts)
        if gone:
            R.problems.append(Problem("promise", f"packaging contract: the first {c.payoff_by_s:g} s never show the "
                                                 f"thumbnail's {', '.join(gone)}", hard=False))
    terms = [t for t in (arch.promise_terms if arch else []) if t.strip()]
    if not terms:
        return
    first20 = " ".join(x.vo for x in s.sentences if x.t_start < 20.0)
    if not any(has_topic(first20, t) for t in terms):
        R.problems.append(Problem("promise", f"the first 20 s never says the title promise ({', '.join(terms)})"))


def check_specificity(s: DirectedScriptV4, arch, cfg: CheckConfig, R: Report) -> None:
    R.ran.append("specificity")
    W = s.words() or 1
    c = sum(K.concrete_count(x.vo) for x in s.sentences)
    a = sum(K.abstract_count(x.vo) for x in s.sentences)
    per = 100 * c / W
    if per < cfg.min_concrete_per_100:
        R.problems.append(Problem("specificity", f"{per:.1f} concrete tokens per 100 words (floor {cfg.min_concrete_per_100})"))
    if 100 * a / W > cfg.max_abstract_per_100:
        R.problems.append(Problem("specificity", f"{100 * a / W:.1f} abstractions per 100 words (ceiling {cfg.max_abstract_per_100})"))
    dens: list[tuple[float, DirectedSentence]] = []
    for x in s.sentences:
        n = max(1, len(x.vo.split()))
        dens += [(K.concrete_count(x.vo) / n, x)] * n
    worst = None
    for i in range(0, max(1, len(dens) - 150), 10):
        v = sum(d for d, _ in dens[i:i + 150])
        if worst is None or v < worst[0]:
            worst = (v, dens[i][1])
    if worst and len(dens) >= 150 and worst[0] < cfg.min_window_concrete:
        R.problems.append(Problem("specificity", f"a 150-word stretch with only {worst[0]:.1f} concrete tokens "
                                                 f"(floor {cfg.min_window_concrete})", worst[1].id, worst[1].t_start))
    R.metrics["specificity"] = {"concrete_per_100": round(per, 1), "abstract_per_100": round(100 * a / W, 2),
                                "min_150w_window": round(worst[0], 1) if worst else None}


def check_numbers(s: DirectedScriptV4, arch, cfg: CheckConfig, R: Report) -> None:
    R.ran.append("numbers")
    stream: list[tuple[int, DirectedSentence]] = []  # (is figure start) per word
    for i, x in enumerate(s.sentences):
        figs = K.spoken_figures(x.vo)
        starts = {f["start"] for f in figs}
        for k in range(len(x.vo.split())):
            stream.append((1 if k in starts else 0, x))
        if len(figs) > 1 and not (len(figs) == 2 and K.COMPARISON.search(x.vo)):
            R.problems.append(Problem("numbers", f"{len(figs)} figures in one sentence ({', '.join(f['text'] for f in figs)})",
                                      x.id, x.t_start))
        for f in figs:
            if f["big"]:
                nxt = " ".join(y.vo for y in s.sentences[i:i + 3])
                rest = x.vo.split(f["text"].split()[-1], 1)[-1] + " " + " ".join(y.vo for y in s.sentences[i + 1:i + 3])
                if not K.CONVERSION.search(rest) and not K.CONVERSION.search(nxt.split(x.vo, 1)[-1]):
                    R.problems.append(Problem("numbers", f"headline figure '{f['text']}' has no body (convert it within "
                                                         "two sentences: per day, per person, against something known)",
                                              x.id, x.t_start, hard=False))
                break
    worst = 0
    for i in range(0, max(1, len(stream) - 52)):
        n = sum(v for v, _ in stream[i:i + 52])
        if n > worst:
            worst = n
        if n > cfg.max_figures_per_52:
            x = stream[i][1]
            R.problems.append(Problem("numbers", f"{n} spoken figures within 20 s (max {cfg.max_figures_per_52}): number fog",
                                      x.id, x.t_start))
            break
    R.metrics["numbers"] = {"figures": sum(v for v, _ in stream), "max_per_20s": worst}


def _names(arch: Architecture | None) -> tuple[list[str], dict[str, list[str]]]:
    if not arch:
        return [], {}
    allc = {}
    for c in arch.characters:
        terms = {c.name, *c.aliases}
        parts = c.name.split()
        if len(parts) > 1:
            terms.add(parts[-1])
        allc[c.name] = sorted({t for t in terms if t and len(t) > 2}, key=len, reverse=True)
    p = arch.protagonist()
    return (allc.get(p.name, []) if p else []), allc


def check_protagonist(s: DirectedScriptV4, arch: Architecture | None, cfg: CheckConfig, R: Report) -> None:
    R.ran.append("protagonist")
    pterms, allc = _names(arch)
    if not pterms:
        if not cfg.labelled:
            R.metrics["protagonist"] = "n/a: unlabelled script with no architecture"
            return
        R.problems.append(Problem("protagonist", "no protagonist in the architecture"))
        return
    prot = arch.protagonist()
    pron = {"he", "him", "his", "himself"} if not re.search(r"\b(she|her)\b", " ".join(prot.interiority + [prot.want]), re.I) \
        else {"she", "her", "hers", "herself"}
    last_named = None
    hits = []
    for x in s.sentences:
        named = [n for n, terms in allc.items() if any(_has(x.vo, t) for t in terms)]
        if any(_has(x.vo, t) for t in pterms):
            hits.append(x.t_start)
            last_named = prot.name
        elif set(K.norm_words(x.vo)) & pron and last_named == prot.name and not (set(named) - {prot.name}):
            hits.append(x.t_start)
        if named:
            last_named = named[-1] if prot.name not in named else prot.name
    total = s.runtime_s()
    away = [q for q in arch.sequences if q.protagonist_away]
    seq_span = {}
    for x in s.sentences:
        a, b = seq_span.get(x.sequence, (x.t_start, x.t_end))
        seq_span[x.sequence] = (min(a, x.t_start), max(b, x.t_end))
    if len(away) > 1:
        R.problems.append(Problem("protagonist", f"{len(away)} sequences declared 'away' (at most one)"))
    pts = [0.0] + hits + [total]
    worst = 0.0
    for a, b in zip(pts, pts[1:]):
        gap = b - a
        worst = max(worst, gap)
        if gap <= cfg.presence_s:
            continue
        excused = False
        for q in away[:1]:
            sa, sb = seq_span.get(q.id, (0, 0))
            if sb - sa <= 120 and a <= sb and b >= sa and gap <= (sb - sa) + cfg.presence_s:
                excused = True
        if not excused:
            R.problems.append(Problem("protagonist", f"{prot.name} is absent from {K.T.mmss(a)} to {K.T.mmss(b)} "
                                                     f"({gap:.0f} s; max {cfg.presence_s:.0f})"))
    for q in arch.sequences:
        sents = [x for x in s.sentences if x.sequence == q.id]
        if sents and not any(any(_has(x.vo, t) for terms in allc.values() for t in terms) for x in sents):
            R.problems.append(Problem("protagonist", f"sequence {q.id} has no named person in it", sents[0].id, sents[0].t_start))
    R.metrics["protagonist"] = {"mentions": len(hits), "longest_absence_s": round(worst)}


def check_scenes(s: DirectedScriptV4, arch: Architecture | None, cfg: CheckConfig, R: Report) -> None:
    if not cfg.labelled:
        R.metrics["scenes"] = "n/a: unlabelled script (scene labels come from the author)"
        return
    R.ran.append("scenes")
    total = s.runtime_s() or 1.0
    _, allc = _names(arch)
    people = [t for terms in allc.values() for t in terms]
    sp_terms = []
    for sp in (arch.set_pieces if arch else []):
        sp_terms += [w for w in re.findall(r"[A-Za-z']{4,}", f"{sp.where} {sp.object}") if w.lower() not in K.STOP]
    scene_t = 0.0
    run_start = None
    worst = 0.0
    for p in s.paragraphs():
        if any(x.scene for x in p):
            txt = " ".join(x.vo for x in p)
            if not any(_has(txt, t) for t in people + sp_terms):
                R.problems.append(Problem("scenes", "paragraph labelled as a scene has no person, place or object from "
                                                    "the set pieces in it", p[0].id, p[0].t_start))
        for x in p:
            dur = x.t_end - x.t_start
            if x.scene:
                scene_t += dur
            expo = not x.scene and not any(_has(x.vo, t) for t in people)
            if expo:
                run_start = x.t_start if run_start is None else run_start
                if x.t_end - run_start > cfg.max_exposition_s:
                    R.problems.append(Problem("scenes", f"{x.t_end - run_start:.0f} s of exposition with nobody in it "
                                                        f"(max {cfg.max_exposition_s:.0f})", x.id, x.t_start))
                    run_start = x.t_end
                worst = max(worst, x.t_end - (run_start or x.t_end))
            else:
                run_start = None
    share = scene_t / total
    if share < cfg.scene_share:
        # name the exposition to convert: the longest paragraphs with no scene sentence in them
        expo = sorted((p for p in s.paragraphs() if not any(x.scene for x in p)),
                      key=lambda p: -(p[-1].t_end - p[0].t_start))[:2]
        conv = "; ".join(f"{p[0].beat} at {K.T.mmss(p[0].t_start)} ({p[-1].t_end - p[0].t_start:.0f} s, "
                         f"\"{p[0].vo[:60]}...\")" for p in expo)
        R.problems.append(Problem("scenes", f"{share:.0%} of runtime in scene (floor {cfg.scene_share:.0%}); convert "
                                            f"the exposition into scene first: {conv or 'n/a'}",
                                  expo[0][0].id if expo else "", expo[0][0].t_start if expo else None))
    # each sequence opens in scene, when the design gave it one
    staged = {q.id for q in (arch.sequences if arch else []) if q.scenes}
    seen = set()
    for p in s.paragraphs():
        q = p[0].sequence
        if q in seen:
            continue
        seen.add(q)
        if q in staged and not any(x.scene for x in p):
            R.problems.append(Problem("scenes", f"sequence {q} does not open in scene (the design stages it in "
                                                f"one); open on the time, place and person", p[0].id, p[0].t_start))
    R.metrics["scenes"] = {"scene_share": round(share, 3)}


def check_honesty(s: DirectedScriptV4, arch, cfg: CheckConfig, R: Report) -> None:
    R.ran.append("honesty")
    total = s.runtime_s() or 1.0
    hedges = [x for x in s.sentences if K.HEDGE.search(x.vo)]
    if len(hedges) > cfg.max_hedges:
        R.problems.append(Problem("honesty", f"{len(hedges)} hedges (budget {cfg.max_hedges}); trust lives on screen, "
                                             "not in apologies", hedges[cfg.max_hedges].id, hedges[cfg.max_hedges].t_start))
    if not hedges:
        R.problems.append(Problem("honesty", "no honesty clause: one, where the evidence is weakest, buys trust", hard=False))
    for p in s.paragraphs():
        h = sum(bool(K.HEDGE.search(x.vo)) for x in p)
        if h and (h / len(p) >= 0.5):
            R.problems.append(Problem("honesty", "a whole paragraph of hedging (make it one clause inside a sentence "
                                                 "that moves forward)", p[0].id, p[0].t_start))
    seqs = {}
    for x in s.sentences:
        seqs[x.sequence] = x
    for last in seqs.values():
        if last.t_start > 0.8 * total and K.HEDGE.search(last.vo):
            R.problems.append(Problem("honesty", "a sequence in the last 20% ends on a hedge (deflation)", last.id, last.t_start))
    R.metrics["honesty"] = {"hedges": len(hedges)}


def check_narration(s: DirectedScriptV4, arch, cfg: CheckConfig, R: Report) -> None:
    R.ran.append("narration")
    for x in s.sentences:
        for rx, why in ((K.VERIFY, "narrates the fact-checking (verification lives on screen as source tags)"),
                        (K.CREDENTIAL, "gives the narrator credentials or a researcher's experience (the narrator is a "
                                       "storyteller reading documents)"),
                        (K.ADVICE, "gives advice (the narrator never advises)")):
            m = rx.search(x.vo)
            if m:
                R.problems.append(Problem("narration", f"'{m.group(0)}' {why}", x.id, x.t_start))


def load_corpus(path: Path = CORPUS) -> dict:
    return yaml.safe_load(Path(path).read_text())


def same_story(ep: dict, story_id: str) -> bool:
    """A past version of the SAME story (its retelling may share names and phrases; not a template)."""
    sid = (story_id or "").lower()
    return bool(sid) and (ep.get("story", "").lower() in sid or ep.get("id", "").lower() in sid or sid == ep.get("story", ""))


def check_template(s: DirectedScriptV4, arch: Architecture | None, cfg: CheckConfig, R: Report) -> None:
    R.ran.append("template")
    corp = load_corpus(cfg.corpus)
    text = " ".join(x.vo for x in s.sentences)
    for mv in corp.get("signature_moves", []):
        rx = re.compile(mv["regex"])
        for x in s.sentences:
            m = rx.search(x.vo)
            if m:
                R.problems.append(Problem("template", f"signature move '{mv['id']}' ('{m.group(0)}'; seen in {mv['seen']})",
                                          x.id, x.t_start))
    names = set()
    if arch:
        for c in arch.characters:
            names |= {w.lower() for w in re.findall(r"[A-Za-z]+", " ".join([c.name, *c.aliases]))}
    mine = {g for g in K.ngrams(text) if not (set(g) & names)}
    shared_total = {}
    ends = " ".join(x.vo for x in s.sentences[-3:])
    for ep in corp.get("episodes", []):
        p = REPO / ep["path"]
        if p.exists() and not same_story(ep, cfg.story_id):
            other = {g for g in K.ngrams(p.read_text()) if not (set(g) & names)}
            shared = sorted(mine & other)
            shared_total[ep["id"]] = len(shared)
            for g in shared[:5]:
                R.problems.append(Problem("template", f"shares the 5-gram '{' '.join(g)}' with {ep['id']}"))
        if arch and K.jaccard(K.content_words(arch.thesis), K.content_words(ep.get("thesis", ""))) >= 0.45:
            R.problems.append(Problem("template", f"the thesis restates {ep['id']}'s ('{ep['thesis'][:80]}')"))
        if K.jaccard(K.content_words(ends), K.content_words(ep.get("ending", ""))) >= 0.35:
            R.problems.append(Problem("template", f"the ending echoes {ep['id']}'s ending ('{ep['ending'][:80]}')"))
    fp = cfg.fingerprint
    prev = next((ep for ep in reversed(corp.get("episodes", [])) if not same_story(ep, cfg.story_id)), None)
    if fp and prev and prev.get("fingerprint"):
        same = [k for k in ("open", "midpoint", "ending", "stake")
                if K.jaccard(K.content_words(str(fp.get(k, ""))), K.content_words(str(prev["fingerprint"].get(k, "")))) >= 0.5]
        if len(same) > 2:
            R.problems.append(Problem("template", f"structure fingerprint matches the previous episode ({prev['id']}) on "
                                                  f"{', '.join(same)} (must differ in at least 2 of 4)"))
    R.metrics["template"] = {"shared_5grams": shared_total, "fingerprint": fp}


def check_visual(s: DirectedScriptV4, arch: Architecture | None, cfg: CheckConfig, R: Report) -> None:
    if not cfg.directed:
        return
    R.ran.append("visual")
    states = {st.id for st in (arch.visual.spine_states if arch else s.spine_states)}
    since_change = 0.0
    prev = None
    for x in s.sentences:
        v = x.visual
        if v is None:
            R.problems.append(Problem("visual", "no visual engine", x.id, x.t_start))
            continue
        dur = x.t_end - x.t_start
        if dur > 8.0 and not v.builds and v.engine not in ("MONTAGE",):
            R.problems.append(Problem("visual", f"{dur:.0f} s on one picture with nothing changing inside it", x.id, x.t_start))
        if K.spoken_figures(x.vo) and not v.on_screen:
            R.problems.append(Problem("visual", "a spoken figure with nothing on screen", x.id, x.t_start))
        if re.search(r"[\"\u201c][^\"\u201d]{8,}[\"\u201d]", x.vo) and not v.doc_quote:
            R.problems.append(Problem("visual", "quoted words with no document quote on screen", x.id, x.t_start))
        if v.doc_quote and not v.doc_quote.source.strip():
            R.problems.append(Problem("visual", "a document quote with no source", x.id, x.t_start))
        if v.spine:
            if v.spine.on_word and not _has(x.vo, v.spine.on_word.split()[0]):
                R.problems.append(Problem("visual", f"spine change fires on '{v.spine.on_word}', which isn't said", x.id, x.t_start))
            if states and v.spine.to not in states:
                R.problems.append(Problem("visual", f"spine state {v.spine.to} is not in the visual plan", x.id, x.t_start, hard=False))
        key = (v.engine, v.what[:40])
        since_change = since_change + dur if key == prev and not v.builds else dur
        prev = key
        if since_change > 12.0:
            R.problems.append(Problem("visual", f"{since_change:.0f} s without a visual change", x.id, x.t_start))
            since_change = 0.0
    engines = {}
    for x in s.sentences:
        if x.visual:
            engines[x.visual.engine] = engines.get(x.visual.engine, 0) + 1
    R.metrics["visual"] = {"engines": engines}


def check_lint(s: DirectedScriptV4, arch, cfg: CheckConfig, R: Report) -> None:
    R.ran.append("lint")
    from studio import craft as house
    text = "\n\n".join(" ".join(x.vo for x in p) for p in s.paragraphs())
    r = house.lint(text)
    for b in r["banned_phrases"]:
        R.problems.append(Problem("lint", f"banned phrase: {b}"))
    for k, v in r["patterns"].items():
        R.problems.append(Problem("lint", f"{k}: {v['count']} (max {v['max']}): {v['why']}"))
    hard = {f"banned phrase: {b}" for b in r["banned_phrases"]} | {f"{k}:" for k in r["patterns"]}
    for p in r["problems"]:
        if not any(p.startswith(h.rstrip(":")) for h in hard):
            R.problems.append(Problem("lint", p, hard=False))
    R.metrics["lint"] = r["rhythm"]


def check_form(s: DirectedScriptV4, arch, cfg: CheckConfig, R: Report) -> None:
    R.ran.append("form")
    from ..script_engine import pairs as P
    w = s.words()
    lo, hi = cfg.words
    if not lo <= w <= hi:
        R.problems.append(Problem("form", f"{w} words ({w / s.wpm:.1f} min) outside the format band {lo}-{hi}"))
    for x in s.sentences:
        if re.search(r"[\d$%£€]", x.vo):
            R.problems.append(Problem("form", f"digits or symbols in the voice-over: '{x.vo[:60]}'", x.id, x.t_start))
        if cfg.directed and x.display and not P.aligned(x.vo, x.display, 0.45):
            R.problems.append(Problem("form", "display twin does not match the voice-over", x.id, x.t_start, hard=False))
    R.metrics["form"] = {"words": w, "minutes": round(w / s.wpm, 2), "sentences": len(s.sentences)}


def check_facts(s: DirectedScriptV4, arch, cfg: CheckConfig, R: Report, facts: FactSheet | None) -> None:
    if facts is None:
        return
    R.ran.append("facts")
    banned = facts.banned_ids()
    forb = facts.forbidden()
    uncited = 0
    for x in s.sentences:
        unk = facts.unknown(x.facts)
        if unk:
            R.problems.append(Problem("facts", f"cites unknown fact ids {unk}", x.id, x.t_start))
        bad = sorted(set(x.facts) & banned)
        if bad:
            R.problems.append(Problem("facts", f"relies on banned facts {bad} (UNVERIFIED / do-not-say)", x.id, x.t_start))
        for rid, rx in forb:
            m = rx.search(x.vo) or (rx.search(x.display) if x.display else None)
            if m:
                R.problems.append(Problem("facts", f"breaks fact rule {rid}: '{m.group(0)}'", x.id, x.t_start))
        if cfg.labelled and (K.spoken_figures(x.vo) or re.search(r"[\"\u201c]", x.vo)) and not x.facts:
            uncited += 1
            R.problems.append(Problem("facts", "a figure or quote with no fact id", x.id, x.t_start))
    R.metrics["facts"] = {"uncited_figures_or_quotes": uncited}


def check_shape(s: DirectedScriptV4, arch: Architecture | None, cfg: CheckConfig, R: Report, facts: FactSheet | None) -> None:
    """The story-shape rules (studio.story.shape). Only those whose agreement with the judges was measured high
    enough (shape.VETO) are hard; the rest are advice, routed to the author as SHOULD notes."""
    from . import shape as SH
    R.ran.append("repetition")
    R.ran.append("shape")
    text = "\n\n".join(" ".join(x.vo for x in p) for p in s.paragraphs())
    found = SH.check(text, **SH.inputs(arch, facts))
    found.sort(key=lambda f: SH.RANK.get(f.rule, 99))  # most predictive of the judges first: the notes are capped
    for f in found:
        veto = f.rule in SH.VETO
        R.problems.append(Problem("repetition" if veto else "shape", f.line(), hard=veto))
    R.metrics["shape"] = {"cold_open": SH.cold_open(text)[0], **{r: sum(f.rule == r for f in found) for r in SH.ALL}}


ALL = (check_loops, check_causality, check_plants, check_embargo, check_promise, check_specificity, check_numbers,
       check_protagonist, check_scenes, check_honesty, check_narration, check_template, check_visual, check_lint,
       check_form)


def run_all(s: DirectedScriptV4, arch: Architecture | None, facts: FactSheet | None, cfg: CheckConfig | None = None) -> Report:
    cfg = cfg or CheckConfig()
    retime(s)
    R = Report()
    for fn in ALL:
        fn(s, arch, cfg, R)
    check_facts(s, arch, cfg, R, facts)
    check_shape(s, arch, cfg, R, facts)
    return R
