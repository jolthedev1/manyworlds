import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {Backdrop, alpha, easeInOut, num, progress, str} from './common';
import {DeskShade, FauxLines, INK, INK_MUTED, INK_SOFT, MarkedText, Paper, SourceChip, sweepProgress, useCardEntrance} from './evidence';
import {useSync} from './sync';
import {useTheme} from './theme';

export type DocumentProps = {
  title: string;
  issuer?: string;
  page_label?: string;
  lines: string[];
  highlight?: {line: number; text?: string};
  zoom_to_highlight?: boolean;
  source?: string;
};

// Page geometry (1080p reference units).
const PAGE_W = 1240;
const PAD_X = 110;
const PAD_TOP = 70;
const BODY_SIZE = 27;
const LINE_H = BODY_SIZE * 1.62;
const PARA_GAP = 16;
const CHAR_W = 0.5; // conservative average glyph width (em) for the serif body face
const HEAD_H = 196; // issuer row + rule + title block

type VLine = {text: string; src: number; from: number; to: number; y: number};

/** Deterministic word wrap so every visual line's y is known (the zoom targets it). */
const layoutLines = (lines: string[]): {vlines: VLine[]; height: number} => {
  const maxChars = Math.floor((PAGE_W - 2 * PAD_X) / (BODY_SIZE * CHAR_W));
  const vlines: VLine[] = [];
  let y = 0;
  lines.forEach((line, src) => {
    const words = line.split(/(\s+)/);
    let cur = '';
    let start = 0;
    let pos = 0;
    for (const w of words) {
      if (cur.length + w.length > maxChars && cur.trim()) {
        vlines.push({text: cur, src, from: start, to: start + cur.length, y});
        y += LINE_H;
        start = pos;
        cur = w.trimStart();
        start += w.length - cur.length;
      } else cur += w;
      pos += w.length;
    }
    vlines.push({text: cur, src, from: start, to: start + cur.length, y});
    y += LINE_H + PARA_GAP;
  });
  return {vlines, height: y};
};

/**
 * A filing / report page. The camera starts on the whole page, then pushes in to the
 * highlighted passage (zoom_to_highlight) and a highlighter sweeps it.
 */
export const DocumentPage: React.FC<{props: DocumentProps; duration: number}> = ({props, duration}) => {
  const {palette, type, u, fps, width, height} = useTheme();
  const frame = useCurrentFrame();
  const sync = useSync();
  const lines = (Array.isArray(props.lines) ? props.lines : []).slice(0, 14).map((l) => str(l));
  const {vlines, height: bodyH} = layoutLines(lines);
  const hl = props.highlight;
  const hlLine = hl ? Math.max(0, Math.min(lines.length - 1, Math.round(num(hl.line)))) : -1;
  let hlFrom = 0;
  let hlTo = hlLine >= 0 ? lines[hlLine].length : 0;
  if (hlLine >= 0 && hl?.text) {
    const i = lines[hlLine].toLowerCase().indexOf(hl.text.trim().toLowerCase());
    if (i >= 0) {
      hlFrom = i;
      hlTo = i + hl.text.trim().length;
    }
  }
  const hlV = vlines.filter((v) => v.src === hlLine && v.to > hlFrom && v.from < hlTo);
  const zoom = props.zoom_to_highlight !== false && hlV.length > 0;

  // Timing: whole page -> push to the passage -> sweep. A `highlight` sync pins the sweep
  // start; the zoom arrives just as it begins.
  const hlStart = sync.frameOf('highlight') ?? Math.round(Math.max(30, duration * (zoom ? 0.45 : 0.32)));
  const zEnd = Math.max(8, hlStart - 2);
  const zStart = Math.max(4, Math.min(zEnd - 14, Math.max(16, zEnd - 1.3 * fps)));
  const zp = zoom ? progress(frame, zStart, zEnd - zStart, easeInOut) : 0;

  // Page layout in frame coordinates (at camera scale 1).
  const pageX = (1920 - PAGE_W) / 2;
  const pageY = 120;
  const targetY = hlV.length ? pageY + PAD_TOP + HEAD_H + (hlV[0].y + hlV[hlV.length - 1].y) / 2 + LINE_H / 2 : 540;
  // Zoom so the passage's full measure still fits the frame width with a margin.
  const Z = Math.min(1.8, 1700 / (PAGE_W - 2 * PAD_X));
  const scale = interpolate(zp, [0, 1], [1, Z]) * interpolate(frame, [0, duration], [1, 1.04]);
  // Translate so targetY rides to y≈470 (above the caption zone) as the zoom completes.
  const ty = interpolate(zp, [0, 1], [0, 470 - targetY]);
  const chars = hlV.reduce((a, v) => a + (Math.min(v.to, hlTo) - Math.max(v.from, hlFrom)), 0);
  const sweep = sweepProgress(frame, hlStart, chars, fps);
  const focusDim = interpolate(sweep, [0, 0.4], [1, 0.45], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const ent = useCardEntrance(-0.6);
  const marker = alpha(palette.accent, 0.62);

  // Distribute the sweep over visual lines in reading order.
  let acc = 0;
  const lineSweep = (v: VLine) => {
    const a = Math.max(v.from, hlFrom);
    const b = Math.min(v.to, hlTo);
    const n = Math.max(0, b - a);
    const t0 = acc / Math.max(1, chars);
    acc += n;
    const t1 = acc / Math.max(1, chars);
    return Math.max(0, Math.min(1, (sweep - t0) / Math.max(1e-6, t1 - t0)));
  };

  const fillerRows = Math.max(0, Math.ceil((1100 - HEAD_H - bodyH) / (LINE_H * 0.98)));

  return (
    <Backdrop duration={duration} lift={{x: 50, y: 45}}>
      <DeskShade />
      <AbsoluteFill
        style={{
          transform: `translateY(${ty * u}px) scale(${scale})`,
          transformOrigin: `50% ${(targetY / 1080) * 100}%`,
        }}
      >
        <div
          style={{
            position: 'absolute',
            left: pageX * u,
            top: pageY * u,
            transform: ent.transform,
            opacity: ent.opacity,
            boxShadow: `0 ${40 * u}px ${110 * u}px rgba(0,0,0,0.55), 0 ${8 * u}px ${24 * u}px rgba(0,0,0,0.4)`,
          }}
        >
          <Paper color="#F6F4EE" style={{width: PAGE_W * u, minHeight: 1200 * u, padding: `${PAD_TOP * u}px ${PAD_X * u}px`}}>
            <div style={{height: HEAD_H * u}}>
              <div style={{display: 'flex', justifyContent: 'space-between', fontFamily: type.body, fontSize: 18 * u, letterSpacing: '0.14em', textTransform: 'uppercase', color: INK_MUTED}}>
                <span>{props.issuer ?? ''}</span>
                <span>{props.page_label ?? ''}</span>
              </div>
              <div style={{borderTop: `${1.5 * u}px solid ${alpha(INK, 0.6)}`, margin: `${16 * u}px 0 ${30 * u}px`}} />
              <div style={{fontFamily: type.heading, fontWeight: 700, fontSize: 40 * u, lineHeight: 1.15, color: INK, textAlign: 'center', textWrap: 'balance', letterSpacing: '0.01em'}}>
                {str(props.title)}
              </div>
            </div>
            <div style={{position: 'relative', height: bodyH * u}}>
              {vlines.map((v, i) => {
                const isHl = hlV.includes(v);
                const p = isHl ? lineSweep(v) : 0;
                const a = Math.max(0, Math.max(v.from, hlFrom) - v.from);
                const b = Math.max(0, Math.min(v.to, hlTo) - v.from);
                return (
                  <div
                    key={i}
                    style={{
                      position: 'absolute',
                      top: v.y * u,
                      left: 0,
                      whiteSpace: 'pre',
                      fontFamily: type.heading,
                      fontSize: BODY_SIZE * u,
                      lineHeight: `${LINE_H * u}px`,
                      color: isHl ? INK : INK_SOFT,
                      opacity: isHl || hlLine < 0 ? 1 : focusDim,
                    }}
                  >
                    <MarkedText text={v.text} span={isHl ? [a, b] : null} p={p} color={marker} />
                  </div>
                );
              })}
            </div>
            <div style={{marginTop: 8 * u, opacity: 0.8 * (hlLine < 0 ? 1 : focusDim)}}>
              <FauxLines rows={fillerRows} width={PAGE_W - 2 * PAD_X} rowHeight={11} gap={LINE_H - 11} seed={5} />
            </div>
          </Paper>
        </div>
      </AbsoluteFill>
      <SourceChip text={props.source} />
    </Backdrop>
  );
};
