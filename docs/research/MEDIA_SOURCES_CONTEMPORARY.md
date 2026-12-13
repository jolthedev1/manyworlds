# Contemporary footage and photo sources: licence fit, access route, cost

Researched 2026-12-13. Scope: commercially usable sources of **contemporary** footage and photos of real companies, people, industries, infrastructure, technology and events, for monetised YouTube documentaries (business, technology, finance, history).

This file builds on `MEDIA_ACCESS_ARCHITECTURE.md` and `MEDIA_PROVIDERS_2026.md` (both 2026-12-13) and does not repeat them. Storyblocks, Epidemic, Coverr, Pexels, Pixabay, Envato and the Lane A/B/C architecture are covered there. §12 lists corrections to those files.

## 0. Method and reliability

- **Almost every vendor host was blocked.** The proxy refused or failed DNS for: dvidshub.net (api and www), audiovisual.ec.europa.eu, api-reference.alamy.com, developer.gettyimages.com, unmultimedia.org, multimedia.europarl.europa.eu, api.flickr.com, api.unsplash.com, api.openverse.org, britishpathe.com, apnews.com, newsroom.ap.org, reuters.com, pond5.com, alamy.com, dreamstime.com, depositphotos.com and 123rf.com.
- **Reachable:** `images-api.nasa.gov` returned 200 with no key.
- **So most findings are search-engine extracts of the vendors' own pages.** They are labelled [primary snippet].
- **Labels:**
  - [primary] = official page read directly;
  - [primary snippet] = official page seen through a search extract;
  - [secondary] = third party;
  - [memory] = prior knowledge, not re-verified;
  - [inference] = my reasoning.
- **No sign-ups, purchases, credentials or media downloads were made.** Re-check every price and clause at checkout.

### Access-route codes used throughout

| Code | Meaning |
|---|---|
| **a1** | Standalone runtime, direct. Auth is a **static header** the proxy can inject (or none) |
| **a2** | Standalone runtime **via a relay we own**. Needed for a query-string key, an OAuth client-credentials token mint, a refresh-token flow or HMAC signing |
| **b** | Interactive Claude session only: a claude.ai directory connector, or Claude Code using the owner's connector or an official MCP with owner OAuth |
| **c** | Manual purchase or quote only. A human orders it; files enter through the existing manual-ingest path |

---

## 1. Executive summary

1. **No affordable paid footage API fits our runtime.** Under about $1k/month, no paid contemporary-footage source offers a header-key licence-and-download API that a standalone runtime could use.
   - Getty, Shutterstock, Alamy, 123RF, Depositphotos, Storyblocks and Reuters all license API use by contract or quote.
   - Adobe Stock needs per-user OAuth unless on Enterprise.
   - **Within $70-90/month, paid contemporary footage stays brokered (b) or manual (c).** The runtime's autonomous lane is Coverr Pro plus free government and open sources [inference].
2. **The 2026 agent route is the Claude directory connector.** Getty (MCP, Aug 2026), Shutterstock (Claude connector, 12 Aug 2026), Storyblocks (Oct 2026), Epidemic, Unsplash and Adobe ("Adobe for creativity", 28 Apr 2026) are all in Claude's connector directory.
   - Adobe's connector reportedly includes **Adobe Stock search and licensing**. An official `adobe/skills` skill tells the agent to call `asset_license_and_download_stock` **only after the user explicitly approves the specific asset IDs** [secondary: skills.sh listing; computerworld/nerdleveltech].
   - That approval step matches the owner's "every purchase needs approval" rule. **Use Adobe Stock in an interactive Claude session for paid hero clips.**
3. **Getty and iStock.**
   - **API auth:** `Api-Key` header (proxy-injectable) plus an OAuth client-credentials bearer token for downloads (needs a relay) [primary snippet: developer.gettyimages.com/docs]. Credentials come only through sales, and downloads are limited to "content in the customer's agreement".
   - **iStock-only accounts get no self-serve API** [secondary: iStock OpenAPI spec].
   - **Verdict: quote later.** Use the Getty connector (b) only once an agreement exists.
4. **Editorial news footage is manual and expensive, and its Content ID needs managing.** This covers Reuters, AP, Bloomberg, CNBC, British Pathé and the UN.
   - Prices: Pond5's Reuters editorial clips from $79 (2019 figure); Getty RF 4K clips list at about $499; UN at $9-15 per second with a 30 s minimum; BNN Bloomberg from $700 per clip; British Pathé on request.
   - **Budget at most 1 news hero clip per video, only when the story needs the real event.**
5. **Getty's editorial licence bars "commercial, promotional, advertorial, endorsement, advertising" use** unless the invoice allows it.
   - Some collections add YouTube-specific bans: Storyful "standalone clips on YouTube for direct monetization strictly prohibited"; BBC Motion Gallery requires "contact your Getty rep" for platforms [primary snippet: gettyimages.com/collection-restrictions].
   - A monetised explainer that *contains* an editorial clip is normally treated as editorial use [inference]. **Get Getty's written confirmation in the first quote.**
6. **Government sources are the best free contemporary pool.**
   - **DVIDS** (US military: ships, aircraft, logistics, disaster relief, defence industry) says its API media are **"free for commercial use"**, with a no-endorsement disclaimer.
   - Auth is an `api_key` **query parameter**, so a2 [primary snippet: api.dvidshub.net/docs/tos].
   - **FEMA** and **NOAA** video is public domain except third-party items [primary snippet].
   - **NASA**: no key; reachable now.
7. **EU and UK parliamentary sources are not a free lunch.**
   - **UK Parliament** (parliamentlive.tv) download terms **exclude commercial use**. Commercial licences cost £50-180 + VAT per item [primary snippet].
   - The **EC Audiovisual Service** is free "for EU-related information and education", with per-file copyright notices. Commercial use must be confirmed by email.
   - The **European Parliament** general legal notice allows commercial reuse with attribution, using items in full [primary snippet]. Verify on the Multimedia Centre itself.
   - The **UN Audiovisual Library** is paid, with a signed licence: $9-15 per second, 30 s minimum [primary snippet].
8. **Corporate press kits and newsroom B-roll should be treated as no licence until a press office grants one in writing** [inference; Apple's rights page routes footage use to a permissions request: primary snippet].
9. **Skip these** as buyer libraries:
   - **Wirestock**: no longer distributes to marketplaces; pivoted to AI-training data in 2026 [primary snippet blog].
   - **Unsplash+**: the licence covers "only one individual", not a company [primary snippet].
   - **Flickr API**: commercial API keys need staff approval and possibly fees [primary snippet]. Use Openverse or Wikimedia for Flickr CC content.
   - **Stockflow-mcp**: a third-party server over an 18k-item catalogue.
10. **Spending plan (§10):** keep the $68 core (Storyblocks Small Business, Epidemic Pro, Coverr Pro). Add a **$15-20/month hero reserve** spent through Adobe Stock in Claude, with per-asset owner approval. Total **$83-88**. All new autonomous-runtime sources this month are $0 (DVIDS, NASA, FEMA, NOAA, NARA, Europeana, Openverse).

---

## 2. Licence rules that matter for monetised YouTube

| Rule | Applies to | Practical handling |
|---|---|---|
| **Editorial-only clips** can't be used for advertising, promotion or endorsement. A documentary is an editorial use (Getty lists documentary films as editorial) [primary snippet: gettyimages.com/rights-and-clearance] | Getty/iStock editorial, Shutterstock editorial, Adobe editorial, Pond5 editorial, Alamy, all news agencies | Ledger flag `is_editorial=true`. Never use in sponsor reads, ads, thumbnails implying endorsement, or channel trailers |
| **Collection carve-outs** (Storyful, BBC Motion Gallery and others) | Getty | Read `collection-restrictions` per asset. Block Storyful in the pipeline |
| **Recognisable people and brands** in creative (non-editorial) stock need model and property releases. Logos and trademarks in editorial footage are fine for reporting but not for implying affiliation [memory] | All | Prefer `has_talent_released` and `is_editorial` filters. Thumbnail rule: no third-party logo as the hero element without a legal check |
| **Government no-endorsement rule** | DVIDS (DoD/"DoW" disclaimer), NASA (no logo misuse), FEMA | Put a disclaimer line in the description template: "Appearance of U.S. DoD visual information does not imply or constitute DoD endorsement." [primary snippet] |
| **Third-party material inside government libraries** | DVIDS, NOAA, FEMA, NARA | Check the per-item credit line. Reject items marked ©, "courtesy of", or "non-NOAA footage" [primary snippet] |
| **Content ID** | News agencies (AP, Reuters, British Pathé, Bloomberg) fingerprint their own YouTube uploads [memory]; stock footage rarely is | Keep the invoice and licence ID in the ledger. Ask the agency to whitelist the channel at purchase. Dispute within 30 days |
| **Attribution** | DVIDS (requested), NOAA/FEMA (requested), EU institutions (required: "© European Union, [year]"), Openverse/CC-BY (required), Unsplash API (required in apps) | Auto-generate a description credits block from the ledger |
| **Single-user licences** | Storyblocks Individual, Unsplash+, Artlist Personal | Studio entity needs business or team licences (already noted for Storyblocks) |

---

## 3. Commercial stock libraries

### 3.1 Comparison table

Columns: **Strength** = what it covers well for our topics; **Route** = a1/a2/b/c as in §0.

| Provider | Strength (contemporary, editorial vs creative, 4K) | Licence fit | Auth and API | Route | Price model | Verdict |
|---|---|---|---|---|---|---|
| **Getty Images** | Best for real companies, executives, events, trading floors, factories. Bloomberg raw footage collection [primary snippet], Reuters/AP-style news, 4K creative | RF creative: global use. Editorial: no commercial/promotional use; collection carve-outs (§2) | `Api-Key` header + client-credentials token (POST `authentication.gettyimages.com/oauth2/token`); download `POST /v3/downloads/videos/{id}` [primary snippet + secondary spec]. Keys via sales only. MCP `mcp.gettyimages.com/v1` (OAuth; "content in your agreement"); Claude connector with editorial video search [primary snippet] | a2 (under contract) / b (connector, agreement) / c | RF 4K clip list about **$499** [primary snippet listing]; agreements by quote | **Quote later** (editorial-video quote at 4-8 videos/mo; ask about the connector with a small pack) |
| **iStock** (Getty) | Creative, more lifestyle and business; fewer news events | Standard licence covers online video [memory]. Exclusive "Signature" content | API **not self-serve for iStock-only accounts** [secondary: iStock OpenAPI spec] | c | Video: **Essentials 6 credits, Signature 18 credits** [primary snippet: istockphoto.com/plans-and-pricing]. Premium+Video sub $99/mo promo vs $125 list (HK page; new customers until 31 Dec 2026) [primary snippet]. About $60-80 per Essentials clip on small packs [inference from memory of about $10-13/credit] | **Manual only** (occasional) |
| **Shutterstock** | Very large creative library plus editorial (Rex, WWD, Variety, etc. [memory]); strong industrial category | Standard licence online OK [memory]; editorial rules as §2 | API = OAuth bearer from key/secret; API plans separate from consumer plans. **Claude directory connector launched 12 Aug 2026** (images, video, music, SFX; listing shows a single `search` tool; licensing inside Claude unconfirmed) [primary snippet: press release, claude.com/connectors/shutterstock]. ChatGPT app 1 Apr 2026 | b (search) / c | Single HD clip about $79; 5-pack $359 [secondary: footagesecrets]; video plan about $59/mo annual for 5 clips [secondary] | **Manual only** now; connector useful for search in Claude |
| **Adobe Stock** | Huge creative library, good 4K business and tech; editorial subset | Standard licence covers online video [memory]; Jan 2026 PST bans ML use | REST `x-api-key` + user OAuth (server-to-server Enterprise only) [carried from earlier file]. **Adobe for creativity Claude connector (28 Apr 2026) reportedly includes Stock search and licensing**; official skill gates `asset_license_and_download_stock` on explicit user approval [secondary] | **b** (best fit) / a2 (refresh-token relay; personal account, fragile) | About $22-24/clip on plans; credit packs (video 8+ credits) [earlier file] | **Add now (b)** as the hero channel, per-asset approval |
| **Pond5** | Reuters, Newsflare and Cover Video editorial; 1M+ Reuters clips back to 1896 [secondary 2019]; aerial collections | RF perpetual, single licence for editorial [secondary 2019] | Partner API only (resellers) [primary snippet: pond5.com/api]; no MCP found | c | Editorial from **$79** (2019 launch; current prices unverified) up to $9,999 [secondary] | **Manual only** (best per-clip Reuters route) |
| **Alamy** | Very large editorial photo archive (UK/EU business, buildings, infrastructure); video library (18M+ claimed) | RF/RM; editorial flags | **API v3 exists:** `api.alamy.com/v3` search, item, download, change feed; **OAuth 2.0 client credentials**; access via account manager; **"still working on our video API"** [primary snippet: alamy.com/api-partnerships, api-reference.alamy.com] | a2 (after agreement) / c | Quote; web plans "from $139/mo" [secondary] | **Quote later** (photos; good editorial stills) |
| **Dreamstime** | Cheap creative photos, some video | Standard RF | API docs behind dashboard login; terms not seen [primary snippet] | c | 15 downloads/mo $25 (format unclear) [secondary: G2] | **Skip** |
| **Depositphotos** | Large, cheap creative library; video thin for news | RF | Partner API (search plus referral; **may not deliver downloads to buyers**) and Reseller API; key at their discretion [primary snippet: api-agreement] | c | HD video about 60 credits (about $119) per one guide; others say 5-10 credits [secondary, conflicting] | **Skip** |
| **123RF** | Cheap creative; weak for real events | RF | **Commercial API key with signed agreement; approval "within 24 hours"; AccessKey; test download credits from account manager** [primary snippet: 123rf blog]. Auth location (query vs header) not confirmed | a1/a2 (verify) after agreement | Licensing, per-user or fixed-fee models [secondary] | **Quote later only if** a cheap fixed fee appears; low content fit |
| **Storyblocks** | Generic contemporary 4K B-roll (offices, payments, logistics); 12,400 "industrial manufacturing" results [primary snippet] | Business licence; see earlier files | MCP via Claude (b); API HMAC (a2, quote) | b | Small Business about $40/mo | **Keep** (core, already planned) |
| **Envato Elements** | Templates and generic B-roll | Per-project registration | No API; MCP search-only | c | $16.50+/mo | **Skip** (covered earlier) |
| **Artgrid / Artlist** | Cinematic, high-end 4K-8K, RAW/LOG; little "real company" content | Artgrid includes YouTube monetisation; Artlist Personal 1 channel per platform, Pro 3 [secondary] | No footage API; Artlist MCP is generation-only | c | Artgrid Junior $19.99, Creator $29.99, Pro about $49.92/mo annual [secondary, Nov 2026] | **Manual only**, and only if a channel's look needs it |
| **Coverr** | Lifestyle, office, tech B-roll; **now a hybrid library with labelled AI-generated clips** [primary snippet] | Commercial and monetised YouTube OK; no resale | Header Bearer / `x-api-key`; MCP | **a1** | Pro about $11/mo annual | **Keep**. Add an "AI-generated" exclusion filter in the adapter |
| **Mixkit** | Small free set, lifestyle and city | **Free licence: commercial incl. monetised YouTube; "Restricted" clips: personal, non-commercial only** [primary snippet: mixkit.co/llm-info] | No API | c | Free | **Manual only**; check licence per clip |
| **Wirestock** | n/a | n/a | Stopped distributing to stock marketplaces in Apr 2026; now licenses via "paid per sale projects" and AI-training data [primary snippet: wirestock.io blog] | — | — | **Skip** (not a buyer library) |
| **Unsplash / Unsplash+** | Creative photos; few real companies | Unsplash licence free commercial. **Unsplash+ licence: "only one individual, the account user"**; ends with the subscription for new use [primary snippet] | API: Client-ID header; demo 50 req/h, production 5,000 req/h after review. **Guidelines require hotlinking, attribution and calling `download_location`** [primary snippet: help.unsplash.com]. Claude connector (search) | b / c | Free; Unsplash+ subscription | **Skip for the pipeline**. Hotlink-oriented API terms don't suit render-into-video; occasional manual photos OK |

### 3.2 Notes on the important ones

**Getty: what to ask in the quote.**
- Whether the Claude Getty connector works with a small pack (e.g. Ultrapack or a video pack) or only with an enterprise agreement.
- Per-clip editorial video price for "online video, monetised YouTube, worldwide, perpetual".
- Written confirmation that a monetised documentary is editorial use.
- Channel whitelisting if any clip is in Content ID.
- API credentials:
  - **The `Api-Key` header is proxy-injectable.**
  - The client-credentials token can be minted by our relay; that is a2.
  - A runtime adapter becomes possible once an agreement exists.

**Getty: precedent.** Getty co-produced a YouTube original built entirely from Getty collections with Little Dot Studios (Dec 2025) [primary snippet: newsroom.gettyimages.com]. That is a sign Getty will quote for YouTube documentary use.

**Adobe Stock in Claude: the recommended hero path.**
1. The owner connects "Adobe for creativity" in claude.ai with the studio's Adobe account (plan or credit pack).
2. A Claude Code or claude.ai session searches; licensing requires the owner to approve the exact asset IDs.
3. The session writes `handoff.jsonl` as in the architecture file's §4.3.

- Verify the tool list (`tools/list`) before relying on it. The Stock tool names come from a secondary listing.

**Alamy.**
- Mainly worth it for **editorial photos** of UK and EU companies, buildings, stores and infrastructure, which Getty prices higher [secondary: photutorial says Alamy is cheaper than Getty for images].
- The API is OAuth client credentials (a2). It isn't worth an agreement at 4-8 videos/month.

---

## 4. News agencies and broadcaster archives

| Source | Strength | Licence fit | Access | Price evidence | Content ID | Verdict |
|---|---|---|---|---|---|---|
| **Reuters Connect** | Live news and archive back to 1896; business and markets | Editorial | Contract "Channels" API; historic pay-as-you-go **points by credit card** (US/UK/CA/CH, 2021 FAQ) [primary snippet: archived reutersagency FAQ] | Subscriptions estimated at $10k-50k/yr [secondary, earlier file] | Reuters claims its uploads [memory] | **Manual only**; buy Reuters clips via Pond5 per clip |
| **AP Newsroom** (AP Archive and AP Images merged, 2023) | News and archive incl. British Movietone | Editorial | "Self-serve licensing and pricing models… including ad hoc" [secondary: PetaPixel 2023]; no API for buyers seen | Quote; no published rate | AP and Movietone uploads claimed [memory] | **Quote later** (for history channels) |
| **Bloomberg** | Markets, executives, trading floors, company HQs | Editorial | Bloomberg Media Distribution "Media Source" portal for subscribers; one-off permissions via its Permissions page [primary snippet, older pages]; **Bloomberg raw footage also distributed via Getty** [primary snippet] | BNN Bloomberg (Canada): $700 for 3 months, $2,200 for 1 year, $3,000 perpetual per clip [secondary] | Likely | **Use Getty's Bloomberg collection if Getty is quoted**; otherwise skip |
| **CNBC** | Interviews with CEOs | Editorial | Licenses its own interviews: `Licensing@cnbc.com` (US), `Distribution@cnbc.com` (intl) [primary snippet: cnbc.com/cnbc-reprints] | Quote | Likely | **Manual only**, rare |
| **British Pathé** (incl. Reuters historical) | 1896-1976 newsreel | Commercial licence per clip | Manual; YouTube uploads are viewing and embedding only | "On request", per second, 60 s minimum [secondary] | Pathé claims [memory] | **Manual only** (history channel) |
| **Newsflare** | UGC news and viral footage (weather, accidents, protests) | Per licence | No API; buyer account via licensing team [secondary] | On request [secondary] | Newsflare runs YouTube copyright protection for filmers [secondary] | **Skip** (rights complexity) |
| **Storyful** (via Getty) | UGC news | — | — | — | — | **Skip**: Getty forbids monetised standalone YouTube use |

**Rule of thumb [inference].**
- At 4-8 videos/month, one real-event news clip per video costs $79-500.
- **Default to stills from Alamy, Getty or government sources** for event context, plus narration.
- Buy motion news footage only for the 1-2 hero beats per quarter that need it.

---

## 5. Company press kits and newsroom B-roll

- **Typical terms.** Corporate newsrooms (Apple, Tesla, Airbus, Siemens, Maersk and others) publish photos and B-roll "for editorial use by media". They usually forbid commercial use, alteration, or implying endorsement [memory; no specific corporate terms page surfaced in search].
- **Apple** sends licensing of "photographs, video footage… or other Apple materials" through a rights-and-permissions request that names the specific URL [primary snippet: apple.com/legal/intellectual-property/rightsandpermissions].
- **Risk for us [inference]:**
  - A monetised YouTube documentary channel may not count as "media" under a given kit's terms.
  - The terms are revocable and unsigned.
  - The footage is promotional, which can undermine editorial independence.
  - Trademarks dominate the frame.
- **Policy:**
  1. **Default: do not use press-kit B-roll** without a written grant.
  2. For a company-focused video, **email the press office** (template below). Store the reply in the ledger (`license_type=written_permission`, `license_detail`=email ID).
  3. Short excerpts used for criticism or commentary may fall under fair use (US) or fair dealing (UK). Treat that as a legal-review exception, never a pipeline default.
- **Email template:**
  > "Manyworlds [channel] is producing an independent documentary about [company/topic] for YouTube (monetised). May we use the following assets from your newsroom [URLs] in that video, worldwide, perpetually, with on-screen credit '[credit line]'? We will not imply endorsement or alter the footage beyond trimming."

---

## 6. Government and institutional sources (contemporary video)

| Source | Contemporary strength | Licence | Auth and API | Route | Verdict |
|---|---|---|---|---|---|
| **DVIDS** (US DoD) | Ships, aircraft, ports, logistics, disaster relief, defence factories, space launches; HD and many 4K; daily updates | "In general, all content on DVIDS is in the Public Domain". DoD notice: **commercial use authorized**, with a no-endorsement disclaimer; API ToS "free for commercial use"; credit requested [primary snippet: dvidshub.net/about/copyright, api.dvidshub.net/docs/tos]. Check per-asset third-party © | `api_key` **query parameter** (`key-xxxx`) on search, asset and other endpoints. 403 if the key is used "from origin other than the one associated with the key" [primary snippet: api.dvidshub.net/docs]. Key via a DVIDS account "API application" | **a2** (relay adds `api_key`). Check origin binding for server-side calls | **Add now** (top free contemporary source) |
| **NASA** images/video | Launches, aerospace industry, Earth views | PD with media guidelines (no endorsement; insignia rules) [memory] | No key; `images-api.nasa.gov` **reachable, 200** [primary, probed] | a1 | **Keep** (exists) |
| **NOAA** | Weather, oceans, ports, fisheries, satellites | NOAA-created media not copyrighted; "may be reproduced and distributed without further permission"; credit NOAA; **non-NOAA footage identified and needs permission** [primary snippet: sos.noaa.gov/copyright] | Photo Library and B-roll pages; no unified video API seen | a1 (scrape-free direct links) / c | **Add opportunistically** |
| **FEMA** Media Library | Disasters, infrastructure damage, recovery | "Not copyrighted within the United States… For international use, please contact us"; no endorsement [primary snippet: fema.gov FAQ] | Web library; no API seen | c (manual) | **Use manually.** Note the **international-use caveat** for a global YouTube audience; email FEMA once |
| **NARA** | Mostly historic; some recent agency video | Federal PD; check donated items | `x-api-key` header (earlier file) | a1 | **Add** (planned) |
| **EC Audiovisual Service** | EU summits, commissioners, EU-funded industry (batteries, chips, rail), 4K B-roll packs | Free "for EU-related information and education purposes"; **each file has its own copyright notice**; permissions via `COMM-GESTION-AV@ec.europa.eu` [primary snippet: audiovisual.ec.europa.eu/en/about]. The Commission's CC BY 4.0 default for web content may not cover AV items [primary snippet] | Web portal; no public API seen | c → a1 once confirmed | **Quote later** (email to confirm monetised use) |
| **European Parliament Multimedia Centre** | Plenary, MEPs, EU institutional B-roll | EP legal notice: reuse "authorised for… commercial dissemination", items used in full, credited "© European Union [year], source: EP" [primary snippet; seen on an EP sub-site, may be generic] | Web portal; no API seen | c | **Manual**, after confirming the notice on the Multimedia Centre page |
| **UN Audiovisual Library / UN Photo** | UN events, humanitarian, climate | **Not public domain; signed licence**; commercial video **$15/s worldwide, $10/s national** (independent producers $9/$7), 30 s minimum; files may not be altered [primary snippet: media.un.org/avlibrary/en/guidelines] | Request form | c | **Manual only**, rarely (about $270+ per clip) |
| **UK Parliament** (parliamentlive.tv) | Commons and Lords, committees (CEO hearings) | Free download terms **exclude commercial use**; PRU licence **£150+VAT broadcast/commercial, £50+VAT per item under 10 min**, £180 full committee session [primary snippet: parliament.uk PRU rates] | Request to the Parliamentary Recording Unit | c | **Manual only** (useful for CEO-grilling scenes; cheap relative to news agencies) |
| **UK gov (GOV.UK, Flickr accounts)** | Ministers, infrastructure | OGL v3 for Crown copyright text and images; **check each Flickr account's licence** [memory] | via Openverse/Flickr | a1 via Openverse | **Opportunistic** |
| **Europeana** | Mostly historic | Per-item rights statements | `X-Api-Key` header (earlier file) | a1 | **Add** (planned; low contemporary value) |
| **Openverse** | CC photos incl. many Flickr CC and gov accounts; some contemporary events and buildings | Filter `license_type=commercial,modification`; **verify at source** | Anonymous allowed; registered bearer token raises limits [primary snippet: openverse docs]. The token is client-credentials, so it expires; anonymous needs no relay | a1 (anonymous) / a2 (token) | **Add** (planned) |
| **Flickr API / Flickr Commons** | CC photos; Commons = "no known copyright restrictions" (historic) | Commercial photo use only with a CC licence that allows it [primary snippet] | **Commercial API use needs prior permission; keys reviewed by staff; fees possible** [primary snippet: flickr.com/services/api/tos] | — | **Skip the Flickr API**; reach Flickr CC via Openverse (and Wikimedia Commons) |

---

## 7. Specialist niches

| Niche | Best options found | Evidence | Verdict |
|---|---|---|---|
| **Aerial and drone** | Storyblocks and Coverr aerial (in plan); DVIDS/NOAA aerials (free); **DroneImageBank** single clip "$5 per clip, 4K+HD, commercial licence" | [secondary paid listing, unverified]; Getty 4K skyline clips about $499 [primary snippet]; Ungraded (AppSumo, "sold out") [secondary] | Use what is in plan. DroneImageBank is worth a **manual test buy** of 1 clip after checking its licence page. Skip Getty for aerials |
| **Industrial and factory** | Storyblocks (12,400 "industrial manufacturing" results, 4K) [primary snippet]; Shutterstock industrial category; Coverr manufacturing (HD/4K); DVIDS (defence plants, shipyards); EC AV (EU industry B-roll) | as cited | No specialist library found that beats Storyblocks plus government at our scale |
| **Tech product B-roll** (chips, data centres, phones) | Storyblocks/Coverr generic; EC AV (chips-act factories); NASA/DVIDS (hardware); company press kits **only with written grant** (§5) | [inference] | Generic stock plus AI-generated close-ups for non-identifiable devices; never fake a real branded product |
| **Finance** (trading floors, banks, cards) | Storyblocks (payments, offices); Getty Bloomberg collection (real NYSE floors) [primary snippet listings] | as cited | Generic from Storyblocks; Getty only for named-institution beats |

---

## 8. AI-agent-friendly stock access launched 2025-2026

| Vendor surface | Launched | Endpoint / where | Search | License + download | Our use |
|---|---|---|---|---|---|
| Getty Images MCP + Claude connector | Aug 2026 [primary snippet] | `mcp.gettyimages.com/v1`; claude.com/connectors/getty-images | Yes (creative + editorial video tools) | Yes, within the customer's agreement | b once under agreement |
| Shutterstock Claude connector | 12 Aug 2026 [primary snippet press release] | claude.com/connectors/shutterstock | Yes (single `search` tool listed) | Unconfirmed in-chat; licensing may happen on the site | b, search only |
| Shutterstock ChatGPT app | 1 Apr 2026 [earlier file] | ChatGPT | Yes | "licensed content app" | not our surface |
| Shutterstock `cciq/mcp` | 2026 [secondary] | shutterstock.com/cciq/mcp | 1 tool | No | ignore |
| Adobe for creativity (Claude) | 28 Apr 2026 [secondary] | Claude directory | **Adobe Stock search** | **License and download with user approval** [secondary: adobe/skills] | **b: hero clips** |
| Adobe local MCP for CC apps | Preview at MAX Nov 2026; GA early 2027 [secondary] | desktop | n/a | n/a | later |
| Storyblocks MCP | Oct 2026 [secondary] | `mcp.storyblocks.com/mcp` | Yes | Yes (subscribers) | b (planned) |
| Epidemic Sound MCP | 2026 | header key | Yes | Yes | a1 / b (planned) |
| Coverr MCP | 2026 | `mcp.coverr.co/mcp` | Yes | Download tool unconfirmed | a1 (prefer REST) |
| Envato MCP | 2026 | `mcp.envato.com/mcp` | Yes | No | ignore |
| Unsplash connector | 2026 | Claude directory | Yes | Hotlink/API rules | ignore for video work |
| Artlist MCP | 2026 | `mcp.artlist.io` | Generation only | — | n/a |
| Alamy, Pond5, Depositphotos, 123RF, Dreamstime, AP, Reuters | — | **No MCP found** | — | — | — |
| Third-party wrappers (Composio, MCPBundles, Vinkius, Metorial, stockflow-mcp, Apify scrapers) | 2026 | various | — | via their tokens | **Avoid** (provenance and ToS) |

---

## 9. Interactive Claude session vs standalone runtime

| Source | (a1) Runtime, header or no auth | (a2) Runtime via our relay | (b) Interactive Claude only | (c) Manual only |
|---|---|---|---|---|
| Storyblocks | | API, HMAC (after quote) | **MCP connector (planned core)** | |
| Epidemic Sound | **MCP key header** | | connector | |
| Coverr Pro | **REST Bearer** | | | |
| Pexels (existing key) | **Header** | | | |
| Pixabay | | query key | | |
| NASA | **No key** | | | |
| NARA | **`x-api-key`** | | | |
| Europeana | **`X-Api-Key`** | | | |
| Openverse | **Anonymous** | Bearer token mint | | |
| DVIDS | | **`api_key` query** | | |
| NOAA / FEMA | direct file links (per-item check) | | | library browsing |
| Getty Images | | Api-Key header + client-credentials token (**contract**) | **Connector (agreement)** | per-clip web purchase |
| iStock | | | | **credits** |
| Adobe Stock | | user-OAuth refresh relay (fragile) | **Adobe for creativity connector (hero)** | credit pack on web |
| Shutterstock | | OAuth API (contract) | connector (search) | **per-clip** |
| Alamy | | OAuth client credentials (agreement; video API incomplete) | | **per-item** |
| 123RF | key + AccessKey (agreement; verify header) | | | |
| Pond5 (incl. Reuters) | | | | **per-clip** |
| Reuters Connect, AP Newsroom, CNBC, Bloomberg, British Pathé, UN AV, UK Parliament PRU | | | | **quote / per-clip** |
| EC AV Service, EP Multimedia Centre | after written confirmation (direct file URLs) | | | **until confirmed** |
| Company press kits | | | | **written grant only** |
| Artgrid / Artlist, Mixkit, DroneImageBank | | | | **manual** |
| Unsplash+, Wirestock, Flickr API, Depositphotos, Dreamstime | — | — | — | **skip** |

**Reading this [inference]:**
- The runtime alone can source generic B-roll (Coverr, plus Pexels if a key exists) and government contemporary footage (DVIDS, NASA, NOAA).
- Everything with real brands, executives or news events needs a Claude session (Getty, Adobe) or a human purchase.

---

## 10. Volume, cost and the recommended spending plan

### 10.1 What 4-8 videos × 30 clips actually needs

- That is **120-240 contemporary clips per month**.
- Paying per clip at $60-80 would cost $7k-19k/month. **A flat subscription has to carry most of the volume.** [inference]
- **Expected mix per 30-clip video [estimate]:**

| Bucket | Clips/video | Source | Marginal cost |
|---|---|---|---|
| Generic contemporary B-roll (offices, cities, payments, logistics) | 18-22 | Storyblocks via Claude (b); Coverr (a1) | $0 in subscription |
| Government and institutional (ships, ports, launches, disasters, EU industry) | 3-6 | DVIDS (a2), NASA, NOAA, NARA (a1), FEMA (c) | $0 |
| CC and open stills of real places and companies | 2-4 | Openverse (a1), Wikimedia | $0 |
| Hero: real company, executive or event | 0-2 | Adobe Stock in Claude (b); Pond5 Reuters, iStock (c) | $20-80 each |
| Political/hearing scenes (occasional) | 0-1 | UK Parliament PRU (c) | £50-150 + VAT |

**Hero price card (per clip):**

| Source | Price |
|---|---|
| Adobe Stock HD/4K | about $22-24 on a plan, more on packs [earlier file] |
| iStock Essentials (6 cr) | about $60-80 [inference] |
| iStock Signature (18 cr) | about $180-230 [inference] |
| Shutterstock HD | $72-79 [secondary] |
| Pond5 Reuters editorial | from $79 (2019 figure) [secondary] |
| Getty RF 4K | about $499 list [primary snippet] |
| UN AV | about $270-450 (30 s minimum) [primary snippet] |
| UK Parliament | £50-150 + VAT [primary snippet] |
| BNN Bloomberg | $700 for 3 months [secondary] |

### 10.2 Recommended plan within $70-90/month (each purchase still needs owner approval)

| Line | Monthly | Route | Why |
|---|---|---|---|
| Storyblocks Small Business (annual) | about $40 (promo $32) | b | Bulk of the 120-240 clips; entity licence |
| Epidemic Sound Pro (annual) | about $17 | a1 | Music and SFX, autonomous (from earlier files) |
| Coverr Pro (annual) | about $11 | **a1** | Only paid footage source the runtime can use autonomously at this price |
| **Hero reserve** (Adobe Stock credits or plan, used via the Claude connector with per-asset approval; or 1 Pond5/iStock clip) | **$15-20** (accrue; spend about $50-60 per quarter) | b / c | 2-3 real-world hero clips a quarter |
| DVIDS, NASA, NOAA, NARA, Europeana, Openverse | $0 | a1 / a2 | New autonomous contemporary pool |
| Relay for query and HMAC keys (Cloudflare Worker free tier) | $0 | a2 | DVIDS, Pixabay; later Getty and Storyblocks |
| **Total** | **about $83-88** | | |

**Lean alternative ($68):** drop the hero reserve and use government and Openverse stills for real-world beats.

**Why not more runtime autonomy?**
- The cheapest sanctioned autonomous paid footage APIs are quote-only.
- Expected costs: Storyblocks API estimated at $5k-15k/yr; Getty and Shutterstock contracts; Magnific Business/Enterprise.
- Spending $70-90 cannot buy them [inference].
- The cheapest increase in autonomy is **$0**: wire DVIDS (relay), Openverse and NARA now.

**Triggers to revisit:**
- More than 8 videos/month, or more than 3 hero clips/video sustained: ask Getty and Adobe for agreement quotes.
- A Storyblocks API quote under about $150/mo: move Storyblocks to a2.

---

## 11. Owner actions

**Sign-ups and keys (free):**
1. Create a **DVIDS account** and register an **API application**. Note which origin the key is bound to, and ask DVIDS whether server-side use from a relay is acceptable.
2. Request a **NARA** API key (`Catalog_API@nara.gov`) and a **Europeana** key (from earlier files).
3. Optional: register an **Openverse** API client for higher limits.

**Purchases (each needs explicit approval):**
4. Approve the **core $68** (Storyblocks Small Business, Epidemic Pro, Coverr Pro) if not yet done.
5. Approve a **hero reserve**: either an Adobe Stock plan or credit pack in the studio's name, or nothing until the first hero need.
6. Connect **"Adobe for creativity"** (and, optionally, the **Getty** and **Shutterstock** connectors for search) in claude.ai. Confirm the Adobe tool list shows Stock licensing.

**Emails and quotes:**
7. **Getty:**
   - Quote for editorial and creative video at about 5-10 clips/month.
   - Does the Claude connector work with a small pack?
   - Written confirmation that monetised YouTube documentaries count as editorial use.
   - API credentials (`Api-Key` + client credentials).
8. **EC Audiovisual Service** (`COMM-GESTION-AV@ec.europa.eu`) and **European Parliament** (webmaster): confirm that monetised YouTube documentary use is allowed with attribution.
9. **FEMA:** permission for international (worldwide YouTube) use of FEMA video.
10. **Coverr:** confirm that the API exposes an "AI-generated" flag, so the adapter can exclude those clips.
11. **Later, only on demand:**
    - AP Newsroom, British Pathé, UK Parliament PRU and Pond5 for specific hero clips;
    - Alamy, for an API quote if editorial stills become frequent.

---

## 12. Hosts to allowlist

| Host | For | When |
|---|---|---|
| `api.dvidshub.net` + DVIDS media CDN host (read from API responses; not yet known) | DVIDS search and download (via relay) | Now |
| our relay host (e.g. `*.workers.dev` exact subdomain) | DVIDS, Pixabay; later Getty token mint and Storyblocks HMAC | Now |
| `images-api.nasa.gov`, `images-assets.nasa.gov` | NASA (API already reachable) | Now |
| `catalog.archives.gov`, `api.europeana.eu`, `api.openverse.org` | Free archives and CC | Now (from earlier files) |
| `api.coverr.co` + Coverr CDN, `www.epidemicsound.com` | Core runtime | Now (from earlier files) |
| `audiovisual.ec.europa.eu`, `multimedia.europarl.europa.eu` | EU footage | After written confirmation |
| `api.gettyimages.com`, `authentication.gettyimages.com`, `mcp.gettyimages.com` + Getty delivery CDN | Getty API/MCP | Only after an agreement |
| `stock.adobe.io` [memory] | Adobe Stock REST (only if a2 is pursued) | Not needed for the connector route |
| `api.alamy.com` | Alamy | Only after an agreement |

- **Research hosts to unblock** in a future research session so these findings can be read directly: dvidshub.net, api-reference.alamy.com, developer.gettyimages.com, audiovisual.ec.europa.eu, media.un.org, pond5.com, istockphoto.com.

---

## 13. Corrections and additions to the earlier files

1. **Adobe.** `MEDIA_ACCESS_ARCHITECTURE.md` §3.3 said the Adobe for Creativity connector is "not an Adobe Stock search". Newer secondary sources and an official `adobe/skills` skill indicate it **includes Adobe Stock search and licensing**, gated on user approval. Re-verify with `tools/list`.
2. **Shutterstock** now has an **official Claude directory connector** (12 Aug 2026; search-focused). The earlier file listed only the `cciq/mcp` search endpoint.
3. **Getty editorial on YouTube.** Some Getty collections restrict YouTube outright (Storyful: no monetised standalone YouTube clips; BBC Motion Gallery: contact a rep). Editorial content excludes "commercial, promotional, advertorial, endorsement, advertising" use unless invoiced. Earlier files called documentary use "classic editorial" from [memory]; it holds in general, but **check per collection**.
4. **Getty and iStock API.** iStock-only accounts get no self-serve API. Getty API keys come via sales; one directory's claim of "auto-approved sandbox keys" is unreliable.
5. **DVIDS:**
   - auth is confirmed as an `api_key` **query** parameter, possibly origin-bound (earlier: "[memory]");
   - media are free for commercial use with a no-endorsement disclaimer;
   - so it needs the relay (a2).
6. **Coverr's library now mixes labelled AI-generated clips.** Add an exclusion filter; authenticity is the point of buying footage.
7. **Wirestock** stopped distributing to stock marketplaces (Apr 2026). It is now an AI-training-data business, confirming "not applicable".
8. **Alamy has an API** (v3; OAuth client credentials; via account manager; video API incomplete). Earlier files didn't cover it.
9. **The Pond5 editorial "from $79" price dates from the 2019 launch.** Treat it as unverified.
10. **iStock video costs 6 credits (Essentials) or 18 credits (Signature).** The Premium+Video subscription is $99 promo / $125 list.
11. **Footage that is not free for commercial use:**
    - UK Parliament footage is **not free for commercial use** (PRU licence £50-180 + VAT).
    - EC Audiovisual Service material is free only "for EU-related information and education" pending confirmation.
    - The UN AV Library is paid and needs a signed licence.
12. **Unsplash+** is a single-individual licence, so it does not fit a company. The Unsplash API's hotlinking and attribution rules don't suit the pipeline.
13. **FEMA** public-domain status is stated for the US; for international use FEMA asks you to contact it.

## 14. Verdict index

| Verdict | Sources |
|---|---|
| **Add now** | DVIDS (a2), Adobe Stock via the Claude connector (b, hero), Openverse, NARA, Europeana (a1). Keep NASA, Coverr Pro, Storyblocks (b), Epidemic |
| **Quote later** | Getty Images (API + MCP, editorial video), Alamy (editorial stills API), AP Newsroom, EC Audiovisual Service and EP Multimedia Centre (written confirmation), 123RF (only if a cheap fixed fee), Storyblocks API |
| **Manual only** | iStock, Shutterstock (connector for search), Pond5 incl. Reuters, Reuters Connect, CNBC, Bloomberg (via Getty), British Pathé, UN AV Library, UK Parliament PRU, FEMA, NOAA, Artgrid/Artlist, Mixkit, DroneImageBank (test), company press kits (written grant) |
| **Skip** | Dreamstime, Depositphotos, Wirestock, Unsplash+/Unsplash API, Flickr API (use Openverse), Newsflare, Storyful, Envato, third-party MCP wrappers |

## 15. Open items

1. Adobe connector: exact Stock tools; whether licences bought there land in the studio account with standard licence IDs and receipts.
2. Getty connector: minimum agreement; whether editorial video downloads are included on small packs.
3. Shutterstock connector: whether licensing and download work inside Claude.
4. DVIDS: whether the key's origin binding allows server-side relay calls; the media CDN host; rate limits.
5. EC AV Service, EP and FEMA: written confirmations (§11).
6. 123RF: whether the key goes in a header or a query string; fixed-fee quote size.
7. DroneImageBank: licence text, before any test purchase.
8. Coverr: whether the API exposes an AI-generated flag.
