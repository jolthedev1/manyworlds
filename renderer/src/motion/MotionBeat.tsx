// v2.6 motion continuity: the beat renderer for anything that uses the v2.6 motion fields (a world member, a
// carry, the push / slide / iris transitions, or a cut out of a world). Plans without them never reach this
// file: they render through the v1 Beat, unchanged.
//
// The incoming transition is drawn within this beat's own first N frames, with the previous beat's picture
// continuing underneath (its local time runs past its end), exactly like the v1 crossfade and whip.
import React, {useRef} from 'react';
import {AbsoluteFill, Easing, Freeze, Sequence, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {BeatVisual} from '../beats/BeatVisual';
import {useSafeId} from '../kit/common';
import {useStage, useTheme} from '../kit/theme';
import {alpha} from '../kit/common';
import {mix} from '../kit/stage/tokens';
import {RenderBeat} from '../types';
import {CarryFlight, carryCuts} from './carry';
import {ArrivalProvider, CarryRoleProvider, WorldSceneProvider, useMotion} from './context';
import {IrisOrigin, irisOriginOf} from './iris';
import {WorldBackdrop} from './WorldBackdrop';
import {PAN_EASE, Vec, WorldMember, camAt, camVel} from './world';

/** House transition lengths in frames at 30 fps (scaled for other rates). */
export const MOTION_FRAMES: Record<string, number> = {
  hard_cut: 0,
  crossfade: 12,
  dip_to_black: 9,
  whip: 10,
  push: 22,
  slide: 16,
  iris: 18,
};
export const NEW_TRANSITIONS = new Set(['push', 'slide', 'iris']);

const clampX = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;
const scaleFrames = (frames: number, fps: number) => Math.max(2, Math.round((frames * fps) / 30));
const contiguous = (a: RenderBeat | undefined, b: RenderBeat) => Boolean(a && a.start_frame + a.duration_frames === b.start_frame);

/** Does this beat need the v2.6 renderer? (false for every plan without the v2.6 motion fields) */
export const needsMotion = (beat: RenderBeat, prev: RenderBeat | undefined, worlds: Map<string, WorldMember>, houseMotion = false): boolean =>
  worlds.has(beat.id) || Boolean(beat.carry) || beat.transition_frames != null || NEW_TRANSITIONS.has(beat.transition_in ?? '') ||
  Boolean(prev && contiguous(prev, beat) && worlds.has(prev.id)) ||
  // v2.7: with house motion on, every real transition goes through here so its scene arrives composed
  (houseMotion && (beat.transition_in ?? 'hard_cut') !== 'hard_cut');

/** Previous beat's picture continuing past its end (local time = its duration + our frame). */
const PrevTail: React.FC<{prev: RenderBeat}> = ({prev}) => (
  <Sequence from={-prev.duration_frames} layout="none">
    <BeatVisual beat={prev} />
  </Sequence>
);

/** Blur along a direction (SVG; CSS blur is only isotropic). */
const DirBlur: React.FC<{id: string; v: Vec}> = ({id, v}) => {
  const f = (x: number) => Math.min(15, Math.max(0, Math.abs(x) - 4) * 0.13);
  return (
    <svg width="0" height="0" style={{position: 'absolute'}}>
      <filter id={id} x="-5%" y="-5%" width="110%" height="110%" colorInterpolationFilters="sRGB">
        <feGaussianBlur stdDeviation={`${f(v.x).toFixed(2)} ${f(v.y).toFixed(2)}`} />
      </filter>
    </svg>
  );
};
const blurs = (v: Vec) => Math.max(Math.abs(v.x), Math.abs(v.y)) > 4.5;

/** One scene of a world at camera `cam`: its objects, offset by its place on the set (and blurred while panning). */
const WorldScene: React.FC<{off: Vec; vel: Vec; children: React.ReactNode}> = ({off, vel, children}) => {
  const id = useSafeId('wblur');
  const b = blurs(vel);
  return (
    <AbsoluteFill style={{transform: `translate(${off.x}px, ${off.y}px)`}}>
      {b ? <DirBlur id={id} v={vel} /> : null}
      <AbsoluteFill style={{filter: b ? `url(#${id})` : undefined}}>
        <WorldSceneProvider>{children}</WorldSceneProvider>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/** A plate in a world overhangs its slot a little (so the camera's drift never shows its edge); its overhang is
 *  on screen while a neighbouring scene holds, so the neighbour is drawn whenever it is in view, frozen at its
 *  first frame (the next scene) or continuing past its end (the previous one). Without this the overhang would
 *  pop in and out at the pan's first and last frames. */
const overhangs = (b: RenderBeat | undefined): boolean => b?.kind === 'graphic' && b.graphic?.component === 'illustration_plate';
const Neighbours: React.FC<{member: WorldMember; cam: Vec; g: number; skip?: number}> = ({member, cam, g, skip}) => {
  const {width, height} = useVideoConfig();
  const {group, index} = member;
  const out: React.ReactNode[] = [];
  for (const j of [index - 1, index + 1]) {
    const b = group.beats[j];
    if (j === skip || !overhangs(b)) continue;
    const off = {x: group.P[j].x - cam.x, y: group.P[j].y - cam.y};
    if (Math.abs(off.x) >= width * 1.08 || Math.abs(off.y) >= height * 1.08) continue;
    out.push(
      <WorldScene key={b.id} off={off} vel={camVel(group, g)}>
        {j < index ? <PrevTail prev={b} /> : <Freeze frame={0}><BeatVisual beat={b} /></Freeze>}
      </WorldScene>,
    );
  }
  return out.length ? <AbsoluteFill data-neighbour="">{out}</AbsoluteFill> : null;
};

/** A scene alone, in its world when it has one (used for a scene entering or leaving a world through a cut). */
const Scene: React.FC<{beat: RenderBeat; member?: WorldMember; tail?: boolean; g: number}> = ({beat, member, tail, g}) => {
  const visual = tail ? <PrevTail prev={beat} /> : <BeatVisual beat={beat} />;
  if (!member) return visual;
  const cam = camAt(member.group, g);
  const P = member.group.P[member.index];
  return (
    <AbsoluteFill style={{overflow: 'hidden'}}>
      <WorldBackdrop group={member.group} cam={cam} g={g} />
      {tail ? null : <Neighbours member={member} cam={cam} g={g} />}
      <WorldScene off={{x: P.x - cam.x, y: P.y - cam.y}} vel={camVel(member.group, g)}>
        {visual}
      </WorldScene>
    </AbsoluteFill>
  );
};

export const MotionBeat: React.FC<{beat: RenderBeat; prev?: RenderBeat; next?: RenderBeat}> = ({beat, prev, next}) => {
  const {fps, width, height} = useVideoConfig();
  const frame = useCurrentFrame();
  const {motion, worlds} = useMotion();
  const {texture, stage} = useTheme();
  const st = useStage();
  const blurId = useSafeId('mblur');
  const outRef = useRef<HTMLDivElement>(null);
  const inRef = useRef<HTMLDivElement>(null);
  const d = beat.duration_frames;
  const g = beat.start_frame + frame;
  const member = worlds.get(beat.id);
  const tailBeat = contiguous(prev, beat) ? prev : undefined;
  const tailMember = tailBeat ? worlds.get(tailBeat.id) : undefined;
  const sameWorld = Boolean(member && tailMember && tailMember.group === member.group);
  // a figure carried into a different figure is a cut (carryCuts): no cross-dissolve of two numbers
  const carry = beat.carry && tailBeat && !carryCuts(tailBeat, beat) ? beat.carry : null;
  let kind = sameWorld ? 'push' : carryCuts(tailBeat, beat) ? 'hard_cut' : beat.transition_in ?? 'hard_cut';
  if (!(kind in MOTION_FRAMES)) kind = 'hard_cut';
  const reveal = carry?.reveal ?? 'auto';
  if (carry && kind === 'hard_cut' && reveal === 'auto') kind = 'crossfade';

  // length of the transition
  let n: number;
  if (sameWorld && member) n = member.group.pan[member.index];
  else if (carry) n = scaleFrames(carry.frames ?? beat.transition_frames ?? Math.max(MOTION_FRAMES[kind], motion?.carryFrames ?? 20), fps);
  else n = scaleFrames(beat.transition_frames ?? MOTION_FRAMES[kind], fps);
  n = Math.max(2, Math.min(n, d - 1));
  const active = Boolean(tailBeat) && frame < n && (kind !== 'hard_cut' || Boolean(carry));
  const t = active ? frame / n : 1;

  // a following dip_to_black: this picture fades out over its last frames
  const dip = scaleFrames(MOTION_FRAMES.dip_to_black, fps);
  const dipOut = next && next.transition_in === 'dip_to_black' ? interpolate(frame, [d - dip, d], [1, 0], {...clampX, easing: Easing.in(Easing.quad)}) : 1;

  const role = carry ? {target: carry.target, arrival: n} : null;
  // v2.7: a scene seen while a transition runs arrives already composed (see ArrivalProvider)
  const arrival = tailBeat && (kind !== 'hard_cut' || carry) ? n : 0;
  const incomingVisual = <ArrivalProvider frames={arrival}><BeatVisual beat={beat} /></ArrivalProvider>;

  // ---------------------------------------------------------------- a pan inside one world
  if (sameWorld && member && tailMember && tailBeat) {
    const cam = camAt(member.group, g);
    const vel = camVel(member.group, g);
    const P = member.group.P[member.index];
    const Q = member.group.P[tailMember.index];
    return (
      <AbsoluteFill style={{overflow: 'hidden', opacity: dipOut}}>
        <WorldBackdrop group={member.group} cam={cam} g={g} />
        <Neighbours member={member} cam={cam} g={g} skip={active ? tailMember.index : undefined} />
        {active ? (
          <div ref={outRef} style={{position: 'absolute', inset: 0, opacity: carry && reveal === 'cut' ? 0 : 1}}>
            <WorldScene off={{x: Q.x - cam.x, y: Q.y - cam.y}} vel={vel}>
              <PrevTail prev={tailBeat} />
            </WorldScene>
          </div>
        ) : null}
        <div ref={inRef} style={{position: 'absolute', inset: 0}}>
          <WorldScene off={{x: P.x - cam.x, y: P.y - cam.y}} vel={vel}>
            <CarryRoleProvider role={role}>{incomingVisual}</CarryRoleProvider>
          </WorldScene>
        </div>
        {carry ? <CarryFlight carry={{...carry, reveal: reveal === 'expand' ? 'auto' : reveal}} t={t} frame={frame} outRef={outRef} inRef={inRef} /> : null}
      </AbsoluteFill>
    );
  }

  // ---------------------------------------------------------------- a cut between two pictures
  const incoming = member ? (
    <CarryRoleProvider role={role}>
      <ArrivalProvider frames={arrival}><Scene beat={beat} member={member} g={g} /></ArrivalProvider>
    </CarryRoleProvider>
  ) : (
    <CarryRoleProvider role={role}>{incomingVisual}</CarryRoleProvider>
  );
  const outgoing = tailBeat && active ? <Scene beat={tailBeat} member={tailMember} tail g={g} /> : null;

  let outStyle: React.CSSProperties = {};
  let inStyle: React.CSSProperties = {};
  let between: React.ReactNode = null;
  let blurAmt = 0;
  const motionBlur = texture ? texture.motion_blur : true;
  if (active) {
    if (carry && reveal === 'expand') {
      // the flight clips the incoming scene to a box opening out of the carried element
    } else if (carry && reveal === 'cut') {
      outStyle = {opacity: 0};
    } else if (kind === 'crossfade') {
      inStyle = {opacity: interpolate(t, carry ? [0.12, 0.7] : [0, 1], [0, 1], {...clampX, easing: Easing.inOut(Easing.sin)})};
    } else if (kind === 'dip_to_black') {
      outStyle = {opacity: 0};
      inStyle = {opacity: interpolate(t, [0, 1], [0, 1], {...clampX, easing: Easing.out(Easing.quad)})};
    } else if (kind === 'whip' || kind === 'push') {
      const ease = kind === 'whip' ? Easing.bezier(0.2, 0.7, 0.2, 1) : PAN_EASE;
      const e = ease(t);
      const e2 = ease(Math.min(1, t + 1 / n));
      blurAmt = motionBlur ? Math.min(kind === 'whip' ? 90 : 40, (e2 - e) * width * (kind === 'whip' ? 0.5 : 0.22)) : 0;
      outStyle = {transform: `translateX(${-e * 100}%)`};
      inStyle = {transform: `translateX(${(1 - e) * 100}%)`};
    } else if (kind === 'slide') {
      // a sheet laid over the last one: it slides up from below with a slight settle, the old scene sinks back
      const e = Easing.bezier(0.25, 0.85, 0.3, 1)(t);
      outStyle = {transform: `translateY(${-e * 7}%) scale(${1 - 0.04 * e})`, filter: `brightness(${1 - 0.45 * e})`};
      inStyle = {
        transform: `translateY(${(1 - e) * 104}%) rotate(${(1 - e) * -1.4}deg)`,
        boxShadow: `0 ${-18 * (1 - e * 0.6)}px ${60}px rgba(0,0,0,${0.55 * (1 - e)})`,
        transformOrigin: '30% 0%',
      };
    } else if (kind === 'iris') {
      // a ring of the accent opens from the outgoing scene's accent element (v2.7; the frame centre when it has
      // none): first the accent disc, then the next scene inside it. The origin is measured in the DOM by
      // IrisOrigin, which rewrites both clip paths each frame; the values below are its centre fallback.
      const cx = width / 2;
      const cy = height * 0.46;
      const R = Math.hypot(Math.max(cx, width - cx), Math.max(cy, height - cy)) * 1.02;
      const r1 = R * Easing.bezier(0.55, 0, 0.3, 1)(Math.min(1, t / 0.72));
      const r2 = R * Easing.bezier(0.5, 0, 0.25, 1)(Math.max(0, (t - 0.2) / 0.8));
      const accent = stage || st ? st.accentDeep : '#A24F10';
      between = (
        <AbsoluteFill data-iris-disc="" style={{clipPath: `circle(${r1}px at ${cx}px ${cy}px)`,
          background: `radial-gradient(ellipse 60% 60% at 50% 46%, ${mix(accent, st.accent, 0.5)} 0%, ${accent} 70%)`}}>
          <AbsoluteFill style={{background: `radial-gradient(circle ${r1}px at ${cx}px ${cy}px, ${alpha('#000000', 0)} 80%, ${alpha('#000000', 0.25)} 100%)`}} />
        </AbsoluteFill>
      );
      inStyle = {clipPath: `circle(${r2}px at ${cx}px ${cy}px)`};
    }
  }
  const blurred = blurAmt > 0.5;
  const filterOf = (s: React.CSSProperties) =>
    blurred ? `url(#${blurId})${s.filter ? ` ${s.filter}` : ''}` : (s.filter as string | undefined);
  return (
    <AbsoluteFill style={{overflow: 'hidden', backgroundColor: kind === 'dip_to_black' || kind === 'whip' || kind === 'slide' ? '#000' : undefined}}>
      {blurred ? (
        <svg width="0" height="0" style={{position: 'absolute'}}>
          <filter id={blurId} x="-10%" y="0" width="120%" height="100%" colorInterpolationFilters="sRGB">
            <feGaussianBlur stdDeviation={`${blurAmt.toFixed(2)} 0`} />
          </filter>
        </svg>
      ) : null}
      {outgoing ? (
        <div ref={outRef} style={{position: 'absolute', inset: 0, ...outStyle, filter: filterOf(outStyle)}}>
          {outgoing}
        </div>
      ) : null}
      {between}
      <div ref={inRef} style={{position: 'absolute', inset: 0, ...inStyle, filter: filterOf(inStyle), opacity: (Number(inStyle.opacity ?? 1)) * dipOut}}>
        {incoming}
      </div>
      {carry ? <CarryFlight carry={carry} t={t} frame={frame} outRef={outRef} inRef={inRef} clipRef={inRef} /> : null}
      {active && kind === 'iris' ? <IrisOrigin t={t} outRef={outRef} inRef={inRef} width={width} height={height} /> : null}
    </AbsoluteFill>
  );
};
export {irisOriginOf};
