"""Round 10: the type card's house treatments (renderer/src/kit/stage/TypeCard.tsx, studio/planner/typecards.py).

The ~60 type cards left in ep02 and salad_back all shared one look (display caps on the ground). A card now takes a
treatment by what its line does: a question or a turn is set in serif italic (turn), an outcome is stamped on the
story's paper (stamp), a statement is typed on it (typed), a name stays the display slab. Never three of one in a
row; the words are always the line's own. The component's geometry keeps every letter inside the type-safe box.
"""
import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from studio.planner.typecards import TYPE_RUN, assign_treatments, is_clause, is_outcome, role_of, treat

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "renderer/src/kit/stage/TypeCard.tsx"
ESBUILD = ROOT / "renderer/node_modules/.bin/esbuild"
needs_node = pytest.mark.skipif(not shutil.which("node") or not ESBUILD.exists(),
                                reason="needs node and the renderer's node_modules")


def test_a_card_takes_its_treatment_from_what_its_line_does():
    assert role_of("WHY SELL FOREVER", "So why would an airline sell forever?") == "question"
    assert role_of("SUSPENDED", "The exchange suspended the firm.") == "consequence"
    assert role_of("HE STOPPED", "And then, one day, he stopped.") != "consequence"      # a sentence (round 11)
    assert role_of("A SUSPENDED FIRM", "Haupt's customers were holding accounts at a suspended firm.") == "name"
    assert role_of("IT THREATENS AN ORDERLY MARKET", "It threatens an orderly market.") == "statement"
    assert role_of("AN AMERICAN EMPLOYEE HANDED HIM A LETTER", "x") == "statement"
    assert role_of("THE HOLE", "That was the hole.") == "name"
    assert role_of("HAUPT'S CUSTOMERS", "x") == "name"
    assert not is_outcome("THE HUNDRED") and not is_outcome("A VERY LONG PHRASE THAT ENDED")   # too long for a stamp
    assert not is_clause("THE FRIDAY COUNT") and is_clause("HE DIDN'T HAVE A TICKET")


def test_turn_and_typed_carry_the_lines_own_words_in_its_own_case():
    t, extra = treat("WHY SELL FOREVER", "Nobody asked. So why would an airline sell forever?", [])
    assert t == "turn" and extra["line"] == "So why would an airline sell forever?"
    t, extra = treat("IT COULDN'T PRICE ITS WAY OUT", "By then it couldn't price its way out.", [])
    assert t == "typed" and extra["line"] == "It couldn't price its way out"
    t, extra = treat("THE HOLE", "That was the hole.", [])
    assert t == "slab" and extra == {}


def test_never_three_of_one_treatment_in_a_row():
    shots = [NS(component="hero_number", unit=f"u{i}", props={"text": txt, "tone": "ink"})
             for i, txt in enumerate(["THE HOLE", "THE FRIDAY COUNT", "HAUPT'S CUSTOMERS", "A FRIDAY IN BAYONNE",
                                      "AMERICAN EXPRESS", "THE AMERICAN EXPRESS SIDE"])]
    shots.insert(2, NS(component="hero_number", unit="ux", props={"value": 4, "prefix": "$"}))   # a figure: no treatment
    units = [NS(id=s.unit, display=str(s.props.get("text", "")).lower(), text="") for s in shots]
    got = assign_treatments(shots, units)
    assert len(got) == 6 and "treatment" not in shots[2].props
    assert all(len(set(got[i:i + TYPE_RUN])) > 1 for i in range(len(got) - TYPE_RUN + 1)), got
    assert all(s.props["treatment"] in ("slab", "typed", "turn", "stamp") for s in shots if "text" in s.props)


def test_the_schema_takes_a_treatment_on_a_word_card_only():
    from pydantic import ValidationError
    from studio.schemas.graphics import HeroNumberProps
    HeroNumberProps.model_validate({"text": "HE STOPPED", "treatment": "stamp"})
    HeroNumberProps.model_validate({"text": "WHY", "treatment": "turn", "line": "So why would an airline sell forever?"})
    with pytest.raises(ValidationError):
        HeroNumberProps.model_validate({"value": 4, "treatment": "stamp"})
    with pytest.raises(ValidationError):
        HeroNumberProps.model_validate({"text": "X", "treatment": "neon"})


def test_a_treatment_is_dressing_to_the_repeat_lint():
    from studio.editorial.plan_lint import DRESS_PROPS
    assert "treatment" in DRESS_PROPS and "line" in DRESS_PROPS


def _run(tmp_path, expr: str):
    entry = tmp_path / "entry.ts"
    entry.write_text(f"import * as M from {json.dumps(str(SRC.with_suffix('')))};\n"
                     f"console.log(JSON.stringify({expr}));\n")
    out = tmp_path / "e.cjs"
    subprocess.run([str(ESBUILD), str(entry), "--bundle", "--platform=node", "--format=cjs", "--log-level=error",
                    f"--outfile={out}"], check=True, cwd=ROOT / "renderer")
    return json.loads(subprocess.run(["node", str(out)], check=True, capture_output=True, text=True).stdout)


@needs_node
def test_every_treatment_keeps_its_type_inside_the_safe_box(tmp_path):
    words = ["A SUSPENDED FIRM", "HE STOPPED", "The written contract was the whole deal",
             "So why would an airline sell a man forever?", "Everything, then, rests on the receipts"]
    r = _run(tmp_path, "(() => { const out = []; for (const b of [840, 970]) for (const w of " + json.dumps(words) + ") {"
             " const ty = M.typeLayout(w, 'DM Mono', {maxW: M.TYPED.sheetW - 2 * M.TYPED.padX, maxH: b - M.TYPE_SAFE.top"
             "   - M.TYPED.padTop - M.TYPED.padBottom, max: M.TYPED.max, most: M.TYPED.most, lead: M.TYPED.lead});"
             " const sheet = M.typedSheet(ty.lines.length, ty.size, b);"
             " const tu = M.typeLayout(w, 'Playfair Display', {maxW: 1600, maxH: b - 200, max: M.TURN.max, most: M.TURN.most,"
             "   lead: M.TURN.lead, italic: true});"
             " const ss = M.stampSheet(b); const st = M.typeLayout(w.toUpperCase(), 'Archivo Black', {maxW: 900, maxH: 400,"
             "   max: M.STAMP.max, most: M.STAMP.most, lead: M.STAMP.lead});"
             " out.push({b, w, ty, sheet, tu, ss, st}); } return out; })()")
    for x in r:
        b, sheet = x["b"], x["sheet"]
        assert 160 <= sheet["x0"] and sheet["x1"] <= 1760 and sheet["y0"] >= 110 and sheet["y1"] <= b, x
        assert x["ty"]["size"] >= 40 and len(x["ty"]["lines"]) <= 3, x          # typed reads at phone size
        assert x["tu"]["size"] * len(x["tu"]["lines"]) * 1.1 <= b - 200 + 1, x  # turn fits its band
        assert x["ss"]["y1"] <= min(1010, b + 40) and x["ss"]["x0"] >= 160, x
        assert len(x["st"]["lines"]) <= 2, x


@needs_node
def test_typed_words_are_on_the_cut_and_complete_quickly(tmp_path):
    r = _run(tmp_path, "({floor: M.TYPE_CUT_FLOOR, a: M.typedCount(0, 40), b: M.typedCount(M.TYPED_DONE, 40), c: M.typedCount(500, 40)})")
    assert r["floor"] >= 0.4 and r["a"] == 0 and r["b"] == 40 and r["c"] == 40


def test_the_spotlights_type_card_hands_other_treatments_to_the_type_card():
    src = (ROOT / "renderer/src/kit/worlds/compositions.tsx").read_text()
    assert "cp.props?.treatment && cp.props.treatment !== 'slab' ? <TypeCard" in src
    hero = (ROOT / "renderer/src/kit/stage/HeroNumber.tsx").read_text()
    assert "props.treatment !== 'slab'" in hero and "<TypeCard props={props}" in hero


def test_a_card_never_starts_inside_a_whatever_clause():
    """ep02 u115 set "THE WAY OUT ALLOWS" of "The value is whatever the way out allows": a clause without its
    wh-word is no statement."""
    from studio.planner.inserts import card_phrases
    got = card_phrases("The value is whatever the way out allows. The AAirpass had a narrow way out,")
    assert all(not p.lower().startswith("the way out allows") for p in got), got


def test_the_plan_continues_a_spotlight_after_a_cut_in():
    """d3f9650's spot_follow, set by the planner on every spine pair it chains: B opens on A's cut-in instead of
    pushing in again to a neighbouring camera (a jump cut); B keeps its light. Not across a gap in time. The pair is
    searched from the compiled spec (tests/test_graphics_round9b.spot_pairs), not pinned: spine-comp tunes the
    cut-ins (ep02 S4 prime > interest stopped being one at fde5d5d: prime's cut-in, with its loop faded as a line
    from nowhere, leans, so prime holds the wide view). It must be a pair that jumps unchained, and chaining it must
    clear the jump."""
    from tests.test_graphics_round9b import spot_pairs

    from studio.planner.inputs import spine_model
    from studio.planner.moves import spine_cams_jump, spine_follow
    from studio.planner.plan import follow_spine
    dm = spine_model(json.loads((ROOT / "examples/ep02_aairpass/forever_scale.diagram.json").read_text()))
    _, a, b = next((st, a, b) for st, a, b in spot_pairs(dm)
                   if a.get("light") and spine_cams_jump(dm, a, b) and spine_follow(dm, a, b) is not b)
    shots = [NS(component="spine_diagram", start=0.0, end=3.0, props=dict(a)),
             NS(component="spine_diagram", start=3.0, end=6.0, props=dict(b)),
             NS(component="spine_diagram", start=9.0, end=12.0, props=dict(a))]
    assert follow_spine(NS(diagram=dm), shots) == 1
    assert shots[1].props["from_focus"].startswith("spot") and shots[1].props["light"] == b["light"]
    assert not spine_cams_jump(dm, a, shots[1].props)
    assert shots[2].props["from_focus"] == "all"
