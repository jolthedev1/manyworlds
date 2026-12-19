"""Type rules for every component, measured from the renderer itself (checks T1-T3 of docs/audit/VISUAL_AUDIT.md).

The renderer's layout probe (renderer/src/qc/LayoutProbe.tsx, driven by renderer/layout.mjs) renders one settled
frame per beat and logs every visible text node: its box, its rendered px size (CSS size x the transform scale, so
a zoomed camera or a scaled-down diagram is measured as the viewer sees it), opacity and role (graphic / caption
/ chrome). One rule then applies to ALL components, not only spine_diagram:

- `type_floor` (T1): a word the narration refers to >= min_word_px (32) and a figure >= min_figure_px (48) at
  1080p; other graphic text under 24 px is reported as minor (furniture: sources, kickers);
- `caption_collision` (T2): a graphic text box under the burned-in caption is major; closer than caption_gap_px
  (24) is minor;
- `type_hierarchy` (T3): on a graphic beat the graphic's biggest text must stand >= hierarchy_ratio (1.3) x the
  caption, or the caption is the loudest thing on screen.

The numbers come from studio/craft/brand_tokens.json (type_scale), the same file the renderer reads.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from ..tokens import load as load_tokens
from .cut_qc import Finding, _norm
from .variety import mmss

RENDERER = Path(__file__).resolve().parents[2] / "renderer"
FIGURE = re.compile(r"^[^\w$€£¥]*[-+−~≈]?[$€£¥]?\s?\d[\d,.]*\s?(%|¢|×|x|[BMK]|bn|billion|million)?\b\W*$", re.I)
KEYISH = re.compile(r"[$€£¥]\s?~?\d|\d\s?[%¢×]")
FURNITURE_PX = 24


def settled_frame(beat: dict, fps: int) -> int:
    """The beat's settled frame: 0.5 s after its last sync event, or 60% in, whichever is later; inside the beat."""
    n = beat["duration_frames"]
    last = max([int(s.get("frame", 0)) for s in beat.get("sync") or []] or [0])
    f = max(last + int(0.5 * fps), int(0.6 * n))
    return beat["start_frame"] + max(0, min(n - 2, f))


def probe_beats(plan: dict) -> list[dict]:
    return [b for b in plan["beats"] if b.get("graphic") or b.get("overlay") or b.get("graphic_overlays")]


def run_probe(plan_path: Path, out: Path, *, public: Path | None = None, frames: list[int] | None = None,
              timeout: float = 1800) -> dict:
    """Render the probe frames (default: each graphic beat's settled frame) and return the sidecar json."""
    plan = json.loads(Path(plan_path).read_text())
    frames = frames or [settled_frame(b, plan["fps"]) for b in probe_beats(plan)]
    cmd = ["node", str(RENDERER / "layout.mjs"), str(plan_path), str(out), "--frames", ",".join(map(str, frames))]
    if public:
        cmd += ["--public", str(public)]
    subprocess.run(cmd, check=True, cwd=RENDERER, timeout=timeout, capture_output=True)
    return json.loads(Path(out).read_text())


def is_figure(text: str) -> bool:
    t = text.strip()
    return len(t) <= 14 and bool(FIGURE.match(t)) and bool(re.search(r"\d", t))


def _content(text: str) -> set[str]:
    from .sync_lint import STOP
    return {w for w in (_norm(x) for x in re.split(r"[^A-Za-z']+", text)) if len(w) >= 3 and w not in STOP}


def spoken_set(words, a: float, b: float) -> set[str]:
    return {_norm(w) for w, s, e in words if a <= s <= b}


def referenced(text: str, said: set[str], share: float = 0.5) -> bool:
    """The narration says this text: at least `share` of its content words (stemmed) are spoken over the beat. A
    source line that merely contains the company's name is furniture, not a label the voice points at."""
    c = _content(text)
    if not c:
        return False
    stem = {w[:5] for w in said}
    return sum(w[:5] in stem for w in c) >= max(1.0, share * len(c))


def _overlap(a: dict, b: tuple[float, float, float, float]) -> bool:
    return a["x"] < b[2] and a["x"] + a["w"] > b[0] and a["y"] < b[3] and a["y"] + a["h"] > b[1]


def _vgap(a: dict, b: tuple[float, float, float, float]) -> float:
    if a["x"] >= b[2] or a["x"] + a["w"] <= b[0]:
        return 1e9  # no horizontal overlap: not stacked over the caption
    return max(b[1] - (a["y"] + a["h"]), a["y"] - b[3])


def beat_findings(beat: dict, texts: list[dict], frame: int, *, fps: int, height: int, words=None,
                  tokens: dict | None = None) -> list[Finding]:
    T = (tokens or load_tokens())["type_scale"]
    k = 1080 / float(height or 1080)
    t = round(frame / fps, 2)
    bid = beat["id"]
    comp = (beat.get("graphic") or {}).get("component", beat.get("kind"))
    graphic = [x for x in texts if x["role"] == "graphic"]
    caps = [x for x in texts if x["role"] == "caption"]
    start, end = beat["start_frame"] / fps, (beat["start_frame"] + beat["duration_frames"]) / fps
    said = spoken_set(words or [], start - 1.0, end + 1.0) if words else None
    out = []
    # T1: the type floor
    major, minor = [], []
    for x in graphic:
        px = x["px"] * k
        if is_figure(x["text"]):
            if px < T["min_figure_px"]:
                (major if said is None or KEYISH.search(x["text"]) or referenced(x["text"], said or set()) else minor
                 ).append((px, x["text"], "figure"))
            continue
        ref = said is None or referenced(x["text"], said)
        if px < T["min_word_px"] and ref and said is not None:
            major.append((px, x["text"], "word"))
        elif px < (T["min_word_px"] if said is None else FURNITURE_PX):
            minor.append((px, x["text"], "word"))
    for sev, rows in (("major", major), ("minor", minor)):
        if not rows:
            continue
        rows.sort()
        eg = ", ".join(f'"{r[1][:28]}" {r[0]:.0f}px' for r in rows[:4])
        what = ("text the narration refers to, or a figure," if sev == "major" else "furniture text (not spoken)")
        out.append(Finding("type_floor", t, f"{bid} ({comp}): {len(rows)} {what} under the floor: {eg}",
                           f"words >= {T['min_word_px']}px and figures >= {T['min_figure_px']}px at 1080p after "
                           "any zoom: punch in, enlarge, or drop the label", sev, bid,
                           {"smallest_px": round(rows[0][0], 1), "count": len(rows)}))
    if not caps:
        return out
    # T2: caption collision
    box = (min(c["x"] for c in caps) - 12, min(c["y"] for c in caps) - 8,
           max(c["x"] + c["w"] for c in caps) + 12, max(c["y"] + c["h"] for c in caps) + 8)
    hits = [x for x in graphic if _overlap(x, box)]
    near = [x for x in graphic if x not in hits and 0 <= _vgap(x, box) < T["caption_gap_px"] / k]
    if hits:
        out.append(Finding("caption_collision", t, f"{bid} ({comp}): the caption covers "
                           + ", ".join(f'"{x["text"][:24]}"' for x in hits[:4]), "keep graphics above the caption band "
                           "(fit to the safe area above it) or move the caption to the top band for this beat", "major",
                           bid, {"texts": [x["text"] for x in hits[:8]]}))
    elif near:
        out.append(Finding("caption_collision", t, f"{bid} ({comp}): " + ", ".join(f'"{x["text"][:24]}"' for x in near[:3])
                           + f" sits within {T['caption_gap_px']}px of the caption", "leave a clear gap above the caption",
                           "minor", bid))
    # T3: hierarchy
    worded = [x for x in graphic if len(re.findall(r"[A-Za-z0-9]", x["text"])) >= 2]  # not a decorative quote mark
    if worded:
        cap_px = float(sorted(c["px"] for c in caps)[len(caps) // 2])  # median: the spoken word pops ~7% larger
        top = max(worded, key=lambda x: x["px"])
        if top["px"] < T["hierarchy_ratio"] * cap_px:
            out.append(Finding("type_hierarchy", t, f"{bid} ({comp}): the caption ({cap_px * k:.0f}px) outranks the "
                               f"graphic's biggest text (\"{top['text'][:30]}\" {top['px'] * k:.0f}px; needs >= "
                               f"{T['hierarchy_ratio']}x the caption)", "set the graphic's key text larger, or suppress "
                               "captions while the screen text is the line (a verbatim quote)", "major", bid,
                               {"caption_px": round(cap_px * k, 1), "graphic_px": round(top["px"] * k, 1)}))
    return out


def layout_findings(plan: dict, sidecar: dict, words=None, tokens: dict | None = None) -> list[Finding]:
    """Findings from a probe sidecar ({"height", "frames": {frame: [texts]}}) against the plan's beats."""
    fps = plan["fps"]
    frames = {int(f): v for f, v in (sidecar.get("frames") or {}).items()}
    out = []
    for b in plan["beats"]:
        s, e = b["start_frame"], b["start_frame"] + b["duration_frames"]
        mine = sorted(f for f in frames if s <= f < e)
        if not mine:
            continue
        f = mine[-1]
        out += beat_findings(b, frames[f], f, fps=fps, height=sidecar.get("height") or plan.get("height", 1080),
                             words=words, tokens=tokens)
    if sidecar.get("errors"):
        bad = sorted(int(f) for f in sidecar["errors"])
        out.append(Finding("layout_probe", round(bad[0] / fps, 2), f"the layout probe failed on {len(bad)} frame(s) "
                           f"(first at {mmss(bad[0] / fps)})", "check renderer/layout.mjs on those frames", "minor",
                           data={"frames": bad[:20]}))
    return sorted(out, key=lambda x: x.at)


# ------------------------------------------------------------------------- the caption painted over graphic glyphs

COVER_BIG_PX = 60     # geometry_qc.CAPTION_BIG_PX: text this large is geometry_qc's text_caption, not judged here
COVER_MAJOR_GLYPHS = 4


def caption_cover_findings(plan: dict, geo: dict) -> list[Finding]:
    """`caption_covers`: the burned-in caption's pill painted over graphic glyphs, read from the geometry sidecar's
    per-glyph hits (renderer/layout.mjs --geometry), for the text geometry_qc's text_caption leaves out (under 60px:
    a quote's last line, a citation slip, a hero figure's sub, a diagram label). caption_collision above judges text
    BOXES, so a quote block whose box meets the pill reads as covered though the caption sits beside its short last
    line; this counts glyphs. On the current-code replan of salad_back it finds the caption on the quote's last line
    (u006 'Nov. 20', u019), on a certificate's sub or source (u024, u145) and on a diagram label (u137 CUSTOMERS).
    Major when a content-size text (>= 24px) or 4+ glyphs are under it; a few glyphs of a small source line is minor.
    One finding per beat, its worst frame."""
    fps = plan["fps"]
    k = 1080 / float(geo.get("height") or plan.get("height") or 1080)
    frames = {int(f): v for f, v in (geo.get("frames") or {}).items()}
    out = []
    for b in plan["beats"]:
        s, e = b["start_frame"], b["start_frame"] + b["duration_frames"]
        worst = None
        for f in sorted(x for x in frames if s <= x < e):
            g = frames[f]
            texts, occ = g.get("texts") or [], g.get("occluders") or []
            under: dict[int, str] = {}
            for h in g.get("hits") or []:
                if h["by"] < len(occ) and occ[h["by"]].get("role") == "caption":
                    under[h["text"]] = under.get(h["text"], "") + (h.get("chars") or "")
            rows = []
            for i, chars in under.items():
                x = texts[i] if i < len(texts) else None
                if (x is None or x["role"] in ("caption", "chrome", "dressing") or x.get("opacity", 1) < 0.3
                        or x.get("px", 0) * k >= COVER_BIG_PX):
                    continue
                n = len(set(h for h in chars if not h.isspace()))
                rows.append((x.get("px", 0) * k, n, x["text"], chars))
            if not rows:
                continue
            major = any(px >= FURNITURE_PX or n >= COVER_MAJOR_GLYPHS for px, n, _, _ in rows)
            score = (major, sum(n for _, n, _, _ in rows))
            if worst is None or score > worst[0]:
                worst = (score, f, rows)
        if worst is None:
            continue
        (major, _), f, rows = worst
        comp = (b.get("graphic") or {}).get("component", b.get("kind"))
        eg = ", ".join(f'"{t[:28]}" {px:.0f}px under "{c[:10]}"' for px, _, t, c in rows[:3])
        out.append(Finding("caption_covers", round(f / fps, 2), f"{b['id']} ({comp}): the caption pill is painted over "
                           f"{eg} (frame +{f - s})", "keep the card's text clear of the caption band (lift the block, "
                           "shorten the quote) or move the caption to the top band for this beat",
                           "major" if major else "minor", b["id"],
                           {"frame": f, "texts": [t[:80] for _, _, t, _ in rows]}))
    return out


def regrade_caption_collision(found: list[Finding], covers: list[Finding]) -> list[Finding]:
    """With the geometry sidecar in hand, a box-level caption_collision major on a beat where no glyph is under the
    caption is crowding, not covering: minor (salad_back current code: 'BAYONNE' and 'CAPITAL' diagram labels whose
    line boxes meet the pill, quote blocks whose box meets it beside the last line)."""
    covered = {f.beat for f in covers}
    out = []
    for f in found:
        if f.check == "caption_collision" and f.severity == "major" and f.beat not in covered:
            f = Finding(f.check, f.at, f.detail + " (box only: no glyph under the caption)", f.fix, "minor", f.beat,
                        f.data)
        out.append(f)
    return out
