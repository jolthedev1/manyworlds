from pathlib import Path

import pytest
from PIL import Image

from studio import thumbnail_art as ta
from studio.db import connect
from studio.ledger import RenderBlocked, RightsLedger
from studio.llm import FakeLLM
from studio.providers.base import GeneratedMedia
from studio.providers.local import PlaceholderImageProvider
from studio.schemas.packaging import ART_CRITERIA, ArtIdea, ArtScore, AudienceProposition
from studio.schemas.property import ThumbnailGrammar
from studio.schemas.shotlist import Generation

G = ThumbnailGrammar(text_colour="#F4EFE6", highlight_colour="#E8B04A", ground="#14161A", font="Inter")
PROP = AudienceProposition(thesis="Budget airlines make money on everything except the seat.",
                           audience="curious flyers", promise="where a $19 fare's profit really comes from",
                           must_deliver=["fee breakdown"], verified_figures=[])


def idea(i, move="M3", reg="toy_3d", key="mid", build="single", **kw):
    c = {"id": f"a{i}", "archetype": "A05", "proposition": "the seat is the bait", "title": "The $19 Seat Is Bait",
         "thumbnail_text": kw.pop("text", ""), "visual": kw.pop("visual", "a tiny plane seat dwarfed by a giant price tag"),
         "asset_route": "generated", "delivers_in_cut": "fee breakdown", "move": move,
         "familiar_object": "airline seat", "violation": "the seat is tiny next to a huge baggage-fee tag",
         "art_register": reg, "key": key, "decode_5_words": "the seat isn't the product",
         "lighting_meaning": "bright, cheerful, slightly absurd"}
    b = {"build": build, "scene": "a toy-like airline seat on a mid-blue floor beside a towering luggage tag",
         "subject_side": "right", "subject_scale": 0.6, "palette": ["sky blue", "white", "safety orange"]}
    if build == "layered":
        b |= {"subject": "a giant luggage tag", "plate": "an empty mid-blue studio floor with one tiny seat"}
    return ArtIdea.model_validate({"concept": c, "punchline": "amused: the fare is the bait", "why_only_this_video": "fees",
                                   "brief": b})


def score(d, v=3, **over):
    return ArtScore(draft_id=d, scores={c: over.get(c, v) for c in ART_CRITERIA}, seen_in_5_words="tiny seat huge fee")


def test_vocabulary_and_cliches():
    assert len(ta.moves()) >= 14 and {"M15", "M16"} <= set(ta.moves())
    assert ta.cliche_flags("a glowing lightbulb over a chessboard") == ["lightbulb", "chess"]
    assert ta.cliche_flags("a bulb-shaped hangar") == []


def test_idea_problems_flags_cliche_and_missing_violation():
    i = idea(1, visual="a hooded hacker typing")
    i.concept.violation = ""
    probs = ta.idea_problems(i)
    assert any("hooded hacker" in p for p in probs) and any("no violation" in p for p in probs)


def test_slide_risk():
    i = idea(1, move="")
    i.concept.asset_route = "chart"
    assert any("slide risk" in p for p in ta.idea_problems(i))


def test_slate_needs_varied_moves_and_not_all_dark():
    ideas = [idea(k, move="M3", key="low") for k in range(6)]
    probs = ta.slate_problems(ideas)
    assert any("different moves" in p for p in probs) and any("low-key" in p for p in probs)
    varied = [idea(k, move=m, reg=r) for k, (m, r) in enumerate(zip(["M2", "M3", "M4", "M8", "M9", "M12"],
                                                                     ["toy_3d", "editorial_photo"] * 3, strict=True))]
    assert ta.slate_problems(varied) == []


def test_compile_prompt_scene_and_layers():
    p = ta.compile_prompt(idea(1), G)
    assert "No text" in p and "left third is calm" in p and "clay" in p and "60%" in p
    lay = idea(2, build="layered")
    assert "transparent background" in ta.compile_prompt(lay, G, part="subject")
    assert "open space on the right" in ta.compile_prompt(lay, G, part="plate")


def test_compile_uses_property_card_when_register_unset():
    from studio.art.library import get_style
    i = idea(1, reg="")
    card = get_style("editorial-ink")
    assert card.recipe.style_prefix[:20] in ta.compile_prompt(i, G, card)


def test_place_composites_subject(tmp_path):
    Image.new("RGB", (W := 1280, H := 720), (90, 140, 200)).save(tmp_path / "plate.png")
    s = Image.new("RGBA", (400, 400), (0, 0, 0, 0))
    for x in range(100, 300):
        for y in range(50, 380):
            s.putpixel((x, y), (240, 120, 20, 255))
    s.save(tmp_path / "s.png")
    out = ta.place(tmp_path / "plate.png", tmp_path / "s.png", tmp_path / "o.png", side="right", scale=0.5)
    im = Image.open(out).convert("RGB")
    assert im.getpixel((int(W * 0.72), int(H * 0.7)))[0] > 200   # orange subject at the right
    assert im.getpixel((int(W * 0.2), int(H * 0.3))) == (90, 140, 200)  # plate untouched on the text side


def test_choose_finalists_varied_and_honest():
    drafts = {f"a{k}": idea(k, move=m) for k, m in enumerate(["M3", "M3", "M9", "M2"])}
    rv = ta.ArtReview(scores=[score("a0"), score("a1"), score("a2", 2), score("a3", 1)])
    ids, notes = ta.choose_finalists(rv, drafts)
    assert ids == ["a0", "a2"]          # a1 repeats a0's move; a3 fails the bar
    rv2 = ta.ArtReview(scores=[score("a0", 3, idea=1)])
    ids2, notes2 = ta.choose_finalists(rv2, drafts)
    assert ids2 == [] and "no draft passed" in notes2[0]


def test_garbled_text_flag_excludes_draft():
    drafts = {"a0": idea(0)}
    s = score("a0"); s.flags = ["garbled pseudo-text on the tag"]
    assert ta.choose_finalists(ta.ArtReview(scores=[s]), drafts)[0] == []


class AlphaImages:
    """Stand-in provider that returns an RGBA subject when asked for transparency."""
    def generate(self, prompt, out, *, width, height, seed, negative_prompt=None, style=None, transparent=False):
        out = Path(out).with_suffix(".png"); out.parent.mkdir(parents=True, exist_ok=True)
        if transparent:
            im = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            im.paste((230, 90, 30, 255), (width // 4, height // 8, 3 * width // 4, 7 * height // 8))
        else:
            im = Image.new("RGB", (width, height), (120, 170, 220))
        im.save(out)
        return GeneratedMedia(path=out, generation=Generation(provider="fake", model="m", prompt=prompt, seed=seed),
                              cost_usd=0.01)


def test_run_end_to_end_with_ledger(tmp_path):
    ideas = [idea(0, move="M3"), idea(1, move="M9", reg="editorial_photo", build="layered", text="$19 BAIT"),
             idea(2, move="M2")]
    review = ta.ArtReview(scores=[score("a0"), score("a1"), score("a2", 1)], favourite="a1")
    llm = FakeLLM({"thumb_art_critic": [review]})
    ledger = RightsLedger(connect(tmp_path / "db.sqlite"))
    slate = ta.run(llm, PROP, grammar=G, draft_images=AlphaImages(), final_images=AlphaImages(), outdir=tmp_path / "o",
                   ledger=ledger, video_id="v1", ideas=ideas)
    assert set(slate.drafts) == {"a0", "a1", "a2"} and Path(slate.sheet).exists()
    assert llm.calls[0]["images"] == [slate.sheet]
    assert [f.concept_id for f in slate.finals] == ["a0", "a1"]
    assert slate.finals[1].meta is not None          # thumbnail text set by our compositor
    assert len(slate.finals[1].sources) == 2         # plate + subject ledgered
    assert slate.cost_usd == pytest.approx(0.01 * 4 + 0.01 * 3)
    assert len(ledger.for_video("v1")) == 3 + 2      # 3 generated inputs + 2 finished renders


def test_layered_without_alpha_drafts_as_single_but_final_is_blocked(tmp_path):
    p, _, _ = ta.make(idea(1, build="layered"), PlaceholderImageProvider(), tmp_path, G, tag="draft")
    assert p.exists() and "_plate" not in p.name
    with pytest.raises(RenderBlocked):
        ta.make(idea(1, build="layered"), PlaceholderImageProvider(), tmp_path, G, tag="final")


def test_blank_object_without_identifiers_flagged():
    i = idea(1); i.brief.scene = "a blank navy card beside a plane"
    assert any("slab" in p for p in ta.idea_problems(i))
    i.brief.identifiers = ["gold chip", "rounded corners"]
    assert not any("slab" in p for p in ta.idea_problems(i))
    assert "gold chip, rounded corners" in ta.compile_prompt(i, G)


def test_revision_round_redrafts_good_ideas_with_the_fix(tmp_path):
    ideas = [idea(0, move="M3"), idea(1, move="M9")]
    weak = score("a0", 2, idea=3, decode=1); weak.fix = "show the chip"
    first = ta.ArtReview(scores=[weak, score("a1", 1)])
    improved = score("a0", 3)
    llm = FakeLLM({"thumb_art_critic": [first, ta.ArtReview(scores=[improved])]})
    slate = ta.run(llm, PROP, grammar=G, draft_images=AlphaImages(), final_images=AlphaImages(), outdir=tmp_path,
                   ledger=None, video_id="v1", ideas=ideas)
    assert len(llm.calls) == 2 and llm.calls[1]["images"][0].endswith("contact_sheet_r2.jpg")
    assert [f.concept_id for f in slate.finals] == ["a0"]
    assert any("revised a0" in n for n in slate.notes)
    assert (tmp_path / "review.json").exists()


def test_diagnosis_separates_execution_from_ideas():
    drafts = {"a0": idea(0), "a1": idea(1, move="M9")}
    rv = ta.ArtReview(scores=[score("a0", 1, idea=3), score("a1", 1, idea=2)])
    assert "execution failed" in ta.choose_finalists(rv, drafts)[1][0]


def test_ideate_checked_sends_problems_back():
    bad = {"ideas": [idea(k, move="M3").model_dump() for k in range(3)]}
    good = {"ideas": [idea(k, move=m, reg=r).model_dump() for k, (m, r) in
                      enumerate([("M3", "toy_3d"), ("M9", "editorial_photo"), ("M2", "toy_3d")])]}
    llm = FakeLLM({"thumb_art_director": [bad, good]})
    ideas, probs = ta.ideate_checked(llm, PROP, grammar=G, n=3)
    assert probs == [] and len(ideas) == 3
    assert "different moves" in llm.calls[1]["prompt"]


def test_tiny_protagonist_flagged_unless_scale_move():
    i = idea(1, move="M9"); i.brief.subject_scale = 0.2
    assert any("disappears at 168 px" in p for p in ta.idea_problems(i))
    j = idea(2, move="M3"); j.brief.subject_scale = 0.2
    assert not any("168 px" in p for p in ta.idea_problems(j))


def test_picture_that_repeats_the_title_is_flagged():
    i = idea(1); i.concept.title = "How Money Actually Works"; i.concept.decode_5_words = "money, how it works"
    assert any("repeats the title" in p for p in ta.idea_problems(i))
    i.concept.decode_5_words = "a face printed on cash"
    assert not any("repeats the title" in p for p in ta.idea_problems(i))


def test_close_up_needs_an_identifying_feature():
    i = idea(1, move="M7")
    assert any("close-up" in p for p in ta.idea_problems(i))
    i.brief.identifiers = ["the bowl's bronze handle"]
    assert not any("close-up" in p for p in ta.idea_problems(i))
