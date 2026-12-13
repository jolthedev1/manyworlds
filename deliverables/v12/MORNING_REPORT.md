# Morning report: autonomous sourcing and the strategic mix (v1.2)

## TL;DR

- **Built.**
  - A sourcing agent sits between the Director and the asset router. It writes 3–5 queries per
    beat, checks the library first, searches the free providers in parallel, and filters on licence
    before fetching any preview. It then ranks the previews and downloads the winner.
  - Every accepted asset gets a full ledger entry and is cached in `library/` with tags, an
    embedding and a dHash.
  - The Director now gives every beat a source class (`real_broll`, `ai_still`, `ai_video`,
    `graphic`, `evidence`) with a one-line reason.
  - Mix targets live in the channel bible and QC enforces them.
  - Each beat falls back `real_broll → ai_still → graphic`, and every step is logged with its
    reason.
- **biz-0001 was re-cut** with live sourcing. Open these first:
  - `deliverables/v12/biz-0001_v3_preview.mp4`
  - `deliverables/v12/contact_sheet_beats_v3.jpg`
  - `deliverables/v12/sourcing_report.md`
- **It does not pass the new mix check yet, and that is the honest result.**
  - Real B-roll came out at **17%** of runtime against a 40–55% target, and AI stills at **64%**
    against 20–35%. The plan was inside every target (51 / 31 / 19 / 0%).
  - Of the 21 beats that went to sourcing, **8 found usable media**. The other 13 fell back to
    stand-in AI stills.
  - The cause is that the two providers built for modern B-roll, Pexels and Pixabay, need free
    API keys that aren't set. The four keyless sources are archives: Wikimedia, Library of
    Congress, NASA and Internet Archive. They have little modern airport and finance footage,
    and Wikimedia rate-limited us most of the night.
- **Ranking ran without vision** (no Claude credentials), so it scored metadata and pixels only:
  - Good picks: the 1960s Dhahran terminal at night, the GE jet engine, the cargo 747 and the card
    reader.
  - Wrong picks a vision ranker would reject: a 1930s dinner photo for "glass office towers", and
    an X-15 under a NASA logo for "parked airliner in a hangar".
  - I tightened the heuristic overnight. A keyword buried in a long archive caption now counts
    for less, and the no-vision path needs a much clearer match (intent ≥ 0.5 vs 0.3 with
    vision). It still can't see the picture.
- **What else went right.**
  - Every asset had a ledger entry before render.
  - No licence was guessed:
    - 164 LOC results were refused for not saying "No known restrictions on publication".
    - Wikimedia licences were cross-checked against each file page.
    - Library of Congress and NASA items are marked as leads for a person to verify (6 in this
      cut), and the CC BY-SA credit is listed for the description.
  - Full-screen text cards 0%, slide-like frames 1.2%, graphics 19%. No watermark flags.
- **Tests:** **127 pass** (65 before this round). This includes 33 connector tests that replay
  real recorded API responses offline, plus tests for:
  - the sourcing agent, ranking and ledger capture
  - the licence rules and blocked platforms
  - truncated downloads, watermarks and library dedupe
  - the mix check and the router caps
- **No paid dependency was added.** The paid providers (Storyblocks, Pond5, Shutterstock, Getty)
  are stubs that can't even load without a key and `STUDIO_ALLOW_PAID_SOURCES=1`. Nothing is
  ever downloaded from YouTube or similar platforms; the HTTP layer blocks them, including after
  redirects.

## The numbers you asked for (biz-0001 v3)

**Source mix** (share of runtime)

| | Planned | Achieved | Target |
|---|---|---|---|
| Real B-roll | 51% | **17%** | 40–55% |
| AI stills + video | 31% | **64%** | 20–35% |
| of which AI video (hero beats) | 9% | 9% (still + parallax: no video provider) | ≤4 beats, ≤$8 |
| Graphics + evidence | 19% | 19% | 15–25% |
| Full-screen text cards | 0% | 0% | ≤10% |

**Sourcing hit rate per provider** (21 beats searched; a hit means that provider supplied the
winning asset)

| Provider | Results | Licence rejected | Previews | Won | Hit rate |
|---|---|---|---|---|---|
| Library of Congress | 242 | 164 | 22 | 4 | 19% |
| Wikimedia Commons | 275 | 11 | 112 | 2 | 10% (rate-limited) |
| NASA Images | 66 | 0 | 44 | 2 | 10% |
| Internet Archive | 97 | 0 | 42 | 0 | 0% (downloads blocked by the network) |
| Pexels, Pixabay | skipped: no key | | | | |

**Candidates per beat:** 29.7 found and 10.5 reviewed (preview fetched plus technical and
licence checks).

**Cost per video by category:** $0.00 across the board. The voice is espeak, the stills are
stand-ins, the free sources cost nothing, and there were no LLM calls. With keys,
`run_summary.cost_by_category` splits voice / ai_stills / ai_video / stock_media / llm_sourcing /
llm_qc / llm_other.

**Beats that fell back, and why** (full list in the report):
- 13 sourcing beats became AI stills. One of them (e04) lost its winner, a CC BY 4.0 photo of a
  station hall, to a Wikimedia 429 on the download. The rest had no candidate that passed licence,
  relevance and technical checks together. Typical counts are "licence not confirmed ×13, off-topic ×9", or "no results" during a
  Library of Congress outage.
- 3 hero `ai_video` beats (c01, m02, r01) became still plus parallax, with the reason "no video
  provider".

**Ledger:** 36 entries.
- 8 sourced:
  - 4 Library of Congress (lead)
  - 2 NASA (lead)
  - 2 Wikimedia: CC BY-SA 2.0 and CC0, both confirmed
- 28 owned or generated: graphics and stand-ins

The table with source URLs, creators and review notes is in `deliverables/v12/sourcing_report.md`.

## What's needed to run it live

| To get | You need to | Notes |
|---|---|---|
| Real modern B-roll (the big one) | Free keys `PEXELS_API_KEY` and `PIXABAY_API_KEY` | Add both as environment variables in the environment's settings. The secure credential form can't store either: Pexels sends its key in an `Authorization` header with no prefix, and Pixabay takes it as a URL parameter. api.pexels.com, images.pexels.com, videos.pexels.com, pixabay.com and cdn.pixabay.com are already allowed. |
| Vision ranking, relevance and logo checks | Claude credentials | `ant auth login`, or `ANTHROPIC_API_KEY`. This turns on the vision ranker and the relevance and watermark judges; it fixes picks like the dinner photo and the NASA logo. |
| Styled AI stills and hero AI video | `FAL_KEY`, plus `STUDIO_IMAGE=fal:<model>` and `STUDIO_VIDEO=fal:<model>` | You declined the fal credential earlier, so stand-ins are still used. |
| Real voice | `FISH_API_KEY` | Voice id from the bible. |
| Internet Archive downloads | Allow the `ia*.us.archive.org` download hosts | Search works, but downloads redirect to numbered hosts. Wildcards can't be added from here, so this needs the environment's network settings. |
| Wikimedia without throttling | `STUDIO_HTTP_CONTACT=<contact>` | Wikimedia rate-limits clients with no contact in the User-Agent. I didn't use your email without asking. |
| Paid libraries | Your go-ahead and a subscription | Not implemented on purpose; I'd ask first. |

Reproduce or replay:

```bash
STUDIO_SOURCING_HTTP=cache STUDIO_SOURCING_CASSETTES=runs/airlines_v3_cassettes \
  python -m studio.backend fixtures/airlines_v3 --bible fixtures/channel_business.json --out runs/airlines_v3
python scripts/sourcing_report.py runs/airlines_v3 --video biz-0001 --out deliverables/v12
```

## Fixed overnight while running it live

- **Truncated downloads.** A Library of Congress tile arrived cut off and crashed the renderer.
  Downloads are now checked against Content-Length and retried. Every still is fully decoded and
  re-saved, and every video is probed. A bad file rejects that candidate, and the next one is
  tried.
- **`cache` HTTP mode.** It replays recorded responses and goes live only on a miss. Reruns are
  faster and easier on rate-limited providers. A recording too large to save whole is now
  skipped, never truncated.
- **Archival stills.** Archival stills are accepted from 1000 px wide (Library of Congress tops
  out at 1024); stock still needs 1280.
- **QC licence review.** QC no longer lists provider-confirmed licences for review. It lists only
  leads, and adds a separate "credit in description" note for CC BY and CC BY-SA.

## Known gaps

- **Wikimedia video** is WebM or Ogg, and Archive video can't be downloaded here. The cut
  therefore used photos only (with camera moves); no sourced clip made it in.
- **The library embedder** is a hashed bag of words (`hash256-v1`) behind an interface. Swap in a
  real image or text embedding for better reuse matches.
- **The watermark detector** is a calibrated heuristic: it caught 14 of 14 corner credits and 12
  of 14 tiled marks in tests. Vision is the second line.
- **LOC's lead rule** is strict, by design. It drops HABS/HAER items and New York
  World-Telegram photos ("No known copyright restriction"). Loosen it deliberately if you want
  them.

# Previous round: the creative layer (v1.1)

## TL;DR

- **biz-0001 is re-cut** with the new pipeline. Open these first:
  - `deliverables/v11/biz-0001_v2_preview.mp4` (86.6 s, 31 beats)
  - `deliverables/v11/contact_sheets_side_by_side.jpg`
  - `deliverables/v11/compare.md`
- **It passes the new QC; v1 would not.** v1 had slide-like frames in 62% of its runtime,
  which is now a blocker. The re-cut has 5%.
- **Story first, end to end in code.** The chain:
  - The dossier carries a narrative and visual evidence.
  - Ideation gives an angle and an emotional promise; packaging is derived from the promise.
  - The outline follows the arc: cold open, stakes, mystery, reveal, escalation, payoff, exit.
  - Every script line has a `SHOW:` cue that the Director must honour or explicitly override.
- **Visual language.**
  - An evidence kit: headline, document zoom with highlight, news/wire card, ticker, route
    map, lower third, number callout.
  - Every graphic sits over a dimmed backdrop.
  - A texture layer: grain, vignette, drift, motion blur.
  - Edit grammar: fast runs and holds.
  - Count-ups and highlights land on the spoken word.
  - QC enforces the bible's targets: text cards ≤10%, graphics ≤25%.
- **Sound.**
  - Music changes per act, with risers and sub drops.
  - Whooshes, reveal hits and room tone.
  - Music dips during silences.
  - J/L cuts.
- **Voice.** Fish is the default as soon as `FISH_API_KEY` is set. It makes one call per
  section, with inline `[direction]` tags, and returns word timestamps. espeak is now marked
  test-only.
- **Still placeholder.** Same as before, there are no keys here:
  - The voice is espeak.
  - Relevance and watchability judges did not run.
  - `library/` is empty, so every "real media" shot fell back to a graded STAND-IN still. These
    look moody but are obviously placeholders.
  - See "Exactly what's needed" below.
- **Tests and constraints.**
  - **65 tests pass**, up from 24, including a test for every new QC check and component.
  - No paid dependency was added.
  - Contracts gained new optional fields only, with on-read migrations. 1.0 shot lists and
    render plans still load, and a 1.0 plan renders pixel-identical.

## Before vs after (re-measured with the same v1.1 checks)

| Metric | v1 | v1.1 re-cut | Target |
|---|---|---|---|
| Full-screen text cards | 55% of runtime | **0%** | ≤10% |
| All coded graphics | 67% | **19%** (all composited over media) | ≤25% |
| Slide-like frames (frame detector) | 62% | **5%** | ≤10% |
| Dead-frame runs / longest | 9 / 0.5 s | **2 / 0.25 s** | none ≥0.5 s |
| Relevance (Claude vision) | not run | not run | ≥0.6 (needs credentials) |
| Average shot | 3.8 s | 2.8 s | |
| Visual changes / min | 19.4 | 29.8 | |
| Acts with music changes / word-synced moments / SFX cues | 0 / 0 / 0 | 6 / 7 / 21 | |
| Loudness | −14.4 LUFS | −14.4 LUFS | −14 ±1 |

Full table: `deliverables/v11/compare.md` / `compare.json`. Regenerate it with
`python scripts/compare_runs.py runs/airlines runs/airlines_v2`.

**What QC caught during the re-cut, and what I changed:**
1. The stand-in images for similar prompts were near-duplicates, so asset QC rejected them.
   - Cause: the plate generator chose its motif from the appended channel style, so every
     plate became the same window wall.
   - Fix: it now uses the subject query, and the composition varies by seed. There's a test.
2. The dead-frame detector flagged 4 s of a near-empty route map waiting for its first
   reveal. The beat now starts on "Cash", and its backdrop is lighter.
3. Two holds were under 2.5 s, so I lengthened the pauses.
4. The $22B callout was on screen for only 0.6 s after landing, so I added a 0.9 s L-cut.

Minor issue left: "26/31 beats are ai_still". That's expected with an empty library; licensed
media fixes it.

## What changed, by area of the brief

| Brief | Where | Tested how |
|---|---|---|
| Narrative and visual_evidence in the dossier | `schemas/creative.py` (`Narrative`, `EvidenceItem`); `agents/creative.py` research prompt and `verify_quotes` | Unit tests. Evidence whose claim fails verification, or whose quote isn't on the page, is dropped. Not run live. |
| Angle and emotional promise; packaging from the promise | `IdeaCard`, `PackagingConcept.serves_emotional_promise` | FakeLLM |
| Arc, loops closed in order | `ArcStage`/`ARC_ORDER`, `Outline.arc_problems()`, one corrective outline pass | Unit tests |
| Writer rules, SHOW cues, judges, banned phrases | `HOUSE_RULES`, `STORY_ARC`, new draft angles, `SCRIPT_CRITERIA`, `script_problems()`; bible banned phrases extended | Unit tests |
| Director honours or overrides cues | `DIRECTOR_RULES`, `cue_problems()`, cue backstop | Unit tests |
| Asset priority, backdrops, never real brands/people | Router, `_do_backdrop`, `Backdrop` validator (a real entity can't be generated), ledger checks backdrops | Unit tests |
| Evidence kit and typed props | `schemas/graphics.py` (16 typed prop models, `extra=forbid`), `renderer/src/kit/*` | Validation tests, plus the renderer's own stills and demo (`renderer/out/demo_v11.mp4`) |
| Per-channel stylized look | `bible.visual_style`, `style_prompt()`, graded stand-in plates | Unit tests; visually checked |
| Texture, edit grammar | `RenderTexture`; `Energy` high/hold; QC edit-grammar check | Unit tests and the render |
| Word-synced counts and highlights; cuts on stress or pauses; J/L cuts | `SyncPoint`, `CutSnap`, `picture_offset`, `resolve_timing()` | Unit tests and the render |
| SFX, risers, whooshes, room tone, music per act, silences | `studio/sound.py`, `audio.mix(room_tone, music_dips)` | Unit tests and the render (listen to it) |
| Fish default, per-section delivery, acting syntax | `providers/hosted.py` `FishTTS` on the official `fish-audio-sdk` 1.14.1. Syntax verified from that SDK and the fish-speech README: inline `[tag]`s, model `s3-pro`. | Fake client only (see below) |
| WhisperX forced alignment | `studio/align.py`, `STUDIO_ALIGNER=whisperx` | The token-mapping part is tested; WhisperX itself is not installed |
| Captions | Clean `captions.srt` (2×42 chars, 0.8–6 s); `--captions word_highlight --burn-in` for Shorts | Unit tests; renderer has a vertical demo |
| Relevance check (replaces the vlm_pass stub) | `agents/judges.relevance` (frame at 60% of each beat, batches of 6) | FakeLLM |
| Slide detector / dead-frame detector | `studio/frames.py`; slide share over the target is a **blocker** | Synthetic-frame tests plus both real renders |
| Pairwise watchability vs reference videos | `agents/judges.watchability` | FakeLLM; the bible has no references yet |
| Re-cut, contact sheet, side-by-side QC | `fixtures/airlines_v2/` (`make_beats.py` regenerates `beats.json`), `scripts/compare_runs.py` | This run |

## Exactly what's needed to go from stand-ins to the real thing

| Need | Unlocks | How |
|---|---|---|
| `FISH_API_KEY` + narrator voice id | Real narration with per-section acting and exact word timestamps | Set the key; put the voice id in the directed script's `voice_id`. Optionally set `FISH_MODEL`, and `FISH_USD_PER_M_BYTES` for cost logging. The session's network must reach `api.fish.audio`; it is blocked here. |
| Claude credentials | Relevance check, watchability judge, Director, writers' room | `ant auth login` (or `ANTHROPIC_API_KEY`). The back end picks it up automatically; `--no-vision` skips it. |
| `FAL_KEY` + an image model | Stylized stills in the channel look instead of stand-in plates | `STUDIO_IMAGE=fal:<model>`, price in `STUDIO_IMAGE_USD` |
| Licensed stock/editorial | Real media first, then captions and credits from the ledger | Files plus verified licence entries in `library/library.json` |
| 3–5 reference videos (contact sheets) | Watchability judge | `reference_videos` in the bible |
| WhisperX (optional) | Exact alignment when the TTS has no timestamps | `pip install whisperx`, Hugging Face access, `STUDIO_ALIGNER=whisperx` |
| Fact-check of the fixture | Publishing anything like biz-0001 | The ticker points and all evidence cards are labelled illustrative recreations (`fixtures/airlines_v2/NOTE.md`) |

The `fish-audio-sdk` Python package was added; it's free (Apache-2.0). The Fish service itself
is paid and was already in the spec. Nothing else new is paid.

## Known gaps and caveats

- **Fish is untested against the live API.** docs.fish.audio and api.fish.audio are blocked
  from this sandbox, so the call is checked only against the SDK's signatures, with an
  injected fake client. Run it once before trusting the method string and the timestamps.
- **Relevance is not measured.** The QC slot reports `relevance_mean = -1` until credentials
  exist.
- **Render speed is about 2.9 frames/s:** about 8 minutes for 86 s at concurrency 3. Paper
  noise, backdrop blur and glass plates are probably most of the cost; this hasn't been
  profiled yet.
- **Vertical (9:16).** Only captions have a portrait layout. Graphic components render small
  in 1080×1920.
- **Renderer contract follow-ups proposed by the renderer work, not yet applied:**
  - `grain_size`
  - typed `RenderSync.target` (str|int)
  - `RenderBackdrop.tint`
  - `RenderGraphicOverlay.exit_frames`
  - a `layout: portrait` flag
  - `headline.page_offset_y`
- **bullet_list** is unchanged from v1.0 and looks sparse over a backdrop. The Director's rules
  steer away from it.

---

# Earlier round: Phases 1–2 build

### TL;DR

- **What works now.** The back end runs end to end on this machine: directed script → voice →
  word timings → shot list → asset routing → parallax/graphics → ducked, loudness-normalised
  mix → Remotion render → final QC. The test video is "Your Airline Is a Bank With Wings":
  68 s, 18 beats, rendered in about 3 minutes. It passes QC at −14.4 LUFS / −1.0 dBTP, with 19
  visual changes per minute.
- **What's placeholder.** Everything runs without keys, so the voice is espeak (robotic) and
  the images are labelled procedural placeholders. Swapping in Fish TTS and a fal image model
  is a matter of setting env vars; no code changes are needed.
- **The creative half** (ideas → packaging → web research → quote verification → outline → 3
  drafts → pairwise judges → editor/fact-check revision loop → voice direction) is written and
  tested with a fake model. It has **not** run against the Claude API, because there are no
  credentials here. The request shape was checked against the SDK with a mock transport.
- **24 tests pass** (`pytest`).
- **Not pushed anywhere.** GitHub isn't connected to this session, so the code is in the
  attached tarball.

### Phase 1: Foundations (done)

The things you said must be right from day one:

| Item | Status |
|---|---|
| Shot-list schema + inter-agent formats | Done. Pydantic models, exported JSON Schemas in `schemas/` (a test fails if they drift). Beats are word ranges, so a re-voiced line keeps its beat. |
| Rights ledger | Done. The render **refuses** any beat without an entry, a mismatched file, or a generated asset without its generation record. Real brands/people can't be generated (enforced in the schema, not the prompt). |
| Versioned outputs | Done. Every artifact is versioned with sha256 and parent versions. A send-back supersedes everything downstream. |
| Score + cost logging from video one | Done. Every model call and asset logs USD, and the judges log pairwise preferences. |
| Simple job queue under the 19 agents | Done. SQLite queue with retries and dead-letter, plus a per-video state machine (3 send-backs per stage, then escalate to you). |
| Provider-independent job interface | Done. Image/video/TTS/music providers sit behind interfaces chosen by env var. A Runpod worker is just another provider; it isn't built yet. |

### Phase 2: One great video, back end first (mostly done)

- **Voice.** TTS runs per line, with silence trimming, word timings, and voice QC (rate,
  clipping, text match).
- **Shot list.**
  - The Director agent writes two variants and a judge picks one; the kit docs go into its
    prompt.
  - For the test video I hand-directed the shot list, so the render could be judged without
    an LLM.
- **Asset router.**
  - Works within budget.
  - Image-to-video is downgraded to still + 2.5D parallax when it's unavailable or over
    budget. The parallax is depth-based (MiDaS + OpenCV) and costs almost nothing.
  - Fallback chain: licensed library → generated still → coded graphic.
- **Motion-graphics kit (Remotion).** Nine components: title card, big number, bar chart,
  line chart, timeline, quote, comparison, map pins and bullet list. The renderer also handles
  camera moves, overlays, credits, burned-in captions and transitions.
- **Audio.** Music bed with sidechain ducking under the voice, loudnorm to −14 LUFS.
- **Final QC checks:**
  - ledger
  - no cut inside a word
  - pacing vs the bible
  - hook pacing
  - shot variety
  - duration
  - loudness / true peak
  - black frames

### What I'd look at first

1. **The render.** Open `runs/airlines/videos/biz-0001/biz-0001.mp4` and `contact_sheet.jpg`.
   Judge the motion graphics and pacing, not the placeholder art or the espeak voice. Kit
   stills are in `renderer/out/stills/`.
2. **The quality bar** in `fixtures/quality_bar.json` and the channel bible in
   `fixtures/channel_business.json`. These are my first guess and need your taste.
3. **The test script.** `fixtures/airlines` is **not fact-checked**. It's a fixture for
   exercising the pipeline, not something to publish.

### What you need to provide to go further

| Need | For | How |
|---|---|---|
| Claude credentials | All creative agents + Director | `ant auth login` (or set `ANTHROPIC_API_KEY`) |
| `FISH_API_KEY` + a narrator voice id | Real narration | Put the voice id in the bible's `voice_id` and set `STUDIO_TTS=fish` |
| `FAL_KEY` + model choice | Generated stills / i2v | `STUDIO_IMAGE=fal:<model>`, `STUDIO_VIDEO=fal:<model>` |
| `YOUTUBE_API_KEY` | Scout outlier search | Env var |
| Licensed stock/editorial | Business niche real-brand shots | Add files + licenses to `library/library.json` (format in `library/README.md`) |
| GitHub connection | Pushing this code | Connect GitHub, and I'll push it to a repo of your choosing |

### Known gaps and honest caveats

- **Hosted clients are untested** (`studio/providers/hosted.py`: fal, Fish). They were written
  from the public API shapes; their hosts aren't on this sandbox's network allowlist. Fish's
  acting-direction syntax especially needs checking against current docs.
- **Word timings with espeak are estimated.** They are split by syllable weight inside each
  line. With Fish, add a forced aligner (WhisperX) for exact timings; the alignment `method`
  field records which was used.
- **Visual QC uses deterministic checks only:** blank, blur, near-duplicate. The VLM check is
  stubbed (`vlm_pass=-1`); it's the natural next addition, using Claude vision.
- **Graphic props are not schema-validated per component** yet. The renderer validates
  component names and files, not props. Typed per-component models are a small next step.
- **Fonts must be installed on the render host.** The defaults now fall back to Caladea/Inter
  (open-licensed).
- **Remotion licence.** It's free for individuals and companies with ≤3 employees; larger
  for-profits need a Company License.
- **Outline-approval check.** You were still deciding; it isn't built. Adding it means one
  pause in `writers_room.run` after the outline.
- **Spec roadmap numbering.** Someone edited the doc's roadmap (Phase 0–4) while I worked. My
  "Phase 1–2" is their "Phase 0 Foundations + Phase 1 Prove one video". I left their version
  as is.

### Suggested next steps

1. Add keys (Claude, Fish, fal), then run `writers_room` → `backend --shotlist director` on a
   real topic. That's the first true end-to-end video, and its cost per finished video comes
   from `run_summary.json`.
2. Build a reference set of 5–10 videos you consider the bar, then calibrate the judges against
   your own pairwise ratings.
3. Do the Runpod vs hosted cost comparison as one batch through the same job interface.
4. Add the VLM visual check, typed graphic props, and a WhisperX aligner.
