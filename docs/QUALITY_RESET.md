# Quality reset (v2.1): first principles, decisions, what changed

This doc turns two studies into decisions:
- [CHANNEL_STYLES_STUDY](research/CHANNEL_STYLES_STUDY.md) covers which channel styles AI tooling can actually do well.
- [IMAGE_CRAFT_STUDY](research/IMAGE_CRAFT_STUDY.md) covers why generated pictures look "AI" and how professionals avoid it.

It also records what was built.

## The honest diagnosis

Earlier output looked cheap for reasons that had nothing to do with model quality:

1. **Too many undecided choices.** Each picture's medium, palette, light, composition and surface were left to the model, prompt by prompt. Nobody decided them once for the channel. The result was a collage of styles.
2. **Many looks in one video.** There were dark cards next to paper cards, teal-amber stock next to pen notes, and generic stock between them.
3. **Empty, small graphics.** Cards were thin type in large empty fields, with no imagery. They looked like a template, not a publication.
4. **A cliché brand.** The "school notebook" (ruled lines, handwriting) reads as a template.
5. **Interchangeable thumbnails.** A headline sat on a paper strip over an unrelated stock photo, so they were not recognisable in a feed.

## First principles

- **A look is a set of decisions, made once.** Medium, palette, light, framing and finish are fixed per channel. Per beat we choose only the subject.
- **Process-defined media hide the seams.** An engraving, a gouache plate or archival film carries its own rules (hatching, flat washes, grain). Generated pictures in that medium are judged against the medium, not against photographs.
- **The archive is the moat.** Public-domain engravings, period photographs, filings and patent drawings are free, real, and nobody else's AI style. AI fills the gaps in the same hand and stays at or below about 25% of runtime. It never depicts real people, brands or events.
- **Finishing makes one batch.** Professionals grade everything into one LUT, one paper, one grain. Our finishing pass does that for free on the CPU. Pictures from different sources (an 1873 newspaper engraving, a 1930s photograph, a 2026 Seedream plate) come out as one printed object.
- **Density beats emptiness.** A card should carry one big idea at full scale: a 330 px figure, a 104 px headline, a mounted plate. It should not be a small idea floating on paper.
- **Thumbnails: one object, two to four words, one accent, readable at 168 px.** The paper is the brand, so the channel is recognisable before the title is read.

## Decision: Line Item becomes "Engraved Ledger"

| Element | Decision |
|---|---|
| Medium | 19th-century steel engraving and banknote intaglio; period photographs in sepia duotone |
| Palette | paper `#EFE6D2`, ink `#1B1A17`, spot red `#B3362B` (meaning only), banknote green `#2F5D50` (charts), sepia `#8C7A5B` |
| Type | Fraunces (heavy serif headlines and figures), Archivo Narrow (labels, sources), Libre Franklin (body), Fraunces italic in red for the editor's notes |
| Page | rag paper (fibre, deckle vignette), no ruled lines |
| Pictures | archive first (LOC, Smithsonian, NARA, Wikimedia PD); generated engravings via the `engraved-ledger` style card on Seedream at $0.02 each; everything finished with the `engraving` finish |
| Cards | title and quote cards mount the picture as a printed plate (multiply into the paper, double rule) |
| Thumbnails | `ledger_plate`: words stacked large on the paper, plate bleeding off the far edge, key word in red, channel mark |

The other ranked channel styles (map-and-data geopolitics, blueprint engineering history, painted history, NASA science) map onto Styles B–D in the image study. Each gets the same treatment when it launches: one style card, one finish block, one thumbnail layout.

## What was built

- `studio/art/finish.py`: the finishing pass.
  - Three modes:
    - `engraving`: percentile tone into an ink-to-paper duotone, the spot red restored by hue mask, ink bleed and procedural rag paper.
    - `film`: a palette pull plus contrast, vignette and grain.
    - `paint`
  - `trim_margins` crops archival mounts and captions off scans.
  - `may_finish` alters only pictures whose licence allows it. CC BY changes are noted in the ledger; CC BY-SA, editorial and fair-use pictures are never altered.
- `Brand.finish` and `StyleCard.finish` (optional, so old bibles load unchanged). The brand's block wins.
- Asset production finishes every generated still and every sourced still (when the licence allows) before parallax. The ledger note records the modification.
- `styles/engraved-ledger.json`: the style block, avoid list (no modern currency, no inset frames), Seedream models and finish.
- Renderer kit:
  - `Plate` (common.tsx), used by `TitleCard` and `Quote` on paper brands with a `background_src`.
  - Larger BigNumber, Comparison and chart headers.
  - Fixed the chart's series label colliding with the pen note.
  - Fraunces and Archivo Narrow vendored (OFL), plus Fraunces italic.
- `studio/brand.py:ledger_plate` with `Brand.thumbnail = "ledger_plate"`. The text column widens for long words, and the plate is punched in and contrast-lifted for phone size. It passes `qc_thumbnail`.
- `python -m studio.brand_board <bible> --plate <finished still>` previews the plate cards.

## Spend

Four Seedream test plates (boardroom, cracked bank façade, parked airliners, banknote sluice) cost $0.08 in total. Everything else ran on the CPU.

## Next

- Small video in this style: about 60–90 s, archive-led, two or three generated plates.
- Pull the LOC TIF masters for archive stills, since the IIIF high-resolution service was returning 503s and the 1024 px derivatives are soft at 1080p.
- A 30-image canon set for an engraving LoRA once enough finished plates have been approved (IMAGE_CRAFT_STUDY §6).
