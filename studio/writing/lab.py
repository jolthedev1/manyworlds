"""The script lab: a creative harness for narration that people enjoy, not just accept.

Why one-shot drafts are bland: a model asked for a script under a long list of rules writes the most
probable script that obeys them, which is the average one. Taste comes from three things a single call
doesn't have: a voice with opinions (VoiceProfile), many options at the moments that matter, and a
reader who says where they got bored. So the lab:

1. finds the story engine: several readings of the research (the irony, the person with something at
   stake, the turn); a viewer panel picks the one they'd watch;
2. holds a cold-open tournament: 8 openings through different lenses, the panel picks;
3. writes section by section in sequence, two variants each, every section owing the viewer a moment
   (a detail, a joke, a reversal, an image worth repeating); the panel picks;
4. punches up: targeted line edits (specificity, rhythm, wit, buttons, callbacks), never a rewrite;
5. scans retention line by line; the weakest lines get three alternatives each and the panel picks;
6. measures liveliness in code (rhythm, repeated openings, AI tells) and reports it.

Writing runs on the creative model (STUDIO_CREATIVE_MODEL); the panel on STUDIO_PANEL_MODEL, the
mid-tier model, because judging is many cheap calls. Claim ids stay on their lines through every pass,
so the fact check that follows still sees what each line relies on.
"""

from __future__ import annotations

import logging
import re
import statistics
from dataclasses import dataclass, field

from pydantic import BaseModel, Field

from ..llm import LLM, dumps
from ..schemas.channel import ChannelBible, VoiceProfile
from ..schemas.creative import Dossier, Outline, ScriptDraft, ScriptLine, ScriptSection

log = logging.getLogger("studio")

DEFAULT_AUDIENCE = [
    "A 27-year-old analyst who watches business YouTube at 1.25x on the train. Leaves the moment a line "
    "explains something they already know or the narrator sounds like a press release.",
    "A curious 40-year-old with no finance background. Stays for people and stakes; leaves when it turns "
    "into numbers without a reason to care.",
    "A sceptical 19-year-old who has seen a hundred 'the hidden business of X' videos. Wants the angle "
    "nobody else has and a narrator with a personality; leaves at the first cliche.",
]

OPEN_LENSES = [
    "in medias res: a specific moment, place and person, mid-action, before anything is explained",
    "the wrong assumption: state what everyone believes, then puncture it in one line",
    "the absurd detail: lead with the single strangest true fact in the research",
    "second person: put the viewer inside the situation ('you are the CFO, it is...')",
    "the document: read one line from a real filing or memo like it's a confession",
    "the number with a body: one figure, made physical (what it would buy, weigh, fill)",
    "the ending first: show where it ends up, then rewind",
    "the quiet line: understated, dry, almost a joke, that makes the stakes land by contrast",
]

SECTION_MOVES = [
    "scene-led: a person, a room, a decision; the facts arrive inside the scene",
    "argument-led: a claim, the receipts, a turn the viewer didn't see coming",
]


# ---------- schemas the models fill ----------

class StoryEngine(BaseModel):
    lens: str
    protagonist: str = Field(description="who we follow and what they want")
    central_irony: str = Field(description="the contradiction that makes this a story, in one sentence")
    question: str = Field(description="the question the viewer can't stop asking")
    turn: str = Field(description="the reveal that reframes everything")
    human_stakes: str = Field(description="who wins or loses, concretely")
    best_details: list[str] = Field(description="3-6 concrete, surprising, visual details from the research")
    why_fun: str = Field(description="why a viewer would enjoy this, honestly")


class Engines(BaseModel):
    engines: list[StoryEngine]


class ColdOpen(BaseModel):
    lens: str
    lines: list[str] = Field(description="the spoken lines, 15-45 seconds")


class ColdOpens(BaseModel):
    opens: list[ColdOpen]


class PanelVote(BaseModel):
    persona: int
    keep_watching: list[float] = Field(description="per candidate, 0-1: probability this viewer keeps watching")
    favourite: int
    why: str


class PanelResult(BaseModel):
    votes: list[PanelVote]


class SectionVariants(BaseModel):
    variants: list[ScriptSection] = Field(description="exactly two variants of the same section")


class LineEdit(BaseModel):
    line: int = Field(description="global line number, as numbered in the script")
    new_text: str
    why: str = Field(description="specificity, rhythm, wit, button, callback, cut, stakes")


class PunchUp(BaseModel):
    edits: list[LineEdit]


class LineScore(BaseModel):
    line: int
    attention: int = Field(ge=1, le=10, description="1 = clicks away, 10 = leans in")
    note: str = ""


class RetentionScan(BaseModel):
    scores: list[LineScore]


class LineAlternatives(BaseModel):
    line: int
    options: list[str] = Field(description="three alternatives that keep the line's facts")


class Alternatives(BaseModel):
    lines: list[LineAlternatives]


class Choice(BaseModel):
    line: int
    pick: int = Field(description="0 = keep the original, 1-3 = the alternative")


class Choices(BaseModel):
    choices: list[Choice]


# ---------- liveliness, measured in code ----------

AI_TELLS = ["delve", "tapestry", "testament to", "in today's", "landscape of", "navigate the", "it's worth noting",
            "plays a crucial role", "a myriad of", "ever-evolving", "game-changer", "unlock", "embark",
            "realm", "multifaceted", "pivotal", "seamless", "robust", "leverage", "furthermore", "moreover"]


@dataclass
class Liveliness:
    lines: int
    words_mean: float
    words_stdev: float
    repeated_openers: list[str]
    ai_tells: list[str]
    questions: int
    problems: list[str] = field(default_factory=list)


def liveliness(d: ScriptDraft) -> Liveliness:
    texts = [ln.text.strip() for s in d.sections for ln in s.lines if ln.text.strip()]
    wc = [len(t.split()) for t in texts] or [0]
    openers = [t.split()[0].lower().strip(",.") for t in texts if t.split()]
    runs, prev, n = [], None, 0
    for o in openers:
        n = n + 1 if o == prev else 1
        prev = o
        if n == 3:
            runs.append(o)
    low = " ".join(texts).lower()
    tells = [t for t in AI_TELLS if t in low]
    lv = Liveliness(len(texts), round(statistics.mean(wc), 1), round(statistics.pstdev(wc), 1),
                    sorted(set(runs)), tells, sum(t.endswith("?") for t in texts))
    if len(texts) >= 8 and lv.words_stdev < 3.0:
        lv.problems.append(f"monotone rhythm (sentence-length spread {lv.words_stdev} words)")
    if lv.repeated_openers:
        lv.problems.append(f"three lines in a row start with: {', '.join(lv.repeated_openers)}")
    if tells:
        lv.problems.append(f"AI tells: {', '.join(tells)}")
    return lv


# ---------- the lab ----------

def voice_brief(bible: ChannelBible) -> str:
    v: VoiceProfile | None = bible.voice
    if v is None:
        return f"Narrator: {bible.narrator_persona}\nPoint of view: {bible.point_of_view}"
    ex = "\n\n".join(f"---\n{e}" for e in v.exemplars)
    moves = "\n".join(f"- {m}" for m in v.moves)
    return (f"THE NARRATOR\n{v.character}\n\nWhat they believe: {v.worldview}\nHumour: {v.humor}\n"
            f"Rhythm: {v.rhythm}\nSignature moves:\n{moves}\nReaches for: {', '.join(v.loves)}\n"
            f"Never: {', '.join(v.avoids + bible.banned_phrases)}\n\n"
            f"How this narrator sounds (other topics; match the voice, never reuse the content):\n{ex}")


WRITER_SYSTEM = """You are the lead writer of a faceless documentary YouTube channel, and a good one: people
finish your videos and send them to friends. You write narration for the ear. You would rather be specific
than safe, and you trust the viewer. Every factual claim comes from the research you are given; you never
invent numbers, dates, quotes or events. Every line carries a 'SHOW:' visual cue naming what is on screen
(real footage, a document, a headline, a map; a graphic only where a number must be seen).

{voice}"""


def _panel_system(bible: ChannelBible) -> str:
    personas = (bible.voice.audience if bible.voice and bible.voice.audience else DEFAULT_AUDIENCE)
    ps = "\n".join(f"{i}. {p}" for i, p in enumerate(personas))
    return ("You simulate a panel of real YouTube viewers judging narration they would HEAR (not read). Be honest "
            "and harsh: most scripts lose most viewers. Score each candidate for each persona as the probability "
            f"that persona is still watching at the end of it.\nPanel:\n{ps}")


def panel_pick(llm: LLM, bible: ChannelBible, candidates: list[str], *, what: str, video_id: str | None) -> tuple[int, list[float]]:
    """The panel's pick among candidates (index) and the mean keep-watching score per candidate."""
    listing = "\n\n".join(f"[{i}]\n{c}" for i, c in enumerate(candidates))
    r = llm.structured(agent="panel.vote", schema=PanelResult, video_id=video_id, effort="low",
                       system=_panel_system(bible),
                       prompt=f"Judge these {len(candidates)} candidates for {what}. One vote per persona; "
                              f"keep_watching has exactly {len(candidates)} numbers.\n\n{listing}")
    n = len(candidates)
    means = []
    for i in range(n):
        vals = [v.keep_watching[i] for v in r.votes if len(v.keep_watching) == n]
        means.append(round(sum(vals) / len(vals), 3) if vals else 0.0)
    favs = [v.favourite for v in r.votes if 0 <= v.favourite < n]
    best = max(range(n), key=lambda i: (means[i], favs.count(i)))
    return best, means


def _numbered(d: ScriptDraft) -> tuple[str, list[tuple[int, int]]]:
    out, where, k = [], [], 0
    for si, s in enumerate(d.sections):
        out.append(f"## {s.id} ({s.stage.value if s.stage else ''})")
        for li, ln in enumerate(s.lines):
            out.append(f"{k}: {ln.text}")
            where.append((si, li))
            k += 1
    return "\n".join(out), where


@dataclass
class LabReport:
    engine: StoryEngine | None = None
    open_scores: list[float] = field(default_factory=list)
    section_scores: dict[str, list[float]] = field(default_factory=dict)
    punch_edits: int = 0
    weak_lines: int = 0
    replaced_lines: int = 0
    before: Liveliness | None = None
    after: Liveliness | None = None
    target_words: int = 0
    final_words: int = 0
    log: list[str] = field(default_factory=list)


WPM = 155  # narration pace (Fish s3 at the channel's delivery), words per minute


def word_budget(bible: ChannelBible, n_sections: int) -> tuple[int, int]:
    """(total words, words per section) for the channel's target runtime. Without a budget every section
    is written 'complete' and a 4-minute plan comes back at 7 (seen live)."""
    lo, hi = bible.pacing.runtime_minutes
    total = round((lo + hi) / 2 * WPM)
    return total, max(25, round(total / max(1, n_sections)))


def words(d: ScriptDraft) -> int:
    return sum(len(strip_show(ln.text).split()) for sec in d.sections for ln in sec.lines)


def tighten(llm: LLM, bible: ChannelBible, d: ScriptDraft, target: int, *, video_id: str | None) -> tuple[ScriptDraft, int]:
    """Cut to length with line edits: whole lines cut (empty text) or shortened. Facts that carry the story,
    callbacks and buttons stay; restatement, scene-setting the picture already shows, and second examples go."""
    text, where = _numbered(d)
    have = words(d)
    # one pass cuts at most a third: halving a script in one go (seen live, 1,109 -> 578) cut the narrator's
    # character lines and the set-ups callbacks depend on; a second pass can take the rest
    target = max(target, round(have * 0.67))
    # medium effort: choosing cuts is selection, and at high effort the model spent its whole allowance
    # deliberating over a 68-line script (seen live: 32k tokens, no answer)
    r = llm.structured(agent="writer.tighten", schema=PunchUp, video_id=video_id, effort="medium",
                       system=WRITER_SYSTEM.format(voice=voice_brief(bible)),
                       prompt=(f"Script (numbered lines), {have} words:\n{text}\n\nIt must come in at about {target} words "
                               f"(cut about {have - target}). Return line edits: new_text \"\" cuts the line, or a shorter "
                               "version of it. Cut in this order: lines that restate an earlier point; scene-setting the "
                               "picture will show anyway; a second example where one makes the point; asides that don't pay "
                               "off. Keep: the cold open's hook, every line a later callback depends on, the reveal, each "
                               "section's final button, and the funniest lines. The story must still read as one piece. Decide quickly: "
                               "at most 40 edits, each 'why' in three words or fewer."))
    out = d.model_copy(deep=True)
    cut, n = set(), 0
    for e in r.edits:
        if 0 <= e.line < len(where):
            si, li = where[e.line]
            if not e.new_text.strip():
                cut.add((si, li))
            else:
                out.sections[si].lines[li].text = e.new_text.strip()
            n += 1
    for si, sec in enumerate(out.sections):
        sec.lines = [ln for li, ln in enumerate(sec.lines) if (si, li) not in cut] or sec.lines[:1]
    return out, n


def find_engine(llm: LLM, bible: ChannelBible, dossier: Dossier, title: str, *, video_id: str | None,
                n: int = 4) -> tuple[StoryEngine, list[float]]:
    lenses = ["a person under pressure", "the central irony", "a detective story through documents",
              "the system: incentives nobody chose", "the absurd scale", "the future it implies"][:n]
    eng = llm.structured(agent="writer.engine", schema=Engines, video_id=video_id, effort="high",
                         system=WRITER_SYSTEM.format(voice=voice_brief(bible)),
                         prompt=(f"Working title: {title}\n\nResearch:\n{dumps(dossier)}\n\nFind {n} different stories in "
                                 f"this research, one per lens: {'; '.join(lenses)}. Be concrete; the best_details must be "
                                 "real details from the research a viewer would repeat to a friend."))
    engines = eng.engines[:n] or eng.engines
    best, scores = panel_pick(llm, bible, [f"{e.lens}: {e.central_irony} We follow {e.protagonist}. The question: "
                                           f"{e.question} The turn: {e.turn} Why it's fun: {e.why_fun}" for e in engines],
                              what="which story they'd click and watch", video_id=video_id)
    return engines[best], scores


def cold_open(llm: LLM, bible: ChannelBible, engine: StoryEngine, dossier: Dossier, *, video_id: str | None,
              n: int = 8, max_words: int = 110) -> tuple[ColdOpen, list[float]]:
    lenses = OPEN_LENSES[:n]
    r = llm.structured(agent="writer.open", schema=ColdOpens, video_id=video_id, effort="high",
                       system=WRITER_SYSTEM.format(voice=voice_brief(bible)),
                       prompt=(f"The story: {dumps(engine)}\n\nResearch:\n{dumps(dossier)}\n\nWrite {len(lenses)} cold opens "
                               f"(the first 15-45 seconds, at most {max_words} words), one per lens, each genuinely different. No throat-clearing, "
                               "no 'in this video'. The last line of each must make leaving feel like a loss.\nLenses:\n- "
                               + "\n- ".join(lenses)))
    opens = r.opens or []
    best, scores = panel_pick(llm, bible, ["\n".join(o.lines) for o in opens],
                              what="the opening of a video (would they keep watching past it?)", video_id=video_id)
    return opens[best], scores


def write_sections(llm: LLM, bible: ChannelBible, ol: Outline, dossier: Dossier, engine: StoryEngine,
                   opening: ColdOpen, *, video_id: str | None, report: LabReport,
                   per_section: int | None = None) -> list[ScriptSection]:
    sections: list[ScriptSection] = []
    so_far = "\n".join(opening.lines)
    for i, sec in enumerate(ol.sections):
        if i == 0:
            first = ScriptSection(id=sec.id, title=sec.purpose, stage=sec.stage, delivery="",
                                  lines=[ScriptLine(text=t) for t in opening.lines])
            r = llm.structured(agent="writer.section", schema=ScriptSection, video_id=video_id, effort="medium",
                               system=WRITER_SYSTEM.format(voice=voice_brief(bible)),
                               prompt=(f"This is the chosen cold open. Keep the words exactly; add claim_ids, a SHOW: "
                                       f"visual_cue per line and a delivery note.\n\nSection id {sec.id}, stage "
                                       f"{sec.stage.value if sec.stage else ''}.\n\n{dumps(first)}\n\nResearch:\n{dumps(dossier)}"))
            sections.append(r.model_copy(update={"lines": [ln.model_copy(update={"text": t}) for ln, t in
                                                           zip(r.lines, opening.lines, strict=False)] or first.lines}))
            continue
        r = llm.structured(agent="writer.section", schema=SectionVariants, video_id=video_id, effort="high",
                           system=WRITER_SYSTEM.format(voice=voice_brief(bible)),
                           prompt=(f"The story: {dumps(engine)}\n\nOutline:\n{dumps(ol)}\n\nResearch:\n{dumps(dossier)}\n\n"
                                   f"The script so far (continue it; never repeat it):\n{so_far}\n\n"
                                   f"Write section '{sec.id}' (stage {sec.stage.value if sec.stage else ''}; purpose: "
                                   f"{sec.purpose}; scene: {sec.scene}; beats: {'; '.join(sec.beats)}) in TWO variants: "
                                   f"variant 1 {SECTION_MOVES[0]}; variant 2 {SECTION_MOVES[1]}.\n"
                                   + (f"LENGTH: each variant about {per_section} spoken words (never more than "
                                      f"{round(per_section * 1.2)}); the whole video has a fixed runtime, so choose the "
                                      "strongest beats rather than covering all of them.\n" if per_section else "")
                                   + 
                                   "Each variant must contain at least one MOMENT: a detail, line, joke, reversal or image a "
                                   "viewer would repeat. End on a button: a short line that lands and pulls into the next "
                                   "section. Vary sentence length (some 3 words, some 20). Claim ids on every factual line, "
                                   "a SHOW: visual_cue on every line, and a delivery note."))
        vs = [v for v in r.variants if v.lines][:2]
        if not vs:
            continue
        if len(vs) == 1:
            pick, scores = 0, [0.0]
        else:
            pick, scores = panel_pick(llm, bible, ["\n".join(ln.text for ln in v.lines) for v in vs],
                                      what=f"the next section of the video, which follows:\n{so_far[-1500:]}",
                                      video_id=video_id)
        report.section_scores[sec.id] = scores
        chosen = vs[pick].model_copy(update={"id": sec.id, "stage": sec.stage})
        sections.append(chosen)
        so_far += "\n" + "\n".join(ln.text for ln in chosen.lines)
    return sections


def punch_up(llm: LLM, bible: ChannelBible, d: ScriptDraft, dossier: Dossier, *, video_id: str | None) -> tuple[ScriptDraft, int]:
    text, where = _numbered(d)
    r = llm.structured(agent="writer.punchup", schema=PunchUp, video_id=video_id, effort="high",
                       system=WRITER_SYSTEM.format(voice=voice_brief(bible)),
                       prompt=(f"Script (numbered lines):\n{text}\n\nResearch:\n{dumps(dossier)}\n\nPunch it up. Return only "
                               "targeted line edits, at most one in four lines, each better for a reason: an abstraction "
                               "made specific; a flat line given rhythm or wit in the narrator's voice; a section ending "
                               "given a button; a callback to an earlier image; a line cut to almost nothing because "
                               "less hits harder. Keep every fact; never add one the research doesn't have. The runtime is "
                               "fixed: taken together your edits must not make the script longer."))
    out = d.model_copy(deep=True)
    n = 0
    for e in r.edits:
        if 0 <= e.line < len(where) and e.new_text.strip():
            si, li = where[e.line]
            out.sections[si].lines[li].text = e.new_text.strip()
            n += 1
    return out, n


def retention_pass(llm: LLM, bible: ChannelBible, d: ScriptDraft, dossier: Dossier, *, video_id: str | None,
                   threshold: int = 5, max_lines: int = 12) -> tuple[ScriptDraft, int, int]:
    text, where = _numbered(d)
    scan = llm.structured(agent="panel.retention", schema=RetentionScan, video_id=video_id, effort="low",
                          system=_panel_system(bible),
                          prompt=(f"Listen to this script line by line as the panel. For EVERY line give the panel's attention "
                                  f"1-10 (1 = the moment people click away) and a short note on why.\n\n{text}"))
    weak = sorted((s for s in scan.scores if 0 <= s.line < len(where) and s.attention <= threshold),
                  key=lambda s: s.attention)[:max_lines]
    if not weak:
        return d, 0, 0
    def line_text(k: int) -> str:
        si, li = where[k]
        return d.sections[si].lines[li].text

    asks = "\n".join(f"{s.line}: {line_text(s.line)} (panel: {s.note})" for s in weak)
    alts = llm.structured(agent="writer.alternatives", schema=Alternatives, video_id=video_id, effort="high",
                          system=WRITER_SYSTEM.format(voice=voice_brief(bible)),
                          prompt=(f"Script:\n{text}\n\nResearch:\n{dumps(dossier)}\n\nThese lines lose the audience. For each, "
                                  "write three alternatives that keep its facts and its job in the story but earn attention "
                                  f"(sharper, stranger, funnier, more concrete, or shorter):\n{asks}"))
    by_line = {a.line: a.options[:3] for a in alts.lines if a.line in {w.line for w in weak} and a.options}
    if not by_line:
        return d, len(weak), 0
    listing = "\n\n".join(f"line {k}: 0) {line_text(k)}\n" +
                          "\n".join(f"   {i + 1}) {o}" for i, o in enumerate(opts)) for k, opts in by_line.items())
    ch = llm.structured(agent="panel.choose", schema=Choices, video_id=video_id, effort="low",
                        system=_panel_system(bible),
                        prompt=f"Script for context:\n{text}\n\nFor each line, pick the option the panel would most want to "
                               f"hear in that place (0 keeps the original).\n\n{listing}")
    out, n = d.model_copy(deep=True), 0
    for c in ch.choices:
        opts = by_line.get(c.line)
        if opts and 1 <= c.pick <= len(opts):
            si, li = where[c.line]
            out.sections[si].lines[li].text = opts[c.pick - 1].strip()
            n += 1
    return out, len(weak), n


def write(llm: LLM, bible: ChannelBible, ol: Outline, dossier: Dossier, *, title: str, video_id: str | None,
          draft_id: str = "lab1", n_opens: int = 8) -> tuple[ScriptDraft, LabReport]:
    rep = LabReport()
    rep.engine, _ = find_engine(llm, bible, dossier, title, video_id=video_id)
    rep.log.append(f"engine: {rep.engine.lens}: {rep.engine.central_irony}")
    target, per_section = word_budget(bible, len(ol.sections))
    rep.target_words = target
    opening, rep.open_scores = cold_open(llm, bible, rep.engine, dossier, video_id=video_id, n=n_opens,
                                         max_words=max(40, min(110, round(per_section * 1.2))))
    rep.log.append(f"cold open: {opening.lens} (panel {max(rep.open_scores, default=0):.2f})")
    sections = write_sections(llm, bible, ol, dossier, rep.engine, opening, video_id=video_id, report=rep,
                              per_section=per_section)
    d = ScriptDraft(idea_id=ol.idea_id, draft_id=draft_id, title=title, sections=sections)
    for _ in range(2):  # over by more than 15%: cut to length before polishing, so polish isn't spent on cut lines
        if words(d) <= target * 1.15:
            break
        before = words(d)
        d, n = tighten(llm, bible, d, target, video_id=video_id)
        rep.log.append(f"tighten: {before} -> {words(d)} words (target {target}, {n} edits)")
    rep.before = liveliness(d)
    d, rep.punch_edits = punch_up(llm, bible, d, dossier, video_id=video_id)
    d, rep.weak_lines, rep.replaced_lines = retention_pass(llm, bible, d, dossier, video_id=video_id)
    rep.after = liveliness(d)
    rep.final_words = words(d)
    rep.log.append(f"length {rep.final_words} words (target {target}, about {rep.final_words / WPM:.1f} min)")
    rep.log.append(f"punch-up {rep.punch_edits} edits; retention: {rep.weak_lines} weak lines, {rep.replaced_lines} replaced; "
                   f"rhythm spread {rep.before.words_stdev} -> {rep.after.words_stdev}")
    for ln in rep.log:
        log.info("script lab: %s", ln)
    return d, rep


def strip_show(text: str) -> str:
    return re.sub(r"^SHOW:\s*", "", text or "").strip()


def revise(llm: LLM, bible: ChannelBible, d: ScriptDraft, dossier: Dossier, notes: list[str], *,
           video_id: str | None, draft_id: str) -> ScriptDraft:
    """Editor and fact-check notes as targeted line edits in the voice, so a fix never flattens the script."""
    text, where = _numbered(d)
    r = llm.structured(agent="writer.revise", schema=PunchUp, video_id=video_id, effort="high",
                       system=WRITER_SYSTEM.format(voice=voice_brief(bible)),
                       prompt=(f"Script (numbered lines):\n{text}\n\nResearch:\n{dumps(dossier)}\n\nFix every note below with "
                               "the smallest edits that do it, in the narrator's voice. A line that states something the "
                               "research doesn't support is rewritten to what it does support, or cut to ''.\n- "
                               + "\n- ".join(notes)))
    out = d.model_copy(deep=True, update={"draft_id": draft_id})
    cut: list[tuple[int, int]] = []
    for e in r.edits:
        if 0 <= e.line < len(where):
            si, li = where[e.line]
            if e.new_text.strip():
                out.sections[si].lines[li].text = e.new_text.strip()
            else:
                cut.append((si, li))
    for si, li in sorted(cut, reverse=True):
        del out.sections[si].lines[li]
    return out
