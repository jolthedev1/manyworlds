// The worlds' sets, drawn in code (SVG, CSS and procedural canvas textures; real photographs only on the Street).
// Each ground is two layers: `Ground` under the content and `Over` above it (the light that falls on everything,
// objects that lie on top of the page, the grain). Sizes are authored at 1080p and scaled by `u`.
import React from 'react';
import {AbsoluteFill, Img, interpolate, useCurrentFrame} from 'remotion';
import {alpha, FastGrain, resolveSrc} from '../common';
import {hash01, seedOf} from '../stage/Stage';
import {mix} from '../stage/tokens';
import {useStage, useTheme} from '../theme';
import {LOOK_TOKENS} from '../stage/brand.gen';
import {WorldPalette, WorldSpec, tempOf} from './looks';
import {contourTexture, foxingTexture, paperTexture, woodTexture} from './textures';

const W = LOOK_TOKENS.worlds;
type GP = {spec: WorldSpec; p: WorldPalette; duration: number; bare?: boolean};
const full: React.CSSProperties = {position: 'absolute', left: 0, top: 0, width: '100%', height: '100%'};
const seedNum = (spec: WorldSpec) => seedOf(spec.seed ?? spec.name) % 997;

const Tex: React.FC<{src: string; blend: React.CSSProperties['mixBlendMode']; opacity: number; style?: React.CSSProperties}> = ({src, blend, opacity, style}) =>
  src ? <Img src={src} style={{...full, objectFit: 'cover', mixBlendMode: blend, opacity, ...style}} /> : null;

// ------------------------------------------------------------------------------------------------ desk props

/** A steel gem clip seen from above, gripping a page edge (`grip` = how far it sits on the page). */
export const PaperClip: React.FC<{x: number; y: number; rot: number; scale?: number}> = ({x, y, rot, scale = 1}) => {
  const {u} = useTheme();
  const id = `clip${Math.round(x)}${Math.round(y)}`;
  return (
    <svg width={60 * scale * u} height={170 * scale * u} viewBox="0 0 60 170"
      style={{position: 'absolute', left: x * u, top: y * u, transform: `rotate(${rot}deg)`, transformOrigin: '50% 20%', overflow: 'visible',
        filter: `drop-shadow(${3 * u}px ${5 * u}px ${3 * u}px rgba(40,25,10,0.38))`}}>
      <defs>
        <linearGradient id={id} x1="0" x2="1">
          <stop offset="0" stopColor="#7d8288" />
          <stop offset="0.35" stopColor="#eef1f4" />
          <stop offset="0.6" stopColor="#a5abb2" />
          <stop offset="1" stopColor="#5f646a" />
        </linearGradient>
      </defs>
      <path d="M16 30 V138 a14 14 0 0 0 28 0 V18 a11 11 0 0 0 -22 0 V124 a5 5 0 0 0 10 0 V40" fill="none" stroke={`url(#${id})`} strokeWidth={4.6} strokeLinecap="round" />
    </svg>
  );
};

/** Geometry of a rubber stamp in its 200-unit box: the band the word sits in, the word's fitted length (inside the
 * outer ring at the band's edges), and the angle the ring arcs keep clear of the band. Exported for the test. */
export const stampLayout = (word: string) => {
  const long = word.length > 6;
  const band: [number, number] = long ? [84, 116] : [80, 120];
  const half = band[1] - 100;
  const chord = 2 * Math.sqrt(Math.max(0, 88 * 88 - half * half)) - 8;
  const wordLen = Math.min(chord, word.length * (long ? 19 : 23));
  const clear = (Math.asin(Math.min(1, (half + 14) / 74)) * 180) / Math.PI;
  return {band, wordLen, clear, wordSize: long ? 26 : 32};
};

/** The ring legend split over the two arcs, the band word dropped from it (the band already says it):
 * "LINE ITEM · RECEIVED · FROM THE RECORD · " on a RECEIVED stamp -> ["LINE ITEM", "FROM THE RECORD"]. */
export const ringHalves = (ring: string, word: string): [string, string] => {
  const parts = ring.split('·').map((x) => x.trim()).filter((x) => x && x.toUpperCase() !== word.trim().toUpperCase());
  if (parts.length === 0) return [word, word];
  if (parts.length === 1) return [parts[0], parts[0]];
  const k = Math.ceil(parts.length / 2);
  return [parts.slice(0, k).join(' · '), parts.slice(k).join(' · ')];
};

const stampArc = (r: number, a0: number, a1: number, sweep: 0 | 1) => {
  const pt = (a: number) => [100 + r * Math.cos((a * Math.PI) / 180), 100 + r * Math.sin((a * Math.PI) / 180)];
  const [x0, y0] = pt(a0);
  const [x1, y1] = pt(a1);
  return `M${x0.toFixed(2)} ${y0.toFixed(2)} A${r} ${r} 0 0 ${sweep} ${x1.toFixed(2)} ${y1.toFixed(2)}`;
};

/** A rubber stamp impression: double ring, the legend on two arcs (over the top, under the bottom), the word in a
 *  band across the middle, patchy ink. Was: the legend ran a full circle THROUGH the band and the inner circle crossed
 *  the word, so on the desk's RECEIVED stamp "LINE ITEM" sat under the band and the D ran into the ring (salad_back
 *  u113). The band is now knocked out of the inner circle and the arcs stop short of it (MacroInsert's InkStamp). */
export const Stamp: React.FC<{x: number; y: number; rot: number; color: string; word: string; ring: string; size?: number; opacity?: number}> = ({
  x, y, rot, color, word, ring, size = 230, opacity = 0.78,
}) => {
  const {u} = useTheme();
  const st = useStage();
  const id = `stamp${Math.round(x)}${Math.round(y)}`;
  const g = stampLayout(word);
  const [b0, b1] = g.band;
  const [topText, bottomText] = ringHalves(ring, word);
  const top = stampArc(72, 180 + g.clear, 360 - g.clear, 1);
  const bottom = stampArc(84, 180 - g.clear, g.clear, 0);
  const arcLen = (r: number) => ((180 - 2 * g.clear) * Math.PI * r) / 180;
  // the legend is fitted to its arc: squeezed when long, never stretched past its natural tracking
  const fit = (t: string, r: number) => Math.min(arcLen(r) * 0.92, t.length * 11.5);
  return (
    <svg width={size * u} height={size * u} viewBox="0 0 200 200"
      style={{position: 'absolute', left: x * u, top: y * u, transform: `rotate(${rot}deg)`, opacity, mixBlendMode: 'multiply', overflow: 'visible'}}>
      <defs>
        <filter id={`${id}f`} x="-10%" y="-10%" width="120%" height="120%">
          <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed={Math.round(x)} result="n" />
          <feColorMatrix in="n" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -2.2 1.7" result="m" />
          <feComposite in="SourceGraphic" in2="m" operator="in" result="ink" />
          <feTurbulence type="fractalNoise" baseFrequency="0.035" numOctaves="1" seed={7} result="w" />
          <feDisplacementMap in="ink" in2="w" scale="3" />
        </filter>
        <mask id={`${id}m`} maskUnits="userSpaceOnUse" x="0" y="0" width="200" height="200">
          <rect x="0" y="0" width="200" height="200" fill="white" />
          <rect x="0" y={b0 - 2} width="200" height={b1 - b0 + 4} fill="black" />
        </mask>
        <path id={`${id}t`} d={top} />
        <path id={`${id}b`} d={bottom} />
      </defs>
      <g filter={`url(#${id}f)`} fill="none" stroke={color}>
        <circle cx="100" cy="100" r="93" strokeWidth="6" />
        <circle cx="100" cy="100" r="58" strokeWidth="2.5" mask={`url(#${id}m)`} />
        <text fill={color} stroke="none" fontFamily={st.label} fontWeight={700} fontSize="14" letterSpacing="2.5">
          <textPath href={`#${id}t`} startOffset="50%" textAnchor="middle" textLength={fit(topText, 72)} lengthAdjust="spacingAndGlyphs">{topText}</textPath>
        </text>
        <text fill={color} stroke="none" fontFamily={st.label} fontWeight={700} fontSize="14" letterSpacing="2.5">
          <textPath href={`#${id}b`} startOffset="50%" textAnchor="middle" textLength={fit(bottomText, 84)} lengthAdjust="spacingAndGlyphs">{bottomText}</textPath>
        </text>
        <line x1="12" x2="188" y1={b0} y2={b0} strokeWidth="3" />
        <line x1="12" x2="188" y1={b1} y2={b1} strokeWidth="3" />
        <text x="100" y={(b0 + b1) / 2 + g.wordSize * 0.36} textAnchor="middle" fill={color} stroke="none" fontFamily={st.display} fontSize={g.wordSize}
          letterSpacing="1" textLength={g.wordLen} lengthAdjust="spacingAndGlyphs">
          {word}
        </text>
      </g>
    </svg>
  );
};

/** A chisel-tip highlighter lying on the desk. */
export const Highlighter: React.FC<{x: number; y: number; rot: number; color: string}> = ({x, y, rot, color}) => {
  const {u} = useTheme();
  const id = `hl${Math.round(x)}`;
  return (
    <svg width={560 * u} height={70 * u} viewBox="0 0 560 70"
      style={{position: 'absolute', left: x * u, top: y * u, transform: `rotate(${rot}deg)`, transformOrigin: '0 50%', overflow: 'visible',
        filter: `drop-shadow(${8 * u}px ${12 * u}px ${7 * u}px rgba(40,25,10,0.42))`}}>
      <defs>
        <linearGradient id={`${id}b`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={mix(color, '#FFFFFF', 0.55)} />
          <stop offset="0.28" stopColor={color} />
          <stop offset="0.8" stopColor={mix(color, '#000000', 0.25)} />
          <stop offset="1" stopColor={mix(color, '#000000', 0.45)} />
        </linearGradient>
        <linearGradient id={`${id}c`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#5a5f66" />
          <stop offset="0.3" stopColor="#2a2d31" />
          <stop offset="1" stopColor="#111316" />
        </linearGradient>
      </defs>
      <path d="M8 35 L40 22 L40 48 Z" fill={mix(color, '#000000', 0.3)} />
      <rect x="40" y="12" width="150" height="46" rx="6" fill={`url(#${id}c)`} />
      <rect x="186" y="8" width="360" height="54" rx="14" fill={`url(#${id}b)`} />
      <rect x="250" y="20" width="200" height="30" rx="3" fill="rgba(255,255,255,0.82)" />
      <rect x="262" y="31" width="120" height="3" fill="rgba(20,20,20,0.5)" />
      <rect x="262" y="38" width="80" height="3" fill="rgba(20,20,20,0.35)" />
    </svg>
  );
};

// ------------------------------------------------------------------------------------------------ The Desk

/** The page every Desk scene is set on: x0..x1 of the frame, running off the bottom, a hair rotated. x1 1800 (was
 * 1712): the page is as wide as the house layout, so a chart laid on it keeps its size. */
export const DESK_PAGE = {x0: 70, x1: 1800, y0: 40, rot: -0.45};
const PAGE_H = 1200;

/** The page for this shot: the same page, never laid down the same way twice (seeded rotation and offset). */
export const deskPage = (s: number) => ({...DESK_PAGE, x0: DESK_PAGE.x0 + (hash01(s + 21) - 0.5) * 40, rot: DESK_PAGE.rot + (hash01(s + 22) - 0.5) * 1.5});

type Box = {x0: number; y0: number; x1: number; y1: number};
/** The content box's margins inside the paper (1080 units): the sides, and the top (the band the clip grips). */
export const PAPER_MARGIN = {side: 40, top: 64};
/** The part of a component's own 1920x1080 layout that holds its content: the header's left (140) to its right edge
 * (140 + 1640) with 20 of slack, from the header's top (100) down. This is what the ground fits into its box. */
export const LAYOUT_BOX = {x0: 120, x1: 1800, y0: 100};

/** What a ground publishes: the paper (the axis-aligned box inside the rotated page, down to the frame's foot), the
 * content box inside it (paper minus margins) and the fit that lays a component's layout into the content box
 * (layout x,y -> tx + k*x, ty + k*y). */
export type GroundBox = {paper: Box; content: Box; k: number; tx: number; ty: number};

/** The inscribed box of a page (origin x0,y0, width w, rotated `rot` degrees about its top-left) above y = foot. */
export const pageInner = (pg: {x0: number; x1: number; y0: number; rot: number}, foot = 1080): Box => {
  const a = (pg.rot * Math.PI) / 180;
  const c = Math.cos(a);
  const sn = Math.sin(a);
  const w = pg.x1 - pg.x0;
  const tr = {x: pg.x0 + w * c, y: pg.y0 + w * sn};
  const left = (y: number) => pg.x0 + (y - pg.y0) * (-sn / c);
  const right = (y: number) => tr.x + (y - tr.y) * (-sn / c);
  const y0 = Math.max(pg.y0, tr.y);
  return {x0: Math.max(left(y0), left(foot)), y0, x1: Math.min(right(y0), right(foot)), y1: Math.min(foot, pg.y0 + PAGE_H * c)};
};

/** Fit a component's layout (LAYOUT_BOX) into a content box: never enlarged, centred across, top-aligned, and never
 * lower on the frame than the layout's own foot (theme `bottom`: 840 over captions, 970 without), so the caption
 * band the component keeps clear stays clear. */
export const fitLayout = (content: Box): {k: number; tx: number; ty: number} => {
  const lw = LAYOUT_BOX.x1 - LAYOUT_BOX.x0;
  const cw = content.x1 - content.x0;
  const foot = Math.min(...[840, 970].map((b) => (b - content.y0) / (b - LAYOUT_BOX.y0)));
  const k = Math.min(1, cw / lw, foot);
  return {k, tx: content.x0 + (cw - k * lw) / 2 - k * LAYOUT_BOX.x0, ty: content.y0 - k * LAYOUT_BOX.y0};
};

/** The box a world's ground lays its component in, or null when the ground is the whole frame (every world but the
 * Desk, and a bare or composed desk shot, which draws its own sheet). */
export const groundBox = (spec: WorldSpec | null | undefined, opts: {bare?: boolean} = {}): GroundBox | null => {
  if (!spec || spec.name !== 'desk' || spec.compose || opts.bare) return null;
  const paper = pageInner(deskPage(seedNum(spec)));
  const content = {x0: paper.x0 + PAPER_MARGIN.side, y0: paper.y0 + PAPER_MARGIN.top, x1: paper.x1 - PAPER_MARGIN.side, y1: paper.y1};
  return {paper, content, ...fitLayout(content)};
};

/** Lays the component inside its ground's content box (the ground publishes the box; nothing per component). The
 * marker records the box for the geometry probe. */
export const GroundContent: React.FC<{box: GroundBox | null; children: React.ReactNode}> = ({box, children}) => {
  const {u} = useTheme();
  if (!box) return <>{children}</>;
  return (
    <AbsoluteFill data-ground="content">
      <AbsoluteFill style={{transform: `translate(${box.tx * u}px, ${box.ty * u}px) scale(${box.k})`, transformOrigin: '0 0'}}>
        {children}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

const DeskGround: React.FC<GP> = ({spec, p, bare}) => {
  const {u, width, height} = useTheme();
  const s = seedNum(spec);
  const pg = deskPage(s);
  const box = groundBox(spec, {bare});
  if (bare) {
    return (
      <AbsoluteFill style={{background: p.ground, overflow: 'hidden'}}>
        <Tex src={woodTexture(s % 3)} blend="overlay" opacity={0.9} />
      </AbsoluteFill>
    );
  }
  return (
    <AbsoluteFill style={{background: p.ground, overflow: 'hidden'}}>
      <Tex src={woodTexture(s % 3)} blend="overlay" opacity={0.9} />
      {/* a manila folder and a second sheet under the page */}
      <div style={{position: 'absolute', left: (pg.x0 + 60) * u, top: (pg.y0 - 22) * u, width: (pg.x1 - pg.x0 + 80) * u, height: 1200 * u,
        background: mix('#D9BC82', p.ground, 0.15), transform: 'rotate(2.1deg)', transformOrigin: '0 0',
        boxShadow: `0 ${4 * u}px ${10 * u}px rgba(50,30,10,0.35)`}} />
      <div style={{position: 'absolute', left: (pg.x0 + 30) * u, top: (pg.y0 + 8) * u, width: (pg.x1 - pg.x0) * u, height: 1200 * u,
        background: mix(p.paper, '#C9BFAE', 0.35), transform: `rotate(${1.3 + hash01(s) * 0.6}deg)`, transformOrigin: '0 0',
        boxShadow: `0 ${2 * u}px ${5 * u}px rgba(50,30,10,0.3)`}} />
      {/* the page */}
      <div style={{position: 'absolute', left: pg.x0 * u, top: pg.y0 * u, width: (pg.x1 - pg.x0) * u, height: 1200 * u, background: p.paper,
        transform: `rotate(${pg.rot}deg)`, transformOrigin: '0 0', overflow: 'hidden',
        boxShadow: `0 ${1 * u}px ${2 * u}px rgba(40,25,10,0.35), 0 ${18 * u}px ${44 * u}px rgba(40,25,10,0.35)`}}>
        <Tex src={paperTexture((s + 1) % 4)} blend="multiply" opacity={0.16} style={{width: width, height: height}} />
      </div>
      {/* the paper box the ground publishes, for the geometry probe (paints nothing) */}
      {box ? <div data-qc="paper" style={{position: 'absolute', left: box.paper.x0 * u, top: box.paper.y0 * u,
        width: (box.paper.x1 - box.paper.x0) * u, height: (box.paper.y1 - box.paper.y0) * u}} /> : null}
    </AbsoluteFill>
  );
};

const STAMP_WORDS = ['FILED', 'RECEIVED', 'EXHIBIT', 'COPY'];

/** Where the Desk's set dressing lies, placed from the published content box so it never lands on the
 * component's text: the clip grips the page's top edge in the band above the box; the second clip grips the page's
 * right edge pointing out onto the wood; the pen lies on the wood right of the page or across the page's foot under
 * the content; the stamp is inked in the page's bottom-right corner under the content and right of the captions,
 * or not at all when that corner has no room. `bottom` is the lowest y the component's layout uses (theme). */
export const deskDressing = (spec: WorldSpec, bottom: number, opts: {doc?: boolean} = {}) => {
  const s = seedNum(spec);
  const pg = deskPage(s);
  const props = new Set(spec.props ?? ['clip', 'stamp', 'pen']);
  const box = groundBox(spec)!;
  const c = box.content;
  const foot = box.ty + box.k * bottom; // the content's lowest y on the frame
  const STAMP = 150;
  const stampY = foot + 14;
  // captions are centred and at most 1280 wide: their pill ends at x 1612
  const stampX = Math.max(1622, c.x1 - STAMP + 6) + hash01(s + 1) * 8;
  const stamp = props.has('stamp') && hash01(s + 7) > 0.3 && 1080 - stampY >= 110 && stampX + STAMP <= box.paper.x1 - 6
    ? {x: stampX, y: stampY, size: STAMP, rot: -16 + hash01(s + 2) * 12, word: STAMP_WORDS[Math.floor(hash01(s + 8) * STAMP_WORDS.length)]}
    : null;
  // the pen: on the wood right of the page, or across the foot (left, or right when the stamp leaves it free)
  const pens = [
    {x: Math.max(1850, c.x1 + 90), y: 150, rot: 94},
    {x: 110, y: Math.max(1022, foot + 30), rot: 5},
    {x: 1240, y: Math.max(1010, foot + 40), rot: -3},
  ].filter((q, i) => !(stamp && i === 2) && !(opts.doc && i === 0));
  const pen = props.has('pen') ? pens[Math.floor(hash01(s + 5) * pens.length)] : null;
  const CLIP_H = 170;
  return {
    // the top clip's foot sits 10 above the content box; it starts right of the widest chapter tag (u070: at 22px
    // '04 EIGHT THOUSAND AND FORTY-THREE' ends at x ~634)
    clip: props.has('clip') ? {x: Math.max(pg.x0 + 180 + hash01(s + 3) * 260, 664), y: c.y0 - 10 - CLIP_H, rot: -3 + hash01(s) * 6} : null,
    clip2: props.has('clip') && hash01(s + 4) > 0.4 ? {x: box.paper.x1 - 18, y: 700, rot: -64, scale: 0.85} : null,
    stamp,
    pen,
  };
};

const DeskOver: React.FC<GP & {component?: string}> = ({spec, p, component, bare}) => {
  const st = useStage();
  const {bottom} = useTheme();
  const t = tempOf(spec);
  const s = seedNum(spec);
  const lamp = t >= 0 ? W.desk.lamp_warm : W.desk.lamp_cool;
  const doc = component === 'doc_quote';
  const dress = bare || spec.compose ? null : deskDressing(spec, bottom, {doc});
  // the stamp is ink, not the accent: the accent is the one thing that matters (the highlight, the figure)
  const stampInk = mix(p.ink, '#2B3A67', 0.65);
  const blinds = spec.set_piece || t < -0.3 || hash01(s + 11) > 0.6;
  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      {dress ? <AbsoluteFill data-qc="dressing">
        {dress.clip ? <PaperClip {...dress.clip} /> : null}
        {dress.clip2 ? <PaperClip {...dress.clip2} /> : null}
        {dress.stamp ? (
          <Stamp x={dress.stamp.x} y={dress.stamp.y} rot={dress.stamp.rot} color={stampInk} word={dress.stamp.word}
            ring="LINE ITEM · RECEIVED · FROM THE RECORD · " size={dress.stamp.size} opacity={0.62} />
        ) : null}
        {dress.pen ? <Highlighter {...dress.pen} color={st.accent} /> : null}
      </AbsoluteFill> : null}
      {/* the light: a warm (or daylight) key from the upper left, falloff to the lower right */}
      <AbsoluteFill style={{background: `radial-gradient(ellipse 75% 85% at 24% 18%, ${alpha(lamp, 0.42)} 0%, ${alpha(lamp, 0.12)} 45%, rgba(0,0,0,0) 75%)`, mixBlendMode: 'soft-light'}} />
      <AbsoluteFill style={{background: `radial-gradient(ellipse 95% 95% at 30% 25%, rgba(0,0,0,0) 62%, rgba(45,28,12,0.24) 100%)`, mixBlendMode: 'multiply'}} />
      {blinds ? (
        // window-blind light raking across the desk
        <AbsoluteFill style={{background: 'repeating-linear-gradient(-24deg, rgba(255,250,235,0) 0px, rgba(255,250,235,0) 46px, rgba(255,250,235,0.2) 58px, rgba(255,250,235,0.2) 96px, rgba(255,250,235,0) 108px)',
          mixBlendMode: 'soft-light', WebkitMaskImage: 'linear-gradient(100deg, black 0%, black 40%, transparent 85%)'}} />
      ) : null}
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------------------------------------ The Archive

/** A guilloche rosette (engraved security print): phase-shifted rose curves. */
export const Guilloche: React.FC<{cx: number; cy: number; r: number; color: string; opacity: number; seed?: number}> = ({cx, cy, r, color, opacity, seed = 1}) => {
  const {u} = useTheme();
  const paths: string[] = [];
  const k = 18 + (seed % 5);
  for (let j = 0; j < 22; j++) {
    const ph = (j / 22) * Math.PI * 2;
    let d = '';
    for (let i = 0; i <= 720; i++) {
      const a = (i / 720) * Math.PI * 2;
      const rr = r * (0.72 + 0.16 * Math.sin(k * a + ph) + 0.06 * Math.sin(3 * a - ph * 2));
      d += `${i ? 'L' : 'M'}${(cx + rr * Math.cos(a)) * u},${(cy + rr * Math.sin(a)) * u}`;
    }
    paths.push(d);
  }
  return (
    <svg style={{...full, overflow: 'visible'}} width="100%" height="100%">
      {paths.map((d, i) => <path key={i} d={d} fill="none" stroke={color} strokeOpacity={opacity} strokeWidth={0.7 * u} />)}
    </svg>
  );
};

const ArchiveGround: React.FC<GP> = ({spec, p, duration, bare}) => {
  const {u, width, height} = useTheme();
  const frame = useCurrentFrame();
  const s = seedNum(spec);
  const t = tempOf(spec);
  const drift = interpolate(frame, [0, Math.max(1, duration)], [0, -10]);
  const step = 46;
  const n = Math.ceil(1180 / step);
  const rule = W.archive.rule;
  const red = mix(p.accent, p.paper, 0.25);
  return (
    <AbsoluteFill style={{background: p.ground, overflow: 'hidden'}}>
      <Tex src={paperTexture(s % 4)} blend="multiply" opacity={0.22} />
      <Tex src={foxingTexture(s % 3, 0.6 + Math.max(0, t))} blend="multiply" opacity={0.8} />
      {bare ? null : <svg width={width} height={height} style={{position: 'absolute', inset: 0, transform: `translateY(${drift * u}px)`}}>
        {/* ledger ruling: blue-grey lines, a red double margin, red money columns */}
        {Array.from({length: n}).map((_, i) => (
          <line key={i} x1={0} x2={width} y1={(132 + i * step) * u} y2={(132 + i * step) * u} stroke={mix(rule, '#5F86A8', 0.7)} strokeOpacity={0.5} strokeWidth={1.1 * u} />
        ))}
        <line x1={0} x2={width} y1={92 * u} y2={92 * u} stroke={red} strokeOpacity={0.55} strokeWidth={1.4 * u} />
        <line x1={0} x2={width} y1={98 * u} y2={98 * u} stroke={red} strokeOpacity={0.55} strokeWidth={1.4 * u} />
        {[176, 184].map((x) => <line key={x} x1={x * u} x2={x * u} y1={0} y2={height + 20 * u} stroke={red} strokeOpacity={0.7} strokeWidth={1.4 * u} />)}
        {[1520, 1640, 1752].map((x) => <line key={x} x1={x * u} x2={x * u} y1={0} y2={height + 20 * u} stroke={red} strokeOpacity={0.45} strokeWidth={1.2 * u} />)}
      </svg>}
      {bare ? null : <Guilloche cx={1560} cy={880} r={330} color={p.ink} opacity={0.07} seed={s} />}
      {/* the gutter: the ledger is a bound book, open on the table */}
      <AbsoluteFill style={{background: 'linear-gradient(90deg, rgba(60,40,15,0.45) 0%, rgba(60,40,15,0.12) 2.4%, rgba(0,0,0,0) 6%)'}} />
    </AbsoluteFill>
  );
};

/** Engraved vignette: the edges are shaded by hatching (lines), not by a gradient. */
const Hatch: React.FC<{color: string; opacity: number; inner?: number}> = ({color, opacity, inner = 58}) => {
  const {u} = useTheme();
  const g = 7 * u;
  return (
    <AbsoluteFill style={{
      background: `repeating-linear-gradient(45deg, ${alpha(color, opacity)} 0px, ${alpha(color, opacity)} ${0.9 * u}px, rgba(0,0,0,0) ${1.4 * u}px, rgba(0,0,0,0) ${g}px)`,
      WebkitMaskImage: `radial-gradient(ellipse 75% 72% at 52% 48%, transparent ${inner}%, black 100%)`,
      mixBlendMode: 'multiply'}} />
  );
};

const ArchiveOver: React.FC<GP> = ({p}) => (
  <AbsoluteFill style={{pointerEvents: 'none'}}>
    <Hatch color={p.ink} opacity={0.3} inner={66} />
    <AbsoluteFill style={{background: 'radial-gradient(ellipse 80% 80% at 45% 35%, rgba(255,246,220,0.16) 0%, rgba(0,0,0,0) 60%)', mixBlendMode: 'soft-light'}} />
  </AbsoluteFill>
);

// ------------------------------------------------------------------------------------------------ The Map Room

/** A compass rose in ink (an eight-point star, rings, N mark). */
export const CompassRose: React.FC<{x: number; y: number; r: number; ink: string; accent: string; opacity?: number}> = ({x, y, r, ink, accent, opacity = 0.55}) => {
  const {u} = useTheme();
  const st = useStage();
  const pts = (n: number, R: number, rr: number, rot = 0) =>
    Array.from({length: n * 2}).map((_, i) => {
      const a = rot + (i / (n * 2)) * Math.PI * 2 - Math.PI / 2;
      const rad = i % 2 === 0 ? R : rr;
      return `${x + rad * Math.cos(a)},${y + rad * Math.sin(a)}`;
    }).join(' ');
  return (
    <svg style={{...full, overflow: 'visible', opacity}} viewBox="0 0 1920 1080" preserveAspectRatio="none">
      <circle cx={x} cy={y} r={r * 1.08} fill="none" stroke={ink} strokeWidth={1.4} />
      <circle cx={x} cy={y} r={r * 0.98} fill="none" stroke={ink} strokeWidth={0.7} />
      {Array.from({length: 64}).map((_, i) => {
        const a = (i / 64) * Math.PI * 2;
        const l = i % 8 === 0 ? 0.14 : 0.06;
        return <line key={i} x1={x + r * 0.98 * Math.cos(a)} y1={y + r * 0.98 * Math.sin(a)} x2={x + r * (0.98 - l) * Math.cos(a)} y2={y + r * (0.98 - l) * Math.sin(a)} stroke={ink} strokeWidth={0.8} />;
      })}
      <polygon points={pts(4, r * 0.55, r * 0.12, Math.PI / 4)} fill={alpha(ink, 0.25)} stroke={ink} strokeWidth={0.8} />
      <polygon points={pts(4, r * 0.9, r * 0.16)} fill={ink} stroke={ink} strokeWidth={0.8} />
      <polygon points={`${x},${y - r * 0.9} ${x + r * 0.16 * 0.7},${y - r * 0.16 * 0.7} ${x},${y}`} fill={accent} />
      <text x={x} y={y - r * 1.18} textAnchor="middle" fontFamily={st.display} fontSize={r * 0.26} fill={ink}>N</text>
      {u > 0 ? null : null}
    </svg>
  );
};

/** The neatline: a double border with alternating degree ticks, the mark of a printed map. */
const Neatline: React.FC<{ink: string; inset?: number}> = ({ink, inset = 26}) => {
  const {u, width, height} = useTheme();
  const i0 = inset * u;
  const i1 = (inset + 10) * u;
  const segs: React.ReactNode[] = [];
  const seg = 80 * u;
  for (let x = i0, k = 0; x < width - i0; x += seg, k++) {
    if (k % 2 === 0) {
      segs.push(<rect key={`t${k}`} x={x} y={i0} width={Math.min(seg, width - i0 - x)} height={i1 - i0} fill={ink} fillOpacity={0.55} />);
      segs.push(<rect key={`b${k}`} x={x} y={height - i1} width={Math.min(seg, width - i0 - x)} height={i1 - i0} fill={ink} fillOpacity={0.55} />);
    }
  }
  for (let y = i0, k = 0; y < height - i0; y += seg, k++) {
    if (k % 2 === 1) {
      segs.push(<rect key={`l${k}`} x={i0} y={y} width={i1 - i0} height={Math.min(seg, height - i0 - y)} fill={ink} fillOpacity={0.55} />);
      segs.push(<rect key={`r${k}`} x={width - i1} y={y} width={i1 - i0} height={Math.min(seg, height - i0 - y)} fill={ink} fillOpacity={0.55} />);
    }
  }
  return (
    <svg width={width} height={height} style={{position: 'absolute', inset: 0}}>
      <rect x={i0} y={i0} width={width - 2 * i0} height={height - 2 * i0} fill="none" stroke={ink} strokeOpacity={0.7} strokeWidth={1.2 * u} />
      <rect x={i1} y={i1} width={width - 2 * i1} height={height - 2 * i1} fill="none" stroke={ink} strokeOpacity={0.7} strokeWidth={1 * u} />
      {segs}
    </svg>
  );
};

const MapGround: React.FC<GP> = ({spec, p}) => {
  const {u, width, height} = useTheme();
  const s = seedNum(spec);
  const ink = p.ink;
  const hubs = [[300, 820], [1640, 240]];
  return (
    <AbsoluteFill style={{background: p.ground, overflow: 'hidden'}}>
      {/* a sea that fills the lower right, with its water lining */}
      <Tex src={paperTexture(s % 4)} blend="multiply" opacity={0.35} />
      <Tex src={contourTexture(s % 3)} blend="multiply" opacity={0.75} />
      <svg width={width} height={height} style={{position: 'absolute', inset: 0}}>
        {/* graticule */}
        {Array.from({length: 13}).map((_, i) => <line key={`v${i}`} x1={(i * 160) * u} x2={(i * 160 + 40) * u} y1={0} y2={height} stroke={ink} strokeOpacity={0.12} strokeWidth={0.9 * u} />)}
        {Array.from({length: 8}).map((_, i) => <line key={`h${i}`} x1={0} x2={width} y1={(i * 160 + 60) * u} y2={(i * 160 + 52) * u} stroke={ink} strokeOpacity={0.12} strokeWidth={0.9 * u} />)}
        {/* portolan rhumb lines from two wind roses */}
        {hubs.flatMap(([hx, hy], h) => Array.from({length: 32}).map((_, i) => {
          const a = (i / 32) * Math.PI * 2;
          return <line key={`r${h}${i}`} x1={hx * u} y1={hy * u} x2={(hx + 2600 * Math.cos(a)) * u} y2={(hy + 2600 * Math.sin(a)) * u}
            stroke={i % 4 === 0 ? p.accent : ink} strokeOpacity={i % 4 === 0 ? 0.13 : 0.06} strokeWidth={0.8 * u} />;
        }))}
      </svg>
    </AbsoluteFill>
  );
};

const MapOver: React.FC<GP & {component?: string}> = ({spec, p, component}) => {
  const {u, width, height} = useTheme();
  const st = useStage();
  const s = seedNum(spec);
  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      {component === 'route_map' || component === 'map_pins' ? <Tex src={paperTexture((s + 2) % 4)} blend="multiply" opacity={0.3} /> : null}
      <AbsoluteFill data-qc="dressing">
      <CompassRose x={1760} y={880} r={78} ink={p.ink} accent={p.accent} opacity={0.6} />
      {/* scale bar: set dressing only; over a real projected map it would be a false scale, so it goes */}
      {component === 'route_map' || component === 'map_pins' ? null : <svg width={width} height={height} style={{position: 'absolute', inset: 0}}>
        {[0, 1, 2, 3].map((k) => <rect key={k} x={(1610 + k * 60) * u} y={78 * u} width={60 * u} height={7 * u} fill={k % 2 ? 'none' : p.ink} stroke={p.ink} strokeWidth={1 * u} fillOpacity={0.7} />)}
        <text x={1610 * u} y={68 * u} fontFamily={st.label} fontWeight={700} fontSize={13 * u} letterSpacing={2 * u} fill={p.ink} fillOpacity={0.7}>0 · · · 100 MI</text>
      </svg>}
      </AbsoluteFill>
      <Neatline ink={p.ink} />
      <AbsoluteFill style={{background: 'radial-gradient(ellipse 90% 90% at 40% 35%, rgba(0,0,0,0) 60%, rgba(30,42,51,0.22) 100%)', mixBlendMode: 'multiply'}} />
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------------------------------------ The Street

/** The house grade over footage and photographs: shadows toward the act's tint, highlights toward warm paper. */
export const StreetGrade: React.FC<{spec: WorldSpec}> = ({spec}) => {
  const shadow = tempOf(spec) >= 0 ? W.street.shadow_hot : W.street.shadow_cool;
  return (
    <>
      <AbsoluteFill style={{background: mix(shadow, '#FFFFFF', 0.6), mixBlendMode: 'multiply', opacity: 0.55}} />
      <AbsoluteFill style={{background: W.street.highlight, mixBlendMode: 'soft-light', opacity: 0.32}} />
    </>
  );
};
export const STREET_FILTER = 'contrast(1.1) saturate(0.74) brightness(0.9)';

const StreetGround: React.FC<GP> = ({spec, duration, bare}) => {
  const frame = useCurrentFrame();
  if (bare) return <AbsoluteFill style={{background: '#0B0D10'}} />;
  const sc = interpolate(frame, [0, Math.max(1, duration)], [1.02, 1.08]);
  return (
    <AbsoluteFill style={{background: '#0B0D10', overflow: 'hidden'}}>
      {spec.photo ? (
        <Img src={resolveSrc(spec.photo)} style={{...full, objectFit: 'cover', transform: `scale(${sc})`, transformOrigin: '55% 45%', filter: STREET_FILTER}} />
      ) : null}
      <StreetGrade spec={spec} />
    </AbsoluteFill>
  );
};

const StreetOver: React.FC<GP> = ({spec, p, bare}) => {
  const {u} = useTheme();
  const st = useStage();
  if (bare) return null;
  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      <AbsoluteFill style={{background: 'linear-gradient(180deg, rgba(5,7,10,0.35) 0%, rgba(5,7,10,0) 22%, rgba(5,7,10,0) 48%, rgba(5,7,10,0.78) 100%)'}} />
      <AbsoluteFill style={{background: 'radial-gradient(ellipse 85% 80% at 50% 45%, rgba(0,0,0,0) 55%, rgba(0,0,0,0.5) 100%)'}} />
      {spec.title ? (
        <div style={{position: 'absolute', left: 96 * u, bottom: 250 * u, maxWidth: 1100 * u}}>
          {spec.kicker ? (
            <div style={{display: 'flex', alignItems: 'center', gap: 14 * u, fontFamily: st.label, fontWeight: 700, fontSize: 22 * u, letterSpacing: '0.22em',
              textTransform: 'uppercase', color: p.ink, marginBottom: 14 * u}}>
              <div style={{width: 34 * u, height: 6 * u, background: p.accent}} />
              {spec.kicker}
            </div>
          ) : null}
          <div style={{fontFamily: st.display, fontSize: 96 * u, lineHeight: 0.98, color: p.ink, letterSpacing: '-0.01em', textTransform: 'uppercase',
            textShadow: `0 ${4 * u}px ${24 * u}px rgba(0,0,0,0.5)`}}>{spec.title}</div>
        </div>
      ) : null}
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------------------------------------ The Spotlight

const SpotGround: React.FC<GP> = ({spec, p}) => {
  const {u} = useTheme();
  const s = seedNum(spec);
  const dot = 9 * u;
  return (
    <AbsoluteFill style={{background: p.ground, overflow: 'hidden'}}>
      <AbsoluteFill style={{background: `radial-gradient(ellipse 60% 62% at 50% 44%, ${alpha(mix(p.ground, '#FFFFFF', p.light ? 0.5 : 0.16), 1)} 0%, ${alpha(p.ground, 0)} 75%)`}} />
      <Tex src={paperTexture(s % 4)} blend="soft-light" opacity={0.85} />
      {/* halftone in the lower corner: printed, not rendered */}
      <AbsoluteFill style={{
        backgroundImage: `radial-gradient(circle, ${alpha(p.light ? p.ink : '#000000', p.light ? 0.16 : 0.22)} ${1.9 * u}px, rgba(0,0,0,0) ${2.3 * u}px)`,
        backgroundSize: `${dot}px ${dot}px`,
        WebkitMaskImage: 'radial-gradient(ellipse 70% 80% at 100% 100%, black 0%, transparent 70%)'}} />
      <AbsoluteFill style={{background: `radial-gradient(ellipse 90% 85% at 50% 45%, rgba(0,0,0,0) 55%, ${alpha(mix(p.ground, '#000000', 0.5), 0.55)} 100%)`}} />
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------------------------------------ dispatch

export const WorldGround: React.FC<GP> = (gp) => {
  switch (gp.spec.name) {
    case 'desk':
      return <DeskGround {...gp} />;
    case 'archive':
      return <ArchiveGround {...gp} />;
    case 'map':
      return <MapGround {...gp} />;
    case 'street':
      return <StreetGround {...gp} />;
    case 'spotlight':
      return <SpotGround {...gp} />;
    default:
      return null;
  }
};

export const WorldOver: React.FC<GP & {component?: string}> = (gp) => {
  const {texture} = useTheme();
  const grain = texture ? null : <FastGrain opacity={gp.spec.name === 'street' ? 0.1 : 0.07} />;
  const body =
    gp.spec.name === 'desk' ? <DeskOver {...gp} />
      : gp.spec.name === 'archive' ? <ArchiveOver {...gp} />
        : gp.spec.name === 'map' ? <MapOver {...gp} />
          : gp.spec.name === 'street' ? <StreetOver {...gp} />
            : null;
  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      {body}
      {grain}
    </AbsoluteFill>
  );
};
