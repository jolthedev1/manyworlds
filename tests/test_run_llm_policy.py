"""The LLM layer's shared call policy: prompt caching on long stable system prompts (Anthropic direct and Anthropic
models through OpenRouter) and one transient-retry schedule for both providers. No network, no spend."""

import json
from types import SimpleNamespace

import anthropic
import httpx2
import pytest
from pydantic import BaseModel

from studio import llm


class Out(BaseModel):
    ok: bool


LONG = "house rules and the kit reference. " * 200  # ~7k chars: above CACHE_MIN_CHARS


def _or(sent):
    def transport(body):
        sent.append(body)
        return {"model": body["model"], "choices": [{"finish_reason": "stop", "message": {"content": json.dumps({"ok": True})}}],
                "usage": {"cost": 0.0}}
    return llm.OpenRouterLLM(transport=transport)


def test_openrouter_marks_long_system_prompts_for_anthropic_models_only(monkeypatch):
    monkeypatch.delenv("STUDIO_LLM_BUDGET_USD", raising=False)
    sent = []
    c = _or(sent)
    c.structured(system=LONG, prompt="p", schema=Out, agent="x", model="anthropic/claude-opus-5.5")
    sysmsg = sent[-1]["messages"][0]["content"]
    assert sysmsg == [{"type": "text", "text": LONG, "cache_control": {"type": "ephemeral"}}]
    c.structured(system="short", prompt="p", schema=Out, agent="x", model="anthropic/claude-opus-5.5")
    assert sent[-1]["messages"][0]["content"] == "short"  # below the minimum: no cache-write premium
    c.structured(system=LONG, prompt="p", schema=Out, agent="x", model="openai/gpt-5.5")
    assert sent[-1]["messages"][0]["content"] == LONG  # other families cache long prefixes automatically
    monkeypatch.setenv("STUDIO_PROMPT_CACHE", "0")
    c.structured(system=LONG, prompt="p", schema=Out, agent="x", model="anthropic/claude-opus-5.5")
    assert sent[-1]["messages"][0]["content"] == LONG


def test_both_providers_share_one_retry_schedule():
    assert len(llm.ClaudeLLM.RETRY_PAUSES) == len(llm.OpenRouterLLM.RETRY_PAUSES) == len(llm.RETRY_PAUSES)
    assert {429, 529, 503}.issubset(llm.TRANSIENT_STATUS) and llm.OpenRouterLLM.TRANSIENT is llm.TRANSIENT_STATUS


def _status(cls, code):
    req = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls("err", response=httpx2.Response(code, request=req), body=None)


class _Stream:
    def __init__(self, outcome):
        self.outcome = outcome

    def __enter__(self):
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self

    def __exit__(self, *a):
        return False

    def get_final_message(self):
        return self.outcome


def _claude(outcomes, sent):
    c = object.__new__(llm.ClaudeLLM)
    c.costs, c.model, c.effort = None, "claude-opus-5-5", "high"
    c.RETRY_PAUSES = (0.0, 0.0)

    def stream(**kw):
        sent.append(kw)
        return _Stream(outcomes.pop(0))
    c.client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(stream=stream)))
    return c


def _msg():
    return SimpleNamespace(stop_reason="end_turn", model="claude-opus-5-5", stop_details=None,
                           content=[SimpleNamespace(type="text", text=json.dumps({"ok": True}))],
                           usage=SimpleNamespace(input_tokens=10, output_tokens=5, cache_creation_input_tokens=0,
                                                 cache_read_input_tokens=0))


def test_claude_retries_overload_and_rate_limits_then_answers(monkeypatch):
    monkeypatch.delenv("STUDIO_LLM_BUDGET_USD", raising=False)
    sent = []
    c = _claude([_status(anthropic.RateLimitError, 429), _status(anthropic.InternalServerError, 529), _msg()], sent)
    assert c.structured(system=LONG, prompt="p", schema=Out, agent="director").ok
    assert len(sent) == 3
    assert sent[0]["system"] == [{"type": "text", "text": LONG, "cache_control": {"type": "ephemeral"}}]


def test_claude_gives_up_after_the_schedule_and_fails_fast_on_permanent_errors(monkeypatch):
    monkeypatch.delenv("STUDIO_LLM_BUDGET_USD", raising=False)
    sent = []
    c = _claude([_status(anthropic.RateLimitError, 429)] * 3, sent)
    with pytest.raises(llm.ProviderUnavailable) as gave_up:  # typed, so a run can say "rerun later"
        c.structured(system="s", prompt="p", schema=Out, agent="x")
    assert gave_up.value.status == 429 and isinstance(gave_up.value.__cause__, anthropic.RateLimitError)
    assert len(sent) == 1 + len(c.RETRY_PAUSES)
    sent.clear()
    c = _claude([_status(anthropic.BadRequestError, 400)], sent)
    with pytest.raises(RuntimeError, match="API error 400"):
        c.structured(system="s", prompt="p", schema=Out, agent="x")
    assert len(sent) == 1
