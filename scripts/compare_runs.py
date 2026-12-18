"""Side-by-side QC of two renders of the same video (e.g. v1 vs the v1.1 re-cut).

    python scripts/compare_runs.py runs/airlines runs/airlines_v2 --video biz-0001 --out deliverables/compare

Re-measures both videos with the current checks (so the numbers are like for like), writes
compare.json, compare.md and a stacked contact sheet.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from studio import frames  # noqa: E402
from studio.agents.final_qc import visual_changes, visual_shares  # noqa: E402
from studio.db import connect  # noqa: E402
from studio.schemas.shotlist import ShotType  # noqa: E402
from studio.run.artifacts import ArtifactStore  # noqa: E402


def measure(run: Path, vid: str) -> dict:
    conn = connect(run / "studio.db")
    store = ArtifactStore(conn, run)
    sl = store.get(vid, "shot_list")
    vdir = run / "videos" / vid
    summary = json.loads((vdir / "run_summary.json").read_text())
    scan = frames.scan(vdir / f"{vid}.mp4")
    m = summary.get("qc_metrics", {})
    n_types: dict[str, int] = {}
    for b in sl.beats:
        n_types[b.shot.type.value] = n_types.get(b.shot.type.value, 0) + 1
    sh = visual_shares(sl)
    return {
        "run": str(run.relative_to(ROOT)) if run.is_relative_to(ROOT) else str(run),
        "schema_version": json.loads(sorted((vdir / "shot_list").glob("v*.json"))[-1].read_text()).get("schema_version", "1.0"),
        "duration_s": round(sl.duration, 1), "beats": len(sl.beats),
        "avg_shot_s": round(sl.duration / len(sl.beats), 2),
        "visual_changes_per_min": round(visual_changes(sl) / (sl.duration / 60), 1),
        "text_card_share": sh["text_card"], "graphic_share": sh["graphic"],
        "composited_graphic_share": sh["composited_graphic"],
        "real_media_share": sh["real_media"], "stylized_share": sh["stylized"],
        "slide_frame_share": scan["slide_share"],
        "dead_runs": len(scan["dead_runs"]), "longest_dead_s": scan["longest_dead_s"],
        "dead_seconds": round(sum(b - a for a, b in scan["dead_runs"]), 2),
        "relevance_mean": m.get("relevance_mean", -1) if m.get("relevance_mean", -1) >= 0 else "not run (no Claude credentials)",
        "integrated_lufs": m.get("lufs", m.get("integrated_lufs")),
        "voice": summary.get("voice", {"provider": "espeak-ng", "method": "chunked"}),
        "acts": len(getattr(sl, "acts", []) or []),
        "word_synced_moments": sum(len(b.sync) for b in sl.beats),
        "overlays_on_media": sum(len(b.shot.graphic_overlays) for b in sl.beats),
        "sfx_cues": len(summary.get("sound", {}).get("sfx", [])) if isinstance(summary.get("sound"), dict) else 0,
        "beat_types": n_types,
        "qc_passed": summary.get("qc_passed"),
        "real_media_note": "library/ is empty: real-media beats fell back to stand-in stills"
        if not any(b.shot.type in (ShotType.stock, ShotType.editorial, ShotType.archival) for b in sl.beats) else "",
    }


ROWS = [("Full-screen text cards (share of runtime)", "text_card_share", "pct", "≤10%"),
        ("All coded graphics", "graphic_share", "pct", "≤25%"),
        ("  of which composited over media", "composited_graphic_share", "pct", ""),
        ("Real media", "real_media_share", "pct", ""),
        ("Stylized stills / stand-ins", "stylized_share", "pct", ""),
        ("Slide-like frames (frame detector)", "slide_frame_share", "pct", "≤10%"),
        ("Dead-frame runs", "dead_runs", "int", "0"),
        ("Longest dead run (s)", "longest_dead_s", "num", "<0.5"),
        ("Relevance (Claude vision, mean)", "relevance_mean", "raw", "≥0.6"),
        ("Beats", "beats", "int", ""), ("Average shot (s)", "avg_shot_s", "num", ""),
        ("Visual changes / min", "visual_changes_per_min", "num", ""),
        ("Acts (music changes)", "acts", "int", ""), ("Word-synced moments", "word_synced_moments", "int", ""),
        ("Overlays on media", "overlays_on_media", "int", ""), ("Designed SFX cues", "sfx_cues", "int", ""),
        ("Integrated loudness (LUFS)", "integrated_lufs", "num", "−14 ±1"), ("Duration (s)", "duration_s", "num", "")]


def fmt(v, kind):
    if v is None:
        return "–"
    if kind == "pct" and isinstance(v, (int, float)):
        return f"{v:.0%}"
    if kind == "num" and isinstance(v, (int, float)):
        return f"{v:.2f}".rstrip("0").rstrip(".")
    return str(v)


def stack_sheets(a: Path, b: Path, out: Path, la: str, lb: str) -> Path:
    ia, ib = Image.open(a).convert("RGB"), Image.open(b).convert("RGB")
    w = max(ia.width, ib.width)
    bar = 56
    canvas = Image.new("RGB", (w, ia.height + ib.height + 2 * bar), (16, 16, 18))
    d = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 30)
    except OSError:
        font = ImageFont.load_default()
    d.text((16, 12), la, fill=(240, 240, 240), font=font)
    canvas.paste(ia, (0, bar))
    d.text((16, bar + ia.height + 12), lb, fill=(240, 200, 120), font=font)
    canvas.paste(ib, (0, 2 * bar + ia.height))
    canvas.save(out, quality=88)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("before", type=Path)
    ap.add_argument("after", type=Path)
    ap.add_argument("--video", default="biz-0001")
    ap.add_argument("--out", type=Path, default=ROOT / "deliverables" / "compare")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    before, after = measure(a.before.resolve(), a.video), measure(a.after.resolve(), a.video)
    (a.out / "compare.json").write_text(json.dumps({"before": before, "after": after}, indent=2))
    lines = [f"# {a.video}: before vs after (re-measured with the v1.1 checks)", "",
             "| Metric | Before (v1) | After (v1.1 re-cut) | Target |", "|---|---|---|---|"]
    for label, key, kind, target in ROWS:
        lines.append(f"| {label} | {fmt(before.get(key), kind)} | {fmt(after.get(key), kind)} | {target} |")
    lines += ["", f"Voice before: `{before['voice']}`  ", f"Voice after: `{after['voice']}`", ""]
    for tag, r in (("Before", before), ("After", after)):
        lines.append(f"{tag} beat types: " + ", ".join(f"{k} {v}" for k, v in sorted(r["beat_types"].items())))
    (a.out / "compare.md").write_text("\n".join(lines) + "\n")
    stack_sheets(a.before / "videos" / a.video / "contact_sheet.jpg", a.after / "videos" / a.video / "contact_sheet.jpg",
                 a.out / "contact_sheets_side_by_side.jpg", "BEFORE · v1", "AFTER · v1.1 re-cut")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
