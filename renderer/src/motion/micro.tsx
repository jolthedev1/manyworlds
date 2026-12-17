// v2.6 house micro-motion: small, calm movements so nothing on screen is dead still for more than ~2 s. No
// wobble, no bounce: a band of light that passes across an accent highlight every few seconds, a slow creep
// toward the camera (Stage.tsx), a wandering key light (Stage.tsx, WorldBackdrop.tsx).
import React from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';

/**
 * A soft band of light sweeping across its (relatively positioned, overflow-hidden) parent every `period`
 * seconds, taking ~30% of the period to cross. Put it inside accent highlights once they have landed.
 */
export const Sheen: React.FC<{period?: number; strength?: number; offset?: number}> = ({period = 4.2, strength = 0.22, offset = 0.6}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const s = frame / fps + offset;
  const ph = (((s % period) + period) % period) / period;
  const travel = 0.3;
  if (ph >= travel) return null;
  const x = ph / travel;
  const e = 0.5 - 0.5 * Math.cos(Math.PI * x);
  const pos = -25 + e * 150;
  const a = strength * Math.sin(Math.PI * x);
  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        pointerEvents: 'none',
        mixBlendMode: 'screen',
        background: `linear-gradient(105deg, rgba(255,255,255,0) ${pos - 14}%, rgba(255,240,220,${a.toFixed(3)}) ${pos}%, rgba(255,255,255,0) ${pos + 14}%)`,
      }}
    />
  );
};

/** The same passing band as a CSS background layer (for inline highlights, where a child div cannot sit), or null. */
export const sheenLayer = (frame: number, fps: number, {period = 4.2, strength = 0.26, offset = 0.6} = {}): string | null => {
  const s = frame / fps + offset;
  const ph = (((s % period) + period) % period) / period;
  const travel = 0.3;
  if (ph >= travel) return null;
  const x = ph / travel;
  const e = 0.5 - 0.5 * Math.cos(Math.PI * x);
  const pos = -25 + e * 150;
  const a = strength * Math.sin(Math.PI * x);
  return `linear-gradient(105deg, rgba(255,255,255,0) ${pos - 14}%, rgba(255,240,220,${a.toFixed(3)}) ${pos}%, rgba(255,255,255,0) ${pos + 14}%)`;
};
