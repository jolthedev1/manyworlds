import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame} from 'remotion';
import {alpha, num, str} from '../common';
import {useSync} from '../sync';
import {StageTheme, useStage, useTheme} from '../theme';
import {Pill, SourceSlug, SubLine, fitSize} from './parts';
import {StageBackdrop, StageTone, seedOf} from './Stage';
import {slot} from '../../motion/context';

/**
 * v3.3 calendar (`calendar`): the date a line says, as a calendar.
 *
 *  - month: the month's page (the real weekday layout of that month and year, computed here, never typed in), the
 *    said day ringed in the accent on the `land` sync. "On November twentieth, nineteen sixty-three" is a Wednesday
 *    in the third row, and the viewer sees it.
 *  - week: the seven days of a week, the said weekday ringed on `land` ("counted once a week, usually on a Friday");
 *    `tag` is written under the ring (a word the line says: COUNT), the other days stay plain.
 *  - year: a line that says only a year (the film's first date: one dot on a timeline is no chart). The twelve
 *    months as a 6 x 2 page, the year written in on `land` and never before it: the page is there from the cut,
 *    the figure only when it is said.
 *
 * Only what the line or the story's facts say goes on the page: the month, the year, the day or weekday. No
 * events are written into other days. World-agnostic: it draws in the stage tokens (the world sets the ground).
 * Type: day numerals >= 48 px, labels >= 32 px at 1080p; everything above the caption band.
 */

export type CalendarProps = {
  mode?: 'month' | 'week' | 'year';
  year?: number;
  month?: number; // 1-12
  day?: number; // month mode: the ringed day
  weekday?: string; // week mode: MON..SUN (the ringed day); month mode: every such day gets a tick
  tag?: string; // week mode: a short word written under the ring
  label?: string; // the serif line under the page
  kicker?: string;
  source?: string;
  tone?: StageTone;
};

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const DAYS = ['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN'];
const dayIndex = (w?: string) => DAYS.indexOf(str(w).slice(0, 3).toUpperCase());

/** A hand-drawn ring around (cx, cy): drawn on from `p` 0..1, slightly open where the pen lifted. */
const Ring: React.FC<{cx: number; cy: number; rx: number; ry: number; p: number; color: string; w: number}> = ({cx, cy, rx, ry, p, color, w}) => {
  const n = 48;
  const pts: string[] = [];
  const sweep = 2.1 * Math.PI * p;
  for (let i = 0; i <= n; i++) {
    const a = -2.2 + (sweep * i) / n;
    const wob = 1 + 0.035 * Math.sin(3 * a + 1.3);
    pts.push(`${(cx + rx * wob * Math.cos(a)).toFixed(1)},${(cy + ry * wob * Math.sin(a)).toFixed(1)}`);
  }
  return p > 0 ? <polyline points={pts.join(' ')} fill="none" stroke={color} strokeWidth={w} strokeLinecap="round" strokeLinejoin="round" /> : null;
};

/** The calendar on the cut frame: the page and its grid at CAL_CUT_FLOOR (the month reads from the first frame; only
 *  the ring, its tag and the note animate in). Was: the page faded up from 0 and the days one by one, so the cut
 *  frame was an almost empty sheet (salad_back u005). The note (`label`) ends >= 40px above the caption pill after
 *  the push-in: at 210px from the bottom it sat ~24px over the pill. Exported for the test. */
export const CAL = {cutFloor: 0.85, noteFoot: 245, noteBand: 125};

export const CalendarPage: React.FC<{props: CalendarProps; duration: number}> = ({props, duration}) => (
  <StageTheme force>
    <CalendarInner props={props} duration={duration} />
  </StageTheme>
);

const CalendarInner: React.FC<{props: CalendarProps; duration: number}> = ({props, duration}) => {
  const st = useStage();
  const {u, fps, captionSafe} = useTheme();
  const frame = useCurrentFrame();
  const sync = useSync();
  const week = props.mode === 'week';
  const land = sync.frameOf('land') ?? Math.round(Math.min(duration * 0.35, 0.9 * fps));
  const bottom = captionSafe ? 200 : 80;
  const pageIn = interpolate(frame, [0, 8], [CAL.cutFloor, 1], {extrapolateRight: 'clamp'});
  const noteIn = interpolate(frame, [4, 16], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const ringP = interpolate(frame, [land - 2, land + 12], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const kick = spring({frame: frame - land, fps, config: {damping: 11, stiffness: 190, mass: 0.6}});
  const ink = st.secondary;
  const top = 130;
  const labelBand = props.label ? (captionSafe ? CAL.noteBand : 90) : 0;
  const areaTop = top + (props.kicker ? 70 : 20);
  const areaBottom = 1080 - bottom - labelBand;
  const W = 1560;
  const x0 = (1920 - W) / 2;
  const marked = dayIndex(props.weekday);

  let body: React.ReactNode;
  if (props.mode === 'year') {
    const year = String(Math.round(num(props.year, 1963)));
    const headSize = Math.min(150, fitSize(year, st.display, W, 150));
    const yearIn = interpolate(frame, [land - 2, land + 4], [CAL.cutFloor, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
    const gridTop = areaTop + headSize * 1.15 + 40;
    const cols = 6;
    const cellW = W / cols;
    const cellH = Math.min(150, (areaBottom - gridTop - 10) / 2);
    const mSize = Math.min(56, fitSize('MAY', st.display, cellW - 40, 56));
    body = (
      <>
        <div {...slot('title')} style={{position: 'absolute', top: areaTop * u, width: '100%', textAlign: 'center', fontFamily: st.display,
          fontSize: headSize * u, lineHeight: 1.1, color: ink, opacity: yearIn,
          transform: frame >= land ? `scale(${1.06 - 0.06 * kick})` : undefined}}>
          {year}
        </div>
        <svg width={1920 * u} height={1080 * u} viewBox="0 0 1920 1080" style={{position: 'absolute', left: 0, top: 0}}>
          <line x1={x0} x2={x0 + W} y1={gridTop} y2={gridTop} stroke={alpha(ink, 0.55)} strokeWidth={3} opacity={pageIn} />
          {MONTHS.map((m, k) => {
            const c = k % cols;
            const r = Math.floor(k / cols);
            const appear = interpolate(frame, [2 + k, 10 + k], [CAL.cutFloor, 1], {extrapolateRight: 'clamp'});
            return (
              <g key={m} opacity={appear}>
                {c > 0 ? <line x1={x0 + cellW * c} x2={x0 + cellW * c} y1={gridTop + cellH * r + 18} y2={gridTop + cellH * (r + 1) - 18} stroke={alpha(ink, 0.22)} strokeWidth={1.25} /> : null}
                <line x1={x0} x2={x0 + W} y1={gridTop + cellH * (r + 1)} y2={gridTop + cellH * (r + 1)} stroke={alpha(ink, 0.18)} strokeWidth={1.25} />
                <text x={x0 + cellW * (c + 0.5)} y={gridTop + cellH * (r + 0.5) + mSize * 0.36} textAnchor="middle" fontFamily={st.display}
                  fontSize={mSize} fill={alpha(ink, 0.6)}>
                  {m.slice(0, 3).toUpperCase()}
                </text>
              </g>
            );
          })}
        </svg>
      </>
    );
  } else if (week) {
    const colW = W / 7;
    const h = Math.min(300, areaBottom - areaTop - (props.tag ? 110 : 40)); // a band, not a box: the ring stays round
    const y0 = areaTop + (areaBottom - areaTop - h - (props.tag ? 70 : 0)) / 2;
    const ring = marked >= 0 ? marked : 4;
    const nameSize = Math.min(84, fitSize('WED', st.display, colW - 44, 84));
    body = (
      <svg width={1920 * u} height={1080 * u} viewBox="0 0 1920 1080" style={{position: 'absolute', left: 0, top: 0}}>
        <line x1={x0} x2={x0 + W} y1={y0} y2={y0} stroke={alpha(ink, 0.55)} strokeWidth={3} />
        <line x1={x0} x2={x0 + W} y1={y0 + h} y2={y0 + h} stroke={alpha(ink, 0.55)} strokeWidth={3} />
        {/* the week strip: seven ruled columns, one row (one label to geometry QC's label_run) */}
        <g data-label="week">
        {DAYS.map((d, i) => {
          const cx = x0 + colW * (i + 0.5);
          const on = i === ring;
          const appear = interpolate(frame, [i * 1.5, i * 1.5 + 8], [CAL.cutFloor, 1], {extrapolateRight: 'clamp'});
          return (
            <g key={d} opacity={appear}>
              {i > 0 ? <line x1={x0 + colW * i} x2={x0 + colW * i} y1={y0 + 18} y2={y0 + h - 18} stroke={alpha(ink, 0.22)} strokeWidth={1.25} /> : null}
              <text x={cx} y={y0 + h * 0.5 + nameSize * 0.36} textAnchor="middle" fontFamily={st.display} fontSize={nameSize}
                fill={on ? ink : alpha(ink, 0.5)} style={{transform: on && frame >= land ? `scale(${1.05 - 0.05 * kick})` : undefined, transformOrigin: `${cx}px ${y0 + h * 0.5}px`}}>
                {d}
              </text>
            </g>
          );
        })}
        </g>
        <Ring cx={x0 + colW * (ring + 0.5)} cy={y0 + h * 0.5} rx={colW * 0.46} ry={Math.min(h * 0.4, nameSize * 0.95)} p={ringP} color={st.accent} w={7} />
        {props.tag ? (
          <text x={x0 + colW * (ring + 0.5)} y={y0 + h + 62} textAnchor="middle" fontFamily={st.label} fontWeight={700}
            fontSize={36} letterSpacing="0.16em" fill={st.accent} opacity={ringP}>
            {str(props.tag).toUpperCase().slice(0, 12)}
          </text>
        ) : null}
      </svg>
    );
  } else {
    const year = Math.round(num(props.year, 1963));
    const month = Math.max(1, Math.min(12, Math.round(num(props.month, 1))));
    const first = (new Date(Date.UTC(year, month - 1, 1)).getUTCDay() + 6) % 7; // Monday first
    const days = new Date(Date.UTC(year, month, 0)).getUTCDate();
    const rows = Math.ceil((first + days) / 7);
    const head = `${MONTHS[month - 1].toUpperCase()} ${year}`;
    const headSize = Math.min(92, fitSize(head, st.display, W, 92));
    const gridTop = areaTop + headSize * 1.25 + 56;
    const cellW = W / 7;
    const cellH = Math.min(118, (areaBottom - gridTop - 10) / rows);
    const numSize = Math.max(48, Math.min(64, cellH * 0.56));
    const target = Math.round(num(props.day, 0));
    body = (
      <>
        <div {...slot('title')} style={{position: 'absolute', top: areaTop * u, width: '100%', textAlign: 'center', fontFamily: st.display,
          fontSize: headSize * u, lineHeight: 1.1, color: ink, opacity: pageIn}}>
          {head}
        </div>
        <svg width={1920 * u} height={1080 * u} viewBox="0 0 1920 1080" style={{position: 'absolute', left: 0, top: 0}}>
          {/* the weekday heads: one row of column heads over the grid (one label to geometry QC's label_run) */}
          <g data-label="weekdays">
          {DAYS.map((d, i) => (
            <text key={d} x={x0 + cellW * (i + 0.5)} y={gridTop - 16} textAnchor="middle" fontFamily={st.label} fontWeight={700} fontSize={32}
              letterSpacing="0.16em" fill={i === marked ? ink : alpha(ink, 0.6)} opacity={pageIn}>
              {d}
            </text>
          ))}
          </g>
          <line x1={x0} x2={x0 + W} y1={gridTop} y2={gridTop} stroke={alpha(ink, 0.55)} strokeWidth={3} opacity={pageIn} />
          {Array.from({length: days}).map((_, k) => {
            const pos = first + k;
            const c = pos % 7;
            const r = Math.floor(pos / 7);
            const cx = x0 + cellW * (c + 0.5);
            const cy = gridTop + cellH * (r + 0.5);
            const on = k + 1 === target;
            const appear = interpolate(frame, [2 + k * 0.35, 10 + k * 0.35], [CAL.cutFloor, 1], {extrapolateRight: 'clamp'});
            return (
              <g key={k} opacity={appear}>
                <line x1={x0 + cellW * c + 10} x2={x0 + cellW * (c + 1) - 10} y1={gridTop + cellH * (r + 1)} y2={gridTop + cellH * (r + 1)}
                  stroke={alpha(ink, 0.18)} strokeWidth={1.25} />
                <text x={cx} y={cy + numSize * 0.36} textAnchor="middle" fontFamily={st.display} fontSize={numSize}
                  fill={on ? ink : c === marked ? alpha(ink, 0.85) : alpha(ink, 0.55)}>
                  {k + 1}
                </text>
              </g>
            );
          })}
          {target >= 1 && target <= days ? (() => {
            const pos = first + target - 1;
            return <Ring cx={x0 + cellW * ((pos % 7) + 0.5)} cy={gridTop + cellH * (Math.floor(pos / 7) + 0.5)} rx={cellW * 0.4} ry={cellH * 0.46} p={ringP} color={st.accent} w={6} />;
          })() : null}
        </svg>
      </>
    );
  }

  return (
    <StageBackdrop duration={duration} tone={props.tone ?? 'ink'} seed={seedOf(`${props.mode}${props.year}${props.month}${props.weekday}`)} light={{x: 50, y: 46}}>
      <AbsoluteFill>
        {props.kicker ? (
          <div style={{position: 'absolute', top: top * u, width: '100%', display: 'flex', justifyContent: 'center', opacity: pageIn}}>
            <Pill text={props.kicker} tone="ink" size={32} />
          </div>
        ) : null}
        {body}
        {props.label ? (
          <div style={{position: 'absolute', bottom: (captionSafe ? CAL.noteFoot : bottom + 10) * u, width: '100%', textAlign: 'center', opacity: noteIn,
            transform: `translateY(${(1 - noteIn) * -12 * u}px)`}}>
            <SubLine size={48} color={ink}>{props.label}</SubLine>
          </div>
        ) : null}
      </AbsoluteFill>
      {props.source ? <SourceSlug text={props.source} color={alpha(ink, 0.6)} /> : null}
    </StageBackdrop>
  );
};
