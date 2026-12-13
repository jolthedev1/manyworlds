"""Synthetic bootstrap: grow a training set from a few approved references.

Most new properties start with 3-10 images that define the look (an artist's commission, our own
art direction rounds). A style-reference model can render the look across many subjects; we
over-generate ~2.5x across a subject x setting x composition matrix, the art director keeps the
on-style ones, curation keeps the varied ones, and that set trains the adapter.

Risks handled here: sameness (the matrix forces variety; references are rotated), drift (rejected
outside a style-similarity band to the references), and rights (the generator is recorded on every
image; only generators whose terms allow training on outputs are proposed).
"""

from __future__ import annotations

import itertools
import random

from pydantic import BaseModel, Field

from ..art.brief import ImageBrief
from ..art.prompts import Request, compile_request
from ..schemas.lora import AdapterKind
from ..schemas.style import ModelChoice, StyleCard

DEFAULT_SUBJECTS = ["a person at work", "a crowded street", "an animal", "a vehicle", "a building interior",
                    "a landscape", "an object close-up", "a group of people talking", "a machine", "food on a table",
                    "a child playing", "an old document on a desk"]
DEFAULT_SETTINGS = ["morning city", "night interior", "open countryside", "industrial site", "office",
                    "market", "coastline", "desert", "snowy town"]
COMPOSITIONS = ["wide establishing shot", "medium shot, subject on the right third", "close-up",
                "high angle looking down", "low angle", "symmetrical frontal view", "over-the-shoulder view",
                "detail with shallow depth"]
CHARACTER_POSES = ["standing, full body, front view", "three-quarter view, waist up", "profile, walking",
                   "sitting, reading", "pointing at something off-frame", "surprised expression, close-up",
                   "back view looking at a horizon", "running", "laughing with arms crossed", "thinking, hand on chin"]

BOOTSTRAP_ROLE = "edit"  # a multi-reference edit model holds the look best from a handful of refs
# Bootstrap with an Apache-licensed edit model so the outputs are cleanly trainable. The style card's
# own edit model (Seedream, Nano Banana, ...) is not used: those terms are unresearched or grey.
BOOTSTRAP_MODEL = ModelChoice(role="edit", endpoint="fal-ai/qwen-image-edit-2511", family="qwen_edit", est_usd=0.03,
                              why="Apache-2.0: outputs may train other models; multi-reference edit")


class BootstrapPlan(BaseModel):
    kind: AdapterKind
    requests: list[Request]
    keep_target: int
    est_usd: float
    notes: list[str] = Field(default_factory=list)


def bootstrap_plan(card: StyleCard, kind: AdapterKind, refs: list[str], *, subjects: list[str] | None = None,
                   settings: list[str] | None = None, character: str | None = None, keep: int = 30,
                   overgen: float = 2.5, seed: int = 7) -> BootstrapPlan:
    if len(refs) < 3:
        raise ValueError("need at least 3 approved reference images to bootstrap a look")
    rng = random.Random(seed)
    n = int(keep * overgen)
    if kind == AdapterKind.character:
        if not character:
            raise ValueError("character bootstrap needs a character description")
        combos = [(f"{character}, {p}", s, c) for p, s, c in
                  itertools.product(CHARACTER_POSES, settings or DEFAULT_SETTINGS, COMPOSITIONS[:3])]
    else:
        combos = list(itertools.product(subjects or DEFAULT_SUBJECTS, settings or DEFAULT_SETTINGS, COMPOSITIONS))
    rng.shuffle(combos)
    # spread: never the same subject twice in a row, cover every subject before repeating
    picked, seen = [], set()
    for subj, sett, comp in combos:
        if len(picked) >= n:
            break
        if subj in seen and len(seen) < len({c[0] for c in combos}):
            continue
        seen.add(subj)
        picked.append((subj, sett, comp))
        if len(seen) == len({c[0] for c in combos}):
            seen = set()
    reqs = []
    for k, (subj, sett, comp) in enumerate(picked):
        brief = ImageBrief(beat_id=f"boot{k:03d}", communicates=f"{subj} in {sett}", why_image="training set bootstrap",
                           subject=subj, environment=sett, shot_size=comp, focal_point="centre" if "frontal" in comp else "right third",
                           avoid=["text", "logos", "recognisable real people"])
        ref_rot = [refs[(k + j) % len(refs)] for j in range(min(4, len(refs)))]
        req = compile_request(brief, card, BOOTSTRAP_ROLE, width=1024, height=1024, seed=seed + k, refs=ref_rot,
                              model=BOOTSTRAP_MODEL)
        req.arguments["_tags"] = {"subject": subj, "setting": sett, "composition": comp}
        reqs.append(req)
    est = round(sum(r.est_usd for r in reqs), 2)
    notes = [f"generate {len(reqs)}, keep ~{keep}: the art director approves on-style images, curation keeps the varied ones",
             "reject anything outside the style band of the references (studio.lora.evaluate.style_band)",
             f"generator {BOOTSTRAP_MODEL.endpoint} (Apache-2.0): record it on every kept image at ingest"]
    return BootstrapPlan(kind=kind, requests=reqs, keep_target=keep, est_usd=est, notes=notes)
