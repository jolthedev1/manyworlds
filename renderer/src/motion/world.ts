// v2.6 continuous camera: consecutive Stage scenes laid out side by side on ONE set (a "world") and filmed by
// one camera that drifts slowly through each scene and pans to the next. Pure functions (no React), so the
// camera path can be sampled for velocity (motion blur) and unit-tested by reading.
import {Easing} from 'remotion';
import {RenderBeat, RenderPlan} from '../types';

export type Vec = {x: number; y: number};

export type WorldGroup = {
  id: string;
  beats: RenderBeat[];
  /** world position of each scene's frame (px) */
  P: Vec[];
  dir: Vec;
  /** camera drift during a scene, px per frame */
  drift: number;
  /** pan[k]: frames of the pan into scene k (pan[0] = 0) */
  pan: number[];
  width: number;
  height: number;
  seed: number;
};

export type WorldMember = {group: WorldGroup; index: number};

const DIRS: Record<string, Vec> = {right: {x: 1, y: 0}, left: {x: -1, y: 0}, down: {x: 0, y: 1}, up: {x: 0, y: -1}};

/** Pan length between two scenes of one world. Was 22 frames on a slow-start ease: the camera had covered under a
 *  fifth of the way after 7 frames, so the previous print sat on screen, motion-blurred, at the start of the next
 *  line and read as the same photo twice in a row (salad_back u005+u006, u009+u010, u037+u038). A pan is now a
 *  short, front-loaded move: the old scene is mostly out of frame by the cut's third frame. */
export const DEFAULT_PAN_FRAMES = 14;
/** The longest pan a plan can ask for: a plan's pan_frames (or a carry's frames) above it is shortened. */
export const MAX_PAN_FRAMES = 16;
export const DEFAULT_DRIFT = 12; // px/s at 1080p

/** A beat that can live in a world: a full-screen graphic (no footage, no backdrop media under it). */
export const worldable = (b: RenderBeat | undefined): boolean =>
  Boolean(b && b.kind === 'graphic' && b.graphic?.component && !b.backdrop?.src);

const contiguous = (a: RenderBeat, b: RenderBeat) => a.start_frame + a.duration_frames === b.start_frame;

const seedOf = (s: string): number => {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619);
  return (h >>> 0) % 9973;
};

const clampInt = (v: unknown, lo: number, hi: number, d: number) => {
  if (v === null || v === undefined || v === '') return d;
  const n = Math.round(Number(v));
  return Number.isFinite(n) ? Math.max(lo, Math.min(hi, n)) : d;
};

/**
 * Worlds from the plan: every `plan.sequences` entry whose beats are consecutive, contiguous and worldable,
 * plus implicit chains joined by `transition_in: "push"` between contiguous worldable beats. Anything odd is
 * skipped (those beats keep plain cuts), never an error at render time.
 */
export const resolveWorlds = (plan: RenderPlan, sorted: RenderBeat[]): Map<string, WorldMember> => {
  const out = new Map<string, WorldMember>();
  const width = plan.width || 1920;
  const height = plan.height || 1080;
  const u = Math.min(width / 1920, height / 1080);
  const fps = plan.fps || 30;
  const index = new Map(sorted.map((b, i) => [b.id, i]));
  const add = (id: string, members: RenderBeat[], direction: string, driftPxS: number, panFrames: number) => {
    const dir = DIRS[direction] ?? DIRS.right;
    const step = dir.x !== 0 ? width : height;
    const group: WorldGroup = {
      id,
      beats: members,
      P: members.map((_, k) => ({x: dir.x * step * k, y: dir.y * step * k})),
      dir,
      drift: (driftPxS * u) / fps,
      pan: members.map((b, k) => (k === 0 ? 0 : Math.min(b.duration_frames - 1, clampInt(b.transition_frames ?? b.carry?.frames, 8, MAX_PAN_FRAMES, panFrames)))),
      width,
      height,
      seed: seedOf(id),
    };
    members.forEach((b, k) => out.set(b.id, {group, index: k}));
  };
  for (const s of plan.sequences ?? []) {
    const ids = (s?.beats ?? []).filter((x) => index.has(x));
    if (ids.length < 2 || ids.length !== (s.beats ?? []).length) continue;
    const ix = ids.map((x) => index.get(x) as number);
    const members = ix.map((i) => sorted[i]);
    const ok =
      ix.every((v, k) => k === 0 || v === ix[k - 1] + 1) &&
      members.every((b) => worldable(b) && !out.has(b.id)) &&
      members.every((b, k) => k === 0 || contiguous(members[k - 1], b));
    if (!ok) continue;
    add(s.id, members, s.direction ?? 'right', Number.isFinite(Number(s.drift)) ? Number(s.drift) : DEFAULT_DRIFT,
      clampInt(s.pan_frames, 8, MAX_PAN_FRAMES, DEFAULT_PAN_FRAMES));
  }
  // implicit: a run of push transitions
  let run: RenderBeat[] = [];
  const flush = () => {
    if (run.length >= 2) add(`push-${run[0].id}`, run, 'right', DEFAULT_DRIFT, DEFAULT_PAN_FRAMES);
    run = [];
  };
  sorted.forEach((b, i) => {
    const prev = sorted[i - 1];
    const joins = b.transition_in === 'push' && prev && contiguous(prev, b) && worldable(prev) && worldable(b) &&
      !out.has(b.id) && !out.has(prev.id);
    if (joins) {
      if (!run.length) run = [prev];
      run.push(b);
    } else flush();
  });
  flush();
  return out;
};

/** The pan's ease: front-loaded (the move starts on the cut, as a deliberate push off the old scene, motion-blurred),
 *  then a long settle onto the new one with zero velocity relative to the drift. Was bezier(0.6, 0, 0.16, 1): a slow
 *  start that held the old scene on screen into the next line. e(2/14) = 0.45, e(4/14) = 0.74. */
export const PAN_EASE = Easing.bezier(0.2, 0.6, 0.2, 1);

/**
 * Camera position (world px, the top-left of the view) at global frame g. During scene k the camera drifts
 * along the world's direction, centred on the scene's hold; across the cut into scene k it moves from scene
 * k-1's drifting path to scene k's on PAN_EASE: position is continuous; the move starts with speed on the cut.
 */
export const camAt = (w: WorldGroup, g: number): Vec => {
  const hold = (k: number, at: number): Vec => {
    const b = w.beats[k];
    const mid = b.start_frame + (w.pan[k] + b.duration_frames) / 2;
    const d = w.drift * (at - mid);
    return {x: w.P[k].x + w.dir.x * d, y: w.P[k].y + w.dir.y * d};
  };
  let k = 0;
  for (let i = 0; i < w.beats.length; i++) if (g >= w.beats[i].start_frame) k = i;
  const s = w.beats[k].start_frame;
  if (k > 0 && g < s + w.pan[k]) {
    const e = PAN_EASE(Math.max(0, Math.min(1, (g - s) / w.pan[k])));
    const a = hold(k - 1, g);
    const b = hold(k, g);
    return {x: a.x + (b.x - a.x) * e, y: a.y + (b.y - a.y) * e};
  }
  return hold(k, g);
};

/** Camera velocity in px per frame (for motion blur). */
export const camVel = (w: WorldGroup, g: number): Vec => {
  const a = camAt(w, g - 0.5);
  const b = camAt(w, g + 0.5);
  return {x: b.x - a.x, y: b.y - a.y};
};
