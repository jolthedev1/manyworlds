"""Rights ledger and the render gate.

The renderer refuses any beat whose asset has no ledger entry for this video.
"""

from __future__ import annotations

import sqlite3
import uuid

from .schemas.ledger import LedgerEntry, LicenseType
from .schemas.shotlist import ShotList, ShotType


class RenderBlocked(RuntimeError):
    def __init__(self, problems: list[str]):
        super().__init__("render blocked by rights ledger:\n- " + "\n- ".join(problems))
        self.problems = problems


class RightsLedger:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def add(self, entry: LedgerEntry | dict) -> LedgerEntry:
        if isinstance(entry, dict):
            entry = LedgerEntry.model_validate({"id": entry.get("id") or new_id(), **entry})
        self.conn.execute(
            "INSERT OR REPLACE INTO ledger (id, video_id, beat_id, asset_uri, body) VALUES (?,?,?,?,?)",
            (entry.id, entry.video_id, entry.beat_id, entry.asset_uri, entry.model_dump_json()),
        )
        return entry

    def get(self, entry_id: str) -> LedgerEntry | None:
        row = self.conn.execute("SELECT body FROM ledger WHERE id=?", (entry_id,)).fetchone()
        return LedgerEntry.model_validate_json(row["body"]) if row else None

    def for_video(self, video_id: str) -> list[LedgerEntry]:
        rows = self.conn.execute("SELECT body FROM ledger WHERE video_id=? ORDER BY created_at", (video_id,))
        return [LedgerEntry.model_validate_json(r["body"]) for r in rows]

    def check(self, shotlist: ShotList, *, require_verified: bool = False) -> list[str]:
        """Return every reason the shot list may not render. Empty list = clear."""
        problems = []
        for beat in shotlist.beats:
            if beat.backdrop_asset.uri:  # composited media is checked like any other asset
                problems += self._check_one(shotlist, beat, beat.backdrop_asset, "backdrop", require_verified)
            problems += self._check_one(shotlist, beat, beat.asset, "", require_verified)
        return problems

    def _check_one(self, shotlist: ShotList, beat, a, what: str, require_verified: bool) -> list[str]:
        label = f"{beat.id}{' ' + what if what else ''}"
        if not a.uri:
            return [f"{label}: no asset"]
        if not a.ledger_id:
            return [f"{label}: asset has no ledger_id"]
        entry = self.get(a.ledger_id)
        if entry is None:
            return [f"{label}: ledger entry {a.ledger_id} not found"]
        problems = []
        if entry.video_id != shotlist.video_id:
            problems.append(f"{label}: ledger entry belongs to {entry.video_id}")
        if entry.asset_uri != a.uri:
            problems.append(f"{label}: ledger entry is for a different file")
        generated_shot = not what and beat.shot.type in (ShotType.ai_still, ShotType.ai_i2v)
        if generated_shot and entry.license_type != LicenseType.generated:
            problems.append(f"{label}: generated asset without generation record")
        if (generated_shot or entry.license_type == LicenseType.generated) and a.generation is None:
            problems.append(f"{label}: generated asset without generation record")
        if what == "backdrop" and beat.shot.backdrop and beat.shot.backdrop.real_entity \
                and entry.license_type == LicenseType.generated:
            problems.append(f"{label}: real entity backdrop is generated")
        if require_verified and entry.license_type not in (LicenseType.owned, LicenseType.generated):
            if not entry.verified:
                problems.append(f"{label}: third-party license not verified on source page")
        return list(dict.fromkeys(problems))

    def gate(self, shotlist: ShotList, **kw) -> None:
        problems = self.check(shotlist, **kw)
        if problems:
            raise RenderBlocked(problems)


def description_credits(ledger: RightsLedger, video_id: str) -> str:
    """The credits block for the video description: every attribution the licences require,
    music first (audio has no on-screen credit), then pictures. Empty when nothing needs credit."""
    from .schemas.ledger import ATTRIBUTION_REQUIRED
    music, pictures, seen = [], [], set()
    for e in ledger.for_video(video_id):
        if not e.attribution_text or e.attribution_text in seen:
            continue
        if e.license_type not in ATTRIBUTION_REQUIRED and not e.attribution_text.lower().startswith("music"):
            continue
        seen.add(e.attribution_text)
        (music if e.beat_id is None and "music" in (e.notes or "") else pictures).append(e.attribution_text)
    if not (music or pictures):
        return ""
    lines = ["Credits"]
    lines += [f"Music: {t}" if not t.lower().startswith("music") else t for t in music]
    lines += [f"Image/footage: {t}" for t in pictures]
    return "\n".join(lines) + "\n"


def new_id() -> str:
    return "lg_" + uuid.uuid4().hex[:12]
