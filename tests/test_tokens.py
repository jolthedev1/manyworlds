"""One source of truth for the house look (T4): studio/craft/brand_tokens.json -> Python and the renderer."""
from __future__ import annotations

from pathlib import Path

from studio import tokens
from studio.schemas.stage import STAGE_ACCENT, STAGE_BASE, STAGE_FONTS, STAGE_SECONDARY, deep_accent

SRC = Path(__file__).resolve().parents[1] / "renderer" / "src"


def test_generated_typescript_is_in_sync_with_the_json():
    assert tokens.in_sync(), "run: python -m studio.tokens --write"


def test_python_stage_defaults_come_from_the_json():
    t = tokens.load()
    assert (STAGE_BASE, STAGE_ACCENT, STAGE_SECONDARY) == (t["stage"]["base"], t["stage"]["accent"], t["stage"]["secondary"])
    assert STAGE_FONTS == t["fonts"]
    assert tokens.derived()["accent_deep"] == deep_accent(STAGE_ACCENT)
    assert len({tokens.family_of(v) for v in t["fonts"].values()}) <= t["max_typefaces"]


def test_palette_set_follows_a_plan_override():
    house = tokens.palette_set()
    assert house["accent"] == STAGE_ACCENT.upper() and "ACCENT_DEEP" not in house and house["accent_deep"].startswith("#")
    own = tokens.palette_set({"accent": "#3F8F7C"})
    assert own["accent"] == "#3F8F7C" and own["base"] == STAGE_BASE.upper()


def test_renderer_reads_the_tokens_and_has_no_hand_typed_house_colours():
    ts = (SRC / "kit" / "stage" / "tokens.ts").read_text()
    assert "from './brand.gen'" in ts
    assert "#D9822B" not in ts.upper() and "#0E1520" not in ts.upper()


def test_captions_use_the_stage_accent_and_face_and_the_token_size():
    cap = (SRC / "beats" / "Captions.tsx").read_text()
    assert "stage ? stage.accent : palette.accent" in cap
    assert "CAPTION_TOKENS.sizePx" in cap and "fontSize = (vertical ? 84 : 66)" not in cap
    assert cap.count('data-qc="caption"') == 2


def test_layout_probe_is_wired_and_chrome_is_tagged():
    video = (SRC / "Video.tsx").read_text()
    assert "<LayoutProbe />" in video and 'data-qc="chrome"' in video
    assert 'data-qc="chrome"' in (SRC / "kit" / "stage" / "Chrome.tsx").read_text()
    probe = (SRC / "qc" / "LayoutProbe.tsx").read_text()
    assert "QC_LAYOUT" in probe and "getScreenCTM" in probe
    assert (SRC.parent / "layout.mjs").exists()


def test_plan_builder_unifies_the_accent():
    assert "unify_palette" in (Path(tokens.ROOT) / "studio" / "render.py").read_text()
