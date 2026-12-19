"""v2.8 Evolving diagrams in the pipeline: chain scenes of one spec, render a demo, and draft a spec from a beat sheet.

    PYTHONPATH=. python -m studio.diagrams demo SPEC.json OUT.mp4 [--sheet SHEET.jpg] [--scale 0.5]
    PYTHONPATH=. python -m studio.diagrams draft BEATS.md OUT.json [--format story|spec] [--resume OUT.raw.json]

The spec format is studio/schemas/diagram.py; the renderer is renderer/src/kit/stage/SpineDiagram.tsx (component
`spine_diagram`). An episode's spine is data: the director (or `draft_spec`) writes a spec, and every scene that
shows the diagram is a `spine_diagram` graphic chained to the last by `from_state`.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from pydantic import ValidationError

from .schemas.diagram import NUM_KEYS, TEXT_KEYS, DiagramSpec, check_spec
from .schemas.graphics import validate_props

ROOT = Path(__file__).resolve().parent.parent
RENDERER = ROOT / "renderer"


class Chain:
    """Scene props for one diagram across an episode: each call opens where the last scene closed."""

    def __init__(self, spec: DiagramSpec | dict):
        self.spec = spec if isinstance(spec, DiagramSpec) else DiagramSpec.model_validate(spec)
        self.raw = self.spec.model_dump(by_alias=True, exclude_none=True)
        self.last: dict | None = None

    def scene(self, state: str, **kw) -> dict:
        p: dict = {"spec": self.raw, "state": state, **kw}
        if self.last:
            p.setdefault("from_state", self.last["state"])
            if self.last.get("focus") and "from_focus" not in p and p.get("focus") != self.last["focus"]:
                p["from_focus"] = self.last["focus"]
        self.last = {"state": state, "focus": kw.get("focus")}
        return validate_props("spine_diagram", p)


def state_seconds(spec: DiagramSpec, state: str, build: bool) -> float:
    """How long a state's change takes to play out (the last timed change, or the untimed ones in order)."""
    k = spec.state_names().index(state)
    st = spec.states[k]
    prev = None if build else spec.state_names()[k - 1] if k else None
    from .schemas.diagram import resolve
    a = resolve(spec, prev) if prev else None
    b = resolve(spec, state)
    end = 0.0
    n = 0
    for e in spec.elements:
        ch = st.set.get(e.id, {})
        moved = a is None or any(a[e.id][x] != b[e.id][x] for x in NUM_KEYS + TEXT_KEYS)
        if not moved:
            continue
        steps = max((len(str(v).split(" | ")) for kk, v in ch.items() if kk in TEXT_KEYS), default=1)
        leaving = a is not None and a[e.id]["show"] == 1 and b[e.id]["show"] == 0
        if "at" in ch:
            t = float(ch["at"])
        elif leaving:
            t = 0.0  # untimed exits leave first (and quickly: SpineDiagram.tsx)
        else:
            t = n * (min(0.12, st.stagger) if build else st.stagger)
            n += 1
        end = max(end, t + float(ch.get("dur", 0.45 if leaving else 0.9)) + (steps - 1) * 1.0)
    if st.focus and st.focus_at:
        end = max(end, st.focus_at + 1.4)
    if "*" in st.set:
        end = max(end, float(st.set["*"].get("at", 0)) + float(st.set["*"].get("dur", 0.9)))
    return end


def demo_plan(spec: DiagramSpec, *, fps: int = 30, hold: float = 2.4, lead: float = 0.6):
    """A render plan that steps through every state, one chained scene each (built from nothing, then changed)."""
    from .schemas.channel import ChannelBible
    from .schemas.render_plan import RenderBeat, RenderMotion, RenderPlan, RenderSync, RenderTexture
    from .schemas.stage import StageStyle
    from .stage import render_stage
    bible = ChannelBible.model_validate_json((ROOT / "fixtures/channel_business.json").read_text())
    chain = Chain(spec)
    beats, t, marks = [], 0, []
    for i, s in enumerate(spec.states):
        build = i == 0
        secs = (0.3 if build else lead) + state_seconds(spec, s.name, build) + hold
        n = round(secs * fps)
        props = chain.scene(s.name)  # the state is named on the sheet's caption, never over the drawing
        sync = [] if build else [RenderSync(frame=round(lead * fps), event="land")]
        beats.append(RenderBeat(id=f"d{i + 1}", start_frame=t, duration_frames=n, kind="graphic",
                                graphic={"component": "spine_diagram", "props": props}, sync=sync))
        marks.append((s.name, t + n - 3))
        t += n
    plan = RenderPlan(schema_version="1.2", video_id=f"{spec.id}_demo", fps=fps, duration_frames=t, palette=bible.palette,
                      typography=bible.typography, beats=beats, texture=RenderTexture(), brand=bible.brand,
                      stage=render_stage(StageStyle(), [(0.0, chapter_title(spec))]), motion=RenderMotion())
    return plan, marks


def chapter_title(spec: DiagramSpec, limit: int = 24) -> str:
    """The chapter tag: `short_title`, else the title without its parenthetical, cut at a word (never mid-word)."""
    import re
    t = spec.short_title or re.sub(r"\s*\(.*?\)\s*", " ", spec.title or spec.id.replace("_", " ")).strip()
    if len(t) <= limit:
        return t
    words, out = t.split(), ""
    for w in words:
        if len(out) + len(w) + (1 if out else 0) > limit:
            break
        out = f"{out} {w}".strip()
    return out or t[:limit]


def render_demo(spec: DiagramSpec, out: Path, *, sheet: Path | None = None, scale: float | None = None,
                extra_frames: list[int] | None = None) -> list[Path]:
    """Render the step-through MP4 and a stills sheet (the settled end of every state, plus `extra_frames`)."""
    plan, marks = demo_plan(spec)
    out = Path(out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="diagram_"))
    pp = work / "plan.json"
    pp.write_text(plan.model_dump_json())
    stills: list[Path] = []
    if sheet:
        frames = sorted({f for _, f in marks} | set(extra_frames or []))
        subprocess.run(["node", "stills.mjs", str(pp), str(work), "--frames", ",".join(map(str, frames))], cwd=RENDERER, check=True)
        stills = [work / f"frame-{f:05d}.png" for f in frames]
        what = {st.name: (st.what or "").split(":")[0][:60] for st in spec.states}
        labels = {f: f"{n}  {what.get(n, '')}" for n, f in marks}
        contact_sheet(stills, [labels.get(f, f"f{f}") for f in frames], sheet)
    if out.suffix == ".mp4":
        cmd = ["node", "render.mjs", str(pp), str(out)] + (["--scale", str(scale)] if scale else [])
        subprocess.run(cmd, cwd=RENDERER, check=True)
    return stills


CAPTION_H = 30  # the sheet's caption strip under each still (never drawn over the picture)


def contact_sheet(paths: list[Path], labels: list[str], out: Path, cols: int = 3, w: int = 640) -> None:
    from PIL import Image, ImageDraw
    ims = [Image.open(p).convert("RGB").resize((w, w * 9 // 16)) for p in paths]
    rows = (len(ims) + cols - 1) // cols
    h = w * 9 // 16
    sheet = Image.new("RGB", (cols * w + (cols + 1) * 8, rows * (h + CAPTION_H + 8) + 8), (8, 11, 16))
    d = ImageDraw.Draw(sheet)
    for i, (im, lab) in enumerate(zip(ims, labels, strict=True)):
        x = 8 + (i % cols) * (w + 8)
        y = 8 + (i // cols) * (h + CAPTION_H + 8)
        sheet.paste(im, (x, y))
        d.rectangle([x, y + h, x + w, y + h + CAPTION_H], fill=(20, 27, 38))
        d.rectangle([x, y + h, x + 6, y + h + CAPTION_H], fill=(217, 130, 43))
        d.text((x + 14, y + h + 9), str(lab), fill=(226, 220, 205))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=90)


# ---------------------------------------------------------------- drafting a spec from a beat sheet

DRAFT_SYSTEM = """You design ONE evolving diagram for an explainer video: a single drawing built once and then only modified,
so the viewer learns its symbols once. You write it as a JSON spec, never code. Canvas 1920x1080 (16:9), WATCHED ON A PHONE.
Cream line art on navy; ONE accent per state marks what the sentence is about (the state's `accent`, an element id).

Primitives (element `kind`):
- beam: a balance scale (pivot x,y; length = half beam, 420-520; hang = tip to pan; pan_width). Its pans are anchors
  "<beam>:left" / "<beam>:right"; chain points "<beam>:right_chain" (dy = distance down the chain); "<beam>:pivot".
  The beam TILTS BY ITSELF toward the heavier pan: give tokens on pans a `weight`; change weights in states to make it
  tip (it overshoots and settles). Animatable cut_left/cut_right = 1 cuts that chain: the pan and all on it fall away.
- token: a shape (`glyph`: brick seat card coin chip seal lock tag box banknote plane latch dial gate plate key doc) with
  optional text/sub/label; `on` an anchor or another element (dx, dy); `size` scales the shape AND its words;
  `drop: true` falls in; `swing: true` hangs on a string; `change: "flip"` (an ELEMENT field) flips it when its text changes.
  Text may step: "a | b" (two changes in one state).
- container (a tank with a `level` 0..1), flow (from -> to; style pipe|dots|glyphs|arrow; a "glyphs" flow NEEDS `glyph`;
  `rate`, `dir` +1/-1, `width`), arrow, counter (big number; text, or value with prefix/suffix; element field
  `change: "strike"` strikes the old figure), label (font caps|serif|display, font_size), gauge (dial with min/max/suffix;
  `value` springs), stamp (style round|rect), group (x, y, scale animate; elements with `parent` move with it).
Every element: id (snake_case), kind, x/y or on; `enter` (state it appears in), `exit` (state it is gone in); `crop_ok`.
States: [{"name": "S1", "what": "...", "accent": "<id>", "focus": "<foci name>" (omit for the wide view), "set": {"<id>":
{"<key>": value, "at": seconds_after_the_word, "dur": seconds}}}]. The ONLY keys `set` may change: show x y value weight
grey fall rate dir width level scale rot cut_left cut_right strength lit text sub label (plus at, dur). "*" in set applies
to everything on stage (e.g. {"*": {"grey": 1}}). Each state ADDS to the last; nothing is redrawn.

LAYOUT RULES (checked by a validator that measures the render; a spec that breaks them is sent back):
1. Every word renders >= 32px at 1080p, money figures and percentages >= 64px. Rendered = nominal x size x group scale x
   camera zoom (zoom ~1.0-1.2 with fit). Nominal px: label 36 (or font_size), token label 32, counter 96 (its label 32,
   sub 28), gauge label 30 / value 64 (x size), stamp rect 46 / round 34, brick text 56 / sub 24, tag 54 / sub 24
   (text over 9 chars: 30), card 28 / sub 32, box 62 / sub 26, plate 28, gate 38, latch 32. So brick/tag/plate/box
   tokens usually need size 1.3-1.5; labels font_size >= 36; key numbers font_size >= 72.
2. `fit` (default on) zooms the camera so each wide state fills the frame: keep the drawing compact (about 16:9), with
   side parts close to the subject. Name the main thing(s) in "subject" (ids; groups bring their members); they must fill
   >= 60% of the frame. Do not hand-place foci numbers: write a close-up as foci {"name": {"on": [ids], "margin": 80}};
   it is computed so no word is cut.
3. Few words: <= 4 worded elements appear or change their words per state; <= 7 worded elements on screen at once. Let
   old words exit (`exit`, or set "label": "" / "text": "") and let shapes carry meaning.
4. A group drawn below scale 0.75 loses all its words (a miniature is read by shape): put words for it outside the group.
5. No collisions: every word keeps 12px from other words, shapes and lines (a flow's label from its own path: move it with
   the flow's dx, dy). `covers: [id]` is ONLY for a stamp/token laid ON another element on purpose (SPENT on a brick);
   it hides the covered element's words. Never use covers or crop_ok to silence a rule.
6. SHOW THE NUMBERS: every figure the beat sheet says in a state ($, %) must be on screen in that state as words (a
   counter, a tag's text, a label, a gauge's value). A blank tag/box/plate says nothing. `what` is the state's sentence
   with its figures, not a heading. Weights are 0.1-3 (the tilt saturates).
Make every state change obvious without narration.
Return ONLY the JSON object {"id", "title", "short_title", "fit": true, "subject", "foci", "elements", "states"}."""

REPAIR = """The validator measured your spec and found these problems. Fix ALL of them and return the COMPLETE corrected
JSON spec (same format, nothing else). Keep what works; change only what the problems require.

{problems}"""


def draft_spec(beats_md: str, *, llm=None, model: str | None = None, repairs: int = 2, budget_usd: float = 0.25,
               resume: dict | None = None, agent: str = "diagram.draft") -> tuple[DiagramSpec | None, list[str], dict]:
    """Beat sheet -> a DiagramSpec written by the model in full (positions and all), with a repair loop: draft,
    validate and measure (structure, layout_errors, check_spec), feed the problems back, redraft; at most `repairs`
    repairs and `budget_usd` spent. Returns (the last spec that parsed or None, its remaining problems ([] = it passes
    every rule), meta with cost, every attempt and the last raw answer (`meta["raw"]`, kept even when it does not
    validate). `resume` (a saved raw draft) skips the first draft. Prefer `draft_story`: the model writes the story and
    code does the geometry."""
    figures = beat_figures(beats_md)
    system = [{"type": "text", "text": DRAFT_SYSTEM}]
    user = "Beat sheet (the diagram is described under the spine / states):\n\n" + beats_md
    return _draft_loop(system, user, lambda raw: validate_draft(raw, figures), llm=llm, model=model, repairs=repairs,
                       budget_usd=budget_usd, resume=resume, agent=agent)


def _draft_loop(system: list[dict], user: str, validate, *, llm=None, model: str | None = None, repairs: int = 2,
                budget_usd: float = 0.25, resume: dict | None = None, agent: str = "diagram.draft",
                repair: str | None = None) -> tuple[DiagramSpec | None, list[str], dict]:
    """Draft, validate, feed the problems back, redraft (at most `repairs` repairs, `budget_usd` spent); every paid
    answer is kept (`meta["raw"]`) and `resume` starts by repairing a saved one."""
    from .llm import OpenRouterLLM, parse_json
    llm = llm or OpenRouterLLM()
    model = model or "google/gemini-3.1-pro-preview"
    repair = repair or REPAIR
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    meta: dict = {"model": model, "usd": 0.0, "input_tokens": 0, "output_tokens": 0, "cached_tokens": 0, "attempts": []}
    best: tuple[DiagramSpec | None, list[str]] = (None, ["no draft"])
    meta["raw"] = resume
    if resume is not None:
        spec, problems = validate(resume)
        meta["attempts"].append({"usd": 0.0, "valid": spec is not None, "problems": problems, "resumed": True})
        best = (spec, problems)
        if spec is not None and not problems:
            return spec, problems, meta
        messages = messages + [{"role": "assistant", "content": json.dumps(resume, ensure_ascii=False)},
                               {"role": "user", "content": repair.format(problems="\n".join(f"- {p}" for p in problems[:40]))}]
    for attempt in range(repairs + 1):
        body = {"model": model, "max_tokens": 9000, "usage": {"include": True}, "reasoning": {"effort": "low"},
                "response_format": {"type": "json_object"}, "messages": messages}
        resp = llm._send(body) if hasattr(llm, "_send") else llm(body)
        if "error" in resp:
            raise RuntimeError(f"{agent}: {resp['error']}")
        usage = resp.get("usage") or {}
        cost = float(usage.get("cost") or 0)
        meta["usd"] += cost
        meta["input_tokens"] += usage.get("prompt_tokens") or 0
        meta["output_tokens"] += usage.get("completion_tokens") or 0
        meta["cached_tokens"] += (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
        text = resp["choices"][0]["message"]["content"]
        try:
            raw = parse_json(text)
            spec, problems = validate(raw)
        except (ValueError, TypeError) as e:  # not JSON at all
            raw, spec, problems = None, None, [f"the answer was not a JSON object: {str(e)[:200]}"]
        meta["attempts"].append({"usd": cost, "valid": spec is not None, "problems": problems})
        if raw is not None:
            meta["raw"] = raw
            meta.setdefault("raws", []).append(raw)
        if (spec is not None and (best[0] is None or len(problems) <= len(best[1]))) or best[0] is None:
            best = (spec, problems)
            meta["best_raw"] = raw
        if spec is not None and not problems:
            break
        if attempt == repairs or meta["usd"] + cost > budget_usd:
            break
        messages = messages + [{"role": "assistant", "content": json.dumps(raw, ensure_ascii=False) if raw is not None else text[:20000]},
                               {"role": "user", "content": repair.format(problems="\n".join(f"- {p}" for p in problems[:40]))}]
    meta["usd"] = round(meta["usd"], 6)
    return best[0], best[1], meta


# ---------------------------------------------------------------- drafting a story (the model writes no geometry)

STORY_SYSTEM = """You design ONE evolving diagram for an explainer video: a single drawing built once and then only modified,
so the viewer learns its symbols once. Watched on a phone. Cream line art on navy; ONE accent per state marks what the
sentence is about.

You write the STORY of the diagram as JSON: what the parts are, what each belongs to, what each state changes and is
about. You write NO geometry: no x, y, sizes, offsets, paths or camera numbers. Code places every part, sizes every
word for a phone, routes every flow and computes the camera, then measures the result. So spend your effort on the
story: the right metaphor, the right parts, the figures on screen at the right moment, few words.

FORMAT
{"id": snake_case, "title", "short_title" (<= 24 chars),
 "scales": [{"id", "role": "main" | "mini" | "twin", "enter", "exit"}],   (omit for a pipeline story)
 "parts": [...], "states": [...]}

A PART: {"id": snake_case, "kind", "place", "of", ...words, ...behaviour, "enter": "S#", "exit": "S#"}
kind: token (a shape: "glyph" brick seat card coin chip seal lock tag box banknote plane latch dial gate plate key doc;
  words: text, sub, label), counter (a big figure: text, label), label (text; font caps|serif|display), gauge (a dial:
  min, max, suffix, label; value springs), stamp (text; style rect|round; sub), container (a tank: label, level 0..1),
  flow (from -> to: style pipe|dots|glyphs; glyphs need "glyph"; rate, width), arrow (from -> to; "loop": true comes
  round from below back into `to`; may carry a glyph and a label).
place (where it belongs; `of` = what it belongs to):
  on a scale (of = the scale id, default the main one): left_pan, right_pan (several spread out by themselves), pivot
  (hangs under the pivot: the deal's card), chain (on the right pan's chain: a latch, a dial), chain_left, pillar (a gauge
  or counter on the column), base (a gate across the foot);
  beside a part (of = a part id, a flow id, or a pan "<scale>:left" / "<scale>:right"): below, above, left_of, right_of,
  on (an overlay: a stamp on a brick covers it; a lock on a tag locks it). Several below the same thing stack;
  in a pipeline: row (stations left to right in the order listed; connect them with flows);
  the frame: top_left, top_right, bottom_left, bottom_right (side figures; several stack);
  a scale's own words: title (above it), caption (below it) with of = the scale id (a mini scale has no words of its
  own: name it with a caption).
flows: "from"/"to" = a part id, a flow id (its middle), "<scale>:left|right" (a pan), or off_right|off_left|off_top|off_bottom.
emphasis: normal | big | huge (how large its words are drawn; code enlarges anything too small anyway).
weight (on pans: 0.1-3; the beam TIPS BY ITSELF toward the heavier pan), value, level, rate, width, dotted, drop (falls
in), swing (hangs and swings), change: "flip" | "strike" (how a text change looks: strike leaves the old figure struck
through), drift (a dial turns on its own), strength (0.2 = drawn faint, nobody looks: a reveal later sets it to 1).

A STATE: {"name": "S1", "what": the narration's sentence WITH ITS FIGURES, "about": the part it is about (the accent),
 "changes": {"<id>": {"<key>": value, "at": s after the state's word, "dur": s}}, "close_up": [ids] (the camera moves in;
 omit for the whole drawing), "close_up_at": s, "moves": {"<id>": {"place": below|above|left_of|right_of|on, "of": id}},
 "order": [ids], "stagger": s}
changes keys: show weight value grey fall rate dir width level rot cut_left cut_right strength lit text sub label (+ at,
dur). "text": "a | b" steps through two figures in one state. "*" = everything on stage (e.g. {"*": {"grey": 1}}). A
part appears in its "enter" state (timed by changes[id].at) and is gone in its "exit" state. A scale that enters with a
twin role moves the main scale aside by itself. cut_right: 1 on a scale cuts the right chain: the pan falls away.

STORY RULES (a validator checks the compiled drawing and sends problems back):
1. SHOW THE NUMBERS: every figure the beat sheet says in a state ($, %) is on screen in that state as words (a
   counter, a tag's text, a label, a gauge's value). A blank tag/box/plate says nothing. `what` is the sentence with its
   figures, not a heading.
2. FEW WORDS: <= 4 worded parts appear or change their words per state; <= 7 worded parts on screen at once. Let old
   words exit; let shapes carry meaning. Short words (<= 20 characters) read on a phone.
3. ONE THING PER PLACE AT A TIME: two parts in the same place at once are stacked by code, but a crowded place cannot be
   solved; if the validator says two parts cannot be placed apart, give one another place or let one exit.
4. The beam's tilt IS the argument: set weights so the scale is level when the deal is fair and tips as it goes wrong.
5. Every state changes something visible; every state's `about` is the part the sentence is about.
6. NAME EVERY ACTOR: a token that stands for a party (a station in a row, a part in a frame corner, either end of a flow)
   carries its name as "label" (or its words as "text"), e.g. "BANKS", "NYSE", "CUSTOMERS": a bare brick, seal or seat
   says nothing. (Self-evident pictograms need none: plane, coin, banknote, lock, key, chip, dial.)

Worked examples follow; each compiles to a drawing that passes every rule. Study how little they say about geometry and
how much about meaning. Do not copy their parts: design for YOUR beat sheet.

{examples}

Return ONLY the JSON story object."""

STORY_REPAIR = """The validator compiled your story into a drawing, measured it, and found these problems. Fix ALL of them
and return the COMPLETE corrected story (same format, nothing else). Keep what works; change only what the problems
require. You cannot move anything by number: change places, what is on stage at once, words, enter/exit.

{problems}"""

EXAMPLES = (
    ("a scale (ep02 \"The Forever Scale\": a lifetime pass bought for $250K paid once, repaid in seats forever)",
     ROOT / "examples/ep02_aairpass/forever_scale.story.json"),
    ("a pipeline (ep01 \"The Money Pipe\", S1-S4: card spend -> the card partner -> the miles program -> the airline)",
     ROOT / "examples/ep01_airline_bank/money_pipe_subset.story.json"),
)


def story_examples(beats_md: str = "") -> list[tuple[str, dict]]:
    """The worked examples, leaving out the one this beat sheet is the source of (its short title appears in it): a
    draft of that episode would copy the answer, and a test of the drafter on it would measure nothing."""
    out = []
    for note, path in EXAMPLES:
        ex = json.loads(path.read_text())
        if beats_md and ex.get("short_title") and ex["short_title"].lower() in beats_md.lower():
            continue
        out.append((note, ex))
    return out


def story_system(beats_md: str = "") -> list[dict]:
    """The story drafter's system prompt: the format, the rules and the worked examples, as one cached block (the
    same bytes on every call for a beat sheet, so a repair and a resume read it from the provider's cache)."""
    exs = story_examples(beats_md)
    text = STORY_SYSTEM.replace("{examples}", "\n\n".join(
        f"EXAMPLE {i + 1}, {note}:\n{json.dumps(ex, ensure_ascii=False, separators=(',', ':'))}" for i, (note, ex) in enumerate(exs)))
    return [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]


def validate_story(raw: dict, figures: dict[str, list[str]] | None = None) -> tuple[DiagramSpec | None, list[str]]:
    """A drafted story: (None, errors) when it is not a valid story; else compile, solve and measure it: (the spec,
    the problems left in the writer's terms). [] = the compiled drawing passes every rule."""
    from .diagram_story import DiagramStory, build, lenient
    raw, dropped = lenient(raw)
    try:
        story = DiagramStory.model_validate(raw)
    except ValidationError as e:
        return None, dropped + [f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()][:40]
    try:
        spec, problems = build(story, figures)
    except (ValueError, ValidationError) as e:  # the compiled drawing could not be built at all
        return None, dropped + [f"the story could not be compiled: {str(e)[:300]}"]
    return spec, dropped + problems


def draft_story(beats_md: str, *, llm=None, model: str | None = None, repairs: int = 2, budget_usd: float = 0.25,
                resume: dict | None = None, agent: str = "diagram.story") -> tuple[DiagramSpec | None, list[str], dict]:
    """Beat sheet -> a story (the model) -> a placed, solved spec (code), with the repair loop (`_draft_loop`). The
    model never writes geometry; the problems fed back are story-level (figures, word budgets, crowded places)."""
    figures = beat_figures(beats_md)
    user = "Beat sheet (the diagram is described under the spine / states):\n\n" + beats_md
    return _draft_loop(story_system(beats_md), user, lambda raw: validate_story(raw, figures), llm=llm, model=model,
                       repairs=repairs, budget_usd=budget_usd, resume=resume, agent=agent, repair=STORY_REPAIR)


def beat_figures(beats_md: str) -> dict[str, list[str]]:
    """The figures ($, %) the beat sheet's spine table says in each state: `| **S2 Cheap money** | P07 | ... 19% ... |`.
    They come from the source, not from the draft, so a draft cannot pass by leaving its numbers out."""
    import re
    from .schemas.diagram_layout import FIGURE
    out: dict[str, list[str]] = {}
    for m in re.finditer(r"^\|\s*\*\*(S\d{1,2})\b[^|]*\|[^|]*\|(.*)\|\s*$", beats_md, re.M):
        figs = []
        for fm in FIGURE.finditer(m.group(2)):
            if re.match(r"\s*(strength|opacity|of (the )?frame|zoom)", m.group(2)[fm.end():]):
                continue  # a production note ("at 20% strength"), not narration
            f = re.sub(r"\s", "", fm.group(0))
            if f not in figs:
                figs.append(f)
        out[m.group(1)] = figs
    return out


def validate_draft(raw: dict, figures: dict[str, list[str]] | None = None) -> tuple[DiagramSpec | None, list[str]]:
    """Validate a drafted spec: (None, errors) when it cannot be drawn; else (spec, problems): the hard layout errors
    (words too small, cut or colliding, an empty frame), the soft advice (word budgets, blank tags, timing) and, given
    the beat sheet's `figures`, every figure the narration says that the diagram never shows. A draft may not mark
    anything crop_ok (that is an editor's call). [] = it passes every rule."""
    from .schemas.diagram_layout import figure_notes, layout_errors
    try:
        spec = DiagramSpec.model_validate(raw)
    except ValidationError as e:
        return None, [f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()][:40]
    own = [f"{e.id}: a draft may not use crop_ok; lay it out so nothing is cut" for e in spec.elements if e.crop_ok]
    return spec, own + layout_errors(spec) + check_spec(spec) + (figure_notes(spec, figures) if figures else [])


def repair_spec(raw: dict, story: dict | None = None, figures: dict[str, list[str]] | None = None
                ) -> tuple[DiagramSpec | None, list[str], str]:
    """A saved spec that breaks the layout rules, repaired by code alone (no model call, $0): its story re-placed and
    solved when the story is at hand (the diagram stage keeps it as draft_raw_story_*.json), else the spec itself
    re-fitted and solved: cameras recomputed, bare actors named by their ids, parts moved and words grown by the
    layout solver. Returns (the better spec, the problems it still has, which way it was repaired); the problems left
    are what only a re-draft can fix."""
    from .diagram_story import actor_name, build, solve
    tried: list[tuple[DiagramSpec, list[str], str]] = []
    if story is not None:
        try:
            s, p = build(story, figures)
            tried.append((s, p, "story rebuilt"))
        except ValueError as e:
            tried.append((None, [f"the story could not be compiled: {str(e)[:200]}"], "story rebuilt"))
        if tried[-1][0] is not None and not tried[-1][1]:
            return tried[-1]
    r = json.loads(json.dumps(raw))
    if not r.get("fit"):  # a compiled spec: its fitted cameras are recomputed for the repaired drawing
        fitted = {k for k in (r.get("foci") or {}) if k.startswith("fit_")}
        r["foci"] = {k: v for k, v in (r.get("foci") or {}).items() if k not in fitted}
        for st in r.get("states") or []:
            if st.get("focus") in fitted:
                st.pop("focus")
        r["fit"] = True
    ends = {str(x).split(":")[0] for e in r["elements"] if e.get("kind") in ("flow", "arrow") for x in (e.get("from"), e.get("to")) if isinstance(x, str)}
    from .schemas.diagram import SELF_EVIDENT
    for e in r["elements"]:  # a bare party (an end of a flow, a station) reads as nobody: named by its id
        if (e.get("kind") == "token" and not e.get("label") and not e.get("text") and e.get("glyph") not in SELF_EVIDENT
                and ":" not in str(e.get("on") or "") and e["id"] in ends and actor_name(e["id"])):
            e["label"] = actor_name(e["id"])
    try:
        s, _ = solve(DiagramSpec.model_validate(r))
        s2, p2 = validate_draft(s.model_dump(by_alias=True, exclude_none=True), figures)
        tried.append((s2, p2, "spec solved"))
    except (ValidationError, ValueError) as e:
        tried.append((None, [f"the spec could not be solved: {str(e)[:200]}"], "spec solved"))
    ok = [t for t in tried if t[0] is not None]
    return min(ok, key=lambda t: len(t[1])) if ok else tried[-1]


def stale_reasons(spec: DiagramSpec | dict) -> list[str]:
    """Why a saved spec is stale against the current layout rules: every hard layout rule it breaks now (validate_props
    would refuse it, so a plan carrying it renders what the rules no longer allow: salad S3, u044, lopsided; S6, an
    empty ALLIED box and RECEIPTS on its edge). Empty: current."""
    from .schemas.diagram_layout import layout_issues
    spec = spec if isinstance(spec, DiagramSpec) else DiagramSpec.model_validate(spec)
    return [i.msg for i in layout_issues(spec)]


def _specs_in(doc, where: str):
    """Every diagram spec in a saved json: the spec itself, or each spine_diagram's props.spec in a plan/shotplan."""
    if isinstance(doc, dict):
        if "elements" in doc and "states" in doc:
            yield where, doc
            return
        g = doc.get("graphic") if isinstance(doc.get("graphic"), dict) else doc
        if g.get("component") == "spine_diagram" and isinstance((g.get("props") or {}).get("spec"), dict):
            yield f"{where} {doc.get('id', '')}".strip(), g["props"]["spec"]
            return
        for k, v in doc.items():
            yield from _specs_in(v, where)
    elif isinstance(doc, list):
        for v in doc:
            yield from _specs_in(v, where)


def stale_specs(paths: list[Path]) -> list[tuple[str, list[str]]]:
    """Each stale diagram spec under `paths` (json files, or folders searched for them), read only: [(where, reasons)].
    A run's spec goes stale when the rules move on after it was planned (ep02: the miniature off its caption, the
    spent brick out-reading the lit part, cut-ins across the caption plate); rebuild it, never patch it by hand."""
    out, seen = [], {}
    files = [f for p in paths for f in ([p] if p.is_file() else sorted(p.rglob("*.json")))]
    for f in files:
        try:
            doc = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        for where, raw in _specs_in(doc, str(f)):
            key = json.dumps(raw, sort_keys=True)
            if key not in seen:
                try:
                    seen[key] = stale_reasons(raw)
                except ValueError as e:  # it no longer validates at all
                    seen[key] = [f"does not validate: {str(e).splitlines()[0]}"]
            if seen[key]:
                out.append((where, seen[key]))
    return out


def as_render_plan(plan: dict, fps: int = 30) -> dict:
    """A planner shotplan (seconds; shots with props and `syncs` at absolute times; captions of [word, t0, t1]) in
    the render plan's terms the sync audit reads (frames; beats with graphic props and `sync` from the beat's start).
    A render plan is returned as it is."""
    if "beats" in plan:
        return plan
    beats = []
    for s in plan.get("shots") or []:
        f0, f1 = round(float(s["start"]) * fps), round(float(s["end"]) * fps)
        beats.append({"id": s.get("id", ""), "start_frame": f0, "duration_frames": f1 - f0,
                      "graphic": {"component": s.get("component"), "props": s.get("props") or {}},
                      "sync": [{"frame": max(0, round((float(y["t"]) - float(s["start"])) * fps)), "event": y["event"],
                                "target": y.get("target")} for y in s.get("syncs") or []]})
    caps = [{"words": [{"text": w[0], "start_frame": round(float(w[1]) * fps)} for w in c.get("words") or []]}
            for c in plan.get("captions") or []]
    return {"fps": fps, "beats": beats, "captions": caps}


def plan_sync(plan: dict) -> list:
    """Every spine shot of a render plan (or a planner shotplan: as_render_plan), its events against the narration's
    words (diagram_layout.sync_rows): the plan's captions give each word's onset; each shot's props and sync give the
    timing. [SyncRow], frames from each shot's start."""
    from .schemas import diagram_layout as L
    plan = as_render_plan(plan)
    fps = int(plan.get("fps") or 30)
    words = [(w["text"], int(w["start_frame"])) for c in plan.get("captions") or [] for w in c.get("words") or []]
    cache: dict[str, DiagramSpec] = {}
    rows = []
    for b in plan.get("beats") or []:
        g = b.get("graphic") or {}
        if g.get("component") != "spine_diagram":
            continue
        props = g.get("props") or {}
        key = json.dumps(props.get("spec"), sort_keys=True)
        if key not in cache:
            cache[key] = L.compile_spec(DiagramSpec.model_validate(props["spec"]))
        t0, n = int(b["start_frame"]), int(b["duration_frames"])
        ws = [(t, f - t0) for t, f in words if t0 - 3 * fps <= f < t0 + n]
        rows += L.sync_rows(cache[key], props, b.get("sync") or [], ws, n, fps, b.get("id", ""))
    return rows


def plan_name_lands(plan: dict) -> int:
    """Add to each spine shot of a render plan the land syncs that land its parts on their words
    (diagram_layout.named_lands), in place. Returns how many were added."""
    from .schemas import diagram_layout as L
    fps = int(plan.get("fps") or 30)
    words = [(w["text"], int(w["start_frame"])) for c in plan.get("captions") or [] for w in c.get("words") or []]
    cache: dict[str, DiagramSpec] = {}
    added = 0
    for b in plan.get("beats") or []:
        g = b.get("graphic") or {}
        if g.get("component") != "spine_diagram":
            continue
        props = g.get("props") or {}
        key = json.dumps(props.get("spec"), sort_keys=True)
        if key not in cache:
            cache[key] = L.compile_spec(DiagramSpec.model_validate(props["spec"]))
        t0, n = int(b["start_frame"]), int(b["duration_frames"])
        ws = [(t, f - t0) for t, f in words if t0 - 3 * fps <= f < t0 + n]
        old = b.get("sync") or []
        b["sync"] = L.named_lands(cache[key], props, old, ws, n, fps)
        added += len(b["sync"]) - len(old)
    return added


def sync_report(rows: list, fps: int = 30) -> str:
    """The audit as text: the gap distribution (start and landing from the word) and every outlier."""
    import statistics
    named = [r for r in rows if r.word is not None and r.word >= 0]
    out = [f"{len(rows)} events in {len({r.shot for r in rows})} spine shots; {len(named)} named in their shot"]
    for k in ("gap_start", "gap_land"):
        v = sorted(getattr(r, k) for r in named)
        if v:
            q = statistics.quantiles(v, n=10) if len(v) > 1 else v * 9
            out.append(f"  {k:9s}: median {statistics.median(v):+.2f}s  p10 {q[0]:+.2f}  p90 {q[-1]:+.2f}  "
                       f"min {v[0]:+.2f}  max {v[-1]:+.2f}")
    cnt: dict[str, int] = {}
    for r in rows:
        cnt[r.verdict] = cnt.get(r.verdict, 0) + 1
    out.append("  verdicts: " + ", ".join(f"{k} {v}" for k, v in sorted(cnt.items())))
    for r in rows:
        if r.verdict in ("ok", "loose"):
            continue
        e = r.ev
        w = f"word \"{r.said}\" @{r.word / fps:+.2f}s" if r.word is not None else "no word"
        g = f" land {r.gap_land:+.2f}s" if r.gap_land is not None else ""
        out.append(f"{r.verdict:10s} {r.shot} {e.id:16s} {e.what:14s} start {e.start / fps:5.2f}s land {e.land / fps:5.2f}s "
                   f"settle {e.settle / fps:5.2f}s  {w}{g}")
    return "\n".join(out)


def _main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="studio.diagrams")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo")
    d.add_argument("spec")
    d.add_argument("out")
    d.add_argument("--sheet")
    d.add_argument("--scale", type=float)
    d.add_argument("--frames", default="")
    g = sub.add_parser("draft")
    g.add_argument("beats")
    g.add_argument("out")
    g.add_argument("--model", default="google/gemini-3.1-pro-preview")
    g.add_argument("--repairs", type=int, default=2)
    g.add_argument("--budget", type=float, default=0.25)
    g.add_argument("--resume", help="a saved raw draft (OUT.raw.json) to keep repairing")
    g.add_argument("--format", choices=("story", "spec"), default="story",
                   help="story (default): the model writes the story, code places it; spec: the model writes everything")
    r = sub.add_parser("repair", help="repair a saved spec by code alone ($0): re-place its story, or solve the spec")
    r.add_argument("spec")
    r.add_argument("out")
    r.add_argument("--story", help="the story the spec was compiled from (the diagram stage's draft_raw_story_*.json)")
    r.add_argument("--beats", help="the beat sheet, to check every figure it says is on screen")
    st = sub.add_parser("stale", help="report saved diagram specs (a run's, a plan's) the current layout rules fail; "
                        "read only")
    st.add_argument("paths", nargs="+")
    sy = sub.add_parser("sync", help="audit a render plan's spine shots: does the drawing move on its words; read only")
    sy.add_argument("plan")
    sy.add_argument("--fix", help="write the plan with the land syncs its spine shots need (named_lands) here, and "
                    "audit that")
    a = ap.parse_args(argv)
    if a.cmd == "sync":
        plan = json.loads(Path(a.plan).read_text())
        if a.fix:
            plan = as_render_plan(plan)  # a shotplan is written in the audit's frame terms (not a render plan)
            n = plan_name_lands(plan)
            Path(a.fix).write_text(json.dumps(plan, ensure_ascii=False))
            print(f"{n} land syncs added")
        rows = plan_sync(plan)
        print(sync_report(rows, int(plan.get("fps") or 30)))
        return 1 if any(r.verdict not in ("ok", "loose") for r in rows) else 0
    if a.cmd == "stale":
        found = stale_specs([Path(p) for p in a.paths])
        for where, why in found:
            print(f"STALE {where}: {len(why)} rule(s) broken; rebuild the spec from its story or example and recompute "
                  f"the spotlight foci (planner actor_closeups)")
            for w in why[:4]:
                print("   ", w)
        print(f"{len(found)} stale spec(s)" if found else "every spec is current")
        return 1 if found else 0
    if a.cmd == "repair":
        story = json.loads(Path(a.story).read_text()) if a.story else None
        figs = beat_figures(Path(a.beats).read_text()) if a.beats else None
        spec, problems, how = repair_spec(json.loads(Path(a.spec).read_text()), story, figs)
        print(f"repaired ({how}): {len(problems)} problems left")
        for p in problems:
            print("problem:", p)
        if spec is not None:
            Path(a.out).write_text(spec.model_dump_json(by_alias=True, exclude_none=True, indent=1))
        return 0 if spec is not None and not problems else 1
    if a.cmd == "demo":
        spec = DiagramSpec.model_validate(json.loads(Path(a.spec).read_text()))
        for n in check_spec(spec):
            print("advice:", n)
        extra = [int(x) for x in a.frames.split(",") if x]
        render_demo(spec, Path(a.out), sheet=Path(a.sheet) if a.sheet else None, scale=a.scale, extra_frames=extra)
        return 0
    resume = json.loads(Path(a.resume).read_text()) if a.resume else None
    draft = draft_story if a.format == "story" else draft_spec
    spec, problems, meta = draft(Path(a.beats).read_text(), model=a.model, repairs=a.repairs, budget_usd=a.budget, resume=resume)
    if meta.get("raw") is not None:  # every paid answer is kept, valid or not (resume from it with --resume)
        Path(a.out).with_suffix(".raw.json").write_text(json.dumps(meta["raw"], indent=1, ensure_ascii=False))
        Path(a.out).with_suffix(".attempts.json").write_text(json.dumps(meta.get("raws", []), indent=1, ensure_ascii=False))
    if meta.get("best_raw") is not None and a.format == "story":  # the story behind the spec written below
        Path(a.out).with_suffix(".story.json").write_text(json.dumps(meta["best_raw"], indent=1, ensure_ascii=False))
    print(json.dumps({k: v for k, v in meta.items() if k not in ("attempts", "raw", "raws", "best_raw")}))
    for i, at in enumerate(meta["attempts"]):
        print(f"attempt {i}: ${at['usd']:.4f} {'valid' if at['valid'] else 'INVALID'}, {len(at['problems'])} problems")
    for p in problems:
        print("problem:", p)
    if spec is not None:
        Path(a.out).write_text(json.dumps(spec.model_dump(by_alias=True, exclude_none=True), indent=1, ensure_ascii=False))
    print("PASSES every rule" if spec is not None and not problems else "does not pass")
    return 0 if spec is not None and not problems else 1


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
