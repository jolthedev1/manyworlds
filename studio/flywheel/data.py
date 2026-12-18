"""The evaluation items: every gold pair as (better text, worse text, group), from two sets kept apart.

- `judged`: the harvested pairs (fixtures/evals/script_gold/) the paid judges decided (ties dropped). The label is
  the judges' majority, whatever the pair was built to show.
- `built`: the frozen gold set (fixtures/evals/script/gold_pairs.jsonl): degraded twins and history pairs. The label
  is the side it was built to win. This is the set the old 59% figure was measured on.

Pairs in one `group` (one story, or one source passage and its twins) share text, so a held-out split never puts
one group on both sides.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

from . import harvest as H

BUILT = H.ROOT / "fixtures" / "evals" / "script" / "gold_pairs.jsonl"


@dataclass
class Item:
    id: str
    good: str
    bad: str
    group: str
    set: str               # judged | built
    weight: float = 1.0    # judged: share of decisive reads for the winner (agreement)
    mode: str = ""


def judged(gold_dir: Path = H.GOLD_DIR) -> list[Item]:
    pairs, texts = H.load(gold_dir)
    out = []
    for p in pairs:
        if p.winner == "tie" or p.a not in texts or p.b not in texts:
            continue
        good, bad = (texts[p.a], texts[p.b]) if p.winner == "a" else (texts[p.b], texts[p.a])
        out.append(Item(p.id, good, bad, p.group, "judged", p.agreement, p.mode or p.source))
    return out


def built(path: Path = BUILT) -> list[Item]:
    out = []
    for line in path.read_text().splitlines() if path.exists() else []:
        if line.strip():
            g = json.loads(line)
            grp = g["id"] if g["id"].startswith("hist") else g["id"].split(".")[0]
            out.append(Item(g["id"], g["good"], g["bad"], f"passage:{grp}", "built", 1.0, g.get("mode", "")))
    return out


def wilson(k: float, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson interval for k successes of n."""
    if n == 0:
        return 0.0, 1.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return round(max(0.0, c - h), 3), round(min(1.0, c + h), 3)
