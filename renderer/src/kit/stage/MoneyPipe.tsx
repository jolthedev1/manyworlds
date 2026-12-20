// v2.7 Money Pipe: ONE evolving diagram, built once and then only modified (docs/STAGE.md "Money Pipe").
//
// A member's card swipe flows through a card partner (banknote) into the loyalty program (a reservoir) and on to
// the airline (an engraved seal). Each state S1..S9 adds to the last: the pandemic (S2), the offshore box (S3),
// the daily sweep to the lenders (S4), the tripwire (S5), the one unlocked dial (S6), three copies (S7), the
// loan repaid (S8), what is left (S9). Tokens are told apart by SHAPE, drawn in cream; the ONE accent marks
// what the sentence is about. A scene that names `from_state` opens exactly as the previous pipe scene closed
// and plays the change on its `land` sync, so the diagram is never redrawn and its symbols are learned once.
import React from 'react';
import {interpolate, useCurrentFrame} from 'remotion';
import {alpha, cutFloor, formatNumber} from '../common';
import {useSync} from '../sync';
import {StageTheme, useStage, useTheme} from '../theme';
import {StageBackdrop, seedOf} from './Stage';
import {mix} from './tokens';
import {FramePinned, useBeatCamera} from '../../beats/Camera';
import {arrive, slot, useArrival, useBeatStart} from '../../motion/context';

type PipeStateName = 'S1' | 'S2' | 'S3' | 'S4' | 'S5' | 'S6' | 'S7' | 'S8' | 'S9';
type Focus = 'all' | 'machine' | 'inlets' | 'card' | 'reservoir' | 'exits' | 'box' | 'valve' | 'ledger' | 'dial' | 'seal' | 'gauge';

export type MoneyPipeProps = {
  state?: PipeStateName;
  from_state?: PipeStateName;
  accent?: string;
  focus?: Focus;
  from_focus?: Focus;
  /** explicit cameras [cx, cy, zoom] from the planner's bounds fit (studio/planner/framing.py); override FOCI */
  cam?: [number, number, number];
  from_cam?: [number, number, number];
  /** the four exits before S3: true builds them in on a scene that only adds them (from_state === state); 'shown'
   *  opens with them up (a scene after the one that built them: ep01 u047 rebuilt them at the cut) */
  exits?: boolean | 'shown';
  hide?: string[];
  reveal?: string[];
  light?: string[];
  breakage?: boolean;
  labels?: Record<string, string>;
  copies?: string[];
  copy_notes?: string[];
  counter?: number;
  note?: string;
  source?: string;
};

// ---------------------------------------------------------------- the state table

/** Every quantity the drawing reads; a scene interpolates two of these (from_state -> state). */
type Shape = {
  built: number; // 0 = nothing drawn yet (the build-in starts from here), 1 = the base machine
  flightsW: number; // flights inlet thickness (1 = normal, a trickle in the pandemic)
  partnerW: number; // card-partner inlet thickness
  outletDir: number; // +1 program -> airline, -1 reversed
  level: number; // reservoir fill 0..1
  contents: number; // 0 = the valuables sit in the reservoir, 1 = lifted into the box
  exits: number;
  box: number;
  valve: number;
  divert: number; // share of the inflow the valve sends to the ledger
  ledger: number;
  ledgerGone: number; // the ledger slides off the frame
  ownership: number;
  locks: number;
  thread: number;
  door: number;
  dial: number;
  cards: number; // the member card twice: in the box and at the dial
  copies: number;
  grey: number; // the box goes grey (neither opened nor removed)
  gauge: number;
};

const ZERO: Shape = {built: 0, flightsW: 0, partnerW: 0, outletDir: 1, level: 0, contents: 0, exits: 0, box: 0, valve: 0, divert: 0,
  ledger: 0, ledgerGone: 0, ownership: 0, locks: 0, thread: 0, door: 0, dial: 0, cards: 0, copies: 0, grey: 0, gauge: 0};

export const PIPE_STATES: PipeStateName[] = ['S1', 'S2', 'S3', 'S4', 'S5', 'S6', 'S7', 'S8', 'S9'];

/** The diagram in state `s` (each state adds to the last). */
export const shapeOf = (s: PipeStateName, exitsEarly = false): Shape => {
  const k = Math.max(1, PIPE_STATES.indexOf(s) + 1);
  const pandemic = k >= 2 && k <= 7;
  const lent = k >= 4 && k <= 7;
  return {
    built: 1,
    flightsW: pandemic ? 0.12 : 1,
    partnerW: pandemic ? 0.5 : 1,
    outletDir: pandemic ? -1 : 1,
    level: k === 1 ? 0.42 : k >= 8 ? 0.7 : 0.8,
    contents: k >= 3 ? 1 : 0,
    exits: k >= 3 || exitsEarly ? 1 : 0,
    box: k >= 3 ? 1 : 0,
    valve: k >= 4 ? 1 : 0,
    divert: lent ? 1 : 0,
    ledger: k >= 4 ? 1 : 0,
    ledgerGone: k >= 8 ? 1 : 0,
    ownership: k >= 4 ? 1 : 0,
    locks: lent && k >= 5 ? 1 : 0,
    thread: lent && k >= 5 ? 1 : 0,
    door: k >= 5 ? 1 : 0,
    dial: k >= 6 ? 1 : 0,
    cards: k >= 6 ? 1 : 0,
    copies: k === 7 ? 1 : 0,
    grey: k >= 8 ? 1 : 0,
    gauge: k >= 9 ? 1 : 0,
  };
};

/** Schema part names -> state-table keys. */
const PART_KEY: Record<string, keyof Shape> = {flights: 'flightsW', partner: 'partnerW', outlet: 'outletDir', level: 'level', contents: 'contents',
  exits: 'exits', box: 'box', valve: 'valve', ledger: 'ledger', ledger_gone: 'ledgerGone', ownership: 'ownership', locks: 'locks', thread: 'thread',
  door: 'door', dial: 'dial', cards: 'cards', grey: 'grey', gauge: 'gauge'};
/** The element each state-table key draws, under the planner's element ids (MONEY_PIPE_ELEMENTS): a `land:<element>`
 *  sync times every key the element draws (land:box the box, its contents and its greying; land:card the copies'
 *  cards; land:counter the copies). PART_KEY's names still time their one key. diagram_geometry.PIPE_KEY_EL mirrors it. */
export const KEY_EL: Record<keyof Shape, string> = {built: 'card', flightsW: 'flights', partnerW: 'partner', outletDir: 'outlet', level: 'reservoir',
  contents: 'box', exits: 'exits', box: 'box', valve: 'valve', divert: 'valve', ledger: 'ledger', ledgerGone: 'ledger', ownership: 'ownership',
  locks: 'thread', thread: 'thread', door: 'door', dial: 'dial', cards: 'card', copies: 'counter', grey: 'box', gauge: 'gauge'};
/** The keys a `land` sync targeted at `name` times: its PART_KEY key, or every key its element draws. */
export const landKeys = (name: string): Array<keyof Shape> => {
  const out = new Set<keyof Shape>();
  if (PART_KEY[name]) out.add(PART_KEY[name]);
  for (const [k, el] of Object.entries(KEY_EL)) if (el === name) out.add(k as keyof Shape);
  return [...out];
};

/** Where each change sits in the morph (0 = first .. 1 = last): the order the eye should follow. */
const ORDER: Record<keyof Shape, number> = {built: 0, flightsW: 0.05, partnerW: 0.15, outletDir: 0.35, level: 0.5, contents: 0.15, exits: 0.1,
  box: 0, valve: 0, divert: 0.25, ledger: 0.1, ledgerGone: 0, ownership: 0.55, locks: 0.35, thread: 0, door: 0.45, dial: 0, cards: 0.4,
  copies: 0, grey: 0.35, gauge: 0};

/** The morph: key k starts ORDER[k] * ORDER_SPAN into it and runs MORPH_W of it (easeIO), reading as landed MORPH_LAND
 *  of the way; a change timed to a word reads as landed SYNC_LAG frames after the word's onset (tools/pipe_parity.py
 *  mirrors these; SpineDiagram SYNC_LAG, diagram_layout.SYNC_LAG_F). */
const ORDER_SPAN = 0.55;
const MORPH_W = 0.45;
const MORPH_LAND = 0.78;
const SYNC_LAG = 4;

/** Where the camera rests in each state when the scene names no focus (the base machine fills the frame). */
export const STATE_FOCUS: Record<PipeStateName, Focus> = {S1: 'machine', S2: 'machine', S3: 'all', S4: 'all', S5: 'all', S6: 'all', S7: 'all',
  S8: 'all', S9: 'all'};

export const DEFAULT_ACCENT: Record<PipeStateName, string> = {S1: 'card', S2: 'reservoir', S3: 'box', S4: 'valve', S5: 'thread', S6: 'dial',
  S7: 'counter', S8: 'card', S9: 'card'};

// S7's copies are other airlines' machines: each copy's seal and reservoir carry its own names. Was: the two copies
// beside United's drew United's labels, so DELTA and AMERICAN each sat over a seal reading UNITED and a MILEAGEPLUS
// tank (ep01 u082). A copy named by airline or by program gets the other from this table; an unknown name labels
// the seal and leaves the tank unnamed.
export const COPY_PROGRAMS: Record<string, string> = {UNITED: 'MILEAGEPLUS', DELTA: 'SKYMILES', AMERICAN: 'AADVANTAGE'};
export const copyLabels = (name: string): {airline: string; program: string} => {
  const n = name.toUpperCase().replace(/[^A-Z]/g, '');
  const byProgram = Object.entries(COPY_PROGRAMS).find(([, prog]) => prog === n);
  if (byProgram) return {airline: byProgram[0], program: name.toUpperCase()};
  return {airline: name.toUpperCase(), program: COPY_PROGRAMS[n] ?? ''};
};

export const PIPE_LABELS: Record<string, string> = {
  card: 'YOUR CARD', partner: 'CHASE', partner_sub: 'BUYS MILES', flights: 'FLIGHTS', program: 'MILEAGEPLUS', airline: 'UNITED',
  cash: 'CASH', outlet: 'AWARD SEATS', box: 'CAYMAN CO.', valve: 'DAILY', lenders: 'LENDERS', thread: 'DEFAULT', door: 'NEW PROGRAM',
  dial: 'WHAT YOUR MILES BUY', dial_sub: 'FULL DISCRETION', gauge: 'OWED TO MEMBERS', gauge_value: '$7.8B', counter: '',
  counter_label: 'BORROWED AGAINST MILES',
  'exit:0': 'DEVALUE', 'exit:1': 'MOVE MONEY', 'exit:2': 'SHUT DOWN', 'exit:3': 'BANKRUPTCY',
};

/** Camera targets (1920x1080 diagram units): centre and zoom. `machine` holds the base machine with its card and its
 *  YOUR CARD label inside the title-safe sides under the beat camera's 4.5% push (x 135..1748 at 1.02 x 1.045 lands
 *  on 98..1818); at 1.12 the label sat 31px from the left edge. */
export const FOCI: Record<Focus, [number, number, number]> = {
  all: [960, 470, 1], machine: [941, 352, 1.02], inlets: [600, 420, 1.4], card: [330, 420, 1.9], reservoir: [960, 410, 1.6], exits: [960, 340, 1.55],
  box: [980, 650, 1.55], valve: [760, 520, 1.55], ledger: [1420, 660, 1.6], dial: [1340, 470, 1.35], seal: [1500, 420, 1.55],
  gauge: [960, 400, 1.75],
};

// ---------------------------------------------------------------- geometry (1920x1080 units)

const G = {
  card: {x: 250, y: 380}, // 250: YOUR CARD (x 135..312) stays title-safe at zoom 1 under the beat's 4.5% push (was 200)
  note: {x: 520, y: 380},
  tank: {x: 845, y: 255, w: 230, h: 270},
  seal: {x: 1640, y: 400, r: 92},
  plane: {x: 960, y: 178},
  valve: {x: 712, y: 380},
  coin2: {x: 812, y: 380}, // 812 (was 800): the 2c reads apart from the DAILY stamp (1.5 em)
  coin1: {x: 1150, y: 400},
  dial: {x: 1400, y: 470, r: 52},
  box: {x: 810, y: 660, w: 300, h: 130},
  ledger: {x: 1330, y: 680, w: 130, h: 104},
  door: {x: 1640, y: 732},
  // the four exits (fears): a row of doors over the reservoir, each wired to it. Spaced so their words stand 1.5 em
  // apart (were 610/790/1120/1320: "DEVALUE MOVE MONEY", "SHUT DOWN BANKRUPTCY" read as one phrase) and exit 2's
  // DEFAULT runs clear of exit 3's door
  exits: [{x: 530, y: 214}, {x: 750, y: 214}, {x: 1130, y: 214}, {x: 1455, y: 214}],
};

/** Each part's box at rest, labels included (diagram units): studio/planner/framing.py PIPE_BOXES mirrors this table
 *  (tests/test_round13.py pins the two together). The camera fade reads it. */
export const PART_BOX: Record<string, [number, number, number, number]> = {
  card: [150, 318, 350, 500], partner: [410, 318, 632, 528], flights: [890, 100, 1030, 216], reservoir: [828, 240, 1092, 588],
  seal: [1532, 296, 1748, 560], box: [798, 598, 1124, 842], valve: [614, 284, 822, 450], ledger: [1296, 648, 1484, 842],
  door: [1528, 680, 1752, 832], dial: [1228, 400, 1572, 624], gauge: [801, 318, 1119, 452],
  'exit:0': [440, 120, 620, 252], 'exit:1': [630, 120, 870, 252], 'exit:2': [1020, 120, 1410, 262], 'exit:3': [1330, 120, 1580, 252],
  coin2: [782, 290, 842, 350], coin1: [1120, 370, 1180, 430],
};
/** The frame a part may use (1080p px, under the beat camera): above the caption band, off the chapter tag's corner
 *  and the brand mark (diagram_layout BANDS / BRAND; framing.py CAPTION_TOP / CHROME). */
export const PIPE_CLEAR = {bottom: 880, tag: [0, 0, 660, 82], brand: [1640, 1016, 1920, 1080]} as const;
/** A part's opacity under the camera, by its margin to the clear frame: whole and EDGE_FADE_PX or more inside it, 1;
 *  touching an edge, the tag's corner, the brand mark or the caption band, 0; between, it fades. So a part is never
 *  drawn cut or under the chrome (ep01: the UNITED seal 9-32% off in u029..u045, CHASE 40% off in u040, YOUR CARD in
 *  u042, u049; FLIGHTS under the tag in u037..u046) while a drift carries it across an edge: it fades as it nears it.
 *  Was: faded by the share past the edge (2-5%), judged under a 4.5% push the pipe never gets (plan.py keeps the
 *  beat camera off money_pipe), so a part could hang 2-5% off or sit under the tag (spine-comp r18). The beat's own
 *  camera (useBeatCamera) is applied: its scale about its origin and its shift. */
export const EDGE_FADE_PX = 12;
export type BeatCam = {scale: number; tx: number; ox: number; oy: number};
export const partShown = (box: readonly number[], cam: [number, number, number], beat: BeatCam = {scale: 1, tx: 0, ox: 0.5, oy: 0.5}): number => {
  const [cx, cy, z] = cam;
  const ox = beat.ox * 1920;
  const oy = beat.oy * 1080;
  const sx = (x: number) => ((x - cx) * z + 960 - ox) * beat.scale + ox + beat.tx;
  const sy = (y: number) => ((y - cy) * z + 470 - oy) * beat.scale + oy;
  const b = [sx(box[0]), sy(box[1]), sx(box[2]), sy(box[3])];
  if (b[2] <= 0 || b[0] >= 1920 || b[3] <= 0 || b[1] >= 1080) return 0;
  let m = Math.min(b[0], 1920 - b[2], b[1], PIPE_CLEAR.bottom - b[3]);
  for (const q of [PIPE_CLEAR.tag, PIPE_CLEAR.brand]) m = Math.min(m, Math.max(b[0] - q[2], q[0] - b[2], b[1] - q[3], q[1] - b[3]));
  return clamp01(m / EDGE_FADE_PX);
};

/** The ledger leaving (S8) is gone by this share of its slide off the frame: sliding through at 0.2 alpha it crossed
 *  the door's NEW PROGRAM (LENDERS over it 10 frames after the u089 cut). */
const LEDGER_FADE = 0.15;

// the ownership return wire: x 1772 (was 1800, which ran in the frame's margin, outside title safe)
const OWN_PATH = `M${G.box.x + G.box.w - 40} ${G.box.y} L${G.box.x + G.box.w - 40} 640 L1772 640 L1772 ${G.seal.y} L${G.seal.x + G.seal.r + 4} ${G.seal.y}`;

const easeIO = (t: number) => (t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2);
const clamp01 = (t: number) => Math.max(0, Math.min(1, t));
const lerp = (a: number, b: number, t: number) => a + (b - a) * t;

// ---------------------------------------------------------------- component

export const MoneyPipe: React.FC<{props: MoneyPipeProps; duration: number}> = ({props, duration}) => (
  <StageTheme force>
    <PipeInner props={props} duration={duration} />
  </StageTheme>
);

const PipeInner: React.FC<{props: MoneyPipeProps; duration: number}> = ({props, duration}) => {
  const st = useStage();
  const {fps, width, height} = useTheme();
  const frame = useCurrentFrame();
  const arr = useArrival();
  const sync = useSync();
  const state: PipeStateName = PIPE_STATES.includes(props.state as PipeStateName) ? (props.state as PipeStateName) : 'S1';
  const build = !props.from_state;
  // the exits named early (`exits`) build in on a scene that only adds them (from_state === state)
  const exitsFrom = props.exits === 'shown' || (Boolean(props.exits) && props.from_state !== props.state);
  const to = shapeOf(state, Boolean(props.exits));
  const from = build ? {...ZERO, outletDir: to.outletDir} : shapeOf(props.from_state as PipeStateName, exitsFrom);
  // hide: a part of this change held back for a later word; reveal: a part that plays here although from_state has it
  for (const part of props.hide ?? []) {
    const k = PART_KEY[part];
    if (k) to[k] = from[k];
  }
  for (const part of props.reveal ?? []) {
    const k = PART_KEY[part];
    if (k) from[k] = k === 'outletDir' ? 1 : k === 'flightsW' || k === 'partnerW' ? 1 : k === 'level' ? 0.42 : 0;
  }
  // the change: a build-in from nothing over ~2.4 s (done before the scene shows when it arrives by a transition),
  // or the state change on the `land` sync over ~1.3 s
  const landAt = sync.frameOf('land');
  const mDur = build ? Math.round(2.4 * fps) : Math.round(1.3 * fps);
  const revealed = new Set((props.reveal ?? []).map((x) => PART_KEY[x]));
  const keys = Object.keys(to) as Array<keyof Shape>;
  const offOf = (key: keyof Shape) => (revealed.has(key) ? 0 : ORDER[key] * ORDER_SPAN);
  const changed = keys.filter((key) => from[key] !== to[key]);
  const firstOff = changed.length ? Math.min(...changed.map(offOf)) : 0;
  // the change FINISHES on its word: the first key reads as landed (MORPH_LAND of its MORPH_W window) SYNC_LAG after
  // the land word. Was: the morph started on the word, so 13 of ep01's 15 named changes landed 0.47-0.8 s after it
  // (tools/pipe_parity.py; the spine's r15 rule). A word too near the cut for that clamps the start at 0, and then the
  // ORDER offsets are skipped (every key plays at once): staggered, the later keys would land later still
  const lead = Math.round(mDur * (firstOff + MORPH_W * MORPH_LAND));
  const onCut = !build && landAt !== undefined && landAt + SYNC_LAG < lead;
  const m0 = build ? arrive(4, arr) : landAt !== undefined ? Math.max(0, landAt + SYNC_LAG - lead) : Math.max(Math.round(0.45 * fps), arr + 6);
  // a part landed on its own word (`land` targeted at the part's name: a PART_KEY name or the planner's element id,
  // landKeys) lands on it; a key two names time lands on the earlier word
  const ownLand: Partial<Record<keyof Shape, number>> = {};
  if (!build) {
    const names = new Set([...Object.keys(PART_KEY), ...Object.values(KEY_EL)]);
    for (const part of names) {
      const w = sync.targetFrame('land', part);
      if (w === undefined) continue;
      const at = Math.max(0, w + SYNC_LAG - Math.round(mDur * MORPH_W * MORPH_LAND));
      for (const key of landKeys(part)) if (changed.includes(key) && (ownLand[key] === undefined || at < ownLand[key]!)) ownLand[key] = at;
    }
  }
  const startOf = (key: keyof Shape) => ownLand[key] ?? m0 + (onCut ? 0 : Math.round(mDur * offOf(key)));
  const tOf = (key: keyof Shape, f: number) => easeIO(clamp01((f - startOf(key)) / (mDur * MORPH_W)));
  const p = (frame - m0) / mDur;
  const sh = {} as Shape;
  keys.forEach((key) => {
    sh[key] = lerp(from[key], to[key], tOf(key, frame));
  });
  // the outlet's direction as a function of frame (for the flow integral)
  const dirAt = (f: number) => lerp(from.outletDir, to.outletDir, tOf('outletDir', f));
  const L = (k: string) => props.labels?.[k] ?? PIPE_LABELS[k] ?? k;
  const accent = props.accent ?? DEFAULT_ACCENT[state];

  // elements that light in turn on reveal syncs
  const lit = (id: string): number => {
    const i = (props.light ?? []).indexOf(id);
    if (i < 0) return 0;
    const at = sync.targetFrame('reveal', i) ?? m0 + mDur + Math.round((0.5 + 0.7 * i) * fps);
    return interpolate(frame, [at - 2, at + 4], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  };
  const flash = (id: string): number => {
    const i = (props.light ?? []).indexOf(id);
    if (i < 0) return 0;
    const at = sync.targetFrame('reveal', i) ?? m0 + mDur + Math.round((0.5 + 0.7 * i) * fps);
    return interpolate(frame - at, [-2, 2, 20], [0, 1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  };

  // the camera: from_focus (default: where the previous state rested) -> focus (default: this state's rest)
  const focus1 = props.focus ?? STATE_FOCUS[state];
  const focus0 = props.from_focus ?? (props.from_state ? STATE_FOCUS[props.from_state as PipeStateName] : focus1);
  const [fx0, fy0, fz0] = props.from_cam ?? (props.cam && !props.from_focus && !props.from_state ? props.cam : FOCI[focus0]);
  const [fx1, fy1, fz1] = props.cam ?? FOCI[focus1];
  const moving = fx0 !== fx1 || fy0 !== fy1 || fz0 !== fz1;
  // a state change moves the camera with the morph; a named from_focus moves it across the whole scene, unless the
  // scene changes on a word: then the camera has arrived when the change starts (a move, then the change). Was: the
  // drift ran to the last frame, so the S3 box rose into a frame still travelling and sat under the caption on its
  // own word (ep01 u049); MoneyPipe's camera fade would have hidden the subject
  const camEnd = props.from_focus && !build && changed.length > 0 && landAt !== undefined ? Math.min(duration - 1, Math.max(Math.round(0.8 * fps), m0))
    : duration - 1;
  const camT = props.from_focus || !moving ? easeIO(clamp01(frame / Math.max(1, camEnd))) : easeIO(clamp01(p));
  // no scene-local push: chained pipe scenes must meet frame-exact at the cut (the dots and the set keep it alive)
  const push = 1;
  const cx = lerp(fx0, fx1, camT);
  const cy = lerp(fy0, fy1, camT);
  const cz = lerp(fz0, fz1, camT) * push;
  // keep the frame on the drawing (never past its edges at zoom)
  const halfW = 960 / cz;
  const halfH = 470 / cz;
  const ccx = Math.min(1920 - halfW, Math.max(halfW, cx));
  const ccy = Math.min(1080 - halfH, Math.max(halfH - 40, cy));
  // S7 pulls the whole camera back to show three copies
  const cop = sh.copies;
  const camera = `translate(${960} ${470}) scale(${lerp(cz, 1, cop)}) translate(${-lerp(ccx, 960, cop)} ${-lerp(ccy, 470, cop)})`;
  // the parts the camera carries past an edge fade (S7's pull-back shows every copy whole: no fade there)
  const beatCam = useBeatCamera();
  const bcam: BeatCam = {...beatCam, tx: beatCam.tx * (1920 / Math.max(1, width))};
  const shown = (id: string): number => (cop > 0.01 || !PART_BOX[id] ? 1 : partShown(PART_BOX[id], [ccx, ccy, cz], bcam));

  const C = {
    cream: st.secondary,
    dim: alpha(st.secondary, 0.42),
    faint: alpha(st.secondary, 0.16),
    accent: st.accent,
    deep: st.accentDeep,
    base: st.base,
    font: st.label,
    serif: st.serif,
    display: st.display,
  };
  const t0 = useBeatStart();
  const ctx: DrawCtx = {C, frame, fps, sh, L, accent, lit, flash, dirAt, props, t0, dir0: from.outletDir, shown};

  // S7: the main diagram shrinks into the first of three slots; the other two fade in beside it
  const slotX = [330, 960, 1590];
  const sc = 0.34;
  const mainT = `translate(${lerp(0, slotX[0] - 960 * sc, cop)} ${lerp(0, 430 - 470 * sc, cop)}) scale(${lerp(1, sc, cop)})`;
  const copies = props.copies?.length === 3 ? props.copies : ['UNITED', 'DELTA', 'AMERICAN'];
  const counterAt = landAt ?? m0 + mDur;
  const counterT = interpolate(frame, [counterAt - Math.round(0.9 * fps), counterAt], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const counterVal = props.counter !== undefined ? formatNumber(props.counter * (1 - Math.pow(1 - counterT, 2)), 0, '≈ $', 'B', props.counter) : '';

  return (
    <StageBackdrop duration={duration} tone="ink" seed={seedOf('money_pipe')} light={{x: 50, y: 44}} still>
      <svg viewBox="0 0 1920 1080" width={width} height={height} style={{position: 'absolute', inset: 0}}>
        <defs>
          <filter id="mp-glow" x="-50%" y="-50%" width="200%" height="200%">
            <feGaussianBlur stdDeviation="10" />
          </filter>
          <clipPath id="mp-tank">
            <path d={tankPath()} />
          </clipPath>
        </defs>
        <g transform={camera}>
          <g transform={mainT}>
            <Diagram ctx={ctx} main />
          </g>
          {cop > 0.01
            ? [1, 2].map((i) => (
                <g key={i} opacity={clamp01((cop - 0.35) / 0.65)} transform={`translate(${slotX[i] - 960 * sc} ${430 - 470 * sc + 12 * (1 - cop)}) scale(${sc})`}>
                  <Diagram ctx={{...ctx, accent: 'none', lit: () => 0, flash: () => 0, shown: () => 1, L: (k: string) => {
                    const own = copyLabels(copies[i]);
                    return k === 'airline' ? own.airline : k === 'program' ? own.program : L(k);
                  }}} main={false} />
                </g>
              ))
            : null}
          {cop > 0.01
            ? copies.map((name, i) => (
                <g key={`t${i}`} opacity={clamp01((cop - 0.5) / 0.5)}>
                  <text x={slotX[i]} y={300} textAnchor="middle" fontFamily={C.font} fontWeight={700} fontSize={34} letterSpacing="0.2em" fill={C.cream}>
                    {name.toUpperCase()}
                  </text>
                  {props.copy_notes?.[i] ? (
                    <text x={slotX[i]} y={640} textAnchor="middle" fontFamily={C.font} fontWeight={700} fontSize={26} letterSpacing="0.12em" fill={C.dim}>
                      {props.copy_notes[i].toUpperCase()}
                    </text>
                  ) : null}
                </g>
              ))
            : null}
          {cop > 0.01 && props.counter !== undefined ? (
            <g opacity={clamp01((cop - 0.6) / 0.4)} {...slot('counter')} data-accent={accent === 'counter' ? '1' : undefined}>
              <text x={960} y={770} textAnchor="middle" fontFamily={C.display} fontSize={118} fill={accent === 'counter' ? C.accent : C.cream}
                style={{fontVariantNumeric: 'tabular-nums'}}>
                {counterVal}
              </text>
              <text x={960} y={822} textAnchor="middle" fontFamily={C.font} fontWeight={700} fontSize={28} letterSpacing="0.2em" fill={C.dim}>
                {L('counter_label')}
              </text>
            </g>
          ) : null}
        </g>
      </svg>
      {props.note ? (
        // pinned to the frame: the beat camera's push carried the note to 36px from the right edge
        <FramePinned>
          <svg viewBox="0 0 1920 1080" width={width} height={height} style={{position: 'absolute', inset: 0}}>
            <text x={1920 - PIPE_SAFE} y={PIPE_SAFE + 22} textAnchor="end" fontFamily={C.font} fontWeight={700} fontSize={LBL_MIN} letterSpacing="0.2em" fill={C.dim}>
              {props.note.toUpperCase()}
            </text>
          </svg>
        </FramePinned>
      ) : null}
    </StageBackdrop>
  );
};

// ---------------------------------------------------------------- drawing

type DrawCtx = {
  C: {cream: string; dim: string; faint: string; accent: string; deep: string; base: string; font: string; serif: string; display: string};
  frame: number;
  fps: number;
  sh: Shape;
  L: (k: string) => string;
  accent: string;
  lit: (id: string) => number;
  flash: (id: string) => number;
  dirAt: (f: number) => number;
  props: MoneyPipeProps;
  /** the beat's start on the timeline: the flow runs on absolute time so chained scenes meet unbroken */
  t0: number;
  dir0: number;
  /** a part's opacity under the camera (partShown): 0 off the frame or past an edge, 1 whole in the clear frame */
  shown: (id: string) => number;
};

const tankPath = () => {
  const {x, y, w, h} = G.tank;
  const r = 34;
  return `M${x} ${y} L${x + w} ${y} L${x + w} ${y + h - r} Q${x + w} ${y + h} ${x + w - r} ${y + h} L${x + r} ${y + h} Q${x} ${y + h} ${x} ${y + h - r} Z`;
};

/** Ink colour of an element: the accent when it is the subject, bright cream when lit, cream otherwise. */
const inkOf = (c: DrawCtx, id: string, rest = c.C.cream) => (c.accent === id ? c.C.accent : c.lit(id) > 0 ? mix(rest.slice(0, 7), c.C.cream, c.lit(id)) : rest);

/** A pipe: a dim casing, a cream core whose dots flow along it (speed integrated, so a reversal is smooth). */
const Pipe: React.FC<{c: DrawCtx; d: string; w: number; draw: number; dir?: number | ((f: number) => number); id?: string; dashed?: boolean; len: number;
  from?: string; to?: string; o?: number}> = ({c, d, w, draw, dir = 1, id, dashed, len, from, to, o = 1}) => {
  if (draw <= 0.001 || w <= 0.2 || o <= 0.01) return null;
  const col = id && c.accent === id ? c.C.accent : c.C.cream;
  // flow offset = sum of speed over frames (speed in units/frame; 0 at the reversal)
  const speed = 2.2;
  let off = 0;
  if (typeof dir === 'number') off = dir * speed * (c.t0 + c.frame);
  else {
    off = c.dir0 * speed * c.t0;
    for (let f = 0; f < c.frame; f++) off += dir(f) * speed;
  }
  const vis = {strokeDasharray: `${len * draw} ${len * 2}`};
  return (
    <g opacity={o} data-qc="line" data-from={from} data-to={to}>
      <path d={d} fill="none" stroke={alpha(col, 0.18)} strokeWidth={w + 14} strokeLinecap="round" strokeLinejoin="round" style={vis} />
      <path d={d} fill="none" stroke={alpha(col, dashed ? 0.0 : 0.55)} strokeWidth={Math.max(1.5, w * 0.34)} strokeLinecap="round" strokeLinejoin="round" style={vis} />
      {draw > 0.98 ? (
        <path d={d} fill="none" stroke={col} strokeWidth={Math.max(2, w * 0.42)} strokeLinecap="round" strokeDasharray={`2 ${Math.max(14, 40 - w)}`}
          strokeDashoffset={-off} opacity={0.95} />
      ) : null}
    </g>
  );
};

/** A chevron at (x, y) pointing along angle (deg) * sign(dir); flips through zero width on a reversal. */
const Chevron: React.FC<{c: DrawCtx; x: number; y: number; angle: number; dir: number; size?: number; id?: string; o?: number}> = ({c, x, y, angle, dir, size = 20, id, o = 1}) => (
  <g transform={`translate(${x} ${y}) rotate(${angle}) scale(${dir} 1)`} opacity={o}>
    <path d={`M${-size * 0.5} ${-size * 0.7} L${size * 0.5} 0 L${-size * 0.5} ${size * 0.7}`} fill="none"
      stroke={id && c.accent === id ? c.C.accent : c.C.cream} strokeWidth={5} strokeLinecap="round" strokeLinejoin="round" />
  </g>
);

/** The smallest label (1080p units, before the camera's zoom, which is >= 1 on every focus): a phone reads 24px tracked
 *  caps; the 20-22px sub-labels (BUYS MILES, CASH, AWARD SEATS) did not. */
export const LBL_MIN = 24;
/** Title-safe side for the scene's own words (the note), 1080p px. */
export const PIPE_SAFE = 96;

const Lbl: React.FC<{c: DrawCtx; x: number; y: number; t: string; size?: number; anchor?: 'start' | 'middle' | 'end'; col?: string; o?: number}> = ({
  c, x, y, t, size = 26, anchor = 'middle', col, o = 1,
}) => (
  <text x={x} y={y} textAnchor={anchor} fontFamily={c.C.font} fontWeight={700} fontSize={Math.max(LBL_MIN, size)} letterSpacing="0.16em" fill={col ?? c.C.dim} opacity={o}>
    {t.toUpperCase()}
  </text>
);

/** The member card token: a rounded card with a chip and an embossed number. */
const Card: React.FC<{c: DrawCtx; x: number; y: number; s?: number; accent?: boolean; o?: number}> = ({c, x, y, s = 1, accent, o = 1}) => {
  const fill = accent ? c.C.accent : 'none';
  const ink = accent ? c.C.base : c.C.cream;
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`} opacity={o} data-accent={accent ? '1' : undefined}>
      <rect x={-86} y={-54} width={172} height={108} rx={12} fill={fill} stroke={accent ? c.C.accent : c.C.cream} strokeWidth={4} />
      <rect x={-64} y={-26} width={34} height={26} rx={4} fill="none" stroke={ink} strokeWidth={3} />
      <path d="M-64 -13 L-30 -13 M-47 -26 L-47 0" stroke={ink} strokeWidth={2} />
      <path d="M-64 24 L-40 24 M-30 24 L-6 24 M4 24 L28 24 M38 24 L62 24" stroke={ink} strokeWidth={5} strokeLinecap="round" />
      <circle cx={58} cy={-30} r={9} fill="none" stroke={ink} strokeWidth={3} />
    </g>
  );
};

const Diagram: React.FC<{ctx: DrawCtx; main: boolean}> = ({ctx: c, main}) => {
  const {sh, C, frame, fps} = c;
  const b = sh.built;
  const step = (o: number) => clamp01((b - o) / 0.3); // staggered build-in, left to right
  // the cut floor: the nodes and their labels are on the cut frame (dimmed) and come up to full as the build passes
  // them; the pipes drawing on and the flow along them are the build's emphasis (ep01 s23 cut on an empty stage)
  const node = (o: number) => cutFloor(step(o));
  const swipeX = main ? -60 * (1 - easeIO(step(0))) : 0;
  const tank = G.tank;
  const accentCard = c.accent === 'card';
  const divert = sh.divert;
  const ledgerX = 900 * easeIO(sh.ledgerGone);
  const boxInk = mix(C.cream, '#59616c', sh.grey);
  const boxOp = 1 - 0.45 * sh.grey;
  const dialNudge = sh.dial > 0.9 ? 16 * Math.sin((frame / fps) * 1.3) * Math.sin((frame / fps) * 0.37) : 0;
  // the camera fade (partShown): a part carried past an edge goes, and the pipes that lead only to it with it (a pipe
  // that is the subject stays)
  const sv = c.shown;
  const pipeTo = (id: string, part: string) => (c.accent === id ? 1 : sv(part));

  return (
    <g>
      {/* ---- pipes (under the tokens) */}
      <Pipe c={c} id="card" d={`M${G.card.x + 92} ${G.card.y} L${G.note.x - 100} ${G.card.y}`} len={G.note.x - 100 - G.card.x - 92} w={20} draw={step(0.1)}
        from="card" to="partner" o={Math.min(pipeTo('card', 'card'), sv('partner'))} />
      <Pipe c={c} id="partner" d={`M${G.note.x + 100} ${G.note.y} L${G.valve.x} ${G.note.y}`} len={100} w={26 * Math.max(0.05, sh.partnerW)} draw={step(0.25)}
        from="partner" to="reservoir" o={pipeTo('partner', 'partner')} />
      <Pipe c={c} id="partner" d={`M${G.valve.x} ${G.note.y} L${tank.x} ${G.note.y}`} len={140}
        w={26 * Math.max(0.05, sh.partnerW) * (1 - 0.75 * divert)} draw={step(0.3)} from="partner" to="reservoir" o={pipeTo('partner', 'partner')} />
      <Pipe c={c} id="flights" d={`M${G.plane.x} ${G.plane.y + 34} L${G.plane.x} ${tank.y}`} len={50} w={22 * Math.max(0.04, sh.flightsW)} draw={step(0.45)}
        from="flights" to="reservoir" o={pipeTo('flights', 'flights')} />
      <Pipe c={c} id="seal" d={`M${tank.x + tank.w} 330 L${G.seal.x - 70} 330`} len={500} w={24} draw={step(0.55)} from="reservoir" to="seal" o={pipeTo('seal', 'seal')} />
      <Pipe c={c} id="outlet" d={`M${tank.x + tank.w} 470 L${G.seal.x - 70} 470`} len={500} w={22} draw={step(0.6)} dir={c.dirAt} from="reservoir" to="seal"
        o={pipeTo('outlet', 'seal')} />
      {/* the sweep: valve -> box -> ledger */}
      <Pipe c={c} id="valve" d={`M${G.valve.x} ${G.note.y} L${G.valve.x} ${G.box.y + 65} L${G.box.x} ${G.box.y + 65}`} len={420} w={22 * divert} draw={sh.valve}
        from="valve" to="box" o={Math.min(pipeTo('valve', 'valve'), sv('box'))} />
      <Pipe c={c} id="ledger" d={`M${G.box.x + G.box.w} ${G.box.y + 65} L${G.ledger.x + ledgerX} ${G.box.y + 65}`} len={240}
        w={22 * divert * (1 - sh.ledgerGone)} draw={sh.ledger} from="box" to="ledger" o={Math.min(pipeTo('ledger', 'ledger'), sv('box'))} />

      {/* chevrons: the direction of each flow */}
      <Chevron c={c} x={(G.card.x + 92 + G.note.x - 100) / 2} y={G.card.y} angle={0} dir={1} o={step(0.15) * Math.min(pipeTo('card', 'card'), sv('partner'))} id="card" />
      <Chevron c={c} x={tank.x - 22} y={G.note.y} angle={0} dir={1} o={step(0.3) * (sh.partnerW > 0.1 ? 1 : 0) * pipeTo('partner', 'partner')} id="partner" />
      <Chevron c={c} x={1310} y={330} angle={0} dir={1} o={step(0.55) * pipeTo('seal', 'seal')} id="seal" />

      {/* ---- the member card (the swipe) */}
      <g transform={`translate(${swipeX} 0)`} opacity={node(0) * sv('card')} {...(main ? slot('card') : {})} data-part="card">
        <Card c={c} x={G.card.x} y={G.card.y} accent={accentCard} />
        <Lbl c={c} x={G.card.x} y={G.card.y + 98} t={c.L('card')} col={accentCard ? C.accent : C.dim} />
      </g>

      {/* ---- the card partner: a banknote */}
      <g opacity={node(0.15) * sv('partner')} data-part="partner">
        <g data-accent={c.accent === 'partner' ? '1' : undefined}>
          <rect x={G.note.x - 96} y={G.note.y - 52} width={192} height={104} rx={6} fill={alpha(C.base, 0.9)} stroke={inkOf(c, 'partner')} strokeWidth={4} />
          <rect x={G.note.x - 84} y={G.note.y - 40} width={168} height={80} rx={3} fill="none" stroke={inkOf(c, 'partner', C.dim)} strokeWidth={2} />
          <ellipse cx={G.note.x} cy={G.note.y} rx={26} ry={30} fill="none" stroke={inkOf(c, 'partner')} strokeWidth={3} />
          {[-14, -7, 0, 7, 14].map((d) => (
            <path key={d} d={`M${G.note.x - 18} ${G.note.y + d} Q${G.note.x} ${G.note.y + d - 6} ${G.note.x + 18} ${G.note.y + d}`} stroke={inkOf(c, 'partner', C.dim)} strokeWidth={1.5} fill="none" />
          ))}
          {[[-66, -22], [66, -22], [-66, 22], [66, 22]].map(([dx, dy]) => (
            <circle key={`${dx}${dy}`} cx={G.note.x + dx} cy={G.note.y + dy} r={8} fill="none" stroke={inkOf(c, 'partner', C.dim)} strokeWidth={2} />
          ))}
        </g>
        <Lbl c={c} x={G.note.x} y={G.note.y + 96} t={c.L('partner')} size={30} col={c.accent === 'partner' ? C.accent : C.cream} />
        <Lbl c={c} x={G.note.x} y={G.note.y + 130} t={c.L('partner_sub')} size={24} />
      </g>

      {/* price coins on the segments */}
      {/* the coins hide cleanly under the S9 gauge (its card covered a fifth of the 2c coin) */}
      <Coin c={c} x={G.coin2.x} y={G.coin2.y - 58} t="2¢" o={node(0.35) * (1 - 0.6 * divert) * (1 - sh.gauge) * sv('coin2')} id="coin2" />
      <Coin c={c} x={G.coin1.x} y={G.coin1.y} t="1¢" o={node(0.65) * (1 - sh.gauge) * sv('coin1')} id="coin1" />

      {/* ---- flights inlet: a plane glyph */}
      <g opacity={node(0.4) * sv('flights')} data-accent={c.accent === 'flights' ? '1' : undefined} data-part="flights">
        <path transform={`translate(${G.plane.x} ${G.plane.y}) rotate(90) scale(1.3)`}
          d="M0 -26 C4 -26 5 -20 5 -12 L5 -4 L26 8 L26 14 L5 8 L4 20 L11 26 L11 30 L0 27 L-11 30 L-11 26 L-4 20 L-5 8 L-26 14 L-26 8 L-5 -4 L-5 -12 C-5 -20 -4 -26 0 -26 Z"
          fill="none" stroke={inkOf(c, 'flights')} strokeWidth={3} strokeLinejoin="round" />
        {/* the exits' row comes in level with the plane's word: FLIGHTS read into it, half a line up ("MOVE MONEY
            FLIGHTS SHUT DOWN", ep01 u046..u108). The plane is named before the exits arrive; with them it goes
            unnamed, unless it is the accent */}
        <Lbl c={c} x={G.plane.x} y={G.plane.y - 44} t={c.L('flights')} col={c.accent === 'flights' ? C.accent : C.dim}
          o={c.accent === 'flights' ? 1 : 1 - sh.exits} />
      </g>

      {/* ---- the program: a reservoir */}
      <g opacity={node(0.35) * sv('reservoir')} data-accent={c.accent === 'reservoir' ? '1' : undefined} data-part="reservoir">
        <g clipPath="url(#mp-tank)">
          {(() => {
            const top = tank.y + tank.h * (1 - sh.level);
            const wave = 5 * Math.sin((frame / fps) * 2.1);
            const rows = [];
            for (let yy = top + 16; yy < tank.y + tank.h; yy += 13) rows.push(yy);
            const col = c.accent === 'reservoir' ? C.accent : C.cream;
            return (
              <g>
                <path d={`M${tank.x} ${top + wave} Q${tank.x + tank.w / 2} ${top - wave} ${tank.x + tank.w} ${top + wave} L${tank.x + tank.w} ${tank.y + tank.h} L${tank.x} ${tank.y + tank.h} Z`}
                  fill={alpha(col, 0.14)} />
                {rows.map((yy) => (
                  <path key={yy} d={`M${tank.x} ${yy} L${tank.x + tank.w} ${yy}`} stroke={alpha(col, 0.3)} strokeWidth={2} />
                ))}
                <path d={`M${tank.x} ${top + wave} Q${tank.x + tank.w / 2} ${top - wave} ${tank.x + tank.w} ${top + wave}`} stroke={col} strokeWidth={3} fill="none" />
              </g>
            );
          })()}
        </g>
        <path d={tankPath()} fill="none" stroke={inkOf(c, 'reservoir')} strokeWidth={5} />
        <path d={`M${tank.x - 10} ${tank.y} L${tank.x + tank.w + 10} ${tank.y}`} stroke={inkOf(c, 'reservoir')} strokeWidth={7} strokeLinecap="round" />
        <Lbl c={c} x={tank.x + tank.w / 2} y={tank.y + tank.h + 44} t={c.L('program')} size={30} col={c.accent === 'reservoir' ? C.accent : C.cream} />
      </g>

      {/* ---- the airline: an engraved seal */}
      <g opacity={node(0.5) * sv('seal')} data-accent={c.accent === 'seal' ? '1' : undefined} data-part="seal">
        <Seal c={c} />
        {/* S7 heads each copy with its airline: the seal's own 10px name under it said it twice (ep01 u082) */}
        <Lbl c={c} x={G.seal.x} y={G.seal.y + G.seal.r + 46} t={c.L('airline')} size={30} col={c.accent === 'seal' ? C.accent : C.cream}
          o={1 - sh.copies} />
      </g>
      <Lbl c={c} x={1290} y={302} t={c.L('cash')} size={24} o={node(0.6) * pipeTo('seal', 'seal')} />
      {/* the outlet (the planner's `outlet`): its direction chevron and its name, not the pipe */}
      <g data-part="outlet" data-accent={c.accent === 'outlet' ? '1' : undefined}>
        <Chevron c={c} x={1300} y={470} angle={0} dir={c.dirAt(frame)} o={step(0.6) * pipeTo('outlet', 'seal')} id="outlet" size={24} />
        <Lbl c={c} x={tank.x + tank.w + 26} y={520} anchor="start" t={c.L('outlet')} size={24} o={node(0.65) * pipeTo('outlet', 'seal')} col={c.accent === 'outlet' ? C.accent : C.dim} />
      </g>

      {/* ---- the four exits (fears), locked from S5 (the planner's `exits`: all four; exit:i one) */}
      <g data-part="exits">
        {G.exits.map((e, i) => (
          <Exit key={i} c={c} x={e.x} y={e.y} id={`exit:${i}`} t={c.L(`exit:${i}`)} o={sh.exits * sv(`exit:${i}`)} lock={sh.locks}
            wire={`M${e.x} ${e.y + 36} Q${e.x} ${G.tank.y - 4} ${Math.min(G.tank.x + G.tank.w - 20, Math.max(G.tank.x + 20, e.x))} ${G.tank.y - 4}`}
            thread={i === 2 ? sh.thread : 0} />
        ))}
      </g>

      {/* lit elements flash in the accent as they are named (reveal syncs) */}
      {(['box', 'valve', 'ledger', 'gauge', 'dial', 'card'] as const).map((id) => {
        const fl = c.flash(id);
        if (fl <= 0) return null;
        const at = id === 'box' ? [G.box.x + G.box.w / 2, G.box.y + G.box.h / 2, 150] : id === 'valve' ? [G.valve.x, G.valve.y, 70]
          : id === 'ledger' ? [G.ledger.x + G.ledger.w / 2 + ledgerX, G.ledger.y + G.ledger.h / 2, 90] : id === 'gauge' ? [tank.x + tank.w / 2, tank.y + 130, 150]
            : id === 'dial' ? [G.dial.x, G.dial.y, 90] : [G.card.x, G.card.y, 110];
        return <ellipse key={id} cx={at[0]} cy={at[1]} rx={at[2]} ry={at[2] * 0.7} fill={alpha(C.accent, 0.45 * fl)} filter="url(#mp-glow)" />;
      })}
      {/* ---- S3: the offshore box */}
      {sh.box > 0.01 ? (
        <g opacity={sh.box * boxOp * sv('box')} transform={`translate(0 ${30 * (1 - easeIO(sh.box))})`} data-accent={c.accent === 'box' ? '1' : undefined} data-part="box">
          <rect x={G.box.x} y={G.box.y} width={G.box.w} height={G.box.h} rx={8} fill={alpha(C.base, 0.85)}
            stroke={c.accent === 'box' && sh.grey < 0.5 ? C.accent : boxInk} strokeWidth={5} />
          <path d={`M${G.box.x + 10} ${G.box.y + 12} L${G.box.x + G.box.w - 10} ${G.box.y + 12}`} stroke={alpha(boxInk, 0.5)} strokeWidth={2} />
          {/* flag on a short staff */}
          <path d={`M${G.box.x + G.box.w - 30} ${G.box.y} L${G.box.x + G.box.w - 30} ${G.box.y - 54}`} stroke={boxInk} strokeWidth={3} />
          <path d={`M${G.box.x + G.box.w - 30} ${G.box.y - 54} L${G.box.x + G.box.w + 14} ${G.box.y - 46} L${G.box.x + G.box.w - 30} ${G.box.y - 36} Z`}
            fill={alpha(boxInk, 0.35)} stroke={boxInk} strokeWidth={2.5} />
          <Lbl c={c} x={G.box.x + G.box.w / 2} y={G.box.y + G.box.h + 40} t={c.L('box')} size={28} col={c.accent === 'box' && sh.grey < 0.5 ? C.accent : boxInk} />
        </g>
      ) : null}

      {/* the valuables: name tag, data rows, the word PREMIER (in the tank, then lifted into the box). Drawn over the
          box: they sit IN it, on its plate (under the box's fill, "Premier" was a ghost crossed by the plate) */}
      <Valuables c={c} o={node(0.5) * (sh.contents > 0.5 ? sv('box') : sv('reservoir'))} t={easeIO(sh.contents)} grey={sh.grey} />

      {/* ---- S4: the DAILY valve and the ledger */}
      {sh.valve > 0.01 && sv('valve') > 0.01 ? <g opacity={sv('valve')}><Valve c={c} o={sh.valve} grey={sh.grey} /></g> : null}
      {sh.ledger > 0.01 ? (
        <g opacity={sh.ledger * (1 - clamp01(easeIO(sh.ledgerGone) / LEDGER_FADE)) * (sh.ledgerGone > 0.01 ? 1 : sv('ledger'))} transform={`translate(${ledgerX} 0)`} data-accent={c.accent === 'ledger' ? '1' : undefined}>
          <Ledger c={c} />
        </g>
      ) : null}
      {/* the ownership line: the box belongs to the airline (a dotted line that draws on, box -> seal) */}
      {sh.ownership > 0.01 ? (
        <g data-accent={c.accent === 'ownership' ? '1' : undefined}>
          <mask id={`mp-own-${main ? 'm' : 'c'}`} maskUnits="userSpaceOnUse" x={0} y={0} width={1920} height={1080}>
            <path d={OWN_PATH} fill="none" stroke="#fff" strokeWidth={14} pathLength={1000} strokeDasharray={`${1000 * easeIO(sh.ownership)} 2000`} />
          </mask>
          <path d={OWN_PATH} mask={`url(#mp-own-${main ? 'm' : 'c'})`} fill="none" strokeWidth={5} strokeDasharray="2 14" strokeLinecap="round"
            stroke={c.accent === 'ownership' ? C.accent : alpha(C.cream, 0.8 - 0.4 * sh.grey)} />
        </g>
      ) : null}

      {/* ---- S5: the chained door (the tripwire is drawn across the SHUT DOWN exit) */}
      {sh.door > 0.01 ? (
        <g opacity={sh.door * sv('door')} data-accent={c.accent === 'door' ? '1' : undefined} data-part="door">
          <rect x={G.door.x - 28} y={G.door.y - 44} width={56} height={88} rx={4} fill={alpha(C.base, 0.8)} stroke={inkOf(c, 'door')} strokeWidth={4} />
          <circle cx={G.door.x + 14} cy={G.door.y + 4} r={4} fill={inkOf(c, 'door')} />
          <Lbl c={c} x={G.door.x} y={G.door.y + 84} t={c.L('door')} size={24} />
        </g>
      ) : null}
      {/* the chain to the ledger (gone with the ledger). Not in the door's part: drawn at 0 after S8, it still sat in
          the door's box, 900 units right with the ledger, and the door read 53% off the frame (ep01 u089..u108) */}
      {sh.door > 0.01 && sh.ledgerGone < 0.99 ? (
        <g opacity={sh.door * sv('door')}>
          <path d={`M${G.ledger.x + G.ledger.w + 10 + ledgerX} ${G.door.y} L${G.door.x - 34} ${G.door.y}`} stroke={C.cream} strokeWidth={5}
            strokeDasharray="12 8" opacity={1 - sh.ledgerGone} />
        </g>
      ) : null}

      {/* ---- S6: the dial (FULL DISCRETION), never locked */}
      {sh.dial > 0.01 ? (
        <g opacity={sh.dial * sv('dial')} transform={`translate(${G.dial.x} ${G.dial.y}) scale(${0.6 + 0.4 * easeIO(sh.dial)})`} {...(main ? slot('dial') : {})} data-part="dial"
          data-accent={c.accent === 'dial' ? '1' : undefined}>
          <circle r={G.dial.r + 10} fill={C.base} stroke={c.accent === 'dial' ? C.accent : C.cream} strokeWidth={5} />
          {Array.from({length: 13}, (_, i) => -120 + i * 20).map((a) => (
            <path key={a} transform={`rotate(${a})`} d={`M0 ${-G.dial.r + 2} L0 ${-G.dial.r + (a % 60 === 0 ? 18 : 10)}`} stroke={C.cream} strokeWidth={3} />
          ))}
          <g transform={`rotate(${-20 + dialNudge})`}>
            <path d={`M0 10 L0 ${-G.dial.r + 14}`} stroke={c.accent === 'dial' ? C.accent : C.cream} strokeWidth={6} strokeLinecap="round" />
          </g>
          <circle r={8} fill={c.accent === 'dial' ? C.accent : C.cream} />
          <Lbl c={c} x={0} y={G.dial.r + 44} t={c.L('dial')} size={24} col={C.cream} />
          <text x={0} y={G.dial.r + 88} textAnchor="middle" fontFamily={C.serif} fontStyle="italic" fontSize={34}
            fill={c.accent === 'dial' ? C.accent : C.cream}>
            {c.L('dial_sub').toLowerCase()}
          </text>
        </g>
      ) : null}
      {/* the member card, twice: collateral (in the box) and cost (at the dial) */}
      {sh.cards > 0.01 ? (
        <g>
          <Card c={c} x={G.box.x + 72} y={G.box.y + 70} s={0.42 * easeIO(sh.cards)} accent={c.accent === 'card'} o={Math.min(1, sh.cards * 2) * (1 - 0.5 * sh.grey)} />
          <Card c={c} x={G.dial.x - 118} y={G.dial.y} s={0.42 * easeIO(clamp01(sh.cards * 1.4 - 0.4))} accent={c.accent === 'card'} o={clamp01(sh.cards * 2 - 0.5)} />
        </g>
      ) : null}

      {/* ---- S9: what's left: the gauge on the reservoir */}
      {sh.gauge > 0.01 ? (
        <g opacity={sh.gauge * sv('gauge')} data-accent={c.accent === 'gauge' ? '1' : undefined} data-callout="reservoir" data-part="gauge">
          <rect x={tank.x - 44} y={tank.y + 70} width={tank.w + 88} height={118} rx={8} fill={alpha(C.base, 0.92)}
            stroke={c.accent === 'gauge' ? C.accent : C.cream} strokeWidth={4} />
          <Lbl c={c} x={tank.x + tank.w / 2} y={tank.y + 106} t={c.L('gauge')} size={24} col={C.cream} />
          <text x={tank.x + tank.w / 2} y={tank.y + 170} textAnchor="middle" fontFamily={C.display} fontSize={58}
            fill={c.accent === 'gauge' ? C.accent : C.cream}>
            {c.L('gauge_value')}
          </text>
        </g>
      ) : null}

      {/* ---- the breakage row: seven miles, six flow on, one never moves */}
      {c.props.breakage && main ? <Breakage c={c} /> : null}
    </g>
  );
};

const Coin: React.FC<{c: DrawCtx; x: number; y: number; t: string; o: number; id: string}> = ({c, x, y, t, o, id}) =>
  o <= 0.01 ? null : (
    <g opacity={o} data-part={id}>
      <circle cx={x} cy={y} r={30} fill={c.C.base} stroke={c.C.cream} strokeWidth={3} />
      <circle cx={x} cy={y} r={24} fill="none" stroke={c.C.dim} strokeWidth={1.5} strokeDasharray="2 3" />
      <text x={x} y={y + 10} textAnchor="middle" fontFamily={c.C.display} fontSize={28} fill={c.C.cream}>
        {t}
      </text>
    </g>
  );

const Seal: React.FC<{c: DrawCtx}> = ({c}) => {
  const {x, y, r} = G.seal;
  const teeth = 40;
  let d = '';
  for (let i = 0; i <= teeth * 2; i++) {
    const a = (i / (teeth * 2)) * Math.PI * 2;
    const rr = i % 2 === 0 ? r : r - 7;
    d += `${i === 0 ? 'M' : 'L'}${(x + rr * Math.cos(a)).toFixed(1)} ${(y + rr * Math.sin(a)).toFixed(1)} `;
  }
  const ink = inkOf(c, 'seal');
  return (
    <g>
      <path d={`${d}Z`} fill={c.C.base} stroke={ink} strokeWidth={3} />
      <circle cx={x} cy={y} r={r - 18} fill="none" stroke={ink} strokeWidth={3} />
      <circle cx={x} cy={y} r={r - 26} fill="none" stroke={c.C.dim} strokeWidth={1.5} />
      <path d={`M${x} ${y - 30} L${x + 9} ${y - 9} L${x + 31} ${y - 9} L${x + 13} ${y + 5} L${x + 20} ${y + 27} L${x} ${y + 14} L${x - 20} ${y + 27} L${x - 13} ${y + 5} L${x - 31} ${y - 9} L${x - 9} ${y - 9} Z`}
        fill="none" stroke={ink} strokeWidth={3} strokeLinejoin="round" />
    </g>
  );
};

const Valuables: React.FC<{c: DrawCtx; o: number; t: number; grey: number}> = ({c, o, t, grey}) => {
  if (o <= 0.01) return null;
  // in the tank (upper part) -> in the box (left half), lifting over in an arc
  const x0 = G.tank.x + G.tank.w / 2;
  const y0 = G.tank.y + 66;
  const x1 = G.box.x + 190;
  const y1 = G.box.y + 66;
  const x = lerp(x0, x1, t);
  const y = lerp(y0, y1, t) - 70 * Math.sin(Math.PI * t);
  const ink = mix(c.C.cream, '#59616c', grey);
  return (
    <g opacity={o * (1 - 0.4 * grey)} transform={`translate(${x} ${y}) scale(${lerp(1, 0.85, t)})`}>
      {/* on a plate, centred, inside the tank's walls: the tank's ruled fill ran through "Premier", and the word
          hung past the tank's right wall (ep01 u034..u049) */}
      <rect x={-100} y={-38} width={200} height={84} rx={8} fill={c.C.base} />
      <g transform="translate(-14 0)">
        <rect x={-78} y={-30} width={56} height={40} rx={4} fill="none" stroke={ink} strokeWidth={3} />
        <path d="M-70 -18 L-30 -18 M-70 -8 L-40 -8 M-70 2 L-46 2" stroke={ink} strokeWidth={2} />
        <path d="M-10 -26 L60 -26 M-10 -14 L60 -14 M-10 -2 L44 -2" stroke={ink} strokeWidth={3} strokeLinecap="round" />
        <text x={-8} y={36} fontFamily={c.C.serif} fontStyle="italic" fontSize={30} fill={ink}>
          Premier
        </text>
      </g>
    </g>
  );
};

const Exit: React.FC<{c: DrawCtx; x: number; y: number; id: string; t: string; o: number; lock: number; wire: string; thread: number}> = ({
  c, x, y, id, t, o, lock, wire, thread,
}) => {
  if (o <= 0.01) return null;
  const lit = c.lit(id);
  const fl = c.flash(id);
  const ink = c.accent === id ? c.C.accent : mix(mix(c.C.cream, c.C.base, 0.45), c.C.cream, lit);
  const tA = c.accent === 'thread';
  return (
    <g opacity={o} data-accent={c.accent === id ? '1' : undefined}>
      <path d={wire} fill="none" stroke={alpha(c.C.cream, 0.35)} strokeWidth={3} strokeDasharray="2 9" strokeLinecap="round" />
      {fl > 0 ? <circle cx={x} cy={y} r={46} fill={alpha(c.C.accent, 0.55 * fl)} filter="url(#mp-glow)" /> : null}
      <g data-part={id}>
        <Lbl c={c} x={x} y={y - 50} t={t} size={25} col={fl > 0.2 ? c.C.accent : ink} />
        <rect x={x - 22} y={y - 34} width={44} height={68} rx={3} fill={alpha(c.C.base, 0.85)} stroke={fl > 0.2 ? c.C.accent : ink} strokeWidth={4} />
        <circle cx={x + 10} cy={y + 2} r={3.5} fill={ink} />
        {lock > 0.01 ? (
          <g opacity={lock} transform={`translate(${x} ${y + 4}) scale(${0.6 + 0.4 * lock})`}>
            <path d="M-9 -6 L-9 -14 A9 9 0 0 1 9 -14 L9 -6" fill="none" stroke={c.C.cream} strokeWidth={3.5} />
            <rect x={-13} y={-7} width={26} height={21} rx={3} fill={c.C.cream} />
          </g>
        ) : null}
      </g>
      {thread > 0.01 ? (
        <g data-accent={tA ? '1' : undefined}>
          {/* the tripwire: a thread stretched across the doorway, posts either side */}
          <path d={`M${x - 40} ${y + 10} L${x - 40 + 80 * thread} ${y + 10}`} stroke={tA ? c.C.accent : c.C.cream} strokeWidth={5} strokeLinecap="round" />
          <circle cx={x - 40} cy={y + 10} r={5} fill={tA ? c.C.accent : c.C.cream} />
          <circle cx={x + 40} cy={y + 10} r={5} fill={tA ? c.C.accent : c.C.cream} opacity={thread} />
          {/* x + 62: clear of the post's dot (x + 40) by 0.6 em */}
          <Lbl c={c} x={x + 62} y={y + 18} t={c.L('thread')} size={24} anchor="start" col={tA ? c.C.accent : c.C.cream} o={thread} />
        </g>
      ) : null}
    </g>
  );
};

const Valve: React.FC<{c: DrawCtx; o: number; grey: number}> = ({c, o, grey}) => {
  const {x, y} = G.valve;
  const isA = c.accent === 'valve' && grey < 0.5;
  const ink = isA ? c.C.accent : mix(c.C.cream, '#59616c', grey);
  const stamp = clamp01(o * 1.6 - 0.4);
  return (
    <g opacity={Math.min(1, o * 2)} data-accent={isA ? '1' : undefined}>
      <g data-part="valve">
        <circle cx={x} cy={y} r={30} fill={c.C.base} stroke={ink} strokeWidth={5} />
        <path d={`M${x - 20} ${y} L${x + 20} ${y} M${x} ${y - 20} L${x} ${y + 20}`} stroke={ink} strokeWidth={4} transform={`rotate(${45 * o} ${x} ${y})`} />
      </g>
      {/* the stamp: lands with a small overshoot */}
      <g transform={`translate(${x - 24} ${y - 70}) scale(${stamp < 1 ? 1.6 - 0.6 * stamp : 1}) rotate(-6)`} opacity={stamp} data-callout="valve">
        <rect x={-62} y={-24} width={124} height={46} rx={4} fill="none" stroke={ink} strokeWidth={4} />
        <text x={0} y={11} textAnchor="middle" fontFamily={c.C.display} fontSize={30} letterSpacing="0.08em" fill={ink}>
          {c.L('valve').toUpperCase()}
        </text>
      </g>
    </g>
  );
};

const Ledger: React.FC<{c: DrawCtx}> = ({c}) => {
  const {x, y, w, h} = G.ledger;
  const ink = inkOf(c, 'ledger');
  return (
    <g data-part="ledger">
      <rect x={x} y={y} width={w} height={h} rx={5} fill={c.C.base} stroke={ink} strokeWidth={4} />
      <path d={`M${x + w / 2} ${y + 4} L${x + w / 2} ${y + h - 4}`} stroke={ink} strokeWidth={3} />
      {[0, 1, 2, 3, 4].map((i) => (
        <path key={i} d={`M${x + 12} ${y + 22 + i * 16} L${x + w / 2 - 10} ${y + 22 + i * 16} M${x + w / 2 + 10} ${y + 22 + i * 16} L${x + w - 12} ${y + 22 + i * 16}`}
          stroke={alpha(ink, 0.6)} strokeWidth={2} />
      ))}
      <Lbl c={c} x={x + w / 2} y={y + h + 40} t={c.L('lenders')} size={26} col={c.accent === 'ledger' ? c.C.accent : c.C.cream} />
    </g>
  );
};

const Breakage: React.FC<{c: DrawCtx}> = ({c}) => {
  // seven mile tokens under the machine; six slide into the outlet one after another, the fourth never moves
  const {frame, fps} = c;
  const y = 650;
  return (
    <g>
      {Array.from({length: 7}, (_, i) => {
        const stay = i === 3;
        const start = Math.round((0.6 + i * 0.35) * fps);
        const t = stay ? 0 : easeIO(clamp01((frame - start) / Math.round(0.9 * fps)));
        const x = 700 + i * 90;
        const tx = lerp(x, 1320, t);
        const ty = lerp(y, 470, t);
        const o = stay ? interpolate(frame, [start, start + fps], [1, 0.38], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}) : 1 - clamp01((t - 0.8) / 0.2);
        return (
          <g key={i} opacity={o}>
            <circle cx={tx} cy={ty} r={34} fill={c.C.base} stroke={c.C.cream} strokeWidth={3} />
            <text x={tx} y={ty + 8} textAnchor="middle" fontFamily={c.C.font} fontWeight={700} fontSize={LBL_MIN} fill={c.C.cream}>
              1 MI
            </text>
          </g>
        );
      })}
    </g>
  );
};
