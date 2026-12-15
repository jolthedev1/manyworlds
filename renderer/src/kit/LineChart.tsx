import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {
  Backdrop,
  PenCircle,
  PenNote,
  usePen,
  SourceNote,
  alpha,
  decimalsOf,
  easeInOut,
  formatNumber,
  niceTicks,
  num,
  partialPolyline,
  pathFrom,
  progress,
  str,
  toneColor,
  useSafeId,
} from './common';
import {ChartHeader} from './Header';
import {useTheme} from './theme';

export type LineSeries = {name?: string; points: number[]; color?: string};
export type LineAnnotation = {index: number; label: string};

export type LineChartProps = {
  title?: string;
  subtitle?: string;
  kicker?: string;
  series: LineSeries[];
  x_labels?: string[];
  y_prefix?: string;
  y_suffix?: string;
  decimals?: number;
  y_min?: number;
  y_max?: number;
  annotations?: LineAnnotation[];
  source?: string;
  pen_note?: string; // v1.9
};

export const LineChart: React.FC<{props: LineChartProps; duration: number}> = ({
  props,
  duration,
}) => {
  const {palette, type, fps, bottom, g} = useTheme();
  const frame = useCurrentFrame();
  const gradId = useSafeId('lcg');
  const pen = usePen();

  const series = (Array.isArray(props.series) ? props.series : [])
    .slice(0, 4)
    .map((s) => ({
      name: str(s?.name),
      points: (Array.isArray(s?.points) ? s.points : []).map((v) => num(v)),
      color: s?.color,
    }))
    .filter((s) => s.points.length >= 2);
  const count = Math.max(2, ...series.map((s) => s.points.length));
  const xLabels = (props.x_labels ?? []).map((l) => str(l));
  const all = series.flatMap((s) => s.points);
  const dataMin = all.length ? Math.min(...all) : 0;
  const dataMax = all.length ? Math.max(...all) : 1;
  const lo =
    props.y_min !== undefined
      ? num(props.y_min)
      : dataMin >= 0 && dataMin <= dataMax * 0.4
        ? 0
        : dataMin - (dataMax - dataMin) * 0.08;
  const hi = props.y_max !== undefined ? num(props.y_max) : dataMax + (dataMax - lo) * 0.04;
  const ticks = niceTicks(lo, hi, 4);
  const yMin = ticks[0];
  const yMax = ticks[ticks.length - 1];
  const decimals = props.decimals ?? Math.max(0, ...all.map(decimalsOf));
  const tickDecimals = Math.max(0, ...ticks.map(decimalsOf));
  const prefix = str(props.y_prefix);
  const suffix = str(props.y_suffix);
  const hasHeader = Boolean(props.title || props.subtitle || props.kicker);

  // Plot area in 1920x1080 viewBox units.
  const X0 = 250;
  const X1 = 1560;
  const Y0 = hasHeader ? 340 : 160;
  const Y1 = bottom - 80;
  const xAt = (i: number) => X0 + ((X1 - X0) * i) / (count - 1);
  const yAt = (v: number) => Y1 - ((Y1 - Y0) * (v - yMin)) / (yMax - yMin || 1);

  // Timing.
  const axisIn = progress(frame, 4, 20, easeInOut);
  const drawStart = hasHeader ? 14 : 6;
  const drawDur = Math.min(3.2 * fps, Math.max(20, duration * 0.58));

  const colorFor = (i: number, c?: string) =>
    toneColor(palette, c, [palette.accent, palette.accent_2, palette.muted, palette.negative][i] ?? palette.muted);

  // End labels (series name + value), pushed apart so they never collide.
  type EndLabel = {i: number; y: number; x: number; value: number; p: number};
  const ends: EndLabel[] = series.map((s, i) => {
    const p = progress(frame, drawStart + i * 8, drawDur, easeInOut);
    const pts = s.points.map((v, k) => [xAt(k), yAt(v)] as [number, number]);
    const part = partialPolyline(pts, p);
    const head = part[part.length - 1];
    // Value at head: interpolate along x.
    const fx = ((head[0] - X0) / (X1 - X0)) * (count - 1);
    const k = Math.min(s.points.length - 2, Math.floor(fx));
    const value = interpolate(fx, [k, k + 1], [s.points[k], s.points[k + 1]], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    });
    return {i, x: head[0], y: head[1], value, p};
  });
  const sorted = [...ends].sort((a, b) => a.y - b.y);
  const labelY = new Map<number, number>();
  let lastY = -Infinity;
  for (const e of sorted) {
    const y = Math.max(e.y, lastY + (series.length > 1 ? 78 : 0));
    labelY.set(e.i, y);
    lastY = y;
  }

  // X labels: at most 8, evenly spaced, always including the last.
  const labelIdx: number[] = [];
  if (xLabels.length) {
    const step = Math.max(1, Math.ceil(xLabels.length / 8));
    for (let i = 0; i < xLabels.length; i += step) labelIdx.push(i);
    if (labelIdx[labelIdx.length - 1] !== xLabels.length - 1) {
      if (xLabels.length - 1 - labelIdx[labelIdx.length - 1] < step / 2) labelIdx.pop();
      labelIdx.push(xLabels.length - 1);
    }
  }

  return (
    <Backdrop duration={duration} lift={{x: 45, y: 55}}>
      <ChartHeader kicker={props.kicker} title={props.title} subtitle={props.subtitle} />
      <AbsoluteFill>
        <svg viewBox="0 0 1920 1080" width="100%" height="100%" style={{overflow: 'visible'}}>
          <defs>
            {series.map((s, i) => (
              <linearGradient key={i} id={`${gradId}-${i}`} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={colorFor(i, s.color)} stopOpacity={i === 0 ? 0.13 : 0.05} />
                <stop offset="100%" stopColor={colorFor(i, s.color)} stopOpacity={0} />
              </linearGradient>
            ))}
          </defs>

          {/* Gridlines + y labels */}
          {ticks.map((t, i) => {
            const y = yAt(t);
            const p = progress(frame, 2 + i * 2, 22, easeInOut);
            return (
              <g key={i} opacity={p}>
                <line
                  x1={X0}
                  x2={X0 + (X1 - X0 + 40) * p}
                  y1={y}
                  y2={y}
                  stroke={alpha(palette.text, i === 0 ? 0.35 : 0.09)}
                  strokeWidth={i === 0 ? 2 : 1.5}
                />
                <text
                  x={X0 - 24}
                  y={y + 9}
                  textAnchor="end"
                  fontFamily={type.numeric}
                  fontSize={25}
                  fill={palette.muted}
                  style={{fontVariantNumeric: 'tabular-nums'}}
                >
                  {formatNumber(t, tickDecimals, prefix, suffix)}
                </text>
              </g>
            );
          })}

          {/* X labels */}
          {labelIdx.map((i) => (
            <text
              key={i}
              x={xAt(i)}
              y={Y1 + 50}
              textAnchor="middle"
              fontFamily={type.body}
              fontSize={25}
              fill={palette.muted}
              opacity={axisIn}
            >
              {xLabels[i]}
            </text>
          ))}

          {/* Annotations */}
          {(props.annotations ?? []).map((a, k) => {
            const idx = Math.max(0, Math.min(count - 1, num(a.index)));
            const x = xAt(idx);
            const reached = ends[0] ? ends[0].x >= x - 1 : true;
            const t0 = drawStart + (drawDur * idx) / (count - 1);
            const p = reached ? progress(frame, t0 - 2, 14) : 0;
            return (
              <g key={k} opacity={p}>
                <line
                  x1={x}
                  x2={x}
                  y1={Y1}
                  y2={Y0 - 6 + (1 - p) * (Y1 - Y0)}
                  stroke={alpha(palette.text, 0.45)}
                  strokeWidth={1.5}
                  strokeDasharray="5 7"
                />
                <text
                  x={x + 12}
                  y={Y0 + 18}
                  fontFamily={type.body}
                  fontSize={24}
                  fontWeight={600}
                  letterSpacing="0.04em"
                  fill={palette.text}
                >
                  {str(a.label)}
                </text>
              </g>
            );
          })}

          {/* Series: area, line, head */}
          {series.map((s, i) => {
            const p = ends[i].p;
            if (p <= 0) return null;
            const c = colorFor(i, s.color);
            const pts = s.points.map((v, k) => [xAt(k), yAt(v)] as [number, number]);
            const part = partialPolyline(pts, p);
            const head = part[part.length - 1];
            const area = `${pathFrom(part)} L${head[0]},${Y1} L${part[0][0]},${Y1} Z`;
            return (
              <g key={i}>
                <path d={area} fill={`url(#${gradId}-${i})`} />
                <path
                  d={pathFrom(part)}
                  fill="none"
                  stroke={c}
                  strokeWidth={(i === 0 ? 6 : 4.5) * g.line}
                  strokeLinejoin="round"
                  strokeLinecap="round"
                />
                <circle cx={head[0]} cy={head[1]} r={20} fill={c} opacity={0.18} />
                <circle cx={head[0]} cy={head[1]} r={9 * Math.sqrt(g.line)} fill={c} stroke={palette.background} strokeWidth={3} />
              </g>
            );
          })}

          {/* End labels */}
          {ends.map((e) => {
            if (e.p <= 0) return null;
            const s = series[e.i];
            const c = colorFor(e.i, s.color);
            const ly = labelY.get(e.i) ?? e.y;
            const o = Math.min(1, e.p * 4);
            return (
              <g key={e.i} opacity={o}>
                <text
                  x={e.x + 30}
                  y={ly + 12}
                  fontFamily={type.numeric}
                  fontSize={38}
                  fontWeight={600}
                  fill={palette.text}
                  style={{fontVariantNumeric: 'tabular-nums'}}
                >
                  {formatNumber(e.value, decimals, prefix, suffix)}
                </text>
                {s.name ? (
                  <text
                    x={e.x + 30}
                    y={pen.on && e.i === 0 ? (ly < Y0 + 120 ? ly - 52 : ly + 84) : ly + 44}
                    fontFamily={type.body}
                    fontSize={22}
                    fontWeight={600}
                    letterSpacing="0.12em"
                    fill={c}
                  >
                    {s.name.toUpperCase()}
                  </text>
                ) : null}
              </g>
            );
          })}
          {/* v1.9 brand pen: circle the headline series' final figure, note beside it */}
          {pen.on && ends[0] && ends[0].p >= 1 ? (() => {
            const e = ends[0];
            const ly = labelY.get(0) ?? e.y;
            const label = formatNumber(e.value, decimals, prefix, suffix);
            const w = label.length * 23 + 20;
            const t0 = drawStart + drawDur + 2;
            const below = ly < Y0 + 120;
            return (
              <g>
                <PenCircle cx={e.x + 30 + w / 2 - 10} cy={ly + 4} rx={w / 2 + 18} ry={44} delay={t0} seed={9} />
                <PenNote x={Math.min(e.x + 30 + w + 30, 1890)} y={below ? ly + 110 : ly - 56} text={props.pen_note}
                  delay={t0 + 14} anchor={e.x + 30 + w + 30 > 1700 ? 'end' : 'start'} />
              </g>
            );
          })() : null}
        </svg>
      </AbsoluteFill>
      <SourceNote text={props.source} />
    </Backdrop>
  );
};
