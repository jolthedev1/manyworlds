"""Plan-level QC that runs before a render, in about a second: variety budgets and hold caps (V1), repeated text (V4),
landed-text and figure sync against the words (S1, D4) and palette / typeface discipline (T4).

    python -m studio.editorial.plan_lint plan.json [--words words.json] [--public DIR] [--rules variety.yaml]
        [--json out.json] [--block-on major|critical|none]

Exit status 1 when any finding is at or above the block severity (variety.yaml `block_on`, default major), so a
build script can refuse to render a plan that breaks the budgets.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from .cut_qc import SEVERITY_RANK, Finding, load_sidecars, load_words
from .palette_qc import lint_palette
from .sync_lint import lint_sync
from .variety import lint_plan as lint_variety, load_rules, mmss


def lint(plan: dict, words=None, sidecars: dict | None = None, rules: dict | None = None) -> tuple[list[Finding], dict]:
    R = rules or load_rules()
    found, stats = lint_variety(plan, sidecars, R)
    found += lint_sync(plan, words or [], R)
    found += lint_palette(plan)
    from ..look import lint_world_caps   # the Desk's caps and rotation inside a world (docs/LOOK.md)
    found += lint_world_caps(plan, R)
    return sorted(found, key=lambda f: (SEVERITY_RANK.get(f.severity, 3), f.at)), stats


def blocked(findings: list[Finding], block_on: str) -> bool:
    if block_on == "none":
        return False
    lim = SEVERITY_RANK[block_on]
    return any(SEVERITY_RANK.get(f.severity, 3) <= lim for f in findings)


def render_text(findings: list[Finding], stats: dict) -> str:
    sev = Counter(f.severity for f in findings)
    lines = [f"plan lint: {sev.get('critical', 0)} critical, {sev.get('major', 0)} major, {sev.get('minor', 0)} minor",
             "by check: " + ", ".join(f"{k} {v}" for k, v in Counter(f.check for f in findings).most_common()),
             "family share: " + ", ".join(f"{k} {v:.0%}" for k, v in stats.get("family_share", {}).items()),
             f"designed camera share: {stats.get('designed_camera_share', 0):.0%}; transitions {stats.get('transitions')}"]
    for f in findings:
        lines.append(f"  {f.severity:<8} {mmss(f.at):>5} {f.beat:<6} {f.check:<18} {f.detail}")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m studio.editorial.plan_lint", description=__doc__.split("\n")[0])
    ap.add_argument("plan", type=Path)
    ap.add_argument("--words", type=Path, help="word timings json (S1/D4 need it)")
    ap.add_argument("--public", type=Path, help="render public dir (clip sidecars: generated vs real)")
    ap.add_argument("--rules", type=Path, help="variety rules yaml (default studio/craft/variety.yaml)")
    ap.add_argument("--json", type=Path, help="write findings and stats here")
    ap.add_argument("--block-on", choices=["critical", "major", "minor", "none"], help="default: the rules' block_on")
    a = ap.parse_args(argv)
    plan = json.loads(a.plan.read_text())
    R = load_rules(a.rules)
    pub = a.public or (a.plan.parent / "public")
    side = load_sidecars(plan["beats"], pub if pub.is_dir() else None)
    found, stats = lint(plan, load_words(a.words), side, R)
    print(render_text(found, stats))
    if a.json:
        a.json.write_text(json.dumps({"stats": stats, "findings": [f.as_dict() for f in found]}, indent=1, default=str))
    return 1 if blocked(found, a.block_on or R.get("block_on", "major")) else 0


if __name__ == "__main__":
    sys.exit(main())
