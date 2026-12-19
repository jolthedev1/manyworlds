import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame} from 'remotion';
import {landPop} from './BigNumber';
import {alpha, cutFloor, decimalsOf, estWidth, formatNumber, num, progress, str, toneColor} from './common';
import {countEase, countWindow, useSync} from './sync';
import {overFootage, useTheme} from './theme';

export type NumberCalloutProps = {
  value: number;
  from?: number;
  prefix?: string;
  suffix?: string;
  decimals?: number;
  label?: string;
  position?: 'left' | 'right' | 'center';
  tone?: string;
};


/**
 * A stat over footage. The number counts up and lands exactly on a `land` sync (else
 * ~1.1 s after it appears), with a small pop and glow; the label rises in under an accent
 * rule. A soft dark pool behind it keeps it legible on any picture.
 */
export const NumberCallout: React.FC<{props: NumberCalloutProps; duration: number}> = ({props, duration}) => {
  const {palette, type, u, fps, captionSafe} = useTheme();
  const frame = useCurrentFrame();
  const sync = useSync();
  const value = num(props.value);
  const from = num(props.from, 0);
  const decimals = props.decimals ?? decimalsOf(value);
  const tone = toneColor(palette, props.tone, palette.accent);
  const pos = props.position === 'left' || props.position === 'center' ? props.position : 'right';

  const [c0, c1] = countWindow(6, Math.min(1.4 * fps, Math.max(0.6 * fps, duration * 0.4)), sync.frameOf('land'));
  const t = countEase(sync.frameOf('land') !== undefined)(progress(frame, c0, c1 - c0, (x) => x));
  // the cut floor: the figure is on the cut frame and counts from there
  const enter = cutFloor(spring({frame, fps, config: {damping: 200, stiffness: 110}}));
  const ruleP = progress(frame, c1 - 4, 14);
  const labelP = spring({frame: frame - (c1 - 6), fps, config: {damping: 200}});
  const out = interpolate(frame, [duration - 10, duration], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const pop = landPop(frame, c1) + sync.hit();
  const glow = progress(frame, c1 - 2, 10);

  const text = formatNumber(from + (value - from) * t, decimals, str(props.prefix), str(props.suffix), value);
  const finalText = formatNumber(value, decimals, str(props.prefix), str(props.suffix));
  // v2.4: fitted to its 840-px column (was 150/190 px): 200-260 px figures
  const size = Math.max(150, Math.min(260, 780 / Math.max(1, estWidth(finalText, 1) * 0.97))) * u;
  const cx = pos === 'left' ? 520 : pos === 'right' ? 1400 : 960;
  const cy = captionSafe ? 440 : 480;
  const align = pos === 'center' ? 'center' : 'left';
  const shadow = '0 4px 30px rgba(0,0,0,0.65), 0 1px 4px rgba(0,0,0,0.6)';

  return (
    <AbsoluteFill style={{opacity: enter * (1 - out)}}>
      {/* legibility pool */}
      <AbsoluteFill
        style={{
          background: `radial-gradient(ellipse ${640 * u}px ${440 * u}px at ${cx * u}px ${cy * u}px, rgba(0,0,0,0.74) 0%, rgba(0,0,0,0.42) 55%, rgba(0,0,0,0) 100%)`,
        }}
      />
      <div
        style={{
          position: 'absolute',
          left: (cx - 420) * u,
          width: 840 * u,
          top: cy * u,
          transform: `translateY(-50%) translateY(${(1 - enter) * 24 * u}px)`,
          display: 'flex',
          flexDirection: 'column',
          alignItems: align === 'center' ? 'center' : 'flex-start',
          textAlign: align,
          paddingLeft: align === 'left' ? 80 * u : 0,
        }}
      >
        <div
          style={{
            position: 'relative',
            fontFamily: type.numeric,
            fontWeight: 700,
            fontSize: size,
            lineHeight: 1,
            letterSpacing: '-0.035em',
            color: tone,
            fontVariantNumeric: 'tabular-nums',
            textShadow: `${shadow}, 0 0 ${70 * u * glow}px ${alpha(tone, 0.45)}`,
            transform: `scale(${1 + 0.05 * pop})`,
            transformOrigin: align === 'center' ? '50% 70%' : '0% 70%',
          }}
        >
          <span style={{visibility: 'hidden'}}>{finalText}</span>
          <span style={{position: 'absolute', left: 0, right: 0, top: 0}}>{text}</span>
        </div>
        <div style={{width: 140 * u, height: 6 * u, background: tone, margin: `${26 * u}px 0 ${22 * u}px`, transform: `scaleX(${ruleP})`, transformOrigin: align === 'center' ? 'center' : 'left', boxShadow: shadow}} />
        {props.label ? (
          <div
            style={{
              fontFamily: type.body,
              fontWeight: 600,
              fontSize: 46 * u,
              lineHeight: 1.25,
              // v2.4: over footage the label must be the light colour, whatever the palette
              color: overFootage(palette),
              maxWidth: 760 * u,
              textWrap: 'balance',
              textShadow: shadow,
              opacity: labelP,
              transform: `translateY(${(1 - labelP) * 16 * u}px)`,
            }}
          >
            {props.label}
          </div>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};
