"""The planner on the Story Engine's default path: its facts (F-rows, FactBase JSON) and the locked narration."""
from __future__ import annotations

import json
from pathlib import Path

from studio.planner import stage as PS
from studio.planner.inputs import build_evidence, parse_facts
from studio.run.contracts import Artifact, FactGateOut, StoryOut
from studio.run.pipeline import Shots
from studio.run.stage import StageContext

ROOT = Path(__file__).resolve().parents[1]
EP02 = ROOT / "examples/ep02_aairpass/script_lab"


def test_the_story_engines_f_rows_give_facts_and_evidence():
    facts, keys = parse_facts((EP02 / "facts.md").read_text())
    assert len(facts) > 20 and facts[0].id == "F01"
    assert keys["S-LAT"] == "Los Angeles Times"
    ev = build_evidence(facts, keys, None, None)
    assert ev and any(e.credit == "Los Angeles Times" for e in ev)
    # a quote the note marks as the narration's wording is not a document passage
    assert all("narration" not in q.lower() for f in facts for q in f.quotes)


def test_a_factbase_json_gives_facts_and_evidence():
    fb = {"facts": [{"id": "F01", "fact": "The pass cost $250,000.", "status": "press", "source_url": "https://x.test/a",
                     "source": "Los Angeles Times", "quote": "sell lifetime passes good for unlimited first-class travel"},
                    {"id": "F02", "fact": "No quote here.", "status": "secondary", "source_url": "https://x.test/b",
                     "source": "Blog", "quote": ""}],
          "do_not_say": [], "conflicts": []}
    facts, keys = parse_facts(json.dumps(fb))
    assert [f.id for f in facts] == ["F01", "F02"] and facts[1].quotes == []
    ev = build_evidence(facts, keys, None, None)
    assert len(ev) == 1 and ev[0].credit == "Los Angeles Times"


def test_the_lab_format_still_reads_its_own_table():
    md = "- **PRES**: Company press release (2020)\n\n| P | claim | status | source |\n|---|---|---|---|\n" \
         "| 1 | A claim. | PRIMARY | PRES: \"the program was sold for a great deal of money\" |\n"
    facts, keys = parse_facts(md)
    assert facts[0].para == "P01" and facts[0].source_key == "PRES"


def test_shots_wants_the_fact_gate():
    assert Shots.wants.get("factcheck") is FactGateOut


def _ctx(tmp_path, draft: str, locked: str | None):
    (tmp_path / "draft.txt").write_text(draft)
    (tmp_path / "display.txt").write_text(draft)
    story = StoryOut(script=Artifact.of(tmp_path / "draft.txt", tmp_path),
                     display=Artifact.of(tmp_path / "display.txt", tmp_path))
    inputs = {"story": story, "tts": object()}
    if locked is not None:
        (tmp_path / "locked.txt").write_text(locked)
        inputs["factcheck"] = FactGateOut(locked=True, script=Artifact.of(tmp_path / "locked.txt", tmp_path))
    w = tmp_path / "work"
    w.mkdir(exist_ok=True)
    return StageContext(run_dir=tmp_path, stage="shots", work=w, inputs=inputs, overrides={}, issues=[], ledger=None,
                        say=lambda *_: None)


def _lab(monkeypatch, ctx):
    seen = {}
    monkeypatch.setattr(PS, "_words_json", lambda ctx, tts: ctx.work / "words.json")

    def fake(lab, *a, **k):
        seen["final"] = (lab / "final.txt").read_text()
        seen["display"] = (lab / "final_display.txt").read_text()
        return "inputs"
    monkeypatch.setattr(PS, "load_lab_episode", fake)
    assert PS.inputs_from_run(ctx) == "inputs"
    return seen


def test_the_lab_branch_plans_against_the_locked_narration(tmp_path, monkeypatch):
    seen = _lab(monkeypatch, _ctx(tmp_path, "The draft said one thing.", "The gate locked another thing."))
    assert seen["final"] == "The gate locked another thing."
    assert seen["display"] == "The gate locked another thing."   # the draft's display no longer matches it


def test_the_lab_branch_keeps_the_display_text_when_the_gate_locked_the_same_words(tmp_path, monkeypatch):
    ctx = _ctx(tmp_path, "Same words.", "Same words.")
    (tmp_path / "display.txt").write_text("Same words (display).")
    seen = _lab(monkeypatch, ctx)
    assert seen["final"] == "Same words." and seen["display"] == "Same words (display)."


def test_the_lab_branch_without_a_gate_uses_the_story(tmp_path, monkeypatch):
    seen = _lab(monkeypatch, _ctx(tmp_path, "The draft.", None))
    assert seen["final"] == "The draft."
