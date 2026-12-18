# Story Engine v4.1

Line Item's script writer. It replaces the committee engine, the script lab and the single-author draft/A-B loop as
the default way a script is written. Spec: docs/audit/SCRIPT_AUDIT.md. Quality bar: docs/audit/ep02_rewrite_first90s.md.
Code: `studio/story/`. Tests: `tests/test_story_engine.py`.

**v4.1 in one paragraph.** One strong author with a rich brief writes the whole script in one voice, and revises
the whole script from critics' notes. Tournaments only CHOOSE the moments that decide retention (hook, cold open,
and in full mode the midpoint and the ending); the author adapts the winners. Critics (hard checks in code, a fact
audit, a qualified judge reading against the champion, and in full mode a simulated audience) write NOTES and never
touch prose. After every pass a deterministic "do no harm" check (`harm.py`) rejects a pass that regresses. The
only prose change after the author's last pass is the fact patcher, which may cut or substitute the fact sheet's own
wording, never add a hedge. The script ships only if it beats the current champion with qualified judges.

**Why v4.1.** The first live v4 run lost to the champion 0 of 8 (section "First live acceptance run" below). It
repeated the committee's mistake: five writers across seven sequences, and four stages that edited prose by many
hands (sentence repairs, window rewrites, punch-up, an audit that hedged), each leaving a damaged line. The audit's
single-author rewrite of the same open beat the champion's open 8 of 8.

## Stages

| # | Stage (ledger name) | What happens | Model | Gate |
|---|---|---|---|---|
| 0 | research | the fact sheet must hold 2+ usable facts naming the angle's protagonist | (code) | **carry-through**: else back to the angle stage, before any spend |
| 1 | material.rules | facts_verified.md + script_fixes.md + do-not-say become hard rules with regexes (code drops broken or over-broad regexes) | gpt-6.1-terra | |
| 2 | material.mine | story mining: scenes, voices in the record, odd exact details, documents, faces, ironies, clocks, the **strangest true detail** | gpt-6.1-terra | **carry-through**: 2+ scenes/voices/details for the protagonist |
| 3 | qualify | every judge reads the gold set in both orders; qualified at >=80% accuracy and >=85% order-consistency; weight = log-odds of accuracy; cached per (judge, gold hash) | 5 judges | only qualified judges vote in the final gate |
| 4 | architect | designs under different entry points (lean: 1, full: 2): logline, dramatic question, title promise, thesis, cast, sequences with value charges and BUT/THEREFORE links, **the scenes each sequence opens in (time, place, person, action, from the mined scenes or fact ids)**, reveals, loops, set pieces, spine, retention map, embargo, midpoint, ending, series hook. Code validates (`architect.problems`, which now requires named scenes), the architect repairs twice at most, then round robin | full: Fable 5.2; lean: Opus 5.5 | **carry-through** |
| 5 | moments | hooks from 3 writers x N lenses (verbalized sampling) -> code filter -> Swiss; the author expands the top two into cold opens -> round robin. Full mode also: midpoint and ending passages -> tournaments. The winners go into the brief; the hook paragraph is locked verbatim | Fable + Qwen 4 Max + Kimi K3.1 Pro (hooks only) | |
| 6 | draft | **money for two whole revision passes must be in the revision cap before the draft is paid for** (`reserve_revisions`). Then ONE call: the author writes the whole script, every sentence self-labelled, from the **author brief** (`author.brief`, written to `author_brief.md`): the design, the scene each sequence opens in, the curiosity map (questions, reveals, embargo, retention map), the locked hook, the winning cold open / midpoint / ending to adapt, the craft examples and the style exemplar, the rules code will check. The brief is part of the cached prefix of every author call | Fable 5.2 (Opus 5.5 on a refusal) | **carry-through**; harm check (first-draft problems become notes) |
| 7 | revise | per pass (lean 2, full 3): critics write notes -> the author rewrites the whole script -> `restore_hook` -> `harm.check` against the previous pass. Notes: MUST FIX (hard checks, including the scene-share note naming the exposition paragraph to convert; fact-audit findings, with "snippet-only stated as settled" findings grouped into one cut-or-reduce note; why the last pass was rejected), SHOULD FIX (the judge's first exit and reasons; full mode: the table read's worst windows), KEEP (the judge's preferences, the readers' best lines). A rejected pass is retried on the same notes | critics: gpt-6.2-sol (audit), qualified judges, the table-read panel; author: Fable | `harm.check` |
| 8 | direct | full: the director adds display, visual, audio, delivery per sentence (cannot change the VO); lean: code direction (`autodirect`) | Sonnet 5.5 / code | |
| 9 | factcheck | `studio.factcheck` FactGate on the final narration (`factcheck/`); its fixes go in through `fact_patch`: a cut as is; a substitution only if it adds no hedge and every added word is wording the fact sheet uses, else the sentence is cut. Edits are located by text (`map_back`). A harm regression from the patch is reported as a hard problem | terra / gemini-4-hydrogen / sonnet | **carry-through** |
| 10 | judge | **final gate**: qualified judges not of the writer's or the champion's family read both orders until 8 verdicts exist; pass = 6 of 8 (ties count against the new script). On LOCKED the champion registry points at the new script | qualified judges | |

**Do no harm (`harm.py`).** A pass is rejected if, compared with the previous pass, it adds a duplicated sentence
(six words or more), a dangling reference (the script opens on a pronoun or conjunction; an elliptical line such as
"The pass is not." lost the sentence it leans on), changes the locked hook (code restores it first), goes over the
hedge budget (or above the previous count), moves the word count further outside the range, adds hard-check
problems, or lifts a six-word run from the craft examples or style exemplar (spoken numbers and the fact sheet's own
wording are exempt). Problems the previous pass already had are standing notes, not rejections.

**Budget flow.** When a stage finishes, its unspent money rolls into the revision cap (`StoryEngine.roll`: material,
qualify, architect, moments, draft, table read). Qualification is usually cached, so its cap nearly always rolls.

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
| scenes | >=30% of runtime in scene (a failure names the longest exposition paragraphs to convert); <=90 s of consecutive exposition naming nobody; every sequence the design stages in a scene opens in scene |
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

| Role | Lean (default) | Full |
|---|---|---|
| lead: the ONE author (cold opens, the draft, every revision pass) | anthropic/claude-fable-5.2, falling back to claude-opus-5.5 on a refusal | same |
| architect | claude-opus-5.5 (one design) | claude-fable-5.2 (two designs) |
| diversity (hooks only) | qwen/qwen4-max, moonshotai/kimi-k3.1-pro | same |
| miner, auditor, director | gpt-6.1-terra, gpt-6.2-sol, (code direction) | gpt-6.1-terra, gpt-6.2-sol, claude-sonnet-5.5 |
| budget | **$6.40**: material .08, qualify .25, architect .8, moments .35, draft 1.3, critic .45, revise 2.54, factcheck .42, judge .18. Shape: 1 design, 4 hooks per writer, 2 cold opens, no midpoint/ending tournaments, 2 revision passes, no table read | **$10.50**: material .1, qualify .45, architect 1.4, moments 1.5, draft 1.3, tableread .45, critic .25, revise 3.75, direct .35, factcheck .6, judge .35. Shape: 2 designs, 6 hooks per writer, 4 opens, 4 midpoints, 6 endings, 3 revision passes, 4 personas x 3 families |

One whole-script author pass is estimated at ~$0.51 with Fable (`models.pass_estimate`: ~10k output tokens, ~14k
uncached input; the brief is cached). The revision cap alone covers two passes in both modes, before anything rolls
into it. Lean is the default (CLI, adapter, `StoryEngine`) until a live run shows the extra stages help.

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
| `author_brief.md` | the brief the one author writes from (design, scenes, curiosity map, winning moments, craft examples) |
| `revision_log.md`, `revision_notes_p<N>.md` | each pass: accepted or rejected (and why), hard count, words, hedges, what the author says it did; the notes it was given |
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
# a script, end to end (lean is the default; --mode full --auto-lean drops to lean if credit is short)
PYTHONPATH=. python -m studio.story run --mode lean \
  --facts examples/ep02_aairpass/script_lab/facts.md \
  --verified examples/ep02_aairpass/script_lab/facts_verified.md \
  --fixes examples/ep02_aairpass/script_lab/script_fixes.md \
  --title "The Man Who Bought Forever" --protagonist "Steven Rothstein" \
  --brief examples/ep02_aairpass/story_v4/brief.txt --series "The Fine Print" \
  --story-id ep02_aairpass --champion examples/ep02_aairpass/script_lab/final.txt \
  --words 1600-2200 --out examples/ep02_aairpass/story_v41   # a FRESH dir: v4's designs name no scenes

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

## Protected lines, flow and hedges

The locked hook paragraph's sentences are `protected`: if the author changes them, code restores the paragraph and
the harm check judges the result. Only the fact patch may change them: a fact beats a tournament. The fact audit's prompt has a FLOW rule and
a HEDGE rule. Attribution hedges ("reportedly", "by his account", "allegedly", "is said to") count against the
honesty budget of 2. An audit suggestion that hedges is never passed to the author: the note says cut.

**The hedge trap, found by the v4.1 dry run.** On ep02 the fact audit flags fifteen sentences as stating a
snippet-only or secondary fact as settled. The fact sheet's status rules ask for attribution, which is how v4's audit
filled the script with "reportedly". v4.1 tells the author to cut the claim or reduce it to the verified facts. The
real fix is upstream: more PRIMARY sources (court documents, filings). Here the proxy refuses justia, latimes and
sec.gov, so ep02's research cannot reach them.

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

## v4.1 dry run on ep02 (recorded answers, $0)

`examples/ep02_aairpass/story_v41_dryrun/` (no live spend; credit is reserved for the coordinator's acceptance run):
- The v4 run's recordings drive v4.1 through rules, material, requalification on the new gold hash (110 recorded
  answers), the designs and every tournament. Then v4.1 rolls the unspent money into revision, reserves two passes,
  writes `author_brief.md` and stops at `draft.author`, the first call with no recording.
- `sample_notes_pass1.md`: the notes the author would get on the v4 script. They come from the recorded critics (hard
  checks, the fact audit, the table read, the eight final-gate verdicts).
- `dryrun.md`: the harm check would have rejected v4's map-back bug (the duplicated prime-rate sentence). The fact
  patcher on the recorded gate edits makes two substitutions and one cut, with no duplicate.

For the live acceptance, use a fresh output directory: v4's designs predate named scenes.

## Deviations from the spec, and why

- **Active-loop cap of 4 instead of a cap on all open loops** (see above).
- **Two architectures in full mode, not three.** A Fable design costs $0.4-0.9; the third design's money buys more
  repair, which the live run showed was the starved stage.
- **The author labels its own sentences; a cheaper director adds the direction** (full mode; code direction in lean).
  The director cannot change the VO (code checks it), and code fills any visual gap.
- **Qualification on a stratified 11-pair subset by default.** The full set is a flag away, and the result is cached.
  The ep02 rewrite gold pair is now fact-safe (`degrade.fact_safe` removes the invented boarding-pass refusal), which
  changes the gold hash: the next live run requalifies once (~$0.30, inside the qualify cap).
- **One judge per pair in the tournaments.** Each pair is still read in both orders, weighted by judge accuracy.
- **Removed in v4.1:** per-sequence drafting with diversity variants, sentence-edit repair loops, table-read window
  rewrites, punch-up, and the audit that applied its own fixes. Their code is deleted, not parked.

## Dead script systems (to delete once v4.1 has a locked episode; NOT deleted yet)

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
