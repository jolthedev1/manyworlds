"""Model spend has a hard per-run cap, and high-volume sourcing calls run on the mid-tier model."""
import json

import pytest
from pydantic import BaseModel

import studio.llm as llm


class Out(BaseModel):
    ok: bool


def _client(sent):
    def transport(body):
        sent.append(body["model"])
        return {"model": body["model"], "choices": [{"finish_reason": "stop", "message": {"content": json.dumps({"ok": True})}}],
                "usage": {"cost": 0.40, "prompt_tokens": 1000, "completion_tokens": 100}}
    return llm.OpenRouterLLM(transport=transport)


def test_cap_stops_calls_once_spent(monkeypatch):
    monkeypatch.setitem(llm._SPENT, "usd", 0.0)
    monkeypatch.setenv("STUDIO_LLM_BUDGET_USD", "1.00")
    sent = []
    c = _client(sent)
    for _ in range(2):  # 0.40 each: 0.00 and 0.40 start under the pre-render limit (80% of the cap)
        assert c.structured(system="s", prompt="p", schema=Out, agent="writer").ok
    with pytest.raises(llm.LLMBudgetExceeded):
        c.structured(system="s", prompt="p", schema=Out, agent="writer")
    assert c.structured(system="s", prompt="p", schema=Out, agent="qc.relevance").ok  # 0.80 < 1.00: QC's share
    with pytest.raises(llm.LLMBudgetExceeded):
        c.structured(system="s", prompt="p", schema=Out, agent="qc.relevance")
    assert len(sent) == 3 and llm.llm_spent() == pytest.approx(1.20)


def test_no_cap_when_unset(monkeypatch):
    monkeypatch.setitem(llm._SPENT, "usd", 99.0)
    monkeypatch.delenv("STUDIO_LLM_BUDGET_USD", raising=False)
    assert _client([]).structured(system="s", prompt="p", schema=Out, agent="writer").ok


def test_sourcing_runs_on_the_mid_tier_model(monkeypatch):
    monkeypatch.setitem(llm._SPENT, "usd", 0.0)
    monkeypatch.delenv("STUDIO_LLM_BUDGET_USD", raising=False)
    monkeypatch.delenv("STUDIO_SOURCING_MODEL", raising=False)
    sent = []
    c = _client(sent)
    c.structured(system="s", prompt="p", schema=Out, agent="sourcing.rank")
    c.structured(system="s", prompt="p", schema=Out, agent="writer")
    c.structured(system="s", prompt="p", schema=Out, agent="sourcing.queries", model="claude-opus-5-5")  # explicit wins
    assert sent[0] == "anthropic/claude-sonnet-5.5"
    assert sent[1] == c.model and sent[2] == "anthropic/claude-opus-5.5"


def test_part_of_the_cap_is_kept_for_the_checks_after_the_render(monkeypatch):
    monkeypatch.setenv("STUDIO_LLM_BUDGET_USD", "1.00")
    monkeypatch.setitem(llm._SPENT, "usd", 0.85)  # past 80%: sourcing and writing stop...
    with pytest.raises(llm.LLMBudgetExceeded, match="kept for QC"):
        _client([]).structured(system="s", prompt="p", schema=Out, agent="sourcing.rank")
    assert _client([]).structured(system="s", prompt="p", schema=Out, agent="qc.relevance").ok  # ...QC still runs
    monkeypatch.setitem(llm._SPENT, "usd", 1.0)
    with pytest.raises(llm.LLMBudgetExceeded):
        _client([]).structured(system="s", prompt="p", schema=Out, agent="qc.relevance")


def test_deterministic_calls_are_cached_and_creative_ones_are_not(tmp_path, monkeypatch):
    monkeypatch.delenv("STUDIO_LLM_BUDGET_USD", raising=False)
    sent = []
    c = llm.CachedLLM(_client(sent), tmp_path)
    img = tmp_path / "p.jpg"
    img.write_bytes(b"\xff\xd8 preview one")
    call = dict(system="s", prompt="beat b1: jets in the desert", schema=Out, agent="sourcing.rank", images=[img])
    assert c.structured(**call).ok and c.structured(**call).ok
    assert len(sent) == 1 and c.hits == 1  # the rerun cost nothing
    img.write_bytes(b"\xff\xd8 preview two")  # a different picture is a different question
    c.structured(**call)
    assert len(sent) == 2
    c.structured(system="s", prompt="p", schema=Out, agent="director")
    c.structured(system="s", prompt="p", schema=Out, agent="director")
    assert len(sent) == 4  # creative calls are never replayed


def test_the_same_question_asked_twice_at_once_is_paid_once(tmp_path, monkeypatch):
    import threading
    import time as _t
    monkeypatch.delenv("STUDIO_LLM_BUDGET_USD", raising=False)
    sent = []

    def slow(body):
        sent.append(1)
        _t.sleep(0.2)
        return {"model": body["model"], "choices": [{"finish_reason": "stop", "message": {"content": json.dumps({"ok": True})}}],
                "usage": {"cost": 0.01}}

    c = llm.CachedLLM(llm.OpenRouterLLM(transport=slow), tmp_path)
    res = []
    ts = [threading.Thread(target=lambda: res.append(c.structured(system="s", prompt="same", schema=Out,
                                                                  agent="sourcing.queries"))) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(sent) == 1 and len(res) == 4 and all(r.ok for r in res)
