"""Concept-first title + thumbnail development, with a critic that can reject the whole slate.

    thesis -> audience proposition -> 6-10 concepts across archetypes (strong model)
           -> code checks (honesty, overlap, feasibility, staleness, distinctness)
           -> critic rubric (strong model, can reject all and name the missing proposition)
           -> shortlist of up to 3 *different propositions* for YouTube Test & Compare
           -> asset plans -> render (packaging.render_thumbnail) -> technical QC

Creative judgement is the model's; code enforces what can be checked mechanically, so a
persuasive critic can't wave through a thumbnail that promises a scene the video doesn't have.
Research behind every rule: docs/research/THUMBNAIL_INTELLIGENCE.md.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from . import knowledge
from .schemas.packaging import (ASSET_ROUTES, CRITERIA, HARD, AudienceProposition, ConceptScore, ConceptSet,
                                CriticReview, PackagingSlate, ThumbConcept)
from .schemas.property import ThumbnailGrammar

ARCHETYPES_FILE = Path(__file__).resolve().parent.parent / "knowledge" / "thumbnail_archetypes.json"
PASS_TOTAL = 15          # of 22, with no hard fail
MAX_ROUNDS = 2           # reject-all loops before escalating to the director
TITLE_CHARS = (25, 70)   # key words must survive truncation; too short rarely carries a promise

# Propositions cluster into families; three test candidates should come from three families.
FAMILIES = {
    "mechanism": {"A02", "A03", "A07", "A11", "A19"},      # how/why it works; evidence
    "human_stakes": {"A08", "A12", "A13", "A18"},           # who it happens to; consequences
    "scale_absurdity": {"A01", "A09", "A16", "A17"},        # magnitude, the impossible number
    "contrast_change": {"A05", "A06", "A14"},               # contradiction, before/after
    "mood_identity": {"A04", "A10", "A15", "A20"},          # metaphor, statement, atmosphere
}


@lru_cache(maxsize=1)
def archetypes() -> dict[str, dict]:
    try:
        return {a["id"]: a for a in json.loads(ARCHETYPES_FILE.read_text())}
    except FileNotFoundError:
        return {}


def family(archetype: str) -> str:
    return next((f for f, ids in FAMILIES.items() if archetype in ids), "other")


_STOP = {"the", "a", "an", "of", "to", "in", "and", "or", "is", "was", "how", "why", "what", "this", "that",
         "for", "on", "with", "it", "its", "you", "your"}


def _words(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9$%]+", s.lower()) if w not in _STOP}


def paraphrase(a: str, b: str) -> float:
    wa, wb = _words(a), _words(b)
    return len(wa & wb) / len(wa | wb) if wa and wb else 0.0


def contains(needle: str, hay: str) -> float:
    """Share of the needle's content words present in the haystack."""
    wn = _words(needle)
    return len(wn & _words(hay)) / len(wn) if wn else 0.0


def _num(text: str) -> float | None:
    from .verified_data import parse_number
    return parse_number(text)


# ---------------------------------------------------------------- code checks

def check(c: ThumbConcept, prop: AudienceProposition, grammar: ThumbnailGrammar | None = None,
          recent_archetypes: list[str] | None = None) -> tuple[list[str], list[str]]:
    """(hard_fails, flags) that hold regardless of what the critic thinks."""
    hard, flags = [], []
    if c.archetype not in archetypes() and archetypes():
        flags.append(f"unknown archetype {c.archetype}")
    if c.asset_route not in ASSET_ROUTES:
        hard.append("feasibility")
        flags.append(f"unknown asset route {c.asset_route}")
    if not c.delivers_in_cut.strip():
        hard.append("truthfulness")
        flags.append("no scene in the cut pays this off")
    for bad in prop.must_not_imply:
        if bad and contains(bad, f"{c.title} {c.thumbnail_text} {c.visual} {c.proposition}") >= 0.67:
            hard.append("truthfulness")
            flags.append(f"implies '{bad}', which the video does not deliver")
    allowed = {_num(f) for f in prop.verified_figures} - {None}
    for raw in re.findall(r"\$?\d[\d,.]*\s*(?:%|[kKmMbBtT]n?\b|billion|million|trillion)?", f"{c.title} {c.thumbnail_text}"):
        v = _num(raw)
        if v is None or (1900 <= v <= 2100 and "$" not in raw):  # bare years are dates, not figures
            continue
        if not any(abs(v - a) <= 0.03 * max(abs(a), 1e-9) for a in allowed):
            hard.append("truthfulness")
            flags.append(f"figure '{raw.strip()}' is not among the verified figures")
    if c.real_person_likeness and c.asset_route in ("generated", "illustration"):
        hard.append("feasibility")
        flags.append("generated likeness of a real person")
    if c.generated_text_in_image:
        flags.append("words must be set in type, not generated")
    overlap = _words(c.thumbnail_text) & _words(c.title)
    if overlap:
        flags.append(f"thumbnail text repeats the title ({', '.join(sorted(overlap))})")
    max_words = grammar.max_words if grammar else 4
    if len(c.thumbnail_text.split()) > max_words + 1:
        flags.append(f"{len(c.thumbnail_text.split())} words of thumbnail text")
    n = len(c.title)
    if not TITLE_CHARS[0] <= n <= TITLE_CHARS[1]:
        flags.append(f"title is {n} characters (aim {TITLE_CHARS[0]}-{TITLE_CHARS[1]})")
    if re.search(r"\b[A-Z]{4,}\b.*\b[A-Z]{4,}\b", c.title) or re.search(r"\b(insane|shocking|unbelievable)\b", c.title, re.I):
        flags.append("shouty or vague-superlative title")
    if recent_archetypes and c.archetype in recent_archetypes[-3:]:
        flags.append(f"{c.archetype} used in the last 3 uploads")
    if len(_words(c.proposition)) > 12:
        flags.append("proposition longer than 12 words")
    from .thumbnail_art import cliche_flags  # v1.7 art direction
    for name in cliche_flags(f"{c.visual} {c.familiar_object} {c.violation}"):
        flags.append(f"stock metaphor '{name}': find the object only this story has")
    if c.asset_route in ("chart", "typographic") and not c.move:
        flags.append("slide risk: chart or type with no visual move reads as a presentation slide")
    return sorted(set(hard)), flags


def merge(review: CriticReview, concepts: list[ThumbConcept], prop: AudienceProposition,
          grammar: ThumbnailGrammar | None, recent: list[str] | None) -> CriticReview:
    by_id = {s.concept_id: s for s in review.scores}
    out = []
    for c in concepts:
        s = by_id.get(c.id) or ConceptScore(concept_id=c.id, scores={k: 0 for k in CRITERIA}, notes="not scored")
        hard, flags = check(c, prop, grammar, recent)
        s.hard_fails = sorted(set(s.hard_fails) | set(hard) | {h for h in HARD if s.scores.get(h, 0) == 0})
        s.flags = flags
        if any("repeats the title" in f for f in flags):
            s.scores["title_complementarity"] = min(s.scores.get("title_complementarity", 0), 1)
        if any("last 3 uploads" in f for f in flags):
            s.scores["originality"] = min(s.scores.get("originality", 0), 1)
        out.append(s)
    return review.model_copy(update={"scores": out})


def passing(review: CriticReview) -> list[ConceptScore]:
    return [s for s in review.scores if not s.hard_fails and s.total >= PASS_TOTAL]


def shortlist(concepts: list[ThumbConcept], review: CriticReview, n: int = 3) -> list[str]:
    """Best-first, one per proposition family and asset route where possible, never two paraphrases."""
    by_id = {c.id: c for c in concepts}
    ranked = sorted(passing(review), key=lambda s: (s.concept_id != review.favourite, -s.total))
    picked: list[ThumbConcept] = []
    for strict in (True, False):
        for s in ranked:
            c = by_id[s.concept_id]
            if c in picked or len(picked) >= n:
                continue
            if any(paraphrase(c.proposition, p.proposition) >= 0.5 or c.archetype == p.archetype for p in picked):
                continue
            if strict and any(family(c.archetype) == family(p.archetype) for p in picked):
                continue
            picked.append(c)
    return [c.id for c in picked]


def missing_families(concepts: list[ThumbConcept], ids: list[str]) -> list[str]:
    used = {family(c.archetype) for c in concepts if c.id in ids}
    return [f for f in FAMILIES if f not in used]


def suggest_archetypes(fams: list[str], recent: list[str] | None = None, k: int = 3) -> list[str]:
    out = []
    for f in fams:
        out += [a for a in sorted(FAMILIES[f]) if a not in (recent or [])][:1]
    return out[:k]


# ---------------------------------------------------------------- model calls

def _catalogue() -> str:
    return "\n".join(f"- {a['id']} {a['name']}: {a['proposition']}. Avoid when: {'; '.join(a.get('avoid_when', []))}"
                     for a in archetypes().values())


CONCEPT_SYSTEM = (
    "You develop YouTube packaging (title and thumbnail together) for an original factual channel. Start from "
    "the video's thesis and the audience proposition, not the topic. Produce genuinely different concepts: "
    "different propositions (why click), different archetypes and different asset routes (generated imagery, "
    "an authentic photo or frame from the cut, an isolated subject composited, illustration, a chart, a map, a "
    "document, pure typography). The thumbnail shows; the title states; they never repeat each other. Every "
    "concept must be paid off by a named scene or fact in the cut. No real person's likeness from an image "
    "model, no words rendered by an image model, no imitation of other channels' styles. For each concept "
    "name the visual move (M1-M14 in knowledge/thumbnail_moves.json: substitution, X made of Y, scale violation, "
    "single wrong detail, impossible object, before/after in one object, close-up of an abstract thing, diagram as "
    "object, juxtaposition, literal idiom, negative-space double read, evidence as object, character in the idea, "
    "frozen moment), the familiar object, the violation, a register and key, and what the picture alone decodes to "
    "in five words. A chart or typographic concept needs a move too, or it is a slide. Avoid stock metaphors "
    "(lightbulb, chess, rocket, money rain, iceberg, puppet strings, handshake, hooded hacker).")

CRITIC_SYSTEM = (
    "You are the packaging critic. Score each concept 0-2 on: " + ", ".join(CRITERIA) + ". Thesis fidelity, "
    "truthfulness and feasibility are hard gates (0 rejects the concept). A 'topic thumbnail' that a "
    "competitor's video on the same subject could use scores 0 on thesis fidelity. You may and should reject "
    "the whole slate when the concepts share one proposition, none expresses this video's thesis, none would read "
    "at 168x94 px, the strong ones depend on fabricated evidence or exaggerated emotion, or the thesis itself "
    "can't be packaged (then set escalate_thesis). When rejecting, name the missing proposition and 2-3 archetypes "
    "that would supply it. Name your favourite concept.")


def develop(llm, prop: AudienceProposition, *, grammar: ThumbnailGrammar | None = None, n: int = 8,
            recent_archetypes: list[str] | None = None, direction: str = "", video_id: str | None = None) -> list[ThumbConcept]:
    prompt = (f"Audience proposition:\n{prop.model_dump_json(indent=1)}\n\nArchetype vocabulary (use ids):\n"
              f"{_catalogue()}\n\nChannel thumbnail grammar: "
              f"{grammar.model_dump_json() if grammar else 'not yet defined'}\n"
              f"Archetypes used in recent uploads: {', '.join(recent_archetypes or []) or 'none'}\n"
              + (f"\nThe previous slate was rejected. New direction: {direction}\n" if direction else "")
              + f"\nWrite {n} concepts with ids c1..c{n}, spanning at least four proposition families.")
    out = llm.structured(agent="packaging_concepts", schema=ConceptSet, video_id=video_id,
                         system=CONCEPT_SYSTEM + knowledge.brief("packaging", tags=["thumbnail", "title"]),
                         prompt=prompt)
    return out.concepts


def critique(llm, prop: AudienceProposition, concepts: list[ThumbConcept], *, video_id: str | None = None) -> CriticReview:
    return llm.structured(agent="packaging_critic", schema=CriticReview, video_id=video_id,
                          system=CRITIC_SYSTEM + knowledge.brief("critic", tags=["thumbnail", "packaging"]),
                          prompt=f"Proposition:\n{prop.model_dump_json(indent=1)}\n\nConcepts:\n"
                                 + json.dumps([c.model_dump() for c in concepts], indent=1))


def run(llm, prop: AudienceProposition, *, grammar: ThumbnailGrammar | None = None,
        recent_archetypes: list[str] | None = None, video_id: str = "", n: int = 8, dossier=None) -> PackagingSlate:
    """Concept -> critique -> shortlist, with up to MAX_ROUNDS reject-all loops, then escalate.
    With the video's dossier, the proposition's verified_figures come from its checked claims."""
    if dossier is not None:
        from .data_grounding import ground_proposition
        prop = ground_proposition(prop, dossier)
    direction = ""
    for rnd in range(1, MAX_ROUNDS + 1):
        concepts = develop(llm, prop, grammar=grammar, n=n, recent_archetypes=recent_archetypes,
                           direction=direction, video_id=video_id)
        review = merge(critique(llm, prop, concepts, video_id=video_id), concepts, prop, grammar, recent_archetypes)
        ids = [] if review.reject_all else shortlist(concepts, review)
        if review.escalate_thesis:
            return PackagingSlate(video_id=video_id, proposition=prop, rounds=rnd, concepts=concepts, review=review,
                                  verdict="escalate", new_direction="thesis can't be packaged; rework the angle")
        if ids:
            return PackagingSlate(video_id=video_id, proposition=prop, rounds=rnd, concepts=concepts, review=review,
                                  shortlist=ids, verdict="approve")
        fams = missing_families(concepts, [s.concept_id for s in passing(review)])
        sugg = review.suggested_archetypes or suggest_archetypes(fams, recent_archetypes)
        direction = (review.missing_proposition or f"no strong concept in: {', '.join(fams)}") + \
            f". Try archetypes {', '.join(sugg)}."
    return PackagingSlate(video_id=video_id, proposition=prop, rounds=MAX_ROUNDS, concepts=concepts, review=review,
                          verdict="reject_all", new_direction=direction)


# ---------------------------------------------------------------- asset plans

def asset_plan(c: ThumbConcept) -> dict:
    """What the asset stage must produce, routed to existing capabilities (never a likeness or generated text)."""
    base = {"concept_id": c.id, "route": c.asset_route, "ledger_required": True, "needs": c.asset_needs}
    if c.asset_route == "generated":
        return base | {"stage": "image_director", "notes": "one focal subject; leave the text side calm; no words in image"}
    if c.asset_route in ("authentic_photo", "document", "map"):
        return base | {"stage": "sourcing", "notes": "licensed/PD source with rights-ledger entry; no platform scraping"}
    if c.asset_route == "frame_from_cut":
        return base | {"stage": "render", "notes": "export the frame from our own cut; already ledgered"}
    if c.asset_route == "isolated_composite":
        return base | {"stage": "compositor", "notes": "segment subject, match light direction and grain, no halos"}
    if c.asset_route == "chart":
        return base | {"stage": "graphics", "notes": "verified data only; one series, one break; source in ledger"}
    if c.asset_route == "illustration":
        return base | {"stage": "image_director", "notes": "property style card / adapter"}
    return base | {"stage": "packaging", "notes": "typography only: set in the property font"}
