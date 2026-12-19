"""v2.6 motion continuity: the director's helpers for making an episode feel like one continuous, evolving world
instead of a stack of cards that pop in after hard cuts.

- `sequence(plan, ids, direction=...)`  "these scenes are one continuous camera move": one Stage under all of
  them (texture, rules, ghost words and dust keep moving across the cuts), the camera drifting through each scene
  and panning to the next (`transition_in: "push"`).
- `carry(plan, beat_id, source, target)`  a shared element carried across the cut into `beat_id`: the previous
  scene's `source` slot flies and morphs into this scene's `target` slot.
- `transition(plan, beat_id, kind)`  a house transition (push, slide, iris, whip, crossfade, dip_to_black).
- `house_motion(plan)`  turns on the house micro-motion (nothing on the Stage sits dead still > ~2 s).
- `check_motion(plan)`  what the renderer would quietly fall back on (unknown slots, carries out of nothing).

Rules for when to use which: docs/STAGE.md, "Motion". The renderer side: renderer/src/motion/.
"""

from __future__ import annotations

import re

from .schemas.render_plan import TRANSITIONS, RenderCarry, RenderMotion, RenderPlan, RenderSequence

# Slots each scene exposes to a carry. "<i>" is an index (bar, roster person). Slots are found in the rendered
# scene by their data-carry attribute; a missing slot makes the cut fall back to its plain transition.
CARRY_SLOTS: dict[str, tuple[str, ...]] = {
    "hero_number": ("figure", "pill", "sub", "bar"),
    "portrait_frame": ("portrait", "name"),
    "portrait_roster": ("person:<i>", "name:<i>", "highlight"),
    "photo_prop": ("photo", "title"),
    "doc_quote": ("highlight", "quote", "thumb"),
    "name_wall": ("highlight", "portrait"),
    "illustration_plate": ("plate",),
    "money_pipe": ("card", "dial", "counter"),
    "bar_chart": ("value:<i>", "bar:<i>", "highlight"),
    "title_card": ("title",),
}

_ITEMS = {"portrait_roster": "people", "bar_chart": "bars"}


def slot_ok(component: str, props: dict, name: str) -> bool:
    """Does `component` (with these props) expose slot `name`?"""
    for pat in CARRY_SLOTS.get(component, ()):
        if pat.endswith("<i>"):
            m = re.fullmatch(re.escape(pat[:-3]) + r"(\d+)", name)
            if m:
                return int(m.group(1)) < len(props.get(_ITEMS.get(component, ""), []) or [])
        elif name == pat:
            if name == "highlight" and component in ("portrait_roster", "bar_chart"):
                return any(x.get("highlight") for x in props.get(_ITEMS[component], []) or [])
            if name == "highlight" and component in ("doc_quote", "name_wall"):
                return bool(props.get("highlight"))
            if component == "hero_number" and name == "figure":
                return props.get("value") is not None or bool(props.get("text"))
            if name in ("pill", "sub", "bar", "portrait", "thumb", "title") and component != "portrait_frame":
                return bool(props.get({"thumb": "thumb_src"}.get(name, name)))
            return True
    return False


def _beat(plan: RenderPlan, beat_id: str):
    for b in plan.beats:
        if b.id == beat_id:
            return b
    raise KeyError(f"no beat {beat_id!r}")


def _prev(plan: RenderPlan, beat_id: str):
    order = sorted(plan.beats, key=lambda b: b.start_frame)
    i = [b.id for b in order].index(beat_id)
    return order[i - 1] if i > 0 else None


def _component(b) -> tuple[str, dict]:
    g = b.graphic or {}
    return g.get("component", ""), g.get("props", {}) or {}


def sequence(plan: RenderPlan, beat_ids: list[str], *, direction: str = "right", drift: float = 12.0,
             pan_frames: int = 14, seq_id: str | None = None) -> RenderPlan:
    """Shoot `beat_ids` (consecutive, contiguous Stage scenes) as one continuous camera move. Sets their
    transition_in to "push" (the first keeps its own way in) and records the sequence. Returns a new plan."""
    sq = RenderSequence(id=seq_id or f"seq-{beat_ids[0]}", beats=list(beat_ids), direction=direction, drift=drift,
                        pan_frames=pan_frames)
    data = plan.model_dump()
    for b in data["beats"]:
        if b["id"] in beat_ids[1:]:
            b["transition_in"] = "push"
    data["sequences"] = [*data.get("sequences", []), sq.model_dump()]
    return RenderPlan.model_validate(data)


def carry(plan: RenderPlan, beat_id: str, source: str, target: str, *, reveal: str = "auto",
          frames: int | None = None) -> RenderPlan:
    """Carry the previous scene's `source` slot into `beat_id`'s `target` slot. Raises if either scene lacks the
    slot (a carry that finds nothing would silently fall back to a plain transition)."""
    b = _beat(plan, beat_id)
    p = _prev(plan, beat_id)
    if p is None:
        raise ValueError(f"{beat_id}: nothing before it to carry from")
    for which, beat, name in (("source", p, source), ("target", b, target)):
        comp, props = _component(beat)
        if not slot_ok(comp, props, name):
            raise ValueError(f"{beat.id}: {comp or beat.kind} has no carry slot {name!r} ({which}); "
                             f"slots: {', '.join(CARRY_SLOTS.get(comp, ())) or 'none'}")
    data = plan.model_dump()
    for x in data["beats"]:
        if x["id"] == beat_id:
            x["carry"] = RenderCarry(source=source, target=target, reveal=reveal, frames=frames).model_dump()
    return RenderPlan.model_validate(data)


def transition(plan: RenderPlan, beat_id: str, kind: str, frames: int | None = None) -> RenderPlan:
    """Set a beat's house transition (TRANSITIONS) and, optionally, its length in frames."""
    if kind not in TRANSITIONS:
        raise ValueError(f"unknown transition {kind!r}; house transitions: {', '.join(TRANSITIONS)}")
    data = plan.model_dump()
    for x in data["beats"]:
        if x["id"] == beat_id:
            x["transition_in"] = kind
            x["transition_frames"] = frames
    return RenderPlan.model_validate(data)


def house_motion(plan: RenderPlan, **kw) -> RenderPlan:
    """Turn on the house micro-motion (RenderMotion)."""
    return plan.model_copy(update={"motion": RenderMotion(**kw)})


def check_motion(plan: RenderPlan) -> list[str]:
    """Problems the renderer would quietly fall back on: unknown transitions, carries whose slots do not exist,
    a sequence or carry longer than its scene."""
    out = []
    order = sorted(plan.beats, key=lambda b: b.start_frame)
    for i, b in enumerate(order):
        if b.transition_in not in TRANSITIONS:
            out.append(f"{b.id}: unknown transition {b.transition_in!r} (renders as a hard cut)")
        if b.carry:
            prev = order[i - 1] if i else None
            if prev is None:
                out.append(f"{b.id}: carry with nothing before it")
                continue
            for beat, name in ((prev, b.carry.source), (b, b.carry.target)):
                comp, props = _component(beat)
                if not slot_ok(comp, props, name):
                    out.append(f"{beat.id}: no carry slot {name!r} on {comp or beat.kind} (the cut falls back)")
            n = b.carry.frames or b.transition_frames or (plan.motion.carry_frames if plan.motion else 20)
            if n >= b.duration_frames:
                out.append(f"{b.id}: carry of {n} frames does not fit the {b.duration_frames}-frame scene")
    for sq in plan.sequences:
        for x in sq.beats[1:]:
            b = _beat(plan, x)
            if sq.pan_frames >= b.duration_frames:
                out.append(f"{x}: the {sq.pan_frames}-frame pan does not fit the scene")
    return out


__all__ = ["CARRY_SLOTS", "TRANSITIONS", "slot_ok", "sequence", "carry", "transition", "house_motion", "check_motion"]
