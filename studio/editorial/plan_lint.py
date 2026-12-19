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
import re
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


# ------------------------------------------------------------------------------------- two chapter tags on one card

# Mirrors renderer/src/kit/stage/Chrome.tsx: the stage draws its chapter tag ("05 Q5") over a graphic beat on the stage
# (no backdrop picture) when chapter_tag is 'always', or 'stage' and the component is a stage scene (or the stage draws
# the charts); never on the closing run (the outro title_card and the card before it).
STAGE_SCENES = {"hero_number", "portrait_frame", "portrait_roster", "photo_prop", "doc_quote", "name_wall",
                "illustration_plate", "money_pipe", "spine_diagram", "running_ledger", "scale_chart", "unit_grid",
                "macro_insert"}
# where a component sets its own chapter-like label: the Header kicker sits right under the tag (top-left), the rest
# elsewhere on the card (a hero card's pill, a stage chart's corner label). macro_insert takes a kicker and draws none.
HEADER_KICKER = {"comparison", "route_map", "map", "geo_route_map", "map_pins", "bar_chart", "line_chart", "timeline",
                 "bullet_list", "mechanism"}
LABEL_PROPS = ("kicker", "pill", "eyebrow")
NOT_DRAWN = {("macro_insert", "kicker")}


def _norm_label(x) -> str:
    return "".join(str(x).split()).upper()


def _tag_shown(plan: dict, beats: list[dict], i: int) -> bool:
    st = plan.get("stage") or {}
    b = beats[i]
    g = b.get("graphic") or {}
    comp = g.get("component") or ""
    mode = st.get("chapter_tag", "stage")
    if not st.get("chapters") or b.get("kind") != "graphic" or not comp or (b.get("backdrop") or {}).get("src"):
        return False
    end = {beats[-1]["id"]} if beats else set()
    if beats and comp_of(beats[-1]) == "title_card" and len(beats) > 1:
        end.add(beats[-2]["id"])
    if b["id"] in end:
        return False
    return mode == "always" or (mode == "stage" and (comp in STAGE_SCENES or bool(st.get("charts"))))


def comp_of(b: dict) -> str:
    return (b.get("graphic") or {}).get("component") or ""


def chapter_tag_twice(plan: dict) -> list[Finding]:
    """A card that writes its chapter's label ("Q5") while the stage's chapter tag ("05 Q5") is up shows the chapter
    twice; under a Header the kicker sits right below the tag (salad_back u015/u057/u075/u132 route maps, u106
    comparison: "Q2" stacked on "02 Q2"), on a hero card it is a second pill. One finding per component, the beats
    listed (data['beats']): the fix is the card's label, so it is reported, not re-planned."""
    st = plan.get("stage") or {}
    fps = plan.get("fps", 30)
    chapters = sorted(st.get("chapters") or [], key=lambda c: c.get("start_frame", 0))
    labels = {_norm_label(c.get("label")) for c in chapters if c.get("label")}
    beats = plan.get("beats") or []
    by: dict[str, list[tuple[dict, str, str]]] = {}
    for i, b in enumerate(beats):
        comp = comp_of(b)
        props = (b.get("graphic") or {}).get("props") or {}
        hit = next((k for k in LABEL_PROPS if (comp, k) not in NOT_DRAWN and isinstance(props.get(k), str)
                    and _norm_label(props[k]) in labels), None)
        if hit is None or not _tag_shown(plan, beats, i):
            continue
        by.setdefault(comp, []).append((b, hit, props[hit]))
    out = []
    for comp, hits in by.items():
        b0, key, val = hits[0]
        header = comp in HEADER_KICKER
        where = "its kicker sits under the stage's chapter tag" if header else f"its {key} repeats the stage's chapter tag"
        out.append(Finding("chapter_tag_twice", round(b0["start_frame"] / fps, 2),
                           f"{len(hits)} {comp} card(s) show the chapter label twice: {where} ('{val}'; "
                           f"{', '.join(h[0]['id'] for h in hits[:6])}{'...' if len(hits) > 6 else ''})",
                           f"drop the {key} or give it the card's own words; the chapter tag already names the chapter",
                           "major" if header else "minor", b0["id"],
                           {"beats": [h[0]["id"] for h in hits], "component": comp, "prop": key}))
    return out


# ------------------------------------------------------------------------------------------ one finding per root cause

_AFTER = re.compile(r"is a second (\S+) straight after (\S+)")
_ACT = re.compile(r"text-only card #\d+ in act (\d+) .*at most (\d+) per act")
FOLD_MIN = 3   # this many findings of one root cause read as one summary


def _key(f: Finding) -> tuple[str, str] | None:
    if f.check == "back_to_back":
        m = _AFTER.search(f.detail)
        return ("back_to_back", m.group(1)) if m else None
    if f.check == "hero_spacing":
        return ("hero_spacing", "text_card" if _ACT.search(f.detail) else "hero_field")
    return None


def _runs(fs: list[Finding]) -> list[list[str]]:
    """Chains of back-to-back findings: [head, b1, b2, ...] where each b follows the one before it."""
    runs: list[list[str]] = []
    for f in sorted(fs, key=lambda x: x.at):
        a = _AFTER.search(f.detail).group(2)
        if runs and runs[-1][-1] == a:
            runs[-1].append(f.beat)
        else:
            runs.append([a, f.beat])
    return runs


def fold_root_causes(found: list[Finding], min_n: int = FOLD_MIN) -> list[Finding]:
    """back_to_back and hero_spacing say one thing many times (salad_back: 78 + 92 findings for one plan that sets
    105 type cards in a row). Each root cause (back_to_back per component; hero_spacing's text-only cards per act, and
    its accent-field spacing) becomes one summary that names the worst offenders. Nothing is lost: data['beats'] has
    every beat (worst first) and data['items'] every original finding, which `unfold` restores one per beat for the
    shot planner's repair (studio/planner/repair.py reads one beat id per send-back)."""
    groups: dict[tuple[str, str], list[Finding]] = {}
    for f in found:
        k = _key(f)
        if k is not None:
            groups.setdefault(k, []).append(f)
    folded = {id(f) for k, fs in groups.items() if len(fs) >= min_n for f in fs}
    out = [f for f in found if id(f) not in folded]
    for (check, what), fs in groups.items():
        if len(fs) < min_n:
            continue
        fs = sorted(fs, key=lambda x: x.at)
        if check == "back_to_back":
            runs = sorted(_runs(fs), key=lambda r: -len(r))
            worst = [f"{r[0]}-{r[-1]} ({len(r)} in a row)" for r in runs[:4]]
            order = [b for r in runs for b in r[1:]]
            detail = (f"{len(fs)} {what} shots straight after another {what}, in {len(runs)} run(s); longest: "
                      + ", ".join(worst))
            fix = f"break the {what} runs: cut to a picture, a document or another drawing between them (longest first)"
            data = {"runs": [[r[0], r[-1], len(r)] for r in runs]}
        elif what == "text_card":
            acts: dict[str, list[Finding]] = {}
            cap = "1"
            for f in fs:
                m = _ACT.search(f.detail)
                acts.setdefault(m.group(1), []).append(f)
                cap = m.group(2)
            ranked = sorted(acts.items(), key=lambda kv: -len(kv[1]))
            order = [f.beat for _, a in ranked for f in a]
            detail = (f"{len(fs)} text-only cards over the cap of {cap} per act; worst: "
                      + ", ".join(f"act {a} {len(x) + int(cap)} cards ({x[0].beat}-{x[-1].beat})" for a, x in ranked[:4]))
            fix = "give the words an object (a ledger entry, a document, a picture) or cut them, busiest act first"
            data = {"acts": {a: [f.beat for f in x] for a, x in ranked}}
        else:
            order = [f.beat for f in fs]
            detail = (f"{len(fs)} accent-field hero cards closer than the spacing to the one before ("
                      + ", ".join(order[:6]) + ("..." if len(order) > 6 else "") + ")")
            fix = fs[0].fix
            data = {}
        sev = min((f.severity for f in fs), key=lambda x: SEVERITY_RANK.get(x, 3))
        at = next(f.at for f in fs if f.beat == order[0])
        out.append(Finding(check, at, detail, fix, sev, order[0],
                           {**data, "folded": len(fs), "beats": order, "root": what,
                            "items": [[f.beat, f.at, f.detail, f.fix, f.severity] for f in fs]}))
    return sorted(out, key=lambda f: (SEVERITY_RANK.get(f.severity, 3), f.at))


def unfold(found: list[Finding]) -> list[Finding]:
    """The per-beat findings behind each summary of fold_root_causes (for routing to the shot planner)."""
    out = []
    for f in found:
        items = f.data.get("items") if f.data.get("folded") else None
        if not items:
            out.append(f)
            continue
        out += [Finding(f.check, at, detail, fix, sev, beat) for beat, at, detail, fix, sev in items]
    return out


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
    found += chapter_tag_twice(plan)
    print(render_text(fold_root_causes(found), stats))
    if a.json:
        a.json.write_text(json.dumps({"stats": stats, "findings": [f.as_dict() for f in found]}, indent=1, default=str))
    return 1 if blocked(found, a.block_on or R.get("block_on", "major")) else 0


if __name__ == "__main__":
    sys.exit(main())
