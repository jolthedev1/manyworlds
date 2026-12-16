import json
import subprocess

import pytest

from studio.editorial.vision_qc import BeatReview, beat_score, review_beats, vision_findings
from studio.llm import FakeLLM

GOOD = {"relevance": 9, "contradiction": "", "contradicts": False, "legibility": 9, "aesthetic": 8, "slop_signs": [],
        "issues": [], "fix": "none"}
BAD = {"relevance": 3, "contradiction": "slide says cash collections halved; VO says partners kept buying",
       "contradicts": True, "legibility": 4, "aesthetic": 3, "slop_signs": ["two-engine jet with four engines"],
       "issues": ["generic plane for a line about loans"], "fix": "show the loan term sheet"}


@pytest.fixture
def clip(tmp_path):
    v = tmp_path / "cut.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=30:duration=3",
                    "-pix_fmt", "yuv420p", str(v)], check=True)
    plan = {"video_id": "t", "fps": 30, "duration_frames": 90, "beats": [
        {"id": "a", "start_frame": 0, "duration_frames": 60, "kind": "video", "src": "v/a.mp4"},
        {"id": "b", "start_frame": 60, "duration_frames": 30, "kind": "graphic",
         "graphic": {"component": "big_number", "props": {"value": 6.8, "label": "borrowed"}}}]}
    words = [("United", 0.2, 0.6), ("borrowed", 0.6, 1.1), ("six", 2.1, 2.3), ("point", 2.3, 2.5), ("eight", 2.5, 2.8)]
    return v, plan, words


def test_review_beats_sends_frames_and_the_line_and_caches_by_frame_hash(clip, tmp_path):
    v, plan, words = clip
    llm = FakeLLM({"qc.vision": [BAD, GOOD]})
    out = review_beats(plan, v, words, script="United borrowed six point eight.", root=tmp_path / "qc", llm=llm,
                       model="test-model", workers=1)
    assert set(out) == {"a", "b"} and not out["a"]["cached"]
    call_a = next(c for c in llm.calls if "Shot 'a'" in c["prompt"])
    assert len(call_a["images"]) == 3 and "United borrowed" in call_a["prompt"]
    call_b = next(c for c in llm.calls if "Shot 'b'" in c["prompt"])
    assert len(call_b["images"]) == 2 and "six point eight" in call_b["prompt"]  # a 1 s beat gets 2 frames
    again = review_beats(plan, v, words, script="United borrowed six point eight.", root=tmp_path / "qc",
                         llm=FakeLLM({}), model="test-model", workers=1)  # no responses left: must be all cache
    assert again["a"]["cached"] and again["b"]["cached"]
    assert again["a"]["review"] == out["a"]["review"]
    # a different model is a different question
    miss = review_beats(plan, v, words, root=tmp_path / "qc", llm=FakeLLM({}), model="other", workers=1)
    assert all("error" in r for r in miss.values())


def test_vision_findings_rank_contradictions_first_and_skip_good_beats():
    reviews = {"flying": {"t": 155.0, "line": "United borrowed against the promise", "review": BeatReview(**BAD).model_dump()},
               "number": {"t": 6.7, "line": "About twenty two billion", "review": BeatReview(**GOOD).model_dump()},
               "x": {"t": 1.0, "error": "budget"}}
    f = vision_findings(reviews)
    assert f[0].check == "vision_contradiction" and f[0].severity == "critical"
    assert len(f) == 1 and f[0].beat == "flying"  # one finding per beat, naming every problem
    assert all(k in f[0].detail for k in ("fits the line 3/10", "four engines", "legibility 4/10", "look 3/10"))
    assert beat_score(BAD) < beat_score(GOOD)


def test_qc_report_markdown_lists_findings_and_vision_rows():
    from studio.editorial.cut_qc import Finding
    from studio.editorial.qc_report import rank, render_md
    plan = {"video_id": "ep", "fps": 30, "duration_frames": 300, "beats": [{"id": "a"}]}
    fs = rank([Finding("legibility", 3.0, "tiny | label", "bigger", "minor", "a"),
               Finding("captions", 1.0, "no captions", "burn them in", "critical")])
    assert fs[0].check == "captions"
    md = render_md(plan, __import__("pathlib").Path("ep.mp4"), fs,
                   {"a": {"t": 0.0, "line": "x", "review": BeatReview(**GOOD).model_dump()}}, {})
    assert "1 critical" in md and "tiny \\| label" in md and "Vision review by beat" in md
    json.dumps([f.as_dict() for f in fs])


def test_beat_frames_are_not_reused_across_renders(tmp_path, monkeypatch):
    """A re-render into the same QC folder must be judged from its own frames, not the last cut's."""
    import os

    import numpy as np

    from studio.editorial import vision_qc
    calls = []

    def fake_grab(video, want, keep):
        calls.append(set(want))
        for i in want:
            keep(i, np.zeros((108, 192, 3), np.uint8))

    monkeypatch.setattr(vision_qc, "grab", fake_grab)
    video = tmp_path / "cut.mp4"
    video.write_bytes(b"v1")
    beats = [{"id": "a", "start_frame": 0, "duration_frames": 90}]
    first = vision_qc.beat_frames(video, beats, 30, tmp_path / "qc")
    vision_qc.beat_frames(video, beats, 30, tmp_path / "qc")
    assert len(calls) == 1  # same render: frames reused
    video.write_bytes(b"v2 longer")
    os.utime(video, ns=(1, 10**18))
    second = vision_qc.beat_frames(video, beats, 30, tmp_path / "qc")
    assert len(calls) == 2 and first["a"][0] != second["a"][0]
