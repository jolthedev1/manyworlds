// v2.8 Spine diagram: ONE component for every episode's evolving diagram (docs/STAGE.md "Evolving diagrams").
//
// The diagram is data (studio/schemas/diagram.py DiagramSpec): primitives (beam/scale, tokens, containers with a
// level, flows and pipes, arrows, counters, labels, gauges, stamps, groups) and states S1..Sn written as diffs. A
// scene interpolates from_state -> state with physical transitions:
//   - a beam is a damped spring pulled toward the weights actually drawn on its pans (tips with weight, overshoots,
//     settles); cutting a chain drops the pan and everything on it, and the beam swings back;
//   - gauge needles spring; tokens that `drop` fall with gravity and thud; `swing` tags swing when they change;
//   - flows run on absolute time, so chained scenes meet unbroken.
// A scene that names `from_state` opens exactly as the previous scene closed (the from_state is at rest), and plays
// the change on its `land` sync; a land sync targeted at an element id lands that element on its own word.
// Tokens are told apart by SHAPE, drawn in cream; the ONE accent marks what the sentence is about.
import React from 'react';
import {useCurrentFrame} from 'remotion';
import {alpha} from '../common';
import {useSync} from '../sync';
import {StageTheme, useStage, useTheme} from '../theme';
import {StageBackdrop, seedOf} from './Stage';
import {contrast, mix} from './tokens';
import {arrive, slot, useArrival, useBeatStart} from '../../motion/context';

type Ref = string | [number, number];
type El = {
  id: string; kind: string; glyph?: string; x?: number; y?: number; on?: string; dx?: number; dy?: number; parent?: string;
  size?: number; w?: number; h?: number; text?: string; sub?: string; label?: string; font?: 'caps' | 'serif' | 'display';
  font_size?: number; anchor?: 'start' | 'middle' | 'end'; from?: Ref; to?: Ref; via?: [number, number]; style?: string;
  length?: number; hang?: number; chain?: number; pan_width?: number; max_tilt?: number; cut_at?: number; base?: boolean;
  min?: number; max?: number; prefix?: string; suffix?: string; decimals?: number; dotted?: boolean; drop?: boolean;
  swing?: boolean; change?: 'fade' | 'flip' | 'strike' | 'roll'; drift?: boolean; enter?: string; exit?: string;
  weight?: number; value?: number; rate?: number; width?: number; level?: number; scale?: number; strength?: number;
  covers?: string[];
};
type St = {name: string; set?: Record<string, Record<string, number | string>>; focus?: string; focus_at?: number; accent?: string;
  stagger?: number; order?: string[]};
export type DiagramSpec = {id: string; title?: string; foci?: Record<string, [number, number, number]>; elements: El[]; states: St[]};
export type SpineDiagramProps = {
  spec: DiagramSpec; state?: string; from_state?: string; focus?: string; from_focus?: string; accent?: string;
  hide?: string[]; reveal?: string[]; light?: string[]; note?: string; source?: string;
  /** names for lit actors that carry no label of their own: shown under them from the moment they light */
  tags?: Record<string, string>;
};

// ---------------------------------------------------------------- the state table (mirrors studio.schemas.diagram.resolve)

export const NUM_KEYS = ['show', 'x', 'y', 'value', 'weight', 'grey', 'fall', 'rate', 'dir', 'width', 'level', 'scale', 'rot', 'cut_left',
  'cut_right', 'strength', 'lit'] as const;
export const TEXT_KEYS = ['text', 'sub', 'label'] as const;
type Vals = Record<string, number | string>;
type Table = Record<string, Vals>;

const baseVals = (e: El): Vals => ({show: 0, x: e.x ?? 960, y: e.y ?? 540, value: e.value ?? 0, weight: e.weight ?? 0, grey: 0, fall: 0,
  rate: e.rate ?? 1, dir: 1, width: e.width ?? 1, level: e.level ?? 0, scale: e.scale ?? 1, rot: 0, cut_left: 0, cut_right: 0,
  strength: e.strength ?? 1, lit: 0, text: e.text ?? '', sub: e.sub ?? '', label: e.label ?? ''});

/** The states an element is on stage in, [enter, exit): its own, narrowed by its groups'. */
const windowOf = (spec: DiagramSpec, e: El, depth = 0): [number, number] => {
  const names = spec.states.map((s) => s.name);
  let ei = e.enter ? names.indexOf(e.enter) : 0;
  let xi = e.exit ? names.indexOf(e.exit) : 1e6;
  const parent = e.parent ? spec.elements.find((x) => x.id === e.parent) : undefined;
  if (parent && depth < 6) {
    const [pe, px] = windowOf(spec, parent, depth + 1);
    ei = Math.max(ei, pe);
    xi = Math.min(xi, px);
  }
  return [ei, xi];
};

/** Every element's values in state index k (-1: nothing drawn yet). */
export const tableOf = (spec: DiagramSpec, k: number): Table => {
  const names = spec.states.map((s) => s.name);
  const out: Table = {};
  for (const e of spec.elements) {
    const v = baseVals(e);
    if (k >= 0) {
      const [ei, xi] = windowOf(spec, e);
      v.show = ei <= k && k < xi ? 1 : 0;
      for (let i = 0; i <= k; i++) {
        // '*' (the whole diagram, e.g. it greys) touches only what is on stage in that state
        const onStage = ei <= i && i < xi;
        for (const key of onStage ? ['*', e.id] : [e.id]) {
          const ch = spec.states[i].set?.[key];
          if (!ch) continue;
          for (const [kk, val] of Object.entries(ch)) if (kk !== 'at' && kk !== 'dur') v[kk] = val;
        }
      }
    }
    out[e.id] = v;
  }
  return out;
};

/** Where a scene with no `from_state` starts: never an empty frame on the cut. A later state opens on the state
 * before it (minus what leaves now, so nothing fades out on the cut) and plays its own changes; the first state shows
 * its untimed parts at once and builds only the parts its sentence times (`at`). */
export const openingTable = (spec: DiagramSpec, k1: number, to: Table): Table => {
  if (k1 > 0) {
    const prev = tableOf(spec, k1 - 1);
    for (const id of Object.keys(prev)) if (prev[id].show === 1 && to[id]?.show === 0) prev[id] = {...to[id]};
    return prev;
  }
  const empty = tableOf(spec, -1);
  const set = spec.states[k1]?.set ?? {};
  for (const id of Object.keys(empty)) if (to[id]?.show === 1 && typeof set[id]?.at !== 'number') empty[id] = {...to[id]};
  return empty;
};

const easeIO = (t: number) => (t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2);
const easeOut = (t: number) => 1 - Math.pow(1 - t, 3);
const clamp01 = (t: number) => Math.max(0, Math.min(1, t));
const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
const rad = (d: number) => (d * Math.PI) / 180;
/** A swing excited at t = 0 (s), dying away. */
const wobble = (t: number, amp: number, w = 7, decay = 2.6) => (t <= 0 ? 0 : amp * Math.exp(-decay * t) * Math.sin(w * t));
const GREY = '#626a75';
// a spotlight dims what it does not light by mixing its colours toward the ground (not by opacity: a dimmed dial
// still hides the stand behind it); its art goes to SPOT_DIM, its words never below WORD_CONTRAST against the ground
// (mirrored by diagram_layout.dim_word_factor)
const WORD_CONTRAST = 4.5;
// the secondary words' ink (a sub line, the source): cream this far over the ground, which reads 5:1 (0.5 read 4.4:1)
const DIM_INK = 0.55;
const hex2 = (n: number) => Math.round(Math.max(0, Math.min(255, n))).toString(16).padStart(2, '0');
const rgbOf = (h: string) => [0, 1, 2].map((i) => parseInt(h.slice(1 + i * 2, 3 + i * 2), 16));
/** a colour as drawn over the ground `bg` (an rgba() or #rrggbbaa flattened), as #rrggbb */
const flat = (col: string, bg: string): string => {
  const m = /^rgba?\(([^)]+)\)$/.exec(col.trim());
  if (m) {
    const [r, g, b, a = 1] = m[1].split(',').map((x) => parseFloat(x));
    return mix(bg, `#${hex2(r)}${hex2(g)}${hex2(b)}`, a);
  }
  if (/^#[0-9a-f]{8}$/i.test(col)) return mix(bg, col.slice(0, 7), parseInt(col.slice(7, 9), 16) / 255);
  return /^#[0-9a-f]{6}$/i.test(col) ? col : bg;
};
/** the least mix of `orig` over `bg` (from k up) that reads at WORD_CONTRAST against `against` */
const liftTo = (bg: string, orig: string, k: number, against: string): string => {
  if (contrast(mix(bg, orig, k), against) >= WORD_CONTRAST) return mix(bg, orig, k);
  let lo = k;
  let hi = 1;
  for (let i = 0; i < 12; i++) {
    const m = (lo + hi) / 2;
    if (contrast(mix(bg, orig, m), against) >= WORD_CONTRAST) hi = m;
    else lo = m;
  }
  return mix(bg, orig, hi);
};
type Shade = {dim: number; shade: (col: string) => string; word: (col: string) => string; under: (col: string, text: string) => string};
const NO_SHADE: Shade = {dim: 0, shade: (x) => x, word: (x) => x, under: (x) => x};
/** a dimmed part's colours: art at k of its ink over the ground; words lifted to WORD_CONTRAST; a filled glyph with
 *  dark words on it lifted until they read */
const shadeOf = (bg: string, d: number): Shade => {
  if (d <= 0) return NO_SHADE;
  const k = 1 - (1 - SPOT_DIM) * d;
  const B = rgbOf(bg);
  const unshade = (col: string) => {
    const c = rgbOf(flat(col, bg));
    return `#${c.map((v, i) => hex2(B[i] + (v - B[i]) / k)).join('')}`;
  };
  return {
    dim: d,
    shade: (col) => mix(bg, flat(col, bg), k),
    word: (col) => liftTo(bg, unshade(col), k, bg),
    under: (col, text) => liftTo(bg, unshade(col), k, flat(text, bg)),
  };
};
const INK_BG = '#0E1520';

/** Nominal text sizes (px at 1080p, before an element's size, its groups' scale and the camera zoom). Mirrored by
 * studio/schemas/diagram_layout.py TXT, which checks every word's rendered size: >= 32 px, key numbers >= 64 px. */
export const TXT = {
  label: 36, token_label: 32, beam_label: 34, container_label: 34, flow_label: 32,
  counter: 96, counter_label: 32, counter_sub: 28, gauge_label: 30, gauge_value: 64,
  stamp_rect: 46, stamp_round: 34, stamp_round_long: 26, stamp_sub: 32,
  brick: 56, brick_sub: 24, tag: 54, tag_long: 30, tag_sub: 24, card: 28, card_sub: 32,
  box: 62, box_long: 40, box_sub: 26, banknote: 28, chip: 22, latch: 32, gate: 38, plate: 28, doc: 32,
} as const;
/** Advance widths (1/1000 em) of printable ASCII in the vendored fonts: caps = DM Sans 700, display = Archivo Black,
 * serif = Playfair Display italic. Mirrored by studio/schemas/diagram_layout.py ADV (tests check both against the fonts):
 * what sizes a plate to its word must measure the word as drawn. */
export const ADV: Record<'caps' | 'display' | 'serif', number[]> = {
  caps: [235,309,367,857,604,902,781,197,405,405,513,579,246,576,252,427,704,364,577,603,650,622,634,537,633,635,254,278,579,579,579,538,1046,709,638,738,707,583,556,778,714,272,541,653,558,886,729,784,614,784,631,604,597,685,706,1018,670,635,577,377,427,377,677,725,235,586,655,607,655,602,371,596,618,274,274,578,267,941,617,610,655,655,409,532,433,616,565,820,571,604,490,470,272,470,579],
  display: [333,333,500,660,667,1000,889,278,389,389,556,660,333,333,333,278,667,667,667,667,667,667,667,667,667,667,333,333,660,660,660,611,740,778,778,778,778,722,667,833,833,389,667,833,667,944,833,833,722,833,778,722,722,833,778,1000,778,778,722,389,278,389,660,500,333,667,667,667,667,667,389,667,667,333,333,667,333,1000,667,667,667,667,444,611,444,667,611,944,667,611,556,389,278,389,660],
  serif: [253,263,296,639,551,766,817,187,361,361,495,585,252,504,244,468,565,342,503,485,515,459,527,487,544,513,278,287,602,663,602,438,848,629,632,670,725,610,566,705,755,341,636,675,586,868,770,729,589,781,664,554,659,682,632,902,699,670,652,300,492,300,535,744,320,523,504,432,542,429,321,449,536,302,276,515,277,809,580,488,551,507,426,381,336,567,533,685,526,481,445,306,318,306,649],
};
/** A word's drawn width: advances plus letter-spacing (em); caps are upper-cased. */
export const textW = (text: string, px: number, font: 'caps' | 'display' | 'serif', track: number): number => {
  const t = font === 'caps' ? text.toUpperCase() : text;
  let w = 0;
  for (const ch of t) {
    const k = ch.charCodeAt(0);
    w += (k >= 32 && k < 127 ? ADV[font][k - 32] : 800) / 1000 + track;
  }
  return w * px;
};
export const STAMP_PAD = 28;
/** A rect stamp's plate: wide enough for its word and a margin (never narrower than e.w). */
export const stampWidth = (text: string, w?: number) => Math.max(w ?? 0, 200, textW(text.toUpperCase(), TXT.stamp_rect, 'display', 0.06) + 2 * STAMP_PAD);
/** A round stamp's word size: shrunk until it fits inside the inner ring. */
export const stampRoundPx = (text: string) => {
  const px = text.length > 7 ? TXT.stamp_round_long : TXT.stamp_round;
  const w = textW(text.toUpperCase(), px, 'display', 0.04);
  return w <= 2 * 68 - 24 ? px : (px * (2 * 68 - 24)) / w;
};
/** The span (glyph-local x) and margin a word printed on a glyph must stay inside (mirrors diagram_layout GLYPH_SPAN). */
export const GLYPH_SPAN: Record<string, [number, number, number]> = {
  brick: [-122, 122, 10], tag: [-74, 104, 10], card: [-84, 100, 8], box: [-150, 150, 24], banknote: [-84, 84, 8], chip: [-26, 26, 4],
  latch: [-92, -26, 6],
};
/** A word's size on a glyph: nominal, shrunk until it fits the glyph's span (a gate: its width). */
export const glyphFitPx = (glyph: string, text: string, px: number, x: number, font: 'caps' | 'display' | 'serif', track: number, w?: number): number => {
  const [lo, hi, m] = glyph === 'gate' ? [-(w || 600) / 2, (w || 600) / 2, 20] : GLYPH_SPAN[glyph] ?? [0, 0, -1];
  if (m < 0 || !text) return px;
  const avail = 2 * Math.min(x - lo, hi - x) - 2 * m;
  const tw = textW(text, px, font, track);
  return tw <= avail || tw <= 0 ? px : (px * avail) / tw;
};
/** A doc's second line (its sub) sits this far below its first. */
export const DOC_Y = 40;
export const DOC_SUB_DY = 38;
/** A group drawn smaller than this drops its members' words (shapes stay): a miniature is compared by shape. */
export const GROUP_TEXT_MIN = 0.75;

/** The beam's resting angle (deg, + = right side down) for the weights on its pans. */
export const tiltFor = (left: number, right: number, max = 20): number =>
  left + right < 1e-3 ? 0 : max * Math.tanh((right - left) / (0.55 * (left + right) + 0.05));

// ---------------------------------------------------------------- component

export const SpineDiagram: React.FC<{props: SpineDiagramProps; duration: number}> = ({props, duration}) => (
  <StageTheme force>
    <DiagramInner props={props} duration={duration} />
  </StageTheme>
);

type Pt = {x: number; y: number};
type Ctx = {
  spec: DiagramSpec; byId: Record<string, El>; val: (id: string, key: string) => number; txt: (id: string, key: string) => string;
  textChange: (id: string, key: string) => {from: string; to: string; t: number; at: number} | null;
  since: (id: string) => number; accent: string; lit: (id: string) => number; tag: (id: string) => string; flash: (id: string) => number;
  C: {cream: string; dim: string; accent: string; deep: string; base: string; font: string; serif: string; display: string};
  abs: number; t0: number; frame: number; fps: number; beams: Record<string, BeamGeom>; pos: (id: string) => Pt;
  dirIntegral: (id: string) => number;
  needle: (id: string) => number;
  muted?: boolean;
  /** a spotlight cut-in's lit name: its size factor (1 = as drawn; SPOT_NAME once lit) */
  grow: (id: string) => number;
  /** the highest level a tank held in this state or any before it (a drained tank keeps its high-water mark) */
  peak: (id: string) => number;
  /** how far (local px) a part whose top spans local x0..x1 at height y may rise: DROP_EDGE inside the frame's top,
   * and clear of the chapter tag where it passes under it (diagram_layout.drop_fall) */
  headroom: (id: string, x0: number, x1: number, y: number) => number;
  /** the largest scale (<= 1.8) a stamp's box (local, about its centre) may grow to and stay in the frame, off the
   * chapter tag and the brand mark (diagram_layout.stamp_from) */
  growRoom: (id: string, b: [number, number, number, number]) => number;
  /** the palette before a spotlight dims it (inkOf mixes from it, then shades) */
  C0: Ctx['C'];
  /** a stated value's two ends in this scene (from, to): a gauge's figure snaps between them */
  ends: (id: string, key: string) => [number, number, number];
} & Shade;
type BeamGeom = {pivot: Pt; th: number; thv: number; tipL: Pt; tipR: Pt; sway: number; dropL: number; dropR: number};

const DiagramInner: React.FC<{props: SpineDiagramProps; duration: number}> = ({props, duration}) => {
  const st = useStage();
  const {fps, width, height} = useTheme();
  const frame = useCurrentFrame();
  const arr = useArrival();
  const sync = useSync();
  const t0 = useBeatStart();
  const spec = props.spec;
  const names = spec.states.map((s) => s.name);
  const k1 = Math.max(0, names.indexOf(props.state ?? names[0]));
  const build = !props.from_state || names.indexOf(props.from_state) < 0;
  const k0 = build ? -1 : names.indexOf(props.from_state as string);
  const to = tableOf(spec, k1);
  const from = build ? openingTable(spec, k1, to) : tableOf(spec, k0);
  const byId: Record<string, El> = Object.fromEntries(spec.elements.map((e) => [e.id, e]));
  // hide: an element's change held back for a later scene; reveal: an element's last change played again here
  // a hidden part stays as the state before this one left it, at both ends of the shot: on a shot within its state
  // (from_state == state) resetting only `to` to `from` still drew it (ep02 u083: UPHELD before the ruling is told)
  const prior = k1 > 0 ? tableOf(spec, k1 - 1) : null;
  for (const id of props.hide ?? []) {
    if (!to[id]) continue;
    const was = prior?.[id] ? {...prior[id]} : {...to[id], show: 0};
    from[id] = {...was};
    to[id] = {...was};
  }
  const revealed = new Set(props.reveal ?? []);
  for (const id of revealed) if (from[id]) from[id] = {...tableOf(spec, k0 - 1)[id]};
  const changed = (id: string) => [...NUM_KEYS, ...TEXT_KEYS].some((k) => from[id][k] !== to[id][k]);

  // timing: a change timed to a word (the `land` sync: the state's word; a land targeted at an element: its own) LANDS
  // on it: it reads as landed (landFrac of its length) SYNC_LAG frames after the word's onset, so it starts a little
  // before (ep02 u054: the prime gauge started on "prime" and settled 0.9 s after it). A build opens on the cut.
  // Untimed changes play in order, `stagger` apart, squeezed (to MIN_STAGGER) so the last settles SHOT_TAIL before
  // the shot ends (ep02 u022: eight parts 0.7 s apart ran 4 s past the line). Mirrored by diagram_layout.shot_events.
  const target = spec.states[k1];
  const landAt = sync.frameOf('land');
  const order = [...(target.order ?? []), ...spec.elements.map((e) => e.id).filter((id) => !(target.order ?? []).includes(id))];
  const start: Record<string, number> = {};
  const dur: Record<string, number> = {};
  // untimed exits leave first, at the land, and the untimed changes wait for them: the stage is cleared before the new
  // parts arrive (salad u044: RECEIPTS came in over the fading "$37M LENT"; mirrored by diagram_layout.timeline)
  const isLeaving = (id: string) => !!to[id] && from[id].show === 1 && to[id].show === 0;
  const clear0 = build ? 0 : order.some((id) => isLeaving(id) && typeof (spec.states[k1].set?.[id] ?? {}).at !== 'number') ? LEAVE_S : 0;
  for (const id of order) {
    if (!to[id]) continue;
    const ch = spec.states[k1].set?.[id] ?? {};
    const e = byId[id];
    const leaving = isLeaving(id);
    // an untimed exit is quick (0.45 s): a half-faded figure left over from the last sentence reads as clutter
    dur[id] = Math.round((typeof ch.dur === 'number' ? ch.dur : (e.drop && from[id].show === 0) || leaving ? (leaving ? LEAVE_S : 0.5) : 0.9) * fps);
  }
  const untimed = (id: string) => !!to[id] && changed(id) && typeof (spec.states[k1].set?.[id] ?? {}).at !== 'number' && !revealed.has(id) && !isLeaving(id);
  const nUntimed = order.filter(untimed).length;
  // the first change the land plays: a revealed part (at 0), else the first untimed one (after the exits)
  const firstId = order.find((id) => !!to[id] && revealed.has(id) && changed(id)) ?? order.find(untimed);
  const leadOf = (id: string | undefined) => (id ? Math.round(landFrac(byId[id], from[id], to[id]) * dur[id]) : 0);
  // a word on the cut has no time to clear the stage first: the exits and the new parts cross (salad u044: AMEX's
  // receipt, said on the cut, landed 1.1 s late behind the old state's exits)
  const clear = landAt !== undefined && !!firstId && !revealed.has(firstId) && landAt + SYNC_LAG - leadOf(firstId) < Math.round(clear0 * fps) ? 0 : clear0;
  const lead = (id: string | undefined) => leadOf(id) + (id && !revealed.has(id) ? Math.round(clear * fps) : 0);
  const m0 = build ? arrive(4, arr) : landAt !== undefined ? Math.max(0, landAt + SYNC_LAG - lead(firstId))
    : Math.max(Math.round(0.45 * fps), arr + 6);
  const tail = duration - Math.round(SHOT_TAIL * fps) - m0 - Math.round(clear * fps) - Math.round(0.9 * fps);
  const stagger0 = build ? Math.min(0.12, target.stagger ?? 0.6) : target.stagger ?? 0.6;
  const stagger = build || nUntimed < 2 ? stagger0 : Math.max(Math.min(stagger0, MIN_STAGGER), Math.min(stagger0, tail / fps / (nUntimed - 1)));
  // '*' sets (e.g. the whole diagram greys) keep their own timing for the keys they name
  const star = spec.states[k1].set?.['*'] ?? {};
  const starStart = m0 + Math.round((typeof star.at === 'number' ? star.at : 0) * fps);
  const starDur = Math.round((typeof star.dur === 'number' ? star.dur : 0.9) * fps);
  let n = 0;
  for (const id of order) {
    if (!to[id]) continue;
    const ch = spec.states[k1].set?.[id] ?? {};
    const own = sync.targetFrame('land', id);
    const leaving = isLeaving(id);
    // a revealed part plays its change on this shot's land, whatever its `at` in the state (ep02 u094: UPHELD's at 6.0 s
    // put it past the end of the 5 s reveal shot, so the reveal never showed it)
    const at = revealed.has(id) ? 0 : typeof ch.at === 'number' ? ch.at : leaving ? 0 : clear + n * stagger;
    if (untimed(id)) n++;
    // a part landed on its own word lands on it (as the state's land does)
    // a change not on a word of its own settles SHOT_TAIL before the cut: one cut off half way snaps to its end on the
    // next shot (ep02 u067: the latch's `at` 5.8 s in a 2.7 s shot)
    start[id] = own !== undefined ? Math.max(0, own + SYNC_LAG - Math.round(landFrac(byId[id], from[id], to[id]) * dur[id]))
      : Math.max(0, Math.min(m0 + Math.round(at * fps), duration - Math.round(SHOT_TAIL * fps) - dur[id]));
  }
  const ownKeys = (id: string) => spec.states[k1].set?.[id] ?? {};
  const startOf = (id: string, key: string) => (key in star && !(key in ownKeys(id)) ? starStart : start[id]);
  const durOf = (id: string, key: string) => (key in star && !(key in ownKeys(id)) ? starDur : dur[id]);
  const progress = (id: string, f: number, key = '') => clamp01((f - startOf(id, key)) / Math.max(1, durOf(id, key)));
  const valAt = (id: string, key: string, f: number): number => {
    const a = from[id]?.[key] as number;
    const b = to[id]?.[key] as number;
    if (a === b || a === undefined) return b ?? 0;
    const r = progress(id, f, key);
    const e = byId[id];
    const ease = key === 'fall' || (key === 'show' && e.drop && b > a) ? (t: number) => t * t : key === 'show' ? easeOut : easeIO;
    return lerp(a, b, ease(r));
  };
  const val = (id: string, key: string) => valAt(id, key, frame);
  // text keys: 'a | b | c' is a sequence of steps (a price raised twice); step i lands on the land sync targeted
  // `<id>#<i>` (default: one a second); settled, the last step shows
  const last = (v: unknown) => String(v ?? '').split(' | ').slice(-1)[0];
  const stepStarts = (id: string, steps: number) =>
    Array.from({length: steps}, (_, i) => sync.targetFrame('land', `${id}#${i + 1}`) ?? (start[id] ?? 0) + Math.round(i * 1.0 * fps));
  const textChange = (id: string, key: string) => {
    const a = last(from[id]?.[key]);
    const raw = String(to[id]?.[key] ?? '');
    if (String(from[id]?.[key] ?? '') === raw) return null;
    const steps = raw.split(' | ');
    if (steps.length === 1 && steps[0] === a) return null;
    const chain = [a, ...steps];
    const ss = stepStarts(id, steps.length);
    let i = 0;
    while (i + 1 < ss.length && frame >= ss[i + 1]) i++;
    return {from: chain[i], to: chain[i + 1], t: clamp01((frame - ss[i]) / Math.max(1, dur[id] ?? 1)), at: ss[i]};
  };
  const txt = (id: string, key: string) => {
    const c = textChange(id, key);
    return c ? (c.t >= 0.5 ? c.to : c.from) : last(to[id]?.[key]);
  };
  /** seconds since the element's latest change began (a step of a sequence counts) */
  const since = (id: string) => {
    const tc = textChange(id, 'text');
    return (frame - (tc ? tc.at : start[id] ?? 0)) / fps;
  };

  // ---- physics: beams and gauge needles are damped springs, integrated from the scene's first frame (at rest)
  const beamEls = spec.elements.filter((e) => e.kind === 'beam');
  const gaugeEls = spec.elements.filter((e) => e.kind === 'gauge');
  const onPan = (b: string, side: 'left' | 'right') => spec.elements.filter((e) => e.on === `${b}:${side}` || e.on === `${b}:${side}_chain` && (e.dy ?? 0) > (byId[b].cut_at ?? 112));
  const panLoad: Record<string, {L: El[]; R: El[]}> = Object.fromEntries(beamEls.map((b) => [b.id, {L: onPan(b.id, 'left'), R: onPan(b.id, 'right')}]));
  const weightOf = (e: El, f: number) => {
    const s = valAt(e.id, 'show', f);
    const present = e.drop ? (s >= 0.999 ? 1 : 0) : s;
    return present * (valAt(e.id, 'fall', f) > 0.02 ? 0 : 1) * valAt(e.id, 'weight', f);
  };
  const targetTilt = (b: El, f: number) => {
    const {L, R} = panLoad[b.id];
    const l = valAt(b.id, 'cut_left', f) > 0.02 ? 0 : L.reduce((s, e) => s + weightOf(e, f), 0);
    const r = valAt(b.id, 'cut_right', f) > 0.02 ? 0 : R.reduce((s, e) => s + weightOf(e, f), 0);
    return tiltFor(l, r, b.max_tilt ?? 20);
  };
  const sim = (() => {
    const th: Record<string, number> = {};
    const thv: Record<string, number> = {};
    const nd: Record<string, number> = {};
    const ndv: Record<string, number> = {};
    for (const b of beamEls) {
      th[b.id] = targetTilt(b, 0);
      thv[b.id] = 0;
    }
    for (const g of gaugeEls) {
      nd[g.id] = valAt(g.id, 'value', 0);
      ndv[g.id] = 0;
    }
    const sub = 4;
    const dt = 1 / (fps * sub);
    for (let f = 0; f < frame; f++) {
      for (const b of beamEls) {
        const tt = targetTilt(b, f);
        for (let j = 0; j < sub; j++) {
          thv[b.id] += (4.4 * 4.4 * (tt - th[b.id]) - 2 * 0.26 * 4.4 * thv[b.id]) * dt;
          th[b.id] += thv[b.id] * dt;
        }
      }
      for (const g of gaugeEls) {
        const tt = valAt(g.id, 'value', f);
        for (let j = 0; j < sub; j++) {
          ndv[g.id] += (81 * (tt - nd[g.id]) - 2 * 0.32 * 9 * ndv[g.id]) * dt;
          nd[g.id] += ndv[g.id] * dt;
        }
      }
    }
    return {th, thv, nd};
  })();
  const beams: Record<string, BeamGeom> = {};
  for (const b of beamEls) {
    const th = Math.max(-26, Math.min(26, sim.th[b.id]));
    const a = rad(th);
    const R = b.length ?? 420;
    const pivot = {x: val(b.id, 'x'), y: val(b.id, 'y')};
    beams[b.id] = {
      pivot, th, thv: sim.thv[b.id],
      tipL: {x: pivot.x - R * Math.cos(a), y: pivot.y - R * Math.sin(a)},
      tipR: {x: pivot.x + R * Math.cos(a), y: pivot.y + R * Math.sin(a)},
      sway: Math.max(-6, Math.min(6, -0.07 * sim.thv[b.id])),
      dropL: 1300 * Math.pow(val(b.id, 'cut_left'), 2),
      dropR: 1300 * Math.pow(val(b.id, 'cut_right'), 2),
    };
  }
  // positions: `on` anchors (resolved recursively), else the element's own (animated) x, y; a `fall` drops it
  const posCache: Record<string, Pt> = {};
  const pos = (id: string, depth = 0): Pt => {
    if (posCache[id]) return posCache[id];
    const e = byId[id];
    let p: Pt = {x: val(id, 'x'), y: val(id, 'y')};
    if (e.on && depth < 12) {
      const [ref, anchor] = e.on.split(':');
      const b = beams[ref];
      const be = byId[ref];
      if (b && anchor) {
        const along = (tip: Pt, d: number) => ({x: tip.x - d * Math.sin(rad(b.sway)), y: tip.y + d * Math.cos(rad(b.sway))});
        const hang = be.hang ?? 290;
        const cutAt = be.cut_at ?? 112;
        if (anchor === 'left') p = along(b.tipL, hang);
        else if (anchor === 'right') p = along(b.tipR, hang);
        else if (anchor === 'left_chain') p = along(b.tipL, e.dy ?? 0);
        else if (anchor === 'right_chain') p = along(b.tipR, e.dy ?? 0);
        else p = {...b.pivot};
        if (anchor === 'left' || (anchor === 'left_chain' && (e.dy ?? 0) > cutAt)) p = {x: p.x, y: p.y + b.dropL};
        if (anchor === 'right' || (anchor === 'right_chain' && (e.dy ?? 0) > cutAt)) p = {x: p.x, y: p.y + b.dropR};
        p = {x: p.x + (e.dx ?? 0), y: p.y + (anchor.endsWith('_chain') ? 0 : e.dy ?? 0)};
      } else if (byId[ref]) {
        const q = pos(ref, depth + 1);
        p = {x: q.x + (e.dx ?? 0), y: q.y + (e.dy ?? 0)};
      }
    }
    const fall = val(id, 'fall');
    if (fall > 0) p = {x: p.x, y: p.y + 1300 * fall * fall};
    posCache[id] = p;
    return p;
  };
  // a pipe's dots: offset = sum of speed x direction over time (smooth through a reversal)
  const dirIntegral = (id: string) => {
    const speed = 2.2;
    let off = (from[id]?.dir as number ?? 1) * speed * t0;
    for (let f = 0; f < frame; f++) off += valAt(id, 'dir', f) * speed;
    return off;
  };

  const accent = props.accent ?? target.accent ?? 'none';
  const reveal = (id: string) => {
    const i = (props.light ?? []).indexOf(id);
    if (i < 0) return null;
    return sync.targetFrame('reveal', i) ?? m0 + Math.round((1.2 + 0.7 * i) * fps);
  };
  const lit = (id: string) => {
    const at = reveal(id);
    return at === null ? 0 : clamp01((frame - at + 2) / 6);
  };
  const flash = (id: string) => {
    const at = reveal(id);
    if (at === null) return 0;
    const d = frame - at;
    return d < -2 || d > 22 ? 0 : d < 2 ? (d + 2) / 4 : 1 - (d - 2) / 20;
  };
  const C = {cream: st.secondary, dim: alpha(st.secondary, DIM_INK), accent: st.accent, deep: st.accentDeep, base: st.base, font: st.label,
    serif: st.serif, display: st.display};
  // a spotlight names a bare actor in its label slot; never a pan's load (its slot is the pan's rim; mirrored by
  // diagram_layout.tag_slot, which measures every slot before a shot asks for it)
  // nor a part inside a tank (its name would cross the tank's walls)
  const inTank = (id: string) => {
    const q = pos(id);
    return spec.elements.some((t) => t.kind === 'container' && val(t.id, 'show') > 0.5 && (() => {
      const tp = pos(t.id);
      const w = t.w ?? 230;
      return Math.abs(q.x - tp.x) <= w / 2 + 10 && q.y <= tp.y && q.y >= tp.y - (t.h ?? 270);
    })());
  };
  const tag = (id: string) => (txt(id, 'label') || !tagSlot(byId[id]) || inTank(id) ? '' : props.tags?.[id] ?? '');

  // the camera: from_focus (default: where the previous state rested) -> focus
  const foci: Record<string, [number, number, number]> = {all: [960, 540, 1], ...(spec.foci ?? {})};
  const restOf = (k: number) => (k >= 0 ? spec.states[k].focus ?? 'all' : 'all');
  const focus1 = props.focus && foci[props.focus] ? props.focus : restOf(k1);
  // a spotlight on the resting camera cuts in: the beat opens pushed toward the lit actors (diagram_layout.spot_foci,
  // the largest push that cuts nothing) and drifts the rest of the way in; their names grow, the rest dims
  // only an actor on stage at the end of the state can be lit: one that fell with a cut pan (forever_scale u079: the
  // bag) left the whole drawing dimmed around nothing (mirrors diagram_layout.layout, which drops it)
  const severed = (id: string, depth = 0): boolean => {
    const e = byId[id];
    if (!e?.on || depth > 8) return false;
    const [ref, anchor] = e.on.split(':');
    const be = byId[ref];
    if (anchor && be?.kind === 'beam') {
      const below = anchor === 'left' || anchor === 'right' || (e.dy ?? 0) > (be.cut_at ?? 112);
      if (below && Number(to[ref]?.[anchor.startsWith('left') ? 'cut_left' : 'cut_right'] ?? 0) > 0.6) return true;
    }
    return !!be && severed(ref, depth + 1);
  };
  const lights = (props.light ?? []).filter((id) => byId[id] && Number(to[id]?.show ?? 0) > 0.5 && !severed(id));
  // its focus name is the spot key, then the parts it fades: `|out=a,b` (gone whole), `|hush=c` (its words gone)
  const spotName = (grow: boolean) => {
    if (!lights.length || build || k0 !== k1 || focus1 !== restOf(k1)) return undefined;
    const base = spotKey(lights, names[k1], grow);
    return Object.keys(foci).find((k) => k.split('|')[0] === base);
  };
  const spotN = spotName(true) ?? spotName(false);
  const spot = spotN ? foci[spotN] : undefined;
  const spotGrow = !!spotN && spotN.startsWith('spot_');
  const rest1 = foci[focus1] ?? foci.all;
  const cutIn = !!spot && spot[2] > rest1[2] * 1.01;
  const fades = (k: string) => new Set(cutIn ? (spotN ?? '').split('|').filter((x) => x.startsWith(`${k}=`))
    .flatMap((x) => x.slice(k.length + 1).split(',')) : []);
  const gone = fades('out');
  const hushed = fades('hush');
  const focus0 = props.from_focus && foci[props.from_focus] ? props.from_focus : build ? focus1 : restOf(k0);
  // a spotlight straight after another spotlight's cut-in on the same state (from_focus names that cut-in:
  // diagram_layout.spot_follow) continues it as a move: it opens on the last shot's camera and pans or pushes on to
  // its own, the last shot's lit actors handing their light (and grown names) back and its faded parts coming back
  // over CARRY_S; opened from the resting camera the two pushes read as a jump cut (salad u116 > u117)
  const prevN = spot && props.from_focus && props.from_focus.startsWith('spot') && foci[props.from_focus]
    && props.from_focus.split('|')[0].endsWith(`_${names[k1].toLowerCase()}`) && foci[props.from_focus][2] > rest1[2] * 1.01
    ? props.from_focus : undefined;
  const prev = prevN ? foci[prevN] : undefined;
  const prevKey = (prevN ?? '').split('|')[0];
  const prevIds = prevN ? prevKey.slice(prevKey.indexOf('_') + 1, prevKey.lastIndexOf('_')).split('+') : [];
  const prevFades = (k: string) => new Set((prevN ?? '').split('|').filter((x) => x.startsWith(`${k}=`))
    .flatMap((x) => x.slice(k.length + 1).split(',')));
  const prevGone = prevFades('out');
  const carryF = Math.max(1, Math.round(CARRY_S * fps));
  const carry = prev ? 1 - clamp01(frame / carryF) : 0;
  const [fx0, fy0, fz0] = prev ?? (spot ? rest1.map((r, i) => lerp(r, spot[i], SPOT_FROM)) : foci[focus0] ?? foci.all);
  const [fx1, fy1, fz1] = spot ?? rest1;
  // a pull-out to a wider view lands by the change (what enters is in frame as it enters: an entering part drawn
  // half off the frame while the camera catches up read as cut); other moves drift across the shot or play on the land.
  // With the change on the cut (no land sync), it still lands in PULL_MIN: drifting out over the whole shot left the
  // entering parts cut at the edges and under the caption for seconds (salad u025: "$8M" under the caption, "ALLIED")
  const pullOut = !spot && !build && fz1 < fz0 * 0.97;
  const pullEnd = Math.max(m0, Math.round(PULL_MIN * fps));
  // a move to the state's camera arrives with the state's word (read as landed at CAM_LAND of its CAM_S, SYNC_LAG after
  // the word; it started 1.4 s after the change starts, 0.8 s after the word: ep02 u031); with no word it is setup and
  // finishes in the first CAM_FREE second (mirrored by diagram_layout.shot_events)
  const focusAtF = Math.round((target.focus_at ?? 0) * fps);
  const camLen = landAt !== undefined ? Math.round(CAM_S * fps) : Math.round(CAM_FREE * fps);
  const camStart = landAt !== undefined ? Math.max(0, landAt + SYNC_LAG + focusAtF - Math.round(CAM_LAND * camLen)) : focusAtF;
  const camT = pullOut ? easeIO(clamp01(frame / Math.max(1, pullEnd)))
    : spot || props.from_focus || focus0 === focus1 ? easeIO(clamp01(frame / Math.max(1, duration - 1))) : easeIO(clamp01((frame - camStart) / Math.max(1, camLen)));
  const cz = lerp(fz0, fz1, camT);
  const ccx = lerp(fx0, fx1, camT);
  const ccy = lerp(fy0, fy1, camT);
  const litAll = lights.reduce((m, id) => Math.max(m, lit(id)), 0);
  // a spotlight that holds the wide view gives its grown names (and a grown actor) back over the shot's last
  // RELEASE_S: the next shot on the same picture opens at their drawn size, not with a snap at the cut (ep02 u030 >
  // u031: the +$150K price, grown 1.45x, popped back). A cut-in is a new framing: its cut is a cut.
  const releaseF = Math.max(1, Math.round(RELEASE_S * fps));
  const release = spot && !cutIn ? 1 - clamp01((frame - (duration - 1 - releaseF)) / releaseF) : 1;
  // what stays in the light: the lit actors, what sits on them (a stamp, a figure) and what covers them
  const onLitOf = (ids: string[]) => {
    const f = (e: El, depth = 0): boolean => ids.includes(e.id) || (e.covers ?? []).some((c) => ids.includes(c))
      || (depth < 12 && !!e.on && !!byId[e.on.split(':')[0]] && f(byId[e.on.split(':')[0]], depth + 1));
    return f;
  };
  const onLit = onLitOf(lights);
  const onPrev = onLitOf(prevIds);
  // a cut-in is a new shot: dimmed from its first frame (its cropped parts are never seen at full ink); one that
  // continues the last cut-in keeps the rest dimmed and dims the last shot's actors as their light goes
  const dimOf = (e: El) => (lights.length && !onLit(e) ? (cutIn ? 1 : Math.max(litAll, carry)) * (onPrev(e) ? 1 - carry : 1) : 0);
  // a lit actor of the last shot stays lit as it opens (fully, when this shot lights it too)
  const litC = (id: string) => (!prevIds.includes(id) ? lit(id) : lights.includes(id) ? 1 : Math.max(lit(id), carry));
  const prevGrow = prevN?.startsWith('spot_') ?? false;
  // a part's local point on screen at this frame (up its groups, then through the camera) and local px -> screen px
  const toScreen = (id: string, x: number, y: number): [number, number, number] => {
    let wx = x;
    let wy = y;
    let k = 1;
    for (let g = byId[id]?.parent, d = 0; g && d < 6; g = byId[g]?.parent, d++) {
      wx = val(g, 'x') + val(g, 'scale') * wx;
      wy = val(g, 'y') + val(g, 'scale') * wy;
      k *= val(g, 'scale');
    }
    return [(wx - ccx) * cz + 960, (wy - ccy) * cz + 540, Math.max(k * cz, 1e-3)];
  };
  const ctx: Ctx = {spec, byId, val, txt, textChange, since, accent, lit: litC, flash, tag, C,
    abs: (t0 + frame) / fps, t0, frame, fps, beams, pos, dirIntegral,
    needle: (id) => sim.nd[id] ?? val(id, 'value'),
    grow: (id) => 1 + (SPOT_NAME - 1) * Math.max(spotGrow && lights.includes(id) ? litC(id) * release : 0,
      prevGrow && prevIds.includes(id) ? carry : 0),
    peak: (id) => {
      let m = 0;
      for (let k = 0; k <= k1; k++) {
        const r = tableOf(spec, k)[id];
        if (r && Number(r.show) > 0.5) m = Math.max(m, Number(r.level ?? 0));
      }
      return m;
    },
    headroom: (id, x0, x1, y) => {
      const [ax, ay, k] = toScreen(id, x0, y);
      const [bx] = toScreen(id, x1, y);
      const edge = Math.min(ax, bx) < TAG_ZONE[2] ? TAG_ZONE[3] + DROP_EDGE : DROP_EDGE;
      return Math.max(0, (ay - edge) / k);
    },
    growRoom: (id, b) => {
      const [x0, y0, k] = toScreen(id, b[0], b[1]);
      const [x1, y1] = toScreen(id, b[2], b[3]);
      return stampFrom([x0, y0, x1, y1], k);
    },
    C0: C, ends: (id, key) => [Number(from[id]?.[key] ?? 0), Number(to[id]?.[key] ?? 0), Number(from[id]?.show ?? 0)], ...NO_SHADE};
  const shaded = (e: El): Ctx => {
    const sh = shadeOf(C.base, dimOf(e));
    return sh === NO_SHADE ? ctx : {...ctx, ...sh,
      C: {...C, cream: sh.shade(C.cream), dim: sh.shade(C.dim), accent: sh.shade(C.accent), deep: sh.shade(C.deep)}};
  };
  // a weak spot's actor (too small on screen to be the subject: diagram_layout.spot_weak) grows on its anchor as it
  // lights, with what sits on it in its frame: `|grow=scale,x,y` on the spot's name (ep02 u083: the latch, 132px in
  // the wide hold, read as nothing)
  const growSpec = (spotN ?? '').split('|').find((x) => x.startsWith('grow='));
  const [growS, growX, growY] = growSpec ? growSpec.slice(5).split(',').map(Number) : [1, 0, 0];
  const growRoot = lights.length === 1 && growS > 1 ? byId[lights[0]] : undefined;
  // ... and the last cut-in's grown actor shrinks back as this shot opens
  const pGrow = (prevN ?? '').split('|').find((x) => x.startsWith('grow='));
  const [pS, pX, pY] = pGrow ? pGrow.slice(5).split(',').map(Number) : [1, 0, 0];
  const pRoot = prevIds.length === 1 && pS > 1 && carry > 0 && !(growRoot && growRoot.id === prevIds[0]) ? byId[prevIds[0]] : undefined;
  const growT = (e: El): string | undefined => {
    if (pRoot && e.parent === pRoot.parent && onPrev(e)) {
      const k = 1 + (pS - 1) * carry;
      return k === 1 ? undefined : `translate(${pX} ${pY}) scale(${k}) translate(${-pX} ${-pY})`;
    }
    if (!growRoot || e.parent !== growRoot.parent || !onLit(e)) return undefined;
    const k = 1 + (growS - 1) * litC(growRoot.id) * release;
    return k === 1 ? undefined : `translate(${growX} ${growY}) scale(${k}) translate(${-growX} ${-growY})`;
  };
  const camera = `translate(960 540) scale(${cz}) translate(${-ccx} ${-ccy})`;

  // groups: an element in a group is drawn in the group's frame (x, y, scale animate)
  const groupS = (id?: string, depth = 0): number => (!id || depth > 6 ? 1 : val(id, 'scale') * groupS(byId[id].parent, depth + 1));
  const groupT = (id?: string, depth = 0): string => {
    if (!id || depth > 6) return '';
    const g = byId[id];
    return `${groupT(g.parent, depth + 1)} translate(${val(id, 'x')} ${val(id, 'y')}) scale(${val(id, 'scale')})`;
  };
  return (
    <StageBackdrop duration={duration} tone="ink" seed={seedOf(spec.id)} light={{x: 50, y: 42}} still>
      <svg viewBox="0 0 1920 1080" width={width} height={height} style={{position: 'absolute', inset: 0}}>
        <defs>
          <filter id="sd-glow" x="-50%" y="-50%" width="200%" height="200%">
            <feGaussianBlur stdDeviation="12" />
          </filter>
        </defs>
        <g transform={camera}>
          {/* a grown lit actor comes forward: it may lie over the dimmed icons near it (never their words) */}
          {spec.elements.filter((e) => e.kind !== 'group').sort((a, b) => Number(!!growT(a)) - Number(!!growT(b))).map((e) => {
            const show = val(e.id, 'show');
            if (show <= 0.004 && !(e.kind === 'beam')) return null;
            // a miniature drops its words; so does what an overlay on stage `covers` (a stamp on a brick), except the
            // name printed below a part: the stamp lies on the glyph, the actor keeps its name (salad_back: HAUPT)
            const mini = groupS(e.parent) < GROUP_TEXT_MIN;
            const muted = mini || spec.elements.some((o) => o.covers?.includes(e.id) && val(o.id, 'show') > 0.5);
            if (muted && (e.kind === 'label' || e.kind === 'counter' || e.kind === 'stamp')) return null;
            // a cut-in never shows a cut word: what the frame would cut fades (diagram_layout._spot_fades)
            // (continuing the last cut-in: what it faded comes back, what this one fades goes, over CARRY_S)
            const goneO = gone.has(e.id) ? (prev && !prevGone.has(e.id) ? carry : 0) : prevGone.has(e.id) ? 1 - carry : 1;
            if (goneO <= 0.004 || (hushed.has(e.id) && (e.kind === 'label' || e.kind === 'counter' || e.kind === 'stamp'))) return null;
            const named = !mini && (e.kind === 'token' || e.kind === 'container');
            const hush = (id: string, k: string) => (named && k === 'label' ? txt(id, k) : '');
            // ... and a spotlight's name tag: a lit actor under a stamp still says who it is (salad_back S6: BANKS)
            const hushTag = (id: string) => (named ? tag(id) : '');
            return (
              <g key={e.id} transform={groupT(e.parent)} opacity={(e.parent ? clamp01(val(e.parent, 'show') * 1.2) : 1) * goneO}>
                <g transform={growT(e)}>
                  <Element c={hushed.has(e.id) ? {...shaded(e), txt: () => '', tag: () => '', muted: true}
                    : muted ? {...shaded(e), txt: hush, tag: hushTag, muted: true} : shaded(e)} e={e} />
                </g>
              </g>
            );
          })}
        </g>
        {props.note ? (
          <text x={1860} y={118} textAnchor="end" fontFamily={C.font} fontWeight={700} fontSize={24} letterSpacing="0.2em" fill={C.dim}>
            {props.note.toUpperCase()}
          </text>
        ) : null}
        {props.source ? (
          <text x={1860} y={1040} textAnchor="end" fontFamily={C.font} fontWeight={700} fontSize={20} letterSpacing="0.14em" fill={C.dim}>
            {props.source.toUpperCase()}
          </text>
        ) : null}
      </svg>
    </StageBackdrop>
  );
};

// ---------------------------------------------------------------- drawing

/** An element's ink: the accent when it is the subject, toward the accent when lit, toward grey when closed. */
const inkOf = (c: Ctx, id: string): string => {
  const g = c.val(id, 'grey');
  if (c.accent === id && g < 0.5) return c.shade(c.C0.accent);
  const base = mix(c.C0.cream, GREY, 0.7 * g);
  const l = Math.max(c.lit(id), c.val(id, 'lit'));
  return c.shade(l > 0 ? mix(base, c.C0.accent, l) : base);
};

const Text: React.FC<{c: Ctx; x: number; y: number; t: string; font?: string; size: number; col: string; anchor?: string; o?: number;
  halo?: string}> = ({
  c, x, y, t, font = 'caps', size, col, anchor = 'middle', o = 1, halo,
}) => {
  if (!t || o <= 0.01) return null;
  const fam = font === 'serif' ? c.C.serif : font === 'display' ? c.C.display : c.C.font;
  return (
    <text x={x} y={y} textAnchor={anchor as 'middle'} fontFamily={fam} fontWeight={font === 'caps' ? 700 : 400} fontStyle={font === 'serif' ? 'italic' : undefined}
      fontSize={size} letterSpacing={font === 'caps' ? '0.12em' : undefined} fill={c.word(col)} opacity={o} style={{fontVariantNumeric: 'tabular-nums'}}
      stroke={halo} strokeWidth={halo ? size * 0.22 : undefined} strokeLinejoin="round" paintOrder="stroke">
      {font === 'caps' ? t.toUpperCase() : t}
    </text>
  );
};

const Element: React.FC<{c: Ctx; e: El}> = ({c, e}) => {
  const props = {c, e};
  const fl = c.flash(e.id);
  const p = e.kind === 'beam' ? null : c.pos(e.id);
  const glow = fl > 0 && p ? <ellipse cx={p.x} cy={p.y - 40} rx={150 * (e.size ?? 1)} ry={100 * (e.size ?? 1)} fill={alpha(c.C.accent, 0.5 * fl)} filter="url(#sd-glow)"
    data-qc="terrain" /> : null; // a spotlight's glow is light on the ground, not a plate its name must fit (geometry_qc)
  const body = (() => {
    switch (e.kind) {
      case 'beam': return <Beam {...props} />;
      case 'token': return <Token {...props} />;
      case 'container': return <Container {...props} />;
      case 'flow':
      case 'arrow': return <Flow {...props} />;
      case 'counter': return <Counter {...props} />;
      case 'label': return <Label {...props} />;
      case 'gauge': return <Gauge {...props} />;
      case 'stamp': return <Stamp {...props} />;
      default: return null;
    }
  })();
  return (
    <g data-accent={c.accent === e.id ? '1' : undefined} {...slot(e.id)}>
      {glow}
      {body}
    </g>
  );
};

// ---- beam: plinth, pillar, pointer arc, chains, pans and the beam itself; contents are tokens `on` its pans

const Chain: React.FC<{len: number; ink: string; x2?: number; from?: number}> = ({len, ink, x2 = 0, from = 0}) => {
  const n = Math.max(1, Math.round((len - from) / 22));
  const ang = (Math.atan2(x2, len - from) * 180) / Math.PI;
  const links = [];
  for (let i = 0; i < n; i++) {
    const t = (i + 0.5) / n;
    const y = from + (len - from) * t;
    const x = x2 * t;
    links.push(i % 2 === 0 ? (
      <ellipse key={i} cx={x} cy={y} rx={7} ry={13} fill="none" stroke={ink} strokeWidth={5} transform={`rotate(${-ang} ${x} ${y})`} />
    ) : (
      <path key={i} d={`M${x} ${y - 12} L${x} ${y + 12}`} stroke={ink} strokeWidth={6} strokeLinecap="round" transform={`rotate(${-ang} ${x} ${y})`} />
    ));
  }
  return <g>{links}</g>;
};

const Beam: React.FC<{c: Ctx; e: El}> = ({c, e}) => {
  const b = c.beams[e.id];
  const show = c.val(e.id, 'show');
  if (show <= 0.004) return null;
  const ink = inkOf(c, e.id);
  const R = e.length ?? 420;
  const hang = e.hang ?? 290;
  const chain = e.chain ?? 150;
  const pw = e.pan_width ?? 150;
  const cutAt = e.cut_at ?? 112;
  const step = (o: number) => clamp01((show - o) / 0.4);
  const baseY = b.pivot.y + 550;
  const {x, y} = b.pivot;
  const side = (tip: Pt, drop: number, cut: number, key: string) => {
    const rot = 14 * cut;
    return (
      <g key={key}>
        <g transform={`translate(${tip.x} ${tip.y}) rotate(${b.sway})`}>
          <Chain len={cut > 0 ? cutAt - 6 : chain} ink={ink} />
        </g>
        {cut < 0.999 ? (
          <g transform={`translate(${tip.x} ${tip.y + drop}) rotate(${b.sway + rot} 0 ${hang})`} opacity={1 - clamp01((cut - 0.6) / 0.4)}>
            {cut > 0 ? <Chain len={chain} from={cutAt + 6} ink={ink} /> : null}
            <g transform={`translate(0 ${chain})`}>
              <Chain len={hang - chain} ink={ink} x2={-pw + 8} />
              <Chain len={hang - chain} ink={ink} x2={pw - 8} />
            </g>
            <circle cx={0} cy={chain} r={11} fill={c.C.base} stroke={ink} strokeWidth={6} />
            <path d={`M${-pw - 10} ${hang} L${pw + 10} ${hang} Q${pw - 10} ${hang + 40} ${pw - 60} ${hang + 40} L${-pw + 60} ${hang + 40} Q${-pw + 10} ${hang + 40} ${-pw - 10} ${hang} Z`}
              fill={c.C.base} stroke={ink} strokeWidth={8} strokeLinejoin="round" />
          </g>
        ) : null}
      </g>
    );
  };
  const teeth = 36;
  let seal = '';
  for (let i = 0; i <= teeth * 2; i++) {
    const a = (i / (teeth * 2)) * Math.PI * 2;
    const rr = i % 2 === 0 ? 50 : 44;
    seal += `${i === 0 ? 'M' : 'L'}${(x + rr * Math.cos(a)).toFixed(1)} ${(y + rr * Math.sin(a)).toFixed(1)} `;
  }
  return (
    <g>
      {e.base !== false ? (
        <g opacity={step(0)}>
          <path d={`M${x - 280} ${baseY} L${x + 280} ${baseY} L${x + 330} ${baseY + 72} L${x - 330} ${baseY + 72} Z`} fill={c.C.base} stroke={ink}
            strokeWidth={7} strokeLinejoin="round" />
          <rect x={x - 20} y={y + 30} width={40} height={baseY - y - 30} fill={alpha(c.C.cream, 0.08)} stroke={ink} strokeWidth={6} />
          <path d={`M${x - 60} ${baseY} Q${x - 22} ${baseY - 8} ${x - 22} ${baseY - 40} M${x + 60} ${baseY} Q${x + 22} ${baseY - 8} ${x + 22} ${baseY - 40}`}
            fill="none" stroke={ink} strokeWidth={6} strokeLinecap="round" />
          <path d={arc(x, y, 132, -26, 26)} fill="none" stroke={alpha(ink, 0.6)} strokeWidth={5} />
          {[-20, -10, 0, 10, 20].map((a) => (
            <path key={a} transform={`rotate(${a} ${x} ${y})`} d={`M${x} ${y - 132} L${x} ${y - (a === 0 ? 156 : 146)}`} stroke={ink}
              strokeWidth={a === 0 ? 7 : 5} strokeLinecap="round" />
          ))}
        </g>
      ) : null}
      <g opacity={step(0.3)}>
        {side(b.tipL, b.dropL, c.val(e.id, 'cut_left'), 'l')}
        {side(b.tipR, b.dropR, c.val(e.id, 'cut_right'), 'r')}
      </g>
      <g opacity={step(0.2)}>
        <g transform={`rotate(${b.th} ${x} ${y})`}>
          {e.base !== false ? (
            <>
              <path d={`M${x} ${y} L${x} ${y - 118}`} stroke={ink} strokeWidth={9} strokeLinecap="round" />
              <path d={`M${x - 12} ${y - 104} L${x} ${y - 128} L${x + 12} ${y - 104} Z`} fill={ink} />
            </>
          ) : null}
          <path d={`M${x - R - 6} ${y - 7} L${x - 46} ${y - 16} L${x + 46} ${y - 16} L${x + R + 6} ${y - 7} L${x + R + 6} ${y + 7} L${x + 46} ${y + 16} L${x - 46} ${y + 16} L${x - R - 6} ${y + 7} Z`}
            fill={ink} />
          <circle cx={x - R} cy={y} r={13} fill={c.C.base} stroke={ink} strokeWidth={6} />
          <circle cx={x + R} cy={y} r={13} fill={c.C.base} stroke={ink} strokeWidth={6} />
        </g>
        <path d={`${seal}Z`} fill={c.C.base} stroke={ink} strokeWidth={4} />
        <circle cx={x} cy={y} r={36} fill="none" stroke={ink} strokeWidth={4} />
        <path transform={`translate(${x} ${y})`} d="M0 -22 L6.5 -7 L23 -7 L10 3.5 L15 20 L0 10 L-15 20 L-10 3.5 L-23 -7 L-6.5 -7 Z" fill={ink} />
      </g>
      <Text c={c} x={x} y={y - 180} t={c.txt(e.id, 'label')} size={TXT.beam_label} col={ink} />
    </g>
  );
};

const arc = (cx: number, cy: number, r: number, a0: number, a1: number) => {
  const p = (a: number) => [cx + r * Math.sin(rad(a)), cy - r * Math.cos(rad(a))];
  const [x0, y0] = p(a0);
  const [x1, y1] = p(a1);
  return `M${x0} ${y0} A${r} ${r} 0 0 1 ${x1} ${y1}`;
};

// ---- tokens: shapes, origin at the bottom centre (they sit on pans); text keys swap with a flip, a fade or a roll

const Token: React.FC<{c: Ctx; e: El}> = ({c, e}) => {
  const show = c.val(e.id, 'show');
  const p = c.pos(e.id);
  const ink = inkOf(c, e.id);
  const s = (e.size ?? 1) * c.val(e.id, 'scale');
  const strength = c.val(e.id, 'strength');
  const since = c.since(e.id);
  // entrances: a drop falls from above and squashes on impact; others grow in
  let dy = 0;
  let sx = 1;
  let sy = 1;
  if (e.drop) {
    // it falls from at most DROP_PX above, never from above the frame: from its first visible frame its top stays
    // DROP_EDGE inside the frame (ep02 u019: the $250K brick entered cut off at the top)
    const gb = PORT_BOX[e.glyph ?? ''] ?? [-60, -glyphH(e.glyph), 60, 0];
    const fall = Math.min(DROP_PX, c.headroom(e.id, p.x + gb[0] * s, p.x + gb[2] * s, p.y - glyphH(e.glyph) * s));
    dy = show < 1 ? -fall * (1 - show) : 0;
    if (show >= 0.999) {
      const sq = wobble(since - 0.5, 0.12, 22, 7);
      sx = 1 + sq;
      sy = 1 - sq;
    }
  } else if (show < 1) {
    sx = sy = 0.6 + 0.4 * show;
  }
  // a flip on a text change (price tags)
  const tc = c.textChange(e.id, 'text');
  if (e.change === 'flip' && tc && tc.t > 0 && tc.t < 1) sx *= Math.abs(Math.cos(Math.PI * tc.t));
  const swing = e.swing ? wobble(since, 10, 6, 2.2) + (e.on && c.beams[e.on.split(':')[0]] ? -0.2 * c.beams[e.on.split(':')[0]].th : 0) : 0;
  const anchor = e.swing && e.on ? anchorOf(c, e) : null;
  const rot = c.val(e.id, 'rot') + (c.val(e.id, 'fall') > 0 ? 25 * c.val(e.id, 'fall') : 0);
  const fill = e.glyph && FILLED.has(e.glyph) ? ink : 'none';
  return (
    <g opacity={clamp01(show * (e.drop ? 4 : 1.6)) * strength * cutFade(c, e)}>
      <g transform={anchor ? `rotate(${swing} ${anchor.x} ${anchor.y})` : ''}>
        {anchor ? <path d={`M${anchor.x} ${anchor.y} L${p.x} ${p.y + dy - glyphH(e.glyph) * s * sy}`} stroke={ink} strokeWidth={4} /> : null}
        <g transform={`translate(${p.x} ${p.y + dy}) rotate(${rot}) scale(${s * sx} ${s * sy})`}>
          <GlyphShape c={c} e={e} ink={ink} fill={fill} />
        </g>
      </g>
      <Text c={c} x={p.x} y={p.y + (44 + (e.font_size ?? TXT.token_label) * 0.4) * s + (c.grow(e.id) - 1) * (e.font_size ?? TXT.token_label) * s * 0.74}
        t={c.txt(e.id, 'label')} size={(e.font_size ?? TXT.token_label) * s * c.grow(e.id)} col={ink} />
      {/* a spotlight's name: never smaller than TAG_PX (a small doc's own label size would be unreadable); its
          top stays where the label's would be (mirrored by diagram_layout) */}
      <Text c={c} x={p.x} y={p.y + (44 + (e.font_size ?? TXT.token_label) * 0.4) * s + Math.max(0, TAG_PX - (e.font_size ?? TXT.token_label) * s) * 0.74
        + (c.grow(e.id) - 1) * Math.max((e.font_size ?? TXT.token_label) * s, TAG_PX) * 0.74}
        t={c.tag(e.id)} size={Math.max((e.font_size ?? TXT.token_label) * s, TAG_PX) * c.grow(e.id)} col={ink} o={c.lit(e.id)} />
    </g>
  );
};

/** A token on a pan whose chain is cut falls with it and fades out (mirrored by diagram_layout: gone once cut). */
const cutFade = (c: Ctx, e: El, depth = 0): number => {
  if (!e.on || depth > 8) return 1;
  const [ref, anchor] = e.on.split(':');
  const be = c.byId[ref];
  if (anchor && c.beams[ref]) {
    const below = anchor === 'left' || anchor === 'right' || (e.dy ?? 0) > (be.cut_at ?? 112);
    return below ? 1 - clamp01((c.val(ref, anchor.startsWith('left') ? 'cut_left' : 'cut_right') - 0.6) / 0.4) : 1;
  }
  return be ? cutFade(c, be, depth + 1) : 1;
};

const anchorOf = (c: Ctx, e: El): Pt => {
  const [ref, anchor] = (e.on as string).split(':');
  if (anchor) {
    // loads hung one under another on the same anchor hang from the one above, so a string never runs over the words
    // of another load (forever_scale S3: VROOM's string crossed ROTHSTEIN's plate; diagram_layout.hang_from)
    const above = hangFrom(c, e);
    if (above) return c.pos(above.id);
    const dx = e.dx ?? 0;
    const dy = e.dy ?? 0;
    const p = c.pos(e.id);
    return {x: p.x - dx, y: p.y - dy};
  }
  // from a dial, the string leaves its rim toward the load (from its centre it ran over the dial's figure)
  const host = c.byId[ref];
  if (host?.kind === 'gauge') {
    const q = c.pos(ref);
    const p = c.pos(e.id);
    const end = {x: p.x, y: p.y - glyphH(e.glyph) * (e.size ?? 1) * c.val(e.id, 'scale')};
    const r = 100 * (host.size ?? 1);
    const d = Math.hypot(end.x - q.x, end.y - q.y) || 1;
    return {x: q.x + ((end.x - q.x) * r) / d, y: q.y + ((end.y - q.y) * r) / d};
  }
  return c.pos(ref);
};
// ... for as long as the load above is on stage: on their way out together (forever_scale S4) the lower one went back to
// the pan at the upper one's half-fade and its string swept across the upper one's words
const hangFrom = (c: Ctx, e: El): El | undefined => c.spec.elements
  .filter((o) => o.id !== e.id && o.on === e.on && o.kind === 'token' && (o.dy ?? 0) < (e.dy ?? 0) && c.val(o.id, 'show') > 0.004)
  .sort((a, b) => (b.dy ?? 0) - (a.dy ?? 0))[0];

const TAG_PX = 36;
// a spotlight's cut-in (mirrored by diagram_layout SPOT_NAME_SCALE, SPOT_FROM, spot_key): the lit name's size, how far
// into the push the beat opens, how far the rest dims once the actor lights
const SPOT_NAME = 1.3;
const RELEASE_S = 0.3; // a wide-hold spotlight's grown names ease back to size over its last 0.3s (diagram_layout.RELEASE_S)
const SPOT_FROM = 0.8;
const DRAINED = 0.25; // a tank this far below its high-water mark shows the mark (diagram_layout.DRAINED)
const STAMP_FROM = 1.8; // a stamp slams in from this size (diagram_layout.STAMP_FROM) ...
// ... no larger than keeps it in the frame (SAFE_PX inside) and off the chapter tag and the brand mark (BANDS)
const SAFE_PX = 8;
const TAG_ZONE = [0, 0, 660, 82];
const BRAND_ZONE = [1640, 1016, 1920, 1080];
const stampFrom = (b: [number, number, number, number], _k: number): number => {
  const cx = (b[0] + b[2]) / 2;
  const cy = (b[1] + b[3]) / 2;
  const hw = Math.max((b[2] - b[0]) / 2, 1);
  const hh = Math.max((b[3] - b[1]) / 2, 1);
  let m = Math.min(STAMP_FROM, (cx - SAFE_PX) / hw, (1920 - SAFE_PX - cx) / hw, (cy - SAFE_PX) / hh, (1080 - SAFE_PX - cy) / hh);
  for (const z of [TAG_ZONE, BRAND_ZONE]) {
    // apart on any axis keeps it off the zone: the farthest it may grow on the best one
    const lim = Math.max(z[2] <= cx - hw ? (cx - z[2]) / hw : 0, z[0] >= cx + hw ? (z[0] - cx) / hw : 0,
      z[3] <= cy - hh ? (cy - z[3]) / hh : 0, z[1] >= cy + hh ? (z[1] - cy) / hh : 0);
    if (lim > 0) m = Math.min(m, lim);
  }
  return Math.max(1, m);
};
const DROP_PX = 380; // a dropped part falls from this far above its place (diagram_layout.DROP_PX) ...
const DROP_EDGE = 24; // ... or less: its top never above this inside the frame
const CARRY_S = 0.5; // a spotlight continuing the last cut-in: the last shot's light, names and faded parts hand over (diagram_layout.CARRY_S)
const SPOT_DIM = 0.35;
const GAUGE_PLATE = {h: 1.3, pad: 0.9}; // the dial's name plate: height and side padding, in label px
const LEAVE_S = 0.45; // s: an untimed exit's length; the untimed changes of its state start once it is done
const STUB = 0.18; // a line drawn less than this fraction of its length is not shown: a stub reads as a stray dash
const lineFade = (draw: number) => clamp01((draw - STUB) / 0.3);
const SYNC_LAG = 4; // frames: a change timed to a word reads as landed this long after the word's onset (diagram_layout.SYNC_LAG_F)
const SHOT_TAIL = 0.3; // s: a state's untimed changes settle this long before the shot ends (diagram_layout.SHOT_TAIL_S) ...
const MIN_STAGGER = 0.25; // s: ... their stagger squeezed to no less than this (diagram_layout.MIN_STAGGER_S)
/** Where in its length a change reads as landed (its ease ~90% of the way; diagram_layout.land_frac): a drop at its
 *  impact, a fade-in or a stamp's slam (easeOut) early, a move or a needle (easeIO) late, a word swap at its middle. */
const landFrac = (e: El, a: Record<string, unknown>, b: Record<string, unknown>) => {
  if (Number(b.show) > Number(a.show)) return e.drop ? 1 : 0.54;
  return NUM_KEYS.some((k) => k !== 'show' && a[k] !== b[k]) ? 0.78 : 0.5;
};
const CAM_S = 1.4; // s: a camera move on a word (diagram_layout.CAM_S) ...
const CAM_LAND = 0.78; // ... reads as arrived this far through its easeIO
const CAM_FREE = 1.0; // s: a camera move on no word is setup, done within this of the cut (diagram_layout.CAM_FREE_S)
const PULL_MIN = 0.6; // s: a pull-out to a wider state lands no later than this when the change starts on the cut
const spotKey = (ids: string[], state: string, grow: boolean) =>
  `${grow ? 'spot_' : 'spotn_'}${[...ids].sort().join('+')}_${state.toLowerCase()}`;
const SELF_EVIDENT = new Set(['plane', 'coin', 'banknote', 'lock', 'key', 'chip', 'dial']);
const tagSlot = (e?: El) => !!e && e.kind === 'token' && !SELF_EVIDENT.has(e.glyph ?? '') && !(e.on ?? '').includes(':');

const FILLED = new Set(['brick', 'card', 'tag', 'lock', 'plate']);
const DARK_PRINTED = new Set(['brick', 'card', 'tag']);
const glyphH = (g?: string) => ({brick: 128, seat: 72, card: 124, coin: 32, chip: 52, seal: 100, lock: 46, tag: 116, box: 142, banknote: 104,
  plane: 60, latch: 50, dial: 104, gate: 92, plate: 54, key: 60, doc: 140} as Record<string, number>)[g ?? ''] ?? 60;

const GlyphShape: React.FC<{c: Ctx; e: El; ink: string; fill: string}> = ({c, e, ink: ink0}) => {
  const C = c.C;
  // a filled glyph printed with dark words keeps them readable when dimmed: its fill is lifted until they read
  const ink = DARK_PRINTED.has(e.glyph ?? '') && !e.dotted ? c.under(ink0, C.base) : ink0;
  const text = c.txt(e.id, 'text');
  const sub = c.txt(e.id, 'sub');
  const dark = C.base;
  const dotted = e.dotted;
  const w = e.w ?? 0;
  switch (e.glyph) {
    case 'brick': {
      const fill = mix(ink, '#7d8591', 0);
      return (
        <g>
          <rect x={-122} y={-128} width={244} height={128} rx={7} fill={fill} />
          <path d="M-112 -112 L112 -112 M-112 -100 L112 -100" stroke={alpha(dark, 0.16)} strokeWidth={3} />
          <rect x={-96} y={-128} width={30} height={128} fill={alpha(dark, 0.35)} />
          <text x={22} y={-50} textAnchor="middle" fontFamily={C.display} fontSize={glyphFitPx('brick', text, TXT.brick, 22, 'display', 0)} fill={dark}>{text}</text>
          <text x={22} y={-18} textAnchor="middle" fontFamily={C.font} fontWeight={700} fontSize={glyphFitPx('brick', sub, TXT.brick_sub, 22, 'caps', 0.14)} letterSpacing="0.14em" fill={alpha(dark, 0.8)}>
            {sub.toUpperCase()}
          </text>
        </g>
      );
    }
    case 'seat':
      return (
        <g>
          <path d="M17 -70 L24 -26 L-22 -26" fill="none" stroke={ink} strokeWidth={13} strokeLinecap="round" strokeLinejoin="round"
            strokeDasharray={dotted ? '1 17' : undefined} />
          <path d="M-4 -40 L14 -40" fill="none" stroke={ink} strokeWidth={8} strokeLinecap="round" strokeDasharray={dotted ? '1 13' : undefined} />
          <path d="M3 -24 L3 -4 M-14 -3 L20 -3" fill="none" stroke={ink} strokeWidth={8} strokeLinecap="round" strokeDasharray={dotted ? '1 12' : undefined} />
        </g>
      );
    case 'card':
      return (
        <g>
          <rect x={-100} y={-124} width={200} height={124} rx={12} fill={dotted ? 'none' : ink} stroke={ink} strokeWidth={6} />
          <rect x={-100} y={-124} width={16} height={124} fill={dotted ? 'none' : C.accent} />
          {text ? (
            <text x={8} y={-70} textAnchor="middle" fontFamily={C.font} fontWeight={700} fontSize={glyphFitPx('card', text, TXT.card, 8, 'caps', 0.14)} letterSpacing="0.14em" fill={dotted ? ink : dark}>
              {text.toUpperCase()}
            </text>
          ) : (
            <g>
              <rect x={-64} y={-90} width={40} height={30} rx={4} fill="none" stroke={dotted ? ink : dark} strokeWidth={4} />
              <path d="M-64 -30 L-40 -30 M-28 -30 L-4 -30 M8 -30 L32 -30 M44 -30 L68 -30" stroke={dotted ? ink : dark} strokeWidth={6} strokeLinecap="round" />
            </g>
          )}
          {sub ? <text x={8} y={-28} textAnchor="middle" fontFamily={C.serif} fontStyle="italic" fontSize={glyphFitPx('card', sub, TXT.card_sub, 8, 'serif', 0)} fill={dotted ? ink : dark}>{sub}</text> : null}
        </g>
      );
    case 'coin':
      return (
        <g>
          <circle cx={0} cy={-16} r={16} fill={dark} stroke={ink} strokeWidth={5} />
          <circle cx={0} cy={-16} r={5} fill={ink} />
        </g>
      );
    case 'chip':
      return (
        <g>
          <circle cx={0} cy={-26} r={26} fill={dark} stroke={ink} strokeWidth={7} />
          <text x={0} y={-18} textAnchor="middle" fontFamily={C.font} fontWeight={700} fontSize={glyphFitPx('chip', text, TXT.chip, 0, 'caps', 0)} fill={c.word(ink)}>{text}</text>
        </g>
      );
    case 'seal': {
      let d = '';
      for (let i = 0; i <= 80; i++) {
        const a = (i / 80) * Math.PI * 2;
        const rr = i % 2 === 0 ? 50 : 44;
        d += `${i === 0 ? 'M' : 'L'}${(rr * Math.cos(a)).toFixed(1)} ${(-50 + rr * Math.sin(a)).toFixed(1)} `;
      }
      return (
        <g>
          <path d={`${d}Z`} fill={dark} stroke={ink} strokeWidth={4} />
          <circle cx={0} cy={-50} r={36} fill="none" stroke={ink} strokeWidth={4} />
          <path transform="translate(0 -50)" d="M0 -22 L6.5 -7 L23 -7 L10 3.5 L15 20 L0 10 L-15 20 L-10 3.5 L-23 -7 L-6.5 -7 Z" fill={ink} />
        </g>
      );
    }
    case 'lock':
      return (
        <g transform="translate(0 -26)">
          <path d="M-13 -6 L-13 -20 A13 13 0 0 1 13 -20 L13 -6" fill="none" stroke={ink} strokeWidth={7} />
          <rect x={-21} y={-8} width={42} height={34} rx={5} fill={ink} />
          <circle cx={0} cy={6} r={4.5} fill={dark} />
          <path d="M0 8 L0 16" stroke={dark} strokeWidth={4} strokeLinecap="round" />
        </g>
      );
    case 'tag':
      return (
        <g>
          <path d="M-108 -58 L-74 -116 L104 -116 L104 0 L-74 0 Z" fill={ink} />
          <circle cx={-86} cy={-58} r={9} fill={dark} />
          <text x={14} y={-46} textAnchor="middle" fontFamily={C.display} fontSize={glyphFitPx('tag', text, text.length > 9 ? TXT.tag_long : TXT.tag, 14, 'display', 0)} fill={dark}>{text}</text>
          <text x={14} y={-14} textAnchor="middle" fontFamily={C.font} fontWeight={700} fontSize={glyphFitPx('tag', sub, TXT.tag_sub, 14, 'caps', 0.14)} letterSpacing="0.14em" fill={alpha(dark, 0.75)}>
            {sub.toUpperCase()}
          </text>
        </g>
      );
    case 'plate': {
      const pw = w || Math.max(240, textW(text, TXT.plate, 'caps', 0.08) + 56);
      return (
        <g>
          <rect x={-pw / 2} y={-54} width={pw} height={54} rx={6} fill={dark} stroke={ink} strokeWidth={5} />
          <text x={0} y={-17} textAnchor="middle" fontFamily={C.font} fontWeight={700} fontSize={TXT.plate} letterSpacing="0.08em" fill={c.word(ink)}>
            {text.toUpperCase()}
          </text>
        </g>
      );
    }
    case 'box':
      return (
        <g>
          <rect x={-150} y={-142} width={300} height={142} rx={8} fill={alpha(dark, 0.94)} stroke={ink} strokeWidth={6} />
          <path d="M120 -142 L120 -186 L156 -178 L120 -168" fill={alpha(ink, 0.35)} stroke={ink} strokeWidth={4} />
          <text x={0} y={-106} textAnchor="middle" fontFamily={C.font} fontWeight={700} fontSize={glyphFitPx('box', sub, TXT.box_sub, 0, 'caps', 0.14)} letterSpacing="0.14em" fill={c.word(ink)}>
            {sub.toUpperCase()}
          </text>
          <text x={0} y={-36} textAnchor="middle" fontFamily={C.display} fontSize={glyphFitPx('box', text, text.length > 6 ? TXT.box_long : TXT.box, 0, 'display', 0)} fill={ink}>{text}</text>
        </g>
      );
    case 'banknote':
      return (
        <g transform="translate(0 -52)">
          <rect x={-96} y={-52} width={192} height={104} rx={6} fill={dark} stroke={ink} strokeWidth={4} />
          <rect x={-84} y={-40} width={168} height={80} rx={3} fill="none" stroke={alpha(ink, 0.5)} strokeWidth={2} />
          <ellipse cx={0} cy={0} rx={26} ry={30} fill="none" stroke={ink} strokeWidth={3} />
          {text ? <text x={0} y={10} textAnchor="middle" fontFamily={C.display} fontSize={glyphFitPx('banknote', text, TXT.banknote, 0, 'display', 0)} fill={c.word(ink)}>{text}</text> : null}
        </g>
      );
    case 'plane':
      return (
        <path transform="translate(0 -30) rotate(90) scale(1.3)"
          d="M0 -26 C4 -26 5 -20 5 -12 L5 -4 L26 8 L26 14 L5 8 L4 20 L11 26 L11 30 L0 27 L-11 30 L-11 26 L-4 20 L-5 8 L-26 14 L-26 8 L-5 -4 L-5 -12 C-5 -20 -4 -26 0 -26 Z"
          fill="none" stroke={ink} strokeWidth={3} strokeLinejoin="round" />
      );
    case 'latch':
      return (
        <g transform="translate(0 -26)">
          <rect x={-15} y={-22} width={30} height={22} rx={6} fill={dark} stroke={ink} strokeWidth={6} />
          <rect x={-15} y={2} width={30} height={22} rx={6} fill={dark} stroke={ink} strokeWidth={6} />
          <g transform="translate(-26 0)">
            <rect x={-66} y={-24} width={66} height={48} rx={6} fill={dark} stroke={ink} strokeWidth={4} />
            <text x={-33} y={12} textAnchor="middle" fontFamily={C.serif} fontStyle="italic" fontWeight={700} fontSize={glyphFitPx('latch', text, TXT.latch, -59, 'serif', 0)} fill={c.word(ink)}>{text}</text>
          </g>
        </g>
      );
    case 'dial': {
      const ang = c.val(e.id, 'rot') + 30 * c.lit(e.id) + wobble(c.since(e.id), 0, 1) + (e.drift ? 22 * Math.sin(c.abs * 0.8) + 9 * Math.sin(c.abs * 1.9) : 0);
      return (
        <g transform="translate(0 -52)">
          <circle r={52} fill={dark} stroke={ink} strokeWidth={9} />
          {Array.from({length: 12}, (_, i) => i * 30).map((t) => (
            <path key={t} transform={`rotate(${t + ang})`} d="M0 -46 L0 -34" stroke={ink} strokeWidth={6} />
          ))}
          <path transform={`rotate(${ang})`} d="M0 8 L0 -38" stroke={ink} strokeWidth={10} strokeLinecap="round" />
          <circle r={10} fill={ink} />
        </g>
      );
    }
    case 'gate': {
      const gw = w || 600;
      const close = easeOut(clamp01(c.val(e.id, 'show') * 1.5));
      const stamp = clamp01(c.val(e.id, 'show') * 3 - 2);
      const bw = gw * close;
      return (
        <g>
          <path d={`M${-gw / 2} -92 L${-gw / 2 + bw} -92 M${-gw / 2} 0 L${-gw / 2 + bw} 0`} stroke={ink} strokeWidth={8} strokeLinecap="round" />
          {Array.from({length: 11}, (_, i) => -gw / 2 + (bw * i) / 10).map((bx, i) => (
            <path key={i} d={`M${bx} -92 L${bx} 0`} stroke={ink} strokeWidth={8} strokeLinecap="round" />
          ))}
          {stamp > 0.01 && text ? (
            <g transform={`translate(0 -46) rotate(-3) scale(${lerp(1.5, 1, easeOut(stamp))})`} opacity={stamp}>
              <rect x={-gw / 2} y={-36} width={gw} height={72} rx={6} fill={dark} stroke={ink} strokeWidth={7} />
              <text x={0} y={14} textAnchor="middle" fontFamily={C.display} fontSize={glyphFitPx('gate', text.toUpperCase(), TXT.gate, 0, 'display', 0.04, gw)} letterSpacing="0.04em" fill={c.word(ink)}>{text.toUpperCase()}</text>
            </g>
          ) : null}
        </g>
      );
    }
    case 'key':
      return (
        <g>
          <circle cx={0} cy={-46} r={13} fill="none" stroke={ink} strokeWidth={5} />
          <path d="M0 -33 L0 -4 M0 -14 L10 -14" stroke={ink} strokeWidth={5} strokeLinecap="round" />
        </g>
      );
    case 'doc':
      return (
        <g>
          <path d="M-50 -140 L30 -140 L50 -120 L50 0 L-50 0 Z" fill={dark} stroke={ink} strokeWidth={5} />
          {[0, 1, 2, 3, 4].map((i) => <path key={i} d={`M-34 ${-110 + i * 22} L34 ${-110 + i * 22}`} stroke={alpha(ink, 0.6)} strokeWidth={4} />)}
          {/* a doc's name is a label: the house label face (caps), not a serif aside (salad_back: 'RESCUE FUND' read small) */}
          {text ? <text x={0} y={DOC_Y} textAnchor="middle" fontFamily={C.font} fontWeight={700} letterSpacing="0.12em" fontSize={TXT.doc} fill={c.word(ink)}>{text.toUpperCase()}</text> : null}
          {sub ? <text x={0} y={DOC_Y + DOC_SUB_DY} textAnchor="middle" fontFamily={C.font} fontWeight={700} letterSpacing="0.12em" fontSize={TXT.doc} fill={c.word(ink)}>{sub.toUpperCase()}</text> : null}
        </g>
      );
    default:
      return <circle cx={0} cy={-20} r={20} fill="none" stroke={ink} strokeWidth={5} />;
  }
};

// ---- container: a reservoir with a level

const Container: React.FC<{c: Ctx; e: El}> = ({c, e}) => {
  const p = c.pos(e.id);
  const w = e.w ?? 230;
  const h = e.h ?? 270;
  const x = p.x - w / 2;
  const y = p.y - h;
  const ink = inkOf(c, e.id);
  const level = c.val(e.id, 'level');
  const top = y + h * (1 - level);
  const peak = c.peak(e.id);
  const hw = y + h * (1 - peak);
  const wave = 5 * Math.sin(c.abs * 2.1);
  const r = 34;
  const d = `M${x} ${y} L${x + w} ${y} L${x + w} ${y + h - r} Q${x + w} ${y + h} ${x + w - r} ${y + h} L${x + r} ${y + h} Q${x} ${y + h} ${x} ${y + h - r} Z`;
  const rows = [];
  for (let yy = top + 16; yy < y + h; yy += 14) rows.push(yy);
  const clip = `sd-clip-${e.id}`;
  return (
    <g opacity={clamp01(c.val(e.id, 'show') * 1.5)}>
      <clipPath id={clip}><path d={d} /></clipPath>
      <g clipPath={`url(#${clip})`}>
        <path d={`M${x} ${top + wave} Q${x + w / 2} ${top - wave} ${x + w} ${top + wave} L${x + w} ${y + h} L${x} ${y + h} Z`} fill={alpha(ink, 0.14)} />
        {rows.map((yy) => <path key={yy} d={`M${x} ${yy} L${x + w} ${yy}`} stroke={alpha(ink, 0.3)} strokeWidth={2} />)}
        <path d={`M${x} ${top + wave} Q${x + w / 2} ${top - wave} ${x + w} ${top + wave}`} stroke={ink} strokeWidth={4} fill="none" />
        {/* drained: the stain where it stood (salad S6: BAYONNE, emptied in S5, read as an empty glass) */}
        {peak - level >= DRAINED ? (
          <g>
            <path d={`M${x} ${hw} L${x + w} ${hw}`} stroke={alpha(ink, 0.7)} strokeWidth={4} strokeDasharray="14 10" />
            <path d={`M${x} ${hw} L${x + w} ${hw} L${x + w} ${hw + 26} L${x} ${hw + 26} Z`} fill={alpha(ink, 0.1)} />
          </g>
        ) : null}
      </g>
      <path d={d} fill="none" stroke={ink} strokeWidth={6} />
      <path d={`M${x - 10} ${y} L${x + w + 10} ${y}`} stroke={ink} strokeWidth={8} strokeLinecap="round" />
      <Text c={c} x={p.x} y={p.y + CONTAINER_LABEL_DY} t={c.txt(e.id, 'label')} size={e.font_size ?? TXT.container_label} col={ink} />
    </g>
  );
};

// ---- flows: pipes, dotted lines, streams of glyphs, arrows; run on absolute time

const refPt = (c: Ctx, r: Ref | undefined, e: El): Pt => {
  if (Array.isArray(r)) return {x: r[0], y: r[1]};
  if (!r) return {x: 0, y: 0};
  const [ref, anchor] = r.split(':');
  const b = c.beams[ref];
  const be = c.byId[ref];
  if (b && anchor) {
    const hang = be.hang ?? 290;
    const pw = be.pan_width ?? 150;
    if (anchor === 'left') return {x: b.tipL.x + (e.from === r ? pw + 8 : -pw - 8), y: b.tipL.y + hang - 14 + b.dropL};
    if (anchor === 'right') return {x: b.tipR.x + pw + 8, y: b.tipR.y + hang - 14 + b.dropR};
    if (anchor === 'left_chain') return b.tipL;
    if (anchor === 'right_chain') return b.tipR;
    return b.pivot;
  }
  const q = c.pos(ref);
  const t = c.byId[ref];
  if (!t || t.kind !== 'token') return q;
  // a line meets an icon at its outline, on the side facing its bend (or its other end): never its middle
  const other = e.from === r ? e.to : e.from;
  let toward: Pt;
  if (e.via) toward = {x: e.via[0], y: e.via[1]};
  else if (Array.isArray(other)) toward = {x: other[0], y: other[1]};
  else {
    const oref = (other ?? '').split(':')[0];
    toward = c.byId[oref] && !c.beams[oref] ? c.pos(oref) : {x: q.x, y: q.y + 1000};
  }
  return portPt(t.glyph, t.size ?? 1, q, toward, (c.txt(ref, 'text').trim() ? 1 : 0) + (c.txt(ref, 'sub').trim() ? 1 : 0), lineHalf(e));
};

/** An icon's own outline at size 1, origin at its bottom centre (mirrors studio/schemas/diagram_layout.py PORT_BOX). */
export const PORT_BOX: Record<string, [number, number, number, number]> = {
  brick: [-122, -128, 122, 0], seat: [-28, -76, 30, 0], card: [-100, -124, 100, 0], coin: [-21, -37, 21, 0],
  chip: [-30, -56, 30, 0], seal: [-50, -100, 50, 0], lock: [-24, -56, 24, 0], tag: [-108, -116, 104, 0],
  box: [-150, -186, 156, 0], banknote: [-96, -104, 96, 0], plane: [-40, -64, 40, 4], latch: [-96, -52, 15, 0],
  dial: [-56, -108, 56, 4], key: [-15, -61, 15, 0], doc: [-50, -140, 50, 0],
};
export const PORT_M = 24;
/** A tank's name: this far below its floor (mirrors diagram_layout.CONTAINER_LABEL_DY; at 46 it touched the floor). */
export const CONTAINER_LABEL_DY = 60;
/** Half a flow's drawn width at rest (mirrors diagram_layout.line_half): its side stays off the icon too. */
export const lineHalf = (e: El): number => {
  const style = e.style ?? (e.kind === 'arrow' ? 'arrow' : 'pipe');
  const w = e.width ?? 1;
  if (style === 'pipe') return (22 * w + 14) / 2;
  if (style === 'dots') return 4;
  if (style === 'arrow') return Math.max(4 * w, e.glyph ? 13 : 0);
  return 40 * (e.size ?? 0.56);
};
export const portPt = (glyph: string | undefined, size: number, o: Pt, toward: Pt, lines = 0, pad = 0): Pt => {
  const g0 = PORT_BOX[glyph ?? ''] ?? [-20, -40, 20, 0];
  // a doc's name is printed under it: a line leaves below its words, not through them
  const g = glyph === 'doc' && lines ? [g0[0], g0[1], g0[2], DOC_Y + 8 + (lines - 1) * DOC_SUB_DY] : g0;
  const cx = o.x + ((g[0] + g[2]) / 2) * size;
  const cy = o.y + ((g[1] + g[3]) / 2) * size;
  const hw = ((g[2] - g[0]) / 2) * size;
  const hh = ((g[3] - g[1]) / 2) * size;
  const dx = toward.x - cx;
  const dy = toward.y - cy;
  const n = Math.hypot(dx, dy);
  if (n < 1e-6) return {x: cx, y: cy};
  // below a doc's name: straight down from under it (its words are wider than the doc: a slant would graze them)
  const m = PORT_M * size + pad;
  if (glyph === 'doc' && lines && toward.y > cy + hh) return {x: cx, y: cy + hh + m};
  const t = Math.min(dx ? hw / Math.abs(dx) : 1e18, dy ? hh / Math.abs(dy) : 1e18);
  return {x: cx + dx * t + (m * dx) / n, y: cy + dy * t + (m * dy) / n};
};

const Flow: React.FC<{c: Ctx; e: El}> = ({c, e}) => {
  const show = c.val(e.id, 'show');
  const ink = inkOf(c, e.id);
  const a = refPt(c, e.from, e);
  const b = refPt(c, e.to, e);
  const v = e.via ? {x: e.via[0], y: e.via[1]} : {x: (a.x + b.x) / 2, y: Math.max(a.y, b.y) + 30};
  const d = `M${a.x} ${a.y} Q${v.x} ${v.y} ${b.x} ${b.y}`;
  const at = (u: number) => ({x: (1 - u) * (1 - u) * a.x + 2 * (1 - u) * u * v.x + u * u * b.x, y: (1 - u) * (1 - u) * a.y + 2 * (1 - u) * u * v.y + u * u * b.y});
  const len = Math.hypot(v.x - a.x, v.y - a.y) + Math.hypot(b.x - v.x, b.y - v.y);
  const style = e.style ?? (e.kind === 'arrow' ? 'arrow' : 'pipe');
  const rate = c.val(e.id, 'rate');
  const w = 22 * c.val(e.id, 'width');
  const draw = easeIO(clamp01(show * 1.2));
  // undrawn, nothing: a zero-length dash with a round cap still paints a blob the stroke's width (forever_scale u076:
  // the MILES -> SEATS line, gone, left a dash floating under the pan)
  if (draw < 0.01) return null;
  // ep02 u076_z: the loop, cut mid-exit, left its last 10% (a 40 px stub at 25%) under the bag; it fades out by STUB
  const label = c.txt(e.id, 'label');
  const mid = at(0.5);
  const lbl = label ? <Text c={c} x={mid.x + (e.dx ?? 0)} y={mid.y - w - 26 + (e.dy ?? 0)} t={label} size={e.font_size ?? TXT.flow_label} col={ink} o={draw} /> : null;
  if (style === 'pipe') {
    const off = c.dirIntegral(e.id);
    const dir = c.val(e.id, 'dir');
    return (
      <g opacity={lineFade(draw)}>
        <path d={d} fill="none" stroke={alpha(ink, 0.18)} strokeWidth={w + 14} strokeLinecap="round" pathLength={1} strokeDasharray={`${draw} 2`} />
        <path d={d} fill="none" stroke={alpha(ink, 0.55)} strokeWidth={Math.max(2, w * 0.34)} strokeLinecap="round" pathLength={1} strokeDasharray={`${draw} 2`} />
        {draw > 0.98 && w > 1 ? (
          <path d={d} fill="none" stroke={ink} strokeWidth={Math.max(3, w * 0.42)} strokeLinecap="round" strokeDasharray={`2 ${Math.max(14, 40 - w)}`}
            strokeDashoffset={-off} />
        ) : null}
        {draw > 0.98 ? (
          <g transform={`translate(${mid.x} ${mid.y}) rotate(${(Math.atan2(b.y - a.y, b.x - a.x) * 180) / Math.PI}) scale(${Math.sign(dir) * Math.min(1, Math.abs(dir) * 3)} 1)`}>
            <path d="M-10 -14 L10 0 L-10 14" fill="none" stroke={ink} strokeWidth={5} strokeLinecap="round" strokeLinejoin="round" />
          </g>
        ) : null}
        {lbl}
      </g>
    );
  }
  if (style === 'dots') {
    return (
      <g>
        <path d={d} fill="none" stroke={ink} strokeWidth={6} strokeLinecap="round" strokeDasharray="2 14" pathLength={undefined}
          strokeDashoffset={-c.abs * 30 * c.val(e.id, 'dir')} opacity={draw} />
        {lbl}
      </g>
    );
  }
  if (style === 'arrow') {
    const end = at(1);
    const pre = at(0.96);
    const ang = (Math.atan2(end.y - pre.y, end.x - pre.x) * 180) / Math.PI;
    const beads = [];
    if (e.glyph && draw > 0.9) {
      for (let i = 0; i < 4; i++) {
        const u = (c.abs * 0.5 + i / 4) % 1;
        const q = at(u);
        beads.push(<circle key={i} cx={q.x} cy={q.y} r={11} fill={c.C.base} stroke={ink} strokeWidth={5} opacity={clamp01(u / 0.1) * clamp01((1 - u) / 0.1)} />);
      }
    }
    // fading as it draws in and out: a short stub of a line on its way out read as a stray dash (forever_scale u076)
    return (
      <g opacity={lineFade(draw)}>
        <path d={d} fill="none" stroke={ink} strokeWidth={8 * c.val(e.id, 'width')} strokeLinecap="round" pathLength={1} strokeDasharray={`${draw} 2`} />
        {draw > 0.95 ? (
          <path transform={`translate(${end.x} ${end.y}) rotate(${ang})`} d="M-22 -16 L0 0 L-22 16" fill="none" stroke={ink} strokeWidth={8}
            strokeLinecap="round" strokeLinejoin="round" />
        ) : null}
        {beads}
        {lbl}
      </g>
    );
  }
  // glyphs: a stream of tokens; rate > 1 adds lanes, rate < 1 thins it (one in 1/rate runs)
  const lanes = [{dy: 0, o: 1, ph: 0}, {dy: -62, o: clamp01(rate - 1), ph: 0.37}, {dy: 58, o: clamp01(rate - 2), ph: 0.71}];
  const keepEvery = rate < 1 ? Math.max(1, Math.round(1 / Math.max(0.05, rate))) : 1;
  const thin = rate < 1 ? 1 - (1 - rate) : 1;
  const spacing = 92 * (e.size ?? 0.56) / 0.56;
  const speed = 46 * (e.size ?? 0.56) / 0.56;
  const grow = clamp01(show * 1.3 - 0.15);
  const gs = e.size ?? 0.56;
  return (
    <g>
      {lanes.map((ln, li) => {
        if (ln.o <= 0.01) return null;
        const a2 = a;
        const b2 = {x: b.x, y: b.y + ln.dy};
        const v2 = {x: v.x, y: v.y + ln.dy * 0.6};
        const pt = (u: number) => ({x: (1 - u) * (1 - u) * a2.x + 2 * (1 - u) * u * v2.x + u * u * b2.x, y: (1 - u) * (1 - u) * a2.y + 2 * (1 - u) * u * v2.y + u * u * b2.y});
        const n = Math.ceil(len / spacing) + 1;
        const shift = ((c.abs * speed + ln.ph * spacing) % spacing) / len;
        const items = [];
        for (let i = 0; i < n; i++) {
          const u = i * (spacing / len) + shift;
          if (u > grow || u > 1) continue;
          const q = pt(u);
          const idx = Math.floor((c.abs * speed) / spacing) - i;
          const kept = keepEvery > 1 && ((idx % keepEvery) + keepEvery) % keepEvery !== 0 ? Math.max(0, thin - 0.0) * 0 : 1;
          const o = ln.o * clamp01(u / 0.08) * clamp01((1 - u) / 0.06) * kept;
          if (o <= 0.01) continue;
          items.push(
            <g key={i} transform={`translate(${q.x} ${q.y + 18 * gs / 0.56}) scale(${gs})`} opacity={o}>
              <GlyphShape c={c} e={{...e, glyph: e.glyph, dotted: false}} ink={ink} fill="none" />
            </g>,
          );
        }
        return (
          <g key={li}>
            <path d={`M${a2.x} ${a2.y} Q${v2.x} ${v2.y} ${b2.x} ${b2.y}`} fill="none" stroke={alpha(ink, 0.5 * ln.o)} strokeWidth={6} strokeLinecap="round"
              strokeDasharray="2 16" opacity={grow} />
            {items}
          </g>
        );
      })}
      {lbl}
    </g>
  );
};

// ---- counters, labels, gauges, stamps

const fmt = (e: El, v: number) => `${e.prefix ?? ''}${v.toLocaleString('en-US', {minimumFractionDigits: e.decimals ?? 0, maximumFractionDigits: e.decimals ?? 0})}${e.suffix ?? ''}`;

const Counter: React.FC<{c: Ctx; e: El}> = ({c, e}) => {
  const p = c.pos(e.id);
  const ink = inkOf(c, e.id);
  const show = c.val(e.id, 'show');
  const size = (e.font_size ?? TXT.counter) * c.val(e.id, 'scale');
  const anchor = e.anchor ?? 'middle';
  // a counter's figure is set in the display face unless the spec names serif or display (the schema's default 'caps'
  // means "not chosen"; the layout model measures it as display)
  const font = e.font && e.font !== 'caps' ? e.font : 'display';
  const tc = c.textChange(e.id, 'text');
  const pop = lerp(0.7, 1, easeOut(clamp01(show)));
  const main = (t: string, col: string, o = 1) => <Text c={c} x={0} y={0} t={t} font={font} size={size} col={col} anchor={anchor} o={o} />;
  let body: React.ReactNode;
  if (tc && e.change === 'strike') {
    // the old figure moves up, shrinks and is struck through; the new one takes its place in the accent
    const t = easeIO(tc.t);
    const wEst = textW(tc.from, size, font === 'serif' ? 'serif' : 'display', 0);
    const x0 = anchor === 'end' ? -wEst : anchor === 'middle' ? -wEst / 2 : 0;
    body = (
      <g>
        <g transform={`translate(0 ${-size * 1.0 * t}) scale(${lerp(1, 0.6, t)})`} opacity={lerp(1, 0.7, t)}>
          {main(tc.from, t > 0.5 ? mix(ink, GREY, 0.3) : ink)}
          {t > 0.01 ? <path d={`M${x0 - 8} ${-size * 0.34} L${x0 - 8 + (wEst + 16) * clamp01(t * 1.4)} ${-size * 0.34}`} stroke={c.C.accent} strokeWidth={size * 0.11} strokeLinecap="round" /> : null}
        </g>
        <g transform={`scale(${lerp(1.4, 1, t)})`}>{main(tc.to, c.C.accent, clamp01(t * 2 - 0.6))}</g>
      </g>
    );
  } else if (e.change === 'roll' && !e.text) {
    body = main(fmt(e, c.val(e.id, 'value')), ink);
  } else if (tc && e.change === 'flip') {
    body = <g transform={`scale(1 ${Math.abs(Math.cos(Math.PI * tc.t))})`}>{main(c.txt(e.id, 'text'), ink)}</g>;
  } else {
    body = main(e.text || tc ? c.txt(e.id, 'text') : fmt(e, c.val(e.id, 'value')), ink);
  }
  return (
    <g opacity={clamp01(show * 2)}>
      <g transform={`translate(${p.x} ${p.y}) scale(${pop})`}>{body}</g>
      <Text c={c} x={p.x} y={p.y + size * 0.42 + 14} t={c.txt(e.id, 'label')} size={Math.max(TXT.counter_label, size * 0.3)} col={ink} anchor={anchor} />
      <Text c={c} x={p.x} y={p.y + size * 0.42 + 14 + Math.max(TXT.counter_label, size * 0.3) + 8} t={c.txt(e.id, 'sub')} size={TXT.counter_sub} col={c.C.dim} anchor={anchor} />
    </g>
  );
};

const Label: React.FC<{c: Ctx; e: El}> = ({c, e}) => {
  const p = c.pos(e.id);
  const ink = inkOf(c, e.id);
  return (
    <Text c={c} x={p.x} y={p.y} t={c.txt(e.id, 'text')} font={e.font ?? 'caps'} size={(e.font_size ?? TXT.label) * c.val(e.id, 'scale')} col={ink}
      anchor={e.anchor ?? 'middle'} o={clamp01(c.val(e.id, 'show') * 1.6) * c.val(e.id, 'strength')} />
  );
};

const Gauge: React.FC<{c: Ctx; e: El}> = ({c, e}) => {
  const p = c.pos(e.id);
  const show = c.val(e.id, 'show');
  const ink = inkOf(c, e.id);
  const r = 100 * (e.size ?? 1);
  const lo = e.min ?? 0;
  const hi = e.max ?? 100;
  const angOf = (v: number) => -115 + (230 * (Math.max(lo, Math.min(hi, v)) - lo)) / (hi - lo);
  // the needle springs (integrated with the beams in the scene's sim)
  const needle = c.needle(e.id);
  // its figure never counts through values the story does not state (forever_scale u054: 19% -> 6% read 15% on the
  // way, the very figure the narration was about to give for something else): it holds the stated value it leaves
  // until the needle has settled on the new one, then snaps
  const [v0, v1, shown0] = c.ends(e.id, 'value');
  const settled = Math.abs(c.val(e.id, 'value') - v1) < 1e-6 && Math.abs(needle - v1) <= 0.02 * (hi - lo);
  const figure = Math.max(lo, Math.min(hi, settled || shown0 < 0.5 ? v1 : v0));
  const s = 0.5 + 0.5 * easeOut(clamp01(show));
  const ticks = Array.from({length: 5}, (_, i) => lo + ((hi - lo) * i) / 4);
  // the dial's name rides a plate on its rim, out of the needle's sweep (on the face the needle ran through PRIME at
  // 6% and the word crowded the ticks: forever_scale u054-u062); the needle stops short of the plate (diagram_layout
  // GAUGE_PLATE mirrors it)
  const label = c.txt(e.id, 'label');
  const lpx = TXT.gauge_label * (e.size ?? 1);
  const ph = lpx * GAUGE_PLATE.h;
  const pw = textW(label, lpx, 'caps', 0.12) + lpx * GAUGE_PLATE.pad;
  const tip = label.trim() ? -r + ph / 2 + 14 : -r + 22;
  return (
    <g opacity={clamp01(show * 1.5)} transform={`translate(${p.x} ${p.y}) scale(${s})`}>
      <circle r={r} fill={c.C.base} stroke={ink} strokeWidth={8} />
      {ticks.map((t) => <path key={t} transform={`rotate(${angOf(t)})`} d={`M0 ${-r + 8} L0 ${-r + 30}`} stroke={ink} strokeWidth={6} strokeLinecap="round" />)}
      <g transform={`rotate(${angOf(needle)})`}>
        <path d={`M0 12 L0 ${tip}`} stroke={ink} strokeWidth={9} strokeLinecap="round" />
      </g>
      <circle r={12} fill={ink} />
      {label.trim() ? (
        <g>
          <rect x={-pw / 2} y={-r - ph / 2} width={pw} height={ph} rx={ph * 0.22} fill={c.C.base} stroke={ink} strokeWidth={5} />
          <Text c={c} x={0} y={-r + 0.37 * lpx} t={label} size={lpx} col={ink} />
        </g>
      ) : null}
      <Text c={c} x={0} y={r * 0.72} t={c.muted ? '' : fmt(e, figure)} font="display" size={TXT.gauge_value * (e.size ?? 1)}
        col={c.accent === e.id ? c.C.accent : c.C.cream} halo={c.C.base} />
    </g>
  );
};

const Stamp: React.FC<{c: Ctx; e: El}> = ({c, e}) => {
  const p = c.pos(e.id);
  const t = clamp01(c.val(e.id, 'show'));
  const ink = inkOf(c, e.id);
  const s = e.size ?? 1;
  const text = c.txt(e.id, 'text');
  // it slams in from STAMP_FROM its size, or less: grown, it stays in the frame and off the chapter tag and the brand
  // mark (diagram_layout.stamp_from)
  const half = e.style === 'rect' ? [stampWidth(text, e.w) / 2 + 3, 39] : [89, 89];
  const rx = half[0] * s;
  const ry = half[1] * s;
  const from = c.growRoom(e.id, [p.x - rx, p.y - ry, p.x + rx, p.y + ry]);
  const land = lerp(from, 1, easeOut(t)) * (1 - wobble(c.since(e.id) - 0.9, 0.05, 20, 8));
  if (e.style === 'rect') {
    const w = stampWidth(text, e.w);
    return (
      <g opacity={clamp01(t * 3)}>
        <g transform={`translate(${p.x} ${p.y}) rotate(-9) scale(${land * s})`}>
          <rect x={-w / 2} y={-36} width={w} height={72} rx={6} fill={alpha(INK_BG, 0.9)} stroke={ink} strokeWidth={6} />
          <text x={0} y={17} textAnchor="middle" fontFamily={c.C.display} fontSize={TXT.stamp_rect} letterSpacing="0.06em" fill={c.word(ink)}>{text.toUpperCase()}</text>
        </g>
      </g>
    );
  }
  const r = 86;
  let d = '';
  for (let i = 0; i <= 80; i++) {
    const a = (i / 80) * Math.PI * 2;
    const rr = i % 2 === 0 ? r : r - 7;
    d += `${i === 0 ? 'M' : 'L'}${(rr * Math.cos(a)).toFixed(1)} ${(rr * Math.sin(a)).toFixed(1)} `;
  }
  return (
    <g opacity={clamp01(t * 3)}>
      <g transform={`translate(${p.x} ${p.y}) rotate(-10) scale(${land * s})`}>
        <path d={`${d}Z`} fill={alpha(INK_BG, 0.9)} stroke={ink} strokeWidth={6} />
        <circle r={r - 18} fill="none" stroke={ink} strokeWidth={4} />
        <text x={0} y={13} textAnchor="middle" fontFamily={c.C.display} fontSize={stampRoundPx(text)} letterSpacing="0.04em" fill={c.word(ink)}>
          {text.toUpperCase()}
        </text>
      </g>
      <Text c={c} x={p.x} y={p.y + 126 * s} t={c.txt(e.id, 'sub')} size={TXT.stamp_sub * s} col={ink} o={clamp01(t * 2 - 0.6)} />
    </g>
  );
};
