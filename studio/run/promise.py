"""Packaging first, inside `studio run`: the angle stage's chosen angle is researched, packaged and sold before a
word of the script is written, and the winning package's HookContract goes to the story stage.

    package(ctx, out, decision) -> AngleOut   research -> packages -> tournament -> go / no-go -> contract
    given(ctx, out, path)       -> AngleOut   a hook_contract.json / ideation.json from `python -m studio.ideation`

The flow (stages.angle.packaging, default "auto"):

1. research: the story's research step (run.story_v4.research_facts: topic questions, research, coverage) for the
   chosen angle's brief, moved up from the story stage so the packages are paid from the facts the script will be
   written from. `stages.angle.facts` (a FactBase JSON or facts.md) skips it. The FactBase rides on
   AngleOut.research; the story stage reads it instead of researching again (its own `facts` override still wins).
2. packages: the angle stage's own package (its title and thumbnail) plus, when the run can spare it,
   studio.ideation.generate's packages of THIS story (different ways in, not different stories).
3. ranking: studio.ideation.stage.run: hard filters, the offline round robin, and when affordable the model
   tournament (both orders per pair, verdicts in a cassette, so a rerun replays for free).
4. decision: GO -> the winner's HookContract (payoff fact ids are the FactBase's own ids) on AngleOut.hook_contract
   and its title on AngleOut.title. REPACKAGE -> one retry (fresh packages when affordable, else the packages that
   pass every threshold, ranked again). NO_GO, or REPACKAGE twice -> the stage returns BLOCKED with the reasons.

Money: every ideation call goes through the run's ledger as `angle.ideation.<agent>` (the research as
`angle.<agent>`), capped by `packaging_usd` (default $0.30). "auto" pays for generation and the model judge only out
of what the angle stage can spare after the story stage's minimum (run.story_v4.affordable_minimum for the story's
mode, or `story_reserve_usd`); otherwise it ranks offline ($0). Modes: auto | paid (no reserve check) | offline |
off (no packaging: the old angle stage).

Tests inject the model and the research through `LLM_FACTORY` and `RESEARCH_FN`.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Callable

from .contracts import BLOCKED, AngleOut

# ctx -> an llm with .structured(system=, prompt=, schema=, agent=, model=, effort=) (the run's provider by default)
LLM_FACTORY: Callable[..., Any] | None = None
# (ctx, angle) -> Path of a FactBase JSON (run.story_v4.research_facts on a forwarding ledger by default)
RESEARCH_FN: Callable[..., Path] | None = None

GEN_USD = 0.06      # one generation call (measured $0.037 for 12 packages)
JUDGE_USD = 0.12    # the model tournament over up to 8 packages, both orders (measured ~$0.0012 a verdict)
TOP_K = 8


class StageLLM:
    """The run's model under the angle stage's name in the ledger (`angle.<agent>`), refused once the packaging
    spend reaches its cap."""

    def __init__(self, inner, ledger, cap: float):
        self.inner, self.ledger, self.cap = inner, ledger, cap

    def spent(self) -> float:
        rows = getattr(self.ledger, "rows", [])
        return round(sum(r.get("usd", 0.0) for r in rows if str(r.get("agent", "")).startswith("angle.ideation")), 4)

    def structured(self, **kw):
        from ..llm import LLMBudgetExceeded
        agent = "angle." + str(kw.get("agent", "ideation"))
        if self.spent() >= self.cap:
            raise LLMBudgetExceeded(f"{agent}: packaging spent ${self.spent():.2f} of ${self.cap:.2f}")
        if self.ledger is not None and hasattr(self.ledger, "remaining") and self.ledger.remaining("angle") <= 0:
            raise LLMBudgetExceeded(f"{agent}: the angle stage's budget is spent")
        return self.inner.structured(**{**kw, "agent": agent})


def _contract_model():
    from ..schemas.creative import HookContract
    return HookContract


def given(ctx, out: AngleOut, path) -> AngleOut:
    """A contract made outside the run (`python -m studio.ideation run ... --out DIR`): hook_contract.json, or an
    ideation.json whose decision was GO."""
    p = Path(path)
    p = p / "hook_contract.json" if p.is_dir() else p
    d = json.loads(p.read_text())
    if "decision" in d and "candidates" in d:   # an IdeationResult
        if not d.get("contract"):
            return out.model_copy(update={"status": BLOCKED, "reasons": [
                f"packaging: {p.name} is {d['decision'].get('status')}, not GO: "
                + " ".join(d["decision"].get("reasons", []))]})
        d = d["contract"]
    c = _contract_model().model_validate(d)
    return out.model_copy(update={"hook_contract": c.model_dump(), "title": out.title or c.title,
                                  "notes": out.notes + [f"packaging: contract given ({p.name}): '{c.title}'"]})


def story_reserve(ctx) -> float:
    """What the story stage needs at least (its affordable minimum for the story's mode): packaging never eats it."""
    if ctx.overrides.get("story_reserve_usd") is not None:
        return float(ctx.overrides["story_reserve_usd"])
    from ..story.models import MODES, StoryRoles
    from .story_v4 import affordable_minimum
    mode = str(ctx.overrides.get("story_mode") or os.environ.get("STUDIO_STORY_MODE") or "lean")
    return affordable_minimum(MODES[mode], StoryRoles.for_mode(mode))


def plan(ctx) -> dict:
    """Which steps the run can pay for: {"generate": bool, "judge": bool, "why": str}."""
    mode = str(ctx.overrides.get("packaging") or "auto")
    cap = float(ctx.overrides.get("packaging_usd", 0.30))
    if mode == "offline" or cap <= 0:
        return {"generate": False, "judge": False, "why": f"packaging: {mode}, cap ${cap:.2f}: offline ranking ($0)"}
    led = ctx.ledger
    spare = led.remaining("angle") if led is not None else cap
    if mode == "auto":
        spare -= story_reserve(ctx)
    spare = min(spare, cap)
    gen, judge = spare >= GEN_USD, spare >= GEN_USD + JUDGE_USD
    return {"generate": gen, "judge": judge,
            "why": f"packaging {mode}: ${max(spare, 0):.2f} to spare" + (" after the story's minimum" if mode == "auto"
                                                                          else "")
                   + f" -> {'generate + model judge' if judge else 'generate + offline ranking' if gen else 'offline ranking of the angle stage package'}"}


def research(ctx, angle: AngleOut) -> Path:
    if ctx.overrides.get("facts"):
        return Path(ctx.overrides["facts"])
    if RESEARCH_FN is not None:
        return RESEARCH_FN(ctx, angle)
    from ..script_engine.runtime import preflight
    from ..story.models import MODES
    from .story_v4 import _h, engine_ledger, research_facts
    mode = str(ctx.overrides.get("story_mode") or os.environ.get("STUDIO_STORY_MODE") or "lean")
    rdir = ctx.work / "research" / _h(angle.topic, angle.brief)
    rdir.mkdir(parents=True, exist_ok=True)
    rled = engine_ledger(rdir, MODES[mode], ctx.ledger, float(ctx.overrides.get("research_budget_usd", 1.0)),
                         prefix="angle")
    preflight(rdir, rled, skip=bool(ctx.overrides.get("no_preflight")), stage="research")  # PipelineStop: caller
    return research_facts(ctx, angle, rled)


def sayable_facts(path: Path) -> list[tuple[str, str]]:
    """(id, text) of every fact the story may say, in the FactBase's order."""
    from ..story import facts as F
    fs = F.load(path)
    return [(f.id, f.text) for f in fs.facts.values() if not f.banned]


def _llm(ctx):
    if LLM_FACTORY is not None:
        return LLM_FACTORY(ctx)
    from ..script_engine.runtime import make_llm
    return make_llm(ctx.ledger, ctx.work)


def _remap(contract: dict, ids: list[str]) -> dict:
    """The tournament numbers facts F1..Fn by position; the contract carries the FactBase's own ids."""
    out = []
    for i in contract.get("fact_ids") or []:
        m = re.fullmatch(r"[fF]?(\d+)", str(i))
        if m and 0 < int(m.group(1)) <= len(ids):
            out.append(ids[int(m.group(1)) - 1])
    return {**contract, "fact_ids": out}


def _survivors(res) -> list:
    """Packages that would GO if they won: no gate flag, every threshold met."""
    from ..ideation.stage import THRESHOLDS
    return [r.candidate for r in res.ranking
            if not any(f.startswith(("payoff:", "demonetization:")) for f in r.flags)
            and all(r.signals.get(k, 0) >= v for k, v in THRESHOLDS.items())]


def package(ctx, out: AngleOut, decision=None) -> AngleOut:
    """The angle's research, packages, tournament and go / no-go (module doc). Returns the AngleOut with the
    contract, or with status BLOCKED and the reasons."""
    from ..ideation import stage as IS
    from ..ideation.generate import coverage_from_saturation, from_angle_candidates, generate
    from ..ideation.signals import Context
    from ..ideation.tournament import Cassette, LLMJudge
    from ..llm import LLMBudgetExceeded
    from ..script_engine.runtime import PipelineStop
    try:
        fpath = research(ctx, out)
    except PipelineStop as e:
        return out.model_copy(update={"status": e.status, "reasons": [f"packaging research: {r}" for r in e.reasons]})
    facts = sayable_facts(fpath)
    ids, texts = [i for i, _ in facts], [t for _, t in facts]
    research_art = ctx.artifact(fpath) if Path(fpath).resolve().is_relative_to(Path(ctx.run_dir).resolve()) else None
    if research_art is None:   # a facts file outside the run: the run keeps its own copy
        cp = ctx.work / "packaging" / ("facts" + Path(fpath).suffix)
        cp.parent.mkdir(parents=True, exist_ok=True)
        cp.write_bytes(Path(fpath).read_bytes())
        research_art = ctx.artifact(cp)
    p = plan(ctx)
    notes = [p["why"]]
    own = from_angle_candidates([decision.chosen]) if decision is not None else []
    for c in own:
        c.id = "A"
    angle_text = ""
    coverage: list[str] = []
    if decision is not None:
        ch = decision.chosen
        angle_text = (f"{ch.angle}\nProtagonist: {ch.protagonist or ch.person}. Stakes: {ch.consequence}. "
                      f"Documents: {'; '.join(ch.primary_documents)}.")
        coverage = coverage_from_saturation(decision.saturation)
    llm = None
    if p["generate"]:
        llm = StageLLM(_llm(ctx), ctx.ledger, float(ctx.overrides.get("packaging_usd", 0.30)))
    gen_model = str(ctx.overrides.get("packaging_gen_model") or "anthropic/claude-sonnet-5.5")
    judge_model = str(ctx.overrides.get("packaging_judge_model") or "deepseek/deepseek-v4.1-flash-1214")
    work = ctx.work / "packaging"
    work.mkdir(parents=True, exist_ok=True)
    ictx = Context(topic=out.topic, facts=texts, coverage=coverage)

    def fresh(tag: str, avoid: list[str]) -> list:
        """Generated packages, checkpointed by the facts and the angle (a resumed stage never pays twice)."""
        if llm is None:
            return []
        import hashlib
        key = hashlib.sha256(json.dumps([texts, angle_text, avoid, gen_model]).encode()).hexdigest()[:12]
        f = work / f"generated_{tag}_{key}.json"
        if f.exists():
            from ..ideation.schemas import CandidateSet
            return CandidateSet.model_validate_json(f.read_text()).candidates
        a = angle_text + ("\nThese packages already failed; do not repeat them:\n" + "\n".join(avoid) if avoid else "")
        try:
            cs = generate(llm, ictx, n=int(ctx.overrides.get("packaging_n", 12)), model=gen_model, angle=a)
        except (LLMBudgetExceeded, RuntimeError) as e:
            notes.append(f"packaging: generation failed or not affordable ({str(e)[:160]}); the angle's own package "
                         "competes alone")
            return []
        from ..ideation.schemas import CandidateSet
        f.write_text(CandidateSet(candidates=cs).model_dump_json(indent=1))
        return cs

    def rank(cands: list, round_dir: str):
        judge = None
        if p["judge"] and llm is not None and len(cands) > 1:
            judge = LLMJudge(llm, judge_model, cassette=Cassette(work / "cassette_judge.json"), name="paid")
        try:
            return IS.run(out.topic, texts, work / round_dir, judge=judge, cands=cands, coverage=coverage,
                          top_k=TOP_K, ranker="paid" if judge else "offline")
        except LLMBudgetExceeded as e:
            notes.append(f"packaging: the model tournament stopped ({str(e)[:160]}); ranked offline")
            return IS.run(out.topic, texts, work / round_dir, cands=cands, coverage=coverage, ranker="offline")

    cands = own + fresh("r1", [])
    for k, c in enumerate(cands[len(own):], 1):
        c.id = f"P{k}"
    if not cands:
        return out.model_copy(update={"status": BLOCKED, "reasons": [
            "packaging: no package to rank (the angle stage chose nothing and nothing was generated)"],
            "research": research_art, "notes": out.notes + notes})
    res, rdir = rank(cands, "round1"), work / "round1"
    if res.decision.status == "REPACKAGE":
        notes.append("packaging: REPACKAGE: " + " ".join(res.decision.reasons) + " -> one retry")
        failed = [f"- {r.candidate.title} ({'; '.join(r.flags) or 'below a threshold'})" for r in res.ranking[:4]]
        keep = _survivors(res)
        new = fresh("r2", failed)
        for k, c in enumerate(new, 1):
            c.id = f"R{k}"
        pool = keep + new
        if pool:
            res, rdir = rank(pool, "round2"), work / "round2"
        else:
            notes.append("packaging: no package passes every threshold and none could be generated")
    usd = StageLLM(None, ctx.ledger, 0).spent() if ctx.ledger is not None else 0.0
    notes.append(f"packaging: {res.decision.status} by {res.ranker} over {len(res.candidates)} packages, "
                 f"{res.comparisons} comparisons, ${usd:.4f}")
    record = ctx.artifact(rdir / "ideation.json")
    upd: dict = {"research": research_art, "packaging": record, "notes": out.notes + notes}
    if not res.decision.go:
        why = ("research cannot carry any package" if res.decision.status == "NO_GO"
               else "no package passed after one repackaging round")
        if not p["generate"] and len(res.candidates) <= 1:
            # one package ranked offline is not a verdict on the research: nothing else was allowed to compete
            why = (f"only the angle's own package competed ({p['why']}): raise --budget so generation is "
                   "affordable, or set stages.angle.packaging: on to spend packaging_usd before the story's reserve")
        return out.model_copy(update=upd | {"status": BLOCKED, "reasons": [
            f"packaging {res.decision.status}: {why}: " + " ".join(res.decision.reasons),
            "see " + record.path + "; research more, give stages.angle.hook_contract, or set stages.angle.packaging: "
            "off to write without a package"]})
    contract = _contract_model().model_validate(_remap(res.contract, ids)).model_dump()
    (work / "hook_contract.json").write_text(json.dumps(contract, indent=1))
    return out.model_copy(update=upd | {"hook_contract": contract, "title": contract["title"]})

