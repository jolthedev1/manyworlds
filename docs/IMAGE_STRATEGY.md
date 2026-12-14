# Generated images: hosted now, batched GPU later, LoRA only where prompting can't hold a look

The decision as of December 2026, with the numbers behind it. Sources: `docs/research/SELF_HOSTED_MEDIA.md`
(RunPod and fal prices, timings) and the live tests listed at the end.

## What runs today

`STUDIO_IMAGE=openrouter:bytedance-seed/seedream-5-5` with `STUDIO_IMAGE_BUDGET_USD` as a hard cap.

- **Cost:** $0.02 for a 2K (2048×1152) image, measured live.
- **When it's used:** only for beats the editor marks as generated (abstract ideas, reveals, moments no real
  picture shows), and for backdrops under graphics when nothing real fits.
- **Real footage still leads:** this is an authentic-led channel. With image generation unset, those beats
  fall back to real stock, and QC blocks stand-ins.
- **Spend per video:** a 12–20 minute video has about 6–15 generated beats, so roughly $0.15–0.30.
  A $1.00 cap per run is generous.

## Rent a GPU? Not yet. Here is when.

| Route | Per image | Fixed cost | Notes |
|---|---|---|---|
| Seedream 5.5 via OpenRouter (now) | $0.02 | none | best quality tried; nothing to run |
| Qwen-Image-2512 on RunPod serverless, full steps | $0.008–0.014 | about $8/month storage for models, plus $0.03–0.20 per cold start | needs our ComfyUI graph (`providers/comfyui.py`) |
| Same, 4–8-step Lightning LoRA | $0.003–0.005 | same | draft quality; good for thumbnail explorations |

**The arithmetic.** Ten videos × 15 images = 150 images.
- Hosted: $3.
- Self-hosted: about $1.50 of GPU, plus $8 a month of model storage, plus your time.

Self-hosting breaks even at roughly **1,000+ images a month**. That means many channels, or image-led
formats. It does not pay at one authentic-led channel.

**What does justify a GPU earlier** is not price but capability:
- portable **LoRAs** (below)
- ControlNet and depth compositing graphs
- fast drafts for thumbnail exploration

**Your "media timeline for the next 10 videos" idea is the right shape.** Collect every generated-image job
across the queued videos, then run them as one batch on one warm worker. That removes cold starts and idle
time, which are the costs that make serverless expensive at low volume. The path already exists:
- set `STUDIO_IMAGE=comfyui:<endpoint>`
- the asset router writes each video's image jobs before any are run

When volume crosses the line above, the batch runner is about a day of work on top of the existing ComfyUI
provider.

## LoRA: per style, not per channel, and not for Line Item

A LoRA earns its cost when a property's identity depends on a drawn look that has to hold across 30+ images a
video. Examples: a recurring illustrated character, a signature ink style.

**Train one per style** (a look several channels can share). Not per channel: the channel's identity
lives in its brand kit, not its image model.

**Line Item does not need one.** Its identity is:
- real footage
- the paper-and-pen graphics kit (`studio/brand.py`, `renderer/src/kit/Brand.tsx`)
- a one-line prompt suffix for the few generated images

That stays consistent with no training at all.

**The trigger to train:** run the LoRA eval (`studio/lora`, `docs/LORA_EXPERIMENT_PLAN.md`) when a property's
style card says `generated_led`, and the prompt-only consistency score on a 20-image test set fails. A first
style LoRA costs about $1–3 of GPU (Qwen-Image-2512 on an L40S, ai-toolkit).

## Live tests behind these numbers

- 2026-12-14: Seedream 5.5, one 2K image, $0.020.
  Prompt: "rows of grounded airliners in a desert storage yard at dawn" plus the channel's style suffix.
  Usable as a hero image with no retouching.
