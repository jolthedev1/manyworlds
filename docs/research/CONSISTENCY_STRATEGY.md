# Consistency strategy: do we need a LoRA, or a house treatment?

Written: 2026-12-15. Inputs:
- the ep01 v6 cut (36 frames measured, one per shot) and the v4 critique;
- `LORA_TRAINING.md`, `SELF_HOSTED_MEDIA.md`, `IMAGE_CRAFT_STUDY.md`, `CHANNEL_STYLES_STUDY.md`, `CHANNEL_IDENTITIES.md`, `BROLL_SOURCING_STUDY.md` and `GENERATION_MODELS.md`;
- the brand in `fixtures/channel_business.json`.

Prototype: `studio/treatment.py`, with tests in `tests/test_treatment.py`. The before/after stills named below were made locally and are not committed.

## 0. Answer

**Not now.** A style LoRA is the wrong tool for the problem we have.

- **The problem.** Ep01's generated plates are already consistent with one another; the critique called the gouache style "coherent". The film looks inconsistent for other reasons:
  - it cuts between **five different light boxes** (white filings, cool corporate slides, cream cards, dark plates, saturated posters);
  - the cards are **mostly empty**;
  - **four plates are reused**;
  - **no real photos** of the company, its kiosks, its aircraft or its executives appear at all.
- **A LoRA's reach.** It changes only generated pixels. Under the evidence-first mix (generated 20-35% of shots, per `source_mix`), it would touch at most a third of frames and none of the frames that are off-brand today.
- **What to build instead.** A deterministic **house treatment** for every frame, real or generated:
  1. one grade (a shared black point, white point, warmth and saturation), exported as a 3D LUT so stills and video match;
  2. one grain;
  3. three mounts (full-bleed, print, document);
  4. a duotone for archive;
  5. Ken Burns rules;
  6. a QC check that every frame sits inside the house range.

  It costs $0 to run and is prototyped and tested here.
- **When a LoRA becomes worth it.** Only when all three of these hold:
  - generated stills in one style pass about 200 a month for 3 or more months;
  - a blind A/B (section 3.3) shows reference conditioning failing the style bar;
  - we own training rights to 25-40 curated images.

  Then it is about $4-10 of compute, $60-90 with a proper eval, and 1-3 days of curation.

## 1. Where the inconsistency and "slop" come from (measured on v6)

I measured one frame per shot from the v6 cut in CIELAB:
- 1st-percentile L* = **black point**
- 99th-percentile L* = **white point**
- mean C*ab = **chroma**
- mean b* = **warmth**

I also measured ink coverage on graphics, the share of pixels that are text or marks. The scripts are reproducible with `look_report` in `studio/treatment.py`.

**22 of 36 frames fall outside a single house range.** That breaks down as:
- 20 with crushed blacks (black point below L* 6);
- 15 with clipped paper (white point above 95);
- 6 that are cool or blue against the warm brand;
- 1 that is oversaturated.

| # | Source of inconsistency / "AI slop" | Evidence (v6) | Would a style LoRA fix it? | What fixes it |
|---|---|---|---|---|
| 1 | **Five light boxes.** Every cut changes the paper and the black. | Filings: background #F8F8F8, white point 99, black point 0, neutral. Investor slides: **b* −16** (twocents) and −7 (covid), with saturated purple and royal blue. Cards: cream #E8D8C8, white point 88, navy ink at L* 21. Gouache plates: black point 2-5, mean L* 40-50. LoC posters: b* +16.6, saturated yellow. | **No.** Only the plates are generated. | The **house grade**: one black point, white point and warmth for every source (spec §4.1). On 8 v6 frames the prototype brings 6 into range: the 8-K, the covid slide, the swept term sheet, two plates and the posters. The two it leaves out are informative. The royal-blue investor slide still reads cool (b* −3), so slides need stronger desaturation or a redraw as our own card. The orange boneyard plate is too saturated and warm (C* 28, b* +20), so QC should reject the generation rather than grade it. |
| 2 | **Two brands in the repo** | The channel bible's brand is "engraved ledger": paper #EDE3CE, ink #1B1A17, vermilion pen #B3362B, `finish: engraving`, thumbnail rules "paper, ink and pen red only". Ep01 ignores it. It hard-codes a gouache palette (cream #E9DFC9, navy #22344A, orange #D9822B, sage) in its own build script. | **No.** This is a decision. | The owner picks one palette, and it lives in the bible only. Today the film is orange and the thumbnail rules say red. |
| 3 | **Graphics that are mostly empty paper** (the owner's "tons of white space, skinny bars") | Ink coverage on cards is **1.3%** (y1981), 1.5% (recession), 0.9% (Cayman map), 2.4-3.4% (coupon, chasebuys, breakage), and at most 6.2% (hero number). Sales chart at 1080p: bars are 58 px (5.4% of frame height) with 260 px gaps, so bars fill about 18% of the plot band. Value labels are about 30 px. Hero numbers sit in the middle third with about 50% empty frame. | **No.** This is layout. | Layout minimums (§4.6) in the renderer kit. Plus a QC floor: graphics' data region at least 60% of the frame, ink at least 6%. |
| 4 | **Muddy vignette on flat graphics** | Card corners are **20 L* darker** than the centre (65.7 vs 85.4 on the recession card). The beige turns grey-brown at the edges, which reads as dated and dirty. | No | Vignette of 6 L* or less on graphics (§4.2) |
| 5 | **Reuse** | 4 plates appear twice: desk (program / walkaway), vault, takeoff (notplane / flying, which is also the final shot), and posters (posters / century). | No. A LoRA makes more of the same look, not more *subjects*. | Hard reuse gate (dHash within the episode and across the channel; `allow_reuse_in_channel: false` already exists, so enforce it at plan time). Plus more real sources per beat. |
| 6 | **Relevance: generic metaphor instead of the thing itself** | About 12 of 36 shots are generated "editorial metaphor" plates: desk, vault, bank hall, furnace, empty terminal. There are **zero** real photos of United's aircraft, kiosks, Chicago HQ, executives, the 2020 parked fleet or the 1981 launch. | **No. It makes this worse**: cheaper generic plates mean more of them. | Evidence-first sourcing: LoC (Highsmith, FSA/OWI), NARA/DVIDS, Wikimedia PD/CC BY, licensed editorial for executives. Generated imagery only as connective tissue, at most 20% of shots. |
| 7 | **The look of the generated plates** (teal-navy shadows plus orange sun, centred vanishing-point compositions) | These are the plates that read as "AI editorial" to the owner. They are internally consistent, but they share the training-average grade that `IMAGE_CRAFT_STUDY.md` §0 describes. | **Partly.** A LoRA can lock a more distinctive hand, but only on a curated, owned dataset. The cheaper fix is the grade (it pulls their blacks and saturation into the house range) plus composition rules in the prompt. | Grade plus prompt composition grammar now; LoRA later (§3) |
| 8 | **Motion artifacts** | The swipe melts (the card vanishes, the hand fuses with the terminal). 24→30 fps duplicate-frame judder on Wan clips. Documents drift for the whole shot. | **No.** A video LoRA does not fix morphing or cadence. | Never animate a hero object with i2v. Retime with `minterpolate`/RIFE (built into `ffmpeg_filter`). Push-and-settle rule (§4.5). Clip QA (already in `cut_qc`). |
| 9 | **Text in images** | Pseudo-text on the generated boarding pass and ticket ("program", "walkaway") | Marginally. Qwen-Image renders text, but **any** model text is fake text. | Never let a model render text. Our type is overlaid by the renderer. |
| 10 | **Crops that cut evidence** | twocents crops slide boxes mid-word ("Cus / Unite"). covid_b crops sentences at the frame edge. | No | Crop windows snap to whole layout blocks (`clean_end_window` exists for OCR lines; extend it to boxes) |
| 11 | **Real-world accuracy** | The generated airliners are generic tri-tone jets, and United's livery cannot be shown. The Cayman arc implies relocation. | **No.** A model cannot know what the real thing looks like. | Real photos of the real subject, or a labelled diagram |

**Bottom line of §1.** Of the eleven sources, a LoRA addresses only #7 (partly), and the grade does most of that too.

The owner's specific complaints are all layout, sourcing, reuse and QC problems:
- small or skinny charts;
- white space;
- reuse;
- missing United kiosks, aircraft and executives;
- generic look.

## 2. How strong faceless channels get consistency, and our options

Channel observations come from `CHANNEL_STYLES_STUDY.md` and `CHANNEL_IDENTITIES.md`. They are observational, not frame-measured.

**Pattern: consistency lives in the treatment, not in where the pixels came from.**

- **One grade over mixed sources.** Archive-led channels (the "painted history" and business-documentary tier) put stock, archive and news under one grade, typically:
  - warm, lifted blacks and soft highlights;
  - grain that is constant across shots.

  This is why a 1941 photo and a 2020 clip feel like one film.
- **Mounts and frames.** Real media is rarely shown raw:
  - photos sit as prints with a border and shadow on a ground;
  - documents sit as paper on a desk or ground, with a highlighter;
  - newspaper clippings are torn and laid down.

  The mount carries the brand even when licence terms forbid altering the picture.
- **A closed type system.** Two faces, a fixed caption and credit style, one accent colour reserved for meaning.
- **A map and chart system.** One base map, one accent, labels with halos, data that builds on the spoken word. Charts fill the frame. Wendover- and PolyMatter-style charts are large and simple, never a small chart floating in a big field.
- **One or two transitions, used on purpose.** Hard cuts on words. A signature move (paper slide, match cut) at most once a section. No dissolve between different light boxes.

**Options for us**

| | **A. House treatment** (grade/LUT + grain + mounts + duotone + rules + QC) | **B. Style reference / IP-Adapter** (fixed style block + 4-6 canon refs: Qwen-Image-Edit-2511, Seedream 4.5 refs, Recraft `style_id`, IP-Adapter in ComfyUI) | **C. Style LoRA** (Qwen-Image-2512, Apache-2.0) |
|---|---|---|---|
| Frames it touches | **All:** photos, video, documents, archive, generated, cards | Generated stills only | Generated stills only (plus i2v first frames) |
| Fixes §1 items | 1, 4, most of 7, plus the mount half of 6 | 7 (style drift between plates) | 7 |
| Up-front cost | $0, about 1-2 engineer-days to wire in (prototype done) | About $0.05-2: a canon set and a style block | Compute **$2-10** (fal Qwen trainer $0.00095/step; RunPod self-host $3-5). With proper eval: **$60-90**. Plus **1-3 days** of curation and captioning. |
| Per-image cost | About 0 (CPU; a LUT on GPU or in ffmpeg for video) | $0.03-0.15 | $0.012-0.035/MP |
| Data needed | None (palette hex values) | 4-6 approved images | **25-40 curated images**, varied subjects, constant style, hand-checked captions |
| Rights | Grading is a derivative. Use only where `may_finish` allows (PD, CC0, CC BY, owned, generated, stock). **Editorial and no-derivatives media get the mount only.** | Refs must be ours or PD. Recraft outputs cannot train models. | Training data needs an **explicit training grant**: our own art, PD, or generated by models whose terms allow training on outputs. **Not** press photos, Getty/AP editorial or CC BY-SA. Synthetic bootstrapping risks collapse (`LORA_TRAINING.md` §3.3). |
| Maintenance | Palette lives in one place. Deterministic. Versioned LUT. | Refs drift unless attached on every call | Retrain on each base-model migration (about $50 per LoRA per migration), a registry, eval reruns |
| Risk | Over-grading, which a muted, "same-y" grade can cause. Mitigated by keeping the accent hue. | Inconsistent across days and seeds | Overfitting, memorisation, and a locked "AI house style" that the classifier and the audience learn to spot |

**Cheapest path:** A now, B for the generated share, C only behind the gate in §3.2.

## 3. Recommendation, phases and costs

### Phase 0: now (this week, $0, about 1-2 days of wiring)

1. **Pick one brand palette** and delete the other:
   - gouache cream / navy / orange, which is what the owner likes in v6;
   - or ledger paper / ink / vermilion, which the bible says.

   `studio/treatment.py` defaults to the v6 palette. Its presets are plain `Grade(...)` values, so switching is a one-line change.
2. **Wire `treat()` into the asset stage** for every sourced still that `may_finish` allows, and `mount()` for everything:
   - full-bleed only when the source has the pixels;
   - otherwise a print on the ground;
   - documents as a page.
3. **Grade footage with the same LUT.** `Grade.write_cube()` plus `ffmpeg_filter()`. Per clip, `balanced()` removes the source's colour cast and writes that clip's own `.cube`.
   - Measured: ffmpeg `lut3d` reproduces the Python grade to a **mean of 0.5 and a 99th percentile of 1 code value** (8-bit).
   - Prototype: a v6 i2v clip graded through ffmpeg (`video_pair_airmail.jpg`).
4. **Documents get the DOCUMENT preset** (paper-white page, navy ink, highlighter kept).
   - This turns the #F8F8F8 filings and the purple investor slides into the same paper as our cards. It changes tint, not content.
   - The legal basis (fair-use commentary) is unchanged, but **record the tint in the ledger** as we already do for CC BY changes.
5. **Add a look gate to `cut_qc`.** Run `look_report` on one frame per shot. Fail the build when more than 10% of shots are outside `HOUSE_RANGE`. v6 would fail at 22/36.
6. **Hand these layout minimums (§4.6) to the renderer-kit owner.** Also hand over the reuse gate and the "generated at most 20% of shots" gate. These are the owner's top complaints, and none of them is a style problem.

### Phase 1: next 2 episodes (about $0-20)

- **Generated connective tissue via references, not training.** Use:
  - one 50-word style block;
  - 4-6 canon plates passed as references (Qwen-Image-Edit-2511 or Seedream 4.5);
  - an explicit composition grammar: subject third, horizon, quiet zone, deep focus.

  The grade then unifies these plates with real media. Run on the existing self-hosted path: Wan 2.2 TI2V-5B for ambient motion only, about $0.06 a clip.
- **Collect the would-be LoRA dataset as a by-product.** Tag every approved, rights-clean generated plate in the generated library. By episode 4 we will know the true monthly volume and have 25-40 candidates without extra spend.

### Phase 2: a LoRA, only behind this gate

Train a style LoRA (Qwen-Image-2512 on fal, or ai-toolkit on RunPod) when **all** of these hold:
1. **Volume:** at least about 200 generated stills a month in that style for at least 3 months (`LORA_TRAINING.md` §8 break-even).
2. **Measured gap:** in the A/B below, the reference method (B) loses on *generated-only* shots. The judge prefers the canon board's style for the reference outputs in fewer than 65% of pairs, or the plates show visible drift across episodes.
3. **Rights:** 25-40 curated images with a training grant, at least 30% made or commissioned by us, provenance logged.

Budget:
- **First run:** about $4-10 compute, $60-90 including the eval grid, 1-3 days of curation.
- **Video LoRA (Wan 2.2 i2v, about $2-30):** only if measured i2v drift is unacceptable after the grade.
- **Recurring character:** this is the one case where a LoRA pays off early. We have none, and the brand says "never photoreal people".

### 3.3 The eval that decides: blind A/B in context, judged on a rubric

Consistency is relational, so we judge **shots in their sequence**, not isolated images.

- **Unit.** A 12-second excerpt of the real cut with its narration: the target shot plus its neighbours. Render it in each arm. Use 24 excerpts per comparison, chosen to cover documents, photos, plates, cards and video.
- **Arms.**
  - A0 = current pipeline;
  - A1 = A0 + house treatment;
  - B = A1 with generated shots made by references;
  - C = A1 with generated shots from a LoRA (only once phase-2 conditions are plausible).
- **Judges.**
  - **VLM judge.** Gets the art bible, the palette swatches, the excerpt pair (frames at 2 fps plus the transcript), and both orders to cancel position bias.
  - **Calibration.** The judge is calibrated first on 50 human-labelled pairs. We accept it only if it agrees with the humans at least 75% of the time.
  - **Humans.** The owner plus two blind raters on the same 24 pairs.
- **Rubric (1-5 per axis, and a forced choice).**
  1. **Cohesion.** Does this shot look like it belongs between its neighbours (light, colour, grain, mount)?
  2. **Relevance.** Does the picture show what the narration says *at that word*, and is it the real thing when a real thing exists?
  3. **Craft.** No morphs, judder, fake text, mid-word crops, or a near-empty frame.
  4. **Legibility.** Can a viewer read every number and label at phone size (about 390 px wide)?
  5. **Beauty / not-slop.** Would this frame survive in a Wendover or Asianometry cut?
- **Objective co-metrics.** Reported with the judges; they do not decide.
  - `look_report` pass rate;
  - frame-to-frame ΔE of white point and black point across cuts;
  - style-vector variance across generated shots (`studio/lora/features.py`);
  - ink coverage on graphics;
  - reuse count (dHash).
- **Decision rules.**
  - Ship A1 if it wins at least 60% of forced choices on cohesion with no loss on relevance.
  - Train C only if B fails the phase-2 style bar.
  - Keep C only if it beats B in at least 65% of generated-shot pairs **and** does not lower relevance or raise the "slop" score.
- **Cost.** About $10-15 of judge calls per comparison, plus about 1 hour of human rating.

## 4. Treatment spec (implemented in `studio/treatment.py`, tested in `tests/test_treatment.py`)

All values are for the v6 gouache palette. Swapping the palette means swapping the hex values only.

### 4.1 Grade (per pixel, LUT-able; `Grade`)

The order of operations is:
1. Per-source white balance (`balanced`):
   - grey-world on the mid-tones (L* 20-85);
   - 70% of the way to the house neutral, a* +1, b* +6.
2. Saturation multiplier, with the accent hue protected (a Gaussian of ±22° around the accent).
3. A smoothstep S-curve at `contrast` strength.
4. The **print range**: black maps to the ink colour and white to the paper colour (no #000, no #FFF).
5. Split tone: shadows lean navy, highlights cream, weighted by (1−Y)² and Y².

| Preset | black → | white → | contrast | saturation | accent kept | split | grain σ | vignette |
|---|---|---|---|---|---|---|---|---|
| `photo` (real stills) | #15191F (L* ≈ 8) | #F3ECDD (L* ≈ 93) | 0.35 | 0.72 | #D9822B at 1.0 | 0.25 | 0.022 | 0.10 |
| `video` (real footage, i2v) | same | same | 0.30 | 0.75 | same | 0.25 | 0.018, temporal | 0.08 |
| `document` (filings, slides) | #1A2638 navy ink | #EFE6D3 paper | 0 | 0.55 | highlighter #E8B93A at 0.9 (±30°) | 0 | 0 | 0 |
| `archive` (B&W, duotone) | #1E2530 | #EDE3CF | 0.25 | 0 | none | 0 | 0.035 | 0.12 |
| `generated` (our plates) | same as photo | same | 0.10 | 0.92 | same | 0.12 | 0.015 | 0.06 |

**House range (`HOUSE_RANGE`, checked per shot).**

| Measure | Allowed range | Note |
|---|---|---|
| Black point (1st-percentile L*) | 6-22 | Low-ink frames are exempt from the upper bound. 22 is the navy card ink. |
| White point (99th-percentile L*) | 86-95 | |
| Mean chroma | 2.5-22 | |
| Mean b* | +2 to +16 | |

**Prototype result.** All five test sources pass after treatment, and all five failed before:
- a Highsmith (LoC, public domain) DCA kiosk hall;
- an FSA/OWI 1940s airline ticket counter;
- a LoC United poster;
- the 8-K page;
- a generated terminal plate.

### 4.2 Grain, vignette, texture

- **Grain** is luma-only and Gaussian. It is sized relative to 1080p, so it does not scale with source resolution. It is heavier in the mid-shadows, with a 0.35 floor.
  - It is applied **after** any resize or super-resolution, never before.
  - For video: ffmpeg `noise=c0s=4:c0f=t`, which is temporal, so the grain moves.
- **Vignette** has radial falloff only beyond 35% of the radius. Maximum depth:
  - 0.10 for photos, which is about 6-8 L* at the corners;
  - **0.0 on graphics.** Today's cards lose 20 L* at the corners. Cut that to 6 or less in the renderer.
- **Paper texture** applies to the ground and mounts only. It never goes over a photo, because texture on a photo reads as dirt. Amplitude is ±3% (`_paper_texture`).

### 4.3 Mounts (`mount`)

- **full.** Cover-crop full bleed. Only when the source is at least 1600 px wide and at least 1.4:1 after the crop, so the source is never upscaled more than 1.25×.
- **print.** The default for anything smaller, for portrait sources, and for posters.
  - The picture fills 86% of frame height. It is never a small picture floating in beige, and it is never upscaled more than 1.6×; past that, run super-resolution first (Real-ESRGAN, conservative 2×).
  - Paper border: 2.5% of the short side, colour #F6F0E4.
  - Two shadows, lit from above: a contact shadow (4 px down, blur 3, opacity 0.5) and a soft shadow (16 px down, blur 22, opacity 0.24).
  - Tilt at most 1.5°, alternating sign between consecutive prints.
  - Credit in the renderer's backed pill, under the print, never on it.
- **document.** A page on the ground: no border, no tilt, page shadow at 0.30.
  - Crop to whole layout blocks, never mid-word or mid-box.
  - Highlighter wipe on the spoken words (existing).
- **Editorial or no-derivatives media** (Getty/AP press photos of executives, CC BY-SA, news clips): **mount only, no grade.** The mount, ground and type supply the consistency.
- **Archive scans.** Trim mounts and captions (`trim_margins`). Optionally keep the film edge or sprocket holes as an authenticity cue, but only for one era per episode.

### 4.4 Archive duotone

- Use the `archive` preset: ink #1E2530 to paper #EDE3CF.
- It applies to every B&W photo and to colour archive that is pre-1970 and badly faded.
- It is a true two-colour map: the test checks that every pixel lies on the ink-paper segment, within 0.02.
- Colour posters stay in colour under `photo`, because their colour is the content.

### 4.5 Ken Burns and motion (`push_plan`)

- **Stills.** A linear-eased push at **2% a second**, capped at **+12%**.
  - The move ends **1.5 s before the cut**, so the frame is read still.
  - The push never needs more than 1.25× of the source's pixels. If it would, mount the picture as a print and hold it with no push.
  - Alternate push-in and pull-out (or drift direction) between consecutive stills.
  - Use one move per shot, and never a move plus a zoom.
- **Documents.** Use the existing push-and-settle rule (`settle_fraction`): the push ends 0.5 s after the last highlight, with at least 1.5 s still.
- **Generated plates.** 2.5D parallax is allowed. Use i2v only for ambient motion (smoke, light, crowds, slow aircraft), **never for a hero object or a hand**.
- **Footage.** Retime to 30 fps with `minterpolate=mi_mode=mci` or RIFE. **Never** use frame duplication or the `framerate` blend. `ffmpeg_filter(fps_out=30)` builds the chain.
- **Transitions.** Hard cut on the word by default.
  - At most one signature transition per section: a paper slide, or a match cut between print and full-bleed.
  - No cross-dissolve between two different mounts.

### 4.6 Layout minimums for graphics (the renderer kit owns these; none is a style problem)

- **Bars.** Bar thickness at least 45% of its band (today about 18%), and at least 90 px at 1080p for two to four bars.
  - Value label at least 48 px, at the bar end or inside the bar.
  - Category label at least 36 px.
- **Fill.** The data region covers at least 60% of the frame, and ink covers at least 6% (today 0.9-6.2%).
- **Hero numbers.** Cap height of at least 160 px. The supporting line is at least 40 px. Nothing smaller than 24 px except the source line.
- **Timelines and maps.** Labels at least 32 px with a halo. No graphic may be more than 70% empty paper for longer than 0.5 s.
- **Reuse.** No plate appears twice in an episode (dHash ≤ 6 between any two shots fails), and no plate is reused across the channel.

## 5. What this does not solve (and who owns it)

- **Sourcing.** Real United aircraft, kiosks, executives at the 2020 press events, the 2020 parked fleet, the 1981 launch. This is search plus rights.
  - The pipeline needs web-search sourcing (e.g. Exa or Perplexity) feeding the LoC, NARA, DVIDS and Wikimedia APIs and an editorial licence for executives.
  - **Relevance check needed.** The Highsmith kiosk photo used in the prototype shows *Delta* kiosks at DCA. That is fine as a generic "airline kiosk", but wrong for a United-specific line. A relevance check must read what is in the picture against the line spoken over it.
- **Captions and script.** These sit outside this report.
- **Brand decision (§3, phase 0, step 1).** This needs the owner.
