"""Visual distinctness QC: does the cut LOOK the same shot after shot? (docs/LOOK.md §4)

The variety lint (variety.py) counts moves and families in the plan; it cannot see that a doc quote, a diagram and a
hero card are all "cream line art on navy" and read as one picture. This check works on pixels:

- every shot is reduced to one settled frame (from the plan's beats, or by cut detection when there is no plan);
- each frame gets three cheap, deterministic descriptors:
    phash    64-bit DCT perceptual hash of the grey picture (structure; two unrelated photos sit near 0.5)
    layout   an edge-energy map on a 16x9 grid, L2-normalised (where the ink is: composition)
    colour   a 15-bin palette histogram: 12 hue bins weighted by chroma, plus dark / mid / light neutrals
  and one distance in 0..1, `d = 0.35 phash + 0.35 layout + 0.30 colour`;
- the cut is measured on them:
    consecutive   d between each shot and the next (low = a cut that changes nothing)
    window        per 30 s: the mean pairwise d of the shots in it, and the share of near-duplicate pairs
    luminance     the frame luma histogram, the share of runtime on a light ground, the p10-p90 luma range
    palette       the palette histogram of the cut and its normalised entropy
    ground        the share of runtime whose ground is the cut's most common ground (one set for the whole cut)
  and folded into one `sameness` score, 0 (every frame a new world) .. 100 (one picture for the whole cut).

Thresholds live in studio/craft/variety.yaml under `range.distinct`. `distinctness(...)` returns (findings, stats);
`python -m studio.editorial.distinct cut.mp4 [--plan plan.json]` prints the stats as JSON.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .cut_qc import Finding
from .variety import load_rules, mmss

DEFAULTS = {
    "window_s": 30,
    "dup_d": 0.16,                 # two shots closer than this read as the same picture
    "consecutive_min": 0.20,       # a cut whose next shot is closer than this changes nothing (minor per cut)
    "consecutive_share_max": 0.35, # ... more than this share of all cuts like that: major
    "window_mean_min": 0.24,       # a 30 s window whose shots average less than this apart: major
    "window_dup_share_max": 0.40,  # ... or whose shot pairs are more than this share near-duplicates: major
    "light_share_min": 0.30,       # share of runtime on a light ground (mean luma >= light_luma)
    "light_luma": 0.45,
    "luma_range_min": 0.30,        # p90 - p10 of frame luma across the cut
    "palette_entropy_min": 0.55,   # normalised entropy of the cut's palette histogram
    "ground_share_max": 0.45,      # share of runtime on the single most common ground colour
    "sameness_max": 45,            # the headline score
}


def rules(R: dict | None = None) -> dict:
    R = R or load_rules()
    return {**DEFAULTS, **((R.get("range") or {}).get("distinct") or {})}


# ------------------------------------------------------------------------------------------- descriptors

def _grey(rgb: np.ndarray) -> np.ndarray:
    return rgb[..., :3].astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32)


def _resize(img: np.ndarray, w: int, h: int) -> np.ndarray:
    import cv2
    return cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA)


def phash(rgb: np.ndarray) -> np.ndarray:
    """64-bit DCT perceptual hash (the classic pHash: 32x32 grey, top-left 8x8 DCT block against its median)."""
    from scipy.fft import dctn
    g = _resize(_grey(rgb), 32, 32)
    c = dctn(g, norm="ortho")[:8, :8].ravel()
    return c[1:] > np.median(c[1:])


def layout(rgb: np.ndarray) -> np.ndarray:
    """Edge energy on a 16x9 grid (where the picture's ink is), L2-normalised."""
    g = _resize(_grey(rgb), 160, 90)
    gx = np.abs(np.diff(g, axis=1))[:-1]
    gy = np.abs(np.diff(g, axis=0))[:, :-1]
    e = (gx + gy)[: 90 - 9, : 160 - 16]
    e = e.reshape(9, e.shape[0] // 9, 16, e.shape[1] // 16).mean((1, 3)).ravel()
    n = np.linalg.norm(e)
    return e / n if n > 1e-6 else e


def palette_hist(rgb: np.ndarray) -> np.ndarray:
    """15 bins: 12 hues weighted by chroma, then dark / mid / light neutrals. Sums to 1."""
    import cv2
    small = _resize(rgb[..., :3].astype(np.uint8), 96, 54)
    hsv = cv2.cvtColor(small, cv2.COLOR_RGB2HSV).reshape(-1, 3).astype(np.float32)
    h, s, v = hsv[:, 0] * 2.0, hsv[:, 1] / 255.0, hsv[:, 2] / 255.0
    chroma = s * v
    out = np.zeros(15, np.float32)
    col = chroma >= 0.18
    np.add.at(out, (h[col] // 30).astype(int) % 12, chroma[col])
    neu = ~col
    lum = v[neu]
    out[12] += float((lum < 0.33).sum()) * 0.5
    out[13] += float(((lum >= 0.33) & (lum < 0.66)).sum()) * 0.5
    out[14] += float((lum >= 0.66).sum()) * 0.5
    return out / max(out.sum(), 1e-6)


def ground(rgb: np.ndarray) -> tuple[np.ndarray, float]:
    """The frame's ground: its most common colour (4-bit per channel bins) and that colour's pixel share."""
    small = _resize(rgb[..., :3].astype(np.uint8), 96, 54).reshape(-1, 3)
    q = (small >> 4).astype(np.int32)
    keys = q[:, 0] * 256 + q[:, 1] * 16 + q[:, 2]
    vals, counts = np.unique(keys, return_counts=True)
    k = vals[counts.argmax()]
    sel = keys == k
    return small[sel].mean(0) / 255.0, float(sel.mean())


def look(rgb: np.ndarray) -> np.ndarray:
    """How the frame is RENDERED, whatever it shows: luma mean and spread, saturation, edge density, the ground's
    share and colour. Two diagrams in the same set share a look; a diagram and a paper desk do not."""
    import cv2
    small = _resize(rgb[..., :3].astype(np.uint8), 160, 90)
    g = _grey(small) / 255.0
    hsv = cv2.cvtColor(small, cv2.COLOR_RGB2HSV).astype(np.float32) / 255.0
    edges = (np.abs(np.diff(g, axis=1))[:-1] + np.abs(np.diff(g, axis=0))[:, :-1]) > 0.08
    gc, gs = ground(rgb)
    return np.array([g.mean(), 2 * g.std(), hsv[..., 1].mean() * hsv[..., 2].mean() * 2, 3 * edges.mean(), gs,
                     *gc], np.float32)


@dataclass
class Desc:
    hash: np.ndarray
    layout: np.ndarray
    colour: np.ndarray
    look: np.ndarray
    luma: float


def describe(rgb: np.ndarray) -> Desc:
    return Desc(phash(rgb), layout(rgb), palette_hist(rgb), look(rgb), float(_grey(rgb).mean() / 255.0))


LOOK_W = np.array([2.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0], np.float32)


def distance(a: Desc, b: Desc) -> float:
    """0 (the same picture) .. ~1 (nothing in common).

    Weighted toward the LOOK (ground, light, palette, rendering) over the subject (hash, layout): the owner's
    complaint is that a diagram, a quote and a number card on the same navy read as one picture, and a structural
    hash alone calls those different."""
    dh = float((a.hash != b.hash).mean())
    dl = float(1.0 - np.clip(a.layout @ b.layout, -1, 1))
    dc = float(0.5 * np.abs(a.colour - b.colour).sum())
    dk = float(min(1.0, (LOOK_W * np.abs(a.look - b.look)).sum() / 1.6))
    return 0.12 * dh + 0.13 * min(1.0, 2.0 * dl) + 0.30 * dc + 0.45 * dk


# ------------------------------------------------------------------------------------------- shots

def shots_from_plan(plan: dict, offset_s: float = 0.0, settle: float = 0.7) -> list[tuple[float, float, float, str]]:
    """(start, end, settled time, id) per beat, in seconds of the cut (`offset_s` = where the cut starts in the plan)."""
    fps = plan.get("fps", 30)
    out = []
    for b in plan["beats"]:
        a = b["start_frame"] / fps - offset_s
        e = a + b["duration_frames"] / fps
        out.append((a, e, a + settle * (e - a), b["id"]))
    return out


def detect_shots(frames: np.ndarray, fps: float, cut_d: float = 0.22, min_len_s: float = 0.6) -> list[tuple[float, float, float, str]]:
    """Cuts where the descriptor distance between neighbouring samples jumps (no plan needed)."""
    D = [describe(f) for f in frames]
    cuts = [0]
    for i in range(1, len(D)):
        if distance(D[i - 1], D[i]) >= cut_d and (i - cuts[-1]) / fps >= min_len_s:
            cuts.append(i)
    cuts.append(len(frames))
    out = []
    for k, (a, b) in enumerate(zip(cuts, cuts[1:])):
        out.append((a / fps, b / fps, (a + 0.7 * (b - a)) / fps, f"shot{k + 1:03d}"))
    return out


# ------------------------------------------------------------------------------------------- the check

def distinctness(frames: np.ndarray, fps: float, shots: list[tuple[float, float, float, str]] | None = None,
                 R: dict | None = None, designed: set[str] | None = None) -> tuple[list[Finding], dict]:
    """Findings and stats for a cut sampled as `frames` (n, h, w, 3) at `fps`.

    `designed`: ids of the shots WE draw (graphic beats). Footage alternating with one navy set scores as varied on
    the whole cut; the designed frames alone show whether the house look itself has range (`sameness_designed`)."""
    T = rules(R)
    total = len(frames) / fps
    shots = [s for s in (shots or detect_shots(frames, fps)) if s[1] > 0 and s[0] < total]
    idx = lambda t: int(min(len(frames) - 1, max(0, int(t * fps + 1e-6))))
    D = [describe(frames[idx(min(max(s[2], 0.0), total - 1e-3))]) for s in shots]
    findings: list[Finding] = []

    # consecutive shots
    cons = [distance(a, b) for a, b in zip(D, D[1:])]
    low = [k for k, d in enumerate(cons) if d < T["consecutive_min"]]
    for k in low:
        findings.append(Finding("sameness_cut", round(shots[k + 1][0], 2),
                                f"{shots[k][3]} -> {shots[k + 1][3]}: the cut changes almost nothing (d {cons[k]:.2f}, "
                                f"floor {T['consecutive_min']})", "change the world, the scale or the composition at "
                                "this cut", "minor", beat=shots[k + 1][3], data={"d": round(cons[k], 3)}))
    low_share = len(low) / max(1, len(cons))
    if cons and low_share > T["consecutive_share_max"]:
        findings.append(Finding("sameness_cuts", 0.0, f"{low_share:.0%} of cuts change almost nothing (cap "
                                f"{T['consecutive_share_max']:.0%})", "rotate worlds and compositions (docs/LOOK.md)",
                                "major", data={"share": round(low_share, 3)}))

    # windows
    win = T["window_s"]
    wins = []
    for a in np.arange(0, max(total - win / 2, 0.1), win / 2):
        b = a + win
        ks = [k for k, s in enumerate(shots) if min(s[1], b) - max(s[0], a) >= 0.5]
        if len(ks) < 2:
            continue
        pairs = [(i, j) for n, i in enumerate(ks) for j in ks[n + 1:]]
        ds = [distance(D[i], D[j]) for i, j in pairs]
        mean, dup = float(np.mean(ds)), float(np.mean([d < T["dup_d"] for d in ds]))
        wins.append({"start": round(float(a), 1), "shots": len(ks), "mean_d": round(mean, 3), "dup_share": round(dup, 3)})
        if mean < T["window_mean_min"] or dup > T["window_dup_share_max"]:
            findings.append(Finding("sameness_window", round(float(a), 2),
                                    f"{mmss(a)}-{mmss(b)}: {len(ks)} shots average d {mean:.2f} apart (floor "
                                    f"{T['window_mean_min']}), {dup:.0%} of pairs near-duplicates (cap "
                                    f"{T['window_dup_share_max']:.0%})", "put a second and third world in this window",
                                    "major", data=wins[-1]))

    # luminance and palette across the cut (every sample, so long shots weigh more)
    lum = np.array([float(_grey(f).mean() / 255.0) for f in frames])
    light_share = float((lum >= T["light_luma"]).mean()) if len(lum) else 0.0
    luma_range = float(np.percentile(lum, 90) - np.percentile(lum, 10)) if len(lum) else 0.0
    step = max(1, int(round(fps)))
    pal = np.mean([palette_hist(f) for f in frames[::step]], axis=0) if len(frames) else np.zeros(15)
    nz = pal[pal > 0]
    entropy = float(-(nz * np.log(nz)).sum() / np.log(len(pal))) if len(nz) else 0.0
    if light_share < T["light_share_min"]:
        findings.append(Finding("luminance_range", 0.0, f"{light_share:.0%} of the runtime is on a light ground (floor "
                                f"{T['light_share_min']:.0%}); luma p10-p90 range {luma_range:.2f}",
                                "move documents to the Desk, history to the Archive, places to the Map Room",
                                "major", data={"light_share": round(light_share, 3), "luma_range": round(luma_range, 3)}))
    elif luma_range < T["luma_range_min"]:
        findings.append(Finding("luminance_range", 0.0, f"luma p10-p90 range {luma_range:.2f} (floor "
                                f"{T['luma_range_min']})", "alternate light and dark worlds", "minor",
                                data={"luma_range": round(luma_range, 3)}))
    grounds = np.array([ground(f)[0] for f in frames[::step]]) if len(frames) else np.zeros((0, 3))
    if len(grounds):
        keys = [tuple((g * 8).astype(int)) for g in grounds]
        vals, counts = np.unique(np.array(keys), axis=0, return_counts=True)
        modal = (vals[counts.argmax()] + 0.5) / 8
        on = np.abs(grounds - modal).max(1) <= 0.09
        ground_share = float(on.mean())
        modal_hex = "#" + "".join(f"{int(round(x * 255)):02X}" for x in grounds[on].mean(0))
    else:
        ground_share, modal_hex = 0.0, ""
    if ground_share > T["ground_share_max"]:
        findings.append(Finding("ground_monopoly", 0.0, f"{ground_share:.0%} of the runtime sits on one ground ({modal_hex}; "
                                f"cap {T['ground_share_max']:.0%})", "rotate worlds: no world over ~40% of any 2 min",
                                "major", data={"ground_share": round(ground_share, 3), "ground": modal_hex}))
    if entropy < T["palette_entropy_min"]:
        findings.append(Finding("palette_range", 0.0, f"palette entropy {entropy:.2f} (floor {T['palette_entropy_min']}): "
                                "the cut is one or two colours", "let each world bring its own palette subset", "minor",
                                data={"entropy": round(entropy, 3)}))

    # the headline score: 0 = every shot a new world, 100 = one picture
    mean_cons = float(np.mean(cons)) if cons else 0.0
    mean_win = float(np.mean([w["mean_d"] for w in wins])) if wins else mean_cons
    dup_win = float(np.mean([w["dup_share"] for w in wins])) if wins else 0.0
    parts = {
        "consecutive": 1.0 - min(1.0, mean_cons / 0.45),
        "window": 1.0 - min(1.0, mean_win / 0.45),
        "duplicates": dup_win,
        "luminance": 1.0 - min(1.0, luma_range / 0.5) * min(1.0, light_share / 0.3 + 0.25),
        "palette": 1.0 - min(1.0, entropy / 0.8),
        "ground": min(1.0, max(0.0, (ground_share - 0.25) / 0.6)),
    }
    weights = {"consecutive": 0.2, "window": 0.2, "duplicates": 0.1, "luminance": 0.2, "palette": 0.1, "ground": 0.2}
    sameness = round(100 * sum(weights[k] * min(1.0, max(0.0, v)) for k, v in parts.items()), 1)
    if sameness > T["sameness_max"]:
        findings.append(Finding("sameness", 0.0, f"sameness {sameness:.0f}/100 (cap {T['sameness_max']}): the cut reads as "
                                "one picture", "see the parts in stats.sameness_parts", "major", data={"sameness": sameness}))
    lum_hist = np.histogram(lum, bins=10, range=(0, 1))[0]
    # the designed frames alone: consecutive designed shots and their ground monopoly
    dz = [k for k, sh in enumerate(shots) if designed and sh[3] in designed]
    des = {}
    if len(dz) >= 2:
        dd = [distance(D[i], D[j]) for i, j in zip(dz, dz[1:])]
        gd = [ground(frames[idx(min(max(shots[k][2], 0.0), total - 1e-3))])[0] for k in dz]
        wts = np.array([shots[k][1] - shots[k][0] for k in dz])
        gd = np.array(gd)
        best = max(range(len(gd)), key=lambda i: wts[np.abs(gd - gd[i]).max(1) <= 0.09].sum())
        g_share = float(wts[np.abs(gd - gd[best]).max(1) <= 0.09].sum() / max(wts.sum(), 1e-6))
        lumd = np.array([D[k].luma for k in dz])
        light_d = float(wts[lumd >= T["light_luma"]].sum() / max(wts.sum(), 1e-6))
        s_des = round(100 * (0.4 * (1 - min(1.0, float(np.mean(dd)) / 0.45)) + 0.4 * min(1.0, max(0.0, (g_share - 0.25) / 0.6))
                             + 0.2 * (1 - min(1.0, light_d / 0.3))), 1)
        des = {"designed_shots": len(dz), "designed_consecutive_mean_d": round(float(np.mean(dd)), 3),
               "designed_ground_share": round(g_share, 3), "designed_light_share": round(light_d, 3),
               "sameness_designed": s_des}
        if s_des > T["sameness_max"]:
            findings.append(Finding("sameness_designed", 0.0, f"the frames we design score {s_des:.0f}/100 sameness (cap "
                                    f"{T['sameness_max']}): {g_share:.0%} of them on one ground, {light_d:.0%} on a light "
                                    "ground", "put documents, history, places and hero numbers in their own worlds",
                                    "major", data=des))
    stats = {
        **des,
        "shots": len(shots), "seconds": round(total, 1), "sameness": sameness,
        "sameness_parts": {k: round(min(1.0, max(0.0, v)), 3) for k, v in parts.items()},
        "consecutive_mean_d": round(mean_cons, 3), "consecutive_low_share": round(low_share, 3),
        "window_mean_d": round(mean_win, 3), "window_dup_share": round(dup_win, 3), "windows": wins,
        "light_share": round(light_share, 3), "luma_mean": round(float(lum.mean()) if len(lum) else 0.0, 3),
        "luma_range": round(luma_range, 3),
        "luma_hist": [round(float(x) / max(1, len(lum)), 3) for x in lum_hist],
        "palette_hist": [round(float(x), 3) for x in pal], "palette_entropy": round(entropy, 3),
        "ground_share": round(ground_share, 3), "ground": modal_hex,
        "consecutive_d": [round(x, 3) for x in cons],
    }
    return findings, stats


def check_video(video: Path, plan: dict | None = None, *, offset_s: float = 0.0, fps: float = 2.0,
                R: dict | None = None) -> tuple[list[Finding], dict]:
    from .pixel_qc import sample_cut
    smp = sample_cut(Path(video), fps=fps, size=(256, 144))
    shots = shots_from_plan(plan, offset_s) if plan else None
    designed = {b["id"] for b in plan["beats"] if b.get("kind") == "graphic"} if plan else None
    return distinctness(smp.frames, smp.fps, shots, R, designed)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m studio.editorial.distinct", description=__doc__.split("\n")[0])
    ap.add_argument("video", type=Path)
    ap.add_argument("--plan", type=Path, help="the RenderPlan (shots from its beats; else cuts are detected)")
    ap.add_argument("--offset", type=float, default=0.0, help="where the video starts in the plan, seconds")
    ap.add_argument("--fps", type=float, default=2.0)
    a = ap.parse_args(argv)
    plan = json.loads(a.plan.read_text()) if a.plan else None
    found, stats = check_video(a.video, plan, offset_s=a.offset, fps=a.fps)
    stats.pop("consecutive_d", None)
    print(json.dumps({"stats": stats, "findings": [f"{f.severity} {f.at:.1f}s {f.check}: {f.detail}" for f in found]},
                     indent=1))
    return 1 if any(f.severity in ("critical", "major") for f in found) else 0


if __name__ == "__main__":
    sys.exit(main())
