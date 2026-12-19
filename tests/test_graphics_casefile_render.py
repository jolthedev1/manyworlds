"""The case file's claim on screen: the fact sheet's paraphrase is upright; only words inside quotation marks in
the fact (verbatim from the source) are set in italic."""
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


def _run(tmp_path, rel: str, expr: str):
    entry = tmp_path / "entry.ts"
    entry.write_text(f"import * as M from {json.dumps(str((KIT / rel).with_suffix('')))};\n"
                     f"console.log(JSON.stringify({expr}));\n")
    out = tmp_path / "e.cjs"
    subprocess.run([str(ESBUILD), str(entry), "--bundle", "--platform=node", "--format=cjs", "--log-level=error",
                    f"--outfile={out}"], check=True, cwd=ROOT / "renderer")
    return json.loads(subprocess.run(["node", str(out)], check=True, capture_output=True, text=True).stdout)


@needs_node
def test_only_quoted_words_are_italic(tmp_path):
    claims = ['In the scandal, there were "$136,000,000 in valid and forged warehouse receipts" in circulation.',
              "Anthony DeAngelis was indicted by a federal grand jury in Newark.",
              "They had issued \u201csome $82 million in warehouse receipts.\u201d"]
    r = _run(tmp_path, "stage/CaseFile.tsx", f"{json.dumps(claims)}.map((c) => M.claimWords(c))")
    quoted = [[w["w"] for w in ws if w["quoted"]] for ws in r]
    assert quoted[0] == ['"$136,000,000', "in", "valid", "and", "forged", "warehouse", 'receipts"']
    assert quoted[1] == []
    assert quoted[2] == ["\u201csome", "$82", "million", "in", "warehouse", "receipts.\u201d"]


def test_the_claim_is_not_italic_by_default():
    s = (KIT / "stage/CaseFile.tsx").read_text()
    assert "fontStyle: c.quoted ? 'italic' : 'normal'" in s
    assert "fontStyle: 'italic', fontWeight: 500" not in s
