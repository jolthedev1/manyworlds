import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {Backdrop, CUT_FLOOR, Plate, Rise, Rule, cutFloor, str, useEnter} from './common';
import {useTheme} from './theme';
import {measure} from './stage/parts';

/** A quote's words on the cut frame, before each brightens in reading order: the cut floor, so the cut shows the quote. */
export const QUOTE_WORD_FLOOR = CUT_FLOOR;

/** The quote's set lines: words filled greedily to `maxW` (1080 units; `widthOf` measures a line). The column is
 *  then as wide as its longest line, so a ragged block centres as a block. Was: the browser wrapped the words in a
 *  1350px column set from x 300, so short lines left the right third empty (ep02 u028, ep01 u067: right margin
 *  3.2x the left). Exported for the test. */
export const quoteLines = (words: string[], widthOf: (s: string) => number, maxW: number): string[] => {
  const lines: string[] = [];
  let cur = '';
  for (const w of words) {
    const next = cur ? `${cur} ${w}` : w;
    if (cur && widthOf(next) > maxW) {
      lines.push(cur);
      cur = w;
    } else {
      cur = next;
    }
  }
  if (cur) lines.push(cur);
  return lines;
};
/** 1080 px the opening mark hangs left of the column (no plate): the column sits this much right of centre, so the
 *  mark and the lines centre as one group. */
export const QUOTE_MARK_HANG = 150;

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
  // the set lines, measured in the heading face (1080 units)
  const size = fontSize / u;
  const weight = Math.min(600, type.heading_weight ?? 400);
  const track = parseFloat(String(type.heading_tracking ?? '-0.005em')) || 0;
  const widthOf = (line: string) => measure(line, type.heading, size, weight) + track * size * line.length;
  const maxW = plate ? 870 : 1350;
  const lines = quoteLines(words, widthOf, maxW);
  const colW = Math.min(maxW, Math.max(...lines.map(widthOf)) * 1.03 + 4);
  const firstOf = lines.map((_, li) => lines.slice(0, li).reduce((n, l) => n + l.split(' ').length, 0));

  return (
    <Backdrop image={props.background_src} duration={duration} imageOpacity={0.3} lift={{x: 35, y: 45}}>
      {plate ? <Plate src={plate} x={130} y={150} w={560} h={780} duration={duration} focusX={40} /> : null}
      <AbsoluteFill style={{justifyContent: 'center', alignItems: plate ? 'flex-start' : 'center',
        padding: plate ? `0 ${150 * u}px 0 ${900 * u}px` : `0 0 0 ${QUOTE_MARK_HANG * u}px`}}>
        <div style={{width: colW * u}}>
        <div
          style={{
            fontFamily: type.heading,
            fontSize,
            lineHeight: 1.28,
            fontWeight: Math.min(600, type.heading_weight ?? 400),
            letterSpacing: type.heading_tracking ?? '-0.005em',
            color: palette.text,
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
          {lines.map((line, li) => (
            <div key={li} style={{whiteSpace: 'nowrap'}}>
              {line.split(' ').map((w, j, ws) => {
                const i = firstOf[li] + j;
                // the words brighten in reading order from the cut floor (was 0.12: the cut frame read as an empty
                // ground, ep02 u028/u030/u109 flashed bare green at the join)
                const o = interpolate(frame, [readStart + i * per, readStart + i * per + 8], [QUOTE_WORD_FLOOR, 1], {
                  extrapolateLeft: 'clamp',
                  extrapolateRight: 'clamp',
                });
                return (
                  <span key={j} style={{opacity: o}}>
                    {w}
                    {j < ws.length - 1 ? ' ' : ''}
                  </span>
                );
              })}
            </div>
          ))}
        </div>
        {props.author ? (
          <div style={{display: 'flex', alignItems: 'center', marginTop: 56 * u, whiteSpace: 'nowrap'}}>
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
        </div>
      </AbsoluteFill>
    </Backdrop>
  );
};
