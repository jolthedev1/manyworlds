# AI-native visual production: what to generate ourselves, what it costs, which channels it favours

Researched 2026-12-14. Three research passes, built on our earlier reports `SELF_HOSTED_MEDIA.md`
(ComfyUI and RunPod) and `GENERATION_MODELS.md` (fal), plus a hands-on Manim trial.

**How the sources were checked:**
- **Read directly:** GitHub, Hugging Face (READMEs, LICENSE files, model-card licence fields) and
  the source repos behind docs.runpod.io and docs.comfy.org. Marked **[primary]**.
- **Not reachable from the build machine:** vendor marketing sites. Their content comes from search
  extracts, marked **[secondary]**.
- **[est]** marks our calculations.
- **No usable-yield rates have been published** for documentary-style generated B-roll. The yields
  below are assumptions to be replaced by our own pilot (see "Next step").

## 1. Bottom line

1. **Generating our own B-roll is cheap.** At the planned settings (720p Wan 2.2, Lightning 4-step,
   40% assumed yield, batched pod sessions), the estimates are:

   | Output | Estimated cost |
   |---|---|
   | Usable 1080p still | about $0.008–0.017 |
   | Usable 5 s clip | about $0.17–0.31 at 720p; about $0.22–0.41 after upscaling to 1080p and 24 fps |
   | Usable minute of generated video | about $2–4 (pessimistic: $5–7) |

   A video that needs 15–20 generated clips costs about **$3–6** in GPU time.
   Stills animated on our own CPU (2.5D parallax, atmospherics) cost **under $0.02 each**. They will
   carry most of the visual load.
2. **The binding constraint is quality and yield, not price.** Generated video works for environments,
   seen at a distance and in slow motion. It fails on hands, faces, readable text, brands and complex
   interaction. Our method has to route around those failures; spending more does not fix them.
3. **Stylised beats photoreal for our purposes.**
   - YouTube puts a "realistic altered or synthetic" label under the player only for realistic
     content [secondary].
   - YouTube's AI detector and "AI slop" viewer surveys hit generic photoreal AI imagery hardest
     [secondary].
   - A distinctive illustrated look, from a property LoRA, is both safer and more brandable.
   - Photoreal generated footage stays a supporting texture, always illustrative.
4. **Channel selection matters more than any provider choice.** The most advantaged formats are
   mechanism and economics explainers, pre-photographic history, how-it-works and science-history.
   In those formats the evidence is documents and data, or no footage of the subject exists at all.
   See section 5.

## 2. Models we can use commercially (UK/EU-safe, under $10M revenue)

| Role | Model | Licence | Notes |
|---|---|---|---|
| Video (default) | **Wan 2.2 I2V/T2V-A14B** | Apache-2.0, no revenue cap [primary] | The community default for realistic environments. 81 frames at 16 fps (about 5 s), 480p or 720p. fp8 fits in 32–48 GB. |
| Video (budget/draft) | Wan 2.2 TI2V-5B | Apache-2.0 | Visibly weaker. |
| Video (hero 1080p) | **LTX-2.5** (22B, distilled + DFR) | Paid licence required at ≥$10M revenue [primary] | Native 1080p/4K at 24 fps; ghosts on dark, low-contrast footage. |
| Video (watch) | LongCat-Video 13.6B | MIT [primary] | 720p at 30 fps, long continuation; little B-roll evidence yet. |
| Video (excluded) | HunyuanVideo 1.5; MiniMax-H3 | Exclude the EU/UK (H3 also excludes the USA) [primary] | Unusable for us. |
| Video (excluded) | Wan 2.5/2.6/2.7/3.0 | Never released as open weights [primary] | API only. |
| Directed motion | Wan-Move-14B-480P, ATI, Wan2.2-VACE-Fun | Apache [primary] | Trajectory and "motion brush" control, region-only animation. |
| Stills (illustrated, all-round) | **Qwen-Image-2512** + Lightning 8-step | Apache-2.0 | The best range of illustrated styles, and our LoRA base. |
| Stills (photoreal) | **Z-Image-Turbo / Base** | Apache-2.0 | The most "non-AI" photoreal look [secondary]. 16 GB. |
| Edit / clean plates | Qwen-Image-Edit-2511 | Apache-2.0 | Removes a subject and fills the background behind it; relights by prompt. |
| Layers | Qwen-Image-Layered | Apache-2.0 | Image to N RGBA layers, at 640 px, so it needs an upscale. |
| Stills (fast) | FLUX.2 Klein 4B | Apache-2.0 | Fast; flat and semi-real styles. |
| **Excluded** | FLUX.2 dev / Klein 9B; FLUX.1 Fill dev; Qwen-Image-2.1; HunyuanImage 2.1/3.0 | Non-commercial or EU/UK-excluded [primary] | |
| Watch list | LongCat-Image, Ovis-Image-7B, GLM-Image, ERNIE-Image | Apache/MIT [primary tags] | A/B them against Z-Image. |

**Corrections to `SELF_HOSTED_MEDIA.md`:**
- Apple **Depth Pro weights are research-only**.
- **DA3 Mono-Large and Metric-Large are Apache-2.0**. Only DA3-Large, Giant and Nested are
  non-commercial.
- MoGe weights are CC BY-NC-SA.
- RMBG-2.0 is CC BY-NC.
- DepthFlow is AGPL-3.0, so we use it for ideas only, never as a dependency.

## 3. Cost per usable output [est]

**Assumptions:**
- Clips are 81 frames at 720p: Wan 2.2 I2V-A14B fp8, lightx2v 4-step, SageAttention.
- Stills are Qwen-2512 with Lightning 8-step.
- 20 usable clips per video, made in 2 pod sessions per video.
- Each session spends 10 minutes on boot, model load and tail.
- A $7/month network volume holds the models, spread over 8 videos.
- One usable minute is 12 clips.
- Yield: image-to-video 40% (pessimistic 25%), stills 40–50%, upscaling 90%.

| Workflow | Usable still | Usable 5 s clip at 720p | at 1080p (SeedVR2 + RIFE to 24 fps) | Usable minute (720p / 1080p) |
|---|---|---|---|---|
| **RTX 5090 pod, $1.39/h** (clip 95 s, 40% yield) | $0.008 | **$0.17** | **$0.22** | **$2.0 / $2.6** |
| RTX 5090, pessimistic (150 s, 25%, 20 min overhead) | $0.010 | $0.33 | $0.41 | $4.0 / $4.9 |
| H100 PCIe pod, $2.89/h (75 s) | $0.010 | $0.25 | $0.31 | $3.0 / $3.7 |
| H100 serverless flex, $4.18/h, 4 cold starts | $0.015 | $0.33 | $0.42 | $4.0 / $5.0 |
| Hosted fallback (fal: Wan turbo, LTX, Kling) | — | $0.25 | $0.50–0.88 | $3.0 / $6–10.5 |

Notes on the table:
- A failed attempt costs about $0.04–0.09. Session overhead adds about $0.07–0.10 per usable clip,
  falling to about $0.02 when several videos share a session.
- Generate the still first. A rejected still costs about $0.004, a rejected clip 10–20× that, so
  composition, palette and the absence of text are checked before any video spend.
- Stills, both illustrated-layered and photoreal, cost about **$0.007–0.017 per usable still**
  including a clean plate and upscale.
- Animating a still on our CPU render box adds nothing to the GPU bill.

**Speed-ups that matter:**
- **Lightning / lightx2v 4-step distillation**, about 20× faster. H200 720p: 643 s → 79 s
  [secondary]. Large motion can show artifacts, which barely matters for slow documentary moves.
- **fp8**, to halve VRAM.
- **SageAttention2**, about 1.2–1.4× end to end.

Speed-ups that don't pay:
- Caches (TeaCache, MagCache, EasyCache) give nothing on top of 4-step.
- torch.compile only pays on long batches.
- Batch size above 1 on a 14B model is pointless: queue jobs instead.

**Upscaling:** SeedVR2 (Apache) gives the most faithful result but is slow (about 312 s per 10 s
clip on a 5090). Apply it only to keepers. FlashVSR is about 8× faster, but its licence is
unverified.

## 4. What to generate, and what never to

**Generate (high yield):**
- aerials of ports, cities and highways;
- slow pushes through factory halls and warehouse aisles;
- ships at sea; trucks and trains at a distance; parked or taxiing aircraft without livery;
- data-centre corridors; dusk skylines; time-lapse skies;
- silhouettes; crowds far away, from behind or out of focus;
- smoke, steam, water, conveyors, robotic arms.

**Avoid:**
- hands at work; faces close up; talking;
- any readable text, signage, screens or livery;
- logos, real landmarks, identifiable companies or products;
- complex interactions; fast motion;
- anything that could pass as evidence of a specific real event.

**Rule:** generated media is always `illustrative`, never `authentic_evidence`. Real people, companies
and events come from authentic sources only. Photoreal generated shots are disclosed under YouTube's
altered or synthetic content setting.

## 5. Channel formats where original visuals are an advantage

Ranked. RPM figures are vendor estimates [secondary].

| # | Property idea | Why it fits | RPM est. | Visual mix |
|---|---|---|---|---|
| 1 | **Business-model and mechanism teardowns** (how Visa, TSMC or insurers make money, from filings) | Filings and data are the evidence, and mechanism animation is the hero | $8–18 | Graphics/docs 50%, illustrated generated imagery 30%, Manim 10%, authentic under 10% |
| 2 | **Data-verified macro explainers** (FRED and World Bank animated) | Verified data beats error-prone competitors; evergreen | $6–15 | Charts and maps 60%, illustrated 25%, Manim 15% |
| 3 | **Pre-photographic economic and military history** in one signature LoRA style | No footage exists, so everyone illustrates; a consistent style is a moat | $4–9 (higher with finance angles) | Illustrated and animated 50%, maps 30%, generated video 10%, artefacts 10% |
| 4 | **How it actually works** (engines, grids, lithography) | Very low footage need; evergreen (Jared Owen: 4.4M subscribers from about 120 videos) | $5–10 | Manim/parametric core plus illustrated context; true 3D may be needed later |
| 5 | **Corporate collapse from the public record** (Wirecard, FTX), stylised | Documents are the footage; stylisation avoids realism labels | $5–12 | Docs 40%, stylised scenes 40% (no photoreal people), maps and parallax 20% |
| 6 | **Science-history narratives** | Manim plus period illustration is rare | $4–10 | Manim 40%, period illustration 40%, public-domain archive 20% |
| 7 | Geopolitics through maps | The map renderer is core; competition is heavy | $5–10 | Maps 60% |
| 8 | Rigorous counterfactuals ("What if...", modelled with data) | Imagined scenes need no footage | $4–10 | Generated 50%, charts 30%, Manim 20% |

**Avoid or keep secondary:**
- news and commentary about recent real people;
- true crime about private individuals (about $1.5–4 RPM);
- list, compilation and bar-race slideshows (templated: the core "inauthentic content" target);
- ambient sleep or AI-story channels;
- AI "expert" hosts on money or health;
- Shorts-first strategies;
- photoreal AI video as the dominant look.

**Policy facts behind this:**
- YouTube renamed "repetitious" to "inauthentic content" on 2025-07-15 and clarified the categories
  in July 2026 (generic or templated, off-putting, AI personas on sensitive topics) [secondary].
- Enforcement is at channel level; in January 2026 YouTube banned 16 AI-slop channels with about
  35M subscribers [secondary].
- The detector misflagged Kurzgesagt [secondary]. A small channel would not get the same fast human
  review.

**Operating rules:**
- 1–4 videos a month per channel.
- Vary structure between episodes.
- Keep visible human editorial authorship and sources in the description.
- Give each property a signature style and recurring visual motifs.
- Frame topics around business and finance for RPM.

## 6. Animated generated imagery (the 2.5D stack)

Everything here runs on our CPU render box unless marked GPU.

1. **Depth.** Replace MiDaS v2.1 small with **Depth Anything 3 Mono-Large** (ONNX, Apache, about 2–6 s
   a still). Use edge-aware refinement (guided filter) instead of Gaussian blur, so subjects don't
   leave halos.
2. **Layers instead of one warped sheet** (the big quality jump):
   - Cut out the subject with a BiRefNet or BEN2 matte (MIT).
   - Get a clean background plate: Qwen-Edit-2511 on the GPU, or LaMa for small holes.
   - Warp each layer by its own depth; this allows 2–3× larger camera moves.
   - Illustrated scenes come pre-layered from Qwen-Image-Layered, or are generated per layer.
3. **Camera model:**
   - pinhole reprojection, with presets for push, truck, pedestal, arc and dolly-zoom;
   - subtle handheld drift and motion blur;
   - amplitude limited automatically by measured disocclusion.
4. **Depth of field and focus pulls:** blur by depth band.
5. **Procedural atmospherics:** depth fog with drifting noise, dust and particles scaled by depth,
   light shafts, rain, grain, halation, paper texture.
6. **Selective animation:** generate a Wan 2.2 or Wan-Move clip on the GPU, then on CPU composite
   only the masked region (SAM 3: smoke, water, screens) over the pixel-stable still, and loop it.
   CPU-only alternative: flow-map scrolling for water and smoke.

This matches the standard After Effects 2.5D method that illustrated-documentary editors use:
1. cut-outs;
2. hole fill;
3. Z-spaced layers;
4. a slow camera;
5. overlays.

Plate preparation is 35–40% of their effort [secondary], and that is exactly the part we can
automate.

## 7. Mechanism animation (Manim) — built, see docs/MANIM.md

Built 2026-12-14: the `mechanism` graphic component. It has five templates:
- `flow`: money or goods moving between parties;
- `breakdown`: a whole split into its parts;
- `cycle`: a flywheel or feedback loop;
- `transform`: an expression rearranging;
- `curve_shift`: supply and demand moving to a new equilibrium.

The director fills a template with data and never writes animation code. Manim Community renders a
transparent clip on CPU (about 3–4 s of rendering per second of output at 1080p). Remotion draws the
brand's page, header and source line underneath. See `docs/MANIM.md`.

## 8. Next step: the pilot that replaces our assumptions

The pilot needs a RunPod key and a spend cap you approve; estimated **$8–12**:
- one 5090 or H100 pod session;
- 10 subjects from section 4, each with 4 stills and 3 Wan seeds per approved still (about 50 clips);
- SeedVR2 and RIFE on the keepers;
- log seconds per clip, yield by subject, overhead and $ per usable clip.

The `comfyui:` provider and the manifest/licence gate already exist (`studio/providers/comfyui.py`).
The pilot also checks them against a live worker for the first time.

## Primary URLs

- **Video:** github.com/Wan-Video/Wan2.2 · github.com/ModelTC/Wan2.2-Lightning · github.com/ModelTC/LightX2V · github.com/Lightricks/LTX-2 (LICENSE-2_x) · github.com/Tencent-Hunyuan/HunyuanVideo-1.5 · github.com/MiniMax-AI/MiniMax-H3 · github.com/meituan-longcat/LongCat-Video · github.com/ali-vilab/Wan-Move · github.com/thu-ml/SageAttention
- **ComfyUI and RunPod docs:** github.com/Comfy-Org/docs (wan2_2, ltx-2-5-dfr, video-upscale, seedvr2, frame-interpolation) · github.com/runpod/docs (serverless GPU pricing, pod pricing)
- **Images:** hf.co/Qwen/Qwen-Image-2512 · hf.co/Qwen/Qwen-Image-Edit-2511 · github.com/QwenLM/Qwen-Image-Layered · hf.co/Tongyi-MAI/Z-Image-Turbo · hf.co/black-forest-labs/FLUX.2-klein-4B · github.com/Tencent-Hunyuan/HunyuanImage-3.0 (LICENSE)
- **2.5D stack:** github.com/ByteDance-Seed/Depth-Anything-3 · hf.co/Jens-Duttke/Depth-Anything-3-MONO-ONNX · hf.co/apple/DepthPro (LICENSE) · github.com/microsoft/MoGe · hf.co/ZhengPeng7/BiRefNet · hf.co/PramaLLC/BEN2 · hf.co/facebook/sam3 · hf.co/briaai/RMBG-2.0 · github.com/advimman/lama · github.com/BrokenSource/DepthFlow
- **YouTube policy (secondary):** support.google.com/youtube/answer/1311392 · support.google.com/youtube/answer/14328491 · tubefilter.com/2026/07/13/youtube-inauthentic-content-monetization-policy-update/ · techcrunch.com/2026/07/20/youtube-clarifies-policies-around-ai-slop-and-upsetting-videos/ · kotaku.com (Kurzgesagt misflag)
- **RPM (secondary):** vidiq.com niche pages · air.io 300-channel RPM study

## 9. Built (v2.0): five modalities, honesty, the generated collection, media economics

- **Modalities** (`studio/editorial/modality.py`): authentic, generated_still, animated_still,
  generated_video and graphic. Each shot maps to one modality, and the QC reports runtime shares per modality.
- **Honesty:** a generated beat whose media role is `authentic_evidence` or `contextual` blocks the
  plan (`generated_honesty`).
  - Generated shots of real brands, places and people were already refused by the shot-list schema.
  - The director rules state that generated media is always illustrative.
- **Generated collection** (`studio/generated_library.py`, table `generated_media`, an additive migration).
  - Every accepted generated still or clip is recorded with its prompt, model, licence and a
    perceptual hash.
  - A picture that is the same shot as one used in another video is refused and regenerated with a new
    seed, so videos never repeat identical shots to save money. Reuse inside one video stays the
    editor's call.
  - `find()` and `stats()` show what the studio owns.
- **Founder media plan** (`PropertyIdentity.media_plan`):
  - The new `PropertyBrief.evidence` field (rich, partial, scarce or none) and the look's family set
    the modality mix and the media strategy.
  - The plan carries a generation-cost estimate per video, at the section 3 rates, and a stated
    advantage. It flags a risk when the estimate exceeds the budget.

## 10. Built (v2.0): sharper 2.5D depth

- **Depth model:** `studio/parallax.py` now prefers **Depth Anything 3 Mono-Large** (Apache-2.0) over
  MiDaS small.
  - Fetch it with `python -m studio.parallax fetch`. The download is about 690 MB, sha256-checked.
  - We use an fp16 ONNX build with the model's sky head folded in.
- **Speed:** on 4 CPU cores, about 5–10 s per still at 518 px, against 0.1–0.4 s for MiDaS. For
  40 stills that is about 5 minutes of CPU per video, at no money cost.
- **Quality:** object edges are sharp, and floors, skies and background figures separate correctly.
  MiDaS gives soft blobs.
- **Edge handling:** the sharp depth is snapped to the picture's edges with a guided filter, and the
  foreground is grown by a few pixels. A moving near edge then carries its own pixels instead of
  tearing the background.
- **Settings:** `STUDIO_DEPTH_MODEL` selects a model and `STUDIO_DEPTH_SIZE` sets the resolution
  (252, 364, 518, 728 or 1036).
- **Not yet built from the 2.5D plan:**
  - layered subject isolation with clean plates (needs a commercially licensed matting model);
  - depth-of-field racks;
  - procedural atmospherics.
