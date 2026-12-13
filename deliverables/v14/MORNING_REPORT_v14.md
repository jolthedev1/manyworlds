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
