"""S3 moments (hooks, cold opens, midpoint and ending passages), sentence edits for the fact patch, S10 direction and
the fact-discipline audit (its findings are notes for the author; it edits nothing).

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
from .craft import ENDING_RULE, FRAMING, HOOK_LENSES, IMAGE_RULE, MORAL, WRITER_SYSTEM
from .checks import has_topic
from .facts import FactSheet
from .schemas import (Architecture, Audit, DirectedScriptV4, Direction, DParagraph, Hooks, Passages,
                      SentenceEdits, SequenceDraft, Splices)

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
    from . import shape as SH
    sb = SH.brief_block(fs)
    p = fs.prompt_block() + (f"\n\n{sb}" if sb else "") + "\n\nSTORY MATERIAL (mined from the facts)\n" + material_json
    if arch is not None:
        p += "\n\nTHE ARCHITECTURE (the design you write to; JSON)\n" + json.dumps(arch.model_dump(), separators=(",", ":"))
    return p


# ---------------------------------------------------------------- hooks (verbalized sampling)

def _pack(contract: str) -> str:
    """The packaging contract block (studio.ideation.contract.brief_block) after a moment prompt; '' without one,
    so a run with no contract sends the same prompt as before."""
    return (f"\n\n{contract}\nEvery version shows the thumbnail's picture and says the contract's words inside "
            "the contract's seconds.") if contract else ""


def hooks(client, model: str, n: int, pre: str, *, title: str, thumbnail: str, arch: Architecture, agent: str,
          contract: str = "") -> Hooks:
    lenses = "\n".join(f"- {x}" for x in HOOK_LENSES)
    em = "\n".join(f"- not before {T.mmss(e.not_before_s)}: {e.what} (words: {', '.join(e.anchor_terms)})" for e in arch.embargo)
    prompt = f"""Write {n} different OPENINGS (the first 15-20 seconds, at most 55 spoken words each) for the video titled
"{title}" (thumbnail: {thumbnail or 'none'}). Each pays the title's promise with ONE concrete image and a dissonant
detail; the viewer should feel the question without being told there is one. They must be SHARPLY different:
different images, entry points, people, objects, rhythms.

{IMAGE_RULE}

First list to yourself the ten most surprising concrete things in the fact sheet and the story material (its
strangest detail, odd exact details, documents, ironies, scenes); then build each opening on a different one.
Use these lenses (one per hook, repeat a lens only with a different image):
{lenses}

VERBALIZED SAMPLING: for each hook give `probability`, how likely you would be to write it if asked once (0-1). At
least three must be low-probability (<0.10): the openings you would usually not dare to write.

The EMBARGO (the open may promise these, never explain them):
{em}
Numbers in words. No cliches, no "in this video", no rhetorical "what if". Cite nothing; the facts are in the sheet.""" + _pack(contract)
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
    out += framing_problems(text)
    for rid, rx in fs.forbidden():
        if rx.search(text):
            out.append(f"fact rule {rid}")
    from .checks import load_corpus
    for mv in load_corpus().get("signature_moves", []):
        if re.search(mv["regex"], text):
            out.append(f"signature move {mv['id']}")
    return out


def contract_problems(text: str, contract, facts=(), *, image: bool = True) -> list[str]:
    """A hook or an open against the packaging contract (studio.schemas.creative.HookContract): the promise terms
    said and something of the thumbnail / payoff facts shown inside payoff_by_s (ideation.contract.hook_problems),
    and with `image`, the thumbnail picture's grounded words (image_terms over `facts`) said. Each problem is
    prefixed 'contract:'. Empty without a contract."""
    if contract is None:
        return []
    from ..ideation.contract import hook_problems as hp
    from ..ideation.contract import image_problems
    out = [f"contract: {x}" for x in hp(contract, text)]
    if image:
        gone = image_problems(contract, " ".join(text.split()[: int(contract.payoff_by_s * 155 / 60)]), facts)
        if gone:
            out.append(f"contract: the first {contract.payoff_by_s:g} s never show the thumbnail's {', '.join(gone)}")
    return out


def cold_open_score(text: str) -> tuple[int, list[str]]:
    """The cold-open checklist (studio.story.shape.cold_open) on the first 60 words: (score of 6, what is missing)."""
    from . import shape as SH
    score, got = SH.cold_open(text)
    return score, [k for k, v in got.items() if not v]


def cold_open_problems(text: str, need: int = 5) -> list[str]:
    score, miss = cold_open_score(text)
    return [] if score >= need else [f"cold open checklist {score}/6 (missing {', '.join(miss)})"]


def keep_cold_opens(scores: dict[str, int], need: int = 5, least: int = 2) -> set[str]:
    """Hook selection by the cold-open checklist: the hooks with `need`+ of 6 when at least `least` have it, else
    the best-scoring ones (never fewer than `least` when there are that many)."""
    if not scores:
        return set()
    for t in range(max(need, max(scores.values())), -1, -1):
        keep = {k for k, v in scores.items() if v >= t}
        if len(keep) >= min(least, len(scores)) and (t <= need or len(keep) >= least):
            return keep
    return set(scores)


def framing_problems(text: str) -> list[str]:
    """An opening that frames instead of showing: a signposting first sentence, no concrete thing in the first
    sentence, or a closing rhetorical question (the champion's open has none of these)."""
    out = []
    ss = K.sentences(text.strip()) or [text.strip()]
    first = ss[0] if ss else ""
    if re.search(FRAMING, first.lower().lstrip("\"'\u201c ")):
        out.append("framing: the first sentence signposts instead of showing")
    if first and K.concrete_count(first) == 0:
        out.append("no concrete thing in the first sentence")
    if text.rstrip().rstrip("\"'\u201d").endswith("?"):
        out.append("ends on a rhetorical question")
    return out


def same_image(a: str, b: str, thr: float = 0.5) -> bool:
    """Two candidates rest on the same image when their image phrases (or, without one, their first sentences)
    share most content words."""
    wa, wb = K.content_words(a), K.content_words(b)
    if not wa or not wb:
        return False
    return len(wa & wb) / min(len(wa), len(wb)) >= thr


def top_distinct(ranking: list[str], image_of: dict[str, str], n: int) -> list[str]:
    """The best `n` of a ranking with no two on the same image: v4.6's top two hooks were the same O'Hare
    dateline from two writers, so the cold-open round robin compared one idea with itself."""
    out: list[str] = []
    for cid in ranking:
        if all(not same_image(image_of.get(cid, ""), image_of.get(o, "")) for o in out):
            out.append(cid)
        if len(out) == n:
            break
    return out


def image_key(image: str, text: str) -> str:
    return image.strip() or (K.sentences(text.strip()) or [text])[0]


# ---------------------------------------------------------------- cold opens, midpoints, endings

def cold_open(client, model: str, pre: str, hook: str, *, title: str, arch: Architecture, agent: str,
              contract: str = "") -> SequenceDraft:
    q1 = arch.sequences[0]
    loops90 = [lp for lp in arch.loops if lp.open_s <= 100]
    lp = "\n".join(f"- {x.id} ({x.kind}) \"{x.question}\" opens ~{x.open_s}s" for x in loops90)
    prompt = f"""Write the COLD OPEN of "{title}": the first ~90 seconds (210-250 spoken words), starting from this hook
(keep its image, its idea and its best words; you may tighten it; never add framing in front of it):

HOOK: {hook}

It is the start of sequence {q1.id} ("{q1.title}"; beats: {' / '.join(q1.beats)}).
Questions the design opens in the first ~90 s (open at least two of them, staggered, felt through events rather than
announced; close at most one, a micro):
{lp}
Plant the suspense reveals the design plants early (say their anchor words, withhold the explanation).
Pay the title's promise ({', '.join(arch.promise_terms)}) within the first twenty seconds. Give the viewer a stake
and give the viewer who "knows this story" a reason to stay. End on a line that makes leaving feel like a loss.
Obey the embargo list strictly. Two to five short paragraphs.

{LABELS}""" + _pack(contract)
    return client.call(agent=agent, model=model, schema=SequenceDraft, system=WRITER_SYSTEM, prefix=pre, prompt=prompt,
                       effort="low", max_tokens=9000, reserve=0.05)


def open_problems(d: SequenceDraft, arch: Architecture, fs: FactSheet) -> list[str]:
    text = " ".join(s.vo for p in d.paragraphs for s in p.sentences)
    out = hook_problems(text[:2000], arch, fs) if len(text.split()) < 400 else ["far too long"]
    out = [x for x in out if x != "too long"]
    ev = [e for p in d.paragraphs for s in p.sentences for e in s.ev]
    opens = sum(e.startswith("+") for e in ev)
    closes = sum(e.startswith("-") for e in ev)
    if opens < 2:
        out.append(f"opens {opens} questions (2+)")
    if closes > 1:
        out.append(f"closes {closes} questions (at most 1)")
    first = " ".join(text.split()[:55]).lower()
    if arch.promise_terms and not any(has_topic(first, t) for t in arch.promise_terms):
        out.append("title promise not paid in 20 s")
    out += cold_open_problems(text)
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


# ---------------------------------------------------------------- splice passes (open / ending of a finished script)

def para_text(p) -> str:
    return " ".join((x.vo if hasattr(x, "vo") else str(x)) for x in (p.sentences if hasattr(p, "sentences") else p))


def splice_candidates(client, model: str, pre: str, s: DirectedScriptV4, where: str, n: int, *, title: str,
                      agent: str, image_hint: str = "", contract: str = "") -> Splices:
    """`n` sharply different replacements for the first paragraph ("open") or the last paragraph ("end") of a
    finished script, each on one concrete image; written in context (the writer sees what surrounds the region)."""
    ps = s.paragraphs()
    body = "\n\n".join(f"[P{k + 1}] " + " ".join(x.vo for x in p) for k, p in enumerate(ps))
    if where == "open":
        task = f"""Write {n} sharply different versions of the FIRST PARAGRAPH [P1] of this finished script for "{title}"
(the first 15-25 seconds, 35-70 spoken words). Each must hand over cleanly to [P2] exactly as it stands (same facts
still to come, no repetition of what [P2] says next). Pay the title's promise in it.

{IMAGE_RULE}"""
    else:
        task = f"""Write {n} sharply different versions of the LAST PARAGRAPH [P{len(ps)}] of this finished script for
"{title}" (40-120 spoken words). Each follows [P{len(ps) - 1}] exactly as it stands. The opening image is: {image_hint or 'the first paragraph'}.

{ENDING_RULE}
Each version takes a DIFFERENT concrete beat to land on (name it in `image`)."""
    prompt = f"""THE SCRIPT AS IT STANDS (paragraphs numbered)
{body}

{task}

Labels: give every sentence its fact ids (f) and loop/reveal events (ev) with the architecture's ids; the paragraph
link is {'OPEN' if where == 'open' else 'BUT or THEREFORE'}. Numbers in words, no digits. Only the fact sheet's facts.""" + \
        (_pack(contract) if where == "open" else "")
    return client.call(agent=agent, model=model, schema=Splices, system=WRITER_SYSTEM, prefix=pre, prompt=prompt,
                       effort="low", max_tokens=9000, temperature=1.0, reserve=0.03)


def ending_problems(text: str, opening: str, protagonist: str = "", *, person: str = "",
                    values: list[float] | None = None) -> list[str]:
    """An ending that sums up instead of landing: a moral or lesson, a closing question, a last sentence with no
    concrete thing in it, or no word of the opening's image coming back. With `person` (the opening's person): it
    must come back too. With `values` (the script's money figures): the ending may not land on the smallest."""
    out = []
    ss = K.sentences(text.strip()) or [text.strip()]
    last = ss[-1] if ss else ""
    if re.search(MORAL, text.lower()):
        out.append("moral or summary")
    if text.rstrip().rstrip("\"'\u201d").endswith("?"):
        out.append("ends on a question")
    if last and K.concrete_count(last) == 0 and not K.figures(last):
        out.append("the last sentence has no concrete thing in it")
    names = K.content_words(protagonist)
    if opening and not ((K.content_words(text) & K.content_words(opening)) - names):
        out.append("does not pay off the opening image")
    if person and person != "he/she":
        terms = [w for w in K.content_words(person) if w not in ("man", "woman")] or [person.split()[-1].lower()]
        if not any(t in text.lower() for t in terms):
            out.append(f"does not bring back the opening's person ({person})")
    if values and len(set(values)) >= 3:
        from . import shape as SH
        mine = SH.said_values(text)
        if mine and mine[-1] <= min(values):
            out.append(f"lands on the smallest money figure in the script ({SH.fmt_money(mine[-1])})")
    return out


def carry_events(old: list, new: list[DParagraph]) -> list[DParagraph]:
    """Closes and payoffs the replaced paragraphs carried ("-L1", "R:R2") and the new version lacks go onto its
    first sentence, so the loop ledger never loses a payoff silently; opens and re-arms are not carried."""
    have = {e for p in new for x in p.sentences for e in x.ev}
    need = []
    for x in old:
        for lp in getattr(x, "loops", []):
            if lp.op == "close" and f"-{lp.id}" not in have:
                need.append(f"-{lp.id}")
        for r in getattr(x, "reveals", []):
            if r.startswith("R:") and r not in have:
                need.append(r)
    if need and new and new[0].sentences:
        new = [p.model_copy(deep=True) for p in new]
        new[0].sentences[0].ev = list(dict.fromkeys(list(new[0].sentences[0].ev) + need))
    return new


# ---------------------------------------------------------------- sentence edits (the fact patch only)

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
