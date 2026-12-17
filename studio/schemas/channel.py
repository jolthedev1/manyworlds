"""Channel bible and quality bar."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

from .stage import StageStyle


class Palette(BaseModel):
    background: str = "#0E0F12"
    surface: str = "#1A1C22"
    text: str = "#F3F1EA"
    muted: str = "#9A9890"
    accent: str = "#E8B44A"
    accent_2: str = "#4FA3A5"
    negative: str = "#D9614C"


class Typography(BaseModel):
    # fonts must be installed on the render host; Caladea/Inter are open-licensed and installed here
    heading: str = "Georgia, Caladea, 'Times New Roman', serif"
    body: str = "'Helvetica Neue', Inter, Arial, sans-serif"
    numeric: str = "Inter, 'Helvetica Neue', Arial, sans-serif"
    heading_weight: int | None = Field(None, ge=100, le=900, description="v1.9: title weight (None = 400, the serif look)")
    heading_tracking: str | None = Field(None, description="v1.9: title letter-spacing, e.g. -0.02em")
    label: str | None = Field(None, description="v2.1: kickers, labels and source lines (None = body font)")


class PacingTargets(BaseModel):
    avg_shot_seconds: float = 4.0
    hook_shot_seconds: float = 2.5
    min_visual_changes_per_minute: float = 10.0
    hook_seconds: float = 30.0
    runtime_minutes: tuple[float, float] = (12.0, 20.0)


class VisualTargets(BaseModel):
    """v1.1: enforced by final QC (share of runtime)."""

    max_text_card_share: float = Field(0.10, ge=0, le=1, description="full-screen text cards on a flat background")
    max_graphic_share: float = Field(0.25, ge=0, le=1, description="all coded graphics, composited or not")
    max_slide_frames_share: float = Field(0.10, ge=0, le=1, description="sampled frames the slide detector flags")
    min_relevance: float = Field(0.6, ge=0, le=1, description="mean vision-model relevance score")
    max_dead_seconds: float = Field(0.5, ge=0, description="longest allowed run of near-empty/dark frames")
    high_energy_max_avg_shot: float = Field(2.0, gt=0, description="seconds; quick 3-4 shot sequences per sentence")
    hold_min_shot: float = Field(2.5, gt=0, description="seconds; reveals get room")


class Range(BaseModel):
    min: float = Field(ge=0, le=1)
    max: float = Field(ge=0, le=1)


class SourceMix(BaseModel):
    """v1.2: target share of runtime per picture source, enforced by final QC.

    Shares are of the beats' final assets (after fallbacks). AI = stills + video. Graphics =
    charts, numbers, maps and the evidence kit. Text cards (a subset of graphics) have their own cap.
    """

    real_broll: Range = Field(default_factory=lambda: Range(min=0.40, max=0.55))
    ai: Range = Field(default_factory=lambda: Range(min=0.20, max=0.35))
    graphics: Range = Field(default_factory=lambda: Range(min=0.15, max=0.25))
    max_text_card: float = Field(0.10, ge=0, le=1)
    ai_video_max_beats: int = Field(4, ge=0, description="hero beats only: cold open, act breaks, reveals")
    ai_video_max_usd: float = Field(8.0, ge=0)
    allow_reuse_in_channel: bool = Field(False, description="may a sourced asset appear in two videos of this channel")
    min_sourcing_score: float = Field(0.45, ge=0, le=1, description="below this, the beat falls back")


class VisualStyle(BaseModel):
    """v1.1: how generated images look on this channel (prompt suffix sent to the image model)."""

    image_prompt: str = Field(
        "cinematic editorial illustration, painterly realism, dramatic chiaroscuro lighting, muted teal and amber "
        "grade, 35mm film grain, shallow depth of field, no text, no logos, no recognisable people")
    negative_prompt: str = "text, letters, watermark, logo, brand, recognisable face, celebrity, cartoon, 3d render, flat vector"
    grade: str = Field("teal-amber", description="colour grade name for stand-ins and LUTs")


class ReferenceVideo(BaseModel):
    """v1.1: the bar. Contact sheets of these anchor the watchability judge."""

    title: str
    url: str = ""
    why: str = Field("", description="what to learn from it")
    contact_sheet: str | None = Field(None, description="path to a contact sheet image, if made")
    notes: str = Field("", description="what the edit does: pacing, evidence on screen, sound")


class SoundDesign(BaseModel):
    music_by_stage: dict[str, str] = Field(default_factory=lambda: {
        "cold_open": "tense", "stakes": "tense", "mystery": "curious", "reveal": "reveal",
        "escalation": "drive", "payoff": "resolve", "exit": "resolve"})
    music_gain_db: float = -16.0
    room_tone_db: float = -42.0
    sfx_gain_db: float = -10.0
    reveal_hits: bool = True
    act_risers: bool = True
    transition_whooshes: bool = True
    source_audio: bool = Field(True, description="v1.3: use sourced footage's own sound as ambience where it helps")
    source_audio_db: float = Field(-24.0, description="v1.3: ambience bed level under narration")
    # v1.8: the music director
    music_library: str | None = Field(None, description="folder of licensed music WAVs (each with a license record); "
                                      "empty: the score is synthesized")
    snap_cuts_to_music: bool = Field(True, description="nudge cuts in high-energy runs onto music beats (in word gaps)")
    duck_threshold: float = Field(0.03, gt=0, le=1, description="voice level that starts ducking the music")
    duck_ratio: float = Field(8.0, ge=1, le=20, description="how hard the voice ducks the music")
    duck_attack_ms: float = Field(20.0, ge=1, le=500)
    duck_release_ms: float = Field(400.0, ge=10, le=3000)


class Texture(BaseModel):
    grain: float = Field(0.06, ge=0, le=0.3)
    vignette: float = Field(0.35, ge=0, le=1)
    drift: bool = True
    motion_blur: bool = True


class MediaStrategy(str, Enum):
    """Which modality leads this property. Guides the editor; it is not a quota."""

    authentic_led = "authentic_led"    # real-world documentary/business: real footage and evidence carry it
    generated_led = "generated_led"    # illustrated/animated properties: generated imagery is the primary medium
    graphic_led = "graphic_led"        # data explainers: motion graphics carry it
    balanced = "balanced"


class VoiceProfile(BaseModel):
    """v1.8: the narrator as a character, shown rather than described. A list of rules produces safe,
    average prose; a person with a point of view, a sense of humour and example paragraphs does not."""

    character: str = Field(description="who the narrator is, in a paragraph: history, temperament, what they love")
    worldview: str = Field(description="what they believe about the subject; the opinion that gives lines their edge")
    humor: str = Field(description="what kind of funny, how often, and what they never joke about")
    moves: list[str] = Field(default_factory=list, description="signature moves, each with a one-line example")
    rhythm: str = Field("", description="how sentences move: lengths, where the short ones land, how a section ends")
    loves: list[str] = Field(default_factory=list, description="words, images and kinds of detail the voice reaches for")
    avoids: list[str] = Field(default_factory=list, description="habits that kill the voice (beyond banned phrases)")
    exemplars: list[str] = Field(default_factory=list, description="original paragraphs in the voice, on other topics")
    audience: list[str] = Field(default_factory=list, description="viewer personas for the panel: who they are, when they leave")


class PaperCard(BaseModel):
    """v1.9: the light 'page' full-screen graphics sit on (charts, numbers, chapter cards)."""

    paper: str = "#EEE8DC"
    surface: str = "#F6F2EA"
    ink: str = "#17191E"
    muted: str = "#6E6A62"
    rule: str = "#CFC6B4"
    margin: str = "#D8452B"


class Brand(BaseModel):
    """v1.9: the channel's identity as one kit, so charts, cards, captions, the corner mark and the
    thumbnails read as the same channel. A bible without it renders the neutral kit look."""

    name: str = Field(description="the channel name as it appears on screen")
    tagline: str = ""
    concept: str = Field("", description="the idea behind the look, in a sentence (briefs the art director)")
    card: Literal["paper", "dark"] = Field("dark", description="what full-screen graphics sit on")
    paper: PaperCard = Field(default_factory=PaperCard)
    pen: str = Field("#D8452B", description="the signature mark colour: circles, underlines, ticks")
    pen_marks: bool = Field(True, description="hand-drawn circles/underlines on the key figure of a chart")
    hand_font: str = Field("'Patrick Hand', 'Comic Neue', cursive", description="font for pen notes")
    note_style: Literal["hand", "italic"] = Field("hand", description="v2.1: pen notes as handwriting or as an "
                                                                       "editor's italic annotation")
    page: Literal["ruled", "rag"] = Field("ruled", description="v2.1: the paper card: ruled ledger page with a margin "
                                                                "line, or plain rag stock (fibre, no rules)")
    finish: dict | None = Field(None, description="v2.1: the finishing pass every still gets so archive pictures "
                                                   "and generated plates read as one printed batch "
                                                   "(studio.art.finish.Finish fields: mode, ink, paper, spot, ...)")
    thumbnail: Literal["paper_strip", "ledger_plate"] = Field(
        "paper_strip", description="v2.1: thumbnail layout: words on a torn paper strip over the picture, or the "
                                   "picture printed as a plate beside large words on the channel's paper")
    bug: bool = Field(True, description="small channel mark in a corner of every frame")
    bug_corner: Literal["top_left", "top_right"] = "top_right"
    chapter_label: str = Field("", description="word before chapter numbers on chapter cards, e.g. ITEM")
    thumbnail_rules: list[str] = Field(default_factory=list, description="brand rules every thumbnail follows")
    stage: StageStyle | None = Field(None, description="v2.5: the Stage scene grammar every episode is set on "
                                     "(docs/STAGE.md); None = the paper/dark card look")


class ChannelBible(BaseModel):
    id: str
    name: str
    niche: str
    angle: str = Field(description="why the channel exists: the gap it fills and its twist")
    narrator_persona: str
    voice_id: str
    delivery_direction: str
    point_of_view: str
    formats: list[str]
    palette: Palette = Field(default_factory=Palette)
    typography: Typography = Field(default_factory=Typography)
    image_style: str = Field(description="clearly illustrated style, not photoreal")
    pacing: PacingTargets = Field(default_factory=PacingTargets)
    banned_phrases: list[str] = Field(default_factory=list)
    banned_visuals: list[str] = Field(default_factory=list)
    pronunciations: dict[str, str] = Field(default_factory=dict)
    media_mix: dict[str, float] = Field(
        default_factory=dict, description="target share of runtime by shot type"
    )
    # v1.1
    visual_targets: VisualTargets = Field(default_factory=VisualTargets)
    source_mix: SourceMix = Field(default_factory=SourceMix)
    visual_style: VisualStyle = Field(default_factory=VisualStyle)
    reference_videos: list[ReferenceVideo] = Field(default_factory=list)
    sound: SoundDesign = Field(default_factory=SoundDesign)
    texture: Texture = Field(default_factory=Texture)
    tts_model: str = Field("s3-pro", description="Fish model id (s3-pro, drama-3, ...)")
    # v1.3
    media_strategy: MediaStrategy = Field(MediaStrategy.authentic_led, description="which modality leads; guidance, not a quota")
    style: str | None = Field(None, description="style card id from styles/ (the property's artistic identity)")
    # v1.8
    voice: VoiceProfile | None = Field(None, description="the narrator as a character (script lab); None = persona line only")
    # v1.9
    brand: Brand | None = Field(None, description="the channel identity kit; None = neutral kit look")


class QualityCriterion(BaseModel):
    id: str
    question: str
    how_checked: str = Field(description="automated, judge, or watch-through")


class QualityBar(BaseModel):
    channel: str
    criteria: list[QualityCriterion]
