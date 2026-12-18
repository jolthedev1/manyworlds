"""Sourcing suite: the real-image library stage (studio/sourcing/real_library.py) replayed on recorded archive answers,
scored against the hand-picked set.

`record()` runs the stage once with the archive adapters wrapped: every call it makes (category search, category
browse, subcategories, LoC search, licence confirmation) and its answer are written to
fixtures/evals/sourcing/ep02/recording.json.xz, candidates as metadata only (title, size, date, licence, creator,
page URL; no image bytes, emails scrubbed). It reads the local HTTP cache only (data/http_cache, no network).

`run()` replays the whole stage on that recording: planning, category ranking, rejection rules, scoring, the
per-need choice, licence gate. Previews are not recorded, so the near-duplicate check (dHash) is off in replay. A call
the recording does not have (the planner now asks for a category it did not ask for then) answers empty and is
counted in `unrecorded_calls`: when that number grows, re-record.

Case `ep02_acceptance`: the hand set is data/ep02_real/manifest.json (26 files over 15 needs; frozen to
reference.json). Metrics: files matched (the acceptance run matched 11 of 26, 42%), needs covered (13 of 15),
picks, gaps, rejections.
"""
from __future__ import annotations

import hashlib
import json
import lzma
from pathlib import Path

from .core import FIXTURES, ROOT, Case, Metric

DIR = FIXTURES / "sourcing" / "ep02"
METHODS = ("find_categories", "browse_category", "subcategories", "search", "item", "file_candidates",
           "confirm_many", "confirm_license")
DESC_CHARS = 400   # reject_reason reads description[:400]


def _ckey(method: str, args: tuple, kw: dict) -> str:
    def norm(x):
        if hasattr(x, "model_dump"):
            return x.key if hasattr(x, "key") else x.model_dump(mode="json")
        if isinstance(x, list):
            return [norm(y) for y in x]
        if hasattr(x, "value"):
            return x.value
        return x
    return json.dumps([method, [norm(a) for a in args], {k: norm(v) for k, v in sorted(kw.items())}], sort_keys=True)


def _slim(c) -> dict:
    from ..sourcing.http import scrub_emails
    d = c.model_dump(mode="json")
    d["description"] = (d.get("description") or "")[:DESC_CHARS]
    d["extra"] = {k: v for k, v in (d.get("extra") or {}).items() if k in ("mime", "license_code")}
    d.pop("attribution_text", None)
    return scrub_emails(d)


class Recorder:
    """Wraps a source adapter; records each call's answer."""

    def __init__(self, inner, calls: dict, cands: dict):
        self.inner, self.calls, self.cands = inner, calls, cands

    def __getattr__(self, name):
        attr = getattr(self.inner, name)
        if name not in METHODS:
            return attr

        def wrapped(http, *args, **kw):
            from ..sourcing.http import HttpError
            try:
                res = attr(http, *args, **kw)
            except HttpError as e:   # a failure is part of the run: replay fails the same call the same way
                self.calls[_ckey(name, args, kw)] = {"__err__": str(e)[:200]}
                raise
            self.calls[_ckey(name, args, kw)] = self._enc(res)
            return res
        return wrapped

    def _enc(self, res):
        if res is None:
            return None
        if isinstance(res, list):
            return [self._enc(x) for x in res]
        if isinstance(res, dict):
            return {"__dict__": {k: self._enc(v) for k, v in res.items()}}
        if hasattr(res, "model_dump"):
            d = _slim(res)
            h = json.dumps(d, sort_keys=True)
            ref = f"{res.key}#{hashlib.sha1(h.encode()).hexdigest()[:8]}"
            self.cands.setdefault(ref, d)
            return {"__c__": ref}
        return res


class Replayer:
    """Answers each adapter call from the recording; unrecorded calls answer empty and are counted."""

    def __init__(self, provider: str, rec: dict, misses: list):
        self.provider, self.calls, self.cands, self.misses = provider, rec["calls"], rec["cands"], misses
        self.methods = set(rec["methods"][provider])
        self._memo: dict = {}

    def _dec(self, v):
        from ..sourcing.models import SourceCandidate
        if v is None:
            return None
        if isinstance(v, list):
            return [self._dec(x) for x in v]
        if isinstance(v, dict) and "__c__" in v:
            ref = v["__c__"]
            if ref not in self._memo:
                self._memo[ref] = SourceCandidate.model_validate(self.cands[ref])
            return self._memo[ref]
        if isinstance(v, dict) and "__dict__" in v:
            return {k: self._dec(x) for k, x in v["__dict__"].items()}
        return v

    def __getattr__(self, name):
        if name not in METHODS or name not in self.methods:
            raise AttributeError(name)   # the real adapter has no such method (LoC has no confirm_many)

        def call(http, *args, **kw):
            from ..sourcing.http import HttpError
            k = _ckey(name, args, kw)
            if k in self.calls:
                v = self.calls[k]
                if isinstance(v, dict) and "__err__" in v:
                    raise HttpError(v["__err__"])
                return self._dec(v)
            self.misses.append(f"{self.provider}.{name}{list(args)[:2]}")
            if name == "confirm_many":
                return {}
            if name in ("confirm_license",):
                return args[0]
            if name == "item":
                return None
            return []
        return call


class _NoHttp:
    def get_json(self, *a, **k):
        from ..sourcing.http import HttpError
        raise HttpError("replay: no network")

    def get_bytes(self, *a, **k):
        from ..sourcing.http import HttpError
        raise HttpError("replay: no previews")


class _CacheOnlyHttp:
    """Recording: JSON answers from the local HTTP cache (any age), nothing from the network."""

    def __init__(self, root: Path):
        from ..cache import ContentCache
        self.store = ContentCache(root, kind="http-readonly", ttl_s=None)
        self.misses = 0

    def get_json(self, url, params=None, headers=None):
        import urllib.parse
        from ..sourcing.http import HttpError, request_key
        raw = self.store.get_bytes(f"{urllib.parse.urlparse(url).hostname}-{request_key(url, params)}", ".json")
        if raw is None:
            self.misses += 1
            raise HttpError(f"not in the local cache: {url.split('?')[0]}")
        return json.loads(raw)

    def get_bytes(self, *a, **k):
        from ..sourcing.http import HttpError
        raise HttpError("recording: previews are not fetched")


def load_needs(d: Path | None = None):
    from ..sourcing.real_library import Need
    d = d or DIR
    raw = json.loads((d / "needs.json").read_text())
    needs = []
    for n in raw["needs"]:
        n = dict(n)
        if n.get("era"):
            n["era"] = tuple(n["era"])
        needs.append(Need(**n))
    return needs, raw["other"]


def _stage(sources: dict, work: Path, http):
    from ..sourcing.real_library import RealLibraryStage
    return RealLibraryStage(http, sources, workdir=work, sleep=lambda *_: None, log=lambda *_: None,
                            need_seconds=1e9)   # no wall-clock budget: the replay must not depend on speed


def record(out: Path | None = None, http_cache: Path | None = None) -> dict:
    """Run the stage over the local HTTP cache and write the recording (see the module doc)."""
    import tempfile
    from ..sourcing.sources.loc import LibraryOfCongressSource
    from ..sourcing.sources.wikimedia import WikimediaSource
    needs, other = load_needs()
    calls: dict = {}
    cands: dict = {}
    http = _CacheOnlyHttp(http_cache or ROOT / "data" / "http_cache")
    src = {"wikimedia": Recorder(WikimediaSource(), calls, cands), "loc": Recorder(LibraryOfCongressSource(), calls, cands)}
    with tempfile.TemporaryDirectory() as td:
        rep = _stage(src, Path(td), http).run(needs, other, download=False, use_pins=False)
    doc = {"calls": calls, "cands": cands, "cache_misses": http.misses,
           "methods": {k: [m for m in METHODS if hasattr(v.inner, m)] for k, v in src.items()}}
    out = out or DIR / "recording.json.xz"
    out.write_bytes(lzma.compress(json.dumps(doc, sort_keys=True).encode(), preset=9))
    return {"calls": len(calls), "candidates": len(cands), "cache_misses": http.misses, "picks": len(rep.picks)}


def replay(recording: Path | None = None):
    import tempfile
    rec = json.loads(lzma.decompress(Path(recording or DIR / "recording.json.xz").read_bytes()))
    misses: list[str] = []
    src = {"wikimedia": Replayer("wikimedia", rec, misses), "loc": Replayer("loc", rec, misses)}
    needs, other = load_needs()
    with tempfile.TemporaryDirectory() as td:
        st = _stage(src, Path(td), _NoHttp())
        st._dhash = lambda c: None   # previews are not recorded
        rep = st.run(needs, other, download=False, use_pins=False)
    return rep, misses


def case_acceptance(recording: Path | None = None) -> Case:
    from ..sourcing.real_library import compare
    ref = json.loads((DIR / "reference.json").read_text())
    rep, misses = replay(recording)
    rows = [{"provider": p.candidate.provider, "provider_id": p.candidate.provider_id, "need": p.need} for p in rep.picks]
    cmp = compare(rows, ref["files"])
    ref_needs = set(ref["needs"])
    covered = ref_needs & {p.need for p in rep.picks}
    photo_gaps = [g for g in rep.gaps if g.get("kind") == "photo"]
    out = [Metric("files_matched", cmp["matched"], "higher", 0, f"of {cmp['reference']} hand-picked files"),
           Metric("files_recall", cmp["recall"], "higher", 0.0),
           Metric("needs_covered", len(covered), "higher", 0, f"of {len(ref_needs)} needs in the hand set; missing "
                  + ", ".join(sorted(ref_needs - covered))),
           Metric("picks", len(rep.picks), "equal", 3),
           Metric("photo_gaps", len(photo_gaps), "lower", 0),
           Metric("considered", rep.considered, "equal", max(20, rep.considered // 20)),
           Metric("unrecorded_calls", len(misses), "lower", 0, "; ".join(misses[:4]))]
    return Case("ep02_acceptance", out, {"missed": cmp["missed"][:20]})


def run(*, recording: Path | None = None, cases: set[str] | None = None) -> list[Case]:
    want = cases or {"ep02_acceptance"}
    return [case_acceptance(recording)] if "ep02_acceptance" in want else []
