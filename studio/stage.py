"""v2.5 Stage: the pipeline side of the house scene grammar (the components are in renderer/src/kit/stage).

What lives here is the judgement the renderer cannot make:

- `placement`  where a real photo goes: full-bleed only when it has the pixels, the orientation and a
               literal subject; a face becomes a `portrait_frame`; everything else a `photo_prop`.
- `treatment_for`  the on-stage treatment a picture may get: grading is a derivative, so pictures whose
               licence forbids it are shown untouched (`none`), whatever the scene would like.
- `localise_media` copies a Stage scene's local pictures into the render's public dir and rewrites props.
- `doc_quote_lines`  the retypeset quote's line breaks (same budget as the renderer): QC can reject an
               excerpt that would not fit in four lines before anything renders.

Rules for which scene to use when: docs/STAGE.md.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from .schemas.graphics import DOCQUOTE_MAX_CHARS, STAGE_COMPONENTS
from .schemas.stage import RenderStage, StageChapter, StageStyle

# A photo may run full-bleed (a plain image beat) only above these.
FULL_BLEED_MIN_W = 1600
FULL_BLEED_MIN_ASPECT = 1.4
FULL_BLEED_MIN_LITERAL = 0.7


def placement(width: int, height: int, *, literal: float = 1.0, face: bool = False) -> str:
    """'full_bleed' | 'portrait_frame' | 'photo_prop' for a real photo.

    literal: 0..1, how directly the picture shows what the narration says (the vision QC relevance score).
    face: the picture is a portrait of a named person (portrait_frame, whatever its size).
    A low-res, portrait-orientation or only loosely literal picture never fills the frame: it becomes an
    object on the stage (a print or polaroid), where its size and its looseness read as intentional."""
    if face:
        return "portrait_frame"
    if width >= FULL_BLEED_MIN_W and width / max(1, height) >= FULL_BLEED_MIN_ASPECT and literal >= FULL_BLEED_MIN_LITERAL:
        return "full_bleed"
    return "photo_prop"


def treatment_for(kind: str, *, may_alter: bool) -> str:
    """The stage treatment for a picture. kind: portrait | photo | archive | illustration.
    may_alter: studio.art.finish.may_finish(licence, restrictions): False means show it untouched."""
    if not may_alter:
        return "none"
    return {"portrait": "bw", "archive": "duotone", "photo": "color", "illustration": "color"}.get(kind, "color")


def _media_refs(props: dict) -> list[tuple[dict, str]]:
    refs: list[tuple[dict, str]] = []
    for key in ("src", "thumb_src"):
        if props.get(key):
            refs.append((props, key))
    for person in props.get("people") or []:
        if isinstance(person, dict) and person.get("src"):
            refs.append((person, "src"))
    if isinstance(props.get("portrait"), dict) and props["portrait"].get("src"):
        refs.append((props["portrait"], "src"))
    return refs


def localise_media(component: str, props: dict, public_dir: Path, rel_dir: Path, prefix: str) -> dict:
    """Copy a Stage scene's pictures that are local files into public_dir/rel_dir and point the props at
    the copies (paths already relative to the public dir, and URLs, are left alone). Returns new props."""
    if component not in STAGE_COMPONENTS:
        return props
    import copy
    out = copy.deepcopy(props)
    for k, (holder, key) in enumerate(_media_refs(out)):
        src = Path(str(holder[key]))
        if str(holder[key]).startswith(("http:", "https:", "data:")) or not src.is_absolute() or not src.exists():
            continue
        rel = rel_dir / f"{prefix}_{k}{src.suffix.lower()}"
        (public_dir / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(src, public_dir / rel)
        holder[key] = rel.as_posix()
    return out


def render_stage(style: StageStyle | None, chapters: list[tuple[float, str]] | None = None, fps: int = 30) -> RenderStage | None:
    """The plan's stage from the brand's style and (seconds, label) chapters, numbered 1..n."""
    if style is None:
        return None
    chs = [StageChapter(start_frame=round(t * fps), label=label, number=i + 1) for i, (t, label) in enumerate(chapters or [])]
    return RenderStage.from_style(style, chs)


def doc_quote_lines(text: str, *, chars_per_line: int = 46) -> list[str]:
    """Greedy line breaks at the renderer's default measure (~46 serif characters per line at 68 px in the
    1420 px column). The renderer shrinks the type to keep within four lines; past DOCQUOTE_MAX_CHARS no size
    is legible, which the schema already rejects."""
    lines: list[str] = []
    cur = ""
    for w in text.split():
        nxt = f"{cur} {w}".strip()
        if cur and len(nxt) > chars_per_line:
            lines.append(cur)
            cur = w
        else:
            cur = nxt
    if cur:
        lines.append(cur)
    return lines


__all__ = ["placement", "treatment_for", "localise_media", "render_stage", "doc_quote_lines", "DOCQUOTE_MAX_CHARS",
           "FULL_BLEED_MIN_W", "FULL_BLEED_MIN_ASPECT", "FULL_BLEED_MIN_LITERAL"]
