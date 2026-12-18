"""v1.3 art direction: style cards, adapt/blend/invent, image briefs, prompt dialects, consistency plans."""

from __future__ import annotations

import pytest

from studio.art.brief import brief_for
from studio.art.consistency import plan_consistency
from studio.art.library import adapt, blend, get_style, invent, load_styles
from studio.art.prompts import compile_request
from studio.schemas.editorial import EditorialNote, EditorialPurpose, MediaRole
from studio.schemas.style import ConsistencyMechanism as C, StyleCard
from studio.llm import FakeLLM

from .test_sourcing import a_beat


def test_library_cards_are_complete_and_affordable():
    cards = load_styles()
    assert {"cinematic-documentary", "editorial-ink", "paper-cutout", "minimal-figure", "isometric-miniature"} <= set(cards)
    for c in cards.values():
        assert c.models and c.model_for("hero_still") and c.recipe.style_prefix and c.weaknesses and c.references
        assert c.typography.caption_preset and c.graphics.accent.startswith("#")
        assert c.est_usd_per_video <= 5.0  # the ~$5 per long-form budget
        assert any(not r.positive for r in c.references) or c.family.value in ("craft", "cartoon", "dimensional")


def test_adapt_and_blend_record_parents():
    ink, paper = get_style("editorial-ink"), get_style("paper-cutout")
    a = adapt(ink, id="ink-finance", palette={"wash_green": "#2E7D5B"})
    assert a.parents == ["editorial-ink"] and a.palette["wash_green"] == "#2E7D5B" and a.palette["ink"] == "#1D1B19"
    b = blend(ink, paper, id="ink-cutout", name="Ink cutout")
    assert b.parents == ["editorial-ink", "paper-cutout"]
    assert b.recipe.style_prefix.startswith(ink.recipe.style_prefix) and "paper cutout collage" in b.recipe.style_prefix
    assert b.motion == paper.motion and b.models == ink.models
    with pytest.raises(KeyError):
        get_style("nope")


def test_invent_uses_the_llm_and_keeps_our_id():
    proto = get_style("minimal-figure").model_dump()
    proto.update(id="whatever", name="Riso explainer")
    out = invent(FakeLLM({"art.invent": [proto]}), property_brief="a riso-print economics channel", id="riso-explainer")
    assert isinstance(out, StyleCard) and out.id == "riso-explainer" and out.name == "Riso explainer"


def _beat(**kw):
    b = a_beat(text="Lenders studied the contract late into the night", cue="a dim boardroom, lenders around a contract",
               query="a dim boardroom where lenders study a loan contract", **kw)
    b.editorial = EditorialNote(purposes=[EditorialPurpose.anticipation], media_role=MediaRole.illustrative,
                                why="no camera was in that room")
    return b


def test_brief_says_what_and_why_and_leaves_room_for_type():
    card = get_style("cinematic-documentary")
    br = brief_for(_beat(), card)
    assert br.communicates and br.why_image == "no camera was in that room"
    assert "boardroom" in br.subject and br.environment == "" or "boardroom" in (br.subject + br.environment)
    assert br.quiet_zone != br.focal_point and "logos" in br.avoid


def test_prompt_dialects_differ_per_model():
    br = brief_for(_beat(), get_style("cinematic-documentary"))
    flux = compile_request(br, get_style("cinematic-documentary"), "hero_still", seed=7)
    assert flux.family == "flux" and "negative_prompt" not in flux.arguments and "unbranded" in flux.prompt
    assert flux.arguments["image_size"] == {"width": 1920, "height": 1080} and flux.arguments["seed"] == 7
    ink = get_style("editorial-ink")
    rc = compile_request(brief_for(_beat(), ink), ink, "hero_still", style_id="sty_123")
    assert rc.family == "recraft" and rc.arguments["style_id"] == "sty_123" and len(rc.prompt) <= 900
    gpt = compile_request(brief_for(_beat(), get_style("minimal-figure")), get_style("minimal-figure"), "hero_still", seed=3)
    assert gpt.arguments["quality"] == "medium" and "seed" not in gpt.arguments  # never the $0.21 default
    v = compile_request(br, get_style("cinematic-documentary"), "i2v", source_image="https://x/s.jpg", seconds=4)
    assert v.family == "kling" and v.arguments["duration"] == "5" and v.arguments["image_url"] == "https://x/s.jpg"
    assert "boardroom" not in v.prompt  # motion only, not a re-description


def test_consistency_plan_is_proportionate():
    doc = plan_consistency(get_style("cinematic-documentary"))
    assert doc.mechanisms == [C.prompt_recipe, C.post_process] and doc.setup_usd == 0
    ink_small = plan_consistency(get_style("editorial-ink"), images_per_month=20)
    assert C.custom_lora not in ink_small.mechanisms and "isn't worth it" in ink_small.why
    ink_series = plan_consistency(get_style("editorial-ink"), recurring_characters=2, images_per_month=80, approved_images=20)
    assert C.character_sheet in ink_series.mechanisms and C.custom_lora in ink_series.mechanisms
    assert ink_series.setup_usd > 4
    drift = plan_consistency(get_style("editorial-ink"), images_per_month=20, reference_drift=0.4, approved_images=20)
    assert C.custom_lora in drift.mechanisms and "drift" in drift.why


def test_still_generation_records_brief_and_planned_model(tmp_path, conn):
    from studio.agents.assets import AssetContext, produce_assets
    from studio.agents.router import route
    from studio.costlog import CostLog
    from studio.run.jobqueue import JobQueue
    from studio.ledger import RightsLedger
    from studio.providers.local import PlaceholderImageProvider
    from .test_sourcing import BIBLE, mixed_shotlist
    sl = mixed_shotlist(["ai_still"])
    ctx = AssetContext(video_id="v1", shotlist=sl, bible=BIBLE, workdir=tmp_path, images=PlaceholderImageProvider(),
                       video=None, ledger=RightsLedger(conn), costs=CostLog(conn), libraries=[],
                       style=get_style("cinematic-documentary"))
    out = produce_assets(ctx, route(sl, budget_usd=5, still_usd=0, i2v_usd_per_s=0, i2v_available=False), JobQueue(conn))
    p = out.beats[0].asset.generation.params
    assert p["style"] == "cinematic-documentary" and p["planned_endpoint"] == "blackforestlabs/flux-3.1/text-to-image" and p["brief"]["why_image"]  # bulk, not hero
