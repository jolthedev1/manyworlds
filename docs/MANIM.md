# Manim: should the studio use it?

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

The integration shape, if we build it:

1. A `manim` graphics kind in the shot list. Its props name a scene template ("flow", "breakdown",
   "morph_number", "curve_shift") plus data, never free-form code from the model.
2. A renderer step renders each such beat to a transparent or paper-backed clip at the beat's length.
   The clip is ledgered as self-made, with the data source behind it.
3. Remotion places it like any other clip, under the brand bug and captions.

Templates, not model-written scenes: generated Manim code is slow to debug and would break the
brand. Pick **ManimCE** for the pipeline (Cairo renderer, no display server, stable API). Use ManimGL
for interactive prototyping.
