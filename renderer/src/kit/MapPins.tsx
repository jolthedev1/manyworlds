import React from 'react';
import {AbsoluteFill, Img, interpolate, spring, useCurrentFrame} from 'remotion';
import {
  Grain,
  Vignette,
  alpha,
  easeInOut,
  num,
  partialPolyline,
  pathFrom,
  progress,
  resolveSrc,
  str,
  toneColor,
  useSafeId,
  CUT_FLOOR,
  cutFloor,
} from './common';
import {ChartHeader} from './Header';
import {useTransparent} from './sync';
import {useTheme} from './theme';

export type MapPin = {
  x: number; // 0..1 across the frame
  y: number; // 0..1 down the frame
  label: string;
  sublabel?: string;
  emphasis?: boolean;
  label_side?: 'left' | 'right' | 'top' | 'bottom';
};

export type MapArc = {from: number; to: number; tone?: string};

export type MapPinsProps = {
  title?: string;
  subtitle?: string;
  kicker?: string;
  background_src?: string;
  pins: MapPin[];
  arcs?: MapArc[];
  region_label?: string;
};

const W = 1920;
const H = 1080;

/** Stylised pseudo-cylindrical graticule (no real geography). */
export const Graticule: React.FC<{color: string; p: number}> = ({color, p}) => {
  const cx = W / 2;
  const cy = H / 2 + 20;
  const R = 960;
  const Ry = 560;
  const lonX = (lon: number, lat: number) => cx + (lon / 180) * R * (0.55 + 0.45 * Math.cos((lat * Math.PI) / 180));
  const latY = (lat: number) => cy - (lat / 90) * Ry;
  const meridians: string[] = [];
  for (let lon = -180; lon <= 180; lon += 15) {
    const pts: Array<[number, number]> = [];
    for (let lat = -90; lat <= 90; lat += 5) pts.push([lonX(lon, lat), latY(lat)]);
    meridians.push(pathFrom(pts));
  }
  const parallels: Array<{d: string; lat: number}> = [];
  for (let lat = -75; lat <= 75; lat += 15) {
    parallels.push({d: `M${lonX(-180, lat)},${latY(lat)} L${lonX(180, lat)},${latY(lat)}`, lat});
  }
  // Dot field inside the outline gives a "data map" texture.
  const dots: Array<[number, number]> = [];
  for (let lat = -80; lat <= 80; lat += 4) {
    for (let lon = -178; lon <= 178; lon += 4) {
      // deterministic sparse pattern
      const h = Math.sin(lon * 12.9898 + lat * 78.233) * 43758.5453;
      if (h - Math.floor(h) < 0.12) dots.push([lonX(lon, lat), latY(lat)]);
    }
  }
  return (
    <g opacity={p}>
      {parallels.map((m, i) => (
        <path key={`p${i}`} d={m.d} stroke={color} strokeOpacity={m.lat === 0 ? 0.2 : 0.08} strokeWidth={m.lat === 0 ? 1.6 : 1.2} fill="none" />
      ))}
      {meridians.map((d, i) => (
        <path key={`m${i}`} d={d} stroke={color} strokeOpacity={i === 0 || i === meridians.length - 1 ? 0.22 : 0.08} strokeWidth={1.2} fill="none" />
      ))}
      {dots.map(([x, y], i) => (
        <circle key={`d${i}`} cx={x} cy={y} r={1.8} fill={color} opacity={0.14} />
      ))}
    </g>
  );
};

export const MapPins: React.FC<{props: MapPinsProps; duration: number}> = ({props, duration}) => {
  const {palette, type, fps, u, texture} = useTheme();
  const transparent = useTransparent();
  const frame = useCurrentFrame();
  const glowId = useSafeId('mpg');
  const pins = (Array.isArray(props.pins) ? props.pins : []).slice(0, 12).map((p) => ({
    x: Math.max(0, Math.min(1, num(p?.x, 0.5))),
    y: Math.max(0, Math.min(1, num(p?.y, 0.5))),
    label: str(p?.label),
    sublabel: p?.sublabel ? str(p.sublabel) : undefined,
    emphasis: Boolean(p?.emphasis),
    side: p?.label_side,
  }));
  const anyEmph = pins.some((p) => p.emphasis);
  const arcs = (Array.isArray(props.arcs) ? props.arcs : []).filter(
    (a) => pins[num(a?.from, -1)] && pins[num(a?.to, -1)] && a.from !== a.to,
  );
  const hasHeader = Boolean(props.title || props.subtitle || props.kicker);

  const first = hasHeader ? 14 : 8;
  const stagger = Math.min(12, Math.max(3, (duration * 0.4) / Math.max(1, pins.length)));
  const pinStart = (i: number) => first + i * stagger;
  const arcDur = Math.min(1 * fps, Math.max(12, duration * 0.25));

  const zoom = interpolate(frame, [0, Math.max(1, duration)], [1, 1.035]);
  const gridP = cutFloor(progress(frame, 0, 24, easeInOut));

  return (
    <AbsoluteFill style={{backgroundColor: transparent ? undefined : palette.background, overflow: 'hidden'}}>
      <AbsoluteFill style={{transform: `scale(${zoom})`}}>
        <AbsoluteFill
          style={{
            background: transparent
              ? alpha(palette.background, 0.25)
              : `radial-gradient(ellipse 70% 70% at 50% 50%, ${alpha(palette.surface, 0.9)} 0%, ${alpha(palette.background, 0)} 80%)`,
          }}
        />
        {props.background_src ? (
          <AbsoluteFill>
            <Img
              src={resolveSrc(props.background_src)}
              style={{width: '100%', height: '100%', objectFit: 'cover', opacity: 0.6, filter: 'saturate(0.5) brightness(0.8)'}}
            />
            <AbsoluteFill style={{background: alpha(palette.background, 0.35)}} />
          </AbsoluteFill>
        ) : null}
        <AbsoluteFill>
          <svg viewBox={`0 0 ${W} ${H}`} width="100%" height="100%" preserveAspectRatio="xMidYMid slice">
            <defs>
              <filter id={glowId} x="-50%" y="-50%" width="200%" height="200%">
                <feGaussianBlur stdDeviation="6" />
              </filter>
            </defs>
            {props.background_src ? null : <Graticule color={palette.text} p={gridP} />}

            {/* arcs */}
            {arcs.map((a, k) => {
              const A = pins[a.from];
              const B = pins[a.to];
              const ax = A.x * W;
              const ay = A.y * H;
              const bx = B.x * W;
              const by = B.y * H;
              const mx = (ax + bx) / 2;
              const my = (ay + by) / 2;
              const dist = Math.hypot(bx - ax, by - ay);
              // control point lifted "north" (perpendicular, upward side)
              let nx = -(by - ay) / (dist || 1);
              let ny = (bx - ax) / (dist || 1);
              if (ny > 0) {
                nx = -nx;
                ny = -ny;
              }
              const lift = dist * 0.22;
              const qx = mx + nx * lift;
              const qy = my + ny * lift;
              const pts: Array<[number, number]> = [];
              for (let s = 0; s <= 48; s++) {
                const t = s / 48;
                pts.push([
                  (1 - t) * (1 - t) * ax + 2 * (1 - t) * t * qx + t * t * bx,
                  (1 - t) * (1 - t) * ay + 2 * (1 - t) * t * qy + t * t * by,
                ]);
              }
              const start = Math.max(pinStart(a.from), pinStart(a.to)) + 8 + k * 4;
              const p = progress(frame, start, arcDur, easeInOut);
              if (p <= 0) return null;
              const part = partialPolyline(pts, p);
              const head = part[part.length - 1];
              const c = toneColor(palette, a.tone, palette.accent);
              return (
                <g key={k}>
                  <path d={pathFrom(pts)} stroke={c} strokeOpacity={0.12 * p} strokeWidth={2} fill="none" strokeDasharray="2 10" strokeLinecap="round" />
                  <path d={pathFrom(part)} stroke={c} strokeWidth={3.5} fill="none" strokeLinecap="round" />
                  {p < 1 ? (
                    <>
                      <circle cx={head[0]} cy={head[1]} r={12} fill={c} filter={`url(#${glowId})`} />
                      <circle cx={head[0]} cy={head[1]} r={5} fill={palette.text} />
                    </>
                  ) : null}
                </g>
              );
            })}

            {/* pins */}
            {pins.map((pin, i) => {
              const x = pin.x * W;
              const y = pin.y * H;
              const t0 = pinStart(i);
              const pop = spring({frame: frame - t0, fps, config: {damping: 12, stiffness: 170, mass: 0.6}});
              const fade = spring({frame: frame - t0 - 4, fps, config: {damping: 200}});
              const strong = !anyEmph || pin.emphasis;
              const c = strong ? palette.accent : palette.text;
              const r = strong ? 11 : 8;
              // the cut floor: every pin is on the cut frame (dimmed); its turn pops it and starts its pulse
              if (frame < t0)
                return <circle key={i} cx={x} cy={y} r={r} fill={c} stroke={palette.background} strokeWidth={3} opacity={CUT_FLOOR} />;
              // pulse ring repeats every 1.6 s
              const period = Math.round(1.6 * fps);
              const ph = ((frame - t0) % period) / period;
              return (
                <g key={i}>
                  <circle cx={x} cy={y} r={r + 34 * ph} fill="none" stroke={c} strokeWidth={2} opacity={(1 - ph) * 0.55 * fade} />
                  <circle cx={x} cy={y} r={r * 2.2 * pop} fill={c} opacity={0.18} />
                  <circle cx={x} cy={y} r={r * pop} fill={c} stroke={palette.background} strokeWidth={3} />
                </g>
              );
            })}
          </svg>
        </AbsoluteFill>
        {/* Labels as HTML chips so they sit cleanly above arcs and grid */}
        <AbsoluteFill>
          {pins.map((pin, i) => {
            const t0 = pinStart(i);
            // the cut floor: the place names are on the cut frame, dimmed, and come up on their pin's turn
            const fade = frame < t0 ? 1 : spring({frame: frame - t0 - 4, fps, config: {damping: 200}});
            const shown = frame < t0 ? CUT_FLOOR : cutFloor(fade);
            const strong = !anyEmph || pin.emphasis;
            const side = pin.side ?? (pin.x > 0.72 ? 'left' : 'right');
            const off = 28 * u;
            const slide = (1 - fade) * 14 * u;
            const transform = {
              right: `translate(${off - slide}px, -50%)`,
              left: `translate(calc(-100% - ${off - slide}px), -50%)`,
              top: `translate(-50%, calc(-100% - ${off - slide}px))`,
              bottom: `translate(-50%, ${off - slide}px)`,
            }[side];
            return (
              <div
                key={i}
                style={{
                  position: 'absolute',
                  left: `${pin.x * 100}%`,
                  top: `${pin.y * 100}%`,
                  transform,
                  opacity: shown,
                  padding: `${8 * u}px ${14 * u}px ${9 * u}px`,
                  borderRadius: 4 * u,
                  background: alpha(palette.background, 0.74),
                  border: `${1 * u}px solid ${alpha(palette.text, strong ? 0.16 : 0.08)}`,
                  textAlign: side === 'left' ? 'right' : side === 'right' ? 'left' : 'center',
                  whiteSpace: 'nowrap',
                }}
              >
                <div
                  style={{
                    fontFamily: type.body,
                    fontSize: (strong ? 30 : 26) * u,
                    fontWeight: 600,
                    lineHeight: 1.15,
                    color: palette.text,
                  }}
                >
                  {pin.label}
                </div>
                {pin.sublabel ? (
                  <div
                    style={{
                      fontFamily: type.numeric,
                      fontSize: 21 * u,
                      letterSpacing: '0.03em',
                      lineHeight: 1.3,
                      marginTop: 3 * u,
                      color: strong ? palette.accent : palette.muted,
                    }}
                  >
                    {pin.sublabel}
                  </div>
                ) : null}
              </div>
            );
          })}
        </AbsoluteFill>
      </AbsoluteFill>
      {hasHeader ? (
        <AbsoluteFill
          style={{
            background: `linear-gradient(180deg, ${alpha(palette.background, 0.85)} 0%, ${alpha(palette.background, 0)} 32%)`,
          }}
        />
      ) : null}
      <ChartHeader kicker={props.kicker} title={props.title} subtitle={props.subtitle} />
      {props.region_label ? (
        <RegionLabel text={props.region_label} />
      ) : null}
      {texture ? null : (
        <>
          {transparent ? null : <Vignette strength={0.6} />}
          <Grain />
        </>
      )}
    </AbsoluteFill>
  );
};

const RegionLabel: React.FC<{text: string}> = ({text}) => {
  const {palette, type, u} = useTheme();
  const frame = useCurrentFrame();
  const p = progress(frame, 6, 30);
  return (
    <div
      style={{
        position: 'absolute',
        right: 140 * u,
        top: 104 * u,
        fontFamily: type.body,
        fontSize: 22 * u,
        fontWeight: 600,
        letterSpacing: `${0.2 + 0.2 * p}em`,
        textTransform: 'uppercase',
        color: palette.muted,
        opacity: p * 0.9,
      }}
    >
      {text}
    </div>
  );
};
