# Custom LoRA training for property-specific styles and characters

Researched: 2026-12-12. Companion to `GENERATION_MODELS.md`, which holds the fal endpoint and price tables this report builds on.

Scope: proprietary style and character adapters for a commercial AI video studio. Each channel needs hundreds of stills, which are then animated with image-to-video (i2v).

> **How this was verified (read first).** This session's network blocked direct fetches of `fal.ai`, `bfl.ai` and `help.bfl.ai`, so no page could be fetched. Every fact comes from web-search extracts, and the date seen is **2026-12-12** unless stated otherwise. Tags used throughout:
> - **[primary]**: the vendor's or licensor's own page.
> - **[secondary]**: press, blogs, mirrors or summaries.
> - **[memory]**: not found in this pass and stated from background knowledge.
> - **[conflict]**: sources disagree.
>
> This is not legal advice. Have counsel read the actual licence text before the studio depends on any base model's weights or terms.

---

## 0. TL;DR: recommended default stack

| Use case | Base model | Trainer | Inference endpoint | Why |
|---|---|---|---|---|
| **(a) Illustrated styles** (ink, flat, anime-ish, painterly) | **Qwen-Image-2512** (Apache-2.0) | `fal-ai/qwen-image-2512-trainer-v2` (**$0.00095/step**, 500-step minimum, so about $1.90 for 2,000 steps) | `fal-ai/qwen-image-2512/lora` (~$0.02-0.035/MP [conflict]) | Cleanest licence: weights and LoRA are portable and self-hostable, with no revenue cap. Strong at illustration and text. Cheapest trainer found. |
| (a) challenger / volume tier | **FLUX 3 Klein** (FLUX Kommunity: free commercial use under $5M revenue; on fal, commercial use is covered by fal's licence) | `blackforestlabs/flux-3/klein/base/trainer` ($0.0043/step, so $4.30 per 1k) | `blackforestlabs/flux-3/klein/text-to-image/lora` ($0.012/MP, up to 3 LoRAs) | Cheapest inference per image at volume. Run a bake-off against Qwen on the first style. |
| **(b) Photoreal / cinematic look** | **FLUX.2 [dev]** via fal (outputs commercially usable per fal; weights non-commercial) | `fal-ai/flux-2-trainer` ($0.0064/step per fal guide, so $6.40 per 1k [conflict: $0.008 and $0.0255/step also seen]) | `fal-ai/flux-2/lora` (from $0.012/MP) | Best photoreal LoRA fidelity among the open-weight options. The LoRA is tied to fal or a paid BFL licence. Apache fallback: **Z-Image** (`fal-ai/z-image-trainer`, $2.26/1k). Often no LoRA is needed: prompt FLUX 3.1 or FLUX.2 [pro] first. |
| **(c) Recurring characters** | Same base as the channel's style LoRA (Qwen-Image-2512 by default) | Same trainer, a separate character LoRA | Same LoRA endpoint, style + character stacked | One base per channel keeps stacking predictable. Use Seedream 4.5 or Nano Banana edits for hard poses. |
| **(d) Video** | Animate LoRA stills with **Kling 3.0 Std / Hailuo 2.3 Fast** first. Use a **Wan 2.2 A14B i2v LoRA** (Apache-2.0) only if style drifts. | `fal-ai/wan-22-trainer/i2v-a14b` ($0.005/step, about $5 per 1k steps) | `fal-ai/wan/v2.2-a14b/image-to-video/lora` ($0.10/s) | The first frame carries most of the style. Train a video LoRA only when measured drift is unacceptable. |

**A meaningful first experiment costs about $60-90 on fal** (single base: 1 style + 1 character LoRA, 2 runs each, full eval). A two-base bake-off (Qwen-Image vs FLUX.2 [dev] or Klein) with i2v checks costs **about $130-180**. See section 7.

---

## 1. Licence table: base models for LoRA training and inference

| Base | Weights licence | Commercial **outputs**? | Self-host / fine-tune commercially? | fal LoRA endpoints / trainers | Confidence |
|---|---|---|---|---|---|
| **FLUX.1 [dev]** (incl. Kontext/Krea [dev]) | FLUX [dev] Non-Commercial License **v2.0 (25 Nov 2025)** | Help center and model cards say outputs may be used commercially, with no BFL ownership claim. The NCL also says outputs may not be used to train a model **competitive with FLUX [dev]**. | **No** without a paid licence. **Self-Serve Dev License: $999/month per model, 100k images included, $0.01 per extra image; contact sales above 1M/month.** It covers self-hosting plus derivatives (LoRAs). Kontext, Tools and Krea [dev] are each $999/month; bundle discounts exist. Enterprise pricing from 200k generations/month. | `fal-ai/flux-lora`, `flux-lora-fast-training` ($2/1k steps), `flux-kontext-lora`, `flux-krea-lora` | Medium. Price is [primary, BFL help center, last updated 19 Sep 2025]. A newer BFL licensing page bundles FLUX.2 [dev] and FLUX 3 Klein at 100k images/month with "first 3 clients included" and per-client fees beyond that [conflict] |
| **FLUX.1 [schnell]** | Apache-2.0 | Yes | Yes | `fal-ai/flux/schnell`; LoRA support is weak (distilled) | High [memory; consistent with GENERATION_MODELS.md] |
| **FLUX.2 [dev]** (32B) | FLUX [dev] NCL v2.0 | HF card: outputs may be used "for personal, scientific, and commercial purposes". An HF thread argues §4(a) contradicts this [conflict]. **fal states that images generated via its API with FLUX.2 [pro] and [dev] can be used commercially.** | No without a BFL commercial licence (see above) | `fal-ai/flux-2/lora`, `fal-ai/flux-2-trainer` (+ `/edit`, `-v2`) | Medium |
| **FLUX.2 [pro] / [flex] / [max]** | Proprietary API | Yes (BFL API terms: full commercial usage rights) | No weights. No LoRA (BFL has a separate finetune API) | `fal-ai/flux-2-pro` etc. No LoRA. | High |
| **FLUX.2 [klein] 4B** | **Apache-2.0** | Yes | Yes | `fal-ai/flux-2-klein-4b-base-trainer` (~$5/1k steps per a fal comparison page) | High (HF card, VentureBeat, Vercel) |
| **FLUX.2 [klein] 9B** | FLUX Non-Commercial License (v2.1 per one source) | As FLUX.2 [dev] | No without a licence | `fal-ai/flux-2-klein-9b-base-trainer` | Medium |
| **FLUX 3 Image Klein** (launched 15 Oct 2026) | **FLUX Kommunity License**: free commercial use (incl. self-hosting) for individuals and companies under **$5M annual revenue including affiliates**. Above that, a paid self-hosted licence or API. | Yes under the licence. On fal, fal's arrangement applies. | Yes under $5M. Fine-tuning and LoRA rights for larger firms are in BFL's paid commercial tier, "within a single domain". | `blackforestlabs/flux-3/klein/base/trainer` ($4.30/1k), `.../klein/text-to-image/lora` | Medium [secondary: VentureBeat, Magica, CryptoBriefing]. The BFL page itself does not state $5M. |
| **Qwen-Image / -2512 / -Edit-2509/2511** | **Apache-2.0** (HF card metadata and repo licence section) | Yes | Yes | `fal-ai/qwen-image-2512/lora`, `qwen-image-edit-2511/lora`. Trainers: `qwen-image-2512-trainer` ($0.0015/step), **`-v2` ($0.00095/step)**, `qwen-image-trainer`, `qwen-image-edit-2509-trainer` ($4/1k), `-2511-trainer`, `qwen-image-layered-trainer` | High [primary HF card] |
| **Z-Image (Turbo / Base)** (Tongyi-MAI, 6B) | Apache-2.0 | Yes | Yes. Train on **Base** or with Ostris's turbo training adapter: training directly on Turbo degrades the distillation. | `fal-ai/z-image-trainer` ($2.26/1k; page shows "Commercial use permitted"), `fal-ai/z-image-base-trainer` (price not found) | Medium-high [secondary + fal page] |
| **HiDream-I1** (Full/Dev/Fast) | Transformer: **MIT**. Bundled parts: FLUX.1-schnell VAE (Apache), T5 (Apache), **Llama-3.1-8B-Instruct (Llama 3.1 Community License)** | Yes, subject to the Llama licence (700M-MAU clause, attribution) | Yes, with the Llama terms | No fal LoRA endpoint found | Medium [primary HF card] |
| **SDXL 1.0** | CreativeML **OpenRAIL++-M** | Yes, with use-based restrictions | Yes | Older ecosystem. Not recommended for new work. | Medium [memory]. Note: SDXL **Turbo** falls under the Stability Community License instead. |
| **SD 3.5** (Large/Medium) | **Stability AI Community License**: free commercial use under **$1M annual revenue**; Enterprise licence above that | Yes under $1M | Yes under $1M | Limited on fal | High [primary stability.ai/license]. Group-vs-entity revenue test is ambiguous. |
| **Chroma1-HD** (8.9B, FLUX.1-schnell derived) | Apache-2.0 | Yes | Yes | Civitai trainer recipe exists. No fal endpoint confirmed. | Medium [secondary; official card line not seen] |
| **Lumina-Image 2.0** (2B) | Apache-2.0 (org statement on HF) | Yes | Check the **Gemma text-encoder** terms (Gemma Terms of Use, not Apache [memory]) and VAE config | Not on fal | Medium |
| **Wan 2.1 / 2.2** (image and video) | **Apache-2.0**. The README disclaims rights over generated content. | Yes | Yes. No territory list or revenue cap. | `wan-22-image-trainer` ($0.0045/step), `wan-22-trainer/t2v-a14b` ($0.004/step, default 400 steps), **`wan-22-trainer/i2v-a14b` ($0.005/step)**; inference `fal-ai/wan/v2.2-a14b/{image,text}-to-video/lora` $0.10/s | High [HF mirror, ComfyUI docs; official LICENSE not fetched] |
| **HunyuanVideo / 1.5** | Tencent Hunyuan Community License (not OSI) | Yes, in-territory | **Territory excludes the EU, UK and South Korea.** Commentators report a clause barring the use of outputs to improve other AI models. | Replicate `zsxkib/hunyuan-video-lora` | Medium. **Avoid if the studio or its clients operate in the EU or UK.** |
| Recraft / Ideogram / Seedream / Nano Banana / GPT Image | Proprietary APIs | Yes per their terms | No LoRA. Recraft has `style_id`; Ideogram has custom models. | n/a | See section 5 for training-on-outputs restrictions |

**fal's commercial-use policy** [primary fal FAQ]: "Most models on fal are available for commercial use and are marked with a Commercial use badge on the model page." Per fal, this badge means fal holds the rights to offer the model commercially, even when the model is not open-source. "Research only" models are restricted to non-commercial use. Each model's own licence is the final word. **Rule: use only endpoints and trainers whose page shows the Commercial-use badge, and record the badge with its date in the LoRA registry.**

**Lock-in consequence.** A LoRA trained on FLUX.1/FLUX.2 [dev] or Klein 9B is commercially usable **only** on a licensed host (fal, BFL, Replicate and similar) or with a $999/month BFL self-hosting licence. LoRAs on Qwen-Image, Z-Image, Wan, FLUX.2 Klein 4B and Chroma are **portable assets** that the studio can run anywhere. That portability is why Qwen-Image is the recommended default.

---

## 2. Training services and costs

### 2.1 Hosted trainers (fal unless noted)
| Trainer | Price | 1 style LoRA (~1,500-2,000 steps) | 1 character LoRA (~2,000-2,500 steps) | Notes |
|---|---|---|---|---|
| `fal-ai/qwen-image-2512-trainer-v2` | $0.00095/step (500-step minimum) | **$1.40-1.90** | $1.90-2.40 | Cheapest option found |
| `fal-ai/qwen-image-2512-trainer` (v1) | $0.0015/step | $2.25-3.00 | $3.00-3.75 | |
| `fal-ai/z-image-trainer` | $2.26/1k | $3.40-4.50 | $4.50-5.65 | Photoreal-leaning |
| `blackforestlabs/flux-3/klein/base/trainer` | $0.0043/step (100-step minimum) | $6.45-8.60 | $8.60-10.75 | |
| `fal-ai/flux-2-klein-4b-base-trainer` | ~$5/1k (secondary) | ~$7.50-10 | ~$10-12.50 | Apache-2.0 weights |
| `fal-ai/flux-2-trainer` (FLUX.2 [dev]) | **$0.0064/step** (fal guide formula). Also seen: $0.008/step and "0.0255 × steps" [conflict; the latter may be v2 or another variant] | $9.60-12.80 (worst case $38-51) | $12.80-16 | 9-50 images |
| `fal-ai/flux-lora-fast-training` (FLUX.1 [dev]) | ~$2 per 1k steps; guide: face LoRA $6 for 2,500 steps | ~$3-4 | ~$5-6 | `is_style: true` flag; auto-caption and auto-mask |
| `fal-ai/wan-22-image-trainer` | $0.0045/step | $6.75-9 | | Image LoRA usable on Wan video |
| `fal-ai/wan-22-trainer/t2v-a14b` | $0.004/step (default 400 steps) | $1.60 at default | | Trains the low-noise expert only |
| `fal-ai/wan-22-trainer/i2v-a14b` | $0.005/step (fal guide, citing the 15 Oct 2026 page; guide also mentions "$2 minimum" [conflict]) | $2-5 for 400-1,000 steps | | Match the trainer to the inference mode (i2v) |
| Replicate `ostris/flux-dev-lora-trainer` (and `qwen/qwen-image-lora-trainer`, `ostris/wan-lora-trainer`) | H100 at **$0.001528/s (~$5.50/h)**, billed per second | ~$2-5 (typically 20-40 min, [memory]) | similar | Replicate hosts FLUX [dev] outputs commercially |
| Civitai on-site trainer | Buzz. SD1.5/SDXL from 500 Buzz; Flux ~2,000 Buzz (secondary). Formula steps × costPerStep + epochs × 20. | | | **Not recommended for proprietary work.** Its FAQ says trained models are not private by default, so the data and LoRA live on a public community platform. |

### 2.2 Self-hosted (ai-toolkit, kohya, SimpleTuner, diffusers, musubi-tuner)
- **GPU prices (late 2026):**
  - RunPod Community H100 PCIe from $1.99/h; SXM from $2.69/h.
  - RunPod Secure: about $2.89-3.99/h.
  - Modal H100: about $3.95/h at full utilisation, billed per second, with $30/month free credit.
  - RTX 4090: about $0.58-0.69/h.
- **Typical wall-clock times** (secondary; Spheron, July 2026):
  - FLUX.2 [dev] LoRA, 1,000 steps: 2-4 h on an RTX 4090 ($1.16-2.32) or 1-2 h on an H100 PCIe ($2-4).
  - Qwen-Image (20B): expect about 1.5-2x FLUX.2 [dev] time per step at equal resolution [memory/extrapolation].
  - Z-Image (6B) and Klein 4B: well under 1 h on an H100 [memory].
  - High rank is a trap: one report measured rank-1024 FLUX.2 at 179 s per iteration (about 50 h per 1k steps).
- **Wan 2.2 video LoRA (musubi-tuner or ai-toolkit):**
  - Needs at least 24 GB VRAM and 64 GB system RAM. An A100 or H100 is recommended for 720p.
  - musubi trains the high- and low-noise experts in one command (`--dit` / `--dit_high_noise`).
  - Video runs take hours, not minutes, because batch size is 1 and sequences are long. Budget about 3-8 H100-hours ($6-30) per video LoRA [extrapolation].
- **Tooling:**
  - **Ostris ai-toolkit**: broadest coverage (FLUX.1/2, Klein, Qwen-Image, Z-Image, Wan) and a UI. Recommended self-host default.
  - **kohya sd-scripts**: SDXL/FLUX.
  - **musubi-tuner** (kohya): Wan and HunyuanVideo.
  - **SimpleTuner**: FLUX, Qwen-Image; also has a Replicate wrapper.
  - **DiffSynth-Studio**: Qwen and Z-Image.
  - **diffusers** examples: research use.
- **When to self-host.** Only once the studio trains more than about 10 LoRAs a month, needs custom features (masked loss, DoRA/LoKr, regularisation sets, per-block ranks), or needs data to stay in its own cloud. Hosted trainers are cheaper than an engineer's hour at the volumes described here. **Self-hosting FLUX [dev]-family weights commercially needs the BFL licence. Qwen, Z-Image and Wan do not.**

---

## 3. Dataset recipe

### 3.1 Size and diversity
| | Style LoRA | Character LoRA |
|---|---|---|
| Images | **20-40** (BFL Klein guide: 20-40; "below 20 there is insufficient variation"; Flux community: 20-30). Up to 50-80 for broad styles. | **15-30** (common guidance 15-25; FLUX.2 trainer accepts 9-50) |
| Diversity | Vary **subjects, settings, compositions, scale, time of day and palette context**. Keep the **style constant**. Avoid any one object or character dominating, or it becomes part of the "style". Include the channel's real content mix (people, objects, environments, abstract or diagrammatic). | Vary **pose, angle (front, 3/4, profile, back), expression, framing (close-up, mid, full body), outfit if it is not canonical, background and lighting**. Keep **identity** constant. Include about 20-30% full-body shots. |
| Must avoid | Watermarks, text (unless text is part of the style), near-duplicates, mixed sub-styles | Other characters in frame, occluded faces, a single outfit or background in every image (unless that is canonical) |
| Resolution | ≥1024 px on the short side. Train at 1024 with **aspect-ratio bucketing** (all trainers listed support it). Include 16:9 crops because the output is video. | Same. Crop to keep the face at ≥25% of frame height in close-ups. |

### 3.2 Captioning
- **Style LoRAs:** a **trigger token** (rare string, e.g. `chnA_style`) plus a **caption of the content only**: subject, action, setting, composition. Leave out style words ("ink", "flat vector", "watercolor"). BFL's Klein training guide and Scenario agree: if style is described in the caption, the model binds the style to those words instead of learning it implicitly. fal recommends trigger plus detailed captions for better prompt following. Note that BFL's guide says a trigger is optional with large datasets (50+).
- **Character LoRAs:** a trigger token (e.g. `chnA_mira`) plus a class word ("woman", "fox", "robot"). **Caption everything that should stay variable** (pose, clothing if variable, background, expression, lighting, camera). **Do not caption fixed identity traits** (face shape, eye colour, signature hair, markings), so the model absorbs them into the trigger.
- **Caption length:** one or two natural-language sentences for FLUX.2, Qwen and Z-Image (LLM/T5 text encoders). Tag lists suit SDXL only.
- **Auto-captioners:**
  - **Qwen2.5/3-VL** (Apache-2.0; self-hostable; best instruction following).
  - **Florence-2** (MIT, 0.23-0.77B; fast but terse).
  - **JoyCaption** (Llama-based; good at art and diffusion-prompt style captions).
  - **Claude or another frontier VLM via API**: best at following "describe content, never style; never describe these identity traits" instructions.

  Use an instructed VLM with a fixed system prompt, then **review every caption by hand** (30-40 images, about 20 minutes). Data shows no captioner clearly wins. Test on the actual dataset.

### 3.3 Synthetic bootstrapping (few hand-made references → 30-image set)
1. The artist makes **5-10 canonical references** per style and a **turnaround sheet** per character (front, 3/4, side, back, 3-4 expressions).
2. Expand them to 100-200 candidates with a reference-conditioned model. The studio must hold training rights to these outputs (see 5.2):
   - **Qwen-Image-Edit-2511** (Apache weights, run on fal).
   - **FLUX.2 [dev]/Klein edit** (check the NCL clause on training competitive models).
   - **Seedream 4.5 edit** (10 refs).
   - IP-Adapter or FLUX Redux (FLUX.1 [dev] family).
3. **Curate hard** down to 25-35. Reject off-model anatomy, style drift and repeated compositions. BFL's own Klein training example uses a synthetic dataset, so this is an accepted practice.
4. **Mix in real hand-made art**: keep at least 30-50% artist originals where possible, and always include all 5-10 seed references.
5. **Model-collapse risk.** Self-consuming loops lose diversity and increasingly memorise. Quality-only curation causes mode-dropping. Mixing real data reduces the effect but does not remove it.
   - Do not train v2 of a LoRA mainly on v1 outputs.
   - Curate for **diversity** (composition and subject coverage), not only for "best-looking".
   - Track a diversity metric (mean pairwise DINOv2 distance) across dataset versions.
6. **Provenance:** keep, per image, the seed refs, the generating model and endpoint, the prompt and the date. Some licences (Recraft, Hunyuan, BFL NCL) restrict training on outputs.

### 3.4 Do and don't
- Do: one concept per LoRA (one style, or one character). Do not multi-concept in v1.
- Do: train characters **in the channel style** (synthetic turnarounds rendered in that style), or as clean neutral renders if they must work across styles.
- Don't: train on screenshots of other IP, named-artist styles, or real people without a signed release.

---

## 4. Recommended hyperparameters (starting points)

| Base (trainer) | Rank / alpha | LR | Steps: style | Steps: character | Other |
|---|---|---|---|---|---|
| **Qwen-Image-2512** (fal v2 / ai-toolkit) | 16-32 / = rank | 1e-4 (style 5e-5 to 1e-4) | 1,500-2,500 | 2,000-3,000 | Batch 1-2, 1024 buckets, save every 250 steps [memory/community; no Qwen-specific primary guide found] |
| **FLUX.2 [dev]** (fal `flux-2-trainer`) | 16-32 | **8e-5 to 1e-4** (BFL: lower for style, higher for character) | **1,500-2,500** (BFL guide; example page: 1,200-1,800 for 10-20 images) | 1,500-3,000 | Some FLUX.2 guides suggest 4e-4. Treat as an upper bound. |
| **FLUX 3 / FLUX.2 Klein** | 16/16 (AWS sample); 32 for complex or abstract concepts; BFL example 64:32:32:16 per block for graphic/vector | 1e-4 (BFL example 9.5e-5) | 1,200-2,000 | 1,500-2,500 | |
| **Z-Image** | 16-32 | 1e-4 | 1,500-2,500 | 2,000-3,000 | Train on Base, or with the turbo adapter |
| **FLUX.1 [dev]** (fal fast) | 16 (fal fixed) | ~1e-4 (halve if "burnt") | ~1,000 (`is_style: true`) | 1,000-2,500 | |
| **Wan 2.2 A14B** (video) | 16-32 | 1e-4 to 2e-4 | 400-1,500 (fal default 400) | 1,000-2,000 | Style mostly lives in the low-noise expert. Clips of a few seconds at matching resolution, mixed with stills (1-frame). |

Notes:
- **Higher rank is not better.** It overfits sooner and trains much slower. Start at 16 and go to 32 only if the style lacks detail.
- **Pick checkpoints by eval** (section 6), not by the last step. Save every 250 steps.
- **Overfitting signs:**
  - Outputs reproduce training compositions or backgrounds.
  - Trigger-less prompts also turn stylised (leakage).
  - Prompt adherence drops (VQAScore falls as strength rises).
  - Colour burn or oversaturation, fried edges.
  - The character's outfit or background is "stuck".
  - Fixes: fewer steps, lower LR, more diverse data, better captions. FLUX.2 is reported to overfit when captions are sloppy.
- **Underfitting signs:** the style only appears at scale above 1.2, or identity is inconsistent across seeds.
- **Regularisation** (class images of generic "woman", etc.) is rarely needed with modern DiT LoRAs at these step counts. Add 1:1 regularisation only if a character LoRA bleeds into every person in the scene.

### Inference scale and stacking
- Single LoRA: sweep 0.6 / 0.8 / 1.0 / 1.2. The typical sweet spot is 0.8-1.0.
- **Style + character stacked:** start both at **0.6-0.8** (e.g. style 0.8, character 0.7) and sweep in a 3x3 grid. Naive stacking causes concept interference (documented in K-LoRA, CVPR 2025).
- Mitigations:
  1. Train the character on in-style images, so the style LoRA has less to fight.
  2. Decay the character scale over the early steps (diffusers supports scale schedules; not exposed on fal).
  3. If stacking stays poor, train a **combined LoRA** (character-in-style data, both triggers).
- fal Klein accepts up to 3 LoRAs at scale 0-4. FLUX.2, Qwen and Wan endpoints take a `loras: [{path, scale}]` list.

---

## 5. Dataset and output rights

### 5.1 Source licences for training data
| Source | Training permitted? | Evidence |
|---|---|---|
| Studio-owned or commissioned art with a training grant | **Yes** (best option) | Contract (below) |
| Public domain / CC0 | Yes | |
| CC-BY / CC-BY-SA | Probably yes, with attribution kept in the dataset manifest. CC says its licences work through copyright, that training may fall under exceptions, and that restrictive CC licences are "not an effective approach" to block training. **CC-NC/ND: avoid for commercial adapters.** | creativecommons.org/about/cc-vision/ai [primary] |
| **Getty Images** | **No**: machine-learning and generative training uses are prohibited without written consent and an extra fee (licence updated April 2026). Getty sells separate AI-training datasets. | gettyimages.com/eula [primary] |
| **Shutterstock** | **No** for standard buyer licences (secondary summary). Licensed training datasets are sold separately. | licenseorg.com; Shutterstock IR [secondary] |
| **Adobe Stock** | **Not established.** The Jan 2026 product terms excerpt did not mention training. Treat as no until confirmed. | adobe.com/go/stockterms |
| **Storyblocks** | Standard licence is silent in excerpts. A separate **data-licensing** product exists for ML use, so treat as no. | storyblocks.com [primary] |
| **Pexels** | **No**: the terms prohibit data mining and extraction "for machine learning purposes". | help.pexels.com [primary] |
| **Unsplash** | Free licence: bars compiling photos to replicate a similar or competing service. Unsplash+ reportedly bars AI/ML training. **Treat as no.** | unsplash.com/plus/license; licenseorg.com [mixed] |

**Commissioning artists: contract checklist** (no template found; have counsel draft):
1. Assignment of copyright, or an exclusive licence, covering the deliverables.
2. An **explicit grant to use the works and derivatives to train, fine-tune and evaluate ML models, including LoRAs**, and to use the resulting models and outputs commercially, in perpetuity and worldwide.
3. A warranty of originality: no third-party IP and no AI-generated inputs unless disclosed.
4. Moral-rights waiver or consent (EU/UK).
5. Credit terms, if any.
6. Confidentiality of the LoRA.
7. Optional: a royalty or retainer for re-training rounds.
8. No obligation to name the artist in prompts. Never prompt with a living artist's name.

### 5.2 Training on outputs of other models (synthetic bootstrapping)
| Provider | May outputs be used to train our own LoRA? | Evidence |
|---|---|---|
| **Recraft** | **No.** "Regardless of plan, assets generated with Recraft may not be used to train any AI models, systems, networks". Free-plan outputs are Recraft's property. **Do not use Recraft `style_id` outputs as LoRA data.** | recraft.ai docs [primary] |
| **OpenAI** (GPT Image) | Users own outputs, but may not "use Output to develop models that compete with OpenAI" (ToU published 1 Jan 2026). A private style LoRA for in-house production is arguably not competing, but this is **grey**. | openai.com/policies/terms-of-use [primary] |
| **Google** (Gemini API / Nano Banana) | Bars using the Services "to develop models that compete with the Services". No ownership claim on outputs. **Grey**, as with OpenAI. | ai.google.dev Gemini API Additional Terms (archived 2024-Oct 2025 versions) [primary] |
| **Midjourney** | ToS (27 May 2026) bars building competing products. No explicit output-training ban was found in the excerpts. Midjourney also trains on user content. **Grey; check the full text.** | docs.midjourney.com; conductatlas [secondary] |
| **BFL** | **FLUX [dev] NCL: outputs may not be used to train, fine-tune or distil a model competitive with FLUX [dev].** API terms: BFL may train on inputs and outputs (opt-out via legal@). BFL sells a "synthetic training data" licence. | bfl.ai legal [primary, via search] |
| Tencent Hunyuan | Reported bar on using outputs to improve other AI models | secondary |
| Apache/MIT models (Qwen-Image(-Edit), Wan, Z-Image, Klein 4B, Chroma) | **Yes**, with no output restrictions | |

**Practical rule:** bootstrap synthetic training data with **Apache-licensed models** (Qwen-Image-Edit-2511, Z-Image, FLUX.2 Klein 4B, Wan) run on fal's commercial endpoints, or Seedream after checking ByteDance's terms (not researched). Avoid Recraft entirely for training data. Treat OpenAI, Google and Midjourney as legal-review items. Enforceability is debated (Lemley et al., 2025, argue output restrictions may be weak because outputs are often uncopyrightable), but contract breach risk remains.

---

## 6. Evaluation protocol

### 6.1 Prompt suite (fixed, versioned, about 40 prompts)
- **Subjects (10):** person, group, animal, vehicle, building, object close-up, food, abstract concept, landscape, interior.
- **Settings (8):** city, nature, office, historical, sci-fi, night, rain, underwater or space.
- **Compositions (6):** wide establishing, medium two-shot, extreme close-up, top-down, low angle, 16:9 cinematic with negative space for titles.
- **Held-out concepts (8):** subjects **absent from training** (e.g. "a lighthouse", "a chess game"). These test generalisation against memorisation.
- **Stress (4):** text on image, a crowd, hands holding objects, motion blur.
- **Leakage (4):** the same prompts **without the trigger**. Expect the style to be absent.
- **Characters:** 10 extra prompts (poses, expressions, outfits, interacting with props, two-character scenes, with style LoRA stacked).

Run 2-4 seeds per prompt, fixed and recorded. Use scales {0.6, 0.8, 1.0, 1.2} and checkpoints every 250-500 steps (pick 2-3).

### 6.2 Automatic metrics
| Aspect | Metric | Notes |
|---|---|---|
| Style fidelity | **CSD** (Contrastive Style Descriptor, Somepalli et al. 2024): cosine to the reference-set centroid | Authors' heuristic: below 0.5 means the style is absent, above 0.8 means strongly present. A 2026 preprint shows raw CSD cosine is **not calibrated**, so compare **relative** scores (vs base model without the LoRA, and vs held-out real art). |
| Content / identity | **DINOv2** image similarity (identity to the character refs; use a face embedder such as ArcFace for human-like faces); CLIP-I | DINO captures content and structure. Expect it to stay **low** for style LoRAs on new subjects. High values mean memorisation. |
| Prompt adherence | **VQAScore** (CLIP-FlanT5 or newer VLM; GenAI-Bench pairwise accuracy 64.1 vs 50.8 for CLIPScore); CLIP-T only as a cheap sanity check | CLIP-T is bag-of-words and weak on composition |
| Memorisation | Max DINOv2 similarity to any training image (flag above ~0.9) | |
| Diversity | Mean pairwise DINOv2 / LPIPS distance across seeds | Falling diversity signals overfitting or collapse |
| Aesthetics | LAION aesthetic predictor v2 or similar | Coarse. Use only to catch regressions. |
| Leakage | CSD on no-trigger prompts vs the base model | Should match the base |

### 6.3 Vision-LLM judge and human A/B
- **Pairwise A/B** with a VLM judge (Claude or similar). Show the reference board plus two candidates, randomise the order, and ask for a per-axis verdict: style match, prompt adherence, character identity, artefacts. Run each pair in both orders to cancel position bias.
- **Calibrate** on about 50 human-labelled pairs first. Use the judge for scale and spot-check 10%.
- **Human gate:** the art director signs off a contact sheet of 24 images at the chosen checkpoint and scale before the LoRA enters the registry.
- **Video:** score the approved still and the resulting clip **separately**, on style and identity, to separate keyframe problems from i2v drift. Sample frames at 0, 25, 50, 75 and 100% and compute CSD/DINO against the still.

### 6.4 Acceptance criteria (proposed; tune after the first run)
- CSD to the reference centroid is at least 0.1 above the base model and within 0.05 of held-out real art.
- VQAScore is no more than 5% below the base model.
- No memorisation hits.
- The VLM judge prefers the candidate over the alternative method (e.g. Recraft `style_id` or a reference edit) in at least 65% of pairs.
- Clip frames keep CSD within 0.05 of the keyframe.

---

## 7. Cost of a first experiment (fal; USD)

Assumptions:
- One illustrated style (30 images) and one character (20 images).
- Synthetic expansion from artist seeds.
- Two training runs per LoRA (LR or steps variant).
- Eval: 40 prompts x 2 seeds x 3 scales x 2 checkpoints = 480 images per LoRA, plus a 3x3 stacking grid on 20 prompts (180 images).
- About 1 MP inference.

| Item | Qwen-Image-2512 (default) | FLUX.2 [dev] (challenger) | Notes |
|---|---|---|---|
| Synthetic candidates (150 x Qwen-Image-Edit or Seedream at ~$0.03-0.04) | $5-6 | (shared) | |
| Captioning (VLM API, ~80 images incl. retries) | ~$1-2 | (shared) | |
| Style LoRA, 2 runs x 2,000 steps | $3.80 | $25.60 (at $0.0064/step); up to $102 if $0.0255/step applies | |
| Character LoRA, 2 runs x 2,500 steps | $4.75 | $32.00 | |
| Eval images: 2 x 480 + 180 = 1,140 at 1 MP | ~$23-40 ($0.02-0.035/MP) | ~$14-25 (from $0.012/MP; LoRA surcharge unverified) | |
| VLM judge (~1,500 pairwise calls at ~$0.005-0.01) | ~$8-15 | ~$8-15 | |
| Metrics (CSD/DINOv2/VQAScore on a rented GPU or Modal, ~1 h) | ~$2-4 | (shared) | |
| i2v check: 8 clips Kling 3.0 Std 5 s audio off ($0.42) + 4 Hailuo 2.3 Fast ($0.19) | ~$4.10 | ~$4.10 | |
| **Subtotal** | **≈ $52-80** | **≈ $85-110** (to ~$185 at the high trainer price) | |
| Optional: Wan 2.2 i2v video LoRA (1,000 steps) + 10 LoRA clips 5 s ($0.50) | +$10 | | |

- **Single-base first experiment:** about **$60-90**.
- **Two-base bake-off with video LoRA test:** about **$130-180**.
- Staff time is the real cost: about 2-4 days of artist and operator time for the dataset, captions and review.

**Run-rate at volume** (500 stills per channel per month, 2 MP each, 25% rerolls, about 625 generations):
- Qwen LoRA: about $25-45.
- Klein LoRA: about $15.
- FLUX.2 [dev] LoRA: about $15-20+.
- FLUX.2 [pro] with no LoRA (for comparison): about $28.
- Nano Banana 2 reference edits: about $50.

---

## 8. Alternatives, and when a LoRA pays off

| Method | Cost per image | Consistency | Setup | Best when |
|---|---|---|---|---|
| Prompt recipe (style block in every prompt) on FLUX 3.1 / FLUX.2 [pro] / Seedream | $0.03-0.045 | Low-medium (drifts across subjects) | Minutes | Generic looks (photoreal, cinematic grade), low volume |
| **Recraft V4 `style_id`** (1-10 refs) | $0.035 raster / $0.05 vector | Medium-high for flat, vector and editorial | Minutes, ~$0.005 | Flat vector and editorial styles. **Outputs cannot be used to train models.** Proprietary, with lock-in. |
| Reference edits: Seedream 4.5 edit (10 refs), Nano Banana 2/Pro (14 refs), FLUX.2 [pro] edit, Qwen-Image-Edit, Kontext | $0.04-0.15 | Medium-high per shot. Drifts unless refs are attached every time. | None | Characters across fewer than ~50 shots; hard poses and compositing |
| IP-Adapter / FLUX Redux | $0.03-0.075 | Medium | None | Legacy FLUX.1 pipelines |
| Ideogram Character (1 ref) | $0.10-0.20 | Medium-high (faces) | None | Quick recurring human characters |
| Character sheet + reference edit | $0.04-0.08 | High for identity, medium for style | Make the sheet once | Recurring characters before committing to a LoRA |
| **Custom LoRA** | $0.012-0.035/MP | **Highest, cheapest per image, portable (Apache bases)** | $2-50 training + 1-3 days curation | Below |

**Decision rule:** train a LoRA for a style or character when **any** of the following holds:
1. **Volume:** at least about 200 images per month are expected for that style or character over at least 3 months. At that volume a LoRA ($0.012-0.035) beats reference edits ($0.04-0.15) by more than the one-off cost (about $10 compute plus about $500-1,500 of staff and artist time), and it removes per-shot reference handling.
2. **Consistency gap:** in the eval (section 6) the best no-training method misses acceptance (e.g. CSD or identity below threshold, or the VLM judge prefers the reference board in fewer than 65% of pairs).
3. **Proprietary need:** the look must be ownable and portable (not tied to Recraft or Midjourney terms), or must run on a self-hosted or Apache stack.
4. **Prompt economy:** reference edits force short prompts or multi-step pipelines that break automation.

Otherwise, start with Recraft `style_id` (flat styles) or Seedream/Nano Banana reference edits (characters). Use their best outputs only for **viewing**, never as LoRA training data from Recraft.

---

## 9. Video: does the style survive i2v?

- **Evidence:** no controlled public test was found. Indirect evidence:
  - The first frame is the main style carrier in i2v (Veo, Seedance and Kling tutorials).
  - Strong motion models pull flat or 2D art toward rendered or 3D looks.
  - Vendor FAQs recommend explicit negatives ("not photorealistic, flat 2D, no 3D shading").
  - Style drift between independent generations is structural.

  GENERATION_MODELS.md §4 has the per-model style notes.
- **Workflow:**
  1. Generate the keyframe with the style + character LoRA.
  2. Generate the **end frame** too (same LoRA, same seed family, small pose or camera change).
  3. Use **first-last-frame i2v**: Kling 3.0 Std/Pro, Kling O1 (requires both), Veo 3.1 first-last (verify), Pikaframes for 2-5 keyframes, Kling 4.0 with up to 8 middle keyframes (guide).

  This bounds drift far better than a first frame alone. Use low motion and camera-only prompts for flat styles.
- **Video LoRA (Wan 2.2 A14B):**
  - Train with `fal-ai/wan-22-trainer/i2v-a14b` (fal advises matching the trainer to the inference mode).
  - Use 10-40 stills and/or clips of a few seconds sharing the look. A mixed dataset is common; one anime i2v LoRA used 100+ images and 50+ clips.
  - Cost is $2-5 to train and $0.10/s at inference ($0.50 per 5 s clip). That is cheaper than Kling 3.0 Std per clip ($0.42 / 5 s) only when audio is off, and comparable in price. Its quality is generally below Kling and Veo.
  - Use it for (i) flat or illustrated styles where the closed models keep 3D-ifying, and (ii) B-roll volume.
  - **Wan is Apache-2.0, so video LoRAs are portable.**
- HunyuanVideo LoRAs (musubi-tuner): avoid because of the EU/UK/Korea territory exclusion.
- Kling "Elements", Seedance reference-to-video and Veo reference images (up to 3) are no-training alternatives for character identity in video.

---

## 10. Versioning and management

- **Registry** (a table in the style library or a small DB), one row per LoRA version:
  - `lora_id` (e.g. `chnA-style-ink`), `version` (semver), `type` (style / character / video).
  - **base model + exact version** (e.g. `Qwen-Image-2512`, `fal-ai/qwen-image-2512/lora`) and the trainer endpoint.
  - Trigger token(s), recommended scale, compatible LoRAs with stacking scales.
  - Dataset manifest hash (image list + captions + licences + provenance), hyperparameters, chosen checkpoint step.
  - Eval scores and the contact-sheet link, approver and date.
  - Licence notes (base licence, fal Commercial-use badge + date seen).
  - Storage URI: private bucket, with a signed URL for fal. Note that fal requires a fetchable URL, so use short-lived signed URLs, not public links.
  - Status (draft / approved / deprecated).
- **Trigger words:** unique, non-dictionary, namespaced per channel (`chnA_ink`, `chnA_mira`). Never reuse one across versions with different meaning.
- **Base-model pinning:** LoRAs are **not transferable** across base versions (Qwen-Image vs 2512, FLUX.2 [dev] vs Klein, Wan 2.1 vs 2.2). Pin the endpoint id in every job spec. Watch for fal silently upgrading an alias, and prefer versioned endpoint ids.
- **Re-training triggers:**
  1. The base model is deprecated, or a new base wins the bake-off by a clear eval margin.
  2. The provider changes the licence or badge.
  3. The dataset changes (new canonical character art).
  4. Drift is found in production QA.

  Because the dataset and captions are versioned, re-training on a new base costs about $2-30 plus an eval run (about $40), so budget roughly $50 per LoRA per migration.
- **Keep the raw dataset, not just the weights.** The dataset is the durable asset. Weights are base-specific and disposable.
- **Access control:** LoRAs are proprietary IP. Do not upload them to Civitai or public HF repos. Use private buckets.

---

## 11. Open risks and uncertainties

1. **FLUX licensing ambiguity.**
   - NCL v2.0's output clauses are disputed (§4(a) vs §2(d)), and v2.0 itself was not fetched.
   - It is unclear how fal's commercial badge interacts with LoRAs the studio trains on FLUX.2 [dev] and then serves on fal.
   - The FLUX 3 Klein $5M threshold comes from press coverage. If studio revenue (with affiliates) exceeds $5M, self-hosting Klein needs a paid licence; fal usage is presumably covered by fal's licence (verify).
2. **Trainer price conflicts:** FLUX.2 trainer ($0.0064 vs $0.008 vs $0.0255/step); Wan i2v trainer minimum ($0.50 vs $2). **Check the live pages.** fal.ai was unreachable from this session.
3. **Qwen-Image-specific hyperparameters** are community extrapolations, not vendor guidance.
4. **Output-training terms** of OpenAI, Google and Midjourney are grey for "non-competing" internal LoRAs. Recraft is a clear no. ByteDance (Seedream) terms were not researched.
5. **Stock licences:** Adobe Stock's AI-training position was not established. Unsplash's free licence is ambiguous. Default to no.
6. **Model collapse and homogenisation** if LoRA v2 is trained on v1 outputs. Keep human-made anchors.
7. **Copyright in outputs:** purely AI-generated images may have weak copyright protection (US). The LoRA and dataset are the protectable assets; the outputs may not be. Brand protection relies on trademarks and characters as designed by humans.
8. **i2v style survival** is unmeasured. Run the section 6.3 video eval before committing to a video LoRA.
9. **Endpoint churn:** fal adds and renames trainers often (`-v2` variants). Pin ids and re-verify quarterly.
10. **Third-party LoRAs** (Civitai/HF): do not mix them into proprietary stacks without the checks in GENERATION_MODELS.md §3.4.

---

## Sources (all seen 2026-12-12 via web search; direct fetch of fal.ai, bfl.ai and help.bfl.ai was blocked)

**BFL / FLUX licensing**
- https://help.bfl.ai/articles/9272590838-self-serve-dev-license-overview-pricing ($999/month, 100k images, $0.01 overage; article updated 19 Sep 2025)
- https://bfl.ai/licensing
- https://bfl.ai/pricing/licensing
- https://bfl.ai/open-weights
- https://bfl.ai/legal/non-commercial-license-terms (v2.0, 25 Nov 2025)
- https://bfl.ai/legal/self-hosted-commercial-license-terms
- https://bfl.ai/legal/flux-api-service-terms
- https://bfl.ai/terms-of-service
- https://huggingface.co/black-forest-labs/FLUX.2-dev
- https://huggingface.co/black-forest-labs/FLUX.2-klein-9B/discussions/24
- https://huggingface.co/black-forest-labs/FLUX.2-klein-4B
- https://huggingface.co/black-forest-labs/FLUX.1-Kontext-dev/discussions/6
- https://venturebeat.com/technology/black-forest-labs-opens-flux-3-image-klein-weights-with-free-commercial-use-limited-to-smaller-businesses
- https://magica.com/news/black-forest-labs-flux-3-image-klein-open-weights
- https://cryptobriefing.com/black-forest-labs-flux-3-image-klein/
- https://venturebeat.com/technology/black-forest-labs-launches-open-source-flux-2-klein-to-generate-ai-images-in
- https://vercel.com/ai-gateway/models/flux-2-klein-4b
- https://invideo.io/blog/open-source-image-models-licenses/ (Aug 2026)

**BFL training guidance**
- https://docs.bfl.ai/flux_2/flux2_klein_training
- https://docs.bfl.ai/flux_2/flux2_klein_training_example
- https://docs.aws.amazon.com/deadline-cloud/latest/developerguide/flux2-klein-lora.html

**Other base licences**
- https://huggingface.co/Qwen/Qwen-Image-Edit-2511
- https://huggingface.co/HiDream-ai/HiDream-I1-Full
- https://huggingface.co/lodestones/Chroma1-HD
- https://comfyui-wiki.com/en/models/chroma/chroma-1-hd
- https://huggingface.co/Alpha-VLLM/Lumina-Image-2.0/discussions/2
- https://huggingface.co/Alpha-VLLM/Lumina-Image-2.0/discussions/5
- https://stability.ai/license
- https://github.com/Wan-Video/Wan2.2
- https://docs.comfy.org/tutorials/video/wan/wan2_2
- https://huggingface.co/tencent/HunyuanVideo-1.5
- https://forum.comfy.org/t/hunyuan-license/974
- https://chatforest.com/reviews/hunyuanvideo-tencent-open-source-video-generation/
- https://huggingface.co/blog/kelseye/training-strategies-of-z-image-turbo
- https://qubrid.com/models/z-image-turbo-lora

**fal**
- https://fal.ai/docs/faq (Commercial use / Research only badges)
- https://fal.ai/flux-2 (FLUX.2 [pro]/[dev] outputs commercial via fal)
- https://fal.ai/learn/devs/how-to-fine-tune-flux-with-the-api (trainer prices: FLUX.1 $2/1k, FLUX.2 $6.40/1k, Kontext $2.50/1k, Klein $4.30/1k)
- https://fal.ai/learn/devs/how-to-fine-tune-wan-with-the-api (Wan i2v $0.005/step, t2v $0.004/step, default 400 steps)
- https://fal.ai/models/fal-ai/qwen-image-2512-trainer/playground ($0.0015/step)
- https://fal.ai/models/fal-ai/qwen-image-2512-trainer-v2 ($0.00095/step)
- https://fal.ai/models/fal-ai/z-image-trainer
- https://fal.ai/models/fal-ai/flux-2-trainer/llms.txt
- https://fal.ai/models/fal-ai/flux-2-klein-4b-base-trainer/llms.txt
- https://fal.ai/models/fal-ai/flux-2-klein-9b-base-trainer
- https://fal.ai/models/blackforestlabs/flux-3/klein/base/trainer/llms.txt
- https://fal.ai/models/fal-ai/wan-22-trainer/i2v-a14b
- https://fal.ai/models/fal-ai/wan-22-image-trainer
- https://fal.ai/models/fal-ai/flux-lora-fast-training/api
- https://blog.fal.ai/training-flux-style-lora-on-fal-ai

**Replicate / Civitai / GPU clouds**
- https://replicate.com/ostris/flux-dev-lora-trainer ($0.001528/s H100)
- https://replicate.com/docs/pricing
- https://replicate.com/qwen/qwen-image-lora-trainer
- https://education.civitai.com/using-civitai-the-on-site-lora-trainer
- https://developer.civitai.com/orchestration/recipes/training-flux1
- https://education.civitai.com/civitai-faq-known-bugs/
- https://www.runpod.io/pricing
- https://www.spheron.network/blog/fine-tune-flux2-wan-lora-cost-gpu-cloud-2026/
- https://www.spheron.network/blog/modal-gpu-pricing-2026-per-second-billing/
- https://civitai.com/articles/30315/
- https://github.com/kohya-ss/musubi-tuner/discussions/455
- https://www.runcomfy.com/trainer/ai-toolkit/wan-2-2-i2v-14b-lora-training

**Best practice**
- https://civitai.com/articles/7777
- https://help.scenario.com/en/articles/advanced-captioning
- https://andrewaltimit.github.io/Documentation/docs/ai-ml/lora-training.html
- https://apatero.com/blog/civitai-lora-training-2026-flux-2-datasets
- https://docsearch.algolia.com/mcp/docs/repo/fpgaminer/joycaption
- https://playground.roboflow.com/models/compare/florence-2-vs-qwen2-5-vl-7b-instruct
- https://arxiv.org/pdf/2502.18461 (K-LoRA)
- https://huggingface.co/docs/diffusers/tutorials/using_peft_for_inference
- https://docs.scenario.com/docs/composing-models-with-loras
- https://civitai.com/articles/10497

**Synthetic data / collapse**
- https://arxiv.org/html/2509.16499v3
- https://export.arxiv.org/pdf/2407.17493

**Output-training terms**
- https://www.recraft.ai/docs/trust-and-security/ownership
- https://www.recraft.ai/docs/plans-and-billing/commercial-rights-ownership-and-copyright
- https://openai.com/policies/terms-of-use/
- https://openai.com/policies/business-terms
- https://ai.google.dev/gemini-api/terms-archive/terms_10_07_25
- https://docs.midjourney.com/docs/terms-of-service
- https://conductatlas.com/platform/midjourney/midjourney-terms-of-service/prohibition-on-competitive-use-reverse-engineering-and-automated-access/
- https://law.stanford.edu/wp-content/uploads/2025/03/ssrn-5049562.pdf

**Dataset rights**
- https://www.gettyimages.com/eula
- https://www.gettyimages.in/license-info
- https://licenseorg.com/compare/adobe-stock-vs-shutterstock
- https://www.adobe.com/go/stockterms
- https://help.pexels.com/hc/de-de/articles/900005880463
- https://unsplash.com/plus/license
- https://help.unsplash.com/articles/2612332-what-do-you-mean-by-compiling-photos-to-replicate-a-similar-or-competing-service
- https://www.storyblocks.com/business-solutions/data-licensing
- https://creativecommons.org/about/cc-vision/ai/

**Evaluation**
- https://arxiv.org/pdf/2404.01292 (CSD)
- https://arxiv.org/pdf/2605.09030 (CSD calibration critique)
- https://arxiv.org/pdf/2412.04465 (UnZipLoRA)
- https://arxiv.org/pdf/2404.01291 (VQAScore)
- https://arxiv.org/abs/2406.13743 (GenAI-Bench)
- https://blog.ml.cmu.edu/2024/10/07/vqascore-evaluating-and-improving-vision-language-generative-models

**Video**
- https://discuss.huggingface.co/t/keeping-a-character-consistent-across-a-multi-episode-series-once-images-go-to-video-lora-reference-images-or-both/191085
- https://invideo.io/faq/how-do-you-stop-ai-from-drifting-into-photorealism-when/
- https://civitai.com/models/2222779/anime-style-wan-22-i2v
- https://developer.civitai.com/orchestration/recipes/training-wan
