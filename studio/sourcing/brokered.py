"""Lane B: media a Claude session obtained through a vendor's official MCP connector.

Storyblocks' MCP may be used only inside Claude or ChatGPT, so our runtime never calls it. Instead a
Claude session (claude.ai Project or Claude Code with the owner's connector) takes the sourcing request,
downloads only clips it places, and writes inbox/<video_id>/handoff.jsonl (one line per file, schema
below). This module ingests that drop: verifies each file and its licence fields, then writes the ledger.
Nothing here talks to a vendor.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

from ..ledger import RightsLedger, new_id
from ..schemas.ledger import LedgerEntry, LicenseType

# vendor -> routes its terms accept for this lane (see MEDIA_ACCESS_ARCHITECTURE.md §2-4)
ALLOWED_ROUTES = {
    "storyblocks": {"mcp:claude.ai-connector", "mcp:claude-code-connector"},
    "epidemic": {"mcp:claude.ai-connector", "mcp:claude-code-connector", "mcp:api-key"},
    "coverr": {"mcp:claude.ai-connector", "mcp:claude-code-connector", "mcp:api-key"},
}


class HandoffLine(BaseModel):
    provider: str
    access_route: str
    provider_asset_id: str
    source_url: str
    media_kind: str = Field(description="video | photo | music | sfx")
    license_type: LicenseType
    license_detail: str
    licensee: str = Field(min_length=2, description="legal entity on the plan")
    terms_url: str
    license_status: str = Field(description="must be 'confirmed'")
    retrieved_at: str
    file: str
    content_sha256: str
    beat_id: str | None = None
    query: str = ""
    has_talent_released: bool | None = None
    is_editorial: bool = False
    agent_session: str = ""
    restrictions: list[str] = Field(default_factory=list)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def problems(line: HandoffLine, inbox: Path) -> list[str]:
    out = []
    routes = ALLOWED_ROUTES.get(line.provider)
    if routes is None:
        out.append(f"{line.provider}: not an approved brokered provider")
    elif line.access_route not in routes:
        out.append(f"{line.provider}: route {line.access_route!r} not permitted by its terms")
    if line.license_status != "confirmed":
        out.append(f"licence status {line.license_status!r}; only confirmed licences are ingested")
    f = inbox / line.file
    if not f.is_file() or f.resolve().parent != inbox.resolve():
        out.append(f"{line.file}: missing (or outside the inbox)")
    elif sha256(f) != line.content_sha256.lower():
        out.append(f"{line.file}: sha256 mismatch")
    return out


def ingest(inbox: Path, ledger: RightsLedger, video_id: str) -> tuple[list[LedgerEntry], list[str]]:
    """Ledger every valid line of inbox/handoff.jsonl; return (entries, rejections). Re-ingest is idempotent."""
    known = {(e.provider, e.provider_asset_id) for e in ledger.for_video(video_id)}
    entries, rejected = [], []
    for n, raw in enumerate((inbox / "handoff.jsonl").read_text().splitlines(), 1):
        if not raw.strip():
            continue
        try:
            line = HandoffLine.model_validate(json.loads(raw))
        except (json.JSONDecodeError, ValidationError) as e:
            rejected.append(f"line {n}: invalid handoff ({str(e).splitlines()[0]})")
            continue
        if (line.provider, line.provider_asset_id) in known:
            continue
        bad = problems(line, inbox)
        if bad:
            rejected.append(f"line {n} {line.provider_asset_id}: " + "; ".join(bad))
            continue
        restrictions = list(line.restrictions) + (["editorial use only: no ads or brand content"] if line.is_editorial else []) \
            + (["people shown without a talent release"] if line.has_talent_released is False else [])
        entries.append(ledger.add(LedgerEntry(
            id=new_id(), video_id=video_id, beat_id=line.beat_id, asset_uri=str(inbox / line.file),
            source_url=line.source_url, source_name=line.provider, license_type=line.license_type,
            license_detail=line.license_detail, verified=True, provider=line.provider,
            provider_asset_id=line.provider_asset_id, license_url=line.terms_url, terms_url=line.terms_url,
            license_status="confirmed", restrictions=restrictions, content_sha256=line.content_sha256.lower(),
            retrieved_at=line.retrieved_at, licensee=line.licensee, access_route=line.access_route,
            notes=f"brokered via {line.access_route}; session {line.agent_session or 'unrecorded'}; query {line.query!r}")))
        known.add((line.provider, line.provider_asset_id))
    return entries, rejected


def unused_ratio(ledger: RightsLedger, video_id: str, used_uris: set[str]) -> float:
    """Share of brokered downloads that never reached the cut: keep it low (no stockpiling)."""
    brokered = [e for e in ledger.for_video(video_id) if (e.access_route or "").startswith("mcp:")]
    return 0.0 if not brokered else sum(e.asset_uri not in used_uris for e in brokered) / len(brokered)
