# Architecture (Phase 1–2 build)

The spec's rule: **the audio drives the timeline**. Everything downstream of the voice is
positioned by word timestamps, and the final video is a deterministic render of one JSON file.

```
idea → packaging → research → (verify quotes) → outline → drafts ×3 → judges (round robin)
     → edit review → fact check → voice direction                         [studio/agents/creative.py]
directed script ──► Voice (TTS per line, trim, word timing) ──► vo.wav + words.json
                                                                           [studio/agents/voice.py]
words.json ──► Director ×2 variants ──► judge picks ──► shot list (beats = word ranges)
                                                                           [studio/agents/director.py]
shot list ──► Router (budget, real-entity rule, i2v → still+parallax) ──► asset jobs
                                                                           [studio/agents/router.py]
asset jobs ──► job queue ──► Archivist / image / i2v / coded graphic, with fallback chain,
               Visual QC, rights-ledger entry per asset                    [studio/agents/assets.py]
music bed + VO ──► sidechain duck, loudnorm −14 LUFS / −1 dBTP             [studio/audio.py]
shot list + ledger gate ──► render plan ──► Remotion ──► mp4 + captions    [studio/render.py, renderer/]
mp4 ──► Final QC (ledger, cuts inside words, pacing, variety, loudness, black frames)
                                                                           [studio/agents/final_qc.py]
```

## Contracts (get these right first)

| Contract | Where | Notes |
|---|---|---|
| Shot list | `studio/schemas/shotlist.py`, `schemas/shot_list.schema.json` | Beats reference **word index ranges**; `resolve_timing()` derives start/end, cutting at the midpoint of the gap between words. Beats must cover the narration contiguously. `real_entity` shots can never be generated. |
| Word alignment | `schemas/voice.py` | `words.json`. Method recorded (`chunked-tts+syllable-weight` today; Fish/WhisperX later). |
| Rights ledger | `studio/ledger.py`, `schemas/ledger.py` | One entry per asset. `gate()` refuses to render any beat without an entry, a mismatched file, or a generated asset without its generation record. CC-BY needs attribution; third-party needs a source URL. |
| Render plan | `schemas/render_plan.py` ↔ `renderer/src/types.ts` | Frames, not seconds. The only thing Remotion reads. |
| Stage outputs | `studio/run/contracts.py`, `studio/run/store.py` | Each stage's typed output (files as `Artifact` path + sha256), written atomically to `<run>/stages/<name>/output.json`; the key is a hash of the stage, its settings and its inputs, so a resume skips what is unchanged (docs/RUN.md). |
| Artifacts | `studio/run/artifacts.py` | Typed intermediates of the make stages: versioned JSON + SQLite row with sha256 and parent versions; reads run `schemas/migrations`. A stage rerun supersedes its own kinds. |
| Costs / scores | `studio/costlog.py` | Every model call and asset logs USD from video one. Judges log pairwise preferences. |

All JSON Schemas are exported to `schemas/` (`python -m studio.schemas.export`; a test fails if
they drift from the code).

## Orchestration

- `studio/run/orchestrator.py`: the one orchestrator. It runs a stage DAG over a run directory: resume after a
  kill, content keys, QC send-backs routed to the owning stage (bounded by `max_iterations`, then NEEDS_REPAIR
  for a person), budgets, one orchestrator per run (lock). Two DAGs: `run/pipeline.py` (the target pipeline,
  `python -m studio run`) and `run/make_pipeline.py` (room → backend → thumbnails → review, `python -m studio make`).
  This replaced the per-video state machine (`studio/pipeline.py`) and the standalone store (`studio/store.py`).
- `studio/run/jobqueue.py`: SQLite queue with priorities, retries and a dead-letter state for the jobs inside a
  stage (asset production). Any worker is a handler for a job kind; a restarted stage abandons a killed
  attempt's jobs.
- `studio/providers/`: the image, video, TTS and music back ends, chosen by env var:
  - `STUDIO_IMAGE=placeholder|fal:<model>`
  - `STUDIO_VIDEO=none|fal:<model>`
  - `STUDIO_TTS=espeak|fish`

  Swapping a provider changes no agent code.

## Visual side

- `studio/parallax.py`: 2.5D parallax from a single still, using a MiDaS depth map plus OpenCV
  remap. This is the "probably more image-to-video" answer at near-zero cost; the router uses it
  whenever i2v is unavailable or over budget.
- `renderer/`: Remotion project.
  - Kit components: TitleCard, BigNumber, BarChart, LineChart, Timeline, Quote, Comparison,
    MapPins and BulletList. See `renderer/KIT.md` for props.
  - The renderer also handles camera moves on stills, overlays, credits, captions and
    transitions.
  - The Director prompt includes KIT.md, so the model writes props the kit understands.

## What is deliberately shallow

All 19 agents exist as roles, but several are a single prompt (Ideator, Packaging,
Outline, Editor) or a deterministic check (Visual QC without a VLM, Final QC). They share
one LLM interface (`studio/llm.py`). `FakeLLM` drives the tests, and `ClaudeLLM` uses
structured outputs, adaptive thinking, web search/fetch for research, refusal fallback
and cost logging. Making any one of them deeper is local to its function.

## v1.1: the creative layer (documentary, not slides)

v1.1 adds new optional fields to the contracts but changes no existing ones.
- 1.0 artifacts still load: `studio/schemas/migrations.py` upgrades them on read and never
  rewrites them on disk.
- The renderer draws a 1.0 plan pixel-for-pixel as before.

**Story first.**
- **Research and ideation.**
  - `Dossier.narrative`: actors, crisis moment, stakes, mystery, twist, timeline.
  - `Dossier.visual_evidence`: headline, filing, quote, photo and footage leads. Each is tied
    to a claim id and a source URL, and is dropped when its claim fails verification.
  - Ideation returns an angle and a one-line `emotional_promise`, and the packaging is derived
    from that promise.
- **Outline.** The outline follows `ARC_ORDER`: cold open, stakes, mystery, reveal,
  escalation, payoff, exit. Open loops are closed in order (`Outline.arc_problems()`).
- **Script.**
  - Every line carries a `SHOW:` cue (`visual_cue`), and every section has a stage and a
    `delivery`.
  - `script_problems()` flags more than one big number per section, sentences over 28 words,
    and missing cues.

**Timeline.** `ShotList.resolve_timing()` turns word references into times:
- **Cuts** snap to pauses (`cut_snap: pause`) or to the next stressed word (`stress`).
  `picture_offset` gives J/L cuts.
- **Sync points** (`land`, `highlight`, `reveal`, `hit`) put count-ups and marker sweeps on
  the spoken word.
- **Acts** start on a cut and carry a music mood.
- **Overlays** (`lower_third`, `number_callout`) and SFX anchor to words.
- **Energy:**
  - `high` beats form 3–4-shot runs.
  - `hold` beats let a reveal breathe.

**Visual priority.** The order is real media, then a stylized still in the channel's look
(`bible.visual_style`), then a coded graphic.
- A graphic sits over a `backdrop` (dimmed, optionally blurred media), never over flat black.
- The evidence kit: `headline`, `document`, `news_card`, `ticker` and `route_map`, plus
  `lower_third` and `number_callout` overlays on media beats.
- Typed props for every component are in `studio/schemas/graphics.py`; unknown props fail
  validation.
- The texture layer (grain, vignette, still drift, motion blur on fast moves) comes from the
  bible.

**Sound** (`studio/sound.py`):
- music changes per act, with a riser into each act and a sub drop on it
- whooshes on whip and crossfade cuts
- hits on reveals, kept at least 2.5 s apart
- room tone under everything
- music dips during deliberate silences of 1.2 s or more

The mix is side-chain ducked and normalised to −14 LUFS.

**Voice.**
- Fish is the default once `FISH_API_KEY` is set. It makes one call per section, with
  delivery and line direction as inline `[tags]`, and returns its own word timestamps.
- `STUDIO_ALIGNER=whisperx` adds forced alignment.
- espeak is marked test-only, and QC says so.

**Captions.** Long-form gets a clean `captions.srt` for YouTube (2×42 chars, 0.8–6 s cues,
nothing burned in). Shorts can use `--captions word_highlight --burn-in`.

**QC.**

| Check | Kind | Fails when |
|---|---|---|
| `text_card_share` / `graphic_share` | plan | over the bible's `visual_targets` (10% / 25%) |
| slide-frame detector (`studio/frames.py`) | rendered frames | slide-like frames are over 10% of runtime (blocker) |
| dead-frame detector | rendered frames | a black or empty run is ≥ 0.5 s |
| edit grammar | plan | high-energy runs average > 2 s per shot; holds < 2.5 s |
| `sync_count` | plan | a count-up does not land on a spoken word |
| `visual_cue` | plan vs script | a SHOW cue is neither honoured nor overridden with a reason |
| relevance (Claude vision, `judges.relevance`) | rendered frames | mean below `min_relevance` (needs credentials) |
| watchability (pairwise vs the bible's reference videos) | contact sheet | reported, not gating (needs credentials and references) |

## v1.2: autonomous sourcing and the strategic mix

```
Director ──(beat.source_class + source_reason)──> Router ──> Asset producer ──> render ──> Final QC
                                                    │             │
                                    caps hero ai_video by     real_broll / backdrop beats
                                    bible count + budget      └─> SourcingAgent
                                                                    1 queries   (Claude, or heuristic)
                                                                    2 library   (reuse before search)
                                                                    3 search    (providers in parallel)
                                                                    4 licence + blocked-host filter
                                                                    5 previews  (round-robin budget)
                                                                    6 technical (size, blur, portrait,
                                                                                 watermark, duplicate)
                                                                    7 rank      (Claude vision, or heuristic)
                                                                    8 confirm licence (second check)
                                                                    9 download → library → ledger entry
```

**Source class.** Shot list 1.2 adds `source_class` (`real_broll`, `ai_still`, `ai_video`, `graphic`,
`evidence`) and a one-line `source_reason` per beat. Older lists migrate and get the class inferred
from the shot type. The Director's rules carry the bible's mix targets (`ChannelBible.source_mix`).

**Fallbacks.** Each beat falls back `real_broll → ai_still (styled) → graphic`. Every step is logged as
`{beat, from, to, reason}` in `run_summary.fallbacks`. A beat about a real, named entity skips AI stills,
because generated images of real brands and people are never allowed. Hero `ai_video` beats are capped
by count and budget in the router, and without a video provider they become a still plus parallax, with
the reason logged.

**Licences.** A candidate whose licence can't be read from the provider's own metadata is dropped before
its preview is fetched. Licence status is one of:
- `confirmed`: a catalogue-wide licence (Pexels, Pixabay), or Wikimedia metadata cross-checked against
  the file page's licence templates.
- `lead`: Library of Congress, NASA or Internet Archive rights statements. Usable in a draft, but the
  ledger entry carries a `review_note` and the QC lists it for a person to verify.
- `unconfirmed`: never used. The `LedgerEntry` validator rejects it.

Each sourced ledger entry records provider, asset id, creator, licence and terms URLs, restrictions,
content SHA-256 and retrieval time, before render. Downloads from YouTube, TikTok, Instagram, Facebook,
X, Vimeo and Dailymotion are blocked in the HTTP layer, including after redirects. Beats that ask for
news footage are flagged "needs licensed news clip" and fall back to the evidence kit.

**Library.** `library/library.json` holds every accepted asset with its tags, queries, a 256-d hashed
text embedding (swap in a real embedder behind the same interface), its SHA-256, its dHash, and where
it was used (`used_in`). Search checks the library first. A duplicate (same hash, provider id, or
near-identical picture) is stored once. Reuse within a channel is refused unless the bible allows it.

**QC additions.** These checks were added to the final QC:
- source mix against the bible's ranges
- watermark and logo detection on every sourced file (a heuristic text-stroke detector, plus the Claude
  vision judge when credentials exist)
- duplicate check against the channel's past videos
- licences to verify
- the relevance judge, which now sees each shot's source class

**Record / replay.** `STUDIO_SOURCING_HTTP=record` saves every request (secrets excluded from the
keys) to `fixtures/sourcing/cassettes`. `replay` runs the whole agent offline (the tests use it); `cache` replays and goes live only on a miss.

## v1.3: editorial intelligence, art direction, captions, provenance, critic

```
story.json or build_story_context ──> StoryContext (subject, era, places, entities + aliases + visual signatures)
                                          │
Director (editorial thinking) ──> shot list ──> annotate(): EditorialNote per beat
                                                 purposes · media_role · subject · relation · why · reveal_delay
                                          │
           ┌──────────────────────────────┼─────────────────────────────────┐
     SourcingAgent                  asset producer (stills)              captions.plan_captions
     subject-first queries          style card → ImageBrief →            off / emphasis / subtitles /
     editorial_gate (names the      compile_request (model dialect,      word_highlight; emphasis =
     entity, subject nouns, era)    endpoint, price) → provider          key number or reveal, never
     best_window() on clips         records brief + plan per beat        where a graphic says it
     source_audio kept                                                    │
           │                                                             render plan 1.2
     sound: footage ambience (judged per clip, J-cut on establish,       caption_preset · emphasis ·
     lifted in pauses)                                                   graphics treatment (theme_for)
                                                                          provenance tags
                                          │
     final QC (graphic_provenance; ratios advisory with a repair) ──> critic: triage → ≤8 frames to vision → notes
```

**Editorial layer (shot list 1.3).**
- `ShotList.story` describes the whole video.
- `Beat.editorial` carries purposes and a media role:
  - purposes: evidence, explain, establish, introduce, anticipation, reveal, emotion, humor,
    metaphor, transition, reinforce
  - media role: `authentic_evidence`, `contextual` or `illustrative`

These are concepts the Director reasons with, not mandatory fields: `annotate()` fills gaps
heuristically. Asset 1.3 adds:
- `depicts`: what the sourced media actually shows
- `why`: why this pick
- `clip_in`: which part of the clip is used
- `source_audio`: the clip's own sound

**Relevance by specificity.** `editorial_gate` rejects a candidate before ranking when:
- an evidence beat's media doesn't name the entity (without vision)
- the beat's subject nouns are missing from the title or tags
- it is more than 20 years from the beat or story era

On the airline video it rejected:
- a 1960s Saudi terminal for "United is burning cash"
- a 1900s diplomat photo for "Wall Street"
- the X-15 rocket plane for "planes"

**Mix and pacing are guidance.** Ratio, cut-rate and shot-length checks are `advisory`, and each
issue carries a `repair`. Hard failures stay hard: rights, sync, dead frames, slides, watermarks,
relevance and unsourced data.

**Style library (`styles/`, `studio/art`).** A `StyleCard` covers:
- family, audience experience, palette, composition and camera
- characters, motion, how media combine
- a prompt recipe, models by role (hero, bulk, edit, vector, i2v, utilities, with price and "verify" notes)
- consistency mechanisms, LoRA notes, typography (with a caption preset), graphics treatment and sound
- study-only references and counterexamples, strengths, weaknesses, cost per video

Library operations:
- `adapt()` and `blend()` make new cards with `parents`.
- `invent()` asks the LLM for one from a property brief.
- `brief_for()` writes an `ImageBrief` per beat: what it communicates, why an image, subject,
  focal point, quiet zone for type, layers for parallax, continuity, avoid.
- `compile_request()` turns it into a model's dialect:
  - FLUX gets positive-only phrasing
  - Recraft gets a `style_id`
  - GPT Image gets an explicit quality
  - edit models get references
  - i2v gets a motion-only prompt
- `plan_consistency()` picks the cheapest mechanism that holds: prompt recipe, style reference,
  character sheet, or a custom LoRA once volume justifies it.

**Captions.** Full closed captions always ship (`captions.srt`, `captions.vtt`). What is burned in
is decided per video and per moment:
- long-form gets only sparse emphasis (a key number or a reveal, at least 14 s apart for an
  authentic-led property, never over a graphic that already shows it)
- Shorts get word-highlight captions
- `--burn-in` gives full subtitles

The renderer's `EmphasisCaptions` has five presets: documentary, editorial, playful, clean, kinetic.

**Graphics theming and provenance.** `theme_for(bible, card)`:
- The bible's palette and type are the property's identity.
- The card fills them where the bible is at house defaults, and always supplies the graphics
  treatment (line weight, corner radius, motion).
- Light-ground styles wash backdrops toward paper rather than black.

`Graphic.provenance` is inferred: `sourced`, `unsourced`, `illustrative` or `recreated`.
- Illustrative and recreated graphics are tagged on screen.
- Unsourced figures are a major QC issue with a repair ("verify and cite, or mark illustrative").

**Sound.** The sourced clip's own audio is judged locally:
- near-silent, clipped or music-like audio is skipped
- the rest becomes an ambience bed under its shot, pre-lapped into establishing shots (J-cut) and
  lifted where the narration pauses

**Critic (`agents/critic.py`).** Local triage ranks the moments a viewer would most likely notice:
- evidence shown as a generated image
- weak source matches
- stand-ins where footage was planned
- long static holds
- runs of the same kind of shot
- style drift
- QC findings

Only the top frames (8 at most) go to the vision model. Notes carry the time, the problem, why it
matters and the cheapest repair from a fixed menu with its cost. They are written to
`critic_notes.md`. Without credentials, the triage's own notes are written instead.

## v1.4: property founder, custom LoRAs, packaging, house knowledge

```
PropertyBrief ─▶ founder.found ─▶ PropertyIdentity (properties/<id>.json)
                   │  style card (library fit, budget, characters; LLM argues + checks distinctiveness)
                   │  consistency plan (prompt recipe / references / character sheets / LoRA, priced by volume and drift)
                   │  planned adapters (style S1, characters S2) ──▶ studio.lora
                   │  captions preset, fonts, palette, sound character
                   └─ thumbnail grammar ──▶ packaging.render_thumbnail / variants ──▶ qc_thumbnail

studio.lora:  synthetic.bootstrap_plan (Apache edit model) ─▶ dataset.ingest (rights, quality, dupes)
              ─▶ dataset.curate ─▶ captions.caption_dataset ─▶ train.plan_training / package / submit (approval-gated)
              ─▶ evaluate.eval_suite + score ─▶ registry.add / promote / rollback
              production: AssetContext.adapter ─▶ compile_request(adapter=…) ─▶ "adapter": "id@vN" in generation params
```

- **Bases** (`studio/lora/train.py: BASES`):
  - Qwen-Image-2512 is the default. It is Apache-2.0 and portable, at about $0.95 per 1k steps.
  - FLUX 3 Klein is the volume challenger. Its licence is free only under $5M revenue.
  - FLUX.2 [dev] is hosted-only: its weights are non-commercial.
  - Wan 2.2 is used for video LoRAs.
  
  `plan_training` refuses bases that aren't commercially eligible, unless they will only ever run on the licensed host.
- **Training data rights** (`studio/lora/dataset.py: GENERATOR_TRAINING_OK`):
  - Recraft and Hunyuan outputs are refused.
  - Apache-licensed generators are allowed.
  - Any other generator needs a reviewed note in `rights_note`.
  - Synthetic bootstrap always uses `fal-ai/qwen-image-edit-2511`.
- **Spending.** `train.submit` runs only with `STUDIO_ALLOW_TRAINING=1` and an `Approval` whose cap covers spend so far plus the estimate. `studio/lora/experiment.py` prices the staged plan from the same tables. The approval document is `docs/LORA_EXPERIMENT_PLAN.md`.
- **LoRA versus references** (`art/consistency.py`). A LoRA is chosen when volume passes break-even, there are two or more recurring characters, or reference trials drift by more than 25%. Photographic looks with no characters never get one.
- **Fonts.** The SIL OFL card fonts are vendored in `renderer/public/fonts` (from @fontsource; Gelasio stands in for Georgia). Remotion loads them (`kit/fonts.ts`) and thumbnails use the same files, so type matches across video and packaging. Before v1.4, renders silently fell back to system fonts.
- **Thumbnails** (`studio/packaging.py`).
  - Text goes to the calmest region of the hero image, judged by edge density and variance, and never in the timestamp corner.
  - A local ground shadow is applied only as dark as 4.5:1 contrast needs.
  - QC checks at 168 px wide: words, type height, contrast, timestamp, clutter, font substitution and stand-ins.
  - Three variants are produced for YouTube Test & Compare.
- **House knowledge** (`studio/knowledge.py`, `knowledge/`).
  - Short adopted entries, looked up by decision point and budgeted, are appended to the director, critic and founder prompts as advisory context.
  - An empty folder means no change; `STUDIO_KNOWLEDGE=0` turns it off.
  - The Notion structure and the sync rules are in `docs/KNOWLEDGE_LIBRARY.md`.
- **Contracts.** `schemas/` now also exports the style card, property brief and identity, and the LoRA dataset, config, eval and adapter records.

## v1.5: shared intelligence, concept-first packaging, verified data, self-hosted media

| Module | Role | Hard dependency? |
|---|---|---|
| `studio/notion_sync.py` | Pulls the Notion Knowledge library and the Decisions & learnings database into `knowledge/notion/` (one query per database, kept fresh with `refresh_if_stale`). Maps Evidence to entry kind and State to status; "Needs review" and "Superseded" records are never served. `contribute()` searches by Record ID or near-duplicate title before creating anything. It defaults to Hypothesis / Needs review, refuses "Owner directive" and "Production-proven" from agents, refuses text that looks like a credential, and is a dry run unless `STUDIO_NOTION_WRITE=1`. | No. A failed pull keeps the cache; `STUDIO_NOTION_SYNC=0` turns it off. |
| `studio/thumbnail_concepts.py` + `schemas/packaging.py` | Thesis → `AudienceProposition` → 6–10 concepts across 20 archetypes (`knowledge/thumbnail_archetypes.json`) → code checks → critic rubric with 3 hard gates → shortlist of up to 3 *different proposition families* for Test & Compare. The critic can reject the whole slate; after 2 rounds the thesis is escalated to the director. Code hard-fails any package that promises something the cut doesn't deliver, implies a `must_not_imply` item, shows an unverified number, or uses a generated likeness of a real person. | LLM only (FakeLLM in tests). |
| `studio/verified_data.py` | FRED (keyless CSV), SEC EDGAR XBRL (full-year 10-K values; latest amendment wins), Wikidata, World Bank. Each returns a `DataPoint` carrying source, URL and retrieval time. `check_number` gives supported / rounded_ok / contradicted (with revision) / unverifiable (REMOVE). `line_chart` builds `LineChartProps` with the citation in `source`. | Network; read-only. |
| `studio/llm.py` `OpenRouterLLM`, `make_llm` | The same `structured()` contract through OpenRouter (`STUDIO_LLM_PROVIDER`). Web search goes through OpenRouter's web plugin; costs come from OpenRouter's usage.cost. Also fixed: `strict_schema` had been deleting fields named `title` / `format` / `pattern`. | No. Either provider works. |
| `studio/providers/comfyui.py` + `workflows/` | `STUDIO_IMAGE=comfyui:<workflow>` runs a versioned API-format workflow on a private ComfyUI server or a RunPod serverless worker-comfyui. The manifest names input slots, output node and every model file with its licence. Any model not cleared for commercial use is refused. | No. fal remains a swappable alternative. |
| `studio/lora/experiment.py`, `train.select_base` | Lean experiment economics (E1 ≈ $2.90, cap $5) with the rejected v1.4 breakdown kept for comparison. The base is ranked on reported quality for the look, with licence as a gate. ai-toolkit configs use Hub repos and cached latents / text embeddings. | Spend gate unchanged. |

## v1.6 (2026-12-13): verified data in the workflow, routed thumbnails, media lanes

- **`studio/data_grounding.py`** connects `verified_data` to production. The research prompt asks for `Claim.data_ref`.
  - **Research:** `writers_room` runs `ground_dossier` after `verify_quotes`. Confirmed claims gain `Claim.verified` and the dataset as a primary source. Contradicted claims are rewritten to the dataset value. If a dataset is down, the quote-verified claim is kept and logged.
  - **Script:** `creative.fact_check` runs `number_problems` deterministically. Every spoken number must match the cited claims or their dataset values (3%; bare years and small counts are excluded).
  - **Charts and graphics:** `chart_for` builds charts straight from a dataset, citation included. The `final_qc(..., figures=)` check, `check_graphic_figures`, fails on-screen numbers the dossier didn't verify.
  - **Packaging:** `thumbnail_concepts.run(..., dossier=)` fills `AudienceProposition.verified_figures`.
- **`studio/thumbnail_render.py`** renders each concept by its asset route:
  - typographic, verified-data chart, ledgered photo/document/frame, generated/illustration, isolated composite;
  - the isolated-composite cut-out uses alpha, or a depth-seeded GrabCut gated by `matte_problems`.
  - Every input needs a ledger entry. The output is ledgered as `owned`, naming its inputs.
  - `critique_renders` runs phone-size QC and flags pairs that share a source or look alike (`thumb.distinct`).
  - `render_slate` reports concepts it can't render honestly rather than faking them.
- **Media lanes** (`docs/research/MEDIA_ACCESS_ARCHITECTURE.md`):
  - A: `sources/storyblocks.py`, the API through a signing relay we own (`tools/storyblocks_relay.py`). Signed params are excluded from cache keys.
  - B: `sourcing/brokered.py` ingests `handoff.jsonl` from a Claude session using an official vendor MCP. It checks route, licence status and sha256, and stays inside the inbox. `unused_ratio` guards against stockpiling.
  - `LedgerEntry` gains optional `licensee` and `access_route`. `Claim` gains optional `data_ref` and `verified`. Both are additive; older records load unchanged.

## v1.7 (2026-12-13): thumbnail art direction, free archive adapters

- **`studio/thumbnail_art.py`**: an art-direction stage that works before any render.
  - **Ideate:** an art-director LLM answers the craft questions (punchline, protagonist, familiar object, violation, why only this video, five-word decode). Each idea is built on a visual move from `knowledge/thumbnail_moves.json` (14 moves, 6 registers, 3 keys, a stock-metaphor ban list). These are hypotheses to choose between, not templates.
  - **Checks:** `idea_problems` and `slate_problems` (clichés, no violation, long decode, slide risk, tiny protagonist, too few moves, all low-key, one register). Problems go back to the art director once.
  - **Compile:** `compile_prompt` writes a thumbnail-specific prompt in the register's vocabulary (or the property style card's recipe). A layered build makes a plate plus a transparent protagonist.
  - **Compose:** `place` composites the protagonist with a contact shadow and light wrap.
  - **Choose:** `contact_sheet` shows each draft large and at 168 px. `judge` is a vision critic scoring 11 criteria 0–3 (`ArtScore.passes`: at least 22/33, with idea and decode at least 2). `choose_finalists` picks passing drafts with different moves, drops drafts flagged for garbled text, and says plainly when nothing passed.
  - **Finish:** finals are re-made on the final model with the critic's one fix. Typography comes from the property grammar on the side opposite the protagonist. Every generated input and every finished render is ledgered.
- **`studio/providers/openrouter_image.py`** (`STUDIO_IMAGE=openrouter:<model>`): the OpenRouter Images API through the proxy-injected key.
  - A commercial-use model allow-list; Recraft outputs are flagged `no_training`.
  - `Budget` is a hard per-process cap from `STUDIO_IMAGE_BUDGET_USD`. The default of 0 refuses every live call.
- **Schemas:**
  - `ThumbConcept` gains optional `move`, `familiar_object`, `violation`, `art_register`, `key`, `lighting_meaning`, `decode_5_words` and `title_job`.
  - New: `ArtBrief`, `ArtIdea`, `ArtScore` and `ArtReview`.
  - The existing concept checks flag stock metaphors and slide risk.
- **Sources:** Openverse (anonymous; commercial CC licences only, as leads); Europeana and NARA (header keys); DVIDS (through a relay we own). All hits are `lead` until a person confirms the rights.
- **Research and references:**
  - `docs/research/THUMBNAIL_CRAFT.md` and `docs/research/MEDIA_SOURCES_CONTEMPORARY.md`.
  - 22 baseline-relative case studies in Notion References (MW-TH-*), with the synthesis in MW-K-022.
  - `knowledge/thumbnail_cases_candidates.json` lists the candidates and their data caveats.

### v1.7 overnight additions

- **Edit grammar** (`studio/editorial/grammar.py`): `realize(shot_list)` fills only the values the director
  left unset (pydantic `model_fields_set`), so explicit choices always win. It adds dips at act changes,
  crossfades and 0.4 s J-cuts into new scenes, a held reveal (`reveal_delay`: the camera waits, then leans
  in, and overlays land at `RenderBeat.reveal_frame`), a 0.3 s linger after reveals, and camera moves on
  stills chosen by purpose, never repeating a neighbour's. High-energy runs stay hard cuts. It runs on both
  director candidates before the judge and again before assets; `resolve_timing` re-runs afterwards.
- **Composition-aware camera** (`studio/art/composition.py`): a centre-surround saliency focus point,
  pulled halfway to the centre and clamped, becomes the push/pull transform origin (`RenderCamera.focus_x/y`).
  Pans keep the centre.
- **Music director** (`studio/music.py`): tempo and downbeat analysis; a score plan with per-act bar
  grids, intensity from energy, role and purpose, drop-outs before reveals and holds, and a button at each
  act end; synth or licensed-library render; fast-run cuts snapped to beats inside word gaps.
  Library tracks need a licence record with `source_url`, and each one used gets a rights-ledger entry
  before the mix.
- **Ranker style score** follows the channel grade (`GRADE_TARGETS`) instead of a fixed teal-amber look.
- **Thumbnail vocabulary:** hypothesis moves M15 (cutaway) and M16 (interface frame). Ideation now flags a
  picture that repeats its title and a close-up with no identifying feature.
- **Data charts:** a `line_chart` may give `data_ref` ({source, series, start}) instead of numbers; the
  asset stage plots it from the dataset with the citation (`chart_for`). Unreachable data flags the beat,
  and plan QC blocks an empty chart.
- **Act moods** inherit the script section's `music` when the director leaves an act's mood empty, and
  graphic backdrops vary their camera (the beat's own, or alternating push/pull into the backdrop's subject).
- **Library-driven grid:** with a licensed music library, `plan_score` picks each act's track and uses
  its measured downbeats (looped as `fit` lays them out) as the bar grid; the button lands on the last
  downbeat and the render plays the same track, so snapped cuts sit on the music actually heard.
- **Audio input:** `read_wav` reads 8/16/24/32-bit PCM directly and decodes anything else (MP3, FLAC, AAC,
  float WAV) with ffmpeg; `read_wav(path, rate)` resamples, so library tracks of any rate play at pitch in the
  48 kHz mix. Track analysis is cached in the library's `.analysis_cache.json` (keyed by size and mtime).
- **Reveal hold** is decided apart from the camera: a reveal or hold beat of 3 s or more waits
  `REVEAL_DELAY` before its overlay and move, unless the director set `reveal_delay`.
- **`backend.run(plan_only=True)` / `--plan-only`** stops after the render plan and captions: every
  decision without the video render. `tests/test_backend_integration.py` runs it offline on a two-act cut.
- **Speed:** parallax maps are fused float32 (`cv2.addWeighted`) with a fast intermediate encode (2.4x);
  render concurrency defaults to cores minus one; knowledge and font lookups are cached.
- **Local library** entries whose media file is absent (the index is committed, media is not) are skipped.
