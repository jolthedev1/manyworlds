"""Voice direction and word-level alignment."""

from __future__ import annotations

from pydantic import BaseModel, Field, model_validator


class Word(BaseModel):
    word: str
    start: float = Field(ge=0.0)
    end: float = Field(ge=0.0)
    confidence: float | None = None


class WordAlignment(BaseModel):
    """words.json: one entry per spoken word, in order."""

    audio_file: str
    duration: float
    words: list[Word]
    method: str = Field(description="e.g. chunked-tts, whisperx")

    @model_validator(mode="after")
    def _monotonic(self) -> "WordAlignment":
        for a, b in zip(self.words, self.words[1:]):
            if b.start + 1e-3 < a.start:
                raise ValueError(f"words out of order near '{a.word}' -> '{b.word}'")
        return self


class DirectedLine(BaseModel):
    """One line of the directed script: what to say and how to say it."""

    text: str = Field(min_length=1)
    direction: str = Field("", description="plain-language acting note, e.g. 'quiet, ominous'")
    pause_after: float = Field(0.25, ge=0.0, le=3.0, description="seconds of silence after the line")
    emphasis: list[str] = Field(default_factory=list, description="words to stress")
    visual_cue: str = Field("", description="v1.1: the script's SHOW: cue, carried to the Director")
    beats: list[str] = Field(default_factory=list, description=(
        "v1.9: words in this line after which the narrator takes a short beat (a held breath before a reveal). "
        "Use rarely: a beat on every line sounds read, not told"))
    pace: float | None = Field(None, ge=0.8, le=1.25, description=(
        "v1.9: speaking rate for this line relative to the narrator's normal pace (0.9 = 10% slower for a "
        "reveal, 1.1 = brisker for a list). None = normal"))
    # schema 1.1: the story engine's per-sentence direction rides along (all optional; older readers ignore them)
    sentence_id: str = Field("", description="1.1: the story engine's sentence id (P05.s2)")
    display: str = Field("", description="1.1: the same sentence for the screen (numerals)")
    fact_ids: list[str] = Field(default_factory=list, description="1.1: fact ids the sentence relies on")
    role: str = Field("", description="1.1: hook, setup, explain, evidence, turn, reveal, payoff, callback, scene, button")
    visual: dict | None = Field(None, description="1.1: engine, what, on_screen, doc_quote, spine change, builds")
    audio: dict | None = Field(None, description="1.1: music cue, sfx, duck")
    loops: list[dict] = Field(default_factory=list, description="1.1: question-ledger events on this sentence")


class DirectedSection(BaseModel):
    id: str
    title: str
    lines: list[DirectedLine] = Field(min_length=1)
    delivery: str = Field("", description="v1.1: section delivery, sent to the TTS as an inline tag")
    stage: str | None = Field(None, description="v1.1: story-arc stage")
    music: str | None = Field(None, description="v1.1: music mood for the act this section starts")


class DirectedScript(BaseModel):
    schema_version: str = "1.1"
    video_id: str
    channel: str
    title: str
    voice_id: str = Field(description="channel narrator voice id")
    sections: list[DirectedSection] = Field(min_length=1)
    pronunciations: dict[str, str] = Field(
        default_factory=dict, description="word -> how to say it, applied before TTS"
    )

    def all_lines(self) -> list[DirectedLine]:
        return [ln for s in self.sections for ln in s.lines]

    def plain_text(self) -> str:
        return " ".join(ln.text for ln in self.all_lines())


class VoiceQC(BaseModel):
    passed: bool
    word_error_rate: float | None = None
    timing_drift_s: float | None = None
    issues: list[str] = Field(default_factory=list)
    test_only_voice: bool = Field(False, description="v1.1: synthesized by a test-only fallback (espeak): never publish")
