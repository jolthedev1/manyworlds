import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame} from 'remotion';
import {alpha, cutFloor, str, toneColor} from './common';
import {overFootage, useTheme} from './theme';

export type LowerThirdProps = {title: string; subtitle?: string; tone?: string};

/**
 * Name / title plate over footage. A dark gradient plate wipes in from the left behind an
 * accent bar, the name and subtitle slide in after it, and it all slides out over the
 * last 10 frames. A soft corner scrim keeps it legible on busy pictures.
 */
export const LowerThird: React.FC<{props: LowerThirdProps; duration: number}> = ({props, duration}) => {
  const {palette, type, u, fps, captionSafe} = useTheme();
  const frame = useCurrentFrame();
  const tone = toneColor(palette, props.tone, palette.accent);
  const bar = spring({frame: frame - 2, fps, config: {damping: 200, stiffness: 160}});
  // the cut floor: the plate, the name and the role are on the cut frame; the bar and the slide are the emphasis
  const plate = cutFloor(spring({frame: frame - 2, fps, config: {damping: 200, stiffness: 90}}));
  const t1 = cutFloor(spring({frame: frame - 3, fps, config: {damping: 200, stiffness: 120}}));
  const t2 = cutFloor(spring({frame: frame - 6, fps, config: {damping: 200, stiffness: 120}}));
  const out = interpolate(frame, [duration - 10, duration], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const exitX = -out * 60 * u;
  const bottom = (captionSafe ? 250 : 140) * u;
  const shadow = '0 2px 14px rgba(0,0,0,0.6)';

  return (
    <AbsoluteFill style={{opacity: 1 - out}}>
      <AbsoluteFill
        style={{
          opacity: plate,
          background: `radial-gradient(ellipse 60% 45% at 0% 100%, rgba(0,0,0,0.55) 0%, rgba(0,0,0,0.2) 50%, rgba(0,0,0,0) 100%)`,
        }}
      />
      <div style={{position: 'absolute', left: 100 * u, bottom, display: 'flex', alignItems: 'stretch', transform: `translateX(${exitX}px)`}}>
        <div style={{width: 7 * u, background: tone, transform: `scaleY(${bar})`, transformOrigin: 'bottom', boxShadow: `0 0 ${18 * u}px ${alpha(tone, 0.45)}`}} />
        <div style={{position: 'relative', padding: `${18 * u}px ${150 * u}px ${20 * u}px ${30 * u}px`, overflow: 'hidden'}}>
          <div
            style={{
              position: 'absolute',
              inset: 0,
              background: `linear-gradient(90deg, rgba(6,7,9,0.86) 0%, rgba(6,7,9,0.7) 55%, rgba(6,7,9,0) 100%)`,
              clipPath: `inset(0 ${(1 - plate) * 100}% 0 0)`,
              backdropFilter: `blur(${6 * u}px)`,
            }}
          />
          <div style={{position: 'relative'}}>
            <div
              style={{
                fontFamily: type.heading,
                fontSize: 58 * u,
                lineHeight: 1.08,
                color: overFootage(palette),
                whiteSpace: 'nowrap',
                textShadow: shadow,
                opacity: t1,
                transform: `translateX(${(1 - t1) * -40 * u}px)`,
              }}
            >
              {str(props.title)}
            </div>
            {props.subtitle ? (
              <div
                style={{
                  fontFamily: type.body,
                  fontSize: 24 * u,
                  fontWeight: 600,
                  letterSpacing: '0.16em',
                  textTransform: 'uppercase',
                  color: tone,
                  marginTop: 12 * u,
                  whiteSpace: 'nowrap',
                  textShadow: shadow,
                  opacity: t2,
                  transform: `translateX(${(1 - t2) * -30 * u}px)`,
                }}
              >
                {props.subtitle}
              </div>
            ) : null}
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
};
