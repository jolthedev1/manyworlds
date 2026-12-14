"""v2.0: the studio's own collection of generated media, with rights and originality controls.

Every accepted generated still or clip is recorded with its prompt, model, licence and a perceptual hash.
The collection is an asset: a property can find what it already owns. It is also a guard: a picture that
is the same as one already used in another video is not accepted again, so videos never repeat identical
shots just to save money. Reuse inside one video (a callback) is the editor's choice and is allowed.

Generated media is always marked illustrative; the ledger entry carries the licence of the model output.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path

import cv2

from .agents.visual_qc import dhash, hamming
from .ledger import new_id

SCHEMA = """
CREATE TABLE IF NOT EXISTS generated_media (
    id TEXT PRIMARY KEY,
    channel TEXT NOT NULL,
    video_id TEXT NOT NULL,
    beat_id TEXT NOT NULL,
    kind TEXT NOT NULL,            -- still | clip
    path TEXT NOT NULL,
    phash TEXT,                    -- 64-bit difference hash as hex (first frame for clips)
    prompt TEXT NOT NULL DEFAULT '',
    provider TEXT NOT NULL DEFAULT '',
    model TEXT NOT NULL DEFAULT '',
    licence TEXT NOT NULL DEFAULT '',
    params TEXT NOT NULL DEFAULT '{}',
    illustrative INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS generated_media_channel ON generated_media(channel);
"""

SAME = 5  # Hamming distance at or under which two pictures count as the same shot


@dataclass
class Match:
    id: str
    video_id: str
    beat_id: str
    path: str
    distance: int


def picture_hash(path: Path) -> int | None:
    """dhash of an image, or of a clip's first frame."""
    path = Path(path)
    if path.suffix.lower() in (".mp4", ".mov", ".webm", ".mkv"):
        cap = cv2.VideoCapture(str(path))
        ok, img = cap.read()
        cap.release()
        if not ok:
            return None
    else:
        img = cv2.imread(str(path))
        if img is None:
            return None
    return dhash(img)


class GeneratedLibrary:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        conn.executescript(SCHEMA)

    def record(self, *, channel: str, video_id: str, beat_id: str, path: Path, kind: str, prompt: str = "",
               provider: str = "", model: str = "", licence: str = "", params: dict | None = None,
               phash: int | None = None) -> str:
        h = phash if phash is not None else picture_hash(path)
        rid = new_id()
        self.conn.execute(
            "INSERT INTO generated_media (id, channel, video_id, beat_id, kind, path, phash, prompt, provider, model, "
            "licence, params) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (rid, channel, video_id, beat_id, kind, str(path), None if h is None else f"{h:016x}", prompt, provider,
             model, licence, json.dumps(params or {}, default=str)))
        return rid

    def used_elsewhere(self, phash: int, video_id: str, max_distance: int = SAME) -> list[Match]:
        """Pictures already used in other videos (any channel) that are the same shot as this one."""
        out = []
        for r in self.conn.execute("SELECT id, video_id, beat_id, path, phash FROM generated_media "
                                   "WHERE video_id != ? AND phash IS NOT NULL", (video_id,)):
            d = hamming(phash, int(r["phash"], 16))
            if d <= max_distance:
                out.append(Match(r["id"], r["video_id"], r["beat_id"], r["path"], d))
        return sorted(out, key=lambda m: m.distance)

    def find(self, words: str, *, channel: str | None = None, limit: int = 20) -> list[dict]:
        """Owned generated media whose prompt mentions all the words (for reference, look-matching, LoRA data)."""
        terms = [w.lower() for w in words.split() if w.strip()]
        sql, args = "SELECT * FROM generated_media", []
        if channel:
            sql, args = sql + " WHERE channel = ?", [channel]
        rows = [dict(r) for r in self.conn.execute(sql + " ORDER BY created_at DESC", args)]
        return [r for r in rows if all(t in r["prompt"].lower() for t in terms)][:limit]

    def stats(self, channel: str | None = None) -> dict:
        where, args = ("WHERE channel = ?", [channel]) if channel else ("", [])
        rows = self.conn.execute(f"SELECT kind, COUNT(*) n, COUNT(DISTINCT video_id) v FROM generated_media {where} "
                                 "GROUP BY kind", args).fetchall()
        return {r["kind"]: {"items": r["n"], "videos": r["v"]} for r in rows}
