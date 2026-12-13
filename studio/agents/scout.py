"""Scout: finds outlier videos (views far above what the channel's size predicts) and
writes the case for each candidate niche.

Needs YOUTUBE_API_KEY (YouTube Data API v3). Quota: search.list costs 100 units, the
stats calls 1 unit per 50 ids; the default daily quota is 10,000 units.
"""

from __future__ import annotations

import json
import os
import statistics
import urllib.parse
import urllib.request

from pydantic import BaseModel

from ..llm import LLM, dumps
from ..providers.base import ProviderNotConfigured
from ..schemas.creative import NicheCase, Opportunity

API = "https://www.googleapis.com/youtube/v3"


def _get(path: str, **params) -> dict:
    key = os.environ.get("YOUTUBE_API_KEY")
    if not key:
        raise ProviderNotConfigured("set YOUTUBE_API_KEY for the Scout")
    url = f"{API}/{path}?" + urllib.parse.urlencode({**params, "key": key})
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.loads(r.read())


def outliers(query: str, *, published_after: str, max_results: int = 50, min_ratio: float = 3.0) -> list[Opportunity]:
    found = _get("search", part="snippet", q=query, type="video", order="viewCount", videoDuration="long",
                 publishedAfter=published_after, maxResults=min(50, max_results))
    ids = [i["id"]["videoId"] for i in found.get("items", [])]
    if not ids:
        return []
    vids = _get("videos", part="statistics,snippet", id=",".join(ids))["items"]
    chan_ids = sorted({v["snippet"]["channelId"] for v in vids})
    chans = {c["id"]: c for c in _get("channels", part="statistics", id=",".join(chan_ids[:50]))["items"]}
    out = []
    for v in vids:
        ch = chans.get(v["snippet"]["channelId"], {})
        views = int(v["statistics"].get("viewCount", 0))
        subs = int(ch.get("statistics", {}).get("subscriberCount", 0) or 0)
        ratio = views / subs if subs else None
        if ratio is None or ratio >= min_ratio:
            out.append(Opportunity(video_url=f"https://www.youtube.com/watch?v={v['id']}", title=v["snippet"]["title"],
                                   channel=v["snippet"]["channelTitle"], views=views, channel_subscribers=subs or None,
                                   outlier_ratio=round(ratio, 2) if ratio else None,
                                   published_at=v["snippet"]["publishedAt"]))
    return sorted(out, key=lambda o: -(o.outlier_ratio or 0))


class NicheCases(BaseModel):
    cases: list[NicheCase]


def niche_cases(llm: LLM, seeds: list[str], evidence: dict[str, list[Opportunity]]) -> list[NicheCase]:
    """Score candidate niches on CPM, demand and gaps, style fit, media availability and
    rights risk, and write the case for each."""
    medians = {k: statistics.median([o.views for o in v]) if v else 0 for k, v in evidence.items()}
    out = llm.structured(
        agent="scout", schema=NicheCases,
        system=("You are the Scout for a studio that makes faceless long-form documentaries: narration, licensed and "
                "archival media, coded motion graphics, illustrated AI images. You recommend channel niches with evidence."),
        prompt=(f"Candidate niches: {dumps(seeds)}\n\nOutlier evidence per niche (views far above channel size):\n"
                f"{dumps({k: [o.model_dump() for o in v[:15]] for k, v in evidence.items()})}\n\nMedian views of these "
                f"outliers: {dumps(medians)}\n\nFor each niche, write a case: a specific angle that fills a gap, scores "
                "(rpm_estimate_usd from typical RPM for the category, demand, gap, style_fit, media_availability, "
                "rights_risk), benchmark channels, evidence and risks. Be skeptical; say when evidence is thin."),
    )
    return out.cases
