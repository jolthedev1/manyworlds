"""Round 16 of the spine sweep: a glyph alone never names a part (ep02 u076: "the companion seat" landed Vroom's
seats); a part nothing names is setup, built on the cut (named_lands); the camera arrives with the state's word, or
with none within CAM_FREE_S of the cut, and the sync audit measures it; the audit is frozen in the diagram eval."""
from __future__ import annotations

from pathlib import Path

from studio.schemas import diagram_layout as L
from studio.schemas.diagram import DiagramSpec

ROOT = Path(__file__).resolve().parent.parent
TSX = (ROOT / "renderer/src/kit/stage/SpineDiagram.tsx").read_text()
FPS = 30


def _spec(elements, states, foci=None):
    return L.compile_spec(DiagramSpec.model_validate({"id": "t", "fit": False, "elements": elements, "states": states,
                                                      **({"foci": foci} if foci else {})}))


def test_a_glyph_alone_never_names_a_part():
    spec = _spec([{"id": "companion", "kind": "token", "glyph": "seat", "x": 600, "y": 500},
                  {"id": "vroom_g", "kind": "group", "x": 1300, "y": 500},
                  {"id": "vseat1", "kind": "token", "glyph": "seat", "x": 0, "y": 0, "parent": "vroom_g"},
                  {"id": "seat1", "kind": "token", "glyph": "seat", "x": 900, "y": 500}], [{"name": "S1"}])
    names = L.part_names(spec)
    words = [("the", 0), ("companion", 10), ("seat", 20), ("Vroom", 40)]
    assert L.said_at(words, names["vseat1"]) == [40]           # by its group's name, not "seat"
    assert L.said_at(words, names["seat1"]) == [20]            # its id says seat
    assert L.said_at(words, names["companion"]) == [10]
    assert L.said_at([("tickets", 5)], L.part_names(spec, {"seat1": ["tickets"]})["seat1"]) == [5]  # the story's alias


def _state_change():
    return _spec([{"id": "card", "kind": "token", "glyph": "card", "x": 960, "y": 300, "text": "PASS"},
                  {"id": "brick", "kind": "token", "glyph": "brick", "x": 500, "y": 600, "text": "$250K", "enter": "S2"},
                  {"id": "bolt", "kind": "token", "glyph": "lock", "x": 1300, "y": 600, "enter": "S2"},
                  {"id": "bolt2", "kind": "token", "glyph": "lock", "x": 1400, "y": 600, "enter": "S2"}],
                 [{"name": "S1"}, {"name": "S2"}])


def test_a_part_nothing_names_is_built_on_the_cut():
    spec = _state_change()
    props = {"state": "S2", "from_state": "S1"}
    words = [("so", 0), ("they", 30), ("paid", 50), ("$250,000", 60), ("upfront", 80)]
    rows = {r.ev.id: r for r in L.sync_rows(spec, props, [{"frame": 60, "event": "land"}], words, 150)}
    assert rows["bolt"].verdict == "unnamed" and rows["brick"].verdict == "ok"
    sync = L.named_lands(spec, props, [{"frame": 60, "event": "land"}], words, 150)
    evs = {e.id: e for e in L.shot_events(spec, props, sync, 150)}
    assert evs["bolt"].start <= L.CUT_GRACE_S * FPS and evs["bolt2"].start <= L.CUT_GRACE_S * FPS
    assert evs["brick"].land == 60 + L.SYNC_LAG_F  # the state's word still lands its first change
    assert all(r.verdict == "ok" for r in L.sync_rows(spec, props, sync, words, 150))


def _pan():
    return _spec([{"id": "x", "kind": "token", "glyph": "seal", "x": 700, "y": 500, "label": "SEAL"},
                  {"id": "y", "kind": "token", "glyph": "doc", "x": 1300, "y": 500, "label": "RECEIPT", "enter": "S2"}],
                 [{"name": "S1", "focus": "a"}, {"name": "S2", "focus": "b"}, {"name": "S3", "focus": "c"}],
                 {"a": [960, 540, 1], "b": [1300, 540, 1.0], "c": [960, 540, 0.7]})


def _cam(evs):
    return next(e for e in evs if e.kind == "camera")


def test_the_camera_arrives_with_the_word():
    spec = _pan()
    cam = _cam(L.shot_events(spec, {"state": "S2", "from_state": "S1"}, [{"frame": 60, "event": "land"}], 120))
    assert cam.what == "camera" and cam.land == 60 + L.SYNC_LAG_F and cam.settle - cam.start == round(L.CAM_S * FPS)
    rows = [r for r in L.sync_rows(spec, {"state": "S2", "from_state": "S1"}, [{"frame": 60, "event": "land"}],
                                   [("receipt", 60)], 120) if r.ev.kind == "camera"]
    assert rows[0].verdict == "ok"


def test_a_camera_on_no_word_is_done_in_the_first_second():
    cam = _cam(L.shot_events(_pan(), {"state": "S2", "from_state": "S1"}, [], 120))
    assert cam.start == 0 and cam.settle <= L.CAM_FREE_S * FPS


def test_a_pull_out_lands_by_the_change():
    cam = _cam(L.shot_events(_pan(), {"state": "S3", "from_state": "S2"}, [{"frame": 60, "event": "land"}], 120))
    assert cam.what == "pull" and cam.settle <= 60 + L.SYNC_LAG_F


def test_the_renderer_times_the_camera_as_the_audit_does():
    for s in (f"const CAM_S = {L.CAM_S};", f"const CAM_LAND = {L.CAM_LAND};", f"const CAM_FREE = {L.CAM_FREE_S};",
              "landAt + SYNC_LAG + focusAtF - Math.round(CAM_LAND * camLen)", "easeIO(clamp01((frame - camStart) / Math.max(1, camLen)))"):
        assert s in TSX, s


def test_the_ep02_sync_audit_is_frozen():
    from studio.evals.diagram import case_spine_sync
    v = case_spine_sync().values()
    assert v["named.spoilers"] == 0 and v["named.late"] == 0 and v["named.unnamed_late"] == 0
    assert v["named.named_land_p90_s"] <= L.SYNC_TOL_S and v["planned.named_land_p90_s"] <= L.SYNC_TOL_S
