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
| plan | `planner_ep01` | ep01 script lab, synthetic word timings, a file-less asset list | runs the shot planner (no CLIP, no model labels) and scores its ShotPlan: blocking lint, relaxations, send-backs, move variety, top-move share, family balance, camera design, real-picture share, look-range violations |
| plan | `slice_v91_lint` | the v9.1 render plan for ep01 3:20-4:50 | plan lint (V1/V4/S1/D4/T4): blocking and minor findings, family share, camera design |
| plan | `slice_v91_pixels` | 192x108, 4 fps samples of that slice (redacted, see below) | pixel QC: D1 occupancy, D3 change cadence, M1 monotony, V3, T4 |
| diagram | `forever_scale_hand` | the hand-built ep02 Forever Scale (the 9/10 reference) | every `layout_issues` kind, spec errors, density and blank-shape notes, beat-sheet figures shown, smallest wide-view fill, smallest type margin |
| diagram | `forever_scale_story` | the same diagram as a DiagramStory | compiled by `validate_story`: the same metrics, problems left after compiling, and the fill gap to the hand-built version |
| diagram | `money_pipe_subset` | ep01's money-pipe subset | the same layout metrics |
| sourcing | `ep02_acceptance` | the ep02 needs, a recording of every archive call the stage made, the hand-picked keys | replays the whole real-image stage offline: hand-picked files matched (11 of 26), needs covered (13 of 15), picks, photo gaps, candidates considered, and `unrecorded_calls` |

Every metric has a direction and a tolerance, written in the suite and stored in the baseline:

- `lower` (findings, problems): fails when value > baseline + tol
- `higher` (recall, fill, variety): fails when value < baseline - tol
- `equal` (counts that should not drift, such as the shot count or the gold-set size): fails when |value - baseline| > tol

A metric that moves past its tolerance in the good direction shows as `improved` and passes. Lock it in with
`--update-baseline`. A metric with no baseline is `new`. A baseline metric the suite no longer produces is
`missing`, which fails: a check that silently stops measuring is a regression too.

Most counts have tolerance 0. Soft numbers get a small band: shares ±0.03, the pixel change rate ±15 events a minute,
minor lint findings +1 or +2.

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
(studio/evals/freeze.py). Refreeze on purpose, then run `--update-baseline`, and commit both with the reason.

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
