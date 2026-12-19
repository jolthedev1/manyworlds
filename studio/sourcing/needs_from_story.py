"""Real-picture needs from the story itself, so a new topic gets licensed pictures without a hand-written needs file.

Before this, `studio run` on a new topic sourced nothing: the sourcing stage read needs only from an overrides
file (ep02's real_needs.yaml / visuals.md), so every new episode fell back to designed frames alone.

The v4 Story Engine's architecture already says what the camera would have seen:
- set pieces: where, when, who, the object at the centre;
- characters: the people the story turns on;
- the logline and thesis: the institutions involved.

Needs come from three places:
1. Each set piece with a real place or institution in it gives one need, with its era taken from the set piece's
   `when`.
2. Each character who is a public figure gives one portrait need. "Public figure" means Wikidata knows them as a
   human with an image (P18), so a freely licensed portrait exists. Private people (a customer, a passenger) get
   no portrait need: the planner shows the record, not the person.
3. Each institution named in the logline gives one establishing need, in the story's era.

A need's `beats` are the paragraphs whose sentences cite that set piece's or character's facts. The planner can
then put the picture where the story talks about it.

4. Texture (texture.py): the period and place pictures an editor cuts to between those moments (oil storage tanks,
   a 1960s trading floor, soybeans), from the narration's concrete nouns, shown under a generic caption.

A place the narration qualifies ("Bayonne, New Jersey") is searched under that name everywhere: the bare "Bayonne"
found the French city's categories, and 300 of its pictures were then rejected as the wrong era.
"""
from __future__ import annotations

import json
import logging
import re
import urllib.parse
from collections.abc import Callable

from .real_library import Need, entities_of, era_of

log = logging.getLogger(__name__)

# Places that are only a staging idea, not somewhere a camera could have stood.
ABSTRACT_WHERE = re.compile(r"\b(on screen|screen|diagram|split[- ]screen|graphic|montage|black|title card|"
                            r"in (?:his|her|their) head|imagined|hypothetical)\b", re.I)
GENERIC_ENTITY = re.compile(r"^(The|A|An|He|She|They|It|We|You|I|Judge|Mr|Mrs|Ms|Dr|Chapter \d+|Paragraph \d+|"
                            r"Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday|Exchange|Court|January|February|March|April|May|June|July|August|September|October|November|December)$")

PersonCheck = Callable[[str], "str | None"]  # name -> the Commons file of their portrait, or None


def _slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").upper()[:24] or "X"


# words of a set piece that name no thing a photograph could show
SCENE_STOP = {"the", "a", "an", "of", "in", "on", "at", "to", "for", "by", "and", "or", "with", "from", "after", "before",
              "during", "its", "their", "his", "her", "this", "that", "these", "those", "first", "last", "primary",
              "line", "weekly", "daily", "monthly", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday",
              "sunday", "collapse", "bankruptcy", "arrangement", "valid", "forged", "moment", "day", "night", "week",
              "year", "month", "time", "sheet", "page", "record", "records", "scene", "place", "where", "when", "about", "into", "over", "under"}


def scene_terms(where: str, obj: str, ents: list[str], people: set[str]) -> list[str]:
    """Content words of a set piece beyond its place and its people ("tank", "farm", "receipt"): what a picture of
    THIS scene must say it shows."""
    drop = {w.lower() for e in list(ents) + list(people) for w in re.findall(r"[A-Za-z]+", e)}
    words = re.findall(r"[A-Za-z][a-z]+", f"{where} {obj}")
    out = [w.lower() for w in words if len(w) > 3 and w.lower() not in SCENE_STOP and w.lower() not in drop
           and not w[0].isupper()]
    return list(dict.fromkeys(out))


def _entities(text: str, drop: set[str]) -> list[str]:
    out = []
    for e in entities_of(text):
        if GENERIC_ENTITY.match(e) or e.lower() in drop or len(e) < 3:
            continue
        out.append(e)
    return list(dict.fromkeys(out))


def beats_for(facts: list[str], directed: dict | None) -> list[str]:
    """Paragraph ids (P01...) whose sentences cite any of `facts`, in order."""
    if not directed or not facts:
        return []
    want = set(facts)
    out = []
    for s in directed.get("sentences", []):
        if want & set(s.get("facts") or []):
            b = s.get("beat") or str(s.get("id", "")).split(".")[0]
            if b and b not in out:
                out.append(b)
    return out


def story_era(arch: dict) -> tuple[int, int] | None:
    """The span of the years the set pieces name, or None."""
    years = []
    for sp in arch.get("set_pieces", []):
        e = era_of(str(sp.get("when", "")))
        if e:
            years += list(e)
    return (min(years), max(years)) if years else None


def needs_from_architecture(arch: dict, directed: dict | None = None, *, person_check: PersonCheck | None = None,
                            max_needs: int = 18, texture: bool = True, max_texture: int = 12) -> list[Need]:
    """Needs for the real pictures this story can use; see the module docstring.

    `person_check(name) -> str | None` gives a public figure's portrait file on Commons (Wikidata's P18), or None.
    The portrait need is pinned to that exact file: a search by name found a stranger in the first live test
    ("Kendall" returned a letter from a Captain Kendall). With no check, no portrait needs are made: guessing
    would risk a stranger's face, or the wrong person's."""
    arch = arch.get("architecture", arch)
    people = {c.get("name", "") for c in arch.get("characters", [])}
    aliases = {a.lower() for c in arch.get("characters", []) for a in [c.get("name", "")] + list(c.get("aliases") or [])}
    era = story_era(arch)
    needs: list[Need] = []
    from .texture import qualified_places, texture_needs
    places = qualified_places(directed, arch)

    def qualify(ents: list[str]) -> list[str]:
        out = [places.get(e, e) for e in ents]
        full = {v.split(", ", 1)[1] for v in out if ", " in v}
        return list(dict.fromkeys(e for e in out if e not in full))  # "New Jersey" is inside "Bayonne, New Jersey"

    def qualify_text(t: str) -> str:
        for short, full in places.items():
            t = re.sub(rf"\b{re.escape(short)}\b(?!,)", full.replace(",", ""), t)
        return t

    for sp in arch.get("set_pieces", []):
        where, when, obj = str(sp.get("where", "")), str(sp.get("when", "")), str(sp.get("object", ""))
        if ABSTRACT_WHERE.search(where):
            continue
        ents = qualify([e for e in _entities(f"{where}. {obj}", aliases) if e not in people])
        if not ents:
            continue
        e = era_of(when) or era  # "A Friday, before the collapse" has no year: the story's own span stands in
        needs.append(Need(id=f"SP-{_slug(sp.get('id', ''))}", brief=f"{where}, {when}: {obj}".strip(", :"),
                          use="prop", beats=beats_for(list(sp.get("facts") or []), directed), entities=ents[:4],
                          era=e, max_items=2, optional=True, era_slack=3 if e else 5, loc_dates=True,
                          scene_terms=scene_terms(where, obj, ents, people | {a.title() for a in aliases}),
                          # the scene's own words, not only its place: "Bayonne" alone found a country club for
                          # "Bayonne tank farm"
                          loc_queries=[q for q in dict.fromkeys([qualify_text(re.sub(r"[^\w' -]", " ", where).strip()),
                                                                  re.sub(r",", "", " ".join(ents[:1] + [obj]))[:60].strip()])
                                       if q]))

    if person_check is not None:
        for c in arch.get("characters", []):
            name = str(c.get("name", "")).strip()
            tries = [n for n in [name] + [str(a).strip() for a in (c.get("aliases") or [])] if len(n.split()) >= 2]
            file = None
            for n in dict.fromkeys(tries):  # "Anthony DeAngelis" is "Tino De Angelis" to Wikidata
                try:
                    file = person_check(n)
                except Exception as ex:  # noqa: BLE001 - no portrait beats a crashed stage
                    log.warning("person check failed for %s: %s", n, str(ex)[:120])
                    file = None
                if file:
                    break
            if not file or not isinstance(file, str):
                continue
            needs.append(Need(id=f"PER-{_slug(name)}", brief=f"Portrait photograph of {name}", use="portrait",
                              beats=beats_for(list(c.get("facts") or []), directed), entities=[name], person=name,
                              max_items=1, optional=True, pins=[f"wikimedia:File:{file}"]))

    seen = {e.lower() for n in needs for e in n.entities}
    for ent in institutions(directed, aliases | {p.lower() for p in people}):
        said_as = ent
        ent = places.get(ent, ent)
        if ent.lower() in seen:
            continue
        seen.add(ent.lower())
        said = [str(x.get("beat") or str(x.get("id", "")).split(".")[0]) for x in (directed or {}).get("sentences", [])
                if said_as.lower() in str(x.get("vo", "")).lower()]
        needs.append(Need(id=f"X-{_slug(ent)}", brief=f"{ent}" + (f", {era[0]}-{era[1]}" if era else ""), use="prop",
                          beats=list(dict.fromkeys(said)), entities=[ent], era=era, max_items=2, optional=True,
                          era_slack=5, era_back=10, loc_dates=True))  # the firm's older pictures still show it (era.window)
    needs = needs[:max_needs]
    if texture:
        have = {n.id for n in needs}
        needs += [n for n in texture_needs(directed, era, arch=arch, max_needs=max_texture) if n.id not in have]
    return needs


def institutions(directed: dict | None, drop: set[str], *, top: int = 4, min_count: int = 2) -> list[str]:
    """The proper nouns the narration keeps returning to, people excluded: the airline, the bank, the airport.
    A sentence's first word is skipped (capitalised by position, not by name); possessives fold into the name;
    a short form folds into a longer one the narration also uses ("American" into "American Airlines")."""
    import collections
    if not directed:
        return []
    c: collections.Counter = collections.Counter()
    for s in directed.get("sentences", []):
        words = str(s.get("vo", "")).split()
        for e in set(entities_of(" ".join(words[1:]))):
            e = re.sub(r"[\u2019']s$", "", e)
            if GENERIC_ENTITY.match(e) or len(e) < 3 or e.lower() in drop or any(w.lower() in drop for w in e.split()):
                continue
            c[e] += 1
    for short in list(c):
        longer = [k for k in c if k != short and (k.startswith(short + " ") or k.endswith(" " + short))]
        if longer:
            c[max(longer, key=c.get)] += c.pop(short)
    return [e for e, n in c.most_common() if n >= min_count][:top]


# ---------------------------------------------------------------- Wikidata: is this a public figure with a portrait?

WIKIDATA_SPARQL = "https://query.wikidata.org/sparql"


def wikidata_person_check(fetch: Callable[[str], bytes] | None = None) -> PersonCheck:
    """A person_check: the Commons file name of the portrait (P18) when Wikidata has exactly one human with this
    English label or alias and an image, else None. Two or more matching humans give None: the portrait could be
    the wrong person."""
    if fetch is None:
        from ..verified_data import _fetch as fetch  # the project's user agent and proxy-aware fetch

    def check(name: str) -> str | None:
        lit = json.dumps(name)
        q = ("SELECT DISTINCT ?p ?img WHERE { { ?p rdfs:label %s@en } UNION { ?p skos:altLabel %s@en } "
             "?p wdt:P31 wd:Q5 . ?p wdt:P18 ?img . } LIMIT 4" % (lit, lit))
        raw = fetch(f"{WIKIDATA_SPARQL}?format=json&query={urllib.parse.quote(q)}")
        rows = json.loads(raw).get("results", {}).get("bindings", [])
        if len({r.get("p", {}).get("value") for r in rows}) != 1:
            return None
        url = rows[0].get("img", {}).get("value", "")
        name_ = urllib.parse.unquote(url.rsplit("/", 1)[-1]) if "/" in url else ""
        return name_ or None
    return check
