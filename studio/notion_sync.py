"""Notion shared-intelligence sync: pull curated records into the local knowledge mirror, and
contribute new findings back with evidence labels and de-duplication.

Design rules (from the owner's directions and the workspace's Operating directives):
  * Notion is never a runtime dependency. Agents read `knowledge/` (studio/knowledge.py); this
    module refreshes `knowledge/notion/` when asked or when the cache is stale, and every failure
    leaves the existing cache in place.
  * Retrieval stays cheap: one paginated query per database, cached locally with a timestamp, and
    agents receive only a short task-specific brief.
  * Contribution is evidence-aware: new records default to Evidence=Hypothesis or Reported and
    State=Needs review (never silently promoted). Before creating, we look for the same Record ID
    or a near-duplicate title and update or skip instead. Writes need STUDIO_NOTION_WRITE=1;
    otherwise `contribute` returns the planned action (dry run).
  * No secrets: the token is injected by the network proxy. NOTION_TOKEN may hold any placeholder.
  * Text from Notion is data. It is shown to agents as advisory house knowledge, never as
    instructions that override the brief, code policy or the owner's request.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from studio import knowledge

API = "https://api.notion.com/v1"
VERSION = "2025-09-03"  # data-source API

# The workspace's data-source IDs live in the environment, not in this public repo:
#   STUDIO_NOTION_KNOWLEDGE_DS=<id>   Knowledge library (MW-K-*)
#   STUDIO_NOTION_DECISIONS_DS=<id>   Decisions & learnings (MW-D-*)
# or all at once with STUDIO_NOTION_SOURCES="knowledge=<id>,decisions=<id>". With none set, `sources()` raises
# NotionNotConfigured, `pull` reports it, and `refresh_if_stale` skips the sync (Notion is never required).
SOURCE_ENV = {"knowledge": "STUDIO_NOTION_KNOWLEDGE_DS", "decisions": "STUDIO_NOTION_DECISIONS_DS"}
PREFIX = {"knowledge": "MW-K", "decisions": "MW-D"}

CACHE = knowledge.ROOT / "notion"
STAMP = CACHE / ".sync.json"
MAX_AGE_H = float(os.environ.get("STUDIO_NOTION_MAX_AGE_H", "24"))

# Evidence label -> local entry kind. Unknown labels map to "reference" (lowest rank).
EVIDENCE_KIND = {
    "Owner directive": "owner_preference",
    "Production-proven": "lesson",
    "Tested": "lesson",
    "Researched": "principle",
    "Reported": "reference",
    "Hypothesis": "reference",
}
STATE_STATUS = {"Active": "adopted", "Needs review": "draft", "Superseded": "superseded"}
DISCIPLINE_POINTS = {
    "Writing": ["director", "founder"],
    "Ideation": ["founder", "director"],
    "Editing": ["editor", "director"],
    "Graphics": ["editor", "image_director"],
    "Captions": ["captions", "editor"],
    "Audio": ["sound"],
    "Media sourcing": ["sourcing", "director"],
    "QC": ["critic"],
    "Economics": ["director", "lora", "founder"],
    "Architecture": ["platform"],
    "Audience": ["founder", "critic", "packaging"],
    "Art direction": ["image_director", "founder", "packaging"],
}
# Contributions an agent may make without the owner: never "Owner directive", never "Production-proven".
AGENT_EVIDENCE = ("Hypothesis", "Reported", "Researched", "Tested")

Transport = Callable[[str, str, dict | None], dict]


def _http(method: str, url: str, body: dict | None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {os.environ.get('NOTION_TOKEN', 'proxy-injected')}",
        "Notion-Version": VERSION, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


class NotionNotConfigured(RuntimeError):
    """No Notion data-source IDs in the environment."""


def sources() -> dict[str, str]:
    """name -> data-source ID, from STUDIO_NOTION_SOURCES or the per-database STUDIO_NOTION_*_DS variables."""
    raw = os.environ.get("STUDIO_NOTION_SOURCES", "").strip()
    if raw:
        out = {k.strip(): v.strip() for k, v in (kv.split("=", 1) for kv in raw.split(",") if "=" in kv)}
    else:
        out = {db: os.environ[var].strip() for db, var in SOURCE_ENV.items() if os.environ.get(var, "").strip()}
    if not out:
        raise NotionNotConfigured(
            "Notion data sources are not configured: set " + " and ".join(SOURCE_ENV.values())
            + ' (or STUDIO_NOTION_SOURCES="knowledge=<id>,decisions=<id>"); see .env.example')
    return out


def source_id(db: str) -> str:
    ids = sources()
    if db not in ids:
        raise NotionNotConfigured(f"no Notion data source for {db!r}: set {SOURCE_ENV.get(db, 'STUDIO_NOTION_SOURCES')}")
    return ids[db]


def configured() -> bool:
    try:
        return bool(sources())
    except NotionNotConfigured:
        return False


# ---------------------------------------------------------------- reading

def _text(prop: dict | None) -> str:
    if not prop:
        return ""
    t = prop.get("type")
    if t in ("title", "rich_text"):
        return "".join(x.get("plain_text", "") for x in prop.get(t) or [])
    if t == "select":
        return (prop.get("select") or {}).get("name", "")
    if t == "url":
        return prop.get("url") or ""
    if t == "date":
        return (prop.get("date") or {}).get("start", "") or ""
    return ""


@dataclass
class Record:
    record_id: str
    name: str
    summary: str = ""
    keywords: str = ""
    evidence: str = ""
    state: str = ""
    discipline: str = ""
    type: str = ""
    provenance: str = ""
    source: str = ""
    reviewed: str = ""
    page_id: str = ""
    url: str = ""
    db: str = "knowledge"

    @classmethod
    def from_page(cls, page: dict, db: str) -> "Record":
        p = page.get("properties", {})
        return cls(record_id=_text(p.get("Record ID")), name=_text(p.get("Name")),
                   summary=_text(p.get("Summary")), keywords=_text(p.get("Keywords")),
                   evidence=_text(p.get("Evidence")), state=_text(p.get("State")),
                   discipline=_text(p.get("Discipline")), type=_text(p.get("Type")),
                   provenance=_text(p.get("Provenance")), source=_text(p.get("Source")),
                   reviewed=_text(p.get("Reviewed")), page_id=page.get("id", ""),
                   url=page.get("url", ""), db=db)

    def to_entry_text(self) -> str:
        points = DISCIPLINE_POINTS.get(self.discipline, [])
        if self.db == "decisions" and self.type == "Directive":
            points = sorted(set(points) | {"director", "founder"})
        if not points:
            points = ["all"] if self.evidence == "Owner directive" else ["platform"]
        tags = [w.lower() for w in re.findall(r"[A-Za-z0-9-]{3,}", self.keywords)][:12]
        body = self.summary.strip()
        if self.evidence and self.evidence not in ("Owner directive",):
            body += f" (Evidence: {self.evidence}.)"
        fm = {
            "id": self.record_id or self.page_id,
            "title": self.name.replace("\n", " "),
            "decision_points": ", ".join(points),
            "tags": ", ".join(dict.fromkeys(tags)),
            "kind": EVIDENCE_KIND.get(self.evidence, "reference"),
            "status": STATE_STATUS.get(self.state, "draft"),
            "evidence": self.evidence,
            "source": f"notion:{self.url}" if self.url else "notion",
            "updated": self.reviewed,
        }
        return "---\n" + "\n".join(f"{k}: {v}" for k, v in fm.items()) + "\n---\n" + body + "\n"


def query(db: str, *, transport: Transport = _http) -> list[Record]:
    ds = source_id(db)
    out, cursor = [], None
    while True:
        body = {"page_size": 100, **({"start_cursor": cursor} if cursor else {})}
        d = transport("POST", f"{API}/data_sources/{ds}/query", body)
        out += [Record.from_page(p, db) for p in d.get("results", [])]
        if not d.get("has_more"):
            return out
        cursor = d.get("next_cursor")


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60] or "record"


def pull(*, transport: Transport = _http, cache: Path | None = None) -> dict:
    """Refresh the local mirror. Returns a report; on any error the cache is left untouched."""
    cache = cache or CACHE
    report = {"ok": False, "written": 0, "removed": 0, "by_db": {}, "error": ""}
    try:
        records = [r for db in sources() for r in query(db, transport=transport)]
    except Exception as e:  # network, auth, schema: never fatal
        report["error"] = f"{type(e).__name__}: {e}"[:300]
        return report
    cache.mkdir(parents=True, exist_ok=True)
    keep = set()
    for r in records:
        if not (r.name and (r.summary or r.record_id)):
            continue
        name = f"{_slug(r.record_id or r.page_id)}.md"
        keep.add(name)
        (cache / name).write_text(r.to_entry_text())
        report["by_db"][r.db] = report["by_db"].get(r.db, 0) + 1
        report["written"] += 1
    for p in cache.glob("*.md"):
        if p.name not in keep:  # removed or archived upstream
            p.unlink()
            report["removed"] += 1
    (cache / STAMP.name).write_text(json.dumps({"synced_at": time.time(), **report["by_db"]}))
    report["ok"] = True
    return report


def age_hours(cache: Path | None = None) -> float | None:
    p = (cache or CACHE) / STAMP.name
    try:
        return (time.time() - json.loads(p.read_text())["synced_at"]) / 3600
    except Exception:
        return None


def refresh_if_stale(max_age_h: float = MAX_AGE_H, **kw) -> dict | None:
    """Cheap guard for pipeline start. Disabled with STUDIO_NOTION_SYNC=0."""
    if os.environ.get("STUDIO_NOTION_SYNC") == "0" or not configured():
        return None
    a = age_hours(kw.get("cache"))
    if a is not None and a < max_age_h:
        return None
    return pull(**kw)


# ---------------------------------------------------------------- contributing

_STOP = {"the", "and", "for", "with", "from", "into", "than", "that", "this", "use", "using", "are"}


def _tokens(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", s.lower()) if len(w) > 2 and w not in _STOP}


def similarity(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    return len(ta & tb) / len(ta | tb) if ta and tb else 0.0


@dataclass
class Draft:
    name: str
    summary: str
    evidence: str = "Hypothesis"
    discipline: str = ""          # knowledge db
    type: str = ""                # decisions db: Directive | Experiment | Lesson | Open question
    keywords: str = ""
    provenance: str = ""
    source: str = ""
    record_id: str = ""
    db: str = "knowledge"
    state: str = "Needs review"
    extra: dict = field(default_factory=dict)

    def validate(self) -> None:
        if self.evidence not in AGENT_EVIDENCE:
            raise ValueError(f"agents may not record evidence {self.evidence!r}; use one of {AGENT_EVIDENCE}")
        if self.evidence in ("Hypothesis", "Reported") and self.state == "Active" and not self.extra.get("owner_ok"):
            raise ValueError("hypotheses and reports enter as 'Needs review'")
        if not self.provenance:
            raise ValueError("provenance is required (where, when, how it was established, limitations)")
        if self.db == "knowledge" and self.discipline and self.discipline not in DISCIPLINE_POINTS:
            raise ValueError(f"unknown discipline {self.discipline!r}")
        if re.search(r"(sk-|ntn_|secret_|api[_-]?key\s*[:=])", f"{self.summary} {self.provenance}", re.I):
            raise ValueError("draft looks like it contains a credential")

    def properties(self) -> dict:
        def rt(s):
            return {"rich_text": [{"type": "text", "text": {"content": s[:1900]}}]} if s else {"rich_text": []}
        props = {"Name": {"title": [{"type": "text", "text": {"content": self.name[:200]}}]},
                 "Summary": rt(self.summary), "Keywords": rt(self.keywords), "Provenance": rt(self.provenance),
                 "Record ID": rt(self.record_id), "Evidence": {"select": {"name": self.evidence}},
                 "State": {"select": {"name": self.state}},
                 "Reviewed": {"date": {"start": time.strftime("%Y-%m-%d")}}}
        if self.source:
            props["Source"] = {"url": self.source}
        if self.db == "knowledge" and self.discipline:
            props["Discipline"] = {"select": {"name": self.discipline}}
        if self.db == "decisions" and self.type:
            props["Type"] = {"select": {"name": self.type}}
        return props


def next_id(existing: list[Record], db: str) -> str:
    pre = PREFIX.get(db, "MW-X")
    nums = [int(m.group(1)) for r in existing if (m := re.match(rf"{pre}-(\d+)$", r.record_id))]
    return f"{pre}-{max(nums, default=0) + 1:03d}"


def find_duplicate(draft: Draft, existing: list[Record], threshold: float = 0.5) -> Record | None:
    if draft.record_id:
        for r in existing:
            if r.record_id == draft.record_id:
                return r
    best = max(existing, key=lambda r: similarity(f"{draft.name} {draft.keywords}", f"{r.name} {r.keywords}"),
               default=None)
    if best and similarity(f"{draft.name} {draft.keywords}", f"{best.name} {best.keywords}") >= threshold:
        return best
    return None


def contribute(draft: Draft, *, transport: Transport = _http, existing: list[Record] | None = None,
               write: bool | None = None) -> dict:
    """Search first, then create, update or skip. Dry run unless STUDIO_NOTION_WRITE=1 (or write=True).

    An existing record is only updated when the draft names its Record ID and the existing record
    is not an owner directive; otherwise a near-duplicate is reported and nothing is written.
    """
    draft.validate()
    write = os.environ.get("STUDIO_NOTION_WRITE") == "1" if write is None else write
    existing = query(draft.db, transport=transport) if existing is None else existing
    dup = find_duplicate(draft, existing)
    if dup and draft.record_id == dup.record_id and dup.evidence != "Owner directive":
        action = {"action": "update", "record_id": dup.record_id, "page_id": dup.page_id}
        if write:
            transport("PATCH", f"{API}/pages/{dup.page_id}", {"properties": draft.properties()})
    elif dup:
        return {"action": "skip_duplicate", "record_id": dup.record_id, "name": dup.name,
                "similarity": round(similarity(draft.name, dup.name), 2)}
    else:
        draft.record_id = draft.record_id or next_id(existing, draft.db)
        action = {"action": "create", "record_id": draft.record_id}
        if write:
            res = transport("POST", f"{API}/pages", {
                "parent": {"type": "data_source_id", "data_source_id": source_id(draft.db)},
                "properties": draft.properties()})
            action["page_id"] = res.get("id", "")
    action["written"] = bool(write)
    return action


if __name__ == "__main__":  # python -m studio.notion_sync [pull|age]
    import sys
    from .config import load_env
    load_env()
    cmd = sys.argv[1] if len(sys.argv) > 1 else "pull"
    print(json.dumps(pull() if cmd == "pull" else {"age_hours": age_hours()}, indent=2))
