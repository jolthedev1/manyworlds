"""Vision judges (FakeLLM) on a tiny real video; build_plan v1.1 with backdrops/overlays/sync; backdrop assets."""
import subprocess
from pathlib import Path

import pytest

from studio.agents.assets import AssetContext, produce_assets
from studio.agents.judges import relevance, watchability
from studio.agents.router import route
from studio.costlog import CostLog
from studio.run.jobqueue import JobQueue
from studio.ledger import RightsLedger
from studio.llm import FakeLLM
from studio.providers.local import PlaceholderImageProvider
from studio.render import build_plan
from studio.schemas.channel import ChannelBible, ReferenceVideo
from studio.schemas.shotlist import ShotList

from .conftest import make_alignment

ROOT = Path(__file__).resolve().parent.parent
BIBLE = ChannelBible.model_validate_json((ROOT / "fixtures" / "channel_business.json").read_text())


@pytest.fixture(scope="module")
def video(tmp_path_factory):
    p = tmp_path_factory.mktemp("v") / "v.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=10",
                    "-t", "7", "-pix_fmt", "yuv420p", str(p)], check=True)
    return p


def shotlist():
    return ShotList.model_validate({"video_id": "v1", "channel": "c", "vo": {"file": "a", "alignment": "b"}, "beats": [
        {"id": "b0", "words": {"from": 0, "to": 5}, "intent": "parked jets at dusk", "shot": {"type": "ai_still", "prompt_or_query": "parked jets at dusk"},
         "graphic_overlays": []},
        {"id": "b1", "words": {"from": 6, "to": 11}, "intent": "the filing", "visual_cue": "SHOW: the 8-K",
         "sync": [{"word": 8, "event": "highlight"}],
         "shot": {"type": "motion_graphic", "prompt_or_query": "filing",
                  "graphic": {"component": "document", "props": {"title": "Form 8-K", "lines": ["a", "b pledged"],
                                                                  "highlight": {"line": 1}}},
                  "backdrop": {"type": "stock", "query": "dark office at night", "fallback": ["ai_still"]}}},
    ]}).resolve_timing(make_alignment())


def test_relevance_batches_frames(video, tmp_path):
    sl = shotlist()
    llm = FakeLLM({"qc.relevance": [{"verdicts": [
        {"beat_id": "b0", "score": 0.8, "matches_words": True, "reads_as_slide": False},
        {"beat_id": "b1", "score": 0.3, "matches_words": False, "reads_as_slide": True, "problems": ["flat card"]}]}]})
    v = relevance(llm, video, sl, tmp_path)
    assert v["b1"].score == 0.3 and len(llm.calls[0]["images"]) == 2
    assert "SHOW: the 8-K" in llm.calls[0]["prompt"]


def test_watchability_pairwise_against_references(tmp_path):
    sheet = tmp_path / "s.jpg"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x180", "-frames:v", "1",
                    str(sheet)], check=True)
    bible = BIBLE.model_copy(update={"reference_videos": [ReferenceVideo(title="Ref A", notes="evidence-led"),
                                                          ReferenceVideo(title="Ref B", contact_sheet=str(sheet))]})
    v = {"judge": "w", "criterion": "watchability", "candidate_a": "v1", "candidate_b": "r", "preferred": "b", "confidence": 0.7}
    llm = FakeLLM({"qc.watchability": [v, v]})
    out = watchability(llm, sheet, "script", bible, video_id="v1")
    assert len(out) == 2 and len(llm.calls[0]["images"]) == 1 and len(llm.calls[1]["images"]) == 2
    assert watchability(FakeLLM({}), sheet, "s", BIBLE, video_id="v1") == []  # no references: not run


def test_backdrop_produced_ledgered_and_planned(conn, tmp_path):
    sl = shotlist()
    ledger, costs = RightsLedger(conn), CostLog(conn)
    plan = route(sl, budget_usd=5, still_usd=0.0, i2v_usd_per_s=0, i2v_available=False)
    ctx = AssetContext(video_id="v1", shotlist=sl, bible=BIBLE, workdir=tmp_path / "w", images=PlaceholderImageProvider(),
                       video=None, ledger=ledger, costs=costs, libraries=[])
    filled = produce_assets(ctx, plan, JobQueue(conn))
    b1 = filled.beats[1]
    assert b1.backdrop_asset.uri and b1.backdrop_asset.generation is not None  # no stock -> stylised still
    ledger.gate(filled)
    mixwav = tmp_path / "m.wav"
    from studio.providers.local import write_wav
    import numpy as np
    write_wav(mixwav, np.zeros(48000, dtype=np.float32))
    rp = build_plan(filled, make_alignment(), BIBLE, ledger, mixed_audio=mixwav, public_dir=tmp_path / "pub",
                    caption_style="word_highlight")
    g = rp.beats[1]
    assert g.kind == "graphic" and g.backdrop and g.backdrop.dim == 0.55
    assert g.sync[0].event == "highlight" and 0 < g.sync[0].frame < g.duration_frames
    assert (tmp_path / "pub" / g.backdrop.src).exists()
    assert rp.caption_style == "word_highlight" and rp.captions[0].words and rp.texture.grain == BIBLE.texture.grain
