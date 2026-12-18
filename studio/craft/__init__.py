"""House craft: load studio/craft/house_craft.yaml and run its cheap, mechanical checks.

The YAML holds the rules (research: docs/research/HOUSE_CRAFT.md). This module holds three things:
- `load()`: the parsed file, with the required sections checked.
- `lint(text)`: banned phrases, banned patterns and rhythm against the targets. It is a floor, not a judge;
  the "bored viewer" panel (critic_rubric) does the judging.
- `rubric_total(scores)`: applies the rubric's weights and pass rule to a critic's scores.

studio/script_engine/craft.py renders the same file into writer prompts.
"""

from __future__ import annotations

import re
import statistics
from functools import lru_cache
from pathlib import Path
from typing import Any

PATH = Path(__file__).with_name("house_craft.yaml")
REQUIRED = ("narration_wpm", "hook", "structure", "numbers", "line_level", "reveal_cadence", "banned_phrases",
            "banned_patterns", "packaging", "personas", "critic_rubric", "visual_grammar", "audio",
            "monetization_guardrails")
_SENT = re.compile(r"(?<=[.?!])\s+")  # same splitter as studio/make.py


@lru_cache(maxsize=4)
def _load(path: str) -> dict[str, Any]:
    import yaml
    data = yaml.safe_load(Path(path).read_text()) or {}
    missing = [k for k in REQUIRED if k not in data]
    if missing:
        raise ValueError(f"{path}: missing sections {missing}")
    for p in data["banned_patterns"]:
        p["_re"] = re.compile(p["regex"])
    return data


def load(path: Path | str | None = None) -> dict[str, Any]:
    return _load(str(path or PATH))


def sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENT.split(" ".join(text.split())) if s.strip()]


def lint(text: str, craft: dict[str, Any] | None = None) -> dict[str, Any]:
    """Mechanical craft checks on spoken narration. Returns hits, measured rhythm and problem lines."""
    c = craft or load()
    flat = " ".join(text.split())
    low = flat.lower()
    phrases = sorted({p for p in c["banned_phrases"] if p.lower() in low})
    patterns = {}
    for p in c["banned_patterns"]:
        n = len(p["_re"].findall(flat))
        if n > p["max"]:
            patterns[p["id"]] = {"count": n, "max": p["max"], "why": p["why"]}

    sents = sentences(flat)
    wc = [len(s.split()) for s in sents] or [0]
    r = c["line_level"]["rhythm"]
    frag_run = run = 0
    q_adjacent = qrun = 0
    for s, n in zip(sents, wc, strict=True):
        run = run + 1 if n < 5 else 0
        frag_run = max(frag_run, run)
        qrun = qrun + 1 if s.endswith("?") else 0
        q_adjacent = max(q_adjacent, qrun)
    words = sum(wc)
    minutes = words / c["narration_wpm"] if words else 0
    rhythm = {"sentences": len(sents), "words": words, "minutes": round(minutes, 2),
              "mean": round(statistics.mean(wc), 1), "stdev": round(statistics.pstdev(wc), 1),
              "long_sentences": sum(n >= r["long_sentence_words"] for n in wc),
              "max_fragment_run": frag_run, "max_adjacent_questions": q_adjacent,
              "questions_per_min": round(sum(s.endswith("?") for s in sents) / minutes, 2) if minutes else 0}

    problems = [f"banned phrase: {p}" for p in phrases]
    problems += [f"{k}: {v['count']} (max {v['max']}): {v['why']}" for k, v in patterns.items()]
    lo, hi = r["words_per_sentence_mean"]
    if len(sents) >= 8:
        if not lo <= rhythm["mean"] <= hi:
            problems.append(f"mean sentence length {rhythm['mean']} outside {lo}-{hi}")
        if rhythm["stdev"] < r["words_per_sentence_stdev_min"]:
            problems.append(f"monotone rhythm: stdev {rhythm['stdev']} < {r['words_per_sentence_stdev_min']}")
        if rhythm["long_sentences"] < max(1, words // 150):
            problems.append("too few long, rolling sentences")
    if frag_run > r["max_consecutive_fragments"]:
        problems.append(f"{frag_run} fragments in a row (max {r['max_consecutive_fragments']})")
    if q_adjacent > r["max_adjacent_questions"]:
        problems.append(f"{q_adjacent} questions in a row")
    if minutes and rhythm["questions_per_min"] > r["questions_per_minute_max"]:
        problems.append(f"{rhythm['questions_per_min']} questions a minute (max {r['questions_per_minute_max']})")
    return {"banned_phrases": phrases, "patterns": patterns, "rhythm": rhythm, "problems": problems}


def rubric_total(scores: dict[str, float], exits_per_3_min: float = 0.0,
                 craft: dict[str, Any] | None = None) -> dict[str, Any]:
    """Weighted critic score (1-10 per dimension) and the rubric's pass rule."""
    c = craft or load()
    rub = c["critic_rubric"]
    dims = {d["id"]: d["weight"] for d in rub["dimensions"]}
    missing = sorted(set(dims) - set(scores))
    if missing:
        raise ValueError(f"missing rubric scores: {missing}")
    total = sum(scores[k] * w for k, w in dims.items()) / sum(dims.values())
    rule = rub["pass_rule"]
    ok = (total >= rule["weighted_min"] and min(scores[k] for k in dims) >= rule["any_dimension_min"]
          and exits_per_3_min <= rule["max_exits_per_3_min_per_persona"])
    return {"total": round(total, 2), "passed": ok, "weakest": min(dims, key=lambda k: scores[k])}
