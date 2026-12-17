# House illustration style: "Lamplight vector"

Written: 2026-12-17. Card: `styles/lamplight-vector.json` (schema `IllustrationSpec` in `studio/schemas/style.py`). Tests: `tests/test_illustration_style.py`.

## 0. Answer

- **The pick:** one house illustration style, **Lamplight vector**. It is for scenes no photograph can show: a boardroom of lenders at night, an empty gate, a vault of airline miles, a currency press, a chief executive at a lectern.
- **The look:** flat vector shapes with two-step soft shading and small generic figures. Rooms are dark walnut and ink navy, lit by one warm amber lamp, with night windows of scattered lit squares.
- **How it sits on the stage:** the plate's blacks are the stage base colour (`#0E1520`). Its single warm accent is the stage accent (`#D9822B`).
- **Model:** Seedream 5.5 through OpenRouter. It costs $0.020 for a 2K plate, or $0.036 with two style references.
- **Trial cost:** 12 images, **$0.288**, against a cap of $0.60.
- **Consistency:** the style block alone held one look across three very different subjects. Two references, with the same seed, kept three more subjects on-model.
- **No LoRA.** Section 6 explains why.

## 1. The brief

The reference channel (a business-documentary channel the owner admires) cuts between real portraits on a dark stage and an occasional flat-vector reconstruction: a boardroom at night with simple figures, lamplight, dark wood and night windows. That scene does a specific job. It shows a private event without faking a photograph.

We take the job and the mood. **We do not copy their characters or compositions.** Their figures are big-headed and chibi-like; ours are slim, small and generic.

Hard rules, restated in every prompt and checked by tests:
- illustrative only;
- no real person's likeness (real executives appear as mounted photographs, never drawn);
- no logos or brands, and plain unmarked liveries;
- no text in the image (our type is overlaid by the renderer).

## 2. Candidates and method

- **Model and seed.** Every image used `bytedance-seed/seedream-5-5` with seed 4101.
- **Prompt.** The style block, then `Scene: …`, then the rules (no text, no likeness, keep the left third calm), plus an avoid list.
- **Scenes.** The same three test scenes for each candidate: a boardroom of lenders at night, an empty airport gate with parked planes, and a giant vault of glowing airline-mile tokens.

| | Candidate | Style block (abridged) | Result |
|---|---|---|---|
| **A** | **Lamplight flat vector** | flat vector editorial, two-step soft shading, simple rounded figures with minimal features, dark wood and ink navy, warm amber lamplight, night windows, fine grain; palette of ink navy, slate, walnut, cream and one amber | **Picked.** One hand across all three. Every quiet zone was respected (boardroom, vault). The lamp is always the brightest thing. Unbranded white airliners. No text. |
| B | Soft-shaded 2.5D diorama | matte clay and painted-wood model set, featureless round heads, amber lamplight on navy | Consistent and likeness-safe (faceless heads). But the boardroom came out as a **toy on a plinth** with photographic depth of field, which is too cute for finance. Highlights are muddy (99th-percentile L* 73-78), so it fails the night range. It also added a child to the gate. |
| C | Limited-palette screenprint | three inks (navy, cream, amber), halftone shading, misregistration, faceless silhouettes | The most distinctive, but the **least obedient**: it rendered **text into the vault** ("2048:1152 / Bank Vault"; possibly the model echoing the image size). It put a fedora noir figure in the boardroom and filled the "empty" gate with people. An image with text fails a hard rule. |

**Consistency test for A.** I generated three new subjects: a currency press hall, a CEO at a lectern, and two people shaking hands across a desk. Each call used the same seed and passed `A_boardroom` and `A_vault` as references.
- **Result:** all three are clearly the same style: same figures, palette, lamp, walnut and night windows, with the quiet zone kept.
- **One real failure: reference leakage.** The **press hall inherited the vault's set** (its arched door, staircase and shelves of mile tokens). This became a rule in the card:
  - only *default* references (boardroom, gate) go into every call;
  - the vault reference is used only when the scene itself mentions a vault, tokens or coins (`IllustrationSpec.pick_references`, tested).

**Other observed weaknesses of A:**
- Seedream adds noses, brows and glasses to the "minimal" faces. These are acceptable while generic.
- It adds a lone figure to scenes asked to be empty.
- It is a night-only look; a daytime scene would need its own variant.

## 3. Objective check (free)

I ran `look_report` (CIELAB black point, white point, chroma, warmth) on all 12 images.
- **Raw images.** All have crushed blacks (L* 0.4-5.9). That is fine for a dark stage but should be lifted to the stage navy.
- **House range is the wrong test.** The paper `HOUSE_RANGE` wants warm paper (b* +2 to +16). A navy night is cool (b* −8 to +5), so the plates need their own range.
- **New `night` preset** (`studio/treatment.py`):
  - black maps to the stage base `#0E1520`, and shadows lean to the stage lift `#1B2636`;
  - warm-cream highlights;
  - the amber accent is protected;
  - no grain or vignette here, because the renderer's `IllustrationPlate` adds the stage grain, vignette and push.
- **`NIGHT_RANGE`:**

| Measure | Range |
|---|---|
| Black point (L*) | 6-16 |
| White point (L*) | 80-95 |
| Chroma | 6-22 |
| Warmth (b*) | −9 to +8 |

After the grade, all six A plates and all three C plates pass. All three B plates fail on muddy highlights, which matches what I saw.

I skipped the optional vision check. I looked at every image at full size, and the failures (C's text, B's plinth, A's leakage) were unambiguous.

## 4. Cost ledger

| Call | Images | USD each (from `usage.cost`) | Total |
|---|---|---|---|
| A, B, C × boardroom / gate / vault, no refs | 9 | 0.020 | 0.180 |
| A × press / podium / deal, 2 refs each | 3 | 0.036 (0.020 + 2 × 0.008) | 0.108 |
| **Total** | **12** | | **$0.288** |

- **Budget guard.** The run went through `OpenRouterImageProvider` with `STUDIO_IMAGE_BUDGET_USD` set to the remaining cap. Each call is logged with its prompt, seed, refs and cost in the scratch `cost_log.jsonl`.
- **Ledger.** Each image has a `generated` rights-ledger entry (video id `illus-style-trial`) in a scratch `ledger.db`. `library/library.json` was not touched.
- **Expected cost per video:** about 20 plates plus about 30% retakes at $0.036 is roughly $1.

## 5. What the card encodes (`styles/lamplight-vector.json` → `illustration`)

- **`prompt_template`** is `{style}. Scene: {scene}. {rules}`. `style_block` is candidate A verbatim. `rules` holds the hard constraints, with `{quiet_zone}` filled from the image brief (default: left third).
- **`negative`:** text, letters, numbers, words, signage, logos, brand liveries, real people, photorealism, watermark. The brief's avoid list (for example a real company's identity) is merged in.
- **`references`:** four approved plates, downscaled to 1280×720 in `styles/refs/lamplight-vector/`. Each lists what it `shows`.

  | Reference | Used for | Default? |
  |---|---|---|
  | `boardroom-lenders` | figures and interior | yes |
  | `gate-night` | architecture, vehicles, light through glass | yes |
  | `vault-tokens` | vault, token or coin scenes only | no |
  | `podium-spotlight` | lectern or audience scenes only | no |

  `max_references` is 2. The instruction says to use the references "for style only; do not copy their objects, rooms or layout".
- **Seed policy:**
  - every first take uses 4101;
  - retake *n* uses 4101 + *n*;
  - never search seeds for a lucky frame;
  - re-baseline the references when the model version changes.
- **`treatment: night`** with `look_range` = `NIGHT_RANGE`. `treat_illustration(bgr, spec)` grades a plate and returns its QC report. A plate that fails is regenerated, not graded harder.
- **`never`:** scenes asking for a logo, a brand name, or a "portrait/likeness of" someone are refused before any spend.
- **Prompt compiler.** `compile_request` sends this exact recipe whenever the card has an `illustration` block and the model is a reference model (Seedream, Nano Banana, Qwen-Edit). It defaults the seed to the house seed and caps the references at two.

## 6. Would a LoRA add anything over reference images here? Honestly: not now, and maybe never for this style

- **It would fix little that is broken.** The look already held across six subjects. The first three subjects held from the text style block alone, with zero references. The remaining failures are of other kinds:
  - prompt obedience (a figure in an "empty" room, noses on faces);
  - reference leakage, already handled by the default-reference rule.

  A LoRA would remove the leakage outright, because the look lives in the weights rather than in a picture of a vault. It might also lock the figure design more tightly. That is the honest upside.
- **It cannot be attached to this model.** Seedream is closed, so there is no LoRA endpoint for it. A LoRA means moving the style to an open base (Qwen-Image-2512 or FLUX 3 Klein; `LORA_TRAINING.md`).
  - We have not tested how well those bases draw this look. Seedream's own obedience (quiet zones, unbranded aircraft, no text in five of six A frames) would have to be re-earned.
  - The dataset would be Seedream outputs. Check ByteDance's terms on training with outputs before using them, as with the Recraft `no_training` flag.
- **The economics don't work at our volume.** References add $0.016 per plate. A first LoRA costs about $4-10 of compute, or about $60-90 with a proper evaluation (`CONSISTENCY_STRATEGY.md` §3).
  - Break-even is about 3,700-5,600 plates against the reference surcharge.
  - At roughly 20 plates a video, that is hundreds of videos.
  - `plan_consistency` already says the same: train only past about 200 plates a month, or if more than 25% of reference-conditioned plates are rejected as off-look.
- **When to revisit:**
  - the art director rejects more than 25% of reference-conditioned plates as off-look;
  - we want a recurring named character (a character LoRA pays early);
  - we move to an open model for cost or control.

  In each case, train on 25-40 approved plates *we* accepted, not on the trial images.

## 7. Files

- `styles/lamplight-vector.json`: the card.
- `styles/refs/lamplight-vector/*.jpg`: the reference plates.
- `studio/schemas/style.py`: `StyleReferenceImage`, `IllustrationSpec`, and `StyleCard.illustration`.
- `schemas/style_card.schema.json`: regenerated.
- `studio/art/prompts.py`: the compiler path for house illustration.
- `studio/treatment.py`: `NIGHT`, `NIGHT_RANGE` and `treat_illustration`.
- `tests/test_illustration_style.py`: the tests.
- The trial images and contact sheet were made locally and are not committed.
