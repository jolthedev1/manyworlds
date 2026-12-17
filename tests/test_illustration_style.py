"""v2.2 house illustration style (lamplight-vector): exact recipe, references, seed policy and night treatment."""

from __future__ import annotations

import numpy as np
import pytest

from studio.art.brief import ImageBrief
from studio.art.library import ROOT, get_style
from studio.art.prompts import compile_request
from studio.schemas.style import IllustrationSpec, StyleCard
from studio.treatment import NIGHT_RANGE, look_report, treat, treat_illustration


@pytest.fixture
def card() -> StyleCard:
    return get_style("lamplight-vector")


def _brief(subject="five lenders behind a long table", env="in a boardroom at night", quiet="left third"):
    return ImageBrief(beat_id="b1", communicates="the lenders hold the cards", why_image="no camera was in the room",
                      subject=subject, environment=env, quiet_zone=quiet, focal_point="right third",
                      avoid=["any real company identity (Example Air)"])


def test_card_is_a_complete_house_illustration(card):
    spec = card.illustration
    assert isinstance(spec, IllustrationSpec) and card.family.value == "illustration"
    assert card.graphics.accent == card.palette["amber"]  # one warm accent, shared by lamplight and type
    hero = card.model_for("hero_still")
    assert hero.family == "seedream" and hero.est_usd <= 0.05
    assert {k: tuple(v) for k, v in spec.look_range.items()} == NIGHT_RANGE
    assert spec.treatment == "night" and spec.seed == 4101 and spec.max_references == 2
    for r in spec.references:
        assert (ROOT / r.path).is_file(), r.path
    assert any(r.default for r in spec.references) and any(not r.default for r in spec.references)
    assert {"text", "logos", "real people"} <= set(spec.negative)


def test_prompt_is_the_exact_template_with_hard_rules(card):
    spec = card.illustration
    p = spec.prompt("an empty airport gate at night", quiet_zone="right third")
    assert p.startswith(spec.style_block) and "Scene: an empty airport gate at night." in p
    assert "no text, letters, numbers" in p and "right third calm" in p and "{quiet_zone}" not in p
    assert "reference images" not in p
    assert spec.prompt("x", with_references=True).endswith(spec.reference_instruction)


def test_references_never_carry_a_set_piece_into_the_wrong_scene(card):
    spec = card.illustration
    vault = [r.id for r in spec.pick_references("a giant vault filled with glowing mile tokens")]
    press = [r.id for r in spec.pick_references("a currency printing hall with a large press")]
    assert vault[0] == "vault-tokens" and len(vault) == 2
    assert "vault-tokens" not in press and all(spec.references[[x.id for x in spec.references].index(i)].default for i in press)


def test_seed_policy_is_fixed_then_counted(card):
    assert card.illustration.seed_for() == 4101 and card.illustration.seed_for(2) == 4103


def test_compiler_sends_the_cards_recipe_to_seedream(card):
    req = compile_request(_brief(quiet="right third"), card, "hero_still", refs=["a", "b", "c"])
    assert req.family == "seedream" and req.endpoint == "bytedance-seed/seedream-5-5"
    assert req.prompt.startswith(card.illustration.style_block) and "right third calm" in req.prompt
    assert req.arguments["seed"] == 4101 and req.arguments["image_urls"] == ["a", "b"]
    neg = req.arguments["negative_prompt"]
    assert "text" in neg and "Example Air" in neg
    assert compile_request(_brief(), card, "hero_still", seed=9).arguments["seed"] == 9
    with pytest.raises(ValueError, match="refuses"):
        compile_request(_brief(subject="a portrait of the airline's chief executive"), card, "hero_still")


def _night_plate(lamp: float = 1.0) -> np.ndarray:
    """A synthetic night room (BGR): crushed-black navy walls, a walnut table, one amber lamp pool."""
    h, w = 270, 480
    img = np.zeros((h, w, 3), np.float32)
    img[:] = (0.10, 0.06, 0.03)                       # very dark navy (BGR)
    img[:, : w // 10] = 0                             # crushed black, as Seedream gives
    img[180:, :] = (0.10, 0.18, 0.29)                 # walnut table
    yy, xx = np.ogrid[:h, :w]
    pool = np.exp(-(((xx - 320) / 70.0) ** 2 + ((yy - 120) / 50.0) ** 2))[..., None]
    img = img + lamp * pool * np.array([0.55, 0.85, 1.0], np.float32)  # warm amber-cream light
    return (np.clip(img, 0, 1) * 255).astype(np.uint8)


def test_night_treatment_lifts_blacks_to_the_stage_and_keeps_the_lamp(card):
    raw = _night_plate()
    assert "black_L" in look_report(raw, NIGHT_RANGE)["off"]   # crushed black before
    out, rep = treat_illustration(raw, card.illustration)
    assert rep["ok"], rep
    assert out[:, :40].mean() > raw[:, :40].mean() + 10       # black lands on the stage navy, not #000
    b, g, r = out[120, 320].astype(int)
    assert r > g > b                                          # the lamp stays warm
    # a muddy, low-key plate (no real light) fails QC: regenerate it, don't grade it harder
    assert "white_L" in look_report(treat(_night_plate(lamp=0.25), "night"), NIGHT_RANGE)["off"]


def test_founder_does_not_make_the_insert_style_a_cast_property_look(card):
    from studio import founder
    from studio.schemas.property import PropertyBrief
    b = PropertyBrief(id="p", name="P", premise="how banks and airline miles work", subjects=["banking"],
                      formats=["long-form explainer"], recurring_characters=["a narrator"])
    s_cast, why = founder.score_card(b, card)
    s_none, _ = founder.score_card(b.model_copy(update={"recurring_characters": []}), card)
    assert s_cast == s_none - 2 and any("generic figures" in w for w in why)
