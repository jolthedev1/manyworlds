# Code audit: Line Item platform (2026-12-18)

Scope: `studio/` (35,091 lines, 167 modules), `renderer/` (12,771 lines TS/TSX), `tests/` (12,293 lines, 816 tests),
`examples/` (2,535 lines of Python), `scripts/`, `docs/`. The tree is at `6be41c4`, plus another agent's uncommitted
spine-diagram work. Every claim below was checked against the code (import graph, call sites, `git log`, and the
tests and the ep01 v8 build actually run), not against the docs. This is a report: no code was changed.

The repo is 6 days old (158 commits, Dec 13–18). That pace explains most of what follows. Nearly every week-one
system was replaced by a better one, and the old one was never removed or wired out.

---

## 0. The verdict in one paragraph

The platform has excellent parts but is not yet one platform. There are **two disconnected halves and a third
path that actually ships**:

1. `studio.make` (topic → writers' room → backend → render → QC) is the only automated topic-to-MP4 path. It uses the
   *older* script stack and the *older* audio stack.
2. `studio.script_engine` (angle → single-author → fact gate) is, per its own docs, "the platform's script path"
   that won the blind tests. **Nothing connects it to the video half.** It emits `final.txt`, not a
   `DirectedScript`.
3. The flagship (ep01 v8, 8.5 min) was built by **a 955-line hand script** (`examples/ep01_airline_bank/make_v8.py`).
   It bypasses the director, router, asset agent, sourcing agent, sound planner, `build_plan`, final QC, critic and all
   seven thumbnail modules. It hand-places 85 shots, and 67% of them (72% of the runtime) are three templates.

So the parts the owner sees (the script, the shots and the look) come from the paths with the least automation. The
code reviewed and tested most heavily (backend, director, router, final QC) did not make the video that was
critiqued. The fix is consolidation, not more features: one orchestrator, one script path, one audio path, one
packaging path, one visual identity, one cache, and stages that own the decisions `make_v8.py` hard-codes today.

---

## 1. Architecture map (verified)

### 1.1 The real pipeline paths today

```
PATH A: automated, "studio.make" (studio/make.py:110-140)
  topic
   └─ writers_room.run (studio/writers_room.py)               ← no resume; crashes on rerun (see §4)
       ├─ agents/creative.ideate → package → choose_concept    (Claude)
       ├─ agents/creative.research → verify_quotes → data_grounding.ground_dossier
       ├─ [packaging_stage → thumbnail_art]   only if thumb_grammar passed — make.py never passes it
       ├─ agents/creative.outline
       ├─ writing/lab.write          (bible.voice set → always, the only bible has one)
       │   (agents/creative.draft×3 + pick_best: dead in practice, only when bible.voice is None)
       ├─ loop ≤3: creative.edit_review + banned_phrase_hits + script_problems + creative.fact_check → lab.revise
       └─ creative.direct_voice → directed_script.json
   └─ backend.run(shotlist_mode="director") (studio/backend.py:158-402)
       voice (agents/voice + providers TTS, CachedTTS)
       → editorial.context.build_story_context → agents/director.direct ×2 → pick_shot_list
       → editorial.annotate → editorial.grammar.realize → music.section_moods
       → agents/router.route → agents/assets.produce_assets (jobqueue; archivist; sourcing.agent; parallax; finish)
       → [music.snap_cuts] → sound.plan_sound → sound.render_sound (music.py synth/library) → audio.mix (ffmpeg)
       → captions.plan_captions → render.build_plan → render.render (Remotion)
       → agents/final_qc → contact sheets → judges.watchability → agents/critic → critic_notes.md
   └─ make.brand_thumbnails (packaging/brand/thumbnail_render)

PATH B: script only, "python -m studio.script_engine run" (studio/script_engine/__main__.py)
  topic → angle.py → author.py (research, beats, single author, blind A/B vs generic, rubric) → factcheck/gate.py
  → STATUS.md + final.txt + final_display.txt          ← dead end: no adapter to DirectedScript / backend

PATH C: what shipped, "examples/ep01_airline_bank/make_v8.py <work> --score --render"
  words.json + vo.wav (made by hand elsewhere) + real/manifest.json (hand-sourced) + plates/*.jpg (hand-generated)
  → 85 hand-written Shot() calls anchored to phrases → captures (filing crops) → real_clip (treatment + ffmpeg)
  → captions (own aligner) → plan() → RenderPlan with StageStyle() → motion.carry/sequence/transition by beat id
  → [score.pipeline.score_episode] → render.render → own master() loudnorm → editorial.cut_qc.check_cut
  → thumbnail via a hand-written HTML template rendered with headless Chrome (make_v8.py:838-880)
```

Supporting CLIs: `studio.doctor`, `studio.diagrams`, `studio.brand_board`, `studio.notion_sync`,
`studio.editorial.qc_report`, `studio.sourcing.real_library`, `studio.sourcing.brokered`, `studio.lora.experiment`,
`studio.factcheck`, `studio.schemas.export`.

### 1.2 Data contracts actually flowing

| Contract | Producer | Consumer | Note |
|---|---|---|---|
| `DirectedScript` (schemas/voice.py) | writers_room (path A) | backend | script_engine never produces it |
| `final.txt`/`facts.json`/`angle.json` (script_engine/schemas.py, 30 models, not exported to `schemas/`) | script_engine | factcheck; humans | not a platform contract |
| `WordAlignment` words.json | agents/voice | backend, make_v8 | make_v8 uses a bare `[[w,s,e]]` list instead |
| `ShotList` (schemas/shotlist.py, 499 lines) | director | router/assets/render | make_v8 uses its own `@dataclass Shot` (make_v8.py:87-107) |
| `RenderPlan` ↔ `renderer/src/types.ts` | render.build_plan / make_v8.plan | Remotion | the TS mirror is hand-kept; only partly tested (tests/test_stage.py:150,239) |
| Rights ledger (SQLite) | assets, make_v8.ledger | render gate, credits | good: one implementation |
| Costs | `costlog.CostLog` (SQLite) **and** `script_engine.runtime.StageLedger` (costs.jsonl) | — | two cost ledgers |

### 1.3 Overlapping and duplicate systems (classification with evidence)

Legend: **ACTIVE** (on a production path), **DUP** (active but duplicates another), **LEGACY** (superseded, still
wired), **TEST-ONLY** (imported only by tests), **DEAD** (no importer, no test).

**Scripts: four writing systems, three banned-phrase lists, two research stacks**

| Module | Lines | Status | Evidence |
|---|---|---|---|
| `script_engine/author.py` + `angle.py` + `runtime.py` + `coverage.py` + `pairs.py` + `craft.py` + `text.py` | ~2,860 | ACTIVE (path B only) | last change 2026-12-18; docs/SCRIPT_PIPELINE.md calls it "the platform's script path"; no import from make/backend |
| `script_engine/engine.py` (the v2 committee) + `script_engine/voice.py` | 1,195 + 51 | **LEGACY** | "lost its blind tests 0–3 twice", runs only behind `--committee` (script_engine/__main__.py:13-15). Others import it only for `BudgetExceeded`, a 3-line exception (author.py:41, runtime.py:30, angle.py:30, factcheck/gate.py:17) |
| `writing/lab.py` | 502 | DUP (path A) | used by writers_room.py:80-84 whenever `bible.voice` is set; fixtures/channel_business.json has a voice |
| `agents/creative.draft`, `pick_best`, `DRAFT_ANGLES` | ~120 | **LEGACY** | reached only when `bible.voice is None` (writers_room.py:86-92); no bible in the repo takes that branch |
| `agents/creative.research` + `verify_quotes` vs `script_engine` research + `factcheck/gate.py` | — | DUP | two research and verification stacks with different providers (Claude web tools vs OpenRouter search) |
| Banned lists | — | DUP ×3 | `studio/craft/house_craft.yaml` `banned_phrases`; `script_engine/craft.py:78 BANNED`; `writing/lab.py:144 AI_TELLS`; plus `bible.banned_phrases` |
| Text metrics | — | DUP ×3 | `script_engine/text.diagnose`, `craft.lint`, `writing/lab` liveliness |

**Orchestration**

| Module | Lines | Status | Evidence |
|---|---|---|---|
| `make.py` | 170 | ACTIVE (path A) | the only topic→MP4 command; tests/test_make.py |
| `backend.py` | 439 | ACTIVE | one 245-line `run()` (complexity 22), no stage skipping |
| `writers_room.py` | 144 | ACTIVE | — |
| `pipeline.py` (VideoStateMachine) | 99 | **VESTIGIAL** | `send_back()` has one caller, backend.py:177, with reason `"re-run"`. `Issue.send_back_to` is set at 37 sites and read at **zero**. `STAGE_ARTIFACTS`/supersede never fire from QC |
| `jobqueue.py` | 98 | ACTIVE | asset jobs only |
| `examples/ep01_airline_bank/make_v8.py` | 955 | ACTIVE (it ships) | the de facto production orchestrator for the flagship |
| `examples/ep01_airline_bank/make.py` (v7) | 839 | **LEGACY** | 13 of its functions share names with make_v8's (at, find, captions, captures, credits, ledger, master, plan, sound, …); kept "reproducible" |
| `examples/{ai_short_miles,hybrid_short_united}/*` | 267 | LEGACY demos | — |
| `script_engine/runtime.Checkpoint` vs `store.ArtifactStore` | — | DUP | two persistence models: the first resumes (§4), the second does not |

**Audio: two complete stacks plus a third master**

| Module | Lines | Status | Evidence |
|---|---|---|---|
| `music.py` + `sound.py` + `audio.py` | 890 + 307 + 109 | ACTIVE (path A) | backend.py:30,40,291-300; ffmpeg sidechain plus `loudnorm`, **TP −1.0** (audio.py:12) |
| `score/` (cues, generate, fit, sfx, place, mix, loudness, qc, aio, pipeline) | 2,450 | ACTIVE (path C only) | imported only by make_v8 and scripts/build_sfx_kit.py; numpy ducking, BS.1770, **TP −1.5** |
| `make_v8.master()` / `make.master()` | ~15 each | DUP | a third and fourth loudnorm two-pass (make_v8.py:890-903, make.py:795-805) |

`score/` is the better system (best-of-N takes, judged, cached, ledgered). It should replace `music.py`/`sound.py`
on path A rather than live beside them.

**Thumbnails and packaging: eight ways to make a thumbnail**

| Module | Lines | Status |
|---|---|---|
| `packaging.py` (`render_thumbnail`, `variants`, `qc_thumbnail`) | 252 | ACTIVE via make.brand_thumbnails, thumbnail_render |
| `brand.py` (`ledger_plate`, `thumbnail_grammar`) | 237 | ACTIVE via make |
| `thumbnail_render.py` (route renderers) | 358 | ACTIVE via make |
| `thumbnail_art.py` (art director) + `packaging_stage.py` | 481 + 98 | **DORMANT**: writers_room calls it only with `thumb_grammar`, and make.py never passes one |
| `thumbnail_concepts.py` | 279 | **TEST-ONLY** (no production importer) |
| `slate_audit.py` | 147 | **TEST-ONLY** |
| `agents/creative.package` / `choose_concept` | ~80 | ACTIVE (titles) |
| make_v8 `THUMB_HTML` + headless Chrome (make_v8.py:838-880) | ~45 | ACTIVE: **this made the shipped thumbnail** (`out/ep01/thumbnail_v8.png`) |

**Visual identity: three identities, seven places**

| Where | What it says |
|---|---|
| `docs/QUALITY_RESET.md`, `styles/engraved-ledger.json`, `fixtures/channel_business.json` (`"style": "engraved-ledger"`, line 109), `art/finish.py`, `editorial/framing.py` | **Engraved Ledger**: rag paper `#EFE6D2`, ink `#1B1A17`, red `#B3362B`, Fraunces |
| `schemas/stage.py:24-32`, `renderer/src/kit/stage/tokens.ts`, `treatment.py` Grades, `docs/STAGE.md` | **Stage**: navy `#0E1520`, orange `#D9822B`, cream `#EDE3CF`, Archivo Black, Playfair, DM Sans |
| `styles/lamplight-vector.json` + 5 other cards | the ep01 v8 illustration plates |
| `properties/ledger-tales.json` (PropertyIdentity) | another palette and fonts set |

ep01 v8 loads the Engraved Ledger bible (make_v8.py:663) and then renders with `StageStyle()` defaults
(make_v8.py:687). That episode never read the bible's identity. The palette hex values are literals in at least 7
code files (`finish.py`, `framing.py`, `treatment.py`, `stage.py`, `tokens.ts`, the example builders, plus fixtures).
`stage.py` and `tokens.ts` are hand-mirrored.

**Other overlaps**

- **Seven cache implementations**: `CachedLLM` (data/llm_cache), `CachedTTS` (data/tts_cache), `score.generate`
  (data/music_cache), `sourcing.http` (data/http_cache), `editorial.vision_qc` (vision_cache), `mechanism.render`
  (content hash), `script_engine` `Checkpoint` and `RecordingLLM`, `music` `.analysis_cache.json`, and make_v8's
  JSON stamps. There is **no** cache for generated images, depth maps or rendered segments.
- **Nine ad-hoc HTTP clients** using `urllib` outside the polite, cached `sourcing/http.py`: verified_data,
  factcheck/net, agents/creative, notion_sync, providers/hosted, score/generate, script_engine/runtime,
  real_library (which has its **own OpenRouter chat client**, real_library.py:654, duplicating `OpenRouterLLM`), and
  doctor.
- **Component registry in three places**: `schemas/graphics.py` (props), `renderer/scripts/common.mjs:11-24`
  `KIT_COMPONENTS`, and `renderer/src/kit/index.tsx`.
- **Two cost ledgers** (CostLog SQLite vs StageLedger jsonl), **two budget exceptions** (`llm.LLMBudgetExceeded`
  vs `engine.BudgetExceeded`), and **three LLM env namespaces** (`STUDIO_LLM_PROVIDER`/`STUDIO_MODEL`,
  `STUDIO_CREATIVE_MODEL`/`STUDIO_PANEL_MODEL`, `STUDIO_PIPELINE_LLM`/`STUDIO_PIPELINE_MODEL_<ROLE>`).

### 1.4 Dead and dormant code list

| Item | Lines | Class | Action |
|---|---|---|---|
| `studio/agents/scout.py` | 75 | DEAD (no importer, no test) | delete |
| `studio/script_engine/engine.py` + `script_engine/voice.py` (+ committee-only models in script_engine/schemas.py) | 1,246 (+~150) | LEGACY | move `BudgetExceeded` into runtime; delete |
| `agents/creative.draft`/`pick_best`/`DRAFT_ANGLES` branch in writers_room | ~150 | LEGACY | delete with writers_room's script half |
| `studio/thumbnail_concepts.py` | 279 | TEST-ONLY | merge the useful checks into one packaging stage, or delete |
| `studio/slate_audit.py` | 147 | TEST-ONLY | wire into a publish gate or delete |
| `studio/founder.py` | 222 | TEST-ONLY (no CLI, no caller) | park |
| `studio/lora/*` + `schemas/lora.py` + `art/consistency.py` | 1,076 + 170 + 84 | DORMANT: there is no `adapters/registry.json`, so no adapter has ever existed | freeze; take it off the hot path (backend.py:248-250) |
| `studio/thumbnail_art.py` + `packaging_stage.py` | 579 | DORMANT (never enabled by make) | becomes the single packaging stage, or is deleted |
| `studio/pipeline.py` send-back machinery | ~60 | VESTIGIAL | replace with the run store (§7) |
| `examples/ep01_airline_bank/make.py` (v7) | 839 | LEGACY | delete; git keeps v7 reproducible |
| `examples/ai_short_miles`, `examples/hybrid_short_united` | 267 | LEGACY demos | move to `examples/archive/` or delete |
| `deliverables/` (45 files incl. old run summaries with absolute paths) | — | stale artifacts | move out of the repo |
| `studio/mechanism/` (Manim) | 427 | LEGACY-ish: the v7 path used it, Remotion `money_pipe`/`spine_diagram` replaced it in v8 | keep only if a stage still routes to it |

**Total: about 2,400 lines are deletable now and about 2,700 more are dormant (~15% of `studio/`), plus 1,100
lines in examples.** The music.py/sound.py vs score/ merge removes about 1,000 more.

---

## 2. What make_v8.py hand-builds that should be a stage

`examples/ep01_airline_bank/make_v8.py` is the real production spec. Every decision in it is one the platform
cannot make yet:

| Hard-coded in make_v8 | Where | Should be |
|---|---|---|
| 85 shots, each anchored to a phrase with a hand-set lead (`at(phrase, lead=0.08/0.25)`) | 184–395 | **Director stage** emitting a `ShotList` with phrase anchors (the backend already supports spans: backend.py:56) |
| Shot kind and component per line (19 `hero`, 19 `pipe`, 18 `doc`, 10 `photo`, 8 `plate`, 5 `chart`, 3 `full`, 2 `footage`) | same | Director plus a **variety budget** (§6.3) |
| Filing captures: 14 `JOBS` keyed to SEC files with exact quote phrases | 415–431 | **Evidence stage**: claims with `source_url` → `editorial/filing.capture` automatically, from facts.json |
| `SOURCE_OF` and the `SEC_*` citation strings | 111–115, 432 | the facts and claims ledger (script_engine facts.json already has the source per fact) |
| `MANIFEST` of real photos (sourced by hand into `real/manifest.json`) | 109 | **Sourcing stage** (`sourcing.agent`/`real_library`) output, which already writes ledger-ready sets |
| `PLATE_LIGHTS`: lamp positions in % of frame, named by hand per plate | 583–593 | `plate_depth` already finds windows; add lamp detection or have the plate generator return light positions |
| Illustration plates generated outside the pipeline (`plates/*.jpg`, `cost_log.jsonl`) | docstring | **Asset stage** with a style card + image cache |
| `CHAPTERS` (8 labels with anchor phrases) | 404–406 | from the script's act/section headings (script_engine beats already have acts) |
| `SCORE_SECTIONS` (12 sections × role × anchor phrase) | 702–713 | from script beats; `score.cues.sections_from_phrases` already exists |
| Continuity: `carry("s05")`, `sequence(["s14","s15","s16"])`, `transition("s06","iris")` | 690–696 | **Edit grammar stage** (`editorial/grammar.realize` exists for path A; extend it to Stage scenes) |
| Style: `StageStyle()` defaults, `caption_style="word_highlight"`, `burn_in_captions=True` | 685–687 | the bible (it currently contradicts it: house_craft says "Captions are editorial, not karaoke") |
| Treatment presets per shot (`preset="archive"`, `"photo"`, a crop string like `"1707:1280:(iw-1707)/2:0"`) | 539–566, 383 | `stage.placement` + `treatment` decision from the asset's metadata |
| Grade choice by date heuristic (`"19" in m.get("date")[:2]`) | 578 | treatment stage from the ledger's date |
| Caption line-breaking (≤5 words, punctuation) and its own `difflib` aligner | 608–650 | `captions.py` (which already has a caption planner and `time_display_words`) |
| `TAIL = 7.0` end-card hold, `FPS = 30`, CRF 16, `-preset veryfast` | 39–40, 565 | render profile in the bible |
| Master: `loudnorm` −14 LUFS / **−1.5 dBTP** (backend path uses **−1.0**) | 890–903 | one mastering function (score/loudness) |
| Thumbnail as an inline HTML/CSS string with a hard-coded colour `#D9822B` | 838–880 | the packaging stage |
| QC kinds mapping (`"punch" if s.punch else "graphic" …`) | 950–951 | derived from the plan |
| No-reuse rule as an `assert` on `src` only | 401–402 | a QC check plus a director constraint (§6.3) |
| `--check` printing shares by kind | 907–912 | the QC report |

A second episode today means copying 955 lines and editing about 400 of them. That is the single biggest blocker
to "the platform makes episodes".

---

## 3. Efficiency

### 3.1 Test suite

Measured: `pytest --durations=60`, **816 passed in 794 s** (with other agents loading the 4-core box). The
owner sees about 450–500 s on a quieter machine.

| Test | Time | Root cause |
|---|---|---|
| `test_backend_integration::test_pipeline_to_render_plan_offline` | **298.9 s** (38% of the suite) | runs the real 656 MB **DA3-Large depth model** on every still (parallax.py:34-39 picks DA3 whenever `data/da3mono_large_fp16.onnx` exists) |
| `test_captions::test_render_plan_carries_*` ×2 | 44.5 s, 41.7 s | same: cProfile shows 18.3 of 25.3 s in `onnxruntime.run` via `parallax.estimate_depth` |
| `test_brand::*build_plan*`, `test_generated_stills_*` | 40.2 s, 42.7 s | same |
| `test_mechanism::test_build_plan_renders_the_clip_into_the_stage` | 42.1 s | same, plus Manim |
| `test_motion::test_pre_v26_plan_renders_pixel_identical` | 31.5 s | a real Remotion render |
| `test_sourcing::test_without_deferral_*`, `test_fallback_chain_*` | 27.9 s, 24.9 s | depth + parallax on fallback stills |
| `test_openrouter::test_errors_and_limits` | 15.0 s | **real `time.sleep(3)+sleep(12)`**: 402 is in `TRANSIENT` and `RETRY_PAUSES=(3.0, 12.0)` is not patched (llm.py:417-438) |
| `test_spine_diagram`, `test_money_pipe`, `test_motion_arrival` | 13.5, 16.6, 11.7 s | real renders |

Experiment: the same slow files with `STUDIO_DEPTH_MODEL=data/midas_small.onnx` (no code change):
`test_backend_integration` drops from **298.9 s to 42.5 s**, and each build_plan test from **~40 s to ~6.7 s**.
Those 125 tests went from about 560 s to 144 s. **The full suite with only that env var set: 794 s → 370 s**
(815 passed; the 5 failures are in `test_spine_diagram`/`test_stage` from another agent's uncommitted spine-diagram
work, and one of them, `test_python_and_renderer_tokens_agree`, is the hand-mirrored stage.py↔tokens.ts drifting
live).

Fixes, in order:
1. **conftest autouse fixture**: set `STUDIO_DEPTH_MODEL` to a stub (or monkeypatch `parallax.estimate_depth` to
   return a flat or gradient array) and patch `OpenRouterLLM.RETRY_PAUSES = (0, 0)`. Measured with only the env-var
   half of this: 794 s → 370 s. A flat stub plus the sleep patch should land at **about 250–300 s**. This is
   about 10 lines of code.
2. **Markers**: `@pytest.mark.render` (anything that spawns node/Remotion, Manim or ffmpeg encodes) and
   `@pytest.mark.model` (real ONNX). Default `addopts = -m "not render and not model"`, and run them in a nightly
   job. There are 2 skip markers in 76 files today and no custom markers. Expected: **under 100 s** for the inner loop (the render tests alone are about 120 s).
3. **Parallax in tests**: render at 480×270 and 0.5 s (the tests assert on plan structure, not pixels).
4. **pytest-xdist** (`-n 4`, not installed): tests are mostly `tmp_path`-isolated. Hazards first:
   `test_backend_integration` writes to the real `renderer/public/videos/<VID>` (line 29), and the ONNX session uses
   `intra_op_num_threads = cpu_count` (parallax.py:46), which oversubscribes under xdist. With fixes 1–3 in place,
   xdist gives about 2.5× on 4 cores (**about 40 s**).
5. Per-process RSS is **2.6 GB** (seen in `ps`), from DA3. Fix 1 removes it too.

### 3.2 Render time and caching across re-renders

- Measured from `render*.log` for ep01 v8 (511 s, 15,335 frames at 1080p30, concurrency 3 on 4 cores): **1,696 s
  on a quiet box (about 3.3 min of render per video minute, ~9 fps)** and **3,230 s under contention (6.3 min per
  minute)**. The 2026-12 MORNING_REPORT figure of 2.9 fps is older. Bundling is cached (3.2 s).
- The night of Dec 17–18 rendered the full 8.5-minute cut **4 times** (render1–4 logs), about 2.5 hours of CPU, to
  fix individual shots.
- **There is no segment cache.** Every render redraws all 15,335 frames. `render.mjs` supports `--frames A-B`,
  but nothing renders per beat and concatenates.
- `render.build_plan` **deletes and re-copies all staged media** on every build (`shutil.rmtree(stage)` at
  render.py:163-166). Staging goes into the shared `renderer/public/videos/<video_id>`, and `make.py` defaults
  `video_id="v-0001"`, so **two concurrent runs clobber each other's media**.
- Path C caches graded clips by a JSON stamp (make_v8.py:546-548). The stamp has a manual `"v": 8`, no source-file
  hash and no treatment-code version. `stage_photo` caches by existence only (make_v8.py:577), so a changed grade is
  silently stale.
- **Depth maps are not cached** (5–18 s per still with DA3), and generated images have no cache
  (providers/openrouter_image.py, hosted.py and comfyui.py contain no cache), so a rerun pays again.

**Build:** a per-beat segment render keyed by `sha256(beat JSON + referenced media hashes + renderer bundle hash)`,
concatenated with ffmpeg's concat demuxer (same codec settings, no re-encode). A one-shot fix then re-renders about
6 s of video, not 511 s. Expected: **a 20–80× faster iteration loop**. Effort: M. This is the single largest
efficiency win in the repo.

### 3.3 LLM efficiency

- **No prompt caching anywhere** (`grep cache_control` finds nothing). The director sends `renderer/KIT.md`
  (30 KB, about 7.5k tokens) plus rules on every call (agents/director.py:139) ×2 variants + pick. The script
  engine resends the facts file to 4 judge families × both orders × N rounds. Anthropic prompt caching on the
  stable prefix (system + KIT + facts) cuts input cost about 90% on repeats. OpenRouter passes `cache_control`
  through for Anthropic models.
- `CachedLLM` covers only `("sourcing.queries", "sourcing.rank", "editorial.context")` (llm.py:510). The
  writers' room is uncached and has no checkpoints, so **a crash during script revision re-buys ideation,
  packaging, research and every draft**.
- `ClaudeLLM.structured` **does not retry transient errors**: `RateLimitError` is re-raised and every
  `APIStatusError` becomes `RuntimeError` (llm.py:288-292). `OpenRouterLLM` retries. The two providers fail
  differently.
- The validation retry resends the full history, thinking blocks included (llm.py:309-316). That is correct for the
  API, but it doubles the cost of an invalid answer. `max_tokens=64000` is fixed for every call (llm.py:278).
- Cost: **two ledgers** (SQLite `costs` and `script_engine` `costs.jsonl`) and a process-global `_SPENT` guard.
  There is no per-run "what did this video cost end to end" view across paths A and B.
- `real_library.py:654` has its own OpenRouter client, outside the budget guard and the cost log.

### 3.4 Network, downloads and disk

| Path | Size | Ignored? |
|---|---|---|
| `data/music_cache` | **1.9 GB** | yes |
| `data/da3mono_large_fp16.onnx` | 656 MB | yes (`data/*.onnx`) |
| `data/http_cache` | 43 MB | yes |
| `data/tts_cache` | 34 MB | yes |
| `data/ep02_real`, `data/ep02_real_auto`, `data/sfx_kit` | 20 MB | **NO**: `git status` shows `?? data/`; one `git add .` commits downloaded third-party media to a public repo |
| `out/` | 2.6 GB (ep01 1.5 GB, audio_demo 764 MB) | yes |
| `renderer/node_modules` | 715 MB | yes |
| `.git` | 28 MB, all **loose objects** (2,695, 0 packs) | run `git gc` |

There is no eviction policy on any cache (the music cache alone is 1.9 GB). `sourcing/http.py` is good (per-host
politeness, breaker, record/replay, TTL). Nine other modules bypass it (§1.3).

---

## 4. Reliability

### 4.1 Checkpointing and resumability (container restarts have killed runs twice)

| Stage | Resumes? | Evidence |
|---|---|---|
| script_engine angle/script/factcheck | **Yes**: `Checkpoint.step` with atomic tmp→replace (runtime.py:199-222) | the one good pattern in the repo |
| writers_room (path A script) | **No, and a rerun crashes** | `sm.create(video_id, …)` at writers_room.py:49 is an unguarded INSERT. Verified: a second call raises `IntegrityError: UNIQUE constraint failed: videos.video_id` |
| backend voice | partial | `CachedTTS` avoids paying twice, but the stage reruns |
| backend director | **No** | 3 Claude calls (2 variants + pick) are uncached and redone on every rerun |
| backend sourcing | partial | HTTP and rank caches; downloads are redone |
| backend generated images | **No** | paid again |
| backend render | **No** | full re-render (§3.2) |
| make_v8 | partial | clip stamps; captures cached in `evid/`; the score reuses `choices_judged.json` |
| score | yes | per-take cache in data/music_cache |

`backend.run` handles a rerun by `send_back(vid, Stage.voice, "re-run")` (backend.py:174-177), which supersedes
everything and starts again. The state machine records stages but never skips one.

### 4.2 Error handling and idempotence

- 62 `except Exception` sites, 42 of them with `noqa: BLE001`. Most are deliberate ("advisory, never fails the
  run"), but failures are only logged, not recorded into a run report the owner reads.
- QC is report-only. `final_qc` sets `send_back_to` on issues and nothing consumes it; `report.passed=False`
  only skips `sm.advance`. The run still writes `run_summary.json` and the MP4 as if done.
- `subprocess.run` without `check=` at 23 sites (ruff PLW1510). For example, make.py:73 calls ffprobe without a
  check, so `float(dur or 2)` silently invents a 2 s clip.
- `make.py` and `writers_room` write outputs non-atomically. Only script_engine uses tmp→replace.

### 4.3 Provider swappability by env var

The image, video and TTS swap is clean (`studio/providers/__init__.py`), and so is the LLM swap
(`STUDIO_LLM_PROVIDER`). But:
- **68 distinct `STUDIO_*` variables** are read in code, and only **24** are documented in `.env.example` and
  `docs/KEYS.md`. `studio/config.py` (58 lines) only loads `.env`; it is not a registry.
- Three LLM configuration namespaces (§1.3). `STUDIO_PIPELINE_LLM` defaults to openrouter while
  `STUDIO_LLM_PROVIDER` defaults to anthropic-if-credentials, so path A and path B can silently use different
  providers for the same video.
- Hard-coded machine paths: `renderer/scripts/common.mjs:9` (`/opt/pw-browsers/...` Chrome), and
  `renderer/package.json` `demo:assets` (`~/.venv/bin/python`).
- Undeclared dependencies: `scipy` (top-level import in score/mix.py, qc.py, sfx.py, loudness.py), `pyyaml`
  (craft), `fishaudio`, `whisperx`, `fal_client`, `rapidocr_onnxruntime`, `fontTools`. `pyproject.toml` lists 7
  packages. A clean `pip install -e .` cannot import `studio.score`.

### 4.4 Secrets and public-repo hygiene (URGENT section)

Scanned all 1,032 tracked files for API-key patterns (sk-, sk-or-, sk-ant-, AKIA, ghp_, xox, AIza, ntn_/secret_,
Bearer tokens), voice IDs, emails and absolute paths. **No committed credentials and no voice IDs**
(`FISH_VOICE_ID` is blank in `.env.example`). Cassette URLs are free of keys (`SECRET_PARAMS` works). The issues:

1. **URGENT: `data/` is not ignored as a whole.** Only `data/*.onnx`, `data/http_cache/`, `data/llm_cache/`,
   `data/tts_cache/` and `data/music_cache/` are listed. `data/ep02_real/`, `data/ep02_real_auto/` and
   `data/sfx_kit/` (downloaded third-party media and generator output, about 20 MB) show as untracked. Add `data/`
   (and `examples/pipeline_runs/*/preflight.jsonl`) to `.gitignore` before anyone runs `git add -A`.
2. `examples/pipeline_runs/*_v2/preflight.jsonl` (untracked) records **the OpenRouter account balance** on each
   run. Don't commit it to a public repo.
3. `studio/notion_sync.py:37-38` commits the **private Notion workspace's data-source IDs**. They are not
   credentials, but they identify the workspace. Move them to env vars.
4. **Third-party personal emails** in tracked cassettes, from archive.org uploader metadata
   (`fixtures/sourcing/cassettes/archive.org-*.json`: several gmail, protonmail and yandex addresses). It is public
   data re-published; scrub the `uploader` fields when recording.
5. Absolute container paths `~/studio/runs/...` in `deliverables/run_summary.json`,
   `deliverables/v11/*`, `deliverables/v12/*` (about 30 `asset_uri` values) and in `renderer/package.json`.
   Low risk; delete `deliverables/` from the repo.
6. `.git` has 2,695 loose objects. Run `git gc` (housekeeping only).

---

## 5. Code quality

- **Largest modules:** `script_engine/engine.py` 1,195 (legacy), `editorial/cut_qc.py` 1,192,
  `script_engine/author.py` 1,028, `music.py` 890, `sourcing/real_library.py` 862, `schemas/graphics.py` 843,
  `factcheck/gate.py` 795, `schemas/diagram_layout.py` 611, `llm.py` 615, `sourcing/agent.py` 604.
  Renderer: `SpineDiagram.tsx` 1,125, `common.tsx` 840, `GeoRouteMap.tsx` 807, `MoneyPipe.tsx` 772.
- **Complexity (ruff C901, 64 functions over 10):** `diagram_layout.layout` **56**,
  `sourcing/agent._source` **49**, `cut_qc.check_cut` **37**, `script_engine/text.diagnose` 28,
  `schemas/diagram.spec_errors` 28, `author.run` 23, `backend.run` 22, `sourcing/rank.rank` 21.
- **Lint (ruff 0.17.8, default plus extended rules): 661 findings**, 363 auto-fixable. They are mostly style
  (132 unsorted imports, 68 quoted annotations). Ones that matter: 13 unused imports (e.g. `script_engine/author.py:39`,
  `engine.py:24`, `real_library.py:31`), 2 unused variables (`cut_qc.py:1082 cap_samples`,
  `diagram_layout.py:610 prev`), a duplicate set item (`editorial/context.py:21` has `"and"` twice), 23
  `subprocess.run` calls without `check`, and 44 `zip()` calls without `strict=` (silent truncation on mismatched
  lists: the kind of bug that misaligns captions). The 28 B023 loop-closure warnings are false positives (the lambdas
  run immediately). There is no ruff config in `pyproject.toml`: add one and a pre-commit hook.
- **Types:** 80% of functions have fully annotated parameters and 85% have return types. That is good. No mypy or
  pyright is configured. `tsc --noEmit` on the renderer is **clean**.
- **Schemas:** `schemas/*.json` are **in sync** with the code (verified by re-exporting and diffing all 24; the drift
  test is test_core.py:162). The sprawl is elsewhere: `script_engine/schemas.py` (30 models) and the score
  dataclasses are not exported contracts. The renderer's `types.ts` is a hand mirror with partial tests. make_v8
  uses its own `Shot` dataclass instead of `ShotList`.
- **Docs drift:** docs/ARCHITECTURE.md still describes path A as the pipeline. It never mentions that the
  flagship is made by path C or that path B doesn't connect. `docs/MORNING_REPORT.md` is 893 lines of history,
  not documentation.

---

## 6. Quality systems

### 6.1 Every QC check

| System | Kind | Catches | Misses | Routes back? |
|---|---|---|---|---|
| `agents/final_qc` (path A) | code | rights_ledger, attribution, licence_review, sync (cut in word), sync_count, visual_cue, source_mix, graphic/text share, shot_length, hook_pacing, visual_change_rate, **shot_variety (>60% one shot type, minor)**, edit_grammar, graphic_provenance, graphic_figures, empty_chart, stand_in_media, watermark, duplicate_in_channel, loudness, true_peak, black/dead frames, slide_detector, voice_cut_off, duration | template repetition, legibility, captions, number sync | sets `send_back_to`; **nothing reads it** |
| `agents/final_qc.check_relevance` / `judges` | vision LLM | frame vs line relevance | anything between sampled frames | no |
| `agents/critic` | triage + vision ≤8 frames | stand-ins, weak matches, static holds, **runs of the same picture kind**, style drift | — | writes critic_notes.md (human) |
| `agents/visual_qc` | code | per-asset blur, size, dHash | "VLM check not run" | asset fallback only |
| `editorial/cut_qc` (path C only) | code + OCR | **asset_reuse (same source)**, visual_reuse (dHash), empty_graphic, blank_entry, too_short, legibility, skinny_bars, graphic_fill, captions, caption_sync/gap/reading, number_sync, document_hold, black_open, silent_tail, motion_artifacts, script_drift | template repetition; tuned on the "ep01 v6 beige paper look" (its docstring), so on the navy Stage it flagged **8 critical `empty_graphic` on every `hero_number`** (out/ep01/ep01_v8_qc_report.md #1–8). These look like false positives from paper-tuned edge thresholds | exit code 1 only |
| `editorial/vision_qc` | vision LLM (Haiku) | fit, contradiction, phone legibility, aesthetic, AI slop | — | report |
| `score/qc` | code | loudness, spectrum, tempo/key, loop-paste, vocals, beat alignment | — | take selection (good: it routes) |
| `motion.check_motion` | code | motion continuity warnings | — | printed |
| `packaging.qc_thumbnail`, `thumbnail_render.critique_renders`, `thumbnail_art.judge` | code + vision | 168 px legibility, contrast, distinctness | — | finalist selection (routes) |
| `slate_audit` | code | channel repetitiveness (monetisation risk) | — | **not wired** |
| `factcheck/gate` | LLM + code | every claim, number and quote vs evidence | — | LOCKED/BLOCKED status (good) |
| script_engine rubric, A/B, coverage, lint | LLM + code | hook, turns, stakes, beat coverage, banned phrases | — | revise loop (routes) |
| `craft.lint`, writers_room `script_problems`/`banned_phrase_hits` | code | banned phrases and rhythm | — | revise loop |
| `ledger.gate` | code | no render without rights | — | hard stop (good) |

Pattern: **the script and audio QC loops close** (findings drive a revise or a re-pick). **Video QC does not.** It
writes reports for a person, two visual QC suites live on different paths with different thresholds, and neither
feeds the director.

### 6.2 Style library: one source of truth?

No. There are three identities (§1.3) across the bible (`ChannelBible.brand/palette/typography/visual_style/style`),
7 `StyleCard`s (`styles/*.json` via `art/library.py`), `PropertyIdentity` (`properties/`), `StageStyle`
(`schemas/stage.py` ↔ `tokens.ts`), treatment `Grade` presets (`treatment.py`), finish blocks (`Brand.finish` and
`StyleCard.finish`), and `art/theme.theme_for` merging bible and card at render time. Plus `house_craft.yaml`
`visual_grammar`, which is prose and never read by code (only its presence is checked: craft/__init__.py:22).

**Target:** one `Identity` file per channel (palette tokens, type roles, stage, grade, finish, caption policy,
plate style card), generated into `tokens.ts` at build time. Delete the hex literals from code.

### 6.3 Is visual VARIETY enforced? No. This is why graphics feel reused.

What exists:
- `cut_qc.asset_reuse` and `visual_reuse`: the same **source file or near-identical frame** in two beats
  (cut_qc.py:210-253). make_v8 asserts unique `src` (make_v8.py:401-402).
- `final_qc` `shot_variety`: fails only if **more than 60%** of beats share one `shot.type`, at severity minor
  (final_qc.py:325-330). On Stage episodes almost every beat is `motion_graphic`, so this check is blind to
  component repetition.
- The critic's triage notes "runs of the same kind of picture".

What ep01 v8 actually is (from `make_v8.py --check`, 85 shots, 511 s):

| Component | Shots | Screen time |
|---|---|---|
| money_pipe | 19 | 154 s (30%) |
| doc_quote | 18 | 121 s (24%) |
| hero_number | 19 | 94 s (18%) |
| photo_prop | 9 | 40 s |
| illustration_plate | 8 | 37 s |
| real photo or footage full-bleed | 5 | 25 s (**5%**) |
| bar_chart, comparison, timeline, title_card, portrait_frame | 7 | 41 s |

**Three templates are 56 of 85 shots and 72% of the runtime.** A `hero_number` appears every 27 s on average.
Each picture is unique, so the asset check passes, but the **template** is identical every time. The house
visual grammar *mandates* this: "One SPINE diagram per episode … modified in every act" and "A home base: the
document desk. Every act starts or ends there" (house_craft.yaml:215+), with no cap.

**Build a variety budget, enforced in two places:**
1. **Director constraint** (prompt plus validator on the `ShotList`): per component, a maximum share of runtime
   (e.g. spine ≤ 20%, doc ≤ 15%, hero_number ≤ 8 per 10 min); no component more than twice in any 5-shot window;
   a minimum share for real media (e.g. ≥ 25%, the QUALITY_RESET "archive is the moat" principle); and at least N
   distinct components per act. Each recurring device gets an explicit budget of appearances.
2. **QC check `template_repetition`** (code, on the render plan): component histogram, sliding-window repeats, and
   a layout fingerprint (component + prop keys + pill/sub pattern), so two `hero_number`s with the same pill/sub
   shape count as one visual. Run a cross-episode version against past plans in the run store, so ep02 doesn't
   reuse ep01's look of the month. `slate_audit` (already written, unwired) belongs here at the channel level.
   **Route it back to the director**, not to a person.

---

## 7. Prioritized refactor plan

Effort: S (≤ 1 day), M (2–4 days), L (1–2 weeks). Impact is on the owner's goals: better episodes, faster, with no
lost runs.

### P0: this week (hygiene and speed; low risk)

| # | Do | Effort | Impact |
|---|---|---|---|
| 1 | `.gitignore`: add `data/`, `examples/pipeline_runs/*/preflight.jsonl`, `out/`. Move Notion IDs to env. Delete `deliverables/`. Scrub uploader emails from cassettes. `git gc` | S | Prevents leaking third-party media and account data from a public repo |
| 2 | Test speed: conftest stubs depth and retry sleeps; add `render` and `model` markers; `addopts -m "not render and not model"`; add pytest-xdist | S | Suite **~500 s → ~60–120 s** |
| 3 | Delete dead and legacy code: scout, engine.py committee (keep `BudgetExceeded`), the creative.draft branch, examples v7 `make.py` and the shorts demos | S | −2,400 lines; one fewer script system to reason about |
| 4 | Declare dependencies (scipy, pyyaml, optional extras for fish, whisperx, fal, rapidocr, fonttools); add a ruff config and pre-commit; fix the 13 unused imports, 2 unused variables, the duplicate set item and `subprocess` `check=` | S | A clean install works; fewer silent errors |
| 5 | Guard `writers_room` `sm.create` (the rerun crash) and make `render.build_plan` staging per-run and incremental (no `rmtree`, no shared `v-0001`) | S | Reruns stop crashing; concurrent runs stop clobbering each other |

### P1: the platform spine (the work that makes ep02 a command, not a copy)

| # | Build | Effort | Impact |
|---|---|---|---|
| 6 | **Run store + single orchestrator with a stage DAG.** One `studio run <topic>` with stages `angle → research → script → factcheck → voice → direct → source → generate → edit_grammar → score → plan → render → qc → package → publish_kit`. Each stage declares typed inputs and outputs (pydantic), is keyed by `hash(inputs + stage code version + config)`, writes atomically (generalise `script_engine.Checkpoint`), and is skipped when its key exists. QC findings carry `send_back_to` and **the orchestrator executes it** (bounded retries per stage, then escalates). Replaces make.py, writers_room, the backend.run monolith and pipeline.py | L | Restart-proof runs (no more lost overnight runs). A fix reruns only the affected stage. QC starts to steer |
| 7 | **Content-addressed cache** (one module): `cache.get_or_make(kind, key_parts, fn)` with sha256 keys, an atomic write, a size cap and LRU eviction, and stats in the run report. Move into it: LLM (all agents, with a creative variety `seed` in the key), TTS, music takes, HTTP, vision verdicts, **depth maps, generated images, graded clips, rendered beat segments** | M | No paid call or render is ever made twice. The 1.9 GB music cache gets eviction |
| 8 | **Segment render**: per-beat MP4 segments keyed by beat JSON + media hashes + bundle hash, concatenated with the concat demuxer. Run QC per changed segment | M | A one-shot fix takes seconds instead of 28–54 min |
| 9 | **One script path**: make `script_engine` (angle → author → factcheck) the only writer. Add an adapter `LockedScript → DirectedScript` (sections, delivery, SHOW cues, claim ids) and delete `writing/lab.py` and the writers_room script half. Move ideation/packaging to the packaging stage. Merge the 3 banned lists into house_craft.yaml | M | The blind-test winner finally makes videos; one place to make scripts better |
| 10 | **Promote make_v8 into stages** (the §2 table): phrase-anchored shot list from the director, evidence captures from facts.json, chapters and score sections from the beats, continuity in `editorial/grammar`, thumbnail in packaging. make_v8 becomes a 50-line fixture: a `ShotList` JSON with overrides | L | ep02 = `studio run`, with human overrides as data, not code |
| 11 | **One audio stack**: `score/` replaces music.py and sound.py on the main path; audio.py keeps only the ffmpeg I/O; one master function (choose −1.0 or −1.5 dBTP once) | M | −1,000 lines; the better scorer used everywhere |

### P2: quality systems that steer instead of report

| # | Build | Effort | Impact |
|---|---|---|---|
| 12 | **Variety budget** (§6.3): a director constraint plus a `template_repetition` QC with layout fingerprints, cross-episode via the run store, routed back to the director | M | Fixes the owner's top complaint (reused graphics) structurally |
| 13 | **One QC suite**: merge `final_qc` + `cut_qc` + `vision_qc` + critic into one registry of checks (`Check(id, kind=code/vision, stage_owner, severity, threshold_by_identity)`). Recalibrate the paper-tuned thresholds per identity (the `empty_graphic` false positives on the navy Stage) | M | Fewer false criticals; every finding has an owner stage |
| 14 | **One visual identity file** per channel → generated `tokens.ts` → used by treatment, finish, stage, captions and thumbnails. Pick Engraved Ledger **or** Stage for Line Item and record the decision | M | One look; no hex literals in code |
| 15 | **One packaging stage**: concepts (thumbnail_concepts) → art (thumbnail_art) → route render (thumbnail_render) → phone QC (packaging) → slate distinctness. Delete `brand.ledger_plate`, `make.brand_thumbnails` and the HTML thumbnail | M | −800 lines; thumbnails made by the platform, not by hand |
| 16 | **Publish kit stage**: YouTube description (hook line, chapters with timestamps from the plan, sources and credits from the ledger), tags, pinned comment, captions, 3 thumbnails for Test & Compare, and the end screen. There is no publish stage today (`Stage.publish` has no implementation) | S–M | "Published-ready" stops being a manual step |

### P3: hygiene and leverage

| # | Do | Effort | Impact |
|---|---|---|---|
| 17 | **LLM layer**: prompt caching on stable prefixes (KIT.md, facts, house craft); the same transient-retry policy for both providers; per-agent `max_tokens`; one cost ledger (drop `costs.jsonl`, keep SQLite with `run_id`); route `real_library`'s private client through `make_llm` | S–M | About −50–80% input cost on judge- and director-heavy runs; consistent failure behaviour |
| 18 | **HTTP**: everything through `sourcing/http.py` (politeness, breaker, cache, record/replay) | S | One network policy, offline tests |
| 19 | **Config registry**: one `settings.py` (pydantic-settings) declaring all 68 `STUDIO_*` variables with defaults and docs; `doctor` prints it; collapse the 3 LLM namespaces into per-role model settings | S | Swappability you can see; no silent provider split between paths A and B |
| 20 | **Freeze the dormant subsystems** (lora, founder, mechanism) behind optional extras and off the hot import path | S | Less to load, test and reason about |
| 21 | Split the complexity hotspots: `diagram_layout.layout` (56), `sourcing/agent._source` (49), `cut_qc.check_cut` (37) | M | Maintainability where the active work is happening |

### Suggested order

P0 (1–2 days) → #6 run store and orchestrator together with #7 cache (they are one design) → #9 one script path →
#10 make_v8 to stages, with #12 variety built into the director as it is promoted → #8 segment render → #11, #13,
#14, #15, #16 → P3. After #6–#10, the measure of success is that **ep02 is produced by `studio run` with an
overrides JSON, survives a container kill mid-render, and a one-beat fix re-renders in under a minute.**

---

## Appendix: how each number was measured

- Import graph: AST walk of all `.py` files (studio, scripts, tools, examples, tests); inbound edges classified as
  production, example or test.
- Last change: `git log -1 -- <file>`.
- Tests: `PYTHONPATH=. pytest -q --durations=60` → 816 passed, 793.8 s; whole suite again with
  `STUDIO_DEPTH_MODEL=data/midas_small.onnx` → 370 s. Re-run of the slow files with
  `STUDIO_DEPTH_MODEL=data/midas_small.onnx` → 144 s for 125 tests (test_backend_integration 42.5 s).
  cProfile of `test_captions::test_render_plan_carries_emphasis_and_preset`: 18.3 s of 25.3 s in `onnxruntime.run`.
- Render: `render2.log` / `render4.log` in the ep01 v8 work dir: 15,335 frames in 1,696 s and 3,230 s.
- Variety: `make_v8.py <work> --check` (read-only), shots grouped by component.
- Lint: ruff 0.17.8 installed to a scratch dir (not the venv); `ruff check studio scripts tests examples tools`.
  Complexity with `--select C901`.
- Schemas: `export_all()` diffed against all 24 `schemas/*.schema.json` → no drift.
- Secrets: regex scan of `git ls-files` for key prefixes, emails, UUIDs, voice IDs and absolute paths.
