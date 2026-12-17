"""Build the organic-foley part of the SFX kit with Stable Audio 3 small-sfx on CPU.

    PYTHONPATH=. python scripts/build_sfx_kit.py [--out data/sfx_kit] [--seeds 1,2,3]

Needs STUDIO_SA3_DIR (stable-audio-3/optimized/tflite) and STUDIO_SA3_PYTHON (a Python with
ai_edge_litert). Each take is trimmed to its sound, faded, peak-normalised and kept only if it passes a
simple check (it has a transient or a swell, it is not one long hiss); each kept file gets a licence
sidecar, so `SfxKit` will use it. UI sounds (ticks, pops, blips, whooshes, impacts) stay procedural:
the small model renders them as dense noise (measured; docs/research/MUSIC_SFX.md).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from studio.score import aio
from studio.score.generate import Brief, StableAudio3Local

FOLEY = {
    "paper": ("paper document sliding across a wooden desk, single sheet, close up, foley", 1.5),
    "pageturn": ("turning a page of a thick paper report, foley, close", 1.5),
    "riser": ("tension riser, rising noise and tone building up then stopping abruptly, cinematic", 3.0),
}
LICENCE = {"license": "Stable Audio 3 small-sfx output; Stability AI Community License (free < USD 1M revenue, "
                      "registration required)", "license_url": "https://stability.ai/license",
           "model": "stabilityai/stable-audio-3-optimized tflite/sa3-sm-sfx w8a8", "license_type": "generated"}


def trim(x: np.ndarray, thresh_db: float = -45.0, pad: float = 0.01) -> np.ndarray:
    m = np.abs(x).max(axis=1)
    on = np.where(m > 10 ** (thresh_db / 20) * m.max())[0]
    if not len(on):
        return x[:0]
    a = max(0, on[0] - int(pad * aio.SR))
    b = min(len(x), on[-1] + int(pad * aio.SR))
    y = x[a:b].copy()
    k = min(len(y) // 4, int(0.01 * aio.SR))
    if k:
        y[:k] *= np.linspace(0, 1, k)[:, None]
        y[-k:] *= np.linspace(1, 0, k)[:, None]
    return y / (np.abs(y).max() + 1e-12) * 0.9


def usable(x: np.ndarray) -> tuple[bool, str]:
    if len(x) < 0.15 * aio.SR:
        return False, "too short after trimming"
    m = x.mean(axis=1)
    frame = int(0.02 * aio.SR)
    k = len(m) // frame
    e = np.sqrt((m[: k * frame].reshape(k, frame) ** 2).mean(axis=1)) + 1e-9
    db = 20 * np.log10(e / e.max())
    if np.percentile(db, 20) > -6:
        return False, "flat hiss: no shape"
    return True, f"{len(x) / aio.SR:.2f}s, dynamic range {-np.percentile(db, 10):.0f} dB"


def process(src: Path, kind: str, out: Path, prompt: str, seed: int) -> dict:
    x = trim(aio.read(src))
    ok, why = usable(x)
    rec = {"kind": kind, "seed": seed, "prompt": prompt, "ok": ok, "why": why}
    if ok:
        dst = out / kind / f"{kind}_sa3_s{seed}.wav"
        aio.write(dst, x)
        dst.with_suffix(".json").write_text(json.dumps({**LICENCE, "prompt": prompt, "seed": seed}, indent=1))
        rec["file"] = str(dst)
    return rec


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/sfx_kit")
    ap.add_argument("--seeds", default="1,2")
    ap.add_argument("--from-dir", help="reuse existing takes named <kind>_s<seed>.wav instead of generating")
    a = ap.parse_args()
    out = Path(a.out)
    gen = StableAudio3Local("sm-sfx")
    log = []
    for kind, (prompt, secs) in FOLEY.items():
        for seed in [int(s) for s in a.seeds.split(",")]:
            if a.from_dir:
                src = Path(a.from_dir) / f"{kind}_s{seed}.wav"
                if not src.exists():
                    continue
            else:
                take = gen.generate(Brief(prompt, seconds=secs, mood=kind), out / "_raw", seeds=[seed], cache=None)[0]
                src = take.path
            log.append(process(src, kind, out, prompt, seed))
    (out / "kit_log.json").write_text(json.dumps(log, indent=1))
    for r in log:
        print(r)


if __name__ == "__main__":
    main()
