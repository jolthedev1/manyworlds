"""Render a mechanism graphic (studio.schemas.graphics.MechanismProps) to a transparent clip.

Manim Community draws only the diagram; the clip has an alpha channel (VP9 WebM) and Remotion places
it over the brand's page with the shared header and source line. Clips are cached by content (props,
theme, length, the scene code itself), so a re-render of an unchanged beat is free.

Requirements on the render host: `pip install manim fonttools brotli` and the Pango/Cairo libraries
(Debian/Ubuntu: libpango1.0-dev libcairo2-dev). `studio.doctor` reports whether they are present.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[2]
SCENES_FILE = Path(__file__).with_name("scenes.py")
FONT_DIR = ROOT / "renderer" / "public" / "fonts"
SCENES = {"flow": "Flow", "breakdown": "Breakdown", "cycle": "Cycle", "transform": "Transform",
          "curve_shift": "CurveShift"}


class MechanismUnavailable(RuntimeError):
    pass


def available() -> bool:
    return importlib.util.find_spec("manim") is not None


def family(css: str) -> str:
    """First family of a CSS font stack: "'Libre Franklin', Arial" -> "Libre Franklin"."""
    return css.split(",")[0].strip().strip("'\"")


def theme_from(bible, palette=None, typography=None, *, over_media: bool = False) -> dict:
    """The colours and fonts a mechanism is drawn in: the brand's paper page when the brand's full-screen
    graphics sit on paper (and the beat has no backdrop), else the channel palette."""
    pal = palette or bible.palette
    typo = typography or bible.typography
    brand = getattr(bible, "brand", None)
    if brand is not None and brand.card == "paper" and not over_media:
        p = brand.paper
        colours = {"ink": p.ink, "muted": p.muted, "rule": p.rule, "surface": p.surface, "pen": brand.pen}
    else:
        colours = {"ink": pal.text, "muted": pal.muted, "rule": pal.muted, "surface": pal.surface,
                   "pen": (brand.pen if brand is not None else pal.accent)}
    return {**colours, "accent_2": pal.accent_2, "font": family(typo.heading if (typo.heading_weight or 400) >= 600 else typo.body),
            "mono": family(typo.numeric), "hand": family(brand.hand_font) if brand is not None else family(typo.body)}


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def font_files(theme: dict, cache: Path) -> list[Path]:
    """TTF copies of the vendored web fonts the theme names (Pango cannot read woff2)."""
    out = []
    names = {theme.get(k) for k in ("font", "mono", "hand") if theme.get(k)}
    for name in names:
        for src in sorted(FONT_DIR.glob(f"{_slug(name)}-*.woff2")):
            dst = cache / (src.stem + ".ttf")
            if not dst.exists():
                try:
                    from fontTools.ttLib import TTFont
                except ImportError:
                    return out  # system fonts only; Pango falls back
                f = TTFont(str(src))
                f.flavor = None
                cache.mkdir(parents=True, exist_ok=True)
                f.save(str(dst))
            out.append(dst)
    return out


def cache_key(props: dict, theme: dict, seconds: float, delay: float, fps: int, width: int, height: int) -> str:
    blob = json.dumps({"p": props, "t": theme, "s": round(seconds, 2), "d": round(delay, 2), "f": fps,
                       "w": width, "h": height, "code": hashlib.sha256(SCENES_FILE.read_bytes()).hexdigest()},
                      sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()[:20]


def _manim(cmd: list[str], env: dict) -> None:
    r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=900, check=False)
    if r.returncode != 0:
        raise RuntimeError(f"manim failed ({r.returncode}): {(r.stderr or r.stdout)[-1500:]}")


def render_mechanism(props: dict, theme: dict, seconds: float, out_dir: Path, *, delay: float = 0.0, fps: int = 30,
                     width: int = 1920, height: int = 1080, cache_dir: Path | None = None,
                     runner: Callable[[list[str], dict], None] | None = None) -> Path:
    """Render (or reuse) the clip for one mechanism beat; returns the .webm path in out_dir."""
    if runner is None and not available():
        raise MechanismUnavailable("mechanism beats need Manim on the render host: pip install manim fonttools brotli "
                                   "(and libpango1.0-dev libcairo2-dev)")
    scene = SCENES[props["template"]]
    key = cache_key(props, theme, seconds, delay, fps, width, height)
    cache = cache_dir or Path(os.environ.get("STUDIO_MECH_CACHE", Path.home() / ".cache" / "studio" / "mechanism"))
    cached = cache / f"{key}.webm"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"mech_{key}.webm"
    if cached.exists():
        shutil.copy(cached, out)
        return out
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        spec = Path(tmp) / "spec.json"
        spec.write_text(json.dumps({"props": props, "theme": theme, "seconds": seconds, "delay": delay}))
        env = {**os.environ, "MW_MECH_SPEC": str(spec),
               "MW_MECH_FONTS": os.pathsep.join(str(p) for p in font_files(theme, cache / "fonts"))}
        cmd = [sys.executable, "-m", "manim", "render", "--format", "webm", "--transparent", "--fps", str(fps),
               "--resolution", f"{width},{height}", "--media_dir", str(Path(tmp) / "media"), "--output_file", key,
               "--disable_caching", "--progress_bar", "none", "--verbosity", "WARNING", str(SCENES_FILE), scene]
        (runner or _manim)(cmd, env)
        made = sorted((Path(tmp) / "media").rglob(f"{key}*.webm"))
        if not made:
            raise RuntimeError(f"manim produced no clip for {scene}")
        shutil.copy(made[0], cached)
    shutil.copy(cached, out)
    return out
