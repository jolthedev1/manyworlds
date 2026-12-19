# Quality regression checks (studio/evals)

We used to judge "better" by eye after each change. Now every change is scored against frozen test sets, so a change
that makes the output worse fails like a broken test.

```
PYTHONPATH=. python -m studio.evals                       # tier 0: every suite, ~20 s, $0; exit 1 on a regression
PYTHONPATH=. python -m studio.evals --suite plan -v       # one suite, every metric
PYTHONPATH=. python -m studio.evals --update-baseline     # accept the current numbers (prints the diff)
PYTHONPATH=. python -m studio.evals report --last 10      # metrics against the baseline and the last 10 runs
PYTHONPATH=. pytest -m evals                              # the harness's own tests, incl. the tier-0 gate
```

CI runs `PYTHONPATH=. python -m studio.evals --no-history`. The same gate runs inside the default `pytest` as
`tests/test_evals.py::test_tier0_matches_the_committed_baselines`.

## Suites (tier 0: free and deterministic)

| Suite | Case | Frozen input (fixtures/evals/) | What it measures |
|---|---|---|---|
| script | `champion_ep02` | ep02 story-engine champion: directed script, architecture, fact sheet | `studio.story.checks.run_all`: hard problems and advisories, hard problems per check, specificity, scene share, protagonist absence, hedges, early loops, uncited figures |
| script | `gold_checks` | the judges' gold set (27 pairs: degraded twins + history) | how often the free checks prefer the good side of a pair (`seen_share`, by failure mode), and pairs they get backwards (`inverted`) |
| script | `judge_gold` | every paid judge verdict on disk, harvested (script_gold/: 32 pairs) | the old checks, a length-only baseline and the flywheel ranker against the judges, train and held out (see "The flywheel" below) |
| plan | `planner_ep01` | ep01 script lab, synthetic word timings, a file-less asset list | runs the shot planner (no CLIP, no model labels) and scores its ShotPlan: blocking lint, relaxations, send-backs, move variety, top-move share, family balance, camera design, real-picture share, look-range violations |
| plan | `slice_v91_lint` | the v9.1 render plan for ep01 3:20-4:50 | plan lint (V1/V4/S1/D4/T4): blocking and minor findings, family share, camera design |
| plan | `slice_v91_pixels` | 192x108, 4 fps samples of that slice (redacted, see below) | pixel QC: D1 occupancy, D3 change cadence, M1 monotony, V3, T4 |
| diagram | `forever_scale_hand` | the hand-built ep02 Forever Scale (the 9/10 reference) | every `layout_issues` kind, spec errors, density and blank-shape notes, beat-sheet figures shown, smallest wide-view fill, smallest type margin |
| diagram | `forever_scale_story` | the same diagram as a DiagramStory | compiled by `validate_story`: the same metrics, problems left after compiling, and the fill gap to the hand-built version |
| diagram | `money_pipe_subset` | ep01's money-pipe subset | the same layout metrics |
| sourcing | `ep02_acceptance` | the ep02 needs, a recording of every archive call the stage made, the hand-picked keys | replays the whole real-image stage offline: hand-picked files matched (11 of 26), needs covered (13 of 15), picks, photo gaps, candidates considered, and `unrecorded_calls` |
| ideation | `gold_legacy`, `gold_offline`, `gold_free`, `gold_paid` | 64 hand-written pairs of packaged angles (fixtures/evals/ideation/gold.yaml) with the research each must be paid from; model verdicts recorded in `verdicts_*.json` | how often each packaging ranker picks the better package (both orders): overall, dev, test and `hard` splits, per criterion; `unrecorded` pairs (re-record with `python -m studio.ideation record-gold`) |

Every metric has a direction and a tolerance, written in the suite and stored in the baseline:

- `lower` (findings, problems): fails when value > baseline + tol
- `higher` (recall, fill, variety): fails when value < baseline - tol
- `equal` (counts that should not drift, such as the shot count or the gold-set size): fails when |value - baseline| > tol

A metric that moves past its tolerance in the good direction shows as `improved` and passes. Lock it in with
`--update-baseline`. A metric with no baseline is `new`. A baseline metric the suite no longer produces is
`missing`, which fails: a check that silently stops measuring is a regression too.

Most counts have tolerance 0. Soft numbers get a small band: shares ±0.03, the pixel change rate ±15 events a minute,
minor lint findings +1 or +2.

## Render QC: the frames suite (slow, on demand)

```
PYTHONPATH=. python -m studio.evals --suite frames            # ~2 min, $0, offline: renders 182 probe frames
PYTHONPATH=. python -m studio.evals --suite frames --case ep02 -v --keep-frames /tmp/fr   # one film, sidecars kept
PYTHONPATH=. pytest -m render tests/test_evals_frames.py      # the same gate as a test
```

Tier 0 guards the script, the plan, the diagrams, sourcing and ideation, but not rendered frames. `frames`
(studio/evals/frames.py) guards them. It holds 33 shots from three films (salad 11, ep01 9, ep02 13). Each shot
once showed a render defect that the QC now catches: clipped glyphs and `$USPENDED` stamps, bleed heroes, pipe
labels (`label_run`, `covered_part`), joins, quotes, the receipt, lopsided pictures, spine ink, and figure carries
that dissolved one number into another (`text_dissolve`). `frames.SHOTS` names the defect class for each shot.

- Inputs: fixtures/evals/frames/<film>.plan.json, cut from the films' render plans. Each shot keeps the beat
  before it when the two were contiguous in the film, so its join, carry or transition renders as it did. The clips
  are re-timed end to end, and their captions and chapter tags move with them. Only drawn graphic beats are allowed:
  the cut refuses a photo, clip or print, so the fixtures hold no third-party picture. The renderer needs only its
  fonts and map shapes.
- Run: three `renderer/layout.mjs --geometry` processes in parallel. Each one probes its shots at
  `geometry_qc.sample_frames`: the cut and the frame before it, the entrance, the middle of a transition and the
  settled frame. A clip's first beat is not probed at its join, because the frame before it belongs to another
  shot. Then `geometry_findings` runs, which includes cut_qc's join checks.
- Metrics, one case per film: `findings`, `major`, and `check.<name>` for every check geometry_qc and cut_qc can
  report from a sidecar. Checks that find nothing today are pinned at 0. All of these are `lower` with tolerance
  0, so any count going up fails. `frames_probed` and `shots` are `equal`. At the first freeze the counts were
  salad 0, ep01 1 (`text_unsafe`, u033) and ep02 1 (`text_crossed`, u074, mid-build), all minor.
- It is not in tier 0. `python -m studio.evals`, `test_tier0_matches_the_committed_baselines` and the default
  pytest run skip it. `tests/test_evals_frames.py::test_frames_suite_matches_its_baseline` is marked `render`.

### Re-freezing the frames suite (a reason is required)

The counts and the shots both move only with a written reason. Each reason is appended to a log that is committed
with the change:

```
# new counts (a check got stricter, a defect is fixed and its count drops, a new check lands):
PYTHONPATH=. python -m studio.evals --suite frames --update-baseline --reason "text_dissolve added: ..."
# new shots or a re-planned film (sources: full render plans, as `studio.planner.plan.realize` writes them):
PYTHONPATH=. python -m studio.evals freeze frames --source ep02=out/ep02/plan.json --reason "u090 added: ..."
PYTHONPATH=. python -m studio.evals --suite frames --update-baseline --reason "same: ep02 re-cut"
```

Without `--reason`, both commands refuse. The baseline keeps its log in fixtures/evals/baselines/frames.json under
`log`, and the fixtures keep theirs in fixtures/evals/frames/meta.json. Read the printed diff before you commit. A
count that goes up because a renderer change made a shot worse is a regression to fix, not one to freeze. Freeze it
only if the new finding is a false positive you have confirmed on the frame, and say so in the reason.

## Scoring a candidate instead of the frozen input

```
python -m studio.evals --suite plan --plan out/ep01/new_plan.json         # a full plan is cut to 3:20-4:50
python -m studio.evals --suite plan --video new_slice_200_290.mp4         # pixel QC on a fresh render of the slice
python -m studio.evals --suite plan --shotplan run/shots/shotplan.json    # a ShotPlan against the planner case
python -m studio.evals --suite script --candidate new_directed_script.json
python -m studio.evals --suite diagram --spec new_forever_scale.json
```

## Tier 1: model judges (opt-in, budgeted, replayed)

```
python -m studio.evals --tier 1 --max-usd 0 --candidate new_script.txt               # replay recorded verdicts only
python -m studio.evals --tier 1 --max-usd 0.40 --live --candidate new_script.txt     # may pay up to $0.40
python -m studio.evals --tier 1 --max-usd 0.10 --live --video slice.mp4              # vision QC over the slice
```

- `script_gate`: the story engine's final gate (`studio.story.judging.final_gate`). The candidate faces the frozen
  champion in both orders, judged by qualified judges from a different model family than either writer. It passes at
  6 of 8 wins or better. This is an absolute rule, whatever the baseline says.
- `vision_slice`: `studio.editorial.vision_qc` over a render of the slice. Any critical finding fails it outright.

Every model call goes through `studio.evals.tier1.ReplayJudge`. Its cache key, in `studio.cache` (kind `evals`,
under data/cache/evals), covers the agent tag, the model, the schema, the prompts and any image bytes. A hit costs
$0.

A miss is paid only with `--live`, and only if the call's estimate fits what is left of `--max-usd`: $0.02 for a
script verdict, $0.004 for a vision beat. Without `--live`, or with no budget left, the case reports "not judged"
and the command exits 3. Every call, paid or replayed, gets a line in data/evals/costs.jsonl.

`--max-usd` is required for tier 1. Nothing in tier 0 can reach a model.

## Trend history

Each run appends one line to data/evals/history.jsonl: the time, the git revision, the suite, the tier, the
seconds, the spend, pass or fail, and every metric. Set `STUDIO_EVALS_HISTORY` or `--history` to keep it elsewhere,
for example as a CI artifact. `python -m studio.evals report --last N [--suite S] [--changed]` prints each metric's
baseline next to its last N values.

## Fixtures: what is frozen, and how to refreeze

`python -m studio.evals freeze script|plan|diagram|sourcing` rebuilds a fixture set
(studio/evals/freeze.py; `freeze frames` is in studio/evals/frames.py and needs `--reason`, see above). Refreeze on purpose, then run `--update-baseline`, and commit both with the reason.

- The planner's inputs are frozen, not the planner. The planner, look.py and variety.yaml are what the plan suite
  tests.
- Pixel samples hold no third-party picture. Samples of beats that show a photo, print, clip, page thumb or plate
  become a 9x16 mosaic of mean colours. Coded frames are quantised to steps of 8 and stored as mod-256 deltas, xz
  (about 1 MB). The numbers therefore sit near the full-picture reference rather than on it: occupancy median 0.316
  against 0.277. That reference is kept in `plan/slice_v91/meta.json`.
- The sourcing recording is metadata only: titles, sizes, dates, licences, page URLs, emails scrubbed. It is built
  from the local HTTP cache with no network access. Previews are not recorded, so the near-duplicate (dHash) check is
  off in replay. When the stage starts asking for categories the recording lacks, `unrecorded_calls` rises and the
  suite fails. Re-record with `freeze sourcing`, which needs the HTTP cache and data/ep02_real/manifest.json locally.

## The flywheel: learning from the judges' own verdicts (studio/flywheel)

Every paid judge read we have ever bought is a labelled example. `studio.flywheel` turns them into gold pairs and
uses them to build, and to measure, a free script ranker and the revision notes the Story Engine can act on.

```
PYTHONPATH=. python -m studio.flywheel harvest        # every verdict on disk -> fixtures/evals/script_gold/
PYTHONPATH=. python -m studio.flywheel mine           # each mined rule: judges voiced it, agreement, 95% CI, exit lift
PYTHONPATH=. python -m studio.flywheel rank [--save]  # old checks vs the ranker, train and held out (--save refits)
PYTHONPATH=. python -m studio.flywheel notes final.txt
PYTHONPATH=. python -m studio.flywheel triage --baseline old.txt --candidate a.txt --candidate b.txt [--champion c.txt]
```

**Gold pairs** (`fixtures/evals/script_gold/pairs.jsonl`, texts by content hash in `texts/`). 32 pairs, 363 reads,
from four sources: the Story Engine's final gate and critic reads against the ep02 champion (6 pairs; a stash's
name is a hash of the two texts it judged, so the texts are verified by recomputing it; untagged early gates are
kept only if the judges' quoted exit lines are found in the texts), the script labs' blind A/B runs (13), the
judge-qualification reads of the frozen gold set (11; that gold set has changed by one fact-safe sentence since, so
these are matched by id), and the ep02 opening test (2). Each pair keeps the winner, the votes, the agreement level,
per-criterion winners and every judge's reason and "first place I'd leave" line. Judges are recorded by model family
only, and a text is written only when it is (or is derived from) a file git tracks. 30 pairs are decided (2 gates
split 4-4).

**Mined rules** (`studio/flywheel/rules.py`). Each rule is a complaint the judges kept writing about the side they
voted against, implemented as a regex or structural check. Agreement is measured on all 57 pairs (30 judged + the
27 built pairs of `gold_checks`): the rule votes for the side it penalises less; a tie in its score abstains. Exit
lift = how much likelier the rule fires on a sentence a judge quoted as an exit point than on any sentence.

| rule | votes | agree | 95% CI | exit lift | kept |
|---|---|---|---|---|---|
| hype / clickbait words | 13 | 100% | 77-100% | 0 | yes |
| abstract_open: a thesis before any scene | 12 | 100% | 76-100% | 9.1 | yes |
| role_for_name: 'the customer' x3 instead of a name | 8 | 100% | 68-100% | 0 | yes |
| restated_paragraph | 5 | 100% | 57-100% | 0 | yes |
| repeated_sentence | 4 | 100% | 51-100% | 0 | yes |
| question_ending | 4 | 100% | 51-100% | 0 | yes |
| and_then openers | 4 | 100% | 51-100% | 0 | yes |
| signpost ('hold on to that', 'park the second one', 'here's the thing') | 12 | 92% | 65-98% | 10.9 | yes |
| tail_docket: procedure after the payoff | 14 | 86% | 60-96% | 2.1 | yes |
| hypothetical ('say you had...') | 6 | 83% | 44-97% | 3.0 | yes |
| long_sentences (> 32 words) | 22 | 82% | 62-93% | 0.9 | yes |
| docket_procedure | 16 | 81% | 57-93% | 1.7 | yes |
| ending_on_viewer (bonus) | 12 | 75% | 47-91% | 0 | yes |
| vague_placeholders | 11 | 64% | 35-85% | 0 | yes |
| figure_pileup (3+ figures a sentence) | 23 | 61% | 41-78% | 1.7 | yes |
| hedge | 18 | 50% | 29-71% | 3.4 | no |
| label_lecture ('insurers have a name for this') | 19 | 47% | 27-68% | 3.8 | no |
| exact_figures (cents, decimals) | 34 | 44% | 29-60% | 2.2 | no |
| meta_telling ('this story', 'the famous version') | 32 | 41% | 26-58% | 9.1 | no |
| short_restatement, answered_at_once | 11, 6 | 36%, 50% | | | no |
| dateline_openers, question_stack, abstract_paragraph_lead | 2, 1, 1 | | | | no (too rare to test) |
| summary_ending | 0 | | | | no (never fires on the gold) |

Dropped is not the same as harmless. `meta_telling` and `label_lecture` sit on the lines judges quote as exit
points (lift 9 and 4), but the champion has them too ("Insurers have a name for this: adverse selection" is the
champion's most-quoted exit) and still wins, so they don't decide pairs.

**The ranker** (`studio/flywheel/ranker.py`): the sum of the kept rules, each weighted 2 x agreement - 1 and scaled to
its mean size. Rules are selected and weighted on the training pairs only. Held out = leave-one-group-out over 11
groups (each story or source passage; pairs in a group share text). A predicted tie counts half; "strict" counts it
wrong.

| set | old checks (strict) | shorter text wins | ranker, train | ranker, held out | held out, strict |
|---|---|---|---|---|---|
| judged pairs (n=30) | 36.7% (CI 22-55%), 15 inverted | 66.7% | 81.7% | 78.3% (CI 61-89%) | 70.0% (52-83%), 4 wrong, 5 ties |
| built pairs (n=27) | 59.3% (41-76%), 5 inverted | 92.6% | 90.7% | 87.0% (70-95%) | 77.8% (59-89%), 1 wrong, 5 ties |
| judged, with the story-shape rules | 43.3% | 66.7% | 86.7% | 85.0% (CI 68-94%) | 80.0%, 3 wrong, 3 ties |
| built, with the story-shape rules | 70.4% | 92.6% | 90.7% | 88.9% (72-96%) | 81.5%, 1 wrong, 4 ties |

The last two rows are the current numbers: three rules from the salad-oil critique (repetition, ending, cold
open; studio/story/shape.py, docs/STORY_ENGINE.md "Story shape") joined the ranker, and the plain-text checks gained
the story-shape checks. The other shape rules are measured but stay out of the ranker (`rules.SHAPE_RULES`).

Read these with care:

- **n is small** and the pairs are not independent: the ep02 champion is one side of 6 gate pairs, the generic draft
  of 3. The intervals are wide; treat 78% as "clearly better than the old checks, somewhere between 60% and 90%".
- **The rule catalogue was written after reading all the reasons.** Selection and weights are held out; the choice
  of which rules to write is not. The honest test is the next judged runs: harvest them and re-run `rank`.
- **The built set is confounded with length** (the degradations mostly add words: "shorter wins" scores 93% there),
  so it flatters any length-correlated score. The judged set is the yardstick. Adding a length feature to the ranker
  raised built to 96% and *lowered* judged to 75%, so the ranker has none.
- **The old checks are worse than chance on judged pairs** (11 right, 15 inverted): they reward what the judges
  punish, e.g. the open loops and signposting the checks once demanded.
- Retro-check on the ep02 Story Engine runs (ranker fit without them): it prefers the champion to every version
  (right: none passed), and ranks v4.6 and v4.5 (4 of 8 wins) closest to it, but puts v4.3/v4.4 (2 of 8) below v4.1
  and v4.2 (0 of 8).

**Revision notes**: `studio.flywheel.notes_for(script_text) -> list[str]` gives the kept rules' notes, most decisive
first, each quoting up to two offending lines ("FLYWHEEL (signpost): Cut the signposts ... e.g. \"Hold on to that
number...\""). The Story Engine can add them to a revision pass's `should` notes (studio.story.pipeline `critics()`,
next to the proxy checks), and to `polish_round`'s notes.

**Prompt triage** (`studio/flywheel/experiment.py`). Cassette replay is keyed by agent name, not by prompt, so a
replayed run with a changed prompt returns the recorded answer word for word (`python -m studio.flywheel replay-check
examples/ep02_aairpass/story_v46` shows it). Offline, the harness therefore scores *outputs*: give it the stage's
current output as `--baseline` and each variant's output as `--candidate`, and it reports `promising` / `no better` /
`worse` with the rules that moved. Variants come from a paid run of the variant (`python -m studio.story run ...
--out DIR`, or `--judge-script <checkpoint> --polish 1` to revise a saved draft only; pass `--candidate DIR`), or from
the stage's recorded inputs (`stage_inputs(run_dir, stage)` lists them) sent to a model once. Pay for the final gate
only for the variants that triage as `promising`.

The `judge_gold` case of the script suite tracks all of this: harvested pairs, the old checks and the length-only
baseline on them, and the ranker's train and held-out agreement.
