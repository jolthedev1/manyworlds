"""Audio mix: music ducked under the voice, sound effects, loudness to about -14 LUFS."""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

TARGET_LUFS = -14.0
TRUE_PEAK = -1.0


@dataclass
class SfxPlacement:
    path: Path
    at: float
    gain_db: float


def mix(vo: Path, out: Path, *, music: list[tuple[Path, float, float]] = (), sfx: list[SfxPlacement] = (),
        duration: float | None = None, room_tone: tuple[Path, float] | None = None,
        music_dips: list[tuple[float, float]] = (), dip_db: float = -10.0, duck: dict | None = None) -> Path:
    """music entries are (path, start_seconds, gain_db); music is side-chain ducked by the voice and
    dipped further during deliberate silences; room tone (path, gain_db) loops under everything.
    `duck` sets the side-chain (threshold, ratio, attack ms, release ms); defaults as before."""
    dk = {"threshold": 0.03, "ratio": 8.0, "attack": 20.0, "release": 400.0} | dict(duck or {})
    inputs = ["-i", str(vo)]
    for m, _, _ in music:
        inputs += ["-i", str(m)]
    for s in sfx:
        inputs += ["-i", str(s.path)]
    if room_tone:
        inputs += ["-stream_loop", "-1", "-i", str(room_tone[0])]
    parts, labels = [], []
    parts.append("[0:a]aresample=48000,asplit=2[vo][vokey]")
    if music:
        mus_labels = []
        for k, (_, start, gain) in enumerate(music, start=1):
            parts.append(f"[{k}:a]aresample=48000,volume={gain}dB,adelay={int(start * 1000)}:all=1[m{k}]")
            mus_labels.append(f"[m{k}]")
        parts.append(f"{''.join(mus_labels)}amix=inputs={len(mus_labels)}:normalize=0[mus0]")
        dips = ",".join(f"volume={dip_db}dB:enable='between(t,{a:.3f},{b:.3f})'" for a, b in music_dips)
        parts.append(f"[mus0]{dips or 'anull'}[mus]")
        parts.append(f"[mus][vokey]sidechaincompress=threshold={dk['threshold']:g}:ratio={dk['ratio']:g}:attack={dk['attack']:g}:"
                     f"release={dk['release']:g}:makeup=1[ducked]")
        labels.append("[ducked]")
    else:
        parts.append("[vokey]anullsink")
    base = 1 + len(music)
    for k, s in enumerate(sfx):
        parts.append(f"[{base + k}:a]aresample=48000,volume={s.gain_db}dB,adelay={int(s.at * 1000)}:all=1[s{k}]")
        labels.append(f"[s{k}]")
    if room_tone:
        parts.append(f"[{base + len(sfx)}:a]aresample=48000,volume={room_tone[1]}dB[room]")
        labels.append("[room]")
    parts.append(f"[vo]{''.join(labels)}amix=inputs={1 + len(labels)}:normalize=0:duration=first[pre]")
    parts.append(f"[pre]loudnorm=I={TARGET_LUFS}:TP={TRUE_PEAK}:LRA=11[out]")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(parts), "-map", "[out]",
           "-ar", "48000", "-ac", "2"]
    if duration:
        cmd += ["-t", f"{duration:.3f}"]
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(cmd + [str(out)], check=True)
    return out


def measure_loudness(path: Path) -> dict[str, float]:
    """Integrated loudness (LUFS) and true peak (dBTP) of a file's audio."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af",
                        f"loudnorm=I={TARGET_LUFS}:TP={TRUE_PEAK}:print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True)
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S)
    if not m:
        raise RuntimeError(f"could not measure loudness of {path}")
    d = json.loads(m.group(0))
    return {"lufs": float(d["input_i"]), "true_peak": float(d["input_tp"])}
