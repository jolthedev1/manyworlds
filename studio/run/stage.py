"""A stage of `studio run`: typed inputs, a typed output, a version, and the config that decides its key.

    class Voice(Stage):
        name = "tts"
        version = "1"                       # bump when the code's output would change for the same inputs
        needs = {"story": StoryOut}         # upstream stage -> the output type this stage reads
        wants = {"factcheck": FactGateOut}  # optional upstream: used when that stage is in the run
        output = VoiceOut
        paid = True                         # spends money: refused when its budget is spent

        def run(self, ctx: StageContext) -> VoiceOut: ...

The orchestrator keys a stage by sha256(name, version, config(), the stage's overrides, the upstream outputs it
reads, the send-back issues attached to it). Same key and intact artifacts: the stage is skipped. A stage that is
still being built raises NotBuilt (the run ends BLOCKED with the stage's contract in the reason), unless the
overrides `provide` its output.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar

from .contracts import Artifact, SendBack, StageOutput

log = logging.getLogger("studio.run")


class NotBuilt(RuntimeError):
    """The stage is a stub: its contract exists, its implementation does not yet."""


class StageFailed(RuntimeError):
    """A stage cannot produce its output from these inputs (a missing file, an invalid spec). Ends BLOCKED."""


@dataclass
class StageContext:
    run_dir: Path
    stage: str
    work: Path
    inputs: dict[str, StageOutput]
    overrides: dict[str, Any] = field(default_factory=dict)
    issues: list[SendBack] = field(default_factory=list)
    previous: StageOutput | None = None
    attempt: int = 1
    topic: str = ""
    ledger: Any = None
    say: Any = print
    event: Any = None  # event(name, **fields): appends to the run's events.jsonl (the orchestrator sets it)
    allow_fallbacks: bool = False  # the run's `allow_fallbacks` (a stage's own `allow_fallback` is in overrides)

    def record(self, name: str, **fields) -> None:
        if self.event is not None:
            self.event(name, stage=self.stage, **fields)

    def fallback_allowed(self) -> bool:
        """A stage may take a path other than the one it was asked for only when the overrides say so."""
        return bool(self.overrides.get("allow_fallback") or self.allow_fallbacks)

    def artifact(self, path: Path | str) -> Artifact:
        return Artifact.of(Path(path), self.run_dir)

    def path(self, a: Artifact | str | None) -> Path | None:
        if a is None:
            return None
        if isinstance(a, Artifact):
            return a.resolve(self.run_dir)
        p = Path(a)
        return p if p.is_absolute() else self.run_dir / p

    def input(self, name: str) -> StageOutput | None:
        return self.inputs.get(name)


class Stage:
    name: ClassVar[str] = ""
    version: ClassVar[str] = "1"
    needs: ClassVar[dict[str, type[StageOutput]]] = {}
    wants: ClassVar[dict[str, type[StageOutput]]] = {}
    output: ClassVar[type[StageOutput]] = StageOutput
    paid: ClassVar[bool] = False
    contract: ClassVar[str] = ""  # one line, shown when the stage is a stub
    # override keys that name files the stage WRITES (a registry, a cache), not inputs: left out of its key, or
    # the stage's own write would change its key and make every resume pay again
    state_overrides: ClassVar[frozenset[str]] = frozenset()

    def config(self) -> dict:
        """Settings (env, models, versions of external tools) that change the output for the same inputs."""
        return {}

    def key_extra(self, inputs: dict[str, StageOutput], run_dir: Path) -> dict:
        """Inputs the stage reads that its upstream outputs do not carry (files under a directory an output only
        names, say): their content enters the stage's key, so a change to them reruns it."""
        return {}

    def run(self, ctx: StageContext) -> StageOutput:
        raise NotBuilt(f"{self.name}: not built yet. Contract: {self.contract or self.output.__name__}")

    def __repr__(self) -> str:
        return f"<stage {self.name} v{self.version}>"


class Stub(Stage):
    """A stage that is still being built: declares its contract and raises NotBuilt."""
