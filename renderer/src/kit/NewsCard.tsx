import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {Backdrop, alpha, str} from './common';
import {
  DeskShade,
  INK,
  INK_MUTED,
  INK_SOFT,
  MONO,
  MarkedText,
  Paper,
  SourceChip,
  findSpan,
  initials,
  sweepProgress,
  useCardEntrance,
} from './evidence';
import {useSync} from './sync';
import {useTheme} from './theme';

export type NewsCardProps = {
  kind?: 'transcript' | 'wire' | 'post';
  outlet?: string;
  speaker?: string;
  role?: string;
  text: string;
  date?: string;
  highlight?: string;
  source?: string;
};

/**
 * Earnings-call transcript excerpt, wire item or social post, in a neutral generic card
 * (no real platform marks). Text reads on word by word; then the highlight is marked.
 */
export const NewsCard: React.FC<{props: NewsCardProps; duration: number}> = ({props, duration}) => {
  const {palette, type, u, fps} = useTheme();
  const frame = useCurrentFrame();
  const sync = useSync();
  const kind = props.kind === 'wire' || props.kind === 'post' ? props.kind : 'transcript';
  const text = str(props.text).replace(/^["“]|["”]$/g, '');
  const span = findSpan(text, props.highlight);

  // Reading reveal: words brighten in order over ~30% of the beat (max 2.2 s).
  const readStart = 10;
  const readDur = Math.min(2.2 * fps, Math.max(12, duration * 0.3));
  const words = text.match(/\S+\s*/g) ?? [text];
  const hlStart = sync.frameOf('highlight') ?? Math.round(Math.max(readStart + readDur + 4, duration * 0.42));
  const sweep = sweepProgress(frame, hlStart, span ? span[1] - span[0] : 0, fps);
  const push = interpolate(frame, [0, duration], [1, 1.05]);
  const ent = useCardEntrance(kind === 'post' ? 0.8 : -0.9);
  const marker = alpha(palette.accent, 0.62);
  const len = text.length;
  const textSize = (len > 220 ? 36 : len > 140 ? 42 : 50) * u;

  // Per-word opacity, with the marker applied per char range.
  let pos = 0;
  const body = words.map((w, i) => {
    const a = pos;
    pos += w.length;
    const wp = interpolate(frame, [readStart + (readDur * i) / words.length, readStart + (readDur * i) / words.length + 6], [0.12, 1], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    });
    let local: [number, number] | null = null;
    let p = 0;
    if (span && a < span[1] && a + w.length > span[0]) {
      local = [Math.max(0, span[0] - a), Math.min(w.length, span[1] - a)];
      // Sequential sweep across words of the highlight.
      const t0 = (Math.max(a, span[0]) - span[0]) / (span[1] - span[0]);
      const t1 = (Math.min(a + w.length, span[1]) - span[0]) / (span[1] - span[0]);
      p = Math.max(0, Math.min(1, (sweep - t0) / Math.max(1e-6, t1 - t0)));
    }
    return (
      <span key={i} style={{opacity: wp}}>
        <MarkedText text={w} span={local} p={p} color={marker} />
      </span>
    );
  });

  let card: React.ReactNode;
  if (kind === 'transcript') {
    card = (
      <Paper color="#F4F2EC" style={{width: 1320 * u, borderRadius: 8 * u, padding: `${40 * u}px ${70 * u}px ${56 * u}px`}}>
        <div style={{display: 'flex', justifyContent: 'space-between', fontFamily: type.body, fontSize: 19 * u, fontWeight: 600, letterSpacing: '0.16em', textTransform: 'uppercase', color: INK_MUTED}}>
          <span>{props.outlet ?? 'Call transcript'}</span>
          <span>{props.date ?? ''}</span>
        </div>
        <div style={{borderTop: `${1.5 * u}px solid ${alpha(INK, 0.25)}`, margin: `${18 * u}px 0 ${34 * u}px`}} />
        <div style={{display: 'flex', alignItems: 'center', gap: 22 * u, marginBottom: 30 * u}}>
          <div style={{width: 74 * u, height: 74 * u, borderRadius: '50%', background: '#2A2D33', color: '#EDEBE4', display: 'flex', alignItems: 'center', justifyContent: 'center', fontFamily: type.body, fontWeight: 700, fontSize: 28 * u, letterSpacing: '0.04em'}}>
            {initials(props.speaker)}
          </div>
          <div>
            <div style={{fontFamily: type.body, fontWeight: 700, fontSize: 32 * u, color: INK}}>{props.speaker ?? 'Speaker'}</div>
            {props.role ? <div style={{fontFamily: type.body, fontSize: 23 * u, color: INK_MUTED, marginTop: 4 * u}}>{props.role}</div> : null}
          </div>
        </div>
        <div style={{display: 'flex', gap: 26 * u}}>
          <div style={{width: 5 * u, flexShrink: 0, background: palette.accent, borderRadius: 3 * u}} />
          <div style={{fontFamily: type.heading, fontSize: textSize, lineHeight: 1.38, color: INK, textWrap: 'pretty'}}>{body}</div>
        </div>
      </Paper>
    );
  } else if (kind === 'wire') {
    card = (
      <Paper color="#F2F1EC" grainy={false} style={{width: 1360 * u, borderRadius: 6 * u}}>
        <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center', background: '#1C1E23', padding: `${16 * u}px ${44 * u}px`, fontFamily: MONO, fontSize: 21 * u, letterSpacing: '0.12em', color: '#E9E7E0', textTransform: 'uppercase'}}>
          <span style={{display: 'flex', alignItems: 'center', gap: 14 * u}}>
            <span style={{width: 11 * u, height: 11 * u, borderRadius: '50%', background: palette.negative}} />
            {props.outlet ?? 'Wire'}
          </span>
          <span style={{color: '#A7A59E'}}>{props.date ?? ''}</span>
        </div>
        <div style={{padding: `${40 * u}px ${56 * u}px ${48 * u}px`, borderLeft: `${8 * u}px solid ${palette.accent}`}}>
          {props.speaker ? (
            <div style={{fontFamily: MONO, fontSize: 22 * u, fontWeight: 700, color: INK_SOFT, letterSpacing: '0.08em', textTransform: 'uppercase', marginBottom: 20 * u}}>
              {props.speaker}
              {props.role ? <span style={{fontWeight: 400, color: INK_MUTED}}>{`  ·  ${props.role}`}</span> : null}
            </div>
          ) : null}
          <div style={{fontFamily: MONO, fontSize: textSize * 0.86, lineHeight: 1.45, color: INK}}>{body}</div>
        </div>
      </Paper>
    );
  } else {
    card = (
      <div style={{width: 1180 * u, borderRadius: 26 * u, background: '#FFFFFF', padding: `${42 * u}px ${54 * u}px ${36 * u}px`}}>
        <div style={{display: 'flex', alignItems: 'center', gap: 20 * u}}>
          <div style={{width: 78 * u, height: 78 * u, borderRadius: '50%', background: `linear-gradient(135deg, ${palette.accent_2}, #2A2D33)`, color: '#FFF', display: 'flex', alignItems: 'center', justifyContent: 'center', fontFamily: type.body, fontWeight: 700, fontSize: 28 * u}}>
            {initials(props.speaker)}
          </div>
          <div style={{flex: 1}}>
            <div style={{fontFamily: type.body, fontWeight: 700, fontSize: 30 * u, color: INK}}>{props.speaker ?? 'Account'}</div>
            <div style={{fontFamily: type.body, fontSize: 22 * u, color: INK_MUTED, marginTop: 2 * u}}>{[props.role, props.outlet].filter(Boolean).join(' · ')}</div>
          </div>
        </div>
        <div style={{fontFamily: type.body, fontSize: textSize * 0.92, lineHeight: 1.4, color: INK, marginTop: 30 * u, textWrap: 'pretty'}}>{body}</div>
        <div style={{borderTop: `${1 * u}px solid rgba(0,0,0,0.1)`, marginTop: 30 * u, paddingTop: 18 * u, fontFamily: type.body, fontSize: 21 * u, color: INK_MUTED}}>
          {props.date ?? ''}
        </div>
      </div>
    );
  }

  return (
    <Backdrop duration={duration} lift={{x: 50, y: 45}}>
      <DeskShade />
      <AbsoluteFill style={{transform: `scale(${push})`, justifyContent: 'center', alignItems: 'center', paddingBottom: 90 * u}}>
        <div
          style={{
            transform: ent.transform,
            opacity: ent.opacity,
            borderRadius: kind === 'post' ? 26 * u : 8 * u,
            boxShadow: `0 ${44 * u}px ${110 * u}px rgba(0,0,0,0.6), 0 ${8 * u}px ${24 * u}px rgba(0,0,0,0.4)`,
          }}
        >
          {card}
        </div>
      </AbsoluteFill>
      <SourceChip text={props.source} />
    </Backdrop>
  );
};
