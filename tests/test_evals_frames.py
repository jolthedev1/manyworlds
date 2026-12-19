"""The frames eval suite (studio/evals/frames.py): fixture cutting, the reason gate, and (marked render) the suite
itself against its committed baseline."""

from __future__ import annotations

import json
import shutil

import pytest

from studio.evals import ALL_SUITES, SUITES
from studio.evals import frames as F
from studio.evals.__main__ import main
from studio.evals.core import load_baseline

pytestmark = pytest.mark.evals


def _beat(bid, start, dur, comp="hero_number", **kw):
    return {"id": bid, "kind": "graphic", "start_frame": start, "duration_frames": dur,
            "graphic": {"component": comp, "props": {"value": 1}}, "transition_in": "hard_cut", **kw}


def _plan(beats, caps=(), chapters=()):
    return {"schema_version": "3", "video_id": "t", "fps": 30, "width": 1920, "height": 1080, "duration_frames": 999,
            "stage": {"chapters": list(chapters)}, "beats": beats, "captions": list(caps), "sequences": [{"id": "s"}]}


def test_frames_is_on_demand_not_tier0():
    assert "frames" in ALL_SUITES and "frames" not in SUITES


def test_cut_plan_keeps_the_beat_before_and_retimes_clips():
    carry = {"source": "figure", "target": "figure", "reveal": "auto"}
    beats = [_beat("a", 0, 30), _beat("b", 30, 40, carry=carry), _beat("c", 70, 50),
             {"id": "p", "kind": "photo", "start_frame": 120, "duration_frames": 30},
             _beat("d", 150, 20, carry=carry), _beat("e", 200, 30)]
    caps = [{"start_frame": 60, "end_frame": 80, "text": "x y", "words": [{"text": "x", "start_frame": 60, "end_frame": 69},
                                                                          {"text": "y", "start_frame": 70, "end_frame": 80}]},
            {"start_frame": 125, "end_frame": 140, "text": "gone", "words": []}]
    out, firsts = F.cut_plan(_plan(beats, caps, [{"start_frame": 150, "label": "Two", "number": 2}]),
                             {"b": "carry", "d": "after a photo", "e": "after a gap"})
    ids = [(b["id"], b["start_frame"], b["duration_frames"]) for b in out["beats"]]
    assert ids == [("a", 0, 30), ("b", 30, 40), ("d", 70, 20), ("e", 90, 30)]
    assert firsts == ["a", "d", "e"]
    by = {b["id"]: b for b in out["beats"]}
    assert by["b"]["carry"] == carry and "carry" not in by["d"]          # a clip's first beat cuts in
    assert out["duration_frames"] == 120 and out["sequences"] == []
    assert [c["text"] for c in out["captions"]] == ["x y"] and out["captions"][0]["end_frame"] == 70
    assert out["captions"][0]["words"] == [{"text": "x", "start_frame": 60, "end_frame": 69}]
    assert out["stage"]["chapters"] == [{"start_frame": 70, "label": "Two", "number": 2}]


def test_cut_plan_refuses_a_picture():
    beats = [_beat("a", 0, 30), {**_beat("b", 30, 30), "graphic": {"component": "photo_prop", "props": {"src": "x.jpg"}}}]
    with pytest.raises(SystemExit, match="picture"):
        F.cut_plan(_plan(beats), {"b": "photo"})


def test_probe_frames_skip_the_join_into_a_clip(monkeypatch, tmp_path):
    plan, firsts = F.cut_plan(_plan([_beat("a", 0, 60), _beat("b", 60, 60), _beat("c", 300, 60)]), {"b": "", "c": ""})
    (tmp_path / "meta.json").write_text(json.dumps({"films": {"t": {"shots": {"b": "", "c": ""}, "clip_firsts": firsts}}}))
    monkeypatch.setattr(F, "DIR", tmp_path)
    fr = F.probe_frames(plan, "t")
    assert fr[59] == "b" and fr[60] == "b"                              # b's join with its own beat before
    assert 119 not in fr and 120 not in fr and fr[121] == "c"         # c's clip starts at 120: no join probed
    assert set(fr.values()) == {"b", "c"}


def test_freeze_and_update_need_a_reason(tmp_path, monkeypatch):
    monkeypatch.setattr(F, "DIR", tmp_path)
    src = tmp_path / "src.json"
    src.write_text(json.dumps(_plan([_beat(b, i * 30, 30) for i, b in enumerate(F.SHOTS["ep01"])])))
    with pytest.raises(SystemExit, match="reason"):
        main(["freeze", "frames", "--source", f"ep01={src}"])
    assert main(["freeze", "frames", "--source", f"ep01={src}", "--reason", "test"]) == 0
    meta = json.loads((tmp_path / "meta.json").read_text())
    assert meta["log"][-1]["reason"] == "test" and set(meta["films"]["ep01"]["shots"]) == set(F.SHOTS["ep01"])
    with pytest.raises(SystemExit):
        main(["--suite", "frames", "--update-baseline", "--baselines", str(tmp_path), "--no-history"])


def test_committed_fixtures_match_the_shot_list():
    meta = json.loads((F.DIR / "meta.json").read_text())
    base = load_baseline("frames")
    assert base and base["log"] and all(x["reason"].strip() for x in base["log"])
    for film in F.FILMS:
        plan = json.loads((F.DIR / f"{film}.plan.json").read_text())
        ids = {b["id"] for b in plan["beats"]}
        assert set(F.SHOTS[film]) <= ids and set(meta["films"][film]["shots"]) == set(F.SHOTS[film])
        assert all(F._drawn(b) for b in plan["beats"])
        assert base["cases"][film]["frames_probed"]["value"] == len(F.probe_frames(plan, film))
    assert sum(len(s) for s in F.SHOTS.values()) >= 30


@pytest.mark.render
@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_frames_suite_matches_its_baseline(tmp_path):
    """The gate: render the shots' probe frames (about 2 min, $0) and compare every check's count with the baseline."""
    assert main(["--suite", "frames", "--no-history", "--baselines", str(F.FIXTURES / "baselines")]) == 0
