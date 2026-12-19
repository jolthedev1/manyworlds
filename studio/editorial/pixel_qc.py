"""Pixel checks on a rendered cut (D1, D3, M1, V3 and the pixel half of T4 in docs/audit/VISUAL_AUDIT.md §6.2).

The cut is decoded ONCE into small colour samples (192x108 at 4 fps: ~2,000 frames, ~125 MB for an 8.5 minute
cut) and every check is a vectorised numpy pass over that array:

- `darkspace` (D1): picture-area occupancy, captions and chrome excluded: the share of pixels that differ from the
  stage ground by more than `ink_distance`. A graphic beat's settled frame under `beat_occupancy_min` is major
  (unless it is a chapter stamp of `stamp_max_s` or less; a hero card is judged by its content box instead,
  `hero_box_min`); more than `cut_low_share_max` of all frames under
  `cut_low_occupancy` is major for the cut; a content box under `bbox_min` of the picture area is minor.
- `static_hold` / `change_cadence` (D3): change events are sample pairs whose grid-cell change (16 columns of
  square cells of median-filtered grey, caption band excluded) exceeds `change_cell`, or whose whole-frame mean
  change exceeds `change_global` (micro-drift, dust motes and grain stay under both; calibrated on ep01 v8). The longest run without one is held to the move's cap from variety.yaml (`holds`), and a diagram
  must change at least every `change_every_s`.
- `monotony_window` (M1): per 30 s window, fewer than `monotony_looks_min` distinct looks (greedy clusters of 4x4
  colour signatures), a luma SD under `monotony_luma_sd_min` and no real footage.
- `diagram_no_change` (V3): a diagram beat whose settled frame is the same picture (SSIM >= diagram_same_ssim) as
  the previous diagram beat's.
- `palette_pixels` (T4): strongly coloured pixels on coded graphics whose hue is far from every house colour
  (catches the second orange).

Thresholds: studio/craft/variety.yaml (`pixels`, `holds`).
"""
from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .cut_qc import Finding
from .variety import Shot, load_rules, mmss, shots


@dataclass
class Samples:
    frames: np.ndarray   # (n, h, w, 3) uint8 RGB
    fps: float           # samples per second

    @property
    def times(self) -> np.ndarray:
        return np.arange(len(self.frames)) / self.fps

    def index(self, t: float) -> int:
        return int(min(len(self.frames) - 1, max(0, round(t * self.fps))))


def sample_cut(video: Path, fps: float = 4, size: tuple[int, int] = (192, 108)) -> Samples:
    """One ffmpeg decode: colour frames at `fps`, scaled to `size` (area filter)."""
    w, h = size
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(video), "-vf",
                          f"fps={fps},scale={w}:{h}:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    return Samples(np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3), float(fps))


def _hex_rgb(h: str) -> np.ndarray:
    return np.array([int(h[1 + i * 2:3 + i * 2], 16) for i in range(3)], np.float32)


def ground_colour(plan: dict) -> str:
    st = plan.get("stage") or {}
    return st.get("base") or (plan.get("palette") or {}).get("background") or "#0E1520"


# ------------------------------------------------------------------------------------------------- D1

def occupancy(frames: np.ndarray, base: str, P: dict) -> tuple[np.ndarray, np.ndarray]:
    """(ink share, content-box share) per frame, over the picture area (caption band and chrome band excluded)."""
    n, H, W, _ = frames.shape
    y0, y1 = int(H * P["chrome_band"]), int(H * (1 - P["caption_band"]))
    out_ink = np.empty(n, np.float32)
    out_box = np.empty(n, np.float32)
    b = _hex_rgb(base)
    for i in range(0, n, 256):  # chunks keep the float copy small
        roi = frames[i:i + 256, y0:y1].astype(np.int16)
        m = np.abs(roi - b.astype(np.int16)).sum(-1) > P["ink_distance"]
        out_ink[i:i + len(m)] = m.mean((1, 2))
        hh, ww = m.shape[1], m.shape[2]
        # 2nd-98th percentile extent of ink, via cumulative row/column ink counts
        rc, cc = m.sum(2).cumsum(1), m.sum(1).cumsum(1)
        tot = rc[:, -1].astype(np.float32)
        for k in range(len(m)):
            if tot[k] < 30:
                out_box[i + k] = 0.0
                continue
            ya, yb = np.searchsorted(rc[k], [0.02 * tot[k], 0.98 * tot[k]])
            xa, xb = np.searchsorted(cc[k], [0.02 * tot[k], 0.98 * tot[k]])
            out_box[i + k] = (yb - ya + 1) * (xb - xa + 1) / float(hh * ww)
    return out_ink, out_box


def settled_time(beat: dict, fps: int) -> float:
    n = beat["duration_frames"]
    last = max([int(s.get("frame", 0)) for s in beat.get("sync") or []] or [0])
    f = max(last + int(0.5 * fps), int(0.6 * n))
    return (beat["start_frame"] + max(0, min(n - 2, f))) / fps


HERO_CARDS = {"hero_number"}
HERO_BOX_MIN = 0.20   # a hero card's content box (2-98% ink extent) over the picture area (the ep01 v8 audit's sparse
                      # phrase cards measure 0.11-0.19; salad_back $60M and $82M 0.26)


LINE_DIAGRAMS = {"spine_diagram", "money_pipe"}  # line art across the frame: thin strokes, outlines and labels


def darkspace(plan: dict, smp: Samples, ink: np.ndarray, box: np.ndarray, S: list[Shot], R: dict,
              measured: dict | None = None) -> list[Finding]:
    """measured, when given, is filled with {beat id: {t, component, move, dur, ink, box}} (the truth-set fixture)."""
    P = R["pixels"]
    fps = plan["fps"]
    beats = {b["id"]: b for b in plan["beats"]}
    out = []
    for s in S:
        b = beats[s.id]
        if not b.get("graphic") or s.move in ("plate_scene", "end_card"):
            continue
        t = settled_time(b, fps)
        i = smp.index(t)
        if measured is not None:
            measured[s.id] = {"t": round(t, 2), "component": s.component, "move": s.move, "dur": round(s.dur, 2),
                              "ink": round(float(ink[i]), 3), "box": round(float(box[i]), 3)}
        out += darkspace_beat(s.id, s.component, s.move, s.dur, float(ink[i]), float(box[i]), t, P)
    low = float((ink < P["cut_low_occupancy"]).mean()) if len(ink) else 0.0
    if low > P["cut_low_share_max"]:
        out.append(Finding("darkspace", 0.0, f"{low:.0%} of all frames show under {P['cut_low_occupancy']:.0%} of the "
                           f"picture area (cap {P['cut_low_share_max']:.0%}): the stage ground is the new whitespace",
                           "more full-bleed pictures, a second ground (paper desk), diagrams fitted to the safe area",
                           "major", data={"share_low": round(low, 3), "median": round(float(np.median(ink)), 3)}))
    return out


def darkspace_beat(sid: str, component: str, move: str, dur: float, ink: float, box: float, t: float,
                   P: dict) -> list[Finding]:
    """The D1 verdict on one graphic beat's settled frame (ink share and content box over the picture area)."""
    out = []
    if move == "chapter_stamp" and dur <= P["stamp_max_s"]:
        return []
    if component in LINE_DIAGRAMS:
        # A diagram is line art: outlines, flows and labels on the ground ink 14-18% of the picture even when it
        # spans the frame edge to edge (salad_back u001/u067/u076/u097: content boxes 0.6+). Its failure is a
        # small drawing in an empty frame, which the content box measures.
        if box < P["bbox_min"]:
            out.append(Finding("darkspace", round(t, 2), f"{sid} ({component}): the diagram spans {box:.0%} of the "
                               f"picture area (floor {P['bbox_min']:.0%})", "fit the diagram to the safe area "
                               "above the caption band", "major", sid, {"bbox": round(box, 3)}))
        return out
    if component in HERO_CARDS:
        # A hero card is one figure (or phrase) set big in the centre: its negative space is the design, and its
        # glyphs cover 8-15% of the picture however big they stand ($4, $60M on the Vault). Its failure is a
        # SMALL figure, which the content box measures: the pill, the figure and its line must span
        # `hero_box_min` of the picture area. (The same card on a non-navy ground scored ~100% ink, because the
        # ink rule measures the ground: one card, two verdicts, salad_back u024/u134/u151.)
        hb = P.get("hero_box_min", HERO_BOX_MIN)
        if box < hb:
            out.append(Finding("darkspace", round(t, 2), f"{sid} ({component}): the figure and its line span "
                               f"{box:.0%} of the picture area (floor {hb:.0%}): a small figure in an empty frame",
                               "set the figure to fill the card (a bigger number, the accent field, a bleed), or "
                               "give it an object", "major", sid, {"bbox": round(box, 3), "hero": True}))
        return out
    if ink < P["beat_occupancy_min"]:
        out.append(Finding("darkspace", round(t, 2), f"{sid} ({component}): {ink:.0%} of the picture area "
                           f"holds anything but the stage ground (floor {P['beat_occupancy_min']:.0%})",
                           "fill the safe area: a larger object, a second element, a real picture behind it, or "
                           "cut to a declared chapter stamp of 2 s or less", "major", sid,
                           {"occupancy": round(ink, 3)}))
    elif box < P["bbox_min"]:
        out.append(Finding("darkspace", round(t, 2), f"{sid} ({component}): the content sits in "
                           f"{box:.0%} of the picture area", "scale the drawing to the safe area above the "
                           "caption band", "minor", sid, {"bbox": round(box, 3)}))
    return out


# ------------------------------------------------------------------------------------------------- D3

def change_events(frames: np.ndarray, P: dict) -> np.ndarray:
    """Boolean per sample pair (len n-1): the picture area changed meaningfully between sample i and i+1. Grey,
    caption and chrome bands cut off, a 5x5 median per frame (dust motes and grain go, type and shapes stay), then
    16 columns of square cells: a change is any cell whose mean moves more than `change_cell`, or a whole-frame mean
    abs change over `change_global` (a pan or a cut)."""
    import cv2
    n, H, W, _ = frames.shape
    y0, y1 = int(H * P["chrome_band"]), int(H * (1 - P["caption_band"]))
    cw = W // 16
    rows = max(1, (y1 - y0) // cw)
    y1 = y0 + rows * cw
    cells = np.empty((n, rows, 16), np.float32)
    for i in range(n):
        g = cv2.cvtColor(np.ascontiguousarray(frames[i, y0:y1, :16 * cw]), cv2.COLOR_RGB2GRAY)
        g = cv2.medianBlur(g, 5).astype(np.float32)
        cells[i] = g.reshape(rows, cw, 16, cw).mean((1, 3))
    d = np.abs(np.diff(cells, axis=0))
    return (d.max((1, 2)) > P["change_cell"]) | (d.mean((1, 2)) > P["change_global"])


def _longest_quiet(ev: np.ndarray) -> tuple[int, int]:
    """(length, start) of the longest run of False in ev."""
    best, at, cur, st = 0, 0, 0, 0
    for i, v in enumerate(ev):
        if not v:
            if cur == 0:
                st = i
            cur += 1
            if cur > best:
                best, at = cur, st
        else:
            cur = 0
    return best, at


def static_holds(plan: dict, smp: Samples, ev: np.ndarray, S: list[Shot], R: dict) -> list[Finding]:
    relief = R.get("camera_relief", 1.0)
    out = []
    for s in S:
        h = R["holds"].get(s.move) or R["holds"]["default"]
        i0, i1 = smp.index(s.start + 0.5), smp.index(s.end) - 1
        if i1 - i0 < 4:
            continue
        seg = ev[i0:i1]
        n, at = _longest_quiet(seg)
        quiet = n / smp.fps
        cap = (h.get("change_every_s") or h["cap"]) * (relief if s.designed_camera else 1.0)
        if quiet > cap:
            check = "change_cadence" if h.get("change_every_s") else "static_hold"
            out.append(Finding(check, round((i0 + at) / smp.fps, 2), f"{s.id} ({s.move}): the picture does not change "
                               f"for {quiet:.1f}s on screen (cap {cap:.1f}s)", "schedule a change event inside the "
                               "hold (a build step, a second sweep, a push on the land word) or cut away", "major",
                               s.id, {"quiet_s": round(quiet, 2), "cap": cap}))
    return out


# ------------------------------------------------------------------------------------------------- M1

def monotony(plan: dict, smp: Samples, S: list[Shot], R: dict) -> list[Finding]:
    P = R["pixels"]
    n, H, W, _ = smp.frames.shape
    step = max(1, int(round(smp.fps / 2)))  # 2 fps signatures
    sig = smp.frames[::step, :H // 4 * 4, :W // 4 * 4].astype(np.float32)
    sig = sig.reshape(len(sig), 4, H // 4, 4, W // 4, 3).mean((2, 4)).reshape(len(sig), -1)
    lum = smp.frames[::step].astype(np.float32).mean((1, 2, 3))
    t_sig = np.arange(len(sig)) * step / smp.fps
    win = P["monotony_window_s"]
    footage = [(s.start, s.end) for s in S if s.move in R["moving_footage_moves"]]
    total = len(smp.frames) / smp.fps
    out = []
    for a in np.arange(0, max(total - win / 2, 0.1), win):
        b = a + win
        sel = (t_sig >= a) & (t_sig < b)
        if sel.sum() < 6:
            continue
        reps: list[np.ndarray] = []
        for v in sig[sel]:
            if not reps or np.abs(np.stack(reps) - v).mean(1).min() >= P["monotony_look_threshold"]:
                reps.append(v)
        sd = float(lum[sel].std())
        has_footage = any(min(e, b) - max(s0, a) > 1.0 for s0, e in footage)
        if len(reps) < P["monotony_looks_min"] and sd < P["monotony_luma_sd_min"] and not has_footage:
            out.append(Finding("monotony_window", round(float(a), 2), f"{mmss(a)}-{mmss(b)}: {len(reps)} distinct "
                               f"look(s), luma SD {sd:.1f}, no footage: {win:.0f}s of one picture",
                               "break the stretch with a full-bleed picture, a ground change or an accent moment",
                               "major", data={"looks": len(reps), "luma_sd": round(sd, 1)}))
    return out


# ------------------------------------------------------------------------------------------------- V3

def ssim(a: np.ndarray, b: np.ndarray) -> float:
    """Mean SSIM of two grey images (float, 0-255), 7x7 uniform windows."""
    from scipy.ndimage import uniform_filter
    a, b = a.astype(np.float64), b.astype(np.float64)
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    mu_a, mu_b = uniform_filter(a, 7), uniform_filter(b, 7)
    va = uniform_filter(a * a, 7) - mu_a ** 2
    vb = uniform_filter(b * b, 7) - mu_b ** 2
    cov = uniform_filter(a * b, 7) - mu_a * mu_b
    s = ((2 * mu_a * mu_b + c1) * (2 * cov + c2)) / ((mu_a ** 2 + mu_b ** 2 + c1) * (va + vb + c2))
    return float(s.mean())


_DIAGRAM_KEYS = ("state", "focus", "accent", "hide", "reveal", "light", "copies", "copy_notes", "counter", "exits",
                 "breakage")


def diagram_repeat(plan: dict, smp: Samples, S: list[Shot], R: dict) -> list[Finding]:
    P = R["pixels"]
    beats = {b["id"]: b for b in plan["beats"]}
    prev = None
    out = []
    for s in S:
        if s.family != "mechanism":
            continue
        b = beats[s.id]
        im = smp.frames[smp.index(settled_time(b, plan["fps"]))].astype(np.float32).mean(-1)
        H = im.shape[0]
        im = im[int(H * P["chrome_band"]):int(H * (1 - P["caption_band"]))]
        if prev is not None:
            ps, pim = prev
            v = ssim(pim, im)
            if v >= P["diagram_same_ssim"]:
                same = all(s.props.get(k) == ps.props.get(k) for k in _DIAGRAM_KEYS)
                out.append(Finding("diagram_no_change", round(s.start, 2), f"{s.id} shows the same diagram picture as "
                                   f"{ps.id} at {mmss(ps.start)} (SSIM {v:.2f})"
                                   + ("" if same else "; its props change, but nothing visible does"),
                                   "every diagram shot must change something a viewer can see (a state, a focus, an "
                                   "accent or a value); otherwise cut away", "major" if same else "minor", s.id,
                                   {"ssim": round(v, 3), "previous": ps.id}))
        prev = (s, im)
    return out


# ------------------------------------------------------------------------------------------------- T4 pixels

def _lab(rgb: np.ndarray) -> np.ndarray:
    import cv2
    lab = cv2.cvtColor(rgb.reshape(-1, 1, 3).astype(np.uint8), cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float32)
    lab[:, 0] *= 100 / 255
    lab[:, 1:] -= 128
    return lab


def palette_pixels(plan: dict, smp: Samples, S: list[Shot], allowed: list[str], *, chroma_min: float = 30,
                   hue_tol: float = 10, share_min: float = 0.001) -> list[Finding]:
    """Coded graphic beats (no photos, plates or footage), settled frame, captions included: strongly chromatic
    pixels whose Lab hue is more than hue_tol degrees from every allowed colour's hue. One finding for the cut, listing
    the beats (on ep01 v8 the vermilion caption word, hue ~40, against the stage accent's 57-65)."""
    ref = _lab(np.stack([_hex_rgb(h) for h in allowed]))
    ref = ref[np.hypot(ref[:, 1], ref[:, 2]) >= 12]
    ref_h = np.degrees(np.arctan2(ref[:, 2], ref[:, 1]))
    beats = {b["id"]: b for b in plan["beats"]}
    hits = []
    for s in S:
        if s.provenance != "coded" or not beats[s.id].get("graphic"):
            continue
        lab = _lab(smp.frames[smp.index(settled_time(beats[s.id], plan["fps"]))])
        c = np.hypot(lab[:, 1], lab[:, 2])
        sel = (c >= chroma_min) & (lab[:, 0] > 30)
        if sel.mean() < share_min:
            continue
        h = np.degrees(np.arctan2(lab[sel, 2], lab[sel, 1]))
        d = np.abs((h[:, None] - ref_h[None, :] + 180) % 360 - 180).min(1) if len(ref_h) else np.full(len(h), 180.0)
        off = d > hue_tol
        share = off.sum() / float(len(lab))
        if share >= share_min:
            hits.append((s, share, float(np.median(h[off]))))
    if not hits:
        return []
    hue = float(np.median([x[2] for x in hits]))
    return [Finding("palette_pixels", round(hits[0][0].start, 2), f"{len(hits)} coded graphic beat(s) show a colour off "
                    f"the house palette (median hue {hue:.0f} deg; e.g. {', '.join(x[0].id for x in hits[:6])})",
                    "every accent on screen comes from the stage token (captions and kit charts included)",
                    "major" if len(hits) >= 3 else "minor", hits[0][0].id,
                    {"beats": [x[0].id for x in hits], "hue": round(hue, 1)})]


# ------------------------------------------------------------------------------------------------ runner

def check_pixels(plan: dict, video: Path | None = None, *, samples: Samples | None = None,
                 sidecars: dict | None = None, rules: dict | None = None, log=None) -> tuple[list[Finding], dict]:
    """All pixel checks from one decode: (findings, stats)."""
    R = rules or load_rules()
    P = R["pixels"]
    say = log or (lambda *_: None)
    smp = samples or sample_cut(video, P["sample_fps"], tuple(P["sample_size"]))
    say(f"pixel samples: {len(smp.frames)} at {smp.fps:g} fps")
    S = shots(plan, sidecars, R)
    ink, box = occupancy(smp.frames, ground_colour(plan), P)
    ev = change_events(smp.frames, P)
    from ..tokens import palette_set
    dark: dict = {}
    out = (darkspace(plan, smp, ink, box, S, R, dark) + static_holds(plan, smp, ev, S, R) + monotony(plan, smp, S, R)
           + diagram_repeat(plan, smp, S, R)
           + palette_pixels(plan, smp, S, list(palette_set(plan.get("stage")).values())))
    stats = {"samples": int(len(smp.frames)), "occupancy_median": round(float(np.median(ink)), 3),
             "share_frames_occupancy_lt_15": round(float((ink < 0.15).mean()), 3),
             "share_frames_occupancy_lt_25": round(float((ink < 0.25).mean()), 3),
             "bbox_median": round(float(np.median(box)), 3),
             "change_events_per_min": round(float(ev.sum()) / max(1e-6, len(smp.frames) / smp.fps / 60), 1),
             "darkspace": dark}
    return sorted(out, key=lambda f: f.at), stats
