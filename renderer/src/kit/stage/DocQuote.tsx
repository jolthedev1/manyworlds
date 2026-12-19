import React from 'react';
import {AbsoluteFill, Img, interpolate, useCurrentFrame} from 'remotion';
import {alpha, cutFloor, easeOut, progress, resolveSrc, str} from '../common';
import {useWorld} from '../worlds/active';
import {useSync} from '../sync';
import {StageTheme, useStage, useTheme} from '../theme';
import {mix} from './tokens';
import {Label, Pill, measure, useLand} from './parts';
import {StageBackdrop, seedOf} from './Stage';
import {slot, useMicro, arrive, useArrival} from '../../motion/context';
import {sheenLayer} from '../../motion/micro';

export type DocQuoteProps = {
  text: string;
  highlight?: string;
  source: string;
  doc_label?: string;
  thumb_src?: string;
  thumb_mark?: {x: number; y: number; w: number; h: number};
  thumb_focus_y?: number;
  ghost?: string;
};

export const DOCQUOTE_MAX_LINES = 4;
/** The source line under the quote (1080p px). */
export const DOCQUOTE_SOURCE_PX = 24;

/** The quoted words without their own outer quote marks: the card draws the marks. Was: a source text that kept
 *  its marks printed doubled ('\u201C\u201CBoth', salad_back u006, u019, u042) or a lone closing mark (u143). */
export const stripOuterQuotes = (t: string): string => str(t).trim().replace(/^["\u201C\u201D\u201E]+\s*/, '').replace(/\s*["\u201C\u201D]+$/, '').trim();

type Line = {text: string; start: number; end: number};

/** Greedy wrap by measured width; returns lines with their char offsets into `text`. */
const wrap = (text: string, family: string, size: number, maxW: number): Line[] => {
  const words = text.split(/\s+/).filter(Boolean);
  const lines: Line[] = [];
  let cur = '';
  let start = 0;
  let cursor = 0;
  for (const wd of words) {
    const at = text.indexOf(wd, cursor);
    cursor = at + wd.length;
    const next = cur ? `${cur} ${wd}` : wd;
    if (cur && measure(next, family, size, 500) > maxW) {
      lines.push({text: cur, start, end: start + cur.length});
      cur = wd;
      start = at;
    } else {
      if (!cur) start = at;
      cur = next;
    }
  }
  if (cur) lines.push({text: cur, start, end: start + cur.length});
  return lines;
};

/**
 * v2.5 DocQuote: the words of a filing, retypeset on the Stage instead of a raw crop of the page. Two to
 * four lines in the serif, a highlighter sweeping across the key phrase on the `highlight` sync, and the
 * source line in tracked caps ("UNITED AIRLINES · FORM 8-K · JUNE 15, 2020"). Optionally a small real crop
 * of the page sits beside it as a paper prop (`thumb_src`, with `thumb_mark` boxing the passage), so the
 * viewer sees the document exists without being asked to read it.
 */
export const DocQuote: React.FC<{props: DocQuoteProps; duration: number}> = ({props, duration}) => (
  <StageTheme force>
    <DocInner props={props} duration={duration} />
  </StageTheme>
);

const DocInner: React.FC<{props: DocQuoteProps; duration: number}> = ({props, duration}) => {
  const st = useStage();
  const {u, fps, captionSafe} = useTheme();
  const frame = useCurrentFrame();
  const arr = useArrival();
  const sync = useSync();
  const text = stripOuterQuotes(props.text);
  const thumb = Boolean(props.thumb_src);
  const colW = thumb ? 1080 : 1420;
  let size = 68;
  let lines = wrap(text, st.serif, size, colW);
  while (lines.length > DOCQUOTE_MAX_LINES && size > 40) {
    size -= 3;
    lines = wrap(text, st.serif, size, colW);
  }
  // without a page prop the block is centred on its real measure (never a left-heavy frame)
  const textW = Math.max(...lines.map((ln) => measure(ln.text, st.serif, size, 500)), 400);
  const colL = thumb ? 170 : Math.round((1920 - textW) / 2 + 30);
  const lead = 1.32;
  const blockH = lines.length * size * lead;
  const floor = captionSafe ? 850 : 1000;
  const top = Math.max(150, (floor - blockH - 140) / 2 + 40);

  // highlight range and sweep
  const hl = str(props.highlight);
  const hs = hl ? text.toLowerCase().indexOf(hl.toLowerCase()) : -1;
  const he = hs >= 0 ? hs + hl.length : -1;
  const hlAt = sync.frameOf('highlight') ?? Math.round(Math.min(duration * 0.35, 1.1 * fps));
  const sweepLen = Math.max(10, Math.min(22, Math.round(hl.length * 0.45)));
  const q = interpolate(frame, [hlAt, hlAt + sweepLen], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: easeOut});
  const segW = lines.map((ln) => {
    const a = Math.max(hs, ln.start);
    const b = Math.min(he, ln.end);
    return hs >= 0 && b > a ? measure(text.slice(a, b), st.serif, size, 500) : 0;
  });
  const totalW = segW.reduce((s, x) => s + x, 0) || 1;
  let before = 0;
  const lineP = segW.map((wd) => {
    const p = wd > 0 ? Math.max(0, Math.min(1, (q * totalW - before) / wd)) : 0;
    before += wd;
    return p;
  });

  // v2.6 micro-motion: once the sweep has landed, a band of light passes over the highlight every few seconds
  const micro = useMicro();
  const sheen = micro && q >= 1 ? sheenLayer(frame - hlAt - sweepLen, fps) : null;
  // the cut floor: the quote's lines, its marks, its source and the page are on the cut frame; they settle from
  // there, and the highlight's sweep is the emphasis
  const labelIn = cutFloor(useLand(0, 9));
  const srcIn = cutFloor(useLand(4, 12));
  const markIn = cutFloor(progress(frame, arrive(2, arr), 14, easeOut));
  const thumbIn = cutFloor(progress(frame, arrive(3, arr), 14, easeOut));
  return (
    <StageBackdrop duration={duration} ghost={props.ghost} seed={seedOf(text)} light={{x: thumb ? 40 : 50, y: 44}}>
      <AbsoluteFill>
        {/* the opening mark */}
        <div style={{position: 'absolute', left: (colL - 120) * u, top: (top - 66) * u, fontFamily: st.serif, fontSize: 250 * u, lineHeight: 1,
          color: st.accent, opacity: 0.9 * markIn}}>
          {'\u201C'}
        </div>
        {props.doc_label ? (
          <div style={{position: 'absolute', left: colL * u, top: (top - 92) * u}}>
            <Pill text={props.doc_label} tone="ink" size={26} enter={labelIn} />
          </div>
        ) : null}
        <div {...slot('quote')} style={{position: 'absolute', left: colL * u, top: top * u, width: (colW + 40) * u}}>
          {lines.map((ln, i) => {
            const li = cutFloor(progress(frame, arrive(i * 3, arr), 10, easeOut));
            const a = hs >= 0 ? Math.max(hs, ln.start) : -1;
            const b = hs >= 0 ? Math.min(he, ln.end) : -1;
            const has = hs >= 0 && b > a;
            const close = i === lines.length - 1 ? '\u201D' : '';
            const pre = has ? text.slice(ln.start, a) : ln.text + close;
            // trailing punctuation after the highlight rides on its plate ('forged.' + mark), never a 2-glyph run
            // hanging off the plate's edge (u109, u115 text_overhang)
            const tail = has ? text.slice(b, ln.end) : '';
            const punctOnly = has && /^[\s.,;:!?\u2026)'"\u2019\u201D]*$/.test(tail);
            const mid = has ? text.slice(a, b) + (punctOnly ? tail + close : '') : '';
            const post = punctOnly ? '' : tail + (has ? close : '');
            return (
              <div key={i} style={{fontFamily: st.serif, fontWeight: 500, fontSize: size * u, lineHeight: lead, color: st.secondary, whiteSpace: 'nowrap',
                opacity: li, transform: `translateY(${(1 - li) * 16 * u}px)`}}>
                {pre}
                {mid ? (
                  <span {...slot('highlight')} style={{
                    backgroundImage: sheen ? `${sheen}, linear-gradient(${st.accentDeep}, ${st.accentDeep})` : `linear-gradient(${st.accentDeep}, ${st.accentDeep})`,
                    backgroundRepeat: 'no-repeat',
                    backgroundSize: sheen ? `${lineP[i] * 100}% 84%, ${lineP[i] * 100}% 84%` : `${lineP[i] * 100}% 84%`,
                    backgroundPosition: sheen ? '0 70%, 0 70%' : '0 70%',
                    boxDecorationBreak: 'clone',
                    padding: `0 ${4 * u}px`,
                    margin: `0 ${-4 * u}px`,
                    color: lineP[i] > 0.02 ? '#FFFCF5' : st.secondary,
                  }}>
                    {mid}
                  </span>
                ) : null}
                {/* the closing mark rides in the same text run as the line's last words: the card draws both marks (the
                    text's own are stripped), so a quote ending on an elision reads as quoted ('...was 3.69 cents...' +
                    mark), never as a label cut with an ellipsis */}
                {post}
              </div>
            );
          })}
        </div>
        <div style={{position: 'absolute', left: colL * u, top: (top + blockH + 34) * u, display: 'flex', alignItems: 'center', gap: 18 * u, opacity: srcIn}}>
          <div style={{width: 46 * u, height: 4 * u, background: st.accent}} />
          {/* 24px: the source is read on a phone (was 21) */}
          <Label size={DOCQUOTE_SOURCE_PX} color={alpha(st.secondary, 0.8)} tracking={0.18}>
            {props.source}
          </Label>
        </div>
        {thumb ? <PageProp src={props.thumb_src as string} mark={props.thumb_mark} focusY={props.thumb_focus_y ?? 0} p={thumbIn} markP={q} /> : null}
      </AbsoluteFill>
    </StageBackdrop>
  );
};

/** The real page as a small paper prop, the passage boxed in the accent once the highlight sweeps. */
const PageProp: React.FC<{src: string; mark?: DocQuoteProps['thumb_mark']; focusY: number; p: number; markP: number}> = ({src, mark, focusY, p, markP}) => {
  const st = useStage();
  const world = useWorld();
  const {u} = useTheme();
  const w = 440;
  const h = 560;
  return (
    <div {...slot('thumb')} style={{position: 'absolute', left: 1360 * u, top: 250 * u, width: w * u, height: h * u, background: mix(world.paper, '#FFFFFF', 0.55),
      transform: `rotate(${3 - (1 - p) * 3}deg) translateY(${(1 - p) * 30 * u}px)`, opacity: p,
      boxShadow: `0 ${3 * u}px ${4 * u}px rgba(0,0,0,0.45), 0 ${26 * u}px ${54 * u}px rgba(0,0,0,0.55)`}}>
      <div style={{position: 'absolute', inset: 14 * u, overflow: 'hidden'}}>
        <Img src={resolveSrc(src)} style={{width: '100%', height: '100%', objectFit: 'cover', objectPosition: `50% ${focusY * 100}%`, filter: 'grayscale(1) contrast(1.1)'}} />
        {mark ? (
          <div style={{position: 'absolute', left: `${mark.x * 100}%`, top: `${mark.y * 100}%`, width: `${mark.w * 100}%`, height: `${mark.h * 100}%`,
            border: `${4 * u}px solid ${st.accent}`, background: alpha(st.accent, 0.16), opacity: Math.min(1, markP * 2)}} />
        ) : null}
      </div>
    </div>
  );
};
