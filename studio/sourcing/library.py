"""The media library: every accepted sourced asset, cached for reuse across videos.

library/library.json keeps the original LocalLibrary fields (so the Archivist still reads it)
plus: provider ids, licence status, sha256, a perceptual hash, a text embedding of its
title/tags/queries, and where it has been used. Later videos search here first.

Dedupe: an asset is the same if its sha256 matches, its provider id matches, or its
perceptual hash is within 6 bits (a resized or re-encoded copy).

Embeddings: HashEmbedder (feature-hashed words, no model download) is the default. The
Embedder interface takes a CLIP-style model later without changing the index format; the
index records which embedder wrote each vector.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import threading
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np

from .models import LicenseStatus, SourceCandidate

DIM = 256


class HashEmbedder:
    name = "hash256-v1"

    def embed_text(self, text: str) -> list[float]:
        v = np.zeros(DIM, dtype=np.float32)
        words = [w.rstrip("s") for w in re.findall(r"[a-z0-9]{3,}", text.lower())]
        for tok in words + [a + "_" + b for a, b in zip(words, words[1:], strict=False)]:
            h = int.from_bytes(hashlib.md5(tok.encode()).digest()[:4], "big")
            v[h % DIM] += 1.0 if "_" not in tok else 0.5
        n = float(np.linalg.norm(v))
        return [round(float(x / n), 4) for x in v] if n else v.tolist()


def cosine(a, b) -> float:
    if not a or not b:
        return 0.0
    return float(sum(x * y for x, y in zip(a, b, strict=True)) / ((math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))) or 1))


def dhash_file(path: Path) -> str | None:
    """64-bit difference hash of an image, or of a video's middle frame."""
    img = None
    if path.suffix.lower() in (".mp4", ".mov", ".webm", ".mkv", ".ogv"):
        cap = cv2.VideoCapture(str(path))
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, n // 2))
        ok, img = cap.read()
        cap.release()
        if not ok:
            return None
    else:
        img = cv2.imread(str(path))
    if img is None:
        return None
    return dhash_img(img)


def dhash_img(img) -> str:
    g = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (9, 8), interpolation=cv2.INTER_AREA)
    bits = (g[:, 1:] > g[:, :-1]).flatten()
    return f"{int(''.join('1' if b else '0' for b in bits), 2):016x}"


def hamming_hex(a: str | None, b: str | None) -> int:
    if not a or not b:
        return 64
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class MediaLibrary:
    def __init__(self, root: Path, embedder=None):
        self.root = Path(root)
        self.index = self.root / "library.json"
        self.embedder = embedder or HashEmbedder()
        self._lock = threading.Lock()
        self.items: list[dict] = json.loads(self.index.read_text()) if self.index.exists() else []

    def save(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        tmp = self.index.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.items, indent=1))
        tmp.replace(self.index)

    # ---- lookup ----
    def find_same(self, *, sha256: str | None = None, dhash: str | None = None, provider_key: str | None = None,
                  max_bits: int = 6) -> dict | None:
        for it in self.items:
            if sha256 and it.get("sha256") == sha256:
                return it
            if provider_key and it.get("provider_key") == provider_key:
                return it
            if dhash and hamming_hex(dhash, it.get("dhash")) <= max_bits:
                return it
        return None

    def used_by_channel(self, item: dict, channel: str, exclude_video: str | None = None) -> list[str]:
        return sorted({u["video_id"] for u in item.get("used_in", [])
                       if u.get("channel") == channel and u["video_id"] != exclude_video})

    def search(self, queries: list[str], kind: str, *, channel: str, video_id: str, allow_reuse_in_channel: bool,
               min_similarity: float = 0.55, limit: int = 5) -> list[tuple[float, dict]]:
        """Cached assets that fit these queries, best first. Excludes this channel's past assets
        unless reuse is allowed, and anything used in this video already."""
        qv = [self.embedder.embed_text(q) for q in queries]
        out = []
        for it in self.items:
            if kind not in it.get("media", ["photo"]) or it.get("license_status") == LicenseStatus.unconfirmed.value:
                continue
            if any(u["video_id"] == video_id for u in it.get("used_in", [])):
                continue
            if not allow_reuse_in_channel and self.used_by_channel(it, channel):
                continue
            if not (self.root / it["file"]).exists():
                continue
            emb = it.get("embedding")
            sim = max((cosine(v, emb) for v in qv), default=0.0) if emb else 0.0
            if sim >= min_similarity:
                out.append((round(sim, 3), it))
        return sorted(out, key=lambda x: -x[0])[:limit]

    def previous_pick(self, video_id: str, beat_id: str, queries: list[str], *, min_similarity: float = 0.45
                      ) -> tuple[float, dict] | None:
        """This beat's own pick from an earlier run of the same video (plan-only first, render later), if
        its file is still here and it still fits the beat's searches (the direction may have changed)."""
        qv = [self.embedder.embed_text(q) for q in queries]
        for it in self.items:
            if not any(u["video_id"] == video_id and u.get("beat_id") == beat_id for u in it.get("used_in", [])):
                continue
            if it.get("license_status") == LicenseStatus.unconfirmed.value or not (self.root / it["file"]).exists():
                continue
            emb = it.get("embedding")
            sim = max((cosine(v, emb) for v in qv), default=0.0) if emb else 0.0
            if sim >= min_similarity:
                return round(sim, 3), it
        return None

    # ---- add / use ----
    def add(self, c: SourceCandidate, file: Path, *, queries: list[str]) -> dict:
        """Copy a downloaded file into the library (deduped) and index it. Returns the item."""
        sha = sha256_file(file)
        dh = dhash_file(file)
        with self._lock:
            same = self.find_same(sha256=sha, provider_key=c.key, dhash=dh)
            if same:
                same.setdefault("queries", [])
                same["queries"] = sorted(set(same["queries"]) | set(queries))[:20]
                self.save()
                return same
            rel = Path("sourced") / c.provider / f"{re.sub(r'[^A-Za-z0-9_.-]', '_', c.provider_id)[:80]}{file.suffix.lower()}"
            dest = self.root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(file, dest)
            kinds = ["stock"] if c.provider in ("pexels", "pixabay") else ["archival", "stock"]
            item = {
                "file": rel.as_posix(), "title": c.title[:200], "tags": c.tags[:30], "kinds": kinds,
                "media": [c.kind.value],
                "source_name": f"{c.provider}" + (f": {c.creator}" if c.creator else ""),
                "source_url": c.page_url, "license_type": c.license_type.value if c.license_type else None,
                "license_detail": " ".join(x for x in [c.license_name, c.license_url or ""] if x),
                "attribution_text": c.attribution_text, "verified": False,
                "license_status": c.license_status.value, "license_note": c.license_note,
                "terms_url": c.terms_url, "creator": c.creator, "restrictions": c.restrictions,
                "provider": c.provider, "provider_id": c.provider_id, "provider_key": c.key,
                "date": c.date, "width": c.width, "height": c.height, "duration": c.duration,
                "sha256": sha, "dhash": dh, "queries": queries[:20],
                "embedding": self.embedder.embed_text(" ".join([c.title, c.description[:300], " ".join(c.tags), *queries])),
                "embedder": self.embedder.name, "added_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "used_in": [],
            }
            self.items.append(item)
            self.save()
            return item

    def mark_used(self, item: dict, *, video_id: str, channel: str, beat_id: str) -> None:
        with self._lock:
            uses = item.setdefault("used_in", [])
            if not any(u["video_id"] == video_id and u["beat_id"] == beat_id for u in uses):
                uses.append({"video_id": video_id, "channel": channel, "beat_id": beat_id})
            self.save()

    def path(self, item: dict) -> Path:
        return self.root / item["file"]

    def candidate(self, item: dict) -> SourceCandidate:
        """A cached item as a candidate (licence fields as captured when it was first sourced)."""
        from ..schemas.ledger import LicenseType
        return SourceCandidate(
            provider=item.get("provider") or "library", provider_id=item.get("provider_id") or item["file"],
            kind=item.get("media", ["photo"])[0], title=item.get("title", ""), tags=item.get("tags", []),
            page_url=item.get("source_url") or "", width=item.get("width"), height=item.get("height"),
            duration=item.get("duration"), date=item.get("date"), creator=item.get("creator"),
            license_type=LicenseType(item["license_type"]) if item.get("license_type") else None,
            license_name=item.get("license_detail", ""), terms_url=item.get("terms_url"),
            license_status=LicenseStatus(item.get("license_status") or ("confirmed" if item.get("verified") else "lead")),
            license_note=item.get("license_note", ""), attribution_text=item.get("attribution_text"),
            restrictions=item.get("restrictions", []))
