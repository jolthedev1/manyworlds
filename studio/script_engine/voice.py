"""Table read: hear the script before the picture is built.

Pluggable on purpose: the TTS provider is being upgraded elsewhere, and a table read costs money, so the
engine never calls a voice on its own. The default reader estimates timing from the words per minute.
To hear it, pass any object with `read(text, out_dir) -> TableReadResult` (wrap the studio's voice
provider), and the engine will write the audio path and the measured runtime into its report.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol


@dataclass
class TableReadResult:
    seconds: float
    audio: str | None = None  # path to the rendered read, relative to the output directory
    notes: list[str] = field(default_factory=list)
    measured: bool = False  # True when a real voice produced the timing


class TableReader(Protocol):
    def read(self, text: str, out_dir: Path) -> TableReadResult: ...


class EstimateReader:
    """No audio: runtime from words per minute, plus a pause allowance per paragraph break."""

    def __init__(self, wpm: int, pause_s: float = 0.5):
        self.wpm, self.pause_s = wpm, pause_s

    def read(self, text: str, out_dir: Path) -> TableReadResult:
        words = len(text.split())
        paras = max(0, text.strip().count("\n\n"))
        s = words * 60.0 / self.wpm + paras * self.pause_s
        return TableReadResult(seconds=round(s, 1), notes=[f"estimate: {words} words at {self.wpm} wpm + "
                                                          f"{paras} paragraph pauses of {self.pause_s}s"])


class CallableReader:
    """Adapter for any `synthesize(text, wav_path) -> seconds` function (e.g. the studio's TTS provider)."""

    def __init__(self, synthesize: Callable[[str, Path], float], name: str = "table_read.wav"):
        self.synthesize, self.name = synthesize, name

    def read(self, text: str, out_dir: Path) -> TableReadResult:
        wav = Path(out_dir) / self.name
        secs = float(self.synthesize(text, wav))
        return TableReadResult(seconds=round(secs, 1), audio=wav.name, measured=True)
