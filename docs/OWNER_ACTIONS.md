# Owner action list (consolidated)

> **Update 2026-12-13 (real footage first).** Done: `live.staticflickr.com` allowed (P7). A Wikimedia contact is set as an environment variable, not in the repo; it goes only to Wikimedia hosts. Model spend is approved with a hard cap per run (`STUDIO_LLM_BUDGET_USD`); sourcing uses the mid-tier model (`STUDIO_SOURCING_MODEL`). Stand-in plates now fail QC.
>
> | # | Action | Unblocks | Importance |
> |---|---|---|---|
> | S0 | **Pixabay API key** (free, instant: pixabay.com/api/docs after sign-up) → `PIXABAY_API_KEY` in `.env` | Contemporary stock video and photos under a free licence. The adapter is built, and its hosts are already allowed here. The free archives have almost no 2020s airline footage | **Critical** for real B-roll now |
| S0b | **Register an Openverse app** (free: POST /v1/auth_tokens/register/ with a name, description and email) → `OPENVERSE_CLIENT_ID` / `OPENVERSE_CLIENT_SECRET` in `.env` | Flickr's Creative Commons photos at proper rate limits. The platform mints and renews its own token; the anonymous limit was the main blocker in real runs | High |
| S1 | **Send the Storyblocks email** asking for API pricing, and whether software you run for yourself may call their MCP | The automated Storyblocks route; until then, download clips yourself into the work-order folder (`docs/STORYBLOCKS_LANE_B.md`) | **Critical** for real B-roll |
>
> **Update 2026-12-13 (v1.7): current list.** This block is the live list; the older blocks below remain as evidence.
> Done since v1.6: hosts `i.ytimg.com`, `catalog.archives.gov`, `api.europeana.eu`, `api.openverse.org`, `api.dvidshub.net` allowed; Openverse adapter live (anonymous); NARA, Europeana and DVIDS adapters built and waiting on keys. The YouTube Data API key was declined; public view counts are used instead.
>
> **Do first (free, no spending)**
>
> | # | Action | Unblocks | Importance |
> |---|---|---|---|
> | P1 | **Approve a second thumbnail slate** (about $0.30–1.50). The first approved run happened 2026-12-13: $0.098 image spend, no draft passed the critic, and the fixes are now built (MW-K-023). The second slate tests them. Afterwards, consider a standing per-slate cap such as $0.60 | Original, art-directed thumbnails (`studio/thumbnail_art.py`). Spend is hard-capped by `STUDIO_IMAGE_BUDGET_USD` (default 0 refuses every call). | **Critical** for thumbnails |
> | P2 | **Approve the identity exploration before E1**, about $0.40–0.70 of image generation (`docs/LORA_E1_RUNBOOK.md` §1a) | Choose the look to train from 4–6 candidates instead of assuming editorial ink | High |
> | P3 | **NARA API key** (catalog.archives.gov, free; ask NARA by email) → saved through the secure form as `x-api-key` | US National Archives photos and film, unrestricted records only | Medium |
> | P4 | **Europeana API key** (pro.europeana.eu, free) → secure form, header `X-Api-Key`; then set `STUDIO_EUROPEANA=1` | European archives, open licences only | Medium |
> | P5 | **DVIDS API key** (api.dvidshub.net, free) **plus a tiny relay we own** (its key is a query parameter) → set `DVIDS_RELAY_URL` | US government military and disaster footage, public domain | Medium |
> | P6 | **Openverse app registration** (free) via a relay for the token mint, or accept anonymous rate limits (we hit 429 during testing) | Reliable CC0 / CC BY image search | Low |
> | P7 | **Allow upstream download hosts** as needed, starting with `live.staticflickr.com` (most Openverse hits) | Downloading licensed Openverse files | Low |
> | P8 | **Mark MW-K-014…022 and the 22 new MW-TH-* reference records** Active, or edit or reject them | Agents use only Active records | Medium |
> | N1 | (unchanged) **Connect GitHub to Claude and name the canonical repos** | Porting into the canonical implementation | **Critical** |
> | N4 | (unchanged) **Choose a studio contact for the SEC User-Agent** | `www.sec.gov` ticker lookups | Medium |
>
> **Purchases (each needs your explicit approval; the ~$70–90/mo envelope is not blanket approval)**
>
> | # | Item | Why | Cost |
> |---|---|---|---|
> | S1 | Storyblocks Small Business + its Claude connector | Contemporary B-roll, interactive sessions (route b) | about $40/mo |
> | S2 | Epidemic Sound Pro + MCP key | Content-ID-safe music and SFX | about $17/mo |
> | S3 | Coverr Pro (after its written confirmation, N7) | Contemporary B-roll with an MCP | about $11/mo |
> | S4 | Hero reserve: Adobe Stock through the Claude connector, per asset, approved each time | One hero clip a video when the story needs a real place or company | $15–20/mo reserve |
> | S5 | Getty Images: request a quote and written confirmation of editorial-licence limits | Editorial news footage for real companies and events | quote |
> | N2/N3 | (unchanged) E1 LoRA, $5 cap, after P2; RunPod access | Proprietary property look | about $3 |
>
> **Where each media resource can be used**
>
> | Resource | Interactive Claude session | Standalone production runtime |
> |---|---|---|
> | Wikimedia, LOC, NASA, Smithsonian, archive.org, Openverse | yes | yes (a1/anonymous) |
> | NARA, Europeana | yes, once keyed | yes (header key injected by the proxy) |
> | DVIDS, Pixabay, Openverse app | yes, once keyed | only through a relay we own (query-string keys) |
> | Storyblocks, Epidemic, Adobe Stock, Getty, Shutterstock, Unsplash connectors | **yes** (route b; files land in `inbox/` and are ledgered) | no: consumer licences and MCP terms are for interactive use, unless an API contract says otherwise |
> | Storyblocks API, Epidemic partner API | n/a | only with an enterprise contract (quote) |
> | Reuters, AP, Pathé, UN footage | manual purchase (route c) | no |
> | OpenRouter images and LLMs | yes | yes (key injected; image spend capped) |

> **Update 2026-12-13 (v1.6): media access.** Evidence:
> - `docs/research/MEDIA_ACCESS_ARCHITECTURE.md`
>
> Built and waiting on you:
> - `studio/sourcing/sources/storyblocks.py`: the Storyblocks API adapter, which signs through a relay we own (`tools/storyblocks_relay.py`).
> - `studio/sourcing/brokered.py`: ingests files that a Claude session fetched through the official Storyblocks, Epidemic or Coverr MCP.
>
> Development subscriptions are now in scope. **Each purchase still needs your explicit approval.**
>
> | # | Action | Why | Cost | Importance |
> |---|---|---|---|---|
> | M1 | **Apply for Storyblocks API test keys** at developer.storyblocks.com/register | Unlimited search plus 5 downloads per media type, to check the adapter's field mapping. Test downloads are not for published videos. | free | High |
> | M2 | **Approve the Storyblocks subscription on a Business-licence plan**, in the studio entity's name. Then connect the official Storyblocks connector in claude.ai. | Interim lane B. A Claude session sources the clips it places and writes `inbox/<video>/handoff.jsonl`; we ingest and ledger them. This is the MCP's permitted use. Our runtime never calls the MCP. | about $40–60/mo | High |
> | M3 | **Email Storyblocks** the question in §1.1 of the research doc, plus a request for an API quote | We need written confirmation before running MCP sourcing from API or Agent SDK surfaces unattended. The API is quote-only, priced by libraries × monthly active users. | none | High |
> | M4 | **Approve Epidemic Sound Pro**, or Business Plus if more than 3 channels. Then create its MCP API key; it would go in as a network secret, offered through the secure form. | Its MCP accepts an account key in a header, so the proxy can inject it. Skip the Partner API: it is for embedding music in other companies' products. | about $17/mo (Pro, annual) | High |
> | M5 | **Storyblocks relay:** if the API is adopted, deploy `tools/storyblocks_relay.py` on infrastructure you control, with the keys in that host's secret store | The HMAC signature can't come from header injection. The private key must never sit in a studio session. | about $0–5/mo | Medium (after M3) |
> | M6 | **Free keys:** request NARA and Europeana keys, and allow `api.openverse.org`, `catalog.archives.gov` and `api.europeana.eu` | Archival and public-domain breadth. Adapters come next. | free | Medium |
> | M7 | Coverr Pro (about $11/mo), once N7 is answered | Contemporary B-roll with an MCP | about $11/mo | Low |
>
> Corrections to the v1.5 media file:
> - The Freesound API is non-commercial unless licensed.
> - The Jamendo API is non-commercial.
> - Envato Elements has no API.
> - Adobe Stock server-to-server access is Enterprise-only.
>
> Shared media overhead if M2, M4 and M7 are approved: **about $70–90/mo**.

> **Update 2026-12-13 (v1.5).** This block supersedes the rows it names. Evidence:
> - `docs/research/MEDIA_PROVIDERS_2026.md`
> - `docs/research/SELF_HOSTED_MEDIA.md`
> - `docs/LORA_EXPERIMENT_PLAN.md`
>
> **Done since v1.4 (no action needed):**
> - **Notion:** the key is saved for api.notion.com and works; agents sync the shared-intelligence workspace.
> - **OpenRouter:** the key is saved and a live call was verified. All LLM calls can now run through it (`STUDIO_LLM_PROVIDER=openrouter`), so **B2 (Anthropic key) is no longer needed**. See the "Direct Anthropic" note below.
> - **A4 (allowed hosts):** done for `data.sec.gov`, `www.sec.gov`, `fred.stlouisfed.org`, `query.wikidata.org`, `www.wikidata.org` and `api.worldbank.org`.
> - **C3 (FRED key):** not needed. FRED's keyless CSV works.
> - **Fish** and **Smithsonian:** as in the previous update.
>
> **New or changed actions:**
>
> | # | Action | Why | Cost | Importance |
> |---|---|---|---|---|
> | N1 | **Connect GitHub to Claude** (https://claude.ai/connect-github), install the Claude GitHub App on the canonical Manyworlds repos, then start a session with those repos selected | I still can't see the canonical implementation. `list_repos` says the GitHub account isn't connected, and github.com/jolthedev1/manyworlds is empty. Porting into the canonical code waits on this. | none | **Critical** |
> | N2 | **Approve LoRA experiment E1:** about $2.90 estimate, **$5 cap**, replacing the rejected $25 S1. Choose the look. | One RunPod pod session: a Qwen-2512 LoRA plus a Klein-4B challenger, judged blind against Edit-2511 reference conditioning and prompt-only. | about $2.90 | High |
> | N3 | **RunPod account** with a spend alert. The key would go in as a network secret for `api.runpod.ai`, offered through the secure form when you're ready. | Self-hosted training (E1) and, later, a ComfyUI serverless endpoint (`STUDIO_IMAGE=comfyui:qwen2512-t2i`). fal becomes optional. | about $3 for E1; serverless about $10–15/mo once live | High |
> | N4 | **Choose a contact for the SEC User-Agent** (`STUDIO_HTTP_CONTACT`): a studio address of your choosing | `www.sec.gov` (ticker lookup) returns 403 without one. Company facts by CIK already work. I won't use your personal email without your say-so. | none | Medium |
> | N5 | **Mark the Notion records MW-K-014 to MW-K-020 Active**, or edit or reject them | Seven research findings I added as "Needs review": thumbnails, Test & Compare, Pexels, Fish. Agents only use Active records. | none | Medium |
> | N6 | **Pixabay:** accept a small relay, or a plain env var holding the key | Its key is URL-only, so the proxy can't inject it, and there is no header option (rechecked). | none | Low |
> | N7 | **Coverr:** ask Coverr to confirm in writing that monetised YouTube use is allowed | The 2026 licence page reads as allowed; the old API docs say otherwise. Pro tier is about $10.80/mo. | about $11/mo if adopted | Low |
> | N8 | **Storyblocks:** add its MCP connector at claude.ai/customize/connectors (new sessions pick it up), and buy **Small Business** (about $40/mo), not Individual | The Individual licence covers only the signer and 1–2 channels, not a company. Downloads through MCP are licensed on paid plans. | about $40/mo | High when publishing starts |
> | N9 | **Epidemic Sound Pro** (about $17/mo, 3 channels per platform). Its MCP can now download. | Music and SFX that are safe for Content ID. Avoid Suno and Udio (litigation, downloads disabled). BBC SFX are not allowed in monetised video. | about $17/mo | High when publishing starts |
>
> **Pexels:** new API keys have been paused since at least October 2026. **Not a blocker**: Smithsonian, Wikimedia, LOC, NASA and archive.org are live, and premium stock covers the rest.
>
> **Portfolio economics (media licensing).** Estimates, separating shared overhead from per-video cost:
>
> | Volume | Fixed (shared) | Per video, incremental |
> |---|---|---|
> | 8 videos/mo | about $57–70/mo: Storyblocks Small Business + Epidemic Pro, Coverr optional. That is about $7–9/video of overhead. | about $0–6 in hero clips (Adobe Stock about $22–24 per clip, bought only when the story needs it) |
> | 30 videos/mo | about $230–280/mo. That is about $8–9/video, but it buys 3–10 channels. | about $3–8 in clips |
> | 100 videos/mo | Enterprise quotes (Storyblocks API, Getty MCP, Epidemic). The research estimates $1.5–4k/mo, which I treat as an upper bound until quoted. | small |
>
> The $5 per-video target is met on the *incremental* line at every volume. Subscriptions are overhead and should be judged against the portfolio, not one video. **Recommendation:** buy nothing until the first video is ready to publish. Then buy Storyblocks Small Business and Epidemic Pro together (about $57/mo).
>
> **Direct Anthropic access.** Nothing *requires* it. Differences through OpenRouter:
> - Anthropic's server-side web *fetch* tool has no equivalent. The researcher uses OpenRouter's web-search plugin plus our own fetchers.
> - Thinking blocks are not round-tripped.
> - Anthropic's server-side refusal fallback isn't available.
>
> A direct key would only be worth adding if the researcher's source quality drops measurably.

> **Update 2026-12-13.**
> - **Fish:** key saved as a network secret and verified live. The account has no API credit, so only the free model `s2.1-pro-free` runs (`FISH_MODEL=s2.1-pro-free`). Its commercial terms are unconfirmed; add credit before publishing.
> - **Smithsonian:** key saved and verified. The adapter is live and `ids.si.edu` is allowed.
> - **Pixabay:** blocked, because its key is a URL parameter the proxy can't inject.
> - **Coverr:** on hold until its commercial-use terms conflict is resolved.
> - **Storyblocks MCP:** not connected to cloud sessions yet.
> - **github.com/jolthedev1/manyworlds:** empty, with no commits.

The single list of things only you can do: access, accounts, keys, approvals and purchases. It replaces the scattered lists in `KEYS.md`, `research/PREMIUM_RESOURCES.md` and `research/LORA_TRAINING.md`; those remain the evidence.

- **Nothing has been bought, registered or approved.**
- Prices were seen 2026-12-12 in search extracts. Vendor pages could not be opened from this environment, so confirm each price at checkout.
- Keys go in the environment's **network secrets**, never in code, env files or the setup script.

"Integration" means what exists in this codebase today:
- **built**: code exists and is tested offline, waiting only on the key
- **gated**: built but blocked behind an approval flag
- **stub**: a placeholder that refuses to run
- **none**: nothing written yet

## A. Decisions and access (no spending)

| # | Action | Why it matters | Integration | Importance |
|---|---|---|---|---|
| A1 | **Connect GitHub to this environment and name the canonical Manyworlds repos** (Manyworlds, Creator Studio, HyperFrames) | I can't see the canonical implementation from here: GitHub isn't connected, and Notion has no Manyworlds pages. Until I can, this workspace risks duplicating it. See "Relationship to Manyworlds" in the morning report. | n/a | **Critical** |
| A2 | **Approve LoRA stage S1** (cap $25) and choose the look to train (proposed: `editorial-ink`) | First custom property adapter; tests whether LoRAs beat reference edits for us. Plan and gates: `docs/LORA_EXPERIMENT_PLAN.md`. | gated (`STUDIO_ALLOW_TRAINING=1` + recorded Approval) | High |
| A3 | **Provide 3–10 seed images for that look**, or approve a first Qwen-Image round as the look | Training data must have recorded provenance; I won't train on unknown-origin images. | built (`studio.lora.dataset`) | High (with A2) |
| A4 | **Allow these network hosts** (Settings → environment → network): `data.sec.gov`, `www.sec.gov`, `api.stlouisfed.org`, `api.worldbank.org`, `ourworldindata.org`, `query.wikidata.org`, `www.wikidata.org`, `api.openverse.org`, `collectionapi.metmuseum.org`, `freesound.org`, and `fal.media` / `v3.fal.media` (where fal serves generated files) | Verified-data charts, more free archives, and downloading fal outputs. Hosts for keys saved as network secrets (fal, Fish, Anthropic) are allowed automatically when the key is saved. | partial | High |
| A5 | **Name the source for the $22B United figure** (or let me replace it with an EDGAR figure once A4 is allowed) | QC blocks the v1.3 demo: "unsourced figure" on beat r02. | built (provenance QC) | Medium |
| A6 | **Create the Notion workspace** when convenient | Knowledge library for agents; structure proposal in `docs/KNOWLEDGE_LIBRARY.md`. Optional and never a blocking step. | none (proposal) | Medium |

## B. Pay-as-you-go keys (no commitment; per-video cost only)

| # | Resource / registration | Enables | Price and commitment | Automated? | Integration | Importance |
|---|---|---|---|---|---|---|
| B1 | **fal.ai**: https://fal.ai/dashboard/keys | Style-card stills, i2v, LoRA training and inference, Topaz upscaling, Bria cutouts | Pay per use, prepaid credit. About $2.50–4.70 per 10-min video by style; LoRA S1 ≈ $15 | Yes | built (`STUDIO_IMAGE=fal:auto`, `studio.lora`) | **Critical** |
| B2 | **Claude API**: `ant auth login` (Console sign-in) or a key from https://console.anthropic.com | Vision relevance and watermark checks, story context, director, critic, LoRA captioning and eval judge | About $0.30–0.80 per video | Yes | built | **Critical** |
| B3 | **Fish Audio**: https://fish.audio/app/developers/ | Publishable narration with word timestamps | About $15 per million bytes (≈ $0.15 per 10-min script); prepaid credit | Yes | built | **Critical** |
| B4 | **Pexels**: https://www.pexels.com/api/ | Modern stock video and photos (the main gap in v1.3: 2020s subjects) | Free; 200 req/h; attribution link | Yes | built | **Critical** |
| B5 | **Pixabay**: https://pixabay.com/api/docs/ | Second modern stock pool | Free; cache 24 h | Yes | built | High |
| B6 | **AssemblyAI**: https://www.assemblyai.com | Word timings on any narration (non-Fish voices, interviews); checking TTS reads the script exactly | $0.21 per audio hour (≈ $0.035 per video) | Yes | none (local aligner covers Fish/espeak) | Medium |
| B7 | **Freesound**: https://freesound.org/apiv2/apply | Real ambience and foley (CC0/CC BY only) | Free | Yes | none | Medium |
| B8 | **RunPod** (only if fal trainers don't fit): https://www.runpod.io | Self-hosted LoRA training (ai-toolkit config already generated) | H100 about $2.69/h community; per-second billing | Yes | built (config only) | Low |

## C. Free registrations

| # | Resource | Enables | Terms to respect | Integration | Importance |
|---|---|---|---|---|---|
| C1 | **YouTube Data API v3 + Analytics + Reporting**: https://console.cloud.google.com (OAuth on your channel) | Upload, thumbnails, captions; retention and CTR fed back into planning and packaging | 10k units/day; an upload ≈ 1,600 units. **Publishing stays manual until you say otherwise.** | none | **Critical** (for the feedback loop) |
| C2 | **SEC EDGAR**: no key; needs a User-Agent with a contact name and email that **you choose** | Authoritative company financials for business charts | 10 req/s. I won't use your personal email without your say-so. | none (needs A4) | **Critical** for business videos |
| C3 | **FRED**: https://fred.stlouisfed.org/docs/api/api_key.html | Macro and finance series | Screen out "copyrighted" third-party series | none | High |
| C4 | **World Bank / Our World in Data / Wikidata**: keyless | Development and global data; entity facts and dates | CC BY 4.0 / CC BY / CC0; credit on screen | none | High |
| C5 | **YouTube Audio Library** (in YouTube Studio) | Free Content-ID-safe music for the first videos, before any music subscription | No API: manual pick per video, logged in the ledger | n/a | High (bridges until D1) |
| C6 | **Sonniss GDC bundles**: https://sonniss.com/gameaudiogdc | Tens of GB of pro SFX, royalty-free | Read the 2026 licence PDF in the zip | none (index locally) | High |
| C7 | **Google Fonts** (OFL), **Natural Earth**, **Protomaps** (self-hosted) | Brand type; map graphics without per-request fees | OFL; public domain; ODbL credit "© OpenStreetMap" | partial (fonts bundled) | High |

## D. Subscriptions to buy when volume justifies them (approval required)

| # | Resource | Enables | Price and commitment | Automated? | Integration | Buy when |
|---|---|---|---|---|---|---|
| D1 | **Epidemic Sound** Creator / Pro: https://www.epidemicsound.com/pricing | Music and SFX with **channel safelisting** (no Content ID claims); stems | About $10/mo (Creator, 1 channel) or $17/mo (Pro, 3 channels), billed yearly | MCP server on a normal subscription (beta; download over MCP unverified); partner API by contract | none | Publishing starts and the Audio Library runs thin. **First paid subscription I'd buy.** |
| D2 | **Storyblocks** Unlimited All Access: https://www.storyblocks.com/pricing | Unlimited footage, music and SFX | About $30/mo billed yearly (monthly about $65, conflicting) | **No** on consumer plans (API is enterprise, quote only) | stub | You produce 8+ videos a month and free stock leaves gaps. Downloads are manual or assisted, then go into the ledger. |
| D3 | **ElevenLabs** Creator: https://elevenlabs.io/pricing | Second narration voice, Voice Design, SFX generation, Eleven Music | $22/mo; API TTS about $0.05–0.10 per 1k chars | Yes | none | Fish quality or voice range falls short on a property. A/B against Inworld first (about 10x cheaper). |
| D4 | **1of10** Basic/Pro: https://1of10.com/pricing | Outlier research for titles, thumbnails, topics | About $19–29/mo (Pro $69–89, reportedly with API/MCP) | Pro only (unverified) | none | Packaging is the bottleneck. Try 1 month. |
| D5 | **Commissioned seed art** for a property (illustrator) | A distinctive, ownable look plus clean LoRA training data | About $300–800 per style set of 8–12 images [estimate]; **the contract must grant ML training rights** | n/a | built (rights check needs "train" in the grant) | A property is greenlit and a look should be truly ours |

## E. Quotes to request (no commitment)

| # | Resource | Why | Integration | Importance |
|---|---|---|---|---|
| E1 | **Shutterstock self-serve API**: https://www.shutterstock.com/api/pricing | The only premium library with self-serve licensing by API; confirm video tiers and prices | stub | Medium-High |
| E2 | **Storyblocks API**: https://www.storyblocks.com/api | Compare the effective per-clip cost at ~100 clips/month against D2 | stub | Medium |
| E3 | **Archival per clip** (Pond5 x Reuters, CriticalPast, British Pathé) | Real footage for hero historical moments: about $79–219 per clip, approved each time | stub | As needed |

## F. Don't buy (evaluated and rejected)

- **Envato.** No API on any plan.
- **Artgrid.** No footage API; annual only.
- **Midjourney.** No API, and its terms ban automation.
- **Getty / Pond5 APIs.** Partner deals that don't suit a studio this size.
- **Crunchbase and Statista.** Enterprise prices, and redistribution is restricted.
- **Personal market-data tiers** (FMP, Massive, Alpha Vantage). They likely don't permit on-screen display.
- **Adobe Firefly Services.** About $1k/mo minimum.
- **Recraft as a source of LoRA training data.** Its terms forbid it. It's still fine for normal generation.

## Per-video economics with the recommended stack

10-minute video, illustrated style, about 40 generated stills and 6 i2v clips:

| | 8 videos/month | 30 videos/month |
|---|---|---|
| Variable: fal stills + i2v | $2.50–4.70 | $2.50–4.70 (≈ –$0.2 with a promoted LoRA on bulk stills) |
| Variable: Claude + Fish + AssemblyAI | $0.50–1.00 | $0.50–1.00 |
| Fixed: Epidemic Pro ($17) | $2.13 | $0.57 |
| Fixed: Storyblocks ($30), only if bought | +$3.75 | +$1.00 |
| **Total without / with Storyblocks** | **$5.1–7.8 / $8.9–11.6** | **$3.6–6.3 / $4.6–7.3** |

- **At 8 videos a month:** hold off on Storyblocks. Free stock (B4, B5) plus generation is enough.
- **At 30 videos a month:** both subscriptions fit inside the ~$5 target.
- **Biggest lever:** the fal line. The style cards already route bulk stills to the cheapest model that holds the look, and a promoted LoRA moves bulk stills to ~$0.03 each.
