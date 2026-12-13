"""Archivist: finds real media for a beat and records where it came from.

Phase 0-1 ships one connector, LocalLibrary: a folder of already-licensed files with a
library.json index (license, source URL, attribution, tags). Library connectors to add
next, each returning the same Candidate shape: Wikimedia Commons, Library of Congress,
NASA Images, Internet Archive, Pexels/Storyblocks, an editorial library such as Getty.
Candidates are ranked by text match here; a vision model scores image-to-intent match
once a VLM provider is configured.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from ..schemas.ledger import LicenseType
from ..text import norm

STOP = {"the", "a", "an", "of", "and", "in", "on", "at", "to", "for", "with", "real_entity"}


@dataclass
class Candidate:
    path: Path
    source_name: str
    source_url: str
    license_type: LicenseType
    license_detail: str
    attribution_text: str | None
    verified: bool
    score: float
    tags: list[str]


class LocalLibrary:
    def __init__(self, root: Path):
        self.root = root
        idx = root / "library.json"
        self.items = json.loads(idx.read_text()) if idx.exists() else []

    def search(self, query: str, kind: str, limit: int = 5) -> list[Candidate]:
        q = {norm(w) for w in query.split()} - STOP
        out = []
        for it in self.items:
            if kind not in it.get("kinds", ["archival", "stock", "editorial"]):
                continue
            if not (self.root / it["file"]).is_file():  # the index is committed, the media is not
                continue
            tags = {norm(t) for t in it.get("tags", [])} | {norm(w) for w in it.get("title", "").split()}
            overlap = len(q & tags)
            if overlap == 0:
                continue
            score = overlap / max(1, len(q))
            out.append(Candidate(self.root / it["file"], it["source_name"], it["source_url"],
                                 LicenseType(it["license_type"]), it.get("license_detail", ""),
                                 it.get("attribution_text"), bool(it.get("verified", False)), round(score, 3),
                                 it.get("tags", [])))
        return sorted(out, key=lambda c: -c.score)[:limit]


def find(libraries: list[LocalLibrary], query: str, kind: str, min_score: float = 0.34) -> Candidate | None:
    best = None
    for lib in libraries:
        for c in lib.search(query, kind):
            if c.score >= min_score and (best is None or c.score > best.score):
                best = c
    return best
