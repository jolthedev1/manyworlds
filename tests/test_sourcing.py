"""v1.2 sourcing: agent, ranking, licence/ledger capture, library cache, QC additions, router caps.
Offline: an in-memory source and generated preview images."""

from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from studio.agents.final_qc import check_source_mix, check_sourced_media, source_mix
from studio.agents.router import route
from studio.ledger import RightsLedger
from studio.llm import FakeLLM
from studio.schemas.channel import ChannelBible
from studio.schemas.ledger import LedgerEntry, LicenseType
from studio.schemas.shotlist import ShotList
from studio.sourcing.agent import SourcingAgent
from studio.sourcing.http import BlockedHost, check_host, request_key
from studio.sourcing.library import HashEmbedder, MediaLibrary, cosine
from studio.sourcing.models import LicenseStatus, MediaKind, SourceCandidate
from studio.sourcing.queries import heuristic_queries, make_queries
from studio.sourcing.sources.base import MediaSource
from studio.sourcing.watermark import detect

from .conftest import make_alignment

ROOT = Path(__file__).resolve().parent.parent
BIBLE = ChannelBible.model_validate_json((ROOT / "fixtures" / "channel_business.json").read_text())
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def photo(seed: int, w=1280, h=720, mark: str | None = None) -> bytes:
    """A photo-like test image: graded gradient, soft shapes, fine texture (sharp, no text)."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w] / max(h, w)
    base = np.stack([40 + 120 * xx + 30 * rng.random(), 50 + 90 * yy, 70 + 60 * (1 - xx)], -1)
    im = Image.fromarray(np.clip(base + rng.normal(0, 6, base.shape), 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    for _ in range(14):
        x, y, r = rng.integers(0, w), rng.integers(0, h), rng.integers(20, 160)
        d.ellipse([x - r, y - r, x + r, y + r], fill=tuple(int(v) for v in rng.integers(30, 220, 3)))
    if mark:
        d.text((w * 0.72, h * 0.93), mark, font=ImageFont.truetype(FONT, int(h * 0.03)), fill=(240, 240, 240))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=92)
    return buf.getvalue()


class FakeHttp:
    def __init__(self, files: dict[str, bytes]):
        self.files, self.fetched = files, []

    def get_bytes(self, url, headers=None, max_bytes=None):
        check_host(url)
        self.fetched.append(url)
        return self.files[url]

    def get_json(self, url, params=None, headers=None):
        raise AssertionError("not used")


class FakeSource(MediaSource):
    name = "fakestock"
    kinds = (MediaKind.photo,)

    def __init__(self, cands, confirm=None):
        self.cands, self.confirm = cands, confirm or {}
        self.searched = []

    def search(self, http, query, kind, limit=8):
        self.searched.append(query)
        return [c.model_copy(update={"query": query}) for c in self.cands if c.kind == kind][:limit]

    def confirm_license(self, http, c):
        return c.model_copy(update=self.confirm[c.provider_id]) if c.provider_id in self.confirm else c


def cand(pid, title, *, status=LicenseStatus.confirmed, lt=LicenseType.free_stock, attribution=None, url=None, **kw):
    return SourceCandidate(provider="fakestock", provider_id=pid, kind=MediaKind.photo, title=title,
                           page_url=f"https://fakestock.test/p/{pid}", preview_url=f"https://fakestock.test/prev/{pid}.jpg",
                           download_url=url or f"https://fakestock.test/full/{pid}.jpg", width=1920, height=1080,
                           creator=f"creator {pid}", license_type=lt, license_name="Fake License",
                           terms_url="https://fakestock.test/license", license_status=status,
                           attribution_text=attribution, **kw)


def a_beat(text="Hundreds of jets sit in the desert", cue="rows of parked airliners in desert storage",
           query="rows of grounded airliners parked in desert storage at dusk, no logos, no text", **kw):
    al = make_alignment(4, gap_every=4)
    sl = ShotList.model_validate({"video_id": "v1", "channel": "c", "vo": {"file": "a", "alignment": "b"},
                                  "beats": [{"id": "b0", "words": {"from": 0, "to": 3}, "intent": "the scale of the shutdown",
                                             "visual_cue": cue, "shot": {"type": "stock", "prompt_or_query": query}, **kw}]})
    b = sl.resolve_timing(al).beats[0]
    b.text = text
    return b


def make_agent(tmp_path, cands, files, *, llm=None, video_id="v1", bible=BIBLE, library=None, confirm=None):
    src = FakeSource(cands, confirm)
    http = FakeHttp(files)
    lib = library or MediaLibrary(tmp_path / "library")
    ag = SourcingAgent(sources=[src], http=http, library=lib, workdir=tmp_path / f"work-{video_id}", bible=bible,
                       video_id=video_id, llm=llm, kinds=("photo",))
    return ag, src, http, lib


def files_for(cands, marks=None):
    out = {}
    for i, c in enumerate(cands):
        out[c.preview_url] = photo(i, 768, 432, (marks or {}).get(c.provider_id))
        out[c.download_url] = photo(i, 1920, 1080, (marks or {}).get(c.provider_id))
    return out


# ---------- queries ----------

def test_heuristic_queries_are_concrete_and_bounded():
    qs = heuristic_queries(a_beat(text="In 1974 the desert filled with jets"))
    assert 3 <= len(qs.queries) <= 5
    assert all("logos" not in q and "cinematic" not in q for q in qs.queries)
    assert any("airliners" in q for q in qs.queries) and qs.place == "desert" and qs.era == "1974" and qs.mood == "dusk"


def test_llm_queries_merge_with_directors_search():
    llm = FakeLLM({"sourcing.queries": [{"queries": ["boneyard airliners aerial", "aircraft storage desert"], "era": "2020"}]})
    qs = make_queries(a_beat(), llm=llm)
    assert qs.queries[:2] == ["boneyard airliners aerial", "aircraft storage desert"] and qs.era == "2020"
    assert 3 <= len(qs.queries) <= 5  # topped up with the deterministic ones


# ---------- agent: rank, licence, download, ledger ----------

def test_agent_picks_relevant_candidate_and_captures_ledger(tmp_path, conn):
    cands = [cand("1", "kitten on a sofa", tags=["cat", "pet"]),
             cand("2", "grounded airliners parked in desert storage", tags=["aircraft", "desert", "storage"],
                  lt=LicenseType.cc_by, attribution='"Boneyard" by A. Person, CC BY 4.0'),
             cand("3", "office desk", tags=["desk"])]
    ag, src, http, lib = make_agent(tmp_path, cands, files_for(cands))
    b = a_beat()
    out = ag.source(b)
    assert out.status == "sourced", out.reason
    assert out.candidate["provider_id"] == "2" and out.method == "heuristic"
    assert out.candidates_seen == 3 and out.candidates_reviewed == 3 and 3 <= len(out.queries) <= 5
    st = out.stats["fakestock"]
    assert st["won"] == 1 and st["queries"] == len(out.queries) and st["previews"] == 3
    e = RightsLedger(conn).add(ag.ledger_entry(b, out, out.path, "led1"))
    assert e.provider == "fakestock" and e.provider_asset_id == "2" and e.creator == "creator 2"
    assert e.license_type == LicenseType.cc_by and e.attribution_text.startswith('"Boneyard"')
    assert e.source_url == "https://fakestock.test/p/2" and e.terms_url and e.license_status == "confirmed"
    assert e.content_sha256 and len(e.content_sha256) == 64 and e.retrieved_at and not e.verified
    item = lib.items[0]
    assert item["provider_key"] == "fakestock:2" and len(item["embedding"]) == 256 and item["used_in"][0]["video_id"] == "v1"
    assert (tmp_path / "work-v1" / "sourcing" / "b0.json").exists()


def test_unconfirmed_licence_is_never_previewed_or_downloaded(tmp_path):
    cands = [cand("1", "grounded airliners parked in desert storage", status=LicenseStatus.unconfirmed, lt=None)]
    ag, _, http, _ = make_agent(tmp_path, cands, files_for(cands))
    out = ag.source(a_beat())
    assert out.status == "failed" and "licence not confirmed" in out.reason
    assert http.fetched == [] and out.stats["fakestock"]["license_rejected"] == 1


def test_second_licence_check_can_reject(tmp_path):
    cands = [cand("1", "grounded airliners parked in desert storage", status=LicenseStatus.lead, lt=LicenseType.cc_by_sa,
                  attribution="x, CC BY-SA")]
    ag, _, http, _ = make_agent(tmp_path, cands, files_for(cands),
                                confirm={"1": {"license_status": LicenseStatus.unconfirmed, "license_note": "copyvio tag"}})
    out = ag.source(a_beat())
    assert out.status == "failed" and "confirmed" in out.reason
    assert cands[0].download_url not in http.fetched


def test_lead_licence_is_used_but_flagged_for_review(tmp_path, conn):
    cands = [cand("1", "grounded airliners parked in desert storage", status=LicenseStatus.lead,
                  lt=LicenseType.public_domain, license_note="LOC rights advisory")]
    ag, *_ = make_agent(tmp_path, cands, files_for(cands))
    b = a_beat()
    out = ag.source(b)
    e = ag.ledger_entry(b, out, out.path, "x")
    assert out.status == "sourced" and e.license_status == "lead" and "verify" in e.review_note


def test_ledger_never_takes_an_unconfirmed_licence():
    with pytest.raises(ValueError, match="confirmed"):
        LedgerEntry(id="1", video_id="v", asset_uri="a.jpg", source_url="https://x", source_name="x",
                    license_type=LicenseType.public_domain, license_status="unconfirmed")


def test_blocked_platforms_are_never_fetched(tmp_path):
    with pytest.raises(BlockedHost):
        check_host("https://www.youtube.com/watch?v=abc")
    with pytest.raises(BlockedHost):
        check_host("https://rr3---sn.googlevideo.com/videoplayback")
    cands = [cand("1", "grounded airliners parked in desert storage", url="https://youtu.be/abc")]
    ag, _, http, _ = make_agent(tmp_path, cands, files_for(cands))
    out = ag.source(a_beat())
    assert out.status == "failed" and out.rejections.get("platform forbids downloads") == 1 and http.fetched == []


def test_secret_params_never_reach_recording_keys():
    assert request_key("https://pixabay.com/api/", {"q": "jet", "key": "SECRET1"}) == \
        request_key("https://pixabay.com/api/", {"q": "jet", "key": "OTHER"})


def test_watermarked_candidate_is_rejected(tmp_path):
    cands = [cand("1", "grounded airliners parked in desert storage"),
             cand("2", "airliners desert storage aircraft parked")]
    ag, *_ = make_agent(tmp_path, cands, files_for(cands, {"1": "(c) StockAgency 2021 #4471"}))
    out = ag.source(a_beat())
    assert out.status == "sourced" and out.candidate["provider_id"] == "2"
    assert any("watermark" in k for k in out.rejections)


def test_news_footage_beats_are_flagged_not_searched(tmp_path):
    cands = [cand("1", "anchor at desk")]
    ag, src, http, _ = make_agent(tmp_path, cands, files_for(cands))
    out = ag.source(a_beat(cue="TV news footage of the bankruptcy announcement"))
    assert out.status == "flagged" and "licensed news clip" in out.reason and src.searched == []


def test_below_threshold_falls_back_with_reason(tmp_path):
    cands = [cand("1", "kitten on a sofa", tags=["cat"])]
    ag, *_ = make_agent(tmp_path, cands, files_for(cands))
    out = ag.source(a_beat())
    assert out.status == "failed" and "off-topic" in out.reason and "intent" in out.reason


# ---------- vision ranking ----------

def test_vision_ranking_overrides_metadata_and_rejects_overlays(tmp_path):
    cands = [cand("1", "grounded airliners parked in desert storage"), cand("2", "aircraft storage desert"),
             cand("3", "airliners parked desert")]
    ok = {"intent": 0.9, "era_place": 0.9, "style": 0.8, "quality": 0.9, "variety": 0.9}
    llm = FakeLLM({"sourcing.queries": [{"queries": ["parked airliners desert", "aircraft boneyard", "airliners storage"]}],
                   "sourcing.rank": [{"scores": [
                       {"index": 0, **ok, "watermark_or_logo": True, "why": "stock-site watermark across the frame"},
                       {"index": 1, "intent": 0.2, "era_place": 0.5, "style": 0.5, "quality": 0.5, "variety": 0.5},
                       {"index": 2, **ok, "why": "rows of jets, dusk"}]}]})
    ag, *_ = make_agent(tmp_path, cands, files_for(cands), llm=llm)
    out = ag.source(a_beat())
    assert out.method == "vision" and out.status == "sourced"
    shown = [c for c in llm.calls if c["agent"] == "sourcing.rank"][0]
    assert len(shown["images"]) == 3
    # index 0 = first in the shortlist the model saw; whichever that was, the logo one is out and the 0.9 one wins
    assert out.rejections.get("watermark or overlay") == 1
    assert out.score > 0.8


def test_a_candidate_the_judge_skipped_cannot_win_on_keywords(tmp_path):
    """The model returned a verdict for only one of the pictures it was shown (and repeated it): the
    unjudged ones keep no keyword score high enough to beat what was actually looked at."""
    cands = [cand("1", "grounded airliners parked in desert storage rows dusk"), cand("2", "aircraft in storage")]
    ok = {"era_place": 0.7, "style": 0.7, "quality": 0.7, "variety": 0.7}
    llm = FakeLLM({"sourcing.queries": [{"queries": ["parked airliners desert"]}],
                   "sourcing.rank": [{"scores": [{"index": 1, "intent": 0.6, **ok},
                                                 {"index": 1, "intent": 0.0, **ok}]}]})
    ag, *_ = make_agent(tmp_path, cands, files_for(cands), llm=llm)
    out = ag.source(a_beat())
    assert out.method == "vision" and out.status == "sourced"
    judged = [t for t in out.top if t["score"] and t["score"]["intent"] == 0.6]
    assert judged and out.candidate["provider_id"] == judged[0]["key"].split(":")[-1]


def test_the_judge_is_asked_again_about_pictures_it_skipped(tmp_path):
    """Seen live: shown 8 previews, the judge scored one; the four best (empty terminals) were never
    judged and lost at the 0.3 cap. Skipped pictures now get a second look, and can win."""
    from studio.sourcing.models import QuerySet
    from studio.sourcing.rank import Ranked, rank
    sc = {"era_place": 0.8, "style": 0.8, "quality": 0.8, "variety": 0.8}
    rows = [Ranked(cand(str(i), f"airport terminal {i}"), preview=tmp_path / f"{i}.jpg", tech={}) for i in range(3)]
    llm = FakeLLM({"sourcing.rank": [{"scores": [{"index": 0, "intent": 0.4, **sc}]},
                                     {"scores": [{"index": 0, "intent": 0.9, **sc}, {"index": 1, "intent": 0.5, **sc}]}]})
    ordered, method = rank(rows, beat=a_beat(), qs=QuerySet(queries=["airport terminal"]), bible=BIBLE, used_titles=[], llm=llm)
    calls = [c for c in llm.calls if c["agent"] == "sourcing.rank"]
    assert method == "vision" and len(calls) == 2 and len(calls[1]["images"]) == 2
    assert "Return exactly 3 scores" in calls[0]["prompt"]
    assert "composites" in calls[0]["prompt"]  # stock photo-manipulations are not documentary footage
    assert ordered[0].score.intent == 0.9 and ordered[0].rejected is None


def test_the_judge_sees_every_preview_not_a_tag_score_top_8(tmp_path):
    from studio.sourcing.models import QuerySet
    from studio.sourcing.rank import Ranked, rank
    sc = {"era_place": 0.8, "style": 0.8, "quality": 0.8, "variety": 0.8}
    rows = [Ranked(cand(str(i), "airport terminal gate departure" if i < 11 else "seats"), preview=tmp_path / f"{i}.jpg", tech={})
            for i in range(12)]
    verdicts = [{"index": i, "intent": 0.2, **sc} for i in range(12)]
    llm = FakeLLM({"sourcing.rank": [{"scores": verdicts}]})
    rank(rows, beat=a_beat(), qs=QuerySet(queries=["airport terminal"]), bible=BIBLE, used_titles=[], llm=llm)
    assert len([c for c in llm.calls if c["agent"] == "sourcing.rank"][0]["images"]) == 12


def test_scraping_the_floors_is_not_enough(tmp_path):
    """Seen live: a WWII P-40 won a 2020 hangar beat at intent 0.3 / era 0.3 ('WWII fighter, not an
    airliner'). Real good picks score 0.6+; the floors now sit between the two."""
    from studio.sourcing.models import QuerySet
    from studio.sourcing.rank import Ranked, rank
    sc = {"style": 0.7, "quality": 0.8, "variety": 0.8}
    rows = [Ranked(cand("0", "jet aircraft in a hangar"), preview=tmp_path / "0.jpg", tech={})]
    llm = FakeLLM({"sourcing.rank": [{"scores": [{"index": 0, "intent": 0.3, "era_place": 0.3, **sc}]}]})
    qs = QuerySet(queries=["jet hangar"], role="contextual", story_era="2020")
    assert rank(rows, beat=a_beat(), qs=qs, bible=BIBLE, used_titles=[], llm=llm)[0][0].rejected


def test_vision_failure_keeps_heuristic_ranking(tmp_path):
    cands = [cand("1", "grounded airliners parked in desert storage")]
    llm = FakeLLM({"sourcing.queries": [{"queries": ["parked airliners desert"]}]})  # no rank response -> error
    ag, *_ = make_agent(tmp_path, cands, files_for(cands), llm=llm)
    out = ag.source(a_beat())
    assert out.status == "sourced" and out.method.startswith("heuristic (vision failed")


# ---------- library: reuse, channel rule, dedupe ----------

def test_library_reuse_across_channels_not_within(tmp_path):
    cands = [cand("1", "grounded airliners parked in desert storage", tags=["aircraft", "desert"])]
    files = files_for(cands)
    lib = MediaLibrary(tmp_path / "library")
    ag1, *_ = make_agent(tmp_path, cands, files, library=lib, video_id="v1")
    assert ag1.source(a_beat()).status == "sourced"
    # same channel, next video: must not reuse; searches again and the only hit is the same asset -> deduped, not re-added
    ag2, src2, *_ = make_agent(tmp_path, cands, files, library=lib, video_id="v2")
    out2 = ag2.source(a_beat())
    assert out2.status != "library" and src2.searched
    assert len(lib.items) == 1
    # another channel may reuse it straight from the library
    other = BIBLE.model_copy(update={"id": "other-channel"})
    ag3, src3, *_ = make_agent(tmp_path, cands, files, library=lib, video_id="v9", bible=other)
    out3 = ag3.source(a_beat())
    assert out3.status == "library" and src3.searched == []
    assert {u["channel"] for u in lib.items[0]["used_in"]} >= {BIBLE.id, "other-channel"}


def test_library_dedupes_resized_copies(tmp_path):
    lib = MediaLibrary(tmp_path / "lib")
    a, b = tmp_path / "a.jpg", tmp_path / "b.jpg"
    a.write_bytes(photo(5, 1920, 1080))
    Image.open(a).resize((1280, 720)).save(b, quality=80)
    i1 = lib.add(cand("1", "x"), a, queries=["q"])
    i2 = lib.add(cand("9", "x"), b, queries=["q2"])
    assert i1 is i2 and len(lib.items) == 1 and "q2" in i1["queries"]


def test_hash_embedder_similarity():
    e = HashEmbedder()
    a, b, c = (e.embed_text(t) for t in ("parked airliners desert storage", "airliner parked in the desert", "kitten sofa"))
    assert cosine(a, b) > 0.4 > cosine(a, c)


# ---------- watermark detector ----------

def test_watermark_detector_clean_stamped_and_tiled():
    clean = np.array(Image.open(io.BytesIO(photo(3))))[:, :, ::-1]
    assert not detect(clean).flagged
    stamped = np.array(Image.open(io.BytesIO(photo(3, mark="(c) StockAgency 2021 #4471"))))[:, :, ::-1]
    r = detect(stamped)
    assert r.flagged and r.where == "bottom-right"
    im = Image.open(io.BytesIO(photo(4))).convert("RGBA")
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    f = ImageFont.truetype(FONT, 46)
    for y in range(-60, 760, 170):
        for x in range(-80, 1400, 320):
            d.text((x + (y // 170 % 2) * 150, y), "stockco", font=f, fill=(255, 255, 255, 90))
    tiled = np.array(Image.alpha_composite(im, lay).convert("RGB"))[:, :, ::-1]
    assert detect(tiled).flagged


# ---------- mix QC, duplicates, router, fallbacks ----------

def mixed_shotlist(types):
    al = make_alignment(4 * len(types), gap_every=4)
    beats = []
    for i, t in enumerate(types):
        shot = {"type": t, "prompt_or_query": "q"}
        if t == "motion_graphic":
            shot["graphic"] = {"component": "ticker", "props": {"symbol": "X", "price": 1}}
            shot["backdrop"] = {"query": "trading screens"}
        beats.append({"id": f"b{i}", "words": {"from": 4 * i, "to": 4 * i + 3}, "intent": "show it", "shot": shot})
    return ShotList.model_validate({"video_id": "v1", "channel": "c", "vo": {"file": "a", "alignment": "b"},
                                    "beats": beats}).resolve_timing(al)


def test_source_mix_shares_and_targets():
    good = mixed_shotlist(["stock", "stock", "editorial", "stock", "stock", "ai_still", "ai_still", "ai_i2v", "motion_graphic", "motion_graphic"])
    mix = source_mix(good)
    assert 0.4 <= mix["real_broll"] <= 0.55 and 0.2 <= mix["ai"] <= 0.35 and 0.15 <= mix["graphics"] <= 0.25
    assert check_source_mix(good, BIBLE)[0] == []
    assert good.beats[7].source_class.value == "ai_video" and good.beats[8].source_class.value == "evidence"
    code_heavy = mixed_shotlist(["motion_graphic"] * 6 + ["ai_still"] * 4)
    msgs = [i.message for i in check_source_mix(code_heavy, BIBLE)[0]]
    assert any("real B-roll is 0%" in m for m in msgs) and any("graphics + evidence" in m for m in msgs)


def test_source_class_must_match_planned_shot():
    with pytest.raises(ValueError, match="source_class"):
        ShotList.model_validate({"video_id": "v", "channel": "c", "vo": {"file": "a", "alignment": "b"},
                                 "beats": [{"id": "b0", "words": {"from": 0, "to": 1}, "intent": "xyz", "source_class": "real_broll",
                                            "shot": {"type": "ai_still"}}]})


def test_router_caps_ai_video_to_hero_beats_with_reasons():
    sl = mixed_shotlist(["ai_i2v"] * 6)
    plan = route(sl, budget_usd=100, still_usd=0.05, i2v_usd_per_s=0.5, i2v_available=True, max_i2v_beats=4, max_i2v_usd=100)
    assert sum(j.kind == "generate_i2v" for j in plan.jobs) == 4 and len(plan.downgraded) == 2
    assert all("AI-video beats" in plan.reasons[b] for b in plan.downgraded)
    plan2 = route(sl, budget_usd=100, still_usd=0.05, i2v_usd_per_s=0.5, i2v_available=False)
    assert all(j.kind == "generate_still" and j.then_parallax for j in plan2.jobs)
    assert all("no video provider" in r for r in plan2.reasons.values())


def test_fallback_chain_is_logged_with_reasons(tmp_path, conn):
    from studio.agents.assets import AssetContext, produce_assets
    from studio.costlog import CostLog
    from studio.run.jobqueue import JobQueue
    from studio.providers.local import PlaceholderImageProvider
    sl = mixed_shotlist(["stock", "stock"])
    sl.beats[1].shot.real_entity = True
    cands = [cand("1", "kitten on a sofa")]
    ag, *_ = make_agent(tmp_path, cands, files_for(cands))
    ctx = AssetContext(video_id="v1", shotlist=sl, bible=BIBLE, workdir=tmp_path / "assets", images=PlaceholderImageProvider(),
                       video=None, ledger=RightsLedger(conn), costs=CostLog(conn), libraries=[], sourcing=ag)
    plan = route(sl, budget_usd=5, still_usd=0.0, i2v_usd_per_s=0, i2v_available=False)
    out = produce_assets(ctx, plan, JobQueue(conn))
    assert out.beats[0].shot.type.value == "ai_still" and out.beats[1].shot.type.value == "motion_graphic"
    fb = {f["beat"]: f for f in ctx.fallbacks}
    assert fb["b0"]["to"] == "ai_still" and "sourcing:" in fb["b0"]["reason"]
    assert fb["b1"]["to"] == "motion_graphic" and "real entity" in fb["b1"]["reason"]
    assert RightsLedger(conn).check(out) == []  # every asset has a ledger entry before render


def test_duplicate_across_channel_videos_is_caught(tmp_path, conn):
    lib = MediaLibrary(tmp_path / "lib")
    f = tmp_path / "shot.jpg"
    f.write_bytes(photo(8, 1920, 1080))
    item = lib.add(cand("1", "parked jets"), f, queries=["q"])
    lib.mark_used(item, video_id="biz-0000", channel=BIBLE.id, beat_id="b3")
    sl = mixed_shotlist(["stock"])
    ledger = RightsLedger(conn)
    e = ledger.add(LedgerEntry(id="L1", video_id="v1", beat_id="b0", asset_uri=str(f), source_url="https://x/1",
                               source_name="fakestock", license_type=LicenseType.free_stock, provider="fakestock",
                               provider_asset_id="1", license_status="confirmed"))
    sl.beats[0].asset.uri, sl.beats[0].asset.ledger_id = str(f), e.id
    issues, metrics = check_sourced_media(sl, BIBLE, ledger, lib)
    assert any(i.check == "duplicate_in_channel" and "biz-0000" in i.message for i in issues)
    # a licence confirmed from the provider's own records is not re-listed for review
    assert metrics["sourced_assets"] == 1 and metrics["licences_to_verify"] == 0
    assert not any(i.check == "licence_review" for i in issues)
    ok = BIBLE.model_copy(update={"source_mix": BIBLE.source_mix.model_copy(update={"allow_reuse_in_channel": True})})
    assert not any(i.check == "duplicate_in_channel" for i in check_sourced_media(sl, ok, ledger, lib)[0])


def test_fit_clip_loops_short_footage_to_the_beat(tmp_path):
    from studio.agents.assets import fit_clip
    src = tmp_path / "s.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=25:duration=1.2",
                    str(src)], check=True)
    out = fit_clip(src, tmp_path / "o.mp4", 2.5)
    probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height:format=duration",
                                       "-of", "json", str(out)], capture_output=True, text=True,
                                      check=True).stdout)
    assert probe["streams"][0]["width"] == 1920 and probe["streams"][0]["height"] == 1080
    assert float(probe["format"]["duration"]) == pytest.approx(3.0, abs=0.15)


def test_photos_have_a_lower_width_floor_than_video():
    """Real photos run framed or under a move, so 1024px (LOC scans, Flickr via Openverse) is usable;
    footage plays full frame and needs more."""
    from studio.sourcing.models import SourceCandidate
    from studio.sourcing.rank import technical
    base = dict(provider_id="1", title="t", page_url="https://x/1", preview_url="https://x/p.jpg", download_url="https://x/d.jpg",
                width=1024, height=760, license_type="public_domain", license_name="PD", license_status="lead")
    for provider in ("loc", "openverse", "pexels"):
        assert technical(SourceCandidate(provider=provider, kind="photo", **base), None, [])[1] == "no preview"
    assert technical(SourceCandidate(provider="pexels", kind="video", **base), None, [])[1].startswith("too small")
    small = SourceCandidate(provider="openverse", kind="photo", **{**base, "width": 640})
    assert technical(small, None, [])[1].startswith("too small")


def test_heuristic_discounts_keywords_buried_in_descriptions():
    from studio.sourcing.models import QuerySet, SourceCandidate
    from studio.sourcing.rank import heuristic_score
    qs = QuerySet(queries=["empty airport terminal night"])
    base = dict(provider="nasa", provider_id="1", kind="photo", page_url="https://x/1", preview_url="https://x/p.jpg",
                download_url="https://x/d.jpg", width=1920, height=1080, license_type="public_domain",
                license_name="PD", license_status="lead")
    titled = SourceCandidate(title="Empty airport terminal at night", **base)
    buried = SourceCandidate(title="Earth observation", description="Taken at night over an airport and a terminal city, empty sky", **base)
    a = heuristic_score(0, titled, {}, qs, "the terminal is empty", "")
    b = heuristic_score(1, buried, {}, qs, "the terminal is empty", "")
    assert a.intent > 0.7 and b.intent < 0.5


def test_cache_mode_replays_then_records(tmp_path):
    from studio.sourcing.http import CassetteHttp

    class Live:
        calls = 0
        def get_json(self, url, params=None, headers=None):
            Live.calls += 1
            return {"n": Live.calls}
        def get_bytes(self, url, headers=None, max_bytes=0):
            Live.calls += 1
            return b"x"

    h = CassetteHttp(tmp_path, "cache", live=Live())
    assert h.get_json("https://api.example.org/s", {"q": "a", "key": "SECRET"}) == {"n": 1}
    assert h.get_json("https://api.example.org/s", {"q": "a", "key": "OTHER"}) == {"n": 1}  # replayed, secret not in key
    assert h.get_bytes("https://img.example.org/p.jpg") == b"x" and h.get_bytes("https://img.example.org/p.jpg") == b"x"
    assert Live.calls == 2
    assert not any("SECRET" in p.name or "SECRET" in p.read_text(errors="ignore") for p in tmp_path.iterdir())


def test_truncated_download_is_rejected_and_next_candidate_used(tmp_path):
    cands = [cand("1", "grounded airliners parked in desert storage", tags=["desert", "storage", "aircraft"]),
             cand("2", "airliners parked in desert storage rows", tags=["desert", "storage"])]
    files = files_for(cands)
    files[cands[0].download_url] = files[cands[0].download_url][:2000]  # cut off mid-file
    ag, _, http, lib = make_agent(tmp_path, cands, files)
    out = ag.source(a_beat())
    assert out.status == "sourced" and out.candidate["provider_id"] == "2", out.reason
    assert cands[0].download_url in http.fetched and out.rejections.get("download failed") == 1
    assert len(lib.items) == 1 and Path(out.path).suffix == ".jpg"


def test_qc_lists_leads_for_review_and_cc_credits(tmp_path, conn):
    sl = mixed_shotlist(["stock", "stock"])
    ledger = RightsLedger(conn)
    for i, (lt, st, note) in enumerate([(LicenseType.public_domain, "lead", "LOC rights advisory: verify"),
                                        (LicenseType.cc_by, "confirmed", None)]):
        f = tmp_path / f"s{i}.jpg"
        f.write_bytes(photo(i, 1920, 1080))
        e = ledger.add(LedgerEntry(id=f"L{i}", video_id="v1", beat_id=f"b{i}", asset_uri=str(f), source_url=f"https://x/{i}",
                                   source_name="src", license_type=lt, license_status=st, review_note=note,
                                   attribution_text="Photo by A. Person, CC BY 4.0" if lt == LicenseType.cc_by else None))
        sl.beats[i].asset.uri, sl.beats[i].asset.ledger_id = str(f), e.id
    issues, m = check_sourced_media(sl, BIBLE, ledger, None)
    assert m["licences_to_verify"] == 1 and m["credits_required"] == 1
    assert [i.message.split(":")[0] for i in issues if i.check == "licence_review"] == ["b0"]
    assert any(i.check == "attribution" and "A. Person" in i.message for i in issues)


def test_hero_motion_goes_to_the_story_moments_not_the_shortest_beats():
    from studio.agents.router import hero_priority
    from studio.schemas.editorial import EditorialNote
    sl = mixed_shotlist(["ai_i2v"] * 4)
    sl.beats[3].editorial = EditorialNote(purposes=["reveal"])  # the reveal is the last, and not the shortest
    plan = route(sl, budget_usd=100, still_usd=0.05, i2v_usd_per_s=0.5, i2v_available=True, max_i2v_beats=1,
                 max_i2v_usd=100)
    kept = [j.beat_id for j in plan.jobs if j.kind == "generate_i2v"]
    assert kept == [sl.beats[3].id]
    assert hero_priority(sl.beats[3]) > hero_priority(sl.beats[1])


def test_style_fit_follows_the_channel_grade_not_one_look():
    from studio.sourcing.rank import style_fit
    dark = {"luma": 0.33, "contrast": 0.5, "saturation": 0.3}
    bright = {"luma": 0.64, "contrast": 0.33, "saturation": 0.35}
    assert style_fit(dark, "teal-amber") > style_fit(bright, "teal-amber")
    assert style_fit(bright, "high-key editorial") > style_fit(dark, "high-key editorial")
    assert 0 <= style_fit({}, "unknown grade") <= 1


def test_director_searches_lead_the_queries():
    from studio.sourcing.queries import heuristic_queries
    from studio.schemas.shotlist import Beat
    b = Beat.model_validate({"id": "c01", "words": {"start": 0, "end": 3}, "intent": "stillness of 2020",
                             "shot": {"type": "stock", "prompt_or_query": "rows of grounded airliners in desert storage, no logos",
                                      "search": ["Southern California Logistics Airport stored aircraft",
                                                 "Victorville aircraft boneyard"]}})
    qs = heuristic_queries(b).queries
    assert qs[:2] == ["Southern California Logistics Airport stored aircraft", "Victorville aircraft boneyard"]
    assert any("airliner" in q for q in qs[2:])  # the derived searches stay as a safety net


def test_rubric_keeps_logos_that_belong_to_the_scene():
    """An airline story needs liveries: only overlays (stamps, channel bugs, burned-in captions) are rejected."""
    from studio.agents.judges import ShotVerdict
    from studio.sourcing.models import CandidateScore
    from studio.sourcing.rank import RANK_PROMPT
    assert "livery" in RANK_PROMPT and "OVERLAY" in RANK_PROMPT
    for model in (CandidateScore, ShotVerdict):
        assert "NOT overlays" in model.model_fields["watermark_or_logo"].description


def test_a_failed_thumbnail_falls_back_to_the_photo_itself(tmp_path):
    """Openverse answers 424 when its thumbnailer is down; the photo is still there to look at."""
    cands = [cand("1", "grounded airliners parked in desert storage")]
    files = files_for(cands)
    del files[cands[0].preview_url]  # FakeHttp raises KeyError: the thumbnail service failed
    ag, _, http, _ = make_agent(tmp_path, cands, files)
    out = ag.source(a_beat())
    assert out.status == "sourced"
    assert http.fetched.count(cands[0].download_url) >= 1


def test_a_rate_limited_licence_check_waits_for_the_winner(tmp_path, monkeypatch):
    """The best picture is the one worth waiting for: a 429 on its licence check is retried once."""
    import studio.sourcing.agent as agent_mod
    from studio.sourcing.http import HttpError
    cands = [cand("1", "grounded airliners parked in desert storage")]
    ag, src, http, _ = make_agent(tmp_path, cands, files_for(cands))
    calls, slept = [], []
    real = src.confirm_license

    def flaky(h, c):
        calls.append(1)
        if len(calls) == 1:
            raise HttpError("429 for https://commons.wikimedia.org/w/api.php: host asks to wait 12s")
        return real(h, c)

    monkeypatch.setattr(src, "confirm_license", flaky)
    monkeypatch.setattr(agent_mod.time, "sleep", lambda s: slept.append(s))
    out = ag.source(a_beat())
    assert out.status == "sourced" and len(calls) == 2 and slept == [13.0]


def test_a_penalty_longer_than_our_patience_is_not_waited_for(tmp_path, monkeypatch):
    """Waiting 90s on a host that asked for 600s only fails again: move to the next candidate at once."""
    import studio.sourcing.agent as agent_mod
    from studio.sourcing.http import HttpError
    cands = [cand("1", "grounded airliners parked in desert storage")]
    ag, src, *_ = make_agent(tmp_path, cands, files_for(cands))
    slept = []

    def penalised(h, c):
        raise HttpError("429 for https://commons.wikimedia.org/w/api.php: host asks to wait 601s")

    monkeypatch.setattr(src, "confirm_license", penalised)
    monkeypatch.setattr(agent_mod.time, "sleep", lambda s: slept.append(s))
    out = ag.source(a_beat())
    assert out.status == "failed" and slept == []


def test_an_outage_is_not_waited_for(tmp_path, monkeypatch):
    from studio.sourcing.http import HostDown
    cands = [cand("1", "grounded airliners parked in desert storage")]
    ag, src, *_ = make_agent(tmp_path, cands, files_for(cands))

    def down(h, c):
        raise HostDown("commons.wikimedia.org is failing")

    monkeypatch.setattr(src, "confirm_license", down)
    out = ag.source(a_beat())
    assert out.status == "failed" and out.rejections.get("licence check failed") == 1


def test_a_representative_place_is_fine_for_context_but_not_for_evidence(tmp_path):
    from studio.schemas.editorial import EditorialNote
    cands = [cand("1", "aircraft boneyard aerial"), cand("2", "airliners parked desert")]
    ok = {"intent": 0.8, "era_place": 0.8, "style": 0.8, "quality": 0.8, "variety": 0.8}

    def run(role):
        llm = FakeLLM({"sourcing.queries": [{"queries": ["aircraft boneyard aerial", "airliners parked desert", "storage"]}],
                       "sourcing.rank": [{"scores": [{"index": 0, **ok, "wrong_entity": True, "why": "AMARG, not Victorville"},
                                                     {"index": 1, **ok, "wrong_entity": True, "why": "AMARG again"}]}]})
        ag, *_ = make_agent(tmp_path / role, cands, files_for(cands), llm=llm)
        beat = a_beat(editorial=EditorialNote(purposes=["establish"], media_role=role, subject="Victorville storage yard"))
        return ag.source(beat)

    assert run("contextual").status == "sourced"  # ranked a little lower, still usable
    ev = run("authentic_evidence")
    assert ev.status == "failed" and ev.rejections.get("wrong real entity") == 2


def test_contact_sheet_shows_picks_and_misses(tmp_path):
    import json as _json
    from PIL import Image as _Image
    from studio.sourcing.contact import sheet
    assets = tmp_path / "assets"
    (assets / "sourcing" / "previews").mkdir(parents=True)
    pick = tmp_path / "pick.jpg"
    _Image.new("RGB", (1920, 1080), (90, 120, 160)).save(pick)
    (assets / "sourcing" / "b0.json").write_text(_json.dumps({"beat_id": "b0", "status": "sourced", "path": str(pick), "score": 0.7,
        "candidate": {"key": "nasa:1", "provider": "nasa", "title": "Runway at night", "license_name": "NASA media"}}))
    (assets / "sourcing" / "b1.json").write_text(_json.dumps({"beat_id": "b1", "status": "failed",
        "reason": "best match scored 0.41 < 0.45", "top": [{"key": "wikimedia:File:X.jpg", "title": "X"}],
        "rejections": {"anachronism": 3, "off-topic": 1}}))
    res = sheet(assets, tmp_path / "sheet.jpg")
    assert res["beats"] == 2 and res["found"] == 1 and res["by_source"] == {"nasa": 1}
    assert res["misses"] == {"anachronism": 3, "off-topic": 1}
    assert _Image.open(tmp_path / "sheet.jpg").width > 1000


def test_a_slow_source_never_holds_a_beat_hostage(tmp_path, monkeypatch):
    import threading
    cands = [cand("1", "grounded airliners parked in desert storage")]
    ag, src, *_ = make_agent(tmp_path, cands, files_for(cands))
    release = threading.Event()

    class Slow(type(src)):
        name = "slowarchive"

        def search(self, http, q, k, n):
            release.wait(5)
            return []

    slow = Slow(cands, None)
    ag.sources.append(slow)
    ag.by_name[slow.name] = slow
    ag.search_deadline = 0.3
    out = ag.source(a_beat())
    release.set()
    assert out.status == "sourced"  # the fast source's picture is used
    assert any("search deadline" in e for e in out.stats["slowarchive"]["errors"])


def test_blur_is_not_judged_on_a_tiny_thumbnail(tmp_path):
    import numpy as _np
    from PIL import Image as _Image
    from studio.sourcing.rank import technical
    c = cand("1", "airliners parked desert")
    tiny = tmp_path / "tiny.jpg"
    _Image.fromarray(_np.full((101, 180, 3), 128, _np.uint8)).save(tiny)  # flat: 'blurry' at any size
    tech, why = technical(c, tiny, [])
    assert why is None and tech["sharpness_unjudged"]
    big = tmp_path / "big.jpg"
    _Image.fromarray(_np.full((432, 768, 3), 128, _np.uint8)).save(big)
    assert technical(c, big, [])[1] == "blurry preview"


def test_prefetch_warms_searches_without_choosing_anything(tmp_path):
    from studio.sourcing.http import CachedHttp
    cands = [cand("1", "grounded airliners parked in desert storage")]
    ag, src, http, lib = make_agent(tmp_path, cands, files_for(cands))
    assert not ag.can_prefetch()  # a plain client has no cache: warming would only double the requests
    calls = []
    real = src.search
    src.search = lambda h, q, k, n: calls.append(q) or real(h, q, k, n)

    class Live:
        def get_json(self, *a, **k):
            return {}

    ag.http = CachedHttp(Live(), tmp_path / "cache")
    ag.http.get_bytes = http.get_bytes
    ex = ag.prefetch([a_beat()])
    ex.shutdown(wait=True)
    assert calls and lib.search(["grounded airliners"], "photo", channel="c", video_id="v9", allow_reuse_in_channel=True) == []
    assert ag.outcomes == []


def test_slow_sources_cannot_starve_a_fast_one_of_threads(tmp_path):
    """Several paced or stalled sources listed first, with more queries than a small pool has threads:
    the fast source's queries must still start before the deadline."""
    import threading
    from studio.sourcing.agent import interleave
    assert interleave([["a1", "a2"], ["b1"], ["c1", "c2"]]) == ["a1", "b1", "c1", "a2", "c2"]
    cands = [cand("1", "grounded airliners parked in desert storage")]
    ag, src, *_ = make_agent(tmp_path, cands, files_for(cands))
    release = threading.Event()

    class Slow(type(src)):
        def search(self, http, q, k, n):
            release.wait(5)
            return []

    slows = []
    for i in range(4):
        s = Slow(cands, None)
        s.name = f"slow{i}"
        slows.append(s)
        ag.by_name[s.name] = s
    ag.sources[:0] = slows  # listed before the fast one
    ag.search_deadline = 0.5
    try:
        out = ag.source(a_beat())
    finally:
        release.set()
    assert out.status == "sourced"


def test_with_plenty_in_hand_a_slow_host_is_not_waited_for(tmp_path):
    """Seen live: every beat waited the full 75s deadline for a rate-limited Wikimedia while Pixabay
    had returned 60 candidates in seconds. With enough candidates after the soft wait, move on."""
    import threading
    import time
    cands = [cand(str(i), f"grounded airliners parked in desert storage {i}") for i in range(6)]
    ag, src, *_ = make_agent(tmp_path, cands, files_for(cands))
    release = threading.Event()

    class Slow(type(src)):
        def search(self, http, q, k, n):
            release.wait(10)
            return []

    slow = Slow(cands, None)
    slow.name = "slowarchive"
    ag.by_name[slow.name] = slow
    ag.sources.append(slow)
    ag.search_deadline, ag.enough_after_s, ag.enough_candidates = 8.0, 0.2, 3
    t = time.monotonic()
    try:
        out = ag.source(a_beat())
    finally:
        release.set()
    assert out.status == "sourced" and time.monotonic() - t < 4
    assert any("not waited for" in e for e in out.stats["slowarchive"]["errors"])
    # thin results: the same slow host IS waited for, up to the hard deadline
    ag2, src2, *_ = make_agent(tmp_path / "b", cands[:1], files_for(cands[:1]))
    slow2 = Slow(cands, None)
    slow2.name = "slowarchive"
    ag2.by_name[slow2.name] = slow2
    ag2.sources.append(slow2)
    release.clear()
    ag2.search_deadline, ag2.enough_after_s, ag2.enough_candidates = 1.0, 0.1, 3
    t = time.monotonic()
    try:
        out2 = ag2.source(a_beat())
    finally:
        release.set()
    assert time.monotonic() - t >= 0.9, (out2.status, out2.method, out2.reason, out2.stats)


def test_preview_slots_go_to_hosts_that_will_answer_now(tmp_path):
    """A host in a long rate-limit penalty only gets leftover preview slots, so the budget is not spent
    on previews that will fail (seen live: Wikimedia's 10-minute penalty, 'preview failed x8')."""
    cands = [cand(str(i), "grounded airliners parked in desert storage") for i in range(6)]
    files = files_for(cands)
    ag, src, http, _ = make_agent(tmp_path, cands, files)
    penalised = {c.preview_url for c in cands[:4]}
    http.unavailable_for = lambda u: 600.0 if u in penalised else 0.0
    ag.max_previews = 2
    out = ag.source(a_beat())
    assert out.status == "sourced"
    assert not penalised & set(http.fetched)  # only the two answering hosts were asked


def test_each_beat_reports_progress(tmp_path, caplog):
    import logging
    cands = [cand("1", "grounded airliners parked in desert storage")]
    ag, *_ = make_agent(tmp_path, cands, files_for(cands))
    with caplog.at_level(logging.INFO, logger="studio"):
        ag.source(a_beat())
    assert any("sourcing b0: sourced from fakestock" in r.getMessage() for r in caplog.records)


def test_a_beat_that_lost_its_picture_to_a_cooldown_is_retried_after_the_others(tmp_path, conn, monkeypatch):
    """Seen live: the right airport photo (scored 0.71) was lost to Wikimedia's 10-minute penalty and the
    beat fell back to a graphic. The penalty ends long before the run does: hold the beat, retry it last."""
    import studio.agents.assets as assets_mod
    from studio.agents.assets import AssetContext, produce_assets
    from studio.costlog import CostLog
    from studio.run.jobqueue import JobQueue
    from studio.providers.local import PlaceholderImageProvider
    from studio.sourcing.http import HttpError
    sl = mixed_shotlist(["stock", "stock"])
    for b in sl.beats:
        b.intent = b.visual_cue = b.shot.prompt_or_query = "grounded airliners parked in desert storage"
    cands = [cand("1", "grounded airliners parked in desert storage")]
    ag, src, http, _ = make_agent(tmp_path, cands, files_for(cands))
    penalised = {"on": True}
    real_get = http.get_bytes

    def get_bytes(url, headers=None, max_bytes=None):
        if penalised["on"] and url == cands[0].download_url:
            raise HttpError("fakestock.test asked us to wait 300s more")
        return real_get(url, headers, max_bytes)

    http.get_bytes = get_bytes
    slept = []

    def sleep(s):
        slept.append(s)
        penalised["on"] = False  # the cooldown ends while we wait

    monkeypatch.setattr(assets_mod.time, "sleep", sleep)
    ctx = AssetContext(video_id="v1", shotlist=sl, bible=BIBLE, workdir=tmp_path / "assets", images=PlaceholderImageProvider(),
                       video=None, ledger=RightsLedger(conn), costs=CostLog(conn), libraries=[], sourcing=ag,
                       defer_wait_s=660)
    plan = route(sl, budget_usd=5, still_usd=0.0, i2v_usd_per_s=0, i2v_available=False)
    out = produce_assets(ctx, plan, JobQueue(conn))
    assert slept and 0 < slept[0] <= 300
    assert any(b.asset.source and "fake" in b.asset.source.lower() for b in out.beats), [b.asset.source for b in out.beats]
    held = [o for o in ag.outcomes if o.retry_after]
    assert held and held[0].retry_after == 300
    assert RightsLedger(conn).check(out) == []


def test_without_deferral_a_cooldown_failure_falls_back_as_before(tmp_path, conn):
    from studio.agents.assets import AssetContext, produce_assets
    from studio.costlog import CostLog
    from studio.run.jobqueue import JobQueue
    from studio.providers.local import PlaceholderImageProvider
    from studio.sourcing.http import HttpError
    sl = mixed_shotlist(["stock"])
    sl.beats[0].intent = sl.beats[0].visual_cue = sl.beats[0].shot.prompt_or_query = "grounded airliners parked in desert storage"
    cands = [cand("1", "grounded airliners parked in desert storage")]
    ag, src, http, _ = make_agent(tmp_path, cands, files_for(cands))
    http.get_bytes = lambda url, headers=None, max_bytes=None: (_ for _ in ()).throw(HttpError("asked us to wait 300s more"))
    ctx = AssetContext(video_id="v1", shotlist=sl, bible=BIBLE, workdir=tmp_path / "assets", images=PlaceholderImageProvider(),
                       video=None, ledger=RightsLedger(conn), costs=CostLog(conn), libraries=[], sourcing=ag)
    plan = route(sl, budget_usd=5, still_usd=0.0, i2v_usd_per_s=0, i2v_available=False)
    produce_assets(ctx, plan, JobQueue(conn))
    assert ctx.fallbacks and ctx.fallbacks[0]["beat"] == "b0"


def test_vision_era_gate_catches_undated_anachronisms(tmp_path):
    """Seen live: an undated WWII Arado bomber won a 2020 hangar beat. The judge scored its era 0.15 and
    said so; the metadata gate couldn't see it (no date). Low vision era now rejects for story beats."""
    from studio.sourcing.models import QuerySet
    from studio.sourcing.rank import Ranked, rank
    rows = [Ranked(cand(str(i), "jet aircraft in a hangar"), preview=tmp_path / f"{i}.jpg", tech={}) for i in range(2)]
    sc = {"style": 0.7, "quality": 0.7, "variety": 0.7}
    llm = FakeLLM({"sourcing.rank": [{"scores": [{"index": 0, "intent": 0.6, "era_place": 0.3, **sc},
                                                 {"index": 1, "intent": 0.6, "era_place": 0.6, **sc}]}]})
    qs = QuerySet(queries=["jet hangar"], role="contextual", story_era="2020")
    ordered, method = rank(rows, beat=a_beat(), qs=qs, bible=BIBLE, used_titles=[], llm=llm)
    by = {r.candidate.provider_id: r.rejected for r in ordered}
    assert method == "vision" and by["1"] is None and by["0"].startswith("anachronism (vision")
    illustrative = QuerySet(queries=["jet hangar"], role="illustrative", story_era="2020")
    rows2 = [Ranked(cand("0", "jet aircraft in a hangar"), preview=tmp_path / "0.jpg", tech={})]
    llm2 = FakeLLM({"sourcing.rank": [{"scores": [{"index": 0, "intent": 0.6, "era_place": 0.1, **sc}]}]})
    assert rank(rows2, beat=a_beat(), qs=illustrative, bible=BIBLE, used_titles=[], llm=llm2)[0][0].rejected is None


def test_a_rerun_of_the_same_video_keeps_each_beats_pick(tmp_path):
    """Plan-only first, then the render run: the second run must reuse what the first one chose, not
    search again (and not reject its own earlier pick as already used in this video)."""
    cands = [cand("1", "grounded airliners parked in desert storage")]
    files = files_for(cands)
    lib = MediaLibrary(tmp_path / "library")
    ag1, *_ = make_agent(tmp_path, cands, files, library=lib, video_id="v1")
    first = ag1.source(a_beat())
    assert first.status == "sourced"
    ag2, src2, *_ = make_agent(tmp_path, cands, files, library=lib, video_id="v1")
    again = ag2.source(a_beat())
    assert again.status == "library" and src2.searched == [] and "earlier run" in again.reason
    assert again.candidate["provider_id"] == "1"
    ag3, src3, *_ = make_agent(tmp_path, cands, files, library=lib, video_id="v2")  # another video: not this rule
    assert ag3.source(a_beat()).reason != again.reason


def test_with_no_image_model_a_generated_beat_gets_real_stock_not_a_stand_in(tmp_path, conn):
    """Seen live: six abstract beats ('a glowing loyalty card', 'coins') were directed as generated
    stills; with no image model they rendered as stand-in plates and QC blocked the video. Documentary
    channels use stock for those lines, so stock is tried first."""
    from studio.agents.assets import AssetContext, produce_assets
    from studio.costlog import CostLog
    from studio.run.jobqueue import JobQueue
    from studio.providers.local import PlaceholderImageProvider
    sl = mixed_shotlist(["ai_still"])
    b = sl.beats[0]
    b.intent = b.visual_cue = "a loyalty membership card on a table"
    b.shot.prompt_or_query = "a glowing loyalty membership card on a dark table, cinematic, rim light, no logos"
    cands = [cand("1", "loyalty membership card on a table", tags=["card", "membership", "loyalty"])]
    ag, *_ = make_agent(tmp_path, cands, files_for(cands))
    ctx = AssetContext(video_id="v1", shotlist=sl, bible=BIBLE, workdir=tmp_path / "assets", images=PlaceholderImageProvider(),
                       video=None, ledger=RightsLedger(conn), costs=CostLog(conn), libraries=[], sourcing=ag)
    plan = route(sl, budget_usd=5, still_usd=0.0, i2v_usd_per_s=0, i2v_available=False)
    out = produce_assets(ctx, plan, JobQueue(conn))
    assert out.beats[0].shot.type.value == "stock"
    assert ctx.fallbacks and ctx.fallbacks[0]["to"] == "stock" and "no image model" in ctx.fallbacks[0]["reason"]
    entry = [e for e in ctx.ledger.for_video("v1") if e.beat_id == "b0"][0]
    assert entry.source_name != "placeholder"
