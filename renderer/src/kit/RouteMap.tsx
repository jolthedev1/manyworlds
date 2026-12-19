import React from 'react';
import {AbsoluteFill, Img, interpolate, spring, useCurrentFrame} from 'remotion';
import {Graticule} from './MapPins';
import {CUT_FLOOR, Grain, SourceNote, Vignette, alpha, cutFloor, easeInOut, num, partialPolyline, pathFrom, progress, resolveSrc, str, toneColor, useSafeId} from './common';
import {ChartHeader} from './Header';
import {revealFrames, useSync, useTransparent} from './sync';
import {useTheme} from './theme';
import {GeoRouteMap, GeoRouteMapProps, MAP_CUT_FLOOR} from './GeoRouteMap';

export type RoutePoint = {x: number; y: number; label?: string};
export type Route = {from: number; to: number; tone?: string; dashed?: boolean};
/** Geographic mode (real Natural Earth land, projection, great-circle arcs): any of these keys. */
export const isGeoRouteMap = (p: Record<string, unknown>): boolean =>
  ['hubs', 'projection', 'view', 'view_to', 'highlight_regions'].some((k) => p?.[k] !== undefined && p?.[k] !== null);

export type RouteMapProps = {
  title?: string;
  subtitle?: string;
  kicker?: string;
  map_src?: string;
  points: RoutePoint[];
  routes: Route[];
  region_label?: string;
  source?: string;
};

const W = 1920;
const H = 1080;

/** Quadratic route bowed to one side (north-ish), sampled to a polyline. */
const routePath = (ax: number, ay: number, bx: number, by: number): Array<[number, number]> => {
  const dist = Math.hypot(bx - ax, by - ay) || 1;
  let nx = -(by - ay) / dist;
  let ny = (bx - ax) / dist;
  if (ny > 0) {
    nx = -nx;
    ny = -ny;
  }
  const lift = dist * 0.16;
  const qx = (ax + bx) / 2 + nx * lift;
  const qy = (ay + by) / 2 + ny * lift;
  const pts: Array<[number, number]> = [];
  for (let s = 0; s <= 60; s++) {
    const t = s / 60;
    pts.push([
      (1 - t) * (1 - t) * ax + 2 * (1 - t) * t * qx + t * t * bx,
      (1 - t) * (1 - t) * ay + 2 * (1 - t) * t * qy + t * t * by,
    ]);
  }
  return pts;
};

/**
 * Routes drawn progressively between points over a real map plate (`map_src`) or a
 * stylised graticule. Points pop in as their first route starts; labels are chips.
 * A `reveal` sync with target = route index starts that route on its frame.
 */
const PlateRouteMap: React.FC<{props: RouteMapProps; duration: number}> = ({props, duration}) => {
  const {palette, type, u, fps, texture, g} = useTheme();
  const frame = useCurrentFrame();
  const sync = useSync();
  const transparent = useTransparent();
  const glowId = useSafeId('rmglow');
  const points = (Array.isArray(props.points) ? props.points : []).slice(0, 16).map((p) => ({
    x: Math.max(0, Math.min(1, num(p?.x, 0.5))),
    y: Math.max(0, Math.min(1, num(p?.y, 0.5))),
    label: p?.label ? str(p.label) : undefined,
  }));
  const routes = (Array.isArray(props.routes) ? props.routes : []).filter(
    (r) => points[num(r?.from, -1)] && points[num(r?.to, -1)] && r.from !== r.to,
  );
  const hasHeader = Boolean(props.title || props.subtitle || props.kicker);
  const n = Math.max(1, routes.length);
  const first = hasHeader ? 16 : 8;
  const win = Math.max(n * 8, duration * 0.62 - first);
  const each = Math.min(1.5 * fps, Math.max(14, (win / n) * 1.3));
  const step = n > 1 ? (win - each) / (n - 1) : 0;
  const starts = revealFrames(
    routes.map((_, k) => first + Math.max(0, step) * k),
    routes.map((_, k) => sync.targetFrame('reveal', k)),
  );
  const pointStart = points.map((_, i) => {
    const s = routes.map((r, k) => (r.from === i || r.to === i ? (r.from === i ? starts[k] : starts[k] + each * 0.85) : Infinity));
    const m = Math.min(...s);
    return Number.isFinite(m) ? m : first;
  });

  const zoom = interpolate(frame, [0, Math.max(1, duration)], [1, 1.06]);
  const mapIn = MAP_CUT_FLOOR + (1 - MAP_CUT_FLOOR) * progress(frame, 0, 20, easeInOut);

  return (
    <AbsoluteFill style={{backgroundColor: transparent ? undefined : palette.background, overflow: 'hidden'}}>
      <AbsoluteFill style={{transform: `scale(${zoom})`, transformOrigin: '50% 50%'}}>
        {props.map_src ? (
          <AbsoluteFill style={{opacity: mapIn}}>
            <Img src={resolveSrc(props.map_src)} style={{width: '100%', height: '100%', objectFit: 'cover', filter: 'saturate(0.55) brightness(0.78) contrast(1.06)'}} />
            <AbsoluteFill style={{background: alpha(palette.background, 0.28)}} />
          </AbsoluteFill>
        ) : (
          <>
            <AbsoluteFill
              style={{
                background: transparent
                  ? alpha(palette.background, 0.45)
                  : `radial-gradient(ellipse 70% 70% at 50% 50%, ${alpha(palette.surface, 0.9)} 0%, ${alpha(palette.background, 0)} 80%)`,
              }}
            />
            <AbsoluteFill>
              <svg viewBox={`0 0 ${W} ${H}`} width="100%" height="100%" preserveAspectRatio="xMidYMid slice">
                <Graticule color={palette.text} p={mapIn} />
              </svg>
            </AbsoluteFill>
          </>
        )}
        <AbsoluteFill>
          <svg viewBox={`0 0 ${W} ${H}`} width="100%" height="100%" preserveAspectRatio="xMidYMid slice">
            <defs>
              <filter id={glowId} x="-50%" y="-50%" width="200%" height="200%">
                <feGaussianBlur stdDeviation="7" />
              </filter>
            </defs>
            {routes.map((r, k) => {
              const A = points[r.from];
              const B = points[r.to];
              const pts = routePath(A.x * W, A.y * H, B.x * W, B.y * H);
              const p = progress(frame, starts[k], each, easeInOut);
              if (p <= 0) return null;
              const part = partialPolyline(pts, p);
              const head = part[part.length - 1];
              const c = toneColor(palette, r.tone, palette.accent);
              const dash = r.dashed ? '14 12' : undefined;
              return (
                <g key={k}>
                  <path d={pathFrom(part)} stroke="rgba(0,0,0,0.55)" strokeWidth={10} fill="none" strokeLinecap="round" strokeDasharray={dash} />
                  <path d={pathFrom(part)} stroke={c} strokeOpacity={0.45} strokeWidth={12} fill="none" strokeLinecap="round" filter={`url(#${glowId})`} />
                  <path d={pathFrom(part)} stroke={c} strokeWidth={5 * g.line} fill="none" strokeLinecap="round" strokeLinejoin="round" strokeDasharray={dash} />
                  {p < 1 ? (
                    <>
                      <circle cx={head[0]} cy={head[1]} r={16} fill={c} filter={`url(#${glowId})`} />
                      <circle cx={head[0]} cy={head[1]} r={6.5} fill={palette.text} />
                    </>
                  ) : null}
                </g>
              );
            })}
            {points.map((pt, i) => {
              const t0 = pointStart[i];
              // the cut floor: every place is marked on the cut frame (dimmed); its route reaching it pops it
              if (frame < t0)
                return (
                  <g key={i} opacity={CUT_FLOOR}>
                    <circle cx={pt.x * W} cy={pt.y * H} r={11} fill={palette.background} stroke={palette.accent} strokeWidth={4} />
                    <circle cx={pt.x * W} cy={pt.y * H} r={4.5} fill={palette.text} />
                  </g>
                );
              const pop = spring({frame: frame - t0, fps, config: {damping: 12, stiffness: 170, mass: 0.6}});
              const x = pt.x * W;
              const y = pt.y * H;
              const period = Math.round(1.8 * fps);
              const ph = ((frame - t0) % period) / period;
              return (
                <g key={i}>
                  <circle cx={x} cy={y} r={10 + 30 * ph} fill="none" stroke={palette.accent} strokeWidth={2} opacity={(1 - ph) * 0.5} />
                  <circle cx={x} cy={y} r={11 * pop} fill={palette.background} stroke={palette.accent} strokeWidth={4} />
                  <circle cx={x} cy={y} r={4.5 * pop} fill={palette.text} />
                </g>
              );
            })}
          </svg>
        </AbsoluteFill>
        <AbsoluteFill>
          {points.map((pt, i) => {
            const t0 = pointStart[i] + 4;
            if (!pt.label) return null;
            // the cut floor: the place names are on the cut frame, dimmed, and come up as their routes arrive
            const fade = frame < t0 ? 1 : spring({frame: frame - t0, fps, config: {damping: 200}});
            const shown = frame < t0 ? CUT_FLOOR : cutFloor(fade);
            // Put the chip on the side away from this point's routes.
            let dx = 0;
            for (const r of routes) {
              if (r.from === i) dx += points[r.to].x - pt.x;
              if (r.to === i) dx += points[r.from].x - pt.x;
            }
            const left = dx > 0.02 ? true : dx < -0.02 ? false : pt.x > 0.74;
            const off = 26 * u;
            const slide = (1 - fade) * 12 * u;
            return (
              <div
                key={i}
                style={{
                  position: 'absolute',
                  left: `${pt.x * 100}%`,
                  top: `${pt.y * 100}%`,
                  transform: left ? `translate(calc(-100% - ${off - slide}px), -50%)` : `translate(${off - slide}px, -50%)`,
                  opacity: shown,
                  padding: `${8 * u}px ${16 * u}px ${9 * u}px`,
                  background: alpha(palette.background, 0.86),
                  border: `${1 * u}px solid ${alpha(palette.text, 0.14)}`,
                  borderRadius: 5 * u * g.radius,
                  fontFamily: type.body,
                  fontSize: 25 * u,
                  fontWeight: 600,
                  letterSpacing: '0.02em',
                  color: palette.text,
                  whiteSpace: 'nowrap',
                  boxShadow: `0 ${6 * u}px ${18 * u}px rgba(0,0,0,0.35)`,
                }}
              >
                {pt.label}
              </div>
            );
          })}
        </AbsoluteFill>
      </AbsoluteFill>
      {hasHeader ? (
        <AbsoluteFill style={{background: `linear-gradient(180deg, ${alpha(palette.background, 0.88)} 0%, ${alpha(palette.background, 0)} 34%)`}} />
      ) : null}
      <ChartHeader kicker={props.kicker} title={props.title} subtitle={props.subtitle} />
      {props.region_label ? (
        <div
          style={{
            position: 'absolute',
            right: 140 * u,
            top: 104 * u,
            fontFamily: type.body,
            fontSize: 22 * u,
            fontWeight: 600,
            letterSpacing: '0.3em',
            textTransform: 'uppercase',
            color: palette.muted,
            opacity: mapIn * 0.9,
          }}
        >
          {props.region_label}
        </div>
      ) : null}
      <SourceNote text={props.source} />
      {texture ? null : (
        <>
          <Vignette strength={0.6} />
          <Grain />
        </>
      )}
    </AbsoluteFill>
  );
};

/**
 * route_map: two modes behind one component name.
 *  - geographic (v2.2): `hubs` / `projection` / `view` present -> GeoRouteMap (real land, airports by
 *    IATA code, animated great-circle arcs, camera move between views).
 *  - plate (v1.1): `points` in 0..1 frame space over `map_src` or a stylised graticule.
 */
export const RouteMap: React.FC<{props: RouteMapProps | GeoRouteMapProps; duration: number}> = ({props, duration}) =>
  isGeoRouteMap(props as Record<string, unknown>) ? (
    <GeoRouteMap props={props as GeoRouteMapProps} duration={duration} />
  ) : (
    <PlateRouteMap props={props as RouteMapProps} duration={duration} />
  );
