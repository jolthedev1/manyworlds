import React from 'react';
import {arrive, useArrival} from '../../motion/context';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {alpha, easeOut, progress, str} from '../common';
import {useSync} from '../sync';
import {StageTheme, useStage, useTheme} from '../theme';
import {FramedPhoto, Label, Pill, SubLine, Treatment, measure, useLand} from './parts';
import {StageBackdrop, seedOf} from './Stage';
import {useGroundBox} from '../worlds/active';
import {LAYOUT_BOX} from '../worlds/grounds';

export type NameWallProps = {
  names: string[];
  highlight?: string;
  rows?: number;
  label?: string;
  sub?: string;
  portrait?: {src: string; name: string; role?: string; treatment?: Treatment; focus_y?: number};
};

/** Row speeds in px per frame at 1080p (alternating directions, never two rows at the same pace). */
export const NAMEWALL_SPEEDS = [1.9, -2.6, 1.4, -2.2, 1.7];

/**
 * v2.5 NameWall: many names (funds, creditors, lenders) in heavy caps, rows sliding at different speeds in
 * alternating directions so the wall reads as "a crowd". ONE name lights up in the accent: it is steered so
 * it passes its mark on the `highlight` (or `land`) sync. An optional portrait print sits over the wall
 * with a paper nameplate; an italic sub-line closes the scene.
 */
export const NameWall: React.FC<{props: NameWallProps; duration: number}> = ({props, duration}) => (
  <StageTheme force>
    <WallInner props={props} duration={duration} />
  </StageTheme>
);

const WallInner: React.FC<{props: NameWallProps; duration: number}> = ({props, duration}) => {
  const st = useStage();
  const {u, fps, captionSafe} = useTheme();
  const frame = useCurrentFrame();
  const arr = useArrival();
  const sync = useSync();
  const names = (props.names ?? []).map((n) => str(n).toUpperCase()).filter(Boolean);
  const nRows = Math.max(2, Math.min(5, props.rows ?? (names.length > 18 ? 4 : 3)));
  const hlName = str(props.highlight).toUpperCase();
  const rows: string[][] = Array.from({length: nRows}, () => []);
  names.forEach((n, i) => rows[i % nRows].push(n));
  const hlRow = Math.max(0, rows.findIndex((r) => r.includes(hlName)));
  const size = nRows >= 4 ? 64 : 76;
  const pitch = size * 1.5;
  const floor = captionSafe ? 850 : 1000;
  const midY = (floor + 60) / 2 - (props.sub ? 50 : 0);
  const top0 = midY - (pitch * nRows) / 2;
  const sepW = measure('  \u00B7  ', st.display, size);
  const tHi = sync.frameOf('highlight') ?? sync.frameOf('land') ?? Math.round(Math.min(duration * 0.45, 1.6 * fps));
  const lit = progress(frame, tHi - 4, 8, easeOut);
  const portrait = props.portrait;
  const target = portrait ? 960 + 470 : 960;
  const labelIn = useLand(0, 10);
  const subIn = useLand(Math.max(6, tHi + 4), 14);
  const pIn = progress(frame, arrive(4, arr), 14, easeOut);
  const plateIn = useLand(10, 10);
  // the portrait print sits inside the wall; the sub-line clears both the rows and the print's nameplate
  const PW = 250;
  const PH = 300;
  const rowsBottom = top0 + pitch * nRows;
  // on a ground with a sheet (the Desk's page) the rows run through the layout band, not the frame: the names fade
  // and stop at the band's edges, inside the paper (they ran onto the folder and under the pen)
  const ground = useGroundBox();
  const a = ground ? (LAYOUT_BOX.x0 / 1920) * 100 : 0;
  const b = ground ? (LAYOUT_BOX.x1 / 1920) * 100 : 100;
  const fade = `linear-gradient(90deg, transparent ${a}%, black ${a + 9}%, black ${b - 9}%, transparent ${b}%)`;
  const band = ground ? `inset(0 ${(1920 - LAYOUT_BOX.x1) * u}px 0 ${LAYOUT_BOX.x0 * u}px)` : undefined;
  const subTop = Math.max(rowsBottom + 24, portrait ? midY + (PH + 28) / 2 - 24 + 90 : 0);
  return (
    <StageBackdrop duration={duration} seed={seedOf(names.join())} light={{x: 50, y: 46}}>
      <AbsoluteFill data-marquee="1" style={{maskImage: fade, WebkitMaskImage: fade, clipPath: band}}>
        {rows.map((row, r) => {
          if (!row.length) return null;
          const widths = row.map((n) => measure(n, st.display, size));
          const copyW = widths.reduce((s, w) => s + w + sepW, 0);
          const copies = Math.max(3, Math.ceil((1920 * 3) / copyW));
          const items: Array<{t: string; x: number; w: number; hl: boolean; mid: boolean}> = [];
          let x = 0;
          for (let c = 0; c < copies; c++) {
            row.forEach((n, k) => {
              items.push({t: n, x, w: widths[k], hl: n === hlName, mid: c === Math.floor(copies / 2)});
              x += widths[k] + sepW;
            });
          }
          const speed = NAMEWALL_SPEEDS[r % NAMEWALL_SPEEDS.length];
          let offset: number;
          if (r === hlRow && hlName) {
            const it = items.find((i) => i.hl && i.mid) ?? items[0];
            offset = target - (it.x + it.w / 2) + speed * (frame - tHi);
          } else {
            offset = -copyW * Math.floor(copies / 2) + (seedOf(row.join()) % 400) - 200 + speed * frame;
          }
          const y = top0 + r * pitch;
          return (
            <div key={r} style={{position: 'absolute', left: 0, top: y * u, height: pitch * u, width: '100%'}}>
              {items.map((it, k) => {
                const lx = it.x + offset;
                if (lx > 2000 || lx + it.w < -80) return null;
                const isLit = it.hl;
                return (
                  <React.Fragment key={k}>
                    <div data-carry={isLit && it.mid ? 'highlight' : undefined} style={{position: 'absolute', left: lx * u, top: 0, fontFamily: st.display, fontSize: size * u, lineHeight: 1.3, whiteSpace: 'nowrap',
                      color: isLit ? (lit > 0 ? st.accent : alpha(st.secondary, 0.3)) : alpha(st.secondary, 0.3),
                      opacity: isLit ? 0.3 + 0.7 * lit : 1, textShadow: isLit && lit > 0 ? `0 0 ${24 * u * lit}px ${alpha(st.accent, 0.35)}` : undefined}}>
                      {it.t}
                    </div>
                    <div style={{position: 'absolute', left: (lx + it.w) * u, width: sepW * u, top: 0, textAlign: 'center', fontFamily: st.display,
                      fontSize: size * u, lineHeight: 1.3, color: alpha(st.secondary, 0.18)}}>
                      {'\u00B7'}
                    </div>
                  </React.Fragment>
                );
              })}
            </div>
          );
        })}
      </AbsoluteFill>
      {props.label ? (
        <Label size={22} color={alpha(st.secondary, 0.82)} tracking={0.26}
          style={{position: 'absolute', left: 0, right: 0, top: Math.max(60, top0 - 90) * u, textAlign: 'center', opacity: labelIn}}>
          {props.label}
        </Label>
      ) : null}
      {portrait ? (
        <div style={{position: 'absolute', left: (960 - PW / 2 - 14) * u, top: (midY - (PH + 28) / 2 - 24) * u, opacity: pIn,
          transform: `rotate(${-2 + (1 - pIn) * -3}deg) scale(${1.06 - 0.06 * pIn})`}}>
          <FramedPhoto slotName="portrait" src={portrait.src} w={PW} h={PH} mat={14} treatment={portrait.treatment ?? 'bw'} focus={{x: 50, y: portrait.focus_y ?? 30}} duration={duration} shadow={1.3} />
          <div style={{position: 'absolute', left: -200 * u, right: -200 * u, top: (PH + 14 + 18) * u, display: 'flex', justifyContent: 'center'}}>
            <Pill text={[portrait.name, portrait.role].filter(Boolean).join(' \u00B7 ')} tone="paper" size={28} enter={plateIn}
              style={{transform: 'rotate(2deg)'}} />
          </div>
        </div>
      ) : null}
      {props.sub ? (
        <SubLine size={50} color={st.accent} style={{position: 'absolute', left: 0, right: 0, top: subTop * u, textAlign: 'center',
          opacity: subIn, transform: `translateY(${interpolate(subIn, [0, 1], [14, 0]) * u}px)`}}>
          {props.sub}
        </SubLine>
      ) : null}
    </StageBackdrop>
  );
};
