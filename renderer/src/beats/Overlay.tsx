import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame} from 'remotion';
import {alpha} from '../kit/common';
import {paperColours, useTheme} from '../kit/theme';
import {RenderOverlay} from '../types';

/** Entrance (spring) x exit (fade over last 8 frames). */
const useInOut = (duration: number, delay = 6) => {
  const frame = useCurrentFrame();
  const {fps} = useTheme();
  const enter = spring({frame: frame - delay, fps, config: {damping: 200, stiffness: 120}});
  const exit = interpolate(frame, [duration - 8, duration], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  return {enter, exit};
};

const shadow = '0 2px 18px rgba(0,0,0,0.55), 0 1px 3px rgba(0,0,0,0.5)';

/** Soft dark gradient behind overlay text so it reads on any picture. */
const Scrim: React.FC<{corner: 'tl' | 'bl'; opacity: number}> = ({corner, opacity}) => {
  const pos = {tl: '0% 0%', bl: '0% 100%'}[corner];
  return (
    <AbsoluteFill
      style={{
        opacity,
        background: `radial-gradient(ellipse 70% 60% at ${pos}, rgba(0,0,0,0.5) 0%, rgba(0,0,0,0.22) 45%, rgba(0,0,0,0) 100%)`,
      }}
    />
  );
};

/**
 * v1.9 paper-brand lower third: a torn-edge paper tab with ink type and the pen margin, so a name
 * over footage is visibly the same page the charts are drawn on.
 */
const PaperLowerThird: React.FC<{text: string; sub?: string; enter: number; exit: number}> = ({text, sub, enter, exit}) => {
  const {brand, type, u} = useTheme();
  const c = paperColours(brand);
  const pen = brand?.pen ?? c.margin;
  const tear = 'polygon(0 0, 100% 0, 98.6% 18%, 100% 36%, 98.9% 55%, 100% 74%, 98.7% 90%, 100% 100%, 0 100%)';
  return (
    <AbsoluteFill>
      <div style={{position: 'absolute', left: 110 * u, bottom: 230 * u, opacity: exit,
        transform: `translateY(${(1 - enter) * 30 * u}px) rotate(${-0.6 * enter}deg)`, transformOrigin: 'left bottom'}}>
        <div style={{position: 'relative', background: c.paper, clipPath: tear, opacity: enter,
          padding: `${16 * u}px ${56 * u}px ${16 * u}px ${44 * u}px`,
          boxShadow: `0 ${12 * u}px ${30 * u}px rgba(0,0,0,0.45)`}}>
          <div style={{position: 'absolute', left: 18 * u, top: 0, bottom: 0, width: 2.4 * u, background: alpha(pen, 0.8)}} />
          <div style={{fontFamily: type.heading, fontWeight: type.heading_weight ?? 400, letterSpacing: type.heading_tracking ?? 0,
            fontSize: 50 * u, color: c.ink, lineHeight: 1.08, whiteSpace: 'nowrap'}}>{text}</div>
          {sub ? (
            <div style={{fontFamily: type.body, fontSize: 21 * u, fontWeight: 600, letterSpacing: '0.13em',
              textTransform: 'uppercase', color: c.muted, marginTop: 8 * u, whiteSpace: 'nowrap'}}>{sub}</div>
          ) : null}
        </div>
      </div>
    </AbsoluteFill>
  );
};

export const BeatOverlay: React.FC<{overlay: RenderOverlay; duration: number}> = ({overlay, duration}) => {
  const {palette, type, u, brand} = useTheme();
  const {enter, exit} = useInOut(duration);
  const o = enter * exit;
  const text = overlay.text ?? '';
  const sub = overlay.subtext ?? undefined;

  switch (overlay.kind) {
    case 'date_stamp':
      return (
        <AbsoluteFill>
          <Scrim corner="tl" opacity={o} />
          <div style={{position: 'absolute', left: 110 * u, top: 96 * u, opacity: o}}>
            <div
              style={{
                width: 64 * u * enter,
                height: 3 * u,
                background: palette.accent,
                marginBottom: 20 * u,
              }}
            />
            <div
              style={{
                fontFamily: type.numeric,
                fontSize: 64 * u,
                fontWeight: 600,
                letterSpacing: '-0.01em',
                color: palette.text,
                lineHeight: 1,
                textShadow: shadow,
                fontVariantNumeric: 'tabular-nums',
                transform: `translateY(${(1 - enter) * 14 * u}px)`,
              }}
            >
              {text}
            </div>
            {sub ? (
              <div
                style={{
                  fontFamily: type.body,
                  fontSize: 22 * u,
                  fontWeight: 600,
                  letterSpacing: '0.2em',
                  textTransform: 'uppercase',
                  color: alpha(palette.text, 0.8),
                  marginTop: 14 * u,
                  textShadow: shadow,
                }}
              >
                {sub}
              </div>
            ) : null}
          </div>
        </AbsoluteFill>
      );

    case 'location':
      return (
        <AbsoluteFill>
          <Scrim corner="tl" opacity={o} />
          <div
            style={{
              position: 'absolute',
              left: 110 * u,
              top: 96 * u,
              opacity: o,
              display: 'flex',
              alignItems: 'flex-start',
              transform: `translateY(${(1 - enter) * 14 * u}px)`,
            }}
          >
            <svg width={30 * u} height={40 * u} viewBox="0 0 30 40" style={{marginRight: 18 * u, marginTop: 2 * u, flexShrink: 0}}>
              <path d="M15 1C7.3 1 1 7.2 1 14.9 1 25.5 15 39 15 39s14-13.5 14-24.1C29 7.2 22.7 1 15 1z" fill={palette.accent} />
              <circle cx="15" cy="14.5" r="5" fill={palette.background} />
            </svg>
            <div>
              <div
                style={{
                  fontFamily: type.body,
                  fontSize: 34 * u,
                  fontWeight: 700,
                  letterSpacing: '0.16em',
                  textTransform: 'uppercase',
                  color: palette.text,
                  textShadow: shadow,
                  lineHeight: 1.15,
                }}
              >
                {text}
              </div>
              {sub ? (
                <div
                  style={{
                    fontFamily: type.numeric,
                    fontSize: 22 * u,
                    letterSpacing: '0.08em',
                    color: alpha(palette.text, 0.75),
                    marginTop: 8 * u,
                    textShadow: shadow,
                  }}
                >
                  {sub}
                </div>
              ) : null}
            </div>
          </div>
        </AbsoluteFill>
      );

    case 'lower_third':
      if (brand?.card === 'paper') return <PaperLowerThird text={text} sub={sub} enter={enter} exit={exit} />;
      return (
        <AbsoluteFill>
          <Scrim corner="bl" opacity={o} />
          <div
            style={{
              position: 'absolute',
              left: 110 * u,
              bottom: 230 * u,
              opacity: exit,
              display: 'flex',
              alignItems: 'stretch',
            }}
          >
            <div style={{width: 5 * u, background: palette.accent, transform: `scaleY(${enter})`, transformOrigin: 'bottom'}} />
            <div
              style={{
                overflow: 'hidden',
                padding: `${12 * u}px ${110 * u}px ${14 * u}px ${26 * u}px`,
                background: `linear-gradient(90deg, rgba(0,0,0,${0.72 * enter}) 0%, rgba(0,0,0,${0.5 * enter}) 55%, rgba(0,0,0,0) 100%)`,
              }}
            >
              <div style={{transform: `translateX(${(1 - enter) * -110}%)`}}>
                <div
                  style={{
                    fontFamily: type.heading,
                    fontSize: 54 * u,
                    color: palette.text,
                    lineHeight: 1.1,
                    textShadow: shadow,
                    whiteSpace: 'nowrap',
                  }}
                >
                  {text}
                </div>
                {sub ? (
                  <div
                    style={{
                      fontFamily: type.body,
                      fontSize: 24 * u,
                      fontWeight: 600,
                      letterSpacing: '0.14em',
                      textTransform: 'uppercase',
                      color: palette.accent,
                      marginTop: 10 * u,
                      textShadow: shadow,
                      whiteSpace: 'nowrap',
                    }}
                  >
                    {sub}
                  </div>
                ) : null}
              </div>
            </div>
          </div>
        </AbsoluteFill>
      );

    case 'source_credit':
      return (
        <div
          style={{
            position: 'absolute',
            right: 60 * u,
            bottom: 44 * u,
            opacity: o * 0.9,
            fontFamily: type.body,
            fontSize: 20 * u,
            letterSpacing: '0.04em',
            color: alpha(palette.text, 0.85),
            textShadow: shadow,
            textAlign: 'right',
          }}
        >
          {text}
          {sub ? <span style={{color: alpha(palette.text, 0.6), marginLeft: 10 * u}}>{sub}</span> : null}
        </div>
      );

    case 'stat':
      // A solid card: reads on any picture, bright or dark.
      return (
        <div
          style={{
            position: 'absolute',
            right: 120 * u,
            top: '50%',
            transform: `translate(${(1 - enter) * 40 * u}px, -50%)`,
            opacity: o,
            maxWidth: 640 * u,
            padding: `${40 * u}px ${48 * u}px ${42 * u}px`,
            background: alpha(palette.background, 0.84),
            backdropFilter: `blur(${14 * u}px)`,
            borderLeft: `${4 * u}px solid ${palette.accent}`,
            borderRadius: 4 * u,
            boxShadow: `0 ${20 * u}px ${60 * u}px rgba(0,0,0,0.35)`,
          }}
        >
          <div
            style={{
              fontFamily: type.numeric,
              fontSize: 120 * u,
              fontWeight: 600,
              letterSpacing: '-0.03em',
              lineHeight: 1,
              color: palette.accent,
              fontVariantNumeric: 'tabular-nums',
            }}
          >
            {text}
          </div>
          {sub ? (
            <div
              style={{
                fontFamily: type.body,
                fontSize: 28 * u,
                lineHeight: 1.4,
                color: palette.text,
                marginTop: 20 * u,
                maxWidth: 520 * u,
              }}
            >
              {sub}
            </div>
          ) : null}
        </div>
      );

    default:
      return null;
  }
};

/** Small attribution line, bottom-left. */
export const CreditLine: React.FC<{text: string; duration: number}> = ({text, duration}) => {
  // A backed pill: over a document page a bare credit line collides with the page's own text.
  const {palette, type, u} = useTheme();
  const {enter, exit} = useInOut(duration, 4);
  return (
    <div
      style={{
        position: 'absolute',
        left: 48 * u,
        bottom: 36 * u,
        opacity: enter * exit * 0.95,
        fontFamily: type.body,
        fontSize: 20 * u,
        letterSpacing: '0.03em',
        color: alpha(palette.text, 0.9),
        background: alpha(palette.background, 0.88),
        padding: `${7 * u}px ${14 * u}px`,
        borderRadius: 4 * u,
        boxShadow: `0 ${4 * u}px ${16 * u}px rgba(0,0,0,0.18)`,
        maxWidth: 1100 * u,
      }}
    >
      {text}
    </div>
  );
};
