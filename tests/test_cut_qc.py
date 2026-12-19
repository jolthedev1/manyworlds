import numpy as np

from studio.editorial.cut_qc import content_score, ghosting, short_shots, silent_tail


def test_blank_page_scores_low_and_a_diagram_scores_high():
    blank = np.full((270, 480, 3), 220, np.uint8)
    blank[20:40, 20:200] = 40                     # a title and nothing else
    chart = blank.copy()
    for k in range(8):
        chart[80 + 20 * k:90 + 20 * k, 40:40 + 50 * k] = 60
    chart[60:260:4, 300:460] = 30
    assert content_score(blank) < 0.018 < content_score(chart)


def test_short_shots_flag_only_kinds_with_a_reading_time():
    f = short_shots([("y1981", "graphic", 1.8), ("notplane", "wan", 0.9), ("swept", "evidence", 6.0)])
    assert [x.detail.split()[0] for x in f] == ["y1981"]


def test_a_declared_punch_may_be_brief_but_not_a_flash():
    f = short_shots([("number", "punch", 1.6), ("flash", "punch", 0.6)])
    assert [x.detail.split()[0] for x in f] == ["flash"]


def test_silent_tail_is_caught_and_music_tail_passes():
    r = 8000
    vo = np.concatenate([0.3 * np.sin(np.arange(3 * r)), np.zeros(4 * r)]).astype(np.float32)
    assert silent_tail(vo, r)
    vo[-4 * r:] = 0.05 * np.sin(np.arange(4 * r))
    assert not silent_tail(vo, r)


def test_blended_slow_motion_reads_as_ghosting_and_native_motion_does_not():
    rng = np.random.default_rng(0)
    keys = [rng.integers(0, 255, (60, 80)).astype(np.float32) for _ in range(6)]
    blended = []
    for a, b in zip(keys, keys[1:]):
        blended += [a, (a + b) / 2]
    native = keys
    assert ghosting(blended) > 0.3
    assert ghosting(native) < 0.1


def test_number_props_accept_pop_counting():
    from studio.schemas.graphics import BarChartProps, BigNumberProps
    assert BigNumberProps.model_validate({"value": 21.9, "label": "x", "count": "pop"}).count == "pop"
    assert BarChartProps.model_validate({"bars": [{"label": "a", "value": 1}], "count": "pop"}).count == "pop"


# ---------------------------------------------------------------- second round (owner's v6 review)

from studio.editorial.cut_qc import (Finding, align_captions, asset_reuse, bar_geometry, blank_entry,  # noqa: E402
                                     caption_burn, caption_timing, document_hold, graphic_layout_findings,
                                     layout_metrics, motion_artifacts, number_matches, number_plan, number_sync,
                                     props_numbers, screen_numbers, script_vs_words, spoken_numbers, visual_reuse)


def _beat(i, start, dur, **kw):
    return {"id": i, "start_frame": start, "duration_frames": dur, "kind": kw.pop("kind", "video"), **kw}


def test_asset_reuse_traces_rendered_clips_to_their_source_and_honours_callbacks():
    beats = [_beat("notplane", 0, 30, src="v/notplane.mp4"), _beat("vault", 30, 60, src="v/vault.mp4"),
             _beat("flying", 90, 60, src="v/flying.mp4"), _beat("themiles", 150, 30, src="v/themiles.mp4")]
    side = {"notplane": {"kind": "wan", "src": "takeoff"}, "flying": {"kind": "wan", "src": "takeoff"},
            "vault": {"kind": "wan", "src": "vault"}, "themiles": {"kind": "wan", "src": "vault", "offset": 1.2}}
    f = asset_reuse(beats, side, 30)
    assert sorted(x.beat for x in f) == ["flying", "themiles"]
    assert all(x.check == "asset_reuse" and x.severity == "major" for x in f)
    assert [x.beat for x in asset_reuse(beats, side, 30, callbacks={"flying"})] == ["themiles"]


def test_asset_reuse_catches_a_repeated_graphic_but_not_two_cards_of_one_component():
    g = lambda title, v: {"component": "bar_chart", "props": {"title": title, "bars": [{"label": "a", "value": v}]}}
    beats = [_beat("a", 0, 60, kind="graphic", graphic=g("Revenue", 1)), _beat("b", 60, 60, kind="graphic", graphic=g("Debt", 2)),
             _beat("c", 120, 60, kind="graphic", graphic=g("Revenue", 1))]
    assert [x.beat for x in asset_reuse(beats, {}, 30)] == ["c"]


def test_visual_reuse_flags_near_identical_frame_hashes_only():
    thumbs = {"a": [0b1010_1100 << 20], "b": [(0b1010_1100 << 20) ^ 0b11], "c": [~(0b1010_1100 << 20) & (2**64 - 1)]}
    f = visual_reuse(thumbs, {"a": 0, "b": 5, "c": 9})
    assert [(x.beat, x.data["beats"]) for x in f] == [("b", ["a", "b"])]


WORDS = [("In", 0.2, 0.4), ("June", 0.4, 0.7), ("twenty", 0.7, 0.9), ("twenty", 0.9, 1.2), ("United", 1.4, 1.8),
         ("put", 1.8, 2.0), ("a", 2.0, 2.1), ("price", 2.1, 2.5), ("on", 2.5, 2.7), ("it", 2.7, 3.0),
         ("About", 4.0, 4.3), ("twenty", 4.3, 4.6), ("two", 4.6, 4.8), ("billion", 4.8, 5.2), ("dollars", 5.2, 5.6)]


def _cap(a, b, text, fps=30):
    return {"start_frame": int(a * fps), "end_frame": int(b * fps), "text": text}


def test_captions_align_through_numbers_written_as_digits():
    caps = [_cap(0.2, 1.3, "In June 2020,"), _cap(1.4, 3.0, "United put a price on it."), _cap(4.0, 5.6, "About $22 billion.")]
    al = align_captions(caps, WORDS, 30)
    assert [(round(a, 1), round(b, 1)) for _, a, b in al] == [(0.2, 1.2), (1.4, 3.0), (4.0, 5.6)]
    assert caption_timing(caps, WORDS, 30) == []


def test_caption_timing_flags_drift_and_uncaptioned_speech():
    shifted = [_cap(0.2, 1.3, "In June 2020,"), _cap(0.9, 2.4, "United put a price on it.")]  # early, leaves early
    f = caption_timing(shifted, WORDS, 30)
    checks = {x.check for x in f}
    assert "caption_sync" in checks and "caption_gap" in checks  # "About twenty two billion dollars" uncaptioned
    gap = next(x for x in f if x.check == "caption_gap")
    assert 2.4 <= gap.at <= 4.1 and "has no caption" in gap.detail
    assert caption_timing([], WORDS, 30)[0].severity == "critical"


def test_caption_burn_needs_captions_readable_in_the_lower_third():
    samples = [(1.0, "In June 2020,", ""), (3.0, "United put a price on it.", "MILEAGEPLUS 8-K"),
               (5.0, "About $22 billion.", "About $22 billion.")]
    f = caption_burn(False, samples)
    assert f and f[0].severity == "critical" and "1 of 3" in f[0].detail and "burn_in_captions is false" in f[0].detail
    ok = [(t, c, c.upper()) for t, c, _ in samples]
    assert caption_burn(True, ok) == []


def test_spoken_numbers_reads_money_percents_halves_and_years():
    words = [(w, i * 0.3, i * 0.3 + 0.25) for i, w in enumerate(
        "about twenty two billion dollars and eleven and a half billion . ninety-seven percent in nineteen eighty one "
        "and two thousand eight then five point three billion dollars one mile in seven".split())]
    got = [(n.value, n.unit, n.year) for n in spoken_numbers(words)]
    assert (22e9, "$", False) in got and (11.5e9, "", False) in got and (97, "%", False) in got
    assert (1981, "", True) in got and (2008, "", True) in got and (5.3e9, "$", False) in got
    assert (1, "", False) in got and (7, "", False) in got


def test_screen_and_prop_numbers_ignore_dates_and_inherit_chart_suffixes():
    assert (21.9e9, 21.9) in screen_numbers("$21.9B") and (97.0, 97.0) in screen_numbers("~97%")
    assert all(v != 26 for v, _ in screen_numbers("United 8-K, June 26, 2020"))
    pn = props_numbers({"title": "Debt", "value_suffix": "B", "bars": [{"label": "AA", "value": 10.0}],
                        "source": "8-K, June 26, 2020"})
    assert (10e9, 10.0) in pn and all(v != 26 for v, _ in pn)
    ten = spoken_numbers([("American", 0, 0.3), ("ten", 0.3, 0.6)])[-1]
    assert number_matches(ten, pn)
    twenty_two = spoken_numbers([(w, i, i + 1) for i, w in enumerate("twenty two billion dollars".split())])[0]
    assert number_matches(twenty_two, [(21.9e9, 21.9)]) and not number_matches(twenty_two, [(11.5e9, 11.5)])


def test_number_sync_wants_the_number_on_screen_when_it_is_said():
    fps = 30
    beats = [_beat("doc", 0, 120), _beat("card", 120, 90, kind="graphic",
                                         graphic={"component": "big_number", "props": {"value": 22, "suffix": "B"}})]
    early = spoken_numbers([("about", 2.0, 2.2), ("twenty", 2.2, 2.4), ("two", 2.4, 2.6), ("billion", 2.6, 3.0)])
    pairs = number_plan(early, beats, fps)
    f = number_sync(pairs, fps, {})
    assert f and "before card shows it" in f[0].detail
    onc = spoken_numbers([("about", 4.2, 4.4), ("twenty", 4.4, 4.6), ("two", 4.6, 4.8), ("billion", 4.8, 5.0)])
    pairs = number_plan(onc, beats, fps)
    sp = pairs[0][0]
    assert number_sync(pairs, fps, {("card", sp.start): 0.15}) == []
    late = number_sync(pairs, fps, {("card", sp.start): 2.0})
    assert late and late[0].severity == "major" and "readable 2.0s after" in late[0].detail
    assert "never reads" in number_sync(pairs, fps, {("card", sp.start): None})[0].detail


def _paper(h=1080, w=1920):
    yy, xx = np.mgrid[0:h, 0:w]
    vign = 1 - 0.25 * (((xx / w - .5) ** 2 + (yy / h - .5) ** 2) * 2)
    img = np.empty((h, w, 3), np.uint8)
    for c, v in enumerate((201, 223, 233)):  # BGR of #E9DFC9
        img[..., c] = (v * vign).astype(np.uint8)
    return img


def test_layout_metrics_measure_body_fill_bars_and_text():
    sparse = _paper()
    sparse[60:100, 90:600] = 40                       # title (chrome)
    sparse[1000:1015, 90:500] = 90                    # source line (chrome)
    for k in range(3):                                # three skinny bars
        sparse[420 + 200 * k:470 + 200 * k, 400:900 + 150 * k] = (40, 130, 217)
    lines = [("Title", (90, 60, 510, 40)), ("SOURCE", (90, 1000, 410, 15)), ("label", (200, 430, 150, 24))]
    m = layout_metrics(sparse, lines)
    assert m["min_text_px"] == 24 and len(m["bars"]) == 3
    geo = bar_geometry(m["bars"])
    assert geo["orientation"] == "horizontal" and geo["ratio"] < 0.4
    beat = {"id": "rivals", "graphic": {"component": "bar_chart", "props": {"bars": [{}, {}, {}]}}}
    checks = {f.check for f in graphic_layout_findings(beat, m, 10.0)}
    assert {"skinny_bars", "legibility"} <= checks

    strip = _paper()
    strip[60:100, 90:600] = 40
    strip[500:560, 100:1800] = 60                     # a thin timeline strip across the middle
    beat = {"id": "y1981", "graphic": {"component": "timeline", "props": {}}}
    f = graphic_layout_findings(beat, layout_metrics(strip, [("Title", (90, 60, 510, 40))]), 5.0)
    assert [x.check for x in f] == ["graphic_fill"]

    full = _paper()
    full[60:100, 90:600] = 40
    for k in range(3):                                # fat bars filling the frame
        full[250 + 250 * k:430 + 250 * k, 300:1200 + 200 * k] = (40, 130, 217)
    beat = {"id": "ok", "graphic": {"component": "bar_chart", "props": {"bars": [{}, {}, {}]}}}
    assert graphic_layout_findings(beat, layout_metrics(full, [("Title", (90, 60, 510, 40))]), 1.0) == []


def test_blank_entry_flags_cards_that_start_empty():
    slow = [(0.0, 0.0), (0.1, 0.0), (0.3, 0.002), (0.5, 0.004), (1.0, 0.01), (1.5, 0.03)]
    f = blank_entry("sales", slow, 0.05, 59.0)
    assert f and f[0].severity == "major" and f[0].data["t_half"] == 1.5
    pop = [(0.0, 0.0), (0.1, 0.04), (0.3, 0.05), (0.5, 0.05)]
    assert blank_entry("number", pop, 0.05, 6.7) == []


def test_blank_cut_flags_a_card_that_cuts_in_on_an_empty_field():
    """Salad-oil film: 57 Spotlight type cards faded their words up from opacity 0, so every cut showed a bare
    colour field; blank_entry (0.5 s) passed them all. Series below are measured ink shares from that film."""
    from studio.editorial.cut_qc import blank_cut, blank_cut_summary
    spot = [(0.0, 0.0002), (0.1, 0.0517), (0.2, 0.0787), (0.3, 0.1372), (0.4, 0.1385), (0.5, 0.1386)]   # u012
    f = blank_cut("u012", spot, 0.1386, 60.6)
    assert f and f[0].check == "blank_cut" and f[0].severity == "minor" and f[0].data["first"] < 0.01
    # a card drawn on the cut frame (the fixed type card / a popped number) passes
    drawn = [(0.0, 0.11), (0.1, 0.12), (0.2, 0.13), (0.5, 0.1386)]
    assert blank_cut("fixed", drawn, 0.1386, 60.6) == []
    # one empty frame before a photo that is full 0.1 s later is still a blank cut (a flash): salad_back u037's cut
    # frame, decoded exactly, is the bare navy stage (the photo faded up from 0), not a decoder artefact
    flash = blank_cut("photo", [(0.0, 0.0001), (0.1, 0.276), (0.5, 0.30)], 0.30, 181.7)
    assert flash and flash[0].data["one_frame"] is True
    # a slow card is blank_entry's, a plain empty field has nothing to compare against
    assert blank_cut("empty", [(0.0, 0.0), (0.1, 0.0)], 0.002, 1.0) == []
    # five or more from one component fold into one major finding that names it
    many = [blank_cut(f"u{i:03d}", spot, 0.1386, float(i))[0] for i in range(6)]
    one = blank_cut("m1", spot, 0.1386, 99.0)
    out = blank_cut_summary(many + one, {**{f"u{i:03d}": "hero_number" for i in range(6)}, "m1": "macro_insert"})
    assert [(x.severity, x.data.get("component")) for x in out] == [("major", "hero_number"), ("minor", None)]


def test_document_hold_needs_a_still_stretch_after_the_highlight():
    fps = 30
    moving = np.full(150, 6.0)
    moving[100:130] = 0.2                             # a 1 s pause only
    f = document_hold("swept", moving, fps, 120.0)
    assert f and f[0].data["still_s"] < 1.5
    held = np.full(150, 6.0)
    held[60:120] = 0.3
    held[90] = 3.0                                    # a one-frame blip does not break the hold
    assert document_hold("swept", held, fps, 120.0) == []
    assert document_hold("swept", held, fps, 120.0, after=3.0)  # the hold is before the highlight


def test_motion_artifacts_catch_a_mid_clip_jump_and_pass_a_smooth_pan():
    rng = np.random.default_rng(1)
    base = (rng.random((180, 420)) * 255).astype(np.uint8)
    import cv2
    base = cv2.GaussianBlur(base, (0, 0), 3)
    pan = np.stack([base[:, i:i + 320] for i in range(0, 80)])
    d = np.abs(np.diff(pan.astype(np.int16), axis=0)).mean((1, 2))
    assert [f for f in motion_artifacts("pan", pan, d, 30, 0.0) if "sudden" in f.detail] == []
    jump = pan.copy()
    jump[40:] = np.roll(pan[40:], 90, axis=2)[:, ::-1]  # the scene changes shape mid-clip
    d = np.abs(np.diff(jump.astype(np.int16), axis=0)).mean((1, 2))
    f = motion_artifacts("melt", jump, d, 30, 10.0)
    assert any("sudden" in x.detail for x in f)


def test_script_vs_words_reports_skipped_and_added_lines():
    words = [(w, i * 0.3, i * 0.3 + 0.2) for i, w in enumerate("united sold the trip then the banks showed up".split())]
    script = "United sold the trip. When the trips stopped, it borrowed. Then the banks showed up."
    f = script_vs_words(script, words)
    assert any(x.severity == "major" and "trips stopped" in x.detail for x in f)
    assert script_vs_words("United sold the trip. Then the banks showed up.", words) == []


def test_findings_keep_the_old_positional_shape():
    f = Finding("too_short", 1.0, "x", "y")
    assert (f.check, f.at, f.detail, f.fix, f.severity) == ("too_short", 1.0, "x", "y", "major")


# ---------------------------------------------------------------- rebuilt graphics kit (display type, thick bars)

def _hero_card(glyph_scale: float, thick: int):
    import cv2
    card = _paper()
    cv2.putText(card, "JUNE 2020", (860, 110), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (43, 130, 217), 2)
    cv2.putText(card, "$21.9B", (260, 640), cv2.FONT_HERSHEY_TRIPLEX, glyph_scale, (43, 130, 217), thick, cv2.LINE_AA)
    card[700:706, 880:1040] = (43, 130, 217)                                  # the accent rule
    cv2.putText(card, "own price for one piece", (620, 800), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (74, 52, 34), 3)
    return card


def test_big_number_display_numeral_counts_even_when_ocr_misses_it():
    card = _hero_card(14.0, 55)                       # glyphs ~370 px tall: display type, as the kit sets it
    lines = [("JUNE 2020", (860, 85, 170, 30)), ("own price for one piece", (620, 765, 560, 45))]
    m = layout_metrics(card, lines, component="big_number")
    assert m["hero_px"] < 100 and m["hero_ink_px"] > 300  # OCR saw only the label; the ink has the number
    beat = {"id": "price", "graphic": {"component": "big_number", "props": {}}}
    assert graphic_layout_findings(beat, m, 3.0) == []

    small = _hero_card(3.0, 8)                        # a number ~100 px tall is still too small
    m = layout_metrics(small, lines, component="big_number")
    f = graphic_layout_findings(beat, m, 3.0)
    assert [x.check for x in f] == ["graphic_fill"] and m["hero_ink_px"] < 160

    block = _paper()                                  # a solid panel is not a glyph
    block[200:800, 500:1400] = (43, 130, 217)
    assert layout_metrics(block, lines, component="big_number")["hero_ink_px"] == 0


def test_bar_geometry_reads_orientation_from_layout_not_bar_shape():
    # a vertical chart: one deep negative bar and one short one hanging below the same baseline
    geo = bar_geometry([(378, 348, 360, 450), (1206, 348, 362, 50)])
    assert geo["orientation"] == "vertical" and geo["thickness"] == 361 and geo["ratio"] > 0.4
    # diverging horizontal bars (negatives left of the axis, a positive right of it)
    geo = bar_geometry([(314, 324, 828, 92), (314, 508, 828, 92), (700, 692, 442, 92), (1138, 876, 492, 90)])
    assert geo["orientation"] == "horizontal" and geo["pitch"] == 184 and geo["ratio"] == 0.5


def _thick_bars(img, rows, track=True, value_inside=True):
    import cv2
    lines = []
    for i, (y, length, colour) in enumerate(rows):
        if track:
            img[y:y + 170, 140:1780] = (184, 210, 222)                        # the pale track behind the bar
        img[y:y + 170, 140:140 + length] = colour
        if value_inside:                                                     # a paper-coloured value inside it
            cv2.putText(img, "$21.9B", (140 + length - 470, y + 130), cv2.FONT_HERSHEY_TRIPLEX, 3.6, (201, 223, 233), 12)
            lines.append(("$21.9B", (140 + length - 470, y + 30, 440, 110)))
        cv2.putText(img, f"label {i}", (140, y - 20), cv2.FONT_HERSHEY_SIMPLEX, 1.3, (74, 52, 34), 3)
        lines.append((f"label {i}", (140, y - 60, 220, 45)))
    return lines


def test_comparison_and_bar_chart_find_thick_bars_with_values_set_inside():
    img = _paper()
    img[60:100, 90:600] = 40
    lines = [("Title", (90, 60, 510, 40))] + _thick_bars(img, [(250, 1640, (43, 130, 217)), (600, 870, (160, 164, 168))])
    m = layout_metrics(img, lines, component="comparison")
    assert len(m["bars"]) == 2
    assert all(160 <= h <= 180 and abs(x - 140) <= 4 for x, y, w, h in m["bars"])
    beat = {"id": "cmp", "graphic": {"component": "comparison", "props": {}}}
    assert not [f for f in graphic_layout_findings(beat, m, 2.0) if f.check == "skinny_bars"]
    beat = {"id": "two", "graphic": {"component": "bar_chart", "props": {"bars": [{}, {}]}}}
    assert graphic_layout_findings(beat, m, 2.0) == []


def test_vertical_bars_below_a_baseline_are_found_and_skinny_ones_flagged():
    def chart(width):
        img = _paper()
        img[60:100, 90:600] = 40
        img[414:417, 120:1800] = 90                                          # the zero baseline
        for i, v in enumerate([90, 100, -450, -80, 60]):                     # margins: two up, three down
            x = 210 + 332 * i
            y0, y1 = (415 - v, 415) if v > 0 else (415, 415 - v)
            img[y0:y1, x:x + width] = (43, 130, 217) if i == 2 else (160, 164, 168)
        return layout_metrics(img, [("Title", (90, 60, 510, 40))], component="bar_chart")

    beat = {"id": "margin", "graphic": {"component": "bar_chart", "props": {"bars": [{}] * 5}}}
    m = chart(200)
    geo = bar_geometry(m["bars"])
    assert len(m["bars"]) == 5 and geo["orientation"] == "vertical" and abs(geo["pitch"] - 332) <= 2
    assert graphic_layout_findings(beat, m, 4.0) == []
    m = chart(90)                                     # 90 px columns on a 332 px pitch: 27%
    f = graphic_layout_findings(beat, m, 4.0)
    assert len(m["bars"]) == 5 and [x.check for x in f] == ["skinny_bars"]


def test_spoken_numbers_join_and_after_hundred_or_thousand():
    """Was: 'eight thousand and forty-three' read as 8,000 (and 'forty-three' became the next card's label), so the
    salad-oil cut showed 8,000 and 10,200 contracts on screen where the narration said 8,043 and 10,273."""
    from studio.editorial.cut_qc import spoken_numbers

    def w(t):
        return [(x, i * .3, i * .3 + .2) for i, x in enumerate(t.split())]
    val = lambda t: [x.value for x in spoken_numbers(w(t))]  # noqa: E731
    assert val("eight thousand and forty-three contracts") == [8043]
    assert val("ten thousand two hundred and seventy-three of them") == [10273]
    assert val("two hundred and fifty") == [250]
    assert val("three thousand and two thousand") == [3000, 2000]   # two numbers stay two
    assert val("eleven and a half billion dollars") == [11.5e9]
    # the salad-oil headline: was read as 100 (a ledger card said '100') and then 36 million
    assert val("one hundred and thirty-six million dollars in receipts") == [136e6]
    assert val("one hundred and two hundred") == [100, 200]


def test_a_word_card_has_its_own_size_floor():
    """160 px is a lone number's floor; a two-line phrase card ("VALID AND / FORGED RECEIPTS") stands ~100-120 px
    and passes, while a one-line strip of ~75 px still fails."""
    from studio.editorial.cut_qc import HERO_WORD_MIN_PX, graphic_layout_findings
    word = {"id": "u095", "graphic": {"component": "hero_number", "props": {"text": "VALID AND FORGED RECEIPTS"}}}
    num = {"id": "u096", "graphic": {"component": "hero_number", "props": {"value": 136000000}}}
    m = lambda px: {"hero_px": 0, "hero_ink_px": px, "body_share": 0.3, "min_text_px": 40}  # noqa: E731
    assert graphic_layout_findings(word, m(110), 1.0) == []
    assert [f.check for f in graphic_layout_findings(word, m(75), 1.0)] == ["graphic_fill"]
    assert [f.check for f in graphic_layout_findings(num, m(110), 1.0)] == ["graphic_fill"]
    assert HERO_WORD_MIN_PX < 160


def test_two_texture_photos_with_one_generic_caption_are_not_a_reuse():
    from studio.editorial.cut_qc import asset_reuse
    beats = [{"id": f"u{i}", "start_frame": i * 150, "graphic": {"component": "photo_prop",
              "props": {"title": "Newspapers", "src": src}}} for i, src in ((1, "a.jpg"), (2, "b.jpg"), (3, "a.jpg"))]
    f = asset_reuse(beats, {}, 30)
    assert [x.beat for x in f] == ["u3"]   # the same picture again is still a reuse


def test_a_bleed_figure_on_a_gradient_field_is_measured_at_its_height():
    """salad_back u061: a spot_bleed '$40M' covers ~35% of an orange gradient field. The background fit used to start
    from every pixel, drift to the figure's cream, and call the whole lower half one ink blob (read as 48 px)."""
    import cv2

    from studio.editorial.cut_qc import layout_metrics
    h, w = 1080, 1920
    yy = np.mgrid[0:h, 0:w][0] / h
    img = np.empty((h, w, 3), np.uint8)
    for c, (a, b) in enumerate(((40, 25), (120, 90), (215, 190))):   # BGR orange, darker towards the bottom
        img[..., c] = (a + (b - a) * yy).astype(np.uint8)
    for k in range(4):                                  # four heavy 'O' glyphs bleeding off the bottom: 37% of the frame
        cv2.ellipse(img, (240 + 480 * k, 880), (240, 360), 0, 0, 360, (235, 245, 250), 200)
    m = layout_metrics(img, [], component="hero_number")
    assert m["hero_ink_px"] > 600                       # the old fit read 0 here (one solid blob, skipped as a panel)


def test_chart_bars_drop_a_title_glyph_and_keep_a_true_sliver():
    from studio.editorial.cut_qc import chart_bars
    title_m, big, half = (276, 116, 72, 58), (104, 330, 1728, 180), (106, 638, 822, 180)
    assert chart_bars([title_m, big, half]) == [big, half]           # salad_back u106: the M of '$39M' is not a bar
    sliver = (106, 900, 60, 180)
    assert sliver in chart_bars([big, sliver])                      # a short bar of the same thickness stays
    cols = [(100, 800, 120, 40), (300, 300, 120, 540), (500, 600, 120, 240)]
    assert chart_bars(cols) == cols                                  # columns vary in height, not width


def test_empty_frame_needs_few_edges_and_little_strong_ink():
    from studio.editorial.cut_qc import empty_measures, is_empty_frame
    card = np.full((270, 480, 3), (32, 21, 14), np.uint8)            # navy stage
    card[60:170, 150:330] = (228, 239, 244)                         # a big '$4': long smooth strokes, few edges
    card[70:160, 175:305] = (32, 21, 14)
    blank = np.full((270, 480, 3), (200, 210, 215), np.uint8)
    blank[30:34, 40:200] = (150, 160, 165)                          # a faint rule, nothing else
    assert not is_empty_frame(*empty_measures(card)) and is_empty_frame(*empty_measures(blank))


def _vs_frames(text_level=None, figure=False):
    """A ruled paper card at 640x360: grey ground, ruled lines, and (settled) a block of type; the cut frame shows
    the type at text_level grey (None: not yet drawn) and optionally a bleed figure rising from the bottom edge."""
    import cv2

    from studio.editorial.cut_qc import ink_mask

    def card(level, fig):
        g = np.full((360, 640), 205, np.uint8)
        g[::120, :] = 170
        g[1::120, :] = 170
        if level is not None:
            for k in range(6):
                g[100:180, 110 + 72 * k:160 + 72 * k] = level
        if fig:
            g[230:360, 10:120] = 245
        img = cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)
        return ink_mask(img).astype(bool), g
    return card(text_level, figure), card(40, False)


def test_a_card_cut_in_on_its_ruled_ground_alone_is_blank_against_its_settled_frame():
    from studio.editorial.cut_qc import blank_by_vs, blank_cut, cut_vs_settled
    (m0, g0), (mS, gS) = _vs_frames(None)
    vs = cut_vs_settled(m0, g0, mS, gS)
    assert vs["missing"] >= 0.6 and vs["drawn"] < 0.2 and blank_by_vs(vs)
    # the ink-share ratio alone passes it (the ruled lines are a large share of a small card's ink) ...
    series = [(0.0, 0.3), (0.1, 0.9)]
    assert blank_cut("u1", series, 1.0, 5.0) == []
    # ... the comparison with the settled frame does not
    (f,) = blank_cut("u1", series, 1.0, 5.0, vs)
    assert f.check == "blank_cut" and f.data["vs"] == vs and not f.data["one_frame"]


def test_a_card_whose_type_is_fading_up_or_a_figure_rising_is_not_a_blank_cut():
    from studio.editorial.cut_qc import blank_by_vs, cut_vs_settled
    (m0, g0), (mS, gS) = _vs_frames(120)            # the type at half its contrast on the cut frame
    assert not blank_by_vs(cut_vs_settled(m0, g0, mS, gS))
    (m0, g0), (mS, gS) = _vs_frames(None, figure=True)  # a bleed figure's top already up
    vs = cut_vs_settled(m0, g0, mS, gS)
    assert vs["cut_ink"] >= 0.033 and not blank_by_vs(vs)
    (m0, g0), _ = _vs_frames(None)
    assert cut_vs_settled(m0, g0, m0, g0)["missing"] == 0.0


def test_a_sequence_pan_is_judged_at_the_length_the_renderer_draws():
    from studio.editorial.cut_qc import transition_length
    b = {"id": "b2", "transition_in": "hard_cut"}
    plan = {"fps": 30, "sequences": [{"beats": ["b1", "b2"]}]}
    assert transition_length(b, plan) == 14                       # the default pan
    plan["sequences"][0]["pan_frames"] = 30
    assert transition_length(b, plan) == 16                       # capped like the renderer
    plan["sequences"][0]["pan_frames"] = 10
    assert transition_length(b, plan) == 10


def test_spoken_numbers_never_join_across_punctuation():
    """salad_back u153: "nineteen seventy-two, one ..." read as 19 + 72 + 1 = 92, a figure nobody said."""
    from studio.editorial.cut_qc import spoken_numbers

    def said(text):
        return [(n.value, n.year) for n in spoken_numbers([(w, i, i + 1) for i, w in enumerate(text.split())])]
    assert said("in nineteen seventy-two, one bank failed") == [(1972.0, True), (1.0, False)]
    assert said("forty, two of them") == [(40.0, False), (2.0, False)]
    assert said("eight thousand and forty-three contracts") == [(8043.0, False)]
    assert said("nineteen seventy-two") == [(1972.0, True)]
    assert said("three million. Two buyers") == [(3e6, False), (2.0, False)]


def test_a_hit_insert_is_judged_on_its_set_up_not_the_hit():
    # salad_back u041: the ledger line and outlined figure are on the cut; the hit (the inked figure) is most of the
    # settled ink. Against the settled card the cut read 'blank'; against its set-up it is drawn.
    from studio.editorial.cut_qc import entry_findings
    series = [(0.0, 0.020), (0.1, 0.022), (0.3, 0.024), (0.5, 0.025), (0.9, 0.08)]
    cuts: list = []
    assert entry_findings("u041", series, 0.10, 30.0, hit=True, cuts=cuts) == [] and cuts == []
    # an empty cut frame is still empty, hit or not
    empty = [(0.0, 0.0005), (0.1, 0.001), (0.3, 0.024), (0.5, 0.025), (0.9, 0.08)]
    cuts = []
    entry_findings("u071", empty, 0.10, 40.0, hit=True, cuts=cuts)
    assert [f.check for f in cuts] == ["blank_cut"]
