# The look: one style, six worlds

Line Item kept its style consistent, and that turned into every shot looking the same. The ep01 v8 slice spends 100% of its designed shots on a single navy ground (#121924), at 0% light, with a frame-luma range of 0.10. The fix is to hold the **style** fixed and let the **frame** move. The style DNA below never changes. What changes is the world a shot is set in, and the planner chooses worlds by rule.

Sources of truth:

| What | Where |
|---|---|
| tokens | `studio/craft/brand_tokens.json` → `look` (generated into `renderer/src/kit/stage/brand.gen.ts` as `LOOK_TOKENS`) |
| range rules | `studio/craft/variety.yaml` → `range` |
| world search | `studio/look.py` |
| sets | `renderer/src/kit/worlds/` |
| pixel QC | `studio/editorial/distinct.py` |
| boards | `tools/look_boards.py` |

## 1. Style DNA (fixed in every world)

| | |
|---|---|
| Type | Four house faces, one scale. The display face is for figures, an italic serif for what a figure means, tracked caps for labels and sources. |
| Line | Engraved line art. 3 px strokes, 1.25 px hairlines, round caps and joins, one weight per drawing, no gradients inside shapes, hatching for shade. |
| Accent grammar | The accent marks the **one** thing that matters in the frame: a highlighter sweep, a circled figure, a lit node, a route. It is never decoration and never appears twice in a frame. Its hue stays in the ember family (8–38°), and each world sets the value. Stamps and props are ink, not accent. |
| Grain and texture | Printed matter. Every ground has tooth: mottle on the Vault, fibre on the Desk and Archive, plate tone on the Map Room, film grain on the Street. Grain opacity is 0.07. |
| Corners and chrome | Square tags, a tick mark and the diamond bug. Radius 0, pills at 0.28. No rounded cards, glass or glow. |
| Light | One key light per world, from the upper left. Every physical object gets a contact shadow and a soft cast shadow. |
| Motion | Expo-out for entrances, a spring (damping 11, stiffness 190) for landings, nothing linear. 24-frame settle; the set breathes under 1.5%. |
| Captions | Identical in every world: label face 800, white on an ink tape, the spoken keyword in the world's accent. |
| Sound (spec only) | Paper and ink foley under the Desk and Archive (slide, stamp, pen), low room tone under the Vault, one struck note on a Spotlight landing. |

## 2. The worlds

A world re-points the Stage tokens through `WorldTheme`, so every kit component works unchanged in every world. On light worlds base becomes paper and secondary becomes ink; pills, the photo mat and the duotone follow. The world draws its ground under the content and its light, props and grain over it (`WorldFrame`).

| World | Ground | Used for | Set dressing |
|---|---|---|---|
| **Vault** (dark) | navy #0E1520, warmed or cooled by the act | mechanism and diagram moments only | the existing Stage |
| **Desk** (light) | walnut #6F4C30, paper #FAF7F0 | documents, quotes, evidence | manila folder, second sheet, paper clip, pen (3 seeded positions), ink stamp FILED/RECEIVED/EXHIBIT/COPY, blinds on cool acts and set pieces, lamp falloff |
| **Archive** (light) | cream ledger #F0E7D3, ink #1B1A17, red #B8401F | numbers, comparisons, timelines, ledgers | blue rules, red double margin, money columns, guilloche, engraved hatch vignette |
| **Map Room** (light) | #E9E4D4, sea #C9D7D4 | places, routes, where the money went | contours, graticule, rhumb lines, compass rose, scale bar, neatline (no fake coordinates) |
| **Street** | full-bleed footage or photo | the real world | house grade (contrast 1.1, saturation 0.74, cool shadows, warm highlights), lower-left place and date title |
| **Spotlight** (dark, or light bone) | a bold field set by the act: cobalt, bottle, amber, oxblood; bone in the resolution act | the hero number and the chapter turn | soft light, paper tooth, halftone corner, vignette |

Act temperature: `range.temperature_arc` maps act position to a temperature from −1 (cool) to +1 (hot), which by default runs cool, then neutral, hot, and resolves cool. Temperature picks the Spotlight field, tints the Vault ground, and decides whether the Desk gets blinds.

## 3. Range rules (`variety.yaml → range`), kept by construction

- Every 2-minute window (stepping 15 s) has at least **3 worlds**, and no world takes more than **40%** of it (Vault 45%).
- At least **30%** of runtime is on light grounds, and at least 15% of every window.
- No non-Vault world runs longer than **24 s**.
- **One set piece per act.** The pick order is a flagged shot, then a `set_piece_moves` shot, then a Desk or Map shot of 6 s or more.
- **Composition** never repeats more than 3 times in a row, with at least 3 compositions per 60 s. **Scale** has at least 2 per 60 s, and a macro insert comes every 90 s. These are linted at minor severity and not yet searched; see the limits below.
- `affinity` lists which worlds each vocabulary move may be set in. Footage and stills always go to the Street, and moves not in the table go to the Vault.

### How the planner keeps them

1. **Inside the shot beam** (`studio/planner/search.py`): `Planner.look = WorldPressure(R)` adds a soft term at weight 0.35. It scores each candidate by the world it would most likely get. An over-full world in the open window costs. A light world is worth more while the cut is behind its light pace. A long run in one non-Vault world costs. Without this term the shot search can choose 2 minutes of diagrams, and no world pass can then make them light.
   - Weight 0.35 kept the planner's existing tests green.
   - At 0.35, the test episode went from 8 world violations to 0. At 0.5 it had 3, because the term starts fighting the other budgets.
2. **After the shots are chosen** (`plan_shots` → `assign_worlds`): a second beam search (width 24) assigns one world per shot from that shot's allowed worlds. It scores affinity, rotation, the window shares, the light pace and the runs, and records any rule it cannot keep in `report["violations"]`.
3. `realize` writes `RenderBeat.world` (via `apply_worlds`). `ShotPlan.stats["worlds"]` carries the report.
4. `lint_worlds(plan)` re-measures the rules on the RenderPlan, and `distinct.py` measures the pixels.

## 4. Visual-distinctness QC (`studio/editorial/distinct.py`)

Each shot is sampled once it has settled. It is described by:
- a pHash;
- a 16×9 edge-layout grid;
- a 15-bin palette histogram;
- a "look" vector: luma mean and spread, saturation, edge density, ground share and ground colour.

Shot distance is `0.12·phash + 0.13·layout + 0.30·colour + 0.45·look`. The cut-level checks are:
- near-duplicate consecutive cuts and 30 s windows;
- luma range;
- palette entropy;
- one-ground share;
- light share;
- a 0–100 **sameness** score, plus `sameness_designed` over graphic beats only, so that footage cannot hide a monotonous graphics package.

Thresholds are in `range.distinct`.

```
python -m studio.editorial.distinct cut.mp4 --plan plan.json --offset 200
```

Measured on the ep01 slices (200–290 s):

| | v8 | v9 | sequence board (worlds) |
|---|---|---|---|
| sameness (all shots) | 57.2 | 23.1 | 5.0 |
| sameness, designed shots | 67.2 | 68.6 | 0.0 |
| one-ground share, designed | 100% | 100% | 25% |
| light share | 0% | 25.6% (footage only) | 50% |
| luma range (p90 − p10) | 0.10 | 0.43 | 0.65 |
| palette entropy | 0.14 | 0.33 | 0.42 |

v9's lower overall score comes from footage alternating with graphics. Its graphics are exactly as monotonous as v8's.

## 5. Boards

```
PYTHONPATH=. python tools/look_boards.py --media <episode public dir> --work <scratch dir> [--only style|sequence]
```

- `out/look/style_frames.jpg` shows four ep01 moments ($21.9B vs $11.5B, "swept daily", the Cayman company, a hero number) in each world.
- `out/look/sequence_board.jpg` shows 16 shots of ep01 2:00–4:00, with worlds chosen by `assign_worlds`, the act temperatures, and the distinctness numbers.

Both are rendered by the real renderer, so they show what the episode would show.

## 6. Known limits

- A world changes the ground, palette, light and props, but not the **layout**. A doc quote still sits in the same place in every world. The next step is world-specific compositions: a Desk close-up crop, an Archive full-page ledger, a Map inset.
- Desk frames still look alike from shot to shot, even with seeded pen, stamp and blinds.
- The world search runs in two stages plus a soft term; it is not one joint beam state. Composition and scale rotation are linted but not searched.
- Diagram re-frames are allowed in the Archive (affinity 0.45), but an ink diagram on the ledger has not been checked visually at every diagram size.
- The "by Line Item" bug in `Chrome.tsx` is faint on light grounds.
- The Map Room frame is fairly dark (luma 0.38), so `distinct` does not count it as light.
- Sound exists only as a spec.
