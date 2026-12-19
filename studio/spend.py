"""Spend approval: no paid call leaves this process unless the owner approved an amount for it.

The rule is one environment variable, read at every paid network call (OpenRouter text and images, Anthropic,
Fish Audio, fal.ai, RunPod):

    STUDIO_SPEND_APPROVED_USD=2.50   this process may spend up to $2.50, across every paid service
    (unset, empty or 0)              nothing is approved: every paid call is refused before it is sent

Budgets (`--budget`, STUDIO_LLM_BUDGET_USD, the stages' caps) only ever narrow what is approved; a default budget
is never an approval. `studio run --approve-spend USD` sets the variable for that one run.

A refusal raises SpendNotApproved, which is an LLMBudgetExceeded: callers that already have a free fallback for a
spent budget (sourcing queries, vision QC, the tournament) take it, and a run stops SPEND_NOT_APPROVED with the
service and the way to approve. Free calls (archive APIs, page fetches, balance checks) are not guarded.

Tests never reach a guarded call: every paid client takes an injected transport, and the guard sits on the real
one only."""
from __future__ import annotations

import os
import threading

ENV = "STUDIO_SPEND_APPROVED_USD"

_lock = threading.Lock()
_spent = {"usd": 0.0}


class SpendNotApproved(RuntimeError):
    """A paid call was refused: no spend is approved for this process, or the approved amount is used up."""


def approved_usd() -> float:
    raw = (os.environ.get(ENV) or "").strip()
    try:
        return max(0.0, float(raw)) if raw else 0.0
    except ValueError:
        return 0.0


def spent_usd() -> float:
    return _spent["usd"]


def record(usd: float) -> None:
    """Count money a paid call actually cost (the providers' own reported cost where they give one)."""
    if usd and usd > 0:
        with _lock:
            _spent["usd"] += float(usd)


def authorize(service: str, est_usd: float = 0.0) -> None:
    """Call before every paid request. Raises SpendNotApproved unless the approved amount covers what has been
    spent plus this request's estimate."""
    ok = approved_usd()
    if ok <= 0:
        raise _refused(f"{service}: no spend is approved for this process (set {ENV}=<dollars>, or pass "
                       "--approve-spend to studio run); nothing was sent")
    if _spent["usd"] + max(0.0, est_usd) > ok + 1e-9:
        raise _refused(f"{service}: the approved ${ok:.2f} is used up (${_spent['usd']:.2f} spent, this call "
                       f"~${est_usd:.2f}); nothing was sent")


def _refused(msg: str) -> Exception:
    # an LLMBudgetExceeded too, so every existing budget fallback and the orchestrator's budget stop apply
    from .llm import SpendRefused
    return SpendRefused(msg)


def reset_for_tests() -> None:
    with _lock:
        _spent["usd"] = 0.0
