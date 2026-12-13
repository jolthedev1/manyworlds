# Premium and free resources for the AI documentary studio

Researched 2026-12-12. Scope: paid and free services that could improve per-video cost or quality for long-form documentary, business and explainer videos. The target is about $5 direct cost per video. Subscriptions are acceptable where they pay for themselves.

This is a companion to `MEDIA_SOURCES_AND_KEYS.md` (free stock, archives and SFX) and `GENERATION_MODELS.md` (fal.ai image and video models). Those topics are only summarised here.

## Read this first: how reliable these findings are

- **No vendor page was opened directly.** The session's network allowlist blocked direct fetches (for example `www.shutterstock.com` and `www.storyblocks.com` both failed DNS). Every figure below comes from web-search extracts. Some extracts are of official pages; many are from third-party price trackers.
- **Every price was seen on 2026-12-12.** Each price cites the URL the search returned it from. Where only an aggregator had a number, the line says **[3rd-party]**. Where sources conflicted, both numbers are given.
- **"Quote only"** means no public price was found.
- **Re-check before buying.** Confirm each price and licence clause on the vendor's live page at checkout. Trackers disagreed often, by as much as 2x.
- **Labels.** **[official]** means an official page or a search snippet of one. **[3rd-party]** means an aggregator or review site. **[memory]** means not found in this pass and stated from prior knowledge.

---

## 1. Top 15 purchases and registrations (ranked)

**Amortisation.** Subscriptions are fixed costs, so their per-video cost depends on how many videos ship each month. At 8 videos a month, $30/mo adds $3.75 per video. At 30 videos a month it adds $1.00. Buy fixed-cost items only when output volume justifies them.

| # | Resource | Link | What it enables | Price + commitment (source, seen 2026-12-12) | API automation | Importance |
|---|---|---|---|---|---|---|
| 1 | **YouTube Data API v3 + Analytics/Reporting APIs** | https://console.cloud.google.com (enable APIs) | Automated upload, metadata, thumbnails, captions; performance data back into the planner | Free. Default 10,000 quota units/day; `thumbnails.set` ≈ 50 units; `videos.insert` listed as 1,600 units on current calculator pages (older pages say 100) ([quota calc](https://developers.google.com/youtube/v3/determine_quota_cost)) | Yes (OAuth) | **Critical** |
| 2 | **SEC EDGAR APIs** | https://www.sec.gov/developer (no key) | Authoritative company financials (XBRL `companyfacts`, filings) for business videos | Free. Max 10 req/s per user; must send a User-Agent with name/org and contact email ([SEC](https://www.sec.gov/os/accessing-edgar-data)) | Yes | **Critical** |
| 3 | **Epidemic Sound (Creator or Pro)** | https://www.epidemicsound.com/pricing | Music + SFX library with **channel safelisting** (Content ID clearance), plus an official **MCP server** for agent search | Creator about $9.99/mo billed yearly ($119.88/yr); Pro $16.99/mo yearly ($203.88) or $39.99 monthly ([referral page](https://epidemicsound.com/referral/28sbuf), [lesfm](https://lesfm.net/blog/epidemic-sound-pricing)) [3rd-party] | Partner API is contract-only. **MCP server works on a normal subscription** (beta) ([MCP docs](https://developers.epidemicsound.com/docs/mcp/)) | **Critical** |
| 4 | **FRED API** (+ World Bank, OWID, Wikidata) | https://fred.stlouisfed.org/docs/api/api_key.html | Macro/finance time series for charts | Free key. **Third-party copyrighted series need the owner's written permission for commercial use** ([FRED ToU](https://fred.stlouisfed.org/legal/terms/)) | Yes | **Critical** |
| 5 | **AssemblyAI** (or Deepgram) | https://www.assemblyai.com | Word-level timestamps for caption burn-in, cut sync, QA of TTS against script | $0.21/hr pre-recorded (about $0.035 per 10-min video); speaker labels +$0.02/hr ([AssemblyAI pricing.md](https://www.assemblyai.com/pricing.md)). Deepgram Nova-3 $0.0043/min, labelled promotional ([Deepgram](https://www.deepgram.com/pricing)) | Yes, pay-as-you-go | **High** |
| 6 | **Storyblocks Unlimited All Access** | https://www.storyblocks.com/pricing | Unlimited HD/4K footage + music + SFX, no per-clip cost | $30/mo billed annually ($360/yr) [3rd-party: [PricingSaaS](https://pricingsaas.com/companies/storyblocks), [Activepieces](https://www.activepieces.com/blog/storyblocks-pricing-2026-plans-costs-after-free-trial)]. Monthly option conflicting ($65/mo per [ITechGuides](https://www.itechguides.com/how-much-do-stock-video-sites-cost-for-marketing-teams-pricing-compared/)) | **No** on the consumer plan. The API is enterprise-only and quote only, with free test keys (unlimited search, 5 downloads per type) ([Storyblocks API](https://www.storyblocks.com/api)) | **High** |
| 7 | **ElevenLabs** (Creator $22 or Pro $99) | https://elevenlabs.io/pricing | Fallback/hero TTS, Voice Design, SFX (already used), **Eleven Music** (trained on licensed data) | Starter $6, Creator $22, Pro $99, Scale $299 or $330 (conflict) per month. API TTS about $0.05 (Flash) to $0.10 (Multilingual v2) per 1k chars [3rd-party, conflicting] ([elevenlabs.io/pricing/api](https://elevenlabs.io/pricing/api), [dev.to](https://dev.to/techsifted/elevenlabs-pricing-2026-plans-credits-and-api-costs-explained-1549)) | Yes | **High** |
| 8 | **Sonniss #GameAudioGDC bundles** | https://sonniss.com/gameaudiogdc | Tens of GB of pro SFX, royalty-free, no attribution (2026 bundle: 347+ files, 7.47 GB) | Free ([rekkerd](https://rekkerd.org/sonniss-releases-gdc-2026-game-audio-bundle/)). The 2023 licence allows commercial sync without attribution; **2026 licence text not seen** | Bulk download, then index locally | **High** |
| 9 | **Natural Earth + Protomaps (self-hosted)** | https://www.naturalearthdata.com, https://docs.protomaps.com/basemaps/downloads | Map graphics without per-request fees or unclear video terms | Free. Protomaps tiles are ODbL (credit "© OpenStreetMap"), styles CC0. **Hosted Protomaps API needs a GitHub sponsorship for commercial use** ([Protomaps API](https://protomaps.com/api)). Natural Earth public domain [memory] | Offline files | **High** |
| 10 | **Google Fonts (OFL)** | https://fonts.google.com | Brand typography with no video-licence risk | Free (OFL) [memory, well established] | Bulk download via GitHub | **High** |
| 11 | **Shutterstock API (self-serve)** | https://www.shutterstock.com/api/pricing | The only major premium library found with a **self-serve licensing API** (search, license, download) | Free plan is search-only. Paid self-serve tiers are monthly or annual; **current dollar amounts not captured** ([Shutterstock blog](https://www.shutterstock.com/blog/shutterstock-api-self-serve), [developers](https://developers.shutterstock.com/licensing-and-downloading)). Team video plan $110/mo or $1,320/yr is **not** an API plan ([pricing/video](https://www.shutterstock.com/hi/pricing/video)) | Yes, self-serve (verify that video tiers are included) | **Medium-High** |
| 12 | **RunPod** (or Modal) | https://www.runpod.io/gpu-cloud/pricing | Own LoRA training / open-weights inference when fal trainers don't fit | H100 SXM $2.69/hr Community, $4.39/hr Secure; A100 PCIe $1.19 (Community) to $2.09/hr (Secure); per-second billing, no commitment ([RunPod](https://www.runpod.io/gpu-cloud/pricing)) | Yes | **Medium** |
| 13 | **1of10** | https://1of10.com/pricing | Outlier-video research for titles, thumbnails and topics | Conflicting: Basic $19 / Pro $89 (repriced Sept 2026) per [toolsurf](https://www.toolsurf.com/one-of-ten-2026/), or Basic $29 / Pro $69 per [1of10 blog (July 2026)](https://1of10.com/blog/1of10-pricing/). Pro reportedly includes API/MCP | Pro only (unverified) | **Medium** |
| 14 | **Archival per-clip sources** (Pond5 editorial, CriticalPast, Filmsupply) | https://www.pond5.com, https://criticalpast.com | Real historical/news footage for hero moments that AI can't fake honestly | Pond5 x Reuters editorial "from $79/clip" ([A Media Operator](https://www.amediaoperator.com/news/reuters-sees-new-value-in-decades-of-archived-news-footage/)); CriticalPast master ≈ $95/clip ([positioniseverything](https://www.positioniseverything.net/tools/criticalpast/)) [3rd-party]; Filmsupply Web/Social $219/clip ([licenseorg](https://licenseorg.com/guide/video/filmsupply)) [3rd-party] | No (Pond5 API is partner-only) | **Medium** (as needed) |
| 15 | **Topaz upscaling via fal** (existing key) | https://fal.ai/topaz | Upscale archival SD footage and i2v output to 1080p/4K | About $0.80 per minute at 1080p, $3.10/min at 4K on fal ([fal](https://fal.ai/topaz)); direct Topaz API $0.12/credit, "coming soon" ([Topaz](https://www.topazlabs.com/api)) | Yes | **Medium** |

**Not in the top 15, but next in line:** Uppbeat Premium as a cheaper music backup. Artgrid for cinematic B-roll (no API). Financial Modeling Prep (a commercial licence is needed for on-screen display; quote only). Bria for licensed-data generation and RMBG. Runway API.

---

## 2. Premium stock footage and photos

| Service | Enables | Price / commitment | Automation API | YouTube licence notes | Importance |
|---|---|---|---|---|---|
| **Storyblocks** | Unlimited footage, music, SFX | Unlimited All Access $30/mo annual [3rd-party, see top table]. API: "cost varies depending on your use case… contact our API team" = **quote only**. Standard API licence (web/social/ads) vs Enhanced (broadcast/OTT) ([storyblocks.com/api](https://www.storyblocks.com/api)) | Enterprise/partner only; free test keys | Storyblocks says work published during membership is covered forever ([license page](https://STORYBLOCKS.COM/license)). Third-party guides disagree on post-cancellation cover for the Individual plan, so **verify**. Add your **YouTube channel ID** to the account to clear claims; claims are released within 72 h ([help](https://help.storyblocks.com/en/articles/5166961-why-am-i-getting-a-content-id-claim-on-behalf-of-storyblocks)). You may not register Storyblocks material in Content ID | High |
| **Shutterstock** | 250M+ assets incl. video and music | Self-serve API subscriptions (3 tiers, monthly or annual, plus a free search-only plan) since 2019. Footage subscriptions are resolution-gated (an SD plan cannot license HD). Current API dollar amounts **not captured** ([blog](https://www.shutterstock.com/blog/shutterstock-api-self-serve), [tech blog](https://tech.shutterstock.com/2019/05/09/licensing-with-shutterstock-api-subscriptions)) | **Yes, self-serve** (the rare case) | Standard licence covers web/social video [memory]; check the music Content ID process | Medium-High |
| **Getty Images / iStock** | Editorial news photos/video, the best for real events and people | **Quote only.** API credentials are tied to a licensing or revenue-share agreement; existing customers ask their account manager; others request a test account ([Getty API](https://www.gettyimages.com/solutions/api)). iStock-only accounts generally get no self-serve API [3rd-party: [apis.io](https://apis.io/apis/istock/istock-downloads-api/)] | Partner-only | Editorial images: no commercial/promotional use; fine for news-style documentary [memory] | Medium (expensive; for occasional hero editorial stills) |
| **Adobe Stock** | Large library, 4K video | Credit plans: e.g. US$29.99/mo with video at 8 credits each; metered 3 videos/mo at $49.99/mo (about $16/video). Regional pages differ ([stock.adobe.com/plans](https://stock.adobe.com/plans)). An "Unlimited" plan includes 4K/HD video without credits (price not captured) | API exists (search, license, download); whether partner/prerelease enrolment is required is **contradictory** in Adobe's docs ([Adobe Stock API docs](https://developer.adobe.com/stock/docs)) | Standard licence covers online video [memory] | Low-Medium |
| **Envato** (formerly Elements) | Footage, music, SFX, templates, AI credits | Core from $16.50/mo annual ([Envato llm-info](https://elements.envato.com/llm-info)); Plus $39 annual / $59 monthly; Ultimate $168 annual / $259 monthly [3rd-party, [photutorial](https://photutorial.com/envato-plans-ai-credits/)] | **No public API on any plan, incl. Enterprise** ([Envato help](https://help.elements.envato.com/hc/en-us/articles/360000621663-About-Envato-Subscription)) | Licence is per registered project (wording varies); music Content ID claims are cleared via the licence certificate [memory] | Low (no automation) |
| **Artgrid** (Artlist) | High-end cinematic B-roll | About $25-40/mo, **annual-only** (HD vs 4K tiers); conflicting figures ([photutorial](https://photutorial.com/artlist-vs-artgrid/), [footagesecrets](https://www.footagesecrets.com/agencies/artgrid/)) [3rd-party] | No footage API found. Artlist's Enterprise API covers **music only** ([developer.artlist.io](https://developer.artlist.io)) | Covers YouTube; post-cancellation rights **conflicting** | Medium |
| **Pond5** | Huge marketplace incl. editorial/archival (Reuters collection) | Per-clip, credit packs, or subscription (10 downloads/mo reported; price unverified, $83.25/mo annual-equivalent per [documentarytube](https://www.documentarytube.com/blog/how-much-do-stock-video-sites-cost-for-content-creators-pricing-compared/)). Music plan $10/mo promo ([photutorial](https://photutorial.com/pond5-coupon-code/)). API: "customizes licensing rights, pricing terms" = **quote only** ([Pond5 API](https://www.pond5.com/api)) | Partner-only | Royalty-free, worldwide, perpetual ([licences](https://www.pond5.com/our-licenses)). Pond5 music is from many independent contributors, so the Content ID risk is higher [memory, unverified] | Medium (per-clip archival) |
| **Filmsupply** | Premium cinematic, rights-managed | Web/Social $219/clip; Internal $109; Extended by quote ([licenseorg](https://licenseorg.com/guide/video/filmsupply)) [3rd-party] | No | Per-project RM licence | Low (too expensive per video) |
| **Dissolve** | Premium clips | From $29/clip per Dissolve help; $49-99 per third parties; **no subscriptions** ([help.dissolve.com](https://help.dissolve.com/does-dissolve-have-subscription-packages-available)) | No | Standard licence may not cover all media, so check before YouTube use ([FAQ](https://communication.dissolve.com/faq/what-license-do-i-need-video)) | Low |
| **Motion Array** | Templates, footage, music | $19.99-29.99/mo, conflicting ([help](https://help.motionarray.com/hc/en-us/articles/22284184989341-Motion-Array-Plans)) [3rd-party] | No | n/a | Low |
| **Videvo** | Free + premium clips | Not captured | Not found | Mixed licences per clip | Low |
| **British Pathé / AP (British Movietone) / Reuters Connect** | Real newsreel and news archive (Pathé: 85k films on YouTube; Reuters now has the ITN and Sky News archives, ITN exclusive from 1 Jan 2027) | **Quote only / rights-managed.** BFI's public rate card as a proxy: £840 for the first 60 s, then £14/s (single-country TV, 5 yr) ([BFI](https://www.bfi.org.uk/archive-content-sales-licensing/archive-footage-sales/archive-footage-licensing-rates)) | No | Clips on their YouTube channels are **not** licensed for reuse; you must buy a licence | Low-Medium (hero moments only) |
| **CriticalPast** | US government/historic footage, cleaned and HD | About $95 per broadcast-ready clip master ([positioniseverything](https://www.positioniseverything.net/tools/criticalpast/)) [3rd-party]. Much of the underlying footage is US public domain via NARA (already covered, free) | No | All-media licence with indemnity ([2024 notice](https://www.stockfootagenewsroom.com/blog/2024/7/30/criticalpast-is-pleased-to-announce-updated-license-terms)) | Low (try NARA free first) |

**Verdict.** For an automated pipeline, Storyblocks consumer (manual or assisted download) plus the free APIs already covered is the best value. Shutterstock is the only premium library with self-serve licensing by API. Request quotes for its API and Storyblocks' API, and compare per-clip effective cost at 50-150 clips/month. Getty, Pond5 and Artlist APIs are partner deals that don't suit this size of studio.

---

## 3. Music with YouTube-safe licensing

| Service | Price (seen 2026-12-12) | API / automation | YouTube / Content ID | Importance |
|---|---|---|---|---|
| **Epidemic Sound** | Creator about $9.99/mo annual; Pro $16.99/mo annual or $39.99 monthly; Business about $29.99/mo ([lesfm](https://lesfm.net/blog/epidemic-sound-pricing), [softwares.com](https://www.softwares.com/software/epidemic-sound/pricing)) [3rd-party] | **Partner API**: contract plus order form, quote only; free sandbox (50 downloads / 100 streams lifetime per help centre; cannot go live) ([help](https://help.epidemicsound.com/hc/en-us/articles/35854988839570-Getting-Started-with-the-API)). **MCP server (beta)** usable on a normal subscription, "doesn't change licensing terms"; Claude Code uses an account API key ([MCP docs](https://developers.epidemicsound.com/docs/mcp/)). Whether track *download* works over MCP is **unverified** | Connect your channels for **safelisting** before publishing. Creator = 1 channel per platform; Pro = up to 3 ([Pro plan](https://www.epidemicsound.com/our-plans/pro-plan/)). Content soundtracked *after* the subscription lapses is not cleared | **Critical** |
| **Uppbeat** | Premium about $6.99-8.99/mo; Business higher; conflicting ([toolsurf](https://www.toolsurf.com/uppbeat-pricing-plans-2026/)) [3rd-party]. **Licence terms changed 2 Sept 2026** | No API found | Premium whitelists up to 3 YouTube channels; Business up to 10 ([frontdeskreview](https://frontdeskreview.com/software/music-licensing/uppbeat/)) | Medium (cheap backup) |
| **Artlist** (music + SFX) | Music & SFX Social $9.99/mo annual / $14.99 monthly; Pro licence tiers higher ([Artlist blog](https://artlist.io/blog/artlist-pricing-and-plans-explained/)) | Music API = Enterprise only, quote ([developer.artlist.io](https://developer.artlist.io)) | Social licence has a channel limit; check monetisation coverage on the personal licence | Medium |
| **Soundstripe** | Personal $19.99/mo or $119/yr (non-commercial but includes monetisation on 1 YT channel) ([foximusic](https://www.foximusic.com/blog/best-royalty-free-music-sites-for-creators/)) [3rd-party] | API: quote only; 30-day watermarked trial key ([Soundstripe API](https://soundstripe.com/api)) | Auto-clearance advertised | Low-Medium |
| **Musicbed** | Solo $16.99/mo **excludes monetised YouTube**; Plus $49/mo is the cheapest tier recorded as covering monetisation ([creatorstackclub, checked 12 Jun 2026](https://www.creatorstackclub.com/software/musicbed)) [3rd-party] | No | Premium, cinematic | Low (cost) |
| **Audio Network / APM** | Not captured (APM is production music, blanket/quote) | Quote | Production-music libraries register in Content ID and clear on licence | Low |
| **Eleven Music** (ElevenLabs) | Inside ElevenLabs plans; self-serve generation limits from 11 to 4,800 min/mo by plan ([Music API](https://elevenlabs.io/music-api)) | Yes | Trained on licensed data (Merlin, Kobalt). Self-serve covers online/offline commercial use **except film/TV/studio games**. Check YouTube in the "Music Commercial Rights Table" ([music terms](https://elevenlabs.io/eleven-music-model-specific-terms)) | Medium (cue variety, no per-track claims risk; verify) |

**Content ID rule of thumb.** Keep a per-video manifest of every track ID and licence certificate. Prefer libraries that safelist the channel (Epidemic, Storyblocks, Uppbeat), so claims never appear at all. A track is only "royalty-free" in practice if its library supports clearing claims.

---

## 4. SFX libraries

| Service | Price | Licence / notes | Importance |
|---|---|---|---|
| **Sonniss GDC bundles** (2015-2026) | Free | Royalty-free, commercial, no attribution (2019-2023 licences). 2026 bundle released Mar 2026 ([bedroomproducersblog](https://bedroomproducersblog.com/2026/03/16/sonniss-gdc-2026-bundle/)). **Read the 2026 licence PDF in the zip** | High |
| **Epidemic SFX** | Included in Epidemic plans | Same safelisting | High (bundled) |
| **ElevenLabs SFX** | Already in use | Generated SFX | covered |
| **Freesound** | Free | Already covered; filter to CC0/CC-BY | covered |
| **Soundly Pro** | Price not captured; multi-user by quote ([FAQ](https://getsoundly.com/faq/what-are-the-differences-between-the-subscriptions/)) | Desktop app, not an API | Low |
| **Pro Sound Effects Hybrid** | Historic: $1,295/yr subscription, $3,495 buyout (2014-17 press, **stale**) ([TV Tech](https://www.tvtechnology.com/the-wire-blog/5054-505054)) | Perpetual non-transferable licence | Low |
| **BOOM Library** | Per-pack purchases (not captured) | Royalty-free per-pack licence [memory] | Low (buy specific packs if needed) |
| **Splice** | Sounds $12.99/mo annual; Creator $19.99/mo ([splice.com/plans](https://splice.com/plans)) | Commercial use OK, but **no standalone redistribution**. Built for music samples, not SFX | Low |

---

## 5. Voice

| Service | Price | Commercial / API | Notes | Importance |
|---|---|---|---|---|
| **Fish Audio** | covered | covered | Current primary TTS | covered |
| **ElevenLabs** | Starter $6 (commercial rights start here), Creator $22, Pro $99, Scale $299/$330 (conflict). API TTS: Flash about $0.05/1k chars, Multilingual v2 about $0.10/1k; v3/v4 cited at $0.08/1k [3rd-party] ([dev.to](https://dev.to/techsifted/elevenlabs-pricing-2026-plans-credits-and-api-costs-explained-1549), [puter](https://developer.puter.com/tutorials/elevenlabs-api-pricing/)) | Yes | A 10-min script (about 1,500 words, about 9k chars) costs about $0.45-0.90 by API | High |
| **Cartesia (Sonic 3.x)** | Free 20k credits (no commercial rights); Pro $5/mo 100k credits (commercial); Startup $49/mo 1.25M; Scale $299/mo 8M; about 1 credit per char ([dupple](https://dupple.com/learn/cartesia-pricing)) [3rd-party] | Yes | Cheapest commercial flagship-grade per char at Scale (about $0.037/1k) | Medium |
| **Inworld TTS** | TTS-1.5 Mini $5/1M chars, Max $10/1M ([rework](https://resources.rework.com/tools/ai-data-infra/best-text-to-speech-apis-2026)) [3rd-party] | Yes | About 10x cheaper than ElevenLabs. **Worth a blind A/B for narration** | Medium |
| **OpenAI** | tts-1 $15/1M, tts-1-hd $30/1M; gpt-4o-mini-tts $0.60/1M input tokens + $12/1M audio tokens ([AssemblyAI blog](https://www.assemblyai.com/blog/tts-api-pricing)) | Yes | Steerable delivery | Low-Medium |
| **Google Gemini TTS** | Flash TTS preview $0.50/1M input + $9/1M audio tokens through 31 Dec 2026, **doubling 1 Jan 2027** (same source) | Yes | Price change imminent | Low |
| Hume Octave, Google Chirp 3 HD | Not captured | | | n/a |

**Voice-cloning consent.**
- **ElevenLabs Professional Voice Clones.** You can only clone your *own* voice, and it is verified by a "voice CAPTCHA". "Even with their consent, you cannot clone someone else's voice". The voice owner must create and verify the clone on their own account and share it with you ([ElevenLabs help](https://help.elevenlabs.io/hc/en-us/articles/36842751624209)).
- **Instant clones and other vendors.** Instant clones need explicit consent under the usage policy. Treat every vendor the same way: keep a signed, dated consent and usage scope for any human voice. Never clone public figures.
- **YouTube's synthetic-content disclosure.** YouTube requires a disclosure label for realistic altered or synthetic content [memory; not re-verified this pass].

---

## 6. Generative video and image beyond fal

All of these are optional; fal already covers most models (see `GENERATION_MODELS.md`).

| Service | Price | API | Licence notes | Importance |
|---|---|---|---|---|
| **Runway API** | $0.01/credit. Gen-4.5 at 12 credits/s ($0.12/s); Gen-4 Turbo 5 credits/s; Aleph 2.0 about 28 credits/s; $10 minimum top-up. Subscription credits don't transfer to the API ([Runway API docs](https://docs.dev.runwayml.com/guides/pricing/), via [magichour](https://magichour.ai/blog/runway-gen-45-pricing)) | Self-serve | Customer owns outputs [memory] | Medium (Aleph video-to-video restyle is unique) |
| **Luma API** (Ray 3.x) | Billed per 5-s block; Ray 3.2 is about $0.30/5 s at 720p, $1.20 at 1080p ("may change before GA") ([Luma docs](https://docs.agents.lumalabs.ai/guides/pricing/)) | Self-serve | | Low-Medium |
| **Kling direct** (Open Platform) | Prepaid packs: trial $9.80/100 units; standard $700/5,000 units ($0.14/unit), 180-day expiry, no rollover ([Atlas Cloud](https://www.atlascloud.ai/blog/tips/kling-ai-api-pricing)) [3rd-party] | Self-serve, prepaid | Unit-to-seconds mapping varies by model | Low (fal is simpler; packs expire) |
| **Google Vertex AI** (Veo 3.1, Imagen) | Veo 3.1 per-second rates **conflicting** (Fast about $0.15-0.35/s; Lite cheapest). Imagen 4 was $0.02/0.04/0.06 but is **reportedly discontinued 2026-06-30** ([developersdigest](https://www.developersdigest.tech/models/image-generation/google-vertex)); confirm on the [Vertex pricing page](https://cloud.google.com/vertex-ai/generative-ai/pricing) | Self-serve (GCP billing) | Google gen-AI indemnity applies to some Vertex models for paying customers [memory] | Low-Medium |
| **OpenAI Images** | GPT Image 2/1.5 via fal (see `GENERATION_MODELS.md`) | Self-serve | Customer owns output | covered |
| **Adobe Firefly Services API** | Enterprise **quote only**; third-party estimate $0.02-0.10/image with about a $1,000/mo minimum ([Redress](https://redresscompliance.com/adobe-firefly-enterprise-pricing-2026)) [3rd-party] | Enterprise contract | IP indemnity **only if written into the Sales Order**, and only for eligible Firefly features (not partner models) ([Adobe API terms 2026](https://www.adobe.com/cc-shared/assets/pdf/legal/terms/enterprise/pdfs/pslt-adobecreativeapi-ww-2026v2.pdf)) | Low (overkill at this scale) |
| **Bria** | RMBG 2.0 $0.018/image (fal and Bria); volume down to $0.0038 ([Bria RMBG](https://bria.ai/rmbg-for-commercial-use), [fal](https://fal.ai/models/fal-ai/bria/background/remove)). Generation pricing at [bria.ai/pricing](https://bria.ai/pricing) (not captured) | Self-serve | Trained only on licensed data. **RMBG open weights are non-commercial; commercial use goes via the API or an agreement.** Indemnity not found publicly | Medium |
| **Recraft / Ideogram direct** | See fal prices | Self-serve | Direct accounts mainly add style storage; no reason to switch | Low |
| **Midjourney** | Subscription only | **No official public API** as of Nov 2026. ToS prohibits automation, and third-party "APIs" risk bans ([artificial-intelligence-wiki](https://artificial-intelligence-wiki.com/ai-tools/midjourney/midjourney-api-access-guide/)) | | Do not use in the pipeline |
| **Topaz Labs** | Direct API Starter $0.12/credit ("coming soon"); fal: $0.40/min 720p, $0.80/min 1080p, $3.10/min 4K ([fal](https://fal.ai/topaz)) | Yes | | Medium |
| **Magnific** (Freepik rebranded to Magnific, Apr 2026) | Per call by output pixels; example 2x to 1280x960 = €0.10 ([docs.magnific.com](https://docs.magnific.com/api-reference/image-upscaler-creative/image-upscaler)) | Yes | "Creative" upscaler hallucinates detail, so **avoid on archival/factual imagery** | Low |

---

## 7. GPU compute (LoRA training, open models)

| Provider | H100 | A100 | Billing | Notes |
|---|---|---|---|---|
| **RunPod** | SXM $2.69/hr Community, $4.39/hr Secure | PCIe $1.19 Community, $2.09 Secure | Per-second, no commitment ([RunPod](https://www.runpod.io/gpu-cloud/pricing)) | Cheapest reliable-ish; best for ai-toolkit LoRA runs |
| **Lambda** | PCIe $3.29; SXM $3.99 (8x) / $4.29 (1x) | 80GB about $1.29-2.79 | Hourly ([spheron, late Oct 2026](https://www.spheron.network/blog/h100-price-per-hour-2026/)) [3rd-party] | |
| **Modal** | about $3.95/hr + CPU/RAM | | Per-second serverless | Best DX for bursty Python jobs |
| **Together** | $3.99 on-demand; $1.99 preemptible | | | Also hosted inference/fine-tunes |
| **Replicate** | $0.001525/s (about $5.49/hr) | | Per-second; fast-flux-trainer on 8xH100 is about $1.46 per run ([Replicate](https://replicate.com/replicate/fast-flux-trainer)) | Multi-GPU may require committed spend |

**Typical cost.** A FLUX/Qwen LoRA at about 1,000-2,000 steps on one H100 runs roughly 20-60 minutes, about $1-4 per style LoRA [estimate]. That is a one-off cost per style, so it is negligible per video. fal's trainers (in `GENERATION_MODELS.md`) are simpler unless you need custom settings. **Importance: Medium.**

---

## 8. Verified data for factual graphics

| Source | Cost | API | Licence for on-screen use | Importance |
|---|---|---|---|---|
| **SEC EDGAR** (`data.sec.gov` submissions, companyfacts, frames) | Free | Yes. User-Agent `"Studio Name admin@domain"` required; 10 req/s ([SEC](https://www.sec.gov/os/accessing-edgar-data)) | US public records | Critical |
| **FRED** | Free key | Yes | Series notes containing "Copyright" are third-party, and commercial redistribution needs the owner's written permission. Search `copyright` via `fred/series/search` to screen ([FRED API ToU](https://fred.stlouisfed.org/docs/api/terms_of_use.html)) | Critical |
| **World Bank** | Free | Yes | CC BY 4.0 by default; some series CC BY-NC (e.g. some SDG7). Don't imply endorsement ([WB ToU](https://www.worldbank.org/en/about/legal/terms-of-use-for-datasets)) | High |
| **Our World in Data** | Free | Chart/data CSV endpoints | OWID charts/data CC BY. **Third-party underlying data keeps its own licence** ([OWID FAQ](https://ourworldindata.org/faqs)) | High |
| **Wikidata / Wikipedia** | Free | Yes | Wikidata CC0; Wikipedia text CC BY-SA [memory] | High (entity lookups, dates) |
| **GDELT** | Free | DOC 2.0 / GEO APIs | Open [memory; not verified this pass] | Medium (news-volume charts, story discovery) |
| **Financial Modeling Prep** | Personal: Starter $29, Premium $69, Ultimate $139 /mo (annual about $19/$49/$99) ([FMP](https://site.financialmodelingprep.com/pricing-plans?planType=commercial)) | Yes | **Personal tiers are not licensed for commercial display. Commercial is quote only** | Medium (only if EDGAR is insufficient) |
| **Massive (formerly Polygon.io)** | Free Basic (5 calls/min, EOD); Stocks Starter $29/mo ([apicostcalc](https://apicostcalc.com/blog/polygon-massive-rebrand-api-pricing.html)) [3rd-party] | Yes | Exchange data display rights are typically restricted for commercial media. **Check** | Low-Medium |
| **Alpha Vantage** | Premium from $49.99/mo ([alphavantage.co/premium](https://alphavantage.co/premium)) | Yes | Same display-rights caveat | Low |
| **Nasdaq Data Link** | Not captured | Yes | Per-dataset licences | Low |
| **OpenCorporates** | £1,200/mo tier (5,000 calls/mo, internal + external use); enterprise bespoke ([OpenCorporates](https://opencorporates.com/pricing/)) | Yes | | Low (expensive) |
| **Crunchbase** | **Enterprise only**; free API keys discontinued 2025; Vendr estimates $50k+/yr ([zoominfo](https://pipeline.zoominfo.com/sales/crunchbase-api), [Vendr](https://www.vendr.com/marketplace/crunchbase)) [3rd-party] | Partner | Redistribution needs a separate agreement | Low (cite manually instead) |
| **Statista** | Statista Connect API: subscriber-only, usage-based quote ([Statista](https://statista.com/business/api)) | Enterprise | Chart reuse is restricted [memory] | Low |
| **NewsAPI.org** | Business about $449/mo; free dev tier is not allowed in production ([Activepieces](https://www.activepieces.com/blog/news-api-free-limits-and-paid-plan-prices-2026)) [3rd-party] | Yes | Headlines/snippets only | Low |
| **ProQuest / news archives** | Institutional | No practical API | Use a library card for research instead | Low |

**Market-data caveat.** Stock-price charts in monetised videos are a commercial display of exchange data. For historical end-of-day prices, prefer free sources with clear terms: EDGAR for fundamentals, FRED for indices only where the series is not copyrighted. A commercial plan is needed otherwise. Licence status is uncertain for FMP, Massive and Alpha Vantage display.

---

## 9. Maps and geodata

| Source | Cost | Video use | Importance |
|---|---|---|---|
| **Natural Earth** | Free | Public domain [memory] | High |
| **Protomaps basemaps (self-hosted PMTiles)** | Free | ODbL tiles; credit "© OpenStreetMap"; styles CC0. The hosted API needs a sponsorship for commercial use ([Protomaps](https://protomaps.com/api)) | High |
| **OSM tile servers** | n/a | **Don't render from `tile.openstreetmap.org`.** Heavy use needs permission, and bulk/offline download is prohibited (vector policy) ([OSMF](https://operations.osmfoundation.org/policies/tiles/)). Render from your own data | n/a |
| **Mapbox Static Images** | 50,000 free requests/mo, then $1.00/1k ([Mapbox](https://www.mapbox.com/pricing/)) | **Video/broadcast use not addressed** in results; Mapbox ToS historically restricts use of static images outside apps [memory]. Ask before relying on it | Low-Medium |
| **MapTiler** | Free plan non-commercial; Flex $25/mo commercial ([frontdeskreview](https://frontdeskreview.com/software/maps-api/maptiler/)) [3rd-party] | Check video use | Low |

---

## 10. Fonts

| Source | Cost | Video/YouTube | Importance |
|---|---|---|---|
| **Google Fonts** | Free (SIL OFL) | Unrestricted for video [memory, well established] | High |
| **Adobe Fonts** (with Creative Cloud) | Included in CC | **Explicitly allowed for YouTube/Vimeo video and broadcast** ([Adobe FAQ, Mar 2026](https://helpx.adobe.com/fonts/web/font-licensing/font-licensing.html)). Rendered videos stay licensed after cancellation (forum answer, not an official statement) | Medium (only if you already have CC) |
| **Monotype** | Not captured | Desktop licences usually cover static video; check broadcast/app clauses | Low |

---

## 11. Packaging and growth

| Tool | Price | API | Notes | Importance |
|---|---|---|---|---|
| **YouTube Data API v3** | Free | 10k units/day; request more via the quota audit form ([Google](https://developers.google.com/youtube/data/guides/quota_and_compliance_audits)) | `videos.insert` 1,600 units means about 6 uploads/day on the default quota | Critical |
| **YouTube Analytics + Reporting APIs** | Free | Analytics = per-query quota; Reporting = daily bulk CSV jobs ([Google](https://developers.google.com/youtube/reporting/)) | Feed retention and CTR data back into script and packaging choices | Critical |
| **Test & Compare** (native) | Free | **No API.** YouTube Studio desktop only | Up to 3 titles and/or 3 thumbnails; judged by watch time; not for Shorts ([YouTube Help](https://support.google.com/youtube/answer/16391400)) | High (manual step per video) |
| **1of10** | Basic $19 / Pro $89 (Sept 2026 reprice), or $29/$69 per older blog | Pro reportedly includes API/MCP | Outlier research | Medium |
| **vidIQ / TubeBuddy** | Not captured this pass | No public API found | Mostly overlaps with 1of10 plus native analytics | Low |
| **Spotter Studio** | Not captured | Unknown | | Low |

**Monetisation policy risk (material for an AI studio).** YouTube's YPP "inauthentic content" policy was renamed from "repetitious content" on 15 July 2025. It excludes mass-produced or template-like content, explicitly including "AI-generated content made with generic templates… without adding the creator's original… insight" ([YouTube Help](https://support.google.com/youtube/answer/1311392)). A July 2026 clarification added AI personas on sensitive topics ([TechCrunch](https://techcrunch.com/2026/07/20/youtube-clarifies-policies-around-ai-slop-and-upsetting-videos/)). Varying templates per video and adding a human editorial voice protects revenue more than any purchase here.

---

## 12. Other tools that materially help

| Tool | Price | Licence | Use | Importance |
|---|---|---|---|---|
| **AssemblyAI** | $0.21/hr (+$0.02/hr speakers) | Commercial API | Word timestamps for captions and cut points; verifying TTS reads the script exactly | High |
| **Deepgram Nova-3** | $0.0043/min (promo label) | Commercial API | Alternative | Medium |
| **WhisperX / faster-whisper** (open source) | Free on own GPU/CPU | MIT/BSD [memory] | Offline alignment alternative | Medium |
| **Demucs (htdemucs)** | Free | **Code is MIT, but the license of the v4 weights is disputed** (one HF thread and an ONNX repo say research/CC BY-NC) ([HF discussion](https://huggingface.co/adefossez/HTDemucs/discussions/1)) | Stem separation, e.g. ducking music under VO. **Don't rely on it commercially until clarified.** Use library stems (Epidemic offers stems [memory]) | Low |
| **Background removal** | Bria RMBG 2.0 API $0.018/img; remove.bg $0.07-0.23/img ([remove.bg](https://remove.bg/pricing)) | Bria: licensed-data training | Cut-outs for parallax/collage | Medium (Bria via fal) |
| **Depth Anything V2** | Free | **Only Small is Apache-2.0; Base/Large/Giant are CC BY-NC** ([Roboflow](https://roboflow.com/model-licenses/depth-anything-v2)) | 2.5D parallax from stills | Medium (use Small) |
| **Vector DB for the asset library** | pgvector/SQLite-vec free [memory] | OSS | Search across downloaded clips, CLIP/caption embeddings, de-duplication | Medium |
| **Rights manifest** (build, don't buy) | Free | n/a | Per-asset: source URL, licence text snapshot, licence ID/certificate, download date, channel clearance. Needed to dispute Content ID claims | High |

---

## 13. Already covered (brief)

| Resource | Status | Importance |
|---|---|---|
| Pexels, Pixabay, Unsplash, Openverse, Wikimedia Commons, Internet Archive, Library of Congress, NASA, NARA, Smithsonian, Coverr | Free; see `MEDIA_SOURCES_AND_KEYS.md` | Critical/High (core B-roll and archival) |
| Freesound | Free; CC0/CC-BY filter | High |
| fal.ai | Image/video models, trainers, Topaz, Bria; see `GENERATION_MODELS.md` | Critical |
| Fish Audio | Primary TTS | Critical |
| ElevenLabs SFX | In use | High |
| Claude API | Scripting and orchestration | Critical |

---

## 14. Open questions and verify list

1. Shutterstock self-serve API tiers: current prices, and whether video and music are in self-serve tiers.
2. Storyblocks API quote, compared at about 100 clips/month with the consumer plan. Also whether the consumer plan allows scripted downloading (probably not, so check the ToS).
3. Epidemic MCP: does it return downloadable audio files for an automated pipeline, or only search and preview links? Does ToS allow agent-driven bulk use?
4. ElevenLabs Music: does the rights table (Exhibit A) cover monetised YouTube?
5. Sonniss 2026 bundle licence text.
6. Demucs v4 weights licence.
7. Mapbox Static Images in monetised video.
8. FMP, Massive and Alpha Vantage display rights for charts in monetised video.
9. Imagen 4 discontinuation, and current Veo 3.1 per-second prices on Vertex.
10. YouTube's synthetic-content disclosure wording (not re-verified here).
