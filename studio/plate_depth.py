"""v2.6 Illustration life: split a generated plate into depth layers so the renderer can dolly through it in 2.5D,
and find its practical lights (lamps, lit windows) so they can flicker and twinkle.

`split_plate(image, out_dir)` writes, next to each other:
  <stem>.d0.jpg   the far layer, opaque: the whole picture with everything nearer inpainted away
  <stem>.d1.png   the middle layer (RGBA): the picture from the middle band forward, nearer things inpainted
  <stem>.d2.png   the near layer (RGBA): only the nearest band, original pixels, a soft matte
  <stem>.plate.json  {layers: [{src, depth}], lights: [...]}: the IllustrationPlate props fragment
A nearer layer moving reveals the layer behind it, which always has plausible (inpainted) pixels there, so the
dolly never opens a hole. Band edges sit in the gaps of the depth histogram (not through a person); mattes are
near-binary with an anti-aliased edge, and each fill is pasted only under the nearer layer's alpha, so stacked
at rest the layers reproduce the original picture exactly (a soft matte over a smeared fill reads as ghosts).

Depth: `studio.parallax.estimate_depth` (Depth Anything 3 Mono-Large, Apache-2.0, ONNX on CPU, ~12 s a plate;
MiDaS small as the fallback). With no depth model installed `split_plate` returns None and the plate keeps the
house push. Results are cached by content hash, so a re-render costs nothing.

Rules (docs/STAGE.md, "Motion"): plates only (never real photographs of people), 3 bands, dolly amplitude small.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import cv2
import numpy as np

LAYERS = 3
SOFT = 0.045           # half-width of the matte's ramp, in nearness units (narrow: a wide ramp leaves people
                       # half-transparent over the inpainted fill: ghosts)
EDGE_PX = 1.2          # then feathered this much in the picture (sigma, px at 1920 wide): an anti-aliased cut
SPECK = 0.0008         # nearer islands smaller than this share of the frame stay on the layer behind (no jitter)
VALLEY = 0.08          # a band edge may move this far (nearness) to sit in a gap between surfaces
VERSION = "3"          # bump when the split changes: part of the cache key
INPAINT_SCALE = 0.5    # inpaint at half resolution (the fill is only ever seen as a sliver at an edge)
GROW = 0.012           # dilate the nearer region by this share of the width before inpainting behind it


def band_edges(near: np.ndarray, k: int = LAYERS) -> list[float]:
    """k-1 thresholds splitting nearness into k bands: 1-D k-means on the nearness histogram, so the cuts land
    in the gaps between surfaces (back wall | people and table | chairs) rather than at fixed quantiles."""
    v = near[::4, ::4].ravel().astype(np.float32)
    centres = np.quantile(v, np.linspace(0.15, 0.95, k)).astype(np.float32)
    for _ in range(30):
        lab = np.argmin(np.abs(v[:, None] - centres[None, :]), axis=1)
        new = np.array([v[lab == j].mean() if np.any(lab == j) else centres[j] for j in range(k)], np.float32)
        if np.allclose(new, centres, atol=1e-4):
            break
        centres = new
    centres.sort()
    edges = [float((centres[j] + centres[j + 1]) / 2) for j in range(k - 1)]
    # snap each edge into the emptiest nearness nearby, so a cut does not run through a person or a table
    hist, bins = np.histogram(v, bins=200, range=(0.0, 1.0))
    hist = np.convolve(hist.astype(np.float32), np.ones(5, np.float32) / 5, mode="same")
    mids = (bins[:-1] + bins[1:]) / 2
    snapped = []
    for e in edges:
        win = np.nonzero(np.abs(mids - e) <= VALLEY)[0]
        if len(win):
            lo = hist[win].min()
            cand = win[hist[win] <= lo + 1e-6]
            e = float(mids[cand[np.argmin(np.abs(mids[cand] - e))]])
        snapped.append(e)
    edges = snapped
    # keep the bands meaningful: at least 0.12 apart and inside (0.1, 0.92)
    out: list[float] = []
    for e in edges:
        e = min(0.92, max(0.1, e))
        if out and e - out[-1] < 0.12:
            e = out[-1] + 0.12
        out.append(min(0.95, e))
    return out


def matte(near: np.ndarray, edge: float, soft: float = SOFT) -> np.ndarray:
    """0..1 alpha for 'nearer than edge': a narrow smoothstep in nearness, specks removed, then a slight
    feather in the picture so the cut is anti-aliased rather than a ramp across a whole figure."""
    t = np.clip((near - (edge - soft)) / (2 * soft), 0.0, 1.0)
    a = (t * t * (3 - 2 * t)).astype(np.float32)
    h, w = a.shape
    n, lab, stats, _ = cv2.connectedComponentsWithStats((a > 0.5).astype(np.uint8), connectivity=8)
    small = [i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] < SPECK * h * w]
    if small:
        a[np.isin(lab, small)] = 0.0
    sig = EDGE_PX * w / 1920
    return np.clip(cv2.GaussianBlur(a, (0, 0), sig), 0.0, 1.0) if sig >= 0.3 else a


def fill_behind(img_bgr: np.ndarray, cover: np.ndarray) -> np.ndarray:
    """The picture with the nearer things (`cover`: their 0..1 alpha, or a bool mask) inpainted away from the
    surroundings (Telea, at half res). The fill is pasted back only where the nearer layer covers, so layered
    back together at rest the plate is the original picture: no halo, no ghost."""
    h, w = cover.shape
    c = cover.astype(np.float32)
    if not (c > 0.02).any():
        return img_bgr.copy()
    grow = max(2, int(round(GROW * w)))
    m = cv2.dilate((c > 0.02).astype(np.uint8) * 255, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * grow + 1, 2 * grow + 1)))
    sw, sh = max(8, int(w * INPAINT_SCALE)), max(8, int(h * INPAINT_SCALE))
    small = cv2.resize(img_bgr, (sw, sh), interpolation=cv2.INTER_AREA)
    sm = cv2.resize(m, (sw, sh), interpolation=cv2.INTER_NEAREST)
    filled = cv2.inpaint(small, sm, max(3, sw // 160), cv2.INPAINT_TELEA)
    filled = cv2.GaussianBlur(filled, (0, 0), 1.5)
    up = cv2.resize(filled, (w, h), interpolation=cv2.INTER_CUBIC)
    # only where the nearer layer is (all but) opaque: stacked at rest, its partly transparent edge then lies
    # over the original pixels, not over the smear
    a = np.clip((c - 0.9) / 0.08, 0.0, 1.0)[..., None]
    return (img_bgr * (1 - a) + up * a).astype(np.uint8)


def find_lights(img_bgr: np.ndarray, near: np.ndarray | None = None, *, lamps: bool = False, max_lamps: int = 1,
                max_windows: int = 28, far_windows: float = 0.4) -> list[dict]:
    """Practical lights in a night plate, in % of the frame: lamps (a large bright blob that stands out from
    its surroundings: it flickers) and windows (small bright warm rectangles on a dark ground: they twinkle).
    A bright thing on a bright ground (a heap of lit coins, papers under the lamp) is not a light: each blob's
    brightness is compared with a ring around it. Each light carries its nearness (the depth layer it rides).

    Windows are found reliably (and, with a depth map, only in the far part of the picture: lit windows are
    distant; a bright shirt in the foreground is not one). Lamp detection is opt-in (`lamps=True`): on the
    house plates it finds the hanging lamp but can mistake a lit shirt or a projection screen for one, so a
    director names lamps in the plate's `lights` prop instead."""
    h, w = img_bgr.shape[:2]
    sc = 1024 / w
    small = cv2.resize(img_bgr, (1024, int(round(h * sc))), interpolation=cv2.INTER_AREA)
    sh, sw = small.shape[:2]
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    val = hsv[..., 2].astype(np.float32)
    sat = hsv[..., 1].astype(np.float32)
    hue = hsv[..., 0].astype(np.float32)  # opencv hue 0..180; warm light ~ 8..32
    warm = (hue >= 6) & (hue <= 32)
    out: list[tuple[str, float, dict]] = []
    lamp_mask = cv2.morphologyEx((val >= 232).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    win_mask = ((val >= 150) & warm & (sat >= 110)).astype(np.uint8)
    for kind, mask in ((("lamp", lamp_mask),) if lamps else ()) + (("window", win_mask),):
        n, lab, stats, cents = cv2.connectedComponentsWithStats(mask, 8)
        for i in range(1, n):
            x, y, bw, bh, area = (int(v) for v in stats[i])
            if kind == "lamp" and (not (0.0006 * sw * sh <= area <= 0.015 * sw * sh) or y + bh > 0.75 * sh):
                continue  # lamps hang or stand above the action; a lit floor or a screen is not a lamp
            if kind == "window" and (area < 3 or max(bw, bh) > 0.02 * sw or area / max(1, bw * bh) < 0.5):
                continue
            blob = lab == i
            pad = max(4, int(0.5 * max(bw, bh)))
            x0, y0, x1, y1 = max(0, x - pad), max(0, y - pad), min(sw, x + bw + pad), min(sh, y + bh + pad)
            box = blob[y0:y1, x0:x1]
            ring = ~cv2.dilate(box.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
            bv = float(val[y0:y1, x0:x1][box].mean())
            rv = float(np.median(val[y0:y1, x0:x1][ring])) if ring.any() else 255.0
            contrast = bv / (rv + 12.0)
            if contrast < (1.7 if kind == "lamp" else 2.2):
                continue
            cx, cy = cents[i]
            d = float(near[min(h - 1, int(cy / sc)), min(w - 1, int(cx / sc))]) if near is not None else 0.5
            if kind == "window" and near is not None and d > far_windows:
                continue
            rec = {"kind": kind, "x": round(float(100 * cx / sw), 2), "y": round(float(100 * cy / sh), 2),
                   "w": round(100 * bw / sw, 2), "h": round(100 * bh / sh, 2),
                   "r": round(min(12.0, 100 * (1.1 if kind == "lamp" else 2.2) * max(bw, bh) / sw), 2), "depth": round(d, 2)}
            out.append((kind, area * contrast, rec))
    lamps = sorted((t for t in out if t[0] == "lamp"), key=lambda t: -t[1])[:max_lamps]
    wins = sorted((t for t in out if t[0] == "window"), key=lambda t: -t[1])[:max_windows]
    return [t[2] for t in lamps + wins]


def _digest(path: Path) -> str:
    return hashlib.sha1(path.read_bytes() + VERSION.encode()).hexdigest()[:12]


def split_plate(image: Path, out_dir: Path, *, layers: int = LAYERS, rel_dir: str = "",
                depth: np.ndarray | None = None) -> dict | None:
    """Split `image` into `layers` depth layers in out_dir; returns the props fragment {layers, lights} with
    `src` paths as rel_dir/<file> (relative to the renderer's public dir), or None when no depth model is
    available (the plate then keeps the house push). Cached by the picture's content hash."""
    image, out_dir = Path(image), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{image.stem}-{_digest(image)}"
    meta = out_dir / f"{stem}.plate.json"
    if meta.exists():
        return json.loads(meta.read_text())
    img = cv2.imread(str(image))
    if img is None:
        raise ValueError(f"cannot read {image}")
    if depth is None:
        from .parallax import depth_model, estimate_depth
        if depth_model() is None:
            return None
        depth = estimate_depth(img)
    near = cv2.resize(depth.astype(np.float32), (img.shape[1], img.shape[0]))
    edges = band_edges(near, layers)
    mattes = [matte(near, e) for e in edges]           # mattes[j]: nearer than edge j (j = 0 .. layers-2)
    rel = (rel_dir.rstrip("/") + "/") if rel_dir else ""
    out_layers = []
    # far layer: everything nearer than the first edge inpainted away
    far = fill_behind(img, mattes[0])
    cv2.imwrite(str(out_dir / f"{stem}.d0.jpg"), far, [cv2.IMWRITE_JPEG_QUALITY, 92])
    out_layers.append({"src": f"{rel}{stem}.d0.jpg", "depth": 0.0})
    for j, a in enumerate(mattes):
        nearer = mattes[j + 1] if j + 1 < len(mattes) else None
        rgb = fill_behind(img, nearer) if nearer is not None else img
        rgba = np.dstack([rgb, np.clip(a * 255, 0, 255).astype(np.uint8)])
        name = f"{stem}.d{j + 1}.png"
        cv2.imwrite(str(out_dir / name), rgba, [cv2.IMWRITE_PNG_COMPRESSION, 6])
        out_layers.append({"src": f"{rel}{name}", "depth": round((j + 1) / (layers - 1), 3)})
    # which layer each light rides on
    lights = find_lights(img, near)
    for li in lights:
        li["layer"] = int(sum(li["depth"] >= e for e in edges))
        li.pop("depth", None)
    out = {"layers": out_layers, "lights": lights}
    meta.write_text(json.dumps(out, indent=1))
    return out


def plate_props(image: Path, public_dir: Path, rel_dir: str, **props) -> dict:
    """IllustrationPlate props for `image` with depth layers and lights when a depth model is available, the
    plain plate (house push) otherwise. The original picture is copied in as `src` (the fallback and the
    poster frame)."""
    import shutil
    public_dir = Path(public_dir)
    (public_dir / rel_dir).mkdir(parents=True, exist_ok=True)
    dst = public_dir / rel_dir / Path(image).name
    if Path(image).resolve() != dst.resolve():
        shutil.copy(image, dst)
    out = {"src": f"{rel_dir.rstrip('/')}/{Path(image).name}", **props}
    split = split_plate(Path(image), public_dir / rel_dir, rel_dir=rel_dir)
    if split:
        out.update(split)
    return out


__all__ = ["split_plate", "plate_props", "find_lights", "band_edges", "matte", "fill_behind", "LAYERS"]
