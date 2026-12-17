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
| `illustration_plate` | `src`, `push` (`in`\|`out`\|`none`), `focus_x/y`, `caption`, `grade` (0..1) |

Plan-level settings go in `stage`:
- colours: `base`, `accent`, `secondary`, `muted`;
- backdrop: `texture` (`ledger`\|`plain`), `grain`, `drift`;
- chrome: `bug`, `show_bug`, `chapters[{start_frame, label, number}]`, `chapter_tag` (`stage`\|`always`\|`off`);
- `charts`.

`StageStyle` rejects:
- a light base;
- an accent that is lost on the stage;
- an accent identical to the secondary.
