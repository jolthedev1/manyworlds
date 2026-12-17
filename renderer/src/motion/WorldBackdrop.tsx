// v2.6: the Stage drawn ONCE under every scene of a continuous-camera world. The scenes sit side by side on one
// set; the camera moves across it, and each layer moves at its own rate (parallax): the mottled print and the
// ledger rules slowest, the ghost words a little faster, the dust nearly with the objects. A hero number's
// accent field is a panel of the set with feathered edges, so a pan from the ink stage onto it reads as light
// changing, not a wipe. Grain and vignette stay in screen space.
import React from 'react';
import {AbsoluteFill} from 'remotion';
import {alpha, FastGrain} from '../kit/common';
import {hash01} from '../kit/stage/Stage';
import {StageTokens, mix} from '../kit/stage/tokens';
import {useStage, useTheme} from '../kit/theme';
import {RenderBeat} from '../types';
import {Vec, WorldGroup, camVel} from './world';

export type SceneLook = {tone: 'ink' | 'accent'; ghost: string | null; light: Vec; opaque: boolean};

/** How a scene's patch of the set looks (mirrors what each Stage component passes its StageBackdrop). */
export const sceneLook = (b: RenderBeat): SceneLook => {
  const c = b.graphic?.component ?? '';
  const p = (b.graphic?.props ?? {}) as Record<string, unknown>;
  const ghost = typeof p.ghost === 'string' && p.ghost ? p.ghost : null;
  const light =
    c === 'hero_number' ? {x: 50, y: 46} : c === 'portrait_roster' ? {x: 50, y: 36} : c === 'doc_quote' ? {x: p.thumb_src ? 40 : 50, y: 44}
      : c === 'portrait_frame' ? {x: 50, y: 38} : {x: 50, y: 42};
  return {tone: c === 'hero_number' && p.tone !== 'ink' ? 'accent' : 'ink', ghost, light, opaque: c === 'illustration_plate'};
};

const groundOf = (st: StageTokens, tone: 'ink' | 'accent') =>
  tone === 'accent'
    ? {base: st.accentDeep, lift: mix(st.accentDeep, st.accent, 0.55), edge: mix(st.accentDeep, '#000000', 0.38), ghost: mix(st.accentDeep, '#000000', 0.16)}
    : {base: st.base, lift: st.lift, edge: mix(st.base, '#000000', 0.55), ghost: mix(st.base, st.secondary, 0.04)};

// ---------------------------------------------------------------- seamless print texture

const tileCache: Record<string, string> = {};
const TW = 432;
const TH = 216;

/** Value noise that wraps at the tile edges (cells divide the tile), so the print can scroll forever. */
const seamlessTile = (seed: number): string => {
  const key = String(seed);
  if (tileCache[key]) return tileCache[key];
  if (typeof document === 'undefined') return '';
  const c = document.createElement('canvas');
  c.width = TW;
  c.height = TH;
  const ctx = c.getContext('2d');
  if (!ctx) return '';
  const img = ctx.createImageData(TW, TH);
  const sm = (t: number) => t * t * (3 - 2 * t);
  const octaves = [54, 27, 9, 3].map((cell, k) => {
    const gw = TW / cell;
    const gh = TH / cell;
    const g = new Float32Array(gw * gh);
    for (let i = 0; i < g.length; i++) g[i] = hash01(i * 1.37 + (seed + k * 4) * 17.1);
    return {g, gw, gh, cell};
  });
  const weights = [0.5, 0.28, 0.14, 0.08];
  for (let y = 0; y < TH; y++) {
    for (let x = 0; x < TW; x++) {
      let v = 0;
      octaves.forEach(({g, gw, gh, cell}, k) => {
        const fx = x / cell;
        const fy = y / cell;
        const ix = Math.floor(fx);
        const iy = Math.floor(fy);
        const tx = sm(fx - ix);
        const ty = sm(fy - iy);
        const at = (i: number, j: number) => g[(j % gh) * gw + (i % gw)];
        const a = at(ix, iy);
        const b = at(ix + 1, iy);
        const cc = at(ix, iy + 1);
        const d = at(ix + 1, iy + 1);
        v += weights[k] * (a + (b - a) * tx + (cc - a) * ty + (a - b - cc + d) * tx * ty);
      });
      const o = (y * TW + x) * 4;
      const val = Math.round(Math.max(0, Math.min(255, 128 + (v - 0.5) * 190)));
      img.data[o] = val;
      img.data[o + 1] = val;
      img.data[o + 2] = val;
      img.data[o + 3] = 255;
    }
  }
  ctx.putImageData(img, 0, 0);
  tileCache[key] = c.toDataURL('image/png');
  return tileCache[key];
};

// parallax rates (1 = moves with the scenes' objects)
const RATE = {print: 0.3, rules: 0.45, ghost: 0.8, dust: 0.92};

const mod = (a: number, m: number) => ((a % m) + m) % m;

export const WorldBackdrop: React.FC<{group: WorldGroup; cam: Vec; g: number}> = ({group, cam, g}) => {
  const st = useStage();
  const {u, fps, texture} = useTheme();
  const W = group.width;
  const H = group.height;
  const secs = g / fps;
  const looks = group.beats.map(sceneLook);
  const ink = groundOf(st, 'ink');
  // scenes within reach of the view
  const near = looks
    .map((look, j) => ({look, j, dx: group.P[j].x - cam.x, dy: group.P[j].y - cam.y}))
    .filter(({dx, dy}) => Math.abs(dx) < W * 1.5 && Math.abs(dy) < H * 1.5);
  // share of the view that is accent field (drives the vignette's colour)
  const accentShare = near
    .filter(({look}) => look.tone === 'accent')
    .reduce((s, {dx, dy}) => s + Math.max(0, 1 - Math.abs(dx) / W) * Math.max(0, 1 - Math.abs(dy) / H), 0);
  const edge = mix(ink.edge, groundOf(st, 'accent').edge, Math.min(1, accentShare));
  // the accent field's feathered edge only exists while the camera is moving: at rest a neighbouring scene's
  // field must not tint the edge of this one
  const v = camVel(group, g);
  const moving = Math.min(1, Math.max(0, (Math.hypot(v.x, v.y) - 2) / 25));
  const feather = 0.22 * (group.dir.x !== 0 ? W : H) * moving;
  const horiz = group.dir.x !== 0;
  // the key light wanders a little (never a dead-still pool)
  const wx = 2.2 * Math.sin((secs / 9) * Math.PI * 2 + group.seed);
  const wy = 1.4 * Math.cos((secs / 11) * Math.PI * 2 + group.seed * 0.7);
  const tile = seamlessTile(group.seed % 5);
  const step = 46 * u;
  const rules = Math.ceil(H / step) + 2;
  const ruleOffY = mod(-cam.y * RATE.rules - 6 * secs * u, step);
  const ruleOffX = -cam.x * RATE.rules;
  return (
    <AbsoluteFill style={{backgroundColor: ink.base, overflow: 'hidden'}}>
      {/* the scenes' patches of the set: accent fields (feathered) and each scene's key light */}
      {near.map(({look, j, dx, dy}) => {
        const gr = groundOf(st, look.tone);
        const ext = look.tone === 'accent' && feather > 1 ? feather : 0;
        const mask = horiz
          ? `linear-gradient(90deg, transparent 0, #000 ${ext}px, #000 ${W + ext}px, transparent ${W + 2 * ext}px)`
          : `linear-gradient(180deg, transparent 0, #000 ${ext}px, #000 ${H + ext}px, transparent ${H + 2 * ext}px)`;
        return (
          <div
            key={j}
            style={{
              position: 'absolute',
              left: dx - (horiz ? ext : 0),
              top: dy - (horiz ? 0 : ext),
              width: W + (horiz ? 2 * ext : 0),
              height: H + (horiz ? 0 : 2 * ext),
              background: look.tone === 'accent' ? gr.base : undefined,
              WebkitMaskImage: ext ? mask : undefined,
              maskImage: ext ? mask : undefined,
            }}
          >
            <div
              style={{
                position: 'absolute',
                left: horiz ? ext : 0,
                top: horiz ? 0 : ext,
                width: W,
                height: H,
                background: `radial-gradient(ellipse 62% 70% at ${look.light.x + wx}% ${look.light.y + wy}%, ${alpha(gr.lift, 0.95)} 0%, ${alpha(gr.lift, 0.35)} 38%, ${alpha(gr.base, 0)} 78%)`,
              }}
            />
          </div>
        );
      })}
      {/* the print, scrolling slowest */}
      {tile ? (
        <AbsoluteFill
          style={{
            backgroundImage: `url(${tile})`,
            backgroundSize: `${W * 1.12}px ${H * 1.12}px`,
            backgroundRepeat: 'repeat',
            backgroundPosition: `${-cam.x * RATE.print - 14 * secs * u * 0.1}px ${-cam.y * RATE.print - 6 * secs * u * 0.1}px`,
            mixBlendMode: 'soft-light',
            opacity: 0.55 - 0.13 * Math.min(1, accentShare),
            filter: 'blur(1px)',
          }}
        />
      ) : null}
      {/* ledger rules */}
      {st.texture === 'ledger' ? (
        <svg width={W} height={H} style={{position: 'absolute', inset: 0}}>
          {Array.from({length: rules}).map((_, i) => (
            <line key={i} x1={0} x2={W} y1={i * step - step + ruleOffY + 20 * u} y2={i * step - step + ruleOffY + 20 * u}
              stroke={alpha(st.secondary, 0.028 * (1 - 0.5 * Math.min(1, accentShare)))} strokeWidth={1.2 * u} />
          ))}
          {[-1, 0, 1, 2].flatMap((n) => {
            const base = mod(ruleOffX, W) + (n - 1) * W;
            return [
              <line key={`m${n}a`} x1={base + 0.078 * W} x2={base + 0.078 * W} y1={0} y2={H} stroke={alpha(st.accent, 0.1)} strokeWidth={1.6 * u} />,
              <line key={`m${n}b`} x1={base + 0.0815 * W} x2={base + 0.0815 * W} y1={0} y2={H} stroke={alpha(st.accent, 0.06)} strokeWidth={1 * u} />,
              <line key={`m${n}c`} x1={base + 0.74 * W} x2={base + 0.74 * W} y1={0} y2={H} stroke={alpha(st.secondary, 0.022)} strokeWidth={1 * u} />,
              <line key={`m${n}d`} x1={base + 0.86 * W} x2={base + 0.86 * W} y1={0} y2={H} stroke={alpha(st.secondary, 0.022)} strokeWidth={1 * u} />,
            ];
          })}
        </svg>
      ) : null}
      {/* ghost words, a little slower than their scenes */}
      {near.map(({look, j, dx, dy}) => {
        if (!look.ghost) return null;
        const b = group.beats[j];
        const local = Math.max(0, Math.min(1, (g - b.start_frame) / Math.max(1, b.duration_frames)));
        const word = look.ghost.toUpperCase();
        const size = Math.min(420, 2100 / Math.max(4, word.length * 0.78));
        const sway = (hash01(group.seed + j * 3 + 2) > 0.5 ? 1 : -1) * 40 * local * u;
        return (
          <div key={`g${j}`} style={{position: 'absolute', left: dx * RATE.ghost, top: dy * RATE.ghost, width: W, height: H,
            display: 'flex', justifyContent: 'center', alignItems: 'center'}}>
            <div style={{fontFamily: st.display, fontSize: size * u, lineHeight: 1, color: groundOf(st, look.tone).ghost, whiteSpace: 'nowrap',
              letterSpacing: '-0.02em', transform: `translate(${sway}px, ${-20 * u}px)`}}>
              {word}
            </div>
          </div>
        );
      })}
      <WorldDust group={group} cam={cam} secs={secs} accent={Math.min(1, accentShare)} />
      {/* vignette, in the colour of what is on screen */}
      <AbsoluteFill
        style={{
          pointerEvents: 'none',
          background: `radial-gradient(ellipse 85% 80% at 50% 46%, ${alpha(edge, 0)} 50%, ${alpha(edge, 0.55)} 88%, ${alpha(edge, 0.85)} 100%)`,
        }}
      />
      {texture ? null : <FastGrain opacity={st.grain} />}
    </AbsoluteFill>
  );
};

/** The dust, in world space (it streams past during a pan instead of resetting at the cut). */
const WorldDust: React.FC<{group: WorldGroup; cam: Vec; secs: number; accent: number}> = ({group, cam, secs, accent}) => {
  const st = useStage();
  const {u} = useTheme();
  if (!st.drift) return null;
  const W = group.width;
  const H = group.height;
  const n = 40;
  const spanX = W + 40 * u;
  const spanY = H + 40 * u;
  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      {Array.from({length: n}).map((_, i) => {
        const h = (k: number) => hash01(group.seed * 31 + i * 7.13 + k);
        const big = h(1) > 0.86;
        const size = big ? 5 + h(2) * 6 : 1.4 + h(2) * 2.2;
        const x = h(3) * spanX + Math.sin(secs * 0.4 + h(4) * 6) * 10 * u + secs * (4 + h(5) * 6) * u - cam.x * RATE.dust;
        const y = h(6) * spanY - secs * (6 + h(7) * 10) * u - cam.y * RATE.dust;
        const op = (big ? 0.05 : 0.08 + h(8) * 0.16) * (1 - 0.3 * accent);
        return (
          <div
            key={i}
            style={{
              position: 'absolute',
              left: mod(x, spanX) - 20 * u,
              top: mod(y, spanY) - 20 * u,
              width: size * u,
              height: size * u,
              borderRadius: '50%',
              background: st.secondary,
              opacity: op,
              filter: big ? `blur(${2.5 * u}px)` : undefined,
            }}
          />
        );
      })}
    </AbsoluteFill>
  );
};
