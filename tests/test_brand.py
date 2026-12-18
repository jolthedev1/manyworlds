"""v1.9 brand system: one identity across the render plan, the graphics, the board and the thumbnails."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from studio.brand import ledger_plate, mark, paper_strip, thumbnail_grammar
from studio.brand_board import SAMPLE, board_plan
from studio.mechanism.render import available as manim_available
from studio.packaging import H, W, qc_thumbnail
from studio.schemas.channel import Brand, ChannelBible
from studio.schemas.graphics import validate_props
from studio.schemas.packaging import ThumbConcept
from studio.schemas.render_plan import RenderPlan
from studio.thumbnail_render import render_concept, typographic

needs_manim = pytest.mark.skipif(not manim_available(), reason="the board's mechanism sample needs Manim (pip install -e '.[mechanism]')")

ROOT = Path(__file__).resolve().parent.parent
BIBLE = ChannelBible.model_validate_json((ROOT / "fixtures" / "channel_business.json").read_text())


def _red(px) -> bool:
    r, g, b = px[:3]
    return r > 170 and g < 110 and b < 90


def test_business_channel_has_one_identity():
    b = BIBLE.brand
    assert b is not None and b.card == "paper" and b.pen_marks and b.bug
    # the brand's signal colour is the palette accent: captions, kickers and pen marks agree
    assert BIBLE.palette.accent.lower() in {"#e0532f", b.pen.lower()} and b.chapter_label
    assert BIBLE.typography.heading_weight and BIBLE.typography.heading_weight >= 700


def test_a_bible_without_a_brand_keeps_the_neutral_look():
    plain = BIBLE.model_copy(update={"brand": None})
    assert thumbnail_grammar(plain) is None
    dark = BIBLE.model_copy(update={"brand": Brand(name="X", card="dark")})
    assert thumbnail_grammar(dark) is None  # the paper strip belongs to paper brands


def test_render_plan_carries_the_brand_and_old_plans_still_load():
    old = {"schema_version": "1.2", "video_id": "v", "duration_frames": 30, "beats": [],
           "palette": BIBLE.palette.model_dump(), "typography": BIBLE.typography.model_dump()}
    assert RenderPlan.model_validate(old).brand is None
    with_brand = RenderPlan.model_validate({**old, "brand": BIBLE.brand.model_dump()})
    assert with_brand.brand.name == "Line Item" and with_brand.brand.paper.paper == BIBLE.brand.paper.paper


def test_build_plan_puts_the_bible_brand_on_the_plan(conn, tmp_path):
    from studio.agents.assets import AssetContext, produce_assets
    from studio.agents.router import route
    from studio.costlog import CostLog
    from studio.run.jobqueue import JobQueue
    from studio.ledger import RightsLedger
    from studio.providers.local import PlaceholderImageProvider, write_wav
    from studio.render import build_plan

    from .test_captions import _alignment, _shotlist

    al = _alignment()
    sl = _shotlist(al)
    ledger = RightsLedger(conn)
    plan = route(sl, budget_usd=5, still_usd=0.0, i2v_usd_per_s=0, i2v_available=False)
    ctx = AssetContext(video_id="v1", shotlist=sl, bible=BIBLE, workdir=tmp_path / "w", images=PlaceholderImageProvider(),
                       video=None, ledger=ledger, costs=CostLog(conn), libraries=[])
    filled = produce_assets(ctx, plan, JobQueue(conn))
    mixwav = tmp_path / "m.wav"
    write_wav(mixwav, np.zeros(48000, dtype=np.float32))
    rp = build_plan(filled, al, BIBLE, ledger, mixed_audio=mixwav, public_dir=tmp_path / "pub")
    assert rp.brand == BIBLE.brand
    assert json.loads(rp.model_dump_json())["typography"]["heading_weight"] == BIBLE.typography.heading_weight


def test_pen_notes_are_short_and_only_where_a_figure_is():
    validate_props("line_chart", {"series": [{"points": [1, 2]}], "pen_note": "down 96%"})
    validate_props("big_number", {"value": 40, "label": "a day", "pen_note": "per DAY"})
    with pytest.raises(Exception):
        validate_props("bar_chart", {"bars": [{"label": "a", "value": 1}], "pen_note": "x" * 41})
    with pytest.raises(Exception):
        validate_props("quote", {"text": "q", "pen_note": "no figure to mark"})


@needs_manim
def test_brand_board_plan_is_valid_and_uses_the_chapter_label(tmp_path):
    foot = tmp_path / "f.jpg"
    Image.new("RGB", (64, 36), (90, 70, 40)).save(foot)
    plan = board_plan(BIBLE, tmp_path / "pub", footage=foot)
    comps = [b.graphic["component"] for b in plan.beats if b.kind == "graphic"]
    assert comps == [g["component"] for _, _, g in SAMPLE]
    assert plan.beats[0].graphic["props"]["kicker"].startswith(BIBLE.brand.chapter_label)
    assert plan.brand == BIBLE.brand and plan.captions and (tmp_path / "pub" / plan.beats[-1].src).exists()
    assert plan.duration_frames == sum(b.duration_frames for b in plan.beats)


def _photo(path: Path) -> Path:
    yy, xx = np.mgrid[0:H, 0:W]
    img = np.stack([(xx * 255 // W), (yy * 255 // H), np.full_like(xx, 90)], -1).astype(np.uint8)
    Image.fromarray(img).save(path)
    return path


def test_paper_strip_thumbnail_is_on_brand_and_passes_qc(tmp_path):
    g = thumbnail_grammar(BIBLE)
    assert g.treatment == "ledger_plate" and g.mark == "Line Item" and g.max_words == 3
    meta = paper_strip(_photo(tmp_path / "p.jpg"), "$21.9B IN MILES", g, tmp_path / "t.jpg", highlight="$21.9B")
    assert qc_thumbnail(meta, g) == []
    img = Image.open(meta.path).convert("RGB")
    x0, y0, x1, y1 = meta.text_box
    region = np.asarray(img.crop((x0, y0, x1, y1)))
    paper = np.array(Image.new("RGB", (1, 1), g.paper).getpixel((0, 0)))
    assert (np.abs(region.astype(int) - paper).sum(-1) < 40).mean() > 0.4  # mostly paper under the words
    assert sum(_red(p) for p in region.reshape(-1, 3)[::7]) > 30  # the pen circle
    corner = np.asarray(img.crop((20, 18, 300, 70)))
    assert (np.abs(corner.astype(int) - paper).sum(-1) < 40).mean() > 0.3  # the channel mark's paper tab


def test_the_strip_moves_to_the_side_it_is_told(tmp_path):
    g = thumbnail_grammar(BIBLE)
    left = paper_strip(_photo(tmp_path / "p.jpg"), "NOT AN AIRLINE", g, tmp_path / "l.jpg", highlight="NOT", side="left")
    right = paper_strip(_photo(tmp_path / "p.jpg"), "NOT AN AIRLINE", g, tmp_path / "r.jpg", highlight="NOT", side="right")
    assert left.text_box[2] < W * 0.6 and right.text_box[0] > W * 0.4


def test_every_route_gets_the_brand(tmp_path):
    g = thumbnail_grammar(BIBLE)
    c = ThumbConcept(id="ty", archetype="number", proposition="p", title="t", thumbnail_text="$21.9B IN MILES",
                     visual="v", asset_route="typographic", delivers_in_cut="the appraisal")
    out = typographic(c, g, tmp_path / "ty.jpg")
    corner = np.asarray(Image.open(out).convert("RGB").crop((20, 18, 300, 70)))
    ink = np.array([0x17, 0x19, 0x1E])
    assert (np.abs(corner.astype(int) - ink).sum(-1) < 60).mean() > 0.03  # the mark's ink on its tab


def test_render_concept_uses_the_paper_strip_for_photo_routes(tmp_path, conn):
    from studio.ledger import RightsLedger
    from studio.schemas.ledger import LedgerEntry, LicenseType

    ledger = RightsLedger(conn)
    photo = _photo(tmp_path / "asset.jpg")
    ledger.add(LedgerEntry(id="L1", video_id="v", asset_uri=str(photo), source_name="test",
                           source_url="https://example.org/asset", license_type=LicenseType.public_domain,
                           license_detail="test"))
    c = ThumbConcept(id="c1", archetype="object", proposition="p", title="t", thumbnail_text="MILES > PLANES",
                     visual="v", asset_route="authentic_photo", delivers_in_cut="x")
    r = render_concept(c, thumbnail_grammar(BIBLE), tmp_path / "out", video_id="v", ledger=ledger, asset=photo)
    assert r.meta is not None and r.meta.ground_under_text.lower() == BIBLE.brand.paper.paper.lower()
    assert r.meta.highlight in ("MILES", "PLANES")  # no figure: the longest word is circled


def test_mark_draws_on_any_picture():
    for colour in ((0, 0, 0), (255, 255, 255)):
        img = Image.new("RGBA", (W, H), colour + (255,))
        mark(img, "Line Item", (23, 25, 30), (216, 69, 43))
        px = img.convert("RGB").getpixel((26, 24))
        assert px == (238, 232, 220)  # the tab's paper, whatever is under it


def test_generated_stills_get_the_brand_finish_and_a_ledger_note(conn, tmp_path):
    from studio.agents.assets import AssetContext, produce_assets
    from studio.agents.router import route
    from studio.costlog import CostLog
    from studio.run.jobqueue import JobQueue
    from studio.ledger import RightsLedger
    from studio.providers.local import PlaceholderImageProvider

    from .test_captions import _alignment, _shotlist

    sl = _shotlist(_alignment())
    ledger = RightsLedger(conn)
    plan = route(sl, budget_usd=5, still_usd=0.0, i2v_usd_per_s=0, i2v_available=False)
    ctx = AssetContext(video_id="v1", shotlist=sl, bible=BIBLE, workdir=tmp_path / "w", images=PlaceholderImageProvider(),
                       video=None, ledger=ledger, costs=CostLog(conn), libraries=[])
    produce_assets(ctx, plan, JobQueue(conn))
    stills = [e for e in ledger.for_video("v1") if e.license_type.value == "generated"]
    if not stills:
        pytest.skip("the routed plan produced no generated stills")
    assert all("engraving finish" in (e.notes or "") for e in stills)
    assert all("_fin" in Path(e.asset_uri).name or Path(e.asset_uri).suffix == ".mp4" for e in stills)


@needs_manim
def test_brand_board_plate_goes_on_the_title_and_quote_cards(tmp_path):
    plate = tmp_path / "plate.jpg"
    Image.new("RGB", (60, 80), (120, 100, 80)).save(plate)
    plan = board_plan(BIBLE, tmp_path / "pub", plate=plate)
    with_plate = [b.graphic["component"] for b in plan.beats if b.graphic and b.graphic["props"].get("background_src")]
    assert with_plate == ["title_card", "quote"]
    assert (tmp_path / "pub" / plan.beats[0].graphic["props"]["background_src"]).exists()


def test_kit_has_a_paper_plate():
    kit = (ROOT / "renderer" / "src" / "kit")
    assert "export const Plate" in (kit / "common.tsx").read_text()
    for comp in ("TitleCard.tsx", "Quote.tsx"):
        src = (kit / comp).read_text()
        assert "<Plate " in src and "paper && props.background_src" in src


def test_ledger_plate_thumbnail_passes_qc_with_words_on_paper(tmp_path):
    g = thumbnail_grammar(BIBLE)
    meta = ledger_plate(_photo(tmp_path / "p.jpg"), "Sold to zero", g, tmp_path / "t.jpg", highlight="zero")
    assert qc_thumbnail(meta, g) == [] and not meta.stand_in
    img = Image.open(meta.path).convert("RGB")
    region = np.asarray(img.crop(meta.text_box))
    paper = np.array(Image.new("RGB", (1, 1), g.paper).getpixel((0, 0)))
    assert (np.abs(region.astype(int) - paper).sum(-1) < 40).mean() > 0.4
    assert sum(_red(p) for p in region.reshape(-1, 3)[::7]) > 30  # the key word in the pen colour
    assert meta.text_box[2] < W * 0.6  # words left, plate right
    right = ledger_plate(_photo(tmp_path / "p.jpg"), "Sold to zero", g, tmp_path / "r.jpg", highlight="zero", side="right")
    assert right.text_box[0] > W * 0.4


def test_ledger_plate_column_widens_for_long_words(tmp_path):
    g = thumbnail_grammar(BIBLE)
    short = ledger_plate(None, "The run", g, tmp_path / "a.jpg", highlight="run")
    long = ledger_plate(None, "Bankruptcy", g, tmp_path / "b.jpg")
    assert short.stand_in and long.text_box[2] > short.text_box[2]
    assert short.line_px >= 150  # two short words set very large


def test_render_concept_uses_the_brand_thumbnail_layout(tmp_path):
    from studio.thumbnail_render import _text
    g = thumbnail_grammar(BIBLE)
    c = ThumbConcept.model_construct(id="c1", thumbnail_text="Sold to zero", highlight="zero")
    meta = _text(_photo(tmp_path / "p.jpg"), c, g, tmp_path / "o.jpg", None)
    assert meta is not None and meta.ground_under_text.upper() == g.paper.upper()


def test_overlays_over_footage_use_a_light_ink_on_light_palettes():
    src = ROOT / "renderer" / "src"
    theme = (src / "kit" / "theme.tsx").read_text()
    assert "export const overFootage" in theme and "export const luma" in theme
    for f in ("Captions.tsx", "Emphasis.tsx"):
        assert "color: overFootage(palette)" in (src / "beats" / f).read_text()
    for f in ("LowerThird.tsx", "NumberCallout.tsx"):  # name plates and callouts sit on dark scrims too
        assert "color: overFootage(palette)" in (src / "kit" / f).read_text()
    emph = (src / "beats" / "Emphasis.tsx").read_text()
    assert "ev.kind === 'number' ? 2.3" in emph and "radial-gradient" in emph  # big key figure on a scrim
