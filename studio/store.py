"""Versioned artifact store.

Every stage output is validated against its schema, written once as JSON under
<root>/videos/<video_id>/<kind>/v<N>.json and indexed in SQLite with its hash and the
versions of the artifacts it was made from. Nothing is overwritten; a send-back marks
downstream versions superseded so the next run produces new ones.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

from .db import transaction
from .schemas import ARTIFACT_TYPES
from .schemas.migrations import migrate

M = TypeVar("M", bound=BaseModel)


class ArtifactNotFound(KeyError):
    pass


class ArtifactStore:
    def __init__(self, conn: sqlite3.Connection, root: str | Path):
        self.conn = conn
        self.root = Path(root)

    def put(
        self,
        video_id: str,
        kind: str,
        artifact: BaseModel | dict,
        *,
        created_by: str,
        parents: dict[str, int] | None = None,
        note: str = "",
    ) -> int:
        model_cls = ARTIFACT_TYPES.get(kind)
        if model_cls is None:
            raise ValueError(f"unknown artifact kind '{kind}'")
        if isinstance(artifact, BaseModel):
            artifact = model_cls.model_validate(artifact.model_dump(by_alias=True))
        else:
            artifact = model_cls.model_validate(artifact)
        body = artifact.model_dump_json(by_alias=True, indent=2)
        sha = hashlib.sha256(body.encode()).hexdigest()
        with transaction(self.conn):
            row = self.conn.execute(
                "SELECT MAX(version) AS v FROM artifacts WHERE video_id=? AND kind=?",
                (video_id, kind),
            ).fetchone()
            version = (row["v"] or 0) + 1
            path = self.root / "videos" / video_id / kind / f"v{version}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body)
            self.conn.execute(
                "INSERT INTO artifacts (video_id, kind, version, sha256, path, parent_versions, created_by, note)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (video_id, kind, version, sha, str(path), json.dumps(parents or {}), created_by, note),
            )
        return version

    def get(self, video_id: str, kind: str, version: int | None = None, *, include_superseded=False):
        if version is None:
            q = "SELECT * FROM artifacts WHERE video_id=? AND kind=?"
            if not include_superseded:
                q += " AND superseded=0"
            row = self.conn.execute(q + " ORDER BY version DESC LIMIT 1", (video_id, kind)).fetchone()
        else:
            row = self.conn.execute(
                "SELECT * FROM artifacts WHERE video_id=? AND kind=? AND version=?",
                (video_id, kind, version),
            ).fetchone()
        if row is None:
            raise ArtifactNotFound(f"{video_id}/{kind}" + (f" v{version}" if version else ""))
        body = Path(row["path"]).read_text()
        if hashlib.sha256(body.encode()).hexdigest() != row["sha256"]:
            raise ValueError(f"artifact {row['path']} was modified on disk")
        return ARTIFACT_TYPES[kind].model_validate(migrate(kind, json.loads(body)))

    def latest_version(self, video_id: str, kind: str) -> int | None:
        row = self.conn.execute(
            "SELECT MAX(version) AS v FROM artifacts WHERE video_id=? AND kind=? AND superseded=0",
            (video_id, kind),
        ).fetchone()
        return row["v"]

    def history(self, video_id: str, kind: str | None = None) -> list[dict]:
        q, args = "SELECT * FROM artifacts WHERE video_id=?", [video_id]
        if kind:
            q += " AND kind=?"
            args.append(kind)
        return [dict(r) for r in self.conn.execute(q + " ORDER BY id", args)]

    def supersede(self, video_id: str, kinds: list[str]) -> int:
        if not kinds:
            return 0
        marks = ",".join("?" * len(kinds))
        cur = self.conn.execute(
            f"UPDATE artifacts SET superseded=1 WHERE video_id=? AND kind IN ({marks}) AND superseded=0",
            (video_id, *kinds),
        )
        return cur.rowcount
