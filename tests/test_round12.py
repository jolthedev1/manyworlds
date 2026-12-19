"""Round 12: a figure carried into a different figure cuts instead of cross-dissolving (ep02 u046, u066), and the
probe catches two different texts dissolving over each other mid-transition (`text_dissolve`)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from studio.editorial.geometry_qc import dissolve_findings, sample_frames

ROOT = Path(__file__).resolve().parents[1]
MOTION = ROOT / "renderer" / "src" / "motion"
ESBUILD = ROOT / "renderer" / "node_modules" / ".bin" / "esbuild"
FX = json.loads((ROOT / "tests" / "fixtures" / "dissolve_r12.json").read_text())
needs_node = pytest.mark.skipif(not shutil.which("node") or not ESBUILD.exists(), reason="needs node + esbuild")


def _carry_cuts(tmp_path, cases):
    entry = tmp_path / "entry.ts"
    entry.write_text(f"import {{carryCuts}} from {json.dumps(str(MOTION / 'carry'))};\n"
                     f"const cases = {json.dumps(cases)};\n"
                     "console.log(JSON.stringify(cases.map(([p, b]: any) => carryCuts(p, b))));\n")
    out = tmp_path / "e.cjs"
    subprocess.run([str(ESBUILD), str(entry), "--bundle", "--platform=node", "--format=cjs", "--log-level=error",
                    f"--outfile={out}"], check=True, cwd=ROOT / "renderer")
    return json.loads(subprocess.run(["node", str(out)], check=True, capture_output=True, text=True).stdout)


def _hero(value, **props):
    return {"id": "x", "kind": "graphic", "start_frame": 0, "duration_frames": 90,
            "graphic": {"component": "hero_number", "props": {"value": value, "decimals": 0, **props}}}


FIG = {"source": "figure", "target": "figure", "reveal": "auto"}


@needs_node
def test_a_figure_carried_into_a_different_figure_cuts(tmp_path):
    u045 = _hero(356000.0, prefix="$")
    u046 = {**_hero(38000000.0, sub="miles"), "carry": FIG}
    same = {**_hero(356000.0, prefix="$", sub="again"), "carry": FIG}
    unit = {**_hero(356000.0), "carry": FIG}                     # same digits, the dollar sign dropped
    slot = {**_hero(38000000.0), "carry": {"source": "ledger.total", "target": "ledger.total", "reveal": "auto"}}
    plain = _hero(38000000.0)
    assert _carry_cuts(tmp_path, [[u045, u046], [u045, same], [u045, unit], [u045, slot], [u045, plain],
                                  [None, u046]]) == [True, False, True, False, False, False]


@pytest.mark.parametrize("bid", ["u046", "u066"])
def test_figure_dissolve_is_flagged_before_and_gone_after(bid):
    beat = FX["beats"][bid]
    before = [f for fr, g in FX["before"][bid].items() for f in dissolve_findings(beat, g, int(fr), fps=30)]
    after = [f for fr, g in FX["after"][bid].items() for f in dissolve_findings(beat, g, int(fr), fps=30)]
    assert before and all(f.check == "text_dissolve" and f.severity == "major" for f in before)
    assert after == []


def test_dissolve_needs_a_transition_and_a_part_faded_pair():
    beat = FX["beats"]["u046"]
    g = FX["before"]["u046"]["6340"]
    assert dissolve_findings(beat, g, 6340, fps=30)
    cut = {k: v for k, v in beat.items() if k != "carry"}           # a hard cut: the frames are the new scene's own
    assert dissolve_findings(cut, g, 6340, fps=30) == []
    assert dissolve_findings(beat, g, 6340 + 40, fps=30) == []      # long after the cut: text_overlap's to judge
    opaque = {"texts": [{**t, "opacity": 1} for t in g["texts"]]}
    assert dissolve_findings(beat, opaque, 6340, fps=30) == []
    echo = {"texts": [{**t, "text": "38,000,000"} if t["text"] == "$356,000" else t for t in g["texts"]]}
    assert dissolve_findings(beat, echo, 6340, fps=30) == []          # a number over its own echo


def test_transition_beats_are_sampled_mid_transition():
    beats = [{"id": "a", "kind": "graphic", "start_frame": 0, "duration_frames": 60,
              "graphic": {"component": "hero_number", "props": {"value": 1}}},
             {"id": "b", "kind": "graphic", "start_frame": 60, "duration_frames": 60, "carry": FIG,
              "graphic": {"component": "hero_number", "props": {"value": 2}}}]
    fr = sample_frames({"fps": 30, "width": 1920, "height": 1080, "beats": beats})
    assert fr.get(63) == "b" and fr.get(70) == "b"
    assert 3 not in fr and 10 not in fr
