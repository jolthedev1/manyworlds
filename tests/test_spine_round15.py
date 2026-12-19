"""Round 15 of the spine sweep: the drawing moves on its words. A change timed to a word lands on it (SYNC_LAG_F
after the onset, so it starts a little before); a state's untimed changes squeeze to settle before the cut; a
change is never cut off half way; the sync audit (sync_rows / sync_issues / `studio.diagrams sync`) finds parts
landing before they are named, seconds after, with no word at all, on someone else's word, or past their shot; and
named_lands gives each named part its own land sync."""
from __future__ import annotations

from pathlib import Path

from studio.diagrams import as_render_plan, plan_name_lands, plan_sync, sync_report
from studio.schemas import diagram_layout as L
from studio.schemas.diagram import DiagramSpec

ROOT = Path(__file__).resolve().parent.parent
TSX = (ROOT / "renderer/src/kit/stage/SpineDiagram.tsx").read_text()
FPS = 30


def _spec(elements, states):
    return L.compile_spec(DiagramSpec.model_validate({"id": "t", "fit": False, "elements": elements, "states": states}))


def _deal():
    # S1 a card; S2 brings a brick ($250K), three seats and a tag ("FOREVER"), untimed, 0.6 s apart
    return _spec([{"id": "card", "kind": "token", "glyph": "card", "x": 960, "y": 300, "text": "PASS"},
                  {"id": "brick", "kind": "token", "glyph": "brick", "x": 500, "y": 600, "text": "$250K", "enter": "S2"},
                  {"id": "seat1", "kind": "token", "glyph": "seat", "x": 1300, "y": 600, "enter": "S2"},
                  {"id": "seat2", "kind": "token", "glyph": "seat", "x": 1400, "y": 600, "enter": "S2"},
                  {"id": "tag", "kind": "label", "x": 1350, "y": 800, "text": "FOREVER", "enter": "S2"}],
                 [{"name": "S1"}, {"name": "S2"}])


def _ev(evs, i):
    return next(e for e in evs if e.id == i)


def test_a_change_timed_to_a_word_lands_on_it():
    spec = _deal()
    evs = L.shot_events(spec, {"state": "S2", "from_state": "S1"}, [{"frame": 45, "event": "land"}], 150)
    first = next(e for e in evs if e.first)
    assert first.id == "brick" and first.land == 45 + L.SYNC_LAG_F and first.start < 45  # it starts a little before
    # targeted: the seat lands on "seats", not 0.6 s after the brick
    evs = L.shot_events(spec, {"state": "S2", "from_state": "S1"},
                        [{"frame": 45, "event": "land"}, {"frame": 100, "event": "land", "target": "seat1"}], 150)
    assert _ev(evs, "seat1").land == 100 + L.SYNC_LAG_F


def test_land_frac_reads_a_drop_at_impact_and_a_fade_early():
    e = _deal().element("brick")
    a, b = {"show": 0.0, "x": 0}, {"show": 1.0, "x": 0}
    assert L.land_frac(e, a, b) == 0.54
    assert L.land_frac(e.model_copy(update={"drop": True}), a, b) == 1.0


def test_untimed_changes_squeeze_to_settle_before_the_cut():
    spec = _deal()
    short = 75  # 2.5 s: four parts 0.6 s apart would run to 3.3 s
    evs = L.shot_events(spec, {"state": "S2", "from_state": "S1"}, [{"frame": 6, "event": "land"}], short)
    assert max(e.settle for e in evs) <= short - round(L.SHOT_TAIL_S * FPS)


def test_a_late_at_never_cuts_off_half_way():
    spec = _spec([{"id": "a", "kind": "token", "glyph": "seal", "x": 700, "y": 500, "label": "SEAL"},
                  {"id": "b", "kind": "token", "glyph": "lock", "x": 1200, "y": 500, "enter": "S2"}],
                 [{"name": "S1"}, {"name": "S2", "set": {"b": {"at": 5.8}}}])
    ev = _ev(L.shot_events(spec, {"state": "S2", "from_state": "S1"}, [], 80), "b")
    assert ev.settle <= 80 - round(L.SHOT_TAIL_S * FPS)  # ep02 u067: the latch at 5.8 s in a 2.7 s shot


def test_a_word_on_the_cut_does_not_wait_for_the_exits():
    spec = _spec([{"id": "old", "kind": "token", "glyph": "seal", "x": 700, "y": 500, "label": "OLD", "exit": "S2"},
                  {"id": "new", "kind": "token", "glyph": "doc", "x": 1200, "y": 500, "label": "RECEIPT", "enter": "S2"}],
                 [{"name": "S1"}, {"name": "S2"}])
    evs = L.shot_events(spec, {"state": "S2", "from_state": "S1"}, [{"frame": 2, "event": "land"}], 100)
    assert _ev(evs, "new").start == 0  # salad u044: the receipt said on the cut landed 1.1 s late behind the exits
    evs = L.shot_events(spec, {"state": "S2", "from_state": "S1"}, [{"frame": 60, "event": "land"}], 120)
    assert _ev(evs, "new").land == 60 + L.SYNC_LAG_F and _ev(evs, "old").settle <= _ev(evs, "new").start + 1


def test_part_names_hear_figures_and_inherit_titles():
    spec = _spec([{"id": "brick", "kind": "token", "glyph": "brick", "x": 500, "y": 600, "text": "$37M LENT"},
                  {"id": "g", "kind": "group", "x": 960, "y": 540},
                  {"id": "chip", "kind": "token", "glyph": "chip", "x": 0, "y": 0, "parent": "g"},
                  {"id": "title", "kind": "label", "x": 960, "y": 200, "text": "AADVANTAGE", "of": "g"}],
                 [{"name": "S1"}])
    names = L.part_names(spec)
    words = [("about", 0), ("thirty-seven", 10), ("million", 20), ("lent,", 30), ("AAdvantage,", 50)]
    assert L.said_at(words, names["brick"]) == [10, 30]
    assert L.said_at([("$37,000,000", 5)], names["brick"]) == [5]
    assert 50 in L.said_at(words, names["chip"])  # a member is named by its group's title


def test_the_audit_finds_spoilers_late_parts_and_parts_nobody_names():
    spec = _deal()
    props = {"state": "S2", "from_state": "S1"}
    words = [("Sell", 0), ("a", 8), ("pass", 12), ("for", 20), ("$250,000,", 30), ("paid", 60), ("in", 100),
             ("seats,", 130), ("forever.", 140)]
    rows = {r.ev.id: r for r in L.sync_rows(spec, props, [{"frame": 30, "event": "land"}], words, 150, shot="u1")}
    assert rows["brick"].verdict == "ok" and abs(rows["brick"].gap_land - L.SYNC_LAG_F / FPS) < 1e-9
    assert rows["seat1"].verdict == "early"  # on stage 2 s before "seats"
    assert rows["tag"].verdict == "early"
    issues = L.sync_issues(spec, props, [{"frame": 30, "event": "land"}], words, 150, shot="u1")
    assert {(i.kind, i.a) for i in issues} >= {("sync", "seat1"), ("sync", "tag")}
    # nothing says them, and they play seconds after the cut
    quiet = [("Sell", 0), ("a", 8), ("pass", 12)]
    rows = {r.ev.id: r for r in L.sync_rows(spec, props, [{"frame": 30, "event": "land"}], quiet, 150)}
    assert rows["seat2"].verdict == "unnamed"


def test_named_lands_lands_each_part_on_its_name():
    spec = _deal()
    props = {"state": "S2", "from_state": "S1"}
    words = [("$250,000,", 30), ("paid", 60), ("seats,", 100), ("forever.", 115)]
    sync = L.named_lands(spec, props, [{"frame": 30, "event": "land"}], words, 150)
    assert {(s.get("target"), s["frame"]) for s in sync if s.get("target")} >= {("seat1", 100), ("seat2", 100), ("tag", 115)}
    assert all(r.verdict == "ok" for r in L.sync_rows(spec, props, sync, words, 150))


def test_a_light_on_a_word_that_does_not_name_it_is_the_wrong_word():
    spec = _deal()
    props = {"state": "S1", "from_state": "S1", "light": ["card"]}
    words = [("the", 0), ("pass,", 10), ("then", 60), ("money", 90)]
    rows = L.sync_rows(spec, props, [{"frame": 90, "event": "reveal", "target": "0"}], words, 120)
    assert [r.verdict for r in rows if r.ev.what == "light"] == ["wrong_word"]
    rows = L.sync_rows(spec, props, [{"frame": 10, "event": "reveal", "target": "0"}], words, 120)
    assert [r.verdict for r in rows if r.ev.what == "light"] == ["ok"]


def test_too_fast_to_follow():
    spec = _spec([{"id": "a", "kind": "token", "glyph": "seal", "x": 300, "y": 500, "label": "SEAL"}],
                 [{"name": "S1"}, {"name": "S2", "set": {"a": {"x": 1500, "dur": 0.2}}}])
    rows = L.sync_rows(spec, {"state": "S2", "from_state": "S1"}, [], [], 120)
    assert [r.verdict for r in rows] == ["fast"]


def test_the_plan_audit_reads_a_shotplan():
    spec = _deal().model_dump(by_alias=True, exclude_none=True)
    sp = {"shots": [{"id": "u1", "start": 10.0, "end": 15.0, "component": "spine_diagram",
                     "props": {"state": "S2", "from_state": "S1", "spec": spec},
                     "syncs": [{"event": "land", "target": None, "t": 11.0}]}],
          "captions": [{"words": [["$250,000,", 11.0, 11.5], ["seats,", 13.0, 13.4]]}]}
    plan = as_render_plan(sp)
    assert plan["beats"][0]["sync"] == [{"frame": 30, "event": "land", "target": None}]
    rows = plan_sync(sp)
    assert any(r.verdict == "early" and r.ev.id == "seat1" for r in rows)
    assert "early" in sync_report(rows)
    assert plan_name_lands(plan) >= 2
    assert not [r for r in plan_sync(plan) if r.ev.id.startswith("seat") and r.verdict != "ok"]


def test_the_renderer_times_changes_as_the_audit_does():
    for s in (f"const SYNC_LAG = {L.SYNC_LAG_F};", f"const SHOT_TAIL = {L.SHOT_TAIL_S};",
              f"const MIN_STAGGER = {L.MIN_STAGGER_S};", "return e.drop ? 1 : 0.54;", "? 0.78 : 0.5;",
              "own + SYNC_LAG - Math.round(landFrac(byId[id], from[id], to[id]) * dur[id])",
              "duration - Math.round(SHOT_TAIL * fps) - dur[id]", "landAt + SYNC_LAG - lead(firstId)"):
        assert s in TSX, s
