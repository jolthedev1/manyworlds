"""Script engine.

The DEFAULT path is the script pipeline (docs/SCRIPT_PIPELINE.md): angle.py (stage 1, angle discovery),
author.py (stage 2, the single-author loop with blind A/B against a generic baseline, house lint and rubric
with repair) and studio/factcheck (stage 3). runtime.py holds checkpoints, per-stage spend caps and the
env-swappable providers. `python -m studio.script_engine run --topic T --out DIR`.

Below: the v2 committee ("writers' room"), kept behind --committee. It lost its blind tests 0-3 twice.

Script Engine v2: a writers' room for narration people want to finish.

The v1 lab (studio/writing/lab.py) polishes a script whose angle and structure were fixed before it
started, so its output is accurate and average. v2 moves the effort upstream and adds an audience:

1. angles      many readings of the dossier, packaging (title + thumbnail) written first; a rubric
               from two critics of other model families, then a pairwise tournament
2. bible       the story bible: central question, characters with wants, stakes, turns with target
               times, loops, payoff, takeaway, motifs, a visual idea per act, and the runtime the story
               earns (decided here, not by a channel default)
3. draft       one draft from the bible, in marked-up text ([[open:L1]], [[turn:T2]], [[/hook]]...)
4. passes      punch-up passes, one axis each: specificity, voice, rhythm, loops; code diagnostics
               (rhythm, re-hook gaps, loop order, digits, banned phrases) are fed to every pass
5. hook        a cold-open tournament: alternatives to the first ~30 s, voted by the viewer panel
6. panel       4-6 viewer personas on several model families read ~20 s chunks; a predicted
               retention curve; the worst chunks are rewritten; repeat until thresholds or N rounds
7. facts       every factual claim mapped to the dossier; unsupported claims are rewritten and checked
8. display     final.txt (numbers spelled for TTS) + final_display.txt (numerals), same sentences
9. table read  pluggable (studio.script_engine.voice); default is a timing estimate, no spend
10. A/B        blind comparison against a previous script by judges of other model families

Craft rules come from studio/craft/house_craft.yaml when present, with built-in rules as the floor.
See docs/SCRIPT_ENGINE.md.
"""

from .engine import EngineConfig, ScriptEngine  # noqa: F401  (the committee, behind --committee)
