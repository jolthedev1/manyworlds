"""The comparison's two bars keep their true ratio on every frame, and are on screen from the cut.

salad_back u106 ($82M receipts issued vs $39M forged): each bar grew on its own count window, so the $39M bar (its
`land` at frame 3) was full while the $82M bar was still growing: for ~15 frames $82M drew shorter than $39M. The
$82M figure rode the growing edge, so on the cut frame it hung off the left of the frame as a stray "M"."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "renderer/src/kit/Comparison.tsx"
ESBUILD = ROOT / "renderer/node_modules/.bin/esbuild"


@pytest.mark.skipif(not shutil.which("node") or not ESBUILD.exists(), reason="needs node and the renderer's node_modules")
def test_bars_share_one_growth_clock(tmp_path):
    entry = tmp_path / "entry.ts"
    entry.write_text(f"import {{barGrowth}} from {json.dumps(str(SRC.with_suffix('')))};\n"
                     "const f = [0, 1, 2, 3, 5, 8, 12, 20, 40, 80];\n"
                     "console.log(JSON.stringify({synced: f.map((x) => barGrowth(x, [undefined, 3], 40)),"
                     " none: f.map((x) => barGrowth(x, [undefined, undefined], 40))}));\n")
    out = tmp_path / "e.cjs"
    subprocess.run([str(ESBUILD), str(entry), "--bundle", "--platform=node", "--format=cjs", "--log-level=error",
                    f"--outfile={out}"], check=True, cwd=ROOT / "renderer")
    r = json.loads(subprocess.run(["node", str(out)], check=True, capture_output=True, text=True).stdout)
    for g in r.values():
        assert g[0] >= 0.3                              # drawn on the cut frame
        assert g == sorted(g) and g[-1] == 1            # grows, and finishes
    assert r["synced"][5] == 1                          # done by the first spoken figure (>= 8 frames)
    src = SRC.read_text()
    rc = src[src.index("const RatioComparison"):]
    # one clock for both bars: the bar width and the outside figure follow `grow`, never a side's own count `t`
    assert "width: W * grow * u" in rc and "W * t" not in rc
    # an inside figure is anchored where its bar ends, not on the growing edge
    assert "right: (1920 - (L + W) + 34) * u" in rc
