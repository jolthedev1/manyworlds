"""Round 14 of the spine sweep: a flow that comes from nowhere on a camera (line_from_off) and the cut-in that fades
it; an entrance path (a drop, a stamp slamming in) that crosses the chapter tag or the brand mark or leaves the frame
(entry_path), and the zone-aware headroom both the checker and SpineDiagram.tsx give it; a drained tank shows its
high-water mark, while a sliver that never stood higher is an empty glass."""
from __future__ import annotations

import json
from pathlib import Path

from studio.schemas import diagram_layout as L
from studio.schemas.diagram import DiagramSpec

ROOT = Path(__file__).resolve().parent.parent
TSX = (ROOT / "renderer/src/kit/stage/SpineDiagram.tsx").read_text()
FOREVER = json.loads((ROOT / "examples/ep02_aairpass/forever_scale.diagram.json").read_text())


def _spec(elements, states=None, **kw) -> DiagramSpec:
    return L.compile_spec(DiagramSpec.model_validate({"id": "t", "fit": False, "elements": elements,
                                                      "states": states or [{"name": "S1"}], **kw}))


# --- line_from_off -------------------------------------------------------------------------------------------------

def _pipe():
    # a doc above the frame, a long pipe down to a seat: the camera frames the seat and most of the pipe
    spec = _spec([{"id": "fund", "kind": "token", "glyph": "doc", "x": 900, "y": -300, "label": "FUND"},
                  {"id": "seat", "kind": "token", "glyph": "seat", "x": 900, "y": 700, "label": "CUSTOMERS"},
                  {"id": "pipe", "kind": "flow", "from": "fund", "to": "seat"}])
    spec.foci["all"] = [960.0, 540.0, 1.0]
    return spec


def test_a_flow_whose_source_is_cropped_comes_from_nowhere():
    spec = _pipe()
    off = L.flows_from_off(L.layout(spec, "S1"), L.camera_of(spec, spec.states[0])[1])
    assert [i for i, _ in off] == ["pipe"] and off[0][1] > L.OFF_SHARE
    assert [(i.kind, i.a) for i in L.line_from_off_issues(spec)] == [("line_from_off", "pipe")]


def test_a_flow_with_both_ends_framed_is_fine():
    spec = _spec([{"id": "a", "kind": "token", "glyph": "doc", "x": 600, "y": 500, "label": "A"},
                  {"id": "b", "kind": "token", "glyph": "seat", "x": 1300, "y": 500, "label": "B"},
                  {"id": "p", "kind": "flow", "from": "a", "to": "b"}])
    assert not L.line_from_off_issues(spec)


def test_shipped_specs_have_no_line_from_nowhere():
    assert not L.line_from_off_issues(L.compile_spec(DiagramSpec.model_validate(FOREVER)))
    for p in sorted((ROOT / "examples").glob("*/*.diagram.json")):
        spec = L.compile_spec(DiagramSpec.model_validate(json.loads(p.read_text())))
        assert not L.line_from_off_issues(spec), p.name


def test_a_faded_source_counts_as_not_drawn():
    spec = _spec([{"id": "a", "kind": "token", "glyph": "doc", "x": 600, "y": 500, "label": "A"},
                  {"id": "b", "kind": "token", "glyph": "seat", "x": 1300, "y": 500, "label": "B"},
                  {"id": "p", "kind": "flow", "from": "a", "to": "b"}])
    f = L.camera_of(spec, spec.states[0])[1]
    placed = L.layout(spec, "S1")
    assert not L.flows_from_off(placed, f)
    assert [i for i, _ in L.flows_from_off(placed, f, {"a"})] == ["p"]  # the cut-in fades A: its pipe goes too


# --- entry_path ----------------------------------------------------------------------------------------------------

def test_drop_headroom_passes_under_the_chapter_tag():
    tag = L.BANDS["tag"]
    # left of the tag's right edge: falls at most to DROP_EDGE under the tag
    assert L.drop_fall((246, 369, 583, 546), 1.0) == 369 - (tag[3] + L.DROP_EDGE)
    # right of it: DROP_EDGE under the frame top
    assert L.drop_fall((900, 369, 1100, 546), 1.0) == min(L.DROP_PX, 369 - L.DROP_EDGE)
    assert L.drop_fall((900, 900, 1100, 1000), 0.5) == L.DROP_PX * 0.5
    assert L.drop_fall((100, 60, 300, 200), 1.0) == 0.0


def test_stamp_grows_from_less_near_the_edge_and_the_brand_mark():
    assert L.stamp_from((860, 490, 1060, 590)) == L.STAMP_FROM  # mid-frame: full size
    near_edge = L.stamp_from((20, 490, 220, 590))
    assert 1.0 <= near_edge < L.STAMP_FROM
    brand = L.stamp_from((1600, 900, 1800, 1000))  # above the brand mark: grown, it must stay over it
    assert brand < L.STAMP_FROM and 950 + 50 * brand <= L.BRAND[1] + 1e-6
    tag = L.stamp_from((200, 100, 400, 160))  # under the chapter tag
    assert 130 - 30 * tag >= L.BANDS["tag"][3] - 1e-6


def _drop_under_tag():
    spec = _spec([{"id": "brick", "kind": "token", "glyph": "brick", "x": 400, "y": 420, "drop": True, "text": "$250K",
                   "enter": "S1"},
                  {"id": "seat", "kind": "token", "glyph": "seat", "x": 1300, "y": 600, "label": "SEATS"}],
                 [{"name": "S0"}, {"name": "S1"}])
    spec.foci["all"] = [960.0, 540.0, 1.0]
    return spec


def test_capped_entrances_stay_clear_of_the_chrome():
    assert not L.entry_path_issues(_drop_under_tag())
    assert not L.entry_path_issues(L.compile_spec(DiagramSpec.model_validate(FOREVER)))


def test_an_uncapped_drop_through_the_tag_is_flagged(monkeypatch):
    monkeypatch.setattr(L, "drop_fall", lambda b, k: L.DROP_PX * k)
    errs = L.entry_path_issues(_drop_under_tag())
    assert [(i.kind, i.a) for i in errs] == [("entry_path", "brick")]
    assert "drop crosses the chapter tag" in errs[0].msg


def test_an_uncapped_stamp_off_the_frame_is_flagged(monkeypatch):
    spec = _spec([{"id": "seat", "kind": "token", "glyph": "seat", "x": 900, "y": 600, "label": "SEATS"},
                  {"id": "st", "kind": "stamp", "text": "SUSPENDED", "x": 1700, "y": 900, "enter": "S1"}],
                 [{"name": "S0"}, {"name": "S1", "accent": "st"}])
    spec.foci["all"] = [960.0, 540.0, 1.0]
    assert not L.entry_path_issues(spec)
    monkeypatch.setattr(L, "stamp_from", lambda b: L.STAMP_FROM)
    errs = L.entry_path_issues(spec)
    assert [(i.kind, i.a) for i in errs] == [("entry_path", "st")] and "stamp" in errs[0].msg


def test_the_renderer_uses_the_same_entrance_caps():
    for s in ("const STAMP_FROM = 1.8", "const TAG_ZONE = [0, 0, 660, 82]", "const BRAND_ZONE = [1640, 1016, 1920, 1080]",
              "headroom: (id: string, x0: number, x1: number, y: number) => number",
              "growRoom: (id: string, b: [number, number, number, number]) => number", "c.growRoom(e.id"):
        assert s in TSX, s
    assert f"const DRAINED = {L.DRAINED}" in TSX and "peak - level >= DRAINED" in TSX
    assert L.STAMP_FROM == 1.8 and L.BANDS["tag"] == (0, 0, 660, 82) and L.BRAND == (1640, 1016, 1920, 1080)


# --- the empty tank ------------------------------------------------------------------------------------------------

def _tank(levels):
    tank = {"id": "t", "kind": "container", "x": 700, "y": 800, "h": 300, "label": "BAYONNE", "level": levels[0]}
    other = {"id": "b", "kind": "token", "glyph": "brick", "x": 1200, "y": 600, "label": "HAUPT"}
    states = [{"name": f"S{k}", **({"set": {"t": {"level": v}}} if k else {})} for k, v in enumerate(levels)]
    return _spec([tank, other], states)


def test_a_drained_tank_shows_its_high_water_mark():
    assert not L.empty_plate_issues(_tank([0.8, 0.05]))  # salad S5: the drain is the news


def test_a_sliver_that_never_stood_higher_is_an_empty_glass():
    assert [i.a for i in L.empty_plate_issues(_tank([0.05, 0.05]))] == ["t"]
    assert [i.a for i in L.empty_plate_issues(_tank([0.0, 0.0]))] == ["t"]
    assert [i.a for i in L.empty_plate_issues(_tank([0.3, 0.1]))] == ["t"]  # drained less than DRAINED, now ~empty
