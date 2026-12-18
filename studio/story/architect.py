"""S1 story mining and S2 the story architect, with their code validation.

    mine(...)          StoryMaterial: scenes, voices in the record, odd exact details, documents, faces, ironies,
                       clocks and the mandatory strangest true detail; STORM-style perspectives ask the questions
    carry_through(...) the protagonist / angle survives this stage boundary, or the run goes back to the angle stage
    design(...)        one architecture under an entry-point constraint (lead model), repaired once from code checks
    problems(...)      the architecture checked in code before anyone writes a word (with a hook contract: the
                       open shows the thumbnail's picture, or the design says which facts forbid it)
    apply_contract(..) the contract's promise terms join the design's (code, not the model's memory)
    summary_md(...)    the design as a person (and a judge) reads it
"""

from __future__ import annotations

import json
import re

from . import shape as SH
from . import textkit as K
from .craft import ARCHITECT_SYSTEM, ENTRIES
from .facts import FactSheet
from .schemas import Architecture, StoryMaterial

PERSPECTIVES = [
    "the protagonist's lawyer, building their side's best story",
    "the company's analyst, who has to justify the decision to the board",
    "a hobbyist who knows the product cold and reads every forum thread",
    "a reporter or regulator looking for the scene nobody filmed",
]

MINER_SYSTEM = ("You mine a documentary's fact sheet for STORY MATERIAL, not claims: scenes (a time, a place, people "
                "acting), people's own words in the record, odd exact details, document lines worth showing, the faces "
                "on every side, ironies and clocks. You invent nothing: every item cites fact ids, and a scene contains "
                "only what the cited facts say happened.")


def mine(client, model: str, fs: FactSheet, *, title: str, brief: str, protagonist: str) -> StoryMaterial:
    persp = "\n".join(f"- {p}" for p in PERSPECTIVES)
    prompt = f"""TITLE / PROMISE: {title}
ANGLE BRIEF: {brief or '(none)'}
PROTAGONIST CHOSEN BY THE ANGLE STAGE: {protagonist or '(choose the person the record follows most closely)'}

{fs.prompt_block()}

{SH.brief_block(fs)}

Method: let each perspective below ask the record three story questions (where is the scene? who said what? what
is the strangest specific?), then answer them ONLY from the fact sheet:
{persp}

Return the story material. Requirements:
- at least 4 scenes, 3 voices, 6 details, 2 documents, every face on every side (name the institution's people if
  the sheet names them);
- mine specifically for {protagonist or 'the protagonist'}: their scenes, their words, their details;
- mine the PEOPLE: every named person and every person the record describes by role (the custodian, the
  inspector, the clerk), with their own words and what they did; the supporting quotes ("SOURCE WORDS") often
  name people the fact rows leave anonymous. If the chosen protagonist is an institution, find the person who
  acts for it or against it;
- strangest_detail: the single strangest TRUE detail in the record, with why it lands;
- respect statuses: never build on an UNVERIFIED or contradicted wording; verbatim_ok only for exact quoted words."""
    return client.call(agent="material.mine", model=model, schema=StoryMaterial, system=MINER_SYSTEM, prompt=prompt,
                       effort="low", max_tokens=12000, reserve=0.02)


def clean_material(m: StoryMaterial, fs: FactSheet) -> tuple[StoryMaterial, list[str]]:
    """Drop items that cite no known fact or only banned facts."""
    dropped = []
    known, banned = fs.ids(), fs.banned_ids()

    def ok(item, label):
        ids = [i for i in item.facts if i in known]
        if not ids or set(item.facts) & banned:
            dropped.append(f"{label}: {getattr(item, 'id', getattr(item, 'name', ''))} cites {item.facts}")
            return False
        return True
    m = m.model_copy(deep=True)
    m.scenes = [x for x in m.scenes if ok(x, "scene")]
    m.voices = [x for x in m.voices if ok(x, "voice")]
    m.details = [x for x in m.details if ok(x, "detail")]
    m.documents = [x for x in m.documents if ok(x, "document")]
    m.faces = [x for x in m.faces if ok(x, "face")]
    m.ironies = [x for x in m.ironies if ok(x, "irony")]
    m.clocks = [x for x in m.clocks if ok(x, "clock")]
    return m, dropped


def name_terms(name: str) -> list[str]:
    parts = [p for p in re.findall(r"[A-Za-z][A-Za-z'.-]+", name) if p.lower() not in K.STOP and len(p) > 2]
    return sorted({name.strip(), *(parts[-1:] if parts else [])} - {""}, key=len, reverse=True)


def mentions(text: str, name: str) -> int:
    return sum(len(re.findall(r"(?<![A-Za-z])" + re.escape(t) + r"(?![A-Za-z])", text, re.I)) for t in name_terms(name)[:2])


def carry_through(stage: str, protagonist: str, *, fs: FactSheet | None = None, material: StoryMaterial | None = None,
                  arch: Architecture | None = None, text: str = "") -> list[str]:
    """The lesson of the v2 live run: the angle chose "Walmart said no", research found nothing on Walmart, and
    the script never mentioned it, while still beating a generic draft 8:0. So at every boundary the chosen
    protagonist must still be there; otherwise the run stops and goes back to the angle stage."""
    if not protagonist.strip():
        return []
    out = []
    if fs is not None:
        n = sum(mentions(f.text, protagonist) > 0 for f in fs.facts.values() if not f.banned)
        if n < 2:
            out.append(f"{stage}: the fact sheet has {n} usable facts about {protagonist} (need 2+); research found no "
                       "story for the chosen protagonist: go back to the angle stage")
    if material is not None:
        blob = json.dumps(material.model_dump())
        sc = sum(mentions(json.dumps(x.model_dump()), protagonist) > 0 for x in material.scenes + material.voices + material.details)
        if mentions(blob, protagonist) == 0 or sc < 2:
            out.append(f"{stage}: story material has {sc} scenes/voices/details for {protagonist} (need 2+): go back "
                       "to the angle stage or research the protagonist")
    if arch is not None:
        p = arch.protagonist()
        same = p is not None and any(t.lower() in (p.name + " " + " ".join(p.aliases)).lower() for t in name_terms(protagonist))
        # the angle named an institution: the design may give the spine to a person, if the institution stays in
        # the cast (the salad-oil design kept "the New York Stock Exchange" as protagonist and lost the story)
        kept = SH.institutional(protagonist) and p is not None and not SH.institutional(p.name) and any(
            any(t.lower() in (c.name + " " + " ".join(c.aliases)).lower() for t in name_terms(protagonist))
            for c in arch.characters)
        if not same and not kept:
            out.append(f"{stage}: the design's protagonist is {p.name if p else 'nobody'}, not {protagonist}")
    if text:
        n = mentions(text, protagonist)
        first = text[: len(text) // 8]
        if n < 6:
            out.append(f"{stage}: the script names {protagonist} {n} times (need 6+)")
        if mentions(first, protagonist) == 0:
            out.append(f"{stage}: {protagonist} is not named in the first eighth of the script")
    return out


CONTRACT_RULES = """THE PACKAGING CONTRACT IS AN INPUT, like the facts. The viewer clicked on that title and that picture:
- promise_terms must include the contract's words; the first sequence's opening scene pays the promise by the
  contract's second mark.
- The thumbnail picture is concrete: the first sequence (its scenes, beats or set piece) SHOWS its elements as the
  record has them. Keep the object the viewer saw; do not trade it for an abstraction or an institution.
- A fact from a secondary source, a press account or a later summary is NOT a reason to drop the picture: say it
  with its attribution ("later accounts describe..."). Only a contradiction or a conflict in the record forbids it;
  then write in `promise`: IMAGE FORBIDDEN: <fact ids> <why>, and open on the nearest true picture."""


def design_prompt(entry: str, *, title: str, thumbnail: str, promise: str, brief: str, protagonist: str,
                  words: tuple[int, int], wpm: int, series: str, past: str, contract: str = "") -> str:
    lo, hi = words
    mid = (lo + hi) // 2
    pack = f"{contract}\n\n{CONTRACT_RULES}\n\n" if contract else ""
    return f"""DESIGN THE STORY.

{pack}TITLE (the click's promise, an INPUT you must pay): "{title}"
THUMBNAIL TEXT: {thumbnail or '(none)'}
PROMISE: {promise or '(derive it from the title)'}
SERIES / FORMAT: {series or 'flagship'}; {lo}-{hi} narrated words at {wpm} wpm (about {lo * 60 // wpm // 60}-{hi * 60 // wpm // 60 + 1} minutes); aim for {mid}.
ANGLE BRIEF: {brief or '(none)'}
PROTAGONIST: {protagonist_line(protagonist)}
ENTRY-POINT CONSTRAINT: {ENTRIES[entry]}

{SPINE_RULES}

WHAT PAST EPISODES ALREADY DID (do NOT repeat their shape, thesis or signature moves):
{past}

Produce the architecture:
1. logline (protagonist, want, obstacle, cost) and the dramatic question (closed in the last 15%).
2. characters: protagonist (want, need, pressure, flaw, interiority lines from the record); the antagonist force
   with a FACE from the documents and its BEST argument; 2-4 supporting by function; the viewer's seat (one decision).
3. sequences: 5-8, each 60-150 s with start_s/end_s covering the whole runtime; Story Circle step; value at stake;
   charge_in -> charge_out (must differ); link_in BUT or THEREFORE (OPEN for Q1); the turn; beats as actions; set
   piece; spine states; at most ONE protagonist_away sequence of <=120 s. SCENES: 1-3 per sequence, each a time,
   a place, the people and what someone DOES, taken from the story material (source: its SC id) or the fact
   sheet (source: fact ids). The sequence OPENS inside its first scene.
4. chain: the beat-to-beat BUT/THEREFORE chain across the whole video.
5. reveals: every reveal with plant and payoff (sequence and seconds) and a one-word anchor that both say. The two
   biggest reveals are SUSPENSE (planted early, explanation withheld).
6. loops: every question the viewer will hold, phrased as they'd say it, with open_s, raise_s (re-arm at least every
   180 s), close_s. Kinds: micro (closes inside 20 s), character, mystery, reframe, suspense, payoff, ONE central
   (closes after 85% of runtime), ONE series (stays open for the next episode). Never 20 s with nothing open; a new
   or raised question every 30-60 s; at least 4 questions open by 90 s; at most 4 active at once.
7. set pieces: 3-5 staged scenes (where, when, who, object/document, turn, visual).
8. visual: one spine diagram with states and the word that fires each; ONE metaphor family for the whole episode
   with 3-6 metaphors that map a RELATION; 3+ gags or ironic cutaways.
9. retention: the predicted drop points (0:30, the ~0:55 context dip, ~3:00, ~6:00, before the ending) and the
   rehook planned at each.
10. embargo: what the viewer must NOT learn before minute N, with the lower-case words that would give it away.
    The cold open may promise the angle, never explain it.
11. midpoint, false_resolution, ending_image (the opening image, changed), series_hook.
12. promise_terms: 1-3 lower-case words from the title the first 20 seconds must say.
13. thesis: the idea the viewer leaves with. It must NOT be "the issuer decides what your points are worth" or any
    past thesis; find the one this story owns.
14. contrast and mechanism (from SPINE FIRST): `contrast` names the two money figures with fact ids; `mechanism`
    the visual mechanism with fact ids and `mechanism_words` the 2-4 words the narration will say. Q1's beats and
    scenes contain both; no embargo item may hold back either.
15. canonical: one line per quantity whose values disagree in the record ("receipts: $136 million [F25]; never
    $82 million or $40 million"). labels: a fixed label for each look-alike entity. person_note: only if the
    protagonist is not a person.
Use only fact ids; invent nothing."""


SPINE_RULES = """SPINE FIRST (before anything else; code checks these):
- List to yourself the three most surprising or visual facts in the record (the sheet, its SOURCE WORDS and the
  MOST VIVID MATERIAL block). The cold open and the second act are built around them.
- The protagonist is a PERSON: a named human, or one the record describes by role ("the custodian"). An
  institution may be the arena, the antagonist or the third-act turn, never the spine. Only if no person in the
  record can carry it, say why in `person_note`.
- The starkest contrast in the record (STARKEST CONTRASTS, first line, unless you have a better one) and its most
  visual mechanism (MOST VISUAL MECHANISMS) land in Q1, inside the first ~150 spoken words. Never embargo them.
- A secondary or later account is said with attribution ("later accounts say"); its source changes the wording,
  never the structure. It is never demoted to a list or the back half.
- The ending brings back the opening's person and image and lands on the largest or most human consequence."""


def protagonist_line(protagonist: str) -> str:
    if not protagonist:
        return "(choose a person from the record)"
    if SH.institutional(protagonist):
        return (f"the angle stage named an institution, {protagonist}. Keep it in the cast (as the arena, the "
                "antagonist or the turn), and give the spine to the PERSON in the record who acts for it, against "
                "it or under it; name that person as protagonist. Only if the record has no such person, keep "
                f"{protagonist} and say why in person_note.")
    return f"{protagonist} (fixed by the angle stage; do not swap)"


def problems(a: Architecture, fs: FactSheet, *, words: tuple[int, int], wpm: int, protagonist: str = "",
             contract=None) -> list[str]:
    out = contract_problems(a, contract, fs) if contract is not None else []
    lo, hi = words
    runtime = hi * 60 / wpm
    if not 5 <= len(a.sequences) <= 8:
        out.append(f"{len(a.sequences)} sequences (5-8)")
    prev_end = 0
    for k, q in enumerate(a.sequences):
        if q.charge_in == q.charge_out:
            out.append(f"{q.id}: charge in == charge out ({q.charge_in}); the sequence does not turn")
        if k and q.link_in not in ("BUT", "THEREFORE"):
            out.append(f"{q.id}: link_in {q.link_in} (BUT or THEREFORE)")
        if q.end_s <= q.start_s:
            out.append(f"{q.id}: ends before it starts")
        if abs(q.start_s - prev_end) > 20:
            out.append(f"{q.id}: starts at {q.start_s}s but the previous sequence ends at {prev_end}s")
        prev_end = q.end_s
    if sum(q.protagonist_away for q in a.sequences) > 1:
        out.append("more than one protagonist_away sequence")
    if a.protagonist() is None:
        out.append("no protagonist")
    if not any(c.role == "antagonist" and c.best_argument.strip() for c in a.characters):
        out.append("no antagonist with a stated best argument")
    centrals = [lp for lp in a.loops if lp.kind == "central"]
    if len(centrals) != 1:
        out.append(f"{len(centrals)} central loops (exactly one)")
    total = prev_end or runtime
    for lp in centrals:
        if lp.close_s < 0.85 * total:
            out.append(f"central loop {lp.id} closes at {lp.close_s}s, before 85% of {total}s")
    if sum(lp.kind == "series" for lp in a.loops) < 1:
        out.append("no series loop (the next episode's question)")
    if sum(lp.open_s <= 90 for lp in a.loops) < 4:
        out.append("fewer than 4 questions open by 90 s")
    for lp in a.loops:
        if lp.kind != "series" and lp.close_s <= lp.open_s:
            out.append(f"{lp.id} closes before it opens")
        if lp.kind != "micro" and lp.kind != "series" and 0 <= lp.close_s - lp.open_s < 10:
            out.append(f"{lp.id} closes within 10 s and is not micro")
        if lp.kind != "series" and lp.close_s - lp.open_s > 180:
            touches = sorted([lp.open_s, *lp.raise_s, lp.close_s])
            if any(b - a > 200 for a, b in zip(touches, touches[1:])):
                out.append(f"{lp.id} goes more than 200 s without a re-arm")
    # the same active-loop cap the script is held to (checks.check_loops): simulate the schedule
    touches = {lp.id: sorted([lp.open_s, *lp.raise_s]) for lp in a.loops}
    worst_t, worst = None, []
    for t in range(0, int(total) + 1, 5):
        act = [lp.id for lp in a.loops if lp.open_s <= t and (lp.kind == "series" or t < lp.close_s)
               and any(0 <= t - x <= 120 for x in touches[lp.id])]
        if len(act) > 4 and len(act) > len(worst):
            worst_t, worst = t, act
    if worst:
        out.append(f"{len(worst)} loops active at once around {worst_t}s ({', '.join(worst)}); the cap is 4 active "
                   "(opened or re-armed within 120 s): stagger the re-arms or close one first")
    for rv in a.reveals:
        if rv.kind == "suspense" and not (0 <= rv.plant_s < rv.payoff_s):
            out.append(f"reveal {rv.id}: suspense needs a plant before the payoff")
        if not rv.anchor.strip() or len(rv.anchor.split()) > 3:
            out.append(f"reveal {rv.id}: anchor must be one word or a short name")
    if sum(r.kind == "suspense" for r in a.reveals) < 2:
        out.append("fewer than two suspense reveals")
    for q in a.sequences:
        if not q.scenes:
            out.append(f"{q.id}: names no scene to open in (time, place, person, action)")
            continue
        for sc in q.scenes:
            if not (sc.when.strip() and sc.where.strip() and sc.who and sc.action.strip()):
                out.append(f"{q.id}: a scene is missing its time, place, person or action")
            ids = re.findall(r"\b(?:SC\d+|F\d+[A-Za-z]?)\b", sc.source)
            if not ids:
                out.append(f"{q.id}: scene '{sc.action[:40]}' cites no story-material scene or fact id")
            unk = fs.unknown([i for i in ids if i.startswith("F")])
            if unk:
                out.append(f"{q.id}: scene cites unknown facts {unk}")
    if not 3 <= len(a.set_pieces) <= 6:
        out.append(f"{len(a.set_pieces)} set pieces (3-5)")
    if not a.embargo:
        out.append("no embargo list (the info-dump guard)")
    if not a.promise_terms:
        out.append("no promise terms")
    used = set()
    for part in (a.characters, a.sequences, a.reveals, a.set_pieces):
        for x in part:
            used |= set(x.facts)
    unk = fs.unknown(sorted(used))
    if unk:
        out.append(f"cites unknown fact ids {unk[:8]}")
    bad = sorted(used & fs.banned_ids())
    if bad:
        out.append(f"builds on banned facts {bad}")
    if not lo <= a.target_words <= hi:
        out.append(f"target_words {a.target_words} outside {lo}-{hi}")
    from .checks import load_corpus
    for ep in load_corpus().get("episodes", []):
        if K.jaccard(K.content_words(a.thesis), K.content_words(ep.get("thesis", ""))) >= 0.45:
            out.append(f"the thesis restates {ep['id']}'s")
    out += carry_through("architecture", protagonist, arch=a)
    out += shape_problems(a, fs)
    return out


def shape_problems(a: Architecture, fs: FactSheet) -> list[str]:
    """The salad-oil lessons, held against the design before anyone writes: a person as protagonist (or a reason),
    the starkest contrast and the most visual mechanism in Q1 and never embargoed, one value per disputed quantity."""
    out = []
    p = a.protagonist()
    if p is not None and SH.institutional(p.name) and not a.person_note.strip():
        out.append(f"the protagonist, {p.name}, is an institution: give the spine to a person from the record (named, "
                   "or by role) and keep the institution as arena, antagonist or turn; or say in person_note why no "
                   "person can carry it")
    q1 = opening_text(a)
    cs = SH.contrasts(fs) if fs.facts else []
    if cs and not a.contrast.strip():
        out.append(f"no `contrast`: name the starkest contrast in the record (e.g. {cs[0].line()[:140]}) and put it in Q1")
    want = SH.parse_contrast(a.contrast) if a.contrast.strip() else None
    if want:
        said = [m["value"] for m in SH.digit_money(q1)]
        for ss in K.sentences(q1) or [q1]:
            said += [m["value"] for m in SH.money_figures(ss)]
        miss = [SH.fmt_money(v) for v in want if not any(SH.close(v, x) for x in said)]
        if miss:
            out.append(f"Q1 (the first ~150 words) does not hold the contrast ({', '.join(miss)} missing from its "
                       "beats, scenes and set piece)")
    ms = SH.mechanisms(fs) if fs.facts else []
    if ms and not a.mechanism.strip():
        out.append(f"no `mechanism`: name the most visual mechanism in the record (e.g. {ms[0][0]}: "
                   f"{', '.join(ms[0][1][:5])}) and show it in Q1")
    words = [w.lower() for w in a.mechanism_words if w.strip()]
    if a.mechanism.strip() and words and not any(re.search(r"(?<![a-z])" + re.escape(w), q1.lower()) for w in words):
        out.append(f"Q1 does not show the mechanism (none of {', '.join(words)} in its beats, scenes or set piece)")
    hidden = []
    pair = want or ((cs[0].big, cs[0].small) if cs else None)  # undeclared: the record's own starkest contrast
    for e in a.embargo:
        if e.not_before_s <= 60:
            continue
        terms = [t.lower() for t in e.anchor_terms]
        if any(t and (t in a.contrast.lower() or t in words) for t in terms) or \
                (pair and any(SH.close(v, x) for v in pair for x in [m["value"] for m in SH.digit_money(e.what)])):
            hidden.append(f"{e.what[:60]} (not before {e.not_before_s:.0f}s)")
    if hidden:
        out.append("the embargo holds back the opening's contrast or mechanism: " + "; ".join(hidden) +
                   ": the best material is the hook, not a payoff at minute seven")
    if SH.value_conflicts(fs) and not a.canonical:
        vc = SH.value_conflicts(fs)
        out.append("no `canonical`: the record gives different values for " + ", ".join(h for h, _ in vc[:4]) +
                   "; choose one per quantity")
    return out


# the record disagrees with itself: the only reasons a design may leave the thumbnail's picture out
FORBIDS = ("CONFLICT", "CONTRADICT")


def sayable(fs: FactSheet) -> list:
    return [f for f in fs.facts.values() if not f.banned]


def opening_text(a: Architecture) -> str:
    """What the design puts in its first sequence: the scenes, beats, turn and set piece the open is written from."""
    if not a.sequences:
        return ""
    q = a.sequences[0]
    parts = [q.title, q.turn, *q.beats, *(f"{sc.when} {sc.where} {' '.join(sc.who)} {sc.action}" for sc in q.scenes)]
    parts += [f"{sp.where} {sp.when} {sp.object} {sp.turn} {sp.visual}" for sp in a.set_pieces
              if sp.sequence == q.id or sp.id == q.set_piece]
    return "\n".join(parts)


def contract_problems(a: Architecture, c, fs: FactSheet) -> list[str]:
    """The design against the packaging contract (studio.ideation): the contract's promise terms are the design's,
    and the first sequence shows the thumbnail picture's elements that the record has. The live salad-oil run's
    architect turned the angle into an institution (the Exchange) and dropped the water-filled tanks because they
    were 'only in secondary sources'; a secondary source is attribution, not a veto. A design may leave a picture
    element out only by naming, in `promise`, the facts that CONFLICT with it (IMAGE FORBIDDEN: F..)."""
    from ..ideation.contract import image_problems, image_terms
    out = []
    terms = {t.lower() for t in a.promise_terms}
    miss = [t for t in c.promise_terms if t.lower() not in terms]
    if miss:
        out.append(f"contract: promise_terms leave out the package's words {miss}")
    facts = sayable(fs)
    img = image_terms(c, [f.text for f in facts])
    gone = image_problems(c, opening_text(a), terms=img)
    if not gone:
        return out
    from ..ideation.signals import stem
    support = {t: [f for f in facts if stem(t) in f.text.lower().replace("-", " ")] for t in gone}
    cited = set(re.findall(r"\bF\d+[A-Za-z]?\b", a.promise.split("IMAGE FORBIDDEN", 1)[1])) \
        if "IMAGE FORBIDDEN" in a.promise else set()
    for t in gone:
        sup = support[t]
        conflicted = [f.id for f in sup if f.effective.upper().startswith(FORBIDS)]
        if cited and conflicted and set(conflicted) & cited:
            continue   # the design names the contradiction that forbids it
        ids = ", ".join(f"{f.id} {f.effective}" for f in sup[:3]) or "the research"
        out.append(f"contract: the first sequence never shows the thumbnail's '{t}' ({ids} has it). The viewer "
                   f"clicked on that picture: put it in Q1's opening scene, attributed if the source is secondary; "
                   "only a conflicting fact may forbid it (write IMAGE FORBIDDEN: <ids> <why> in promise)")
    return out


def apply_contract(a: Architecture, c) -> Architecture:
    """The contract's promise terms are added to the design's (code keeps the package's words, whatever the model
    returned)."""
    if c is None:
        return a
    have = [t for t in a.promise_terms if t.strip()]
    add = [t for t in c.promise_terms if t.lower() not in {h.lower() for h in have}]
    return a.model_copy(update={"promise_terms": have + add}) if add else a


def summary_md(a: Architecture, *, full: bool = True) -> str:
    L = [f"## Design ({a.entry})", "", f"**Logline.** {a.logline}", "", f"**Dramatic question.** {a.dramatic_question}",
         "", f"**Promise.** {a.promise} (terms: {', '.join(a.promise_terms)})", "", f"**Thesis.** {a.thesis}", "",
         "**Cast.**"]
    for c in a.characters:
        L.append(f"- {c.name} ({c.role}; {c.function}). Want: {c.want}. Need: {c.need}. Pressure: {c.pressure}."
                 + (f" Best argument: {c.best_argument}" if c.best_argument else ""))
    L += ["", f"**Viewer's seat.** {a.viewer_seat}", "", "**Sequences.**"]
    for q in a.sequences:
        L.append(f"- {q.id} {q.start_s}-{q.end_s}s [{q.link_in}] {q.title}: {q.value} {q.charge_in}->{q.charge_out}; "
                 f"turn: {q.turn}" + (f"; beats: {' / '.join(q.beats)}" if full else "")
                 + (f"; opens in: {q.scenes[0].when}, {q.scenes[0].where}, {q.scenes[0].action}" if q.scenes else ""))
    L += ["", "**Questions (loops).**"]
    for lp in a.loops:
        L.append(f"- {lp.id} ({lp.kind}) \"{lp.question}\" open {lp.open_s}s, re-arm {lp.raise_s}, close {lp.close_s}s")
    L += ["", "**Reveals.**"]
    L += [f"- {r.id} ({r.kind}) {r.what} [anchor '{r.anchor}'] plant {r.plant_s}s -> payoff {r.payoff_s}s" for r in a.reveals]
    if full:
        L += ["", "**Set pieces.**"]
        L += [f"- {s.id} ({s.sequence}) {s.where}, {s.when}; {', '.join(s.who)}; object: {s.object}; turn: {s.turn}" for s in a.set_pieces]
        L += ["", f"**Visual.** Spine: {a.visual.spine_name} ({len(a.visual.spine_states)} states). Metaphor family: "
              f"{a.visual.metaphor_family}. Gags: {'; '.join(a.visual.gags)}", "", "**Retention map.**"]
        L += [f"- {K.T.mmss(r.at_s)}: {r.risk} -> {r.rehook}" for r in a.retention]
        L += ["", "**Embargo.**"]
        L += [f"- not before {K.T.mmss(e.not_before_s)}: {e.what} ({', '.join(e.anchor_terms)})" for e in a.embargo]
    L += ["", f"**Midpoint.** {a.midpoint}", "", f"**False resolution.** {a.false_resolution}", "",
          f"**Ending image.** {a.ending_image}", "", f"**Series hook.** {a.series_hook}"]
    shape = [(k, v) for k, v in (("Contrast (first ~150 words)", a.contrast),
                                 ("Mechanism (first ~150 words)", a.mechanism + (f" (words: {', '.join(a.mechanism_words)})"
                                                                                if a.mechanism_words else "")),
                                 ("Canonical values", "; ".join(a.canonical)), ("Fixed labels", "; ".join(a.labels)),
                                 ("Why not a person", a.person_note)) if v and v.strip()]
    if shape:
        L += [""] + [f"**{k}.** {v}" for k, v in shape]
    return "\n".join(L) + "\n"


def compact(a: Architecture) -> str:
    """The design as the writers' cached context (JSON without whitespace)."""
    return json.dumps(a.model_dump(), separators=(",", ":"))


def design(client, model: str, entry: str, prefix: str, ctx: dict, *, agent: str, max_tokens: int = 24000) -> Architecture:
    return client.call(agent=agent, model=model, schema=Architecture, system=ARCHITECT_SYSTEM, prefix=prefix,
                       prompt=design_prompt(entry, **ctx), effort="low", max_tokens=max_tokens, reserve=0.12)


def repair(client, model: str, a: Architecture, probs: list[str], prefix: str, ctx: dict, *, agent: str) -> Architecture:
    prompt = (design_prompt(a.entry if a.entry in ENTRIES else "protagonist", **ctx) +
              "\n\nYOUR PREVIOUS DESIGN (JSON):\n" + compact(a) + "\n\nCODE CHECKS FOUND THESE PROBLEMS; return the full "
              "corrected design, changing only what fixes them:\n- " + "\n- ".join(probs))
    return client.call(agent=agent, model=model, schema=Architecture, system=ARCHITECT_SYSTEM, prefix=prefix,
                       prompt=prompt, effort="low", max_tokens=24000, reserve=0.12)
