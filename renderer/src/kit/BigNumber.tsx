import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {
  Backdrop,
  Kicker,
  Rise,
  Rule,
  PenMark,
  SourceNote,
  decimalsOf,
  formatNumber,
  num,
  str,
  toneColor,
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
  const {palette, type, u, fps} = useTheme();
  const frame = useCurrentFrame();
  const value = num(props.value);
  const from = num(props.from, 0);
  const decimals = props.decimals ?? decimalsOf(value);
  const color = toneColor(palette, props.tone, palette.accent);

  // Count-up: ~45% of the beat, between 0.8s and 2s, expo ease-out so it lands softly.
  // v1.1: with a `land` sync the count ends exactly on that frame.
  const sync = useSync();
  const [start, end] = countWindow(6, Math.min(2 * fps, Math.max(0.8 * fps, duration * 0.45)), sync.frameOf('land'));
  const countDur = end - start;
  const hit = sync.hit();
  const t = interpolate(frame, [start, end], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const eased = countEase(sync.frameOf('land') !== undefined)(t);
  const pop = props.count === 'pop';
  const current = pop ? value : from + (value - from) * eased;
  // a pop lands right after the cut, or with a `land` sync in the 6 frames before the spoken word
  const popAt = sync.frameOf('land') !== undefined ? end - 6 : start;
  const popIn = pop ? interpolate(frame, [popAt, popAt + 6], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}) : 1;
  // Settled number glows very slightly when it lands.
  const landed = interpolate(frame, [start + countDur - 4, start + countDur + 10], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const text = formatNumber(current, decimals, str(props.prefix), str(props.suffix));
  const finalText = formatNumber(value, decimals, str(props.prefix), str(props.suffix));
  const fontSize = (finalText.length > 9 ? 210 : finalText.length > 6 ? 270 : 330) * u;

  return (
    <Backdrop duration={duration} lift={{x: 50, y: 46}}>
      <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center', textAlign: 'center'}}>
        {props.kicker ? <Kicker text={props.kicker} delay={0} /> : null}
        <Rise delay={2} distance={18}>
          <div
            style={{
              position: 'relative',
              fontFamily: type.numeric,
              fontSize,
              fontWeight: 600,
              letterSpacing: '-0.035em',
              lineHeight: 1,
              color,
              fontVariantNumeric: 'tabular-nums',
              marginTop: 26 * u,
              textShadow: `0 0 ${60 * u * landed}px ${color}33`,
              transform: `scale(${1 + 0.035 * hit + 0.03 * landPop(frame, end)})`,
            }}
          >
            {/* Invisible final value reserves the width so the counter never jitters. */}
            <PenMark kind="underline" delay={end + 4} note={props.pen_note} noteSize={56}>
              <span style={{visibility: 'hidden'}}>{finalText}</span>
              <span style={{position: 'absolute', left: 0, right: 0, top: 0, opacity: popIn, transform: `scale(${0.9 + 0.1 * popIn})`}}>{text}</span>
            </PenMark>
          </div>
        </Rise>
        <Rule width={84} delay={14} origin="center" color={palette.muted} thickness={2} style={{margin: `${34 * u}px 0 ${30 * u}px`, opacity: 0.6}} />
        <Rise delay={12}>
          <div
            style={{
              fontFamily: type.heading,
              fontSize: 58 * u,
              lineHeight: 1.2,
              color: palette.text,
              maxWidth: 1200 * u,
              textWrap: 'balance',
            }}
          >
            {str(props.label)}
          </div>
        </Rise>
        {props.context ? (
          <Rise delay={20} style={{marginTop: 22 * u}}>
            <div
              style={{
                fontFamily: type.body,
                fontSize: 32 * u,
                color: palette.muted,
                maxWidth: 1000 * u,
                lineHeight: 1.45,
                textWrap: 'balance',
              }}
            >
              {props.context}
            </div>
          </Rise>
        ) : null}
      </AbsoluteFill>
      <SourceNote text={props.source} />
    </Backdrop>
  );
};
