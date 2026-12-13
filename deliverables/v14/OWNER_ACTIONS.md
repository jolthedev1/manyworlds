# Owner action list (consolidated)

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
