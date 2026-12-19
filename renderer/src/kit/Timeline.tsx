import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame} from 'remotion';
import {Backdrop, alpha, cutFloor, easeInOut, easeOut, estLines, estWidth, glueName, progress, str} from './common';
import {ChartHeader, headerBottom} from './Header';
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
  const {palette, type, u, fps, bottom} = useTheme();
  const frame = useCurrentFrame();
  const events = (Array.isArray(props.events) ? props.events : []).slice(0, 8).map((e) => ({
    date: str(e?.date),
    label: str(e?.label),
    detail: e?.detail ? str(e.detail) : undefined,
  }));
  const n = Math.max(1, events.length);
  const hasHeader = Boolean(props.title || props.subtitle || props.kicker);
  const alternate = n > 4;

  // v2.4 geometry: events sit in equal columns across the full content width, with type sized to the
  // room each column has (dates 60-84 px, labels 36-46 px), vertically centred under the header.
  const X0 = 140;
  const X1 = 1780;
  const colW = (X1 - X0) / n;
  const xAt = (i: number) => X0 + colW * (i + 0.5);
  const labelW = alternate ? Math.min(600, colW * 2 - 50) : Math.min(640, colW - 40);
  const dateCap = alternate ? 60 : n <= 3 ? 100 : 76;
  // dates never collide: the longest one fits its column (with a 0.9 non-focus factor of slack)
  const dateSize = Math.max(44, Math.min(dateCap, (colW - 50) / Math.max(1, ...events.map((e) => estWidth(e.date, 1) * 0.98))));
  const labelSize = alternate ? 38 : n <= 3 ? 54 : 46;
  const detailSize = alternate ? 34 : 36;
  const stem = alternate ? 44 : n <= 3 ? 84 : 64;
  const linesOf = (t: string, sz: number) => estLines(t, sz, labelW, 'sans');
  const lblH = Math.max(0, ...events.map((e) => linesOf(glueName(e.label), labelSize) * labelSize * 1.25 +
    (e.detail ? 8 + linesOf(e.detail, detailSize) * detailSize * 1.3 : 0)));
  const dateH = dateSize * 1.1;
  const top = hasHeader ? headerBottom(props) + 40 : 80;
  const avail = bottom - 10 - top;
  // above the axis: the date (or, alternating, a whole block); below: the label block
  const aboveH = alternate ? dateH + lblH + stem + 14 : dateH + stem;
  const belowH = alternate ? dateH + lblH + stem + 14 : lblH + stem + 14;
  const axisY = top + Math.max(0, (avail - aboveH - belowH) / 2) + aboveH;
  const lineStart = 2;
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
            top: (axisY - 2) * u,
            width: (X1 - X0) * u * cutFloor(progress(frame, 0, 8, easeOut)),
            height: 4 * u,
            background: alpha(palette.text, 0.16),
          }}
        />
        <div
          style={{
            position: 'absolute',
            left: X0 * u,
            top: (axisY - 3) * u,
            width: (headX - X0) * u,
            height: 6 * u,
            background: `linear-gradient(90deg, ${alpha(palette.text, 0.35)} 0%, ${alpha(palette.text, 0.8)} 100%)`,
          }}
        />
        {lineP > 0 && lineP < 1 ? (
          <div
            style={{
              position: 'absolute',
              // the glow trails the head inside the axis: never ahead of its start (off the sheet on a desk)
              left: Math.max(X0, headX - 80) * u,
              top: (axisY - 4) * u,
              width: Math.min(80, headX - X0) * u,
              height: 8 * u,
              borderRadius: 3 * u,
              background: `linear-gradient(90deg, ${alpha(palette.accent, 0)} 0%, ${palette.accent} 100%)`,
              boxShadow: `0 0 ${18 * u}px ${palette.accent}`,
            }}
          />
        ) : null}

        {/* v2.4: every event's slot is marked from frame 0 (hollow rings); the line fills them in */}
        {events.map((_, i) => (
          <div
            key={`ghost${i}`}
            style={{
              position: 'absolute',
              left: (xAt(i) - 12) * u,
              top: (axisY - 12) * u,
              width: 24 * u,
              height: 24 * u,
              borderRadius: '50%',
              border: `${4 * u}px solid ${alpha(palette.text, 0.28)}`,
              background: palette.background,
              opacity: cutFloor(progress(frame, i, 6, easeOut)),
            }}
          />
        ))}
        {events.map((e, i) => {
          const x = xAt(i);
          const t0 = reachFrame(x);
          const pop = spring({frame: frame - t0, fps, config: {damping: 14, stiffness: 160, mass: 0.6}});
          const fade = spring({frame: frame - t0 - 3, fps, config: {damping: 200}});
          // the cut floor: every event's date and label are on the cut frame (dimmed); the line reaching it brings it
          // to full strength (ep01 s67 cut on a bare line and dots)
          const shown = cutFloor(fade);
          const above = alternate ? i % 2 === 0 : false;
          const isFocus = hl !== undefined && hl !== null ? i === hl : i === latest;
          const nodeColor = isFocus ? palette.accent : palette.text;
          const r = (isFocus ? 22 : 15) * u;
          const textColor = isFocus ? palette.text : alpha(palette.text, 0.78);

          const dateEl = (
            <div
              style={{
                fontFamily: type.numeric,
                fontSize: (isFocus ? dateSize : dateSize * 0.9) * u,
                fontWeight: 700,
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
                fontSize: labelSize * u,
                fontWeight: isFocus ? 700 : 500,
                lineHeight: 1.25,
                color: textColor,
                marginTop: 8 * u,
                textWrap: 'balance',
              }}
            >
              {glueName(e.label)}
            </div>
          );
          const detailEl = e.detail ? (
            <div
              style={{
                fontFamily: type.body,
                fontSize: detailSize * u,
                lineHeight: 1.3,
                color: palette.muted,
                marginTop: 6 * u,
                textWrap: 'balance',
              }}
            >
              {e.detail}
            </div>
          ) : null;

          // an end event's block keeps inside the axis's span (X0..X1), set flush to that edge, never past it
          const bl = Math.min(X1 - labelW, Math.max(X0, x - labelW / 2));
          const blockStyle: React.CSSProperties = {
            position: 'absolute',
            left: bl * u,
            width: labelW * u,
            textAlign: bl > x - labelW / 2 + 0.5 ? 'left' : bl < x - labelW / 2 - 0.5 ? 'right' : 'center',
            opacity: shown,
          };

          return (
            <React.Fragment key={i}>
              {/* stem */}
              <div
                style={{
                  position: 'absolute',
                  left: (x - 1.5) * u,
                  width: 3 * u,
                  top: (above ? axisY - stem : axisY) * u,
                  height: stem * u,
                  background: alpha(palette.text, 0.35),
                  opacity: shown,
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
                  border: `${5 * u}px solid ${nodeColor}`,
                  transform: `scale(${pop})`,
                  boxShadow: isFocus ? `0 0 0 ${8 * u}px ${alpha(palette.accent, 0.16)}` : undefined,
                }}
              >
                <div
                  style={{
                    position: 'absolute',
                    inset: 5 * u,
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
                      bottom: `calc(100% - ${(axisY - stem) * u}px)`,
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
