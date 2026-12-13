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
    for _ in range(3):  # 0.40 each: 0.00, 0.40, 0.80 are all under the cap when each call starts
        assert c.structured(system="s", prompt="p", schema=Out, agent="writer").ok
    with pytest.raises(llm.LLMBudgetExceeded):
        c.structured(system="s", prompt="p", schema=Out, agent="writer")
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
