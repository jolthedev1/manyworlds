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

import errno
import fcntl
import json
import logging
import os
import re
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from ..cache import ROOT, atomic_write_text

log = logging.getLogger("studio.run")


def runs_root() -> Path:
    return Path(os.environ.get("STUDIO_RUNS_DIR") or ROOT / "runs")


def slug(s: str, n: int = 48) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")
    return s[:n].rstrip("_") or "run"


class RunLocked(RuntimeError):
    """Another orchestrator (another process) holds this run."""


def disk_full(e: BaseException) -> bool:
    return isinstance(e, OSError) and e.errno in (errno.ENOSPC, errno.EDQUOT)


def _read_json(f: Path, what: str) -> Any:
    """A JSON file of the run's bookkeeping, or None when it is missing or unreadable (logged, never a crash)."""
    try:
        return json.loads(f.read_text())
    except FileNotFoundError:
        return None
    except (ValueError, UnicodeDecodeError, OSError) as e:
        log.warning("run store: %s %s is unreadable (%s); treated as missing", what, f, e)
        return None


class RunStore:
    def __init__(self, run_dir: Path):
        self.dir = Path(run_dir)
        self._lock_depth = 0
        self._lock_fh = None

    # ---- create / open
    @classmethod
    def create(cls, topic: str, *, run_id: str | None = None, root: Path | None = None,
               overrides: dict | None = None) -> "RunStore":
        root = Path(root or runs_root())
        rid = run_id or slug(topic)
        st = cls(root / rid)
        if (st.dir / "run.json").exists():
            try:
                meta = st.meta()
            except FileNotFoundError:  # corrupt run.json: rewrite it from what we know (stage outputs are kept)
                meta = {"run_id": rid, "topic": topic, "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                        "overrides": overrides or {}, "recovered": True}
                st.write_meta(meta)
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
        m = _read_json(self.dir / "run.json", "run meta")
        if not isinstance(m, dict):
            raise FileNotFoundError(f"{self.dir / 'run.json'} is missing or corrupt: recreate the run "
                                    "(python -m studio run <topic>) or restore run.json")
        return m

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
        """flock on <run>/.lock, held for the run; re-entrant on this instance (the CLI holds it around its own
        writes to run.json and the orchestrator's run). The kernel drops it when the process dies, SIGKILL too.
        The holder's pid is written after the lock is taken, so a loser can name it and never truncates it."""
        if self._lock_depth:
            self._lock_depth += 1
            try:
                yield
            finally:
                self._lock_depth -= 1
            return
        self.dir.mkdir(parents=True, exist_ok=True)
        f = (self.dir / ".lock").open("a+")
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as e:
            f.seek(0)
            holder = f.read().strip()
            f.close()
            raise RunLocked(f"another orchestrator (pid {holder or '?'}) is running {self.dir}; this one did not "
                            "start. Wait for it to finish, or check `--status`") from e
        try:
            f.seek(0)
            f.truncate()
            f.write(str(os.getpid()))
            f.flush()
        except OSError:  # a full disk must not stop the run from taking its own lock
            pass
        self._lock_depth, self._lock_fh = 1, f
        try:
            yield
        finally:
            self._lock_depth, self._lock_fh = 0, None
            fcntl.flock(f, fcntl.LOCK_UN)
            f.close()

    def sweep(self) -> list[Path]:
        """Remove temp files a killed process left mid-write (`.<name>.<pid>.<tid>.tmp`, `.<name>.tmp.<ext>`). Only
        under the lock: no other writer is alive in this run, so every temp file is debris."""
        gone = []
        for p in self.dir.rglob(".*"):
            if p.is_file() and (p.name.endswith(".tmp") or ".tmp." in p.name):
                try:
                    p.unlink()
                    gone.append(p)
                except OSError:
                    pass
        return gone

    # ---- stages
    def stage_dir(self, stage: str) -> Path:
        return self.dir / "stages" / stage

    def work_dir(self, stage: str) -> Path:
        p = self.stage_dir(stage) / "work"
        p.mkdir(parents=True, exist_ok=True)
        return p

    def record(self, stage: str) -> dict | None:
        """The stage's saved output record, or None when there is none or it is corrupt (bit rot, a hand edit):
        a stage without a readable record simply runs again."""
        rec = _read_json(self.stage_dir(stage) / "output.json", f"{stage} output")
        if not isinstance(rec, dict) or not isinstance(rec.get("key"), str) or not isinstance(rec.get("output"), dict):
            return None
        return rec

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
        rec = self.record(stage)
        if rec is None:  # unreadable: keep the bytes for a post-mortem, they are no use as an output
            f.replace(h / f"output-{n:03d}.corrupt")
            return True
        rec["superseded"] = why
        atomic_write_text(h / f"output-{n:03d}.json", json.dumps(rec, indent=1))
        f.unlink()
        return True

    def write_error(self, stage: str, text: str) -> None:
        atomic_write_text(self.stage_dir(stage) / "error.txt", text)

    # ---- send-backs
    def sendbacks(self) -> dict[str, Any]:
        sb = _read_json(self.dir / "sendbacks.json", "send-backs")
        if not isinstance(sb, dict) or not isinstance(sb.get("stages"), dict):
            return {"iterations": 0, "stages": {}, "log": []}
        return {"iterations": int(sb.get("iterations") or 0), "stages": sb["stages"], "log": list(sb.get("log") or [])}

    def write_sendbacks(self, sb: dict) -> None:
        atomic_write_text(self.dir / "sendbacks.json", json.dumps(sb, indent=1))

    # ---- events and status
    def event(self, kind: str, **data) -> None:
        """Append to the event log. Best effort: the log is for people, so a full disk loses a line, not the run.
        A line torn by a kill is closed first, so it never swallows the next one."""
        row = {"t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": kind, **data}
        f = self.dir / "events.jsonl"
        try:
            torn = f.exists() and f.stat().st_size > 0 and f.read_bytes()[-1:] != b"\n"
            with f.open("a") as fh:
                fh.write(("\n" if torn else "") + json.dumps(row, default=str) + "\n")
                fh.flush()
                os.fsync(fh.fileno())
        except OSError as e:
            log.warning("run store: event %s not logged (%s)", kind, e)

    def events(self) -> list[dict]:
        f = self.dir / "events.jsonl"
        if not f.exists():
            return []
        out = []
        for x in f.read_text(errors="replace").splitlines():
            try:
                row = json.loads(x) if x.strip() else None
            except ValueError:  # a line torn by a kill
                continue
            if isinstance(row, dict):
                out.append(row)
        return out

    def status(self) -> dict | None:
        st = _read_json(self.dir / "status.json", "status")
        return st if isinstance(st, dict) else None
