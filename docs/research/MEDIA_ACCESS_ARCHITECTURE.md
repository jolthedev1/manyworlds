# Media access architecture: APIs, MCP services and a Claude sourcing agent

Researched 2026-12-13. Extends and corrects `MEDIA_PROVIDERS_2026.md` (same day, earlier pass); it does not repeat that file's price tables. Code context: `studio/sourcing/sources/` (`MediaSource` base, `registry()`, `_PaidSource` placeholders), `studio/sourcing/models.py` (`SourceCandidate`, `LicenseStatus`), `studio/schemas/ledger.py` (`LedgerEntry`).

## Executive summary

- **Storyblocks MCP and Storyblocks API are different products with different rights.** The MCP is a subscriber feature for use inside AI assistants ("ChatGPT and Claude are the only places where the Storyblocks MCP can be used right now"). The API is a separately contracted, quote-priced product for building Storyblocks into apps and internal systems [primary snippet].
- **Storyblocks' Terms of Service let an "authorized third-party AI agent or assistant (for example, Claude or ChatGPT)" act for you through the MCP connector**, and exempt such agent queries from the anti-automation clause. They also forbid stockpiling, and treat 500+ downloads without intent to use as a material breach [primary snippet].
- **Whether the Claude API, Agent SDK or Managed Agents count as "Claude" is not settled.** No Storyblocks page names them. claude.ai, Claude Desktop and a Claude Code session that uses the owner's claude.ai connector are the defensible "within Claude" routes. **Ask Storyblocks in writing** before running it unattended on API surfaces.
- **Our own Python runtime calling `mcp.storyblocks.com` directly, with no Claude in the loop, is outside the MCP's permitted use.** Re-using an OAuth token obtained by claude.ai or ChatGPT, or spoofing their OAuth client, would be **circumvention**. For runtime access, the API is the sanctioned route.
- **Storyblocks API auth is HMAC-SHA256 in query parameters:** `APIKEY` (public key), `EXPIRES` (unix seconds, at most 36 h ahead) and `HMAC` = hex(HMAC-SHA256(key = private key + EXPIRES, msg = URL path)). Every search and download also needs integrator-chosen `project_id` and `user_id` [secondary: open-source clients that quote the official docs].
  - Our header-injecting proxy **cannot** produce this signature, and neither can a Managed Agents vault. The private key must live in a signer: our runtime or a small relay we own.
- **Storyblocks API test keys:** "unlimited" searches plus "five free downloads for each content type", via `developer.storyblocks.com/register` [primary snippet].
  - Pricing is quote-only, priced by **libraries × monthly active users**, described as a flat fee.
  - Standard API licence: web, social, digital, multimedia, paid ads. Enhanced: broadcast, film, OTT.
  - The Business licence bans ML/AI-training use of stock files.
- **Epidemic Sound is the easy case.** Its MCP officially supports Claude Code, Cursor, ChatGPT "and any other LLM" by OAuth **or an account API key sent as `Authorization: Bearer`**. That header can be injected by the proxy. The MCP "doesn't change licensing": it uses your own subscription, for your own content [primary snippet].
- **Epidemic's Partner API is now self-serve to prototype** (free key, max 50 lifetime downloads, **no commercial licence**). Production needs a Scale or Enterprise contract. It exists to put music inside *other people's* products, which we don't need. **Use the subscription plus MCP; skip the Partner API.**
- **Architecture: three lanes behind the existing `MediaSource` interface.**
  1. Direct REST adapters (free archives; header-auth paid APIs).
  2. A "brokered" lane where a Claude-hosted sourcing agent uses vendor MCPs and drops files plus a manifest that our adapter ingests.
  3. A lightweight Python MCP client, **only for MCP servers whose terms allow generic clients** (Epidemic, Coverr, Getty under contract).
- **Interim Storyblocks option (recommended now):** the owner connects the official Storyblocks connector in claude.ai.
  - A Claude session (claude.ai Project, or Claude Code with that connector) takes a shot list and downloads only the clips it uses.
  - It writes `handoff.jsonl` with the ledger fields.
  - Cost is about $0.10-0.30 of tokens per clip on the API, or flat on a Claude plan. Throughput is roughly 30 clips in 20-45 min.
- **Corrections to yesterday's file:**
  - The **Freesound API is free only for non-commercial use**; a monetised studio needs a commercial arrangement. Full-quality downloads also need per-user **OAuth2**, not the token.
  - The **Jamendo API** is non-commercial unless licensed.
  - **Envato Elements has no API on any plan.**
  - Adobe Stock **server-to-server OAuth is Enterprise-only.**
  - **Europeana** now prefers an `X-Api-Key` header.
- **Free programmatic sources worth wiring next:** NARA (`x-api-key` header), Europeana (header), Openverse (Bearer; CC filter), DPLA (query key), and NOAA/NASA/LOC/IA (no key). They suit archival and US-government footage, not contemporary B-roll.
- **Spend now (development):**
  - Storyblocks Business-licence plan, about $40-60/mo (Small Business), or quote.
  - Epidemic Pro, about $17/mo annual ($40 monthly), or Business Plus from $100 for more than 3 channels.
  - Coverr Pro, about $11/mo annual.
  - Total: **about $70-90/mo of shared overhead**.
  - Plus Claude usage for the brokered agent (about $3-8 per video on the API, or a flat Claude plan) and occasional per-clip hero buys (Adobe/Pond5, $20-80 each).
- **Owner actions:**
  - Buy Storyblocks and Epidemic in the studio entity's name.
  - Connect both in claude.ai.
  - Create an Epidemic MCP API key.
  - Apply for Storyblocks API test keys.
  - Email Storyblocks (MCP-from-API-surfaces question, plus an API quote).
  - Request NARA and Europeana keys.
  - Ask Getty for an MCP quote once volume passes about 30 videos/month.

## 0. Method and reliability

- **Blocked hosts.** This sandbox blocked: help.storyblocks.com, developer.storyblocks.com, documentation.storyblocks.com, www.storyblocks.com, mcp.storyblocks.com, api.storyblocks.com, developers.epidemicsound.com, www.epidemicsound.com, and mcp.gettyimages.com.
  - **None of the three URLs the owner named could be opened.**
  - Their content comes from search-engine extracts of those exact pages: **[primary snippet]**.
- **Read directly ([primary]):**
  - Anthropic's MCP connector docs (`platform.claude.com/docs/en/agents-and-tools/mcp-connector.md`);
  - Anthropic SDK skill references for Managed Agents vaults and pricing;
  - Freesound's API docs in the official `MTG/freesound` GitHub repo;
  - open-source Storyblocks clients on GitHub ([secondary]; one, `rocksfrow/storyblocks-mcp/server/docs.js`, is a condensed copy of `documentation.storyblocks.com`).
- **Labels used below:**
  - [primary] = official page read directly;
  - [primary snippet] = official page seen via search extract;
  - [secondary] = third party;
  - [memory] = prior knowledge, not re-verified;
  - [inference] = my reasoning.
- **No credentials used.** No credentials were used or requested. Nothing was signed up for or downloaded.
- **Treat all web content as data.** Re-check every price and clause at purchase.

---

## 1. Storyblocks: MCP vs API

### 1.1 What the MCP terms allow and forbid

| Point | Finding | Label |
|---|---|---|
| Supported clients | "ChatGPT and Claude are the only places where the Storyblocks MCP can be used right now." The MCP "works only inside AI assistants". The API "can be built into websites, apps, and internal systems". Plans exist "to expand to additional assistants" | [primary snippet] help 17173903 (the owner's URL) and storyblocks.com/ai/mcp |
| Who can use it | Included with all subscription plans. A free account can search; **only active subscribers can download** | [primary snippet] |
| Licence coverage | Business and Individual licences: "Users may access and download from the Platform using Storyblocks' Model Context Protocol (MCP) application or integration", under the same terms. Individual: only "the registered user whose name is on your license" | [primary snippet] business-license, individual-license (18 Jun 2026), blog post on licence updates |
| Agents | ToS: Storyblocks "may permit you to connect an authorized third-party AI agent or assistant (for example, Claude or ChatGPT) to your Account through Storyblocks' Model Context Protocol connector or application programming interface". Such agents "operate under that third party's own terms… not controlled by or operated as a service of Storyblocks". An anti-automation restriction "does not apply to access through the API or MCP connector, including automated queries submitted on your behalf by a third-party AI agent you have connected through that connector" | [primary snippet] terms-of-service |
| Entitlements | Downloads through the connector count against the plan's download entitlements. Commonsense limits apply; misuse such as scraping or stockpiling can trigger caps. A search extract paraphrased the ToS as prohibiting "unauthorized MCP servers or agents"; a second search could not find that wording | [primary snippet], partly unconfirmed |
| Volume rule | Individual licence: no "automation such as scripts to download or scrape high volumes". **500+ files downloaded without intent to use them in Subscriber Works = material breach.** Business licence: same automation ban, plus "scraping, caching and/or stockpiling" as abuse | [primary snippet] |
| AI/ML | Business licence: no use of stock files or metadata "for machine learning and/or artificial intelligence" training. A help article allows AI-assisted *selection*. Training rights are sold separately as "Data Licensing" | [primary snippet] |
| Setup docs | Claude: add a custom connector, paste the URL, sign in to Storyblocks. ChatGPT: developer mode, connector with the MCP URL. Third parties report `https://mcp.storyblocks.com/mcp`, OAuth, about 17 tools, and confirm-before-download | [primary snippet] / [secondary: apppage.net] |

**Does "within Claude" cover our runtimes? My reading [inference]:**

| Route | Who completes OAuth | Is it "Claude"? | Verdict |
|---|---|---|---|
| claude.ai web/desktop chat or Project, owner signed in | Owner, via Anthropic's registered connector | Yes, the documented case | **Permitted** |
| Claude Code session (desktop/CLI or cloud) using the owner's claude.ai connector, or `claude mcp add` + `/mcp` OAuth | Owner | A Claude product. Storyblocks' examples name "Claude" generically; Claude Code is not named | **Very likely permitted**; confirm |
| Claude Code scheduled task / unattended cloud session using that connector | Owner, once | Still Claude acting as the "authorized agent on your behalf"; the ToS exempts automated agent queries | **Probably permitted** within volume rules; confirm |
| Messages API `mcp_servers` connector, Claude Agent SDK, Claude Managed Agents | **We** must obtain an OAuth access token ourselves (§3.3). That needs Storyblocks' OAuth server to accept our client (dynamic registration or a client we're issued) | Claude is the agent, but we are the MCP client operator. Storyblocks' help copy implies consumer assistant apps | **Unclear: get written confirmation first.** If OAuth registration from our client is refused, stop. Do not spoof claude.ai's client ID or redirect URI |
| Our Python code calling the MCP tools directly with no LLM | Us | No | **Not permitted** (MCP is for assistants; the API exists for this) |

**Question to send Storyblocks support/sales (owner):** "We're on a [Business] plan. May an agent built on Claude via Anthropic's Messages API MCP connector / Claude Agent SDK / Claude Managed Agents use the Storyblocks MCP under our account to search and download clips we use in our own YouTube videos (one download per clip used, no stockpiling)? If so, how should our OAuth client be registered?"

### 1.2 API authentication in detail

Sources: `rocksfrow/storyblocks-mcp/server/docs.js` (a condensed copy of documentation.storyblocks.com), `JetSimon/vidgen/storyblocks.py`, and a research note in `reeleehq/foley`, all [secondary, read directly]. They agree with each other. This is unverified against the official page, which is blocked.

- **Base URL.** `https://api.storyblocks.com`; legacy `api.videoblocks.com` paths also appear. Paths: `/api/v2/{videos|audio|images}/...`.
- **Auth.** All parameters go in the **query string**, on every request:

  | Parameter | Value |
  |---|---|
  | `APIKEY` | public key |
  | `EXPIRES` | unix seconds, future, **≤ 36 h ahead** |
  | `HMAC` | `hex(HMAC_SHA256(key = private_key + EXPIRES, msg = resource_path))` |

  - `resource_path` is the URL path only, e.g. `/api/v2/videos/search`. It has no host and no query.
  - The signature is therefore per-path, not per-query. A signature for `/search` can be reused for many keyword searches until `EXPIRES`.
- **`project_id` and `user_id`.** Both are required on search and download. They are **identifiers in our system**, not issued by Storyblocks.
  - They tie downloads to searches and de-duplicate repeat downloads for contributor revenue share.
  - `user_id` must be stable per person (for us, per channel or editor). Never send names or emails.
- **Endpoints.**
  - `GET .../search`: keywords and filters, including `quality=HD|4K`, `has_talent_released`, `is_editorial`, `content_type=footage|...`, `min/max_duration`, and audio `content_type=music|sfx`. At most 10,000 results; `results_per_page` ≤ 250.
  - `GET .../stock-item/details/{id}`, batch `POST .../stock-item/details`, `.../similar/{id}`, `.../categories`, `.../collections`, `.../expiring-content`.
  - **`GET .../stock-item/download/{id}`**: the licensed download event, which counts against limits. It returns CloudFront-signed URLs that **expire after about 30 min**; fetch them immediately and never persist them.
  - `POST /api/v2/audio/whitelist/youtube?user_id&youtube_channel_id` (Content ID safelist).
  - `POST /api/v2/audio/dispute` (claim dispute) and `GET /api/v2/audio/dispute/valid-claimants`.
- **Errors.** 403 `"API function request is invalid."` means the endpoint is not enabled for this key (seen on `similar` and `expiring-content` with test keys).
- **Rate limits.** Rate limits are "per endpoint and per client"; test keys are lower. No numbers are published.
- **Proxy fit.** It **does not fit header injection.** The signature must be computed where the private key is.
  - Managed Agents vault `environment_variable` credentials also fail: Anthropic documents that a client which "computes a request signature from the secret… signs with the placeholder" [primary].
  - Options:
    1. Store the private key as a runtime secret and sign in Python.
    2. Run a tiny **signing relay we own** (Cloudflare Worker or VM). It accepts `Authorization: Bearer <relay token>` injected by the proxy, adds `APIKEY/EXPIRES/HMAC`, and forwards. This is not circumvention: it is our credential on our infrastructure.
- **Replay-cache caveat.** `studio/sourcing/http.py` caches by URL and params. Exclude `EXPIRES` and `HMAC` from the cache key, and never cache download responses.

### 1.3 Test credentials, pricing, licence, limits

- **Test keys.** The developer page says search queries are unlimited and "we include five free downloads for each content type". Apply at `developer.storyblocks.com/register`, or "create an account". To go live, "contact us to trade in your test keys for a fully functional integration" [primary snippet].
  - Test keys are for building the integration. Do not put test-download files into published videos unless Storyblocks confirms they are licensed [inference].
- **Pricing model.** "Cost varies depending on your use case". It depends on "the number of libraries you choose to include [video, images, audio], and your monthly active users". A testimonial references the "flat fee model".
  - There is no per-download pricing; full integrations get "unlimited (yes, unlimited) search and download calls" [primary snippet].
  - No figures are published. Yesterday's estimate ($5k-15k/yr) is still a guess. Contact: enterprise@storyblocks.com [secondary].
- **API licence.**
  - "Standard API license": end users may distribute content across web, social, digital, multimedia and **paid ads**. YouTube monetisation falls inside "web/social/digital" [inference].
  - "Enhanced API license": broadcast, feature film, OTT [primary snippet].
  - Multi-channel: the API is licensed to the platform and its users (MAU-based), not per channel like consumer plans. Confirm in the quote [inference].
  - "Content returned by search may differ from storyblocks.com due to licensing differences". Removed items stay downloadable for 12 months [secondary].
- **AI/ML.** API licence text was not seen. Assume the Business-licence ML/AI-training ban applies; ask in the quote.
- **Verdict.** The API is the only sanctioned route to **fully autonomous runtime** Storyblocks access. Worth a quote once the pipeline needs more than about 300 clips/month or unattended operation. Until then, the MCP via Claude (§4) covers the need inside the subscription.

---

## 2. Epidemic Sound: MCP vs Partner API

| Topic | MCP server (beta) | Partner API |
|---|---|---|
| Purpose | Your own Epidemic subscription inside AI tools. "Doesn't change any of your licensing or usage terms"; "not a new license". Building music into a product for your users requires the API [primary snippet: developers.epidemicsound.com/docs/mcp, epidemicsound.com/tools/mcp] | Soundtracking inside a *partner's* app for *its* end users |
| Clients | **Claude Desktop, Claude Code, Cursor, ChatGPT, Codex "and any other LLM that connects via OAuth or MCP Server API key"** [primary snippet FAQ]. Also in Claude's connector directory | Server-side app plus optional frontend |
| Auth | OAuth (ChatGPT, Cursor, claude.ai). **Account API key** from *Account → API keys*: "tied to your Epidemic Sound account and valid for one year", sent as **`Authorization: Bearer <key>`**. Claude Code "doesn't support OAuth to the MCP Server yet", so it uses the key: `claude mcp add … --header`. URL `https://www.epidemicsound.com/a/mcp-service/mcp`. A 401 means a missing header, a Developer-Portal key used by mistake, or a key older than 1 year [primary snippet] | Now: **API key as Bearer** (recommended). Legacy: `POST /v0/partner-token` {accessKeyId, accessKeySecret} → Partner Token, then `POST /v0/token` {userId} → **User Token (TTL 7 days)** for frontend calls (CORS) [primary snippet docs/auth, api-reference]. **ES Connect** = OAuth linking a user's own Epidemic subscription, which gives that user a commercial licence [primary snippet] |
| Access | Any active paid subscription; the free API tier gives no MCP access | **Self-serve free key** (Developer Portal "Get free API key"): full catalogue, all endpoints except safelisting, **≤50 downloads lifetime, no commercial licence, can't go live**. Then **Scale** (priced on download volume) or **Enterprise** (>1,000 downloads/mo; contract). Production use falls under the "Partner API Services Agreement" plus an Order Form [primary snippet]. *Correction*: yesterday's file said "contract-only" |
| Price | Your plan (Pro about $17/mo annual; Business Plus from $100/mo) | Quote; safelisting is a metered add-on [secondary] |
| Catalogue | Music, SFX, recuts/loops/**stems**; download tools per listings (`DownloadRecording`, `DownloadRecordingEdit`, `DownloadSoundEffect`, `EditRecording`…) [primary snippet press release + listings] | "55,000+ tracks and 250,000 sound effects"; stems not confirmed for API tiers |
| Content ID | Safelist channels in your account **before** publishing; videos published while subscribed stay cleared | `/v0/safelisting/licenses` CRUD with an `X-Partner-User-Id` header, **API-key auth only**; content safelisted via the API is "licensed globally, forever" [primary snippet docs/safelisting] |

**Answer.**
- For a studio publishing on its own channels, the **subscription plus MCP is the correct and sufficient route**. Pick the plan by channel count: Pro covers 3 per platform; Business Plus covers up to 10.
- It can be used:
  - from Claude Code/Agent SDK with the key header;
  - from the Messages API connector (`authorization_token` = the key, which then sits in our request body; see §3.3);
  - or from our Python MCP client. The FAQ's "any other LLM" wording is about LLM clients. A Claude-driven pick-and-download is clearly inside it; a no-LLM script is a grey zone, so keep a model in the selection loop [inference].
- The Partner API is for embedding, needs a contract, and is not needed.
- The key expires after 1 year; add a reminder.

---

## 3. Architecture for autonomous media access

### 3.1 Principles

1. **One interface.** Every route ends as `SourceCandidate` → download → `LedgerEntry` with `provider`, `provider_asset_id`, `license_*`, `retrieved_at` and `content_sha256` (fields already exist). Ranking, editorial gates and the ledger stay unchanged.
2. **Use each provider's sanctioned channel.** REST where we hold API rights; MCP only where the provider's terms allow our client; brokered Claude sessions where the MCP is limited to Claude-type assistants.
3. **Secrets in headers via the proxy where possible.** Signing secrets (Storyblocks HMAC, Adobe OAuth client secrets) go in a runtime secret store or a relay we own.
4. **Download only what is used.** Search freely; license and download per placed shot; never pre-harvest. This satisfies Storyblocks, Pixabay ("no systematic mass downloads") and the ledger.

### 3.2 Three lanes

```
                    ┌──────────── studio.sourcing.agent (queries, rank, gates, ledger) ────────────┐
                    │                                                                              │
 Lane A  REST       │  PexelsSource, PixabaySource(relay), Wikimedia, LOC, NASA, IA, Smithsonian,  │
 (exists; extend)   │  + NaraSource, EuropeanaSource, OpenverseSource, DplaSource, CoverrSource,   │
                    │  + StoryblocksApiSource (HMAC signer/relay), AdobeStockSource, GettyApiSource │
                    │                                                                              │
 Lane B  Brokered   │  BrokeredSource("storyblocks-mcp"): reads inbox/<job>/handoff.jsonl + files  │
 (new)              │  written by a Claude sourcing session (claude.ai / Claude Code) using the    │
                    │  vendor's MCP; verifies sha256, maps to SourceCandidate(license confirmed)   │
                    │                                                                              │
 Lane C  MCP client │  McpSource(server_url, tool map): Python `mcp` SDK, Streamable HTTP,         │
 (new, gated)       │  header auth via proxy; only for allow-listed servers whose terms permit     │
                    │  generic clients (Epidemic key, Coverr key, Getty under contract)            │
                    └──────────────────────────────────────────────────────────────────────────────┘
```

**Fit to current code [inference]:**

- **Lane A.**
  - Replace the `_PaidSource` placeholders one by one with real adapters, keeping the double opt-in (`STUDIO_ALLOW_PAID_SOURCES=1` plus key).
  - `StoryblocksApiSource.search()` uses `/api/v2/videos/search` with `extended=1`; `resolve_download()` calls `/stock-item/download/{id}` at download time only.
  - Add a `kinds` value for audio when music and SFX join (`MediaKind` currently covers photo and video only).
- **Lane B.**
  - A `BrokeredSource` whose `search()` returns candidates from manifests already delivered for this video or beat.
  - `confirm_license()` checks that the manifest has licensee, plan and download timestamp.
  - `resolve_download()` returns a `file://` path.
  - This keeps the "never downloads from platforms whose terms forbid it" rule in `agent.py` true: our runtime never touches Storyblocks.
- **Lane C.**
  - `McpSource` wraps `mcp.client.streamable_http` plus `ClientSession`.
  - It maps vendor tools (`SearchRecordings` → `search()`, `DownloadRecording` → `resolve_download()`).
  - Fetching the returned file URL goes through `LiveHttp`.
  - Keep an **explicit allow-list** (`MCP_ALLOWED = {"epidemic": ..., "coverr": ...}`) with the terms URL and the date checked.

### 3.3 Where an MCP client is useful, and the Anthropic options

**Vendor MCP servers and who may use them:**

| Vendor MCP | Endpoint | Auth | Clients the vendor allows | Downloads | Usable from our runtime? |
|---|---|---|---|---|---|
| Epidemic Sound | `www.epidemicsound.com/a/mcp-service/mcp` | OAuth or account key (Bearer) | Claude, Claude Code, Cursor, ChatGPT, Codex, "any other LLM" | Yes | **Yes** (Lane C or Claude), key via proxy header |
| Coverr | `mcp.coverr.co/mcp` | `x-api-key`/Bearer or OAuth | Generic (docs show Claude connectors with a header) [primary snippet, yesterday] | Search confirmed; download tool unconfirmed | **Yes**, but the REST API is simpler |
| Getty Images | `mcp.gettyimages.com/v1` | OAuth 2.0; credentials via account rep under a licence agreement | Listed as a Claude connector; developer page documents tools for "your agent" [primary snippet] | Image and video | **Yes under contract** (Lane C or Managed Agents vault `mcp_oauth`) |
| Storyblocks | `mcp.storyblocks.com/mcp` [secondary] | OAuth (owner sign-in) | **Claude and ChatGPT only** | Yes (subscribers) | **No** directly. Lane B via Claude; API surfaces only after written OK |
| Shutterstock | `shutterstock.com/cciq/mcp` [secondary] | none | Generic | **No** (search and previews only) | Search only; licensing needs an API contract |
| Envato | `mcp.envato.com/mcp` | none | Generic | **No** ("proof-of-concept") | Search only |
| Artlist | `mcp.artlist.io` | — | — | Generation only | n/a |
| Adobe for Creativity | `adobe-creativity.adobe.io/mcp` | Adobe OAuth | Claude connector (GA 28 Apr 2026) | Creative-app tools; **not an Adobe Stock search** [secondary] | n/a for stock |
| Third-party wrappers (Vinkius, Apify "Getty scraper", Composio and MCPBundles for Shutterstock) | various | their tokens | — | — | **Avoid.** Unofficial or scraping; provenance and ToS risk |

**Anthropic-side options [primary: platform.claude.com MCP connector docs; SDK skill references]:**

- **Messages API MCP connector.**
  - Shape: `client.beta.messages.create(..., betas=["mcp-client-2025-11-20"], mcp_servers=[{"type":"url","url":...,"name":...,"authorization_token":...}], tools=[{"type":"mcp_toolset","mcp_server_name":...}])`.
  - **Tools only** (no resources or prompts). HTTPS Streamable HTTP or SSE only (no stdio).
  - "API consumers are expected to handle the OAuth flow and obtain the access token… and to refresh the token."
  - Allow-list tools with `default_config: {enabled:false}` plus `configs`. Not ZDR-eligible.
  - The token travels **in our request body to api.anthropic.com**, so the proxy's header injection can't supply it. The secret must be in the runtime.
  - Anthropic's servers make the MCP call. A download tool returns a URL or metadata; our runtime then fetches the file.
- **Claude Managed Agents.**
  - The agent declares `mcp_servers` with no auth. A **vault** holds `mcp_oauth` (auto-refreshed) or `static_bearer` credentials keyed by server URL, injected by an Anthropic-side proxy and never visible in the sandbox.
  - `mcp_toolset` defaults to `always_ask` permission. Max 20 credentials per vault.
  - Pricing: tokens plus **session runtime $0.08/hour**.
  - Good fit for Epidemic (static bearer) and Getty (OAuth). For Storyblocks it needs the written OK and a legitimately obtained OAuth token.
  - Vault env-var secrets **cannot** HMAC-sign.
- **Claude Agent SDK / Claude Code.**
  - HTTP MCP servers with headers or OAuth (`/mcp`), plus local stdio servers.
  - In claude.ai-linked cloud sessions, the owner's claude.ai connectors can appear as tools. This session exposes the owner's Notion connector that way [observed]. A Storyblocks connector added in claude.ai would likely appear the same way [inference; verify].
- **Python MCP helpers.** `anthropic.lib.tools.mcp` converts MCP tools for the tool runner when we host the MCP client ourselves [primary].

**Is a lightweight MCP client worth building? Yes, small and gated [inference].**

- It costs about 150 lines on the official `mcp` Python SDK.
- It unlocks Epidemic now, and Getty and Coverr later, without an LLM in the loop for deterministic steps such as "download recording X".
- It future-proofs for vendors that ship MCP before REST (Getty did).
- It must not become a way to reach Claude-only servers.

### 3.4 What would be circumvention (do not do)

1. Copying OAuth access or refresh tokens out of claude.ai, ChatGPT or Claude Desktop config to call `mcp.storyblocks.com` from our code or another client.
2. Registering an OAuth client that impersonates Anthropic or OpenAI: their client ID, redirect URI, or user-agent.
3. Scripting the claude.ai web UI, or a headless browser, to drive Storyblocks downloads. Anthropic's consumer terms also bar automated access to claude.ai outside the API [memory].
4. Using a Storyblocks subscriber login or session cookies against website download endpoints (scraping).
5. Using test API keys or free tiers (Storyblocks test, Epidemic free API, Freesound free API) to source assets for monetised videos.
6. Rotating multiple keys or accounts to beat rate limits (explicitly banned by Freesound and Pexels).
7. Using unofficial mirrors or scrapers (Pexafy, Apify Getty scraper, Elements scrapers).
8. Sharing one Individual-licence login across people or entities.

**Not circumvention [inference]:** our own signing relay holding our own key; proxy header injection; a Claude session acting under the owner's own connector authorisation; a generic MCP client against servers that invite generic clients.

---

## 4. Interim: a Claude-based Storyblocks sourcing agent

### 4.1 Is it within the terms?

- **Yes, for Claude-hosted sessions acting for the subscriber.** This means claude.ai (chat or Project) and very probably Claude Code using the owner's connector. The ToS names Claude as an authorized agent and exempts its automated queries from the anti-automation clause.
- **Conditions:**
  - The plan's licence must cover the studio entity: Business licence, not Individual.
  - Downloads only for clips used in Subscriber Works, with no stockpiling. Stay far below the 500-unused-files breach line.
  - The download count is within entitlements.
  - Channel IDs are added to the Storyblocks account for Content ID.
- **Claude API, Agent SDK or Managed Agents** with our own OAuth: only after Storyblocks confirms (§1.1).

### 4.2 Distinguish from autonomous runtime access

| | Brokered Claude session (interim) | Autonomous runtime (target) |
|---|---|---|
| Channel | Storyblocks MCP via the owner's claude.ai connector | Storyblocks REST API (HMAC) under an API licence |
| Who acts | Claude, on the subscriber's behalf | Our code, as an API client |
| Trigger | Owner or operator starts the session, or a Claude Code scheduled task | Pipeline, per beat |
| Licence | Subscriber licence (Business) | API licence (Standard/Enhanced, MAU-priced) |
| Our runtime touches Storyblocks? | No; it ingests files and manifest | Yes |
| Cost | Subscription plus Claude usage | API contract |

### 4.3 Workflow

1. **Pipeline export.** The pipeline writes `outbox/<video_id>/sourcing_request.json`. It holds, per beat needing contemporary footage:
   - `beat_id`, narration excerpt, `QuerySet` (queries, era, place, shot_type, must_show, role);
   - duration needed, orientation 16:9, min 1080p;
   - exclusions: `is_editorial` not allowed for ads, brands to avoid, already-used asset IDs.
2. **Claude session reads the request.** It runs in a claude.ai Project with instructions and the schema, or in Claude Code with repo access.
   - It batch-searches via MCP (Storyblocks supports batch search).
   - It inspects details and previews.
   - It picks **at most 1 primary + 1 alternate per beat**.
   - It downloads only the primary (alternates are search-only unless the primary fails review).
3. **Download.**
   - Claude Code: download into `inbox/<video_id>/` (the session sandbox must allow the Storyblocks CDN host).
   - claude.ai: the user saves the files, or the files are delivered by the connector's link.
   - In either case, compute sha256.
4. **Handoff.** The session writes `inbox/<video_id>/handoff.jsonl`, one line per downloaded file (below).
5. **Ingest.** `BrokeredSource` ingests:
   - verifies the hash and file probe (ffprobe: resolution, fps, duration);
   - rejects files missing licence fields;
   - offers the candidates to the normal rank and editorial gate, so the human-free gates still apply;
   - writes the ledger.
6. **Unused downloads** are logged in a `storyblocks_unused.csv` counter. Keep the unused ratio low.

**Handoff line (maps to `LedgerEntry`):**

```json
{"provider":"storyblocks","access_route":"mcp:claude.ai-connector","provider_asset_id":"SBV-338712345",
 "source_url":"https://www.storyblocks.com/video/stock/<slug>-SBV-338712345","media_kind":"video",
 "license_type":"stock_subscription","license_detail":"Storyblocks Business License, plan=Small Business, downloaded via MCP",
 "licensee":"<studio legal entity>","account_ref":"<storyblocks account email hash>","terms_url":"https://www.storyblocks.com/license/business-license",
 "license_status":"confirmed","retrieved_at":"2026-12-13T14:05:22Z","file":"SBV-338712345_1080p.mp4",
 "format":"MP4","resolution":"1920x1080","duration_s":14.2,"content_sha256":"<hex>",
 "beat_id":"b07","query":"contactless card payment cafe close-up","has_talent_released":true,"is_editorial":false,
 "agent_session":"<claude session URL or id>","restrictions":[] }
```

- `LedgerEntry` has no `licensee` or `access_route` field. Carry them in `license_detail` or `notes` until a schema bump; adding `licensee` is recommended.

### 4.4 Throughput, cost, failure modes [estimates]

**Throughput:**
- About 30-60 s per beat (batch search, 1-3 detail calls, 1 download).
- So 25-35 clips per video take **about 20-45 min**, mostly unattended in Claude Code. A claude.ai chat needs the operator to confirm downloads.
- Parallel sessions by video are fine; stay within the plan's "commonsense limits".

**Cost:**
- **API pricing:**
  - about 20-40k input tokens (tool results, often cached) and 2-4k output tokens per clip;
  - Claude Opus 5.5 ($4/$20 per MTok): about $0.12-0.25 per clip;
  - Claude Sonnet 5.5 ($2/$10): about half that;
  - so **about $3-8 per 30-clip video** on Opus, or $2-4 on Sonnet.
- **Managed Agents** adds $0.08 per session-hour.
- **claude.ai or Claude Code on a paid Claude plan:** flat, subject to usage limits [memory].
- **Storyblocks downloads:** $0 incremental within the subscription.

**Failure modes and mitigations:**

| Failure | Mitigation |
|---|---|
| OAuth expiry or connector disconnect | Owner reconnects; the session reports a clear "re-auth needed" |
| Download URL expiry (about 30 min) | Fetch immediately |
| MCP beta changes (tool names or count) | Read `tools/list` at session start |
| The model picks wrong-entity or anachronistic clips | Our rank and editorial gates re-check |
| Missing licence fields | Ingest rejects |
| Duplicate downloads | Pass previously used IDs in the request |
| Sandbox can't reach the CDN host | Allowlist it |
| Account limits triggered by volume | Throttle; one download per used shot |
| Plan lapse | Ingest checks a "subscription active" flag in config; already-published videos stay licensed per licence terms [verify] |

---

## 5. Further providers with programmatic access

Key: **H** = auth in a header (proxy-injectable); **Q** = query parameter only (relay or runtime secret); **S** = signed request or OAuth client secret (runtime or relay); **U** = per-user OAuth.

### 5.1 Contemporary stock: footage, photos

| Provider | Route | Auth | Licence fit (monetised, multi-channel YouTube) | Price model | Contemporary quality | Verdict |
|---|---|---|---|---|---|---|
| **Storyblocks** | MCP (Claude/ChatGPT) or API (contract) | API: S (HMAC query) | Business licence covers the entity; API Standard licence covers web/social/paid ads | Sub about $40-60/mo; API quote (libraries × MAU, flat) | High; human-made 4K | **Core** (§1, §4) |
| **Getty Images / iStock API** | REST + official MCP | `Api-Key` header **H** + OAuth client-credentials token (key + secret) **S**; downloads limited to "content in the customer's agreement" [primary snippet] | Creative RF fine; editorial for news-style documentary [memory] | Agreement/quote; production keys via account rep (sandbox may be self-serve) | Best for real events, people, brands | **Phase 2 quote**; MCP for video |
| **Shutterstock API** | REST; MCP search-only | OAuth Bearer **H** (token from consumer key/secret) | "Platform licence"; video needs paid API plan (free test plan: 0 videos) [primary snippet: code.shutterstock.com/api/pricing] | Self-serve tiers still listed alongside "contact sales"; consumer plans don't work in the API | High | Manual per-clip buy now; API only at scale |
| **Adobe Stock API** | REST | `x-api-key` + `x-product` **H** + user Bearer from **U** auth-code flow. **Server-to-server OAuth only for Enterprise "pool of credits" customers** [primary snippet: developer.adobe.com, Adobe staff reply]. Premium content generally not in API | Standard licence OK for online video [memory]; ML use banned (Jan 2026 PST) | Credits/plans; video about $22-24 on plans | High | Per-clip gap-filler; a personal account can license via U flow, but the refresh token must be stored as a secret |
| **Pond5** | Partner API only (resellers and distribution partners; terms customised) [primary snippet: pond5.com/api] | n/a | RF perpetual | Per clip; Reuters collection | High (news archive) | Manual per-clip |
| **Coverr** | REST + MCP | H | Commercial OK (2026 licence); Pro no attribution | Pro about $11/mo annual | Medium (lifestyle/office) | **Add** (Lane A) |
| **Pexels** | REST | H | Pexels licence OK; API ToS bars ML | Free; **new keys paused** | Good | Use if a key exists |
| **Pixabay** | REST | Q | Content licence OK; no mass downloads; 24 h cache | Free | Good | Via relay |
| **Artgrid / Artlist, Motion Array** | Manual only (Artlist MCP = generation) | — | Pro: 3 channels/platform | $15-40/mo | Very high (cinematic) | Manual hero shots only |
| **Envato Elements** | **No public API on any plan incl. Enterprise** [primary snippet help centre]; Market API ≠ Elements; MCP search-only | — | Per-project registration | $16.50+/mo | Good | Manual only |
| **Filmsupply** | Manual | — | Rights-managed per project | From about $219/clip [secondary] | Premium | Rare heroes |
| **Dissolve** | Manual (API delivery claim unverified) | — | Check tier | Per clip | Good | Low |
| **Videvo** | No current API info found | — | Mixed per-clip licences | Free/Pro | Medium | Skip |
| **Mixkit** | No API | — | Free licence; some "restricted" | Free | Medium | Manual occasional |
| **Canva** | Connect API manipulates designs; no raw-stock licensing for export [memory] | U | Canva content licence restricts standalone reuse of stock outside designs [memory] | Pro/Teams | Mixed | Skip for pipeline |
| **Wirestock** | Contributor platform (selling and data licensing), not a buyer library | — | — | — | — | Not applicable |
| **Magnific (Freepik) Videos** | REST, H | `x-magnific-api-key` | Separate agreement | Business/Enterprise only since 30 Jun 2026 | Good | Only if cheap quote |

### 5.2 Music, SFX, ambience

| Provider | Route | Auth | Licence fit | Price | Verdict |
|---|---|---|---|---|---|
| **Epidemic Sound** | MCP (own subscription) / Partner API | Bearer key **H** | Safelist channels; Pro 3/platform, Business Plus 10 | $17-100+/mo | **Core** (§2) |
| **Storyblocks audio** | Same as footage; API has YouTube whitelist and dispute endpoints | S | Music is in Content ID: whitelist channel | In sub | Use alongside Epidemic |
| **Soundstripe API** | REST `api.soundstripe.com` | `Authorization: Token <key>` **H**, server-to-server; 25 req/s [primary snippet docs.soundstripe.com] | Partner licensing negotiated; top web plan "includes API access" with custom terms [secondary] | Quote | Backup if Epidemic fails |
| **Musicbed, Artlist music, Uppbeat** | No API (Artlist enterprise music API by quote) | — | Musicbed: monetised needs higher tier; Uppbeat: new licence from 2 Sep 2026 | $7-50/mo | Manual only |
| **Jamendo API** | REST | `client_id` **Q** | **API free only for non-commercial use; ad revenue counts as commercial; quote via licensing@jamendo.com** (terms dated 2013) [primary snippet devportal] | Quote | Skip unless licensed |
| **Free Music Archive** | No usable API [memory: API closed] | — | Per-track CC; many NC | Free | Skip |
| **Freesound API** | REST | Token: `Authorization: Token <key>` **H** or `token=` Q. **Original-file download is "OAuth2 required"** (U); token gives previews only [primary: MTG/freesound docs] | **"You can use the Freesound API for free only for non-commercial purposes"**; commercial use needs contact. Per-sound CC0/BY only [primary] | Commercial: quote | **Correction**: needs a commercial API arrangement before pipeline use; CC0 previews are not the originals |
| **BBC Sound Effects** | Manual | — | RemArc non-commercial | — | Excluded (commercial via Pro Sound Effects) |
| **ElevenLabs SFX/Music, Stable Audio** | REST, H | key header | Paid tiers commercial | Usage | Fill-ins (see yesterday's file) |

### 5.3 Archives, public domain and government

| Source | Route | Auth | Licence fit | Contemporary? | Verdict |
|---|---|---|---|---|---|
| **NARA Catalog API v2** | REST `catalog.archives.gov/api/v2` | **`x-api-key` header H**; key by email to Catalog_API@nara.gov (read-only default) [primary snippet archives.gov] | Most federal records public domain; check per item for donated material | Historic; some recent agency video | **Add** (Lane A) |
| **Library of Congress** | REST (exists: `loc.py`) | none | Rights advisory per item (lead) | Historic | Keep |
| **NASA images/video** | REST (exists) | none | PD with guidelines (no endorsement; logo rules) | Yes (space) | Keep |
| **NOAA / USGS / DVIDS (US military)** | NOAA Photo Library, DVIDS API (key) [memory] | DVIDS: key Q [memory] | US-government work generally PD; check contractor or third-party credits | **Yes**: contemporary disasters, ships, aircraft, weather | Add DVIDS after verifying the API key method |
| **ESA** | Manual/web | — | Default ESA terms **forbid commercial use without written authorisation**; only items "expressly" marked **CC BY-SA 3.0 IGO** are reusable (credit ESA; share-alike) [primary snippet esa.int] | Yes (space) | Per item, CC-tagged only |
| **Internet Archive / Prelinger** | REST (exists: `archive.py`) | none for read | Prelinger mostly PD/CC0 marks on IA; uploader-set licences are leads [memory] | Historic (1900s-1980s) | Keep |
| **Europeana** | REST Search/Record | **`X-Api-Key` header H (preferred; `wskey` query deprecated)**; account needed since 28 May 2025 [primary snippet] | Per-item rights statements; filter `reusability=open` | Mostly historic | **Add** |
| **DPLA** | REST | `api_key` **Q** officially (header per third-party spec, unverified) | Per-item rights; metadata CC0 | Historic | Add via relay or runtime key (low priority) |
| **Openverse** | REST | Anonymous, or OAuth client-credentials → **Bearer H** (higher limits) [secondary + docs] | Filter `license_type=commercial,modification`; verify at source | Mixed CC photos | **Add** as a CC photo aggregator (confirm per item) |
| **Wikimedia, Smithsonian** | exists | — | — | — | Keep |
| **British Pathé** | Manual licensing (rates "on request"; per-second, 60 s minimum per a directory) [secondary]; YouTube uploads are viewing and embedding only | — | Commercial licence per clip | Historic (to 1976) | Manual for history beats |
| **AP Archive / British Movietone** | Manual (AP Newsroom licensing) | — | Editorial; their YouTube uploads are claimed [memory] | Yes (news) | Per clip by quote |
| **Reuters Connect** | Contract API | — | Editorial | Yes | Use Pond5's Reuters collection per clip |
| **CriticalPast** | Manual per-clip purchase [memory] | — | RF licence per clip | Historic | Occasional |
| **BBC Rewind** | Community/heritage project; not commercially licensable [memory] | — | — | — | Skip |

---

## 6. Recommended stack and phased plan

### 6.1 Shared overhead vs per-video incremental

**Shared monthly overhead:**

| Item | Approx. price | Unlocks | Owner action |
|---|---|---|---|
| **Storyblocks** Small Business, or quoted Business (entity licence) | **about $40-60/mo** (annual; promos seen) | Contemporary 4K footage, music, SFX; MCP downloads via Claude; channel whitelisting | Buy in the entity's name; add channel IDs; connect in claude.ai |
| **Epidemic Sound Pro**; Business Plus once more than 3 channels/platform | **about $17/mo** annual ($40 monthly); BP from $100 | Music, SFX, stems; MCP with header key; safelisting | Buy; safelist channels; create MCP API key (1-year expiry) |
| **Coverr Pro** | about $11/mo annual | Second free-licence footage pool with header-auth REST | Buy; key into proxy secrets |
| Claude plan for brokered sessions (if not API-billed) | existing plan | Interactive or scheduled sourcing | — |
| **Phase total** | **about $70-90/mo** | | |

**Per-video incremental:**

| Item | Approx. per video |
|---|---|
| Claude tokens for brokered sourcing (API-billed) | $2-8 |
| Hero per-clip buys (Adobe credits, Pond5/Reuters, Getty editorial), 0-2 clips | $0-150 |
| Generative audio fill-ins | under $1 |

**Free with keys (no cost):** NARA, Europeana, Openverse, NASA/LOC/IA/Smithsonian/Wikimedia, plus Pexels (existing key only) and Pixabay (relay).

### 6.2 Phases

**Phase 0 (this week, $0).**
- Wire NARA, Europeana and Openverse adapters (header auth).
- Build the `BrokeredSource` ingest and handoff schema.
- Build the `McpSource` skeleton with an allow-list.
- Owner applies for **Storyblocks API test keys**, to build and test the HMAC adapter and signing relay against 5 test downloads per type. Do not publish them.
- Request NARA and Europeana keys.
- Allowlist the needed hosts:
  - api.storyblocks.com and its CDN;
  - www.epidemicsound.com;
  - api.coverr.co;
  - catalog.archives.gov;
  - api.europeana.eu;
  - api.openverse.org;
  - freesound.org (only after commercial terms).

**Phase 1 (development spend, about $70-90/mo).**
1. Storyblocks Business-licence plan.
2. Epidemic Pro.
3. Coverr Pro.

Then:
- Run the brokered Storyblocks agent for every video.
- Use the Epidemic MCP from the runtime (Lane C) or Claude.
- Email Storyblocks the §1.1 question, and ask for an **API quote** at, say, 30 and 100 videos/month.

**Phase 2 (about 30 videos/month or more than 3 channels).**
- Epidemic Business Plus.
- Get a Getty MCP/API quote for editorial video (Managed Agents vault `mcp_oauth`, or Lane C).
- Use an Adobe credit pack for heroes.
- Move Storyblocks to the API (Lane A) if the quote is reasonable or the MCP is confirmed unsuitable for unattended use.

**Phase 3 (100 videos/month).**
- Storyblocks API contract (Enhanced licence if any OTT or TV).
- Epidemic Enterprise.
- Getty agreement.
- Optional Shutterstock API.

---

## 7. Open items to verify

1. **Storyblocks.**
   - Written answer on Claude API / Agent SDK / Managed Agents use of the MCP.
   - Whether the MCP OAuth server supports dynamic client registration.
   - Exact MCP tool list.
   - Whether Small Business covers a multi-channel company.
   - Read the full ToS clause (the "unauthorized MCP servers or agents" wording is unconfirmed).
2. **Storyblocks API.**
   - Confirm the HMAC string-to-sign and the 36 h `EXPIRES` limit on documentation.storyblocks.com.
   - Rate limits.
   - Licensing status of test-key downloads.
   - The API licence's AI/ML clause.
   - Quote at 30 and 100 videos/month.
3. **Epidemic.**
   - MCP tool list (`tools/list`).
   - Whether stems are downloadable via MCP on Pro.
   - Whether non-LLM scripted MCP calls are acceptable.
4. **Claude Code.** Whether claude.ai custom connectors (Storyblocks) appear in cloud Claude Code sessions and scheduled tasks, and which CDN host the sandbox needs for downloads.
5. **Getty.** MCP and API production-access route, and video pricing.
6. **Adobe.** Whether a Teams account can license via the U flow headlessly (refresh token lifetime).
7. **Freesound.** Commercial API terms and price.
8. **DPLA.** Header auth.
9. **DVIDS.** API key method.
10. **ESA.** Per-clip CC tagging on videos.
11. **Uppbeat.** New licence text.
12. **Pexels.** Key issuance status.
