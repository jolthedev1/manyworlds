import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame} from 'remotion';
import {Backdrop, alpha, cutFloor, str} from './common';
import {ChartHeader} from './Header';
import {revealFrames, useSync} from './sync';
import {useTheme} from './theme';

export type BulletItem = string | {text: string; detail?: string};

export type BulletListProps = {
  title?: string;
  subtitle?: string;
  kicker?: string;
  items: BulletItem[];
  numbered?: boolean;
  focus_latest?: boolean;
};

export const BulletList: React.FC<{props: BulletListProps; duration: number}> = ({props, duration}) => {
  const {palette, type, u, fps} = useTheme();
  const frame = useCurrentFrame();
  const items = (Array.isArray(props.items) ? props.items : []).slice(0, 7).map((it) =>
    typeof it === 'string' ? {text: it} : {text: str(it?.text), detail: it?.detail ? str(it.detail) : undefined},
  );
  const n = Math.max(1, items.length);
  const hasHeader = Boolean(props.title || props.subtitle || props.kicker);
  const numbered = props.numbered !== false;
  const focusLatest = props.focus_latest !== false;
  const anyDetail = items.some((i) => i.detail);

  // Items reveal evenly across the first ~60% of the beat.
  const first = hasHeader ? 14 : 6;
  const span = Math.max(n * 4, duration * 0.55 - first);
  const at = (i: number) => first + (n === 1 ? 0 : (span * i) / (n - 1));
  // v1.1: a `reveal` sync with target = item index makes that item appear on its frame.
  const sync = useSync();
  const starts = revealFrames(
    items.map((_, i) => at(i)),
    items.map((_, i) => sync.targetFrame('reveal', i)),
  );
  const latest = starts.filter((st) => frame >= st).length - 1;

  const textSize = (n > 5 ? 36 : anyDetail ? 42 : 46) * u;
  const gap = (n > 5 ? 24 : anyDetail ? 34 : 40) * u;

  return (
    <Backdrop duration={duration} lift={{x: 35, y: 50}}>
      <ChartHeader kicker={props.kicker} title={props.title} subtitle={props.subtitle} />
      <AbsoluteFill
        style={{
          justifyContent: hasHeader ? 'flex-start' : 'center',
          paddingTop: hasHeader ? 340 * u : 0,
          paddingLeft: 140 * u,
          paddingRight: 240 * u,
        }}
      >
        <div style={{display: 'flex', flexDirection: 'column', gap}}>
          {items.map((it, i) => {
            const p = spring({frame: frame - starts[i], fps, config: {damping: 200, stiffness: 120}});
            const dim =
              focusLatest && latest > i
                ? interpolate(frame, [starts[i + 1] ?? 0, (starts[i + 1] ?? 0) + 10], [1, 0.5], {
                    extrapolateLeft: 'clamp',
                    extrapolateRight: 'clamp',
                  })
                : 1;
            const isLatest = i === latest;
            return (
              <div
                key={i}
                style={{
                  display: 'flex',
                  alignItems: 'baseline',
                  // the cut floor: every item is on the cut frame, dimmed; each comes up as it is reached
                  opacity: cutFloor(p) * dim,
                  transform: `translateX(${(1 - p) * -36 * u}px)`,
                }}
              >
                <div
                  style={{
                    width: 96 * u,
                    flexShrink: 0,
                    fontFamily: type.numeric,
                    fontVariantNumeric: 'tabular-nums',
                    fontSize: textSize * 0.62,
                    fontWeight: 600,
                    letterSpacing: '0.06em',
                    color: palette.accent,
                    position: 'relative',
                    top: -textSize * 0.08,
                  }}
                >
                  {numbered ? (
                    String(i + 1).padStart(2, '0')
                  ) : (
                    <span
                      style={{
                        display: 'inline-block',
                        width: 26 * u,
                        height: 3 * u,
                        background: palette.accent,
                        verticalAlign: 'middle',
                      }}
                    />
                  )}
                </div>
                <div style={{borderLeft: `${2 * u}px solid ${alpha(palette.text, isLatest && focusLatest ? 0.5 : 0.14)}`, paddingLeft: 32 * u}}>
                  <div
                    style={{
                      fontFamily: type.heading,
                      fontSize: textSize,
                      lineHeight: 1.22,
                      color: palette.text,
                      textWrap: 'balance',
                    }}
                  >
                    {it.text}
                  </div>
                  {it.detail ? (
                    <div
                      style={{
                        fontFamily: type.body,
                        fontSize: 26 * u,
                        lineHeight: 1.4,
                        color: palette.muted,
                        marginTop: 8 * u,
                      }}
                    >
                      {it.detail}
                    </div>
                  ) : null}
                </div>
              </div>
            );
          })}
        </div>
      </AbsoluteFill>
    </Backdrop>
  );
};
