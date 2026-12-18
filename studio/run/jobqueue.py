"""A small job queue on SQLite for the work inside one stage (formerly studio/jobqueue.py).

The back end's asset production runs each beat's asset job here: jobs are claimed atomically, retried up to
max_attempts, and dead-lettered after that (never silently dropped). Stage-level resume is the orchestrator's;
this queue only spreads a stage's jobs and keeps their errors. A stage that starts again first `abandon`s the
jobs an earlier, killed attempt left queued or running, so they are neither claimed with stale payloads nor
counted as this attempt's failures.
"""

from __future__ import annotations

import json
import socket
import sqlite3
import time
import traceback
from dataclasses import dataclass
from typing import Callable

from ..db import transaction


@dataclass
class Job:
    id: int
    video_id: str | None
    kind: str
    payload: dict
    attempts: int
    max_attempts: int


class JobQueue:
    def __init__(self, conn: sqlite3.Connection, worker_id: str | None = None):
        self.conn = conn
        self.worker_id = worker_id or f"{socket.gethostname()}:{id(self)}"

    def enqueue(self, kind: str, payload: dict, *, video_id: str | None = None,
                priority: int = 0, max_attempts: int = 3) -> int:
        cur = self.conn.execute(
            "INSERT INTO jobs (video_id, kind, payload, priority, max_attempts) VALUES (?,?,?,?,?)",
            (video_id, kind, json.dumps(payload), priority, max_attempts),
        )
        return cur.lastrowid

    def claim(self, kinds: list[str] | None = None) -> Job | None:
        with transaction(self.conn):
            q = "SELECT * FROM jobs WHERE status='queued'"
            args: list = []
            if kinds:
                q += f" AND kind IN ({','.join('?' * len(kinds))})"
                args += kinds
            row = self.conn.execute(q + " ORDER BY priority DESC, id LIMIT 1", args).fetchone()
            if row is None:
                return None
            self.conn.execute(
                "UPDATE jobs SET status='running', attempts=attempts+1, claimed_by=?,"
                " updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?",
                (self.worker_id, row["id"]),
            )
        return Job(row["id"], row["video_id"], row["kind"], json.loads(row["payload"]),
                   row["attempts"] + 1, row["max_attempts"])

    def complete(self, job: Job, result: dict | None = None) -> None:
        self.conn.execute(
            "UPDATE jobs SET status='done', result=?, error=NULL, updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?",
            (json.dumps(result or {}), job.id),
        )

    def fail(self, job: Job, error: str) -> str:
        status = "dead" if job.attempts >= job.max_attempts else "queued"
        self.conn.execute(
            "UPDATE jobs SET status=?, error=?, updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?",
            (status, error[-4000:], job.id),
        )
        return status

    def abandon(self, *, video_id: str | None, kinds: list[str] | None = None) -> int:
        """Retire jobs a killed earlier attempt left queued, running or dead (status 'abandoned')."""
        q, args = "UPDATE jobs SET status='abandoned', updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE " \
                  "status IN ('queued','running','dead') AND video_id IS ?", [video_id]
        if kinds:
            q += f" AND kind IN ({','.join('?' * len(kinds))})"
            args += kinds
        return self.conn.execute(q, args).rowcount

    def counts(self) -> dict[str, int]:
        return {r["status"]: r["n"] for r in self.conn.execute("SELECT status, COUNT(*) AS n FROM jobs GROUP BY status")}

    def dead(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM jobs WHERE status='dead' ORDER BY id")]

    def run(self, handlers: dict[str, Callable[[Job], dict | None]], *, until_empty: bool = True,
            poll_seconds: float = 1.0) -> int:
        """Process jobs with the given handlers. Returns the number of jobs handled."""
        handled = 0
        while True:
            job = self.claim(list(handlers))
            if job is None:
                if until_empty:
                    return handled
                time.sleep(poll_seconds)
                continue
            try:
                result = handlers[job.kind](job)
                self.complete(job, result)
            except Exception:  # noqa: BLE001 - every failure is recorded on the job
                self.fail(job, traceback.format_exc())
            handled += 1
