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
import {useTheme} from './theme';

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
): string => {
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
  return spring({
    frame: frame - delay,
    fps,
    config: {damping: 200, mass: 0.9, stiffness: 110},
    durationInFrames,
  });
};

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

/** Text revealed word by word from behind a mask (editorial title feel). */
export const WordReveal: React.FC<{
  text: string;
  delay?: number;
  stagger?: number;
  style?: React.CSSProperties;
}> = ({text, delay = 0, stagger = 3, style}) => {
  const frame = useCurrentFrame();
  const {fps} = useTheme();
  const words = text.split(/\s+/).filter(Boolean);
  return (
    <span style={style}>
      {words.map((w, i) => {
        const p = spring({
          frame: frame - delay - i * stagger,
          fps,
          config: {damping: 200, stiffness: 120},
        });
        return (
          <span
            key={i}
            style={{
              display: 'inline-block',
              overflow: 'hidden',
              verticalAlign: 'top',
              paddingBottom: '0.12em',
              marginBottom: '-0.12em',
            }}
          >
            <span
              style={{
                display: 'inline-block',
                transform: `translateY(${(1 - p) * 105}%)`,
                opacity: interpolate(p, [0, 0.4, 1], [0, 1, 1]),
              }}
            >
              {w}
              {i < words.length - 1 ? ' ' : ''}
            </span>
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
}> = ({text, delay = 0, color, style}) => {
  const {palette, type, u} = useTheme();
  const p = useEnter(delay);
  return (
    <div
      style={{
        fontFamily: type.body,
        fontSize: 22 * u,
        fontWeight: 600,
        letterSpacing: `${0.24 * p}em`,
        textTransform: 'uppercase',
        color: color ?? palette.accent,
        opacity: p,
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
        fontFamily: type.body,
        fontSize: 19 * u,
        letterSpacing: '0.02em',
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
  const {palette, texture} = useTheme();
  const transparent = useTransparent();
  const frame = useCurrentFrame();
  const drift = interpolate(frame, [0, Math.max(1, duration)], [1.04, 1.1]);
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
