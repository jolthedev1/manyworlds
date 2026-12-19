import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {Backdrop, CUT_FLOOR, Plate, Rise, Rule, cutFloor, str, useEnter} from './common';
import {useTheme} from './theme';

/** A quote's words on the cut frame, before each brightens in reading order: the cut floor, so the cut shows the quote. */
export const QUOTE_WORD_FLOOR = CUT_FLOOR;

export type QuoteProps = {
  text: string;
  author?: string;
  role?: string;
  year?: string | number;
  background_src?: string;
};

export const Quote: React.FC<{props: QuoteProps; duration: number}> = ({props, duration}) => {
  const {palette, type, u, fps, paper} = useTheme();
  // v2.1: on paper the picture is a printed plate on the left; the quote is set larger beside it.
  const plate = paper && props.background_src ? props.background_src : null;
  const frame = useCurrentFrame();
  const text = str(props.text).replace(/^["“]+|["”]+$/g, '');
  const words = text.split(/\s+/).filter(Boolean);
  const len = text.length;
  const fontSize = (len < 70 ? (plate ? 84 : 76) : len < 140 ? 62 : len < 220 ? 52 : 44) * u;

  // Words brighten in reading order across ~45% of the beat (max ~3 s).
  const readStart = 8;
  const readDur = Math.min(3 * fps, Math.max(12, duration * 0.45));
  const per = readDur / Math.max(1, words.length);
  const mark = useEnter(0);
  const meta = [props.role, props.year].filter((x) => x !== undefined && x !== null && x !== '').join(', ');

  return (
    <Backdrop image={props.background_src} duration={duration} imageOpacity={0.3} lift={{x: 35, y: 45}}>
      {plate ? <Plate src={plate} x={130} y={150} w={560} h={780} duration={duration} focusX={40} /> : null}
      <AbsoluteFill style={{justifyContent: 'center', padding: plate ? `0 ${150 * u}px 0 ${900 * u}px` : `0 ${260 * u}px 0 ${300 * u}px`}}>
        <div
          style={{
            fontFamily: type.heading,
            fontSize,
            lineHeight: 1.28,
            fontWeight: Math.min(600, type.heading_weight ?? 400),
            letterSpacing: type.heading_tracking ?? '-0.005em',
            color: palette.text,
            maxWidth: (plate ? 870 : 1350) * u,
            textWrap: 'pretty',
            position: 'relative',
          }}
        >
          <div
            style={{
              position: 'absolute',
              left: (plate ? -128 : -150) * u,
              top: -0.55 * fontSize - 40 * u,
              fontFamily: type.heading,
              fontSize: 280 * u,
              lineHeight: 1,
              color: palette.accent,
              opacity: 0.9 * cutFloor(mark), // the mark is on the cut frame (was 0: a bare ground frame at the cut)
              transform: `translateY(${(1 - mark) * 30 * u}px)`,
            }}
          >
            &ldquo;
          </div>
          {words.map((w, i) => {
            // the words brighten in reading order from the cut floor (was 0.12: the cut frame read as an empty ground,
            // ep02 u028/u030/u109 flashed bare green at the join)
            const o = interpolate(frame, [readStart + i * per, readStart + i * per + 8], [QUOTE_WORD_FLOOR, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
            });
            return (
              <span key={i} style={{opacity: o}}>
                {w}
                {i < words.length - 1 ? ' ' : ''}
              </span>
            );
          })}
        </div>
        {props.author ? (
          <div style={{display: 'flex', alignItems: 'center', marginTop: 56 * u}}>
            <Rule width={56} delay={readStart + readDur * 0.6} style={{marginRight: 24 * u}} />
            <Rise delay={readStart + readDur * 0.6 + 4} distance={12}>
              <div
                style={{
                  fontFamily: type.label ?? type.body,
                  fontSize: 26 * u,
                  fontWeight: 600,
                  letterSpacing: '0.16em',
                  textTransform: 'uppercase',
                  color: palette.text,
                }}
              >
                {props.author}
                {meta ? (
                  <span style={{color: palette.muted, fontWeight: 400, letterSpacing: '0.06em', textTransform: 'none', marginLeft: 18 * u}}>
                    {meta}
                  </span>
                ) : null}
              </div>
            </Rise>
          </div>
        ) : null}
      </AbsoluteFill>
    </Backdrop>
  );
};
