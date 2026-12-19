import React from 'react';
import {interpolate, useCurrentFrame} from 'remotion';
import {
  Backdrop,
  Kicker,
  Rise,
  Rule,
  PenMark,
  SourceNote,
  decimalsOf,
  easeOut,
  estLines,
  estWidth,
  formatNumber,
  progress,
  useQuick,
  num,
  str,
  toneColor,
  cutFloor,
} from './common';
import {countEase, countWindow, useSync} from './sync';
import {useTheme} from './theme';

export type BigNumberProps = {
  value: number;
  from?: number;
  /** 'pop': show only the true value, landing in with a short scale-in (see Comparison). */
  count?: 'roll' | 'pop';
  prefix?: string;
  suffix?: string;
  decimals?: number;
  label: string;
  kicker?: string;
  context?: string;
  source?: string;
  tone?: 'accent' | 'accent_2' | 'negative' | 'text';
  pen_note?: string; // v1.9
};

/** Small overshoot pop right after a count lands (0 before, peaks ~4 frames after). */
export const landPop = (frame: number, end: number) =>
  interpolate(frame - end, [0, 4, 14], [0, 1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});

export const BigNumber: React.FC<{props: BigNumberProps; duration: number}> = ({
  props,
  duration,
}) => {
  const {palette, type, u, fps, bottom} = useTheme();
  const pop = props.count === 'pop';
  const frame = useCurrentFrame();
  const value = num(props.value);
  const from = num(props.from, 0);
  const decimals = props.decimals ?? decimalsOf(value);
  const color = toneColor(palette, props.tone, palette.accent);

  // Count-up: ~45% of the beat, between 0.8s and 2s, expo ease-out so it lands softly.
  // v1.1: with a `land` sync the count ends exactly on that frame.
  const sync = useSync();
  const [start, end] = countWindow(2, Math.min(2 * fps, Math.max(0.8 * fps, duration * 0.45)), sync.frameOf('land'));
  const countDur = end - start;
  const hit = sync.hit();
  const t = interpolate(frame, [start, end], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const eased = countEase(sync.frameOf('land') !== undefined)(t);
  const current = pop ? value : from + (value - from) * eased;
  // a pop lands right after the cut, or with a `land` sync in the 6 frames before the spoken word
  const popAt = sync.frameOf('land') !== undefined ? end - 6 : start;
  const popIn = pop ? interpolate(frame, [popAt, popAt + 6], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}) : 1;
  // Settled number glows very slightly when it lands.
  const landed = interpolate(frame, [start + countDur - 4, start + countDur + 10], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const text = formatNumber(current, decimals, str(props.prefix), str(props.suffix), value);
  const finalText = formatNumber(value, decimals, str(props.prefix), str(props.suffix));
  // v2.4: the figure is fitted to the frame (cap height >= ~300 px at 1080p), not picked from a
  // 3-step table, and the stack shrinks only if it would not fit above the caption zone.
  const hasCtx = Boolean(props.context);
  const labelSize = 62;
  const labelLines = Math.min(2, estLines(str(props.label), labelSize, 1500, 'serif'));
  const ctxH = hasCtx ? 18 + estLines(str(props.context), 36, 1300, 'sans') * 36 * 1.4 : 0;
  const kickH = props.kicker ? 30 * 1.2 + 10 : 0;
  const otherH = kickH + 64 + labelLines * labelSize * 1.15 + ctxH;
  const avail = bottom - 50 - 40;
  const fit = 1640 / Math.max(1, estWidth(finalText, 1) * 0.97);
  const sizeRef = Math.max(220, Math.min(470, fit, (avail - otherH) / 1.02));
  const fontSize = sizeRef * u;
  const quick = useQuick(0, 7);
  // the cut floor: the figure and its label are on the cut frame; the pop (or the count) is the emphasis
  const numIn = cutFloor(pop ? popIn : progress(frame, start, 6, easeOut));

  return (
    <Backdrop duration={duration} lift={{x: 50, y: 46}}>
      <div
        style={{
          position: 'absolute',
          left: 0,
          right: 0,
          top: 40 * u,
          height: (avail + 10) * u,
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'center',
          alignItems: 'center',
          textAlign: 'center',
        }}
      >
        {props.kicker ? <Kicker text={props.kicker} delay={0} quick /> : null}
        <div
          style={{
            position: 'relative',
            fontFamily: type.numeric,
            fontSize,
            fontWeight: 700,
            letterSpacing: '-0.035em',
            lineHeight: 1.02,
            color,
            fontVariantNumeric: 'tabular-nums',
            marginTop: 6 * u,
            textShadow: `0 0 ${60 * u * landed}px ${color}33`,
            opacity: numIn,
            transform: `translateY(${(1 - numIn) * 14 * u}px) scale(${(pop ? 0.94 + 0.06 * popIn : 1) + 0.035 * hit + 0.03 * landPop(frame, end)})`,
            whiteSpace: 'nowrap',
          }}
        >
          {/* Invisible final value reserves the width so the counter never jitters. */}
          <PenMark kind="underline" delay={end + 4} note={props.pen_note} noteSize={56}>
            <span style={{visibility: 'hidden'}}>{finalText}</span>
            <span style={{position: 'absolute', left: 0, right: 0, top: 0}}>{text}</span>
          </PenMark>
        </div>
        <Rule width={140} delay={0} origin="center" color={color} thickness={5} style={{margin: `${18 * u}px 0 ${26 * u}px`}} />
        <div
          style={{
            fontFamily: type.heading,
            fontSize: labelSize * u,
            fontWeight: type.heading_weight ?? 400,
            letterSpacing: type.heading_tracking ?? '-0.01em',
            lineHeight: 1.15,
            color: palette.text,
            maxWidth: 1500 * u,
            textWrap: 'balance',
            opacity: cutFloor(quick),
            transform: `translateY(${(1 - quick) * 12 * u}px)`,
          }}
        >
          {str(props.label)}
        </div>
        {props.context ? (
          <Rise delay={6} style={{marginTop: 18 * u}}>
            <div
              style={{
                fontFamily: type.body,
                fontSize: 36 * u,
                color: palette.muted,
                maxWidth: 1300 * u,
                lineHeight: 1.4,
                textWrap: 'balance',
              }}
            >
              {props.context}
            </div>
          </Rise>
        ) : null}
      </div>
      <SourceNote text={props.source} delay={8} />
    </Backdrop>
  );
};
