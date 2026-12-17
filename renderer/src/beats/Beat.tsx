import React from 'react';
import {AbsoluteFill, Easing, interpolate, Sequence, useCurrentFrame, useVideoConfig} from 'remotion';
import {useSafeId} from '../kit/common';
import {useTheme} from '../kit/theme';
import {RenderBeat} from '../types';
import {BeatVisual} from './BeatVisual';
import {useMotion} from '../motion/context';
import {MotionBeat, needsMotion} from '../motion/MotionBeat';

// Transition lengths in frames at 30 fps (scaled for other frame rates).
export const CROSSFADE_FRAMES = 12;
export const DIP_FRAMES = 9; // per side: fade out 9, fade in 9
export const WHIP_FRAMES = 10;

const scaleFrames = (frames: number, fps: number) => Math.max(2, Math.round((frames * fps) / 30));

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

/** Horizontal-only motion blur (SVG filter usable from CSS). */
const DirectionalBlur: React.FC<{id: string; amount: number}> = ({id, amount}) => (
  <svg width="0" height="0" style={{position: 'absolute'}}>
    <filter id={id} x="-10%" y="0" width="120%" height="100%" colorInterpolationFilters="sRGB">
      <feGaussianBlur stdDeviation={`${amount} 0`} />
    </filter>
  </svg>
);

/**
 * One beat. Rendered inside <Sequence from={start_frame} durationInFrames={duration_frames}>.
 * The incoming transition is drawn entirely within this beat's own frames: for crossfade
 * and whip the previous beat's picture keeps running underneath (its local time continues
 * past its end) for the first few frames; dip_to_black pairs with a fade-out on the
 * previous beat's last frames.
 */
export const Beat: React.FC<{beat: RenderBeat; prev?: RenderBeat; next?: RenderBeat}> = ({beat, prev, next}) => {
  // v2.6: beats that use the motion-continuity fields (carry, worlds, push/slide/iris) render through
  // MotionBeat; every other beat takes the v1 path below, unchanged
  const {worlds, motion} = useMotion();
  return needsMotion(beat, prev, worlds, Boolean(motion)) ? <MotionBeat beat={beat} prev={prev} next={next} /> : <V1Beat beat={beat} prev={prev} next={next} />;
};

const V1Beat: React.FC<{beat: RenderBeat; prev?: RenderBeat; next?: RenderBeat}> = ({
  beat,
  prev,
  next,
}) => {
  const {fps} = useVideoConfig();
  const frame = useCurrentFrame();
  const blurId = useSafeId('whip');
  const {texture} = useTheme();
  // v1.1: texture.motion_blur = false turns the whip smear off (1.0 plans keep it).
  const whipBlur = texture ? texture.motion_blur : true;
  const transition = beat.transition_in ?? 'hard_cut';
  const d = beat.duration_frames;
  // Only treat the previous beat as "underneath" if it ends exactly where we start.
  const contiguousPrev = prev && prev.start_frame + prev.duration_frames === beat.start_frame ? prev : undefined;

  // Outgoing fade for a following dip_to_black.
  const dip = scaleFrames(DIP_FRAMES, fps);
  const dipOut =
    next && next.transition_in === 'dip_to_black'
      ? interpolate(frame, [d - dip, d], [1, 0], {...clamp, easing: Easing.in(Easing.quad)})
      : 1;

  let incomingStyle: React.CSSProperties = {};
  let underlay: React.ReactNode = null;

  if (transition === 'crossfade') {
    const n = Math.min(scaleFrames(CROSSFADE_FRAMES, fps), d);
    incomingStyle = {opacity: interpolate(frame, [0, n], [0, 1], {...clamp, easing: Easing.inOut(Easing.sin)})};
    if (contiguousPrev && frame < n) underlay = <PrevTail prev={contiguousPrev} />;
  } else if (transition === 'dip_to_black') {
    incomingStyle = {opacity: interpolate(frame, [0, Math.min(dip, d)], [0, 1], {...clamp, easing: Easing.out(Easing.quad)})};
  } else if (transition === 'whip') {
    const n = Math.min(scaleFrames(WHIP_FRAMES, fps), d);
    if (frame < n) {
      const t = interpolate(frame, [0, n], [0, 1], {...clamp, easing: Easing.bezier(0.2, 0.7, 0.2, 1)});
      const blur = whipBlur ? interpolate(t, [0, 0.5, 1], [90, 40, 0]) : 0;
      incomingStyle = {
        transform: `translateX(${(1 - t) * 100}%)`,
        filter: blur > 0.5 ? `url(#${blurId})` : undefined,
      };
      if (contiguousPrev) {
        underlay = (
          <AbsoluteFill style={{transform: `translateX(${-t * 100}%)`, filter: blur > 0.5 ? `url(#${blurId})` : undefined}}>
            <PrevTail prev={contiguousPrev} />
          </AbsoluteFill>
        );
      }
      return (
        <AbsoluteFill style={{backgroundColor: '#000', overflow: 'hidden'}}>
          <DirectionalBlur id={blurId} amount={blur} />
          {underlay}
          <AbsoluteFill style={incomingStyle}>
            <BeatVisual beat={beat} />
          </AbsoluteFill>
        </AbsoluteFill>
      );
    }
  }

  return (
    <AbsoluteFill style={{overflow: 'hidden'}}>
      {underlay}
      <AbsoluteFill style={{...incomingStyle, opacity: (incomingStyle.opacity as number | undefined ?? 1) * dipOut}}>
        <BeatVisual beat={beat} />
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/** Previous beat's picture continuing past its end (local time = its duration + our frame). */
const PrevTail: React.FC<{prev: RenderBeat}> = ({prev}) => (
  <Sequence from={-prev.duration_frames} layout="none">
    <BeatVisual beat={prev} />
  </Sequence>
);
