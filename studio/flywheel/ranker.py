"""The free script ranker: mined craft rules, selected and weighted on training pairs only, scored held out.

    score(text) = sum over kept rules of  w_r * score_r(text) / scale_r          (lower is better)

- a rule is kept when it agrees with the judges on >= 60% of the training pairs it votes on, with >= 3 votes;
- w_r = 2 * agreement - 1 on the training pairs (a 60% rule weighs 0.2, a 100% rule 1.0);
- scale_r = mean |score_r| over the training texts where it fires (flags: 1), so a rate and a flag add up fairly.

Three parameters a rule, no search over thresholds. The held-out estimate is leave-one-group-out: every story or
source passage is held out in turn (its pairs share texts), the rules are re-selected and re-weighted on the rest,
and the held-out pairs are scored. A predicted tie counts as half right.

The frozen model (fit on every pair) is fixtures/evals/script_gold/ranker.json; `load()` reads it and
`prefer(a, b)` uses it.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from . import harvest as H
from .data import Item, built, judged, wilson
from .mine import MIN_AGREE, MIN_VOTES, rule_agreement, score
from .rules import BY_ID, RULES, Rule

MODEL = H.GOLD_DIR / "ranker.json"


@dataclass
class Ranker:
    weights: dict[str, float] = field(default_factory=dict)
    scales: dict[str, float] = field(default_factory=dict)
    agreement: dict[str, list[int]] = field(default_factory=dict)   # rule -> [right, votes] on the training pairs

    def score(self, text: str) -> float:
        return sum(w * score(BY_ID[r], text) / self.scales.get(r, 1.0) for r, w in self.weights.items())

    def contributions(self, text: str) -> dict[str, float]:
        return {r: round(w * score(BY_ID[r], text) / self.scales.get(r, 1.0), 3) for r, w in self.weights.items()}

    def prefer(self, a: str, b: str) -> str:
        """'a', 'b' or 'tie': which text the ranker expects the judges to prefer."""
        sa, sb = self.score(a), self.score(b)
        return "tie" if abs(sa - sb) < 1e-9 else ("a" if sa < sb else "b")

    def to_json(self) -> dict:
        return {"weights": {k: round(v, 4) for k, v in self.weights.items()},
                "scales": {k: round(v, 4) for k, v in self.scales.items()}, "agreement": self.agreement}

    @staticmethod
    def from_json(d: dict) -> "Ranker":
        return Ranker({k: v for k, v in d["weights"].items() if k in BY_ID}, d.get("scales", {}), d.get("agreement", {}))


def fit(items: list[Item], rules: list[Rule] = RULES, min_votes: int = MIN_VOTES, min_agree: float = MIN_AGREE) -> Ranker:
    rk = Ranker()
    texts = [t for it in items for t in (it.good, it.bad)]
    for r in rules:
        st = rule_agreement(r, items)
        if not st.keep(min_votes, min_agree):
            continue
        vals = [abs(score(r, t)) for t in texts]
        nz = [v for v in vals if v > 0]
        rk.weights[r.id] = 2 * st.agreement - 1
        rk.scales[r.id] = 1.0 if r.kind == "flag" or not nz else sum(nz) / len(nz)
        rk.agreement[r.id] = [st.right, st.votes]
    return rk


def accuracy(rk: Ranker, items: list[Item]) -> tuple[float, int]:
    """(points, n): 1 per pair ranked the judges' way, 0.5 per predicted tie."""
    pts = 0.0
    for it in items:
        w = rk.prefer(it.good, it.bad)
        pts += 1.0 if w == "a" else 0.5 if w == "tie" else 0.0
    return pts, len(items)


def logo(items: list[Item], **kw) -> dict[str, dict]:
    """Leave-one-group-out: per held-out item, the prediction of a model fit without its group."""
    groups = sorted({it.group for it in items})
    out: dict[str, dict] = {}
    for g in groups:
        train = [it for it in items if it.group != g]
        test = [it for it in items if it.group == g]
        rk = fit(train, **kw)
        for it in test:
            out[it.id + "|" + it.set] = {"group": g, "set": it.set, "pred": rk.prefer(it.good, it.bad),
                                         "kept": sorted(rk.weights)}
    return out


def _acc(preds: list[str]) -> float:
    return sum(1.0 if p == "a" else 0.5 if p == "tie" else 0.0 for p in preds)


def report(items_j: list[Item] | None = None, items_b: list[Item] | None = None) -> dict:
    """Train and held-out agreement with gold, for the judged pairs and the built pairs, with 95% intervals."""
    J = items_j if items_j is not None else judged()
    B = items_b if items_b is not None else built()
    allit = J + B
    full = fit(allit)
    held = logo(allit)
    out = {"pairs": {"judged": len(J), "built": len(B)}, "groups": len({it.group for it in allit}),
           "kept_full": sorted(full.weights)}
    for name, items in (("judged", J), ("built", B)):
        n = len(items)
        tr, _ = accuracy(full, items)
        te = _acc([held[it.id + "|" + it.set]["pred"] for it in items])
        preds = [held[it.id + "|" + it.set]["pred"] for it in items]
        strict = sum(p == "a" for p in preds)
        out[name] = {"n": n, "train": round(tr / n, 4) if n else 0.0, "train_ci": wilson(tr, n),
                     "test": round(te / n, 4) if n else 0.0, "test_ci": wilson(te, n),
                     "test_strict": round(strict / n, 4) if n else 0.0, "test_wrong": sum(p == "b" for p in preds),
                     "test_ties": sum(p == "tie" for p in preds)}
    # how often each rule survived selection across the folds: a rule kept in every fold is stable
    folds = {}
    for v in held.values():
        folds.setdefault(v["group"], v["kept"])
    out["rule_stability"] = {r.id: sum(r.id in k for k in folds.values()) for r in RULES}
    out["folds"] = len(folds)
    return out


def checks_baseline(items: list[Item]) -> dict:
    """The old instrument: the story engine's plain-text checks (fewer (hard, all) problems wins)."""
    from ..evals.script import text_problems
    seen = wrong = 0
    for it in items:
        g, b = text_problems(it.good), text_problems(it.bad)
        seen += g < b
        wrong += g > b
    n = len(items)
    return {"n": n, "seen": seen, "inverted": wrong, "ties": n - seen - wrong,
            "strict": round(seen / n, 4) if n else 0.0, "ties_half": round((seen + 0.5 * (n - seen - wrong)) / n, 4) if n else 0.0,
            "ci": wilson(seen, n)}


def save(rk: Ranker, path: Path = MODEL) -> None:
    path.write_text(json.dumps(rk.to_json(), indent=1) + "\n")


def load(path: Path = MODEL) -> Ranker:
    if path.exists():
        return Ranker.from_json(json.loads(path.read_text()))
    return fit(judged() + built())
