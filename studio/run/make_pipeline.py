"""The `make` pipeline: topic -> writers' room -> back end -> branded thumbnails -> review, on the one orchestrator.

    room -> backend -> thumbnails -> review

| stage      | what runs                                                          | output     |
|------------|--------------------------------------------------------------------|------------|
| room       | writers_room.run (Story Engine v4; the script lab only with engine=legacy) | RoomOut    |
| backend    | backend.run with the director's shot list (plan_only stops early)  | BackendOut |
| thumbnails | make.brand_thumbnails from the video's own licensed pictures       | ThumbsOut  |
| review     | the final QC verdict: NEEDS_REPAIR with its issues when it failed  | StageOutput|

This is what `python -m studio.make` and `python -m studio make` run (studio/pipeline.py's state machine and the
standalone ArtifactStore are gone: the run store keeps the stage outputs, run.artifacts the typed intermediates).
The run directory is the `--out` directory, so its layout is the one make always wrote (videos/<id>/..., studio.db
with the rights ledger, costs and artifacts) plus the run store's files (run.json, stages/, STATUS.md).
A rerun resumes: finished stages are skipped while their inputs and settings are unchanged; `--from` reruns one.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from ..cache import atomic_write_text, content_key, file_sha
from .contracts import BLOCKED, FINAL, NEEDS_REPAIR, BackendOut, RoomOut, StageOutput, ThumbsOut
from .orchestrator import DAG, Orchestrator, RunResult
from .stage import Stage, StageContext, StageFailed
from .store import RunStore


def _bible(ctx: StageContext):
    from ..schemas.channel import ChannelBible
    p = Path(ctx.overrides.get("bible") or "")
    if not p.is_file():
        raise StageFailed(f"{ctx.stage}: channel bible {p} not found (overrides stages.{ctx.stage}.bible)")
    return p, ChannelBible.model_validate_json(p.read_text())


class Room(Stage):
    name = "room"
    version = "1"
    output = RoomOut
    paid = True
    contract = "topic or research notes + channel bible -> idea, packaging, verified dossier, DirectedScript"

    def __init__(self, llm: Any = None):
        self.llm = llm  # tests and callers that bring their own model client

    def run(self, ctx):
        from .. import writers_room
        _, bible = _bible(ctx)
        vid = ctx.overrides.get("video_id", "v-0001")
        llm = self.llm
        if llm is None:
            from ..costlog import CostLog
            from ..db import connect
            from ..llm import make_llm
            llm = make_llm(TeeCosts(CostLog(connect(ctx.run_dir / "studio.db")), ctx.ledger, "room"))
        try:
            room = writers_room.run(llm, bible, ctx.topic, out=ctx.run_dir, video_id=vid,
                                    engine=ctx.overrides.get("engine", "story"))
        finally:  # the Story Engine keeps its own ledger: its spend is the run's spend too, paid or stopped
            forward_costs(ctx.run_dir / "videos" / vid / "story_v4" / "costs.jsonl", ctx.ledger, ctx.work, "room.story")
        concept = room.concept
        if room.script is None:
            return RoomOut(status=NEEDS_REPAIR, reasons=[f"writers' room stopped: {room.stopped_at}"], video_id=vid,
                           stopped_at=room.stopped_at or "the writers' room produced no script", log=room.log)
        ds = atomic_write_text(ctx.run_dir / "videos" / vid / "directed_script.json",
                               room.script.model_dump_json(indent=2))
        title = getattr(concept, "title", "") or room.script.title
        return RoomOut(directed_script=ctx.artifact(ds), video_id=vid, title=title,
                       thumbnail_text=getattr(concept, "thumbnail_text", "") or room.script.title, log=room.log)


class TeeCosts:
    """A CostLog-compatible sink that also logs every call to the run's ledger (as `<prefix>.<agent>`), so the
    run's budget sees the room's model spend (it used to reach only studio.db)."""

    def __init__(self, costs, ledger, prefix: str):
        self.costs, self.ledger, self.prefix = costs, ledger, prefix

    def log(self, *, agent: str, **kw) -> None:
        self.costs.log(agent=agent, **kw)
        if self.ledger is not None:
            self.ledger.log(agent=f"{self.prefix}.{agent}", **{k: v for k, v in kw.items()
                                                               if k in ("provider", "model", "usd", "video_id")})

    def __getattr__(self, name):
        return getattr(self.costs, name)


def forward_costs(src: Path, ledger, work: Path, prefix: str) -> int:
    """Rows of another StageLedger file not yet copied into the run's ledger (a marker in `work` counts them, so a
    rerun copies only new rows). Returns how many were copied."""
    if ledger is None or not src.exists():
        return 0
    rows = [json.loads(x) for x in src.read_text(errors="replace").splitlines() if x.strip().startswith("{")]
    mark = work / f"forwarded_{prefix.replace('.', '_')}.json"
    done = json.loads(mark.read_text()).get("n", 0) if mark.exists() else 0
    for r in rows[done:]:
        ledger.log(agent=f"{prefix}.{r.get('agent', 'unknown')}", model=r.get("model"), usd=float(r.get("usd") or 0))
    atomic_write_text(mark, json.dumps({"n": len(rows)}))
    return len(rows) - done


class Backend(Stage):
    name = "backend"
    version = "1"
    needs = {"room": RoomOut}
    output = BackendOut
    paid = True
    contract = "DirectedScript -> voice, director's shot list, assets, sound, render plan, video, final QC"

    def run(self, ctx):
        from .. import backend
        bible_path, _ = _bible(ctx)
        room: RoomOut = ctx.inputs["room"]
        plan_only = bool(ctx.overrides.get("plan_only"))
        vdir = ctx.run_dir / "videos" / room.video_id
        summary = backend.run(vdir, bible_path, ctx.run_dir, budget_usd=float(ctx.overrides.get("budget_usd", 25.0)),
                              shotlist_mode="director", plan_only=plan_only) or {}
        f = atomic_write_text(ctx.work / "backend_summary.json", json.dumps(summary, indent=2, default=str))
        video = vdir / f"{room.video_id}.mp4"
        return BackendOut(summary=ctx.artifact(f), plan_only=plan_only, qc_passed=summary.get("qc_passed"),
                          video=ctx.artifact(video) if not plan_only and video.is_file() else None)


class Thumbnails(Stage):
    name = "thumbnails"
    version = "1"
    needs = {"room": RoomOut, "backend": BackendOut}
    output = ThumbsOut
    contract = "the video's best licensed pictures -> branded, phone-size-QC'd thumbnail options (ledgered)"

    def run(self, ctx):
        from ..db import connect
        from ..ledger import RightsLedger
        from ..make import brand_thumbnails
        _, bible = _bible(ctx)
        room: RoomOut = ctx.inputs["room"]
        res = brand_thumbnails(ctx.run_dir, room.video_id, bible, room.thumbnail_text,
                               RightsLedger(connect(ctx.run_dir / "studio.db")), title=room.title)
        f = atomic_write_text(ctx.work / "thumbnails.json", json.dumps(res, indent=2, default=str))
        return ThumbsOut(results=ctx.artifact(f), files=[ctx.artifact(r["path"]) for r in res if Path(r["path"]).is_file()])


class Review(Stage):
    """The run's verdict: LOCKED only when the back end's final QC passed."""
    name = "review"
    version = "1"
    needs = {"backend": BackendOut, "thumbnails": ThumbsOut}
    output = StageOutput
    contract = "final QC verdict"

    def run(self, ctx):
        be: BackendOut = ctx.inputs["backend"]
        if be.plan_only:
            return StageOutput(status=BLOCKED, reasons=["plan only: no video was rendered (run without --plan-only)"])
        if be.qc_passed:
            return StageOutput()
        summary = json.loads(ctx.path(be.summary).read_text())
        issues = [f"[{i.get('severity', '?')}] {i.get('check', '?')}: {i.get('message', '')}"[:300]
                  for i in summary.get("qc_issues", [])]
        return StageOutput(status=NEEDS_REPAIR, reasons=["final QC failed"] + issues[:20])


MAKE_STAGES = ("room", "backend", "thumbnails", "review")


def make_dag(llm: Any = None) -> DAG:
    return DAG([Room(llm), Backend(), Thumbnails(), Review()])


def make_overrides(topic: str, bible: Path, *, video_id: str = "v-0001", plan_only: bool = False,
                   budget_usd: float = 25.0, engine: str | None = None) -> dict:
    """The run's overrides. Everything that changes a stage's output is in its overrides, so it is in its key:
    the topic (as a hash), the bible (path and content hash), the engine, the media budget, plan_only."""
    bible = Path(bible).resolve()
    common = {"bible": str(bible), "bible_sha": file_sha(bible), "video_id": video_id}
    engine = engine or os.environ.get("STUDIO_SCRIPT_ENGINE", "story")
    return {"stages": {"room": {**common, "engine": engine, "topic_sha": content_key(topic)[:16]},
                       "backend": {**common, "budget_usd": float(budget_usd), "plan_only": bool(plan_only)},
                       "thumbnails": dict(common)}}


def run_make(topic: str, bible: Path, out: Path, *, video_id: str = "v-0001", plan_only: bool = False,
             budget_usd: float = 25.0, engine: str | None = None, llm: Any = None, targets: list[str] | None = None,
             from_stage: str | None = None, say=print) -> tuple[RunResult, RunStore]:
    """Create (or resume) the run at `out` and run the make pipeline. plan_only stops after the thumbnails (READY)."""
    out = Path(out).resolve()
    ov = make_overrides(topic, bible, video_id=video_id, plan_only=plan_only, budget_usd=budget_usd, engine=engine)
    store = RunStore.create(topic, run_id=out.name, root=out.parent, overrides=ov)
    if store.meta().get("topic") != topic:  # the same --out with a new topic: the room's key changes with it
        meta = store.meta()
        meta["topic"] = topic
        store.write_meta(meta)
    if targets is None and plan_only:
        targets = ["thumbnails"]
    res = Orchestrator(make_dag(llm), store, ov, say=say).run(targets=targets, from_stage=from_stage)
    return res, store


def load_output(store: RunStore, stage: str, typ: type[StageOutput]) -> StageOutput | None:
    rec = store.record(stage)
    try:
        return typ.model_validate(rec["output"]) if rec else None
    except Exception:  # noqa: BLE001 - an unreadable output reads as "not made"
        return None


__all__ = ["Room", "Backend", "Thumbnails", "Review", "MAKE_STAGES", "make_dag", "make_overrides", "run_make",
           "load_output", "FINAL"]
