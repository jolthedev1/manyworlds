"""LoRA experiment economics: why v1.4 quoted $15 / $64, and the lean plan that replaces it.

`python -m studio.lora.experiment` prints both tables; docs/LORA_EXPERIMENT_PLAN.md quotes them.

v1.4's first stage cost ~8x the training run because the expensive parts were around the run,
not in it: 75 paid synthetic images, two full training runs, a 192-image hosted eval grid at
$0.03 each, a vision judge on every image and four paid i2v clips. The lean plan:

  * dataset from what we already have (property stills, sourced PD/CC0 references); synthetic
    fill only up to ~20 images, generated on the same rented GPU, not per-image API calls
  * ONE training run with checkpoints every 250 steps (750/1,000/1,250 evaluated from one run, so
    "how long to train" needs no second run); latents and text embeddings cached once
  * a fixed 12-prompt x 2-seed held-out pack, rendered on the same pod in ComfyUI from the
    production workflow; the same baseline renders reused by every later comparison
  * the decision is a blind pairwise A/B on 24 pairs by the art director; local embedding
    pre-filters (style similarity, memorisation) are free; the vision judge sees only the pairs
  * i2v survival is checked later, on winning stills only, if and when i2v is in the property
  * the cheap challenger base trains on the same pod while the GPU is already paid for

Costs are pod minutes x hourly rate (research estimates; RunPod prices conflict between sources),
with a hosted (fal) variant for comparison. Nothing here spends money: training still requires
STUDIO_ALLOW_TRAINING=1 and a recorded Approval (studio.lora.train.check_spend).
"""

from __future__ import annotations

from pydantic import BaseModel

from ..art.prompts import _ADAPTER_INFER_USD
from .evaluate import SCALES
from .synthetic import BOOTSTRAP_MODEL
from .train import BASES

# ---- rates (research estimates, docs/research/SELF_HOSTED_MEDIA.md; verify on first run)
GPU_USD_PER_H = {"L40S": 1.09, "L40S-community": 0.79, "H100-PCIe": 2.89, "RTX5090": 1.39}
DOWNLOAD_GB_PER_MIN = 10.0     # ~150-300 MB/s from Hugging Face on a fresh pod
RENDER_S = {"qwen-image-2512": 22.0, "flux-2-klein-4b": 6.0, "z-image": 8.0, "qwen-edit-2511": 24.0}
DISK_USD = 0.07                # 200 GB container disk for ~2.5 h
JUDGE_USD_PER_PAIR = 0.004     # vision judge note per blind pair (the decision is human)
EVAL_PROMPTS, EVAL_SEEDS = 12, 2


class Line(BaseModel):
    item: str
    minutes: float = 0.0
    usd: float


class Plan(BaseModel):
    id: str
    title: str
    question: str
    gate: str
    lines: list[Line]
    cap_usd: float
    when: str = "now"

    @property
    def est_usd(self) -> float:
        return round(sum(line.usd for line in self.lines), 2)

    @property
    def minutes(self) -> float:
        return round(sum(line.minutes for line in self.lines), 1)


def _pod(item: str, minutes: float, gpu: str = "L40S") -> Line:
    return Line(item=item, minutes=round(minutes, 1), usd=round(minutes / 60 * GPU_USD_PER_H[gpu], 2))


def _train_lines(base: str, steps: int, images: int, gpu: str = "L40S", *, download: bool = True) -> list[Line]:
    b = BASES[base]
    out = []
    if download:
        out.append(_pod(f"download {b.id} weights (~{b.download_gb:.0f} GB)", b.download_gb / DOWNLOAD_GB_PER_MIN, gpu))
    out.append(_pod(f"quantise + cache latents and text embeddings ({images} images, once)", 2 + images * 0.1, gpu))
    out.append(_pod(f"train {steps} steps on {b.id} @ ~{b.selfhost_s_per_step}s/step, checkpoints every 250",
                    steps * b.selfhost_s_per_step / 60, gpu))
    out.append(_pod("in-training samples (4 prompts at each checkpoint)", steps / 250 * 4 * RENDER_S.get(base, 15) / 60 * 0.6, gpu))
    return out


def _eval_images(arms: int) -> int:
    return EVAL_PROMPTS * EVAL_SEEDS * arms


def lean() -> list[Plan]:
    """The proposed programme. Only E1 is asked for now; the rest run only if a gate calls for them."""
    gpu = "L40S"
    n_q = _eval_images(4)   # Qwen LoRA @750, @1250, prompt-only baseline, Edit-2511 multi-reference baseline
    n_k = _eval_images(1)   # challenger: best checkpoint only
    e1 = Plan(
        id="E1", title="Style LoRA vs reference conditioning vs prompting, one look, one pod session",
        question="For one property look, does a LoRA beat Qwen-Edit-2511 multi-reference and prompt-only enough "
                 "to be worth owning? Is the cheap base good enough?",
        gate="LoRA wins >= 60% of 24 blind pairs against the better baseline on out-of-domain prompts, with no "
             "memorisation flags. If the reference baseline wins or ties > 40%, standardise on reference conditioning "
             "and train nothing more for this look.",
        lines=[_pod("pod boot + ai-toolkit template", 5, gpu),
               Line(item="dataset: ~20 images from existing property stills + PD/CC0 references; synthetic fill "
                         "(<= 8 images) generated on the pod with Qwen-Edit-2511, captions by local VLM", usd=0.0),
               _pod("synthetic fill: 8 edits on the pod", 8 * RENDER_S["qwen-edit-2511"] / 60, gpu),
               *_train_lines("qwen-image-2512", 1250, 20, gpu),
               *_train_lines("flux-2-klein-4b", 1250, 20, gpu),
               _pod("ComfyUI on the pod (localhost) + fp8 inference files (Qwen-2512, Edit-2511, Klein-4B)", 8, gpu),
               _pod(f"eval renders: {n_q} Qwen images (4 arms x 12 prompts x 2 seeds), reused later as baselines",
                    n_q * RENDER_S["qwen-image-2512"] / 60, gpu),
               _pod(f"eval renders: {n_k} Klein-4B images (best checkpoint)", n_k * RENDER_S["flux-2-klein-4b"] / 60, gpu),
               _pod("upload LoRAs + grids, idle buffer, terminate (not stop) the pod", 15, gpu),
               Line(item="container disk 200 GB x ~2.5 h", usd=DISK_USD),
               Line(item="local embedding pre-filters (style similarity, memorisation): CPU, free", usd=0.0),
               Line(item=f"vision-judge notes on 24 blind pairs (decision is the art director's)",
                    usd=round(24 * JUDGE_USD_PER_PAIR, 2))],
        cap_usd=5.0)
    e2 = Plan(
        id="E2", title="Character LoRA (only if a property needs a recurring character)",
        question="Does Edit-2511 multi-reference already hold the character? Train only if it doesn't.",
        gate="run only if reference conditioning holds identity in < 80% of 24 judged frames; reuse E1's pack",
        lines=[_pod("pod boot", 5, gpu), *_train_lines("qwen-image-2512", 1200, 15, gpu),
               _pod("eval: 24 character renders + 24 stacked with the E1 style", 48 * RENDER_S["qwen-image-2512"] / 60, gpu),
               _pod("idle buffer", 10, gpu)],
        cap_usd=4.0, when="if needed")
    e3 = Plan(
        id="E3", title="i2v survival check of the winning look",
        question="Does the style survive image-to-video, or does it smear?",
        gate="train a Wan 2.2 image LoRA only if > 25% of clips lose the look",
        lines=[Line(item="4 clips via fal Wan 2.2 turbo at ~$0.10 (or self-hosted 4-step on a warm H100 ~$0.08)",
                    usd=0.40)],
        cap_usd=1.0, when="when the property uses i2v")
    e4 = Plan(
        id="E4", title="Wan 2.2 image-mode style LoRA (stabilises i2v)",
        question="Does a Wan LoRA trained on stills (num_frames 1) keep the look through motion?",
        gate="run only if E3 fails",
        lines=[_pod("pod boot", 5, "H100-PCIe"), *_train_lines("wan-2.2", 1250, 20, "H100-PCIe"),
               Line(item="4 LoRA i2v clips", usd=0.40)],
        cap_usd=6.0, when="only if E3 fails")
    return [e1, e2, e3, e4]


def hosted_e1() -> Plan:
    """The same E1 questions on fal only, for comparison (no GPU rental, per-image eval pricing)."""
    n = _eval_images(4) + _eval_images(1)
    q = BASES["qwen-image-2512"]
    return Plan(id="E1-hosted", title="E1 on hosted APIs only", question="same", gate="same", cap_usd=6.0, lines=[
        Line(item="8 synthetic fill edits on fal Qwen-Edit-2511", usd=round(8 * BOOTSTRAP_MODEL.est_usd, 2)),
        Line(item="train 1250 steps on fal qwen-2512 trainer v2", usd=round(q.usd_per_1k_steps * 1.25, 2)),
        Line(item=f"eval renders: {n} images at ~${_ADAPTER_INFER_USD['qwen-image-2512']}/image",
             usd=round(n * _ADAPTER_INFER_USD["qwen-image-2512"], 2)),
        Line(item="no challenger (Klein-4B has no hosted trainer we've verified)", usd=0.0),
        Line(item="vision-judge notes on 24 pairs", usd=round(24 * JUDGE_USD_PER_PAIR, 2))])


# ---- the rejected v1.4 S1, reproduced for the explanation (inputs exactly as quoted then)

def v14_s1() -> Plan:
    n_eval = 12 * len(SCALES) * 2 * 2   # prompts x 4 scales x 2 seeds x 2 runs = 192
    return Plan(id="v1.4-S1", title="v1.4 stage 1 (rejected)", question="", gate="", cap_usd=25, lines=[
        Line(item="75 synthetic candidates on fal Qwen-Edit-2511 at $0.03 (to keep ~34 after QC)", usd=2.25),
        Line(item="captions for ~34 kept images", usd=0.20),
        Line(item="2 training runs x 2,000 steps on fal ($0.95/1k)", usd=3.80),
        Line(item=f"eval grid: {n_eval} images (12 prompts x 4 scales x 2 seeds x 2 runs) at $0.03 hosted", usd=5.76),
        Line(item=f"vision judge on all {n_eval} images", usd=0.77),
        Line(item="24 reference-edit baseline images", usd=0.96),
        Line(item="4 i2v clips (Kling) at $0.42", usd=1.68)])


V14_PROGRAMME = {"S1": 15.42, "S2": 18.27, "S3": 20.27, "S4": 10.00}
SAVINGS = [
    ("eval grid 192 hosted images -> 120 renders on the pod already paid for", "-$5.76, +~$0.75 of pod time"),
    ("judge every image -> local pre-filters + judge notes on 24 pairs", "-$0.67"),
    ("2 runs x 2,000 steps -> 1 run x 1,250 with checkpoints", "-$3.80 hosted, +~$0.85 pod time"),
    ("75 paid synthetic -> existing stills + <= 8 edits on the pod", "-$2.45, +~$0.06"),
    ("4 Kling i2v clips up front -> 4 turbo clips later, only if the property uses i2v", "-$1.68 now"),
    ("S3 separate Klein bake-off ($20) -> challenger trained in the same pod session", "-$20, +~$0.40"),
    ("S2 character + S4 video run by default -> only when a gate calls for them", "-$28 unless needed"),
]


def table(plans: list[Plan]) -> str:
    rows = ["| Step | Question | When | Estimate | Cap | Gate |", "|---|---|---|---|---|---|"]
    for p in plans:
        rows.append(f"| {p.id}: {p.title} | {p.question} | {p.when} | ${p.est_usd:.2f} | ${p.cap_usd:.0f} | {p.gate} |")
    return "\n".join(rows)


def detail(p: Plan) -> str:
    head = f"**{p.id}: {p.title}** (estimate ${p.est_usd:.2f}" + (f", ~{p.minutes:.0f} GPU-min" if p.minutes else "") + \
           f", cap ${p.cap_usd:.0f})\n"
    return head + "\n".join(f"- {line.item}: ${line.usd:.2f}" + (f" ({line.minutes:.0f} min)" if line.minutes else "")
                            for line in p.lines)


if __name__ == "__main__":
    print("## Why v1.4 said $15 (stage 1) and $64 (programme)\n")
    print(detail(v14_s1()), "\n")
    print("Programme: " + ", ".join(f"{k} ${v:.2f}" for k, v in V14_PROGRAMME.items())
          + f" = ${sum(V14_PROGRAMME.values()):.2f}\n")
    print("## Lean programme\n")
    print(table(lean()), "\n")
    for p in lean():
        print(detail(p), "\n")
    print(detail(hosted_e1()), "\n")
    print("## Where the money went\n")
    print("\n".join(f"- {a}: {b}" for a, b in SAVINGS))
