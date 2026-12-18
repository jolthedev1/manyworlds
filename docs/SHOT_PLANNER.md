# The shot planner (`studio/planner/`)

Turns a locked narration and its timings into a `ShotPlan` (every shot with a move, a reason and the best rejected
alternatives) and then into a RenderPlan (schema 1.3), with no hand shot list. It is deterministic and explainable.
A model is used only to write short on-screen labels: one cached call per chapter, with a hard spend cap. Without a
model it still produces a valid plan from rule labels.

```
plan_shots(inp, rules=None, beam=16, repair_rounds=3, llm=None) -> (ShotPlan, report)
realize(shotplan, public_dir, audio="a/vo.wav", dry=False)      -> RenderPlan
lint_shotplan(shotplan) -> (findings, stats)                     # dry realize + editorial.plan_lint
shotlist_md(shotplan) -> str                                     # the human-readable shot list
```

In the orchestrator these are the `shots` and `plan` stages (`studio/run/pipeline.py`, which delegates to
`planner/stage.py`). `python -m studio run` runs them; docs/RUN.md has the contracts.

## Inputs

`planner.inputs.Inputs`, loaded either from a run (`stage.inputs_from_run`: story, tts, sourcing and diagram
outputs) or from a script-lab directory (`inputs.load_lab_episode`):

| input | used for |
|---|---|
| narration (paragraphs, display text) + `words.json` | units, every sync time, captions |
| facts with numbers and quotes, evidence (quote, credit, capture/page scan, rects) | hero numbers, comparisons, doc pulls, page scans, callbacks |
| asset manifests (licensed photos and stills, footage, house plates) and their tags | real pictures, footage, plates |
| the diagram model (states, elements, the words that fire each state) | diagram changes, punch-ins and re-frames |
| `studio/craft/variety.yaml` (`editorial.variety.load_rules`) | every budget, hold cap, sync tolerance |

## Pipeline

1. **Units** (`units.py`). The narration is cut at sentence and clause boundaries into 2.5–8 s units on word
   times (ep01: 106 units, plus the end card).
2. **Intent** (`intent.py`). For each unit it finds what is said: figures (value, scale, spoken time), the quote
   it reads or paraphrases (evidence, similarity, verbatim or not, highlight span), named people, places and
   companies, dated events, the diagram state the words fire, and the abstraction (concrete, consequence, emotion,
   time). All of this is deterministic.
3. **Labels** (`llm.py`, optional). One structured call per chapter writes figure labels, comparison titles,
   timeline labels and the act's question card. Each label is checked: it has a length cap, every number in it
   must be in the source line, and a timeline label must be said in the narration. Calls are cached in
   `data/llm_cache`. A rule label is used when the model is off, over budget or rejected.
4. **Candidates** (`moves.py`). Every move a unit is eligible for, each with a relevance score and a reason in
   plain words. The moves:
   - **Evidence:** `doc_pull` (highlight synced to the spoken words; captions off while it is read verbatim),
     `doc_page_scan` (the full page, pushing to the passage), callbacks (a passage read 90 s or more earlier comes
     back with a new highlight).
   - **Numbers:** `hero_ink` / `hero_field` (landing on the spoken figure), `chart_versus` (a figure against one said
     shortly before), bars, count cards.
   - **Place and time:** `timeline_scrub` (events in date order, the current one lit on its word).
   - **Real pictures:** `portrait_frame`, `photo_print`, `archive_print`, `footage_full`.
   - **World:** `plate_scene` (house plates for abstract lines).
   - **Mechanism:** `diagram_change` (only on the words that fire a new state), `diagram_punch` (into the element
     named), `diagram_full` (a re-frame, and lands held-back parts).
   - **Last resort:** `text_card`, the line's own words. It is always eligible, so a plan always exists.

   `fix_syncs` moves every sync onto the mention that `sync_lint` will find, or drops the candidate. This is why
   landing frames come out right by construction.
5. **Beam search** (`search.py`, default beam 16). The search walks the units in order.
   - **Hard constraints** decide what is legal after a given state: no asset reuse, hold caps, back-to-back,
     figure and text repeats, hero-field spacing, plate spacing, one text card per act, and the real-picture
     reserve (enough licensed pictures are kept for the rest of the film).
   - **Window checks** are exact. Every 60 s window needs its distinct moves and families. Every 2 min window has
     family share caps, and an early fail looks ahead at units that can only be shot one way.
   - **The score** adds relevance, joins (figure carries, world sequences, evidence sandwiches), penalties for
     repetition and diagram ping-pong, and budget pressure as the real-picture and footage gaps grow. It also
     scores scarcity: a real picture spent on a weak line early is one the last act will not have.
   - **When nothing is legal**, the constraints relax cumulatively in `RELAX_ORDER`, for that unit only. Each
     relaxation is recorded and reported. It never fails silently.
6. **Repair.** The plan is dry-realized and run through `editorial.plan_lint`. Blocking findings ban the
   (unit, move) pairs involved, and the search re-runs, up to `repair_rounds` times. The best round is kept.
   **QC send-backs** (`repair.py`): a finding QC routes to `shots` (`ctx.issues`) becomes constraints on its unit(s),
   derived once from the plan QC saw (the stage's previous ShotPlan) and kept in `work/repairs.json`: `too_short`
   bans the move and sets a hold floor (the new shot's kind must read within the unit); `darkspace` bans the
   component and sets an occupancy floor above the old shot's; `static_hold`/`change_cadence` ban the move and ask
   for a change inside the hold; monotony and variety findings force a different family on every other unit of the
   family the stretch leans on; `variety_gap` asks for a real picture (footage); sync findings ban the move (and a
   unit that says a figure must show one); legibility and the other graphic checks ban the component; reuse bans
   the picture. A broken constraint is the hard constraint `repair` (late in `RELAX_ORDER`, before `reuse`). The
   repaired shots say so in their `reason` ("repairs QC too_short"), `stats.repairs` lists the constraints and
   `work/repair_diff.md` the shots that changed. Past every relaxation (or a unit with no candidate at all) the
   search takes the best candidate ignoring constraints, else a plain card of the line, reported as
   `no_candidate`: it never raises.
7. **ShotPlan** (`plan.py::_shotplan`). Shots carry their `reason`, top-2 `alternatives` (each with `why_not`),
   syncs, family, media, credit and captions-off spans. When the library is too thin, send-backs go to
   **sourcing**: the real-picture gap, the footage gap or the reserve breaks a budget, or a clip carries more than
   two shots (advisory).
8. **Realize** (`plan.py::realize`, `media.py`). This turns the ShotPlan into a RenderPlan:
   - **Media:** page scans are mounted as documents with the passage's focus; prints get a mount and tilt; footage
     is cropdetected and graded with the house LUT. Every media file gets a sidecar with its kind
     (still/print/evidence/footage), which the lint and QC read.
   - **Cameras:** page scans push to the passage; prints and stills drift; graphics push in once their figure has
     landed. Diagrams keep their own focus travel, and footage stays static.
   - **Transitions:** a dip to black at chapter starts.
   - **Carries and worlds:** figure carries and quote-to-figure carries; camera worlds over runs of 3–5 stage
     graphics.
   - **Finishing:** captions; one palette (`unify_palette`); house motion.

## v9.1: relevance by meaning, framing by bounds, number moves, the score

- **Picture relevance by embedding** (`embed.py`). A local CLIP ViT-B/32 (open weights, int8 ONNX, CPU, pinned
  revision of `Xenova/clip-vit-base-patch32`, fetched once into `data/models/clip-vit-b32`) embeds every library
  picture (photos and plates from their files, footage from one frame per usable window) and every line. The score
  for a (line, picture) pair is 0.75 x picture + 0.25 x caption similarity, calibrated per line against the whole
  library (z-score plus an absolute floor, so nothing gets 0.9 by rank alone). The tag overlap is only a 0.25 prior.
  Embeddings are cached by content (`studio.cache`, kind `embed`): the ep01 library takes about 10 s cold and under
  1 s warm. With no model (offline, no weights) the planner falls back to tags and says so in its report.
- **Literal but wrong.** A real picture with a weak CLIP score on an abstract line, or one that names no real
  subject, loses 0.18. The coded move (plate, diagram, number) wins unless the real-picture or footage budget needs
  the picture. Plates are eligible on named lines too when nothing in the library shows the idea (best real
  CLIP < 0.3).
- **One clip, many offsets, is one picture.** The same clip cannot return within 60 s (`clip_near`). Each clip is
  capped at 3 shots per film (`clip_cap`). Both are hard constraints that relax last.
- **Documents.** A paraphrase at sim >= 0.6 now scores 0.86, so the document is the shot. A captured passage cited by
  a fact in the line's paragraph is a candidate on the line that shares the most words with it (no highlight sync,
  because it is not said).
- **Diagram framing from bounds** (`framing.py`). The Money Pipe's bounds export holds each element's box at rest,
  mirroring `G` in MoneyPipe.tsx with labels, and which elements each state shows. The fit takes the tightest zoom
  that keeps the targets in the safe area. No node may be cut: each is wholly in frame or wholly out (connector
  pipes may be cut). Wide shots fit the machine to the frame. The renderer takes the result as `cam` / `from_cam`,
  and chained scenes open frame-exact on the previous camera. Spine diagrams already auto-focus through
  `diagram_layout`.
- **Number moves** (renderer `kit/stage/NumberMoves.tsx`, schemas in `graphics.py`, families `ledger_post`,
  `scale_compare`, `count_unit`):
  - `running_ledger`: the film's tally of money borrowed, raised or lent. When a line says a total and the latest
    entries add up to it within 4%, the entries are on the page and the total counts up on the word. The schema
    refuses a total that is not the sum.
  - `scale_chart`: two figures 10x or more apart, as nested area-true squares. They must be the same kind of
    quantity: a per-day rate is never set against a stock.
  - `unit_grid`: "one mile in seven", or "86% of" a whole, as tokens lit on the word.

  All three take `tone` (the ground) and draw in stage tokens, so a look system can set the world.
- **Score and master in the plan stage** (`scoring.py`). `score_episode` runs with `LibraryGenerator`: takes come
  from the music cache only, chosen by mood and length, with the nearest mood when one is missing. Nothing is ever
  generated. The cue sheet comes from the plan, with sections from `score_sections` or from the chapters. Ducking
  and the master come from `studio/score`. The plan's audio becomes `a/mix.wav`; if the library is empty or the
  score fails, the VO ships alone and the reason goes in the notes.

## Guarantees and where they come from

| promise | mechanism |
|---|---|
| variety budgets hold | hard constraints + exact window checks in the search; anything broken is a reported relaxation, never silent |
| landing frames on the words | `fix_syncs` against `sync_lint.mentions` on `words.json`; the lint re-checks |
| the diagram changes state only on mechanism events | `diagram_change` candidates exist only on a firing word of the next state, in order |
| designed camera moves on ≥ 50% of non-footage beats | `realize` gives every still, page and stage graphic a designed move (ep01: 98%) |
| every shot explained | `reason` + `alternatives[].why_not` (a broken constraint, or the score gap / beam loss) |
| scarcity becomes a request, not a bad cut | reserve constraint + `sendbacks` to sourcing |
| deterministic | no randomness; ties are broken by candidate order; the model labels are cached by prompt hash |

## ep01 result (v9, no hand shot list) against the hand-made v8

Plan lint (`editorial.plan_lint` with real sidecars and words.json):

| | v8 (hand) | v9 (planner) |
|---|---|---|
| critical / major / minor | 0 / 67 / 14 | 0 / 0 / 1 |
| hold_cap | 20 | 0 |
| back_to_back | 10 | 0 |
| term_sync | 10 | 0 |
| change_cadence | 9 | 0 |
| hero_spacing | 7 | 0 |
| variety_gap | 7 | 1 (minor: moving footage 14% of runtime, target 15%) |
| figure_spoiler | 6 | 0 |
| text_repeat | 4 | 0 |
| ground_changes / composition_slot / camera_ratio / two_accents / variety_share | 3 / 2 / 1 / 1 / 1 | 0 |
| designed camera share | 14% | 98% |
| family share | mech 30, evid 24, world 20, number 13, punct 11, place 2 | world 32, mech 32, number 13, evid 12, place 8 |

Planning takes about 20 s, with labels from the cache. Media realization is about 4 min cold and under 1 s warm. The
labels pass cost $0.11 for the whole episode.

## Running it

```bash
# in the pipeline
python -m studio run <run_dir>            # shots + plan stages run the planner
# programmatically
from studio.planner.inputs import load_lab_episode
from studio.planner.plan import plan_shots, realize, shotlist_md
sp, report = plan_shots(inp, llm=OpenRouterLLM())   # or llm=None for rule labels only
rp = realize(sp, public_dir, audio="a/vo.wav")
```

Run options (`stages.shots` in the run config): `beam`, `repair_rounds`, `labels` (model on/off), plus overrides
for `captures`, `sources`, `plates`, `diagram_model`. Tests: `tests/test_shot_planner.py`.

## Known gaps

- **CLIP ViT-B/32 is a small model.** It reads "a United plane" well and "collateral" poorly. Abstract lines now
  go to coded moves, but a larger model (SigLIP) or a captioner would separate near-misses better.
- **The Money Pipe bounds are hand-mirrored** from MoneyPipe.tsx. Moving the drawing means updating `PIPE_BOXES`;
  the long-term answer is to express the pipe as a spine_diagram spec.
- **Ledger labels** come from model labels or companies named nearby; an unnamed entry gets a figure label.
- **The footage library is thin** (4 clips on ep01). The planner reuses clip offsets and raises an advisory
  send-back. The footage share sits at 14%.
- **Rule labels are weak without the model** ("Three airlines three"). The model labels fix most of them.
