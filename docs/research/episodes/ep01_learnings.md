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
| Counters rolled through false numbers ("$13.1B vs $0.0" on screen) | Count-up animation interpolates from 0 | Evidence-first numbers `pop`: a frame only ever shows the true value, landing in the last 6 frames of its window (on the spoken word with a `land` sync). make.py sets `count: "pop"` on every number graphic |
| Documents drifted the whole shot; nobody could read them | The push spanned the full shot | `settle_fraction()`: the push ends 0.5 s after the last highlight and leaves at least 1.5 s still |
| Frame edges cut diagram labels mid-word ("mer spends") | The end window centred on the phrase only | `clean_end_window()` slides or widens the end crop until no short OCR text box is cut (long prose lines are exempt) |
| 4 px black bar under the opening 8-K | The captured viewport had a dark strip | `fill_dark_bands()` paints uniform dark edge rows in the page colour |
| Credits unreadable over document text | A bare text line with a shadow | Credits sit in a backed pill |
| The climax ("It went up") was a 20 px highlight on a busy slide | The number that carries the turn was left inside the exhibit | The turn gets its own card with the exhibit's figures ($330M to $590M, +80%) landing on the words; the exhibit stays as the proof |
| Generic furnace art for "burning forty million a day" | Reached for a metaphor before a source | The Q2 2020 release itself, highlighted. Prefer the document that states the number over any illustration of it |
| Number cards sat blank 1-2 s after every cut (v4) | My own fix: the pop landed at the end of the count window | A pop lands right after the cut unless a `land` sync puts it on a word. Caught by a second, fresh critic, not by me: every fix gets an unanchored review |
| Narration said partners "kept buying miles" while the slide on screen showed collections down 50% | The line was written from the story, not read off the exhibit | The line now says what the exhibit says (collections halved; redemptions -83%; cancelled award trips paid money back). Any sentence spoken over a document is checked against that document |
| "What kept it flying was the promise of one" | A bookend line that overclaimed (the loan was one source of cash of several) | "United borrowed against the promise of one." Endings are fact-checked like hooks |

## Still weak (next)

- **Data cards still mostly animate once and then sit still.**
  - Bars should build on the spoken words.
  - "One in seven" should be seven tokens.
  - The rivals chart should stack into $26B on the line.
- **The generated house style is consistent but generic.** Two assets carried over from v30 are still in the cut.
- **The score is synthesized from a planner.** A licensed library track per act would lift it the most; that needs a subscription decision from the owner.
- **No real photography of 2020** (parked fleets, empty terminals). DVIDS / NARA / Wikimedia Commons hold some. archive.org downloads are blocked by this environment's network allowlist.
