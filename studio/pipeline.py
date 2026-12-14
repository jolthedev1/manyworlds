"""Per-video state machine.

Each video moves through Stage in order. Any gate (or your watch-through) can send it
back to a named stage with a reason; that supersedes the artifacts of that stage and
everything after it, so a fix reruns only what depends on it.
"""

from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime, timezone

from .schemas.qc import STAGE_ORDER, Stage
from .store import ArtifactStore

log = logging.getLogger("studio")

# Which artifact kinds each stage produces; used to supersede on send-back.
STAGE_ARTIFACTS: dict[Stage, list[str]] = {
    Stage.idea: ["idea_card"],
    Stage.packaging: ["packaging"],
    Stage.research: ["dossier"],
    Stage.script: ["outline", "script_draft"],
    Stage.fact_check: ["fact_check"],
    Stage.voice: ["directed_script", "alignment"],
    Stage.shot_list: ["shot_list"],
    Stage.asset_plan: [],
    Stage.assets: [],
    Stage.render: ["render_plan"],
    Stage.final_qc: ["qc_report"],
    Stage.review: ["review"],
    Stage.publish: [],
}

MAX_SEND_BACKS_PER_STAGE = 3


class TooManySendBacks(RuntimeError):
    pass


class VideoStateMachine:
    def __init__(self, conn: sqlite3.Connection, store: ArtifactStore):
        self.conn = conn
        self.store = store

    def create(self, video_id: str, channel: str, start: Stage = Stage.idea) -> None:
        self.conn.execute(
            "INSERT INTO videos (video_id, channel, stage, status, history) VALUES (?,?,?,?,?)",
            (video_id, channel, start.value, "ready", json.dumps([_event("created", start)])),
        )

    def state(self, video_id: str) -> dict:
        row = self.conn.execute("SELECT * FROM videos WHERE video_id=?", (video_id,)).fetchone()
        if row is None:
            raise KeyError(video_id)
        d = dict(row)
        d["history"] = json.loads(d["history"])
        d["stage"] = Stage(d["stage"])
        return d

    def advance(self, video_id: str, completed: Stage, note: str = "") -> Stage | None:
        st = self.state(video_id)
        if st["stage"] != completed:
            raise ValueError(f"{video_id} is at {st['stage'].value}, not {completed.value}")
        idx = STAGE_ORDER.index(completed)
        nxt = STAGE_ORDER[idx + 1] if idx + 1 < len(STAGE_ORDER) else None
        hist = st["history"] + [_event("completed", completed, note)]
        self._save(video_id, nxt.value if nxt else completed.value, "ready" if nxt else "done", hist)
        log.info("%s: %s done%s -> %s", video_id, completed.value, f" ({note})" if note else "",
                 nxt.value if nxt else "finished")
        return nxt

    def send_back(self, video_id: str, target: Stage, reason: str, *, by: str) -> None:
        st = self.state(video_id)
        if STAGE_ORDER.index(target) > STAGE_ORDER.index(st["stage"]):
            raise ValueError("cannot send forward")
        prior = sum(1 for e in st["history"] if e["event"] == "send_back" and e["stage"] == target.value)
        if prior >= MAX_SEND_BACKS_PER_STAGE:
            hist = st["history"] + [_event("escalated", target, reason, by=by)]
            self._save(video_id, st["stage"].value, "escalated", hist)
            raise TooManySendBacks(f"{video_id}: {target.value} sent back {prior} times; escalated to a person")
        kinds = [k for s in STAGE_ORDER[STAGE_ORDER.index(target):] for k in STAGE_ARTIFACTS[s]]
        self.store.supersede(video_id, kinds)
        hist = st["history"] + [_event("send_back", target, reason, by=by)]
        self._save(video_id, target.value, "ready", hist)

    def _save(self, video_id: str, stage: str, status: str, history: list) -> None:
        self.conn.execute(
            "UPDATE videos SET stage=?, status=?, history=?, updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE video_id=?",
            (stage, status, json.dumps(history), video_id),
        )


def _event(event: str, stage: Stage, note: str = "", **kw) -> dict:
    return {"event": event, "stage": stage.value, "note": note,
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **kw}
