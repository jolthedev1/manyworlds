"""Money Pipe parity audit (read only): the spine's sync and pacing rules measured on a render plan's money_pipe
shots, with the pipe's timing as renderer/src/kit/stage/MoneyPipe.tsx runs it (mirrored here, not imported), and the
spine's geometry rules on the stills' probe geometry (stills.mjs --geometry).

    python tools/pipe_parity.py PLAN.json [--geometry GEO.json] [--frames]

--frames prints the frames to render for the geometry pass (each shot's cut, its last landing and its last frame).
Nothing here changes the pipe; the fixes go to its owner.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from studio.planner.inputs import MONEY_PIPE_ELEMENTS  # noqa: E402
from studio.schemas import diagram_layout as L  # noqa: E402
from studio.schemas.diagram_layout import ShotEvent, SyncRow  # noqa: E402

FPS = 30
STATES = ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9"]
# MoneyPipe.tsx (as of this audit): the state table, the morph order, the part keys and the labels
PART_KEY = {"flights": "flightsW", "partner": "partnerW", "outlet": "outletDir", "level": "level", "contents": "contents",
            "exits": "exits", "box": "box", "valve": "valve", "ledger": "ledger", "ledger_gone": "ledgerGone",
            "ownership": "ownership", "locks": "locks", "thread": "thread", "door": "door", "dial": "dial", "cards": "cards",
            "grey": "grey", "gauge": "gauge"}
ORDER = {"built": 0, "flightsW": 0.05, "partnerW": 0.15, "outletDir": 0.35, "level": 0.5, "contents": 0.15, "exits": 0.1,
         "box": 0, "valve": 0, "divert": 0.25, "ledger": 0.1, "ledgerGone": 0, "ownership": 0.55, "locks": 0.35, "thread": 0,
         "door": 0.45, "dial": 0, "cards": 0.4, "copies": 0, "grey": 0.35, "gauge": 0}
ORDER_SPAN, MORPH_W, MORPH_LAND, SYNC_LAG = 0.55, 0.45, 0.78, 4   # MoneyPipe.tsx: the morph's constants
SMALL_KEYS = {"divert", "grey", "level", "flightsW", "partnerW"}  # thickness, fill, greying: nothing moves far
# the element a state-table key draws (its names: MONEY_PIPE_ELEMENTS aliases)
KEY_EL = {"flightsW": "flights", "partnerW": "partner", "outletDir": "outlet", "level": "reservoir", "contents": "box",
          "exits": "exits", "box": "box", "valve": "valve", "divert": "valve", "ledger": "ledger", "ledgerGone": "ledger",
          "ownership": "ownership", "locks": "thread", "thread": "thread", "door": "door", "dial": "dial", "cards": "card",
          "copies": "counter", "grey": "box", "gauge": "gauge", "built": "card"}
FOCI = {"all": [960, 470, 1], "machine": [941, 352, 1.02], "inlets": [600, 420, 1.4], "card": [330, 420, 1.9],
        "reservoir": [960, 410, 1.6], "exits": [960, 340, 1.55], "box": [980, 650, 1.55], "valve": [760, 520, 1.55],
        "ledger": [1420, 660, 1.6], "dial": [1340, 470, 1.35], "seal": [1500, 420, 1.55], "gauge": [960, 400, 1.75]}
STATE_FOCUS = {"S1": "machine", "S2": "machine"}
MOTION_FRAMES = {"hard_cut": 0, "crossfade": 12, "dip_to_black": 9, "whip": 10, "push": 22, "slide": 16}


def shape_of(s: str, exits_early: bool = False) -> dict:
    k = max(1, STATES.index(s) + 1 if s in STATES else 1)
    pandemic, lent = 2 <= k <= 7, 4 <= k <= 7
    return {"built": 1, "flightsW": 0.12 if pandemic else 1, "partnerW": 0.5 if pandemic else 1,
            "outletDir": -1 if pandemic else 1, "level": 0.42 if k == 1 else 0.7 if k >= 8 else 0.8,
            "contents": int(k >= 3), "exits": int(k >= 3 or exits_early), "box": int(k >= 3), "valve": int(k >= 4),
            "divert": int(lent), "ledger": int(k >= 4), "ledgerGone": int(k >= 8), "ownership": int(k >= 4),
            "locks": int(lent and k >= 5), "thread": int(lent and k >= 5), "door": int(k >= 5), "dial": int(k >= 6),
            "cards": int(k >= 6), "copies": int(k == 7), "grey": int(k >= 8), "gauge": int(k >= 9)}


def pipe_events(props: dict, sync: list[dict], dur: int, arr: int = 0, fps: int = FPS) -> list[ShotEvent]:
    """A money_pipe shot's changes, timed as MoneyPipe.tsx times them: every key of the state table that differs
    between from_state and state (hide held back, reveal played first), one morph of mDur placed so its first key
    reads as landed (MORPH_LAND of its MORPH_W window) SYNC_LAG after the land word, key k at ORDER[k] * ORDER_SPAN of
    it (no offsets when the word is on the cut; a part with its own targeted land lands on it); lights on their reveal
    syncs; the camera with the morph (or from the cut to the change when from_focus names one)."""
    state = props.get("state") if props.get("state") in STATES else "S1"
    build = not props.get("from_state")
    exits_from = props.get("exits") == "shown" or (bool(props.get("exits")) and props.get("from_state") != props.get("state"))
    to = shape_of(state, bool(props.get("exits")))
    fr = {**{k: 0 for k in to}, "outletDir": to["outletDir"]} if build else shape_of(props["from_state"], exits_from)
    for part in props.get("hide") or []:
        k = PART_KEY.get(part)
        if k:
            to[k] = fr[k]
    rev = set()
    for part in props.get("reveal") or []:
        k = PART_KEY.get(part)
        if k:
            fr[k] = 1 if k in ("outletDir", "flightsW", "partnerW") else 0.42 if k == "level" else 0
            rev.add(k)
    land_at = next((int(s["frame"]) for s in sync if s.get("event") == "land" and s.get("target") in (None, "")), None)
    mdur = round((2.4 if build else 1.3) * fps)
    changed = [k for k in to if fr[k] != to[k]]
    off = {k: 0 if k in rev else ORDER[k] * ORDER_SPAN for k in to}
    first_off = min((off[k] for k in changed), default=0)
    # the change finishes on its word (MoneyPipe.tsx: the first key reads as landed SYNC_LAG after the land word; a
    # word too near the cut clamps the start at 0 and plays every key at once)
    lead = round(mdur * (first_off + MORPH_W * MORPH_LAND))
    on_cut = not build and land_at is not None and land_at + SYNC_LAG < lead
    m0 = (4 - arr - 24 if arr > 0 and 4 < arr + 24 else 4) if build else max(0, land_at + SYNC_LAG - lead) \
        if land_at is not None else max(round(0.45 * fps), arr + 6)
    own = {}
    if not build:  # a part landed on its own word (`land` targeted at the part's name) lands on it
        for s in sync:
            k = PART_KEY.get(str(s.get("target") or ""))
            if s.get("event") == "land" and k in changed and k not in own:
                own[k] = max(0, int(s["frame"]) + SYNC_LAG - round(mdur * MORPH_W * MORPH_LAND))
    out = []
    for k in to:
        if fr[k] == to[k]:
            continue
        s0 = own.get(k, m0 + (0 if on_cut else round(mdur * off[k])))
        what = "enter" if fr[k] == 0 and to[k] == 1 else "exit" if fr[k] == 1 and to[k] == 0 else "move"
        if k == "ledgerGone":
            what = "exit" if to[k] else "enter"  # the ledger slides off the frame
        if k in SMALL_KEYS:
            what = "grey"  # a small change (thickness, fill, greying): pacing only
        out.append(ShotEvent(KEY_EL.get(k, k), "pipe", what, s0, s0 + round(mdur * MORPH_W * MORPH_LAND),
                             s0 + round(mdur * MORPH_W), land_at, 0.0, k == min(changed, key=lambda x: off[x])))
    merged: dict[str, ShotEvent] = {}  # one event per element: it lands when its first key does
    for e in out:
        m = merged.get(e.id)
        if m is None or e.land < m.land:
            merged[e.id] = ShotEvent(e.id, e.kind, e.what, e.start, e.land, max(e.settle, m.settle if m else 0), e.synced,
                                     e.travel, e.first or bool(m and m.first))
        else:
            m.settle, m.first = max(m.settle, e.settle), m.first or e.first
    out = list(merged.values())
    if build:  # a build is setup: the whole machine on the cut (done before the scene shows after a transition)
        out = [ShotEvent(e.id, e.kind, e.what, e.start, e.land, e.settle, None, e.travel, False) for e in out]
    rs = {str(s.get("target")): int(s["frame"]) for s in sync if s.get("event") == "reveal"}
    for j, i in enumerate(props.get("light") or []):
        r = rs.get(str(j), m0 + mdur + round((0.5 + 0.7 * j) * fps))
        out.append(ShotEvent(i, "pipe", "light", r - 2, r + 4, r + 4, rs.get(str(j))))
    f1 = props.get("cam") or FOCI.get(props.get("focus") or STATE_FOCUS.get(state, "all"), FOCI["all"])
    focus0 = props.get("from_focus") or (STATE_FOCUS.get(props["from_state"], "all") if props.get("from_state") else None)
    f0 = props.get("from_cam") or (props["cam"] if props.get("cam") and not props.get("from_focus") and not props.get("from_state")
                                   else FOCI.get(focus0 or props.get("focus") or STATE_FOCUS.get(state, "all"), FOCI["all"]))
    travel = ((f1[0] - f0[0]) ** 2 + (f1[1] - f0[1]) ** 2) ** 0.5 * max(f0[2], f1[2]) + 960 * abs(f1[2] / f0[2] - 1)
    if travel >= L.CAM_MIN_PX:
        if props.get("from_focus"):
            # across the scene; with a change on a word, arrived when the change starts (MoneyPipe.tsx camEnd)
            end = min(dur - 1, max(round(0.8 * fps), m0)) if not build and changed and land_at is not None else dur - 1
            out.append(ShotEvent("camera", "camera", "drift", 0, round(0.78 * end), end, None, travel))
        else:
            out.append(ShotEvent("camera", "camera", "camera", m0, m0 + round(0.78 * mdur), m0 + mdur, land_at, travel))
    return out


def pipe_names(labels: dict | None = None) -> dict[str, list[tuple[str, ...]]]:
    out = {}
    for eid, el in MONEY_PIPE_ELEMENTS.items():
        seqs = {tuple(a.lower().split()) for a in el.aliases}
        if labels and labels.get(eid):
            seqs |= {(t,) for t in L._toks(str(labels[eid])) if len(t) >= 4 and t not in L.SYNC_STOP}
        out[eid] = sorted(seqs)
    out["exits"] = sorted({q for k in ("exit:0", "exit:1", "exit:2", "exit:3") for q in out[k]} | {("exits",), ("fears",)})
    return out


def pipe_rows(props: dict, sync: list[dict], words: list[tuple[str, int]], dur: int, arr: int, shot: str) -> list[SyncRow]:
    """The spine's verdicts (diagram_layout.sync_rows) on a pipe shot's events."""
    names = pipe_names(props.get("labels"))
    rows = []
    for ev in pipe_events(props, sync, dur, arr):
        r = SyncRow(shot, ev, None)
        rows.append(r)
        if ev.kind == "camera":
            if ev.what != "drift":
                if ev.synced is None:
                    r.verdict = "unnamed" if ev.settle > L.CAM_FREE_S * FPS else "ok"
                else:
                    r.word, r.gap_land = ev.synced, (ev.land - ev.synced) / FPS
                    r.gap_start = (ev.start - ev.synced) / FPS
                    r.verdict = "late" if ev.land > ev.synced + L.SYNC_LATE_S * FPS else \
                        "loose" if ev.land > ev.synced + L.SYNC_TOL_S * FPS else "ok"
        elif ev.what in ("grey", "exit"):
            pass
        else:
            hits = L.said_at(words, names.get(ev.id, []))
            inside = [h for h in hits if -L.CUT_GRACE_S * FPS <= h < dur]
            prev = [h for h in hits if -3 * FPS <= h < -L.CUT_GRACE_S * FPS]
            named = inside[0] if inside else prev[-1] if prev else None
            w = ev.synced if ev.synced is not None and (named is None or ev.first or ev.what == "light") else named
            if ev.synced is not None and inside and ev.what == "light" and abs(named - ev.synced) > L.SYNC_LATE_S * FPS:
                r.verdict = "wrong_word"
            r.word = w
            if w is None or ev.synced is None and ev.start <= L.CUT_GRACE_S * FPS and named is not None and named > ev.land:
                r.word = None  # setup on the cut (a build), or a change nothing names
                r.verdict = "unnamed" if ev.start > L.CUT_GRACE_S * FPS else "ok"
            else:
                r.said = next((t for t, f in sorted(words, key=lambda x: abs(x[1] - w)) if abs(f - w) <= 3), "")
                r.gap_start, r.gap_land = (ev.start - w) / FPS, (ev.land - w) / FPS
                on_cut = ev.start <= 2 and (ev.land <= L.CUT_GRACE_S * FPS or w <= 2)
                if r.verdict == "ok":
                    if w < -L.CUT_GRACE_S * FPS:
                        r.verdict = "ok" if ev.start <= L.CUT_GRACE_S * FPS else "late"
                    elif ev.land < w - L.SYNC_EARLY_F:
                        r.verdict = "early"
                    elif ev.land > w + L.SYNC_LATE_S * FPS and not on_cut:
                        r.verdict = "late"
                    elif ev.land > w + L.SYNC_TOL_S * FPS and not on_cut:
                        r.verdict = "loose"
        if r.verdict in ("ok", "loose", "unnamed", "late") and ev.settle > dur and ev.what not in ("light", "drift"):
            r.verdict = "slow"
    return rows


def plan_rows(plan: dict) -> list[SyncRow]:
    fps = int(plan.get("fps") or FPS)
    words = [(w["text"], int(w["start_frame"])) for c in plan.get("captions") or [] for w in c.get("words") or []]
    rows = []
    for b in plan.get("beats") or []:
        g = b.get("graphic") or {}
        if g.get("component") != "money_pipe":
            continue
        t0, n = int(b["start_frame"]), int(b["duration_frames"])
        kind = b.get("transition_in") or "hard_cut"
        arr = 0 if kind == "hard_cut" else int(b.get("transition_frames") or MOTION_FRAMES.get(kind, 0))
        ws = [(t, f - t0) for t, f in words if t0 - 3 * fps <= f < t0 + n]
        rows += pipe_rows(g.get("props") or {}, b.get("sync") or [], ws, n, arr, b.get("id", ""))
    return rows


def render_frames(plan: dict) -> list[int]:
    """Each pipe shot's frames for the geometry pass: 2 frames in, its last landing (or the middle), its last frame."""
    out = []
    rows = plan_rows(plan)
    for b in plan.get("beats") or []:
        if (b.get("graphic") or {}).get("component") != "money_pipe":
            continue
        t0, n = int(b["start_frame"]), int(b["duration_frames"])
        lands = [r.ev.settle for r in rows if r.shot == b.get("id") and 0 < r.ev.settle < n - 1 and r.ev.kind != "camera"]
        out += [t0 + 2, t0 + (max(lands) if lands else n // 2), t0 + n - 1]
    return sorted(set(out))


# what each pipe label names (MoneyPipe.tsx PIPE_LABELS: label key -> the element it belongs to)
LABEL_EL = {"card": "card", "partner": "partner", "partner_sub": "partner", "flights": "flights", "program": "reservoir",
            "airline": "seal", "cash": "seal", "outlet": "outlet", "box": "box", "valve": "valve", "lenders": "ledger",
            "thread": "thread", "door": "door", "dial": "dial", "dial_sub": "dial", "gauge": "gauge", "gauge_value": "gauge",
            "counter_label": "counter", "exit:0": "exit:0", "exit:1": "exit:1", "exit:2": "exit:2", "exit:3": "exit:3"}
PIPE_LABELS = {"card": "YOUR CARD", "partner": "CHASE", "partner_sub": "BUYS MILES", "flights": "FLIGHTS", "program": "MILEAGEPLUS",
               "airline": "UNITED", "cash": "CASH", "outlet": "AWARD SEATS", "box": "CAYMAN CO.", "valve": "DAILY",
               "lenders": "LENDERS", "thread": "DEFAULT", "door": "NEW PROGRAM", "dial": "WHAT YOUR MILES BUY",
               "dial_sub": "FULL DISCRETION", "gauge": "OWED TO MEMBERS", "gauge_value": "$7.8B",
               "counter_label": "BORROWED AGAINST MILES", "exit:0": "DEVALUE", "exit:1": "MOVE MONEY", "exit:2": "SHUT DOWN",
               "exit:3": "BANKRUPTCY"}
TAG, BRAND, CAPTION = L.BANDS["tag"], L.BRAND, L.BANDS["caption"]
EDGE = 8.0


def _inter(a, b) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _cut(b) -> bool:
    return b[0] < -1 or b[1] < -1 or b[2] > 1921 or b[3] > 1081


def element_boxes(fr: dict, labels: dict | None) -> dict[str, list]:
    """Each pipe element's screen boxes in a probed frame: its [data-part] group and the texts of its labels."""
    names = {**PIPE_LABELS, **(labels or {})}
    by_text = {}
    for k, v in names.items():
        if v and k in LABEL_EL:
            by_text.setdefault(str(v).upper(), LABEL_EL[k])
    out: dict[str, list] = {}
    for p in fr.get("parts") or []:
        out.setdefault(p["part"], []).append(p["box"])
    for t in fr.get("texts") or []:
        if t.get("role") != "graphic" or t.get("opacity", 1) < 0.3:
            continue
        el = by_text.get(str(t["text"]).upper()) or (t["name"].split("@")[1].split("#")[0] if "@" in t["name"] else None)
        if el:
            out.setdefault(el, []).append(t["ink"])
    return out


def _ink_near(fr: dict, box, pad: float, own: list) -> bool:
    """Ink (the probe's 40px balance grid) within `pad` of `box`, outside the label's own texts."""
    bal = fr.get("balance") or {}
    cell, w = bal.get("cell", 40), bal.get("w", 48)
    for idx, n in bal.get("m") or []:
        if n < 12:  # a few pixels of ink: grain, not a drawing
            continue
        x0, y0 = (idx % w) * cell, (idx // w) * cell
        c = (x0, y0, x0 + cell, y0 + cell)
        if not _inter(c, (box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad)):
            continue
        if any(max(0, min(c[2], o[2]) - max(c[0], o[0])) * max(0, min(c[3], o[3]) - max(c[1], o[1])) > 0.3 * cell * cell
               for o in own):
            continue  # a cell mostly a word's own ink
        return True
    return False


def geo_rows(plan: dict, geo: dict) -> list[tuple[str, str, int, str, float]]:
    """The spine's geometry rules on the probed pipe frames: (rule, shot, frame, what, badness)."""
    beats = [b for b in plan.get("beats") or [] if (b.get("graphic") or {}).get("component") == "money_pipe"]
    out = []
    for fk, fr in (geo.get("frames") or {}).items():
        f = int(fk)
        b = next((x for x in beats if x["start_frame"] <= f < x["start_frame"] + x["duration_frames"]), None)
        if b is None:
            continue
        props = b["graphic"]["props"]
        sid, rel = b["id"], f - b["start_frame"]
        when = "cut" if rel <= 2 else "end" if rel >= b["duration_frames"] - 1 else "landed"
        els = element_boxes(fr, props.get("labels"))
        lit = [i for i in props.get("light") or [] if i in els]
        for el, boxes in els.items():
            u = (min(x[0] for x in boxes), min(x[1] for x in boxes), max(x[2] for x in boxes), max(x[3] for x in boxes))
            vis = (max(0, u[0]), max(0, u[1]), min(1920, u[2]), min(1080, u[3]))
            if vis[2] <= vis[0] or vis[3] <= vis[1]:
                continue  # off the frame whole: not drawn here
            if _cut(u):
                gone = 1 - (vis[2] - vis[0]) * (vis[3] - vis[1]) / max(1.0, (u[2] - u[0]) * (u[3] - u[1]))
                out.append(("lit_cut" if el in lit else "part_cut", sid, f, f"{el} ({when}) {gone:.0%} off the frame", gone))
            for zn, z in (("chapter tag", TAG), ("brand mark", BRAND)):
                for x in boxes:
                    if _inter(x, z):
                        out.append(("entry_path", sid, f, f"{el} ({when}) under the {zn}", 1.0))
                        break
        for el in lit:  # weak_spot: a lit actor too small to read as the subject
            u = els[el]
            area = sum((x[2] - x[0]) * (x[3] - x[1]) for x in u) / (1920 * 1080)
            side = max(max(x[2] for x in u) - min(x[0] for x in u), max(x[3] for x in u) - min(x[1] for x in u))
            if area < L.WEAK_SHARE and side < L.WEAK_SIDE_PX and when != "cut":
                out.append(("weak_spot", sid, f, f"{el} lit at {area:.2%} of the frame, {side:.0f}px", 1 - area / L.WEAK_SHARE))
        for t in fr.get("texts") or []:  # adrift: a part's name with no drawing within an em of it
            if t.get("role") != "graphic" or t.get("opacity", 1) < 0.5 or _cut(t["ink"]):
                continue
            own = [x["ink"] for x in fr["texts"] if x.get("role") == "graphic"]
            if not _ink_near(fr, t["ink"], 1.2 * t["px"], own):
                out.append(("adrift", sid, f, f"\"{t['text']}\" ({when}) has no drawing within 1.2 em", 1.0))
    return out


def main(argv: list[str]) -> int:
    from studio.diagrams import sync_report
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--frames", action="store_true")
    ap.add_argument("--geometry")
    a = ap.parse_args(argv)
    plan = json.loads(Path(a.plan).read_text())
    if a.geometry:
        rows = geo_rows(plan, json.loads(Path(a.geometry).read_text()))
        by = {}
        for rule, sid, f, what, bad in rows:
            by.setdefault(rule, {}).setdefault(sid, []).append((bad, f, what))
        for rule, shots in sorted(by.items()):
            print(f"{rule:10s} {len(shots):2d} shots: " + ", ".join(sorted(shots)))
            for sid, xs in sorted(shots.items()):
                bad, f, what = max(xs)
                print(f"    {sid} @{f}: {what}")
        return 0
    if a.frames:
        print(",".join(str(f) for f in render_frames(plan)))
        return 0
    rows = plan_rows(plan)
    print(sync_report(rows, int(plan.get("fps") or FPS)))
    print("verdicts by event:", dict(Counter((r.ev.what if r.ev.what in ("light", "camera", "drift") else "part", r.verdict) for r in rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
