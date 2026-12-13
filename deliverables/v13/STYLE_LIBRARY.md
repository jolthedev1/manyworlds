# Style library (v1.3): five starting cards

Each card is a JSON file in `styles/`. Agents can `adapt`, `blend` or `invent` new ones. Prices are estimates to verify; references are study-only.

| card | family | leads with | hero / bulk / i2v models | consistency | captions | est. $/video |
|---|---|---|---|---|---|---|
| cinematic-documentary | photographic | authentic_led | `fal-ai/flux-2-pro` / `blackforestlabs/flux-3.1/text-to-image` / `fal-ai/kling-video/v2.5-turbo/pro/image-to-video` | prompt_recipe, post_process | documentary | $2.60 |
| editorial-ink | illustration | generated_led | `recraft/v4/style/text-to-image` / `blackforestlabs/flux-3/klein/text-to-image/lora` / `fal-ai/minimax/hailuo-2.3-fast/standard/image-to-video` | style_reference, custom_lora | editorial | $3.20 |
| isometric-miniature | dimensional | generated_led | `fal-ai/flux-2-pro` / `fal-ai/bytedance/seedream/v4.5/text-to-image` / `fal-ai/kling-video/v2.5-turbo/pro/image-to-video` | style_reference, prompt_recipe | clean | $3.40 |
| minimal-figure | cartoon | generated_led | `openai/gpt-image-2` / `blackforestlabs/flux-3/klein/text-to-image/lora` / `fal-ai/minimax/hailuo-2.3-fast/standard/image-to-video` | character_sheet, custom_lora | playful | $1.40 |
| paper-cutout | craft | generated_led | `fal-ai/flux-2-pro` / `recraft/v4/style/text-to-image` / `fal-ai/minimax/hailuo-2.3-fast/standard/image-to-video` | style_reference, character_sheet | playful | $3.50 |


## Cinematic documentary (`cinematic-documentary`)

Real footage and archival evidence carry the story; generated stills only reconstruct what no camera caught (a boardroom at 2 a.m., an empty 1970s terminal), graded to sit seamlessly beside the footage. Editorial data graphics are composited over dimmed footage, never on flat slides. Feels like a premium streaming business documentary.

**Audience experience.** Credible, tense, grown-up: the viewer feels they are seeing the real thing and being let in on how it really works.

**How media combine.** Footage establishes; documents and numbers are composited over the same footage dimmed 50-65%; generated reconstructions are graded with the footage LUT, given grain and slight halation so they don't look cleaner than the real material; never mix a glossy AI still next to grainy archive without grading.

**Strengths.** credibility; works with free archives and stock; cheap generation (few stills)

**Weaknesses.** depends on finding specific footage; reconstructions can look uncanny next to real footage if not graded; less brand-distinctive than illustrated styles

**Models.** hero_still: `fal-ai/flux-2-pro` (~$0.045); bulk_still: `blackforestlabs/flux-3.1/text-to-image` (~$0.03); edit: `fal-ai/nano-banana-2/edit` (~$0.08); i2v: `fal-ai/kling-video/v2.5-turbo/pro/image-to-video` (~$0.35); i2v_premium: `fal-ai/veo3.1/fast/image-to-video` (~$0.5); cutout: `fal-ai/bria/background/remove` (~$0.018); depth: `fal-ai/marigold-v2` (~$0.03)

**LoRA notes.** No LoRA needed: consistency comes from the recipe plus our shared grade/grain pass. Use reference-image edits (nano-banana-2/edit) for recurring locations across a video.

**References (study only).** ColdFusion (channel); MagnatesMedia (channel); Stock-photo business montage (counterexample)

## Editorial ink (`editorial-ink`)

Confident ink line drawings with a limited flat wash on warm paper, like a newspaper's opinion-page illustrator. Generated as layered plates (paper, subject, ink accents) so our motion engine can draw lines on, slide elements in and reveal by masks. Real photos and documents appear as pasted-in clippings within the same paper world.

**Audience experience.** Smart, witty, a little old-fashioned: feels authored by a person with opinions rather than assembled.

**How media combine.** Real photos become 'clippings' with torn edges and a paper shadow; charts are hand-ruled lines in ink with washed bars; footage is used sparingly, framed inside drawn TVs/windows.

**Strengths.** distinctive and ownable; cheap at volume; graphics and imagery share one world; great for history with no footage

**Weaknesses.** needs a consistency mechanism from day one; weak at conveying 'this really happened' without clippings; hands and small text can break

**Models.** hero_still: `recraft/v4/style/text-to-image` (~$0.035); bulk_still: `blackforestlabs/flux-3/klein/text-to-image/lora` (~$0.012); vector: `fal-ai/recraft/v4.1/text-to-vector` (~$0.08); edit: `fal-ai/bytedance/seedream/v4.5/edit` (~$0.04); i2v: `fal-ai/minimax/hailuo-2.3-fast/standard/image-to-video` (~$0.19); cutout: `fal-ai/bria/background/remove` (~$0.018)

**LoRA notes.** Start with a Recraft custom style (1-10 reference images, cents). Train a FLUX 3 Klein LoRA (~$4 per 1,000 steps) once ~20 approved images exist and volume justifies it; third-party ink LoRAs only with an explicit commercial licence.

**References (study only).** Historical political cartoons and engraving (public domain); The Paint Explainer (channel); AI 'ink style' images with photoreal shading (counterexample)

## Isometric miniature world (`isometric-miniature`)

Systems shown as tiny isometric dioramas: ports, factories, cities and supply chains as tidy miniature worlds in soft clay-like 3D with a restrained palette. Ideal for explaining how things flow; data graphics live inside the world as signs, counters and flows.

**Audience experience.** Calm curiosity: complicated systems become a toy you can understand at a glance.

**How media combine.** Real footage is the 'zoom-in' payoff: from the miniature port to real port footage; counters and labels pinned to objects in the world.

**Strengths.** explains systems beautifully; graphics integrate naturally; consistent world across a video

**Weaknesses.** can feel cold; i2v struggles with isometric geometry; weaker for human stories

**Models.** hero_still: `fal-ai/flux-2-pro` (~$0.045); bulk_still: `fal-ai/bytedance/seedream/v4.5/text-to-image` (~$0.04); edit: `fal-ai/bytedance/seedream/v4.5/edit` (~$0.04); i2v: `fal-ai/kling-video/v2.5-turbo/pro/image-to-video` (~$0.35); cutout: `fal-ai/bria/background/remove` (~$0.018); depth: `fal-ai/marigold-v2` (~$0.03)

**LoRA notes.** Reference-image editing keeps one world consistent across a video; a LoRA is rarely worth it.

**References (study only).** Kurzgesagt (channel); Wendover Productions / Half as Interesting (channels)

## Minimal figure cartoon (`minimal-figure`)

Deliberately simple drawings: stick or bean figures, flat colour, thick confident lines, white or single-colour backgrounds. The comedy and clarity come from writing, timing, sound and what is drawn, not detail. Generated drawings are kept as clean vector-like plates so they can be posed, swapped and timed to the joke.

**Audience experience.** Fast, funny, disarming; the viewer relaxes and follows a surprisingly dense argument.

**How media combine.** Real photos appear as framed 'pictures' the figures point at; maps and charts are drawn in the same thick line.

**Strengths.** cheapest style; fast to produce; great for comedy and clarity

**Weaknesses.** lives or dies on writing and timing; poor at conveying real places or evidence; easy to look generic without a recurring character

**Models.** hero_still: `openai/gpt-image-2` (~$0.053); bulk_still: `blackforestlabs/flux-3/klein/text-to-image/lora` (~$0.012); vector: `fal-ai/recraft/vectorize` (~$0.01); i2v: `fal-ai/minimax/hailuo-2.3-fast/standard/image-to-video` (~$0.19)

**LoRA notes.** The look is easy; the recurring character is the hard part. Build a character sheet first; train a Klein LoRA on ~20 approved poses once the character is fixed.

**References (study only).** Sam O'Nella Academy (channel); History Matters (channel)

## Paper cutout collage (`paper-cutout`)

Scenes built from layered paper: torn and cut shapes with real paper texture and soft drop shadows, mixed with halftone photo cutouts. Every element is generated or cut out as its own layer, so the motion engine moves them like a stop-motion stage. The collage logic also makes real archival photos belong.

**Audience experience.** Handmade, playful, tactile; complex ideas feel like a crafted model you can look inside.

**How media combine.** Archival photos get halftone + cut edge + shadow and sit inside the collage; charts are made of paper strips that grow; footage appears inside a cut-out frame or TV.

**Strengths.** layered by design: ideal for our parallax and compositing; makes archival photos fit; distinctive

**Weaknesses.** fiddly character motion; layer separation can fail on busy generations; less suited to grave subjects

**Models.** hero_still: `fal-ai/flux-2-pro` (~$0.045); bulk_still: `recraft/v4/style/text-to-image` (~$0.035); edit: `fal-ai/bytedance/seedream/v4.5/edit` (~$0.04); layers: `bytedance/seedream/v5/pro/layerize` (~$0.07); i2v: `fal-ai/minimax/hailuo-2.3-fast/standard/image-to-video` (~$0.19); cutout: `fal-ai/bria/background/remove` (~$0.018); depth: `fal-ai/marigold-v2` (~$0.03)

**LoRA notes.** Style references usually suffice; train a LoRA only for a long-running series with recurring puppets.

**References (study only).** Terry Gilliam's cutout animation; Pop-up books and paper theatres
