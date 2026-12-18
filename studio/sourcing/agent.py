"""Sourcing agent: finds the best real media for a beat, autonomously.

    queries -> library (reuse) -> sources in parallel -> licence filter -> previews (parallel)
    -> technical filter -> rank -> confirm licence -> download -> library + ledger fields

It never downloads from platforms whose terms forbid it, never takes an asset whose licence
can't be confirmed, and flags beats that need licensed news footage for a person instead of
searching. Every decision is counted per provider for the sourcing report.
"""

from __future__ import annotations

import contextlib
import io
import json
import logging
import os
import re
import subprocess
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor
from concurrent.futures import wait as futures_wait
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

from ..schemas.channel import ChannelBible
from ..schemas.ledger import LedgerEntry
from ..schemas.shotlist import Beat, Energy
from .http import BlockedHost, check_host
from .library import MediaLibrary, sha256_file
from .models import LicenseStatus, MediaKind, QuerySet, SourceCandidate
from .queries import make_queries, queries_for

log = logging.getLogger("studio")
from .rank import Ranked, editorial_gate, rank, technical

TECH_REASONS = ("too small", "portrait", "no preview", "preview unreadable", "blurry", "watermark (", "duplicate of")
NEWS = re.compile(r"\b(news (footage|clip|broadcast|report)|broadcast footage|tv (news|report)|anchor desk|press conference"
                  r"|cable news|newscast|on-air)\b", re.I)


@dataclass
class ProviderStats:
    queries: int = 0
    results: int = 0
    license_rejected: int = 0
    previews: int = 0
    tech_rejected: int = 0
    ranked: int = 0
    won: int = 0
    errors: list[str] = field(default_factory=list)


@dataclass
class SourcingOutcome:
    beat_id: str
    status: str  # sourced | library | flagged | failed
    reason: str = ""
    path: str | None = None
    candidate: dict | None = None
    score: float | None = None
    method: str = ""
    queries: list[str] = field(default_factory=list)
    candidates_seen: int = 0
    candidates_reviewed: int = 0
    rejections: dict[str, int] = field(default_factory=dict)
    top: list[dict] = field(default_factory=list)
    stats: dict[str, dict] = field(default_factory=dict)
    seconds: float = 0.0
    role: str | None = None
    must_show: str = ""
    depicts: str | None = None
    why: str | None = None
    retry_after: float | None = None  # failed only because hosts asked us to wait: worth trying again after this

    def to_json(self) -> dict:
        return asdict(self)


SEARCH_THREADS = 48


def interleave(groups: list[list]) -> list:
    """Round-robin merge: [[a1,a2],[b1],[c1,c2]] -> [a1,b1,c1,a2,c2]."""
    out, i = [], 0
    while any(i < len(g) for g in groups):
        out += [g[i] for g in groups if i < len(g)]
        i += 1
    return out


class SourcingAgent:
    def __init__(self, *, sources, http, library: MediaLibrary, workdir: Path, bible: ChannelBible, video_id: str,
                 llm=None, costs=None, per_query: int = 6, max_previews: int = 14, kinds=("photo", "video"),
                 story=None):
        self.sources, self.http, self.library = sources, http, library
        self.workdir, self.bible, self.video_id, self.llm, self.costs = Path(workdir), bible, video_id, llm, costs
        self.per_query, self.max_previews = per_query, max_previews
        self.story = story
        self.kinds = [MediaKind(k) for k in kinds]
        self.used_hashes: list[str] = []
        self.used_titles: list[str] = []
        self.outcomes: list[SourcingOutcome] = []
        self.by_name = {s.name: s for s in sources}
        self.search_deadline = float(os.environ.get("STUDIO_SEARCH_DEADLINE_S", "75"))
        # with this many candidates in hand after this long, a slow host is not waited for (its late
        # answers still land in the cache); thin results wait the full deadline
        self.enough_after_s = float(os.environ.get("STUDIO_SEARCH_ENOUGH_S", "20"))
        self.enough_candidates = int(os.environ.get("STUDIO_SEARCH_ENOUGH_N", "30"))

    # ---------------- public ----------------
    def can_prefetch(self) -> bool:
        """Only when the search writing is answered from a cache (or not used): a warm-up must never pay twice."""
        return hasattr(self.http, "hits") and (self.llm is None or type(self.llm).__name__ == "CachedLLM")

    def prefetch(self, beats: list[Beat], workers: int = 3) -> ThreadPoolExecutor | None:
        """Warm the caches for beats still to come: write their searches and run them in the background.

        Nothing is chosen or downloaded here; the serial pass later finds its searches already answered.
        Per-host limits still hold (same HTTP client). Returns the executor (shut it down when done)."""
        if not self.can_prefetch() or not beats:
            return None
        ex = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="prefetch")

        quiet = getattr(self.http, "background", contextlib.nullcontext)

        def warm(beat: Beat) -> None:
            with quiet():
                _warm(beat)

        def _warm(beat: Beat) -> None:
            try:
                qs = make_queries(beat, llm=self.llm, channel=self.bible.niche, video_id=self.video_id, story=self.story)
                for s in self.sources:
                    for k in self._kinds_for(beat):
                        if k in s.kinds:
                            for q in queries_for(qs, s):
                                try:
                                    s.search(self.http, q, k, self.per_query)
                                except Exception:  # noqa: BLE001 - a warm-up miss costs nothing
                                    pass
            except Exception:  # noqa: BLE001
                pass

        for b in beats:
            ex.submit(warm, b)
        return ex

    def source(self, beat: Beat) -> SourcingOutcome:
        t0 = time.time()
        out = self._source(beat)
        out.seconds = round(time.time() - t0, 2)
        self.outcomes.append(out)
        log = self.workdir / "sourcing" / f"{beat.id}.json"
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(json.dumps(out.to_json(), indent=1, default=str))
        _progress(beat, out)
        return out

    def ledger_entry(self, beat: Beat, out: SourcingOutcome, asset_uri: str, entry_id: str) -> LedgerEntry:
        """Everything the licence needs, captured automatically from the winning candidate."""
        c = SourceCandidate.model_validate(out.candidate)
        review = c.license_note or None
        if c.license_status == LicenseStatus.lead:
            review = (review + "; " if review else "") + "licence is a lead: verify on the source page before publishing"
        if c.restrictions:
            review = (review + "; " if review else "") + "restrictions: " + ", ".join(c.restrictions)
        return LedgerEntry(
            id=entry_id, video_id=self.video_id, beat_id=beat.id, asset_uri=asset_uri, source_url=c.page_url,
            source_name=f"{c.provider}" + (f": {c.creator}" if c.creator else ""), license_type=c.license_type,
            license_detail=" ".join(x for x in [c.license_name, c.license_url or ""] if x).strip(),
            attribution_text=c.attribution_text, clip_seconds_used=beat.duration if c.kind == MediaKind.video else None,
            verified=False, notes=f"sourced for '{beat.intent[:80]}'; query '{c.query}'; score {out.score}",
            provider=c.provider, provider_asset_id=c.provider_id, creator=c.creator, license_url=c.license_url,
            terms_url=c.terms_url, license_status=c.license_status.value, restrictions=c.restrictions,
            content_sha256=sha256_file(Path(out.path)) if out.path else None,
            retrieved_at=datetime.now(timezone.utc).isoformat(timespec="seconds"), review_note=review)

    # ---------------- steps ----------------
    def _source(self, beat: Beat) -> SourcingOutcome:
        cue = " ".join([beat.visual_cue, beat.intent, beat.shot.prompt_or_query])
        if NEWS.search(cue):
            return SourcingOutcome(beat.id, "flagged", reason="needs licensed news clip (never pulled from video platforms); "
                                   "recreate with the evidence kit or license the clip")
        qs = make_queries(beat, llm=self.llm, channel=self.bible.niche, video_id=self.video_id, story=self.story)
        out = SourcingOutcome(beat.id, "failed", queries=qs.queries, role=qs.role, must_show=" / ".join(
            qs.must_show[:1] + qs.subject_terms[:3]))
        mix = self.bible.source_mix

        # 0. this beat's own pick from an earlier run of this video (plan-only, then render): keep it
        prev = getattr(self.library, "previous_pick", None)
        hit = prev(self.video_id, beat.id, qs.queries) if prev else None
        if hit is not None:
            sim, item = hit
            c = self.library.candidate(item)
            if c.license_type is not None:
                self._accept(beat, item, c)
                out.status, out.path, out.candidate = "library", str(self.library.path(item)), c.model_dump(mode="json")
                out.score, out.method = sim, "library"
                out.reason = "this beat's pick from an earlier run of this video"
                out.depicts, out.why = _depicts(c), out.reason
                return out

        # 1. library first
        for kind in self._kinds_for(beat):
            hits = self.library.search(qs.queries, kind.value, channel=self.bible.id, video_id=self.video_id,
                                       allow_reuse_in_channel=mix.allow_reuse_in_channel)
            for sim, item in hits:
                p = self.library.path(item)
                if not p.is_file():  # indexed but the media is not on this machine
                    continue
                if item.get("dhash") and any(_close(item["dhash"], h) for h in self.used_hashes):
                    continue
                c = self.library.candidate(item)
                if c.license_status == LicenseStatus.unconfirmed or c.license_type is None:
                    continue
                if editorial_gate(c, qs, vision=False):  # the library holds media for other stories too
                    continue
                self._accept(beat, item, c)
                out.status, out.path, out.candidate, out.score = "library", str(p), c.model_dump(mode="json"), sim
                out.method, out.reason = "library", f"reused cached asset (similarity {sim})"
                return out

        # 2. search every source x query x kind in parallel
        stats = {s.name: ProviderStats() for s in self.sources}
        per_source = [[(s, q, k) for k in self._kinds_for(beat) if k in s.kinds
                       for q in queries_for(qs, s)] for s in self.sources]
        tasks = interleave(per_source)
        found: dict[str, SourceCandidate] = {}

        stop_at = time.monotonic() + self.search_deadline
        until = getattr(self.http, "deadline", None)

        def run(task):
            s, q, k = task
            try:
                with until(stop_at) if until else contextlib.nullcontext():
                    return s, s.search(self.http, q, k, self.per_query), None
            except Exception as e:  # noqa: BLE001 - one source failing never stops the others
                return s, [], f"{type(e).__name__}: {str(e)[:140]}"

        # One thread per task: the per-host slots in the HTTP layer set the real concurrency, so a host
        # that is slow or pacing us (one connection, seconds apart) can only hold its own queries, never
        # a shared worker another source needed. Interleaved, so every source's best query starts first.
        ex = ThreadPoolExecutor(max_workers=max(1, min(SEARCH_THREADS, len(tasks))))
        futs = {ex.submit(run, t): t for t in tasks}
        started, pending, done, keys = time.monotonic(), set(futs), [], set()
        while pending:  # a slow or rate-limited host never holds a beat hostage: use what arrived
            now, have = time.monotonic(), len(keys)
            hard_left, soft_left = stop_at - now, started + self.enough_after_s - now
            if hard_left <= 0 or (have >= self.enough_candidates and soft_left <= 0):
                break
            wait_s = hard_left if have < self.enough_candidates else min(hard_left, soft_left)
            got, pending = futures_wait(pending, timeout=wait_s, return_when=FIRST_COMPLETED)
            for f in got:
                done.append(f)
                keys.update(c.key for c in f.result()[1])  # distinct pictures, not repeat hits
        have = len(keys)
        if pending:
            enough = have >= self.enough_candidates and time.monotonic() < stop_at
            msg = (f"not waited for after {self.enough_after_s:.0f}s ({have} candidates already)" if enough
                   else f"timed out after {self.search_deadline:.0f}s (search deadline)")
            for f in pending:
                s = futs[f][0]
                if msg not in stats[s.name].errors:
                    stats[s.name].errors.append(msg)
        ex.shutdown(wait=False, cancel_futures=True)  # stragglers finish in the background (and fill the cache)
        done_set = set(done)
        for s, cands, err in (f.result() for f in futs if f in done_set):  # task order: deterministic ranking
            st = stats[s.name]
            st.queries += 1
            if err:
                if err not in st.errors:
                    st.errors.append(err)
                continue
            st.results += len(cands)
            for c in cands:
                found.setdefault(c.key, c)
        out.candidates_seen = len(found)
        rej: dict[str, int] = {}
        waits: list[float | None] = []  # cooldowns hosts asked for while we tried candidates

        def reject(c, why):
            rej[why] = rej.get(why, 0) + 1

        # 3. licence + platform filter (before any preview is fetched)
        keep = []
        for c in found.values():
            if c.license_status == LicenseStatus.unconfirmed or c.license_type is None:
                stats[c.provider].license_rejected += 1
                reject(c, "licence not confirmed")
                continue
            try:
                check_host(c.page_url)
                if c.download_url:
                    check_host(c.download_url)
            except BlockedHost:
                reject(c, "platform forbids downloads")
                continue
            keep.append(c)
        # cheap pre-order by text match so the preview budget goes to likely winners
        keep.sort(key=lambda c: -_text_match(c, qs))
        # previews go to hosts that will answer now; a host in a long penalty only gets leftover slots
        gone = getattr(self.http, "unavailable_for", lambda u: 0.0)
        ready = [c for c in keep if not (c.preview_url and gone(c.preview_url) > 0)]
        later = [c for c in keep if c not in ready]
        keep = _round_robin(ready, self.max_previews)
        keep += _round_robin(later, self.max_previews - len(keep))

        # 4. previews in parallel, then technical filter
        def fetch(c):
            try:
                return c, self._preview(c), None
            except Exception as e:  # noqa: BLE001
                return c, None, f"preview failed: {str(e)[:80]}"

        rows: list[Ranked] = []
        with ThreadPoolExecutor(max_workers=max(1, min(SEARCH_THREADS, len(keep)))) as ex:
            for c, path, err in ex.map(fetch, keep):
                st = stats[c.provider]
                if err:
                    reject(c, "preview failed")
                    waits.append(_asked_wait(err))
                    st.errors.append(err) if err not in st.errors and len(st.errors) < 5 else None
                    continue
                st.previews += 1
                tech, why = technical(c, path, self.used_hashes)
                r = Ranked(c, path, tech=tech, rejected=why)
                if why:
                    st.tech_rejected += 1
                    reject(c, why)
                rows.append(r)
        out.candidates_reviewed = len(rows)

        # 5. rank
        ordered, method = rank(rows, beat=beat, qs=qs, bible=self.bible, used_titles=self.used_titles, llm=self.llm,
                               video_id=self.video_id)
        out.method = method
        for r in ordered:
            if r.rejected is None:
                stats[r.candidate.provider].ranked += 1
            elif r.rejected and not r.rejected.startswith(tuple(TECH_REASONS)):
                reject(r.candidate, r.rejected.split(" (")[0])
        out.top = [{"key": r.candidate.key, "title": r.candidate.title[:80], "total": r.total, "rejected": r.rejected,
                    "kind": r.candidate.kind.value, "score": r.score.model_dump() if r.score else None}
                   for r in ordered[:6]]

        # 6. best acceptable candidate: confirm licence, download, cache
        for r in ordered:
            if r.rejected is not None:
                continue
            if r.total < mix.min_sourcing_score:
                break
            c = r.candidate
            src = self.by_name.get(c.provider)
            try:
                c = self._patient(lambda: src.confirm_license(self.http, c)) if src else c
            except Exception as e:  # noqa: BLE001
                reject(c, "licence check failed")
                stats[c.provider].errors.append(f"confirm_license: {str(e)[:80]}")
                waits.append(_asked_wait(e))
                continue
            if c.license_status == LicenseStatus.unconfirmed or c.license_type is None:
                reject(c, "licence not confirmed on second check")
                stats[c.provider].license_rejected += 1
                continue
            try:
                path = self._patient(lambda: self._download(src, c, beat))
            except Exception as e:  # noqa: BLE001
                reject(c, "download failed")
                stats[c.provider].errors.append(f"download: {str(e)[:120]}")
                waits.append(_asked_wait(e))
                continue
            if c.kind == MediaKind.video:
                bad = self._unusable_footage(path, beat, c, r, qs, mix.min_sourcing_score)
                if bad:
                    reject(c, bad.split(":")[0])
                    stats[c.provider].errors.append(f"footage: {bad[:120]}")
                    continue
            item = self.library.add(c, path, queries=qs.queries)
            self._accept(beat, item, c, title=c.title)
            stats[c.provider].won += 1
            out.status, out.path = "sourced", str(self.library.path(item))
            out.candidate, out.score = c.model_dump(mode="json"), r.total
            out.reason = f"best of {out.candidates_reviewed} reviewed ({method})"
            out.depicts = _depicts(c)
            out.why = _why(qs, c, r.total, method)
            break
        else:
            pass
        if out.status == "failed":
            best = next((r for r in ordered if r.rejected is None), None)
            if not found:
                out.reason = "no results from any source" + _errs(stats)
            elif best is None:
                out.reason = f"all {len(found)} candidates rejected ({_top_reasons(rej)})"
                top = next((r for r in ordered if r.score is not None), None)
                if top and rej.get("off-topic"):
                    out.reason += f"; best match scored intent {top.score.intent:.2f} ({top.candidate.title[:50]!r})"
            elif best.total < mix.min_sourcing_score:
                out.reason = f"best match scored {best.total:.2f} < {mix.min_sourcing_score:.2f} ({best.candidate.title[:50]!r})"
            else:
                out.reason = f"no candidate could be confirmed and downloaded ({_top_reasons(rej)})"
        out.rejections = rej
        out.stats = {k: asdict(v) for k, v in stats.items()}
        asked = [w for w in waits if w]
        if out.status == "failed" and asked:  # a cooldown, not a verdict: the pictures may be fine later
            out.retry_after = max(asked)
        return out

    # ---------------- helpers ----------------
    PATIENCE_S = 90.0  # how long a chosen picture is worth waiting for, per step

    def _patient(self, fn):
        """Run fn; if a rate limit stops it, wait out the host's cooldown once and try again.

        A real run lost its best picture (the right airport, the right year) to a rate-limited licence check:
        the winner is the one candidate worth waiting for. Outages and refusals are not retried."""
        from .http import HostDown, HttpError
        try:
            return fn()
        except HttpError as e:
            msg = str(e)
            if isinstance(e, HostDown) or not ("429" in msg or "wait" in msg):
                raise
            m = re.search(r"wait (\d+)s", msg)
            pause = float(m.group(1)) + 1 if m else 15.0
            if pause > self.PATIENCE_S:  # waiting less than the host asked for would only fail again
                raise
            time.sleep(pause)
            return fn()

    def _unusable_footage(self, path: Path, beat: Beat, c: SourceCandidate, row, qs: QuerySet,
                          min_score: float) -> str | None:
        """The poster frame was judged; the footage was not. Archive films open on black leader and title
        cards, and a poster can be the one good frame. Look at the window we would actually use: reject it
        if no window is real footage, and (with a vision model) if its middle frame misses the beat."""
        from ..editorial.clips import best_window
        w = best_window(path, beat.duration)
        if "slate" in w.why or "dark" in w.why:
            return f"no usable footage: {w.why}"
        if self.llm is None:
            return None
        frame = self.workdir / "sourcing" / "previews" / f"{_safe(c.key)}_frame.jpg"
        t = w.start + beat.duration / 2
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(path), "-frames:v", "1",
                        "-vf", "scale=768:-2", str(frame)], capture_output=True, check=False)  # checked below
        if not frame.exists():
            return None  # can't look: keep the poster's verdict
        check = Ranked(candidate=c, preview=frame, tech=dict(row.tech))
        try:
            ordered, method = rank([check], beat=beat, qs=qs, bible=self.bible, used_titles=self.used_titles,
                                   llm=self.llm, video_id=self.video_id, max_vision=1)
        except Exception:  # noqa: BLE001 - a judge failure keeps the poster's verdict
            return None
        if not method.startswith("vision"):  # the judge didn't look: keep the poster's verdict
            return None
        v = ordered[0]
        if v.rejected and not v.rejected.startswith(tuple(TECH_REASONS)):
            return f"footage misses the beat: {v.rejected} (frame at {t:.1f}s)"
        if v.total < min_score:
            return f"footage misses the beat: scored {v.total:.2f} on a frame at {t:.1f}s (poster scored {row.total:.2f})"
        return None

    def _kinds_for(self, beat: Beat) -> list[MediaKind]:
        # real motion first (B-roll); a held reveal can be a still with a slow push
        order = [MediaKind.photo, MediaKind.video] if beat.energy == Energy.hold else [MediaKind.video, MediaKind.photo]
        return [k for k in order if k in self.kinds]

    def _accept(self, beat: Beat, item: dict, c: SourceCandidate, title: str | None = None) -> None:
        if item.get("dhash"):
            self.used_hashes.append(item["dhash"])
        self.used_titles.append((title or c.title)[:60])
        self.library.mark_used(item, video_id=self.video_id, channel=self.bible.id, beat_id=beat.id)

    def _preview(self, c: SourceCandidate) -> Path:
        if not c.preview_url:
            raise ValueError("no preview url")
        src = self.by_name.get(c.provider)
        try:
            data = self.http.get_bytes(c.preview_url, headers=src.headers() if src else None, max_bytes=8_000_000)
        except Exception:
            # a thumbnail service can fail while the photo itself is fine (Openverse answers 424 when its
            # upstream thumbnailer is down): look at the photo instead, if it is small enough to preview
            if c.kind != MediaKind.photo or not c.download_url or c.download_url == c.preview_url:
                raise
            check_host(c.download_url)
            data = self.http.get_bytes(c.download_url, headers=src.headers() if src else None, max_bytes=8_000_000)
        p = self.workdir / "sourcing" / "previews" / f"{_safe(c.key)}.jpg"
        p.parent.mkdir(parents=True, exist_ok=True)
        im = Image.open(io.BytesIO(data)).convert("RGB")
        if im.width > 768:
            im = im.resize((768, int(im.height * 768 / im.width)))
        im.save(p, quality=88)
        return p

    def _download(self, src, c: SourceCandidate, beat: Beat) -> Path:
        url = src.resolve_download(self.http, c) if src else c.download_url
        check_host(url)
        data = self.http.get_bytes(url, headers=src.headers() if src else None,
                                   max_bytes=250_000_000 if c.kind == MediaKind.video else 60_000_000)
        ext = Path(url.split("?")[0]).suffix.lower() or (".mp4" if c.kind == MediaKind.video else ".jpg")
        if ext not in (".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".mp4", ".mov", ".webm", ".ogv", ".mkv"):
            ext = ".mp4" if c.kind == MediaKind.video else ".jpg"
        p = self.workdir / "sourcing" / "files" / f"{_safe(c.key)}{ext}"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        if c.kind == MediaKind.photo:
            # Decode the whole file: a truncated download must fail here (and the next candidate be
            # tried), not in the renderer. Re-save as a clean baseline JPEG either way.
            try:
                with Image.open(p) as im:
                    im.load()
                    rgb = im.convert("RGB")
            except Exception as e:  # noqa: BLE001
                p.unlink(missing_ok=True)
                raise ValueError(f"downloaded image is corrupt or truncated: {e}") from e
            p2 = p.with_suffix(".jpg")
            rgb.save(p2, quality=93)
            if p2 != p:
                p.unlink(missing_ok=True)
            p = p2
        else:
            probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                    "stream=width,height", "-of", "csv=p=0", str(p)], capture_output=True, text=True,
                                   check=False)
            if probe.returncode != 0 or not probe.stdout.strip():
                p.unlink(missing_ok=True)
                raise ValueError(f"downloaded video has no readable video stream: {probe.stderr.strip()[:120]}")
        return p


def _depicts(c: SourceCandidate) -> str:
    bits = [c.title.strip()]
    if c.description and c.description.strip().lower() not in c.title.lower():
        bits.append(re.sub(r"\s+", " ", c.description.strip())[:140])
    if c.date:
        bits.append(str(c.date)[:10])
    return " | ".join(b for b in bits if b)


def _why(qs: QuerySet, c: SourceCandidate, score: float, method: str) -> str:
    role = (qs.role or "contextual").replace("_", " ")
    subject = ", ".join(qs.must_show[:1] + qs.subject_terms[:3]) or "the beat's intent"
    return f"{role} shot of {subject}; matched '{c.query}' via {c.provider}; score {score:.2f} ({method})"


def _close(a: str, b: str) -> bool:
    from .library import hamming_hex
    return hamming_hex(a, b) <= 6


def _safe(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", s)[:120]


def _text_match(c: SourceCandidate, qs: QuerySet) -> float:
    from .queries import content_words
    ct = set(content_words(c.text()))
    return max((len(ct & set(content_words(q))) / max(1, len(content_words(q))) for q in qs.queries + qs.stock_queries), default=0.0)


def _round_robin(cands: list[SourceCandidate], n: int) -> list[SourceCandidate]:
    """Take the best few from each provider in turn, so one source can't use the whole preview budget."""
    by: dict[str, list[SourceCandidate]] = {}
    for c in cands:
        by.setdefault(c.provider, []).append(c)
    out = []
    while len(out) < n and any(by.values()):
        for k in list(by):
            if by[k] and len(out) < n:
                out.append(by[k].pop(0))
    return out


def _top_reasons(rej: dict[str, int]) -> str:
    return ", ".join(f"{k} x{v}" for k, v in sorted(rej.items(), key=lambda kv: -kv[1])[:3]) or "none"


def _asked_wait(e) -> float | None:
    """Seconds a host asked us to wait, from a rate-limit error's text ('... wait 601s ...')."""
    m = re.search(r"wait (\d+)s", str(e))
    return float(m.group(1)) if m else None


def _errs(stats: dict[str, ProviderStats]) -> str:
    e = [f"{k}: {v.errors[0]}" for k, v in stats.items() if v.errors]
    return f" (errors: {'; '.join(e[:3])})" if e else ""


def _progress(beat: Beat, out: SourcingOutcome) -> None:
    """One line per beat, so whoever runs the studio can see it working (and why a beat failed)."""
    if out.status in ("sourced", "library"):
        c = out.candidate or {}
        if "vision failed" in (out.method or ""):  # picked on tags alone: say so, loudly
            log.warning("sourcing %s: UNJUDGED pick from %s (%s) - %s", beat.id, c.get("provider", "?"),
                        out.method, (c.get("title") or "")[:70])
            return
        log.info("sourcing %s: %s from %s (score %s, %.0fs) - %s", beat.id, out.status, c.get("provider", "?"),
                 out.score, out.seconds or 0, (c.get("title") or "")[:70])
    else:
        log.warning("sourcing %s: %s after %.0fs - %s", beat.id, out.status, out.seconds or 0, (out.reason or "")[:160])
