"""v2.0 mechanism kit: Manim-rendered "how it works" beats inside the normal graphic pipeline."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

from studio.mechanism import render as mech
from studio.schemas.channel import ChannelBible
from studio.schemas.graphics import MechanismProps, validate_props
from studio.schemas.shotlist import Graphic, Provenance, infer_provenance

ROOT = Path(__file__).resolve().parents[1]
BIBLE = ChannelBible.model_validate_json((ROOT / "fixtures" / "channel_business.json").read_text())

FLOW = {"template": "flow", "title": "Where a $100 fare goes", "source": "Illustrative split",
        "nodes": [{"id": "p", "label": "Passenger", "value": "$100"}, {"id": "a", "label": "Airline"},
                  {"id": "f", "label": "Fuel supplier", "value": "$25"}],
        "edges": [{"from": "p", "to": "a", "label": "fare"}, {"from": "a", "to": "f", "label": "jet fuel", "weight": 3}]}


# ---------------------------------------------------------------- schema

def test_each_template_validates_its_own_data():
    assert MechanismProps.model_validate(FLOW).edges[1].from_ == "a"
    MechanismProps.model_validate({"template": "breakdown", "title": "t", "whole_label": "Ticket",
                                   "parts": [{"label": "Fuel", "value": 25}, {"label": "Profit", "value": 3,
                                                                              "highlight": True}]})
    MechanismProps.model_validate({"template": "cycle", "title": "t", "steps": ["more riders", "more drivers",
                                                                               "shorter waits"]})
    MechanismProps.model_validate({"template": "transform", "title": "t", "steps": ["P = R - C", "P = 100 - 97"]})
    MechanismProps.model_validate({"template": "curve_shift", "title": "t", "x_label": "Q", "y_label": "P",
                                   "curves": [{"label": "Demand", "slope": "down", "shift": 0.3},
                                              {"label": "Supply", "slope": "up"}]})


@pytest.mark.parametrize("bad, msg", [
    ({"template": "flow", "nodes": [{"id": "a", "label": "A"}], "edges": []}, "flow needs"),
    ({"template": "flow", "nodes": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}],
      "edges": [{"from": "a", "to": "zz"}]}, "known nodes"),
    ({"template": "flow", "nodes": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}],
      "edges": [{"from": "a", "to": "a"}]}, "different"),
    ({"template": "breakdown", "parts": [{"label": "x", "value": 1}, {"label": "y", "value": 2}]}, "whole_label"),
    ({"template": "cycle", "steps": ["a", "b"]}, "3-6"),
    ({"template": "transform", "steps": ["a"]}, "at least 2"),
    ({"template": "curve_shift", "curves": [{"label": "D", "slope": "down"}]}, "shifts"),
])
def test_template_rules_reject_unusable_data(bad, msg):
    with pytest.raises(ValidationError, match=msg):
        MechanismProps.model_validate({"title": "t", **bad})


def test_mechanism_is_a_graphic_component_and_validates_through_the_shotlist():
    g = Graphic.model_validate({"component": "mechanism", "props": FLOW})
    assert g.props["edges"][0]["from"] == "p"  # alias survives the round trip to the renderer
    assert validate_props("mechanism", FLOW)["template"] == "flow"
    with pytest.raises(ValidationError):
        Graphic.model_validate({"component": "mechanism", "props": {"template": "cycle", "title": "t", "steps": []}})


def test_provenance_diagram_without_figures_is_not_data():
    plain = {"template": "cycle", "title": "t", "steps": ["a", "b", "c"]}
    assert infer_provenance("mechanism", plain) is None
    assert infer_provenance("mechanism", FLOW) == Provenance.illustrative  # "Illustrative split"
    assert infer_provenance("mechanism", {**FLOW, "source": "IATA 2024 annual report"}) == Provenance.sourced
    assert infer_provenance("mechanism", {**FLOW, "source": None}) == Provenance.unsourced


# ---------------------------------------------------------------- layout

def test_flow_layout_columns_follow_the_money_and_rows_clear_tall_boxes():
    scenes = pytest.importorskip("studio.mechanism.scenes")
    nodes = [{"id": i} for i in "pafx"]
    edges = [{"from": "p", "to": "a"}, {"from": "a", "to": "f"}, {"from": "a", "to": "x"}, {"from": "x", "to": "a"}]
    col = scenes.flow_columns(nodes, edges)
    assert col["p"] == 0 and col["a"] >= 1 and max(col.values()) < len(nodes)  # the loop is capped
    pos = scenes.flow_layout(nodes, [e for e in edges if e["from"] != "x"], {k: 3.0 for k in "pafx"},
                             heights={k: 1.6 for k in "pafx"})
    assert pos["p"][0] < pos["a"][0] < pos["f"][0] == pos["x"][0]
    assert abs(pos["f"][1] - pos["x"][1]) >= 1.6 + 0.5  # stacked boxes do not touch
    assert all(abs(p[0]) + 1.5 <= 6.4 + 1e-9 for p in pos.values())  # nothing leaves the frame


# ---------------------------------------------------------------- theme + render

def test_theme_uses_the_paper_page_unless_the_beat_sits_over_media():
    paper = mech.theme_from(BIBLE)
    assert paper["ink"] == BIBLE.brand.paper.ink and paper["pen"] == BIBLE.brand.pen
    assert paper["hand"] == mech.family(BIBLE.brand.hand_font)
    over = mech.theme_from(BIBLE, over_media=True)
    assert over["ink"] == BIBLE.palette.text and over["pen"] == BIBLE.brand.pen
    no_brand = mech.theme_from(BIBLE.model_copy(update={"brand": None}))
    assert no_brand["pen"] == BIBLE.palette.accent
    assert mech.family("'Libre Franklin', Arial, sans-serif") == "Libre Franklin"


def _fake_runner(calls):
    def run(cmd, env):
        calls.append((cmd, env))
        spec = json.loads(Path(env["MW_MECH_SPEC"]).read_text())
        assert spec["props"]["template"] == "flow" and spec["seconds"] == 6.0
        media = Path(cmd[cmd.index("--media_dir") + 1])
        key = cmd[cmd.index("--output_file") + 1]
        (media / "videos" / "scenes" / "1080p30").mkdir(parents=True)
        (media / "videos" / "scenes" / "1080p30" / f"{key}.webm").write_bytes(b"webm")
    return run


def test_render_mechanism_renders_once_then_reuses_the_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(mech, "font_files", lambda theme, cache: [])
    calls = []
    theme = mech.theme_from(BIBLE)
    a = mech.render_mechanism(FLOW, theme, 6.0, tmp_path / "out1", cache_dir=tmp_path / "c", runner=_fake_runner(calls))
    b = mech.render_mechanism(FLOW, theme, 6.0, tmp_path / "out2", cache_dir=tmp_path / "c", runner=_fake_runner(calls))
    assert len(calls) == 1 and a.read_bytes() == b.read_bytes() == b"webm" and a.name == b.name
    cmd = calls[0][0]
    assert "--transparent" in cmd and cmd[-1] == "Flow" and cmd[cmd.index("--format") + 1] == "webm"
    # anything that changes the picture changes the key
    k = mech.cache_key(FLOW, theme, 6.0, 0.0, 30, 1920, 1080)
    assert k != mech.cache_key({**FLOW, "title": "x"}, theme, 6.0, 0.0, 30, 1920, 1080)
    assert k != mech.cache_key(FLOW, {**theme, "pen": "#000"}, 6.0, 0.0, 30, 1920, 1080)
    assert k != mech.cache_key(FLOW, theme, 7.0, 0.0, 30, 1920, 1080)
    assert k != mech.cache_key(FLOW, theme, 6.0, 0.5, 30, 1920, 1080)


def test_render_mechanism_without_manim_says_how_to_fix_it(tmp_path, monkeypatch):
    monkeypatch.setattr(mech, "available", lambda: False)
    with pytest.raises(mech.MechanismUnavailable, match="pip install manim"):
        mech.render_mechanism(FLOW, mech.theme_from(BIBLE), 6.0, tmp_path)


def test_build_plan_renders_the_clip_into_the_stage(conn, tmp_path, monkeypatch):
    from studio.agents.assets import AssetContext, produce_assets
    from studio.agents.router import route
    from studio.costlog import CostLog
    from studio.run.jobqueue import JobQueue
    from studio.ledger import RightsLedger
    from studio.providers.local import PlaceholderImageProvider, write_wav
    from studio.render import build_plan

    from .test_captions import _alignment, _shotlist

    seen = {}

    def fake(props, theme, seconds, out_dir, *, delay, fps, width, height):
        seen.update(props=props, theme=theme, seconds=seconds, delay=delay)
        out = out_dir / "mech_k.webm"
        out.write_bytes(b"webm")
        return out

    monkeypatch.setattr(mech, "render_mechanism", fake)
    al = _alignment()
    sl = _shotlist(al)
    sl.beats[1].shot.graphic = Graphic.model_validate({"component": "mechanism", "props": FLOW})
    ledger = RightsLedger(conn)
    plan = route(sl, budget_usd=5, still_usd=0.0, i2v_usd_per_s=0, i2v_available=False)
    ctx = AssetContext(video_id="v1", shotlist=sl, bible=BIBLE, workdir=tmp_path / "w", images=PlaceholderImageProvider(),
                       video=None, ledger=ledger, costs=CostLog(conn), libraries=[])
    filled = produce_assets(ctx, plan, JobQueue(conn))
    mixwav = tmp_path / "m.wav"
    write_wav(mixwav, np.zeros(48000, dtype=np.float32))
    rp = build_plan(filled, al, BIBLE, ledger, mixed_audio=mixwav, public_dir=tmp_path / "pub")
    beat = next(b for b in rp.beats if b.graphic and b.graphic["component"] == "mechanism")
    assert beat.graphic["props"]["clip"] == "videos/v1/mech_k.webm"
    assert (tmp_path / "pub" / beat.graphic["props"]["clip"]).exists()
    assert "clip" not in seen["props"] and seen["theme"]["pen"] == BIBLE.brand.pen
    assert seen["seconds"] == pytest.approx(beat.duration_frames / 30)


def test_doctor_reports_the_mechanism_kit(monkeypatch):
    from studio import doctor
    monkeypatch.setattr(mech, "available", lambda: False)
    check = next(c for c in doctor.check_tools() if c.name == "mechanism kit (Manim)")
    assert check.status == doctor.WARN and "libpango" in check.fix
    monkeypatch.setattr(mech, "available", lambda: True)
    check = next(c for c in doctor.check_tools() if c.name == "mechanism kit (Manim)")
    assert check.status == doctor.OK


@pytest.mark.render
@pytest.mark.skipif(not mech.available() or not shutil.which("ffprobe"), reason="needs Manim and ffprobe")
def test_real_render_is_transparent_webm(tmp_path):
    out = mech.render_mechanism({"template": "cycle", "title": "t", "steps": ["a", "b", "c"]}, mech.theme_from(BIBLE),
                                2.5, tmp_path / "o", fps=15, width=480, height=270, cache_dir=tmp_path / "c")
    import subprocess
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(out)],
                           capture_output=True, text=True, check=True).stdout
    stream = json.loads(probe)["streams"][0]
    assert stream["codec_name"] == "vp9"
    assert stream.get("tags", {}).get("alpha_mode") == "1"
