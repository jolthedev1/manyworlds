"""One wrapper for every LLM call: structured output validated by the artifact's pydantic
schema, cost logging, refusal handling and server-side fallbacks.

Not yet exercised against the live API from this environment (no credentials here);
the agents are tested with FakeLLM. Credentials: `ant auth login`, or set
ANTHROPIC_API_KEY.

Models are config:
  STUDIO_MODEL        writer, director, researcher (default claude-opus-5-5)
  STUDIO_JUDGE_MODEL  judges. The spec calls for a different model family from the
                      writer; plug another provider in behind LLM to do that.
  STUDIO_EFFORT       default effort (high)
"""

from __future__ import annotations

import copy
import json
import logging
import os
import re
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from .costlog import CostLog

log = logging.getLogger("studio.llm")

M = TypeVar("M", bound=BaseModel)

# $ per million tokens (input, output); keep in sync with current pricing.
PRICES = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-fable-5-2": (8.00, 40.00),
}


class LLMRefused(RuntimeError):
    pass


class LLMBudgetExceeded(RuntimeError):
    """STUDIO_LLM_BUDGET_USD is spent: no further model calls in this process."""


from .spend import SpendNotApproved  # noqa: E402


class SpendRefused(LLMBudgetExceeded, SpendNotApproved):
    """studio.spend refused a paid call: no spend approved for this process, or the approved amount is used up."""


class ProviderCreditExhausted(LLMBudgetExceeded):
    """The provider refuses for lack of credit (HTTP 402 through the retry schedule, or Anthropic's credit-balance
    error). A run ends BUDGET_EXHAUSTED and resumes once the account is topped up."""


class ProviderUnavailable(RuntimeError):
    """The provider stayed rate-limited, overloaded or unreachable through the whole retry schedule. Transient by
    nature: a run ends BLOCKED with this reason and a later rerun resumes where it stopped."""

    def __init__(self, msg: str, *, provider: str, status: int | None = None, attempts: int = 0):
        super().__init__(msg)
        self.provider, self.status, self.attempts = provider, status, attempts


# A hard cap on model spend per process (one run). Unset = no cap. Callers that have a free
# fallback (sourcing queries and ranking) catch the error and carry on without the model.
_SPENT = {"usd": 0.0}


def llm_spent() -> float:
    return _SPENT["usd"]


QC_RESERVE = 0.2  # share of the cap kept for the checks that run after the render (agents "qc.*")


def _guard(agent: str) -> None:
    """Refuse a call once the cap is spent. Work before the render may use only (1 - reserve) of it, so
    sourcing can never leave the final QC blind (STUDIO_LLM_QC_RESERVE overrides the share)."""
    cap = os.environ.get("STUDIO_LLM_BUDGET_USD")
    if cap is None:
        return
    cap = float(cap)
    limit = cap if agent.startswith("qc.") else cap * (1 - float(os.environ.get("STUDIO_LLM_QC_RESERVE", QC_RESERVE)))
    if _SPENT["usd"] >= limit:
        raise LLMBudgetExceeded(f"{agent}: model budget spent (${_SPENT['usd']:.2f} of ${limit:.2f}"
                                + ("" if limit == cap else f", the rest of ${cap:.2f} is kept for QC") + ")")


# The calls that decide whether a video is good: the idea, the story, the words, the direction and
# the packaging. Few calls per video, so the most capable model costs cents to a dollar or two.
CREATIVE_AGENTS = ("ideator", "founder", "writer.", "script_editor", "director", "packager", "packaging_concepts")


def _route(agent: str, model: str | None) -> str | None:
    """Per-role model. Creative work (CREATIVE_AGENTS) runs on STUDIO_CREATIVE_MODEL, the most capable
    model by default; sourcing (search writing, picking pictures) on STUDIO_SOURCING_MODEL, the
    mid-tier model, as high-volume, low-stakes work; everything else on STUDIO_MODEL."""
    if model is not None:
        return model
    if agent.startswith(CREATIVE_AGENTS):
        return os.environ.get("STUDIO_CREATIVE_MODEL", "claude-fable-5-2")
    if agent.startswith("sourcing"):
        return os.environ.get("STUDIO_SOURCING_MODEL", "claude-sonnet-5-5")
    if agent.startswith("panel."):  # the script lab's viewer panel: many quick judgements
        return os.environ.get("STUDIO_PANEL_MODEL", "claude-sonnet-5-5")
    return None


def image_blocks(images) -> list[dict]:
    """JPEG/PNG files -> base64 image content blocks (vision input)."""
    import base64
    from pathlib import Path as _P
    out = []
    for im in images or []:
        p = _P(im)
        media = "image/png" if p.suffix.lower() == ".png" else "image/jpeg"
        out.append({"type": "image", "source": {"type": "base64", "media_type": media,
                                                "data": base64.b64encode(p.read_bytes()).decode()}})
    return out


class LLM(Protocol):
    def structured(self, *, system: str, prompt: str, schema: type[M], agent: str, video_id: str | None = None,
                   effort: str | None = None, tools: list[dict] | None = None, model: str | None = None, images: list | None = None) -> M: ...


def strict_schema(model: type[BaseModel]) -> dict:
    """Pydantic JSON schema -> a schema structured outputs accepts: $refs inlined, every
    property required (optional ones already allow null), no extra properties, and
    constraint keywords dropped (pydantic re-checks them after the call)."""
    raw = model.model_json_schema()
    defs = raw.pop("$defs", {})
    drop = {"title", "default", "minLength", "maxLength", "minimum", "maximum", "exclusiveMinimum",
            "exclusiveMaximum", "minItems", "maxItems", "pattern", "format", "examples"}

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                return walk(copy.deepcopy(defs[node["$ref"].split("/")[-1]]))
            if node.get("type") == "object" and "properties" not in node:
                # free-form dict: strict mode only allows closed objects, so carry it as a JSON string
                return {"type": "string", "description": (node.get("description", "") + " (a JSON object, encoded as a string)").strip()}
            if "const" in node:
                node = {**{k: v for k, v in node.items() if k != "const"}, "enum": [node["const"]]}
            # keys under "properties" are field names, not schema keywords: never drop those
            out = {k: ({pk: walk(pv) for pk, pv in v.items()} if k == "properties" and isinstance(v, dict) else walk(v))
                   for k, v in node.items() if k not in drop}
            if out.get("type") == "object" and "properties" in out:
                out["required"] = list(out["properties"])
                out["additionalProperties"] = False
            return out
        if isinstance(node, list):
            return [walk(x) for x in node]
        return node

    return walk(raw)


# Structured outputs compile the schema into a grammar and refuse one with more than 16 nullable or
# union-typed fields. Bigger schemas (the director's shot list has ~55) are sent in the prompt instead,
# with plain JSON output; pydantic still validates the answer and a failure is retried once.
UNION_LIMIT = 16


def union_count(schema: dict) -> int:
    n = 0

    def walk(node):
        nonlocal n
        if isinstance(node, dict):
            if "anyOf" in node or isinstance(node.get("type"), list):
                n += 1
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    walk(schema)
    return n


def compact_schema(model: type[BaseModel]) -> dict:
    """The pydantic schema with $defs kept as references (inlining multiplies a nested schema many times)."""
    drop = {"title", "examples"}

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            return {k: ({pk: walk(pv) for pk, pv in v.items()} if k in ("properties", "$defs") else walk(v))
                    for k, v in node.items() if k not in drop}
        if isinstance(node, list):
            return [walk(x) for x in node]
        return node
    return walk(model.model_json_schema())


def schema_instructions(model: type[BaseModel]) -> str:
    # Not "every property required": with dozens of optional fields per item that makes the model write
    # thousands of nulls (a director shot list overran 64k output tokens that way).
    return ("\n\nAnswer with one JSON object and nothing else (no prose, no code fence), valid against this "
            "JSON schema. Give every required property; leave out optional properties that do not apply "
            "rather than writing null or the default:\n" + json.dumps(compact_schema(model), separators=(",", ":")))


def parse_json(text: str) -> Any:
    """json.loads that tolerates a code fence or a sentence around the object (prompt-schema mode)."""
    s = text.strip()
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", s, re.S)
        if not m:
            raise
        return json.loads(m.group(0))


def note_invalid(agent: str, text: str, err: Exception) -> None:
    """A rejected answer is the expensive kind (the retry resends everything): log why, and keep the raw
    text in STUDIO_DEBUG_DIR when set, so the failure can be studied without paying for it again."""
    log.warning("%s: answer failed validation: %s", agent, str(err)[:800])
    d = os.environ.get("STUDIO_DEBUG_DIR")
    if d:
        import pathlib
        import time as _t
        p = pathlib.Path(d)
        p.mkdir(parents=True, exist_ok=True)
        (p / f"{agent}-{int(_t.time())}.txt").write_text(f"{err}\n\n---\n{text}")


def decode_free_dicts(data: Any, model: type[BaseModel]) -> Any:
    """Undo strict_schema's string encoding of free-form dicts, guided by the pydantic schema."""
    raw = model.model_json_schema()
    defs = raw.pop("$defs", {})

    def walk(d: Any, node: dict) -> Any:
        if "$ref" in node:
            node = defs[node["$ref"].split("/")[-1]]
        if "anyOf" in node:
            for branch in node["anyOf"]:
                b = defs[branch["$ref"].split("/")[-1]] if "$ref" in branch else branch
                if b.get("type") == "null" and d is None:
                    return d
                if b.get("type") == "object" and isinstance(d, (dict, str)) or b.get("type") == "array" and isinstance(d, list):
                    return walk(d, b)
            return d
        if node.get("type") == "object":
            if "properties" not in node:
                if isinstance(d, str):
                    try:
                        return json.loads(d) if d.strip() else {}
                    except json.JSONDecodeError:
                        return d
                return d
            if isinstance(d, dict):
                return {k: walk(v, node["properties"][k]) if k in node["properties"] else v for k, v in d.items()}
        if node.get("type") == "array" and isinstance(d, list) and "items" in node:
            return [walk(x, node["items"]) for x in d]
        return d

    return walk(data, raw)


def final_text(content) -> str:
    """Text after the last tool block: with server tools, earlier text is commentary between searches."""
    last_tool = max((i for i, b in enumerate(content) if b.type != "text" and b.type != "thinking"), default=-1)
    return "".join(b.text for b in content[last_tool + 1:] if b.type == "text")


# ---------------------------------------------------------------- shared call policy (both providers)

# Transient failures are retried on the same schedule whichever provider answers: rate limits, overload,
# gateway errors and dropped connections; then the caller sees the error (most have a free fallback).
RETRY_PAUSES = (3.0, 12.0)
TRANSIENT_STATUS = {402, 408, 409, 429, 500, 502, 503, 504, 529}

# Prompt caching: a system prompt at least this long (about 1k tokens) is marked as a cache breakpoint. The
# director's system carries renderer/KIT.md (~7.5k tokens) and the judges resend the same facts file; a repeat
# reads them at a tenth of the price. Shorter prompts are below the providers' minimum and would only pay the
# cache-write premium. STUDIO_PROMPT_CACHE=0 turns it off.
CACHE_MIN_CHARS = 4000


def prompt_cache_on(system: str) -> bool:
    return os.environ.get("STUDIO_PROMPT_CACHE", "1") != "0" and len(system or "") >= CACHE_MIN_CHARS


def cached_system_blocks(system: str) -> list[dict] | str:
    """Anthropic-format system: one text block with an ephemeral cache breakpoint (or the plain string)."""
    if not prompt_cache_on(system):
        return system
    return [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]


def _retry_after(e) -> float | None:
    """The server's Retry-After (seconds, capped at 60) from an SDK error (e.response.headers) or a urllib
    HTTPError (e.headers), any header case; None when absent or unreadable."""
    try:
        h = getattr(getattr(e, "response", None), "headers", None)
        if h is None:
            h = getattr(e, "headers", None)
        v = next((v for k, v in (h or {}).items() if str(k).lower() == "retry-after"), None)
        return min(60.0, max(0.0, float(v))) if v else None
    except Exception:  # noqa: BLE001 - a header we can't read means "use our own pause"
        return None


def _credit_message(text: str) -> bool:
    t = (text or "").lower()
    return "credit balance" in t or "insufficient credit" in t or "insufficient_quota" in t


class ClaudeLLM:
    def __init__(self, costs: CostLog | None = None):
        import anthropic
        self.client = anthropic.Anthropic(max_retries=0)  # RETRY_PAUSES is the one retry policy (see _stream)
        self.costs = costs
        self.model = os.environ.get("STUDIO_MODEL", "claude-opus-5-5")
        self.effort = os.environ.get("STUDIO_EFFORT", "high")

    def structured(self, *, system, prompt, schema, agent, video_id=None, effort=None, tools=None, model=None,
                   images=None):
        _guard(agent)
        model = _route(agent, model)
        model = model or self.model
        content = image_blocks(images) + [{"type": "text", "text": prompt}] if images else prompt
        messages = [{"role": "user", "content": content}]
        last_err = None
        attempt, continues = 0, 0
        js = strict_schema(schema)
        in_prompt = union_count(js) > UNION_LIMIT
        if in_prompt:
            system = system + schema_instructions(schema)
        while True:
            kwargs = dict(
                model=model,
                max_tokens=64000,
                system=cached_system_blocks(system),
                messages=messages,
                thinking={"type": "adaptive"},
                output_config={"effort": effort or self.effort,
                               **({} if in_prompt else {"format": {"type": "json_schema", "schema": js}})},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
            if tools:
                kwargs["tools"] = tools
            resp = self._stream(kwargs, agent)
            self._log_cost(resp, agent, video_id)
            if resp.stop_reason == "refusal":
                raise LLMRefused(f"{agent}: refused ({getattr(resp.stop_details, 'category', None)})")
            if resp.stop_reason == "max_tokens":
                raise RuntimeError(f"{agent}: hit max_tokens")
            if resp.stop_reason == "pause_turn" and continues < 5:
                # long server-tool (web search/fetch) turn: send it back unchanged to let it continue
                continues += 1
                messages = messages + [{"role": "assistant", "content": resp.content}]
                continue
            text = final_text(resp.content)
            try:
                return schema.model_validate(decode_free_dicts(parse_json(text), schema))
            except (ValidationError, json.JSONDecodeError) as e:
                last_err = e
                note_invalid(agent, text, e)
                if attempt == 1:
                    break
                attempt += 1
                # history is passed back unchanged (thinking blocks included): edited history is rejected
                messages = messages + [
                    {"role": "assistant", "content": resp.content},
                    {"role": "user", "content": f"That output failed validation:\n{e}\nReturn the corrected JSON."},
                ]
        raise RuntimeError(f"{agent}: output failed validation twice: {last_err}")

    RETRY_PAUSES = RETRY_PAUSES

    def _stream(self, kwargs: dict, agent: str):
        """One streamed call with the shared transient-retry policy: rate limits (429), overload (529), gateway
        errors and dropped connections are retried after RETRY_PAUSES (or the server's retry-after); a
        permanent error (bad request, auth, refusal) raises at once as RuntimeError, as before."""
        import time as _time

        import anthropic
        if isinstance(self.client, anthropic.Anthropic):   # an injected test client never spends
            from .spend import authorize
            authorize(f"anthropic ({kwargs.get('model', '?')})")
        for attempt, pause in enumerate((*self.RETRY_PAUSES, None), 1):
            try:
                with self.client.beta.messages.stream(**kwargs) as stream:
                    return stream.get_final_message()
            except anthropic.APIStatusError as e:
                code = e.status_code
                if _credit_message(getattr(e, "message", "") or str(e)) or (code == 402 and pause is None):
                    raise ProviderCreditExhausted(f"{agent}: credit exhausted at Anthropic (HTTP {code}): "
                                                  f"{e.message}") from e
                if code not in TRANSIENT_STATUS:
                    raise RuntimeError(f"{agent}: API error {code}: {e.message}") from e
                if pause is None:
                    raise ProviderUnavailable(f"{agent}: Anthropic HTTP {code} after {attempt} attempts: {e.message}",
                                              provider="anthropic", status=code, attempts=attempt) from e
                wait = _retry_after(e)
                wait = pause if wait is None else wait
            except (anthropic.APIConnectionError, anthropic.APITimeoutError) as e:
                if pause is None:
                    raise ProviderUnavailable(f"{agent}: Anthropic unreachable after {attempt} attempts: {e}",
                                              provider="anthropic", attempts=attempt) from e
                wait = pause
            log.warning("%s: transient API failure; retrying in %.0fs", agent, wait)
            _time.sleep(wait)
        raise AssertionError("unreachable")

    def _log_cost(self, resp, agent, video_id):
        u = resp.usage
        pin, pout = PRICES.get(resp.model, PRICES["claude-opus-5-5"])
        tin = (u.input_tokens or 0) + (getattr(u, "cache_creation_input_tokens", 0) or 0) * 1.25 \
            + (getattr(u, "cache_read_input_tokens", 0) or 0) * 0.1
        usd = (tin * pin + (u.output_tokens or 0) * pout) / 1e6
        _SPENT["usd"] += usd
        from .spend import record
        record(usd)
        if not self.costs:
            return
        self.costs.log(video_id=video_id, agent=agent, provider="anthropic", model=resp.model, unit="tokens",
                       quantity=(u.input_tokens or 0) + (u.output_tokens or 0), usd=round(usd, 6),
                       input_tokens=u.input_tokens, output_tokens=u.output_tokens)


class FakeLLM:
    """Deterministic stand-in for tests: returns canned outputs per agent, in order."""

    def __init__(self, responses: dict[str, list[dict | BaseModel]]):
        self.responses = {k: list(v) for k, v in responses.items()}
        self.calls: list[dict] = []

    def structured(self, *, system, prompt, schema, agent, video_id=None, effort=None, tools=None, model=None,
                   images=None):
        self.calls.append({"agent": agent, "system": system, "prompt": prompt, "tools": tools, "model": model,
                           "images": [str(i) for i in images or []]})
        queue = self.responses.get(agent)
        if not queue:
            raise AssertionError(f"FakeLLM has no response left for {agent}")
        r = queue.pop(0)
        return schema.model_validate(r.model_dump() if isinstance(r, BaseModel) else r)


def dumps(obj: Any) -> str:
    if isinstance(obj, BaseModel):
        return obj.model_dump_json(indent=1, by_alias=True)
    return json.dumps(obj, indent=1, default=str)


# ---------------------------------------------------------------- OpenRouter

def openrouter_model(model: str) -> str:
    """claude-opus-5-5 -> anthropic/claude-opus-5.5 (OpenRouter's naming). Override per role with
    STUDIO_OPENROUTER_MODEL / STUDIO_OPENROUTER_JUDGE_MODEL when the slug differs."""
    if "/" in model:
        return model
    import re as _re
    return "anthropic/" + _re.sub(r"-(\d+)-(\d+)$", r"-\1.\2", model)


# Output allowance per call, by effort. OpenRouter holds credit for the whole allowance while a call
# runs, so 64k on every call let ~48 parallel picture judgements tie up a $30 balance (HTTP 402).
MAX_TOKENS = {"low": 8000, "medium": 16000, "high": 32000}


# Single large-output calls that never run in parallel bursts: the director writes a whole shot list
# (40+ beats) after thinking, which overruns 32k and was cut off mid-answer.
AGENT_MAX_TOKENS = {"director": 64000}


def max_tokens_for(effort: str | None, agent: str | None = None) -> int:
    env = os.environ.get("STUDIO_LLM_MAX_TOKENS")
    if env:
        return int(env)
    return AGENT_MAX_TOKENS.get(agent or "", MAX_TOKENS.get(effort or "high", 32000))


class OpenRouterLLM:
    """The same `structured` contract through OpenRouter's OpenAI-compatible API.

    The key is injected by the network proxy (OPENROUTER_API_KEY may hold a placeholder). Server
    tools: web_search maps to OpenRouter's web plugin (results arrive as url_citation annotations,
    which we append for the schema step); web_fetch has no equivalent, so the researcher relies on
    search results plus our own fetchers. Thinking blocks are not round-tripped; a validation retry
    re-sends the text answer only.
    """

    URL = "https://openrouter.ai/api/v1/chat/completions"

    def __init__(self, costs: CostLog | None = None, transport=None):
        self.costs = costs
        self.model = os.environ.get("STUDIO_OPENROUTER_MODEL") or openrouter_model(
            os.environ.get("STUDIO_MODEL", "claude-opus-5-5"))
        self.effort = os.environ.get("STUDIO_EFFORT", "high")
        self.transport = transport or self._post

    def _post(self, body: dict) -> dict:
        import urllib.request

        from .spend import authorize
        authorize(f"openrouter ({body.get('model', '?')})")
        req = urllib.request.Request(self.URL, data=json.dumps(body).encode(), method="POST", headers={
            "Authorization": f"Bearer {os.environ.get('OPENROUTER_API_KEY', 'proxy-injected')}",
            "Content-Type": "application/json", "X-Title": "studio"})
        with urllib.request.urlopen(req, timeout=600) as r:
            return json.loads(r.read())

    # 402 included: OpenRouter reserves credit for every in-flight request's max_tokens, so a burst of
    # parallel calls can be refused for "credit" while the account is fine; it clears in seconds
    TRANSIENT = TRANSIENT_STATUS
    RETRY_PAUSES = RETRY_PAUSES  # then give up: callers have free fallbacks or report the gap

    def _send(self, body: dict) -> dict:
        """transport() with bounded retries on temporary failures (rate limits, overload, gateway errors, dropped
        connections), waiting the server's Retry-After when it sends one. Permanent errors (bad request, refusal)
        are returned or raised at once. Past the schedule: ProviderCreditExhausted for 402, else
        ProviderUnavailable, so a run can tell "top up the account" from "try again later"."""
        import time as _time
        import urllib.error
        for attempt, pause in enumerate((*self.RETRY_PAUSES, None), 1):
            wait = pause
            try:
                resp = self.transport(body)
            except urllib.error.HTTPError as e:
                if e.code not in self.TRANSIENT:
                    raise
                if pause is None:
                    raise self._gave_up(e.code, attempt, str(e.reason)) from e
                ra = _retry_after(e)
                wait = pause if ra is None else ra
            except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError) as e:
                # a cut-off body (keep-alive padding, then the connection closed) is a dropped connection too
                if pause is None:
                    raise ProviderUnavailable(f"OpenRouter unreachable after {attempt} attempts: {e}",
                                              provider="openrouter", attempts=attempt) from e
            else:
                err = resp.get("error") if isinstance(resp.get("error"), dict) else {}
                code = err.get("code")  # 402 too is retried: OpenRouter says "insufficient credits" for a burst
                if code not in self.TRANSIENT:
                    return resp
                if pause is None:
                    raise self._gave_up(code, attempt, str(err.get("message")))
            _time.sleep(wait)
        raise AssertionError("unreachable")

    @staticmethod
    def _gave_up(code: int, attempts: int, detail: str) -> RuntimeError:
        if code == 402:
            return ProviderCreditExhausted(f"OpenRouter error: credit exhausted (HTTP 402 after {attempts} "
                                           f"attempts): {detail[:200]}")
        return ProviderUnavailable(f"OpenRouter error: HTTP {code} after {attempts} attempts: {detail[:200]}",
                                   provider="openrouter", status=code, attempts=attempts)

    @staticmethod
    def _system(model: str, system: str):
        """Anthropic models behind OpenRouter take cache_control breakpoints in content parts (OpenRouter passes
        them through); OpenAI, Google and the others cache long repeated prefixes automatically, so their system
        stays a plain string."""
        if model.startswith("anthropic/") and prompt_cache_on(system):
            return [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]
        return system

    @staticmethod
    def _images(images) -> list[dict]:
        return [{"type": "image_url", "image_url": {"url": f"data:{b['source']['media_type']};base64,{b['source']['data']}"}}
                for b in image_blocks(images)]

    def structured(self, *, system, prompt, schema, agent, video_id=None, effort=None, tools=None, model=None,
                   images=None):
        _guard(agent)
        model = _route(agent, model)
        model = openrouter_model(model) if model else self.model
        user = self._images(images) + [{"type": "text", "text": prompt}] if images else prompt
        js = strict_schema(schema)
        in_prompt = union_count(js) > UNION_LIMIT
        if in_prompt:
            system = system + schema_instructions(schema)
        messages = [{"role": "system", "content": self._system(model, system)}, {"role": "user", "content": user}]
        body = {"model": model, "messages": messages, "max_tokens": max_tokens_for(effort or self.effort, agent),
                "usage": {"include": True},
                "reasoning": {"effort": {"max": "high", "xhigh": "high"}.get(effort or self.effort, effort or self.effort)},
                "response_format": {"type": "json_object"} if in_prompt else {
                    "type": "json_schema", "json_schema": {"name": schema.__name__, "strict": True, "schema": js}}}
        if tools:
            names = {t.get("name") for t in tools}
            if "web_search" in names:
                ws = next(t for t in tools if t.get("name") == "web_search")
                body["plugins"] = [{"id": "web", "max_results": min(10, ws.get("max_uses", 5))}]
        last_err = None
        for attempt in range(2):
            resp = self._send(body)
            if "error" in resp:
                raise RuntimeError(f"{agent}: OpenRouter error {resp['error']}")
            self._log_cost(resp, agent, video_id, model)
            choice = resp["choices"][0]
            if choice.get("finish_reason") in ("content_filter",) or choice.get("native_finish_reason") == "refusal":
                raise LLMRefused(f"{agent}: refused")
            if choice.get("finish_reason") == "length":
                u = resp.get("usage") or {}
                thought = (u.get("completion_tokens_details") or {}).get("reasoning_tokens")
                raise RuntimeError(f"{agent}: hit max_tokens ({u.get('completion_tokens')} output tokens, "
                                   f"{thought} of them reasoning)")
            text = choice["message"].get("content") or ""
            try:
                return schema.model_validate(decode_free_dicts(parse_json(text), schema))
            except (ValidationError, json.JSONDecodeError) as e:
                last_err = e
                note_invalid(agent, text, e)
                body = {**body, "messages": body["messages"] + [
                    {"role": "assistant", "content": text},
                    {"role": "user", "content": f"That output failed validation:\n{e}\nReturn the corrected JSON."}]}
        raise RuntimeError(f"{agent}: output failed validation twice: {last_err}")

    def _log_cost(self, resp, agent, video_id, model):
        u = resp.get("usage") or {}
        usd = u.get("cost")
        if usd is None:  # fall back to list prices for the underlying model
            pin, pout = PRICES.get(model.split("/")[-1].replace(".", "-"), PRICES["claude-opus-5-5"])
            usd = ((u.get("prompt_tokens") or 0) * pin + (u.get("completion_tokens") or 0) * pout) / 1e6
        _SPENT["usd"] += float(usd)
        from .spend import record
        record(float(usd))
        if not self.costs:
            return
        self.costs.log(video_id=video_id, agent=agent, provider="openrouter", model=resp.get("model", model),
                       unit="tokens", quantity=(u.get("prompt_tokens") or 0) + (u.get("completion_tokens") or 0),
                       usd=round(float(usd), 6), input_tokens=u.get("prompt_tokens"),
                       output_tokens=u.get("completion_tokens"))


# Calls whose answer depends only on their inputs (no creative variety wanted): a rerun of the same video,
# or a beat whose words, cue and candidate previews are unchanged, reuses the earlier answer at no cost.
CACHE_AGENTS = ("sourcing.queries", "sourcing.rank", "editorial.context")


class CachedLLM:
    """Content-addressed cache (studio.cache, kind "llm") in front of a provider for CACHE_AGENTS. The key covers
    provider, model, effort, system, prompt, schema and the bytes of every image, so any change to what the model
    would see is a miss. STUDIO_LLM_CACHE=0 turns it off; STUDIO_LLM_CACHE_DIR moves it (default data/llm_cache).
    Entries are size-capped with LRU eviction (STUDIO_CACHE_CAP_LLM_MB)."""

    def __init__(self, inner, root):
        from .cache import cache
        self.inner = inner
        self.store = cache("llm", root=root)
        self.root = self.store.root
        self.hits = self.misses = 0

    def __getattr__(self, name):  # costs, model, effort ... of the wrapped provider
        return getattr(self.inner, name)

    def _key(self, agent, system, prompt, schema, effort, model, images) -> str:
        import hashlib
        from pathlib import Path as _P
        h = hashlib.sha256()
        for part in (type(self.inner).__name__, _route(agent, model) or getattr(self.inner, "model", ""),
                     effort or getattr(self.inner, "effort", ""), agent, system, prompt,
                     json.dumps(schema.model_json_schema(), sort_keys=True)):
            h.update(str(part).encode())
            h.update(b"\0")
        for im in images or []:
            h.update(_P(im).read_bytes() if not isinstance(im, (bytes, bytearray)) else bytes(im))
        return h.hexdigest()[:32]

    def structured(self, *, system, prompt, schema, agent, video_id=None, effort=None, tools=None, model=None,
                   images=None):
        call = dict(system=system, prompt=prompt, schema=schema, agent=agent, video_id=video_id, effort=effort,
                    tools=tools, model=model, images=images)
        if tools or agent not in CACHE_AGENTS or not self.store.enabled:
            return self.inner.structured(**call)
        try:
            name = f"{agent}-{self._key(agent, system, prompt, schema, effort, model, images)}"
        except OSError:  # an image path that can't be read: let the provider report it
            return self.inner.structured(**call)

        def read():
            got: list = []

            def valid(raw: bytes) -> bool:  # a torn or rotted entry is discarded and asked again
                got.append(schema.model_validate_json(raw))
                return True
            if self.store.get_bytes(name, ".json", valid=valid) is None:
                return None
            self.hits += 1
            return got[0]

        def make():
            self.misses += 1
            out = self.inner.structured(**call)
            self.store.put_bytes(name, out.model_dump_json().encode(), ".json")
            return out
        return self.store._single_flight(name, read, make)


def make_llm(costs: CostLog | None = None):
    llm = _make_provider(costs)
    if os.environ.get("STUDIO_LLM_CACHE", "1") == "0":
        return llm
    from pathlib import Path as _P
    root = os.environ.get("STUDIO_LLM_CACHE_DIR") or _P(__file__).resolve().parents[1] / "data" / "llm_cache"
    return CachedLLM(llm, root)


def _make_provider(costs: CostLog | None = None):
    """STUDIO_LLM_PROVIDER = openrouter | anthropic. Default: anthropic when Anthropic credentials are
    configured, otherwise OpenRouter (the owner's existing account)."""
    p = os.environ.get("STUDIO_LLM_PROVIDER")
    if p is None:
        from pathlib import Path as _P
        has_anthropic = (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
                         or _P.home().joinpath(".config/anthropic").exists())
        p = "anthropic" if has_anthropic else "openrouter"
    if p == "openrouter":
        return OpenRouterLLM(costs)
    if p == "anthropic":
        return ClaudeLLM(costs)
    raise ValueError(f"unknown STUDIO_LLM_PROVIDER {p!r}")
