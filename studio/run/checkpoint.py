"""Atomic checkpoints: the one persistence pattern every stage uses.

Generalised from script_engine.runtime.Checkpoint (which now is this class). A step's output is saved as JSON
under <out>/state/<stage>/<step>.json the moment it exists, written to a temporary file and renamed, so a
process killed mid-write (a container restart) never leaves half a checkpoint. A rerun loads it instead of
paying again. `keyed_step` adds an input key: the saved value is reused only while the inputs that made it are
unchanged, so a checkpoint can never go stale silently.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Callable, TypeVar

from pydantic import BaseModel

from ..cache import atomic_write_text

log = logging.getLogger("studio.run")
M = TypeVar("M", bound=BaseModel)


class Checkpoint:
    def __init__(self, out: Path, stage: str):
        self.out = Path(out)
        self.dir = self.out / "state" / stage
        self.dir.mkdir(parents=True, exist_ok=True)

    def path(self, name: str) -> Path:
        return self.dir / f"{name}.json"

    def has(self, name: str) -> bool:
        return self.path(name).exists()

    def step(self, name: str, schema: type[M], fn: Callable[[], M]) -> M:
        f = self.path(name)
        if f.exists():
            try:
                return schema.model_validate_json(f.read_text())
            except Exception:  # a half-written file from a killed run (pre-atomic): redo the step
                log.warning("checkpoint %s unreadable; redoing", f)
        r = fn()
        atomic_write_text(f, r.model_dump_json(indent=1))  # a restart never sees half a checkpoint
        return r

    def keyed_step(self, name: str, key: str, schema: type[M], fn: Callable[[], M]) -> M:
        """Like step(), but the saved value carries `key` and is redone when the key differs."""
        f = self.path(name)
        if f.exists():
            try:
                d = json.loads(f.read_text())
                if d.get("key") == key:
                    return schema.model_validate(d["value"])
            except Exception:  # noqa: BLE001 - unreadable: redo
                log.warning("checkpoint %s unreadable; redoing", f)
        r = fn()
        atomic_write_text(f, json.dumps({"key": key, "value": r.model_dump(mode="json")}, indent=1))
        return r

    def write(self, rel: str, content: str) -> Path:
        return atomic_write_text(self.out / rel, content.rstrip() + "\n")
