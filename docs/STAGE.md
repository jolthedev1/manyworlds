# Stage: the house scene grammar (v2.5)

An episode is meant to look like one designed set, not a collage. Before the Stage, an episode mixed five
visual languages: beige paper cards, raw filing crops (walls of Arial cut off mid-word), off-palette investor
slides, random full-bleed photos, and charts with small bars floating in empty space. The Stage replaces all
five with **one stage**. Every real photo, illustration, number and quote is placed on it as an object.

Code: `renderer/src/kit/stage/` (components), `studio/schemas/stage.py` (style and plan contract),
`studio/schemas/graphics.py` (props), `studio/stage.py` (placement and rights rules). Tests: `tests/test_stage.py`.

## The set

| element | what it is | where it is defined |
|---|---|---|
| Stage | Dark ink-navy ground (`#0E1520`) with a soft key light, a mottled print texture, very faint ledger rules (the house motif), drifting dust, an optional **ghost word** (the scene's subject in huge display type at about 4% contrast), a vignette and grain. The layers drift at different rates, so a held frame keeps moving slightly (parallax). | `StageBackdrop` in `Stage.tsx` |
| Accent | **One** accent: burnt orange `#D9822B`, from the ep01 palette and the house treatment. It is deliberately not red. Its deep shade (`#A24F10`, computed so that cream on it reaches 4.5:1) is the full-bleed hero field and the highlighter. | `tokens.ts`, `deep_accent()` |
| Secondary | **One** secondary: paper cream `#EDE3CF` (the brand paper). It is used for type, photo mats and paper pills. | |
| Type | Three roles:<br>1. **Display**: Archivo Black for numbers and titles. Oswald is its condensed cut, reserved for long names.<br>2. **Italic serif**: Playfair Display italic for sub-lines. The upright cut is used for names and retypeset quotes.<br>3. **Labels**: DM Sans 700 in small tracked caps for labels, roles, sources and tags. | `STAGE_FONTS` |
| Chapter tag | A small tag top-left: the chapter number in an accent box, then the chapter name in tracked caps. | `ChapterTag`, `plan.stage.chapters` |
| Channel bug | A tiny bug bottom-right: "◆ *by* Line Item". It replaces the v1.9 corner mark when the plan has a stage. | `StageBug` |

Turn it on with `brand.stage` in the channel bible. `build_plan(..., chapters=[(seconds, label), ...])` then
writes `plan.stage`. A plan without `stage` renders exactly as before; the field is optional and the schema
version is unchanged.

With `stage.charts: true` (the default), every existing full-screen kit graphic (`bar_chart`, `comparison`,
`line_chart`, `timeline`, `title_card`, `big_number`, ...) is also set on the stage. It is re-themed as
follows:
- palette: stage colours (background is ink navy, text is cream, accent is the one accent);
- type: display/label faces;
- `Backdrop`: draws the Stage instead of paper.

Graphics composited over a backdrop are unchanged.

## The scenes and when to use each

| scene | use it for | do not use it for |
|---|---|---|
| `hero_number` | **The** figure of a moment, alone on the full-bleed accent field:<br>- a `pill` above says who/when;<br>- an italic `sub` below says what the number is;<br>- an optional share `bar`.<br>`text` instead of `value` makes a chapter or phrase card ("THE LITIGATION"). | Two numbers (use `comparison`). A figure the narration does not say. |
| `portrait_frame` | A named person: a real portrait, B&W by default, on a cream mat with a nameplate (serif name, tracked-caps role), plus up to 3 fact pills. `setting: "wall"` gives a brass-edged frame on a lit wall with an engraved plaque, for founders and history. | Crowd shots. Any picture that is not of the person named. |
| `portrait_roster` | 2–6 people who act together (a board, the founders, the deal team). Each person drops in on a `reveal` sync. One `highlight` person stays at full strength. | One person (use `portrait_frame`). More than 6 people (use `name_wall`). |
| `photo_prop` | A real photo that cannot carry a full frame: **low-res, portrait orientation, or only loosely literal**. It is shown as a polaroid or print at a slight angle with a shadow. `side` puts a serif title and caps subtitle beside it. `caption` is written on the polaroid strip. | Sharp, literal landscape photos: let those run full-bleed. |
| `doc_quote` | The words of a filing, **retypeset** on the stage:<br>- 2–4 lines (230 chars max);<br>- the highlighter sweeps `highlight` on the `highlight` sync;<br>- a source line in caps;<br>- optionally the real page as a small paper prop (`thumb_src` + `thumb_mark`), so the viewer sees the document exists.<br>**This replaces full-frame filing crops.** | Tables and long passages: cut to the one sentence that matters. |
| `name_wall` | "Many institutions": funds, lenders, creditors in heavy caps. Rows slide at different speeds in alternating directions. ONE name lights up in the accent, steered so it passes its mark on the sync. An optional portrait print sits on the wall. | Fewer than 6 names. Names the viewer must read one by one. |
| `illustration_plate` | A generated flat illustration, full-frame, with the house push (2%/s, capped at +12%, settled 1.5 s before the cut) and the stage grade over it. | Real people, real brands. |

Full-bleed footage and photos still exist (plain image and video beats). The Stage chrome (the bug, plus the
chapter tag when `chapter_tag: "always"`) keeps them in the same set.

### Placement of a real photo (`studio.stage.placement`)

1. A portrait of a named person goes in a `portrait_frame` (or a roster).
2. A photo runs full-bleed only if it is at least 1600 px wide, has an aspect of at least 1.4, and is literal
   (relevance of 0.7 or more).
3. Everything else becomes a `photo_prop`.

### Treatment (`studio.stage.treatment_for`)

Each picture kind gets a default look:
- portraits: `bw`;
- archive prints: `duotone`;
- photos and illustrations: `color`.

Grading is a derivative. A picture whose licence forbids derivatives (see `studio.art.finish.may_finish`) is
shown with `treatment: "none"`, untouched. In that case the frame, mat and shadow carry the consistency.

To pre-bake a still with the same looks, use the `studio.treatment` presets `stage` and `stage_mono`.

## Rules

1. **One stage.** Do not use beige paper cards, flat slides, or raw page crops full-frame. Every object sits
   on the stage or on the accent field.
2. **One accent and one secondary.**
   - Nothing else is coloured.
   - A highlighted bar, name or phrase is the accent.
   - Everything not highlighted is cream at reduced strength.
3. **Three type roles.** Each role has a fixed job:
   - display: numbers and titles;
   - italic serif: the line that says what the number means;
   - caps: labels, roles, sources and tags.

   Do not mix in other faces.
4. **One idea per scene.**
   - `hero_number` shows one figure.
   - `doc_quote` shows one sentence (2–4 lines).
   - `portrait_frame` shows one person.
   - Pills are tags (40 chars max), not sentences.
5. **Land on the word.** Moving parts are tied to sync events:

   | moving part | sync event |
   |---|---|
   | figures | `land` |
   | highlighter sweeps, name-wall lights | `highlight` |
   | roster people and pills | `reveal`, targeted by index |

   Final QC requires a `land` sync on every `hero_number`. Before the word, a `pop` figure waits faintly in place
   (the true value, never a false number), so the field is never empty.
6. **Charts are big.**
   - On the stage, bars are thick and long, values are huge, and the chart body covers 60% of the frame or more.
   - Cut-QC's fill rule still applies to charts.
   - Stage object scenes are exempt from the chart-body rule. Their small tracked caps are judged as chrome.
7. **Real pictures are objects.** Photos never float without a frame:
   - mat and shadow;
   - a slight angle for props (6° at most);
   - a nameplate or caption.
8. **Generated pictures are plates.** They are full-frame, with the house push and the stage grade, and never
   show real people or brands.

## Props quick reference

These are typed in `studio/schemas/graphics.py` with `extra="forbid"`:
- `src` paths are relative to the public dir;
- `build_plan` copies local files into the render via `studio.stage.localise_media`.

| scene | props |
|---|---|
| `hero_number` | `value` \| `text`, `prefix`, `suffix`, `decimals`, `from`, `count` (`pop`\|`roll`), `pill`, `sub`, `label`, `bar {value 0..1, label}`, `tone` (`accent`\|`ink`), `ghost`, `source` |
| `portrait_frame` | `src`, `name`, `role`, `treatment`, `setting` (`stage`\|`wall`), `position`, `size`, `focus_x/y`, `pills[]`, `badge`, `plaque`, `ghost` |
| `portrait_roster` | `people[{src, name, role, highlight, focus_x/y}]` (2–6), `title`, `pills[]`, `treatment`, `ghost` |
| `photo_prop` | `src`, `style` (`polaroid`\|`print`), `aspect`, `rotate` (±6), `side`, `title`, `subtitle`, `caption`, `pill`, `pill_tone`, `treatment`, `focus_x/y`, `ghost` |
| `doc_quote` | `text` (≤230), `highlight` (must be in the text), `source`, `doc_label`, `thumb_src`, `thumb_mark {x,y,w,h}`, `thumb_focus_y`, `ghost` |
| `name_wall` | `names[]` (6–48), `highlight` (one of the names), `rows` (2–5), `label`, `sub`, `portrait {src, name, role, treatment}` |
| `illustration_plate` | `src`, `push` (`in`\|`out`\|`none`), `focus_x/y`, `caption`, `grade` (0..1); v2.6: `layers[{src, depth}]` (2–6, far to near), `lights[{kind lamp\|window\|glow, x, y, r, w, h, layer}]`, `motes`, `dolly` (`in`\|`out`\|`left`\|`right`) |

Plan-level settings go in `stage`:
- colours: `base`, `accent`, `secondary`, `muted`;
- backdrop: `texture` (`ledger`\|`plain`), `grain`, `drift`;
- chrome: `bug`, `show_bug`, `chapters[{start_frame, label, number}]`, `chapter_tag` (`stage`\|`always`\|`off`);
- `charts`.

`StageStyle` rejects:
- a light base;
- an accent that is lost on the stage;
- an accent identical to the secondary.

## The Money Pipe (v2.7): one evolving diagram

`money_pipe` is ONE diagram built once and then only modified, so the viewer learns its symbols once. It shows
a member's card swipe flowing through a card partner into the loyalty program and on to the airline. Its
tokens are told apart by **shape**, all drawn in cream:

| Token | Shape |
|---|---|
| member | card |
| card partner | banknote |
| program | reservoir |
| airline | engraved seal |
| lenders | ledger |
| offshore company | flagged box |

Pipe thickness is flow, and the dots run the way the money goes. The ONE accent marks what the sentence is
about (`accent`; the default depends on the state).

**States.** Each state adds to the last:

| State | What it adds |
|---|---|
| S1 | machine |
| S2 | pandemic: flights a trickle, partner halved, outlet reversed, reservoir up |
| S3 | valuables lift into the box |
| S4 | DAILY valve sweeps to the ledger; ownership line box → seal |
| S5 | exits locked, tripwire across SHUT DOWN, chained "new program" door |
| S6 | the unlocked FULL DISCRETION dial; the card twice |
| S7 | three copies and a counter |
| S8 | ledger leaves, box goes grey |
| S9 | the "owed to members" gauge |

The four exits (fears) can be shown before S3 with `exits: true`. `light` lists elements that light in turn
on `reveal` syncs.

**Chaining.** Give a pipe scene `from_state` (and optionally `from_focus`) equal to the previous pipe scene's
`state`/`focus`. It then opens exactly as that scene closed and plays the change on its `land` sync.
- The dots flow on absolute time, and the scene skips the house micro-creep, so a hard cut between two
  chained pipe scenes is invisible.
- Leave `from_state` out only on the first pipe scene: it builds from nothing.
- `focus` moves the camera to a part of the drawing: `machine`, `inlets`, `card`, `reservoir`, `exits`, `box`,
  `valve`, `ledger`, `dial`, `seal`, `gauge`. Without it the camera rests where the state is best seen.

## Evolving diagrams (v2.8): one spec per episode, one component

`spine_diagram` draws ANY episode's evolving diagram from a declarative spec, so a new episode's spine is data,
not a new component. The Money Pipe stays as it was; `examples/ep01_airline_bank/money_pipe_subset.diagram.json`
re-expresses its S1-S4 in the spec, and `examples/ep02_aairpass/forever_scale.diagram.json` is ep02's Forever Scale
(S1-S9 of its beats.md), with no episode code.

**The spec** (`studio/schemas/diagram.py`, `DiagramSpec`):

| Primitive (`kind`) | What it is |
|---|---|
| `beam` | a balance scale: pivot `x, y`, `length` (half), `hang`, `chain`, `pan_width`. Anchors `<beam>:left`, `:right`, `:left_chain`, `:right_chain` (`dy` down the chain), `:pivot`. |
| `token` | a shape (`glyph`: brick, seat, card, coin, chip, seal, lock, tag, box, banknote, plane, latch, dial, gate, plate, key, doc) with `text`, `sub`, `label` |
| `container` | a reservoir with a `level` |
| `flow` / `arrow` | `from` -> `to` (an element, an anchor or `[x, y]`), `via`; style `pipe`, `dots`, `glyphs` (a stream of a glyph), `arrow` |
| `counter` | a big number: `text`, or `value` with `prefix`/`suffix`/`decimals`; `change: strike` strikes the old figure |
| `label`, `gauge`, `stamp` | words (caps, serif, display); a dial whose needle springs to `value`; a stamp that lands |
| `group` | `x, y, scale` animate; members (`parent`) move with it |

Every element can sit `on` another (it moves with it), `enter` and `exit` a state. **States** are diffs: `set` maps
an element id (or `*`: everything on stage) to the keys it changes (`show x y value weight grey fall rate dir width
level scale rot cut_left cut_right strength lit text sub label`) plus timing `at`/`dur` (s after the land). A text
may step twice in one state (`"$600K | $1M+"`). Each state names its `accent` (one subject) and may name a `focus`
(`foci: {name: [x, y, zoom]}`) and `focus_at`.

**The physics is not posed.** A beam's angle is a damped spring pulled toward the `weight`s actually on its pans:
change a weight and it tips, overshoots and settles; `cut_right` drops the pan and everything on it, and the beam
swings back. Gauge needles spring; `drop` tokens fall with gravity and squash on impact; `swing` tags swing when
they change; flows run on absolute time.

**Chaining** is the Money Pipe's: `studio.diagrams.Chain(spec).scene(state, **kw)` gives each scene's props with
`from_state`/`from_focus` from the last; the scene opens exactly as the previous one closed and plays the change on
its `land` sync. A land sync targeted at an element id lands that element on its own word (`<id>#2`: the second
step of a stepped text). `hide` holds an element's change for a later scene, `reveal` plays it again, `light`
flashes elements on `reveal` syncs (a lit dial ticks one notch).

**Layout is measured, not eyeballed** (`studio/schemas/diagram_layout.py`). It is a model of the renderer at rest
(beam tilt from the weights, anchors, groups, glyph boxes, and every word's size from `TXT`, which the renderer
shares). It drives:
- **fit** (`fit: true`, the default): each wide state's camera fits the drawing to the 90% safe area. A state keeps
  the previous camera unless the drawing changed.
- **auto-focus**: a focus `{"on": [ids], "margin": 80}` is computed from those boxes, then widened until no word is
  cut.
- **hard rules** (`layout_errors`; `spine_diagram` props are rejected when one is broken):
  - every word is >= 32 px as rendered (size x group scale x zoom), and money figures and percentages are >= 64 px;
  - no word is cut by the frame at a state's camera (shapes may bleed; mark a deliberate word bleed `crop_ok`);
  - the wide view's `subject` fills >= 60% of the safe area;
  - no collisions: a word keeps >= 12 px from every other word, solid shape and line (beam, chains, pipes, its
    own flow path). A word on its own opaque shape (a brick's figure) is only hidden by what is drawn above it. An
    overlay meant to hide something says `covers: [id]`; the covered element's words then hide, in the renderer and
    the checker. `dx`/`dy` on a flow move its label. `covers` must come from a stamp or token that actually lies on
    the covered element;
  - the state's accent is never cut by the frame (beams and flows may bleed).
- **The story must be shown** (`figure_notes`; the drafter checks it against the beat sheet): every $ or % figure that
  the beat sheet's spine table says in a state (`beat_figures`) is on screen at that state's start or end. A blank
  tag, box or plate is flagged. A draft may not use `crop_ok`.
- **budgets** (`check_spec`): <= 4 worded elements new per state, and <= 7 on screen at once.

A group drawn below 0.75 drops its members' words: a miniature is read by shape. `compile_spec` gives the renderer
numbers only.

**Tools.**
- `python -m studio.diagrams demo SPEC.json OUT.mp4 --sheet SHEET.jpg` renders a step-through and a stills sheet.
  The sheet captions sit under each still, never over the drawing.
- `python -m studio.diagrams draft BEATS.md OUT.json` drafts a spec from a beat sheet, then repairs it:
  1. `validate_draft` returns the schema errors, `layout_errors` and `check_spec` problems, each with its fix
     ("raise size to >= 1.3").
  2. Those problems go back to the model.
  3. It redrafts, at most twice and within `--budget` (USD).
  Every paid answer is kept in `OUT.raw.json`, even when it is invalid; `--resume OUT.raw.json` continues repairing
  it instead of drafting from scratch.

**Stories (v2.9): the model writes the story, code does the geometry** (`studio/diagram_story.py`). A drafted spec
asked the model for pixels, and it got them wrong. A `DiagramStory` asks only for what a writer knows:
- the parts: kind, glyph, words, weight, enter/exit, and where each belongs, in words: `place` (`left_pan`,
  `right_pan`, `pivot`, `chain`, `pillar`, `base`; `below`/`above`/`left_of`/`right_of`/`on` + `of`; `row` for a
  pipeline; the frame corners; a scale's `title`/`caption`);
- the states: `what` (with its figures), `about` (the accent), non-geometric `changes`, `close_up` ids, `moves`.

The pipeline:
1. `place_story` places every part on its anchor or beside what it belongs to, measured with the layout model. It
   spreads a pan's load, stacks parts that share a place at the same time, routes flows between parts (facing edges,
   lanes, elbows, loops), and lays out the mini and twin groups (a twin's entrance moves the main scale aside).
   Close-ups become computed foci.
2. `solve` fixes what `layout_issues` measures (the structured form of `layout_errors`). A small word grows. In a
   collision, the lighter part is pushed clear: a beam never moves, a pan's load moves sideways only, a flow bends
   or slides its label. A part pushed back and forth is placed by searching the spots around it.
3. Anything left goes back to the writer in story terms: "too much in one place at once", never "dx".

`examples/*/*.story.json` are the two worked examples (Forever Scale, Money Pipe S1-S4); each compiles to a drawing
that passes every rule. They sit in the drafter's system prompt as one cached block. Drafting an episode leaves out
its own example, so a test of the drafter measures the drafter, not a copy. `draft` uses stories by default;
`--format spec` is the old full-spec drafter.

## Motion (v2.6): continuity between scenes

Every field below is optional. A plan without them renders exactly as before: it takes the v1 beat path, and
`tests/test_motion.py` holds golden frames of such a plan (`fixtures/motion/`) that the renderer must reproduce
pixel for pixel. The director's helpers are in `studio/motion.py`; `check_motion(plan)` lists anything the
renderer would quietly fall back on.

### The rule: every cut says what connects the two scenes

Pick the transition by the relation between the scenes, not for variety:

| relation | use | how |
|---|---|---|
| the same thing, seen again (a number becomes its bar; a highlighted name becomes the portrait; the quoted figure becomes the hero number) | **carry** | `motion.carry(plan, beat, source_slot, target_slot)` |
| the same argument, next step (21% then 68%; the roster then the CEO) | **one camera move** | `motion.sequence(plan, [ids], direction=...)` |
| a new piece of evidence laid on the table | `slide` | the next scene slides up over the last like a sheet of paper |
| a turn in the story, a reveal | `whip` | hard, fast, motion-blurred; at most two a minute |
| a new chapter | `iris` | the accent disc opens from the centre with the next scene inside it |
| time passes, a different place | `dip_to_black` or `crossfade` | as before |

`transition_frames` (2–45) overrides any transition's length. Defaults: crossfade 12, dip 9, whip 10,
slide 16, iris 18, push / pan 22, carry 20 (`plan.motion.carry_frames`).

### Carry (shared element)

`beat.carry = {source, target, reveal, frames}` on the incoming scene: the `source` element of the previous
scene flies (one eased arc, size interpolated in log space) to where the `target` element of this scene sits,
crossfading into it, and the target does not play its own entrance. `reveal`:
- `expand`: the new scene opens out of the flying element (a clip growing from its box to the frame);
- `cut`: the new scene is there at once, only the element flies;
- `auto` (default): `expand` on a plain cut, the plan's transition otherwise (inside a camera move: the pan).

Slots (`studio.motion.CARRY_SLOTS`, `data-carry` in the components):

| scene | slots |
|---|---|
| `hero_number` | `figure`, `pill`, `sub`, `bar` |
| `bar_chart` | `value:<i>`, `bar:<i>`, `highlight` (the highlighted bar's value) |
| `portrait_roster` | `person:<i>`, `name:<i>`, `highlight` (the highlighted person) |
| `portrait_frame` | `portrait`, `name` |
| `doc_quote` | `highlight` (the highlighted words), `quote`, `thumb` |
| `photo_prop` | `photo`, `title` |
| `name_wall` | `highlight`, `portrait` |
| `illustration_plate` | `plate` |
| `title_card` | `title` |

Rules: carry only the same thing (a figure to the same figure, a face to the same face). A carry whose slot is
missing in either scene renders as the plain transition (and `check_motion` says so). One carry per cut.

### Sequences (one continuous camera move)

`plan.sequences[{id, beats, direction, drift, pan_frames}]` (or `motion.sequence(plan, ids, ...)`): the beats
are laid side by side on one set (`direction` right/left/down/up) and the camera pans from one to the next
over `pan_frames`, then keeps drifting (`drift` px/s) while a scene holds. There is one backdrop for the whole
move: the ink, the key lights, the ledger, the ghost words, the dust and the grain carry on across the cut
at their own depths (texture slower than the scenes: parallax). An accent-field scene (a hero number, a title)
is an accent panel on the same set. Scenes ride the camera with a directional motion blur while it moves.

Rules: 2 or more scenes a sequence (keep it to 2–4: a long pan is a slideshow); only Stage scenes (graphic beats without a backdrop); consecutive and contiguous.
Consecutive `push` transitions between Stage scenes form a sequence on their own (direction right).
The chapter tag holds steady across a pan or a carry.

### Micro-motion

`plan.motion = {micro: true}` (`motion.house_motion(plan)`): nothing on the stage stands still longer than
about two seconds, and nothing wobbles or bounces:
- the key light wanders; the scene's objects creep (a few px and +1.2% over the scene);
- highlighted bars and hero share bars get a slow sheen every ~4 s; so does the quote highlight after its sweep;
- plates live (below).

### Living plates (illustration life)

`studio.plate_depth.plate_props(image, public_dir, rel_dir)` gives an `illustration_plate` its depth layers
(`split_plate`: Depth Anything 3 Mono-Large, Apache-2.0, ONNX on CPU, about 12 s a plate, cached by content)
and its lit windows. The renderer then dollies through the layers (nearer layers zoom and truck more: 2.5D
parallax), flickers lamps, breathes glows, twinkles windows (a few go dark and come back) and floats dust motes
in the lamp light. Without a depth model the plate keeps the house push.
- The split puts band edges in the gaps of the depth histogram and keeps mattes near-binary; stacked at rest
  the layers are the original picture. A continuous surface cut by a band (an angled door, a floor) can show a
  small seam at the end of the dolly: prefer `dolly: "left"`/`"right"` (less zoom) for such plates.
- Lamp detection is unreliable on generated plates: name lamps in `lights` (`{kind: "lamp", x, y, r, layer}`
  in % of the frame). Windows are found automatically (warm, small, bright on a dark ground, far away).
- Plates only: never split a real photograph of a person.

### Checking motion

- `check_motion(plan)` before rendering; `tests/test_motion.py` for the contract.
- Cut QC knows the designed way into a beat (`cut_qc.transition_length`: the transition, carry or pan length),
  so a pan or a carry flight is not read as a pop; a jump after it still is.
- Watch every transition frame by frame around the cut (-3..+25 frames): no blank frame, no element that
  appears or vanishes on one frame, the frame-diff curve a single smooth hump.
