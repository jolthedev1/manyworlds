"""Cost and score logging, from video one."""

from __future__ import annotations

import json
import sqlite3


class CostLog:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def log(self, *, agent: str, provider: str, model: str, unit: str, quantity: float, usd: float,
            video_id: str | None = None, **meta) -> None:
        self.conn.execute(
            "INSERT INTO costs (video_id, agent, provider, model, unit, quantity, usd, meta) VALUES (?,?,?,?,?,?,?,?)",
            (video_id, agent, provider, model, unit, quantity, usd, json.dumps(meta)),
        )

    def video_total(self, video_id: str) -> float:
        row = self.conn.execute("SELECT COALESCE(SUM(usd),0) AS t FROM costs WHERE video_id=?", (video_id,)).fetchone()
        return float(row["t"])

    def breakdown(self, video_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT agent, provider, model, unit, SUM(quantity) AS quantity, SUM(usd) AS usd, COUNT(*) AS calls"
            " FROM costs WHERE video_id=? GROUP BY agent, provider, model, unit ORDER BY usd DESC",
            (video_id,),
        )
        return [dict(r) for r in rows]


class ScoreLog:
    """Every judge decision, kept with the video id so it can be checked against real
    retention and click-through later."""

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def pairwise(self, *, stage: str, judge: str, criterion: str, a: str, b: str, preferred: str,
                 confidence: float, video_id: str | None = None, **body) -> None:
        self.conn.execute(
            "INSERT INTO scores (video_id, stage, judge, criterion, candidate_a, candidate_b, preferred, confidence, body)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (video_id, stage, judge, criterion, a, b, preferred, confidence, json.dumps(body)),
        )

    def value(self, *, stage: str, judge: str, criterion: str, candidate: str, value: float,
              video_id: str | None = None, **body) -> None:
        self.conn.execute(
            "INSERT INTO scores (video_id, stage, judge, criterion, candidate_a, value, body) VALUES (?,?,?,?,?,?,?)",
            (video_id, stage, judge, criterion, candidate, value, json.dumps(body)),
        )

    def for_video(self, video_id: str) -> list[dict]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM scores WHERE video_id=? ORDER BY id", (video_id,))]
