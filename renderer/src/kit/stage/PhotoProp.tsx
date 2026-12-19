import React from 'react';
import {arrive, useArrival} from '../../motion/context';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {alpha, easeOut, progress} from '../common';
import {StageTheme, useStage, useTheme} from '../theme';
import {mix} from './tokens';
import {useWorld} from '../worlds/active';
import {FramedPhoto, Label, Pill, PillTone, Treatment, useLand} from './parts';
import {StageBackdrop, seedOf} from './Stage';

export type PhotoPropProps = {
  src: string;
  style?: 'polaroid' | 'print';
  aspect?: 'landscape' | 'portrait' | 'square';
  rotate?: number;
  side?: 'left' | 'right' | 'center';
  title?: string;
  subtitle?: string;
  caption?: string;
  pill?: string;
  pill_tone?: PillTone;
  treatment?: Treatment;
  focus_x?: number;
  focus_y?: number;
  ghost?: string;
};

const ASPECT = {landscape: 0.75, portrait: 1.25, square: 1};

/**
 * v2.5 PhotoProp: a real photo as a print or polaroid laid on the Stage at a slight angle, with a contact
 * and cast shadow. The home for photos that cannot carry a full frame: low resolution, portrait
 * orientation, or only loosely literal. With `side` left/right the other half carries a serif title and a
 * tracked-caps subtitle; `caption` is written on the polaroid's strip; `pill` tags the picture.
 */
export const PhotoProp: React.FC<{props: PhotoPropProps; duration: number}> = ({props, duration}) => (
  <StageTheme force>
    <PropInner props={props} duration={duration} />
  </StageTheme>
);

const PropInner: React.FC<{props: PhotoPropProps; duration: number}> = ({props, duration}) => {
  const st = useStage();
  const world = useWorld();
  const {u, captionSafe} = useTheme();
  const frame = useCurrentFrame();
  const arr = useArrival();
  const side = props.side ?? (props.title ? 'left' : 'center');
  const polaroid = (props.style ?? 'polaroid') === 'polaroid';
  const ratio = ASPECT[props.aspect ?? 'landscape'];
  const floor = captionSafe ? 860 : 1010;
  const maxH = (side === 'center' ? floor - 230 : floor - 200) - (polaroid ? 110 : 0);
  const maxW = side === 'center' ? 1100 : 820;
  let w = maxW;
  let h = w * ratio;
  if (h > maxH) {
    h = maxH;
    w = h / ratio;
  }
  const mat = polaroid ? 24 : 14;
  const bottom = polaroid ? (props.caption ? 116 : 90) : mat;
  const boxW = w + 2 * mat;
  const boxH = h + mat + bottom;
  const cx = side === 'left' ? 620 : side === 'right' ? 1300 : 960;
  const cy = (Math.min(1080, floor + 60)) / 2 + (props.pill && side === 'center' ? 30 : 0);
  const rot = props.rotate ?? (side === 'right' ? 3 : -3);
  const p = progress(frame, arrive(0, arr), 13, easeOut);
  const drift = interpolate(frame, [0, Math.max(1, duration)], [0, rot > 0 ? 0.5 : -0.5]);
  const titleIn = useLand(6, 12);
  const subIn = useLand(10, 12);
  const pillIn = useLand(12, 10);
  return (
    <StageBackdrop duration={duration} ghost={props.ghost} seed={seedOf(props.src)} light={{x: (cx / 1920) * 100, y: 44}}>
      {/* a print on one side is set on a third, the other side for its words (geometry balance) */}
      {side !== 'center' ? <div data-balance="thirds" style={{display: 'none'}} /> : null}
      <AbsoluteFill>
        <div
          style={{
            position: 'absolute',
            left: (cx - boxW / 2) * u,
            top: (cy - boxH / 2) * u,
            // never an empty stage on the cut frame (QC: a black frame at the segment join): it fades up from 40%
            opacity: Math.min(1, 0.4 + p * 1.6),
            transform: `rotate(${rot + drift + (1 - p) * 4}deg) scale(${1.07 - 0.07 * p})`,
          }}
        >
          <FramedPhoto slotName="photo" src={props.src} w={w} h={h} mat={mat} bottomMat={bottom} treatment={props.treatment ?? 'color'}
            focus={{x: props.focus_x ?? 50, y: props.focus_y ?? 45}} duration={duration} matColor={polaroid ? mix(world.paper, '#FFFFFF', 0.45) : st.paper ?? st.secondary}
            shadow={0.6 + 0.6 * p} push={[1.0, 1.05]}>
            {polaroid && props.caption ? (
              <div style={{position: 'absolute', left: mat * u, right: mat * u, bottom: 22 * u, textAlign: 'center',
                fontFamily: st.serif, fontStyle: 'italic', fontSize: 40 * u, color: mix(world.ink, '#1F2B5C', 0.35), whiteSpace: 'nowrap', overflow: 'hidden'}}>
                {props.caption}
              </div>
            ) : null}
          </FramedPhoto>
          {props.pill && side === 'center' ? (
            <div style={{position: 'absolute', left: 0, right: 0, top: -30 * u, display: 'flex', justifyContent: 'center'}}>
              <Pill text={props.pill} tone={props.pill_tone ?? 'accent'} size={32} enter={pillIn} style={{transform: `rotate(${-rot}deg)`}} />
            </div>
          ) : null}
        </div>
        {side !== 'center' && (props.title || props.subtitle || props.pill) ? (
          <div
            style={{
              position: 'absolute',
              ...(side === 'left' ? {left: 1150 * u, right: 90 * u, textAlign: 'right'} : {left: 90 * u, right: 1150 * u, textAlign: 'left'}),
              top: (cy - 120) * u,
            }}
          >
            {props.pill ? <Pill text={props.pill} tone={props.pill_tone ?? 'accent'} size={28} enter={pillIn} style={{marginBottom: 26 * u}} /> : null}
            {props.title ? (
              <div data-carry="title" style={{fontFamily: st.serif, fontWeight: 500, fontSize: 96 * u, lineHeight: 1.0, color: st.secondary, opacity: titleIn,
                transform: `translateY(${(1 - titleIn) * 14 * u}px)`, letterSpacing: '-0.01em', textWrap: 'balance'}}>
                {props.title}
              </div>
            ) : null}
            {props.subtitle ? (
              <Label size={22} color={alpha(st.secondary, 0.72)} style={{marginTop: 22 * u, opacity: subIn}} tracking={0.24}>
                {props.subtitle}
              </Label>
            ) : null}
          </div>
        ) : null}
      </AbsoluteFill>
    </StageBackdrop>
  );
};
