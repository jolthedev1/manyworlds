"""Which part of a sourced clip is used: archive films open on black leader and title cards, which are
sharp and still, so a sharpness-only chooser picked the slate. Synthetic clips, made with ffmpeg."""
import shutil
import subprocess

import pytest

from studio.editorial.clips import best_window

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"


def _slate(d):
    text = f"drawtext=fontfile={FONT}:text='ARCHIVE FILM 1974':fontsize=56:fontcolor=white:x=(w-tw)/2:y=(h-th)/2" \
        if shutil.os.path.exists(FONT) else "drawbox=x=200:y=160:w=240:h=40:color=white:t=fill"
    return f"color=0x101820:s=640x360:d={d}:r=24,{text}"


def _make(path, parts):
    args = ["ffmpeg", "-v", "error", "-y"]
    for p in parts:
        args += ["-f", "lavfi", "-i", p]
    n = len(parts)
    args += ["-filter_complex", "".join(f"[{i}]" for i in range(n)) + f"concat=n={n}:v=1,format=yuv420p", str(path)]
    subprocess.run(args, check=True)
    return path


def test_leader_and_title_card_are_skipped_for_real_footage(tmp_path):
    clip = _make(tmp_path / "film.mp4", ["color=black:s=640x360:d=3:r=24", _slate(4),
                                         "mandelbrot=s=640x360:r=24,trim=duration=8"])
    w = best_window(clip, 3.0)
    assert w.start >= 7.0 and w.motion > 1.0, w


def test_a_clip_that_is_only_a_title_card_says_so(tmp_path):
    clip = _make(tmp_path / "card.mp4", [_slate(8)])
    w = best_window(clip, 3.0)
    assert "slate" in w.why


def test_a_video_that_is_only_a_title_card_is_rejected_after_download(tmp_path):
    """The poster looked right; the footage was a slate. The next candidate is used instead."""
    from studio.sourcing.models import MediaKind
    from tests.test_sourcing import a_beat, cand, files_for, make_agent
    slate = _make(tmp_path / "slate.mp4", [_slate(10)])
    real = _make(tmp_path / "real.mp4", ["mandelbrot=s=640x360:r=24,trim=duration=10"])
    cands = [cand(str(i), t).model_copy(update={"kind": MediaKind.video, "download_url": f"https://fakestock.test/full/{i}.mp4"})
             for i, t in enumerate(["grounded airliners parked in desert storage rows", "airliners in desert storage"])]
    files = files_for(cands)
    files[cands[0].download_url], files[cands[1].download_url] = slate.read_bytes(), real.read_bytes()
    ag, src, *_ = make_agent(tmp_path, cands, files)
    ag.kinds, src.kinds = [MediaKind.video], (MediaKind.video,)
    out = ag.source(a_beat())
    assert out.status == "sourced" and out.candidate["provider_id"] == "1", out.reason
    assert out.rejections.get("no usable footage") == 1


def test_vision_judges_a_frame_of_the_footage_not_just_the_poster(tmp_path):
    """With a vision model, the frame we would use is judged too: a clip whose poster matched but whose
    footage does not is passed over."""
    from studio.sourcing.models import MediaKind, RankBatch
    from tests.test_sourcing import a_beat, cand, files_for, make_agent

    class Judge:
        def __init__(self):
            self.frames = 0

        def structured(self, *, schema, images=None, **kw):
            if schema is not RankBatch:
                raise RuntimeError("queries come from the deterministic writer here")
            from_footage = any(str(p).endswith("_frame.jpg") for p in images or [])
            self.frames += from_footage
            s = 0.05 if from_footage and "_0_frame" in str(images[0]) else 0.9
            return RankBatch(scores=[{"index": i, "intent": s, "era_place": s, "style": 0.8, "quality": 0.8,
                                      "variety": 0.8} for i in range(len(images or []))])

    clips = [_make(tmp_path / f"c{i}.mp4", ["mandelbrot=s=640x360:r=24,trim=duration=10"]) for i in range(2)]
    cands = [cand(str(i), "grounded airliners parked in desert storage").model_copy(
        update={"kind": MediaKind.video, "download_url": f"https://fakestock.test/full/{i}.mp4"}) for i in range(2)]
    files = files_for(cands)
    for c, p in zip(cands, clips, strict=True):
        files[c.download_url] = p.read_bytes()
    judge = Judge()
    ag, src, *_ = make_agent(tmp_path, cands, files, llm=judge)
    ag.kinds, src.kinds = [MediaKind.video], (MediaKind.video,)
    out = ag.source(a_beat())
    assert judge.frames >= 2
    assert out.status == "sourced" and out.candidate["provider_id"] == "1", out.reason
    assert out.rejections.get("footage misses the beat") == 1


def test_contact_sheet_shows_footage_for_a_video_pick(tmp_path):
    import json
    from PIL import Image
    from studio.sourcing.contact import sheet
    clip = _make(tmp_path / "clip.mp4", ["mandelbrot=s=640x360:r=24,trim=duration=4"])
    assets = tmp_path / "assets"
    (assets / "sourcing").mkdir(parents=True)
    (assets / "sourcing" / "b0.json").write_text(json.dumps({"beat_id": "b0", "status": "sourced", "path": str(clip),
        "score": 0.7, "candidate": {"key": "nasa:v1", "provider": "nasa", "title": "Jets", "license_name": "NASA"}}))
    res = sheet(assets, tmp_path / "sheet.jpg")
    assert res["found"] == 1
    assert list((assets / "sourcing" / "previews").glob("clip_sheet.jpg"))  # a real frame of the footage
    assert Image.open(tmp_path / "sheet.jpg").width > 300
