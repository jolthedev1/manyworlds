# Renderer

The renderer is a Remotion 4 project. It turns a `RenderPlan` JSON file into an H.264 MP4.
The `RenderPlan` format is defined in `studio/schemas/render_plan.py` and is the contract with
the Python pipeline.

## Render a plan

```bash
node render.mjs <plan.json> <out.mp4> [--public <dir>] [--concurrency N] [--crf N]
# example
node render.mjs public/demo/demo-plan.json out/demo.mp4
```

What the command does:

1. Validates the plan, then fails fast if anything is wrong. It checks for unknown kinds or
   graphic components (in beats **and** in `graphic_overlays`), bad frame numbers, unknown
   sync events, bad `backdrop` values, an unknown `caption_style`, and `src`, `background_src`,
   `map_src`, backdrop or audio files missing from the public dir. Sync frames past the beat end
   and backdrops on non-graphic beats only warn.
2. Bundles `src/index.ts` with `@remotion/bundler`.
3. Selects the `Video` composition with the plan as `inputProps`.
4. Renders with `renderMedia`.

Render settings:

| setting | value |
|---|---|
| codec | h264 |
| crf | 18 |
| pixel format | yuv420p |
| audio | AAC |
| default concurrency | 3 |

- **Public dir.** `--public` (default `./public`) is the folder that every beat `src`, kit
  `*_src` and audio `src` is relative to. The pipeline should point it at the folder where it
  staged the assets.
- **Browser.** `REMOTION_BROWSER=/path/to/chrome` picks the browser. Unset, `scripts/browser.mjs` uses the
  newest Playwright headless shell under `PLAYWRIGHT_BROWSERS_PATH`, `/opt/pw-browsers` or
  `~/.cache/ms-playwright`, then a system Chrome/Chromium. Only when none exists does Remotion use its own.
- **Exit codes.** 0 on success, 1 on any failure (with a message on stderr), 2 on bad usage.
- **Log noise.** Remotion may print a "differing memory amounts" warning inside containers. It
  is harmless.

### Stills (QC / thumbnails)

```bash
node stills.mjs <plan.json> <outdir> [--public <dir>] [--at 0.85] [--graphics-only]
node stills.mjs <plan.json> <outdir> --frames 0,150,600   # exact frames
```

By default this writes one PNG per beat, `<beat id>-<component|kind>.png`, taken at 85% of the
beat, after the entrance animations have settled.

## Preview

```bash
npx remotion studio
```

This opens the Remotion Studio with the demo plan as the default props. To preview another
plan, paste its JSON into the props panel, or replace `public/demo/demo-plan.json`. Every beat
appears as a named sequence on the timeline.

Type-check with `npx tsc --noEmit`.

## Demo

```bash
python3 scripts/make_demo_assets.py   # procedural images, a clip, a music bed (npm run demo:assets honours $PYTHON)
python3 scripts/make_demo_plan.py                          # public/demo/demo-plan.json
node render.mjs public/demo/demo-plan.json out/demo.mp4
node stills.mjs public/demo/demo-plan.json out/stills
```

`make_demo_plan.py` also writes the v1.1 demo, `public/demo/demo-plan-v11.json` (45 s), and a
vertical caption check, `public/demo/demo-plan-v11-vertical.json` (1080x1920):

```bash
node render.mjs public/demo/demo-plan-v11.json out/demo_v11.mp4 --concurrency 3
node stills.mjs public/demo/demo-plan-v11.json out/stills_v11
node stills.mjs public/demo/demo-plan-v11-vertical.json out/stills_v11_vertical
```

The v1.1 demo is an evidence-led segment about a fictional carrier (all outlets, people and
numbers are invented; images are procedural, including an invented-geography map plate). It
shows all seven evidence/overlay components, graphics composited over darkened and blurred
image and video backdrops, a lower third and a number callout over an image beat, sync landing
on narration words (land / highlight / reveal / hit), word-highlight captions and the texture
layer.

The 1.0 demo plan runs about 40 s at 1920x1080 and 30 fps. It covers:

- every beat kind
- all nine kit components
- all four transitions
- all five overlay kinds
- credits
- burned-in captions
- an audio bed

## How a plan is rendered

Layer order, bottom to top: beat pictures (with their transitions) → v1.1 vignette →
legacy `overlay` + `credit` → v1.1 `graphic_overlays` → v1.1 grain → captions. Audio is
separate.

- **Beats.** Every beat is a `<Sequence from={start_frame} durationInFrames={duration_frames}>`.
  Overlays and credits are drawn in their own sequences above all pictures. Captions and audio
  sit on top.
- **`image`.**
  - Drawn with `<Img>` in cover-fit, plus the camera move.
  - The scale never goes below 1. Pans never travel further than the scaled overflow, so the
    picture's edges are never visible.
  - `push_in` and `pull_out` with non-increasing or non-decreasing scales fall back to a
    1.00 ↔ 1.12 move.
  - Pans use a scale of at least 1.12.
  - `pan_left` means the camera travels left, so the content slides right.
  - Easings: `linear`, `easeIn`, `easeOut`, `easeInOut`.
- **`video`.** Drawn with `<OffthreadVideo muted>` in cover-fit, with the same camera.
  `parallax` is treated as static.
- **`graphic`.** The kit component; see `KIT.md`.
- **`graphic` + `backdrop` (v1.1).** The backdrop image or video is drawn first with its own
  camera, blurred by `blur` px and darkened by `dim`; the component is then drawn in
  transparent mode on top. See KIT.md, "compositing".
- **`sync` (v1.1).** Word-anchored frames (`land`, `highlight`, `reveal`, `hit`) that the kit
  reads through `useSync()`. `hit` also punches the whole beat picture. See KIT.md.
- **Drift and motion blur (v1.1, `texture`).** Every still image drifts slowly even with a static
  camera; fast camera moves get a velocity-scaled blur. See KIT.md, "texture".
- **Transitions.** Each transition runs inside the incoming beat's own frames:
  - `crossfade`: the incoming beat fades in over 12 frames while the previous beat keeps playing
    underneath (its time continues past its end).
  - `dip_to_black`: the outgoing beat fades to black over its last 9 frames, and the incoming
    beat fades up over its first 9.
  - `whip`: over 10 frames both pictures slide left, with a horizontal motion blur.
  - `hard_cut`: no transition.
  - Frame counts are given at 30 fps and scale with the plan's fps.
- **Overlays.**

  | kind | look |
  |---|---|
  | `date_stamp` | large year top-left, with a place line |
  | `location` | pin icon, uppercase place name and coordinates |
  | `lower_third` | name in the heading font, role in uppercase accent, on a dark gradient plate |
  | `source_credit` | small text, bottom-right |
  | `stat` | solid card on the right, with the number in accent |

  The beat's `credit` is a small line at the bottom-left. Overlays ease in at frame 6 and fade
  out over the beat's last 8 frames.
- **Captions.** When `burn_in_captions` is set:
  - `caption_style: "clean"` (default): captions are drawn lower-centre in the body font at
    40 px. Each wrapped line has its own dark plate.
  - `caption_style: "word_highlight"` (v1.1, Shorts style): big bold body-font words (66 px at
    1080p; 84 px at 1080 wide in a vertical frame) with a dark outline and shadow, a few words
    per "page" (≤26 characters, ≤16 vertical, breaking after punctuation). The word being
    spoken is lit in the accent colour with a small pop. Words come from `caption.words`;
    without them the caption text is spread over its time by word length. Placement:
    lower-centre (bottom 96 px) in 16:9; centred at 62% of the height in 9:16, clear of the
    platform UI.
  - Kit charts also move their content clear of the caption zone.
- **Plan versions.** `schema_version` "1.0" plans (no v1.1 fields) render exactly as before;
  the v1.1 global texture is applied only when `texture` is present or `schema_version` is
  "1.1".
- **Audio.** Each `audio` entry becomes `<Audio>` in a sequence that starts at its `start_frame`,
  with the entry's volume.

## Fonts

The plan's `typography` values are CSS font-family lists. Each font must be installed on the
render machine, or the next font in its list is used. The demo uses `Caladea` (headings), `Inter`
and `Inter Display`, which are installed here. The channel defaults, Georgia and Helvetica Neue,
are not installed here, so they fall back to DejaVu Serif and Liberation Sans or Arial
substitutes. Install the channel's real fonts on the render host.

## Licence note (Remotion)

Remotion is not MIT-licensed. The text in `node_modules/remotion/LICENSE.md` says:

- **Free licence.** Remotion is free to use, including commercially, for making videos and
  images by:
  - individuals
  - for-profit organisations with **up to 3 employees**
  - non-profit or not-for-profit organisations
  - anyone evaluating whether Remotion fits, as long as they are not yet using it in a
    commercial way
- **Company licence.** Any entity that is not eligible for the free licence must obtain a
  Company License (pricing at remotion.dev). In practice, that means for-profit organisations
  with more than 3 employees.
- **Restriction for everyone.** You may not copy or modify Remotion to sell, rent, license,
  relicense or sublicense your own derivative of Remotion.
- **Future change.** The file says the licence will change slightly in Remotion 5.0.

If the studio is run by a company with more than 3 people, buy a Company License before using
this renderer for production.
