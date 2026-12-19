"""RenderPlan: the contract between the Python pipeline and the Remotion renderer.

Everything is in frames and resolved file paths, so the renderer does no timing logic
of its own and the same shot list always renders the same video.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .channel import Brand, Palette, Typography
from .stage import RenderStage


class RenderCamera(BaseModel):
    move: str = "static"
    start_scale: float = 1.0
    end_scale: float = 1.0
    ease: str = "easeInOut"
    delay_frames: int = Field(0, ge=0, description="v1.7: hold the frame this long before the move starts (a reveal)")
    focus_x: float = Field(0.5, ge=0, le=1, description="v1.7: push/pull origin, 0..1 across (the picture's subject)")
    focus_y: float = Field(0.5, ge=0, le=1, description="v1.7: push/pull origin, 0..1 down")


class RenderOverlay(BaseModel):
    kind: str
    text: str
    subtext: str | None = None


class RenderBackdrop(BaseModel):
    """v1.1: media a graphic beat is composited over."""

    kind: Literal["image", "video"]
    src: str
    dim: float = Field(0.55, ge=0, le=0.95)
    blur: float = Field(0.0, ge=0, le=24)
    camera: RenderCamera = Field(default_factory=RenderCamera)


class RenderSync(BaseModel):
    """v1.1: a word-anchored animation moment, in frames from the beat start."""

    frame: int = Field(ge=0)
    event: Literal["land", "highlight", "reveal", "hit"]
    target: str | None = None


class RenderGraphicOverlay(BaseModel):
    """v1.1: lower_third / number_callout over a media (or graphic) beat; frames from beat start."""

    component: str
    props: dict = Field(default_factory=dict)
    provenance: str | None = Field(None, description="v1.2: illustrative / recreated graphics carry an on-screen label")
    start_frame: int = Field(0, ge=0)
    duration_frames: int | None = Field(None, gt=0, description="to the beat end if omitted")


# v2.6 motion continuity. The renderer's house transitions: the first four are the v1 set; `push` moves the camera
# across the Stage to the next scene (one continuous set), `slide` lays the next scene over like a sheet of paper,
# `iris` opens the next scene through a ring of the accent. Unknown names render as a hard cut.
TRANSITIONS = ("hard_cut", "crossfade", "dip_to_black", "whip", "push", "slide", "iris")


class RenderCarry(BaseModel):
    """v2.6: a shared element carried across the cut into this beat: the previous scene's `source` slot flies
    and morphs into this scene's `target` slot (a hero figure into its bar's value, a roster portrait into the
    portrait frame, a quote's highlight into a hero number). Slot names: studio.motion.CARRY_SLOTS."""

    model_config = ConfigDict(extra="forbid")

    source: str = Field(min_length=1, description="slot in the previous scene, e.g. 'figure', 'person:0', 'highlight'")
    target: str = Field(min_length=1, description="slot in this scene, e.g. 'value:0', 'portrait', 'figure'")
    reveal: Literal["auto", "expand", "cut"] = Field(
        "auto", description="how this scene appears around the flight: auto = by transition_in (a hard cut becomes "
        "a crossfade); expand = it opens out of the carried element; cut = a match cut (the element flies alone)")
    frames: int | None = Field(None, ge=6, le=45, description="flight length; default: the transition's, else 20")


class RenderSequence(BaseModel):
    """v2.6: consecutive Stage scenes that are ONE continuous camera move: one backdrop (texture, rules, dust,
    ghost words keep moving across the cuts), the camera drifting through each scene and panning to the next."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    beats: list[str] = Field(min_length=2, description="beat ids, consecutive and contiguous in time")
    direction: Literal["right", "left", "down", "up"] = "right"
    drift: float = Field(12.0, ge=0, le=60, description="camera drift during a scene, px/s at 1080p")
    pan_frames: int = Field(14, ge=8, le=45, description="length of the pan between two scenes")


class RenderMotion(BaseModel):
    """v2.6 house motion. Present = on: nothing on the Stage sits fully still for more than ~2 s (a slow camera
    creep on every scene, a wandering key light, a sheen across accent highlights). Absent = the v2.5 look."""

    model_config = ConfigDict(extra="forbid")

    micro: bool = Field(True, description="micro-motion on stage scenes (creep, light wander, highlight sheen)")
    carry_frames: int = Field(20, ge=6, le=45, description="default flight length of a carry")


class RenderBeat(BaseModel):
    id: str
    start_frame: int
    duration_frames: int = Field(gt=0)
    kind: Literal["image", "video", "graphic"]
    src: str | None = Field(None, description="path relative to the renderer's public dir")
    camera: RenderCamera = Field(default_factory=RenderCamera)
    graphic: dict | None = Field(None, description="{component, props}")
    overlay: RenderOverlay | None = None
    transition_in: str = "hard_cut"
    credit: str | None = Field(None, description="attribution shown on screen")
    # v1.1
    backdrop: RenderBackdrop | None = None
    graphic_overlays: list[RenderGraphicOverlay] = Field(default_factory=list)
    sync: list[RenderSync] = Field(default_factory=list)
    # v1.7
    reveal_frame: int = Field(0, ge=0, description="beat-local frame the payoff lands: the overlay waits until then")
    # v2.6
    transition_frames: int | None = Field(None, ge=2, le=45, description="length of transition_in; None = house default")
    carry: RenderCarry | None = Field(None, description="v2.6: a shared element carried in from the previous scene")
    # 1.3
    callback: bool = Field(False, description="1.3: a deliberate callback to words shown >= 90 s earlier, with a new "
                           "highlight (the variety lint does not count it as repeated text)")
    # v3 Look (docs/LOOK.md): the world the beat is set in; None = the Stage as before
    world: dict | None = Field(None, description="v3 Look: {name: vault|desk|archive|map|street|spotlight, temp, field, "
                               "photo, kicker, title, set_piece, props, seed}; written by studio.look.apply_worlds")


class RenderCaptionWord(BaseModel):
    text: str
    start_frame: int
    end_frame: int


class RenderCaption(BaseModel):
    start_frame: int
    end_frame: int
    text: str
    words: list[RenderCaptionWord] = Field(default_factory=list, description="v1.1: for word-highlight captions")


class RenderEmphasisWord(BaseModel):
    text: str
    start_frame: int
    end_frame: int
    key: bool = False


class RenderEmphasis(BaseModel):
    """v1.2: styled type for a moment the editor chose (a key number, a reveal), timed to the words."""

    start_frame: int
    end_frame: int
    kind: Literal["number", "reveal", "phrase"]
    words: list[RenderEmphasisWord]
    position: Literal["lower_left", "lower_center", "center", "upper_left"] = "lower_left"


class RenderTexture(BaseModel):
    """v1.1: the finishing layer over the whole frame."""

    grain: float = Field(0.06, ge=0, le=0.3, description="film grain opacity")
    vignette: float = Field(0.35, ge=0, le=1)
    drift: bool = Field(True, description="subtle camera drift on every still, even 'static' ones")
    motion_blur: bool = Field(True, description="blur on fast camera moves and whips")


class RenderAudio(BaseModel):
    src: str
    start_frame: int = 0
    volume: float = 1.0


class RenderGraphics(BaseModel):
    """v1.2: the property's graphics treatment (from its style card)."""

    line_weight: float = Field(3.0, gt=0, le=12, description="px at 1080p for chart lines; 3 = kit default")
    corner_radius: float = Field(6.0, ge=0, le=40, description="px at 1080p; 6 = kit default")
    motion: str = Field("", description="how graphics build (draw-on, slide, stamp ...)")
    label_provenance: bool = Field(True, description="show ILLUSTRATIVE / RECREATION tags on such graphics")


class RenderPlan(BaseModel):
    schema_version: Literal["1.0", "1.1", "1.2", "1.3"] = "1.3"
    video_id: str
    fps: int = 30
    width: int = 1920
    height: int = 1080
    duration_frames: int
    palette: Palette
    typography: Typography
    beats: list[RenderBeat]
    captions: list[RenderCaption] = Field(default_factory=list)
    burn_in_captions: bool = False
    caption_style: Literal["clean", "word_highlight"] = Field(
        "clean", description="v1.1: word_highlight = big bold captions with the spoken word lit (Shorts)")
    caption_preset: str = Field("documentary", description="v1.2: caption preset from the style card "
                                "(documentary, editorial, playful, clean, kinetic)")
    emphasis: list[RenderEmphasis] = Field(default_factory=list, description="v1.2: editorial emphasis type events")
    graphics: RenderGraphics = Field(default_factory=RenderGraphics, description="v1.2: graphics treatment")
    texture: RenderTexture = Field(default_factory=RenderTexture)
    brand: Brand | None = Field(None, description="v1.9: channel identity kit (paper cards, pen marks, corner mark)")
    stage: RenderStage | None = Field(None, description="v2.5: the Stage scene grammar (dark stage, one accent, "
                                      "chapter tag, channel bug); None = the paper/neutral look as before")
    audio: list[RenderAudio] = Field(default_factory=list, description="usually one pre-mixed track")
    # v2.6 motion continuity (all optional: a plan without them renders exactly as before)
    sequences: list[RenderSequence] = Field(default_factory=list, description="v2.6: continuous camera moves")
    motion: RenderMotion | None = Field(None, description="v2.6: house micro-motion; None = the v2.5 look")

    @model_validator(mode="after")
    def _motion(self) -> "RenderPlan":
        """v2.6 structure: a carry needs a scene right before it; a sequence is two or more consecutive,
        contiguous graphic beats (no footage, no backdrop media) and no beat is in two sequences."""
        if not self.sequences and not any(b.carry for b in self.beats):
            return self
        order = sorted(self.beats, key=lambda b: b.start_frame)
        index = {b.id: i for i, b in enumerate(order)}
        for i, b in enumerate(order):
            if b.carry and (i == 0 or order[i - 1].start_frame + order[i - 1].duration_frames != b.start_frame):
                raise ValueError(f"beat {b.id}: a carry needs a scene ending exactly where this one starts")
        seen: set[str] = set()
        for sq in self.sequences:
            missing = [x for x in sq.beats if x not in index]
            if missing:
                raise ValueError(f"sequence {sq.id}: unknown beats {missing}")
            if seen & set(sq.beats):
                raise ValueError(f"sequence {sq.id}: beats {sorted(seen & set(sq.beats))} are already in a sequence")
            seen |= set(sq.beats)
            ix = [index[x] for x in sq.beats]
            if ix != list(range(ix[0], ix[0] + len(ix))):
                raise ValueError(f"sequence {sq.id}: beats must be consecutive, in order")
            for a, b in zip(sq.beats, sq.beats[1:], strict=False):
                pa, pb = order[index[a]], order[index[b]]
                if pa.start_frame + pa.duration_frames != pb.start_frame:
                    raise ValueError(f"sequence {sq.id}: {a} and {b} are not contiguous")
            for x in sq.beats:
                bt = order[index[x]]
                if bt.kind != "graphic" or bt.backdrop is not None:
                    raise ValueError(f"sequence {sq.id}: {x} is not a Stage scene (graphic beat without backdrop media)")
        return self
