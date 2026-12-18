"""v1.7 edit grammar: intent becomes cuts, J-cuts, camera and reveal timing, never overriding the director."""

from __future__ import annotations

import json
from pathlib import Path

from studio.editorial.annotate import annotate
from studio.editorial.grammar import J_CUT, infer_relation, realize, reveal_frame
from studio.schemas.editorial import ShotRelation as R
from studio.schemas.shotlist import Beat, CameraMove, ShotList, Transition
from studio.schemas.voice import DirectedScript, Word as WordTiming, WordAlignment

ROOT = Path(__file__).resolve().parent.parent / "fixtures"


def _fixture(name="airlines_v2"):
    from studio.backend import shotlist_from_spans
    script = DirectedScript.model_validate_json((ROOT / name / "directed_script.json").read_text())
    sl = shotlist_from_spans(json.loads((ROOT / name / "beats.json").read_text()), script)
    toks = script.plain_text().split()
    al = WordAlignment(audio_file="vo.wav", duration=len(toks) * 0.4 + 0.5, method="test",
                       words=[WordTiming(word=w, start=i * 0.4, end=i * 0.4 + 0.3) for i, w in enumerate(toks)])
    return annotate(sl.resolve_timing(al)), al


def _beat(i, **kw):
    d = dict(id=f"b{i}", words={"start": i * 10, "end": i * 10 + 9}, intent="show the thing",
             shot={"type": "ai_still", "prompt_or_query": f"subject {i}"}, start=i * 4.0, end=i * 4.0 + 4.0)
    d.update(kw)
    return Beat.model_validate(d)


def _sl(beats):
    return ShotList.model_validate({"video_id": "v", "channel": "c", "vo": {"file": "vo.wav", "alignment": "w.json"},
                                    "beats": [b.model_dump(mode="json", by_alias=True, exclude_unset=True) for b in beats]})


def test_explicit_choices_are_never_overridden():
    a = _beat(0)
    b = _beat(1, transition_in="hard_cut", act="two", shot={"type": "ai_still", "prompt_or_query": "x",
                                                             "camera": {"move": "static"}})
    out, _ = realize(_sl([a, b]))
    assert out.beats[1].transition_in == Transition.hard_cut  # director said hard cut at an act change
    assert out.beats[1].shot.camera.move == CameraMove.static  # an explicit static frame is a choice too
    # a non-static explicit camera is definitely kept
    c = _beat(1, shot={"type": "ai_still", "prompt_or_query": "x", "camera": {"move": "pan_left", "from": 1.2, "to": 1.2}})
    out, _ = realize(_sl([a, c]))
    assert out.beats[1].shot.camera.move == CameraMove.pan_left


def test_act_change_dips_and_new_scene_gets_a_j_cut():
    a = _beat(0, act="one")
    b = _beat(1, act="two")
    out, dec = realize(_sl([a, b]))
    assert out.beats[1].transition_in == Transition.dip_to_black
    assert out.beats[1].editorial.relation == R.new_scene
    c = _beat(1, act="one", editorial={"purposes": ["establish"]})
    out, dec = realize(_sl([a, c]))
    assert out.beats[1].transition_in == Transition.crossfade
    assert out.beats[0].picture_offset == J_CUT
    assert any("J-cut" in d for d in dec)


def test_high_energy_runs_stay_hard_cuts_without_offsets():
    beats = [_beat(i, energy="high", act="one", start=i * 1.0, end=i * 1.0 + 1.0,
                   editorial={"purposes": ["establish"]} if i == 2 else None) for i in range(4)]
    out, _ = realize(_sl(beats))
    assert all(b.transition_in == Transition.hard_cut for b in out.beats)
    assert all(b.picture_offset == 0 for b in out.beats)


def test_reveal_holds_then_leans_in_and_lingers():
    a = _beat(0, editorial={"purposes": ["reveal"]}, energy="hold")
    b = _beat(1)
    out, _ = realize(_sl([a, b]))
    r = out.beats[0]
    assert r.shot.camera.move == CameraMove.push_in and r.editorial.reveal_delay > 0
    assert r.picture_offset > 0
    assert reveal_frame(r, 30) == round(r.editorial.reveal_delay * 30)


def test_consecutive_plain_stills_do_not_repeat_the_same_pan():
    beats = [_beat(i, act="one") for i in range(4)]
    out, _ = realize(_sl(beats))
    moves = [b.shot.camera.move for b in out.beats]
    assert all(m != CameraMove.static for m in moves)
    assert all(x != y for x, y in zip(moves, moves[1:], strict=False))


def test_footage_keeps_its_own_motion():
    out, _ = realize(_sl([_beat(0, shot={"type": "stock", "prompt_or_query": "runway"})]))
    assert out.beats[0].shot.camera.move == CameraMove.static


def test_infer_relation_basics():
    a = _beat(0, role="evidence")
    assert infer_relation(None, a) == R.new_scene
    b = _beat(1, role="escalation")
    assert infer_relation(a, b) == R.escalation
    c = _beat(1, editorial={"purposes": ["humor"]})
    assert infer_relation(_beat(0, editorial={"purposes": ["emotion"]}), c) == R.contrast
    d = _beat(1, editorial={"relation": "match_cut"})
    assert infer_relation(a, d) == R.match_cut


def test_fixture_shot_list_realizes_and_still_resolves(tmp_path):
    sl, al = _fixture()
    out, dec = realize(sl)
    out = out.resolve_timing(al)
    assert dec, "the grammar made no decisions on a real shot list"
    kinds = {b.transition_in for b in out.beats}
    assert Transition.hard_cut in kinds and len(kinds) >= 2
    still_moves = [b.shot.camera.move for b in out.beats if b.shot.type.value == "ai_still"]
    assert sum(m != CameraMove.static for m in still_moves) >= len(still_moves) // 2
    for x, y in zip(out.beats, out.beats[1:], strict=False):
        assert x.end <= y.start + 1e-6 or abs(x.end - y.start) < 1e-6
    # idempotent: a second pass changes nothing
    again, dec2 = realize(out)
    assert [b.transition_in for b in again.beats] == [b.transition_in for b in out.beats]
    assert [b.shot.camera.move for b in again.beats] == [b.shot.camera.move for b in out.beats]


def test_render_plan_carries_reveal_frame_and_delays_overlays():
    from studio.schemas.render_plan import RenderBeat, RenderCamera
    rb = RenderBeat(id="x", start_frame=0, duration_frames=90, kind="image", src="a.png",
                    camera=RenderCamera(move="push_in", delay_frames=18), reveal_frame=18)
    assert rb.reveal_frame == 18 and rb.camera.delay_frames == 18


def test_reveal_is_held_even_when_the_director_chose_the_move():
    """The hold before a payoff is its own decision: a director-set pan keeps its move and still waits."""
    r = _beat(0, editorial={"purposes": ["reveal"]},
              shot={"type": "ai_still", "prompt_or_query": "x", "camera": {"move": "pan_left"}})
    set_by_director = _beat(1, editorial={"purposes": ["reveal"], "reveal_delay": 0.0})
    short = _beat(2, editorial={"purposes": ["reveal"]}, start=8.0, end=9.0)
    out, dec = realize(_sl([r, set_by_director, short]))
    assert out.beats[0].shot.camera.move == CameraMove.pan_left
    assert out.beats[0].editorial.reveal_delay > 0 and any("b0: reveal held" in d for d in dec)
    assert out.beats[1].editorial.reveal_delay == 0.0  # the director said no hold
    assert out.beats[2].editorial.reveal_delay == 0.0  # too short to wait
