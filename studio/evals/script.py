"""Script suite: the story engine's hard checks on the champion script and on the gold set.

Cases (inputs under fixtures/evals/script/):

- `champion_ep02`: studio.story.checks.run_all on the ep02 champion (story engine v4 directed script, its
  architecture and fact sheet). Hard problems, advisories, per-check hard counts and the measured craft numbers
  (specificity, scene share, protagonist absence, number density). Score a new directed script against the
  champion's numbers with --candidate (a DirectedScriptV4 json, or a plain .txt).
- `gold_checks`: the gold set (degraded twins of strong passages, one per failure mode, plus the history pairs;
  the same set the judges are qualified on, frozen to gold_pairs.jsonl). Each side goes through the plain-text
  checks (house lint, loops, specificity, numbers, honesty...); a pair counts as "seen" when the good side has
  fewer problems than its twin. It measures whether the free checks see what the paid judges see.

- `judge_gold`: the flywheel (studio.flywheel): every paid judge verdict on disk harvested into gold pairs
  (fixtures/evals/script_gold/), and the free ranker mined from the judges' reasons, scored held out by
  leave-one-group-out, next to the old checks and a length-only baseline on the same pairs.

Tier 1 (`studio.evals.tier1.script_gate`): the pairwise final gate (new script vs the champion, >= 6 of 8) with
replayed verdicts.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from .core import FIXTURES, Case, Metric

DIR = FIXTURES / "script"
CHAMP = DIR / "champion_ep02"
TRACKED = ("loops", "plants", "numbers", "protagonist", "scenes", "honesty", "lint", "form", "facts", "visual",
           "specificity", "causality", "template", "narration", "promise", "embargo")


def _champion_inputs():
    from ..story import facts as F
    from ..story.schemas import Architecture
    meta = json.loads((CHAMP / "meta.json").read_text())
    arch = Architecture.model_validate_json((CHAMP / "architecture.json").read_text())
    fs = F.load(CHAMP / "facts.md", CHAMP / "facts_verified.md", CHAMP / "script_fixes.md")
    return meta, arch, fs


def load_script(path: Path, story_id: str, title: str):
    from ..story.directed import from_text
    from ..story.schemas import DirectedScriptV4
    p = Path(path)
    if p.suffix == ".json":
        return DirectedScriptV4.model_validate_json(p.read_text()), True
    return from_text(p.read_text(), story_id=story_id, title=title), False


def champion_report(candidate: Path | None = None):
    from ..story import checks as C
    meta, arch, fs = _champion_inputs()
    s, directed = load_script(candidate or CHAMP / "directed_script.json", meta["story_id"], meta["title"])
    cfg = C.CheckConfig(story_id=meta["story_id"], directed=directed, labelled=directed)
    return C.run_all(s, arch, fs, cfg)


def case_champion(candidate: Path | None = None) -> Case:
    rep = champion_report(candidate)
    summ = rep.summary()
    m = rep.metrics
    out = [Metric("hard_problems", len(rep.hard), "lower", 0, "; ".join(p.line()[:90] for p in rep.hard[:6])),
           Metric("advisories", len(rep.problems) - len(rep.hard), "lower", 2)]
    for c in TRACKED:
        if c in summ:
            out.append(Metric(f"hard.{c}", summ[c]["hard"], "lower", 0))
    spec = m.get("specificity") or {}
    out += [
        Metric("concrete_per_100", spec.get("concrete_per_100", 0), "higher", 1.0),
        Metric("min_150w_window", spec.get("min_150w_window", 0), "higher", 1.0),
        Metric("scene_share", (m.get("scenes") or {}).get("scene_share", 0), "higher", 0.03),
        Metric("protagonist_longest_absence_s", (m.get("protagonist") or {}).get("longest_absence_s", 0), "lower", 10),
        Metric("hedges", (m.get("honesty") or {}).get("hedges", 0), "lower", 1),
        Metric("loops_opened_first_90s", (m.get("loops") or {}).get("opened_first_90s", 0), "higher", 1),
        Metric("uncited_figures_or_quotes", (m.get("facts") or {}).get("uncited_figures_or_quotes", 0), "lower", 0),
    ]
    return Case("champion_ep02", out, {"words": (m.get("form") or {}).get("words")})


def load_gold(path: Path | None = None) -> list[dict]:
    p = path or DIR / "gold_pairs.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]


def text_problems(text: str) -> tuple[int, int]:
    """(hard, all) problems of a plain-text passage under the plain-text checks (no labels, no length band)."""
    from ..story import checks as C
    from ..story.directed import from_text
    cfg = C.CheckConfig(story_id="gold", directed=False, labelled=False, words=(0, 10 ** 6))
    r = C.run_all(from_text(text, story_id="gold", title="gold"), None, None, cfg)
    return len(r.hard), len(r.problems)


def case_gold(pairs: list[dict] | None = None) -> Case:
    pairs = pairs if pairs is not None else load_gold()
    seen = wrong = 0
    modes: dict[str, list[int]] = {}
    for p in pairs:
        g, b = text_problems(p["good"]), text_problems(p["bad"])
        ok = g < b
        seen += ok
        wrong += g > b
        modes.setdefault(p["mode"], [0, 0])
        modes[p["mode"]][0] += ok
        modes[p["mode"]][1] += 1
    n = max(1, len(pairs))
    out = [Metric("pairs", len(pairs), "equal", 0, "the frozen gold set"),
           Metric("seen_share", seen / n, "higher", 0.0, "good side has fewer problems than its degraded twin"),
           Metric("inverted", wrong, "lower", 0, "pairs where the checks prefer the degraded side")]
    for mode, (k, tot) in sorted(modes.items()):
        out.append(Metric(f"seen.{mode}", k / tot, "higher", 0.0))
    return Case("gold_checks", out, {"modes": dict(Counter(p["mode"] for p in pairs))})


def case_judge_gold() -> Case:
    """The flywheel: every judge verdict on disk, harvested into gold pairs (fixtures/evals/script_gold/), and the
    free ranker built from the judges' own reasons (studio.flywheel). Held-out = leave-one-group-out: each story or
    source passage is held out in turn, the rules are re-selected and re-weighted on the rest. A predicted tie
    counts half in `ranker_heldout.*`; `*_strict` counts only pairs ranked the judges' way."""
    from ..flywheel import data as D
    from ..flywheel import ranker as R
    J, B = D.judged(), D.built()
    rep = R.report(J, B)
    chk = R.checks_baseline(J)
    short = sum(len(i.good.split()) < len(i.bad.split()) for i in J) / max(1, len(J))
    out = [Metric("judged_pairs", len(J), "equal", 0, "harvested pairs the judges decided (ties dropped)"),
           Metric("checks_agree_judged", chk["strict"], "higher", 0.04,
                  "the old plain-text checks on the judged pairs (one pair of slack: studio.story.checks moves)"),
           Metric("shorter_wins_judged", short, "equal", 0.0, "the length-only null baseline (an instrument check)"),
           Metric("ranker_train.judged", rep["judged"]["train"], "higher", 0.0),
           Metric("ranker_heldout.judged", rep["judged"]["test"], "higher", 0.0,
                  f"95% CI {rep['judged']['test_ci'][0]:.2f}-{rep['judged']['test_ci'][1]:.2f}"),
           Metric("ranker_heldout_strict.judged", rep["judged"]["test_strict"], "higher", 0.0),
           Metric("ranker_heldout.built", rep["built"]["test"], "higher", 0.0),
           Metric("ranker_heldout_strict.built", rep["built"]["test_strict"], "higher", 0.0,
                  "comparable with gold_checks.seen_share"),
           Metric("rules_kept", len(rep["kept_full"]), "equal", 2)]
    return Case("judge_gold", out, {"kept": rep["kept_full"], "groups": rep["groups"]})


def run(*, candidate: Path | None = None, cases: set[str] | None = None) -> list[Case]:
    want = cases or {"champion_ep02", "gold_checks", "judge_gold"}
    out = []
    if "champion_ep02" in want:
        out.append(case_champion(candidate))
    if "gold_checks" in want:
        out.append(case_gold())
    if "judge_gold" in want:
        out.append(case_judge_gold())
    return out
