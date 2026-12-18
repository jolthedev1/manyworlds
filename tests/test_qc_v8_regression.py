"""Regression against the ep01 v8 cut: the new checks must find the violations the visual audit
(docs/audit/VISUAL_AUDIT.md) and the v8 review (out/ep01/v8_platform_issues.md) found by eye.

The v8 plan and words live in the session scratch (not in git); the review render is out/ep01/. Each test skips when
its input is not on disk. Point LINE_ITEM_V8_DIR at another copy of the plan directory to run them elsewhere."""
from __future__ import annotations

import json
import os
import shutil
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
V8 = Path(os.environ.get("LINE_ITEM_V8_DIR", "/tmp/claude-0/s/999178746562/scratchpad/ep01_v8"))
PLAN, WORDS = V8 / "plan.json", V8 / "words.json"
REVIEW = ROOT / "out" / "ep01" / "ep01_v8_review_720p.mp4"

needs_plan = pytest.mark.skipif(not (PLAN.exists() and WORDS.exists()), reason="ep01 v8 plan not on disk")


@pytest.fixture(scope="module")
def plan():
    return json.loads(PLAN.read_text())


@pytest.fixture(scope="module")
def plan_findings(plan):
    from studio.editorial.cut_qc import load_sidecars, load_words
    from studio.editorial.plan_lint import lint
    return lint(plan, load_words(WORDS), load_sidecars(plan["beats"], V8 / "public"))


@needs_plan
def test_v8_variety_lint_finds_the_audit_violations(plan_findings):
    found, stats = plan_findings
    by = Counter(f.check for f in found)
    # audit §3.1: back-to-back same component without a carry 10; same on-screen text shown again 4
    assert by["back_to_back"] == 10
    assert {f.beat for f in found if f.check == "text_repeat"} == {"s24b", "s48", "s60", "s79"}
    # holds over cap (23 in the audit's simpler per-beat count)
    assert by["hold_cap"] + by["change_cadence"] >= 23
    # no real picture 4:00-5:00; moving footage 5% of the runtime; static cameras
    gaps = [f for f in found if f.check == "variety_gap" and f.data.get("what") == "real picture"]
    assert any(g.data["span"][0] <= 240 and g.data["span"][1] >= 300 for g in gaps)
    assert any(f.check == "variety_gap" and f.data.get("what") == "footage share" for f in found)
    assert by["camera_ratio"] == 1 and stats["cameras"] == {"static": 85}
    # hero-card inflation and the doc run at 5:54-6:16
    assert by["hero_spacing"] >= 5
    assert {"s59", "s60", "s61"} <= {f.beat for f in found if f.check == "back_to_back"}
    # the shares the audit measured: diagram 30%, document 24%
    assert stats["family_share"]["mechanism"] == pytest.approx(0.30, abs=0.02)
    assert stats["family_share"]["evidence"] == pytest.approx(0.24, abs=0.02)


@needs_plan
def test_v8_sync_and_palette_lint(plan_findings):
    found, _ = plan_findings
    spoil = {f.beat for f in found if f.check == "figure_spoiler"}
    assert {"s19", "s22"} <= spoil  # "4 MONTHS" ghosted ~6 s, "+80%" ~5 s (C3)
    assert any(f.check == "term_sync" and f.beat == "s64" for f in found)  # Amex bar after "cash from American Express"
    two = [f for f in found if f.check == "two_accents"]
    assert two and two[0].data["palette_accent"] == "#E0532F"


@needs_plan
def test_v8_plan_lint_cli_blocks(capsys):
    from studio.editorial.plan_lint import main
    assert main([str(PLAN), "--words", str(WORDS)]) == 1
    assert "back_to_back" in capsys.readouterr().out


@pytest.mark.skipif(not (PLAN.exists() and REVIEW.exists()), reason="ep01 v8 review render not on disk")
def test_v8_pixel_checks(plan):
    from studio.editorial.pixel_qc import check_pixels
    found, stats = check_pixels(plan, REVIEW)
    by = Counter(f.check for f in found)
    # D1: "for half the frames, three quarters of the picture is empty navy"
    cut = [f for f in found if f.check == "darkspace" and not f.beat]
    assert cut and cut[0].data["share_low"] > 0.4
    assert {"s07", "s13", "s17", "s33", "s54", "s74", "s80"} <= {f.beat for f in found if f.check == "darkspace"}
    # M1 fires in the monotonous middle (audit: 2:00-2:30, 3:30-4:00 among others)
    assert {120, 210} <= {round(f.at) for f in found if f.check == "monotony_window"}
    # D3: held text cards and a diagram that does not change
    assert {"s17", "s80"} <= {f.beat for f in found if f.check == "static_hold"}
    assert by["change_cadence"] >= 2
    # V3: consecutive pipe shots that look the same
    assert by["diagram_no_change"] >= 1
    # T4: the vermilion caption word on coded beats
    pal = [f for f in found if f.check == "palette_pixels"]
    assert pal and pal[0].severity == "major" and 35 < pal[0].data["hue"] < 50


@pytest.mark.skipif(not (PLAN.exists() and shutil.which("node") and (ROOT / "renderer" / "node_modules").exists()),
                    reason="renderer or v8 plan not available")
def test_v8_layout_probe_measures_every_component(plan, tmp_path):
    from studio.editorial.cut_qc import load_words
    from studio.editorial.layout_qc import layout_findings, run_probe, settled_frame
    beats = {b["id"]: b for b in plan["beats"]}
    frames = [settled_frame(beats[i], plan["fps"]) for i in ("s23", "s10")]
    side = run_probe(PLAN, tmp_path / "layout.json", public=V8 / "public", frames=frames, timeout=600)
    assert not side.get("errors") and len(side["frames"]) == 2
    found = layout_findings(plan, side, load_words(WORDS))
    # money_pipe labels are 24-30 px: the 32 px rule now applies to it, not only to spine_diagram
    assert any(f.check == "type_floor" and f.beat == "s23" for f in found)
    # the retypeset quote (~47 px) does not outrank the 52 px caption
    assert any(f.check == "type_hierarchy" and f.beat == "s10" for f in found)
