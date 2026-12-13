"""Word timing: map provider/aligner word timings onto the script's tokens, and optional
WhisperX forced alignment.

Providers return words as they *spoke* them (Fish expands "$6.8 billion" to several spoken
words; punctuation is dropped), so timings are matched to script tokens by sequence alignment,
and tokens with no counterpart are interpolated between their neighbours.
"""

from __future__ import annotations

import difflib
import re
from pathlib import Path

Timed = tuple[str, float, float]


def _key(w: str) -> str:
    return re.sub(r"[^a-z0-9]", "", w.lower())


def map_to_tokens(tokens: list[str], timed: list[Timed], t0: float = 0.0, t1: float | None = None) -> list[tuple[float, float]]:
    """Return (start, end) for every script token, using provider word timings where they match."""
    if not tokens:
        return []
    keys_a = [_key(t) for t in tokens]
    keys_b = [_key(w) for w, _, _ in timed]
    times: list[tuple[float, float] | None] = [None] * len(tokens)
    sm = difflib.SequenceMatcher(a=keys_a, b=keys_b, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                times[i1 + k] = (timed[j1 + k][1], timed[j1 + k][2])
        elif tag == "replace" and j2 > j1:
            # e.g. "$6.8" <-> "six point eight dollars": spread the spoken span over the tokens
            s, e = timed[j1][1], timed[j2 - 1][2]
            n = i2 - i1
            for k in range(n):
                times[i1 + k] = (s + (e - s) * k / n, s + (e - s) * (k + 1) / n)
    end_all = t1 if t1 is not None else (timed[-1][2] if timed else t0)
    # interpolate the gaps (tokens the provider did not time)
    i = 0
    while i < len(tokens):
        if times[i] is not None:
            i += 1
            continue
        j = i
        while j < len(tokens) and times[j] is None:
            j += 1
        left = times[i - 1][1] if i > 0 else t0
        right = times[j][0] if j < len(tokens) else end_all
        n = j - i
        for k in range(n):
            times[i + k] = (left + (right - left) * k / n, left + (right - left) * (k + 1) / n)
        i = j
    # monotonic, non-overlapping
    out, last = [], t0
    for s, e in times:
        s = max(s, last)
        e = max(e, s + 0.01)
        out.append((round(s, 3), round(e, 3)))
        last = e
    return out


def whisperx_align(audio: Path, transcript: str, *, device: str = "cpu", language: str = "en") -> list[Timed]:
    """Forced alignment of a known transcript with WhisperX (wav2vec2 phoneme model).

    Optional dependency (`pip install whisperx`; needs torch and downloads the alignment model
    from Hugging Face on first use). Untested here: the sandbox cannot reach Hugging Face.
    """
    import whisperx  # noqa: PLC0415 - optional, heavy

    wav = whisperx.load_audio(str(audio))
    duration = len(wav) / 16000
    model, meta = whisperx.load_align_model(language_code=language, device=device)
    result = whisperx.align([{"text": transcript, "start": 0.0, "end": duration}], model, meta, wav, device,
                            return_char_alignments=False)
    return [(w["word"], float(w["start"]), float(w["end"]))
            for w in result.get("word_segments", []) if "start" in w and "end" in w]
