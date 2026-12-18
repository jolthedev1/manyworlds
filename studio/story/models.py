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
    # the ONE author: cold opens, the whole draft, every revision pass (one voice from first word to last)
    "lead": "anthropic/claude-fable-5.2",
    "lead_fallback": "anthropic/claude-opus-5.5",  # on refusal (Fable refused 58/400 fiction prompts on a benchmark)
    # the story designs (the author's brief, not its prose)
    "architect": "anthropic/claude-fable-5.2",
    # candidate diversity for hooks only: the author adapts the winner in its own voice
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
    # the author stays Fable (one strong author is the point); the single design is Opus's, at half the price
    "architect": "anthropic/claude-opus-5.5",
    "panel": ["deepseek/deepseek-v4.1-flash-1214", "openai/gpt-6.1-terra"],
}


# Output price per million tokens (OpenRouter, 2026-12-18): the client reserves half of a call's worst case
# (max_tokens at this price) before starting it, so a stage cap is never overshot by a whole expensive call.
OUT_PRICE = {"anthropic/claude-fable-5.2": 40.0, "anthropic/claude-opus-5.5": 20.0, "anthropic/claude-sonnet-5.5": 10.0,
             "openai/gpt-6.2-sol": 10.0, "google/gemini-4-hydrogen": 7.5, "qwen/qwen4-max": 4.28,
             "moonshotai/kimi-k3.1-pro": 8.1, "openai/gpt-6.1-terra": 5.0, "deepseek/deepseek-v4.1-flash-1214": 0.46,
             "google/gemini-3.1-flash-lite": 1.5}


IN_PRICE = {"anthropic/claude-fable-5.2": 8.0, "anthropic/claude-opus-5.5": 4.0, "anthropic/claude-sonnet-5.5": 2.0}


def worst_case_reserve(model: str, max_tokens: int, floor: float = 0.0) -> float:
    return max(floor, round(max_tokens * OUT_PRICE.get(model, 10.0) / 1e6 * 0.5, 4))


AUTHOR_MAX_TOKENS = 40000  # a whole labelled script is ~10-12k output tokens; Fable's always-on reasoning took the
# whole of an 18k cap on the first live lean draft (36k input) and returned nothing, so the cap leaves room for both


def pass_estimate(model: str) -> float:
    """What one whole-script author pass costs, measured on the first live lean run: ~36k input tokens (the brief,
    the current script and the notes) and ~24k output tokens (reasoning plus the ~11k-token labelled script).
    Fable: about $1.25."""
    return round(24000 * OUT_PRICE.get(model, 10.0) / 1e6 + 36000 * IN_PRICE.get(model, 2.0) / 1e6, 3)


@dataclass
class Mode:
    name: str
    total: float
    caps: dict[str, float]
    architectures: int
    hooks_per_writer: int
    hook_writers: int  # 1 = lead only; 3 = lead + both diversity writers
    cold_opens: int
    midpoints: int  # 0 = no midpoint tournament (the author writes it from the design)
    endings: int
    revisions: int  # whole-script author passes after the first draft (at least 2 are reserved before drafting)
    tableread: bool  # the simulated audience as a critic (notes only)
    personas: int
    panel_families: int
    director: bool  # False: code direction only (autodirect)
    critic_reads: int  # judge reads of the script against the champion per pass (notes only; both orders = 2)
    swiss_rounds: int
    judges_per_pair: int
    # splice passes on the finished script (open and ending): versions per writer (0 = no passes). Each version
    # rests on one concrete image; a pairwise round robin IN CONTEXT, with the incumbent as a candidate, picks
    # it; the champion's own paragraph is the bar (a version is spliced in only if it does better against the
    # champion's than the paragraph as it stands does)
    splice_per_writer: int = 1

    def __post_init__(self):
        assert self.revisions >= 2, "at least two revision passes"
        assert round(sum(self.caps.values()), 2) <= self.total + 1e-9, "stage caps must fit inside the total"


MODES = {
    # ~$6 (measured: a whole-script Fable pass is ~$1.25), the DEFAULT until evidence says the extra stages help: one design (Opus), a hook and cold-open
    # tournament, one Fable draft of the whole script, two whole-script Fable revision passes from critics' notes
    # (hard checks, the fact audit, one qualified judge against the champion), the fact gate, the final gate.
    # Unspent stage money rolls into revision (StoryEngine.roll); qualification is usually cached, so most of its
    # cap rolls too.
    "lean": Mode("lean", 6.4, {"material": 0.08, "qualify": 0.25, "architect": 0.8, "moments": 0.35, "draft": 1.3,
                               "critic": 0.45, "revise": 2.54, "factcheck": 0.42, "judge": 0.18},
                 architectures=1, hooks_per_writer=4, hook_writers=3, cold_opens=2, midpoints=0, endings=0,
                 revisions=2, tableread=False, personas=0, panel_families=0, director=False, critic_reads=2,
                 swiss_rounds=3, judges_per_pair=1),
    # ~$8: two designs (Fable), wider hook/open tournaments plus midpoint and ending tournaments, the table read as
    # a critic, three revision passes, the direction pass. Calibrated on the first live run (a Fable design costs
    # $0.5-0.95; the fact gate ~$0.66; the final gate ~$0.16).
    "full": Mode("full", 10.5, {"material": 0.1, "qualify": 0.45, "architect": 1.4, "moments": 1.5, "draft": 1.3,
                               "tableread": 0.45, "critic": 0.25, "revise": 3.75, "direct": 0.35, "factcheck": 0.6,
                               "judge": 0.35},
                 architectures=2, hooks_per_writer=6, hook_writers=3, cold_opens=4, midpoints=4, endings=6,
                 revisions=3, tableread=True, personas=4, panel_families=3, director=True, critic_reads=2,
                 swiss_rounds=3, judges_per_pair=1, splice_per_writer=2),
}

# stages whose unspent money rolls into revision once they are done
ROLL_FROM = ("material", "qualify", "architect", "moments", "draft", "tableread")


def family(model: str) -> str:
    return model.split("/", 1)[0] if "/" in model else model


@dataclass
class StoryRoles:
    models: dict[str, Any] = field(default_factory=lambda: json.loads(json.dumps(FULL_ROLES)))

    @classmethod
    def for_mode(cls, mode: str = "lean", overrides: dict | None = None) -> "StoryRoles":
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
