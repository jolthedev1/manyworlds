# Image craft study: making generated stills look art-directed, not "AI stock"

**Date:** 2026-12-15. **Scope:** stills for 2.5D parallax and occasional image-to-video in business, economics and history explainers, plus thumbnails.

**Companion docs:**
- `THUMBNAIL_CRAFT.md` covers idea "moves", the model catalogue and licences.
- `CHANNEL_IDENTITIES.md` covers channel families.
- `styles/*.json` holds the style cards. The four house styles in §5 are written as upgrades to the existing `editorial-ink`, `cinematic-documentary`, `paper-cutout` and `isometric-miniature` cards, not as new families.

**Evidence and access notes:**
- **Search extracts only.** Web search worked in this session, but page fetches were blocked for every host tried: docs.bfl.ai, docs.byteplus.com, developers.openai.com, arxiv.org, support.google.com, vidiq.com, eden.so and openart.ai. So every claim is taken from search-result extracts of the cited pages, not full reads.
- **Labels:** **[primary]** = vendor or platform docs, **[secondary]** = third-party write-ups, **[inference]** = my reasoning from craft principles, which you should test.
- **Model versions:** `THUMBNAIL_CRAFT.md` §5.1 records that newer models are on OpenRouter today: Seedream 5.5, FLUX 3.x, GPT Image 2.6, Nano Banana 3 and Recraft V4 styles. The craft advice below applies to them unchanged. Where a model is named, the 4.x generation was simply the one asked about.

---

## 0. First principles: why our images look cheap

A generated image looks "AI" when nobody made a decision. The model fills every undecided parameter with its training average:
- centred subject
- eye-level camera
- golden-hour or HDR light
- shallow depth of field
- saturated teal-and-orange colour
- a clean, generic, "stock" subject

Premium editorial images look premium because someone decided all of these. The fix is not a better adjective ("stunning, 8K, cinematic"). It is to remove the model's freedom on the axes that create identity, and leave it freedom only on content.

For any style, five decisions should be fixed per channel, never per image:
1. **Medium:** what physical process made this image (etching, gouache, film photograph, paper diorama). Describe the process, not the mood. Practitioner guides converge on this: "prefer prompts that describe a physical process over prompts that describe a mood" [secondary, DEV Community, https://dev.to/pretty_lilac/i-studied-200-ai-image-prompts-to-figure-out-why-most-ai-photos-look-fake-heres-what-actually-245g].
2. **Palette:** 4 to 6 hex values, with one accent reserved for meaning (danger, money).
3. **Light rule:** one rule for the whole series, such as "flat washes, no rendered light" or "single hard window key from frame-left, deep shadows".
4. **Camera and composition grammar:** lens or viewpoint, horizon placement, subject scale and quiet zone.
5. **Finish:** grain, paper, halation and a palette grade applied in post. This makes 40 images from different seeds and days look like one batch.

Two corollaries matter for us specifically.
- **Parallax wants deep focus and separable planes** [inference]. Bokeh-heavy images break 2.5D: depth estimators smear blurred edges, and the parallax shift exposes halos. Prompt for "deep focus, everything sharp, clear foreground / midground / background layers", or generate plates separately.
- **Authenticity is a policy issue, not only taste.** Since 15 July 2025, YouTube's YPP "inauthentic content" wording targets "mass-produced or repetitive" content. It is not a ban on AI [secondary: TechCrunch https://techcrunch.com/2025/07/09/youtube-prepares-crackdown-on-mass-produced-and-repetitive-videos-as-concern-over-ai-slop-grows ; Social Media Today https://www.socialmediatoday.com/news/youtube-clarifies-monetization-update-inauthentic-repeated-content/752892/]. A distinctive, authored house look is commercially safer than generic AI stock.

---

## 1. Which styles models render convincingly across 40+ images

### 1.1 What the models are good at (documented and reported)

| Model | Documented strengths relevant to us | Consistency tools | Notes |
|---|---|---|---|
| **Seedream 4.0 / 4.5** (ByteDance) | Unified generation and editing. Multi-image composition. "Sets" of related images. 4.5 improves "editing consistency" (subject detail, lighting, colour tone carried across edits), small text and faces [primary: https://seed.bytedance.com/en/seedream4_5 ; https://www.byteplus.com/en/blog/seedream4-5 ; secondary: https://vercel.com/ai-gateway/models/bytedance/seedream-4.5.md] | Up to 6 reference images on some gateways (4.0) [secondary: Vercel]; reportedly up to 14 references, with refs plus outputs ≤ 15 per request, in the official API [secondary, unverified: apimart summary of the BytePlus guide]. "A set of / a series of" triggers group generation [secondary: https://dreamina.capcut.com/resource/seedream-4] | **Leans photoreal by default.** Use strong medium words to push it into illustration [secondary: Hedra, https://www.hedra.com/models/image/bytedance/seedream-40.md]. Official guide: natural-language sentences, not keyword piles; quote exact text in double quotes; edits as add / delete / replace / modify, naming what to keep [secondary summaries of https://docs.byteplus.com/en/docs/ModelArk/seedream-4-0-5-0-prompt-guide] |
| **Qwen-Image / Qwen-Image-2512** (Alibaba, Apache-2.0) | 2512 targets "less AI-generated" people: wrinkles, skin texture, individual hair strands, sharper backgrounds, finer landscapes and fur. Strong text rendering [primary: https://www.alibabacloud.com/blog/qwen-image-2512-finer-details-greater-realism_602772 ; model card https://huggingface.co/unsloth/Qwen-Image-2512] | True CFG with a negative prompt. LoRA-trainable (our `ledger-tales` S1 adapter already targets it). Qwen-Image-Edit for multi-image edits | Best open option to **own** a style through a LoRA |
| **Z-Image-Turbo** (Tongyi, 6B) | Photorealism and bilingual text. 8 NFEs, under 16 GB VRAM [primary: https://huggingface.co/TONGYI-MAI/Z-Image-Turbo ; https://arxiv.org/html/2511.22699v2] | Runs at guidance 0, so **negative prompts do nothing**: put exclusions in the positive prompt as positive descriptions [inference from the card's guidance=0] | Cheap, fast photoreal drafts and volume |
| **FLUX.2** (BFL) | Hex colour control, structured JSON prompts, multi-reference (up to 8 refs at 1 MP per the guide; the API reference says 4; check) [primary: https://docs.bfl.ai/guides/prompting_guide_flux2 ; https://docs.bfl.ai/guides/usecases_t2i_hex_color_prompting.md ; https://docs.bfl.ai/guides/prompting_unified_reference] | **No negative prompts** [primary, unified reference]. JSON keeps a fixed "style" object across a series | JSON prompting is a clean way to keep the style block fixed and vary only `subject` |
| **Ideogram 3** | Text and layout. Style references (3 at launch, now up to 10 per docs). Reusable 8-character style codes [primary: https://about.ideogram.ai/3.0 ; https://docs.ideogram.ai/using-ideogram/features-and-tools/reference-features/style-reference] | Style code = a portable style seed | Thumbnail text drafts. Style ref and preset can't be combined |
| **Recraft V3 / V4** | Vector and flat editorial illustration. Native SVG. Custom styles from 1 to 10 reference images, no training [primary: https://www.recraft.ai/docs/api-reference/styles] | `style_id` reused for every call | Best fit for the editorial-ink / flat look. Outputs may not be used for training (see `THUMBNAIL_CRAFT.md` §5.2) |
| **GPT-image (1.5 → 2.x)** | Highest prompt adherence for complex metaphors. Official guide: write as if describing one real photo being taken; use film grain and 35 mm cues "only when needed" [primary: https://developers.openai.com/cookbook/examples/multimodal/image-gen-1.5-prompting_guide ; https://developers.openai.com/api/docs/guides/image-prompting] | Many reference images; pinned snapshots for stable behaviour | Use for idea-dense thumbnails and compositing passes, not volume |
| **Midjourney v7** (reference only, no API) | Strongest "taste" defaults. `--sref` style references with versions `--sv` (default 6). `--oref` Omni Reference for subjects at 2× GPU cost [primary: https://docs.midjourney.com/docs/style-reference ; https://docs.midjourney.com/hc/en-us/articles/36285124473997] | sref codes | Good for **creating the reference set** that the other models then copy, if licensing allows |

### 1.2 Styles ranked for series stability and hiding model weaknesses [inference, from the model behaviour above plus craft]

| Style | Consistency over 40+ | Hides hands, faces, text | Parallax-friendliness | Verdict |
|---|---|---|---|---|
| **Engraving / etching / banknote line** | Very high: the medium has few free parameters (ink, hatch, paper) | Excellent: hatching abstracts faces; figures can be small or silhouettes | Good: line plates separate cleanly | **Top pick** for money and history |
| **Gouache / mid-century editorial painting** | High if the palette is fixed and graded | Good: simplified shapes forgive anatomy | Very good: flat planes | **Top pick** for economics concepts |
| **Paper-cut / tabletop diorama (photographed)** | High: material and light are physical-feeling | Excellent: no faces needed; figures become paper tokens | **Best**: literally layered | **Top pick** for parallax |
| **Clay / isometric 3D miniature** | High | Excellent | Good (isometric has no vanishing point, so parallax is limited) | Good for systems and supply chains; risks a "toy" register |
| **Archival / vintage film photograph** | Medium-high once grain, grade and era are fixed | Medium: faces at a distance are fine; avoid close portraits | Good with deep focus | **Top pick** for recreations, with labelling |
| **Cinematic photoreal (modern)** | Medium: drifts in colour and light per seed | Weak: hands, faces and signage are exposed | Medium (DoF problems) | Use only with a strict light rule and grade |
| **Matte painting** | Medium | Good (wide establishing shots, no faces) | Excellent | Establishing shots only |
| **Risograph / screenprint** | High after post (palette remap does the work) | Good | Good | Better as a **post effect** than a prompt |
| **Blueprint / technical drawing** | High | Excellent | Medium | Accent style for mechanisms, not a whole video |

Rule of thumb: **the more a style is defined by a physical process with few variables, the more consistent and less "AI" it reads.** Glossy photoreal is the model's home turf, so it is also where generic "AI stock" lives.

---

## 2. What makes images look "AI", and the fix for each

| Tell | Cause | Fix |
|---|---|---|
| Plastic skin, waxy surfaces | Aesthetic fine-tuning toward smoothness | Avoid faces. Otherwise ask for "visible pores, uneven skin, unretouched" [secondary: Runware GPT Image 2 guide, https://runware.ai/docs/models/openai-gpt-image-2/guides/prompting]. Qwen-2512 is specifically improved here [primary] |
| HDR glow, lifted shadows, clamped highlights, halos | Default "pleasing" tonemapping | Specify **deep blacks, crushed shadows, one hard light source, "low dynamic range like film"**. Fstoppers describes the HDR tell as lifted shadows and clamped highlights where "every pixel… contains recoverable detail" [secondary: https://fstoppers.com/post-production/5-reasons-your-photos-look-fake-and-how-fix-them-720150] |
| Centred, symmetric, static subject | Training average | Specify **position and scale**, e.g. "subject in the right third, small in frame, horizon at the lower quarter, negative space on the left for title". Centred subjects read "like a passport photo" [secondary: OpenArt, DEV] |
| Bokeh everywhere | "Cinematic" = shallow DoF in the training data | "Deep focus, f/8, everything sharp", which is also needed for parallax |
| Oversaturated teal-and-orange | Default grade | Hex palette in the prompt (FLUX.2) plus **a LUT in post** that remaps to the house palette |
| Generic subject ("a businessman in a suit") | Vague prompt | Concrete period, place and object detail: "1952 Detroit stamping plant, Bliss presses, oil-stained concrete, sodium lamps" |
| Hype tokens ("8K, masterpiece, cinematic, ultra-detailed") | Prompt superstition | Delete them. Real camera, film or medium references carry information; hype words are noise [secondary: DEV GPT-Image-2 article] |
| Too clean and perfect | No process artefacts | **Add the artefacts of the medium in post**: film grain, halation, paper fibre, ink bleed, misregistration. Hedra's guide adds fine grain, slight chromatic aberration and slightly missed focus [secondary: https://www.hedra.com/blog/make-ai-images-look-like-real-photos-prompting] |
| Every image "lit the same pretty way" | Default light | One explicit light rule per style, written once in the style block |

**Negative prompts.** They work only on models with real CFG: Qwen-Image, SDXL-family and some hosted endpoints. They do nothing on FLUX.2 (unsupported) and on Z-Image-Turbo (guidance 0). For Seedream I found no documented negative field [uncertain]. Write exclusions positively ("matte uncoated paper" rather than "no gloss"), and keep the negative block for Qwen.

**Aspect and crop strategy** [inference]:
- Generate at the native 16:9 bucket of the model, or wider (21:9) for parallax plates, so the camera move has overscan.
- Generate thumbnails as their own 16:9 composition with a deliberate text quiet zone. Do not crop them from a video still.

**Upscaling** [inference]:
- Upscale after grading but before grain, so the grain is not upscaled into mush.
- For illustration, a conservative 2× model (ESRGAN family) is safer than generative upscalers, which re-invent line work.
- For photoreal, generative upscalers add plausible texture but can drift in detail. Compare on a fixed test set.

---

## 3. Keeping a series consistent

Use these in order of cost; use the cheapest one that holds.

1. **A fixed style block.** The same 40 to 70 words are prepended to every prompt. Vary only the subject sentence. With FLUX.2, use JSON (`{"style":…, "palette":[hex…], "lighting":…, "camera":…, "subject":…}`) and change only `subject` [primary: https://docs.bfl.ai/guides/usecases_t2i_json_prompting].
2. **Reference images.** Use 3 to 6 approved "canon" images passed as references on every call:
   - **Seedream:** give each reference a role in words, e.g. "use the line style and palette of image 1, the paper texture of image 2; new subject: …" [secondary: Dreamina example "…with the lighting style of image 3"].
   - **Recraft:** `style_id` built from 1 to 10 references.
   - **Ideogram:** style code.
   - **Midjourney:** `--sref`.
3. **Batch "set" generation.** Seedream "a series of N images…" generates related images in one call with shared look [secondary: Dreamina]. Good for one sequence (for example, 6 beats of the port), less useful across days.
4. **Seeds.** A fixed seed helps A/B a prompt change on the *same* composition. It does **not** produce consistency across different subjects. Some hosted Seedream endpoints don't expose `seed` (`THUMBNAIL_CRAFT.md` §5.1). Log seeds for reproducibility; don't rely on them for style.
5. **Post-process grade and finish.** A palette LUT, grain and paper texture make outputs from different models and days converge. This is the single most underused lever and costs nothing.
6. **LoRA.** A style LoRA on Qwen-Image-2512 (Apache-2.0) is the durable route. Community guidance:
   - 20 to 50 images for a narrow concept, 80 to 200 for a general style [secondary: https://discuss.huggingface.co/t/question-about-lora-fine-tune-qwen-image-edit/170633].
   - Our planned S1 uses 3 to 10 seeds, which is thin. Bootstrap: generate about 60 on-style images with references, curate down to about 30, then train.
   - Our property file already plans `ltzx_style`.
7. **IP-Adapter / reference conditioning** in ComfyUI on open models: middle ground between references and a LoRA. Useful when the hosted reference count is limiting.

---

## 4. Thumbnails for documentary and explainer channels

### 4.1 What YouTube itself says [primary]
- **Test & Compare** (up to 3 thumbnails, and titles since 2025) picks the winner by **watch-time share**, not CTR. Results are labelled Winner, Preferred or Inconclusive; tests run up to about 2 weeks; YouTube suggests testing older videos first [primary: https://support.google.com/youtube/answer/13861714 ; https://support.google.com/youtube/answer/16391400 ; secondary: https://www.tubefilter.com/2025/07/16/youtube-feature-test-and-compare-titles-thumbnails/]. A clickbait thumbnail that loses viewers early loses the test.
- **Thumbnail & title tips:**
  - Content for subscribers can lean on familiar features.
  - Content for casual viewers should use universally relatable actions and emotions.
  - Shoot or make several options.

  [primary: https://support.google.com/youtube/answer/12340300]

### 4.2 Data from large samples [secondary, vendor studies; treat as directional]
- **vidIQ (500 breakout videos, 2026):**
  - 69% show a face and 56% use high contrast; 89% have at least one of the two.
  - 72% use overlay text.
  - Only about 5% show an exaggerated "shock" face.

  [https://vidiq.com/research/youtube-thumbnail-study/]
- **Eden (507,478 videos, 2,960 thumbnails analysed):**
  - The text sweet spot is **4 to 6 words** (30.6% of breakouts vs 26.5% of underperformers).
  - 62% of breakout text is all caps.
  - Only 6% repeat the title, and 39% share no words with it.
  - Drawn arrows and circles show a small edge (41.8% vs 38.1%), close to noise.

  [https://eden.so/blog/what-makes-a-good-youtube-thumbnail/]
- Older 2020 analysis (740 videos): 72% faces, ~70% text [https://www.marketingprofs.com/charts/2020/43769/the-anatomy-of-a-popular-youtube-thumbnail].

### 4.3 What the reference channels do (from memory of their feeds; not measured; verify by browsing)
- **One dominant subject at large scale, on a dark or flat ground, with 0 to 4 words.**
  - Fern and LEMMiNO often use **no text**: a single dark, cinematic object or symbol.
  - ModernMBA isolates a brand object or logo on a clean field.
  - MagnatesMedia pairs a company or person with a dramatic dark ground and a short phrase with one red accent.
  - Wendover and PolyMatter use one illustrated or photographic object, sometimes with a map, plus a few words.
  - Kurzgesagt uses one illustrated hero object in its own palette, rarely with text.
- **Face-led channels are personality-led.** Johnny Harris and Coffeezilla put the host's face plus an object, a map, or hand-drawn red marks, and Patrick Boyle often appears too. Without a host on camera, **an object with a story violation** is our equivalent of the face: a cracked gold bar, a container ship snapped in half, a factory chimney with a price tag. `THUMBNAIL_CRAFT.md` §1.3 lists these "moves".
- **Brand consistency:** the same typeface, accent colour and framing across uploads, so the channel is recognisable at 168 px.

### 4.4 Building them with AI without looking like slop [inference + sources above]
1. **Idea first.** The thumbnail and title make one promise together. The image shows the *stakes or the anomaly*, the text adds 2 to 4 words the title doesn't say.
2. **Generate the hero object alone**, on a transparent or plain ground, in the house style. Generate the background separately and simpler. Composite them ourselves: we control scale (subject 40–60% of frame), the rim light and the text zone.
3. **Type is never generated by the image model** for final art. Set it in our brand font with consistent stroke and shadow rules. Model-rendered text is fine for mockups only.
4. **Contrast at thumbnail size:**
   - Check the luminance silhouette at 168×94 in greyscale.
   - Use one saturated accent (the house danger red) against a neutral or dark field.
   - Avoid the bottom-right corner, where the timestamp sits.
5. **Finish like the video:** the same grade and grain, so the click matches the watch. That helps watch-time share, which is what Test & Compare measures.
6. **Test genuinely different propositions** (object vs map vs chart-as-object), not colour variants.

---

## 5. Four house styles for a business, economics and history property

Notes for all four styles:
- Exact text or logos are never rendered in-image.
- Real people are never depicted; they appear only as labelled archival photos.
- Every style has its own grain, grade and palette LUT, so the four styles never blend.
- Negative blocks are for CFG models (Qwen-Image). For FLUX.2, Seedream and Z-Image-Turbo, rely on the positive phrasing already in the style block.

### Style A: "Engraved Ledger" (upgrade of `editorial-ink` toward banknote engraving)
**Look:** 19th-century steel engraving and banknote intaglio. Dense cross-hatching on warm rag paper, with one spot colour used only for meaning.

**Style block:**
> Steel-engraving illustration in the manner of 19th-century banknote and newspaper engravings: fine parallel line hatching and cross-hatching for all tone, no gradients, no airbrush. Black ink on warm off-white rag paper with visible fibres. A single flat spot colour of vermilion red used sparingly on one element only. Clear foreground, middle ground and background planes, deep focus, composition with generous empty paper on one side.

**Negative block:** `photograph, 3D render, smooth gradients, airbrushed shading, glossy, neon, saturated colours, bokeh, lens flare, text, letters, watermark, logo, signature, modern clothing, faces in close-up, extra fingers`

**Palette:**

| Role | Hex |
|---|---|
| Paper | `#EFE6D2` |
| Ink | `#1B1A17` |
| Spot red | `#B3362B` |
| Banknote green (charts only) | `#2F5D50` |
| Faded sepia | `#8C7A5B` |

**Models:**
- **Seedream 4.5 with 3 to 4 canon engraving references.** It leans photoreal, so keep "engraving, hatching" up front.
- Then a **Qwen-Image-2512 style LoRA** once there are about 30 curated images.
- Recraft with a custom style is an alternative for cleaner vector line.

**Post:**
1. Grey-level map: force paper to `#EFE6D2` and blacks to `#1B1A17` (ImageMagick `-level` then `+level-colors "#1B1A17","#EFE6D2"`).
2. Restore the red with a mask on the hue range.
3. Multiply a real scanned paper texture at 60%.
4. Add very light ink-bleed blur (0.3 px) on the line layer only.
5. No grain needed; the paper is the grain.

**Beat prompts (style block first):**
1. *Factory:* "A cavernous 1890s textile mill interior seen from a high gallery, rows of power looms receding to the right, belts and line shafts overhead, tiny workers as silhouettes, a single red warning flag hanging from a beam."
2. *Boardroom tension, no people:* "A long empty mahogany boardroom table after a meeting, chairs pushed back at odd angles, one overturned glass, a thick ledger left open at the far end, tall windows to the left throwing hatched light bars; the ledger's ribbon marker is the only red."
3. *Money flowing:* "A river made of banknotes flowing from a mint building on the left through a narrow sluice gate into a vast vault on the right, engraved currency scrollwork patterns in the water's surface, the sluice gate painted red."
4. *Historic port:* "Amsterdam harbour in 1650 from the water, three-masted East Indiamen at anchor, warehouses with stepped gables along the quay, rowing boats in the foreground plane, gulls, a red company pennant on the nearest mast."
5. *Collapse:* "A grand neoclassical bank façade split by a vertical crack from roof to steps, loose papers blowing across an empty square, low storm clouds in dense hatching, a red 'closed' notice-board shape without lettering on the door."

### Style B: "Gouache Editorial" (new; a painterly cousin of `editorial-ink`)
**Look:** mid-century magazine illustration. Opaque gouache in flat shapes, a limited palette, visible brush texture, and simplified, almost faceless figures.

**Style block:**
> Mid-century editorial illustration painted in opaque gouache on cold-press paper: flat simplified shapes, visible dry-brush texture at edges, limited palette of deep navy, warm cream, burnt orange, sage green and charcoal, no gradients except soft dry-brush. Figures, if any, are small, simplified and faceless. Bold graphic composition with a strong diagonal, one focal object, generous flat background areas, deep focus, clear separate planes.

**Negative block:** `photorealistic, 3D, CGI, glossy, plastic, digital airbrush, lens blur, bokeh, HDR, neon, detailed faces, text, letters, logo, watermark, cluttered background`

**Palette:**

| Role | Hex |
|---|---|
| Cream | `#E9DFC9` |
| Navy | `#22344A` |
| Burnt orange (accent) | `#D9822B` |
| Sage | `#6E8B74` |
| Charcoal | `#1E1E1E` |
| Brick (danger) | `#A63D2F` |

**Models:**
- **FLUX.2 with hex palette in JSON**, which has documented hex control.
- Or **Recraft V3/V4 custom style** from 5 to 10 canon images.
- Seedream 4.5 with references is a fallback.

**Post:**
1. Palette remap with dithering off: `magick in.png -remap palette.png` on a *copy*, blended at 35% over the original to tighten colour without posterising.
2. Multiply a gouache paper texture at 40%.
3. Add 1–2% monochrome noise.

**Beat prompts:**
1. *Factory:* "A 1950s car assembly line seen at a low three-quarter angle, a sweeping diagonal of identical car bodies in navy, overhead hoists, tiny faceless workers in orange overalls, factory windows as cream rectangles."
2. *Boardroom:* "A boardroom table viewed from directly above, twelve empty chairs, eleven pushed neatly in and one pulled out and turned away toward the window, papers fanned in a burst near it, long shadows."
3. *Money flowing:* "Coins pouring from a tilted giant piggy-bank-shaped factory chimney into a winding canal that splits into many small channels leading to tiny houses, seen from a high angle."
4. *Historic port:* "Liverpool docks in 1900, tall warehouse walls, a steamship's red-banded funnel, cranes and cargo nets in silhouette against a cream sky, a horse-drawn cart on the quay in the foreground plane."
5. *Collapse:* "A stock-ticker tape unspooling from the sky and coiling into a heap on an empty trading floor, overturned chairs, a single brick-red ticker strip, cold navy light from tall windows."

### Style C: "Archival Ektachrome" (upgrade of `cinematic-documentary` for recreations)
**Look:** photoreal, but explicitly a 1960s–80s documentary photograph. Restrained colour, real film grain, available light, no people's faces. Label these "reconstruction" on screen.

**Style block:**
> Documentary photograph shot on 35mm Kodak Ektachrome slide film with a 35mm lens at f/8, deep focus, available light only, slightly underexposed with deep blacks and soft highlight roll-off, muted natural colours, fine film grain, subtle halation around bright lights, no retouching. Composition off-centre with the main subject in a third, eye-level or slightly high viewpoint, honest unposed feel, everything sharp from foreground to background.

**Negative block:** `HDR, glossy, CGI, plastic, oversaturated, teal and orange, bokeh, shallow depth of field, lens flare, glamour lighting, symmetrical composition, close-up faces, text, signage lettering, watermark, extra fingers`

**Palette** (target for the LUT, not the prompt):

| Role | Hex |
|---|---|
| Blacks | `#0F1416` |
| Slate shadows | `#3D4B4F` |
| Amber mids | `#B9864F` |
| Paper highlights | `#D8CFC0` |
| Muted red accent | `#8E2C22` |

**Models:**
- **Qwen-Image-2512**, for its realism gains, and it accepts the negative block.
- **Z-Image-Turbo** for cheap drafts, with no negatives, so keep exclusions positive.
- Seedream 4.5 when editing or matching references.
- GPT-image for complex compositions.

**Post:**
1. Grade with a 3D LUT built from the palette: make a HALD CLUT in Resolve or with ImageMagick, then `ffmpeg -i in.png -i hald.png -filter_complex haldclut out.png`.
2. Add a gentle S-curve.
3. Halation: blur the highlight mask about 8 px, tint red-orange and screen it at 15%.
4. Add real scanned 35 mm grain at about 20% overlay *after* upscaling.
5. Add a light vignette.
6. For video, apply the same LUT and an animated grain (`noise=alls=6:allf=t`) so stills and moves match.

**Beat prompts:**
1. *Factory:* "Inside a 1973 Pittsburgh steel mill at night, a ladle pouring molten steel throws orange light across the floor, workers small and backlit in silhouette at the far right, steam and dust in the air, heavy girders overhead."
2. *Boardroom:* "An empty 1980s corporate boardroom at dusk, ashtrays still smoking, a single document under a brass desk lamp, chairs left askew, city towers through venetian blinds casting stripes across the table."
3. *Money flowing:* "Overhead view of a 1970s bank counting room, conveyor belts carrying bundled banknotes past steel cages, cash sorting machines, a supervisor's hands only at the edge of frame."
4. *Historic port:* "Port of Rotterdam in 1966, the first container cranes towering over break-bulk freighters, stacked wooden crates and new steel containers side by side on the quay, overcast light, wet cobbles."
5. *Collapse:* "A deserted 1980s trading floor after the crash, paper slips ankle-deep, monitors glowing green, a single overturned chair in the foreground, cold fluorescent light flickering."

### Style D: "Paper Diorama" (merge of `paper-cutout` and `isometric-miniature`)
**Look:** a handmade tabletop diorama of layered cut card, photographed with a real macro lens. It is the most parallax-native style, because every layer is a physical plane.

**Style block:**
> A handmade tabletop diorama built from layered cut cardstock and paper, each depth layer a separate flat sheet with a few millimetres of real space between them, visible paper fibre and slightly imperfect hand-cut edges, small soft cast shadows between layers. Photographed straight-on with a macro lens at f/11 so all layers are sharp, lit by one warm key light from the upper left. Matte uncoated paper in a limited palette of card cream, deep blue, vermilion, sage and mustard. Figures are simple paper silhouettes without faces.

**Negative block:** `plastic, glossy, clay, CGI render, smooth gradients, bokeh, tilt-shift blur, neon, photoreal people, faces, text, letters, logo, watermark`

**Palette:**

| Role | Hex |
|---|---|
| Card cream | `#EDE6D8` |
| Deep blue | `#24384A` |
| Vermilion (accent) | `#D4573B` |
| Sage | `#7FA38A` |
| Mustard | `#E3B65B` |
| Shadow | `#2A2522` |

**Models:**
- **Seedream 4.5 with references.** Its realism makes paper read as a real object.
- Or **GPT-image** for complex layered arrangements.
- Generate background, mid and foreground layers as **separate images** where the parallax engine needs clean plates. Seedream "set" generation keeps them matched.

**Post:**
1. Light palette pull (LUT).
2. 1% grain.
3. Slight vignette.
4. Keep shadows; never over-sharpen paper edges.

**Beat prompts:**
1. *Factory:* "A paper-craft factory with saw-tooth roofs and three tall chimneys, cardstock smoke puffs on wires, a conveyor of tiny paper crates moving from left to right, rolling paper hills behind."
2. *Boardroom:* "A paper boardroom seen through a cut-out window frame, a long table with empty chairs, one chair tipped over, a vermilion paper arrow chart on the wall pointing sharply down."
3. *Money flowing:* "Paper coins and banknotes flowing along a winding cardstock river from a mustard-coloured bank building through valleys to a distant city, each layer of hills a separate sheet."
4. *Historic port:* "A layered paper harbour scene: deep-blue wave strips in front, a tall ship with sails of cream paper in the middle layer, warehouses and a lighthouse behind, gulls hung on fine threads."
5. *Collapse:* "A paper city skyline where the central tower layer has torn and folded forward, paper debris drifting on threads, sky layer shifting from cream to dark blue, warm key light now low and harsh."

### 5.1 Which to use
- **Engraved Ledger:** history of money, finance and empire. Highest identity and lowest "AI" read.
- **Gouache Editorial:** concepts and economics.
- **Archival Ektachrome:** labelled recreations inside authentic-led documentaries.
- **Paper Diorama:** explainer segments where motion matters most.

Pick **one primary per property**, plus at most one accent style (for example, Ledger plus blueprint inserts for mechanisms).

---

## 6. Most actionable changes

1. **Write a 50-word style block per property and never vary it.** Vary only the subject sentence (FLUX.2 JSON makes this mechanical).
2. **Make a canon set of 4 to 6 approved images per style** and pass them as references on every call. Then curate about 30 and train the Qwen-Image-2512 style LoRA.
3. **Add a finishing pass to the pipeline:** palette LUT, then upscale, then texture or grain. It is the cheapest consistency and "de-AI" lever, and it makes different models converge.
4. **Prompt composition explicitly:** subject third, scale, horizon, quiet zone, deep focus (for parallax). Delete hype tokens.
5. **Prefer process-defined media** (engraving, gouache, paper diorama, archival film) over generic photoreal. They are more consistent and hide hands, faces and text.
6. **Thumbnails:**
   - Composite the hero object and our own typography (2 to 4 words; never model-rendered).
   - Use one accent colour and check at 168 px.
   - Test three different propositions with Test & Compare, which picks winners by watch-time share.
7. **Use negatives only on CFG models.** FLUX.2 and Z-Image-Turbo ignore them.

## Sources (beyond those inline)
- Seedream 4.0 paper: https://arxiv.org/pdf/2509.20427
- BytePlus Seedream prompt guide: https://docs.byteplus.com/en/docs/ModelArk/seedream-4-0-5-0-prompt-guide (body not readable here)
- fal Seedream 4.5 guide: https://fal.ai/learn/devs/seedream-v4-5-prompt-guide
- FLUX.2 overview: https://docs.bfl.ai/flux_2/flux2_overview
- Recraft custom styles: https://www.recraft.ai/docs/using-recraft/styles/custom-styles/how-to-create-a-custom-style
- Ideogram 3 launch: https://ideogram.ai/features/3.0
- Midjourney V7 sref update: https://updates.midjourney.com/style-references-for-v7/
- Kurzgesagt process: https://kurzgesagt.org/youtube/
- PolyMatter thumbnail class (outline only): https://www.skillshare.com/en/classes/make-great-youtube-thumbnails/186026169
- Fstoppers "humanize" piece: https://fstoppers.com/artificial-intelligence/fight-ai-5-ways-humanize-your-professional-work-2026-720435
- Thumbnail policy (gore and age restriction): https://youmind.com/blog/true-crime-documentary-horror-and-mystery-youtube-thumbnails
- Kapwing face-emotion study: https://www.kapwing.com/resources/the-youtube-thumbnail-faces-that-attract-the-most-views/
