"""The writers' room harness. See the package docstring and docs/SCRIPT_ENGINE.md.

Every stage saves its output under <out_dir>/state/, and a rerun loads what is there instead of paying
for it again (delete a state file to redo that stage and everything after it). Spend is logged per call
to <out_dir>/costs.jsonl and capped by EngineConfig.budget_usd.
"""

from __future__ import annotations

import json
import logging
import random
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, TypeVar

from pydantic import BaseModel

from . import text as T
from .craft import Craft, load_craft
from .schemas import (ABVerdict, Angle, Angles, AngleScores, ChunkRewrites, DisplayLines, Draft, FactReport,
                      HookOptions, HookVote, PairVerdict, PersonaRead, Revision, SentenceFixes, StoryBible)
from .voice import EstimateReader, TableReader

log = logging.getLogger("studio.script_engine")
M = TypeVar("M", bound=BaseModel)


from .errors import BudgetExceeded  # noqa: E402,F401  (re-exported for old imports)


# Whole-script writing calls think at length and then write thousands of words: the effort-based allowance
# (32k at high) cut off a 12-angle pitch after 24k tokens of reasoning. The allowance only reserves credit.
_LONG = {f"engine.{a}": 64000 for a in ("angles.generate", "bible", "draft", "hook.options", "facts.gate0",
                                         "facts.gate1", "facts.gate2", "facts.gate3")}
_LONG.update({f"engine.pass.{a}": 48000 for a in ("specificity", "voice", "rhythm", "loops")})
_LONG.update({f"engine.rewrite.r{i}": 48000 for i in range(6)})
try:
    from .. import llm as _llm
    _llm.AGENT_MAX_TOKENS.update(_LONG)
except ImportError:  # pragma: no cover
    pass


# Model per role (OpenRouter slugs). Writing on the most capable writer; judging on other families, so a
# model never grades its own homework; the panel spreads personas over several cheap models.
DEFAULT_MODELS = {
    "writer": "anthropic/claude-opus-5.5",
    "angle_critics": ["openai/gpt-5.4", "google/gemini-3.1-pro-preview"],
    "pair_judges": ["google/gemini-3.8-flash", "openai/gpt-5.4-mini"],
    "panel": ["anthropic/claude-sonnet-5.5", "google/gemini-3.8-flash", "openai/gpt-5.4-mini"],
    "facts": "anthropic/claude-opus-5.5",
    "display": "anthropic/claude-sonnet-5.5",
    "ab_judges": ["openai/gpt-5.5", "google/gemini-3.1-pro-preview", "x-ai/grok-4.7"],
    "rubric": "openai/gpt-5.4",
}

DEFAULT_PERSONAS = [
    "Priya, 27, credit analyst. Watches business YouTube at 1.25x on the train. Knows what EBITDA and "
    "collateral are. Leaves the moment a line explains something she already knows, or the narrator sounds "
    "like a press release. Stays for a mechanism she hadn't seen.",
    "Dave, 44, runs an HVAC company, no finance background, listens while doing paperwork. Stays for "
    "people, stakes and a story he could retell at dinner; leaves when it turns into numbers without a "
    "reason to care, or when he loses the thread.",
    "Theo, 19, has seen a hundred 'the hidden business of X' videos. Wants an angle nobody else has and a "
    "narrator with an actual personality. Leaves at the first cliche, the first fake-dramatic line, or "
    "anything that feels like an AI wrote it.",
    "Marisol, 36, travel-points obsessive with four airline cards. Knows how miles work better than most "
    "narrators. Leaves if it's shallow, wrong or old news to her; stays if it shows her something about her "
    "own points she didn't know.",
    "Gordon, 61, retired engineer, watches on the TV in the evening, often half-listening from the kitchen. "
    "Audio-only half the time: leaves when he can't follow without seeing a graphic, or when a sentence has "
    "three numbers in it. Loves a well-told history.",
]


@dataclass
class EngineConfig:
    out_dir: Path
    budget_usd: float = 6.0
    models: dict = field(default_factory=lambda: {k: (list(v) if isinstance(v, list) else v)
                                                  for k, v in DEFAULT_MODELS.items()})
    n_angles: int = 12
    shortlist: int = 6
    panel_rounds: int = 3  # scorings; a rewrite happens between scorings
    max_rewrites: int = 4  # chunks rewritten per round
    chunk_seconds: float = 20.0
    min_end_retention: float = 0.5  # predicted share still watching at the end
    max_chunk_boredom: float = 5.5
    max_flags_share: float = 0.4  # a chunk fails when this share of the panel would click away
    hook_options: int = 4
    seed: int = 7
    writer_effort: str = "high"
    pass_effort: str = "medium"
    personas: list[str] | None = None
    voice: str = ""  # the channel narrator brief (studio.writing.lab.voice_brief)
    channel: str = ""  # one paragraph about the channel and its audience
    craft_path: Path | None = None
    market: str = ""  # what already exists on YouTube on this premise (the saturation check), for the angle room
    visual_brief: str = ""  # the visual spine the treatment wants (e.g. one evolving diagram), for the bible
    lint_rounds: int = 2  # house lint is a hard gate: fix passes before the script may leave the room
    ab_revisions: int = 1  # when the blind A/B goes against the new script: revise from the judges' reasons
    workers: int = 6


# ---------------------------------------------------------------- spend

class Ledger:
    """CostLog-compatible sink (OpenRouterLLM calls .log once per request) with a hard cap. Rows persist in
    costs.jsonl, so a resumed run counts what earlier runs spent."""

    def __init__(self, path: Path, cap: float):
        self.path, self.cap = Path(path), cap
        self.lock = threading.Lock()
        self.rows: list[dict] = []
        if self.path.exists():
            self.rows = [json.loads(x) for x in self.path.read_text().splitlines() if x.strip()]

    @property
    def total(self) -> float:
        return round(sum(r.get("usd", 0.0) for r in self.rows), 4)

    def log(self, *, agent, provider, model, unit, quantity, usd, video_id=None, **meta) -> None:
        row = {"agent": agent, "model": model, "usd": round(float(usd), 6),
               "in": meta.get("input_tokens"), "out": meta.get("output_tokens")}
        with self.lock:
            self.rows.append(row)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a") as f:
                f.write(json.dumps(row) + "\n")

    def check(self, agent: str) -> None:
        if self.total >= self.cap:
            raise BudgetExceeded(f"{agent}: budget spent (${self.total:.2f} of ${self.cap:.2f})")

    def by_stage(self) -> dict[str, float]:
        out: dict[str, float] = {}
        for r in self.rows:
            k = r["agent"].split(".")[1] if r["agent"].count(".") else r["agent"]
            out[k] = round(out.get(k, 0.0) + r["usd"], 4)
        return out


# ---------------------------------------------------------------- prompts

MARKUP = """\
MARKUP (the narrator never says it; code strips it):
- '# ACT n: name' on its own line starts an act.
- [[open:L1]] where a loop opens, [[close:L1]] where it pays off. L1 is the central question: it opens in the
  cold open and closes last. Smaller loops are L2, L3...; close them in the order they opened.
- [[turn:T1]] ... where each turn from the bible lands.
- [[/hook]] once, where the cold open ends (~30 seconds in).
- {{picture cue}} for what we should SEE at that moment, when it matters (a document line, a map, an object,
  how the act's visual engine moves). Sparingly: about one per paragraph.
Paragraphs are separated by a blank line. Everything else is spoken, exactly as the narrator will say it:
numbers in words ("about twenty-two billion dollars", "nineteen eighty-one"), no digits, no symbols."""

WRITER = """You are the head writer of a documentary YouTube channel that plays in the league of Modern MBA,
WSJ's "The Economics Of", Wendover Productions and Patrick Boyle, with the dry financial humour of Matt
Levine's Money Stuff. People finish your videos and send them to a friend, because each one has a real
question, a turn they didn't see coming, a narrator with a personality, and something they now understand
about the world, or their own wallet, that they didn't before. You write for the ear. You would rather be
specific than safe and you trust the viewer. You never invent a fact: every number, date, quote and event
comes from the dossier you are given, and you respect its "do not say" list. The narrator is a storyteller
reading documents, never an advisor: no financial, legal or investment advice, no "you should", no expert
persona.

{channel}

THE NARRATOR
{voice}

{craft}"""


def numbered(lines: list[str]) -> str:
    return "\n".join(f"[{i}] {s}" for i, s in enumerate(lines))


def replace_sentence(marked: str, old: str, new: str) -> str:
    """Replace a spoken sentence inside marked text, letting tags and cues sit between its words."""
    if old in marked:
        return marked.replace(old, new, 1)
    words = old.split()
    if not words:
        return marked
    gap = r"(?:\s|\[\[[^\]]*\]\]|\{\{.*?\}\})+"
    pat = re.compile(gap.join(re.escape(w) for w in words), re.S)
    m = pat.search(marked)
    if not m:
        return marked
    kept = " ".join(x.group(0) for x in T.TAG.finditer(m.group(0)))  # markers inside the old sentence survive
    return marked[:m.start()] + new + (" " + kept if kept else "") + marked[m.end():]


# ---------------------------------------------------------------- the engine

class ScriptEngine:
    def __init__(self, llm, cfg: EngineConfig, *, ledger: Ledger | None = None, craft: Craft | None = None,
                 reader: TableReader | None = None):
        self.llm, self.cfg = llm, cfg
        self.out = Path(cfg.out_dir)
        (self.out / "state").mkdir(parents=True, exist_ok=True)
        self.ledger = ledger or Ledger(self.out / "costs.jsonl", cfg.budget_usd)
        self.craft = craft or load_craft(cfg.craft_path)
        self.reader = reader or EstimateReader(self.craft.wpm)
        self.personas = cfg.personas or self.craft.personas[:6] or DEFAULT_PERSONAS
        self.rng = random.Random(cfg.seed)
        self.notes: list[str] = []
        self.known_fixes: list[tuple[str, str]] = []  # (wrong sentence, correction) from every fact check so far

    # ---- plumbing

    def call(self, *, agent: str, schema: type[M], system: str, prompt: str, role: str | None = None,
             model: str | None = None, effort: str = "medium") -> M:
        self.ledger.check(agent)
        model = model or self.cfg.models[role]
        return self.llm.structured(system=system, prompt=prompt, schema=schema, agent=f"engine.{agent}",
                                   model=model, effort=effort)

    def stage(self, name: str, schema: type[M], fn: Callable[[], M]) -> M:
        f = self.out / "state" / f"{name}.json"
        if f.exists():
            return schema.model_validate_json(f.read_text())
        r = fn()
        f.write_text(r.model_dump_json(indent=1))
        return r

    def parallel(self, fns: list[Callable]) -> list:
        with ThreadPoolExecutor(max_workers=self.cfg.workers) as ex:
            futs = [ex.submit(f) for f in fns]
            return [f.result() for f in futs]

    def writer_system(self) -> str:
        return WRITER.format(channel=self.cfg.channel or "", voice=self.cfg.voice or "(define it in the bible)",
                             craft=self.craft.prompt_block())

    @staticmethod
    def short(dossier: str) -> str:
        """The dossier without its verbatim appendix (a '# PART 2' heading), for passes that polish rather than
        source: the fact base and its do-not-say list are enough to stay honest, at half the tokens."""
        i = dossier.find("\n# PART 2")
        return dossier if i < 0 else dossier[:i]

    def diag(self, marked: str) -> T.Diagnostics:
        return T.diagnose(marked, wpm=self.craft.wpm, banned=self.craft.banned, rehook_s=self.craft.max_turn_gap_s,
                          extra=self.craft.lint(T.spoken(marked))["problems"])

    def write(self, rel: str, content: str) -> None:
        p = self.out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content.rstrip() + "\n")

    # ---- 1. angles

    def angles(self, dossier: str, prior: str = "") -> Angles:
        n = self.cfg.n_angles

        def gen():
            return self.call(agent="angles.generate", schema=Angles, role="writer", effort="medium",
                             system=self.writer_system(),
                             prompt=f"""Find the story in this dossier. Pitch {n} genuinely different angles for one video.

Write the packaging FIRST for each angle (title, then thumbnail): if the packaging doesn't make you want to
click, the angle is wrong. Then everything else. Vary them on purpose, across lenses like: the caper (how they
pulled it off), the mystery (a number that shouldn't exist), the viewer's own wallet, a person under
pressure, the mechanism nobody explains, the contrarian thesis, the history that rhymes, the other side of
the table, the consequence still running today, the race between rivals. Vary the protagonist and the scale
too. Prefer angles carried by a person, a rivalry or a named actor under pressure: an explanation is not a
story. Each angle must be deliverable from the dossier alone, without overclaiming, and must pass the
saturation check: never pitch a premise a big channel or a slop cluster already owns, unless the angle is
explicitly the part they missed.
{('WHAT ALREADY EXISTS (saturation check)' + chr(10) + self.cfg.market) if self.cfg.market else ''}
{('A previous script on this material took this angle. It was accurate but felt basic and cookie-cutter. '
  'You may keep its title only if it is truly the best; the story must be better.' + chr(10) + prior) if prior else ''}

DOSSIER
{dossier}""")
        return self.stage("01_angles", Angles, gen)

    def score_angles(self, angles: Angles, dossier: str) -> AngleScores:
        listing = "\n\n".join(a.model_dump_json(indent=1) for a in angles.angles)
        sys = ("You are a ruthless YouTube development executive who has greenlit hundreds of explainers and "
               "watched the retention curves come back. Score every pitch 1-10 on each criterion. Use the whole "
               "range; a 7 is good, a 9 is rare. 'supportable' means the dossier can deliver the promise without "
               "stretching a fact; punish pitches that would need claims the dossier lacks. 'freshness' punishes a "
               "premise already owned by a big channel or a slop cluster (see the market notes); 'people' rewards a "
               "person, rivalry or named actor under pressure."
               + (f"\n\nMARKET NOTES (saturation check)\n{self.cfg.market}" if self.cfg.market else ""))

        def critic(m: str, i: int):
            return lambda: self.call(agent=f"angles.score{i}", schema=AngleScores, model=m, effort="medium", system=sys,
                                     prompt=f"PITCHES\n{listing}\n\nDOSSIER (for 'supportable')\n{dossier}")

        def run():
            res = self.parallel([critic(m, i) for i, m in enumerate(self.cfg.models["angle_critics"])])
            # keep each critic's scores; the mean is computed in tournament()
            merged = [s for r in res for s in r.scores]
            return AngleScores(scores=merged)
        return self.stage("02_angle_scores", AngleScores, run)

    WEIGHTS = {"surprise": 1.2, "stakes": 1.0, "central_question": 1.2, "visualisability": 0.8, "takeaway": 1.0,
               "packaging": 1.2, "supportable": 1.0, "freshness": 1.4, "people": 1.1}

    def rubric(self, scores: AngleScores) -> dict[str, float]:
        acc: dict[str, list[float]] = {}
        for s in scores.scores:
            v = sum(getattr(s, k) * w for k, w in self.WEIGHTS.items()) / sum(self.WEIGHTS.values())
            acc.setdefault(s.id, []).append(v)
        return {k: round(sum(v) / len(v), 2) for k, v in acc.items()}

    class Tournament(BaseModel):
        shortlist: list[str]
        rubric: dict[str, float]
        matches: list[dict]
        points: dict[str, float]
        winner: str

    def tournament(self, angles: Angles, scores: AngleScores) -> "ScriptEngine.Tournament":
        rub = self.rubric(scores)
        by_id = {a.id: a for a in angles.angles}
        short = [i for i in sorted(rub, key=rub.get, reverse=True) if i in by_id][: self.cfg.shortlist]
        judges = self.cfg.models["pair_judges"]
        sys = ("You are a sharp, impatient YouTube viewer AND a development executive. Two pitches for a video on "
               "the same material. Which one would you click, watch to the end, and send to a friend? You have seen the "
               "big channels' takes on this subject; a premise you've already heard loses. Judge the "
               "packaging, the question, the surprise and what you'd walk away with. Ignore which one is listed "
               "first.")

        def judge(a: str, b: str, k: int):
            def run():
                v = self.call(agent=f"angles.pair.{a}-{b}", schema=PairVerdict, model=judges[k % len(judges)],
                              effort="low", system=sys,
                              prompt=f"PITCH A\n{by_id[a].model_dump_json(indent=1)}\n\n"
                                     f"PITCH B\n{by_id[b].model_dump_json(indent=1)}")
                return {"a": a, "b": b, "judge": judges[k % len(judges)], "winner": a if v.winner == "A" else b,
                        "margin": v.margin, "why": v.reasoning}
            return run

        def run():
            jobs, k = [], 0
            for i in range(len(short)):
                for j in range(i + 1, len(short)):
                    jobs += [judge(short[i], short[j], k), judge(short[j], short[i], k + 1)]  # both orders
                    k += 2
            matches = self.parallel(jobs)
            w = {"slight": 0.6, "clear": 0.85, "decisive": 1.0}
            pts = {s: 0.0 for s in short}
            for m in matches:
                pts[m["winner"]] += w.get(m["margin"], 0.8)
            win = max(short, key=lambda s: (pts[s], rub[s]))
            return ScriptEngine.Tournament(shortlist=short, rubric=rub, matches=matches,
                                           points={k: round(v, 2) for k, v in pts.items()}, winner=win)
        return self.stage("03_tournament", ScriptEngine.Tournament, run)

    # ---- 2. story bible

    def bible(self, dossier: str, angles: Angles, tour: "ScriptEngine.Tournament", scores: AngleScores) -> StoryBible:
        by_id = {a.id: a for a in angles.angles}
        win = by_id[tour.winner]
        others = [by_id[i] for i in sorted(tour.points, key=tour.points.get, reverse=True) if i != tour.winner][:3]
        notes = "\n".join(f"- {s.reasons}" for s in scores.scores if s.id == tour.winner)
        why = "\n".join(f"- vs {m['b'] if m['winner'] == m['a'] else m['a']}: {m['why']}"
                        for m in tour.matches if m["winner"] == tour.winner)[:3000]

        def run():
            return self.call(agent="bible", schema=StoryBible, role="writer", effort=self.cfg.writer_effort,
                             system=self.writer_system(),
                             prompt=f"""Write the story bible for this video. It is the contract every later pass is held to.

THE WINNING ANGLE
{win.model_dump_json(indent=1)}

What the critics said about it:
{notes}
Why it beat the others:
{why}

RUNNERS-UP (steal their best details, questions or images if they serve the winner; do not merge angles)
{chr(10).join(o.model_dump_json(indent=1) for o in others)}

Decide the runtime the story earns, within the house runtime rules in the craft block (mid-roll ads need
eight minutes or more). Fill length with story: scenes, people with wants, the antagonist's argument, the
consequences; never with more mechanism or padding. Count the turns that are genuinely surprising. The
narrator speaks at {self.craft.wpm} words a minute. Turns need target times that fit that runtime and the
re-hook clock (something turns at least every {int(self.craft.max_turn_gap_s)} seconds). The takeaway is
something the viewer can now see or notice, told by a storyteller, never advice. Plan ONE spine diagram that
is built in act 1 and modified in every act after (never redrawn), with a token per actor; every act's
visual idea grows out of the spine's state.
{('VISUAL BRIEF' + chr(10) + self.cfg.visual_brief) if self.cfg.visual_brief else ''}

DOSSIER
{dossier}""")
        return self.stage("04_bible", StoryBible, run)

    def bible_md(self, b: StoryBible) -> str:
        L = [f"# Story bible: {b.title}", "", f"**Thumbnail:** {b.thumbnail}", "",
             f"**Runtime:** {b.runtime_minutes} min. {b.runtime_rationale}", "",
             f"**Central question:** {b.central_question}", "", f"**Narrator:** {b.narrator}", "",
             "## Characters", *[f"- **{c.name}** ({c.kind}). Wants: {c.want}. {c.obstacle_or_argument}" for c in b.characters],
             "", f"## Stakes\n{b.stakes}", "", "## Turns",
             *[f"- **{t.id} @ {t.at}**: {t.reveal} *(reframes: {t.why_it_reframes})*" for t in b.turns],
             "", "## Loops", *[f"- **{lp.id}** {lp.opens_at} → {lp.closes_at}: {lp.question}" for lp in b.loops],
             "", f"## Payoff\n{b.payoff}", "", f"## Takeaway\n{b.takeaway}", "", "## Motifs",
             *[f"- **{m.motif}**: " + "; ".join(m.appearances) for m in b.motifs], "", "## Acts"]
        for a in b.acts:
            L += [f"### {a.name} ({a.span})", a.purpose, "", *[f"- {x}" for x in a.beats], "",
                  f"**Visual idea:** {a.visual_idea}", ""]
        L += [f"## Spine: {b.spine.name}", b.spine.grammar, "", "Tokens: " + "; ".join(b.spine.tokens), "",
              *[f"- **{x.act}**: {x.state}" for x in b.spine.states], ""]
        L += [f"## Cold open\n{b.cold_open}", "", f"## Ending\n{b.ending}", "", "## Facts to feature",
              *[f"- {f.fact} → {f.treatment}" for f in b.facts_to_feature], "", "## Left out on purpose",
              *[f"- {x}" for x in b.facts_to_leave_out]]
        return "\n".join(L)

    # ---- 3. draft and punch-up passes

    def target_words(self, b: StoryBible) -> int:
        return int(b.runtime_minutes * self.craft.wpm)

    def draft(self, dossier: str, b: StoryBible) -> Draft:
        tw = self.target_words(b)

        def run():
            return self.call(agent="draft", schema=Draft, role="writer", effort=self.cfg.writer_effort,
                             system=self.writer_system(),
                             prompt=f"""Write the full narration from this story bible. About {tw} words ({b.runtime_minutes} minutes at
{self.craft.wpm} wpm), within 10%.

Hit every turn near its target time, open and close the loops as planned, and make the takeaway land. Use the
narrator persona in the bible: a person, not a voice-over. Write scenes, not summaries: a room, a document, a
decision, the viewer in a seat. Every paragraph should earn the next. If a line could appear in any other
video about any other company, rewrite it.

{MARKUP}

STORY BIBLE
{b.model_dump_json(indent=1)}

DOSSIER
{dossier}""")
        return self.stage("05_draft", Draft, run)

    PASSES = {
        "specificity": """SPECIFICITY. Find every line that is abstract, generic or summarised, and make it concrete from the
dossier: a named person or document, a short verbatim quote from a filing (then translate it), an exact date,
an object we can see. Make the big numbers tangible: per member, per day, per dollar, against something the
viewer knows; do the arithmetic exactly and only from dossier figures. Replace any claim the dossier can't
support. Do not add facts for their own sake: one vivid detail beats three accurate ones.""",
        "voice": """VOICE. Make the narrator a person. Read every line asking "would the narrator in the bible say it
like this?" Cut press-release language, filler transitions and anything that sounds like a generic YouTube
explainer or an AI. Add the dry wit the bible promises: understatement, deadpan juxtaposition, plain-English
translation of corporate euphemism, about once a minute, never forced, never a wink. Allow the narrator one or
two opinions the evidence has earned. Kill every cliche on the banned list and every 'Not X. Not Y.' after
the first.""",
        "rhythm": """RHYTHM, FOR THE EAR. Read it aloud in your head at the narrator's pace. Vary sentence length; land
points with a short line after a long one; never more than three fragments in a row; no sentence a listener
can't follow without seeing it; one big number per sentence, and never three figures in ten seconds. Cut
throat-clearing and anything that repeats what was just said. Vary how paragraphs end (not every one on a
two-word button). Hold the runtime: no longer than the target, cut the weakest lines first.""",
        "loops": """LOOPS AND TURNS. Check the architecture against the bible. The cold open confirms the title's promise
and opens L1 by ~0:15, raises the stakes by ~0:30, and ends with [[/hook]]. Every turn lands near its target
time and is a real reframe, connected by "but" or "therefore", never "and then". Something turns at least every
45 seconds. Loops close in order; L1 closes last with the payoff in one line; the takeaway lands; the last
line calls back to the opening image, changed. Make sure the markers are where the moments are, and fix
the structure, not just the tags.""",
    }

    def punch_up(self, dossier: str, b: StoryBible, marked: str, axis: str, i: int) -> Revision:
        tw = self.target_words(b)

        def run():
            d = self.diag(marked)
            return self.call(agent=f"pass.{axis}", schema=Revision, role="writer", effort=self.cfg.pass_effort,
                             system=self.writer_system(),
                             prompt=f"""Punch-up pass {i}: {self.PASSES[axis]}

Rules for every pass: change only what improves this axis; keep the best lines exactly as they are; never
flatten a line that has life in it; keep every marker meaningful; stay within 10% of {tw} words; never add
a fact that is not in the dossier.

MEASURED IN CODE (fix what belongs to this pass)
{d.report()}

{MARKUP}

STORY BIBLE (summary)
Central question: {b.central_question}
Turns: {'; '.join(f'{t.id}@{t.at} {t.reveal}' for t in b.turns)}
Payoff: {b.payoff}
Takeaway: {b.takeaway}
Narrator: {b.narrator}

THE SCRIPT
{marked}

DOSSIER
{dossier if axis == "specificity" else self.short(dossier)}""")
        return self.stage(f"06_pass{i}_{axis}", Revision, run)

    # ---- 4. hook tournament

    class HookResult(BaseModel):
        candidates: list[str]
        lenses: list[str]
        votes: list[dict]
        scores: list[float]
        winner: int

    def hook_tournament(self, dossier: str, b: StoryBible, marked: str) -> "ScriptEngine.HookResult":
        if "[[/hook]]" not in marked:
            return ScriptEngine.HookResult(candidates=[marked], lenses=["current"], votes=[], scores=[1.0], winner=0)
        head, rest = marked.split("[[/hook]]", 1)

        def run():
            opts = self.call(agent="hook.options", schema=HookOptions, role="writer", effort=self.cfg.pass_effort,
                             system=self.writer_system(),
                             prompt=f"""The first thirty seconds decide whether anyone hears the rest. Here is the current cold open
and the script that follows it. Write {self.cfg.hook_options} alternative cold opens, each through a different
lens (in medias res; the document read like a confession; the viewer in the seat; the single strangest true
number; the quiet understated line; the ending first). Each must confirm the title's promise
("{b.title}" / thumbnail: {b.thumbnail}) within ~15 seconds, open L1 ([[open:L1]]), raise the stakes by ~30
seconds, flow straight into the next line of the script, keep any loop or turn markers the rest depends on,
and end with [[/hook]]. Same length as the current one or shorter. Dossier facts only.

CURRENT COLD OPEN
{head}[[/hook]]

WHAT FOLLOWS (first part)
{rest[:2500]}

DOSSIER
{self.short(dossier)}""")
            cands = [head.strip()] + [o.text.split("[[/hook]]")[0].strip() for o in opts.options]
            lenses = ["current"] + [o.lens for o in opts.options]
            order = list(range(len(cands)))
            follow = T.spoken(rest)[:600]
            votes = []

            def vote(p: int):
                perm = order[:]
                random.Random(self.cfg.seed + p).shuffle(perm)
                listing = "\n\n".join(f"CANDIDATE {k + 1}\n{T.spoken(cands[c])}" for k, c in enumerate(perm))

                def go():
                    v = self.call(agent=f"hook.vote{p}", schema=HookVote,
                                  model=self.cfg.models["panel"][p % len(self.cfg.models["panel"])], effort="low",
                                  system=self.persona_system(p, b),
                                  prompt=f"You clicked the video. These are {len(cands)} possible openings (you hear "
                                         f"them, about thirty seconds each). Each continues into: \"{follow}...\"\n\n"
                                         f"{listing}\n\nRank them (candidate numbers, best first) and give, for each "
                                         f"in the order shown, the probability you keep watching past it.")
                    return {"persona": p, "perm": perm, "ranking": [perm[r - 1] for r in v.ranking if 1 <= r <= len(perm)],
                            "keep": {perm[k]: v.keep_watching[k] for k in range(min(len(perm), len(v.keep_watching)))},
                            "why": v.reasoning}
                return go
            votes = self.parallel([vote(p) for p in range(len(self.personas))])
            n = len(cands)
            score = []
            for c in range(n):
                keep = [v["keep"].get(c, v["keep"].get(str(c), 0.0)) for v in votes]
                borda = [(n - 1 - v["ranking"].index(c)) / (n - 1) if c in v["ranking"] else 0 for v in votes]
                score.append(round(0.6 * sum(keep) / len(keep) + 0.4 * sum(borda) / len(borda), 3))
            win = max(range(n), key=lambda c: (score[c], c == 0))
            return ScriptEngine.HookResult(candidates=cands, lenses=lenses, votes=votes, scores=score, winner=win)
        return self.stage("07_hook", ScriptEngine.HookResult, run)

    # ---- 5. the bored-viewer panel

    def persona_system(self, p: int, b: StoryBible) -> str:
        return (f"You are a real YouTube viewer, not an assistant. Stay in character.\n\nWHO YOU ARE\n{self.personas[p]}\n\n"
                f"You clicked a video titled \"{b.title}\" (thumbnail: {b.thumbnail}). The recommended sidebar is "
                "full of other good videos and leaving costs you nothing. You HEAR the narration; you don't read it. "
                "Be honest, not polite: most videos lose half their audience, and you leave the moment your attention "
                "goes, not at the end of a paragraph."
                + ("\n\nWhen you'd leave or nearly leave, give one exit code:\n" + "\n".join(self.craft.exit_codes)
                   if self.craft.exit_codes else ""))

    class PanelRound(BaseModel):
        round: int
        chunks: list[dict]
        reads: list[dict]
        curve: list[float]
        end_retention: float
        failing: list[str]
        passed: bool
        rubric: dict | None = None

    def rubric_check(self, r: int, b: StoryBible, marked: str, pr: "ScriptEngine.PanelRound") -> dict | None:
        """The house critic rubric (critic_rubric) scored by a critic of another family, with the house pass rule."""
        if not self.craft.rubric:
            return None
        dims = "\n".join(f"- {d['id']}: {d.get('ask', '')}" for d in self.craft.rubric)

        def run():
            from .schemas import RubricScores
            return self.call(agent=f"rubric.r{r}", schema=RubricScores, model=self.cfg.models["rubric"], effort="medium",
                             system="You are the channel's hardest editor. Score the narration as heard, 1-10 per "
                                    "dimension; a 7 is good, a 9 is rare. One score per dimension id.",
                             prompt=f"Title: {b.title} | thumbnail: {b.thumbnail}\n\nDIMENSIONS\n{dims}\n\nNARRATION\n"
                                    f"{T.spoken(marked)}")
        from .schemas import RubricScores
        rs = self.stage(f"08_rubric_r{r}", RubricScores, run)
        scores = {x.id: x.score for x in rs.scores}
        for d in self.craft.rubric:
            scores.setdefault(d["id"], 5)
        minutes = max(0.5, len(T.spoken(marked).split()) / self.craft.wpm)
        exits = sum(x["flags"] for x in pr.chunks) / max(1, len(self.personas)) / (minutes / 3)
        tot = self.craft.rubric_total(scores, exits) or {}
        return {"scores": scores, "why": {x.id: x.why for x in rs.scores}, "weakest_moment": rs.weakest_moment,
                "exits_per_3_min": round(exits, 2), **tot}

    def panel_round(self, r: int, b: StoryBible, marked: str) -> "ScriptEngine.PanelRound":
        chunks = T.chunk(marked, self.craft.wpm, self.cfg.chunk_seconds)
        listing = "\n\n".join(f"{c.id} [{T.mmss(c.start)}-{T.mmss(c.end)}]\n{c.spoken}" for c in chunks)
        ids = [c.id for c in chunks]

        def read(p: int):
            return lambda: self.call(agent=f"panel.r{r}.p{p}", schema=PersonaRead,
                                     model=self.cfg.models["panel"][p % len(self.cfg.models["panel"])], effort="low",
                                     system=self.persona_system(p, b),
                                     prompt=f"Here is the narration, in about-20-second chunks, in order. React to each "
                                            f"chunk as you hear it, given everything before it. One entry per chunk id "
                                            f"({', '.join(ids)}).\n\n{listing}")

        def run():
            reads = self.parallel([read(p) for p in range(len(self.personas))])
            return self.aggregate(r, chunks, reads)
        return self.stage(f"08_panel_r{r}", ScriptEngine.PanelRound, run)

    def aggregate(self, r: int, chunks: list[T.Chunk], reads: list[PersonaRead]) -> "ScriptEngine.PanelRound":
        rows, alive, curve = [], 1.0, []  # noqa: E501
        n = len(reads)
        for c in chunks:
            got = [cr for rd in reads for cr in rd.chunks if cr.id == c.id]
            if not got:
                got = []
            h = [max(x.p_leave, 0.5 if x.click_away else 0.0) for x in got] or [0.0]
            hazard = sum(h) / len(h)
            mean = lambda k: round(sum(getattr(x, k) for x in got) / len(got), 2) if got else 0.0
            flags = sum(x.click_away for x in got)
            alive *= 1 - hazard
            curve.append(round(alive, 3))
            row = {"id": c.id, "start": T.mmss(c.start), "end": T.mmss(c.end), "hazard": round(hazard, 3),
                   "curiosity": mean("curiosity"), "clarity": mean("clarity"), "boredom": mean("boredom"),
                   "flags": flags, "reasons": [x.reason for x in got if x.click_away or x.boredom >= 6 or x.p_leave >= 0.15],
                   "reactions": [x.reaction for x in got],
                   "codes": sorted({x.code.split(":")[0].strip() for x in got if x.code.strip()})}
            row["fails"] = (row["boredom"] > self.cfg.max_chunk_boredom or (n and flags / n >= self.cfg.max_flags_share)
                            or hazard > 0.12)
            rows.append(row)
        failing = [x["id"] for x in sorted(rows, key=lambda x: -(2 * x["hazard"] + x["boredom"] / 10 - x["curiosity"] / 20
                                                                 + (x["flags"] / n if n else 0))) if x["fails"]]
        end = curve[-1] if curve else 0.0
        return ScriptEngine.PanelRound(
            round=r, chunks=rows, curve=curve, end_retention=end, failing=failing,
            passed=not failing and end >= self.cfg.min_end_retention,
            reads=[{"persona": self.personas[i][:40], "got_out_of_it": rd.got_out_of_it, "best": rd.best_moment,
                    "worst": rd.worst_moment, "recommend": rd.would_recommend} for i, rd in enumerate(reads)])

    def rewrite_chunks(self, dossier: str, b: StoryBible, marked: str, pr: "ScriptEngine.PanelRound") -> str:
        chunks = T.chunk(marked, self.craft.wpm, self.cfg.chunk_seconds)
        worst = pr.failing[: self.cfg.max_rewrites]
        if not worst:  # passed on flags but not on end retention: take the highest-hazard chunks
            worst = [x["id"] for x in sorted(pr.chunks, key=lambda x: -x["hazard"])][: max(2, self.cfg.max_rewrites // 2)]
        info = {x["id"]: x for x in pr.chunks}
        brief = "\n\n".join(
            f"{cid} [{info[cid]['start']}-{info[cid]['end']}] hazard {info[cid]['hazard']}, boredom {info[cid]['boredom']}, "
            f"curiosity {info[cid]['curiosity']}, {info[cid]['flags']} would click away.\nWhat the panel said: "
            + " | ".join(info[cid]["reasons"] or info[cid]["reactions"]) for cid in worst)
        whole = "\n\n".join(f"<<{c.id}>>\n{c.marked}" for c in chunks)
        if pr.rubric:
            brief += (f"\n\nThe editor's rubric: weighted {pr.rubric.get('total')}, weakest dimension "
                      f"'{pr.rubric.get('weakest')}' ({pr.rubric['why'].get(pr.rubric.get('weakest'), '')}). "
                      f"Weakest moment: {pr.rubric.get('weakest_moment')}")

        def run():
            return self.call(agent=f"rewrite.r{pr.round}", schema=ChunkRewrites, role="writer",
                             effort=self.cfg.pass_effort, system=self.writer_system(),
                             prompt=f"""A panel of real-viewer personas heard the script. These chunks lost them:

{brief}

Rewrite ONLY those chunks ({', '.join(worst)}). Diagnose the cause first (no question open? a number dump? a
line they already knew? lost the thread by ear? a cliche? no stakes?), then fix the cause, not the symptom:
cut, reorder, open a question, add a concrete scene, turn the fact into a decision, or simply say it better.
Each rewrite must connect to the chunk before and after it, keep the markers it contains (or move them with
the moment), stay about the same length or shorter, and use dossier facts only.

{MARKUP}

THE SCRIPT, BY CHUNK
{whole}

STORY BIBLE: central question: {b.central_question} | payoff: {b.payoff} | takeaway: {b.takeaway}

DOSSIER
{self.short(dossier)}""")
        rw = self.stage(f"09_rewrite_r{pr.round}", ChunkRewrites, run)
        by = {x.id: x.text for x in rw.rewrites if x.id in {c.id for c in chunks}}
        for c in chunks:
            if c.id in by:
                c.marked = by[c.id].strip()
        return T.join_chunks(chunks)

    # ---- 5b. house lint, a hard gate

    def lint_gate(self, dossier: str, marked: str, tag: str) -> tuple[str, list[str]]:
        log_: list[str] = []
        for k in range(self.cfg.lint_rounds):
            lt = self.craft.lint(T.spoken(marked))
            if not lt["hard"]:
                break
            ss = T.sentences(T.spoken(marked))

            def run():
                return self.call(agent=f"lint.{tag}{k}", schema=SentenceFixes, role="writer", effort="low",
                                 system=self.writer_system(),
                                 prompt=f"""The house lint blocks this script:
{chr(10).join('- ' + x for x in lt['hard'])}

Rewrite only the sentences that cause these hits (a banned phrase, or the pattern beyond its allowed count:
keep the single best instance and rewrite the others). Same facts, same voice, plain statements with a turn
instead of the tic. Do not touch other sentences. id = the sentence number; text = the new sentence(s).

{numbered(ss)}""")
            fx = self.stage(f"10_lint_{tag}{k}", SentenceFixes, run)
            for f in fx.fixes:
                try:
                    i = int(f.id.strip("[] "))
                except ValueError:
                    continue
                if 0 <= i < len(ss) and f.text.strip() and f.text.strip() != ss[i]:
                    m2 = replace_sentence(marked, ss[i], f.text.strip())
                    if m2 != marked:
                        log_.append(f"- [{i}] {ss[i]} → {f.text.strip()}")
                        marked = m2
        return marked, log_

    # ---- 6. fact gate

    def fact_gate(self, dossier: str, marked: str, k: int | str, effort: str = "medium") -> FactReport:
        ss = T.sentences(T.spoken(marked))

        def run():
            return self.call(agent=f"facts.gate{k}", schema=FactReport, role="facts", effort=effort,
                             system="You are the fact-checker at a documentary channel with a reputation to lose. You "
                                    "check narration against the research dossier and nothing else. You are strict "
                                    "about numbers, dates, attributions, causality and implied claims, and the "
                                    "dossier's 'Do NOT say' list. You are not a style editor.",
                             prompt=f"""Extract every factual claim in this narration (including implied ones: causality, 'first',
'only', 'worth more than', who said what). For each, give the sentence number, the status and the dossier
source (section + a short verbatim quote):
- supported: the dossier states it (rounding the way people speak is fine)
- derived: our exact arithmetic on dossier figures (show it in the note)
- inference: a reasonable interpretation the dossier does not state; flag it, keep it only if the line signals it
- unsupported: not in the dossier
- contradicted: the dossier says otherwise, or it breaks the 'Do NOT say' list
For unsupported and contradicted, write the corrected sentence in 'fix' (spoken form, numbers in words), as
close to the original as the truth allows; if the corrected sentence would only repeat a neighbour or say
nothing, write DELETE. Jokes, metaphors and opinions are not claims unless they smuggle
in a fact.

NARRATION (numbered sentences)
{numbered(ss)}

DOSSIER
{dossier}""")
        return self.stage(f"10_facts{k}", FactReport, run)

    def apply_fixes(self, marked: str, rep: FactReport) -> tuple[str, list[str]]:
        ss = T.sentences(T.spoken(marked))
        done = []
        for c in rep.claims:
            if c.status in ("unsupported", "contradicted") and c.fix.strip() and 0 <= c.sentence < len(ss):
                old = ss[c.sentence]
                new = "" if c.fix.strip().strip(".").upper() == "DELETE" else c.fix.strip()
                if old != new:
                    m2 = replace_sentence(marked, old, new)
                    if m2 != marked:
                        marked = m2
                        done.append(f"[{c.sentence}] {old} → {new}")
                        self.known_fixes.append((old, new))
                        ss[c.sentence] = new
        return marked, done

    # ---- 7. display text

    def spell_digits(self, final: str) -> str:
        if not re.search(r"[\d$%]", final):
            return final
        ss = T.sentences(final)
        bad = [i for i, s in enumerate(ss) if re.search(r"[\d$%]", s)]
        r = self.call(agent="display.spell", schema=SentenceFixes, role="display", effort="low",
                      system="You rewrite sentences for a text-to-speech narrator.",
                      prompt="Rewrite each sentence with every number, symbol and date spelled out exactly as a narrator "
                             "says it ('about twenty-two billion dollars', 'nineteen eighty-one', 'fifty percent'). "
                             "Change nothing else. id = the sentence number.\n\n" + numbered([ss[i] for i in bad]))
        for f in r.fixes:
            try:
                k = bad[int(f.id.strip("[] "))]
            except (ValueError, IndexError):
                continue
            final = final.replace(ss[k], f.text.strip(), 1)
        return final

    def display(self, final: str, name: str = "11_display") -> str:
        spoken_paras = [T.sentences(p) for p in final.split("\n\n")]
        flat = [s for p in spoken_paras for s in p]

        def run():
            return self.call(agent="display", schema=DisplayLines, role="display", effort="low",
                             system="You prepare on-screen captions for a documentary.",
                             prompt=f"""Rewrite each sentence for reading, not hearing: numbers as numerals with units the
way a newspaper writes them ("$22 billion", "$11.5 billion", "1981", "50%", "2¢", "July 2025", "one in seven"
may stay in words). Change NOTHING else: same words, same order, same punctuation, one output line per input
line ({len(flat)} lines). Keep every punctuation mark exactly where it is, quotes included: captions are
timed sentence by sentence, so the sentence breaks must not move.

{numbered(flat)}""")
        dl = self.stage(name, DisplayLines, run)
        import difflib
        key = lambda s: [re.sub(r"[^a-z]", "", w.lower()) for w in s.split() if re.sub(r"[^a-z]", "", w.lower())]
        out, k = [], 0
        for para in spoken_paras:
            row = []
            for s in para:
                d = dl.lines[k].strip() if k < len(dl.lines) else s
                ok = (len(T.sentences(d)) == len(T.sentences(s))
                      and difflib.SequenceMatcher(None, key(s), key(d)).ratio() >= 0.5)
                if not ok:
                    self.notes.append(f"display sentence {k} fell back to the spoken text")
                    d = s
                row.append(d)
                k += 1
            out.append(" ".join(row))
        disp = "\n\n".join(out)
        assert len(T.sentences(disp)) == len(T.sentences(final)), "display/spoken sentence counts differ"
        return disp

    # ---- 8. blind A/B

    class ABResult(BaseModel):
        verdicts: list[dict]
        wins_new: int
        wins_old: int

    def ab(self, old: str, new: str, b: StoryBible, topic: str, name: str = "12_ab") -> "ScriptEngine.ABResult":
        def judge(i: int, m: str):
            def go():
                flip = random.Random(self.cfg.seed * 101 + i).random() < 0.5
                one, two = (new, old) if flip else (old, new)
                v = self.call(agent=f"ab.judge{i}", schema=ABVerdict, model=m, effort="medium",
                              system="You are a senior YouTube editor who has studied thousands of retention curves, "
                                     "and also a demanding viewer. You compare two narration scripts for a video on the "
                                     "same material. You hear them, you don't read them. Judge value per minute: do not "
                                     "reward length, and do not reward a script for being shorter either.",
                              prompt=f"Topic: {topic}\n\nSCRIPT 1 ({len(one.split())} words)\n{one}\n\n"
                                     f"SCRIPT 2 ({len(two.split())} words)\n{two}\n\nWhich would more viewers watch to "
                                     "the end, enjoy, and come away from with something worth having? Judge each "
                                     "criterion, estimate end-of-video retention for each, then pick overall.")
                new_is = "1" if flip else "2"
                pick = lambda x: "tie" if x == "tie" else ("new" if x == new_is else "old")
                return {"judge": m, "order": "new first" if flip else "old first", "overall": pick(v.overall),
                        "confidence": v.confidence,
                        "criteria": {k: pick(getattr(v, k)) for k in ("entertaining", "clarity_for_the_ear", "takeaway",
                                                                       "originality", "trust")},
                        "retention_new": v.retention_1 if flip else v.retention_2,
                        "retention_old": v.retention_2 if flip else v.retention_1, "reasoning": v.reasoning}
            return go

        def run():
            vs = self.parallel([judge(i, m) for i, m in enumerate(self.cfg.models["ab_judges"])])
            return ScriptEngine.ABResult(verdicts=vs, wins_new=sum(v["overall"] == "new" for v in vs),
                                         wins_old=sum(v["overall"] == "old" for v in vs))
        return self.stage(name, ScriptEngine.ABResult, run)

    # ---- the whole room

    def run(self, dossier: str, *, prior_angle: str = "", old_script: str | None = None, topic: str = "") -> dict:
        res: dict = {}
        angles = self.angles(dossier, prior_angle)
        scores = self.score_angles(angles, dossier)
        tour = self.tournament(angles, scores)
        self.write("angles.md", self.angles_md(angles, scores, tour))
        b = self.bible(dossier, angles, tour, scores)
        self.write("story_bible.md", self.bible_md(b))
        res["bible"] = b

        d = self.draft(dossier, b)
        marked = d.script
        self.write("drafts/00_draft.txt", marked)
        diags = [("draft", self.diag(marked))]
        for i, axis in enumerate(("specificity", "voice", "rhythm", "loops"), 1):
            rv = self.punch_up(dossier, b, marked, axis, i)
            marked = rv.script
            self.write(f"drafts/0{i}_{axis}.txt", marked)
            self.write(f"drafts/0{i}_{axis}_changes.md", "\n".join(f"- {c}" for c in rv.changes))
            diags.append((axis, self.diag(marked)))

        hk = self.hook_tournament(dossier, b, marked)
        if hk.winner != 0 and "[[/hook]]" in marked:
            new_head = hk.candidates[hk.winner]
            heads = [ln for ln in hk.candidates[0].splitlines() if T.is_heading(ln)]
            if heads and not T.is_heading(new_head.lstrip().splitlines()[0]):
                new_head = heads[0] + "\n" + new_head  # keep the act heading the alternatives leave out
            marked = new_head + " [[/hook]]" + marked.split("[[/hook]]", 1)[1]
        self.write("hook_tournament.md", self.hook_md(hk))
        self.write("drafts/05_hook.txt", marked)
        diags.append(("hook", self.diag(marked)))

        rounds, versions = [], []
        for r in range(self.cfg.panel_rounds):
            pr = self.panel_round(r, b, marked)
            pr.rubric = self.rubric_check(r, b, marked, pr)
            if pr.rubric and pr.rubric.get("passed") is False:
                pr.passed = False
            rounds.append(pr)
            rub = (pr.rubric or {}).get("total", 7.5)
            versions.append((pr.end_retention - 0.02 * len(pr.failing) + 0.05 * (rub - 7.5), marked))
            if pr.passed or r == self.cfg.panel_rounds - 1:
                break
            marked = self.rewrite_chunks(dossier, b, marked, pr)
            self.write(f"drafts/06_panel_r{r + 1}.txt", marked)
        best = max(range(len(versions)), key=lambda i: versions[i][0])
        marked = versions[best][1]
        self.notes.append(f"panel: kept the version scored in round {best} "
                          f"(end retention {rounds[best].end_retention}, {len(rounds[best].failing)} failing chunks)")
        self.write("panel.md", self.panel_md(rounds, best))

        marked, lint_log = self.lint_gate(dossier, marked, "a")
        fixes_all = []
        reps = []
        for k in range(2):
            rep = self.fact_gate(dossier, marked, k)
            reps.append(rep)
            marked, fixes = self.apply_fixes(marked, rep)
            fixes_all += fixes
            if not fixes:
                break
        if fixes_all:  # the fact fixes may reintroduce a tic: lint again, then check facts once more
            marked, more = self.lint_gate(dossier, marked, "b")
            lint_log += more
            rep = self.fact_gate(dossier, marked, len(reps))
            reps.append(rep)
            # the last check's own corrections are applied too (not re-checked): never ship a known error
            marked, last = self.apply_fixes(marked, rep)
            fixes_all += [f"{x} (from the last check, applied without a further check)" for x in last]
        lint_final = self.craft.lint(T.spoken(marked))
        self.write("lint.md", "# House lint (studio.craft.lint): a hard gate on banned phrases and patterns\n\n"
                   + "\n".join(lint_log or ["- no fixes needed"]) + "\n\n## Final\n"
                   + ("\n".join(f"- {x}" for x in lint_final["problems"]) or "- clean")
                   + f"\n\nRhythm: {lint_final.get('rhythm', {})}")
        if lint_final["hard"]:
            self.notes.append(f"house lint still fails after {self.cfg.lint_rounds} fix rounds: {lint_final['hard']}")
        self.write("facts.md", self.facts_md(reps[-1], fixes_all))
        diags.append(("final", self.diag(marked)))

        final = self.spell_digits(T.spoken(marked))
        self.write("final_marked.txt", marked)
        self.write("final.txt", final)
        disp = self.display(final)
        self.write("final_display.txt", disp)
        tr = self.reader.read(final, self.out)
        res["table_read"] = tr

        ab = None
        abs_: list = []
        if old_script:
            ab = self.ab(old_script, final, b, topic or b.title)
            abs_.append(ab)
            self.write("ab.md", self.ab_md(ab))
            k = 0
            while ab.wins_new * 2 < len(ab.verdicts) and k < self.cfg.ab_revisions:
                k += 1
                try:
                    m2, f2, d2, ab2, fixes2 = self.revise_from_ab(dossier, b, marked, ab, rounds[best], old_script,
                                                                  topic or b.title, k)
                except BudgetExceeded as e:
                    self.notes.append(f"A/B revision {k} stopped by the budget: {e}")
                    break
                abs_.append(ab2)
                self.write(f"revisions/r{k}_final.txt", f2)
                self.write(f"revisions/r{k}_final_marked.txt", m2)
                self.write(f"revisions/r{k}_fact_fixes.md", "\n".join(f"- {x}" for x in fixes2) or "- none")
                self.write(f"revisions/r{k}_ab.md", self.ab_md(ab2))
                if ab2.wins_new >= ab.wins_new:  # the revision is the final unless the judges liked it less
                    self.write("revisions/r0_final.txt", final)
                    marked, final, disp, ab = m2, f2, d2, ab2
                    self.write("final_marked.txt", marked)
                    self.write("final.txt", final)
                    self.write("final_display.txt", disp)
                    self.notes.append(f"A/B revision {k} replaced the final (new {ab2.wins_new} : old {ab2.wins_old}); "
                                      f"its fact gate is revisions/r{k}_facts.md (facts.md and panel.md describe "
                                      f"revisions/r0_final.txt); ties go to the revision, which answers the judges")
                else:
                    self.notes.append(f"A/B revision {k} scored worse (new {ab2.wins_new}); kept the earlier final")
            self.write("ab.md", "\n\n".join(self.ab_md(x).replace("# Blind A/B", f"# Blind A/B, round {i}")
                                              for i, x in enumerate(abs_)))
            res["ab_rounds"] = abs_
            tr = self.reader.read(final, self.out)
            res["table_read"] = tr
            diags.append(("after A/B revision", self.diag(marked)))
        self.write("diagnostics.md", "\n\n".join(f"## {n}\n{d.report()}" for n, d in diags))
        res.update(lint=lint_final, final=final, display=disp, ab=ab, cost=self.ledger.total, diags=diags, tournament=tour,
                   rounds=rounds, facts=reps[-1], hook=hk, notes=self.notes)
        self.write("README.md", self.summary_md(res))
        return res

    def revise_from_ab(self, dossier: str, b: StoryBible, marked: str, ab: "ScriptEngine.ABResult",
                       pr: "ScriptEngine.PanelRound", old_script: str, topic: str, k: int):
        """Lose, then learn: the judges' reasons (never the rival script) go back to the writer, then the
        revision goes through the house lint, the fact gate and the same blind A/B."""
        why = "\n\n".join(f"Judge {i + 1} ({'preferred the other script' if v['overall'] == 'old' else 'preferred yours'}; "
                           f"criteria: {v['criteria']}):\n{v['reasoning']}" for i, v in enumerate(ab.verdicts))
        worst = "; ".join(f"{x['id']} {x['start']}: " + " | ".join(x["reasons"][:2]) for x in pr.chunks if x["fails"])
        tw = self.target_words(b)

        def run():
            return self.call(agent=f"abrevise.r{k}", schema=Revision, role="writer", effort=self.cfg.pass_effort,
                             system=self.writer_system(),
                             prompt=f"""Three blind judges compared your script with a rival on the same material. Here is what they said.
"Yours" is the script described as longer, denser or more original; you do not get to see the rival.

{why}

The viewer panel's weakest chunks: {worst or 'none flagged'}

Revise the whole script so it wins on what the judges scored against it (entertainment, ease for the ear,
momentum) while keeping what they praised (originality, the takeaway, honesty about sources). Fix causes:
set up every image before you lean on it, give mechanism only the screen time a story beat needs, keep
verbatim filing quotes to the few that land hardest, let people and scenes carry the facts, keep one
question pulling at every moment. Do not pad and do not shrink into a summary: aim for about {int(tw * 0.85)}
words. Same facts, dossier only, same markup.

{MARKUP}

THE SCRIPT
{marked}

STORY BIBLE (summary): question: {b.central_question} | payoff: {b.payoff} | takeaway: {b.takeaway}

DOSSIER
{self.short(dossier)}""")
        rv = self.stage(f"13_abrevise_r{k}", Revision, run)
        m2, _ = self.lint_gate(dossier, rv.script, f"r{k}")
        rep = self.fact_gate(dossier, m2, f"r{k}", effort="low")
        m2, fixes = self.apply_fixes(m2, rep)
        # a sentence an earlier check already corrected stays corrected, even if this check missed it
        for old, new in list(self.known_fixes):
            if old in T.sentences(T.spoken(m2)):
                m3 = replace_sentence(m2, old, new)
                if m3 != m2:
                    m2 = m3
                    fixes.append(f"{old} → {new} (carried over from an earlier fact check)")
        self.write(f"revisions/r{k}_facts.md", self.facts_md(rep, fixes))
        f2 = self.spell_digits(T.spoken(m2))
        d2 = self.display(f2, name=f"11_display_r{k}")
        ab2 = self.ab(old_script, f2, b, topic, name=f"12_ab_r{k}")
        return m2, f2, d2, ab2, fixes

    # ---- reports

    def angles_md(self, angles: Angles, scores: AngleScores, tour: "ScriptEngine.Tournament") -> str:
        L = ["# Angle tournament", "",
             f"{len(angles.angles)} angles, packaging written first. Rubric by {', '.join(self.cfg.models['angle_critics'])} "
             f"(weighted mean of 7 criteria, averaged over critics). Shortlist of {len(tour.shortlist)} played a "
             f"round robin, each pair judged in both orders by {', '.join(self.cfg.models['pair_judges'])}.", "",
             f"**Winner: {tour.winner}**", "", "| id | title | rubric | tournament points |", "|---|---|---|---|"]
        for a in sorted(angles.angles, key=lambda a: -tour.rubric.get(a.id, 0)):
            L.append(f"| {a.id} | {a.title} | {tour.rubric.get(a.id, '')} | {tour.points.get(a.id, '')} |")
        L += ["", "## The angles", ""]
        for a in angles.angles:
            L += [f"### {a.id}. {a.title}", f"*Thumbnail:* {a.thumbnail}", "", a.logline, "",
                  f"- **Question:** {a.central_question}", f"- **Surprise:** {a.surprise}", f"- **Stakes:** {a.stakes}",
                  f"- **Takeaway:** {a.takeaway}", f"- **Visual engine:** {a.visual_engine}",
                  f"- **Cold open:** {a.cold_open}", f"- **Risk:** {a.risk}", "",
                  *[f"> critic: {s.reasons}" for s in scores.scores if s.id == a.id], ""]
        return "\n".join(L)

    def hook_md(self, hk: "ScriptEngine.HookResult") -> str:
        L = ["# Cold-open tournament", "", "Candidate 0 is the cold open after the punch-up passes. Personas heard all "
             "candidates in a shuffled order; score = 0.6 x mean keep-watching + 0.4 x Borda rank.", ""]
        for i, (c, lens) in enumerate(zip(hk.candidates, hk.lenses)):
            L += [f"## {i}. {lens} (score {hk.scores[i] if i < len(hk.scores) else ''}){' WINNER' if i == hk.winner else ''}",
                  "", T.spoken(c), ""]
        L += ["## Votes", *[f"- persona {v['persona']}: {v['why']}" for v in hk.votes]]
        return "\n".join(L)

    def panel_md(self, rounds: list["ScriptEngine.PanelRound"], best: int) -> str:
        L = ["# Bored-viewer panel", "",
             f"{len(self.personas)} personas on {', '.join(self.cfg.models['panel'])} heard the script in ~"
             f"{int(self.cfg.chunk_seconds)} s chunks. Hazard = mean probability of leaving during a chunk (a "
             "click-away flag counts at least 0.5); predicted retention is the product of survivals. These are "
             "simulated viewers: use the curve's shape, not its level, until it is calibrated against real "
             "YouTube Studio retention.", "", "Personas:", *[f"{i}. {p}" for i, p in enumerate(self.personas)], ""]
        for pr in rounds:
            L += [f"## Round {pr.round}{' (kept)' if pr.round == best else ''}: predicted end retention "
                  f"{pr.end_retention:.0%}, {len(pr.failing)} failing chunks, {'PASS' if pr.passed else 'below threshold'}",
                  "", "| chunk | time | retention | hazard | curiosity | clarity | boredom | click-away |",
                  "|---|---|---|---|---|---|---|---|"]
            for x, c in zip(pr.chunks, pr.curve):
                bar = "#" * int(round(c * 20))
                L.append(f"| {x['id']}{' !' if x['fails'] else ''} | {x['start']} | `{bar:<20}` {c:.0%} | {x['hazard']} | "
                         f"{x['curiosity']} | {x['clarity']} | {x['boredom']} | {x['flags']} |")
            if pr.rubric:
                L += ["", f"Editor's rubric ({self.cfg.models['rubric']}): weighted {pr.rubric.get('total')}, "
                          f"{'PASS' if pr.rubric.get('passed') else 'below the house pass rule'}; weakest "
                          f"{pr.rubric.get('weakest')}; exits per 3 min per persona {pr.rubric['exits_per_3_min']}. "
                          + ", ".join(f"{k} {v}" for k, v in pr.rubric["scores"].items())]
            L += ["", "What they'd tell a friend:", *[f"- {rd['persona']}...: {rd['got_out_of_it']} "
                                                     f"(best: {rd['best']}; worst: {rd['worst']}; recommend: {rd['recommend']})"
                                                     for rd in pr.reads], ""]
            for x in pr.chunks:
                if x["fails"]:
                    L.append(f"- **{x['id']}** ({x['start']}) {','.join(x.get('codes', []))}: " + " | ".join(x["reasons"][:4]))
            L.append("")
        return "\n".join(L)

    def facts_md(self, rep: FactReport, fixes: list[str]) -> str:
        from collections import Counter
        cnt = Counter(c.status for c in rep.claims)
        L = ["# Fact gate", "", "Every factual claim in the final narration, checked against the dossier by "
             f"{self.cfg.models['facts']}. " + ", ".join(f"{k}: {v}" for k, v in sorted(cnt.items())), ""]
        if fixes:
            L += ["## Fixed by the gate", *[f"- {f}" for f in fixes], ""]
        L += ["## Claims", "", "| # | status | claim | source / note |", "|---|---|---|---|"]
        for c in rep.claims:
            src = (c.source + (" — " + c.note if c.note else "")).replace("|", "/").replace("\n", " ")
            L.append(f"| {c.sentence} | {c.status} | {c.claim.replace('|', '/')} | {src} |")
        return "\n".join(L)

    def ab_md(self, ab: "ScriptEngine.ABResult") -> str:
        L = ["# Blind A/B: previous final.txt vs the v2 final", "",
             "Three fresh judges from three model families (none of them the writer's), order randomised per judge, "
             "labels hidden (\"script 1\" / \"script 2\").", "",
             f"**New wins {ab.wins_new}, old wins {ab.wins_old}.**", "",
             "| judge | order | overall | confidence | entertaining | ear | takeaway | originality | trust | retention new / old |",
             "|---|---|---|---|---|---|---|---|---|---|"]
        for v in ab.verdicts:
            c = v["criteria"]
            L.append(f"| {v['judge']} | {v['order']} | **{v['overall']}** | {v['confidence']} | {c['entertaining']} | "
                     f"{c['clarity_for_the_ear']} | {c['takeaway']} | {c['originality']} | {c['trust']} | "
                     f"{v['retention_new']:.0%} / {v['retention_old']:.0%} |")
        L += ["", *[f"### {v['judge']}\n{v['reasoning']}\n" for v in ab.verdicts]]
        return "\n".join(L)

    def summary_md(self, res: dict) -> str:
        b: StoryBible = res["bible"]
        tr = res["table_read"]
        fin = res["final"]
        hook_words = int(30 * self.craft.wpm / 60)
        hook = " ".join(fin.split()[:hook_words])
        pr = res["rounds"]
        from collections import Counter
        fc = Counter(c.status for c in res["facts"].claims)
        L = [f"# Script Engine v2: {b.title}", "",
             f"Craft rules: {self.craft.source}. Writer: {self.cfg.models['writer']}. Spend: ${res['cost']:.2f} "
             f"(cap ${self.cfg.budget_usd:.2f}).", "",
             "| file | what |", "|---|---|",
             "| `angles.md` | angles, rubric and pairwise tournament |",
             "| `story_bible.md` | the contract: question, characters, turns, loops, takeaway, motifs, visual idea per act |",
             "| `drafts/` | the draft and each punch-up pass (marked-up), with change notes |",
             "| `hook_tournament.md` | alternative cold opens and the panel vote |",
             "| `panel.md` | the bored-viewer panel: predicted retention per round |",
             "| `facts.md` | every claim mapped to the dossier |",
             "| `final.txt` / `final_display.txt` | spoken (numbers in words) / captions (numerals), same sentences |",
             "| `final_marked.txt` | the final with loop/turn markers and picture cues, for the visual treatment |",
             "| `ab.md` | blind A/B against the previous final |",
             "| `diagnostics.md` | rhythm, loops, re-hook clock, figures, measured in code after each stage |",
             "| `state/`, `costs.jsonl` | every model output and every call's cost |", "",
             f"## Runtime\n{b.runtime_minutes} min planned. {b.runtime_rationale}\n\nFinal: {len(fin.split())} words, "
             f"~{T.mmss(tr.seconds)} ({'measured' if tr.measured else 'estimated'}; {'; '.join(tr.notes)}).", "",
             f"## Hook (first ~30 s)\n> {hook}", "",
             f"## Panel\n" + "\n".join(f"- round {x.round}: predicted end retention {x.end_retention:.0%}, "
                                       f"{len(x.failing)} failing chunks" for x in pr), "",
             f"## Facts\n" + ", ".join(f"{k} {v}" for k, v in sorted(fc.items())), "",
             "## House lint (hard gate)\n" + ("clean" if not res["lint"]["hard"] else "; ".join(res["lint"]["hard"]))
             + (f"\n\nAdvisory: {'; '.join(x for x in res['lint']['problems'] if x not in res['lint']['hard'])}"
                if len(res["lint"]["problems"]) > len(res["lint"]["hard"]) else ""), ""]
        rubs = [(x.round, x.rubric) for x in pr if x.rubric]
        if rubs:
            L += ["## Editor's rubric (house critic_rubric)", *[f"- round {r}: weighted {x.get('total')} "
                                                                 f"({'pass' if x.get('passed') else 'below pass rule'}), "
                                                                 f"weakest {x.get('weakest')}" for r, x in rubs], ""]
        if res.get("ab"):
            L += ["## Blind A/B (see `ab.md`)", *[f"- round {i}: new {x.wins_new} : old {x.wins_old}"
                                                  for i, x in enumerate(res.get("ab_rounds") or [res["ab"]])], ""]
        L += ["## Spend by stage", *[f"- {k}: ${v:.2f}" for k, v in sorted(self.ledger.by_stage().items(), key=lambda x: -x[1])],
              "", "## Notes", *[f"- {n}" for n in res["notes"]]]
        return "\n".join(L)
