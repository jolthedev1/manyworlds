"""v1.1: typed graphic props, timing (snaps, J/L, sync), migrations, backdrops, router priority,
visual-language QC, frame detectors, render plan, captions, sound design."""
import json
import subprocess
from pathlib import Path

import cv2
import numpy as np
import pytest
from pydantic import ValidationError

from studio.agents.final_qc import check_visual_language, visual_shares
from studio.agents.router import route
from studio.frames import analyse, runs
from studio.ledger import RightsLedger, new_id
from studio.render import caption_cues, captions_from_alignment, clean_srt
from studio.schemas.channel import ChannelBible
from studio.schemas.graphics import PROPS, GraphicLayer, layer
from studio.schemas.ledger import LedgerEntry
from studio.schemas.migrations import migrate
from studio.schemas.shotlist import Graphic, Shot, ShotList, TimedGraphic
from studio.sound import plan_sound, synth_music, synth_sfx

from .conftest import make_alignment

ROOT = Path(__file__).resolve().parent.parent
BIBLE = ChannelBible.model_validate_json((ROOT / "fixtures" / "channel_business.json").read_text())

VALID = {
    "headline": {"publication": "The Daily Ledger", "headline": "Airline pledges loyalty program for $6.8B loan",
                 "date": "June 2020", "highlight": "loyalty program"},
    "document": {"title": "Form 8-K", "lines": ["Item 1.01", "The Company pledged MileagePlus assets."],
                 "highlight": {"line": 1, "text": "pledged MileagePlus"}},
    "news_card": {"kind": "transcript", "speaker": "CFO", "text": "Our loyalty program is our most valuable asset."},
    "ticker": {"symbol": "XYZ", "price": 24.5, "change": -3.2, "points": [40, 35, 30, 24.5]},
    "route_map": {"points": [{"x": 0.2, "y": 0.4}, {"x": 0.7, "y": 0.5}], "routes": [{"from": 0, "to": 1}]},
    "lower_third": {"title": "Chicago O'Hare", "subtitle": "June 2020"},
    "number_callout": {"value": 22, "prefix": "$", "suffix": "B", "label": "appraised value"},
}


def sl_from(beats, **kw):
    return ShotList.model_validate({"video_id": "v1", "channel": "c", "vo": {"file": "a", "alignment": "b"},
                                    "beats": beats, **kw})


def beat(i, a, b, shot, **kw):
    return {"id": f"b{i}", "words": {"from": a, "to": b}, "intent": "show it", "shot": shot, **kw}


# ---------- typed props ----------

@pytest.mark.parametrize("component", sorted(VALID))
def test_new_components_validate(component):
    g = Graphic(component=component, props=VALID[component])
    assert g.props  # normalised
    with pytest.raises(ValidationError):
        Graphic(component=component, props={**VALID[component], "colour_typo": 1})


def test_every_component_has_props_and_layer():
    from studio.schemas.shotlist import GraphicComponent
    assert {c.value for c in GraphicComponent} == set(PROPS)
    assert layer("title_card") == GraphicLayer.card and layer("lower_third") == GraphicLayer.overlay


def test_missing_required_prop_fails():
    with pytest.raises(ValidationError):
        Graphic(component="big_number", props={"value": 6.8})  # label missing
    with pytest.raises(ValidationError):
        Graphic(component="document", props={"title": "x", "lines": []})


def test_overlays_must_be_overlay_components():
    with pytest.raises(ValidationError):
        TimedGraphic(graphic=Graphic(component="headline", props=VALID["headline"]))
    TimedGraphic(graphic=Graphic(component="lower_third", props=VALID["lower_third"]))


def test_backdrop_of_real_entity_cannot_be_generated():
    with pytest.raises(ValidationError):
        Shot(type="motion_graphic", graphic={"component": "ticker", "props": VALID["ticker"]},
             backdrop={"type": "ai_still", "query": "United jets", "real_entity": True})


# ---------- timing ----------

def test_stress_snap_j_l_cuts_sync_and_acts():
    al = make_alignment()  # 12 words, gaps after words 3 and 7
    sl = sl_from([
        beat(0, 0, 3, {"type": "ai_still"}, cut_snap="stress"),
        beat(1, 4, 7, {"type": "motion_graphic", "graphic": {"component": "number_callout", "props": VALID["number_callout"]}},
             picture_offset=0.3, sync=[{"word": 6, "event": "land"}], sfx=[{"id": "hit", "at_word": 5}]),
        beat(2, 8, 11, {"type": "stock", "query": "x",
                        "graphic_overlays": [{"graphic": {"component": "lower_third", "props": VALID["lower_third"]},
                                              "at_word": 9}]}),
    ], acts=[{"id": "a1", "name": "One", "start_word": 0}, {"id": "a2", "name": "Two", "start_word": 8, "music": "drive"}])
    t = sl.resolve_timing(al)
    w = al.words
    assert abs(t.beats[0].end - (w[4].start - 2 / 30)) < 1e-3  # stress: on the next word's onset
    base = (w[7].end + w[8].start) / 2
    assert abs(t.beats[1].end - (base + 0.3)) < 1e-3          # J-cut: picture late
    assert abs(t.beats[1].sync[0].at - (w[6].start - t.beats[1].start)) < 1e-3
    assert abs(t.beats[1].sfx[0].offset - (w[5].start - t.beats[1].start)) < 1e-3
    assert t.beats[2].shot.graphic_overlays[0].at > 0
    assert t.acts[1].start == t.beats[2].start and t.beats[2].act == "a2" and t.beats[0].act == "a1"


def test_sync_outside_beat_is_rejected():
    sl = sl_from([beat(0, 0, 5, {"type": "ai_still"}, sync=[{"word": 9, "event": "hit"}]),
                  beat(1, 6, 11, {"type": "ai_still"})])
    with pytest.raises(ValueError):
        sl.resolve_timing(make_alignment())


def test_min_beat_length_survives_offsets():
    sl = sl_from([beat(0, 0, 0, {"type": "ai_still"}, picture_offset=-1.5), beat(1, 1, 11, {"type": "ai_still"})])
    t = sl.resolve_timing(make_alignment())
    assert t.beats[0].duration >= 0.4 - 1e-6


# ---------- migrations ----------

def test_v10_shot_list_loads_and_migrates(store):
    old = sl_from([beat(0, 0, 11, {"type": "ai_still"})]).model_dump(by_alias=True)
    old["schema_version"] = "1.0"
    for k in ("acts", "room_tone", "story"):
        old.pop(k)
    for b in old["beats"]:
        for k in ("visual_cue", "cue_override", "sync", "cut_snap", "picture_offset", "energy", "backdrop_asset", "act",
                  "source_class", "source_reason", "needs_review", "editorial"):
            b.pop(k)
        for k in ("depicts", "why", "clip_in", "source_audio"):
            b["asset"].pop(k)
    assert migrate("shot_list", old)["schema_version"] == "1.3"  # 1.0 -> 1.1 -> 1.2 -> 1.3, one step at a time
    store.put("v1", "shot_list", old, created_by="t")
    got = store.get("v1", "shot_list")
    assert got.schema_version == "1.3" and got.beats[0].source_class.value == "ai_still"  # inferred
    assert got.story is None and got.beats[0].editorial is None
    plan = json.loads((ROOT / "renderer" / "public" / "demo" / "demo-plan.json").read_text()) \
        if (ROOT / "renderer" / "public" / "demo" / "demo-plan.json").exists() else None
    if plan:
        from studio.schemas.render_plan import RenderPlan
        RenderPlan.model_validate(migrate("render_plan", plan))


# ---------- router + ledger ----------

def test_router_priority_and_backdrop_jobs():
    sl = sl_from([
        beat(0, 0, 5, {"type": "stock", "prompt_or_query": "airport"}),
        beat(1, 6, 11, {"type": "motion_graphic", "graphic": {"component": "ticker", "props": VALID["ticker"]},
                        "backdrop": {"type": "editorial", "query": "United jets parked", "real_entity": True}}),
    ]).resolve_timing(make_alignment())
    plan = route(sl, budget_usd=5, still_usd=0.03, i2v_usd_per_s=0.1, i2v_available=False)
    j0 = next(j for j in plan.jobs if j.beat_id == "b0")
    assert [f.value for f in j0.fallback] == ["ai_still", "motion_graphic"]  # real -> stylised -> coded
    bd = next(j for j in plan.jobs if j.kind == "backdrop")
    assert not bd.allow_generated and all(f.value != "ai_still" for f in bd.fallback)


def test_ledger_checks_backdrop_assets(conn):
    ledger = RightsLedger(conn)
    sl = sl_from([beat(0, 0, 11, {"type": "motion_graphic", "graphic": {"component": "ticker", "props": VALID["ticker"]},
                                  "backdrop": {"type": "stock", "query": "trading floor"}})])
    b = sl.beats[0]
    e = ledger.add(LedgerEntry(id=new_id(), video_id="v1", asset_uri="graphic://b0", source_name="s", license_type="owned"))
    b.asset.uri, b.asset.ledger_id = "graphic://b0", e.id
    b.backdrop_asset.uri = "bg.jpg"
    assert any("backdrop" in p for p in ledger.check(sl))


# ---------- visual-language QC ----------

def test_shares_and_text_card_limit():
    card = {"type": "motion_graphic", "graphic": {"component": "title_card", "props": {"title": "Chapter"}}}
    comp = {"type": "motion_graphic", "graphic": {"component": "headline", "props": VALID["headline"]},
            "backdrop": {"type": "stock", "query": "newsroom"}}
    sl = sl_from([beat(0, 0, 3, card), beat(1, 4, 7, comp), beat(2, 8, 11, {"type": "stock", "prompt_or_query": "q"})]
                 ).resolve_timing(make_alignment())
    sh = visual_shares(sl)
    assert sh["text_card"] > 0.2 and sh["composited_graphic"] > 0.2 and sh["real_media"] > 0.2
    checks = {i.check for i in check_visual_language(sl, BIBLE)}
    assert {"text_card_share", "graphic_share"} <= checks


def test_edit_grammar_and_unsynced_counts():
    big = {"type": "motion_graphic", "graphic": {"component": "big_number", "props": {"value": 6.8, "label": "x"}},
           "backdrop": {"type": "stock", "query": "trading floor"}}
    sl = sl_from([beat(0, 0, 7, {"type": "stock", "prompt_or_query": "q"}, energy="high"),
                  beat(1, 8, 11, big, energy="hold")]).resolve_timing(make_alignment())
    msgs = [i.message for i in check_visual_language(sl, BIBLE)]
    assert any("high-energy run" in m for m in msgs)
    assert any("does not land on a spoken word" in m for m in msgs)


def test_cue_problems():
    from studio.agents.director import cue_problems
    from studio.schemas.voice import DirectedScript
    script = DirectedScript.model_validate({"video_id": "v", "channel": "c", "title": "t", "voice_id": "x", "sections": [
        {"id": "s", "title": "s", "lines": [{"text": "w0 w1 w2 w3 w4 w5", "visual_cue": "SHOW: parked jets"},
                                            {"text": "w6 w7 w8 w9 w10 w11", "visual_cue": "SHOW: the filing"}]}]})
    sl = sl_from([beat(0, 0, 5, {"type": "stock"}, visual_cue="SHOW: parked jets"), beat(1, 6, 11, {"type": "stock"})])
    probs = cue_problems(sl, script)
    assert len(probs) == 1 and "the filing" in probs[0]
    sl.beats[1].cue_override = "no filing image licensed; used the headline"
    assert cue_problems(sl, script) == []


# ---------- frame detectors ----------

def _slide_frame():
    img = np.full((270, 480, 3), 18, np.uint8)
    for k in range(4):
        cv2.putText(img, "THE FREQUENT FLYER PROGRAM", (40, 90 + 30 * k), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (240, 240, 240), 1)
    return img


def test_slide_detector():
    assert analyse(_slide_frame()).slide
    rng = np.random.default_rng(0)
    footage = cv2.GaussianBlur(rng.integers(0, 255, (270, 480, 3), dtype=np.uint8), (0, 0), 3)
    footage = cv2.resize(cv2.resize(footage, (48, 27)), (480, 270), interpolation=cv2.INTER_CUBIC)
    assert not analyse(footage).slide
    # text composited over texture is not a slide
    over = footage.copy()
    cv2.putText(over, "PLEDGED", (60, 150), cv2.FONT_HERSHEY_SIMPLEX, 2, (255, 255, 255), 3)
    assert not analyse(over).slide


def test_dead_frame_detector_and_runs():
    assert analyse(np.full((270, 480, 3), 6, np.uint8)).dead
    nearly_empty = np.full((270, 480, 3), 40, np.uint8)
    cv2.putText(nearly_empty, "A", (200, 150), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (90, 90, 90), 1)
    assert analyse(nearly_empty).dead
    assert not analyse(_slide_frame()).dead
    assert runs([(0, False), (0.25, True), (0.5, True), (0.75, False)], 0.25) == [(0.25, 0.75)]


# ---------- captions ----------

def test_clean_srt_rules():
    from studio.schemas.voice import Word, WordAlignment
    text = ("In June 2020, United Airlines did something no airline had done before, and it borrowed "
            "against the one thing it still had, its frequent flyer program.").split()
    al = WordAlignment(audio_file="a", duration=20, method="t",
                       words=[Word(word=w, start=0.3 * i, end=0.3 * i + 0.25) for i, w in enumerate(text)])
    cues = caption_cues(al)
    for (a, b, lines), nxt in zip(cues, cues[1:] + [None]):
        assert len(lines) <= 2 and all(len(x) <= 42 for x in lines)
        assert b - a <= 6.2 and (nxt is None or b <= nxt[0])
    srt = clean_srt(al)
    assert srt.startswith("1\n00:00:00,000 --> ")
    hl = captions_from_alignment(al, 30, max_words=4, with_words=True)
    assert all(len(c.words) <= 4 and c.words for c in hl)


# ---------- sound ----------

def test_sound_plan_and_mix(tmp_path):
    from studio.audio import measure_loudness, mix
    from studio.providers.local import write_wav
    from studio.schemas.voice import Word, WordAlignment
    al = make_alignment()
    al.words[8] = Word(word="w8", start=al.words[7].end + 1.6, end=al.words[7].end + 1.9)
    for k in range(9, 12):
        al.words[k] = Word(word=f"w{k}", start=al.words[k - 1].end + 0.05, end=al.words[k - 1].end + 0.35)
    al.duration = al.words[-1].end + 0.3
    sl = sl_from([
        beat(0, 0, 3, {"type": "ai_still"}),
        beat(1, 4, 7, {"type": "motion_graphic", "graphic": {"component": "number_callout", "props": VALID["number_callout"]}},
             sync=[{"word": 5, "event": "land"}], transition_in="whip"),
        beat(2, 8, 11, {"type": "ai_still"}, energy="hold"),
    ], acts=[{"id": "a1", "name": "One", "start_word": 0, "music": "tense"},
             {"id": "a2", "name": "Two", "start_word": 8, "music": "drive"}]).resolve_timing(al)
    plan = plan_sound(sl, al, BIBLE)
    kinds = [c.kind for c in plan.sfx]
    assert {"riser", "sub_drop", "whoosh", "hit"} <= set(kinds)
    assert [m.mood for m in plan.music] == ["tense", "drive"] and plan.silences
    for k in ("hit", "riser", "whoosh", "sub_drop", "room_tone"):
        assert synth_sfx(k, tmp_path / f"{k}.wav").stat().st_size > 1000
    from studio.sound import render_sound
    args = render_sound(plan, tmp_path / "snd", BIBLE, sl.duration)
    vo = tmp_path / "vo.wav"
    t = np.arange(int(sl.duration * 48000)) / 48000
    write_wav(vo, (0.3 * np.sin(2 * np.pi * 180 * t) * (np.sin(2 * np.pi * 2 * t) > 0)).astype(np.float32))
    out = mix(vo, tmp_path / "mix.wav", duration=sl.duration, **args)
    loud = measure_loudness(out)
    assert abs(loud["lufs"] + 14) < 1.5


def test_backend_spans_resolve_on_words_acts_and_cues():
    """The v2 fixture: in-beat 'on' words become absolute indices; acts start on beats; cues carry over."""
    import json
    from pathlib import Path
    from studio.backend import shotlist_from_spans
    from studio.schemas.voice import DirectedScript
    root = Path(__file__).resolve().parent.parent / "fixtures" / "airlines_v2"
    script = DirectedScript.model_validate_json((root / "directed_script.json").read_text())
    sl = shotlist_from_spans(json.loads((root / "beats.json").read_text()), script)
    toks = script.plain_text().split()
    by = {b.id: b for b in sl.beats}
    assert toks[by["c05"].sync[0].word] == "collateral."
    assert toks[by["c03"].shot.graphic_overlays[0].at_word] == "United"
    assert [toks[a.start_word] for a in sl.acts][:3] == ["June", "Normally", "So"]
    assert all(b.visual_cue for b in sl.beats)
    from studio.agents.final_qc import visual_shares
    from studio.schemas.voice import WordAlignment, Word as WordTiming
    words = [WordTiming(word=w, start=i * 0.4, end=i * 0.4 + 0.3) for i, w in enumerate(toks)]
    al = WordAlignment(audio_file="vo.wav", words=words, duration=len(toks) * 0.4 + 0.5, method="test")
    sh = visual_shares(sl.resolve_timing(al))
    assert sh["text_card"] <= 0.10 and sh["graphic"] <= 0.25


def test_bad_on_word_is_reported():
    import pytest as _pt
    from studio.backend import _word_in
    with _pt.raises(ValueError, match="not found"):
        _word_in(["a", "b", "c"], 0, 2, "zebra", "b01")


def test_sound_plan_tolerates_unresolved_act_start():
    """Acts without resolved start times (e.g. built by hand) still give music cues with real ends."""
    from studio.sound import plan_sound
    from studio.schemas.channel import ChannelBible
    import json
    from pathlib import Path
    from studio.backend import shotlist_from_spans
    from studio.schemas.voice import DirectedScript
    from studio.schemas.voice import WordAlignment, Word as WordTiming
    root = Path(__file__).resolve().parent.parent / "fixtures"
    script = DirectedScript.model_validate_json((root / "airlines_v2" / "directed_script.json").read_text())
    sl = shotlist_from_spans(json.loads((root / "airlines_v2" / "beats.json").read_text()), script)
    toks = script.plain_text().split()
    al = WordAlignment(audio_file="vo.wav", duration=len(toks) * 0.4 + 0.5, method="test",
                       words=[WordTiming(word=w, start=i * 0.4, end=i * 0.4 + 0.3) for i, w in enumerate(toks)])
    r = sl.resolve_timing(al)
    r.acts[2].start = None
    bible = ChannelBible.model_validate_json((root / "channel_business.json").read_text())
    plan = plan_sound(r, al, bible)
    assert all(m.end is not None for m in plan.music)


def test_stand_in_plates_follow_query_and_are_not_duplicates(tmp_path):
    """Motif comes from the subject query, not the appended channel style; similar prompts still
    give plates the duplicate check accepts (a real near-duplicate is still caught)."""
    from studio.providers.local import PlaceholderImageProvider
    from studio.agents.visual_qc import check_still
    p = PlaceholderImageProvider()
    style = ". moody interior office light, cinematic"
    a = p.generate("runway at night with lights" + style, tmp_path / "a.jpg", width=1920, height=1080, seed=1)
    b = p.generate("runway approach lights at dusk" + style, tmp_path / "b.jpg", width=1920, height=1080, seed=2)
    assert a.generation.model == "stand-in-plate-horizon"
    seen = {}
    assert check_still("a", a.path, seen_hashes=seen).passed
    assert check_still("b", b.path, seen_hashes=seen).passed
    assert not check_still("c", a.path, seen_hashes=seen).passed
