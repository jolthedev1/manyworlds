import React, {useMemo} from 'react';
import {AbsoluteFill, Easing, interpolate, spring, useCurrentFrame} from 'remotion';
import {CUT_FLOOR, Grain, Vignette, alpha, cutFloor, num, partialPolyline, str, toneColor} from './common';
import {ChartHeader} from './Header';
import {useGeoData, GeoBundle} from './geo/data';
import {MapCanvas, MapLayer} from './geo/MapCanvas';
import {Box4, DETAIL_KM, clipRing, densify, shoreRuns, simplifyCellRing, useDetail} from './geo/detail';
import {
  Camera,
  LonLat,
  Projection,
  ProjectionName,
  Rect,
  VIEW_PRESETS,
  WORLD,
  XY,
  bboxToPlane,
  cameraTransform,
  circularMeanLon,
  decodeRing,
  fitCamera,
  gcDistance,
  greatCircle,
  interpolateCamera,
  invert,
  makeProjection,
  Piece,
  pieces,
  projectPath,
  simplify,
  visiblePath,
  rotLon,
  svgPath,
  unwrap,
} from './geo/projection';
import {revealFrames, useSync, useTransparent} from './sync';
import {luma, useTheme} from './theme';
import {FramePinned} from '../beats/Camera';
import {fitSize} from './stage/parts';

/** The map is drawn on the cut frame at this opacity and settles to full: a map faded up from 0 left the cut an
 *  empty sheet (salad_back u015). 0.8 (was 0.45): the land is the map's main content, and at 0.45 the cut frame still
 *  read as a blank cut (12% of the settled ink on the flat map). */
export const MAP_CUT_FLOOR = 0.8;

// ---------------------------------------------------------------- props

export type GeoView = string | {bbox?: [number, number, number, number]; center?: [number, number]; zoom?: number};
export type GeoHub = {
  code?: string;
  id?: string;
  lat?: number;
  lon?: number;
  label?: string;
  size?: number;
  label_side?: 'left' | 'right' | 'top' | 'bottom';
};
export type GeoRoute = {
  from: string | number;
  to: string | number;
  tone?: string;
  dashed?: boolean;
  delay_s?: number;
  weight?: number;
};
export type RegionTint = string | {code: string; tone?: string};
export type GeoRouteMapProps = {
  title?: string;
  subtitle?: string;
  kicker?: string;
  projection?: ProjectionName;
  view?: GeoView;
  view_to?: GeoView;
  center_lon?: number;
  hubs?: GeoHub[];
  routes?: GeoRoute[];
  draw_seconds?: number;
  move_start_s?: number;
  move_seconds?: number;
  arc_height?: number;
  label_mode?: 'hubs' | 'all' | 'codes' | 'none';
  highlight_regions?: RegionTint[];
  region_label?: string;
  source?: string;
};

/** Douglas-Peucker tolerances (degrees) of the 1:50m level-of-detail ladder; 0 = as bundled (0.02). The coarse rungs
 * stand in for 1:110m on continental and world frames. Frames under DETAIL_KM draw the 1:10m tiles instead. */
const LOD_TOL = [0, 0.05, 0.12, 0.3];
/** The most a simplified line may stray, in screen px: a frame draws the coarsest rung (or, at 1:10m, the
 * Douglas-Peucker tolerance) that keeps it. */
export const MAP_TOL_PX = 0.5;

/** Natural Earth and OurAirports are both public domain: the credit is courtesy, not a licence term. */
/** The map-data credit on the frame (1080p): left and bottom inside the 5% title-safe area, under the caption pill
 *  (whose bottom is ~960). Exported for the test. */
export const MAP_CREDIT = {left: 96, bottom: 56, size: 22, maxRight: 1500};
export const DEFAULT_MAP_SOURCE = 'Map: Natural Earth · Airports: OurAirports';
/** The credit line: Natural Earth (public domain) for the land, OurAirports only when an airport from its table is
 *  drawn (was the full 'Map data: Natural Earth (public domain) · Airports: OurAirports' on every map, ~1000px of
 *  22px caps, on a map with no airport, salad_back u015). Exported for the test. */
export const mapCredit = (usedAirports: boolean): string => (usedAirports ? DEFAULT_MAP_SOURCE : 'Map: Natural Earth');

// ---------------------------------------------------------------- small helpers

const hexRgb = (c: string): [number, number, number] | null => {
  const m = /^#([0-9a-f]{6})$/i.exec(c.trim());
  if (!m) return null;
  return [0, 2, 4].map((i) => parseInt(m[1].slice(i, i + 2), 16)) as [number, number, number];
};
/** Mix two #RRGGBB colours (t = share of b). */
const mix = (a: string, b: string, t: number): string => {
  const A = hexRgb(a), B = hexRgb(b);
  if (!A || !B) return a;
  const c = A.map((v, i) => Math.round(v + (B[i] - v) * t));
  return `#${c.map((v) => v.toString(16).padStart(2, '0')).join('')}`;
};

// Deterministic text metrics. Measuring with a canvas would depend on whether the web fonts had
// finished loading in that browser tab, and parallel render tabs could then lay a label out
// differently: a visible jump at chunk boundaries. Archivo Narrow 600 advance widths (per mille
// of the em, from the vendored font); other faces use typical averages.
const NARROW: Record<string, number> = {A:577,B:577,C:592,D:592,E:547,F:501,G:638,H:592,I:228,J:440,K:577,L:486,M:683,N:592,O:638,P:547,Q:638,R:592,S:547,T:501,U:592,V:547,W:774,X:547,Y:547,Z:501,' ':228,'.':228,'-':273,"'":182,'&':577,',':228,'/':228,'(':273,')':273};
const measure = (text: string, font: string, size: number, tracking = 0): number => {
  const mono = /mono/i.test(font);
  const narrow = /narrow|condensed/i.test(font);
  let em = 0;
  for (const ch of text) {
    if (mono) em += 0.6;
    else if (narrow) em += (NARROW[ch] ?? (/[0-9]/.test(ch) ? 456 : ch === ch.toUpperCase() ? 580 : 430)) / 1000;
    else em += /[A-Z]/.test(ch) ? 0.7 : /[0-9]/.test(ch) ? 0.6 : ch === ' ' ? 0.24 : 0.56;
  }
  return em * size + tracking * size * Math.max(0, text.length - 1);
};

const camEase = Easing.bezier(0.5, 0, 0.2, 1);
const drawEase = Easing.bezier(0.45, 0, 0.25, 1);

type Node = {
  key: string;
  code?: string;
  ll: LonLat;
  name: string; // primary label text
  isHub: boolean;
  size: number;
  side?: GeoHub['label_side'];
  order: number;
};

type Box = {x0: number; y0: number; x1: number; y1: number};
const overlap = (a: Box, b: Box) => a.x0 < b.x1 && b.x0 < a.x1 && a.y0 < b.y1 && b.y0 < a.y1;

type Placement = {side: 'right' | 'left' | 'top' | 'bottom' | 'tr' | 'br' | 'tl' | 'bl'; dx: number; dy: number; anchor: 'start' | 'end' | 'middle'; compact: boolean} | null;

// ---------------------------------------------------------------- framing the places

/** The closest the map frames: about 5 degrees of arc (~550 km) across, where the 1:10m coast is still finer than a
 * pixel needs and a place keeps its region around it. A locator never frames wider than its places need (a plan's `view` zoom 7 put New York as
 * one dot in the whole Northeast, salad_back u015/u057); places closer than the base map can part go in a lens. */
export const MAP_MIN_SPAN_DEG = 5;
/** A lone place with no route (a locator) frames at least this wide: at 5 degrees an inland city sat alone on an even
 *  land fill ("Dallas", ep02 u044: no coast, no border in frame, an empty map). At 9 degrees the state lines around
 *  it, drawn stronger in the detail view (ADMIN1_DETAIL), say where it is. */
export const LONE_MIN_SPAN_DEG = 9;
export const ADMIN1_DETAIL = {alpha: 0.38, width: 1.4};
/** Marked places closer than this on the map (px at 1080) are drawn again, apart, in a lens. */
export const LENS_SEP = 110;

/** Groups of screen points closer than `sep` to another of the group (single-link); only groups of 2+. */
export const lensClusters = (pts: XY[], sep: number): number[][] => {
  const parent = pts.map((_, i) => i);
  const root = (i: number): number => (parent[i] === i ? i : (parent[i] = root(parent[i])));
  for (let i = 0; i < pts.length; i++)
    for (let j = i + 1; j < pts.length; j++)
      if (Math.hypot(pts[i][0] - pts[j][0], pts[i][1] - pts[j][1]) < sep) parent[root(i)] = root(j);
  const g = new Map<number, number[]>();
  pts.forEach((_, i) => g.set(root(i), [...(g.get(root(i)) ?? []), i]));
  return [...g.values()].filter((x) => x.length >= 2).sort((a, b) => b.length - a.length);
};

/** A round scale-bar length (km) near `km`. */
export const niceKm = (km: number): number => {
  const p = Math.pow(10, Math.floor(Math.log10(Math.max(1e-3, km))));
  const m = km / p;
  return (m >= 5 ? 5 : m >= 2 ? 2 : 1) * p;
};

/** Places laid in a lens panel (px): an equirectangular local plot (cos-lat corrected), fitted with padding, and the
 * km one panel px stands for. */
export const lensLayout = (
  lls: LonLat[],
  panel: Box,
  pad = 0.22,
): {pts: XY[]; kmPerPx: number; at: (ll: LonLat) => XY; box: Box4; pxPerDeg: number} => {
  const lat0 = lls.reduce((s, l) => s + l[1], 0) / lls.length;
  const c = Math.cos((lat0 * Math.PI) / 180);
  const xy = lls.map(([lon, lat]) => [lon * c, -lat] as XY);
  const xs = xy.map((p) => p[0]), ys = xy.map((p) => p[1]);
  const w = panel.x1 - panel.x0, h = panel.y1 - panel.y0;
  const bw = Math.max(1e-6, Math.max(...xs) - Math.min(...xs)), bh = Math.max(1e-6, Math.max(...ys) - Math.min(...ys));
  const k = Math.min((w * (1 - 2 * pad)) / bw, (h * (1 - 2 * pad)) / bh);
  const cx = (Math.max(...xs) + Math.min(...xs)) / 2, cy = (Math.max(...ys) + Math.min(...ys)) / 2;
  const at = ([lon, lat]: LonLat): XY => [panel.x0 + w / 2 + (lon * c - cx) * k, panel.y0 + h / 2 + (-lat - cy) * k];
  // the panel's lon/lat extent (its coast is cut to this, a little wider so the cut stays outside the clip)
  const box: Box4 = [(cx - (w * 0.55) / k) / c, -cy - (h * 0.55) / k, (cx + (w * 0.55) / k) / c, -cy + (h * 0.55) / k];
  return {pts: lls.map(at), kmPerPx: 111.32 / k, at, box, pxPerDeg: k};
};

// ---------------------------------------------------------------- component

export const GeoRouteMap: React.FC<{props: GeoRouteMapProps; duration: number}> = ({props, duration}) => {
  const tints = Array.isArray(props.highlight_regions) ? props.highlight_regions : [];
  const geo = useGeoData(tints.length > 0);
  if (!geo) return null;
  return <GeoRouteMapInner props={props} duration={duration} geo={geo} />;
};

const GeoRouteMapInner: React.FC<{props: GeoRouteMapProps; duration: number; geo: GeoBundle}> = ({props, duration, geo}) => {
  const theme = useTheme();
  const {palette, type, u, fps, texture, g, width, height, bottom} = theme;
  const frame = useCurrentFrame();
  const sync = useSync();
  const transparent = useTransparent();
  const tints: RegionTint[] = Array.isArray(props.highlight_regions) ? props.highlight_regions : [];

  // ------------------------------------------------ resolve nodes and routes
  const {nodes, routes, usedAirports} = useMemo(() => {
    let usedAirports = false;
    const hubs = (Array.isArray(props.hubs) ? props.hubs : []).slice(0, 40);
    const nodes: Node[] = [];
    const byKey = new Map<string, Node>();
    const add = (n: Node) => {
      nodes.push(n);
      byKey.set(n.key.toUpperCase(), n);
      if (n.code) byKey.set(n.code.toUpperCase(), n);
      return n;
    };
    const airport = (code: string) => geo.airports[code.toUpperCase()];
    hubs.forEach((h, i) => {
      const code = h?.code ? str(h.code).toUpperCase() : undefined;
      const ap = code ? airport(code) : undefined;
      const lat = h?.lat !== undefined ? num(h.lat) : ap?.[0];
      const lon = h?.lon !== undefined ? num(h.lon) : ap?.[1];
      if (lat === undefined || lon === undefined) return;
      if (h?.lat === undefined || h?.lon === undefined || (ap && !h?.label)) usedAirports = true;
      add({
        key: h.id ? str(h.id) : code ?? `#${i}`,
        code,
        ll: [lon, lat],
        name: h.label ? str(h.label) : ap?.[3] || code || '',
        isHub: true,
        size: Math.max(0.5, Math.min(2.5, num(h.size, 1))),
        side: h.label_side,
        order: i,
      });
    });
    const find = (ref: string | number): Node | undefined => {
      if (typeof ref === 'number' || /^\d+$/.test(String(ref))) {
        const n = nodes.filter((x) => x.isHub)[Number(ref)];
        if (n) return n;
      }
      const k = String(ref).trim().toUpperCase();
      const hit = byKey.get(k);
      if (hit) return hit;
      const ap = airport(k);
      if (!ap) return undefined;
      usedAirports = true;
      return add({key: k, code: k, ll: [ap[1], ap[0]], name: ap[3] || k, isHub: false, size: 1, order: nodes.length});
    };
    const routes = (Array.isArray(props.routes) ? props.routes : [])
      .slice(0, 80)
      .map((r, i) => ({r, i, a: find(r?.from), b: find(r?.to)}))
      .filter((x): x is {r: GeoRoute; i: number; a: Node; b: Node} => Boolean(x.a && x.b && x.a !== x.b));
    return {nodes, routes, usedAirports};
  }, [props.hubs, props.routes, geo]);

  // ------------------------------------------------ projection
  const lonsOfNodes = nodes.map((n) => n.ll[0]);
  const viewBox = (v: GeoView | undefined, lon0: number): [number, number, number, number] | null => {
    if (!v) return null;
    if (typeof v === 'string') {
      if (v === 'world') return [lon0 - 180, -56, lon0 + 180, 80]; // the inhabited band: no Antarctica
      return VIEW_PRESETS[v] ?? null;
    }
    if (Array.isArray(v.bbox) && v.bbox.length === 4) return v.bbox.map((x) => num(x)) as [number, number, number, number];
    return null;
  };
  const projKey = JSON.stringify([props.projection, props.view, props.center_lon, lonsOfNodes]);
  const proj: Projection = useMemo(() => {
    const meanLon = circularMeanLon(lonsOfNodes);
    const v0 = viewBox(props.view, meanLon);
    let name = props.projection;
    // span of the network (unwrapped about its mean) decides the auto projection
    const un = unwrap(nodes.map((n) => n.ll), meanLon);
    const lonSpan = un.length ? Math.max(...un.map((p) => p[0])) - Math.min(...un.map((p) => p[0])) : 360;
    const lats = nodes.map((n) => n.ll[1]);
    if (!name) {
      if (props.view === 'world') name = 'equal_earth';
      else if (v0) name = Math.abs(v0[2] - v0[0]) <= 110 && Math.max(Math.abs(v0[1]), Math.abs(v0[3])) < 72 ? 'albers' : 'equal_earth';
      else name = lonSpan <= 90 && Math.max(...lats.map(Math.abs), 0) < 70 ? 'albers' : 'equal_earth';
    }
    // central meridian: as asked, else the centre of a regional view, else the network's centre
    let lon0 = props.center_lon !== undefined ? num(props.center_lon) : v0 && props.view !== 'world' ? (v0[0] + (v0[2] < v0[0] ? v0[2] + 360 : v0[2])) / 2 : meanLon;
    let parallels: [number, number] | undefined;
    if (name === 'albers') {
      const b = v0 ?? (lats.length ? [0, Math.min(...lats), 0, Math.max(...lats)] : [0, 25, 0, 50]);
      if (v0 && props.center_lon === undefined) lon0 = (v0[0] + (v0[2] < v0[0] ? v0[2] + 360 : v0[2])) / 2;
      const s = b[1], n = b[3];
      parallels = [s + (n - s) / 6, n - (n - s) / 6];
      if (Math.abs(parallels[0] + parallels[1]) < 2) parallels = [20, 50]; // equatorial view: keep the cone sane
    }
    return makeProjection({name, lon0, parallels});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projKey]);

  // ------------------------------------------------ static plane geometry
  const base = useMemo(() => {
    const q = geo.world.q;
    const areaDeg = (r: LonLat[]) => {
      let a = 0;
      for (let i = 0; i < r.length; i++) {
        const [x1, y1] = r[i], [x2, y2] = r[(i + 1) % r.length];
        a += x1 * y2 - x2 * y1;
      }
      return Math.abs(a) / 2;
    };
    // Level-of-detail: each layer is kept at several Douglas-Peucker tolerances; a frame draws the
    // coarsest level whose error stays under ~1 px, so a whole-world view strokes a few thousand
    // points instead of the full coast.
    const lodOf = (lls: LonLat[][], close: boolean, minArea = 0): Piece[][] =>
      LOD_TOL.map((tol, i) =>
        pieces(
          lls
            .filter((r) => !close || i === 0 || areaDeg(r) >= Math.max(minArea, tol * tol * 4))
            .flatMap((r) => projectPath(proj, tol ? simplify(r, tol) : r)),
          close,
          3,
        ),
      );
    const rings = (list: number[][], close: boolean) => lodOf(list.map((r) => decodeRing(r, q)), close);
    // Antarctica and the high Arctic carry no routes: unless a view asks for them, the plate is
    // cropped to a band with flat edges (as network maps in atlases are)
    const views = [props.view, props.view_to].map((v) => viewBox(v, proj.lon0)).filter(Boolean) as Array<[number, number, number, number]>;
    const south = Math.min(-56, ...views.map((v) => v[1]));
    const north = Math.max(80, ...views.map((v) => v[3]));
    // the plate's edge only shows on a world-scale view; regional views run the sea off the frame
    const wideView = (v: [number, number, number, number]) => (v[2] < v[0] ? v[2] + 360 : v[2]) - v[0] > 200;
    const un = unwrap(nodes.map((n) => n.ll), proj.lon0).map((p) => p[0]);
    const showEdge = views.length ? views.some(wideView) : un.length > 0 && Math.max(...un) - Math.min(...un) > 150;
    const outline = showEdge ? proj.outline(south, north) : null;
    // graticule density follows how much of the world we show
    const span = (() => {
      const v = viewBox(props.view_to ?? props.view, proj.lon0);
      return v ? Math.abs(v[2] - v[0]) : 360;
    })();
    const step = span <= 70 ? 5 : span <= 160 ? 10 : 20;
    const grat: LonLat[][] = [];
    const latTop = proj.name === 'mercator' ? 80 : 90;
    for (let lon = -180; lon < 180; lon += step) {
      const ln: LonLat[] = [];
      for (let lat = -80; lat <= 80; lat += 2) ln.push([proj.lon0 + lon + 1e-6, lat]);
      grat.push(ln);
    }
    for (let lat = -80; lat <= 80; lat += step) {
      const ln: LonLat[] = [];
      for (let lon = -180; lon <= 180; lon += 2) ln.push([proj.lon0 + Math.max(-179.999, Math.min(179.999, lon)), lat]);
      grat.push(ln);
    }
    void latTop;
    // water lining only around land big enough to carry it (tiny islands would become bullseyes),
    // following a smoothed coast: cheaper to stroke wide, and closer to an engraver's hand
    const major = geo.world.land.map((r) => decodeRing(r, q)).filter((r) => areaDeg(r) >= 4);
    return {
      landMajor: LOD_TOL.map((tol) => pieces(major.flatMap((r) => projectPath(proj, simplify(r, Math.max(0.12, tol * 2)))), true)),
      land: rings(geo.world.land, true),
      lakes: rings(geo.world.lakes, true),
      borders: rings(geo.world.borders, false),
      admin1: rings(geo.world.admin1, false),
      graticule: [pieces(grat.map((ln) => ln.map((p) => proj.raw(rotLon(p[0], proj.lon0), p[1]))), false)],
      outline: outline ? svgPath([outline], true) : null,
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [geo, proj, JSON.stringify([props.view, props.view_to])]);

  const tintPaths = useMemo(() => {
    if (!geo.regions || !tints.length) return [];
    const q = geo.regions.q;
    return tints
      .map((t) => {
        const code = (typeof t === 'string' ? t : str(t?.code)).toUpperCase();
        const tone = typeof t === 'string' ? undefined : t?.tone;
        const list = code.includes('-') ? geo.regions!.states : geo.regions!.countries;
        const reg = list.find((r) => r.c.some((c) => c.toUpperCase() === code));
        if (!reg) return null;
        return {code, tone, d: pieces(reg.r.flatMap((r) => projectPath(proj, decodeRing(r, q))), true)};
      })
      .filter((x): x is {code: string; tone: string | undefined; d: Piece[]} => Boolean(x));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [geo, proj, JSON.stringify(tints)]);

  // ------------------------------------------------ layout rect
  const hasHeader = Boolean(props.title || props.subtitle || props.kicker);
  const headerBottom = useMemo(() => {
    if (!hasHeader) return 0;
    let y = 96;
    if (props.kicker) y += 48;
    if (props.title) {
      const w = measure(props.title, `${type.heading_weight ?? 400} 76px ${type.heading}`, 76);
      y += 80 * Math.max(1, Math.ceil(w / 1300));
    }
    if (props.subtitle) y += 54;
    return y;
  }, [hasHeader, props.kicker, props.title, props.subtitle, type.heading, type.heading_weight]);
  const W = width / u, H = height / u; // 1080-reference frame size
  const floor = bottom - 56; // above the source line
  // The framed view sits under the header; a whole-world view may run up behind it (the Arctic
  // carries nothing), with the header's paper scrim keeping the title legible.
  const top = hasHeader ? headerBottom + 8 : 70;
  const rect: Rect = {x: 100 * u, y: top * u, w: (W - 200) * u, h: (floor - top) * u};

  // ------------------------------------------------ arcs in plane coords
  const arcs = useMemo(() => {
    const autoLift = proj.name === 'albers' || proj.name === 'mercator' ? 0.12 : 0.07;
    const lift = props.arc_height !== undefined ? Math.max(0, Math.min(0.6, num(props.arc_height))) : autoLift;
    return routes.map(({a, b}) => {
      const ang = gcDistance(a.ll, b.ll);
      const n = Math.max(24, Math.min(120, Math.round(ang * 90)));
      const ll = unwrap(greatCircle(a.ll, b.ll, n), proj.lon0);
      let pts: XY[] = ll.map(([l, p]) => proj.raw(l, p));
      const [x0, y0] = pts[0], [x1, y1] = pts[pts.length - 1];
      const L = Math.hypot(x1 - x0, y1 - y0) || 1;
      let nx = -(y1 - y0) / L, ny = (x1 - x0) / L;
      if (ny > 0 || (Math.abs(ny) < 1e-6 && nx > 0)) {
        nx = -nx;
        ny = -ny;
      }
      if (lift > 0) {
        pts = pts.map(([x, y], i) => {
          const t = i / (pts.length - 1);
          const h = lift * L * Math.sin(Math.PI * t);
          return [x + nx * h, y + ny * h];
        });
      }
      let len = 0;
      for (let i = 1; i < pts.length; i++) len += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
      return {pts, len};
    });
  }, [routes, proj, props.arc_height]);

  // node plane positions (seam-safe: nodes are placed on the unwrapped side nearest their routes)
  const nodePlane = useMemo(() => {
    const m = new Map<Node, XY>();
    routes.forEach(({a, b}, k) => {
      const pts = arcs[k].pts;
      if (!m.has(a)) m.set(a, pts[0]);
      if (!m.has(b)) m.set(b, pts[pts.length - 1]);
    });
    for (const n of nodes) if (!m.has(n)) m.set(n, proj.project(n.ll));
    return m;
  }, [routes, arcs, nodes, proj]);

  // ------------------------------------------------ cameras
  const camFor = (v: GeoView | undefined): Camera | null => {
    if (!v) return null;
    if (typeof v === 'object' && !Array.isArray(v) && Array.isArray(v.center) && v.center.length === 2) {
      const [cx, cy] = proj.project([num(v.center[0]), num(v.center[1])]);
      const worldW = 2 * proj.raw(180, 0)[0];
      return {cx, cy, s: worldW / Math.max(0.5, num(v.zoom, 1))};
    }
    const bb = viewBox(v, proj.lon0);
    return bb ? fitCamera(bboxToPlane(proj, bb), rect) : null;
  };
  const autoCam = (): Camera => {
    const pts: XY[] = [];
    for (const a of arcs) pts.push(...a.pts);
    for (const n of nodes) pts.push(nodePlane.get(n)!);
    if (!pts.length) return fitCamera(bboxToPlane(proj, VIEW_PRESETS.conus), rect);
    const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
    const b = {x0: Math.min(...xs), x1: Math.max(...xs), y0: Math.min(...ys), y1: Math.max(...ys)};
    const pad = Math.max(b.x1 - b.x0, b.y1 - b.y0) * 0.08 + WORLD * 0.02;
    return fitCamera({x0: b.x0 - pad, x1: b.x1 + pad, y0: b.y0 - pad, y1: b.y1 + pad}, rect);
  };
  // a centre-and-zoom view (the planner's locator) never frames far wider than its places need; nor does the auto
  // camera frame closer than the base map holds
  // the projection's local scale at the places: plane units per degree of arc (latitude) and km per plane unit
  const mid: LonLat = nodes.length
    ? [circularMeanLon(nodes.map((n) => n.ll[0])), nodes.reduce((a, n) => a + n.ll[1], 0) / nodes.length]
    : [-96, 39];
  const local = (() => {
    const lat = Math.max(-80, Math.min(80, mid[1]));
    const [x0, y0] = proj.project([mid[0], lat - 0.5]);
    const [x1, y1] = proj.project([mid[0], lat + 0.5]);
    const perDeg = Math.max(1e-9, Math.hypot(x1 - x0, y1 - y0));
    return {perDeg, kmPerPlane: 111.2 / perDeg};
  })();
  // the auto camera: the places (and their arcs) with padding, never closer than the base map holds
  const fitted = (() => {
    if (!nodes.length) return autoCam();
    const pts: XY[] = [];
    for (const a of arcs) pts.push(...a.pts);
    for (const n of nodes) pts.push(nodePlane.get(n)!);
    const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
    const need = Math.max(Math.max(...xs) - Math.min(...xs), ((Math.max(...ys) - Math.min(...ys)) * rect.w) / rect.h);
    return {cx: (Math.max(...xs) + Math.min(...xs)) / 2, cy: (Math.max(...ys) + Math.min(...ys)) / 2,
      s: Math.max(need * 1.2 + WORLD * 0.02, (nodes.length === 1 && !arcs.length ? LONE_MIN_SPAN_DEG : MAP_MIN_SPAN_DEG) * local.perDeg)};
  })();
  const isZoomView = (v: GeoView | undefined) => typeof v === 'object' && v !== null && !Array.isArray(v) && Array.isArray(v.center);
  const viewA = camFor(props.view);
  const camA = viewA && nodes.length && isZoomView(props.view) && viewA.s > 2 * fitted.s ? fitted : viewA ?? fitted;
  const camB = camFor(props.view_to);
  const total = Math.max(1, duration);
  const moveLen = camB ? Math.max(8, Math.round(num(props.move_seconds, Math.min(3, (total / fps) * 0.4)) * fps)) : 0;
  const syncMove = sync.targetFrame('land', 'camera');
  const moveStart = camB
    ? syncMove ?? (props.move_start_s !== undefined ? Math.round(num(props.move_start_s) * fps) : Math.round(Math.max(12, total * 0.32)))
    : 0;
  const camPath = useMemo(() => (camB ? interpolateCamera(camA, camB, 1.1) : null), [JSON.stringify([camA, camB])]); // eslint-disable-line react-hooks/exhaustive-deps
  const moveT = camB ? interpolate(frame, [moveStart, moveStart + moveLen], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: camEase}) : 0;
  let cam: Camera = camPath ? camPath(moveT) : camA;
  if (!camB) cam = {...cam, s: cam.s * interpolate(frame, [0, total], [1, 0.965])}; // slow settle-in
  const T = cameraTransform(cam, rect);

  // ------------------------------------------------ timing
  const intro = 10;
  const hubNodes = nodes.filter((n) => n.isHub);
  const hubPop = new Map<Node, number>();
  hubNodes.forEach((n, i) => hubPop.set(n, intro + i * 3));
  const firstRoute = intro + Math.min(12, hubNodes.length * 3) + 6;
  const maxLen = Math.max(1e-6, ...arcs.map((a) => a.len));
  const drawWindow = Math.max(
    12,
    props.draw_seconds !== undefined ? num(props.draw_seconds) * fps : Math.min(total * 0.62, Math.max(1.6 * fps, routes.length * 0.18 * fps)),
  );
  const baseEach = Math.max(0.55 * fps, Math.min(1.5 * fps, drawWindow * 0.4));
  const eachOf = arcs.map((a) => Math.round(baseEach * (0.6 + 0.4 * Math.sqrt(a.len / maxLen))));
  const inView = (p: XY, c: Camera) => {
    const t = cameraTransform(c, rect);
    const [x, y] = t.apply(p);
    return x >= rect.x - 4 && x <= rect.x + rect.w + 4 && y >= rect.y - 4 && y <= rect.y + rect.h + 4;
  };
  const schedule = (() => {
    const auto: number[] = new Array(routes.length).fill(0);
    const groupA: number[] = [], groupB: number[] = [];
    routes.forEach(({a, b}, k) => {
      if (camB && !(inView(nodePlane.get(a)!, camA) && inView(nodePlane.get(b)!, camA))) groupB.push(k);
      else groupA.push(k);
    });
    const lay = (ids: number[], start: number, win: number) => {
      if (!ids.length) return;
      const longest = Math.max(...ids.map((k) => eachOf[k]));
      const step = ids.length > 1 ? Math.max(0, win - longest) / (ids.length - 1) : 0;
      ids.forEach((k, j) => (auto[k] = start + step * j));
    };
    if (camB && groupB.length) {
      const endA = Math.max(firstRoute + 12, moveStart);
      lay(groupA, firstRoute, Math.min(drawWindow, endA - firstRoute));
      const startB = moveStart + moveLen * 0.45;
      lay(groupB, startB, Math.max(eachOf[0] ?? 12, Math.min(total * 0.9, startB + drawWindow) - startB));
    } else lay(groupA, firstRoute, drawWindow);
    const given = routes.map(({r}) => (r.delay_s !== undefined ? Math.round(num(r.delay_s) * fps) : undefined));
    const merged = auto.map((v, k) => given[k] ?? v);
    return revealFrames(merged, routes.map((_, k) => sync.targetFrame('reveal', k)));
  })();

  // when each node appears: hubs pop in the intro; others when the first route touching them starts/arrives
  const appear = new Map<Node, number>();
  for (const n of hubNodes) appear.set(n, hubPop.get(n)!);
  routes.forEach(({a, b}, k) => {
    const s = schedule[k];
    if (!appear.has(a) || appear.get(a)! > s) appear.set(a, Math.min(appear.get(a) ?? Infinity, s));
    const arrive = s + eachOf[k] * 0.92;
    if (!b.isHub) appear.set(b, Math.min(appear.get(b) ?? Infinity, arrive));
  });

  // ------------------------------------------------ colours and weights
  const light = luma(palette.background) > 0.5;
  const ink = palette.text;
  const ground = palette.background;
  const landFill = light ? mix(ground, '#FFFFFF', 0.42) : mix(ground, '#FFFFFF', 0.07);
  const ocean = light ? mix(ground, ink, 0.07) : mix(ground, '#000000', 0.25);
  const halo = light ? landFill : ground;
  const L = Math.max(0.6, g.line); // brand line multiplier
  const coastW = 1.15 * u * L;
  const routeW = 2.6 * u * L;

  // the map is on the cut frame (was faded up from 0: the cut showed an empty sheet, salad_back u015)
  const mapIn = interpolate(frame, [0, 14], [MAP_CUT_FLOOR, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const tintAt = sync.frameOf('highlight') ?? 8;
  const tintIn = interpolate(frame, [tintAt, tintAt + 16], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: drawEase});

  // water lining: concentric strokes outside the coast, spacing in screen pixels
  const zoomNorm = (2 * proj.raw(180, 0)[0]) / cam.s; // ~1 at whole world
  const waterLines = transparent ? 0 : zoomNorm > 2.2 ? 3 : 2;
  const waterGap = (zoomNorm > 2.2 ? 6 : 4.2) * u;

  // ------------------------------------------------ labels
  const labelFont = type.label ?? type.body;
  // the credit fits on one line inside the safe area, left of the channel bug (x <= MAP_CREDIT.maxRight)
  const credit = str(props.source ?? mapCredit(usedAirports));
  const creditSize = Math.min(MAP_CREDIT.size, fitSize(credit.toUpperCase(), labelFont, MAP_CREDIT.maxRight - MAP_CREDIT.left - 0.06 * MAP_CREDIT.size * credit.length, MAP_CREDIT.size, 400, 16));
  const creditIn = interpolate(frame, [30, 42], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const monoFont = "'DM Mono', ui-monospace, monospace";
  const mode = props.label_mode ?? 'hubs';
  const hubSize = 25 * u, codeSize = 16 * u, minorSize = 17 * u, altSize = 20 * u;
  // `alt`: the compact code-only form a hub label falls back to when its full name cannot fit
  type LabelSpec = {node: Node; main: string; code?: string; w: number; h: number; size: number; hub: boolean; alt?: {w: number; h: number}};
  const specs: LabelSpec[] = useMemo(() => {
    if (mode === 'none') return [];
    const out: LabelSpec[] = [];
    for (const n of nodes) {
      if (!n.isHub && mode === 'hubs') continue;
      if (n.isHub && mode !== 'codes') {
        const main = n.name.toUpperCase();
        const code = n.code && n.code !== main ? n.code : undefined;
        const w = measure(main, `600 ${hubSize}px ${labelFont}`, hubSize, 0.06) + (code ? 8 * u + measure(code, `500 ${codeSize}px ${monoFont}`, codeSize) : 0);
        const alt = n.code ? {w: measure(n.code, `500 ${altSize}px ${monoFont}`, altSize), h: altSize * 0.9} : undefined;
        out.push({node: n, main, code, w, h: hubSize * 0.95, size: hubSize, hub: true, alt});
      } else {
        const main = n.code ?? n.name.toUpperCase();
        out.push({node: n, main, w: measure(main, `500 ${minorSize}px ${monoFont}`, minorSize), h: minorSize * 0.9, size: minorSize, hub: n.isHub});
      }
    }
    return out;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nodes, mode, u, labelFont]);

  const markerR = (n: Node) => (n.isHub ? 8.5 * n.size : 4.2) * u;

  const place = (c: Camera, allCompact = false): Map<Node, Placement> => {
    const t = cameraTransform(c, rect);
    const scr = new Map<Node, XY>();
    for (const n of nodes) scr.set(n, t.apply(nodePlane.get(n)!));
    const safe: Box = {x0: 40 * u, y0: 40 * u, x1: width - 40 * u, y1: (bottom - 52) * u};
    const blocked: Box[] = [];
    const markers: Array<{box: Box; hub: boolean}> = [];
    if (hasHeader) blocked.push({x0: 120 * u, y0: 80 * u, x1: 1460 * u, y1: (headerBottom + 6) * u});
    if (props.region_label) blocked.push({x0: width - 700 * u, y0: 90 * u, x1: width, y1: 140 * u});
    for (const n of nodes) {
      const [x, y] = scr.get(n)!;
      const r = markerR(n) + 2 * u;
      markers.push({box: {x0: x - r, y0: y - r, x1: x + r, y1: y + r}, hub: n.isHub});
    }
    const arcPts: XY[] = [];
    for (const a of arcs) for (let i = 2; i < a.pts.length - 2; i += 2) arcPts.push(t.apply(a.pts[i]));
    const out = new Map<Node, Placement>();
    const ordered = [...specs].sort((p, q) => Number(q.hub) - Number(p.hub) || q.node.size - p.node.size || p.node.order - q.node.order);
    for (const s of ordered) {
      const [x, y] = scr.get(s.node)!;
      const off = markerR(s.node) + 7 * u;
      const tryPlace = (w: number, h: number) => {
        const cands: Array<{side: NonNullable<Placement>['side']; dx: number; dy: number; anchor: 'start' | 'end' | 'middle'; pref: number}> = [
          {side: 'right', dx: off, dy: 0, anchor: 'start', pref: 0},
          {side: 'left', dx: -off, dy: 0, anchor: 'end', pref: 0.4},
          {side: 'top', dx: 0, dy: -off - h / 2, anchor: 'middle', pref: 0.7},
          {side: 'bottom', dx: 0, dy: off + h / 2, anchor: 'middle', pref: 0.8},
          {side: 'tr', dx: off * 0.8, dy: -off * 0.8 - h * 0.3, anchor: 'start', pref: 1},
          {side: 'br', dx: off * 0.8, dy: off * 0.8 + h * 0.3, anchor: 'start', pref: 1.1},
          {side: 'tl', dx: -off * 0.8, dy: -off * 0.8 - h * 0.3, anchor: 'end', pref: 1.2},
          {side: 'bl', dx: -off * 0.8, dy: off * 0.8 + h * 0.3, anchor: 'end', pref: 1.3},
        ];
        if (s.node.side) {
          const forced = cands.find((cnd) => cnd.side === s.node.side);
          if (forced) forced.pref = -10;
        }
        let best: (typeof cands)[number] | null = null;
        let bestScore = Infinity;
        let bestBox: Box | null = null;
        for (const cnd of cands) {
          const cx = x + cnd.dx, cy = y + cnd.dy;
          const x0 = cnd.anchor === 'start' ? cx : cnd.anchor === 'end' ? cx - w : cx - w / 2;
          const box: Box = {x0: x0 - 4 * u, x1: x0 + w + 4 * u, y0: cy - h / 2 - 3 * u, y1: cy + h / 2 + 3 * u};
          let score = cnd.pref;
          if (box.x0 < safe.x0 || box.x1 > safe.x1 || box.y0 < safe.y0 || box.y1 > safe.y1) score += 1000;
          for (const b of blocked) if (overlap(box, b)) score += 100;
          // a hub's name may cover a small destination dot (it stays visible through the halo), never a hub
          for (const m of markers) if (overlap(box, m.box)) score += m.hub || !s.hub ? 100 : 6;
          let crossings = 0;
          for (const p of arcPts) if (p[0] > box.x0 && p[0] < box.x1 && p[1] > box.y0 && p[1] < box.y1) crossings++;
          score += crossings * 0.6;
          if (score < bestScore) {
            bestScore = score;
            best = cnd;
            bestBox = box;
          }
        }
        return {best, bestScore, bestBox};
      };
      let compact = false;
      let r = allCompact && s.alt ? {best: null, bestScore: Infinity, bestBox: null} : tryPlace(s.w, s.h);
      if (r.bestScore >= 100 && s.alt) {
        // the full name collides: fall back to the bare code
        const r2 = tryPlace(s.alt.w, s.alt.h);
        if (r2.bestScore < r.bestScore) {
          r = r2;
          compact = true;
        }
      }
      // a label that can only collide (or leave the frame) is dropped; its marker stays
      if (!r.best || !r.bestBox || r.bestScore >= 100) {
        out.set(s.node, null);
        continue;
      }
      blocked.push(r.bestBox);
      out.set(s.node, {side: r.best.side, dx: r.best.dx, dy: r.best.dy, anchor: r.best.anchor, compact});
    }
    return out;
  };
  const placeKey = JSON.stringify([camA, camB, specs.map((s) => [s.main, s.w]), headerBottom]);
  // hub labels are all full names or all codes within one view (a mix reads as an error)
  const placeConsistent = (c: Camera) => {
    const first = place(c);
    return [...first.values()].some((pl) => pl?.compact) ? place(c, true) : first;
  };
  const placements = useMemo(() => ({a: placeConsistent(camA), b: camB ? placeConsistent(camB) : null}), [placeKey]); // eslint-disable-line react-hooks/exhaustive-deps

  // ------------------------------------------------ the lens: places the base map cannot part, drawn again apart
  const lens = useMemo(() => {
    const tA = cameraTransform(camA, rect);
    const scr = nodes.map((n) => tA.apply(nodePlane.get(n)!));
    const groups = lensClusters(scr, LENS_SEP * u);
    if (!groups.length) return null;
    const g = groups[0].map((i) => nodes[i]);
    const cx = groups[0].reduce((a, i) => a + scr[i][0], 0) / g.length;
    const cy = groups[0].reduce((a, i) => a + scr[i][1], 0) / g.length;
    const PW = 540 * u, PH = 340 * u;
    const x0 = cx < width / 2 ? rect.x + rect.w - PW : rect.x;
    const y0 = cy < rect.y + rect.h / 2 ? rect.y + rect.h - PH : rect.y + 10 * u;
    const panel: Box = {x0, y0, x1: x0 + PW, y1: y0 + PH};
    const lay = lensLayout(g.map((n) => n.ll), panel, 0.26);
    const xs = groups[0].map((i) => scr[i][0]), ys = groups[0].map((i) => scr[i][1]);
    const m = 18 * u;
    const src: Box = {x0: Math.min(...xs) - m, y0: Math.min(...ys) - m, x1: Math.max(...xs) + m, y1: Math.max(...ys) + m};
    const km = niceKm(lay.kmPerPx * PW * 0.22);
    return {nodes: g, pts: lay.pts, panel, src, km, barPx: km / lay.kmPerPx, cx: (panel.x0 + panel.x1) / 2, cy: (panel.y0 + panel.y1) / 2, at: lay.at, box: lay.box, pxPerDeg: lay.pxPerDeg};
  }, [placeKey]); // eslint-disable-line react-hooks/exhaustive-deps
  const lensIn = interpolate(frame, [intro + 8, intro + 22], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: drawEase});
  // the frame's span (km) for the geometry probe's map-scale check
  const spanKm = Math.round(camA.s * local.kmPerPlane);

  // ------------------------------------------------ 1:10m: a close frame's coast, and the lens's harbour
  // A frame under DETAIL_KM across (a held view: a camera move keeps the 1:50m ladder) draws Natural Earth 1:10m,
  // Douglas-Peucker simplified to MAP_TOL_PX at its own scale; 1:50m at 0.02 deg strays 2+ px there.
  const useTen = !camB && spanKm < DETAIL_KM && nodes.length > 0;
  const frameBox: Box4 | null = useMemo(() => {
    if (!useTen) return null;
    const [lon, lat] = invert(proj, [camA.cx, camA.cy], mid);
    const half = (spanKm / 2) * 1.3; // the settle-in and the water-lining margin
    const dLat = half / 111.2, dLon = half / (111.2 * Math.max(0.15, Math.cos((lat * Math.PI) / 180)));
    return [lon - dLon, lat - dLat * 0.8, lon + dLon, lat + dLat * 0.8];
  }, [useTen, proj, camA.cx, camA.cy, spanKm]); // eslint-disable-line react-hooks/exhaustive-deps
  const detail = useDetail([...(frameBox ? [frameBox] : []), ...(lens ? [lens.box] : [])]);
  const pxPerDegA = cameraTransform(camA, rect).k * local.perDeg;
  const ten = useMemo(() => {
    if (!detail || !frameBox) return null;
    const tol = MAP_TOL_PX / pxPerDegA;
    const hit = (r: LonLat[]) => {
      let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
      for (const [x, y] of r) {
        if (x < x0) x0 = x;
        if (x > x1) x1 = x;
        if (y < y0) y0 = y;
        if (y > y1) y1 = y;
      }
      return x1 >= frameBox[0] && x0 <= frameBox[2] && y1 >= frameBox[1] && y0 <= frameBox[3] ? Math.hypot(x1 - x0, y1 - y0) : -1;
    };
    const lay = (list: LonLat[][], close: boolean, t = tol, minDiag = 0) =>
      pieces(list.filter((r) => hit(r) >= minDiag).flatMap((r) => projectPath(proj, simplify(r, t))), close, 4);
    // fills keep their cell-border vertices (simplified across a cut, neighbouring tiles part along the seam), and
    // their long cut edges follow the projection's curve
    const fill = (list: Array<{ring: LonLat[]; cell: Box4}>) =>
      pieces(list.filter((c) => hit(c.ring) >= 0).flatMap((c) => projectPath(proj, densify(simplifyCellRing(c.ring, c.cell, tol, 1e-4), 0.05))), true, 4);
    return {
      land: fill(detail.land),
      coast: lay(detail.coast, false),
      lakes: fill(detail.lakes),
      shores: lay(detail.shores, false),
      borders: lay(detail.borders, false),
      admin1: lay(detail.admin1, false),
      // the water lining follows the long coast only, smoothed (round every islet it would make bullseyes)
      lining: lay(detail.coast, false, 4 / pxPerDegA, 80 / pxPerDegA),
    };
  }, [detail, frameBox, proj, pxPerDegA]);
  // the lens's own coast, cut to the panel and laid at the panel's scale
  const lensGeo = useMemo(() => {
    if (!lens || !detail) return null;
    const tol = MAP_TOL_PX / lens.pxPerDeg;
    const d = (pts: LonLat[], close: boolean) => {
      const xy = simplify(pts, tol).map(lens.at);
      if (xy.length < 2) return '';
      return `M${xy.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join('L')}${close ? 'Z' : ''}`;
    };
    const cut = (list: Array<{ring: LonLat[]; cell: Box4}>) =>
      list
        .map((c) => ({ring: clipRing(c.ring, lens.box), cell: c.cell}))
        .filter((c) => c.ring.length > 2);
    const land = cut(detail.land), lakes = cut(detail.lakes);
    return {
      land: land.map((c) => d(c.ring, true)).join(''),
      // the coast: the cut rings' edges, less those on a tile's border (the lens box's own edges fall outside the clip)
      coast: land.flatMap((c) => shoreRuns(c.ring, c.cell, 1e-4).map((r) => d(r, false))).join(''),
      lakes: lakes.map((c) => d(c.ring, true)).join(''),
      shores: lakes.flatMap((c) => shoreRuns(c.ring, c.cell, 1e-4).map((r) => d(r, false))).join(''),
    };
  }, [lens, detail]);

  // ------------------------------------------------ render
  // per-frame viewport culling: only rings that touch the frame (plus the water-lining margin)
  const margin = (8 * waterGap + 20 * u) / T.k;
  const vb = {x0: -T.ox / T.k - margin, y0: -T.oy / T.k - margin, x1: (width - T.ox) / T.k + margin, y1: (height - T.oy) / T.k + margin};
  const pxPerDeg = (T.k * WORLD * Math.PI) / 180;
  let lod = 0;
  LOD_TOL.forEach((tol, i) => {
    if (tol * pxPerDeg <= MAP_TOL_PX) lod = i;
  });
  const at = (levels: Piece[][]) => visiblePath(levels[Math.min(lod, levels.length - 1)], vb);
  const land = ten ? visiblePath(ten.land, vb) : at(base.land);
  const coast = ten ? visiblePath(ten.coast, vb) : land;
  const landMajor = ten ? visiblePath(ten.lining, vb) : at(base.landMajor);
  const lakes = ten ? visiblePath(ten.lakes, vb) : at(base.lakes);
  const shores = ten ? visiblePath(ten.shores, vb) : lakes;
  const borders = ten ? visiblePath(ten.borders, vb) : at(base.borders);
  const admin1 = ten ? visiblePath(ten.admin1, vb) : at(base.admin1);
  const graticule = at(base.graticule);
  const mapLayers: MapLayer[] = [
    // sea
    ...(transparent ? [] : [base.outline ? {d: base.outline, fill: ocean} : {d: 'M-1e5,-1e5H1e5V1e5H-1e5Z', fill: ocean}]),
    // graticule: on the sea only, very faint
    {d: graticule, stroke: alpha(ink, light ? 0.1 : 0.12), width: 0.7 * u, clip: true},
    // water lining: engraved-map ripples outside the coast (ink ring, then sea to leave a line)
    ...Array.from({length: waterLines}, (_, j) => waterLines - j).flatMap((ring) => [
      {d: landMajor, stroke: alpha(ink, 0.2 - ring * 0.045), width: 2 * ring * waterGap + 0.8 * u, clip: true},
      {d: landMajor, stroke: ocean, width: 2 * ring * waterGap - 0.8 * u, clip: true},
    ]),
    // 1:10m land comes in 10-degree tiles: a hairline of land colour closes the antialiased seams where tiles meet
    // (the graticule showed through along 40N); the coast stroke covers it at the shore
    {d: land, fill: transparent ? alpha(landFill, 0.9) : landFill, fillRule: 'evenodd' as CanvasFillRule, clip: true,
      ...(ten && !transparent ? {stroke: landFill, width: 1.2 * u} : {})},
    ...tintPaths.map((t) => ({d: visiblePath(t.d, vb), fill: alpha(toneColor(palette, t.tone, palette.accent_2), 0.38 * tintIn), fillRule: 'evenodd' as CanvasFillRule, clip: true})),
    {d: lakes, fill: transparent ? undefined : ocean, clip: true},
    {d: shores, stroke: alpha(ink, 0.55), width: 0.8 * u * L, clip: true},
    {d: admin1, stroke: alpha(ink, ten ? ADMIN1_DETAIL.alpha : 0.2), width: (ten ? ADMIN1_DETAIL.width : 0.8) * u, clip: true},
    {d: borders, stroke: alpha(ink, 0.42), width: 0.95 * u, dash: [5 * u, 3 * u], clip: true},
    {d: coast, stroke: alpha(ink, 0.82), width: coastW, clip: true},
    ...(base.outline ? [{d: base.outline, stroke: alpha(ink, 0.7), width: 1.4 * u}] : []),
  ];

  const drawn = routes.map(({r}, k) => {
    const p = interpolate(frame, [schedule[k], schedule[k] + eachOf[k]], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: drawEase});
    return {r, k, p};
  });

  const pathOf = (pts: XY[]) => {
    let d = '';
    pts.forEach(([x, y], i) => (d += `${i ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`));
    return d;
  };

  return (
    <AbsoluteFill data-map={JSON.stringify({span_km: spanKm, lens: Boolean(lens), coast: ten ? '10m' : '50m', lens_coast: Boolean(lensGeo?.coast)})} style={{backgroundColor: transparent ? undefined : ground, overflow: 'hidden'}}>
      <MapCanvas width={width} height={height} k={T.k} ox={T.ox} oy={T.oy} outline={base.outline} opacity={mapIn} layers={mapLayers} />
      <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} style={{position: 'absolute', inset: 0}} shapeRendering="geometricPrecision">
        {/* routes */}
        {drawn.map(({r, k, p}) => {
          if (p <= 0) return null;
          const scr = arcs[k].pts.map((pt) => T.apply(pt));
          const part = partialPolyline(scr, p);
          const d = pathOf(part);
          const c = toneColor(palette, r.tone, palette.accent);
          // hierarchy: trunk routes (hub to hub) heavier than spokes unless the plan says otherwise
          const trunk = routes[k].a.isHub && routes[k].b.isHub;
          const w = routeW * Math.max(0.4, Math.min(3, num(r.weight, trunk ? 1.2 : 0.85)));
          const dash = r.dashed ? `${9 * u} ${7 * u}` : undefined;
          const head = part[part.length - 1];
          return (
            <g key={k}>
              <path d={d} fill="none" stroke={halo} strokeOpacity={0.85} strokeWidth={w + 3.2 * u} strokeLinecap="round" strokeLinejoin="round" />
              <path d={d} fill="none" stroke={c} strokeWidth={w} strokeLinecap="round" strokeLinejoin="round" strokeDasharray={dash} />
              {p < 1 ? (
                <>
                  <circle cx={head[0]} cy={head[1]} r={w * 1.9 + 1.5 * u} fill={halo} />
                  <circle cx={head[0]} cy={head[1]} r={w * 1.9} fill={c} />
                </>
              ) : null}
            </g>
          );
        })}

        {/* arrival ripples */}
        {drawn.map(({k, r}) => {
          const arrive = schedule[k] + eachOf[k];
          const f = frame - arrive;
          const D = 22;
          if (f < 0 || f > D) return null;
          const q = f / D;
          const [x, y] = T.apply(arcs[k].pts[arcs[k].pts.length - 1]);
          const c = toneColor(palette, r.tone, palette.accent);
          return <circle key={`rip${k}`} cx={x} cy={y} r={(5 + 20 * Easing.out(Easing.cubic)(q)) * u} fill="none" stroke={c} strokeWidth={1.6 * u} strokeOpacity={0.75 * (1 - q)} />;
        })}

        {/* markers: minor first, hubs on top */}
        {[...nodes].sort((a, b) => Number(a.isHub) - Number(b.isHub)).map((n) => {
          const t0 = appear.get(n);
          if (t0 === undefined) return null;
          // the cut floor: every place is marked on the cut frame (dimmed, full size); its route arriving pops it
          const early = frame < t0;
          const pop = early ? 1 : spring({frame: frame - t0, fps, config: {damping: 14, stiffness: 180, mass: 0.6}});
          const [x, y] = T.apply(nodePlane.get(n)!);
          const r = markerR(n) * pop;
          if (n.isHub)
            return (
              <g key={n.key} data-place="map" opacity={early ? CUT_FLOOR : 1}>
                <circle cx={x} cy={y} r={r + 2.6 * u} fill={halo} />
                <circle cx={x} cy={y} r={r} fill={ink} />
                <circle cx={x} cy={y} r={r * 0.42} fill={palette.accent} />
              </g>
            );
          return (
            <g key={n.key} data-place="map" opacity={early ? CUT_FLOOR : 1}>
              <circle cx={x} cy={y} r={r + 1.8 * u} fill={halo} />
              <circle cx={x} cy={y} r={r} fill={landFill} stroke={ink} strokeWidth={1.8 * u} />
            </g>
          );
        })}

        {/* labels */}
        {specs.map((s) => {
          const t0 = appear.get(s.node);
          // a place the lens draws apart is named there (on the map its name would sit on its neighbour)
          if (t0 === undefined || lens?.nodes.includes(s.node)) return null;
          // the cut floor: the place names are on the cut frame, dimmed; each comes up as its place is reached
          const fin = cutFloor(interpolate(frame, [t0 + 3, t0 + 15], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: drawEase}));
          const pa = placements.a.get(s.node) ?? null;
          const pb = placements.b ? placements.b.get(s.node) ?? null : pa;
          const same = pa && pb && pa.side === pb.side && pa.compact === pb.compact;
          const layers: Array<{pl: Placement; o: number}> = same
            ? [{pl: pa, o: 1}]
            : [
                {pl: pa, o: interpolate(moveT, [0, 0.4], [1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'})},
                {pl: pb, o: interpolate(moveT, [0.6, 1], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'})},
              ];
          const [x, y] = T.apply(nodePlane.get(s.node)!);
          return layers.map(({pl, o}, li) => {
            if (!pl || o * fin <= 0.001) return null;
            const slide = (1 - fin) * 6 * u * (pl.anchor === 'end' ? 1 : pl.anchor === 'start' ? -1 : 0);
            const tx = x + pl.dx + slide;
            const ty = y + pl.dy + (pl.compact ? altSize : s.size) * 0.34;
            const common = {
              x: tx,
              y: ty,
              textAnchor: pl.anchor,
              stroke: halo,
              strokeWidth: 5 * u,
              strokeLinejoin: 'round' as const,
              paintOrder: 'stroke',
              opacity: o * fin,
            };
            if (pl.compact)
              return (
                <text key={`${s.node.key}-${li}`} {...common} fontFamily={monoFont} fontWeight={500} fontSize={altSize} fill={ink}>
                  {s.node.code}
                </text>
              );
            return s.hub && s.size === hubSize ? (
              <text key={`${s.node.key}-${li}`} {...common} fontFamily={labelFont} fontWeight={600} fontSize={hubSize} letterSpacing={`${0.06}em`} fill={ink}>
                {s.main}
                {s.code ? (
                  <tspan fontFamily={monoFont} fontWeight={500} fontSize={codeSize} letterSpacing="0.02em" fill={palette.muted} dx={8 * u}>
                    {s.code}
                  </tspan>
                ) : null}
              </text>
            ) : (
              <text key={`${s.node.key}-${li}`} {...common} fontFamily={monoFont} fontWeight={500} fontSize={minorSize} fill={ink} fillOpacity={0.78}>
                {s.main}
              </text>
            );
          });
        })}
        {/* the lens: the cluster's box on the map, leaders, and the places again at their own scale */}
        {lens && lensIn > 0 ? (
          <g opacity={lensIn} data-qc-lens="1">
            <defs>
              <clipPath id="maplens">
                <rect x={lens.panel.x0} y={lens.panel.y0} width={lens.panel.x1 - lens.panel.x0} height={lens.panel.y1 - lens.panel.y0} />
              </clipPath>
            </defs>
            <rect x={lens.src.x0} y={lens.src.y0} width={lens.src.x1 - lens.src.x0} height={lens.src.y1 - lens.src.y0} fill="none" stroke={ink} strokeWidth={1.6 * u} />
            {(() => {
              // leaders from the box's corners nearest the panel to the panel's nearest corners
              const right = lens.panel.x0 > lens.src.x1;
              const below = lens.panel.y0 > lens.src.y1;
              const sx = right ? lens.src.x1 : lens.src.x0, px = right ? lens.panel.x0 : lens.panel.x1;
              const a: XY[] = [[sx, below ? lens.src.y1 : lens.src.y0], [px, below ? lens.panel.y0 : lens.panel.y1]];
              const b: XY[] = [[right ? lens.src.x0 : lens.src.x1, below ? lens.src.y1 : lens.src.y0], [right ? lens.panel.x1 : lens.panel.x0, below ? lens.panel.y0 : lens.panel.y1]];
              return [a, b].map((l, i) => <line key={i} x1={l[0][0]} y1={l[0][1]} x2={l[1][0]} y2={l[1][1]} stroke={alpha(ink, 0.55)} strokeWidth={1.2 * u} />);
            })()}
            <rect x={lens.panel.x0} y={lens.panel.y0} width={lens.panel.x1 - lens.panel.x0} height={lens.panel.y1 - lens.panel.y0}
              fill={lensGeo ? ocean : landFill} stroke={ink} strokeWidth={1.8 * u} />
            <g clipPath="url(#maplens)">
              {lensGeo ? (
                <g data-qc="terrain">
                  <path d={lensGeo.land} fill={landFill} fillRule="evenodd" />
                  <path d={lensGeo.lakes} fill={ocean} />
                  <path d={lensGeo.coast} fill="none" stroke={alpha(ink, 0.82)} strokeWidth={coastW} strokeLinejoin="round" />
                  <path d={lensGeo.shores} fill="none" stroke={alpha(ink, 0.55)} strokeWidth={0.8 * u * L} strokeLinejoin="round" />
                </g>
              ) : null}
              {Array.from({length: 9}).map((_, i) => {
                const x = lens.panel.x0 + ((i + 1) * (lens.panel.x1 - lens.panel.x0)) / 10;
                return <line key={`gx${i}`} x1={x} x2={x} y1={lens.panel.y0} y2={lens.panel.y1} stroke={alpha(ink, 0.07)} strokeWidth={1 * u} />;
              })}
              {routes.map(({a, b}, k) => {
                const ia = lens.nodes.indexOf(a), ib = lens.nodes.indexOf(b);
                if (ia < 0 || ib < 0) return null;
                const p = drawn[k].p;
                if (p <= 0) return null;
                const [x0, y0] = lens.pts[ia], [x1, y1] = lens.pts[ib];
                return <line key={`lr${k}`} x1={x0} y1={y0} x2={x0 + (x1 - x0) * p} y2={y0 + (y1 - y0) * p} stroke={toneColor(palette, routes[k].r.tone, palette.accent)} strokeWidth={routeW * 1.2} strokeLinecap="round" />;
              })}
              {lens.nodes.map((n, i) => {
                const [x, y] = lens.pts[i];
                const above = y <= lens.cy;
                return (
                  <g key={`ln${n.key}`} data-place="lens">
                    <circle cx={x} cy={y} r={10 * u} fill={halo} />
                    <circle cx={x} cy={y} r={7.5 * u} fill={ink} />
                    <circle cx={x} cy={y} r={3.2 * u} fill={palette.accent} />
                    <text x={x} y={above ? y - 20 * u : y + 38 * u} textAnchor="middle" fontFamily={labelFont} fontWeight={600} fontSize={hubSize}
                      letterSpacing="0.06em" fill={ink} stroke={halo} strokeWidth={5 * u} paintOrder="stroke">
                      {n.name.toUpperCase()}
                    </text>
                  </g>
                );
              })}
            </g>
            <line x1={lens.panel.x0 + 22 * u} x2={lens.panel.x0 + 22 * u + lens.barPx} y1={lens.panel.y1 - 22 * u} y2={lens.panel.y1 - 22 * u} stroke={ink} strokeWidth={3 * u} />
            <text x={lens.panel.x0 + 30 * u + lens.barPx} y={lens.panel.y1 - 16 * u} fontFamily={monoFont} fontSize={16 * u} fill={ink}>
              {lens.km >= 1 ? `${lens.km} KM` : `${Math.round(lens.km * 1000)} M`}
            </text>
          </g>
        ) : null}
      </svg>
      {hasHeader ? (
        <AbsoluteFill
          style={{
            background: `linear-gradient(180deg, ${alpha(ground, transparent ? 0.7 : 0.94)} 0%, ${alpha(ground, transparent ? 0.45 : 0.78)} ${((headerBottom - 30) / H) * 100}%, ${alpha(ground, 0)} ${((headerBottom + 40) / H) * 100}%)`,
          }}
        />
      ) : null}
      <ChartHeader kicker={props.kicker} title={props.title} subtitle={props.subtitle} />
      {props.region_label ? (
        <div
          style={{
            position: 'absolute',
            right: 120 * u,
            top: 100 * u,
            fontFamily: labelFont,
            fontSize: 21 * u,
            fontWeight: 600,
            letterSpacing: '0.28em',
            textTransform: 'uppercase',
            color: palette.muted,
            opacity: mapIn,
          }}
        >
          {props.region_label}
        </div>
      ) : null}
      <AbsoluteFill style={{background: `linear-gradient(0deg, ${alpha(ground, transparent ? 0.5 : 0.85)} 0%, ${alpha(ground, 0)} ${(110 / H) * 100}%)`}} />
      {/* the credit is pinned to the frame (out of the beat camera's reach), inside the title-safe area and under the
          caption band. Was: SourceNote at bottom 40 inside the camera, carried onto the sheet's border by the push */}
      <FramePinned>
        <div data-qc="chrome" style={{position: 'absolute', left: MAP_CREDIT.left * u, bottom: MAP_CREDIT.bottom * u, fontFamily: labelFont,
          fontSize: creditSize * u, whiteSpace: 'nowrap', letterSpacing: '0.06em', textTransform: 'uppercase', color: palette.muted, opacity: 0.9 * creditIn}}>
          {credit}
        </div>
      </FramePinned>
      {texture ? null : (
        <>
          <Vignette strength={light ? 0.14 : 0.5} />
          <Grain opacity={light ? 0.05 : 0.07} />
        </>
      )}
    </AbsoluteFill>
  );
};
