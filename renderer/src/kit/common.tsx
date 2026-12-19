import React, {useId} from 'react';
import {
  AbsoluteFill,
  Easing,
  Img,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
} from 'remotion';
import {useTransparent} from './sync';
import {paperColours, useTheme} from './theme';
import {StageBackdrop} from './stage/Stage';
import {arrive, useArrival} from '../motion/context';

// ---------------------------------------------------------------- helpers

export const resolveSrc = (src: string): string =>
  /^(https?:|data:|blob:)/.test(src) ? src : staticFile(src.replace(/^\/+/, ''));

/** Relative luminance 0..1 of a #hex colour (0.5 if unparseable). */
export const luminance = (color: string): number => {
  const m = /^#([0-9a-f]{6}|[0-9a-f]{3})\b/i.exec(color.trim());
  if (!m) return 0.5;
  let h = m[1];
  if (h.length === 3) h = h.split('').map((c) => c + c).join('');
  const ch = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16) / 255);
  const f = (c: number) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
  return 0.2126 * f(ch[0]) + 0.7152 * f(ch[1]) + 0.0722 * f(ch[2]);
};

export const alpha = (color: string, a: number): string => {
  const hex = color.trim();
  const m = /^#([0-9a-f]{3}|[0-9a-f]{6}|[0-9a-f]{8})$/i.exec(hex);
  if (!m) return color;
  let h = m[1];
  if (h.length === 3) h = h.split('').map((c) => c + c).join('');
  const r = parseInt(h.slice(0, 2), 16);
  const g = parseInt(h.slice(2, 4), 16);
  const b = parseInt(h.slice(4, 6), 16);
  return `rgba(${r},${g},${b},${a})`;
};

export const safeId = (raw: string): string => raw.replace(/[^a-zA-Z0-9_-]/g, '');
export const useSafeId = (prefix: string): string => `${prefix}${safeId(useId())}`;

export const num = (v: unknown, fallback = 0): number => {
  const n = typeof v === 'number' ? v : typeof v === 'string' ? parseFloat(v) : NaN;
  return Number.isFinite(n) ? n : fallback;
};

export const str = (v: unknown, fallback = ''): string =>
  v === null || v === undefined ? fallback : String(v);

export const formatNumber = (
  value: number,
  decimals = 0,
  prefix = '',
  suffix = '',
  /** a count running up to this final value: while the final value keeps its unit, so does every step of the count
   *  ("$0.2B .. $2.4B", never "$228M" wider than the frame on its way to "$2.4B") */
  countTo?: number,
): string => {
  // v2.1: never "0.09M" or "0M": a fraction of a unit steps down (0.09M -> 90K), zero drops the unit
  const DOWN: Record<string, string> = {T: 'B', B: 'M', M: 'K'};
  const keepUnit = countTo !== undefined && Math.abs(countTo) >= 1;
  if (keepUnit) {
    // the count keeps the final value's unit
  } else if (value === 0 && DOWN[suffix]) suffix = '';
  else if (DOWN[suffix] && Math.abs(value) < 1) {
    value *= 1000;
    suffix = DOWN[suffix];
    decimals = Math.max(0, decimals - 3);
  }
  const sign = value < 0 ? '-' : '';
  const body = Math.abs(value).toLocaleString('en-US', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
  return `${sign}${prefix}${body}${suffix}`;
};

/** Decimal places present in a number literal (so 2.75 counts up as 2.75, not 3). */
export const decimalsOf = (n: number): number => {
  const s = String(n);
  const i = s.indexOf('.');
  return i < 0 ? 0 : Math.min(3, s.length - i - 1);
};

/**
 * v2.4: approximate rendered width (in the caller's units) of `text` at `size`. Advance widths are
 * taken from the vendored Fraunces 600 / Libre Franklin metrics; good to ~5% for figures and short
 * labels, which is all the kit needs to fit a number to the frame or reserve room for a value label.
 */
export const estWidth = (text: string, size: number, kind: 'serif' | 'sans' = 'serif'): number => {
  const serif = kind === 'serif';
  let w = 0;
  for (const ch of text) {
    if (/[0-9]/.test(ch)) w += serif ? 0.6 : 0.66;
    else if (ch === '.' || ch === ',' || ch === "'" || ch === ':') w += 0.27;
    else if (ch === ' ' || ch === '\u00a0') w += 0.22;
    else if (ch === '%') w += serif ? 0.8 : 0.93;
    else if (ch === '$' || ch === '~' || ch === '€' || ch === '£') w += 0.62;
    else if (ch === '-' || ch === '−' || ch === '(' || ch === ')') w += 0.4;
    else if (ch === 'M' || ch === 'W' || ch === 'm' || ch === 'w') w += 0.92;
    else if (/[A-Z]/.test(ch)) w += serif ? 0.71 : 0.68;
    else if (/[a-z]/.test(ch)) w += serif ? 0.52 : 0.5;
    else w += 0.6;
  }
  return w * size;
};

/** v2.4: words greedily wrapped to `maxW` at `size`: the number of lines a label will take. */
/** A short name set as one unit: no break around '&' or before 'Co.'/'Inc.' (a balanced wrap split "Ira Haupt &
 * / Co." on a timeline). The no-break spaces it puts in are kept whole by estLines, which splits on plain spaces. */
export const glueName = (text: string): string =>
  text.replace(/\s+&\s+/g, '\u00a0&\u00a0').replace(/\s+(Co\.|Inc\.|Corp\.|Ltd\.|Jr\.|Sr\.|Bros\.)/g, '\u00a0$1');

export const estLines = (text: string, size: number, maxW: number, kind: 'serif' | 'sans' = 'sans'): number => {
  const words = text.split(/[ \t\n\r]+/).filter(Boolean);
  if (!words.length) return 0;
  let lines = 1;
  let cur = 0;
  const space = 0.22 * size;
  for (const w of words) {
    const ww = estWidth(w, size, kind);
    if (cur > 0 && cur + space + ww > maxW) {
      lines += 1;
      cur = ww;
    } else cur += (cur > 0 ? space : 0) + ww;
  }
  return lines;
};

export const easeOut = Easing.bezier(0.16, 1, 0.3, 1); // expo-like
export const easeInOut = Easing.bezier(0.65, 0, 0.35, 1);

/** 0..1 progress between two frames with an ease. */
export const progress = (
  frame: number,
  start: number,
  duration: number,
  ease: (t: number) => number = easeOut,
): number =>
  interpolate(frame, [start, start + Math.max(1, duration)], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: ease,
  });

/** Critically-damped spring that starts at `delay` frames. */
export const useEnter = (delay = 0, durationInFrames?: number): number => {
  const frame = useCurrentFrame();
  const {fps} = useTheme();
  const a = useArrival();
  return spring({
    frame: frame - arrive(delay, a),
    fps,
    config: {damping: 200, mass: 0.9, stiffness: 110},
    durationInFrames,
  });
};

/** v2.4: a fast (8-frame) expo entrance so a cut never lands on an empty card. */
export const useQuick = (delay = 0, length = 8): number => progress(useCurrentFrame(), arrive(delay, useArrival()), length, easeOut);

// ---------------------------------------------------------------- primitives

/** Fade + rise entrance. */
export const Rise: React.FC<{
  delay?: number;
  distance?: number;
  children: React.ReactNode;
  style?: React.CSSProperties;
}> = ({delay = 0, distance = 28, children, style}) => {
  const {u} = useTheme();
  const p = useEnter(delay);
  return (
    <div
      style={{
        opacity: p,
        transform: `translateY(${(1 - p) * distance * u}px)`,
        ...style,
      }}
    >
      {children}
    </div>
  );
};

/** The cut floor. A component's main content (labels, nodes, bars, names) is readable on the cut frame. Only emphasis
 *  animates in from nothing: rings, highlights, the growing part of a bar, the flow along a pipe. Charts that opened on
 *  an empty frame (ep01 bar chart, timeline, money pipe, portrait) read as a blank cut on a phone. */
export const CUT_FLOOR = 0.55;
/** An entrance progress (0..1) lifted onto the cut floor: CUT_FLOOR on the cut frame, 1 once settled. */
export const cutFloor = (p: number, floor = CUT_FLOOR): number => floor + (1 - floor) * Math.max(0, Math.min(1, p));
/** Opacity of a ghost: a final shape (a bar's full length) drawn faintly from the cut while the solid one grows in. */
export const GHOST_ALPHA = 0.3;

/** Text revealed word by word from behind a mask (editorial title feel). */
/** Opacity of a quick-revealed word on its first frame. */
export const WORD_CUT_FLOOR = 0.45;

export const WordReveal: React.FC<{
  text: string;
  delay?: number;
  stagger?: number;
  style?: React.CSSProperties;
  /** v2.4: words arrive in 8 frames on an expo ease (readable by frame ~3) instead of a slow spring. */
  quick?: boolean;
}> = ({text, delay = 0, stagger = 3, style, quick = false}) => {
  const frame = useCurrentFrame();
  const {fps} = useTheme();
  const words = text.split(/\s+/).filter(Boolean);
  return (
    <span style={style}>
      {words.map((w, i) => {
        const p = quick
          ? progress(frame, delay + i * stagger, 8, easeOut)
          : spring({
              frame: frame - delay - i * stagger,
              fps,
              config: {damping: 200, stiffness: 120},
            });
        // whole words: each word fades and settles a short way, never rising out of a clipping mask (a word
        // half-risen read as clipped letters on the cut: "$39M of rec..." salad_back u106, "New York" u015). A quick
        // reveal (chart titles) is on the cut frame at WORD_CUT_FLOOR, so a hard cut never lands on an empty card.
        const floor = quick ? WORD_CUT_FLOOR : 0;
        return (
          <span
            key={i}
            style={{
              display: 'inline-block',
              transform: `translateY(${(1 - p) * 0.18}em)`,
              opacity: floor + (1 - floor) * interpolate(p, [0, 0.5, 1], [0, 1, 1]),
              whiteSpace: 'pre',
            }}
          >
            {w}
            {i < words.length - 1 ? ' ' : ''}
          </span>
        );
      })}
    </span>
  );
};

export const Kicker: React.FC<{
  text: string;
  delay?: number;
  color?: string;
  style?: React.CSSProperties;
  /** v2.4: fast entrance (see useQuick). */
  quick?: boolean;
}> = ({text, delay = 0, color, style, quick = false}) => {
  const {palette, type, u} = useTheme();
  const spring = useEnter(delay);
  const fast = useQuick(delay);
  const p = quick ? fast : spring;
  return (
    <div
      style={{
        fontFamily: type.label ?? type.body,
        // v2.4: 30 px (was 25/22): a kicker must survive a phone screen
        fontSize: (type.label ? 30 : 27) * u,
        fontWeight: type.label ? 700 : 600,
        letterSpacing: `${0.18 * p}em`,
        textTransform: 'uppercase',
        color: color ?? palette.accent,
        opacity: cutFloor(p), // the cut floor: a kicker is on the cut frame
        whiteSpace: 'nowrap',
        ...style,
      }}
    >
      {text}
    </div>
  );
};

/** Hairline rule that draws from one side. */
export const Rule: React.FC<{
  width: number;
  delay?: number;
  color?: string;
  thickness?: number;
  origin?: 'left' | 'center' | 'right';
  style?: React.CSSProperties;
}> = ({width, delay = 0, color, thickness = 2, origin = 'left', style}) => {
  const {palette, u} = useTheme();
  const frame = useCurrentFrame();
  const p = progress(frame, delay, 24, easeInOut);
  return (
    <div
      style={{
        width: width * u,
        height: thickness * u,
        background: color ?? palette.accent,
        transform: `scaleX(${p})`,
        transformOrigin: origin,
        ...style,
      }}
    />
  );
};

/** Source / footnote line used at the bottom-left of charts. */
export const SourceNote: React.FC<{text?: string; delay?: number}> = ({
  text,
  delay = 30,
}) => {
  const {palette, type, u} = useTheme();
  const p = useEnter(delay);
  if (!text) return null;
  return (
    <div
      style={{
        position: 'absolute',
        left: 140 * u,
        bottom: 40 * u,
        fontFamily: type.label ?? type.body,
        fontSize: (type.label ? 24 : 22) * u,
        letterSpacing: type.label ? '0.06em' : '0.02em',
        textTransform: type.label ? 'uppercase' : undefined,
        color: palette.muted,
        opacity: p * 0.9,
      }}
    >
      {text}
    </div>
  );
};

// ---------------------------------------------------------------- texture

export const Grain: React.FC<{opacity?: number}> = ({opacity = 0.07}) => {
  const frame = useCurrentFrame();
  const id = useSafeId('grain');
  // New grain every 2 frames; seed derives from frame so renders are deterministic.
  const seed = Math.floor(frame / 2) % 97;
  return (
    <AbsoluteFill style={{pointerEvents: 'none', mixBlendMode: 'overlay', opacity}}>
      <svg width="100%" height="100%">
        <filter id={id} x="0" y="0" width="100%" height="100%" colorInterpolationFilters="sRGB">
          <feTurbulence
            type="fractalNoise"
            baseFrequency="0.85"
            numOctaves={2}
            seed={seed}
            stitchTiles="stitch"
          />
          <feColorMatrix type="saturate" values="0" />
        </filter>
        <rect width="100%" height="100%" filter={`url(#${id})`} />
      </svg>
    </AbsoluteFill>
  );
};

export const Vignette: React.FC<{strength?: number}> = ({strength = 0.55}) => (
  <AbsoluteFill
    style={{
      pointerEvents: 'none',
      background: `radial-gradient(ellipse 75% 70% at 50% 48%, rgba(0,0,0,0) 55%, rgba(0,0,0,${strength}) 100%)`,
    }}
  />
);

/**
 * Standard kit backdrop: palette background with a soft light lift, optional
 * image (heavily scrimmed, slow drift) and grain + vignette on top of children.
 *
 * v1.1 compositing: when the component is drawn over footage (beat `backdrop` or a
 * graphic overlay) the background, lift and image are skipped and only a soft scrim is
 * drawn, so the footage shows through. When the plan has a global `texture`, the kit's
 * own grain and vignette are skipped (the global layer provides them).
 */
export const Backdrop: React.FC<{
  image?: string;
  imageOpacity?: number;
  lift?: {x: number; y: number};
  duration: number;
  children: React.ReactNode;
}> = ({image, imageOpacity = 0.35, lift = {x: 50, y: 42}, duration, children}) => {
  const {palette, texture, paper, onStage} = useTheme();
  const transparent = useTransparent();
  const frame = useCurrentFrame();
  const drift = interpolate(frame, [0, Math.max(1, duration)], [1.04, 1.1]);
  // v2.5: on the Stage, every full-screen kit graphic is set on the stage (never a flat or paper ground)
  if (onStage && !transparent) return <StageBackdrop duration={duration} light={lift}>{children}</StageBackdrop>;
  if (paper && !transparent) return <PaperPage duration={duration}>{children}</PaperPage>;
  if (transparent) {
    return (
      <AbsoluteFill style={{overflow: 'hidden'}}>
        <Scrim lift={lift} />
        {children}
        {texture ? null : <Grain />}
      </AbsoluteFill>
    );
  }
  return (
    <AbsoluteFill style={{backgroundColor: palette.background, overflow: 'hidden'}}>
      <AbsoluteFill
        style={{
          background: `radial-gradient(ellipse 70% 65% at ${lift.x}% ${lift.y}%, ${alpha(
            palette.surface,
            0.95,
          )} 0%, ${alpha(palette.background, 0)} 75%)`,
        }}
      />
      {image ? (
        <AbsoluteFill style={{opacity: imageOpacity}}>
          <Img
            src={resolveSrc(image)}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              transform: `scale(${drift})`,
              filter: 'saturate(0.6)',
            }}
          />
          <AbsoluteFill
            style={{
              background: `linear-gradient(180deg, ${alpha(palette.background, 0.2)} 0%, ${alpha(
                palette.background,
                0.85,
              )} 100%)`,
            }}
          />
        </AbsoluteFill>
      ) : null}
      {children}
      {texture ? null : (
        <>
          <Vignette />
          <Grain />
        </>
      )}
    </AbsoluteFill>
  );
};

/**
 * Legibility scrim for graphics composited over footage: a gentle darkening that is
 * strongest where the content sits (top-left header band + the content centre).
 */
export const Scrim: React.FC<{lift?: {x: number; y: number}; strength?: number}> = ({
  lift = {x: 50, y: 50},
  strength = 1,
}) => {
  const {palette} = useTheme();
  return (
    <>
      <AbsoluteFill
        style={{
          background: `radial-gradient(ellipse 80% 75% at ${lift.x}% ${lift.y}%, ${alpha(
            palette.background,
            0.26 * strength,
          )} 0%, ${alpha(palette.background, 0.06 * strength)} 100%)`,
        }}
      />
      <AbsoluteFill
        style={{
          background: `linear-gradient(180deg, ${alpha(palette.background, 0.38 * strength)} 0%, ${alpha(
            palette.background,
            0,
          )} 30%, ${alpha(palette.background, 0)} 72%, ${alpha(palette.background, 0.3 * strength)} 100%)`,
        }}
      />
    </>
  );
};

/** Pick a series/tone color by name or index. */
export const toneColor = (
  palette: ReturnType<typeof useTheme>['palette'],
  tone: unknown,
  fallback: string,
): string => {
  switch (tone) {
    case 'accent':
      return palette.accent;
    case 'accent_2':
    case 'secondary':
      return palette.accent_2;
    case 'negative':
      return palette.negative;
    case 'text':
      return palette.text;
    case 'muted':
      return palette.muted;
    default:
      return typeof tone === 'string' && tone.startsWith('#') ? tone : fallback;
  }
};

/** "Nice" axis ticks (1, 2, 2.5, 5 x 10^n). */
export const niceTicks = (min: number, max: number, count = 5): number[] => {
  if (max === min) max = min + 1;
  const span = max - min;
  const raw = span / count;
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const steps = [1, 2, 2.5, 5, 10];
  const step = mag * (steps.find((s) => s * mag >= raw) ?? 10);
  const start = Math.floor(min / step) * step;
  const end = Math.ceil(max / step) * step;
  const ticks: number[] = [];
  for (let v = start; v <= end + step * 0.001; v += step) ticks.push(Number(v.toFixed(10)));
  return ticks;
};

/** Points of a polyline truncated to fraction `p` of its total length. */
export const partialPolyline = (
  pts: Array<[number, number]>,
  p: number,
): Array<[number, number]> => {
  if (pts.length < 2 || p >= 1) return pts;
  if (p <= 0) return [pts[0]];
  const seg: number[] = [];
  let total = 0;
  for (let i = 1; i < pts.length; i++) {
    const d = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
    seg.push(d);
    total += d;
  }
  let remaining = total * p;
  const out: Array<[number, number]> = [pts[0]];
  for (let i = 1; i < pts.length; i++) {
    const d = seg[i - 1];
    if (remaining >= d) {
      out.push(pts[i]);
      remaining -= d;
    } else {
      const t = d === 0 ? 0 : remaining / d;
      out.push([
        pts[i - 1][0] + (pts[i][0] - pts[i - 1][0]) * t,
        pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * t,
      ]);
      break;
    }
  }
  return out;
};

export const pathFrom = (pts: Array<[number, number]>): string =>
  pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${p[0].toFixed(2)},${p[1].toFixed(2)}`).join(' ');

// ---------------------------------------------------------------- fast grain (v1.1)

let grainTileCache: string | null = null;
const GRAIN_TILE = 320;

/** A seeded white-noise tile rendered once per page into a data URL (deterministic). */
const grainTile = (): string => {
  if (grainTileCache) return grainTileCache;
  if (typeof document === 'undefined') return '';
  const c = document.createElement('canvas');
  c.width = GRAIN_TILE;
  c.height = GRAIN_TILE;
  const ctx = c.getContext('2d');
  if (!ctx) return '';
  const img = ctx.createImageData(GRAIN_TILE, GRAIN_TILE);
  let s = 1234567;
  const rnd = () => {
    s = (Math.imul(s, 1103515245) + 12345) >>> 0;
    return s / 4294967296;
  };
  for (let i = 0; i < img.data.length; i += 4) {
    // Triangular distribution around mid-grey reads more like film than flat noise.
    const v = Math.round(((rnd() + rnd()) / 2) * 255);
    img.data[i] = v;
    img.data[i + 1] = v;
    img.data[i + 2] = v;
    img.data[i + 3] = 255;
  }
  ctx.putImageData(img, 0, 0);
  grainTileCache = c.toDataURL('image/png');
  return grainTileCache;
};

/**
 * Animated film grain for the v1.1 texture layer: one pre-rendered noise tile, re-offset
 * every 2 frames (seeded by the frame, so renders stay deterministic). Much cheaper than a
 * full-frame feTurbulence per frame.
 */
export const FastGrain: React.FC<{opacity: number}> = ({opacity}) => {
  const frame = useCurrentFrame();
  const tile = grainTile();
  if (!tile || opacity <= 0) return null;
  const k = Math.floor(frame / 2);
  const h = (n: number) => {
    const x = Math.sin(n * 127.1 + 311.7) * 43758.5453;
    return x - Math.floor(x);
  };
  const ox = Math.floor(h(k) * GRAIN_TILE);
  const oy = Math.floor(h(k + 71) * GRAIN_TILE);
  return (
    <AbsoluteFill
      style={{
        pointerEvents: 'none',
        mixBlendMode: 'overlay',
        opacity,
        backgroundImage: `url(${tile})`,
        backgroundRepeat: 'repeat',
        backgroundPosition: `${ox}px ${oy}px`,
        imageRendering: 'pixelated',
      }}
    />
  );
};

// ---------------------------------------------------------------- v1.9 brand: paper page + pen

/**
 * The brand's paper page: warm stock, ledger rules, a red margin line, fibre grain and a soft
 * warm falloff at the edges. Static apart from a very slow drift of the rules (the page breathes,
 * it never swims).
 */
export const PaperPage: React.FC<{duration: number; children: React.ReactNode}> = ({duration, children}) => {
  const {brand, u, width, height} = useTheme();
  const frame = useCurrentFrame();
  const c = paperColours(brand);
  const fibreId = useSafeId('fibre');
  if (brand?.page === 'rag') {
    // v2.1 rag stock: no ruled lines, no margin. Cloudy formation and long fibres from an SVG
    // turbulence field (static: paper does not move), a warm deckle falloff, and fine grain.
    return (
      <AbsoluteFill style={{backgroundColor: c.paper, overflow: 'hidden'}}>
        <svg width={width} height={height} style={{position: 'absolute', inset: 0}}>
          <filter id={fibreId} x="0" y="0" width="100%" height="100%">
            <feTurbulence type="fractalNoise" baseFrequency={`${0.9 / u} ${0.012 / u}`} numOctaves={3} seed={11} result="f" />
            <feColorMatrix in="f" type="matrix" values="0 0 0 0 0.35  0 0 0 0 0.27  0 0 0 0 0.16  0 0 0 0.10 0" result="fibres" />
            <feTurbulence type="fractalNoise" baseFrequency={0.006 / u} numOctaves={4} seed={3} result="c" />
            <feColorMatrix in="c" type="matrix" values="0 0 0 0 0.45  0 0 0 0 0.36  0 0 0 0 0.22  0 0 0 0.16 0" result="cloud" />
            <feMerge><feMergeNode in="cloud" /><feMergeNode in="fibres" /></feMerge>
          </filter>
          <rect width={width} height={height} filter={`url(#${fibreId})`} />
        </svg>
        <AbsoluteFill
          style={{background: `radial-gradient(ellipse 75% 70% at 46% 44%, ${alpha(c.surface, 0.55)} 0%, ${alpha(c.paper, 0)} 70%)`}}
        />
        {children}
        <AbsoluteFill
          style={{
            pointerEvents: 'none',
            background: `radial-gradient(ellipse 90% 85% at 50% 48%, rgba(60,40,15,0) 55%, rgba(60,40,15,0.22) 100%)`,
          }}
        />
        <Grain opacity={0.06} />
      </AbsoluteFill>
    );
  }
  const shift = interpolate(frame, [0, Math.max(1, duration)], [0, -10]) * u;
  const step = 54 * u;
  const rules = Math.ceil(height / step) + 2;
  const marginX = 150 * u;
  return (
    <AbsoluteFill style={{backgroundColor: c.paper, overflow: 'hidden'}}>
      <AbsoluteFill
        style={{
          background: `radial-gradient(ellipse 70% 70% at 48% 42%, ${alpha(c.surface, 0.9)} 0%, ${alpha(c.paper, 0)} 72%)`,
        }}
      />
      <svg width={width} height={height} style={{position: 'absolute', inset: 0}}>
        {Array.from({length: rules}).map((_, i) => (
          <line key={i} x1={0} x2={width} y1={i * step + shift + 30 * u} y2={i * step + shift + 30 * u}
            stroke={alpha(c.rule, 0.55)} strokeWidth={1.2 * u} />
        ))}
        <line x1={marginX} x2={marginX} y1={0} y2={height} stroke={alpha(c.margin, 0.55)} strokeWidth={2 * u} />
        <line x1={marginX + 7 * u} x2={marginX + 7 * u} y1={0} y2={height} stroke={alpha(c.margin, 0.35)} strokeWidth={1.2 * u} />
      </svg>
      {children}
      <AbsoluteFill
        style={{
          pointerEvents: 'none',
          background: `radial-gradient(ellipse 85% 80% at 50% 48%, rgba(70,50,20,0) 60%, rgba(70,50,20,0.16) 100%)`,
        }}
      />
      <Grain opacity={0.1} />
    </AbsoluteFill>
  );
};

/**
 * v2.1 plate: an archival picture printed onto the paper page (multiply, so engraved ink sits in the
 * stock and the paper shows through the highlights), framed by a thin double rule, pushing in slowly.
 * Box in 1920x1080 units.
 */
export const Plate: React.FC<{src: string; x: number; y: number; w: number; h: number; duration: number;
  delay?: number; focusX?: number; focusY?: number}> = ({src, x, y, w, h, duration, delay = 4, focusX = 50, focusY = 45}) => {
  const {u, brand} = useTheme();
  const frame = useCurrentFrame();
  const c = paperColours(brand);
  const p = progress(frame, delay, 18, easeOut);
  const push = interpolate(frame, [0, Math.max(1, duration)], [1.02, 1.1]);
  return (
    <div style={{position: 'absolute', left: x * u, top: y * u, width: w * u, height: h * u, opacity: p}}>
      <div style={{position: 'absolute', inset: 0, overflow: 'hidden', mixBlendMode: 'multiply'}}>
        <Img src={resolveSrc(src)} style={{width: '100%', height: '100%', objectFit: 'cover',
          objectPosition: `${focusX}% ${focusY}%`, transform: `scale(${push})`,
          transformOrigin: `${focusX}% ${focusY}%`, filter: 'grayscale(0.15) contrast(1.08)'}} />
      </div>
      <div style={{position: 'absolute', inset: -14 * u, border: `${1.5 * u}px solid ${alpha(c.ink, 0.75)}`}} />
      <div style={{position: 'absolute', inset: -20 * u, border: `${0.8 * u}px solid ${alpha(c.ink, 0.45)}`}} />
    </div>
  );
};

/** Deterministic wobble so every pen mark looks hand-drawn but renders identically each time. */
const wob = (seed: number, i: number) => {
  const x = Math.sin(seed * 12.9898 + i * 78.233) * 43758.5453;
  return x - Math.floor(x) - 0.5;
};

/** True when the brand wants pen marks on this (paper) graphic. */
export const usePen = (): {on: boolean; colour: string; font: string; italic: boolean} => {
  const {brand, paper} = useTheme();
  const on = Boolean(brand && paper && brand.pen_marks !== false);
  return {on, colour: brand?.pen ?? '#D8452B', font: brand?.hand_font ?? "'Patrick Hand', cursive",
    italic: brand?.note_style === 'italic'};
};

/**
 * A hand-drawn ellipse that draws itself around a figure (SVG units of the 1920x1080 viewBox).
 * About 1.15 turns, the overshoot crossing the start like a real pen circle.
 */
export const PenCircle: React.FC<{cx: number; cy: number; rx: number; ry: number; delay: number; seed?: number;
  colour?: string; width?: number; scaleFree?: boolean}> = ({cx, cy, rx, ry, delay, seed = 3, colour, width = 5, scaleFree}) => {
  const frame = useCurrentFrame();
  const pen = usePen();
  const clipId = useSafeId('penc');
  const p = progress(frame, delay, 16, easeInOut);
  if (p <= 0) return null;
  const n = 48;
  const turns = 1.15;
  const start = -2.2 + wob(seed, 0) * 0.4;
  const pts: [number, number][] = [];
  for (let i = 0; i <= n; i++) {
    const t = start + (i / n) * turns * Math.PI * 2;
    const r = 1 + wob(seed, i) * 0.05 + (i / n) * 0.06;
    pts.push([cx + Math.cos(t) * rx * r, cy + Math.sin(t) * ry * r * (1 + wob(seed, i + 99) * 0.03)]);
  }
  if (scaleFree) {
    // Non-uniformly scaled box (HTML PenMark): dash lengths are unreliable there, so the full
    // stroke is revealed by a growing pie wedge instead.
    const sweep = Math.min(Math.PI * 2 + 0.01, p * turns * Math.PI * 2);
    const R = Math.max(rx, ry) * 3;
    const wedge: [number, number][] = [[cx, cy]];
    for (let a = 0; a <= sweep; a += 0.12) wedge.push([cx + Math.cos(start + a) * R, cy + Math.sin(start + a) * R]);
    wedge.push([cx + Math.cos(start + sweep) * R, cy + Math.sin(start + sweep) * R]);
    return (
      <g>
        <clipPath id={clipId}><path d={`${pathFrom(wedge)} Z`} /></clipPath>
        <path d={pathFrom(pts)} fill="none" stroke={colour ?? pen.colour} strokeWidth={width} strokeLinecap="round"
          strokeLinejoin="round" opacity={0.92} vectorEffect="non-scaling-stroke" clipPath={`url(#${clipId})`} />
      </g>
    );
  }
  return (
    <path d={pathFrom(pts)} fill="none" stroke={colour ?? pen.colour} strokeWidth={width} strokeLinecap="round"
      strokeLinejoin="round" pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - p} opacity={0.92} />
  );
};

/** A quick hand underline (slightly rising, slightly bowed) under a figure. */
export const PenUnderline: React.FC<{x0: number; x1: number; y: number; delay: number; seed?: number; colour?: string;
  width?: number; scaleFree?: boolean; bow?: number}> = ({x0, x1, y, delay, seed = 5, colour, width = 6, scaleFree, bow = 1}) => {
  const frame = useCurrentFrame();
  const pen = usePen();
  const clipId = useSafeId('penu');
  const p = progress(frame, delay, 10, easeOut);
  if (p <= 0) return null;
  const n = 16;
  const pts: [number, number][] = [];
  for (let i = 0; i <= n; i++) {
    const f = i / n;
    pts.push([x0 + (x1 - x0) * f, y + (-f * 8 + Math.sin(f * Math.PI) * 6 + wob(seed, i) * 2.5) * bow]);
  }
  if (scaleFree) {
    const reveal = x0 - 4 + (x1 - x0 + 8) * p;
    return (
      <g>
        <clipPath id={clipId}><rect x={Math.min(x0, x1) - 50} y={y - 200} width={reveal - Math.min(x0, x1) + 50} height={400} /></clipPath>
        <path d={pathFrom(pts)} fill="none" stroke={colour ?? pen.colour} strokeWidth={width} strokeLinecap="round"
          opacity={0.92} vectorEffect="non-scaling-stroke" clipPath={`url(#${clipId})`} />
      </g>
    );
  }
  return (
    <path d={pathFrom(pts)} fill="none" stroke={colour ?? pen.colour} strokeWidth={width} strokeLinecap="round"
      pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - p} opacity={0.92} />
  );
};

/** A short handwritten note beside a pen mark, written in after the mark lands. */
export const PenNote: React.FC<{x: number; y: number; text?: string | null; delay: number; anchor?: 'start' | 'end';
  rotate?: number; size?: number}> = ({x, y, text, delay, anchor = 'start', rotate = -4, size = 46}) => {
  const frame = useCurrentFrame();
  const pen = usePen();
  if (!text || !pen.on) return null;
  const chars = text.length;
  const p = progress(frame, delay, Math.max(8, chars * 1.1), (t) => t);
  const shown = text.slice(0, Math.ceil(chars * p));
  return (
    <text x={x} y={y} textAnchor={anchor} fontFamily={pen.font} fontSize={pen.italic ? size * 0.82 : size}
      fill={pen.colour} fontStyle={pen.italic ? 'italic' : undefined} fontWeight={pen.italic ? 600 : undefined}
      transform={`rotate(${rotate} ${x} ${y})`} opacity={p > 0 ? 0.95 : 0}>
      {shown}
    </text>
  );
};

/**
 * Pen mark around (circle) or under (underline) an HTML figure, plus an optional handwritten note
 * to its right. A plain pass-through when the brand has no pen marks or the graphic is not on paper.
 */
export const PenMark: React.FC<{
  kind?: 'circle' | 'underline';
  delay: number;
  seed?: number;
  note?: string | null;
  noteSize?: number;
  /** right of the figure (default) or under it, for figures near the frame's right edge */
  noteSide?: 'right' | 'below';
  children: React.ReactNode;
}> = ({kind = 'circle', delay, seed = 7, note, noteSize = 44, noteSide = 'right', children}) => {
  const frame = useCurrentFrame();
  const {u} = useTheme();
  const pen = usePen();
  if (!pen.on) return <>{children}</>;
  const noteP = progress(frame, delay + 14, Math.max(8, (note?.length ?? 0) * 1.1), (t) => t);
  const shown = note ? note.slice(0, Math.ceil(note.length * noteP)) : '';
  return (
    <span style={{position: 'relative', display: 'inline-block'}}>
      {children}
      <svg viewBox="0 0 100 100" preserveAspectRatio="none"
        style={{position: 'absolute', left: '-13%', top: kind === 'circle' ? '-26%' : '0%', width: '126%',
          height: kind === 'circle' ? '152%' : '112%', overflow: 'visible', pointerEvents: 'none'}}>
        {kind === 'circle' ? (
          <PenCircle cx={50} cy={50} rx={48} ry={46} delay={delay} seed={seed} width={5.5 * u} scaleFree />
        ) : (
          <PenUnderline x0={8} x1={94} y={96} delay={delay} seed={seed} width={7 * u} scaleFree bow={0.6} />
        )}
      </svg>
      {note ? (
        <span style={{position: 'absolute', ...(noteSide === 'below'
          ? {left: '-6%', top: kind === 'circle' ? '135%' : '125%'}
          : {left: '112%', top: kind === 'circle' ? '-30%' : '-10%'}), whiteSpace: 'nowrap',
          fontFamily: pen.font, fontSize: (pen.italic ? noteSize * 0.82 : noteSize) * u, color: pen.colour,
          transform: pen.italic ? 'rotate(-2deg)' : 'rotate(-5deg)', fontStyle: pen.italic ? 'italic' : 'normal',
          transformOrigin: 'left center', letterSpacing: 0, fontWeight: pen.italic ? 600 : 400, lineHeight: 1, textAlign: 'left',
          fontVariantNumeric: 'normal'}}>
          {shown}
        </span>
      ) : null}
    </span>
  );
};
