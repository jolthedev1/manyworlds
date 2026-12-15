# Sourcing v2: real pictures, found by agents, cleared by a rights gate

Researched 2026-12-15, alongside a hands-on pass that sourced real, rights-cleared media for episode 01 ("The Airline That Became a Bank"). This file answers the owner's question "can we not use Google pulls or web agents (Perplexity, Exa) to surf?" and sets out how sourcing should work from here. It builds on, and does not repeat, `MEDIA_ACCESS_ARCHITECTURE.md`, `MEDIA_PROVIDERS_2026.md` and `../BROLL_SOURCING.md` (Storyblocks, Epidemic, Coverr, paid stock economics).

Pricing figures come from search-result snippets of vendor pages and third-party trackers, checked 2026-12-15. The vendor pages themselves could not be opened from the research session (their hosts are outside its network allowlist), so **re-check every price on the vendor's own page before buying anything.**

## Executive summary

- **Yes, web search agents help, but only as a discovery layer.** Exa, Tavily, Brave and SerpApi are good at finding *where* a picture of "United executives at the June 2020 investor call" or "United kiosks during COVID" lives. None of them tells you whether you may use it. **Finding an image is not permission to use it.** Most images on news sites are Getty/AP/Reuters wire photos or corporate "editorial use only" press shots. Neither is usable in a monetised explainer without a paid licence.
- **The design that works is discover → rights gate → vision ranking → ledger.**
  - Agents propose leads.
  - A deterministic rights gate accepts a file only when a machine-readable licence on an allowlisted licensor's own page covers it. That page might be a Commons file page, the Flickr API licence field, a US federal agency page, or the Pexels or Pixabay platform licence.
  - Everything else becomes a *lead for a person* (ask for permission or buy a licence). It is never auto-downloaded.
- **The biggest quality win is free and already half-built: Wikimedia Commons categories.** Commons full-text search is noisy, and under load it answers "too busy". Curated categories are precise and high resolution. In one pass they gave us:
  - real United jets parked at O'Hare in August 2020, with engine covers on;
  - United check-in halls and kiosks;
  - United's CEO cutting a ribbon in front of a step-and-repeat;
  - the CEO's official portrait;
  - airline CEOs at the White House on 4 March 2020;
  - grounded fleets in spring 2020;
  - George Town, Cayman;
  - a 1933 United Boeing 247 and a 1949 United poster;
  - 4K CC-BY video of United jets taking off and being loaded.

  The Wikimedia adapter now has `browse_category()`, which walks subcategories, plus a busy-retry.
- **US federal works are a large public-domain seam.** These include White House photos (on Flickr and mirrored to Commons), DHS, DoD/DVIDS, NASA, LOC and NARA. The LOC adapter now pulls the master TIFF (3,000+ px) instead of the 1,024 px JPEG.
- **Two infrastructure fixes before adding any paid search:**
  1. **Give the HTTP client a contact.** upload.wikimedia.org now answers 429 "does not comply with our robot policy" to clients whose User-Agent has no contact. It then imposes 600-second penalties, which made this pass take hours instead of minutes. Set `STUDIO_HTTP_CONTACT` to a project URL or role mailbox (owner action; not a personal address in the repo).
  2. **Put the free keys we already planned for into the environment.** Pexels, Pixabay, the Openverse client credentials and NARA all answered 401/400/429 anonymously here. Without them we have no free stock video beyond Commons.
- **Recommended paid additions, all owner approval:**
  - **Brave Search API.** About $5 per 1,000 requests, with $5/month of free credit. Web, image and video search with source page URLs. This is the cheapest broad discovery layer.
  - **Exa.** $4–7 per 1,000 searches; `contents.extras.imageLinks` returns image URLs from each page. Use it for semantic "find me the page that shows X" queries.
  - **SerpApi.** From $25/month for 1,000 searches. Google Images with the `licenses` filter, plus Google Lens or reverse search for the provenance check.
  - **Optional: TinEye API.** About $0.01–0.02 per search in prepaid bundles; the best tool for "where did this picture originally come from".
  - Skip Perplexity Sonar for images. Skip Google Custom Search: closed to new customers and shutting down on 1 January 2027. Skip Bing Search APIs: retired on 11 August 2025.

## 1. What the hands-on pass taught us (episode 01)

| Lesson | Evidence | Action |
|---|---|---|
| Commons categories beat full-text search | Category `United Airlines airport check-ins` gave about 30 on-topic photos, including counters at LAX, SFO, Logan, PVG and Beijing. Full-text "United Airlines kiosk" timed out as "too busy". | `WikimediaSource.browse_category(http, cat, kind, depth, min_width)` (added) |
| Wikidata/Commons structured data is the entity index | Category trees like `United Airlines people`, `Aircraft of United Airlines`, `Airports during the COVID-19 pandemic` and `American Airlines during the COVID-19 pandemic` exist and are curated | Map each script entity to its Wikidata item: P373 gives the Commons category, P18 the image. Search `haswbstatement:P180=<QID>` ("depicts") through the existing `search()` |
| upload.wikimedia.org throttles anonymous bots hard | 429 with "robot policy" and Retry-After 600 after about 10 file downloads. Later the API itself answered 429 "too many requests" to *any* User-Agent from our egress IP, which suggests the cloud egress is shared with other agents | Set `STUDIO_HTTP_CONTACT`. Fetch the standard thumbnail buckets (1,280 / 1,920), never originals. Keep one download in flight at a time. Use an **authenticated** client (a Wikimedia account plus OAuth or an owner-only consumer token): Wikimedia's 2025 API policy gives identified, authenticated clients higher limits. Cache every response; the existing `CachedHttp` does this, so reuse it across sessions |
| LOC JPEGs top out at 1,024 px | Prints & Photographs items list a `master/…u.tif` of 16–35 MB | LOC `confirm_license()` now switches to the master TIFF when the JPEG is narrower than 1,920 px and the TIFF is 60 MB or less (added, tested) |
| US federal photos fill "real people at real events" beats | White House photos of airline CEOs on 4 March 2020 and DHS photos with United's CEO in 2025, all `PD-USGov` on Commons | Add a "federal works" rule to the rights gate: agency pages and Flickr accounts of US federal agencies → public domain (lead), confirmed by the Commons template or the agency's Flickr licence field |
| Licence metadata is not always enough | One Munoz crop had a CC BY-SA metadata licence but no recognised template on the file page, and the gate correctly refused it. Kirby's portrait is CC BY 4.0, apparently via a VRT permission ticket | Keep the two-step check (metadata + page template). Store the template and revision ID as evidence in the ledger |
| Free stock keys missing | Pexels 401, Pixabay 400, Openverse anonymous 429 (wait 116 s), NARA needs a key | Owner: add the free keys as network secrets (`docs/KEYS.md`) |

## 2. Discovery options compared

What each service returns, and whether it solves the rights problem (none does).

| Service | What it returns | Price (verify) | Rights help | Fit |
|---|---|---|---|---|
| **Brave Search API** | Web, news, **image** and **video** results, each with source page URL, thumbnail and dimensions | About $5 / 1k requests. $5 monthly credit. Image and video included in plans | None: no licence filter | **Primary broad discovery** (cheap; independent index) |
| **Exa** | Neural/semantic page search. Per result `image` (representative) and, on request, `contents.extras.imageLinks` (all image URLs on the page). No dedicated image search | $4 (Lite) / $7 (Auto) / $12 (Deep) per 1k searches, +$1/1k results above 10, contents $1/1k pages | None | **Finding the right *page*** (a newsroom post, an investor deck, a Flickr set, a museum record) |
| **Tavily** | Search with `include_images` (top-level images + per-result images, optional descriptions) | 1,000 free credits/month; pay-as-you-go about $0.008/credit; image search reportedly costs extra credits | None | Good agent-framework integration; overlaps Exa |
| **Perplexity Sonar** | LLM answer with citations; `return_images` on higher tiers | $1/M tokens (Sonar) + per-request fee | None, and images come detached from licence context | Research and fact-finding only, **not image sourcing** |
| **SerpApi (Google Images / Lens)** | Google Images JSON with original URL, source page and size. The `licenses` param (Google's `tbs=il:cl`) limits to images *labelled* Creative Commons. Google Lens / reverse image search | $25/mo (1k searches), $75/mo (5k); 250 free/mo | Partial. Google's licence label is a *hint* read from page markup, not clearance. Verify on the source page | **Licence-filtered discovery + provenance (Lens)** |
| Google Programmable Search (CSE) JSON API | Web/image search with `rights=` filter | Closed to new customers; ends 1 Jan 2027 | — | **Do not build on it** |
| Bing Web/Image Search API | — | Retired 11 Aug 2025. "Grounding with Bing" (Azure agents) returns no raw results | — | **Unavailable** |
| **TinEye API** | Where else an image appears, earliest crawl date, largest copy | Prepaid bundles, about $0.01–0.02/search | **Yes, for provenance**: finds the original (often a Getty/AP page, which means reject) | **Provenance check** |
| Agentic browsing (Firecrawl, Browserbase, Claude with a browser) | Renders JS pages, follows "media library" links, reads terms pages | Firecrawl from about $19/mo; Browserbase $20–99/mo + browser-hours | Can *read* terms text for a person to judge | For newsroom media libraries and museum sites with no API. Slow; use sparingly |
| Openverse (have adapter) | About 800M CC/PD images aggregated (Flickr, Commons, museums) with licence fields | Free; register for higher limits | Licence field = upstream metadata (*lead*) | Keep; register client credentials |
| Flickr API (no adapter yet) | Search with `license=` filter (CC BY, BY-SA, CC0, PDM, "No known copyright restrictions", US Gov), original sizes | Free key; **commercial apps need a commercial key** (application, may carry fees) | Licence field is authoritative for the uploader's claim | Big seam: US agencies (White House, DHS, DoD, NASA), airlines' own spotter photos. Apply for a key |

### Why "Google pulls" alone fail

- Google Images, Brave image search and Exa `imageLinks` return whatever is on the page.
- For a corporate subject, the top results are usually:
  - wire photos (Getty, AP, Reuters, Bloomberg) embedded in news articles;
  - the company's own press images (editorial use by news media only; Boeing's mediaroom states exactly that);
  - airline-enthusiast sites (Airliners.net, JetPhotos), whose photos are owned by individual photographers and are not licensed for reuse.
- **Google's own "Creative Commons licenses" filter reads page markup.** It is wrong often enough that every hit still needs verification at the hosting page.

## 3. Press and newsroom media libraries

- **United (`united.mediaroom.com`).** The newsroom offers photo and video downloads with releases. We could not read its usage terms from this environment, and no search result quoted them. Corporate newsroom images are conventionally licensed for **editorial use by news media**; Boeing's mediaroom says so explicitly.
  - A monetised explainer is arguably "editorial" in subject, but it is not news media. **Treat newsroom assets as not cleared unless we have written permission.**
  - **Owner option:** email United Worldwide Media Relations (address on any United press release) asking for permission to use specific named images, with credit, in a monetised YouTube explainer. Store the reply as the ledger's licence evidence.
  - The same applies to Chase, Delta and American. Do not download newsroom assets speculatively.
- **US federal agencies are the exception.** Their own work is public domain (17 U.S.C. §105). Sources include the White House Flickr archive, DHS, DoD/DVIDS (adapter exists), NASA, the FAA and the TSA.
  - Contractor or third-party photos on agency sites can carry restrictions, so the gate needs an agency-photographer credit line or the Commons `PD-USGov-*` template.
- **SEC filings** (8-K exhibits, investor presentations) are documents, not photos. Screenshots of a filing page or of the investor deck are quotation of a factual document. That is a fair-use judgement for a person, not the gate. Recreate charts from the numbers instead.

## 4. Wikimedia Commons as a structured source

- **Category trees** are curated by humans and are the best free entity index for companies, aircraft, places and people. Useful patterns:
  - `<Airline> people`
  - `Aircraft of <Airline>` → by type → `Current Boeing 777-300ER of United Airlines`
  - `<Airline> airport check-ins`
  - `<Airline> during the COVID-19 pandemic`
  - `Airports during the COVID-19 pandemic`
  - `Videos of aircraft take offs`
  - `Buildings in George Town, Cayman Islands`
  - `Posters of United Airlines`
- **Wikidata** links each entity to its Commons category (P373) and a lead image (P18). The script's entity list (from the factbase) therefore resolves to categories with no keyword guessing.
- **Structured data "depicts":** `haswbstatement:P180=Q…` in the normal search finds files tagged as depicting an entity, even if the filename is in another language.
- **Video:** Commons hosts CC/PD WebM, including re-uploads of CC-BY plane-spotting videos. Commons serves VP9 transcodes at `…/transcoded/<path>/<name>.webm.1080p.vp9.webm`, and ffmpeg can seek into them and cut a clip without downloading the whole file.
- **Etiquette:** a User-Agent with a contact, one download at a time, standard thumbnail widths only. The adapter already rewrites to the 1,920 px rendition for larger originals.

## 5. Stock video

- **Free.** Pexels (Pexels Licence; API 200 req/h, 20k/month; no scraping or ML use) and Pixabay (Content Licence). Both have adapters, but **no keys are configured**. These are the cheapest source of generic B-roll: takeoffs, terminals, card taps, typing, cash. They never show a specific airline's livery or executives.
- **Paid.** Storyblocks (Essentials about $21/mo annual; Business licence needed for a company channel; covers monetised YouTube for content published while subscribed) and Artgrid (from about $20/mo annual; higher-end cinematic; licence-after-cancellation terms conflict between sources, so read the licence before buying). See `MEDIA_ACCESS_ARCHITECTURE.md` for the Storyblocks API/MCP split.
- **Editorial news footage** (real CEOs at real press conferences on video) is only available licensed: AP Archive, Reuters, Getty, Pond5 editorial. It is per-clip priced and needs a person. There are two partial free substitutes:
  - US-government video on Commons, DVIDS and agency channels (White House and agency events, which are public domain).
  - Congressional floor video, which the House and Senate shoot themselves.

  Committee hearings filmed by C-SPAN's own cameras are C-SPAN's copyright, under a non-commercial licence, so they are **not** usable. A person must check each clip's origin.

## 6. Recommended architecture

```
script + factbase
   │  entity extraction (companies, people, places, dates) → Wikidata QIDs
   ▼
SHOT INTENTS per beat: {role: evidence|context|illustrative, must_show, era, place, shot_type, min_px}
   │
   ▼
DISCOVERY (parallel, cached)
   1. structured free archives  (Commons category / depicts / search, LOC, NARA, DVIDS, NASA,
                                 Smithsonian, Europeana, Openverse, Flickr-API licence-filtered)
   2. free stock                (Pexels, Pixabay; Storyblocks when licensed)
   3. web discovery agents      (Brave image/web, Exa pages+imageLinks, SerpApi Google Images
                                 with licenses filter) → produce LEADS: {image_url, page_url}
   ▼
RIGHTS GATE (deterministic code, not an LLM)
   a. host deny-list → reject (gettyimages, apimages, reuters, alamy, shutterstock*, istockphoto,
      airliners.net, jetphotos, youtube, tiktok, instagram, facebook, x.com …)  *unless licensed lane
   b. licensor allowlist + licence parser → accept only PD / CC0 / CC BY / CC BY-SA / platform
      licence, read from the licensor's own page/API (Commons template + revision id, Flickr
      license id, agency PD rule, Pexels/Pixabay)
   c. web-found leads: reverse-image search (TinEye / Google Lens) → if an identical copy exists
      on an allowlisted licensor, swap to that copy and its licence; else → HUMAN LEAD queue
   d. file checks: XMP/IPTC copyright + "editorial use only" text, IPTC DigitalSourceType
      = trainedAlgorithmicMedia (AI image) → reject, C2PA manifest read if present
   ▼
RANKING (vision model; existing rank.py)
   intent / entity-correct (right livery, right person, right era) / quality ≥ 1920 px or a crop
   plan / watermark & burned-in text / 16:9 composition & caption-safe area /
   perceptual-hash dedupe across the episode AND the channel library (no reused graphics)
   ▼
LEDGER (existing LedgerEntry) + attribution builder
   source_url, author, licence + licence_url, evidence (template/revision or API field, fetched_at),
   share-alike flag, restrictions (personality rights, trademarks), clip in/out for video
   → auto-generated description credits; QC blocks render if any asset lacks evidence
```

Design rules:

1. **Agents never decide rights.** The LLM picks and ranks. Code accepts a licence only from an allowlisted page or API field, and stores the evidence.
2. **Evidence beats need real pictures.** Pictures of the real company, person, place or era beat illustration for these beats. The "role" field already exists (`QuerySet.role`). An evidence beat with no cleared real picture becomes a *named gap* for a person, not an AI image presented as real.
3. **No reuse:** dedupe by perceptual hash within the episode and across the channel library. Each beat gets distinct framing: wide, detail, people, archive.
4. **Share-alike:**
   - CC BY-SA photos used as a full frame (even with Ken Burns moves) need credit plus licence link in the description.
   - If we *adapt* the image (composite, recolour, overlay as one artwork), that adapted image is BY-SA too. Keep overlays as separate layers, and keep a BY-SA list in the ledger.
   - Prefer CC BY / PD alternates for heavily composited shots.
5. **People and brands:**
   - Licensed photos of executives are fine in a factual, non-defamatory context, with no implied endorsement.
   - Logos visible in a real scene (livery, check-in signage) are fine.
   - Never use a logo as a "sponsor" bug, and never place an executive's face next to a claim they did not make.

## 7. Network allowlist and keys (owner approval needed; nothing was bought or signed up)

| Purpose | Hosts to allow | Key | Cost |
|---|---|---|---|
| Brave Search | `api.search.brave.com` | `X-Subscription-Token` header | About $5/1k (free monthly credit) |
| Exa | `api.exa.ai` | `x-api-key` header | $4–7/1k |
| Tavily (optional) | `api.tavily.com` | Bearer | 1k credits/mo free |
| SerpApi (Google Images, Lens) | `serpapi.com` | `api_key` query param (proxy must inject a query param, or route through a small relay) | From $25/mo |
| TinEye (optional) | `api.tineye.com` | API key | Prepaid bundles |
| Flickr API | `api.flickr.com`, `www.flickr.com` (`live.staticflickr.com` already allowed) | `api_key` query param; **commercial key application** | Free/negotiated |
| Wikidata entity resolution | `www.wikidata.org`, `query.wikidata.org` | none | Free |
| Wikimedia etiquette | (already allowed) | `STUDIO_HTTP_CONTACT` env (project URL or role mailbox) | Free |
| Free stock and archives (keys already planned) | (already allowed) | `PEXELS_API_KEY`, `PIXABAY_API_KEY`, Openverse client id/secret, NARA `x-api-key` | Free |
| Perplexity (research only, optional) | `api.perplexity.ai` | Bearer | Tokens + request fee |

The search and discovery hosts (exa.ai, docs.perplexity.ai, the Brave dashboard) were not reachable from the research session. Allow them only if the owner approves that service.

## 8. Rollout

1. **This week, free:**
   - Set `STUDIO_HTTP_CONTACT`.
   - Add the Pexels, Pixabay, Openverse and NARA keys.
   - Wire `browse_category()` and Wikidata P373 lookup into `queries.py`, so entities become categories first and keywords second.
   - Add a perceptual-hash dedupe across the channel library.
   - Add a Flickr adapter once the key is granted (US-agency accounts first).
2. **Next, about $30–60/mo:**
   - Brave (discovery) + SerpApi (licence-filtered Google Images + Lens provenance) behind a `WebLeadSource` that yields *leads* into the rights gate. It never yields downloads directly.
   - Measure: share of evidence beats filled with real cleared media; gate false-accept rate, from a person's spot checks.
3. **Then:**
   - Exa for page-level discovery of hard beats: investor-day photos, museum records, airline-history archives.
   - TinEye if Lens provenance proves weak.
   - A "permission request" queue: a drafted email per newsroom asset the owner wants, with the reply stored as evidence.

## Sources

- Exa pricing and contents: [exa.ai pricing](https://exa.ai/docs/reference/pricing), [pricing update](https://exa.ai/docs/changelog/pricing-update), [contents retrieval](https://exa.ai/docs/reference/contents-retrieval), [Lite launch (usagepricing)](https://www.usagepricing.com/blueprint/activity/exa-ai-2026-10-23-lite-search-launch)
- Brave Search API: [pricing docs](https://api-dashboard.search.brave.com/documentation/pricing), [image/video results announcement](https://brave.com/brave-search-api-update), [Google API shutdown alternatives](https://brave.com/learn/google-api-shutdown/)
- Perplexity: [pricing](https://docs.perplexity.ai/getting-started/pricing), [AI SDK provider notes on return_images](https://ai-sdk.dev/v4/providers/ai-sdk-providers/perplexity)
- Tavily: [API credits](https://docs.tavily.com/documentation/api-credits.md), [search endpoint](https://docs.tavily.com/documentation/api-reference/endpoint/search.md), [better image retrieval](https://www.tavily.com/blog/better-image-retrieval)
- SerpApi: [pricing](https://serpapi.com/pricing), [Google Images API](https://serpapi.com/google-images-api), [free-to-use images blog](https://serpapi.com/blog/get-images-you-can-use-without-any-charge/)
- Google CSE status: [Custom Search JSON API overview](https://developers.google.com/custom-search/v1/overview?hl=en), [Apify migration guide](https://blog.apify.com/google-custom-search-api-alternative/)
- Bing retirement: [Microsoft lifecycle announcement](https://learn.microsoft.com/en-us/lifecycle/announcements/bing-search-api-retirement), [The Register](https://www.theregister.com/2025/05/15/bing_search_apis_retired/)
- TinEye: [bundles](https://help.tineye.com/article/169-purchasing-search-bundles), [pricing post](https://blog.tineye.com/new-image-search-pricing/)
- Flickr API: [API terms](https://www.flickr.com/services/api/tos/), [photos.search](https://flickr.com/services/api/flickr.photos.search.html)
- Firecrawl / Browserbase: [Firecrawl pricing](https://www.firecrawl.dev/pricing), [Browserbase pricing (withorb)](https://www.withorb.com/pricing-atlas/browserbase)
- Pexels API limits and terms: [Pexels help](https://help.pexels.com/hc/en-us/articles/900005852323), [API docs](https://www.pexels.com/api/documentation/)
- Storyblocks / Artgrid: [Storyblocks pricing](https://www.storyblocks.com/pricing), [licence comparison](https://www.storyblocks.com/license-comparison), [Artgrid vs Storyblocks](https://photutorial.com/artgrid-vs-storyblocks/)
- Newsroom terms: [United mediaroom](https://united.mediaroom.com/news-releases?l=50&o=250), [Boeing mediaroom image gallery](https://boeing.mediaroom.com/index.php?item=1725&login_action=profile&s=20291)
- Wikimedia etiquette: [API Policy Update 2024](https://meta.wikimedia.org/wiki/API_Policy_Update_2024), [Wikimedia APIs access policy](https://www.mediawiki.org/wiki/Wikimedia_APIs/Access_policy)
- Provenance metadata: [IPTC digital source type guidance](https://iptc.org/?p=6539), [C2PA synthetic-content paper](https://c2pa.org/wp-content/uploads/sites/33/2026/07/Use-of-Content-Credentials-to-Identify-Synthetic-and-Non-Synthetic-Content.pdf)
