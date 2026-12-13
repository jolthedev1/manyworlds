import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame} from 'remotion';
import {Backdrop, alpha, easeInOut, progress, str} from './common';
import {ChartHeader} from './Header';
import {revealFrames, useSync} from './sync';
import {useTheme} from './theme';

export type TimelineEvent = {date: string; label: string; detail?: string};

export type TimelineProps = {
  title?: string;
  subtitle?: string;
  kicker?: string;
  events: TimelineEvent[];
  highlight_index?: number;
};

export const Timeline: React.FC<{props: TimelineProps; duration: number}> = ({props, duration}) => {
  const {palette, type, u, fps} = useTheme();
  const frame = useCurrentFrame();
  const events = (Array.isArray(props.events) ? props.events : []).slice(0, 8).map((e) => ({
    date: str(e?.date),
    label: str(e?.label),
    detail: e?.detail ? str(e.detail) : undefined,
  }));
  const n = Math.max(1, events.length);
  const hasHeader = Boolean(props.title || props.subtitle || props.kicker);
  const alternate = n > 4;

  const X0 = 200;
  const X1 = 1720;
  const axisY = hasHeader ? 640 : 560;
  const pad = n === 1 ? (X1 - X0) / 2 : 70;
  const xAt = (i: number) => (n === 1 ? (X0 + X1) / 2 : X0 + pad + ((X1 - X0 - 2 * pad) * i) / (n - 1));
  const spacing = n > 1 ? (X1 - X0 - 2 * pad) / (n - 1) : 800;
  const labelW = Math.min(520, alternate ? spacing * 2 - 50 : spacing - 40);

  const lineStart = hasHeader ? 10 : 4;
  const lineDur = Math.min(4 * fps, Math.max(24, duration * 0.62));
  // Frame at which the default eased line reaches x (inverse of the progress, by search).
  const defaultReach = (x: number) => {
    const target = (x - X0) / (X1 - X0);
    let lo = 0;
    let hi = 1;
    for (let k = 0; k < 20; k++) {
      const mid = (lo + hi) / 2;
      if (easeInOut(mid) < target) lo = mid;
      else hi = mid;
    }
    return lineStart + lineDur * lo;
  };
  // v1.1: `reveal` syncs (target = event index) pin each node to its spoken word. The
  // line head then travels node to node (eased per segment) so it arrives exactly on time.
  const sync = useSync();
  const synced = events.map((_, i) => sync.targetFrame('reveal', i));
  const anySynced = synced.some((f) => f !== undefined);
  const reach = anySynced ? revealFrames(events.map((_, i) => defaultReach(xAt(i))), synced) : events.map((_, i) => defaultReach(xAt(i)));
  let headX: number;
  let lineP: number;
  if (!anySynced) {
    lineP = progress(frame, lineStart, lineDur, easeInOut);
    headX = X0 + (X1 - X0) * lineP;
  } else {
    const keys: Array<[number, number]> = [[Math.min(lineStart, reach[0] - 1), X0]];
    events.forEach((_, i) => keys.push([Math.max(reach[i], keys[keys.length - 1][0] + 1), xAt(i)]));
    const lastF = keys[keys.length - 1][0];
    keys.push([lastF + Math.max(8, lineStart + lineDur - defaultReach(xAt(n - 1))), X1]);
    headX = X0;
    for (let k = 0; k < keys.length - 1; k++) {
      const [f0, x0] = keys[k];
      const [f1, x1] = keys[k + 1];
      if (frame >= f0) headX = x0 + (x1 - x0) * progress(frame, f0, f1 - f0, easeInOut);
    }
    lineP = (headX - X0) / (X1 - X0);
  }
  const reachFrame = (x: number) => {
    const i = events.findIndex((_, k) => Math.abs(xAt(k) - x) < 1e-6);
    return i >= 0 ? reach[i] : defaultReach(x);
  };

  const revealed = events.map((_, i) => frame >= reachFrame(xAt(i)));
  const latest = revealed.lastIndexOf(true);
  const hl = props.highlight_index;

  return (
    <Backdrop duration={duration}>
      <ChartHeader kicker={props.kicker} title={props.title} subtitle={props.subtitle} />
      <AbsoluteFill>
        {/* axis: faint full track + bright drawn portion */}
        <div
          style={{
            position: 'absolute',
            left: X0 * u,
            top: (axisY - 1) * u,
            width: (X1 - X0) * u,
            height: 2 * u,
            background: alpha(palette.text, 0.1),
          }}
        />
        <div
          style={{
            position: 'absolute',
            left: X0 * u,
            top: (axisY - 1.5) * u,
            width: (headX - X0) * u,
            height: 3 * u,
            background: `linear-gradient(90deg, ${alpha(palette.text, 0.15)} 0%, ${alpha(palette.text, 0.65)} 100%)`,
          }}
        />
        {lineP > 0 && lineP < 1 ? (
          <div
            style={{
              position: 'absolute',
              left: (headX - 60) * u,
              top: (axisY - 3) * u,
              width: 60 * u,
              height: 6 * u,
              borderRadius: 3 * u,
              background: `linear-gradient(90deg, ${alpha(palette.accent, 0)} 0%, ${palette.accent} 100%)`,
              boxShadow: `0 0 ${18 * u}px ${palette.accent}`,
            }}
          />
        ) : null}

        {events.map((e, i) => {
          const x = xAt(i);
          const t0 = reachFrame(x);
          const pop = spring({frame: frame - t0, fps, config: {damping: 14, stiffness: 160, mass: 0.6}});
          const fade = spring({frame: frame - t0 - 3, fps, config: {damping: 200}});
          const above = alternate ? i % 2 === 0 : false;
          const isFocus = hl !== undefined && hl !== null ? i === hl : i === latest;
          const nodeColor = isFocus ? palette.accent : palette.text;
          const r = (isFocus ? 13 : 9) * u;
          const stem = 44;
          const textColor = isFocus ? palette.text : alpha(palette.text, 0.78);

          const dateEl = (
            <div
              style={{
                fontFamily: type.numeric,
                fontSize: (isFocus ? 44 : 38) * u,
                fontWeight: 600,
                letterSpacing: '-0.01em',
                color: isFocus ? palette.accent : palette.text,
                fontVariantNumeric: 'tabular-nums',
                lineHeight: 1.1,
              }}
            >
              {e.date}
            </div>
          );
          const labelEl = (
            <div
              style={{
                fontFamily: type.body,
                fontSize: 27 * u,
                fontWeight: 500,
                lineHeight: 1.3,
                color: textColor,
                marginTop: 8 * u,
                textWrap: 'balance',
              }}
            >
              {e.label}
            </div>
          );
          const detailEl = e.detail ? (
            <div
              style={{
                fontFamily: type.body,
                fontSize: 22 * u,
                lineHeight: 1.35,
                color: palette.muted,
                marginTop: 6 * u,
                textWrap: 'balance',
              }}
            >
              {e.detail}
            </div>
          ) : null;

          const blockStyle: React.CSSProperties = {
            position: 'absolute',
            left: (x - labelW / 2) * u,
            width: labelW * u,
            textAlign: 'center',
            opacity: fade,
          };

          return (
            <React.Fragment key={i}>
              {/* stem */}
              <div
                style={{
                  position: 'absolute',
                  left: (x - 0.75) * u,
                  width: 1.5 * u,
                  top: (above ? axisY - stem * fade : axisY) * u,
                  height: stem * fade * u,
                  background: alpha(palette.text, 0.35),
                }}
              />
              {/* node */}
              <div
                style={{
                  position: 'absolute',
                  left: x * u - r,
                  top: axisY * u - r,
                  width: r * 2,
                  height: r * 2,
                  borderRadius: '50%',
                  background: palette.background,
                  border: `${3 * u}px solid ${nodeColor}`,
                  transform: `scale(${pop})`,
                  boxShadow: isFocus ? `0 0 0 ${8 * u}px ${alpha(palette.accent, 0.16)}` : undefined,
                }}
              >
                <div
                  style={{
                    position: 'absolute',
                    inset: 3 * u,
                    borderRadius: '50%',
                    background: nodeColor,
                    opacity: isFocus ? 1 : 0.85,
                  }}
                />
              </div>
              {alternate ? (
                above ? (
                  <div
                    style={{
                      ...blockStyle,
                      bottom: `calc(100% - ${(axisY - stem - 14) * u}px)`,
                      transform: `translateY(${(1 - fade) * 16 * u}px)`,
                    }}
                  >
                    {dateEl}
                    {labelEl}
                    {detailEl}
                  </div>
                ) : (
                  <div
                    style={{
                      ...blockStyle,
                      top: (axisY + stem + 14) * u,
                      transform: `translateY(${(1 - fade) * -16 * u}px)`,
                    }}
                  >
                    {dateEl}
                    {labelEl}
                    {detailEl}
                  </div>
                )
              ) : (
                <>
                  <div
                    style={{
                      ...blockStyle,
                      bottom: `calc(100% - ${(axisY - 36) * u}px)`,
                      transform: `translateY(${(1 - fade) * 16 * u}px)`,
                    }}
                  >
                    {dateEl}
                  </div>
                  <div
                    style={{
                      ...blockStyle,
                      top: (axisY + stem + 14) * u,
                      transform: `translateY(${interpolate(fade, [0, 1], [-16, 0]) * u}px)`,
                    }}
                  >
                    {React.cloneElement(labelEl, {style: {...labelEl.props.style, marginTop: 0}})}
                    {detailEl}
                  </div>
                </>
              )}
            </React.Fragment>
          );
        })}
      </AbsoluteFill>
    </Backdrop>
  );
};
