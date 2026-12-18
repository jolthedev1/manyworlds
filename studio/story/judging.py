"""Trustworthy judging: pairwise only, both orders, family exclusion per pair, qualified and weighted judges.

    Panel(client, judges, weights).compare(a, b, criterion)   both orders; returns votes
    bradley_terry(n, games, weights)                          strengths with ties, judge-weighted (MM algorithm)
    swiss(...) / round_robin(...)                             tournaments with an early stop on a clear winner
    gold_set() / qualify(...)                                 the gold set and judge qualification
    final_gate(...)                                           beat the CURRENT CHAMPION (not a generic baseline)

No judge ever returns an absolute score or a retention percentage (SCRIPT_AUDIT.md 2.6: four judges' "% still
watching at 30 s" for one text ranged 42-97). Judges pick, then give a short reason (LitBench: reasoning before
the pick hurt creative-writing verification), at low effort.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import random
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from ..script_engine.errors import BudgetExceeded
from .models import family
from .schemas import PairPick, ScriptPick

log = logging.getLogger("studio.story.judging")

JUDGE_SYSTEM = ("You are a senior YouTube documentary editor who has studied thousands of retention curves (Modern MBA, "
                "Wendover, WSJ The Economics Of, Johnny Harris, Patrick Boyle), and a demanding viewer who leaves the "
                "moment a video stops earning attention. You compare two pieces of narration for the same faceless "
                "documentary. You HEAR them once, read aloud at about 155 words a minute, with no rewind. Decide first, "
                "then give a short reason. Judge value per minute: never reward length, never reward brevity. Ties are "
                "allowed only when you truly cannot choose.")


@dataclass
class Candidate:
    id: str
    text: str
    family: str  # the writer's model family ("" for human or unknown)
    meta: dict = field(default_factory=dict)


@dataclass
class Vote:
    a: str
    b: str
    judge: str
    order: str  # "ab" (a shown first) or "ba"
    winner: str  # candidate id, or "tie"
    why: str = ""


class Panel:
    def __init__(self, client, judges: list[str], weights: dict[str, float] | None = None, *, stage: str = "judge",
                 effort: str = "low", max_tokens: int = 2500, workers: int = 6, per_pair: int = 2, seed: int = 7):
        self.client, self.judges = client, list(judges)
        self.weights = weights or {j: 1.0 for j in judges}
        self.stage, self.effort, self.max_tokens, self.workers = stage, effort, max_tokens, workers
        self.per_pair = per_pair
        self.rng = random.Random(seed)
        self.votes: list[Vote] = []
        self.n = 0

    def eligible(self, a: Candidate, b: Candidate) -> list[str]:
        return [j for j in self.judges if family(j) not in {a.family, b.family}]

    def _one(self, tag: str, judge: str, first: Candidate, second: Candidate, criterion: str, context: str) -> Vote:
        prompt = (f"{context}\n\n" if context else "") + f"CRITERION\n{criterion}\n\n=== A ===\n{first.text}\n\n=== B ===\n" \
                 f"{second.text}\n\nWhich is better on the criterion? Answer A, B or tie, then why in at most 25 words."
        r = self.client.call(agent=f"{self.stage}.{tag}", model=judge, schema=PairPick, system=JUDGE_SYSTEM,
                             prompt=prompt, effort=self.effort, max_tokens=self.max_tokens, reserve=0.004)
        win = first.id if r.winner == "A" else second.id if r.winner == "B" else "tie"
        return Vote(first.id, second.id, judge, "", win, r.why)

    def compare_many(self, pairs: list[tuple[Candidate, Candidate]], criterion: str, context: str = "",
                     tag: str = "p") -> list[Vote]:
        """Each pair in both orders by `per_pair` eligible judges (rotating). Returns the new votes."""
        jobs = []
        for k, (a, b) in enumerate(pairs):
            el = self.eligible(a, b)
            if not el:
                log.warning("no eligible judge for %s vs %s", a.id, b.id)
                continue
            start = self.rng.randrange(len(el))
            chosen = [el[(start + i) % len(el)] for i in range(min(self.per_pair, len(el)))]
            for j in chosen:
                self.n += 1
                jn = f"{tag}{self.n:03d}"
                jobs.append((f"{jn}.{_short(j)}.ab", j, a, b))
                jobs.append((f"{jn}.{_short(j)}.ba", j, b, a))
        out: list[Vote] = []

        def run(job):
            t, j, f, s = job
            try:
                v = self._one(t, j, f, s, criterion, context)
                v.order = "ab" if t.endswith(".ab") else "ba"
                return v
            except BudgetExceeded:
                raise
            except Exception as e:  # noqa: BLE001 - one judge's failure is not the tournament's
                log.warning("judge %s failed: %s", t, str(e)[:200])
                return None
        try:
            with ThreadPoolExecutor(self.workers) as ex:
                for v in ex.map(run, jobs):
                    if v is not None:
                        out.append(v)
        except BudgetExceeded:
            self.votes += out  # the reads already paid for still count (a tournament cut short ranks on them)
            raise
        self.votes += out
        return out

    def games(self, votes: list[Vote] | None = None) -> list[tuple[str, str, float, float]]:
        """(i, j, score_i, weight): score 1 = i won, 0.5 = tie."""
        out = []
        for v in votes if votes is not None else self.votes:
            w = self.weights.get(v.judge, 1.0)
            x, y = (v.a, v.b) if v.order == "ab" else (v.b, v.a)  # back to canonical (a, b)
            if v.winner == "tie":
                out.append((x, y, 0.5, w))
            else:
                out.append((x, y, 1.0 if v.winner == x else 0.0, w))
        return out


def _short(model: str) -> str:
    return model.split("/")[-1].split("-")[0][:10]


def bradley_terry(ids: list[str], games: list[tuple[str, str, float, float]], iters: int = 200) -> dict[str, float]:
    """Weighted Bradley-Terry by minorise-maximise; a tie counts half a win each way. Returns log-strengths
    centred on 0. A small prior (one virtual tie against the average) keeps unbeaten candidates finite."""
    p = {i: 1.0 for i in ids}
    W = {i: 0.5 for i in ids}  # prior: half a win
    N: dict[tuple[str, str], float] = {}
    for i, j, s, w in games:
        if i not in p or j not in p:
            continue
        W[i] += w * s
        W[j] += w * (1 - s)
        N[(i, j)] = N.get((i, j), 0) + w
        N[(j, i)] = N.get((j, i), 0) + w
    for _ in range(iters):
        new = {}
        for i in ids:
            den = 1.0 / (p[i] + 1.0)  # the prior's virtual opponent of strength 1
            den += sum(n / (p[i] + p[j]) for (a, j), n in N.items() if a == i)
            new[i] = W[i] / den if den else p[i]
        g = math.exp(sum(math.log(max(v, 1e-9)) for v in new.values()) / len(new))
        p = {i: v / g for i, v in new.items()}
    return {i: round(math.log(max(v, 1e-9)), 4) for i, v in p.items()}


def strength_se(ids: list[str], games, bt: dict[str, float]) -> dict[str, float]:
    """Approximate standard errors from the Fisher information of each candidate's own games."""
    info = {i: 0.25 for i in ids}  # the prior's information
    for i, j, s, w in games:
        if i in bt and j in bt:
            pij = 1 / (1 + math.exp(bt[j] - bt[i]))
            info[i] += w * pij * (1 - pij)
            info[j] += w * pij * (1 - pij)
    return {i: round(1 / math.sqrt(v), 4) for i, v in info.items()}


@dataclass
class TournamentResult:
    ranking: list[str]
    strengths: dict[str, float]
    se: dict[str, float]
    votes: list[Vote]
    log: list[str]

    def top(self, n: int = 1) -> list[str]:
        return self.ranking[:n]

    def to_dict(self) -> dict:
        return {"ranking": self.ranking, "strengths": self.strengths, "se": self.se, "log": self.log,
                "votes": [v.__dict__ for v in self.votes]}


def _rank(panel: Panel, cands: list[Candidate], votes: list[Vote]) -> tuple[list[str], dict, dict]:
    ids = [c.id for c in cands]
    g = panel.games(votes)
    bt = bradley_terry(ids, g)
    se = strength_se(ids, g, bt)
    return sorted(ids, key=lambda i: -bt[i]), bt, se


def clear_winner(ranking, bt, se, z: float = 1.0) -> bool:
    return len(ranking) > 1 and bt[ranking[0]] - z * se[ranking[0]] > bt[ranking[1]] + z * se[ranking[1]]


def round_robin(panel: Panel, cands: list[Candidate], criterion: str, context: str = "", tag: str = "rr") -> TournamentResult:
    pairs = [(a, b) for i, a in enumerate(cands) for b in cands[i + 1:]]
    votes = panel.compare_many(pairs, criterion, context, tag=tag)
    r, bt, se = _rank(panel, cands, votes)
    return TournamentResult(r, bt, se, votes, [f"round robin: {len(pairs)} pairs, {len(votes)} votes"])


def swiss(panel: Panel, cands: list[Candidate], criterion: str, context: str = "", rounds: int = 4, tag: str = "sw",
          seed: int = 3) -> TournamentResult:
    """Swiss pairing by current strength; stop early when the top candidate is clearly ahead of #2."""
    rng = random.Random(seed)
    order = list(cands)
    rng.shuffle(order)
    votes: list[Vote] = []
    played: set[frozenset] = set()
    log_ = []
    bt = {c.id: 0.0 for c in cands}
    se = {c.id: 1.0 for c in cands}
    ranking = [c.id for c in order]
    by = {c.id: c for c in cands}
    for r in range(rounds):
        pool = [by[i] for i in ranking]
        pairs = []
        while len(pool) > 1:
            a = pool.pop(0)
            k = next((i for i, b in enumerate(pool) if frozenset((a.id, b.id)) not in played and panel.eligible(a, b)), None)
            if k is None:
                k = next((i for i, b in enumerate(pool) if panel.eligible(a, b)), None)
            if k is None:
                continue
            b = pool.pop(k)
            played.add(frozenset((a.id, b.id)))
            pairs.append((a, b))
        votes += panel.compare_many(pairs, criterion, context, tag=f"{tag}r{r + 1}")
        ranking, bt, se = _rank(panel, cands, votes)
        log_.append(f"round {r + 1}: {len(pairs)} pairs; top {ranking[:3]}")
        if r >= 1 and clear_winner(ranking, bt, se):
            log_.append("early stop: the top candidate's lower bound beats #2's upper bound")
            break
    return TournamentResult(ranking, bt, se, votes, log_)


# ---------------------------------------------------------------- the gold set

GOLD_DIR = Path(__file__).with_name("gold")
QUAL_FILE = GOLD_DIR / "judge_qualification.json"


@dataclass
class GoldPair:
    id: str
    mode: str  # the failure mode the bad side has (or "history", "owner", "retention")
    good: str
    bad: str
    criterion: str = ("Which would you rather keep listening to? Prefer the one that holds attention: a question you "
                      "want answered, specific detail, people, clean ear-friendly delivery, no cliche.")


def gold_set(extra_dirs: list[Path] | None = None) -> list[GoldPair]:
    """Degraded twins (code-generated from strong passages, one per failure mode), the ep01/ep02 versions from
    history, and any owner-labelled or retention-labelled pairs on disk (gold/owner_pairs.jsonl,
    gold/retention_pairs.jsonl: {"id","good","bad","mode"} per line; the hook for owner taste and real data)."""
    from . import degrade as D
    out = D.degraded_pairs()
    out += D.history_pairs()
    for d in [GOLD_DIR, *(extra_dirs or [])]:
        for name, mode in (("owner_pairs.jsonl", "owner"), ("retention_pairs.jsonl", "retention")):
            f = Path(d) / name
            if f.exists():
                for k, line in enumerate(x for x in f.read_text().splitlines() if x.strip()):
                    r = json.loads(line)
                    out.append(GoldPair(id=r.get("id", f"{mode}{k}"), mode=r.get("mode", mode), good=r["good"], bad=r["bad"]))
    return out


def gold_hash(gold: list[GoldPair]) -> str:
    h = hashlib.sha256()
    for g in gold:
        h.update((g.id + g.good + g.bad).encode())
    return h.hexdigest()[:12]


@dataclass
class JudgeRecord:
    model: str
    n: int = 0
    correct: int = 0
    pairs: int = 0
    consistent: int = 0
    by_mode: dict = field(default_factory=dict)

    @property
    def accuracy(self) -> float:
        return self.correct / self.n if self.n else 0.0

    @property
    def consistency(self) -> float:
        return self.consistent / self.pairs if self.pairs else 0.0

    @property
    def weight(self) -> float:
        """log-odds of gold accuracy (Laplace-smoothed)."""
        p = (self.correct + 1) / (self.n + 2)
        return round(max(0.05, math.log(p / (1 - p))), 4)

    def qualified(self, min_acc: float = 0.80, min_cons: float = 0.85) -> bool:
        return self.accuracy >= min_acc and self.consistency >= min_cons


def qualify(client, judges: list[str], gold: list[GoldPair] | None = None, *, cache: Path = QUAL_FILE,
            workers: int = 8, min_acc: float = 0.80, min_cons: float = 0.85, force: bool = False,
            stage: str = "judge") -> dict[str, JudgeRecord]:
    """Each judge reads every gold pair in both orders. Results are cached per (judge, gold-set hash) in
    gold/judge_qualification.json, so qualification is paid once per model change, not per script."""
    gold = gold if gold is not None else gold_set()
    gh = gold_hash(gold)
    store = json.loads(cache.read_text()) if cache.exists() else {}
    out: dict[str, JudgeRecord] = {}
    todo = []
    for j in judges:
        rec = store.get(j)
        if rec and rec.get("gold_hash") == gh and not force:
            out[j] = JudgeRecord(model=j, n=rec["n"], correct=rec["correct"], pairs=rec["pairs"],
                                 consistent=rec["consistent"], by_mode=rec.get("by_mode", {}))
        else:
            todo.append(j)
    rng = random.Random(11)

    def run(args):
        j, g = args
        good, bad = Candidate("good", g.good, ""), Candidate("bad", g.bad, "")
        panel = Panel(client, [j], stage=stage, workers=1)
        res = []
        for first, second, order in ((good, bad, "ab"), (bad, good, "ba")):
            try:
                v = panel._one(f"qual.{_short(j)}.{g.id}.{order}", j, first, second, g.criterion, "")
                res.append(v.winner)
            except BudgetExceeded:
                raise
            except Exception as e:  # noqa: BLE001
                log.warning("qualification %s %s failed: %s", j, g.id, str(e)[:160])
                res.append("error")
        return j, g, res
    jobs = [(j, g) for j in todo for g in gold]
    rng.shuffle(jobs)
    recs = {j: JudgeRecord(model=j) for j in todo}
    with ThreadPoolExecutor(workers) as ex:
        for j, g, res in ex.map(run, jobs):
            r = recs[j]
            ok = [x == "good" for x in res if x != "error"]
            r.n += len(ok)
            r.correct += sum(ok)
            m = r.by_mode.setdefault(g.mode, [0, 0])
            m[0] += sum(ok)
            m[1] += len(ok)
            if len([x for x in res if x != "error"]) == 2:
                r.pairs += 1
                r.consistent += int(res[0] == res[1] and res[0] != "tie")
    for j, r in recs.items():
        out[j] = r
        store[j] = {"gold_hash": gh, "n": r.n, "correct": r.correct, "pairs": r.pairs, "consistent": r.consistent,
                    "accuracy": round(r.accuracy, 3), "consistency": round(r.consistency, 3), "weight": r.weight,
                    "qualified": r.qualified(min_acc, min_cons), "by_mode": r.by_mode}
    if todo:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(store, indent=1))
    return out


def qualification_md(recs: dict[str, JudgeRecord], gold: list[GoldPair], min_acc=0.80, min_cons=0.85) -> str:
    modes = sorted({g.mode for g in gold})
    L = ["# Judge qualification", "", f"Gold set: {len(gold)} pairs ({', '.join(f'{m}: {sum(g.mode == m for g in gold)}' for m in modes)}), "
         f"hash {gold_hash(gold)}. Each judge reads every pair in both orders. Qualified: accuracy >= {min_acc:.0%} AND "
         f"order-consistency >= {min_cons:.0%}. Weight = log-odds of accuracy (Laplace-smoothed).", "",
         "| Judge | Accuracy | Order-consistency | Weight | Qualified | " + " | ".join(modes) + " |",
         "|---|---|---|---|---|" + "---|" * len(modes)]
    for j, r in recs.items():
        cells = [f"{r.by_mode.get(m, [0, 0])[0]}/{r.by_mode.get(m, [0, 0])[1]}" for m in modes]
        L.append(f"| {j} | {r.accuracy:.0%} ({r.correct}/{r.n}) | {r.consistency:.0%} ({r.consistent}/{r.pairs}) | "
                 f"{r.weight} | {'yes' if r.qualified(min_acc, min_cons) else 'NO'} | " + " | ".join(cells) + " |")
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------- the final gate: beat the champion

FINAL_CRITERIA = ("Two complete narration scripts for the same documentary, heard once at about 155 words a minute. "
                  "OVERALL: which would you rather watch to the end, and send to a friend? Weigh: a question you need "
                  "answered at every moment, people you care about, scenes rather than lectures, surprise that was set "
                  "up, specific detail, numbers you can feel, a narrator with taste, an ending that lands. Do not reward "
                  "length; normalise for it.")


def final_gate(client, new: Candidate, champion: Candidate, judges: list[str], weights: dict[str, float], *,
               need: int = 6, of: int = 8, stage: str = "judge", workers: int = 8) -> dict:
    """Every eligible qualified judge reads both orders until `of` verdicts exist. Pass: `need` wins of `of`
    (ties count against the new script).

    Reads are dealt round-robin, one both-orders pair per judge per round (heaviest judge first). The old dealing
    gave each judge ceil(of/2/n) pairs and cut the list at `of`, so with three eligible judges the third never
    read: on ep02 v4.6 Kimi K3.1 Pro was qualified and eligible and cast none of the eight verdicts."""
    el = [j for j in judges if family(j) not in {new.family, champion.family}]
    el = sorted(el, key=lambda j: -weights.get(j, 0))
    jobs = []
    k = 0
    while el and len(jobs) < of:
        for j in el:
            jobs += [(j, new, champion, f"{_short(j)}.{k}.ab"), (j, champion, new, f"{_short(j)}.{k}.ba")]
        k += 1
    jobs = jobs[:of]

    def run(job):
        j, a, b, tag = job
        prompt = (f"=== A ===\n{a.text}\n\n=== B ===\n{b.text}\n\nPick A, B or tie on each criterion.")
        try:
            r = client.call(agent=f"{stage}.final.{tag}", model=j, schema=ScriptPick, system=JUDGE_SYSTEM + "\n\n" + FINAL_CRITERIA,
                            prompt=prompt, effort="low", max_tokens=3000, reserve=0.02)
        except BudgetExceeded:
            raise
        except Exception as e:  # noqa: BLE001
            return {"judge": j, "tag": tag, "error": str(e)[:200]}
        first_is_new = a.id == new.id

        def who(x):
            return "tie" if x == "tie" else ("new" if (x == "A") == first_is_new else "champion")
        return {"judge": j, "tag": tag, "order": "new first" if first_is_new else "champion first",
                "overall": who(r.overall), "hook": who(r.hook), "held": who(r.held), "character": who(r.character),
                "ending": who(r.ending), "first_exit_new": r.first_exit_a if first_is_new else r.first_exit_b,
                "first_exit_champion": r.first_exit_b if first_is_new else r.first_exit_a, "why": r.why,
                "hook_why": r.hook_why, "held_why": r.held_why, "character_why": r.character_why,
                "ending_why": r.ending_why}
    with ThreadPoolExecutor(workers) as ex:
        res = list(ex.map(run, jobs))
    ok = [r for r in res if "error" not in r]
    wins = sum(r["overall"] == "new" for r in ok)
    weighted = sum(weights.get(r["judge"], 1.0) * (1 if r["overall"] == "new" else -1 if r["overall"] == "champion" else 0)
                   for r in ok)
    crit = {c: {k: sum(r[c] == k for r in ok) for k in ("new", "champion", "tie")} for c in ("overall", "hook", "held", "character", "ending")}
    return {"pass": wins >= need and len(ok) >= of, "wins": wins, "valid": len(ok), "need": f"{need}/{of}",
            "weighted_margin": round(weighted, 3), "criteria": crit, "verdicts": res, "judges": el,
            "per_judge": per_judge(ok)}


def per_judge(verdicts: list[dict]) -> dict[str, dict]:
    """Each judge's picks, and whether its two orders of the same read agree (a judge that flips with the order
    is reading position, not the scripts). Calibration on ep02 (docs/STORY_ENGINE.md): Gemini and GPT were
    order-consistent on every pair, and both picked the same side of a near-identical pair in both orders."""
    out: dict[str, dict] = {}
    for v in verdicts:
        d = out.setdefault(v["judge"], {"new": 0, "champion": 0, "tie": 0, "pairs": 0, "consistent_pairs": 0})
        d[v["overall"]] += 1
    for j, d in out.items():
        by_k: dict[str, dict[str, str]] = {}
        for v in verdicts:
            if v["judge"] == j:
                k, o = v["tag"].rsplit(".", 1)
                by_k.setdefault(k, {})[o] = v["overall"]
        pairs = [x for x in by_k.values() if len(x) == 2]
        d["pairs"] = len(pairs)
        d["consistent_pairs"] = sum(x["ab"] == x["ba"] for x in pairs)
    return out
