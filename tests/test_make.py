"""studio.make: the one command from topic to video and branded thumbnails."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image

from studio import make as mk
from studio.ledger import RightsLedger
from studio.schemas.channel import ChannelBible
from studio.schemas.ledger import LedgerEntry, LicenseType

ROOT = Path(__file__).resolve().parent.parent
BIBLE = ChannelBible.model_validate_json((ROOT / "fixtures" / "channel_business.json").read_text())


def _photo(path: Path, seed: int) -> Path:
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:720, 0:1280]
    img = np.stack([(xx * 255 // 1280), (yy * 255 // 720), np.full_like(xx, int(rng.integers(40, 200)))], -1)
    Image.fromarray(img.astype(np.uint8)).save(path)
    return path


def _sourced(work: Path, ledger: RightsLedger, beat: str, score: float | None, *, status="sourced", logo=False,
             licence="confirmed", ext=".jpg", seed=1) -> Path:
    (work / "assets" / "sourced").mkdir(parents=True, exist_ok=True)
    (work / "assets" / "sourcing").mkdir(parents=True, exist_ok=True)
    f = work / "assets" / "sourced" / f"{beat}{ext}"
    if ext == ".mp4":
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=10",
                        "-t", "2", "-pix_fmt", "yuv420p", str(f)], check=True)
    else:
        _photo(f, seed)
    rec = {"beat_id": beat, "status": status, "score": score, "path": str(f),
           "top": [{"rejected": None, "score": {"watermark_or_logo": logo}}]}
    (work / "assets" / "sourcing" / f"{beat}.json").write_text(json.dumps(rec))
    ledger.add(LedgerEntry(id=f"L-{beat}", video_id="v", beat_id=beat, asset_uri=str(f), source_url="https://example.org/x",
                           source_name="test", license_type=LicenseType.free_stock, license_detail="test licence",
                           license_status=licence))
    return f


def test_candidates_are_the_best_licensed_clean_pictures(tmp_path, conn):
    ledger = RightsLedger(conn)
    work = tmp_path / "work"
    _sourced(work, ledger, "e01", 0.80, seed=1)
    _sourced(work, ledger, "c02", 0.77, seed=2)       # cold open: small preference -> 0.82
    _sourced(work, ledger, "m01", 0.95, logo=True)    # the judge saw a logo: never on a thumbnail
    _sourced(work, ledger, "m02", 0.90, licence="lead")  # licence not confirmed
    _sourced(work, ledger, "s01", None, status="failed")
    _sourced(work, ledger, "p01", 0.85, ext=".mp4")   # a clip: frames are softer -> 0.77
    got = [b for _, b, _ in mk.thumbnail_candidates(work, ledger, "v", n=5)]
    assert got == ["c02", "e01", "p01"]


def test_a_clip_becomes_a_ledgered_frame(tmp_path, conn):
    ledger = RightsLedger(conn)
    clip = _sourced(tmp_path / "work", ledger, "p01", 0.8, ext=".mp4")
    frame = mk.still_for(clip, "p01", ledger, "v", tmp_path / "frames")
    assert frame.exists() and frame.suffix == ".jpg" and Image.open(frame).size == (640, 360)
    entry = next(e for e in ledger.for_video("v") if e.asset_uri == str(frame))
    assert entry.license_type == LicenseType.free_stock and entry.source_url == "https://example.org/x"
    assert "frame at" in entry.notes


def test_brand_thumbnails_from_the_videos_pictures(tmp_path, conn):
    ledger = RightsLedger(conn)
    work = tmp_path / "videos" / "v" / "work"
    for k, beat in enumerate(["c01", "e02", "x01"]):
        _sourced(work, ledger, beat, 0.7 + k / 10, seed=k)
    res = mk.brand_thumbnails(tmp_path, "v", BIBLE, "$21.9B IN MILES", ledger, title="t")
    assert [r["beat"] for r in res] == ["x01", "e02", "c01", None]  # three pictures, then the type-only option
    assert all(Path(r["path"]).exists() and r["issues"] == [] for r in res)
    assert (tmp_path / "videos" / "v" / "thumbnails" / "thumbnails_sheet.jpg").exists()
    # every thumbnail is ledgered as our render naming its input
    owned = [e for e in ledger.for_video("v") if e.license_type == LicenseType.owned]
    assert len(owned) == 3 and all("L-" in (e.notes or "") for e in owned)


def test_no_paper_brand_no_brand_thumbnails(tmp_path, conn):
    plain = BIBLE.model_copy(update={"brand": None})
    assert mk.brand_thumbnails(tmp_path, "v", plain, "X", RightsLedger(conn)) == []


def test_make_stops_cleanly_when_the_room_stops(tmp_path, monkeypatch):
    from studio import writers_room

    monkeypatch.setattr(writers_room, "run", lambda *a, **k: writers_room.RoomResult(
        "v-0001", None, ["ideas: 30"], "research: fewer than 8 verified claims"))
    called = []
    from studio import backend
    monkeypatch.setattr(backend, "run", lambda *a, **k: called.append(1))
    s = mk.make("topic", ROOT / "fixtures" / "channel_business.json", tmp_path, llm=object())
    assert s["stopped_at"].startswith("research") and not called
    assert json.loads((tmp_path / "make_summary.json").read_text())["stopped_at"] == s["stopped_at"]


def test_make_runs_room_then_backend_with_the_director(tmp_path, monkeypatch):
    from studio import backend, writers_room
    from studio.schemas.voice import DirectedScript

    script = DirectedScript.model_validate_json((ROOT / "fixtures" / "airlines_v2" / "directed_script.json").read_text())
    monkeypatch.setattr(writers_room, "run", lambda *a, **k: writers_room.RoomResult("v-0001", script, []))
    seen = {}

    def fake_backend(fixture, bible_path, out, **kw):
        seen.update(kw, fixture=fixture)
        return {"plan_only": True}

    monkeypatch.setattr(backend, "run", fake_backend)
    s = mk.make("topic", ROOT / "fixtures" / "channel_business.json", tmp_path, llm=object(), plan_only=True)
    assert seen["shotlist_mode"] == "director" and seen["plan_only"] is True
    assert seen["fixture"] == tmp_path.resolve() / "videos" / "v-0001"
    assert s["thumbnails"] == [] and (tmp_path / "videos" / "v-0001" / "make_summary.json").exists()


def test_make_runs_on_the_orchestrator_and_resumes(tmp_path, monkeypatch):
    """A rerun on the same --out skips the finished (paid) stages; --from and a new topic rerun what they change."""
    from studio import backend, writers_room
    from studio.schemas.voice import DirectedScript

    script = DirectedScript.model_validate_json((ROOT / "fixtures" / "airlines_v2" / "directed_script.json").read_text())
    calls = {"room": 0, "backend": 0}

    def room(*a, **k):
        calls["room"] += 1
        return writers_room.RoomResult("v-0001", script, [])

    def be(*a, **k):
        calls["backend"] += 1
        return {"qc_passed": True, "qc_issues": []}

    monkeypatch.setattr(writers_room, "run", room)
    monkeypatch.setattr(backend, "run", be)
    bible = ROOT / "fixtures" / "channel_business.json"
    quiet = dict(llm=object(), say=lambda *_: None)
    s = mk.make("topic", bible, tmp_path, **quiet)
    assert s["status"] == "LOCKED" and calls == {"room": 1, "backend": 1}
    assert (tmp_path / "STATUS.md").read_text().startswith("# STATUS: LOCKED")
    assert mk.make("topic", bible, tmp_path, **quiet)["status"] == "LOCKED" and calls == {"room": 1, "backend": 1}
    mk.make("topic", bible, tmp_path, from_stage="backend", **quiet)
    assert calls == {"room": 1, "backend": 2}
    mk.make("another topic", bible, tmp_path, **quiet)
    assert calls == {"room": 2, "backend": 2}  # the room reran; it wrote the same script, so the back end is cached


def test_make_needs_repair_when_final_qc_fails_but_still_makes_thumbnails(tmp_path, monkeypatch):
    from studio import backend, writers_room
    from studio.schemas.voice import DirectedScript

    script = DirectedScript.model_validate_json((ROOT / "fixtures" / "airlines_v2" / "directed_script.json").read_text())
    monkeypatch.setattr(writers_room, "run", lambda *a, **k: writers_room.RoomResult("v-0001", script, []))
    monkeypatch.setattr(backend, "run", lambda *a, **k: {"qc_passed": False, "qc_issues": [
        {"severity": "major", "check": "dead_air", "message": "2.1 s of black"}]})
    s = mk.make("topic", ROOT / "fixtures" / "channel_business.json", tmp_path, llm=object(), say=lambda *_: None)
    assert s["status"] == "NEEDS_REPAIR" and any("dead_air" in r for r in s["reasons"])
    assert s["thumbnails"] == [] and s["backend"]["qc_passed"] is False


def test_python_m_studio_make_is_the_orchestrated_make(tmp_path, monkeypatch, capsys):
    from studio import __main__ as cli
    from studio import writers_room

    monkeypatch.setattr(writers_room, "run", lambda *a, **k: writers_room.RoomResult("v-0001", None, [], "research: x"))
    monkeypatch.setattr("sys.argv", ["studio", "make", "a topic", "--bible", str(ROOT / "fixtures" / "channel_business.json"),
                                     "--out", str(tmp_path / "r")])
    monkeypatch.setattr("studio.llm.make_llm", lambda *a, **k: object())
    assert cli.main() == 3  # NEEDS_REPAIR: the room stopped
    assert json.loads(capsys.readouterr().out)["stopped_at"] == "research: x"
