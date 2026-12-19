import React from 'react';
import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {alpha, cutFloor, easeOut, progress, str} from '../common';
import {revealFrames, useSync} from '../sync';
import {StageTheme, useStage, useTheme} from '../theme';
import {FramedPhoto, Label, Pill, PillTone, Treatment, useLand} from './parts';
import {StageBackdrop, seedOf} from './Stage';
import {useCarryArrival, arrive, useArrival} from '../../motion/context';
import {mix} from './tokens';

export type StagePill = {text: string; tone?: PillTone};

export type PortraitFrameProps = {
  src: string;
  name: string;
  role?: string;
  treatment?: Treatment;
  setting?: 'stage' | 'wall';
  position?: 'left' | 'center' | 'right';
  size?: 'small' | 'medium' | 'large';
  focus_x?: number;
  focus_y?: number;
  pills?: Array<StagePill | string>;
  badge?: string;
  plaque?: string;
  ghost?: string;
};

export const PORTRAIT_H = {small: 380, medium: 520, large: 640};

export const pillOf = (p: StagePill | string): StagePill => (typeof p === 'string' ? {text: p} : {text: str(p?.text), tone: p?.tone});

/**
 * v2.5 PortraitFrame: a real portrait placed as an object on the Stage. The photo gets the house treatment
 * (B&W by default; duotone for weak archive prints; `none` when rights forbid grading), a cream mat and a
 * cast shadow, and its nameplate: the name in the serif, the role in tracked caps. `setting: "wall"` hangs
 * it on a lit wall in a brass-edged frame with an engraved plaque. Pills (facts about the person) reveal
 * one by one, on `reveal` syncs targeted 0, 1, 2 when given.
 */
export const PortraitFrame: React.FC<{props: PortraitFrameProps; duration: number}> = ({props, duration}) => (
  <StageTheme force>
    <PortraitInner props={props} duration={duration} />
  </StageTheme>
);

const PortraitInner: React.FC<{props: PortraitFrameProps; duration: number}> = ({props, duration}) => {
  const st = useStage();
  const {u, captionSafe} = useTheme();
  const frame = useCurrentFrame();
  const arr = useArrival();
  const sync = useSync();
  const wall = props.setting === 'wall';
  const pos = props.position ?? 'center';
  const h = PORTRAIT_H[props.size ?? (wall ? 'large' : 'medium')];
  const w = Math.round(h * 0.8);
  const cx = pos === 'left' ? 520 : pos === 'right' ? 1400 : 960;
  const pills = (props.pills ?? []).slice(0, 3).map(pillOf);
  const nameBlock = wall ? 90 : 130 + (props.role ? 30 : 0);
  const pillBlock = pills.length || props.badge ? 90 : 0;
  const total = h + 24 + nameBlock + pillBlock;
  const floor = captionSafe ? 860 : 1000;
  const top = Math.max(70, (Math.min(1080, floor + 80) - total) / 2 - (wall ? 10 : 0));
  // v2.6: a portrait carried in (a roster face flying up into the frame) is already in place when it lands
  // the cut floor: the photo, the name and the role are on the cut frame (ep01 s02 cut on a fading print with no
  // name); they settle from there. The pills are the emphasis and still land one by one.
  const photoIn = useCarryArrival('portrait') !== undefined ? 1 : cutFloor(progress(frame, arrive(0, arr), 14, easeOut));
  const landName = useLand(2, 12);
  const landRole = useLand(4, 12);
  const nameIn = cutFloor(landName);
  const roleIn = cutFloor(landRole);
  const pillAt = revealFrames(pills.map((_, i) => arrive(16 + i * 7, arr)), pills.map((_, i) => sync.targetFrame('reveal', i)));
  const focus = {x: props.focus_x ?? 50, y: props.focus_y ?? 30};
  const brass = `linear-gradient(135deg, ${mix(st.accent, '#FFFFFF', 0.25)} 0%, ${st.accent} 30%, ${st.accentDeep} 62%, ${mix(st.accent, '#FFFFFF', 0.15)} 100%)`;
  const plaque = props.plaque ?? [props.name, props.role].filter(Boolean).join(' · ');

  return (
    <StageBackdrop duration={duration} ghost={props.ghost} seed={seedOf(props.name)} light={{x: (cx / 1920) * 100, y: wall ? 30 : 38}}>
      {wall ? <Wall cx={cx} top={top} h={h} /> : null}
      <AbsoluteFill>
        <div
          style={{
            position: 'absolute',
            left: (cx - w / 2 - 12) * u,
            top: top * u,
            opacity: photoIn,
            transform: `translateY(${(1 - photoIn) * 24 * u}px) scale(${0.97 + 0.03 * photoIn})`,
          }}
        >
          {wall ? (
            // brass-edged frame: an outer gradient moulding around the cream mat
            <div style={{padding: 16 * u, background: brass, boxShadow: `0 ${30 * u}px ${60 * u}px rgba(0,0,0,0.6), 0 ${4 * u}px ${6 * u}px rgba(0,0,0,0.5)`}}>
              <div style={{padding: 4 * u, background: mix(st.base, '#000000', 0.4)}}>
                <FramedPhoto slotName="portrait" src={props.src} w={w} h={h} mat={22} treatment={props.treatment ?? 'bw'} focus={focus} duration={duration} shadow={0.4} push={[1.0, 1.04]} />
              </div>
            </div>
          ) : (
            <FramedPhoto slotName="portrait" src={props.src} w={w} h={h} mat={12} treatment={props.treatment ?? 'bw'} focus={focus} duration={duration} push={[1.0, 1.04]} />
          )}
        </div>
        {wall ? (
          <div
            style={{
              position: 'absolute',
              left: (cx - 330) * u,
              width: 660 * u,
              top: (top + h + 44 + 38 + 30) * u,
              display: 'flex',
              justifyContent: 'center',
              opacity: nameIn,
            }}
          >
            <div style={{background: brass, padding: `${12 * u}px ${28 * u}px`, boxShadow: `0 ${8 * u}px ${18 * u}px rgba(0,0,0,0.55), inset 0 ${1 * u}px 0 rgba(255,255,255,0.35)`}}>
              <Label size={22} color={mix(st.base, '#000000', 0.2)} tracking={0.24} style={{textShadow: `0 ${1 * u}px 0 rgba(255,255,255,0.3)`, whiteSpace: 'nowrap'}}>
                {plaque}
              </Label>
            </div>
          </div>
        ) : (
          <div style={{position: 'absolute', left: (cx - 500) * u, width: 1000 * u, top: (top + h + 24 + 30) * u, textAlign: 'center'}}>
            <div data-carry="name" style={{fontFamily: st.serif, fontWeight: 500, fontSize: 60 * u, lineHeight: 1.05, color: st.secondary, opacity: nameIn,
              transform: `translateY(${(1 - nameIn) * 12 * u}px)`, letterSpacing: '-0.005em'}}>
              {props.name}
            </div>
            {props.role ? (
              <Label size={24} color={alpha(st.secondary, 0.74)} style={{marginTop: 12 * u, opacity: roleIn}}>
                {props.role}
              </Label>
            ) : null}
          </div>
        )}
        {pills.length || props.badge ? (
          <div
            style={{
              position: 'absolute',
              left: (cx - 700) * u,
              width: 1400 * u,
              top: (top + h + 24 + nameBlock + (wall ? 50 : 26)) * u,
              display: 'flex',
              justifyContent: 'center',
              gap: 18 * u,
            }}
          >
            {props.badge ? <Pill text={props.badge} tone="paper" size={30} enter={landRole} /> : null}
            {pills.map((p, i) => (
              <Pill key={i} text={p.text} tone={p.tone ?? (i === pills.length - 1 ? 'accent' : 'paper')} size={30} enter={progress(frame, pillAt[i], 9, easeOut)} />
            ))}
          </div>
        ) : null}
      </AbsoluteFill>
    </StageBackdrop>
  );
};

/** The wall: a lit plaster field with a picture light over the frame and a dark wainscot below. */
const Wall: React.FC<{cx: number; top: number; h: number}> = ({cx, top, h}) => {
  const st = useStage();
  const {u} = useTheme();
  const rail = Math.min(1000, top + h + 230);
  return (
    <AbsoluteFill>
      {/* picture-light pool */}
      <AbsoluteFill style={{background: `radial-gradient(ellipse 26% 52% at ${(cx / 1920) * 100}% ${((top - 10) / 1080) * 100}%, ${alpha(st.secondary, 0.16)} 0%, ${alpha(st.secondary, 0.05)} 45%, ${alpha(st.secondary, 0)} 75%)`}} />
      {/* the lamp */}
      <div style={{position: 'absolute', left: (cx - 110) * u, top: (top - 40) * u, width: 220 * u, height: 14 * u, borderRadius: 7 * u,
        background: `linear-gradient(180deg, ${mix(st.accent, '#FFFFFF', 0.2)}, ${st.accentDeep})`, boxShadow: `0 ${14 * u}px ${30 * u}px ${alpha(st.secondary, 0.25)}`}} />
      {/* wainscot */}
      <div style={{position: 'absolute', left: 0, right: 0, top: rail * u, bottom: 0, background: `linear-gradient(180deg, ${mix(st.base, '#000000', 0.25)}, ${mix(st.base, '#000000', 0.5)})`}} />
      <div style={{position: 'absolute', left: 0, right: 0, top: (rail - 6) * u, height: 8 * u, background: mix(st.base, st.secondary, 0.12), boxShadow: `0 ${4 * u}px ${10 * u}px rgba(0,0,0,0.5)`}} />
      {Array.from({length: 7}).map((_, i) => (
        <div key={i} style={{position: 'absolute', top: (rail + 40) * u, bottom: 40 * u, left: (40 + i * 270) * u, width: 230 * u,
          border: `${1.5 * u}px solid ${alpha(st.secondary, 0.05)}`, boxShadow: `inset 0 ${2 * u}px ${8 * u}px rgba(0,0,0,0.35)`}} />
      ))}
    </AbsoluteFill>
  );
};
