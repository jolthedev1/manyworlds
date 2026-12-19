"""v2.8 Evolving diagrams: one declarative spec per episode, one renderer. The schema and its validator, the state table
(states are diffs; each adds to the last), the scene props and chaining helper, the LLM drafter's validation, the
renderer mirroring the schema, and a render: chained scenes meet frame-exact, and the beam tips by itself when the
weights on its pans change."""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from pydantic import ValidationError

from studio.diagrams import Chain, chapter_title, demo_plan, draft_spec, state_seconds, validate_draft
from studio.schemas import diagram_layout as L
from studio.schemas.diagram import NUM_KEYS, TEXT_KEYS, DiagramSpec, check_spec, resolve
from studio.schemas.graphics import validate_props

ROOT = Path(__file__).resolve().parent.parent
SRC = (ROOT / "renderer/src/kit/stage/SpineDiagram.tsx").read_text()
FOREVER = json.loads((ROOT / "examples/ep02_aairpass/forever_scale.diagram.json").read_text())
PIPE = json.loads((ROOT / "examples/ep01_airline_bank/money_pipe_subset.diagram.json").read_text())
BROWSER = os.environ.get("REMOTION_BROWSER",
                         "/opt/pw-browsers/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell")


def mini(**over) -> dict:
    # the close-up on the left pan takes in the whole scale: a close-up never crops a beam assembly
    spec = {"id": "mini", "foci": {"pan": {"on": ["scale:left"], "margin": 60}},
            "elements": [{"id": "scale", "kind": "beam", "x": 960, "y": 330},
                         {"id": "cash", "kind": "token", "glyph": "brick", "on": "scale:left", "weight": 1, "drop": True},
                         {"id": "owed", "kind": "token", "glyph": "seat", "on": "scale:right", "weight": 1, "enter": "S2"},
                         {"id": "tag", "kind": "token", "glyph": "tag", "on": "cash", "dy": 160, "size": 1.4, "text": "$1", "change": "flip", "enter": "S2"}],
            "states": [{"name": "S1", "accent": "cash"},
                       {"name": "S2", "accent": "owed", "set": {"tag": {"text": "$2 | $3"}}},
                       {"name": "S3", "accent": "scale", "focus": "pan", "set": {"scale": {"cut_right": 1}, "*": {"grey": 1}}}]}
    spec.update(over)
    return spec


def test_both_example_spines_are_specs_only_and_validate():
    for raw in (FOREVER, PIPE):
        spec = DiagramSpec.model_validate(raw)
        assert check_spec(spec) == [], check_spec(spec)
        assert L.layout_errors(spec) == [], L.layout_errors(spec)  # every word readable, nothing cut, the frame filled
    f = DiagramSpec.model_validate(FOREVER)
    assert f.state_names() == [f"S{k}" for k in range(1, 10)]  # beats.md S1-S9
    kinds = {e.kind for e in f.elements}
    assert {"beam", "token", "flow", "arrow", "counter", "label", "gauge", "stamp", "group"} <= kinds
    assert {e.kind for e in DiagramSpec.model_validate(PIPE).elements} >= {"flow", "token", "container", "stamp"}


@pytest.mark.parametrize("bad, why", [
    ({"elements": [{"id": "a", "kind": "token", "glyph": "seat"}, {"id": "a", "kind": "label", "text": "x"}]}, "duplicate"),
    ({"elements": [{"id": "a", "kind": "token", "glyph": "seat", "on": "nothing:left"}]}, "names nothing"),
    ({"elements": [{"id": "a", "kind": "token"}]}, "glyph"),
    ({"elements": [{"id": "f", "kind": "flow", "from": [0, 0]}]}, "from and to"),
    ({"elements": [{"id": "a", "kind": "label", "text": "x", "enter": "S9"}]}, "does not exist"),
    ({"elements": [{"id": "a", "kind": "label", "text": "x", "enter": "S2", "exit": "S1"}]}, "exit before enter"),
    ({"elements": [{"id": "a", "kind": "label", "text": "x", "on": "b"}, {"id": "b", "kind": "label", "text": "y", "on": "a"}]}, "loops"),
    ({"states": [{"name": "S1", "set": {"ghost": {"show": 1}}}]}, "unknown element"),
    ({"states": [{"name": "S1", "set": {"cash": {"colour": 1}}}]}, "unknown keys"),
    ({"states": [{"name": "S1", "set": {"cash": {"weight": "heavy"}}}]}, "a number"),
    ({"states": [{"name": "S1", "focus": "moon"}]}, "foci"),
    ({"states": [{"name": "S2"}, {"name": "S1"}]}, "in order"),
])
def test_validator_rejects_what_the_renderer_cannot_draw(bad, why):
    spec = mini()
    if "elements" in bad and "states" not in bad:
        spec = mini(elements=bad["elements"], states=[{"name": "S1"}, {"name": "S2"}])
    elif "states" in bad:
        spec = mini(states=bad["states"])
    with pytest.raises(ValidationError, match=why):
        DiagramSpec.model_validate(spec)


def test_words_must_render_large_enough_on_a_phone():
    extra = [{"id": "tiny", "kind": "label", "x": 960, "y": 120, "text": "small words", "font_size": 20},
             {"id": "figure", "kind": "label", "x": 960, "y": 200, "text": "$47K", "font": "display", "font_size": 40},
             {"id": "plate", "kind": "token", "glyph": "plate", "on": "scale:right", "dy": 120, "text": "ROTHSTEIN", "size": 0.8}]
    spec = DiagramSpec.model_validate(mini(elements=mini()["elements"] + extra))
    errs = L.layout_errors(spec)
    assert any(" tiny:" in e and "min 32" in e and "font_size to >= " in e for e in errs), errs  # where it is smallest
    assert any("figure" in e and "min 64 for a key number" in e for e in errs), errs  # money and % are key numbers
    assert any("plate" in e and "raise size to >= " in e for e in errs), errs  # the fix is named: tokens scale with size
    with pytest.raises(ValidationError, match="layout"):
        validate_props("spine_diagram", {"spec": mini(elements=mini()["elements"] + extra), "state": "S1"})
    # rendered size counts the camera: the same 34px label passes zoomed in and fails zoomed out
    ok = mini(fit=False, elements=mini()["elements"] + [{"id": "w", "kind": "label", "x": 960, "y": 120, "text": "word", "font_size": 30}],
              states=[dict(st, focus=None) for st in mini()["states"]])  # every state on the one camera
    near, far = ({**ok, "foci": {**ok["foci"], "all": [960, 540, z]}} for z in (1.2, 0.9))
    assert not [e for e in L.layout_errors(DiagramSpec.model_validate(near)) if " w:" in e]  # 30 x 1.2 = 36px
    assert [e for e in L.layout_errors(DiagramSpec.model_validate(far)) if " w:" in e]  # 30 x 0.9 = 27px


def test_fit_fills_the_drawing_area_and_flags_an_empty_frame():
    spec = DiagramSpec.model_validate(mini())
    c = L.compile_spec(spec)
    assert not c.fit and all(isinstance(f, list) for f in c.foci.values())  # the renderer only gets numbers
    name, f = L.camera_of(c, c.states[0])
    assert name.startswith("fit_") and f[2] > 1.0  # the drawing is zoomed to the drawing area
    box = L.to_screen(L.content_box(L.layout(c, "S1")), f)
    # the drawing area: title-safe sides, below the chapter tag, above the burned-in caption
    sx0, sy0, sx1, sy1 = L.DRAW
    assert sy0 > L.SAFE[1] and sy1 <= 1080 - 96 - 82 + 2
    assert box[0] >= sx0 - 2 and box[2] <= sx1 + 2 and box[1] >= sy0 - 2 and box[3] <= sy1 + 2
    assert (box[2] - box[0]) > 0.95 * (sx1 - sx0) or (box[3] - box[1]) > 0.95 * (sy1 - sy0)
    # a small drawing with fit off leaves the frame empty: a hard error naming the fix
    small = mini(fit=False, elements=[{"id": "scale", "kind": "beam", "x": 960, "y": 300, "length": 300, "hang": 220, "chain": 80,
                                       "pan_width": 100, "base": False},
                                      {"id": "cash", "kind": "token", "glyph": "coin", "on": "scale:left", "weight": 1}],
                 states=[{"name": "S1", "accent": "cash"}])
    errs = L.layout_errors(DiagramSpec.model_validate(small))
    assert any("fills" in e and "turn fit on" in e for e in errs), errs
    assert not [e for e in L.layout_errors(DiagramSpec.model_validate({**small, "fit": True})) if "fills" in e]


def test_a_focus_that_cuts_words_is_flagged_and_auto_focus_does_not():
    els = mini()["elements"] + [{"id": "far", "kind": "label", "x": 1500, "y": 150, "text": "OWED FOR LIFE"}]
    cut = mini(elements=els, foci={"pan": [1300, 450, 1.8]})
    errs = L.layout_errors(DiagramSpec.model_validate(cut))
    assert any(e.startswith("S3 far:") and "cut by the frame" in e for e in errs), errs
    els_ok = [dict(e, crop_ok=True) if e["id"] == "far" else e for e in els]  # a deliberate bleed
    assert not [e for e in L.layout_errors(DiagramSpec.model_validate(mini(elements=els_ok, foci={"pan": [1300, 450, 1.8]}))) if "far" in e]
    auto = mini(elements=els, foci={"pan": {"on": ["cash"], "margin": 60}})
    spec = DiagramSpec.model_validate(auto)
    assert not [e for e in L.layout_errors(spec) if "cut" in e]
    f = L.compile_spec(spec).foci["pan"]
    assert not L.camera_intruders(L.layout(spec, "S3"), f)  # widened until no word is cut and the beam is whole
    placed = L.layout(spec, "S3")
    for p in placed.values():
        if p.words:
            b = L.to_screen(p.box, f)
            assert not L._cut(b), (p.id, b)
    with pytest.raises(ValidationError, match="unknown elements"):
        DiagramSpec.model_validate(mini(foci={"pan": {"on": ["ghost"]}}))


def test_word_budget_per_state():
    many = [{"id": f"w{i}", "kind": "label", "x": 300 + 260 * (i % 6), "y": 120 + 60 * (i // 6), "text": f"WORD{i}", "enter": "S2"}
            for i in range(5)]
    notes = check_spec(DiagramSpec.model_validate(mini(elements=mini()["elements"] + many)))
    assert any(re.match(r"S2: 6 worded elements appear or change at once \(max 4\)", n) for n in notes), notes  # 5 words + the tag
    more = many + [{"id": f"v{i}", "kind": "label", "x": 300 + 300 * i, "y": 1000, "text": f"OLD{i}"} for i in range(3)]
    notes = check_spec(DiagramSpec.model_validate(mini(elements=mini()["elements"] + more)))
    assert any(n.startswith("S2:") and "on screen (max 7" in n for n in notes), notes
    # words that exit free the budget
    gone = [dict(e, exit="S2") for e in more if e["id"].startswith("v")] + many[:3]
    assert not [n for n in check_spec(DiagramSpec.model_validate(mini(elements=mini()["elements"] + gone))) if "worded" in n]


def test_a_miniature_group_drops_its_words():
    els = mini()["elements"] + [{"id": "mini_g", "kind": "group", "x": 600, "y": 300, "scale": 0.4},
                                {"id": "mbeam", "kind": "beam", "parent": "mini_g", "x": 960, "y": 330},
                                {"id": "mbrick", "kind": "token", "glyph": "brick", "parent": "mini_g", "on": "mbeam:left",
                                 "text": "$356K", "sub": "PAID", "weight": 1}]
    spec = DiagramSpec.model_validate(mini(elements=els))
    placed = L.layout(spec, "S1")
    assert placed["mbrick"].muted and placed["mbrick"].gscale == pytest.approx(0.4)
    assert not [e for e in L.layout_errors(spec) if "mbrick" in e]  # dropped, so not too small
    assert not [n for n in check_spec(spec) if "mbrick" in n]
    assert "GROUP_TEXT_MIN" in SRC and f"GROUP_TEXT_MIN = {L.GROUP_TEXT_MIN}" in SRC


def test_renderer_text_sizes_are_the_checkers():
    body = re.search(r"export const TXT = \{([^}]+)\}", SRC).group(1)
    ts = {k: float(v) for k, v in re.findall(r"(\w+): (\d+)", body)}
    assert ts == {k: float(v) for k, v in L.TXT.items()}


def test_demo_chrome_is_clean():
    f = DiagramSpec.model_validate(FOREVER)
    assert chapter_title(f) == "The Forever Scale"
    assert chapter_title(DiagramSpec.model_validate(mini(title="Money Pipe, S1-S4 (ep01) as a spec"))) == "Money Pipe, S1-S4 as a"
    assert chapter_title(DiagramSpec.model_validate(mini(title="A very long diagram title about airline loyalty"))) == "A very long diagram"
    plan, _ = demo_plan(f)
    assert "(" not in plan.model_dump_json().split('"chapters"')[-1][:200]


def test_states_are_diffs_and_each_adds_to_the_last():
    spec = DiagramSpec.model_validate(mini())
    s1, s2, s3 = (resolve(spec, s) for s in ("S1", "S2", "S3"))
    assert s1["owed"]["show"] == 0 and s2["owed"]["show"] == 1 and s3["owed"]["show"] == 1
    assert s2["tag"]["text"] == "$3"  # a stepped text settles on its last step
    assert s3["scale"]["cut_right"] == 1 and s3["cash"]["grey"] == 1
    assert s2["cash"]["grey"] == 0
    f = DiagramSpec.model_validate(FOREVER)
    s8, s9 = resolve(f, "S8"), resolve(f, "S9")
    assert s8["scale"]["grey"] == 1 and s9["tbeam"]["grey"] == 0  # '*' touches only what is on stage (the twin enters in S9)
    assert s9["tbeam"]["show"] == 1 and s8["tbeam"]["show"] == 0  # a group narrows its members' window
    assert s8["latch"]["strength"] == 1 and resolve(f, "S1")["latch"]["strength"] < 0.3  # drawn faint from S1: the reveal


def test_scene_props_and_chaining():
    chain = Chain(mini())
    a = chain.scene("S1")
    b = chain.scene("S2", focus="pan")
    c = chain.scene("S3")
    assert "from_state" not in a and b["from_state"] == "S1" and c["from_state"] == "S2" and c["from_focus"] == "pan"
    with pytest.raises(ValidationError):
        validate_props("spine_diagram", {"spec": mini(), "state": "S7"})
    with pytest.raises(ValidationError):
        validate_props("spine_diagram", {"spec": mini(), "state": "S2", "hide": ["wings"]})
    with pytest.raises(ValidationError):
        validate_props("spine_diagram", {"spec": mini(), "state": "S2", "focus": "moon"})
    plan, marks = demo_plan(DiagramSpec.model_validate(FOREVER))
    assert [m[0] for m in marks] == [f"S{k}" for k in range(1, 10)] and plan.beats[1].sync[0].event == "land"
    assert state_seconds(DiagramSpec.model_validate(FOREVER), "S8", False) > 7  # the timed S8 sequence


def test_draft_is_validated_and_never_trusted():
    good, notes = validate_draft(mini())
    assert good is not None
    bad, errs = validate_draft({"id": "x", "elements": [{"id": "a", "kind": "token"}], "states": [{"name": "S1"}]})
    assert bad is None and errs

    class Fake:
        def __init__(self, raw):
            self.raw = raw
            self.body = None

        def _send(self, body):
            self.body = body
            return {"choices": [{"message": {"content": json.dumps(self.raw)}}], "usage": {"cost": 0.01}}

    llm = Fake(mini())
    spec, problems, meta = draft_spec("## The spine\nS1 ...", llm=llm)
    assert spec is not None and problems == [] and meta["usd"] == 0.01 and llm.body["response_format"] == {"type": "json_object"}
    assert len(meta["attempts"]) == 1  # it passed: no repair
    spec, problems, meta = draft_spec("x", llm=Fake({"id": "x", "elements": [], "states": []}))
    assert spec is None and problems and len(meta["attempts"]) == 3  # two repairs, then it gives up


def test_drafter_repairs_from_the_validators_problems():
    tiny = mini(elements=mini()["elements"] + [{"id": "tiny", "kind": "label", "x": 960, "y": 120, "text": "x", "font_size": 14}])

    class Seq:
        def __init__(self, answers):
            self.answers, self.bodies = list(answers), []

        def _send(self, body):
            self.bodies.append(body)
            return {"choices": [{"message": {"content": json.dumps(self.answers.pop(0))}}], "usage": {"cost": 0.02}}

    llm = Seq([{"id": "x", "elements": [{"id": "a", "kind": "token"}], "states": [{"name": "S1"}]}, tiny, mini()])
    spec, problems, meta = draft_spec("beats", llm=llm)
    assert spec is not None and problems == [] and len(meta["attempts"]) == 3 and meta["usd"] == pytest.approx(0.06)
    assert not meta["attempts"][0]["valid"] and meta["attempts"][1]["valid"] and meta["attempts"][1]["problems"]
    fb = llm.bodies[2]["messages"][-1]["content"]  # the second repair is told exactly what the measure found
    assert "tiny" in fb and "min 32" in fb and llm.bodies[2]["messages"][-2]["role"] == "assistant"
    # the budget stops the loop before another call would overspend
    llm = Seq([tiny, tiny, mini()])
    spec, problems, meta = draft_spec("beats", llm=llm, budget_usd=0.03)
    assert len(llm.bodies) == 1 and spec is not None and problems


def test_renderer_mirrors_the_schema():
    ts = lambda name: re.findall(r"'(\w+)'", re.search(rf"export const {name} = \[([^\]]+)\]", SRC).group(1))
    assert ts("NUM_KEYS") == list(NUM_KEYS) and ts("TEXT_KEYS") == list(TEXT_KEYS)
    from typing import get_args
    from studio.schemas.diagram import Glyph, Kind
    for g in get_args(Glyph):
        assert f"case '{g}':" in SRC, g
    for k in get_args(Kind):
        assert f"'{k}'" in SRC, k
    assert "spine_diagram: SpineDiagram" in (ROOT / "renderer/src/kit/index.tsx").read_text()
    assert "'spine_diagram'" in (ROOT / "renderer/scripts/common.mjs").read_text()
    # one accent; physics from the weights; flows on absolute time
    assert "c.accent === id" in SRC and "tiltFor(l, r" in SRC and "(t0 + frame) / fps" in SRC


def _plan():
    from studio.schemas.channel import ChannelBible
    from studio.schemas.render_plan import RenderBeat, RenderMotion, RenderPlan, RenderSync, RenderTexture
    from studio.schemas.stage import StageStyle
    from studio.stage import render_stage
    bible = ChannelBible.model_validate_json((ROOT / "fixtures/channel_business.json").read_text())
    chain = Chain(FOREVER)
    chain.last = {"state": "S5", "focus": None}
    a = {**chain.scene("S5")}
    a.pop("from_state")
    a["from_state"] = "S5"  # a scene that holds S5
    b = chain.scene("S6")
    beats = [RenderBeat(id="a", start_frame=0, duration_frames=60, kind="graphic", graphic={"component": "spine_diagram", "props": a}),
             RenderBeat(id="b", start_frame=60, duration_frames=210, kind="graphic", graphic={"component": "spine_diagram", "props": b},
                        sync=[RenderSync(frame=20, event="land")])]
    return RenderPlan(schema_version="1.2", video_id="spine", fps=30, duration_frames=270, palette=bible.palette,
                      typography=bible.typography, beats=beats, texture=RenderTexture(), brand=bible.brand,
                      stage=render_stage(StageStyle(), [(0.0, "Test")]), motion=RenderMotion())


@pytest.mark.render
@pytest.mark.skipif(not shutil.which("node") or not Path(BROWSER).exists() or not (ROOT / "renderer/node_modules").exists(),
                    reason="needs node, the renderer's node_modules and headless chromium")
def test_chained_scenes_meet_at_the_cut_and_the_beam_tips_by_weight(tmp_path):
    p = tmp_path / "plan.json"
    p.write_text(_plan().model_dump_json())
    subprocess.run(["node", "stills.mjs", str(p), str(tmp_path), "--frames", "59,60,79,269"], cwd=ROOT / "renderer",
                   check=True, capture_output=True)

    def ink(f):
        im = np.asarray(Image.open(tmp_path / f"frame-{f:05d}.png").convert("RGB").resize((960, 540))).astype(int)
        m = im.max(2) > 150
        m = np.asarray(Image.fromarray(m.astype(np.uint8) * 255).resize((240, 135), Image.BOX)) > 40
        m[:15] = False
        m[125:, 200:] = False
        m[:, 150:] = False  # the seat stream and the coins run on absolute time: compare the scale itself
        return m

    a, b = ink(59), ink(60)
    iou = (a & b).sum() / max(1, (a | b).sum())
    assert iou > 0.85, f"the chained scene does not open where the last one closed (IoU {iou:.2f})"

    spec = L.compile_spec(DiagramSpec.model_validate(FOREVER))
    _, cam = L.camera_of(spec, spec.states[4])
    tip = L.to_screen(L.layout(spec, "S5")["scale"].box, cam)[2] - 80 * cam[2]  # just inside the right tip
    gauge = L.to_screen(L.layout(spec, "S6")["prime"].box, cam)

    def beam_tip_y(f):  # the beam's right tip: the topmost bright pixels there
        im = np.asarray(Image.open(tmp_path / f"frame-{f:05d}.png").convert("RGB")).astype(int)
        col = im[140:700, int(tip) - 30:int(tip) + 30].max(2).max(1)
        return 140 + int(np.argmax(col > 200))

    pre, post = beam_tip_y(79), beam_tip_y(269)
    # S6 spends the cash: the left pan lightens and the beam tips right by itself (its right tip sinks)
    assert post > pre + 40, f"the beam did not tip right after the cash was spent ({pre} -> {post})"
    im = np.asarray(Image.open(tmp_path / "frame-00269.png").convert("RGB")).astype(int)
    accent = (im[..., 0] > 150) & (im[..., 0] - im[..., 2] > 70)
    accent[:120] = False
    at_gauge = accent[int(gauge[1]):int(gauge[3]), int(gauge[0]):int(gauge[2])]
    assert at_gauge.sum() > 200, "the gauge (the state's accent) carries the accent colour"


def _coll(spec_raw) -> list[str]:
    return L.collisions(DiagramSpec.model_validate(spec_raw))


def test_words_must_not_collide_with_words_shapes_or_lines():
    base = mini()["elements"]
    # word on word: two labels on top of each other
    two = base + [{"id": "a", "kind": "label", "x": 960, "y": 120, "text": "FIRST WORDS"},
                  {"id": "b", "kind": "label", "x": 990, "y": 130, "text": "SECOND"}]
    errs = _coll(mini(elements=two))
    assert any("S1 a: 'FIRST WORDS' collides with b" in e and "move one apart" in e for e in errs), errs
    # a caption run into the beam's base (a solid shape drawn earlier still clutters a free word)
    cap = base + [{"id": "cap", "kind": "counter", "x": 960, "y": 860, "font_size": 72, "text": "$47K", "label": "A BANK WOULD CHARGE"}]
    errs = _coll(mini(elements=cap))
    assert any(e.startswith("S1 cap:") and "collides with scale" in e for e in errs), errs
    # a brick's figure is drawn on its own opaque shape: the pan behind it is not a collision
    assert not [e for e in _coll(mini()) if "cash" in e]


def test_an_overlay_must_say_what_it_covers_and_then_its_words_hide():
    els = mini()["elements"] + [{"id": "money", "kind": "token", "glyph": "brick", "x": 1450, "y": 1000, "size": 1.4, "text": "$250K",
                                 "sub": "PAID ONCE"},
                                {"id": "spent", "kind": "stamp", "style": "rect", "on": "money", "dy": -90, "text": "SPENT", "enter": "S2"}]
    errs = _coll(mini(elements=els))
    assert any("S2 money:" in e and "collides with spent" in e and 'covers: ["money"]' in e for e in errs), errs
    fixed = [dict(e, covers=["money"]) if e["id"] == "spent" else e for e in els]
    spec = DiagramSpec.model_validate(mini(elements=fixed))
    assert not [e for e in L.collisions(spec) if "money" in e]
    assert L.layout(spec, "S2")["money"].covered and not L.layout(spec, "S1")["money"].covered  # hidden once the stamp lands
    assert not [n for n in check_spec(spec) if "money" in n and "S2" in n]
    with pytest.raises(ValidationError, match="covers unknown"):
        DiagramSpec.model_validate(mini(elements=[dict(e, covers=["ghost"]) if e["id"] == "spent" else e for e in els]))
    assert "o.covers?.includes(e.id)" in SRC  # the renderer hides the covered words too


def test_a_flow_label_must_clear_its_own_path():
    arc = {"id": "loop", "kind": "arrow", "from": [1500, 900], "to": [1100, 500], "via": [1500, 500], "label": "MILES"}
    errs = _coll(mini(elements=mini()["elements"] + [arc]))
    assert any("loop: 'MILES' sits on its own path" in e for e in errs), errs
    moved = dict(arc, dx=-160, dy=200)  # dx, dy on a flow move its label
    assert not [e for e in _coll(mini(elements=mini()["elements"] + [moved])) if "own path" in e]
    assert "mid.x + (e.dx ?? 0)" in SRC


def test_collisions_are_hard_layout_errors():
    two = mini()["elements"] + [{"id": "a", "kind": "label", "x": 960, "y": 120, "text": "FIRST WORDS"},
                                {"id": "b", "kind": "label", "x": 990, "y": 130, "text": "SECOND"}]
    assert any("collides" in e for e in L.layout_errors(DiagramSpec.model_validate(mini(elements=two))))
    with pytest.raises(ValidationError, match="collides"):
        validate_props("spine_diagram", {"spec": mini(elements=two), "state": "S1"})


BEATS = (ROOT / "examples/ep02_aairpass/script_lab/beats.md").read_text()


def test_the_beat_sheets_figures_must_be_on_screen():
    from studio.diagrams import beat_figures
    figs = beat_figures(BEATS)
    assert figs["S2"] == ["19%", "$47K", "$150K"] and figs["S9"] == ["$10B"]
    assert "20%" not in figs["S7"] and "$350K" in figs["S7"]  # "drawn at 20% strength" is a production note
    spec, problems = validate_draft(FOREVER, figs)
    assert problems == [], problems  # the hand-made spine shows every figure the narration says
    # a spine that blanks its words to pass the other rules is caught
    blank = json.loads(json.dumps(FOREVER))
    for e in blank["elements"]:
        if e["id"] in ("interest", "prime"):
            e["strength"] = 0.2  # drawn faint: nobody reads it
    spec, problems = validate_draft(blank, figs)
    assert any(p.startswith("S2: the beat says") and "$47K" in p and "19%" in p for p in problems), problems


def test_covers_and_crop_ok_cannot_silence_the_rules():
    els = mini()["elements"] + [{"id": "money", "kind": "token", "glyph": "brick", "x": 1450, "y": 1000, "size": 1.4, "text": "$250K"},
                                {"id": "pipe", "kind": "flow", "from": [200, 900], "to": [700, 900], "covers": ["money"]},
                                {"id": "far_stamp", "kind": "stamp", "x": 300, "y": 150, "text": "VOID", "covers": ["money"]}]
    errs = L.layout_errors(DiagramSpec.model_validate(mini(elements=els)))
    assert any(e.startswith("pipe: only a stamp or a token can cover") for e in errs), errs
    assert any(e.startswith("far_stamp: covers money but never lies on it") for e in errs), errs
    spec, problems = validate_draft(mini(elements=[dict(e, crop_ok=True) if e["id"] == "cash" else e for e in mini()["elements"]]))
    assert any("may not use crop_ok" in p for p in problems)


def test_the_accent_is_never_cut_and_blank_tags_are_flagged():
    cut = mini(foci={"pan": [900, 600, 2.5]}, states=[{"name": "S1", "accent": "cash"}, {"name": "S2", "accent": "owed"},
                                                        {"name": "S3", "accent": "cash", "focus": "pan"}])
    errs = L.layout_errors(DiagramSpec.model_validate(cut))
    assert any(e.startswith("S3 cash: the accent") for e in errs), errs
    blank = mini(elements=mini()["elements"] + [{"id": "price", "kind": "token", "glyph": "tag", "x": 1500, "y": 200, "size": 1.3}])
    assert any("price: a blank tag says nothing" in n for n in check_spec(DiagramSpec.model_validate(blank)))


def test_an_auto_focus_may_name_a_beam_anchor():
    spec = DiagramSpec.model_validate(mini(foci={"pan": {"on": ["scale:left"], "margin": 60}}))
    f = L.compile_spec(spec).foci["pan"]
    assert f[0] < 960 and not L.camera_intruders(L.layout(spec, "S3"), f)  # toward the left pan, the beam whole
    with pytest.raises(ValidationError, match="beam anchor"):
        DiagramSpec.model_validate(mini(foci={"pan": {"on": ["scale1_left"]}}))


def test_a_repair_can_resume_from_a_saved_draft_and_every_answer_is_kept():
    calls = []

    class Fake:
        def _send(self, body):
            calls.append(body)
            return {"choices": [{"message": {"content": json.dumps(mini())}}], "usage": {"cost": 0.03}}

    bad = mini(foci={"pan": {"on": ["scale1_left"]}})
    spec, problems, meta = draft_spec("beats", llm=Fake(), resume=bad)
    assert spec is not None and problems == [] and len(calls) == 1 and meta["attempts"][0]["resumed"]
    assert "beam anchor" in calls[0]["messages"][-1]["content"] and meta["raw"] == mini()
