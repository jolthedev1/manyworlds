"""The one orchestrator: runs a stage DAG over a run store, resumes, and executes QC send-backs.

    dag = DAG([Angle(), Story(), FactGate(), ...])
    result = Orchestrator(dag, RunStore.create("topic"), overrides).run()
    result.status   # LOCKED | BLOCKED | NEEDS_REPAIR | BUDGET_EXHAUSTED (| READY when only some stages were asked for)

Per stage, in topological order:
1. Inputs: the outputs of its `needs` (and of its `wants` that are in the run).
2. Key: sha256(name, version, config, the stage's overrides, the inputs, the send-back issues attached to it).
3. Same key as the saved output and every artifact intact: SKIP (this is the resume after a container kill).
   Overrides may `provide` a stage's output (a person's hand-made plan, an existing script): it is validated
   against the stage's output type and saved like a stage result; the stages upstream of it are not needed.
4. Otherwise RUN it with a StageContext (its own work dir, the inputs, the issues, the ledger), validate the
   output type and its artifacts, save it atomically.
5. A non-READY status stops the run with that status. Issues with `send_back_to` (severity above advisory, a
   stage in the DAG) are attached to that stage and the loop restarts from it: the stage reruns with the issues
   (its key changed), then everything downstream. At most `max_iterations` send-back rounds per run, and none once
   the run's budget is spent; past that the run ends NEEDS_REPAIR (or BUDGET_EXHAUSTED) listing the issues.
"""

from __future__ import annotations

import json
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path

from ..cache import content_key
from .contracts import (BLOCKED, BUDGET_EXHAUSTED, EXIT, LOCKED, MEANING, NEEDS_REPAIR, READY, Artifact, SendBack,
                        StageOutput)
from .stage import NotBuilt, Stage, StageContext, StageFailed
from .store import RunLocked, RunStore, disk_full

DEFAULT_MAX_ITERATIONS = 2
# A saved output with one of these statuses is final for its key: a resume reuses it. BLOCKED and
# BUDGET_EXHAUSTED outputs say "not now" (a refused host, an empty budget), so a resume runs the stage again.
REUSABLE = (READY, LOCKED, NEEDS_REPAIR)
DEFAULT_TOTAL_BUDGET = 6.0
ROUTED = ("blocker", "major")  # severities a send-back is executed for (minor and advisory are reported)


class DAG:
    def __init__(self, stages: list[Stage]):
        self.stages = {s.name: s for s in stages}
        if len(self.stages) != len(stages):
            raise ValueError("duplicate stage names")
        for s in stages:
            for dep, typ in {**s.needs, **s.wants}.items():
                if dep not in self.stages:
                    raise ValueError(f"{s.name} needs unknown stage {dep!r}")
                out = self.stages[dep].output
                if not issubclass(out, typ):
                    raise TypeError(f"{s.name} reads {dep} as {typ.__name__}, but {dep} produces {out.__name__}")
        self.order = self._topo()

    def _topo(self) -> list[str]:
        seen, order = set(), []

        def visit(n: str, stack: tuple = ()):
            if n in stack:
                raise ValueError(f"cycle: {' -> '.join(stack + (n,))}")
            if n in seen:
                return
            s = self.stages[n]
            for d in [*s.needs, *s.wants]:
                visit(d, stack + (n,))
            seen.add(n)
            order.append(n)
        for n in self.stages:  # declaration order breaks ties
            visit(n)
        return order

    def descendants(self, name: str) -> set[str]:
        out = {name}
        changed = True
        while changed:
            changed = False
            for s in self.stages.values():
                if s.name not in out and any(d in out for d in [*s.needs, *s.wants]):
                    out.add(s.name)
                    changed = True
        return out

    def required(self, targets: list[str], provided: set[str]) -> set[str]:
        """Stages needed to produce `targets`; a provided stage needs nothing upstream."""
        need: set[str] = set()

        def visit(n: str):
            if n in need:
                return
            need.add(n)
            if n in provided:
                return
            for d in self.stages[n].needs:
                visit(d)
        for t in targets:
            visit(t)
        return need


@dataclass
class RunResult:
    status: str
    reasons: list[str]
    stage: str
    table: list[dict] = field(default_factory=list)
    spend: dict = field(default_factory=dict)

    @property
    def exit_code(self) -> int:
        return EXIT.get(self.status, 1)


def _provided_output(stage: Stage, value: dict, run_dir: Path) -> StageOutput:
    """A person's hand-made output: plain paths become Artifacts (hashed now), then the stage's type validates it."""
    fields = stage.output.model_fields
    data = dict(value)
    for k, v in list(data.items()):
        if k not in fields:
            continue
        ann = str(fields[k].annotation)
        if "Artifact" in ann and isinstance(v, str):
            data[k] = Artifact.of(_abs(v, run_dir), run_dir).model_dump()
        elif "Artifact" in ann and isinstance(v, list):
            data[k] = [Artifact.of(_abs(x, run_dir), run_dir).model_dump() if isinstance(x, str) else x for x in v]
    return stage.output.model_validate(data)


def _abs(p: str, run_dir: Path) -> Path:
    q = Path(p).expanduser()
    return q if q.is_absolute() else (run_dir / q)


class Orchestrator:
    def __init__(self, dag: DAG, store: RunStore, overrides: dict | None = None, *, ledger=None, say=print):
        self.dag, self.store = dag, store
        self.ov = overrides if overrides is not None else store.meta().get("overrides", {})
        self.say = say
        self.max_iterations = int(self.ov.get("max_iterations", DEFAULT_MAX_ITERATIONS))
        self.ledger = ledger or self._ledger()
        self.table: dict[str, dict] = {}

    def _ledger(self):
        from ..script_engine.runtime import StageLedger
        b = self.ov.get("budget", {})
        caps = dict(b.get("caps", {}))
        return StageLedger(self.store.dir / "costs.jsonl", caps, float(b.get("total", DEFAULT_TOTAL_BUDGET)))

    # ---- helpers
    def stage_ov(self, name: str) -> dict:
        return dict((self.ov.get("stages") or {}).get(name) or {})

    def provided(self) -> set[str]:
        return {n for n in self.dag.stages if "provide" in self.stage_ov(n)}

    def key(self, stage: Stage, inputs: dict[str, StageOutput], issues: list[dict]) -> str:
        return content_key("stage", stage.name, stage.version, json.dumps(stage.config(), sort_keys=True, default=str),
                           json.dumps(self.stage_ov(stage.name), sort_keys=True, default=str),
                           json.dumps({k: v.model_dump(mode="json") for k, v in sorted(inputs.items())}, sort_keys=True),
                           json.dumps(issues, sort_keys=True))

    def _load(self, name: str) -> StageOutput | None:
        rec = self.store.record(name)
        if rec is None:
            return None
        try:
            return self.dag.stages[name].output.model_validate(rec["output"])
        except Exception:  # noqa: BLE001 - an output from an older contract: rerun
            return None

    # ---- the run
    def run(self, targets: list[str] | None = None, from_stage: str | None = None) -> RunResult:
        """Run (or resume) under the run's lock. If another orchestrator holds it, nothing is touched and the
        result is BLOCKED with the holder's pid (status files are the holder's to write)."""
        try:
            with self.store.lock():
                swept = self.store.sweep()
                if swept:
                    self.store.event("swept", files=[str(p.relative_to(self.store.dir)) for p in swept])
                return self._run(targets, from_stage)
        except RunLocked as e:
            self.say(f"[run] {e}")
            return RunResult(BLOCKED, [str(e)], "")

    def _run(self, targets, from_stage) -> RunResult:
        targets = list(targets or self.ov.get("targets") or [self.dag.order[-1]])
        for t in targets + ([from_stage] if from_stage else []):
            if t not in self.dag.stages:
                raise ValueError(f"unknown stage {t!r}; stages: {', '.join(self.dag.order)}")
        provided = self.provided()
        active = self.dag.required(targets, provided)
        if from_stage:
            for n in self.dag.descendants(from_stage):
                if self.store.supersede(n, f"--from {from_stage}"):
                    self.store.event("superseded", stage=n, why=f"--from {from_stage}")
        self.store.event("run", targets=targets, from_stage=from_stage, active=sorted(active))
        meta = self.store.meta()
        topic = meta.get("topic", "")
        while True:
            restart = False
            outputs: dict[str, StageOutput] = {}
            sb = self.store.sendbacks()
            for name in self.dag.order:
                if name not in active:
                    continue
                stage = self.dag.stages[name]
                if name in provided:  # a hand-made output reads nothing upstream
                    inputs = {}
                else:
                    inputs = {d: outputs[d] for d in stage.needs}
                    inputs |= {d: outputs[d] for d in stage.wants if d in outputs}
                issues = sb["stages"].get(name, [])
                key = self.key(stage, inputs, issues)
                rec = self.store.record(name)
                prev = self._load(name)
                if rec and rec.get("key") == key and prev is not None and prev.status in REUSABLE and all(
                        a.intact(self.store.dir) for a in prev.artifacts()):
                    out = prev
                    self.table[name] = {"stage": name, "state": "provided" if rec.get("provided") else "cached",
                                        "seconds": rec.get("seconds", 0), "key": key[:10], "status": out.status}
                    self.store.event("skip", stage=name, key=key[:16])
                else:
                    res = self._execute(stage, key, inputs, issues, prev, rec, topic)
                    if isinstance(res, RunResult):
                        return res
                    out = res
                outputs[name] = out
                if out.status != READY:
                    return self._finish(out.status, out.reasons or [f"{name} returned {out.status}"], name)
                routed = [i for i in out.issues if i.send_back_to and i.severity in ROUTED]
                if routed:
                    stop = self._send_back(name, routed, sb, active)
                    if stop is not None:
                        return stop
                    restart = True
                    break
            if not restart:
                break
        done_all = self.dag.order[-1] in active  # the final stage ran: the whole video is made and checked
        return self._finish(LOCKED if done_all else READY, [], self.dag.order[-1] if done_all else targets[-1])

    def _execute(self, stage: Stage, key: str, inputs, issues, prev, rec, topic):
        name = stage.name
        sov = self.stage_ov(name)
        attempt = (rec or {}).get("attempt", 0) + 1 if prev is not None else 1
        t0 = time.time()
        if "provide" in sov:
            try:
                out = _provided_output(stage, sov["provide"], self.store.dir)
            except Exception as e:  # noqa: BLE001 - a bad override is the person's to fix
                return self._finish(BLOCKED, [f"{name}: provided output is invalid: {str(e)[:400]}"], name)
            try:
                self.store.save(name, key, out.model_dump(mode="json"), seconds=0.0, attempt=attempt, provided=True)
            except OSError as e:
                return self._stop(name, BLOCKED, _write_failed(name, e), t0)
            self.table[name] = {"stage": name, "state": "provided", "seconds": 0.0, "key": key[:10], "status": out.status}
            self.store.event("provided", stage=name, key=key[:16])
            return out
        if stage.paid and self.ledger.remaining(name) <= 0:
            return self._finish(BUDGET_EXHAUSTED, [f"{name}: budget spent (${self.ledger.spent(name):.2f} of stage, "
                                                   f"${self.ledger.spent():.2f} of ${self.ledger.total_cap:.2f} run)"], name)
        ctx = StageContext(run_dir=self.store.dir, stage=name, work=self.store.work_dir(name), inputs=inputs,
                           overrides={k: v for k, v in sov.items() if k != "provide"},
                           issues=[SendBack.model_validate(i) for i in issues], previous=prev, attempt=attempt,
                           topic=topic, ledger=self.ledger, say=self.say)
        self.say(f"[run] {name}: running (attempt {attempt}" + (f", {len(issues)} send-back issues" if issues else "") + ")")
        self.store.event("start", stage=name, key=key[:16], attempt=attempt, issues=len(issues))
        try:
            out = stage.run(ctx)
            if not isinstance(out, stage.output):
                raise TypeError(f"{name} returned {type(out).__name__}, contract is {stage.output.__name__}")
            missing = [a.path for a in out.artifacts() if not a.intact(self.store.dir)]
            if missing:
                raise StageFailed(f"{name}: output artifacts missing or changed: {missing}")
        except NotBuilt as e:
            return self._stop(name, BLOCKED, str(e), t0)
        except StageFailed as e:
            return self._stop(name, BLOCKED, str(e), t0)
        except Exception as e:  # noqa: BLE001 - every failure ends in one status
            from ..llm import LLMBudgetExceeded, ProviderUnavailable
            from ..script_engine.errors import BudgetExceeded
            from ..script_engine.runtime import PipelineStop
            if isinstance(e, PipelineStop):
                return self._stop(name, e.status, "; ".join(e.reasons), t0)
            cause = _cause(e, (BudgetExceeded, LLMBudgetExceeded, ProviderUnavailable))  # also when wrapped
            if isinstance(cause, (BudgetExceeded, LLMBudgetExceeded)):
                return self._stop(name, BUDGET_EXHAUSTED, f"{name}: {str(cause)[:400]}", t0)
            if isinstance(cause, ProviderUnavailable):
                return self._stop(name, BLOCKED, f"{name}: provider unavailable (HTTP {cause.status or 'none'}, "
                                                 f"gave up after {cause.attempts} attempts): {str(cause)[:300]}; "
                                                 "rerun later to resume from this stage", t0)
            try:
                self.store.write_error(name, traceback.format_exc())
            except OSError:
                pass
            if disk_full(_cause(e, (OSError,))):
                return self._stop(name, BLOCKED, f"{name}: disk full while it ran ({e}); free space and rerun to "
                                                 "resume from this stage", t0)
            return self._stop(name, BLOCKED, f"{name} crashed: {type(e).__name__}: {str(e)[:300]} "
                                             f"(traceback in stages/{name}/error.txt)", t0)
        secs = time.time() - t0
        try:
            self.store.save(name, key, out.model_dump(mode="json"), seconds=secs, attempt=attempt)
        except OSError as e:  # the save is atomic: the previous output (if any) is still there, untouched
            return self._stop(name, BLOCKED, _write_failed(name, e), t0)
        self.table[name] = {"stage": name, "state": "ran", "seconds": round(secs, 1), "key": key[:10], "status": out.status}
        self.store.event("done", stage=name, key=key[:16], seconds=round(secs, 2), status=out.status,
                         issues=len(out.issues))
        return out

    def _stop(self, name, status, reason, t0):
        self.table[name] = {"stage": name, "state": status.lower(), "seconds": round(time.time() - t0, 1),
                            "key": "", "status": status}
        return self._finish(status, [reason], name)

    def _send_back(self, name: str, routed: list[SendBack], sb: dict, active: set[str]) -> RunResult | None:
        unknown = sorted({i.send_back_to for i in routed} - set(self.dag.stages))
        if unknown:
            return self._finish(NEEDS_REPAIR, [f"{name}: issue routed to unknown stage {u}" for u in unknown], name)
        reasons = [f"[{i.severity}] {i.check}: {i.message} (-> {i.send_back_to})" for i in routed]
        fixed = sorted({i.send_back_to for i in routed} & self.provided())
        if fixed:  # a hand-made output cannot be regenerated: the person fixes the provided file
            return self._finish(NEEDS_REPAIR, [f"{', '.join(fixed)} is provided by the overrides; fix the provided "
                                               "output and rerun"] + reasons, name)
        if sb["iterations"] >= self.max_iterations:
            return self._finish(NEEDS_REPAIR, [f"{len(routed)} issue(s) remain after {sb['iterations']} send-back "
                                               f"round(s) (limit {self.max_iterations})"] + reasons, name)
        if self.ledger.spent() >= self.ledger.total_cap:
            return self._finish(BUDGET_EXHAUSTED, ["send-back needed but the run's budget is spent"] + reasons, name)
        new = [i for i in routed if i.model_dump(mode="json") not in sb["stages"].get(i.send_back_to, [])]
        if not new:  # every issue was already sent back and the rerun did not clear it: another round is a no-op
            return self._finish(NEEDS_REPAIR, [f"{len(routed)} issue(s) survived their send-back"] + reasons, name)
        sb["iterations"] += 1
        for i in new:
            sb["stages"].setdefault(i.send_back_to, []).append(i.model_dump(mode="json"))
            active.add(i.send_back_to)
        sb["log"].append({"round": sb["iterations"], "from": name, "issues": [i.model_dump(mode="json") for i in routed]})
        self.store.write_sendbacks(sb)
        targets = sorted({i.send_back_to for i in routed}, key=self.dag.order.index)
        self.store.event("send_back", stage=name, to=targets, round=sb["iterations"], issues=len(routed))
        self.say(f"[run] {name}: {len(routed)} issue(s) sent back to {', '.join(targets)} (round {sb['iterations']} "
                 f"of {self.max_iterations})")
        return None

    def _finish(self, status: str, reasons: list[str], stage: str) -> RunResult:
        from ..cache import all_stats
        spend = self.ledger.summary()
        rows = [self.table.get(n, {"stage": n, "state": "pending", "seconds": 0, "key": "", "status": ""})
                for n in self.dag.order]
        gate = self._fact_gate()
        if gate is not None and (gate["state"] == "SKIPPED" or (status == LOCKED and gate["state"] != "LOCKED")):
            reasons = [f"UNCHECKED: the fact gate {gate['detail']}; the package is marked not for publishing"] + reasons
        st = {"status": status, "reasons": reasons, "stage": stage, "meaning": MEANING.get(status, ""),
              "stages": rows, "spend": spend, "caches": all_stats(),
              "send_backs": self.store.sendbacks().get("iterations", 0)}
        if gate is not None:
            st["fact_gate"] = gate
        from ..cache import atomic_write_text
        try:
            atomic_write_text(self.store.dir / "status.json", json.dumps(st, indent=1, default=str))
            atomic_write_text(self.store.dir / "STATUS.md", render_status(st))
        except OSError as e:  # the result still reaches the caller; the files keep the previous status
            reasons = reasons + [f"status files not written: {e}"]
            self.say(f"[run] could not write the status files: {e}")
        self.store.event("finish", status=status, stage=stage, reasons=reasons[:20])
        return RunResult(status, reasons, stage, rows, spend)


    def _fact_gate(self) -> dict | None:
        """The fact gate's state for the status (pipelines with a `factcheck` stage only)."""
        if "factcheck" not in self.dag.stages:
            return None
        from .pipeline import fact_gate_state
        out = self._load("factcheck")
        return fact_gate_state(out if out is not None and out.status == READY else None)


def _cause(e: BaseException, types: tuple) -> BaseException | None:
    """`e` or the first exception in its cause/context chain that is one of `types` (a provider error re-raised
    by a stage's own wrapper is still a provider error)."""
    seen = set()
    while e is not None and id(e) not in seen:
        if isinstance(e, types):
            return e
        seen.add(id(e))
        e = e.__cause__ or e.__context__
    return None


def _write_failed(name: str, e: OSError) -> str:
    what = "disk full" if disk_full(e) else f"write failed ({type(e).__name__})"
    return (f"{name}: {what} saving its output: {e}. The previous output is kept unchanged; free space and rerun "
            "to resume from this stage")


def render_status(st: dict) -> str:
    L = [f"# STATUS: {st['status']}", "", f"_{st.get('meaning', '')}_ (stage reached: {st['stage']})", ""]
    L += [f"- {r}" for r in st.get("reasons") or []] or ["- no open items"]
    if st.get("fact_gate"):
        L += ["", f"Fact gate: **{st['fact_gate']['state']}** ({st['fact_gate']['detail']})"]
    L += ["", "| stage | state | seconds | key |", "|---|---|---|---|"]
    L += [f"| {r['stage']} | {r['state']} | {r.get('seconds', 0)} | {r.get('key', '')} |" for r in st.get("stages", [])]
    tot = (st.get("spend") or {}).get("total", {})
    L += ["", f"Spend: ${tot.get('spent', 0):.2f} of ${tot.get('cap', 0):.2f}; send-back rounds: {st.get('send_backs', 0)}"]
    return "\n".join(L) + "\n"


def banner(res: RunResult) -> str:
    bar = "=" * 72
    rows = "".join(f"  {r['stage']:<10} {r['state']:<17} {r.get('seconds', 0):>7}s  {r.get('key', '')}\n"
                   for r in res.table)
    return (f"\n{bar}\n  STATUS: {res.status}   (stage reached: {res.stage})\n"
            + "".join(f"  - {r}\n" for r in res.reasons[:12]) + f"{bar}\n{rows}{bar}")
