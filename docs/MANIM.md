# Manim: mechanism beats

[ManimGL](https://github.com/3b1b/manim) is the animation engine 3Blue1Brown wrote for its own videos
(MIT licence). [Manim Community](https://www.manim.community/) (ManimCE) is the community fork, with
steadier APIs, better documentation and a Cairo renderer that needs no OpenGL.

## Tried on the build machine (December 14)

`tools/manim/line_item_chart_demo.py` renders a Line Item chart beat: the paper background, the
brand fonts, a line drawing itself, a red pen circle and note, and the number lifting out of the note.

- **It runs headless.** It works under a virtual display (`xvfb-run`) on software OpenGL with no GPU.
  The 8 s 1080p30 clip took 27 s to render.
- **Setup on Python 3.13** needed three fixes:
  - the Pango and Cairo headers (`libpango1.0-dev libcairo2-dev`);
  - `setuptools<81`, because it imports pkg_resources;
  - `audioop-lts`, for pydub.
  
  The brand fonts are vendored as woff2, so they had to be converted to TTF and installed for Pango.
- **Gotchas:**
  - `Axes` pins its y-axis at x = 0, so a 1980–2025 axis is drawn far off screen. Plot offsets
    (years since 1980) and label them yourself.
  - Set the background colour with the command-line option `-c`.

## Where it fits

Remotion stays the renderer: it already composes footage, captions, the brand and timing from the
render plan. Manim is better at one thing Remotion is not: **mathematical motion**.
- shapes that morph into other shapes;
- a number that splits into its parts;
- flows between boxes (money moving through a supply chain);
- a curve that bends as a parameter changes;
- equations rearranging themselves;
- unit-cost breakdowns that rebuild themselves.

These are the "explain the mechanism" beats in ModernMBA- and Wendover-style videos.

## Built: the `mechanism` graphic (v2.0)

The mechanism kit is not a second pipeline. It is one more graphic component in the shot list,
filled by the director and placed by Remotion like every other graphic.

- **Schema:** `component: "mechanism"`, with `MechanismProps` in `studio/schemas/graphics.py`.
  - The props pick one of five templates and carry its data. The director never writes animation code.
  - Each template checks its own data.
  - A mechanism showing figures follows the same provenance rules as a chart: sourced, unsourced or
    illustrative.
  - A diagram without figures carries no data claim.

  | Template | What it shows | Data |
  |---|---|---|
  | `flow` | money or goods moving between parties: arrows draw, tokens travel, the last stop gets the pen ring | nodes, edges |
  | `breakdown` | a whole splitting into its parts; the highlighted part is circled | whole_label, parts |
  | `cycle` | a reinforcing loop | 3–6 steps |
  | `transform` | an expression rearranging step by step | steps |
  | `curve_shift` | supply and demand curves moving to a new equilibrium | curves, axis labels |

- **Scenes:** `studio/mechanism/scenes.py` holds the ManimCE scenes.
  - They draw on a transparent background in the brand's colours and fonts (`theme_from`). Fonts are
    converted from the renderer's woff2 files.
  - The scenes are timed to the beat: they hold before the first move until the beat's reveal, and
    finish with a short hold.
- **Render:** `studio/mechanism/render.py` runs Manim in a subprocess and writes a transparent VP9
  WebM. The clip is cached by props, theme, timing and scene code (`STUDIO_MECH_CACHE`).
  - On a CPU, a 7 s 1080p beat renders in about 20–25 s.
  - `build_plan` renders each mechanism beat into the video's stage.
  - The clip needs no separate ledger entry: like every coded graphic, it is ledgered as self-made
    through `graphic://`.
- **Compositing:** Remotion's `Mechanism` kit component draws the brand page, the header and the
  source line, then places the clip on top. A mechanism therefore cannot drift from the rest of the kit.
- **Setup:** install with `pip install -e '.[mechanism]'` plus `libpango1.0-dev libcairo2-dev`.
  `python -m studio doctor` warns when Manim is missing.
- **Director rule:** use a mechanism only where the narration explains how something works.
  - Use it a few times per video at most, and never two in a row.
  - It is the full-screen beat; it takes no backdrop.

Next templates worth adding, when a story needs them: a timeline with eras, a stacked comparison
that rebuilds, and a waterfall (start → adds and subtracts → end).

The ManimGL demo stays in `tools/manim/` for prototyping new templates interactively.
