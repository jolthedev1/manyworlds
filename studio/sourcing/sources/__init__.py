"""Media source connectors, chosen by env var.

STUDIO_MEDIA_SOURCES = comma list, default "pexels,pixabay,wikimedia,loc,nasa,archive,smithsonian" (all free).
Paid connectors (storyblocks, pond5, shutterstock, getty) are listed only if named here AND
their key is set; none is built yet (each needs a subscription: ask first).
"""

from __future__ import annotations

import os

from .base import MediaSource, SourceUnavailable

FREE = ["pexels", "pixabay", "wikimedia", "loc", "nasa", "archive", "smithsonian", "openverse"]
PAID = ["storyblocks", "pond5", "shutterstock", "getty"]


def registry() -> dict[str, type[MediaSource]]:
    from .archive import InternetArchiveSource
    from .loc import LibraryOfCongressSource
    from .nasa import NasaImagesSource
    from .paid import GettySource, Pond5Source, ShutterstockSource
    from .storyblocks import StoryblocksApiSource
    from .dvids import DvidsSource
    from .europeana import EuropeanaSource
    from .nara import NaraSource
    from .openverse import OpenverseSource
    from .pexels import PexelsSource
    from .pixabay import PixabaySource
    from .smithsonian import SmithsonianSource
    from .wikimedia import WikimediaSource
    return {"pexels": PexelsSource, "pixabay": PixabaySource, "wikimedia": WikimediaSource,
            "loc": LibraryOfCongressSource, "nasa": NasaImagesSource, "archive": InternetArchiveSource,
            "smithsonian": SmithsonianSource, "storyblocks": StoryblocksApiSource, "pond5": Pond5Source, "shutterstock": ShutterstockSource,
            "getty": GettySource, "openverse": OpenverseSource, "europeana": EuropeanaSource, "nara": NaraSource,
            "dvids": DvidsSource}


def sources_from_env(names: str | None = None) -> tuple[list[MediaSource], dict[str, str]]:
    """Returns (usable sources, {name: why skipped})."""
    names = names or os.environ.get("STUDIO_MEDIA_SOURCES", ",".join(FREE))
    reg, out, skipped = registry(), [], {}
    for n in [x.strip() for x in names.split(",") if x.strip()]:
        if n not in reg:
            skipped[n] = "unknown source"
            continue
        try:
            out.append(reg[n]())
        except SourceUnavailable as e:
            skipped[n] = str(e)
    return out, skipped
