"""Shot list: the single timeline file every video is rendered from.

Beats point at word index ranges in the voiceover alignment (words.json); start and
end are derived from those ranges, so a re-voiced line keeps its beat.
"""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from .editorial import EditorialNote, StoryContext
from .voice import WordAlignment


class ShotType(str, Enum):
    archival = "archival"
    stock = "stock"
    editorial = "editorial"
    ai_still = "ai_still"
    ai_i2v = "ai_i2v"
    motion_graphic = "motion_graphic"
    map = "map"
    avatar = "avatar"


REAL_MEDIA_TYPES = {ShotType.archival, ShotType.stock, ShotType.editorial}
GENERATED_TYPES = {ShotType.ai_still, ShotType.ai_i2v}
CODED_TYPES = {ShotType.motion_graphic, ShotType.map}


class BeatRole(str, Enum):
    hook = "hook"
    setup = "setup"
    context = "context"
    evidence = "evidence"
    escalation = "escalation"
    open_loop = "open_loop"
    payoff = "payoff"
    transition = "transition"
    outro = "outro"


class CameraMove(str, Enum):
    static = "static"
    push_in = "push_in"
    pull_out = "pull_out"
    pan_left = "pan_left"
    pan_right = "pan_right"
    parallax = "parallax"


class Camera(BaseModel):
    move: CameraMove = CameraMove.static
    start_scale: float = Field(1.0, ge=0.5, le=3.0, alias="from")
    end_scale: float = Field(1.0, ge=0.5, le=3.0, alias="to")
    ease: Literal["linear", "easeIn", "easeOut", "easeInOut"] = "easeInOut"

    model_config = {"populate_by_name": True}


class OverlayKind(str, Enum):
    date_stamp = "date_stamp"
    lower_third = "lower_third"
    location = "location"
    source_credit = "source_credit"
    stat = "stat"


class Overlay(BaseModel):
    kind: OverlayKind
    text: str
    subtext: str | None = None


class GraphicComponent(str, Enum):
    """Components in the coded motion-graphics kit (renderer/src/kit)."""

    title_card = "title_card"
    big_number = "big_number"
    bar_chart = "bar_chart"
    line_chart = "line_chart"
    timeline = "timeline"
    quote = "quote"
    comparison = "comparison"
    map_pins = "map_pins"
    bullet_list = "bullet_list"
    # evidence kit (v1.1)
    headline = "headline"
    document = "document"
    news_card = "news_card"
    ticker = "ticker"
    route_map = "route_map"
    lower_third = "lower_third"
    number_callout = "number_callout"
    # mechanism kit (v2.0): animated explanations rendered by Manim
    mechanism = "mechanism"
    # v2.5 Stage: the house scene grammar (docs/STAGE.md)
    hero_number = "hero_number"
    portrait_frame = "portrait_frame"
    portrait_roster = "portrait_roster"
    photo_prop = "photo_prop"
    doc_quote = "doc_quote"
    name_wall = "name_wall"
    illustration_plate = "illustration_plate"
    # v2.7: one evolving diagram (the Money Pipe)
    money_pipe = "money_pipe"
    # v2.8: any episode's evolving diagram, from a declarative spec
    spine_diagram = "spine_diagram"
    # v2.9: number moves (a running tally, magnitudes by area, a unit grid)
    running_ledger = "running_ledger"
    scale_chart = "scale_chart"
    unit_grid = "unit_grid"
    # v3.2 Look: a macro insert (one physical detail, very close)
    macro_insert = "macro_insert"
    # v3.3: the date a line says, as a calendar page or a week strip
    calendar = "calendar"
    # v3.3: the story's record, a file drawer that fills up through the film
    case_file = "case_file"


class Provenance(str, Enum):
    """v1.3: what a graphic's content is, so the viewer can tell evidence from illustration."""

    sourced = "sourced"  # factual data with a named source
    unsourced = "unsourced"  # factual-looking data with no source yet: must be verified before publishing
    illustrative = "illustrative"  # shape of an idea, not real data (labelled on screen)
    recreated = "recreated"  # a recreation of a real document/headline/post (labelled on screen)


DATA_COMPONENTS = {"big_number", "bar_chart", "line_chart", "ticker", "comparison", "number_callout", "hero_number"}
RECREATED_COMPONENTS = {"headline", "document", "news_card"}
HEDGE = ("illustrative", "illustration", "example", "hypothetical", "schematic")
UNVERIFIED = ("verify", "tbc", "todo", "unverified", "estimate needed")


def infer_provenance(component: str, props: dict) -> "Provenance | None":
    src = str(props.get("source") or "").lower()
    if component in RECREATED_COMPONENTS:
        return Provenance.recreated
    if component == "hero_number" and props.get("value") is None:
        return None  # a phrase card ("THE LITIGATION"), not a figure
    if component == "doc_quote":
        # a quotation with its source on screen: sourced (or unsourced until the source is real)
        return Provenance.unsourced if not src or any(u in src for u in UNVERIFIED) else Provenance.sourced
    if component == "mechanism":
        from .graphics import MechanismProps
        if not MechanismProps.model_validate(props).has_figures():
            return None  # a diagram of how something works, not data
    elif component not in DATA_COMPONENTS:
        return None
    if any(h in src for h in HEDGE):
        return Provenance.illustrative
    if not src or any(u in src for u in UNVERIFIED):
        return Provenance.unsourced
    return Provenance.sourced


class Graphic(BaseModel):
    component: GraphicComponent
    props: dict = Field(default_factory=dict)
    provenance: Provenance | None = Field(None, description="v1.3: sourced / unsourced / illustrative / recreated; "
                                                            "inferred from the component and its source if omitted")

    @model_validator(mode="after")
    def _typed_props(self) -> "Graphic":
        from .graphics import validate_props
        self.props = validate_props(self.component.value, self.props)
        if self.provenance is None:
            self.provenance = infer_provenance(self.component.value, self.props)
        return self


class Backdrop(BaseModel):
    """Media a graphic is composited over (v1.1). Graphics over flat black read as slides."""

    type: ShotType = ShotType.stock
    query: str = Field(min_length=3, description="what to find or generate for the background")
    dim: float = Field(0.55, ge=0.0, le=0.95, description="darkening applied under the graphic")
    blur: float = Field(0.0, ge=0.0, le=24.0, description="px of background blur")
    real_entity: bool = False
    fallback: list[ShotType] = Field(default_factory=list)

    @model_validator(mode="after")
    def _no_generated_real(self) -> "Backdrop":
        if self.real_entity and self.type in (ShotType.ai_still, ShotType.ai_i2v):
            raise ValueError("real brands, places and people must use licensed media, not generated images")
        return self


class TimedGraphic(BaseModel):
    """An overlay component (lower_third, number_callout) drawn over a media beat (v1.1)."""

    graphic: Graphic
    at_word: int | None = Field(None, ge=0, description="absolute word index it appears on; beat start if omitted")
    seconds: float | None = Field(None, gt=0, description="how long it stays; to the beat end if omitted")
    at: float | None = Field(None, description="resolved: seconds from beat start")

    @model_validator(mode="after")
    def _overlay_only(self) -> "TimedGraphic":
        from .graphics import GraphicLayer, layer
        if layer(self.graphic.component.value) != GraphicLayer.overlay:
            raise ValueError(f"{self.graphic.component.value} is a full-frame component, not an overlay")
        return self


class Shot(BaseModel):
    type: ShotType
    prompt_or_query: str = ""
    search: list[str] = Field(default_factory=list, description=(
        "real-media beats: archive/stock searches the way a researcher would type them (the real place, thing "
        "or event: 'Southern California Logistics Airport stored aircraft'), most specific first; tried before "
        "searches derived from prompt_or_query"))
    style_ref: str | None = None
    camera: Camera = Field(default_factory=Camera)
    overlay: Overlay | None = None
    graphic: Graphic | None = None
    backdrop: Backdrop | None = Field(None, description="v1.1: media under a motion_graphic")
    graphic_overlays: list[TimedGraphic] = Field(default_factory=list, description="v1.1: overlays on media shots")
    fallback: list[ShotType] = Field(default_factory=list)
    real_entity: bool = Field(
        False, description="shows a real brand, logo, place or person: licensed media only, never generated"
    )

    @model_validator(mode="after")
    def _graphic_for_coded(self) -> "Shot":
        if self.type == ShotType.motion_graphic and self.graphic is None:
            raise ValueError("motion_graphic shots need a graphic")
        if self.real_entity and self.type in (ShotType.ai_still, ShotType.ai_i2v):
            raise ValueError("real brands, places and people must use licensed media, not generated images")
        return self


class SourceClass(str, Enum):
    """v1.2: where a beat's picture should come from (the Director's strategic choice)."""

    real_broll = "real_broll"  # real-world things: licensed/free photos and footage
    ai_still = "ai_still"      # scenes no camera captured: history, interiors, concepts (styled)
    ai_video = "ai_video"      # hero beats (cold open, act breaks, reveals): still -> QC -> i2v
    graphic = "graphic"        # data: charts, numbers, maps
    evidence = "evidence"      # headlines, documents, quotes, tickers (the evidence kit)


SOURCE_CLASS_SHOT = {
    SourceClass.real_broll: {ShotType.stock, ShotType.editorial, ShotType.archival},
    SourceClass.ai_still: {ShotType.ai_still},
    SourceClass.ai_video: {ShotType.ai_i2v},
    SourceClass.graphic: {ShotType.motion_graphic, ShotType.map},
    SourceClass.evidence: {ShotType.motion_graphic},
}


def infer_source_class(shot: "Shot") -> SourceClass:
    """The class a shot type implies (used to migrate 1.1 shot lists and as the Director's backstop)."""
    from .graphics import GraphicLayer, layer
    if shot.type in REAL_MEDIA_TYPES:
        return SourceClass.real_broll
    if shot.type == ShotType.ai_i2v:
        return SourceClass.ai_video
    if shot.type == ShotType.ai_still:
        return SourceClass.ai_still
    if shot.graphic and layer(shot.graphic.component.value) == GraphicLayer.evidence:
        return SourceClass.evidence
    return SourceClass.graphic


class Transition(str, Enum):
    hard_cut = "hard_cut"
    crossfade = "crossfade"
    dip_to_black = "dip_to_black"
    whip = "whip"


class Sfx(BaseModel):
    id: str
    offset: float = Field(0.0, ge=0.0, description="seconds after beat start")
    gain_db: float = -12.0
    at_word: int | None = Field(None, ge=0, description="v1.1: land on this word (overrides offset)")


class SyncEvent(str, Enum):
    land = "land"            # a count-up finishes / a number lands
    highlight = "highlight"  # a document/headline marker sweeps
    reveal = "reveal"        # an item (target = index) appears
    hit = "hit"              # generic accent (flash, pop)


class SyncPoint(BaseModel):
    """v1.1: tie an animation moment to a spoken word, so it lands with the voice."""

    word: int = Field(ge=0, description="absolute word index")
    event: SyncEvent
    target: str | None = Field(None, description="e.g. item index for reveal")
    at: float | None = Field(None, description="resolved: seconds from beat start (word onset)")


class CutSnap(str, Enum):
    pause = "pause"    # midpoint of the gap after the beat's last word (default; never clips a word)
    stress = "stress"  # on the onset of the next beat's first (stressed) word, two frames early


class Energy(str, Enum):
    normal = "normal"
    high = "high"  # quick 3-4 shot sequences per sentence
    hold = "hold"  # let a reveal breathe


class Generation(BaseModel):
    """How a generated asset was made, so it can be traced and redone."""

    provider: str
    model: str
    version: str | None = None
    prompt: str
    negative_prompt: str | None = None
    seed: int | None = None
    params: dict = Field(default_factory=dict)


class Asset(BaseModel):
    uri: str | None = None
    source: str | None = None
    ledger_id: str | None = None
    cost_usd: float | None = None
    generation: Generation | None = None
    match_score: float | None = Field(None, ge=0.0, le=1.0)
    # v1.3
    depicts: str | None = Field(None, description="what the media actually shows (from metadata or vision)")
    why: str | None = Field(None, description="why this media was chosen for these words")
    clip_in: float | None = Field(None, ge=0, description="seconds into the source clip where the used part starts")
    source_audio: str | None = Field(None, description="the clip's own sound, cut to the beat (for the sound director)")
    source_audio_preroll: float = Field(0.0, ge=0, description="v1.7: seconds of the clip's sound before clip_in at the "
                                         "start of source_audio, so a J-cut can lead with the right sound")


class WordRange(BaseModel):
    start: int = Field(alias="from", ge=0)
    end: int = Field(alias="to", ge=0, description="inclusive word index")

    model_config = {"populate_by_name": True}

    @model_validator(mode="after")
    def _ordered(self) -> "WordRange":
        if self.end < self.start:
            raise ValueError("word range end before start")
        return self


class Beat(BaseModel):
    id: str
    words: WordRange
    start: float | None = None
    end: float | None = None
    text: str = ""
    role: BeatRole = BeatRole.context
    intent: str = Field(..., min_length=3, description="what the viewer should see and feel")
    shot: Shot
    transition_in: Transition = Transition.hard_cut
    sfx: list[Sfx] = Field(default_factory=list)
    asset: Asset = Field(default_factory=Asset)
    # v1.1
    visual_cue: str = Field("", description="the script's SHOW: cue for these words")
    cue_override: str | None = Field(None, description="why the Director did not follow the visual cue")
    sync: list[SyncPoint] = Field(default_factory=list)
    cut_snap: CutSnap = CutSnap.pause
    picture_offset: float = Field(
        0.0, ge=-1.5, le=1.5,
        description="seconds the picture cut at the END of this beat moves vs the audio boundary: "
                    "+ = picture cuts late (the next line's audio leads: J-cut), - = early (this audio trails: L-cut)")
    energy: Energy = Energy.normal
    backdrop_asset: Asset = Field(default_factory=Asset)
    act: str | None = None
    # v1.2
    source_class: SourceClass | None = Field(None, description="planned picture source; inferred from shot.type if omitted")
    source_reason: str = Field("", description="one line: why this source class")
    needs_review: str | None = Field(None, description="set when a person must act, e.g. 'needs licensed news clip'")
    # v1.3
    editorial: EditorialNote | None = Field(None, description="optional editorial intent: purposes, media role, subject")

    @model_validator(mode="after")
    def _source_class(self) -> "Beat":
        if self.source_class is None:
            self.source_class = infer_source_class(self.shot)
        elif self.shot.type not in SOURCE_CLASS_SHOT[self.source_class] and not self.asset.uri:
            raise ValueError(f"{self.id}: source_class {self.source_class.value} doesn't match shot type "
                             f"{self.shot.type.value}")
        return self

    @property
    def duration(self) -> float:
        if self.start is None or self.end is None:
            raise ValueError(f"beat {self.id} has no timing; call ShotList.resolve_timing")
        return self.end - self.start


class VoRef(BaseModel):
    file: str
    alignment: str


class Captions(BaseModel):
    file: str | None = None
    burn_in: bool = False


class MusicCue(BaseModel):
    track: str
    start: float = 0.0
    end: float | None = None
    duck_under_vo: bool = True
    gain_db: float = -18.0


class Act(BaseModel):
    """v1.1: a story act; music changes per act and risers lead into it."""

    id: str
    name: str
    start_word: int = Field(ge=0)
    music: str = Field("", description="music mood for the act; empty: the bible's music_by_stage decides")
    start: float | None = None


class ShotList(BaseModel):
    schema_version: Literal["1.0", "1.1", "1.2", "1.3"] = "1.3"
    video_id: str
    channel: str
    vo: VoRef
    captions: Captions = Field(default_factory=Captions)
    music: list[MusicCue] = Field(default_factory=list)
    acts: list[Act] = Field(default_factory=list)
    room_tone: bool = True
    story: StoryContext | None = Field(None, description="v1.3: what the whole video is about")
    beats: list[Beat] = Field(..., min_length=1)

    @model_validator(mode="after")
    def _contiguous(self) -> "ShotList":
        ids = [b.id for b in self.beats]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate beat ids")
        for prev, nxt in zip(self.beats, self.beats[1:], strict=False):
            if nxt.words.start != prev.words.end + 1:
                raise ValueError(
                    f"beats must cover the words contiguously: {prev.id} ends at word "
                    f"{prev.words.end}, {nxt.id} starts at {nxt.words.start}"
                )
        if self.beats[0].words.start != 0:
            raise ValueError("first beat must start at word 0")
        return self

    def resolve_timing(self, alignment: WordAlignment, min_beat: float = 0.4) -> "ShotList":
        """Derive start/end, text and every word-anchored moment from the word alignment.

        Each cut lands per the outgoing beat's `cut_snap` (default: midpoint of the pause after
        its last word, so a picture change never clips a word), then moves by `picture_offset`
        for J/L cuts. Sync points, word-anchored SFX and overlays get times relative to their
        beat; acts get start times.
        """
        words = alignment.words
        if self.beats[-1].words.end != len(words) - 1:
            raise ValueError(
                f"beats cover words 0..{self.beats[-1].words.end} but alignment has {len(words)} words"
            )
        out = self.model_copy(deep=True)
        n = len(out.beats)
        cuts = []
        for i, beat in enumerate(out.beats[:-1]):
            last, nxt = words[beat.words.end], words[beat.words.end + 1]
            base = (last.end + nxt.start) / 2 if beat.cut_snap == CutSnap.pause else max(last.end, nxt.start - 2 / 30)
            cuts.append(base + beat.picture_offset)
        end = max(words[-1].end + 0.6, alignment.duration)
        # keep every beat at least min_beat long after offsets
        bounds = [0.0] + cuts + [end]
        for i in range(1, n):
            bounds[i] = max(bounds[i], bounds[i - 1] + min_beat)
        for i in range(n - 1, 0, -1):
            bounds[i] = min(bounds[i], bounds[i + 1] - min_beat)
        for i, beat in enumerate(out.beats):
            beat.start, beat.end = round(bounds[i], 3), round(bounds[i + 1], 3)
            beat.text = " ".join(w.word for w in words[beat.words.start : beat.words.end + 1])

            def rel(word_idx: int, what: str) -> float:
                if not beat.words.start <= word_idx <= beat.words.end:
                    raise ValueError(f"{beat.id}: {what} word {word_idx} is outside the beat's words")
                return round(max(0.0, words[word_idx].start - beat.start), 3)

            for sp in beat.sync:
                sp.at = rel(sp.word, "sync")
            for fx in beat.sfx:
                if fx.at_word is not None:
                    fx.offset = rel(fx.at_word, "sfx")
            for ov in beat.shot.graphic_overlays:
                ov.at = rel(ov.at_word, "overlay") if ov.at_word is not None else 0.0
        for act in out.acts:
            act.start = round(words[act.start_word].start if act.start_word else 0.0, 3)
            for beat in out.beats:
                if beat.words.start <= act.start_word <= beat.words.end and act.start_word:
                    act.start = beat.start  # acts begin on a cut
        for beat in out.beats:  # tag beats with their act
            for act in out.acts:
                if beat.words.start >= act.start_word:
                    beat.act = act.id
        return out

    @property
    def duration(self) -> float:
        return self.beats[-1].end or 0.0
