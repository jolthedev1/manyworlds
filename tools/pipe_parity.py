"""Money Pipe parity audit: the shared diagram rules (studio/schemas/diagram_geometry.py) on a render plan's
money_pipe shots. The pipe's timing, camera and parts come from the analytic mirror of
renderer/src/kit/stage/MoneyPipe.tsx in diagram_geometry (pipe_events, pipe_scene); a probed render's frames
(stills.mjs --geometry) go through its probe adapter (probe_scene).

    python tools/pipe_parity.py PLAN.json [--replan] [--no-fade] [--geometry GEO.json] [--frames]

--replan scores the cameras today's planner would give the shots (framing.pipe_cam) in place of the plan's own;
--no-fade shows what the planner's cameras alone frame (MoneyPipe's camera fade hides a part they carry past an
edge); --frames prints each shot's cut, last landing and last frame (for a probe); --geometry scores probed frames.
Nothing here changes the pipe; the fixes go to its owner.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from studio.schemas import diagram_geometry as G  # noqa: E402
from studio.schemas.diagram_geometry import (MORPH_LAND, MORPH_W, ORDER_SPAN, PIPE_ORDER, PIPE_PART_KEY,  # noqa: E402,F401
                                             PIPE_STATES, SyncRow, pipe_events, pipe_names, pipe_shape)

FPS = 30
SYNC_LAG = G.PIPE_SYNC_LAG
ORDER, PART_KEY, STATES, shape_of = PIPE_ORDER, PIPE_PART_KEY, PIPE_STATES, pipe_shape


def pipe_rows(props: dict, sync: list[dict], words: list[tuple[str, int]], dur: int, arr: int, shot: str) -> list[SyncRow]:
    """The shared verdicts (diagram_geometry.event_rows) on a pipe shot's events."""
    return G.pipe_rows(props, sync, words, dur, arr, shot, FPS)


def plan_rows(plan: dict) -> list[SyncRow]:
    return G.pipe_audit(G.plan_pipe_shots(plan), int(plan.get("fps") or FPS))["rows"]


def render_frames(plan: dict) -> list[int]:
    """Each pipe shot's frames for a probe: 2 frames in, its last landing (or the middle), its last frame."""
    out = []
    fps = int(plan.get("fps") or FPS)
    for s, b in zip(G.plan_pipe_shots(plan), [b for b in plan.get("beats") or []
                                              if (b.get("graphic") or {}).get("component") == "money_pipe"], strict=True):
        n = s["dur"]
        lands = [e.settle for e in pipe_events(s["props"], s["sync"], n, s["arr"], fps)
                 if 0 < e.settle < n - 1 and e.kind != "camera"]
        out += [b["start_frame"] + 2, b["start_frame"] + (max(lands) if lands else n // 2), b["start_frame"] + n - 1]
    return sorted(set(out))


def geo_rows(plan: dict, geo: dict) -> list[tuple[str, str, int, str, float]]:
    """The shared geometry rules on probed pipe frames (diagram_geometry.probe_scene, scene_findings):
    (rule, shot, frame, what, badness)."""
    beats = [b for b in plan.get("beats") or [] if (b.get("graphic") or {}).get("component") == "money_pipe"]
    out = []
    for fk, fr in (geo.get("frames") or {}).items():
        f = int(fk)
        b = next((x for x in beats if x["start_frame"] <= f < x["start_frame"] + x["duration_frames"]), None)
        if b is None:
            continue
        props = b["graphic"]["props"]
        rel = f - b["start_frame"]
        when = "cut" if rel <= 2 else "end" if rel >= b["duration_frames"] - 1 else "landed"
        parts, focus, gone, lit = G.probe_scene(fr)
        lit |= {i for i in props.get("light") or [] if i in parts}
        for rule, part, what in G.scene_findings(parts, focus, gone, lit):
            out.append((rule, b["id"], f, f"{part} ({when}) {what}", 1.0))
    return out


def main(argv: list[str]) -> int:
    from studio.diagrams import sync_report
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--frames", action="store_true")
    ap.add_argument("--geometry")
    ap.add_argument("--replan", action="store_true")
    ap.add_argument("--no-fade", action="store_true")
    a = ap.parse_args(argv)
    plan = json.loads(Path(a.plan).read_text())
    if a.frames:
        print(",".join(str(f) for f in render_frames(plan)))
        return 0
    if a.geometry:
        rows = geo_rows(plan, json.loads(Path(a.geometry).read_text()))
    else:
        shots = G.plan_pipe_shots(plan)
        audit = G.pipe_audit(G.replan_pipe_cams(shots) if a.replan else shots, int(plan.get("fps") or FPS), not a.no_fade)
        print(sync_report(audit["rows"], int(plan.get("fps") or FPS)))
        print("verdicts:", dict(Counter(r.verdict for r in audit["rows"])))
        faded = sorted({(s, i) for s, _f, i in audit["faded"]})
        print(f"faded {len(faded)}: " + ", ".join(f"{s} {i}" for s, i in faded))
        rows = [(r, s, f, f"{i} {w}", 1.0) for r, s, f, i, w in audit["geo"]]
    by: dict[str, dict] = {}
    for rule, sid, f, what, bad in rows:
        by.setdefault(rule, {}).setdefault(sid, []).append((bad, f, what))
    for rule, shots_ in sorted(by.items()):
        print(f"{rule:13s} {len(shots_):2d} shots: " + ", ".join(sorted(shots_)))
        for sid, xs in sorted(shots_.items()):
            bad, f, what = max(xs)
            print(f"    {sid} @{f}: {what}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
