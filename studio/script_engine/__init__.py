"""Script engine.

The DEFAULT path is the script pipeline (docs/SCRIPT_PIPELINE.md): angle.py (stage 1, angle discovery),
author.py (stage 2, the single-author loop with blind A/B against a generic baseline, house lint and rubric
with repair) and studio/factcheck (stage 3). runtime.py holds checkpoints, per-stage spend caps and the
env-swappable providers. `python -m studio.script_engine run --topic T --out DIR`.

The orchestrator's script writer is Story Engine v4 (studio/story/, run.story_v4); `studio run` uses this
package's angle stage and research step, and its single-author loop only with `engine: script_engine`. The v2
committee (engine.py, voice.py) lost its blind tests 0-3 twice and was removed (docs/audit/INTEGRITY_2026-12.md).
"""

