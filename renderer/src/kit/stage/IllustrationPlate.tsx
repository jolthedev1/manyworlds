import React from 'react';
import {AbsoluteFill, Img, interpolate, useCurrentFrame} from 'remotion';
import {alpha, FastGrain, easeOut, progress, resolveSrc} from '../common';
import {StageTheme, useStage, useTheme} from '../theme';
import {Pill} from './parts';
import {mix} from './tokens';
import {hash01, seedOf} from './Stage';
import {useInWorld} from '../../motion/context';

export type IllustrationPlateProps = {
  src: string;
  push?: 'in' | 'out' | 'none';
  focus_x?: number;
  focus_y?: number;
  caption?: string;
  grade?: number;
  // v2.6 illustration life
  layers?: Array<{src: string; depth: number}>;
  lights?: PlateLight[];
  motes?: boolean;
  dolly?: 'in' | 'out' | 'left' | 'right';
};

export type PlateLight = {kind?: 'lamp' | 'window' | 'glow'; x: number; y: number; r?: number; w?: number; h?: number; layer?: number};

/** House push for a still: 2% per second, capped at +12%, settled 1.5 s before the cut (studio.treatment.push_plan). */
export const platePush = (seconds: number): number => 1 + Math.min(0.12, 0.02 * Math.max(0, seconds - 1.5));

/**
 * v2.5 IllustrationPlate: a generated flat illustration placed full-frame on the Stage: cover-fitted, a
 * slow push (house rate), and the stage grade over it (shadows pulled toward ink navy, a soft vignette in
 * the stage colour, the stage grain) so the picture sits in the same light as every other Stage scene.
 */
export const IllustrationPlate: React.FC<{props: IllustrationPlateProps; duration: number}> = ({props, duration}) => (
  <StageTheme force>
    <PlateRouter props={props} duration={duration} />
  </StageTheme>
);

/** v2.6: a plate with depth layers, lights or motes (or drawn inside a world) comes alive; a plain one is unchanged. */
const PlateRouter: React.FC<{props: IllustrationPlateProps; duration: number}> = ({props, duration}) => {
  const inWorld = useInWorld();
  const alive = (props.layers?.length ?? 0) >= 2 || (props.lights?.length ?? 0) > 0 || Boolean(props.motes) || inWorld;
  return alive ? <LivingPlate props={props} duration={duration} /> : <PlateInner props={props} duration={duration} />;
};

const PlateInner: React.FC<{props: IllustrationPlateProps; duration: number}> = ({props, duration}) => {
  const st = useStage();
  const {u, fps, texture} = useTheme();
  const frame = useCurrentFrame();
  const end = platePush(duration / fps);
  const settle = Math.max(1, duration - Math.round(1.5 * fps));
  const [a, b] = props.push === 'out' ? [end, 1] : props.push === 'none' ? [1, 1] : [1, end];
  const s = interpolate(frame, [0, settle], [a, b], {extrapolateRight: 'clamp', easing: (t) => t});
  const fx = props.focus_x ?? 50;
  const fy = props.focus_y ?? 50;
  const g = Math.max(0, Math.min(1, props.grade ?? 1));
  const capIn = progress(frame, 8, 12, easeOut);
  return (
    <AbsoluteFill style={{backgroundColor: st.base, overflow: 'hidden'}}>
      <AbsoluteFill style={{transform: `scale(${s})`, transformOrigin: `${fx}% ${fy}%`}}>
        <Img src={resolveSrc(props.src)} style={{width: '100%', height: '100%', objectFit: 'cover', objectPosition: `${fx}% ${fy}%`,
          filter: `saturate(${1 - 0.12 * g}) contrast(${1 + 0.04 * g})`}} />
      </AbsoluteFill>
      {/* the stage grade: ink-navy shadows, a warm-cream lift in the highlights, the stage vignette */}
      <AbsoluteFill style={{background: st.base, mixBlendMode: 'soft-light', opacity: 0.35 * g}} />
      <AbsoluteFill style={{background: `linear-gradient(180deg, ${alpha(st.secondary, 0.05 * g)} 0%, ${alpha(st.base, 0)} 40%, ${alpha(st.base, 0.25 * g)} 100%)`}} />
      <AbsoluteFill style={{background: `radial-gradient(ellipse 80% 78% at 50% 46%, ${alpha(mix(st.base, '#000000', 0.4), 0)} 55%, ${alpha(mix(st.base, '#000000', 0.4), 0.6 * g)} 100%)`}} />
      {props.caption ? (
        <div style={{position: 'absolute', left: 40 * u, bottom: 74 * u}}>
          <Pill text={props.caption} tone="ink" size={26} enter={capIn} />
        </div>
      ) : null}
      {texture ? null : <FastGrain opacity={st.grain} />}
    </AbsoluteFill>
  );
};

// ---------------------------------------------------------------- v2.6 the living plate

/** Smooth 1-D value noise in 0..1 (deterministic). */
const vnoise = (x: number, seed: number): number => {
  const i = Math.floor(x);
  const f = x - i;
  const a = hash01(i * 7.31 + seed * 13.7);
  const b = hash01((i + 1) * 7.31 + seed * 13.7);
  const t = f * f * (3 - 2 * f);
  return a + (b - a) * t;
};

/** Lamp intensity 0.6..1: a slow breath, a faster shimmer, and now and then a brief sag (a real filament). */
export const flicker = (s: number, seed: number): number => {
  const v = 0.84 + 0.06 * Math.sin(2 * Math.PI * 0.43 * s + seed) + 0.04 * Math.sin(2 * Math.PI * 1.7 * s + seed * 2.1) +
    0.06 * (vnoise(s * 5, seed) - 0.5);
  const sag = vnoise(s * 0.8, seed + 9) > 0.86 ? 0.88 : 1;
  return Math.max(0.6, Math.min(1, v * sag));
};

/** 2.5D camera for depth layers: a dolly in (near layers grow faster than far ones) with a small sideways
 * truck (near layers slide further), never settling dead still before the cut. */
export const plateCamera = (p: number, depth: number, mode: string, dir: number): {scale: number; tx: number} => {
  const t = Math.max(0, Math.min(1, p));
  const e = 0.75 * (1 - Math.pow(1 - t, 2.2)) + 0.25 * t;
  const zoom = mode === 'left' || mode === 'right' ? 0.025 : 0.075;
  const truck = mode === 'left' || mode === 'right' ? 0.022 : 0.01;
  const tdir = mode === 'left' ? -1 : mode === 'right' ? 1 : dir;
  const ez = mode === 'out' ? 1 - e : e;
  const overscan = 1.05 + 2 * truck;
  return {scale: overscan * (1 + zoom * ez * (0.5 + 0.5 * depth)), tx: -tdir * truck * (e - 0.5) * 2 * (0.45 + 0.55 * depth)};
};

const LivingPlate: React.FC<{props: IllustrationPlateProps; duration: number}> = ({props, duration}) => {
  const st = useStage();
  const {u, fps, texture, width, height} = useTheme();
  const frame = useCurrentFrame();
  const inWorld = useInWorld();
  const layers = (props.layers?.length ?? 0) >= 2 ? (props.layers as Array<{src: string; depth: number}>) : [{src: props.src, depth: 0}];
  const flat = layers.length < 2;
  const seed = seedOf(props.src);
  const dir = hash01(seed) > 0.5 ? 1 : -1;
  const mode = props.dolly ?? (props.push === 'out' ? 'out' : 'in');
  const fx = props.focus_x ?? 50;
  const fy = props.focus_y ?? 50;
  const g = Math.max(0, Math.min(1, props.grade ?? 1));
  const capIn = progress(frame, 8, 12, easeOut);
  const p = frame / Math.max(1, duration);
  const secs = frame / fps;
  const lights = props.lights ?? [];
  const lamps = lights.filter((l) => (l.kind ?? 'lamp') === 'lamp');
  const motes = props.motes ?? lamps.length > 0;
  const camOf = (depth: number) => {
    // a flat plate (no layers) keeps the house push rate, with the same never-settling ease
    if (flat) {
      const end = platePush(duration / fps);
      const s = props.push === 'none' ? 1.0 : props.push === 'out' ? end - (end - 1) * p : 1 + (end - 1) * (0.75 * (1 - Math.pow(1 - p, 2.2)) + 0.25 * p);
      return {scale: s * (inWorld ? 1.03 : 1), tx: 0};
    }
    return plateCamera(p, depth, mode, dir);
  };
  const layerStyle = (depth: number): React.CSSProperties => {
    const c = camOf(depth);
    return {transform: `translateX(${c.tx * BW}px) scale(${c.scale})`, transformOrigin: `${fx}% ${fy}%`};
  };
  const pad = inWorld ? 0.04 : 0;
  const BW = width * (1 + 2 * pad);
  const BH = height * (1 + 2 * pad);
  const lit = (l: PlateLight, i: number) => {
    const kind = l.kind ?? 'lamp';
    const r = (l.r ?? 4) / 100 * BW;
    const x = (l.x / 100) * BW;
    const y = (l.y / 100) * BH;
    if (kind === 'lamp' || kind === 'glow') {
      const f = kind === 'lamp' ? flicker(secs, seed + i) : 0.9 + 0.1 * Math.sin((secs / 6) * Math.PI * 2 + i);
      return (
        <React.Fragment key={i}>
          <div style={{position: 'absolute', left: x - r * 2.6, top: y - r * 2.6, width: r * 5.2, height: r * 5.2, mixBlendMode: 'screen', opacity: 0.55 * f,
            background: `radial-gradient(circle, rgba(255,190,120,0.22) 0%, rgba(255,170,90,0.08) 40%, rgba(0,0,0,0) 70%)`}} />
          <div style={{position: 'absolute', left: x - r, top: y - r, width: 2 * r, height: 2 * r, mixBlendMode: 'screen', opacity: f,
            background: `radial-gradient(circle, rgba(255,214,160,0.42) 0%, rgba(255,180,110,0.16) 38%, rgba(0,0,0,0) 70%)`}} />
        </React.Fragment>
      );
    }
    // a lit window: a slow twinkle; about one in four goes dark for a few seconds and comes back
    const w = ((l.w ?? 0.6) / 100) * BW;
    const h = ((l.h ?? 0.6) / 100) * BH;
    const tw = vnoise(secs * 0.6, seed + i * 3.3);
    const offs = hash01(seed + i * 5.1) < 0.25 ? Math.max(0, Math.min(1, (vnoise(secs * 0.35 + i, seed + 17) - 0.62) * 6)) : 0;
    return (
      <React.Fragment key={i}>
        {offs > 0 ? (
          <div style={{position: 'absolute', left: x - w * 0.65, top: y - h * 0.65, width: w * 1.3, height: h * 1.3, borderRadius: 2 * u,
            background: mix(st.base, '#000000', 0.2), opacity: 0.72 * offs}} />
        ) : null}
        <div style={{position: 'absolute', left: x - r, top: y - r, width: 2 * r, height: 2 * r, mixBlendMode: 'screen', opacity: (0.25 + 0.45 * tw) * (1 - offs),
          background: `radial-gradient(circle, rgba(255,196,120,0.38) 0%, rgba(255,170,90,0.1) 40%, rgba(0,0,0,0) 70%)`}} />
      </React.Fragment>
    );
  };
  const near = layers[layers.length - 1];
  const mask = inWorld ? 'linear-gradient(90deg, transparent 0, #000 3.5%, #000 96.5%, transparent 100%)' : undefined;
  return (
    <AbsoluteFill data-carry="plate" style={{overflow: inWorld ? 'visible' : 'hidden'}}>
      <div style={{position: 'absolute', left: `${-pad * 100}%`, right: `${-pad * 100}%`, top: `${-pad * 100}%`, bottom: `${-pad * 100}%`,
        backgroundColor: st.base, overflow: 'hidden', WebkitMaskImage: mask, maskImage: mask}}>
        <div style={{position: 'absolute', inset: 0}}>
          {layers.map((l, k) => (
            <AbsoluteFill key={k} style={layerStyle(l.depth)}>
              <Img src={resolveSrc(l.src)} style={{width: '100%', height: '100%', objectFit: 'cover', objectPosition: `${fx}% ${fy}%`,
                filter: `saturate(${1 - 0.12 * g}) contrast(${1 + 0.04 * g})`}} />
              {lights.map((li, i) => ((li.layer ?? 0) === k || (li.layer !== undefined && li.layer >= layers.length && k === layers.length - 1) ? lit(li, i) : null))}
            </AbsoluteFill>
          ))}
          {motes ? (
            <AbsoluteFill style={layerStyle(near.depth)}>
              <Motes seed={seed} lamps={lamps} secs={secs} width={BW} height={BH} />
            </AbsoluteFill>
          ) : null}
          {/* the stage grade, as on the flat plate */}
          <AbsoluteFill style={{background: st.base, mixBlendMode: 'soft-light', opacity: 0.35 * g}} />
          <AbsoluteFill style={{background: `linear-gradient(180deg, ${alpha(st.secondary, 0.05 * g)} 0%, ${alpha(st.base, 0)} 40%, ${alpha(st.base, 0.25 * g)} 100%)`}} />
          <AbsoluteFill style={{background: `radial-gradient(ellipse 80% 78% at 50% 46%, ${alpha(mix(st.base, '#000000', 0.4), 0)} 55%, ${alpha(mix(st.base, '#000000', 0.4), 0.6 * g)} 100%)`}} />
        </div>
      </div>
      {props.caption ? (
        <div style={{position: 'absolute', left: 40 * u, bottom: 74 * u}}>
          <Pill text={props.caption} tone="ink" size={26} enter={capIn} />
        </div>
      ) : null}
      {texture ? null : <FastGrain opacity={st.grain} />}
    </AbsoluteFill>
  );
};

/** Dust motes turning in the lamp light (or, with no lamp, a few drifting across the room). */
const Motes: React.FC<{seed: number; lamps: PlateLight[]; secs: number; width: number; height: number}> = ({seed, lamps, secs, width, height}) => {
  const {u} = useTheme();
  const n = 46;
  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      {Array.from({length: n}).map((_, i) => {
        const h = (k: number) => hash01(seed * 17 + i * 9.7 + k);
        const lamp = lamps.length ? lamps[i % lamps.length] : null;
        const r = lamp ? ((lamp.r ?? 4) / 100) * width : width * 0.5;
        const cx = lamp ? (lamp.x / 100) * width : width / 2;
        const cy = lamp ? (lamp.y / 100) * height : height / 2;
        // a cone under the lamp: wider as it falls
        const spanY = lamp ? r * 5 : height;
        const yy = ((h(1) * spanY - secs * (5 + h(2) * 9) * u) % spanY + spanY) % spanY;
        const depthIn = yy / spanY;
        const halfW = lamp ? r * (0.6 + 1.8 * depthIn) : width / 2;
        const x = cx + (h(3) * 2 - 1) * halfW + Math.sin(secs * (0.25 + h(4) * 0.3) + h(5) * 6) * 14 * u;
        const y = (lamp ? cy + r * 0.3 : 0) + yy;
        const inLight = lamp ? Math.max(0, 1 - Math.abs(x - cx) / (halfW + 1)) : 0.4;
        const big = h(6) > 0.85;
        const size = (big ? 4 + h(7) * 3 : 1.3 + h(7) * 2.2) * u;
        const tw = 0.6 + 0.4 * Math.sin(secs * (1.5 + h(8) * 2) + h(9) * 6);
        return (
          <div key={i} style={{position: 'absolute', left: x, top: y, width: size, height: size, borderRadius: '50%', background: '#FFE6C4',
            opacity: (big ? 0.18 : 0.55) * inLight * tw, filter: big ? `blur(${2 * u}px)` : undefined, boxShadow: big ? undefined : `0 0 ${3 * u}px rgba(255,220,170,0.6)`}} />
        );
      })}
    </AbsoluteFill>
  );
};
