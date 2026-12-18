"""Palette and type discipline on a render plan (check T4 of docs/audit/VISUAL_AUDIT.md §6.2, plan half; the pixel
half is `pixel_qc.palette_pixels`).

- `two_accents`: on a Stage plan the plan palette's accent (captions, kit overlays) must BE the stage accent: ep01 v8
  carried vermilion #E0532F next to the stage's burnt orange #D9822B and both reached the screen.
- `palette_discipline`: every #RRGGBB in graphic props, overlays and the caption style must be a house colour
  (studio/craft/brand_tokens.json, or the plan's own stage override) or one of the neutrals.
- `typeface_cap`: the faces that can reach the screen (the stage's roles, the caption face, and the plan typography
  when anything renders outside the stage) stay within `max_typefaces`.

`unify_palette(palette, stage)` is the fix the plan builder applies: the stage accent replaces the palette accent.
"""
from __future__ import annotations

import re

from ..tokens import family_of, load as load_tokens, palette_set
from .cut_qc import Finding

HEX = re.compile(r"#[0-9a-fA-F]{6}\b")


def _rgb(h: str) -> tuple[int, int, int]:
    return tuple(int(h[1 + i * 2:3 + i * 2], 16) for i in range(3))  # type: ignore[return-value]


def _near(h: str, allowed: list[str], tol: float = 18.0) -> bool:
    a = _rgb(h)
    return any(sum((x - y) ** 2 for x, y in zip(a, _rgb(b))) ** 0.5 <= tol for b in allowed)


def _walk_hex(x, path: str, out: list[tuple[str, str]]):
    if isinstance(x, dict):
        for k, v in x.items():
            _walk_hex(v, f"{path}.{k}", out)
    elif isinstance(x, list):
        for i, v in enumerate(x):
            _walk_hex(v, f"{path}[{i}]", out)
    elif isinstance(x, str):
        out.extend((m.group(0), path) for m in HEX.finditer(x))


def unify_palette(palette: dict, stage: dict | None) -> dict:
    """The plan palette with the stage accent as its accent and negative (one accent on screen)."""
    if not stage or not stage.get("accent"):
        return dict(palette)
    return {**palette, "accent": stage["accent"], "negative": stage["accent"]}


def active_faces(plan: dict, tokens: dict | None = None) -> set[str]:
    T = tokens or load_tokens()
    stage = plan.get("stage")
    typo = plan.get("typography") or {}
    faces: set[str] = set()
    off_stage = bool(any(b.get("overlay") or b.get("graphic_overlays") for b in plan["beats"]))
    if stage:
        faces |= {family_of(v) for v in T["fonts"].values()}
        if plan.get("burn_in_captions") and plan.get("captions"):
            faces.add(family_of(T["fonts"][T["caption"]["font_role"]]))
        if stage.get("charts") is False and any((b.get("graphic") or {}).get("component") not in STAGE_SCENES
                                                for b in plan["beats"] if b.get("graphic")):
            off_stage = True
    else:
        off_stage = True
    if off_stage:
        faces |= {family_of(typo[k]) for k in ("heading", "body", "numeric", "label") if typo.get(k)}
    return faces


STAGE_SCENES = {"hero_number", "portrait_frame", "portrait_roster", "photo_prop", "doc_quote", "name_wall",
                "illustration_plate", "money_pipe", "spine_diagram", "running_ledger", "scale_chart",
                "unit_grid"}


def lint_palette(plan: dict, tokens: dict | None = None) -> list[Finding]:
    T = tokens or load_tokens()
    stage = plan.get("stage")
    pal = plan.get("palette") or {}
    out = []
    if stage:
        allowed = list(palette_set(stage, T).values())
        acc = (pal.get("accent") or "").upper()
        if acc and not _near(acc, [allowed_v for k, allowed_v in palette_set(stage, T).items()
                                   if k in ("accent", "accent_deep")], tol=6):
            out.append(Finding("two_accents", 0.0, f"the plan palette accent {acc} (captions, kit overlays) is not the "
                               f"stage accent {stage.get('accent', T['stage']['accent']).upper()}: two accents on screen",
                               "build the plan with palette_qc.unify_palette (the stage accent is the only accent)",
                               "major", data={"palette_accent": acc, "stage_accent": stage.get("accent")}))
    else:
        allowed = [v.upper() for v in pal.values() if isinstance(v, str) and HEX.fullmatch(v)] + list(T["neutrals"])
    found: list[tuple[str, str]] = []
    for b in plan["beats"]:
        g = b.get("graphic") or {}
        _walk_hex(g.get("props") or {}, f"{b['id']}.props", found)
        for k, o in enumerate(b.get("graphic_overlays") or []):
            _walk_hex(o.get("props") or {}, f"{b['id']}.overlay[{k}]", found)
        _walk_hex(b.get("overlay") or {}, f"{b['id']}.overlay", found)
    _walk_hex(plan.get("caption_style_tokens") or {}, "caption_style", found)
    bad = [(h, where) for h, where in found if not _near(h.upper(), allowed)]
    if bad:
        out.append(Finding("palette_discipline", 0.0, f"{len(bad)} colour(s) in the plan are not house colours: "
                           + ", ".join(f"{h} ({w})" for h, w in bad[:5]), "take colours from the tokens (stage accent, "
                           "secondary, muted) instead of literal hex in props", "minor" if len(bad) < 3 else "major",
                           data={"colours": bad[:20]}))
    faces = active_faces(plan, T)
    if len(faces) > T["max_typefaces"]:
        out.append(Finding("typeface_cap", 0.0, f"{len(faces)} typefaces can reach the screen ({', '.join(sorted(faces))}); "
                           f"the house cap is {T['max_typefaces']}", "put captions and overlays in the stage's roles; "
                           "keep the plan typography for non-Stage plans only", "major", data={"faces": sorted(faces)}))
    return out
