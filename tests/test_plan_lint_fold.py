"""plan_lint report folding (one finding per root cause, nothing lost for repair) and the chapter-tag-twice check."""
from __future__ import annotations

from studio.editorial.cut_qc import Finding
from studio.editorial.plan_lint import card_words, chapter_tag_twice, fold_root_causes, repeated_cards, unfold


def _b2b(prev: str, cur: str, at: float, comp: str = "hero_number") -> Finding:
    return Finding("back_to_back", at, f"{cur} is a second {comp} straight after {prev}", "vary it", "minor", cur)


def _act(bid: str, n: int, act: int, at: float) -> Finding:
    return Finding("hero_spacing", at, f"{bid}: text-only card #{n} in act {act} (...); at most 1 per act",
                   "give it an object", "minor", bid)


def _findings() -> list[Finding]:
    fs = [_b2b("u01", "u02", 1), _b2b("u02", "u03", 2), _b2b("u03", "u04", 3),   # a run of 4
          _b2b("u10", "u11", 10), _b2b("u11", "u12", 11),                          # a run of 3
          _b2b("u20", "u21", 20, comp="photo_prop")]                               # one alone: kept as is
    fs += [_act("u02", 2, 1, 1), _act("u03", 3, 1, 2), _act("u31", 2, 2, 31), _act("u32", 3, 2, 32),
           _act("u33", 4, 2, 33)]
    fs.append(Finding("hold_cap", 5, "u05 holds 9 s", "cut it", "major", "u05"))
    return fs


def test_fold_reports_one_summary_per_root_cause_with_the_worst_offenders_first():
    found = _findings()
    folded = fold_root_causes(found)
    by = {(f.check, f.data.get("root")): f for f in folded}
    b2b = by[("back_to_back", "hero_number")]
    assert b2b.data["folded"] == 5 and "u01-u04 (4 in a row)" in b2b.detail and "u10-u12 (3 in a row)" in b2b.detail
    assert b2b.beat == "u02" and b2b.data["beats"][:3] == ["u02", "u03", "u04"]   # the longest run leads
    act = by[("hero_spacing", "text_card")]
    assert act.data["beats"][0] == "u31" and "act 2 4 cards (u31-u33)" in act.detail
    assert act.at == 31
    # below the fold size and other checks pass through untouched
    assert any(f.check == "back_to_back" and f.beat == "u21" and not f.data for f in folded)
    assert any(f.check == "hold_cap" for f in folded)
    assert len(folded) == 4


def test_unfold_restores_every_per_beat_finding_for_repair():
    found = _findings()
    back = unfold(fold_root_causes(found))
    key = lambda f: (f.check, f.beat, f.at, f.detail, f.severity)  # noqa: E731
    assert sorted(map(key, back)) == sorted(map(key, found))


def _plan(beats, chapter_tag="stage", charts=True):
    return {"fps": 30, "stage": {"chapter_tag": chapter_tag, "charts": charts,
                                 "chapters": [{"start_frame": 0, "label": "Q1"}, {"start_frame": 300, "label": "Q2"}]},
            "beats": beats}


def _g(bid, comp, start, **props):
    return {"id": bid, "kind": "graphic", "start_frame": start, "graphic": {"component": comp, "props": props}}


def test_a_card_that_repeats_the_chapter_label_under_the_stage_tag_is_found():
    beats = [_g("a", "route_map", 0, kicker="Q1"), _g("b", "route_map", 30, kicker="Q 1"),
             _g("c", "hero_number", 60, pill="Q1"), _g("d", "macro_insert", 90, kicker="Q1"),   # draws no kicker
             _g("e", "route_map", 120, kicker="Bayonne"),                                     # its own words
             {**_g("f", "hero_number", 150, pill="Q2"), "backdrop": {"src": "x.jpg"}},         # no tag on a picture
             _g("g", "hero_number", 400, pill="Q2"), _g("end", "title_card", 450)]             # g: closing run
    # renders from before the tag stood down (the stored salad_back film)
    out = {f.data["component"]: f for f in chapter_tag_twice(_plan(beats), tag_stands_down=False)}
    assert set(out) == {"route_map", "hero_number"}
    assert out["route_map"].data["beats"] == ["a", "b"] and out["route_map"].severity == "major"
    assert out["hero_number"].data["beats"] == ["c"] and out["hero_number"].severity == "minor"
    assert chapter_tag_twice(_plan(beats, chapter_tag="never"), tag_stands_down=False) == []


def test_current_renderer_tag_stands_down_so_only_stale_and_lost_marks_are_found():
    """Chrome.tsx cardNamesChapter: a card naming the chapter in effect keeps its label and the tag stands down (no
    twice). Left: a label naming another chapter under this one's tag, and an undrawn kicker that hides the tag."""
    beats = [_g("a", "route_map", 0, kicker="Q1"), _g("b", "hero_number", 30, pill="q-1"),   # names Q1: tag down
             _g("d", "macro_insert", 90, kicker="Q1"),                                     # not drawn: no mark at all
             _g("s", "route_map", 320, kicker="Q1"),                                       # Q1's label in Q2
             _g("t", "hero_number", 340, chapter="Q2"),                                   # chapter prop counts too
             _g("g", "hero_number", 400, pill="Q2"), _g("end", "title_card", 450)]
    out = {(f.data["kind"], f.data["component"]): f for f in chapter_tag_twice(_plan(beats))}
    assert set(out) == {("lost", "macro_insert"), ("stale", "route_map")}
    assert out[("stale", "route_map")].data["beats"] == ["s"] and out[("stale", "route_map")].severity == "major"
    assert out[("lost", "macro_insert")].severity == "minor"


def _words(text, t0=0.0):
    return [(w, t0 + 0.3 * i, t0 + 0.3 * i + 0.25) for i, w in enumerate(text.split())]


def test_card_words_reads_type_cards_and_hero_subs_against_the_narration():
    """salad_back current-code replan: u150, u114, u101, u023/u061, u106; the whole clauses pass."""
    words = _words("Its warehousing subsidiaries had issued some eighty-two million in receipts. A loss that size "
                   "lands on somebody. It turned out to be connection enough. About eight million dollars, of those "
                   "receipts had been forged. And the oil is in Bayonne. Haupt's capital deficiency came first.")
    beats = [_g("a", "hero_number", 0, text="SUBSIDIARIES HAD ISSUED SOME"),     # stops mid-clause
             _g("b", "hero_number", 90, text="SIZE LANDS ON SOMEBODY"),          # cuts 'that size'
             _g("c", "hero_number", 150, text="OUT TO BE CONNECTION ENOUGH"),    # particle of 'turned out'
             _g("d", "hero_number", 200, text="AND THE OIL IS IN BAYONNE"),       # a whole clause
             _g("e", "hero_number", 210, value=8, sub="about"),                   # lone hedge
             _g("f", "hero_number", 230, value=39, sub="of those receipts had"),  # half a clause
             _g("g", "hero_number", 300, value=20, sub="Haupt's capital deficiency")]   # a noun phrase: fine
    got = {(f.beat, f.severity) for f in card_words({"fps": 30, "beats": beats}, words)}
    assert got == {("a", "major"), ("b", "major"), ("c", "major"), ("e", "major"), ("f", "minor")}
    assert card_words({"fps": 30, "beats": beats[:4]}) == []   # no word timings: the type cards are not judged


def test_card_words_reads_doc_quote_marks_cuts_and_sources():
    beats = [_g("q1", "doc_quote", 0, text="\u201cBoth firms were suspended.\u201d", source="NYT"),  # DocQuote draws one
             _g("q2", "doc_quote", 30, text="\u2026issued by the subsidiaries\u201d", source="NYT"),  # unmatched close
             _g("q3", "doc_quote", 60, text="after these houses violated the rule.", source="NYT"),  # unmarked cut
             _g("q4", "doc_quote", 90, text="The tanks were filled with water.", source="Wikipedia summary"),
             _g("ok", "doc_quote", 120, text="\u2026the tanks were otherwise filled with water.", source="NYT")]
    got = {(f.beat, f.check, f.severity) for f in card_words({"fps": 30, "beats": beats})}
    assert got == {("q1", "quote_marks", "major"), ("q2", "quote_marks", "minor"), ("q2", "quote_cut", "minor"),
                   ("q3", "quote_cut", "minor"), ("q4", "quote_source", "major")}


def test_the_same_card_set_three_times_with_only_its_dressing_changed_is_found():
    """u011/u041/u085: the '8,043' ledger insert under three kickers and labels; a different figure, a diagram's
    states and a pair are not repeats."""
    beats = [_g("u011", "macro_insert", 0, kind="ledger", value=8043, label="It looks like", kicker="The Notice"),
             _g("u041", "macro_insert", 30, kind="ledger", value=8043, label="is still sitting", kicker="Eight Million"),
             _g("u085", "macro_insert", 60, kind="ledger", value=8043, label="of Allied's futures"),
             _g("u060", "macro_insert", 90, kind="ledger", value=400000000, label="pounds"),
             _g("c1", "calendar", 120, mode="week", weekday="FRI"), _g("c2", "calendar", 150, mode="week", weekday="FRI"),
             _g("s1", "spine_diagram", 180, spec="x"), _g("s2", "spine_diagram", 210, spec="x"),
             _g("s3", "spine_diagram", 240, spec="x")]
    (f,) = repeated_cards({"fps": 30, "beats": beats})
    assert f.data == {"beats": ["u011", "u041", "u085"], "component": "macro_insert"} and f.severity == "minor"
