import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame} from 'remotion';
import {alpha, cutFloor, decimalsOf, formatNumber, num, str} from '../common';
import {useSync} from '../sync';
import {StageTheme, useStage, useTheme} from '../theme';
import {Label, Pill, SourceSlug, SubLine, fitSize} from './parts';
import {StageBackdrop, StageTone, seedOf} from './Stage';
import {slot} from '../../motion/context';

/**
 * v2.9 number moves: three frame-filling ways to show money that a single hero card cannot.
 *
 *  - RunningLedger (`running_ledger`): the episode's tally. Earlier entries are already written; the new entry
 *    writes itself in on its `land` sync; a total (when the figures add up) re-counts on the same beat.
 *  - ScaleChart (`scale_chart`): magnitudes 10x+ apart as nested, area-true squares sharing a corner (the small
 *    one is a speck in the big one); each square grows in on its `reveal` sync (target = index).
 *  - UnitGrid (`unit_grid`): "one in seven" / "86%": a grid of tokens, the counted ones lighting on `land`.
 *
 * World-agnostic: each takes `tone` (the ground: 'ink' or 'accent') and draws in the stage tokens, never a
 * hard-coded colour, so a look system can set the ground per world.
 *
 * Type scale: words >= 32 px and key figures >= 64 px at 1080p (studio.schemas.diagram_layout). Everything sits in
 * the caption-safe area and fills it (the stage ground is never the whitespace).
 */

type Fig = {value: number; prefix?: string; suffix?: string; decimals?: number};
const fmt = (f: Fig) => formatNumber(num(f.value), f.decimals ?? decimalsOf(num(f.value)), str(f.prefix), str(f.suffix));

/** Where a ledger's total counts up from on the land beat. An explicit `from` wins; otherwise, when the rows add up to
 *  the total, it is the total before the new row (the total sat at its final figure through the whole write-in, so
 *  it said "$39.5M" before the $1.5M row had landed); otherwise it does not move. */
export const ledgerTotalFrom = (rows: LedgerRow[], ni: number, total: Fig & {from?: number}): number => {
  const to = num(total.value);
  if (total.from !== undefined && total.from !== null) return num(total.from, to);
  const sum = rows.reduce((a, r) => a + num(r.value), 0);
  const row = rows[ni];
  return row && Math.abs(sum - to) <= Math.max(1e-6, Math.abs(to) * 0.005) ? to - num(row.value) : to;
};

/** A counting figure keeps the final figure's decimals and unit (decimalsOf on an in-between value flickered
 *  "$38.7M" / "$39M" / "$39.12M" while it counted). */
export const fmtCount = (f: Fig, v: number) =>
  formatNumber(v, f.decimals ?? decimalsOf(num(f.value)), str(f.prefix), str(f.suffix), num(f.value));

// ---------------------------------------------------------------- running ledger

export type LedgerRow = Fig & {label: string; note?: string};
export type RunningLedgerProps = {
  title?: string;
  kicker?: string;
  rows: LedgerRow[];
  /** the row this scene writes (default: the last); rows before it are already on the page */
  new_index?: number;
  total?: Fig & {label?: string; from?: number};
  source?: string;
  tone?: StageTone;
};

export const RunningLedger: React.FC<{props: RunningLedgerProps; duration: number}> = ({props, duration}) => (
  <StageTheme force>
    <LedgerInner props={props} duration={duration} />
  </StageTheme>
);

const LedgerInner: React.FC<{props: RunningLedgerProps; duration: number}> = ({props, duration}) => {
  const st = useStage();
  const {u, fps, captionSafe} = useTheme();
  const frame = useCurrentFrame();
  const sync = useSync();
  const rows = (props.rows ?? []).slice(-5);
  const ni = Math.min(rows.length - 1, Math.max(0, props.new_index ?? rows.length - 1));
  const land = sync.frameOf('land') ?? Math.round(Math.min(duration * 0.3, 0.8 * fps));
  // the cut floor: the page and the rows already written are on the cut frame; the new row is written on the land
  const pageIn = cutFloor(interpolate(frame, [0, 10], [0, 1], {extrapolateRight: 'clamp'}));
  const bottom = captionSafe ? 200 : 80;
  const avail = 1080 - 150 - bottom;
  const n = rows.length + (props.total ? 1 : 0);
  const rowH = Math.min(150, avail / Math.max(3, n + 0.6));
  const figSize = Math.max(64, Math.min(104, rowH * 0.7));
  const labSize = Math.max(36, Math.min(48, rowH * 0.34));
  const width = 1500;
  const writeP = (i: number) => (i < ni ? 1 : i > ni ? 0 : interpolate(frame, [land - 2, land + 10], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}));
  const totalP = interpolate(frame, [land + 4, land + 22], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const kick = spring({frame: frame - land, fps, config: {damping: 12, stiffness: 180, mass: 0.7}});
  const totalFrom = props.total ? ledgerTotalFrom(rows, ni, props.total) : 0;
  return (
    <StageBackdrop duration={duration} tone={props.tone ?? 'ink'} seed={seedOf(props.title ?? 'ledger')} light={{x: 50, y: 44}}>
      <AbsoluteFill style={{alignItems: 'center', paddingTop: 110 * u, paddingBottom: bottom * u}}>
        <div {...slot('ledger')} style={{width: width * u, opacity: pageIn}}>
          {props.kicker || props.title ? (
            <div style={{display: 'flex', alignItems: 'baseline', gap: 24 * u, marginBottom: 18 * u}}>
              {props.kicker ? <Pill text={props.kicker} tone="ink" size={32} /> : null}
              {props.title ? <SubLine size={44} color={st.secondary}>{props.title}</SubLine> : null}
            </div>
          ) : null}
          <div style={{borderTop: `${3 * u}px solid ${alpha(st.secondary, 0.55)}`}} />
          {rows.map((r, i) => {
            const p = writeP(i);
            const isNew = i === ni;
            const col = isNew ? st.accent : st.secondary;
            return (
              <div key={i} {...(isNew ? slot('figure') : {})} style={{display: 'flex', alignItems: 'center', justifyContent: 'space-between', height: rowH * u,
                borderBottom: `${2 * u}px solid ${alpha(st.secondary, 0.18)}`, opacity: i > ni ? 0 : isNew ? Math.max(0.12, p) : 0.86}}>
                <div style={{display: 'flex', flexDirection: 'column'}}>
                  <div style={{fontFamily: st.serif, fontStyle: 'italic', fontSize: labSize * u, color: st.secondary, lineHeight: 1.1,
                    clipPath: isNew ? `inset(0 ${100 - 100 * p}% 0 0)` : undefined}}>{r.label}</div>
                  {r.note ? <Label size={32} color={alpha(st.secondary, 0.7)}>{r.note}</Label> : null}
                </div>
                <div style={{fontFamily: st.display, fontSize: figSize * u, color: col, fontVariantNumeric: 'tabular-nums', lineHeight: 1,
                  transform: isNew ? `scale(${frame < land ? 1 : 1.08 - 0.08 * kick})` : undefined, transformOrigin: 'right center'}}>{fmt(r)}</div>
              </div>
            );
          })}
          {props.total ? (
            <div style={{display: 'flex', alignItems: 'center', justifyContent: 'space-between', height: rowH * u, borderTop: `${5 * u}px double ${alpha(st.secondary, 0.7)}`}}>
              <Label size={36} color={st.secondary}>{props.total.label ?? 'Total'}</Label>
              <div style={{fontFamily: st.display, fontSize: Math.max(72, figSize * 1.1) * u, color: st.accent, fontVariantNumeric: 'tabular-nums', lineHeight: 1}}>
                {fmtCount(props.total, totalFrom + (num(props.total.value) - totalFrom) * totalP)}
              </div>
            </div>
          ) : null}
        </div>
      </AbsoluteFill>
      {props.source ? (
        <SourceSlug text={props.source} color={alpha(st.secondary, 0.6)} />
      ) : null}
    </StageBackdrop>
  );
};

// ---------------------------------------------------------------- scale chart

export type ScaleItem = Fig & {label: string; magnitude?: number};
const magOf = (i: ScaleItem) => Math.abs(num(i.magnitude ?? i.value));
/** The squares (and the figures said at the cut) are on the cut frame at this opacity: was an empty field for the
 *  first 4-8 frames (salad_back u098, u154 near-empty on the cut). */
export const SCALE_CUT_FLOOR = 0.45;

/** 1080p top of the scale chart's title block (top-right corner, beside the big square's figure). */
export const SCALE_TITLE_TOP = 150;

export type ScaleChartProps = {title?: string; kicker?: string; items: ScaleItem[]; source?: string; tone?: StageTone};

export const ScaleChart: React.FC<{props: ScaleChartProps; duration: number}> = ({props, duration}) => (
  <StageTheme force>
    <ScaleInner props={props} duration={duration} />
  </StageTheme>
);

/** ScaleChart's clearance under the shapes when captions are on (1080p px from the bottom edge). */
export const SCALE_CAPTION_FOOT = 250;

/** A square's side while it reveals. The big (reference) square is drawn at its full side from the cut: it grew from
 *  0.6, and its top edge swept down through its own figure and label, which sit at their final place inside it.
 *  The smaller squares still grow from 0.6 into the corner they share with it. */
export const scaleSquareSide = (k: number, full: number, p: number) => (k === 0 ? full : full * (0.6 + 0.4 * p));

const ScaleInner: React.FC<{props: ScaleChartProps; duration: number}> = ({props, duration}) => {
  const st = useStage();
  const {u, fps, captionSafe} = useTheme();
  const frame = useCurrentFrame();
  const sync = useSync();
  const items = [...(props.items ?? [])].slice(0, 3).sort((a, b) => magOf(b) - magOf(a));
  const order = (props.items ?? []).slice(0, 3);
  const max = Math.max(1e-9, ...items.map(magOf));
  // the big square ends >= 40 px above the caption pill (top ~902) after the beat's push-in: at 200 it ended at 870,
  // its edge touching the pill (salad_back u098)
  const bottom = captionSafe ? SCALE_CAPTION_FOOT : 80;
  const side = Math.min(1080 - 130 - bottom, 760);
  const x0 = 220;
  const y1 = 120 + side; // the shared bottom-left corner
  const ratio = max / Math.max(1e-9, Math.min(...items.map(magOf)));
  return (
    <StageBackdrop duration={duration} tone={props.tone ?? 'ink'} seed={seedOf(props.title ?? 'scale')} light={{x: 40, y: 50}}>
      {/* the group (the squares, the figures, the title) spans the frame centred; its weight is the reference square,
          as big as the data makes it (geometry balance: salad u113 leaned left by its $100M square) */}
      <div data-balance="scale" style={{display: 'none'}} />
      <AbsoluteFill>
        <svg width={1920 * u} height={1080 * u} viewBox="0 0 1920 1080">
          {items.map((it, k) => {
            const idx = order.indexOf(it);
            const rf = sync.frameOf('reveal', idx) ?? Math.round((0.3 + 0.9 * k) * fps);
            const p = interpolate(frame, [rf - 2, rf + 14], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
            const s = scaleSquareSide(k, Math.max(6, side * Math.sqrt(magOf(it) / max)), p);
            const small = k > 0;
            const col = small ? st.accent : st.secondary;
            return (
              <g key={k} opacity={SCALE_CUT_FLOOR + (1 - SCALE_CUT_FLOOR) * Math.min(1, p * 1.6)} {...(small ? slot('figure') : {})}>
                <rect x={x0} y={y1 - s} width={s} height={s} fill={small ? alpha(st.accent, 0.9) : alpha(st.secondary, 0.08)}
                  stroke={col} strokeWidth={small ? 0 : 4} />
                {small && s < 90 ? (
                  <path d={`M${x0 + s + 6} ${y1 - s / 2} L${x0 + side + 90} ${y1 - s / 2 - 120 * k}`} stroke={st.accent} strokeWidth={3} />
                ) : null}
              </g>
            );
          })}
        </svg>
        {items.map((it, k) => {
          const idx = order.indexOf(it);
          const rf = sync.frameOf('reveal', idx) ?? Math.round((0.3 + 0.9 * k) * fps);
          const p = interpolate(frame, [rf, rf + 10], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
          // a figure said at the cut is on the cut (faint until its word); one said later waits off screen
          const floor = rf <= 12 ? SCALE_CUT_FLOOR : 0;
          const small = k > 0;
          const top = small ? y1 - 120 * k - 110 : 120 + 30;
          const left = small ? x0 + side + 110 : x0 + 40;
          const size = fitSize(fmt(it), st.display, small ? 700 : side - 80, small ? 120 : 150, 400, 64);
          return (
            <div key={k} style={{position: 'absolute', left: left * u, top: top * u, opacity: floor + (1 - floor) * p, transform: `translateY(${(1 - p) * 14 * u}px)`}}>
              <div style={{fontFamily: st.display, fontSize: size * u, color: small ? st.accent : st.secondary, lineHeight: 1}}>{fmt(it)}</div>
              <SubLine size={40} color={st.secondary} style={{maxWidth: (small ? 760 : side - 80) * u}}>{it.label}</SubLine>
            </div>
          );
        })}
        {props.title || props.kicker ? (
          // The title block owns the top-right corner, right of the big square and clear of the small figures'
          // labels. Was: it sat bottom-right on the caption line, where the small item's label landed on it
          // (salad_back u104 'quantity of oil' over 'Quantity of oil vs. warehouse receipts', u113) or shared its
          // baseline and read as one line (u098, u154).
          <div data-qc="scale-title" style={{position: 'absolute', right: 110 * u, top: SCALE_TITLE_TOP * u, textAlign: 'right',
            maxWidth: (1920 - 110 - (x0 + side + 90)) * u}}>
            {props.kicker ? <Label size={32} color={alpha(st.secondary, 0.8)}>{props.kicker}</Label> : null}
            {props.title ? <SubLine size={44} color={st.secondary}>{props.title}</SubLine> : null}
            <Label size={32} color={st.accent}>{`${Math.round(ratio).toLocaleString('en-US')}× apart, by area`}</Label>
          </div>
        ) : null}
      </AbsoluteFill>
      {props.source ? (
        <SourceSlug text={props.source} color={alpha(st.secondary, 0.6)} />
      ) : null}
    </StageBackdrop>
  );
};

// ---------------------------------------------------------------- unit grid

export type UnitGridProps = {
  total: number;
  count: number;
  /** the statement, e.g. "1 in 7" or "86%" (display face) */
  headline: string;
  label?: string;
  kicker?: string;
  icon?: 'dot' | 'square' | 'mile';
  source?: string;
  tone?: StageTone;
};

/** 1080p height kept free under a unit grid for its label (48px serif line + air). */
export const GRID_LABEL_BAND = 114;
/** The label's lift over the caption floor. Was 10: after the camera's push-in it sat 10px over the caption pill and
 *  read as part of the subtitle (ep01 u032 "miles never to be spent"); 40 keeps it ~30px clear at the push's end. */
export const GRID_LABEL_LIFT = 40;

export const UnitGrid: React.FC<{props: UnitGridProps; duration: number}> = ({props, duration}) => (
  <StageTheme force>
    <GridInner props={props} duration={duration} />
  </StageTheme>
);

const GridInner: React.FC<{props: UnitGridProps; duration: number}> = ({props, duration}) => {
  const st = useStage();
  const {u, fps, captionSafe} = useTheme();
  const frame = useCurrentFrame();
  const sync = useSync();
  const total = Math.max(2, Math.min(100, Math.round(num(props.total, 10))));
  const count = Math.max(0, Math.min(total, Math.round(num(props.count, 1))));
  const land = sync.frameOf('land') ?? Math.round(Math.min(duration * 0.35, 0.9 * fps));
  const bottom = captionSafe ? 200 : 80;
  const cols = total <= 12 ? total : total <= 20 ? 10 : 10;
  const rowsN = Math.ceil(total / cols);
  const areaW = 1500;
  // Was: the label was laid over the grid's last row (salad-oil "90%": the ten EMPTY cells, the point of the
  // picture, sat under "share of market Allied bought") and the grid ran into the caption band. The label now owns
  // a band of its own above the captions and the grid stops above it.
  const labelBand = props.label ? GRID_LABEL_BAND : 0;
  const areaH = 1080 - 130 - bottom - 230 - labelBand;
  const cell = Math.min(areaW / cols, areaH / rowsN, total <= 12 ? 240 : 170);
  const r = cell * (total <= 12 ? 0.36 : 0.4);
  const gridW = cell * cols;
  const gx = (1920 - gridW) / 2;
  const gy = 130 + 230 + (areaH - cell * rowsN) / 2;
  const headIn = interpolate(frame, [land - 3, land + 6], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const kick = spring({frame: frame - land, fps, config: {damping: 12, stiffness: 190, mass: 0.6}});
  return (
    <StageBackdrop duration={duration} tone={props.tone ?? 'ink'} seed={seedOf(props.headline ?? 'grid')} light={{x: 50, y: 50}}>
      <AbsoluteFill>
        <div style={{position: 'absolute', top: 120 * u, width: '100%', display: 'flex', flexDirection: 'column', alignItems: 'center'}}>
          {props.kicker ? <Pill text={props.kicker} tone="ink" size={32} /> : null}
          <div {...slot('figure')} style={{fontFamily: st.display, fontSize: 150 * u, lineHeight: 1, color: st.secondary, opacity: cutFloor(headIn),
            transform: `scale(${frame < land ? 1 : 1.06 - 0.06 * kick})`, marginTop: 10 * u}}>{str(props.headline).toUpperCase()}</div>
        </div>
        <svg width={1920 * u} height={1080 * u} viewBox="0 0 1920 1080" style={{position: 'absolute', left: 0, top: 0}}>
          {Array.from({length: total}).map((_, i) => {
            const cx = gx + cell * ((i % cols) + 0.5);
            const cy = gy + cell * (Math.floor(i / cols) + 0.5);
            const lit = i < count;
            const at = land + (lit ? Math.round((i / Math.max(1, count)) * Math.min(18, 0.6 * fps)) : 0);
            const on = lit ? interpolate(frame, [at, at + 6], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}) : 0;
            // the cut floor: every cell is on the cut frame (and the statement over it); the lit cells filling is the emphasis
            const appear = cutFloor(interpolate(frame, [i * 0.6, i * 0.6 + 8], [0, 1], {extrapolateRight: 'clamp'}));
            const fill = lit ? alpha(st.accent, on) : 'none';
            const stroke = lit && on > 0.5 ? st.accent : alpha(st.secondary, 0.5);
            return props.icon === 'square' ? (
              <rect key={i} x={cx - r} y={cy - r} width={2 * r} height={2 * r} rx={r * 0.16} fill={fill} stroke={stroke} strokeWidth={Math.max(3, r * 0.08)} opacity={appear} />
            ) : (
              <circle key={i} cx={cx} cy={cy} r={r} fill={fill} stroke={stroke} strokeWidth={Math.max(3, r * 0.08)} opacity={appear} />
            );
          })}
        </svg>
        {props.label ? (
          <div style={{position: 'absolute', bottom: (bottom + GRID_LABEL_LIFT) * u, width: '100%', textAlign: 'center', opacity: cutFloor(headIn)}}>
            <SubLine size={48} color={st.secondary}>{props.label}</SubLine>
          </div>
        ) : null}
      </AbsoluteFill>
      {props.source ? (
        <SourceSlug text={props.source} color={alpha(st.secondary, 0.6)} />
      ) : null}
    </StageBackdrop>
  );
};
