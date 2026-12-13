"""Tokenization shared by the script, voice alignment and shot list.

A word is a whitespace-separated token of the script, punctuation attached. Because the
voice stage aligns exactly these tokens, beats can be written against word indices
before any audio exists.
"""

from __future__ import annotations

import re


def tokens(text: str) -> list[str]:
    return text.split()


def norm(word: str) -> str:
    return re.sub(r"[^\w']", "", word.lower())


class SpanCursor:
    """Walks a token list, turning consecutive text spans into word index ranges."""

    def __init__(self, all_tokens: list[str]):
        self.toks = all_tokens
        self.pos = 0

    def take(self, span: str) -> tuple[int, int]:
        want = [norm(w) for w in tokens(span)]
        got = [norm(w) for w in self.toks[self.pos : self.pos + len(want)]]
        if want != got:
            raise ValueError(f"span '{span}' does not match script at word {self.pos}: {' '.join(self.toks[self.pos:self.pos + len(want)])}")
        start, self.pos = self.pos, self.pos + len(want)
        return start, self.pos - 1

    def done(self) -> bool:
        return self.pos == len(self.toks)
