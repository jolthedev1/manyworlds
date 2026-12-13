# What makes a channel's look work: a study, not a template

**Purpose.** The channels in the brief were studied to understand why their identities work:
- what the viewer experiences
- which constraints create the look
- how each one combines media

This is **not** a spec to copy. No house style, character, logo, palette, typeface, music or
format from these channels is to be reproduced, and the style cards cite them only as "study
only" references.

**Sources.** Written from general knowledge of the channels. No videos were downloaded or analysed
frame by frame (platform terms forbid downloading), so treat the specifics as observations to
check by watching, not measurements.

## Principles that recur

1. **One strong constraint makes the identity.** Each channel is recognisable from a single frame
   because it commits to a limit:
   - a crude drawing style
   - a flat-vector world with one lighting rule
   - archival footage plus restrained type
   - a dark data palette

   The limit is what makes it cheap to produce consistently. Our style cards put this in the
   `summary`, `recipe` and `consistency` fields.
2. **Comedy and clarity come from timing, not polish.** Hand-drawn explainers land jokes with:
   - cuts on the word
   - a held reaction drawing
   - a silence before the punchline

   The editor matters more than the illustrator. In our pipeline this is `EditorialPurpose.humor`,
   `reveal_delay`, `Energy.hold` and the deliberate-silence detection in sound.
3. **Documentary business channels are authentic-led.** Real footage, real documents, real
   headlines and stock charts carry the claims. Graphics explain the mechanism. Generated or
   illustrated imagery fills only what no camera captured. Hence `media_strategy=authentic_led` and
   the evidence role on beats.
4. **Graphics are part of the voice.** The strongest channels have a recognisable graphics grammar:
   - how a chart draws on
   - the colour reserved for "bad"
   - how a document is highlighted

   That grammar is used every time. Hence `GraphicsTreatment` on the card, the kit's draw-on
   charts and highlighter, and the new theming.
5. **Characters are a consistency problem.** A recurring character drawn simply (a few strokes, a
   flat colour) survives hundreds of episodes. Detailed characters need sheets, references or a
   trained adapter. Hence `plan_consistency`: the simplest mechanism that holds.
6. **Sound is half the identity.** These channels are recognised from:
   - a consistent narrator
   - a small recurring music palette
   - comic or punctuating SFX used sparingly

   Hence Fish as the priority voice, `SoundCharacter` on the card, and footage ambience.

## Channel notes, as families

| Family (our cards) | Seen in (study only) | What creates it | Viewer experience | Lesson for us |
|---|---|---|---|---|
| Minimal figure / stick figure (`minimal-figure`) | Sam O'Nella, Paint Explainer, History Matters | deliberately crude drawings, a white or flat ground, hard cuts on jokes, deadpan narration | "a smart friend doodling while talking"; jokes land on cuts | Cheap per image. Consistency comes from the constraint itself. The edit carries it. Don't over-render. |
| Hand-drawn cartoon history | OverSimplified | expressive simple characters, recurring gags, map segments, broad colour | comedy plus narrative stakes, binge-able | A recurring character needs a sheet or LoRA. Maps are a core tool. Humour is a purpose, not decoration. |
| Flat vector / "infographic" | The Infographics Show | stock-like vector scenes, high volume, fast topic turnover | easy to follow, generic by design | Shows what generic looks like: volume without identity. Use as a counterexample for our cards. |
| Flat-vector science worlds | Kurzgesagt | a cohesive vector universe, strict colour and lighting rules, layered parallax, a full score | awe; complex ideas made tactile | Huge craft investment. Lessons: layers for parallax, one lighting rule, colour discipline. Our `isometric-miniature` and `paper-cutout` cards borrow discipline, never the look. |
| Fast, dry explainer | Half as Interesting | quick cuts of stock, maps and simple graphics, dry wit, short runtime | brisk and witty; each cut is a beat | Stock plus maps plus text can be funny when cut to the joke. The editor decides. |
| Cinematic documentary (`cinematic-documentary`) | fern, ColdFusion, James Jani | archival and stock footage, slow pushes, restrained serif type, document and headline recreations, ambient score | serious investigation; "this is real" | Authentic-led. Evidence must be real or clearly labelled. Pacing allows holds. Silence is used. |
| Business storytelling (`cinematic-documentary` + financial treatment) | MagnatesMedia | company footage, stock charts, number reveals, villain/hero framing | drama from corporate history | Numbers land on the word. Charts tied to real data. Recreations labelled. |
| Editorial ink (`editorial-ink`) | magazine and newspaper illustration traditions | ink line plus wash, paper texture, serif type | thoughtful, essayistic | Works for ideas and history without footage. Recraft-style models suit it. |

## What we built from this

- The five style cards each commit to one constraint and list:
  - strengths, weaknesses and costs
  - which modalities lead
  - study-only references and counterexamples
- The editorial layer (purpose, media role, relation, reveal delay) is where timing, humour and
  evidence are decided. It is not a quota.
- Captions follow the same rule as the documentaries:
  - full CC always ships as a file
  - burned-in type only for a key number or reveal, styled by the property's preset
  - word-highlight captions only for Shorts
- Graphics take the property's treatment. Illustrative and recreated graphics say so on screen.
  Unsourced figures are blocked by QC.

## Open questions for you

- **Which families matter most** for the first properties? This decides which cards to refine
  with real reference images.
- **Reference images.** The brief mentions visual references "provided", but none reached this
  session. Drop them in `styles/refs/<card-id>/`, or link a Notion page, and I'll turn them into
  `ReferenceRecord`s with rights noted.
