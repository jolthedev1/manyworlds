"""studio.run.segments: grouping at reconstructible boundaries, content keys, invalidation, concat and mux."""

import json
import re
import subprocess
from pathlib import Path

import numpy as np
import pytest

from studio.cache import ContentCache
from studio.run import segments as S

RENDERER = Path(__file__).resolve().parents[1] / "renderer"


def beat(i, start, dur, **kw):
    return {"id": f"b{i}", "start_frame": start, "duration_frames": dur, "kind": "graphic",
            "graphic": {"component": "hero_number", "props": {"text": f"#{i}"}}, "transition_in": "hard_cut", **kw}


def plan(beats, **kw):
    end = max(b["start_frame"] + b["duration_frames"] for b in beats)
    return {"video_id": "t", "fps": 30, "width": 64, "height": 36, "duration_frames": end, "palette": {},
            "typography": {}, "beats": beats, "captions": [], "audio": [], **kw}


def test_boundaries_fall_only_at_hard_cuts_between_independent_scenes():
    spine = lambda s: {"component": "spine_diagram", "props": {"spec": {"id": "forever"}, "state": s}}  # noqa: E731
    bs = [beat(0, 0, 30), beat(1, 30, 30, carry={"source": "a", "target": "b"}),      # carry: joined
          beat(2, 60, 30, transition_in="crossfade"),                                  # transition: joined
          beat(3, 90, 30), beat(4, 120, 30),                                           # sequence: joined
          beat(5, 150, 30, graphic=spine("S1")), beat(6, 180, 30, graphic=spine("S2")),  # diagram chain: joined
          beat(7, 210, 30)]
    p = plan(bs, sequences=[{"id": "q", "beats": ["b3", "b4"]}])
    segs = S.plan_segments(p)
    assert [s.beats for s in segs] == [["b0", "b1", "b2"], ["b3", "b4"], ["b5", "b6"], ["b7"]]
    assert segs[0].first == 0 and segs[-1].last == p["duration_frames"] - 1
    assert all(a.last + 1 == b.first for a, b in zip(segs, segs[1:], strict=False))  # they tile the video exactly


def test_a_one_beat_change_invalidates_only_its_segment(tmp_path):
    p = plan([beat(i, i * 30, 30) for i in range(6)])
    keys = lambda q: [s.key for s in S.keyed_segments(q, tmp_path, {}, "bundle")]  # noqa: E731
    k0 = keys(p)
    q = json.loads(json.dumps(p))
    q["beats"][3]["graphic"]["props"]["text"] = "changed"
    k1 = keys(q)
    assert [i for i, (a, b) in enumerate(zip(k0, k1, strict=True)) if a != b] == [3]
    q["beats"][3]["transition_in"] = "dip_to_black"  # the previous beat fades out for a dip: it joins and rekeys
    segs = S.keyed_segments(q, tmp_path, {}, "bundle")
    assert ["b2", "b3"] in [s.beats for s in segs]


def test_keys_see_media_bytes_captions_globals_and_the_bundle(tmp_path):
    (tmp_path / "a.jpg").write_bytes(b"one")
    p = plan([beat(0, 0, 30), {**beat(1, 30, 30), "kind": "image", "src": "a.jpg", "graphic": None}, beat(2, 60, 30)])
    base = [s.key for s in S.keyed_segments(p, tmp_path, {}, "bundle")]
    (tmp_path / "a.jpg").write_bytes(b"two")  # same name, new picture
    assert [s.key for s in S.keyed_segments(p, tmp_path, {}, "bundle")][1] != base[1]
    (tmp_path / "a.jpg").write_bytes(b"one")
    p2 = {**p, "captions": [{"start_frame": 65, "end_frame": 80, "text": "hi"}]}
    k = [s.key for s in S.keyed_segments(p2, tmp_path, {}, "bundle")]
    assert k[:2] == base[:2] and k[2] != base[2]  # only the segment the caption overlaps
    assert [s.key for s in S.keyed_segments(p, tmp_path, {}, "other-bundle")][0] != base[0]
    assert [s.key for s in S.keyed_segments({**p, "palette": {"accent": "#f00"}}, tmp_path, {}, "bundle")][0] != base[0]


def test_neighbour_fields_cover_what_the_renderer_reads_from_prev_and_next():
    """Guard: if Beat.tsx / MotionBeat.tsx start reading another field of prev/next, the segment key must too."""
    src = "".join((RENDERER / "src" / f).read_text() for f in ("beats/Beat.tsx", "motion/MotionBeat.tsx"))
    read = set(re.findall(r"\b(?:prev|next)\??\.(\w+)", src))
    assert read, "the renderer no longer reads prev/next this way: re-check NEIGHBOUR_FIELDS"
    assert read <= set(S.NEIGHBOUR_FIELDS), f"renderer reads {sorted(read - set(S.NEIGHBOUR_FIELDS))} from neighbours"


def _fake_runner(job_file: Path):
    """Stands in for the node renderer: writes a valid video of exactly the segment's frame count."""
    job = json.loads(job_file.read_text())
    for seg in job["segments"]:
        n = seg["frames"][1] - seg["frames"][0] + 1
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=64x36:rate=30",
                        "-frames:v", str(n), "-c:v", "libx264", "-pix_fmt", "yuv420p", seg["out"]], check=True)
        _fake_runner.rendered.append(seg["id"])


def test_render_reuses_cached_segments_and_joins_frame_exact(tmp_path):
    p = plan([beat(i, i * 20, 20) for i in range(5)])
    pj = tmp_path / "plan.json"
    pj.write_text(json.dumps(p))
    wav = tmp_path / "mix.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=4",
                    str(wav)], check=True)
    store = ContentCache(tmp_path / "seg", kind="segment")
    _fake_runner.rendered = []
    rep = S.render_segmented(pj, tmp_path, tmp_path / "out.mp4", audio=wav, store=store, runner=_fake_runner,
                             say=lambda *_: None)
    assert len(rep.rendered) == 5 and rep.reused == [] and S.count_frames(tmp_path / "out.mp4") == 100
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0",
                            str(tmp_path / "out.mp4")], capture_output=True, text=True, check=True).stdout.split()
    assert probe == ["video", "audio"]  # audio muxed once after the join
    p["beats"][2]["graphic"]["props"]["text"] = "fixed"
    pj.write_text(json.dumps(p))
    _fake_runner.rendered = []
    rep = S.render_segmented(pj, tmp_path, tmp_path / "out.mp4", audio=wav, store=store, runner=_fake_runner,
                             say=lambda *_: None)
    assert _fake_runner.rendered == ["seg002-b2"] and len(rep.reused) == 4
    assert S.count_frames(tmp_path / "out.mp4") == 100


def test_a_failed_render_keeps_the_segments_it_finished(tmp_path):
    p = plan([beat(i, i * 20, 20) for i in range(3)])
    pj = tmp_path / "plan.json"
    pj.write_text(json.dumps(p))
    store = ContentCache(tmp_path / "seg", kind="segment")

    def dies_after_one(job_file):
        job = json.loads(job_file.read_text())
        first = dict(job, segments=job["segments"][:1])
        jf = tmp_path / "one.json"
        jf.write_text(json.dumps(first))
        _fake_runner(jf)
        raise RuntimeError("container killed")
    _fake_runner.rendered = []
    with pytest.raises(RuntimeError):
        S.render_segmented(pj, tmp_path, tmp_path / "out.mp4", store=store, runner=dies_after_one, say=lambda *_: None)
    assert not [f for f in (tmp_path / "seg").iterdir() if f.name.startswith(".")]  # no temp debris
    assert len(store.entries()) == 1  # the finished segment is cached
    _fake_runner.rendered = []
    rep = S.render_segmented(pj, tmp_path, tmp_path / "out.mp4", store=store, runner=_fake_runner, say=lambda *_: None)
    assert len(rep.reused) == 1 and _fake_runner.rendered == ["seg001-b1", "seg002-b2"]


@pytest.mark.render
def test_real_renderer_segments_match_a_full_render(tmp_path):
    """Two hard-cut beats rendered as two segments by Remotion, joined: the same frame count as the plan."""
    from studio.cache import cache
    p = plan([beat(0, 0, 15), beat(1, 15, 15)])
    p.update(width=320, height=180, palette={"background": "#0E1520", "surface": "#1A1C22", "text": "#F3F1EA",
                                             "muted": "#9A9890", "accent": "#D9822B", "accent_2": "#4FA3A5",
                                             "negative": "#D9614C"},
             typography={"heading": "Georgia", "body": "Arial", "numeric": "Arial"})
    pj = tmp_path / "plan.json"
    pj.write_text(json.dumps(p))
    rep = S.render_segmented(pj, tmp_path, tmp_path / "out.mp4", store=cache("segment", root=tmp_path / "seg"),
                             concurrency=2, say=lambda *_: None)
    assert len(rep.rendered) == 2 and S.count_frames(tmp_path / "out.mp4") == 30


# ---------------------------------------------------------------- joins

def _frames(n, seed=0, size=(36, 64)):
    """n moving frames: a bright gradient that slides a few pixels a frame."""
    rng = np.random.default_rng(seed)
    base = (rng.random(size) * 120 + 80).astype(np.uint8)
    return [np.roll(base, 3 * i, axis=1) for i in range(n)]


def _cut(a, b):
    return {i: f for i, f in enumerate(a + b)}


def test_join_check_flags_a_black_flash_a_frozen_frame_and_a_torn_frame():
    from studio.editorial.cut_qc import join_check
    a, b = _frames(20, 1), _frames(20, 2)
    clean = _cut(a, b)
    assert join_check(clean, [20], 30) == []
    black = dict(clean)
    black[20] = np.full_like(a[0], 16)                         # the first frame after the join is black
    f = join_check(black, [20], 30)
    assert [(x.check, x.data["kind"], x.data["frame"]) for x in f] == [("seam_join", "black", 20)]
    assert f[0].severity == "major" and abs(f[0].at - 20 / 30) < 1e-3
    frozen = dict(clean)
    frozen[18] = frozen[17]                                    # a duplicated frame two before the join
    assert [(x.data["kind"], x.data["frame"]) for x in join_check(frozen, [20], 30)] == [("frozen", 18)]
    late = dict(clean)
    late[20] = late[19]                                        # the old picture held over the join: the cut is late
    assert ("frozen", 20) in [(x.data["kind"], x.data["frame"]) for x in join_check(late, [20], 30)]
    torn = dict(clean)
    torn[20] = np.vstack([clean[19][:18], clean[21][18:]])     # top from the old scene, bottom from the new one
    assert ("torn", 20) in [(x.data["kind"], x.data["frame"]) for x in join_check(torn, [20], 30)]


def test_join_check_leaves_designed_black_and_held_pictures_alone():
    from studio.editorial.cut_qc import join_check
    a, b = _frames(20, 1), _frames(20, 2)
    card = _cut(a, [np.full_like(a[0], 16)] * 6 + b[6:])     # a six-frame black card the plan asked for
    assert join_check(card, [20], 30) == []
    held = _cut([a[0]] * 20, [b[0]] * 20)                     # two still pictures, a hard cut between them
    assert join_check(held, [20], 30) == []
    far = _cut(a, b)
    far[30] = np.full_like(a[0], 16)                           # a black frame well inside a segment is not a join
    assert join_check(far, [20], 30) == []


def _hue_runner(bad: dict):
    """Writes each segment as a test pattern in its own hue; `bad[segment id]` = how many renders draw a black
    first frame (the injected seam defect)."""
    def run(job_file: Path):
        job = json.loads(job_file.read_text())
        for i, seg in enumerate(job["segments"]):
            n = seg["frames"][1] - seg["frames"][0] + 1
            h = (seg["frames"][0] * 7) % 360
            vf = f"hue=h={h}"
            if bad.get(seg["id"], 0) > 0:
                bad[seg["id"]] -= 1
                vf += ",drawbox=c=black:t=fill:enable='eq(n\\,0)'"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=64x36:rate=30",
                            "-frames:v", str(n), "-vf", vf, "-c:v", "libx264", "-pix_fmt", "yuv420p", seg["out"]],
                           check=True)
            run.rendered.append(seg["id"])
    run.rendered = []
    return run


def test_a_black_frame_at_a_join_is_caught_and_its_segment_rendered_again(tmp_path):
    p = plan([beat(i, i * 20, 20) for i in range(4)])
    pj = tmp_path / "plan.json"
    pj.write_text(json.dumps(p))
    store = ContentCache(tmp_path / "seg", kind="segment")
    run = _hue_runner({"seg002-b2": 1})                         # the first render of segment 2 starts black
    rep = S.render_segmented(pj, tmp_path, tmp_path / "out.mp4", store=store, runner=run, say=lambda *_: None)
    assert rep.rejoined == ["seg002-b2"] and rep.seam_findings == []
    assert run.rendered.count("seg002-b2") == 2 and S.count_frames(tmp_path / "out.mp4") == 80
    from studio.editorial.cut_qc import join_check, seam_frames, seam_window
    seams = seam_frames(p)
    assert seams == [20, 40, 60]
    low = S.read_grey(tmp_path / "out.mp4", seam_window(seams, 80))
    assert join_check(low, seams, 30) == []
    # the cache now holds the good segment: the next render reuses everything
    run2 = _hue_runner({})
    rep = S.render_segmented(pj, tmp_path, tmp_path / "out.mp4", store=store, runner=run2, say=lambda *_: None)
    assert run2.rendered == [] and len(rep.reused) == 4


def test_a_join_that_stays_bad_is_reported_and_qc_sees_it(tmp_path):
    p = plan([beat(i, i * 20, 20) for i in range(3)])
    pj = tmp_path / "plan.json"
    pj.write_text(json.dumps(p))
    store = ContentCache(tmp_path / "seg", kind="segment")
    rep = S.render_segmented(pj, tmp_path, tmp_path / "out.mp4", store=store, runner=_hue_runner({"seg001-b1": 9}),
                             say=lambda *_: None)
    assert rep.rejoined == ["seg001-b1"]
    assert [(f["check"], f["data"]["kind"], f["data"]["frame"]) for f in rep.seam_findings] == [("seam_join", "black", 20)]
    # QC on the finished video finds the same frame, and routes it to the render stage
    from studio.editorial.cut_qc import join_check, low_stream, seam_frames, seam_window
    from studio.run.pipeline import CHECK_OWNER
    low = low_stream(tmp_path / "out.mp4", 64, 36)
    seams = seam_frames(p)
    found = join_check({f: low[f] for f in seam_window(seams, len(low))}, seams, 30)
    assert [(f.data["kind"], f.data["frame"]) for f in found] == [("black", 20)]
    assert CHECK_OWNER["seam_join"] == "render"
    # the render send-back re-renders the segment holding the frame even though it is cached
    run = _hue_runner({})
    rep = S.render_segmented(pj, tmp_path, tmp_path / "out.mp4", store=store, runner=run, say=lambda *_: None,
                             refresh=[20])
    assert run.rendered == ["seg001-b1"] and rep.seam_findings == []
