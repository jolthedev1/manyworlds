"""Round 17: the spine's rules measured on the Money Pipe (tools/pipe_parity.py, over diagram_geometry since round
18): its morph timed as MoneyPipe.tsx times it, against the words; its probed frames against the shared rules."""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("pipe_parity", ROOT / "tools" / "pipe_parity.py")
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)
TSX = (ROOT / "renderer/src/kit/stage/MoneyPipe.tsx").read_text()


def test_the_mirror_matches_the_pipe():
    # the audit mirrors MoneyPipe.tsx's morph; if the pipe's timing changes, so must the mirror
    assert "const mDur = build ? Math.round(2.4 * fps) : Math.round(1.3 * fps);" in TSX
    assert "const offOf = (key: keyof Shape) => (revealed.has(key) ? 0 : ORDER[key] * ORDER_SPAN);" in TSX
    assert "const lead = Math.round(mDur * (firstOff + MORPH_W * MORPH_LAND));" in TSX
    assert "landAt + SYNC_LAG - lead" in TSX and "sync.targetFrame('land', part)" in TSX
    for name, v in (("ORDER_SPAN", P.ORDER_SPAN), ("MORPH_W", P.MORPH_W), ("MORPH_LAND", P.MORPH_LAND), ("SYNC_LAG", P.SYNC_LAG)):
        assert f"const {name} = {v};" in TSX, name
    assert "valve: 0, divert: 0.25, ledger: 0.1" in TSX and "door: 0.45" in TSX


def test_a_pipe_change_lands_on_its_word():
    # S3 -> S4 on "rent" at frame 52: the valve reads as landed SYNC_LAG after the word (was: it STARTED on the word
    # and landed 0.46 s late; kit round 13 ported the spine's r15 rule)
    evs = {e.id: e for e in P.pipe_events({"state": "S4", "from_state": "S3"}, [{"frame": 52, "event": "land"}], 150)}
    assert evs["valve"].land == 52 + 4 and evs["valve"].start == 52 + 4 - round(39 * 0.45 * 0.78)
    rows = {r.ev.id: r for r in P.pipe_rows({"state": "S4", "from_state": "S3"}, [{"frame": 52, "event": "land"}],
                                             [("rent", 52), ("lenders", 70)], 150, 0, "u1")}
    assert rows["valve"].verdict == "ok" and rows["ledger"].verdict == "early"
    # a part with its own word lands on it; a word on the cut plays every key at once
    evs = {e.id: e for e in P.pipe_events({"state": "S4", "from_state": "S3"},
                                          [{"frame": 52, "event": "land"}, {"frame": 90, "event": "land", "target": "ledger"}], 150)}
    assert evs["ledger"].land == 94
    evs = {e.id: e for e in P.pipe_events({"state": "S4", "from_state": "S3"}, [{"frame": 2, "event": "land"}], 150)}
    assert evs["valve"].start == evs["ledger"].start == 0


def test_a_build_is_setup():
    rows = P.pipe_rows({"state": "S1"}, [{"frame": 32, "event": "land"}], [("swipe", 32)], 120, 12, "u0")
    assert all(r.verdict == "ok" for r in rows)


def test_geometry_rules_on_a_probed_frame():
    plan = {"beats": [{"id": "u1", "start_frame": 100, "duration_frames": 60,
                       "graphic": {"component": "money_pipe", "props": {"state": "S1", "light": ["seal"]}}}]}
    frame = {"texts": [{"text": "FLIGHTS", "role": "graphic", "name": "text#c", "px": 32, "opacity": 1,
                        "ink": [520, 50, 680, 75]},
                       {"text": "UNITED", "role": "graphic", "name": "text#c", "px": 37, "opacity": 1,
                        "ink": [1850, 640, 2010, 668]}],
             "parts": [{"part": "seal", "box": [1800, 380, 2030, 610]}], "balance": {"cell": 40, "w": 48, "m": []}}
    rows = P.geo_rows(plan, {"frames": {"130": frame}})
    kinds = {(r[0], r[3].split()[0]) for r in rows}
    # the probe adapter: the seal (its UNITED inside) cut while lit, FLIGHTS under the chapter tag
    assert ("lit_cut", "seal") in kinds and ("zone", "text:FLIGHTS") in kinds
