"""The whole pipeline up to the render plan on a two-act cut of a real fixture, offline (espeak voice,
placeholder stills, local library only, no vision). Every stage meets here: editorial annotation,
section moods, edit grammar, assets, music snapping, sound, ledger and the render plan."""
import json
import shutil

import pytest

from studio import backend
from studio.render import run_stage_id

FIX = backend.ROOT / "fixtures" / "airlines_v2"
VID = "itest-0001"


@pytest.fixture
def small_fixture(tmp_path):
    script = json.loads((FIX / "directed_script.json").read_text())
    script["video_id"] = VID
    script["sections"] = script["sections"][:2]  # cold open + the first stakes line: one act change
    script["sections"][1]["lines"] = script["sections"][1]["lines"][:1]
    beats = json.loads((FIX / "beats.json").read_text())
    beats["acts"] = beats["acts"][:2]
    beats["beats"] = [b for b in beats["beats"] if b["id"][0] == "c" or b["id"] in ("s01", "s02", "s03")]
    d = tmp_path / "fixture"
    d.mkdir()
    (d / "directed_script.json").write_text(json.dumps(script))
    (d / "beats.json").write_text(json.dumps(beats))
    yield d
    shutil.rmtree(backend.RENDERER / "public" / "videos" / run_stage_id(VID, tmp_path / "out"), ignore_errors=True)


@pytest.mark.skipif(shutil.which("espeak-ng") is None and shutil.which("espeak") is None, reason="needs espeak")
def test_pipeline_to_render_plan_offline(small_fixture, tmp_path, monkeypatch):
    for k in ("STUDIO_IMAGE", "STUDIO_VIDEO", "STUDIO_TTS", "FISH_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("STUDIO_LIBRARY", str(tmp_path / "library"))  # empty: nothing sourced, nothing touched
    out = backend.run(small_fixture, backend.ROOT / "fixtures" / "channel_business.json", tmp_path / "out",
                      vision=False, sourcing=False, plan_only=True)
    assert out["plan_only"] and out["cost_usd"] == 0.0
    plan = json.loads(open(out["render_plan"]).read())
    beats = plan["beats"]
    staged = f"videos/{run_stage_id(VID, tmp_path / 'out')}/"  # per-run staging, not the shared videos/<id>
    assert plan["audio"][0]["src"].startswith(staged) and all(b["src"].startswith(staged) for b in beats if b.get("src"))
    assert len(beats) == out["beats"] == 8
    # contiguous picture: each beat starts where the last one ended
    assert all(a["start_frame"] + a["duration_frames"] == b["start_frame"] for a, b in zip(beats, beats[1:], strict=False))
    # the act change is marked by the grammar, and some cut is not a plain hard cut
    assert any(b["transition_in"] != "hard_cut" for b in beats[1:])
    assert out["edit_decisions"]
    # every picture has a ledger entry, and the music follows both sections' moods
    ledgered = {e["beat_id"] for e in out["ledger"]}
    assert {b["id"] for b in beats if b.get("src")} <= ledgered
    assert out["music"] and out["music"][0][0] == "tense"
    assert all(b["camera"] is None or 0.15 <= (b["camera"].get("focus_x") or 0.5) <= 0.85 for b in beats)
