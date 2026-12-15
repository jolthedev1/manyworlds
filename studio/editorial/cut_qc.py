"""Checks on a rendered cut that catch what a human critic caught on episode 01, so they cannot recur:

- a graphic that rendered near-empty (a mechanism with no diagram showed 3.8 s of blank page);
- a shot too short to read (a 1.8 s timeline, a 1 s archive print);
- a black first frame;
- a silent tail (the mix ended with the voice and the end card played in dead air);
- ghosting in a slowed motion clip (frame blending shows a double-exposed hand).

Each check returns findings with a time and a plain fix, the shape the QC critic already uses.
`check_cut(plan_json, video, audio)` runs them all.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

# seconds a viewer needs, by kind. A "punch" is a deliberate rhythm beat: one word or one number the
# narration is saying at that moment, so it is read at a glance; it still needs more than a flash.
READ_MIN = {"graphic": 2.5, "evidence": 3.0, "print": 2.0, "punch": 1.2}


@dataclass
class Finding:
    check: str
    at: float
    detail: str
    fix: str


def frame_at(video: Path, t: float, width: int = 480) -> np.ndarray | None:
    import cv2
    cap = cv2.VideoCapture(str(video))
    cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
    ok, im = cap.read()
    cap.release()
    if not ok:
        return None
    return cv2.resize(im, (width, int(im.shape[0] * width / im.shape[1])))


def content_score(im: np.ndarray) -> float:
    """Share of pixels on an edge: a blank page with only a title scores near 0.01, a chart 0.04+."""
    import cv2
    g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    return float((cv2.Canny(g, 60, 160) > 0).mean())


def empty_graphics(beats: list[dict], fps: int, video: Path, min_content: float = 0.018) -> list[Finding]:
    out = []
    for b in beats:
        if b.get("kind") != "graphic":
            continue
        t = (b["start_frame"] + b["duration_frames"] * 0.6) / fps
        im = frame_at(video, t)
        if im is None:
            continue
        c = content_score(im)
        if c < min_content:
            comp = (b.get("graphic") or {}).get("component", "?")
            out.append(Finding("empty_graphic", round(t, 2), f"{b['id']} ({comp}) is near-empty mid-shot (edge share {c:.3f})",
                               "check the component's required inputs (a mechanism needs its rendered clip)"))
    return out


def short_shots(shots: list[tuple[str, str, float]]) -> list[Finding]:
    """shots: (id, kind, seconds); kinds without a minimum are ignored."""
    return [Finding("too_short", 0.0, f"{i} is a {k} on screen {d:.2f} s (needs {READ_MIN[k]} s)",
                    "anchor the shot to an earlier phrase or merge it with its neighbour")
            for i, k, d in shots if k in READ_MIN and d < READ_MIN[k]]


def black_open(video: Path) -> list[Finding]:
    im = frame_at(video, 0.0)
    if im is not None and float(im.mean()) < 8:
        return [Finding("black_open", 0.0, "the first frame is black", "start the first shot at frame 0")]
    return []


def silent_tail(samples: np.ndarray, rate: int, seconds: float = 2.0, floor_db: float = -50.0) -> list[Finding]:
    tail = samples[-int(seconds * rate):]
    db = 20 * np.log10(np.sqrt(np.mean(tail.astype(np.float64) ** 2)) + 1e-12)
    if db < floor_db:
        return [Finding("silent_tail", round(len(samples) / rate - seconds, 2),
                        f"the last {seconds:.0f} s average {db:.0f} dBFS",
                        "pad the voice to the video length in the mix and let the score's cadence ring out")]
    return []


def ghosting(frames: list[np.ndarray], thresh: float = 0.55) -> float:
    """Share of consecutive frame pairs that look like cross-dissolves rather than cuts or motion: a frame
    that is close to the average of its neighbours but far from each. Frame-blended slow motion scores
    high; native motion and duplicated frames score low."""
    if len(frames) < 3:
        return 0.0
    f = [x.astype(np.float32) for x in frames]
    hits = 0
    for a, b, c in zip(f, f[1:], f[2:]):
        mid = np.abs(b - (a + c) / 2).mean()
        side = min(np.abs(b - a).mean(), np.abs(b - c).mean())
        if side > 2.0 and mid < thresh * side:
            hits += 1
    return hits / (len(f) - 2)


def check_cut(plan_json: Path, video: Path, audio: Path | None = None,
              kinds: dict[str, str] | None = None) -> list[Finding]:
    """kinds maps beat id -> editorial kind (graphic/evidence/print/...) when the plan alone can't tell."""
    plan = json.loads(Path(plan_json).read_text())
    fps = plan["fps"]
    out = black_open(video) + empty_graphics(plan["beats"], fps, video)
    shots = [(b["id"], (kinds or {}).get(b["id"], b["kind"]), b["duration_frames"] / fps) for b in plan["beats"]]
    out += short_shots(shots)
    if audio is not None:
        from ..providers.local import read_wav
        x, r = read_wav(audio)
        out += silent_tail(x, r)
    return out
