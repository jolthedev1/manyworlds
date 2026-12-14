"""The connector interface. A connector turns a query into SourceCandidates with the licence
already normalised, and knows how to fetch a preview and the full file."""

from __future__ import annotations

from abc import ABC, abstractmethod

from ..models import MediaKind, SourceCandidate


class SourceUnavailable(RuntimeError):
    """Raised by a connector's constructor when it can't be used (no key, paid and not opted in)."""


class MediaSource(ABC):
    name: str = "base"
    free: bool = True
    kinds: tuple[MediaKind, ...] = (MediaKind.photo,)
    terms_url: str = ""
    max_queries: int | None = None  # sources with tight rate limits get only the best queries
    # 'stock': a commercial-style library tagged with plain words (Pixabay, Pexels, Storyblocks): it gets
    # plain-word queries, never archive proper nouns. 'archive': captioned collections (Wikimedia, LOC...)
    catalog: str = "archive"

    @abstractmethod
    def search(self, http, query: str, kind: MediaKind, limit: int = 8) -> list[SourceCandidate]:
        """Search; return candidates with licence fields filled (status unconfirmed if unknown)."""

    def confirm_license(self, http, c: SourceCandidate) -> SourceCandidate:
        """Second check before download (e.g. Wikimedia file page, LOC item rights). Default: as is."""
        return c

    def resolve_download(self, http, c: SourceCandidate) -> str:
        """URL of the full-size file (or the largest sensible rendition)."""
        if not c.download_url:
            raise ValueError(f"{c.key}: no download url")
        return c.download_url

    def headers(self) -> dict:
        return {}
