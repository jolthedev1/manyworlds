"""The engine's model client: OpenRouter with prompt caching, refusal fallback, a spend ledger and cassettes.

    StoryLLM.call(agent=, model=, system=, prefix=, prompt=, schema=)   one structured answer
    StoryLLM.chat(agent=, model=, messages=, schema=)                  a multi-turn conversation (the table read)

- Caching. `prefix` is the large, stable context (facts, story material, architecture). For Anthropic models
  the system prompt and the prefix carry cache_control breakpoints (OpenRouter passes them through), so every
  later call with the same prefix pays about a tenth for it. OpenAI, Google, Qwen and DeepSeek cache repeated
  prefixes automatically; the prefix is always sent first so they can.
- Refusals. A refused lead call is retried once on the fallback model (roles: lead_fallback).
- Ledger. Every call is costed into runtime.StageLedger under the stage named by the agent's first part
  ("architect.e1" -> stage "architect"), which enforces the per-stage and per-run caps.
- Cassettes. STUDIO_STORY_RECORD=1 writes every answer to <out>/cassette/<agent>.json; STUDIO_STORY_LLM=replay
  answers from them (no network, no spend). Agent names are unique per call, so a cassette replays a whole run.
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
from pathlib import Path
from typing import Any, Callable, TypeVar

from pydantic import BaseModel, ValidationError

from ..script_engine.errors import BudgetExceeded
from ..script_engine.runtime import StageLedger
from .models import family

log = logging.getLogger("studio.story")
M = TypeVar("M", bound=BaseModel)
GRAMMAR_LIMIT = 6000  # characters of strict JSON schema


class Refused(RuntimeError):
    pass


def _safe(agent: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", agent)


class StoryLLM:
    """`transport(body) -> response dict` is OpenRouter's chat-completions call; tests pass a fake."""

    def __init__(self, ledger: StageLedger, *, transport: Callable[[dict], dict] | None = None,
                 record_dir: Path | None = None, replay_dir: Path | None = None, fallback: dict[str, str] | None = None):
        from .. import llm as L
        self.ledger = ledger
        self._or = L.OpenRouterLLM(costs=ledger, transport=transport)
        self.record_dir = Path(record_dir) if record_dir else None
        self.replay_dir = Path(replay_dir) if replay_dir else None
        self.fallback = dict(fallback or {})
        self.calls: list[dict] = []
        self.lock = threading.Lock()

    # ---- public

    def call(self, *, agent: str, model: str, schema: type[M], prompt: str, system: str = "", prefix: str = "",
             effort: str = "low", max_tokens: int = 4000, temperature: float | None = None, reserve: float = 0.01) -> M:
        messages = self._messages(model, system, prefix, prompt)
        return self._run(agent, model, schema, messages, effort, max_tokens, temperature, reserve)

    def chat(self, *, agent: str, model: str, schema: type[M], messages: list[dict], effort: str = "low",
             max_tokens: int = 1500, temperature: float | None = None, reserve: float = 0.005) -> M:
        return self._run(agent, model, schema, messages, effort, max_tokens, temperature, reserve)

    # ---- internals

    @staticmethod
    def _messages(model: str, system: str, prefix: str, prompt: str) -> list[dict]:
        if family(model) == "anthropic":
            sys_blocks = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}] if system else []
            user = ([{"type": "text", "text": prefix, "cache_control": {"type": "ephemeral"}}] if prefix else []) \
                + [{"type": "text", "text": prompt}]
            msgs = [{"role": "system", "content": sys_blocks}] if sys_blocks else []
            return msgs + [{"role": "user", "content": user}]
        msgs = [{"role": "system", "content": system}] if system else []
        return msgs + [{"role": "user", "content": (prefix + "\n\n" + prompt) if prefix else prompt}]

    def _replay(self, agent: str, schema: type[M]) -> M:
        f = self.replay_dir / f"{_safe(agent)}.json"
        if not f.exists():
            raise AssertionError(f"no recorded answer for {agent} in {self.replay_dir}")
        with self.lock:
            self.calls.append({"agent": agent, "replay": True})
        return schema.model_validate(json.loads(f.read_text())["response"])

    def _record(self, agent: str, model: str, r: BaseModel) -> None:
        if self.record_dir is None:
            return
        self.record_dir.mkdir(parents=True, exist_ok=True)
        (self.record_dir / f"{_safe(agent)}.json").write_text(json.dumps(
            {"agent": agent, "model": model, "response": r.model_dump(by_alias=True)}, indent=1))

    def _run(self, agent, model, schema, messages, effort, max_tokens, temperature, reserve):
        if self.replay_dir is not None:
            return self._replay(agent, schema)
        try:
            return self._once(agent, model, schema, messages, effort, max_tokens, temperature, reserve)
        except Refused:
            fb = self.fallback.get(model)
            if not fb:
                raise
            log.warning("%s: %s refused; retrying on %s", agent, model, fb)
            if family(fb) != family(model):
                messages = self._plain(messages)
            return self._once(agent + ".fallback", fb, schema, messages, effort, max_tokens, temperature, reserve)

    @staticmethod
    def _plain(messages: list[dict]) -> list[dict]:
        out = []
        for m in messages:
            c = m["content"]
            if isinstance(c, list):
                c = "\n\n".join(b.get("text", "") for b in c if b.get("type") == "text")
            out.append({"role": m["role"], "content": c})
        return out

    def _once(self, agent, model, schema, messages, effort, max_tokens, temperature, reserve):
        from .. import llm as L
        from .models import worst_case_reserve
        reserve = worst_case_reserve(model, max_tokens, reserve)
        self.ledger.check(agent, reserve)
        js = L.strict_schema(schema)
        # very large schemas exceed some providers' compiled-grammar limit (Anthropic refused Architecture's
        # strict grammar with a 400): those go as JSON mode with the schema in the prompt, validated here
        in_prompt = L.union_count(js) > L.UNION_LIMIT or len(json.dumps(js)) > GRAMMAR_LIMIT
        msgs = [dict(m) for m in messages]
        if in_prompt:
            extra = L.schema_instructions(schema)
            if msgs and msgs[0]["role"] == "system":
                c = msgs[0]["content"]
                msgs[0]["content"] = (c + extra) if isinstance(c, str) else c + [{"type": "text", "text": extra}]
            else:
                msgs.insert(0, {"role": "system", "content": extra.strip()})
        body: dict[str, Any] = {
            "model": model, "messages": msgs, "max_tokens": max_tokens, "usage": {"include": True},
            "reasoning": {"effort": effort},
            "response_format": {"type": "json_object"} if in_prompt else {
                "type": "json_schema", "json_schema": {"name": schema.__name__, "strict": True, "schema": js}}}
        if temperature is not None and family(model) != "anthropic":
            body["temperature"] = temperature
        last = None
        for attempt in range(2):
            resp = self._send(body)
            if "error" in resp:
                err = resp["error"]
                msg = json.dumps(err)[:400]
                # some providers reject strict json_schema: retry once with plain JSON mode
                if attempt == 0 and not in_prompt and re.search(r"schema|response_format|structured|grammar", msg, re.I):
                    body["response_format"] = {"type": "json_object"}
                    self._inject_schema(body, schema)
                    continue
                if re.search(r"refus|content.?filter|safety", msg, re.I):
                    raise Refused(f"{agent}: {msg}")
                raise RuntimeError(f"{agent}: OpenRouter error {msg}")
            self._or._log_cost(resp, agent, None, model)
            ch = resp["choices"][0]
            fr = ch.get("finish_reason")
            if fr == "content_filter" or ch.get("native_finish_reason") == "refusal":
                raise Refused(f"{agent}: refused")
            text = ch["message"].get("content") or ""
            if fr == "length" and not text.strip():
                raise RuntimeError(f"{agent}: hit max_tokens ({max_tokens}) with no answer")
            try:
                r = schema.model_validate(L.decode_free_dicts(L.parse_json(text), schema))
                with self.lock:
                    self.calls.append({"agent": agent, "model": model, "usage": resp.get("usage")})
                self._record(agent, model, r)
                return r
            except (ValidationError, json.JSONDecodeError, ValueError) as e:
                last = e
                L.note_invalid(agent, text, e)
                body = {**body, "messages": body["messages"] + [
                    {"role": "assistant", "content": text[:20000]},
                    {"role": "user", "content": f"That output failed validation:\n{str(e)[:1500]}\nReturn the corrected JSON only."}]}
                self.ledger.check(agent, reserve)
        raise RuntimeError(f"{agent}: output failed validation twice: {str(last)[:300]}")

    def _send(self, body: dict) -> dict:
        """A permanent HTTP error (400 bad request, 403 moderation) comes back as an error dict, so the
        schema fallback and the refusal fallback can act on its message."""
        import urllib.error
        try:
            return self._or._send(body)
        except urllib.error.HTTPError as e:
            try:
                raw = e.read().decode("utf-8", "replace")
                d = json.loads(raw)
            except Exception:  # noqa: BLE001 - not JSON: keep the status
                d = {"error": {"code": e.code, "message": str(e)}}
            if "error" not in d:
                d = {"error": {"code": e.code, "message": raw[:400]}}
            return d

    @staticmethod
    def _inject_schema(body: dict, schema) -> None:
        from .. import llm as L
        extra = L.schema_instructions(schema)
        m0 = body["messages"][0]
        if m0["role"] == "system":
            c = m0["content"]
            m0["content"] = (c + extra) if isinstance(c, str) else c + [{"type": "text", "text": extra}]
        else:
            body["messages"].insert(0, {"role": "system", "content": extra.strip()})


class ScriptedLLM:
    """Tests: answers from a function (agent, schema, prompt_text) -> dict | BaseModel, or a dict of
    agent-prefix -> list of answers. Records every call. Same interface as StoryLLM."""

    def __init__(self, responder: Callable[[str, type, str], Any] | dict[str, list] | None = None,
                 ledger: StageLedger | None = None, usd_per_call: float = 0.0):
        self.responder = responder
        self.queues = {k: list(v) for k, v in responder.items()} if isinstance(responder, dict) else None
        self.calls: list[dict] = []
        self.ledger = ledger
        self.usd = usd_per_call
        self.lock = threading.Lock()

    def _answer(self, agent, schema, text):
        if self.queues is not None:
            key = max((k for k in self.queues if agent.startswith(k)), key=len, default=None)
            if key is None or not self.queues[key]:
                raise AssertionError(f"ScriptedLLM: no answer for {agent}")
            r = self.queues[key].pop(0) if len(self.queues[key]) > 1 else self.queues[key][0]
        else:
            r = self.responder(agent, schema, text)
        return schema.model_validate(r.model_dump(by_alias=True) if isinstance(r, BaseModel) else r)

    def call(self, *, agent, model, schema, prompt, system="", prefix="", effort="low", max_tokens=4000,
             temperature=None, reserve=0.01):
        if self.ledger is not None:
            self.ledger.check(agent, reserve)
        text = "\n\n".join(x for x in (system, prefix, prompt) if x)
        with self.lock:
            self.calls.append({"agent": agent, "model": model, "prompt": text})
        r = self._answer(agent, schema, text)
        if self.ledger is not None and self.usd:
            self.ledger.log(agent=agent, model=model, usd=self.usd)
        return r

    def chat(self, *, agent, model, schema, messages, effort="low", max_tokens=1500, temperature=None, reserve=0.005):
        text = "\n\n".join(m["content"] if isinstance(m["content"], str) else
                           "\n".join(b.get("text", "") for b in m["content"]) for m in messages)
        return self.call(agent=agent, model=model, schema=schema, prompt=text)


def make_client(ledger: StageLedger, out: Path, roles) -> Any:
    """STUDIO_STORY_LLM = openrouter (default) | replay[:DIR]; STUDIO_STORY_RECORD=1 records cassettes."""
    kind = os.environ.get("STUDIO_STORY_LLM", "openrouter")
    fb = {roles["lead"]: roles["lead_fallback"]} if roles["lead_fallback"] and roles["lead_fallback"] != roles["lead"] else {}
    if kind.startswith("replay"):
        d = kind.split(":", 1)[1] if ":" in kind else str(Path(out) / "cassette")
        return StoryLLM(ledger, replay_dir=Path(d), fallback=fb)
    if kind != "openrouter":
        raise ValueError(f"unknown STUDIO_STORY_LLM {kind!r}")
    rec = Path(out) / "cassette" if os.environ.get("STUDIO_STORY_RECORD", "1") == "1" else None
    return StoryLLM(ledger, record_dir=rec, fallback=fb)


__all__ = ["StoryLLM", "ScriptedLLM", "Refused", "BudgetExceeded", "make_client"]
