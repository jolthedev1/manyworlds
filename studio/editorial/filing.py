"""Evidence shots from primary documents: the real filing, on screen, with the sentence that matters
highlighted as the narrator says it and the camera pushing in to it.

A mocked-up "document card" reads as a graphic; the filing itself, as filed, reads as proof. This module
renders a saved copy of a public document (an SEC filing's HTML, any local HTML page) in the headless
browser with the network blocked, finds the quoted phrase in the rendered text, and returns a hi-res page
image plus the phrase's line boxes. `render_filing_shot` then turns that into a push-in with a
highlighter sweep, timed so the mark lands on the spoken words.

    cap = capture_filing(Path("8k.htm"), "a MileagePlus valuation of approximately $21.9 billion", work)
    render_filing_shot(cap, work / "valuation.mp4", seconds=5.0, highlight_at=1.2)

The page is shown unaltered apart from the highlight (an editorial mark, the way a reader would use a
highlighter); the shot's ledger entry carries the filing's URL.
"""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

HIGHLIGHT = "#F2C14E"  # highlighter yellow: reads as a mark on paper, not a UI selection

_FIND_JS = """
(phrase) => {
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const nodes = []; let text = '';
  while (walker.nextNode()) { const n = walker.currentNode; nodes.push([n, text.length]); text += n.data; }
  // search in a whitespace-collapsed copy, keeping a map back to raw offsets
  // PDF-to-HTML filings split words across spans ("Mile age Plus"): match with all whitespace removed,
  // keeping a map back to raw offsets
  let flat = '', map = [];
  for (let i = 0; i < text.length; i++) { if (!/\\s/.test(text[i])) { flat += text[i]; map.push(i); } }
  const want = phrase.replace(/\\s+/g, '');
  const k = flat.indexOf(want);
  if (k < 0) return null;
  const a = map[k], b = map[k + want.length - 1] + 1;
  const at = off => { let lo = 0; for (let i = 0; i < nodes.length; i++) if (nodes[i][1] <= off) lo = i;
                      return [nodes[lo][0], off - nodes[lo][1]]; };
  const r = document.createRange(); const [sn, so] = at(a); const [en, eo] = at(b - 1);
  r.setStart(sn, so); r.setEnd(en, eo + 1);
  const el = sn.parentElement; el.scrollIntoView({block: 'center'});
  window.scrollBy(0, window.innerHeight * 0.06);
  return Array.from(r.getClientRects()).filter(q => q.width > 1 && q.height > 1)
              .map(q => [q.left, q.top, q.width, q.height]);
}
"""


@dataclass
class FilingCapture:
    image: Path
    scale: float                                     # image px per CSS px
    rects: list[tuple[float, float, float, float]]   # x, y, w, h in image px, one per text line
    phrase: str = ""
    meta: dict = field(default_factory=dict)

    def union(self) -> tuple[float, float, float, float]:
        xs = [r[0] for r in self.rects] + [r[0] + r[2] for r in self.rects]
        ys = [r[1] for r in self.rects] + [r[1] + r[3] for r in self.rects]
        return min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)


def merge_line_rects(rects: list[tuple[float, float, float, float]], tol: float = 4.0):
    """Client rects come per inline box; merge the ones on the same line into one box per line."""
    lines: list[list[float]] = []
    for x, y, w, h in sorted(rects, key=lambda r: (round(r[1] / tol), r[0])):
        for ln in lines:
            if abs(ln[1] - y) <= tol and abs(ln[3] - h) <= tol * 2:
                x1 = max(ln[0] + ln[2], x + w)
                ln[0] = min(ln[0], x); ln[2] = x1 - ln[0]
                break
        else:
            lines.append([x, y, w, h])
    return [tuple(ln) for ln in sorted(lines, key=lambda r: r[1])]


_NODE = """
const { chromium } = require('playwright');
(async () => {
  const [html, phrase, out, vw, vh, sc] = JSON.parse(process.argv[process.argv.length - 1]);
  const b = await chromium.launch();
  const pg = await b.newPage({ viewport: { width: vw, height: vh }, deviceScaleFactor: sc });
  await pg.route('**/*', r => r.request().url().startsWith('file:') ? r.continue() : r.abort());
  await pg.goto(html, { waitUntil: 'load' });
  await pg.addStyleTag({ content: 'body{background:#fff !important}' });
  const rects = await pg.evaluate(FIND, phrase);
  if (rects) await pg.screenshot({ path: out });
  await b.close();
  process.stdout.write(JSON.stringify(rects));
})().catch(e => { console.error(e); process.exit(1); });
"""


def capture_filing(html: Path, phrase: str, workdir: Path, *, viewport=(512, 288), scale: float = 7.5,
                   name: str | None = None) -> FilingCapture:
    """Render a saved document with the network blocked, find `phrase`, return the page image and the
    phrase's line boxes. Raises LookupError if the phrase is not on the page (a misquote stops here).
    Uses the Node Playwright install (the one the renderer's environment already has)."""
    workdir.mkdir(parents=True, exist_ok=True)
    out = (workdir / f"{name or Path(html).stem}.png").resolve()
    js = _NODE.replace("FIND", _FIND_JS.strip())
    args = json.dumps([Path(html).resolve().as_uri(), phrase, str(out), viewport[0], viewport[1], scale])
    r = subprocess.run(["node", "-e", js, args], capture_output=True, text=True, timeout=120,
                       cwd=str(workdir), check=False)  # the exit code is reported below
    if r.returncode:
        raise RuntimeError(f"capture failed: {r.stderr[-400:]}")
    rects = json.loads(r.stdout or "null")
    if not rects:
        raise LookupError(f"phrase not found in {html}: {phrase!r}")
    rects = merge_line_rects([tuple(float(v) * scale for v in q) for q in rects])
    import cv2
    img = cv2.imread(str(out))
    if img is not None:
        cv2.imwrite(str(out), fill_dark_bands(img))
    cap = FilingCapture(image=out, scale=scale, rects=rects, phrase=phrase)
    out.with_suffix(".json").write_text(json.dumps({"phrase": phrase, "scale": scale, "rects": rects}))
    return cap


def fill_dark_bands(img: np.ndarray, max_frac: float = 0.05) -> np.ndarray:
    """Paint uniform dark rows at the top or bottom edge (a viewport strip, the page's own footer bar)
    in the page colour: a push-in that reaches the edge otherwise shows a black bar under the text."""
    img = img.copy()
    h = img.shape[0]
    paper = np.median(img[h // 4: 3 * h // 4].reshape(-1, img.shape[2]), axis=0)
    if paper.mean() < 128:  # a dark page: dark edges belong to it
        return img
    for rows in (range(h - 1, h - 1 - int(h * max_frac), -1), range(int(h * max_frac))):
        for r in rows:
            row = img[r].astype(np.float32)
            dark = float((row.mean(axis=-1) < 128).mean())
            if (row.mean() < 128 and row.std() < 12) or dark > 0.3:  # a strip, or a rule cut by the edge
                img[r] = paper
            elif row.mean() < 200:  # the anti-aliased edge between band and page
                continue
            else:
                break
    return img


def sweep_mask(shape: tuple[int, int], rects, progress: float, pad: float = 0.12) -> np.ndarray:
    """A highlighter stroke drawn line by line: progress 0..1 across the total length of all lines.
    Returns float32 alpha (h, w). Boxes are padded vertically a little, the way a marker overlaps text."""
    h, w = shape
    m = np.zeros((h, w), np.float32)
    total = sum(r[2] for r in rects) or 1.0
    left = max(0.0, min(1.0, progress)) * total
    for x, y, rw, rh in rects:
        if left <= 0:
            break
        run = min(rw, left); left -= run
        py = rh * pad
        y0, y1 = int(max(0, y - py)), int(min(h, y + rh + py))
        x0, x1 = int(max(0, x - rh * 0.15)), int(min(w, x + run + (rh * 0.15 if run >= rw else 0)))
        m[y0:y1, x0:x1] = 1.0
    return m


def clean_end_window(img_wh: tuple[int, int], focus: tuple[float, float, float, float], w1: float,
                     boxes: list[tuple[float, float, float, float]], aspect: float = 16 / 9,
                     long_line: float = 0.6, steps: int = 40) -> tuple[float, float]:
    """The narrowest end window (width, centre x) at least `w1` wide whose side edges cut no short text
    box. A frame edge through a label or a diagram box reads as a sloppy crop; an edge through a long
    body line does not (a push-in on prose always crops lines), so boxes wider than `long_line` of the
    window are ignored. The phrase stays in view; with no clean width the plain centred window is kept."""
    W, H = img_wh
    fx, fy, fw, fh = focus
    w0 = min(W, H * aspect)
    cx_pref = fx + fw / 2
    for k in range(steps + 1):
        cw = w1 + (w0 - w1) * k / steps
        ch = cw / aspect
        y = min(max(0.0, fy + fh / 2 - ch / 2), H - ch)
        rows = [b for b in boxes if b[1] < y + ch and b[1] + b[3] > y and b[2] < long_line * cw]
        lo, hi = max(0.0, fx + fw - cw), min(W - cw, fx)   # x range that keeps the phrase in view
        if lo > hi:
            continue
        xs = sorted({min(max(cx_pref - cw / 2, lo), hi)} | {min(max(v, lo), hi) for b in rows
                                                            for v in (b[0] - 2 - cw, b[0] - 2, b[0] + b[2] + 2 - cw, b[0] + b[2] + 2)},
                    key=lambda x: abs(x + cw / 2 - cx_pref))
        for x in xs:
            if not any(b[0] < e < b[0] + b[2] for b in rows for e in (x, x + cw)):
                return cw, x + cw / 2
    return w1, cx_pref


def push_window(img_wh: tuple[int, int], focus: tuple[float, float, float, float], t: float,
                end_fill: float = 0.9, aspect: float = 16 / 9, start_frac: float = 1.0,
                boxes: list[tuple[float, float, float, float]] | None = None) -> tuple[float, float, float, float]:
    """The crop window at eased time t in 0..1: from the whole page to a window where the phrase spans
    `end_fill` of the width, centred on it (clamped to the page). With the page's text `boxes`, the end
    window is widened or slid just enough that its edges cut no label (see clean_end_window)."""
    W, H = img_wh
    fx, fy, fw, fh = focus
    w0 = min(W, H * aspect)
    w1 = min(w0, max(fw / end_fill, fh * aspect / 0.8, w0 * 0.35))  # keep every highlighted line in view
    cx1 = fx + fw / 2
    if boxes:
        w1, cx1 = clean_end_window(img_wh, focus, w1, boxes, aspect)
    e = t * t * (3 - 2 * t)
    ws = max(w1, w0 * start_frac)  # start_frac < 1 opens already closer, framed on the phrase
    cw = ws + (w1 - ws) * e; ch = cw / aspect
    cx0, cy0 = (W / 2, H / 2) if start_frac >= 1 else (focus[0] + focus[2] / 2, focus[1] + focus[3] / 2)
    cy1 = fy + fh / 2
    cx, cy = cx0 + (cx1 - cx0) * e, cy0 + (cy1 - cy0) * e
    x = min(max(0.0, cx - cw / 2), W - cw); y = min(max(0.0, cy - ch / 2), H - ch)
    return x, y, cw, ch


def settle_fraction(seconds: float, marks: list[tuple[int, int, float, float]], after: float = 0.5,
                    min_hold: float = 1.5) -> float:
    """Where the push-in should end, as a fraction of the shot: just after the last highlight has
    swept, but leaving at least `min_hold` seconds still (and never shorter than 45% of the shot, so
    the move does not snap)."""
    done = max(t0 + sw for _, _, t0, sw in marks) + after
    return max(0.45, min(1.0, done / seconds, (seconds - min_hold) / seconds))


def render_filing_shot(cap: FilingCapture, out: Path, *, seconds: float, fps: int = 30, width: int = 1920,
                       height: int = 1080, highlight_at: float = 0.8, sweep_s: float = 0.7,
                       push: tuple[float, float] | None = None, color: str = HIGHLIGHT,
                       end_fill: float = 0.9, vignette: float = 0.18,
                       marks: list[tuple[int, int, float, float]] | None = None, start_frac: float = 1.0) -> Path:
    """Push in on the phrase while a highlighter sweeps it, starting `highlight_at` seconds in.
    `push` is the (start, end) fraction of the shot the camera move spans. `marks` times separate strokes
    for separate passages: (first_rect, end_rect, start_s, sweep_s) each, so a second quote on the same
    page lights up when the narrator reaches it."""
    marks = marks or [(0, len(cap.rects), highlight_at, sweep_s)]
    if push is None:  # settle on the quote and hold it: reading needs a still page
        push = (0.0, settle_fraction(seconds, marks))
    import cv2
    page = cv2.imread(str(cap.image)).astype(np.float32) / 255.0
    H, W = page.shape[:2]
    col = np.array([int(color[5:7], 16), int(color[3:5], 16), int(color[1:3], 16)], np.float32) / 255.0
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    r = np.sqrt(((xx - width / 2) / (width / 2)) ** 2 + ((yy - height / 2) / (height / 2)) ** 2)
    vig = (1 - vignette * np.clip(r - 0.35, 0, None) ** 1.6)[..., None].astype(np.float32)
    n = max(1, int(round(seconds * fps)))
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{width}x{height}",
         "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p",
         str(out)], stdin=subprocess.PIPE)
    out.parent.mkdir(parents=True, exist_ok=True)
    last_p = None; marked = page
    try:
        for i in range(n):
            ts = i / fps
            p = tuple(max(0.0, min(1.0, (ts - t0) / max(1e-6, sw))) for _, _, t0, sw in marks)
            if p != last_p:
                a = sum(sweep_mask((H, W), cap.rects[r0:r1], q) for (r0, r1, _, _), q in zip(marks, p, strict=True))
                a = np.minimum(a, 1.0)[..., None] * 0.85
                marked = page * (1 - a) + page * col * a       # multiply blend: ink stays dark under the mark
                last_p = p
            tt = (i / max(1, n - 1) - push[0]) / max(1e-6, push[1] - push[0])
            x, y, cw, ch = push_window((W, H), cap.union(), max(0.0, min(1.0, tt)), end_fill=end_fill,
                                         start_frac=start_frac, boxes=cap.meta.get("boxes"))
            M = np.float32([[width / cw, 0, -x * width / cw], [0, height / ch, -y * height / ch]])
            f = cv2.warpAffine(marked, M, (width, height), flags=cv2.INTER_AREA if cw > width else cv2.INTER_CUBIC,
                               borderMode=cv2.BORDER_REPLICATE)
            proc.stdin.write((np.clip(f * vig, 0, 1) * 255).astype(np.uint8).tobytes())
    finally:
        proc.stdin.close(); proc.wait()
    if proc.returncode:
        raise RuntimeError(f"ffmpeg failed for {out}")
    return out


def ocr_lines(img: np.ndarray) -> list[tuple[str, tuple[float, float, float, float]]]:
    """Text lines with their boxes (x, y, w, h), top to bottom. Uses RapidOCR (Apache-2.0, ONNX, CPU)."""
    from rapidocr_onnxruntime import RapidOCR
    res, _ = RapidOCR()(img)
    out = []
    for box, txt, _conf in res or []:
        xs = [p[0] for p in box]; ys = [p[1] for p in box]
        out.append((txt, (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))))
    return sorted(out, key=lambda t: (round(t[1][1] / 8), t[1][0]))


def _fuzzy_find(hay: str, want: str, min_ratio: float) -> int:
    """Start of the best window of len(want) in hay scoring >= min_ratio (difflib), else -1. OCR on small
    exhibit text misreads a letter or two ("daily" as "daity"); the quote itself was checked against the
    filing's own text layer, so a near match locates it without loosening what we claim it says."""
    import difflib
    best, at = 0.0, -1
    n = len(want)
    for i in range(0, max(1, len(hay) - n + 1)):
        r = difflib.SequenceMatcher(None, hay[i:i + n], want, autojunk=False).ratio()
        if r > best:
            best, at = r, i
    return at if best >= min_ratio else -1


def locate_phrase(lines: list[tuple[str, tuple[float, float, float, float]]], phrase: str,
                  min_ratio: float = 0.88):
    """Find `phrase` in OCR lines (case and whitespace insensitive, may span consecutive lines) and return
    one box per line covering just the phrase, estimating sub-line extents by character position."""
    # OCR drops or swaps punctuation ("~97%" reads as "-97%"): compare letters, digits, % and $ only
    key = lambda s: "".join(ch for ch in s.lower() if ch.isalnum() or ch in "%$")
    want = key(phrase)
    for i in range(len(lines)):
        joined, spans = "", []
        for j in range(i, min(i + 4, len(lines))):
            k = key(lines[j][0]); spans.append((len(joined), len(joined) + len(k), j)); joined += k
            at = joined.find(want)
            if at < 0:
                at = _fuzzy_find(joined, want, min_ratio)
            if at < 0:
                continue
            end = at + len(want)
            rects = []
            for a, b, jj in spans:
                lo, hi = max(a, at), min(b, end)
                if lo >= hi:
                    continue
                x, y, w, h = lines[jj][1]; n = b - a
                rects.append((x + w * (lo - a) / n, y, w * (hi - lo) / n, h))
            return rects
    return None


def capture_image(image: Path, phrase: str, workdir: Path, *, upscale: float = 3.0,
                  name: str | None = None) -> FilingCapture:
    """The same evidence shot from a document that exists only as a picture (a slide deck exhibit, a scan):
    upscale it, OCR it, find the phrase. Raises LookupError if the phrase is not on the page."""
    import cv2
    workdir.mkdir(parents=True, exist_ok=True)
    src = cv2.imread(str(image))
    if src is None:
        raise ValueError(f"cannot read {image}")
    big = cv2.resize(src, None, fx=upscale, fy=upscale, interpolation=cv2.INTER_LANCZOS4)
    lines = ocr_lines(cv2.resize(src, None, fx=upscale, fy=upscale, interpolation=cv2.INTER_CUBIC))
    rects = locate_phrase(lines, phrase)  # OCR the plain upscale: sharpening halos hurt recognition
    blur = cv2.GaussianBlur(big, (0, 0), 1.2)
    big = cv2.addWeighted(big, 1.35, blur, -0.35, 0)  # gentle unsharp: low-res exhibits soften when scaled
    out = (workdir / f"{name or Path(image).stem}.png").resolve()
    cv2.imwrite(str(out), big)
    if not rects:
        raise LookupError(f"phrase not found in {image}: {phrase!r}")
    return FilingCapture(image=out, scale=upscale, rects=rects, phrase=phrase,
                         meta={"boxes": [list(map(float, b)) for _, b in lines]})
