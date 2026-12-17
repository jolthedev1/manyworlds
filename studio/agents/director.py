"""Director: directed script + word alignment -> shot list (timeline JSON).

The LLM sees the narration as numbered words and writes beats against word index
ranges, so beats snap to the words by construction. Two candidates are written and a
judge picks the one with better visual variety and fit; deterministic pacing checks
run on both first.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel

from .. import knowledge
from ..llm import LLM, dumps
from ..schemas.channel import ChannelBible
from ..schemas.creative import PairwiseVerdict
from ..schemas.shotlist import ShotList
from ..schemas.voice import DirectedScript, WordAlignment
from ..text import tokens

KIT_DOC = Path(__file__).resolve().parents[2] / "renderer" / "KIT.md"

DIRECTOR_RULES = """You cut a premium business/history documentary, not a slide deck.
Coverage and timing:
- Cover every word exactly once: beat 1 starts at word 0, each beat starts right after the previous one ends, the last beat ends on the last word.
- Cuts land at pauses (cut_snap "pause", default) or ON a stressed word (cut_snap "stress"). Never mid-phrase.
- J/L cuts: picture_offset moves this beat's outgoing cut (+0.2..0.6 s = J-cut, next line's audio leads; -0.2..-0.6 = L-cut, this line trails over the new picture). Use them at scene changes, not everywhere.
Edit grammar (craft defaults, not rules):
- energy "high" where the story accelerates: quick runs of 3-4 shots per sentence. energy "hold" on reveals and deliberate silences: let them breathe.
- Vary shot length; the channel bible's pacing is a starting point, the story decides.
Editorial thinking (decide like an editor who has read the whole story; these are concepts, not quotas):
- Read the story context first: the subject, its era and places, the entities and their aliases. "The airline" means
  that airline in that year, not any airplane. Never pick pictures from nouns alone.
- For each moment, know what it is FOR (editorial.purposes: evidence, explain, establish, introduce, anticipation,
  reveal, emotion, humor, metaphor, transition, reinforce) and say why in editorial.why. Set what must be on screen
  (editorial.subject: the specific thing, e.g. "United Airlines 777s parked at O'Hare, 2020") and the media role:
  authentic_evidence (must show the named real subject itself), contextual (real context of the right era and place),
  illustrative (an image of an idea: metaphor, mood, a scene no camera caught).
- Think in sequences: how each shot relates to the one before (editorial.relation: continuity, contrast, match_cut,
  escalation, conceptual, new_scene). Build toward reveals: delay the payoff (editorial.reveal_delay) and hold it.
  Cut when the idea changes, hold when the image is doing the work, move the camera only when movement means something.
- Choose the medium per moment: real footage/photos for real-world subjects and evidence; generated imagery for scenes
  no camera captured, metaphors and (in illustrated properties) as the primary medium; coded graphics where a number,
  comparison, map or document must be SEEN; combinations (graphic over footage, overlay on a photo) when both help.
- Five modalities: authentic footage/evidence; a generated still; an animated generated still (ai_still with
  camera.move parallax: depth, layers, atmosphere; the cheap workhorse for scenes); generated video (ai_i2v, hero
  moments); graphics and mechanisms. Generated media is ALWAYS illustrative: never give a generated beat the media
  role authentic_evidence or contextual, and never let it stand in for what a real place, event or person looked like.
- Property media strategy: {strategy}. Guide shares for this property (runtime; guidance, never quotas): real footage
  {real_min:.0%}-{real_max:.0%}, generated {ai_min:.0%}-{ai_max:.0%}, graphics+evidence {gfx_min:.0%}-{gfx_max:.0%},
  full-screen text cards rarely (<= {text_max:.0%}). Deviate whenever the story is better for it and say why.
- Set source_class (real_broll, ai_still, ai_video, graphic, evidence) with a one-line source_reason. ai_video is for
  hero moments only (cold open, act breaks, reveals); the bible caps how many.
- Never plan news-broadcast footage: recreate it with the evidence kit, or the beat is flagged for a licensed clip.
- Code draws charts, maps, diagrams, type, motion, compositing and camera, not scenes or characters. Scenes and
  people come from real footage or generated imagery; a generated still is then animated by the motion engine
  (depth parallax, layered push, masks). Code-drawn scenic plates are stand-ins only, never a planned look.
Visual priority, per beat (follow it in this order):
1. Real media: licensed stock, editorial, archival (shot.type stock/editorial/archival with a precise search query and real_entity=true for real companies, brands, products, places and people). Also give shot.search: 2-4 archive searches the way a researcher types them, naming the real place, thing or event ("Southern California Logistics Airport stored aircraft", "United Airlines Boeing 777", "NYSE trading floor"), most specific first. Real channels show the real subject: the actual company, place and product, not a generic look-alike.
2. A stylised AI still (ai_still) in the channel's style, with a camera move, for scenes no camera captured. Never real brands, logos or real people.
3. A coded graphic, only where a number, document or route must be SEEN. Graphics are composited over media: give every motion_graphic a `backdrop` (query + dim 0.5-0.7) unless it is a deliberate full-screen moment. Prefer the evidence kit (headline, document, news_card, ticker, route_map) over title cards and bullet lists. Full-screen text cards (title_card, quote, bullet_list, big_number with no backdrop) stay under the bible's max_text_card_share; all graphics under max_graphic_share.
- Explain mechanisms by animating them, not by showing loosely related B-roll: when the narration explains HOW
  something works (where money goes, what a price is made of, a loop that feeds itself, a formula rearranging, a
  shift in supply or demand), use a `mechanism` graphic: template flow (nodes + edges with what moves), breakdown
  (whole_label + parts, highlight the one that matters), cycle (3-6 steps), transform (2-4 lines of the
  expression), or curve_shift (x/y labels + curves with slope and shift). Full screen, no backdrop. Use it where it
  clarifies, not as decoration: a few per video at most, never two in a row. Figures in a mechanism follow the
  data rules: give a source, or say "illustrative" in the source.
- Over footage, use graphic_overlays (lower_third for people/places, number_callout for a figure) instead of cutting away to a card.
- Stage (when the channel brand has a stage; rules in docs/STAGE.md): set people, numbers, documents and weak
  photos INSIDE the stage instead of cutting to raw material: hero_number for the one figure of a moment (land
  sync on the spoken number); portrait_frame / portrait_roster for named people (real photos, B&W); photo_prop
  for a real photo that is low-res, portrait-shaped or only loosely literal; doc_quote (2-4 lines, highlight
  sync) instead of a full-frame filing crop; name_wall for "many institutions"; illustration_plate for a
  generated scene. Full-bleed photos only when sharp, landscape and literal.
Sync:
- Every count-up, highlight or reveal lands on the spoken word: add sync points (word index + event land/highlight/reveal/hit). Put sfx with at_word on reveals.
Visual cues:
- Each script line comes with a SHOW: cue. Honour it: copy the cue into visual_cue on the beat(s) covering that line. If you deviate, set cue_override with the reason.
- Every beat states its intent: what the viewer should see and feel.
- Use acts (id, name, start_word, music mood) for the story's acts so the music changes per act."""


def director_rules(bible) -> str:
    m = bible.source_mix
    return DIRECTOR_RULES.format(strategy=bible.media_strategy.value.replace("_", "-"), real_min=m.real_broll.min, real_max=m.real_broll.max, ai_min=m.ai.min, ai_max=m.ai.max,
                                 gfx_min=m.graphics.min, gfx_max=m.graphics.max, text_max=m.max_text_card)


class ShotListCandidate(BaseModel):
    rationale: str
    shot_list: ShotList


def numbered_words(al: WordAlignment) -> str:
    return " ".join(f"[{i}]{w.word}" for i, w in enumerate(al.words))


def numbered_lines(al: WordAlignment, script: DirectedScript | None) -> str:
    """Narration as numbered words, one script line per row with its SHOW cue and section delivery."""
    if script is None:
        return numbered_words(al)
    rows, k = [], 0
    for sec in script.sections:
        rows.append(f"## {sec.title} [stage: {sec.stage or '-'}; delivery: {sec.delivery or '-'}]")
        for ln in sec.lines:
            n = len(tokens(ln.text))
            rows.append(" ".join(f"[{i}]{al.words[i].word}" for i in range(k, min(k + n, len(al.words))))
                        + (f"   <{ln.visual_cue}>" if ln.visual_cue else "") + (f" (pause {ln.pause_after}s)" if ln.pause_after >= 0.8 else ""))
            k += n
    return "\n".join(rows)


def line_ranges(script: DirectedScript) -> list[tuple[int, int, str]]:
    out, k = [], 0
    for ln in script.all_lines():
        n = len(tokens(ln.text))
        out.append((k, k + n - 1, ln.visual_cue))
        k += n
    return out


def cue_problems(sl: ShotList, script: DirectedScript) -> list[str]:
    """Every scripted SHOW cue is honoured (copied to a beat covering its line) or explicitly overridden."""
    out = []
    for a, b, cue in line_ranges(script):
        if not cue:
            continue
        covering = [bt for bt in sl.beats if bt.words.start <= b and bt.words.end >= a]
        if not any(bt.visual_cue or bt.cue_override for bt in covering):
            out.append(f"cue '{cue[:50]}' (words {a}-{b}) neither honoured nor overridden")
    return out


def direct(llm: LLM, al: WordAlignment, bible: ChannelBible, *, video_id: str, title: str, variant: str,
           script: DirectedScript | None = None, story=None) -> ShotList:
    kit = KIT_DOC.read_text() if KIT_DOC.exists() else "(kit documentation missing)"
    cand = llm.structured(
        agent="director", schema=ShotListCandidate, video_id=video_id,
        system=("You are the director and editor of a premium documentary YouTube channel. You write shot lists.\n"
                + director_rules(bible) + GRAMMAR_NOTE + knowledge.brief("director", tags=["b-roll", "i2v", "captions"])),
        prompt=(f"Channel bible:\n{dumps(bible.model_dump(include={'name', 'angle', 'image_style', 'pacing', 'banned_visuals', 'media_strategy', 'style'}))}\n\n"
                f"Story context:\n{dumps(story.model_dump()) if story is not None else '(none: infer it from the narration)'}\n\n"
                f"Motion-graphics kit (components and their props):\n{kit}\n\nVideo: {title}\nVoiceover duration: "
                f"{al.duration:.1f}s, {len(al.words)} words.\nNumbered narration (one script line per row, its SHOW cue in <>):\n{numbered_lines(al, script)}\n\n"
                f"Word timings (index: start-end seconds), for pacing:\n"
                + ", ".join(f"{i}:{w.start:.1f}-{w.end:.1f}" for i, w in enumerate(al.words))
                + f"\n\nDirection for this candidate: {variant}\n\nReturn the shot list with video_id='{video_id}', "
                f"channel='{bible.id}', vo.file='vo.wav', vo.alignment='words.json'. Leave every asset empty."),
    )
    sl = cand.shot_list.resolve_timing(al)
    if script is not None:
        for a, b, cue in line_ranges(script):  # backstop: carry cues the model forgot to copy
            for bt in sl.beats:
                if bt.words.start <= b and bt.words.end >= a and cue and not (bt.visual_cue or bt.cue_override):
                    bt.visual_cue = cue
    return sl


VARIANTS = [
    "Evidence-led: documents, headlines and transcripts over real footage carry the argument; quick cuts in the escalation.",
    "Scene-led: real footage and stylised scenes carry the story, holds on the reveals; graphics only where a number must be seen.",
]


GRAMMAR_NOTE = (
    "\nEdit grammar: state intent per beat (role, energy, editorial.purposes, editorial.relation, "
    "editorial.reveal_delay). Leave transition_in, picture_offset and shot.camera OUT unless you want a specific "
    "one: the edit grammar then chooses dissolves at scene changes, J-cuts into new scenes, a held beat before a "
    "reveal and varied camera on stills. Anything you set explicitly is kept as is.\n")


def _edit(b) -> str:
    """Source class, purposes and relation: what the judge needs to see the edit, not just the shots."""
    e = b.editorial
    bits = [b.source_class.value] if getattr(b, "source_class", None) else []
    if e is not None:
        bits += [p.value for p in e.purposes] + ([f"rel={e.relation.value}"] if e.relation else [])
    t = b.transition_in.value
    return f" <{' '.join(bits)}>" + (f" {t}" if t != "hard_cut" else "")


def summarize(sl: ShotList) -> str:
    return "\n".join(f"{b.id} {b.start:.1f}-{b.end:.1f}s {b.shot.type.value}{_edit(b)}"
                     + (f"[{b.shot.graphic.component.value}{' over ' + b.shot.backdrop.query if b.shot.backdrop else ' on flat'}]" if b.shot.graphic else "")
                     + f" {b.shot.camera.move.value} {b.energy.value}: {b.intent} | "
                     f"\"{b.text}\"" for b in sl.beats)


def pick_shot_list(llm: LLM, a: ShotList, b: ShotList, *, video_id: str, judge_model: str | None = None) -> ShotList:
    v = llm.structured(
        agent="judge.shot_list", schema=PairwiseVerdict, video_id=video_id, model=judge_model,
        system=("You compare two shot lists for the same narration as a documentary editor: which would look like a "
                "compelling documentary rather than slides (real media and evidence on screen, graphics composited "
                "over footage), fits the words and cues, and has better pacing and sync."),
        prompt=(f"=== A ===\n{summarize(a)}\n\n=== B ===\n{summarize(b)}\n\nSet judge='shot-list-judge', "
                "criterion='visual_variety_and_sync', candidate_a='A', candidate_b='B'."),
    )
    return b if v.preferred.value == "b" else a
