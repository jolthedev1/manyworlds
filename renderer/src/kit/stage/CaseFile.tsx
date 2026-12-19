import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame} from 'remotion';
import {alpha, str} from '../common';
import {StageTheme, useStage, useTheme} from '../theme';
import {contrast, mix} from './tokens';
import {Label, measure} from './parts';
import {StageBackdrop, seedOf} from './Stage';
import {slot} from '../../motion/context';

/**
 * v3.3 case file (`case_file`): the story's record, as a file drawer that fills up through the film.
 *
 * Every source the narration has rested on so far is a tab along the top (in the order the film first cited it);
 * the source this line rests on is pulled forward as an index card: its name in tracked caps, its standing
 * (court record / press / later summary) as an ink tag, and the story's fact from it set in the serif. The card is
 * the story's own fact sheet (the claim the fact-checker verified against that source), never a facsimile of the
 * document: the card says "from the record", not a quotation.
 *
 * World-agnostic: drawn in the stage tokens; the card is paper on a dark ground and a lifted sheet on a light one.
 */

export type CaseFileEntry = {source: string; tab?: string; year?: string};

export type CaseFileProps = {
  files: CaseFileEntry[];
  active?: number;
  claim: string;
  standing?: string; // COURT RECORD | PRESS
  kicker?: string; // a small label before the claim: REPORTED (press), THE RECORD SHOWS (a court or filing)
};

/** A drawer tab's name fitted to its room (px at 1080): one line from 26px down to 18px, else two or three balanced
 * lines from 22px down to 15px, else at the size its widest line fits; never an ellipsis. `width(text, size)` measures
 * a line. Returns the text with newlines where it breaks. Exported for the test. */
export const fitTabName = (f: {tab: string; year: string}, room: number, roomH: number,
  width: (t: string, size: number) => number): {text: string; size: number} => {
  const tries = f.year && !f.tab.includes(f.year) ? [`${f.tab} · ${f.year}`, f.tab] : [f.tab];
  for (const t of tries) for (let size = 26; size >= 18; size -= 1) if (width(t, size) <= room) return {text: t, size};
  const words = f.tab.split(/\s+/).filter(Boolean);
  // the split into n lines whose widest line is narrowest
  const split = (n: number): string[] | null => {
    if (words.length < n) return null;
    let best: string[] | null = null;
    let bestW = Infinity;
    const rec = (start: number, left: number, acc: string[]) => {
      if (left === 1) {
        const lines = [...acc, words.slice(start).join(' ')];
        const w = Math.max(...lines.map((l) => width(l, 20)));
        if (w < bestW) {
          bestW = w;
          best = lines;
        }
        return;
      }
      for (let k = start + 1; k <= words.length - left + 1; k++) rec(k, left - 1, [...acc, words.slice(start, k).join(' ')]);
    };
    rec(0, n, []);
    return best;
  };
  // two lines unless three set it at least 3px larger
  let last: string[] = [f.tab];
  let pick: {text: string; size: number} | null = null;
  for (const n of [2, 3]) {
    const lines = split(n);
    if (!lines) continue;
    last = lines;
    for (let size = 22; size >= 15; size -= 1)
      if (Math.max(...lines.map((l) => width(l, size))) <= room && n * size * 1.05 <= roomH) {
        if (!pick || size >= pick.size + 3) pick = {text: lines.join('\n'), size};
        break;
      }
  }
  if (pick) return pick;
  const w100 = Math.max(...last.map((l) => width(l, 100)));
  return {text: last.join('\n'), size: Math.max(11, Math.min(22, (room / Math.max(1, w100)) * 100))};
};

export const CaseFile: React.FC<{props: CaseFileProps; duration: number}> = ({props, duration}) => (
  <StageTheme force>
    <CaseInner props={props} duration={duration} />
  </StageTheme>
);

/** The claim as words, each marked verbatim when it sits inside quotation marks in the fact ("$136,000,000 in
 *  valid and forged warehouse receipts"): only those are set in italic. The rest is the fact sheet's paraphrase and
 *  is set upright, so a paraphrase under a newspaper's name never reads as the paper's own words. */
export type ClaimWord = {w: string; quoted: boolean};
export const claimWords = (text: string): ClaimWord[] => {
  const out: ClaimWord[] = [];
  let inside = false;
  for (const w of text.split(/\s+/).filter(Boolean)) {
    const opens = /^[“"]/.test(w);
    const closes = /[”"][.,;:!?)]*$/.test(w) && (inside || opens) && !(opens && w.length === 1);
    if (opens) inside = true;
    out.push({w, quoted: inside});
    if (closes) inside = false;
  }
  return out;
};

const wordW = (c: ClaimWord, family: string, size: number) => measure(c.w, family, size, 500, c.quoted);

const wrap = (words: ClaimWord[], family: string, size: number, maxW: number): ClaimWord[][] => {
  const out: ClaimWord[][] = [];
  const space = measure(' ', family, size, 500, false);
  let cur: ClaimWord[] = [];
  let curW = 0;
  for (const c of words) {
    const w = wordW(c, family, size);
    if (cur.length && curW + space + w > maxW) {
      out.push(cur);
      cur = [c];
      curW = w;
    } else {
      curW += (cur.length ? space : 0) + w;
      cur.push(c);
    }
  }
  if (cur.length) out.push(cur);
  return out;
};

/** The tabs and the card are on the cut frame at this opacity. */
export const CASE_CUT_FLOOR = 0.85;
/** WCAG contrast on the card: the claim (body) and its small labels. */
export const CASE_BODY_CONTRAST = 7;
export const CASE_LABEL_CONTRAST = 4.5;
/** `fg` mixed toward black (or white on a dark card) until it reaches `ratio` on `bg`. Exported for the test. */
export const darkenTo = (fg: string, bg: string, ratio: number): string => {
  const toward = contrast(bg, '#000000') >= contrast(bg, '#FFFFFF') ? '#000000' : '#FFFFFF';
  let c = fg;
  for (let t = 0.1; contrast(c, bg) < ratio && t <= 1.0001; t += 0.1) c = mix(fg, toward, t);
  return c;
};

const CaseInner: React.FC<{props: CaseFileProps; duration: number}> = ({props, duration}) => {
  const st = useStage();
  const {u, fps, captionSafe} = useTheme();
  const frame = useCurrentFrame();
  const files = (Array.isArray(props.files) ? props.files : []).slice(-6).map((f) => ({source: str(f?.source), tab: str(f?.tab ?? f?.source), year: f?.year ? str(f.year) : ''}));
  const n = Math.max(1, files.length);
  const active = Math.max(0, Math.min(n - 1, props.active ?? n - 1));
  const paper = st.paper ?? st.secondary;
  // body text at 7:1 or better on the card, the small labels (REPORTED, the source line) at 4.5:1 or better. Was: the
  // claim drew in the stage's secondary at 4.5:1, washed further by the cut floor (u018, u070 read light grey)
  const ink = darkenTo(contrast(paper, st.secondary) >= 4.5 ? st.secondary : st.base, paper, CASE_BODY_CONTRAST);
  const kickerInk = darkenTo(st.accent, paper, CASE_LABEL_CONTRAST);
  const sourceInk = darkenTo(mix(ink, paper, 0.3), paper, CASE_LABEL_CONTRAST);
  const lift = spring({frame: frame - 4, fps, config: {damping: 11, stiffness: 190, mass: 0.7}});
  // the drawer is on the cut frame (tabs and card from CASE_CUT_FLOOR), never a cut onto blank paper (salad_back u018,
  // u035, u070, u146 opened on an empty sheet for 4-8 frames while the tabs and the card faded up from 0)

  // tabs: equal widths across the drawer, the active one raised. A tab's name is fitted, never clipped and never cut
  // with an ellipsis ("FOOD-OIL CHECKING…", "IN RE IRA HAUPT &…"): with its year when that fits, else without, on one
  // line from 26px down to 18px, else on two balanced lines from 22px down to 15px, else at the size its longest word
  // fits. The active card carries the full source name.
  const X0 = 180;
  const X1 = 1740;
  const gap = 14;
  const tabW = (X1 - X0 - gap * (n - 1)) / n;
  const tabH = 84;
  const TRACK = 0.1;
  const labelW = (t: string, size: number) => measure(t.toUpperCase(), st.label, size, 700) + TRACK * size * t.length;
  const fitTab = (f: {tab: string; year: string}): {text: string; size: number} =>
    fitTabName(f, tabW - 32, tabH - 14, labelW);

  // the card: the claim fitted to the room between the tabs and the caption band (72px -> 38px)
  const cardX = 230;
  const cardW = 1460;
  // the desk world's seeded stamp sits in the top right corner down to y~220: the tabs start below it
  const top = 236;
  const room = 1080 - (captionSafe ? 200 : 80) - 20 - (top + tabH + 30);
  const claim = claimWords(str(props.claim).trim());
  const kicker = str(props.kicker ?? '').trim();
  const claimTop = kicker ? 190 : 150;
  const need = (sz: number, k: number) => claimTop + k * sz * 1.3 + 100;
  // a short claim is set larger (up to 72px on at most two lines), so the card holds the frame instead of floating
  let size = 72;
  let lines = wrap(claim, st.serif, size, cardW - 160);
  while ((lines.length > (size > 60 ? 2 : 4) || need(size, lines.length) > room) && size > 38) {
    size -= 2;
    lines = wrap(claim, st.serif, size, cardW - 160);
  }
  const cardH = Math.min(room, need(size, lines.length));
  // the tabs and the card sit as one group centred on the frame's optical centre (a little above the middle), never
  // into the stamp corner above `top` nor into the caption band: no half frame of empty paper above a short card
  const groupH = tabH + 30 + cardH;
  const bottomY = 1080 - (captionSafe ? 200 : 80) - 20;
  const tabY = Math.round(Math.max(top, Math.min(bottomY - groupH, 520 - groupH / 2)));
  const cardTop = tabY + tabH + 30;
  // the card's header: the full source name, fitted to the room left of the standing tag (30px -> 20px), never clipped
  const head = files[active]?.source ?? '';
  const headRoom = props.standing ? 1000 : cardW - 140;
  const headSize = Math.max(20, Math.min(30, (headRoom / Math.max(1, measure(head.toUpperCase(), st.label, 100, 700) + 12 * head.length)) * 100));
  const slide = (1 - lift) * 70;

  return (
    <StageBackdrop duration={duration} seed={seedOf(files.map((f) => f.source).join('|'))} light={{x: 48, y: 46}}>
      <AbsoluteFill>
        {files.map((f, i) => {
          const on = i === active;
          const appear = interpolate(frame, [i * 2, i * 2 + 8], [CASE_CUT_FLOOR, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
          const x = X0 + i * (tabW + gap);
          const fit = fitTab(f);
          return (
            <div key={i} style={{position: 'absolute', left: x * u, top: (tabY - (on ? 18 * lift : 0)) * u, width: tabW * u, height: tabH * u,
              background: on ? paper : mix(paper, st.base, 0.35), opacity: appear * (on ? 1 : 0.78),
              boxShadow: `0 ${6 * u}px ${14 * u}px ${alpha('#000000', 0.25)}`, display: 'flex', alignItems: 'center', justifyContent: 'center',
              padding: 0, borderBottom: on ? `${5 * u}px solid ${st.accent}` : undefined}}>
              <Label size={fit.size} color={alpha(ink, on ? 1 : 0.7)} tracking={TRACK}
                style={{textAlign: 'center', whiteSpace: 'pre', lineHeight: 1.05}}>{fit.text}</Label>
            </div>
          );
        })}
        <div {...slot('card')} style={{position: 'absolute', left: cardX * u, top: (cardTop + slide) * u, width: cardW * u, height: cardH * u, background: paper,
          boxShadow: `0 ${4 * u}px ${6 * u}px ${alpha('#000000', 0.22)}, 0 ${22 * u}px ${44 * u}px ${alpha('#000000', 0.28)}`,
          opacity: interpolate(frame, [2, 10], [CASE_CUT_FLOOR, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'})}}>
          {/* index-card rules */}
          <div style={{position: 'absolute', left: 0, right: 0, top: 112 * u, height: 3 * u, background: alpha(st.accent, 0.55)}} />
          <div style={{position: 'absolute', left: 70 * u, top: 40 * u, right: 70 * u, display: 'flex', justifyContent: 'space-between', alignItems: 'baseline'}}>
            <Label size={headSize} color={ink} tracking={0.12} style={{whiteSpace: 'nowrap'}}>{head}</Label>
            {props.standing ? (
              <div style={{border: `${3 * u}px solid ${ink}`, padding: `${4 * u}px ${14 * u}px`, transform: 'rotate(-2deg)'}}>
                <Label size={26} color={ink} tracking={0.16}>{str(props.standing)}</Label>
              </div>
            ) : null}
          </div>
          {kicker ? (
            <div style={{position: 'absolute', left: 80 * u, top: 138 * u}}>
              <Label size={22} color={kickerInk} tracking={0.18}>{kicker}</Label>
            </div>
          ) : null}
          <div style={{position: 'absolute', left: 80 * u, right: 80 * u, top: claimTop * u}}>
            {lines.map((l, k) => (
              <div key={k} style={{fontFamily: st.serif, fontWeight: 500, fontSize: size * u, lineHeight: 1.3, color: ink, whiteSpace: 'nowrap'}}>
                {l.map((c, j) => (
                  <span key={j} style={{fontStyle: c.quoted ? 'italic' : 'normal'}}>{(j ? ' ' : '') + c.w}</span>
                ))}
              </div>
            ))}
          </div>
          <div style={{position: 'absolute', left: 80 * u, bottom: 30 * u}}>
            <Label size={22} color={sourceInk} tracking={0.18}>{`From the record · file ${active + 1} of ${n}`}</Label>
          </div>
        </div>
      </AbsoluteFill>
    </StageBackdrop>
  );
};
