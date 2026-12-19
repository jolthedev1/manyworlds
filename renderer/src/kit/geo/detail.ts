// The 1:10m detail tiles (renderer/public/geo/d10, built by scripts/build_geo_assets.py): Natural Earth land, lakes,
// borders and admin-1 lines cut into 10-degree cells. A close frame (under DETAIL_KM across) draws from them instead
// of the 1:50m world, simplified to half a pixel at the frame's scale; the lens draws its harbour from them too.
import {useEffect, useRef, useState} from 'react';
import {cancelRender, continueRender, delayRender, staticFile} from 'remotion';
import {decodeRing, simplify, type LonLat} from './projection';

/** Frames narrower than this (km across) draw the 1:10m coast; wider ones the 1:50m world (and its LOD ladder). */
export const DETAIL_KM = 1500;

export type DetailTile = {q: number; land?: number[][]; lakes?: number[][]; borders?: number[][]; admin1?: number[][]};
export type DetailIndex = {cell: number; q: number; tiles: string[]};
export type Box4 = [number, number, number, number];
/** A ring cut to its tile's cell (the cell's own box rides along: its edges on the cell border are not coast). */
export type CellRing = {ring: LonLat[]; cell: Box4};
/** Decoded detail: rings (land, lakes) with the runs of them that are true shoreline, and lines. */
export type Detail = {land: CellRing[]; coast: LonLat[][]; lakes: CellRing[]; shores: LonLat[][]; borders: LonLat[][]; admin1: LonLat[][]};

const MISSING: DetailIndex = {cell: 10, q: 0, tiles: []};
const cache: Record<string, Promise<unknown>> = {};
const resolved: Record<string, unknown> = {};
const fetchJson = (name: string): Promise<unknown> => {
  if (!cache[name]) {
    cache[name] = fetch(staticFile(`geo/d10/${name}`))
      .then((r) => {
        // a run's public dir copied before the tiles existed has no index: the map keeps the 1:50m coast
        if (!r.ok && name === 'index.json') return MISSING;
        if (!r.ok) throw new Error(`geo/d10/${name}: HTTP ${r.status}`);
        return r.json();
      })
      .then((j) => {
        resolved[name] = j;
        return j;
      });
  }
  return cache[name];
};

/** The cells (keys "lon_lat") a lon/lat box touches. */
export const cellsFor = (box: Box4, cell = 10): string[] => {
  const out: string[] = [];
  const [w, s, e, n] = box;
  for (let x = Math.floor(w / cell) * cell; x <= Math.floor(e / cell) * cell; x += cell)
    for (let y = Math.floor(s / cell) * cell; y <= Math.floor(n / cell) * cell; y += cell) {
      const lx = ((((x + 180) % 360) + 360) % 360) - 180;
      if (y >= -90 && y < 90) out.push(`${lx}_${y}`);
    }
  return [...new Set(out)];
};

/**
 * The true shoreline of a ring clipped to a box: its edges, less those that run along the box's border (where the
 * clip cut the ring, not the sea). `eps` absorbs quantisation.
 */
export const shoreRuns = (ring: LonLat[], box: Box4, eps = 1e-6): LonLat[][] => {
  const [x0, y0, x1, y1] = box;
  const on = (a: LonLat, b: LonLat) =>
    (Math.abs(a[0] - x0) < eps && Math.abs(b[0] - x0) < eps) || (Math.abs(a[0] - x1) < eps && Math.abs(b[0] - x1) < eps) ||
    (Math.abs(a[1] - y0) < eps && Math.abs(b[1] - y0) < eps) || (Math.abs(a[1] - y1) < eps && Math.abs(b[1] - y1) < eps);
  const n = ring.length;
  if (n < 2) return [];
  // start the walk just after a border edge, so a run is never split at the ring's seam
  let start = 0;
  for (let i = 0; i < n; i++) if (on(ring[i], ring[(i + 1) % n])) {
    start = (i + 1) % n;
    break;
  }
  const runs: LonLat[][] = [];
  let cur: LonLat[] = [];
  for (let k = 0; k < n; k++) {
    const a = ring[(start + k) % n], b = ring[(start + k + 1) % n];
    if (on(a, b)) {
      if (cur.length > 1) runs.push(cur);
      cur = [];
      continue;
    }
    if (!cur.length) cur.push(a);
    cur.push(b);
  }
  if (cur.length > 1) runs.push(cur);
  return runs;
};

/**
 * Douglas-Peucker on a ring cut to its cell, keeping every vertex on the cell's border: simplified across a cut, the
 * tiles' fills no longer meet (a sea-coloured sliver ran along 40N), so only the runs between border points are
 * simplified. Each such run is simplified as shoreRuns hands it out, so the fill and the stroked coast agree.
 */
export const simplifyCellRing = (ring: LonLat[], cell: Box4, tol: number, eps = 1e-6): LonLat[] => {
  const [x0, y0, x1, y1] = cell;
  const pin = (p: LonLat) => Math.abs(p[0] - x0) < eps || Math.abs(p[0] - x1) < eps || Math.abs(p[1] - y0) < eps || Math.abs(p[1] - y1) < eps;
  const n = ring.length;
  const first = ring.findIndex(pin);
  if (first < 0) return simplify([...ring, ring[0]], tol).slice(0, -1);
  const out: LonLat[] = [];
  let seg: LonLat[] = [ring[first]];
  for (let k = 1; k <= n; k++) {
    const p = ring[(first + k) % n];
    seg.push(p);
    if (pin(p)) {
      out.push(...simplify(seg, tol).slice(0, -1));
      seg = [p];
    }
  }
  return out;
};

/** Points every `step` degrees along a ring's long edges. A cut along a parallel is a curve on a conic map: drawn as
 * one chord, the two tiles' chords (between different ends) left a sea-coloured wedge along 40N. */
export const densify = (ring: LonLat[], step: number): LonLat[] => {
  const out: LonLat[] = [];
  for (let i = 0; i < ring.length; i++) {
    const a = ring[i], b = ring[(i + 1) % ring.length];
    out.push(a);
    const n = Math.floor(Math.max(Math.abs(b[0] - a[0]), Math.abs(b[1] - a[1])) / step);
    for (let k = 1; k < n; k++) out.push([a[0] + ((b[0] - a[0]) * k) / n, a[1] + ((b[1] - a[1]) * k) / n]);
  }
  return out;
};

/** Sutherland-Hodgman: a ring clipped to a lon/lat box. */
export const clipRing = (pts: LonLat[], [x0, y0, x1, y1]: Box4): LonLat[] => {
  type E = [(p: LonLat) => boolean, (a: LonLat, b: LonLat) => LonLat];
  const edges: E[] = [
    [(p) => p[0] >= x0, (a, b) => [x0, a[1] + ((b[1] - a[1]) * (x0 - a[0])) / (b[0] - a[0])]],
    [(p) => p[0] <= x1, (a, b) => [x1, a[1] + ((b[1] - a[1]) * (x1 - a[0])) / (b[0] - a[0])]],
    [(p) => p[1] >= y0, (a, b) => [a[0] + ((b[0] - a[0]) * (y0 - a[1])) / (b[1] - a[1]), y0]],
    [(p) => p[1] <= y1, (a, b) => [a[0] + ((b[0] - a[0]) * (y1 - a[1])) / (b[1] - a[1]), y1]],
  ];
  let out = pts.slice();
  for (const [inside, cut] of edges) {
    if (!out.length) break;
    const src = out;
    out = [];
    let prev = src[src.length - 1];
    for (const cur of src) {
      if (inside(cur)) {
        if (!inside(prev)) out.push(cut(prev, cur));
        out.push(cur);
      } else if (inside(prev)) out.push(cut(prev, cur));
      prev = cur;
    }
  }
  return out;
};

const decodeTiles = (names: string[], idx: DetailIndex): Detail => {
  const d: Detail = {land: [], coast: [], lakes: [], shores: [], borders: [], admin1: []};
  for (const name of names) {
    const t = resolved[`${name}.json`] as DetailTile | undefined;
    if (!t) continue;
    const [cx, cy] = name.split('_').map(Number);
    const cell: Box4 = [cx, cy, cx + idx.cell, cy + idx.cell];
    for (const r of t.land ?? []) {
      const ring = decodeRing(r, t.q);
      d.land.push({ring, cell});
      d.coast.push(...shoreRuns(ring, cell, 0.6 / t.q));
    }
    for (const r of t.lakes ?? []) {
      const ring = decodeRing(r, t.q);
      d.lakes.push({ring, cell});
      d.shores.push(...shoreRuns(ring, cell, 0.6 / t.q));
    }
    for (const r of t.borders ?? []) d.borders.push(decodeRing(r, t.q));
    for (const r of t.admin1 ?? []) d.admin1.push(decodeRing(r, t.q));
  }
  return d;
};

const memo = new Map<string, Detail>();

const namesFor = (boxes: Box4[], idx: DetailIndex) => [...new Set(boxes.flatMap((b) => cellsFor(b, idx.cell)))].filter((n) => idx.tiles.includes(n)).sort();

/** The 1:10m detail for some lon/lat boxes, or null when none is wanted (no boxes) or for the instant it loads (the
 * render waits for it). Cells with no land, lake or line are not fetched (the index lists those that exist). */
export const useDetail = (boxes: Box4[]): Detail | null => {
  const box = boxes.length ? boxes : null;
  const key = boxes.map((b) => b.map((v) => Math.round(v * 100) / 100).join(',')).join('|');
  const ready = (): Detail | null => {
    if (!box) return null;
    const idx = resolved['index.json'] as DetailIndex | undefined;
    if (!idx || idx === MISSING) return null;
    const names = namesFor(box, idx);
    if (!names.every((n) => resolved[`${n}.json`])) return null;
    const k = names.join('|');
    if (!memo.has(k)) memo.set(k, decodeTiles(names, idx));
    return memo.get(k)!;
  };
  const [, setTick] = useState(0);
  // the first frame waits from mount; a later change of boxes (none in practice: they follow the scene's camera)
  // waits from its effect
  const [first] = useState(() => (box && !ready() ? delayRender('route_map 1:10m detail') : null));
  const pending = useRef(first);
  useEffect(() => {
    let handle = pending.current;
    pending.current = null;
    if (!box || ready() || resolved['index.json'] === MISSING) {
      if (handle !== null) continueRender(handle);
      return;
    }
    if (handle === null) handle = delayRender('route_map 1:10m detail');
    let live = true;
    (fetchJson('index.json') as Promise<DetailIndex>)
      .then((idx) => Promise.all(namesFor(box, idx).map((n) => fetchJson(`${n}.json`))))
      .then(() => {
        if (live) setTick((t) => t + 1);
        continueRender(handle!);
      })
      .catch((err) => cancelRender(err));
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return ready();
};
