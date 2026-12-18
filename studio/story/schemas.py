"""Story Engine v4 artifacts: story material, the architecture, moments, sequence drafts, the directed script.

Every model-filled schema keeps field descriptions short and concrete: they are the model's instructions.
Fact ids (F01...) tie every story element back to the fact sheet; code drops or flags anything that cites an
id the sheet does not have.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

Link = Literal["BUT", "THEREFORE", "MEANWHILE", "OPEN"]
Charge = Literal["+", "-", "++", "--", "+-", "-+"]


# ---------------------------------------------------------------- S1 story material

class MScene(BaseModel):
    id: str = Field(description="SC1, SC2, ...")
    when: str
    where: str
    who: list[str]
    what_happened: str = Field(description="the action, as the record tells it; no invented detail")
    facts: list[str] = Field(description="fact ids")


class MVoice(BaseModel):
    id: str = Field(description="V1, V2, ...")
    speaker: str
    words: str = Field(description="their words as the record gives them")
    context: str = Field(description="where and when they said it")
    verbatim_ok: bool = Field(description="true only if the fact sheet gives these exact words with a source")
    facts: list[str]


class MDetail(BaseModel):
    id: str = Field(description="D1, D2, ...")
    detail: str = Field(description="the odd, exact specific (a figure to the cent, a name, a count, an object)")
    why_it_lands: str
    facts: list[str]


class MDocument(BaseModel):
    id: str = Field(description="DOC1, ...")
    document: str
    line: str = Field(description="the line to show and highlight, as the fact sheet gives it")
    facts: list[str]


class MFace(BaseModel):
    name: str
    side: str = Field(description="protagonist side, institution side, referee, witness")
    role: str
    facts: list[str]


class MNote(BaseModel):
    text: str
    facts: list[str]


class StoryMaterial(BaseModel):
    perspective_questions: list[str] = Field(description="the story questions each perspective asked")
    scenes: list[MScene]
    voices: list[MVoice]
    details: list[MDetail]
    documents: list[MDocument]
    faces: list[MFace]
    ironies: list[MNote]
    clocks: list[MNote] = Field(description="deadlines, rates of loss, countdowns")
    strangest_detail: MDetail = Field(description="the single strangest TRUE detail in the record")


# ---------------------------------------------------------------- S2 architecture

class Character(BaseModel):
    name: str
    aliases: list[str] = Field(description="other names the script may use (surname, title); not pronouns")
    role: Literal["protagonist", "antagonist", "supporting", "referee"]
    function: str = Field(description="what this person does for the story")
    want: str
    need: str = Field(description="what they actually need (may differ from the want)")
    pressure: str = Field(description="what squeezes them, with a clock if the record has one")
    flaw: str = ""
    interiority: list[str] = Field(description="their own words or recorded reactions, from the fact sheet only")
    best_argument: str = Field("", description="antagonist only: its BEST argument, stated fairly")
    facts: list[str]


class SceneBeat(BaseModel):
    """A scene the sequence is staged in: the author must open the sequence inside one of these."""
    when: str = Field(description="the time, as the record gives it")
    where: str = Field(description="the place")
    who: list[str] = Field(description="the people in it")
    action: str = Field(description="what someone DOES in it (a verb, not a topic)")
    source: str = Field(description="the story-material scene id (SC3) it comes from, or the fact ids it rests on")


class Sequence(BaseModel):
    id: str = Field(description="Q1, Q2, ... in order")
    title: str
    story_circle: str = Field(description="Harmon step: you, need, go, search, find, take, return, change")
    start_s: int = Field(description="planned start, seconds")
    end_s: int
    value: str = Field(description="the value at stake, e.g. 'safety of the pass', 'the airline's solvency'")
    charge_in: Charge
    charge_out: Charge = Field(description="must differ from charge_in: the sequence TURNS")
    link_in: Link = Field(description="how this sequence follows the previous one: BUT or THEREFORE (OPEN for Q1)")
    turn: str = Field(description="the gap between expectation and result that turns it")
    beats: list[str] = Field(description="3-6 beats, each an action or a decision, not a topic")
    set_piece: str = Field("", description="set piece id staged here, or ''")
    spine_states: list[str] = Field(description="diagram states reached in this sequence, S1..")
    protagonist_away: bool = Field(False, description="true for at most ONE sequence <=120 s without the protagonist")
    scenes: list[SceneBeat] = Field(default_factory=list, description="1-3 scenes from the story material; the "
                                    "sequence OPENS inside the first one")
    facts: list[str]


class ChainLink(BaseModel):
    beat: str = Field(description="the beat, one line")
    link: Literal["BUT", "THEREFORE"]
    next_beat: str


class Reveal(BaseModel):
    id: str = Field(description="R1, R2, ...")
    what: str
    anchor: str = Field(description="ONE word or short name that must appear in both plant and payoff, e.g. 'Bag'")
    kind: Literal["suspense", "surprise"]
    plant_seq: str = Field(description="sequence id of the plant ('' for a pure surprise)")
    payoff_seq: str
    plant_s: int = -1
    payoff_s: int
    facts: list[str]


class Loop(BaseModel):
    id: str = Field(description="L1, L2, ...")
    question: str = Field(description="the question as the VIEWER would phrase it")
    kind: Literal["micro", "character", "mystery", "reframe", "central", "payoff", "suspense", "series"]
    open_seq: str
    open_s: int
    raise_s: list[int] = Field(description="seconds where it is re-armed")
    close_seq: str = Field(description="'' only for kind=series (left open for the next episode)")
    close_s: int = Field(description="-1 for a series loop")
    parent: str = ""


class SetPiece(BaseModel):
    id: str = Field(description="SP1, ...")
    sequence: str
    where: str
    when: str
    who: list[str]
    object: str = Field(description="the object or document at the centre")
    turn: str
    visual: str
    facts: list[str]


class SpineState(BaseModel):
    id: str = Field(description="S0, S1, ...")
    label: str
    shows: str = Field(description="what the diagram shows; each state changes the last")
    trigger: str = Field(description="the word in the narration that fires this state")


class Metaphor(BaseModel):
    idea: str = Field(description="the abstract claim")
    image: str = Field(description="the picture, from the episode's ONE metaphor family")
    relation: str = Field(description="the relation it maps (not just the noun)")


class VisualPlan(BaseModel):
    spine_name: str
    spine_states: list[SpineState]
    metaphor_family: str = Field(description="ONE family of images for the whole episode")
    metaphors: list[Metaphor]
    gags: list[str] = Field(description="ironic cutaways and visual jokes (picture says the dry truth)")


class RetentionPoint(BaseModel):
    at_s: int
    risk: str = Field(description="why viewers would leave here")
    rehook: str = Field(description="the planned move that keeps them")


class Embargo(BaseModel):
    what: str = Field(description="what the viewer must NOT learn early")
    not_before_s: int
    anchor_terms: list[str] = Field(description="words that would give it away if spoken earlier (lower case)")


class Architecture(BaseModel):
    entry: str = Field(description="the entry-point constraint this design was built under")
    logline: str = Field(description="protagonist, want, obstacle, cost: one sentence")
    dramatic_question: str = Field(description="the question the whole video answers, closed in the last 15%")
    promise: str = Field(description="what the title/thumbnail promise is, and how the open pays it by 20 s")
    promise_terms: list[str] = Field(description="1-3 lower-case words from the title promise the first 20 s must say")
    thesis: str = Field(description="the idea the viewer leaves with, one line, NOT advice")
    characters: list[Character]
    viewer_seat: str = Field(description="the decision we seat the viewer in, once")
    sequences: list[Sequence]
    chain: list[ChainLink]
    reveals: list[Reveal]
    loops: list[Loop]
    set_pieces: list[SetPiece]
    visual: VisualPlan
    retention: list[RetentionPoint]
    embargo: list[Embargo]
    midpoint: str = Field(description="the midpoint turn: false victory, false defeat, reframe or reveal")
    false_resolution: str = Field(description="the moment the viewer thinks it is over, and the 'but'")
    ending_image: str = Field(description="the final image: the opening image, changed")
    series_hook: str = Field(description="one unanswered question the NEXT episode owns")
    target_words: int
    # the story's shape (studio.story.shape; docs/STORY_ENGINE.md "Story shape"): checked in code against the open
    person_note: str = Field("", description="only if the protagonist is NOT a person: why no person in the record "
                                             "(named, or described by role, e.g. 'the custodian') can carry the spine")
    contrast: str = Field("", description="the starkest contrast in the record, two money figures with fact ids "
                                          "(e.g. '$136 million of receipts against $6 million of oil [F25, F26]'); "
                                          "Q1 sets them side by side inside the first ~150 spoken words")
    mechanism: str = Field("", description="the most visual mechanism in the record, with fact ids (a secondary "
                                           "source is said with attribution, never demoted); shown in Q1, inside "
                                           "the first ~150 spoken words")
    mechanism_words: list[str] = Field(default_factory=list, description="2-4 lower-case words the narration says "
                                                                         "when it shows the mechanism (e.g. 'pipes', 'water')")
    canonical: list[str] = Field(default_factory=list, description="one line per quantity the sources disagree on: "
                                                                   "the ONE value the script says (fact id), and the values it never says")
    labels: list[str] = Field(default_factory=list, description="fixed labels for look-alike entities, one per line "
                                                                "('New York Stock Exchange = the Stock Exchange; New York "
                                                                "Produce Exchange = the oil futures exchange')")

    def protagonist(self) -> Character | None:
        return next((c for c in self.characters if c.role == "protagonist"), None)

    def central(self) -> Loop | None:
        return next((lp for lp in self.loops if lp.kind == "central"), None)


class ArchitectureSet(BaseModel):
    designs: list[Architecture]


# ---------------------------------------------------------------- S3 moments

class Hook(BaseModel):
    lens: str
    image: str = Field("", description="the ONE concrete, specific, surprising image or fact from the research this "
                                       "opening rests on, in at most twelve words (an object, a sum, an act, a line)")
    facts: list[str] = Field(default_factory=list, description="the fact or material ids the image comes from")
    text: str = Field(description="the first 15-20 seconds, spoken, numbers in words, at most 55 words")
    probability: float = Field(description="how likely you'd be to write this one (0-1); verbalized sampling")


class Hooks(BaseModel):
    hooks: list[Hook]


class Passage(BaseModel):
    kind: str
    text: str = Field(description="spoken narration, numbers in words")
    notes: str = ""


class Passages(BaseModel):
    passages: list[Passage]



# ---------------------------------------------------------------- S4 drafting (author self-labels)

EVENT = re.compile(r"^(?:[+~\-](?:L\d+[a-z]?)|[PR]:R\d+[a-z]?)$")


class DSentence(BaseModel):
    vo: str = Field(description="one spoken sentence: numbers in words, no digits or symbols")
    ev: list[str] = Field(default_factory=list, description="events on this sentence: +L3 open loop, ~L3 raise/re-arm, "
                                                            "-L3 close, P:R2 plant reveal, R:R2 pay reveal")
    f: list[str] = Field(default_factory=list, description="fact ids this sentence relies on")
    spine: str = Field("", description="diagram state this sentence fires (S3), or ''")
    spine_word: str = Field("", description="the word in vo that fires it")
    scene: bool = Field(False, description="true when this sentence is IN a scene (time, place, people acting)")


class DParagraph(BaseModel):
    link: Link = Field(description="how this paragraph follows the last: BUT, THEREFORE, MEANWHILE (rare), OPEN (first)")
    sentences: list[DSentence]


class SequenceDraft(BaseModel):
    paragraphs: list[DParagraph]
    value_shift: str = Field(description="charge in -> charge out, in words")
    notes: str = ""


class Splice(BaseModel):
    """A replacement for one region of a finished script (its opening paragraph or its ending), self-labelled."""
    image: str = Field(description="the ONE concrete image or fact this version rests on (at most twelve words)")
    paragraphs: list[DParagraph]


class Splices(BaseModel):
    candidates: list[Splice]


class AuthorSequence(BaseModel):
    id: str = Field(description="the design's sequence id, Q1, Q2, ... in order")
    paragraphs: list[DParagraph]
    value_shift: str = Field("", description="charge in -> charge out, in words")


class AuthorScript(BaseModel):
    """The whole script from the one author, in one voice: the first draft and every revision pass."""
    sequences: list[AuthorSequence]
    notes_addressed: list[str] = Field(default_factory=list, description="revision passes: one line per note, what "
                                       "you changed for it (or why you left it)")


# ---------------------------------------------------------------- S5 table read

ExitCode = Literal["", "CONFUSED", "NUMBER_FOG", "NO_QUESTION", "SEEN_IT", "SLOW", "TONE", "TEMPLATE", "DOUBT"]


class WindowRead(BaseModel):
    p_continue: int = Field(ge=1, le=5, description="1 = I leave now, 3 = drifting, 5 = I can't leave")
    exit_code: ExitCode = Field("", description="if you'd leave or drift: the reason code, else ''")
    open_questions: list[str] = Field(default_factory=list, description="what you are waiting to find out, your words")
    confusion: str = Field("", description="the phrase that lost you, or ''")
    best_line: str = ""


# ---------------------------------------------------------------- judging

class PairPick(BaseModel):
    winner: Literal["A", "B", "tie"]
    why: str = Field("", description="at most 25 words, AFTER deciding")


class ScriptPick(BaseModel):
    overall: Literal["A", "B", "tie"] = Field(description="which would you rather watch to the end")
    hook: Literal["A", "B", "tie"] = Field(description="which first 30 seconds holds you harder")
    held: Literal["A", "B", "tie"] = Field(description="which kept a question pending the whole way")
    character: Literal["A", "B", "tie"] = Field(description="which made you care about a person")
    ending: Literal["A", "B", "tie"] = Field(description="which last thirty seconds lands harder")
    first_exit_a: str = Field("", description="the first line where you'd leave A, and why (short)")
    first_exit_b: str = ""
    why: str = Field("", description="overall, at most 40 words")
    hook_why: str = Field("", description="why that opening won, about the openings only (at most 20 words)")
    held_why: str = Field("", description="why on held, at most 20 words")
    character_why: str = Field("", description="why on character, at most 20 words")
    ending_why: str = Field("", description="why that ending won, about the endings only (at most 20 words)")


# ---------------------------------------------------------------- S10 directed script

VisualEngine = Literal["DOC", "SPINE", "OBJECT", "ARCHIVE", "MAP", "COUNTER", "CUTAWAY", "PLATE", "MONTAGE", "BLACK",
                       "PHOTO", "TITLE"]
Role = Literal["hook", "setup", "explain", "evidence", "turn", "reveal", "payoff", "callback", "scene", "button"]


class DocQuote(BaseModel):
    text: str
    source: str
    verbatim: bool = Field(description="true when the narration reads the document's words exactly")


class SpineChange(BaseModel):
    to: str
    from_: str = Field("", alias="from")
    on_word: str
    action: str = ""

    model_config = {"populate_by_name": True}


class Visual(BaseModel):
    engine: VisualEngine
    what: str
    on_screen: list[str] = Field(default_factory=list, description="text on screen: figures (numerals), names, labels")
    doc_quote: DocQuote | None = None
    spine: SpineChange | None = None
    builds: list[str] = Field(default_factory=list, description="changes inside the shot (highlight, push, count-up)")
    metaphor: bool = False
    cutaway: str = ""


class Audio(BaseModel):
    music: str = ""
    sfx: list[str] = Field(default_factory=list)
    duck: bool = True


class Delivery(BaseModel):
    pace: Literal["slow", "normal", "brisk"] = "normal"
    stress: list[str] = Field(default_factory=list)
    pause_before_s: float = Field(0.0, ge=0, le=2.0)
    pause_after_s: float = Field(0.25, ge=0, le=3.0)
    note: str = ""


class LoopEvent(BaseModel):
    op: Literal["open", "raise", "close"]
    id: str
    q: str = ""


class DirectedSentence(BaseModel):
    id: str = Field(description="P05.s2")
    t_start: float
    t_end: float
    vo: str
    display: str
    beat: str = Field(description="paragraph id P01...")
    sequence: str
    role: Role = "explain"
    link: Link | None = None
    loops: list[LoopEvent] = Field(default_factory=list)
    reveals: list[str] = Field(default_factory=list, description="P:R1 (plant) / R:R1 (payoff)")
    facts: list[str] = Field(default_factory=list)
    scene: bool = False
    spine_cue: str = Field("", description="the author's diagram state for this sentence (S3), if it fires one")
    spine_word: str = ""
    visual: Visual | None = None
    audio: Audio = Field(default_factory=Audio)
    delivery: Delivery = Field(default_factory=Delivery)


class DirectedScriptV4(BaseModel):
    format: str = "story.directed/1"
    story_id: str
    title: str
    promise: str
    series: str = ""
    logline: str = ""
    thesis: str = ""
    metaphor_family: str = ""
    spine_name: str = ""
    spine_states: list[SpineState] = Field(default_factory=list)
    wpm: int = 155
    characters: list[str] = Field(default_factory=list)
    protagonist: str = ""
    loops: list[Loop] = Field(default_factory=list)
    reveals: list[Reveal] = Field(default_factory=list)
    embargo: list[Embargo] = Field(default_factory=list)
    sentences: list[DirectedSentence]

    model_config = {"populate_by_name": True}

    def words(self) -> int:
        return sum(len(s.vo.split()) for s in self.sentences)

    def runtime_s(self) -> float:
        return self.sentences[-1].t_end if self.sentences else 0.0

    def paragraphs(self) -> list[list[DirectedSentence]]:
        out: list[list[DirectedSentence]] = []
        for s in self.sentences:
            if out and out[-1][0].beat == s.beat:
                out[-1].append(s)
            else:
                out.append([s])
        return out


# The model-facing direction schema: one entry per sentence index (vo is fixed by code, never returned).
class DirectionItem(BaseModel):
    i: int
    display: str = Field(description="the same sentence for the screen: numerals for figures, same words otherwise")
    role: Role
    visual: Visual
    audio: Audio
    delivery: Delivery


class Direction(BaseModel):
    items: list[DirectionItem]


class RuleList(BaseModel):
    """Hard fact rules compiled from facts_verified.md / script_fixes.md."""

    class Rule(BaseModel):
        id: str
        rule: str = Field(description="what the script must or must not say, one line")
        forbidden: list[str] = Field(default_factory=list,
                                     description="case-insensitive regexes for wordings that break the rule; [] if none")
        facts: list[str] = Field(default_factory=list)

    rules: list[Rule]


class AuditViolation(BaseModel):
    sentence: int
    rule: str
    why: str
    fix: str = Field(description="the corrected sentence (numbers in words), or '' to delete")


class Audit(BaseModel):
    violations: list[AuditViolation]


class SentenceEdit(BaseModel):
    i: int = Field(description="sentence index as numbered")
    vo: str = Field(description="replacement sentence(s), or '' to delete")
    ev: list[str] = Field(default_factory=list)
    f: list[str] = Field(default_factory=list)
    why: str = ""


class SentenceEdits(BaseModel):
    edits: list[SentenceEdit]
