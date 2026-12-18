"""One content-addressed cache for everything the platform pays for or waits for.

    from studio.cache import cache
    c = cache("depth")                                  # a kind: its own directory and size cap
    key = c.key(image_bytes, "da3", 518)                 # sha256 of the parts (bytes, str, numbers, JSON-able)
    data = c.get_or_make_bytes(key, lambda: compute())   # hit: read; miss: make, write atomically, return
    path = c.get_or_make_file(key, ".mp4", lambda tmp: render_to(tmp))   # for big outputs made by tools

Kinds and where they live (STUDIO_CACHE_DIR moves the root, default data/; STUDIO_CACHE=0 turns every kind off):

    llm        data/llm_cache     deterministic model answers (llm.CachedLLM)
    http       data/http_cache    archive search responses, with a TTL (sourcing.http.CachedHttp)
    depth      data/cache/depth   depth maps (parallax.estimate_depth)
    segment    data/cache/segment rendered beat segments (run.segments)
    tts, vision, image, music, clip: ready for the modules that still keep their own cache (docs/RUN.md lists them)

Design:
- Keys are sha256 over the parts that decide the answer, so a changed input is a miss, never a stale hit.
- Writes are atomic (tmp file in the same directory, then rename): a killed process never leaves half an entry,
  and a reader in another process never sees one. A failed write (a full disk) removes its temp file.
- Hits can be checked (`valid=`: a JSON parse, a schema, a frame count). An entry that fails is discarded and
  remade, so bit rot or a hand edit costs a recompute, never a crash or a wrong answer.
- Eviction is LRU by size: every kind has a byte cap (STUDIO_CACHE_CAP_<KIND>_MB overrides the default). A hit
  stamps the file's access time explicitly (os.utime), so the order is right on noatime mounts too. When a write
  takes a kind over its cap, the least recently used entries go until it is under 90% of the cap.
- TTL (optional, per kind) is measured from the write (mtime), so hits do not keep stale search answers alive.
- The same key asked twice at once in one process is made once (the second caller waits for the first).
- Stats (hits, misses, bytes written, evictions, corrupt entries) per kind, for the run report.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import threading
import time
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
log = logging.getLogger("studio.cache")


def _parses_as_json(data: bytes) -> bool:
    json.loads(data)
    return True

MB = 1024 * 1024
# Default caps. Segments and depth maps are large and cheap to remake relative to their size; model answers
# and TTS are small and expensive, so they keep a long tail.
DEFAULT_CAPS_MB = {"llm": 2048, "http": 1024, "depth": 4096, "segment": 20480, "tts": 4096, "vision": 512,
                   "image": 8192, "music": 8192, "clip": 8192}
LEGACY_DIRS = {"llm": "llm_cache", "http": "http_cache"}  # kept where they were, so no paid entry is lost


def _part_bytes(p: Any) -> bytes:
    if isinstance(p, (bytes, bytearray, memoryview)):
        return bytes(p)
    if isinstance(p, Path):
        return p.read_bytes()
    if isinstance(p, str):
        return p.encode()
    if isinstance(p, (int, float, bool)) or p is None:
        return repr(p).encode()
    if hasattr(p, "model_dump_json"):  # pydantic
        return p.model_dump_json().encode()
    return json.dumps(p, sort_keys=True, default=str).encode()


def content_key(*parts: Any) -> str:
    """sha256 over the parts, each length-prefixed (so ("ab", "c") and ("a", "bc") differ)."""
    h = hashlib.sha256()
    for p in parts:
        b = _part_bytes(p)
        h.update(len(b).to_bytes(8, "little"))
        h.update(b)
    return h.hexdigest()


_FILE_SHA: dict[tuple[str, int, int], str] = {}
_FILE_SHA_LOCK = threading.Lock()


def file_sha(path: Path | str) -> str:
    """sha256 of a file's bytes, memoised by (path, size, mtime_ns) so a 200 MB clip is hashed once per process."""
    p = Path(path)
    st = p.stat()
    k = (str(p.resolve()), st.st_size, st.st_mtime_ns)
    with _FILE_SHA_LOCK:
        hit = _FILE_SHA.get(k)
    if hit:
        return hit
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    d = h.hexdigest()
    with _FILE_SHA_LOCK:
        _FILE_SHA[k] = d
    return d


def atomic_write_bytes(path: Path, data: bytes) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        with tmp.open("wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        tmp.replace(path)
    except BaseException:  # a full disk, a signal: the old file stays as it was and no half temp file is left
        tmp.unlink(missing_ok=True)
        raise
    return path


def atomic_write_text(path: Path, text: str) -> Path:
    return atomic_write_bytes(path, text.encode())


class ContentCache:
    """One kind of cached thing in one directory. Entry files are `<key><suffix>`; nothing else lives there
    except in-flight `.tmp` files."""

    def __init__(self, root: Path | str, *, kind: str = "", cap_bytes: int | None = None, ttl_s: float | None = None,
                 enabled: bool = True):
        self.root = Path(root)
        self.kind = kind or self.root.name
        self.cap = cap_bytes
        self.ttl = ttl_s
        self.enabled = enabled
        self.hits = self.misses = self.evictions = self.bytes_written = self.corrupt = 0
        self._lock = threading.Lock()
        self._inflight: dict[str, threading.Event] = {}
        self._size: int | None = None  # running total, computed on first need
        if enabled:
            self.root.mkdir(parents=True, exist_ok=True)

    # ---- keys and paths
    @staticmethod
    def key(*parts: Any) -> str:
        return content_key(*parts)

    def path(self, key: str, suffix: str = "") -> Path:
        if "/" in key or key.startswith("."):
            raise ValueError(f"bad cache key {key!r}")
        return self.root / f"{key}{suffix}"

    # ---- read
    def _fresh(self, p: Path) -> bool:
        try:
            st = p.stat()
        except FileNotFoundError:
            return False
        return self.ttl is None or time.time() - st.st_mtime < self.ttl

    def _touch(self, p: Path) -> None:
        try:
            st = p.stat()
            os.utime(p, (time.time(), st.st_mtime))  # access time = recency; mtime stays the write time (TTL)
        except OSError:
            pass

    def discard(self, key: str, suffix: str = "", why: str = "corrupt") -> None:
        """Drop an entry that failed its check (it is remade on the next miss)."""
        p = self.path(key, suffix)
        try:
            size = p.stat().st_size
            p.unlink()
        except FileNotFoundError:
            return
        log.warning("cache %s: discarded %s entry %s", self.kind, why, p.name)
        with self._lock:
            self.corrupt += 1
            if self._size is not None:
                self._size -= size

    def lookup(self, key: str, suffix: str = "", *, valid: Callable[[Path], bool] | None = None) -> Path | None:
        """The entry's path on a hit (and it counts as a use), else None. `valid(path)` checks the entry (a frame
        count, a parse): one that fails is discarded and reads as a miss, so corruption costs a remake, not a crash."""
        if not self.enabled:
            return None
        p = self.path(key, suffix)
        if self._fresh(p):
            if valid is not None:
                try:
                    ok = bool(valid(p))
                except Exception:  # noqa: BLE001 - a checker that cannot read the entry: the entry is bad
                    ok = False
                if not ok:
                    self.discard(key, suffix)
                    return None
            self._touch(p)
            with self._lock:
                self.hits += 1
            return p
        return None

    def get_bytes(self, key: str, suffix: str = "", *, valid: Callable[[bytes], bool] | None = None) -> bytes | None:
        p = self.lookup(key, suffix)
        if p is None:
            return None
        try:
            data = p.read_bytes()
        except OSError:
            return None
        if valid is not None:
            try:
                ok = bool(valid(data))
            except Exception:  # noqa: BLE001
                ok = False
            if not ok:
                with self._lock:
                    self.hits -= 1  # it was not a hit after all
                self.discard(key, suffix)
                return None
        return data

    # ---- write
    def put_bytes(self, key: str, data: bytes, suffix: str = "") -> Path:
        p = self.path(key, suffix)
        if not self.enabled:
            return p
        old = p.stat().st_size if p.exists() else 0
        atomic_write_bytes(p, data)
        self._added(len(data) - old)
        return p

    def put_file(self, key: str, src: Path, suffix: str = "", *, move: bool = False) -> Path:
        """Adopt a finished file (renamed in when on the same filesystem, else copied atomically)."""
        p = self.path(key, suffix)
        if not self.enabled:
            return Path(src)
        src = Path(src)
        size = src.stat().st_size
        old = p.stat().st_size if p.exists() else 0
        if move:
            try:
                src.replace(p)
            except OSError:
                atomic_write_bytes(p, src.read_bytes())
                src.unlink(missing_ok=True)
        else:
            atomic_write_bytes(p, src.read_bytes())
        self._added(size - old)
        return p

    def _added(self, n: int) -> None:
        with self._lock:
            self.bytes_written += max(0, n)
            if self._size is not None:
                self._size += n
        if self.cap is not None and self.size() > self.cap:
            self.evict()

    # ---- get or make (single-flight within a process)
    def _single_flight(self, key: str, read: Callable[[], Any], make: Callable[[], Any]) -> Any:
        while True:
            hit = read()
            if hit is not None:
                return hit
            with self._lock:
                ev = self._inflight.get(key)
                mine = ev is None
                if mine:
                    ev = self._inflight[key] = threading.Event()
            if not mine:
                ev.wait(900)
                continue
            try:
                with self._lock:
                    self.misses += 1
                return make()
            finally:
                with self._lock:
                    self._inflight.pop(key, None)
                ev.set()

    def get_or_make_bytes(self, key: str, fn: Callable[[], bytes], suffix: str = "", *,
                          valid: Callable[[bytes], bool] | None = None) -> bytes:
        """`valid(data)` checks a hit; a failing entry is discarded and remade."""
        if not self.enabled:
            with self._lock:
                self.misses += 1
            return fn()

        def make():
            data = fn()
            self.put_bytes(key, data, suffix)
            return data
        return self._single_flight(key, lambda: self.get_bytes(key, suffix, valid=valid), make)

    def get_or_make_json(self, key: str, fn: Callable[[], Any]) -> Any:
        raw = self.get_or_make_bytes(key, lambda: json.dumps(fn(), sort_keys=True).encode(), ".json",
                                     valid=_parses_as_json)
        return json.loads(raw)

    def get_or_make_file(self, key: str, suffix: str, fn: Callable[[Path], None], *,
                         valid: Callable[[Path], bool] | None = None) -> Path:
        """fn(tmp_path) writes the entry (e.g. a renderer writing an MP4); the finished file is renamed in."""
        def make():
            tmp = self.root / f".{key}.{os.getpid()}.{threading.get_ident()}.tmp{suffix}"
            self.root.mkdir(parents=True, exist_ok=True)
            try:
                fn(tmp)
                if not tmp.exists():
                    raise RuntimeError(f"cache {self.kind}: maker wrote nothing for {key[:12]}")
                return self.put_file(key, tmp, suffix, move=True)
            finally:
                tmp.unlink(missing_ok=True)
        if not self.enabled:
            raise RuntimeError("get_or_make_file needs an enabled cache")
        return self._single_flight(key, lambda: self.lookup(key, suffix, valid=valid), make)

    # ---- size and eviction
    def entries(self) -> list[Path]:
        if not self.root.exists():
            return []
        return [p for p in self.root.iterdir() if p.is_file() and not p.name.startswith(".")]

    def size(self) -> int:
        with self._lock:
            if self._size is None:
                self._size = sum(p.stat().st_size for p in self.entries())
            return self._size

    def evict(self, target: int | None = None) -> int:
        """Drop least-recently-used entries until the kind is under `target` bytes (default 90% of the cap).
        Returns the number of entries removed."""
        if self.cap is None and target is None:
            return 0
        target = int(self.cap * 0.9) if target is None else target
        rows = []
        for p in self.entries():
            try:
                st = p.stat()
            except FileNotFoundError:
                continue
            rows.append((max(st.st_atime, st.st_mtime), st.st_size, p))
        total = sum(r[1] for r in rows)
        n = 0
        with self._lock:
            busy = set(self._inflight)
        for _, size, p in sorted(rows, key=lambda r: r[0]):
            if total <= target:
                break
            if p.stem in busy:
                continue
            try:
                p.unlink()
            except FileNotFoundError:
                continue
            total -= size
            n += 1
        with self._lock:
            self._size = total
            self.evictions += n
        return n

    def stats(self) -> dict:
        return {"kind": self.kind, "hits": self.hits, "misses": self.misses, "evictions": self.evictions,
                "corrupt": self.corrupt,
                "bytes_written": self.bytes_written, "size": self.size() if self.enabled else 0, "cap": self.cap}


# ---------------------------------------------------------------- the process-wide registry

_REGISTRY: dict[tuple[str, str], ContentCache] = {}
_REG_LOCK = threading.Lock()


def cache_root() -> Path:
    return Path(os.environ.get("STUDIO_CACHE_DIR") or ROOT / "data")


def cache(kind: str, *, ttl_s: float | None = None, root: Path | str | None = None) -> ContentCache:
    """The shared cache for `kind` (one instance per kind and directory in a process)."""
    if root is None:
        root = cache_root() / LEGACY_DIRS.get(kind, f"cache/{kind}")
    root = Path(root)
    with _REG_LOCK:
        c = _REGISTRY.get((kind, str(root)))
        if c is None:
            mb = os.environ.get(f"STUDIO_CACHE_CAP_{kind.upper()}_MB")
            cap = int(float(mb) * MB) if mb else DEFAULT_CAPS_MB.get(kind, 1024) * MB
            c = ContentCache(root, kind=kind, cap_bytes=cap, ttl_s=ttl_s,
                             enabled=os.environ.get("STUDIO_CACHE", "1") != "0")
            _REGISTRY[(kind, str(root))] = c
        return c


def all_stats() -> list[dict]:
    with _REG_LOCK:
        cs = list(_REGISTRY.values())
    return [c.stats() for c in cs]


def reset_registry() -> None:
    """Tests: forget the instances (env changes take effect on the next cache() call)."""
    with _REG_LOCK:
        _REGISTRY.clear()
