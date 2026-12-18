"""Quality regression checks: every change is scored against frozen test sets, and a change that makes things worse
fails like a broken test. docs/EVALS.md is the guide.

    python -m studio.evals                          tier 0, every suite (free, deterministic; exit 1 on a regression)
    python -m studio.evals --suite plan --verbose   one suite, every metric
    python -m studio.evals --update-baseline        accept the current numbers (prints the diff first)
    python -m studio.evals report --last 10         metrics against the baseline and the last runs
    python -m studio.evals --tier 1 --max-usd 0.50 --candidate new_script.json    pairwise gate vs the champion

Suites: script (studio.evals.script), plan (studio.evals.plan), diagram (studio.evals.diagram), sourcing
(studio.evals.sourcing). Tier 1 (model judges, opt-in, budgeted, replayed from the cache): studio.evals.tier1.
"""

SUITES = ("script", "plan", "diagram", "sourcing", "ideation")
