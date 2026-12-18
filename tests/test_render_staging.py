"""render.build_plan stages media per run and incrementally: no wiping the shared public/videos/<id>."""

from __future__ import annotations

import numpy as np

from studio.render import run_stage_id


def _filled(conn, tmp_path):
    from studio.agents.assets import AssetContext, produce_assets
    from studio.agents.router import route
    from studio.costlog import CostLog
    from studio.run.jobqueue import JobQueue
    from studio.ledger import RightsLedger
    from studio.providers.local import PlaceholderImageProvider, write_wav

    from .test_brand import BIBLE
    from .test_captions import _alignment, _shotlist

    al = _alignment()
    sl = _shotlist(al)
    ledger = RightsLedger(conn)
    plan = route(sl, budget_usd=5, still_usd=0.0, i2v_usd_per_s=0, i2v_available=False)
    ctx = AssetContext(video_id="v1", shotlist=sl, bible=BIBLE, workdir=tmp_path / "w", images=PlaceholderImageProvider(),
                       video=None, ledger=ledger, costs=CostLog(conn), libraries=[])
    filled = produce_assets(ctx, plan, JobQueue(conn))
    mix = tmp_path / "m.wav"
    write_wav(mix, np.zeros(48000, dtype=np.float32))
    return filled, al, BIBLE, ledger, mix


def test_run_stage_id_is_stable_per_run_folder_and_distinct_across_runs(tmp_path):
    a, b = run_stage_id("v-0001", tmp_path / "run_a"), run_stage_id("v-0001", tmp_path / "run_b")
    assert a != b and a.startswith("v-0001-") and a == run_stage_id("v-0001", tmp_path / "run_a")


def test_staging_is_per_run_and_incremental(conn, tmp_path):
    from studio.render import build_plan

    filled, al, bible, ledger, mix = _filled(conn, tmp_path)
    pub = tmp_path / "pub"
    other = pub / "videos" / "v1-other"
    other.mkdir(parents=True)
    (other / "keep.jpg").write_bytes(b"another run's media")

    rp = build_plan(filled, al, bible, ledger, mixed_audio=mix, public_dir=pub, stage_id="v1-mine")
    srcs = [b.src for b in rp.beats if b.src] + [rp.audio[0].src]
    assert srcs and all(s.startswith("videos/v1-mine/") and (pub / s).exists() for s in srcs)
    first = {s: (pub / s).stat().st_ino for s in srcs}
    (pub / "videos" / "v1-mine" / "stale.jpg").write_bytes(b"from an older build")

    rp2 = build_plan(filled, al, bible, ledger, mixed_audio=mix, public_dir=pub, stage_id="v1-mine")
    assert {s: (pub / s).stat().st_ino for s in srcs} == first  # unchanged media is not copied again
    assert not (pub / "videos" / "v1-mine" / "stale.jpg").exists()  # media the plan no longer uses is pruned
    assert (other / "keep.jpg").exists()  # another run's staging is never touched
    assert rp2.model_dump() == rp.model_dump()
    default = build_plan(filled, al, bible, ledger, mixed_audio=mix, public_dir=pub)
    assert default.audio[0].src == "videos/v1/mix.wav"
