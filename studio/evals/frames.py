"""Frames suite: render QC on a fixed sample of real shots, so a fixed render defect cannot silently come back.

The fixtures (fixtures/evals/frames/<film>.plan.json) are cut from the render plans of three films: the salad
pilot, ep01 and ep02. Each holds about ten shots, picked because each one once showed a defect the QC now catches
(SHOTS names the defect class per shot). Every shot keeps the beat before it when the two were contiguous in the
film, so the join between them (cut_qc.join_findings) and any carry or transition into the shot render as they did.
The clips are re-timed end to end, with their captions and chapter tags shifted along. Every shot is a graphic beat
the renderer draws itself: no photo, clip or print, so the fixtures carry no third-party picture and the suite needs
nothing but the renderer and its fonts.

`run` renders each shot's probe frames (geometry_qc.sample_frames: the cut and the frame before it, the entrance,
the middle of a transition, the settled frame; a join is only probed where the beat before is the film's own),
runs geometry_qc.geometry_findings (which includes cut_qc's join checks) and counts findings per check. One case per
film; every count is `lower` with tolerance 0, so any check finding more than the frozen baseline fails.

Offline and $0: three `renderer/layout.mjs` processes in parallel, about 2 minutes. Marked `render`, so it is not
part of tier 0 (`python -m studio.evals` without `--suite frames`) or the default pytest run.

Re-freezing (a new shot, a re-planned film) and accepting new counts both need a written reason, kept in
fixtures/evals/frames/meta.json and in the baseline: see docs/EVALS.md.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .core import FIXTURES, ROOT, Case, Metric

DIR = FIXTURES / "frames"
FILMS = ("salad", "ep01", "ep02")

# film -> {beat id in the film's plan: the defect class it guards}. The beat before each shot comes along on its own.
SHOTS: dict[str, dict[str, str]] = {
    "ep02": {
        "u001": "calendar: clipped glyphs at the frame edge",
        "u006": "timeline: label collisions",
        "u007": "hero on the desk: caption cover on the entrance",
        "u024": "ticket insert: echo sub, caption cover",
        "u028": "quote: column flush left of its block (lopsided)",
        "u038": "bleed hero: bottom-heavy (lopsided), bleed figure",
        "u039": "receipt: the amount reads whole on the cut",
        "u046": "figure carry: $356,000 dissolving into 38,000,000 (text_dissolve)",
        "u049": "spine: $USPENDED stamp over its host, infinity glyph ink",
        "u062": "spine: balance counts only the ink on screen",
        "u066": "figure carry: 3 dissolving into 19% (text_dissolve)",
        "u074": "spine: lopsided cut-in",
        "u118": "ledger: row order, money column",
    },
    "ep01": {
        "u006": "signature insert: covered part",
        "u029": "money pipe: label runs (label_run), covered parts, framing balance",
        "u030": "ticket after the pipe: bleed, join",
        "u032": "unit grid: lopsided",
        "u033": "money pipe after the grid: join pop",
        "u034": "money pipe: the seal hanging off the edge mid-drift (part_cut)",
        "u037": "money pipe: FLIGHTS under the chapter tag (under_chrome)",
        "u040": "money pipe: CHASE 40% off the edge (part_cut)",
        "u049": "money pipe: the box rising under the caption on its word (under_chrome)",
        "u041": "bar chart: label collisions, balance",
        "u067": "quote: column flush left (lopsided)",
        "u078": "quote: centring",
        "u088": "running ledger: clipped rows",
    },
    "salad": {
        "u006": "doc quote on the desk page: caption cover on the cut frame",
        "u011": "ledger without a label: centred amount",
        "u018": "case file: clipped tab text",
        "u023": "spine to spine: join_jump",
        "u024": "engraved hero after a spine: join",
        "u071": "signature insert: hit insert blank cut",
        "u079": "bleed hero $8M: echo subs, bleed",
        "u098": "scale chart: lopsided",
        "u110": "comparison: label collisions",
        "u113": "scale chart: declared lean (data-balance=scale)",
        "u135": "figure carry into a hero (text_dissolve)",
    },
}
PAD = 0          # frames between clips (none: a clip's first beat cuts in, and its join is never probed)
_KEEP = ("schema_version", "video_id", "fps", "width", "height", "palette", "typography", "burn_in_captions",
         "caption_style", "caption_preset", "emphasis", "graphics", "texture", "brand", "stage", "motion")


# ------------------------------------------------------------------------------------------ freeze

def _drawn(b: dict | None) -> bool:
    """A graphic beat the renderer draws itself: no photo, clip, print or other file behind it."""
    if not b or b.get("kind") != "graphic" or not b.get("graphic"):
        return False
    s = json.dumps(b).lower()
    return not any(x in s for x in ('.jpg"', '.jpeg"', '.png"', '.webp"', '.mp4"', '.mov"', '.svg"', '.gif"'))


def cut_plan(plan: dict, shots: dict[str, str]) -> tuple[dict, list[str]]:
    """The fixture plan: each shot (with the beat before it, when contiguous and drawn) re-timed end to end."""
    beats = sorted(plan["beats"], key=lambda b: b["start_frame"])
    ix = {b["id"]: i for i, b in enumerate(beats)}
    missing = [s for s in shots if s not in ix]
    if missing:
        raise SystemExit(f"{plan.get('video_id')}: shots not in the plan: {missing}")
    want: list[int] = []
    for s in shots:
        i = ix[s]
        if not _drawn(beats[i]):
            raise SystemExit(f"{s} is not a drawn graphic beat (a photo, clip or print would put a picture in git)")
        p = beats[i - 1] if i else None
        if p and _drawn(p) and p["start_frame"] + p["duration_frames"] == beats[i]["start_frame"]:
            want.append(i - 1)
        want.append(i)
    want = sorted(set(want))
    clips: list[list[int]] = []
    for i in want:
        if clips and clips[-1][-1] == i - 1 and beats[i - 1]["start_frame"] + beats[i - 1]["duration_frames"] == \
                beats[i]["start_frame"]:
            clips[-1].append(i)
        else:
            clips.append([i])
    out_beats, caps, chapters, firsts, t = [], [], [], [], 0
    chap = (plan.get("stage") or {}).get("chapters") or []
    for c in clips:
        a, z = beats[c[0]]["start_frame"], beats[c[-1]]["start_frame"] + beats[c[-1]]["duration_frames"]
        d = t - a
        for k, i in enumerate(c):
            b = json.loads(json.dumps(beats[i]))
            b["start_frame"] += d
            if k == 0:   # the clip's first beat follows another film's shot: cut in, carry nothing
                b["transition_in"] = "hard_cut"
                b.pop("carry", None)
                firsts.append(b["id"])
            out_beats.append(b)
        for cap in plan.get("captions") or []:
            if cap["start_frame"] < z and cap["end_frame"] > a:
                x = json.loads(json.dumps(cap))
                x["start_frame"], x["end_frame"] = max(a, x["start_frame"]) + d, min(z, x["end_frame"]) + d
                x["words"] = [{**w, "start_frame": max(a, w["start_frame"]) + d, "end_frame": min(z, w["end_frame"]) + d}
                              for w in x.get("words") or [] if w["start_frame"] < z and w["end_frame"] > a]
                caps.append(x)
        chapters += [{**h, "start_frame": h["start_frame"] + d} for h in chap if a <= h["start_frame"] < z]
        t = z + d + PAD
    out = {k: json.loads(json.dumps(plan[k])) for k in _KEEP if k in plan}
    out["stage"] = {**(out.get("stage") or {}), "chapters": chapters}
    out.update(duration_frames=t, beats=out_beats, captions=caps, sequences=[])
    return out, firsts


def freeze_frames(sources: dict[str, Path], reason: str) -> list[Path]:
    """Cut the fixture plans from full render plans ({film: plan.json}); films not given keep their fixture."""
    if not (reason or "").strip():
        raise SystemExit("freeze frames needs --reason: why the frozen shots change (it is kept in meta.json)")
    DIR.mkdir(parents=True, exist_ok=True)
    meta_p = DIR / "meta.json"
    meta = json.loads(meta_p.read_text()) if meta_p.exists() else {"films": {}, "log": []}
    out = []
    for film, src in sources.items():
        if film not in SHOTS:
            raise SystemExit(f"unknown film {film!r} (have {', '.join(FILMS)})")
        plan, firsts = cut_plan(json.loads(Path(src).read_text()), SHOTS[film])
        blob = json.dumps(plan)
        if any(x in blob for x in ("/home/", "/tmp/", "/Users/", "@")):
            raise SystemExit(f"{film}: the cut plan holds a local path or an address; fix the source first")
        p = DIR / f"{film}.plan.json"
        p.write_text(json.dumps(plan, indent=None, separators=(",", ":")) + "\n")
        meta["films"][film] = {"shots": SHOTS[film], "clip_firsts": firsts, "beats": len(plan["beats"]),
                               "frames": plan["duration_frames"]}
        out.append(p)
    meta["log"].append({"t": time.strftime("%Y-%m-%d"), "films": sorted(sources), "reason": reason.strip()})
    meta_p.write_text(json.dumps(meta, indent=1) + "\n")
    return [*out, meta_p]


# ------------------------------------------------------------------------------------------ run

def probe_frames(plan: dict, film: str) -> dict[int, str]:
    """The shots' probe frames ({frame: beat id}); a clip's first beat has no join to probe (the frame before it is
    another shot's)."""
    from ..editorial.geometry_qc import sample_frames
    meta = json.loads((DIR / "meta.json").read_text())["films"][film]
    shots, firsts = set(meta["shots"]), set(meta["clip_firsts"])
    starts = {b["id"]: b["start_frame"] for b in plan["beats"]}
    return {f: b for f, b in sample_frames(plan).items()
            if b in shots and not (b in firsts and f in (starts[b] - 1, starts[b]))}


def _public(tmp: Path) -> Path:
    """A public dir with only what drawn graphics read (the fonts and the map shapes), so the bundle stays small."""
    pub = tmp / "public"
    pub.mkdir()
    for d in ("fonts", "geo"):
        src = ROOT / "renderer" / "public" / d
        if src.exists():
            os.symlink(src, pub / d)
    return pub


def render_film(film: str, tmp: Path) -> tuple[dict, dict, dict, float]:
    from ..editorial.geometry_qc import run_geometry
    plan_p = DIR / f"{film}.plan.json"
    plan = json.loads(plan_p.read_text())
    frames = probe_frames(plan, film)
    work = tmp / film
    work.mkdir()
    _, geo, secs = run_geometry(plan_p, work, public=_public(work), frames=sorted(frames), timeout=900)
    return plan, frames, geo, secs


def film_case(film: str, plan: dict, frames: dict[int, str], geo: dict, secs: float) -> Case:
    from ..editorial.geometry_qc import geometry_findings
    shots = set(SHOTS[film])
    found = [f for f in geometry_findings(plan, geo) if f.beat in shots or f.check == "geometry_probe"]
    by = Counter(f.check for f in found)
    major = sum(1 for f in found if f.severity == "major")
    metrics = [Metric("findings", len(found), "lower", 0, "; ".join(f"{f.beat} {f.check}" for f in found[:6])),
               Metric("major", major, "lower", 0)]
    metrics += [Metric(f"check.{k}", v, "lower", 0) for k, v in sorted(by.items())]
    metrics += [Metric("frames_probed", len(geo.get("frames") or {}), "equal", 0, f"of {len(frames)} asked"),
                Metric("shots", len(shots), "equal", 0)]
    info = {"seconds": round(secs, 1),
            "findings": [{"beat": f.beat, "check": f.check, "severity": f.severity, "detail": f.detail[:160]}
                         for f in found]}
    return Case(film, metrics, info)


def run(*, cases: set[str] | None = None, keep: Path | None = None) -> list[Case]:
    """Render and score each film (in parallel). `keep`: leave the sidecars there instead of a temp dir."""
    films = [f for f in FILMS if not cases or f in cases]
    tmp = Path(keep) if keep else Path(tempfile.mkdtemp(prefix="evals-frames-"))
    tmp.mkdir(parents=True, exist_ok=True)
    try:
        with ThreadPoolExecutor(max_workers=len(films) or 1) as ex:
            done = list(ex.map(lambda f: render_film(f, tmp), films))
        out = [film_case(f, *r) for f, r in zip(films, done, strict=True)]
    finally:
        if not keep:
            shutil.rmtree(tmp, ignore_errors=True)
    # a check that no film finds still gets a 0 in every film, so the first finding of a new kind fails the suite
    names = sorted({m.name for c in out for m in c.metrics if m.name.startswith("check.")} | {f"check.{k}" for k in known_checks()})
    for c in out:
        have = {m.name for m in c.metrics}
        c.metrics += [Metric(n, 0, "lower", 0) for n in names if n not in have]
    return out


def known_checks() -> tuple[str, ...]:
    """Every check the frames can report (geometry_qc's own, cut_qc's sidecar joins and the probe's failures): each
    is pinned, at 0 where nothing finds it today."""
    from ..editorial.geometry_qc import OWNER
    return tuple(sorted({*OWNER, "join_jump", "join_pop", "join_drop", "geometry_probe"}))
