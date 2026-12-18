import json

import pytest
from pydantic import BaseModel

from studio import llm as L


class Out(BaseModel):
    answer: str
    n: int


class Costs:
    def __init__(self):
        self.rows = []

    def log(self, **kw):
        self.rows.append(kw)


def reply(content, cost=0.0123, finish="stop"):
    return {"model": "anthropic/claude-opus-5.5", "choices": [{"message": {"content": content}, "finish_reason": finish}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 20, "cost": cost}}


def test_model_slug_mapping(monkeypatch):
    assert L.openrouter_model("claude-opus-5-5") == "anthropic/claude-opus-5.5"
    assert L.openrouter_model("claude-haiku-5-5") == "anthropic/claude-haiku-5.5"
    assert L.openrouter_model("google/gemini-x") == "google/gemini-x"


def test_structured_request_shape_cost_and_web_plugin(tmp_path):
    sent = []
    costs = Costs()
    img = tmp_path / "a.png"
    img.write_bytes(b"\x89PNG fake")
    llm = L.OpenRouterLLM(costs, transport=lambda b: sent.append(b) or reply(json.dumps({"answer": "x", "n": 2})))
    out = llm.structured(system="sys", prompt="p", schema=Out, agent="researcher", video_id="v1",
                         tools=[{"type": "web_search_20260318", "name": "web_search", "max_uses": 12}], images=[img])
    assert out.n == 2
    b = sent[0]
    assert b["response_format"]["json_schema"]["strict"] and b["messages"][0] == {"role": "system", "content": "sys"}
    assert b["plugins"] == [{"id": "web", "max_results": 10}]
    assert b["messages"][1]["content"][0]["image_url"]["url"].startswith("data:image/png;base64,")
    assert costs.rows[0]["provider"] == "openrouter" and costs.rows[0]["usd"] == 0.0123


def test_validation_retry_then_success():
    replies = iter([reply("{not json"), reply(json.dumps({"answer": "ok", "n": 1}))])
    sent = []
    llm = L.OpenRouterLLM(transport=lambda b: sent.append(b) or next(replies))
    assert llm.structured(system="s", prompt="p", schema=Out, agent="a").answer == "ok"
    assert sent[1]["messages"][-1]["role"] == "user" and "failed validation" in sent[1]["messages"][-1]["content"]


def test_errors_and_limits():
    with pytest.raises(RuntimeError, match="max_tokens"):
        L.OpenRouterLLM(transport=lambda b: reply("", finish="length")).structured(system="s", prompt="p", schema=Out, agent="a")
    with pytest.raises(RuntimeError, match="OpenRouter error"):
        L.OpenRouterLLM(transport=lambda b: {"error": {"code": 402}}).structured(system="s", prompt="p", schema=Out, agent="a")


def test_provider_switch(monkeypatch, tmp_path):
    monkeypatch.setenv("STUDIO_LLM_PROVIDER", "openrouter")
    monkeypatch.setenv("STUDIO_LLM_CACHE", "0")
    assert isinstance(L.make_llm(), L.OpenRouterLLM)
    monkeypatch.setenv("STUDIO_LLM_CACHE", "1")
    monkeypatch.setenv("STUDIO_LLM_CACHE_DIR", str(tmp_path))
    wrapped = L.make_llm()
    assert isinstance(wrapped, L.CachedLLM) and isinstance(wrapped.inner, L.OpenRouterLLM)
    monkeypatch.setenv("STUDIO_LLM_PROVIDER", "nope")
    with pytest.raises(ValueError):
        L.make_llm()


def test_strict_schema_keeps_fields_named_like_keywords():
    class T(BaseModel):
        title: str
        format: str = "x"
        pattern: int = 0
    s = L.strict_schema(T)
    assert set(s["properties"]) == {"title", "format", "pattern"} and s["required"] == ["title", "format", "pattern"]
    assert "title" not in s  # the schema-level metadata keyword is still dropped


def test_temporary_failures_are_retried_and_permanent_ones_are_not(monkeypatch):
    import io
    import urllib.error
    monkeypatch.setattr("time.sleep", lambda s: None)
    seq = [urllib.error.HTTPError("u", 502, "Bad Gateway", None, io.BytesIO()), {"error": {"code": 429}},
           reply('{"answer": "ok", "n": 1}')]

    def flaky(body):
        r = seq.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    assert L.OpenRouterLLM(transport=flaky).structured(system="s", prompt="p", schema=Out, agent="a").n == 1
    calls = []

    def broke(body):
        calls.append(1)
        return {"error": {"code": 400, "message": "bad request"}}

    with pytest.raises(RuntimeError, match="400"):
        L.OpenRouterLLM(transport=broke).structured(system="s", prompt="p", schema=Out, agent="a")
    assert len(calls) == 1  # a bad request is not retried


def test_credit_refusals_are_retried_a_bounded_number_of_times(monkeypatch):
    # OpenRouter holds credit for every in-flight call's max_tokens: a parallel burst gets 402 while the
    # account is fine, and it clears in seconds. A truly empty account still fails after the retries.
    monkeypatch.setattr("time.sleep", lambda s: None)
    calls = []

    def broke(body):
        calls.append(body["max_tokens"])
        return {"error": {"code": 402, "message": "Insufficient credits"}}

    with pytest.raises(RuntimeError, match="402"):
        L.OpenRouterLLM(transport=broke).structured(system="s", prompt="p", schema=Out, agent="a", effort="low")
    assert len(calls) == 1 + len(L.OpenRouterLLM.RETRY_PAUSES)
    assert calls[0] == 8000  # a low-effort judgement does not reserve 64k tokens of credit


def test_output_allowance_follows_effort(monkeypatch):
    monkeypatch.delenv("STUDIO_LLM_MAX_TOKENS", raising=False)
    assert L.max_tokens_for("low") < L.max_tokens_for("medium") < L.max_tokens_for("high") <= 32000
    monkeypatch.setenv("STUDIO_LLM_MAX_TOKENS", "4000")
    assert L.max_tokens_for("high") == 4000


def test_creative_work_runs_on_the_most_capable_model_and_sourcing_on_the_mid_tier(monkeypatch):
    for v in ("STUDIO_CREATIVE_MODEL", "STUDIO_SOURCING_MODEL"):
        monkeypatch.delenv(v, raising=False)
    for agent in ("writer.draft", "writer.outline", "script_editor", "director", "ideator", "packaging_concepts"):
        assert L._route(agent, None) == "claude-fable-5-2", agent
    assert L._route("sourcing.rank", None) == "claude-sonnet-5-5"
    assert L._route("qc.critic", None) is None  # the default STUDIO_MODEL
    assert L._route("writer.draft", "claude-opus-5-5") == "claude-opus-5-5"  # an explicit model wins
    monkeypatch.setenv("STUDIO_CREATIVE_MODEL", "claude-opus-5-5")
    assert L._route("director", None) == "claude-opus-5-5"


class Wide(BaseModel):
    """More nullable fields than structured outputs will compile."""
    a0: int | None = None
    a1: int | None = None
    a2: int | None = None
    a3: int | None = None
    a4: int | None = None
    a5: int | None = None
    a6: int | None = None
    a7: int | None = None
    a8: int | None = None
    a9: int | None = None
    b0: int | None = None
    b1: int | None = None
    b2: int | None = None
    b3: int | None = None
    b4: int | None = None
    b5: int | None = None
    b6: int | None = None


def test_union_count():
    assert L.union_count(L.strict_schema(Out)) == 0
    assert L.union_count(L.strict_schema(Wide)) == 17 > L.UNION_LIMIT


def test_wide_schema_goes_in_the_prompt_not_the_grammar():
    """The API refuses schemas with more than 16 union fields (the director's shot list has ~55), so those
    are described in the prompt, sent as plain JSON mode, and still validated by pydantic."""
    sent = []
    llm = L.OpenRouterLLM(transport=lambda b: sent.append(b) or reply('```json\n{"a3": 4}\n```'))
    out = llm.structured(system="sys", prompt="p", schema=Wide, agent="director")
    assert out.a3 == 4
    b = sent[0]
    assert b["response_format"] == {"type": "json_object"}
    assert '"a0"' in b["messages"][0]["content"] and b["messages"][0]["content"].startswith("sys")
    # a narrow schema keeps the strict grammar
    llm = L.OpenRouterLLM(transport=lambda b: sent.append(b) or reply(json.dumps({"answer": "x", "n": 1})))
    llm.structured(system="sys", prompt="p", schema=Out, agent="director")
    assert sent[-1]["response_format"]["json_schema"]["strict"]


def test_parse_json_tolerates_fence_and_prose():
    assert L.parse_json('Here it is:\n```json\n{"x": {"y": 1}}\n```') == {"x": {"y": 1}}
    with pytest.raises(json.JSONDecodeError):
        L.parse_json("no json here")


def test_director_gets_a_larger_output_allowance(monkeypatch):
    monkeypatch.delenv("STUDIO_LLM_MAX_TOKENS", raising=False)
    assert L.max_tokens_for("high", "director") == 64000
    assert L.max_tokens_for("high", "sourcing.rank") == 32000
    assert L.max_tokens_for("low") == 8000


def test_prompt_schema_keeps_refs_and_asks_to_omit_optionals():
    from studio.agents.director import ShotListCandidate
    text = L.schema_instructions(ShotListCandidate)
    assert "$defs" in text and "leave out optional properties" in text
    assert len(text) < len(json.dumps(L.strict_schema(ShotListCandidate)))


def test_length_error_reports_reasoning_share():
    resp = reply("{", finish="length")
    resp["usage"]["completion_tokens_details"] = {"reasoning_tokens": 900}
    llm = L.OpenRouterLLM(transport=lambda b: resp)
    with pytest.raises(RuntimeError, match="900 of them reasoning"):
        llm.structured(system="s", prompt="p", schema=Out, agent="director")


def test_invalid_answer_is_logged_and_kept(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("STUDIO_DEBUG_DIR", str(tmp_path))
    answers = iter([reply('{"answer": "x"}'), reply(json.dumps({"answer": "x", "n": 3}))])
    llm = L.OpenRouterLLM(transport=lambda b: next(answers))
    with caplog.at_level("WARNING", logger="studio.llm"):
        assert llm.structured(system="s", prompt="p", schema=Out, agent="director").n == 3
    assert "failed validation" in caplog.text
    kept = list(tmp_path.glob("director-*.txt"))
    assert kept and '{"answer": "x"}' in kept[0].read_text()


def test_a_cut_off_reply_body_is_retried(monkeypatch):
    """A long call can end with keep-alive padding and no JSON (the connection dropped): retry, don't crash."""
    import json
    monkeypatch.setattr("time.sleep", lambda s: None)
    seq = ["cut", reply('{"answer": "ok", "n": 2}')]

    def flaky(body):
        r = seq.pop(0)
        if r == "cut":
            return json.loads("\n" * 92 + " ")
        return r

    assert L.OpenRouterLLM(transport=flaky).structured(system="s", prompt="p", schema=Out, agent="a").n == 2
