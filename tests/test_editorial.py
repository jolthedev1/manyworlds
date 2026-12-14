"""v1.3 editorial intelligence: story context, beat annotation, specificity in sourcing, advisory ratios."""

from __future__ import annotations

from studio.editorial.annotate import annotate, annotate_beat
from studio.editorial.context import heuristic_context
from studio.schemas.editorial import EditorialNote, Entity, EntityKind, MediaRole, StoryContext
from studio.schemas.qc import Severity
from studio.sourcing.models import LicenseStatus, MediaKind, QuerySet, SourceCandidate
from studio.sourcing.queries import make_queries
from studio.sourcing.rank import editorial_gate

from .conftest import make_alignment, make_shotlist
from .test_sourcing import BIBLE, a_beat, cand, files_for, make_agent

SCRIPT = ("In June 2020 United Airlines was burning forty million dollars a day. United needed cash. "
          "The airline went to its lenders in Chicago. United Airlines offered something unusual: its MileagePlus "
          "loyalty program. MileagePlus was worth more than the planes.")

STORY = StoryContext(subject="United Airlines", era="2020", places=["chicago"], entities=[
    Entity(name="United Airlines", kind=EntityKind.company, aliases=["United", "the airline"],
           visual_signatures=["blue tail livery"]),
    Entity(name="MileagePlus", kind=EntityKind.product)])


def test_heuristic_context_finds_subject_aliases_era_and_places():
    ctx = heuristic_context(SCRIPT, title="The loan backed by air miles")
    assert ctx.subject == "United Airlines" and ctx.era == "2020" and "chicago" in ctx.places
    ua = ctx.entity("the airline went broke")
    assert ua is not None and ua.name == "United Airlines" and "United" in ua.aliases
    assert any(e.name == "MileagePlus" for e in ctx.entities)


def test_annotation_resolves_the_subject_and_media_role():
    b = a_beat(text="The airline parked its fleet", cue="United Airlines jets parked at the gate",
               query="United Airlines aircraft parked at gate", role="evidence")
    b.shot.real_entity = True
    note = annotate_beat(b, STORY)
    assert note.media_role == MediaRole.authentic_evidence and "United Airlines" in note.subject
    assert note.purposes and note.purposes[0].value == "evidence"
    # a generic context beat stays contextual, and explicit intent is never overwritten
    c = a_beat(text="Airports went quiet", cue="empty departures hall", query="empty airport departures hall")
    assert annotate_beat(c, STORY).media_role == MediaRole.contextual
    c.editorial = EditorialNote(media_role=MediaRole.illustrative, why="mood, not fact")
    n = annotate_beat(c, STORY)
    assert n.media_role == MediaRole.illustrative and n.why == "mood, not fact"


def test_evidence_beats_search_for_the_real_subject_first():
    b = a_beat(text="The airline parked its fleet", cue="United Airlines jets parked at the gate",
               query="aircraft parked at gate", role="evidence")
    b.shot.real_entity = True
    b.editorial = annotate_beat(b, STORY)
    qs = make_queries(b, story=STORY)
    assert qs.queries[0].startswith("United Airlines") and qs.role == "authentic_evidence"
    assert "United Airlines" in qs.must_show and qs.story_era == "2020"


def _c(title, date=None, **kw):
    return SourceCandidate(provider="x", provider_id=title[:8], kind=MediaKind.photo, title=title, date=date,
                           page_url="https://x/1", preview_url="https://x/p.jpg", download_url="https://x/d.jpg",
                           width=1920, height=1080, license_type="public_domain", license_name="PD",
                           license_status=LicenseStatus.lead, **kw)


def test_editorial_gate_rejects_generic_anachronistic_and_buried_matches():
    ev = QuerySet(queries=["United Airlines jets parked"], role="authentic_evidence", must_show=["United Airlines", "United"],
                  subject_terms=["jets", "parked"], story_era="2020")
    assert editorial_gate(_c("Jets parked at a gate", "2020"), ev).startswith("doesn't show United Airlines")
    assert editorial_gate(_c("United Airlines jets parked at O'Hare", "2020"), ev) is None
    ctx = QuerySet(queries=["office towers trading floor"], role="contextual", subject_terms=["towers", "trading"],
                   story_era="2020")
    assert editorial_gate(_c("Glass office towers at night", "1937"), ctx).startswith("anachronism (1937")
    assert editorial_gate(_c("The Mikado's representative at dinner", "2019",
                             description="dinner near office towers and the trading floor"), ctx).startswith("not a picture of")
    # the beat's own era wins over the story's present: a historical beat may use old pictures
    hist = ctx.model_copy(update={"era": "1930s"})
    assert editorial_gate(_c("Office towers skyline", "1936"), hist) is None
    # with vision, the model judges the pixels; metadata name checks are not applied
    assert editorial_gate(_c("Jets parked at a gate", "2020"), ev, vision=True) is None


def test_agent_prefers_the_story_subject_and_explains_its_choice(tmp_path):
    cands = [cand("1", "airliners parked in desert storage", tags=["airliners", "desert"]),
             cand("2", "United Airlines airliners parked in desert storage", tags=["airliners", "united airlines"])]
    ag, src, http, lib = make_agent(tmp_path, cands, files_for(cands))
    ag.story = STORY
    b = a_beat(text="United parked its jets in the desert", cue="United Airlines airliners parked in desert storage",
               query="airliners parked in desert storage", role="evidence")
    b.shot.real_entity = True
    b.editorial = annotate_beat(b, STORY)
    out = ag.source(b)
    assert out.status == "sourced" and out.candidate["provider_id"] == "2", out.reason
    assert src.searched[0].startswith("United Airlines")
    assert out.rejections.get("doesn't show United Airlines") == 1
    assert out.depicts.startswith("United Airlines airliners") and "authentic evidence" in out.why


def test_ratio_checks_are_advisory_except_a_real_story_without_real_pictures():
    from studio.agents.final_qc import check_source_mix
    from .test_sourcing import mixed_shotlist
    sl = mixed_shotlist(["ai_still", "ai_still", "ai_still"])
    assert BIBLE.media_strategy.value == "authentic_led"
    issues, _ = check_source_mix(sl, BIBLE)
    real = [i for i in issues if "real B-roll" in i.message]
    assert real and real[0].severity == Severity.major  # 0% real footage in a real-world story fails
    assert all(i.severity == Severity.advisory for i in issues if i not in real)
    assert all(i.repair for i in issues if i.check == "source_mix")
    from studio.schemas.channel import MediaStrategy
    illustrated = BIBLE.model_copy(update={"media_strategy": MediaStrategy.generated_led})
    issues, _ = check_source_mix(sl, illustrated)
    assert all(i.severity == Severity.advisory for i in issues)


def test_stand_in_plates_never_pass():
    from studio.agents.final_qc import check_stand_ins
    from studio.schemas.shotlist import Generation
    from .test_sourcing import mixed_shotlist
    sl = mixed_shotlist(["ai_still", "stock"])
    sl.beats[0].asset.generation = Generation(provider="placeholder", model="stand-in-plate-interior", version="2",
                                              prompt="x", seed=1)
    issues = check_stand_ins(sl)
    assert [(i.beat_id, i.severity) for i in issues] == [(sl.beats[0].id, Severity.blocker)]


def test_annotate_copies_story_onto_shot_list():
    from .test_sourcing import mixed_shotlist
    sl = annotate(mixed_shotlist(["stock", "ai_still"]), STORY)
    assert sl.story.subject == "United Airlines" and all(b.editorial is not None for b in sl.beats)
    assert sl.beats[1].editorial.media_role == MediaRole.illustrative


def test_director_searches_survive_the_story_queries_and_widen_the_gate():
    from studio.sourcing.models import SourceCandidate
    from studio.sourcing.queries import make_queries
    from studio.sourcing.rank import editorial_gate
    b = a_beat(text="United Airlines is burning cash every single day.", cue="an empty terminal at night",
               query="empty airport terminal at night, dark departure board", role="context")
    b.shot.search = ["United Airlines Boeing 777", "United Airlines terminal O'Hare"]
    b.editorial = annotate_beat(b, STORY)
    qs = make_queries(b, story=STORY)
    assert qs.queries[:2] == ["United Airlines Boeing 777", "United Airlines terminal O'Hare"]
    plane = SourceCandidate(provider="wikimedia", provider_id="1", kind="photo", title="N223UA United Airlines Boeing 777-222ER EWR",
                            page_url="https://x/1", preview_url="https://x/p.jpg", download_url="https://x/d.jpg",
                            width=1600, height=1000, license_type="cc_by_sa", license_name="CC BY-SA", license_status="lead")
    assert editorial_gate(plane, qs) is None  # what the director searched for counts as the subject


def test_a_vision_check_that_cannot_run_is_an_issue_not_a_pass(tmp_path, monkeypatch):
    import studio.agents.judges as judges
    from studio.agents.final_qc import check_relevance
    sl = make_shotlist().resolve_timing(make_alignment())

    def broke(*a, **k):
        raise RuntimeError("model budget spent")

    monkeypatch.setattr(judges, "relevance", broke)
    issues, metrics = check_relevance(object(), tmp_path / "v.mp4", sl, BIBLE)
    assert metrics["relevance_mean"] == -1.0 and "budget" in metrics["relevance_error"]
    assert any(i.check == "relevance" and i.severity.value == "major" and "person must check" in i.message for i in issues)
    assert check_relevance(None, tmp_path / "v.mp4", sl, BIBLE) == ([], {"relevance_mean": -1.0})
