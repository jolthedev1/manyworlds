"""Typed stage contracts: what each stage of `studio run` consumes and produces.

Every output is a pydantic model. Files a stage writes are referenced as `Artifact`s (path relative to the run
directory plus the sha256 of the bytes), so an output's JSON changes whenever a file it points at changes, and
the orchestrator's input keys (hash of upstream outputs) see every change. On resume the orchestrator checks
that each artifact still exists with the same hash; a missing or edited file reruns the stage.

The shapes here are the contracts the unfinished stages build to (the v4 Story Engine, the shot planner). An
adapter's job is to turn an existing module's output into one of these.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from ..cache import file_sha

# The four ways a run ends (shared with the script pipeline's runtime), plus the in-progress states.
LOCKED, BLOCKED, NEEDS_REPAIR, BUDGET_EXHAUSTED = "LOCKED", "BLOCKED", "NEEDS_REPAIR", "BUDGET_EXHAUSTED"
READY = "READY"
FINAL = (LOCKED, BLOCKED, NEEDS_REPAIR, BUDGET_EXHAUSTED)
MEANING = {
    LOCKED: "every stage finished and every check passed",
    BLOCKED: "something outside the run stops it: a stage not built yet, a missing input, a refused host, a crash",
    NEEDS_REPAIR: "a check found a defect that send-backs could not fix within the iteration limit",
    BUDGET_EXHAUSTED: "a required step could not run within the spend caps",
    READY: "the requested stages finished; later stages were not asked for",
}
EXIT = {LOCKED: 0, READY: 0, BLOCKED: 2, NEEDS_REPAIR: 3, BUDGET_EXHAUSTED: 4}


class Artifact(BaseModel):
    path: str = Field(description="relative to the run directory (or absolute for inputs outside it)")
    sha256: str

    @classmethod
    def of(cls, path: Path, run_dir: Path | None = None) -> "Artifact":
        p = Path(path)
        rel = p
        if run_dir is not None:
            try:
                rel = p.resolve().relative_to(Path(run_dir).resolve())
            except ValueError:
                rel = p.resolve()
        return cls(path=str(rel), sha256=file_sha(p))

    def resolve(self, run_dir: Path) -> Path:
        p = Path(self.path)
        return p if p.is_absolute() else Path(run_dir) / p

    def intact(self, run_dir: Path) -> bool:
        p = self.resolve(run_dir)
        return p.is_file() and file_sha(p) == self.sha256


class SendBack(BaseModel):
    """A QC finding routed to the stage that owns the fix. The orchestrator re-runs `send_back_to` with the
    issue attached (StageContext.issues), bounded by the iteration limit and the budget."""
    check: str
    severity: Literal["blocker", "major", "minor", "advisory"] = "major"
    message: str
    send_back_to: str | None = Field(None, description="a stage name in the DAG; None = report only")
    beat_id: str | None = None
    at_seconds: float | None = None
    repair: str | None = None
    best_effort: bool = Field(False, description=(
        "the stage that raised it already worked around it (e.g. too few real pictures: the planner used plates and "
        "the diagram). If it survives its send-back, the run goes on and the issue is reported as a warning"))


class StageOutput(BaseModel):
    """Base of every output. `status` READY lets the run continue; a gate stage (fact check, QC) may return
    BLOCKED or NEEDS_REPAIR with `reasons` to stop it. `issues` with a send_back_to are executed."""
    status: str = READY
    reasons: list[str] = Field(default_factory=list)
    issues: list[SendBack] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    # Every time a stage did something other than what it was asked (another engine, a degraded path), it says so
    # here. The orchestrator records each one in events.jsonl and status.json, and stops the run BLOCKED unless the
    # stage's overrides allow it (`allow_fallback: true`) or the run's do (`allow_fallbacks: true`).
    fallbacks: list[str] = Field(default_factory=list)

    def artifacts(self) -> list[Artifact]:
        out: list[Artifact] = []
        for name in type(self).model_fields:
            v = getattr(self, name)
            if isinstance(v, Artifact):
                out.append(v)
            elif isinstance(v, list):
                out += [x for x in v if isinstance(x, Artifact)]
        return out


# ---------------------------------------------------------------- the target pipeline's contracts

class Topic(StageOutput):
    """The run's input (not a stage): what the video is about."""
    topic: str
    channel: str = "line_item"


class AngleOut(StageOutput):
    """The chosen angle, and since packaging-first (studio.run.promise) the package that sells it: the research
    for the angle (`research`, a FactBase the story stage writes from), the ideation tournament's record
    (`packaging`) and the winner's HookContract (`hook_contract`, studio.schemas.creative) the story must pay off.
    The three default to None, so outputs saved before packaging still validate (and keep their keys)."""
    topic: str
    angle_id: str = ""
    title: str = ""
    brief: str = Field("", description="the brief the story stage writes to")
    decision: Artifact | None = None
    hook_contract: dict | None = Field(None, description="the packaging contract (HookContract JSON) the story pays")
    packaging: Artifact | None = Field(None, description="ideation.json: packages, tournament, go/no-go")
    research: Artifact | None = Field(None, description="facts.json researched for this angle (a FactBase)")


class StoryOut(StageOutput):
    """The story stage's product. `script` is the narration (plain text, one paragraph per beat); `directed`
    is the v4 Story Engine's DirectedScriptV4 when that engine wrote it (timed sentences, roles, visuals,
    spine states, metaphor family), which the voice, diagram and shot-planner stages prefer when present.
    `facts` is a FactBase JSON (studio.script_engine.author) or a facts.md. `gate` is the v4 engine's own fact
    gate result, bound to the sha of `script` (the fact gate stage accepts it only for that exact text).

    `engine` defaults to "script_engine" only so that outputs saved before the v4 engine was the default still
    validate on resume (a migration, not a choice): the story stage always sets it."""
    engine: Literal["story_v4", "script_engine", "provided"] = "script_engine"
    title: str = ""
    script: Artifact
    display: Artifact | None = None
    directed: Artifact | None = None
    facts: Artifact | None = None
    beats: Artifact | None = Field(None, description="the beat sheet (markdown) the diagram drafter reads")
    gate: Artifact | None = Field(None, description="v4: the engine's fact gate result for exactly `script`")
    words: int = 0


class FactGateOut(StageOutput):
    locked: bool = False
    # a dev run's explicit override (`stages.factcheck.skip: "<reason>"`, `studio run --skip-factcheck REASON`):
    # the gate did not run. The run's status and the package say so (UNCHECKED); never set on a publish run.
    skipped: str | None = None
    report: Artifact | None = None
    counts: dict[str, int] = Field(default_factory=dict)
    # the narration the gate locked (what the voice records); None when the gate did not lock
    script: Artifact | None = None
    by: str = Field("", description="who ran the gate: 'factcheck' (this stage) or 'story_v4' (the engine, in-run)")


class VoiceOut(StageOutput):
    vo: Artifact
    words: Artifact = Field(description="WordAlignment JSON")
    duration: float


class SourcingOut(StageOutput):
    manifest: Artifact | None = None
    ledger: Artifact | None = None
    root: str = Field("", description="directory with the picked files (relative to the run dir)")
    picks: int = 0
    gaps: int = 0


class DiagramOut(StageOutput):
    spec: Artifact | None = Field(None, description="a DiagramSpec JSON; None = this episode has no spine diagram")
    problems: list[str] = Field(default_factory=list)


class PlannedShot(BaseModel):
    """One shot of the shot planner's plan (docs/audit/VISUAL_AUDIT.md §4.2). The planner explains itself:
    `reason` says why this move now; `alternatives` keeps the top rejected moves with why_not."""
    id: str
    start: float
    end: float
    move: str = Field(description="vocabulary move: doc_pull, diagram_change, footage_full, ledger_post, ...")
    component: str = ""
    props: dict = Field(default_factory=dict)
    syncs: list[dict] = Field(default_factory=list)
    transition: str = "hard_cut"
    carry: dict | None = None
    sequence: str | None = None
    camera: dict | None = None
    asset: str | None = Field(None, description="a sourcing pick id / file, or a diagram state")
    reason: str = ""
    alternatives: list[dict] = Field(default_factory=list)
    costs: dict[str, float] = Field(default_factory=dict)
    # shotplan/1 optional fields (the planner fills them; an older ShotPlan simply has none)
    family: str = ""
    kind: Literal["graphic", "image", "video"] = "graphic"
    media: dict = Field(default_factory=dict, description="what the plan stage makes: {type, file, offset, ...}")
    credit: str | None = None
    callback: bool = False
    captions_off: list[float] | None = Field(None, description="[t0, t1]: the doc is read verbatim, no captions")
    unit: str = Field("", description="the visual unit (sentence span) this shot covers")
    text: str = Field("", description="what the narration says under it")


class ShotPlan(BaseModel):
    format: str = "shotplan/1"
    shots: list[PlannedShot]
    budgets: dict = Field(default_factory=dict)
    violations: list[str] = Field(default_factory=list)
    # optional: what the plan stage needs besides the shots, and the planner's own report
    video_id: str = ""
    title: str = ""
    duration_s: float = 0.0
    chapters: list[list] = Field(default_factory=list, description="[[seconds, label], ...]")
    captions: list[dict] = Field(default_factory=list, description="[{text, words: [[word, t0, t1], ...]}]")
    sendbacks: list[SendBack] = Field(default_factory=list)
    stats: dict = Field(default_factory=dict)


class ShotPlanOut(StageOutput):
    plan: Artifact = Field(description="a ShotPlan JSON")
    shots: int = 0


class PlanOut(StageOutput):
    """A Remotion RenderPlan and the public dir its media paths are relative to."""
    render_plan: Artifact
    public_dir: str
    audio: Artifact | None = Field(None, description="the mixed narration+music+sfx track (muxed after render)")
    duration_s: float = 0.0


class RenderOut(StageOutput):
    video: Artifact
    segments: int = 0
    rendered: int = 0
    reused: int = 0
    seconds: float = 0.0


class QCOut(StageOutput):
    report: Artifact | None = None
    counts: dict[str, int] = Field(default_factory=dict)


class PackageOut(StageOutput):
    dir: str
    files: list[Artifact] = Field(default_factory=list)


# ---------------------------------------------------------------- the `make` pipeline's contracts (run/make_pipeline.py)

class RoomOut(StageOutput):
    """The writers' room: idea -> packaging concept -> verified dossier -> DirectedScript. Every intermediate is a
    typed, versioned artifact in <run>/studio.db (run.artifacts); this output points at the script the back end
    reads. A room that stops (too few verified claims, a script that does not pass) returns NEEDS_REPAIR."""
    directed_script: Artifact | None = Field(None, description="<run>/videos/<id>/directed_script.json")
    video_id: str = ""
    title: str = ""
    thumbnail_text: str = ""
    stopped_at: str | None = None
    log: list[str] = Field(default_factory=list)


class BackendOut(StageOutput):
    """The back end: voice, director's shot list, sourcing and assets, sound, plan, render, final QC, critic."""
    summary: Artifact = Field(description="the back end's run summary (JSON)")
    video: Artifact | None = Field(None, description="<run>/videos/<id>/<id>.mp4; None with plan_only")
    plan_only: bool = False
    qc_passed: bool | None = None


class ThumbsOut(StageOutput):
    """Branded thumbnail options made from the video's own licensed pictures (each ledgered)."""
    results: Artifact = Field(description="JSON list of {path, beat, score, issues}")
    files: list[Artifact] = Field(default_factory=list)
