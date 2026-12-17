"""Front-of-pipeline agents: ideas, packaging, research, outline, drafts, judges, editor,
fact check, and voice direction. Each is a single structured LLM call (Phase 1: one
prompt per agent), with deterministic checks around it where a rule can decide.
"""

from __future__ import annotations

import html
import itertools
import re
import urllib.request
from collections import Counter

from pydantic import BaseModel, Field

from ..costlog import ScoreLog
from ..llm import LLM, dumps
from ..schemas.channel import ChannelBible
from ..schemas.creative import (ClaimVerdict, Dossier, FactCheckReport, IdeaCard, Outline, PackagingConcept, PairwiseVerdict,
                                ScriptDraft)
from ..schemas.voice import DirectedLine, DirectedScript, DirectedSection

WEB_TOOLS = [
    {"type": "web_search_20260318", "name": "web_search", "max_uses": 12},
    {"type": "web_fetch_20260318", "name": "web_fetch", "max_uses": 20},
]

HOUSE_RULES = """House rules for every channel:
- Story first: specific scenes, people and moments over lists of facts. Show a person making a decision under pressure.
- Write for the ear: short spoken sentences (aim under 15 words, never over 28), concrete nouns, one idea per sentence, numbers said the way a person says them.
- At most one big number per section; give it room and make it mean something to the viewer.
- Never use these AI tells: stock openers ("In today's world", "Have you ever wondered"), filler transitions ("Let's dive in", "But here's the thing"), rhetorical triplets everywhere, hedged summaries, "delve", "tapestry", "testament", "landscape" as a metaphor.
- Every factual claim must trace to a claim id in the dossier. No invented numbers, dates or quotes.
- Respect the viewer: no fake urgency, no clickbait the video doesn't pay off.
- Faceless documentary, not a slideshow: every line says what the viewer SEES (real footage, documents, headlines, a map), with graphics only where a number must be seen."""

STORY_ARC = """Arc (in this order): cold_open (drop into the middle of the action: a specific moment, place, person) -> stakes (what could be lost, for whom) -> mystery (the question the viewer can't stop asking) -> reveal (the answer that reframes it) -> escalation (it's bigger than it looked) -> payoff (deliver the title's promise and the emotional promise) -> exit (short: one line, then point to the next video)."""


def _bible(b: ChannelBible) -> str:
    return dumps(b.model_dump(include={"name", "niche", "angle", "narrator_persona", "point_of_view", "formats",
                                       "banned_phrases", "pacing"}))


class IdeaBatch(BaseModel):
    ideas: list[IdeaCard]


class PackagingBatch(BaseModel):
    concepts: list[PackagingConcept]


class EditorReview(BaseModel):
    passed: bool
    scores: dict[str, int] = Field(description="hook, structure, clarity, voice, payoff: 1-5 each")
    line_edits: list[str] = Field(description="specific, actionable edits quoting the line to change")
    summary: str


# ---------- ideas and packaging ----------

def ideate(llm: LLM, bible: ChannelBible, opportunities: str, past_titles: list[str], n: int = 30) -> list[IdeaCard]:
    out = llm.structured(
        agent="ideator", schema=IdeaBatch,
        system=f"You are the ideator for a YouTube channel.\n{HOUSE_RULES}",
        prompt=(f"Channel bible:\n{_bible(bible)}\n\nOutlier videos and search demand in this niche:\n{opportunities}\n\n"
                f"Titles this channel already made (do not repeat or near-repeat):\n{dumps(past_titles)}\n\n"
                f"Propose {n} video ideas that fit the channel's angle. An idea is an ANGLE, not a topic: whose story, "
                "which moment, what twist (\"the week United mortgaged its frequent-flyer program\", not \"airline "
                "loyalty programs\"). Give each an emotional_promise: one line saying what the viewer will feel or "
                "realise by the end. Score each 0-1 on demand (evidence of audience interest), novelty (vs. the "
                "channel's past videos and the obvious competitor takes) and fit (to the bible). Spread them across the "
                "channel's formats. Cite the evidence for demand."),
    )
    return out.ideas


def package(llm: LLM, idea: IdeaCard, bible: ChannelBible, reference_titles: list[str], n: int = 12) -> list[PackagingConcept]:
    out = llm.structured(
        agent="packager", schema=PackagingBatch,
        system=("You write YouTube titles and thumbnail concepts. The title and thumbnail decide the click; the video "
                "exists to pay off their promise.\n" + HOUSE_RULES),
        prompt=(f"Channel bible:\n{_bible(bible)}\n\nIdea:\n{dumps(idea)}\n\nTop titles in this niche for reference "
                f"(style, not content to copy):\n{dumps(reference_titles)}\n\nWrite {n} distinct title + thumbnail "
                "concepts, derived from the idea's emotional promise (say how in serves_emotional_promise). Rules: one "
                "idea per thumbnail, readable at phone size, three words of text or fewer; title and thumbnail "
                "complement each other rather than repeat; the promise must be one the research can keep."),
    )
    return out.concepts


TITLE_MAX = 70  # longer titles are cut off in mobile feeds and search results
_WORDS = re.compile(r"[a-z0-9$%]+")


def _tokens(t: str) -> set[str]:
    return {w.rstrip("s") for w in _WORDS.findall(t.lower())} - {"the", "a", "an", "of", "to", "in", "and", "is"}


def concept_problems(c: PackagingConcept, past_titles: list[str] = ()) -> list[str]:
    """The packager's own rules, checked locally: none of this needs a model."""
    from ..thumbnail_art import _redundant
    out = []
    if len(c.title) > TITLE_MAX:
        out.append(f"title is {len(c.title)} characters (over {TITLE_MAX} is cut off on phones)")
    if len(c.thumbnail_text.split()) > 3:
        out.append("thumbnail text is more than three words")
    if c.thumbnail_text and _redundant(c.thumbnail_text, c.title):
        out.append("thumbnail text repeats the title")
    t = _tokens(c.title)
    for old in past_titles:
        o = _tokens(old)
        if t and o and len(t & o) / len(t | o) >= 0.7:
            out.append(f"title is close to a past video: '{old}'")
            break
    return out


class ConceptPick(BaseModel):
    index: int = Field(description="index of the chosen concept in the list shown")
    why: str = Field(description="why this one earns the click and the video can keep its promise")


def choose_concept(llm: LLM, concepts: list[PackagingConcept], idea: IdeaCard, bible: ChannelBible, *,
                   past_titles: list[str] = (), video_id: str | None = None) -> tuple[PackagingConcept, str]:
    """(concept, note). Local rule checks first; among the concepts with the fewest problems, a packaging
    editor picks one. No click data exists yet, so this judges the idea, not predicted CTR."""
    if not concepts:
        raise ValueError("the packager returned no concepts")
    probs = [concept_problems(c, list(past_titles)) for c in concepts]
    fewest = min(len(p) for p in probs)
    pool = [i for i, p in enumerate(probs) if len(p) == fewest]
    dropped = len(concepts) - len(pool)
    if len(pool) == 1:
        i = pool[0]
        return concepts[i], f"only concept left after rule checks ({dropped} dropped)" + (
            f"; still: {'; '.join(probs[i])}" if probs[i] else "")
    listing = "\n".join(f"[{k}] title: {concepts[i].title} | thumbnail: {concepts[i].thumbnail_concept} | "
                         f"text: {concepts[i].thumbnail_text or '(none)'} | promise: {concepts[i].promise}"
                         for k, i in enumerate(pool))
    try:
        pick = llm.structured(
            agent="packaging_judge", schema=ConceptPick, video_id=video_id,
            system=("You are a packaging editor for a documentary YouTube channel. Pick the one title + thumbnail "
                    "concept a curious viewer is most likely to click and be glad they did. Prefer a specific, "
                    "concrete image over an abstract one, a title and thumbnail that complement rather than repeat, "
                    "and a promise the video can fully keep. Do not reward clickbait the video cannot pay off."),
            prompt=(f"Channel:\n{_bible(bible)}\n\nIdea:\n{dumps(idea)}\n\nConcepts:\n{listing}\n\n"
                    "Return the index of the best one and why."))
        k = pick.index if 0 <= pick.index < len(pool) else 0
        why = pick.why
    except Exception as e:  # noqa: BLE001 - a judging failure must not stop the room
        k, why = 0, f"judge unavailable ({e.__class__.__name__}); first concept that passed the checks"
    return concepts[pool[k]], f"{why} (picked from {len(pool)}; {dropped} dropped by rule checks)"


# ---------- research ----------

def research(llm: LLM, idea: IdeaCard, concept: PackagingConcept, *, video_id: str) -> Dossier:
    """Facts plus story: claims with verbatim quotes, a narrative, and on-screen evidence."""
    return llm.structured(
        agent="researcher", schema=Dossier, video_id=video_id, tools=WEB_TOOLS, effort="high",
        system=("You are a meticulous researcher for a documentary channel. Use web search to find sources and web "
                "fetch to read them. Prefer primary sources (filings, official reports, court records, original "
                "datasets) and reputable outlets. A claim is only usable if you fetched a page that states it."),
        prompt=(f"Idea:\n{dumps(idea)}\n\nPromise the video must keep:\n{concept.promise}\n\n"
                "Build a dossier: 25-60 atomic claims (one fact each: number, date, quote, event). For each claim give "
                "its source ids and copy the exact supporting passage from the fetched page into supporting_quote, "
                "verbatim. Mark contested claims and anything about politics or a living person as sensitive. "
                "List every source with fetched=true only if you fetched it. Do not include a claim you could not "
                "support with a fetched passage.\n\nAlso build the STORY: narrative.actors (key people and "
                "organisations, what each wanted), crisis_moment (the scene to open on), stakes, mystery, twist, and a "
                "dated timeline, each tied to claim ids. And list visual_evidence the viewer can SEE: headlines, filing "
                "excerpts, earnings-call quotes (verbatim text), plus photo and footage leads (what it shows, who "
                "owns it, where it can be licensed). Every evidence item links to a claim id and its source URL. Treat "
                "Wikimedia and similar licenses as leads to verify, not clearances.\n\n"
                "NUMBERS: when a claim's number exists in a primary dataset, also give data_ref so code can confirm it: "
                "fred (series id, e.g. CPIAUCSL), edgar (CIK:us-gaap concept, e.g. 0000320193:Revenues), wikidata "
                "(Qid:Pid, e.g. Q90:P1082) or worldbank (COUNTRY:INDICATOR, e.g. FR:SP.POP.TOTL), with the period "
                "(YYYY) the claim refers to. Leave data_ref empty when no dataset holds the number; never guess ids."),
    )


def _page_text(url: str, timeout: int = 20) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "studio-research-verifier/0.1"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read(4_000_000).decode("utf-8", "ignore")
    raw = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)
    return _norm(html.unescape(re.sub(r"<[^>]+>", " ", raw)))


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[‘’“”]", "'", s)).strip().lower()


def verify_quotes(dossier: Dossier, fetch=_page_text) -> tuple[Dossier, list[str]]:
    """Fetch every source ourselves and keep only claims whose supporting quote is really
    on the page. Returns the checked dossier and a log of what was dropped and why."""
    pages, log = {}, []
    for s in dossier.sources:
        try:
            pages[s.id] = _norm(fetch(s.url))
            s.fetched = True
        except Exception as e:  # noqa: BLE001 - recorded, claim handled below
            s.fetched = False
            log.append(f"source {s.id} not fetched: {e}")
    kept = []
    for c in dossier.claims:
        q = _norm(c.supporting_quote or "")
        if len(q) < 12:
            log.append(f"claim {c.id} dropped: no usable quote")
            continue
        if any(q in pages.get(sid, "") for sid in c.source_ids):
            kept.append(c)
        else:
            log.append(f"claim {c.id} dropped: quote not found on its source page")
    kept_ids = {c.id for c in kept}
    url_text = {s.url: pages.get(s.id, "") for s in dossier.sources}
    evidence = []
    for e in dossier.visual_evidence:
        if e.claim_id not in kept_ids:
            log.append(f"evidence {e.id} dropped: its claim {e.claim_id} was not verified")
            continue
        t = _norm(e.text or "")
        if t and len(t) >= 12 and e.source_url in url_text and t not in url_text[e.source_url]:
            log.append(f"evidence {e.id} dropped: its text is not on {e.source_url}")
            continue
        evidence.append(e)
    narrative = dossier.narrative
    if narrative:
        narrative = narrative.model_copy(update={"claim_ids": [i for i in narrative.claim_ids if i in kept_ids]})
    return dossier.model_copy(update={"claims": kept, "visual_evidence": evidence, "narrative": narrative}), log


# ---------- script ----------

def outline(llm: LLM, idea: IdeaCard, concept: PackagingConcept, dossier: Dossier, bible: ChannelBible, *, video_id: str) -> Outline:
    ol = llm.structured(
        agent="writer.outline", schema=Outline, video_id=video_id,
        system=f"You are the head writer of a documentary YouTube channel.\n{HOUSE_RULES}",
        prompt=(f"Channel bible:\n{_bible(bible)}\n\nTitle: {concept.title}\nThumbnail: {concept.thumbnail_concept}\n"
                f"Promise: {concept.promise}\nFormat: {idea.format}\n\nDossier:\n{dumps(dossier)}\n\n"
                f"Emotional promise: {idea.emotional_promise}\nAngle: {idea.angle}\n\n"
                f"Outline the video as a story.\n{STORY_ARC}\nGive every section its stage and the specific scene "
                "(person, place, moment) it shows. Structure open loops in `loops` (question, opens_in, closes_in): "
                "teased early, closed in the order they were opened. A shift in tone, format or tension every 60-90 "
                f"seconds. Target runtime {bible.pacing.runtime_minutes[0]}-{bible.pacing.runtime_minutes[1]} "
                "minutes. Reference claim ids for every factual beat."),
    )
    problems = ol.arc_problems()
    if problems:  # one corrective pass, then the problems travel with the outline to the editor
        ol = llm.structured(
            agent="writer.outline", schema=Outline, video_id=video_id,
            system=f"You are the head writer of a documentary YouTube channel.\n{HOUSE_RULES}",
            prompt="Fix these structural problems in the outline and return it whole:\n- " + "\n- ".join(problems)
                   + f"\n\n{STORY_ARC}\n\nOutline:\n{dumps(ol)}")
    return ol


DRAFT_ANGLES = [
    "Follow one protagonist through the crisis; we see the story through their decisions.",
    "Tell it as an investigation: the narrator follows the evidence, document by document.",
    "Frame it as a puzzle the viewer solves alongside the narrator, with the twist held back.",
]


def draft(llm: LLM, ol: Outline, dossier: Dossier, bible: ChannelBible, *, video_id: str, draft_id: str,
          angle: str, edits: list[str] | None = None) -> ScriptDraft:
    extra = ("\n\nRevise to address these editor notes:\n- " + "\n- ".join(edits)) if edits else ""
    return llm.structured(
        agent="writer.draft", schema=ScriptDraft, video_id=video_id,
        system=f"You write narration scripts for a documentary YouTube channel. Narrator: {bible.narrator_persona}\n{HOUSE_RULES}",
        prompt=(f"Outline:\n{dumps(ol)}\n\nDossier:\n{dumps(dossier)}\n\nApproach for this draft: {angle}\n\n"
                f"Write the full narration, draft_id '{draft_id}', following the outline's arc and scenes. Rules: "
                "scenes and people over lists; at most one big number per section; short spoken sentences; close open "
                "loops in the order you opened them. Tag each line with the claim ids it relies on (empty for lines "
                "with no factual content) and the visual_evidence ids it shows. Give EVERY line a visual_cue starting "
                "'SHOW:' that names concrete footage, a document, a headline, a map or a person's photo (real media "
                "first; a stylised illustration when no real media can exist; a graphic only where a number must be "
                "seen). Give each section its stage and a delivery note for the narrator."
                f"{extra}"),
    )


def banned_phrase_hits(text: str, banned: list[str]) -> list[str]:
    low = text.lower()
    hits = [p for p in banned if p.lower() in low]
    # rhetorical triplets: "X, Y, and Z." patterns counted per 100 lines
    triplets = len(re.findall(r"\b\w+, \w+,? and \w+[.!?]", text))
    lines = max(1, text.count("\n") + 1)
    if triplets / lines > 0.15:
        hits.append(f"rhetorical triplets in {triplets}/{lines} lines")
    return hits


def compare(llm: LLM, a: ScriptDraft, b: ScriptDraft, criterion: str, rubric: str, reference: str, *,
            video_id: str, scores: ScoreLog | None = None, judge_model: str | None = None) -> PairwiseVerdict:
    v = llm.structured(
        agent=f"judge.{criterion}", schema=PairwiseVerdict, video_id=video_id, model=judge_model,
        system=("You are a demanding editor comparing two scripts side by side on ONE criterion. Ignore length unless "
                "the criterion is about it. Position is random; do not favor A or B for being first."),
        prompt=(f"Criterion: {criterion}\nWhat good looks like: {rubric}\n\nReference (what the best channels in this "
                f"niche do):\n{reference}\n\n=== Script A ({a.draft_id}) ===\n{a.text()}\n\n=== Script B ({b.draft_id}) "
                f"===\n{b.text()}\n\nSet judge='{criterion}-judge', criterion='{criterion}', candidate_a='{a.draft_id}', "
                f"candidate_b='{b.draft_id}'. Say which is better on this criterion and why, with quotes."),
    )
    if scores:
        scores.pairwise(stage="script", judge=v.judge, criterion=criterion, a=a.draft_id, b=b.draft_id,
                        preferred=v.preferred.value, confidence=v.confidence, video_id=video_id, reasons=v.reasons)
    return v


SCRIPT_CRITERIA = {
    "hook": "Opens cold in the middle of the action (a person, a place, a moment), confirms the promise fast and "
            "raises a bigger question; no throat-clearing.",
    "story": "Cold open, stakes, mystery, reveal, escalation, payoff, short exit; loops close in order; the payoff "
             "delivers the emotional promise; momentum never sags.",
    "scenes": "Specific scenes and people over lists of facts; at most one big number per section and it lands.",
    "ear": "Written for the ear: short spoken sentences, natural to say aloud, sounds like the narrator, no AI tells.",
    "visuals": "Every line's SHOW cue is concrete and filmable (real footage, documents, headlines, maps), not "
               "'graphic of X'; the video would look like a documentary, not slides.",
}


_BIG_NUMBER = re.compile(r"(\$\s?\d[\d,.]*\s*(?:billion|million|trillion|[bmk]\b)?|\d[\d,.]*\s*(?:%|percent|billion|million|trillion))", re.I)


def script_problems(d: ScriptDraft, ol: Outline | None = None, max_words: int = 28) -> list[str]:
    """Deterministic writer-rule checks (v1.1). Empty = passes."""
    out = []
    for sec in d.sections:
        nums = {m.group(0).lower().replace(" ", "") for ln in sec.lines for m in _BIG_NUMBER.finditer(ln.text)}
        if len(nums) > 1:
            out.append(f"section {sec.id}: {len(nums)} big numbers ({', '.join(sorted(nums))}); keep one")
        for ln in sec.lines:
            for sent in re.split(r"(?<=[.!?])\s+", ln.text):
                if len(sent.split()) > max_words:
                    out.append(f"long sentence ({len(sent.split())} words): '{sent[:60]}...'")
            if not ln.visual_cue.strip():
                out.append(f"no visual cue: '{ln.text[:50]}'")
    if ol is not None:
        out += ol.arc_problems()
    return out


def pick_best(llm: LLM, drafts: list[ScriptDraft], reference: str, *, video_id: str, scores: ScoreLog | None = None,
              judge_model: str | None = None) -> tuple[ScriptDraft, Counter]:
    """Round robin of side-by-side comparisons on every criterion; most wins takes it."""
    wins: Counter = Counter({d.draft_id: 0 for d in drafts})
    for a, b in itertools.combinations(drafts, 2):
        for crit, rubric in SCRIPT_CRITERIA.items():
            v = compare(llm, a, b, crit, rubric, reference, video_id=video_id, scores=scores, judge_model=judge_model)
            if v.preferred.value == "a":
                wins[a.draft_id] += v.confidence
            elif v.preferred.value == "b":
                wins[b.draft_id] += v.confidence
    best_id = max(wins, key=lambda k: wins[k])
    return next(d for d in drafts if d.draft_id == best_id), wins


def edit_review(llm: LLM, d: ScriptDraft, bible: ChannelBible, reference: str, *, video_id: str,
                judge_model: str | None = None) -> EditorReview:
    return llm.structured(
        agent="script_editor", schema=EditorReview, video_id=video_id, model=judge_model,
        system=f"You are the script editor. You pass a script only if it would hold up next to the reference set.\n{HOUSE_RULES}",
        prompt=(f"Channel bible:\n{_bible(bible)}\n\nReference set notes:\n{reference}\n\nScript:\n{d.text()}\n\n"
                "Score hook, structure, clarity, voice and payoff 1-5. Pass only if every score is 4 or higher. "
                "Give line edits that quote the line and say exactly what to change."),
    )


def fact_check(llm: LLM, d: ScriptDraft, dossier: Dossier, *, video_id: str) -> FactCheckReport:
    known = {c.id for c in dossier.claims}
    rep = llm.structured(
        agent="fact_checker", schema=FactCheckReport, video_id=video_id,
        system=("You are a fact checker. Check every factual statement in the script against the dossier's claims and "
                "their supporting quotes. A statement is supported only if the quote says it; rounding is fine, "
                "changing meaning is not. Apply extra scrutiny to politics and real, living people."),
        prompt=(f"Dossier:\n{dumps(dossier)}\n\nScript (draft {d.draft_id}), lines tagged with claim ids:\n"
                + "\n".join(f"- {ln.text}  [claims: {', '.join(ln.claim_ids) or 'none'}]" for s in d.sections for ln in s.lines)
                + f"\n\nReturn a verdict for every factual statement. draft_id='{d.draft_id}'. passed=true only if "
                "every verdict is 'supported'."),
    )
    # deterministic backstop: tagged claim ids must exist in the checked dossier
    for s in d.sections:
        for ln in s.lines:
            missing = [c for c in ln.claim_ids if c not in known]
            if missing:
                rep.passed = False
                rep.verdicts.append(ClaimVerdict(claim_id=missing[0], script_text=ln.text, verdict="needs_source",
                                                 note="claim id not in the verified dossier"))
    # v1.6 deterministic backstop: every number spoken must match the cited claims (or their dataset values)
    from ..data_grounding import number_problems
    num = number_problems(d, dossier)
    if num:
        rep.passed = False
        rep.verdicts += num
    rep.passed = rep.passed and all(v.verdict == "supported" for v in rep.verdicts)
    return rep


class _LineDirection(BaseModel):
    line: int = Field(description="global line number, as numbered in the script")
    direction: str = Field("", description="plain-language acting note, a few words")
    pause_after: float = Field(0.25, ge=0.0, le=3.0)
    emphasis: list[str] = Field(default_factory=list, description="at most one word from this line to stress; usually none")
    beats: list[str] = Field(default_factory=list, description="a word from this line to hold a beat after; rare")
    pace: float | None = Field(None, ge=0.8, le=1.25, description="rate relative to normal; null for most lines")


class _SectionDirection(BaseModel):
    id: str
    delivery: str = Field("", description="a few words, sent to the TTS as an inline tag")


class VoiceDirection(BaseModel):
    sections: list[_SectionDirection] = Field(default_factory=list)
    lines: list[_LineDirection] = Field(default_factory=list)


def direct_voice(llm: LLM, d: ScriptDraft, bible: ChannelBible, *, video_id: str) -> DirectedScript:
    """The voice director returns notes by line number; the directed script is built here from the draft's own
    words, so direction can never change what is said (asking the model to copy the script back failed live
    on a 68-line script: one changed word and the whole run stopped)."""
    numbered, k = [], 0
    for sec in d.sections:
        note = f" writer's note: {sec.delivery}" if sec.delivery else ""
        numbered.append(f"[section {sec.id}{f' ({sec.stage.value})' if sec.stage else ''}]{note}")
        for ln in sec.lines:
            numbered.append(f"{k}: {ln.text}")
            k += 1
    vd = llm.structured(
        agent="voice_director", schema=VoiceDirection, video_id=video_id,
        system=("You direct a narrator. For each line give a plain-language acting note, the pause after it "
                "(0.2-1.2 s; up to 2.5 s for a deliberate silence before or after a reveal) and, only where the meaning "
                "turns on it, ONE word to stress (most lines: none). Use the other controls rarely, a few times per "
                "video, or the read turns mechanical: a beat after a word inside a line (the held breath before a "
                "reveal), and pace (0.85-0.95 to slow a reveal, 1.05-1.15 for a brisk list; null otherwise). "
                "Give every section a delivery note (it becomes an inline tag for the TTS, so keep it to a few words, "
                "e.g. 'urgent, low', 'quiet, ominous', 'wry'). Vary delivery by section; reveals get space. Refer to "
                "lines by number; never rewrite them."),
        prompt=(f"Narrator persona: {bible.narrator_persona}\nDelivery: {bible.delivery_direction}\n\n"
                f"Script (numbered lines):\n" + "\n".join(numbered)),
    )
    by_line = {x.line: x for x in vd.lines}
    by_sec = {x.id: x.delivery for x in vd.sections}
    sections, k = [], 0
    for sec in d.sections:
        lines = []
        for ln in sec.lines:
            x = by_line.get(k)
            words = set(re.findall(r"[\w'$%.-]+", ln.text.lower()))
            lines.append(DirectedLine(text=ln.text, visual_cue=ln.visual_cue,
                                      direction=x.direction if x else "",
                                      pause_after=x.pause_after if x else 0.25,
                                      emphasis=[w for w in (x.emphasis if x else []) if w.lower() in words][:1],
                                      beats=[w for w in (x.beats if x else []) if w.lower() in words][:1],
                                      pace=x.pace if x else None))
            k += 1
        if lines:
            sections.append(DirectedSection(id=sec.id, title=sec.title, lines=lines,
                                            delivery=by_sec.get(sec.id) or sec.delivery[:60],
                                            stage=sec.stage.value if sec.stage else None))
    return DirectedScript(video_id=video_id, channel=bible.id, title=d.title, voice_id=bible.voice_id,
                          sections=sections)
