"""Variety lint (V1, V4), sync lint (S1, D4) and palette discipline (T4) on synthetic plans."""
from __future__ import annotations

from studio.editorial.palette_qc import active_faces, lint_palette, unify_palette
from studio.editorial.plan_lint import blocked, lint
from studio.editorial.sync_lint import figure_spoiler, term_sync, text_mentions
from studio.editorial.variety import classify, lint_plan, load_rules, shots

FPS = 30
R = load_rules()


def _b(bid, start, dur, comp=None, props=None, kind=None, **kw):
    b = {"id": bid, "start_frame": int(start * FPS), "duration_frames": int(dur * FPS),
         "kind": kind or ("graphic" if comp else "video"), "camera": {"move": kw.pop("camera", "static")},
         "graphic": {"component": comp, "props": props or {}} if comp else None, "sync": kw.pop("sync", []),
         "transition_in": "hard_cut"}
    b.update(kw)
    return b


def _plan(beats, **kw):
    end = max(b["start_frame"] + b["duration_frames"] for b in beats)
    return {"fps": FPS, "width": 1920, "height": 1080, "duration_frames": end, "beats": beats, **kw}


def _checks(found, name):
    return [f for f in found if f.check == name]


def _varied(t0: float, n: int, dur: float = 4.0):
    """n beats cycling through 6 families, with real footage and photos, every beat short: a clean stretch."""
    cycle = [("video", None, {}), ("doc_quote", "doc_quote", {"text": "q{}", "highlight": "x"}),
             ("photo", "photo_prop", {"src": "p.jpg"}), ("diagram", "spine_diagram", {"state": "S1", "focus": "a",
                                                                                       "from_focus": "b"}),
             ("chart", "bar_chart", {"bars": [{"label": "a", "value": 1}, {"label": "b", "value": 2}]}),
             ("portrait", "portrait_frame", {"src": "f.jpg"})]
    out = []
    for i in range(n):
        name, comp, props = cycle[i % len(cycle)]
        props = {k: (v.format(i) if isinstance(v, str) else v) for k, v in props.items()}
        if comp is None:
            out.append(_b(f"b{i}", t0 + i * dur, dur, credit="Someone / CC BY", camera="push_in"))
        else:
            out.append(_b(f"b{i}", t0 + i * dur, dur, comp, props, camera="push_in", credit="x" if "src" in props else None))
    return out


# ------------------------------------------------------------------------------------------ vocabulary

def test_vocabulary_has_seven_families_and_every_component_maps():
    assert len(R["families"]) == 7
    assert set(R["families"]) == {"evidence", "mechanism", "number", "people", "place_time", "world", "punctuation"}
    for comp, move in R["components"].items():
        assert move in R["_family_of"], comp


def test_classify_refines_moves_from_props():
    assert classify(_b("a", 0, 3, "spine_diagram", {"state": "S2", "from_state": "S1"}))[0] == "diagram_change"
    assert classify(_b("a", 0, 3, "money_pipe", {"state": "S2", "focus": "dial"}))[0] == "diagram_punch"
    assert classify(_b("a", 0, 3, "money_pipe", {"state": "S7", "copies": ["a", "b", "c"]}))[0] == "diagram_compare"
    assert classify(_b("a", 0, 3, "hero_number", {"text": "THE CLOCK"})) == ("text_card", "punctuation")
    assert classify(_b("a", 0, 3, "hero_number", {"value": 4, "tone": "ink"}))[0] == "hero_ink"
    assert classify(_b("a", 0, 3, "hero_number", {"value": 4}))[0] == "hero_field"
    assert classify(_b("a", 0, 3, kind="video")) == ("footage_full", "world")
    assert classify(_b("a", 0, 3, kind="video"), {"kind": "wan"})[0] == "plate_motion"
    assert classify(_b("a", 0, 3, "illustration_plate", {"src": "x.jpg"}))[0] == "plate_scene"


def test_a_varied_cut_is_clean():
    found, st = lint_plan(_plan(_varied(0, 30)))
    assert [f for f in found if f.severity == "major"] == [], [f.detail for f in found]
    assert st["designed_camera_share"] == 1.0


# -------------------------------------------------------------------------------------------- budgets

def test_window_of_one_template_breaks_moves_families_and_share():
    beats = [_b(f"d{i}", i * 5, 5, "doc_quote", {"text": f"quote number {i} " * 3}) if i % 2 else
             _b(f"p{i}", i * 5, 5, "money_pipe", {"state": "S1"}) for i in range(30)]
    found, _ = lint_plan(_plan(beats))
    assert _checks(found, "variety_window")
    share = _checks(found, "variety_share")
    assert share and {f.data["family"] for f in share} >= {"evidence"}
    gaps = {f.data["what"] for f in _checks(found, "variety_gap")}
    assert {"real picture", "moving real footage", "footage share"} <= gaps


def test_real_picture_and_footage_gaps_are_measured_between_real_shots():
    beats = [_b("v0", 0, 5, kind="video", credit="c")] + \
            [_b(f"h{i}", 5 + i * 4, 4, "bar_chart", {"bars": []}) for i in range(14)] + \
            [_b("v1", 61, 5, kind="video", credit="c")]
    found, _ = lint_plan(_plan(beats))
    gaps = [f for f in _checks(found, "variety_gap") if f.data["what"] == "real picture"]
    assert len(gaps) == 1 and gaps[0].data["span"] == [5.0, 61.0]
    assert not [f for f in _checks(found, "variety_gap") if f.data["what"] == "moving real footage"]


def test_hero_field_spacing_and_text_cards_per_act():
    beats = [_b("h1", 0, 3, "hero_number", {"value": 5}), _b("x", 3, 3, kind="video", credit="c"),
             _b("h2", 6, 3, "hero_number", {"value": 7}), _b("t1", 9, 3, "hero_number", {"text": "THE CLOCK"}),
             _b("y", 12, 3, kind="video", credit="c"), _b("t2", 15, 3, "hero_number", {"text": "A DEBT"}),
             _b("t3", 70, 3, "hero_number", {"text": "LATER"})]
    plan = _plan(beats, stage={"chapters": [{"start_frame": 0, "label": "a"}, {"start_frame": 60 * FPS, "label": "b"}]})
    hs = _checks(lint_plan(plan)[0], "hero_spacing")
    assert {f.beat for f in hs} == {"h2", "t2"}


def test_back_to_back_allows_diagram_chains_carries_and_sequences():
    beats = [_b("a", 0, 3, "doc_quote", {"text": "one"}), _b("b", 3, 3, "doc_quote", {"text": "two"}),
             _b("c", 6, 3, "doc_quote", {"text": "three"}, carry={"from": "b"}),
             _b("d", 9, 3, "money_pipe", {"state": "S1"}), _b("e", 12, 3, "money_pipe", {"state": "S2", "from_state": "S1"}),
             _b("f", 15, 3, "photo_prop", {"src": "1"}), _b("g", 18, 3, "photo_prop", {"src": "2"})]
    plan = _plan(beats, sequences=[{"id": "q", "beats": ["f", "g"]}])
    assert [f.beat for f in _checks(lint_plan(plan)[0], "back_to_back")] == ["b"]


def test_hold_caps_by_role_and_entry_sync():
    beats = [_b("hero", 0, 6.0, "hero_number", {"value": 3}, sync=[{"frame": 30, "event": "land"}]),  # 6 s > 4.5
             _b("doc", 6, 8.0, "doc_quote", {"text": "a"}, sync=[{"frame": 30, "event": "highlight"}]),  # 8 > 7
             _b("doc2", 14, 8.0, "doc_quote", {"text": "b"},  # second sweep at 4 s: holds 4 and 4
                sync=[{"frame": 15, "event": "highlight"}, {"frame": 120, "event": "highlight"}]),
             _b("pipe", 22, 13, "money_pipe", {"state": "S1"}, sync=[{"frame": 60, "event": "land"}]),  # 13 > 12, gap 11
             _b("pipe2", 35, 11, "money_pipe", {"state": "S1"},
                sync=[{"frame": 150, "event": "land"}, {"frame": 300, "event": "land"}]),  # 11 <= 12, gaps 5/5/1
             _b("pan", 46, 9, "doc_quote", {"text": "c"}, camera="push_in")]  # designed: 9 <= 7 x 1.5
    found = lint_plan(_plan(beats))[0]
    assert {f.beat for f in _checks(found, "hold_cap")} == {"hero", "doc", "pipe"}
    assert {f.beat for f in _checks(found, "change_cadence")} == {"pipe"}


def test_text_repeat_needs_a_late_marked_callback_with_a_new_highlight():
    q = "MPH has full discretion to use various levers to change the awards"
    beats = [_b("a", 0, 4, "doc_quote", {"text": q, "highlight": "full discretion"}),
             _b("x", 4, 4, kind="video", credit="c"),
             _b("b", 8, 4, "doc_quote", {"text": q, "highlight": "the awards"}),               # too soon, not callback
             _b("c", 120, 4, "doc_quote", {"text": q, "highlight": "change"}, callback=True),  # fine
             _b("d", 240, 4, "doc_quote", {"text": q, "highlight": "change"}, callback=True)]  # same highlight as c? no: vs a
    rep = _checks(lint_plan(_plan(beats))[0], "text_repeat")
    assert [f.beat for f in rep] == ["b"]


def test_camera_ratio_counts_designed_moves_not_drift():
    beats = [_b(f"s{i}", i * 3, 3, "doc_quote", {"text": f"t{i}"}) for i in range(4)]
    assert _checks(lint_plan(_plan(beats))[0], "camera_ratio")
    beats = [_b(f"s{i}", i * 3, 3, "doc_quote", {"text": f"t{i}"}, camera="push_in" if i % 2 else "static")
             for i in range(4)]
    assert not _checks(lint_plan(_plan(beats))[0], "camera_ratio")


def test_end_card_is_not_held_to_the_chapter_stamp_cap():
    beats = _varied(0, 6) + [_b("end", 24, 8, "title_card", {"title": "Bye"})]
    assert not [f for f in _checks(lint_plan(_plan(beats))[0], "hold_cap") if f.beat == "end"]
    assert shots(_plan(beats))[-1].move == "end_card"


def test_rules_file_drives_the_lint(tmp_path):
    import yaml
    from studio.editorial.variety import RULES_PATH
    data = yaml.safe_load(RULES_PATH.read_text())
    data["holds"]["hero_field"]["cap"] = 10.0
    p = tmp_path / "v.yaml"
    p.write_text(yaml.safe_dump(data))
    beats = [_b("hero", 0, 6.0, "hero_number", {"value": 3})]
    assert _checks(lint_plan(_plan(beats))[0], "hold_cap")
    assert not _checks(lint_plan(_plan(beats), rules=load_rules(p))[0], "hold_cap")


# ----------------------------------------------------------------------------------------------- sync

def _words(text: str, t0: float = 0.0, step: float = 0.4):
    return [(w, t0 + i * step, t0 + i * step + 0.3) for i, w in enumerate(text.split())]


def test_text_mentions_find_phrases_and_ignore_scattered_words():
    w = _words("the cash was swept daily into an account and the program got the change")
    assert text_mentions("swept daily", w, 0, 10) == [w[3][1]]
    assert text_mentions("program change", w, 0, 10) == [w[10][1]]
    assert text_mentions("discretion", w, 0, 10) == []


def test_term_sync_flags_early_and_late_lands_and_passes_on_time():
    words = _words("filler " * 10 + "the lenders get paid first and then the program runs " + "filler " * 10)
    said = next(s for w, s, _ in words if w == "lenders")
    def doc(bid, at):
        return _b(bid, 0, 20, "doc_quote", {"text": "lenders get paid first", "highlight": "lenders get paid first"},
                  sync=[{"frame": int(at * FPS), "event": "highlight"}])
    assert not term_sync(_plan([doc("ok", said)]), words)
    early = term_sync(_plan([doc("early", said - 3)]), words)
    assert early and early[0].severity == "major" and "spoiler" in early[0].detail
    late = term_sync(_plan([doc("late", said + 1.2)]), words)
    assert late and late[0].severity == "minor"
    assert term_sync(_plan([doc("late", said + 3)]), words)[0].severity == "major"


def test_term_sync_matches_figures_by_value():
    words = _words("it burned forty million dollars a day")
    said = next(s for w, s, _ in words if w == "forty")
    b = _b("h", 0, 6, "hero_number", {"value": 40, "prefix": "$", "suffix": "M"}, sync=[{"frame": int(said * FPS),
                                                                                          "event": "land"}])
    assert not term_sync(_plan([b]), words)


def test_figure_spoiler_on_ghosted_hero_and_unsynced_chart():
    words = _words("filler " * 15 + "about four months of cash")
    said = next(s for w, s, _ in words if w == "four")
    hero = _b("h", 0, said + 1, "hero_number", {"text": "4 months"},
              sync=[{"frame": int(said * FPS), "event": "land"}])
    f = figure_spoiler(_plan([hero]), words)
    assert f and f[0].beat == "h" and f[0].data["lead"] > 5
    counting = _b("h", 0, said + 1, "hero_number", {"value": 4, "count": "up"},
                  sync=[{"frame": int(said * FPS), "event": "land"}])
    assert not figure_spoiler(_plan([counting]), words)  # a counter shows its start value, not the answer
    on_time = _b("h", said - 0.5, 2, "hero_number", {"text": "4 months"})
    assert not figure_spoiler(_plan([on_time]), words)


# --------------------------------------------------------------------------------------------- palette

def test_two_accents_and_unify_palette():
    stage = {"base": "#0E1520", "accent": "#D9822B", "secondary": "#EDE3CF"}
    plan = _plan(_varied(0, 3), stage=stage, palette={"accent": "#E0532F", "background": "#121418"})
    assert [f.check for f in lint_palette(plan)] == ["two_accents"]
    plan["palette"] = unify_palette(plan["palette"], stage)
    assert lint_palette(plan) == []


def test_palette_discipline_flags_literal_off_palette_hex():
    stage = {"accent": "#D9822B"}
    beats = [_b("a", 0, 3, "bar_chart", {"bars": [{"label": "x", "value": 1, "color": "#22AA44"}], "rule": "#D9822B"})]
    found = lint_palette(_plan(beats, stage=stage, palette={"accent": "#D9822B"}))
    assert [f.check for f in found] == ["palette_discipline"] and "#22AA44" in found[0].detail


def test_typeface_cap_counts_faces_that_reach_the_screen():
    typo = {"heading": "'Fraunces', serif", "body": "'Libre Franklin', sans-serif", "label": "'Archivo Narrow', sans"}
    beats = [_b("a", 0, 3, "hero_number", {"value": 1})]
    on_stage = _plan(beats, stage={"accent": "#D9822B"}, typography=typo, palette={"accent": "#D9822B"},
                     burn_in_captions=True, captions=[{"text": "x"}])
    assert len(active_faces(on_stage)) == 4 and not lint_palette(on_stage)
    beats[0]["graphic_overlays"] = [{"component": "lower_third", "props": {}}]
    assert [f.check for f in lint_palette(on_stage)] == ["typeface_cap"]


def test_plan_lint_blocks_on_major():
    bad = _plan([_b("hero", 0, 9.0, "hero_number", {"value": 3})])
    found, stats = lint(bad)
    assert blocked(found, "major") and not blocked(found, "critical") and not blocked(found, "none")
    assert stats["moves"] == {"hero_field": 1}
