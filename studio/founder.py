"""Property founder: one premise in, one coherent identity out.

It chooses the look from the style library, decides how the look is held together (prompt recipe,
references, character sheets, or custom LoRAs, priced against the property's volume), and derives
the typography, caption treatment, sound character and thumbnail grammar from the same card, so
the property reads as one system from thumbnail to end card.

It works without a model (keyword fit, budget fit, character needs). With an LLM it also argues
the choice, names recurring visual elements and checks distinctiveness against channels the owner
wants to stay clear of. It never invents a new style silently: when nothing fits, it says so and
offers `studio.art.library.invent/blend` as an open decision.
"""

from __future__ import annotations

import re
from pathlib import Path

from pydantic import BaseModel, Field

from . import knowledge
from .art.consistency import plan_consistency
from .art.library import load_styles
from .art.theme import _rgb, contrast
from .lora.experiment import lean
from .lora.train import select_base
from .schemas.lora import AdapterKind
from .schemas.property import MediaPlan, PlannedAdapter, PropertyBrief, PropertyIdentity, ThumbnailGrammar
from .schemas.style import ConsistencyMechanism as C, StyleCard

PROPERTIES = Path(__file__).resolve().parent.parent / "properties"
_STOP = {"the", "a", "an", "and", "of", "for", "to", "in", "on", "with", "about", "how", "why", "what", "is", "are",
         "that", "this", "who", "it", "its", "their", "from", "by", "as", "or", "at", "be", "we", "our", "really",
         "work", "like", "real", "feel", "feels", "make", "made", "long", "form", "video", "videos", "channel"}


def _words(text: str) -> set[str]:
    out = set()
    for w in re.findall(r"[a-z]+", text.lower()):
        if w in _STOP or len(w) < 3:
            continue
        if w.endswith("ies") and len(w) > 5:
            w = w[:-3] + "y"
        elif w.endswith("s") and not w.endswith("ss") and len(w) > 4:
            w = w[:-1]
        out.add(w)  # crude plural fold
    return out


def score_card(brief: PropertyBrief, card: StyleCard) -> tuple[float, list[str]]:
    """Higher is better. Returns the score and the reasons, so the choice is explainable."""
    want = _words(" ".join([brief.premise, brief.audience, *brief.subjects]))
    form = _words(" ".join(brief.formats))
    tone = _words(" ".join(brief.tone))
    suits = _words(" ".join([*card.suits, card.family.value]))
    have = suits | _words(" ".join([card.summary, card.audience_experience]))
    overlap = (want | form | tone) & have
    # what the card is *for* (its suits) and the format count most; tone matches the viewing experience
    s = (1.0 * len(want & have) + 1.0 * len(want & suits) + 2.0 * len(form & have) + 1.5 * len(tone & have))
    why = [f"fits: {', '.join(sorted(overlap)[:6])}"] if overlap else []
    if card.est_usd_per_video > brief.budget_usd_per_video:
        s -= 3
        why.append(f"over budget (${card.est_usd_per_video:.2f} vs ${brief.budget_usd_per_video:.2f})")
    if brief.recurring_characters and card.family.value == "photographic":
        s -= 2
        why.append("photographic looks can't hold invented recurring characters honestly")
    if brief.recurring_characters and card.illustration is not None:
        s -= 2  # v2.2: a house illustration style draws generic figures only, by design (no likeness, no cast)
        why.append("a house insert style with generic figures can't carry recurring characters")
    if brief.style_hint == card.id:
        s += 100
        why.append("owner's preference")
    return s, why


class _Choice(BaseModel):
    style_id: str
    why: str
    recurring_elements: list[str] = Field(default_factory=list, max_length=6)
    distinctiveness: list[str] = Field(default_factory=list)
    thumbnail_rules: list[str] = Field(default_factory=list, max_length=5)


def _abbr(property_id: str) -> str:
    parts = [p for p in property_id.split("-") if p]
    a = "".join(p[0] for p in parts)[:3]
    return (a + "zq")[:3] if len(a) < 3 else a  # short ids get padded with rare letters


def _triggers(brief: PropertyBrief) -> tuple[str, list[str]]:
    a = _abbr(brief.id)
    style = f"{a}x_style"
    chars = []
    for k, desc in enumerate(brief.recurring_characters):
        word = (re.findall(r"[a-z]+", desc.lower()) or ["char"])[-1]
        chars.append(f"{a}x_{word}{k + 1}")
    return style, chars


def _grammar(card: StyleCard, palette: dict[str, str], rules: list[str]) -> ThumbnailGrammar:
    g = card.graphics
    hexes = [v for v in palette.values() if isinstance(v, str) and v.startswith("#")] or ["#111111", "#FFFFFF"]
    ground = min(hexes, key=lambda v: sum(_rgb(v)) if len(v) == 7 else 999)
    candidates = [c for c in (g.text, g.surface, "#FFFFFF") if isinstance(c, str) and c.startswith("#")]
    text = max(candidates, key=lambda c: contrast(c, ground))
    accent = g.accent if g.accent.startswith("#") and contrast(g.accent, ground) >= 3 else text
    base = ["one subject, one idea: readable at phone size (168 px wide)",
            "text sits opposite the subject and never in the bottom-right corner (timestamp)",
            "the title and the thumbnail say different things; together they make the promise",
            "same type, palette and framing grammar across the property so the channel is recognisable"]
    return ThumbnailGrammar(text_colour=text, highlight_colour=accent, ground=ground,
                            font=card.typography.heading, rules=base + rules)


ADVANTAGE = {
    "rich": "real footage exists and audiences expect it: authentic evidence leads; graphics and a few generated "
            "illustrations carry the ideas footage cannot show",
    "partial": "a balanced mix: real footage where it is the evidence, graphics and animated illustration for the "
               "rest, so stock spend stays near zero",
    "scarce": "little footage exists, so competitors recycle the same stock; original illustration and graphics "
              "make every video look owned. Generated pictures are always illustrative, never presented as evidence",
    "none": "no footage of the subject can exist (pre-photographic or abstract): original visuals are the only "
            "honest option and a distinctive advantage; documents and data are the evidence",
}


def media_plan(brief: PropertyBrief, card: StyleCard) -> MediaPlan:
    """v2.0: the modality mix for this property and what it costs to generate per video."""
    from .editorial.modality import media_cost, plan_mix, strategy_for
    mix = plan_mix(brief.evidence, card.family.value)
    usd = media_cost(mix, brief.images_per_video)
    why = (f"subjects' footage is {brief.evidence}; the {card.name} look is {card.family.value}"
           f"{' (photoreal generated video kept to supporting texture)' if card.family.value == 'photographic' else ''}")
    advantage = ADVANTAGE[brief.evidence]
    if usd > brief.budget_usd_per_video:
        advantage += f". Risk: ${usd:.2f} of generation exceeds the ${brief.budget_usd_per_video:.2f} budget per video"
    return MediaPlan(strategy=strategy_for(mix), shares=mix, est_media_usd_per_video=usd, advantage=advantage, why=why)


def found(brief: PropertyBrief, *, library: dict[str, StyleCard] | None = None, llm=None) -> PropertyIdentity:
    library = library or load_styles()
    ranked = sorted(((score_card(brief, c), c) for c in library.values()), key=lambda t: -t[0][0])
    (best_score, best_why), card = ranked[0]
    alternatives = [f"{c.id} ({s:.0f}): {'; '.join(w) or 'no fit'}" for (s, w), c in ranked[1:4]]
    open_decisions = []
    choice = None
    if llm is not None:
        shortlist = [c for _, c in ranked[:3]]
        choice = llm.structured(
            agent="founder", schema=_Choice, video_id=None,
            system=("You are the founding creative director of an original YouTube media property. Choose the look "
                    "that gives the property a distinctive, ownable identity; never imitate named channels' IP or "
                    "house styles." + knowledge.brief("founder", tags=["style", "lora"])),
            prompt=(f"Property brief:\n{brief.model_dump_json(indent=1)}\n\nShortlisted style cards:\n"
                    + "\n".join(f"- {c.id}: {c.summary} Suits: {', '.join(c.suits)}. ~${c.est_usd_per_video}/video."
                                for c in shortlist)
                    + "\n\nPick one style_id from the shortlist, say why, name up to 6 recurring visual elements, "
                      "say how the property stays distinct from each channel in must_not_resemble, and add up to 5 "
                      "thumbnail rules specific to this property."))
        if choice.style_id in library:
            card = library[choice.style_id]
        else:
            open_decisions.append(f"the founder suggested '{choice.style_id}', which isn't in the library")
    if best_score < 1 and brief.style_hint is None and choice is None:
        open_decisions.append("no style card fits this premise well: consider studio.art.library.invent or blend "
                              "(a new card is cheap; it needs your approval as the property's look)")

    images = brief.videos_per_month * brief.images_per_video
    plan = plan_consistency(card, recurring_characters=len(brief.recurring_characters), images_per_month=images,
                            approved_images=brief.approved_refs)
    lora_planned = C.custom_lora in plan.mechanisms or any("LoRA" in s and "isn't" not in s for s in plan.steps)
    adapters: list[PlannedAdapter] = []
    setup = plan.setup_usd
    if lora_planned:
        st = {s.id: s for s in lean()}
        style_trigger, char_triggers = _triggers(brief)
        base, challenger, base_why = select_base(f"{card.name} {card.family.value}", "style")
        needs = [] if brief.approved_refs >= 3 else ["3-10 approved seed images that define the look"]
        adapters.append(PlannedAdapter(kind=AdapterKind.style, subject=card.name, trigger=style_trigger,
                                       base_model=base, stage="E1", est_usd=st["E1"].est_usd,
                                       needs=needs + ["approval of experiment E1"]))
        for desc, trig in zip(brief.recurring_characters, char_triggers, strict=True):
            adapters.append(PlannedAdapter(kind=AdapterKind.character, subject=desc, trigger=trig, base_model=base,
                                           stage="E2", est_usd=st["E2"].est_usd,
                                           needs=["a character sheet approved by you",
                                                  "E2 only if reference conditioning fails the identity gate"]))
        setup = max(setup, sum(a.est_usd for a in adapters))
        open_decisions.append(f"approve LoRA experiment E1 (~${st['E1'].est_usd:.2f}, cap ${st['E1'].cap_usd:.0f}) for the "
                              f"{card.name} look: {base_why}")
    if brief.approved_refs < 3 and card.family.value != "photographic":
        open_decisions.append("approve 3-10 reference images that define the look (they anchor references and any LoRA)")
    for ch in brief.must_not_resemble:
        if not (choice and any(ch.lower() in d.lower() for d in choice.distinctiveness)):
            open_decisions.append(f"confirm the look reads as distinct from {ch} (side-by-side review)")

    palette = {k: v for k, v in card.palette.items()}
    rules = choice.thumbnail_rules if choice else []
    per_video = card.est_usd_per_video
    if lora_planned:
        per_video = max(0.0, per_video - 0.2)  # bulk stills on the adapter endpoint (see OWNER_ACTIONS economics)
    return PropertyIdentity(
        media_plan=media_plan(brief, card),
        property_id=brief.id, name=brief.name, premise=brief.premise, style_id=card.id,
        style_why=(choice.why if choice else "; ".join(best_why) or "closest available card"),
        alternatives=alternatives, consistency=plan.mechanisms, consistency_why=plan.why, adapters=adapters,
        caption_preset=card.typography.caption_preset, heading_font=card.typography.heading,
        body_font=card.typography.body, palette=palette,
        sound=f"music: {card.sound.music}; sfx: {card.sound.sfx}" + (f"; ambience: {card.sound.ambience}" if card.sound.ambience else ""),
        recurring_elements=(choice.recurring_elements if choice else []),
        packaging=_grammar(card, palette, rules), est_usd_per_video=round(per_video, 2), setup_usd=round(setup, 2),
        distinctiveness=(choice.distinctiveness if choice else []), open_decisions=open_decisions)


def save(identity: PropertyIdentity, folder: Path = PROPERTIES) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / f"{identity.property_id}.json"
    p.write_text(identity.model_dump_json(indent=2))
    return p


def load(property_id: str, folder: Path = PROPERTIES) -> PropertyIdentity:
    return PropertyIdentity.model_validate_json((folder / f"{property_id}.json").read_text())
