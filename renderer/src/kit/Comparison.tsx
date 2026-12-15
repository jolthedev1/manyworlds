import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {
  Backdrop,
  Kicker,
  Rise,
  SourceNote,
  alpha,
  decimalsOf,
  easeInOut,
  easeOut,
  formatNumber,
  num,
  progress,
  str,
  toneColor,
} from './common';
import {ChartHeader} from './Header';
import {countEase, countWindow, useSync} from './sync';
import {useTheme} from './theme';

export type ComparisonSide = {
  label: string;
  value?: number;
  display?: string;
  prefix?: string;
  suffix?: string;
  decimals?: number;
  caption?: string;
  tone?: string;
};

export type ComparisonProps = {
  title?: string;
  subtitle?: string;
  kicker?: string;
  left: ComparisonSide;
  right: ComparisonSide;
  verdict?: string;
  source?: string;
  /** 'roll' counts up from zero; 'pop' shows only the true value, landing in with a short scale-in
   * (evidence-first episodes: a frame never shows a number nobody said). */
  count?: 'roll' | 'pop';
};

export const Comparison: React.FC<{props: ComparisonProps; duration: number}> = ({
  props,
  duration,
}) => {
  const {palette, type, u, fps, bottom, g} = useTheme();
  const frame = useCurrentFrame();
  const left = props.left ?? {label: ''};
  const right = props.right ?? {label: ''};
  const hasHeader = Boolean(props.title || props.subtitle || props.kicker);
  const numeric = (s: ComparisonSide) => s.value !== undefined && s.value !== null && !s.display;
  const bothNumeric = numeric(left) && numeric(right);
  const maxV = Math.max(Math.abs(num(left.value)), Math.abs(num(right.value)), 1e-9);

  const centerY = Math.min(hasHeader ? 600 : 520, bottom - 300);
  const colW = 720;
  const countDur = Math.min(1.6 * fps, Math.max(16, duration * 0.4));
  // v1.1: `land` (target "left"/"right", or untargeted for both) ends that side's count.
  const sync = useSync();
  const win = (delay: number, which: 'left' | 'right') => countWindow(delay + 4, countDur, sync.frameOf('land', which));
  const divider = progress(frame, 2, 26, easeInOut);

  const side = (s: ComparisonSide, cx: number, delay: number, fallbackTone: string, which: 'left' | 'right') => {
    const color = toneColor(palette, s.tone, fallbackTone);
    const [c0, c1] = win(delay, which);
    const t = progress(frame, c0, c1 - c0, sync.frameOf('land', which) !== undefined ? countEase(true) : easeOut);
    const v = num(s.value);
    const dec = s.decimals ?? decimalsOf(v);
    const pop = props.count === 'pop';
    // a pop lands right after the cut, or with a `land` sync in the 6 frames before the spoken word
    const popAt = sync.frameOf('land', which) !== undefined ? c1 - 6 : delay + 4;
    const popIn = progress(frame, popAt, 6, easeOut);
    const shown = numeric(s)
      ? formatNumber(v * (pop ? 1 : t), dec, str(s.prefix), str(s.suffix))
      : str(s.display ?? s.value);
    const finalShown = numeric(s) ? formatNumber(v, dec, str(s.prefix), str(s.suffix)) : shown;
    const fontSize = (finalShown.length > 8 ? 130 : 200) * u;
    const barW = bothNumeric ? (560 * Math.abs(v)) / maxV : 0;
    return (
      <div
        style={{
          position: 'absolute',
          left: (cx - colW / 2) * u,
          width: colW * u,
          top: (centerY - 210) * u,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          textAlign: 'center',
        }}
      >
        <Kicker text={str(s.label)} delay={delay} color={color} style={{fontSize: 26 * u, whiteSpace: 'normal'}} />
        <Rise delay={delay + 2} distance={20}>
          <div
            style={{
              position: 'relative',
              fontFamily: type.numeric,
              fontSize,
              fontWeight: 600,
              letterSpacing: '-0.03em',
              lineHeight: 1,
              color: palette.text,
              fontVariantNumeric: 'tabular-nums',
              marginTop: 28 * u,
            }}
          >
            <span style={{visibility: 'hidden'}}>{finalShown}</span>
            <span style={{position: 'absolute', left: 0, right: 0, top: 0,
              ...(pop && numeric(s) ? {opacity: popIn, transform: `scale(${0.9 + 0.1 * popIn})`} : {})}}>{shown}</span>
          </div>
        </Rise>
        {bothNumeric ? (
          <div
            style={{
              width: 560 * u,
              height: 10 * u,
              marginTop: 36 * u,
              background: alpha(palette.text, 0.08),
              borderRadius: 5 * u * g.radius,
              overflow: 'hidden',
            }}
          >
            <div
              style={{
                width: barW * t * u,
                height: '100%',
                background: color,
                borderRadius: 5 * u * g.radius,
              }}
            />
          </div>
        ) : (
          <div style={{width: 80 * u, height: 3 * u, background: color, marginTop: 36 * u, transform: `scaleX(${t})`}} />
        )}
        {s.caption ? (
          <Rise delay={delay + 12} style={{marginTop: 30 * u}}>
            <div
              style={{
                fontFamily: type.body,
                fontSize: 28 * u,
                lineHeight: 1.4,
                color: palette.muted,
                maxWidth: 560 * u,
                textWrap: 'balance',
              }}
            >
              {s.caption}
            </div>
          </Rise>
        ) : null}
      </div>
    );
  };

  const vsP = progress(frame, 10, 16);
  const verdictDelay = sync.all('land').length
    ? Math.max(win(4, 'left')[1], win(10, 'right')[1]) + 6
    : 8 + countDur + 6; // 1.0 timing

  return (
    <Backdrop duration={duration}>
      <ChartHeader kicker={props.kicker} title={props.title} subtitle={props.subtitle} />
      <AbsoluteFill>
        {/* divider */}
        <div
          style={{
            position: 'absolute',
            left: 959 * u,
            width: 2 * u,
            top: (centerY - 230 + (1 - divider) * 230) * u,
            height: 460 * divider * u,
            background: `linear-gradient(180deg, ${alpha(palette.text, 0)} 0%, ${alpha(palette.text, 0.28)} 30%, ${alpha(palette.text, 0.28)} 70%, ${alpha(palette.text, 0)} 100%)`,
          }}
        />
        <div
          style={{
            position: 'absolute',
            left: (960 - 34) * u,
            top: (centerY - 34) * u,
            width: 68 * u,
            height: 68 * u,
            borderRadius: '50%',
            background: palette.background,
            border: `${1.5 * u}px solid ${alpha(palette.text, 0.3)}`,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            fontFamily: type.heading,
            fontStyle: 'italic',
            fontSize: 28 * u,
            color: palette.muted,
            opacity: vsP,
            transform: `scale(${interpolate(vsP, [0, 1], [0.6, 1])})`,
          }}
        >
          vs
        </div>
        {side(left, 960 - 440, 4, palette.accent_2, 'left')}
        {side(right, 960 + 440, 10, palette.accent, 'right')}
        {props.verdict ? (
          <div style={{position: 'absolute', left: 0, right: 0, top: Math.min(centerY + 300, bottom - 60) * u, textAlign: 'center'}}>
            <Rise delay={verdictDelay}>
              <div
                style={{
                  display: 'inline-block',
                  fontFamily: type.heading,
                  fontSize: 52 * u,
                  color: palette.text,
                  maxWidth: 1300 * u,
                  lineHeight: 1.3,
                  textWrap: 'balance',
                }}
              >
                {props.verdict}
              </div>
            </Rise>
          </div>
        ) : null}
      </AbsoluteFill>
      <SourceNote text={props.source} />
    </Backdrop>
  );
};
