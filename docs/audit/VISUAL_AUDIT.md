# Visual audit: Line Item, after ep01 v8

Written 2026-12-18. Scope: the visual side of the platform (Stage, motion, diagrams, plates, the way a cut is
assembled, and QC), judged against Vox, Wendover, Johnny Harris, Kurzgesagt, LEMMiNO and Mustard. This is an audit
plus small measurements. No platform code was changed.

Evidence used:
- the ep01 v8 plan (`$S/ep01_v8/plan.json`, 85 beats, 8:31) and its 84 settled stills;
- the v8 720p review render, measured at 2 fps;
- `out/ep01/v7_sheet.jpg` and `v8_sheet.jpg`;
- `out/ep02/forever_scale_sheet.jpg`, `out/ep01/money_pipe_subset_sheet.jpg` and `out/motion_demo/before_after_strip.jpg`;
- the plate trials (`$S/illus/`) and the v8 plates (`$S/ep01_v8/plates/`, including the first take, `take0`);
- the code: `renderer/src/kit/stage/*`, `studio/{stage,motion,treatment,brand,diagrams}.py`, `studio/editorial/*`,
  `studio/schemas/{diagram,diagram_layout,shotlist}.py`, `studio/agents/director.py` and `examples/ep01_airline_bank/make_v8.py`;
- `out/ep01/v8_platform_issues.md`, which is already a good root-cause list. I cite its IDs (C1–C13, P1–P10, Q1–Q7)
  and do not repeat them. This audit covers what that document does not: identity, the variety system, the shot
  planner design, the measurable composition defects, the QC checks that are missing, and the plates.

`$S` = `/tmp/claude-0/s/999178746562/scratchpad`. New artefacts are in `out/audit/`:

| file | what it shows |
|---|---|
| `v8_ribbon_occupancy.png` | the shot-type ribbon of the whole cut over the picture-area occupancy curve (the "darkspace" plot) |
| `v8_200-270s_every2s.jpg` | 70 s of the legal middle (3:20–4:30), one frame every 2 s |
| `defects_a.jpg` | s23 pipe, s29 chart, s62 pipe copies, s10 doc quote (1080p stills) |
| `defects_b.jpg` | s16 hero, s31 plate, s09 photo prop, s64 chart |
| `plates_v8_final.jpg`, `plates_v8_take0_reference_leak.jpg`, `plates_v8_mean_composition.jpg` | the nine v8 plates, the leaked first take, and the pixel mean of all nine |
| `prototypes/measure.py`, `variety_lint.py`, `ribbon.py` | the throwaway measuring scripts behind the numbers below; they are prototypes for the checks in section 5 |

OpenRouter vision spend for this audit: $0. The frames were read directly; no model call was needed.

---

## 0. Verdict in one paragraph

v8 is a real step up from v7. It replaces five visual languages (beige cards, raw filing crops, off-palette slides)
with one set, and the evolving-diagram idea is the best thing in the repository. The ep02 Forever Scale sheet is
genuinely channel-grade. But the cut is **a dark slideshow of three templates**:
- the money pipe, doc quotes and hero cards fill 74% of the runtime;
- 85 of 85 beats have a static camera, 77 of 85 are hard cuts, and only 2 carries are used;
- moving real footage is 5% of the runtime;
- for half the frames, three quarters of the picture is empty navy.

The owner's old complaint, "tons of whitespace", has not been fixed. It has been **repainted navy**. Underneath,
there is no automatic planner: the 85 shots were hand-authored in `make_v8.py`, and the director agent does not know
the diagram exists. The kit is good enough. The next step-change is **planning, measured composition and variety
discipline**, not more components.

---

## 1. Top 10 visual problems (ranked by damage to retention)

| # | Problem | Evidence | Fix (section) |
|---|---|---|---|
| 1 | **Darkspace: the navy stage is the new whitespace.** In 53% of frames, under 25% of the picture area (caption band excluded) differs from the stage ground. In 29% of frames it is under 15%. From 2:00 to 7:20 the 10-second mean never rises above about 30%, except during two plate runs. | `out/audit/v8_ribbon_occupancy.png`; `measure.py` | §5, check D1 |
| 2 | **Three templates carry the film.** By runtime: diagram 30%, doc quote 24%, hero card 20%, photo print 8%, plate 7%, chart 6%, **moving real footage 5%** (5 clips in 8:31). Seen at 2 s intervals, 22 of 35 frames in the 3:20–4:30 stretch are the pipe or a doc quote, with almost identical layouts. | ribbon; `v8_200-270s_every2s.jpg`; `variety_lint.py` | §3 |
| 3 | **Nothing moves with intent.** All 85 beats have a static camera. There are 77 hard cuts, 3 pushes, 2 whips, 2 irises, 1 crossfade and **2 carries**, although the carry/sequence engine (v2.6) exists and the motion demo shows it works. Micro-drift is the only life, and micro-drift reads as "screensaver", not "direction". | plan stats; `out/motion_demo/before_after_strip.jpg` | §3, §4 |
| 4 | **No planner.** Every cut, anchor phrase, sync, prop, focus and transition is hand-typed in `make_v8.py` (955 lines). `studio/agents/director.py` knows the Stage cards but not `money_pipe` or `spine_diagram`. `editorial.grammar.realize` (J-cuts, camera, reveal holds) is bypassed entirely. Quality therefore cannot scale past one person's attention span. | `make_v8.py:1-120`; director rules | §4 |
| 5 | **Inverted type hierarchy.** Burned captions are 66 px bold, with accent-coloured keywords (`Captions.tsx:128`). Money Pipe labels are 20–30 px (`MoneyPipe.tsx:464-764`) *before* the camera scales the wide state down. So on about half of all frames the caption is the biggest, brightest text, and the graphic is the footnote. During doc quotes, two different texts compete: the retypeset quote and the caption. | `defects_a.jpg` (s23, s10) | §5 |
| 6 | **The diagram is a crutch and too small.** The pipe appears 19 times. Its labels break the house's own 32 px rule (`diagram_layout.layout_errors`), which applies only to `spine_diagram`, so `money_pipe` is exempt. The S7 "copies" frame has roughly 8 px labels. The wide state uses the middle 45% of the frame height. | `defects_a.jpg` (s23, s62); C1, C5, P3 | §3 motif rules, check T1 |
| 7 | **Hero-card inflation and spoilers.** There are 19 hero cards, and 10% of all frames are the full orange field, so the "punch" stops punching. Several are text-only chapter words on navy ("THE CLOCK", "THE BORROWER", "ON THE LIST", "A DEBT") at about 8% occupancy, held 6–9 s. Ghosted pre-land figures ("4 MONTHS", "−50%", "+80%") read as a rendering bug. "DAY 23" returns identically at 8:04: a callback that does not evolve. | v8 sheet s17, s19, s22, s26b, s33, s54, s74, s80; C3 | §3, check D4 |
| 8 | **Charts still have the owner's exact complaint.** s29 and s64 hang two "delta" bars from a top baseline. The small value (−2%, −5%) is a 15 px orange sliver with a dimmer label than the grey one, and the right half of the plot is empty. Cut-QC's fill and skinny-bar rules exempt Stage charts. | `defects_a.jpg` (s29), `defects_b.jpg` (s64); C12, Q4 | §5, check D2 |
| 9 | **Plates are one recipe, nine times.** In 8 of 9, the left third is a dark empty wall (mean luma 37–42), which the renderer never fills. The style card says type goes there, but `IllustrationPlate` only draws a 26 px pill. Every plate has one lamp and a night window with a grid of lit squares. Figures float or change scale, and a head is cropped at the frame edge (s31). In the first take, **5 of 9 plates leaked the gate reference's set** (gate seats and planes behind a pawnshop, a till, a bedroom). | `plates_v8_*.jpg`; mean-composition image | §7 |
| 10 | **Identity drift.** Two accents are on screen at once: captions and the non-stage kit use `palette.accent #E0532F` (vermilion), while the stage uses `#D9822B` (burnt orange). See s16, where a vermilion caption sits on the orange field. The plan carries Fraunces, Libre Franklin and Archivo Narrow next to the Stage's Archivo Black, Oswald, Playfair and DM Sans, so up to six faces can appear. Stage tokens default to ep01's colours in `tokens.ts`, not to the channel bible. | `plan.json` palette/typography vs `stage`; `defects_b.jpg` (s16) | §2 identity |

QC caught 3 of these 10 only partly (P1-type findings came from critics, not checks). It produced 8 false
"critical" empty-graphic findings on deliberate text cards. Section 6 covers the QC gaps.

---

## 2. Visual identity

### 2.1 What is good

- **One set, one accent, three type roles** (STAGE.md) is the right doctrine. It is the doctrine Vox and Johnny Harris
  run on: Harris has the paper-on-desk with marker, and Vox has the highlighter-on-cream, so a frame is recognisable
  with the sound off.
- **The evolving diagram is a signature in the making.** Forever Scale (`out/ep02/forever_scale_sheet.jpg`) fills the
  frame, uses ≥64 px money figures, and changes state with physics (the beam tips, the pan drops). Every state
  *means* something. This is the asset to build the channel around.
- **Photo-as-object** (mat, shadow, tilt, nameplate) solves the weak-photo problem better than full-bleed upscales.
- **Grading as a derivative, with the licence check** (`may_finish`) is professional.

### 2.2 What is generic

Navy plus burnt orange, Archivo Black numerals, a Playfair italic sub-line, tracked DM Sans caps, grain, vignette
and drifting dust: this is the **2024–26 "premium faceless documentary" default**. It is the template that dozens of
Magnates-, ColdFusion- and Moon-style channels converged on, and that AI video tools now ship as a preset. With the
sound off, a v8 frame could belong to any of fifty channels. Only the pipe and the ledger rules (at 4% contrast,
invisible on a phone) are ours.

### 2.3 What would make it ours

The channel is called **Line Item**. The identity should be the **ledger**: a physical, evolving accounting object
that the whole episode posts to.
- **The running ledger** (a new signature motif). A cream ledger strip or receipt lives on the stage. Each hero figure
  *posts* to it as a line item: it is typed, dated and sourced, and the running total updates. Hero numbers become
  entries, not cards. At act breaks the camera pulls back to the whole ledger, which is the recap. At the end the
  ledger is totalled and stamped. This turns 19 disconnected orange cards into one accumulating object, which is
  the Forever-Scale principle applied to numbers.
- **A second ground.** The navy void is one ground. Premium channels use 3 or 4: Harris uses desk, map and footage;
  Wendover uses map, 3D model and footage. Add a **paper desk** (cream ledger paper under a raking lamp, the house
  light) for documents and the ledger, and keep navy for the diagram and portraits. Documents then sit *on
  something*, and luminance changes across the cut. The current per-30 s luma standard deviation drops to 7–12 in
  the middle acts (`measure.py`), which is visual monotony.
- **A signature transition.** At chapter breaks, use the "line item" stamp: a ruled line draws across the frame and
  becomes the next scene's baseline. This replaces the iris, which is a stock move.
- **The accent is a marker, not a fill.** Keep the orange field for at most one hero moment per act. Everywhere
  else, mark the accent the way the highlighter already does on doc quotes. That is the most distinctive move in
  the kit, and it is used only on quotes.

### 2.4 One source of truth: there isn't one yet

| Token | Where it lives today | Conflict |
|---|---|---|
| accent | `tokens.ts DEFAULT_STAGE.accent #D9822B`; `plan.palette.accent #E0532F` (captions, kit charts); `styles/lamplight-vector.json` amber; `treatment.NIGHT` accent | two oranges on screen (s16) |
| type | `STAGE_FONTS` (4 faces); `plan.typography` (Fraunces, Libre Franklin, Archivo Narrow); the captions' own face | up to 6 faces in one cut |
| plate composition | style card: "type and numbers fade up over the plate's quiet zone" | `IllustrationPlate` has no such layer; the quiet zone is dead |
| stage defaults | `tokens.ts` hard-codes ep01's palette | a second channel silently inherits Line Item's colours |

**Fix.** Make `ChannelBible.brand` the single source. Generate `tokens.ts` values, caption style, treatment preset
endpoints and style-card palette locks from it at plan-build time. Add a test, `test_one_palette`, that walks a built
plan and fails on any hex or font family not in the bible's token set. Captions use the stage accent (or, better,
cream with weight-only emphasis; see §5).

---

## 3. Variety and repetition

### 3.1 What exists

The v8 vocabulary has 11 components across 6 families:
- card (hero_number, title_card);
- document (doc_quote);
- diagram (money_pipe);
- still (photo_prop, portrait_frame);
- plate (illustration_plate);
- chart (bar_chart, comparison, timeline);
- full-bleed video.

The kit has more that went unused: name_wall, portrait_roster, the geo maps (GeoRouteMap, MapPins), Mechanism,
NewsCard, Headline, Ticker, LineChart, carry and sequences. In practice, then, the cut has **6 shot types**, and that
is what the eye registers.

Distribution in v8 (from `variety_lint.py` on the plan):

```
family runtime share: diagram 0.30, document 0.24, card 0.20, still 0.08, plate 0.07, chart 0.06, footage 0.05, person 0.01
transitions: hard_cut 77, push 3, whip 2, iris 2, crossfade 1      cameras: static 85
violations of the rules proposed below:
  hold over cap 23 · back-to-back same component without a carry 10 · no moving footage in a 60 s window 5 of 9
  same on-screen text shown again 4 (s24b, s48, s60, s79) · run of 3 documents 1 (s59-s61) · a 60 s window with no real picture 1 (4:00-5:00)
```

Nothing in the platform prevents any of this. The only repetition guards are:
- the exact-asset assertion in `make_v8.py`;
- cut-QC's `asset_reuse` / `visual_reuse` on media beats (graphics are skipped "by design");
- the director's pairwise "visual variety" judge, which is never called in the flagship path.

### 3.2 The variety system (proposed)

**A. The shot-grammar vocabulary: about 24 moves in 7 families.** Each move is a contract: which inputs make it
eligible, what it is for, its hold limits, and its composition slot.

| family | moves (shot types) | for |
|---|---|---|
| **evidence** | `doc_pull` (one sentence, highlighter on the spoken words), `doc_page_scan` (the camera travels down a real page to the line), `doc_stack` (3+ filings fanned out, then one pulled), `headline_wall`, `signature_close` (a signature or stamp on a page) | proof that a claim is real |
| **mechanism** | `diagram_full` (wide; establish or recap), `diagram_punch` (one element, the rest at 15%), `diagram_change` (a state transition on the land word), `diagram_compare` (the same diagram with different data, as small multiples in **summary form**) | how money moves |
| **number** | `ledger_post` (a figure posts to the running ledger), `hero_field` (orange field; ≤1 per act), `scale_compare` (two magnitudes drawn to true scale, e.g. stacked bills or area squares), `count_unit` (a unit-isotype grid: 7 tokens with one never redeemed), `chart_versus` (≤3 bars, horizontal, ≥60% fill), `chart_trend` | how big, compared to what |
| **people** | `portrait_frame`, `roster`, `name_wall`, `quote_with_face` (portrait plus a retypeset quote) | who decided |
| **place/time** | `geo_locator` (map zoom from the globe to George Town), `route`, `timeline_scrub`, `archive_print` | where and when |
| **world** | `footage_full` (literal real footage), `footage_detail` (macro or insert: a card swipe, a stamp), `photo_print`, `plate_scene`, `plate_object` (an illustrated hero object, e.g. a pawn ticket) | that the story happened to real things |
| **punctuation** | `chapter_stamp`, `black_beat` (0.5–1 s of black or a near-empty frame before a reveal), `callback` (an earlier shot, *evolved*) | rhythm |

**B. Budgets per window** (hard rules in the planner, measured again by QC).

| rule | value | v8 |
|---|---|---|
| distinct moves per 60 s | ≥ 4 | 3–6 |
| distinct families per 60 s | ≥ 3 | met; but see the windows below |
| real picture (footage, photo, portrait) per 45 s | ≥ 1 | 4:00–5:00 had none |
| moving real footage per 90 s | ≥ 1 (≥ 15% of runtime for a story about real companies) | 5%; none from 1:00 to 3:00 or from 4:00 to 6:30 |
| one family's share of any 2 min window | ≤ 45% (diagram chapters may reach 55%) | document 4 in a row at 5:54–6:16 |
| `hero_field` | ≤ 1 per 45 s and ≤ 1 per act as a text-only card | 19 cards |
| same component back to back | only as a chain (diagram), a carry, or a sequence | 10 violations |
| same on-screen text twice | only as a `callback`, ≥ 90 s apart, with a new treatment | 4 violations |
| camera | ≥ 50% of non-footage beats have a designed move: push, dolly, pan, carry or sequence (micro-drift does not count) | 0% |
| ground changes (navy / paper desk / accent field / full-bleed picture) per 60 s | ≥ 2 | 1 in most middle windows |
| composition slot (left-weighted, right-weighted, centred, full-bleed, split) | never the same slot 3 beats in a row | doc quotes always sit left with the paper right |

**C. Hold caps** (seconds the picture stays without a *meaningful change*, not per beat):

| move | cap |
|---|---|
| hero | 4.5 |
| doc | 7, with a second sweep or camera travel required beyond that |
| still | 6 |
| plate | 6 |
| chart | 9, with a build |
| diagram | 12, with a state, focus or punch change at least every 6 s |
| footage | 8 |

**D. Motif rules: good repetition versus bad.**
- GOOD: **the evolving diagram**. It appears on screen once per act as `diagram_full`, and otherwise as
  `diagram_punch` or `diagram_change`. A diagram shot must *change something* (a state, a focus, an accent or a
  value), or it is not allowed. The test is "would a viewer notice the difference between this frame and the
  previous diagram frame?", measured with dHash/SSIM on the settled frames (check V3).
- GOOD: **the running ledger**, chapter stamps, the "DAY n" counter **if n advances** or the frame visibly ages.
- GOOD: a **callback** to an earlier shot, but only with evolution: the same quote with a different highlight, the
  same plate at a different time of night, the same portrait after the event.
- BAD: the same asset again. Exact reuse is already blocked. Near-duplicates must be blocked too: CLIP ≥ 0.85
  within 3 min, for example the three empty check-in counters (P7).
- BAD: the same text twice without a change. In v8 the "full discretion" quote appears 3 times, the Kirby quote
  twice in a row, and "Partner buys 15K miles" twice.
- BAD: the same composition recipe. 8 of the 9 plates share one recipe (see §7).

---

## 4. Script-to-visual intelligence: the shot planner

### 4.1 Today

The mapping is entirely manual. `make_v8.py` declares 85 `Shot`s anchored to hand-typed phrases (`at("...")`, with
hand `lead` values), each with a hand-picked component, props, syncs, foci, `hide`/`reveal`/`light` lists and
transitions. The repo's automatic path (director LLM to `ShotList` to `grammar.realize`) is a single prompt with
rules in prose ("a few mechanisms per video at most, never two in a row"). It does not know the diagram spec,
the evidence captures or the real-asset inventory, and nothing enforces budgets. v8 shows the ceiling of hand
authoring; the director shows the floor of prompt-only planning. The gap is a **planner that reasons over typed
inputs and optimises a sequence**.

### 4.2 Design: `studio/planner/` (new stage)

```
inputs                                      outputs
──────                                      ───────
script.beats   (role, act, turn markers)    ShotPlan: [PlannedShot{
words.json     (alignment)                      id, start, end (word-snapped), move (vocabulary §3.2),
facts/claims   (figure, unit, source id)        component + props (validated), syncs (derived),
evidence       (captures: page, span, bbox)     transition/carry/sequence, camera,
assets         (real library: entity, kind,     reason: str,                     <- why this, why now
                literalness, w/h, licence,      alternatives: [(move, score, why_not)],
                CLIP vec, used_by)              costs: {relevance, variety, continuity, budget}}]
diagram spec   (states, element ids, labels,  + PlanReport: budgets per window, violations=[], spend
                aliases, trigger phrases)
style library  (card, plate recipe, palette)
channel bible  (budgets, accent, grounds)
```

**Step 1. Visual units.** Split the narration into units of 2.5–7 s at clause boundaries: pause ≥ 180 ms or
punctuation, from words.json. Long sentences split at their verb. Every unit inherits the beat role (hook, setup,
explain, evidence, turn, reveal, payoff, callback) and the act.

**Step 2. Intent extraction.** One cheap LLM call per act, constrained by a schema, plus deterministic matchers.
Every field must cite word indices.

| field | how it is filled |
|---|---|
| `entities` | named things from the real-asset library and diagram element aliases (string plus alias match) |
| `figures` | spoken numbers (`cut_qc.spoken_numbers`), joined to facts with sources |
| `quote_match` | the best evidence span by fuzzy match against captured pages (`filing._fuzzy_find`); the narration *reads* (sim ≥ 0.8) or *paraphrases* (0.5–0.8) |
| `mechanism_event` | a verb from a closed list (moves, sweeps, owes, pledges, locks, drops, doubles...) whose subject or object is a diagram element; maps to the diagram state whose `trigger` mentions it |
| `abstraction` | concrete, mechanism, magnitude, consequence, emotion or time |
| `purpose` | from `annotate` (explain, evidence, reveal...) |
| `energy` | from the beat role, then the turn markers |

**Step 3. Candidates.** Each vocabulary move has an **eligibility predicate** and a **relevance score**. The rules
that decide between document, diagram, photo, plate and hero number:

| when the unit... | best move | never |
|---|---|---|
| reads a filing verbatim (quote_match ≥ 0.8) | `doc_pull`, timed so the highlighter sweeps on the spoken words; captions are **suppressed** for the span (the quote is the caption) | a doc pull for a paraphrase: the screen and the voice disagree (W3) |
| paraphrases a filing (0.5–0.8) and the claim is contestable | `doc_page_scan` to the line, highlighter on the *key noun* only | |
| names a real company, place or person, and an asset with literalness ≥ 0.7 exists | `footage_full`, else `photo_print`, else `portrait_frame` | a plate (generated honesty) |
| states a mechanism event | `diagram_change` (land on the verb's object) | a full diagram when the previous diagram shot was < 20 s ago and no state changes |
| refers back to a diagram element without a change | `diagram_punch` or **cut away** (a punch-in at most every other mention) | |
| speaks a key figure (the claim's headline number) | `ledger_post`; `hero_field` only if it is the act's single biggest number | a hero card for a secondary figure |
| compares 2–3 magnitudes | `scale_compare` (true scale) or `chart_versus`; for ≥ 3 parallel entities with figures, a `comparison` table (P9) | delta bars hanging from a baseline |
| states a proportion or rarity ("1 in 7 never redeemed") | `count_unit` | a pie chart |
| describes a private event no camera saw (a boardroom, a phone call), with purpose emotion or establish | `plate_scene`, ≤ 1 per 2 min | a plate for a mechanism or a figure |
| is abstract (no entity, no figure, no mechanism): a consequence or thesis line | **visual metaphor** (below), else `callback` or `black_beat` | a text-only card held > 3 s |
| is a reveal | `black_beat` (0.4–0.8 s) then the payoff move; payoff held ≥ 2.5 s; `reveal_delay` from grammar | showing the answer before it is spoken (C3) |

**Step 4. Sequence optimisation.** Beam search (width 8) over units, with:
- cost = −relevance
- + variety penalties (§3.2 B, computed incrementally over sliding windows)
- + hold-cap penalties
- − continuity bonuses: carry when consecutive shots share a figure or face; a sequence when 2–4 consecutive stage
  scenes share a topic; a diagram chain;
- + budget (generation spend);
- hard constraints: no asset reuse, eligibility, honesty, legal (licences).

This is about 300 lines of deterministic code. It is the piece that makes variety a *property of the planner*
rather than a hope.

**Step 5. Realisation.** Derive the syncs:
- `land` on the first token of the spoken figure;
- `highlight` on the first spoken word of the highlight span;
- `reveal` on the first mention of each diagram element label. This makes the first-appearance build (C6) automatic.

Then run `grammar.realize` (J-cuts, cameras, reveal holds; extend it for Stage beats) and `motion.carry`/`sequence`
proposals. The cut point is the unit start minus the move's entry length, which `cut_qc.transition_length` already
knows.

**Step 6. Explain itself.** Every shot carries `reason`, for example:

> "unit 41 reads 8-K p.3 verbatim (sim 0.86) → doc_pull; captions off 3:58.2–4:03.9; doc share in window 2:00–4:00
> is 31% (cap 45%)"

It also carries the top two rejected alternatives with `why_not`. The owner reviews **reasons**, not 85 shots.

### 4.3 Visual-metaphor generation

Metaphor is where premium channels separate from slideshows. Kurzgesagt draws the idea; Vox and Harris *build* it on
the desk. The rules:
1. **One metaphor family per episode**, chosen at script time, not per line. For ep01 it is **the pawn shop**: a
   pawn ticket, a pawnbroker's ledger, a redemption window, an unredeemed-goods shelf. The title already says
   "pawned". Every abstract line borrows from that family, so metaphors accumulate instead of scattering. v8 had
   a pawnshop plate, a drinks-cart dollar, a vault door and a bedroom: four families, none recurring.
2. **Structure-mapping test.** A metaphor must map the claim's *relation*, not its noun. For "the lenders get paid
   before you", the pawn ticket's stub torn off and handed to the bank before the customer gets the item maps the
   priority relation. A "bank building" maps only a noun. The LLM proposes (source, target, relation); a judge
   asks, from the picture description alone, "what is being claimed?" and must recover the relation.
3. **Prefer coded metaphor objects over generated scenes.** The ticket, the ledger and the redemption window can be
   SVG objects in the diagram's line language, so they animate, carry and evolve. Generated plates are for places
   and moods.
4. **Budget:** ≤ 1 metaphor beat per 45 s, and never two different metaphors in a row.

### 4.4 Cadence: cuts versus held shots

- **"Change every 2 s, cut every 4–7 s."** Top explainer channels cut less often than people think (Wendover's
  explain sections run 5–8 s average shot length) but *something changes* every 1.5–2.5 s: a build step, a
  highlight, a camera move. The planner schedules **change events** inside held shots (diagram reveals on element
  mentions, second highlight sweeps, a camera push on the land word). QC measures them (check V2).
- By role:

  | role | shot length |
  |---|---|
  | hook | 1.5–3 s cuts, real footage first, the viewer implicated by 0:20 (W1) |
  | explain | 5–9 s with internal builds |
  | evidence | 4–7 s |
  | turn or reveal | black beat, then a 3–5 s hold with a push |
  | act end | diagram_full recap, 6–10 s, slow pull-out |

### 4.5 When the diagram changes state

1. A state changes only on a **mechanism event** (§4.2, step 2) that names an element. The land is on the
   element's word.
2. **One** state change per diagram shot, and ≥ 15 s of narration between state changes (otherwise merge them).
3. **Relevance fading** (C5): elements not named in the last 20 s and not in the current state's diff drop to 15%
   opacity. The accent goes on the element the sentence is about.
4. **Full view** appears once per act and as the final recap. Otherwise use punch-ins at ≥ 1.3× zoom. Every label is
   ≥ 32 px *after* zoom, with figures ≥ 64 px (the spine rules, applied to every diagram).
5. **Evidence sandwich.** The pattern is diagram change, then the document or footage that proves it, then back to
   the diagram with the change already applied (a carry from the doc's highlight to the diagram element). This
   replaces "pipe, doc, pipe, doc" without connection.
6. A diagram shot with no visible change from the previous diagram shot is **not allowed** (QC check V3).

---

## 5. Composition and legibility

Measured where possible. Read the 1080p numbers against a 6.1" phone in landscape, where 1 px at 1080p is about
0.07 mm. A comfortable minimum cap height is about 1.7 mm, which means **≥ 32 px font size for anything the VO
refers to, and ≥ 48 px for figures**. That is the spine rule; it should be the house rule.

| # | Defect | Where (image) | Fix |
|---|---|---|---|
| L1 | The pipe uses the top 55% of the frame. Labels are 22–30 px pre-scale; the bottom 40% holds only the caption. | `defects_a.jpg` top-left (s23); `v8_200-270s` | Fit the drawing to the 90% safe area *above the caption band*; enforce the ≥ 32 px rule for `money_pipe` (port it to `SpineDiagram`) |
| L2 | Delta bars hang from a top rule. The small value is a sliver, the accent value is dimmer than the grey one, and 50% of the plot is empty. | `defects_a.jpg` top-right (s29), `defects_b.jpg` bottom-right (s64) | `chart_versus`: horizontal bars from a zero line, both values ≥ 96 px, bars ≥ 120 px thick, or `scale_compare` |
| L3 | Three pipe copies at 25% scale, about 8 px labels, wrong labels | `defects_a.jpg` bottom-left (s62) | `diagram_compare` in summary form: a logo, the borrowed figure and one pipe, at ≥ 0.4 scale |
| L4 | The doc quote holds 35% of the frame. The paper prop is decoration (unreadable by design). Quote and caption are two competing texts. | `defects_a.jpg` bottom-right (s10) | The quote at 64–72 px filling 60% of the width; captions suppressed while the narration reads the quote; the paper prop in the background, or animated as a `doc_page_scan` |
| L5 | Photo prop left, title right, about 40% empty navy. The subject is off-literal (a kiosk "E" for MileagePlus). | `defects_b.jpg` bottom-left (s09) | A 2-up layout or a larger print (≥ 55% width); literalness ≥ 0.6 or no shot |
| L6 | Text-only cards at about 8% occupancy, held 6–9 s ("THE CLOCK", "THE BORROWER") | v8 sheet s17, s33, s54, s74 | Chapter stamps ≤ 2 s; otherwise give the word an object (a clock *is* the ledger's date column ticking) |
| L7 | Captions are the largest type: 66 px, with vermilion keywords | every frame; `Captions.tsx:128` | 48–52 px cream, weight-only emphasis, in a fixed band; the graphic's key text ≥ 1.3× the caption height |
| L8 | Two oranges | `defects_b.jpg` top-left (s16) | A single token (§2.4) |
| L9 | A plate's dark third is never used | `plates_v8_mean_composition.jpg`; s32 in the v8 sheet | Either compose plates full-frame, or render the line's key fact in the quiet zone (the style card's own promise) |
| L10 | Ghosted pre-land figures look like errors | s19, s22, s26b | Show the pill or kicker alone until `land` (C3) |
| L11 | Exit labels collide; the pipe accumulates | `v8_200-270s` frames at +6 s to +22 s | C4, C5 |
| L12 | Chapter tag and bug are about 11–13 px | all frames | Fine as chrome; do not put information there |
| L13 | Ep02's Forever Scale is the positive benchmark: the drawing fills about 70% of the safe area, money ≥ 64 px, one accent element per state | `out/ep02/forever_scale_sheet.jpg` | Make this the bar for every diagram |

Motion legibility:
- Micro-drift and dust motes run everywhere. That is fine, but it is not *meaning*.
- The pipe's dotted flows are thin (about 4 px dots). At 720p on a phone they read as a texture. Flows should be
  ≥ 10 px, and pipe thickness should vary with flow, which STAGE.md promises.
- Count-ups that show their start value (C2) are a motion-legibility bug, not a styling issue.

---

## 6. QC coverage

### 6.1 What is caught today

| check | catches | misses or misfires |
|---|---|---|
| `empty_graphics`, `blank_entry` | a graphic missing content; a slow first frame | 8 false criticals on deliberate text cards; caught 1 of the ~8 blank entries a critic saw (Q3) |
| `short_shots` | < READ_MIN | nothing about *long* static holds |
| `asset_reuse`, `visual_reuse` | the same media file or near-identical media frames | graphics skipped; text repeated on screen; semantic near-duplicates (three counters) |
| `graphic_layout_findings` (fill, legibility, skinny bars) | kit charts | **Stage charts and all Stage scenes exempt**; the diagram exempt unless it is `spine_diagram` |
| `number_sync` | a spoken number not on screen | non-numeric terms; figures shown *early* (spoilers) |
| `caption_burn`, `caption_timing` | captions present and in step | captions colliding with graphics; caption-versus-quote conflict |
| `document_hold`, `motion_artifacts` | documents that never settle; generated-clip morphing | |
| `diagram_layout.layout_errors` | ≥ 32/64 px, cut words, collisions, ≥ 60% subject fill, word budgets for `spine_diagram` (strong) | not applied to `money_pipe` or any other component |
| vision QC (haiku, per beat) | relevance, contradiction, legibility, slop, taste | no provenance (it called licensed 1956 film "AI slop"); no component semantics (the doc paper prop flagged as illegible 9×); single-beat view, so it is blind to repetition and monotony |

### 6.2 New checks (deterministic first; vision only where pixels cannot answer)

Plan-level checks run before render, in about a second, and block the render on a hard violation.

| id | check | implementation |
|---|---|---|
| **V1** | `variety_budget`: every rule in §3.2 B and C | Prototype: `out/audit/prototypes/variety_lint.py`. Map component to family to move. Sliding 60 s and 120 s windows over `plan.beats`. Runs, shares, hold caps, the hero-field rate, camera share and ground changes. On v8 it finds 45 violations. |
| **V4** | `text_repeat`: the same on-screen text twice | `difflib` ratio ≥ 0.85 over every text prop (quote `text`, hero `text`, titles). Allowed only when the beat is marked `callback`, ≥ 90 s apart and with a changed highlight. |
| **V5** | `asset_semantic_dup`: near-duplicate subjects | CLIP (or SigLIP) embedding per still or footage poster frame, cached in the real-asset library; cosine ≥ 0.85 within 180 s is major. The embeddings already exist in `real_library` ranking. |
| **T1** | `type_floor`: one legibility rule for every component | Have the renderer write a per-beat **layout sidecar** from `stills.mjs`: `getBoundingClientRect` of every text node at the settled frame, with font size × the transform scale. Rule: any word in the narration window ≥ 32 px, any figure ≥ 48 px. The sidecar also feeds T2 and T3. It is the single highest-leverage QC investment (also Q7). |
| **T2** | `caption_collision` | From the T1 sidecar: the caption box rect against component text and shape rects. Any overlap is major; a gap < 24 px is minor. |
| **T3** | `hierarchy`: the caption should not outrank the graphic | The tallest graphic text node height must be ≥ 1.3 × the caption cap height on graphic beats. Catches L7. |
| **T4** | `palette_discipline` | From the plan: every hex in props, palette, caption style and stage must be in the bible token set. From pixels: k-means (k = 6) on the settled frame in Lab; any cluster with chroma > 25 that is not within ΔE 8 of the accent is flagged. Catches the two oranges. |

Render-level checks are cheap pixel work on the low-res stream that cut_qc already decodes (`low_stream`).

| id | check | implementation |
|---|---|---|
| **D1** | `darkspace`: picture-area occupancy | Prototype: `measure.py`. Excluding the caption band and chrome, occupancy = the share of pixels with \|RGB − stage base\| > 60. Use the settled frame per graphic beat, and also the share of all frames. Thresholds: a graphic beat < 20% is major (unless it is a declared `chapter_stamp` ≤ 2 s); the whole cut > 30% of frames under 25% is major. The content bbox (2nd–98th percentile of ink) < 50% of the area is minor. |
| **D2** | Stage chart fill and skinny bars | Reuse `find_bars` and `bar_geometry` on Stage `bar_chart`/`comparison` beats (remove the exemption), against the stage ground instead of paper. |
| **D3** | `static_hold`: no change for too long | Per beat, the longest run of frame-diff below a micro-drift floor (calibrate on a plate with only drift: about 0.6 mean abs on 320×180) must be ≤ the move's hold cap from §3.2 C. Change events = peaks in the diff curve above the floor; require ≥ 1 per 2.5 s in explain sections (V2: `change_cadence`). |
| **D4** | `spoiler` (pre-land) | OCR the beat's entry frames (+3, +15, +30) and look for the hero value or highlight text *before* its `land`/`highlight` sync frame. A full-size figure visible > 0.5 s before the word is major. Generalises C3. |
| **V3** | `diagram_no_change`: a diagram shot identical to the last one | dHash plus SSIM between the settled frames of consecutive diagram beats; SSIM > 0.95 with no state, focus or accent change in the props is major. |
| **M1** | `monotony_window` | Per 30 s window, cluster the 4×4 colour signatures of 2 fps frames (threshold 12 mean-abs). < 3 distinct looks, *and* luma SD < 12, *and* no footage, is major. On v8 it fires on 2:00–2:30, 2:30–3:00, 3:30–4:00, 4:00–4:30, 6:00–6:30 and 6:30–7:00 (`measure.py` table). |
| **S1** | `term_sync`: onset sync for any landed text | Q2, made concrete. For each `land`/`highlight`/`reveal` target text, find its first mention in words.json with `cut_qc._phrase_time`. Lead > 1.5 s is a spoiler; lag > 0.8 s is late. The plan has the targets; no OCR is needed. Add OCR verification only for the first frame the text is legible. |
| **S2** | `dual_text`: screen text versus VO conflict | When a doc quote or text card with ≥ 6 words is on screen *and* captions are burned *and* the similarity between the narration window and the screen text is < 0.6, flag a two-text conflict. Fix: read the quote verbatim, or suppress captions for the span. |
| **P1** | `plate_gate` (before a plate is ever placed) | (a) OCR on the plate must return nothing (no text); (b) face boxes (OpenCV DNN) must not touch the frame border (the cropped head in s31); (c) a composition signature (luma thirds plus a lamp-blob position): ≥ 3 plates in one episode with the same signature is major; (d) CLIP similarity to the style references < 0.92, which catches reference leakage (5 of 9 in take0); (e) vision is used **only** for "figures floating or at inconsistent scale" and "does the picture state the claim", with provenance passed in. |

Vision-model fixes:
- Pass provenance (real or generated, licence) and component semantics ("the paper on the right is a texture;
  judge the retypeset quote") into the prompt. That removes about 11 of v8's false positives.
- Add a **sequence-level** vision pass: one call per 60 s window on a 12-frame settled-frame sheet, asking only
  about repetition, monotony and "would a viewer feel this is a slideshow?". It costs about $0.01 a window with
  haiku. This is the one place vision is needed for variety, because pixel clustering cannot tell "same template,
  different meaning" from "same thing again".

---

## 7. Generated imagery: the Lamplight-vector plates

### 7.1 Verdict

They are **competent, cohesive and generic**. Technically they are not slop: there is no melted geometry, they are
on-palette, and the night range is right. But they are slop in the *taste* sense: the look is instantly recognisable
as 2025–26 image-model "cozy editorial flat", and they are deployed as mood filler. The evidence:
- **One recipe, 9 times.** 8 of 9 have an empty dark left third (luma 37–42 versus 53–97 in the other thirds), one
  lamp as the brightest object, and a night window with a lit-square grid. The pixel mean of all nine
  (`out/audit/plates_v8_mean_composition.jpg`) is a coherent picture: lamp top-left, window band, lit table
  bottom-right. That is how much they share.
- **No information.** Vision QC scored s71 and s72 at relevance 3–4/10. The bedroom ("asleep"), the walking suits
  ("went home") and the woman with a tablet ("phone_you") illustrate the *nouns* of the line, not the *claim*.
- **Character tells.** Figures float off the floor plane and change scale within a frame (s31: three figures, three
  scales, one standing on nothing, one head cropped at the bottom edge). The "minimal" faces get noses and brows.
  Stock clichés appear: the fedora-and-overcoat pawn customer and the moustached pawnbroker.
- **Reference leakage is systematic, not a one-off.** The trial saw the press hall inherit the vault. The v8 first
  take put the gate set (seats, planes, check-in desk) behind the pawnshop, the till, the signing and two others:
  5 of 9. The `pick_references` rule handles vault leakage only.
- **Animation:** depth parallax with seams and lamp flicker is pleasant but small. It reads as "Ken Burns plus".

### 7.2 What would raise them (in order of payoff per dollar)

1. **Restraint and information.** At most 1 plate per 2 minutes. A plate must carry the episode's metaphor family
   (§4.3). For ep01 that means a pawn ticket in the till, the redemption-window queue, or a shelf of unredeemed
   tagged "miles". Its quiet zone must hold the line's key fact, rendered by the renderer, or the plate is composed
   full-frame. This costs $0.
2. **Composition variety by brief, not by luck.** Add `composition` to the plate brief, chosen from:
   - over-the-shoulder;
   - top-down desk;
   - extreme close-up on an object (a hand, a ticket, a card);
   - isometric cutaway;
   - silhouette against a window;
   - split diptych.

   The planner rotates them (never the same composition twice per episode), and the gate in check P1 (c) enforces
   it. Also add a **day/dawn variant** of the card for acts that are not about secrecy.
3. **A cast.** One designed viewer-surrogate ("the member": a fixed silhouette, coat colour and haircut) and one
   designed "the bank" figure, each with a character sheet (front, three-quarter, back, 4 poses) generated once
   and used as a reference. People are what make Kurzgesagt and OverSimplified plates feel authored. Seedream's
   multi-reference identity hold is the best measured: img.ly's identity benchmark gives Seedream 5.0 Pro 4.86/5,
   against 4.44 for GPT Image 2 and 3.89 for Nano Banana Pro.
4. **A vector lane** (the big one). Generate the hero objects and simple scenes as **SVG** with Recraft V4.1
   (`text-to-vector` $0.08; custom style from 1–10 reference images; see `GENERATION_MODELS.md §1a`), or vectorise
   rasters (`recraft/vectorize` $0.01–0.04). SVG layers can be *rigged* in Remotion: a door swings, a ticket tears,
   the lamp actually switches off on the word. That is real animation tied to the script, in the same line
   language as the diagram, which no depth split can give. Plates then stop being a different visual language
   from the diagram.
5. **A house LoRA, but later.** Once 40–60 *curated and hand-corrected* plates exist (cast plus compositions),
   train a style LoRA on an open base. Qwen-Image (Apache-2.0) is the licence-safe choice; FLUX.2 [dev] has the
   bigger ecosystem with the weight-licence caveats in `LORA_TRAINING.md §1`. Do not train on today's nine: that
   would freeze the generic recipe into the weights. The existing E1 runbook (`docs/LORA_E1_RUNBOOK.md`) is the
   right vehicle.
6. **Generated motion for 1–2 hero shots an episode**, image-to-video from a plate:
   - hosted: Kling, Seedance, Veo-class;
   - open weights: MiniMax H3, the top open-weight image-to-video model on both the Arena (Dec 1, 2026) and the
     Artificial Analysis boards (Elo ~1185); then LTX-2.5.

   Use it only where motion *is* the point (the doors closing, the walk home). Not as wallpaper.

### 7.3 Model landscape (Dec 2026)

This is search-snippet evidence only, because `artificialanalysis.ai` is not on this session's network allowlist.
Verify on the live boards before acting.

| Need | Pick now | Evidence |
|---|---|---|
| Raster plates, style held across a batch | **Keep Seedream 5.5** ($0.02 per 2K via OpenRouter) | Strongest measured identity and spatial consistency across multi-round edits (img.ly; Decrypt). Seedream 5.0 Pro is about #15 by AA Elo (~1079), so it is not the raw-quality leader, but quality is not the bottleneck: direction is. |
| Raw quality ceiling or tricky prompts | GPT Image 2 (high) | Leads the AA text-to-image arena (Elo ~1339 in one snapshot; snapshots disagree) |
| Open weights, self-hosted | HiDream-O1-Image-Dev, ERNIE Image, Qwen-Image 2.1 (Apache-2.0, LoRA base) | AA open-weights board: Cosmos3-Super ~1230, HiDream-O1 ~1187, ERNIE Image ~1167, Qwen-Image-2.1 ~1035 |
| Vector, animatable | Recraft V4.1 vector plus custom style | GENERATION_MODELS.md §1a |
| Style transfer onto existing art | Qwen-Image-Edit-2511 plus a style-transfer LoRA | the QwenStyle report (arXiv 2601.06202): staged LoRA training gives good style similarity with content preserved |
| Image-to-video, open | MiniMax H3; LTX-2.5 | Arena i2v (open-source filter, Dec 1, 2026); AA i2v board |
| Image-to-video, Wan | Wan 3.0's open-weight status is unclear; Wan 2.1 I2V-14B is open | MarkTechPost Nov 2026; HF model card |

Sources:
- [Artificial Analysis text-to-image leaderboard](https://artificialanalysis.ai/text-to-image/arena/leaderboard-text)
- [Artificial Analysis Qwen-Image page](https://artificialanalysis.ai/image/explore/model/qwen_qwen-image-plus-2601)
- [AIMultiple text-to-image benchmark](https://aimultiple.com/text-to-image-models)
- [img.ly consistency benchmark](https://img.ly/ai-benchmarks/findings/consistency/)
- [Decrypt: Nano Banana 2 vs Seedream 5.0](https://decrypt.co/359700/image-ai-leap-google-bytedances-latest-models)
- [Linearity same-prompt comparison](https://www.linearity.io/blog/ai-image-models-compared/)
- [Arena image-to-video, open source](https://arena.ai/leaderboard/video/image-to-video?license=open-source)
- [Artificial Analysis image-to-video](https://artificialanalysis.ai/pt/video/leaderboard/image-to-video)
- [MarkTechPost: video models 2026](https://www.marktechpost.com/2026/11/13/best-ai-video-generation-models-2026/)
- [LTX: open-source video models](https://ltx.io/blog/best-open-source-video-generation-models)
- [QwenStyle (arXiv 2601.06202)](https://arxiv.org/html/2601.06202)
- [Qwen-Image-Edit-2511 StyleTransfer LoRA](https://huggingface.co/Zaytron40k/Qwen-Image-Edit-2511-StyleTransfer-LoRA)

---

## 8. Order of work (visual side only)

1. **The layout sidecar from the renderer (T1)**, then T2, T3, D1, D2 and D4 in cut_qc, and V1 and V4 as the
   pre-render plan lint. This takes about 2 days, and from then on every complaint the owner has made is a
   number.
2. **Tokens from the bible (§2.4)** and caption restyling (L7, L8). Half a day.
3. **The planner (§4)** behind the existing `ShotList` schema: units, intent, candidates, beam search, reasons.
   Add `spine_diagram` (and retire `money_pipe` into a spec) to the vocabulary. One week. Then delete the hand shot
   list from the ep01 build and regenerate v9 from the planner, as the acceptance test.
4. **New moves that kill darkspace:** `ledger_post` (the running ledger), `chart_versus`/`scale_compare`,
   `count_unit`, `doc_page_scan`, `diagram_punch` with relevance fading, and the paper-desk ground. 3–4 days.
5. **Plates:** restraint rules, composition rotation, the cast sheet, the P1 gate, then a Recraft vector trial (10
   objects, about $1) against Seedream for the metaphor objects.
6. **Footage-first sourcing** (S1) so the "moving real footage ≥ 15%" budget is satisfiable. Without it the planner
   will correctly refuse to fill windows, which is the right failure.
