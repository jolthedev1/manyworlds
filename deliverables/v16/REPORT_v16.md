# Studio v1.6 report (2026-12-13)

## Done
1. **Verified data is now part of production, not a side tool.**
   - Research asks for dataset references on numbers.
   - Code confirms or revises each claim against FRED, EDGAR, Wikidata or the World Bank.
   - The fact check fails unsupported spoken numbers.
   - Final QC fails unverified on-screen figures.
   - Packaging only shows verified figures.
2. **Thumbnails as original pictures.** Each concept renders by its own route.
   - See `thumbnail_routes_sheet.jpg` (full size) and `thumbnail_routes_phone.png` (168 px). Four concepts give four different pictures.
   - The critic flags "same photo, different caption" automatically.
   - Automatic cut-outs proved unreliable on dusk or tarmac photos. They are now a gated fallback; a real segmentation model (BiRefNet on the GPU) is needed. This is recorded in Notion as MW-K-021.
3. **Media access.**
   - Research: `docs/research/MEDIA_ACCESS_ARCHITECTURE.md`. Storyblocks and Epidemic sites were blocked from the sandbox, so their findings rest on search extracts and are labelled as such.
   - Built:
     - the Storyblocks API adapter, signing through a relay we own;
     - the brokered-MCP ingest for the interim Claude sourcing agent.
   - Owner actions M1–M7 are in `docs/OWNER_ACTIONS.md`.
4. **LoRA E1 runbook (editorial ink):** `docs/LORA_E1_RUNBOOK.md`. It starts by reusing the existing RunPod setup. **Not run: needs approval.**
5. **Notion:** MW-K-021 added (Needs review) and a dated status snapshot page.

## Not done or blocked
- **Earlier canonical Manyworlds code and the RunPod setup** are not reachable from this cloud session. The `wonder` repo is the separate apparel brand. Reconciliation needs that code on GitHub or a connected computer folder.
- **No purchases, training runs or live vendor calls.** The Storyblocks and Epidemic adapters are untested against the real APIs until keys exist.

## Demo image credit
NASA photo ED06-0202-001 (public domain; NASA insignia on the tail is a trademark, so it needs a crop or review before any real use).
