// Procedural textures for the worlds, drawn once per page into a canvas and cached as data URLs (no image assets,
// no generation spend). All are grey (128 = neutral) and meant for `mix-blend-mode: multiply | soft-light | overlay`
// over a flat world colour, so one texture serves every palette and temperature.
import {hash01} from '../stage/Stage';

const cache: Record<string, string> = {};

const canvas = (w: number, h: number): [HTMLCanvasElement, CanvasRenderingContext2D] | null => {
  if (typeof document === 'undefined') return null;
  const c = document.createElement('canvas');
  c.width = w;
  c.height = h;
  const ctx = c.getContext('2d');
  return ctx ? [c, ctx] : null;
};

/** Smooth value noise on a lattice (deterministic per seed). */
const valueNoise = (seed: number) => {
  const h = (ix: number, iy: number) => hash01(ix * 157.31 + iy * 311.7 + seed * 53.13);
  const sm = (t: number) => t * t * (3 - 2 * t);
  return (x: number, y: number) => {
    const ix = Math.floor(x);
    const iy = Math.floor(y);
    const tx = sm(x - ix);
    const ty = sm(y - iy);
    const a = h(ix, iy);
    const b = h(ix + 1, iy);
    const c = h(ix, iy + 1);
    const d = h(ix + 1, iy + 1);
    return a + (b - a) * tx + (c - a) * ty + (a - b - c + d) * tx * ty;
  };
};

const fbm = (n: (x: number, y: number) => number, x: number, y: number, oct = 4) => {
  let v = 0;
  let amp = 0.5;
  let f = 1;
  for (let i = 0; i < oct; i++) {
    v += amp * n(x * f, y * f);
    f *= 2.03;
    amp *= 0.5;
  }
  return v / (1 - Math.pow(0.5, oct));
};

const memo = (key: string, make: () => string): string => {
  if (cache[key] !== undefined) return cache[key];
  const v = make();
  if (v) cache[key] = v;
  return v;
};

/** Paper: a soft cloud, a fine tooth, and a few thousand fibres (light and dark). 960x540, stretched to 1080p. */
export const paperTexture = (seed: number): string =>
  memo(`paper${seed}`, () => {
    const W = 960;
    const H = 540;
    const cv = canvas(W, H);
    if (!cv) return '';
    const [c, ctx] = cv;
    const img = ctx.createImageData(W, H);
    const n = valueNoise(seed);
    for (let y = 0; y < H; y++) {
      for (let x = 0; x < W; x++) {
        const cloud = fbm(n, x / 140, y / 140, 4) - 0.5;
        const tooth = hash01(x * 12.9898 + y * 78.233 + seed) - 0.5;
        const v = 128 + cloud * 38 + tooth * 14;
        const o = (y * W + x) * 4;
        img.data[o] = img.data[o + 1] = img.data[o + 2] = Math.max(0, Math.min(255, v));
        img.data[o + 3] = 255;
      }
    }
    ctx.putImageData(img, 0, 0);
    // fibres
    for (let i = 0; i < 2600; i++) {
      const r = (k: number) => hash01(seed * 7.7 + i * 3.17 + k);
      const x = r(1) * W;
      const y = r(2) * H;
      const len = 4 + r(3) * 16;
      const ang = r(4) * Math.PI * 2;
      const bend = (r(5) - 0.5) * 6;
      ctx.strokeStyle = r(6) > 0.55 ? `rgba(255,255,255,${0.1 + r(7) * 0.18})` : `rgba(0,0,0,${0.05 + r(7) * 0.12})`;
      ctx.lineWidth = 0.5 + r(8) * 0.6;
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.quadraticCurveTo(x + Math.cos(ang) * len * 0.5 + bend, y + Math.sin(ang) * len * 0.5 - bend, x + Math.cos(ang) * len, y + Math.sin(ang) * len);
      ctx.stroke();
    }
    // specks of the pulp
    for (let i = 0; i < 140; i++) {
      const r = (k: number) => hash01(seed * 3.3 + i * 9.1 + k);
      ctx.fillStyle = `rgba(40,30,20,${0.12 + r(3) * 0.25})`;
      ctx.beginPath();
      ctx.arc(r(1) * W, r(2) * H, 0.4 + r(4) * 0.9, 0, Math.PI * 2);
      ctx.fill();
    }
    return c.toDataURL('image/png');
  });

/** Foxing: the brown age spots of an old ledger page (transparent PNG, draw at normal blend). */
export const foxingTexture = (seed: number, amount = 1): string =>
  memo(`fox${seed}:${amount}`, () => {
    const W = 960;
    const H = 540;
    const cv = canvas(W, H);
    if (!cv) return '';
    const [c, ctx] = cv;
    const n = Math.round(26 * amount);
    for (let i = 0; i < n; i++) {
      const r = (k: number) => hash01(seed * 5.1 + i * 7.3 + k);
      // spots gather toward the edges, as they do on a real page
      const edge = r(9) > 0.5;
      const x = edge ? (r(1) > 0.5 ? r(2) * 0.12 : 1 - r(2) * 0.12) * W : r(1) * W;
      const y = r(3) * H;
      const rad = 3 + r(4) * (r(5) > 0.85 ? 26 : 9);
      const g = ctx.createRadialGradient(x, y, 0, x, y, rad);
      const a = 0.06 + r(6) * 0.14;
      g.addColorStop(0, `rgba(120,78,30,${a})`);
      g.addColorStop(0.6, `rgba(140,92,40,${a * 0.5})`);
      g.addColorStop(1, 'rgba(140,92,40,0)');
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(x, y, rad, 0, Math.PI * 2);
      ctx.fill();
    }
    return c.toDataURL('image/png');
  });

/** Wood: long grain streaks and plank seams, top-down (grey, for multiply over the desk colour). */
export const woodTexture = (seed: number): string =>
  memo(`wood${seed}`, () => {
    const W = 960;
    const H = 540;
    const cv = canvas(W, H);
    if (!cv) return '';
    const [c, ctx] = cv;
    const img = ctx.createImageData(W, H);
    const n = valueNoise(seed + 11);
    const plank = 135;
    for (let y = 0; y < H; y++) {
      const pi = Math.floor(y / plank);
      const off = hash01(pi * 13.7 + seed) * 400;
      for (let x = 0; x < W; x++) {
        const warp = fbm(n, (x + off) / 300, y / 22, 3);
        const rings = Math.sin((y / 3.2 + warp * 26 + pi * 9) * 1.0);
        const streak = fbm(n, (x + off) / 60, y / 1.6, 2);
        let v = 150 + rings * 16 + (streak - 0.5) * 40 + (hash01(pi + seed * 3) - 0.5) * 30;
        const dy = y - pi * plank;
        if (dy < 2) v -= 70 - dy * 25; // the seam
        const o = (y * W + x) * 4;
        img.data[o] = img.data[o + 1] = img.data[o + 2] = Math.max(0, Math.min(255, v));
        img.data[o + 3] = 255;
      }
    }
    ctx.putImageData(img, 0, 0);
    return c.toDataURL('image/png');
  });

/** Contour lines of an imaginary terrain (transparent PNG, ink at low alpha), every fifth line an index contour. */
export const contourTexture = (seed: number): string =>
  memo(`contour${seed}`, () => {
    const W = 960;
    const H = 540;
    const cv = canvas(W, H);
    if (!cv) return '';
    const [c, ctx] = cv;
    const img = ctx.createImageData(W, H);
    const n = valueNoise(seed + 5);
    const levels = 22;
    const field = new Float32Array(W * H);
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) field[y * W + x] = fbm(n, x / 210, y / 210, 4) * levels;
    for (let y = 1; y < H - 1; y++) {
      for (let x = 1; x < W - 1; x++) {
        const v = field[y * W + x];
        const gx = (field[y * W + x + 1] - field[y * W + x - 1]) * 0.5;
        const gy = (field[(y + 1) * W + x] - field[(y - 1) * W + x]) * 0.5;
        const grad = Math.hypot(gx, gy) + 1e-6;
        const d = Math.abs(v - Math.round(v)) / grad; // distance to the nearest isoline, in pixels
        const index = Math.round(v) % 5 === 0;
        const wpx = index ? 0.95 : 0.55;
        const a = Math.max(0, 1 - d / wpx);
        const o = (y * W + x) * 4;
        img.data[o] = 30;
        img.data[o + 1] = 42;
        img.data[o + 2] = 51;
        img.data[o + 3] = Math.round(a * (index ? 150 : 90));
      }
    }
    ctx.putImageData(img, 0, 0);
    return c.toDataURL('image/png');
  });
