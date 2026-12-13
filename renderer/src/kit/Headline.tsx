import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {Backdrop, alpha, easeInOut, progress, str} from './common';
import {
  DeskShade,
  FauxLines,
  INK,
  INK_MUTED,
  INK_SOFT,
  MONO,
  MarkedText,
  Paper,
  SourceChip,
  findSpan,
  sweepProgress,
  useCardEntrance,
} from './evidence';
import {useSync} from './sync';
import {useTheme} from './theme';

export type HeadlineProps = {
  publication: string;
  headline: string;
  deck?: string;
  date?: string;
  byline?: string;
  style?: 'newspaper' | 'web' | 'wire';
  highlight?: string;
  source?: string;
};

/**
 * A recreated headline (newspaper page, web article or wire item). The publication name
 * is set in plain generic type: never a real masthead, logo or brand design.
 */
export const Headline: React.FC<{props: HeadlineProps; duration: number}> = ({props, duration}) => {
  const {palette, type, u, fps} = useTheme();
  const frame = useCurrentFrame();
  const sync = useSync();
  const style = props.style === 'web' || props.style === 'wire' ? props.style : 'newspaper';
  const headline = str(props.headline);
  const deck = props.deck ? str(props.deck) : '';
  const pub = str(props.publication);

  // Highlight lives in the headline, else in the deck.
  const hSpan = findSpan(headline, props.highlight);
  const dSpan = hSpan ? null : findSpan(deck, props.highlight);
  const hlChars = hSpan ? hSpan[1] - hSpan[0] : dSpan ? dSpan[1] - dSpan[0] : 0;

  // Wire copy types on; the others are on the page from the start.
  const typeEnd = style === 'wire' ? Math.min(duration * 0.38, Math.max(18, headline.length * 0.55)) + 8 : 0;
  const typed = style === 'wire' ? Math.floor(interpolate(frame, [8, typeEnd], [0, headline.length], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'})) : headline.length;

  const hlStart = sync.frameOf('highlight') ?? Math.max(style === 'wire' ? typeEnd + 6 : 22, Math.round(duration * 0.34));
  const sweep = sweepProgress(frame, hlStart, hlChars, fps);

  // Slow push-in on the whole page, a touch faster once the marker lands.
  const push = interpolate(frame, [0, duration], [1, 1.075]) + 0.02 * progress(frame, hlStart, 30, easeInOut);
  const tilt = style === 'wire' ? -0.8 : -1.6;
  const ent = useCardEntrance(tilt);
  const marker = alpha(palette.accent, 0.62);

  const long = headline.length > 70;
  let card: React.ReactNode;
  if (style === 'newspaper') {
    card = (
      <Paper color="#EDE6D6" style={{width: 1400 * u, minHeight: 1120 * u, padding: `${46 * u}px ${80 * u}px`}}>
        <div style={{textAlign: 'center', fontFamily: type.heading, fontWeight: 700, fontSize: 50 * u, letterSpacing: '0.1em', textTransform: 'uppercase', color: INK, lineHeight: 1.1}}>
          {pub}
        </div>
        <div style={{borderTop: `${3 * u}px solid ${INK}`, borderBottom: `${1 * u}px solid ${INK}`, height: 5 * u, marginTop: 20 * u}} />
        <div style={{textAlign: 'center', fontFamily: type.body, fontSize: 17 * u, letterSpacing: '0.16em', textTransform: 'uppercase', color: INK_SOFT, padding: `${9 * u}px 0`, minHeight: 17 * u}}>
          {props.date ?? ''}
        </div>
        <div style={{borderTop: `${1 * u}px solid ${INK}`, marginBottom: 34 * u}} />
        <div style={{fontFamily: type.heading, fontWeight: 700, fontSize: (long ? 70 : 88) * u, lineHeight: 1.04, letterSpacing: '-0.012em', color: INK, textWrap: 'balance'}}>
          <MarkedText text={headline} span={hSpan} p={sweep} color={marker} />
        </div>
        {deck ? (
          <div style={{fontFamily: type.heading, fontStyle: 'italic', fontSize: 36 * u, lineHeight: 1.3, color: INK_SOFT, marginTop: 22 * u, maxWidth: 1120 * u, textWrap: 'balance'}}>
            <MarkedText text={deck} span={dSpan} p={sweep} color={marker} />
          </div>
        ) : null}
        {props.byline ? (
          <div style={{fontFamily: type.body, fontSize: 18 * u, fontWeight: 600, letterSpacing: '0.14em', textTransform: 'uppercase', color: INK_MUTED, marginTop: 24 * u}}>
            {props.byline}
          </div>
        ) : null}
        <div style={{borderTop: `${1 * u}px solid ${alpha(INK, 0.35)}`, margin: `${26 * u}px 0 ${26 * u}px`}} />
        <FauxLines rows={18} width={1240} columns={4} columnGap={34} rowHeight={9} gap={15} seed={3} />
      </Paper>
    );
  } else if (style === 'web') {
    card = (
      <Paper color="#FAFAF7" grainy={false} style={{width: 1380 * u, minHeight: 1100 * u, borderRadius: 10 * u}}>
        <div style={{display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: `${26 * u}px ${70 * u}px`, borderBottom: `${1 * u}px solid rgba(0,0,0,0.12)`}}>
          <span style={{fontFamily: type.body, fontWeight: 800, fontSize: 30 * u, letterSpacing: '-0.01em', color: INK}}>{pub}</span>
          <span style={{display: 'flex', gap: 14 * u}}>
            {[0, 1, 2].map((i) => (
              <span key={i} style={{width: 70 * u, height: 8 * u, borderRadius: 4 * u, background: 'rgba(0,0,0,0.12)'}} />
            ))}
          </span>
        </div>
        <div style={{padding: `${46 * u}px ${70 * u}px 0`}}>
          <div style={{width: 64 * u, height: 6 * u, background: palette.accent, marginBottom: 26 * u}} />
          <div style={{fontFamily: type.body, fontWeight: 800, fontSize: (long ? 62 : 76) * u, lineHeight: 1.08, letterSpacing: '-0.025em', color: INK, textWrap: 'balance'}}>
            <MarkedText text={headline} span={hSpan} p={sweep} color={marker} />
          </div>
          {deck ? (
            <div style={{fontFamily: type.body, fontSize: 32 * u, lineHeight: 1.4, color: INK_SOFT, marginTop: 22 * u, maxWidth: 1120 * u, textWrap: 'balance'}}>
              <MarkedText text={deck} span={dSpan} p={sweep} color={marker} />
            </div>
          ) : null}
          <div style={{display: 'flex', alignItems: 'center', gap: 16 * u, marginTop: 30 * u, fontFamily: type.body, fontSize: 21 * u, color: INK_MUTED}}>
            <span style={{width: 40 * u, height: 40 * u, borderRadius: '50%', background: 'rgba(0,0,0,0.14)'}} />
            {props.byline ? <span style={{fontWeight: 600, color: INK_SOFT}}>{props.byline}</span> : null}
            {props.date ? <span>{props.date}</span> : null}
          </div>
          <div style={{borderTop: `${1 * u}px solid rgba(0,0,0,0.1)`, margin: `${30 * u}px 0 ${30 * u}px`}} />
          <FauxLines rows={14} width={1060} rowHeight={11} gap={21} seed={4} />
        </div>
      </Paper>
    );
  } else {
    const cursorOn = Math.floor(frame / (fps / 4)) % 2 === 0;
    card = (
      <Paper color="#F2F1EC" grainy={false} style={{width: 1400 * u, borderRadius: 6 * u}}>
        <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center', background: '#1C1E23', padding: `${16 * u}px ${44 * u}px`, fontFamily: MONO, fontSize: 22 * u, letterSpacing: '0.12em', color: '#E9E7E0', textTransform: 'uppercase'}}>
          <span style={{display: 'flex', alignItems: 'center', gap: 14 * u}}>
            <span style={{width: 12 * u, height: 12 * u, borderRadius: '50%', background: palette.negative}} />
            {pub}
          </span>
          <span style={{color: '#A7A59E'}}>{props.date ?? ''}</span>
        </div>
        <div style={{padding: `${44 * u}px ${56 * u}px ${50 * u}px`, borderLeft: `${8 * u}px solid ${palette.accent}`, marginLeft: 0}}>
          <div style={{fontFamily: MONO, fontWeight: 700, fontSize: (long ? 46 : 56) * u, lineHeight: 1.22, color: INK, textTransform: 'uppercase', minHeight: 140 * u}}>
            <MarkedText text={headline.slice(0, typed)} span={hSpan && typed >= hSpan[1] ? hSpan : null} p={sweep} color={marker} />
            {typed < headline.length || frame < typeEnd + 12 ? (
              <span style={{display: 'inline-block', width: '0.6em', height: '1em', verticalAlign: '-0.12em', background: cursorOn ? INK : 'transparent', marginLeft: 4 * u}} />
            ) : null}
          </div>
          {deck ? (
            <div style={{fontFamily: MONO, fontSize: 28 * u, lineHeight: 1.45, color: INK_SOFT, marginTop: 26 * u, opacity: progress(frame, typeEnd, 12)}}>
              <MarkedText text={deck} span={dSpan} p={sweep} color={marker} />
            </div>
          ) : null}
          {props.byline ? (
            <div style={{fontFamily: MONO, fontSize: 20 * u, color: INK_MUTED, marginTop: 26 * u, letterSpacing: '0.06em', opacity: progress(frame, typeEnd + 4, 12)}}>
              {props.byline}
            </div>
          ) : null}
          <div style={{marginTop: 34 * u, opacity: 0.8 * progress(frame, typeEnd + 6, 14)}}>
            <FauxLines rows={4} width={1180} rowHeight={10} gap={20} seed={9} />
          </div>
        </div>
      </Paper>
    );
  }

  return (
    <Backdrop duration={duration} lift={{x: 50, y: 40}}>
      <DeskShade />
      <AbsoluteFill style={{transform: `scale(${push})`, transformOrigin: '50% 34%'}}>
        <AbsoluteFill style={{alignItems: 'center', paddingTop: (style === 'wire' ? 200 : 96) * u}}>
          <div
            style={{
              transform: ent.transform,
              opacity: ent.opacity,
              boxShadow: `0 ${50 * u}px ${120 * u}px rgba(0,0,0,0.6), 0 ${10 * u}px ${30 * u}px rgba(0,0,0,0.45)`,
              borderRadius: style === 'newspaper' ? 0 : 10 * u,
            }}
          >
            {card}
          </div>
        </AbsoluteFill>
      </AbsoluteFill>
      <SourceChip text={props.source} />
    </Backdrop>
  );
};
