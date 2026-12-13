"""Training datasets: ingest with rights, quality gate, near-duplicate removal, diversity-first curation.

The two ways a LoRA goes wrong at the dataset stage are rights (an image we may not train on) and
sameness (twenty near-identical compositions teach the model a composition, not a style). Ingest
records the source of every image and refuses untrainable ones; curation keeps the sharpest, most
varied subset, balancing the subject/setting/composition tags so the adapter generalises.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from ..schemas.lora import NEEDS_REVIEW, TRAINABLE, AdapterKind, DataSource, Dataset, DatasetItem
from ..sourcing.library import dhash_file, hamming_hex, sha256_file
from .features import sharpness, structure_vector

MIN_SIDE = {AdapterKind.style: 768, AdapterKind.character: 768, AdapterKind.motif: 640, AdapterKind.video: 512}
MIN_SHARPNESS = 40.0
NEAR_DUP_BITS = 6
TARGET = {AdapterKind.style: (20, 40), AdapterKind.character: (15, 30), AdapterKind.motif: (12, 25),
          AdapterKind.video: (8, 20)}

# Model terms that allow training other models on outputs: checked in docs/research/LORA_TRAINING.md.
# A generator not listed here is treated as "unknown": its outputs need review before training.
# Keyed by a generator id fragment (matched against the recorded endpoint, case-insensitive).
# True: terms allow it (Apache/MIT weights). False: terms forbid it. Absent: needs a person's review
# (OpenAI, Google/Nano Banana, Midjourney bar "competing models"; Seedream's terms not yet researched).
GENERATOR_TRAINING_OK: dict[str, bool] = {
    "recraft": False,            # "may not be used to train any AI models" regardless of plan
    "hunyuan": False,            # licence restricts outputs and excludes EU/UK/KR
    "qwen-image": True,          # Apache-2.0 (Qwen-Image, -2512, -Edit-2509/2511)
    "z-image": True,             # Apache-2.0
    "flux-2-klein-4b": True,     # Apache-2.0 (the 9B variant is not)
    "wan": True,                 # Apache-2.0
    "chroma": True,              # Apache-2.0
}


def generator_training_ok(generator: str) -> bool | None:
    g = generator.lower()
    hits = [ok for key, ok in GENERATOR_TRAINING_OK.items() if key in g]
    if False in hits:
        return False
    return True if hits else None


def ingest(ds: Dataset, path: Path, *, source: DataSource, rights_note: str = "", generator: str | None = None,
           tags: dict[str, str] | None = None, caption: str = "", approved: bool = False) -> DatasetItem:
    img = cv2.imread(str(path))
    if img is None:
        raise ValueError(f"{path}: not an image")
    h, w = img.shape[:2]
    item = DatasetItem(path=str(path), sha256=sha256_file(path), width=w, height=h, source=source,
                       rights_note=rights_note, generator=generator, tags=tags or {}, caption=caption,
                       dhash=dhash_file(path) or "", sharpness=round(sharpness(path), 1), approved=approved)
    reason = _reject_reason(ds, item)
    if reason:
        item.rejected_reason = reason
    ds.items.append(item)
    return item


def _reject_reason(ds: Dataset, item: DatasetItem) -> str | None:
    if item.source not in TRAINABLE:
        if item.source in NEEDS_REVIEW:
            return "needs rights review: CC BY training use is unsettled; get a person's decision"
        return f"no training right: {item.source.value} media (stock licences usually forbid ML training)"
    if item.source == DataSource.generated:
        if not item.generator:
            return "synthetic image without its generator recorded"
        ok = generator_training_ok(item.generator)
        if ok is False:
            return f"generator {item.generator} terms forbid training on outputs"
        if ok is None and "review" not in item.rights_note.lower():
            return (f"generator {item.generator}: training-on-outputs terms not cleared "
                    "(record a reviewed decision in rights_note, or bootstrap with an Apache model)")
    if item.source == DataSource.commissioned and "train" not in item.rights_note.lower():
        return "commissioned work without a recorded training grant"
    if min(item.width, item.height) < MIN_SIDE[ds.kind]:
        return f"too small ({item.width}x{item.height}, need {MIN_SIDE[ds.kind]}px short side)"
    if item.sharpness < MIN_SHARPNESS:
        return f"soft/blurry (sharpness {item.sharpness:.0f})"
    for other in ds.items:
        if other is item or other.rejected_reason:
            continue
        if other.sha256 == item.sha256:
            return "exact duplicate"
        if hamming_hex(other.dhash, item.dhash) <= NEAR_DUP_BITS:
            return f"near-duplicate of {Path(other.path).name}"
    return None


def balance_report(ds: Dataset) -> dict:
    items = ds.usable() or [i for i in ds.items if i.trainable]
    lo, hi = TARGET[ds.kind]
    report = {"usable": len(ds.usable()), "trainable": sum(i.trainable for i in ds.items),
              "rejected": Counter(i.rejected_reason.split(":")[0].split(" (")[0] for i in ds.items if i.rejected_reason),
              "target": f"{lo}-{hi}", "coverage": {}, "advice": []}
    for key in ("subject", "setting", "composition"):
        c = Counter(i.tags.get(key, "?") for i in items)
        report["coverage"][key] = dict(c)
        if items and c.most_common(1)[0][1] / len(items) > 0.4 and len(items) >= 8:
            report["advice"].append(f"{key} '{c.most_common(1)[0][0]}' is {c.most_common(1)[0][1]}/{len(items)} of the "
                                     f"set: add variety or the adapter will learn it as part of the "
                                     f"{'style' if ds.kind == AdapterKind.style else 'identity'}")
    if report["usable"] < lo:
        report["advice"].append(f"{lo - report['usable']} more approved images needed (target {lo}-{hi})")
    return report


def curate(ds: Dataset, n: int | None = None) -> list[DatasetItem]:
    """Pick up to n approved, trainable items maximising variety: greedy farthest-point selection over
    composition structure plus tag one-hots, seeded with the sharpest image."""
    pool = ds.usable()
    lo, hi = TARGET[ds.kind]
    n = min(n or hi, len(pool))
    if n <= 0:
        return []
    pairs = sorted({(k, v) for i in pool for k, v in i.tags.items()})
    vecs = []
    for i in pool:
        t = np.array([1.0 if i.tags.get(k) == v else 0.0 for k, v in pairs], dtype=np.float32)
        vecs.append(np.concatenate([structure_vector(i.path), t * 0.35]))
    chosen = [int(np.argmax([i.sharpness for i in pool]))]
    dist = np.array([np.linalg.norm(v - vecs[chosen[0]]) for v in vecs])
    while len(chosen) < n:
        k = int(np.argmax(dist))
        chosen.append(k)
        dist = np.minimum(dist, [np.linalg.norm(v - vecs[k]) for v in vecs])
    return [pool[k] for k in chosen]
