"""Contact sheet of what sourcing chose for each beat: the picture, or why there is none.

`python -m studio.sourcing.contact <run>/videos/<video_id>/work/assets [--out sheet.jpg]`

One tile per beat, in beat order: the chosen picture with its source, licence and score, or a dark
tile with the reason nothing qualified and the best rejected candidate's preview, so a person sees at
a glance where the real footage is missing and why. Video picks show their preview frame.
"""

from __future__ import annotations

import argparse
import json
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

TILE_W, TILE_H, CAP_H, COLS = 480, 270, 92, 4


def _font(size: int):
    for name in ("DejaVuSans.ttf", "Inter-Regular.ttf", "Arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _fit(path: Path | None) -> Image.Image | None:
    if path is None or not Path(path).is_file():
        return None
    try:
        with Image.open(path) as im:
            im = im.convert("RGB")
            r = max(TILE_W / im.width, TILE_H / im.height)
            im = im.resize((max(1, int(im.width * r)), max(1, int(im.height * r))))
            x, y = (im.width - TILE_W) // 2, (im.height - TILE_H) // 2
            return im.crop((x, y, x + TILE_W, y + TILE_H))
    except Exception:  # noqa: BLE001 - a video file or unreadable image: caller falls back to the preview
        return None


def _preview_for(assets: Path, key: str | None) -> Path | None:
    if not key:
        return None
    from .agent import _safe
    p = assets / "sourcing" / "previews" / f"{_safe(key)}.jpg"
    return p if p.is_file() else None


def _footage_frame(assets: Path, key: str | None, clip: Path | None) -> Path | None:
    """The footage itself, not the provider's poster: the frame the judge saw, or the clip's middle."""
    import subprocess
    from .agent import _safe
    if key:
        judged = assets / "sourcing" / "previews" / f"{_safe(key)}_frame.jpg"
        if judged.is_file():
            return judged
    if clip is None or not clip.is_file():
        return None
    out = assets / "sourcing" / "previews" / f"{clip.stem}_sheet.jpg"
    if not out.is_file():
        out.parent.mkdir(parents=True, exist_ok=True)
        from ..editorial.clips import probe_duration
        t = probe_duration(clip) / 2
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(clip), "-frames:v", "1",
                        "-vf", "scale=640:-2", str(out)], capture_output=True, check=False)  # checked below
    return out if out.is_file() else None


def records(assets: Path) -> list[dict]:
    out = []
    for f in sorted((assets / "sourcing").glob("*.json")):
        try:
            out.append(json.loads(f.read_text()))
        except ValueError:
            continue
    return out


def tile(assets: Path, o: dict) -> Image.Image:
    ok = o.get("status") in ("sourced", "library")
    cand = o.get("candidate") or {}
    pic = _fit(Path(o["path"])) if ok and o.get("path") else None
    if ok and pic is None:  # a video: show the frame we judged from the footage, else one from the clip
        pic = _fit(_footage_frame(assets, cand.get("key"), Path(o["path"]) if o.get("path") else None))
    if ok and pic is None:
        pic = _fit(_preview_for(assets, cand.get("key")))
    best = (o.get("top") or [{}])[0] if not ok else {}
    if not ok:
        pic = _fit(_preview_for(assets, best.get("key")))
        if pic is not None:  # the nearest miss, dimmed: it did not qualify
            pic = Image.blend(pic, Image.new("RGB", pic.size, (0, 0, 0)), 0.65)
    im = Image.new("RGB", (TILE_W, TILE_H + CAP_H), (24, 24, 24) if ok else (52, 18, 18))
    if pic is not None:
        im.paste(pic, (0, 0))
    d = ImageDraw.Draw(im)
    f, fb = _font(14), _font(17)
    unjudged = ok and "vision failed" in (o.get("method") or "")
    head = f"{o.get('beat_id')}  " + (("? UNJUDGED " if unjudged else "✓ ") + str(cand.get("provider", "")) if ok else "✗ no real picture")
    d.text((8, TILE_H + 6), head, font=fb, fill=(255, 200, 80) if unjudged else (240, 240, 240) if ok else (255, 150, 150))
    if ok:
        lines = [f"{(cand.get('title') or '')[:60]}",
                 f"{(cand.get('license_name') or '')[:46]} · score {o.get('score')}"]
    else:
        lines = textwrap.wrap(str(o.get("reason") or ""), 62)[:2]
        if best.get("title"):
            lines = lines[:1] + [f"nearest: {best['title'][:52]}"]
    for i, ln in enumerate(lines):
        d.text((8, TILE_H + 32 + 20 * i), ln, font=f, fill=(200, 200, 200))
    if not ok and pic is None:
        d.text((TILE_W // 2 - 90, TILE_H // 2 - 10), "nothing qualified", font=fb, fill=(255, 150, 150))
    return im


def sheet(assets: Path, out: Path, title: str = "") -> dict:
    recs = records(assets)
    if not recs:
        raise SystemExit(f"no sourcing records under {assets / 'sourcing'}")
    rows = (len(recs) + COLS - 1) // COLS
    top = 56
    canvas = Image.new("RGB", (COLS * TILE_W + (COLS + 1) * 8, top + rows * (TILE_H + CAP_H + 8) + 8), (10, 10, 10))
    found = sum(o.get("status") in ("sourced", "library") for o in recs)
    ImageDraw.Draw(canvas).text((12, 14), f"{title or assets.parent.parent.name}: real pictures for {found} of {len(recs)} "
                                          "beats (red = nothing qualified; the nearest miss is shown dimmed)",
                                font=_font(22), fill=(235, 235, 235))
    for i, o in enumerate(recs):
        r, c = divmod(i, COLS)
        canvas.paste(tile(assets, o), (8 + c * (TILE_W + 8), top + r * (TILE_H + CAP_H + 8)))
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out, quality=90)
    misses: dict[str, int] = {}
    for o in recs:
        if o.get("status") not in ("sourced", "library"):
            for k, n in (o.get("rejections") or {}).items():
                misses[k] = misses.get(k, 0) + n
    unjudged = sum(o.get("status") in ("sourced", "library") and "vision failed" in (o.get("method") or "") for o in recs)
    return {"sheet": str(out), "beats": len(recs), "found": found, "unjudged": unjudged,
            "misses": dict(sorted(misses.items(), key=lambda kv: -kv[1])[:6]),
            "by_source": {p: sum((o.get("candidate") or {}).get("provider") == p for o in recs if o.get("status") in ("sourced", "library"))
                          for p in sorted({(o.get("candidate") or {}).get("provider") for o in recs if o.get("candidate")})}}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("assets", type=Path, help="<run>/videos/<video_id>/work/assets")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    print(json.dumps(sheet(a.assets, a.out or a.assets / "sourcing_contact.jpg"), indent=1))


if __name__ == "__main__":
    main()
