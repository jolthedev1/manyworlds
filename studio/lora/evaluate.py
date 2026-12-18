"""Evaluate an adapter before it can be used: does the look hold across subjects it never saw, does
it still follow prompts, does it stay varied, and does it copy its training images?

Protocol:
1. a prompt suite of held-out subjects x settings x compositions (plus a few in-distribution checks),
2. rendered at several LoRA scales (strength sweep), same seeds across scales,
3. scored: style similarity to the property's references (local descriptor; vision judge when
   available), prompt adherence (vision judge only), diversity across outputs, memorisation against
   the training set,
4. the best scale is the strongest look that still follows prompts; pass/fail against thresholds.
"""

from __future__ import annotations

import itertools

import cv2
import numpy as np
from pydantic import BaseModel, Field

from ..schemas.lora import Adapter, AdapterKind, Dataset, EvalPrompt, EvalReport, EvalSample
from ..sourcing.library import dhash_img, hamming_hex
from .features import cos, structure_vector, style_similarity, style_vector


def _read(path: str) -> np.ndarray:
    img = cv2.imread(str(path))
    if img is None:
        raise ValueError(f"unreadable image {path}")
    return img

HELD_OUT_SUBJECTS = ["a lighthouse on a cliff", "two people sharing an umbrella", "a fox in tall grass",
                     "a cargo ship at a crowded port", "a chef plating food", "a bicycle leaning on a wall",
                     "an astronaut in a corridor", "a grandmother knitting", "a city skyline at night",
                     "a mountain village", "a robot arm in a factory", "a stack of old coins"]
EVAL_SETTINGS = ["at dawn", "at night", "in heavy rain", "on a bright afternoon"]
EVAL_COMPOSITIONS = ["wide shot", "close-up", "low angle", "medium shot, subject on the left third"]
SCALES = (0.6, 0.8, 1.0, 1.2)

THRESHOLDS = {"style": 0.6, "adherence": 0.7, "diversity": 0.25, "memorized": 0.05}


def eval_suite(ds: Dataset, n: int = 12, *, character: str | None = None) -> list[EvalPrompt]:
    trained = {i.tags.get("subject", "").lower() for i in ds.items}
    subjects = [s for s in HELD_OUT_SUBJECTS if s.lower() not in trained]
    out = []
    combos = list(itertools.product(subjects, EVAL_SETTINGS, EVAL_COMPOSITIONS))
    step = max(1, len(combos) // n)
    for k, (subj, sett, comp) in enumerate(combos[::step][:n]):
        if ds.kind == AdapterKind.character:
            subj_text = f"{ds.trigger}, {character or 'the character'} next to {subj}"
        elif ds.kind == AdapterKind.motif:
            subj_text = f"{ds.trigger} beside {subj}"
        else:
            subj_text = f"{subj}, {ds.trigger}"
        out.append(EvalPrompt(id=f"e{k:02d}", prompt=f"{subj_text}, {sett}, {comp}", subject=subj, setting=sett,
                              composition=comp, held_out=True))
    return out


class _Judgement(BaseModel):
    prompt_id: str
    shows_prompt: float = Field(ge=0, le=1)
    on_style: float = Field(ge=0, le=1)
    notes: str = ""


class _Judgements(BaseModel):
    items: list[_Judgement]


def style_band(ref_paths: list[str]) -> float:
    """Lowest style similarity a candidate may have to count as 'on style' for this reference set."""
    refs = [style_vector(p) for p in ref_paths]
    sims = style_similarity(refs, refs)
    return round(max(0.35, min(sims) - 0.25), 3)


def score(adapter: Adapter, ds: Dataset, samples: list[tuple[EvalPrompt, float, str]], ref_paths: list[str], *,
          llm=None) -> EvalReport:
    """samples: (prompt, scale, image path). Returns the report with best scale and pass/fail."""
    refs = [style_vector(p) for p in ref_paths]
    train = [(i.dhash, structure_vector(i.path)) for i in ds.usable()]
    imgs = [_read(p) for _, _, p in samples]  # decode each sample once for all three descriptors
    vecs = [style_vector(im) for im in imgs]
    sims = style_similarity(vecs, refs)
    out: list[EvalSample] = []
    svs = []
    for (ep, sc, p), im, s in zip(samples, imgs, sims, strict=True):
        dh, sv = dhash_img(im), structure_vector(im)
        svs.append(sv)
        mem = any(hamming_hex(dh, d) <= 5 or cos(sv, tv) > 0.97 for d, tv in train)
        out.append(EvalSample(prompt_id=ep.id, scale=sc, path=p, style_score=round(s, 3), memorized=mem))
    if llm is not None:
        by_scale: dict[float, list[int]] = {}
        for k, (_, sc, _) in enumerate(samples):
            by_scale.setdefault(sc, []).append(k)
        for sc, idx in by_scale.items():
            for chunk in (idx[i:i + 6] for i in range(0, len(idx), 6)):
                res = llm.structured(
                    agent="lora.eval", schema=_Judgements, images=list(ref_paths[:2]) + [samples[k][2] for k in chunk],
                    effort="low",
                    system=("You evaluate a style adapter. The first two images are the property's reference look. "
                            "For each further image: does it show what its prompt asks (shows_prompt 0-1) and is it in "
                            "the reference look (on_style 0-1)? Be strict; note artefacts, wrong anatomy, text."),
                    prompt="\n".join(f"Image {j + 3}: prompt_id {samples[k][0].id}: {samples[k][0].prompt}"
                                     for j, k in enumerate(chunk)))
                got = {j.prompt_id: j for j in res.items}
                for k in chunk:
                    j = got.get(samples[k][0].id)
                    if j:
                        out[k].adherence = j.shows_prompt
                        out[k].style_score = round(0.5 * out[k].style_score + 0.5 * j.on_style, 3)
    rep = EvalReport(adapter_id=adapter.ref, samples=out)
    scales = sorted({s.scale for s in out})
    best, best_val = None, -1.0
    per_scale = {}
    for sc in scales:
        ss = [s for s in out if s.scale == sc]
        st = float(np.mean([s.style_score for s in ss]))
        ad = [s.adherence for s in ss if s.adherence is not None]
        adh = float(np.mean(ad)) if ad else None
        struct = [sv for s, sv in zip(out, svs, strict=True) if s.scale == sc]
        div = float(np.mean([1 - cos(a, b) for a, b in itertools.combinations(struct, 2)])) if len(struct) > 1 else 0.0
        mem = float(np.mean([s.memorized for s in ss]))
        per_scale[sc] = (st, adh, div, mem)
        ok_adh = adh is None or adh >= THRESHOLDS["adherence"]
        val = st * (adh if adh is not None else 1.0)
        if ok_adh and div >= THRESHOLDS["diversity"] and mem <= THRESHOLDS["memorized"] and val > best_val:
            best, best_val = sc, val
    if best is None:  # nothing passes everything: report the most balanced scale
        best = max(per_scale, key=lambda s: per_scale[s][0] * (per_scale[s][1] or 1.0))
    st, adh, div, mem = per_scale[best]
    rep.style_consistency, rep.adherence, rep.diversity, rep.memorized_share = round(st, 3), adh, round(div, 3), round(mem, 3)
    rep.best_scale = best
    rep.passed = (st >= THRESHOLDS["style"] and (adh is None or adh >= THRESHOLDS["adherence"])
                  and div >= THRESHOLDS["diversity"] and mem <= THRESHOLDS["memorized"])
    for sc, (a, b, c, d) in per_scale.items():
        rep.notes.append(f"scale {sc}: style {a:.2f}, adherence {'n/a' if b is None else f'{b:.2f}'}, "
                         f"diversity {c:.2f}, memorised {d:.0%}")
    if adh is None:
        rep.notes.append("no vision judge: adherence not measured; a person should look at the eval sheet before promoting")
    return rep
