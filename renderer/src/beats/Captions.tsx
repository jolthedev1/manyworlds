import React from 'react';
import {interpolate, useCurrentFrame} from 'remotion';
import {overFootage, useTheme} from '../kit/theme';
import {RenderCaption} from '../types';
import {CAPTION_TOKENS} from '../kit/stage/tokens';

/** Burned-in subtitles: lower-center, clean sans, soft dark plate. */
export const Captions: React.FC<{captions: RenderCaption[]}> = ({captions}) => {
  const frame = useCurrentFrame();
  const {type, u, palette} = useTheme();
  const active = captions.find((c) => frame >= c.start_frame && frame < c.end_frame);
  if (!active) return null;
  const len = active.end_frame - active.start_frame;
  const fade = Math.min(3, Math.floor(len / 3));
  const o = interpolate(
    frame,
    [active.start_frame, active.start_frame + fade, active.end_frame - fade, active.end_frame],
    [0, 1, 1, 0],
    {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'},
  );
  return (
    <div
      data-qc="caption"
      style={{
        position: 'absolute',
        left: 0,
        right: 0,
        bottom: 84 * u,
        display: 'flex',
        justifyContent: 'center',
        opacity: fade > 0 ? o : 1,
      }}
    >
      <div
        style={{
          maxWidth: 1280 * u,
          fontFamily: type.body,
          fontSize: 40 * u,
          fontWeight: 500,
          lineHeight: 1.5,
          color: overFootage(palette),
          textAlign: 'center',
          textWrap: 'balance',
        }}
      >
        {/* Inline span + box-decoration-break: the plate hugs each wrapped line. */}
        <span
          style={{
            background: 'rgba(8,9,11,0.72)',
            padding: `${6 * u}px ${18 * u}px`,
            borderRadius: 6 * u,
            boxDecorationBreak: 'clone',
            WebkitBoxDecorationBreak: 'clone',
          }}
        >
          {active.text}
        </span>
      </div>
    </div>
  );
};

// ---------------------------------------------------------------- v1.1 word_highlight

type Word = {text: string; start: number; end: number};

/** Caption words: the plan's timed words, or (fallback) the text spread by word length. */
const wordsOf = (c: RenderCaption): Word[] => {
  if (Array.isArray(c.words) && c.words.length) {
    return c.words
      .map((w) => ({text: String(w.text ?? '').trim(), start: Number(w.start_frame), end: Number(w.end_frame)}))
      .filter((w) => w.text && Number.isFinite(w.start) && Number.isFinite(w.end));
  }
  const parts = c.text.split(/\s+/).filter(Boolean);
  const total = parts.reduce((a, p) => a + p.length + 1, 0) || 1;
  const span = c.end_frame - c.start_frame;
  let acc = 0;
  return parts.map((p) => {
    const start = c.start_frame + (span * acc) / total;
    acc += p.length + 1;
    return {text: p, start, end: c.start_frame + (span * acc) / total};
  });
};

/** Group words into short "pages" (Shorts style: a few words at a time). */
const paginate = (words: Word[], maxChars: number): Word[][] => {
  const pages: Word[][] = [];
  let cur: Word[] = [];
  let len = 0;
  for (const w of words) {
    if (cur.length && len + 1 + w.text.length > maxChars) {
      pages.push(cur);
      cur = [];
      len = 0;
    }
    cur.push(w);
    len += (len ? 1 : 0) + w.text.length;
    if (/[.!?;:,]$/.test(w.text) && cur.length >= 2 && len > maxChars * 0.45) {
      pages.push(cur);
      cur = [];
      len = 0;
    }
  }
  if (cur.length) pages.push(cur);
  return pages;
};

/**
 * Big bold centred captions with the word being spoken lit in the accent colour.
 * Works for 16:9 (lower centre) and vertical 9:16 (centred at ~66% height, above the
 * platform UI). Words come from caption.words; without them they are spread by length.
 */
export const WordCaptions: React.FC<{captions: RenderCaption[]}> = ({captions}) => {
  const frame = useCurrentFrame();
  const {type, palette, width, height, stage} = useTheme();
  // One accent and one caption face: on a Stage plan the caption marks the spoken word in the STAGE accent and
  // sets in the stage's label face (the plan palette's accent is the pre-Stage kit colour: two oranges on screen).
  const mark = stage ? stage.accent : palette.accent;
  const face = stage ? stage[CAPTION_TOKENS.fontRole as 'label'] : type.body;
  const vertical = height > width;
  const cu = vertical ? width / 1080 : Math.min(width / 1920, height / 1080);
  const active = captions.find((c) => frame >= c.start_frame && frame < c.end_frame);
  if (!active) return null;
  const words = wordsOf(active);
  if (!words.length) return null;
  const pages = paginate(words, vertical ? 16 : 26);
  // A page is on screen from its first word until the next page's first word.
  let pi = 0;
  for (let i = 0; i < pages.length; i++) if (frame >= pages[i][0].start) pi = i;
  const page = pages[pi];
  const pageStart = pi === 0 ? active.start_frame : page[0].start;
  const enter = interpolate(frame, [pageStart, pageStart + 4], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const exit = interpolate(frame, [active.end_frame - 3, active.end_frame], [1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const fontSize = (vertical ? CAPTION_TOKENS.sizePxVertical : CAPTION_TOKENS.sizePx) * cu;
  const stroke = (vertical ? 10 : 8) * cu;

  return (
    <div
      data-qc="caption"
      style={{
        position: 'absolute',
        left: 0,
        right: 0,
        ...(vertical ? {top: height * 0.62} : {bottom: 96 * cu}),
        display: 'flex',
        justifyContent: 'center',
        opacity: enter * exit,
        transform: `scale(${0.94 + 0.06 * enter})`,
        transformOrigin: '50% 50%',
      }}
    >
      <div
        style={{
          maxWidth: (vertical ? 920 : 1500) * cu,
          fontFamily: face,
          fontWeight: CAPTION_TOKENS.weight,
          fontSize,
          lineHeight: 1.12,
          letterSpacing: '-0.01em',
          textAlign: 'center',
          textWrap: 'balance',
          color: '#FFFFFF',
          // A soft plate: over a document page an outline alone fights the page's own text
          background: 'rgba(10,14,20,0.74)',
          padding: `${10 * cu}px ${28 * cu}px ${14 * cu}px`,
          borderRadius: 10 * cu,
          boxShadow: `0 ${6 * cu}px ${28 * cu}px rgba(0,0,0,0.35)`,
        }}
      >
        {page.map((w, i) => {
          const on = frame >= w.start && frame < w.end;
          const pop = interpolate(frame, [w.start, w.start + 3, w.start + 7], [0, 1, 0.6], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
          });
          return (
            <React.Fragment key={i}>
              <span
                style={{
                  display: 'inline-block',
                  color: on ? mark : CAPTION_TOKENS.text,
                  transform: `scale(${on ? 1 + 0.07 * pop : 1})`,
                  WebkitTextStroke: `${stroke}px rgba(0,0,0,0.9)`,
                  paintOrder: 'stroke fill',
                  textShadow: `0 ${4 * cu}px ${18 * cu}px rgba(0,0,0,0.55)`,
                  // Explicit gap: the outline would otherwise eat the word space.
                  marginRight: i < page.length - 1 ? '0.24em' : 0,
                }}
              >
                {w.text}
              </span>
              {i < page.length - 1 ? ' ' : ''}
            </React.Fragment>
          );
        })}
      </div>
    </div>
  );
};
