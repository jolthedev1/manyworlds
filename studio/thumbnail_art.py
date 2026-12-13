"""Thumbnail art direction: an idea first, then a picture made for that idea, finished by our compositor.

The problem this solves (owner review, v1.6): slates that read as finance slides or dark generic stock.
Templates and QC rules don't fix that; the ideas and the art do. So this stage works like an art director:

    ideate     an art-director LLM answers the ten questions (docs/research/THUMBNAIL_CRAFT.md §2) and turns
               the proposition into visual ideas, each built on a move (knowledge/thumbnail_moves.json):
               a familiar object, a violation, a register, a key and a five-word decode
    compile    a brief becomes a prompt written for thumbnails (one idea, feed-size silhouette, the text side calm,
               light that means something), in the register's vocabulary and, when it fits, the property's style card
    draft      several cheap drafts (STUDIO_THUMB_DRAFT_IMAGE), never final quality
    sheet      a contact sheet that shows every draft large AND at phone size (168 px), where the decision is made
    judge      a vision critic scores each draft 0-3 on eleven criteria (ART_CRITERIA) and names the one fix
    final      the best drafts that also make a varied slate (different moves, registers or keys) are re-made on
               the final model (STUDIO_THUMB_FINAL_IMAGE); layered briefs get a transparent protagonist that our
               compositor places, scales and shadows on the plate; then typography from the property grammar

The moves and rubric are working hypotheses to learn from, not a template: the art director may propose an
idea outside them (move "other") if it says why. Spending is capped by the image provider's budget guard
(STUDIO_IMAGE_BUDGET_USD); nothing here buys anything by itself. Generated images never contain words or a
real person's likeness, and every generated input and finished render is ledgered.
"""

from __future__ import annotations

import inspect
import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import knowledge
from .ledger import RenderBlocked, RightsLedger, new_id
from .packaging import H, W, font_file
from .schemas.ledger import LedgerEntry, LicenseType
from .schemas.packaging import ART_CRITERIA, ArtIdea, ArtIdeaSet, ArtReview, ArtScore, AudienceProposition
from .schemas.property import ThumbnailGrammar
from .thumbnail_render import RenderedThumb, _text

MOVES_FILE = Path(__file__).resolve().parent.parent / "knowledge" / "thumbnail_moves.json"
PHONE = (168, 94)          # feed thumbnail on a phone
ROBUST_SMALL_BONUS = True  # prefer moves that survive 168 px when the critic ties


@lru_cache(maxsize=1)
def vocabulary() -> dict:
    return json.loads(MOVES_FILE.read_text())


def moves() -> dict[str, dict]:
    return vocabulary()["moves"]


def cliche_flags(text: str) -> list[str]:
    """Banned stock metaphors named anywhere in an idea (THUMBNAIL_CRAFT §4.3)."""
    t = text.lower()
    return [name for name, words in vocabulary()["banned"].items()
            if any(re.search(rf"\b{re.escape(w)}s?\b", t) for w in words)]


# ---------------------------------------------------------------- checks (deterministic, cheap)

def idea_problems(idea: ArtIdea) -> list[str]:
    c, b = idea.concept, idea.brief
    out = []
    blob = " ".join([c.visual, b.scene, b.subject, b.plate, c.familiar_object, c.violation])
    for name in cliche_flags(blob):
        out.append(f"{c.id}: cliché '{name}'; find the object only this story has")
    if c.move and c.move != "other" and c.move not in moves():
        out.append(f"{c.id}: unknown move {c.move}")
    if not c.violation.strip():
        out.append(f"{c.id}: no violation; an ordinary picture of the topic is a stock photo")
    if len(c.decode_5_words.split()) > 6:
        out.append(f"{c.id}: decode is {len(c.decode_5_words.split())} words; a picture that needs a sentence won't read in the feed")
    if c.real_person_likeness or c.generated_text_in_image:
        out.append(f"{c.id}: likeness or words in the generated image")
    if c.asset_route in ("chart", "typographic") and not c.move:
        out.append(f"{c.id}: slide risk: a chart or type with no visual move reads as a presentation slide")
    if re.search(r"\b(blank|plain|unbranded|generic)\b", f"{b.scene} {b.subject}".lower()) and not b.identifiers:
        out.append(f"{c.id}: a blank object with no identifying shapes reads as a slab; list its identifiers")
    if b.subject_scale < 0.3 and c.move not in ("M3", "M13"):  # scale moves make small on purpose
        out.append(f"{c.id}: protagonist at {int(b.subject_scale * 100)}% of frame height disappears at 168 px")
    if c.move == "M7" and not b.identifiers:
        out.append(f"{c.id}: a close-up crops the object out of recognition; keep one identifying feature in frame")
    if c.title and _redundant(c.decode_5_words, c.title):
        out.append(f"{c.id}: the picture repeats the title ('{c.decode_5_words}'); each should add what the other can't")
    if b.build == "layered" and not (b.subject and b.plate):
        out.append(f"{c.id}: layered build needs both subject and plate")
    return out


_STOP = {"the", "a", "an", "of", "to", "in", "is", "and", "how", "why", "what", "it", "its", "on", "for", "with",
         "this", "that", "actually", "really", "works", "work"}


def _redundant(decode: str, title: str) -> bool:
    """The five-word decode says nothing the title doesn't (MW-TH-XXpqejgnaB0: 'money' twice)."""
    w = lambda t: {x.rstrip("s") for x in re.findall(r"[a-z0-9$]+", t.lower())} - _STOP
    d, t = w(decode), w(title)
    return bool(d) and len(d & t) / len(d) >= 0.75


def slate_problems(ideas: list[ArtIdea]) -> list[str]:
    out = [p for i in ideas for p in idea_problems(i)]
    used = [i.concept.move for i in ideas if i.concept.move]
    need = min(5, len(ideas) - 1) if len(ideas) >= 6 else min(3, len(ideas))
    if len(set(used)) < need:
        out.append(f"slate: only {len(set(used))} different moves for {len(ideas)} ideas; want {need}+")
    keys = {i.concept.key for i in ideas if i.concept.key}
    if keys == {"low"}:
        out.append("slate: every idea is low-key; dark pictures sink in a dark feed, try mid or high key")
    if len({i.concept.art_register for i in ideas if i.concept.art_register}) < 2 and len(ideas) >= 3:
        out.append("slate: one register for every idea; vary the medium")
    return out


# ---------------------------------------------------------------- ideate

def _moves_text() -> str:
    return "\n".join(f"- {k} {m['name']}: {m['how']} (e.g. {m['example']}). Fails when {m['fails_when']}."
                     + (" Robust at phone size." if m["robust_small"] else "")
                     for k, m in moves().items())


ART_DIRECTOR_SYSTEM = (
    "You are the art director for an original factual channel's thumbnails. Think like advertising and editorial "
    "design, not like a slide deck. A thumbnail is one visual idea that makes a stranger curious in under a second at "
    "168x94 px, and the title finishes the thought. Before drawing anything answer, for this video: the punchline "
    "(the feeling plus the fact), the protagonist (a thing, not a topic), the familiar object the viewer already "
    "knows, the violation (what is wrong, impossible or surprising), why only this video could use the picture, and "
    "what a viewer decodes in five words without the title. Then choose a move from the vocabulary (or 'other' "
    "with a reason), a register (medium) and a key (high/mid/low) that fit the feeling; dark is a choice, not a "
    "default. The picture shows, the title states, the thumbnail text (optional, three words max) adds what "
    "neither can. Every idea must be true to the video: illustrative, never fabricated evidence. Never: words or "
    "logos inside the generated image, a real person's likeness, another channel's look, the stock metaphors "
    "lightbulb, chess, rocket, money rain, burning money, puppet strings, iceberg, brain with gears, handshake, "
    "hooded hacker. Brief each idea so an image model can make it: build 'single' when one coherent scene is "
    "best; 'layered' when the protagonist must be placed, scaled or juxtaposed precisely (then describe the "
    "subject alone and the plate without it). Leave the text side calm. Because the image may contain no words, "
    "list in identifiers the 2-4 SHAPES that make the familiar object recognisable without any text (a credit "
    "card: gold chip, rounded corners, magnetic stripe; a bank: columns and pediment); a 'blank' object reads as "
    "a slab. Keep the protagonist big (subject_scale 0.5+) unless the move is about smallness. Set asset_route 'generated' (or "
    "'illustration' for drawn registers).")


def ideate(llm, prop: AudienceProposition, *, grammar: ThumbnailGrammar, n: int = 6, card=None,
           recent_moves: list[str] | None = None, direction: str = "", video_id: str | None = None) -> list[ArtIdea]:
    regs = "\n".join(f"- {k}: {v['say']} (suits {v['suits']})" for k, v in vocabulary()["registers"].items())
    prompt = (f"Audience proposition:\n{prop.model_dump_json(indent=1)}\n\nMoves:\n{_moves_text()}\n\n"
              f"Registers:\n{regs}\n\nChannel thumbnail grammar (type and colour are applied by our compositor, not "
              f"the image model): {grammar.model_dump_json()}\n"
              + (f"Property style: {card.name}: {card.summary} Palette {card.palette}. Use it when it serves the idea; "
                 f"a thumbnail may use a different register when the idea needs it.\n" if card else "")
              + f"Moves used in recent uploads (avoid repeating): {', '.join(recent_moves or []) or 'none'}\n"
              + (f"\nThe previous ideas were sent back: {direction}\n" if direction else "")
              + f"\nWrite {n} ideas with concept ids a1..a{n}. Use at least {min(5, n - 1)} different moves, at least "
                "two registers, and no more than half low-key.")
    out = llm.structured(agent="thumb_art_director", schema=ArtIdeaSet, video_id=video_id,
                         system=ART_DIRECTOR_SYSTEM + knowledge.brief("packaging", tags=["thumbnail"]), prompt=prompt)
    return out.ideas


def ideate_checked(llm, prop, *, grammar, n=6, card=None, recent_moves=None, video_id=None,
                   rounds: int = 2) -> tuple[list[ArtIdea], list[str]]:
    """Ideate, check deterministically, send problems back once. Returns (usable ideas, remaining problems)."""
    direction = ""
    for _ in range(rounds):
        ideas = ideate(llm, prop, grammar=grammar, n=n, card=card, recent_moves=recent_moves,
                       direction=direction, video_id=video_id)
        probs = slate_problems(ideas)
        if not probs:
            return ideas, []
        direction = "; ".join(probs)
    bad = {p.split(":")[0] for p in probs if not p.startswith("slate:")}
    return [i for i in ideas if i.concept.id not in bad], probs


# ---------------------------------------------------------------- compile

def compile_prompt(idea: ArtIdea, grammar: ThumbnailGrammar, card=None, part: str = "scene") -> str:
    """Brief -> prompt for one image. part: scene (single build), plate or subject (layered build)."""
    c, b = idea.concept, idea.brief
    v = vocabulary()
    reg = v["registers"].get(c.art_register, {}).get("say", "")
    if card is not None and c.art_register in ("", "property"):
        r = card.recipe
        reg = ", ".join(x for x in (r.style_prefix, r.palette_words, r.light, r.texture) if x)
    key = v["keys"].get(c.key, v["keys"]["mid"])
    text_side = {"left": "right", "right": "left"}.get(b.subject_side, grammar.text_side)
    palette = f"Palette: {', '.join(b.palette)}; the strongest accent only on {c.violation or 'the focal point'}." if b.palette else ""
    ident = (f" Make the {c.familiar_object or 'subject'} unmistakable through its shape: {', '.join(b.identifiers)}."
             if b.identifiers else "")
    avoid = "No text, letters, numbers, logos, signage or watermarks anywhere. No real or recognisable people."
    avoid += "".join(f" No {m}." for m in b.must_not)
    if part == "subject":
        return (f"{b.subject}.{ident} A single isolated object, centred, whole and uncropped, on a plain transparent background, "
                f"crisp clean edges, lit by {key}. {reg}. {avoid}")
    if part == "plate":
        return (f"{b.plate}. Background plate only: leave clear open space on the {b.subject_side} for an object to be "
                f"added later, and keep the {text_side} third calm and simple for a headline. {reg}. {key}. {palette} "
                f"{b.camera}. {avoid}")
    return (f"{b.scene}. One clear idea, readable as a silhouette at very small size: the {c.familiar_object or 'subject'} "
            f"is unmistakable and {c.violation or 'striking'}.{ident} The protagonist fills about {int(b.subject_scale * 100)}% "
            f"of the frame height on the {b.subject_side}; the {text_side} third is calm, simple negative space. "
            f"{reg}. {key}; {c.lighting_meaning}. {palette} {b.camera}. {avoid}").replace("  ", " ")


# ---------------------------------------------------------------- compose

def place(plate: Path, subject: Path, out: Path, *, side: str = "right", scale: float = 0.55) -> Path:
    """Our compositor: put a transparent protagonist on the plate at a chosen place and size, with a contact
    shadow and a touch of the plate's light on its edge so it sits in the scene rather than on it."""
    bg = Image.open(plate).convert("RGB").resize((W, H), Image.LANCZOS)
    fg = Image.open(subject).convert("RGBA")
    bbox = fg.getchannel("A").point(lambda a: 255 if a > 16 else 0).getbbox()
    if bbox is None:
        raise RenderBlocked([f"{subject.name}: subject has no opaque pixels"])
    fg = fg.crop(bbox)
    h = int(H * scale)
    w = max(1, int(fg.width * h / fg.height))
    if w > W * 0.7:
        w, h = int(W * 0.7), int(fg.height * W * 0.7 / fg.width)
    fg = fg.resize((w, h), Image.LANCZOS)
    cx = {"left": 0.28, "center": 0.5, "right": 0.72}.get(side, 0.72)
    x, y = int(W * cx - w / 2), int(H * 0.92 - h)
    x = max(0, min(W - w, x))
    alpha = fg.getchannel("A")
    shadow = Image.new("L", (W, H), 0)
    sd = ImageDraw.Draw(shadow)
    sd.ellipse([x + w * 0.1, y + h - h * 0.04, x + w * 0.9, y + h + h * 0.05], fill=110)
    shadow = shadow.filter(ImageFilter.GaussianBlur(max(4, w // 18)))
    base = Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), bg, shadow)
    # light wrap: blend the plate's colour into the subject's outer edge
    edge = alpha.filter(ImageFilter.MaxFilter(1)).filter(ImageFilter.GaussianBlur(3))
    edge_ring = Image.fromarray(np.clip(np.asarray(edge, np.int16) - np.asarray(alpha.filter(ImageFilter.MinFilter(5)), np.int16), 0, 255).astype(np.uint8))
    region = bg.crop((x, y, x + w, y + h)).filter(ImageFilter.GaussianBlur(12))
    fg_rgb = Image.composite(region, fg.convert("RGB"), edge_ring.point(lambda a: int(a * 0.35)))
    base.paste(fg_rgb, (x, y), alpha)
    out.parent.mkdir(parents=True, exist_ok=True)
    base.save(out)
    return out


# ---------------------------------------------------------------- contact sheet

def contact_sheet(items: list[tuple[str, Path]], out: Path, *, cols: int = 3) -> Path:
    """Each draft large (480x270) with its phone-size version (168x94) beside it, on a mid-grey feed tone,
    so the judge decides at the size the audience decides."""
    cw, ch, pad = 480 + 168 + 36, 270 + 40, 16
    rows = (len(items) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cw + pad, rows * ch + pad), (40, 40, 44))
    d = ImageDraw.Draw(sheet)
    fp, _ = font_file("Inter", 600)
    f = ImageFont.truetype(fp, 20) if fp else ImageFont.load_default()
    for k, (label, path) in enumerate(items):
        r, cidx = divmod(k, cols)
        x, y = pad + cidx * cw, pad + r * ch
        im = Image.open(path).convert("RGB")
        sheet.paste(im.resize((480, 270), Image.LANCZOS), (x, y + 28))
        sheet.paste(im.resize(PHONE, Image.LANCZOS), (x + 480 + 12, y + 28))
        d.text((x, y), label, font=f, fill=(235, 235, 235))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=90)
    return out


# ---------------------------------------------------------------- judge

JUDGE_SYSTEM = (
    "You are a demanding thumbnail critic with an art director's eye. The sheet shows each draft large and at phone "
    "size; judge at phone size first. Before reading the brief, write what you actually decode from the small "
    "picture in five words (seen_in_5_words). Score 0-3 on each of: " + ", ".join(ART_CRITERIA) + ". 0 absent, 1 weak, "
    "2 good, 3 would stop a scroll. 'idea' is whether there is a visual idea at all (a photo of the topic is 1 at "
    "best). 'decode' compares what you saw with the intended decode. 'truth' is 0 if the picture promises something "
    "the video can't pay off or fakes evidence. Penalise: slide-like layouts, dark muddy frames, generic stock "
    "scenes, clutter, garbled pseudo-text or logos (flag them), anatomy or object errors (flag them). Name the one "
    "change that would most improve each draft. Be honest; most drafts are not good.")


def judge(llm, drafts: dict[str, ArtIdea], sheet: Path, prop: AudienceProposition, *,
          video_id: str | None = None, model: str | None = None) -> ArtReview:
    briefs = {d: {"move": i.concept.move, "intended_decode": i.concept.decode_5_words, "title": i.concept.title,
                  "thumbnail_text_to_be_added": i.concept.thumbnail_text, "punchline": i.punchline}
              for d, i in drafts.items()}
    return llm.structured(agent="thumb_art_critic", schema=ArtReview, video_id=video_id, model=model, images=[sheet],
                          system=JUDGE_SYSTEM,
                          prompt=f"Proposition: {prop.model_dump_json()}\n\nDrafts on the sheet, labelled by id:\n"
                                 + json.dumps(briefs, indent=1))


def choose_finalists(review: ArtReview, drafts: dict[str, ArtIdea], k: int = 3) -> tuple[list[str], list[str]]:
    """Best passing drafts that also make a varied slate: different moves; at least two registers or keys."""
    notes = []
    ranked = sorted(review.scores, key=lambda s: (s.passes, s.total, s.scores.get("idea", 0),
                                                  moves().get(drafts[s.draft_id].concept.move, {}).get("robust_small", False)
                                                  if s.draft_id in drafts else False), reverse=True)
    ranked = [s for s in ranked if s.draft_id in drafts and not any("text" in f.lower() or "logo" in f.lower() for f in s.flags)]
    picked: list[ArtScore] = []
    for s in ranked:
        if not s.passes:
            continue
        mv = drafts[s.draft_id].concept.move
        if mv and mv in {drafts[p.draft_id].concept.move for p in picked}:
            continue
        picked.append(s)
        if len(picked) == k:
            break
    if not picked:
        good_ideas = [s for s in review.scores if s.scores.get("idea", 0) >= 2]
        if len(good_ideas) * 2 >= max(1, len(review.scores)):
            notes.append("no draft passed, but most ideas scored idea >= 2: execution failed, not the ideas. Revise "
                         "the drafts with the critic's fixes or use a stronger draft model")
        else:
            notes.append("no draft passed (>=22/33 with idea and decode >= 2): rethink the ideas, don't polish these")
    elif all(s.scores.get("idea", 0) <= 1 for s in picked):
        notes.append("every finalist has a weak idea; reject the slate")
    regs = {(drafts[s.draft_id].concept.art_register, drafts[s.draft_id].concept.key) for s in picked}
    if len(picked) >= 2 and len({r for r, _ in regs}) < 2 and len({k_ for _, k_ in regs}) < 2:
        notes.append("finalists share one register and key; the slate will test one look, not three")
    return [s.draft_id for s in picked], notes


# ---------------------------------------------------------------- make

def _ledger_generated(ledger, video_id, path, gm, note):
    if ledger is None:
        return None
    e = ledger.add(LedgerEntry(id=new_id(), video_id=video_id, asset_uri=str(path), source_name=gm.generation.provider,
                               license_type=LicenseType.generated,
                               license_detail=f"{gm.generation.provider}/{gm.generation.model} output",
                               notes=note + (f"; flags {','.join(gm.meta.get('flags', []))}" if gm.meta.get("flags") else "")))
    return e.id


def make(idea: ArtIdea, images, outdir: Path, grammar: ThumbnailGrammar, *, card=None, seed: int = 7,
         tag: str = "draft", ledger: RightsLedger | None = None, video_id: str = "") -> tuple[Path, float, list[str]]:
    """One picture for one idea. Returns (base image, cost, ledger ids). Layered builds composite here."""
    c, b = idea.concept, idea.brief
    if c.real_person_likeness or c.generated_text_in_image:
        raise RenderBlocked([f"{c.id}: likeness or words in a generated image are never rendered"])
    stem = outdir / f"{c.id}_{tag}"
    alpha_ok = "transparent" in inspect.signature(images.generate).parameters and getattr(images, "alpha", True)
    if b.build == "layered" and not alpha_ok and tag != "final":
        b = b.model_copy(update={"build": "single"})  # a draft only has to show the idea; the final gets the cut-out
        idea = idea.model_copy(update={"brief": b})
    if b.build == "layered":
        p = images.generate(compile_prompt(idea, grammar, card, "plate"), stem.with_name(stem.name + "_plate.png"),
                            width=W, height=H, seed=seed)
        kw = {"transparent": True} if alpha_ok else {}
        s = images.generate(compile_prompt(idea, grammar, card, "subject"), stem.with_name(stem.name + "_subject.png"),
                            width=1024, height=1024, seed=seed + 1, **kw)
        ids = [i for i in (_ledger_generated(ledger, video_id, p.path, p, f"thumb {c.id} plate"),
                           _ledger_generated(ledger, video_id, s.path, s, f"thumb {c.id} subject")) if i]
        if Image.open(s.path).mode != "RGBA":
            raise RenderBlocked([f"{c.id}: subject came back without transparency; use a model that supports it or a single build"])
        out = place(Path(p.path), Path(s.path), stem.with_suffix(".png"), side=b.subject_side, scale=b.subject_scale)
        return out, p.cost_usd + s.cost_usd, ids
    g = images.generate(compile_prompt(idea, grammar, card, "scene"), stem.with_suffix(".png"), width=W, height=H, seed=seed)
    ids = [i for i in (_ledger_generated(ledger, video_id, g.path, g, f"thumb {c.id} {tag}"),) if i]
    return Path(g.path), g.cost_usd, ids


def finish(idea: ArtIdea, base: Path, grammar: ThumbnailGrammar, out: Path, *, sources: list[str],
           ledger: RightsLedger | None, video_id: str, cost: float) -> RenderedThumb:
    """Typography and finishing from the property grammar; the text goes opposite the protagonist."""
    side = {"left": "right", "right": "left"}.get(idea.brief.subject_side, grammar.text_side)
    meta = _text(base, idea.concept, grammar, out, side)
    if ledger is not None:
        ledger.add(LedgerEntry(id=new_id(), video_id=video_id, asset_uri=str(out), source_name="studio",
                               license_type=LicenseType.owned, license_detail="thumbnail render",
                               notes=f"concept {idea.concept.id} ({idea.concept.move}); inputs {', '.join(sources) or 'none'}"))
    return RenderedThumb(idea.concept.id, idea.concept.asset_route, str(out), meta, sources, "", cost)


def _with_fix(idea: ArtIdea, fix: str) -> ArtIdea:
    if not fix:
        return idea
    idea = idea.model_copy(deep=True)
    idea.brief.scene = f"{idea.brief.scene}. Art direction note: {fix}"
    return idea


def _revise(llm, prop, slate, drafts, images, outdir, grammar, card, k, video_id) -> tuple[ArtReview, float]:
    """One revision round for drafts whose idea is good (idea >= 2) but whose execution failed: re-draft with the
    critic's fix, re-judge only those, keep the better score of the two."""
    review, cost = slate.review, 0.0
    cands = sorted((s for s in review.scores if not s.passes and s.scores.get("idea", 0) >= 2 and s.fix
                    and s.draft_id in drafts), key=lambda s: s.total, reverse=True)[:k]
    if not cands:
        return review, 0.0
    redone: dict[str, ArtIdea] = {}
    for s in cands:
        idea = _with_fix(drafts[s.draft_id], s.fix)
        try:
            p, c, _ = make(idea, images, outdir / "drafts", grammar, card=card, tag="draft2")
        except RenderBlocked as e:
            slate.notes.append(str(e))
            continue
        cost += c
        redone[s.draft_id] = idea
        slate.drafts[s.draft_id] = str(p)
    if not redone:
        return review, cost
    sheet = contact_sheet([(f"{d} (revised)", Path(slate.drafts[d])) for d in redone], outdir / "contact_sheet_r2.jpg")
    second = judge(llm, redone, sheet, prop, video_id=video_id)
    by_id = {s.draft_id: s for s in review.scores}
    for s in second.scores:
        if s.draft_id in redone and s.total >= by_id.get(s.draft_id, s).total:
            by_id[s.draft_id] = s
            drafts[s.draft_id] = redone[s.draft_id]
    slate.notes.append(f"revised {', '.join(redone)} with the critic's fixes")
    return review.model_copy(update={"scores": list(by_id.values())}), cost


@dataclass
class ArtSlate:
    ideas: list[ArtIdea]
    problems: list[str]
    drafts: dict[str, str] = field(default_factory=dict)       # draft id -> path
    sheet: str = ""
    review: ArtReview | None = None
    finals: list[RenderedThumb] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    cost_usd: float = 0.0


def run(llm, prop: AudienceProposition, *, grammar: ThumbnailGrammar, draft_images, final_images, outdir: Path,
        ledger: RightsLedger | None, video_id: str, card=None, n_ideas: int = 6, n_drafts: int = 6,
        finalists: int = 3, recent_moves: list[str] | None = None, ideas: list[ArtIdea] | None = None,
        revise: int = 3) -> ArtSlate:
    """ideas -> drafts -> contact sheet -> vision critic -> finals -> typography."""
    outdir.mkdir(parents=True, exist_ok=True)
    if ideas is None:
        ideas, probs = ideate_checked(llm, prop, grammar=grammar, n=n_ideas, card=card, recent_moves=recent_moves,
                                      video_id=video_id)
    else:
        probs = slate_problems(ideas)
    slate = ArtSlate(ideas=ideas, problems=probs)
    drafts: dict[str, ArtIdea] = {}
    for idea in ideas[:n_drafts]:
        try:
            p, cost, _ = make(idea, draft_images, outdir / "drafts", grammar, card=card, tag="draft")
        except RenderBlocked as e:
            slate.notes.append(str(e))
            continue
        drafts[idea.concept.id] = idea
        slate.drafts[idea.concept.id] = str(p)
        slate.cost_usd += cost
    if not drafts:
        slate.notes.append("no drafts rendered")
        return slate
    slate.sheet = str(contact_sheet([(f"{d}  {drafts[d].concept.move}  {drafts[d].concept.art_register}", Path(p))
                                     for d, p in slate.drafts.items()], outdir / "contact_sheet.jpg"))
    slate.review = judge(llm, drafts, Path(slate.sheet), prop, video_id=video_id)
    (outdir / "review.json").write_text(slate.review.model_dump_json(indent=1))
    if revise:
        slate.review, extra = _revise(llm, prop, slate, drafts, draft_images, outdir, grammar, card, revise, video_id)
        slate.cost_usd += extra
        (outdir / "review.json").write_text(slate.review.model_dump_json(indent=1))
    chosen, notes = choose_finalists(slate.review, drafts, finalists)
    slate.notes += notes
    fixes = {s.draft_id: s.fix for s in slate.review.scores}
    for cid in chosen:
        idea = drafts[cid]
        if fixes.get(cid):  # the critic's one fix goes into the final brief
            idea = idea.model_copy(deep=True)
            idea.brief.scene = f"{idea.brief.scene}. Art direction note: {fixes[cid]}"
        try:
            base, cost, ids = make(idea, final_images, outdir, grammar, card=card, tag="final", ledger=ledger,
                                   video_id=video_id)
        except RenderBlocked as e:
            slate.notes.append(str(e))
            continue
        slate.cost_usd += cost
        slate.finals.append(finish(idea, base, grammar, outdir / f"{cid}.jpg", sources=ids, ledger=ledger,
                                   video_id=video_id, cost=cost))
    return slate
