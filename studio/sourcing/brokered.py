"""Lane B: licensed files obtained outside the pipeline (the subscriber's own downloads, or a connector session).

The standalone route is `web:subscriber-download`: the owner downloads a clip on the vendor's site under their
licence and adds one handoff line. The MCP routes need a Claude/ChatGPT app session and are optional.

Storyblocks' MCP may be used only inside Claude or ChatGPT, so our runtime never calls it. Instead a
Claude session (claude.ai Project or Claude Code with the owner's connector) takes the sourcing request,
downloads only clips it places, and writes inbox/<video_id>/handoff.jsonl (one line per file, schema
below). This module ingests that drop: verifies each file and its licence fields, then writes the ledger.
Nothing here talks to a vendor.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

from ..ledger import RightsLedger, new_id
from ..schemas.ledger import LedgerEntry, LicenseType
from .library import sha256_file

# vendor -> routes its terms accept for this lane (see MEDIA_ACCESS_ARCHITECTURE.md §2-4)
ALLOWED_ROUTES = {
    "storyblocks": {"web:subscriber-download", "mcp:claude.ai-connector", "mcp:claude-code-connector"},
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


sha256 = sha256_file  # public alias kept for callers of brokered.sha256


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
    entries = ledger.for_video(video_id)
    cut_from = {m.group(1) for e in entries for m in [CUT_FROM.search(e.notes or "")] if m}
    brokered = [e for e in entries if (e.access_route or "").startswith(BROKERED_PREFIXES) and not CUT_FROM.search(e.notes or "")]
    return 0.0 if not brokered else sum(e.asset_uri not in used_uris and e.id not in cut_from for e in brokered) / len(brokered)


CUT_FROM = re.compile(r"cut from ledger ([^\s;]+)")


BROKERED_PREFIXES = ("mcp:", "web:")


# --- the work order: what the brokering Claude session is asked to fetch ---------------------------------

def inbox_for(video_id: str) -> Path:
    """inbox/<video_id>/ (STUDIO_INBOX moves the root). Kept out of git: it holds licensed media."""
    root = Path(os.environ.get("STUDIO_INBOX", Path(__file__).resolve().parents[2] / "inbox"))
    return root / video_id


WORK_ORDER_RULES = [
    "Search only through the vendor's own MCP connector in this Claude session; never script its API or reuse its tokens.",
    "Download at most ONE clip per beat, and only a clip you would put in the cut: no browsing downloads, no stockpiling.",
    "A beat with no clip that truly shows its subject gets no line: leave it empty and say why in notes.md.",
    "Prefer real footage of the named subject over generic look-alikes; never pick AI-generated or illustrated clips.",
    "Record the licence exactly as the connector reports it; write license_status 'confirmed' only if it says the clip is covered by the plan.",
    "Save each file in this folder and append one JSON line per file to handoff.jsonl (fields below), with its sha256.",
]


def work_order(shotlist, video_id: str, provider: str = "storyblocks") -> dict:
    """The request for a lane-B session: the real-media beats, what each must show, and how long it runs."""
    from ..schemas.shotlist import REAL_MEDIA_TYPES
    from .queries import heuristic_queries, with_editorial
    beats = []
    for b in shotlist.beats:
        if b.shot.type not in REAL_MEDIA_TYPES:
            continue
        qs = with_editorial(heuristic_queries(b), b, shotlist.story)
        ed = b.editorial
        beats.append({
            "beat_id": b.id, "seconds": round(b.duration + 1.0, 1), "kind": b.shot.type.value,
            "narration": b.text, "show": b.visual_cue or b.shot.prompt_or_query,
            "searches": list(dict.fromkeys([*b.shot.search, *qs.queries]))[:6],
            "must_show": qs.must_show, "role": ed.media_role.value if ed and ed.media_role else None,
            "real_entity": b.shot.real_entity})
    return {"video_id": video_id, "provider": provider, "access_route": "mcp:claude-code-connector",
            "max_clips": len(beats), "rules": WORK_ORDER_RULES, "beats": beats,
            "handoff_fields": {k: (f.description or str(f.annotation)) for k, f in HandoffLine.model_fields.items()}}


def write_work_order(shotlist, video_id: str, inbox: Path | None = None, provider: str = "storyblocks") -> Path:
    """Write inbox/<video_id>/request.json and WORK_ORDER.md (the prompt to give the brokering session)."""
    inbox = inbox or inbox_for(video_id)
    inbox.mkdir(parents=True, exist_ok=True)
    wo = work_order(shotlist, video_id, provider)
    (inbox / "request.json").write_text(json.dumps(wo, indent=1))
    lines = [f"# Work order: {provider} footage for {video_id}", "",
             f"Find footage for the {len(wo['beats'])} beats in request.json through the {provider} connector.", "",
             "Rules:", *[f"- {r}" for r in wo["rules"]], "",
             "Each handoff.jsonl line has these fields:", *[f"- {k}: {v}" for k, v in wo["handoff_fields"].items()], "",
             "Beats:"]
    for b in wo["beats"]:
        lines.append(f"- {b['beat_id']} ({b['seconds']}s, {b['kind']}): {b['show']}"
                     + (f" | must show: {', '.join(b['must_show'])}" if b["must_show"] else "")
                     + f" | try: {'; '.join(b['searches'][:3])}")
    (inbox / "WORK_ORDER.md").write_text("\n".join(lines) + "\n")
    return inbox / "request.json"


VIDEO_SUFFIXES = (".mp4", ".mov", ".webm", ".mkv")


def placements(entries: list[LedgerEntry]) -> dict[str, LedgerEntry]:
    """beat id -> the brokered file placed there (footage wins over a still when a session sent both)."""
    out: dict[str, LedgerEntry] = {}
    for e in entries:
        if not e.beat_id:
            continue
        cur = out.get(e.beat_id)
        if cur is None or (not cur.asset_uri.lower().endswith(VIDEO_SUFFIXES) and e.asset_uri.lower().endswith(VIDEO_SUFFIXES)):
            out[e.beat_id] = e
    return out


def collect(video_id: str, ledger: RightsLedger, inbox: Path | None = None) -> tuple[dict[str, LedgerEntry], list[str]]:
    """Ingest a waiting handoff (if any) and return the placements ledgered for this video so far."""
    inbox = inbox or inbox_for(video_id)
    rejected: list[str] = []
    if (inbox / "handoff.jsonl").is_file():
        _, rejected = ingest(inbox, ledger, video_id)
    mine = [e for e in ledger.for_video(video_id) if (e.access_route or "").startswith(BROKERED_PREFIXES)
            and Path(e.asset_uri).parent.resolve() == inbox.resolve()]
    return placements(mine), rejected


# --- adding your own downloads ------------------------------------------------------------------------

VENDOR_DEFAULTS = {
    "storyblocks": {"license_type": "stock_subscription", "license_detail": "Storyblocks subscription licence",
                    "terms_url": "https://www.storyblocks.com/license"},
}


def add_download(video_id: str, file: Path, *, beat_id: str, asset_id: str, source_url: str, licensee: str,
                 provider: str = "storyblocks", inbox: Path | None = None, license_detail: str | None = None,
                 query: str = "", editorial: bool = False, talent_released: bool | None = None) -> dict:
    """Copy a clip you downloaded under your own licence into the video's inbox and record its handoff line.

    The licence is recorded as confirmed because you downloaded it yourself under your plan; the route says
    so (web:subscriber-download), and ingest still checks the file's hash. One clip per beat: adding a second
    file for the same beat replaces neither, so the cut takes footage over a still and the first otherwise."""
    from datetime import datetime, timezone
    import shutil
    inbox = inbox or inbox_for(video_id)
    inbox.mkdir(parents=True, exist_ok=True)
    src = Path(file)
    if not src.is_file():
        raise FileNotFoundError(src)
    dest = inbox / f"{provider}-{asset_id}{src.suffix.lower()}"
    if src.resolve() != dest.resolve():
        shutil.copy(src, dest)
    d = VENDOR_DEFAULTS.get(provider, {})
    line = HandoffLine(
        provider=provider, access_route="web:subscriber-download", provider_asset_id=asset_id, source_url=source_url,
        media_kind="video" if dest.suffix in VIDEO_SUFFIXES else "photo",
        license_type=LicenseType(d.get("license_type", "stock_subscription")),
        license_detail=license_detail or d.get("license_detail", f"{provider} licence"), licensee=licensee,
        terms_url=d.get("terms_url", source_url), license_status="confirmed",
        retrieved_at=datetime.now(timezone.utc).isoformat(timespec="seconds"), file=dest.name,
        content_sha256=sha256(dest), beat_id=beat_id, query=query, is_editorial=editorial,
        has_talent_released=talent_released, agent_session="owner download")
    with (inbox / "handoff.jsonl").open("a") as f:
        f.write(line.model_dump_json() + "\n")
    return line.model_dump(mode="json")


def main(argv=None) -> None:
    import argparse
    ap = argparse.ArgumentParser(prog="python -m studio.sourcing.brokered",
                                 description="Lane B: add clips you downloaded under your own licence to a video's inbox.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add", help="add one downloaded file for one beat")
    a.add_argument("video_id")
    a.add_argument("file", type=Path)
    a.add_argument("--beat", required=True, help="beat id from WORK_ORDER.md, e.g. c01")
    a.add_argument("--asset-id", required=True, help="the vendor's id for the clip")
    a.add_argument("--url", required=True, help="the clip's page on the vendor's site")
    a.add_argument("--licensee", default=os.environ.get("STUDIO_LICENSEE", ""), help="name on your plan (or STUDIO_LICENSEE)")
    a.add_argument("--provider", default="storyblocks")
    a.add_argument("--query", default="")
    a.add_argument("--editorial", action="store_true", help="editorial-use-only clip")
    o = sub.add_parser("order", help="print the video's work order")
    o.add_argument("video_id")
    args = ap.parse_args(argv)
    from ..config import load_env
    load_env()
    if args.cmd == "order":
        p = inbox_for(args.video_id) / "WORK_ORDER.md"
        print(p.read_text() if p.exists() else f"no work order yet: run the pipeline once for {args.video_id}")
        return
    if len(args.licensee) < 2:
        raise SystemExit("--licensee (or STUDIO_LICENSEE in .env): the name on your plan")
    print(json.dumps(add_download(args.video_id, args.file, beat_id=args.beat, asset_id=args.asset_id, source_url=args.url,
                                  licensee=args.licensee, provider=args.provider, query=args.query,
                                  editorial=args.editorial), indent=1))


if __name__ == "__main__":
    main()
