import React from 'react';
import {AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {useSafeId} from '../kit/common';
import {useTheme} from '../kit/theme';
import {RenderCamera} from '../types';

const EASES: Record<string, (t: number) => number> = {
  linear: Easing.linear,
  easeIn: Easing.bezier(0.42, 0, 1, 1),
  easeOut: Easing.bezier(0, 0, 0.58, 1),
  easeInOut: Easing.bezier(0.45, 0, 0.55, 1),
};

const MIN_PAN_SCALE = 1.12;

/** Camera transform at a given frame (pure, so velocity can be sampled for motion blur). */
export const cameraAt = (
  camera: Partial<RenderCamera> | null | undefined,
  duration: number,
  width: number,
  frame: number,
): {scale: number; tx: number} => {
  const move = camera?.move ?? 'static';
  let s0 = Number(camera?.start_scale ?? 1);
  let s1 = Number(camera?.end_scale ?? 1);
  if (!Number.isFinite(s0)) s0 = 1;
  if (!Number.isFinite(s1)) s1 = 1;
  const ease = EASES[camera?.ease ?? 'easeInOut'] ?? EASES.easeInOut;

  if (move === 'push_in' && s1 <= s0) {
    s0 = Math.max(1, s0);
    s1 = s0 + 0.12;
  } else if (move === 'pull_out' && s1 >= s0) {
    s1 = Math.max(1, s1);
    s0 = s1 + 0.12;
  } else if (move === 'pan_left' || move === 'pan_right') {
    s0 = Math.max(s0, MIN_PAN_SCALE);
    s1 = Math.max(s1, MIN_PAN_SCALE);
  } else if (move !== 'push_in' && move !== 'pull_out') {
    s1 = s0; // static, parallax, unknown
  }
  s0 = Math.max(1, s0);
  s1 = Math.max(1, s1);

  const delay = Math.max(0, Math.min(Number(camera?.delay_frames ?? 0) || 0, duration - 2));
  const t = interpolate(frame, [delay, Math.max(delay + 1, duration - 1)], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: ease,
  });
  const scale = s0 + (s1 - s0) * t;
  let tx = 0;
  if (move === 'pan_left' || move === 'pan_right') {
    const maxShift = ((Math.min(s0, s1) - 1) * width) / 2 - 2; // keep 2px safety
    const dir = move === 'pan_left' ? 1 : -1;
    tx = dir * interpolate(t, [0, 1], [-maxShift, maxShift]);
  }
  return {scale, tx};
};

/** Push/pull origin: the picture's subject (v1.7), clamped inside the frame so no edge shows.
 * Pans keep the centre, because their travel is computed from it. */
export const originOf = (camera: Partial<RenderCamera> | null | undefined): string => {
  const move = camera?.move ?? 'static';
  if (move === 'pan_left' || move === 'pan_right') return '50% 50%';
  const c = (v: unknown) => Math.min(0.85, Math.max(0.15, Number.isFinite(Number(v)) ? Number(v) : 0.5));
  return `${(c(camera?.focus_x ?? 0.5) * 100).toFixed(1)}% ${(c(camera?.focus_y ?? 0.5) * 100).toFixed(1)}%`;
};

/** The beat camera's transform at this frame, for content that must stay pinned to the frame (a credit line). */
const CameraNow = React.createContext<{scale: number; tx: number; origin: string} | null>(null);

/** The enclosing beat camera now: its scale, its x shift (output px) and its origin as shares of the frame ({scale:
 *  1} outside a CameraMove). MoneyPipe's camera fade judges its parts under the camera the beat really has. */
export const useBeatCamera = (): {scale: number; tx: number; ox: number; oy: number} => {
  const cam = React.useContext(CameraNow);
  if (!cam) return {scale: 1, tx: 0, ox: 0.5, oy: 0.5};
  const [ox, oy] = cam.origin.split(' ').map((v) => parseFloat(v) / 100);
  return {scale: cam.scale, tx: cam.tx, ox: Number.isFinite(ox) ? ox : 0.5, oy: Number.isFinite(oy) ? oy : 0.5};
};

/** Undoes the enclosing beat camera: its children sit on the frame, not on the moving picture (a map-data credit at
 *  the frame's bottom-left rode a 4.5% push toward the edge and the sheet's border, salad_back u015). A no-op outside
 *  a CameraMove. */
export const FramePinned: React.FC<{children: React.ReactNode}> = ({children}) => {
  const cam = React.useContext(CameraNow);
  if (!cam || (cam.scale === 1 && cam.tx === 0)) return <AbsoluteFill style={{pointerEvents: 'none'}}>{children}</AbsoluteFill>;
  return (
    <AbsoluteFill style={{pointerEvents: 'none', transform: `scale(${1 / cam.scale}) translateX(${-cam.tx}px)`, transformOrigin: cam.origin}}>
      {children}
    </AbsoluteFill>
  );
};

/** Velocity (px/frame) above which camera motion blur starts, and the blur per extra px. */
const BLUR_THRESHOLD = 5;
const BLUR_PER_PX = 0.35;
const BLUR_MAX = 10;

/**
 * Ken Burns style camera on a full-frame layer. Scale is never allowed below 1 and
 * pans never travel further than the scaled overflow, so edges are never visible.
 *   push_in : start_scale -> end_scale (defaults 1.0 -> 1.12 if they are not increasing)
 *   pull_out: start_scale -> end_scale (defaults 1.12 -> 1.0 if they are not decreasing)
 *   pan_left / pan_right: camera travels left / right (content slides right / left)
 *   static / parallax / unknown: held at start_scale
 * v1.1: with texture.motion_blur, fast moves get a velocity-scaled directional blur.
 */
export const CameraMove: React.FC<{
  camera?: Partial<RenderCamera> | null;
  duration: number;
  children: React.ReactNode;
}> = ({camera, duration, children}) => {
  const frame = useCurrentFrame();
  const {width, height} = useVideoConfig();
  const {texture} = useTheme();
  const blurId = useSafeId('camblur');
  const {scale, tx} = cameraAt(camera, duration, width, frame);

  let bx = 0;
  let by = 0;
  if (texture?.motion_blur) {
    const a = cameraAt(camera, duration, width, frame - 0.5);
    const b = cameraAt(camera, duration, width, frame + 0.5);
    const vx = Math.abs(b.tx - a.tx);
    const vz = (Math.abs(b.scale - a.scale) * Math.hypot(width, height)) / 2;
    const f = (v: number) => Math.min(BLUR_MAX, Math.max(0, v - BLUR_THRESHOLD) * BLUR_PER_PX);
    // Zoom smears radially; a cheap stand-in is a soft blur on both axes.
    bx = f(vx + vz * 0.6);
    by = f(vz * 0.6);
  }
  const blurred = bx > 0.3 || by > 0.3;

  return (
    <AbsoluteFill style={{overflow: 'hidden'}}>
      {blurred ? (
        <svg width="0" height="0" style={{position: 'absolute'}}>
          <filter id={blurId} x="-5%" y="-5%" width="110%" height="110%" colorInterpolationFilters="sRGB">
            <feGaussianBlur stdDeviation={`${bx.toFixed(2)} ${by.toFixed(2)}`} edgeMode="duplicate" />
          </filter>
        </svg>
      ) : null}
      <AbsoluteFill
        style={{
          transform: `translateX(${tx}px) scale(${scale})`,
          transformOrigin: originOf(camera),
          willChange: 'transform',
          filter: blurred ? `url(#${blurId})` : undefined,
        }}
      >
        <CameraNow.Provider value={{scale, tx, origin: originOf(camera)}}>{children}</CameraNow.Provider>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/** Deterministic 0..1 hash of a string (for per-beat drift direction). */
const hash01 = (s: string, salt = 0): number => {
  let h = 2166136261 ^ salt;
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619);
  return ((h >>> 0) % 10000) / 10000;
};

/**
 * v1.1 drift: a slow, subtle scale + translate on every still so nothing is ever frozen,
 * even with camera.move "static". Scale 1.03 -> 1.065 over the beat; the translate stays
 * inside the scaled overflow so the edges never show. Direction is seeded by the beat id.
 */
export const StillDrift: React.FC<{seed: string; duration: number; enabled: boolean; children: React.ReactNode}> = ({
  seed,
  duration,
  enabled,
  children,
}) => {
  const frame = useCurrentFrame();
  const {width, height} = useVideoConfig();
  if (!enabled) return <>{children}</>;
  const t = interpolate(frame, [0, Math.max(1, duration)], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const scale = 1.03 + 0.035 * t;
  const ang = hash01(seed) * Math.PI * 2;
  const amp = 0.012; // fraction of the frame
  const dx = Math.cos(ang) * amp * width * (t - 0.5) * 2;
  const dy = Math.sin(ang) * amp * height * 0.6 * (t - 0.5) * 2;
  return (
    <AbsoluteFill style={{transform: `translate(${dx}px, ${dy}px) scale(${scale})`, transformOrigin: '50% 50%'}}>
      {children}
    </AbsoluteFill>
  );
};
