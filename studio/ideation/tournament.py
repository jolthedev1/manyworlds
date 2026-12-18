"""Pairwise tournament over packaged angles, with explicit criteria.

Judges compare two packages and say, per criterion and overall, which is better:

    HeuristicJudge   the offline ranker (signals.py): free, deterministic, no network
    LLMJudge         a model judge reading the research, the saturation data and both packages; every pair is read
                     in BOTH orders and an order-inconsistent verdict is a tie. Answers are recorded in a cassette,
                     so a recorded judge replays for free (the eval suite does exactly that)

A tournament (round robin up to `rr_max` candidates, Swiss rounds above it) feeds the wins into a Bradley-Terry
fit. Gates are absolute: a package that fails payoff or demonetization in code loses to one that does not, whatever
a model says, because a lie or a demonetized video is not a trade-off.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import threading
from pathlib import Path
from typing import Protocol

from ..llm import LLMBudgetExceeded, ProviderUnavailable
from .schemas import CRITERIA, DEFINITIONS, LLMVerdict, PackagedAngle, Verdict
from .signals import Context, Signals, score, total


class Judge(Protocol):
    name: str

    def compare(self, a: PackagedAngle, b: PackagedAngle, ctx: Context) -> Verdict: ...


# ------------------------------------------------------------------------------------------------ offline

class HeuristicJudge:
    name = "offline"

    def __init__(self, eps: float = 0.02):
        self.eps = eps
        self._cache: dict[int, Signals] = {}

    def signals(self, c: PackagedAngle, ctx: Context) -> Signals:
        k = hash((c.model_dump_json(), id(ctx)))
        if k not in self._cache:
            self._cache[k] = score(c, ctx)
        return self._cache[k]

    def compare(self, a: PackagedAngle, b: PackagedAngle, ctx: Context) -> Verdict:
        sa, sb = self.signals(a, ctx), self.signals(b, ctx)
        crit = {}
        for c in CRITERIA:
            d = sa.scores[c] - sb.scores[c]
            crit[c] = "A" if d > self.eps else "B" if d < -self.eps else "tie"
        ga, gb = len(sa.gates), len(sb.gates)
        if ga != gb:
            w = "A" if ga < gb else "B"
            why = (sb if w == "A" else sa).gates[0]
            return Verdict(criteria=crit, winner=w, reason=f"the other package fails a gate: {why}")
        d = total(sa) - total(sb)
        w = "A" if d > 1e-9 else "B" if d < -1e-9 else "tie"
        return Verdict(criteria=crit, winner=w, reason=f"offline score {total(sa):.3f} vs {total(sb):.3f}")


# ------------------------------------------------------------------------------------------------ model judge

JUDGE_SYSTEM = """You are the packaging editor of Line Item, a faceless finance-documentary YouTube channel (stories
carried by a person under pressure and a primary document; dry, precise, never clickbait the video can't pay).
You compare two packages for the same video. A package is a one-sentence promise, a title, a thumbnail (one
picture plus at most four words) and the reason a stranger would click.

Judge each criterion, A, B or tie:
""" + "\n".join(f"- {k}: {v}" for k, v in DEFINITIONS.items()) + """

Then the overall winner: the package you would publish. Hard rules: a package whose title or thumbnail promises
something the research does not support loses (payoff); a package with demonetization risk loses. Otherwise weigh
curiosity, concreteness, stakes and novelty. Do not prefer the longer package or the first one shown."""


def judge_prompt(a: PackagedAngle, b: PackagedAngle, ctx: Context) -> str:
    facts = "\n".join(f"- {f}" for f in ctx.facts) or "(no research yet: judge payoff on plausibility only)"
    told = ctx.told(a) + [t for t in ctx.told(b) if t not in ctx.told(a)]
    sat = "\n".join(f"- {t}" for t in told) or "(none known)"

    def show(tag, c):
        return (f"{tag}\n  promise: {c.promise}\n  title: {c.title}\n  thumbnail picture: {c.thumbnail.image}\n"
                f"  thumbnail text: {c.thumbnail.text or '(none)'}\n  why a stranger clicks: {c.click_reason}")
    return (f"TOPIC: {ctx.topic}\n\nRESEARCH WE HAVE (the only facts the video can show)\n{facts}\n\n"
            f"WHAT YOUTUBE ALREADY TELLS ABOUT THIS TOPIC (framings already made many times)\n{sat}\n\n"
            f"{show('PACKAGE A', a)}\n\n{show('PACKAGE B', b)}\n\nCompare A and B.")


class Cassette:
    """Model answers keyed by (model, system, prompt). Replay mode never calls the model."""

    def __init__(self, path: Path | None, *, replay_only: bool = False):
        self.path = Path(path) if path else None
        self.replay_only = replay_only
        self.data: dict[str, dict] = {}
        self.lock = threading.Lock()
        if self.path and self.path.exists():
            self.data = json.loads(self.path.read_text())

    @staticmethod
    def key(model: str, system: str, prompt: str) -> str:
        return hashlib.sha256(json.dumps([model, system, prompt]).encode()).hexdigest()[:24]

    def get(self, k: str) -> dict | None:
        return self.data.get(k)

    def put(self, k: str, v: dict) -> None:
        with self.lock:
            self.data[k] = v
            if self.path:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.path.write_text(json.dumps(self.data, indent=0, sort_keys=True))


class ReplayMiss(RuntimeError):
    pass


class LLMJudge:
    """`llm.structured(system=, prompt=, schema=, agent=, model=, effort=)` (studio.llm's contract). With a
    replay-only cassette a missing answer raises ReplayMiss; nothing is paid."""

    def __init__(self, llm, model: str, *, cassette: Cassette | None = None, name: str | None = None,
                 effort: str = "low", gates: bool = True):
        self.llm, self.model, self.effort = llm, model, effort
        self.cassette = cassette or Cassette(None)
        self.name = name or f"llm:{model}"
        self.gates = gates
        self.calls = self.replayed = self.failed = 0
        self._h = HeuristicJudge()

    def one(self, a: PackagedAngle, b: PackagedAngle, ctx: Context) -> LLMVerdict:
        prompt = judge_prompt(a, b, ctx)
        k = Cassette.key(self.model, JUDGE_SYSTEM, prompt)
        hit = self.cassette.get(k)
        if hit is not None:
            self.replayed += 1
            return LLMVerdict.model_validate(hit)
        if self.cassette.replay_only or self.llm is None:
            raise ReplayMiss(f"{self.name}: no recorded verdict for this pair")
        v = None
        for _ in range(2):   # a malformed or runaway answer is asked once more, then recorded as a tie
            self.calls += 1
            try:
                v = self.llm.structured(system=JUDGE_SYSTEM, prompt=prompt, schema=LLMVerdict, agent="ideation.judge",
                                        model=self.model, effort=self.effort)
                break
            except (LLMBudgetExceeded, ProviderUnavailable):
                raise
            except RuntimeError as e:   # hit max_tokens, failed validation twice, refused
                err = e
        if v is None:
            self.failed += 1
            v = LLMVerdict(**{c: "tie" for c in CRITERIA}, winner="tie", reason=f"judge failed: {str(err)[:120]}")
        self.cassette.put(k, v.model_dump())
        return v

    def compare(self, a: PackagedAngle, b: PackagedAngle, ctx: Context) -> Verdict:
        v1 = self.one(a, b, ctx).verdict()
        v2 = self.one(b, a, ctx).verdict()
        flip = {"A": "B", "B": "A", "tie": "tie"}
        crit = {c: (v1.criteria.get(c, "tie") if v1.criteria.get(c) == flip[v2.criteria.get(c, "tie")] else "tie")
                for c in CRITERIA}
        w = v1.winner if v1.winner == flip[v2.winner] else "tie"
        reason = v1.reason if w != "tie" else f"order-inconsistent: {v1.reason} / {v2.reason}"
        if self.gates:  # code gates are absolute (see module doc)
            ga = len(self._h.signals(a, ctx).gates)
            gb = len(self._h.signals(b, ctx).gates)
            if ga != gb:
                w2 = "A" if ga < gb else "B"
                if w2 != w:
                    reason = f"code gate overrides the judge ({w}): " + (self._h.signals(b if w2 == 'A' else a, ctx).gates[0])
                w = w2
        return Verdict(criteria=crit, winner=w, reason=reason)


# ------------------------------------------------------------------------------------------------ tournament

def bradley_terry(n: int, games: list[tuple[int, int, float]], iters: int = 200, prior: float = 0.5) -> list[float]:
    """games: (i, j, score of i in [0,1]). MM algorithm with a small prior (a virtual tie against the average),
    log strengths centred on 0."""
    w = [[0.0] * n for _ in range(n)]
    for i, j, s in games:
        w[i][j] += s
        w[j][i] += 1 - s
    p = [1.0] * n
    for _ in range(iters):
        new = []
        for i in range(n):
            wins = sum(w[i]) + prior
            den = sum((w[i][j] + w[j][i]) / (p[i] + p[j]) for j in range(n) if j != i and (w[i][j] + w[j][i]))
            den += 2 * prior / (p[i] + 1.0)
            new.append(wins / den if den else p[i])
        g = math.exp(sum(math.log(x) for x in new) / n)
        p = [x / g for x in new]
    return [round(math.log(x), 4) for x in p]


def pairings(n: int, rr_max: int, rounds: int, strengths: list[float] | None = None, seed: int = 7,
             played: set | None = None) -> list[tuple[int, int]]:
    """All pairs when n <= rr_max; otherwise one Swiss round: sort by strength, pair neighbours not yet played."""
    if n <= rr_max:
        return [(i, j) for i in range(n) for j in range(i + 1, n)]
    played = played or set()
    order = sorted(range(n), key=lambda i: -(strengths[i] if strengths else 0) + random.Random(seed + i).random() * 1e-6)
    out, used = [], set()
    for k, i in enumerate(order):
        if i in used:
            continue
        for j in order[k + 1:]:
            if j not in used and (min(i, j), max(i, j)) not in played:
                out.append((i, j))
                used |= {i, j}
                break
    return out


def run_tournament(cands: list[PackagedAngle], judge: Judge, ctx: Context, *, rr_max: int = 8, swiss_rounds: int = 0,
                   max_pairs: int | None = None, workers: int = 1) -> tuple[list[float], list[dict]]:
    """Returns (strengths, games). Swiss rounds default to ceil(log2 n) + 2 when n > rr_max. `workers` > 1 judges
    the pairs of a round concurrently (a model judge is slow; keep it small: paid calls must not burst)."""
    n = len(cands)
    if n < 2:
        return [0.0] * n, []
    games, log, played = [], [], set()
    rounds = 1 if n <= rr_max else (swiss_rounds or math.ceil(math.log2(n)) + 2)
    strengths = [0.0] * n
    for r in range(rounds):
        prs = [p for p in pairings(n, rr_max, rounds, strengths, seed=r, played=played)]
        if max_pairs is not None:
            prs = prs[: max(0, max_pairs - len(log))]
        if workers > 1 and len(prs) > 1:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(workers) as ex:
                verdicts = list(ex.map(lambda p: judge.compare(cands[p[0]], cands[p[1]], ctx), prs))
        else:
            verdicts = [judge.compare(cands[i], cands[j], ctx) for i, j in prs]
        for (i, j), v in zip(prs, verdicts, strict=True):
            s = 1.0 if v.winner == "A" else 0.0 if v.winner == "B" else 0.5
            games.append((i, j, s))
            played.add((min(i, j), max(i, j)))
            log.append({"a": cands[i].id, "b": cands[j].id, "winner": v.winner, "criteria": v.criteria,
                        "reason": v.reason, "judge": judge.name})
        strengths = bradley_terry(n, games)
    return strengths, log
