"""The ideation stage: topic + research -> many packaged angles -> filter -> pairwise tournament -> go / no-go ->
the hook contract the Story Engine writes to.

    rank(cands, ctx, judge=None)       offline tournament, or offline prefilter + model tournament of the top K
    decide(ranking, ctx)               GO / REPACKAGE / NO_GO with reasons
    run(topic, facts, out, llm=...)    the whole stage; writes ideation.json, ideation.md, hook_contract.json

Rankers: "offline" (code signals; $0), or a model judge over every package the code gates let through (both
orders per pair; round robin up to 12, Swiss above). The final order is the model tournament's Bradley-Terry
strength, then the gated packages in offline order.

Why the model sees every clean package, not the offline top K: on the live salad-oil run the offline ranker agreed
with the model judge on 54% of decisive pairs (Kendall tau -0.06) and its top 6 left out the model's #2 and #4. The
offline signals separate a good package from a broken one (98% on the gold set); they cannot order twelve decent
ones. They gate, seed and break ties; the model ranks.
"""

from __future__ import annotations

import json
from pathlib import Path

from .contract import brief_block, contract_for
from .schemas import CRITERIA, GoDecision, IdeationResult, PackagedAngle, Ranked
from .signals import Context, score, total
from .tournament import HeuristicJudge, Judge, run_tournament

MIN_FACTS = 3
THRESHOLDS = {"payoff": 0.5, "demonetization": 0.75, "novelty": 0.35}


def hard_filter(c: PackagedAngle) -> list[str]:
    """Reasons a package never enters the tournament (shape, not taste)."""
    out = []
    if not c.promise.strip() or not c.title.strip():
        out.append("empty promise or title")
    if len(c.title) > 100:
        out.append(f"title is {len(c.title)} characters")
    if len(c.thumbnail.text.split()) > 5:
        out.append("thumbnail text over five words")
    if c.promise.count(". ") >= 2:
        out.append("promise is more than one sentence")
    return out


def rank(cands: list[PackagedAngle], ctx: Context, judge: Judge | None = None, *, top_k: int = 12,
         rr_max: int = 12, workers: int = 1) -> tuple[list[Ranked], list[dict]]:
    """Offline round robin (or Swiss) over all candidates; with a model judge, a second tournament among the
    offline top K decides their order."""
    h = HeuristicJudge()
    strengths, log = run_tournament(cands, h, ctx, rr_max=max(rr_max, len(cands)))
    sig = {c.id: h.signals(c, ctx) for c in cands}
    order = sorted(range(len(cands)), key=lambda i: (-strengths[i], -total(sig[cands[i].id])))
    ranked = [Ranked(candidate=cands[i], strength=strengths[i], signals=sig[cands[i].id].scores,
                     flags=sig[cands[i].id].gates + sig[cands[i].id].flags) for i in order]
    _tally(ranked, log)
    if judge is None or isinstance(judge, HeuristicJudge) or len(ranked) < 2:
        return ranked, log
    # gated packages (a lie, a demonetization risk) never reach the model: they lose to any clean one anyway
    clean = [r for r in ranked if not _gated(r)]
    top = [r.candidate for r in clean[:top_k]]
    if len(top) < 2:
        return ranked, log
    s2, log2 = run_tournament(top, judge, ctx, rr_max=rr_max, workers=workers)
    head = sorted(range(len(top)), key=lambda i: -s2[i])
    by_id = {r.candidate.id: r for r in ranked}
    new_head = [by_id[top[i].id].model_copy(update={"strength": s2[i]}) for i in head]
    ids = {c.id for c in top}
    out = new_head + [r for r in ranked if r.candidate.id not in ids]
    _tally(new_head, log2, reset=True)
    return out, log + log2


def _gated(r: Ranked) -> bool:
    return any(f.startswith(("payoff:", "demonetization:")) for f in r.flags)


def _tally(ranked: list[Ranked], log: list[dict], reset: bool = False) -> None:
    by = {r.candidate.id: r for r in ranked}
    if reset:
        for r in ranked:
            r.wins, r.games = 0.0, 0
    for g in log:
        if g["a"] in by and g["b"] in by:
            s = {"A": 1.0, "B": 0.0, "tie": 0.5}[g["winner"]]
            by[g["a"]].wins += s
            by[g["b"]].wins += 1 - s
            by[g["a"]].games += 1
            by[g["b"]].games += 1


def decide(ranking: list[Ranked], ctx: Context) -> GoDecision:
    """GO when the winner can be paid from the research, is advertiser-safe and is not a retelling; REPACKAGE when
    the topic is fine but no package is; NO_GO when the research cannot carry any package."""
    if len(ctx.facts) < MIN_FACTS:
        return GoDecision(go=False, status="NO_GO", reasons=[f"research has {len(ctx.facts)} facts (need {MIN_FACTS}+): "
                                                             "research the topic before packaging it"])
    if not ranking:
        return GoDecision(go=False, status="REPACKAGE", reasons=["no package survived the hard filters"])
    best = ranking[0]
    s = best.signals
    gates = [f for f in best.flags if f.startswith(("payoff:", "demonetization:"))]
    fails = gates + [f"{k} {s.get(k, 0):.2f} < {v}" for k, v in THRESHOLDS.items() if s.get(k, 0) < v]
    if fails:
        payable = [r for r in ranking if r.signals.get("payoff", 0) >= THRESHOLDS["payoff"]]
        status = "REPACKAGE" if payable else "NO_GO"
        why = ("another package can be paid from the research: rank again without the failing ones" if payable else
               "no package can be paid from this research: research more or drop the topic")
        return GoDecision(go=False, status=status, reasons=[f"winner {best.candidate.id}: " + "; ".join(fails), why])
    reasons = [f"winner {best.candidate.id} '{best.candidate.title}': " +
               ", ".join(f"{k} {s.get(k, 0):.2f}" for k in CRITERIA)]
    if len(ranking) > 1:
        reasons.append(f"beat {len(ranking) - 1} other package(s); runner-up {ranking[1].candidate.id} "
                       f"'{ranking[1].candidate.title}'")
    return GoDecision(go=True, status="GO", reasons=reasons)


def run(topic: str, facts: list[str], out: Path, *, llm=None, judge: Judge | None = None, n: int = 12,
        cands: list[PackagedAngle] | None = None, gen_model: str | None = None, past_titles=(), coverage=(),
        top_k: int = 12, ranker: str | None = None, workers: int = 1) -> IdeationResult:
    from .generate import generate
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    ctx = Context(topic=topic, facts=list(facts), past_titles=list(past_titles), coverage=list(coverage))
    notes = []
    if cands is None:
        if llm is None:
            raise ValueError("no candidates and no model to generate them")
        cands = generate(llm, ctx, n=n, model=gen_model)
        notes.append(f"generated {len(cands)} packages")
    rejected = {c.id: why for c in cands if (why := hard_filter(c))}
    pool = [c for c in cands if c.id not in rejected]
    ranking, log = rank(pool, ctx, judge, top_k=top_k, workers=workers)
    dec = decide(ranking, ctx)
    name = ranker or (getattr(judge, "name", None) or "offline")
    contract = None
    if dec.go:
        best = ranking[0].candidate
        must_not = [f for f in ranking[0].flags if f.startswith("claims the research does not make")]
        contract = contract_for(best, ctx.facts, source=f"ideation/{name}", must_not_imply=must_not).model_dump()
    res = IdeationResult(topic=topic, ranker=name, candidates=cands, ranking=ranking, rejected=rejected,
                         decision=dec, contract=contract, comparisons=len(log), notes=notes)
    (out / "ideation.json").write_text(res.model_dump_json(indent=1))
    (out / "tournament.json").write_text(json.dumps(log, indent=1))
    if contract:
        (out / "hook_contract.json").write_text(json.dumps(contract, indent=1))
    (out / "ideation.md").write_text(md(res, ctx))
    return res


def md(r: IdeationResult, ctx: Context) -> str:
    from ..schemas.creative import HookContract
    L = [f"# Ideation: {r.topic}", "", f"**Decision: {r.decision.status}.** " + " ".join(r.decision.reasons), "",
         f"Ranker: {r.ranker}. {len(r.candidates)} packages, {len(r.rejected)} rejected by the hard filters, "
         f"{r.comparisons} pairwise comparisons.", ""]
    if r.contract:
        L += ["## Hook contract (what the Story Engine must pay off)", "", "```",
              brief_block(HookContract.model_validate(r.contract)), "```", ""]
    L += ["## Ranking", "", "| # | id | title | thumbnail | " + " | ".join(c[:5] for c in CRITERIA) + " | W/G |",
          "|---|---|---|---|" + "---|" * len(CRITERIA) + "---|"]
    for k, x in enumerate(r.ranking, 1):
        c = x.candidate
        L.append(f"| {k} | {c.id} | {c.title} | {c.thumbnail.image} / **{c.thumbnail.text}** | "
                 + " | ".join(f"{x.signals.get(cr, 0):.2f}" for cr in CRITERIA) + f" | {x.wins:g}/{x.games} |")
    L += ["", "## Packages", ""]
    for x in r.ranking:
        c = x.candidate
        L += [f"**{c.id}. {c.title}**", f"- Promise: {c.promise}", f"- Thumbnail: {c.thumbnail.image}"
              + (f" | text: {c.thumbnail.text}" if c.thumbnail.text else ""), f"- Why click: {c.click_reason}",
              f"- Protagonist: {c.protagonist or '-'}; facts: {', '.join(c.fact_ids) or '-'}"]
        if x.flags:
            L.append("- Flags: " + "; ".join(x.flags))
        L.append("")
    if r.rejected:
        L += ["## Rejected by the hard filters", ""] + [f"- {k}: {'; '.join(v)}" for k, v in r.rejected.items()]
    if ctx.facts:
        L += ["", "## Research the packages were paid from", ""] + [f"F{i + 1}. {f}" for i, f in enumerate(ctx.facts)]
    return "\n".join(L) + "\n"
