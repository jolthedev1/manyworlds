# Status, December 14 (later): a brand, a script lab, one command, and a live director that broke

## Done and committed (not pushed)

- **Brand: "Line Item", the analyst's desk.** Charts and graphics sit on ledger paper with a red
  margin. A red pen circles the number that matters and writes a short note. Chapter cards read
  "Item 02". A tick-box channel bug sits on screen; lower thirds are torn-paper tabs. Thumbnails are a
  real photo with a torn paper strip, circled word and corner mark. Defined once in the channel bible
  (`brand`); the brand board (`python -m studio.brand_board`) renders the whole system on one sheet.
- **Script lab:** the writing harness now writes to the target length. It counts words against the
  runtime and tightens a draft that runs long, cutting at most a third per pass. Voice direction can no
  longer change the words.
- **One command:** `python -m studio.make "topic"` runs script lab, production and branded thumbnails.
- **Image generation:** Seedream 5.5 via OpenRouter works ($0.02 per image). See
  [IMAGE_STRATEGY.md](IMAGE_STRATEGY.md) for when a rented GPU starts to pay off (about 1,000+ images
  a month) and on LoRAs (per style, not per channel).

## What the live end-to-end run exposed (all fixed, with tests)

The AI director had never run live through OpenRouter: earlier real runs used the rule-based shot
list. Its first live runs failed four ways:

1. **HTTP 400:** structured outputs refuse a schema with more than 16 nullable/union fields; the shot
   list has 55. Such schemas now go in the prompt (compact, with references), in plain JSON mode,
   still validated by pydantic.
2. **Cut off at 32k output tokens:** the director gets 64k. Parallel judging keeps the smaller cap.
3. **Cut off at 64k:** the prompt said every property was required, so it wrote thousands of nulls. It
   now leaves optional fields out. A cut-off answer reports how much of it was reasoning.
4. **Rejected answers left no trace:** now logged, and kept in `STUDIO_DEBUG_DIR` when set.

New knob: `STUDIO_DIRECTOR_VARIANTS=1` directs once instead of twice-and-compare (about a third of
the director's cost).

## Blocked: the OpenRouter balance is nearly spent

About $3.40 of $167 is left. HTTP 402 stopped the last run at the director's retry. A full video needs
roughly $3–5 of model spend, so the proof video waits for a top-up. Top-ups are your call.

---

# Status, December 14: real B-roll works

## Where it stands

- **Real modern B-roll, judged by eye.** With Pixabay's free API (video and photo), the airlines video
  gets checked real pictures for 17 of 24 beats (run 12). That was 10 of 24 from free archives alone.
  Every pick was looked at by the vision judge; the contact sheet marks any pick it never saw as UNJUDGED.
- **Fast enough.** About 10–40 s per beat, down from 60–200 s. A slow archive is no longer waited for
  once there are 30+ candidates in hand.
- **Real voice.** Fish narrated the whole script for $0.024. Sourcing with vision judging costs about
  $0.90 of LLM per 24-beat video.
- **Misses, and why.** The 7 misses are story-specific scenes: desert storage in 2020, the airline's own
  aircraft, a trading floor. These come from Wikimedia (rate-limited on the build machine, fine on
  yours) or from Storyblocks clips you drop into the inbox.

## Fixed this round, because live runs exposed it

1. Stock libraries got archive searches ("Pinal Airpark stored aircraft"). They now get plain-word
   `stock_queries`.
2. The run reserved 64k output tokens per call. Parallel judging tied up the whole OpenRouter balance,
   and 23 of 24 judgements failed (HTTP 402) **silently**. The allowance now follows effort, 402 is
   retried, and an unjudged pick is logged as an error.
3. The judge saw only a tag-score top 8, so the best pictures went unjudged. It now sees every preview
   and is asked again about any it skips.
4. Composites, photo-manipulations and renders now score low: documentary B-roll must look like footage.

See [BROLL_SOURCING.md](BROLL_SOURCING.md) for where these channels get footage and how the studio
maps to it. Tests: 411 pass.

---

# Overnight (v1.7 continued): the edit, the score and the thumbnail brain

## TL;DR

- **The edit no longer defaults to a slideshow.** A new edit-grammar stage turns the director's intent into
  craft. Act changes dip to black and new scenes dissolve in with their sound arriving early (J-cuts).
  Reveals hold for a beat, then the camera leans in and the text lands. Stills get moves chosen by purpose,
  pushing into the picture's subject rather than its centre. Anything the director sets explicitly is kept.
  I checked the renderer change on real rendered frames.
- **The music follows the edit.** The score drops out before reveals, lands a closing chord at each act end,
  builds through anticipation beats, and lets fast cuts snap to the beat. It works with a licensed track
  library too. Each library track used is written to the rights ledger before the mix, and a render that
  would use an unlogged track is refused.
- **Thumbnail study, batch 2:** 16 more Notion case studies (MW-TH-*), including within-channel pairs. They
  add two hypothesis moves (cutaway, interface frame) and two ideation checks: a picture that repeats its
  title, and a close-up that crops the object out of recognition. The synthesis MW-K-022 is updated.
  Channels with a fixed template show 40x view swings with no design change, so topic is a big confound.
- **Live thumbnail slate (your one approved run):** $0.098 image spend; no draft passed. The ideas were good
  and the execution lost them (blank objects read as slabs, subjects too small). The fixes are built and
  recorded as MW-K-023. **A second slate needs your approval (P1).**
- **Cleanup:** dead code removed, one hex-colour parser instead of three, faster parallax and LoRA scoring.
  Fixed bugs: music mood ignoring the act, a hard-coded style score, QC figures, the parallax direction,
  J-cut sync, hero-shot priority.
- **Charts from real data:** the director can now ask for a chart by dataset (for example FRED CPI from 2015)
  instead of typing numbers. Code plots it with its citation, and QC blocks an empty chart. The writer's
  per-section music now reaches the score. Backdrops under graphics no longer all make the same push.
- **Follow-up pass (after the push):**
  - **Credits:** the description's credits block is now generated from the ledger (`description_credits.txt`).
  - **Music:** beats at t=0 are found; 24-bit and MP3/FLAC tracks are read. Library tracks are resampled to the mix rate, where a 44.1 kHz track used to play about 9% fast.
  - **Bug fixed:** a fresh clone (library index committed, media not) crashed the render on the first missing file. An offline end-to-end run found it.
  - **Speed:** knowledge and font lookups are cached.
  - **Dropped:** a global motion "pace" setting, because it would desync the word-synced graphics.
  - **Reveals hold before the payoff** even when the director chose the camera (before, almost none did).
  - **Packaging judge:** the writers' room checks all 12 title/thumbnail concepts against the packager's rules and an editor picks one with a reason, instead of always taking the first.
  - **Speed:** parallax is 2.4x faster, so the offline assets stage went from 146 s to 51 s. The music library's analysis is cached on disk. The Remotion render (about 430 s for 87 s of video on 4 cores) is now the main cost; it now uses every core but one.
  - **Testing:** `--plan-only` runs everything but the video render, and a new integration test runs it offline on a two-act cut.
- **Real footage first (after your note on the blue/orange plates):**
  - **Stand-in plates fail QC.** A placeholder picture or backdrop is now a blocker. For a real-world story, real B-roll under half the bible's minimum is a major issue, sent back to the asset stage.
  - **Sourcing fixes found in real runs.** Hosts that return 429 get a cooldown, and a long Retry-After fails fast instead of sleeping. Wikimedia is fetched as 1920 px renditions with a contact header, and only Wikimedia hosts receive the contact. Photos need at least 1000 px wide. The director's `shot.search` queries lead, and they widen the subject gate.
  - **Model spend:** each run has a hard cap (`STUDIO_LLM_BUDGET_USD`), and sourcing calls use the mid-tier model.
  - **Lane B (Storyblocks through Claude):** each run writes a work order to `inbox/<video_id>/`. You fill it with clips you download from storyblocks.com yourself (or later the Storyblocks API, once access is granted), and the next run cuts those clips into their beats with the licence in the ledger. See `docs/STORYBLOCKS_LANE_B.md`.
- **Robustness pass (3-hour autonomous block):**
  - **Sourcing under rate limits.** Rate-limited hosts get one request at a time. A circuit breaker skips hosts that are actually down; rate limits don't trip it. Search results are cached on disk for a week. Each beat's search phase has a deadline. The winning picture's licence check and download wait out a cooldown instead of losing the picture. A failed thumbnail falls back to the photo itself. Blur isn't judged on 180 px thumbnails.
  - **Vision judgement.** Logos that belong to the scene (aircraft livery) are no longer "watermarks"; only overlays are. For contextual beats a representative scene of the same kind is allowed; evidence beats must still show the named subject. QC keeps 20% of the model budget. If a judge fails after a render, the render is kept, and a QC check that couldn't run is an issue for a person, never a pass.
  - **Costs.** Identical sourcing and context model calls are answered from disk, and paid narration (Fish) is never bought twice. A real 17-beat sourcing pass cost about $0.40 in model calls.
  - **Standalone.** `.env` loading, `.env.example`, and `python -m studio.doctor [--live]`. Openverse registered clients mint and renew their own tokens.
  - **Review aid.** Every sourcing run writes `sourcing_contact.jpg`: the pick per beat, or why there is none, with the nearest miss.
  - **Found in this environment, not in the code:** Wikimedia rate-limits the cloud's shared outgoing address (10-minute penalties on its image server). Internet Archive files come from `ia*.us.archive.org` hosts this network blocks. Library of Congress was down (503/525). On your own machine the first two don't apply.
  - **Found by watching real runs (py-spy, live logs), then fixed:**
    - A throttled source no longer starves the others. While Wikimedia was in a penalty, NASA and LOC searches never started: they were queued behind it in a shared pool.
    - Background cache-warming now gives way to the beat being worked on. Before, three warm-up threads held Wikimedia's only slot while the current beat's licence check waited behind them.
    - Background work releases a rate-limited host instead of sleeping on its slot.
    - Preview slots go to hosts that will answer now. A host in a long penalty gets only the slots left over.
    - No waiting on a penalty longer than our patience: waiting 90 s on a host that asked for 600 s would only fail again.
    - Temporary model-provider failures (429/5xx/dropped connections) are retried twice with backoff. A permanent failure, such as no credit, is not.
  - **Vision on footage, not just the poster.** The clip chooser now pushes down black leader, frozen frames and title cards (a slate is sharp and still, so it used to win), and names them. A downloaded video whose best window is still a slate is rejected, and the next candidate is tried. With a vision model, a frame from the window we would actually use is judged against the beat (one image call per video winner).
  - **A cooldown is not a verdict.** A beat whose best pictures were lost only because a host asked us to wait is held back. It is retried after the other beats, once the penalty has passed (`STUDIO_DEFER_WAIT_S`). Before, it fell back to a graphic. Seen live: the right airport photo scored 0.71 and was lost to Wikimedia's 10-minute penalty.
  - **The judge's own era verdict counts.** An undated WWII bomber won a 2020 hangar beat although the judge scored its era 0.15. Contextual and evidence beats now reject pictures the judge places in the wrong era, even when the metadata has no date. A candidate the judge skipped can no longer win on keywords.
  - **Portrait and square photos are framed, not thrown away.** Archive portraits, documents and many news photos are not 16:9, so they used to be rejected. They are now shown whole on a blurred, darkened copy of themselves, as explainer channels do.
  - **Each beat hunts for its own picture.** A script line split into several beats ("Planes. Engines. Landing slots.") used to give all of them the line's one SHOW cue, so "runway approach lights" was searched as "hangar". Each directed beat now keeps its own direction.
  - **A search past its deadline lets go.** With one thread per search, stragglers kept queueing on Wikimedia's only slot into the next beats. The HTTP layer now honours the beat's deadline.
  - **Progress you can see.** Each stage and each beat prints one line on stderr ("sourcing c01: sourced from openverse (score 0.53) - Southern California Logistics Airport", or why it failed). `STUDIO_LOG_LEVEL=WARNING` quiets it.
- **Tests: 397 pass.** Every new component has tests; the renderer typechecks.
- Nothing was bought, published or trained. No new keys were requested.

# Report v1.7: thumbnail art direction, reference study, free archives, LoRA as identity exploration

## TL;DR

- **Thumbnails are now ideas first.** A new art-director stage turns the video's punchline into visual ideas. Each idea is built on a named move: diagram as object, scale violation, juxtaposition, product as diagram, a sinister twist on a familiar symbol, and others. Cheap drafts are judged by a vision critic on a phone-size contact sheet; the best varied ideas are re-made at final quality and finished by our own compositor (layering, shadow, typography). No templates and no new QC-only rules: the intelligence that makes the concepts is what changed.
- **Not yet seen live.** The first real slate needs your approval for about **$1.50** of image generation (owner action P1). Every image call is hard-capped by `STUDIO_IMAGE_BUDGET_USD`, which defaults to 0, so nothing spends until you set it.
- **Reference study:** I viewed 51 real thumbnails (study only, nothing stored in the repo) against each channel's own baseline. Notion now has **22 new case studies** (MW-TH-*) across business, finance, technology, science, history, psychology and illustrated entertainment, plus a synthesis (MW-K-022). The synthesis is labelled correlational: it uses public lifetime views, not CTR. Three candidate IDs turned out to be reaction videos and were excluded.
- **Free archives:** Openverse is live. NARA, Europeana and DVIDS are built and need free keys (P3–P5).
- **LoRA:** the five editorial-ink rules are now **hypotheses** (H1–H5), each with a condition for dropping it. A cheap prompting-only identity exploration of 4–6 candidate looks (P2) comes before E1, so E1 trains the best look rather than the first one.
- The consolidated owner list is at the top of `docs/OWNER_ACTIONS.md`, including which resources work in an interactive session and which in the standalone runtime.

# Morning report: premium resources, custom LoRAs, knowledge library, property founder (v1.4)

## TL;DR

- **Spending.** Nothing was bought, registered, trained or published, and no new keys arrived. Everything that needs a paid call is built and tested offline, behind approval gates.
- **One approval requested:** LoRA experiment **stage S1, cap $25** (estimate $15.42). It needs a fal key first. Everything else is listed in `OWNER_ACTIONS.md` with its trigger.
- **Custom LoRAs are now a first-class capability.** The full lifecycle is in place:
  - dataset rights and quality checks
  - synthetic bootstrap
  - content-only captioning
  - training plans and approval-gated submission
  - evaluation on held-out subjects, settings and compositions
  - a versioned adapter registry with promote and rollback
  - automatic use in production, with the adapter version recorded on every image

  The default base is **Qwen-Image-2512**: Apache-2.0, so the adapters are assets we own and can run anywhere, at about $2 per training run.
- **New property founder.** One brief in, one identity out:
  - look, with the reasons it won
  - LoRA versus references, priced by volume and drift
  - fonts, captions, sound
  - thumbnail grammar
  - open decisions for you
- **Thumbnails** follow that grammar and pass a phone-size QC.
- **Real typefaces.** The renderer was silently falling back to system fonts. The card fonts (SIL OFL) are now vendored and used in both the video and the thumbnails.
- **Owner action list.** One consolidated list with per-video economics. At 8 videos a month, hold off on Storyblocks; Epidemic Sound is the first subscription worth buying once publishing starts.
- **Knowledge library.** My recommended Notion structure, plus a small local mirror agents consult at named decision points. It is optional and never a required step.
- **Tests:** 171 pass (155 after v1.3). Schemas re-exported (23).

## 1. What I need from you

In order (full list with links and prices: `OWNER_ACTIONS.md`):
1. **Connect GitHub** and name the canonical Manyworlds, Creator Studio and HyperFrames repos (see section 2).
2. **fal.ai, Claude, Fish and Pexels keys**, as network secrets. These four unlock real images, vision QC, a publishable voice and modern stock.
3. **Approve LoRA S1 (cap $25)** and the look to train. I propose `editorial-ink`. Also provide 3–10 seed images, or approve a first generated round as the look.
4. **Allow the verified-data hosts** (SEC EDGAR, FRED, World Bank, OWID, Wikidata). Also give me the source for the $22B United figure, or let me replace it with an EDGAR number.
5. **Create the Notion workspace** when convenient. I can create the databases through the connector if you'd like.

## 2. This workspace and the canonical Manyworlds implementation

**I can't see Manyworlds from here.** GitHub isn't connected to this environment, and the Notion workspace I can reach has no Manyworlds pages, only "Wonder." and "Brain Candy", which look like separate projects. So I can't yet say which parts of this repo duplicate it.

**My recommendation:** treat this workspace as the R&D and capability source, not a second production system. Once I can read the canonical repo:
1. Inventory Manyworlds against this repo's modules.
2. Port what Manyworlds lacks, as a package or PRs behind its existing interfaces. The candidates are:
   - editorial gate
   - style cards and image direction
   - `studio.lora`
   - founder
   - captions
   - thumbnail QC
   - critic
3. Adopt Manyworlds' versions where it already does something, and delete ours.
4. Keep the shared contracts (`schemas/*.schema.json`) as the boundary, so nothing is coupled by import.

Until then I have added no new pipelines. All v1.4 work is a module the existing backend calls, or a standalone library.

## 3. Custom LoRAs

**When it's worth it.** The founder and `plan_consistency` decide per property. A LoRA is planned when at least one of these holds:
- volume passes break-even against reference edits;
- there are two or more recurring characters;
- reference-conditioned trials drift (more than 25% judged off-look).

Photographic looks with no characters never get one: a recipe plus our grade/grain holds them. Below those thresholds, reference conditioning or a prompt recipe is cheaper and good enough.

**Base models** (research in `docs/research/LORA_TRAINING.md`):

| Base | Licence | Train | Inference | Role |
|---|---|---|---|---|
| Qwen-Image-2512 | Apache-2.0 (portable) | ~$0.95 per 1k steps | ~$0.02–0.035/image | **Default** |
| FLUX 3 Klein | Free under $5M revenue (secondary sources) | $4.30 per 1k | ~$0.012/image | Volume challenger (bake-off S3) |
| FLUX.2 [dev] | Non-commercial weights; outputs commercial only on fal | ~$6.40 per 1k | ~$0.024 | Photoreal, hosted-only |
| Wan 2.2 | Apache-2.0 | ~$5 per 1k | ~$0.10/s | i2v style/motion (S4) |

**Training data rights are enforced in code:**
- Stock is refused.
- CC BY needs your decision.
- Commissioned art needs a recorded training grant.
- **Recraft outputs are refused**, because its terms forbid training on them.
- Other closed generators (Seedream, Nano Banana, GPT Image, Midjourney) need a recorded review.
- Synthetic bootstrap uses Qwen-Image-Edit-2511 (Apache), so its outputs are clean.

**Staged experiment** (`LORA_EXPERIMENT_PLAN.md`; costs computed by `python -m studio.lora.experiment`):

| Stage | Question | Estimate | Cap |
|---|---|---|---|
| S1 | Does a style LoRA beat reference edits on held-out subjects? | $15.42 | $25 |
| S2 | Does a character stay on-model when stacked with the style? | $18.27 | $25 |
| S3 | Klein bake-off: cheaper inference, worth the licence? | $20.27 | $30 |
| S4 | Wan video LoRA, only if stills' look breaks in i2v | $10.00 | $15 |

Each stage stops at its gate, so a weak idea costs about $15, not $64. Staff time (curating 20–40 images) is the real cost.

## 4. Premium resources and per-video economics

The full list is `OWNER_ACTIONS.md`. Every row has: link, what it enables, price and commitment, whether it can be automated, our integration status, and importance.

**Notable findings:**
- **Storyblocks.** Good value at about $30/mo (yearly), but its API is enterprise-only. Downloads would be manual or assisted, then go into the ledger.
- **Shutterstock** is the only premium library with self-serve licensing by API. A quote is worth requesting.
- **Epidemic Sound** (about $10–17/mo) safelists the channel against Content ID, and its MCP server works on a normal subscription.
- **Free, high value:**
  - SEC EDGAR, FRED, World Bank, OWID and Wikidata for verified charts
  - the YouTube Audio Library for music until Epidemic is bought
  - Sonniss SFX bundles
  - YouTube Data and Analytics APIs, to feed performance back into planning
- **Don't buy:**
  - Envato, Artgrid, Midjourney: no API, or automation banned
  - Getty and Pond5 APIs: partner deals
  - personal market-data tiers: no on-screen display rights

**Economics.** For a 10-minute illustrated video:
- **Variable cost:** about $3.0–5.7 (fal $2.5–4.7, plus Claude, Fish and transcription about $0.5–1).
- **Epidemic Pro:** adds $2.13 per video at 8 videos a month, or $0.57 at 30.
- **Storyblocks:** fits the ~$5 target only at around 30 videos a month.
- **Biggest lever:** the fal line. A promoted LoRA moves bulk stills to about $0.03 each.

## 5. Knowledge library (Notion)

`KNOWLEDGE_LIBRARY.md` has the full proposal. In short:

**Three tiers of truth:**
- **Executable truth** stays in the repo: bibles, style cards, QC, registry, configs.
- **A small curated mirror** in `knowledge/`, which agents read.
- **The long-form library** in Notion, for people, with agents reading it on demand.

**What earns a place, most valuable first:**
1. your feedback and preferences
2. our own lessons learned
3. model costs and limits, dated and expiring
4. references, with rights status
5. technique playbooks
6. case studies (craft, never identity)
7. storytelling principles

Least useful: copies of vendor docs, theory the models already know, restated configs.

**Built:**
- `studio/knowledge.py` looks up adopted entries by decision point within a character budget.
- The results are appended as *advisory* context to the director, critic and founder.
- An empty folder means no change; `STUDIO_KNOWLEDGE=0` turns it off.
- Nine seed entries:
  - your standing direction and restrictions
  - B-roll specificity
  - captions
  - i2v prompting
  - when to train a LoRA, and LoRA captioning
  - two lessons from our runs

**Rules:**
- Notion is never called during a production run.
- Agents may write *draft* lessons; only you or a lead adopt them.
- A preference that must bind becomes config plus a test.

## 6. Production upgrades this round

- **Property founder** (`studio/founder.py` → `properties/<id>.json`). Example: `property_ledger-tales.json`. Ledger Tales gets:
  - `editorial-ink`, with alternatives and the reasons they lost
  - references plus a character sheet now, and a planned style LoRA (S1) and character LoRA (S2)
  - triggers `ltzx_style` and `ltzx_narrator1`
  - the editorial caption preset and Playfair Display
  - a thumbnail grammar
  - open decisions, including a side-by-side distinctiveness check against any channel you name

  With Claude it also argues the choice and names recurring visual elements.
- **Thumbnails** (`studio/packaging.py`), shown in `thumbnails_v14.jpg`.
  - Text goes in the calmest part of the hero image, never the timestamp corner.
  - A shadow is applied only as dark as 4.5:1 contrast needs.
  - Three variants are produced for YouTube Test & Compare.
  - QC at 168 px wide covers words, type height, contrast, timestamp, clutter, font substitution and stand-ins.
  - The first version put small type on a busy tail fin; the image-aware placement fixed that.
  - The hero in the sample is a Wikimedia photo already in the ledger, used for an internal preview only. A real thumbnail would avoid airline liveries.
- **Typography fix.** Card fonts (Playfair Display, Archivo Black, DM Sans and Mono, Patrick Hand, Libre Franklin, Nunito, and Gelasio for Georgia) are vendored from @fontsource (SIL OFL, with licences alongside). The renderer loads them, and thumbnails use the same files. I verified this on two stills from the v1.3 plan; no full re-render was done.
- **Style cards** now recommend Qwen-Image LoRAs and warn against Recraft training data.

## 7. Not done, and next

- **Verified-data connectors** (EDGAR, FRED, Wikidata): need the host allowances (A4). They are the fix for the "unsourced figure" QC failures.
- **A thumbnail hero from the founder's concept via fal.** Built pieces exist; it needs a key.
- **Layering.** Depth parallax exists (`studio/parallax.py`, MiDaS small). Cut-out plus inpainted-plate compositing waits on Bria/fal keys; Depth Anything V2 Small is the commercially usable upgrade.
- **Founder wiring.** The founder's identity isn't yet read by `backend.py` (it still takes a bible and a style). The next step is to let a property id supply both. That is a small change I held back until we know how Manyworlds models channels.

---

# Morning report: editorial intelligence, art direction, captions, graphics, sound, critic (v1.3)

## TL;DR

This round worked through the "Creative and Production Direction" brief. It was built on what
already existed, and nothing was deleted. Nothing was bought, published or deployed. **No new keys
were available, so every model-dependent path is built and tested with fakes, not run live.**

- **The system now understands the story, not just nouns.**
  - Every video gets a story context: subject, era, places, and entities with aliases ("the
    airline" = United Airlines, 2020).
  - Every beat gets a purpose, a media role (evidence / context / illustration), the subject that
    must be on screen, and its relation to the previous shot.
  - Sourcing searches for the subject first.
  - A new editorial gate rejects generic, buried or anachronistic matches.

  Re-sourcing the airline video, it threw out 4 earlier picks that were exactly the "random
  airplane" problem:
  - a 1960s Saudi airport for "United is burning cash"
  - a 1900s diplomat photo for "Wall Street"
  - the X-15 rocket plane for "planes"
  - an "unidentified object"

  Those beats now honestly fall back instead. Modern stock (Pexels, Pixabay: free keys) is what
  they need.
- **Mix, cut-rate and shot-length rules are guidance, not law.** They are now advisory, with a
  concrete repair. The Director reasons with a property media strategy (authentic-led for
  business/documentary).
- **Style library.** There are five cards to start, each committing to one constraint:
  - cinematic documentary
  - editorial ink
  - paper cutout
  - minimal figure
  - isometric miniature

  Each covers models by role with prices, prompt recipe, consistency mechanism, LoRA notes, type,
  caption preset, graphics treatment, sound, study-only references, weaknesses and cost per video
  ($1.40–3.50). Agents can adapt, blend or invent cards.
- **AI image direction.**
  - Every generated image gets a brief: what it communicates, why an image, focal point, quiet
    zone for type, layers for parallax, continuity, what to avoid.
  - The brief is compiled into the specific model's prompt dialect (FLUX, Recraft, Ideogram, GPT
    Image, Seedream, Nano Banana, Kling, Veo, Hailuo).
  - `STUDIO_IMAGE=fal:auto` routes each beat to the card's hero or bulk model.
  - A consistency planner picks the cheapest mechanism that holds.
- **Captions are an editor's decision.**
  - Full closed captions always ship (SRT and now WebVTT).
  - On long-form, the picture breathes. Only a key number or a reveal is set as styled type, at
    least 14 s apart, and never where a graphic already says it.
  - Five presets come from the style card. Shorts keep word-highlight captions.
- **Graphics.**
  - Graphics take the property's style card treatment (palette and type where the bible is at
    defaults, line weight, corner radius); light styles wash footage toward paper.
  - Every graphic has a provenance: sourced, unsourced, illustrative or recreated. Illustrative
    and recreated graphics are labelled on screen.
  - **Unsourced figures fail QC.** It caught one: the "$22 billion" callout has no source.
- **Sound.** Sourced footage keeps its own audio. The sound director judges each clip (skips
  silent, clipped or music-like audio), lays the rest as ambience, pre-laps it into establishing
  shots (a J-cut) and lifts it in narration pauses.
- **Critic.** Local triage picks the moments a viewer would most likely notice. Only those frames
  (at most 8) go to a vision model. Notes carry time, problem, why it matters and the cheapest
  repair with its cost (`critic_notes.md`).
- **Code draws graphics, not scenes.** The Director is told code-drawn scenic plates are stand-ins
  only. Scenes come from footage or generated stills animated by the motion engine. The old
  programmatic plates are kept.

## The demo: biz-0001 re-cut with v1.3 (86.6 s, 31 beats)

Same script, same cached sources and the same local (test-only) voice as v1.2. Files are in this
folder: `biz-0001_v13_preview.mp4`, `contact_sheet_v13.jpg`, `critic_notes.md`, `captions.vtt`,
`captions_and_theming.jpg`, `source_check.json`.

**Read it honestly: it looks worse than v1.2 on real footage, and that's the point.**
- **Real footage dropped from 17% to 3% of runtime.** v1.2's real B-roll was mostly the irrelevant
  archive picks listed above. The editorial gate now refuses them, so those beats fall back to
  STAND-IN plates (the dark window frames in the contact sheet). With no Pexels or Pixabay key,
  no modern footage exists for "aircraft storage 2020", "card terminal" or "departure hall".
  Those keys are the single biggest improvement available.
- **Captions:** three emphasis moments, at least 14 s apart:
  - 35.7 s "collateral is its frequent flyer program"
  - 53.0 s "They sell them"
  - 71.7 s "Miles are different"

  The two numeric beats ($22B, $7B) are left to their graphics. Full captions are in the .srt and
  .vtt files.
- **Provenance:** the document, headline and wire-report recreations carry a RECREATION tag, and
  the stock ticker carries ILLUSTRATIVE. QC flags:
  - **major:** the "$22 billion" callout has no source
  - **minor:** the illustrative ticker sits on an evidence beat
- **Critic:** 10 notes, ranked and timestamped, all from local triage (no vision key):
  - 8 "re-source with a keyed stock source", each with the exact query
  - 1 "verify the $22B figure"
  - 1 "the Delta evidence beat shows a generated image; find real footage or use a sourced
    graphic"

  Fix cost: $0.
- **Ambience:** none this time. The surviving real media are photos, and no sourced clip with
  sound made it through the gate. The feature is covered by tests with real noise, tone and
  silence clips.
- **Direct cost of the run: $0** (all local).

The `captions_and_theming.jpg` sheet shows the five caption presets, and the editorial-ink theme
over footage with its ILLUSTRATIVE tag.

## What I need from you

1. **Keys, in order of impact.** Details, limits and links are in `docs/KEYS.md`:
   - **Pexels** and **Pixabay**: free; modern stock for 2020s subjects.
   - **Claude**: vision checks, critic frame review, story context, director.
   - **fal**: art-directed stills and i2v; about $1.40–3.50 per video by style.
   - **Fish**: publishable voice; about $0.15 per 10-minute script, prepaid credit.
   - Freesound, NARA and Smithsonian keys are free and worth having next.

   Add them as environment network secrets. I did not request any this round, since you said you
   would provide access.
2. **Approval** before any paid tier, a trained LoRA (about $2–6 each) or Pathé/AP clips.
3. **Reference images.** The brief says visual references were provided, but none reached this
   session. Put them in `styles/refs/<card>/` or link a Notion page.
4. **Creator Studio and HyperFrames/GSAP.** These aren't in this workspace, and GitHub isn't
   connected here, so I couldn't inspect or consolidate them. The caption, graphics and motion
   work here is in Remotion. If you connect the repos, I'll map what to keep where.
5. **The "$22 billion" figure** needs a source document (QC blocks it until then).

## Economics (per ~10-min long-form, direct cost)

| Item | Lean | Typical | Notes |
|---|---|---|---|
| Voice (Fish s3-pro) | $0.15 | $0.15 | ~10k bytes of script |
| Stills (style card bulk + hero) | $0.60 | $1.20 | 25–35 images, 3–5 hero |
| i2v hero moments | $0.70 | $1.40 | 2–4 × 5 s |
| Utilities (cutout, depth, upscale) | $0.05 | $0.20 | only when layering |
| Claude (story, director, sourcing judgement, ≤8-frame critic) | $0.40 | $0.80 | estimate |
| Stock (Pexels, Pixabay, archives) | $0 | $0 | free keys |
| **Total** | **≈ $1.90** | **≈ $3.75** | under the $5 target; prices to verify on first live run |

## Tests

155 tests pass, including new suites:

- `test_captions.py` (captions, theming, provenance)
- `test_critic.py`
- `test_sound_ambience.py`
- `test_editorial.py`
- `test_art.py`

Renderer typechecks. Schemas re-exported, with migrations for shot list 1.3 and render plan 1.2.

## Known gaps

- **No live model calls this round** (no keys). Fal endpoint ids and prices in the cards are
  marked "verify". They come from search snapshots, and I'll check them against the live catalogue
  on the first keyed run.
- **Fonts.** Editorial ink, paper and isometric cards name open fonts (Playfair Display, Archivo
  Black, DM Sans, Patrick Hand) that are not installed here. The renderer falls back to the
  installed stack. They are OFL and can be installed from fonts.gstatic.com.
- **Footage ambience is judged locally** (level, clipping, tonality). Speech in a clip isn't
  detected yet. A vision/audio model or a VAD would add that.
- **A local layering utility isn't built yet.** That would be a depth-mask cutout plus an
  inpainted background plate, for the "generated illustration animated by the motion engine"
  method. Today's depth parallax covers the simple case. Bria cutout and marigold depth are
  priced in the cards.
- **Freesound, NARA, Smithsonian, Unsplash and Openverse adapters aren't written.** Each is small
  once a key or host is available.


# Previous round: autonomous sourcing and the strategic mix (v1.2)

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
