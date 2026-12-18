"""Voice director stage: directed script -> voiceover wav + word alignment (words.json).

Two synthesis units:
- "section" (default when the TTS returns word timestamps, e.g. Fish): one call per section,
  so delivery flows naturally; the section's delivery and each line's direction go in as
  inline tags; the directed pause after each line is then made exact by inserting silence
  at the gap between the lines (found from the timestamps).
- "line" (test fallback, e.g. espeak): one call per line; word times inside a line are placed
  by syllable weight.
Timings are then optionally replaced by WhisperX forced alignment (STUDIO_ALIGNER=whisperx).
v1.9 delivery controls (docs/research/VOICE.md): a line's `pace` starts its own synthesis run (native
rate control, else an atempo time-stretch), `beats` become exact silences after a word (plus the
provider's own pause mark), and one `emphasis` word per line goes to providers that can mark it.
Downstream only ever sees the same WordAlignment.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

import os

from ..align import map_to_tokens, whisperx_align
from ..providers.base import TTSProvider
from ..providers.local import SAMPLE_RATE, read_wav, write_wav
from ..schemas.voice import DirectedScript, VoiceQC, Word, WordAlignment
from ..text import tokens

LEAD_IN_S = 0.35


@dataclass
class VoiceResult:
    alignment: WordAlignment
    qc: VoiceQC
    cost_usd: float


def syllables(word: str) -> float:
    w = re.sub(r"[^a-z0-9]", "", word.lower())
    if not w:
        return 0.5
    if w.isdigit():
        return 1.2 * len(w)  # numbers are read as several words
    groups = re.findall(r"[aeiouy]+", w)
    n = max(1, len(groups) - (1 if w.endswith("e") and len(groups) > 1 else 0))
    return float(n)


def trim_bounds(x: np.ndarray, rate: int, threshold_db: float = -45.0) -> tuple[int, int]:
    win = int(rate * 0.01)
    if len(x) < win * 3:
        return 0, len(x)
    frames = x[: len(x) // win * win].reshape(-1, win)
    db = 20 * np.log10(np.sqrt((frames ** 2).mean(axis=1)) + 1e-9)
    loud = np.where(db > threshold_db)[0]
    if loud.size == 0:
        return 0, len(x)
    return max(0, loud[0] - 2) * win, min(len(x), (loud[-1] + 3) * win)


def trim_silence(x: np.ndarray, rate: int, threshold_db: float = -45.0) -> np.ndarray:
    a, b = trim_bounds(x, rate, threshold_db)
    return x[a:b]


def spoken_form(text: str, pronunciations: dict[str, str]) -> str:
    for word, say in pronunciations.items():
        text = re.sub(rf"\b{re.escape(word)}\b", say, text)
    return text


def _weights_times(toks: list[str], dur: float, t0: float) -> list[tuple[float, float]]:
    weights = np.array([syllables(w) + (0.6 if re.search(r"[,;:]$", w) else 0) for w in toks])
    edges = np.concatenate([[0], np.cumsum(weights) / weights.sum()]) * dur
    return [(round(t0 + edges[j], 3), round(t0 + edges[j + 1] - 0.02, 3)) for j in range(len(toks))]


def _lead_trim(x: np.ndarray, rate: int) -> tuple[np.ndarray, float]:
    """trim_silence, also returning how many seconds were cut from the start."""
    a, b = trim_bounds(x, rate)
    return x[a:b], a / rate


BEAT_S = 0.35  # a beat inside a line: long enough to hear, shorter than the pause between lines
MAX_EMPHASIS_PER_LINE = 1  # the blind panel heard heavy markup as more mechanical (docs/research/VOICE.md)


def _said(tts: TTSProvider, ln, pron: dict[str, str]) -> str:
    """The line as the model reads it: pronunciations, then the provider's delivery marks (if any)."""
    text = spoken_form(ln.text, pron)
    if tts.supports_marks and (ln.emphasis or ln.beats):
        text = tts.mark(text, emphasis=ln.emphasis[:MAX_EMPHASIS_PER_LINE], beats=ln.beats)
    return text


def _pace_runs(lines: list) -> list[list]:
    """Split a section into runs of consecutive lines with the same pace (one synthesis call each)."""
    runs: list[list] = []
    for ln in lines:
        if runs and (runs[-1][-1].pace or 1.0) == (ln.pace or 1.0):
            runs[-1].append(ln)
        else:
            runs.append([ln])
    return runs


def _beat_indices(line_tokens: list[str], beats: list[str]) -> list[int]:
    """Token positions (within the line) of the first match of each beat word; never the last token."""
    keys = [re.sub(r"[^\w']", "", w.lower()) for w in line_tokens]
    out = []
    for b in beats:
        kb = re.sub(r"[^\w']", "", b.lower())
        if kb in keys[:-1]:
            out.append(keys.index(kb))
    return out


def time_stretch(x: np.ndarray, rate: int, factor: float) -> np.ndarray:
    """Speed speech up (factor > 1) or slow it down without changing pitch (ffmpeg atempo)."""
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        src, dst = Path(d) / "a.wav", Path(d) / "b.wav"
        write_wav(src, x, rate)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-filter:a", f"atempo={factor:.4f}",
                        "-ar", str(rate), "-ac", "1", str(dst)], check=True)
        y, _ = read_wav(dst)
    return y


def run_voice(script: DirectedScript, tts: TTSProvider, workdir: Path, *, extra_pronunciations=None,
              unit: str | None = None, aligner: str | None = None) -> VoiceResult:
    workdir.mkdir(parents=True, exist_ok=True)
    pron = {**script.pronunciations, **(extra_pronunciations or {})}
    unit = unit or ("section" if tts.returns_timestamps else "line")
    aligner = aligner or os.environ.get("STUDIO_ALIGNER", "provider")
    chunks: list[np.ndarray] = [np.zeros(int(LEAD_IN_S * SAMPLE_RATE), dtype=np.float32)]
    t = LEAD_IN_S
    times: list[tuple[float, float]] = []
    cost = 0.0
    issues: list[str] = []

    def direction(sec, ln, first: bool) -> str:
        parts = ([sec.delivery] if first and sec.delivery else []) + ([ln.direction] if ln.direction else [])
        return "; ".join(parts)

    groups = ([(sec, [ln]) for sec in script.sections for ln in sec.lines] if unit == "line"
              else [(sec, run) for sec in script.sections for run in _pace_runs(sec.lines)])
    for gi, (sec, lines) in enumerate(groups):
        first_in_sec = unit == "section" or lines[0] is sec.lines[0]
        pace = lines[0].pace
        kw = {"pace": pace} if pace not in (None, 1.0) and tts.supports_pace else {}
        if tts.supports_inline_tags:
            text = " ".join(tts.tagged(_said(tts, ln, pron), direction(sec, ln, first_in_sec and k == 0))
                            for k, ln in enumerate(lines))
            res = tts.synthesize(text, workdir / f"unit_{gi:03d}.wav", voice_id=script.voice_id, **kw)
        else:
            text = " ".join(_said(tts, ln, pron) for ln in lines)
            res = tts.synthesize(text, workdir / f"unit_{gi:03d}.wav", voice_id=script.voice_id,
                                 direction=direction(sec, lines[0], first_in_sec), **kw)
        cost += res.cost_usd
        audio, rate = read_wav(res.path)
        if rate != SAMPLE_RATE:
            raise ValueError(f"TTS returned {rate} Hz; expected {SAMPLE_RATE}")
        audio, cut = _lead_trim(audio, rate)
        stretch = pace if pace not in (None, 1.0) and not tts.supports_pace else 1.0
        if stretch != 1.0:  # no native rate control: time-stretch the unit (pitch kept)
            audio = time_stretch(audio, rate, stretch)
        dur = len(audio) / rate
        line_toks = [tokens(ln.text) for ln in lines]
        flat = [w for lt in line_toks for w in lt]
        if res.words:
            timed = [(w, (s0 - cut) / stretch, (e0 - cut) / stretch) for w, s0, e0 in res.words]
            unit_times = map_to_tokens(flat, timed, 0.0, dur)
        elif len(lines) == 1:
            unit_times = _weights_times(flat, dur, 0.0)
        else:
            raise ValueError(f"{tts.name} returns no word timings; use unit='line'")
        # silences the script asks for inside the unit: the directed pause between lines, and beats
        # inside a line; each is made exact by widening the gap between the two words
        want: dict[int, float] = {}  # index of the word before the gap -> minimum gap in seconds
        k = 0
        for li, (ln, lt) in enumerate(zip(lines, line_toks, strict=True)):
            for b in _beat_indices(lt, ln.beats):
                want[k + b] = max(want.get(k + b, 0.0), BEAT_S)
            k += len(lt)
            if li < len(lines) - 1 and k > 0:
                want[k - 1] = max(want.get(k - 1, 0.0), ln.pause_after)
        pieces, shift, prev, shifted = [], 0.0, 0, []
        for j, (s0, e0) in enumerate(unit_times):
            shifted.append((s0 + shift, e0 + shift))
            if j in want and j + 1 < len(unit_times):
                gap_a, gap_b = e0, unit_times[j + 1][0]
                extra = max(0.0, want[j] - (gap_b - gap_a))
                if extra > 0:
                    mid = int((gap_a + gap_b) / 2 * rate)
                    pieces += [audio[prev:mid], np.zeros(int(extra * rate), dtype=np.float32)]
                    shift += int(extra * rate) / rate
                    prev = mid
        pieces.append(audio[prev:])
        k = 0
        for ln, lt in zip(lines, line_toks, strict=True):
            seg_times = shifted[k:k + len(lt)]
            times.extend((round(t + s0, 3), round(t + e0, 3)) for s0, e0 in seg_times)
            line_dur = (seg_times[-1][1] - seg_times[0][0]) if seg_times else 0
            rate_wpm = len(lt) / line_dur * 60 if line_dur > 0.2 else 0
            if len(lt) >= 4 and (rate_wpm > 230 or rate_wpm < 90):
                issues.append(f"line '{ln.text[:30]}': speaking rate {rate_wpm:.0f} wpm out of range")
            k += len(lt)
        unit_audio = np.concatenate(pieces).astype(np.float32)
        chunks.append(unit_audio)
        pause = lines[-1].pause_after
        chunks.append(np.zeros(int(pause * rate), dtype=np.float32))
        t += len(unit_audio) / rate + pause
    chunks.append(np.zeros(int(0.6 * SAMPLE_RATE), dtype=np.float32))
    full = np.concatenate(chunks)
    if np.abs(full).max() > 0.999:
        issues.append("voiceover clips")
    vo_path = workdir / "vo.wav"
    write_wav(vo_path, full)
    expected = tokens(script.plain_text())
    method = f"{tts.name}:{unit}" + ("+timestamps" if tts.returns_timestamps else "+syllable-weight")
    if aligner == "whisperx":
        said = " ".join(spoken_form(ln.text, pron) for ln in script.all_lines())
        times = map_to_tokens(expected, whisperx_align(vo_path, said), 0.0, len(full) / SAMPLE_RATE)
        method += "+whisperx"
    words = [Word(word=w, start=s0, end=e0) for w, (s0, e0) in zip(expected, times, strict=False)]
    if len(words) != len(expected):
        issues.append("alignment words differ from script tokens")
    alignment = WordAlignment(audio_file=str(vo_path), duration=round(len(full) / SAMPLE_RATE, 3), words=words,
                              method=method)
    qc = VoiceQC(passed=not issues, issues=issues, test_only_voice=tts.test_only)
    return VoiceResult(alignment, qc, cost)
