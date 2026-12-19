import React from 'react';
import {arrive, useArrival} from '../../motion/context';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {alpha, cutFloor, easeOut, progress} from '../common';
import {revealFrames, useSync} from '../sync';
import {StageTheme, useStage, useTheme} from '../theme';
import {FramedPhoto, Label, Pill, Treatment} from './parts';
import {StageBackdrop, seedOf} from './Stage';
import {StagePill, pillOf} from './PortraitFrame';

export type RosterPerson = {src: string; name: string; role?: string; highlight?: boolean; focus_x?: number; focus_y?: number};

export type PortraitRosterProps = {
  people: RosterPerson[];
  title?: string;
  pills?: Array<StagePill | string>;
  treatment?: Treatment;
  ghost?: string;
};

/**
 * v2.5 PortraitRoster: 2-6 framed portraits in a row, each with its name (serif) and role (tracked caps),
 * dropping in one after another (or on `reveal` syncs targeted 0..n-1). A `highlight` person keeps full
 * strength and gets an accent rule once everyone is in; the others settle back. Optional title (tracked
 * caps, top) and pills under the row (targets n, n+1 ... for their reveals).
 */
export const PortraitRoster: React.FC<{props: PortraitRosterProps; duration: number}> = ({props, duration}) => (
  <StageTheme force>
    <RosterInner props={props} duration={duration} />
  </StageTheme>
);

const RosterInner: React.FC<{props: PortraitRosterProps; duration: number}> = ({props, duration}) => {
  const arr = useArrival();
  const st = useStage();
  const {u, captionSafe} = useTheme();
  const frame = useCurrentFrame();
  const sync = useSync();
  const people = (props.people ?? []).slice(0, 6);
  const n = Math.max(1, people.length);
  const pills = (props.pills ?? []).slice(0, 3).map(pillOf);
  const gap = n >= 5 ? 44 : 64;
  const avail = 1680;
  const w = Math.min(n <= 3 ? 400 : 330, (avail - gap * (n - 1)) / n - 24);
  const h = Math.round(w * 1.25);
  const rowW = n * (w + 24) + (n - 1) * gap;
  const left = (1920 - rowW) / 2;
  const nameSize = Math.max(34, Math.min(48, w * 0.15));
  const block = (props.title ? 70 : 0) + h + 24 + nameSize * 1.2 + 60 + (pills.length ? 110 : 0);
  const floor = captionSafe ? 860 : 1010;
  const top = Math.max(90, (Math.min(1080, floor + 70) - block) / 2) + (props.title ? 70 : 0);
  const anyHi = people.some((p) => p.highlight);
  const at = revealFrames(people.map((_, i) => arrive(2 + i * 6, arr)), people.map((_, i) => sync.targetFrame('reveal', i)));
  const allIn = (at[at.length - 1] ?? 0) + 14;
  const settle = anyHi ? progress(frame, allIn, 14, easeOut) : 0;
  const pillAt = revealFrames(pills.map((_, i) => allIn + 2 + i * 7), pills.map((_, i) => sync.targetFrame('reveal', n + i)));
  return (
    <StageBackdrop duration={duration} ghost={props.ghost} seed={seedOf(people.map((p) => p.name).join())} light={{x: 50, y: 36}}>
      <AbsoluteFill>
        {props.title ? (
          <Label size={24} color={alpha(st.secondary, 0.82)} tracking={0.26}
            style={{position: 'absolute', left: 0, right: 0, top: (top - 76) * u, textAlign: 'center', opacity: cutFloor(progress(frame, arrive(0, arr), 10, easeOut))}}>
            {props.title}
          </Label>
        ) : null}
        {people.map((p, i) => {
          // the cut floor: every portrait and name is on the cut frame; each pins into place on its reveal
          const pin = progress(frame, at[i], 12, easeOut);
          const dim = p.highlight || !anyHi ? 1 : 1 - 0.3 * settle;
          const x = left + i * (w + 24 + gap);
          return (
            <div key={i} style={{position: 'absolute', left: x * u, top: top * u, width: (w + 24) * u, opacity: cutFloor(pin) * dim,
              transform: `translateY(${(1 - pin) * -30 * u}px) rotate(${(1 - pin) * (i % 2 ? 2 : -2)}deg)`, filter: dim < 1 ? `saturate(${dim})` : undefined}}>
              <FramedPhoto slotName={`person:${i}${p.highlight ? ' highlight' : ''}`} src={p.src} w={w} h={h} mat={12} treatment={props.treatment ?? 'bw'} focus={{x: p.focus_x ?? 50, y: p.focus_y ?? 30}} duration={duration} push={[1.0, 1.03]} />
              <div style={{marginTop: 22 * u, textAlign: 'center'}}>
                <div data-carry={`name:${i}`} style={{fontFamily: st.serif, fontWeight: 500, fontSize: nameSize * u, lineHeight: 1.05, color: st.secondary, whiteSpace: 'nowrap'}}>
                  {p.name}
                </div>
                {p.role ? (
                  <Label size={Math.max(18, Math.min(22, w * 0.064))} color={alpha(st.secondary, 0.7)} style={{marginTop: 10 * u}} tracking={0.16}>
                    {p.role}
                  </Label>
                ) : null}
                {p.highlight ? (
                  <div style={{margin: `${14 * u}px auto 0`, height: 6 * u, width: w * 0.5 * settle * u, background: st.accent}} />
                ) : null}
              </div>
            </div>
          );
        })}
        {pills.length ? (
          <div style={{position: 'absolute', left: 0, right: 0, top: (top + h + 24 + nameSize * 1.2 + 110) * u, display: 'flex', justifyContent: 'center', gap: 22 * u}}>
            {pills.map((pp, i) => (
              <Pill key={i} text={pp.text} tone={pp.tone ?? (i === pills.length - 1 ? 'accent' : 'paper')} size={32}
                enter={interpolate(frame, [pillAt[i], pillAt[i] + 9], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: easeOut})} />
            ))}
          </div>
        ) : null}
      </AbsoluteFill>
    </StageBackdrop>
  );
};
