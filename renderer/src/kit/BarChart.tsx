import React from 'react';
import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {
  Backdrop,
  PenMark,
  SourceNote,
  alpha,
  decimalsOf,
  easeOut,
  estLines,
  estWidth,
  formatNumber,
  num,
  progress,
  str,
  toneColor,
  GHOST_ALPHA,
  cutFloor,
} from './common';
import {ChartHeader, HEADER, headerBottom} from './Header';
import {useTheme} from './theme';
import {useSync} from './sync';
import {slot, useCarryTarget, useMicro} from '../motion/context';
import {Sheen} from '../motion/micro';

export type Bar = {label: string; value: number; highlight?: boolean; color?: string};

export type BarChartProps = {
  title?: string;
  subtitle?: string;
  kicker?: string;
  bars: Bar[];
  orientation?: 'horizontal' | 'vertical';
  value_prefix?: string;
  value_suffix?: string;
  decimals?: number;
  max?: number;
  source?: string;
  pen_note?: string; // v1.9
  /** 'pop': value labels show only the true value as the bar lands (see Comparison). */
  count?: 'roll' | 'pop';
};

/**
 * v2.4 bar chart, rebuilt to fill the frame:
 *  - the plot starts right under the header (measured), not at a fixed line;
 *  - horizontal, up to 5 bars: each label sits above its bar, so bars run from the left margin
 *    almost to the right edge, 90-170 px thick, values 56-96 px at the tip;
 *  - horizontal, 6+ bars: labels in a left column, bars ~64% of the row;
 *  - vertical: columns 180-360 px wide, values 56-110 px;
 *  - negative values hang from the baseline (left in horizontal, below in vertical). A legacy
 *    `value_prefix: "-"` with non-negative values is read as negative values;
 *  - labels and the baseline are on the cut frame (cutFloor), each bar's final length shows as a ghost from frame 0
 *    and the solid bar grows into it from frame 2.
 */
export const BarChart: React.FC<{props: BarChartProps; duration: number}> = ({props, duration}) => {
  const {palette, type, u, fps, bottom, g} = useTheme();
  const frame = useCurrentFrame();
  let prefix = str(props.value_prefix);
  const raw = (Array.isArray(props.bars) ? props.bars : []).slice(0, 12).map((b) => ({
    label: str(b?.label),
    value: num(b?.value),
    highlight: Boolean(b?.highlight),
    color: b?.color,
  }));
  // legacy: "-" written as a prefix on positive values meant a drop; draw it as one
  const legacyNeg = /^[-−]$/.test(prefix.trim()) && raw.every((b) => b.value >= 0);
  if (legacyNeg) prefix = '';
  const bars: Bar[] = raw.map((b) => ({...b, value: legacyNeg ? -b.value : b.value}));
  const n = Math.max(1, bars.length);
  const anyHighlight = bars.some((b) => b.highlight);
  const anyNeg = bars.some((b) => b.value < 0);
  const allNeg = anyNeg && bars.every((b) => b.value <= 0);
  const given = Math.abs(num(props.max, 0));
  const posMax = allNeg ? 0 : Math.max(given, ...bars.map((b) => b.value), 0);
  const negMin = Math.min(allNeg ? -given : 0, ...bars.map((b) => b.value), 0);
  const span = Math.max(posMax - negMin, 1e-9);
  const decimals = props.decimals ?? Math.max(0, ...bars.map((b) => decimalsOf(Math.abs(b.value))));
  const suffix = str(props.value_suffix);
  const vertical = props.orientation === 'vertical';
  const fmt = (v: number) => formatNumber(v, decimals, prefix, suffix);
  const pop = props.count === 'pop';
  // v2.6: a value carried in from the previous scene (a hero figure flying into its bar) shows the true value
  // at full strength when it lands: no count-up, no fade
  const carried = useCarryTarget();
  const isCarried = (i: number) => carried === `value:${i}` || (carried === 'highlight' && Boolean(bars[i]?.highlight));
  const micro = useMicro();

  // Timing: bars start almost at once (the labels are already up), staggered; done by ~60%.
  const first = 2;
  const growDur = Math.min(0.9 * fps, Math.max(12, duration * 0.25));
  const stagger = Math.min(7, Math.max(2, (duration * 0.6 - first - growDur) / n));
  // v2.3: a `reveal` sync targeted at a bar's index starts that bar on the spoken word
  const sync = useSync();
  const startOf = (i: number) => sync.targetFrame('reveal', i) ?? first + i * stagger;
  // labels and the baseline are on the cut frame (the cut floor); each bar's final length is there as a ghost, and
  // only the solid bar grows into it (ep01 s29 cut on a header and an empty plot)
  const labelIn = cutFloor(progress(frame, 0, 6, easeOut));
  const axisIn = cutFloor(progress(frame, 0, 10, easeOut));

  const colorFor = (b: Bar) =>
    b.color
      ? toneColor(palette, b.color, palette.accent)
      : anyHighlight
        ? b.highlight
          ? palette.accent
          : alpha(palette.text, 0.3)
        : b.value < 0
          ? palette.negative
          : palette.accent;
  const isStrong = (b: Bar) => !anyHighlight || Boolean(b.highlight);
  // the ghost of a bar's final length: a tinted box with a firm edge (an outline reads at phone size where a 30% fill
  // of an already-dimmed bar did not)
  const ghostBase = (b: Bar) =>
    b.color ? toneColor(palette, b.color, palette.accent) : anyHighlight ? (b.highlight ? palette.accent : palette.text) : b.value < 0 ? palette.negative : palette.accent;
  const ghostStyle = (b: Bar): React.CSSProperties => ({
    background: alpha(ghostBase(b), isStrong(b) ? GHOST_ALPHA : GHOST_ALPHA * 0.6),
    border: `${3 * u}px solid ${alpha(ghostBase(b), isStrong(b) ? 0.8 : 0.5)}`,
    boxSizing: 'border-box',
  });
  const valueOpacity = (p: number) => (pop ? Math.max(0, p * 2.5 - 1.5) : Math.min(1, p * 1.6));
  const shown = (b: Bar, p: number) => formatNumber(b.value * (pop ? 1 : p), decimals, prefix, suffix, b.value);

  const top = headerBottom(props) + (props.title || props.kicker ? 64 : 100);
  const plotBottom = bottom - 6;
  const L = HEADER.left;
  const R = 1800;

  if (!vertical) {
    const stacked = n <= 5;
    // rows share the height so the last bar ends on the plot floor (no dead band under the chart)
    const rowH0 = (plotBottom - top) / n;
    const gap0 = stacked ? Math.max(36, rowH0 * 0.2) : rowH0 * 0.3;
    const rowH = n > 1 ? (plotBottom - top + gap0) / n : rowH0;
    // label / bar / value sizes scale with the room each row has
    const labelSize = stacked ? Math.max(40, Math.min(46, rowH * 0.2)) : Math.max(32, Math.min(42, rowH * 0.34));
    const labelBlock = stacked ? labelSize * 1.15 + 10 : 0;
    const T = Math.max(stacked ? 60 : 28, Math.min(stacked ? 170 : 110, rowH - labelBlock - gap0));
    const V = Math.max(stacked ? 56 : 40, Math.min(stacked ? 96 : 64, T * 0.66));
    const labelW = stacked
      ? 0
      : // one line when the longest label fits in 460 px, else it wraps to two lines in 460 px
        Math.min(460, Math.max(...bars.map((b) => estWidth(b.label, labelSize, 'sans') * 1.04)) + 30);
    const valueW = Math.max(...bars.map((b) => estWidth(fmt(b.value), V))) + 28;
    // value room on whichever side bars grow towards
    const x0 = L + labelW + (anyNeg ? valueW : 0);
    const x1 = R - (allNeg ? 0 : valueW);
    const scale = (x1 - x0) / span;
    const baseX = x0 - negMin * scale;
    return (
      <Backdrop duration={duration}>
        <ChartHeader kicker={props.kicker} title={props.title} subtitle={props.subtitle} />
        <AbsoluteFill>
          <div
            style={{
              position: 'absolute',
              left: (baseX - 1.5) * u,
              top: (top - 8) * u,
              width: 3 * u,
              height: (rowH * (n - 1) + (stacked ? labelBlock : (rowH - T) / 2) + T - (stacked ? 0 : 0) + 16) * u * axisIn,
              background: alpha(palette.text, 0.55),
            }}
          />
          {bars.map((b, i) => {
            const p = progress(frame, startOf(i), growDur, easeOut);
            const rowTop = top + rowH * i;
            const barTop = stacked ? rowTop + labelBlock : rowTop + (rowH - T) / 2;
            const w = Math.abs(b.value) * scale;
            const neg = b.value < 0;
            const c = colorFor(b);
            const strong = isStrong(b);
            const barLeft = neg ? baseX - w * p : baseX;
            // the value waits at the bar's final tip (the ghost's end) and counts there: riding the growing tip, it
            // crossed the ghost while the bar grew into it
            const tipX = neg ? baseX - w : baseX + w;
            const value = isCarried(i) ? fmt(b.value) : shown(b, p);
            const valueEl = b.highlight ? (
              <PenMark kind="circle" delay={startOf(i) + growDur + 2} seed={i + 11} note={props.pen_note}
                noteSide={tipX + estWidth(value, V) + 60 + (props.pen_note?.length ?? 0) * 22 > 1860 ? 'below' : 'right'}>
                {value}
              </PenMark>
            ) : (
              value
            );
            return (
              <React.Fragment key={i}>
                <div
                  style={{
                    position: 'absolute',
                    left: (neg ? baseX - w : baseX) * u,
                    top: barTop * u,
                    height: T * u,
                    width: w * u,
                    ...ghostStyle(b),
                    borderRadius: neg
                      ? `${4 * u * g.radius}px 0 0 ${4 * u * g.radius}px`
                      : `0 ${4 * u * g.radius}px ${4 * u * g.radius}px 0`,
                  }}
                />
                <div
                  style={{
                    position: 'absolute',
                    ...(stacked
                      ? // the label sits over its bar, starting at the baseline (ending there for a drop)
                        neg
                        ? {right: (1920 - baseX + 22) * u, top: rowTop * u, width: (baseX - L) * u, textAlign: 'right'}
                        : {left: (baseX + 22) * u, top: rowTop * u, width: (R - baseX - 22) * u}
                      : {left: L * u, width: (labelW - 24) * u, top: (barTop + T / 2 - labelSize * 1.2) * u,
                        height: labelSize * 2.4 * u, display: 'flex', alignItems: 'center', justifyContent: 'flex-end',
                        textAlign: 'right'}),
                    fontFamily: type.body,
                    fontSize: labelSize * u,
                    fontWeight: strong ? 700 : 500,
                    lineHeight: 1.15,
                    color: strong ? palette.text : alpha(palette.text, 0.62),
                    opacity: labelIn,
                    whiteSpace: stacked ? 'nowrap' : undefined,
                    textWrap: 'balance',
                  }}
                >
                  {b.label}
                </div>
                <div
                  {...slot(`bar:${i}`)}
                  style={{
                    position: 'absolute',
                    left: barLeft * u,
                    top: barTop * u,
                    height: T * u,
                    width: Math.max(0, w * p) * u,
                    overflow: 'hidden',
                    background: c,
                    borderRadius: neg
                      ? `${4 * u * g.radius}px 0 0 ${4 * u * g.radius}px`
                      : `0 ${4 * u * g.radius}px ${4 * u * g.radius}px 0`,
                    boxShadow: strong ? `0 ${8 * u}px ${24 * u}px ${alpha('#000000', 0.12)}` : undefined,
                  }}
                >
                  {micro && b.highlight && p >= 1 ? <Sheen offset={i * 0.7} /> : null}
                </div>
                <div
                  {...slot(`value:${i}`, b.highlight && 'highlight')}
                  style={{
                    position: 'absolute',
                    ...(neg ? {right: (1920 - tipX + 20) * u} : {left: (tipX + 20) * u}),
                    top: (barTop + T / 2 - V * 0.62) * u,
                    height: V * 1.24 * u,
                    display: 'flex',
                    alignItems: 'center',
                    fontFamily: type.numeric,
                    fontVariantNumeric: 'tabular-nums',
                    fontSize: V * u,
                    fontWeight: 700,
                    letterSpacing: '-0.02em',
                    color: strong ? (b.highlight ? c : palette.text) : alpha(palette.text, 0.62),
                    opacity: isCarried(i) ? 1 : valueOpacity(p),
                    whiteSpace: 'nowrap',
                  }}
                >
                  {valueEl}
                </div>
              </React.Fragment>
            );
          })}
        </AbsoluteFill>
        <SourceNote text={props.source} delay={6} />
      </Backdrop>
    );
  }

  // Vertical columns.
  const colW = (R - L) / n;
  const barW = Math.max(Math.min(180, colW * 0.8), Math.min(360, colW * 0.6));
  const V = Math.max(56, Math.min(110, barW * 0.34, (colW - 30) / Math.max(3, ...bars.map((b) => fmt(b.value).length)) * 1.55));
  const labelSize = Math.max(34, Math.min(46, colW * 0.09));
  const labelLines = Math.max(1, ...bars.map((b) => estLines(b.label, labelSize, colW - 24)));
  const labelZone = labelSize * 1.2 * labelLines + 26;
  const valueZone = V * 1.15 + 18;
  const mixed = posMax > 0 && negMin < 0;
  const topReserve = posMax > 0 ? valueZone : labelZone;
  const botReserve = mixed ? Math.max(valueZone, labelZone) : negMin < 0 ? valueZone : labelZone;
  const scale = (plotBottom - top - topReserve - botReserve) / span;
  const base = top + topReserve + posMax * scale;
  return (
    <Backdrop duration={duration}>
      <ChartHeader kicker={props.kicker} title={props.title} subtitle={props.subtitle} />
      <AbsoluteFill>
        <div
          style={{
            position: 'absolute',
            left: (L - 10) * u,
            top: (base - 1.5) * u,
            height: 3 * u,
            width: (R - L + 20) * u * axisIn,
            background: alpha(palette.text, 0.55),
          }}
        />
        {bars.map((b, i) => {
          const p = progress(frame, startOf(i), growDur, easeOut);
          const cx = L + colW * (i + 0.5);
          const h = Math.abs(b.value) * scale;
          const neg = b.value < 0;
          const c = colorFor(b);
          const strong = isStrong(b);
          const tipY = neg ? base + h * p : base - h * p;
          const endY = neg ? base + h : base - h; // the value waits at the final tip (see the horizontal case)
          return (
            <React.Fragment key={i}>
              <div
                style={{
                  position: 'absolute',
                  left: (cx - barW / 2) * u,
                  top: (neg ? base : base - h) * u,
                  width: barW * u,
                  height: h * u,
                  ...ghostStyle(b),
                  borderRadius: neg
                    ? `0 0 ${4 * u * g.radius}px ${4 * u * g.radius}px`
                    : `${4 * u * g.radius}px ${4 * u * g.radius}px 0 0`,
                }}
              />
              <div
                style={{
                  position: 'absolute',
                  left: (cx - barW / 2) * u,
                  top: (neg ? base : tipY) * u,
                  width: barW * u,
                  height: h * p * u,
                  background: c,
                  borderRadius: neg
                    ? `0 0 ${4 * u * g.radius}px ${4 * u * g.radius}px`
                    : `${4 * u * g.radius}px ${4 * u * g.radius}px 0 0`,
                  boxShadow: strong ? `0 ${8 * u}px ${24 * u}px ${alpha('#000000', 0.12)}` : undefined,
                }}
              />
              <div
                style={{
                  position: 'absolute',
                  left: (cx - colW / 2) * u,
                  width: colW * u,
                  top: (neg ? endY + 12 : endY - V * 1.15 - 8) * u,
                  lineHeight: 1.15,
                  textAlign: 'center',
                  fontFamily: type.numeric,
                  fontVariantNumeric: 'tabular-nums',
                  fontSize: V * u,
                  fontWeight: 700,
                  letterSpacing: '-0.02em',
                  color: strong ? (b.highlight ? c : palette.text) : alpha(palette.text, 0.62),
                  opacity: valueOpacity(p),
                  whiteSpace: 'nowrap',
                }}
              >
                {shown(b, p)}
              </div>
              <div
                style={{
                  position: 'absolute',
                  left: (cx - colW / 2 + 12) * u,
                  width: (colW - 24) * u,
                  // the label sits on the other side of the baseline from its bar
                  ...(neg ? {bottom: (1080 - base + 18) * u} : {top: (base + 18) * u}),
                  textAlign: 'center',
                  fontFamily: type.body,
                  fontSize: labelSize * u,
                  lineHeight: 1.2,
                  fontWeight: strong ? 700 : 500,
                  color: strong ? palette.text : alpha(palette.text, 0.62),
                  opacity: labelIn,
                  textWrap: 'balance',
                }}
              >
                {b.label}
              </div>
            </React.Fragment>
          );
        })}
      </AbsoluteFill>
      <SourceNote text={props.source} delay={6} />
    </Backdrop>
  );
};
