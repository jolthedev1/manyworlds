// v2.5 Stage parts: the small set of objects every Stage scene is built from.
import React from 'react';
import {Img, interpolate, useCurrentFrame} from 'remotion';
import {alpha, easeOut, estWidth, progress, resolveSrc, useSafeId} from '../common';
import {useStage, useTheme} from '../theme';
import {StageTokens, contrast, mix} from './tokens';
import {arrive, useArrival} from '../../motion/context';

// ---------------------------------------------------------------- measuring type

let measureCtx: CanvasRenderingContext2D | null = null;

/**
 * Width of `text` at `size` px in a CSS font stack (measured with canvas after the vendored fonts
 * load, so a figure is fitted to the frame by its real glyphs). Falls back to an estimate off-page.
 */
export const measure = (text: string, family: string, size: number, weight: number | string = 400, italic = false): number => {
  if (typeof document !== 'undefined') {
    if (!measureCtx) measureCtx = document.createElement('canvas').getContext('2d');
    if (measureCtx) {
      measureCtx.font = `${italic ? 'italic ' : ''}${weight} ${size}px ${family}`;
      return measureCtx.measureText(text).width;
    }
  }
  return estWidth(text, size, 'sans') * 1.15;
};

/** Largest size (<= max) at which `text` fits `maxW` (all in 1080-reference px). */
export const fitSize = (text: string, family: string, maxW: number, max: number, weight: number | string = 400, min = 10): number => {
  const w = measure(text, family, 100, weight);
  if (w <= 0) return max;
  return Math.max(min, Math.min(max, (maxW / w) * 100));
};

// ---------------------------------------------------------------- type roles

/** Small tracked caps (labels, roles, sources). */
export const Label: React.FC<{children: React.ReactNode; size?: number; color?: string; style?: React.CSSProperties; tracking?: number}> = ({
  children,
  size = 20,
  color,
  style,
  tracking = 0.2,
}) => {
  const st = useStage();
  const {u} = useTheme();
  return (
    <div
      style={{
        fontFamily: st.label,
        fontWeight: 700,
        fontSize: size * u,
        letterSpacing: `${tracking}em`,
        textTransform: 'uppercase',
        color: color ?? st.muted,
        lineHeight: 1.25,
        ...style,
      }}
    >
      {children}
    </div>
  );
};

/** The italic serif sub-line. */
export const SubLine: React.FC<{children: React.ReactNode; size?: number; color?: string; style?: React.CSSProperties; slotName?: string}> = ({
  children,
  size = 52,
  color,
  style,
  slotName,
}) => {
  const st = useStage();
  const {u} = useTheme();
  return (
    <div
      data-carry={slotName}
      style={{
        fontFamily: st.serif,
        fontStyle: 'italic',
        fontWeight: 400,
        fontSize: size * u,
        lineHeight: 1.18,
        color: color ?? st.secondary,
        textWrap: 'balance',
        ...style,
      }}
    >
      {children}
    </div>
  );
};

export type PillTone = 'ink' | 'accent' | 'paper';

/** A pill tag: ink (dark), accent, or paper (cream with serif type, like a typed label). */
export const Pill: React.FC<{text: string; tone?: PillTone; size?: number; style?: React.CSSProperties; enter?: number}> = ({
  text,
  tone = 'ink',
  size = 30,
  style,
  enter = 1,
}) => {
  const st = useStage();
  const {u} = useTheme();
  let bg = tone === 'accent' ? st.accentDeep : tone === 'paper' ? st.secondary : mix(st.base, '#000000', 0.25);
  let fg = tone === 'paper' ? st.base : st.secondary;
  // v3 Look: on a light world the ink pill is an ink label with paper type (a darkened paper pill would not read)
  if (tone === 'ink' && contrast(st.base, '#000000') > contrast(st.secondary, '#000000')) [bg, fg] = [st.secondary, st.base];
  return (
    <div
      data-accent={tone === 'accent' ? '1' : undefined}
      style={{
        display: 'inline-block',
        background: bg,
        color: fg,
        fontFamily: tone === 'paper' ? st.serif : st.label,
        fontWeight: tone === 'paper' ? 500 : 700,
        fontSize: size * u,
        lineHeight: 1.1,
        letterSpacing: tone === 'paper' ? '0' : '0.01em',
        padding: `${size * 0.28 * u}px ${size * 0.55 * u}px`,
        borderRadius: size * 0.28 * u,
        border: tone === 'ink' ? `${1.2 * u}px solid ${alpha(st.secondary, 0.16)}` : undefined,
        boxShadow: `0 ${6 * u}px ${18 * u}px rgba(0,0,0,0.35)`,
        whiteSpace: 'nowrap',
        opacity: enter,
        transform: `translateY(${(1 - enter) * 14 * u}px) scale(${0.94 + 0.06 * enter})`,
        ...style,
      }}
    >
      {text}
    </div>
  );
};

// ---------------------------------------------------------------- treated photographs

export type Treatment = 'bw' | 'duotone' | 'color' | 'none';

const hexTo01 = (h: string) => [0, 1, 2].map((i) => parseInt(h.slice(1 + i * 2, 3 + i * 2), 16) / 255);

/**
 * The house treatment for real photographs, in the browser (mirrors studio.treatment STAGE / STAGE_MONO):
 *   bw       luminance only, blacks lifted to a neutral ink (never crushed), highlights to warm paper
 *   duotone  luminance mapped ink-navy -> paper cream (archive prints, weak or mismatched sources)
 *   color    gentle desaturation and contrast so colour photos sit on the stage
 *   none     untouched (editorial / no-derivatives pictures: rights forbid grading)
 */
export const TreatmentFilter: React.FC<{id: string; treatment: Treatment; st: StageTokens}> = ({id, treatment, st}) => {
  if (treatment === 'none' || treatment === 'color') return null;
  // v3 Look: on a light world (paper base, ink secondary) the duotone runs ink -> paper, not paper -> paper
  const lightWorld = contrast(st.base, '#000000') > contrast(st.secondary, '#000000');
  const lo = hexTo01(treatment === 'duotone' ? (lightWorld ? st.secondary : mix(st.base, '#000000', 0.2)) : '#17181B');
  const hi = hexTo01(treatment === 'duotone' ? (lightWorld ? st.base : st.secondary) : '#F2ECE1');
  // a soft S-curve through the tone table (5 points)
  const curve = [0, 0.16, 0.5, 0.84, 1];
  const table = (k: number) => curve.map((c) => (lo[k] + (hi[k] - lo[k]) * c).toFixed(4)).join(' ');
  return (
    <svg width="0" height="0" style={{position: 'absolute'}}>
      <filter id={id} colorInterpolationFilters="sRGB">
        <feColorMatrix type="matrix" values="0.2126 0.7152 0.0722 0 0  0.2126 0.7152 0.0722 0 0  0.2126 0.7152 0.0722 0 0  0 0 0 1 0" />
        <feComponentTransfer>
          <feFuncR type="table" tableValues={table(0)} />
          <feFuncG type="table" tableValues={table(1)} />
          <feFuncB type="table" tableValues={table(2)} />
        </feComponentTransfer>
      </filter>
    </svg>
  );
};

/** A photograph cover-fitted into its box with the house treatment and an optional slow push. */
export const TreatedPhoto: React.FC<{
  src: string;
  treatment?: Treatment;
  focus?: {x: number; y: number};
  push?: [number, number];
  duration?: number;
  style?: React.CSSProperties;
}> = ({src, treatment = 'bw', focus = {x: 50, y: 35}, push = [1.0, 1.05], duration = 90, style}) => {
  const st = useStage();
  const frame = useCurrentFrame();
  const id = useSafeId('stx');
  const s = interpolate(frame, [0, Math.max(1, duration)], push, {extrapolateRight: 'clamp'});
  const filter =
    treatment === 'bw' || treatment === 'duotone'
      ? `url(#${id})`
      : treatment === 'color'
        ? 'saturate(0.8) contrast(1.05) brightness(0.97)'
        : undefined;
  return (
    <div style={{position: 'absolute', inset: 0, overflow: 'hidden', background: st.base, ...style}}>
      <TreatmentFilter id={id} treatment={treatment} st={st} />
      <Img
        src={resolveSrc(src)}
        style={{
          width: '100%',
          height: '100%',
          objectFit: 'cover',
          objectPosition: `${focus.x}% ${focus.y}%`,
          transform: `scale(${s})`,
          transformOrigin: `${focus.x}% ${focus.y}%`,
          filter,
        }}
      />
      {treatment === 'color' ? (
        // colour photos lean into the stage: shadows toward ink navy, highlights toward cream
        <div style={{position: 'absolute', inset: 0, background: `linear-gradient(180deg, ${alpha(st.secondary, 0.06)}, ${alpha(st.base, 0.16)})`, mixBlendMode: 'soft-light'}} />
      ) : null}
    </div>
  );
};

/**
 * A framed print: cream mat around the photo, a hairline edge, and a soft contact + cast shadow (one light,
 * from above). `w`/`h` are the photo's box in 1080 units; the mat adds `mat` on each side.
 */
export const FramedPhoto: React.FC<{
  src: string;
  w: number;
  h: number;
  mat?: number;
  treatment?: Treatment;
  focus?: {x: number; y: number};
  duration?: number;
  frameColor?: string;
  matColor?: string;
  shadow?: number;
  push?: [number, number];
  bottomMat?: number;
  children?: React.ReactNode;
  /** v2.6: carry slot name(s) (space-separated) */
  slotName?: string;
}> = ({src, w, h, mat = 12, treatment = 'bw', focus, duration, frameColor, matColor, shadow = 1, push, bottomMat, children, slotName}) => {
  const st = useStage();
  const {u} = useTheme();
  const bm = bottomMat ?? mat;
  return (
    <div
      data-carry={slotName}
      style={{
        position: 'relative',
        width: (w + 2 * mat) * u,
        height: (h + mat + bm) * u,
        background: matColor ?? st.paper ?? st.secondary,
        boxShadow: `0 ${3 * u}px ${4 * u}px rgba(0,0,0,${0.45 * shadow}), 0 ${22 * u}px ${48 * u}px rgba(0,0,0,${0.5 * shadow})`,
        outline: frameColor ? `${5 * u}px solid ${frameColor}` : undefined,
      }}
    >
      <div style={{position: 'absolute', left: mat * u, top: mat * u, width: w * u, height: h * u, overflow: 'hidden',
        boxShadow: `inset 0 0 0 ${1 * u}px rgba(0,0,0,0.25)`}}>
        <TreatedPhoto src={src} treatment={treatment} focus={focus} duration={duration} push={push} />
      </div>
      {children}
    </div>
  );
};

/** Entrance used across the Stage: rise + fade on an expo ease, readable within ~6 frames. */
export const useLand = (delay: number, length = 12): number => progress(useCurrentFrame(), arrive(delay, useArrival()), length, easeOut);

/** Where a stage scene's source line sits (1080p). Was left 40 / bottom 30 at 16px: the camera's 4.5% push-in
 *  carried it off the frame edge ("E NEW YORKER.", "IPEDIA SUMMARY" in the salad-oil film). 96px is title-safe
 *  under any push the planner makes. */
export const SOURCE_SLUG = {left: 96, bottom: 44, size: 24};  // 24: read on a phone (was 18, then 22: on the Desk paper it drew at 21.2px, ep02 u007)

export const SourceSlug: React.FC<{text: string; color: string}> = ({text, color}) => {
  const {u} = useTheme();
  return (
    <Label size={SOURCE_SLUG.size} color={color} style={{position: 'absolute', left: SOURCE_SLUG.left * u, bottom: SOURCE_SLUG.bottom * u, letterSpacing: '0.14em', maxWidth: 900 * u}}>
      {text}
    </Label>
  );
};
