"""The flywheel: the platform learns from its own judged runs, for $0.

    harvest   every judge verdict on disk -> gold pairs (fixtures/evals/script_gold/)       studio.flywheel.harvest
    rules     craft rules mined from the judges' reasons, each a free check                  studio.flywheel.rules
    mine      each rule's agreement with the judges (pairs) and lift on quoted exit lines    studio.flywheel.mine
    ranker    the free script ranker: kept rules, held-out (leave-one-group-out) accuracy    studio.flywheel.ranker
    experiment  triage prompt variants offline: score candidate outputs before a paid run   studio.flywheel.experiment

    notes_for(script_text) -> list[str]     revision notes from the rules that predict the judges

docs/EVALS.md ("The flywheel") has the numbers and how to rebuild them: python -m studio.flywheel --help.
"""
from __future__ import annotations


def notes_for(script_text: str, limit: int = 6, quotes: int = 2) -> list[str]:
    """Revision notes for a narration script, from the mined rules the frozen ranker keeps (the ones that agree
    with the paid judges on held-out pairs), most decisive first. Each note names the fix and quotes up to `quotes`
    offending lines. Free and deterministic; an empty list means no kept rule fires."""
    from .ranker import load
    from .rules import BY_ID, Doc

    rk = load()
    d = Doc(script_text)
    found = []
    for rid, w in rk.weights.items():
        r = BY_ID[rid]
        hs = r.hits(d)
        if r.bonus:
            if not hs and d.paras:
                found.append((w, f"FLYWHEEL ({rid}): End on the viewer's own stake: the judges reward a last line "
                                 f"that lands on 'you' (your miles, your account), not on the institutions."))
            continue
        if not hs:
            continue
        shown = "; ".join(f"\"{h.text[:110]}\"" for h in hs[:quotes])
        more = f" (+{len(hs) - quotes} more)" if len(hs) > quotes else ""
        found.append((w * (1 + min(len(hs), 5) / 5), f"FLYWHEEL ({rid}): {r.note} e.g. {shown}{more}"))
    found.sort(key=lambda x: -x[0])
    return [n for _, n in found[:limit]]


__all__ = ["notes_for"]
