# Visual needs: ep02 "The Man Who Bought Forever From American Airlines"

**Rules**
- These follow `docs/STAGE.md`: one stage, one accent, real photos as objects, and generated plates with no real people or brands.
- Real photos must be **licensed only**: Wikimedia Commons (PD, CC0, CC BY, CC BY-SA, with attribution logged), the Library of Congress (no known restrictions), or US-government works such as federal court records and Federal Reserve data.
- Every asset goes in the rights ledger.
- **None of the files below has been checked.** This session had no page access, so each "real photo" line is a search brief, not a file.
- **Never** generate faces of Rothstein, Vroom, Crandall or Judge Kendall. If no licensed portrait exists, use a text nameplate.

**The spine.** It is the **Forever Scale**, states S1–S9 (specified in `beats.md`). It needs a new Stage component, `ForeverScale.tsx`, built like `MoneyPipe.tsx` (`state` / `from_state` / `focus` / `light` / `reveal`). The proposal is in `notes.md`; renderer/ was not touched.

## Per beat

| Beat | Time | Stage component | Real photo (licensed) | Plate (generated, no people or brands) | Spine state |
|---|---|---|---|---|---|
| P01 | 0:00 | full-bleed photo (≥1600 px) or `photo_prop`; then `hero_number` text "21 YEARS" | Chicago O'Hare terminal or concourse interior, ideally the American (Terminal 3) concourse with no legible logos. Search Commons for "O'Hare Terminal 3". CC BY-SA is fine. | — | — |
| P02 | 0:17 | `illustration_plate`, then `hero_number` ~$250K | — | A leather wallet holding a cream pass card printed "FIRST CLASS · UNLIMITED · LIFETIME", with no airline logo, on a dark wood table. | — |
| P03 | 0:33 | `illustration_plate` | — | A check-in counter seen from the passenger side, an envelope sliding across, hands only, generic signage. | — |
| P04 | 0:42 | `doc_quote` desk (empty), ghost word FOREVER | — | — | the S1 latch planted at 20% strength (an unlabelled glint) |
| P05 | 0:54 | `portrait_frame` (Crandall) **only if licensed**, else `hero_number` text; then `hero_number` 18.87% → "19%" | Robert Crandall portrait (check Commons; a CC event photo may exist). Federal Reserve H.15 table page as a `doc_quote` thumb (public domain). | — | — |
| P06 | 1:13 | **ForeverScale S1** | — | — | **S1** |
| P07 | 1:36 | ForeverScale | — | — | **S2** |
| P08 | 2:04 | `doc_quote` (Crandall, via LA Times) | none (LA Times pages are copyrighted, so retypeset only, with source line) | — | S2 (dim) |
| P09 | 2:24 | ForeverScale with an "ADVERSE SELECTION" caps label | — | — | **S3** begins |
| P10 | 2:47 | `hero_number` 233509.93 (roll) | Optional thumb of the opinion's facts page (US court record, public domain), **if** the figure appears there | — | S3 |
| P11 | 3:06 | `photo_prop` (aircraft), then `illustration_plate` (ironic cutaway), then `doc_quote` "kind of took hold of me" | An American Airlines aircraft from 1985–2000 in the polished-metal livery: an MD-80, DC-10 or 767. Commons has many CC BY-SA spotter photos (e.g. the Jon Proctor collection, CC BY-SA 2.0). | A first-class tray table with a lunch plate, a window showing clouds, generic cabin. | S3 nameplate "ROTHSTEIN · 30M+ MI" |
| P12 | 3:23 | ForeverScale | Optional: a Dallas skyline from the late 1980s (Commons or LoC) as a `photo_prop` | — | S3 nameplate "VROOM · ~38M" |
| P13 | 3:38 | ForeverScale | — | — | **S4** |
| P14 | 3:48 | ForeverScale | — | — | **S5** |
| P15 | 4:06 | ForeverScale plus a two-bar `comparison` ($47K vs $15K) | FRED prime-rate chart, rebuilt as our own chart (the data is public domain) | — | **S6**, the light shift |
| P16 | 4:31 | `hero_number` text "REVENUE INTEGRITY", then ForeverScale counter | — | Optional: an archive-style office with a desk lamp, printouts and a calculator (illustration-life lights) | **S7** counter |
| P17 | 4:50 | ForeverScale push-in | — | — | S7 |
| P18 | 5:12 | ForeverScale: three locks, then tilt to the latch | — | — | **S7 reveal** (¶12) |
| P19 | 5:32 | two `hero_number` counters side by side (3,009 / 2,523) | — | — | S7 |
| P20 | 5:45 | `doc_quote` (court record) with thumb; then `illustration_plate` | Memorandum Opinion, *Rothstein v. American Airlines*, No. 09-cv-2770, Doc 95 (June 30, 2011), page images from the court PDF (a US government work, public domain) | An empty first-class seat with a luggage tag hanging off the seat-back, reading "BAG", generic cabin. | **S8** begins (tag on companion seat) |
| P21 | 6:13 | ForeverScale | — | — | S8 (companion seat greys) |
| P22 | 6:29 | `doc_quote` paragraph 12 (**Line Item**), with thumb | Same opinion PDF: the page quoting ¶12 | — | S8 |
| P23 | 6:45 | ForeverScale push-in on the latch | — | — | S8 latch lit |
| P24 | 6:52 | `photo_prop` (Heathrow), then ForeverScale mirror | London Heathrow terminal interior or check-in hall. Commons has CC BY-SA photos. | — | S8 mirror chain cut |
| P25 | 7:09 | `photo_prop` (courthouse), nameplate, `doc_quote` (holding) | Everett McKinley Dirksen U.S. Courthouse, Chicago, exterior. Commons has CC BY-SA, and a GSA photo may be public domain. Opinion PDF page for the holding. | — | S8 latch stamped "upheld" |
| P26 | 7:38 | `doc_quote` "fully integrated" | Opinion PDF | — | S8 |
| P27 | 7:48 | pill plus ForeverScale grey | AMR Chapter 11 press release page (Nov 29, 2011) as a `doc_quote` thumb. It is a company document; use a small thumb plus a retypeset line only. | — | S8 grey |
| P28 | 8:01 | ForeverScale pull-back; optional `photo_prop` | An early AAdvantage card or a 1981 brochure, **only** if a licensed image exists (unlikely; skip rather than risk it) | — | **S9** twin appears |
| P29 | 8:22 | split `doc_quote` (¶12 vs AAdvantage terms) | aa.com terms page: copyrighted, so retypeset only, with source line "AAdvantage terms and conditions, aa.com" and the date checked | — | S9 dial turns |
| P30 | 8:49 | ForeverScale tag drop; optional ep01 Cayman-box carry | AAdvantage 8-K (SEC, March 2021) thumb, reusable from the ep01 assets | — | S9 collateral tag |
| P31 | 9:00 | ForeverScale hold with PRICE / WAY OUT captions | — | — | S9 |
| P32 | 9:17 | P01 photo returns, then the final ForeverScale frame | Same as P01 | — | S9 final (dial ticks) |

## Asset list (deduplicated)

**Real photos and documents (licensed)**
1. O'Hare concourse (Commons).
2. An American Airlines aircraft of 1985–2000 (Commons, CC BY-SA).
3. London Heathrow terminal (Commons).
4. Dirksen U.S. Courthouse, Chicago (Commons or GSA).
5. The Rothstein opinion PDF pages (public domain).
6. Federal Reserve H.15 or FRED data (public domain, rebuilt as our own chart).
7. Optional: a Robert Crandall portrait (Commons, if one exists).
8. Optional: a 1980s Dallas skyline (Commons or LoC).

**Plates (generated, house push)**
1. Wallet and lifetime pass.
2. Check-in counter and envelope.
3. Tray-table lunch.
4. Empty seat with a "BAG" tag.
5. Optional: revenue-integrity office.

**Graphics**
- ForeverScale S1–S9 (new component).
- `hero_number` ×7.
- `doc_quote` ×7.
- `comparison` ×1.
- counters ×2.

## Thumbnail concepts (3)

1. **"for life."**
   - A cream lifetime-pass card (generic, no logo), lit like a museum object, cut cleanly in two by a single highlighted contract line in the accent, reading "¶12 … if American determines".
   - Text, small sentence case: *for life.*
   - The title states the paradox; the thumbnail shows the object and the verdict.
2. **"didn't exist."**
   - An empty first-class seat (generated plate, generic cabin) with a luggage tag on the seat-back, hand-lettered BAG ROTHSTEIN.
   - Text: *didn't exist.*
   - Pairs with alt A and a Shorts cut. Strongest curiosity gap; risks reading as a quirky-story video rather than a business one.
3. **"which one is yours?"**
   - Two contracts side by side on the document desk:
     - left, stamped UNLIMITED · LIFETIME, with ¶12 highlighted;
     - right, a frequent-flyer statement with "may change at any time" highlighted.
   - Text: *yours is the other one.* (4 words.)
   - Series lock-up with ep01 (the highlighted line item). This is the viewer-stake thumbnail.

## Title options (5)

Each title is 60 characters or fewer, with a concrete noun in the first 4 words. None uses the saturated wording "ticket to fly forever", "terrible mistake", "$21 million" or "regretted".

1. **The Man Who Bought Forever From American Airlines.** Formula: person + paradox. (48 chars)
2. **How American Airlines Took Back a Lifetime Pass.** Formula: what happened, mechanism. (47)
3. **The Contract Paragraph That Cancelled "For Life".** Formula: one small thing. (49)
4. **American Airlines Borrowed $250,000 From a Passenger.** Formula: brand paradox. Accurate under the loan framing; check that the framing reads as an analogy in the first 60 s. (53)
5. **Bag Rothstein Flew First Class. He Didn't Exist.** Formula: stat then paradox. Pairs only with alt A and thumbnail 2. (49)

**Recommended pair:** title 1 with thumbnail 1. Title 3 with thumbnail 3 is the series-continuity alternative.
