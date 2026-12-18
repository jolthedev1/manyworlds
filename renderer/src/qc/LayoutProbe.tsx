// QC layout probe (checks T1-T3, docs/audit/VISUAL_AUDIT.md §6.2). Mounted only when the plan is rendered with
// `qc_layout: true` (renderer/layout.mjs). On every frame it is asked for, it waits for the fonts, walks every
// visible text node in the DOM and logs one `QC_LAYOUT {json}` line: each text box in frame pixels, its rendered
// font size (CSS size x the accumulated transform scale, so a camera zoom or a scaled diagram is measured as the
// viewer sees it), its opacity and its role. Roles come from `data-qc` on an ancestor: "caption" (burned-in
// captions), "chrome" (chapter tag, channel bug, credits); everything else is "graphic". It works for every
// component (HTML and SVG text alike) without the component knowing about QC.
import React, {useEffect} from 'react';
import {continueRender, delayRender, useCurrentFrame, useVideoConfig} from 'remotion';

export type ProbeText = {
  text: string;
  x: number;
  y: number;
  w: number;
  h: number;
  px: number;
  opacity: number;
  role: string;
  family: string;
  weight: string;
};

const opacityOf = (el: Element | null, cache: Map<Element, number>): number => {
  if (!el) return 1;
  const hit = cache.get(el);
  if (hit !== undefined) return hit;
  const cs = getComputedStyle(el);
  let o = cs.visibility === 'hidden' || cs.display === 'none' ? 0 : Number(cs.opacity || '1');
  if (el instanceof SVGElement) {
    const fo = Number(cs.fillOpacity || '1');
    if (el.tagName.toLowerCase() === 'text' || el.tagName.toLowerCase() === 'tspan') o *= Number.isFinite(fo) ? fo : 1;
  }
  const v = o * opacityOf(el.parentElement, cache);
  cache.set(el, v);
  return v;
};

const scaleOf = (el: Element): number => {
  if (el instanceof SVGGraphicsElement) {
    const m = el.getScreenCTM();
    return m ? Math.hypot(m.a, m.b) : 1;
  }
  if (el instanceof HTMLElement && el.offsetHeight > 0) {
    const r = el.getBoundingClientRect();
    // rotated boxes grow their bounding rect; the smaller ratio is the scale
    const sx = el.offsetWidth > 0 ? r.width / el.offsetWidth : Infinity;
    const sy = r.height / el.offsetHeight;
    const s = Math.min(sx, sy);
    return Number.isFinite(s) && s > 0 ? s : 1;
  }
  return 1;
};

export const measureText = (width: number, height: number): ProbeText[] => {
  const out: ProbeText[] = [];
  const cache = new Map<Element, number>();
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const range = document.createRange();
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    const text = (n.textContent ?? '').replace(/\s+/g, ' ').trim();
    const el = n.parentElement;
    if (!text || !el || /^(script|style|title)$/i.test(el.tagName)) continue;
    const opacity = opacityOf(el, cache);
    if (opacity < 0.15) continue;
    range.selectNodeContents(n);
    const r = range.getBoundingClientRect();
    const x0 = Math.max(0, r.left);
    const y0 = Math.max(0, r.top);
    const x1 = Math.min(width, r.right);
    const y1 = Math.min(height, r.bottom);
    if (x1 - x0 < 2 || y1 - y0 < 2) continue;
    const cs = getComputedStyle(el);
    const px = parseFloat(cs.fontSize) * scaleOf(el);
    out.push({
      text: text.slice(0, 160),
      x: Math.round(r.left * 10) / 10,
      y: Math.round(r.top * 10) / 10,
      w: Math.round(r.width * 10) / 10,
      h: Math.round(r.height * 10) / 10,
      px: Math.round(px * 10) / 10,
      opacity: Math.round(opacity * 100) / 100,
      role: el.closest('[data-qc]')?.getAttribute('data-qc') ?? 'graphic',
      family: cs.fontFamily.split(',')[0].replace(/["']/g, '').trim(),
      weight: cs.fontWeight,
    });
  }
  return out;
};

export const LayoutProbe: React.FC = () => {
  const frame = useCurrentFrame();
  const {width, height} = useVideoConfig();
  useEffect(() => {
    const handle = delayRender(`qc layout probe ${frame}`);
    let done = false;
    const finish = () => {
      if (!done) {
        done = true;
        continueRender(handle);
      }
    };
    const fonts = (document as unknown as {fonts?: {ready: Promise<unknown>}}).fonts;
    (fonts ? fonts.ready : Promise.resolve())
      .then(() => new Promise((res) => requestAnimationFrame(() => requestAnimationFrame(res))))
      .then(() => {
        console.log(`QC_LAYOUT ${JSON.stringify({frame, width, height, texts: measureText(width, height)})}`);
      })
      .catch((e) => console.log(`QC_LAYOUT_ERROR ${frame} ${String(e)}`))
      .finally(finish);
  }, [frame, width, height]);
  return null;
};
