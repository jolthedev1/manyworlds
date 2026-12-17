// v2.7 iris origin: the accent disc of an iris opens from the outgoing scene's accent element (an accent pill, a
// highlighted phrase, a hero figure) instead of the frame centre, so a chapter turn grows out of the thing the
// viewer was just looking at. Measured in the DOM each frame (like the carry flight) and written straight into
// the disc's and the incoming scene's clip paths.
import React, {useLayoutEffect} from 'react';
import {Easing} from 'remotion';

/** Selectors tried in order on the outgoing scene: the first visible match is the origin. */
export const IRIS_ORIGIN_SELECTORS = ['[data-accent]', '[data-carry~="highlight"]', '[data-carry~="figure"]'];

export type Pt = {x: number; y: number};

/** Iris geometry for an origin: the radius that covers the frame from it, and the two eased radii at t. */
export const irisRadii = (o: Pt, width: number, height: number, t: number) => {
  const R = Math.hypot(Math.max(o.x, width - o.x), Math.max(o.y, height - o.y)) * 1.02;
  const r1 = R * Easing.bezier(0.55, 0, 0.3, 1)(Math.min(1, t / 0.72));
  const r2 = R * Easing.bezier(0.5, 0, 0.25, 1)(Math.max(0, (t - 0.2) / 0.8));
  return {R, r1, r2};
};

/** Centre of the first matching element inside `root`, in composition pixels; null when none is visible. */
export const irisOriginOf = (root: HTMLElement | null, width: number): Pt | null => {
  if (!root) return null;
  const rr = root.getBoundingClientRect();
  if (!rr.width) return null;
  const k = width / rr.width; // the preview may scale the composition
  for (const sel of IRIS_ORIGIN_SELECTORS) {
    for (const el of Array.from(root.querySelectorAll<HTMLElement>(sel))) {
      const b = el.getBoundingClientRect();
      if (b.width < 2 || b.height < 2) continue;
      const cs = getComputedStyle(el);
      if (cs.visibility === 'hidden' || Number(cs.opacity) < 0.2) continue;
      return {x: (b.left - rr.left + b.width / 2) * k, y: (b.top - rr.top + b.height / 2) * k};
    }
  }
  return null;
};

export const IrisOrigin: React.FC<{
  t: number;
  outRef: React.RefObject<HTMLDivElement | null>;
  inRef: React.RefObject<HTMLDivElement | null>;
  width: number;
  height: number;
}> = ({t, outRef, inRef, width, height}) => {
  useLayoutEffect(() => {
    const out = outRef.current;
    const o = irisOriginOf(out, width);
    if (!o || !out) return;
    const {r1, r2} = irisRadii(o, width, height, t);
    const disc = out.parentElement?.querySelector<HTMLElement>('[data-iris-disc]');
    if (disc) {
      disc.style.clipPath = `circle(${r1}px at ${o.x}px ${o.y}px)`;
      const inner = disc.firstElementChild as HTMLElement | null;
      if (inner) inner.style.background = `radial-gradient(circle ${r1}px at ${o.x}px ${o.y}px, rgba(0,0,0,0) 80%, rgba(0,0,0,0.25) 100%)`;
    }
    if (inRef.current) inRef.current.style.clipPath = `circle(${r2}px at ${o.x}px ${o.y}px)`;
  });
  return null;
};
