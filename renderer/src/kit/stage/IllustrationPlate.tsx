import React from 'react';
import {AbsoluteFill, Img, interpolate, useCurrentFrame} from 'remotion';
import {alpha, FastGrain, easeOut, progress, resolveSrc} from '../common';
import {StageTheme, useStage, useTheme} from '../theme';
import {Pill} from './parts';
import {mix} from './tokens';

export type IllustrationPlateProps = {
  src: string;
  push?: 'in' | 'out' | 'none';
  focus_x?: number;
  focus_y?: number;
  caption?: string;
  grade?: number;
};

/** House push for a still: 2% per second, capped at +12%, settled 1.5 s before the cut (studio.treatment.push_plan). */
export const platePush = (seconds: number): number => 1 + Math.min(0.12, 0.02 * Math.max(0, seconds - 1.5));

/**
 * v2.5 IllustrationPlate: a generated flat illustration placed full-frame on the Stage: cover-fitted, a
 * slow push (house rate), and the stage grade over it (shadows pulled toward ink navy, a soft vignette in
 * the stage colour, the stage grain) so the picture sits in the same light as every other Stage scene.
 */
export const IllustrationPlate: React.FC<{props: IllustrationPlateProps; duration: number}> = ({props, duration}) => (
  <StageTheme force>
    <PlateInner props={props} duration={duration} />
  </StageTheme>
);

const PlateInner: React.FC<{props: IllustrationPlateProps; duration: number}> = ({props, duration}) => {
  const st = useStage();
  const {u, fps, texture} = useTheme();
  const frame = useCurrentFrame();
  const end = platePush(duration / fps);
  const settle = Math.max(1, duration - Math.round(1.5 * fps));
  const [a, b] = props.push === 'out' ? [end, 1] : props.push === 'none' ? [1, 1] : [1, end];
  const s = interpolate(frame, [0, settle], [a, b], {extrapolateRight: 'clamp', easing: (t) => t});
  const fx = props.focus_x ?? 50;
  const fy = props.focus_y ?? 50;
  const g = Math.max(0, Math.min(1, props.grade ?? 1));
  const capIn = progress(frame, 8, 12, easeOut);
  return (
    <AbsoluteFill style={{backgroundColor: st.base, overflow: 'hidden'}}>
      <AbsoluteFill style={{transform: `scale(${s})`, transformOrigin: `${fx}% ${fy}%`}}>
        <Img src={resolveSrc(props.src)} style={{width: '100%', height: '100%', objectFit: 'cover', objectPosition: `${fx}% ${fy}%`,
          filter: `saturate(${1 - 0.12 * g}) contrast(${1 + 0.04 * g})`}} />
      </AbsoluteFill>
      {/* the stage grade: ink-navy shadows, a warm-cream lift in the highlights, the stage vignette */}
      <AbsoluteFill style={{background: st.base, mixBlendMode: 'soft-light', opacity: 0.35 * g}} />
      <AbsoluteFill style={{background: `linear-gradient(180deg, ${alpha(st.secondary, 0.05 * g)} 0%, ${alpha(st.base, 0)} 40%, ${alpha(st.base, 0.25 * g)} 100%)`}} />
      <AbsoluteFill style={{background: `radial-gradient(ellipse 80% 78% at 50% 46%, ${alpha(mix(st.base, '#000000', 0.4), 0)} 55%, ${alpha(mix(st.base, '#000000', 0.4), 0.6 * g)} 100%)`}} />
      {props.caption ? (
        <div style={{position: 'absolute', left: 40 * u, bottom: 74 * u}}>
          <Pill text={props.caption} tone="ink" size={26} enter={capIn} />
        </div>
      ) : null}
      {texture ? null : <FastGrain opacity={st.grain} />}
    </AbsoluteFill>
  );
};
