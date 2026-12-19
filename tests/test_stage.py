"""v2.5 Stage: the house scene grammar. Schemas for every Stage component (and their guard rails), the stage
style and render-plan contract (old plans unchanged), the pipeline rules in studio.stage, the treatment
presets, and the renderer source tokens that keep the components wired and to spec."""

from __future__ import annotations

import json
import re
from pathlib import Path

import cv2
import numpy as np
import pytest
from pydantic import ValidationError

from studio.schemas.channel import Brand, ChannelBible
from studio.schemas.graphics import PROPS, STAGE_COMPONENTS, GraphicLayer, layer, validate_props
from studio.schemas.render_plan import RenderPlan
from studio.schemas.shotlist import Graphic, Provenance
from studio.schemas.stage import (STAGE_ACCENT, STAGE_BASE, STAGE_FONTS, STAGE_SECONDARY, RenderStage, StageChapter,
                                  StageStyle, contrast, deep_accent)
from studio.stage import doc_quote_lines, localise_media, placement, render_stage, treatment_for

ROOT = Path(__file__).resolve().parents[1]
STAGE_SRC = ROOT / "renderer" / "src" / "kit" / "stage"
BIBLE = ChannelBible.model_validate_json((ROOT / "fixtures" / "channel_business.json").read_text())

SAMPLES = {
    "hero_number": {"value": 21.9, "prefix": "$", "suffix": "B", "decimals": 1, "pill": "United · June 2020",
                    "sub": "what one part of United was worth", "source": "United Airlines 8-K, June 15 2020"},
    "portrait_frame": {"src": "s/p.jpg", "name": "Scott Kirby", "role": "CEO, United Airlines",
                       "pills": ["CEO since 2020", {"text": "signed the deal", "tone": "accent"}]},
    "portrait_roster": {"title": "Who runs it", "people": [{"src": "a.jpg", "name": "A", "role": "CEO", "highlight": True},
                                                           {"src": "b.jpg", "name": "B"}, {"src": "c.jpg", "name": "C"}]},
    "photo_prop": {"src": "s/dc10.jpg", "title": "United, 1980", "subtitle": "a year before the miles", "caption": "Newark"},
    "doc_quote": {"text": "Multiplying MPH 2019 EBITDA by a factor of 12 equates to a valuation of $21.9 billion.",
                  "highlight": "$21.9 billion", "source": "United Airlines · Form 8-K · June 15, 2020",
                  "thumb_src": "s/page.jpg", "thumb_mark": {"x": 0, "y": 0.4, "w": 1, "h": 0.1}},
    "name_wall": {"names": ["Goldman Sachs", "Morgan Stanley", "Barclays", "Citi", "JPMorgan", "BNP Paribas"],
                  "highlight": "goldman sachs", "label": "Who lent", "portrait": {"src": "s/p.jpg", "name": "Scott Kirby"}},
    "illustration_plate": {"src": "s/boardroom.jpg", "push": "in"},
    "money_pipe": {"state": "S4", "from_state": "S3", "accent": "valve", "light": ["box"]},
    "spine_diagram": {"spec": {"id": "mini", "elements": [{"id": "b", "kind": "beam"}, {"id": "w", "kind": "token", "glyph": "brick",
                                                                                        "on": "b:left", "weight": 1}],
                               "states": [{"name": "S1"}, {"name": "S2", "set": {"w": {"weight": 2}}}]},
                      "state": "S2", "from_state": "S1", "accent": "w"},
    "running_ledger": {"title": "Borrowed against miles", "rows": [{"label": "United", "value": 6.8, "prefix": "$", "suffix": "B"},
                                                                  {"label": "Delta", "value": 9, "prefix": "$", "suffix": "B"}],
                       "total": {"label": "So far", "value": 15.8, "prefix": "$", "suffix": "B", "from": 6.8}},
    "scale_chart": {"items": [{"label": "the program's valuation", "value": 22, "prefix": "$", "suffix": "B"},
                              {"label": "a day of cash burn", "value": 0.04, "prefix": "$", "suffix": "B", "decimals": 2}]},
    "unit_grid": {"total": 7, "count": 1, "headline": "1 in 7", "label": "miles never spent"},
    "macro_insert": {"kind": "stamp", "word": "REVOKED", "line": "His pass is revoked."},
}


# ---------------------------------------------------------------- component schemas

def test_every_stage_component_is_registered():
    assert set(STAGE_COMPONENTS) == set(SAMPLES) and set(STAGE_COMPONENTS) <= set(PROPS)
    assert layer("hero_number") == GraphicLayer.card
    assert layer("illustration_plate") == GraphicLayer.plate
    assert all(layer(c) == GraphicLayer.evidence for c in ("portrait_frame", "portrait_roster", "photo_prop", "doc_quote", "name_wall"))
    assert layer("money_pipe") == GraphicLayer.chart
    assert layer("spine_diagram") == GraphicLayer.chart


@pytest.mark.parametrize("component", sorted(SAMPLES))
def test_stage_component_validates_and_rejects_typos(component):
    g = Graphic(component=component, props=SAMPLES[component])
    assert g.props
    with pytest.raises(ValidationError):
        Graphic(component=component, props={**SAMPLES[component], "colour_typo": 1})


def test_hero_number_shows_one_thing():
    validate_props("hero_number", {"text": "The litigation", "pill": "one final story"})
    with pytest.raises(ValidationError):
        validate_props("hero_number", {"value": 6.6, "text": "LBO"})
    with pytest.raises(ValidationError):
        validate_props("hero_number", {"pill": "nothing to show"})
    with pytest.raises(ValidationError):
        validate_props("hero_number", {"value": 30.7, "bar": {"value": 1.4}})
    with pytest.raises(ValidationError):
        validate_props("hero_number", {"value": 30.7, "sub": "x" * 61})  # a sub-line, not a paragraph
    ok = validate_props("hero_number", {"value": 30.7, "bar": {"value": 0.25, "label": "equity"}})
    assert ok["count"] == "pop"  # default: never a false number on screen


def test_hero_number_provenance():
    assert Graphic(component="hero_number", props=SAMPLES["hero_number"]).provenance == Provenance.sourced
    assert Graphic(component="hero_number", props={"value": 5.3}).provenance == Provenance.unsourced
    assert Graphic(component="hero_number", props={"text": "The litigation"}).provenance is None
    assert Graphic(component="doc_quote", props=SAMPLES["doc_quote"]).provenance == Provenance.sourced


def test_doc_quote_guards():
    with pytest.raises(ValidationError):  # the highlight must be words that are actually quoted
        validate_props("doc_quote", {**SAMPLES["doc_quote"], "highlight": "$22 billion"})
    with pytest.raises(ValidationError):  # a wall of filing text is what the Stage replaces
        validate_props("doc_quote", {**SAMPLES["doc_quote"], "text": "word " * 60})
    with pytest.raises(ValidationError):
        validate_props("doc_quote", {k: v for k, v in SAMPLES["doc_quote"].items() if k != "source"})
    with pytest.raises(ValidationError):
        validate_props("doc_quote", {"text": "Some quoted words here.", "source": "A filing", "thumb_mark": {"x": 0, "y": 0, "w": 1, "h": 1}})
    assert len(doc_quote_lines(SAMPLES["doc_quote"]["text"])) <= 4


def test_roster_and_wall_guards():
    p = SAMPLES["portrait_roster"]
    with pytest.raises(ValidationError):
        validate_props("portrait_roster", {**p, "people": p["people"][:1]})
    with pytest.raises(ValidationError):
        validate_props("portrait_roster", {**p, "people": p["people"] * 3})
    with pytest.raises(ValidationError):
        validate_props("portrait_roster", {**p, "people": [{**x, "highlight": True} for x in p["people"]]})
    w = SAMPLES["name_wall"]
    with pytest.raises(ValidationError):
        validate_props("name_wall", {**w, "highlight": "Lehman Brothers"})
    with pytest.raises(ValidationError):
        validate_props("name_wall", {**w, "names": w["names"][:3]})
    with pytest.raises(ValidationError):
        validate_props("portrait_frame", {**SAMPLES["portrait_frame"], "pills": ["a pill that has turned into a whole sentence"]})
    with pytest.raises(ValidationError):
        validate_props("photo_prop", {**SAMPLES["photo_prop"], "rotate": 15})


# ---------------------------------------------------------------- style + plan contract

def test_house_stage_palette_is_one_accent_one_secondary_and_legible():
    s = StageStyle()
    assert (s.base, s.accent, s.secondary) == (STAGE_BASE, STAGE_ACCENT, STAGE_SECONDARY)
    assert contrast(s.secondary, s.base) >= 7 and contrast(s.accent, s.base) >= 4.5
    # the hero field: cream type on the deep accent reaches 4.5:1, and it stays an orange (not the red of
    # the reference channel): hue between 15 and 40 degrees
    deep = s.accent_deep
    assert contrast(s.secondary, deep) >= 4.5
    import colorsys
    hue = colorsys.rgb_to_hsv(*(int(deep[1 + i * 2:3 + i * 2], 16) / 255 for i in range(3)))[0] * 360
    assert 15 <= hue <= 40
    # the brand's paper is the secondary and the ep01 accent is the accent
    assert s.secondary.lower() != BIBLE.brand.pen.lower()


def test_stage_style_rejects_off_grammar_palettes():
    with pytest.raises(ValidationError):
        StageStyle(base="#E9DFC9")  # a light "stage" is the beige paper card again
    with pytest.raises(ValidationError):
        StageStyle(accent="#EDE3CF", secondary="#EDE3CF")
    with pytest.raises(ValidationError):
        StageStyle(accent="#1B2636")  # an accent that disappears on the stage
    with pytest.raises(ValidationError):
        StageStyle(accent="orange")


def test_python_and_renderer_tokens_agree():
    # one source (studio/craft/brand_tokens.json): the renderer reads the generated brand.gen.ts, tokens.ts imports it
    tokens = (STAGE_SRC / "brand.gen.ts").read_text()
    for v in (STAGE_BASE, STAGE_ACCENT, STAGE_SECONDARY, deep_accent(STAGE_ACCENT).upper()):
        assert v.upper() in tokens.upper()
    for stack in STAGE_FONTS.values():
        assert stack.replace("'", "\\'") in tokens or stack in tokens or stack.replace("'", '\\"') in tokens
    assert "HOUSE_TOKENS" in (STAGE_SRC / "tokens.ts").read_text()
    assert not re.search(r"#[0-9a-fA-F]{6}", (STAGE_SRC / "tokens.ts").read_text().split("export const DEFAULT_STAGE")[1]
                         .split("};")[0])


def test_render_plan_stage_is_optional_and_old_plans_load():
    old = {"schema_version": "1.2", "video_id": "v", "duration_frames": 30, "beats": [],
           "palette": BIBLE.palette.model_dump(), "typography": BIBLE.typography.model_dump()}
    assert RenderPlan.model_validate(old).stage is None
    assert "stage" not in json.loads(RenderPlan.model_validate(old).model_dump_json(exclude_none=True))
    rp = RenderPlan.model_validate({**old, "stage": {"chapters": [{"start_frame": 0, "label": "The buyout", "number": 1}]}})
    assert rp.stage.accent == STAGE_ACCENT and rp.stage.chapters[0].label == "The buyout"
    with pytest.raises(ValidationError):
        RenderStage(chapters=[StageChapter(start_frame=90, label="b"), StageChapter(start_frame=0, label="a")])
    # a bible without a stage keeps its look; a brand can carry one
    assert BIBLE.brand.stage is None and render_stage(None) is None
    staged = Brand(name="Line Item", stage=StageStyle())
    st = render_stage(staged.stage, [(0.0, "The valuation"), (42.5, "The fine print")], fps=30)
    assert [(c.start_frame, c.number) for c in st.chapters] == [(0, 1), (1275, 2)]


def test_demo_plans_still_validate():
    for name in ("demo-plan.json", "demo-plan-v11.json"):
        path = ROOT / "renderer" / "public" / "demo" / name
        if path.exists():
            RenderPlan.model_validate(json.loads(path.read_text()))


# ---------------------------------------------------------------- pipeline rules

def test_placement_rule():
    assert placement(1920, 1280, literal=0.9) == "full_bleed"
    assert placement(1280, 854, literal=0.9) == "photo_prop"     # low-res
    assert placement(1920, 2877, literal=0.9) == "photo_prop"    # portrait orientation
    assert placement(3000, 2000, literal=0.4) == "photo_prop"    # weakly literal
    assert placement(960, 1440, face=True) == "portrait_frame"


def test_treatment_respects_rights():
    assert treatment_for("portrait", may_alter=True) == "bw"
    assert treatment_for("archive", may_alter=True) == "duotone"
    assert treatment_for("portrait", may_alter=False) == "none"
    from studio.art.finish import may_finish
    assert treatment_for("photo", may_alter=may_finish("cc_by_nd", ["no derivatives"])) == "none"


def test_localise_media_copies_local_pictures(tmp_path):
    pic = tmp_path / "kirby.jpg"
    pic.write_bytes(b"\xff\xd8fake")
    pub = tmp_path / "pub"
    props = validate_props("portrait_roster", {"people": [{"src": str(pic), "name": "A"}, {"src": "already/rel.jpg", "name": "B"}]})
    out = localise_media("portrait_roster", props, pub, Path("videos/v1"), "b07_m")
    assert out["people"][0]["src"] == "videos/v1/b07_m_0.jpg" and (pub / "videos/v1/b07_m_0.jpg").exists()
    assert out["people"][1]["src"] == "already/rel.jpg" and props["people"][0]["src"] == str(pic)
    assert localise_media("bar_chart", {"bars": []}, pub, Path("x"), "y") == {"bars": []}


def test_stage_treatment_presets():
    from studio.treatment import PRESETS, SPATIAL, look_stats, treat
    assert {"stage", "stage_mono"} <= set(PRESETS) and {"stage", "stage_mono"} <= set(SPATIAL)
    rng = np.random.default_rng(3)
    img = rng.integers(0, 256, (120, 160, 3), dtype=np.uint8)
    img[:20] = 0
    mono = treat(img, "stage_mono")
    b, g, r = (mono[..., k].astype(int) for k in range(3))
    assert np.abs(r - b).mean() < 12  # B&W (a hair warm at most)
    assert look_stats(mono)["black_L"] > 4  # blacks lifted, never crushed


# ---------------------------------------------------------------- renderer source tokens

def _s(name: str) -> str:
    return (STAGE_SRC / name).read_text()


def test_components_are_wired_in_the_renderer():
    index = (ROOT / "renderer/src/kit/index.tsx").read_text()
    loader = (ROOT / "renderer/scripts/common.mjs").read_text()
    chrome = _s("Chrome.tsx")
    for c in STAGE_COMPONENTS:
        assert f"{c}:" in index and f"'{c}'" in loader and f"'{c}'" in chrome
    assert "nestedMedia" in loader and "'thumb_src'" in loader
    assert "StageChrome" in (ROOT / "renderer/src/Video.tsx").read_text()
    assert "StageOrPaper" in (ROOT / "renderer/src/beats/BeatVisual.tsx").read_text()
    # every existing full-screen kit graphic lands on the stage, never beige paper, when the plan has one
    common = (ROOT / "renderer/src/kit/common.tsx").read_text()
    assert "if (onStage && !transparent) return <StageBackdrop" in common
    types = (ROOT / "renderer/src/types.ts").read_text()
    assert "stage?: RenderStage | null" in types


def test_hero_number_fills_45_to_60_percent_and_lands_on_the_word():
    s = _s("HeroNumber.tsx")
    fill = float(re.search(r"figure: ([0-9.]+)", s).group(1))
    assert 0.45 <= fill <= 0.60
    assert "fitSize(l, st.display" in s and "measure(" in s  # each line fitted by real glyph widths
    assert "balanceLines(finalText" in s and "wordTwoLine" in s  # a 3+ word phrase sets on two balanced lines
    assert "sync.frameOf('land')" in s and "countWindow(" in s


def test_doc_quote_and_name_wall_rules():
    assert "DOCQUOTE_MAX_LINES = 4" in _s("DocQuote.tsx")
    assert "sync.frameOf('highlight')" in _s("DocQuote.tsx")
    speeds = [float(x) for x in re.search(r"NAMEWALL_SPEEDS = \[([^\]]+)\]", _s("NameWall.tsx")).group(1).split(",")]
    assert len(set(abs(v) for v in speeds)) == len(speeds)                      # never two rows at one pace
    assert all(a * b < 0 for a, b in zip(speeds, speeds[1:]))                     # alternating directions


def test_stage_backdrop_layers_and_treatments():
    s = _s("Stage.tsx")
    for token in ("mottleTile", "ledger", "GhostWord", "Dust", "FastGrain", "ChapterTag", "StageBug"):
        assert token in s
    p = _s("parts.tsx")
    for t in ("'bw'", "'duotone'", "'color'", "'none'"):
        assert t in p


def test_stage_fonts_are_vendored():
    fonts = ROOT / "renderer" / "public" / "fonts"
    for f in ("oswald-latin-700-normal.woff2", "playfair-display-latin-400-italic.woff2", "oswald.LICENSE.txt"):
        assert (fonts / f).exists()
    loader = (ROOT / "renderer/src/kit/fonts.ts").read_text()
    assert "Oswald" in loader and "'Playfair Display': [400, 500, 700]" in loader


def test_every_static_dir_the_renderer_loads_is_copied_into_a_runs_public_dir(tmp_path):
    """Was: geo/ (the Map Room's world, regions, airports) was not copied, so a real run's render died on
    geo/world.json: HTTP 404. Every staticFile(`dir/...`) the kit loads by itself must be in SHARED_STATIC."""
    import re
    from studio.planner.stage import SHARED_STATIC, shared_static
    loaded = set()
    for f in (ROOT / "renderer/src").rglob("*.ts*"):
        loaded |= set(re.findall(r"staticFile\(`([a-z]+)/", f.read_text()))
    assert loaded and loaded <= set(SHARED_STATIC), loaded
    shared_static(tmp_path)
    assert (tmp_path / "geo" / "world.json").exists() and (tmp_path / "fonts").is_dir()


def test_a_run_made_before_an_asset_was_added_gets_it(tmp_path):
    from studio.planner.stage import shared_static
    (tmp_path / "geo").mkdir()          # an old run: geo/ there, the 1:10m tiles not
    shared_static(tmp_path)
    assert (tmp_path / "geo" / "world.json").exists() and (tmp_path / "geo" / "d10").is_dir()


def test_photo_prop_is_never_an_empty_stage_on_its_cut_frame():
    """The salad-oil render's seam check found a black frame at two joins: the prop faded up from opacity 0."""
    assert "opacity: Math.min(1, 0.4 + p * 1.6)" in _s("PhotoProp.tsx")
