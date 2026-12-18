"""Story Engine v4: Line Item's script writer (docs/STORY_ENGINE.md).

    python -m studio.story run --facts F.md --verified V.md --fixes X.md --title "..." --protagonist "..." --out DIR
    python -m studio.story qualify            # judges vs the gold set (cached)
    python -m studio.story check SCRIPT       # the hard checks on any script (text or directed_script.json)

Modules, in run order: facts (fact sheet + hard rules), architect (S1 mining, S2 design, carry-through),
judging (pairwise panels, Bradley-Terry, gold-set qualification, the champion gate), writing (S3 moments,
S4 drafting, repairs, S6 punch-up, S10 direction, fact audit), tableread (S5), checks (S7 hard checks),
directed (the one-object-per-sentence output and its adapters), pipeline (StoryEngine), client and models
(OpenRouter with caching, refusal fallback, spend ledger, cassettes; every role env-swappable).
"""
