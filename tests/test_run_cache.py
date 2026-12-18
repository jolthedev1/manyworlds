"""studio.cache: one content-addressed cache with atomic writes, TTL, single flight and LRU eviction."""

import os
import threading
import time

import numpy as np
import pytest

from studio import cache as C
from studio.parallax import estimate_depth as REAL_ESTIMATE_DEPTH  # bound before conftest's autouse stub


@pytest.fixture(autouse=True)
def _fresh_registry(monkeypatch, tmp_path):
    monkeypatch.setenv("STUDIO_CACHE_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("STUDIO_CACHE", raising=False)
    C.reset_registry()
    yield
    C.reset_registry()


def test_keys_cover_every_part_and_their_boundaries():
    k = C.content_key
    assert k("ab", "c") != k("a", "bc")
    assert k(b"x", 1) == k(b"x", 1) and k(b"x", 1) != k(b"x", 2)
    assert k({"a": 1, "b": 2}) == k({"b": 2, "a": 1})  # JSON parts are canonical


def test_hit_and_miss(tmp_path):
    c = C.ContentCache(tmp_path / "k", kind="k")
    made = []
    f = lambda: made.append(1) or b"answer"  # noqa: E731
    key = c.key("question")
    assert c.get_or_make_bytes(key, f) == b"answer"
    assert c.get_or_make_bytes(key, f) == b"answer"
    assert len(made) == 1 and c.hits == 1 and c.misses == 1
    assert c.get_or_make_bytes(c.key("another question"), f) == b"answer" and len(made) == 2


def test_writes_are_atomic_and_leave_no_temp_files(tmp_path):
    c = C.ContentCache(tmp_path / "k")
    c.put_bytes("abc", b"x" * 1000, ".bin")
    assert [p.name for p in (tmp_path / "k").iterdir()] == ["abc.bin"]

    def boom(tmp):
        tmp.write_bytes(b"half")
        raise RuntimeError("killed mid-render")
    with pytest.raises(RuntimeError):
        c.get_or_make_file("seg", ".mp4", boom)
    assert c.lookup("seg", ".mp4") is None
    assert [p.name for p in (tmp_path / "k").iterdir()] == ["abc.bin"]  # no half entry, no temp left


def test_file_entries_are_made_by_a_tool_and_adopted(tmp_path):
    c = C.ContentCache(tmp_path / "seg")
    p = c.get_or_make_file("k1", ".mp4", lambda tmp: tmp.write_bytes(b"video"))
    assert p.read_bytes() == b"video" and p.name == "k1.mp4"
    assert c.get_or_make_file("k1", ".mp4", lambda tmp: pytest.fail("a hit must not re-make")) == p


def test_lru_eviction_keeps_the_recently_used(tmp_path):
    c = C.ContentCache(tmp_path / "k", cap_bytes=3500)
    for i, name in enumerate(["a", "b", "c"]):
        c.put_bytes(name, b"x" * 1000)
        t = time.time() - 100 + i
        os.utime(c.path(name), (t, t))
    assert c.get_bytes("a") is not None  # a is now the most recently used
    c.put_bytes("d", b"x" * 1000)        # 4000 > 3500: evict down to 90% (3150) -> drop the oldest: b
    left = sorted(p.name for p in c.entries())
    assert left == ["a", "c", "d"] and c.evictions == 1 and c.size() == 3000


def test_eviction_never_removes_an_entry_being_made(tmp_path):
    c = C.ContentCache(tmp_path / "k", cap_bytes=10)
    c._inflight["busy"] = threading.Event()
    c.put_bytes("busy", b"x" * 100)
    assert c.lookup("busy") is not None


def test_ttl_counts_from_the_write_not_the_last_hit(tmp_path):
    c = C.ContentCache(tmp_path / "k", ttl_s=60)
    c.put_bytes("q", b"1")
    assert c.get_bytes("q") == b"1"
    old = time.time() - 120
    os.utime(c.path("q"), (time.time(), old))  # recently read, written two minutes ago
    assert c.get_bytes("q") is None


def test_the_same_key_asked_at_once_is_made_once(tmp_path):
    c = C.ContentCache(tmp_path / "k")
    made = []

    def slow():
        made.append(1)
        time.sleep(0.2)
        return b"v"
    out = []
    ts = [threading.Thread(target=lambda: out.append(c.get_or_make_bytes("same", slow))) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert out == [b"v"] * 4 and len(made) == 1


def test_disabled_cache_always_makes(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_CACHE", "0")
    C.reset_registry()
    c = C.cache("vision")
    made = []
    for _ in range(2):
        c.get_or_make_bytes("k", lambda: made.append(1) or b"x")
    assert len(made) == 2 and not (tmp_path / "data" / "cache" / "vision").exists()


def test_registry_kinds_have_their_own_dirs_caps_and_stats(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_CACHE_CAP_DEPTH_MB", "1")
    C.reset_registry()
    d = C.cache("depth")
    assert d.root == tmp_path / "data" / "cache" / "depth" and d.cap == 1024 * 1024
    assert C.cache("llm").root == tmp_path / "data" / "llm_cache"  # legacy location kept: no paid answer lost
    assert C.cache("depth") is d
    d.put_bytes("x", b"12")
    assert {s["kind"] for s in C.all_stats()} >= {"depth", "llm"}


def test_depth_maps_are_cached_by_pixels_and_model(tmp_path, monkeypatch):
    from studio import parallax
    model = tmp_path / "midas_small.onnx"
    model.write_bytes(b"model")
    calls = []

    def fake(img, m):
        calls.append(m)
        return np.full(img.shape[:2], 0.5, np.float32)
    monkeypatch.setattr(parallax, "estimate_depth", REAL_ESTIMATE_DEPTH)  # the real (cached) wrapper
    monkeypatch.setattr(parallax, "_estimate", fake)                       # the model call it wraps
    img = np.zeros((8, 8, 3), np.uint8)
    a = parallax.estimate_depth(img, model)
    b = parallax.estimate_depth(img, model)
    assert len(calls) == 1 and a.shape == (8, 8) and a.dtype == np.float32 and np.array_equal(a, b)
    img2 = img.copy()
    img2[0, 0] = 255  # one pixel changed: a different picture
    parallax.estimate_depth(img2, model)
    assert len(calls) == 2


def test_llm_answers_go_through_the_shared_cache(tmp_path, monkeypatch):
    import json

    from pydantic import BaseModel

    from studio import llm

    class Out(BaseModel):
        ok: bool

    monkeypatch.delenv("STUDIO_LLM_BUDGET_USD", raising=False)
    sent = []

    def transport(body):
        sent.append(body)
        return {"model": body["model"], "choices": [{"finish_reason": "stop",
                                                     "message": {"content": json.dumps({"ok": True})}}],
                "usage": {"cost": 0.001}}
    c = llm.CachedLLM(llm.OpenRouterLLM(transport=transport), tmp_path / "llm")
    for _ in range(3):
        assert c.structured(system="s", prompt="p", schema=Out, agent="sourcing.queries").ok
    assert len(sent) == 1 and c.hits == 2 and c.store.kind == "llm"
    assert all(p.suffix == ".json" for p in c.store.entries())


def test_http_cache_shares_the_store_and_its_ttl(tmp_path):
    from studio.sourcing.http import CachedHttp

    class Live:
        n = 0

        def get_json(self, url, params=None, headers=None):
            Live.n += 1
            return {"n": Live.n}
    h = CachedHttp(Live(), tmp_path / "http", ttl_days=1)
    assert h.get_json("https://x.org/s", {"q": 1}) == h.get_json("https://x.org/s", {"q": 1}) == {"n": 1}
    assert h.store.kind == "http" and h.store.ttl == 86400
