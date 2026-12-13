import json
from pathlib import Path

import pytest

from studio import packaging_stage as ps
from studio.llm import FakeLLM
from studio.schemas.creative import IdeaCard, PackagingConcept
from studio.schemas.property import ThumbnailGrammar
from tests.test_thumbnail_art import AlphaImages, idea, score
from studio.thumbnail_art import ArtReview

G = ThumbnailGrammar(text_colour="#F4EFE6", highlight_colour="#E8B04A", ground="#14161A", font="Inter")
IDEA = IdeaCard(id="i1", channel="Flightpath", working_title="Airlines are banks", premise="loyalty pays",
                format="deep dive", demand_score=.8, novelty_score=.7, fit_score=.9,
                angle="the week United mortgaged its frequent-flyer programme")
CONCEPT = PackagingConcept(idea_id="i1", title="Your Airline Is a Bank", thumbnail_concept="plane door is a vault",
                           promise="where airline profit really comes from")
VARIED = {"ideas": [idea(k, move=m, reg=r).model_dump() for k, (m, r) in
                    enumerate([("M3", "toy_3d"), ("M9", "editorial_photo"), ("M2", "toy_3d")])]}


def test_proposition_from_story_without_dossier():
    p = ps.proposition(IDEA, CONCEPT, None, audience="miles collectors")
    assert "mortgaged" in p.thesis and p.promise == CONCEPT.promise and p.must_deliver == [CONCEPT.promise]


def test_plan_only_without_budget(tmp_path, monkeypatch):
    monkeypatch.delenv("STUDIO_IMAGE_BUDGET_USD", raising=False)
    llm = FakeLLM({"thumb_art_director": [VARIED]})
    r = ps.run(llm, IDEA, CONCEPT, None, grammar=G, outdir=tmp_path, video_id="v1",
               draft_images=AlphaImages(), final_images=AlphaImages(), n_ideas=3)
    assert r.mode == "plan" and r.slate is None
    plan = json.loads(Path(r.plan_path).read_text())
    assert len(plan["ideas"]) == 3 and "scene" in plan["ideas"][0]["prompts"]
    assert "No text" in plan["ideas"][0]["prompts"]["scene"]


def test_renders_with_budget(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_IMAGE_BUDGET_USD", "1")
    review = ArtReview(scores=[score("a0"), score("a1"), score("a2", 1)])
    llm = FakeLLM({"thumb_art_director": [VARIED], "thumb_art_critic": [review]})
    r = ps.run(llm, IDEA, CONCEPT, None, grammar=G, outdir=tmp_path, video_id="v1",
               draft_images=AlphaImages(), final_images=AlphaImages(), n_ideas=3)
    assert r.mode == "rendered" and [f.concept_id for f in r.slate.finals] == ["a0", "a1"]


def test_images_from_spec():
    assert ps.images_from_spec(None) is None
    assert ps.images_from_spec("openrouter:bytedance-seed/seedream-5-5").model == "bytedance-seed/seedream-5-5"
    with pytest.raises(ValueError):
        ps.images_from_spec("midjourney:x")
