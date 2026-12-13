# Morning report: v1.5 (2026-12-13)

All tests pass: **220** (172 at the start of this round). Nothing was bought, trained, published or pushed. Live spend this round was about **$0.19**: one OpenRouter smoke call, plus one concept slate and one critic call.

## 1. Canonical codebase: still not visible

GitHub is not connected to Claude. `list_repos` fails with "GitHub account is not connected", and `github.com/jolthedev1/manyworlds` has no commits.

**Fix (yours, about 2 minutes):**
1. Connect GitHub at https://claude.ai/connect-github.
2. Install the Claude GitHub App on the canonical Manyworlds repos (Manyworlds, Creator Studio, HyperFrames).
3. Start a new session with those repos selected.

Until then I kept new work **portable and self-contained**: provider adapters, schemas, pure modules. It can be ported into the canonical spine rather than competing with it. The first job in that session is a side-by-side inventory: keep the stronger version of each capability and delete duplicates only after checking they are equivalent.

## 2. Notion: connected, synced, contributing

- **Access:** the "manyworlds" integration reads and writes the workspace through the proxy-injected key. The token you pasted was saved as a network secret only. Since it appeared in chat, consider rotating it at some point.
- **What's there:**
  - 13 knowledge records, MW-K-001 to 013 (mostly owner directives; one Hypothesis, one Reported)
  - 10 decisions, MW-D-001 to 010
  - 7 databases
- **Built:** `studio/notion_sync.py`, which does the following.
  - **Pull:** one query per database into `knowledge/notion/` (23 records live). The cache refreshes when stale; a failed pull keeps the old cache, so Notion is never a runtime dependency.
  - **Retrieval:** briefs label evidence, e.g. "[owner directive] Visual intent before asset search ...".
  - **Contribution:** searches the Record ID or title before writing; Hypothesis/Reported records enter as "Needs review"; agents cannot write owner directives; writes refuse credential-like text.
- **Contributed:** 7 records, MW-K-014 to 020:
  - thumbnail concept beats styling
  - the title/thumbnail split
  - Test & Compare rules
  - the packaging critic design
  - generic/AI-slop markers
  - the Pexels key pause
  - the Fish sample-rate finding

  All are "Needs review". Mark them Active to put them into agent briefs.

## 3. Model access

- **OpenRouter** is now the default LLM path when no Anthropic key exists. Verified live: structured output plus cost logging, with an $0.00004 test.
- **Anthropic** is still selectable with `STUDIO_LLM_PROVIDER`.
- **Nothing requires direct Anthropic access.** What you give up:
  - server-side web *fetch* (search works via OpenRouter's plugin)
  - thinking round-trips
  - server-side refusal fallback
- **Bug found and fixed while testing.** `strict_schema` had been stripping any field named `title`, `format` or `pattern`. Every live run of the writer, packaging and graphics agents would have failed validation. It's tested now.
- **fal is optional.** `STUDIO_IMAGE=comfyui:<workflow>` runs self-hosted ComfyUI (private server or RunPod serverless).

## 4. ComfyUI on RunPod (full research: `docs/research/SELF_HOSTED_MEDIA.md`)

**Recommendation:** adopt ComfyUI as the media *execution* backend. Manyworlds keeps orchestration, creative judgement and QC. Do it for **capability, not cost**:
- LoRAs that run anywhere
- reference-conditioning graphs
- cutout and compositing chains in one call
- Lightning drafts

At today's volume self-hosting roughly breaks even with fal. It saves 1.2–5× at around 4,000 images a month.

- **Built:**
  - the provider, with direct and RunPod transports
  - a versioned workflow registry with a licence gate (non-commercial checkpoints refused)
  - a Qwen-Image-2512 + LoRA workflow on core nodes only
- **Unverified against a live server:** no GPU is reachable from here.

**Security:** never expose ComfyUI publicly. More than 1,000 hijacked instances were reported in 2026 via a ComfyUI-Manager flaw. Run no Manager and no custom nodes; current core covers SAM 3.1, BiRefNet, Depth Anything 3 and SeedVR2.

**Licence traps** (the workflow licence gate is meant to keep these out of production):
- Qwen-Image-2.1 is research-only.
- Klein 9B and FLUX.2 dev are non-commercial.
- HunyuanVideo 1.5 excludes the EU, UK and South Korea.
- LTX-2 needs a paid licence above $10M revenue.

## 5. LoRA economics

**Why $15 / $64:** the training run was about $1.90. The rest of the money went on what surrounded it:

| Item | Cost |
|---|---|
| 192-image hosted eval grid | $5.76 |
| Second training run | $1.90 |
| 75 paid synthetic images | $2.25 |
| Judge on every image | $0.77 |
| Up-front Kling i2v clips | $1.68 |

The $64 programme then added a separate $20 bake-off and ran the character and video stages by default.

**New plan:** **E1 ≈ $2.89 (cap $5)** in one RunPod L40S session:
- 1 Qwen-2512 run of 1,250 steps, checkpointed every 250 steps, with cached latents and text embeddings
- a Klein-4B challenger trained on the same pod
- 12 prompts × 2 seeds rendered in ComfyUI on the pod, against **Edit-2511 reference conditioning** and **prompt-only**, with baselines kept for reuse
- a blind 24-pair decision by the art director

**Stop rule:** if reference conditioning ties or wins more than 40% of pairs, don't train for that look. E2–E4 (character, i2v check, Wan) run only if a gate calls for them. The full programme is now about $3–9, down from $64.

The base is chosen on **quality for the look**, with licence as a gate:
- Qwen-2512 for illustrated looks
- Z-Image for photoreal
- Wan 2.2 for i2v

## 6. Thumbnails: concept first (research in `docs/research/THUMBNAIL_INTELLIGENCE.md`)

The evidence that changed the design: breakout and flop thumbnails look the same on checklist features (faces in 84% vs 82%). **The concept is what differs.**

**Pipeline** (`studio/thumbnail_concepts.py`):
- thesis and audience proposition
- 6–10 title+thumbnail concepts across 20 archetypes and 9 asset routes (generated, authentic photo, frame from the cut, cutout composite, illustration, chart, map, document, typography)
- a critic with 11 criteria and 3 hard gates, which **can reject the whole slate**, name the missing proposition and escalate the thesis after 2 rounds
- a shortlist of 3 from **different proposition families** for Test & Compare, with the favourite uploaded first (an inconclusive test keeps the first upload)

**Code enforces what a persuasive critic could miss:**
- every promise must be paid off in the cut
- no implied claims the video doesn't support
- no generated likeness of a real person
- the thumbnail text doesn't repeat the title
- **no number unless it's a verified figure**

**Live demo** (`packaging_slate_demo.json`, $0.18): an airline-loyalty thesis produced 8 concepts. The critic favoured "The Airline Is Worth Less Than Its Own Miles", a chart concept. The figure gate then removed a shortlisted concept that put the unsourced "$22B vs $9B" on the thumbnail; that is the same figure v1.3's QC had flagged. Final shortlist: chart / credit-card economy / cutaway "money machine".

## 7. Verified data

The hosts you authorised are now allowed. `studio/verified_data.py`, each source verified live:

| Source | Test fetch |
|---|---|
| FRED | CPI series |
| SEC EDGAR | Apple FY2026 revenue $478.8B from the 10-K filed 2026-11-03 |
| Wikidata | Paris population |
| World Bank | France population 2025 |

**Claim checks:**
- "$400 billion" → contradicted, with a revision.
- An unverifiable claim → REMOVE.
- Charts carry their citation.

**Needs you:** a contact for SEC's User-Agent (`www.sec.gov` returns 403 without one). I didn't use your email.

## 8. Media sourcing and economics (full research: `docs/research/MEDIA_PROVIDERS_2026.md`)

- **Pexels:** new keys paused since October 2026. Not a blocker.
- **Coverr:** monetised YouTube use looks allowed (Pro about $11/mo); get it confirmed in writing.
- **Pixabay:** the key goes only in the URL. Needs a relay, or your OK for a plain env var.
- **Storyblocks:** buy **Small Business** (about $40/mo); Individual doesn't cover a company. The MCP downloads on paid plans.
- **Epidemic Pro:** about $17/mo; its MCP now downloads.
- **Avoid:** Suno and Udio; BBC SFX in monetised video.

**Portfolio economics:**

| Volume | Fixed overhead | Incremental per video |
|---|---|---|
| 8 videos/mo | about $57–70 | $0–6 for occasional hero clips |
| 30 videos/mo | about $230–280, covering 3–10 channels | — |

The $5 target holds on incremental cost. Recommendation: buy nothing until the first video is ready to publish.

## 9. Your decisions (also in `docs/OWNER_ACTIONS.md`, v1.5 block)

1. **Connect GitHub** and select the canonical repos (critical).
2. **Approve E1** (about $2.90, cap $5) and pick the look. Needs a RunPod account with a spend alert.
3. **A contact address** for SEC requests.
4. **Review the 7 Notion records** MW-K-014 to 020.
5. When publishing nears: **Storyblocks Small Business + Epidemic Pro** (about $57/mo).

## Next, without waiting on you

- Wire `verified_data` into the fact-check stage so script figures get checked, revised or removed automatically.
- Feed verified figures into `AudienceProposition`.
- Render the shortlisted concepts through the asset plan.
