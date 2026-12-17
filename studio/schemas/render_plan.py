"""RenderPlan: the contract between the Python pipeline and the Remotion renderer.

Everything is in frames and resolved file paths, so the renderer does no timing logic
of its own and the same shot list always renders the same video.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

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
    schema_version: Literal["1.0", "1.1", "1.2"] = "1.2"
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
