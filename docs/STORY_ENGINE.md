# Story Engine v4

Line Item's script writer. It replaces the committee engine, the script lab and the single-author draft/A-B loop as
the default way a script is written. Spec: docs/audit/SCRIPT_AUDIT.md. Quality bar: docs/audit/ep02_rewrite_first90s.md.
Code: `studio/story/`. Tests: `tests/test_story_engine.py`.

The idea in one paragraph: a strong model asked for a script writes the average script. So v4 designs the story before
anyone writes a line, then makes candidates compete at the moments that decide retention (hook, cold open, midpoint,
ending, each sequence, the worst 15-second windows). It measures what code can measure (the question ledger,
causality, plants, specificity, number fog, presence, scenes, honesty, template distance, visual coverage, facts) as
hard checks. Taste is left to pairwise judges who first proved on a gold set that they can tell good from bad. The
script ships only if it beats the current champion.

## Stages

| # | Stage (ledger name) | What happens | Model (full) | Gate |
|---|---|---|---|---|
| 0 | research | the fact sheet must hold 2+ usable facts naming the angle's protagonist | (code) | **carry-through**: else back to the angle stage, before any spend |
| 1 | material.rules | facts_verified.md + script_fixes.md + do-not-say become hard rules with regexes (code drops broken or over-broad regexes) | gpt-6.1-terra | |
| 2 | material.mine | S1 story mining: scenes, voices in the record, odd exact details, documents, faces, ironies, clocks, the **strangest true detail**; four STORM-style perspectives ask the questions | gpt-6.1-terra | items citing no known fact or a banned fact are dropped; **carry-through**: 2+ scenes/voices/details for the protagonist |
| 3 | qualify | every judge reads the gold set in both orders; qualified at >=80% accuracy and >=85% order-consistency; weight = log-odds of accuracy; cached per (judge, gold hash) | 5 judges | only qualified judges vote in the final gate |
| 4 | architect | S2: N designs under different entry points (protagonist, antagonist, document, object). Each has a logline, dramatic question, title promise and terms, thesis, cast (want/need/pressure; the antagonist's best argument), sequences with value charges and BUT/THEREFORE links, a but/therefore chain, reveals (suspense/surprise, anchor word, plant/payoff), loops (open/re-arm/close), set pieces, spine states, one metaphor family, gags, a retention map, the embargo list, midpoint, false resolution, ending image and series hook. Code validates (`architect.problems`), the lead repairs twice at most, then round-robin pairwise | Fable 5.2 (repairs: Opus 5.5) | **carry-through**: the design's protagonist is the angle's |
| 5 | moments | S3: hooks from 3 writers x N lenses with verbalized sampling (probabilities; at least three under 0.10) -> code filter (embargo, digits, fact rules, signature moves; topic words match inflections) -> Swiss. The lead expands the top 2 hooks into cold opens (S4 format, labelled) -> code filter (4+ loops opened, <=1 closed, promise paid in 20 s) -> round robin. Midpoints and endings: N versions across kinds -> tournament | Fable + Qwen 4 Max + Kimi K3.1 Pro | the winning open is LOCKED into Q1 |
| 6 | draft | S4: sequence by sequence, each sentence self-labelled (`+L3 ~L3 -L3 P:R2 R:R2`, fact ids, spine state + firing word, scene flag), each paragraph BUT/THEREFORE. The prompt carries the script so far, the live question ledger, the embargo still in force, and the tournament-picked midpoint or ending where they land. Full mode adds a variant from a diversity writer; variants with 3+ more hard problems in their own span are dropped, the rest judged pairwise in context | Fable (+ Qwen/Kimi) | **carry-through**: 6+ mentions, named in the first eighth |
| 7 | repair | S7 hard checks -> the lead makes the smallest sentence edits; a round is kept only if the hard-problem count falls | Fable | |
| 8 | tableread | S5: personas x model families hear 15-second windows one at a time in one conversation (no lookahead) and answer ordinal p_continue 1-5, an exit code, what they are waiting for, what lost them. Probes at 3:00, 6:00 and the end measure whether the central question is still held. The worst windows get 3 rewrites each; a rewrite must keep the stretch's open/close/plant/pay events exactly and must not worsen hard checks, then it is judged pairwise against the original in context | deepseek-v4.1-flash, gpt-6.1-terra, gemini-3.1-flash-lite | |
| 9 | punch | S6: up to 12 targeted edits (specific, rhythm, buttons, callbacks, AI tells); protected best lines from the table read; rejected if checks worsen or runtime grows; then judged pairwise against the unpunched script | Fable | |
| 10 | direct | S10: per sentence display twin, role, visual engine and what, on-screen text, doc quote, spine change on a spoken word, builds, music/SFX, delivery (pace, stress, pauses). The VO is fixed by code. `autodirect` then fixes coverage deterministically: a visual for every sentence, figures on screen, builds on >8 s holds and >12 s identical runs, the author's spine cue bound to its word, quoted words as doc quotes | Sonnet 5.5 | |
| 11 | audit | another family reads every sentence against the fact sheet and the hard rules (contradicted wordings, invented scene details such as the boarding-pass refusal, quotes shown as verbatim that the sheet only paraphrases, advice, credentials); fixes are applied as sentence edits | gpt-6.2-sol | |
| 12 | factcheck | `studio.factcheck` FactGate on the final narration (own subdir, `factcheck/`); its fixes are mapped back onto the directed script by **text** (each edit's `spoken_before` is located as a run of our sentences nearest the gate's index; the gate's own splitter differs from ours, so raw indices drift); a last code-only repair pass runs | terra / gemini-4-hydrogen / sonnet | **carry-through** again |
| 13 | judge | **final gate**: every qualified judge not of the writer's or the champion's family reads both orders until 8 verdicts exist; pass = 6 of 8 for the new script (ties count against it). On LOCKED the champion registry (`studio/story/gold/champions.json`) points at the new script | qualified judges | |

The run ends with one status: LOCKED (all hard checks pass, fact gate locked, champion beaten), BLOCKED (only the fact
gate's unreachable sources stand in the way), NEEDS_REPAIR, or BUDGET_EXHAUSTED. Every step is checkpointed under
`<out>/state/story/`, so a restarted container resumes for free. Every model answer is also recorded as a cassette
(`<out>/cassette/<agent>.json`), so `STUDIO_STORY_LLM=replay` reruns a whole run with no network and no spend.

## Hard checks (`studio/story/checks.py`)

These are code checks with no model calls. Each failure names the sentence and the time. The thresholds are first
values, to be recalibrated against real retention curves.

| Check | Rule |
|---|---|
| loops | a question opens by 10 s; never 20 s with nothing open; a new or re-armed question every 60 s; the central question not closed before 85%; every loop closes (the series hook excepted); non-micro loops are not closed within 10 s; **at most 4 ACTIVE loops** (opened or re-armed in the last 120 s); a loop held open past 180 s is re-armed at least every 180 s |
| causality | every paragraph after the first links BUT or THEREFORE (one MEANWHILE allowed); sequence links match the design; <=10% of paragraphs open on chronology ("Then", "In nineteen...") |
| plants | every suspense reveal is planted (anchor word said) before its payoff paragraph; a reveal paid after 50% has its anchor said earlier |
| embargo | nothing on the "must not reveal before minute N" list is said early (topic words match inflections: "fraud" catches "fraudulent") |
| promise | the title promise's terms are said in the first 20 s |
| specificity | concrete tokens >=11 per 100 words overall and >=9 in every 150-word window; abstraction <=1.5 per 100. Calibration: ep02 final 16.3 / min window 15.7; ep01 v3 15.6 / 14.4; the pipeline's generic script 9.1 / 6.2 |
| numbers | <=3 spoken figures per 52 words (20 s); <=1 per sentence unless it is a comparison; every headline figure (a million or more) gets a body within two sentences (advice); years are not figures |
| protagonist | named or unambiguously referred to (a pronoun right after the name) in every 90 s window; one declared away-sequence of <=120 s is excused; every sequence names a person |
| scenes | >=30% of runtime in scene; <=90 s of consecutive exposition naming nobody |
| honesty | <=2 hedges; never a paragraph of hedging; no sequence in the last 20% ending on a hedge |
| narration | no narrated fact-checking ("one source says", "secondhand"); no narrator credentials ("I've seen", "in my years"); no advice ("you should") |
| template | no signature move from `corpus.yaml` (catches "Now sit in X's chair", "If you have miles", "the record I've seen", "give the airline its argument", "the price is what you pay"...); no 5-gram shared with a DIFFERENT story's script (outside names; a same-story past version is exempt); no restated past thesis or ending; the structure fingerprint (open, midpoint, ending, stake) differs from the previous episode's in >=2 of 4 |
| visual | (directed) every sentence has an engine; >8 s shots have builds; nothing identical for >12 s; every spoken figure is on screen; quoted words have a doc quote with a source; spine changes fire on a word that is said and reach planned states |
| lint | the house lint (`studio.craft.lint`): banned phrases and patterns are hard, rhythm is advice |
| form | the runtime is within the format band; no digits or symbols in the VO; the display twin is aligned |
| facts | known fact ids only; no banned facts (UNVERIFIED, do-not-say); no forbidden wording from the compiled rules or the quoted do-not-say phrases; every figure and quote cites a fact |

`python -m studio.story check final.txt --story-id ep02_aairpass --facts ... --verified ...` runs them on any script.
Plain text has no author labels, so loops, causality, plants, scene share and citation are reported as n/a. On the
ep02 champion the checks find exactly what the audit found: "I've seen", the hedge paragraph, "If you have miles",
"the one you probably hold", "give the airline its argument", "the price is what you pay", the number fog at
4:05, and the ending that echoes ep01's.

**House rule changed.** `house_craft.yaml` `reveal_cadence.open_loops_max: 2` is replaced by `active_loops_max: 4`,
`active_loop_window_s: 120` and `rearm_open_loop_every_s: 180`. A cap of 2 on all open loops forbids nesting (a micro
question inside a sequence question inside the central one), which every strong open uses: the audit's rewrite holds
six by 90 s. What loses viewers is too many questions being worked at once, and that is what the active cap
limits. `narration_wpm` is now 155, the narrator's measured pace, and every sentence is timed at it.

## Judging (`studio/story/judging.py`)

- **Pairwise only.** No judge gives an absolute number anywhere in v4. Every pair is read in both orders.
  A judge never sees a pair with its own family's text on either side. Rankings come from weighted Bradley-Terry
  (MM algorithm, with a small prior) with Fisher standard errors. Swiss rounds stop early when the leader's lower
  bound clears the runner-up's upper bound.
- **The gold set** (`degrade.py` + `gold_set()`) has 27 pairs:
  - auto-degraded twins of strong passages (the audit's rewrite open, ep01 v3's open, ep02's investigation), one per
    failure mode: flattened, hype, info dump, spoiled loop, number fog, protagonist removed, template tics,
    and-then chronology;
  - history pairs from git (ep01 v3 vs v1, ep02 final vs its generic draft, the audit rewrite vs ep02's open);
  - any `gold/owner_pairs.jsonl` (the owner's own labels) and `gold/retention_pairs.jsonl` (pairs whose winner is
    known from YouTube retention data). Each line is `{"id","good","bad","mode"}`. These are the hooks for owner
    taste and real data: drop lines in, and the next run requalifies, because the gold hash changes.
- **Qualification** uses a stratified subset of 11 pairs by default: every failure mode once, rotating the seed
  passage, plus all history, owner and retention pairs. `--full-gold` uses all 27. The cache lives in
  `studio/story/gold/judge_qualification.json`.
- **Judges**:
  - judges: gpt-6.2-sol, gemini-4-hydrogen, qwen4-max, kimi-k3.1-pro, claude-sonnet-5.5;
  - panel: deepseek-v4.1-flash, gpt-6.1-terra, gemini-3.1-flash-lite.

  Every slug was checked against `GET /api/v1/models` on 2026-12-18. The old `runtime.DEFAULT_ROLES` judge list
  (gpt-5.5, gemini-3.1-pro-preview, grok-4.7, qwen3.8-max) is stale. It is still used by the legacy
  `script_engine` and was not edited, because another agent has pending edits in runtime.py; update it when that
  file is free.
- **The final gate** pits the new script against the CURRENT CHAMPION from `gold/champions.json` (default:
  `--champion`). It needs 6 of 8, and a tie counts against the new script.

## Models, cost and caching (`models.py`, `client.py`)

| Role | Full | Lean |
|---|---|---|
| lead (architect, opens, sequences, repairs, punch-up) | anthropic/claude-fable-5.2, falling back to claude-opus-5.5 on a refusal | claude-opus-5.5, falling back to sonnet-5.5 |
| diversity (hooks, sequence variants) | qwen/qwen4-max, moonshotai/kimi-k3.1-pro | same (hooks only) |
| miner, auditor, director | gpt-6.1-terra, gpt-6.2-sol, claude-sonnet-5.5 | same |
| budget | $8.00 total; per stage: material .1, qualify .45, architect 1.45, moments 2.0, draft 1.3, repair .9, tableread .5, direct .35, factcheck .6, judge .3. Shape: 2 designs, 6 hooks per writer, 4 opens, 4 midpoints, 6 endings, 2 variants per sequence, 4 personas x 3 families, 4 repair windows, 3 Swiss rounds, 1 judge per pair | $3.50 total; material .12, architect .35, moments .5, draft .72, repair .2, tableread .2, direct .25, qualify .45, judge .25, factcheck .45 |

Notes:
- Every role can be swapped: `STUDIO_STORY_MODEL_<ROLE>=slug` (comma-separated for lists), or `--models file.json`.
- Caching: the fact sheet, story material and architecture (~13k tokens) are a stable prefix. For Anthropic models
  the system prompt and the prefix carry `cache_control` breakpoints, and a Fable cache read costs $0.20/M instead
  of $8/M. Other providers cache the prefix automatically because it is sent first.
- Schemas whose strict grammar is too big for a provider are sent in JSON mode with the schema in the prompt, and
  validated in code. Anthropic refused Architecture's grammar with a 400.
- A refusal is retried once on the fallback model.
- Every call reserves its worst case first (max_tokens x output price x 0.5, at least the call's floor), so a single
  long answer cannot overrun a stage cap. The first live run showed why: one Fable design wrote 18k tokens ($0.94).
- The spend ledger is `runtime.StageLedger`, with per-stage and total caps. The credit preflight runs before
  anything is paid; with `--auto-lean`, a run whose credit is short for full mode drops to lean mode and says so.

## Output (`<out>/`)

| File | What |
|---|---|
| `directed_script.json` | **the directed script**, `story.directed/1`: one object per sentence. Fields: id, t_start/t_end, vo, display, beat, sequence, role, link, loop events (with the question), reveal events, fact ids, scene, spine cue + word, visual (engine, what, on_screen, doc_quote, spine change on a word, builds, metaphor, cutaway), audio (music, sfx, duck), delivery (pace, stress, pauses, note). The header carries the logline, thesis, metaphor family, spine states, characters, loops, reveals and the embargo |
| `shooting_script.md` | the same as a table for people |
| `final.txt`, `final_display.txt` | spoken and display twins, the format studio.factcheck and the old tools read |
| `tts.txt`, `opening_90s.txt`, `opening_90s_tts.txt` | TTS-ready narration (`<break time="0.6s"/>`, `*stress*`, `[slow]`) and the 90-second opening excerpt |
| `architecture.json`, `architecture.md` | the winning design, its unresolved code notes, and the losing designs |
| `tournament_log.json`, `tournament_log.md` | every tournament: candidates, Bradley-Terry strengths with standard errors, vote counts |
| `table_read.json`, `table_read.md`, `table_read_heatmap.svg` | readers x windows (ordinal), exit codes, central-question recall |
| `check_report.md`, `check_report.json` | the hard-check report |
| `judge_qualification.md` | per judge: accuracy, consistency, weight, and per-mode results |
| `final_gate.json`, `final_gate.md` | the champion match, verdict by verdict |
| `fact_gate.json`, `factcheck/` | the fact gate's report, claims, lock and network log |
| `run_log.md`, `spend.json`, `costs.jsonl`, `STATUS.md`, `status.json` | what happened and what it cost |

**Downstream.** `directed.to_voice_directed()` adapts the v4 script to `studio.schemas.voice.DirectedScript`, one
section per sequence and one line per sentence. Every v4 field rides along in new optional line fields (schema
1.1: sentence_id, display, fact_ids, role, visual, audio, loops). `studio/schemas/migrations.py` has the 1.0 -> 1.1
step, and `schemas/directed_script.schema.json` has been re-exported. Old readers ignore the new fields.

## CLI

```bash
# a script, end to end (full mode; drop to lean if credit is short)
PYTHONPATH=. python -m studio.story run --mode full --auto-lean \
  --facts examples/ep02_aairpass/script_lab/facts.md \
  --verified examples/ep02_aairpass/script_lab/facts_verified.md \
  --fixes examples/ep02_aairpass/script_lab/script_fixes.md \
  --title "The Man Who Bought Forever" --protagonist "Steven Rothstein" \
  --brief examples/ep02_aairpass/story_v4/brief.txt --series "The Fine Print" \
  --story-id ep02_aairpass --champion examples/ep02_aairpass/script_lab/final.txt \
  --words 1600-2200 --out examples/ep02_aairpass/story_v4

PYTHONPATH=. python -m studio.story qualify [--full-gold] [--requalify]   # judges vs the gold set
PYTHONPATH=. python -m studio.story check SCRIPT [--architecture A.json --facts F.md --verified V.md]
STUDIO_STORY_LLM=replay PYTHONPATH=. python -m studio.story run ... --no-preflight     # rerun from cassettes, free
```

In the platform, `studio.make.make()` passes `script_engine` (env `STUDIO_SCRIPT_ENGINE`, default `story`) to
`writers_room.run(engine=...)`. With `story`, the room keeps ideation, packaging and research; then
`studio.story.adapter.write_for_room` runs v4 on the dossier, with contested claims as CONFLICT and the packaging
title and promise as the title promise. It writes `videos/<id>/directed_script.json` (schema 1.1) for the back end,
and the full v4 artifacts go to `videos/<id>/story_v4/`. `writers_room.run` itself still defaults to `legacy`, so
its own callers and tests are unchanged.

## Protected lines and flow

The locked hook paragraph's sentences are `protected`: every repair loop, window rewrite and punch-up skips an edit
that touches them. The audit prompt has a FLOW rule (a fix that breaks a neighbour's pronoun, contrast or callback
must also fix that neighbour) and a HEDGE rule (the hedge budget and the current count; fix by cutting, never by
saying "reportedly" aloud). Attribution hedges ("reportedly", "by his account", "allegedly", "is said to") count
against the honesty budget of 2.

## First live acceptance run (ep02 AAirpass, full mode): FAILED

`examples/ep02_aairpass/story_v4/`, title "The Man Who Bought Forever", protagonist Steven Rothstein. Spend $7.51 of
$8 (shared credit about $3.90 left after it). Status NEEDS_REPAIR.

- Qualified judges: gpt-6.2-sol, gemini-4-hydrogen, qwen4-max, sonnet-5.5. Kimi K3.1 Pro did not qualify.
- Tournaments worked: the protagonist design beat the document design; Fable's "quiet line" hook (stated p=0.05)
  won; its cold open won with BT 2.45. Diversity writers won 5 of 7 sequences (Qwen 4, Kimi 1; Fable 2), which mixes voices.
- Table read (12 readers): sag at 1:21-3:30, the interest-rate explainer (ordinal 3.1-3.5, NUMBER_FOG/DOUBT); peak
  at the document reveal, 8:13-8:44 (4.3-4.6).
- Hard checks: 8 fail (5 loops active at 6:40; L8 opened twice; a 22 s gap with nothing open; a plant missing its
  anchor; number fog at 6:15; the protagonist absent for 92 s; 16% scene share against a 30% floor; 5 hedges).
- Fact gate BLOCKED: 5 on-screen quotes could not be read at their primary source (latimes, justia, triblive and sec.gov
  are refused by the proxy here) and one quote is contradicted ("Chapter Eleven", the filing says "Chapter 11").
- Final gate: the champion (script_lab/final.txt) won 8 of 8. The judges name attribution hedging, a lecture that
  restates the hook, a duplicated sentence (a map-back bug, now fixed; the verdicts predate the fix) and fewer
  scenes than the champion, which has the ninety-three cents and Bag Rothstein.

What broke, in order of cost: budget calibration (repair used its whole cap in round one, so window repair,
punch-up and the post repair never ran); edit stages damaging text (a repair split the hook, the audit orphaned
"The pass is not.", the gate map-back duplicated a sentence; all three are fixed in code and tested); the audit
adding hedges (now counted and forbidden in its prompt); and low scene share, which no stage is responsible for
raising. Cassettes and checkpoints for this run stay on disk, not in git.

## Deviations from the spec, and why

- **Active-loop cap of 4 instead of a cap on all open loops** (see above).
- **Two architectures in full mode, not three.** A Fable design costs $0.4-0.9; the third design's money buys more
  repair, which the live run showed was the starved stage.
- **The author labels its own sentences; a cheaper director adds the direction.** Asking the lead model to also emit
  visuals and delivery for every sentence doubles its output tokens at $40/M. The director cannot change the VO
  (code checks it), and code fills any visual gap.
- **Qualification on a stratified 11-pair subset by default.** All 27 pairs x 2 orders x 5 judges cost about as much
  as the whole draft stage. The subset still covers every failure mode and all the history pairs. The full set is a
  flag away, and the result is cached.
- **One judge per pair in full mode** (two in the spec draft). Each pair is still read in both orders, and
  tournaments are weighted by judge accuracy. This keeps hooks, opens, midpoints, endings, sequences, windows and
  punch-up inside the moments and repair caps.
- **Punch-up is accepted only if it beats the unpunched script pairwise**, not just if the checks pass.

## Dead script systems (to delete once v4 has a locked episode; NOT deleted yet)

1. `studio/script_engine/engine.py`, the committee (ScriptEngine, EngineConfig, Ledger). It is off the default path
   and reachable only via `script_engine script --committee`. It still exports `BudgetExceeded` for old imports,
   which now live in `script_engine/errors.py`; `angle.py` still imports it from `.engine`, so switch that import
   first (another agent had pending edits in angle.py).
2. `studio/writing/lab.py` (write, revise, OPEN_LENSES, the panel and the retention pass) and, in
   `studio/agents/creative.py`, `outline`, `edit_review`, `fact_check` (the room's) and `direct_voice`. These are the
   room's `legacy` path; delete them when `writers_room.run` defaults to `story`.
3. `studio/script_engine/author.py`, the single-author draft -> A/B core (`draft`, `ab`, its rubric). Keep its
   `FactBase`/`facts_md`, which `studio.factcheck` reads.
4. `examples/ep02_aairpass/script_lab/*.py` (ab.py, rubric.py, open_test.py, make_generic.py), the one-off lab scripts
   that v4's judging and tournaments replace.

## Calibration (what to do with real data)

- `tableread.calibrate(ordinal_means, retention)` fits an isotonic map from the readers' 1-5 to a YouTube retention
  curve. Until then the heatmap is ordinal, and no percentage is ever claimed.
- Every published episode's audience-retention pairs (window A held better than window B) go into
  `gold/retention_pairs.jsonl`. Judges then requalify on real outcomes, and the check thresholds above should be refit
  on the same episodes.
