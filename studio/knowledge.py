"""House knowledge: short, curated entries that agents may consult at named decision points.

This is advisory context, never a dependency. If `knowledge/` is empty or missing, every lookup
returns nothing and the pipeline behaves exactly as before. Executable truth stays canonical in
code and config (style cards, channel bibles, schemas, the adapter registry). An entry that
should *bind* production is promoted into one of those, and the entry then points to it.

Entries are markdown files with a small front-matter block:

    ---
    id: captions-editorial
    title: Captions are an editorial decision
    decision_points: editor, captions, critic
    tags: captions, typography
    kind: principle | technique | owner_preference | lesson | case_study | reference
    status: adopted | draft | superseded
    source: notion:<page url> | repo | owner
    updated: 2026-12-12
    ---
    body...

The intended home for the long form is a Notion workspace (see docs/KNOWLEDGE_LIBRARY.md); this
folder is its small, versioned, offline mirror: the parts agents actually read.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent / "knowledge"
KINDS = ("owner_preference", "principle", "technique", "lesson", "case_study", "reference")
_KIND_RANK = {k: i for i, k in enumerate(KINDS)}  # owner preferences first


class Entry(BaseModel):
    id: str
    title: str
    decision_points: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    kind: str = "principle"
    status: str = "adopted"
    source: str = "repo"
    evidence: str = ""  # Notion evidence label when synced (Owner directive, Tested, Reported, Hypothesis...)
    updated: str = ""
    body: str = ""
    path: str = ""


_FM = re.compile(r"^---\n(.*?)\n---\n?(.*)$", re.S)
_LISTS = {"decision_points", "tags"}


def parse(text: str, path: str = "") -> Entry:
    m = _FM.match(text)
    if not m:
        raise ValueError(f"{path or 'entry'}: missing front matter")
    meta: dict = {}
    for line in m.group(1).splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        k, v = k.strip(), v.strip()
        meta[k] = [x.strip() for x in v.split(",") if x.strip()] if k in _LISTS else v
    if "id" not in meta or "title" not in meta:
        raise ValueError(f"{path or 'entry'}: id and title are required")
    return Entry(**meta, body=m.group(2).strip(), path=path)


def load(root: Path | None = None) -> list[Entry]:
    root = root or ROOT
    if not root.exists():
        return []
    out = []
    for p in sorted(root.rglob("*.md")):
        if p.name.lower() == "readme.md":
            continue
        st = p.stat()
        key = (str(p), st.st_mtime_ns, st.st_size)  # an edited file is re-read
        if key not in _PARSED:
            _PARSED[key] = parse(p.read_text(), str(p))
        out.append(_PARSED[key])
    return out


_PARSED: dict[tuple[str, int, int], Entry] = {}


def lookup(decision_point: str, *, tags: list[str] | None = None, entries: list[Entry] | None = None,
           budget_chars: int = 2400, limit: int = 6) -> list[Entry]:
    """Entries for one decision point, most binding first, within a character budget.

    Ranking: owner preferences, then principles, techniques and lessons; within a kind, more tag
    overlap and newer entries first. Drafts and superseded entries are never returned.
    """
    entries = load() if entries is None else entries
    want = {t.lower() for t in tags or []}
    dp = decision_point.lower()
    hits = [e for e in entries if e.status == "adopted" and (dp in {d.lower() for d in e.decision_points}
                                                             or "all" in e.decision_points)]
    hits.sort(key=lambda e: e.updated, reverse=True)  # newest first within equal rank (stable sort below)
    hits.sort(key=lambda e: (_KIND_RANK.get(e.kind, 9), -len(want & {t.lower() for t in e.tags})))
    out, used = [], 0
    for e in hits:
        cost = len(e.title) + len(e.body) + 8
        if out and used + cost > budget_chars:
            continue
        out.append(e)
        used += cost
        if len(out) >= limit:
            break
    return out


def brief(decision_point: str, **kw) -> str:
    """A prompt-ready block, or "" when there is nothing relevant (callers append it unconditionally)."""
    if os.environ.get("STUDIO_KNOWLEDGE") == "0":
        return ""
    es = lookup(decision_point, **kw)
    if not es:
        return ""
    parts = [f"- [{(e.evidence or e.kind.replace('_', ' ')).lower()}] {e.title}: {' '.join(e.body.split())}"
             for e in es]
    return ("\nHouse knowledge (advisory; the brief and the owner's instructions in this request win if they "
            "conflict):\n" + "\n".join(parts))
