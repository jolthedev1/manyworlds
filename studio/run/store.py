"""The run store: one isolated directory per run, everything a resume needs, written atomically.

    <runs>/<run_id>/
      run.json                   topic, overrides, budget, iteration limit, created
      stages/<stage>/output.json {key, output, finished, seconds, attempt}: the stage's typed output
      stages/<stage>/work/       the stage's private working directory (its own checkpoints live here)
      stages/<stage>/error.txt   the traceback of the last crash, if any
      stages/<stage>/history/    outputs superseded by --from or a send-back
      sendbacks.json             QC issues attached to stages, and the iteration count
      events.jsonl               append-only log (start, skip, done, stop, send-back)
      costs.jsonl                every model call's cost (script_engine.runtime.StageLedger)
      status.json, STATUS.md     the one status a person reads first
      public/                    this run's renderer public dir (media staged by the plan stage)

Nothing is shared between runs: two runs never write the same file. Runs live under STUDIO_RUNS_DIR
(default <repo>/runs, git-ignored).
"""

from __future__ import annotations

import fcntl
import json
import os
import re
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from ..cache import ROOT, atomic_write_text


def runs_root() -> Path:
    return Path(os.environ.get("STUDIO_RUNS_DIR") or ROOT / "runs")


def slug(s: str, n: int = 48) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")
    return s[:n].rstrip("_") or "run"


class RunLocked(RuntimeError):
    pass


class RunStore:
    def __init__(self, run_dir: Path):
        self.dir = Path(run_dir)

    # ---- create / open
    @classmethod
    def create(cls, topic: str, *, run_id: str | None = None, root: Path | None = None,
               overrides: dict | None = None) -> "RunStore":
        root = Path(root or runs_root())
        rid = run_id or slug(topic)
        st = cls(root / rid)
        if (st.dir / "run.json").exists():
            meta = st.meta()
            if overrides is not None and overrides != meta.get("overrides"):
                meta["overrides"] = overrides
                st.write_meta(meta)
            return st
        st.dir.mkdir(parents=True, exist_ok=True)
        st.write_meta({"run_id": rid, "topic": topic, "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                       "overrides": overrides or {}})
        return st

    @classmethod
    def open(cls, run_dir: Path) -> "RunStore":
        st = cls(run_dir)
        if not (st.dir / "run.json").exists():
            raise FileNotFoundError(f"{run_dir} is not a run directory (no run.json)")
        return st

    def meta(self) -> dict:
        return json.loads((self.dir / "run.json").read_text())

    def write_meta(self, meta: dict) -> None:
        atomic_write_text(self.dir / "run.json", json.dumps(meta, indent=1))

    @property
    def run_id(self) -> str:
        return self.meta()["run_id"]

    @property
    def public_dir(self) -> Path:
        p = self.dir / "public"
        p.mkdir(parents=True, exist_ok=True)
        return p

    # ---- one orchestrator per run at a time
    @contextmanager
    def lock(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        f = (self.dir / ".lock").open("w")
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as e:
            f.close()
            raise RunLocked(f"another orchestrator is running {self.dir}") from e
        try:
            f.write(str(os.getpid()))
            f.flush()
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)
            f.close()

    # ---- stages
    def stage_dir(self, stage: str) -> Path:
        return self.dir / "stages" / stage

    def work_dir(self, stage: str) -> Path:
        p = self.stage_dir(stage) / "work"
        p.mkdir(parents=True, exist_ok=True)
        return p

    def record(self, stage: str) -> dict | None:
        f = self.stage_dir(stage) / "output.json"
        if not f.exists():
            return None
        try:
            return json.loads(f.read_text())
        except ValueError:  # cannot happen with atomic writes; treat as not done
            return None

    def save(self, stage: str, key: str, output: dict, *, seconds: float, attempt: int, provided: bool = False) -> None:
        rec = {"key": key, "output": output, "finished": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "seconds": round(seconds, 2), "attempt": attempt, "provided": provided}
        atomic_write_text(self.stage_dir(stage) / "output.json", json.dumps(rec, indent=1))

    def supersede(self, stage: str, why: str) -> bool:
        """Move a stage's output to history (it will rerun). True if there was one."""
        f = self.stage_dir(stage) / "output.json"
        if not f.exists():
            return False
        h = self.stage_dir(stage) / "history"
        h.mkdir(parents=True, exist_ok=True)
        n = len(list(h.glob("output-*.json"))) + 1
        rec = json.loads(f.read_text())
        rec["superseded"] = why
        atomic_write_text(h / f"output-{n:03d}.json", json.dumps(rec, indent=1))
        f.unlink()
        return True

    def write_error(self, stage: str, text: str) -> None:
        atomic_write_text(self.stage_dir(stage) / "error.txt", text)

    # ---- send-backs
    def sendbacks(self) -> dict[str, Any]:
        f = self.dir / "sendbacks.json"
        if not f.exists():
            return {"iterations": 0, "stages": {}, "log": []}
        return json.loads(f.read_text())

    def write_sendbacks(self, sb: dict) -> None:
        atomic_write_text(self.dir / "sendbacks.json", json.dumps(sb, indent=1))

    # ---- events and status
    def event(self, kind: str, **data) -> None:
        row = {"t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": kind, **data}
        with (self.dir / "events.jsonl").open("a") as f:
            f.write(json.dumps(row, default=str) + "\n")
            f.flush()
            os.fsync(f.fileno())

    def events(self) -> list[dict]:
        f = self.dir / "events.jsonl"
        return [json.loads(x) for x in f.read_text().splitlines() if x.strip()] if f.exists() else []

    def status(self) -> dict | None:
        f = self.dir / "status.json"
        return json.loads(f.read_text()) if f.exists() else None
