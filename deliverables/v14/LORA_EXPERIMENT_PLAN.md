# LoRA experiment plan: for approval

**Status: nothing has been spent.** Paid training is blocked in code until `STUDIO_ALLOW_TRAINING=1` is set *and* a recorded `Approval` covers the estimate (`studio/lora/train.py: check_spend`).

The numbers below come from `python -m studio.lora.experiment`, which prices each stage from the same base-model table the trainer uses. Prices are research figures from December 2026 search extracts; fal's pages could not be fetched directly. The first keyed call confirms them, and the caps leave room for a 50% miss.

## What I'm asking you to approve

| Stage | What it answers | Estimate | Cap asked | Gate to continue |
|---|---|---|---|---|
| S1: Style LoRA on Qwen-Image-2512 (one property look) | Does a ~$2 adapter hold the look across held-out subjects better and cheaper than reference edits? | $15.42 | $25 | style >= 0.6, adherence >= 0.7, memorised <= 5%, and the art director prefers it in >= 65% of side-by-sides against the reference-edit baseline |
| S2: Character LoRA + stacking with the S1 style | Does a recurring character stay on-model across poses and settings when stacked with the style? | $18.27 | $25 | identity held in >= 80% of judged frames at the chosen scale pair; style score does not drop > 0.05 |
| S3: Bake-off: same style dataset on FLUX 3 Klein | Is Klein's cheaper inference worth its revenue-capped licence and pricier training for this look? | $20.27 | $30 | Klein wins on quality or matches it; only then consider it the volume tier |
| S4: Wan 2.2 motion/style LoRA for i2v | When stills hold the look but i2v smears it, does a video LoRA fix it at acceptable cost? | $10.00 | $15 | run only if S1/S2 i2v checks show style loss in more than a quarter of clips |
| **All four** | | **$63.96** | **$95** | |

**Recommendation:** approve **S1 now (cap $25)**. Approve S2–S4 later, as S1's results warrant. Each stage stops at its gate, so a weak idea costs about $15, not $64.

The research's fuller protocol is about $60–90 for one base and about $130–180 for a bake-off. It renders around 1,140 eval images per pair of LoRAs. This plan uses a leaner eval: 12 held-out prompts × 4 scales × 2 seeds × 2 runs. That is enough to choose a scale and catch memorisation. If S1 looks promising but borderline, a larger eval is the first thing I'd add.

## Why a LoRA, and why this base

- **When it's worth it.** `studio/art/consistency.py: plan_consistency` makes the decision per property. A LoRA is planned only when at least one of these holds:
  - volume passes break-even against reference edits;
  - there are two or more recurring characters;
  - reference-conditioned trials drift (more than 25% judged off-look).

  Photographic looks with no characters never get a LoRA: the recipe plus our grade/grain pass already holds them. Below those thresholds, reference conditioning or a prompt recipe is cheaper and good enough.
- **Qwen-Image-2512 as the default.** It is Apache-2.0, so the trained adapter is a portable asset we own and can self-host with no revenue cap. Training costs about $1.90 per 2,000 steps, the cheapest trainer found, and the model handles illustration and in-image text well.
- **The alternatives.**
  - FLUX 3 Klein has cheaper inference (~$0.012/image), but its licence is free only under $5M revenue (secondary sources).
  - FLUX.2 [dev] LoRAs are commercially usable only on fal or under BFL's $999/month licence. The code allows them only as `hosted_only` adapters.
- **Training data rights are enforced at ingest** (`studio/lora/dataset.py`):
  - stock is refused;
  - CC BY needs a decision from you;
  - commissioned art needs a recorded training grant;
  - Recraft outputs are refused, because its terms forbid training on them;
  - other closed generators (Seedream, Nano Banana, GPT Image, Midjourney) need a recorded review.
  
  Synthetic bootstrap uses Qwen-Image-Edit-2511 (Apache-2.0), so its outputs are cleanly trainable.

## What S1 needs from you

1. **A fal API key** (owner action list, item 1). Without it nothing here runs.
2. **Which property look to train.** My proposal is `editorial-ink`, the library's most distinctive illustrated card. It is also the card that currently relies on Recraft `style_id`, which we can't use for training data.
3. **3–10 seed images that define the look.** Any of these works:
   - your own art direction picks;
   - a commission with a training grant in the contract;
   - a first round of Qwen-Image generations that you approve as the look.

   I will not train on images whose provenance isn't recorded.
4. **The approval line**, recorded as `Approval(approved_by="owner", max_usd=25, scope="S1 editorial-ink style LoRA", date=...)`, plus `STUDIO_ALLOW_TRAINING=1` for the run.

## How S1 runs (all of it is built and tested; only the paid calls are unrun)

```
seed refs ─▶ synthetic.bootstrap_plan (75 varied edits, refs rotated, Apache generator)
          ─▶ art-director approval + evaluate.style_band (reject off-look)
          ─▶ dataset.ingest (rights, size, sharpness, near-duplicate checks) ─▶ dataset.curate (30 most varied)
          ─▶ captions.caption_dataset (content-only captions, trigger at the end; style words scrubbed)
          ─▶ train.plan_training ─▶ train.package_dataset ─▶ train.submit (approval-gated)
          ─▶ evaluate.eval_suite (held-out subjects × settings × compositions) ─▶ evaluate.score at 0.6/0.8/1.0/1.2
          ─▶ registry.add (candidate) ─▶ registry.promote (only with weights + passed eval; old version retired)
          ─▶ production: bulk stills for that style use the adapter automatically (assets.py records adapter@vN
             on every image's generation params); heroes stay on the card's hero model unless you opt in.
```

Rollback takes one call (`Registry.rollback`), and every still records the adapter version that made it.

## What I learn either way

- **S1 passes.** We get a per-image cost of about $0.03 with a held look. That is roughly the same price as reference edits, but with steadier style across hundreds of images and no reference upload per call. We also get a reusable property asset.
- **S1 fails the gate.** We keep reference conditioning for that look and have spent about $15. The eval also tells us which axis failed (style, adherence or memorisation), which says whether more data or a different base would help.
