# `studio run`: the platform spine

One command makes a video from a topic, survives a container kill, re-renders only what changed, and lets QC
steer instead of only report. This implements CODE_AUDIT.md P1 #6 (run store + one orchestrator), #7 (one
content-addressed cache), #8 (segment render) and the send-back finding (§4.2: `Issue.send_back_to` was set at
37 sites and read at zero).

```
python -m studio run "how cash payers fund card rewards"     # new run (or resume the run of that topic)
python -m studio run runs/how_cash_payers_fund_card_rewards  # resume a run directory
python -m studio run <run> --from render                     # rerun render and everything after it
python -m studio run <run> --to tts                          # stop after a stage (status READY)
python -m studio run <topic> --overrides ep02.json           # provide outputs, configure stages, budget
python -m studio run <run> --status                          # print the last status, run nothing
python -m studio make "<topic>" --bible B --out runs/x       # the make pipeline (room -> backend -> thumbnails -> review)
python -m studio.make "<topic>" --bible B --out runs/x       # same; --plan-only, --from STAGE
python -m studio.writers_room --bible B --opportunities notes.md --out runs/x   # the make pipeline's room stage only
```

Exit codes: 0 LOCKED (or READY with `--to`), 2 BLOCKED (also when another orchestrator holds the run),
3 NEEDS_REPAIR, 4 BUDGET_EXHAUSTED.

## Architecture

```
studio/cache.py            one content-addressed cache (all kinds), atomic writes, LRU size caps, TTL, single flight
studio/run/
  contracts.py             typed stage outputs (pydantic) + Artifact (path + sha256) + SendBack (a routed QC issue)
  stage.py                 Stage (name, version, needs, wants, output, paid, config) + StageContext + NotBuilt
  checkpoint.py            atomic Checkpoint (generalised from script_engine; script_engine.runtime re-exports it)
  store.py                 RunStore: one isolated directory per run
  orchestrator.py          DAG (typed edges, topo order, cycle check) + Orchestrator (resume, keys, send-backs)
  pipeline.py              the target stage list: adapters for working stages, contract stubs for the rest
  make_pipeline.py         the make stage list: room -> backend -> thumbnails -> review (studio.make, writers_room)
  artifacts.py             typed, versioned intermediates in <run>/studio.db (was studio/store.py; same format)
  jobqueue.py              the SQLite job queue inside a stage (asset production; was studio/jobqueue.py)
  segments.py              per-beat segment rendering through the cache; ffmpeg concat; audio muxed once
  cli.py                   `studio run`
renderer/render_segments.mjs   one bundle, many frame ranges of the full composition, muted
```

### The stage DAG

```
angle -> story -> factcheck -> tts -> sourcing -> plates -> diagram -> shots -> plan -> render -> qc -> package
```

| stage | today | output contract |
|---|---|---|
| angle | `script_engine.angle.AngleStage`, or `stages.angle.brief` in the overrides; then **packaging** (`run/promise.py`, below) | `AngleOut` (+ `hook_contract`, `packaging`, `research`) |
| story | Story Engine v4 through `run.story_v4.run_story` (the default). The single-author `ScriptStage` only with `engine: script_engine` (the golden e2e fixture). No silent fallback (see "Fallbacks") | `StoryOut` (script, display, DirectedScriptV4, facts, beat sheet, the engine's gate result) |
| factcheck | The v4 engine's in-run gate (the same `studio.factcheck` gate) is accepted for the exact `final.txt` it checked; otherwise `factcheck.run_gate` in a directory keyed by the text. Blockers are **sent back to story** with the claim attached. A `needs` of tts, so every run to package runs it (see "The fact gate" below) | `FactGateOut` (`script` = the locked narration the voice records) |
| tts | `agents.voice.run_voice` over the locked script (`script_to_directed` / `directed_v4_to_directed` bridge) | `VoiceOut` (vo.wav, words.json) |
| sourcing | `sourcing.real_library.RealLibraryStage` (needs from `stages.sourcing.needs` / `visuals`; with neither, from a v4 story: set pieces, public figures, institutions, and texture needs, `sourcing.texture`: the period and place pictures the narration's concrete nouns call for, shown under a generic caption) | `SourcingOut` |
| plates | `plates.stage.run_plates`: house illustration plates for the stretches sourcing left bare (below, "Illustration plates"). A no-op unless `STUDIO_PLATES` is set | `PlatesOut` (a `SourcingOut`: sourcing's manifest and ledger plus the plates) |
| diagram | `diagrams.draft_story` from the beat sheet (the model writes the story, code the geometry; `draft_spec` is the fallback, `stages.diagram.format: spec` puts it first; both resume from their saved raw drafts; the layout solver runs on what is left), or `stages.diagram.spec` | `DiagramOut` |
| shots | `planner.stage.run_shots`: the shot planner (docs/SHOT_PLANNER.md); scarcity -> sourcing send-backs | `ShotPlanOut` (`ShotPlan` of `PlannedShot` with `reason` and `alternatives`) |
| plan | `planner.stage.run_plan`: `planner.plan.realize` (media mounts, cameras, carries, worlds, captions, palette, house motion). Score/mix: VO only so far | `PlanOut` (RenderPlan, public dir, mixed audio) |
| render | `run.segments.render_segmented` | `RenderOut` |
| qc | `editorial.cut_qc.check_cut`; every finding routed by `CHECK_OWNER` | `QCOut` (issues with `send_back_to`) |
| package | MP4, SRT (`render.clean_srt`), credits, QC report, description with chapters | `PackageOut` |

The v4 Story Engine plugs in through `run.story_v4.run_story(ctx, angle) -> StoryOut` (the module docstring
lists every mapping). Facts come from `stages.story.facts` (+ `verified`, `fixes`) or the script engine's research
step; the engine's checkpoints live under a directory keyed by every input it reads (facts, brief, notes, models),
because its checkpoint names are not keyed; its ledger caps are scaled to what the run can give `story`, and every
row is also written to the run's ledger as `story.<agent>`. A run that cannot fund one draft and two revision passes
stops BUDGET_EXHAUSTED before anything is paid (lean mode needs about $5.4; the default run budget is $6 including
the angle stage). Send-back notes become fixes the engine compiles into hard rules. The single-author
`ScriptStage.run(..., notes=)` keys its drafting checkpoints (beats, drafts, blind tests, revisions, rubric repair)
on the notes (`state/script/notes_<hash>/`), so a send-back really writes again with them; research, facts and the
generic baseline are reused.

The shot planner's slot is `pipeline.Shots`: it reads story, tts, sourcing and diagram, and its contract is
`contracts.ShotPlan` (units with move, component, props, syncs, transition/carry/sequence, camera, asset, `reason`,
`alternatives`, `costs`). QC issues it owns arrive in `ctx.issues`, and each becomes repair constraints in the
search (`planner/repair.py`, docs/SHOT_PLANNER.md "QC send-backs"): the finding's shot may not come back unchanged.

### Illustration plates: what fills the film when the archives are empty

Free archives hold almost nothing for most topics. The first fresh run (the 1963 salad oil swindle) found one
licensed photo for twelve minutes, and the shot planner set 119 of 156 shots as type cards. The `plates` stage
(`studio/plates/`) supplies designed pictures for those stretches: generic scenes in the house illustration style
(`styles/lamplight-vector.json`), never a real person, brand, logo, legible document or depiction of the real event.

**Where.** It is a stage of its own, after sourcing and before shots, not more code inside sourcing. It reads
sourcing's result (which needs got a real picture, which paragraphs are still bare). It is the only step that spends
on image generation. Its key is its own, so a new style or a raised cap never re-downloads the archives, and a
`sourcing` send-back (asset scarcity) re-plans the plates around whatever new real pictures came in. Its output is a
`SourcingOut` whose manifest and ledger are sourcing's plus the plates. `Shots` (a need) and `Package` (a want) read
it in place of sourcing's (`plates.stage.with_plates`), so a plate is an asset like any other. In the planner it is
an asset of kind `plate` (`planner/inputs.load_manifest` reads `kind: plate` rows), a candidate for the
`illustration_plate` move. At package it is a rights-ledger entry, depth layers included.

**What to draw** (`plates/scenes.py`). With the paid path on, one model call (`plates.scenes`, about $0.02-0.10)
reads the narration paragraph by paragraph and writes one scene per stretch with no real picture. Otherwise the
free writer uses the pictures the v4 architecture already describes: set pieces' `visual` (the ones sourcing left
uncovered first), metaphor images, the gags' "Picture:" halves, sequence scenes and the ending image. Both pass
through `generic()` (real names to roles, quotes and numbers out, the story's period in, "tank" made "storage tank")
and are refused on the style's `never` list, portraits, logos and anything violent. Each plate's caption carries the
narration it was drawn for, so the planner places it there.

**How** (`plates/stage.py`). The style's exact prompt recipe and house seed, at most one reference image (two
defaults carried an airport lounge into a trading pit), the `night` treatment and look report, and the
originality guard and record in the generated-media collection (`generated_library.py`; `data/generated_library.db`
for paid plates, the run's `studio.db` for stand-ins). Raw outputs are cached by (provider, prompt, seed,
reference), so a rerun never pays twice. Outputs: `stages/plates/work/{plates/, manifest.json, ledger_draft.json,
credits_draft.txt, plates.json, plates_sheet.jpg}`.

**Money: never a hidden paid call.**

| setting | effect |
|---|---|
| `STUDIO_PLATES` unset, or `provider: none` | no-op: sourcing's manifest passes through, nothing is written or spent |
| `STUDIO_PLATES=stub` | local stand-ins (tests, dry runs, measuring the planner). Their ledger entries are `lead` with a review note, so the package's rights check refuses a cut that shows one |
| `STUDIO_PLATES=openrouter:<model>` (or `comfyui:<workflow>`, `fal:<model>`: the `STUDIO_IMAGE` syntax) | paid, and only with a per-run cap: `STUDIO_PLATES_USD` or `stages.plates.max_usd` > 0. Without one: no plates, nothing spent, a note says why |

The cap becomes the run ledger's cap for stage `plates` (in `status.json`'s budget summary). Every picture and the
scene call are logged there as `plates.image` / `plates.scenes`, and no call starts that would cross the cap or the
run's total. A cached picture costs nothing and is not checked. Other overrides: `max_plates` (default one per
`every_s` = 15 s of narration, at most 60), `scenes` (`auto`: the model writer only on the paid path; `llm` needs a
cap too; `architecture`), `style`, `references`, `library_db`.

**Measured** on salad_back (offline replay of the shots stage on the run's recorded inputs, labels off; the plates
are stand-ins at the same scenes, so CLIP's picture score is blind and only the captions match):

| plates in the library | text cards (of 156 shots) | share of runtime |
|---|---|---|
| none (today) | 119 (76%) | 76% |
| 21 (free architecture writer) | 98 (63%) | 63% |
| 40 (scene writer) | 79 (51%) | 53% |
| 60 (scene writer) | 60 (38%) | 41% |

Each plate takes the place of about one type card: the planner uses almost every plate once (39 of 40, 59 of 60),
so the supply sets the share. Live: 8 plates (the style card's image model through OpenRouter, $0.028-0.036 each) cut the
text cards from 119 to 111. A 12-minute film at the default 48 plates costs about $1.4-1.8 with the scene call.

Open (planner side): with a scarce supply, plates are used on the first line that fits. All 8 live plates landed in
the first two minutes, though their captions name later paragraphs. The plate candidate does not read the plate's
`beats`. Each plate is also one unit long: a plate held across two lines of its paragraph would halve the supply
needed.

### Packaging first: from a topic to a script that pays its package

The angle stage does not end at the chosen angle any more (`run/promise.py`):

1. `AngleStage` chooses the angle (saturation search, candidates, scores, the protagonist gate, the taken check).
2. **research** for that angle: the story's research step (`story_v4.research_facts`), moved up so the package is
   paid from the facts the script is written from (`stages.angle.facts` skips it). It rides on `AngleOut.research`;
   the story stage reads it instead of researching again (its own `facts` override still wins).
3. **packages**: the angle's own title + thumbnail, plus `ideation.generate`'s packages of THIS story (different ways
   in, not different stories), when the run can spare it.
4. **tournament + go / no-go** (`ideation.stage.run`): hard filters, the offline round robin, and when affordable
   the model judge (both orders, a cassette in `stages/angle/work/packaging/`). GO: the winner's `HookContract`
   (fact ids are the FactBase's) goes on `AngleOut.hook_contract` and its title on `AngleOut.title`. REPACKAGE: one
   retry (fresh packages, or the packages that meet every threshold). NO_GO, or REPACKAGE twice: the stage, and so
   the run, ends **BLOCKED** with the reasons.
5. **story**: `story_v4.run_story` passes the contract to the Story Engine (`StoryInputs.hook_contract`; its title,
   thumbnail text and promise fill what the overrides leave empty). The engine writes to it (docs/STORY_ENGINE.md,
   "The packaging contract") and reports `contract_report.json`; StoryOut's notes say kept or BROKEN.

Money: research rows are `angle.<agent>`, ideation rows `angle.ideation.<agent>`, all in the run's ledger, under
`budget.caps.angle`. `packaging: auto` (default) pays for generation ($0.06) and the model judge ($0.12) only out of
what the angle stage can spare after the story stage's minimum (`story_v4.affordable_minimum` for `story_mode`, or
`story_reserve_usd`), capped by `packaging_usd` (default $0.30); otherwise it ranks the angle's own package offline
($0). Other modes: `paid` (no reserve check), `offline`, `off` (the angle stage as it was). `hook_contract: <file>`
(a `hook_contract.json` or `ideation.json` from `python -m studio.ideation run`) uses a given contract, also with a
`brief` override; `stages.story.hook_contract` overrides it for the story alone. An AngleOut saved before packaging
keeps its key (`orchestrator._NEW_FIELD_DEFAULTS`), so resuming an older run does not repay its story stage; it
also gets no contract until its angle stage reruns.

### Keys, resume and isolation

- A stage's key is `sha256(name, version, config(), its overrides, the upstream outputs it reads, its send-back
  issues)`, plus the sha of every file an override names (except `state_overrides`, files the stage itself writes)
  and the stage's `key_extra` (render: the sha of every media file the plan names). Outputs reference files as
  `Artifact(path, sha256)`, so an upstream file change changes the key. Output fields added later (`fallbacks`,
  `gate`, `by`, `FactGateOut.script`) are left out of the key while at their default, so older runs keep their keys.

### Fallbacks

A stage that does something other than what it was asked (another engine, a degraded check) lists it in its
output's `fallbacks`. The orchestrator writes each one to `events.jsonl` and `status.json` / STATUS.md and stops the
run BLOCKED unless the stage's overrides say `allow_fallback: true` (or the run's `allow_fallbacks: true`). Today:
the story stage's `fallback: script_engine` when the v4 engine cannot load, and a fact gate that LOCKed on a degraded
check (claim extraction failed, or the evidence judge was skipped). An output that no longer validates is recorded
(`output_unreadable`) before its stage reruns.
- A stage is skipped when its saved key matches and every artifact is intact (an edited or deleted file reruns it).
- Outputs are written atomically (`stages/<name>/output.json`). A process killed mid-stage leaves no output for that
  stage, so the next run resumes there. Stages keep their own fine-grained checkpoints in `stages/<name>/work/`
  (the script pipeline's `Checkpoint` already does), so a resumed paid stage does not repay finished steps.
- Segment renders are adopted into the cache as each one finishes, so a killed render resumes at the next segment.
- One orchestrator per run (`flock` on `<run>/.lock`, re-entrant, holder pid inside). Runs never share files: each has its own work dirs, cost
  ledger, status and `public/` dir. The renderer reads media from the plan's public dir and writes only into the
  run dir and the content cache.

```
runs/<run_id>/run.json  stages/<stage>/{output.json,work/,error.txt,history/}  sendbacks.json  events.jsonl
               costs.jsonl  status.json  STATUS.md  public/  package/
```

### The make pipeline (one orchestrator, two stage lists)

`studio.make` used to run the writers' room and the back end directly, tracked by a per-video state machine
(`studio/pipeline.py`, now deleted); every rerun repaid the room. It now runs `run/make_pipeline.py` on the same
Orchestrator and RunStore: `--out` is the run directory (its layout is unchanged: `videos/<id>/...`, `studio.db` with
the rights ledger, costs and typed artifacts, plus `run.json`, `stages/`, `STATUS.md`).

| stage | body | output |
|---|---|---|
| room | `writers_room.run` (script lab, or Story Engine v4 with `engine: story`, the default) | `RoomOut` (DirectedScript artifact, title, thumbnail text) |
| backend | `backend.run` with the director's shot list (`plan_only` stops at the plan) | `BackendOut` (summary, video) |
| thumbnails | `make.brand_thumbnails` from the video's own licensed pictures | `ThumbsOut` |
| review | the final QC verdict: NEEDS_REPAIR listing the issues when it failed | `StageOutput` |

The topic (hashed), the bible (path and hash), the engine, the media budget and `plan_only` are in the stages'
overrides, so in their keys: a rerun with the same inputs skips everything; a new topic reruns the room (and the
back end only if the script changed). `--plan-only` ends READY after the thumbnails. A room that stops (too few
verified claims, a script that does not pass) is NEEDS_REPAIR; `--from room` retries it.

### Failure and recovery (tests/test_run_faults.py)

| fault | what happens |
|---|---|
| process killed mid-stage (SIGKILL) | no `output.json` for that stage; the resume reruns only it, and its own `Checkpoint` steps are not repaid. Temp files a kill left mid-write are swept when the next orchestrator takes the lock |
| corrupt `output.json`, artifact, `sendbacks.json`, `status.json`, torn `events.jsonl`/`costs.jsonl` line | read as missing (logged): the stage reruns; bookkeeping restarts clean; never a crash |
| corrupt cache entry | `ContentCache(valid=...)`: JSON entries are parsed, LLM answers schema-checked, segments frame-counted with ffprobe; a bad entry is discarded (`corrupt` in the stats) and remade |
| 429/529/5xx | both clients retry on `llm.RETRY_PAUSES`, waiting the server's `Retry-After` (capped at 60 s); past the schedule `llm.ProviderUnavailable` ends the run BLOCKED with "provider unavailable ... rerun later" |
| no credit (402 past the schedule, Anthropic's credit-balance error) | `llm.ProviderCreditExhausted` (an `LLMBudgetExceeded`): BUDGET_EXHAUSTED. A stage output whose own status is BLOCKED or BUDGET_EXHAUSTED is not reused on resume, so a rerun after a top-up continues from that stage |
| disk full (ENOSPC) | writes are atomic and clean up their temp file; the stage ends BLOCKED "disk full", the previous `output.json` unchanged; if even the status files cannot be written the caller still gets the result |
| a second orchestrator on the run | the lock is taken before anything is written; the loser changes nothing, returns BLOCKED naming the holder's pid (CLI exit 2) |

### Send-backs

A stage output's `issues` with `send_back_to` and severity blocker or major are executed: the issue is attached to
the owning stage (persisted in `sendbacks.json`, part of that stage's key), and the loop restarts there. The stage
reruns with `ctx.issues`, then everything downstream, then the checks again. Bounds:
- `max_iterations` send-back rounds per run (default 2), then NEEDS_REPAIR with the remaining issues;
- an issue that comes back unchanged after its send-back is not retried (NEEDS_REPAIR at once: another round would
  be a no-op);
- no round once the run's budget is spent (BUDGET_EXHAUSTED);
- an issue routed to a stage whose output was provided by a person ends NEEDS_REPAIR ("fix the provided file").

Minor and advisory issues are reported, never routed. `stages.qc.route: false` makes QC report-only.

Who owns a QC finding (`pipeline.CHECK_OWNER`): a finding whose fix is another shot goes to `shots` (reuse, shot
length, number sync, legibility and the other graphic checks, motion artifacts, and the pixel checks darkspace,
static/change cadence, monotony, unchanged diagram); one the realisation can clear goes to `plan` (captions, the
first frame, a silent tail: `planner/stage.plan_repairs` maps them to `realize(repairs=...)`), which passes anything
it cannot clear on to `shots`, once. A bad frame at a segment join (`seam_join`) goes to `render`. The plan lint's budget checks are reported, not routed: the planner runs the
same lint before it ships, so what survives is already in its relaxed constraints and sourcing requests.

### The fact gate

Publishing never skips fact checking: `factcheck` is a `needs` of `tts`, so `DAG.required(["package"])` always
holds it (also when the story is provided by hand). The only way past it is the explicit dev override, with a
reason: `studio run <topic> --skip-factcheck "layout test"` (or `stages.factcheck.skip: "<reason>"`). The gate then
returns `FactGateOut(skipped=<reason>)`, and the run is visibly marked: `status.json` gets
`fact_gate: {state: SKIPPED, detail}` and an `UNCHECKED: ...` reason, STATUS.md a "Fact gate: **SKIPPED**" line,
and the package an `UNCHECKED.txt` ("NOT FOR PUBLISHING") with the same line on top of `description.md`. A run
that reaches package without a locked gate for any other reason (a hand-made narration) is marked the same way.

### Statuses

| status | meaning |
|---|---|
| LOCKED | every stage finished and every check passed |
| READY | the stages asked for (`--to`) finished |
| BLOCKED | a stage is not built yet (its contract is in the reason), an input is missing, a stage crashed (traceback in `stages/<name>/error.txt`) |
| NEEDS_REPAIR | a check's issues survived the send-back rounds |
| BUDGET_EXHAUSTED | a paid stage or a send-back round could not be afforded |

### Overrides

```json
{
  "budget": {"total": 6.0, "caps": {"story": 3.0, "factcheck": 1.0}},
  "max_iterations": 2,
  "targets": ["package"],
  "stages": {
    "story":   {"engine": "script_engine", "max_rounds": 3},
    "sourcing": {"needs": "examples/ep02_aairpass/real_needs.yaml"},
    "diagram": {"spec": "examples/ep02_aairpass/forever_scale.diagram.json"},
    "plan":    {"provide": {"render_plan": "/abs/plan.json", "public_dir": "/abs/public", "audio": "/abs/mix.wav"}},
    "qc":      {"ocr": false, "ignore": ["empty_graphic"]},
    "render":  {"concurrency": 3, "crf": 18}
  }
}
```

`provide` gives a stage's output by hand (paths become hashed Artifacts). Stages only upstream of a provided stage
are not run. This is how a hand-made plan (today's make_v8 path) runs through render, QC and package.

## The cache (`studio/cache.py`)

`cache(kind)` returns the process-wide `ContentCache` for a kind: entries are `<sha256 key><suffix>` files written
atomically; a write that takes the kind over its cap evicts least-recently-used entries to 90% of the cap (hits
stamp the access time explicitly); TTL counts from the write; the same key requested twice at once is made once.
`STUDIO_CACHE_DIR` moves the root (default `data/`), `STUDIO_CACHE=0` disables, `STUDIO_CACHE_CAP_<KIND>_MB`
sets a cap. Stats per kind go into every run's `status.json`.

| kind | where | migrated |
|---|---|---|
| llm | `data/llm_cache` (legacy dir kept) | yes: `llm.CachedLLM` |
| http | `data/http_cache` (legacy dir kept) | yes: `sourcing.http.CachedHttp` (TTL) |
| depth | `data/cache/depth` | yes: `parallax.estimate_depth` (pixels + model + size + version) |
| segment | `data/cache/segment` | yes: `run.segments` |
| tts, vision, image, music, clip | `data/cache/<kind>` | ready; see below |

Where the remaining ad-hoc caches should move (each is a small change: build the key from the same parts, call
`get_or_make_bytes`/`get_or_make_file`):

1. `providers.base.CachedTTS` (`data/tts_cache`) -> `cache("tts")`, key = provider, model, voice, text, direction.
2. `score.generate` music takes (`data/music_cache`, 1.9 GB, no eviction today) -> `cache("music")`, key = brief +
   seed + model; the cap finally bounds it.
3. `editorial.vision_qc` (`<root>/vision_cache`) -> `cache("vision")`, its existing `cache_key(model, images, prompt)`.
4. `mechanism.render` (content-hash clips) -> `cache("clip")`, its existing `cache_key`.
5. `music.py` `.analysis_cache.json` (per-folder analysis) -> `cache("music")` JSON entries keyed by file sha.
6. make_v8's graded-clip JSON stamps (manual `"v": 8`, no source hash) and `stage_photo` existence checks ->
   `cache("clip")` keyed by source sha + treatment preset + treatment code version.
7. Generated images (`providers/openrouter_image.py`, `hosted.py`, `comfyui.py`: no cache today) ->
   `cache("image")` keyed by provider, model, prompt, seed, size, style card; `plate_depth.split_plate`'s
   per-folder `.plate.json` -> `cache("depth")` layers.

`script_engine`'s `RecordingLLM`/`ReplayLLM` cassettes are record/replay for tests, not a cache, and stay.

## Spend approval (`studio/spend.py`)

No paid call leaves the process unless an amount is approved for it. Paid calls are OpenRouter text and images,
Anthropic, Fish Audio, fal.ai and RunPod jobs.

    studio run <topic> --approve-spend 2.50      # this run may spend up to $2.50, across every paid service
    STUDIO_SPEND_APPROVED_USD=2.50 <command>     # the same, for any other command

With nothing approved, every paid call is refused before it is sent. The refusal is a budget stop, so free
fallbacks apply (sourcing without vision, plates passed through). Cached work still runs at $0 and a run stops
BUDGET_EXHAUSTED, naming the service. `--budget` and the stages' caps only narrow an approval; a default budget is
never one. Free calls are not guarded: archive APIs, page fetches, status polls and the balance check.

## LLM layer

- **Prompt caching.** System prompts of at least `CACHE_MIN_CHARS` (4,000 chars, about 1k tokens) carry an
  ephemeral `cache_control` breakpoint: on `ClaudeLLM` (Anthropic API) and on `OpenRouterLLM` for `anthropic/*`
  models (OpenRouter passes content-part `cache_control` through to Anthropic; the v4 `StoryLLM` already relies on
  this). OpenAI, Google and the other families cache long prefixes automatically, so their system stays a string.
  Shorter prompts are left alone (below the providers' minimum they would only pay the cache-write premium).
  `STUDIO_PROMPT_CACHE=0` turns it off. The director's KIT.md system and the judges' facts are the main winners.
  Verify on a live run with `usage.cache_read_input_tokens` (Anthropic) or OpenRouter's reported cost.
- **One retry policy.** `llm.RETRY_PAUSES` (3 s, 12 s) and `llm.TRANSIENT_STATUS` (402, 408, 409, 429, 5xx, 529) for
  both providers. `ClaudeLLM` now retries rate limits, overload and dropped connections (it re-raised them at once
  before), honours `retry-after`, and its SDK client is built with `max_retries=0` so there is exactly one policy.
  Permanent errors still fail fast as `RuntimeError`.

## Segment rendering

`render_segmented(plan.json, public_dir, out.mp4, audio=mix.wav)`:

1. **Groups.** Beats are grouped so a boundary only falls on a hard cut between independent scenes: carries, any
   non-hard-cut transition (crossfade, push, whip, iris, slide, dip), camera sequences (`plan.sequences` worlds) and
   diagram chains (consecutive `spine_diagram`/`money_pipe` beats of one diagram) share a segment.
2. **Keys.** sha256 of the renderer bundle (all of `renderer/src`, the render scripts, the lockfile), the plan's
   globals, the segment's beats, the interface fields of the neighbouring segments' beats (`NEIGHBOUR_FIELDS`:
   timing, transition, carry, worldability; a guard test fails if the renderer starts reading more from
   `prev`/`next`), sequences, overlapping captions and emphasis, the sha256 of every referenced media file, the
   frame range and the encode settings.
3. **Render.** Misses render in one node process with one bundle. Each segment is the FULL composition over its
   frame range (`frameRange`), so every frame is computed exactly as a full render computes it; continuity across
   chained diagram states and carries is preserved by construction, and the joined video has exactly
   `duration_frames` frames.
4. **Join** with the concat demuxer (stream copy), then **mux** the mixed audio once (AAC 320k).
5. **Check the joins** (`cut_qc.join_check`): every frame within 3 frames of each join, for a black flash (a run of
   at most 3 black frames between lit ones), a frozen frame (a repeat inside motion, or a cut that lands late over
   the join) or a torn frame (rows from two frames). The segments holding a bad frame are rendered once more and
   the join redone; what is still bad goes to `SegmentReport.seam_findings` and the stage notes. QC runs the same
   check on the finished video as `seam_join`, routed to `render`, and the render send-back forces those segments
   to re-render even when cached (`refresh`).

Keys use absolute frames: a fix inside a beat re-renders one segment; a fix that changes a beat's length re-renders
the segments after it.

### Proof (ep01 v8, 0:00-1:31 slice: 18 beats, 2,744 frames at 1080p30, 14 segments)

Measured on a 4-core box shared with other jobs (load average 14-23), `concurrency=3`:

| Run | Segments rendered / reused | Wall time | Output frames |
|---|---|---|---|
| Cold | 14 / 0 | 556.4 s | 2,744 (= plan) |
| No change | 0 / 14 | 5.0 s | 2,744 |
| One-beat edit (`s07` hero number "Day 23" to "Day 24") | 1 (`seg004-s07`, 113 frames) / 13 | 44.1 s (segment 31.5 s, bundle ~5 s) | 2,744 |

For comparison, a full ep01 v8 render takes 1,696-3,230 s, every time.

Continuity: frames 500-660 of the edited plan rendered in one piece by `render.mjs --frames` against the same frames
of the segmented output: PSNR 48.97 dB average (47.55 dB luma), minimum 42.69 dB. The segment boundaries in that range
(523/524 and 636/637) score 46.26/55.19 and 50.48/56.15 dB: no dip at the cuts, the differences are encoder noise.

Reproduce: slice a plan (keep beats ending before frame N, set `duration_frames`), call
`render_segmented(plan, public, out, audio)` with `STUDIO_CACHE_DIR` pointed somewhere empty, edit one beat's prop and
call it again.

## What remains for ep02 as one command

1. **The score and master in the plan stage.** The shot planner and the plan stage are built
   (docs/SHOT_PLANNER.md); `run_plan` ships the VO as the audio. The score from `score/` and one master remain.
2. **The v4 Story Engine** is the default story stage (`run.story_v4`). The planner still reads facts only in the
   ep01 lab table format (docs/audit/INTEGRITY_2026-12.md), so a v4 run plans with no evidence shots.
3. **Sourcing needs from the story**: today `real_needs.yaml`/`visuals.md`; the v4 DirectedScriptV4 `visual`
   fields should generate them.
4. **QC registry**: the QC stage uses `cut_qc` (its `empty_graphic` thresholds were tuned on paper and fire on navy
   hero numbers: `stages.qc.ignore` until recalibrated). Switch to the visual-QC agent's registry
   (`editorial/qc_report`, layout/pixel/variety checks) when it lands; every check needs an owner stage in
   `CHECK_OWNER`.
5. **Packaging**: the thumbnail and publish kit (CODE_AUDIT #15, #16) are not stages yet.
6. **Costs**: the run's `costs.jsonl` (StageLedger) is the one ledger for script stages; `CostLog` (SQLite) users
   should log into it too (CODE_AUDIT #17).
