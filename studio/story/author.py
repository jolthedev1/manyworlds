"""v4.1: ONE author writes the whole script in one voice, then revises the whole script from critics' notes.

The first live run of v4 lost to the champion 0 of 8. Five writers across seven sequences, stages that edited
prose by many hands (sentence repairs, window rewrites, punch-up, an audit that hedged), and one damaged line per
stage. A single strong author with a rich brief beat the champion's open 8 of 8. So:

- tournaments only CHOOSE the moments (hook, cold open, midpoint, ending); the author adapts the winners;
- the author writes the whole draft in one call, from a brief: the design, the scene list, the curiosity map, the
  winning moments, the craft examples;
- critics (hard checks, the fact audit, the table read, a judge against the champion) write NOTES, never prose;
- the author revises the whole script in a full pass that answers the notes, at most three times;
- every pass goes through harm.check, and a pass that regresses is rejected.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..script_engine import text as T
from . import architect as A
from . import exemplars as EX
from .craft import WRITER_SYSTEM
from .directed import numbered
from .models import AUTHOR_MAX_TOKENS
from .schemas import Architecture, AuthorScript, DirectedScriptV4, SequenceDraft
from .writing import LABELS

REVISION_CRAFT = """HOW YOU REVISE (a full pass over the whole script, in your own voice)
- Read the notes as a showrunner reads a table read: MUST FIX notes are law; SHOULD FIX notes are symptoms, and
  you choose the cure; KEEP notes are what is working, so protect it.
- Fix causes, not sentences. A sag is usually a lecture: turn the exposition paragraph into a scene (a time, a
  place, a person doing something), or cut it and carry the idea in one line inside a scene.
- A fact problem is fixed by CUTTING the claim or by saying only what the record shows. Never by adding
  "reportedly", "by his account", "allegedly" or "it is said": attribution belongs on screen, not in the voice.
- Every question still opens, re-arms and closes on time; every plant still says its anchor word and still pays.
- SHAPE notes are the story-shape checks (studio.story.shape): treat a cold open, an ending, a late contrast or an
  unpaid tease as a structural note (move material, don't patch a sentence); a recap is cut, not reworded.
- Do not grow the script: a revision is usually shorter. Stay inside the word range.
- The first paragraph (the locked hook) stays exactly as it is.
- Then read the whole thing aloud in your head once more, for flow: no sentence may lean on a line you removed."""

AUTHOR_SYSTEM = WRITER_SYSTEM + "\n\n" + REVISION_CRAFT

# The salad-oil critique's systemic rules (docs/audit/critiques/salad_oil_v1.md), as the author reads them. Code
# checks every one (studio.story.shape); only the repetition cap vetoes a pass, the rest come back as SHOULD notes.
SHAPE_RULES = """THE STORY'S SHAPE (code checks each one on your script)
- First 60 words: at least five of a person, a place, a date (a year or month), a physical object, a money
  figure, a question the viewer feels.
- First ~150 words: the design's contrast (both figures) and its mechanism, said plainly. The best material is
  the hook. A secondary account is said with attribution ("later accounts say"), never moved to a list or the end.
- People are the subjects of your sentences; institutions are where it happens.
- Every tease is paid within about 300 words, with something more vivid than the setup; never tease a bare number.
- No recap or restated premise before the last third.
- No phrase of three or more words, no weekday, no figure said more than three times (THIS ONE VETOES A PASS).
- At most two new figures in a paragraph; one canonical value per quantity (the design's), never two totals side
  by side.
- Look-alike entities keep the design's fixed labels every time; never a bare "the exchange".
- The last paragraph brings back the opening's person and image and lands on the largest or most human
  consequence, never on the smallest number."""


@dataclass
class Moments:
    hook: str  # the winning hook paragraph's text (locked verbatim as the first paragraph)
    hook_sentences: list[str]
    cold_open: str  # the winning cold open (the author adapts all but the hook paragraph)
    midpoint: str = ""
    ending: str = ""


def scene_plan(arch: Architecture, material=None) -> str:
    """The scenes each sequence is staged in: the design's own list, or the mined scenes as a fallback."""
    L = []
    for q in arch.sequences:
        if q.scenes:
            sc = "; ".join(f"[{s.when}, {s.where}, {', '.join(s.who)}: {s.action} ({s.source})]" for s in q.scenes)
        else:
            sp = [p for p in arch.set_pieces if p.sequence == q.id]
            sc = "; ".join(f"[{p.when}, {p.where}, {', '.join(p.who)}: {p.turn} ({p.id})]" for p in sp) or \
                 "(the design names none: choose one from the story material's scenes)"
        L.append(f"- {q.id} \"{q.title}\": OPENS IN SCENE {sc}")
    if material is not None and getattr(material, "scenes", None):
        L.append("Story material scenes available: " + "; ".join(
            f"{s.id} {s.when}, {s.where} ({', '.join(s.who)}): {s.what_happened}" for s in material.scenes))
    return "\n".join(L)


def curiosity_map(arch: Architecture) -> str:
    L = ["Questions (open -> re-arm -> close):"]
    L += [f"- {lp.id} ({lp.kind}) \"{lp.question}\": open {T.mmss(lp.open_s)} in {lp.open_seq}, re-arm "
          f"{', '.join(T.mmss(r) for r in lp.raise_s) or '-'}, close "
          f"{T.mmss(lp.close_s) if lp.close_s >= 0 else 'NEVER (series)'}" for lp in arch.loops]
    L.append("Reveals (plant -> payoff; both say the anchor word):")
    L += [f"- {r.id} ({r.kind}) '{r.anchor}': {r.what}; plant {T.mmss(r.plant_s) if r.plant_s >= 0 else '-'} "
          f"-> payoff {T.mmss(r.payoff_s)}" for r in arch.reveals]
    L.append("Embargo (the viewer must not learn these early):")
    L += [f"- not before {T.mmss(e.not_before_s)}: {e.what} (giveaway words: {', '.join(e.anchor_terms)})"
          for e in arch.embargo]
    L.append("Retention map (where viewers leave, and the planned rehook):")
    L += [f"- {T.mmss(r.at_s)}: {r.risk} -> {r.rehook}" for r in arch.retention]
    return "\n".join(L)


def brief(arch: Architecture, mom: Moments, *, title: str, protagonist: str, words: tuple[int, int], wpm: int,
          material=None, max_hedges: int = 2, notes: list[str] | None = None, hook_locked: bool = True) -> str:
    """Everything the author needs, in one document. It is part of the cached prefix of every author call."""
    lo, hi = words
    seqs = "\n".join(
        f"- {q.id} {T.mmss(q.start_s)}-{T.mmss(q.end_s)} [{q.link_in}] \"{q.title}\" ({q.story_circle}). Value: "
        f"{q.value} {q.charge_in} -> {q.charge_out}. Turn: {q.turn}. Beats: {' / '.join(q.beats)}."
        + (" (protagonist may be away)" if q.protagonist_away else "") for q in arch.sequences)
    parts = [
        f"THE AUTHOR BRIEF for \"{title}\"",
        f"Protagonist: {protagonist or (arch.protagonist().name if arch.protagonist() else '')}. "
        f"Length: {lo}-{hi} spoken words at {wpm} words a minute (aim for {(lo + hi) // 2}).",
        "THE DESIGN\n" + A.summary_md(arch, full=False),
        "SEQUENCES (write every one, in order, with these ids)\n" + seqs,
        "SCENES: every sequence opens INSIDE a scene (a time, a place, a person doing something), taken from the "
        "record; explanation comes after the action and stays short. At least a third of the runtime is in scene.\n"
        + scene_plan(arch, material),
        "THE CURIOSITY MAP\n" + curiosity_map(arch),
        ("THE HOOK (won the hook tournament): it is your first paragraph, WORD FOR WORD.\n" if hook_locked else
         "THE HOOK (won our hook tournament but lost to the champion's opening: keep its image, write it better; "
         "open on the single most surprising concrete thing, in a scene, in the fewest words).\n") + mom.hook,
        "THE COLD OPEN (won the cold-open tournament): after the hook, adapt the rest of it in your own voice; keep "
        "what made it win (the questions it opens, the plant it parks).\n" + mom.cold_open,
    ]
    if mom.midpoint:
        parts.append("THE MIDPOINT (won its tournament): arrive at it around the middle; adapt it in your own voice.\n"
                     + mom.midpoint)
    if mom.ending:
        parts.append("THE ENDING (won its tournament): land on it; adapt it in your own voice so it pays what came "
                     "before.\n" + mom.ending)
    if notes:
        parts.append("EDITOR NOTES (sent back by a later check on an earlier script: every one must be fixed in "
                     "this one)\n" + "\n".join(f"- {n}" for n in notes))
    parts += [
        EX.craft_block(),
        EX.exemplar_block(),
        f"RULES CODE WILL CHECK: at most {max_hedges} hedges in the whole script (zero is better); at most three "
        "spoken figures in twenty seconds, and every headline figure gets a body; the protagonist present at least "
        "every sixty seconds; never twenty seconds with no question open, never more than four questions active at "
        "once; every plant says its anchor word; no sentence repeated"
        + ("; the hook paragraph exactly as given." if hook_locked else "."),
        SHAPE_RULES,
    ]
    return "\n\n".join(p for p in parts if p)


def to_drafts(a: AuthorScript, arch: Architecture) -> list[tuple[str, SequenceDraft]]:
    """The author's output in the assembler's shape. Unknown sequence ids keep their place in the order given."""
    return [(q.id or f"Q{k + 1}", SequenceDraft(paragraphs=q.paragraphs, value_shift=q.value_shift))
            for k, q in enumerate(a.sequences)]


def draft(client, model: str, pre: str, *, agent: str, wpm: int = 155) -> AuthorScript:
    prompt = f"""WRITE THE WHOLE SCRIPT NOW, every sequence of the brief, in order, in one voice: yours.
The hook is your first paragraph, word for word. Then the cold open, adapted. Then each sequence, each opening
inside its scene, each turning, each ending on a pull into the next. Land the ending.

{LABELS}"""
    return client.call(agent=agent, model=model, schema=AuthorScript, system=AUTHOR_SYSTEM, prefix=pre, prompt=prompt,
                       effort="low", max_tokens=AUTHOR_MAX_TOKENS, reserve=0.1)


def revise(client, model: str, pre: str, s: DirectedScriptV4, notes: "Notes", *, agent: str,
           hook_locked: bool = True) -> AuthorScript:
    prompt = f"""YOUR CURRENT SCRIPT (numbered; your labels in brackets):
{numbered(s)}

NOTES FROM THE CRITICS
{notes.text()}

REWRITE THE WHOLE SCRIPT in one full pass that answers the notes, in your own voice. Return every sequence, in
order, with labels. {"Keep the first paragraph exactly." if hook_locked else "The first paragraph is UNLOCKED this pass: the judges preferred the champion's opening, so rewrite it (see the notes)."} List in notes_addressed what you did for each note.

{LABELS}"""
    return client.call(agent=agent, model=model, schema=AuthorScript, system=AUTHOR_SYSTEM, prefix=pre, prompt=prompt,
                       effort="low", max_tokens=AUTHOR_MAX_TOKENS, reserve=0.1)


# ---------------------------------------------------------------- critics' notes

@dataclass
class Notes:
    listener: list[str] = field(default_factory=list)  # the head-to-head judges' reasons: what decides the gate
    must: list[str] = field(default_factory=list)
    should: list[str] = field(default_factory=list)
    keep: list[str] = field(default_factory=list)

    LIMITS = {"listener": 16, "must": 30, "should": 12, "keep": 8}

    @staticmethod
    def _dedupe(xs: list[str], n: int) -> list[str]:
        seen, out = set(), []
        for x in xs:
            k = " ".join(x.lower().split())[:120]
            if k not in seen:
                seen.add(k)
                out.append(x)
        return out[:n] + ([f"(and {len(out) - n} more of the same kind)"] if len(out) > n else [])

    def text(self) -> str:
        """A notes page a writer can act on in one pass: deduplicated, capped per section, most important first."""
        L = []
        if self.listener:
            L += ["THE LISTENER'S VERDICT (judges heard your script and the champion's once, as viewers would; this "
                  "decides whether your script ships, so it outranks every structural note below):"]
            L += [f"- {x}" for x in self._dedupe(self.listener, self.LIMITS["listener"])] + [""]
        L += ["MUST FIX (facts, broken rules, and why your last pass was rejected, if it was):"]
        L += [f"- {x}" for x in self._dedupe(self.must, self.LIMITS["must"])] or ["- nothing"]
        L += ["", "SHOULD FIX (where viewers leave or judges lose interest; you choose the cure):"]
        L += [f"- {x}" for x in self._dedupe(self.should, self.LIMITS["should"])] or ["- nothing"]
        L += ["", "KEEP (working; protect it):"]
        L += [f"- {x}" for x in self._dedupe(self.keep, self.LIMITS["keep"])] or ["- (no notes)"]
        return "\n".join(L)

    def empty(self) -> bool:
        return not self.must and not self.should and not self.listener


def notes_from_checks(rep, s: DirectedScriptV4) -> list[str]:
    return [p.line() for p in rep.hard]


def notes_from_audit(au, s: DirectedScriptV4) -> list[str]:
    """The auditor's findings, as notes. Findings that a sentence states a weakly sourced fact as settled (the
    fact sheet's STATUS RULES) are grouped into one note: the cure is to cut the claim or reduce it to what the
    verified facts say, never to hedge it aloud. A suggested wording that hedges is not passed on."""
    from .textkit import HEDGE
    out, status = [], []
    for v in au.violations:
        if not 0 <= v.sentence < len(s.sentences):
            continue
        x = s.sentences[v.sentence]
        if v.rule.upper().startswith("STATUS"):
            status.append(x.id)
            continue
        fix = f" Suggested: \"{v.fix}\"" if v.fix and not HEDGE.search(v.fix) else " Suggested: cut it."
        out.append(f"FACT at {x.id} \"{x.vo[:90]}\": {v.rule}: {v.why[:220]}.{fix}")
    if status:
        out.insert(0, f"FACT: {len(status)} sentences state a weakly sourced fact (snippet-only or secondary) as settled: "
                      f"{', '.join(status)}. For each, cut the claim, or reduce it to what the verified facts say. Do "
                      "NOT attribute it aloud ('reportedly', 'by the account'): if the story needs it, keep one "
                      "sentence and let the screen carry the source.")
    return out


def notes_from_tableread(tr, s: DirectedScriptV4, n: int = 4) -> tuple[list[str], list[str]]:
    if tr is None:
        return [], []
    m = tr.mean()
    should = []
    for k in tr.worst(n):
        w = tr.windows[k]
        exits = sorted({g[k] for g in tr.exits.values() if g[k]})
        conf = [r[k].get("confusion", "") for r in tr.reads.values() if k < len(r) and r[k] and r[k].get("confusion")]
        should.append(f"AUDIENCE at {T.mmss(w['t0'])} (held {m[k]} of 5; {', '.join(exits) or 'drifting'}): "
                      f"\"{w['text'][:120]}...\"" + (f" Lost on: {' / '.join(conf[:2])}" if conf else ""))
    return should, [f"best line (readers quoted it): \"{b}\"" for b in tr.best_lines(5)]


# The spoken register: the first live lean run lost 0/8 for sounding written ("throat-clearing", "constant
# signposting", "over-explains") while its structural checks went from 19 failures to 0. This stands in every pass.
SPOKEN = ("SPOKEN REGISTER (standing): this is heard once, at 155 wpm, never read. One setup at most before the story "
          "starts moving; no sentences about the telling itself ('There is an older question underneath', 'The usual "
          "telling stops here', 'So the answer has to be somewhere else', 'We know now which…'); never announce a "
          "question you could simply let the listener feel; never tell the listener to hold on to, remember or park "
          "something. Don't open sections the same way twice (a bare year, then another bare year). Contractions. "
          "Short sentences. The concrete thing (a "
          "person, an object, a sum, a place) before any idea about it. Cut every sentence that only restates. Cut "
          "legal and procedural detail the story doesn't need to land. Shorter beats longer: stay inside the word "
          "band, and when in doubt, cut.")


CRITERIA = ("hook", "held", "character", "ending")


def judge_tally(fg: dict) -> dict[str, tuple[int, int]]:
    """Per criterion (and overall): (reads the champion won, valid reads)."""
    vs = [v for v in fg.get("verdicts", []) if "error" not in v]
    return {c: (sum(v.get(c) == "champion" for v in vs), sum(v.get(c) in ("champion", "new") for v in vs))
            for c in ("overall",) + CRITERIA}


def consensus_notes(fg: dict, *, quorum: float = 0.6) -> list[str]:
    """What the judges agree on, most-lost criterion first: a near-miss is fixed by the points every read repeats,
    not by the longest list. Each line carries the tally and up to three of the judges' own words ON THAT
    CRITERION (`hook_why`, `ending_why`, ...). The overall `why` is never quoted under a criterion: it used to be,
    so the HOOK line carried reasons about the middle and the ending, and the author fixed the wrong thing."""
    vs = [v for v in fg.get("verdicts", []) if "error" not in v]
    tally, out = judge_tally(fg), []
    for c in sorted(CRITERIA, key=lambda c: -tally[c][0]):
        lost, n = tally[c]
        if n and lost / n >= quorum:
            why = list(dict.fromkeys(v[f"{c}_why"][:200] for v in vs
                                     if v.get(c) == "champion" and (v.get(f"{c}_why") or "").strip()))[:3]
            out.append(f"CONSENSUS: the champion won {c.upper()} in {lost} of {n} reads. Fix this first. "
                       + ("Judges on the " + c + ": " + " | ".join(why) if why else
                          "(the judges gave no reason specific to this criterion)"))
    lost, n = tally["overall"]
    ov = list(dict.fromkeys(v["why"][:200] for v in vs if v.get("overall") == "champion" and v.get("why")))[:3]
    if n and lost / n >= quorum and ov:
        out.append(f"CONSENSUS: the champion won OVERALL in {lost} of {n} reads. Judges overall: " + " | ".join(ov))
    exits: dict[str, int] = {}
    for v in vs:
        if v.get("first_exit_new"):
            k = v["first_exit_new"][:60].lower()
            exits[k] = exits.get(k, 0) + 1
    rep = [v["first_exit_new"] for v in vs if v.get("first_exit_new")]
    if rep:
        out.append(f"CONSENSUS: where judges would leave yours ({len(rep)} reads; cut or fix each): " +
                   " | ".join(dict.fromkeys(x[:160] for x in rep)))
    return out


def notes_from_judge(fg: dict) -> tuple[list[str], list[str]]:
    should, keep = [], []
    for v in fg.get("verdicts", []):
        if "error" in v:
            continue
        if v.get("first_exit_new"):
            should.append(f"JUDGE ({v['order']}): first place they'd leave yours: {v['first_exit_new']}")
        if v.get("overall") == "champion" and v.get("why"):
            should.append(f"JUDGE preferred the champion: {v['why']}")
        won = [c for c in ("hook", "held", "character", "ending") if v.get(c) == "new"]
        if won:
            keep.append(f"a judge preferred yours on {', '.join(won)}")
    return should, keep


def scene_notes(rep) -> list[str]:
    return [p.line() for p in rep.problems if p.check == "scenes" and p.hard]
