"""One command, topic to finished video: the writers' room (script lab when the channel has a voice),
the back end with the director's shot list, real sourcing, render and QC, then branded thumbnails
made from the video's own best licensed pictures.

    python -m studio.make "how airlines borrowed against their frequent-flyer miles" \\
        --bible fixtures/channel_business.json --out runs/miles

    --plan-only    stop before the render (script, voice, shot list, sourcing, plan): minutes, cents
    --topic-file   read the topic / research notes from a file instead

Outputs under <out>/videos/<id>/: directed_script.json, <id>.mp4, captions, contact sheets, QC report,
thumbnails/ (one per picture, plus a sheet), make_summary.json. Every step's spend is in <out>/studio.db.
"""

from __future__ import annotations

import argparse
import json
import logging
import subprocess
from pathlib import Path

from .ledger import RightsLedger, new_id
from .schemas.channel import ChannelBible
from .schemas.packaging import ThumbConcept

log = logging.getLogger("studio.make")

VIDEO_EXT = {".mp4", ".mov", ".webm", ".mkv"}


def thumbnail_candidates(work: Path, ledger: RightsLedger, vid: str, *, n: int = 3) -> list[tuple[Path, str, float]]:
    """The video's own sourced pictures, best first: (path, beat id, score). Only confirmed licences, no
    picture the judge flagged for a watermark or logo; photos before clips (a frame is softer); cold-open
    beats get a small preference (they carry the video's promise)."""
    entries = {Path(e.asset_uri).name: e for e in ledger.for_video(vid) if e.license_status == "confirmed"}
    out = []
    for rec_file in sorted((work / "assets" / "sourcing").glob("*.json")):
        rec = json.loads(rec_file.read_text())
        if rec.get("status") == "failed" or rec.get("score") is None:
            continue
        beat = rec["beat_id"]
        files = sorted((work / "assets" / "sourced").glob(f"{beat}.*"))
        files = [f for f in files if f.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"} | VIDEO_EXT]
        if not files or files[0].name not in entries:
            continue
        top = next((t for t in rec.get("top") or [] if not t.get("rejected")), None)
        if top and (top.get("score") or {}).get("watermark_or_logo"):
            continue
        score = float(rec["score"]) + (0.05 if beat.startswith("c") else 0.0) - (0.08 if files[0].suffix.lower() in VIDEO_EXT else 0)
        out.append((files[0], beat, score))
    out.sort(key=lambda t: -t[2])
    return out[:n]


def still_for(path: Path, beat: str, ledger: RightsLedger, vid: str, outdir: Path) -> Path:
    """A still to put on a thumbnail: the picture itself, or a frame from 40% into a clip, ledgered as a
    derivative of the clip's entry (same licence, its own record) so the thumbnail's inputs all have entries."""
    if path.suffix.lower() not in VIDEO_EXT:
        return path
    outdir.mkdir(parents=True, exist_ok=True)
    frame = outdir / f"{beat}_frame.jpg"
    dur = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout.strip()  # unreadable: fail, don't guess
    at = float(dur or 2) * 0.4
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{at:.2f}", "-i", str(path), "-frames:v", "1",
                    "-q:v", "2", str(frame)], check=True)
    src = next(e for e in ledger.for_video(vid) if Path(e.asset_uri).name == path.name)
    ledger.add(src.model_copy(update={"id": new_id(), "asset_uri": str(frame),
                                      "notes": f"frame at {at:.1f}s of {path.name} (thumbnail); {src.notes or ''}"}))
    return frame


def brand_thumbnails(out: Path, vid: str, bible: ChannelBible, text: str, ledger: RightsLedger, *,
                     title: str = "", n: int = 3) -> list[dict]:
    """Thumbnail options in the channel's brand from the video's best pictures, plus a type-only option
    when the text has a figure. Each is QC'd at phone size; the sheet shows them side by side."""
    from .brand import thumbnail_grammar
    from .brand_board import tile
    from .packaging import qc_thumbnail
    from . import verified_data as vd
    from .thumbnail_render import render_concept, typographic

    grammar = thumbnail_grammar(bible)
    if grammar is None:
        log.info("thumbnails: the channel has no paper brand; the art-directed packaging stage handles it")
        return []
    work = out / "videos" / vid / "work"
    tdir = out / "videos" / vid / "thumbnails"
    words = text.split()[: grammar.max_words + 1]
    text = " ".join(words)
    results = []
    for k, (path, beat, score) in enumerate(thumbnail_candidates(work, ledger, vid, n=n)):
        still = still_for(path, beat, ledger, vid, tdir / "frames")
        c = ThumbConcept(id=f"t{k + 1}-{beat}", archetype="object", proposition=title or text, title=title or text,
                         thumbnail_text=text, visual=f"the {beat} picture", asset_route="authentic_photo",
                         delivers_in_cut=f"beat {beat}")
        r = render_concept(c, grammar, tdir, video_id=vid, ledger=ledger, asset=still, seed=k + 2)
        issues = qc_thumbnail(r.meta, grammar) if r.meta else []
        results.append({"path": r.path, "beat": beat, "score": round(score, 3), "issues": [i.check for i in issues]})
    if any(vd.parse_number(w) is not None for w in words):
        c = ThumbConcept(id="t-type", archetype="number", proposition=title or text, title=title or text,
                         thumbnail_text=text, visual="the figure as the picture", asset_route="typographic",
                         delivers_in_cut="the figure's reveal")
        results.append({"path": str(typographic(c, grammar, tdir / "t-type.jpg")), "beat": None, "score": None,
                        "issues": []})
    if results:
        tile([Path(r["path"]) for r in results], tdir / "thumbnails_sheet.jpg", cols=2, width=640)
    return results


def make(topic: str, bible_path: Path, out: Path, *, video_id: str = "v-0001", plan_only: bool = False,
         budget_usd: float = 25.0, llm=None, script_engine: str | None = None) -> dict:
    """script_engine: "story" (Story Engine v4, the default) or "legacy" (the script lab); env STUDIO_SCRIPT_ENGINE."""
    import os

    from . import backend, writers_room
    from .costlog import CostLog
    from .db import connect
    from .llm import make_llm

    out = out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    bible = ChannelBible.model_validate_json(bible_path.read_text())
    llm = llm or make_llm(CostLog(connect(out / "studio.db")))
    engine = script_engine or os.environ.get("STUDIO_SCRIPT_ENGINE", "story")
    room = writers_room.run(llm, bible, topic, out=out, video_id=video_id, engine=engine)
    summary: dict = {"video_id": video_id, "writers_room": {"stopped_at": room.stopped_at, "log": room.log}}
    if room.script is None:
        summary["stopped_at"] = room.stopped_at or "writers' room produced no script"
        (out / "make_summary.json").write_text(json.dumps(summary, indent=2))
        return summary
    vdir = out / "videos" / video_id
    summary["backend"] = backend.run(vdir, bible_path, out, budget_usd=budget_usd, shotlist_mode="director",
                                     plan_only=plan_only)
    conn = connect(out / "studio.db")
    from .store import ArtifactNotFound, ArtifactStore
    try:
        concept = ArtifactStore(conn, out).get(video_id, "packaging")
    except ArtifactNotFound:
        concept = None
    text = getattr(concept, "thumbnail_text", "") or room.script.title
    summary["thumbnails"] = brand_thumbnails(out, video_id, bible, text, RightsLedger(conn),
                                             title=getattr(concept, "title", room.script.title))
    summary["title"] = getattr(concept, "title", room.script.title)
    vdir.mkdir(parents=True, exist_ok=True)
    (vdir / "make_summary.json").write_text(json.dumps(summary, indent=2, default=str))
    return summary


def main(argv: list[str] | None = None) -> int:
    from .config import load_env
    load_env()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("topic", nargs="?", default="", help="the topic, angle or research notes")
    ap.add_argument("--topic-file", type=Path)
    ap.add_argument("--bible", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--video-id", default="v-0001")
    ap.add_argument("--budget", type=float, default=25.0, help="media budget (US$) for the asset router")
    ap.add_argument("--plan-only", action="store_true")
    a = ap.parse_args(argv)
    topic = a.topic_file.read_text() if a.topic_file else a.topic
    if not topic.strip():
        ap.error("give a topic or --topic-file")
    from .backend import setup_logging
    setup_logging()
    print(json.dumps(make(topic, a.bible, a.out, video_id=a.video_id, plan_only=a.plan_only, budget_usd=a.budget),
                     indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
