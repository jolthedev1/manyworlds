import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {
  Backdrop,
  Kicker,
  Rise,
  SourceNote,
  alpha,
  decimalsOf,
  easeInOut,
  easeOut,
  estLines,
  estWidth,
  formatNumber,
  luminance,
  num,
  progress,
  str,
  toneColor,
} from './common';
import {ChartHeader, headerBottom} from './Header';
import {countEase, countWindow, useSync} from './sync';
import {useTheme} from './theme';
import {contrast} from './stage/tokens';

export type ComparisonSide = {
  label: string;
  value?: number;
  display?: string;
  prefix?: string;
  suffix?: string;
  decimals?: number;
  caption?: string;
  tone?: string;
};

export type ComparisonProps = {
  title?: string;
  subtitle?: string;
  kicker?: string;
  left: ComparisonSide;
  right: ComparisonSide;
  verdict?: string;
  source?: string;
  /** 'roll' counts up from zero; 'pop' shows only the true value, landing in with a short scale-in
   * (evidence-first episodes: a frame never shows a number nobody said). */
  count?: 'roll' | 'pop';
};

export const Comparison: React.FC<{props: ComparisonProps; duration: number}> = ({
  props,
  duration,
}) => {
  const {palette, type, u, fps, bottom, g} = useTheme();
  const frame = useCurrentFrame();
  const left = props.left ?? {label: ''};
  const right = props.right ?? {label: ''};
  const hasHeader = Boolean(props.title || props.subtitle || props.kicker);
  const numeric = (s: ComparisonSide) => s.value !== undefined && s.value !== null && !s.display;
  const bothNumeric = numeric(left) && numeric(right);
  const maxV = Math.max(Math.abs(num(left.value)), Math.abs(num(right.value)), 1e-9);

  const centerY = Math.min(hasHeader ? 600 : 520, bottom - 300);
  const colW = 720;
  const countDur = Math.min(1.6 * fps, Math.max(16, duration * 0.4));
  // v1.1: `land` (target "left"/"right", or untargeted for both) ends that side's count.
  const sync = useSync();
  const win = (delay: number, which: 'left' | 'right') => countWindow(delay + 4, countDur, sync.frameOf('land', which));
  const divider = progress(frame, 2, 26, easeInOut);

  const side = (s: ComparisonSide, cx: number, delay: number, fallbackTone: string, which: 'left' | 'right') => {
    const color = toneColor(palette, s.tone, fallbackTone);
    const [c0, c1] = win(delay, which);
    const t = progress(frame, c0, c1 - c0, sync.frameOf('land', which) !== undefined ? countEase(true) : easeOut);
    const v = num(s.value);
    const dec = s.decimals ?? decimalsOf(v);
    const pop = props.count === 'pop';
    // a pop lands right after the cut, or with a `land` sync in the 6 frames before the spoken word
    const popAt = sync.frameOf('land', which) !== undefined ? c1 - 6 : delay + 4;
    const popIn = progress(frame, popAt, 6, easeOut);
    const shown = numeric(s)
      ? formatNumber(v * (pop ? 1 : t), dec, str(s.prefix), str(s.suffix), v)
      : str(s.display ?? s.value);
    const finalShown = numeric(s) ? formatNumber(v, dec, str(s.prefix), str(s.suffix)) : shown;
    const fontSize = (finalShown.length > 8 ? 160 : 220) * u;
    const barW = bothNumeric ? (560 * Math.abs(v)) / maxV : 0;
    return (
      <div
        style={{
          position: 'absolute',
          left: (cx - colW / 2) * u,
          width: colW * u,
          top: (centerY - 210) * u,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          textAlign: 'center',
        }}
      >
        <Kicker text={str(s.label)} delay={delay} color={color} style={{fontSize: 32 * u, whiteSpace: 'normal'}} />
        <Rise delay={delay + 2} distance={20}>
          <div
            style={{
              position: 'relative',
              fontFamily: type.numeric,
              fontSize,
              fontWeight: 600,
              letterSpacing: '-0.03em',
              lineHeight: 1,
              color: palette.text,
              fontVariantNumeric: 'tabular-nums',
              marginTop: 28 * u,
            }}
          >
            <span style={{visibility: 'hidden'}}>{finalShown}</span>
            <span style={{position: 'absolute', left: 0, right: 0, top: 0,
              ...(pop && numeric(s) ? {opacity: popIn, transform: `scale(${0.9 + 0.1 * popIn})`} : {})}}>{shown}</span>
          </div>
        </Rise>
        {bothNumeric ? (
          <div
            style={{
              width: 560 * u,
              height: 10 * u,
              marginTop: 36 * u,
              background: alpha(palette.text, 0.08),
              borderRadius: 5 * u * g.radius,
              overflow: 'hidden',
            }}
          >
            <div
              style={{
                width: barW * t * u,
                height: '100%',
                background: color,
                borderRadius: 5 * u * g.radius,
              }}
            />
          </div>
        ) : (
          <div style={{width: 80 * u, height: 3 * u, background: color, marginTop: 36 * u, transform: `scaleX(${t})`}} />
        )}
        {s.caption ? (
          <Rise delay={delay + 12} style={{marginTop: 30 * u}}>
            <div
              style={{
                fontFamily: type.body,
                fontSize: 36 * u,
                lineHeight: 1.35,
                color: palette.muted,
                maxWidth: 640 * u,
                textWrap: 'balance',
              }}
            >
              {s.caption}
            </div>
          </Rise>
        ) : null}
      </div>
    );
  };

  if (bothNumeric) return <RatioComparison props={props} duration={duration} />;

  const vsP = progress(frame, 10, 16);
  const verdictDelay = sync.all('land').length
    ? Math.max(win(4, 'left')[1], win(10, 'right')[1]) + 6
    : 8 + countDur + 6; // 1.0 timing

  return (
    <Backdrop duration={duration}>
      <ChartHeader kicker={props.kicker} title={props.title} subtitle={props.subtitle} />
      <AbsoluteFill>
        {/* divider */}
        <div
          style={{
            position: 'absolute',
            left: 959 * u,
            width: 2 * u,
            top: (centerY - 230 + (1 - divider) * 230) * u,
            height: 460 * divider * u,
            background: `linear-gradient(180deg, ${alpha(palette.text, 0)} 0%, ${alpha(palette.text, 0.28)} 30%, ${alpha(palette.text, 0.28)} 70%, ${alpha(palette.text, 0)} 100%)`,
          }}
        />
        <div
          style={{
            position: 'absolute',
            left: (960 - 34) * u,
            top: (centerY - 34) * u,
            width: 68 * u,
            height: 68 * u,
            borderRadius: '50%',
            background: palette.background,
            border: `${1.5 * u}px solid ${alpha(palette.text, 0.3)}`,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            fontFamily: type.heading,
            fontStyle: 'italic',
            fontSize: 28 * u,
            color: palette.muted,
            opacity: vsP,
            transform: `scale(${interpolate(vsP, [0, 1], [0.6, 1])})`,
          }}
        >
          vs
        </div>
        {side(left, 960 - 440, 4, palette.accent_2, 'left')}
        {side(right, 960 + 440, 10, palette.accent, 'right')}
        {props.verdict ? (
          <div style={{position: 'absolute', left: 0, right: 0, top: Math.min(centerY + 300, bottom - 60) * u, textAlign: 'center'}}>
            <Rise delay={verdictDelay}>
              <div
                style={{
                  display: 'inline-block',
                  fontFamily: type.heading,
                  fontSize: 60 * u,
                  color: palette.text,
                  maxWidth: 1500 * u,
                  lineHeight: 1.3,
                  textWrap: 'balance',
                }}
              >
                {props.verdict}
              </div>
            </Rise>
          </div>
        ) : null}
      </AbsoluteFill>
      <SourceNote text={props.source} />
    </Backdrop>
  );
};

/**
 * v2.4: two numeric sides drawn as the ratio itself: two thick bars on one scale that fill the width,
 * the figures set large inside (or just past) the bar ends, labels above, captions below, and the
 * verdict as a closing line. Labels and empty tracks are on screen from frame 0; the bars grow (and
 * a `pop` figure lands) on the default stagger or on the `land` syncs.
 */
/** The bars' shared growth (0..1) at `frame`: ONE clock for both bars, so at every frame their lengths keep the true
 * ratio, and both are already a third drawn on the cut frame. Each side used to grow on its own count window: in
 * salad_back u106 the right bar ($39M, landed at frame 3) was full while the left ($82M, unsynced) was still
 * growing, so for ~15 frames $82M drew SHORTER than $39M, and the accent bar was empty on the cut. The bars finish
 * by the first spoken figure (at least 8 frames), else on the default count. Exported for the test. */
export const barGrowth = (frame: number, lands: Array<number | undefined>, countDur: number) => {
  const ls = lands.filter((x): x is number => x !== undefined && Number.isFinite(x));
  const end = ls.length ? Math.max(8, Math.min(...ls)) : 2 + countDur;
  return 0.35 + 0.65 * progress(frame, 0, end, easeOut);
};

const RatioComparison: React.FC<{props: ComparisonProps; duration: number}> = ({props, duration}) => {
  const {palette, type, u, fps, bottom, g, onStage} = useTheme();
  const frame = useCurrentFrame();
  const sync = useSync();
  const sides: Array<[ComparisonSide, 'left' | 'right']> = [
    [props.left ?? {label: ''}, 'left'],
    [props.right ?? {label: ''}, 'right'],
  ];
  const maxV = Math.max(...sides.map(([s]) => Math.abs(num(s.value))), 1e-9);
  const pop = props.count === 'pop';
  const countDur = Math.min(1.4 * fps, Math.max(14, duration * 0.35));
  const win = (delay: number, which: 'left' | 'right') => countWindow(delay, countDur, sync.frameOf('land', which));

  // colours: explicit tones win; otherwise left = accent_2, right = accent, never the same twice
  const explicit = sides.map(([s]) => (s.tone ? toneColor(palette, s.tone, palette.accent) : null));
  const colours = sides.map(([, w], i) => explicit[i] ?? (w === 'left' ? palette.accent_2 : palette.accent));
  if (colours[0] === colours[1]) {
    const k = explicit[1] && !explicit[0] ? 0 : 1;
    colours[k] = alpha(palette.text, 0.34);
  }

  const L = 140;
  const R = 1780;
  const hasHeader = Boolean(props.title || props.subtitle || props.kicker);
  const headerY = hasHeader ? headerBottom(props) + 40 : 80;
  const labelSize = 46;
  const capSize = 34;
  const anyCaption = sides.some(([s]) => Boolean(s.caption));
  const verdictSize = 60;
  const verdictH = props.verdict ? 36 + estLines(props.verdict, verdictSize, 1640, 'serif') * verdictSize * 1.2 : 0;
  const avail = bottom - 10 - headerY - verdictH;
  const rowFixed = labelSize * 1.2 + 14 + (anyCaption ? 14 + capSize * 1.3 : 0);
  const rowGap = 54;
  const T = Math.max(90, Math.min(170, (avail - rowGap - 2 * rowFixed) / 2));
  const rowH = rowFixed + T;
  const blockH = 2 * rowH + rowGap + verdictH;
  const y0 = headerY + Math.max(0, (bottom - 10 - headerY - blockH) / 2);
  const V = Math.min(132, T * 0.8);
  const labelIn = 0.4 + 0.6 * progress(frame, 0, 6, easeOut);
  const grow = barGrowth(frame, sides.map(([, w]) => sync.frameOf('land', w)), countDur);

  return (
    <Backdrop duration={duration}>
      <ChartHeader kicker={props.kicker} title={props.title} subtitle={props.subtitle} />
      <AbsoluteFill>
        {sides.map(([s, which], i) => {
          const [c0, c1] = win(2 + i * 5, which);
          const synced = sync.frameOf('land', which) !== undefined;
          const t = progress(frame, c0, c1 - c0, synced ? countEase(true) : easeOut);
          const popAt = synced ? c1 - 6 : c0 + 2;
          const popIn = progress(frame, popAt, 6, easeOut);
          const v = num(s.value);
          const dec = s.decimals ?? decimalsOf(v);
          const fin = formatNumber(v, dec, str(s.prefix), str(s.suffix));
          const shown = formatNumber(v * (pop ? 1 : t), dec, str(s.prefix), str(s.suffix), v);
          const W = ((R - L) * Math.abs(v)) / maxV;
          const valueW = estWidth(fin, V) + 70;
          const inside = W >= valueW;
          const top = y0 + i * (rowH + rowGap);
          const barTop = top + labelSize * 1.2 + 14;
          const c = colours[i];
          // v2.5 on the Stage: whichever of ink/cream reads better on this bar (cream bar -> ink figure)
          const onBar = onStage && /^#[0-9a-fA-F]{6}$/.test(c)
            ? (contrast(palette.background, c) >= contrast(palette.text, c) ? palette.background : palette.text)
            : c.startsWith('#') && luminance(c) <= 0.45 ? palette.background : palette.text;
          // an inside figure shows once the growing bar is under it: before, the bar's edge sliced through it (half
          // on-bar ink on the bare track, "$4.6|2")
          const under = inside ? Math.max(0, Math.min(1, (W * grow - (W - 34 - (valueW - 70))) / 40)) : 1;
          const figOpacity = (pop ? popIn : Math.min(1, t * 3)) * under;
          return (
            <React.Fragment key={which}>
              <div
                style={{
                  position: 'absolute',
                  left: L * u,
                  top: top * u,
                  width: (R - L) * u,
                  fontFamily: type.body,
                  fontSize: labelSize * u,
                  fontWeight: 700,
                  lineHeight: 1.2,
                  color: palette.text,
                  whiteSpace: 'nowrap',
                  opacity: labelIn,
                }}
              >
                {str(s.label)}
              </div>
              {/* track: the full scale, so the shorter bar reads as a share of the longer one */}
              <div
                style={{
                  position: 'absolute',
                  left: L * u,
                  top: barTop * u,
                  width: (R - L) * u,
                  height: T * u,
                  background: alpha(palette.text, 0.06),
                  borderRadius: 4 * u * g.radius,
                }}
              />
              <div
                style={{
                  position: 'absolute',
                  left: L * u,
                  top: barTop * u,
                  width: W * grow * u,
                  height: T * u,
                  background: c,
                  borderRadius: 4 * u * g.radius,
                  boxShadow: `0 ${8 * u}px ${24 * u}px ${alpha('#000000', 0.12)}`,
                }}
              />
              <div
                style={{
                  position: 'absolute',
                  // the figure sits where the bar ENDS (it does not ride the growing edge); it takes the on-bar
                  // colour once the bar has grown under it
                  ...(inside ? {right: (1920 - (L + W) + 34) * u} : {left: (L + W * grow + 26) * u}),
                  top: barTop * u,
                  height: T * u,
                  display: 'flex',
                  alignItems: 'center',
                  fontFamily: type.numeric,
                  fontVariantNumeric: 'tabular-nums',
                  fontSize: V * u,
                  fontWeight: 700,
                  letterSpacing: '-0.03em',
                  lineHeight: 1,
                  color: inside ? onBar : palette.text,
                  opacity: figOpacity,
                  transform: pop ? `scale(${0.92 + 0.08 * popIn})` : undefined,
                  transformOrigin: inside ? 'right center' : 'left center',
                  whiteSpace: 'nowrap',
                }}
              >
                {shown}
              </div>
              {s.caption ? (
                <div
                  style={{
                    position: 'absolute',
                    left: L * u,
                    top: (barTop + T + 14) * u,
                    width: (R - L) * u,
                    fontFamily: type.body,
                    fontSize: capSize * u,
                    lineHeight: 1.3,
                    color: palette.muted,
                    whiteSpace: 'nowrap',
                    opacity: progress(frame, 4, 8, easeOut),
                  }}
                >
                  {s.caption}
                </div>
              ) : null}
            </React.Fragment>
          );
        })}
        {props.verdict ? (
          <div style={{position: 'absolute', left: L * u, width: (R - L) * u, top: (y0 + 2 * rowH + rowGap + 36) * u}}>
            <Rise delay={sync.all('land').length ? Math.max(win(2, 'left')[1], win(7, 'right')[1]) + 4 : 7 + countDur + 4} distance={16}>
              <div
                style={{
                  fontFamily: type.heading,
                  fontWeight: type.heading_weight ?? 400,
                  letterSpacing: type.heading_tracking ?? '-0.01em',
                  fontSize: verdictSize * u,
                  lineHeight: 1.2,
                  color: palette.text,
                  textWrap: 'balance',
                }}
              >
                {props.verdict}
              </div>
            </Rise>
          </div>
        ) : null}
      </AbsoluteFill>
      <SourceNote text={props.source} delay={8} />
    </Backdrop>
  );
};
