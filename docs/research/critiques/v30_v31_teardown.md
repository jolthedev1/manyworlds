# Teardown: v30 / v31 ("United: a bank that happens to fly")

Reviewer stance: senior documentary editor / creative director, adversarial, didn't see how these were made.
Inputs: `out/v30/v30.mp4` (30.6 s), `out/v31/v31.mp4` (41.0 s), and the matching SRTs.
Evidence: `out/critique/` holds contact sheets at 2 fps (`v30_cs1-3.jpg`, `v31_cs1-4.jpg`), full-res frames (`full/`), and crop strips (`v30_*_strip.png`).
Method: ffmpeg scene detection (thresholds 0.03 / 0.08 / 0.2), 2 fps frame dumps, consecutive-frame mean-abs-diff for motion, ebur128, 100 ms RMS envelope, and FFT of the gaps between VO lines.

---

## 0. Measurements

| | v30 | v31 |
|---|---|---|
| Duration | 30.6 s | 41.0 s |
| Shots | 9 | 12 |
| Mean shot length | 3.4 s | 3.4 s |
| Shot lengths (s) | 4.1, 2.0, 3.4, 3.9, 1.5, 1.4, 5.3, 4.0, 5.1 | 4.9, 1.0, 1.1, 1.4, 4.5, 1.8, 4.0, 4.2, 1.4, 1.4, 5.6, 4.3, 5.4 |
| VO words / rate | 72 words, about 144 wpm | 85 words, about 127 wpm |
| Integrated loudness | -14.3 LUFS, LRA 3.2 LU | -14.8 LUFS, LRA 4.7 LU |
| Bed between VO lines | about -35 dBFS RMS, a 62-65 Hz drone and its harmonics | about -29 dBFS RMS, the same drone with root moves (65, 82, 73, 65 Hz) |
| SFX on cuts | none detected (no transients at any cut) | none on cuts; one decaying hit at 35.7 s |
| Ending | audio drops from -39 to -65 dB at 30.0 s, then 0.6 s of digital silence | hard stop at 40.35 s, then 0.65 s of silence |

The average shot length looks fine on paper (3.4 s sits inside the 2-4 s explainer norm). That average hides the real problem: every shot has exactly one event, a slow eased push-in, and the same motion curve every time. Frame-diff shows the identical ramp in every shot: about 3, then 7, then 4 per 0.5 s. In two places the picture is frozen solid: v30 22.5-25.0 s and v31 32.5-35.0 s, where the diff is 0.1-0.3. Top channels hit 2-4 s with several beats inside each shot: map moves, highlight sweeps, text builds, archival zooms onto details. This cut has 9 beats in 30 s. A Wendover cut of this script would have 20-25.

---

## 1. Ranked problems

Severity: **KILLS** = viewers leave or the channel loses credibility; **HURTS** = drags retention or reads as amateur; **POLISH**.

### 1. The hook is a cliché and the actual hook is buried 20 seconds in. KILLS (both)
- v30 0.0-4.0 s: "In the spring of 2020, United Airlines had a problem." Every viewer already knows airlines had a problem in spring 2020. That gives them zero new information and no curiosity gap. The picture is a static wide of a boneyard with no text, no United identity, and no human (`out/critique/full/v30_0.0.png`).
- v31 0.0-8.4 s: 4.9 s of three posters on a beige wall, then "Yosemite. Hawaii. New York." That's nostalgia with no stakes. The first real information arrives at 8.4 s. On YouTube that is two scroll-aways.
- The paradox that makes this video worth watching ("the frequent-flyer program was worth more than twice the whole airline") lands at 19-25 s (v30) or 28-35 s (v31).
- **Fix:** open on the paradox. For example: "In June 2020, United told its lenders that its frequent-flyer miles were worth $22 billion. The entire airline, planes included, was worth about ten." Then cut to the boneyard as the "how is that possible" beat. The first frame should be the number, or the image that carries the number.

### 2. Aviation errors that the comments section will crucify. KILLS (credibility)
- v30 4.1-6.1 s / v31 12.9-14.7 s: one wing carries **three engines** (`out/critique/full/v30_5.0.png`). No airliner has that. The engines also seem to sit in sand at ground level.
- v30 25.5-30.6 s: the payoff "flying bank" has its gear hanging down in cruise, a box fuselage, and a tail fin floating detached behind the wing (`full/v30_28.0.png`). The surrealism is acceptable here, but combined with the wing shot it reads as "the AI doesn't know what a plane is".
- No aircraft carries United livery or any recognisable type, so the boneyard could be any airline. (`full/v30_0.0.png`)
- **Fix:** run an anatomy and domain QA pass with a VLM using a checklist (engine count per wing, gear state versus phase of flight, livery). For hero aircraft, use real archival or press photos (United's newsroom, Wikimedia, the Victorville and Roswell storage photos from 2020), not generated images.

### 3. Every frame is the same "mid-century gouache, orange and navy, golden hour" AI house style. HURTS, close to KILLS
- All 9 v30 shots share one palette, one value structure (warm light at upper right, navy shadow at lower left), one lens (wide or medium, eye level), and one brush texture. Contact sheets: `v30_cs1.jpg`, `v30_cs2.jpg`.
- In 2026 this exact look is the most common faceless-AI-channel aesthetic. A viewer pattern-matches it to "AI slop" within two shots.
- No close-ups. No documents, hands, faces, screens, maps, real logos, or real dates on screen. That evidentiary texture is what makes Johnny Harris, Wendover, and MagnatesMedia believable.
- **Fix:** at least 40% of shots should be evidence: the actual 8-K filing with its $21.9B line highlighted, the June 2020 headlines, a MileagePlus card, the stock chart, a map of the storage airports. Use generated illustration only for the metaphor beats. Vary shot scale on purpose (ECU, CU, wide) in a shot list.

### 4. Generated motion has morphing and identity drift. HURTS
- v30 16.2-21.5 s, scales scene: the two men in suits change shape over 5 s. Shoulders widen, a tie appears, head shapes change, and a stray orange speck appears next to a head at 21.0 s. Strip: `out/critique/v30_scales_figures_strip.png`.
- v30 6.1-9.5 s, furnace: the cash bundles in the chute re-form in place instead of falling. Bundles change count and orientation from frame to frame, so the money "boils" rather than drops (`v30_furn_strip.png`).
- v30 13.3-14.8 s: the seated man at the desk has a blank, featureless face (`full/v30_13.8.png`). That's a classic AI tell.
- The boneyard (`v30_bone_strip.png`), bank hall (`v30_hall_strip.png`) and temple (`v30_temple_strip.png`) are clean: no tearing at foreground edges. That's because almost nothing moves in them. The parallax is so timid it reads as a Ken Burns push.
- **Fix:** either commit to real motion (a falling-money simulation, figures that walk, a beam that tips) or lock the image and animate overlays. Don't use half-alive i2v that breathes. Add an automated temporal-consistency check (optical-flow residual or CLIP drift on masked people) that rejects shots above a threshold.

### 5. Visual metaphors are muddled and don't build. HURTS
- "Not the planes. The miles." (v30 13.3-16.2 s): a toy plane on a night desk, then a plane trailing orange dots over a European-looking village. The dots are not legible as "miles", and the village is not American. This is the key reveal of the script, and it gets 1.4 s on each image.
- Scales (16.2-21.5 s): the loyalty program is drawn as a **sack of money**, not as miles, cards, or points, so the metaphor changes mid-sequence. The scale is static: the heavier side doesn't drop on the VO.
- Continuity: the "lenders" bank hall is daylight. Then a night office with a faceless man (who is he?). Then a night sky. Then a daylight library. No through-line object or character.
- **Fix:** pick one visual token for "miles" (for example a stylised MileagePlus card or a glowing orange point counter) and carry it through: it appears on the plane, it goes on the scale, it outweighs the plane, it becomes the bank. Make the scale actually tip on "twenty-two billion".

### 6. Sound design is effectively absent. HURTS
- The bed is a single low synth drone (fundamental around 62-65 Hz) sitting about 20 dB under the VO, with no rhythm, no melody, and no development. There are no ambiences (desert wind, furnace roar, marble hall reverb, footsteps), no whooshes, no risers, and no hits on the reveals. "The miles." (v30 14.9 s) and "about ten" (v30 24.2 s) get no sound punctuation.
- No silence beats: the gap before "The miles." is 0.13 s. The biggest twist in the script gets no breath.
- Both endings cut the bed dead: v30 goes from -39 to -65 dB at 30.0 s, and v31 stops hard at 40.35 s. There's no tail, no button, no sting.
- v31's bed is 6 dB hotter than v30's (-29 vs -35 dBFS in the gaps). Nothing sets bed level consistently.
- **Fix:** design sound in layers per shot: ambience plus spot effects plus transitions, with music that has a pulse (top channels cut to a beat). Duck the music 10-12 dB under VO with a fast release, and pull it out entirely for 0.5-0.8 s before the reveal line. End on a designed button: a hit plus reverb tail, with the music resolving.

### 7. Lower-third typography is weak and clashes with the card. HURTS
- v30 7.0-9.4 s: "$40M" is set in an orange Didone on a translucent dark box, in the lower left, covering the shoveling worker. "a day" is a thin grey sans at roughly 30 px that is unreadable on mobile and appears late (8.5 s). (`full/v30_8.5.png`)
- v30 19.0-21.4 s: the "$21.9B" tag in the same position covers the scale base, and the number is half-transparent against a cream floor.
- **Fix:** design a single typographic system: one display face and one support face, with fixed sizes and safe areas. Place numbers where the eye already is, at the focal object, not in a fixed corner. Minimum support text is 48 px at 1080p. Any word the VO says on a number ("a day") belongs at full weight in the same lockup.

### 8. The comparison card is the best-designed element, and it's still a dead slide. HURTS
- v30 21.5-25.5 s / v31 31.3-35.6 s (`full/v30_23.0.png`): the typography is clean and the bars are proportional (10/21.9 = 46%), which is good. But the counters roll up from $0, including a rolling "~$7B" (counting up to an approximate number is silly), and then the card sits **completely frozen for about 2.5 s**.
- It repeats a number the viewer just saw two seconds earlier on the scales tag, so there's no new information.
- **Fix:** make the card the scale. Show the two numbers on the two pans, or a stacked bar where United's market cap fits inside the MileagePlus bar about twice. Use one graphic, one reveal. Cut away the moment the comparison lands.

### 9. The script is tidy but thin, and the finance claim is soft. HURTS
- The payoff "An airline is a bank that happens to fly" is a well-worn line (the "airlines are credit-card companies with wings" take has been everywhere since 2020). There's no surprise left at the end.
- The script never says **what actually happened**: United raised $6.8B secured against MileagePlus. Without that, "offered them something strange" never resolves into a concrete deal.
- Appraisal against market cap compares a motivated appraisal of an asset with the market value of the equity, and ignores debt. Finance-literate commenters will point it out. The card's own source line hedges ("market value approximate").
- v31's "For nearly a century, United sold one thing: the trip" sets up a nice thesis (they sold trips, now they sell points), but the ending never calls back to the posters. That's a free payoff left on the table.
- **Fix:** add the concrete deal ($6.8B loan, collateral = MileagePlus). Add one line on *why* miles are worth that much: banks buy miles from United through co-brand cards. That's the real "aha". Reframe the comparison honestly ("more than the stock market valued the whole company") or use enterprise value. End v31 on a poster re-captioned "MileagePlus", which turns the callback into the punchline.

### 10. The real archival opening (v31) is staged like a Keynote slide. HURTS
- v31 0.0-8.4 s (`full/v31_1.0.png`, `full/v31_6.5.png`): three flat scans on a gradient beige "wall", with uniform drop shadows and no paper texture, glass, light falloff, or camera. Then three 1 s cuts to each poster alone, at nearly the same size, so it looks like a re-layout rather than a push-in.
- **Fix:** treat archival like a physical object. Use a real or 3D-staged surface (a table or a frame on a wall) with light, then push into a detail on each (the DC-6 in the Hawaii poster, the "UNITED AIR LINES" lettering). Let the push carry across the three words "Yosemite. Hawaii. New York." with a cut on each word into a detail, not onto a full poster.

### 11. VO pace is slow for the genre. POLISH-HURTS
- 144 wpm (v30) and 127 wpm (v31), against roughly 160-180 for Wendover, PolyMatter, and Business Casual. Combined with the uniform 0.15-0.3 s gaps between lines, there's no rhythmic contrast between fast runs and dead stops.
- **Fix:** direct the read with deliberate speed changes: fast through setup, a full stop before the reveal.

### 12. There's no frame worth putting on a thumbnail. HURTS (packaging)
- The best candidate is the temple-on-a-plane (`full/v30_28.0.png`). The concept is strong, but the composition is cluttered and centred, there's no contrast pop, and there's no United signal. The furnace (`full/v30_8.5.png`) is the second-best; it's dark and busy.
- **Fix:** design the thumbnail first, and make the video's hero shot match it. For example: a MileagePlus card or giant points counter outweighing a 777 on a scale, with "$22B > $10B". Use one subject, three colours, and readable text at 160 px wide.

### 13. Minor
- v30 21.5 s: the transition into the card shows a washed ghost of "$0.0" over cream for one frame. It looks like a render artifact.
- v30 26.0 s: the dissolve from the card into the temple leaves "$10B / stock market value" ghosting over the engines (`v30_temple_strip.png`, left panel). The dissolve is too long for content this different.
- Both videos keep 0.6 s of black-audio tail after the last line. There's no end card, so the result feels truncated.

---

## 2. What a top channel would do differently (one paragraph)

Johnny Harris or Wendover would open cold on the 8-K document, with the $21.9B line highlighted and the market-cap ticker beside it: "these two numbers shouldn't be able to exist at the same time." Then they'd cut fast (1-2 s) through real 2020 storage footage at Victorville and Roswell with an ambience bed, explain the co-brand-card money machine with one recurring custom graphic (a miles token flowing from bank to United and back), and land the scale beat as a single animated graphic that physically tips. They'd button the ending on a callback with a music hit. Most of the frames would be evidence. Illustration would be reserved for one or two metaphor moments, art-directed with a recurring token and actual animation.

---

## 3. The 5 highest-leverage changes to the production system

1. **Hook-first script gate.** The pipeline should refuse to render a script unless the first 2 sentences contain the core paradox or number and a specific open question. Score candidate hooks automatically (an LLM judge against a rubric built from top-channel cold opens) and keep the best of N. Also enforce a "payoff beat contains new information" check and a concrete-mechanism check (it must say *how*, here the $6.8B loan and the co-brand cards).
2. **Evidence-first shot planner.** For each VO beat, first try to source a real artefact (filing, headline, chart, map, archival photo or footage, product photo), and generate only when nothing real exists or the beat is explicitly a metaphor. Set a target ratio (for example at least 40% real or graphic, at most 60% illustration) and plan shot sizes (ECU/CU/MS/WS) so no two adjacent shots share a scale.
3. **Automated visual QA with rejection.** Every generated still and clip passes (a) a VLM domain checklist (aircraft anatomy, engine count, gear state, faces present and coherent, correct country or setting), and (b) a temporal-consistency metric on moving shots: masked optical-flow residual or embedding drift on people and objects. Failures regenerate automatically. That would have caught the three-engine wing, the faceless man, the morphing men, and the boiling cash.
4. **Multi-beat motion and graphics grammar instead of one push per still.** Replace "one image, one ease-in push" with a beat-timed motion template per shot: 2-3 events per shot (reveal, highlight, push to detail, overlay build), keyed to VO word timestamps. Build one recurring custom data graphic per video that physically embodies the comparison, and never allow a frozen frame longer than 1 s.
5. **A real sound-design layer.** Auto-place ambience per scene (from a tagged SFX library matched to the scene description), a whoosh or hit on every cut and reveal, and music with a pulse chosen per section, with tempo-aware cut snapping. Add sidechain ducking at a fixed spec (music -12 dB under VO, 50 ms attack and 300 ms release) and a "pre-reveal drop-out" rule, plus a designed ending tail. Normalise every deliverable to one bed-level spec so v30 and v31 can't differ by 6 dB.

---

## 4. Scorecard (1-10)

| Axis | v30 | v31 | Notes |
|---|---|---|---|
| Hook | 3 | 2 | Cliché opener; v31 adds 8 s of stakes-free nostalgia |
| Story / script | 5 | 5.5 | Clean structure and a good line count; thin mechanism, borrowed punchline; v31's thesis is better but has no callback |
| Visuals (stills) | 5 | 5.5 | Cohesive palette and competent compositions; generic AI house style; aviation errors; no evidence; v31 gets a bit for the real posters |
| Motion | 3 | 3 | Single eased push per shot, frozen card, i2v morphing on people and cash |
| Graphics / typography | 4 | 4 | Card is clean but static and redundant; lower thirds clash and are illegible |
| Sound | 2 | 2.5 | Drone bed, no SFX or ambience, no dynamics, hard cut at the end (v31 has one hit) |
| **Would I believe a real studio made this?** | **3** | **3.5** | It reads as a capable faceless-AI channel, not as Wendover or Johnny Harris. The palette and the "gouache plane" shots identify it as AI in under 5 s. |

Evidence index (all under `out/critique/` (local, not committed)):
- `v30_cs1.jpg`, `v30_cs2.jpg`, `v30_cs3.jpg`: v30 contact sheets, 0.5 s grid
- `v31_cs1.jpg` to `v31_cs4.jpg`: v31 contact sheets
- `full/v30_5.0.png`: wing with three engines
- `full/v30_8.5.png`: "$40M a day" lower third
- `full/v30_13.8.png`: faceless figure
- `full/v30_23.0.png`: comparison card
- `full/v30_28.0.png`: flying-bank payoff and thumbnail candidate
- `full/v31_1.0.png`, `full/v31_6.5.png`: poster staging
- `v30_scales_figures_strip.png`: figure morphing at 16.3, 17.5, 19.0 and 21.0 s
- `v30_furn_strip.png`: cash bundles re-forming
- `v30_bone_strip.png`, `v30_hall_strip.png`, `v30_temple_strip.png`: edge checks (clean, low motion)
