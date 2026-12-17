"""SFX placer: reads the render plan and the cue sheet and decides every sound effect.

Rules (restraint first: a documentary is not a trailer):

- **Reveal hits** come from the cue sheet (`treat == "hit"`): an impact on the word, a riser ending on it.
- **Numbers**: a `pop` count lands with a soft thock on its land frame; a `roll` count gets ticks that
  slow with the counter and a settle tone on the final value.
- **Bars and comparisons**: a quiet pop per revealed bar (sync `reveal` frames), stepping up in pitch.
- **Documents**: paper as the filing slides in; a marker stroke on each `highlight` sync.
- **Maps**: a thin zip while a route draws; a whoosh on the camera move.
- **Lower thirds / callouts**: a two-note blip as they enter.
- **Cuts**: a whoosh only where the picture changes *kind* (footage to graphic and back) or on a
  crossfade/whip, never more than one every `whoosh_gap` seconds, never on top of a hit.
- **Title cards**: a soft sub drop. **End card**: sub drop + settle tone.

Nothing lands within `min_gap` of a stronger effect. Levels are relative (dBFS of the effect before the
mix); the mix ducks the whole SFX bus a little under the voice.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from .cues import CueSheet

# kind -> (priority, gain dB)
LEVELS = {"impact": (10, -9.0), "riser": (9, -19.0), "sub_drop": (8, -14.0), "pop": (6, -20.0),
          "tick_roll": (6, -25.0), "ding": (5, -24.0), "paper": (5, -21.0), "marker": (4, -24.0),
          "whoosh": (3, -24.0), "zip": (3, -27.0), "blip": (2, -28.0)}


@dataclass
class Placement:
    kind: str
    at: float
    gain_db: float
    seed: int = 0
    seconds: float | None = None   # for designs with a length (tick_roll, riser, zip)
    why: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


def _graphic_kind(b: dict) -> str:
    return "graphic" if b.get("kind") == "graphic" else "footage"


def place_sfx(plan: dict, sheet: CueSheet | None = None, *, min_gap: float = 0.25, whoosh_gap: float = 12.0,
              riser_s: float = 2.2) -> list[Placement]:
    fps = plan.get("fps", 30)
    beats = plan.get("beats", [])
    out: list[Placement] = []
    seed = 0

    def add(kind: str, at: float, why: str, **kw) -> None:
        nonlocal seed
        seed += 1
        out.append(Placement(kind, round(max(0.0, at), 3), kw.pop("gain_db", LEVELS[kind][1]), seed, why=why, **kw))

    hits = sheet.hit_times() if sheet else []
    for h in hits:
        add("impact", h, "reveal hit (cue sheet)")
        add("riser", h - riser_s, "into the reveal", seconds=riser_s)
    last_whoosh = -99.0
    for i, b in enumerate(beats):
        t0 = b["start_frame"] / fps
        dur = b["duration_frames"] / fps
        g = b.get("graphic") or {}
        comp = g.get("component", "")
        props = g.get("props") or {}
        sync = b.get("sync") or []
        prev = beats[i - 1] if i else None
        # cuts: whoosh only on a change of kind, or a soft transition
        tr = b.get("transition_in", "hard_cut")
        changes_kind = prev is not None and _graphic_kind(prev) != _graphic_kind(b)
        if i and (tr in ("whip", "crossfade", "push") or changes_kind) and t0 - last_whoosh >= whoosh_gap \
                and not any(abs(h - t0) < 1.5 for h in hits):
            add("whoosh", t0 - 0.3, f"{b['id']}: {'kind change' if changes_kind else tr}")
            last_whoosh = t0
        land = next((s["frame"] / fps for s in sync if s.get("event") == "land"), None)
        if comp in ("big_number", "hero_number", "comparison", "bar_chart"):
            count = props.get("count", "pop")
            land_t = t0 + (land if land is not None else min(0.3 * dur, 0.75))
            if comp == "bar_chart":
                reveals = [t0 + s["frame"] / fps for s in sync if s.get("event") == "reveal"]
                for k, rt in enumerate(reveals or [t0 + 0.5]):
                    add("pop", rt, f"{b['id']}: bar {k + 1} reveals", gain_db=LEVELS["pop"][1] - 2 + k)
            elif count == "roll":
                roll = min(0.9, max(0.4, land_t - t0 - 0.05))
                add("tick_roll", land_t - roll, f"{b['id']}: count-up", seconds=roll)
            else:
                add("pop", land_t, f"{b['id']}: number lands")
        elif comp == "document":
            add("paper", t0 + 0.05, f"{b['id']}: the filing slides in")
            for s in sync:
                if s.get("event") == "highlight":
                    add("marker", t0 + s["frame"] / fps, f"{b['id']}: highlight")
        elif comp == "route_map":
            draw = float(props.get("draw_seconds", 1.2))
            add("zip", t0 + 0.2, f"{b['id']}: route draws", seconds=draw)
            if "move_start_s" in props:
                add("whoosh", t0 + float(props["move_start_s"]) - 0.1, f"{b['id']}: camera move", gain_db=-27.0)
        elif comp == "title_card":
            if b["id"] == beats[-1]["id"] or "end" in b["id"]:
                add("sub_drop", t0, f"{b['id']}: end card")
                add("ding", t0 + 0.4, f"{b['id']}: end card settles")
            else:
                add("sub_drop", t0, f"{b['id']}: title card", gain_db=-17.0)
        for ov in b.get("graphic_overlays") or []:
            c = ov.get("component")
            at = t0 + ov.get("start_frame", 0) / fps
            if c in ("lower_third", "number_callout"):
                add("blip", at, f"{b['id']}: {c}")
    return _thin(out, min_gap)


def _thin(pl: list[Placement], min_gap: float) -> list[Placement]:
    """Keep the stronger of two effects closer than `min_gap` (a riser ends where its hit starts: those
    two are a pair and both stay)."""
    keep: list[Placement] = []
    for p in sorted(pl, key=lambda p: -LEVELS[p.kind][0]):
        clash = [q for q in keep if abs(q.at - p.at) < min_gap and {q.kind, p.kind} != {"riser", "impact"}]
        if p.kind == "riser":
            clash = [q for q in keep if q.kind == "riser" and abs(q.at - p.at) < min_gap]
        if not clash:
            keep.append(p)
    return sorted(keep, key=lambda p: p.at)
