# Where B-roll comes from (and what the studio does about it)

How faceless business-documentary channels fill a screen, and how the studio fills it. These are
web research findings from December 2026: mostly creator blogs, some with affiliate interests. They
agree on the shape and disagree on prices, so check a vendor's current terms before paying.

## What these channels put on screen

A faceless documentary needs pictures almost wall to wall. The pictures come from four places, in
roughly this order of volume:

1. **Licensed stock video: most of the generic modern B-roll** (airports, offices, trading screens,
   card payments, skylines). One source estimates stock carries about 80% of the visual load.
   - Storyblocks is the usual subscription for high-output channels. Its individual licence covers
     internet use on one channel.
   - Artgrid is the pick for a cinematic look.
   - Envato Elements is the value pick; each download is licensed to one named project.
   - Free libraries such as Pexels, Pixabay, Mixkit and Coverr fill the gaps.
2. **Self-made graphics, carrying the specific claims:** recreated headlines, document and filing
   callouts, charts, maps, logos and quote cards. Slide-style, chart-led channels are mostly this.
3. **Archive and public-domain material, for history:** US government footage, Wikimedia, the
   Library of Congress, NASA. Company press kits are low risk.
4. **News broadcast clips, with high risk.** One teardown calls them "free to lift, not free to use"
   and the most common cause of copyright claims on this format. A fair-use defence needs short
   clips with real commentary, and monetised videos face a higher bar.

The trap we fell into: matching every beat to a specific archive picture. Real channels show
generic, good-looking modern stock for the *mood* of a line, and use graphics for the *facts*.

## What the studio does

| On screen | How the studio gets it | Status |
|---|---|---|
| Generic modern B-roll | Pixabay API (video and photo), with Pexels when its key works; **first in the source list** | live: run 9 found 20 of 24 beats on Pixabay alone |
| Premium stock | Storyblocks: you download clips into the inbox and the studio licenses and logs them ([Lane B](STORYBLOCKS_LANE_B.md)) | manual, by design |
| Facts and claims | The graphics kit: recreated headlines (generic type, never a real masthead), documents, charts from EDGAR, FRED and World Bank data, maps | built |
| History | Wikimedia, LOC, NASA, Smithsonian, Openverse, archive.org | live; rate limits are the bottleneck |
| News clips | **Not downloaded.** The beat is flagged for you to decide (licence it, or replace it with a recreated headline) | by policy |

### What makes stock search work

Stock libraries are tagged with everyday words ("airplane", "parked", "desert") and archives are
captioned with names ("Pinal Airpark"). Each source declares a `catalog`:

- `stock` sources get `stock_queries`: plain words, no proper nouns, no dates.
- `archive` sources get the named searches.

The vision judge decides either way, and a pick the judge never saw is marked **UNJUDGED**.

## Beyond Storyblocks (December 14 research)

The Storyblocks API is enterprise-only and not available to us. Two research passes looked for other
routes. Vendor pages could not be opened from the build machine, so these facts come from search
extracts of vendor pages, marked **[V]**, or from third parties, marked **[3P]**. Read each licence in
full before paying.

### Stock video that software may search and license

| Rank | Source | API | Licence for our channel | Cost per video (about 20 clips) | Verdict |
|---|---|---|---|---|---|
| 1 | **Vecteezy** | Self-serve key; pay-as-you-go $0.002 per call + $1 per download [V] | Per-project licence: one video is one project; no attribution on paid; skip clips marked Editorial [V] | about $20 | Best self-serve paid route. Ask in writing that the API may feed our own pipeline (the docs talk about "your users") |
| 2 | **Freepik (now Magnific) API** | Video search and download endpoints [V] | Premium: commercial use, no attribution [V]; no scraping or ML training | Premium about $15–20/month flat; the docs and billing page disagree on whether downloads use credits (cap 100 a day) [V, conflicting] | Cheap layer; catalogue is lifestyle-heavy |
| 3 | **Adobe Stock API** | Search, license and download video through the API, but keys for business use are granted by exception [V] | Standard licence covers our use; the Unlimited plan bans bots [V] | about $24–29 per HD clip on small plans [V] | Best quality. Request approval at stockapis@adobe.com |
| 4 | **Shutterstock API** | Paid video API is sales-only [V] | Standard licence covers YouTube under $5k ad spend [V] | third-party estimate: about $40k/yr minimum [3P] | Too big for now |
| 5 | **Coverr API** | Free key, 50 calls an hour [V] | Commercial use; the API asks for a linked Coverr credit [V] | $0 | Add as a free source: modern offices and lifestyle |
| 6 | **Videvo API** | Free, by application [V] | Free clips need attribution; premium clips need none [V] | $0 | Apply |
| — | DVIDS, NASA, Wikimedia | Already wired | Public domain or per-file licence | $0 | Keep |

No API at all: Envato Elements (confirmed on its help centre), Artgrid/Artlist (the API is music only),
Motion Array, Mixkit, Canva (its terms bar it). Pond5, Getty/iStock, Depositphotos and 123RF have
partner or sales-only APIs.

### Editorial and news footage (real events, companies, people)

- **Pond5 Editorial** (including a Reuters royalty-free collection): about $79 per clip at launch
  [3P, 2019]; editorial use only; no public API. Also the free **Pond5 Public Domain Project**.
- **CriticalPast** (US newsreels and government film): royalty-free, digital use, about $95–295 per
  clip [3P]. Keep invoices to answer Content ID claims.
- **EU Audiovisual Service:** CC BY 4.0 by default, but each file's notice governs [V]. Good for EU
  summits and leaders.
- **Rights-managed archives** (AP, Reuters, Pathé, Getty editorial, NBCU, Bloomberg): quote-only, a few
  hundred dollars per clip. Worth it only for a signature shot. Getty editorial excludes "commercial
  use" without consent [V], which makes a monetized channel a grey area.
- **Corporate press rooms:** almost always news-only and sometimes time-limited (Alaska Air: 60
  days) [V]. Get written permission per clip, or skip.
- **C-SPAN and UN footage need a licence for monetized use.** The Federal Reserve gallery needs written
  permission [V].
- **Fair use:** do not build on it. Content ID drives about 98% of takedowns [3P]. Short clips that the
  narration actually analyses are defensible; wire footage used as wallpaper is not.

### AI-generated B-roll

Prices are per second of output [V via fal and OpenRouter pages]:

| Model | Price | Use |
|---|---|---|
| Veo 3.1 Fast, no audio | $0.10/s at 1080p (8 s clip about $0.80) | quality tier: generic establishing shots (ports, factories, crowds, offices) |
| Kling 3.0 Pro | about $0.11/s | backup; good at animating our own stills |
| LTX-2 Fast | $0.04/s at 1080p | volume tier: textures, abstract money and data beats |
| Hailuo 2.3, Wan 2.6, Runway, Seedance, Pika | $0.05–0.30/s | not first picks |

Rules for AI-generated B-roll:

- **Never** generate real people, real companies, logos or specific real events.
- Log model, version and terms per clip.
- Use only models fal marks for commercial use.

**YouTube.** Realistic AI shots must be disclosed with the "altered or synthetic content" box.
Disclosure does not affect reach or monetization [V]. The July 2025 and July 2026 "inauthentic
content" rules demonetize generic, templated or mass-produced channels at channel level [3P]. Our
defence is:

- real research and analysis;
- varied structure across videos;
- no AI presenter giving financial advice;
- real footage on the specific beats, with AI kept to filler.

### Plan

1. **Now, free:** add Coverr and Videvo adapters next to Pixabay and Pexels.
2. **Small spend, needs approval:**
   - Vecteezy pay-as-you-go (about $20 a video);
   - or Freepik Premium (about $15–20 a month);
   - AI B-roll via fal: Veo 3.1 Fast and LTX-2 (about $2–5 a video at 3–6 generated shots).
3. **Ask in writing:**
   - Vecteezy: may we use the API for our own pipeline?
   - Adobe (stockapis@adobe.com): an API exception for our own channel.
   - CriticalPast or Pond5: per-clip editorial pricing for signature shots.

## Sources

- [Faceless Business Documentary Channels: The 2026 Format Teardown](https://outlierkit.com/resources/faceless-business-documentary-channels/) (search summary; the page is outside the build machine's network)
- [Stock Video Sites for YouTubers: Free and Paid Options (2026)](https://www.itechguides.com/which-stock-video-site-is-best-for-youtubers/)
- [10 Best Stock Footage Sites for YouTube Creators in 2026](https://www.overseeros.com/blog/best-stock-footage-sites-for-youtube-creators)
- [B Roll Footage for YouTube: 10 Places to Find It](https://vidrush.ai/blog/b-roll-footage-for-youtube)
- [Fair Dealing & YouTube: copyright exceptions](https://sprintlaw.co.nz/articles/fair-use-youtube/)
- [To Clip or Not to Clip: using video snippets](https://lawwithmiller.com/blogs/copyrights/to-clip-or-not-to-clip-the-legal-guide-to-using-video-snippets-such-as-movies-or-tv-in-your-business)
- [Vecteezy developers](https://www.vecteezy.com/developers) and [licence](https://www.vecteezy.com/licensing-agreement)
- [Magnific/Freepik videos API](https://docs.magnific.com/api-reference/videos/videos-api)
- [Adobe Stock API business FAQ](https://developer.adobe.com/stock/docs/faq/stock-api-business-faq)
- [Shutterstock API terms](https://www.shutterstock.com/developers/api-terms)
- [Coverr developers](https://coverr.co/developers) and [Videvo API docs](https://static.videvo.net/a/videvo-api-documentation)
- [DVIDS API terms](https://api.dvidshub.net/docs/tos)
- [Pond5 editorial](https://www.pond5.com/editorial) and [CriticalPast FAQ](https://criticalpast.com/all/faq)
- [EU Audiovisual Service](https://audiovisual.ec.europa.eu/en/about)
- [fal: Veo 3.1 Fast](https://fal.ai/models/fal-ai/veo3.1/fast), [LTX-2 Fast](https://fal.ai/models/fal-ai/ltx-2/text-to-video/fast)
- [YouTube altered or synthetic content](https://support.google.com/youtube/answer/14328491)
- [YouTube inauthentic content clarification, July 2026](https://techcrunch.com/2026/07/20/youtube-clarifies-policies-around-ai-slop-and-upsetting-videos/)
