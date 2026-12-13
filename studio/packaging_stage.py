"""Packaging stage: turn the chosen idea, its packaging concept and the verified dossier into an art-directed
thumbnail slate, inside the normal pipeline (writers_room calls this after research).

Without an image budget it still does the creative work: the art director's ideas, their checks and the
compiled prompts are saved as `art_plan.json`, so a person (or a later run with a budget) can make them.
With a budget, `thumbnail_art.run` makes drafts, judges them at phone size and finishes the best.

Image models come from env, never hard-coded, so they stay swappable:
    STUDIO_THUMB_DRAFT_IMAGE   e.g. openrouter:black-forest-labs/flux-3-image-klein   (cheap drafts)
    STUDIO_THUMB_FINAL_IMAGE   e.g. openrouter:bytedance-seed/seedream-5-5            (finals, transparent subjects)
    STUDIO_IMAGE_BUDGET_USD    hard cap on image spend; 0 (default) means plan only
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from . import thumbnail_art as ta
from .data_grounding import ground_proposition
from .schemas.creative import Dossier, IdeaCard, PackagingConcept
from .schemas.packaging import AudienceProposition
from .schemas.property import ThumbnailGrammar


def proposition(idea: IdeaCard, concept: PackagingConcept, dossier: Dossier | None = None,
                audience: str = "") -> AudienceProposition:
    """What the package must make a stranger want, built from the story, not the topic."""
    n = dossier.narrative if dossier is not None else None
    thesis = " ".join(x for x in (idea.angle or idea.premise, getattr(n, "twist", "") if n else "") if x)
    must = [concept.promise] + ([n.crisis_moment, n.twist] if n else [])
    prop = AudienceProposition(
        thesis=thesis, audience=audience or f"viewers who come to {idea.channel} for {idea.format}",
        promise=concept.promise, must_deliver=[m for m in must if m],
        must_not_imply=[], verified_figures=[])
    return ground_proposition(prop, dossier) if dossier is not None else prop


def images_from_spec(spec: str | None):
    """`openrouter:<model>` | `placeholder` | empty -> provider or None."""
    if not spec:
        return None
    if spec.startswith("openrouter:"):
        from .providers.openrouter_image import OpenRouterImageProvider
        return OpenRouterImageProvider(spec.split(":", 1)[1])
    if spec == "placeholder":
        from .providers.local import PlaceholderImageProvider
        return PlaceholderImageProvider()
    raise ValueError(f"unsupported thumbnail image spec {spec!r}")


@dataclass
class PackagingResult:
    proposition: AudienceProposition
    plan_path: str
    slate: ta.ArtSlate | None = None
    mode: str = "plan"            # plan | rendered
    notes: list[str] = field(default_factory=list)


def plan(ideas: list[ta.ArtIdea], grammar: ThumbnailGrammar, card=None) -> list[dict]:
    """Ideas with their checks and the exact prompts a render would send."""
    out = []
    for i in ideas:
        prompts = ({"plate": ta.compile_prompt(i, grammar, card, "plate"),
                    "subject": ta.compile_prompt(i, grammar, card, "subject")}
                   if i.brief.build == "layered" else {"scene": ta.compile_prompt(i, grammar, card, "scene")})
        out.append({"idea": i.model_dump(), "problems": ta.idea_problems(i), "prompts": prompts})
    return out


def run(llm, idea: IdeaCard, concept: PackagingConcept, dossier: Dossier | None, *, grammar: ThumbnailGrammar,
        outdir: Path, video_id: str, ledger=None, card=None, audience: str = "", recent_moves=None,
        draft_images=None, final_images=None, n_ideas: int = 6) -> PackagingResult:
    outdir.mkdir(parents=True, exist_ok=True)
    prop = proposition(idea, concept, dossier, audience)
    ideas, probs = ta.ideate_checked(llm, prop, grammar=grammar, n=n_ideas, card=card,
                                     recent_moves=recent_moves, video_id=video_id)
    plan_path = outdir / "art_plan.json"
    plan_path.write_text(json.dumps({"proposition": prop.model_dump(), "slate_problems": probs,
                                     "ideas": plan(ideas, grammar, card)}, indent=1))
    res = PackagingResult(prop, str(plan_path), notes=list(probs))
    draft_images = draft_images or images_from_spec(os.environ.get("STUDIO_THUMB_DRAFT_IMAGE"))
    final_images = final_images or images_from_spec(os.environ.get("STUDIO_THUMB_FINAL_IMAGE"))
    budget = float(os.environ.get("STUDIO_IMAGE_BUDGET_USD", "0") or 0)
    if not ideas:
        res.notes.append("no usable ideas: every idea failed the checks; rework the proposition")
        return res
    if draft_images is None or final_images is None or budget <= 0:
        res.notes.append("plan only: set STUDIO_THUMB_DRAFT_IMAGE, STUDIO_THUMB_FINAL_IMAGE and a budget to render")
        return res
    res.slate = ta.run(llm, prop, grammar=grammar, draft_images=draft_images, final_images=final_images,
                       outdir=outdir, ledger=ledger, video_id=video_id, card=card, ideas=ideas)
    res.mode = "rendered"
    res.notes += res.slate.notes
    return res
