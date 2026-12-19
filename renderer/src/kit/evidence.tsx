import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame} from 'remotion';
import {alpha, cutFloor, easeInOut, progress, useEnter, useSafeId} from './common';
import {useTransparent} from './sync';
import {useTheme} from './theme';

// Shared pieces for the evidence components (headline, document, news_card).

export const INK = '#16171A';
export const INK_SOFT = '#3B3D42';
export const INK_MUTED = '#6D6F74';
export const MONO = "'DejaVu Sans Mono', 'Liberation Mono', 'Courier New', monospace";

/** Case-insensitive substring position, or null. */
export const findSpan = (text: string, needle?: string | null): [number, number] | null => {
  if (!needle) return null;
  const i = text.toLowerCase().indexOf(needle.trim().toLowerCase());
  return i < 0 ? null : [i, i + needle.trim().length];
};

/**
 * Text with a highlighter-marker sweep over chars [span[0], span[1]). `p` (0..1) is the
 * sweep progress; it runs through the marked words in reading order, so a highlight that
 * wraps over several lines sweeps line by line like a real pen.
 */
export const MarkedText: React.FC<{
  text: string;
  span: [number, number] | null;
  p: number;
  color: string;
  /** Multiply suits paper; 'normal' suits dark cards. */
  blend?: 'multiply' | 'normal';
  inkOnMark?: string;
}> = ({text, span, p, color, blend = 'multiply', inkOnMark}) => {
  if (!span) return <>{text}</>;
  const [a, b] = span;
  const mid = text.slice(a, b);
  const tokens = mid.match(/\S+\s*/g) ?? [mid];
  const total = mid.length || 1;
  let acc = 0;
  return (
    <>
      {text.slice(0, a)}
      {tokens.map((tok, i) => {
        const t0 = acc / total;
        acc += tok.length;
        const t1 = acc / total;
        const local = Math.max(0, Math.min(1, (p - t0) / Math.max(1e-6, t1 - t0)));
        return (
          <span
            key={i}
            style={{
              backgroundImage: `linear-gradient(${color}, ${color})`,
              backgroundRepeat: 'no-repeat',
              backgroundSize: `${local * 100}% 74%`,
              backgroundPosition: '0 62%',
              mixBlendMode: blend === 'multiply' ? 'multiply' : undefined,
              color: inkOnMark && local > 0.5 ? inkOnMark : undefined,
              boxDecorationBreak: 'clone',
              WebkitBoxDecorationBreak: 'clone',
              borderRadius: '0.08em',
            }}
          >
            {tok}
          </span>
        );
      })}
      {text.slice(b)}
    </>
  );
};

/** Sweep progress for a highlight that starts at `start` (frames). */
export const sweepProgress = (frame: number, start: number, chars: number, fps: number) =>
  progress(frame, start, Math.max(10, Math.min(0.9 * fps, chars * 0.9)), easeInOut);

/**
 * Procedural paper: base colour, fibre mottling (static noise), a soft light falloff and
 * a faint edge darkening. Purely generic stock; no publication design.
 */
export const Paper: React.FC<{color: string; style?: React.CSSProperties; children?: React.ReactNode; grainy?: boolean}> = ({
  color,
  style,
  children,
  grainy = true,
}) => {
  const id = useSafeId('paper');
  return (
    <div style={{position: 'relative', background: color, overflow: 'hidden', ...style}}>
      {grainy ? (
        <svg width="100%" height="100%" style={{position: 'absolute', inset: 0, opacity: 0.5, mixBlendMode: 'multiply'}}>
          <filter id={id} x="0" y="0" width="100%" height="100%">
            <feTurbulence type="fractalNoise" baseFrequency="0.012 0.02" numOctaves={3} seed={7} />
            <feColorMatrix type="matrix" values="0 0 0 0 0.86  0 0 0 0 0.82  0 0 0 0 0.74  0 0 0 -1.1 0.75" />
          </filter>
          <rect width="100%" height="100%" filter={`url(#${id})`} />
        </svg>
      ) : null}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background:
            'radial-gradient(ellipse 90% 80% at 40% 30%, rgba(255,255,255,0.18) 0%, rgba(255,255,255,0) 60%), linear-gradient(180deg, rgba(0,0,0,0) 70%, rgba(0,0,0,0.06) 100%)',
          boxShadow: 'inset 0 0 120px rgba(80,60,30,0.12)',
        }}
      />
      <div style={{position: 'relative'}}>{children}</div>
    </div>
  );
};

/** Grey placeholder "body copy" bars (no real text): conveys an article/page. */
export const FauxLines: React.FC<{
  rows: number;
  width: number;
  color?: string;
  rowHeight?: number;
  gap?: number;
  seed?: number;
  columns?: number;
  columnGap?: number;
}> = ({rows, width, color = 'rgba(22,23,26,0.16)', rowHeight = 10, gap = 16, seed = 1, columns = 1, columnGap = 40}) => {
  const {u} = useTheme();
  const colW = (width - columnGap * (columns - 1)) / columns;
  const rnd = (i: number) => {
    const h = Math.sin((i + 1) * 12.9898 + seed * 78.233) * 43758.5453;
    return h - Math.floor(h);
  };
  return (
    <div style={{display: 'flex', gap: columnGap * u}}>
      {Array.from({length: columns}).map((_, c) => (
        <div key={c} style={{width: colW * u, display: 'flex', flexDirection: 'column', gap: gap * u}}>
          {Array.from({length: rows}).map((__, r) => {
            const k = c * 101 + r;
            const last = rnd(k + 7) < 0.14;
            return (
              <div
                key={r}
                style={{
                  height: rowHeight * u,
                  width: `${last ? 35 + rnd(k) * 40 : 92 + rnd(k) * 8}%`,
                  background: color,
                  borderRadius: 2 * u,
                }}
              />
            );
          })}
        </div>
      ))}
    </div>
  );
};

/** Small source line on a dark plate, bottom-left (legible over paper or footage). */
export const SourceChip: React.FC<{text?: string; delay?: number}> = ({text, delay = 24}) => {
  const {palette, type, u} = useTheme();
  const p = useEnter(delay);
  if (!text) return null;
  return (
    <div
      style={{
        position: 'absolute',
        left: 60 * u,
        bottom: 40 * u,
        padding: `${7 * u}px ${14 * u}px`,
        background: 'rgba(8,9,11,0.66)',
        borderRadius: 4 * u,
        fontFamily: type.body,
        fontSize: 18 * u,
        letterSpacing: '0.03em',
        color: alpha(palette.text, 0.82),
        opacity: p,
      }}
    >
      {text}
    </div>
  );
};

/** Card entrance: rises from below and settles its tilt. Returns a CSS transform. */
export const useCardEntrance = (tilt: number, delay = 0): {transform: string; opacity: number; p: number} => {
  const frame = useCurrentFrame();
  const {fps, u} = useTheme();
  const p = spring({frame: frame - delay, fps, config: {damping: 18, stiffness: 70, mass: 1}});
  const y = interpolate(p, [0, 1], [140, 0]) * u;
  const r = interpolate(p, [0, 1], [tilt * 2.6, tilt]);
  // the cut floor: the card is on the cut frame (it rises and settles from there); from opacity 0 the headline,
  // document and transcript cards cut in on an empty desk for a frame
  return {transform: `translateY(${y}px) rotate(${r}deg)`, opacity: cutFloor(interpolate(p, [0, 0.25], [0, 1], {extrapolateRight: 'clamp'})), p};
};

/** A layer that softly darkens the desk around a card when there is no footage behind. */
export const DeskShade: React.FC = () =>
  useTransparent() ? null : (
  <AbsoluteFill
    style={{
      background: 'radial-gradient(ellipse 60% 55% at 50% 45%, rgba(0,0,0,0) 40%, rgba(0,0,0,0.35) 100%)',
    }}
  />
);

/** Initials for a neutral avatar (no photos, no platform marks). */
export const initials = (name?: string) =>
  (name ?? '')
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() ?? '')
    .join('') || '·';
