"""v2.9 story-level diagrams: the model writes the story, code places it and solves the layout rules."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from studio.diagram_story import DiagramStory, build, compile_story, place_story, solve
from studio.diagrams import STORY_SYSTEM, beat_figures, draft_story, story_system, validate_story
from studio.schemas.diagram import DiagramSpec, check_spec
from studio.schemas.diagram_layout import _push, figure_notes, layout_errors, layout_issues

ROOT = Path(__file__).resolve().parent.parent
FOREVER = json.loads((ROOT / "examples/ep02_aairpass/forever_scale.story.json").read_text())
PIPE = json.loads((ROOT / "examples/ep01_airline_bank/money_pipe_subset.story.json").read_text())
BEATS = (ROOT / "examples/ep02_aairpass/script_lab/beats.md").read_text()


def tiny(**kw) -> dict:
    story = {"id": "t", "scales": [{"id": "scale"}],
             "parts": [{"id": "brick", "kind": "token", "glyph": "brick", "place": "left_pan", "text": "$250K", "weight": 1},
                       {"id": "seat", "kind": "token", "glyph": "seat", "place": "right_pan", "weight": 1},
                       {"id": "note", "kind": "label", "place": "below", "of": "scale:right", "text": "SEATS FOREVER"}],
             "states": [{"name": "S1", "what": "$250K against seats forever.", "about": "brick"},
                        {"name": "S2", "what": "The seats grow heavy.", "about": "seat", "changes": {"seat": {"weight": 3}}}]}
    story.update(kw)
    return story


def test_both_worked_examples_compile_to_drawings_that_pass_every_rule():
    spec, problems = build(FOREVER, beat_figures(BEATS))
    assert problems == [], problems
    assert layout_errors(spec) == [] and check_spec(spec) == [] and figure_notes(spec, beat_figures(BEATS)) == []
    spec, problems = build(PIPE)
    assert problems == [], problems
    # no geometry came from the story: every position, size and camera is the code's (an author's anchor, a part
    # hung 'on' something at a fixed offset, is the one exception: the $250K tag on scale:left)
    for part in FOREVER["parts"] + PIPE["parts"]:
        assert not {"x", "y", "size", "font_size", "via"} & set(part)
        assert not {"dx", "dy"} & set(part) or part.get("place") == "on"


def test_an_anchored_tag_compiles_to_the_hand_written_placement():
    hand = json.loads((ROOT / "examples/ep02_aairpass/forever_scale.diagram.json").read_text())
    want = next(e for e in hand["elements"] if e["id"] == "tag")
    spec, problems = build(FOREVER, beat_figures(BEATS))
    got = next(e for e in spec.elements if e.id == "tag")
    assert (got.on, got.dx, got.dy) == (want["on"], want["dx"], want["dy"]) == ("scale:left", -260, 215)
    # an old story (no dx/dy) still places by words; dx/dy without place 'on' is refused
    DiagramStory.model_validate(tiny())
    with pytest.raises(ValidationError, match="dx/dy anchor"):
        DiagramStory.model_validate(tiny(parts=tiny()["parts"][:2] + [{"id": "n", "kind": "label", "place": "below",
                                                                       "of": "scale:right", "text": "X", "dx": 4}]))


def test_the_story_has_no_geometry_keys():
    bad = tiny()
    bad["states"][1]["changes"] = {"seat": {"x": 400}}
    with pytest.raises(ValidationError, match="not story keys"):
        DiagramStory.model_validate(bad)
    with pytest.raises(ValidationError, match="needs `of`"):
        DiagramStory.model_validate(tiny(parts=tiny()["parts"][:2] + [{"id": "n", "kind": "label", "place": "below", "text": "X"}]))
    with pytest.raises(ValidationError, match="names nothing"):
        DiagramStory.model_validate(tiny(parts=tiny()["parts"][:2] + [{"id": "n", "kind": "label", "place": "below", "of": "ghost", "text": "X"}]))
    with pytest.raises(ValidationError, match="is not a part"):
        DiagramStory.model_validate(tiny(states=[{"name": "S1", "what": "x", "about": "ghost"}]))


def test_code_places_parts_where_they_belong():
    spec = compile_story(DiagramStory.model_validate(FOREVER))
    el = {e.id: e for e in spec.elements}
    # the pan's load is spread, never stacked on one point
    seats = sorted(el[i].dx for i in ("seat1", "seat2", "seat3", "companion"))
    assert all(b - a > 50 for a, b in zip(seats, seats[1:], strict=False))
    # an overlay sits on what it covers; a part beside another rides on it
    assert el["spent"].on == "brick" and el["spent"].covers == ["brick"]
    assert el["key"].on == "card" and el["key"].dx > 0
    assert el["name_vroom"].dy > el["name_rothstein"].dy  # two plates under one pan at once stack
    # a mini scale is a small group; a twin's entrance moves the main scale aside by itself
    assert el["g_vbeam"].scale < 0.75
    s9 = spec.states[-1].set
    assert s9["g_scale"]["scale"] < 1 and "g_tbeam" in s9
    # captions of a miniature live outside it (its own words would be dropped)
    assert el["vroom_name"].parent is None
    # close-ups are computed foci, never numbers from the story
    pipe = compile_story(DiagramStory.model_validate(PIPE))
    assert isinstance(pipe.foci["close_s3"], object) and pipe.states[2].focus == "close_s3"
    assert pipe.states[2].set["valuables"]["x"] != pipe.element("valuables").x  # a move is computed


def test_solver_fixes_what_the_rules_measure():
    spec, rigid = place_story(DiagramStory.model_validate(tiny()))
    raw = spec.model_dump(by_alias=True, exclude_none=True)
    for e in raw["elements"]:
        if e["id"] == "note":  # drop the label onto the pan's load: a collision, and too small to read
            e.update(dy=-60.0, font_size=14.0)
    broken = DiagramSpec.model_validate(raw)
    kinds = {i.kind for i in layout_issues(broken)}
    assert {"collide", "small"} <= kinds
    fixed, left = solve(broken, rigid)
    assert left == [] and layout_errors(fixed) == []
    note = fixed.element("note")
    assert note.font_size > 14 and note.on == "scale:right"  # it grew (it renders >= 32px) and moved; it still belongs to the pan


def test_a_push_clears_the_box():
    a, b = (0, 0, 100, 40), (90, 10, 200, 60)
    dx, dy = _push(a, b)
    moved = (a[0] + dx, a[1] + dy, a[2] + dx, a[3] + dy)
    gap = max(b[0] - moved[2], moved[0] - b[2], b[1] - moved[3], moved[1] - b[3])
    assert gap >= 12 - 1e-6 and abs(dx) + abs(dy) < 100


def test_unsolvable_crowding_comes_back_in_story_terms():
    crowd = tiny()
    crowd["parts"] += [{"id": f"n{i}", "kind": "label", "place": "on", "of": "brick", "text": "OVERLAPPING WORDS HERE"} for i in range(3)]
    spec, problems = validate_story(crowd)
    assert spec is not None
    assert not any("dx" in p or "font_size" in p or "px" in p.split(";")[0] for p in problems if "could not" in p)


class Seq:
    def __init__(self, answers):
        self.answers, self.bodies = list(answers), []

    def _send(self, body):
        self.bodies.append(body)
        return {"choices": [{"message": {"content": json.dumps(self.answers.pop(0))}}],
                "usage": {"cost": 0.01, "prompt_tokens_details": {"cached_tokens": 900}}}


def test_story_drafter_caches_the_worked_examples_and_repairs_in_story_terms():
    sysblocks = story_system()
    assert len(sysblocks) == 1 and sysblocks[0]["cache_control"] == {"type": "ephemeral"}
    text = sysblocks[0]["text"]
    assert '"id":"forever_scale"' in text and '"id":"money_pipe_subset"' in text and "{examples}" not in text
    assert story_system() == sysblocks  # the same bytes every call: the provider's cache hits
    # drafting ep02 leaves its own answer out of the examples (a held-out test, not a copy)
    held = story_system(BEATS)[0]["text"]
    assert '"id":"forever_scale"' not in held and '"id":"money_pipe_subset"' in held
    sysblocks = story_system(BEATS)
    bad = tiny()
    bad["states"][1]["changes"] = {"seat": {"x": 400}}
    llm = Seq([bad, FOREVER])
    spec, problems, meta = draft_story(BEATS, llm=llm)
    assert spec is not None and problems == [] and len(meta["attempts"]) == 2 and meta["cached_tokens"] == 1800
    assert llm.bodies[0]["messages"][0]["content"] == sysblocks
    fb = llm.bodies[1]["messages"][-1]["content"]
    assert "not a story key; dropped" in fb and "cannot move anything by number" in fb  # dropped, the rest measured
    # a resumed story that already passes costs nothing
    spec, problems, meta = draft_story(BEATS, llm=Seq([]), resume=FOREVER)
    assert spec is not None and problems == [] and meta["usd"] == 0


def test_story_prompt_names_every_place_and_glyph():
    from typing import get_args

    from studio.diagram_story import Place
    from studio.schemas.diagram import Glyph
    for p in get_args(Place):
        assert p in STORY_SYSTEM, p
    for g in get_args(Glyph):
        assert g in STORY_SYSTEM, g


def test_story_mistakes_come_back_as_story_problems():
    s = tiny()
    s["parts"][0]["text"] = "$250K PAID ONCE IN CASH"  # wider than the brick: set too small to read
    s["parts"] += [{"id": "gauge", "kind": "gauge", "place": "pillar", "label": "PRIME", "max": 20, "suffix": "%"},
                   {"id": "price", "kind": "token", "glyph": "tag", "place": "pillar", "text": "$1M"},  # the pillar is taken
                   {"id": "bill", "kind": "counter", "place": "top_right", "label": "A YEAR"},          # shows a big 0
                   {"id": "seat2", "kind": "token", "glyph": "seat", "place": "right_pan", "label": "EMPTY"}]
    s["states"][1]["changes"]["scale"] = {"weight": 2, "x": 3}                                     # no weight; no geometry
    spec, problems = validate_story(s)
    text = "\n".join(problems)
    assert spec is not None
    assert "changes[scale].x: not a story key; dropped" in text
    assert "a scale has no weight of its own" in text
    # words wider than the brick are set smaller to stay on it (never run off it), until they are too small to read
    assert "S1 brick: its words cannot be drawn large enough" in text and "shorten them" in text and "shows a big 0" in text
    el = {e.id: e for e in spec.elements}
    assert el["price"].on == "gauge"  # the pillar was taken: the newcomer stands beside what is there
    assert el["seat2"].label is None and el["seat2_lbl"].text == "EMPTY" and el["seat2_lbl"].on == "scale:right"


def test_a_twin_with_a_mini_still_on_stage_is_flagged():
    s = tiny(scales=[{"id": "scale"}, {"id": "mini", "role": "mini"}, {"id": "twin", "role": "twin", "enter": "S2"}])
    s["parts"] += [{"id": "m1", "kind": "token", "glyph": "seat", "place": "right_pan", "of": "mini", "weight": 1},
                   {"id": "t1", "kind": "token", "glyph": "seat", "place": "right_pan", "of": "twin", "weight": 1}]
    _, problems = validate_story(s)
    assert any("mini scale is still on stage" in p for p in problems)
