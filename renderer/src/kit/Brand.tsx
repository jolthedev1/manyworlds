import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {RenderBeat} from '../types';
import {paperColours, useTheme} from './theme';

/**
 * v1.9 channel mark: the channel name in a small tab with the pen tick, in a top corner of every
 * frame. Ink on paper graphics, paper-white over footage; it fades in after the cold open's
 * first seconds so the opening image is clean, and sits back (low opacity) the rest of the time.
 */
export const ChannelBug: React.FC<{beats: RenderBeat[]}> = ({beats}) => {
  const {brand, type, u, fps, width} = useTheme();
  const frame = useCurrentFrame();
  if (!brand) return null;
  const c = paperColours(brand);
  const pen = brand.pen ?? c.margin;
  const current = beats.find((b) => frame >= b.start_frame && frame < b.start_frame + b.duration_frames);
  const onPaper = brand.card === 'paper' && current?.kind === 'graphic' && !current?.backdrop?.src;
  const fade = interpolate(frame, [2.5 * fps, 3.3 * fps], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const ink = onPaper ? c.ink : '#FFFFFF';
  const right = brand.bug_corner !== 'top_left';
  return (
    <AbsoluteFill data-qc="chrome" style={{pointerEvents: 'none'}}>
      <div
        style={{
          position: 'absolute',
          top: 44 * u,
          [right ? 'right' : 'left']: 54 * u,
          display: 'flex',
          alignItems: 'center',
          gap: 12 * u,
          opacity: fade * (onPaper ? 0.9 : 0.78),
          filter: onPaper ? undefined : `drop-shadow(0 ${2 * u}px ${6 * u}px rgba(0,0,0,0.55))`,
        }}
      >
        <svg width={30 * u} height={30 * u} viewBox="0 0 30 30">
          <rect x={2} y={2} width={26} height={26} fill="none" stroke={ink} strokeWidth={2.6} />
          <path d="M7 16 L13 22 L25 6" fill="none" stroke={pen} strokeWidth={4.2} strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        <div
          style={{
            fontFamily: type.heading,
            fontWeight: 800,
            fontSize: 25 * u,
            letterSpacing: '0.16em',
            color: ink,
            textTransform: 'uppercase',
            lineHeight: 1,
            whiteSpace: 'nowrap',
            maxWidth: width * 0.3,
          }}
        >
          {brand.name}
        </div>
      </div>
    </AbsoluteFill>
  );
};
