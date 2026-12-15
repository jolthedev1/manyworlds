"""v1.9 brand board: one render plan holding every kind of on-screen element in the channel's identity
(chapter card, charts, numbers, quote, footage with lower third and captions), rendered to stills and
tiled into a single sheet. It is how a brand is judged before a video is made, and a regression check
for the renderer (the same board, every time).

    python -m studio.brand_board fixtures/channel_business.json --out out/brand
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path

from .schemas.channel import ChannelBible
from .schemas.graphics import validate_props
from .schemas.render_plan import RenderBeat, RenderCaption, RenderOverlay, RenderPlan, RenderTexture

RENDERER = Path(__file__).resolve().parent.parent / "renderer"
FPS = 30

# Neutral sample content (the board shows the look, not a story). Figures are illustrative.
SAMPLE: list[tuple[str, int, dict]] = [
    ("chapter", 90, {"component": "title_card", "props": {
        "kicker": "{chapter} 02", "title": "The collateral nobody expected",
        "subtitle": "What the lenders actually wanted", "align": "left"}}),
    ("decline", 150, {"component": "line_chart", "props": {
        "kicker": "Passengers screened per day", "title": "The week the sky emptied",
        "subtitle": "US airport checkpoints, millions (illustrative)",
        "x_labels": ["Mar 1", "Mar 8", "Mar 15", "Mar 22", "Mar 29", "Apr 5", "Apr 14"],
        "series": [{"name": "2020", "points": [2.28, 2.19, 1.52, 0.45, 0.18, 0.12, 0.09]},
                   {"name": "2019", "points": [2.2, 2.25, 2.3, 2.27, 2.31, 2.24, 2.21]}],
        "decimals": 2, "y_suffix": "M", "source": "Source: TSA checkpoint numbers (illustrative)",
        "pen_note": "down 96%"}}),
    ("bars", 120, {"component": "bar_chart", "props": {
        "kicker": "What was it worth?", "title": "The miles outweighed the airline",
        "subtitle": "US$ billions, mid-2020 (illustrative)",
        "bars": [{"label": "Loyalty program (appraised)", "value": 21.9, "highlight": True},
                 {"label": "Whole company (stock market)", "value": 10.0},
                 {"label": "Rescue loan", "value": 6.8}],
        "decimals": 1, "value_prefix": "$", "value_suffix": "B",
        "source": "Source: company filings (illustrative)", "pen_note": "the real asset"}}),
    ("number", 105, {"component": "big_number", "props": {
        "kicker": "Cash burned", "value": 40, "prefix": "$", "suffix": "M", "label": "every single day",
        "context": "Second quarter, with most of the fleet parked.", "pen_note": "per DAY"}}),
    ("compare", 105, {"component": "comparison", "props": {
        "kicker": "Collateral offered", "left": {"label": "Planes", "value": 0, "prefix": "", "caption": "Parked in the desert"},
        "right": {"label": "Miles", "value": 21.9, "prefix": "$", "suffix": "B", "caption": "Appraised value"},
        "verdict": "Lenders took the miles."}}),
    ("mechanism", 180, {"component": "mechanism", "props": {
        "kicker": "Follow the money", "title": "Where a $100 fare goes", "template": "flow",
        "source": "Illustrative split", "nodes": [
            {"id": "p", "label": "Passenger", "value": "$100"}, {"id": "a", "label": "Airline"},
            {"id": "f", "label": "Fuel supplier", "value": "$25"}, {"id": "g", "label": "Airports & taxes", "value": "$18"}],
        "edges": [{"from": "p", "to": "a", "label": "fare", "weight": 3},
                  {"from": "a", "to": "f", "label": "jet fuel", "weight": 1.5},
                  {"from": "a", "to": "g", "label": "fees", "weight": 1}]}}),
    ("quote", 105, {"component": "quote", "props": {
        "text": "An airline is a bank that happens to fly.",
        "author": "Line Item", "role": "a working summary"}}),
]


def board_plan(bible: ChannelBible, public_dir: Path, *, footage: Path | None = None,
               plate: Path | None = None) -> RenderPlan:
    """The board as a render plan; `footage` (an image) shows the over-footage look and `plate` (a
    finished archival still) the chapter card with a printed picture."""
    chapter = (bible.brand.chapter_label if bible.brand and bible.brand.chapter_label else "Part")
    beats: list[RenderBeat] = []
    captions: list[RenderCaption] = []
    t = 0
    for bid, frames, graphic in SAMPLE:
        g = json.loads(json.dumps(graphic).replace("{chapter}", chapter))
        if plate is not None and g["component"] in ("title_card", "quote"):
            rel = Path("brand-board") / f"plate{plate.suffix}"
            (public_dir / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(plate, public_dir / rel)
            g["props"]["background_src"] = rel.as_posix()
        validate_props(g["component"], g["props"])
        if g["component"] == "mechanism":  # v2.0: the Manim clip under the shared header
            from .mechanism.render import render_mechanism, theme_from
            clip = render_mechanism(validate_props("mechanism", g["props"]), theme_from(bible), frames / FPS,
                                    public_dir / "brand-board")
            g["props"]["clip"] = clip.relative_to(public_dir).as_posix()
        beats.append(RenderBeat(id=bid, start_frame=t, duration_frames=frames, kind="graphic", graphic=g))
        t += frames
    if footage is not None:
        rel = Path("brand-board") / f"footage{footage.suffix}"
        (public_dir / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(footage, public_dir / rel)
        beats.append(RenderBeat(id="footage", start_frame=t, duration_frames=120, kind="image", src=rel.as_posix(),
                                overlay=RenderOverlay(kind="lower_third", text="Victorville, California",
                                                      subtext="Where parked airliners wait out a crisis")))
        captions.append(RenderCaption(start_frame=t + 20, end_frame=t + 120,
                                      text="Lenders didn't want the planes. They wanted the miles."))
        t += 120
    return RenderPlan(video_id="brand-board", fps=FPS, duration_frames=t, palette=bible.palette,
                      typography=bible.typography, beats=beats, captions=captions, burn_in_captions=bool(captions),
                      texture=RenderTexture(**bible.texture.model_dump()), brand=bible.brand)


def tile(stills: list[Path], out: Path, *, cols: int = 3, width: int = 640) -> Path:
    from PIL import Image

    ims = [Image.open(p).convert("RGB") for p in stills]
    h = round(width * 9 / 16)
    rows = (len(ims) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * width + (cols + 1) * 8, rows * h + (rows + 1) * 8), (30, 30, 30))
    for i, im in enumerate(ims):
        r, c = divmod(i, cols)
        sheet.paste(im.resize((width, h)), (8 + c * (width + 8), 8 + r * (h + 8)))
    sheet.save(out, quality=90)
    return out


def render_board(bible: ChannelBible, out: Path, *, footage: Path | None = None,
                 plate: Path | None = None) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    public = out / "public"
    if public.exists():
        shutil.rmtree(public)
    shutil.copytree(RENDERER / "public" / "fonts", public / "fonts")
    plan = board_plan(bible, public, footage=footage, plate=plate)
    plan_path = out / "board_plan.json"
    plan_path.write_text(plan.model_dump_json(indent=1, by_alias=True))
    stills = out / "stills"
    subprocess.run(["node", str(RENDERER / "stills.mjs"), str(plan_path), str(stills), "--public", str(public),
                    "--at", "0.97"], check=True, cwd=RENDERER)
    files = [stills / f"{b.id}-{b.graphic['component'] if b.kind == 'graphic' else b.kind}.png" for b in plan.beats]
    return tile([f for f in files if f.exists()], out / "brand_board.jpg")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="render the channel's brand board")
    ap.add_argument("bible")
    ap.add_argument("--out", default="out/brand")
    ap.add_argument("--footage", help="an image to show the over-footage look")
    ap.add_argument("--plate", help="a finished archival still for the chapter and quote cards")
    a = ap.parse_args(argv)
    bible = ChannelBible.model_validate_json(Path(a.bible).read_text())
    print(render_board(bible, Path(a.out), footage=Path(a.footage) if a.footage else None,
                       plate=Path(a.plate) if a.plate else None))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
