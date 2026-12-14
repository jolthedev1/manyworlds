"""v2.0: five media modalities, generated-media honesty, the generated collection, founder media economics."""

from __future__ import annotations

from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from studio.agents.assets import _original
from studio.editorial.modality import (Modality, check_generated_honesty, media_cost, modality_of, modality_shares,
                                       plan_mix, strategy_for)
from studio.generated_library import GeneratedLibrary, picture_hash
from studio.schemas.qc import Severity
from studio.schemas.shotlist import Generation, ShotList


def _sl(*beats):
    out, t = [], 0.0
    for i, (typ, extra) in enumerate(beats):
        shot = {"type": typ, "prompt_or_query": "q", **extra.get("shot", {})}
        if typ == "motion_graphic":
            shot["graphic"] = {"component": "big_number", "props": {"value": 7, "label": "x"}}
        b = {"id": f"b{i}", "words": {"from": i, "to": i}, "intent": "show it", "shot": shot, "start": t, "end": t + 4}
        if "role" in extra:
            b["editorial"] = {"purposes": ["explain"], "media_role": extra["role"]}
        out.append(b)
        t += 4
    return ShotList.model_validate({"video_id": "v", "channel": "c", "vo": {"file": "a", "alignment": "b"},
                                    "beats": out})


def test_each_shot_maps_to_one_of_five_modalities_and_shares_sum_to_one():
    sl = _sl(("stock", {}), ("ai_still", {}), ("ai_still", {"shot": {"camera": {"move": "parallax"}}}),
             ("ai_i2v", {}), ("motion_graphic", {}))
    assert [modality_of(b) for b in sl.beats] == list(Modality)
    shares = modality_shares(sl)
    assert set(shares) == {m.value for m in Modality} and sum(shares.values()) == pytest.approx(1.0)


def test_generated_media_can_illustrate_but_never_be_evidence_or_context():
    sl = _sl(("ai_still", {"role": "illustrative"}), ("ai_i2v", {"role": "authentic_evidence"}),
             ("ai_still", {"role": "contextual"}), ("stock", {"role": "authentic_evidence"}))
    issues = check_generated_honesty(sl)
    assert [i.beat_id for i in issues] == ["b1", "b2"]
    assert all(i.severity == Severity.blocker and i.repair for i in issues)


def test_check_plan_includes_the_honesty_rule(conn):
    from studio.agents.final_qc import check_plan
    from studio.ledger import RightsLedger
    from studio.schemas.channel import ChannelBible
    from studio.schemas.voice import WordAlignment
    from pathlib import Path
    bible = ChannelBible.model_validate_json(
        (Path(__file__).resolve().parents[1] / "fixtures" / "channel_business.json").read_text())
    sl = _sl(("ai_still", {"role": "authentic_evidence"}), ("stock", {}))
    al = WordAlignment(audio_file="vo.wav", duration=8.0, words=[], method="test")
    issues = check_plan(sl, al, bible, RightsLedger(conn))
    assert any(i.check == "generated_honesty" for i in issues)


# ---------------------------------------------------------------- collection + originality

def _img(path, seed):
    rng = np.random.default_rng(seed)
    img = cv2.resize(rng.integers(0, 255, (9, 16, 3), dtype=np.uint8), (1920, 1080), interpolation=cv2.INTER_CUBIC)
    cv2.imwrite(str(path), img)
    return path


def test_library_records_finds_and_spots_the_same_shot_in_another_video(conn, tmp_path):
    lib = GeneratedLibrary(conn)
    a = _img(tmp_path / "a.jpg", 1)
    h = picture_hash(a)
    lib.record(channel="c", video_id="v1", beat_id="b1", path=a, kind="still", prompt="Harbour cranes at dusk",
               provider="p", model="m", licence="p/m output")
    assert lib.used_elsewhere(h, "v1") == []                      # reuse inside a video is the editor's call
    assert [m.video_id for m in lib.used_elsewhere(h, "v2")] == ["v1"]
    assert lib.used_elsewhere(picture_hash(_img(tmp_path / "b.jpg", 2)), "v2") == []
    assert [r["beat_id"] for r in lib.find("cranes harbour", channel="c")] == ["b1"]
    assert lib.find("submarine") == []
    assert lib.stats("c") == {"still": {"items": 1, "videos": 1}}
    GeneratedLibrary(conn)  # creating it again is harmless (additive migration)


def test_picture_hash_reads_a_clips_first_frame(tmp_path):
    still = _img(tmp_path / "s.png", 3)
    clip = tmp_path / "c.mp4"
    w = cv2.VideoWriter(str(clip), cv2.VideoWriter_fourcc(*"mp4v"), 10, (1920, 1080))
    frame = cv2.imread(str(still))
    for _ in range(3):
        w.write(frame)
    w.release()
    from studio.agents.visual_qc import hamming
    assert hamming(picture_hash(clip), picture_hash(still)) <= 5
    assert picture_hash(tmp_path / "missing.jpg") is None


def test_a_generated_picture_already_used_in_another_video_is_refused(conn, tmp_path):
    lib = GeneratedLibrary(conn)
    pic = _img(tmp_path / "p.jpg", 4)
    gen = Generation(provider="p", model="m", prompt="x", params={"brief": {"big": 1}, "style": "ink"})
    beat = SimpleNamespace(id="b1")
    first = SimpleNamespace(generated=lib, video_id="v1", shotlist=SimpleNamespace(channel="c"), log=[])
    assert _original(first, beat, pic, gen, "x", kind="still") is True
    row = conn.execute("SELECT params, licence FROM generated_media").fetchone()
    assert "brief" not in row["params"] and "illustrative" in row["licence"]
    second = SimpleNamespace(generated=lib, video_id="v2", shotlist=SimpleNamespace(channel="c"), log=[])
    assert _original(second, beat, pic, gen, "x", kind="still") is False
    assert "not reused across videos" in second.log[0]


# ---------------------------------------------------------------- founder economics

@pytest.mark.parametrize("evidence, family, lead", [
    ("rich", "photographic", "authentic_led"), ("none", "illustration", "generated_led"),
    ("partial", "data", "graphic_led")])
def test_mix_follows_what_footage_exists_and_the_look(evidence, family, lead):
    mix = plan_mix(evidence, family)
    assert sum(mix.values()) == pytest.approx(1.0) and strategy_for(mix) == lead


def test_media_cost_is_cents_for_stills_and_dollars_for_generated_video():
    mix = plan_mix("scarce", "photographic")
    assert 2.0 < media_cost(mix, 100) < 6.0
    assert media_cost({"authentic": 1.0}, 100) == 0.0
    assert media_cost({"animated_still": 1.0}, 40) == pytest.approx(0.6)


def test_founder_gives_every_property_a_media_plan_and_flags_budget_risk():
    from studio.founder import found
    from studio.schemas.property import PropertyBrief, PropertyIdentity
    brief = PropertyBrief(id="old-trade", name="Old Trade", premise="how medieval trade routes made fortunes",
                          subjects=["medieval trade"], evidence="none", images_per_video=60, budget_usd_per_video=5)
    ident = found(brief)
    plan = ident.media_plan
    assert plan is not None and plan.shares["authentic"] <= 0.05
    assert "only honest option" in plan.advantage and plan.est_media_usd_per_video > 0
    tight = found(brief.model_copy(update={"budget_usd_per_video": 0.5, "images_per_video": 200}))
    assert "Risk" in tight.media_plan.advantage
    legacy = ident.model_dump()
    legacy.pop("media_plan")
    assert PropertyIdentity.model_validate(legacy).media_plan is None  # identities saved before v2.0 still load
