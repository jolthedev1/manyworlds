# E1 runbook: editorial-ink style LoRA (prepared, not run)

**Status:** ready to run once the owner approves E1, after the identity exploration in §1a. That needs the $5 cap, `STUDIO_ALLOW_TRAINING=1` and a recorded Approval. **Nothing in this runbook spends money until then.**

The plan and its costs are in `docs/LORA_EXPERIMENT_PLAN.md` (E1: about $2.89 estimated, $5 cap, one L40S pod session of about 2.5 hours). This file covers how to run it.

## 0. Reuse the existing RunPod setup first

The owner has an existing RunPod setup. It is not visible from this session: it is not in GitHub, and the `wonder` repo is a separate apparel brand with no GPU infrastructure. Before creating anything, take an inventory and reuse what exists:

| Existing piece | Reuse it as | Saves |
|---|---|---|
| RunPod account and API key | The same account. The key goes in as a network secret for `api.runpod.ai`, never in env vars or files. | duplicate billing and alerts |
| A network volume with model weights (Qwen-Image, Flux, ComfyUI models) | Mount it on the E1 pod, set `download=False` in `_train_lines`, and point `cache_latents_to_disk` at it | about 20 min of download, about $0.30 |
| A ComfyUI pod template or serverless endpoint | `STUDIO_IMAGE=comfyui:qwen2512-t2i`, with `RunPodComfy` pointed at the existing endpoint id. Add our `workflows/qwen2512-t2i` if it is missing. | a second endpoint |
| An ai-toolkit or kohya template | Train with it. `studio.lora.train.ai_toolkit_config()` emits the config. | template setup |
| Spend alerts | Keep them. Add a $5 alert scoped to E1 if RunPod allows it. | none |

Only what is missing gets created, and each new piece is listed in the run log.

## 1. The look: a starting hypothesis, not a rulebook

The point of E1 is not to prove we can train a LoRA. It is to start building a capability: developing proprietary, channel-specific visual identities that are attractive, distinctive, readable and versatile. Editorial ink is a reasonable first candidate. The features below are **creative hypotheses we are testing**, not design laws. Any of them can be loosened, swapped or dropped if the exploration (§1a) shows the look is better without it.

| # | Hypothesis | What it is meant to buy | What would make us drop or loosen it |
|---|---|---|---|
| H1 | **One pen:** a pressure-varied brush-pen line with one weight family at every scale | a recognisable hand across wide and close shots | the look feels stiff, or varied line weight reads better at thumbnail size |
| H2 | **Hatching for shadow:** form from line and hatch rather than gradients | print character; distinct from generic AI illustration | interiors, machines or night scenes need tone to read; soft washes beat hatching |
| H3 | **One story colour** per frame (brick red `#C2412D` on the subject, slate blue `#3E5C76` for context, ink on paper `#F1E8D6`) | the eye goes where the sentence is | a single accent limits mood across topics; a 2–3 colour palette per story serves better |
| H4 | **Off-register wash**, 3–6 px off the line | reads as print, not digital fill | it looks like an error at phone size, or prompting already does it well enough |
| H5 | **Generous negative space** (around a third of the frame) | somewhere for captions and graphics to land | it makes frames feel empty; composition should vary by beat |

Fixed, because these are rights and ethics rather than taste: **no living artist** (references are public-domain 19th- and early-20th-century pen-and-ink editorial work plus our own frames; no prompt or caption names an artist; no third-party ink LoRA).

## 1a. Before E1: identity exploration (prompting only, no training)

Explore before committing GPU time. Using reference conditioning and prompting (no LoRA), make one small sheet per candidate look:

- **Candidates (4–6):** editorial ink as written; ink with soft washes instead of hatching (H2 off); ink with a per-story 3-colour palette (H3 loosened); cut-paper collage; toy-like clay 3D; a graphic-poster register. Every candidate is our own invention built from public-domain references, not another channel's look.
- **The same 6 test subjects for every candidate:** a machine, a crowd, an interior, a map or diagram object, a single object close-up and a thumbnail-style concept (a visual move from `knowledge/thumbnail_moves.json`).
- **Judged on four questions,** both full-frame and at 168 px:
  - Attractive: would we want to look at it for 15 minutes?
  - Distinctive: would a viewer recognise it without a logo?
  - Readable: does the idea survive phone size?
  - Versatile: does it handle all six subjects and both serious and light topics?
- **Cost:** about 36 images on a cheap model is roughly $0.40–0.70. This is image-generation spend, so it runs only after the owner approves it, under `STUDIO_IMAGE_BUDGET_USD`.
- **Output:** pick the one or two looks worth training. E1 then trains the winner rather than defaulting to editorial ink. Each finding is recorded in Notion as a hypothesis with evidence "Tested (small sample)", never as a proven rule.

The trigger word is `mwink`. Captions describe content only (`studio.lora.captions.scrub` removes style words), so the style is learned rather than memorised from text.

## 2. Dataset: 20 images, rights-clean

| Source | Count | How | Ledger |
|---|---|---|---|
| LOC Prints & Photographs, pre-1929 pen-and-ink editorial illustration and cartoons, "no known restrictions" | 8–10 | `studio.sourcing` LOC connector. A person confirms each rights statement. | public_domain |
| Smithsonian Open Access CC0 drawings | 2–4 | Smithsonian connector (`api.si.edu` key already saved) | cc0 |
| Synthetic fill: 8 PD or CC0 photos restyled on the pod with Qwen-Image-Edit-2511 using the references, then curated by a person | ≤ 8 | `studio.lora.synthetic.bootstrap_plan` | generated |
| **Excluded** | none | Recraft outputs (terms forbid training), stock subscriptions (Storyblocks licence forbids ML training), anything with a living person's likeness | none |

**Curation (`studio.lora.dataset.curate`):** check balance across subjects (objects, places, crowds, interiors, machines). Remove near-duplicates. Drop anything whose style-similarity to the reference centroid falls outside the band.

## 3. Run (one pod session, terminate at the end)

1. Preflight (local, free):
   - `python -m studio.lora.experiment` prints the plans; check the E1 lines and cap.
   - Confirm the Approval record and `STUDIO_ALLOW_TRAINING=1`.
2. Start the pod: L40S 48 GB, on the existing volume if there is one, ai-toolkit plus ComfyUI.
3. Generate the synthetic fill (8 edits). A person approves them before training.
4. Train the Qwen-Image-2512 LoRA (1250 steps, checkpoints at 750 and 1250). Train the Flux-2 Klein-4B challenger on the same pack.
5. Run the eval renders on the pod through ComfyUI on localhost:
   - 12 out-of-domain prompts × 2 seeds;
   - 4 Qwen arms: LoRA@750, LoRA@1250, prompt-only, Edit-2511 multi-reference;
   - plus Klein-4B at its best checkpoint.
6. Upload the LoRAs and grids to our storage (weights stay out of git and Notion), then **terminate** the pod (not stop).
7. Kill switch: if the cost meter reaches $4.50, finish the current step, upload, and terminate.

**Out-of-domain eval prompts** (none of these subjects appear in the training set):
- a container ship stuck in a canal
- a trading floor at the closing bell
- an empty airport gate at night
- a pharmacist counting pills
- a mine shaft headframe
- a city at a power cut
- a satellite over a coastline
- a stack of unpaid invoices
- a wind farm in fog
- a courtroom gallery from behind
- a vending machine in a rail station
- a seed vault door

## 4. Decide

- **Pre-filters** (local, free): `studio.lora.evaluate.score` runs the style band and a memorisation check (structure similarity to any training image).
- **Blind review:** 24 pairs, the LoRA against the better baseline. The vision judge writes notes; **the art director decides**.
- **Gate:** the LoRA wins at least 60% with no memorisation flags, then register it as the property adapter.
  - If the reference baseline wins or ties more than 40%, standardise on reference conditioning and train nothing more for this look.
  - Klein-4B replaces Qwen only if it wins its own pairs and runs at a quarter of the cost.
- **Record:** add the result as an experiment record in Notion (Decisions & learnings), with evidence "Tested", the costs as billed, the grids' location and the limitations.
