# Motion-graphics kit

A beat with `kind: "graphic"` carries `graphic: {"component": <name>, "props": {...}}`.
The names match `studio.schemas.shotlist.GraphicComponent`; typed props live in
`studio/schemas/graphics.py` (pydantic, `extra="forbid"`; `from_` is serialised as `"from"`).
The code is in `src/kit/`.

There are 16 components:

| layer | components |
|---|---|
| card | `title_card`, `big_number`, `quote`, `bullet_list` |
| chart | `bar_chart`, `line_chart`, `timeline`, `comparison`, `map_pins` |
| evidence (v1.1) | `headline`, `document`, `news_card`, `ticker`, `route_map` |
| overlay (v1.1) | `lower_third`, `number_callout` (used in `beat.graphic_overlays`) |

Any component can be a beat graphic or a graphic overlay; the overlay pair is designed to sit
over footage and never paints a background.

**v2.5 Stage.** Seven more components make up the house scene grammar: `hero_number`, `portrait_frame`,
`portrait_roster`, `photo_prop`, `doc_quote`, `name_wall` and `illustration_plate` (`src/kit/stage/`).
With `plan.stage` set, every full-screen component above also sits on the Stage (dark ink-navy set, one
accent, display/serif/caps type) instead of a flat or paper ground. See `docs/STAGE.md` for the rules.

## General rules (every component)

- **Look.** Colours come from the plan's `palette`, fonts from `typography`: `heading` for titles,
  quotes and list items; `body` for labels; `numeric` for figures, set with tabular numerals.
  Without a backdrop, each component sits on the palette background with a soft light lift
  (plus film grain and a vignette when the plan has no global `texture`).
- **Layout.** Everything is designed at 1920x1080 and scaled by `min(width/1920, height/1080)`.
  The layouts assume 16:9.
- **Caption zone.** When the plan has `burn_in_captions: true` and at least one caption, charts
  keep their content above y ≈ 840 (instead of ≈ 970) so subtitles never cover data.
- **Timing.** All timing comes from `useCurrentFrame` with `spring` and `interpolate`, so every
  render is deterministic. Entrances start at the beat's frame 0. Each component scales its
  animation to the beat length (`duration_frames`). As a rule, motion settles by about 60–65% of
  the beat, so the finished state stays on screen for the rest of it. There is no exit animation:
  the next beat's transition handles the exit.
- **Recommended length.** 2.5–4 s for most components, and 3.5–5 s for `line_chart`, `timeline`
  and `map_pins`.
- **Props.**
  - Keys are snake_case.
  - Optional props can be left out or set to `null`.
  - Numbers can be given as JSON numbers or as numeric strings.
  - Unknown props are ignored.
- **Media paths.** `*_src` paths are relative to the renderer's public dir, the same as beat `src`.
  `http(s):` URLs are also accepted.
- **Tones.** Where a prop takes a `tone`, the allowed values are `"accent"`, `"accent_2"`,
  `"negative"`, `"text"`, `"muted"` or a literal `"#RRGGBB"`.
- **Shared text props.** `kicker`, `title` and `subtitle` are optional on every chart, list, map
  and comparison:
  - `kicker` is a small uppercase eyebrow line in the accent colour.
  - `title` is set in the heading font, 62 px, and its words rise in one by one.
  - `subtitle` is in the muted body font.
  - All three sit top-left.
- **`source`.** An optional footnote, shown bottom-left in small muted text.

- **Vertical plans.** Only captions have a vertical (9:16) layout. Kit components still lay out
  for 16:9 and are scaled by `u`, so they render small in a 1080x1920 frame.

## v1.1: compositing over footage (`beat.backdrop`)

A `graphic` beat with a `backdrop` draws, bottom to top:

1. the backdrop media (`image` or `video`, cover-fit) with its own `camera` move, plus the drift
   (images, when `texture.drift`);
2. a Gaussian blur of `blur` px (1080p units, 0–24). The layer is over-scaled slightly so the
   blurred edges never show;
3. a black layer at `dim` opacity (0–0.95, default 0.55);
4. the component, in **transparent mode**: it paints no opaque background. Cards and charts keep
   legibility with a soft scrim (darker top band for the header, gentle centre and bottom
   darkening); evidence components (headline, document, news_card, ticker) sit on their own
   paper or glass plates with deep shadows.

`background_src` / `map_src` props still work: `map_src` covers the backdrop; `background_src`
is ignored in transparent mode (the backdrop wins). Backdrops on `image`/`video` beats are
ignored (with a warning at validation).

Recommended: `dim` 0.45–0.65 with `blur` 4–10 for evidence; 0.55–0.7 for charts and lists.

## v1.1: graphic overlays (`beat.graphic_overlays`)

Each entry `{component, props, start_frame, duration_frames}` renders a kit component in its
own sequence from `beat.start_frame + start_frame` for `duration_frames` (or to the beat end
when null). Overlays draw above the picture and the beat's legacy `overlay`/`credit`, below the
grain and the captions. They always run in transparent mode, and the beat's `sync` frames are
shifted so they stay relative to the beat start. They do not take part in the beat's
transition (they ease in and out by themselves).

## v1.1: sync (`beat.sync`)

`[{frame, event, target}]`, frames relative to the beat start. Components read them through
`useSync()` (`src/kit/sync.tsx`); graphic overlays see them too. Without sync every component
keeps its default timing.

| event | target | effect |
|---|---|---|
| `land` | none, or `left`/`right` for `comparison` | Count-ups **finish exactly on this frame**: `big_number`, `number_callout`, `ticker` (and its sparkline), `comparison`. The count keeps its default length and starts `length` frames earlier (from frame 0, faster, if there is not room). A synced count uses a quadratic ease-out so the last digit settles within ~3 frames of the word; a small pop and glow follow the landing. |
| `highlight` | – | The marker sweep **starts** on this frame: `headline`, `document`, `news_card`. In `document` the zoom arrives on the passage two frames before. |
| `reveal` | item index (`"0"`, `"1"`, ...) | `bullet_list` item / `timeline` event / `route_map` route appears on that frame. Unsynced items keep their default slot but stay in order. In `timeline` the axis head travels node to node so it reaches each node on its frame. |
| `hit` | – | A brief accent pop: the whole beat picture punches in 1.4% with an accent edge flash, decaying over ~12 frames. Number components also pop their figure. |

Sync frames past the beat end are allowed (with a warning) and simply never fire.

## v1.1: texture (`plan.texture`)

A plan with `texture` (or `schema_version: "1.1"`, which implies the defaults) gets a global
finishing layer, and the kit's own per-card grain and vignette are switched off so they are
not doubled:

| field | default | effect |
|---|---|---|
| `grain` | 0.06 | animated film grain (fractal noise, new seed every 2 frames, overlay blend) over the whole picture and overlays, under the captions |
| `vignette` | 0.35 | radial vignette over the pictures, under every text layer |
| `drift` | true | every still image (image beats and image backdrops) drifts: scale 1.03→1.065 plus a slow translate of ≤1.2% of the frame in a direction seeded by the beat id, even with `camera.move: "static"`; combined with any camera move |
| `motion_blur` | true | camera moves faster than ~5 px/frame get a velocity-scaled directional blur (≤10 px); whip transitions keep their horizontal smear. `false` turns both off |

A 1.0 plan without `texture` renders exactly as before.

---

## title_card

A chapter or opening card. The title words rise in from behind a mask, one after another.

| prop | type | default | notes |
|---|---|---|---|
| `title` | string | required | Above 38 characters the type drops from 124 px to 92 px. Lines are balanced. |
| `subtitle` | string? | – | |
| `kicker` | string? | – | For example `"Chapter Two"`. |
| `align` | `"center"` \| `"left"` | `"center"` | |
| `background_src` | string? | – | Image shown under a dark scrim at 45% opacity with a slow drift. |

```json
{"component": "title_card", "props": {"kicker": "Chapter One", "title": "The Box That Shrank the World", "subtitle": "How a steel container rewired global trade"}}
```

**Timing:**

| frames | what happens |
|---|---|
| 0–20 | The kicker fades in while its letter-spacing opens. |
| 6–30 | The accent rule draws. |
| from 8 | Title words rise in, 3 frames apart, each taking about 15 frames. |
| from 22 | The subtitle rises in. |

Everything has settled by about 1.3 s. The background drifts from scale 1.04 to 1.10 across the beat.

## big_number

One hero statistic that counts up.

| prop | type | default | notes |
|---|---|---|---|
| `value` | number | required | The final value. |
| `from` | number? | 0 | The count starts here. |
| `prefix` / `suffix` | string? | "" | For example `"$"` and `"B"`, or `"%"`. |
| `decimals` | int? | taken from `value` | `2.75` gives 2 decimals. |
| `label` | string | required | What the number means. Heading font, 50 px. |
| `kicker` | string? | – | |
| `context` | string? | – | A muted secondary line under the label. |
| `source` | string? | – | |
| `tone` | tone? | `"accent"` | Colour of the number. |

```json
{"component": "big_number", "props": {"kicker": "Seaborne trade", "value": 80, "suffix": "%", "label": "of world trade by volume travels by sea", "context": "Most of it inside a standard steel box.", "source": "Source: UNCTAD"}}
```

**Timing:**

- The count runs from frame 6 for 45% of the beat, clamped to 0.8–2.0 s, with a quartic ease-out.
- The width of the final value is reserved from the start, so the layout never jitters while counting.
- A faint glow blooms when the count lands.
- The label rises in from frame 12, and the context from frame 20.
- v1.1: a `land` sync ends the count on that frame; `hit` pops the number.

## bar_chart

A ranked comparison drawn as bars.

| prop | type | default | notes |
|---|---|---|---|
| `bars` | `[{label: string, value: number, highlight?: bool, color?: tone}]` | required | Up to 12 bars, best kept to 8 or fewer. Values must be ≥ 0. |
| `orientation` | `"horizontal"` \| `"vertical"` | `"horizontal"` | Horizontal: labels on the left, values at the bar ends. Vertical: values above the columns, labels below. |
| `value_prefix` / `value_suffix` | string? | "" | |
| `decimals` | int? | most decimals among the values | |
| `max` | number? | the largest value | Set it to share a scale across several charts. |
| `title`, `subtitle`, `kicker`, `source` | string? | – | |

Colouring:

- If any bar has `highlight: true`, the highlighted bars are drawn in the accent colour with bold
  labels. The other bars are muted grey with muted labels.
- If no bar is highlighted, every bar is drawn in the accent colour.
- A bar's `color` overrides both rules.

```json
{"component": "bar_chart", "props": {"kicker": "Throughput, 2023", "title": "The world's busiest container ports", "subtitle": "Million TEU", "decimals": 1,
 "bars": [{"label": "Shanghai", "value": 49.2, "highlight": true}, {"label": "Singapore", "value": 39.0}, {"label": "Rotterdam", "value": 13.4}],
 "source": "Source: port authorities"}}
```

**Timing:**

- The axis line draws first.
- Bars grow in order, each starting 2–7 frames after the one before, with an expo ease-out.
- Each bar takes 0.3 × the beat to grow, at most 1.1 s.
- Value labels count up with their bar and ride on its tip.
- All bars have finished by about 65% of the beat.

## line_chart

A time series. One to four series share an x axis.

| prop | type | default | notes |
|---|---|---|---|
| `series` | `[{name?: string, points: number[], color?: tone}]` | required unless `data_ref` | Each series needs at least 2 points. Default colours, in order: accent, accent_2, muted, negative. The first series is drawn thickest. |
| `x_labels` | string[]? | – | One label per point. Up to 8 are shown, evenly spaced, and the last is always shown. |
| `y_prefix` / `y_suffix` | string? | "" | Used on the axis ticks and the end labels. |
| `decimals` | int? | taken from the data | Decimals for the end-label values. |
| `y_min` / `y_max` | number? | automatic | By default the axis starts at 0 when the data allows; otherwise the data range is padded. Ticks are rounded to 1/2/2.5/5 × 10ⁿ. |
| `annotations` | `[{index: number, label: string}]`? | – | A dashed vertical marker at x = `index`. Fractional indices are allowed. It appears when the line reaches it. |
| `title`, `subtitle`, `kicker`, `source` | string? | – | |
| `data_ref` (v1.7) | `{source, series, start?}`? | – | Plot a primary dataset instead of typing numbers: `source` is fred, edgar, wikidata or worldbank; `series` as in research `data_ref` (e.g. `CPIAUCSL`); `start` a first year. Code fills `series`, `x_labels` and the citation in `source` at asset time. Prefer this for any real-world series. |

```json
{"component": "line_chart", "props": {"title": "Consumer prices", "data_ref": {"source": "fred", "series": "CPIAUCSL", "start": "2015"}}}
```

```json
{"component": "line_chart", "props": {"title": "Global container throughput", "subtitle": "Million TEU per year",
 "x_labels": ["1980","1990","2000","2010","2020"],
 "series": [{"name": "World", "points": [39, 85, 225, 545, 815]}, {"name": "Europe", "points": [15, 28, 58, 98, 112]}],
 "annotations": [{"index": 2.9, "label": "2009 crash"}]}}
```

**Timing:**

- Gridlines and their labels sweep in over the first 20 frames.
- Each line then draws on from frame 14 (frame 6 if there is no header), with an ease-in-out.
- Drawing takes 58% of the beat, at most 3.2 s. Each extra series starts 8 frames later.
- A gradient area fills under each line as it draws.
- A glowing head dot leads each line. Beside it, a live value label shows the interpolated value,
  with the series name in the series colour under it.
- End labels push apart so they never collide.

## timeline

Dated events in order along a horizontal axis.

| prop | type | default | notes |
|---|---|---|---|
| `events` | `[{date: string, label: string, detail?: string}]` | required | Up to 8. With 5 or more, labels alternate above and below the axis. With 4 or fewer, the date sits above and the label below. |
| `highlight_index` | int? | – | Keeps this event in focus: larger accent node and accent date. If it is not set, the focus follows the most recently revealed event. |
| `title`, `subtitle`, `kicker` | string? | – | |

```json
{"component": "timeline", "props": {"title": "From one ship to a global system",
 "events": [{"date": "1956", "label": "Ideal X sails", "detail": "58 containers"}, {"date": "1968", "label": "ISO size standard"}, {"date": "2021", "label": "Ever Given blocks Suez"}]}}
```

**Timing:**

- The axis draws left to right from frame 10 over 62% of the beat (at most 4 s), with a glowing
  accent head.
- Each node pops in with a small spring at the moment the line reaches it.
- Its stem grows, and its text fades and slides toward the axis.
- v1.1: `reveal` syncs (target = event index) pin nodes to frames; the axis head then eases
  node to node.

## quote

A pull quote with attribution.

| prop | type | default | notes |
|---|---|---|---|
| `text` | string | required | Surrounding quote marks are stripped. The size steps down with length: 76, 62, 52 or 44 px. Keep it under about 220 characters. |
| `author` | string? | – | Uppercase, letter-spaced. |
| `role` | string? | – | Muted, after the author. |
| `year` | string \| number? | – | Joined to `role` with a comma. |
| `background_src` | string? | – | Image shown under a dark scrim at 30% opacity. |

```json
{"component": "quote", "props": {"text": "The container didn't just make shipping cheaper. It made distance almost irrelevant.", "author": "A. Example", "role": "Port historian", "year": 2019}}
```

**Timing:**

- A large accent quotation mark rises in.
- The words brighten from 12% to 100% opacity in reading order, starting at frame 8.
- The whole quote is lit by 45% of the beat, at most 3 s.
- The attribution rule draws and the name rises in once 60% of the reading time has passed.

## comparison

Two values side by side, split by a vertical divider with a "vs" badge.

| prop | type | default | notes |
|---|---|---|---|
| `left`, `right` | `Side` | required | See the Side props below. |
| `verdict` | string? | – | A heading-font line under both sides, shown after the counts land. |
| `title`, `subtitle`, `kicker`, `source` | string? | – | |

Side props:

| prop | type | notes |
|---|---|---|
| `label` | string | required |
| `value` | number? | Counts up. |
| `display` | string? | Text shown instead of a number, for example `"Unlimited"`. |
| `prefix` / `suffix` | string? | |
| `decimals` | int? | |
| `caption` | string? | |
| `tone` | tone? | Defaults: left `accent_2`, right `accent`. |

When both sides are numeric, each gets a proportional bar on a shared scale.

```json
{"component": "comparison", "props": {"kicker": "Cost to load one ton, 1956",
 "left": {"label": "Loose cargo", "value": 5.86, "prefix": "$", "caption": "Break-bulk, loaded by hand"},
 "right": {"label": "Container", "value": 0.16, "prefix": "$", "caption": "Ideal X's first voyage"},
 "verdict": "A 97% drop, overnight."}}
```

**Timing:**

- The divider draws out from the centre over frames 2–28, and the "vs" badge pops in from frame 10.
- The left side enters at frame 4 and the right at frame 10.
- Both count up over 40% of the beat (at most 1.6 s) while their bars fill.
- The verdict rises in once the counts have landed.
- v1.1: `land` (untargeted = both sides, or `target: "left"`/`"right"`) ends that side's count.

## map_pins

A schematic map. No geodata is used. The backdrop is either `background_src`, or a stylised
pseudo-cylindrical graticule with a sparse dot field when no image is given.

| prop | type | default | notes |
|---|---|---|---|
| `pins` | `[{x: 0..1, y: 0..1, label: string, sublabel?: string, emphasis?: bool, label_side?: "left"\|"right"\|"top"\|"bottom"}]` | required | Up to 12. `x` and `y` are fractions of the full frame, measured from the top-left. If any pin has `emphasis`, the emphasised pins are accent-coloured and larger and the rest are drawn in the text colour. `label_side` defaults to `right`, or `left` when x > 0.72. |
| `arcs` | `[{from: int, to: int, tone?: tone}]`? | – | `from` and `to` are indices into `pins`. Arcs are quadratic curves bowed upward. The default tone is accent. |
| `background_src` | string? | – | For example a pre-rendered map plate. It is shown desaturated at 60% opacity. |
| `region_label` | string? | – | A small tracked uppercase note, top-right. For example `"Schematic · not to scale"`. |
| `title`, `subtitle`, `kicker` | string? | – | A top gradient is added behind them for legibility. |

```json
{"component": "map_pins", "props": {"title": "The arteries of global trade",
 "pins": [{"x": 0.79, "y": 0.43, "label": "Shanghai", "sublabel": "49.2M TEU", "emphasis": true}, {"x": 0.5, "y": 0.34, "label": "Rotterdam", "label_side": "top"}],
 "arcs": [{"from": 0, "to": 1}], "region_label": "Schematic · not to scale"}}
```

**Timing:**

- The graticule fades in over 24 frames, and the whole map slowly zooms from 1.00 to 1.035.
- Pins drop in with a springy pop, one after another, starting at frame 14 (8 without a header).
  They are 3–12 frames apart, all within 40% of the beat.
- Each label chip slides in 4 frames after its pin. A pulse ring repeats every 1.6 s.
- Each arc draws once both of its pins are visible, over 25% of the beat (at most 1 s), with a
  glowing head and a faint dotted full-path guide.

## bullet_list

A list of points revealed one at a time.

| prop | type | default | notes |
|---|---|---|---|
| `items` | `(string \| {text: string, detail?: string})[]` | required | Up to 7. Items are set in the heading font; details are muted body text. |
| `numbered` | bool? | true | Shows `01`, `02`, ... in the accent colour. When false, a short accent dash is used instead. |
| `focus_latest` | bool? | true | Earlier items dim to 50% when a new one appears. |
| `title`, `subtitle`, `kicker` | string? | – | |

```json
{"component": "bullet_list", "props": {"kicker": "Why the box won", "title": "Three quiet advantages",
 "items": [{"text": "One size, every mode", "detail": "Ship, rail and truck share one standard"}, "Sealed at the factory", "Cranes, not crews"]}}
```

**Timing:** items are spread evenly from frame 14 (6 without a header) to 55% of the beat. Each
one slides in from the left with a spring. v1.1: a `reveal` sync (target = item index) shows
that item on its frame.


---

# Evidence kit (v1.1)

Evidence components recreate documents in **generic** styling. Publication names are set in
plain type; there are no real mastheads, logos, platform marks or icons. All entrances start at
frame 0; the cards rise in from below and settle a slight tilt (spring, ~0.7 s).

## headline

A newspaper page, a web article or a wire item, with a marker sweep over a phrase.

| prop | type | default | notes |
|---|---|---|---|
| `publication` | string | required | Set in generic type (heading face caps for newspaper, bold body for web, mono for wire). Never a masthead design. |
| `headline` | string ≤160 | required | Newspaper 88 px serif bold (70 px above 70 chars); web 76/62 px sans; wire 56/46 px mono caps. |
| `deck` | string? | – | |
| `date` | string? | – | |
| `byline` | string? | – | |
| `style` | `"newspaper"`\|`"web"`\|`"wire"` | `"newspaper"` | |
| `highlight` | string? | – | Case-insensitive substring of `headline`, else of `deck`. |
| `source` | string? | – | Bottom-left chip on a dark plate. |

Look: procedural paper (fibre noise, light falloff), deep shadow, tilt −1.6° (wire −0.8°), faux
body copy as grey bars (no real text). The page pushes in from 1.00 to ~1.075 over the beat,
plus 2% more once the marker starts.

**Timing:** card enters 0–20. Wire copy types on from frame 8 (≈0.55 frame per character, at
most 38% of the beat) with a blinking block cursor; deck and byline fade in after. Marker
sweep starts on the `highlight` sync, else at max(22, 34% of the beat) (wire: after typing);
it takes 0.9 frame per character, 10–27 frames, word by word.

## document

A filing or report page that zooms to the key passage.

| prop | type | default | notes |
|---|---|---|---|
| `title` | string | required | Centred serif bold. |
| `issuer` | string? | – | Small caps, top-left. |
| `page_label` | string? | – | Top-right, e.g. `"Page 37"`. |
| `lines` | string[] (1–14) | required | Paragraphs, serif 27 px; wrapped deterministically (≈75 chars per line) so the zoom target is exact. Grey filler bars complete the page. |
| `highlight` | `{line: int, text?: string}`? | – | `text` is a substring of that line; the whole line if omitted or not found. |
| `zoom_to_highlight` | bool | true | |
| `source` | string? | – | |

**Timing:** the page enters 0–20 on the full view. The camera pushes in (ease-in-out, ≤1.3 s)
so the highlighted lines sit at y≈470 (above captions) at a scale that keeps the whole measure
in frame (≈1.6×); it arrives 2 frames before the sweep. The sweep starts on `highlight`, else
at 45% of the beat (32% without zoom), running line by line. Other paragraphs dim to 45%.

## news_card

Earnings-call transcript excerpt, wire item or social-style post, in a neutral card.

| prop | type | default | notes |
|---|---|---|---|
| `kind` | `"transcript"`\|`"wire"`\|`"post"` | `"transcript"` | transcript: paper card, header (outlet · date), initials avatar, speaker/role, serif text with an accent rule. wire: dark header strip, mono text. post: white rounded card, initials avatar, `role · outlet` line, date footer. No platform icons. |
| `outlet` | string? | – | Header text (transcript default "Call transcript"). |
| `speaker` / `role` | string? | – | Initials are derived from `speaker`. |
| `text` | string ≤320 | required | Surrounding quotes are stripped. 50/42/36 px by length. |
| `date` | string? | – | |
| `highlight` | string? | – | Substring of `text`. |
| `source` | string? | – | |

**Timing:** card enters 0–20; text brightens word by word from frame 10 over 30% of the beat
(≤2.2 s); marker sweep starts on `highlight`, else after the read-in (≥42% of the beat). Slow
push 1.00→1.05.

## ticker

A stock price card.

| prop | type | default | notes |
|---|---|---|---|
| `symbol` | string | required | Uppercased in a solid chip. |
| `name` | string? | – | |
| `price` | number | required | Counts from `points[0]`, else `price − change`, else 92% of price. Always 2 decimals. |
| `change` / `change_pct` | number? | – | Shown as `▲ +1.23 (+4.5%)`; negative tone if the value (change, else pct) is < 0, else `accent_2`. |
| `currency_prefix` | string | `"$"` | |
| `points` | number[]? | – | Sparkline (oldest first), drawn on in step with the count, with a dashed reference at the opening value and a glowing head. |
| `date`, `source` | string? | – | |

**Timing:** card rises in 0–15. Count from frame 10 over 50% of the beat (0.8–1.8 s), or ending
on `land`. The change line fades in as the price lands. `hit` pops the price.

## route_map

Route lines drawn between points over a real map plate or a stylised graticule.

| prop | type | default | notes |
|---|---|---|---|
| `map_src` | string? | – | Map image, cover-fit, desaturated and darkened. Without it: the `map_pins` graticule (over the backdrop when there is one). |
| `points` | `[{x, y, label?}]` (2–16) | required | Fractions of the full frame from top-left. Labels are dark chips, placed on the side away from the point's routes. |
| `routes` | `[{from, to, tone?, dashed?}]` (≥1) | required | Bowed curves with a glow, drawn progressively with a glowing head. `dashed` for suspended/planned lanes. |
| `region_label` | string? | – | Top-right tracked caps. |
| `title`, `subtitle`, `kicker`, `source` | string? | – | |

**Timing:** map fades in over 20 frames and zooms 1.00→1.06. Routes start in order from frame
16 (8 without header) across 62% of the beat, each drawing for ≤1.5 s; a `reveal` sync with
target = route index starts that route. Each point pops in when its first route starts
(destination points when the line arrives); its chip follows 4 frames later.

### route_map, geographic mode (v2.2)

Any of `hubs`, `projection`, `view`, `view_to`, `highlight_regions` switches to a real map
(`GeoRouteMap.tsx`): Natural Earth land, lakes, borders and state lines (bundled in
`public/geo`, built by `scripts/build_geo_assets.py`), drawn as a printed map in the plan palette
(lighter land, fine ink coast, engraved water lining, faint graticule on the sea).

| prop | type | default | notes |
|---|---|---|---|
| `hubs` | `[{code? \| id+lat+lon, label?, size?, label_side?}]` (≤40) | – | `code` = IATA airport (OurAirports, large/medium scheduled). Label defaults to the city; `size` 0.5–2.5 scales the marker. |
| `routes` | `[{from, to, tone?, dashed?, delay_s?, weight?}]` | required | Ends are hub ids/codes, hub indexes, or any IATA code (drawn as a small destination dot). Great-circle arcs, bowed by `arc_height`. Hub-to-hub trunks draw heavier than spokes. |
| `projection` | `equal_earth` \| `natural_earth` \| `albers` \| `mercator` | from the view | Albers parallels are fitted to the view (CONUS: ~28/45). World maps are centred on the network (`center_lon` overrides). |
| `view`, `view_to` | preset \| `{bbox:[w,s,e,n]}` \| `{center:[lon,lat], zoom}` | fit the network | Presets: world, conus, usa, north_america, north_atlantic, europe, east_asia, pacific, south_america, middle_east, africa, oceania. `view_to` moves the camera on a van Wijk smooth-zoom path. |
| `move_start_s`, `move_seconds` | number? | 32% of beat, ≤3 s | Or a `land` sync with target `camera`. |
| `draw_seconds` | number? | auto | Window over which routes draw. With `view_to`, routes outside the first view wait for the camera. |
| `label_mode` | `hubs` \| `all` \| `codes` \| `none` | `hubs` | Labels are placed to avoid each other, markers, arcs, the header and the frame edge; hub names fall back to codes together when the view is too dense. |
| `highlight_regions` | `[code \| {code, tone}]` | – | ISO country (`US`, `JPN`) or ISO 3166-2 (`US-TX`), tinted `accent_2` by default. |
| `source` | string? | "Map data: Natural Earth · Airports: OurAirports" | |

## lower_third

Name / title plate over footage (use in `graphic_overlays`).

| prop | type | default | notes |
|---|---|---|---|
| `title` | string | required | Heading face, 58 px. |
| `subtitle` | string? | – | Uppercase tracked body, tone colour. |
| `tone` | tone? | `"accent"` | Bar and subtitle colour. |

Bottom-left at x=100, bottom 140 px (250 px when captions are burned in). Accent bar grows
(frame 2), the gradient plate (with a light backdrop blur) wipes in from the left (frame 5),
the title and subtitle slide in (frames 8 and 13). Slides out over the last 10 frames. A soft
corner scrim keeps it legible on bright pictures.

## number_callout

A stat over footage (use in `graphic_overlays`).

| prop | type | default | notes |
|---|---|---|---|
| `value` | number | required | |
| `from` | number? | 0 | |
| `prefix` / `suffix` / `decimals` | | | As `big_number`. |
| `label` | string? | – | Body 34 px, white with shadow, under an accent rule. |
| `position` | `"left"`\|`"right"`\|`"center"` | `"right"` | Centre x at 520 / 1400 / 960, y 480 (440 with captions). |
| `tone` | tone? | `"accent"` | Number colour. |

**Timing:** fades in 0–12. Count from frame 6 over 40% of the overlay (0.6–1.4 s), or ending on
`land`; pop and glow on landing; rule draws and label rises right after. Fades out over the
last 10 frames. A soft dark radial pool sits behind it for legibility.
