"""Build the video-level StoryContext: who and what the story is about, when and where.

With an LLM the editor reads the whole script (and the research dossier's actors, if any). Without
one, a deterministic pass pulls recurring proper names, the dominant year and known places, which
is enough to stop "the airline" from meaning "any airplane".
"""

from __future__ import annotations

import re
from collections import Counter

from ..schemas.editorial import Entity, EntityKind, StoryContext

COMPANY_HINTS = ("airlines", "airways", "air lines", "inc", "corp", "bank", "group", "holdings", "motors", "capital",
                 "partners", "express", "company", "co.")
PLACE_WORDS = {"chicago", "new york", "london", "dallas", "houston", "atlanta", "denver", "san francisco", "washington",
               "texas", "california", "europe", "asia", "america", "united states", "u.s.", "wall street", "detroit",
               "seattle", "tokyo", "paris", "frankfurt", "dubai", "singapore", "hong kong", "mojave", "arizona"}
SKIP = {"the", "a", "an", "and", "but", "in", "on", "at", "it", "this", "that", "then", "so", "by", "for", "of",
        "to", "when", "what", "why", "how", "who", "now", "here", "there", "one", "two", "and", "or", "not", "if",
        "they", "we", "you", "he", "she", "its", "their", "our", "your", "every", "some", "no", "yes", "show"}
MONTHS = {"january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december"}


def _proper_phrases(text: str) -> Counter:
    """Runs of capitalised words that aren't just sentence starts."""
    out: Counter = Counter()
    for sent in re.split(r"(?<=[.!?])\s+|\n", text):
        toks = re.findall(r"[A-Za-z][\w&'.-]*", sent)
        run: list[str] = []
        for i, t in enumerate(toks + ["x"]):
            base = re.sub(r"'(s|re|ll|ve|d|t)$", "", t.lower())
            cap = (t[:1].isupper() and base not in SKIP and t.lower() not in MONTHS
                   and not (re.search(r"'(s|re|ll|ve|d|t)$", t.lower()) and base in SKIP | {"that", "there", "here", "it", "what", "let"}))
            if cap and not (i == 0 and len(toks) > 1 and not toks[1][:1].isupper() and t.lower() in SKIP):
                run.append(t.strip(".'"))
            else:
                if run:
                    name = " ".join(run)
                    if not (len(run) == 1 and i - len(run) == 0 and run[0].lower() in SKIP):
                        out[name] += 1
                run = []
    return out


def _kind(name: str) -> EntityKind:
    n = name.lower()
    if any(h in n.split() or n.endswith(h) for h in COMPANY_HINTS):
        return EntityKind.company
    if n in PLACE_WORDS:
        return EntityKind.place
    return EntityKind.organisation if n.isupper() and len(n) <= 6 else EntityKind.thing


def heuristic_context(text: str, *, title: str = "", actors: list | None = None) -> StoryContext:
    phrases = _proper_phrases(text)  # the title is packaging, not narration: it names no entities
    years = Counter(re.findall(r"\b(19[0-9]{2}|20[0-3][0-9])\b", text))
    era = years.most_common(1)[0][0] if years else None
    entities: list[Entity] = []
    seen: set[str] = set()
    for a in actors or []:
        name = getattr(a, "name", None) or a.get("name")
        real = getattr(a, "real_person", True) if not isinstance(a, dict) else a.get("real_person", True)
        if name and name.lower() not in seen:
            entities.append(Entity(name=name, kind=_kind(name) if _kind(name) != EntityKind.thing else EntityKind.person,
                                   real=bool(real), era=era))
            seen.add(name.lower())
    for name, n in phrases.most_common(20):
        low = name.lower()
        if low in seen or low in PLACE_WORDS or len(name) < 3:
            continue
        # fold a short form into a longer name ("United" -> "United Airlines"), whatever its count
        host = next((e for e in entities if low in e.name.lower() or e.name.lower() in low), None)
        if host is None:
            longer = next((p for p in phrases if p.lower() != low and re.search(rf"\b{re.escape(low)}\b", p.lower())
                           and (phrases[p] >= 2 or _kind(p) == EntityKind.company)), None)
            if longer:
                continue  # its longer form is coming; it will be folded then
        if host:
            if low != host.name.lower() and name not in host.aliases:
                host.aliases.append(name)
            continue
        if n >= 2 or _kind(name) == EntityKind.company:
            entities.append(Entity(name=name, kind=_kind(name), era=era))
            seen.add(low)
            for p, k in phrases.items():  # short forms already passed over
                pl = p.lower()
                if pl != low and re.search(rf"\b{re.escape(pl)}\b", low) and p not in entities[-1].aliases:
                    entities[-1].aliases.append(p)
    places = sorted({p for p in PLACE_WORDS if re.search(rf"\b{re.escape(p)}\b", text.lower())})
    low = text.lower()

    def mentions(e: Entity) -> int:
        return sum(len(re.findall(rf"\b{re.escape(n.lower())}\b", low)) for n in e.names())

    companies = sorted((e for e in entities if e.kind == EntityKind.company), key=mentions, reverse=True)
    subject = (companies or sorted(entities, key=mentions, reverse=True) or [Entity(name=title or "the story")])[0].name
    for e in entities:  # generic references to the main company resolve to it
        if e.name == subject and e.kind == EntityKind.company:
            for g in ("the airline", "the carrier", "the company"):
                if g not in e.aliases:
                    e.aliases.append(g)
    return StoryContext(subject=subject, logline=title, era=era, places=places, entities=entities[:12])


CONTEXT_PROMPT = """Read this documentary script and describe what it is about, for the editor and the media researcher.
- subject: the story's main subject (a company, person, place or event).
- era: the story's present (a year or decade). places: where it happens.
- entities: every real company, person, place, product or event the pictures may need to show, with aliases the
  narration uses (including generic references like "the airline"), the era that matters, and visual signatures that
  make it recognisable on screen (livery, building, product shape, location). real=false only for fictional things.
- key_claims: the 3-6 claims the story rests on.

Title: {title}
Script:
{text}"""


def build_story_context(text: str, *, title: str = "", actors: list | None = None, llm=None,
                        video_id: str | None = None) -> StoryContext:
    base = heuristic_context(text, title=title, actors=actors)
    if llm is None:
        return base
    try:
        return llm.structured(system="You are a documentary story editor.", prompt=CONTEXT_PROMPT.format(title=title, text=text[:20000]),
                              schema=StoryContext, agent="editorial.context", video_id=video_id, effort="low")
    except Exception:  # noqa: BLE001 - the deterministic context is always usable
        return base
