import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from studio.agents.router import route
from studio.jobqueue import JobQueue
from studio.ledger import RenderBlocked, RightsLedger, new_id
from studio.pipeline import TooManySendBacks, VideoStateMachine
from studio.schemas.ledger import LedgerEntry
from studio.schemas.qc import Stage
from studio.schemas.shotlist import Shot, ShotList
from studio.text import SpanCursor, tokens

from .conftest import make_alignment, make_shotlist

ROOT = Path(__file__).resolve().parent.parent


def test_shotlist_must_be_contiguous():
    with pytest.raises(ValidationError):
        make_shotlist(spans=((0, 3), (5, 7), (8, 11)))
    with pytest.raises(ValidationError):
        make_shotlist(spans=((1, 3), (4, 7), (8, 11)))


def test_real_entities_cannot_be_generated():
    with pytest.raises(ValidationError):
        Shot(type="ai_still", real_entity=True)
    with pytest.raises(ValidationError):
        Shot(type="motion_graphic")


def test_resolve_timing_cuts_between_words():
    al = make_alignment()
    sl = make_shotlist().resolve_timing(al)
    w = al.words
    for prev, nxt in zip(sl.beats, sl.beats[1:], strict=False):
        assert prev.end == nxt.start
        assert w[prev.words.end].end < prev.end < w[nxt.words.start].start
    assert sl.beats[0].start == 0 and sl.duration >= al.duration
    assert sl.beats[1].text == "w4 w5 w6 w7"


def test_resolve_timing_needs_full_coverage():
    with pytest.raises(ValueError):
        make_shotlist().resolve_timing(make_alignment(n=14))


def test_span_cursor():
    cur = SpanCursor(tokens("Your airline is a bank, with wings."))
    assert cur.take("your airline") == (0, 1)
    assert cur.take("is a bank with wings") == (2, 6)
    assert cur.done()
    with pytest.raises(ValueError):
        SpanCursor(tokens("a b c")).take("a c")


def test_store_versions_and_supersede(store):
    sl = make_shotlist()
    assert store.put("v1", "shot_list", sl, created_by="t") == 1
    assert store.put("v1", "shot_list", sl, created_by="t") == 2
    assert store.latest_version("v1", "shot_list") == 2
    assert isinstance(store.get("v1", "shot_list"), ShotList)
    store.supersede("v1", ["shot_list"])
    assert store.latest_version("v1", "shot_list") is None


def _own(ledger, sl, beat, uri):
    e = ledger.add(LedgerEntry(id=new_id(), video_id=sl.video_id, beat_id=beat.id, asset_uri=uri,
                               source_name="ours", license_type="owned"))
    beat.asset.uri, beat.asset.ledger_id = uri, e.id


def test_ledger_gate_blocks_missing_and_mismatched(conn):
    ledger = RightsLedger(conn)
    sl = make_shotlist(types=("motion_graphic",) * 3)
    with pytest.raises(RenderBlocked):
        ledger.gate(sl)
    for b in sl.beats:
        _own(ledger, sl, b, f"graphic://{b.id}")
    ledger.gate(sl)
    sl.beats[0].asset.uri = "file://other.png"
    assert any("different file" in p for p in ledger.check(sl))


def test_ledger_rules():
    with pytest.raises(ValidationError):
        LedgerEntry(id="x", video_id="v", asset_uri="u", source_name="s", license_type="cc_by",
                    source_url="https://x")  # attribution missing
    with pytest.raises(ValidationError):
        LedgerEntry(id="x", video_id="v", asset_uri="u", source_name="s", license_type="stock_per_item")


def test_generated_asset_needs_generation_record(conn):
    ledger = RightsLedger(conn)
    sl = make_shotlist(types=("ai_still", "motion_graphic", "motion_graphic"))
    for b in sl.beats:
        e = ledger.add(LedgerEntry(id=new_id(), video_id="v1", asset_uri=f"x/{b.id}.png", source_name="gen",
                                   license_type="generated" if b.id == "b0" else "owned"))
        b.asset.uri, b.asset.ledger_id = f"x/{b.id}.png", e.id
    assert any("generation record" in p for p in ledger.check(sl))


def test_queue_retries_then_dead_letters(conn):
    q = JobQueue(conn)
    q.enqueue("ok", {"n": 1})
    q.enqueue("bad", {}, max_attempts=2)
    calls = {"bad": 0}

    def bad(job):
        calls["bad"] += 1
        raise RuntimeError("boom")

    q.run({"ok": lambda j: {"got": j.payload["n"]}, "bad": bad})
    assert calls["bad"] == 2
    assert q.counts() == {"done": 1, "dead": 1}
    assert "boom" in q.dead()[0]["error"]


def test_state_machine_send_back_caps(conn, store):
    sm = VideoStateMachine(conn, store)
    sm.create("v1", "c", start=Stage.voice)
    sm.advance("v1", Stage.voice)
    with pytest.raises(ValueError):
        sm.advance("v1", Stage.voice)
    store.put("v1", "shot_list", make_shotlist(), created_by="t")
    sm.send_back("v1", Stage.voice, "mispronounced", by="qc")
    assert store.latest_version("v1", "shot_list") is None
    for _ in range(2):
        sm.send_back("v1", Stage.voice, "again", by="qc")
    with pytest.raises(TooManySendBacks):
        sm.send_back("v1", Stage.voice, "fourth", by="qc")
    assert sm.state("v1")["status"] == "escalated"


def test_state_machine_start_is_idempotent_and_never_escalates(conn, store):
    sm = VideoStateMachine(conn, store)
    assert sm.start("v1", "c", Stage.voice) is False
    sm.advance("v1", Stage.voice)
    store.put("v1", "shot_list", make_shotlist(), created_by="t")
    for _ in range(5):  # reruns are not QC send-backs: no cap, no escalation
        assert sm.start("v1", "c", Stage.voice) is True
    st = sm.state("v1")
    assert st["stage"] == Stage.voice and st["status"] == "ready"
    assert store.latest_version("v1", "shot_list") is None
    assert [e["event"] for e in st["history"]].count("restarted") == 5


def test_router_downgrades_i2v_and_keeps_real_entities_licensed():
    sl = ShotList.model_validate({
        "video_id": "v1", "channel": "c", "vo": {"file": "a", "alignment": "b"},
        "beats": [
            {"id": "b0", "words": {"from": 0, "to": 5}, "intent": "hero motion", "shot": {"type": "ai_i2v"}},
            {"id": "b1", "words": {"from": 6, "to": 11}, "intent": "the real logo",
             "shot": {"type": "editorial", "real_entity": True, "fallback": ["ai_still", "motion_graphic"]}},
        ]}).resolve_timing(make_alignment())
    plan = route(sl, budget_usd=10, still_usd=0.03, i2v_usd_per_s=0.1, i2v_available=False)
    jobs = {j.beat_id: j for j in plan.jobs}
    assert "b0" in plan.downgraded and jobs["b0"].then_parallax
    assert not jobs["b1"].allow_generated
    assert all(f.value not in ("ai_still", "ai_i2v") for f in jobs["b1"].fallback)


def test_airlines_fixture_spans_cover_script():
    from studio.backend import shotlist_from_spans
    from studio.schemas.voice import DirectedScript
    fx = ROOT / "fixtures" / "airlines"
    script = DirectedScript.model_validate_json((fx / "directed_script.json").read_text())
    sl = shotlist_from_spans(json.loads((fx / "beats.json").read_text()), script)
    assert len(sl.beats) == 18


def test_json_schemas_exported_and_current():
    from studio.schemas.export import export_all
    out = ROOT / "schemas"
    for name, schema in export_all().items():
        assert json.loads((out / f"{name}.schema.json").read_text()) == schema, "run python -m studio.schemas.export"
