"""Search queries for a beat: 3-5 short, concrete queries (nouns, era, place, mood, shot type).

With an LLM the Director's words are turned into queries a stock search understands; without
one, a deterministic extractor does the same from the shot query, the SHOW cue, the intent
and the spoken words. Style words ("cinematic", "no logos") are dropped: search engines match
nouns, and style is judged at ranking time.
"""

from __future__ import annotations

import re

from ..schemas.shotlist import Beat
from .models import QuerySet

STOP = set("""a an the of and or in on at to for with from by into over under as is are was were be been it its
this that these those their there here than then so but not no nor very just about after before during while
you your we our they them he she his her who whom which what when where why how all any each few more most
other some such only own same too can will would should could may might must one two three
do does did done says said say make makes made get gets got let lets
show shows showing shot shots cut cuts fast quick slow scene image picture photo footage clip""".split())
STYLE = set("""cinematic moody dramatic stylized stylised illustration render rendering logos logo text
no-logos lighting light lit glow glowing warm cool teal amber grade graded bokeh shallow depth field film grain
beautiful stunning epic hold holds drift drifting
rows row extreme dim inside outside packed nose wingtip receding fading full single entire whole
aerial view wide close-up closeup macro overhead shot""".split())
SHOT_WORDS = {"aerial": "aerial view", "close-up": "close-up", "closeup": "close-up", "macro": "macro",
              "wide": "wide shot", "overhead": "overhead", "silhouette": "silhouette", "interior": "interior",
              "timelapse": "time lapse", "time-lapse": "time lapse"}
MOOD_WORDS = {"night": "night", "dusk": "dusk", "dawn": "dawn", "sunrise": "sunrise", "sunset": "sunset",
              "rain": "rain", "empty": "empty", "busy": "busy", "dark": "dark", "fog": "fog", "snow": "snow"}
PLACES = ("desert", "airport", "terminal", "hangar", "runway", "cockpit", "cabin", "wall street", "new york",
          "london", "city", "office", "trading floor", "factory", "port", "harbor", "highway", "street")


# stock libraries tag clips with everyday words: the trade term a writer uses rarely matches
STOCK_WORDS = {"airliner": "airplane", "airliners": "airplanes", "jet": "airplane", "jets": "airplanes",
               "aircraft": "airplane", "jetliner": "airplane", "jetliners": "airplanes", "airfield": "airport",
               "skyscrapers": "skyscraper", "equities": "stock market", "boneyard": "graveyard"}


def proper_nouns(*texts: str) -> set[str]:
    """Lower-cased words written with a capital inside a sentence: names a stock library won't tag."""
    out: set[str] = set()
    for t in texts:
        for sent in re.split(r"[.!?:;]\s+|\n", t or ""):
            toks = re.findall(r"[A-Za-z][A-Za-z'\-]*", sent)
            out |= {w.lower() for w in toks[1:] if w[0].isupper()}
            if toks and len(toks) > 1 and toks[0][0].isupper() and toks[0].isupper() and len(toks[0]) > 1:
                out.add(toks[0].lower())  # an acronym leading the sentence
    return out


def stock_terms(words: list[str], names: set[str]) -> list[str]:
    out = []
    for w in words:
        if w in names:
            continue
        w = STOCK_WORDS.get(w, w)
        if w not in out:
            out.append(w)
    return out


def heuristic_stock_queries(beat: Beat) -> list[str]:
    """2-4 plain-word queries for stock libraries, from the Director's description (not the archive searches)."""
    shot_q = re.split(r",\s*no (logos|text)", beat.shot.prompt_or_query)[0]
    names = proper_nouns(shot_q, beat.visual_cue, beat.intent, beat.text, *beat.shot.search)
    core = stock_terms(content_words(shot_q), names)
    nouns = [w for w in core if w not in MOOD_WORDS and w not in SHOT_WORDS]
    intent = stock_terms(content_words(beat.intent), names)
    out: list[str] = []
    for ws in (nouns[:3], nouns[:2], [nouns[0], nouns[2]] if len(nouns) > 2 else [], intent[:3]):
        q = " ".join(ws).strip()
        if q and q not in out:
            out.append(q)
    return out[:4]


def queries_for(qs: QuerySet, source) -> list[str]:
    """The queries one source gets: stock libraries the plain-word ones first, archives the named ones."""
    cap = getattr(source, "max_queries", None)
    if getattr(source, "catalog", "archive") == "stock" and qs.stock_queries:
        qq = list(dict.fromkeys(qs.stock_queries + qs.queries[:1]))[:5]
    else:
        qq = list(qs.queries)
    return qq[:cap or None]


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9][a-z0-9'\-]*", text.lower())]


def content_words(text: str) -> list[str]:
    out = []
    for w in _words(text):
        w = w.strip("'-")
        if len(w) < 3 or w in STOP or w in STYLE or w.isdigit():
            continue
        if w not in out:
            out.append(w)
    return out


def era_of(*texts: str) -> str | None:
    for t in texts:
        m = re.search(r"\b(1[89]\d0s|20[0-2]0s|1[89]\d\d|20[0-3]\d)\b", t or "")
        if m:
            return m.group(1)
    return None


def heuristic_queries(beat: Beat) -> QuerySet:
    shot_q = re.split(r",\s*no (logos|text)", beat.shot.prompt_or_query)[0]
    cue, intent, words = beat.visual_cue, beat.intent, beat.text
    allw = " ".join([shot_q, cue, intent]).lower()
    shot_type = next((v for k, v in SHOT_WORDS.items() if k in allw), None)
    mood = next((v for k, v in MOOD_WORDS.items() if re.search(rf"\b{k}\b", allw)), None)
    place = next((p for p in PLACES if p in allw), None)
    era = era_of(cue, intent, words)
    core = content_words(shot_q)
    if shot_type == "aerial view" and core:
        core = [w for w in core if w not in ("aerial", "view")]
    qs: list[str] = []

    def add(ws):
        q = " ".join(ws).strip()
        if q and q not in qs and len(qs) < 5:
            qs.append(q)

    add(core[:6])                                              # the Director's own search
    add([w for w in content_words(cue) if w not in (shot_type or "")][:5])   # the script's SHOW cue
    nouns = [w for w in core if w not in MOOD_WORDS and w not in SHOT_WORDS][:3]
    add(nouns)                                                 # broad: core nouns only
    if mood:
        add(nouns[:2] + [mood])
    if shot_type:
        add([shot_type] + nouns[:2])
    if len(qs) < 3:
        add(content_words(intent)[:4])
    if len(qs) < 3:
        add(content_words(words)[:4])
    explicit = [q.strip() for q in beat.shot.search if q.strip()]  # the director's own searches lead
    qs = list(dict.fromkeys(explicit + qs))[:max(5, len(explicit))]
    return QuerySet(queries=qs or [beat.intent[:60]], stock_queries=heuristic_stock_queries(beat),
                    era=era, place=place, shot_type=shot_type, mood=mood)


QUERY_PROMPT = """You write stock-footage search queries for one beat of a documentary.
Return 3-5 queries, each 2-5 words of concrete nouns a stock or archive search engine matches
(objects, places, actions), most specific first, then broader. Add era/place words only when the
beat depends on them. Never brand names, logos or real people's names unless the beat is about
that real thing and needs licensed footage of it. No style words (cinematic, moody).
Also return stock_queries: 2-4 queries of 1-3 everyday words, the way Pixabay or Storyblocks tag a
clip ("parked airplanes desert", "airplane graveyard", "stock market screen"): no proper nouns,
no dates, no trade jargon. These find the generic modern B-roll; `queries` find the specific thing.

Story: {story}
Beat {id}: spoken words: "{words}"
Intent: {intent}
Must show: {subject} (media role: {role}; authentic_evidence = the named real subject itself,
contextual = real context of the right era and place, illustrative = the idea)
SHOW cue: {cue}
Director's search: {query}
Channel: {channel}"""


SUBJECT_STOP = {"shot", "close", "view", "wide", "slow", "push", "photo", "image", "footage", "scene", "moment"}


def editorial_terms(beat: Beat, story=None) -> dict:
    """What the picture must contain, from the beat's editorial note and the story context."""
    from ..editorial.annotate import entity_for
    note = beat.editorial
    if note is None:
        return {}
    ent = entity_for(beat, story)
    subject = note.subject or ""
    if ent is not None:  # the entity is checked by name; the rest of the phrase gives the head nouns
        for n in ent.names():
            subject = re.sub(re.escape(n), " ", subject, flags=re.I)
    nouns = [w for w in content_words(subject.replace(":", " ")) if w not in SUBJECT_STOP and w not in MOOD_WORDS][:4]
    return {"role": note.media_role.value if note.media_role else None,
            "must_show": [n for n in (ent.names() if ent is not None and ent.real else []) if not n.lower().startswith("the ")],
            "subject_terms": nouns,
            "story_era": getattr(story, "era", None),
            "entity": ent}


def with_editorial(qs: QuerySet, beat: Beat, story=None) -> QuerySet:
    """Story-specific queries first: '<entity> <subject nouns>' for the real subject, then the rest."""
    t = editorial_terms(beat, story)
    if not t:
        return qs
    queries = list(qs.queries)
    ent = t["entity"]
    if ent is not None and ent.real:
        head = " ".join(t["subject_terms"][:2])
        specific = [f"{ent.name} {head}".strip(), *(f"{ent.name} {sig}" for sig in ent.visual_signatures[:1])]
        if t["role"] == "authentic_evidence":
            queries = [q for q in specific if q] + queries
        else:  # context: one specific query, then the generic ones the role allows
            queries = specific[:1] + queries
    explicit = [q.strip() for q in beat.shot.search if q.strip()]  # the director's searches stay first
    seen, out = set(), []
    for q in explicit + queries:
        k = q.lower().strip()
        if k and k not in seen:
            seen.add(k)
            out.append(q)
    # what the director searched for is also what the picture may be OF (any-match gate)
    terms = list(dict.fromkeys(t["subject_terms"] + [w for q in explicit for w in content_words(q)]))
    return qs.model_copy(update={"queries": out[:max(5, len(explicit))], "role": t["role"], "must_show": t["must_show"],
                                 "subject_terms": terms, "story_era": t["story_era"]})


def _story_line(story) -> str:
    if story is None:
        return "-"
    ents = "; ".join(f"{e.name} ({e.kind.value}{', ' + ', '.join(e.aliases[:3]) if e.aliases else ''})" for e in story.entities[:8])
    return f"{story.subject}, {story.era or 'era unknown'}, {', '.join(story.places) or 'place unknown'}. Entities: {ents}"


def make_queries(beat: Beat, *, llm=None, channel: str = "", video_id: str | None = None, story=None) -> QuerySet:
    base = with_editorial(heuristic_queries(beat), beat, story)
    if llm is None:
        return base
    try:
        qs = llm.structured(system="You are a documentary researcher who finds licensed B-roll.",
                            prompt=QUERY_PROMPT.format(id=beat.id, words=beat.text, intent=beat.intent, cue=beat.visual_cue,
                                                       query=beat.shot.prompt_or_query, channel=channel,
                                                       story=_story_line(story),
                                                       subject=(beat.editorial.subject if beat.editorial else None) or beat.intent,
                                                       role=base.role or "contextual"),
                            schema=QuerySet, agent="sourcing.queries", video_id=video_id, effort="low")
    except Exception:  # noqa: BLE001 - deterministic queries are always a valid fallback
        return base
    explicit = [q.strip() for q in beat.shot.search if q.strip()]
    merged = list(dict.fromkeys(explicit + [q for q in qs.queries if q.strip()]))[:max(5, len(explicit))]
    for q in base.queries:  # keep the Director's own search as a safety net
        if len(merged) >= 5:
            break
        if q not in merged:
            merged.append(q)
    stock = list(dict.fromkeys([q.strip().lower() for q in qs.stock_queries if q.strip()] + base.stock_queries))[:5]
    return base.model_copy(update={"queries": merged[:max(5, len(explicit))], "stock_queries": stock,
                                   "era": qs.era or base.era, "place": qs.place or base.place,
                                   "shot_type": qs.shot_type or base.shot_type, "mood": qs.mood or base.mood})
