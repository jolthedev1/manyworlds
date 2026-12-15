"""Repetition audit for a property's slate: the check YouTube's monetization policy applies to
"repetitive" and mass-produced channels, run on our own videos before we publish another one.

Method adapted from TubeLab's audit-channel-risk skill (MIT, github.com/TubeLabHQ/youtube-research-skills),
which needs no TubeLab data for this part:

- A video counts against the title rule when its title has the shape used on over half the videos.
  Shapes, not words: "Why {X} Is Worth ${N}" and "Why {Y} Is Worth ${M}" are one shape.
- A video counts against the script rule when its script could swap names, places and numbers with an
  earlier video's and still work. A shared intro or outro does not count: sentences that recur verbatim
  across videos are dropped first.
- A rule scores 0 when at most two videos, or under a tenth, run into it; 60 when more do; 100 when over
  half do. The score drops a level (100 -> 60, 60 -> 30) when the newest ten videos run into it at under
  half the older ones' rate. The worst rule sets the slate's score; under 30 is low, 60+ high.

It never flags AI use or upload pace on their own, and every finding names the videos behind it.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

_FUNCTION = {
    "a", "an", "the", "of", "to", "in", "on", "for", "and", "or", "but", "is", "are", "was", "were", "be", "how",
    "why", "what", "who", "when", "where", "which", "this", "that", "these", "those", "it", "its", "you", "your",
    "we", "our", "they", "their", "i", "my", "with", "from", "by", "at", "as", "into", "than", "vs", "not", "no",
    "most", "more", "every", "all", "just", "really", "actually", "ever", "never", "secretly", "truth", "about",
    "behind", "inside", "became", "becomes", "worth", "made", "makes", "make", "can", "will", "do", "does", "did",
}
_WORD = re.compile(r"\$?\d[\d,.]*\s*(?:%|[kmbt]n?|billion|million|trillion|thousand)?\b|[A-Za-z][A-Za-z'’-]*|[?!:|]",
                   re.I)


def title_shape(title: str) -> str:
    """The title's skeleton: numbers -> N, money -> $N, names -> X, other content words -> w; function
    words and punctuation kept; runs of the same slot collapsed."""
    out: list[str] = []
    for k, m in enumerate(_WORD.finditer(title)):
        t = m.group(0)
        if t[0] == "$":
            s = "$N"
        elif t[0].isdigit():
            s = "N"
        elif t in "?!:|":
            s = t
        elif t.lower() in _FUNCTION:
            s = t.lower()
        elif t[0].isupper() and (k > 0 or t.isupper()):
            s = "X"
        else:
            s = "w"
        if not out or out[-1] != s or s not in ("X", "w", "N"):
            out.append(s)
    # a capitalised first word is just title case: treat it as a content word unless it is a function word
    return " ".join(out)


_SENT = re.compile(r"(?<=[.!?])\s+")


def _mask(text: str) -> list[str]:
    toks = []
    for k, m in enumerate(_WORD.finditer(text)):
        t = m.group(0)
        if t[0] in "$0123456789":
            toks.append("<n>")
        elif t[0].isupper() and k > 0:
            toks.append("<name>")
        else:
            toks.append(t.lower())
    return toks


def _grams(toks: list[str], n: int = 4) -> set[tuple[str, ...]]:
    return {tuple(toks[i:i + n]) for i in range(len(toks) - n + 1)}


def _body(script: str, boiler: set[str]) -> str:
    return " ".join(s for s in _SENT.split(script.strip()) if s.strip().lower() not in boiler)


def script_similarity(a: str, b: str, boiler: set[str] | None = None) -> float:
    """Share of a's masked 4-grams that also appear in b (names, places and numbers masked out)."""
    ga, gb = _grams(_mask(_body(a, boiler or set()))), _grams(_mask(_body(b, boiler or set())))
    return len(ga & gb) / len(ga) if ga else 0.0


@dataclass
class RuleResult:
    rule: str
    score: int
    hits: list[str] = field(default_factory=list)  # video ids that run into the rule
    detail: str = ""


@dataclass
class SlateAudit:
    score: int
    band: str
    rules: list[RuleResult]

    def worst(self) -> RuleResult:
        return max(self.rules, key=lambda r: r.score)


def _rule_score(hit_ids: list[str], ordered_ids: list[str]) -> int:
    n, h = len(ordered_ids), len(hit_ids)
    if h <= 2 or h < 0.1 * n:
        return 0
    score = 100 if h > 0.5 * n else 60
    if n > 10:
        newest, older = set(ordered_ids[-10:]), ordered_ids[:-10]
        new_rate = len([i for i in hit_ids if i in newest]) / 10
        old_rate = len([i for i in hit_ids if i not in newest]) / len(older)
        if new_rate < 0.5 * old_rate:
            score = {100: 60, 60: 30}[score]
    return score


def band(score: int) -> str:
    return "high" if score >= 60 else "medium" if score >= 30 else "low"


def audit_slate(videos: list[dict], *, script_threshold: float = 0.35) -> SlateAudit:
    """`videos`: oldest first, each {"id", "title", "script" (optional)}. A candidate video goes last."""
    ids = [v["id"] for v in videos]
    shapes = {v["id"]: title_shape(v["title"]) for v in videos}
    common, count = Counter(shapes.values()).most_common(1)[0] if videos else ("", 0)
    t_hits = [i for i in ids if shapes[i] == common] if count > 0.5 * len(ids) else []
    rules = [RuleResult("title shape", _rule_score(t_hits, ids), t_hits,
                        f'{count} of {len(ids)} titles share the shape "{common}"')]

    scripts = [(v["id"], v["script"]) for v in videos if v.get("script")]
    sent_count = Counter(s.strip().lower() for _, sc in scripts for s in set(_SENT.split(sc.strip())) if s.strip())
    boiler = {s for s, c in sent_count.items() if c >= 2 and len(s.split()) >= 4}
    s_hits, pairs = [], []
    for k, (vid, sc) in enumerate(scripts):
        best = max(((script_similarity(sc, prev, boiler), pid) for pid, prev in scripts[:k]), default=(0.0, None))
        if best[0] >= script_threshold:
            s_hits.append(vid)
            pairs.append(f"{vid}~{best[1]} ({best[0]:.0%})")
    rules.append(RuleResult("template scripts", _rule_score(s_hits, [i for i, _ in scripts]), s_hits,
                            "scripts that only swap names, places and numbers: " + (", ".join(pairs) or "none")))
    top = max(r.score for r in rules)
    return SlateAudit(top, band(top), rules)
