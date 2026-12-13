"""Edit grammar: turn editorial intent into concrete cuts, J-cuts, camera moves and reveal timing.

The director (an LLM or a person) states intent per beat: role, purposes, relation, energy. Left
alone, every beat renders as a hard cut on a static frame, which is what makes an edit read as a
slideshow. `realize` fills only what the director left unset (pydantic's `model_fields_set` tells an
explicit `hard_cut` from a default one), so a deliberate choice is never overridden. Every value it
fills is logged as a decision.

Pure functions: no I/O, no model calls. Run after `annotate` (it reads purposes) and after
`resolve_timing` (it reads durations); re-run `resolve_timing` afterwards so J/L offsets apply.
"""

from __future__ import annotations

from ..schemas.editorial import EditorialNote, EditorialPurpose as P, ShotRelation as R
from ..schemas.shotlist import (Beat, BeatRole, Camera, CameraMove as M, Energy, GENERATED_TYPES,
                                REAL_MEDIA_TYPES, ShotList, ShotType, Transition as T)

J_CUT = 0.4          # next scene's sound arrives this early under the old picture
REVEAL_LINGER = 0.3  # a reveal's picture stays this long into the next line
REVEAL_DELAY = 0.6   # hold the frame this long before the camera leans in / text lands
MIN_CROSSFADE = 1.2  # never dissolve into or out of a shot shorter than this
STILL_TYPES = {ShotType.ai_still, ShotType.archival, ShotType.editorial, ShotType.stock, ShotType.map}
PANS = (M.pan_left, M.pan_right)


def _note(b: Beat) -> EditorialNote:
    return b.editorial or EditorialNote()


def _dur(b: Beat) -> float:
    return (b.end - b.start) if b.start is not None and b.end is not None else 3.0


def _topic(b: Beat) -> str:
    s = (_note(b).subject or b.shot.prompt_or_query or "").lower()
    return " ".join(s.replace(":", " ").split()[:3])


def infer_relation(prev: Beat | None, beat: Beat, story=None) -> R:
    """How `beat` connects to `prev`, when the director didn't say. Conservative: prefers continuity."""
    note = _note(beat)
    if note.relation is not None:
        return note.relation
    if prev is None or (beat.act and prev.act and beat.act != prev.act):
        return R.new_scene
    ps = set(note.purposes)
    prev_ps = set(_note(prev).purposes)
    if P.establish in ps or beat.role == BeatRole.setup and prev.role != BeatRole.setup:
        return R.new_scene
    if beat.role == BeatRole.escalation and prev.role in (BeatRole.escalation, BeatRole.evidence):
        return R.escalation
    if (P.humor in ps and P.emotion in prev_ps) or (beat.energy == Energy.hold and prev.energy == Energy.high):
        return R.contrast
    if (beat.shot.type == ShotType.motion_graphic) != (prev.shot.type == ShotType.motion_graphic):
        return R.conceptual
    if _topic(beat) and _topic(beat) == _topic(prev):
        return R.continuity
    return R.conceptual if P.metaphor in ps else R.continuity


def _transition(prev: Beat, beat: Beat, rel: R, *, last: bool) -> T:
    if beat.energy == Energy.high or prev.energy == Energy.high:
        return T.hard_cut  # momentum: never soften a quick run
    if beat.act and prev.act and beat.act != prev.act:
        return T.dip_to_black if _dur(beat) >= MIN_CROSSFADE and _dur(prev) >= MIN_CROSSFADE else T.hard_cut
    if last and beat.role == BeatRole.outro:
        return T.crossfade
    if rel == R.new_scene and min(_dur(beat), _dur(prev)) >= MIN_CROSSFADE:
        return T.crossfade
    return T.hard_cut


def _camera(beat: Beat, prev_move: M | None) -> Camera | None:
    """The move for a still the director left on the default static frame."""
    if beat.shot.type not in STILL_TYPES and beat.shot.type not in GENERATED_TYPES:
        return None
    if beat.shot.type == ShotType.ai_i2v:
        return None  # generated motion already moves
    video_like = beat.shot.type in REAL_MEDIA_TYPES and beat.shot.type != ShotType.archival
    ps = set(_note(beat).purposes)
    if P.reveal in ps or beat.energy == Energy.hold:
        return Camera(move=M.push_in, start_scale=1.0, end_scale=1.06, ease="easeOut")
    if video_like:
        return None  # footage carries its own motion; a push on top of it only adds wobble
    if P.anticipation in ps or P.emotion in ps:
        return Camera(move=M.push_in, start_scale=1.0, end_scale=1.08, ease="easeInOut")
    if P.evidence in ps:
        return Camera(move=M.push_in, start_scale=1.02, end_scale=1.10, ease="easeOut")  # lean in to read it
    if P.establish in ps:
        if prev_move == M.pull_out:
            return Camera(move=M.pan_right, start_scale=1.12, end_scale=1.12)
        return Camera(move=M.pull_out, start_scale=1.12, end_scale=1.0, ease="easeOut")
    move = M.pan_left if prev_move != M.pan_left else M.pan_right
    if beat.energy == Energy.high:
        return Camera(move=M.push_in, start_scale=1.0, end_scale=1.05, ease="linear")
    return Camera(move=move, start_scale=1.12, end_scale=1.12)


def realize(sl: ShotList) -> tuple[ShotList, list[str]]:
    """A copy of the shot list with unset transitions, J/L offsets, cameras and reveal delays filled in."""
    out = sl.model_copy(deep=True)
    decisions: list[str] = []
    beats = out.beats
    prev_move: M | None = None
    for i, b in enumerate(beats):
        prev = beats[i - 1] if i else None
        note = _note(b).model_copy()
        rel = infer_relation(prev, b, out.story)
        if note.relation is None:
            note.relation = rel
        if prev is not None and "transition_in" not in b.model_fields_set:
            t = _transition(prev, b, rel, last=i == len(beats) - 1)
            if t != T.hard_cut:
                decisions.append(f"{b.id}: {t.value} in ({rel.value})")
            b.transition_in = t
            b.model_fields_set.discard("transition_in")  # still the grammar's, not the director's
        # J-cut: let a new scene's sound arrive under the old picture
        if (prev is not None and rel == R.new_scene and b.transition_in in (T.hard_cut, T.crossfade)
                and "picture_offset" not in prev.model_fields_set and prev.picture_offset == 0.0
                and prev.energy != Energy.high and _dur(prev) > 1.5):
            prev.picture_offset = J_CUT
            decisions.append(f"{prev.id}: J-cut +{J_CUT}s into {b.id}")
        # L-style linger: a reveal's picture stays a beat into the next line
        nxt = beats[i + 1] if i + 1 < len(beats) else None
        if (nxt is not None and (P.reveal in note.purposes or b.energy == Energy.hold)
                and "picture_offset" not in b.model_fields_set and b.picture_offset == 0.0
                and nxt.energy != Energy.high and _dur(nxt) > 1.5):
            b.picture_offset = REVEAL_LINGER
            decisions.append(f"{b.id}: reveal lingers +{REVEAL_LINGER}s")
        if "camera" not in b.shot.model_fields_set and b.shot.camera.move == M.static:
            cam = _camera(b, prev_move)
            if cam is not None:
                b.shot.camera = cam
                b.shot.model_fields_set.discard("camera")
                decisions.append(f"{b.id}: camera {cam.move.value} {cam.start_scale:.2f}->{cam.end_scale:.2f}")
        # the hold before a payoff is its own decision: it applies whoever chose the camera
        if ((P.reveal in note.purposes or b.energy == Energy.hold) and _dur(b) >= 3.0
                and b.shot.type != ShotType.ai_i2v and "reveal_delay" not in note.model_fields_set
                and note.reveal_delay == 0.0):
            note.reveal_delay = REVEAL_DELAY
            decisions.append(f"{b.id}: reveal held {REVEAL_DELAY}s")
        prev_move = b.shot.camera.move
        b.editorial = note
    return out, decisions


def reveal_frame(beat: Beat, fps: int) -> int:
    """Frame (beat-local) the payoff lands: overlays and the camera's move wait until then."""
    delay = _note(beat).reveal_delay
    return min(max(0, round(delay * fps)), max(0, round(_dur(beat) * fps) - 1))
