"""The plan stage's score and master: the cue sheet from the plan, takes from the music library, the ducked mix,
the master (studio.score).

`score_plan` runs `studio.score.pipeline.score_episode` with `LibraryGenerator`: a generator that never
generates. It serves takes already in the music cache (data/music_cache: ACE-Step takes paid for on earlier
episodes, and the house synth), chosen by the cue's mood and length, so a re-plan never spends on music. A cue
whose mood the library lacks borrows the nearest mood (`NEAR`); a library with nothing usable leaves the VO alone
(the stage reports it). Every take keeps its own provider, model and licence in its sidecar, so the rights ledger
and the credits stay true.

Sections come from the run (`score_sections`: [{id, role, phrase}] anchored to spoken phrases), else from the
plan's chapters: the first is the hook, the last the coda, the one at ~3/4 the payoff, the rest alternate
discovery / turn / explain.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from ..score.cues import Section, sections_from_phrases
from ..score.generate import CACHE_DIR, MusicGenerator, Take

# a mood the library lacks -> the nearest ones it may have
NEAR = {"suspend": ["tense", "curious"], "reveal": ["tense", "drive"], "triumph": ["resolve", "drive"],
        "resolve": ["triumph", "curious"], "drive": ["reveal", "tense"], "curious": ["suspend", "resolve"],
        "tense": ["suspend", "reveal"]}


class LibraryGenerator(MusicGenerator):
    """Takes from the music cache only (no network, no spend). Real-model takes before the synth."""
    provider, model = "library", "music-cache"

    def __init__(self, cache: Path | None = CACHE_DIR, *, allow_synth: bool = True):
        self.cache = Path(cache) if cache else None
        self.allow_synth = allow_synth
        self._takes: list[Take] | None = None

    def library(self) -> list[Take]:
        if self._takes is None:
            out = []
            for j in sorted(self.cache.glob("*/take.json")) if self.cache and self.cache.is_dir() else []:
                try:
                    t = Take.load(j.with_suffix(".wav"))
                except Exception:  # noqa: BLE001 (a broken entry is skipped)
                    continue
                if t.path.exists() and (self.allow_synth or t.provider != "synth"):
                    out.append(t)
            self._takes = out
        return self._takes

    def _pick(self, brief, n: int) -> list[Take]:
        lib = self.library()
        for mood in [brief.mood] + NEAR.get(brief.mood, []):
            same = [t for t in lib if t.brief.mood == mood]
            if same:
                # real models first, then the take whose length fits the cue (longer is better than shorter)
                same.sort(key=lambda t: (t.provider == "synth", t.seconds < brief.seconds,
                                         abs(t.seconds - brief.seconds), t.path.parent.name))
                return same[:n]
        return []

    def generate(self, brief, out_dir, *, seeds, stems: bool = False, cache=None) -> list[Take]:
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        takes = []
        for k, t in enumerate(self._pick(brief, len(seeds))):
            dst = out_dir / f"{brief.mood or 'cue'}_{t.provider}_{t.path.parent.name[:8]}.wav"
            shutil.copy(t.path, dst)
            c = Take(dst, seeds[k] if k < len(seeds) else t.seed, t.provider, t.model, t.brief, t.seconds, 0.0, 0.0,
                     {}, {**t.meta, "library": t.path.parent.name})
            c.save_sidecar()
            takes.append(c)
        return takes

    def _generate(self, brief, out_dir, seeds, stems):  # never called: generate() serves the library
        return []


def sections_for(words, chapters: list[tuple[float, str]], duration: float, spec: list[dict] | None = None
                 ) -> list[Section]:
    if spec:
        try:
            return sections_from_phrases(words, [(s["id"], s["role"], s["phrase"]) for s in spec], duration)
        except LookupError:
            pass   # the sections were written for another cut of the script: the chapters decide
    starts = [c[0] for c in chapters] or [0.0]
    n = len(starts)
    out = []
    cycle = ["discovery", "turn", "explain", "escalation"]
    pay = max(1, round(0.72 * (n - 1))) if n > 2 else None
    for k, t in enumerate(starts):
        role = "hook" if k == 0 else "coda" if k == n - 1 and n > 1 else "payoff" if k == pay else cycle[(k - 1) % 4]
        end = starts[k + 1] if k + 1 < n else duration
        out.append(Section(f"ch{k + 1:02d}", role, round(0 if k == 0 else max(0.0, t - 0.35), 3), round(end, 3)))
    return out


def score_plan(plan: dict, vo: Path, words, out_dir: Path, *, chapters: list[tuple[float, str]],
               spec: list[dict] | None = None, style: str = "noir_ledger", video_id: str = "video",
               say=print) -> dict | None:
    """Score and master a realized plan. Returns {mix, report, cues} or None when the library has nothing."""
    from ..score.pipeline import score_episode
    duration = plan["duration_frames"] / plan.get("fps", 30)
    gen = LibraryGenerator()
    if not gen.library():
        say("score: the music library is empty; the VO ships alone")
        return None
    secs = sections_for(words, chapters, duration, spec)
    res = score_episode(Path(vo), words, plan, secs, Path(out_dir), generator=gen, style=style, seeds=(0, 1, 2),
                        video_id=video_id, judge=False)
    mix = Path(out_dir) / "mix.wav"
    used = json.loads((Path(out_dir) / "choices.json").read_text()) if (Path(out_dir) / "choices.json").exists() else {}
    say(f"score: {len([k for k in used if not k.startswith('_')])} cues from the music library, mastered")
    return {"mix": mix if mix.exists() else None, "report": res.get("report", {}),
            "cues": [k for k in used if not k.startswith("_")]}


__all__ = ["LibraryGenerator", "sections_for", "score_plan"]
