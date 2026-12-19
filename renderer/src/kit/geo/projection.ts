// Map projections, great circles and smooth zoom for the route_map graphic.
// Hand-written (no d3 dependency). Plane coordinates are y-DOWN (screen-like); one plane unit
// is roughly one radian at the equator, scaled by WORLD so paths keep sub-pixel precision.

export type LonLat = [number, number];
export type XY = [number, number];

export type ProjectionName = 'equal_earth' | 'natural_earth' | 'albers' | 'mercator';

export type Projection = {
  name: ProjectionName;
  /** Central meridian (degrees). */
  lon0: number;
  /** True when x is linear in longitude for a fixed latitude (pseudo-cylindrical / cylindrical):
   * rings that cross the seam are drawn unwrapped, plus a copy shifted by 360 degrees. */
  wraps: boolean;
  /** Project an already-rotated longitude (degrees, may exceed +-180) and latitude. */
  raw: (lam: number, phi: number) => XY;
  /** Project a geographic point (rotated into [-180, 180)). */
  project: (p: LonLat) => XY;
  /** The map's outer edge between two latitudes (default: the whole sphere), or null when
   * unbounded (conic). A cropped band has flat top and bottom edges, like a printed atlas plate. */
  outline: (south?: number, north?: number) => XY[] | null;
};

export const WORLD = 100; // plane units per radian
const RAD = Math.PI / 180;

/** Longitude relative to lon0, wrapped into [-180, 180). */
export const rotLon = (lon: number, lon0: number): number => {
  let l = lon - lon0;
  l = ((((l + 180) % 360) + 360) % 360) - 180;
  return l;
};

// ---------------------------------------------------------------- raw projections (radians in)

const equalEarthRaw = (lam: number, phi: number): XY => {
  const A1 = 1.340264, A2 = -0.081106, A3 = 0.000893, A4 = 0.003796;
  const M = Math.sqrt(3) / 2;
  const th = Math.asin(M * Math.sin(phi));
  const t2 = th * th, t6 = t2 * t2 * t2;
  const x = (lam * Math.cos(th)) / (M * (A1 + 3 * A2 * t2 + t6 * (7 * A3 + 9 * A4 * t2)));
  const y = th * (A1 + A2 * t2 + t6 * (A3 + A4 * t2));
  return [x, y];
};

const naturalEarthRaw = (lam: number, phi: number): XY => {
  const p2 = phi * phi, p4 = p2 * p2;
  return [
    lam * (0.8707 - 0.131979 * p2 + p4 * (-0.013791 + p4 * (0.003971 * p2 - 0.001529 * p4))),
    phi * (1.007226 + p2 * (0.015085 + p4 * (-0.044475 + 0.028874 * p2 - 0.005916 * p4))),
  ];
};

const mercatorRaw = (lam: number, phi: number): XY => {
  const c = Math.max(-85, Math.min(85, phi / RAD)) * RAD;
  return [lam, Math.log(Math.tan(Math.PI / 4 + c / 2))];
};

const albersRaw = (phi1: number, phi2: number) => {
  const s1 = Math.sin(phi1);
  const n = (s1 + Math.sin(phi2)) / 2;
  const C = Math.cos(phi1) ** 2 + 2 * n * s1;
  const rho0 = Math.sqrt(C) / n; // origin at the equator; the camera re-centres anyway
  return (lam: number, phi: number): XY => {
    const rho = Math.sqrt(Math.max(0, C - 2 * n * Math.sin(phi))) / n;
    const th = lam * n;
    return [rho * Math.sin(th), rho0 - rho * Math.cos(th)];
  };
};

export type ProjectionOptions = {
  name: ProjectionName;
  lon0: number;
  /** Albers standard parallels (degrees). */
  parallels?: [number, number];
};

export const makeProjection = ({name, lon0, parallels}: ProjectionOptions): Projection => {
  let f: (lam: number, phi: number) => XY;
  if (name === 'natural_earth') f = naturalEarthRaw;
  else if (name === 'mercator') f = mercatorRaw;
  else if (name === 'albers') f = albersRaw((parallels?.[0] ?? 29.5) * RAD, (parallels?.[1] ?? 45.5) * RAD);
  else f = equalEarthRaw;
  const raw = (lam: number, phi: number): XY => {
    const [x, y] = f(lam * RAD, phi * RAD);
    return [x * WORLD, -y * WORLD];
  };
  const wraps = name !== 'albers';
  const outline = (south?: number, north?: number): XY[] | null => {
    if (!wraps) return null;
    const lim = name === 'mercator' ? 85 : 90;
    const lo = Math.max(-lim, south ?? -lim), hi = Math.min(lim, north ?? lim);
    const pts: XY[] = [];
    for (let lat = lo; lat < hi; lat += 2) pts.push(raw(180, lat));
    pts.push(raw(180, hi));
    for (let lat = hi; lat > lo; lat -= 2) pts.push(raw(-180, lat));
    pts.push(raw(-180, lo));
    return pts;
  };
  return {name, lon0, wraps, raw, project: ([lon, lat]) => raw(rotLon(lon, lon0), lat), outline};
};

// ---------------------------------------------------------------- rings & lines

/** Decode the delta-encoded int rings of renderer/public/geo/*.json into lon/lat pairs. */
export const decodeRing = (enc: number[], q = 100): LonLat[] => {
  const out: LonLat[] = [];
  let x = 0, y = 0;
  for (let i = 0; i + 1 < enc.length; i += 2) {
    x += enc[i];
    y += enc[i + 1];
    out.push([x / q, y / q]);
  }
  return out;
};

/** Rotated, unwrapped longitudes: each step takes the short way round, so a ring that crosses the
 * seam continues past +-180 instead of jumping across the map. */
export const unwrap = (pts: LonLat[], lon0: number): LonLat[] => {
  const out: LonLat[] = [];
  let prev = 0;
  for (let i = 0; i < pts.length; i++) {
    let l = rotLon(pts[i][0], lon0);
    if (i > 0) {
      while (l - prev > 180) l -= 360;
      while (l - prev < -180) l += 360;
    }
    out.push([l, pts[i][1]]);
    prev = l;
  }
  return out;
};

/** Plane polylines for a lon/lat ring or line, with seam copies for wrapping projections. */
export const projectPath = (proj: Projection, pts: LonLat[]): XY[][] => {
  if (pts.length < 2) return [];
  const u = unwrap(pts, proj.lon0);
  let lo = Infinity, hi = -Infinity;
  for (const p of u) {
    lo = Math.min(lo, p[0]);
    hi = Math.max(hi, p[0]);
  }
  const shifts = [0];
  if (proj.wraps) {
    if (hi > 180) shifts.push(-360);
    if (lo < -180) shifts.push(360);
  } else if (hi - lo > 200) {
    return []; // a conic cannot show a feature that wraps the globe; it is far off-screen anyway
  }
  return shifts.map((s) => u.map(([l, p]) => proj.raw(l + s, p)));
};

/** Douglas-Peucker on lon/lat points (tolerance in degrees); keeps the ends. */
export const simplify = (pts: LonLat[], tol: number): LonLat[] => {
  const n = pts.length;
  if (n < 3) return pts.slice();
  const keep = new Uint8Array(n);
  keep[0] = keep[n - 1] = 1;
  const stack: Array<[number, number]> = [[0, n - 1]];
  while (stack.length) {
    const [i, j] = stack.pop()!;
    const [ax, ay] = pts[i], [bx, by] = pts[j];
    const dx = bx - ax, dy = by - ay, L2 = dx * dx + dy * dy;
    let dmax = -1, idx = -1;
    for (let k = i + 1; k < j; k++) {
      const [px, py] = pts[k];
      let t = L2 > 0 ? ((px - ax) * dx + (py - ay) * dy) / L2 : 0;
      t = Math.max(0, Math.min(1, t));
      const d = Math.hypot(px - (ax + t * dx), py - (ay + t * dy));
      if (d > dmax) {
        dmax = d;
        idx = k;
      }
    }
    if (dmax > tol && idx > 0) {
      keep[idx] = 1;
      stack.push([i, idx], [idx, j]);
    }
  }
  return pts.filter((_, k) => keep[k]);
};

export type Piece = {d: string; x0: number; y0: number; x1: number; y1: number};

/** One SVG path piece per polyline, with its plane bbox (for per-frame viewport culling). `dp`: decimals kept (a
 * close frame needs more: at 2 a plane unit of 0.01 is ~2 px on a 550 km frame). */
export const pieces = (lines: XY[][], close: boolean, dp = 2): Piece[] =>
  lines
    .filter((ln) => ln.length > 1)
    .map((ln) => {
      let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
      for (const [x, y] of ln) {
        if (x < x0) x0 = x;
        if (x > x1) x1 = x;
        if (y < y0) y0 = y;
        if (y > y1) y1 = y;
      }
      return {d: svgPath([ln], close, dp), x0, y0, x1, y1};
    });

/** Concatenated path data of the pieces that touch a plane-space box. */
export const visiblePath = (ps: Piece[], b: {x0: number; y0: number; x1: number; y1: number}): string => {
  let d = '';
  for (const p of ps) if (p.x1 >= b.x0 && p.x0 <= b.x1 && p.y1 >= b.y0 && p.y0 <= b.y1) d += p.d;
  return d;
};

/** SVG path data for plane polylines; `close` for rings; `dp` decimals. */
export const svgPath = (lines: XY[][], close: boolean, dp = 2): string => {
  const m = Math.pow(10, dp);
  const fmt = (v: number) => (Math.round(v * m) / m).toString();
  let d = '';
  for (const ln of lines) {
    if (ln.length < 2) continue;
    d += `M${fmt(ln[0][0])},${fmt(ln[0][1])}`;
    for (let i = 1; i < ln.length; i++) d += `L${fmt(ln[i][0])},${fmt(ln[i][1])}`;
    if (close) d += 'Z';
  }
  return d;
};

// ---------------------------------------------------------------- great circles

const toVec = ([lon, lat]: LonLat): [number, number, number] => {
  const l = lon * RAD, p = lat * RAD;
  return [Math.cos(p) * Math.cos(l), Math.cos(p) * Math.sin(l), Math.sin(p)];
};

/** Central angle between two points, radians. */
export const gcDistance = (a: LonLat, b: LonLat): number => {
  const [x1, y1, z1] = toVec(a), [x2, y2, z2] = toVec(b);
  const d = Math.max(-1, Math.min(1, x1 * x2 + y1 * y2 + z1 * z2));
  return Math.acos(d);
};

/** Points along the great circle from a to b (slerp), `n` segments. */
export const greatCircle = (a: LonLat, b: LonLat, n = 64): LonLat[] => {
  const va = toVec(a), vb = toVec(b);
  const om = gcDistance(a, b);
  if (om < 1e-9) return [a, b];
  const so = Math.sin(om);
  const out: LonLat[] = [];
  for (let i = 0; i <= n; i++) {
    const t = i / n;
    const k1 = Math.sin((1 - t) * om) / so, k2 = Math.sin(t * om) / so;
    const x = k1 * va[0] + k2 * vb[0], y = k1 * va[1] + k2 * vb[1], z = k1 * va[2] + k2 * vb[2];
    out.push([Math.atan2(y, x) / RAD, Math.atan2(z, Math.hypot(x, y)) / RAD]);
  }
  return out;
};

// ---------------------------------------------------------------- views & camera

export type Camera = {cx: number; cy: number; s: number}; // plane centre, plane size that fits the frame rect

export type Rect = {x: number; y: number; w: number; h: number};

/** Plane bbox of a lon/lat box (w, s, e, n); e < w means it crosses the antimeridian. */
export const bboxToPlane = (proj: Projection, [w, s, e, n]: [number, number, number, number]) => {
  if (e < w) e += 360;
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  const pts: LonLat[] = [];
  const N = 24;
  for (let i = 0; i <= N; i++) {
    const lon = w + ((e - w) * i) / N;
    for (let j = 0; j <= N; j++) pts.push([lon, s + ((n - s) * j) / N]);
  }
  // one continuous unwrap from the box's west edge
  const west = rotLon(w, proj.lon0);
  for (const [lon, lat] of pts) {
    const l = west + (lon - w);
    const [x, y] = proj.raw(l, lat);
    x0 = Math.min(x0, x);
    x1 = Math.max(x1, x);
    y0 = Math.min(y0, y);
    y1 = Math.max(y1, y);
  }
  return {x0, y0, x1, y1};
};

/** Camera that fits a plane bbox inside the rect (aspect-correct). */
export const fitCamera = (b: {x0: number; y0: number; x1: number; y1: number}, rect: Rect): Camera => {
  const bw = Math.max(1e-6, b.x1 - b.x0), bh = Math.max(1e-6, b.y1 - b.y0);
  const s = Math.max(bw, (bh * rect.w) / rect.h);
  return {cx: (b.x0 + b.x1) / 2, cy: (b.y0 + b.y1) / 2, s};
};

/** Screen transform for a camera: plane -> screen pixels. */
export const cameraTransform = (cam: Camera, rect: Rect) => {
  const k = rect.w / cam.s;
  const ox = rect.x + rect.w / 2 - cam.cx * k;
  const oy = rect.y + rect.h / 2 - cam.cy * k;
  return {k, ox, oy, apply: ([x, y]: XY): XY => [ox + x * k, oy + y * k]};
};

/**
 * van Wijk & Nuij "smooth and efficient zooming and panning": the optimal path between two
 * camera states (zooms out a little on long pans, so the viewer never loses the context).
 * rho ~ 1.4 is the paper's recommendation; lower values pan more and zoom out less.
 */
export const interpolateCamera = (a: Camera, b: Camera, rho = 1.2) => {
  const rho2 = rho * rho, rho4 = rho2 * rho2;
  const dx = b.cx - a.cx, dy = b.cy - a.cy, d2 = dx * dx + dy * dy;
  const w0 = a.s, w1 = b.s;
  if (d2 < 1e-12 * Math.max(w0, w1) ** 2) {
    const S = Math.log(w1 / w0) / rho;
    return (t: number): Camera => ({cx: a.cx + t * dx, cy: a.cy + t * dy, s: w0 * Math.exp(rho * t * S)});
  }
  const d1 = Math.sqrt(d2);
  const b0 = (w1 * w1 - w0 * w0 + rho4 * d2) / (2 * w0 * rho2 * d1);
  const b1 = (w1 * w1 - w0 * w0 - rho4 * d2) / (2 * w1 * rho2 * d1);
  const r0 = Math.log(Math.sqrt(b0 * b0 + 1) - b0);
  const r1 = Math.log(Math.sqrt(b1 * b1 + 1) - b1);
  const S = (r1 - r0) / rho;
  const ch = Math.cosh(r0), sh = Math.sinh(r0);
  return (t: number): Camera => {
    const s = t * S;
    const u = (w0 / (rho2 * d1)) * (ch * Math.tanh(rho * s + r0) - sh);
    return {cx: a.cx + u * dx, cy: a.cy + u * dy, s: (w0 * ch) / Math.cosh(rho * s + r0)};
  };
};

/** Mean longitude on the circle (degrees). */
export const circularMeanLon = (lons: number[]): number => {
  if (!lons.length) return 0;
  let sx = 0, sy = 0;
  for (const l of lons) {
    sx += Math.cos(l * RAD);
    sy += Math.sin(l * RAD);
  }
  return Math.atan2(sy, sx) / RAD;
};

// ---------------------------------------------------------------- named views

export const VIEW_PRESETS: Record<string, [number, number, number, number]> = {
  world: [-180, -56, 180, 80],
  conus: [-125, 24, -66.5, 49.5],
  usa: [-125, 24, -66.5, 49.5],
  north_america: [-140, 12, -52, 62],
  north_atlantic: [-110, 20, 30, 62],
  europe: [-12, 35, 35, 61],
  east_asia: [95, 15, 150, 50],
  pacific: [120, -15, 250, 60],
  south_america: [-85, -56, -33, 13],
  middle_east: [25, 12, 63, 42],
  africa: [-20, -36, 53, 38],
  oceania: [110, -48, 180, -8],
};

/** The lon/lat a plane point stands for (Newton steps from `guess` on the forward projection; good to well under a
 * metre within a frame of the guess). */
export const invert = (proj: Projection, [tx, ty]: XY, guess: LonLat): LonLat => {
  let [lon, lat] = guess;
  const h = 1e-3;
  for (let it = 0; it < 12; it++) {
    const [x, y] = proj.project([lon, lat]);
    const ex = x - tx, ey = y - ty;
    if (Math.hypot(ex, ey) < 1e-9) break;
    const [xl, yl] = proj.project([lon + h, lat]);
    const [xp, yp] = proj.project([lon, lat + h]);
    const a = (xl - x) / h, b = (xp - x) / h, c = (yl - y) / h, d = (yp - y) / h;
    const det = a * d - b * c;
    if (!Number.isFinite(det) || Math.abs(det) < 1e-12) break;
    lon -= (d * ex - b * ey) / det;
    lat = Math.max(-85, Math.min(85, lat - (a * ey - c * ex) / det));
  }
  return [lon, lat];
};
