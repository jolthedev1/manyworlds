# Morning report: editorial intelligence, art direction, captions, graphics, sound, critic (v1.3)

## TL;DR

This round worked through the "Creative and Production Direction" brief. It was built on what
already existed, and nothing was deleted. Nothing was bought, published or deployed. **No new keys
were available, so every model-dependent path is built and tested with fakes, not run live.**

- **The system now understands the story, not just nouns.**
  - Every video gets a story context: subject, era, places, and entities with aliases ("the
    airline" = United Airlines, 2020).
  - Every beat gets a purpose, a media role (evidence / context / illustration), the subject that
    must be on screen, and its relation to the previous shot.
  - Sourcing searches for the subject first.
  - A new editorial gate rejects generic, buried or anachronistic matches.

  Re-sourcing the airline video, it threw out 4 earlier picks that were exactly the "random
  airplane" problem:
  - a 1960s Saudi airport for "United is burning cash"
  - a 1900s diplomat photo for "Wall Street"
  - the X-15 rocket plane for "planes"
  - an "unidentified object"

  Those beats now honestly fall back instead. Modern stock (Pexels, Pixabay: free keys) is what
  they need.
- **Mix, cut-rate and shot-length rules are guidance, not law.** They are now advisory, with a
  concrete repair. The Director reasons with a property media strategy (authentic-led for
  business/documentary).
- **Style library.** There are five cards to start, each committing to one constraint:
  - cinematic documentary
  - editorial ink
  - paper cutout
  - minimal figure
  - isometric miniature

  Each covers models by role with prices, prompt recipe, consistency mechanism, LoRA notes, type,
  caption preset, graphics treatment, sound, study-only references, weaknesses and cost per video
  ($1.40–3.50). Agents can adapt, blend or invent cards.
- **AI image direction.**
  - Every generated image gets a brief: what it communicates, why an image, focal point, quiet
    zone for type, layers for parallax, continuity, what to avoid.
  - The brief is compiled into the specific model's prompt dialect (FLUX, Recraft, Ideogram, GPT
    Image, Seedream, Nano Banana, Kling, Veo, Hailuo).
  - `STUDIO_IMAGE=fal:auto` routes each beat to the card's hero or bulk model.
  - A consistency planner picks the cheapest mechanism that holds.
- **Captions are an editor's decision.**
  - Full closed captions always ship (SRT and now WebVTT).
  - On long-form, the picture breathes. Only a key number or a reveal is set as styled type, at
    least 14 s apart, and never where a graphic already says it.
  - Five presets come from the style card. Shorts keep word-highlight captions.
- **Graphics.**
  - Graphics take the property's style card treatment (palette and type where the bible is at
    defaults, line weight, corner radius); light styles wash footage toward paper.
  - Every graphic has a provenance: sourced, unsourced, illustrative or recreated. Illustrative
    and recreated graphics are labelled on screen.
  - **Unsourced figures fail QC.** It caught one: the "$22 billion" callout has no source.
- **Sound.** Sourced footage keeps its own audio. The sound director judges each clip (skips
  silent, clipped or music-like audio), lays the rest as ambience, pre-laps it into establishing
  shots (a J-cut) and lifts it in narration pauses.
- **Critic.** Local triage picks the moments a viewer would most likely notice. Only those frames
  (at most 8) go to a vision model. Notes carry time, problem, why it matters and the cheapest
  repair with its cost (`critic_notes.md`).
- **Code draws graphics, not scenes.** The Director is told code-drawn scenic plates are stand-ins
  only. Scenes come from footage or generated stills animated by the motion engine. The old
  programmatic plates are kept.

## The demo: biz-0001 re-cut with v1.3 (86.6 s, 31 beats)

Same script, same cached sources and the same local (test-only) voice as v1.2. Files are in this
folder: `biz-0001_v13_preview.mp4`, `contact_sheet_v13.jpg`, `critic_notes.md`, `captions.vtt`,
`captions_and_theming.jpg`, `source_check.json`.

**Read it honestly: it looks worse than v1.2 on real footage, and that's the point.**
- **Real footage dropped from 17% to 3% of runtime.** v1.2's real B-roll was mostly the irrelevant
  archive picks listed above. The editorial gate now refuses them, so those beats fall back to
  STAND-IN plates (the dark window frames in the contact sheet). With no Pexels or Pixabay key,
  no modern footage exists for "aircraft storage 2020", "card terminal" or "departure hall".
  Those keys are the single biggest improvement available.
- **Captions:** three emphasis moments, at least 14 s apart:
  - 35.7 s "collateral is its frequent flyer program"
  - 53.0 s "They sell them"
  - 71.7 s "Miles are different"

  The two numeric beats ($22B, $7B) are left to their graphics. Full captions are in the .srt and
  .vtt files.
- **Provenance:** the document, headline and wire-report recreations carry a RECREATION tag, and
  the stock ticker carries ILLUSTRATIVE. QC flags:
  - **major:** the "$22 billion" callout has no source
  - **minor:** the illustrative ticker sits on an evidence beat
- **Critic:** 10 notes, ranked and timestamped, all from local triage (no vision key):
  - 8 "re-source with a keyed stock source", each with the exact query
  - 1 "verify the $22B figure"
  - 1 "the Delta evidence beat shows a generated image; find real footage or use a sourced
    graphic"

  Fix cost: $0.
- **Ambience:** none this time. The surviving real media are photos, and no sourced clip with
  sound made it through the gate. The feature is covered by tests with real noise, tone and
  silence clips.
- **Direct cost of the run: $0** (all local).

The `captions_and_theming.jpg` sheet shows the five caption presets, and the editorial-ink theme
over footage with its ILLUSTRATIVE tag.

## What I need from you

1. **Keys, in order of impact.** Details, limits and links are in `docs/KEYS.md`:
   - **Pexels** and **Pixabay**: free; modern stock for 2020s subjects.
   - **Claude**: vision checks, critic frame review, story context, director.
   - **fal**: art-directed stills and i2v; about $1.40–3.50 per video by style.
   - **Fish**: publishable voice; about $0.15 per 10-minute script, prepaid credit.
   - Freesound, NARA and Smithsonian keys are free and worth having next.

   Add them as environment network secrets. I did not request any this round, since you said you
   would provide access.
2. **Approval** before any paid tier, a trained LoRA (about $2–6 each) or Pathé/AP clips.
3. **Reference images.** The brief says visual references were provided, but none reached this
   session. Put them in `styles/refs/<card>/` or link a Notion page.
4. **Creator Studio and HyperFrames/GSAP.** These aren't in this workspace, and GitHub isn't
   connected here, so I couldn't inspect or consolidate them. The caption, graphics and motion
   work here is in Remotion. If you connect the repos, I'll map what to keep where.
5. **The "$22 billion" figure** needs a source document (QC blocks it until then).

## Economics (per ~10-min long-form, direct cost)

| Item | Lean | Typical | Notes |
|---|---|---|---|
| Voice (Fish s3-pro) | $0.15 | $0.15 | ~10k bytes of script |
| Stills (style card bulk + hero) | $0.60 | $1.20 | 25–35 images, 3–5 hero |
| i2v hero moments | $0.70 | $1.40 | 2–4 × 5 s |
| Utilities (cutout, depth, upscale) | $0.05 | $0.20 | only when layering |
| Claude (story, director, sourcing judgement, ≤8-frame critic) | $0.40 | $0.80 | estimate |
| Stock (Pexels, Pixabay, archives) | $0 | $0 | free keys |
| **Total** | **≈ $1.90** | **≈ $3.75** | under the $5 target; prices to verify on first live run |

## Tests

155 tests pass, including new suites:

- `test_captions.py` (captions, theming, provenance)
- `test_critic.py`
- `test_sound_ambience.py`
- `test_editorial.py`
- `test_art.py`

Renderer typechecks. Schemas re-exported, with migrations for shot list 1.3 and render plan 1.2.

## Known gaps

- **No live model calls this round** (no keys). Fal endpoint ids and prices in the cards are
  marked "verify". They come from search snapshots, and I'll check them against the live catalogue
  on the first keyed run.
- **Fonts.** Editorial ink, paper and isometric cards name open fonts (Playfair Display, Archivo
  Black, DM Sans, Patrick Hand) that are not installed here. The renderer falls back to the
  installed stack. They are OFL and can be installed from fonts.gstatic.com.
- **Footage ambience is judged locally** (level, clipping, tonality). Speech in a clip isn't
  detected yet. A vision/audio model or a VAD would add that.
- **A local layering utility isn't built yet.** That would be a depth-mask cutout plus an
  inpainted background plate, for the "generated illustration animated by the motion engine"
  method. Today's depth parallax covers the simple case. Bria cutout and marigold depth are
  priced in the cards.
- **Freesound, NARA, Smithsonian, Unsplash and Openverse adapters aren't written.** Each is small
  once a key or host is available.
