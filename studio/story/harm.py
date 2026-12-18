"""Do no harm: the deterministic check after every pass that touches prose (the first draft, each revision pass,
the fact patch). A pass is rejected when it makes the script worse in any of these ways, so a rewrite can only
move the script forward:

- a duplicated sentence (six words or more, said twice);
- a dangling reference: the script opens on a pronoun or a conjunction, or an elliptical line ("The pass is not.")
  has lost the sentence it leans on;
- the locked hook is no longer intact;
- more hedges than the budget (or than the previous pass, if that was already over);
- a word count outside the range (or further outside it than the previous pass);
- more hard-check problems than the previous pass;
- lines lifted from a style exemplar (the exemplar teaches a voice, never a template);
- with a packaging contract: a problem against it (studio.ideation.contract) that the previous pass did not have
  (the promise terms leave the first payoff_by_s seconds, or the thumbnail's picture does).

Problems that already existed in the previous pass never reject the next one: only regressions do. The first
draft has no previous pass, so its problems become notes for the first revision.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable

from . import textkit as K
from .schemas import DirectedScriptV4

OPENERS = re.compile(r"^(?:he|she|it|they|this|that|these|those|his|her|their|its|but|and|so|which)\b", re.I)
ELLIPSIS = re.compile(r"^[\w' ,-]{1,40}? (is|was|are|were|does|did|do|has|had|can|could|will|would)(?: not|n't)?"
                      r"(?: either| too)?\.$", re.I)


def norm(t: str) -> str:
    return " ".join(re.sub(r"[^\w' ]", " ", (t or "").lower().replace("\u2019", "'")).split())


def duplicates(s: DirectedScriptV4, min_words: int = 6) -> list[str]:
    seen, out = set(), []
    for x in s.sentences:
        n = norm(x.vo)
        if len(n.split()) < min_words:
            continue
        if n in seen and x.vo not in out:
            out.append(x.vo)
        seen.add(n)
    return out


# What can stand before an elliptical "It isn't." / "He did." / "They had.": the same auxiliary, a contraction of
# it, or (for the copula) a linking verb. "It looks like bookkeeping. It isn't." is a classic reversal, and the
# salad-oil run lost a whole paid revision pass to this check reading it as dangling.
_COPULA = r"is|are|was|were|am|be|been|being|'s|'re|'m|look|looks|looked|seem|seems|seemed|sound|sounds|sounded|" \
          r"appear|appears|appeared|feel|feels|felt|become|becomes|became|remain|remains|remained|stay|stays|stayed"
ANTECEDENT = {"is": _COPULA, "was": _COPULA, "are": _COPULA, "were": _COPULA,
              "has": r"has|have|had|'s|'ve|'d", "had": r"has|have|had|'s|'ve|'d",
              "can": r"can|could", "could": r"can|could|would", "will": r"will|would|'ll", "would": r"will|would|'d"}


def dangling(s: DirectedScriptV4) -> list[str]:
    out = []
    if s.sentences and OPENERS.match(s.sentences[0].vo.strip()):
        out.append(f"the script opens on '{s.sentences[0].vo.split()[0]}', which refers to nothing: "
                   f"\"{s.sentences[0].vo[:70]}\"")
    for i, x in enumerate(s.sentences):
        v = x.vo.strip()
        m = ELLIPSIS.match(v)
        if not m or len(v.split()) > 6:
            continue
        prev = s.sentences[i - 1].vo if i else ""
        aux = m.group(1).lower()
        if aux in ("do", "does", "did") and prev:
            continue  # "He paid. He did." leans on any finite verb before it
        p = prev.lower().replace("\u2019", "'")
        alts = ANTECEDENT.get(aux, aux).split("|")
        words = "|".join(a for a in alts if not a.startswith("'"))
        clit = "|".join(a[1:] for a in alts if a.startswith("'"))
        pat = rf"\b(?:{words})\b" + (rf"|\w'(?:{clit})\b" if clit else "")
        if not prev or not re.search(pat, p):
            out.append(f"\"{v}\" leans on a sentence that is not there (the one before it has no '{aux}')")
    return out


def hook_missing(s: DirectedScriptV4, protected: list[str]) -> list[str]:
    have = {norm(x.vo) for x in s.sentences[: max(12, len(protected) + 6)]}
    return [p for p in protected if norm(p) and norm(p) not in have]


def spoken(s: DirectedScriptV4) -> str:
    return " ".join(x.vo for x in s.sentences)


def hedges(s: DirectedScriptV4) -> int:
    return sum(bool(K.HEDGE.search(x.vo)) for x in s.sentences)


def words(s: DirectedScriptV4) -> int:
    return sum(len(x.vo.split()) for x in s.sentences)


NUMBER_WORDS = set("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
                   "sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred "
                   "thousand million billion and point dollars cents percent".split())
# a dateline is a fact, not a style: months, ordinals and the words that join them count like spoken numbers
NUMBER_WORDS |= set("january february march april may june july august september october november december first "
                    "second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth "
                    "fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth thirtieth of the "
                    "in on".split())


def lifted(s: DirectedScriptV4, exemplar: str, n: int = 6, allow: str = "") -> list[str]:
    """Sentences that share a run of n words with the exemplar. Runs that are mostly a spoken number, or that the
    fact sheet itself words that way (`allow`), are the story's facts, not the exemplar's style."""
    if not exemplar:
        return []
    ex = norm(exemplar).split()
    ok = norm(allow)
    grams = {g for g in (" ".join(ex[i:i + n]) for i in range(len(ex) - n + 1))
             if sum(w in NUMBER_WORDS for w in g.split()) < 2 and g not in ok}
    out = []
    for x in s.sentences:
        w = norm(x.vo).split()
        if any(" ".join(w[i:i + n]) in grams for i in range(len(w) - n + 1)):
            out.append(x.vo)
    return out


def _off(n: int, lo: int, hi: int) -> int:
    return lo - n if n < lo else n - hi if n > hi else 0


@dataclass
class Harm:
    problems: list[str] = field(default_factory=list)  # regressions: the pass is rejected
    notes: list[str] = field(default_factory=list)  # standing issues the next pass should fix
    metrics: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.problems

    def markdown(self) -> str:
        L = [f"**{'OK' if self.ok else 'REJECTED'}**"]
        L += [f"- regression: {p}" for p in self.problems]
        L += [f"- standing: {p}" for p in self.notes]
        L.append(f"- metrics: {self.metrics}")
        return "\n".join(L)


def check(new: DirectedScriptV4, prev: DirectedScriptV4 | None = None, *, protected: list[str] | None = None,
          word_range: tuple[int, int] = (1500, 2300), max_hedges: int = 2, hard_new: int | None = None,
          hard_prev: int | None = None, exemplar: str = "", allow: str = "",
          contract: Callable[[str], list[str]] | None = None) -> Harm:
    """`contract`: narration text -> its problems against the packaging contract (None: no contract)."""
    H = Harm()

    def judge(name: str, now: list[str], before: list[str] | None):
        old = set(before or [])
        for p in now:
            (H.notes if prev is not None and p in old else H.problems if prev is not None else H.notes).append(f"{name}: {p}")

    judge("duplicate", duplicates(new), duplicates(prev) if prev else None)
    judge("dangling", dangling(new), dangling(prev) if prev else None)
    judge("lifted from the exemplar", lifted(new, exemplar, allow=allow), lifted(prev, exemplar, allow=allow) if prev else None)
    if contract is not None:
        judge("contract", contract(spoken(new)), contract(spoken(prev)) if prev is not None else None)
    miss = hook_missing(new, protected or [])
    if miss:
        (H.problems if prev is not None else H.notes).append(f"hook: the locked hook lost {miss[:2]}")
    h, w = hedges(new), words(new)
    lo, hi = word_range
    H.metrics = {"words": w, "hedges": h, "sentences": len(new.sentences), "hard": hard_new}
    if h > max_hedges:
        hp = hedges(prev) if prev is not None else None
        msg = f"hedges: {h} (budget {max_hedges})"
        (H.problems if hp is not None and h > max(max_hedges, hp) else H.notes).append(msg)
    if _off(w, lo, hi):
        wp = _off(words(prev), lo, hi) if prev is not None else None
        msg = f"words: {w} (range {lo}-{hi})"
        (H.problems if wp is not None and _off(w, lo, hi) > wp else H.notes).append(msg)
    if hard_new is not None and hard_prev is not None and hard_new > hard_prev:
        H.problems.append(f"hard checks: {hard_prev} -> {hard_new} problems")
    return H
