"""The seam into studio.make / studio.writers_room: v4 writes the script from the room's research.

    write_for_room(bible, idea, concept, dossier, out=, video_id=) -> studio.schemas.voice.DirectedScript (1.1)

The room keeps ideation, packaging and research; v4 replaces outline -> lab.write -> review loop ->
direct_voice. The packaging concept is the title promise (an input the open must pay), the dossier becomes the
fact sheet (contested claims are CONFLICT), the concept's hook contract (studio.ideation, when the room made one)
binds the hook and cold open, and the result is adapted to the DirectedScript the back end reads,
with every per-sentence field riding along. The full v4 artifacts land in <out>/videos/<id>/story_v4/.
"""

from __future__ import annotations

import os
from pathlib import Path


def write_for_room(bible, idea, concept, dossier, *, out: Path, video_id: str, mode: str | None = None,
                   ledger=None, notes: list[str] | None = None):
    """`ledger`: the caller's ledger (its caps and spend bound the engine); default: a fresh one at the mode's caps.
    `notes`: send-back notes from a later check; they reach the author brief."""
    from ..script_engine.runtime import StageLedger, preflight
    from . import facts as F
    from .client import make_client
    from .directed import to_voice_directed
    from .models import MODES, StoryRoles
    from .pipeline import StoryEngine, StoryInputs
    mode = mode or os.environ.get("STUDIO_STORY_MODE", "lean")
    m = MODES[mode]
    sdir = Path(out) / "videos" / video_id / "story_v4"
    sdir.mkdir(parents=True, exist_ok=True)
    if ledger is None:
        ledger = StageLedger(sdir / "costs.jsonl", dict(m.caps), m.total)
    preflight(sdir, ledger, stage="story")
    roles = StoryRoles.for_mode(mode)
    fs = F.from_dossier(dossier)
    inputs = StoryInputs(story_id=video_id, title=concept.title, facts=fs, thumbnail=concept.thumbnail_text,
                         promise=concept.promise, brief=getattr(idea, "angle", "") or getattr(idea, "premise", "") or "",
                         protagonist=getattr(idea, "protagonist", "") or "", video_id=video_id,
                         notes=list(notes or []), hook_contract=getattr(concept, "hook_contract", None))
    r = StoryEngine(make_client(ledger, sdir, roles), inputs, sdir, mode=m, roles=roles, ledger=ledger).run()
    if r.script is None:
        return None, r
    ds = to_voice_directed(r.script, video_id=video_id, channel=bible.id, voice_id=bible.voice_id)
    return ds, r
