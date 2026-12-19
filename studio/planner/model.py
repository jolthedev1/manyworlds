"""The shot planner's working types: what the inputs become before any shot is chosen.

Everything here is plain data (dataclasses), built by `inputs.py` from the episode's files and by `intent.py` from
the narration. The planner's OUTPUT types are the run contracts (`studio.run.contracts.ShotPlan` /
`PlannedShot`), so the orchestrator and the plan stage read one format.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

Words = list[tuple[str, float, float]]


@dataclass
class Sentence:
    """One spoken sentence, aligned to words.json (word indices [i0, i1))."""
    id: str                 # P07.s2
    para: str               # P07
    chapter: int            # 1-based
    chapter_title: str
    text: str               # as spoken (numbers in words)
    display: str            # as read (numerals)
    i0: int
    i1: int
    t0: float
    t1: float
    role: str = "explain"   # hook setup explain evidence turn reveal payoff callback scene button
    facts: list[str] = field(default_factory=list)
    spine_cue: str = ""     # the author's diagram state for this sentence (directed scripts)
    spine_word: str = ""
    engine: str = ""        # the author's visual engine hint (DOC, SPINE, PHOTO ...), if any
    scene: bool = False


@dataclass
class Figure:
    """A spoken number joined to its display form."""
    value: float            # signed, in display units (40 for "$40 million")
    unit: str               # "$" "%" "¢" "x" ""
    scale: float            # 1, 1e3, 1e6, 1e9
    prefix: str
    suffix: str
    decimals: int
    display: str            # "$40M"
    spoken: str             # "forty million dollars"
    t0: float
    t1: float
    year: bool = False

    @property
    def magnitude(self) -> float:
        """Comparable size in base units (dollars, percent points)."""
        return abs(self.value) * (self.scale if self.unit in ("$", "¢") else 1.0)

    def key(self) -> str:
        return f"{self.unit}{self.value:g}{self.suffix}"


@dataclass
class Entity:
    name: str
    kind: str               # person org place thing
    t0: float


@dataclass
class QuoteMatch:
    evidence: str           # Evidence.id
    sim: float              # share of the quote's content the narration says, in order
    verbatim: bool          # the narration READS the document (sim >= 0.8 over a span of >= 4 words)
    t0: float               # when the narration starts saying it
    t1: float
    highlight: str          # the span of the quote to sweep (what is spoken, or its key noun)


@dataclass
class MechEvent:
    state: str              # the diagram state this unit fires
    element: str            # the element named
    word: str
    t: float                # the land time (the element's word)
    source: str             # "directed" (the author's cue) or "matched" (alias + verb)


@dataclass
class DatedEvent:
    """A dated event the narration names ("On the 20th of May, 2020, Scott Kirby became chief executive")."""
    date: str               # "May 2020"
    label: str              # "Scott Kirby became chief executive"
    t: float                # when the date is said
    order: int = 0          # position in the film's chronology of named events


@dataclass
class Intent:
    figures: list[Figure] = field(default_factory=list)
    entities: list[Entity] = field(default_factory=list)
    names_list: list[str] = field(default_factory=list)       # >= 3 parallel names said as a list
    quote: QuoteMatch | None = None
    mechanism: MechEvent | None = None
    mentions: list[tuple[str, float, str]] = field(default_factory=list)  # (diagram element, time, word)
    abstraction: str = "concrete"   # concrete mechanism magnitude consequence emotion time
    purpose: str = "explain"        # explain evidence reveal establish emotion question payoff
    energy: str = "normal"          # low normal high hold
    question: bool = False
    you: bool = False               # addresses the viewer
    labels: dict[str, str] = field(default_factory=dict)   # figure key -> short on-screen label (LLM or rule)
    dates: list["DatedEvent"] = field(default_factory=list)  # dated events said in this unit
    title: str = ""                 # a short headline for a chart built on this unit
    metaphor: str = ""              # an object from the episode's metaphor family that maps this unit's relation
    notes: list[str] = field(default_factory=list)


@dataclass
class Unit:
    """A visual unit: 2-7.5 s of narration that gets one shot. `start`/`end` are the shot's bounds (contiguous
    across the film); `t0`/`t1` are the first word start and last word end."""
    id: str
    idx: int
    para: str
    chapter: int
    chapter_title: str
    sentences: list[str]
    i0: int
    i1: int
    t0: float
    t1: float
    start: float
    end: float
    text: str
    display: str
    role: str
    facts: list[str] = field(default_factory=list)
    intent: Intent = field(default_factory=Intent)
    first_in_chapter: bool = False
    last_in_chapter: bool = False
    first_in_para: bool = False

    @property
    def dur(self) -> float:
        return self.end - self.start


@dataclass
class Fact:
    id: str
    para: str
    claim: str
    status: str
    source: str
    quotes: list[str] = field(default_factory=list)
    source_key: str = ""
    quote_docs: dict = field(default_factory=dict)   # quote -> the document named just before it ("FY2019 10-K")


@dataclass
class Evidence:
    """A passage of a document that can be shown: the verbatim quote, its source and, when the evidence stage
    captured it, the page image with the passage's boxes."""
    id: str
    quote: str
    credit: str
    label: str
    facts: list[str] = field(default_factory=list)
    paras: list[str] = field(default_factory=list)
    capture: Path | None = None
    rects: list[list[float]] = field(default_factory=list)
    page: Path | None = None
    page_rects: list[list[float]] = field(default_factory=list)


@dataclass
class Asset:
    """A picture the cut may use: a licensed real photo or clip, a portrait, or a house plate."""
    id: str
    kind: str               # photo video portrait plate
    file: Path
    text: str               # what it shows (title, shows, notes, the brief it was pulled for)
    credit: str = ""
    year: int | None = None
    date: str = ""
    licence: str = ""
    width: int = 0
    height: int = 0
    duration: float = 0.0
    people: list[str] = field(default_factory=list)
    archive: bool = False
    meta: dict = field(default_factory=dict)
    windows: list[tuple[float, float]] = field(default_factory=list)   # video: distinct (offset, length) shots

    @property
    def real(self) -> bool:
        return self.kind in ("photo", "video", "portrait")


@dataclass
class ElementDef:
    id: str
    aliases: list[str]
    focus: str | None = None
    accent: str | None = None
    part: str | None = None          # the component's part name for hide/reveal
    group: str | None = None         # a light group (exits)
    foci: dict[str, str] = field(default_factory=dict)  # state -> a close-up focus on this element in that state
    spot: bool = False               # an actor a line can spotlight (accent + flash) when no close-up is worth it
    shown_in: tuple[str, ...] = ()   # the states whose drawing holds it (spine specs, from the layout)


@dataclass
class StateDef:
    id: str
    what: str
    adds: list[str]                  # element ids this state introduces
    verbs: list[str] = field(default_factory=list)
    paras: list[str] = field(default_factory=list)   # where the author placed it (beat sheet / directed cue)
    accent: str | None = None
    deferrable: list[str] = field(default_factory=list)  # parts that may land on a later word (hide -> reveal)


@dataclass
class DiagramModel:
    """The episode's evolving diagram as the planner sees it: ordered states, element aliases, foci."""
    component: str                   # money_pipe | spine_diagram
    name: str
    states: list[StateDef]
    elements: dict[str, ElementDef]
    spec: dict | None = None         # spine_diagram: the DiagramSpec
    rest_focus: dict[str, str] = field(default_factory=dict)

    def state_index(self, sid: str) -> int:
        return [s.id for s in self.states].index(sid)


@dataclass
class Inputs:
    """Everything the planner reads, normalised."""
    video_id: str
    title: str
    words: Words
    sentences: list[Sentence]
    chapters: list[tuple[str, str]]          # (first para, title)
    facts: list[Fact]
    evidence: list[Evidence]
    assets: list[Asset]
    diagram: DiagramModel | None
    characters: list[str] = field(default_factory=list)
    metaphor_family: str = ""
    tail_s: float = 6.0
    fps: int = 30
    notes: list[str] = field(default_factory=list)
