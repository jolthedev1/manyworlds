"""Render each thumbnail concept by its own asset route, so a slate is several pictures, not one
stock image with several captions.

    typographic         the words (or the number) ARE the image: set large in the property font
    chart               one verified series (studio.verified_data), one break, drawn bold; citation in metadata
    isolated_composite  subject cut from a ledgered photo (alpha, or MiDaS depth matte) on a designed ground
    generated/illustration  image provider, no words in the image, calm side left for the text
    authentic_photo/document/map/frame_from_cut  a ledgered asset, text placed where the picture is calm

Rules kept: every input asset must already have a ledger entry (RenderBlocked otherwise); the finished
thumbnail is ledgered as our own render that names its sources; images never contain generated text.
critique_renders() then checks the slate at phone size: QC per thumbnail, and that no two concepts are
the same picture.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import verified_data as vd
from .ledger import RenderBlocked, RightsLedger, new_id
from .packaging import H, PREVIEW_W, W, ThumbMeta, _rgb, font_file, qc_thumbnail, render_thumbnail
from .schemas.ledger import LedgerEntry, LicenseType
from .schemas.packaging import ThumbConcept
from .schemas.property import ThumbnailGrammar
from .schemas.qc import Issue, Severity, Stage

LEDGERED_ROUTES = {"authentic_photo", "document", "map", "frame_from_cut", "isolated_composite"}
SAME_PICTURE = 0.92  # similarity at phone size above which two concepts read as the same image


@dataclass
class RenderedThumb:
    concept_id: str
    route: str
    path: str
    meta: ThumbMeta | None
    sources: list[str] = field(default_factory=list)  # ledger ids of the inputs
    citation: str = ""
    cost_usd: float = 0.0
    issues: list[Issue] = field(default_factory=list)


# ---------------------------------------------------------------- helpers

def _ledger_entry(ledger: RightsLedger | None, video_id: str, path: Path) -> LedgerEntry:
    if ledger is None:
        raise RenderBlocked([f"{path.name}: no rights ledger available; every asset needs an entry before render"])
    for e in ledger.for_video(video_id):
        if e.asset_uri == str(path) or Path(e.asset_uri).name == path.name:
            if e.license_status == "lead":
                raise RenderBlocked([f"{path.name}: licence is only a lead; confirm it before use"])
            return e
    raise RenderBlocked([f"{path.name}: no ledger entry for video {video_id}"])


def _ground(grammar: ThumbnailGrammar, light_from: str = "right") -> Image.Image:
    """The property ground with a soft pool of light, so a plain field still has depth."""
    g = np.array(_rgb(grammar.ground), np.float32)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    cx = W * (0.68 if light_from == "right" else 0.32)
    r = np.sqrt(((xx - cx) / W) ** 2 + ((yy - H * 0.45) / H) ** 2)
    lift = np.clip(1 - r * 1.6, 0, 1)[..., None] * 38
    return Image.fromarray(np.clip(g + lift, 0, 255).astype(np.uint8))


def _fit_font(draw, words: str, path: str | None, max_w: int, max_h: int, start: int = 520):
    size = start
    while size > 20:
        f = ImageFont.truetype(path, size) if path else ImageFont.load_default()
        if draw.textlength(words, font=f) <= max_w and size <= max_h:
            return f, size
        size -= 8
    return f, size


def _text(base: Path, c: ThumbConcept, grammar: ThumbnailGrammar, out: Path, side: str | None) -> ThumbMeta | None:
    if not c.thumbnail_text.strip():
        Image.open(base).convert("RGB").save(out, quality=92)
        return None
    words = c.thumbnail_text.split()
    hl = next((w for w in words if vd.parse_number(w) is not None), max(words, key=len))
    if grammar.treatment == "ledger_plate":  # v2.1 brand
        from .brand import ledger_plate
        return ledger_plate(base, c.thumbnail_text, grammar, out, highlight=hl, side=side)
    if grammar.treatment == "paper_strip":  # v1.9 brand
        from .brand import paper_strip
        return paper_strip(base, c.thumbnail_text, grammar, out, highlight=hl, side=side)
    return render_thumbnail(base, c.thumbnail_text, grammar, out, highlight=hl, side=side)


# ---------------------------------------------------------------- routes

def typographic(c: ThumbConcept, grammar: ThumbnailGrammar, out: Path) -> Path:
    """Type as the picture. A figure in the text becomes the hero; the rest is a quiet label under it."""
    img = _ground(grammar, "left")
    d = ImageDraw.Draw(img)
    words = (c.thumbnail_text or c.title).split()
    num_i = next((i for i, w in enumerate(words) if vd.parse_number(w) is not None), None)
    bold, _ = font_file(grammar.font, 800)
    if num_i is not None:
        hero, rest = words[num_i], " ".join(words[:num_i] + words[num_i + 1:])
        f, size = _fit_font(d, hero, bold, int(W * 0.86), int(H * 0.62))
        y = int(H * 0.12)
        d.text((int(W * 0.07), y), hero, font=f, fill=_rgb(grammar.highlight_colour))
        if rest:
            f2, _ = _fit_font(d, rest.upper(), bold, int(W * 0.86), int(H * 0.16), start=140)
            below = d.textbbox((int(W * 0.07), y), hero, font=f)[3]  # glyph bottom, incl. the $ descender
            d.text((int(W * 0.075), below + int(H * 0.03)), rest.upper(), font=f2, fill=_rgb(grammar.text_colour))
    else:
        lines = [" ".join(words[i:i + 2]) for i in range(0, len(words), 2)][:3]
        y = int(H * 0.14)
        for k, ln in enumerate(lines):
            f, size = _fit_font(d, ln.upper(), bold, int(W * 0.86), int(H * 0.72 / len(lines)))
            colour = grammar.highlight_colour if k == len(lines) - 1 else grammar.text_colour
            d.text((int(W * 0.07), y), ln.upper(), font=f, fill=_rgb(colour))
            y += int(size * 1.02)
    # a single rule in the highlight colour anchors the block (the property's one graphic device)
    d.rectangle([int(W * 0.075), int(H * 0.90), int(W * 0.075) + 140, int(H * 0.90) + 12], fill=_rgb(grammar.highlight_colour))
    if grammar.mark:  # v1.9 brand: the channel mark on every thumbnail
        from .brand import mark
        rgba = img.convert("RGBA")
        mark(rgba, grammar.mark, _rgb(grammar.ink or grammar.text_colour), _rgb(grammar.pen or grammar.highlight_colour),
             paper=_rgb(grammar.paper or grammar.ground))
        img = rgba.convert("RGB")
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, quality=92)
    return out


def chart(points: list[vd.DataPoint], grammar: ThumbnailGrammar, out: Path, *, text_side: str = "left") -> tuple[Path, str]:
    """One bold line, no axes. The largest single move is the 'break'; the last value is labelled."""
    if len(points) < 2:
        raise ValueError("a chart thumbnail needs at least two verified points")
    img = _ground(grammar, "right" if text_side == "left" else "left")
    d = ImageDraw.Draw(img)
    vals = np.array([p.value for p in points], np.float64)
    lo, hi = vals.min(), vals.max()
    x0, x1 = (W * 0.50, W * 0.93) if text_side == "left" else (W * 0.07, W * 0.50)
    y0, y1 = H * 0.86, H * 0.34
    xs = np.linspace(x0, x1, len(vals))
    ys = y0 + (vals - lo) / max(hi - lo, 1e-9) * (y1 - y0)
    pts = list(zip(xs.tolist(), ys.tolist(), strict=True))
    brk = int(np.argmax(np.abs(np.diff(vals)))) + 1
    d.line(pts[:brk], fill=_rgb(grammar.text_colour), width=16, joint="curve")
    d.line(pts[brk - 1:], fill=_rgb(grammar.highlight_colour), width=22, joint="curve")
    ex, ey = pts[-1]
    d.ellipse([ex - 22, ey - 22, ex + 22, ey + 22], fill=_rgb(grammar.highlight_colour))
    bold, _ = font_file(grammar.font, 800)
    label = vd.human(points[-1].value, points[-1].unit)
    f, _ = _fit_font(d, label, bold, int(W * 0.30), int(H * 0.14), start=110)
    lw = d.textlength(label, font=f)
    # the value sits clear of the line: above the end point when the series rises into it, below when it falls
    rising = points[-1].value >= points[-2].value
    lx = min(max(ex - lw + 22, W * 0.05), W * 0.95 - lw)
    ly = ey - 40 - f.size if rising else ey + 40
    d.text((lx, ly), label, font=f, fill=_rgb(grammar.highlight_colour))
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, quality=92)
    return out, points[-1].citation()


class MatteRejected(ValueError):
    """The local matte isn't good enough; the compositor stage must supply an RGBA cut-out."""


def matte_problems(alpha: np.ndarray) -> list[str]:
    """A usable subject matte is one object: 4-65% of the frame, clear of the frame edges
    (a matte that runs off the bottom and a side is ground or sky, not a subject)."""
    m = alpha > 0.5
    share = float(m.mean())
    out = []
    if not 0.04 <= share <= 0.65:
        out.append(f"matte covers {share:.0%} of the frame")
    edges = {"top": m[0].mean(), "bottom": m[-1].mean(), "left": m[:, 0].mean(), "right": m[:, -1].mean()}
    touching = [k for k, v in edges.items() if v > 0.15]
    if len(touching) >= 2:
        out.append(f"matte runs off the {' and '.join(touching)} edges")
    return out


def subject_matte(img: Image.Image) -> np.ndarray:
    """Alpha if the asset has one. Otherwise a local fallback: GrabCut seeded by MiDaS depth (far = sure
    background, near and above the foreground band = probable subject), accepted only if it passes
    matte_problems. Photos where subject and ground share tone (dusk, silhouettes on tarmac) fail
    honestly; those need the compositor's segmentation model (BiRefNet workflow on the GPU)."""
    if img.mode == "RGBA" and np.asarray(img)[..., 3].min() < 250:
        return np.asarray(img)[..., 3].astype(np.float32) / 255
    from .parallax import estimate_depth
    bgr = cv2.cvtColor(np.asarray(img.convert("RGB")), cv2.COLOR_RGB2BGR)
    h, w = bgr.shape[:2]
    depth = cv2.resize(estimate_depth(bgr).astype(np.float32), (w, h))
    depth = (depth - depth.min()) / max(float(np.ptp(depth)), 1e-6)
    mask = np.full((h, w), cv2.GC_PR_BGD, np.uint8)
    mask[depth < np.quantile(depth, 0.25)] = cv2.GC_BGD
    mask[int(h * 0.92):] = cv2.GC_BGD
    mask[(depth > np.quantile(depth, 0.45)) & (np.arange(h)[:, None] < h * 0.85)] = cv2.GC_PR_FGD
    cv2.grabCut(bgr, mask, None, np.zeros((1, 65)), np.zeros((1, 65)), 5, cv2.GC_INIT_WITH_MASK)
    m = ((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD)).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m)
    if n > 1:
        m = (lab == 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))).astype(np.uint8)
    alpha = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 1.5)
    problems = matte_problems(alpha)
    if problems:
        raise MatteRejected("; ".join(problems))
    return alpha


def isolated_composite(subject: Path, grammar: ThumbnailGrammar, out: Path, *, text_side: str = "left") -> Path:
    """The subject, isolated, at 40-60% of the frame on the property ground with a contact shadow."""
    src = Image.open(subject)
    alpha = subject_matte(src)
    rgb = np.asarray(src.convert("RGB")).astype(np.float32)
    ys, xs = np.where(alpha > 0.5)
    if len(xs) == 0:
        raise ValueError(f"{subject.name}: no subject found to isolate")
    crop = (slice(ys.min(), ys.max() + 1), slice(xs.min(), xs.max() + 1))
    rgb, alpha = rgb[crop], alpha[crop]
    scale = (H * 0.78) / rgb.shape[0]
    if rgb.shape[1] * scale > W * 0.52:
        scale = (W * 0.52) / rgb.shape[1]
    size = (max(1, int(rgb.shape[1] * scale)), max(1, int(rgb.shape[0] * scale)))
    rgb, alpha = cv2.resize(rgb, size, interpolation=cv2.INTER_AREA), cv2.resize(alpha, size, interpolation=cv2.INTER_AREA)
    ground = np.asarray(_ground(grammar, "right" if text_side == "left" else "left")).astype(np.float32)
    sw, sh = size
    x = int(W * 0.93) - sw if text_side == "left" else int(W * 0.07)
    y = H - sh - int(H * 0.08)
    shadow = np.zeros((H, W), np.float32)
    shadow[y:y + sh, x:x + sw] = alpha
    shadow = cv2.GaussianBlur(np.roll(shadow, (14, 18), (0, 1)), (0, 0), 18) * 0.55
    ground *= 1 - shadow[..., None]
    region = ground[y:y + sh, x:x + sw]
    region[:] = region * (1 - alpha[..., None]) + rgb * alpha[..., None]
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(ground.clip(0, 255).astype(np.uint8)).save(out, quality=92)
    return out


def generated_prompt(c: ThumbConcept, grammar: ThumbnailGrammar) -> str:
    calm = grammar.text_side
    if c.move:  # v1.7: an art-directed concept carries its own idea, register and light
        from .thumbnail_art import vocabulary
        v = vocabulary()
        reg = v["registers"].get(c.art_register, {}).get("say", "")
        key = v["keys"].get(c.key, v["keys"]["mid"])
        return (f"{c.visual}. The {c.familiar_object or 'subject'} is unmistakable and {c.violation or 'striking'}; one "
                f"idea, readable as a silhouette at very small size. The {calm} third is calm negative space. "
                f"{reg}. {key}. {c.lighting_meaning}. No text, letters, logos, signage or real people.")
    return (f"{c.visual}. One focal subject filling {grammar.subject_scale.split(',')[0].replace('one subject', 'about half the frame')}, "
            f"placed away from the {calm}; the {calm} third is calm, uncluttered negative space. Strong single light "
            "source, clear silhouette readable at small size. No text, no letters, no logos, no signage, no real people.")


# ---------------------------------------------------------------- slate

def render_concept(c: ThumbConcept, grammar: ThumbnailGrammar, outdir: Path, *, video_id: str,
                   ledger: RightsLedger | None, asset: Path | None = None,
                   series: list[vd.DataPoint] | None = None, images=None, seed: int = 7) -> RenderedThumb:
    if c.real_person_likeness or c.generated_text_in_image:
        raise RenderBlocked([f"{c.id}: likeness or generated text in the image is not rendered"])
    out = outdir / f"{c.id}.jpg"
    base = outdir / f"{c.id}_base.png"
    route, sources, citation, cost = c.asset_route, [], "", 0.0
    side = grammar.text_side
    if route == "typographic":
        typographic(c, grammar, out)
        return RenderedThumb(c.id, route, str(out), None)
    if route == "chart":
        if not series:
            raise RenderBlocked([f"{c.id}: chart route needs a verified series (data_grounding.fetch_series)"])
        _, citation = chart(series, grammar, base, text_side=side)
    elif route in ("generated", "illustration"):
        if images is None:
            raise RenderBlocked([f"{c.id}: no image provider configured (STUDIO_IMAGE)"])
        gm = images.generate(generated_prompt(c, grammar), base, width=W, height=H, seed=seed)
        base, cost = Path(gm.path), gm.cost_usd
        if ledger is not None:
            e = ledger.add(LedgerEntry(id=new_id(), video_id=video_id, asset_uri=str(base),
                                       source_name=gm.generation.provider, license_type=LicenseType.generated,
                                       license_detail=f"{gm.generation.provider}/{gm.generation.model} output",
                                       notes=f"thumbnail concept {c.id}"))
            sources.append(e.id)
    elif route in LEDGERED_ROUTES:
        if asset is None:
            raise RenderBlocked([f"{c.id}: {route} needs a ledgered asset"])
        e = _ledger_entry(ledger, video_id, asset)
        sources.append(e.id)
        if route == "isolated_composite":
            try:
                isolated_composite(asset, grammar, base, text_side=side)
            except MatteRejected as e:
                raise MatteRejected(f"{c.id}: automatic cut-out rejected ({e}); the compositor must supply an "
                                    f"RGBA cut-out of {asset.name}") from e
        else:
            base = asset
    else:
        raise ValueError(f"unknown asset route {route}")
    meta = _text(base, c, grammar, out, side if route in ("chart", "isolated_composite") else None)
    if ledger is not None:
        ledger.add(LedgerEntry(id=new_id(), video_id=video_id, asset_uri=str(out), source_name="studio",
                               license_type=LicenseType.owned, license_detail="thumbnail render",
                               notes=f"concept {c.id}; inputs {', '.join(sources) or 'none'}"
                                     + (f"; data {citation}" if citation else "")))
    return RenderedThumb(c.id, route, str(out), meta, sources, citation, cost)


def _signature(path: str) -> np.ndarray:
    small = Image.open(path).convert("RGB").resize((PREVIEW_W, PREVIEW_W * 9 // 16), Image.BILINEAR)
    lab = cv2.cvtColor(np.asarray(small), cv2.COLOR_RGB2LAB).astype(np.float32)
    layout = cv2.resize(lab[..., 0], (16, 9), interpolation=cv2.INTER_AREA).ravel()
    layout = (layout - layout.mean()) / (layout.std() + 1e-6)
    hist = cv2.calcHist([lab.astype(np.uint8)], [1, 2], None, [8, 8], [0, 256, 0, 256]).ravel()
    return np.concatenate([layout / np.sqrt(len(layout)), hist / (np.linalg.norm(hist) + 1e-9)])


def similarity(a: str, b: str) -> float:
    sa, sb = _signature(a), _signature(b)
    return float(sa @ sb / (np.linalg.norm(sa) * np.linalg.norm(sb) + 1e-9))


def critique_renders(rendered: list[RenderedThumb], grammar: ThumbnailGrammar) -> list[RenderedThumb]:
    """Phone-size QC for each thumbnail, then flag pairs that are the same picture in a different caption."""
    for r in rendered:
        if r.meta is not None:
            r.issues += qc_thumbnail(r.meta, grammar)
    for i, a in enumerate(rendered):
        for b in rendered[i + 1:]:
            shared = set(a.sources) & set(b.sources)
            s = similarity(a.path, b.path)
            if shared or s >= SAME_PICTURE:
                why = "share the same source asset" if shared else f"look the same at phone size ({s:.2f})"
                b.issues.append(Issue(check="thumb.distinct", severity=Severity.major, send_back_to=Stage.packaging,
                                      message=f"{b.concept_id} and {a.concept_id} {why}",
                                      repair=f"give {b.concept_id} its own picture: a different route, subject or crop"))
    return rendered


def render_slate(slate, grammar: ThumbnailGrammar, outdir: Path, *, ledger: RightsLedger | None,
                 assets: dict[str, Path] | None = None, series: dict[str, list[vd.DataPoint]] | None = None,
                 images=None) -> tuple[list[RenderedThumb], list[str]]:
    """Render the slate's shortlist, each by its own route, then critique the set.
    Returns (rendered, blocked): a concept that can't be rendered honestly is reported, not faked."""
    by_id = {c.id: c for c in slate.concepts}
    done, blocked = [], []
    for cid in slate.shortlist:
        c = by_id[cid]
        try:
            done.append(render_concept(c, grammar, outdir, video_id=slate.video_id, ledger=ledger,
                                       asset=(assets or {}).get(cid), series=(series or {}).get(cid), images=images))
        except (RenderBlocked, MatteRejected, ValueError) as e:
            blocked.append(f"{cid}: {e}")
    return critique_renders(done, grammar), blocked
