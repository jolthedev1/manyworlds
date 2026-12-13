# LoRA experiment plan (v1.5, replaces the rejected v1.4 plan)

**Status:** proposal. Nothing runs without your approval: training is gated by
`STUDIO_ALLOW_TRAINING=1` and a recorded `Approval` with a dollar cap (`studio/lora/train.py`).
Figures come from `python -m studio.lora.experiment`. Rates are research estimates from
`docs/research/SELF_HOSTED_MEDIA.md`. RunPod prices conflict between sources, so the first run will
calibrate them.

**Ask:** approval for **E1 only, about $2.90 estimated, $5 cap**, on a self-hosted RunPod pod (an owner
action: a RunPod account with a spend alert). E2–E4 are not requested. Each one runs only if a gate below
calls for it, and each would come back to you with its own cap.

## Why the training run costs ~$2 but v1.4 said $15 and $64

The training run was never the expensive part. The cost came from what surrounded it: 75 paid synthetic
images, a second full run, a 192-image *hosted* eval grid at $0.03 each, a vision judge on every image,
and four Kling clips up front. The $64 programme then added a separate $20 Klein bake-off and ran the
character and video stages by default.

## Base model: chosen on quality, with licence as a gate

`train.select_base(look, kind)` ranks the commercially usable bases on reported quality for the look,
then on cost:

- **Illustrated looks** (ink, paper-cutout, isometric, flat): first choice Qwen-Image-2512, widest style
  range. Cheap challenger FLUX.2 Klein 4B.
- **Photoreal:** Z-Image.
- **i2v:** Wan 2.2.

Qwen-Image-2.1 is excluded (research licence). Klein 9B and FLUX.2 dev are non-commercial unless run on a
licensed host. Quality scores come from practitioner reports. E1's blind eval exists to confirm or overturn
them for our looks.

## Why v1.4 said $15 (stage 1) and $64 (programme)

**v1.4-S1: v1.4 stage 1 (rejected)** (estimate $15.42, cap $25)
- 75 synthetic candidates on fal Qwen-Edit-2511 at $0.03 (to keep ~34 after QC): $2.25
- captions for ~34 kept images: $0.20
- 2 training runs x 2,000 steps on fal ($0.95/1k): $3.80
- eval grid: 192 images (12 prompts x 4 scales x 2 seeds x 2 runs) at $0.03 hosted: $5.76
- vision judge on all 192 images: $0.77
- 24 reference-edit baseline images: $0.96
- 4 i2v clips (Kling) at $0.42: $1.68 

Programme: S1 $15.42, S2 $18.27, S3 $20.27, S4 $10.00 = $63.96

## Lean programme

| Step | Question | When | Estimate | Cap | Gate |
|---|---|---|---|---|---|
| E1: Style LoRA vs reference conditioning vs prompting, one look, one pod session | For one property look, does a LoRA beat Qwen-Edit-2511 multi-reference and prompt-only enough to be worth owning? Is the cheap base good enough? | now | $2.89 | $5 | LoRA wins >= 60% of 24 blind pairs against the better baseline on out-of-domain prompts, with no memorisation flags. If the reference baseline wins or ties > 40%, standardise on reference conditioning and train nothing more for this look. |
| E2: Character LoRA (only if a property needs a recurring character) | Does Edit-2511 multi-reference already hold the character? Train only if it doesn't. | if needed | $1.64 | $4 | run only if reference conditioning holds identity in < 80% of 24 judged frames; reuse E1's pack |
| E3: i2v survival check of the winning look | Does the style survive image-to-video, or does it smear? | when the property uses i2v | $0.40 | $1 | train a Wan 2.2 image LoRA only if > 25% of clips lose the look |
| E4: Wan 2.2 image-mode style LoRA (stabilises i2v) | Does a Wan LoRA trained on stills (num_frames 1) keep the look through motion? | only if E3 fails | $3.79 | $6 | run only if E3 fails | 

**E1: Style LoRA vs reference conditioning vs prompting, one look, one pod session** (estimate $2.89, ~150 GPU-min, cap $5)
- pod boot + ai-toolkit template: $0.09 (5 min)
- dataset: ~20 images from existing property stills + PD/CC0 references; synthetic fill (<= 8 images) generated on the pod with Qwen-Edit-2511, captions by local VLM: $0.00
- synthetic fill: 8 edits on the pod: $0.06 (3 min)
- download qwen-image-2512 weights (~58 GB): $0.11 (6 min)
- quantise + cache latents and text embeddings (20 images, once): $0.07 (4 min)
- train 1250 steps on qwen-image-2512 @ ~2.2s/step, checkpoints every 250: $0.83 (46 min)
- in-training samples (4 prompts at each checkpoint): $0.08 (4 min)
- download flux-2-klein-4b weights (~16 GB): $0.03 (2 min)
- quantise + cache latents and text embeddings (20 images, once): $0.07 (4 min)
- train 1250 steps on flux-2-klein-4b @ ~0.7s/step, checkpoints every 250: $0.26 (15 min)
- in-training samples (4 prompts at each checkpoint): $0.02 (1 min)
- ComfyUI on the pod (localhost) + fp8 inference files (Qwen-2512, Edit-2511, Klein-4B): $0.15 (8 min)
- eval renders: 96 Qwen images (4 arms x 12 prompts x 2 seeds), reused later as baselines: $0.64 (35 min)
- eval renders: 24 Klein-4B images (best checkpoint): $0.04 (2 min)
- upload LoRAs + grids, idle buffer, terminate (not stop) the pod: $0.27 (15 min)
- container disk 200 GB x ~2.5 h: $0.07
- local embedding pre-filters (style similarity, memorisation): CPU, free: $0.00
- vision-judge notes on 24 blind pairs (decision is the art director's): $0.10 

**E2: Character LoRA (only if a property needs a recurring character)** (estimate $1.64, ~90 GPU-min, cap $4)
- pod boot: $0.09 (5 min)
- download qwen-image-2512 weights (~58 GB): $0.11 (6 min)
- quantise + cache latents and text embeddings (15 images, once): $0.06 (4 min)
- train 1200 steps on qwen-image-2512 @ ~2.2s/step, checkpoints every 250: $0.80 (44 min)
- in-training samples (4 prompts at each checkpoint): $0.08 (4 min)
- eval: 24 character renders + 24 stacked with the E1 style: $0.32 (18 min)
- idle buffer: $0.18 (10 min) 

**E3: i2v survival check of the winning look** (estimate $0.40, cap $1)
- 4 clips via fal Wan 2.2 turbo at ~$0.10 (or self-hosted 4-step on a warm H100 ~$0.08): $0.40 

**E4: Wan 2.2 image-mode style LoRA (stabilises i2v)** (estimate $3.79, ~71 GPU-min, cap $6)
- pod boot: $0.24 (5 min)
- download wan-2.2 weights (~65 GB): $0.31 (6 min)
- quantise + cache latents and text embeddings (20 images, once): $0.19 (4 min)
- train 1250 steps on wan-2.2 @ ~2.5s/step, checkpoints every 250: $2.51 (52 min)
- in-training samples (4 prompts at each checkpoint): $0.14 (3 min)
- 4 LoRA i2v clips: $0.40 

**E1-hosted: E1 on hosted APIs only** (estimate $5.13, cap $6)
- 8 synthetic fill edits on fal Qwen-Edit-2511: $0.24
- train 1250 steps on fal qwen-2512 trainer v2: $1.19
- eval renders: 120 images at ~$0.03/image: $3.60
- no challenger (Klein-4B has no hosted trainer we've verified): $0.00
- vision-judge notes on 24 pairs: $0.10 

## Where the money went

- eval grid 192 hosted images -> 120 renders on the pod already paid for: -$5.76, +~$0.75 of pod time
- judge every image -> local pre-filters + judge notes on 24 pairs: -$0.67
- 2 runs x 2,000 steps -> 1 run x 1,250 with checkpoints: -$3.80 hosted, +~$0.85 pod time
- 75 paid synthetic -> existing stills + <= 8 edits on the pod: -$2.45, +~$0.06
- 4 Kling i2v clips up front -> 4 turbo clips later, only if the property uses i2v: -$1.68 now
- S3 separate Klein bake-off ($20) -> challenger trained in the same pod session: -$20, +~$0.40
- S2 character + S4 video run by default -> only when a gate calls for them: -$28 unless needed

## Protocol notes

- **Fixed held-out pack:** 12 prompts (4 in-domain, 4 out-of-domain, 2 with in-image text,
  2 multi-subject) × 2 seeds. None of the prompts appear in the training captions. The baseline renders
  are kept and reused by every later comparison.
- **Same engine:** eval renders run in ComfyUI from the production workflow, so results carry over to
  production.
- **Decision:** a blind A/B of 24 pairs by the art director. Free local pre-filters catch memorisation
  (nearest neighbour to the training set) and style drift.
- **Guardrails:** terminate the pod rather than stopping it, since a stopped pod's disk keeps billing. No
  network volume unless a second run is planned within two weeks. The Comfy server binds to localhost
  only. No custom nodes. Weights are safetensors only.
- **Dependency:** E1 needs no fal account. The hosted-only variant above ($5.13) remains a fallback.
