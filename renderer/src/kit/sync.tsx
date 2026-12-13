import React, {createContext, useContext} from 'react';
import {interpolate, useCurrentFrame} from 'remotion';
import {RenderSync, SyncEvent} from '../types';

/**
 * Per-beat context: v1.1 sync events and compositing mode.
 *
 * `sync` frames are relative to the component's own time (the beat start for beat graphics;
 * shifted by the overlay's start_frame for graphic_overlays), so a component compares them
 * directly with useCurrentFrame().
 * `transparent` is true when the component is composited over footage (a beat backdrop or a
 * graphic overlay): it must not paint an opaque background.
 */
type BeatCtx = {sync: RenderSync[]; transparent: boolean};

const Ctx = createContext<BeatCtx>({sync: [], transparent: false});

export const BeatContextProvider: React.FC<{
  sync?: RenderSync[] | null;
  offset?: number;
  transparent?: boolean;
  children: React.ReactNode;
}> = ({sync, offset = 0, transparent = false, children}) => {
  const shifted = (Array.isArray(sync) ? sync : [])
    .filter((s) => s && Number.isFinite(Number(s.frame)))
    .map((s) => ({...s, frame: Number(s.frame) - offset}))
    .sort((a, b) => a.frame - b.frame);
  return <Ctx.Provider value={{sync: shifted, transparent}}>{children}</Ctx.Provider>;
};

export const useTransparent = () => useContext(Ctx).transparent;

const matches = (s: RenderSync, target?: string | number) =>
  target === undefined ||
  s.target === undefined ||
  s.target === null ||
  s.target === '' ||
  String(s.target) === String(target);

/**
 * Read sync events.
 *  - frameOf(event, target?): the first matching frame (a targeted event wins over an
 *    untargeted one), or undefined.
 *  - all(event): every event of that kind.
 *  - hit(): 0..1 pulse that peaks on each `hit` frame and decays over ~8 frames.
 */
export const useSync = () => {
  const {sync} = useContext(Ctx);
  const frame = useCurrentFrame();
  const all = (event: SyncEvent) => sync.filter((s) => s.event === event);
  const frameOf = (event: SyncEvent, target?: string | number): number | undefined => {
    const list = all(event);
    if (target !== undefined) {
      const exact = list.find((s) => s.target !== undefined && s.target !== null && String(s.target) === String(target));
      if (exact) return exact.frame;
    }
    return list.find((s) => matches(s, target) && (s.target === undefined || s.target === null || s.target === ''))?.frame;
  };
  /** Frame of an event whose target is exactly `target` (no untargeted fallback). */
  const targetFrame = (event: SyncEvent, target: string | number): number | undefined =>
    all(event).find((s) => s.target !== undefined && s.target !== null && String(s.target) === String(target))?.frame;
  const hit = (target?: string | number): number => {
    let v = 0;
    for (const s of all('hit')) {
      if (target !== undefined && !matches(s, target)) continue;
      const d = frame - s.frame;
      if (d < -2 || d > 12) continue;
      v = Math.max(
        v,
        interpolate(d, [-2, 0, 12], [0, 1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}),
      );
    }
    return v;
  };
  return {events: sync, all, frameOf, targetFrame, hit};
};

/**
 * Count-up window. Without a `land` frame: [defaultStart, defaultStart + defaultDur].
 * With one, the count ENDS exactly on `land` and keeps its default length (it starts at
 * land - defaultDur; if that is before frame 0 it starts at 0 and runs faster).
 */
export const countWindow = (
  defaultStart: number,
  defaultDur: number,
  land?: number,
): [number, number] => {
  if (land === undefined || !Number.isFinite(land)) return [defaultStart, defaultStart + defaultDur];
  const end = Math.max(1, land);
  return [Math.max(0, end - defaultDur), end];
};

/**
 * Count-up easing. The default quartic ease-out reads as "landed" well before the end;
 * when the count is pinned to a spoken word (`land` sync) a quadratic ease-out is used so
 * the last digit settles within ~3 frames of the land frame.
 */
export const countEase = (synced: boolean) => (t: number) => 1 - Math.pow(1 - t, synced ? 2 : 4);

/**
 * Per-item reveal frames: `reveal` syncs (target = item index) override the defaults;
 * unsynced items are pulled earlier / pushed later so the order stays monotonic.
 */
export const revealFrames = (defaults: number[], synced: Array<number | undefined>): number[] => {
  const out = defaults.map((d, i) => synced[i] ?? d);
  for (let i = out.length - 2; i >= 0; i--) if (synced[i] === undefined) out[i] = Math.min(out[i], out[i + 1]);
  for (let i = 1; i < out.length; i++) out[i] = Math.max(out[i], out[i - 1]);
  return out;
};
