"""v1.3 captions as an editorial decision: emphasis planning, modes, CC export, render-plan wiring."""

from __future__ import annotations

import numpy as np

from studio.agents.assets import AssetContext, produce_assets
from studio.agents.router import route
from studio.captions import break_ok, plan_captions, vtt
from studio.costlog import CostLog
from studio.run.jobqueue import JobQueue
from studio.ledger import RightsLedger
from studio.providers.local import PlaceholderImageProvider, write_wav
from studio.render import build_plan
from studio.schemas.migrations import migrate
from studio.schemas.render_plan import RenderPlan
from studio.schemas.shotlist import ShotList
from studio.schemas.voice import Word, WordAlignment

from .test_judges_render import BIBLE

TEXT = ("Appraisers put the program at about $22 billion . "  # 0-8 stock beat with a number
        "Delta said it earned more than $7 billion . "  # 9-17 motion graphic beat (covered)
        "But the real collateral is its frequent flyer program .")  # 18-26 reveal


def _alignment(gap=0.05):
    words, t = [], 0.2
    for w in TEXT.split():
        if w == ".":
            words[-1] = Word(word=words[-1].word + ".", start=words[-1].start, end=words[-1].end)
            t += 0.6
            continue
        words.append(Word(word=w, start=t, end=t + 0.35))
        t += 0.35 + gap
    return WordAlignment(audio_file="vo.wav", duration=t + 0.5, words=words, method="test")


def _shotlist(al: WordAlignment, *, second="motion_graphic", reveal=True) -> ShotList:
    spans, a = [], 0
    for k in (8, 8, 9):
        spans.append((a, a + k - 1))
        a += k
    spans[-1] = (spans[-1][0], len(al.words) - 1)
    beats = []
    for i, ((a, z), t) in enumerate(zip(spans, ("stock", second, "ai_still"), strict=True)):
        shot = {"type": t, "prompt_or_query": f"q{i}"}
        if t == "motion_graphic":
            shot["graphic"] = {"component": "big_number", "props": {"value": 7, "label": "billion"}}
        b = {"id": f"b{i}", "words": {"from": a, "to": z}, "intent": "show it", "shot": shot,
             "start": al.words[a].start, "end": al.words[z].end + 0.3}
        if i == 2 and reveal:
            b["editorial"] = {"purposes": ["reveal"], "media_role": "illustrative"}
        beats.append(b)
    return ShotList.model_validate({"video_id": "v1", "channel": "c", "vo": {"file": "vo.wav", "alignment": "w.json"},
                                    "beats": beats})


def test_long_form_emphasises_numbers_and_reveals_but_not_where_a_graphic_says_it():
    al = _alignment()
    plan = plan_captions(_shotlist(al), al, preset="editorial", min_gap=1.0)
    assert plan.mode == "emphasis" and plan.preset == "editorial"
    kinds = {e.beat_id: e for e in plan.emphasis}
    assert "b1" not in kinds  # the big_number graphic already shows $7 billion
    num = kinds["b0"]
    assert num.kind == "number" and num.text == "about $22 billion"
    assert [w.text for w in num.words if w.key] == ["$22", "billion"]
    rev = kinds["b2"]
    assert rev.kind == "reveal" and rev.text.endswith("frequent flyer program")
    assert [w.text for w in rev.words if w.key] == ["frequent", "flyer", "program"]
    assert all(e.start >= 0 and e.end > e.start for e in plan.emphasis)


def test_emphasis_is_sparing_minimum_gap_between_events():
    al = _alignment()
    sl = _shotlist(al, second="stock")
    dense = plan_captions(sl, al, min_gap=0.0)
    sparse = plan_captions(sl, al, media_strategy="authentic_led")  # 14 s apart
    assert len(dense.emphasis) == 3 and len(sparse.emphasis) == 1


def test_mode_follows_format_and_burn_in():
    al = _alignment()
    sl = _shotlist(al)
    assert plan_captions(sl, al, fmt="vertical").mode == "word_highlight"
    sub = plan_captions(sl, al, burn_in=True)
    assert sub.mode == "subtitles" and not sub.emphasis


def test_full_closed_captions_ship_as_webvtt_and_lines_do_not_end_on_function_words():
    out = vtt(_alignment())
    assert out.startswith("WEBVTT\n\n") and "-->" in out and "$22 billion" in out
    assert out.split("\n")[2].count(":") == 4 and "." in out.split("\n")[2]
    assert not break_ok("the", "airline") and break_ok("airline", "said")


def test_render_plan_carries_emphasis_and_preset(conn, tmp_path):
    al = _alignment()
    sl = _shotlist(al)
    ledger = RightsLedger(conn)
    plan = route(sl, budget_usd=5, still_usd=0.0, i2v_usd_per_s=0, i2v_available=False)
    ctx = AssetContext(video_id="v1", shotlist=sl, bible=BIBLE, workdir=tmp_path / "w", images=PlaceholderImageProvider(),
                       video=None, ledger=ledger, costs=CostLog(conn), libraries=[])
    filled = produce_assets(ctx, plan, JobQueue(conn))
    mixwav = tmp_path / "m.wav"
    write_wav(mixwav, np.zeros(48000, dtype=np.float32))
    cp = plan_captions(filled, al, preset="playful", min_gap=1.0)
    rp = build_plan(filled, al, BIBLE, ledger, mixed_audio=mixwav, public_dir=tmp_path / "pub", caption_plan=cp)
    assert rp.schema_version == "1.3" and rp.caption_preset == "playful" and not rp.burn_in_captions
    assert len(rp.emphasis) == len(cp.emphasis) >= 2
    e = rp.emphasis[0]
    assert e.start_frame == round(cp.emphasis[0].start * 30) and any(w.key for w in e.words)
    # subtitles burned in: no emphasis on top of them
    rp2 = build_plan(filled, al, BIBLE, ledger, mixed_audio=mixwav, public_dir=tmp_path / "pub2", burn_in=True,
                     caption_plan=plan_captions(filled, al, burn_in=True))
    assert rp2.burn_in_captions and rp2.emphasis == []


def test_render_plan_1_1_migrates_without_emphasis():
    old = {"schema_version": "1.1", "video_id": "v", "duration_frames": 30, "beats": [],
           "palette": BIBLE.palette.model_dump(), "typography": BIBLE.typography.model_dump()}
    rp = RenderPlan.model_validate(migrate("render_plan", old))
    assert rp.schema_version == "1.3" and rp.emphasis == [] and rp.caption_preset == "documentary"


# ---------- v1.3 graphics theming + provenance ----------

def test_style_card_themes_graphics_but_the_property_palette_wins():
    from studio.art.library import get_style
    from studio.art.theme import contrast, theme_for
    from studio.schemas.channel import Palette, Typography
    ink = get_style("editorial-ink")
    own = BIBLE.model_copy(update={"palette": Palette(accent="#3355FF")})
    p, t, g = theme_for(own, ink)
    assert p == own.palette and g.line_weight == ink.graphics.line_weight  # the property's own palette is its identity
    fresh = BIBLE.model_copy(update={"palette": Palette(), "typography": Typography()})
    p2, t2, _ = theme_for(fresh, ink)
    assert p2.accent == ink.graphics.accent and t2.heading == ink.typography.heading
    assert contrast(p2.background, p2.text) >= 7  # the chosen ground reads under the card's text colour
    assert theme_for(BIBLE, None)[2].corner_radius == 6.0


def test_graphic_provenance_is_inferred_and_unsourced_data_is_flagged_with_a_repair():
    from studio.agents.final_qc import check_graphic_provenance
    from studio.schemas.shotlist import Graphic, Provenance
    big = lambda src: Graphic(component="big_number", props={"value": 7, "label": "billion", **({"source": src} if src else {})})  # noqa: E731
    assert big("Delta 10-K, 2024").provenance == Provenance.sourced
    assert big(None).provenance == Provenance.unsourced
    assert big("Company statement; verify").provenance == Provenance.unsourced
    assert big("Illustrative").provenance == Provenance.illustrative
    assert Graphic(component="headline", props={"headline": "Airline borrows", "publication": "Daily"}).provenance \
        == Provenance.recreated
    assert Graphic(component="title_card", props={"title": "Chapter 1"}).provenance is None
    al = _alignment()
    sl = _shotlist(al)  # b1's big_number has no source
    issues = check_graphic_provenance(sl)
    assert [(i.beat_id, i.severity.value) for i in issues] == [("b1", "major")]
    assert issues[0].at_seconds == round(sl.beats[1].start, 2) and "props.source" in issues[0].repair


def test_render_plan_carries_graphics_treatment_and_overlay_provenance(conn, tmp_path):
    from studio.art.library import get_style
    al = _alignment()
    sl = _shotlist(al)
    ledger = RightsLedger(conn)
    plan = route(sl, budget_usd=5, still_usd=0.0, i2v_usd_per_s=0, i2v_available=False)
    ctx = AssetContext(video_id="v1", shotlist=sl, bible=BIBLE, workdir=tmp_path / "w", images=PlaceholderImageProvider(),
                       video=None, ledger=ledger, costs=CostLog(conn), libraries=[])
    filled = produce_assets(ctx, plan, JobQueue(conn))
    mixwav = tmp_path / "m.wav"
    write_wav(mixwav, np.zeros(48000, dtype=np.float32))
    rp = build_plan(filled, al, BIBLE, ledger, mixed_audio=mixwav, public_dir=tmp_path / "pub",
                    style=get_style("minimal-figure"))
    assert rp.graphics.line_weight == get_style("minimal-figure").graphics.line_weight
    assert rp.beats[1].graphic["provenance"] == "unsourced"


def test_graphic_figures_check_flags_numbers_the_dossier_did_not_verify():
    from studio.agents.final_qc import check_graphic_figures
    sl = _shotlist(_alignment())  # b1 shows a big_number of 7 (billion)
    assert check_graphic_figures(sl, ["$7 billion"]) == []
    issues = check_graphic_figures(sl, ["$22 billion"])
    assert [(i.check, i.beat_id, i.severity.value) for i in issues] == [("graphic_figures", "b1", "major")]
