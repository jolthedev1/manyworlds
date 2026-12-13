# API keys: what works today, what each key unlocks, where to get it

Nothing has been bought or signed up for. Prices and limits come from the providers' public pages
and search snapshots (see `docs/research/`); check each before you rely on it.

Keys go in the environment's **network secrets** (Settings → environment → secrets), not in code,
env files or the setup script. The proxy injects them per host. Free keys need an account in your
name; I did not create any.

## Working now, no key needed

| Integration | What it gives | Notes |
|---|---|---|
| Wikimedia Commons | photos, some video, PD/CC with licence metadata | main source in the v1.2/v1.3 runs |
| Internet Archive | PD/CC0 film and stills | old footage; the editorial gate now rejects anachronisms |
| Library of Congress | PD photos and prints | historical only |
| NASA Images | PD space and aviation photos and video | aerospace only |
| Local voice (espeak-ng) | test-only narration with word timings | **not publishable**; the run is marked `test_only` |
| Placeholder images | labelled STAND-IN plates | used for layout; every "ai_still" in the demo is one |
| Local alignment, mix, render, QC, critic triage | full pipeline | no model calls |

## Keys that would materially improve the videos (in priority order)

| # | Key | Unlocks | Cost | Where | Env var |
|---|---|---|---|---|---|
| 1 | **Pexels** | modern stock video and photos (2020s subjects: airports, offices, cards) | free; 200 req/h, 20k/month; show a "provided by Pexels" link | https://www.pexels.com/api/ | `PEXELS_API_KEY` |
| 2 | **Pixabay** | second modern stock pool (video too) | free; 100 req/60 s; cache 24 h; ask for full-size access | https://pixabay.com/api/docs/ | `PIXABAY_API_KEY` |
| 3 | **Claude API** | the vision checks (relevance, watermark, critic on chosen frames), story context, director, sourcing judgement | pay per use; roughly $0.30–0.80 per video at the planned effort | `ant auth login` (Console sign-in), or an API key from https://console.anthropic.com | `ANTHROPIC_API_KEY` |
| 4 | **fal.ai** | generated stills and i2v through the style cards (`STUDIO_IMAGE=fal:auto`) | pay per use; ~$2.50–4.70 per video by style | https://fal.ai/dashboard/keys | `FAL_KEY` |
| 5 | **Fish Audio** | publishable narration with timestamps (integration already written) | s3-pro ~$15 per million UTF-8 bytes (≈ $0.15 per 10-min script); paid use needs prepaid credit | https://fish.audio/app/developers/ | `FISH_API_KEY` |
| 6 | Freesound | real ambience and foley (CC0/CC-BY only) | free; 60/min, 2000/day | https://freesound.org/apiv2/apply | `FREESOUND_API_KEY` (adapter not written yet) |
| 7 | NARA | US National Archives catalogue (PD film and photos) | free | email `Catalog_API@nara.gov` | adapter not written |
| 8 | Smithsonian Open Access | CC0 museum images | free | https://api.data.gov/signup/ | adapter not written |
| 9 | Unsplash | high-quality photos | free; 50/h demo, 5000/h after review; must attribute and ping the download endpoint | https://unsplash.com/developers | adapter not written |

Openverse (keyless), the Met and the Rijksmuseum (CC0, keyless) need only their hosts allowed in
the environment's network settings: `api.openverse.org`, `collectionapi.metmuseum.org`,
`data.rijksmuseum.nl`.

**Low priority or skip:**
- **Coverr:** its terms conflict for this use; the free tier is 50/h and production is paid.
- **Mixkit, Pond5 public domain, Dareful, Mazwai, Life of Vids, Vecteezy:** no usable API, or terms that don't fit.
- **ElevenLabs SFX:** commercial use needs a paid plan.
- **Pathé and AP archive:** licensed per second, priced on request. Worth it only for a hero historical moment, with your approval each time.

Paid stock adapters (Storyblocks, Pond5, Shutterstock, Getty) exist but stay off unless
`STUDIO_ALLOW_PAID_SOURCES=1`. Each needs your approval and a subscription.

## What each key changes in this video

- **Pexels and Pixabay:** of the 21 real-media beats, 8 were sourced from the free archives. The
  editorial gate now rightly rejects 4 old, irrelevant picks:
  - a 1960s Saudi airport terminal for "United is burning cash"
  - a 1900s diplomat photo for "Wall Street"
  - the X-15 rocket plane for "planes"
  - an "unidentified object"

  Modern stock is the missing pool for those beats: aircraft storage, hangars, card terminals,
  departure halls.
- **Claude:** turns on the vision checks and the critic's frame review (at most 8 frames). It also
  turns on the LLM story context and director, which the run currently does heuristically or from
  the fixture.
- **fal:** replaces every STAND-IN plate with art-directed images from the property's style card.
  The briefs, endpoints and model-specific prompts are already compiled and recorded per beat.
- **Fish:** replaces the test-only robot voice. The whole timing pipeline already uses Fish's
  timestamps when available.
