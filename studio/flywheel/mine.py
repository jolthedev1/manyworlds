"""The craft-rule miner: from the judges' reasons to rules, and from rules to measured agreement.

1. `themes(pairs)`: how often each rule's complaint appears in the harvested reasons (the evidence a rule was mined
   from; a rule no judge ever voiced has support 0).
2. `rule_agreement(rule, items)`: on each gold pair, the rule votes for the side it penalises less (a tie in its
   score is an abstention). Agreement = votes that match the gold winner / votes cast, with a 95% Wilson interval.
3. `exit_lift(rule, pairs)`: the judges' quoted "first place I'd leave" lines are sentence-level labels. Lift = how
   much likelier the rule is to fire on a quoted exit sentence than on any sentence of the same scripts.
4. `select(items)`: keep a rule when it predicts: at least `min_votes` votes on the training items and agreement of
   at least `min_agree`. Rules that never fire, or fire both ways, are dropped and said so.

    python -m studio.flywheel mine        the table, on every pair (and the held-out view in `rank`)
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from . import harvest as H
from .data import Item, wilson
from .rules import BY_ID, RULES, Doc, Rule

MIN_VOTES = 3
MIN_AGREE = 0.6


@dataclass
class RuleStat:
    id: str
    votes: int
    right: int
    abstain: int
    support: int = 0          # reads whose reason voices the rule's complaint
    exit_hits: int = 0        # quoted exit sentences the rule fires on
    exit_n: int = 0           # quoted exit sentences located in a text
    lift: float = 0.0

    @property
    def agreement(self) -> float:
        return self.right / self.votes if self.votes else 0.0

    @property
    def ci(self) -> tuple[float, float]:
        return wilson(self.right, self.votes)

    def keep(self, min_votes: int = MIN_VOTES, min_agree: float = MIN_AGREE) -> bool:
        return self.votes >= min_votes and self.agreement >= min_agree


_DOCS: dict[str, Doc] = {}
_SCORES: dict[tuple[str, str], float] = {}


def doc(text: str) -> Doc:
    k = H.sha(text)
    if k not in _DOCS:
        _DOCS[k] = Doc(text)
    return _DOCS[k]


def score(rule: Rule, text: str) -> float:
    k = (rule.id, H.sha(text))
    if k not in _SCORES:
        _SCORES[k] = rule.score(doc(text))
    return _SCORES[k]


def vote(rule: Rule, item: Item) -> int:
    """+1 the rule prefers the gold winner, -1 the loser, 0 abstains."""
    g, b = score(rule, item.good), score(rule, item.bad)
    return 0 if abs(g - b) < 1e-9 else (1 if g < b else -1)


def rule_agreement(rule: Rule, items: list[Item]) -> RuleStat:
    v = [vote(rule, it) for it in items]
    return RuleStat(rule.id, sum(x != 0 for x in v), sum(x > 0 for x in v), sum(x == 0 for x in v))


def _loser_text(p: H.Pair, r: H.Read) -> str:
    """The part of a read that complains: the why, plus the exit line of the side it voted against."""
    ex = r.exit_b if r.overall == "a" else r.exit_a if r.overall == "b" else r.exit_a + " " + r.exit_b
    return f"{r.why} {ex}"


def themes(pairs: list[H.Pair], rules: list[Rule] = RULES) -> dict[str, int]:
    out = Counter()
    for p in pairs:
        for r in p.reads:
            t = _loser_text(p, r).lower()
            for rule in rules:
                if any(re.search(th, t) for th in rule.themes):
                    out[rule.id] += 1
    return {r.id: out[r.id] for r in rules}


def _locate(d: Doc, quote: str) -> int | None:
    q = H._norm(quote)[:40]
    if len(q) < 12:
        return None
    for i, s in enumerate(d.sentences):
        if q[:30] in H._norm(s):
            return i
    return None


def exit_sentences(pairs: list[H.Pair], texts: dict[str, str]) -> list[tuple[str, int]]:
    """(text hash, sentence index) for every quoted exit line found in the side it was said of."""
    out = set()
    for p in pairs:
        for r in p.reads:
            for side, ex in (("a", r.exit_a), ("b", r.exit_b)):
                h = getattr(p, side)
                if h not in texts:
                    continue
                d = doc(texts[h])
                for q in H.quotes(ex) or ([ex] if len(ex) < 160 else []):
                    i = _locate(d, q)
                    if i is not None:
                        out.add((h, i))
    return sorted(out)


def exit_lift(rule: Rule, pairs: list[H.Pair], texts: dict[str, str], exits=None) -> tuple[int, int, float]:
    exits = exits if exits is not None else exit_sentences(pairs, texts)
    used = sorted({h for h, _ in exits})
    if not exits or not used:
        return 0, 0, 0.0
    fired: dict[str, set[int]] = {h: {x.sentence for x in rule.hits(doc(texts[h]))} for h in used}
    n_sent = sum(len(doc(texts[h]).sentences) for h in used)
    base = sum(len(v) for v in fired.values()) / max(1, n_sent)
    k = sum(i in fired[h] for h, i in exits)
    lift = (k / len(exits)) / base if base else 0.0
    return k, len(exits), round(lift, 2)


def table(items: list[Item], pairs: list[H.Pair] | None = None, texts: dict[str, str] | None = None,
          rules: list[Rule] = RULES) -> list[RuleStat]:
    pairs, texts = (pairs, texts) if pairs is not None else H.load()
    th = themes(pairs, rules)
    ex = exit_sentences(pairs, texts)
    out = []
    for r in rules:
        s = rule_agreement(r, items)
        s.support = th[r.id]
        s.exit_hits, s.exit_n, s.lift = exit_lift(r, pairs, texts, ex)
        out.append(s)
    return out


def select(items: list[Item], rules: list[Rule] = RULES, min_votes: int = MIN_VOTES,
           min_agree: float = MIN_AGREE) -> list[Rule]:
    """The rules that predict the judges on these (training) items."""
    return [r for r in rules if rule_agreement(r, items).keep(min_votes, min_agree)]


def table_md(stats: list[RuleStat], kept: set[str]) -> str:
    L = ["| rule | judges voiced it | votes | agree | 95% CI | exit lift (hits/exits) | kept |",
         "|---|---|---|---|---|---|---|"]
    for s in sorted(stats, key=lambda s: (-(s.id in kept), -s.agreement, -s.votes)):
        lo, hi = s.ci
        L.append(f"| {s.id} | {s.support} | {s.votes} | {s.agreement:.0%} | {lo:.0%}-{hi:.0%} | "
                 f"{s.lift:.1f} ({s.exit_hits}/{s.exit_n}) | {'yes' if s.id in kept else 'no'} |")
    return "\n".join(L)


__all__ = ["RuleStat", "rule_agreement", "themes", "exit_lift", "table", "select", "table_md", "BY_ID"]
