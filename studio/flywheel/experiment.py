"""Offline prompt experiments: triage a Story Engine prompt variant for $0 before any paid run.

Why it scores candidates instead of regenerating them. The engine's replay client (studio.story.client,
STUDIO_STORY_LLM=replay) answers each call from <run>/cassette/<agent>.json, looked up by the agent name only. The
prompt is not part of the key, so a run replayed with a changed prompt returns the recorded answer word for word:
replay cannot show what a new prompt would have written. `replay_is_prompt_blind()` proves it on a recorded run.

So the harness works on outputs:

    python -m studio.flywheel triage --baseline examples/ep02_aairpass/story_v46/final.txt \
        --candidate variant_a.txt --candidate variant_b.txt [--champion examples/ep02_aairpass/script_lab/final.txt]

Each candidate (a .txt, a DirectedScriptV4 .json, or a run directory holding final.txt / directed_script.json) is
scored by the frozen free ranker against the baseline (the same stage's output under the current prompt) and the
champion: which side the ranker expects the judges to prefer, by how much, rule by rule, and the revision notes it
would get. The verdict is `promising` (the ranker prefers it to the baseline and no kept rule got worse by more than
one hit), `no better`, or `worse`. The ranker agrees with the judges on about 3 of 4 held-out pairs (see
`python -m studio.flywheel rank`), so `worse` means "don't pay for this yet", not "this is worse".

Where a paid run plugs in. Candidates come from:
1. a paid run of the variant: apply the prompt change, then
   `STUDIO_STORY_RECORD=1 python -m studio.story run --out <dir> ... --champion <champion>` (or, to revise a saved
   draft only, `--judge-script <state checkpoint> --polish 1`) and pass `--candidate <dir>`;
2. a stage's recorded inputs, sent once to a model by hand or by a small script: `stage_inputs(run_dir, stage)`
   lists what a run recorded for a stage (cassette agents and state checkpoints) so a variant can be fed the very
   same inputs the baseline saw.
Pay only for the variants that triage as `promising`, then put the best through the paid final gate
(`python -m studio.evals --tier 1 --max-usd ... --live --candidate <file>`).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .harvest import gate_text
from .ranker import Ranker, load
from .rules import BY_ID, Doc

STAGE_AGENTS = {   # Story Engine stage -> cassette agent-name prefixes (studio.story.pipeline)
    "draft": ("draft.author",),
    "revise": ("revise.p",),
    "polish": ("revise.polish",),
    "audit": ("critic.audit",),
    "architect": ("architect.",),
    "moments": ("moments.",),
    "judge": ("judge.final", "critic.p"),
}
STAGE_STATE = {"draft": ("08_",), "revise": ("20_",), "polish": ("21_",), "audit": ("19_", "15_"),
               "architect": ("03_",), "moments": ("04_", "05_", "06_", "07_"), "judge": ("17_", "19_")}


def read_candidate(path: Path) -> str:
    """Plain narration from a .txt, a DirectedScriptV4 .json (the text the judges read), or a run directory."""
    p = Path(path)
    if p.is_dir():
        for name in ("directed_script.json", "final.txt"):
            if (p / name).exists():
                return read_candidate(p / name)
        raise FileNotFoundError(f"{p}: no directed_script.json or final.txt")
    if p.suffix == ".json":
        return gate_text(p)
    return p.read_text().strip()


@dataclass
class Triage:
    name: str
    score: float
    vs_baseline: str                 # a = candidate preferred | b = baseline preferred | tie
    vs_champion: str | None
    margin: float                    # baseline score - candidate score (positive = candidate better)
    worse_rules: dict = field(default_factory=dict)    # rule -> (baseline hits, candidate hits)
    better_rules: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    words: int = 0

    @property
    def verdict(self) -> str:
        if self.vs_baseline == "a" and not any(c - b > 1 for b, c in self.worse_rules.values()):
            return "promising"
        if self.vs_baseline == "b":
            return "worse"
        return "no better"

    def to_json(self) -> dict:
        return {"name": self.name, "verdict": self.verdict, "score": round(self.score, 3), "margin": round(self.margin, 3),
                "vs_baseline": self.vs_baseline, "vs_champion": self.vs_champion, "words": self.words,
                "worse_rules": self.worse_rules, "better_rules": self.better_rules, "notes": self.notes}


def _hits(rk: Ranker, text: str) -> dict[str, int]:
    d = Doc(text)
    return {r: len(BY_ID[r].hits(d)) for r in rk.weights}


def triage(candidates: dict[str, str], baseline: str, champion: str | None = None, rk: Ranker | None = None) -> list[Triage]:
    """Score each candidate text against the baseline (and the champion) with the free ranker."""
    from . import notes_for
    rk = rk or load()
    base_s, base_h = rk.score(baseline), _hits(rk, baseline)
    out = []
    for name, text in candidates.items():
        h = _hits(rk, text)
        worse, better = {}, {}
        for r in rk.weights:
            b, c = base_h[r], h[r]
            if BY_ID[r].bonus:
                b, c = c, b   # a bonus rule firing less is worse
            if c > b:
                worse[r] = (base_h[r], h[r])
            elif c < b:
                better[r] = (base_h[r], h[r])
        s = rk.score(text)
        out.append(Triage(name, s, rk.prefer(text, baseline), rk.prefer(text, champion) if champion else None,
                          base_s - s, worse, better, notes_for(text), len(text.split())))
    return sorted(out, key=lambda t: -t.margin)


def triage_md(rows: list[Triage], baseline_name: str = "baseline") -> str:
    L = [f"| candidate | verdict | margin vs {baseline_name} | vs champion | words | rules worse (base -> cand) | rules better |",
         "|---|---|---|---|---|---|---|"]
    for t in rows:
        fmt = lambda d: ", ".join(f"{k} {a}->{b}" for k, (a, b) in d.items()) or "-"  # noqa: E731
        champ = {"a": "preferred", "b": "champion preferred", "tie": "tie", None: "-"}[t.vs_champion]
        L.append(f"| {t.name} | **{t.verdict}** | {t.margin:+.2f} | {champ} | {t.words} | {fmt(t.worse_rules)} | {fmt(t.better_rules)} |")
    return "\n".join(L)


# ------------------------------------------------------------------ what replay can and cannot do

def stage_inputs(run_dir: Path, stage: str) -> dict:
    """What a recorded run holds for one stage: its cassette answers and its state checkpoints (the inputs a
    variant should be fed so its output is comparable with the baseline's)."""
    run_dir = Path(run_dir)
    agents = sorted(p.stem for p in (run_dir / "cassette").glob("*.json")
                    if p.stem.startswith(STAGE_AGENTS.get(stage, (stage,))))
    state = sorted(p.name for p in (run_dir / "state" / "story").glob("*.json")
                   if p.name.startswith(STAGE_STATE.get(stage, ("~",))))
    return {"stage": stage, "cassette_agents": agents, "state_checkpoints": state}


def replay_is_prompt_blind(run_dir: Path, agent: str | None = None) -> dict:
    """Ask the replay client the same agent twice with two different prompts. Both answers are the recording:
    the proof that offline replay cannot evaluate a prompt change."""
    from pydantic import BaseModel, ConfigDict

    from ..story.client import StoryLLM

    class Any_(BaseModel):
        model_config = ConfigDict(extra="allow")

    run_dir = Path(run_dir)
    files = sorted((run_dir / "cassette").glob("*.json"))
    if not files:
        return {"checked": False, "why": f"no cassette in {run_dir}"}
    f = next((p for p in files if p.stem == agent), files[0]) if agent else files[0]
    llm = StoryLLM(None, replay_dir=run_dir / "cassette")
    a = llm.call(agent=f.stem, model="m", schema=Any_, system="s", prompt="the current prompt")
    b = llm.call(agent=f.stem, model="m", schema=Any_, system="s", prompt="a completely different prompt variant")
    same = a.model_dump() == b.model_dump() == json.loads(f.read_text()).get("response")
    return {"checked": True, "agent": f.stem, "prompt_blind": same}
