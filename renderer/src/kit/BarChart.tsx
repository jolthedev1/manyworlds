import React from 'react';
import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {
  Backdrop,
  PenMark,
  SourceNote,
  alpha,
  decimalsOf,
  easeOut,
  formatNumber,
  num,
  progress,
  str,
  toneColor,
} from './common';
import {ChartHeader} from './Header';
import {useTheme} from './theme';
import {useSync} from './sync';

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

export const BarChart: React.FC<{props: BarChartProps; duration: number}> = ({props, duration}) => {
  const {palette, type, u, fps, bottom, g} = useTheme();
  const frame = useCurrentFrame();
  const bars: Bar[] = (Array.isArray(props.bars) ? props.bars : []).slice(0, 12).map((b) => ({
    label: str(b?.label),
    value: Math.max(0, num(b?.value)),
    highlight: Boolean(b?.highlight),
    color: b?.color,
  }));
  const n = Math.max(1, bars.length);
  const anyHighlight = bars.some((b) => b.highlight);
  const max = Math.max(num(props.max, 0), ...bars.map((b) => b.value), 1e-9);
  const decimals = props.decimals ?? Math.max(0, ...bars.map((b) => decimalsOf(b.value)));
  const prefix = str(props.value_prefix);
  const suffix = str(props.value_suffix);
  const vertical = props.orientation === 'vertical';
  const hasHeader = Boolean(props.title || props.subtitle || props.kicker);

  // Timing: bars start after the header, staggered; all finished by ~65% of the beat.
  const first = hasHeader ? 12 : 4;
  const growDur = Math.min(1.1 * fps, Math.max(14, duration * 0.3));
  const stagger = Math.min(7, Math.max(2, (duration * 0.65 - first - growDur) / n));
  // v2.3: a `reveal` sync targeted at a bar's index starts that bar on the spoken word; bars
  // without one keep the stagger
  const sync = useSync();
  const startOf = (i: number) => sync.targetFrame('reveal', i) ?? first + i * stagger;

  const colorFor = (b: Bar) =>
    b.color
      ? toneColor(palette, b.color, palette.accent)
      : !anyHighlight || b.highlight
        ? palette.accent
        : alpha(palette.muted, 0.38);

  // Plot area (1920x1080 reference units).
  const top = hasHeader ? 330 : 170;

  if (!vertical) {
    const labelW = 380;
    const x0 = 140 + labelW + 30;
    const x1 = 1600;
    const rowH = (bottom - top) / n;
    const barH = Math.min(58, rowH * 0.56);
    return (
      <Backdrop duration={duration}>
        <ChartHeader kicker={props.kicker} title={props.title} subtitle={props.subtitle} />
        <AbsoluteFill>
          {/* baseline */}
          <div
            style={{
              position: 'absolute',
              left: (x0 - 1) * u,
              top: (top - 10) * u,
              width: 2 * u,
              height: (bottom - top + 10) * u * progress(frame, first - 6, 18),
              background: alpha(palette.text, 0.35),
            }}
          />
          {bars.map((b, i) => {
            const p = progress(frame, startOf(i), growDur, easeOut);
            const cy = top + rowH * (i + 0.5);
            const w = ((x1 - x0) * b.value) / max;
            const c = colorFor(b);
            const strong = !anyHighlight || b.highlight;
            return (
              <React.Fragment key={i}>
                <div
                  style={{
                    position: 'absolute',
                    left: 140 * u,
                    width: labelW * u,
                    top: (cy - 30) * u,
                    height: 60 * u,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'flex-end',
                    textAlign: 'right',
                    fontFamily: type.body,
                    fontSize: 30 * u,
                    fontWeight: strong ? 600 : 400,
                    color: strong ? palette.text : palette.muted,
                    opacity: Math.min(1, p * 2),
                    lineHeight: 1.1,
                  }}
                >
                  {b.label}
                </div>
                <div
                  style={{
                    position: 'absolute',
                    left: x0 * u,
                    top: (cy - barH / 2) * u,
                    height: barH * u,
                    width: Math.max(0, w * p) * u,
                    background: c,
                    borderRadius: `0 ${3 * u * g.radius}px ${3 * u * g.radius}px 0`,
                    boxShadow: strong ? `0 ${10 * u}px ${30 * u}px ${alpha('#000000', 0.35)}` : undefined,
                  }}
                />
                <div
                  style={{
                    position: 'absolute',
                    left: (x0 + w * p + 18) * u,
                    top: (cy - 30) * u,
                    height: 60 * u,
                    display: 'flex',
                    alignItems: 'center',
                    fontFamily: type.numeric,
                    fontVariantNumeric: 'tabular-nums',
                    fontSize: 32 * u,
                    fontWeight: 600,
                    color: strong ? palette.text : palette.muted,
                    opacity: props.count === 'pop' ? Math.max(0, p * 2.5 - 1.5) : Math.min(1, p * 1.6),
                    whiteSpace: 'nowrap',
                  }}
                >
                  {b.highlight ? (
                    <PenMark kind="circle" delay={startOf(i) + growDur + 2} seed={i + 11} note={props.pen_note}
                      noteSide={x0 + w + 260 + (props.pen_note?.length ?? 0) * 20 > 1840 ? 'below' : 'right'}>
                      {formatNumber(b.value * (props.count === 'pop' ? 1 : p), decimals, prefix, suffix)}
                    </PenMark>
                  ) : (
                    formatNumber(b.value * (props.count === 'pop' ? 1 : p), decimals, prefix, suffix)
                  )}
                </div>
              </React.Fragment>
            );
          })}
        </AbsoluteFill>
        <SourceNote text={props.source} />
      </Backdrop>
    );
  }

  // Vertical columns.
  const left = 160;
  const right = 1760;
  const base = bottom - 70;
  const colW = (right - left) / n;
  const barW = Math.min(150, colW * 0.56);
  const maxH = base - top - 60;
  return (
    <Backdrop duration={duration}>
      <ChartHeader kicker={props.kicker} title={props.title} subtitle={props.subtitle} />
      <AbsoluteFill>
        <div
          style={{
            position: 'absolute',
            left: (left - 20) * u,
            top: base * u,
            height: 2 * u,
            width: (right - left + 40) * u * progress(frame, first - 6, 18),
            background: alpha(palette.text, 0.35),
          }}
        />
        {bars.map((b, i) => {
          const p = progress(frame, startOf(i), growDur, easeOut);
          const cx = left + colW * (i + 0.5);
          const h = (maxH * b.value) / max;
          const c = colorFor(b);
          const strong = !anyHighlight || b.highlight;
          return (
            <React.Fragment key={i}>
              <div
                style={{
                  position: 'absolute',
                  left: (cx - barW / 2) * u,
                  top: (base - h * p) * u,
                  width: barW * u,
                  height: h * p * u,
                  background: c,
                  borderRadius: `${3 * u * g.radius}px ${3 * u * g.radius}px 0 0`,
                }}
              />
              <div
                style={{
                  position: 'absolute',
                  left: (cx - colW / 2) * u,
                  width: colW * u,
                  top: (base - h * p - 56) * u,
                  textAlign: 'center',
                  fontFamily: type.numeric,
                  fontVariantNumeric: 'tabular-nums',
                  fontSize: 32 * u,
                  fontWeight: 600,
                  color: strong ? palette.text : palette.muted,
                  opacity: props.count === 'pop' ? Math.max(0, p * 2.5 - 1.5) : Math.min(1, p * 1.6),
                }}
              >
                {formatNumber(b.value * (props.count === 'pop' ? 1 : p), decimals, prefix, suffix)}
              </div>
              <div
                style={{
                  position: 'absolute',
                  left: (cx - colW / 2 + 6) * u,
                  width: (colW - 12) * u,
                  top: (base + 20) * u,
                  textAlign: 'center',
                  fontFamily: type.body,
                  fontSize: 26 * u,
                  lineHeight: 1.2,
                  fontWeight: strong ? 600 : 400,
                  color: strong ? palette.text : palette.muted,
                  opacity: Math.min(1, p * 2),
                }}
              >
                {b.label}
              </div>
            </React.Fragment>
          );
        })}
      </AbsoluteFill>
      <SourceNote text={props.source} />
    </Backdrop>
  );
};
