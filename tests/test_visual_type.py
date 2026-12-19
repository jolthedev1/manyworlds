"""Visual rules for display type, from a frame-by-frame review of the salad-oil film (runs/salad_back).

Line breaks (renderer/src/kit/stage/linebreak.ts) run for real under node; the layout fixes are pinned by the
renderer source, like tests/test_stage.py."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "renderer" / "src" / "kit"
ESBUILD = ROOT / "renderer" / "node_modules" / ".bin" / "esbuild"

# cards the film set with a line ending on an article or preposition (SpotType cut them by word count)
BROKEN = ["THE CASH A POSITION DEMANDS", "HOW MUCH A FIRM OWES", "PASSES RECEIPTS ON TO BANKS",
          "ONE DAY OF THE WEEK", "INVENTORY OF THE OIL TANKS", "MORE THAN THE TANKS HELD", "ALLIED CRUDE, AN OIL REFINER",
          "OIL LEFT IN THE TANKS", "THE GAP IN TWO LINES", "POST IT AS MARGIN", "A FRIDAY IN BAYONNE",
          "ACCOUNTS AT A SUSPENDED FIRM", "AMONG THE FORGED", "A LOSS THAT SIZE", "THOSE ARE THE STRANGERS"]


def _split(texts: list[str], k: int, tmp_path: Path) -> list[list[str]]:
    if not ESBUILD.exists() or not shutil.which("node"):
        pytest.skip("renderer toolchain not installed")
    out = tmp_path / "lb.mjs"
    subprocess.run([str(ESBUILD), str(KIT / "stage" / "linebreak.ts"), "--format=esm", f"--outfile={out}"],
                   check=True, capture_output=True)
    # glyph widths: Archivo-Black-like caps, narrow I and space, wide M/W
    js = (f"import {{breakInto, leaningEnds}} from {json.dumps(str(out))};\n"
          "const w = (s) => [...s].reduce((a, c) => a + (c === ' ' ? 0.3 : 'IJ,.\\''.includes(c) ? 0.35 : 'MW'.includes(c) ? 1.0 : 0.72), 0);\n"
          f"const texts = {json.dumps(texts)};\n"
          f"console.log(JSON.stringify(texts.map((t) => breakInto(t, {k}, w))));\n")
    run = tmp_path / "run.mjs"
    run.write_text(js)
    return json.loads(subprocess.run(["node", str(run)], check=True, capture_output=True, text=True).stdout)


def test_no_display_line_ends_on_a_leaning_word(tmp_path):
    lines = _split(BROKEN, 2, tmp_path)
    leaning = {"a", "an", "the", "of", "in", "on", "to", "at", "as"}
    for text, ls in zip(BROKEN, lines):
        assert " ".join(ls) == text and len(ls) == 2
        assert ls[0].split()[-1].lower().strip(",") not in leaning, (text, ls)
    got = dict(zip(BROKEN, lines))
    assert got["THE CASH A POSITION DEMANDS"] == ["THE CASH", "A POSITION DEMANDS"]
    assert got["PASSES RECEIPTS ON TO BANKS"] == ["PASSES RECEIPTS", "ON TO BANKS"]


def test_balanced_splits_without_leaning_words_stay_balanced(tmp_path):
    ok = ["WAREHOUSE RECEIPTS AGAINST THE TANKS", "HAUPT ADVANCES HUGE SUMS", "THE EXCHANGE ISSUED NONE"]
    got = _split(ok, 2, tmp_path)
    assert got[1] == ["HAUPT ADVANCES", "HUGE SUMS"] and got[2] == ["THE EXCHANGE", "ISSUED NONE"]
    three = _split(["HE SAID THE OIL WAS IN THE TANKS AT BAYONNE"], 3, tmp_path)[0]
    assert len(three) == 3 and not any(l.split()[-1] in ("THE", "IN", "AT") for l in three[:-1])


def test_no_orphaned_last_word_and_names_kept_whole(tmp_path):
    texts = ["HELD BY IRA HAUPT", "OWNED BY AMERICAN EXPRESS", "LENDING ON ALLIED'S RECEIPTS",
             "AMERICAN EXPRESS HAD A BILL", "ONE MEMBER FIRM, IRA HAUPT", "SUBSIDIARIES HAD ISSUED SOME",
             "ALLIED CRUDE, AN OIL REFINER", "MORE THAN THE TANKS HELD", "LEFT WITH THE HOLE"]
    got = dict(zip(texts, _split(texts, 2, tmp_path)))
    # was "HELD BY IRA / HAUPT", "OWNED BY AMERICAN / EXPRESS", "LENDING ON ALLIED'S / RECEIPTS": a lone last word
    # under three, and a name cut in two
    assert got["HELD BY IRA HAUPT"][-1].endswith("IRA HAUPT")
    assert got["OWNED BY AMERICAN EXPRESS"][-1].endswith("AMERICAN EXPRESS")
    assert got["LENDING ON ALLIED'S RECEIPTS"] == ["LENDING", "ON ALLIED'S RECEIPTS"]
    assert got["AMERICAN EXPRESS HAD A BILL"] == ["AMERICAN EXPRESS", "HAD A BILL"]   # never ".. HAD / A BILL"
    assert got["ONE MEMBER FIRM, IRA HAUPT"] == ["ONE MEMBER FIRM,", "IRA HAUPT"]     # the comma closes the phrase
    for t, ls in got.items():
        assert not (len(ls[-1].split()) == 1 and len(ls[0].split()) >= 3), (t, ls)
        assert ls[0].split()[-1].lower() not in {"a", "an", "the", "of", "in", "on", "to", "at", "with", "than"}, (t, ls)


def test_a_coordinated_pair_is_not_cut_after_its_first_word(tmp_path):
    # was "VALID / AND FORGED RECEIPTS": the lone adjective reads as a fragment
    got = _split(["VALID AND FORGED RECEIPTS", "BANKS OR BROKERS"], 2, tmp_path)
    assert got[0][0] != "VALID" and got[1][0] != "BANKS", got


def _src(rel: str) -> str:
    return (KIT / rel).read_text()


def test_type_cards_are_drawn_on_the_cut_frame_and_break_like_the_phrase():
    s = _src("worlds/compositions.tsx")
    body = s[s.index("export const SpotType"):s.index("export const LedgerEntries")]
    floor = float(re.search(r"SPOT_TYPE_FLOOR = ([0-9.]+)", s).group(1))
    assert floor >= 0.4 and "SPOT_TYPE_FLOOR + (1 - SPOT_TYPE_FLOOR)" in body
    assert "breakPhrase(" in body and "words.slice(i * per" not in body  # breakPhrase: breakInto, one line fewer when a word would stand alone
    h = _src("stage/HeroNumber.tsx")
    assert "breakInto(text, 2" in h


def test_bleed_figure_never_crosses_the_caption_band():
    s = _src("worlds/compositions.tsx")
    base = float(re.search(r"SPOT_BLEED_BASELINE = ([0-9.]+)", s).group(1))
    assert base <= 880  # caption boxes start at ~y 900 on a 1080 frame
    body = s[s.index("export const SpotBleed"):s.index("export const SpotSplit")]
    assert "bottom: -0.22" not in body and "SPOT_BLEED_BASELINE - " in body


def test_unit_grid_keeps_its_label_off_the_cells():
    s = _src("stage/NumberMoves.tsx")
    assert int(re.search(r"GRID_LABEL_BAND = (\d+)", s).group(1)) >= 70
    assert "- labelBand" in s


def test_edge_text_survives_the_push_in_and_clears_the_chapter_tag():
    p = _src("stage/parts.tsx")
    slug = re.search(r"SOURCE_SLUG = \{left: (\d+), bottom: (\d+), size: (\d+)\}", p)
    assert int(slug.group(1)) >= 90 and int(slug.group(3)) >= 18
    for f in ("stage/HeroNumber.tsx", "stage/NumberMoves.tsx"):
        assert "left: 40 * u, bottom: 30 * u" not in _src(f)
    assert int(re.search(r"HEADER = \{left: \d+, top: (\d+)", _src("Header.tsx")).group(1)) >= 96


def test_chapter_tag_takes_the_field_tone_when_the_ground_is_the_accent():
    c = _src("stage/Chrome.tsx")
    assert "worldPalette(world).ground" in c and "colourDistance(ground, st.accent) < TAG_GROUND_MIN" in c
