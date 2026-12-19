"""Round 13: a Money Pipe beat whose camera travels across the whole beat is judged where the camera lands (ep01
u033: UNITED 20px from the right edge at 60% in, mid pull-back), and every beat's last frame is probed."""

from __future__ import annotations

from studio.editorial.geometry_qc import camera_lands_last, geometry_findings, sample_frames, settled_at
from studio.editorial.layout_qc import settled_frame


def pipe(bid="u033", start=615, dur=158, **props):
    return {"id": bid, "kind": "graphic", "start_frame": start, "duration_frames": dur,
            "graphic": {"component": "money_pipe", "props": {"state": "S1", "from_state": "S1", "focus": "all", **props}}}


U033 = dict(from_focus="card", cam=[949.0, 416.3, 1.03], from_cam=[722.2, 396.5, 1.44])


def test_a_whole_beat_camera_move_settles_at_the_end():
    b = pipe(**U033)
    assert camera_lands_last(b) and settled_at(b, 30) == 615 + 156
    still = pipe(cam=[949.0, 416.3, 1.03])                               # no from_focus: the camera holds
    same = pipe(from_focus="card", cam=[949.0, 416.3, 1.03], from_cam=[949.0, 416.3, 1.03])
    spine = {**b, "graphic": {**b["graphic"], "component": "spine_diagram"}}
    for x in (still, same, spine):
        assert not camera_lands_last(x) and settled_at(x, 30) == settled_frame(x, 30)


def _unsafe_geo():
    t = {"id": 0, "text": "UNITED", "role": "graphic", "px": 30, "opacity": 1, "box": [1770, 590, 1920, 624],
         "ink": [1770, 594, 1900, 620], "n": 6}
    return {"texts": [t], "occluders": [], "hits": [], "backs": []}


def test_u033_mid_pull_back_is_not_judged_for_edges():
    plan = {"fps": 30, "width": 1920, "height": 1080, "beats": [pipe(**U033)]}
    old = settled_frame(plan["beats"][0], 30)
    assert old == 709
    found = geometry_findings(plan, {"width": 1920, "height": 1080, "frames": {str(old): _unsafe_geo()}})
    assert not [f for f in found if f.check == "text_unsafe"]
    # where the camera lands the same word at the edge is still a finding
    land = settled_at(plan["beats"][0], 30)
    found = geometry_findings(plan, {"width": 1920, "height": 1080, "frames": {str(land): _unsafe_geo()}})
    assert [f.check for f in found] == ["text_unsafe"]


def test_the_last_frame_is_probed_and_the_join_stays_the_incoming_beats():
    a = {**pipe("a", 0, 60), "graphic": {"component": "hero_number", "props": {"value": 1}}}
    b = {**pipe("b", 60, 60), "graphic": {"component": "hero_number", "props": {"value": 2}}}
    fr = sample_frames({"fps": 30, "beats": [a, b]})
    assert fr[59] == "b" and fr[60] == "b" and fr[119] == "b"
