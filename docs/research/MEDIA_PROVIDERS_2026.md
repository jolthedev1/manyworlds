# Media providers for contemporary footage, music and SFX (2026 update)

Researched 2026-12-13. Scope: where an automated studio can get **authentic contemporary footage** (modern airports, offices, card payments, cities, factories, logistics), plus music and SFX that are safe on monetised YouTube. Free stock and AI generation have proven insufficient for this.

This file updates and corrects two earlier files: `PREMIUM_RESOURCES.md` (2026-12-12) and `MEDIA_SOURCES_AND_KEYS.md` (2026-12-12). It does not repeat their material on archives, data, voice or GPUs. Section 9 lists what changed.

## How reliable this is

- **Most vendor sites could not be opened.** The session allowlist blocked direct fetches or DNS for pexels.com, help.pexels.com, coverr.co, api.coverr.co, storyblocks.com, shutterstock.com, epidemicsound.com, developers.epidemicsound.com, developer.gettyimages.com, freesound.org, apppage.net, talhaaslan.com, pexafy.com and agentmarketcap.ai. Most findings therefore come from **search-engine extracts**.
- **What was opened directly:**
  - the Pixabay API docs page;
  - a GitHub PR;
  - live probes of `pixabay.com/api/` and `api.pexels.com`. Both hosts are reachable from this sandbox. With no key, Pexels returns 401 and Pixabay returns 400.
- **Labels used below:**
  - **[primary]** means a vendor's own page, read directly or quoted in a search extract.
  - **[secondary]** means a third-party review, aggregator or news site.
  - **[memory]** means prior knowledge that was not re-verified in this pass.
- **Re-check before buying.** Prices disagreed across sources, often by 1.5 to 2 times. Confirm every price and licence clause at checkout. Where sources conflict, both figures are given.

---

## 1. Ranked recommendation table

Volume tiers are in section 8. "Importance" is for this studio: long-form business and explainer videos, several channels, contemporary subjects.

| # | Resource | Link | Enables | Price and commitment (seen 2026-12-13) | Automation | Commercial / Content ID notes | Importance |
|---|---|---|---|---|---|---|---|
| 1 | **Storyblocks, Business-licensed plan** (Small Business or Business) | https://www.storyblocks.com/pricing | Unlimited contemporary HD/4K footage plus music and SFX. This is the main fix for the "modern subjects" gap | **Small Business** about $40/mo billed annually; a promo price of $32/mo was seen. **Unlimited All Access** (Individual licence) $30/mo annual, promo $24 [secondary: [PricingSaaS](https://pricingsaas.com/companies/storyblocks)]. **Business/Enterprise** are quote-only | **Official MCP server** (search and download), included with paid plans. The licence explicitly allows MCP downloads (§4) | The **Individual licence covers only the person who signed up**, not a company, and 1 YouTube channel (or 2 per a support blog). A studio entity needs the Business licence. Add channel IDs for whitelisting. Never register Storyblocks material in your own Content ID | **Critical** |
| 2 | **Epidemic Sound Pro** (Business or Business Plus beyond 3 channels) | https://www.epidemicsound.com/our-plans/pro-plan/ | Music and SFX with channel **safelisting**, stems and recuts | Pro $16.99/mo annual or $39.99 monthly. Business Plus from $100/mo annual (up to 10 channels and 10 seats) [secondary: [photutorial](https://photutorial.com/epidemic-sound-pricing/)] | **Official MCP server (beta)** with search **and download** tools; works on a paid subscription (§6.1) | Creator plan = 1 channel per platform, own channels only. Pro = 3 per platform plus business and client work (turnover caps apply) | **Critical** |
| 3 | **Pexels API** (existing key only) | https://www.pexels.com/api/ | Free modern 4K B-roll | Free. 200 req/h and 20k req/month by default | **New key issuance is paused** (§2). The key goes in the `Authorization` header, which the proxy can inject | Pexels licence allows free commercial use. API ToS bars ML training | **Critical if a key exists, otherwise unavailable** |
| 4 | **Coverr Pro** (API production tier) | https://coverr.co/developers | Free-licence modern lifestyle and office B-roll, plus MCP search | Pro about $10.80/mo billed annually ($129.60/yr) or $24 monthly list price. Ultimate $42/mo annual or $119 monthly [primary snippets: [pricing](https://coverr.co/pricing), [developers](https://coverr.co/developers)] | REST API (`Authorization: Bearer` header supported) and hosted MCP at `mcp.coverr.co/mcp` | The current licence covers commercial use, with attribution required **only on the free Demo tier** (§3) | High |
| 5 | **Pixabay API** (through a relay) | https://pixabay.com/api/docs/ | Second free modern pool, with 4K video renditions | Free. 100 req/60 s per key | Key is a **query parameter only** (§4), so a relay is needed for proxy injection | Content Licence allows commercial use. **"Systematic mass downloads are not allowed"**; cache responses for 24 h | High |
| 6 | **Getty Images MCP / API** (editorial) | https://developer.gettyimages.com/mcp/ | Real news, events, executives and brand footage that stock can't supply | **Quote only.** Credentials come through a Getty account representative | **Official MCP** (search, metadata, **download** of images and video), launched in 2026 | Editorial licences: no advertising or endorsement use. A documentary or news-style YouTube video is the classic editorial use [memory] | High at 30+ videos/mo |
| 7 | **Adobe Stock** (credit pack or plan) | https://stock.adobe.com/plans | Per-clip gap-filler from a huge contemporary video library | Plans with 1-3 videos/mo from $29.99/mo, about $22-24 per video. Credit packs 5 to 150 credits; video = 8+ credits [primary snippets: [plans](https://stock.adobe.com/plans)] | REST API (search, license, download); key in the `x-api-key` header. Full programmatic licensing reported as mainly Enterprise/ETLA [secondary] | Standard licence covers online video [memory]. The Jan 2026 terms prohibit using the API for ML | Medium |
| 8 | **Shutterstock** (consumer video plan, manual) | https://www.shutterstock.com/pricing/video | Large contemporary library; per-clip gap-filler | $59/mo annual for 5-20 clips/mo (official page per search). Third parties say $75-$149 | API subscriptions are **separate** from consumer plans and only work through the API. Self-serve API prices could not be found; current sources say "contact sales" | Getty-Shutterstock merger **terminated 7 Jul 2026**, so the two remain separate vendors | Medium |
| 9 | **ElevenLabs Starter/Creator** | https://elevenlabs.io/pricing | Eleven Music (trained on licensed data) and SFX on demand | $6 / $22 per month | Yes, API | Starter and above: commercial use incl. YouTube. Self-serve plans exclude film, TV, studio games (and radio per some sources) | Medium |
| 10 | **Pond5** (per clip, Reuters/editorial) | https://www.pond5.com | Hero news and archival clips | Per clip (editorial from about $79/clip); 10-download subscriptions | Partner API only | Royalty-free, perpetual | Medium (as needed) |
| 11 | **Freesound / Sonniss** | https://freesound.org, https://sonniss.com/gameaudiogdc | Real ambience (airports, offices, factories) | Free | Freesound API; Sonniss bulk download | CC0/CC-BY only on Freesound. **Sonniss 2026: AI-training use reportedly prohibited** | Medium |
| 12 | **Artlist Max Pro / Artgrid** | https://artlist.io/page/pricing | Cinematic footage plus music | Max $39.99/mo annual. Max Business $399/mo annual (7 members; required for companies with 50+ staff or agencies) [primary snippet / secondary] | **No footage API or MCP**. The Artlist MCP (`mcp.artlist.io`) does **generation only** | Pro licence: 3 channels per platform | Low-Medium |
| 13 | **Magnific (formerly Freepik) Videos API** | https://docs.magnific.com/api-reference/videos/videos-api | Stock video search and download by API | Pay-per-use API **ended 30 Jun 2026**; Business/Enterprise plan required. AWS listing shows Enterprise at $50k/12 mo | REST; `x-magnific-api-key` **header** | Licence = separate agreement (not seen) | Low (verify) |
| 14 | **Envato** | https://elements.envato.com | Footage, music, templates | Core from $16.50/mo annual | **MCP is search-only** (a proof of concept; no downloads) | Per-project licence registration | Low |
| 15 | **Shutterstock / Adobe / Getty / Reuters API enterprise deals** | n/a | Full agentic licensing | $10k-$50k+/yr (estimates) | Yes | Contract | Only at 100/mo |

**Do not use:** Suno or Udio output (§6.5). BBC Sound Effects under the RemArc licence (non-commercial; §6.4). MusicGen weights (non-commercial). Mixkit (no API). Videvo (no current API information found).

---

## 2. Pexels API: is it issuing keys?

**Answer: no.** The owner heard correctly. New self-serve keys are paused.

- **The official notice.** The official API page says **"New API key issuance is currently paused."** The same notice appears in many localised versions (de, es, hu, ro, uk, and others) [primary: [pexels.com/api](https://www.pexels.com/api/), via search extract].
- **Timing.** The pause has been in effect **since at least 2 Oct 2026**. A public GitHub PR dated 2026-10-02 switched from Pexels to Pixabay, citing "Pexels' own help docs confirm new API key issuance is currently paused" [secondary, read directly: [GitHub PR #469](https://github.com/jtowey7/household-state-engine/pull/469)]. A help-centre article carrying the notice was described as about 45 days old in mid-Dec 2026 [secondary].
- **No end date.** No resumption date or reason was found.
- **Docs are inconsistent.** One blog notes the API documentation still says keys are issued instantly, which contradicts the API page [secondary: [talhaaslan.com](https://talhaaslan.com/en/blog/pexels-api-new-key-issuance-paused-what-it-means-and-the-best-alternatives/), not fetchable].
- **What to do now:**
  - **If the studio already has a key, it still works.** Treat it as irreplaceable. Pexels help says users cannot change keys themselves; write to **info@pexels.com** to replace or cancel a key [primary snippet: [help article](https://help.pexels.com/hc/en-us/articles/47739416247833-How-do-I-change-my-API-key), updated 29 Oct 2025].
  - **If there is no key.** The only official route seen is the partnership contact for "high traffic platforms" on the API page. Write to Pexels explaining the use case and ask for a key. There is no guarantee it will be granted.
  - **Avoid "Pexels mirror" services** (for example Pexafy). They are unofficial. Content obtained through them may still be under the Pexels licence, but it falls outside the Pexels API ToS, and that provenance is hard to defend in a Content ID dispute.
- **Limits (unchanged).** 200 req/h and 20,000 req/month by default. Limits can be lifted free for eligible platforms. Abuse, including working around the rate limit, leads to termination [primary snippet: [help 900005852323](https://help.pexels.com/hc/en-us/articles/900005852323)].
- **Terms:**
  - The ToS was last updated **15 Nov 2024**, so no 2025-2026 ToS revision was found [primary snippet: [ToS](https://pexels.com/terms-of-service)].
  - It prohibits scraping and automated collection "for unauthorised purposes", **explicitly including machine-learning purposes**. Pipeline use for editing is fine. Do not feed Pexels media into LoRA or model training.
  - API guidelines require a visible "Photos/Videos provided by Pexels" credit link in apps. Credit in the video description is good practice.
  - Since 2025-26 the Acceptable Use Policy bars **uploads** of generative-AI content to Pexels. This is a contributor rule, but it means the library stays camera-originated, which is useful for authenticity [primary snippet: [AUP](https://www.pexels.com/acceptable-use-policy/)].
- **Proxy fit.** Pexels authenticates with an `Authorization: <key>` header [memory, long-standing; consistent with the 401 seen live]. The proxy can inject it.

---

## 3. Coverr: API terms, pricing, MCP

### 3.1 Resolving the licence conflict

There are two conflicting statements:

- **Current pages, 2026.** These are coverr.co/license (titled "Full Terms for Stock, AI & API (2026)") and coverr.co/developers. They say all API tiers are licensed for commercial use. The free tier is "free for commercial and non-commercial use". **Demo-tier apps must credit Coverr; Pro and higher plans do not.** The licence also says Coverr keeps its videos free for commercial use "as long as it's not by competitors" [primary snippets: [licence](https://coverr.co/license), [developers](https://coverr.co/developers)].
- **Legacy API docs.** These are `coverr.co/api/docs/` and `api.coverr.co/docs/start/`. They say access is free "as long as you don't charge for it yourself, AKA re-sell or use the videos for commercial use" [primary snippet].

**Conclusion:**

- The 2026 licence page is newer and is the stated "full terms for stock, AI & API". It governs. The legacy sentence is about **reselling access to the API** (building a competing stock service), which the competitor carve-out preserves.
- A YouTube studio using clips inside edited videos is not a competitor.
- **Commercial use on monetised YouTube is allowed.** On the Pro tier no attribution is needed. On the Demo tier, credit Coverr; the description field is the safe place.
- **Residual risk is low, but get it in writing.** Email Coverr support and ask them to confirm, then file the reply in the rights manifest. The current licence also warns that recognisable people and private property may need releases for some commercial uses, which matters for ads, not editorial explainers.
- **Content ID.** A third-party blog says Coverr does not register its library in Content ID [secondary]. No official statement was found.

### 3.2 API tiers and pricing (conflicting presentations, same numbers)

| Tier | List price, monthly billing | Price billed annually | API |
|---|---|---|---|
| Free / Demo | $0 | $0 | 50 req/h, full API access, credit Coverr |
| Basic | $5/mo (20k AI credits) | $4.20/mo | Demo limits [secondary: tracker, 25 Aug 2026] |
| Plus | $12/mo (75k credits) | $6.60/mo | Premium content unlocked |
| **Pro** | $24/mo (125k credits) | **$10.80/mo ($129.60/yr)** | **Production: 2,000 req/h, no monthly cap** |
| Ultimate | $119/mo (500k credits) | $42/mo ($504/yr) | "Unlimited*" / custom limits for agents |

Sources: [coverr.co/pricing](https://coverr.co/pricing), [coverr.co/developers](https://coverr.co/developers) [primary snippets]. The annual and monthly figures look like the same plans shown on different billing toggles.

### 3.3 Coverr REST API and MCP server

- **REST authentication.** The key can be sent as an `api_key` query parameter **or** an `Authorization: Bearer` header, so it is proxy-compatible [primary snippet: [api.coverr.co/docs/auth](https://api.coverr.co/docs/auth/)].
- **Download URLs.** Video URLs are **not returned by default** in list and search responses. Downloads use `urls.mp4_download`, which are tokenised URLs [primary snippet: [videos docs](https://api.coverr.co/docs/videos/)].
- **MCP endpoint.** `https://mcp.coverr.co/mcp`, using Streamable HTTP. Authentication is by `x-coverr-api-key`, `x-api-key` or `Authorization: Bearer` (in that precedence), or OAuth. For Claude connectors, set auth to None and add the `x-api-key` header [primary snippets: [api.coverr.co/docs/mcp](https://api.coverr.co/docs/mcp/), [coverr.co/mcp](https://coverr.co/mcp)].
- **MCP tools.** The documented tool is `get_videos`, which takes an optional `query`. The docs list was truncated, so a download tool was not confirmed. AI generation through the MCP spends account AI credits.
- **MCP pricing.** The marketing page says "1,000 free calls a month" for search. The developers page says 50/h. These may refer to different products.
- **Verdict.** Worth $130/yr as a third free-licence pool with a production rate limit and header auth. The library is lifestyle-heavy and smaller than Pexels/Pixabay, so expect fewer hits on industrial and logistics subjects [memory].

---

## 4. Pixabay API: key handling, limits, terms

- **The key is a query parameter only.** The official docs list `key` (required) as a URL parameter, and the examples append it to the URL. No header option is documented [primary, read directly: [pixabay.com/api/docs](https://pixabay.com/api/docs/)].
- **Header probes were inconclusive.** Live probes from this sandbox sent `Authorization: Bearer x` and `X-Api-Key: x` without `key=`. Both returned the same `[ERROR 400] Invalid or missing API key` as no key at all, which proves nothing without a real key. Third-party integration guides say "no authentication headers; query parameters only" [secondary: [rapidevelopers](https://www.rapidevelopers.com/md/flutterflow-integrations/pixabay-api), [Bubble forum](https://forum.bubble.io/t/invalid-api-key/180925)].
- **Treat it as header-incapable.** One cheap test is worth running once a key exists: send it only in `Authorization: <key>` and see whether the request succeeds. Expect it to fail.
- **Ways round the proxy limit, in order of preference:**
  1. **A tiny relay** (for example a Cloudflare Worker or a small VM). It accepts `Authorization: Bearer <key>` from the proxy and forwards to `https://pixabay.com/api/?key=...`. Add the relay host to the allowlist and have the proxy inject the header. Cost is about $0. It keeps the key out of the sandbox.
  2. **A plain environment variable.** Store the free key as a session environment variable. This is lower effort, but the value is stored in plain text on the environment. The key is free and revocable, so the owner may accept this; it is their call.
  3. **Skip Pixabay** where Coverr or Pexels cover the subject.
- **Limits.** 100 requests per 60 s **per key, not per IP**. Status is reported in `X-RateLimit-Limit`, `-Remaining` and `-Reset` headers. Going over returns HTTP 429. Limits can be raised "if needed" when the API is implemented properly [primary].
- **Caching.** "Requests must be cached for 24 hours." [primary]
- **Usage intent.** The API is "meant for real human requests"; **"Systematic mass downloads are not allowed."** [primary] A pipeline that searches per beat and downloads the few clips it actually uses is defensible. Bulk-harvesting a local library is not.
- **Hotlinking:**
  - Image URLs may be used only to temporarily display search results; **permanent hotlinking is not allowed**, so download anything used.
  - **Videos may be embedded, but storing them on your own server is recommended** [primary]. Rendering into video means downloading, which is fine.
- **Attribution.** The API asks you to show Pixabay as the source "whenever search results are displayed" (UI only). No credit is needed in the final video [primary].
- **Full API access.** `fullHDURL`, `imageURL` and `vectorURL` (original-resolution images) need "full API access" approval through the support form [primary]. Video renditions are not gated.
- **Commercial use.** The docs page defers to the Content Licence and ToS. The Content Licence allows commercial use without attribution. It prohibits selling or redistributing unaltered files and uses implying endorsement by identifiable people or brands [memory]. Pixabay **music** is outside the API and has a history of third-party Content ID claims [memory].

---

## 5. Stock footage providers

### 5.1 Storyblocks (detail)

**MCP server.** This is **official** [primary: [news post](https://www.storyblocks.com/resources/news/introducing-storyblocks-mcp-server), [storyblocks.com/ai/mcp](https://www.storyblocks.com/ai/mcp), [help: What is the Storyblocks MCP](https://help.storyblocks.com/en/articles/17173849-what-is-the-storyblocks-mcp)].

- **Scope.** It covers search and download across about 10M assets: footage, music, SFX, images and templates. It supports **batch search**, which the site and its conversational search cannot do.
- **Search and download.** Free accounts can search. **Only active subscribers can download.**
- **Plans.** It is listed as included with all paid plans, including Essentials, Small Business and Business.
- **Clients.** Setup is documented for Claude Desktop/claude.ai and ChatGPT connectors (paste the link, then sign in to Storyblocks). Storyblocks says it "also works with AI agents, so you can direct them to search and download assets".
- **Third-party details** [secondary: apppage.net listing, not fetchable]:
  - URL `https://mcp.storyblocks.com/mcp`, with OAuth sign-in;
  - **17 tools**: search, filter counts, similar-items, item details (formats, resolutions, duration, keywords) and download;
  - Claude confirms each download before it is licensed to the account.
- **No Claude Code or headless guide was found.** Claude Code supports HTTP MCP with OAuth through `/mcp` [memory]. A cloud session would need the owner to complete the OAuth sign-in once. `OWNER_ACTIONS.md` already notes it is "not connected to cloud sessions yet".

**Are agent-driven downloads permitted on the consumer subscription? Yes, through the MCP, within limits.**

- The licence states that you **"may access and download from the Platform using Storyblocks' Model Context Protocol (MCP) application or integration"** [primary snippet: [Individual licence](https://www.storyblocks.com/license/individual-license), last updated 18 Jun 2026].
- **Allowed:** download through the MCP.
- **Not allowed:** a custom scraper against the website. Licence terms say a download limit "may be put in place". The Business licence names "scraping, caching, and/or stockpiling content" as abuse. A third-party article paraphrases this as "no automation or scripts to scrape high volumes" [secondary].
- The pricing page says "We do not cap or restrict download limits", which is in tension with the licence clauses above.
- **Practical rule:** download only clips actually placed in a cut, one MCP call at a time, and never pre-harvest a library.

**Licence scope (the important correction).**

- The **Individual licence "does not cover any other individual, entity, and/or company"**. It indemnifies only the person who signed up. Sharing a login is prohibited [primary snippets: [licence](https://www.storyblocks.com/license/individual-license), [2021 update post](https://blog.storyblocks.com/news/our-individual-license-update/)].
- A studio publishing on company-owned channels should be on a **Business licence** (Small Business or above). That plan covers seat holders and the entity.

**YouTube.**

- **Channel limits:**
  - The licence-comparison page lists the Individual licence as covering **1 YouTube channel**, with "multiple channels" on business options [primary: [comparison](https://www.storyblocks.com/license-comparison)].
  - A Storyblocks support blog says "up to two" channels for an individual membership [primary: [blog](https://www.storyblocks.com/resources/blog/youtube-content-id-claims-stock-audio)].
- **Whitelisting.** Add the channel ID to the account; Storyblocks releases claims within about 72 h ([help 5166961](https://help.storyblocks.com/en/articles/5166961-why-am-i-getting-a-content-id-claim-on-behalf-of-storyblocks)).
- **What Storyblocks fingerprints.** It registers **music** in Content ID (contributors must be exclusive for music). Footage claims are rare [memory].
- **Never register Storyblocks material** in your own Content ID.

**Pricing 2026** [secondary unless noted]:

| Plan | Price | Notes |
|---|---|---|
| Essentials | $21/mo annual (promo $16.80); $42 monthly per one source | Limited library, no 4K [memory] |
| Unlimited All Access | $30/mo annual ($360/yr; promo $24); $65 monthly reported | 1 user, Individual licence, 4,500 AI credits/mo |
| **Small Business** | **$40/mo annual (promo $32)**; about $60 per one review | Small Business licence, 6,000 AI credits/mo |
| Business / Enterprise | Quote | Multi-seat, multi-channel, $1M indemnity, perpetual rights; **API on Enterprise only** |

Sources: [PricingSaaS](https://pricingsaas.com/companies/storyblocks), [checkthat.ai](https://checkthat.ai/brands/storyblocks/pricing), [frontdeskreview](https://frontdeskreview.com/software/stock-media/storyblocks/). One source says annual billing only. **Check the live page.**

**API (enterprise).** Quote only. Free test keys (unlimited search, 5 downloads per type) are carried over from the previous report. Pricing is likely bundled (seats, brands, indemnity), not per download. Partners include Magix and MindEdge [primary: [storyblocks.com/enterprise](https://www.storyblocks.com/enterprise)]. **The MCP removes most of the need for the API at this studio's scale.**

### 5.2 Other footage providers

| Provider | Monetised YouTube | Programmatic access | Cost | Content ID | Verdict |
|---|---|---|---|---|---|
| **Shutterstock** | Standard licence covers online video [memory] | API **subscriptions are separate products** and only work through the API. The 2019 self-serve tiers exist, but 2026 sources say production needs "contact sales" (free tier 100 req/h for testing). Official MCP reportedly has **1 tool, search only** at `shutterstock.com/cciq/mcp` (third-party check, Aug 2026). ChatGPT "licensed content app" launched 1 Apr 2026 [primary: [IR](https://investor.shutterstock.com/node/14606)]. Unofficial MCP wrappers (Composio, MCPBundles) license through the API | Consumer video plan $59/mo annual for 5-20 clips (official page per search) vs $79-149 elsewhere. Single clips $65-$399 [secondary: [photutorial](https://photutorial.com/shutterstock-video-pricing/)] | Music (PremiumBeat) is in Content ID [memory] | Manual gap-filler. Get an API quote only at 100/mo |
| **Adobe Stock** | Yes [memory] | API (search, licence, download; `x-api-key` and `x-product` headers; Video_HD/Video_4K). **Jan 2026 terms: no ML use; Unmetered-plan API access only for delegated seat holders** [primary: [PST Jan 2026](https://www.adobe.com/cc-shared/assets/pdf/legal/servicetou/stock-product-specific-terms-en-us-20260116.pdf)]. Full programmatic licensing reportedly Enterprise/ETLA [secondary] | $29.99/mo plan includes 1 video/mo; about $22-24/video on credit plans; credit packs 5-150 (credits valid 1 yr); video 8 credits on most plans [primary snippets] | Rare for footage | Good per-clip fallback; test the API with a personal account first |
| **Getty Images / iStock** | Editorial: yes for news-style documentary; not for ads [memory] | **Official MCP server** at `mcp.gettyimages.com/v1` (OAuth 2.0; search, metadata, **download image and video**; creative, editorial, news, sport, archival). Credentials **through a Getty account rep**, under an existing licence agreement. Also listed as a Claude connector [primary: [developer.gettyimages.com/mcp](https://developer.gettyimages.com/mcp/), [Claude connector](https://claude.com/marketplace/connectors/getty-images), [StockTitan](https://www.stocktitan.net/news/GETY/getty-images-launches-mcp-server-to-connect-creative-and-editorial-elmj8tljnwh0.html)]. iStock coverage via MCP not confirmed | Quote. A third-party "$149/mo" figure is unverified | Getty video not generally fingerprinted [memory] | **The best agentic route to real contemporary news footage.** Ask for a quote once volume justifies it |
| **Pond5** | Yes (royalty-free, perpetual) | API is partner-only | Per clip, credit packs, or subscriptions with **10 downloads/mo** ([membership](https://www.pond5.com/membership)). Footage plan about $999/yr reported. New-user music $10/mo, music+SFX $15/mo (Nov 2026) [secondary] | Contributor music is a higher claim risk [memory] | Per-clip hero editorial (Reuters collection) |
| **Artlist / Artgrid** | Personal: 1 channel per platform, own channels only. **Pro: 3 per platform**. Max Business for 50+ staff or agencies | **No footage API or MCP.** `mcp.artlist.io` = generation only (image, video, music, VO; beta, Aug 2026). Enterprise API = music | Max $39.99/mo annual; Max Business $399/mo annual (7 seats); Artgrid HD/4K about $30/$40 per month annual [secondary] | Music cleared via licence | Quality is high, but no automation. Skip for the pipeline. (Artlist cut about 40% of staff in Jun 2026 [secondary: Calcalist], a vendor-stability flag) |
| **Envato** | Per-project licence | **Official MCP (`mcp.envato.com/mcp`, no OAuth): search only, "early proof-of-concept"; downloads not supported** [primary: [help](https://help.elements.envato.com/hc/en-us/articles/64422929040025-Envato-MCP-server-Search-Envato-from-your-AI-assistant)]. No public API | Core from $16.50/mo annual | Music cleared via licence certificate [memory] | Watch; not usable for automation yet |
| **Filmsupply** | Per-project rights-managed | No | From $219/clip (web/social) [secondary: [FitGap](https://us.fitgap.com/products/009088/filmpac), [licenseorg](https://licenseorg.com/guide/video/filmsupply)] | n/a | Too expensive per video |
| **Dissolve** | Check the licence tier | One 2026 comparison lists "API delivery" (unverified) | Base clip price not found; Priority add-on from $49/clip [secondary] | n/a | Low |
| **Motion Array** (Artlist-owned) | Yes [memory] | No | $14.99-$29.99/mo; sources conflict [secondary] | n/a | Low |
| **Videvo** | Mixed per-clip licences | Legacy free API on application; **no 2026 information found** | n/a | n/a | Skip |
| **Vecteezy** | Pro: commercial, no attribution | API: free test tier; paid about $40-50/mo for 500 downloads (2024 figures) [primary page + secondary] | | Some items editorial-only | Low; re-quote if needed |
| **Magnific (Freepik)** | Per licence agreement | **Videos API**: `GET /v1/videos`, `/v1/videos/{id}`, `/v1/videos/{id}/download`; header `x-magnific-api-key`; rebrand 28 Apr 2026, old `api.freepik.com` still works [primary: [docs](https://docs.magnific.com/api-reference/videos/videos-api)]. **Pay-per-use API ended 30 Jun 2026**; needs a Business/Enterprise plan [primary snippet: [docs](https://docs.magnific.com/introduction-payg)] | Enterprise $50k/yr on AWS Marketplace; Business price not found | n/a | Only if a Business-plan quote is cheap. Header auth suits the proxy |
| **Mixkit** | Free licence (some items "Restricted") | No API | Free | n/a | Skip |
| **Wirestock** | n/a | Contributor-side distribution platform, not a buyer library | n/a | n/a | Not applicable |
| **Reuters Connect** | Editorial | Channels API; no self-serve. Single-asset archive licensing by card; subscriptions custom | Estimated $10k-$50k/yr for small digital publishers [secondary: [DataResearchTools](https://dataresearchtools.com/reuters-connect-api-2026-pricing-coverage-how-to-get-access/)] | Reuters claims its own uploads [memory] | Use Pond5's Reuters collection per clip instead |
| **AP (Newsroom / Archive)** | Editorial | Self-serve licensing platform (2023); no price found | Quote | AP and British Movietone YouTube uploads are claimed | Per-clip only |

**Content ID and footage, general rule [memory].** Stock libraries rarely fingerprint **video** in Content ID. Claims almost always come from **music**, or from contributors who wrongly registered footage. Keep a rights manifest per clip (source, licence ID, download receipt) so any claim can be disputed within the 30-day window.

**Getty-Shutterstock merger.**

- The US DoJ cleared it without conditions in Feb 2026.
- The UK CMA's final report (19 May 2026) required divestment of Shutterstock's editorial business.
- **Getty terminated the merger agreement on 7 Jul 2026** [primary: [Getty 10-Q](https://www.sec.gov/Archives/edgar/data/0001898496/000162828026055246/gety-20260630.htm), [CMA](https://www.gov.uk/government/news/getty-abandons-shutterstock-merger-plans)].
- The two remain independent, competing suppliers.

---

## 6. Music, SFX and ambience

### 6.1 Epidemic Sound

- **MCP (beta, official).**
  - **Tools** (per listings): `SearchRecordings`, `SearchSimilarToRecording`, `SearchSoundEffects`, `SearchSimilarToSoundEffect`, `SearchExternalReferences`, **`DownloadRecording`, `DownloadRecordingEdit`, `DownloadSoundEffect`**, `EditRecording`, `PollEditRecordingJob`, plus voice-over tools (excluded from the Claude directory connector).
  - **Download is confirmed.** The press release says customers can "search…, preview and download tracks, and create recuts, loops, and stems directly inside Claude".
  - **Subscription.** Search and preview work free; **downloading needs an active paid subscription**.
  - **Connection.** Endpoint `https://www.epidemicsound.com/a/mcp-service/mcp`. Connect through the Claude directory connector, a custom connector with OAuth, or an **MCP Server API key**. The key is a header, so it suits the proxy.
  - Sources: [primary: [press release](https://corporate.epidemicsound.com/press-and-media/press-releases/2026/epidemic-sound-launches-mcp-connector-in-claudes-directory/), [MCP docs](https://developers.epidemicsound.com/docs/mcp/), [tools page](https://www.epidemicsound.com/tools/mcp/)]. Tool counts differ between listings (10 vs 16), so trust `tools/list`.
  - This **resolves open question 3** in `PREMIUM_RESOURCES.md`: MCP does return downloadable audio.
- **Partner API.** Contract-only. Not needed now that the MCP can download.
- **Plans and channels:**

| Plan | Price | Channels | Business use |
|---|---|---|---|
| Creator | $9.99/mo annual | **1 per platform**, "individual creators… own channels" | No brand/company marketing or ads |
| **Pro** | $16.99/mo annual / $39.99 monthly | **3 per platform** | Business and client work; brands under $10M turnover, agencies/publishers/production companies under $5M |
| Pro Plus (third-party label only) | $39.99-$79.99/mo (conflict) | 5 per platform (one source) | Not found on Epidemic's own pages |
| Business | $30-$75/mo (conflict) | **1 per platform per admin** ([help](https://help.epidemicsound.com/hc/en-us/articles/33405023521554-Business-Plan)) | Adds internal and event use |
| **Business Plus** | from $100/mo annual | **Up to 10 channels**, up to 10 seats | Revenue up to $25M |
| Enterprise | Quote | Custom | Turnover over $10M |

Sources: [primary snippets: [Pro plan](https://www.epidemicsound.com/our-plans/pro-plan/), [Business](https://www.epidemicsound.com/our-plans/business-plan/), [which plan](https://www.epidemicsound.com/how-it-works/which-plan-is-right-for-you/)]; prices [secondary: [photutorial](https://photutorial.com/epidemic-sound-pricing/), [activepieces](https://www.activepieces.com/blog/epidemic-sound-pricing-plans-and-costs-2026-guide)].

- **Safelisting rules.** Safelist channels **before** publishing. Videos published during a subscription stay cleared. Content soundtracked after the subscription lapses is not cleared.

### 6.2 Other music libraries

| Service | Programmatic | YouTube safety | Price | Verdict |
|---|---|---|---|---|
| **Uppbeat** | No API | Safelist: **Premium 3 channels, Business 10** (clears only videos published after safelisting). **New licence terms for subscriptions started after 08:30 GMT, 2 Sep 2026**; older subs are on the "legacy licence" [primary: [legacy licence](https://uppbeat.io/uppbeat-legacy-license), [safelist help](https://uppbeat.io/help-center/channel-safelisting)] | Premium about $6.99-8.99/mo [secondary] | Cheap manual backup; read the new licence before buying |
| **Artlist** (music) | Enterprise music API (quote); MCP is generation only | Personal 1 channel per platform; Pro 3 | Music & SFX Social $9.99/mo annual | Low |
| **Musicbed** | No | SyncID auto-clears; **$16.99 tier excludes monetised YouTube**; about $49/mo is the first tier covering monetisation. Plans renamed Individual/Business/Enterprise (Nov 2026) with prices hidden [secondary: [creatorstackclub](https://www.creatorstackclub.com/software/musicbed)] | about $49/mo+ | Low (cost) |
| **Soundstripe** | REST API `api.soundstripe.com` (JSON:API, token, 25 req/s, songs, SFX, playlists); **partner pricing negotiated**; keys server-side only [secondary: apis.io; primary: [enterprise-api](https://soundstripe.com/enterprise-api)] | Auto-clearance advertised | Consumer from about $12.50/mo [secondary] | Only if Epidemic's MCP fails |
| **Audio Network / APM** | Quote | Production-music libraries; clearance by licence | Not found this pass | Low |
| **YouTube Audio Library / Creator Music** | n/a | Paid Creator Music licences reportedly **ended 10 Aug 2026** [secondary: Affiverse, jackrighteous] | Free tier remains | Free fallback, manual |

### 6.3 SFX and ambience

- **Freesound.** Free API. Filter to CC0/CC-BY (exclude NC). Token auth is accepted as an `Authorization: Token <key>` header as well as a `token` parameter [memory], which suits the proxy. The host is currently **blocked by the allowlist** (403 seen this pass).
- **Sonniss #GameAudioGDC 2026.** Free, royalty-free, no attribution, unlimited projects. **No resale as a library or pack. AI/ML training is prohibited** (also in the 2024 licence) [secondary: [rekkerd](https://rekkerd.org/sonniss-releases-gdc-2026-game-audio-bundle/), zeli.app, gamefromscratch]. Read `License.pdf` in the zip to confirm.
- **Epidemic and Storyblocks SFX.** Included in those subscriptions, with the same clearance.
- **ElevenLabs SFX.** Covered by a paid plan (Starter and up).

### 6.4 BBC Sound Effects: not usable for monetised YouTube

- **Licence.** The RemArc licence covers personal, educational or research use only [secondary quoting BBC: [diyphotography](https://www.diyphotography.net/the-bbc-sound-effects-archive-is-now-free-to-download-with-over-33000-files/), [Freesound forum](https://freesound.org/forum/legal-help-and-attribution-questions/45079)].
- **Monetised video counts as commercial.** BBC guidance: if you monetise, or the content is ad-funded or sponsored, it is commercial. Commercial licences go through **Pro Sound Effects**.
- **Social upload clause.** One article reports a "no uploading to social media" clause.
- **Verdict.** Exclude BBC files from the pipeline unless bought from Pro Sound Effects.

### 6.5 Generative music: status and risk

| Option | Commercial status (Dec 2026) | Legal risk | Verdict |
|---|---|---|---|
| **ElevenLabs Eleven Music** | Starter ($6) and above: commercial incl. YouTube; film/TV/studio games (and radio per some sources) excluded on self-serve; trained on licensed data (Merlin, Kobalt) [secondary: [gradually.ai](https://www.gradually.ai/en/elevenlabs-music/), [bigvu](https://bigvu.tv/blog/elevenlabs-pricing-2026-plans-credits-commercial-rights-api-costs/)] | Low; Content ID handling not documented | **Best generative option.** Keep generation receipts |
| **Stable Audio 2.5** | API about $0.20 per file (Stability and fal); paid-plan output commercial; **Enterprise licence needed if revenue is over $1M** [secondary; primary: [stability.ai/license](https://stability.ai/license)]. Trained on licensed (AudioSparx) data [memory] | Low | Good for ambience beds and stingers |
| **Suno** | Warner **settled** (Nov 2025, licensing deal; downloads kept with paid-tier caps). **UMG and Sony sued again on 18 Sep 2026** (Boston, V6 model, about 60k recordings) [secondary: [settlementinsight](https://settlementinsight.com/suno-lawsuit), [aivortex](https://www.aivortex.io/legal/ai-case-law/suno-udio-music-ai/)] | **High**: active litigation; outputs can resemble catalogue tracks; Content ID exposure | **Do not use** |
| **Udio** | UMG settled 29 Oct 2025 (and Warner); **public downloads disabled**; pivoting to a licensed walled-garden platform [secondary: [MBW](https://www.musicbusinessworldwide.com/universal-and-warner-press-court-to-end-us-musicians-lawsuit-over-udio-suno-deals/)] | Cannot export | Not viable |
| **ACE-Step 1.5** (open weights) | Code and model cards **MIT**; card says outputs may be used commercially. The weights repo lacks a LICENSE file. Variants built on Qwen2.5-Omni-3B inherit a **non-commercial** Qwen research licence [primary: [HF card](https://huggingface.co/ACE-Step/acestep-v15-base/blob/main/README.md), [HF discussion](https://huggingface.co/ACE-Step/Ace-Step1.5/discussions/27)] | Medium: training-data provenance is undisclosed | Usable for internal cues with care; prefer licensed-data models for publication |
| **YuE** | Apache-2.0 [memory] | Medium: data provenance | Same caveat |
| **MusicGen** (Meta) | Code MIT; **weights CC-BY-NC 4.0** [memory] | n/a | **Not for monetised use** |

---

## 7. Proxy and automation compatibility (header injection)

The network proxy can only inject credentials into **headers**. This table shows which providers fit.

| Provider | Auth | Proxy-injectable? |
|---|---|---|
| Pexels | `Authorization: <key>` | Yes |
| Pixabay | `?key=` query only | **No.** Use a relay or an env var (§4) |
| Coverr REST / MCP | `Authorization: Bearer` / `x-api-key` | Yes |
| Epidemic MCP | API key header or OAuth | Yes (key) |
| Storyblocks MCP | OAuth sign-in | Needs the owner to complete OAuth once |
| Getty MCP | OAuth 2.0 (credentials from rep) | Needs a contract |
| Adobe Stock | `x-api-key` + `x-product` (+ OAuth for licensing) | Partly |
| Magnific | `x-magnific-api-key` | Yes |
| Freesound | `Authorization: Token` [memory] | Yes, once the host is allowed |
| Shutterstock | OAuth bearer | Yes, with an API subscription |
| Envato MCP | none (search only) | n/a |

---

## 8. Portfolio economics and recommended stacks

**Assumptions [estimate].**
- A 10-15 min long-form video needs about 40-80 B-roll shots.
- Of those, about 15-35 must be authentic contemporary footage. The rest are archive, graphics or generated.
- Plus 2-4 music cues and 20-60 SFX.

**Fixed overhead vs incremental cost.**

- **Fixed (shared) overhead:**
  - Storyblocks, Epidemic, Coverr Pro and an ElevenLabs tier are flat subscriptions.
  - They are **shared across channels only up to each plan's channel and seat limits**: Storyblocks Individual = 1 (or 2) channels; Epidemic Pro = 3 per platform; Business Plus = 10; Uppbeat Premium = 3, Business = 10; Artlist Pro = 3.
  - Beyond those limits, cost steps up by tier, not per video.
- **Incremental per video:**
  - per-clip purchases (Adobe at about $22-24/video-clip, Shutterstock $12-$65+, Pond5 editorial from $79, Getty editorial by quote);
  - generative audio (ElevenLabs credits, Stable Audio about $0.20/file);
  - API overage.
- **Licensing scope also scales with the studio, not volume.** A company publishing on several brand channels needs Business-class licences (Storyblocks Business, Epidemic Pro/Business), whatever the video count.

### 8 videos/month (1-3 channels)

| Item | Monthly cost | Type |
|---|---|---|
| Storyblocks **Small Business** (MCP downloads) | about $40 (promo $32) | Fixed |
| Epidemic **Pro** (3 channels per platform, MCP download) | about $17 | Fixed |
| Coverr Pro (annual) | about $11 | Fixed (optional) |
| Pexels (existing key) + Pixabay via relay + Freesound | $0 | Free |
| Per-clip hero buys (Adobe credit pack or Pond5), about 2/mo | about $50 | Incremental |
| **Total** | **about $70 fixed (about $8.75/video) + about $6/video in clips** | |

**Lean variant:** drop Coverr and per-clip buys, which brings fixed cost to about $57, or about $7/video. This is above the $5 target at this volume. Storyblocks alone is $5/video at 8 videos/month.

### 30 videos/month (3-6 channels)

| Item | Monthly cost | Type |
|---|---|---|
| Storyblocks Business (multi-channel, 2-3 seats) | Quote; estimate $80-150 | Fixed |
| Epidemic **Business Plus** (up to 10 channels, 10 seats) | from $100 | Fixed |
| Coverr Pro | about $11 | Fixed |
| ElevenLabs Creator (Eleven Music and SFX fill-ins) | $22 | Fixed |
| Adobe Stock plan or credit packs (about 10 hero clips/mo) | about $100-240 | Incremental |
| **Total** | **about $230-280 fixed (about $8-9/video) + $3-8/video in clips** | |

At this volume, **ask for quotes** from Getty (MCP editorial) and the Storyblocks Enterprise API, and compare them against the effective per-clip cost.

### 100 videos/month (10+ channels)

| Item | Monthly cost | Type |
|---|---|---|
| Storyblocks Enterprise (API + MCP, multi-brand, perpetual rights) | Quote (likely $5k-15k/yr) [estimate] | Fixed |
| Epidemic Enterprise (or 2× Business Plus) | Quote / $200+ | Fixed |
| Getty Images MCP (editorial footage for news-driven beats) | Quote | Fixed + per-asset |
| Adobe Stock or Shutterstock API enterprise | Quote ($10k+/yr reported for Shutterstock) | Fixed |
| Generative audio (ElevenLabs Pro $99) | $99 | Fixed |
| **Total** | **roughly $1.5k-4k/mo (about $15-40/video) in licensing** | |

The contracts buy indemnity, perpetual rights and agentic licensing at scale.

### Recommendation in one line per tier

- **8/mo:** Storyblocks Small Business + Epidemic Pro + existing free APIs, with per-clip Adobe for heroes.
- **30/mo:** add Epidemic Business Plus, Coverr Pro and an Adobe plan; get Getty and Storyblocks API quotes.
- **100/mo:** negotiate Storyblocks Enterprise and Getty MCP; Epidemic Enterprise.

---

## 9. Corrections to earlier files

1. **Pexels.** Both earlier files say to "get a free key". **New keys are paused** (since at least Oct 2026). `KEYS.md` and `OWNER_ACTIONS.md` item B4 depend on an existing key.
2. **Coverr.** "Terms conflict" is resolved in favour of commercial use (2026 licence page). Demo tier = attribution; Pro = production 2,000/h for about $10.80/mo annual. REST and MCP accept header auth.
3. **Storyblocks:**
   - Consumer plans **do** allow agent downloads, but only through the official MCP.
   - The Individual licence **does not cover a company**, so use a Business-licensed plan.
   - Channel limit is 1 (comparison page) or 2 (blog), not "add your channel" without limit.
4. **Epidemic MCP downloads** are confirmed (`DownloadRecording` and related tools). The Creator plan is personal (1 channel per platform). Use Pro or Business for a studio.
5. **Getty** now has an official MCP with video download (contract required). It was "partner-only, no automation" in `PREMIUM_RESOURCES.md`.
6. **Getty-Shutterstock merger was terminated** (7 Jul 2026).
7. **Shutterstock self-serve API.** No 2026 price evidence was found; current sources say "contact sales". Consumer video plans do not work through the API.
8. **Magnific/Freepik.** The pay-per-use API ended on 30 Jun 2026.
9. **Envato** now has an MCP, but it is search-only. **Artlist's** MCP is generation-only.
10. **Sonniss 2026** licence reportedly bans AI training. **BBC SFX** are not usable on monetised YouTube.
11. **Uppbeat** licence changed for subscriptions started after 2 Sep 2026.

## 10. Open items to verify

1. Storyblocks: exact MCP tool list, OAuth flow in Claude Code or cloud sessions, Small Business channel count, and whether Small Business covers a multi-channel company.
2. Coverr: written confirmation of monetised-YouTube use under the Demo and Pro tiers; whether the MCP has a download tool.
3. Pixabay: test whether a real key works in an `Authorization` header (expected: no).
4. Pexels: email the partnership contact if no key exists.
5. Epidemic: current Pro turnover caps and Business per-admin channel rule; MCP API-key setup in cloud sessions.
6. Adobe Stock: whether a personal or teams account can license through the API without ETLA.
7. Getty: MCP quote for editorial video at about 50-200 clips/month.
8. Sonniss 2026 `License.pdf`; ElevenLabs Music Content ID behaviour.
9. Allowlist: `freesound.org` is currently blocked (403).
