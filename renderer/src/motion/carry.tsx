// v2.6 shared-element carry: an element of the outgoing scene (its `source` slot) flies and morphs into an
// element of the incoming scene (its `target` slot) across the cut, so the eye follows one thing from scene to
// scene (a hero figure becomes its bar's value; a roster portrait becomes the portrait frame; a quote's
// highlight lifts off the page and opens into the hero field).
//
// How: both scenes are mounted during the flight. Every frame, the flight finds the slots by their
// `data-carry` attribute, measures them where they are on screen right now (so a slot riding a camera pan or
// an entrance is followed exactly), hides the originals, and draws clones of both on its own layer along one
// path: the source clone fades out early, the target clone fades in late, both scaled uniformly into the same
// moving box (a "magic move" morph). With reveal "expand" the incoming scene is clipped to a box that grows
// from the source element to the full frame, so the next scene opens out of the carried element.
// Clones of pictures wait for their decode (delayRender), so no frame is captured half-drawn.
import React, {useLayoutEffect, useRef} from 'react';
import {AbsoluteFill, Easing, continueRender, delayRender} from 'remotion';
import {RenderBeat, RenderCarry} from '../types';

type Box = {x: number; y: number; w: number; h: number};

/** What a beat shows as its figure (a hero number's value with its prefix, suffix and unit; or its text), for
 *  carryCuts. */
const figureKey = (b: RenderBeat | undefined): string => {
  const p = ((b?.graphic as {props?: Record<string, unknown>} | undefined)?.props ?? {}) as Record<string, unknown>;
  return JSON.stringify(['prefix', 'value', 'suffix', 'unit', 'decimals', 'text'].map((k) => p[k] ?? null));
};

/** A figure carried into a DIFFERENT figure (another value or unit) is cut, never cross-dissolved: the two numbers
 *  on top of each other read as neither (ep02 u046 "$356,000" into "38,000,000", u066 "3" into "19%": six frames
 *  of two half-opaque numbers in one place). The same figure still carries (it reads as one thing moving).
 *  Exported for the test. */
export const carryCuts = (prev: RenderBeat | undefined, beat: RenderBeat): boolean => {
  const c = beat.carry;
  if (!c || !prev) return false;
  const figure = /^figure\b/.test(c.source) || /^figure\b/.test(c.target);
  return figure && figureKey(prev) !== figureKey(beat);
};

export const FLIGHT_EASE = Easing.bezier(0.55, 0, 0.2, 1);
export const EXPAND_EASE = Easing.bezier(0.6, 0, 0.25, 1);

const INHERITED = ['color', 'font-family', 'font-size', 'font-weight', 'font-style', 'letter-spacing', 'line-height',
  'text-transform', 'font-variant-numeric', 'white-space', 'text-align', 'text-shadow', 'box-sizing'];

const union = (bs: Box[]): Box => {
  const x0 = Math.min(...bs.map((b) => b.x));
  const y0 = Math.min(...bs.map((b) => b.y));
  const x1 = Math.max(...bs.map((b) => b.x + b.w));
  const y1 = Math.max(...bs.map((b) => b.y + b.h));
  return {x: x0, y: y0, w: x1 - x0, h: y1 - y0};
};

const smooth = (a: number, b: number, t: number) => {
  const x = Math.max(0, Math.min(1, (t - a) / (b - a)));
  return x * x * (3 - 2 * x);
};

/** The flying box at eased progress e: centre on a gentle arc, size interpolated in log space (a zoom reads evenly). */
export const flightBox = (a: Box, b: Box, e: number): Box => {
  const ca = {x: a.x + a.w / 2, y: a.y + a.h / 2};
  const cb = {x: b.x + b.w / 2, y: b.y + b.h / 2};
  const dist = Math.hypot(cb.x - ca.x, cb.y - ca.y);
  // the arc bows upward (or sideways for a vertical flight), 6% of the distance at its height
  const nx = dist > 0 ? -(cb.y - ca.y) / dist : 0;
  const ny = dist > 0 ? (cb.x - ca.x) / dist : 0;
  const s = (ny > 0 ? -1 : 1) * 0.06 * dist * Math.sin(Math.PI * e);
  const w = Math.exp(Math.log(Math.max(1, a.w)) * (1 - e) + Math.log(Math.max(1, b.w)) * e);
  const h = Math.exp(Math.log(Math.max(1, a.h)) * (1 - e) + Math.log(Math.max(1, b.h)) * e);
  const cx = ca.x + (cb.x - ca.x) * e + nx * s;
  const cy = ca.y + (cb.y - ca.y) * e + ny * s;
  return {x: cx - w / 2, y: cy - h / 2, w, h};
};

const lerpBox = (a: Box, b: Box, e: number): Box => ({x: a.x + (b.x - a.x) * e, y: a.y + (b.y - a.y) * e, w: a.w + (b.w - a.w) * e, h: a.h + (b.h - a.h) * e});

/**
 * The flight layer. `t` is the transition's linear progress (0..1; >= 1 = landed: nothing drawn, nothing hidden).
 * outRef / inRef: the outgoing / incoming scene roots. clipRef: the incoming scene's wrapper, clipped for
 * reveal "expand" (cleared when the flight ends or finds no slot).
 */
export const CarryFlight: React.FC<{
  carry: RenderCarry;
  t: number;
  frame: number;
  outRef: React.RefObject<HTMLDivElement | null>;
  inRef: React.RefObject<HTMLDivElement | null>;
  clipRef?: React.RefObject<HTMLDivElement | null>;
}> = ({carry, t, frame, outRef, inRef, clipRef}) => {
  const root = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const layer = root.current;
    const clip = clipRef?.current ?? null;
    const hidden: HTMLElement[] = [];
    let handle: number | null = null;
    let raf = 0;
    let done = false;
    const restore = () => {
      done = true;
      if (raf) cancelAnimationFrame(raf);
      hidden.forEach((el) => (el.style.visibility = ''));
      hidden.length = 0;
      if (layer) layer.replaceChildren();
      if (clip) clip.style.clipPath = '';
      if (handle !== null) {
        continueRender(handle);
        handle = null;
      }
    };
    if (!layer) return restore;
    layer.replaceChildren();
    if (clip) clip.style.clipPath = '';
    if (t >= 1) return restore;
    const run = (): Promise<unknown> | null => {
      layer.replaceChildren();
      hidden.forEach((el) => (el.style.visibility = ''));
      hidden.length = 0;
      return place(layer, clip, hidden);
    };
    // Remotion can mount a frame before its container is sized (a 0-px root): measure once the layout is real
    if (layer.offsetWidth > 0) {
      const waits = run();
      if (waits) {
        handle = delayRender('carry: decoding cloned pictures');
        waits.then(() => {
          if (handle !== null) continueRender(handle);
          handle = null;
        });
      }
    } else {
      handle = delayRender('carry: waiting for layout');
      let tries = 0;
      const tick = () => {
        if (done) return;
        if (layer.offsetWidth > 0 || tries++ > 120) {
          const waits = run();
          (waits ?? Promise.resolve()).then(() => {
            if (handle !== null) continueRender(handle);
            handle = null;
          });
        } else raf = requestAnimationFrame(tick);
      };
      raf = requestAnimationFrame(tick);
    }
    return restore;
  }, [carry.source, carry.target, carry.reveal, t, frame, outRef, inRef, clipRef]);

  /** Measure, clone and place; returns a promise for cloned pictures' decode, or null. */
  function place(layer: HTMLDivElement, clip: HTMLDivElement | null, hidden: HTMLElement[]): Promise<unknown> | null {
    const src = Array.from(outRef.current?.querySelectorAll<HTMLElement>(`[data-carry~="${carry.source}"]`) ?? []).filter((e) => !e.closest("[data-neighbour]"));
    const dst = Array.from(inRef.current?.querySelectorAll<HTMLElement>(`[data-carry~="${carry.target}"]`) ?? []).filter((e) => !e.closest("[data-neighbour]"));
    if (!src.length || !dst.length) return null; // nothing to fly: the plain transition carries the cut
    const base = layer.getBoundingClientRect();
    const k = base.width / (layer.offsetWidth || base.width || 1) || 1;
    const rel = (el: HTMLElement): Box => {
      const r = el.getBoundingClientRect();
      return {x: (r.left - base.left) / k, y: (r.top - base.top) / k, w: r.width / k, h: r.height / k};
    };
    const sb = src.map(rel);
    const db = dst.map(rel);
    const su = union(sb);
    const du = union(db);
    const e = FLIGHT_EASE(Math.max(0, Math.min(1, t)));
    const box = flightBox(su, du, e);
    const W = layer.offsetWidth;
    const H = layer.offsetHeight;
    if (carry.reveal === 'expand' && clip) {
      const pad = 6;
      const c = lerpBox({x: su.x - pad, y: su.y - pad, w: su.w + 2 * pad, h: su.h + 2 * pad}, {x: 0, y: 0, w: W, h: H},
        EXPAND_EASE(Math.max(0, Math.min(1, t * 1.08))));
      const r = 10 * (1 - e);
      clip.style.clipPath = `inset(${Math.max(0, c.y)}px ${Math.max(0, W - c.x - c.w)}px ${Math.max(0, H - c.y - c.h)}px ${Math.max(0, c.x)}px round ${r}px)`;
    }
    const waits: Promise<unknown>[] = [];
    const put = (els: HTMLElement[], boxes: Box[], group: Box, opacity: number) => {
      if (opacity <= 0.002) return;
      const s = Math.min(box.w / Math.max(1, group.w), box.h / Math.max(1, group.h));
      const gx = box.x + (box.w - group.w * s) / 2;
      const gy = box.y + (box.h - group.h * s) / 2;
      els.forEach((el, i) => {
        const b = boxes[i];
        const lw = el.offsetWidth || b.w;
        const lh = el.offsetHeight || b.h;
        const c = el.cloneNode(true) as HTMLElement;
        const cs = getComputedStyle(el);
        INHERITED.forEach((p) => c.style.setProperty(p, cs.getPropertyValue(p)));
        if (cs.display === 'inline') c.style.display = 'inline-block';
        c.removeAttribute('data-carry');
        Object.assign(c.style, {
          position: 'absolute', left: '0px', top: '0px', margin: '0px', width: `${lw}px`, height: `${lh}px`,
          visibility: 'visible', opacity: String(opacity), transformOrigin: '0 0',
          transform: `translate(${gx + (b.x - group.x) * s}px, ${gy + (b.y - group.y) * s}px) scale(${(b.w * s) / lw}, ${(b.h * s) / lh})`,
        });
        c.querySelectorAll('img').forEach((im) => waits.push(im.decode().catch(() => undefined)));
        layer.appendChild(c);
      });
    };
    // the source fades out early, the target fades in late: one object that changes its clothes in flight
    put(src, sb, su, 1 - smooth(0.12, 0.55, e));
    put(dst, db, du, smooth(0.3, 0.72, e));
    [...src, ...dst].forEach((el) => {
      el.style.visibility = 'hidden';
      hidden.push(el);
    });
    return waits.length ? Promise.all(waits) : null;
  }
  return <AbsoluteFill ref={root} style={{pointerEvents: 'none', overflow: 'visible'}} />;
};
