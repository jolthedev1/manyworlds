"""S3 moments, S4 sequence drafting, repairs, S6 punch-up, S10 direction and the fact-discipline audit.

The author always sees the same cached prefix (fact sheet, story material, architecture), so only the dynamic part
of each prompt is paid at full price. The author self-labels every sentence (loop and reveal events, fact ids,
diagram state, scene mode); code checks the labels against the text in checks.py.
"""

from __future__ import annotations

import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor

from ..script_engine import text as T
from ..script_engine.errors import BudgetExceeded
from . import textkit as K
from .craft import ENDING_KINDS, HOOK_LENSES, MIDPOINT_KINDS, WRITER_SYSTEM
from .directed import assemble, numbered
from .checks import has_topic
from .facts import FactSheet
from .schemas import (Architecture, Audit, DirectedScriptV4, DirectedSentence, Direction, Hooks, Passages,
                      SentenceEdits, SequenceDraft, WindowRewrite)

log = logging.getLogger("studio.story.writing")

LABELS = """LABELS (on every sentence; code checks them against your text):
- ev: loop events on this sentence: "+L3" opens question L3 (the viewer now wants to know it), "~L3" re-arms it
  (raises the stakes or reminds), "-L3" answers it; "P:R2" plants reveal R2 (its anchor word is said), "R:R2" pays it.
  Use the architecture's ids; you may add a micro loop as L90+ with a +/- pair inside 20 s.
- f: fact ids the sentence relies on (every figure, date, name or quote needs one).
- spine / spine_word: the diagram state this sentence fires and the word that fires it ('' if none).
- scene: true when the sentence is IN a scene (a time and place, people acting), false for explanation.
- paragraph link: BUT or THEREFORE (how it follows the previous paragraph); OPEN only for the very first.
Numbers spelled as spoken words; no digits or symbols."""


def prefix(fs: FactSheet, material_json: str, arch: Architecture | None) -> str:
    p = fs.prompt_block() + "\n\nSTORY MATERIAL (mined from the facts)\n" + material_json
    if arch is not None:
        p += "\n\nTHE ARCHITECTURE (the design you write to; JSON)\n" + json.dumps(arch.model_dump(), separators=(",", ":"))
    return p


# ---------------------------------------------------------------- hooks (verbalized sampling)

def hooks(client, model: str, n: int, pre: str, *, title: str, thumbnail: str, arch: Architecture, agent: str) -> Hooks:
    lenses = "\n".join(f"- {x}" for x in HOOK_LENSES)
    em = "\n".join(f"- not before {T.mmss(e.not_before_s)}: {e.what} (words: {', '.join(e.anchor_terms)})" for e in arch.embargo)
    prompt = f"""Write {n} different OPENINGS (the first 15-20 seconds, at most 55 spoken words each) for the video titled
"{title}" (thumbnail: {thumbnail or 'none'}). Each pays the title's promise with an image and a dissonant detail and
ends on a question with an edge. They must be GENUINELY different: different entry points, people, objects, rhythms.
Use these lenses (one per hook, repeat a lens only with a different angle on it):
{lenses}

VERBALIZED SAMPLING: for each hook give `probability`, how likely you would be to write it if asked once (0-1). At
least three must be low-probability (<0.10): the openings you would usually not dare to write.

The EMBARGO (the open may promise these, never explain them):
{em}
Numbers in words. No cliches, no "in this video", no rhetorical "what if". Cite nothing; the facts are in the sheet."""
    return client.call(agent=agent, model=model, schema=Hooks, system=WRITER_SYSTEM, prefix=pre, prompt=prompt,
                       effort="low", max_tokens=6000, temperature=1.0, reserve=0.03)


def hook_problems(text: str, arch: Architecture, fs: FactSheet) -> list[str]:
    out = []
    for e in arch.embargo:
        if e.not_before_s > 20:
            hit = [t for t in e.anchor_terms if has_topic(text, t)]
            if hit:
                out.append(f"embargo: says '{hit[0]}'")
    if len(text.split()) > 70:
        out.append("too long")
    if re.search(r"\d", text):
        out.append("digits")
    for rid, rx in fs.forbidden():
        if rx.search(text):
            out.append(f"fact rule {rid}")
    from .checks import load_corpus
    for mv in load_corpus().get("signature_moves", []):
        if re.search(mv["regex"], text):
            out.append(f"signature move {mv['id']}")
    return out


# ---------------------------------------------------------------- cold opens, midpoints, endings

def cold_open(client, model: str, pre: str, hook: str, *, title: str, arch: Architecture, agent: str) -> SequenceDraft:
    q1 = arch.sequences[0]
    loops90 = [lp for lp in arch.loops if lp.open_s <= 100]
    lp = "\n".join(f"- {x.id} ({x.kind}) \"{x.question}\" opens ~{x.open_s}s" for x in loops90)
    prompt = f"""Write the COLD OPEN of "{title}": the first ~90 seconds (210-250 spoken words), starting from this hook
(keep its idea and best words; you may tighten it):

HOOK: {hook}

It is the start of sequence {q1.id} ("{q1.title}"; beats: {' / '.join(q1.beats)}).
Questions the design opens in the first ~90 s (open at least four of them, staggered; close at most one, a micro):
{lp}
Plant the suspense reveals the design plants early (say their anchor words, withhold the explanation).
Pay the title's promise ({', '.join(arch.promise_terms)}) within the first twenty seconds. Give the viewer a stake
and give the viewer who "knows this story" a reason to stay. End on a line that makes leaving feel like a loss.
Obey the embargo list strictly. Two to five short paragraphs.

{LABELS}"""
    return client.call(agent=agent, model=model, schema=SequenceDraft, system=WRITER_SYSTEM, prefix=pre, prompt=prompt,
                       effort="low", max_tokens=9000, reserve=0.05)


def open_problems(d: SequenceDraft, arch: Architecture, fs: FactSheet) -> list[str]:
    text = " ".join(s.vo for p in d.paragraphs for s in p.sentences)
    out = hook_problems(text[:2000], arch, fs) if len(text.split()) < 400 else ["far too long"]
    out = [x for x in out if x != "too long"]
    ev = [e for p in d.paragraphs for s in p.sentences for e in s.ev]
    opens = sum(e.startswith("+") for e in ev)
    closes = sum(e.startswith("-") for e in ev)
    if opens < 4:
        out.append(f"opens {opens} questions (4+)")
    if closes > 1:
        out.append(f"closes {closes} questions (at most 1)")
    first = " ".join(text.split()[:55]).lower()
    if arch.promise_terms and not any(has_topic(first, t) for t in arch.promise_terms):
        out.append("title promise not paid in 20 s")
    return out


def moment_passages(client, model: str, pre: str, kinds: list[str], n: int, *, what: str, where: str, arch: Architecture,
                    agent: str, extra: str = "") -> Passages:
    ks = "\n".join(f"- {k}" for k in kinds)
    prompt = f"""Write {n} different versions of THE {what.upper()} of this video ({where}). Spread them across these
kinds, each version a different move:
{ks}
Each 60-140 spoken words, numbers in words, written to the architecture (its people, its loops, its reveals). {extra}
Return `kind` (which move), `text`, and in `notes` the loop/reveal ids it pays or opens."""
    return client.call(agent=agent, model=model, schema=Passages, system=WRITER_SYSTEM, prefix=pre, prompt=prompt,
                       effort="low", max_tokens=8000, temperature=1.0, reserve=0.04)


# ---------------------------------------------------------------- sequence drafting

def ledger_state(s: DirectedScriptV4 | None, arch: Architecture) -> str:
    if s is None or not s.sentences:
        return "(nothing yet)"
    opened, closed, last = {}, set(), {}
    for x in s.sentences:
        for e in x.loops:
            if e.op == "open":
                opened[e.id] = x.t_start
            if e.op in ("open", "raise"):
                last[e.id] = x.t_start
            if e.op == "close":
                closed.add(e.id)
    q = {lp.id: lp for lp in arch.loops}
    now = s.runtime_s()
    L = []
    for i in opened:
        if i not in closed:
            L.append(f"- {i} OPEN since {T.mmss(opened[i])}, last touched {T.mmss(last[i])} "
                     f"({now - last[i]:.0f} s ago): \"{q[i].question if i in q else ''}\"")
    planted = sorted({r[2:] for x in s.sentences for r in x.reveals if r.startswith("P:")})
    paid = sorted({r[2:] for x in s.sentences for r in x.reveals if r.startswith("R:")})
    return "\n".join(L or ["- none open"]) + f"\nPlanted reveals: {planted or 'none'}; paid: {paid or 'none'}"


def draft_sequence(client, model: str, pre: str, arch: Architecture, k: int, *, so_far: DirectedScriptV4 | None,
                   locked: SequenceDraft | None, required: str, wpm: int, agent: str, lens: str = "",
                   temperature: float | None = None) -> SequenceDraft:
    q = arch.sequences[k]
    nxt = arch.sequences[k + 1] if k + 1 < len(arch.sequences) else None
    words = max(80, int((q.end_s - q.start_s) * wpm / 60))
    if locked is not None:
        have = sum(len(s.vo.split()) for p in locked.paragraphs for s in p.sentences)
        words = max(60, words - have)
    now = so_far.runtime_s() if so_far else 0.0
    upcoming = [e for e in arch.embargo if e.not_before_s > now]
    em = "\n".join(f"- not before {T.mmss(e.not_before_s)}: {e.what} (words: {', '.join(e.anchor_terms)})"
                   for e in upcoming) or "- (nothing left under embargo)"
    nxt_loops = [lp for lp in arch.loops if nxt and lp.open_seq == nxt.id]
    script = numbered(so_far) if so_far and so_far.sentences else "(this is the first sequence)"
    lock_txt = ""
    if locked is not None:
        lock_txt = ("\nTHE COLD OPEN BELOW IS LOCKED (it won a tournament). Do NOT repeat it; continue this sequence "
                    "from where it ends:\n" + "\n".join(s.vo for p in locked.paragraphs for s in p.sentences) + "\n")
    prompt = f"""THE SCRIPT SO FAR (numbered; labels in brackets):
{script}
{lock_txt}
QUESTION LEDGER NOW ({T.mmss(now)}):
{ledger_state(so_far, arch)}

WRITE SEQUENCE {q.id}: "{q.title}" ({q.start_s}-{q.end_s} s; about {words} spoken words, within 15%).
Story Circle: {q.story_circle}. Value at stake: {q.value}, charge {q.charge_in} -> {q.charge_out}. It enters on
{q.link_in}. The turn: {q.turn}. Beats: {' / '.join(q.beats)}. Set piece: {q.set_piece or 'none'}. Spine states:
{', '.join(q.spine_states)}. {'The protagonist may be away in this sequence.' if q.protagonist_away else 'Keep the protagonist present (named or clearly referred to) at least every 60 seconds.'}
Loops to open/raise/close here: {', '.join(f"{lp.id}({lp.kind})" for lp in arch.loops if q.id in (lp.open_seq, lp.close_seq) or any(q.start_s <= r <= q.end_s for r in lp.raise_s)) or 'see the design'}.
Reveals here: {', '.join(f"{r.id} {'plant' if r.plant_seq == q.id else ''}{'payoff' if r.payoff_seq == q.id else ''} '{r.anchor}'" for r in arch.reveals if q.id in (r.plant_seq, r.payoff_seq)) or 'none'}.
End pulling forward into the next sequence{(': ' + nxt.title + ' (it opens: ' + '; '.join(lp.question for lp in nxt_loops) + ')') if nxt else ' (this is the END: answer the central question in one line, then the final turn and the series hook)'}.
{required}
EMBARGO STILL IN FORCE:
{em}
{('LENS FOR THIS VARIANT: ' + lens) if lens else ''}
Write it in scenes where the record has them: a place, a time, people, an object, a turn. Ira Glass: action, action,
action, then one line of reflection. At most one honesty clause in the WHOLE script.

{LABELS}"""
    return client.call(agent=agent, model=model, schema=SequenceDraft, system=WRITER_SYSTEM, prefix=pre, prompt=prompt,
                       effort="low", max_tokens=12000, temperature=temperature, reserve=0.08)


# ---------------------------------------------------------------- repairs (sentence edits with labels)

def apply_edits(s: DirectedScriptV4, edits: SentenceEdits, *, protect: list[str] | None = None) -> tuple[DirectedScriptV4, list[str]]:
    """Back to front, so indices stay valid. An edit may replace one sentence with several, or delete it; a
    deleted sentence's loop and reveal events move to its neighbour so the ledger never loses an event silently."""
    from .directed import _events
    out = s.model_copy(deep=True)
    log_ = []
    protect = [p.strip().lower() for p in protect or [] if p.strip()]
    for e in sorted(edits.edits, key=lambda e: -e.i):
        if not 0 <= e.i < len(out.sentences):
            continue
        old = out.sentences[e.i]
        if any(p and p in old.vo.lower() for p in protect):
            log_.append(f"[{e.i}] protected line kept: {old.vo[:60]}")
            continue
        parts = T.sentences(e.vo.strip()) if e.vo.strip() else []
        if any(re.search(r"[\d$%]", p) for p in parts):
            log_.append(f"[{e.i}] rejected (digits): {e.vo[:60]}")
            continue
        loops, reveals = _events(e.ev) if e.ev else (old.loops, old.reveals)
        new = []
        for k, p in enumerate(parts):
            new.append(old.model_copy(update={"vo": p, "display": p, "loops": loops if k == 0 else [],
                                              "reveals": reveals if k == 0 else [], "facts": (e.f or old.facts) if k == 0 else (e.f or old.facts),
                                              "visual": None, "id": f"{old.id}.{k}", "link": old.link if k == 0 else None}))
        if not new:
            nb = e.i - 1 if e.i > 0 and out.sentences[e.i - 1].beat == old.beat else e.i + 1
            if 0 <= nb < len(out.sentences) and nb != e.i:
                out.sentences[nb].loops += old.loops
                out.sentences[nb].reveals += old.reveals
                if old.link and nb == e.i + 1 and out.sentences[nb].beat == old.beat:
                    out.sentences[nb].link = old.link
        out.sentences[e.i:e.i + 1] = new
        log_.append(f"[{e.i}] {'deleted' if not new else 'replaced'}: {old.vo[:50]} -> {e.vo[:70]} ({e.why[:60]})")
    return renumber(out), log_


def renumber(s: DirectedScriptV4) -> DirectedScriptV4:
    pn, prev, k = 0, None, 0
    for x in s.sentences:
        if x.beat != prev:
            pn += 1
            k = 0
            prev = x.beat
        k += 1
        x.id = f"P{pn:02d}.s{k}"
    for x in s.sentences:
        x.beat = x.id.split(".")[0]
    from .checks import retime
    return retime(s)


def repair(client, model: str, pre: str, s: DirectedScriptV4, feedback: str, *, agent: str, protect: list[str],
           extra: str = "") -> SentenceEdits:
    prompt = f"""THE SCRIPT (numbered sentences; labels in brackets):
{numbered(s)}

CODE CHECKS FAILED (each with the sentence and time):
{feedback}

Fix every failure with the SMALLEST sentence edits that do it, in the narrator's voice, keeping the story, the
labels and the facts. An edit replaces sentence i with new text (one or more sentences) or '' to delete it; give
the new labels (ev, f) for the replacement. To add a sentence, replace a neighbour with itself plus the new one.
Never touch these protected lines: {protect or 'none'}. {extra}"""
    return client.call(agent=agent, model=model, schema=SentenceEdits, system=WRITER_SYSTEM, prefix=pre, prompt=prompt,
                       effort="low", max_tokens=10000, reserve=0.06)


def punch_up(client, model: str, pre: str, s: DirectedScriptV4, *, agent: str, protect: list[str], notes: str) -> SentenceEdits:
    prompt = f"""THE SCRIPT (numbered):
{numbered(s)}

PUNCH IT UP with at most 12 targeted sentence edits, each better for one reason: an abstraction made specific; a flat
line given rhythm or dry wit; a sequence ending given a button; a callback to an earlier image; an AI tell removed
(stock phrasing, tidy triplets, "not X but Y"); a number given a body; a sentence cut to almost nothing because less
hits harder. Keep every fact and every label; never add a fact the sheet doesn't have; the runtime must not grow.
The table read flagged: {notes}
Protected lines (do not touch): {protect or 'none'}"""
    return client.call(agent=agent, model=model, schema=SentenceEdits, system=WRITER_SYSTEM, prefix=pre, prompt=prompt,
                       effort="low", max_tokens=8000, reserve=0.05)


def window_rewrites(client, model: str, pre: str, s: DirectedScriptV4, a: int, b: int, *, agent: str, why: str,
                    protect: list[str]) -> WindowRewrite:
    ctx_before = " ".join(x.vo for x in s.sentences[max(0, a - 6):a])
    ctx_after = " ".join(x.vo for x in s.sentences[b:b + 6])
    win = "\n".join(f"{i}: {x.vo}  [{' '.join([{'open': '+', 'raise': '~', 'close': '-'}[e.op] + e.id for e in x.loops] + x.reveals)} "
                    f"F:{','.join(x.facts)}{' scene' if x.scene else ''}]" for i, x in enumerate(s.sentences[a:b], a))
    must = sorted({({'open': '+', 'raise': '~', 'close': '-'}[e.op] + e.id) for x in s.sentences[a:b] for e in x.loops
                   if e.op != "raise"} | {r for x in s.sentences[a:b] for r in x.reveals})
    prompt = f"""BEFORE: ...{ctx_before}

THE WEAK STRETCH (sentences {a}-{b - 1}):
{win}

AFTER: {ctx_after}...

Listeners drifted or left here: {why}
Write THREE rewrites of the weak stretch (each about the same length, as one or two paragraphs) that keep its job in
the story, its facts, and these events exactly: {must or 'none'} (re-arms may move). Each a different fix: sharper
and stranger; more scene and person; shorter and harder. Protected lines (keep verbatim if inside): {protect or 'none'}.
{LABELS}"""
    return client.call(agent=agent, model=model, schema=WindowRewrite, system=WRITER_SYSTEM, prefix=pre, prompt=prompt,
                       effort="low", max_tokens=9000, reserve=0.05)


def splice(s: DirectedScriptV4, a: int, b: int, d: SequenceDraft, arch: Architecture | None) -> DirectedScriptV4:
    """Replace sentences [a, b) with a drafted stretch, keeping the sequence and the paragraph link."""
    piece = assemble(story_id=s.story_id, title=s.title, promise=s.promise, arch=arch, drafts=[(s.sentences[a].sequence, d)],
                     wpm=s.wpm)
    beats = []
    for x in s.sentences[a:b]:
        if x.beat not in beats:
            beats.append(x.beat)
    out = s.model_copy(deep=True)
    new = []
    for x in piece.sentences:
        pi = int(x.beat[1:]) - 1
        x.beat = beats[pi] if pi < len(beats) else f"{beats[-1]}x{pi}"
        x.sequence = s.sentences[a].sequence
        x.link = (s.sentences[a].link if x.id.endswith(".s1") and pi == 0 else x.link if x.id.endswith(".s1") else None)
        new.append(x)
    if s.sentences[a].link is None and new:
        new[0].link = None  # the stretch starts mid-paragraph
    out.sentences[a:b] = new
    return renumber(out)


def events_of(sents: list[DirectedSentence]) -> set[str]:
    return {({'open': '+', 'raise': '~', 'close': '-'}[e.op] + e.id) for x in sents for e in x.loops if e.op != "raise"} | \
        {r for x in sents for r in x.reveals}


# ---------------------------------------------------------------- S10 direction

DIRECTOR_SYSTEM = """You are the director and editor of Line Item, a faceless documentary channel. For each narration
sentence you decide what the viewer SEES and HEARS. Visual engines: DOC (a document, highlighted on the spoken words),
SPINE (the episode's one evolving diagram), OBJECT (the physical thing: card, letter, receipt), ARCHIVE (period photo
or footage of a real place), MAP, COUNTER (a number counting), CUTAWAY (an ironic picture that says the dry truth),
PLATE (an illustrated scene no camera saw, sparingly), MONTAGE, PHOTO, BLACK (a beat of black before a reveal), TITLE.
Rules: every spoken figure is on screen (numerals) in on_screen; a quote of the record is a doc_quote with its source,
verbatim true only if the narration reads the record's exact words; spine changes fire on a word the sentence says
(on_word) and go to the states the architecture lists; nothing holds over 8 s without a build (highlight, push,
count-up); one metaphor family for the episode (use it for abstract lines); music changes at sequence turns and drops
out on the biggest reveals; SFX sparse and diegetic; delivery: slow on reveals and figures, pause_before 0.4-0.8 s
before a headline number, pause_after 0.8-1.2 s after a reveal, stress the one word that matters. The display twin
is the same sentence with figures as numerals ($233,509.93; 1987; 30 million) and nothing else changed; inside
quotation marks it keeps the document's exact characters (a filing's "Chapter 11", not "Chapter Eleven")."""


def direct(client, model: str, s: DirectedScriptV4, arch: Architecture | None, *, agent: str, chunk: int = 40,
           workers: int = 4) -> tuple[DirectedScriptV4, list[str]]:
    plan = ""
    if arch is not None:
        plan = json.dumps({"spine": arch.visual.model_dump(), "set_pieces": [x.model_dump() for x in arch.set_pieces]},
                          separators=(",", ":"))
    jobs = [(i, min(len(s.sentences), i + chunk)) for i in range(0, len(s.sentences), chunk)]

    def one(j):
        a, b = j
        lines = "\n".join(f"{i}: [{x.sequence} {T.mmss(x.t_start)}{' scene' if x.scene else ''}"
                          f"{' spine->' + x.spine_cue + ' on ' + repr(x.spine_word) if x.spine_cue else ''}"
                          f"{' ' + ' '.join(x.reveals) if x.reveals else ''}] {x.vo}" for i, x in enumerate(s.sentences[a:b], a))
        ctx = " ".join(x.vo for x in s.sentences[max(0, a - 4):a])
        prompt = (f"VISUAL PLAN (JSON): {plan}\n\nCONTEXT BEFORE: {ctx}\n\nSENTENCES ({a}-{b - 1}):\n{lines}\n\n"
                  f"Return one item per sentence index {a}-{b - 1}.")
        try:
            return client.call(agent=f"{agent}.{a:03d}", model=model, schema=Direction, system=DIRECTOR_SYSTEM,
                               prompt=prompt, effort="low", max_tokens=16000, reserve=0.03)
        except BudgetExceeded:
            raise
        except Exception as e:  # noqa: BLE001 - the code fallback below directs what the model didn't
            log.warning("direction %s failed: %s", a, str(e)[:200])
            return Direction(items=[])
    with ThreadPoolExecutor(workers) as ex:
        res = list(ex.map(one, jobs))
    out = s.model_copy(deep=True)
    notes = []
    got = {}
    for r in res:
        for it in r.items:
            got[it.i] = it
    from ..script_engine import pairs as P
    for i, x in enumerate(out.sentences):
        it = got.get(i)
        if it is None:
            notes.append(f"[{i}] no direction from the model; code default")
            continue
        x.display = it.display if (it.display and P.aligned(x.vo, it.display, 0.45)) else x.vo
        x.role, x.visual, x.audio, x.delivery = it.role, it.visual, it.audio, it.delivery
    return autodirect(out, arch), notes


def autodirect(s: DirectedScriptV4, arch: Architecture | None) -> DirectedScriptV4:
    """Deterministic direction fixes: a visual for every sentence, figures on screen, builds on long holds,
    the author's spine cue bound to its word, quotes carried as document quotes."""
    from .schemas import DocQuote, SpineChange, Visual
    prev_state = ""
    for x in s.sentences:
        if x.visual is None:
            eng = "SPINE" if x.spine_cue else "DOC" if re.search(r"[\"\u201c]", x.vo) else "OBJECT"
            x.visual = Visual(engine=eng, what=x.vo[:80])
        v = x.visual
        figs = K.spoken_figures(x.vo)
        if figs and not v.on_screen:
            nums = re.findall(r"[$£€]?\d[\d,.]*(?:\s?(?:%|percent|million|billion))?", x.display or "")
            v.on_screen = nums or [f["text"] for f in figs]
        if x.t_end - x.t_start > 8 and not v.builds:
            v.builds = ["slow push-in", "highlight the key words as spoken"]
        if x.spine_cue and not v.spine:
            word = x.spine_word if x.spine_word and re.search(re.escape(x.spine_word.split()[0]), x.vo, re.I) else \
                (x.vo.split()[-1].strip(".,!?") if x.vo.split() else "")
            v.spine = SpineChange(to=x.spine_cue, on_word=word, **{"from": prev_state})
        if v.spine:
            prev_state = v.spine.to
        q = re.search(r"[\"\u201c]([^\"\u201d]{8,})[\"\u201d]", x.vo)
        if q and not v.doc_quote:
            v.doc_quote = DocQuote(text=q.group(1), source=",".join(x.facts) or "fact sheet", verbatim=False)
        if v.doc_quote and not v.doc_quote.source.strip():
            v.doc_quote.source = ",".join(x.facts) or "fact sheet"
    # the same shot held past 12 s gets a build on the sentence that would cross the line
    prev, held = None, 0.0
    for x in s.sentences:
        v = x.visual
        dur = x.t_end - x.t_start
        key = (v.engine, v.what[:40])
        held = held + dur if key == prev and not v.builds else dur
        if held > 12.0 and not v.builds:
            v.builds = ["reframe: push to a new detail of the same picture"]
            held = dur
        prev = key
    return s


# ---------------------------------------------------------------- fact-discipline audit (another family)

AUDIT_SYSTEM = ("You are the fact-discipline auditor of a documentary. You compare narration, sentence by sentence, "
                "against a fact sheet and its HARD RULES. You flag ONLY real violations: a contradicted claim (in any "
                "wording), a do-not-say item, an invented scene detail no fact supports, a quote presented as verbatim "
                "that the sheet only paraphrases, advice to the viewer, or narrator credentials. Not style.")


def audit(client, model: str, fs: FactSheet, s: DirectedScriptV4, *, agent: str, max_hedges: int = 2) -> Audit:
    n_hedges = sum(bool(K.HEDGE.search(x.vo)) for x in s.sentences)
    lines = "\n".join(f"{i}: {x.vo}  [F:{','.join(x.facts)}]" for i, x in enumerate(s.sentences))
    prompt = f"""{fs.prompt_block()}

NARRATION (numbered sentences, with the fact ids each cites):
{lines}

List every violation with the sentence number, the rule or fact it breaks, why, and a corrected sentence that keeps
the story's job (numbers in words), or '' to delete it. If there are none, return an empty list.
FLOW: each fix is read aloud between its neighbours. If a nearby sentence leans on what you change or delete (a
pronoun, a contrast like "The pass is not.", an echo, a callback), add a second entry for that sentence with rule
"flow" and its corrected wording, so the passage still reads as one voice.
HEDGES: the script may carry at most {max_hedges} hedges in total and has {n_hedges} now. Never fix a sentence by
adding "reportedly", "by his account", "allegedly", "it is said" or the like: attribution lives on screen, in the
source card, not in the voice. Fix by cutting the unsupported detail or by saying only what the document shows."""
    return client.call(agent=agent, model=model, schema=Audit, system=AUDIT_SYSTEM, prompt=prompt, effort="medium",
                       max_tokens=12000, reserve=0.03)
