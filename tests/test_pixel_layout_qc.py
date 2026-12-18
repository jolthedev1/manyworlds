"""Pixel checks (D1, D3, M1, V3, T4 pixels), the layout-sidecar type checks (T1-T3), the D2 stage-chart rules and
the vision context, on synthetic frames, plans and sidecars."""
from __future__ import annotations

import numpy as np

from studio.editorial.layout_qc import beat_findings, is_figure, layout_findings, settled_frame
from studio.editorial.pixel_qc import (Samples, change_events, darkspace, diagram_repeat, monotony, occupancy,
                                       palette_pixels, static_holds)
from studio.editorial.variety import load_rules, shots

FPS = 30
R = load_rules()
P = R["pixels"]
NAVY = np.array([0x0E, 0x15, 0x20], np.uint8)
H, W = 108, 192


def _b(bid, start, dur, comp=None, props=None, kind=None, **kw):
    b = {"id": bid, "start_frame": int(start * FPS), "duration_frames": int(dur * FPS),
         "kind": kind or ("graphic" if comp else "video"), "camera": {"move": kw.pop("camera", "static")},
         "graphic": {"component": comp, "props": props or {}} if comp else None, "sync": kw.pop("sync", []),
         "transition_in": "hard_cut"}
    b.update(kw)
    return b


def _plan(beats, **kw):
    end = max(b["start_frame"] + b["duration_frames"] for b in beats)
    return {"fps": FPS, "width": 1920, "height": 1080, "duration_frames": end, "beats": beats,
            "stage": {"base": "#0E1520", "accent": "#D9822B", "secondary": "#EDE3CF"}, **kw}


def _navy(n):
    rng = np.random.default_rng(0)
    f = np.broadcast_to(NAVY, (n, H, W, 3)).astype(np.int16)
    f = f + rng.integers(-3, 4, f.shape)  # grain
    return np.clip(f, 0, 255).astype(np.uint8)


def _box(frames, sl, y0, y1, x0, x1, colour=(237, 227, 207)):
    frames[sl, y0:y1, x0:x1] = colour
    return frames


def _samples(seconds, fps=4):
    return Samples(_navy(int(seconds * fps)), float(fps))


# ------------------------------------------------------------------------------------------------- D1

def test_occupancy_excludes_caption_and_chrome_bands():
    f = _navy(2)
    _box(f, 0, 30, 60, 40, 150)                   # content in the picture area
    _box(f, 1, 95, 108, 0, 192)                   # caption band only
    ink, box = occupancy(f, "#0E1520", P)
    assert 0.2 < ink[0] < 0.3 and ink[1] < 0.01 and box[1] == 0.0  # 30x110 of the 76x192 picture area


def test_darkspace_flags_sparse_graphics_and_a_sparse_cut():
    plan = _plan([_b("sparse", 0, 4, "hero_number", {"text": "THE CLOCK"}), _b("full", 4, 4, "hero_number", {"value": 3})])
    smp = _samples(8)
    _box(smp.frames, slice(0, 16), 45, 55, 80, 110)                        # a small word: ~3%
    _box(smp.frames, slice(16, 32), 10, 85, 0, 192, (162, 79, 16))         # the accent field
    S = shots(plan)
    ink, box = occupancy(smp.frames, "#0E1520", P)
    found = darkspace(plan, smp, ink, box, S, R)
    assert [f.beat for f in found if f.beat] == ["sparse"]
    stamp = _plan([_b("stamp", 0, 1.5, "title_card", {"title": "Act 2"}), _b("v", 1.5, 6.5, kind="video")])
    assert not [f for f in darkspace(stamp, smp, ink, box, shots(stamp), R) if f.beat == "stamp"]
    smp2 = _samples(8)
    ink2, box2 = occupancy(smp2.frames, "#0E1520", P)
    cut = [f for f in darkspace(plan, smp2, ink2, box2, S, R) if not f.beat]
    assert cut and cut[0].data["share_low"] == 1.0


# ------------------------------------------------------------------------------------------------- D3

def _with_drift_and_motes(f):
    rng = np.random.default_rng(1)
    for i in range(len(f)):  # dust motes: a few bright specks (1 px at 192 wide) that move every sample
        for _ in range(8):
            y, x = rng.integers(10, 80), rng.integers(0, 190)
            f[i, y, x] = 220
    return f


def test_change_events_ignore_grain_and_dust_but_see_a_build():
    smp = _samples(5)
    _box(smp.frames, slice(None), 30, 50, 20, 100)
    _with_drift_and_motes(smp.frames)
    assert not change_events(smp.frames, P).any()
    _box(smp.frames, slice(10, None), 30, 50, 120, 170, (162, 79, 16))   # a highlight sweeps in at 2.5 s
    ev = change_events(smp.frames, P)
    assert ev[9] and ev.sum() == 1


def test_static_hold_and_diagram_cadence():
    plan = _plan([_b("card", 0, 8, "hero_number", {"value": 3}),
                  _b("pipe", 8, 10, "money_pipe", {"state": "S1"}),
                  _b("pipe2", 18, 10, "money_pipe", {"state": "S2", "from_state": "S1"})])
    smp = _samples(28)
    _box(smp.frames, slice(None), 30, 50, 40, 150)
    for k in range(18 * 4, 28 * 4, 12):   # pipe2 changes every 3 s
        _box(smp.frames, slice(k, None), 60, 75, (k // 12) * 12 % 180, (k // 12) * 12 % 180 + 10, (237, 227, 207))
    found = static_holds(plan, smp, change_events(smp.frames, P), shots(plan), R)
    assert {(f.beat, f.check) for f in found} == {("card", "static_hold"), ("pipe", "change_cadence")}


# ------------------------------------------------------------------------------------------------- M1

def test_monotony_window_needs_few_looks_flat_luma_and_no_footage():
    plan = _plan([_b("a", 0, 30, "doc_quote", {"text": "x"}), _b("b", 30, 30, "doc_quote", {"text": "y"})])
    smp = _samples(60)
    _box(smp.frames, slice(None), 30, 60, 30, 120)
    for k in range(120, 240, 8):          # the second window cycles through bright full-frame looks
        smp.frames[k:k + 8] = (k * 7 % 255, 90, 200 - k % 150)
    found = monotony(plan, smp, shots(plan), R)
    assert [round(f.at) for f in found] == [0]
    footage = _plan([_b("a", 0, 30, kind="video", credit="c"), _b("b", 30, 30, "doc_quote", {"text": "y"})])
    assert not monotony(footage, smp, shots(footage), R)


# ------------------------------------------------------------------------------------------------- V3

def test_diagram_no_change_compares_settled_frames():
    beats = [_b("p1", 0, 4, "money_pipe", {"state": "S1"}), _b("doc", 4, 4, "doc_quote", {"text": "x"}),
             _b("p2", 8, 4, "money_pipe", {"state": "S1"}), _b("p3", 12, 4, "money_pipe", {"state": "S2"})]
    plan = _plan(beats)
    smp = _samples(16)
    _box(smp.frames, slice(None), 20, 70, 20, 170)
    _box(smp.frames, slice(4 * 4, 8 * 4), 0, 108, 0, 192, (200, 190, 170))   # the doc in between
    _box(smp.frames, slice(12 * 4, None), 30, 60, 60, 120, (162, 79, 16))  # p3 changes visibly
    found = diagram_repeat(plan, smp, shots(plan), R)
    assert [(f.beat, f.severity) for f in found] == [("p2", "major")]


# ------------------------------------------------------------------------------------------------- T4 px

def test_palette_pixels_catch_a_second_orange():
    beats = [_b(f"h{i}", i * 2, 2, "hero_number", {"value": i}) for i in range(4)]
    plan = _plan(beats)
    smp = _samples(8)
    _box(smp.frames, slice(None), 20, 60, 20, 170, (217, 130, 43))      # the stage accent: fine
    allowed = ["#0E1520", "#D9822B", "#EDE3CF", "#A24F10", "#8E98A5"]
    assert not palette_pixels(plan, smp, shots(plan), allowed)
    _box(smp.frames, slice(None), 90, 100, 60, 90, (224, 83, 47))       # vermilion caption word
    f = palette_pixels(plan, smp, shots(plan), allowed)
    assert f and f[0].severity == "major" and 35 < f[0].data["hue"] < 50


# --------------------------------------------------------------------------------------------- T1-T3

def _t(text, x, y, w, h, px, role="graphic"):
    return {"text": text, "x": x, "y": y, "w": w, "h": h, "px": px, "opacity": 1, "role": role, "family": "DM Sans",
            "weight": "700"}


CAPTION = [_t("the program fell", 700, 906, 500, 68, 52, "caption")]


def test_is_figure():
    assert is_figure("$21.9B") and is_figure("-97%") and is_figure("1.9×") and is_figure("2¢")
    assert not is_figure("June 2020") and not is_figure("MileagePlus investor presentation, June 2020")


def test_type_floor_uses_the_narration_to_find_words_that_matter():
    beat = _b("pipe", 0, 6, "money_pipe", {})
    texts = [_t("CHASE", 400, 500, 120, 40, 24), _t("2¢", 800, 380, 40, 35, 31), _t("HOW ONE SWIPE PAYS", 1500, 90, 300, 30, 22),
             _t("MILEAGEPLUS", 850, 640, 280, 45, 40)]
    words = [("chase", 1.0, 1.3), ("buys", 1.3, 1.5), ("miles", 1.5, 1.8)]
    found = beat_findings(beat, texts, 120, fps=FPS, height=1080, words=words)
    major = [f for f in found if f.check == "type_floor" and f.severity == "major"]
    minor = [f for f in found if f.check == "type_floor" and f.severity == "minor"]
    assert major and "CHASE" in major[0].detail and "2¢" in major[0].detail
    assert minor and "HOW ONE SWIPE" in minor[0].detail
    # measured at 720p: px scale up to 1080p (16 px at 720 = 24 px at 1080 -> still under 32)
    small720 = beat_findings(beat, [_t("CHASE", 0, 0, 80, 26, 16)], 120, fps=FPS, height=720, words=words)
    assert small720 and small720[0].data["smallest_px"] == 24.0


def test_caption_collision_and_hierarchy():
    beat = _b("doc", 0, 6, "doc_quote", {})
    under = [_t("Cayman Co.", 760, 920, 200, 40, 40), _t("Big quote line", 170, 265, 900, 63, 47)]
    found = beat_findings(beat, under + CAPTION, 120, fps=FPS, height=1080)
    checks = {f.check: f for f in found}
    assert checks["caption_collision"].severity == "major" and "Cayman" in checks["caption_collision"].detail
    assert checks["type_hierarchy"].severity == "major"   # 47 px quote under a 52 px caption
    near = beat_findings(beat, [_t("Lenders", 760, 860, 200, 30, 90)] + CAPTION, 120, fps=FPS, height=1080)
    assert [f.severity for f in near if f.check == "caption_collision"] == ["minor"]
    clean = beat_findings(beat, [_t("$21.9B", 500, 200, 800, 300, 200)] + CAPTION, 120, fps=FPS, height=1080)
    assert not [f for f in clean if f.check in ("caption_collision", "type_hierarchy")]


def test_layout_findings_pick_the_beat_of_each_probe_frame():
    plan = _plan([_b("a", 0, 4, "hero_number", {"value": 1}), _b("b", 4, 4, "hero_number", {"value": 2})])
    side = {"height": 1080, "frames": {str(settled_frame(plan["beats"][1], FPS)): [_t("$2", 0, 0, 40, 30, 30)]},
            "errors": {"12": "the probe logged nothing"}}
    found = layout_findings(plan, side)
    assert [f.beat for f in found if f.check == "type_floor"] == ["b"]
    assert [f.check for f in found if f.check == "layout_probe"]


def test_settled_frame_is_after_the_last_sync():
    b = _b("x", 10, 6, "doc_quote", {}, sync=[{"frame": 120, "event": "highlight"}])
    assert settled_frame(b, FPS) == 300 + 135


# --------------------------------------------------------------------------------------------- D2

def test_stage_versus_chart_fill_and_sliver():
    from studio.editorial.cut_qc import graphic_layout_findings
    beat = _b("s64", 0, 4, "bar_chart", {"bars": [{"label": "a", "value": -78}, {"label": "b", "value": -5}]})
    m = {"body_share": 0.65, "hero_px": 0, "hero_ink_px": 300, "min_text_px": 0, "min_chrome_px": 0, "small_text": [],
         "bars": [(378, 344, 364, 338), (1214, 344, 366, 24)], "scale": 1.0}
    checks = {(f.check, f.severity) for f in graphic_layout_findings(beat, m, 1.0)}
    assert ("graphic_fill", "major") in checks and ("skinny_bars", "major") in checks
    m["bars"] = [(136, 336, 1660, 178), (140, 634, 1444, 172)]   # s76: a proper horizontal versus
    assert graphic_layout_findings(beat, m, 1.0) == []


def test_find_bars_ignores_frame_edge_strips():
    from studio.editorial.cut_qc import find_bars
    img = np.full((540, 960, 3), (32, 21, 14), np.uint8)
    img[:, 949:] = 120                      # a vignette band at the edge
    img[150:230, 60:800] = (43, 130, 217)   # a real bar
    m = (np.abs(img.astype(int) - (32, 21, 14)).sum(-1) > 40).astype(np.uint8)
    bars = find_bars(img, m, 2.0)
    assert len(bars) == 1 and abs(bars[0][0] - 60) <= 2 and bars[0][2] >= 730


# --------------------------------------------------------------------------------------------- vision context

def test_vision_prompt_carries_provenance_and_component_meaning():
    from studio.editorial.vision_qc import SYSTEM, describe, vision_findings
    real = describe(_b("s81", 0, 4, kind="video", credit="US Navy / public domain"), {"src": "midway.mp4"})
    assert "PROVENANCE REAL" in real and "not generation artefacts" in real
    doc = describe(_b("s10", 0, 4, "doc_quote", {"text": "x", "highlight": "x"}), None)
    assert "NOT meant to be read" in doc and "PROVENANCE CODED" in doc
    assert "PROVENANCE GENERATED" in describe(_b("s31", 0, 4, "illustration_plate", {"src": "p.jpg"}), None)
    assert "slop_signs are for GENERATED pictures only" in SYSTEM
    review = {"relevance": 8, "contradiction": "", "contradicts": False, "legibility": 8, "aesthetic": 8,
              "slop_signs": ["film grain"], "issues": [], "fix": "x"}
    assert vision_findings({"s81": {"review": review, "t": 0, "line": "", "provenance": "real"}}) == []
    assert vision_findings({"s31": {"review": review, "t": 0, "line": "", "provenance": "generated"}})[0].check == "vision_slop"


def test_sequence_pass_findings_and_sheet(tmp_path, monkeypatch):
    from studio.editorial import vision_qc
    calls = []

    class Fake:
        def structured(self, **kw):
            calls.append(kw)
            return vision_qc.SequenceReview(distinct_looks=2, slideshow_risk=8, repeats=["3: same doc layout as 1"],
                                            monotony="three doc quotes and the pipe", fix="cut to footage at 0:20")

    monkeypatch.setattr(vision_qc, "window_sheet", lambda plan, video, a, b, root: tmp_path / f"w{a}.jpg")
    for a in (0, 60):
        (tmp_path / f"w{a}.jpg").write_bytes(b"jpg" + bytes([a]))
    plan = {"fps": FPS, "duration_frames": 100 * FPS, "beats": [], "video_id": "t"}
    w = vision_qc.review_windows(plan, tmp_path / "v.mp4", [], root=tmp_path, llm=Fake())
    assert sorted(w) == [0, 60] and len(calls) == 2 and calls[0]["agent"] == "qc.vision.sequence"
    again = vision_qc.review_windows(plan, tmp_path / "v.mp4", [], root=tmp_path, llm=Fake())
    assert all(r["cached"] for r in again.values()) and len(calls) == 2
    f = vision_qc.sequence_findings(w)
    assert [x.severity for x in f] == ["major", "major"] and "slideshow risk 8/10" in f[0].detail
