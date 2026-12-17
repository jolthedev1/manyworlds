// v2.6 motion continuity: plan-level motion state (house micro-motion, continuous-camera worlds) and the
// per-scene contexts the kit reads (am I drawn inside a world? is one of my slots the landing point of a carry?).
import React, {createContext, useContext} from 'react';
import {RenderBeat, RenderPlan} from '../types';
import {WorldMember, resolveWorlds} from './world';

export type ResolvedMotion = {micro: boolean; carryFrames: number};

type MotionCtx = {motion: ResolvedMotion | null; worlds: Map<string, WorldMember>};

const Ctx = createContext<MotionCtx>({motion: null, worlds: new Map()});

export const resolveMotion = (plan: RenderPlan): ResolvedMotion | null => {
  if (!plan.motion) return null;
  const cf = Number(plan.motion.carry_frames);
  return {micro: plan.motion.micro ?? true, carryFrames: Number.isFinite(cf) ? Math.max(6, Math.min(45, cf)) : 20};
};

export const MotionProvider: React.FC<{plan: RenderPlan; beats: RenderBeat[]; children: React.ReactNode}> = ({plan, beats, children}) => {
  const value: MotionCtx = {motion: resolveMotion(plan), worlds: resolveWorlds(plan, beats)};
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
};

export const useMotion = () => useContext(Ctx);

/** House micro-motion is on (plan.motion present with micro). */
export const useMicro = (): boolean => Boolean(useContext(Ctx).motion?.micro);

// ---------------------------------------------------------------- world scene

/** True inside a scene drawn in a continuous-camera world: the world draws the ground, the scene its objects. */
const WorldCtx = createContext<boolean>(false);
export const WorldSceneProvider: React.FC<{children: React.ReactNode}> = ({children}) => (
  <WorldCtx.Provider value>{children}</WorldCtx.Provider>
);
export const useInWorld = () => useContext(WorldCtx);

// ---------------------------------------------------------------- carry roles

/** The carry landing in this scene: its target slot and the frame (scene-local) it lands on. */
type CarryRole = {target: string; arrival: number} | null;
const RoleCtx = createContext<CarryRole>(null);
export const CarryRoleProvider: React.FC<{role: CarryRole; children: React.ReactNode}> = ({role, children}) => (
  <RoleCtx.Provider value={role}>{children}</RoleCtx.Provider>
);

/**
 * The frame a carried element lands on `slot` in this scene, or undefined. A slot that is carried in arrives
 * already said (the number has flown in from the previous scene): components show it at full strength from
 * the landing instead of running their own entrance (no faint wait, no count-up, no pop).
 */
export const useCarryArrival = (slot: string): number | undefined => {
  const role = useContext(RoleCtx);
  return role && role.target === slot ? role.arrival : undefined;
};

/** data-carry attribute for a carryable element (the flight finds slots by it); several names, space-separated. */
export const slot = (...names: Array<string | false | null | undefined>) => ({'data-carry': names.filter(Boolean).join(' ')});

/** The landing frame when this scene's carry target is any of `names`. */
export const useCarryArrivalAny = (...names: string[]): number | undefined => {
  const role = useContext(RoleCtx);
  return role && names.includes(role.target) ? role.arrival : undefined;
};

/** The slot a carry lands on in this scene (undefined when nothing is carried in). */
export const useCarryTarget = (): string | undefined => useContext(RoleCtx)?.target;

// ---------------------------------------------------------------- arriving composed (v2.7)

/**
 * A scene that arrives through a camera move, a whip, a slide, an iris or a carry is seen while the
 * transition runs: it must arrive already composed, not build itself up on screen after the camera has
 * landed. The incoming scene gets the transition's length `n` here; every unsynced entrance scheduled to
 * start during the transition or the ~0.8 s after it (delay < n + ARRIVAL_SETTLE: the default build and its
 * stagger) is moved before the scene appears, so the scene is complete when the camera lands. Entrances synced
 * to words (a figure landing on its word, a reveal on a name, a highlighter sweep) never pass through here.
 */
const ArrivalCtx = createContext<number>(0);
export const ArrivalProvider: React.FC<{frames: number; children: React.ReactNode}> = ({frames, children}) => (
  <ArrivalCtx.Provider value={Math.max(0, frames)}>{children}</ArrivalCtx.Provider>
);
/** Frames of the transition this scene arrives through (0 = a plain cut: entrances play as designed). */
export const useArrival = (): number => useContext(ArrivalCtx);
/** An entrance's start frame after arrival: entrances that would run during the transition move before it. */
export const ARRIVAL_SETTLE = 24;
export const arrive = (delay: number, arrival: number): number =>
  arrival > 0 && delay < arrival + ARRIVAL_SETTLE ? delay - arrival - ARRIVAL_SETTLE : delay;

// v2.7: the beat's start on the composition timeline, for effects that must run on absolute time (a flow that
// continues unbroken across two chained scenes of one diagram)
const BeatStartCtx = createContext<number>(0);
export const BeatStartProvider: React.FC<{start: number; children: React.ReactNode}> = ({start, children}) => (
  <BeatStartCtx.Provider value={start}>{children}</BeatStartCtx.Provider>);
export const useBeatStart = (): number => useContext(BeatStartCtx);
