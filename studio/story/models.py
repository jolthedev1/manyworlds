"""Who writes, who judges, who reads, and how much each stage may spend.

Every role is swappable by env var: STUDIO_STORY_MODEL_<ROLE> (comma-separated for list roles), e.g.
    STUDIO_STORY_MODEL_LEAD=anthropic/claude-opus-5.5
    STUDIO_STORY_MODEL_JUDGES=openai/gpt-6.2-sol,google/gemini-4-hydrogen
or a JSON file passed as --models. Slugs were checked against GET https://openrouter.ai/api/v1/models on
2026-12-18 (SCRIPT_AUDIT.md section 4.6). Re-run judge qualification (python -m studio.story qualify) whenever a
judge slug changes: a judge only votes once it has passed the gold set.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any

FULL_ROLES: dict[str, Any] = {
    # the one author: architect, cold opens, sequences, repairs, punch-up
    "lead": "anthropic/claude-fable-5.2",
    "lead_fallback": "anthropic/claude-opus-5.5",  # on refusal (Fable refused 58/400 fiction prompts on a benchmark)
    # candidate diversity at the moments that decide retention (hooks, sequence variants)
    "diversity": ["qwen/qwen4-max", "moonshotai/kimi-k3.1-pro"],
    # pairwise preference judges; each must qualify on the gold set before it votes. A judge never sees its own
    # family's text, so the Anthropic judge only votes on pairs with no Anthropic-written side.
    "judges": ["openai/gpt-6.2-sol", "google/gemini-4-hydrogen", "qwen/qwen4-max", "moonshotai/kimi-k3.1-pro",
               "anthropic/claude-sonnet-5.5"],
    # the table read: cheap readers of several families (personas x families)
    "panel": ["deepseek/deepseek-v4.1-flash-1214", "openai/gpt-6.1-terra", "google/gemini-3.1-flash-lite"],
    # story mining, hard-rule compiling and the fact-discipline audit: another family than the author
    "miner": "openai/gpt-6.1-terra",
    "auditor": "openai/gpt-6.2-sol",
    # the direction pass (display twin, visual, audio, delivery per sentence)
    "director": "anthropic/claude-sonnet-5.5",
    # the fact gate (studio.factcheck), which keeps its own role names
    "fc_extract": "openai/gpt-6.1-terra",
    "fc_verify": "google/gemini-4-hydrogen",
    "fc_fixer": "anthropic/claude-sonnet-5.5",
    "fc_search": "openai/gpt-6.1-terra",
}

LEAN_OVERRIDES: dict[str, Any] = {
    "lead": "anthropic/claude-opus-5.5",
    "lead_fallback": "anthropic/claude-sonnet-5.5",
    "panel": ["deepseek/deepseek-v4.1-flash-1214", "openai/gpt-6.1-terra"],
}


# Output price per million tokens (OpenRouter, 2026-12-18): the client reserves half of a call's worst case
# (max_tokens at this price) before starting it, so a stage cap is never overshot by a whole expensive call.
OUT_PRICE = {"anthropic/claude-fable-5.2": 40.0, "anthropic/claude-opus-5.5": 20.0, "anthropic/claude-sonnet-5.5": 10.0,
             "openai/gpt-6.2-sol": 10.0, "google/gemini-4-hydrogen": 7.5, "qwen/qwen4-max": 4.28,
             "moonshotai/kimi-k3.1-pro": 8.1, "openai/gpt-6.1-terra": 5.0, "deepseek/deepseek-v4.1-flash-1214": 0.46,
             "google/gemini-3.1-flash-lite": 1.5}


def worst_case_reserve(model: str, max_tokens: int, floor: float = 0.0) -> float:
    return max(floor, round(max_tokens * OUT_PRICE.get(model, 10.0) / 1e6 * 0.5, 4))


@dataclass
class Mode:
    name: str
    total: float
    caps: dict[str, float]
    architectures: int
    hooks_per_writer: int
    hook_writers: int  # 1 = lead only; 3 = lead + both diversity writers
    cold_opens: int
    midpoints: int
    endings: int
    seq_variants: int  # 1 = lead only; 2 = lead + a diversity writer, the panel picks
    personas: int
    panel_families: int
    repair_windows: int
    punch_up: bool
    swiss_rounds: int
    judges_per_pair: int


MODES = {
    # ~$8, calibrated on the first live run (ep02): a Fable design costs $0.5-0.95 (12-18k output tokens with its
    # reasoning), so two designs, not three; a new ~28k cached prefix costs ~$0.28 to write, then ~3% per read.
    # Prices on 2026-12-18 (per M tokens in/out): Fable 8/40 (cache read 0.20), Opus 4/20, Sonnet 2/10,
    # gpt-6.2-sol 2/10, gemini-4-hydrogen 1.5/7.5, qwen4-max 1.43/4.28, kimi-k3.1-pro 0.21/8.1. The cached prefix
    # (facts + material + design, ~13k tokens) is what makes ~40 lead calls affordable.
    "full": Mode("full", 8.0, {"material": 0.1, "qualify": 0.45, "architect": 1.45, "moments": 2.0, "draft": 1.3,
                               "repair": 0.9, "tableread": 0.5, "direct": 0.35, "factcheck": 0.6, "judge": 0.3},
                 architectures=2, hooks_per_writer=6, hook_writers=3, cold_opens=4, midpoints=4, endings=6,
                 seq_variants=2, personas=4, panel_families=3, repair_windows=4, punch_up=True, swiss_rounds=3,
                 judges_per_pair=1),
    # ~$3.5: Opus lead, one architecture, 12 hooks, a smaller table read, no sequence variants
    "lean": Mode("lean", 3.5, {"material": 0.12, "architect": 0.35, "moments": 0.5, "draft": 0.72, "repair": 0.2,
                               "tableread": 0.2, "direct": 0.25, "qualify": 0.45, "judge": 0.25, "factcheck": 0.45},
                 architectures=1, hooks_per_writer=4, hook_writers=3, cold_opens=2, midpoints=2, endings=4,
                 seq_variants=1, personas=3, panel_families=2, repair_windows=2, punch_up=False, swiss_rounds=3,
                 judges_per_pair=1),
}


def family(model: str) -> str:
    return model.split("/", 1)[0] if "/" in model else model


@dataclass
class StoryRoles:
    models: dict[str, Any] = field(default_factory=lambda: json.loads(json.dumps(FULL_ROLES)))

    @classmethod
    def for_mode(cls, mode: str = "full", overrides: dict | None = None) -> "StoryRoles":
        r = cls()
        if mode == "lean":
            r.models.update(json.loads(json.dumps(LEAN_OVERRIDES)))
        for k, v in list(r.models.items()):
            env = os.environ.get(f"STUDIO_STORY_MODEL_{k.upper()}")
            if env:
                r.models[k] = [x.strip() for x in env.split(",") if x.strip()] if isinstance(v, list) else env.strip()
        r.models.update(overrides or {})
        return r

    def __getitem__(self, k: str):
        return self.models[k]

    def writers(self, n: int) -> list[str]:
        return ([self.models["lead"]] + list(self.models["diversity"]))[:max(1, n)]

    def judges_for(self, *families: str, pool: list[str] | None = None) -> list[str]:
        """Judges of none of the given families (a judge never grades its own family's text)."""
        fams = {f for f in families if f}
        return [m for m in (pool if pool is not None else self.models["judges"]) if family(m) not in fams]

    def factcheck_roles(self):
        """The fact gate's Roles, with this engine's models."""
        from ..script_engine.runtime import Roles
        return Roles.from_env({"author": self.models["lead"], "extract": self.models["fc_extract"],
                               "verify": self.models["fc_verify"], "fixer": self.models["fc_fixer"],
                               "search": self.models["fc_search"], "display": self.models["director"]})
