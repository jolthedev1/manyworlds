"""Paid stock libraries: placeholders only. Each needs a subscription, so none is built.

A paid source is never usable by default: the constructor raises SourceUnavailable. Only with
both its key env var and STUDIO_ALLOW_PAID_SOURCES=1 does it construct, and then search()
raises NotImplementedError, so nobody is billed by accident.
"""

from __future__ import annotations

import os

from ..models import MediaKind, SourceCandidate
from .base import MediaSource, SourceUnavailable

MESSAGE = "paid source: not built; needs a subscription — ask before adding"


class _PaidSource(MediaSource):
    free = False
    kinds = (MediaKind.photo, MediaKind.video)
    key_env: str = ""

    def __init__(self):
        if not (os.environ.get(self.key_env) and os.environ.get("STUDIO_ALLOW_PAID_SOURCES") == "1"):
            raise SourceUnavailable(MESSAGE)

    def search(self, http, query: str, kind: MediaKind, limit: int = 8) -> list[SourceCandidate]:
        raise NotImplementedError(MESSAGE)

    def resolve_download(self, http, c: SourceCandidate) -> str:
        raise NotImplementedError(MESSAGE)


class StoryblocksSource(_PaidSource):
    name = "storyblocks"
    key_env = "STORYBLOCKS_API_KEY"
    terms_url = "https://www.storyblocks.com/license"


class Pond5Source(_PaidSource):
    name = "pond5"
    key_env = "POND5_API_KEY"
    terms_url = "https://www.pond5.com/legal/license"


class ShutterstockSource(_PaidSource):
    name = "shutterstock"
    key_env = "SHUTTERSTOCK_API_KEY"
    terms_url = "https://www.shutterstock.com/license"


class GettySource(_PaidSource):
    name = "getty"
    key_env = "GETTY_API_KEY"
    terms_url = "https://www.gettyimages.com/eula"
