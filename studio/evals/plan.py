"""Plan suite: the shot planner on frozen inputs, the plan lint and the pixel QC on a frozen slice of ep01.

Cases (inputs under fixtures/evals/plan/):

- `planner_ep01`: the planner (studio.planner.plan.plan_shots, no CLIP, no model labels) on ep01's script lab with
  frozen word timings and a frozen, file-less asset library. Scores the ShotPlan it makes: blocking lint findings,
  relaxed constraints, sourcing send-backs, move variety, family balance, camera design, the look system's range
  violations. This is the case that moves when the planner (or look.py, or variety.yaml) changes.
- `picture_entities`: named-entity relevance of real pictures on hand-labelled (line, picture) pairs over the
  planner_ep01 inputs, with the review's "Goldman Sachs HQ, 2024" photo that illustrated "a United bankruptcy". A
  picture that names one company may not illustrate a line naming another unless a fact of the line's paragraph
  links them.
- `slice_v91_lint`: the plan lint on the frozen v9.1 render plan for ep01 3:20-4:50 (the slice the v8/v9/v9.1
  comparison used). Moves when the lint or the rules change, or when a new plan for the slice is scored with --plan.
- `slice_v91_pixels`: pixel QC (D1 occupancy, D3 static holds, M1 monotony, V3, T4) on frozen 192x108 / 4 fps
  samples of the v9.1 slice. Frames of beats that show third-party media are stored as a 16x9 mosaic of mean
  colours (no picture survives), coded-graphic frames are quantised to steps of 8; so the numbers sit near, not on,
  the full-picture reference (out/ep01/v91_vs_v9_vs_v8_slice_qc.json, kept in meta.json). Score a fresh render of
  the slice with --video.
"""
from __future__ import annotations

import io
import json
import lzma
import re
from collections import Counter
from pathlib import Path

import numpy as np

from .core import FIXTURES, Case, Metric

DIR = FIXTURES / "plan"
SLICE = (200.0, 290.0)
MEDIA = re.compile(r"\.(jpe?g|png|webp|gif|tiff?|mp4|mov|webm)\b", re.I)
MOSAIC = (9, 16)   # rows, columns of the redaction mosaic
QUANT = 8


# ------------------------------------------------------------------------------------------ planner case

def load_planner_inputs(d: Path | None = None):
    """The planner's Inputs from the frozen lab files, words and asset list."""
    from ..planner.inputs import load_lab_episode
    from ..planner.model import Asset
    d = d or DIR / "planner_ep01"
    meta = json.loads((d / "meta.json").read_text())
    inp = load_lab_episode(d, d, video_id=meta["video_id"], title=meta["title"], manifests=[],
                           sources=d / "sources.json", diagram=meta.get("diagram", "money_pipe"))
    for a in json.loads((d / "assets.json").read_text()):
        a = dict(a)
        a["file"] = d / "media" / a["file"]   # never read: planning reads text, not pixels
        a["windows"] = [tuple(w) for w in a.get("windows") or []]
        inp.assets.append(Asset(**a))
    return inp


def run_planner(inp=None, *, beam: int = 16):
    from ..planner.plan import plan_shots
    inp = inp or load_planner_inputs()
    sp, rep = plan_shots(inp, beam=beam, embed=False, say=lambda *_: None)
    return sp, rep, inp


def shotplan_metrics(sp, findings, stats: dict) -> list[Metric]:
    sev = Counter(f.severity for f in findings)
    moves = Counter(s.move for s in sp.shots)
    n = max(1, len(sp.shots))
    fam = stats.get("family_share") or sp.stats.get("family_share") or {}
    worlds = sp.stats.get("worlds") or {}
    prov = stats.get("provenance_share") or {}
    checks = Counter(f.check for f in findings if f.severity in ("critical", "major"))
    out = [
        Metric("lint_blocking", sev.get("critical", 0) + sev.get("major", 0), "lower", 0,
               "critical + major plan-lint findings: " + ", ".join(f"{k} {v}" for k, v in sorted(checks.items()))),
        Metric("lint_minor", sev.get("minor", 0), "lower", 2),
        Metric("relaxed_constraints", len(sp.violations), "lower", 1),
        Metric("sendbacks", len(sp.sendbacks), "lower", 0),
        Metric("distinct_moves", len(moves), "higher", 1),
        Metric("top_move_share", max(moves.values()) / n if moves else 1.0, "lower", 0.03),
        Metric("family_share_max", max(fam.values()) if fam else 1.0, "lower", 0.03),
        Metric("designed_camera_share", stats.get("designed_camera_share", 0.0), "higher", 0.05),
        Metric("real_picture_share", prov.get("real", 0.0), "higher", 0.03),
        Metric("world_violations", len(worlds.get("violations") or []), "lower", 0),
        Metric("shots", len(sp.shots), "equal", 8, "shot count drifts with the planner; a big swing is a red flag"),
    ]
    return out


def case_planner(shotplan=None, inp=None) -> Case:
    """Run the planner (or score a given ShotPlan against the same inputs)."""
    from ..editorial.variety import load_rules
    from ..planner.plan import lint_shotplan
    inp = inp or load_planner_inputs()
    if shotplan is None:
        sp, _, _ = run_planner(inp)
    else:
        sp = shotplan
    found, stats = lint_shotplan(sp, inp, load_rules())
    return Case("planner_ep01", shotplan_metrics(sp, found, stats),
                {"shots": len(sp.shots), "runtime_s": sp.duration_s})


# ------------------------------------------------------------------------------------------ picture entities

def case_picture_entities(d: Path | None = None) -> Case:
    """Named-entity relevance of real pictures (studio/planner/moves.py Matcher.entity_conflict) on hand-labelled
    (line, picture) pairs over the planner_ep01 inputs, plus the picture from the worlds-slice review ("Goldman
    Sachs HQ, 2024" over "a United bankruptcy"). `wrong_offered`: a picture labelled wrong for its line is still a
    candidate for it; `right_ruled_out`: a picture labelled right is ruled out by the entity rule."""
    from ..editorial.variety import load_rules
    from ..planner.intent import extract
    from ..planner.model import Asset
    from ..planner.search import Planner
    from ..planner.units import make_units
    d = d or DIR / "picture_entities"
    spec = json.loads((d / "cases.json").read_text())
    inp = load_planner_inputs()
    for a in spec["extra_assets"]:
        inp.assets.append(Asset(**{**a, "file": d / "media" / a["file"]}))
    units = make_units(inp)
    extract(inp, units)
    P = Planner(inp, units, load_rules(), beam=1)
    assets = {a.id: a for a in inp.assets}
    wrong, blocked, missing = [], [], []
    for pr in spec["pairs"]:
        u = next((x for x in units if pr["line"] in x.display or pr["line"] in x.text), None)
        if u is None:
            missing.append(pr["line"])
            continue
        offered = any((c.asset or "").split("@")[0] in (f"photo:{pr['picture']}", f"clip:{pr['picture']}")
                      for c in P.static[u.idx])
        if not pr["allowed"] and offered:
            wrong.append(f"{u.id} {pr['picture']}")
        if pr["allowed"] and P.M.entity_conflict(u, assets[pr["picture"]]):
            blocked.append(f"{u.id} {pr['picture']}")
    return Case("picture_entities", [
        Metric("wrong_offered", len(wrong), "lower", 0, "; ".join(wrong)),
        Metric("right_ruled_out", len(blocked), "lower", 0, "; ".join(blocked)),
        Metric("pairs_unplaced", len(missing), "equal", 0, "labelled lines not found in the units"),
        Metric("pairs", len(spec["pairs"]), "equal", 0),
    ], {"wrong": wrong, "blocked": blocked})


# ------------------------------------------------------------------------------------------ the slice

def slice_plan(plan: dict, a: float, b: float) -> dict:
    """A render plan cut to [a, b) seconds: beats clipped and shifted to start at 0, syncs, captions, chapters and
    sequences re-based. A beat cut at its head loses its carry and enters on a hard cut."""
    fps = plan["fps"]
    A, B = round(a * fps), round(b * fps)
    out = dict(plan)
    beats = []
    for x in sorted(plan["beats"], key=lambda x: x["start_frame"]):
        s, e = x["start_frame"], x["start_frame"] + x["duration_frames"]
        if e <= A or s >= B:
            continue
        y = json.loads(json.dumps(x))
        cut = max(0, A - s)
        y["start_frame"] = max(s, A) - A
        y["duration_frames"] = min(e, B) - max(s, A)
        y["sync"] = [dict(z, frame=z["frame"] - cut) for z in (x.get("sync") or [])
                     if 0 <= z["frame"] - cut < y["duration_frames"]]
        if cut:
            y["carry"] = None
            y["transition_in"] = "hard_cut"
            cam = y.get("camera") or {}
            if cam.get("delay_frames"):
                cam["delay_frames"] = max(0, cam["delay_frames"] - cut)
        beats.append(y)
    ids = {x["id"] for x in beats}
    out["beats"] = beats
    out["duration_frames"] = B - A
    out["sequences"] = [q for q in plan.get("sequences") or [] if set(q["beats"]) <= ids]
    caps = []
    for c in plan.get("captions") or []:
        if c["end_frame"] <= A or c["start_frame"] >= B:
            continue
        c = json.loads(json.dumps(c))
        c["start_frame"] = max(0, c["start_frame"] - A)
        c["end_frame"] = min(B - A, c["end_frame"] - A)
        for w in c.get("words") or []:
            w["start_frame"] = max(0, w["start_frame"] - A)
            w["end_frame"] = max(w["start_frame"] + 1, min(B - A, w["end_frame"] - A))
        caps.append(c)
    out["captions"] = caps
    if out.get("stage") and out["stage"].get("chapters"):
        chs = out["stage"]["chapters"]
        before = [c for c in chs if c["start_frame"] <= A]
        keep = ([dict(before[-1], start_frame=0)] if before else []) + \
               [dict(c, start_frame=c["start_frame"] - A) for c in chs if A < c["start_frame"] < B]
        out["stage"] = dict(out["stage"], chapters=keep)
    out["audio"] = []
    em = plan.get("emphasis") or []
    out["emphasis"] = [dict(e, frame=e["frame"] - A) for e in em if isinstance(e, dict) and A <= e.get("frame", -1) < B] \
        if em and isinstance(em[0], dict) and "frame" in em[0] else []
    return out


def caption_words(plan: dict) -> list[tuple[str, float, float]]:
    """Word timings from the plan's own captions (the slice has no separate words file)."""
    fps = plan["fps"]
    return [(w["text"], w["start_frame"] / fps, w["end_frame"] / fps)
            for c in plan.get("captions") or [] for w in c.get("words") or []]


def load_slice(d: Path | None = None) -> tuple[dict, dict]:
    d = d or DIR / "slice_v91"
    return json.loads((d / "plan.json").read_text()), json.loads((d / "sidecars.json").read_text())


def lint_metrics(found, stats) -> list[Metric]:
    sev = Counter(f.severity for f in found)
    by = Counter(f.check for f in found if f.severity in ("critical", "major"))
    fam = stats.get("family_share") or {}
    return [
        Metric("lint_blocking", sev.get("critical", 0) + sev.get("major", 0), "lower", 0,
               ", ".join(f"{k} {v}" for k, v in sorted(by.items()))),
        Metric("lint_minor", sev.get("minor", 0), "lower", 1),
        Metric("family_share_max", max(fam.values()) if fam else 1.0, "lower", 0.05),
        Metric("designed_camera_share", stats.get("designed_camera_share", 0.0), "higher", 0.05),
    ]


def case_slice_lint(plan: dict | None = None, sidecars: dict | None = None) -> Case:
    from ..editorial.plan_lint import lint
    p0, s0 = load_slice()
    plan = plan if plan is not None else p0
    sidecars = sidecars if sidecars is not None else s0
    found, stats = lint(plan, caption_words(plan), sidecars)
    return Case("slice_v91_lint", lint_metrics(found, stats), {"beats": len(plan["beats"])})


# ------------------------------------------------------------------------------------------ pixels

def media_beats(plan: dict) -> list[dict]:
    """Beats whose picture includes a file we did not draw (a photo, a print, a clip, a page thumb, a plate)."""
    return [b for b in plan["beats"] if b.get("src") or MEDIA.search(json.dumps(b.get("graphic") or {}))
            or MEDIA.search(json.dumps(b.get("graphic_overlays") or [])) or MEDIA.search(json.dumps(b.get("backdrop") or {}))]


def redact(frames: np.ndarray, plan: dict, fps: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(mask of redacted samples, their 9x16 mean-colour mosaics, the coded frames quantised)."""
    n, H, W, _ = frames.shape
    rows, cols = MOSAIC
    mask = np.zeros(n, bool)
    pf = plan["fps"]
    for b in media_beats(plan):
        a = int(round(b["start_frame"] / pf * fps))
        e = int(round((b["start_frame"] + b["duration_frames"]) / pf * fps))
        mask[max(0, a):min(n, e + 1)] = True
    red = frames[mask].astype(np.float32).reshape(-1, rows, H // rows, cols, W // cols, 3).mean((2, 4))
    coded = (frames[~mask] // QUANT) * QUANT + QUANT // 2
    return mask, red.round().astype(np.uint8), coded.astype(np.uint8)


def pack_pixels(frames: np.ndarray, plan: dict, fps: float) -> bytes:
    mask, mosaic, coded = redact(frames, plan, fps)
    delta = np.diff(coded.astype(np.int16), axis=0, prepend=0).astype(np.uint8)  # mod-256 deltas compress well
    buf = io.BytesIO()
    np.savez(buf, shape=np.array(frames.shape), fps=np.array([fps]), mask=mask, mosaic=mosaic, delta=delta)
    return lzma.compress(buf.getvalue(), preset=9 | lzma.PRESET_EXTREME)


def unpack_pixels(data: bytes):
    from ..editorial.pixel_qc import Samples
    z = np.load(io.BytesIO(lzma.decompress(data)))
    n, H, W, C = (int(x) for x in z["shape"])
    rows, cols = MOSAIC
    out = np.empty((n, H, W, C), np.uint8)
    mask = z["mask"]
    out[~mask] = np.cumsum(z["delta"].astype(np.uint64), axis=0).astype(np.uint8)  # mod 256 undoes the deltas
    out[mask] = np.repeat(np.repeat(z["mosaic"], H // rows, 1), W // cols, 2)
    return Samples(out, float(z["fps"][0]))


def pixel_metrics(found, stats) -> list[Metric]:
    by = Counter(f"{f.check}_{f.severity}" for f in found)
    out = [
        Metric("occupancy_median", stats["occupancy_median"], "higher", 0.02),
        Metric("share_frames_occupancy_lt_25", stats["share_frames_occupancy_lt_25"], "lower", 0.03),
        Metric("share_frames_occupancy_lt_15", stats["share_frames_occupancy_lt_15"], "lower", 0.02),
        Metric("bbox_median", stats["bbox_median"], "higher", 0.03),
        Metric("change_events_per_min", stats["change_events_per_min"], "higher", 15),
        Metric("pixel_blocking", sum(v for k, v in by.items() if k.endswith(("_major", "_critical"))), "lower", 0,
               ", ".join(f"{k} {v}" for k, v in sorted(by.items()))),
        Metric("pixel_minor", sum(v for k, v in by.items() if k.endswith("_minor")), "lower", 1),
    ]
    return out


def load_samples():
    return unpack_pixels((DIR / "slice_v91" / "pixels.npz.xz").read_bytes())


def case_slice_pixels(video: Path | None = None, plan: dict | None = None, sidecars: dict | None = None,
                      samples=None) -> Case:
    """Pixel QC on the frozen samples, or on a fresh render of the slice (`video`, sampled the same way)."""
    from ..editorial.pixel_qc import check_pixels, sample_cut
    from ..editorial.variety import load_rules
    p0, s0 = load_slice()
    plan = plan if plan is not None else p0
    sidecars = sidecars if sidecars is not None else s0
    R = load_rules()
    P = R["pixels"]
    if video is not None:
        smp = sample_cut(Path(video), P["sample_fps"], tuple(P["sample_size"]))
        smp = unpack_pixels(pack_pixels(smp.frames, plan, smp.fps))  # scored exactly as the frozen fixture is
    else:
        smp = samples if samples is not None else load_samples()
    found, stats = check_pixels(plan, samples=smp, sidecars=sidecars, rules=R)
    return Case("slice_v91_pixels", pixel_metrics(found, stats), {"samples": stats["samples"]})


# ------------------------------------------------------------------------------------------ suite

def run(*, plan: Path | None = None, shotplan: Path | None = None, video: Path | None = None,
        cases: set[str] | None = None) -> list[Case]:
    """`plan`: a render plan to score in place of the frozen slice (a full ep01 plan is cut to 3:20-4:50).
    `shotplan`: a ShotPlan to score in place of a fresh planner run. `video`: a render of the slice."""
    want = cases or {"planner_ep01", "picture_entities", "slice_v91_lint", "slice_v91_pixels"}
    out = []
    if "planner_ep01" in want:
        sp = None
        if shotplan is not None:
            from ..run.contracts import ShotPlan
            sp = ShotPlan.model_validate_json(Path(shotplan).read_text())
        out.append(case_planner(sp))
    if "picture_entities" in want:
        out.append(case_picture_entities())
    p = None
    if plan is not None:
        p = json.loads(Path(plan).read_text())
        if p["duration_frames"] > (SLICE[1] - SLICE[0]) * p["fps"] + 1:
            p = slice_plan(p, *SLICE)
    if "slice_v91_lint" in want:
        out.append(case_slice_lint(p))
    if "slice_v91_pixels" in want:
        out.append(case_slice_pixels(video, p))
    return out
