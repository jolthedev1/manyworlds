"""Round 18: the component-agnostic checker (studio/schemas/diagram_geometry.py): the spine's rules on generic geometry,
the spine as one adapter (diagram_layout keeps its names), the Money Pipe as another (an analytic mirror of
MoneyPipe.tsx), and rendered frames as a third (the probe adapter)."""
from __future__ import annotations

from pathlib import Path

from studio.schemas import diagram_geometry as G
from studio.schemas import diagram_layout as L

ROOT = Path(__file__).resolve().parent.parent
TSX = (ROOT / "renderer/src/kit/stage/MoneyPipe.tsx").read_text()


def test_the_spine_keeps_its_names():
    # the spine's checks are the generic ones: one implementation, importable from both modules
    assert L.Issue is G.Issue and L.ShotEvent is G.ShotEvent and L.SyncRow is G.SyncRow
    assert L.balance is G.balance and L.flows_from_off is G.flows_from_off and L.dim_crop is G.dim_crop
    assert L._cut is G.cut and L._band_of is G.band_of and L._framed_cut is G.framed_cut and L.to_screen is G.to_screen
    assert L.BANDS is G.BANDS and L.BRAND is G.BRAND and L.SYNC_LATE_S == G.SYNC_LATE_S


def test_the_pipe_mirror_matches_the_tsx():
    # diagram_geometry mirrors MoneyPipe.tsx's state table, morph, camera and fade; if the pipe changes, so must it
    for name, v in (("ORDER_SPAN", G.ORDER_SPAN), ("MORPH_W", G.MORPH_W), ("MORPH_LAND", G.MORPH_LAND),
                    ("SYNC_LAG", G.PIPE_SYNC_LAG), ("EDGE_FADE_PX", G.PIPE_EDGE_FADE_PX)):
        assert f"const {name} = {v};" in TSX, name
    assert "const mDur = build ? Math.round(2.4 * fps) : Math.round(1.3 * fps);" in TSX
    assert "const lead = Math.round(mDur * (firstOff + MORPH_W * MORPH_LAND));" in TSX
    assert "Math.max(Math.round(0.8 * fps), m0))" in TSX  # camEnd: a from_focus drift arrives by the change
    assert "const ccy = Math.min(1080 - halfH, Math.max(halfH - 40, cy));" in TSX
    assert "export const EDGE_FADE_PX = 12;" in TSX and "return clamp01(m / EDGE_FADE_PX);" in TSX
    assert f"const LEDGER_FADE = {G.PIPE_LEDGER_FADE};" in TSX and "easeIO(sh.ledgerGone) / LEDGER_FADE" in TSX
    assert "bottom: 880, tag: [0, 0, 660, 82], brand: [1640, 1016, 1920, 1080]" in TSX
    assert "valve: 0, divert: 0.25, ledger: 0.1" in TSX and "door: 0.45" in TSX and "ownership: 0.55" in TSX
    for k, (x, y, z) in G.PIPE_FOCI.items():
        assert f"{k}: [{x}, {y}, {z}]" in TSX, k
    # land:<element>: the planner's element ids time every key their element draws, the earlier word winning
    for k, el in G.PIPE_KEY_EL.items():
        assert f"{k}: '{el}'" in TSX, k
    for part, k in G.PIPE_PART_KEY.items():
        assert f"{part}: '{k}'" in TSX, part
    assert "if (changed.includes(key) && (ownLand[key] === undefined || at < ownLand[key]!)) ownLand[key] = at;" in TSX
    assert "const at = Math.max(0, w + SYNC_LAG - Math.round(mDur * MORPH_W * MORPH_LAND));" in TSX


def _scene():
    return {"seal": G.Part("seal", shapes=[(1800, 380, 2030, 610)], lit=True),
            "flights": G.Part("flights", shapes=[(500, 40, 700, 120)]),
            "card": G.Part("card", shapes=[(300, 400, 400, 470)], words=[G.Text("YOUR CARD", (290, 480, 410, 505))]),
            "pipe": G.Part("pipe", "flow", lines=[([(-400, 300), (300, 430)], 6)], content=False)}


def test_the_generic_rules_on_a_scene():
    found = {(r, i) for r, i, _ in G.scene_findings(_scene(), [960, 540, 1], lit={"seal"})}
    assert ("lit_cut", "seal") in found          # a lit part the frame crops
    assert ("zone", "flights") in found          # under the chapter tag
    assert ("line_from_off", "pipe") in found    # a pipe running in from off the frame
    assert ("cut", "card") not in found          # whole in the frame
    # gone (faded) parts are not drawn: no cut, and a line to one comes from nowhere
    found = {(r, i) for r, i, _ in G.scene_findings(_scene(), [960, 540, 1], gone={"seal"}, lit={"seal"})}
    assert ("lit_cut", "seal") not in found


def test_entry_breach_and_hang_gap():
    rest = (700, 200, 800, 260)
    assert G.entry_breach((600, 40, 700, 100), rest, False) == "crosses the chapter tag"
    assert G.entry_breach((1880, 300, 1960, 360), (1700, 300, 1780, 360), False) == "leaves the frame"
    assert G.entry_breach((1880, 300, 1960, 360), (1700, 300, 1780, 360), True) is None
    dx, dy, side, reach = G.hang_gap((100, 200, 140, 240), (90, 100, 200, 130), True)
    assert dy == 70 and side == 0 and reach == 0.35 * 40


def test_a_pipe_change_lands_on_its_word():
    # S3 -> S4 on "rent" at frame 52: the valve reads as landed SYNC_LAG after it; LENDERS said later lands early
    rows = {r.ev.id: r for r in G.pipe_rows({"state": "S4", "from_state": "S3"}, [{"frame": 52, "event": "land"}],
                                            [("rent", 52), ("lenders", 70)], 150, 0, "u1")}
    assert rows["valve"].ev.land == 56 and rows["valve"].verdict == "ok"
    assert rows["ledger"].verdict == "early"
    # a build is setup (on the cut by design), whatever is said
    assert all(r.verdict == "ok" for r in G.pipe_rows({"state": "S1"}, [{"frame": 32, "event": "land"}],
                                                       [("card", 60)], 120, 12, "u0"))
    # the shared land syncs time the ledger to its own word
    sync = G.land_syncs(G.pipe_events({"state": "S4", "from_state": "S3"}, [{"frame": 52, "event": "land"}], 150),
                        G.pipe_names(), [{"frame": 52, "event": "land"}], [("rent", 52), ("lenders", 70)], 150)
    assert {"frame": 70, "event": "land", "target": "ledger"} in sync
    evs = {e.id: e for e in G.pipe_events({"state": "S4", "from_state": "S3"}, sync, 150)}
    assert evs["ledger"].land == 74


def test_the_pipe_scene_fades_what_the_camera_cuts():
    # S2 on the inlets camera: the seal runs off the right edge; the kit fades it (gone), the camera alone cuts it
    props = {"state": "S2", "from_state": "S2", "cam": [750.3, 376.0, 1.2]}
    parts, f, gone, _ = G.pipe_scene(props, [], 90, 80)
    assert "seal" in gone
    found = {(r, i) for r, i, _ in G.scene_findings(parts, f, gone)}
    assert ("cut", "seal") not in found
    parts, f, gone, _ = G.pipe_scene(props, [], 90, 80, fade=False)
    assert not gone and ("cut", "seal") in {(r, i) for r, i, _ in G.scene_findings(parts, f)}
    # the wide machine: nothing cut, nothing under the chrome
    parts, f, gone, _ = G.pipe_scene({"state": "S3", "from_state": "S3"}, [], 90, 80)
    assert not {r for r, _i, _w in G.scene_findings(parts, f, gone)} & {"cut", "lit_cut", "zone"}


def test_the_probe_adapter():
    fr = {"parts": [{"part": "seal", "box": [1800, 380, 2030, 610]}],
          "texts": [{"text": "UNITED", "role": "graphic", "name": "text#c", "px": 37, "ink": [1850, 640, 1990, 668]},
                    {"text": "CHASE", "role": "graphic", "name": "text@partner#c", "px": 30, "ink": [450, 470, 590, 500]}],
          "lines": [{"from": "partner", "to": "reservoir", "pts": [[-200, 380], [700, 380]]}]}
    parts, f, gone, lit = G.probe_scene(fr)
    assert f == [960.0, 540.0, 1.0] and not gone and not lit
    assert [w.text for w in parts["partner"].words] == ["CHASE"]
    found = {(r, i) for r, i, _ in G.scene_findings(parts, f, gone, {"seal"})}
    assert ("lit_cut", "seal") in found and any(r == "line_from_off" for r, _ in found)
