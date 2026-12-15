# Episode 01: what building it taught the studio

## What worked

- **Primary documents beat everything else we can make.** The filing on screen, with the sentence highlighted as the narrator reads it, was the strongest picture in the cut. It is also free, and the rights are clear (fair use, for commentary).
  - SEC filings render offline in Chromium.
  - Exhibits that exist only as images (slide decks) are found by OCR with a fuzzy match. RapidOCR misreads small type, for example "daily" as "daity".
  - A misquote raises instead of rendering.
  - Text must be legible on a phone, about 60 px tall at 1080p. That means rendering HTML in a narrow viewport (512 CSS px), so the sentence wraps and the camera can push in.
- **Word-anchored cuts.** Every shot starts at a phrase, not a timestamp. We re-voiced the whole script after critique (three lines changed), rebuilt, and every cut, highlight, drop-out and hit landed in the right place with no hand re-timing.
- **Self-hosted image-to-video.** Wan 2.2 TI2V-5B on a serverless worker-comfyui endpoint:
  - about $0.06 per 3 s clip, 2–3 min per clip, two clips in parallel;
  - it keeps the gouache style;
  - motion is good for ambient scenes: smoke, flame, light, crowds, a slow aircraft.
- **An adversarial critic with no stake in the work.** It found the empty graphic, the silent ending, the self-spoiled reveal and a misleading COVID explanation. We had missed all four.

## What failed, and the rule we now follow

| Failure | Root cause | Rule / mechanism now |
|---|---|---|
| A hand entered the card-on-desk clip, twice, even with "no hands" in the prompt | The model "acts on" an object presented on a desk. Naming the unwanted thing in the positive prompt reinforced it | Never name an unwanted object in the positive prompt. A still life with a hero object gets depth parallax, not i2v. Frame QA on every clip before use |
| Slowed clips showed double-exposed hands | The `framerate` blend filter cross-dissolves frames | Slow-down capped at 1.35× with duplicated frames, then hold. `cut_qc.ghosting()` detects blends |
| Mechanism graphic showed 3.8 s of blank page | A custom plan skipped the Manim pre-render that `build_plan` does | Episode plans render mechanism clips. `cut_qc.empty_graphics()` flags a graphic below 1.8% edge share mid-shot |
| End card played in dead air (every video since v1) | `mix()` used `amix duration=first`, so output ended with the voice | The voice is padded to the duration. Covered by a test, and `cut_qc.silent_tail()` |
| First frame black | The first shot started at frame 1 (the narration lead) | The first shot starts at 0. `cut_qc.black_open()` |
| Delivered mp4 at -17 LUFS while the mix was -14 | The renderer re-encodes audio | Two-pass loudnorm master on the delivered file |
| Timeline and posters on screen under 2 s | Anchored to the last phrase of a sentence | Graphics need at least 2.5 s and evidence at least 3 s (`cut_qc.short_shots()`). Anchor to the first phrase that introduces the idea |
| Reveal spoiled: "MileagePlus" readable at 0 s, revealed in narration at 20 s | Evidence and the hook were planned separately | The comparison card says "One piece of United". The script owns the reveal, so no graphic names the thing before the narration does |
| "People kept swiping" | A plausible story laid over a slide that said collections fell 50% | Every causal line is checked against the exhibit on screen at that moment |
| Thumbnail said "worth more than the airline" | The fact base requires "stock market value" | The thumbnail is checked against the fact base's do-not-say list |

## Still weak (next)

- **Data cards still mostly animate once and then sit still.**
  - Bars should build on the spoken words.
  - "One in seven" should be seven tokens.
  - The rivals chart should stack into $26B on the line.
- **The generated house style is consistent but generic.** Two assets carried over from v30 are still in the cut.
- **The score is synthesized from a planner.** A licensed library track per act would lift it the most; that needs a subscription decision from the owner.
- **No real photography of 2020** (parked fleets, empty terminals). DVIDS / NARA / Wikimedia Commons hold some. archive.org downloads are blocked by this environment's network allowlist.
