"""Kit fixes from the deskC review (wave 3).

- Case file tabs never truncate with an ellipsis ("FOOD-OIL CHECKING…", "IN RE IRA HAUPT &…"): a name that does not
  fit one line takes two or three balanced lines, every word kept.
- The name wall on a sheet (the Desk's page) runs its rows through the layout band, inside the paper.
- The money pipe's valuables ("Premier") sit in the offshore box, drawn over its plate (they were under its fill).
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "renderer/src/kit"
ESBUILD = ROOT / "renderer/node_modules/.bin/esbuild"
needs_node = pytest.mark.skipif(not shutil.which("node") or not ESBUILD.exists(),
                                reason="needs node and the renderer's node_modules")


def _run(tmp_path, rel, expr):
    entry = tmp_path / "entry.ts"
    entry.write_text(f"import * as M from {json.dumps(str(KIT / rel))};\nconsole.log(JSON.stringify({expr}));\n")
    out = tmp_path / "e.cjs"
    subprocess.run([str(ESBUILD), str(entry), "--bundle", "--platform=node", "--format=cjs", "--log-level=error",
                    f"--outfile={out}"], check=True, cwd=ROOT / "renderer")
    return json.loads(subprocess.run(["node", str(out)], check=True, capture_output=True, text=True).stdout)


NAMES = ["New York Times", "Food-Oil Checking Described as Weak", "The New Yorker", "In Re Ira Haupt & Company",
         "The Vanishing Salad Oil: A $100 Million Mystery", "Seligson case", "Vanishing Salad Oil"]


@needs_node
def test_case_file_tabs_never_truncate(tmp_path):
    # six tabs across the drawer: 234 px of room each, 70 px of height (the u009 case)
    w = "(t: string, s: number) => t.length * s * 0.72 + 0.1 * s * t.length"
    r = _run(tmp_path, "stage/CaseFile", f"{json.dumps(NAMES)}.map((tab) => M.fitTabName({{tab, year: ''}}, 216, 70, {w}))")
    for name, fit in zip(NAMES, r):
        assert "\u2026" not in fit["text"] and "..." not in fit["text"], fit
        assert fit["text"].replace("\n", " ") == name  # every word, in order
        lines = fit["text"].split("\n")
        assert len(lines) <= 3 and len(lines) * fit["size"] * 1.05 <= 70 + 1e-6
        assert fit["size"] >= 14, fit  # readable


def test_name_wall_confined_on_a_sheet_and_money_pipe_contents_over_the_box():
    nw = (KIT / "stage/NameWall.tsx").read_text()
    assert "useGroundBox()" in nw and "clipPath: band" in nw and 'data-marquee="1"' in nw
    mp = (KIT / "stage/MoneyPipe.tsx").read_text()
    assert mp.index("<Valuables") > mp.index("S3: the offshore box")
