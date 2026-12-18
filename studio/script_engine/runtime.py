"""Shared plumbing for the script pipeline (angle -> single-author script -> fact-check gate).

- `StageLedger`: every model call's cost, tagged by stage (the agent name's first part), with a cap per stage
  and a cap for the whole run. It persists in <out>/costs.jsonl, so a resumed run counts what was spent before.
- `Checkpoint`: a step's output is saved as JSON under <out>/state/<stage>/<step>.json the moment it exists.
  A rerun (the container restarts) loads it instead of paying again. Delete a file to redo that step.
- `Roles`: which model does which job. Defaults are below; each role can be overridden by an env var
  (STUDIO_PIPELINE_MODEL_<ROLE>, comma-separated for lists) or by a JSON file on the command line.
- Providers are swappable by env var: STUDIO_PIPELINE_LLM = openrouter (default) | anthropic | replay;
  STUDIO_PIPELINE_SEARCH = openrouter (default) | none | replay. STUDIO_PIPELINE_RECORD=1 records every
  response to <out>/cassette/ so tests and reruns can replay a live run for nothing.
- `Search`: web search through a model with a search tool. Answers come back with their citations (URL,
  title, the excerpt the search engine returned), which the fact gate treats as snippets, never as a read page.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Protocol, TypeVar

from pydantic import BaseModel, Field

from .engine import BudgetExceeded

log = logging.getLogger("studio.pipeline")
M = TypeVar("M", bound=BaseModel)

STAGES = ("angle", "script", "factcheck")
# The live acceptance run is capped at $3; these split it the way the ep02 manual run spent.
DEFAULT_CAPS = {"angle": 0.45, "script": 1.85, "factcheck": 0.7}
DEFAULT_TOTAL_CAP = 3.0


# ---------------------------------------------------------------- spend

class StageLedger:
    """CostLog-compatible sink with a cap per stage and per run. Thread-safe; rows persist."""

    def __init__(self, path: Path, caps: dict[str, float] | None = None, total_cap: float = DEFAULT_TOTAL_CAP):
        self.path = Path(path)
        self.caps = dict(DEFAULT_CAPS if caps is None else caps)
        self.total_cap = total_cap
        self.lock = threading.Lock()
        self.rows: list[dict] = []
        if self.path.exists():
            self.rows = [json.loads(x) for x in self.path.read_text().splitlines() if x.strip()]

    @staticmethod
    def stage_of(agent: str) -> str:
        return agent.split(".", 1)[0]

    def log(self, *, agent, provider=None, model=None, unit=None, quantity=None, usd=0.0, video_id=None, **meta):
        row = {"stage": self.stage_of(agent), "agent": agent, "model": model, "usd": round(float(usd or 0), 6),
               "in": meta.get("input_tokens"), "out": meta.get("output_tokens")}
        with self.lock:
            self.rows.append(row)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a") as f:
                f.write(json.dumps(row) + "\n")

    def spent(self, stage: str | None = None) -> float:
        with self.lock:
            return round(sum(r.get("usd", 0.0) for r in self.rows if stage is None or r.get("stage") == stage), 4)

    def remaining(self, stage: str) -> float:
        cap = self.caps.get(stage, self.total_cap)
        return round(min(cap - self.spent(stage), self.total_cap - self.spent()), 4)

    def check(self, agent: str, reserve: float = 0.0) -> None:
        """Refuse a call that would start with less than `reserve` left in its stage or the run."""
        stage = self.stage_of(agent)
        if self.remaining(stage) <= reserve:
            raise BudgetExceeded(f"{agent}: {stage} budget spent (${self.spent(stage):.2f} of "
                                 f"${self.caps.get(stage, self.total_cap):.2f}; run ${self.spent():.2f} of "
                                 f"${self.total_cap:.2f}; this call reserves ${reserve:.2f})")

    def summary(self) -> dict:
        out = {s: {"spent": self.spent(s), "cap": self.caps.get(s)} for s in sorted({*self.caps, *(r["stage"] for r in self.rows)})}
        out["total"] = {"spent": self.spent(), "cap": self.total_cap}
        return out


# ---------------------------------------------------------------- checkpoints

class Checkpoint:
    def __init__(self, out: Path, stage: str):
        self.out = Path(out)
        self.dir = self.out / "state" / stage
        self.dir.mkdir(parents=True, exist_ok=True)

    def path(self, name: str) -> Path:
        return self.dir / f"{name}.json"

    def has(self, name: str) -> bool:
        return self.path(name).exists()

    def step(self, name: str, schema: type[M], fn: Callable[[], M]) -> M:
        f = self.path(name)
        if f.exists():
            try:
                return schema.model_validate_json(f.read_text())
            except Exception:  # a half-written file from a killed run: redo the step
                log.warning("checkpoint %s unreadable; redoing", f)
        r = fn()
        tmp = f.with_suffix(".tmp")
        tmp.write_text(r.model_dump_json(indent=1))
        tmp.replace(f)  # atomic: a restart never sees half a checkpoint
        return r

    def write(self, rel: str, content: str) -> Path:
        p = self.out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content.rstrip() + "\n")
        return p


# ---------------------------------------------------------------- roles and providers

DEFAULT_ROLES: dict[str, Any] = {
    # the one author: the strongest writer available
    "author": "anthropic/claude-opus-5.5",
    # the "competent generic" baseline: a strong model of another family, told to be accurate and standard
    "generic": "openai/gpt-5.5",
    # blind judges: four families, none the author's
    "judges": ["openai/gpt-5.5", "google/gemini-3.1-pro-preview", "x-ai/grok-4.7", "qwen/qwen3.8-max-0902"],
    "rubric": ["openai/gpt-5.5", "google/gemini-3.1-pro-preview"],
    "angle_judges": ["openai/gpt-5.4", "google/gemini-3.1-pro-preview"],
    # research and search (a model with a web-search tool)
    "research": "openai/gpt-5.4",
    "search": "openai/gpt-5.4-mini",
    # fact gate: extraction and evidence judging on another family than the author
    "extract": "openai/gpt-5.4-mini",
    "verify": "google/gemini-3.1-pro-preview",
    "fixer": "anthropic/claude-sonnet-5.5",
    "display": "anthropic/claude-sonnet-5.5",
}


def family(model: str) -> str:
    return model.split("/", 1)[0] if "/" in model else ("anthropic" if model.startswith("claude") else model)


@dataclass
class Roles:
    models: dict[str, Any] = field(default_factory=lambda: json.loads(json.dumps(DEFAULT_ROLES)))

    @classmethod
    def from_env(cls, overrides: dict | None = None) -> "Roles":
        r = cls()
        for k, v in list(r.models.items()):
            env = os.environ.get(f"STUDIO_PIPELINE_MODEL_{k.upper()}")
            if env:
                r.models[k] = [x.strip() for x in env.split(",") if x.strip()] if isinstance(v, list) else env.strip()
        r.models.update(overrides or {})
        return r

    def __getitem__(self, k: str):
        return self.models[k]

    def judges(self, key: str = "judges") -> list[str]:
        """Judges of other families than the author: a model never grades its own family's homework."""
        a = family(self.models["author"])
        js = [m for m in self.models[key] if family(m) != a]
        if len(js) < len(self.models[key]):
            log.warning("dropped judges of the author's family (%s) from %s", a, key)
        return js


def make_llm(ledger: StageLedger, out: Path | None = None):
    """STUDIO_PIPELINE_LLM = openrouter (default) | anthropic | replay[:DIR]. STUDIO_PIPELINE_RECORD=1 wraps
    the provider so every answer is also written to <out>/cassette/."""
    kind = os.environ.get("STUDIO_PIPELINE_LLM", "openrouter")
    if kind.startswith("replay"):
        d = kind.split(":", 1)[1] if ":" in kind else str(Path(out or ".") / "cassette")
        return ReplayLLM(Path(d))
    from .. import llm as L
    inner = L.OpenRouterLLM(costs=ledger) if kind == "openrouter" else L.ClaudeLLM(costs=ledger) \
        if kind == "anthropic" else None
    if inner is None:
        raise ValueError(f"unknown STUDIO_PIPELINE_LLM {kind!r}")
    if os.environ.get("STUDIO_PIPELINE_RECORD") == "1" and out:
        return RecordingLLM(inner, Path(out) / "cassette")
    return inner


def make_search(ledger: StageLedger, roles: Roles, out: Path | None = None, llm=None):
    """STUDIO_PIPELINE_SEARCH = openrouter (default) | none | replay[:DIR]."""
    kind = os.environ.get("STUDIO_PIPELINE_SEARCH", "openrouter")
    if kind == "none":
        return NullSearch()
    if kind.startswith("replay"):
        d = kind.split(":", 1)[1] if ":" in kind else str(Path(out or ".") / "cassette")
        return ReplaySearch(Path(d))
    if kind != "openrouter":
        raise ValueError(f"unknown STUDIO_PIPELINE_SEARCH {kind!r}")
    from .. import llm as L
    s = OpenRouterSearch(L.OpenRouterLLM(costs=ledger), roles["search"])
    if os.environ.get("STUDIO_PIPELINE_RECORD") == "1" and out:
        return RecordingSearch(s, Path(out) / "cassette")
    return s


def cap_tokens(agent: str, n: int) -> None:
    """Per-call output allowance. OpenRouter reserves credit for max_tokens on every in-flight call, so a
    burst of parallel judges with a 16k allowance each can be refused (HTTP 402) on a small balance."""
    from .. import llm as L
    L.AGENT_MAX_TOKENS[agent] = n


def slugify(s: str, n: int = 48) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")
    return s[:n].rstrip("_") or "topic"


# ---------------------------------------------------------------- record / replay

def _safe(agent: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", agent)


class RecordingLLM:
    def __init__(self, inner, root: Path):
        self.inner, self.root = inner, Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def structured(self, *, system, prompt, schema, agent, **kw):
        r = self.inner.structured(system=system, prompt=prompt, schema=schema, agent=agent, **kw)
        h = hashlib.sha256((system + "\0" + prompt).encode()).hexdigest()[:12]
        (self.root / f"llm-{_safe(agent)}.json").write_text(json.dumps(
            {"agent": agent, "model": kw.get("model"), "prompt_sha": h, "response": r.model_dump()}, indent=1))
        return r


class ReplayLLM:
    """Answers each agent from a recorded cassette (no network, no spend)."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.calls: list[str] = []

    def structured(self, *, system, prompt, schema, agent, **kw):
        f = self.root / f"llm-{_safe(agent)}.json"
        if not f.exists():
            raise AssertionError(f"no recorded answer for {agent} in {self.root}")
        self.calls.append(agent)
        return schema.model_validate(json.loads(f.read_text())["response"])


def norm_url(u: str) -> str:
    """Compare URLs the way a reader would: no tracking parameters (search engines append utm_source=...),
    no fragment, no trailing slash, no scheme or www."""
    from urllib.parse import parse_qsl, urlencode, urlsplit
    try:
        p = urlsplit(u.strip())
    except ValueError:
        return u.strip().lower()
    q = urlencode([(k, v) for k, v in parse_qsl(p.query) if not k.lower().startswith(("utm_", "hl"))])
    h = (p.hostname or "").lower().removeprefix("www.")
    return f"{h}{p.path.rstrip('/')}" + (f"?{q}" if q else "")


class Citation(BaseModel):
    url: str
    title: str = ""
    snippet: str = Field("", description="the excerpt the search engine returned; not a read of the page")


class Search(Protocol):
    def ask(self, *, prompt: str, schema: type[M], agent: str, system: str = "", max_results: int = 6,
            effort: str = "low") -> tuple[M | None, list[Citation]]: ...


class NullSearch:
    """No search provider: every question comes back unanswered (stages degrade to UNVERIFIABLE-HERE)."""

    def ask(self, *, prompt, schema, agent, system="", max_results=6, effort="low"):
        return None, []


class OpenRouterSearch:
    """A model with OpenRouter's web plugin. Returns the structured answer and the url_citation annotations
    (URL, title and the engine's excerpt of the page)."""

    def __init__(self, llm, model: str):
        self.llm, self.model = llm, model

    def ask(self, *, prompt, schema, agent, system="", max_results=6, effort="low"):
        from .. import llm as L
        # json_object, not json_schema: with strict structured output the web plugin returns no url_citation
        # annotations (seen live), and the annotations are the evidence. Pydantic still validates the answer.
        sys_ = (system or "You are a careful research assistant. Use web search. Cite only pages the search "
                "returned; never invent a URL.") + L.schema_instructions(schema)
        body = {"model": self.model,
                "messages": [{"role": "system", "content": sys_},
                             {"role": "user", "content": prompt}],
                "max_tokens": L.max_tokens_for(effort, agent), "usage": {"include": True},
                "reasoning": {"effort": effort}, "plugins": [{"id": "web", "max_results": max_results}],
                "response_format": {"type": "json_object"}}
        resp = self.llm._send(body)
        if "error" in resp:
            raise RuntimeError(f"{agent}: OpenRouter error {resp['error']}")
        self.llm._log_cost(resp, agent, None, self.model)
        msg = resp["choices"][0]["message"]
        cites = []
        for a in msg.get("annotations") or []:
            c = a.get("url_citation") or {}
            if c.get("url"):
                cites.append(Citation(url=c["url"], title=c.get("title", ""), snippet=(c.get("content") or "")[:4000]))
        try:
            ans = schema.model_validate(L.decode_free_dicts(L.parse_json(msg.get("content") or ""), schema))
        except Exception as e:  # keep the citations even when the answer is malformed
            log.warning("%s: search answer failed validation: %s", agent, str(e)[:300])
            ans = None
        return ans, cites


class RecordingSearch:
    def __init__(self, inner, root: Path):
        self.inner, self.root = inner, Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def ask(self, *, prompt, schema, agent, **kw):
        ans, cites = self.inner.ask(prompt=prompt, schema=schema, agent=agent, **kw)
        (self.root / f"search-{_safe(agent)}.json").write_text(json.dumps(
            {"agent": agent, "answer": ans.model_dump() if ans else None,
             "citations": [c.model_dump() for c in cites]}, indent=1))
        return ans, cites


class ReplaySearch:
    def __init__(self, root: Path):
        self.root = Path(root)

    def ask(self, *, prompt, schema, agent, **kw):
        f = self.root / f"search-{_safe(agent)}.json"
        if not f.exists():
            return None, []
        d = json.loads(f.read_text())
        return (schema.model_validate(d["answer"]) if d["answer"] else None,
                [Citation.model_validate(c) for c in d["citations"]])


class FakeSearch:
    """Tests: canned (answer, citations) per agent, in order."""

    def __init__(self, responses: dict[str, list[tuple[dict | None, list[dict]]]] | None = None):
        self.responses = {k: list(v) for k, v in (responses or {}).items()}
        self.calls: list[dict] = []

    def ask(self, *, prompt, schema, agent, system="", max_results=6, effort="low"):
        self.calls.append({"agent": agent, "prompt": prompt})
        q = self.responses.get(agent)
        if not q:
            return None, []
        ans, cites = q.pop(0)
        return (schema.model_validate(ans) if ans is not None else None, [Citation.model_validate(c) for c in cites])
