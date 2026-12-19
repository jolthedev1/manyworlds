// v2.5 Stage: the designed set every Stage scene (and, with plan.stage, every full-screen kit graphic) is
// placed on. Bottom to top: ink-navy ground, a soft key-light lift, a mottled print texture, faint ledger
// rules (the house motif: we are a channel about the line items), drifting dust, an optional ghost word,
// a vignette, and grain. The layers drift at different rates (slow parallax) so a held frame breathes.
import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {alpha, FastGrain} from '../common';
import {useTransparent} from '../sync';
import {useStage, useTheme} from '../theme';
import {StageTokens, mix} from './tokens';
import {fitSize} from './parts';
import {useInWorld, useMicro} from '../../motion/context';

// ---------------------------------------------------------------- deterministic helpers

/** Deterministic 0..1 hash. */
export const hash01 = (n: number): number => {
  const x = Math.sin(n * 127.1 + 311.7) * 43758.5453;
  return x - Math.floor(x);
};

/** Seed from a string (beat id, prop text) so every scene drifts its own way, identically each render. */
export const seedOf = (s: string): number => {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619);
  return (h >>> 0) % 9973;
};

// ---------------------------------------------------------------- mottle texture (canvas, cached)

const mottleCache: Record<string, string> = {};
const MW = 384;
const MH = 216;

/** A soft multi-octave value-noise tile (cloudy print ground), rendered once per page as a data URL. */
const mottleTile = (seed: number): string => {
  const key = String(seed);
  if (mottleCache[key]) return mottleCache[key];
  if (typeof document === 'undefined') return '';
  const c = document.createElement('canvas');
  c.width = MW;
  c.height = MH;
  const ctx = c.getContext('2d');
  if (!ctx) return '';
  const img = ctx.createImageData(MW, MH);
  const grid = (cell: number, s: number) => {
    const gw = Math.ceil(MW / cell) + 2;
    const gh = Math.ceil(MH / cell) + 2;
    const g = new Float32Array(gw * gh);
    for (let i = 0; i < g.length; i++) g[i] = hash01(i * 1.37 + s * 17.1);
    return {g, gw, cell};
  };
  const octaves = [grid(54, seed), grid(22, seed + 3), grid(9, seed + 7), grid(3, seed + 11)];
  const weights = [0.5, 0.28, 0.14, 0.08];
  const sm = (t: number) => t * t * (3 - 2 * t);
  for (let y = 0; y < MH; y++) {
    for (let x = 0; x < MW; x++) {
      let v = 0;
      octaves.forEach(({g, gw, cell}, k) => {
        const fx = x / cell;
        const fy = y / cell;
        const ix = Math.floor(fx);
        const iy = Math.floor(fy);
        const tx = sm(fx - ix);
        const ty = sm(fy - iy);
        const a = g[iy * gw + ix];
        const b = g[iy * gw + ix + 1];
        const cc = g[(iy + 1) * gw + ix];
        const d = g[(iy + 1) * gw + ix + 1];
        v += weights[k] * (a + (b - a) * tx + (cc - a) * ty + (a - b - cc + d) * tx * ty);
      });
      const o = (y * MW + x) * 4;
      const val = Math.round(Math.max(0, Math.min(255, 128 + (v - 0.5) * 190)));
      img.data[o] = val;
      img.data[o + 1] = val;
      img.data[o + 2] = val;
      img.data[o + 3] = 255;
    }
  }
  ctx.putImageData(img, 0, 0);
  mottleCache[key] = c.toDataURL('image/png');
  return mottleCache[key];
};

// ---------------------------------------------------------------- backdrop

export type StageTone = 'ink' | 'accent';

const groundOf = (st: StageTokens, tone: StageTone) =>
  tone === 'accent'
    ? {base: st.accentDeep, lift: mix(st.accentDeep, st.accent, 0.55), edge: mix(st.accentDeep, '#000000', 0.38), ghost: mix(st.accentDeep, '#000000', 0.16)}
    : {base: st.base, lift: st.lift, edge: mix(st.base, '#000000', 0.55), ghost: mix(st.base, st.secondary, 0.04)};

/**
 * The Stage set. `tone="accent"` is the full-bleed accent field (hero numbers, chapter cards).
 * `ghost` is a huge word set in the display face just above the ground (the scene's subject, ~5% contrast).
 * In transparent mode (composited over footage) the ground is skipped and only the children are drawn.
 */
export const StageBackdrop: React.FC<{
  duration: number;
  tone?: StageTone;
  ghost?: string | null;
  seed?: number;
  /** light pool centre in % (where the subject stands) */
  light?: {x: number; y: number};
  /** v2.7: the objects keep still (no micro creep): a scene that moves its own camera and must meet the next frame-exact */
  still?: boolean;
  children?: React.ReactNode;
}> = ({duration, tone = 'ink', ghost, seed = 7, light: light0 = {x: 50, y: 40}, still = false, children}) => {
  const st = useStage();
  const {u, width, height, texture, fps} = useTheme();
  let light = light0;
  const transparent = useTransparent();
  const frame = useCurrentFrame();
  // v2.6: inside a continuous-camera world the world draws the set once under every scene
  const inWorld = useInWorld();
  const micro = useMicro();
  if (transparent || inWorld) return <AbsoluteFill>{children}</AbsoluteFill>;
  const g = groundOf(st, tone);
  const t = st.drift ? interpolate(frame, [0, Math.max(1, duration)], [0, 1]) : 0;
  const dir = hash01(seed) > 0.5 ? 1 : -1;
  // parallax: far texture drifts least, ledger rules a little more, dust most
  const farX = dir * -14 * t * u;
  const farY = -6 * t * u;
  const ruleY = -18 * t * u;
  const tile = mottleTile(seed % 5);
  // v2.6 house micro-motion: the key light wanders a little and the objects creep toward the camera, so a held
  // scene is never dead still (a slow push of ~1%, well under cut-QC's document-hold threshold)
  if (micro) {
    const secs = frame / fps;
    light = {x: light.x + 2.2 * Math.sin((secs / 9) * Math.PI * 2 + seed), y: light.y + 1.4 * Math.cos((secs / 11) * Math.PI * 2 + seed * 0.7)};
  }
  const creep = micro && !still ? interpolate(frame, [0, Math.max(1, duration)], [0, 1], {extrapolateRight: 'clamp'}) : 0;
  const objects = micro && !still ? (
    <AbsoluteFill style={{transform: `translate(${dir * 8 * creep * u}px, ${-4 * creep * u}px) scale(${1 + 0.012 * creep})`, transformOrigin: `${light.x}% ${light.y}%`}}>
      {children}
    </AbsoluteFill>
  ) : (
    children
  );
  const step = 46 * u;
  const rules = Math.ceil(height / step) + 2;
  return (
    <AbsoluteFill style={{backgroundColor: g.base, overflow: 'hidden'}}>
      {/* key light */}
      <AbsoluteFill
        style={{
          background: `radial-gradient(ellipse 62% 70% at ${light.x}% ${light.y}%, ${alpha(g.lift, 0.95)} 0%, ${alpha(g.lift, 0.35)} 38%, ${alpha(g.base, 0)} 78%)`,
        }}
      />
      {/* mottled print texture (far layer) */}
      {tile ? (
        <img
          src={tile}
          style={{
            position: 'absolute',
            left: -0.06 * width,
            top: -0.06 * height,
            width: 1.12 * width,
            height: 1.12 * height,
            transform: `translate(${farX}px, ${farY}px)`,
            mixBlendMode: 'soft-light',
            opacity: tone === 'accent' ? 0.42 : 0.55,
            filter: 'blur(1px)',
          }}
        />
      ) : null}
      {/* ledger rules: the house motif, barely there */}
      {st.texture === 'ledger' ? (
        <svg width={width} height={height} style={{position: 'absolute', inset: 0, transform: `translateY(${ruleY}px)`}}>
          {Array.from({length: rules}).map((_, i) => (
            <line key={i} x1={0} x2={width} y1={i * step + 20 * u} y2={i * step + 20 * u}
              stroke={alpha(tone === 'accent' ? '#000000' : st.secondary, tone === 'accent' ? 0.05 : 0.028)} strokeWidth={1.2 * u} />
          ))}
          {[0.078, 0.0815].map((x, k) => (
            <line key={`m${k}`} x1={x * width} x2={x * width} y1={-40 * u} y2={height + 40 * u}
              stroke={alpha(tone === 'accent' ? '#000000' : st.accent, k === 0 ? 0.1 : 0.06)} strokeWidth={(k === 0 ? 1.6 : 1) * u} />
          ))}
          {[0.74, 0.86].map((x, k) => (
            <line key={`c${k}`} x1={x * width} x2={x * width} y1={-40 * u} y2={height + 40 * u}
              stroke={alpha(tone === 'accent' ? '#000000' : st.secondary, tone === 'accent' ? 0.04 : 0.022)} strokeWidth={1 * u} />
          ))}
        </svg>
      ) : null}
      {/* ghost word */}
      {ghost ? <GhostWord text={ghost} color={g.ghost} duration={duration} seed={seed} /> : null}
      <Dust seed={seed} tone={tone} />
      {/* vignette */}
      <AbsoluteFill
        style={{
          pointerEvents: 'none',
          background: `radial-gradient(ellipse 85% 80% at 50% 46%, ${alpha(g.edge, 0)} 50%, ${alpha(g.edge, 0.55)} 88%, ${alpha(g.edge, 0.85)} 100%)`,
        }}
      />
      {objects}
      {/* the stage's own grain when the plan has no global finishing layer */}
      {texture ? null : <FastGrain opacity={st.grain} />}
    </AbsoluteFill>
  );
};

/** The ghost word's room (1080p px): the frame less 96px margins and its 40px drift each side. */
export const GHOST = {room: 1920 - 2 * 96 - 2 * 40, max: 420};
/** The ghost word's size: fitted whole into GHOST.room (fit(text, max) measures). Exported for the test. */
export const ghostSize = (word: string, fit: (w: string, max: number) => number): number => Math.min(GHOST.max, fit(word, GHOST.max) * 0.97);

const GhostWord: React.FC<{text: string; color: string; duration: number; seed: number}> = ({text, color, duration, seed}) => {
  const st = useStage();
  const {u} = useTheme();
  const frame = useCurrentFrame();
  const x = interpolate(frame, [0, Math.max(1, duration)], [0, (hash01(seed + 2) > 0.5 ? 1 : -1) * 40]);
  const word = text.toUpperCase();
  // whole inside the frame, drift included: the estimate (2100 / 0.78 per char) set 'GOLDMAN SACHS' 2040px wide, cut
  // by both edges ('GOLDMAN SACH', ep01 s08), the '$USPENDED' cut-word class
  const size = ghostSize(word, (w, max) => fitSize(w, st.display, GHOST.room, max, 400));
  return (
    <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center', pointerEvents: 'none'}}>
      <div
        data-qc="dressing"
        style={{
          fontFamily: st.display,
          fontSize: size * u,
          lineHeight: 1,
          color,
          whiteSpace: 'nowrap',
          letterSpacing: '-0.02em',
          transform: `translate(${x * u}px, ${-20 * u}px)`,
        }}
      >
        {word}
      </div>
    </AbsoluteFill>
  );
};

/** Slow drifting specks (the nearest parallax layer). */
const Dust: React.FC<{seed: number; tone: StageTone}> = ({seed, tone}) => {
  const st = useStage();
  const {u, fps} = useTheme();
  const frame = useCurrentFrame();
  if (!st.drift) return null;
  const secs = frame / fps;
  const n = 34;
  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      {Array.from({length: n}).map((_, i) => {
        const h = (k: number) => hash01(seed * 31 + i * 7.13 + k);
        const big = h(1) > 0.86;
        const size = big ? 5 + h(2) * 6 : 1.4 + h(2) * 2.2;
        const x = h(3) * 1920 + Math.sin(secs * 0.4 + h(4) * 6) * 10 + secs * (4 + h(5) * 6);
        const y = h(6) * 1080 - secs * (6 + h(7) * 10);
        const op = (big ? 0.05 : 0.08 + h(8) * 0.16) * (tone === 'accent' ? 0.7 : 1);
        return (
          <div
            key={i}
            style={{
              position: 'absolute',
              left: (((x % 1960) + 1960) % 1960 - 20) * u,
              top: (((y % 1120) + 1120) % 1120 - 20) * u,
              width: size * u,
              height: size * u,
              borderRadius: '50%',
              background: st.secondary,
              opacity: op,
              filter: big ? `blur(${2.5 * u}px)` : undefined,
            }}
          />
        );
      })}
    </AbsoluteFill>
  );
};

// ---------------------------------------------------------------- chrome: chapter tag + channel bug

/** The chapter tag's type (1080p px): read on a phone (was 17). */
export const CHAPTER_TAG_PX = 22;

/** Small chapter tag, top-left: an accent number box and the chapter name in tracked caps. */
export const ChapterTag: React.FC<{number?: number | string | null; label: string; tone?: StageTone; opacity?: number}> = ({
  number,
  label,
  tone = 'ink',
  opacity = 1,
}) => {
  const st = useStage();
  const {u} = useTheme();
  const n = number === undefined || number === null || number === '' ? null : String(number).padStart(2, '0');
  // an empty label draws no empty box (and no label and no number draws nothing)
  const text = String(label ?? '').trim();
  if (!n && !text) return null;
  return (
    <div
      style={{
        position: 'absolute',
        left: 40 * u,
        top: 34 * u,
        display: 'flex',
        alignItems: 'stretch',
        opacity,
        fontFamily: st.label,
        fontWeight: 700,
        fontSize: CHAPTER_TAG_PX * u,
        letterSpacing: '0.18em',
        textTransform: 'uppercase',
        lineHeight: 1,
        boxShadow: `0 ${3 * u}px ${10 * u}px rgba(0,0,0,0.35)`,
      }}
    >
      {n ? (
        <div style={{background: tone === 'accent' ? st.base : st.accent, color: st.secondary, padding: `${7 * u}px ${9 * u}px`, letterSpacing: '0.08em'}}>
          {n}
        </div>
      ) : null}
      {text ? (
        <div style={{background: alpha(tone === 'accent' ? st.base : '#000000', tone === 'accent' ? 0.3 : 0.42), color: st.secondary,
          padding: `${7 * u}px ${12 * u}px ${7 * u}px ${12 * u}px`, border: `${1 * u}px solid ${alpha(st.secondary, 0.14)}`}}>
          {text}
        </div>
      ) : null}
    </div>
  );
};

/** Tiny channel bug, bottom-right: an accent tick and the channel name. */
export const StageBug: React.FC<{text: string; opacity?: number}> = ({text, opacity = 1}) => {
  const st = useStage();
  const {u} = useTheme();
  return (
    <div
      style={{
        position: 'absolute',
        right: 40 * u,
        bottom: 30 * u,
        display: 'flex',
        alignItems: 'center',
        gap: 8 * u,
        opacity: 0.78 * opacity,
        fontFamily: st.label,
        fontWeight: 700,
        fontSize: 16 * u,
        letterSpacing: '0.04em',
        color: st.secondary,
        filter: `drop-shadow(0 ${1 * u}px ${3 * u}px rgba(0,0,0,0.6))`,
      }}
    >
      <div style={{width: 7 * u, height: 7 * u, background: st.accent, transform: 'rotate(45deg)'}} />
      <span style={{fontFamily: st.serif, fontStyle: 'italic', fontWeight: 400, fontSize: 17 * u, opacity: 0.8}}>by</span>
      <span>{text}</span>
    </div>
  );
};
