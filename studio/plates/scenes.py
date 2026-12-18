"""What to illustrate: generic, house-style scenes for the stretches of a film that real pictures cannot cover.

A scene is one sentence a model can draw: a place, an object, an action, the period. Never a person anyone could
recognise, a brand, a logo, a document's words or a figure (plates are illustrative only: docs/LOOK.md, rights).

Two writers:
- `from_architecture`: deterministic, free. The v4 story architecture already describes pictures: the metaphor
  images, the set pieces' `visual`, the sequences' scenes, the gags' "Picture:" halves and the ending image. Their
  real names are swapped for generic roles, quotes and numbers are dropped, and the story's period is added.
- `from_llm`: one model call (the paid path only) that reads the narration paragraph by paragraph and writes one
  scene per stretch that has no real picture, so plates land where the type cards were.

Both go through `generic()` and the house style's `never` list, so a model's scene is held to the same rules.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from pydantic import BaseModel, Field

from ..planner.llm import MODEL as LABEL_MODEL  # the planner's mid-tier model: the same kind of short writing
from ..sourcing.real_library import era_of

ORG = re.compile(r"\b(co\.?|company|corp\.?|corporation|inc\.?|bank|banks|exchange|express|crude|warehousing|trust|"
                 r"fund|board|partners|brothers|group|holdings|securities|court|commission|times|journal)\b", re.I)
PLACE = re.compile(r"\b(street|york|jersey|city|river|county|island|bay|harbor|harbour|port|state|america|"
                   r"london|chicago|washington)\b", re.I)
NOWHERE = re.compile(r"(?i)^(not specified|unknown|n/?a|none|various|-)?$")
PREP = r"(?:in|at|to|from|across|near|of|outside|inside|on)"
DAYS = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "january", "february", "march",
        "april", "may", "june", "july", "august", "september", "october", "november", "december"}
LEADING = re.compile(r"^(on|but|the|what|then|so|every|after|in|by|and|early|later|until|its|it's|that's|a|an|"
                     r"his|her|their|this|those|these|more|most|some|many|one)\s+", re.I)
NUMBER = re.compile(r"(?:\$\s?)?\b\d[\d,.]*s?(?:\s?(?:%|percent|per cent|million|billion|thousand|m\b|bn\b|x\b))?", re.I)
QUOTED = re.compile(r"[\"“”][^\"“”]{2,160}[\"“”]|(?<![A-Za-z])'[^']{3,160}'(?![A-Za-z])")


class Scene(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9_]+$")
    scene: str = Field(description="what to draw: place, objects, action, period; no names, words or numbers")
    paras: list[str] = Field(default_factory=list, description="paragraph ids (P01...) the scene is for")
    source: str = Field("", description="metaphor | set_piece | sequence | gag | ending | llm")
    why: str = Field("", description="the narration idea it carries (goes into the caption the planner matches)")


# ---------------------------------------------------------------- names out

def _story_text(directed: dict | None) -> str:
    return " ".join(str(s.get("vo") or "") for s in (directed or {}).get("sentences", []))


def real_names(arch: dict, directed: dict | None = None) -> dict[str, str]:
    """name (as written) -> "org" | "person" | "name": every proper name the story uses, so none reaches a prompt.
    Characters and aliases from the architecture, the people and institutions its scenes name, and the capitalised
    names the narration never writes in lower case (Bayonne, Haupt)."""
    arch = arch.get("architecture", arch)
    out: dict[str, str] = {}

    def add(n: str, kind: str = "") -> None:
        n = re.sub(r"['’]s$", "", str(n).strip()).strip(" .,")
        if len(n) < 3 or n.lower() in DAYS:
            return
        k = kind or ("org" if ORG.search(n) else "place" if PLACE.search(n) else "name")
        out.setdefault(n, k)

    for c in arch.get("characters", []):
        name = str(c.get("name", ""))
        kind = "org" if ORG.search(name) else "person" if len(name.split()) >= 2 and name.split()[0][:1].isupper() \
            and not re.match(r"(?i)the\b", name) else ""
        for n in [name] + list(c.get("aliases") or []):
            add(n, kind)
    for n in (directed or {}).get("characters", []) or []:
        add(n if isinstance(n, str) else str(n.get("name", "")))
    for sp in arch.get("set_pieces", []):
        for n in sp.get("who") or []:
            add(n)
    for q in arch.get("sequences", []):
        for sc in q.get("scenes") or []:
            for n in sc.get("who") or []:
                add(n)
    text = _story_text(directed)
    lower = {w for w in re.findall(r"\b[a-z][a-z'’-]+\b", text)}
    # a run that opens a sentence may be an ordinary word ("But", "Many"): only runs met mid-sentence count
    runs = [m.group(1) for sent in re.split(r"(?<=[.!?])\s+|[\"“”:;(]\s*", text)
            for m in re.finditer(r"\b([A-Z][a-zA-Z'’]+(?:[ \t]+(?:&[ \t]+)?[A-Z][a-zA-Z'’]+)*)", sent) if m.start() > 0]
    for run in runs:
        run = LEADING.sub("", run)
        words = run.split()
        if not words or any(re.sub(r"['’]s$", "", w.lower()) in lower for w in words):
            continue
        add(run)
    # descriptive "characters" ("The court", "Investigators", "American Express's warehouse custodian") are roles,
    # not names: keep only their capitalised words
    for n in list(out):
        caps = [w for w in n.split() if (w[:1].isupper() or w == "&") and w.lower() not in ("the", "a", "an")]
        if len(caps) < len(n.split()):
            kind = out.pop(n)
            if caps and not (len(caps) == 1 and caps[0].lower() in lower):
                add(" ".join(caps), kind if kind != "person" else "")
    # a role the narration also writes in lower case ("Investigators", "The court") is not a name
    return {n: k for n, k in out.items() if len(n.split()) > 1 or n.lower() not in lower}


def generic(text: str, names: dict[str, str], *, era: str = "") -> str:
    """The scene with every real name swapped for a generic role, quotes and numbers removed, the period added."""
    t = " " + str(text) + " "
    t = QUOTED.sub(" a document ", t)
    for n in sorted(names, key=len, reverse=True):
        role = {"org": "a firm", "person": "a man in a suit", "place": ""}.get(names[n], "")
        pat = re.escape(n) + (r"\.?" if re.search(r"(?i)\b(co|inc|corp|ltd|bros)$", n) else "") + r"(?:['’]s)?"
        # "in Bayonne", "across the river to New Jersey": a place drops out with its preposition
        t = re.sub(rf"\b{PREP}\s+(?:the\s+)?{pat}(?!\w)", " ", t, flags=re.I) if names[n] != "person" else t
        t = re.sub(rf"\b{pat}(?!\w)", role, t, flags=re.I)
    t = NUMBER.sub(" ", t)
    # a bare "tank" drew a military tank on a forger's wall (salad_back, live take 2): say which kind
    t = re.sub(r"\b(?<!oil )(?<!storage )(?<!fuel )(?<!water )(?<!think )(?<!fish )(tanks?)\b",
               lambda m: f"{'S' if m.group(1)[0] == 'T' else 's'}torage {m.group(1).lower()}", t, flags=re.I)
    t = re.sub(r"\b([Aa])\s+(?=[aeiouAEIOU])", r"\1n ", t)
    t = re.sub(r"\b(a|an|the|of|in|with|and)\s+(?=[,.;:]|$)", " ", t)
    t = re.sub(r"\s+([,.;:])", r"\1", re.sub(r"\s{2,}", " ", t)).strip(" ,.;:")
    t = re.sub(r"([,;:])\1+", r"\1", t)
    if era and era.split()[-1] not in t:
        t = f"{t}, {era}"
    return t[:1].upper() + t[1:] if t else t


def story_period(arch: dict) -> str:
    """'early 1960s' from the years the architecture names (set pieces first, then any year in it)."""
    arch = arch.get("architecture", arch)
    years = []
    for sp in arch.get("set_pieces", []):
        e = era_of(str(sp.get("when", "")))
        if e:
            years += list(e)
    if not years:
        years = [int(y) for y in re.findall(r"\b(1[89]\d\d|20[0-4]\d)\b", json.dumps(arch))]
    if not years:
        return ""
    y = sorted(years)[len(years) // 2]
    part = "early" if y % 10 < 4 else "mid" if y % 10 < 7 else "late"
    return f"{part} {y // 10 * 10}s"


def slug(text: str, taken: set[str]) -> str:
    words = [w for w in re.findall(r"[a-z]+", text.lower()) if w not in {"a", "an", "the", "of", "in", "on", "and",
                                                                         "with", "at", "to", "its", "one"}]
    base = "_".join(words[:4]) or "plate"
    s, k = base, 2
    while s in taken:
        s, k = f"{base}_{k}", k + 1
    taken.add(s)
    return s


def usable(scene: str, never: list[str]) -> bool:
    """A scene worth drawing: enough concrete words left after the names went, nothing the style refuses."""
    s = scene.lower()
    if any(w.lower() in s for w in never) or re.search(r"\b(portrait|likeness|logo|headline|caption|text reading|"
                                                          r"ropes?|noose|gallows|hang(?:s|ed|ing)?|guns?|pistol|"
                                                          r"blood|corpse|coffin|grave)\b", s):
        return False
    content = [w for w in re.findall(r"[a-z]{4,}", s) if w not in {"firm", "broker", "suit", "early", "late", "with",
                                                                   "that", "this", "from", "into", "their"}]
    return len(content) >= 3


# ---------------------------------------------------------------- the free writer

def _paras_of_sequence(directed: dict | None, seq: str) -> list[str]:
    out = []
    for s in (directed or {}).get("sentences", []):
        if s.get("sequence") == seq:
            b = s.get("beat") or str(s.get("id", "")).split(".")[0]
            if b and b not in out:
                out.append(b)
    return out


def _paras_of_facts(directed: dict | None, facts: list[str]) -> list[str]:
    from ..sourcing.needs_from_story import beats_for
    return beats_for(list(facts or []), directed)


def from_architecture(arch: dict, directed: dict | None = None, *, covered: set[str] = frozenset(),
                      never: list[str] = (), limit: int = 24) -> list[Scene]:
    """Scenes from what the architecture already pictures. Set pieces the real-picture search left uncovered
    (`covered` holds the need ids it filled, e.g. SP-SP2) come first, then the metaphor images (the film's own
    visual family), the gags, the sequences' scenes and the ending image."""
    arch = arch.get("architecture", arch)
    names = real_names(arch, directed)
    era = story_period(arch)
    out: list[Scene] = []
    taken: set[str] = set()

    def push(raw: str, source: str, paras: list[str], why: str = "") -> None:
        s = generic(raw, names, era=era)
        if not usable(s, list(never)) or any(_same(s, o.scene) for o in out):
            return
        out.append(Scene(id=slug(s, taken), scene=s, paras=paras, source=source, why=generic(why, names)))

    pieces = sorted(arch.get("set_pieces", []), key=lambda sp: f"SP-{sp.get('id', '')}".upper() in covered)
    for sp in pieces:
        where = "" if NOWHERE.match(str(sp.get("where", "")).strip()) else str(sp.get("where", ""))
        raw = f"{sp.get('visual') or sp.get('object', '')}, at {where}" if where else str(sp.get("visual", ""))
        push(_first_clause(raw), "set_piece", _paras_of_facts(directed, sp.get("facts") or []),
             f"{sp.get('object', '')}; {sp.get('turn', '')}")
    vis = arch.get("visual") or {}
    for m in vis.get("metaphors") or []:
        push(str(m.get("image", "")), "metaphor", [], f"{m.get('idea', '')} ({vis.get('metaphor_family', '')})")
    for g in vis.get("gags") or []:
        m = re.search(r"Picture:\s*(.+)$", str(g))
        if m:
            push(m.group(1), "gag", [], str(g).split("Picture:")[0].replace("Narration:", ""))
    for q in arch.get("sequences", []):
        paras = _paras_of_sequence(directed, q.get("id", ""))
        for sc in q.get("scenes") or []:
            where = "" if NOWHERE.match(str(sc.get("where", "")).strip()) else str(sc.get("where", ""))
            push(f"{sc.get('action', '')}, at {where}" if where else str(sc.get("action", "")), "sequence", paras,
                 str(q.get("turn", "")))
    if arch.get("ending_image"):
        push(_first_clause(str(arch["ending_image"])), "ending", [], "the ending image")
    return out[:limit]


def _first_clause(text: str) -> str:
    """'Tanks linked by pipes; a Friday calendar page; ...' -> the first two pictured things."""
    parts = [p.strip() for p in re.split(r";|\.\s", text) if p.strip()]
    return "; ".join(parts[:2])


def _same(a: str, b: str) -> bool:
    wa, wb = set(re.findall(r"[a-z]{4,}", a.lower())), set(re.findall(r"[a-z]{4,}", b.lower()))
    return bool(wa) and len(wa & wb) / len(wa | wb) > 0.6


# ---------------------------------------------------------------- the model writer (paid path only)

class PlateScenes(BaseModel):
    scenes: list[Scene]


SYSTEM = """You are the art director of a finance documentary channel whose house style is flat vector editorial
illustration. Real archive photos are scarce for this film, so you design illustration plates for the stretches
of narration that no real picture covers. Each plate is one scene a painter could draw from one sentence."""

PROMPT = """Write {n} illustration scenes for this film, spread across it: about one per {every} seconds of narration,
each for one stretch of paragraphs that has no real picture.

Rules for every scene (they are checked; a scene that breaks one is dropped):
- Generic and illustrative: no real person, company, brand, logo, building or event may be recognisable. Never a
  name. People are anonymous figures: hands, silhouettes, a clerk seen from behind, a man in a suit at a desk.
- No words, letters, numbers, headlines or legible documents in the picture: a document is "a stamped form", not
  its text.
- Concrete and period-true ({period}): the places, objects and gestures of the story (tanks, pipes, ledgers,
  receipts, telephones, trading floors), or the film's metaphor family when a stretch is abstract: {family}.
- Nothing violent or macabre: no ropes, nooses, weapons, blood or bodies (a hoist or a rescue reads as a hanging).
- One clear focal subject; under 30 words; no camera jargon.
- `paras`: the paragraph ids the scene is for; `why`: the narration idea it carries, in a few plain words (no names).
- `id`: a short snake_case slug of the scene.

Paragraphs with a real picture already (skip them): {covered}

The narration, paragraph by paragraph (seconds in brackets):
{paras}"""


def paragraphs(directed: dict) -> list[tuple[str, float, float, str]]:
    """(paragraph id, start s, end s, text) from a v4 directed script."""
    out: dict[str, list] = {}
    for s in directed.get("sentences", []):
        b = s.get("beat") or str(s.get("id", "")).split(".")[0]
        row = out.setdefault(b, [b, float(s.get("t_start") or 0), float(s.get("t_end") or 0), []])
        row[2] = max(row[2], float(s.get("t_end") or 0))
        row[3].append(str(s.get("vo") or ""))
    return [(b, a, e, " ".join(t)) for b, a, e, t in out.values()]


def from_llm(llm, arch: dict, directed: dict, *, n: int, covered_paras: set[str], never: list[str] = (),
             cache_dir: Path | None = None, video_id: str | None = None, before_call=None) -> list[Scene]:
    """One model call; the answer is cached by prompt in `cache_dir`, so a rerun never pays twice."""
    arch = arch.get("architecture", arch)
    paras = paragraphs(directed)
    dur = max((e for _, _, e, _ in paras), default=600.0)
    vis = arch.get("visual") or {}
    family = vis.get("metaphor_family") or directed.get("metaphor_family") or "-"
    prompt = PROMPT.format(n=n, every=int(dur / max(1, n)), period=story_period(arch) or "the story's period",
                           family=family, covered=", ".join(sorted(covered_paras)) or "none",
                           paras="\n".join(f"{b} [{a:.0f}-{e:.0f}] {t}" for b, a, e, t in paras))
    hit = None
    if cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        hit = cache_dir / f"scenes_{hashlib.sha256((SYSTEM + prompt).encode()).hexdigest()[:16]}.json"
    if hit is not None and hit.exists():
        res = PlateScenes.model_validate_json(hit.read_text())
    else:
        if before_call is not None:  # the budget check, only for a call that will be paid for
            before_call()
        res = llm.structured(system=SYSTEM, prompt=prompt, schema=PlateScenes, agent="plates.scenes",
                             video_id=video_id, model=LABEL_MODEL)
        if hit is not None:
            hit.write_text(res.model_dump_json(indent=1))
    names = real_names(arch, directed)
    era = story_period(arch)
    known = {b for b, *_ in paras}
    out, taken = [], set()
    for s in res.scenes:
        text = generic(s.scene, names, era=era)
        if not usable(text, list(never)) or any(_same(text, o.scene) for o in out):
            continue
        out.append(Scene(id=slug(s.id.replace("_", " ") or text, taken), scene=text,
                         paras=[p for p in s.paras if p in known], source="llm", why=generic(s.why, names)))
    return out


def spread(scenes: list[Scene], directed: dict | None, n: int) -> list[Scene]:
    """At most n scenes, spread across the film: round-robin over the sequences their paragraphs fall in, so no
    chapter takes the whole supply; scenes with no paragraph (metaphors) fill in last."""
    if len(scenes) <= n:
        return scenes
    seq_of = {}
    for s in (directed or {}).get("sentences", []):
        b = s.get("beat") or str(s.get("id", "")).split(".")[0]
        seq_of.setdefault(b, s.get("sequence") or "")
    groups: dict[str, list[Scene]] = {}
    for sc in scenes:
        key = Counter(seq_of.get(p, "") for p in sc.paras).most_common(1)[0][0] if sc.paras else "~"
        groups.setdefault(key, []).append(sc)
    order = sorted(groups)
    out: list[Scene] = []
    while len(out) < n and any(groups.values()):
        for k in order:
            if groups[k] and len(out) < n:
                out.append(groups[k].pop(0))
    return out
