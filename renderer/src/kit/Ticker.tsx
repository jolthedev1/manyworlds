import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {landPop} from './BigNumber';
import {Backdrop, SourceNote, alpha, cutFloor, decimalsOf, formatNumber, num, partialPolyline, pathFrom, progress, str, useEnter, useSafeId} from './common';
import {countEase, countWindow, useSync, useTransparent} from './sync';
import {useTheme} from './theme';

export type TickerProps = {
  symbol: string;
  name?: string;
  price: number;
  change?: number;
  change_pct?: number;
  currency_prefix?: string;
  points?: number[];
  date?: string;
  source?: string;
};


/**
 * Stock price card: the price counts up (landing on a `land` sync if given) while the
 * sparkline draws on in step; change / change % appear in the up or down tone.
 */
export const Ticker: React.FC<{props: TickerProps; duration: number}> = ({props, duration}) => {
  const {palette, type, u, fps, g} = useTheme();
  const frame = useCurrentFrame();
  const sync = useSync();
  const transparent = useTransparent();
  const gradId = useSafeId('tkg');
  const glowId = useSafeId('tkglow');

  const price = num(props.price);
  const change = props.change !== undefined && props.change !== null ? num(props.change) : undefined;
  const pct = props.change_pct !== undefined && props.change_pct !== null ? num(props.change_pct) : undefined;
  const points = (Array.isArray(props.points) ? props.points : []).map((p) => num(p)).filter((p) => Number.isFinite(p));
  const hasSpark = points.length >= 2;
  const down = (change ?? pct ?? 0) < 0;
  const tone = down ? palette.negative : palette.accent_2;
  const prefix = props.currency_prefix ?? '$';
  const from = hasSpark ? points[0] : change !== undefined ? price - change : price * 0.92;

  const [c0, c1] = countWindow(10, Math.min(1.8 * fps, Math.max(0.8 * fps, duration * 0.5)), sync.frameOf('land'));
  const t = countEase(sync.frameOf('land') !== undefined)(progress(frame, c0, c1 - c0, (x) => x));
  const current = from + (price - from) * t;
  const landed = progress(frame, c1 - 2, 10);
  const pop = landPop(frame, c1) + 0.6 * sync.hit();

  // the cut floor: the card and its head are on the cut frame (the line and the count are the emphasis)
  const cardIn = cutFloor(useEnter(0));
  const headIn = cutFloor(useEnter(4));

  // Sparkline geometry (card-local units).
  const SW = 1080;
  const SH = 200;
  const lo = hasSpark ? Math.min(...points) : 0;
  const hi = hasSpark ? Math.max(...points) : 1;
  const pad = (hi - lo) * 0.12 || 1;
  const sx = (i: number) => (i / Math.max(1, points.length - 1)) * SW;
  const sy = (v: number) => SH - ((v - (lo - pad)) / (hi - lo + 2 * pad)) * SH;
  const full: Array<[number, number]> = points.map((v, i) => [sx(i), sy(v)]);
  const drawn = partialPolyline(full, t);
  const head = drawn[drawn.length - 1];
  const area = drawn.length > 1 ? `${pathFrom(drawn)} L${head[0].toFixed(1)},${SH} L0,${SH} Z` : '';

  const dec = 2;
  const priceText = formatNumber(current, dec, prefix);
  const finalText = formatNumber(price, dec, prefix);
  const sign = (v: number) => (v > 0 ? '+' : v < 0 ? '−' : '');
  const changeText = [
    change !== undefined ? `${sign(change)}${formatNumber(Math.abs(change), dec)}` : null,
    pct !== undefined ? `(${sign(pct)}${formatNumber(Math.abs(pct), Math.max(1, decimalsOf(pct)))}%)` : null,
  ]
    .filter(Boolean)
    .join('  ');

  return (
    <Backdrop duration={duration} lift={{x: 50, y: 48}}>
      <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center', paddingBottom: 70 * u}}>
        <div
          style={{
            position: 'relative',
            width: 1220 * u,
            padding: `${50 * u}px ${70 * u}px ${44 * u}px`,
            borderRadius: 18 * u * g.radius,
            background: transparent
              ? `linear-gradient(160deg, ${alpha(palette.surface, 0.86)} 0%, ${alpha(palette.background, 0.9)} 100%)`
              : `linear-gradient(160deg, ${alpha(palette.surface, 1)} 0%, ${alpha(palette.background, 1)} 100%)`,
            backdropFilter: transparent ? `blur(${16 * u}px)` : undefined,
            border: `${1 * u}px solid ${alpha(palette.text, 0.1)}`,
            boxShadow: `0 ${40 * u}px ${100 * u}px rgba(0,0,0,0.5)`,
            opacity: cardIn,
            transform: `translateY(${(1 - cardIn) * 40 * u}px) scale(${0.97 + 0.03 * cardIn})`,
            overflow: 'hidden',
          }}
        >
          <div style={{display: 'flex', alignItems: 'center', justifyContent: 'space-between', opacity: headIn}}>
            <div style={{display: 'flex', alignItems: 'center', gap: 22 * u}}>
              <span
                style={{
                  fontFamily: type.numeric,
                  fontWeight: 700,
                  fontSize: 30 * u,
                  letterSpacing: '0.08em',
                  color: palette.background,
                  background: palette.text,
                  padding: `${6 * u}px ${16 * u}px`,
                  borderRadius: 6 * u,
                }}
              >
                {str(props.symbol).toUpperCase()}
              </span>
              {props.name ? <span style={{fontFamily: type.body, fontSize: 30 * u, color: palette.muted}}>{props.name}</span> : null}
            </div>
            {props.date ? (
              <span style={{fontFamily: type.body, fontSize: 22 * u, letterSpacing: '0.12em', textTransform: 'uppercase', color: palette.muted}}>
                {props.date}
              </span>
            ) : null}
          </div>

          <div style={{display: 'flex', alignItems: 'baseline', gap: 40 * u, marginTop: 26 * u}}>
            <div
              style={{
                position: 'relative',
                fontFamily: type.numeric,
                fontWeight: 600,
                fontSize: 150 * u,
                lineHeight: 1,
                letterSpacing: '-0.03em',
                color: palette.text,
                fontVariantNumeric: 'tabular-nums',
                transform: `scale(${1 + 0.04 * pop})`,
                transformOrigin: '0% 80%',
                textShadow: `0 0 ${50 * u * landed}px ${alpha(tone, 0.35)}`,
              }}
            >
              <span style={{visibility: 'hidden'}}>{finalText}</span>
              <span style={{position: 'absolute', left: 0, top: 0}}>{priceText}</span>
            </div>
            {changeText ? (
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 12 * u,
                  fontFamily: type.numeric,
                  fontWeight: 600,
                  fontSize: 42 * u,
                  color: tone,
                  fontVariantNumeric: 'tabular-nums',
                  opacity: landed,
                  transform: `translateY(${(1 - landed) * 14 * u}px)`,
                }}
              >
                <svg width={28 * u} height={24 * u} viewBox="0 0 28 24">
                  <path d={down ? 'M2 3 L26 3 L14 22 Z' : 'M2 21 L26 21 L14 2 Z'} fill={tone} />
                </svg>
                {changeText}
              </div>
            ) : null}
          </div>

          {hasSpark ? (
            <svg width={SW * u} height={(SH + 20) * u} viewBox={`0 -10 ${SW} ${SH + 20}`} style={{display: 'block', marginTop: 34 * u, overflow: 'visible'}}>
              <defs>
                <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor={tone} stopOpacity={0.32} />
                  <stop offset="100%" stopColor={tone} stopOpacity={0} />
                </linearGradient>
                <filter id={glowId} x="-50%" y="-50%" width="200%" height="200%">
                  <feGaussianBlur stdDeviation="6" />
                </filter>
              </defs>
              {/* reference: the opening value */}
              <line x1={0} x2={SW} y1={sy(points[0])} y2={sy(points[0])} stroke={palette.text} strokeOpacity={0.22} strokeWidth={1.5} strokeDasharray="4 8" />
              {area ? <path d={area} fill={`url(#${gradId})`} /> : null}
              <path d={pathFrom(drawn)} fill="none" stroke={tone} strokeWidth={4 * g.line} strokeLinejoin="round" strokeLinecap="round" />
              {t > 0 ? (
                <>
                  <circle cx={head[0]} cy={head[1]} r={14} fill={tone} opacity={0.6} filter={`url(#${glowId})`} />
                  <circle cx={head[0]} cy={head[1]} r={7} fill={palette.text} stroke={tone} strokeWidth={3} />
                </>
              ) : null}
            </svg>
          ) : null}
        </div>
      </AbsoluteFill>
      <SourceNote text={props.source} />
    </Backdrop>
  );
};
