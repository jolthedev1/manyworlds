"""Packaging first: the chosen title and thumbnail become a HookContract the Story Engine must pay off within
30 seconds.

    contract_for(pkg, facts)          PackagedAngle + research -> HookContract
    from_concept(concept, dossier)    the writers' room's PackagingConcept + Dossier -> HookContract
    brief_block(contract)             the text block a hook / architect prompt includes
    hook_problems(contract, text)     code check of a narration's first payoff_by_s seconds against the contract
    image_terms(contract, facts)      the thumbnail picture's concrete words that the research also uses
    image_problems(contract, text, facts)   the picture's grounded words a text never says

The contract schema is studio.schemas.creative.HookContract (PackagingConcept.hook_contract carries it).
"""

from __future__ import annotations

import re

from ..schemas.creative import HookContract
from .schemas import PackagedAngle
from .signals import STOP, content, stem, words

WPM = 155   # the narrator's measured pace (docs/STORY_ENGINE.md); the Story Engine times sentences at it

# words that name nothing a viewer could see or remember: never a promise term
WEAK = set("""free cost costs paid pay made make makes way thing things time times day days year years came come
went get got really actually inside story nobody never ever every almost more than less worth price prices own
became become behind first last one two three four five six seven eight nine ten hundred thousand million billion
dollar dollars pound pounds percent number lost lose loses won win wins sold sell bought buy kept keep left said did
was were had has have took take gave give told tell knew know went how why what who which""".split())


PRONOUNS = set("him her hers them its himself herself itself themselves someone something".split())
# where and how things sit in a picture: staging, never the thing the viewer clicked to see
STAGING = set("""under above below beside behind inside outside between across around along atop beneath near
held hold holds holding thin thick small large big tiny huge single open closed half full empty top bottom centre
center middle side front back left right lone giant little""".split())


def _facts_text(facts) -> list[str]:
    out = []
    for f in facts or []:
        out.append(f if isinstance(f, str) else getattr(f, "text", "") or str(f))
    return out


def promise_terms(pkg: PackagedAngle, facts: list[str], k: int = 3) -> list[str]:
    """1-3 lower-case words from the title and thumbnail text the hook must say: specific (not WEAK, not a stop
    word), preferably ones the research also uses, title order first. Spoken numbers are excluded: the narration
    has no digits, and 'forty-eight million' is checked by the fact gate, not here."""
    fact_words = set()
    for f in facts:
        fact_words |= content(f)
    seen, ranked = set(), []
    for src_rank, src in enumerate((pkg.title, pkg.thumbnail.text)):
        for pos, w in enumerate(words(src)):
            w = w.strip("'’-")
            if not w or w in STOP or w in WEAK or w[0].isdigit() or len(w) < 3 or stem(w) in seen:
                continue
            seen.add(stem(w))
            ranked.append((0 if stem(w) in fact_words else 1, src_rank, -len(w), pos, w))
    ranked.sort()
    return [r[-1] for r in ranked[:k]]


def contract_for(pkg: PackagedAngle, facts=None, *, payoff_by_s: float = 30.0, source: str = "ideation",
                 must_not_imply: list[str] | None = None) -> HookContract:
    ft = _facts_text(facts)
    ids = list(pkg.fact_ids)
    payoff = [ft[int(m.group(1)) - 1] for i in ids if (m := re.fullmatch(r"[fF]?(\d+)", str(i)))
              and 0 < int(m.group(1)) <= len(ft)]
    if not payoff and ft:   # the facts that share the most specific words with the promise
        mine = content(pkg.promise + " " + pkg.title + " " + pkg.thumbnail.text)
        scored = sorted(((len(content(f) & mine), k) for k, f in enumerate(ft)), reverse=True)
        payoff = [ft[k] for n, k in scored[:3] if n >= 2]
    return HookContract(title=pkg.title, thumbnail_text=pkg.thumbnail.text, thumbnail_image=pkg.thumbnail.image,
                        promise=pkg.promise, click_reason=pkg.click_reason, promise_terms=promise_terms(pkg, ft),
                        payoff_by_s=payoff_by_s, payoff_facts=payoff, fact_ids=ids,
                        must_not_imply=list(must_not_imply or []), source=source)


def from_concept(concept, dossier=None, *, payoff_by_s: float = 30.0) -> HookContract:
    """The writers' room path: a PackagingConcept (title, thumbnail concept and text, promise) and the verified
    Dossier (claims) -> the contract. Claim ids become fact ids."""
    from .schemas import Thumbnail
    claims = list(getattr(dossier, "claims", []) or [])
    pkg = PackagedAngle(id=getattr(concept, "idea_id", ""), promise=concept.promise, title=concept.title,
                        thumbnail=Thumbnail(image=getattr(concept, "thumbnail_concept", ""),
                                            text=getattr(concept, "thumbnail_text", "")),
                        click_reason=getattr(concept, "serves_emotional_promise", ""))
    c = contract_for(pkg, [x.text for x in claims], payoff_by_s=payoff_by_s, source="writers_room")
    by_text = {x.text: x.id for x in claims}
    c.fact_ids = [by_text[t] for t in c.payoff_facts if t in by_text]
    return c


def brief_block(c: HookContract) -> str:
    """What a hook writer, cold-open writer or architect reads. Plain text, stable order (it can sit in a cached
    prefix)."""
    lines = [f"PACKAGING CONTRACT (the viewer clicked on this; the narration pays it off by {c.payoff_by_s:g} s)",
             f"- Title: {c.title}",
             f"- Thumbnail: {c.thumbnail_image}" + (f" | text: {c.thumbnail_text}" if c.thumbnail_text else ""),
             f"- Promise: {c.promise}"]
    if c.click_reason:
        lines.append(f"- Why they clicked: {c.click_reason}")
    if c.promise_terms:
        lines.append(f"- Say these words by {c.payoff_by_s:g} s: {', '.join(c.promise_terms)}")
    if c.payoff_facts:
        lines.append("- Pay it with these facts: " + " | ".join(c.payoff_facts))
    if c.must_not_imply:
        lines.append("- Must not imply: " + "; ".join(c.must_not_imply))
    lines.append("- The open may withhold the answer, never the thing the title and thumbnail showed.")
    return "\n".join(lines)


def _said(term: str, text_words: list[str]) -> bool:
    t = stem(term.lower())
    return any(w.startswith(t) or stem(w) == t for w in text_words)


def hook_problems(c: HookContract, narration: str, *, wpm: float = WPM) -> list[str]:
    """Problems with the first payoff_by_s seconds of a narration (plain spoken text) against the contract.
    Empty = the hook pays the package. Checks: every promise term is said in the window; the window shares
    concrete words with the thumbnail picture or a payoff fact (the open shows what the viewer clicked on)."""
    ws = words(narration)
    n = int(round(c.payoff_by_s * wpm / 60))
    window = ws[:n]
    out = []
    missing = [t for t in c.promise_terms if not _said(t, window)]
    if missing:
        out.append(f"the first {c.payoff_by_s:g} s never say the package's promise terms: {', '.join(missing)}")
    anchors = content(c.thumbnail_image) | set().union(*[content(f) for f in c.payoff_facts]) if (
        c.thumbnail_image or c.payoff_facts) else set()
    anchors -= {stem(w) for w in STOP}
    if anchors and not (anchors & {stem(w) for w in window}):
        out.append(f"the first {c.payoff_by_s:g} s show nothing from the thumbnail picture or the payoff facts")
    return out


def image_terms(c: HookContract, facts=(), k: int = 4) -> list[str]:
    """The concrete words of the thumbnail picture that the research also uses (the picture's elements the facts
    can show), in picture order; over k, the k the research uses least. Words only the picture has ('tiny', 'center') are staging, not a
    promise; words the research has ('tanks', 'water') are what the viewer clicked to see. `facts`: texts (pass
    only facts that may be said: a banned fact grounds nothing)."""
    df: dict[str, int] = {}
    for f in _facts_text(facts):
        for st in content(f) | content(f.replace("-", " ")):   # 'water-filled tanks' grounds 'water'
            df[st] = df.get(st, 0) + 1
    fact_stems = set(df)
    out, seen = [], set()
    for w in words(c.thumbnail_image.replace("-", " ")):
        w = w.strip("'’-")
        if not w or w in STOP or w in WEAK or w[0].isdigit() or len(w) < 3 or stem(w) in seen:
            continue
        if w in PRONOUNS or w in STAGING or w.endswith(("ed", "ing", "ly")):   # a state ('filled'), not a thing
            continue
        if stem(w) not in fact_stems:   # a compound the research splits: 'seawater' is the research's 'water'
            part = max((x for x in fact_stems if len(x) >= 4 and stem(w).endswith(x)), key=len, default="")
            if not part or part in seen:
                continue
            w = part
        if stem(w) in fact_stems:
            seen.add(stem(w))
            out.append(w)
    # over k, keep the rarest in the research (the picture's own element, not the story's every-fact word)
    keep = set(sorted(out, key=lambda w: (df[stem(w)], out.index(w)))[:k])
    return [w for w in out if w in keep]


def image_problems(c: HookContract, text: str, facts=(), terms: list[str] | None = None) -> list[str]:
    """The thumbnail picture's grounded words (image_terms) that `text` never says. Empty = the text shows it."""
    terms = image_terms(c, facts) if terms is None else terms
    ws = words(text.replace("-", " "))
    return [t for t in terms if not (_said(t, ws) or (len(t) >= 4 and any(stem(t) in w for w in ws)))]
