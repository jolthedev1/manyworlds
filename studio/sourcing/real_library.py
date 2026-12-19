"""Real-image library for an episode: from a visual-needs brief to licensed, ranked, ledger-ready photos.

    needs (visuals.md table, or a needs YAML) -> plan (entities -> Commons categories, LoC queries)
    -> search (category browse, LoC) -> heuristic score -> confirm licence -> preview dedupe
    -> pick per need -> download -> manifest.json, credits_draft.txt, ledger_draft.json,
       real_sheet.jpg, notes.md (gaps)

The per-beat SourcingAgent (agent.py) fills one beat with the best full-frame shot. This stage works at
episode level for *real photos used as Stage objects* (portrait_frame, photo_prop, an occasional
full-bleed backdrop): it builds a small, strong, licence-checked set per visual need, and lists what
real photos can't supply so plates can be planned. It encodes judgement calls from a hand pull
(ep02, AAirpass): curated categories beat keyword search; era is read from the date and the
filename; accidents, memorials, scrapping, logos and duplicate Flickr re-uploads are dropped; one
picture per photographer per need; small files only ever serve as portraits.

Rights: the licence gate is code, not a model. Commons files must pass confirm_license() (metadata
cross-checked against the file page's templates); LoC items carry the Library's "no known
restrictions" advisory (a lead a person double-checks). Anything else never reaches the manifest.

CLI: python -m studio.sourcing.real_library --visuals path/visuals.md [--needs extra.yaml] --out data/epNN_real
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from ..schemas.ledger import LedgerEntry, LicenseType
from . import era as ERA
from .http import HttpError
from .models import LicenseStatus, MediaKind, SourceCandidate

USES = ("portrait", "prop", "backdrop", "texture")  # texture: period/place B-roll, captioned generically (texture.py)
SUBJECTS = ("terminal", "concourse", "check-in", "ticket counter", "skyline", "courthouse", "courtroom", "lounge",
            "cabin", "first class", "boarding pass", "ticket", "headquarters", "advertisement", "poster", "brochure")
MIN_LONG_SIDE = {"backdrop": 1600, "prop": 900, "portrait": 300, "texture": 900}
LICENCE_BONUS = {LicenseType.public_domain: 0.06, LicenseType.cc0: 0.06, LicenseType.cc_by: 0.04,
                 LicenseType.cc_by_sa: 0.0}

# What a person rejected by eye in the ep02 pull, as rules. Matched on title + category/query.
REJECT = re.compile(
    r"\b(scrap(ped|ping)?|broken up|being broken|crash(es|ed)?|accident|incident|wreck|memorial|tribute|"
    r"flight (11|77|93|175|191|587|1420)|9/11|september 11|hijack|funeral|grave(yard|s)?|boneyard|"
    r"logo|icon|seal of|coat of arms|map|diagram|chart|graph|screenshot|svg|christmas|livery drawing|"
    r"model|miniature|toy|die-?cast|seatback|meal|snack|pizza|wine|lavatory|toilet|"
    r"(under )?construction|demolition|renovation|expansion works?|protest(ers?|s)?|demonstration|"
    r"arrangement|comparison)\b", re.I)
REJECT_CATEGORY = re.compile(r"\b(flight \d+|accidents?|incidents?|crash|memorial|logos?|people|crews|births|deaths|burials|"
                             r"centers?|arena|in-flight meals|covid|hotels?|inns?|railway|stations?|car parks?|parking)\b", re.I)
PERSONISH = re.compile(r"\b(portrait|headshot|with [A-Z][a-z]+ [A-Z][a-z]+|family|wedding|selfie)\b"
                       r"|^(File:)?[A-Z][a-z]+(, [A-Z][a-z]+)+,? and [A-Z][a-z]+")  # "Dowell, Hjalmarsson, and Bolland"
INTERIOR = re.compile(r"\b(interior|inside|courtroom|lobby|corridor|hallway|cabin|lounge|concourse|hall)s?\b", re.I)
EXTERIOR = re.compile(r"\b(exterior|outside|facade|façade|plaza|skyline|aerial|street view)s?\b", re.I)
COPY_SUFFIX = re.compile(r"\s*\((\d{1,2})\)(?=\.\w+$)|\s*\(\d{1,2}\)\s*$")
FLICKR_ID = re.compile(r"\((\d{8,11})\)")
TYPE_TOKEN = re.compile(r"\b(?:[A-Z]{1,3}-\d{1,3}[A-Z]?|7[0-8]7(?:-\d{3})?|A3\d\d)\b")
YEAR = re.compile(r"(?<!\d)(18[4-9]\d|19\d\d|20[0-3]\d)(?!\d)")
DOC_WORDS = re.compile(r"\b(pdf|page|press release|terms|8-k|h\.15|fred|data|opinion|filing|table|document)\b", re.I)
SKIP_CELL = re.compile(r"^\s*(—|–|-|none|n/a)(?!\w)", re.I)
NOISE = re.compile(r"\b(commons|search|cc|by-sa|sa|pd|cc0|loc|gsa|public domain|licen[cs]ed?|optional|check|"
                   r"same|only|ideally|stage|component)\b", re.I)


# ------------------------------------------------------------------ needs

@dataclass
class Need:
    id: str
    brief: str
    use: str = "prop"
    beats: list[str] = field(default_factory=list)
    entities: list[str] = field(default_factory=list)
    era: tuple[int, int] | None = None
    categories: list[str] = field(default_factory=list)  # explicit Commons categories (skip discovery)
    loc_queries: list[str] = field(default_factory=list)
    person: str | None = None
    max_items: int = 2
    optional: bool = False
    pins: list[str] = field(default_factory=list)  # hand-picked provider keys (wikimedia:File:..., loc:id)
    era_slack: int = 5  # years either side of `era` still accepted (0 when a livery or redesign dates the look)
    # years BEFORE `era` still accepted, when wider than era_slack: an older picture is honest period texture when its
    # real year is shown (a 1949 trading pit under a 1963 story); a later one risks what did not exist yet
    era_back: int | None = None
    # a set piece's own words beyond its place ("tank farm", "warehouse receipts"): a picture must carry one, so a
    # 1965 "Bicycle craze, New York" never stands for "New York, after Haupt's collapse: the fund arrangement"
    scene_terms: list[str] = field(default_factory=list)
    loc_dates: bool = False  # ask LoC for the accepted years only (always for texture; story-derived needs set it)
    # texture needs (use "texture", see texture.py): the generic caption the picture is shown under, and the subject
    # words a candidate must carry (title, categories or description) when the need names no entity
    label: str = ""
    terms: list[str] = field(default_factory=list)
    region: str = ""  # texture: the story's country ("United States"); a picture naming another country is refused

    @property
    def min_px(self) -> int:
        return MIN_LONG_SIDE.get(self.use, 1000)


def era_of(text: str) -> tuple[int, int] | None:
    """'1985–2000' -> (1985, 2000); 'late 1980s' -> (1985, 1989); '1980s' -> (1980, 1989); '1981' -> (1981, 1981)."""
    m = re.search(r"(19\d\d|20\d\d)\s*[–\-to]+\s*(19\d\d|20\d\d)", text)
    if m:
        return int(m.group(1)), int(m.group(2))
    m = re.search(r"\b(early|mid|late)?[- ]?(19\d0|20\d0)s\b", text, re.I)
    if m:
        d = int(m.group(2))
        part = (m.group(1) or "").lower()
        return {"early": (d, d + 4), "mid": (d + 3, d + 7), "late": (d + 5, d + 9)}.get(part, (d, d + 9))
    m = YEAR.search(text)
    return (int(m.group(1)), int(m.group(1))) if m else None


def entities_of(text: str) -> list[str]:
    """Proper-noun phrases worth a category lookup: quoted phrases, capitalised runs, type codes (MD-80, 767).
    Licence and workflow words ("Commons", "CC BY-SA", "Optional") are dropped, as are leading articles and
    any phrase contained in a longer one ("American" inside "American Airlines")."""
    text = re.sub(r"\([^)]*\b(cc|commons|e\.g\.)[^)]*\)", " ", text, flags=re.I)  # sourcing asides
    out: list[str] = re.findall(r'"([^"]{3,60})"', text)
    word = r"(?:(?:[A-Z]\.){1,3}|[A-Z][\w'\-]*)"  # "U.S.", "C.R.", "L." initials, or a capitalised word
    for m in re.finditer(rf"{word}(?:\s+(?:{word}|of|de|\d{{1,2}}\b))*", text):
        phrase = re.sub(r"^(an?|the|ideally)\s+", "", m.group(0).strip(" .,"), flags=re.I)
        phrase = re.sub(r"\s+(of|de)$", "", phrase)
        if len(phrase) > 2 and not NOISE.search(phrase):
            out.append(phrase)
    out += TYPE_TOKEN.findall(text)
    res: list[str] = []
    for e in out:
        if e.lower() not in {r.lower() for r in res} and (not e.isdigit() or TYPE_TOKEN.fullmatch(e)):
            res.append(e)
    return [e for e in res if not any(e != o and re.search(rf"\b{re.escape(e)}\b", o) for o in res)]


def use_of(component: str) -> str:
    c = component.lower()
    if "portrait_frame" in c:
        return "portrait"
    if "full-bleed" in c or "full bleed" in c or "backdrop" in c:
        return "backdrop"
    return "prop"


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def parse_visuals(md: str) -> tuple[list[Need], list[dict]]:
    """Needs from a visuals.md per-beat table (columns: Beat | ... | Stage component | Real photo | Plate ...).
    Returns (photo needs, other rows): documents and plates go to the second list for the gap notes.
    Rows whose photo cell says 'Same as Pnn' fold into that beat's need."""
    lines = md.splitlines()
    head = next((i for i, l in enumerate(lines) if l.startswith("|") and "real photo" in l.lower()), None)
    if head is None:
        return [], []
    cols = [c.lower() for c in _cells(lines[head])]
    ix = {k: next((i for i, c in enumerate(cols) if k in c), None) for k in ("beat", "component", "real photo", "plate")}
    needs: dict[str, Need] = {}
    other: list[dict] = []
    for line in lines[head + 2:]:
        if not line.startswith("|"):
            break
        cells = _cells(line)
        get = lambda k: cells[ix[k]] if ix[k] is not None and ix[k] < len(cells) else ""  # noqa: E731
        beat, comp, photo, plate = get("beat"), get("component"), get("real photo"), get("plate")
        if plate and not SKIP_CELL.match(plate):
            other.append({"beat": beat, "kind": "plate", "brief": plate})
        if not photo or SKIP_CELL.match(photo):
            continue
        same = re.match(r"same as (P\d+)", photo, re.I)
        if same and same.group(1) in needs:
            needs[same.group(1)].beats.append(beat)
            continue
        # a cell may hold a photo brief and a document brief ("... exterior. Opinion PDF page ...")
        sentences = re.split(r"(?<=[.)])\s+(?=[A-Z])", photo)
        photo_part = " ".join(s for s in sentences if not DOC_WORDS.search(s) or re.search(r"photo|portrait|exterior|interior|aircraft|terminal|skyline", s, re.I))
        doc_part = " ".join(s for s in sentences if s not in photo_part)
        if doc_part.strip():
            other.append({"beat": beat, "kind": "document", "brief": doc_part.strip()})
        if not photo_part.strip() or (DOC_WORDS.search(photo_part) and not re.search(
                r"photo|portrait|exterior|interior|aircraft|terminal|skyline|concourse", photo_part, re.I)):
            continue
        use = use_of(comp)
        if re.search(r"portrait", photo_part, re.I):
            use = "portrait"
        person = None
        if use == "portrait":
            m = re.search(r"([A-Z][a-z]+(?:\s+[A-Z]\.)?\s+[A-Z][a-z]+)\s+portrait", photo_part)
            person = m.group(1) if m else None
        needs[beat] = Need(id=beat, brief=photo_part.strip(), use=use, beats=[beat], entities=entities_of(photo_part),
                           era=era_of(photo_part), person=person, optional=bool(re.search(r"^optional|only\*{0,2} if|unlikely", photo_part, re.I)),
                           max_items=1 if use == "portrait" else 2)
    return list(needs.values()), other


def load_needs(path: Path, base: list[Need] | None = None) -> list[Need]:
    """Needs from YAML/JSON: a list of {id, brief, use, entities, era: [a, b], categories, loc_queries, person,
    max_items, optional, pins}. An entry whose id names a need in `base` (e.g. parsed from visuals.md) only
    updates that need (pins, max_items, era...). Returns base plus the new needs."""
    text = path.read_text()
    if path.suffix in (".yaml", ".yml"):
        import yaml
        rows = yaml.safe_load(text) or []
    else:
        rows = json.loads(text)
    out = list(base or [])
    by_id = {n.id: n for n in out}
    for r in rows:
        r = dict(r)
        if r.get("era"):
            r["era"] = tuple(r["era"])
        if r["id"] in by_id:
            for k, v in r.items():
                setattr(by_id[r["id"]], k, v)
            continue
        r.setdefault("beats", [r["id"]])
        if "entities" not in r:
            r["entities"] = entities_of(r.get("brief", ""))
        out.append(Need(**r))
    return out


# ------------------------------------------------------------------ scoring

# Dating lives in era.py (shared with the placed-asset QC check, editorial/era_qc.py).
category_year = ERA.category_year


def year_of(c: SourceCandidate) -> int | None:
    """Capture year (era.capture_year): the date field, else the title, else the description's dating words, else a
    dated category; a dated category beats an upload's, a scan's or an Exif date on a copy when it is earlier."""
    return ERA.capture_year(c)


def stem(c: SourceCandidate) -> str:
    """Duplicate key: Flickr re-uploads share the photo id; '(2)', '(3)' copies share the rest of the name."""
    m = FLICKR_ID.search(c.provider_id)
    if m:
        return "flickr:" + m.group(1)
    name = COPY_SUFFIX.sub("", c.provider_id.removeprefix("File:"))
    return re.sub(r"\W+", " ", name.lower()).strip()


def _tokens(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)?", s.lower()) if len(w) > 1}


def _all_tokens(s: str) -> list[str]:
    return re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)?", s.lower())


# capitalised words that may follow a place name without making it a different entity ("London Heathrow Airport")
PLACE_NOUNS = {"airport", "international", "terminal", "terminals", "building", "buildings", "courthouse",
               "airlines", "airways", "skyline", "skylines", "downtown", "city", "county", "center", "centre",
               "district", "headquarters", "campus", "museum", "station", "street", "avenue", "square"}


def entity_match(entity: str, name: str) -> float:
    """1.0 when `name` carries the entity as a phrase (plural allowed) not extended by another capitalised
    word; 0.0 for such a namesake; for a name with a number, 0.8 x the share of its words present."""
    m = re.search(rf"(?<![\w'])({re.escape(entity)})(?:e?s)?(?![\w'])", name, re.I)
    if m:
        before = name[:m.start()].split()
        after = name[m.end():].split()
        if TYPE_TOKEN.fullmatch(entity):  # "McDonnell Douglas MD-80", "Boeing 767": the maker is no namesake
            return 1.0
        if (before and before[-1][:1].isupper() and before[-1].lower() not in {"of", "the"}) or \
                (after and after[0][:1].isupper() and after[0].lower().strip(",") not in PLACE_NOUNS):
            return 0.0
        return 1.0
    words = _all_tokens(entity)
    if len(words) >= 2 and any(w.isdigit() for w in words):
        have = {_singular(w) for w in _all_tokens(name)}
        return 0.8 * sum(_singular(w) in have for w in words) / len(words)
    return 0.0


def _singular(w: str) -> str:
    if w.endswith(("sses", "shes", "ches", "xes")):
        return w[:-2]
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    return w[:-1] if w.endswith("s") and not w.endswith("ss") and len(w) > 3 else w


UNTITLED = re.compile(r"^\[?\s*untitled photo,? possibly related to:?\s*", re.I)


# the clause after these words is what the picture also shows, not what it is of
SUBORDINATE = re.compile(r"\s(?:with|behind|showing|beside|near|in front of|across from|opposite)\s", re.I)
WIDE_VIEW = re.compile(r"\b(streets?|crowds?|skylines?|aerial views?|cityscapes?|street scenes?)\b", re.I)


def title_key(c: SourceCandidate) -> str:
    """A shoot's frames share a title (LoC files the alternates as "Untitled photo, possibly related to: <title>")."""
    t = UNTITLED.sub("", c.title.removeprefix("File:").lower())
    return re.sub(r"[^a-z0-9]+", " ", t).strip()[:40]


def relevance(c: SourceCandidate, need: Need) -> float:
    """Share of the need's entity tokens found in the title, categories or the category it came from (a LoC keyword
    search is our own words, not the record's; its description counts at 0.6). A texture need with subject terms
    scores 1.0 when the title names the subject, 0.6 when only a heading does ("Microfilm Reading Room" filed under
    newspapers), 0.3 otherwise: ties between a newsstand and a shop window are broken by what the picture is OF."""
    if need.use == "texture" and need.terms and not need.entities:
        head = " ".join([c.title, c.provider_id.removeprefix("File:")])
        filed = " ".join(c.tags + ([c.query] if c.query.startswith("Category:") else []))
        if any(_has_term(head, t) for t in need.terms):
            main = SUBORDINATE.split(UNTITLED.sub("", head), maxsplit=1)[0]
            r = 1.0 if any(_has_term(main, t) for t in need.terms) else 0.7  # "window display ... with man reading
            if UNTITLED.match(c.title):                                     #  newspaper behind glass": not OF it
                r -= 0.1  # the alternate frames after the one LoC captioned
            if WIDE_VIEW.search(" | ".join(c.tags)) and not any(WIDE_VIEW.search(t) for t in need.terms):
                r -= 0.15  # a street, crowd or skyline with the subject somewhere in it
            return r
        return 0.6 if any(_has_term(filed, t) for t in need.terms) else 0.3
    want = set().union(*(_tokens(e) for e in need.entities)) if need.entities else _tokens(need.brief)
    want |= set().union(*(_tokens(w) for w in SUBJECTS + ("interior", "exterior") if w in need.brief.lower()))
    want -= {"the", "of", "and", "or", "in", "us", "u.s"}
    if not want:
        return 0.5
    query = c.query if c.provider != "loc" else ""
    have = {_singular(w) for w in _tokens(" ".join([c.title, c.provider_id, query, " ".join(c.tags)]))}
    told = {_singular(w) for w in _tokens(c.description[:400])} - have if c.provider == "loc" else set()
    want = {_singular(w) for w in want}
    return min(1.0, (len(want & have) + 0.6 * len(want & told)) / max(1, min(len(want), 4)))


def reject_reason(c: SourceCandidate, need: Need) -> str | None:
    if c.license_type is None or c.license_status == LicenseStatus.unconfirmed:
        return "licence not PD/CC0/CC BY/CC BY-SA"
    text = " ".join([c.title, c.provider_id])
    m = REJECT.search(text)
    if m and not re.search(re.escape(m.group(0).split()[-1].lower()), need.brief.lower()):
        return f"subject: {m.group(0).lower()}"
    if c.provider == "wikimedia" and (c.extra or {}).get("mime") not in ("image/jpeg", "image/png", "image/webp"):
        return "not a photo file"
    long_side = max(c.width or 0, c.height or 0)
    if long_side and long_side < need.min_px:
        return f"too small ({long_side}px < {need.min_px})"
    if need.use != "portrait" and PERSONISH.search(text):
        return "people photo for a non-person need"
    if need.use == "backdrop" and c.width and c.height and c.width / c.height < 1.3:
        return "not landscape (backdrop)"
    if c.width and c.height and c.width / c.height > 3.2 and need.use != "backdrop":
        return "panorama strip"
    if need.person and not all(t in _tokens(text + " " + c.query) for t in _tokens(need.person.split()[-1])):
        return "does not name the person"
    y = year_of(c)
    why = ERA.era_reason(c, need.era, need.era_slack, need.era_back, year=y)
    if why:
        return why
    if need.use != "texture" and c.provider == "loc" and NOT_A_PHOTO.search(" ".join(c.tags)) \
            and not re.search(r"poster|advertis|brochure|drawing|illustration|painting|cartoon", need.brief, re.I):
        return "not a photograph"  # LoC's own heading ("travel posters", "lithographs"): a 1960 airline poster
    if need.scene_terms:
        said = {_singular(w) for w in _all_tokens(" ".join([c.title, " ".join(c.tags), c.description[:400]]))}
        if not any({_singular(w) for w in _all_tokens(t)} <= said for t in need.scene_terms):
            return "not the scene (only its place)"
    if need.use == "texture":
        why = texture_reason(c, need, y)
        if why or not need.entities:
            return why  # a subject texture names nobody: the name rules below are for named needs
    # a Commons category it was browsed from is a heading it is filed under; a LoC keyword search is only our words
    # (the dated search for "Stock Exchange" returns a 1955 Wyoming dude ranch whose record never says it)
    seen = " ".join([c.title, c.description[:400], " ".join(c.tags), c.query if c.provider != "loc" else ""])
    names = [e for e in need.entities if not TYPE_TOKEN.fullmatch(e) and e.lower() not in SUBJECTS]
    has_types = any(TYPE_TOKEN.fullmatch(e) for e in need.entities)  # then the type + organisation checks apply
    if names and not has_types and not any(re.search(rf"\b{re.escape(w)}", seen, re.I) for e in names
                                           for w in re.findall(r"[\w'&.-]+", e)
                         if len(w) > 3 and w.lower() not in {"airlines", "airport", "international", "courthouse"}):
        return "names none of the need's entities"
    subjects = [w for w in SUBJECTS if re.search(rf"\b{re.escape(w)}", need.brief, re.I)]
    seen_l = {_singular(w) for w in _all_tokens(seen)}
    primary = next((e for e in need.entities if not TYPE_TOKEN.fullmatch(e) and e.lower() not in SUBJECTS), None)
    named = bool(primary and entity_match(primary, c.title.removeprefix("File:")) >= 1.0)
    if subjects and not named and not any({_singular(x) for x in _all_tokens(w)} <= seen_l for w in subjects):
        return f"does not show the subject ({', '.join(subjects)})"
    types = [e for e in need.entities if TYPE_TOKEN.fullmatch(e)]
    if types and not any(re.search(rf"(?<![\d])({re.escape(t)}|{re.escape(t.replace('-', ''))})(?![\d])", seen, re.I)
                         for t in types):
        return "not one of the named types"  # the brief names aircraft types: the file must show one
    org = next((e for e in need.entities if re.search(r"airlines?|airways|corporation|bank|inc\b", e, re.I)), None)
    initials = "".join(w[0] for w in org.split() if w[:1].isupper()) if org else ""
    if org and types and not (re.search(re.escape(org.split()[0]), seen, re.I)
                              or (len(initials) >= 2 and re.search(rf"\b{initials}L?\b", seen))):
        return "does not name the organisation"
    for e in need.entities:  # "the seat of Mr. Dallas": a person named like the place
        if not TYPE_TOKEN.fullmatch(e) and re.search(
                rf"\b(Mr|Mrs|Ms|Miss|Dr|Sir|Lord|Lady|Saint|St|Gen|Col|Capt)\.?\s+{re.escape(e)}\b", c.title):
            return f"namesake of {e}"
    for e in need.entities:  # "Herbert von Dirksen" for a need about Everett McKinley Dirksen's courthouse
        given = r"([A-Z][a-z]+)\s+(?:(?:[A-Z][a-z]*\.?|von|van|de|del|da|der)\s+)*"
        if " " in e or TYPE_TOKEN.fullmatch(e) or not re.search(given + re.escape(e) + r"\b", need.brief):
            continue  # only surnames: the brief itself gives the entity a first name
        for m in re.finditer(given + re.escape(e) + r"\b", c.title):
            names = [w.strip(".") for w in m.group(0).split()[:-1] if w[:1].isupper() and len(w.strip(".")) > 1]
            if names and not any(re.search(rf"\b{re.escape(w)}\b", need.brief, re.I) for w in names):
                return f"namesake of {e} ({' '.join(names)})"
    brief_in, brief_out = re.search(r"\binterior\b", need.brief, re.I), re.search(r"\bexterior\b", need.brief, re.I)
    if brief_out and not brief_in and INTERIOR.search(seen) and not EXTERIOR.search(seen):
        return "interior view for an exterior need"
    if brief_in and not brief_out and EXTERIOR.search(seen) and not INTERIOR.search(seen):
        return "exterior view for an interior need"
    return None


# A texture picture is shown under a generic caption ("Oil storage tanks"), so it must not be about someone or be a
# document: a stranger's face would read as one of the story's people, another firm's receipt as the story's evidence.
NAMED_PERSON = re.compile(
    r"\b(?:Mr|Mrs|Ms|Miss|Dr|Sen|Senator|Gov|Governor|President|Mayor|Judge|Rep|Congressman|Secretary|Chairman|"
    r"Gen|General|Col|Capt|Rev|Sir|Lady|Lord|Prince|Princess|Queen|King)\.?\s+[A-Z]"
    r"|\b[A-Z][a-z]+ [A-Z]\. [A-Z][a-z]+"  # "Robert W. Haack"
    r"|^\[?[A-Z][a-z]+ [A-Z][a-z]+(?:,| and | with | at | speaks| speaking| shaking| greets| greeting| poses)")
TEXTURE_DOC = re.compile(r"\b(certificate|receipt|letter|document|front page|page \d|headline|advertisement|ad\b|"
                         r"poster|brochure|cover|label|banknote|bill of|check|cheque|stamp|postcard|catalog(?:ue)?)s?\b",
                         re.I)
# Not a photograph (LoC subject headings and Commons categories say so): a drawing or a toy under a period caption
# would pass for the real thing.
NOT_A_PHOTO = re.compile(r"\b(drawings?|sketch(es)?|cartoons?|caricatures?|comics?|illustrations?|lithographs?|"
                         r"engravings?|etchings?|woodcuts?|paintings?|watercolou?rs?|postcards?|posters?|renderings?|"
                         r"lego|toys?|models?|miniatures?|dioramas?|clip ?art|encyclop(a)?edias?|lexikon|"
                         r"motion picture production|film stills?)\b", re.I)
# A Library of Congress subject heading for a person ("hanes, arthur j.", "remick, lee"): the picture is about them.
PERSON_HEADING = re.compile(r"^[a-z][a-z'-]+, [a-z][a-z'-]+(?: [a-z]\.)*\)?$")
COUNTRIES = ("United States|Canada|Mexico|Brazil|Argentina|Chile|Peru|Colombia|Venezuela|Cuba|United Kingdom|England|"
             "Scotland|Wales|Ireland|France|Germany|Deutschland|Italy|Spain|Portugal|Netherlands|Belgium|Switzerland|"
             "Austria|Sweden|Norway|Denmark|Finland|Poland|Czech|Hungary|Romania|Greece|Turkey|Russia|Ukraine|Israel|"
             "Egypt|Iran|Iraq|Saudi Arabia|India|Pakistan|Bangladesh|Sikkim|Nepal|China|Hong Kong|Taiwan|Japan|Korea|"
             "Vietnam|Thailand|Malaysia|Singapore|Indonesia|Philippines|Australia|New Zealand|South Africa|Nigeria|"
             "Kenya|Ethiopia|Morocco|Algeria")
COUNTRY = re.compile(rf"\b({COUNTRIES})\b", re.I)
PLACE_WORDS = PLACE_NOUNS | {"exchange", "bridge", "island", "river", "bay", "harbor", "harbour", "park", "board",
                             "trade", "market", "hall", "port", "point", "hill", "heights", "valley", "beach", "lake",
                             "jersey", "york", "farm", "farms", "works", "refinery", "company", "tanks", "oil"}


def _has_term(text: str, term: str) -> bool:
    """`term` (a phrase) in `text`, word by word, plurals folded: "storage tank" in "Storage tanks, Bayonne"."""
    have = [_singular(w) for w in _all_tokens(text)]
    want = [_singular(w) for w in _all_tokens(term)]
    n = len(want)
    return bool(n) and any(have[i:i + n] == want for i in range(len(have) - n + 1))


def texture_reason(c: SourceCandidate, need: Need, year: int | None) -> str | None:
    """Why a candidate cannot be texture for `need`, or None. Period texture must be dated (an undated file may be
    last year's); its subject must be named in the file's own words or a category it sits in (a Commons category
    browsed for it counts, a search query does not); no named person, no document."""
    if need.era and year is None:
        return "undated (period texture)"
    title = c.title.removeprefix("File:")
    m = NAMED_PERSON.search(title)
    words = m.group(0).strip("[").split() if m else []
    if m and not (len(words) >= 2 and words[1].strip(",.").lower() in PLACE_WORDS):  # "Wall Street, 1962" is a place
        return "names a person (texture)"
    if c.provider == "loc" and any(PERSON_HEADING.match(t.strip().lower()) for t in c.tags):
        return "names a person (texture)"
    if TEXTURE_DOC.search(title) and not any(TEXTURE_DOC.search(t) for t in need.terms):
        return "a document (texture)"
    labels = " ".join([title] + c.tags + ([c.query] if c.query.startswith("Category:") else []))
    if NOT_A_PHOTO.search(labels):
        return "not a photograph (texture)"
    if need.region:
        other = {m.lower() for m in COUNTRY.findall(" ".join([title, c.description[:400]] + c.tags))} - {need.region.lower()}
        if other:
            return "another country (texture)"
    if need.terms:
        # the file's own name and the headings it is filed under; not a long description, which mentions every
        # building in a bird's-eye view ("a bank" found the New York Public Library)
        where = [title, " ".join(c.tags)]
        if c.provider == "wikimedia" and c.query.startswith("Category:"):
            where.append(c.query.removeprefix("Category:"))
        text = " ".join(where)
        if not any(_has_term(text, t) for t in need.terms):
            return "does not name the subject (texture)"
    return None


def score(c: SourceCandidate, need: Need) -> float:
    long_side = max(c.width or 0, c.height or 0)
    res = min(1.0, long_side / max(need.min_px * 2, 1)) if long_side else 0.3
    y = year_of(c)
    if need.era:
        era = 1.0 if y and need.era[0] <= y <= need.era[1] else (0.5 if y is None else 0.25)
    else:
        era = 0.6
    aspect = 1.0
    if c.width and c.height and need.use in ("backdrop", "prop"):
        r = c.width / c.height
        aspect = 1.0 if 1.3 <= r <= 2.0 else (0.75 if r >= 1.0 else 0.45)
    if need.use == "portrait" and c.width and c.height:
        aspect = 1.0 if c.height >= c.width * 0.9 else 0.6
    src = 0.1 if c.provider == "loc" and need.era and need.era[1] < 2000 else 0.0
    return round(0.35 * relevance(c, need) + 0.25 * era + 0.2 * res + 0.15 * aspect
                 + LICENCE_BONUS.get(c.license_type, 0) + src, 4)


# ------------------------------------------------------------------ the stage

@dataclass
class Pick:
    need: str
    beats: list[str]
    use: str
    score: float
    candidate: SourceCandidate
    why: str
    file: str | None = None
    size: tuple[int, int] | None = None
    label: str = ""  # texture: the generic caption
    terms: list[str] = field(default_factory=list)
    era: tuple[int, int] | None = None  # the need's era and the years it accepted (era.window): QC re-checks them
    era_window: tuple[int, int] | None = None


@dataclass
class StageReport:
    picks: list[Pick] = field(default_factory=list)
    gaps: list[dict] = field(default_factory=list)
    rejected: dict[str, int] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    considered: int = 0


class RealLibraryStage:
    """Callable stage. `sources` maps provider name -> adapter (wikimedia, loc). `vision`, if given, is
    called as vision(need, [(candidate, preview_path)]) -> {key: 0..1} and blended into the score."""

    def __init__(self, http, sources: dict, *, workdir: Path, per_category: int = 80, category_budget: int = 6,
                 confirm_top: int = 5, vision=None, sleep=time.sleep, log=print, download_gap: float = 4.0,
                 retry_wait: float = 620.0, need_seconds: float = 240.0, max_subcats: int = 8,
                 download_passes: int = 2):
        self.download_passes = download_passes
        self.download_gap, self.retry_wait = download_gap, retry_wait
        self.need_seconds, self.max_subcats = need_seconds, max_subcats
        self.http, self.sources, self.workdir = http, sources, Path(workdir)
        self.per_category, self.category_budget, self.confirm_top = per_category, category_budget, confirm_top
        if getattr(http, "mode", None) == "replay":  # a replayed cassette touches no host: no politeness gaps
            sleep = lambda s: None  # noqa: E731
        self.vision, self.sleep, self.log = vision, sleep, log
        self.workdir.mkdir(parents=True, exist_ok=True)
        (self.workdir / ".previews").mkdir(exist_ok=True)

    # ---- plan
    def plan(self, need: Need) -> dict:
        """Commons categories to browse and LoC queries to run, for one need."""
        wm = self.sources.get("wikimedia")
        cats = list(need.categories)
        if wm and not cats:
            phrases = self._phrases(need)
            found: list[str] = []
            for p in phrases[:4]:
                try:
                    found += wm.find_categories(self.http, p, limit=10)
                except HttpError as e:
                    self.log(f"  [{need.id}] category search failed: {e}")
            cats = self._rank_categories(found, need)[: self.category_budget]
        loc = list(need.loc_queries) or ([self._phrases(need)[0]] if self._phrases(need) else [])
        return {"categories": cats, "loc": loc[:2]}

    def _phrases(self, need: Need) -> list[str]:
        ents = [e for e in need.entities if not TYPE_TOKEN.fullmatch(e)]
        types = [e for e in need.entities if TYPE_TOKEN.fullmatch(e)]
        if need.person:
            return [need.person]
        org = next((e for e in ents if re.search(r"airlines?|corporation|bank|inc\b", e, re.I)), None)
        subj = next((w for w in SUBJECTS if w in need.brief.lower()), None)
        places = [e for e in ents if e != org]
        out = [f"{t} {org}" for t in types if org]
        out += [f"{e} {subj}" for e in places if subj and subj not in e.lower()] + places
        out += [f"{org} {subj}" if subj else org] if org else []
        return out or [need.brief[:60]]

    def _rank_categories(self, titles: list[str], need: Need) -> list[str]:
        """Order found categories by how well they name the need's entities, the brief's subject first.
        A multi-word name must appear as a phrase that no other capitalised word extends ("North American
        Airlines" and "American Eagle Airlines" are not "American Airlines"; "Josh Dallas" is not "Dallas");
        a name with a number may match word by word ("Terminal 3 (O'Hare International Airport)").
        Accident, logo, people (unless a person is wanted), venue and hotel categories are dropped."""
        subj = next((w for w in SUBJECTS if w in need.brief.lower()), None)
        ents = need.entities or [need.brief[:40]]
        scored: dict[str, tuple] = {}
        for t in titles:
            if REJECT_CATEGORY.search(t) and not (need.person and "people" not in t.lower()):
                continue
            name = t.split(":", 1)[-1]
            per = [entity_match(e, name) for e in ents]
            best, total = max(per), sum(per)
            has_subj = bool(subj and {_singular(w) for w in _all_tokens(subj)} <= {_singular(w) for w in _all_tokens(name)})
            if best < 0.5 or not (has_subj or total >= 1.0):
                continue
            extra = len(_all_tokens(name)) - sum(len(_all_tokens(e)) for e, sc in zip(ents, per) if sc >= 0.5)
            scored[t] = (has_subj, round(total, 2), -max(0, extra))
        return [t for t, _ in sorted(scored.items(), key=lambda kv: kv[1], reverse=True)]

    # ---- search
    def gather(self, need: Need, plan: dict, report: StageReport) -> list[SourceCandidate]:
        """Browse the planned categories (each, then up to `max_subcats` of its subcategories when it holds
        few files) and run the LoC queries, inside a per-need time budget: Commons throttles a busy egress
        to one answer a minute or slower, and one need must not stall the episode. Partial results stand."""
        out: list[SourceCandidate] = []
        wm, loc = self.sources.get("wikimedia"), self.sources.get("loc")
        t_end = time.monotonic() + self.need_seconds

        def spent(what: str) -> bool:
            if time.monotonic() < t_end:
                return False
            report.errors.append(f"{need.id}: {self.need_seconds:.0f}s budget spent before {what}")
            return True
        # a need with an era asks LoC for the years it accepts only (era.window): an undated keyword search for "oil
        # storage tanks" is all 1940, and one for "New York Stock Exchange" gave 1 picture of 25 inside 1953-1968
        # (1900s prints and 1978-1980 colour floors full of screens); with the dates, 19 of 19
        # (needs derived from a story and texture set loc_dates; hand-written briefs keep their recorded searches)
        kw = {"dates": "{}/{}".format(*ERA.window(need.era, need.era_slack, need.era_back))} \
            if need.era and (need.use == "texture" or need.loc_dates) else {}
        for q in plan["loc"]:  # LoC first: one cheap call, and it is not the throttled host
            if loc:
                try:
                    out += loc.search(self.http, q, MediaKind.photo, limit=25, **kw)
                except HttpError as e:
                    report.errors.append(f"{need.id}: loc '{q}': {e}")
        for cat in plan["categories"] if wm else []:
            if spent(cat):
                break
            try:
                old_first = bool(need.era and need.era[1] < datetime.now().year - 8)  # older uploads, older photos
                files = wm.browse_category(self.http, cat, MediaKind.photo, limit=self.per_category, depth=0,
                                           **({"oldest_first": True} if old_first else {}))
                out += files
                if len(files) >= self.per_category // 2:
                    continue
                subs = [x for x in wm.subcategories(self.http, cat) if not REJECT_CATEGORY.search(x)]
                for sub in subs[: self.max_subcats if need.use != "texture" else min(3, self.max_subcats)]:
                    if spent(sub):
                        break
                    out += wm.browse_category(self.http, sub, MediaKind.photo, limit=max(10, self.per_category // 4),
                                              depth=0, **({"oldest_first": True} if old_first else {}))
            except HttpError as e:
                report.errors.append(f"{need.id}: {cat}: {e}")
        return out

    # ---- choose
    def choose(self, need: Need, cands: list[SourceCandidate], report: StageReport, taken: set[str],
               pinned: bool = False) -> list[Pick]:
        ok: list[tuple[float, SourceCandidate]] = []
        seen: set[str] = set()
        for c in cands:
            k = stem(c)
            if k in seen or c.key in taken or k in taken:
                continue
            seen.add(k)
            why = reject_reason(c, need)
            if why and pinned and not why.startswith("licence"):
                why = None  # a person picked it: only the licence gate applies
            if why:
                bucket = why.split(" (")[0]
                report.rejected[bucket] = report.rejected.get(bucket, 0) + 1
                continue
            ok.append((score(c, need), c))
        ok.sort(key=lambda t: -t[0])
        report.considered += len(seen)
        shortlist = ok if pinned else ok[: max(self.confirm_top, need.max_items * 3)]
        if self.vision and shortlist:
            prev = [(c, self._preview(c)) for _, c in shortlist]
            try:
                v = self.vision(need, [(c, p) for c, p in prev if p])
                if need.use == "texture":  # shown under a generic caption: the judge's "not the subject" is final
                    drop = [c for _, c in shortlist if v.get(c.key, 0.5) < TEXTURE_VISION_FLOOR]
                    if drop:
                        report.rejected["vision: not the subject (texture)"] = \
                            report.rejected.get("vision: not the subject (texture)", 0) + len(drop)
                    shortlist = [(s, c) for s, c in shortlist if c not in drop]
                shortlist = sorted(((0.6 * s + 0.4 * v.get(c.key, 0.5), c) for s, c in shortlist), key=lambda t: -t[0])
            except Exception as e:  # noqa: BLE001 - vision is advisory
                report.errors.append(f"{need.id}: vision ranking skipped: {e}")
        self._batch_confirm([c for _, c in shortlist], report)
        picks: list[Pick] = []
        authors: set[str] = set()
        titles: set[str] = set()
        hashes = self._hashes = getattr(self, "_hashes", [])  # across needs: one photo, one place in the film
        for s, c in shortlist:
            if len(picks) >= need.max_items:
                break
            who = (c.creator or "").lower()
            if who and who in authors and c.provider == "wikimedia" and not pinned:
                continue  # one picture per photographer per need: variety
            if title_key(c) in titles and not pinned:
                continue  # one frame per shoot: six "Irwin Union Bank ... Interior" frames are one picture six times
            titles.add(title_key(c))
            confirmed = self._confirm(c, report)
            if confirmed is None:
                continue
            h = self._dhash(confirmed)
            if h and any(_hamming(h, o) <= 6 for o in hashes):
                report.rejected["near-duplicate"] = report.rejected.get("near-duplicate", 0) + 1
                continue
            hashes.append(h) if h else None
            authors.add(who)
            taken.update({c.key, stem(c)})
            picks.append(Pick(need=need.id, beats=need.beats, use=need.use, score=s, candidate=confirmed,
                              why=f"rel {relevance(c, need):.2f}, year {year_of(c) or '?'}, "
                                  f"{max(c.width or 0, c.height or 0)}px, {c.license_name}",
                              label=need.label, terms=list(need.terms), era=need.era,
                              era_window=ERA.window(need.era, need.era_slack, need.era_back) if need.era else None))
        return picks

    def _batch_confirm(self, cands: list[SourceCandidate], report: StageReport) -> None:
        """One request for a whole shortlist where the source can (Commons): results are kept for _confirm."""
        self._confirmed = getattr(self, "_confirmed", {})
        by: dict[str, list[SourceCandidate]] = {}
        for c in cands:
            if c.key not in self._confirmed:
                by.setdefault(c.provider, []).append(c)
        for prov, cs in by.items():
            src = self.sources.get(prov)
            if src is not None and hasattr(src, "confirm_many") and cs:
                try:
                    self._confirmed.update(src.confirm_many(self.http, cs))
                except HttpError as e:
                    report.errors.append(f"batch confirm ({prov}, {len(cs)} files): {e}")

    def _confirm(self, c: SourceCandidate, report: StageReport) -> SourceCandidate | None:
        src = self.sources.get(c.provider)
        try:
            done = getattr(self, "_confirmed", {}).get(c.key)
            c2 = done if done is not None else (src.confirm_license(self.http, c) if src else c)
        except HttpError as e:
            report.errors.append(f"confirm {c.key}: {e}")
            return None
        if c2.license_type is None or c2.license_status == LicenseStatus.unconfirmed:
            report.rejected["licence not confirmed on file page"] = report.rejected.get("licence not confirmed on file page", 0) + 1
            return None
        return c2

    def _preview(self, c: SourceCandidate) -> Path | None:
        if not c.preview_url:
            return None
        p = self.workdir / ".previews" / (hashlib.sha1(c.preview_url.encode()).hexdigest()[:16] + ".jpg")
        if not p.exists():
            try:
                p.write_bytes(self.http.get_bytes(c.preview_url, max_bytes=15_000_000))
            except HttpError:
                return None
        return p

    def _dhash(self, c: SourceCandidate) -> str | None:
        p = self._preview(c)
        if not p:
            return None
        try:
            im = Image.open(p).convert("L").resize((9, 8))
        except Exception:  # noqa: BLE001
            return None
        px = list(im.tobytes())
        bits = "".join("1" if px[r * 9 + i + 1] > px[r * 9 + i] else "0" for r in range(8) for i in range(8))
        return f"{int(bits, 2):016x}"

    # ---- fetch
    def download(self, pick: Pick, n: int) -> None:
        from .sources.wikimedia import bucket_url
        c = pick.candidate
        url, width = c.download_url, c.width
        if c.provider == "wikimedia":
            url, width = bucket_url(c.download_url, c.width, (c.extra or {}).get("mime"))
        data = self.http.get_bytes(url, max_bytes=80_000_000)
        im = Image.open(io.BytesIO(data))
        im = im.convert("RGB")
        if max(im.size) > 3200:
            im.thumbnail((3200, 3200))
        name = self._name(pick, n)
        im.save(self.workdir / name, quality=92)
        pick.file, pick.size = name, im.size

    def _name(self, pick: Pick, n: int) -> str:
        c = pick.candidate
        slug = re.sub(r"[^a-z0-9]+", "_", (c.title or c.provider_id).lower()).strip("_")[:48]
        # the key's hash keeps two items with one title apart (LoC has many "New York City Stock Exchange & Wall
        # Street"): a reused file must be this item's, or the credit names the wrong source
        return f"{n:02d}_{pick.need.lower()}_{slug}_{hashlib.sha1(c.key.encode()).hexdigest()[:6]}.jpg"

    def _have(self, pick: Pick, n: int) -> bool:
        """A file from an earlier run of the same pick (any number prefix) is renamed into place, not refetched."""
        want = self._name(pick, n)
        tail = "*_" + want.split("_", 1)[1]
        # an earlier run's copy, even one it set aside as stale: Commons answers refetches with a 600 s penalty
        old = list(self.workdir.glob(tail)) + list((self.workdir / ".stale").glob(tail))
        if not old:
            return False
        if old[0].name != want:
            old[0].rename(self.workdir / want)
        with Image.open(self.workdir / want) as im:
            pick.file, pick.size = want, im.size
        return True

    def fetch_all(self, picks: list[Pick], report: StageReport, passes: int | None = None) -> None:
        """Download picks one at a time, spaced. upload.wikimedia.org answers a busy shared egress with a
        robot-policy 429 and a 600-second penalty, thumbnails included: the failed ones get one more pass
        after the penalty has run out, instead of failing the episode."""
        todo = list(enumerate(picks, 1))
        passes = passes or self.download_passes
        for attempt in range(passes):
            failed = []
            for n, p in todo:
                if self._have(p, n):
                    continue
                try:
                    self.download(p, n)
                    self.sleep(self.download_gap if p.candidate.provider == "wikimedia" else 0.5)
                except (HttpError, OSError) as e:
                    failed.append((n, p, e))
            if not failed or attempt == passes - 1 or not any("429" in str(e) or "wait" in str(e) for _, _, e in failed):
                report.errors += [f"download {p.candidate.key}: {e}" for _, p, e in failed]
                break
            self.log(f"  {len(failed)} downloads throttled; retrying after {self.retry_wait:.0f}s")
            self.sleep(self.retry_wait)
            todo = [(n, p) for n, p, _ in failed]
        self.upgrade(picks, report)

    def upgrade(self, picks: list[Pick], report: StageReport) -> None:
        """Last, and only once per file: a Commons file the thumbnail tier shrank by more than a quarter (a
        917px boarding pass served at 500px) is fetched as the original. Originals can draw the 600 s
        robot-policy penalty, so this runs after every other download and stops at the first refusal; the
        thumbnail copy stays in place when it does."""
        for p in picks:
            c = p.candidate
            if c.provider != "wikimedia" or not p.file or not p.size or not c.width or not c.download_url:
                continue
            if p.size[0] >= 0.75 * c.width or c.width > 1920 or "/thumb/" in c.download_url:
                continue
            try:
                data = self.http.get_bytes(c.download_url, max_bytes=40_000_000)
                im = Image.open(io.BytesIO(data)).convert("RGB")
            except (HttpError, OSError) as e:
                report.errors.append(f"original of {c.key} refused, kept the {p.size[0]}px rendition: {e}")
                return
            im.save(self.workdir / p.file, quality=92)
            p.size = im.size
            self.sleep(self.download_gap)

    # ---- run
    def run(self, needs: list[Need], other: list[dict] | None = None, *, video_id: str = "", download: bool = True,
            use_pins: bool = True) -> StageReport:
        report = StageReport()
        taken: set[str] = set()
        for need in needs:
            self.log(f"[{need.id}] {need.use}: {need.brief[:80]}")
            pinned = bool(use_pins and need.pins)
            if pinned:
                cands = self._pinned(need, report)
            else:
                plan = self.plan(need)
                self.log(f"  plan: {plan}")
                cands = self.gather(need, plan, report)
            picks = self.choose(need, cands, report, taken, pinned=pinned)
            if not picks:
                report.gaps.append({"need": need.id, "beats": need.beats, "kind": "photo", "brief": need.brief,
                                    "why": "no licensed real photo passed the gate" + (" (optional)" if need.optional else "")})
            report.picks += picks
        for row in other or []:
            report.gaps.append({"need": row["beat"], "beats": [row["beat"]], "kind": row["kind"], "brief": row["brief"],
                                "why": "plate (generated)" if row["kind"] == "plate" else "document thumb: source separately"})
        if download:
            self.fetch_all(report.picks, report)
        return report

    def _pinned(self, need: Need, report: StageReport) -> list[SourceCandidate]:
        out = []
        for key in need.pins:
            prov, _, ident = key.partition(":")
            try:
                if prov == "wikimedia":
                    out += self.sources["wikimedia"].file_candidates(self.http, [ident])
                elif prov == "loc":
                    c = self.sources["loc"].item(self.http, ident)
                    out += [c] if c else []
            except HttpError as e:
                report.errors.append(f"pin {key}: {e}")
        return out


TEXTURE_VISION_FLOOR = 0.35  # below this the vision judge says a texture candidate does not show its subject


class VisionUnavailable(RuntimeError):
    pass


class OpenRouterVision:
    """Optional vision ranking through OpenRouter: one call per need, the shortlist's previews (512px) in
    one message, scores 0-1 back as JSON. Spend is read from the response's usage.cost and capped by
    `budget_usd`; a call that would pass the cap is not made. Any error (402 no credit, 429, bad JSON)
    disables it for the rest of the run, with no retry: the heuristic order stands. Budget 0 = never called."""

    URL = "https://openrouter.ai/api/v1/chat/completions"
    EST_CALL_USD = 0.01  # pessimistic per-call estimate used to stay under the cap

    def __init__(self, budget_usd: float, model: str | None = None, transport=None, log=print):
        import os
        self.budget, self.spent, self.calls, self.disabled = float(budget_usd), 0.0, 0, None
        self.model = model or os.environ.get("STUDIO_VISION_MODEL", "google/gemini-3.8-flash")
        self.transport, self.log = transport or self._post, log

    def _post(self, body: dict) -> dict:
        import os
        import urllib.request
        req = urllib.request.Request(self.URL, data=json.dumps(body).encode(), method="POST", headers={
            "Authorization": f"Bearer {os.environ.get('OPENROUTER_API_KEY', 'proxy-injected')}",
            "Content-Type": "application/json", "X-Title": "studio-real-library"})
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read())

    @staticmethod
    def _b64(path: Path) -> str:
        import base64
        im = Image.open(path).convert("RGB")
        im.thumbnail((512, 512))
        b = io.BytesIO()
        im.save(b, "JPEG", quality=80)
        return base64.b64encode(b.getvalue()).decode()

    def __call__(self, need: Need, rows: list[tuple[SourceCandidate, Path]]) -> dict[str, float]:
        if self.disabled:
            raise VisionUnavailable(f"disabled: {self.disabled}")
        if self.spent + self.EST_CALL_USD > self.budget:
            raise VisionUnavailable(f"budget ${self.budget:.2f} spent (${self.spent:.3f})")
        era = f"{need.era[0]}-{need.era[1]}" if need.era else "any"
        if need.use == "texture":
            period = (f" and look like {need.era[0] - need.era_slack}-{need.era[1] + need.era_slack}" if need.era else "")
            text = (f"Judge candidate photos as generic period B-roll for a documentary: '{need.label or need.brief}'. "
                    f"Each will be shown under that generic caption only, so it must clearly show that subject"
                    f"{period}. Score each image 0-1. Give 0 if: it does not clearly show "
                    f"'{need.label or need.brief}'; a person or a recognisable face is the focus; it is a document, "
                    "page, sign or close-up of text; "
                    + ("it looks modern for the period (cars, clothing, colour digital look); " if need.era else "")
                    + "it is a drawing, map or model; or it has a watermark or burned-in caption. "
                    f'Answer with JSON only, one number per image in order: {{"scores": [{", ".join(["0.0"] * len(rows))}]}}')
        else:
            text = (f"Rank candidate photos for a documentary. Need: {need.brief}\nUse: {need.use} (shown as a "
                    f"framed print, not full screen). Era wanted: {era}.\nScore each image 0-1 for: shows the named "
                    "subject, right era (aircraft livery, cars, clothing), strong composition, sharp, no watermark "
                    "or caption burned in. 0 if it shows the wrong subject, a private person as the focus, or a "
                    f'watermark. Answer with JSON only, one number per image in order: {{"scores": [{", ".join(["0.0"] * len(rows))}]}}')
        content: list[dict] = [{"type": "text", "text": text}]
        for i, (c, p) in enumerate(rows):
            content += [{"type": "text", "text": f"Image {i}: {c.title[:80]}"},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{self._b64(p)}"}}]
        body = {"model": self.model, "max_tokens": 800, "usage": {"include": True},
                "response_format": {"type": "json_object"}, "messages": [{"role": "user", "content": content}]}
        try:
            resp = self.transport(body)
            if resp.get("error"):
                raise VisionUnavailable(str(resp["error"])[:200])
            self.calls += 1
            self.spent += float((resp.get("usage") or {}).get("cost") or self.EST_CALL_USD)
            raw = resp["choices"][0]["message"]["content"] or ""
            m = re.search(r'"scores"\s*:\s*\[([^\]]*)\]', raw)
            nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", m.group(1))] if m else []
            if len(nums) != len(rows):
                raise VisionUnavailable(f"expected {len(rows)} scores, got {raw[:120]!r}")
            return {c.key: max(0.0, min(1.0, n)) for (c, _), n in zip(rows, nums)}
        except Exception as e:  # noqa: BLE001 - no retry: the heuristic order stands
            self.disabled = str(e)[:200]
            raise VisionUnavailable(self.disabled) from e


def _hamming(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


# ------------------------------------------------------------------ outputs

def ledger_entries(report: StageReport, video_id: str) -> list[LedgerEntry]:
    out = []
    for i, p in enumerate(r for r in report.picks if r.file):
        c = p.candidate
        out.append(LedgerEntry(
            id=f"{video_id}-real-{i + 1:02d}", video_id=video_id, beat_id=p.beats[0] if p.beats else None,
            asset_uri=p.file, source_url=c.page_url, source_name=c.provider, license_type=c.license_type,
            license_detail=c.license_name, attribution_text=c.attribution_text or f"{c.title} ({c.provider})",
            verified=c.license_status == LicenseStatus.confirmed, provider=c.provider, provider_asset_id=c.provider_id,
            creator=c.creator, license_url=c.license_url, terms_url=c.terms_url, license_status=c.license_status.value,
            restrictions=c.restrictions + (["share-alike: keep overlays as separate layers"]
                                           if c.license_type == LicenseType.cc_by_sa else []),
            retrieved_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            review_note=None if c.license_status == LicenseStatus.confirmed else c.license_note))
    return out


def manifest(report: StageReport) -> list[dict]:
    rows = []
    for p in report.picks:
        if not p.file:
            continue
        c = p.candidate
        rows.append({"file": p.file, "need": p.need, "beats": p.beats, "suggested_use": p.use,
                     "source_url": c.page_url, "download_url": c.download_url, "title": c.title,
                     "author": c.creator, "license": c.license_name, "license_type": c.license_type.value,
                     "license_url": c.license_url, "license_status": c.license_status.value,
                     "license_note": c.license_note, "attribution": c.attribution_text,
                     "resolution": list(p.size) if p.size else [c.width, c.height],
                     "source_resolution": [c.width, c.height], "date": c.date, "year": year_of(c),
                     "tags": c.tags[:12], "score": p.score, "why": p.why, "provider": c.provider,
                     "provider_id": c.provider_id})
        if p.era:  # the story's era and the years this need accepted: the placed-asset QC check (era_qc) reads them
            rows[-1].update({"era": list(p.era), "era_window": list(p.era_window or p.era)})
        if p.use == "texture":
            # shown under its generic caption, never as the story's own place or event (planner inputs.load_manifest
            # reads only `shows` and `texture_terms` for it). Its paragraphs are a hint, not a claim on them: `beats`
            # stays empty so the plates stage still draws for those paragraphs.
            rows[-1].update({"shows": p.label or (p.terms[0].capitalize() if p.terms else "Period picture"),
                             "texture": True, "texture_terms": p.terms, "beats": [], "texture_beats": p.beats})
    return rows


def credits(rows: list[dict]) -> str:
    lines = ["Image credits (draft; check each against its source page before publishing)", ""]
    for r in rows:
        lic = r["license"] + (f" ({r['license_url']})" if r.get("license_url") else "")
        lines.append(f"- \"{r['title']}\" by {r.get('author') or 'unknown'}, {lic}. Source: {r['source_url']}")
    return "\n".join(lines) + "\n"


def contact_sheet(root: Path, rows: list[dict], out: Path, title: str = "") -> None:
    W, H, cols = 420, 330, 5
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 13)
        bold = ImageFont.truetype("DejaVuSans-Bold.ttf", 14)
    except OSError:
        font = bold = ImageFont.load_default()
    n = max(1, len(rows))
    sheet = Image.new("RGB", (cols * W, 40 + ((n + cols - 1) // cols) * H), "#f4efe6")
    d = ImageDraw.Draw(sheet)
    d.text((12, 10), title, fill="black", font=bold)
    for i, r in enumerate(rows):
        x, y = (i % cols) * W, 40 + (i // cols) * H
        try:
            im = Image.open(root / r["file"]).convert("RGB")
            im.thumbnail((W - 16, H - 74))
            sheet.paste(im, (x + (W - im.width) // 2, y + 6))
        except OSError:
            pass
        res = "x".join(str(v) for v in r["resolution"])
        d.text((x + 8, y + H - 64), f"{r['file'][:44]}", fill="black", font=bold)
        d.text((x + 8, y + H - 46), f"{r['need']} · {r['suggested_use']} · {res} · {r.get('year') or '?'}", fill="black", font=font)
        d.text((x + 8, y + H - 30), f"{r['license'][:20]} · {(r.get('author') or '?')[:30]}", fill="#333", font=font)
    sheet.save(out, quality=88)


def notes(report: StageReport, rows: list[dict]) -> str:
    out = ["# Real-image library: notes", "",
           f"{len(rows)} items picked from {report.considered} distinct candidates.", "",
           "## Gaps (need illustration plates or separate sourcing)", ""]
    for g in report.gaps:
        out.append(f"- **{g['need']}** ({g['kind']}): {g['brief']} *({g['why']})*")
    out += ["", "## Rejections by reason", ""]
    out += [f"- {k}: {v}" for k, v in sorted(report.rejected.items(), key=lambda kv: -kv[1])]
    if report.errors:
        out += ["", "## Errors (throttling and similar)", ""] + [f"- {e}" for e in report.errors[:40]]
    share_alike = [r["file"] for r in rows if r["license_type"] == "cc_by_sa"]
    if share_alike:
        out += ["", "## Share-alike files (credit + licence link; keep overlays as separate layers)", ""]
        out += [f"- {f}" for f in share_alike]
    return "\n".join(out) + "\n"


def write_outputs(report: StageReport, root: Path, video_id: str, title: str = "") -> list[dict]:
    rows = manifest(report)
    keep = {r["file"] for r in rows}
    for f in root.glob("[0-9][0-9]_*.jpg"):  # picks of an earlier run that this run did not make
        if f.name not in keep:
            (root / ".stale").mkdir(exist_ok=True)
            f.replace(root / ".stale" / f.name)
    (root / "manifest.json").write_text(json.dumps(rows, indent=2))
    (root / "credits_draft.txt").write_text(credits(rows))
    (root / "ledger_draft.json").write_text(json.dumps([e.model_dump(mode="json") for e in ledger_entries(report, video_id)], indent=2))
    (root / "notes.md").write_text(notes(report, rows))
    contact_sheet(root, rows, root / "real_sheet.jpg", title or f"{video_id}: real-image library ({len(rows)})")
    return rows


def compare(picked: list[dict], reference: list[str]) -> dict:
    """Acceptance: how many reference (hand-picked) provider keys the stage also picked, and per need."""
    got = {f"{r['provider']}:{r['provider_id']}" for r in picked}
    hit = [k for k in reference if k in got]
    return {"reference": len(reference), "matched": len(hit), "recall": round(len(hit) / max(1, len(reference)), 3),
            "missed": [k for k in reference if k not in got]}


def main(argv=None) -> None:
    from .http import http_from_env
    from .sources.loc import LibraryOfCongressSource
    from .sources.wikimedia import WikimediaSource
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--visuals", type=Path, help="visuals.md with a per-beat 'Real photo' column")
    ap.add_argument("--needs", type=Path, help="extra needs (YAML/JSON)")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--video-id", default="")
    ap.add_argument("--no-pins", action="store_true", help="ignore hand-picked pins (acceptance run)")
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--only", nargs="*", help="need ids to run")
    ap.add_argument("--download-passes", type=int, default=2,
                    help="passes over throttled downloads, each after Wikimedia's 10-minute penalty")
    ap.add_argument("--vision-budget", type=float, default=0.0,
                    help="USD for OpenRouter vision ranking (default 0: heuristic ranking only)")
    a = ap.parse_args(argv)
    needs, other = parse_visuals(a.visuals.read_text()) if a.visuals else ([], [])
    if a.needs:
        needs = load_needs(a.needs, needs)
    if a.only:
        needs = [n for n in needs if n.id in a.only]
    vision = OpenRouterVision(a.vision_budget) if a.vision_budget > 0 else None
    stage = RealLibraryStage(http_from_env(), {"wikimedia": WikimediaSource(), "loc": LibraryOfCongressSource()},
                             workdir=a.out, vision=vision, download_passes=a.download_passes)
    report = stage.run(needs, other, video_id=a.video_id, download=not a.no_download, use_pins=not a.no_pins)
    if vision:
        report.errors.append(f"vision: {vision.calls} calls, ${vision.spent:.4f} of ${vision.budget:.2f}"
                             + (f"; disabled: {vision.disabled}" if vision.disabled else ""))
    rows = write_outputs(report, a.out, a.video_id or a.out.name)
    print(f"{len(rows)} items, {len(report.gaps)} gaps, {len(report.errors)} errors -> {a.out}")


if __name__ == "__main__":
    main()
