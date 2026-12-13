# Generation models on fal.ai: practical guide for the style library

Researched: 2026-12-12. Scope: text-to-image (T2I), image editing and reference, LoRA training and inference, image-to-video (i2v), and compositing utilities on fal.ai (one `FAL_KEY`). Target budget: about $5 direct cost per 10-minute video, assuming about 40 stills and 4 hero i2v clips of 5 s each.

> **How this was verified (read first).** This session's network allowlist blocked direct fetches of fal.ai, docs.fal.ai, bfl.ai, huggingface.co and replicate.com. Every figure below therefore comes from web-search extracts of fal.ai model pages and fal "learn" guides, plus BFL, Hugging Face and Civitai pages. The search index reported those pages as anywhere from about 1 month to more than 2 years old, so the fal page dates differ. Prices marked **(model page)** were quoted from the endpoint's own fal page. Prices marked **(guide)** came from a fal learn article or a secondary page. **Before you hard-code a price, check it against the live endpoint page or fal's pricing API** (`fal.ai/docs/platform-apis/v1/models/pricing`). Style-fit ratings are editorial judgement, not vendor claims.

---

## 1. Summary table

### 1a. Text-to-image / edit: shortlist

| Model (fal endpoint id) | Price on fal | Best style families | Reference / edit support | Output commercial use |
|---|---|---|---|---|
| **FLUX.2 [pro]** `fal-ai/flux-2-pro` (+ `/edit`) | $0.03 first MP + $0.015 per extra input/output MP (1920x1080 = $0.045) (model page) | Photoreal editorial, cinematic stills, 3D/animated look, isometric | `/edit`: multi-reference editing | fal "commercial use" badge; BFL API terms. Verify |
| **FLUX.2 [dev]** `fal-ai/flux-2`, `fal-ai/flux-2/lora` | from $0.012/MP (guide) | Same as pro, cheaper; best **LoRA base** for custom styles | Custom LoRA URLs; trainer available | Outputs: model card says commercial OK; weights non-commercial. See section 3.4 |
| FLUX.2 [flex] / [max] | from $0.05/MP / $0.07/MP (guide) | Typography (flex), top quality (max) | Multi-ref | as pro |
| **FLUX 3 Image** `blackforestlabs/flux-3/text-to-image` | $0.041 (768), **$0.048 (1K)**, $0.07 (1.5K), $0.10 (2K), $0.607 (4K) per image (model page) | Photoreal, cinematic | Kontext-style editing under FLUX 3 | Verify badge |
| **FLUX 3.1 Image** `blackforestlabs/flux-3.1/text-to-image` | $0.03 (1K), $0.06 (2K), $0.28 (4K) per image (model page; appears newest) | Photoreal, cinematic: **cheapest frontier photoreal** | Verify | Verify |
| **FLUX 3 Klein** `blackforestlabs/flux-3/klein/text-to-image`, `.../klein/edit-image`, `.../klein/text-to-image/lora` | $0.008 (768), $0.009 (1K), $0.011 (1.5K), $0.014 (2K), $0.036 (4K); LoRA variant $0.012/MP (model page / guide) | Volume drafts, flat/vector-ish, stick figure, backgrounds. **Cheapest LoRA path** | Edit endpoint; LoRA (up to 3 LoRAs, scale 0-4); trainer $4.30/1k steps | BFL lists "FLUX Kommunity License" for weights; fal edit page shows "Commercial use" badge. Verify |
| FLUX.1 [schnell] `fal-ai/flux/schnell` | $0.003/MP (model page) | Throwaway drafts/thumbnails | None | Apache-2.0 weights (well known; not re-verified) |
| FLUX.1 [dev] `fal-ai/flux/dev`; LoRA `fal-ai/flux-lora` | $0.025/MP; LoRA $0.035/MP (guide / model page) | Legacy LoRA ecosystem (largest Civitai/HF pool) | LoRA URLs, img2img, fill, depth/canny control | See section 3.4 caveat |
| FLUX.1 Kontext [pro]/[max] (`fal-ai/flux-pro/kontext`, `/max`) | $0.04 / $0.08 per image (guide). One page shows $0.055/MP: **conflict** | Style-consistent edits, "same scene, new angle" | In-context reference edit; `fal-ai/flux-kontext-lora` $0.035/MP | Verify |
| **Recraft V4 / V4.1** `fal-ai/recraft/v4.1/text-to-vector`, `.../v4.1/pro/text-to-vector`; styles `recraft/v4/style/text-to-image` | Vector $0.08 (V4.1), Pro vector $0.30; style raster $0.035 with `style_id` (+$0.005 to create from images); style vector $0.05; style Pro $0.10 (model pages) | **Flat vector, editorial illustration, paper-cutout look, isometric, data-led backgrounds** | **Custom style from 1-10 reference images** (`recraft/v4/create-style`); **native SVG** | Verify badge |
| Recraft V3 `fal-ai/recraft/v3/text-to-image` | $0.04 raster / $0.08 vector style (model page) | Flat vector, illustration | Style presets; img2img | Verify |
| Recraft Vectorize `fal-ai/recraft/vectorize`, `recraft/vectorize/pro` | $0.01 / $0.04 per image (model page) | Raster to SVG for vector styles | n/a | Verify |
| **Ideogram 4.5 / 4.6** `ideogram/v4.5`, `ideogram/v4.6`, edit `ideogram/v4.5/edit` | 4.6: $0.008 (very low), $0.03 (low), $0.06 (med), $0.10 (high) at 2K or below. 4.5 edit: up to $0.22 high (model page) | **On-image text**, titles, infographic/financial, poster-style illustration | 4.5 edit: up to 4 ref images | Verify |
| Ideogram V3 `fal-ai/ideogram/v3`; Character `fal-ai/ideogram/character` | $0.03/0.06/0.09 (turbo/balanced/quality); Character $0.10/0.15/0.20 (model page) | Text rendering; **character consistency from one face ref** | Style ref, character ref; transparent BG variant | Verify |
| Ideogram Vector `ideogram/vector/text-to-vector` | High with refs $0.32/SVG (model page) | Vector | Refs | Verify |
| **Seedream 4.5** `fal-ai/bytedance/seedream/v4.5/text-to-image`, `/edit` | $0.04/image, up to 4MP; edit up to 10 refs (model page) | Photoreal, 3D/animated, anime, cinematic. Strong value at 2K-4K | **Multi-ref edit (10)**: good for character/style consistency | Verify |
| Seedream 5.0 Flash / Lite / Pro (`bytedance/seedream/v5/flash/text-to-image`, `bytedance/seedream/v5/pro/text-to-image`, `/pro/edit`, `/pro/layerize`) | Flash $0.027; Lite $0.035 (guide); Pro **tentative** $0.0675 up to 1536², $0.135 up to 2048² (model page: "final pricing not yet confirmed") | As 4.5, higher quality; Layerize for compositing | Edit, layer split | Verify |
| **Nano Banana 2** `fal-ai/nano-banana-2` (+ `/edit`) | $0.08 @1K; 0.5K x0.75, 2K x1.5, 4K x2; web search +$0.015 (model page) | Editing workhorse: consistency, relighting, compositing, text | Multi-ref edit, conversational edits | Google terms via fal; verify |
| Nano Banana Pro `fal-ai/nano-banana-pro` (+ `/edit`, up to 14 refs) | $0.15 @1K; 4K x2 (model page) | Hard edits, infographics with correct text | Up to 14 refs | as above |
| **GPT Image 2** `openai/gpt-image-2` | 1024²: low $0.006, med $0.053, **high $0.211** (default high!); 4K high $0.401 (model page) | Diagrams, text-heavy, stick-figure/cartoon, instruction-following | Edit | Customer owns output per OpenAI terms (secondary source) |
| GPT Image 1.5 `fal-ai/gpt-image-1.5` (+ `/edit`) | low $0.009, med $0.034, high $0.133 @1024² (model page) | as above | Edit | as above |
| **Qwen-Image** `fal-ai/qwen-image`; 2512 LoRA `fal-ai/qwen-image-2512/lora`; edit LoRA `fal-ai/qwen-image-edit-2511/lora` | $0.02/MP base; LoRA endpoints $0.035/MP (one guide says 2512 is $0.02/MP: **conflict**) | Text rendering (incl. CJK), illustration, anime; open weights + LoRA | LoRA URLs; edit variants with LoRA | Apache-2.0 weights (well known; not re-verified here) |
| FLUX 1.1 [pro] ultra `fal-ai/flux-pro/v1.1-ultra` | $0.06/image (model page) | Legacy photoreal 4MP | Image prompt | Verify |
| Imagen 4 (fast/standard/ultra) | **Price not found**. Was ~$0.02/$0.04/$0.06 when last seen, from memory and **unverified** | Photoreal | Limited | Google terms |
| HiDream I1, Hunyuan Image 3 (`fal-ai/hunyuan-image/v3/text-to-image`) | Not found in this pass | Niche; skip unless tested | n/a | HiDream MIT (memory, unverified) |
| Krea 2, Z-Image Turbo (trainers exist on fal) | Inference price not found | Photoreal "non-AI look" (Krea), cheap LoRA base (Z-Image) | LoRA trainers (see section 3) | Verify |

### 1b. Image-to-video: shortlist

| Model (fal endpoint id) | Price | Durations / res | Start + end frame | Best for |
|---|---|---|---|---|
| **Kling 2.5 Turbo Pro** `fal-ai/kling-video/v2.5-turbo/pro/image-to-video` | **$0.35 / 5 s** (+$0.07/s) (model page) | 5/10 s, 1080p | Tail image (verify) | **Default value hero clip**, photoreal and 3D |
| Kling 2.5 Turbo Std `.../v2.5-turbo/standard/image-to-video` | cheaper than Pro (not captured) | 720p | verify | Budget |
| **Kling 3.0 Standard** `fal-ai/kling-video/v3/standard/image-to-video` | $0.084/s audio off ($0.42/5 s); $0.126/s audio on (model page) | 3-15 s | Yes | Quality/value; illustrated styles hold well |
| Kling 3.0 Pro `.../v3/pro/image-to-video` | $0.112/s audio off, $0.168 on (guide) | 3-15 s | Yes | Premium hero |
| Kling 3.0 4K `.../v3/4k/image-to-video` | $0.42/s ($2.10/5 s) (model page) | 4K, 3-15 s | Yes | Too expensive for budget |
| Kling O1 `fal-ai/kling-video/o1/image-to-video` | $0.112/s ($0.56/5 s) (model page) | 5/10 s | **Requires** first + last | Morph/transition shots |
| Kling 4.0 `kling/v4/image-to-video` (id per guide) | ~$0.157/s 720p, ~$0.235/s 1080p (guide, Oct-Nov 2026) | verify | First/last + up to 8 middle keyframes | Premium |
| **Veo 3.1 Fast** `fal-ai/veo3.1/fast/image-to-video` | **$0.10/s no audio** ($0.50/5 s; check min duration), $0.15/s with audio; 4K $0.30-0.35/s (model/hub page) | 4/6/8 s (memory, verify), 720p/1080p | First+last ("first-last-frame" endpoint, verify) | Photoreal documentary realism |
| Veo 3.1 standard `fal-ai/veo3.1/image-to-video` | $0.20/s no audio, $0.40/s with audio | as above | | Premium photoreal |
| Veo 3.1 Lite | $0.03/s 720p no audio (guide). i2v availability unverified | 720p | | Watch: could be cheapest quality option |
| **Hailuo 2.3 Fast Std** `fal-ai/minimax/hailuo-2.3-fast/standard/image-to-video` | **$0.19 / 6 s** 768p; $0.32 / 10 s (model page) | 6/10 s, 768p | No (verify) | **Cheapest decent hero**, stylised/anime good |
| Hailuo 2.3 Std / Pro | $0.28 / 6 s (Std); Pro higher | 768p / 1080p | | Motion-heavy |
| Hailuo 02 Std / Pro | $0.045/s 768p; Pro $0.08/s 1080p (model page) | 6/10 s | End frame on 02 (memory, verify) | Legacy |
| Seedance 2.0 Fast `bytedance/seedance-2.0/fast/image-to-video` | $0.2419/s 720p (guide), about $1.21/5 s | | Reference-to-video variant | Over budget for 4 clips |
| Seedance 2.5 (`bytedance/seedance-2.5/...`, US / Flash) | newer; price not captured | | ref-to-video | Verify |
| Seedance 1.0 Pro | ~$0.62 / 5 s 1080p (guide) | | | |
| **Wan 2.2 A14B Turbo** `fal-ai/wan/v2.2-a14b/image-to-video/turbo` | **$0.05 (480p) / $0.075 (580p) / $0.10 (720p) per video** (model page) | ~5 s, 16 fps | No | Ultra-cheap B-roll motion, subtle parallax |
| Wan 2.2 A14B LoRA `.../image-to-video/lora` | $0.10/s | | | **Custom style LoRA in video** |
| Wan 2.7 `fal-ai/wan/v2.7/image-to-video` | $0.10/s 720p, $0.15/s 1080p (model page) | | verify | |
| Wan 3.0 | $0.05/0.10/0.20 per s (480/720/1080) (fal blog; unverified on model page) | | | |
| **LTX-2.3 Fast** `fal-ai/ltx-2.3/image-to-video/fast` | **$0.04/s 1080p** ($0.20/5 s) (model page) | up to 4K | verify | Cheap 1080p; open weights |
| LTX-2.3 (Pro) `fal-ai/ltx-2.3/image-to-video` | $0.06-0.08/s 1080p (conflict on page) | | | |
| LTX-2.5 Pro `lightricks/ltx-2.5/image-to-video/pro` | $0.12/s 720p, $0.17/s 1080p | | | |
| Luma Ray 3.2 `luma/agent/ray/v3.2/image-to-video` | 5 s: $0.15 (540p) / $0.30 (720p) / $1.20 (1080p) (model page) | 5 s only for i2v | verify | |
| Luma Ray 2 Flash `fal-ai/luma-dream-machine/ray-2-flash/image-to-video` | $0.20 / 5 s (older page) | | | |
| Pika 2.2 Pikaframes `fal-ai/pika/v2.2/pikaframes` | $0.04/s 720p, $0.06/s 1080p, min 5 s (model page) | | **2-5 keyframes** | Keyframed illustrated transitions |
| Pika Scenes 2.2 `fal-ai/pika/v2.2/pikascenes` | $0.20 (720p) / $0.45 (1080p) per 5 s | | multi-image | |
| FLUX 3 i2v `blackforestlabs/flux-3/image-to-video` | exists; price not captured | | | Verify |

### 1c. Recommended default stack (detail in section 6)

| Style family | Stills model (default → upgrade) | Consistency method | i2v hero |
|---|---|---|---|
| Photoreal editorial/documentary | FLUX 3.1 (1K $0.03) → FLUX.2 [pro] / Seedream 4.5 | Nano Banana 2 edit or Seedream edit with reference set | Kling 2.5 Turbo Pro / Veo 3.1 Fast |
| Cinematic documentary stills | FLUX.2 [pro] 16:9 ($0.045) → FLUX 3 | FLUX.2 dev LoRA (grade/look) | Veo 3.1 Fast / Kling 3.0 Std |
| Editorial ink illustration | FLUX.2 [dev] + trained style LoRA ($0.012/MP) or Recraft V4 style | Trained LoRA / Recraft `style_id` | Kling 3.0 Std / Hailuo 2.3 Fast |
| Flat vector | Recraft V4 style ($0.035) or V4.1 vector ($0.08 SVG) | Recraft `style_id` | LTX-2.3 Fast / Wan 2.2 Turbo (gentle) |
| Stick figure / hand-drawn cartoon | FLUX 3 Klein + LoRA ($0.012/MP) or GPT Image 1.5 low/med | Klein LoRA | Hailuo 2.3 Fast / Pikaframes |
| Paper cutout / collage | Recraft V4 style or FLUX.2 dev LoRA | `style_id` / LoRA; Bria RMBG for cut-outs | Wan 2.2 Turbo + compositor parallax |
| Isometric miniature worlds | FLUX.2 [pro] or Seedream 4.5 | Seedream multi-ref edit | Kling 2.5 Turbo Pro (orbit) |
| Stylised 3D / animated-film | Seedream 4.5 → FLUX.2 [pro] | Seedream edit (10 refs) / Ideogram Character | Kling 3.0 Std / Hailuo 2.3 |
| Anime-inspired | Seedream 4.5 or Qwen-Image + LoRA | LoRA (Qwen / FLUX.2 dev) | Hailuo 2.3 Fast |
| Data-led financial backgrounds | Ideogram 4.6 low ($0.03) / Recraft V4 vector | Recraft `style_id` | None (animate in compositor) |

**Typical per-video cost: about $3.00-$4.50** (see section 6).

---

## 2. Text-to-image models: detail

### FLUX family (Black Forest Labs)
- **FLUX 3 / 3.1 Image.** FLUX 3 is BFL's newest family on fal, alongside FLUX 3 Klein and an image-to-video endpoint. FLUX 3.1 is priced *below* FLUX 3 ($0.03 vs $0.048 at 1K) and looks like the current default. Pricing is flat per resolution tier, and aspect ratio does not change it. Neither is a LoRA target; for custom styles use Klein or FLUX.2 [dev].
- **FLUX 3 Klein** is the cheap, fast tier: $0.009 per 1K image for generation or editing. The LoRA endpoint is $0.012/MP and takes up to 3 LoRAs (scale 0-4). The trainer costs $4.30 per 1,000 steps. It fits high-volume simple styles (stick figure, flat, backgrounds) where a style LoRA does the work.
- **FLUX.2** comes in [dev] (open weights; LoRA), [pro], [flex] and [max]. Prices start at $0.012, $0.03, $0.05 and $0.07 per MP. [pro] billing is tiered: $0.03 for the first output MP, plus $0.015 for each extra input or output MP, rounded up. Reference images on `/edit` therefore add cost. The 2023-25 strengths still apply: excellent photoreal, good typography (flex), and multi-reference editing.
- **FLUX.1** ([schnell] $0.003/MP, [dev] $0.025/MP, LoRA $0.035/MP, Kontext [pro] $0.04, [max] $0.08, [pro] Fill $0.05/MP, 1.1 ultra $0.06). This is legacy, but it still has the largest third-party LoRA pool and the ControlNet, depth and fill endpoints (`fal-ai/flux-general` $0.075/MP, `fal-ai/flux-lora-fill`, `fal-ai/flux-control-lora-depth` $0.04/MP).

### Recraft (vector and illustration specialist)
- **V4 / V4.1** have native **SVG output** (`text-to-vector`). The **custom styles** system matters most here: `recraft/v4/create-style` takes 1-10 reference images and returns a `style_id`. Generation with that id costs $0.035 (raster), $0.05 (vector) or $0.10 (Pro). Passing images inline instead of a `style_id` adds $0.005. The create-style call's own price was not captured.
- **Best fit:** flat vector, editorial illustration, paper-cutout and collage looks, isometric icons, and chart/finance backgrounds. A `style_id` per library style is the cheapest route to brand consistency without training.
- Raster to SVG: `fal-ai/recraft/vectorize` costs $0.01, or $0.04 for the pro version.

### Ideogram (text rendering)
- **4.6** is the cheapest good on-image text: $0.03 at low and $0.10 at high, both at 2K or below. A "very low" tier costs $0.008. Use it for title cards, labelled diagrams, and financial backgrounds that need legible numbers.
- **V3 Character** (`fal-ai/ideogram/character`, $0.10-0.20) keeps one character consistent from a single reference image. Ideogram also offers transparent-background generation (`fal-ai/ideogram/v3/generate-transparent`) and custom-model training (`fal-ai/ideogram/custom-models`). Training price was not captured.

### Seedream (ByteDance)
- **4.5**: $0.04 flat per image up to 4MP, which makes it the best price per pixel for 4K plates. `/edit` takes **up to 10 reference images**, so one call can carry a character sheet plus a style plate.
- **5.0**: Flash $0.027, Lite $0.035, and Pro at a tentative $0.0675 (≤1536²) or $0.135 (≤2048²). `pro/layerize` splits an image into layers, which could help parallax compositing. Test it.

### Google (Nano Banana / Gemini image, Imagen)
- **Nano Banana 2** (`fal-ai/nano-banana-2`, `/edit`) costs $0.08 at 1K. The alias `fal-ai/gemini-3.1-flash-image-preview/edit` also exists. **Nano Banana Pro** costs $0.15 and takes up to 14 refs; the `gemini-3-pro-image-preview/edit` alias is documented with only 2 refs. Both are the best "edit this exact image" tools: put the same character in a new pose, relight, remove clutter, add correct text. They cost too much to be the bulk generator.
- **Imagen 4**: fal lists it, but no price was found in this pass. Verify.

### OpenAI
- **GPT Image 2** defaults to `quality: high` at $0.211 per 1024² image. **Always set quality explicitly.** Low ($0.006) and medium ($0.053) are good for stick-figure, whiteboard and diagram styles where instruction-following beats texture. GPT Image 1.5 costs $0.009, $0.034 or $0.133. One fal blog says token charges may be added on top. Verify on the invoice.

### Qwen-Image (Alibaba, open weights)
- Base costs $0.02/MP. The LoRA endpoints (`qwen-image-2512/lora`, `qwen-image-edit-2509-lora`, `qwen-image-edit-plus-lora`, `qwen-image-edit-2511/lora`) cost $0.035/MP. It renders text well and suits illustration and anime LoRAs. Weights are Apache-2.0 (well known; not re-verified today), so it is the cleanest licence story for **self-trained** LoRAs.

### Not researched or not found
HiDream I1, Hunyuan Image 3, Krea 2 inference, Z-Image inference prices. All have fal presence (trainers exist for Krea 2 and Z-Image), but they were not priced in this pass.

---

## 3. Consistency tools

### 3.1 LoRA inference: endpoints that accept custom LoRA URLs
| Base | Endpoint(s) | Price |
|---|---|---|
| FLUX 3 Klein | `blackforestlabs/flux-3/klein/text-to-image/lora` | $0.012/MP (guide), up to 3 LoRAs, scale 0-4 |
| FLUX.2 [dev] | `fal-ai/flux-2/lora`, plus `fal-ai/flux-2-lora-gallery/*` presets | from $0.012/MP (verify LoRA surcharge) |
| FLUX.1 [dev] | `fal-ai/flux-lora`, `/image-to-image`, `fal-ai/flux-lora-fill`, `fal-ai/flux-general` (ControlNet+LoRA), `fal-ai/flux-lora-depth` | $0.035/MP; general $0.075/MP |
| FLUX.1 Krea [dev] | `fal-ai/flux-krea-lora`, `/inpainting` | ~$0.035/MP (verify) |
| FLUX.1 Kontext [dev] | `fal-ai/flux-kontext-lora`, `/inpaint` | $0.035/MP |
| Qwen-Image | `fal-ai/qwen-image-2512/lora`, edit LoRA variants | $0.035/MP |
| Wan 2.2 (video) | `fal-ai/wan/v2.2-a14b/image-to-video/lora`, `/text-to-video/lora` | $0.10/s |

LoRAs are passed as a list of `{path: <URL to .safetensors>, scale}`. The URL must be publicly fetchable (a fal storage URL from a trainer, HF `resolve/` URL, or your own bucket).

### 3.2 LoRA training on fal
| Trainer | Price | Data |
|---|---|---|
| `fal-ai/flux-lora-fast-training` (FLUX.1 dev) | **$2 per run** (~1,000 steps; scales with steps) | Zip of images; minimum count not stated (community practice 10-20; verify) |
| `fal-ai/flux-lora-portrait-trainer` | not captured | Portraits |
| `fal-ai/flux-2-trainer` (FLUX.2 dev) | $0.008/step → **$6.40 / 1,000 steps** | **9-50 curated images** |
| `fal-ai/flux-2-trainer/edit` | $0.009/step | 15-50 before/after pairs |
| FLUX 3 Klein LoRA trainer | $0.0043/step (min 100) → **$4.30 / 1,000** | Zip of PNG/JPG/WebP; min count not stated |
| FLUX 3 Klein Edit trainer | $0.002/step x multiplier (x2.11 for 1 ref … x23.44 for 10) | pairs |
| `fal-ai/qwen-image-edit-2509-trainer` | $4.00 / 1,000 steps (min $0.40) | pairs |
| `fal-ai/wan-22-image-trainer` | $0.0045/step | images |
| `fal-ai/wan-22-trainer/t2v-a14b` | $0.004/step | images and/or video |
| `fal-ai/krea-2-trainer` | $0.003/step | images |
| `fal-ai/z-image-trainer` | $2.26 / 1,000 steps | images |
| Ideogram custom models `fal-ai/ideogram/custom-models` | not captured | |

A plain Qwen-Image (T2I) trainer was not found in this pass. Verify.

**Practical recommendation:** for each illustrated library style, train one style LoRA on FLUX 3 Klein ($4.30, cheapest inference) or FLUX.2 [dev] ($6.40, higher fidelity), using 20-40 curated, rights-cleared images. That is a one-off cost, not a per-video cost.

### 3.3 Reference-based consistency without training
- **Recraft V4 `style_id`** from 1-10 images: best for flat, vector and illustration styles.
- **Seedream 4.5 / 5.0 edit** (up to 10 refs), **Nano Banana 2/Pro edit** (Pro up to 14 refs), **FLUX.2 [pro]/[max] edit** (multi-ref): pass a character sheet and a style plate, then describe the new scene.
- **FLUX.1 Kontext [pro]/[max]** and the FLUX 3 Kontext editing: same-scene variations, angle and time-of-day changes.
- **Ideogram V3 Character**: single-reference character identity.
- **Ideogram 4.5 edit**: up to 4 refs.
- A classic IP-Adapter endpoint was not specifically searched. The reference-edit models above have largely replaced it.
- **Video:** Kling 3.0 "Elements" (reference subjects, higher per-second rate), Seedance 2.0/2.5 `reference-to-video`, Pika Scenes, and Wan 2.2 LoRA.

### 3.4 Licence caveats
- **FLUX.1 [dev] weights** are under the *FLUX [dev] Non-Commercial License*, currently **v2.0, updated 25 Nov 2025** (bfl.ai/legal/non-commercial-license-terms). Older v1.x text expressly let you use **outputs** for any purpose, including commercial. One HF discussion reported a later revision that seemed to extend restrictions to outputs; BFL said it reverted the affected sections. **The v2.0 output clause was not verified here.**
- **FLUX.2 [dev] and Klein** are under the FLUX Non-Commercial licence family. The FLUX.2-dev model card says outputs may be used commercially, but an HF thread on Klein-9B argues that Section 4(a) contradicts this. BFL lists Klein under a "FLUX Kommunity License".
- **Why this matters less on fal:** you are not hosting the weights. fal runs them under its own arrangement with BFL and shows a per-model **"Commercial use" badge**; "Research only" models are restricted. fal's docs say most models are commercially usable, and partner and third-party models "may be subject to additional terms". **Rule: only call endpoints whose fal page shows the Commercial-use badge, and record the badge and the date in the style library.** The fal ToS was last updated 8 Sep 2026 (per search). Also note fal's statement that outputs may not be unique across users.
- **Third-party LoRAs (Civitai / Hugging Face)** carry two layers of rights: the base model's licence and the LoRA author's terms. To treat a LoRA as "commercially eligible", all of the following should hold:
  1. Civitai permission icons/tooltips allow **"Sell generated images"** (the image toggle), not just "use on Civitai generator". "Sell this model / merges" is a different toggle and irrelevant for outputs.
  2. Civitai says that, outside OpenRAIL-based models, the permission toggles are only *good-faith signals*, not a generated licence addendum. Prefer LoRAs with an explicit licence file (Apache-2.0, MIT, CC-BY, OpenRAIL-M with the commercial use clause).
  3. The HF and Civitai terms must not conflict. They sometimes differ for the same LoRA.
  4. The LoRA must not replicate a named living artist, trademarked characters (anime IP!), or real people.
  5. The training-data provenance must be plausible.
  6. Archive the licence page (screenshot plus URL plus date) in the style library.
  Safer default: **train our own LoRAs** on licensed or owned images.

---

## 4. Image-to-video: detail and style fit

- **Photoreal and cinematic.** Veo 3.1 Fast ($0.10/s without audio) and Kling 2.5 Turbo Pro ($0.07/s) give the most natural documentary motion per dollar. Kling 3.0 Std ($0.084/s, audio off) adds 3-15 s duration and start/end frames. Turn **audio off**: the studio scores audio separately and audio-on roughly costs 1.5x.
- **Illustrated, flat, ink and paper.** Strong motion models tend to "3D-ify" or warp flat art. Prefer gentle camera moves with a low motion prompt. Kling 3.0 Std/Pro with start and end frames both set to near-identical stills holds the style. LTX-2.3 Fast ($0.04/s) and Wan 2.2 Turbo (≤$0.10/clip) work for subtle parallax. Pika Pikaframes ($0.04/s, 2-5 keyframes) suits deliberate illustrated transitions. Often the **best and cheapest** answer is a 2.5D parallax in the compositor (depth map plus BG removal, see section 5), with no i2v spend at all.
- **Stylised 3D and anime.** Hailuo 2.3 (Fast Std $0.19/6 s) and Kling handle character motion well. Seedance 2.x is strong but about $1.2+ per 5 s.
- **Camera control.** Kling, Veo and Hailuo take camera instructions in the prompt. Kling O1 and Pikaframes take keyframes. Kling 4.0 is reported to accept first, last and up to 8 middle keyframes. Kling Motion Control is a motion-transfer endpoint. Dedicated camera-path parameters were not verified on these endpoints.
- **Watch list:** Veo 3.1 Lite ($0.03/s, 720p) and Wan 3.0 ($0.05-0.20/s) could undercut everything if their i2v quality holds.

---

## 5. Compositing utilities on fal

| Task | Endpoint | Price |
|---|---|---|
| Background removal | `fal-ai/bria/background/remove` (RMBG 2.0) | $0.018/image (prompt-guided $0.03) |
| | Bria RMBG 3.0 | $0.018/image |
| | `fal-ai/birefnet/v2` | per compute-second (page shows $0 placeholder; verify, typically < $0.01) |
| | `fal-ai/imageutils/rembg` | $0.000575 per compute-second |
| | Rembg Enhance / Ideogram remove-BG | $0.006 / $0.01 per image (guide) |
| | Ideogram V3 transparent generation | $0.03-0.09 (generates with alpha directly) |
| Video BG removal | `bria/video/background-removal/v3` | $0.05/s (one guide: $0.14/s; conflict) |
| BG replace | `fal-ai/bria/background/replace` | $0.04 (model page) |
| Depth | `fal-ai/marigold-v2` | $0.03/image |
| | `fal-ai/imageutils/depth` (MiDaS) | compute-second (placeholder price) |
| | Depth Anything V2 | **no fal page found**. Verify, or use MiDaS/Marigold |
| Segmentation | `fal-ai/sam-3/image` | **$0.005/request**, commercial use (model page) |
| | `fal-ai/sam-3-1/image` | $0.05/request; RLE variant $0.01 |
| | `fal-ai/imageutils/sam` (older SAM) | compute-second |
| Upscale | `fal-ai/seedvr/upscale/image` (SeedVR2) | ~$0.001-0.0025/MP (**conflict**). Cheapest quality option |
| | `fal-ai/esrgan` | $0.00111 per compute-second |
| | `fal-ai/clarity-upscaler` | $0.03/MP |
| | `topaz/upscale/image/precision` | $0.08 for ≤24MP output |
| | `fal-ai/seedvr/upscale/video` | $0.001/MP of video |
| Inpaint / outpaint | `fal-ai/flux-pro/v1/fill` | $0.05/MP |
| | `fal-ai/flux-lora-fill`, `fal-ai/flux-general/inpainting`, `fal-ai/flux-krea-lora/inpainting`, `fal-ai/flux-kontext-lora/inpaint` | ~$0.035-0.075/MP |
| | Nano Banana 2 edit / Seedream edit (prompted edits) | $0.08 / $0.04 |
| | Seedream 5.0 Pro **layerize** (image to layers) | verify |
| Vectorize | `fal-ai/recraft/vectorize` / `recraft/vectorize/pro` | $0.01 / $0.04 |

---

## 6. Recommended default stack and cost model

Assumptions per video: 40 final stills at about 16:9 1080p (≈2 MP), a 25% reroll rate (50 generations), 10 stills needing cut-outs, 4 hero i2v clips of 5 s, audio off, and upscaling for all 40 stills.

### Scenario A: mixed photoreal plus illustrated (default)
| Item | Model | Unit | Qty | Cost |
|---|---|---|---|---|
| Stills (photoreal/cinematic half) | FLUX.2 [pro] 1920x1080 | $0.045 | 25 | $1.13 |
| Stills (illustrated half) | FLUX 3 Klein LoRA @2MP or Recraft V4 style | ~$0.024-0.035 | 25 | ~$0.75 |
| Consistency edits | Seedream 4.5 edit | $0.04 | 5 | $0.20 |
| Cut-outs | Bria RMBG | $0.018 | 10 | $0.18 |
| Depth for parallax | Marigold v2 | $0.03 | 5 | $0.15 |
| Upscale to 4K | SeedVR2 | ~$0.01 | 40 | ~$0.40 |
| Hero clips | Kling 2.5 Turbo Pro 5 s | $0.35 | 4 | $1.40 |
| **Total** | | | | **≈ $4.20** |

### Scenario B: lean (illustrated-heavy)
Use Klein LoRA for all stills (50 x ~$0.024 = $1.20). Make 2 clips on Hailuo 2.3 Fast (2 x $0.19) and 2 on LTX-2.3 Fast (2 x $0.20), $0.78 in total. Utilities cost about $0.50. **Total ≈ $2.50.**

### Scenario C: premium photoreal
Use FLUX 3 at 2K for stills (50 x $0.10 = $5.00). That alone breaks budget. Instead, use **FLUX 3.1 at 1K plus upscale** (50 x $0.03 = $1.50, upscale $0.40) and 4 x Veo 3.1 Fast 5 s without audio ($2.00, or $2.40 if the minimum is 6 s). Add about $0.40 for edits and cut-outs. **Total ≈ $4.30-4.70.**

**Guardrails for the pipeline:**
1. Generate at about 1-2 MP and upscale with SeedVR2, rather than generating at 4K.
2. Set `quality` explicitly on GPT Image.
3. Set audio off on Kling and Veo.
4. Count reference-image MPs on FLUX.2 [pro] edit.
5. Cap Nano Banana Pro, Seedance and Kling 4K usage with per-video budget checks.
6. Read live prices via fal's pricing API at startup.

One-off (not per video): one style LoRA per illustrated style, about $4-7 each (Klein or FLUX.2 dev trainer); Recraft `style_id` creation about $0.005 plus a create call.

### Per-style detail
| Style | Default stills | Alternative | Notes |
|---|---|---|---|
| Photoreal editorial/documentary | FLUX 3.1 (1K) / FLUX.2 [pro] | Seedream 4.5, Nano Banana 2 for edits | Avoid real identifiable people; use edits for continuity |
| Cinematic doc stills | FLUX.2 [pro] 16:9 | FLUX 3; FLUX.2 dev + grade LoRA | Kling 3.0 / Veo for heroes |
| Editorial ink illustration | FLUX.2 [dev] or Klein + own ink LoRA | Recraft V4 style_id | Train on licensed ink samples |
| Flat vector | Recraft V4 style / V4.1 SVG | Klein LoRA | SVG lets the compositor animate natively |
| Stick figure / hand-drawn | Klein + LoRA | GPT Image 1.5/2 low-med; Ideogram 4.6 low | Animate in compositor; i2v rarely needed |
| Paper cutout / collage | Recraft V4 style | FLUX.2 dev LoRA; Ideogram transparent elements | Generate elements separately, cut out with Bria, layer in compositor |
| Isometric miniature | FLUX.2 [pro] / Seedream 4.5 | Recraft (isometric vector) | Kling orbit move |
| Stylised 3D / animated film | Seedream 4.5 | FLUX.2 [pro]; Ideogram Character for a recurring character | Avoid named studio styles in prompts (trademark/likeness) |
| Anime-inspired | Seedream 4.5 / Qwen-Image + own LoRA | Hailuo for motion | Avoid third-party anime IP LoRAs |
| Data-led financial backgrounds | Ideogram 4.6 low / Recraft V4 vector | Klein | Render real numbers/charts in code; AI only for texture/background |

---

## 7. Uncertain / verify list

1. **All prices**: none were read live (fal.ai was blocked by this session's network policy). Search-indexed page ages ranged from about 1 to 25+ months. Re-verify via the fal pricing API before coding a budget guard.
2. FLUX 3 vs FLUX 3.1: 3.1 being cheaper ($0.03 vs $0.048 at 1K) is unusual. Confirm both, and which is current.
3. FLUX.2 [dev] LoRA endpoint surcharge (base $0.012/MP, LoRA may be higher).
4. FLUX.1 Kontext [pro] price: $0.04/image vs $0.055/MP (conflicting fal pages).
5. Qwen Image 2512 LoRA: $0.035/MP vs $0.02/MP (conflict).
6. Seedream 5.0 Pro pricing is "tentative" on fal's page. The Lite endpoint id was not confirmed.
7. Imagen 4 (fast/standard/ultra), HiDream, Hunyuan Image 3, Krea 2 and Z-Image inference prices were not found.
8. GPT Image 2: per-image price vs a possible additional token charge (fal blog). Confirm on the invoice.
9. Kling 4.0 endpoint id (`kling/v4/image-to-video`) and prices come only from fal learn articles.
10. Kling 2.5 Turbo Standard price; whether 2.5 Turbo supports a tail/end frame.
11. Veo 3.1 Fast minimum duration (4/6/8 s?), whether i2v supports end frame, and whether Veo 3.1 Lite exists for i2v.
12. Wan 3.0 pricing (blog only); the Wan 2.2 LoRA i2v resolution breakdown.
13. LTX-2.3 Pro 1080p: $0.06 vs $0.08/s on the same page.
14. Seedance 2.5 prices (newer than 2.0; not captured).
15. BiRefNet v2, MiDaS and ESRGAN: per-compute-second pricing (placeholder $0 shown); Depth Anything V2 availability on fal.
16. SeedVR2 image upscaling: $0.001 vs $0.0025/MP.
17. Bria video BG removal: $0.05/s vs $0.14/s.
18. LoRA trainer minimum image counts for flux-lora-fast-training and the Klein trainer (only FLUX.2 trainer states 9-50).
19. Recraft `create-style` call price; Ideogram custom-model training price.
20. **Licences:** exact output clause of FLUX [dev] Non-Commercial License v2.0 (25 Nov 2025); the FLUX.2/Klein Section 4(a) dispute; per-endpoint "Commercial use" badges on fal (record per model); fal ToS current version (8 Sep 2026?); Google, OpenAI and ByteDance pass-through terms via fal. Qwen-Image Apache-2.0, FLUX.1 schnell Apache-2.0 and HiDream MIT are from memory, not re-verified.

## Sources (fal pages as indexed by search, accessed 2026-12-12)
- fal pricing and docs: https://fal.ai/pricing, https://fal.ai/docs/documentation/model-apis/pricing, https://fal.ai/docs/faq, https://fal.ai/legal/api-services, https://www.fal.ai/legal/terms-of-service
- FLUX: https://fal.ai/models/fal-ai/flux-2-pro, https://fal.ai/models/fal-ai/flux-2-pro/edit, https://fal.ai/flux, https://fal.ai/flux-2, https://fal.ai/models/blackforestlabs/flux-3/text-to-image, https://fal.ai/models/blackforestlabs/flux-3.1/text-to-image, https://fal.ai/models/blackforestlabs/flux-3/klein/text-to-image, https://fal.ai/models/blackforestlabs/flux-3/klein/edit-image, https://fal.ai/learn/tools/flux-image-generation-api, https://fal.ai/learn/devs/how-to-fine-tune-flux-with-the-api, https://fal.ai/models/fal-ai/flux/schnell, https://fal.ai/models/fal-ai/flux-lora/image-to-image, https://fal.ai/models/fal-ai/flux-kontext-lora, https://fal.ai/models/fal-ai/flux-pro/v1/fill, https://fal.ai/models/fal-ai/flux-general, https://fal.ai/models/fal-ai/flux-pro/v1.1-ultra
- Recraft: https://fal.ai/models/fal-ai/recraft/v3/text-to-image, https://fal.ai/models/fal-ai/recraft/v4.1/text-to-vector, https://fal.ai/models/fal-ai/recraft/v4.1/pro/text-to-vector, https://fal.ai/models/recraft/v4/style/text-to-image, https://fal.ai/models/recraft/v4/create-style/api, https://fal.ai/models/fal-ai/recraft/vectorize
- Ideogram: https://fal.ai/models/fal-ai/ideogram/v3, https://fal.ai/models/ideogram/v4.6, https://fal.ai/ideogram, https://fal.ai/models/fal-ai/ideogram/character, https://fal.ai/models/ideogram/v4.5/edit, https://fal.ai/models/ideogram/vector/text-to-vector
- Seedream: https://fal.ai/models/fal-ai/bytedance/seedream/v4.5/text-to-image, https://fal.ai/models/fal-ai/bytedance/seedream/v4.5/edit, https://fal.ai/models/bytedance/seedream/v5/pro/text-to-image, https://fal.ai/models/bytedance/seedream/v5/flash/text-to-image, https://fal.ai/learn/tools/nano-banana-vs-seedream
- Google/OpenAI/Qwen: https://fal.ai/models/fal-ai/nano-banana-2/edit, https://fal.ai/models/fal-ai/nano-banana-pro/edit, https://fal.ai/models/openai/gpt-image-2, https://fal.ai/gpt-image-1.5, https://fal.ai/learn/tools/gpt-image-2-vs-gpt-image-1-5, https://fal.ai/models/fal-ai/qwen-image, https://fal.ai/models/fal-ai/qwen-image-2512/lora
- Trainers: https://fal.ai/models/fal-ai/flux-lora-fast-training, https://fal.ai/models/fal-ai/flux-2-trainer, https://fal.ai/models/fal-ai/flux-2-trainer/edit, https://fal.ai/models/fal-ai/wan-22-image-trainer, https://fal.ai/models/fal-ai/wan-22-trainer/t2v-a14b, https://fal.ai/models/fal-ai/krea-2-trainer, https://fal.ai/models/fal-ai/z-image-trainer, https://fal.ai/models/fal-ai/qwen-image-edit-2509-trainer, https://fal.ai/learn/tools/how-to-train-a-lora-model
- Video: https://fal.ai/models/fal-ai/kling-video/v2.5-turbo/pro/image-to-video, https://fal.ai/models/fal-ai/kling-video/v3/standard/image-to-video, https://fal.ai/models/fal-ai/kling-video/v3/4k/image-to-video, https://fal.ai/models/fal-ai/kling-video/o1/image-to-video, https://fal.ai/learn/tools/kling-api, https://fal.ai/learn/tools/how-to-use-kling-3-0-pro, https://fal.ai/models/fal-ai/veo3.1/image-to-video, https://fal.ai/learn/tools/best-image-to-video-apis-2026, https://fal.ai/models/fal-ai/minimax/hailuo-2.3-fast/standard/image-to-video, https://fal.ai/models/fal-ai/minimax/hailuo-2.3/standard/image-to-video, https://fal.ai/models/fal-ai/minimax/hailuo-02/standard/image-to-video, https://fal.ai/learn/tools/how-to-use-seedance-2-0, https://fal.ai/seedance-2.5, https://fal.ai/models/fal-ai/wan/v2.2-a14b/image-to-video/turbo, https://fal.ai/models/fal-ai/wan/v2.2-a14b/image-to-video/lora, https://fal.ai/models/fal-ai/wan/v2.7/image-to-video, https://fal.ai/models/fal-ai/ltx-2.3/image-to-video, https://fal.ai/models/fal-ai/ltx-2.3/image-to-video/fast, https://fal.ai/models/lightricks/ltx-2.5/image-to-video/pro, https://fal.ai/models/luma/agent/ray/v3.2/image-to-video, https://fal.ai/models/fal-ai/pika/v2.2/pikaframes, https://fal.ai/models/fal-ai/pika/v2.2/pikascenes
- Utilities: https://fal.ai/models/fal-ai/bria/background/remove, https://fal.ai/learn/tools/best-background-remover-apis-2026, https://fal.ai/models/fal-ai/birefnet/v2, https://fal.ai/models/fal-ai/marigold-v2, https://fal.ai/models/fal-ai/imageutils/depth, https://fal.ai/models/fal-ai/sam-3/image, https://fal.ai/models/fal-ai/seedvr/upscale/image, https://fal.ai/learn/tools/image-to-image-upscalers, https://fal.ai/models/fal-ai/clarity-upscaler, https://fal.ai/models/fal-ai/esrgan, https://fal.ai/models/topaz/upscale/image/precision
- Licences: https://bfl.ai/legal/non-commercial-license-terms, https://huggingface.co/black-forest-labs/FLUX.2-dev, https://huggingface.co/black-forest-labs/FLUX.2-klein-9B/discussions/24, https://huggingface.co/black-forest-labs/FLUX.1-dev/blob/main/LICENSE.md, https://docs.bfl.ai/flux_3/flux3_image_klein, https://education.civitai.com/guide-to-licensing-options-on-civitai/, https://civitai.com/articles/16894
