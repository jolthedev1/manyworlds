"""Text geometry QC: what the renderer actually drew, read from the browser that drew it (free, deterministic).

Pixel QC works on downscaled frames and cannot see a dotted flow line running through the first letter of a
"SUSPENDED" stamp (it read "$USPENDED" on screen and no check fired). This check reads the renderer's own geometry
instead: renderer/geometry_qc.mjs runs inside the Remotion page after each sampled frame is painted (driven by
renderer/layout.mjs --geometry or renderer/stills.mjs --geometry) and records, for every visible text element, one
box per glyph in frame pixels and the browser's own paint stack (document.elementsFromPoint) at sample points
inside each glyph: what is painted OVER the glyph, what the glyph is painted ON, whether the glyph is hit at all
(a parent clip-path / overflow hides it), and whether it leaves the frame. Z-order is the browser's, so a line
under a stamp's opaque plate is fine and a line over its glyphs is not.

Checks (one Finding per beat x check x text; `data["send_back_to"]` names the owning stage):

- `text_off_frame` (major): glyphs past the frame edge (a hero figure zoomed until its "$" is cut), judged on each
  glyph's ink, not its font box (a 160px "∞" whose em box ran above the frame, ink 98..178, ep02 u049);
- `text_unsafe` (minor): text inside the frame but closer than SAFE_X / SAFE_Y px to an edge;
- `text_clipped` (major): glyphs the browser does not hit at their own position: a parent clip or overflow cuts them;
- `text_crossed` (major): a stroke or shape painted over glyphs (a [data-qc="strike"] line crossing out its own figure
  on purpose is exempt), or a line running directly under glyphs with no
  plate between (the "$USPENDED" line);
- `text_overlap` (major): another text (a different string) painted over or under the glyphs;
- `text_overhang` (major): the word sits on a plate (a stamp, a pill, a card) but some glyphs hang off it;
- `text_caption` (major, on EVERY sampled frame, entrances included): a large graphic text (a figure, a title: >=
  CAPTION_BIG_PX) whose inked rows meet a live caption's pill, or that the caption is painted over. Was: the
  Spotlight's "$40M" rose from 120px low through its first frames with the caption pill over the "4" and "0"
  (salad_back u061 +1..+8), and only settled frames were judged;
- `text_repeat` (minor): one word set twice in one picture at sizes TEXT_REPEAT_RATIO apart, not as one label (a
  ticket that read "TICKET" / "Ticket" / "TICKET", ep02 u003);
- `label_run` (major): two separate labels on one baseline (|dy| < LABEL_RUN_DY em) with a gap under LABEL_RUN_GAP em
  read as one phrase: the Money Pipe's gate labels read "DEVALUE MOVE MONEY" and "SHUT DOWN BANKRUPTCY". Two runs of
  one label are one label: one slot, or one line set (the probe's `grp`: an HTML block's word or glyph spans, an SVG
  <text>'s tspans, a [data-label] row such as a calendar's weekday heads); a lone mark (a hanging quote) is not a label;
- `covered_part` (major): a labelled part or token ([data-part]) that a callout or card ([data-callout], painted after
  it) covers partly: more than COVER_MIN and less than all of its box ("2¢" cut by the "$7.8B" callout, the DAILY tag
  on the coin). Wholly covered is hidden, which is clean; a callout of the part itself (data-callout = the part's id)
  is the part's own;
- `text_truncated` (major) / `text_overflow` (minor): ellipsized text whose full string is in the beat's props, a
  short title or label ending in an ellipsis ("Floor of the New York Stock…"), or an HTML box whose text overflows
  its hidden-overflow box.

The type-size floor is NOT repeated here: studio.editorial.layout_qc (T1) already measures every text's rendered
px from the same render (renderer/layout.mjs), and run_geometry returns both sidecars from one pass.
"""
from __future__ import annotations

import json
import re
import subprocess
import time
from pathlib import Path

from .cut_qc import Finding

RENDERER = Path(__file__).resolve().parents[2] / "renderer"
SAFE_X, SAFE_Y = 36, 20      # px at 1080p: brand chrome sits at 40+ px; nothing should sit nearer the edge
VEIL_AREA = 0.25             # an occluder this big (share of frame) is a veil, a vignette or a backdrop, not a mark
PLATE_AREA = 0.25            # a plate is smaller than this; a card filling the frame is the ground
MIN_OPACITY = 0.3            # text fading in or out is not judged
DISSOLVE_WINDOW = 24         # frames after a cut a transition (a crossfade, a carry) may still be running
DISSOLVE_MIN_OPACITY = 0.15  # text this faint in a dissolve is not read
DISSOLVE_COVER = 0.3         # share of the smaller text's ink the other covers: the two read as one jumble
DISSOLVE_BIG_PX = 60         # both this big (figures, titles): major
TEXT_REPEAT_RATIO = 1.6       # one word at sizes this far apart in one picture is said twice, not echoed
TEXT_REPEAT_EXEMPT = {"route_map"}   # a map's title may name the place it marks
LABEL_RUN_GAP = 1.0          # em: two labels on one baseline closer than this read as one phrase
LABEL_RUN_DY = 0.4           # em: baselines this close are one line
LABEL_STAGGER_GAP = 0.75     # em: ... side by side this close (near abutment)
LABEL_STAGGER_SIZE = 1.25    # ... and of one size: ink heights within this ratio
LABEL_STAGGER_VGAP = 0.6     # em: labels on different lines, side by side, whose rows are this close still run together
COVER_MIN = 0.10             # share of a part's box a callout may cover before the part reads as cut
OWNER = {"text_repeat": "shots", "label_run": "shots", "covered_part": "shots", "text_caption": "shots", "text_off_frame": "shots", "text_unsafe": "shots", "text_clipped": "shots", "text_crossed": "shots",
         "text_overlap": "shots", "text_overhang": "shots", "text_truncated": "shots", "text_overflow": "shots",
         "text_dressing": "shots", "content_off_paper": "shots", "map_scale": "shots", "lopsided": "shots",
         "text_dissolve": "renderer", "caption_crowd": "shots", "edge_sliver": "shots", "part_cut": "shots",
         "under_chrome": "shots"}
BALANCE_OPTICAL_Y = 0.46     # the frame's optical centre (share of its height): a picture balanced on it sits a little high
BALANCE_OFF = 0.15           # the content's ink centroid this far from the frame's centre (share of the frame) is lopsided
BALANCE_MARGIN = 3.0         # ... or one margin of its ink box this many times its opposite's
BALANCE_MARGIN_MIN = 0.2     # (only when the larger margin is this share of the frame: 30px vs 90px is a layout, not a lean)
BALANCE_EDGE = 48            # px: a margin within about a cell of the edge is ink reaching it (a crop), not a margin
BALANCE_Q = 0.03             # the ink box: the mass between these quantiles (a stray tick does not move it)
BALANCE_MIN_MASS = 0.004     # ink under this share of the frame is too little to lean (an empty frame is join_flash's)
# [data-balance] values that declare an off-centre placement; "scale": a picture whose weight is its data (a scale
# chart's reference square, as big as the figures make it)
BALANCE_INTENTS = {"thirds", "bleed", "geo", "paper", "scale"}
MAP_MIN_SPREAD = 0.15        # a map's marked places span at least this share of the frame (or a lens parts them)
LOCATOR_MAX_KM = 1200        # a one-place locator frames at most this many km across (New York in the whole
                             # Northeast at zoom 7 was ~4300 km: one dot in 90% irrelevant coast)
PAPER_TOL = 4                # px at 1080: content this far past its ground's paper box has left the sheet
CAPTION_BIG_PX = 60          # graphic text this large (1080p) is a figure or a title: a caption may never sit on it
CAPTION_CROWD = 16           # px at 1080p: graphic text ending nearer than this above a caption pill reads as part of it
CAPTION_PAD = (12, 8)        # the caption pill's padding around its words (px at 1080p): the pill is the occluder
ENTRANCE = (1, 6)            # frames after the cut sampled for every graphic beat: the entrance, where a figure
                             # rising or sliding in can pass under the caption band before it settles
# components whose state changes after the settled frame (builds, camera moves): sampled twice
BUSY = {"spine_diagram", "macro_insert", "route_map", "comparison", "scale_chart", "unit_grid", "doc_quote",
        "money_pipe", "timeline", "bar_chart", "line_chart", "map_pins", "portrait_roster", "name_wall", "running_ledger"}


# ----------------------------------------------------------------------------------------------- sampling

def camera_lands_last(beat: dict) -> bool:
    """A Money Pipe beat whose camera travels from one framing to another across the whole beat (a named
    from_focus: MoneyPipe eases cam over every frame), so it rests only at the end. Its 60%-in "settled" frame is
    mid-move: a word the pull-back is bringing in still sits at the frame edge (ep01 u033: UNITED 20px from the
    right edge at 60%, 184px in when the camera lands)."""
    g = beat.get("graphic") or {}
    p = g.get("props") or {}
    return (g.get("component") == "money_pipe" and bool(p.get("from_focus")) and bool(p.get("cam"))
            and p.get("from_cam") != p.get("cam"))


def settled_at(beat: dict, fps: int) -> int:
    """The frame a beat is judged settled at: layout_qc.settled_frame, or the last frame but one for a beat whose
    camera lands only at its end (camera_lands_last)."""
    from .layout_qc import settled_frame
    if camera_lands_last(beat):
        return beat["start_frame"] + max(0, beat["duration_frames"] - 2)
    return settled_frame(beat, fps)


def sample_frames(plan: dict, *, early: float = 0.4) -> dict[int, str]:
    """{frame: beat id}: every graphic beat's settled frame (settled_at) and its ENTRANCE frames (cut +1 and +6: an
    entrance that rises through the caption band is over before the settled frame), its last frame, its cut frame and
    the frame before it (the join, cut_qc.join_findings); busy components also
    at `early` of the beat, when a build or a camera move is half done."""
    from .layout_qc import probe_beats
    out: dict[int, str] = {}
    for b in probe_beats(plan):
        for e in ENTRANCE:
            if e < b["duration_frames"]:
                out.setdefault(b["start_frame"] + e, b["id"])
        out[settled_at(b, plan["fps"])] = b["id"]
        # a transition's middle (a crossfade, a carry): dissolve_findings; +6 is ENTRANCE's, +10 the later half
        if (b.get("transition_in") or "hard_cut") != "hard_cut" or b.get("carry"):
            for e in (3, 10):
                if e < b["duration_frames"]:
                    out.setdefault(b["start_frame"] + e, b["id"])
        # the last frame: an exit, or a camera still travelling when the next shot cuts in
        out.setdefault(b["start_frame"] + b["duration_frames"] - 1, b["id"])
        # the join: the cut frame and the outgoing frame before it (cut_qc.join_findings: jumps and pops)
        if b["start_frame"] > 0:
            out[b["start_frame"] - 1] = b["id"]   # the join is the incoming beat's (not the last frame of the one before)
            out.setdefault(b["start_frame"], b["id"])
        comp = (b.get("graphic") or {}).get("component")
        if comp in BUSY and b["duration_frames"] >= 30:
            out[b["start_frame"] + int(early * b["duration_frames"])] = b["id"]
    return dict(sorted(out.items()))


def run_geometry(plan_path: Path, out_dir: Path, *, public: Path | None = None, frames: list[int] | None = None,
                 timeout: float = 1800) -> tuple[dict, dict, float]:
    """One render pass (renderer/layout.mjs --geometry) over the sampled frames: returns the layout sidecar (for
    layout_qc), the geometry sidecar (for geometry_findings) and the wall seconds it took."""
    plan = json.loads(Path(plan_path).read_text())
    frames = frames or list(sample_frames(plan))
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    lay, geo = out_dir / "layout_probe.json", out_dir / "geometry.json"
    cmd = ["node", str(RENDERER / "layout.mjs"), str(Path(plan_path).resolve()), str(lay.resolve()),
           "--frames", ",".join(map(str, frames)), "--geometry", str(geo.resolve())]
    if public:
        cmd += ["--public", str(Path(public).resolve())]
    t0 = time.time()
    subprocess.run(cmd, check=True, cwd=RENDERER, timeout=timeout, capture_output=True)
    return json.loads(lay.read_text()), json.loads(geo.read_text()), time.time() - t0


# ----------------------------------------------------------------------------------------------- findings

def _strings(x) -> list[str]:
    if isinstance(x, str):
        return [x]
    if isinstance(x, dict):
        return [s for v in x.values() for s in _strings(v)]
    if isinstance(x, list):
        return [s for v in x for s in _strings(v)]
    return []


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def _truncated(text: str, props: list[str]) -> str | None:
    """The full string, if `text` is an ellipsized cut of a longer prop string."""
    t = text.rstrip()
    if not (t.endswith("…") or t.endswith("...")):
        return None
    stem = _norm(t.rstrip(".…").rstrip())
    if len(stem) < 4:
        return None
    for p in props:
        n = _norm(p)
        if n.startswith(stem) and len(n) > len(stem) + 1 and not n.rstrip().endswith(("…", "...")):
            return p
    return None


def _cut_label(text: str) -> bool:
    """A short title or label (<= 6 words, not a quotation) ending in an ellipsis: a cut, not an authored pause."""
    t = text.strip()
    if not (t.endswith("…") or t.endswith("...")) or re.search(r"[\"“”‘’]", t[:2]):
        return False
    return len(t.rstrip(".…").split()) <= 6


def _quote_run(beat: dict, comp: str, text: str) -> bool:
    """A run of a doc quote's own passage: DocQuote sets the highlight and the words after it as separate runs, so a
    short tail ending in the quote's authored '…' is the document's elision, not a label cut off (e2e golden:
    'was 3.69 cents…')."""
    if comp != "doc_quote":
        return False
    body = ((beat.get("graphic") or {}).get("props") or {}).get("text")
    if not isinstance(body, str):
        return False
    run = _norm(text.strip().rstrip(".…"))
    if not run:   # the quote's lone leading '…', set as its own run before the words build in
        return body.strip().lstrip("\"\u201c\u2018'").startswith(("…", "..."))
    return run in _norm(body)


def _ink_apart(x: dict, o: dict, texts: list[dict]) -> bool:
    """The other text's inked glyphs do not reach this text's ink: what the hit test found is only its line box (a
    738px "2" set in HTML owns a line box from y 93, 170px above its ink, so the pill "Almost" above it read as
    drawn on it: ep01 u091)."""
    k = x.get("ink") or x["box"]
    ob = o.get("box") or [0, 0, 0, 0]
    for t in texts:
        if t is x or _norm(t["text"]) != _norm(o.get("text") or "") or not t.get("ink"):
            continue
        if not (t["box"][0] < ob[2] and ob[0] < t["box"][2] and t["box"][1] < ob[3] and ob[1] < t["box"][3]):
            continue   # another text with the same words elsewhere
        q = t["ink"]
        return q[2] <= k[0] or k[2] <= q[0] or q[3] <= k[1] or k[3] <= q[1]
    return False


def frame_findings(beat: dict, geo: dict, frame: int, *, fps: int, width: int = 1920, height: int = 1080,
                   settled: bool = True) -> list[Finding]:
    """Findings for one sampled frame of one beat. `geo` is one frame of the geometry sidecar. An unsettled frame
    (mid-build) is not judged for edges and clips (an entrance slides in, a wipe reveals) and what it shows of
    crossings and overlaps is minor."""
    k = 1080 / float(height or 1080)
    sx, sy = SAFE_X / k, SAFE_Y / k
    t = round(frame / fps, 2)
    bid = beat["id"]
    comp = (beat.get("graphic") or {}).get("component", beat.get("kind"))
    where = f"{bid} ({comp})"
    props = _strings((beat.get("graphic") or {}).get("props") or {})
    occ = geo.get("occluders") or []
    out: list[Finding] = []

    def add(check, sev, text, detail, fix, always=False, **data):
        if not settled and not always:
            if check in ("text_off_frame", "text_unsafe", "text_clipped", "text_overflow"):
                return
            sev, detail = "minor", detail + " (mid-build)"
        out.append(Finding(check, t, f'{where}: "{text[:40]}" {detail}', fix, sev, bid,
                           {"text": text[:80], "frame": frame, "send_back_to": OWNER[check], **data}))

    if settled:
        out += balance_findings(beat, geo, frame, fps=fps, width=width, height=height)
        out += text_repeat_findings(beat, geo, frame, fps=fps)
        out += label_run_findings(beat, geo, frame, fps=fps)
        out += covered_part_findings(beat, geo, frame, fps=fps)
        out += sliver_findings(beat, geo, frame, fps=fps)
    out += dissolve_findings(beat, geo, frame, fps=fps)
    out += part_findings(beat, geo, frame, fps=fps, width=width, height=height, settled=settled,
                         drift=camera_lands_last(beat))
    out += caption_findings(beat, geo, frame, fps=fps, height=height)
    out += crowd_findings(beat, geo, frame, fps=fps, height=height)
    out += paper_findings(beat, geo, frame, fps=fps, height=height)
    out += map_findings(beat, geo, frame, fps=fps, width=width, height=height, settled=settled)
    for x in geo.get("texts") or []:
        if x.get("opacity", 1) < MIN_OPACITY or x["role"] == "dressing":
            continue  # fading text is not judged; set dressing's own print (a stamp's ring) is a prop, not copy
        cap = x["role"] == "caption"
        text = x["text"]
        # the glyphs' ink (the probe measures each glyph's inked extent), not the font's em box: a display glyph's
        # box runs far past its ink ("∞" at 160px: box from y 66, ink from y 98)
        x0, y0, x1, y1 = x.get("ink") or x["box"]
        marquee = bool(x.get("marquee"))  # a marquee row runs through its band's edges by design (name wall)
        if x.get("offframe_n") and not marquee:
            add("text_off_frame", "major" if not cap else "minor", text,
                f'runs off the frame edge ({x["offframe"][:12]} cut; ink {x0:.0f},{y0:.0f}-{x1:.0f},{y1:.0f})',
                "fit the element inside the frame: lower the zoom / scale or the push-in end, shorten the text, or "
                "let the component fit its text to the width", glyphs=x["offframe"])
        elif not cap and not marquee and (x0 < sx or y0 < sy or x1 > width - sx or y1 > height - sy):
            add("text_unsafe", "minor", text, f"sits within {SAFE_X}px/{SAFE_Y}px of the frame edge "
                f"(ink {x0:.0f},{y0:.0f}-{x1:.0f},{y1:.0f})", "keep text inside the safe area")
        if x.get("clipped_n") and not cap and not marquee and x["clipped_n"] < x.get("n", 0):  # all hidden: not yet revealed
            add("text_clipped", "major", text, f'is cut by a clip or mask ({x["clipped"][:12]} not drawn)',
                "the parent clips the text: widen the box / clip, or fit the text to it", glyphs=x["clipped"])
        ov = x.get("overflow")
        if ov and ov.get("cw", 0) < 0.95 * width and not cap:
            add("text_truncated" if ov.get("ellipsis") else "text_overflow", "major" if ov.get("ellipsis") else "minor",
                text, f'overflows its box ({ov["sw"]}x{ov["sh"]} in {ov["cw"]}x{ov["ch"]})',
                "fit the text to its box (smaller size or shorter text) rather than letting the box cut it")
        full = _truncated(text, props)
        if full and not cap:
            add("text_truncated", "major", text, f'is an ellipsized cut of "{full[:60]}"',
                "show the whole line (fit it, or shorten the source text), never a cut-off sentence", full=full[:200])
        elif not cap and _cut_label(text) and not _quote_run(beat, comp, text):
            add("text_truncated", "major", text, "is a title or label cut off with an ellipsis",
                "shorten it to a whole phrase upstream (never 'Floor of the New York Stock…')")
        if cap:
            continue  # caption collisions are layout_qc's T2
        n = max(1, x.get("n", 1))
        # painted OVER the glyphs
        for h in geo.get("hits") or []:
            if h["text"] != x["id"]:
                continue
            o = occ[h["by"]]
            if o.get("area", 0) >= VEIL_AREA or o.get("role") in ("caption", "strike"):
                continue   # a strike ([data-qc="strike"]) crosses out its own figure on purpose (a superseded value)
            if o.get("role") == "dressing":
                # the set's props (a clip, a stamp, a pen) lie over the page, never over its copy: major on any
                # frame (the dressing does not move; the text it covers is on screen)
                add("text_dressing", "major", text, f'is covered by the set dressing ({o["name"]}) over {h["chars"][:12]}',
                    "place the dressing from the ground's published content box (or reserve the corner), never over "
                    "the component's text", always=True, by=o["name"], glyphs=h["chars"])
                continue
            if o["kind"] == "text":
                if _norm(o.get("text") or "") == _norm(text) or _ink_apart(x, o, geo.get("texts") or []):
                    continue  # an echo of itself (a shadow, a misregistered print), or only its line box
                add("text_overlap", "major", text, f'has "{(o.get("text") or "")[:30]}" drawn over {h["chars"][:12]}',
                    "move the labels apart (or drop one): two texts must never overlap", by=o["name"], glyphs=h["chars"])
            elif marquee and o["kind"] != "stroke":
                continue  # a marquee row passes behind the print set over it (the name wall's portrait), by design
            else:
                what = f'a line ({o["name"]}, {o.get("sw") or "?"}px{" dotted" if o.get("dash") else ""})' \
                    if o["kind"] == "stroke" else f'a shape ({o["name"]})'
                add("text_crossed", "major", text, f'is crossed by {what} drawn over {h["chars"][:12]}',
                    "draw the text above the line (z-order), route the line around the text, or give the text an "
                    "opaque plate", by=o["name"], glyphs=h["chars"])
        # painted ON: a plate, a line, another text
        backs = [b for b in geo.get("backs") or [] if b["text"] == x["id"]]
        # a map's terrain (land, coast; data-qc="terrain") is the ground its labels sit on, not a plate or a line
        plates = [b for b in backs if b["on"] >= 0 and occ[b["on"]]["kind"] in ("fill", "box", "media")
                  and occ[b["on"]].get("area", 1) < PLATE_AREA and occ[b["on"]].get("role") != "terrain"]
        plate = max(plates, key=lambda b: len(b.get("strong", b["idx"])), default=None)
        if plate and len(plate.get("strong", plate["idx"])) >= 0.5 * n:
            pel = occ[plate["on"]].get("el")
            off = sorted({i for b in backs if b["on"] < 0 or occ[b["on"]].get("el") != pel
                          for i in b.get("strong", b["idx"])})
            if off:
                g = x.get("g") or text.replace(" ", "")
                chars = "".join(g[i] if i < len(g) else "?" for i in off)
                add("text_overhang", "major", text, f'is not wholly on its plate ({occ[plate["on"]]["name"]}): '
                    f'{chars[:12]} hang off its edge ({len(off)}/{n} glyphs)',
                    "size the plate to the measured text (or fit the text to the plate); the plate must hold every "
                    "glyph", plate=occ[plate["on"]]["name"], glyphs=chars)
        else:
            pel = None
        for b in backs:
            if b["on"] < 0:
                continue
            o = occ[b["on"]]
            if o.get("area", 0) >= VEIL_AREA or o.get("el") == pel or o.get("role") in ("dressing", "terrain", "strike"):
                continue
            if o["kind"] == "stroke" and b.get("strong"):
                add("text_crossed", "major", text, f'has a line ({o["name"]}, {o.get("sw") or "?"}px'
                    f'{" dotted" if o.get("dash") else ""}) running under {b["chars"][:12]} with no plate between',
                    "route the line around the text or give the text an opaque plate", by=o["name"], glyphs=b["chars"])
            elif o["kind"] == "text" and _norm(o.get("text") or "") != _norm(text) and b.get("strong") \
                    and not _ink_apart(x, o, geo.get("texts") or []):
                add("text_overlap", "major", text, f'is drawn over "{(o.get("text") or "")[:30]}" ({b["chars"][:12]})',
                    "move the labels apart (or drop one): two texts must never overlap", by=o["name"], glyphs=b["chars"])
    return out


def balance_stats(bal: dict, box: tuple[float, float, float, float], foot: float | None = None) -> dict | None:
    """The ink mass of a geometry frame's `balance` grid within `box` (x0, y0, x1, y1; the frame, or the paper a desk
    lays its sheet on): the centroid's offset from the box's optical centre (BALANCE_OPTICAL_Y; share of its size, + =
    right / low), the ink box
    (BALANCE_Q quantiles) and its four margins, the bottom one to `foot` (the caption band's top) when given. None
    when there is no ink."""
    cell, gw = bal.get("cell") or 40, bal.get("w") or 1
    x0, y0, x1, y1 = box
    pts = []
    for i, w in bal.get("m") or []:
        cx, cy = (i % gw + 0.5) * cell, (i // gw + 0.5) * cell
        if x0 <= cx <= x1 and y0 <= cy <= y1 and w > 0:
            pts.append((cx, cy, float(w)))
    tot = sum(p[2] for p in pts)
    if not tot:
        return None

    def quant(ax, q):
        acc = 0.0
        for p in sorted(pts, key=lambda p: p[ax]):
            acc += p[2]
            if acc >= q * tot:
                return p[ax] + (-cell / 2 if q < 0.5 else cell / 2)
        return pts[-1][ax]
    W, H = x1 - x0, y1 - y0
    cx = sum(p[0] * p[2] for p in pts) / tot
    cy = sum(p[1] * p[2] for p in pts) / tot
    ink = [quant(0, BALANCE_Q), quant(1, BALANCE_Q), quant(0, 1 - BALANCE_Q), quant(1, 1 - BALANCE_Q)]
    return {"mass": tot / (W * H), "dx": (cx - (x0 + W / 2)) / W, "dy": (cy - (y0 + BALANCE_OPTICAL_Y * H)) / H, "ink": ink,
            "margins": {"left": max(0.0, ink[0] - x0), "right": max(0.0, x1 - ink[2]),
                        "top": max(0.0, ink[1] - y0), "bottom": max(0.0, min(y1, foot or y1) - ink[3])}}


def balance_box(geo: dict, width: int = 1920, height: int = 1080) -> tuple[tuple[float, float, float, float], float]:
    """The box a frame's picture is balanced in (the frame, or the paper a desk lays its sheet on as far as the frame
    shows it) and its foot for the bottom margin: the caption band's top, which every layout keeps clear (a picture
    centred on the frame has its bottom margin to the captions, not to the frame's edge)."""
    paper = (geo.get("paper") or [None])[0]
    cap = [x["ink"][1] if x.get("ink") else x["box"][1] for x in geo.get("texts") or []
           if x.get("role") == "caption" and x.get("opacity", 1) >= 0.3]
    foot = min([float(height)] + [c - CAPTION_PAD[1] * 2 for c in cap])
    if paper:
        return (max(0.0, paper[0]), max(0.0, paper[1]), min(float(width), paper[2]), min(float(height), paper[3])), foot
    return (0.0, 0.0, float(width), float(height)), foot


def balance_findings(beat: dict, geo: dict, frame: int, *, fps: int, width: int = 1920,
                     height: int = 1080) -> list[Finding]:
    """`lopsided` (minor): the settled picture's content (its ink, without chrome, captions, dressing, terrain or the
    ground) leans: its centroid sits more than BALANCE_OFF of the frame from the centre on either axis, or one margin
    of its ink box is BALANCE_MARGIN times its opposite. A "$233,509.93" sitting on the caption band with the top
    60% of the frame empty (ep02 u038). Declared intent is not judged: a [data-balance] placement (thirds, bleed,
    geo, paper) and a map (its subject sits where geography puts it). A desk's sheet is judged on its paper."""
    bal = geo.get("balance")
    if not bal or geo.get("maps") or set(bal.get("intent") or []) & BALANCE_INTENTS:
        return []
    box, foot = balance_box(geo, width, height)
    st = balance_stats(bal, box, foot)
    if not st or st["mass"] < BALANCE_MIN_MASS:
        return []
    bid = beat["id"]
    comp = (beat.get("graphic") or {}).get("component", beat.get("kind"))
    W = box[2] - box[0]
    why = []
    if abs(st["dx"]) > BALANCE_OFF:
        why.append(f"its centre of ink is {abs(st['dx']):.0%} {'right' if st['dx'] > 0 else 'left'} of centre")
    if abs(st["dy"]) > BALANCE_OFF:
        why.append(f"its centre of ink is {abs(st['dy']):.0%} {'below' if st['dy'] > 0 else 'above'} centre")
    m = st["margins"]
    # across only: down the frame every layout fills to the caption band (its foot is fixed, its top is its own),
    # so a vertical lean is the centroid's to judge (a ticket's rows under its band are not a fallen picture)
    for a, b_, dim in (("left", "right", W), ("right", "left", W)):
        # ink that reaches the edge is cropped there (a print, a diagram the camera is close on): a framing choice,
        # not a margin; its centre of ink still counts
        if m[b_] < BALANCE_EDGE:
            continue
        if m[a] >= BALANCE_MARGIN_MIN * dim and m[a] >= BALANCE_MARGIN * m[b_]:
            why.append(f"its {a} margin ({m[a]:.0f}px) is {m[a] / m[b_]:.1f}x its {b_} ({m[b_]:.0f}px)")
    if not why:
        return []
    heavy = ", ".join(h["name"] for h in (bal.get("heavy") or [])[:3])
    return [Finding("lopsided", round(frame / fps, 2), f"{bid} ({comp}): the picture leans: " + "; ".join(why)
                    + (f" (heaviest: {heavy})" if heavy else ""),
                    "place the content on the frame's optical centre (or on a third, declared with data-balance)",
                    "minor", bid, {"text": "", "frame": frame, "send_back_to": OWNER["lopsided"],
                                   "dx": round(st["dx"], 3), "dy": round(st["dy"], 3),
                                   "margins": {k: round(v) for k, v in m.items()}})]


def _slot(x: dict) -> str | None:
    """The data-slot a text belongs to ('text@dial#...' -> 'dial'): runs of one slot are one label."""
    m = re.match(r"[^@#]*@([^#]+)", x.get("name") or "")
    return m.group(1) if m else None


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9$%]", "", text.lower())


def text_repeat_findings(beat: dict, geo: dict, frame: int, *, fps: int) -> list[Finding]:
    """`text_repeat` (minor): one word set twice in one picture at different sizes (TEXT_REPEAT_RATIO apart), not as
    one label: a ticket that read "TICKET" on its band, "Ticket" on its face and "TICKET" on its stub (ep02 u003). A
    stamp's ring and face ([data-label] group), a word drawn twice in place (same size) and a map, whose title may name
    the place it marks, are not repeats. Settled frames only."""
    bid = beat["id"]
    comp = (beat.get("graphic") or {}).get("component", beat.get("kind"))
    if comp in TEXT_REPEAT_EXEMPT:
        return []
    seen: dict[str, list[dict]] = {}
    for x in geo.get("texts") or []:
        if x["role"] != "graphic" or x.get("opacity", 1) < 0.5 or x.get("hidden"):
            continue
        k = _key(x.get("text") or "")
        if sum(ch.isalpha() for ch in k) >= 3:
            seen.setdefault(k, []).append(x)
    out = []
    for k, xs in seen.items():
        groups = {x.get("grp") for x in xs}
        px = [x.get("px") or 0 for x in xs]
        if len(groups) < 2 or min(px) <= 0 or max(px) / min(px) < TEXT_REPEAT_RATIO:
            continue
        # a label set that holds the word at both sizes (a stamp's ring and face) is one label, drawn twice in place
        # or not (MacroInsert draws its sheet twice, one copy per layer)
        sizes = {g: {round(x.get("px") or 0) for x in xs if x.get("grp") == g} for g in groups}
        if any(max(v) / max(1, min(v)) >= TEXT_REPEAT_RATIO for v in sizes.values()):
            continue
        out.append(Finding("text_repeat", round(frame / fps, 2), f'{bid} ({comp}): "{xs[0]["text"][:30]}" is set '
                           f"{len(groups)} times ({', '.join(f'{p:.0f}px' for p in sorted(set(px), reverse=True))})",
                           "say it once: drop the smaller copies (a label that only repeats the word adds nothing)",
                           "minor", bid, {"text": xs[0]["text"][:80], "frame": frame, "send_back_to": OWNER["text_repeat"]}))
    return out


def _caps_label(text: str) -> bool:
    """A short label in capitals (the kit sets its labels in tracked caps), not a word of running text."""
    letters = [ch for ch in text if ch.isalpha()]
    return bool(letters) and all(ch.isupper() for ch in letters) and len(text.split()) <= 3


def label_run_findings(beat: dict, geo: dict, frame: int, *, fps: int) -> list[Finding]:
    """`label_run`: two separate graphic labels on one baseline with less than LABEL_RUN_GAP em between them, which a
    viewer reads as one phrase ("DEVALUE MOVE MONEY"). Settled frames only (an entrance may pass a neighbour)."""
    bid = beat["id"]
    comp = (beat.get("graphic") or {}).get("component", beat.get("kind"))
    t = round(frame / fps, 2)
    xs = [x for x in geo.get("texts") or [] if x["role"] == "graphic" and x.get("opacity", 1) >= MIN_OPACITY
          and not x.get("marquee") and not x.get("hidden") and (x.get("text") or "").strip()]
    # one copy of a word drawn twice in place (a layer under a mask, a shadow) is one text
    xs = list({(x["text"], tuple(round(v) for v in x["box"])): x for x in xs}.values())
    xs.sort(key=lambda x: x["box"][0])
    out = []
    for i, a in enumerate(xs):
        for b in xs[i + 1:]:
            em = max(1.0, min(a.get("px") or 0, b.get("px") or 0) or min(a["box"][3] - a["box"][1], b["box"][3] - b["box"][1]))
            gap = b["box"][0] - a["box"][2]
            if gap >= LABEL_RUN_GAP * em:
                continue
            if gap < 0:
                continue
            stagger = abs(a["box"][3] - b["box"][3]) >= LABEL_RUN_DY * em
            if stagger:
                # half a line up or down, side by side, rows nearly touching: still read as one run ("MOVE MONEY
                # FLIGHTS SHUT DOWN", ep01 u047: FLIGHTS 14px above the exits' row, 20px from SHUT DOWN)
                ka, kb = a.get("ink") or a["box"], b.get("ink") or b["box"]
                vgap = max(ka[1], kb[1]) - min(ka[3], kb[3])
                if vgap >= LABEL_STAGGER_VGAP * em or not (_caps_label(a["text"]) and _caps_label(b["text"])):
                    continue   # labels only: the words of a set paragraph (a quote's lines) stagger by design
                # and only a pair of one size that nearly abuts: an 18px exit word 11px from a 34px FLIGHTS on
                # another line is two labels, not a phrase (tests/test_label_run_covered_part.py)
                ha, hb = ka[3] - ka[1], kb[3] - kb[1]
                if gap > LABEL_STAGGER_GAP * em or max(ha, hb) > LABEL_STAGGER_SIZE * max(1.0, min(ha, hb)):
                    continue
            if _slot(a) and _slot(a) == _slot(b):
                continue
            # one label: the words of one line set (a paragraph, a row of digits, a [data-label] group)
            if a.get("grp") is not None and a.get("grp") == b.get("grp"):
                continue
            # a lone mark (a hanging quote, a comma) reads with the word beside it
            if not any(ch.isalnum() for ch in a["text"]) or not any(ch.isalnum() for ch in b["text"]):
                continue
            where = "half a line apart" if stagger else "on one line"
            out.append(Finding("label_run", t, f'{bid} ({comp}): "{a["text"][:30]}" and "{b["text"][:30]}" sit {where}, '
                               f"{gap:.0f}px apart ({gap / em:.2f} em): they read as one phrase",
                               "give neighbouring labels a clear gap of at least 1.5 em, or stagger, wrap or drop one",
                               "major", bid, {"text": f'{a["text"][:40]} | {b["text"][:40]}', "frame": frame,
                                              "send_back_to": OWNER["label_run"], "gap_em": round(gap / em, 2)}))
    return out


def covered_part_findings(beat: dict, geo: dict, frame: int, *, fps: int) -> list[Finding]:
    """`covered_part`: a labelled part or token partly covered by a callout or card painted over it (COVER_MIN ..
    under 1 of its box). Settled frames only."""
    bid = beat["id"]
    comp = (beat.get("graphic") or {}).get("component", beat.get("kind"))
    t = round(frame / fps, 2)
    out = []
    for p in geo.get("parts") or []:
        c = p.get("covered")
        if not c or not (COVER_MIN < c["cov"] < 0.999):
            continue
        out.append(Finding("covered_part", t, f'{bid} ({comp}): the part "{p["part"]}" is {c["cov"] * 100:.0f}% covered '
                           f'by the callout "{c["by"]}": it reads as cut',
                           "move the callout off the part, or hide the part cleanly while the callout is up",
                           "major", bid, {"text": p["part"], "by": c["by"], "frame": frame,
                                          "send_back_to": OWNER["covered_part"], "cover": c["cov"]}))
    return out


def dissolve_findings(beat: dict, geo: dict, frame: int, *, fps: int) -> list[Finding]:
    """`text_dissolve`: in the first DISSOLVE_WINDOW frames of a beat that arrives by a transition (anything but a
    hard cut, or a carry), two DIFFERENT texts over the same place, at least one of them part-way faded: one picture
    cross-dissolving into the next with its words on top of each other (ep02 u046: "$356,000" under a 42% "38,000,000"
    for six frames, neither readable). Text and its own echo (a shadow, an outline copy) is not a dissolve; neither is
    a word inside a longer one (a counter's digits). Major when both are display size."""
    start = beat["start_frame"]
    if not (0 <= frame - start < DISSOLVE_WINDOW):
        return []
    if (beat.get("transition_in") or "hard_cut") == "hard_cut" and not beat.get("carry"):
        return []
    xs = [x for x in geo.get("texts") or [] if x["role"] not in ("caption", "chrome")
          and x.get("opacity", 1) >= DISSOLVE_MIN_OPACITY and (x.get("ink") or x.get("box"))]
    out: list[Finding] = []
    seen = set()
    for i, a in enumerate(xs):
        for c in xs[i + 1:]:
            ta, tc = _norm(a["text"]), _norm(c["text"])
            if not ta or not tc or ta == tc or ta in tc or tc in ta:
                continue
            if min(a.get("opacity", 1), c.get("opacity", 1)) >= 0.95:
                continue  # both fully drawn: text_overlap's to judge, not a dissolve
            ka, kc = a.get("ink") or a["box"], c.get("ink") or c["box"]
            w = min(ka[2], kc[2]) - max(ka[0], kc[0])
            h = min(ka[3], kc[3]) - max(ka[1], kc[1])
            if w <= 0 or h <= 0:
                continue
            small = min((ka[2] - ka[0]) * (ka[3] - ka[1]), (kc[2] - kc[0]) * (kc[3] - kc[1]))
            if w * h < DISSOLVE_COVER * max(small, 1.0):
                continue
            key = (ta, tc)
            if key in seen:
                continue
            seen.add(key)
            big = min(a.get("px", 0), c.get("px", 0)) >= DISSOLVE_BIG_PX
            comp = (beat.get("graphic") or {}).get("component", beat.get("kind"))
            out.append(Finding("text_dissolve", round(frame / fps, 2),
                               f'{beat["id"]} ({comp}): "{a["text"][:30]}" ({a.get("opacity", 1):.0%}) and '
                               f'"{c["text"][:30]}" ({c.get("opacity", 1):.0%}) dissolve over each other '
                               f"{frame - start} frames after the cut",
                               "cut (or roll one figure into the other): never cross-dissolve two different texts "
                               "in one place", "major" if big else "minor", beat["id"],
                               {"text": a["text"][:80], "by": c["text"][:80], "frame": frame,
                                "send_back_to": OWNER["text_dissolve"]}))
    return out


def caption_findings(beat: dict, geo: dict, frame: int, *, fps: int, height: int = 1080) -> list[Finding]:
    """`text_caption`: large graphic text whose inked rows meet a live caption pill (or that a caption is painted
    over), judged as major on any frame, settled or not: a figure under the caption is unreadable on screen for as
    long as it lasts, entrance or not."""
    k = 1080 / float(height or 1080)
    texts = geo.get("texts") or []
    occ = geo.get("occluders") or []
    caps = [x for x in texts if x["role"] == "caption" and x.get("opacity", 1) >= MIN_OPACITY]
    if not caps:
        return []
    px_, py_ = CAPTION_PAD[0] / k, CAPTION_PAD[1] / k
    pills = [(c["box"][0] - px_, c["box"][1] - py_, c["box"][2] + px_, c["box"][3] + py_) for c in caps]
    over = {}
    for h in geo.get("hits") or []:
        if occ[h["by"]].get("role") == "caption":
            over.setdefault(h["text"], set()).update(h.get("chars") or "")
    comp = (beat.get("graphic") or {}).get("component", beat.get("kind"))
    out = []
    for x in texts:
        if x["role"] in ("caption", "dressing") or x.get("opacity", 1) < MIN_OPACITY or x.get("px", 0) * k < CAPTION_BIG_PX:
            continue
        ink = x.get("ink") or x["box"]
        meet = [p for p in pills if ink[0] < p[2] and ink[2] > p[0] and ink[1] < p[3] and ink[3] > p[1]]
        if not meet and x["id"] not in over:
            continue
        depth = max([ink[3] - p[1] for p in meet] or [0.0]) * k
        out.append(Finding("text_caption", round(frame / fps, 2),
                           f'{beat["id"]} ({comp}): "{x["text"][:40]}" ({x["px"] * k:.0f}px) runs under the caption '
                           f"(its ink {depth:.0f}px into the caption pill at frame +{frame - beat['start_frame']})",
                           "keep the figure above the caption band on every frame: an entrance may slide, scale or "
                           "fade, never rise through the captions", "major", beat["id"],
                           {"text": x["text"][:80], "frame": frame, "send_back_to": OWNER["text_caption"],
                            "depth_px": round(depth, 1), "ink": ink}))
    return out


def crowd_findings(beat: dict, geo: dict, frame: int, *, fps: int, height: int = 1080) -> list[Finding]:
    """`caption_crowd` (minor): graphic text whose ink ends less than CAPTION_CROWD px above a live caption's pill,
    side by side with it, once the entrance is over: the line reads as part of the subtitle (ep01 u032: "miles
    never to be spent" 10px over the pill after the push-in). The kit's own floors leave 20+ px."""
    if frame - beat["start_frame"] < 10:
        return []
    k = 1080 / float(height or 1080)
    texts = geo.get("texts") or []
    caps = [x for x in texts if x["role"] == "caption" and x.get("opacity", 1) >= 0.9]
    if not caps:
        return []
    px_, py_ = CAPTION_PAD[0] / k, CAPTION_PAD[1] / k
    top = min(c["box"][1] for c in caps) - py_
    x0, x1 = min(c["box"][0] for c in caps) - px_, max(c["box"][2] for c in caps) + px_
    comp = (beat.get("graphic") or {}).get("component", beat.get("kind"))
    out = []
    for x in texts:
        if x["role"] != "graphic" or x.get("opacity", 1) < 0.5:
            continue
        ink = x.get("ink") or x["box"]
        gap = (top - ink[3]) * k
        if ink[2] > x0 and ink[0] < x1 and 0 <= gap < CAPTION_CROWD:
            out.append(Finding("caption_crowd", round(frame / fps, 2),
                               f'{beat["id"]} ({comp}): "{x["text"][:40]}" ends {gap:.0f}px above the caption pill: it '
                               "reads as part of the subtitle", "keep graphic text at least 20px clear of the caption "
                               "band after the camera's push", "minor", beat["id"],
                               {"text": x["text"][:80], "frame": frame, "send_back_to": OWNER["caption_crowd"],
                                "gap_px": round(gap, 1)}))
    return out


TAG_ZONE = (0.0, 0.0, 660.0, 82.0)          # the chapter tag's corner (diagram_layout BANDS["tag"]), 1080p px
BRAND_ZONE = (1640.0, 1016.0, 1920.0, 1080.0)  # the "by Line Item" mark (diagram_layout BRAND)
DISPLAY_PX = 120             # text this big is a display figure: held to the chapter tag's words, not its corner
PART_CUT_MIN = 0.03          # share of a part's box past the frame edge before it reads as cut (not a stroke's overhang)


def part_findings(beat: dict, geo: dict, frame: int, *, fps: int, width: int = 1920, height: int = 1080,
                  settled: bool = True, drift: bool = False) -> list[Finding]:
    """`part_cut` (major): a drawn part ([data-part], its label inside the group) hangs off the frame edge: the eye
    reads a part cut in half, the clipped "S" class (ep01 Money Pipe: the UNITED seal 9-32% off in u029..u045, CHASE
    40% off in u040, YOUR CARD in u042, u049). `under_chrome` (major): a part, or a graphic label, under the chapter
    tag (while it shows), the brand mark or a live caption pill (FLIGHTS under the tag in u037..u046, CAYMAN CO. under
    the caption in u049). Judged on settled frames and on every frame of a whole-beat camera drift (a slow pan is
    watched); a frame in a quick camera move or a transition is minor (mid-move)."""
    k = 1080 / float(height or 1080)
    W, H = width / k, height / k
    rel = frame - beat["start_frame"]
    if rel < 0:
        return []   # the join frame shows the beat before (cut_qc.join_findings judges it)
    comp = (beat.get("graphic") or {}).get("component", beat.get("kind"))
    moving = not settled and not drift
    sev = "minor" if moving or rel < ENTRANCE[1] else "major"
    tail = " (mid-move)" if sev == "minor" else ""
    out: list[Finding] = []

    def add(check, what, detail, fix, **data):
        out.append(Finding(check, round(frame / fps, 2), f'{beat["id"]} ({comp}): {what} {detail}{tail}', fix, sev,
                           beat["id"], {"text": what, "frame": frame, "send_back_to": OWNER[check], **data}))

    texts = geo.get("texts") or []
    zones = []
    if any(t["role"] == "chrome" and _meets(t["box"], TAG_ZONE, k) for t in texts):
        zones.append(("the chapter tag", TAG_ZONE))
    zones.append(("the brand mark", BRAND_ZONE))
    px_, py_ = CAPTION_PAD[0] / k, CAPTION_PAD[1] / k
    for c in texts:
        if c["role"] == "caption" and c.get("opacity", 1) >= MIN_OPACITY:
            zones.append(("the caption", ((c["box"][0] - px_) * k, (c["box"][1] - py_) * k, (c["box"][2] + px_) * k,
                                          (c["box"][3] + py_) * k)))
    for p in geo.get("parts") or []:
        b = p["box"]
        area = max(1.0, (b[2] - b[0]) * (b[3] - b[1]))
        vis = max(0.0, min(W, b[2]) - max(0.0, b[0])) * max(0.0, min(H, b[3]) - max(0.0, b[1]))
        gone = 1 - vis / area
        if vis >= 16 / k / k and gone >= PART_CUT_MIN:
            add("part_cut", p["part"], f"hangs {gone:.0%} off the frame edge", "fit the camera to whole parts and their "
                "labels; a part that cannot fit fades out (and the pipe that leads to it), never hangs off an edge",
                box=b, gone=round(gone, 3))
    # a display figure (a hero number's 900px glyph) is held to the tag's own words, not its corner: its ink box
    # runs to the frame's top over the corner's empty right half without meeting the tag
    tag_words = [(t["box"][0] * k - 16, t["box"][1] * k - 16, t["box"][2] * k + 16, t["box"][3] * k + 16)
                 for t in texts if t["role"] == "chrome" and _meets(t["box"], TAG_ZONE, k)]
    # a figure big enough for text_caption is left to it (and to layout_qc) under the caption
    big = [z for z in zones if z[1] is not TAG_ZONE and z[0] != "the caption"] + [("the chapter tag", w) for w in tag_words]
    mid = [z for z in zones if z[0] != "the caption"]
    named = [(p["part"], p["box"], zones) for p in geo.get("parts") or []]
    named += [(f'"{t["text"][:30]}"', t.get("ink") or t["box"],
               big if t.get("px", 0) * k >= DISPLAY_PX else mid if t.get("px", 0) * k >= CAPTION_BIG_PX else zones)
              for t in texts if t["role"] == "graphic" and t.get("opacity", 1) >= MIN_OPACITY]
    for what, b, zs in named:
        for zn, z in zs:
            if _meets(b, z, k):
                add("under_chrome", what, f"sits under {zn}", "keep the chapter tag's corner, the brand mark and the "
                    "caption band out of the picture's usable frame", box=b, zone=zn)
                break
    return out


def _meets(b, z, k: float) -> bool:
    """A box (probe px) and a zone (1080p px) overlap."""
    return b[0] * k < z[2] and b[2] * k > z[0] and b[1] * k < z[3] and b[3] * k > z[1]


def sliver_findings(beat: dict, geo: dict, frame: int, *, fps: int) -> list[Finding]:
    """`edge_sliver` (minor), settled frames only: a mark mostly past a frame edge with a scrap of it on screen (the
    probe's balance.slivers: under 30% of its box in frame, visibly painted). A punch-in that crops a beam or a panel's
    corner leaves a fragment the eye tries to read (ep02 u062, u084, u108). Opt out with data-qc="bleed" on a mark
    meant to run off the frame."""
    out = []
    for s in ((geo.get("balance") or {}).get("slivers") or [])[:3]:
        comp = (beat.get("graphic") or {}).get("component", beat.get("kind"))
        out.append(Finding("edge_sliver", round(frame / fps, 2),
                           f'{beat["id"]} ({comp}): {s["name"]} shows {round(100 * s["on"])}% of itself at the frame '
                           "edge: a fragment, not a crop", "frame the shot so the mark is in or out, not a scrap",
                           "minor", beat["id"], {"text": s["name"], "frame": frame, "box": s["box"],
                                                 "send_back_to": OWNER["edge_sliver"]}))
    return out


def paper_findings(beat: dict, geo: dict, frame: int, *, fps: int, height: int = 1080) -> list[Finding]:
    """`content_off_paper`: graphic content laid on a ground's sheet (the Desk's page publishes its paper box) that
    runs past the paper onto the folder or the wood, a text by its glyphs, a bar or a plate by its painted box. Major
    on any frame: a chart is drawn ON the sheet, so nothing of it may leave the sheet."""
    paper = geo.get("paper") or []
    if not paper:
        return []
    k = 1080 / float(height or 1080)
    tol = PAPER_TOL / k
    px0, py0, px1, _ = paper[0]
    bid = beat["id"]
    comp = (beat.get("graphic") or {}).get("component", beat.get("kind"))
    t = round(frame / fps, 2)
    fix = ("lay the component inside the paper's content box the ground publishes (GroundContent); never draw past "
           "the sheet")
    out = []

    def past(b):
        return max(px0 - b[0], b[2] - px1, py0 - b[1])

    for x in geo.get("texts") or []:
        if not x.get("ground") or x["role"] in ("caption", "chrome", "dressing") or x.get("opacity", 1) < MIN_OPACITY:
            continue
        if x.get("hidden"):
            continue  # no glyph of it is drawn (clipped or off the frame): nothing on the folder
        d = past(x.get("vbox") or x["box"])  # what is drawn: glyphs a clip hides are not on the folder
        if d > tol:
            out.append(Finding("content_off_paper", t, f'{bid} ({comp}): "{x["text"][:40]}" runs {d * k:.0f}px past '
                               f"its paper (box {x['box'][0]:.0f},{x['box'][1]:.0f}-{x['box'][2]:.0f},"
                               f"{x['box'][3]:.0f}; paper {px0:.0f},{py0:.0f}-{px1:.0f})", fix, "major", bid,
                               {"text": x["text"][:80], "frame": frame, "send_back_to": OWNER["content_off_paper"],
                                "past_px": round(d * k, 1)}))
    spill = [s for s in geo.get("spill") or [] if s.get("out", 0) > tol]
    if spill:
        w = max(spill, key=lambda s: s["out"])
        out.append(Finding("content_off_paper", t, f"{bid} ({comp}): {len(spill)} painted element(s) leave the paper, "
                           f"worst {w['name']} ({w['kind']}) {w['out'] * k:.0f}px past it (paper {px0:.0f},{py0:.0f}-"
                           f"{px1:.0f})", fix, "major", bid,
                           {"text": "", "by": w["name"], "frame": frame, "send_back_to": OWNER["content_off_paper"],
                            "past_px": round(w["out"] * k, 1), "n": len(spill)}))
    return out


def map_findings(beat: dict, geo: dict, frame: int, *, fps: int, width: int = 1920, height: int = 1080,
                 settled: bool = True) -> list[Finding]:
    """`map_scale`: a map framed far wider than what it marks. Two or more places that span under MAP_MIN_SPREAD
    of the frame (with no lens drawing them apart), or one place on a locator wider than LOCATOR_MAX_KM. Major on
    the settled frame (a camera move may pass through a wide view)."""
    out = []
    bid = beat["id"]
    comp = (beat.get("graphic") or {}).get("component", beat.get("kind"))
    sev = "major" if settled else "minor"
    fix = ("frame the marked places with padding (GeoRouteMap fits them; never a planner zoom wider than they need); "
           "places closer than the base map can part go in a lens")
    for m in geo.get("maps") or []:
        main = [p["c"] for p in m.get("places") or [] if p.get("kind") == "map"]
        lens = [p["c"] for p in m.get("places") or [] if p.get("kind") == "lens"]
        if len(main) >= 2:
            xs, ys = [c[0] for c in main], [c[1] for c in main]
            spread = max((max(xs) - min(xs)) / width, (max(ys) - min(ys)) / height)
            # a map that draws a lens builds it after the cut: its places are in it by the settled frame (salad u057:
            # the cut frame showed Bayonne and New York 1% apart, the lens parting them not yet drawn)
            if spread < MAP_MIN_SPREAD and len(lens) < 2 and not (m.get("lens") and not settled):
                out.append(Finding("map_scale", round(frame / fps, 2), f"{bid} ({comp}): its {len(main)} marked places "
                                   f"span {spread:.0%} of the frame (under {MAP_MIN_SPREAD:.0%}) and no lens parts them",
                                   fix, sev, bid, {"text": "", "frame": frame, "send_back_to": OWNER["map_scale"],
                                                   "spread": round(spread, 3)}))
        elif len(main) == 1 and (m.get("span_km") or 0) > LOCATOR_MAX_KM:
            out.append(Finding("map_scale", round(frame / fps, 2), f"{bid} ({comp}): one marked place on a map "
                               f"{m['span_km']:.0f} km across (a locator frames at most {LOCATOR_MAX_KM} km)", fix, sev,
                               bid, {"text": "", "frame": frame, "send_back_to": OWNER["map_scale"],
                                     "span_km": m["span_km"]}))
    return out


def geometry_findings(plan: dict, sidecar: dict) -> list[Finding]:
    """Findings from a geometry sidecar ({"frames": {frame: geometry}}) against the plan's beats, one per beat x
    check x text (the first frame it shows on)."""
    fps = plan["fps"]
    frames = {int(f): v for f, v in (sidecar.get("frames") or {}).items()}
    beats = sorted(plan["beats"], key=lambda b: b["start_frame"])
    settled = {settled_at(b, fps) for b in beats}
    seen: dict[tuple, Finding] = {}
    for f in sorted(frames):
        b = next((b for b in beats if b["start_frame"] <= f < b["start_frame"] + b["duration_frames"]), None)
        if b is None:
            continue
        for x in frame_findings(b, frames[f], f, fps=fps, width=sidecar.get("width") or plan.get("width", 1920),
                                height=sidecar.get("height") or plan.get("height", 1080), settled=f in settled):
            key = (x.beat, x.check, x.data.get("text"), x.data.get("by"))
            if key not in seen or (seen[key].severity == "minor" and x.severity == "major"):
                seen[key] = x
    out = list(seen.values())
    from .cut_qc import join_findings
    out += join_findings(plan, sidecar)   # the same picture cut to itself a little moved (join_jump / join_pop)
    if sidecar.get("errors"):
        bad = sorted(int(f) for f in sidecar["errors"])
        out.append(Finding("geometry_probe", round(bad[0] / fps, 2), f"the geometry probe failed on {len(bad)} "
                           "frame(s)", "check renderer/geometry_qc.mjs on those frames", "minor",
                           data={"frames": bad[:20], "send_back_to": None}))
    return sorted(out, key=lambda x: (x.severity != "major", x.at))


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="text geometry QC on a render plan (renders sampled frames)")
    ap.add_argument("plan", type=Path)
    ap.add_argument("--public", type=Path)
    ap.add_argument("--out", type=Path, default=Path("geometry_qc"))
    ap.add_argument("--geometry-json", type=Path, help="an existing geometry sidecar (skip rendering)")
    a = ap.parse_args(argv)
    plan = json.loads(a.plan.read_text())
    if a.geometry_json:
        geo, secs = json.loads(a.geometry_json.read_text()), 0.0
    else:
        _, geo, secs = run_geometry(a.plan, a.out, public=a.public)
    found = geometry_findings(plan, geo)
    for f in found:
        print(f"{f.severity:6} {f.at:8.2f}s {f.check:15} {f.detail}")
    print(f"{len(found)} findings over {len(geo.get('frames') or {})} frames" + (f" in {secs:.0f}s" if secs else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
