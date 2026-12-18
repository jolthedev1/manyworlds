"""Score an episode end to end: cue sheet -> takes -> pick -> fit -> SFX -> mix -> master -> ledger.

    from studio.score.pipeline import score_episode
    res = score_episode(vo, words, plan, sections, out_dir, style="ledger_pulse", generator=music_generator())

Take selection is best-of-N per cue. Every take is measured (`qc.analyse` + `qc.judge_cue` against its
brief) and, when the generator can (ACE-Step worker), judged by listening proxies: Meta audiobox-aesthetics
(content enjoyment, production quality) and LAION-CLAP similarity to "cinematic documentary score" versus
"generic corporate stock music", "elevator muzak" and "a singer". A take with a hard flag (vocals, wrong
tempo, loop-pasted, clipped) is never picked while a clean one exists. All scores go to `choices.json` so a
person can overrule the pick.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import asdict
from pathlib import Path
from typing import Sequence

import numpy as np

from . import aio, qc
from .cues import CueSheet, Section, build_cue_sheet
from .fit import hits_on_downbeats, render_cue
from .generate import Brief, MusicGenerator, Take, ledger_entry
from .mix import MixSettings, build_mix
from .place import place_sfx
from .sfx import SfxKit

GOOD = ["cinematic documentary film score", "tense investigative documentary underscore"]
BAD = ["generic royalty-free corporate stock music", "cheesy elevator muzak", "upbeat ukulele advertising jingle",
       "music with a singer singing lyrics", "noisy distorted low quality audio"]
HARD = ("vocals", "tempo", "loop-pasted", "clipped", "dead air")


def clap_probs(clap: dict[str, float], temperature: float = 100.0) -> tuple[float, float]:
    """CLAP cosine similarities -> zero-shot probabilities over GOOD + BAD (CLAP's own logit scale is ~100):
    the share of belief that the take is a film score, and that it is stock / muzak / sung / noisy."""
    labels = [k for k in GOOD + BAD if k in clap]
    if not labels:
        return 0.0, 0.0
    z = np.array([clap[k] for k in labels]) * temperature
    p = np.exp(z - z.max())
    p /= p.sum()
    good = float(sum(pi for k, pi in zip(labels, p, strict=True) if k in GOOD))
    return round(good, 4), round(1.0 - good, 4)


def take_score(rep: qc.MusicReport, judged: dict | None) -> tuple[float, dict]:
    """One number per take (higher is better) and its parts. Hard flags sink a take; soft ones (a key that
    reads off the brief, thin low end, ...) cost a little each, so they break ties between good takes."""
    parts = {"local": rep.score}
    s = rep.score
    if judged:
        a = judged.get("aesthetics", {})
        ce, pq = a.get("CE", 5.0), a.get("PQ", 5.0)
        good, bad = clap_probs(judged.get("clap", {}))
        parts.update(CE=ce, PQ=pq, clap_good=good, clap_bad=bad)
        s = 0.35 * rep.score + 0.3 * ce + 0.25 * pq + 3.0 * (good - bad)
    hard = [f for f in rep.flags if any(h in f for h in HARD)]
    soft = len(rep.flags) - len(hard)
    s -= 10 * bool(hard) + 0.3 * soft
    parts["total"] = round(s, 3)
    return round(s, 3), parts


def pick_takes(sheet: CueSheet, takes: dict[str, list[Take]], generator: MusicGenerator | None = None,
               judge: bool = True, reuse: dict[str, str] | None = None) -> tuple[dict[str, Take], dict]:
    """Best take per cue. `reuse` (cue id -> take file name, e.g. from an earlier choices.json) keeps earlier
    picks, so a remix (new SFX density, new levels) neither re-judges nor changes the music."""
    choices: dict[str, Take] = {}
    log: dict = {}
    for cue in sheet.cues:
        cands = takes.get(cue.id, [])
        if not cands:
            continue
        keep = [t for t in cands if reuse and t.path.name == reuse.get(cue.id)]
        if keep:
            choices[cue.id] = keep[0]
            log[cue.id] = [{"take": keep[0].path.name, "seed": keep[0].seed, "reused": True}]
            continue
        judged = [None] * len(cands)
        if judge and generator is not None and hasattr(generator, "judge"):
            try:
                judged = generator.judge([t.path for t in cands], labels=GOOD + BAD)
            except Exception as e:  # noqa: BLE001 (the local measures still pick a take)
                log.setdefault("_judge_errors", []).append(f"{cue.id}: {e!r}"[:300])
        rows = []
        for t, j in zip(cands, judged, strict=True):
            x = aio.read(t.path)
            vshare = t.meta.get("vocal_share")  # measured on the worker (vocals stem itself is not sent)
            if vshare is None and t.stems.get("vocals") is not None:
                e = {k: float((aio.read(p) ** 2).sum()) for k, p in t.stems.items()}
                vshare = e.get("vocals", 0.0) / (sum(e.values()) + 1e-12)
            rep = qc.judge_cue(qc.analyse(x, bpm=cue.bpm), bpm=cue.bpm, key=cue.key, wants_arc=cue.length > 25,
                               vocal_stem_share=vshare)
            sc, parts = take_score(rep, j)
            rows.append((sc, t, rep, parts))
        rows.sort(key=lambda r: -r[0])
        choices[cue.id] = rows[0][1]
        log[cue.id] = [{"take": str(t.path.name), "seed": t.seed, "score": sc, "parts": parts, "flags": rep.flags,
                        "bpm": rep.bpm, "key": rep.key, "lufs": rep.lufs, "lra": rep.lra, "loopiness": rep.loopiness,
                        "contour_lu": rep.contour_range_lu, "bands": rep.bands} for sc, t, rep, parts in rows]
    return choices, log


def score_episode(vo_path: Path, words: Sequence[tuple[str, float, float]], plan: dict, sections: list[Section],
                  out_dir: Path, *, generator: MusicGenerator, style: str = "ledger_pulse", seeds: Sequence[int] = (0, 1, 2),
                  script: str | None = None, kit_root: Path | None = None, video_id: str = "video", judge: bool = True,
                  settings: MixSettings | None = None, sheet: CueSheet | None = None,
                  reuse: dict[str, str] | None = None) -> dict:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    duration = plan["duration_frames"] / plan.get("fps", 30)
    sheet = sheet or build_cue_sheet(words, sections, style=style, duration=duration, script=script, plan=plan)
    sheet.save(out_dir / "cuesheet.json")
    takes: dict[str, list[Take]] = {}
    for cue in sheet.cues:
        takes[cue.id] = generator.generate(Brief.from_cue(cue, style), out_dir / "takes" / cue.id,
                                           seeds=[cue.seed + s for s in seeds], stems=True)
    chosen, log = pick_takes(sheet, takes, generator, judge=judge, reuse=reuse)
    (out_dir / "choices.json").write_text(json.dumps(log, indent=1, default=float))
    fitted = []
    align = {}
    for i, cue in enumerate(sheet.cues):
        if cue.id not in chosen:
            continue
        fc = render_cue(chosen[cue.id], cue, last=i == len(sheet.cues) - 1)
        fitted.append((fc.audio, fc.t0))
        align[cue.id] = {"hits_vs_downbeat_s": hits_on_downbeats(fc, cue.hits), "notes": fc.notes}
    score_bus = np.zeros((int(round(duration * aio.SR)), 2))
    for a, t0 in fitted:
        aio.place(score_bus, a, t0)
    aio.write(out_dir / "score_only.wav", _peak(score_bus, -3.0))
    placements = place_sfx(plan, sheet)
    (out_dir / "sfx_plan.json").write_text(json.dumps([p.as_dict() for p in placements], indent=1))
    kit = SfxKit(kit_root, key=sheet.key)
    vo = aio.read(vo_path)
    res = build_mix(vo, fitted, placements, kit, duration, settings)
    aio.write(out_dir / "mix.wav", res.mix)
    aio.write(out_dir / "stem_music.wav", _peak(res.buses["music"], -6.0))
    aio.write(out_dir / "stem_sfx.wav", _peak(res.buses["sfx"], -6.0))
    report = dict(res.report)
    report["voice_masking"] = qc.voice_masking(res.buses["vo"], res.buses["music"], aio.SR)
    impacts = [p.at for p in placements if p.kind == "impact"]
    targets = sheet.hit_times()
    report["hits_vs_reveal_words"] = qc.alignment_report(impacts, targets)
    report["hits_vs_downbeats"] = align
    report["cost_usd"] = round(sum(t.cost_usd for ts in takes.values() for t in ts), 4)
    report["takes"] = sum(len(v) for v in takes.values())
    report["sfx_used_files"] = kit.used
    (out_dir / "report.json").write_text(json.dumps(report, indent=1, default=float))
    _ledger(out_dir / "ledger.db", video_id, sheet, chosen)
    return {"sheet": sheet, "chosen": chosen, "report": report, "mix": out_dir / "mix.wav", "choices": log}


def _peak(x: np.ndarray, db: float) -> np.ndarray:
    m = np.abs(x).max()
    return x if m == 0 else x / m * 10 ** (db / 20)


def _ledger(db: Path, video_id: str, sheet: CueSheet, chosen: dict[str, Take]) -> None:
    from ..db import connect
    from ..ledger import RightsLedger
    conn = connect(db)
    led = RightsLedger(conn)
    for cue in sheet.cues:
        if cue.id in chosen:
            led.add(ledger_entry(chosen[cue.id], video_id, cue_id=cue.id, seconds_used=cue.length))
    conn.commit()


def remux(video: Path, audio: Path, out: Path) -> Path:
    """The picture untouched (stream copy), the new mix as AAC 320k."""
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-i", str(audio), "-map", "0:v:0", "-map", "1:a:0",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-shortest", str(out)], check=True)
    return out


def sheet_dict(sheet: CueSheet) -> dict:
    return asdict(sheet)
