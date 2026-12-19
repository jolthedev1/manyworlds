"""plan_lint report folding (one finding per root cause, nothing lost for repair) and the chapter-tag-twice check."""
from __future__ import annotations

from studio.editorial.cut_qc import Finding
from studio.editorial.plan_lint import chapter_tag_twice, fold_root_causes, unfold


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
    out = {f.data["component"]: f for f in chapter_tag_twice(_plan(beats))}
    assert set(out) == {"route_map", "hero_number"}
    assert out["route_map"].data["beats"] == ["a", "b"] and out["route_map"].severity == "major"
    assert out["hero_number"].data["beats"] == ["c"] and out["hero_number"].severity == "minor"
    assert chapter_tag_twice(_plan(beats, chapter_tag="never")) == []
