# Script Engine v2: the writers' room (REMOVED)

> **Removed in 2026-12** (docs/audit/INTEGRITY_2026-12.md): `studio/script_engine/engine.py` and `voice.py` are
> gone and `--committee` stops with a message. The orchestrator writes with Story Engine v4 (docs/STORY_ENGINE.md).
> This page is kept as the record of what was tried.

> **Not the default any more.** This committee lost its blind tests 0–3 twice against the single-author process
> used by hand for ep01 v3 and ep02. The default script path is now the pipeline in
> [SCRIPT_PIPELINE.md](SCRIPT_PIPELINE.md) (angle discovery → single-author loop with blind A/B against a generic
> baseline → fact-check gate). The room below still runs with
> `python -m studio.script_engine script --committee --dossier D --out DIR`.

`studio/script_engine/` turns a research dossier into narration people finish. The v1 lab
(`studio/writing/lab.py`) polishes a script after its angle and structure are already fixed. Its output is
accurate and average: "basic and cookie cutter" was the owner's verdict on ep01. v2 moves the effort
upstream, to the angle, the story and the people in it. It then adds an audience that gets bored and a
house linter that blocks machine cadence.

```
dossier ─► 1 angles ─► 2 story bible ─► 3 draft ─► 4 punch-up ×4 ─► 5 cold-open tournament
        ─► 6 bored-viewer panel ⟲ rewrite worst chunks ─► 7 house lint (hard gate) ─► 8 fact gate ⟲ fix
        ─► 9 final.txt + final_display.txt ─► 10 table read (pluggable) ─► 11 blind A/B vs the old script
```

## Run it

```
PYTHONPATH=. python -m studio.script_engine script --committee \
  --dossier examples/ep01_airline_bank/script_lab_v2/dossier.md \
  --out     examples/ep01_airline_bank/script_lab_v2 \
  --old     examples/ep01_airline_bank/script_lab/final.txt \
  --config  examples/ep01_airline_bank/script_lab_v2/run_config.json
```

- **Calls.** All model calls go through `studio.llm.OpenRouterLLM`; the network proxy injects the key.
- **Resuming.** Every stage writes `<out>/state/NN_stage.json`. A rerun loads it instead of paying again.
  To redo a stage, delete its file and the files after it.
- **Spend.** Every call's cost goes to `<out>/costs.jsonl`. `--budget` or `budget_usd` in the config is a
  hard cap: the engine raises `BudgetExceeded` before the call that would go over it.
- **`run_config.json`** holds the episode-specific inputs:
  - `prior`: the angle a previous script took;
  - `topic`;
  - `market`: the saturation check, i.e. what already exists on YouTube;
  - `visual_brief`: the spine diagram the treatment wants;
  - `budget_usd`;
  - `models` overrides;
  - `pass_effort`, `writer_effort`, `panel_rounds`, `hook_options`, `n_angles`, `max_rewrites`.
- **Cost.** On ep01 the expensive calls were the writer's whole-script calls. Each costs about $0.4–1.0
  with ~35–55k input tokens: the dossier with filing excerpts, the full house craft and the bible.
  The panel, tournament and judges together cost well under a dollar. To save money:
  - lower `pass_effort`;
  - trim the dossier's verbatim appendix;
  - cut panel rounds.

  Long writer calls get a 48–64k output allowance (`engine._LONG`). At 32k, a 12-angle pitch was cut off
  after 24k tokens of reasoning.
- **The dossier** is any text. The ep01 one is built by `examples/ep01_airline_bank/script_lab_v2/make_dossier.py`
  from these parts:
  - the fact base;
  - the claim-by-claim fact check in `script_lab/review.md`;
  - editorial notes, including NEEDS SOURCE items;
  - verbatim filing excerpts.

  A `# PART 2` heading marks the verbatim appendix. Polishing passes get the dossier without it, which
  halves their token cost.

## The stages

| # | Stage | Model (default) | What it does |
|---|---|---|---|
| 1 | Angles | writer: `anthropic/claude-opus-5.5` | Writes 12 angles from the dossier, packaging first (title, then thumbnail). Lenses are varied on purpose. Each angle states its saturation: what already exists, and why this is not it. |
| | Rubric | `openai/gpt-5.4` + `google/gemini-3.1-pro-preview` | Scores every angle 1–10 on surprise, stakes, central question, visualisability, takeaway, packaging, supportable, **freshness** (×1.4) and **people** (×1.1). The weights are in `ScriptEngine.WEIGHTS`. |
| | Tournament | `google/gemini-3.8-flash` + `openai/gpt-5.4-mini` | The top 6 play a round robin. Each pair is judged twice, once in each order. Points are weighted by margin. |
| 2 | Story bible | writer | Holds: the central question; characters (person, institution, market, rule or the viewer), each with a want; stakes; 4–7 turns with target times; loops; payoff; takeaway; motifs; acts, each with a visual idea; **the spine** (one diagram, a token per actor, a state per act); facts to feature or cut; and **the runtime the story earns**, with its reasoning. |
| 3 | Draft | writer | Written from the bible, in marked-up text (below). |
| 4 | Punch-up | writer | Four passes, one axis each: **specificity** (scenes, quotes from the paper, numbers made tangible), **voice** (the narrator as a person, dry wit, no cliché), **rhythm** (for the ear) and **loops** (architecture against the bible). Each pass sees the code diagnostics. |
| 5 | Cold open | writer + panel | Four alternative first-30-second openings through different lenses. The personas hear all of them plus the current one, in shuffled order. Score = 0.6 × keep-watching + 0.4 × Borda rank. |
| 6 | Panel | personas over `claude-sonnet-5.5`, `gemini-3.8-flash`, `gpt-5.4-mini` | Each persona hears ~20 s chunks in order and scores curiosity, clarity, boredom, p(leave), a click-away flag, the reason and an exit code. The results are aggregated into a hazard per chunk and a predicted retention curve. An editor scores the house `critic_rubric` (`gpt-5.4`). Failing chunks are rewritten by the writer, and the panel reruns, up to 3 scorings. The best-scoring version is kept. |
| 7 | House lint | `studio.craft.lint()` + writer | **A hard gate.** Banned phrases and banned patterns (contrastive negation, "Not X. Not Y.", "then" chains, announced lists...) are fixed sentence by sentence, at most 2 rounds. Rhythm targets are advisory. |
| 8 | Fact gate | `claude-opus-5.5` | Every factual claim gets a status: supported / derived / inference / unsupported / contradicted, with a dossier quote. Unsupported and contradicted claims are rewritten and checked again. The lint runs again after any fixes. |
| 9 | Output | `claude-sonnet-5.5` | `final.txt`: spoken, numbers in words, no digits or symbols (checked). `final_display.txt`: numerals, same sentences. Parity is asserted with the splitter `make.py` uses. A sentence that fails the word-match check falls back to its spoken text. |
| 10 | Table read | none by default | `voice.EstimateReader` times the script from words per minute. Pass any `TableReader`, e.g. `CallableReader(synthesize)` around the TTS provider, to hear it. The engine never spends on TTS by itself. |
| 11 | Blind A/B | `gpt-5.5`, `gemini-3.1-pro-preview`, `grok-4.7` | Three judges from three families, none of them the writer. Each sees "script 1 / script 2" in a seeded random order. Each judges five criteria plus overall, and estimates retention for both. |

**Why these models.** The writer is the strongest writer available. Every judge is from another family, so
the writer never grades its own homework. Persona reads and the pairwise tournament are many small
judgements, so they run on cheap models from three families, which also spreads their biases. Override any
role with `models` in the config.

## Markup

Writers use it; the viewer never hears it. `text.spoken()` strips it.

```
# ACT 2: The cage            act heading
[[open:L1]] … [[close:L1]]   a loop. L1 is the central question: it opens in the cold open and closes last
[[turn:T3]]                  a turn from the bible lands here
[[/hook]]                    the end of the cold open (~30 s)
{{the 8-K, highlighted}}     a picture cue for the treatment
```

`final_marked.txt` keeps the markup for the visual treatment: picture cues, turn times and the spine states
in `story_bible.md`.

## Measured in code (`text.diagnose`)

These checks run after every stage. Each punch-up pass is shown the results.
- words and runtime at the house pace;
- sentence-length mean and spread, and the longest sentence;
- digits or symbols in spoken text;
- banned phrases;
- "Not X. Not Y." repeats;
- back-to-back questions;
- runs of fragments;
- the same opener three times;
- paragraphs ending on a one-word button;
- three figures within ~10 s;
- loop order (the central loop is exempt and must close last), at most two side loops open at once, and
  loops never closed;
- a missing or late `[[/hook]]`;
- the re-hook clock: a gap longer than `reveal_cadence.max_gap_between_turns_s` with no turn, open or close;
- every `studio.craft.lint()` problem.

## Craft rules

`craft.load_craft()` reads `studio/craft/house_craft.yaml`. The file comes from the study of top channels in
`docs/research/HOUSE_CRAFT.md`.
- It renders the whole file into writer and critic prompts. Nothing is truncated. Banned patterns appear as
  ids and reasons; their regexes stay in code.
- It takes these values from the file:
  - `narration_wpm`;
  - `banned_phrases`;
  - `personas`;
  - `reveal_cadence.max_gap_between_turns_s`;
  - `critic_rubric` (`exit_reason_codes` and `dimensions`).
- It uses `studio.craft.lint()` and `rubric_total()` as gates.
- Without the file, the built-in rules in `craft.py` apply. A short list of non-negotiables always applies:
  - dossier facts only;
  - the do-not-say list;
  - numbers in words;
  - no clichés.

## Honest limits

- **The panel is simulated.** Predicted retention is a model's guess. Use the curve's *shape* to find weak
  chunks, not its level. Calibrate it once real YouTube Studio retention exists, by comparing predicted exits
  with real drops per chunk.
- **The A/B judges are models too.** They are cross-family and blind to order, but they are not an
  audience.
- **The fact gate checks against the dossier, not the world.** A wrong dossier gives a confidently wrong
  script. NEEDS SOURCE items belong in the dossier's do-not-say list until they are sourced.
- **Monetisation.** The narrator is a storyteller reading documents, never an advisor, which is in the
  system prompt and the house guardrails. Formats vary per episode (house `monetization_guardrails`), so the
  engine is a room, not a template.

## Tests

`tests/test_script_engine.py` covers:
- markup, chunking round-trips, diagnostics and loop rules;
- the house YAML reaching prompts, lint and rubric;
- the budget ledger;
- sentence replacement across markup;
- the readers;
- a full end-to-end run on a scripted fake model: every stage, the tournament, the hook swap, the panel
  rewrite, fact fixes, display parity, A/B mapping and resume without new calls.
