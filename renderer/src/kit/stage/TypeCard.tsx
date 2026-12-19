import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame} from 'remotion';
import {alpha, str} from '../common';
import {useSync} from '../sync';
import {useStage, useTheme} from '../theme';
import {Label, fitSize, measure} from './parts';
import {breakInto} from './linebreak';
import {StageBackdrop, hash01, seedOf} from './Stage';
import {mix} from './tokens';
import {useWorld} from '../worlds/active';
import {slot} from '../../motion/context';

/**
 * The type card's house treatments (a hero_number with `text` and no figure). One style -- the Stage's ground,
 * its display / serif / label faces, the world's paper, ink and accent -- set by what the line does
 * (studio/planner/typecards.py picks it by the line's role, never three of one in a row):
 *
 *   slab   (HeroNumber's word card / the Spotlight's SpotType) a name or a topic: heavy display caps
 *   typed  a statement: the narration's words typed on a sheet of the story's paper, its own record
 *   turn   a question or a turn: large serif italic on the ground under a short accent rule
 *   stamp  a short consequence: a rubber stamp comes down on a sheet of the story's paper
 *
 * Every treatment is on the cut frame (its words at TYPE_CUT_FLOOR on a sheet already down, never an empty field)
 * and keeps its type inside TYPE_SAFE: 160 px in from each side, under the chapter tag and above the theme's
 * caption-safe foot (`bottom`), push-in and stamp overshoot included, so no letter is cut by the frame.
 */
export type TypeTreatment = 'slab' | 'typed' | 'turn' | 'stamp';
export const TYPE_TREATMENTS: TypeTreatment[] = ['slab', 'typed', 'turn', 'stamp'];

/** Words on the cut frame at this opacity (HeroNumber's HERO_CUT_FLOOR). */
export const TYPE_CUT_FLOOR = 0.45;
/** The box every treatment keeps its type in (1080p px); the foot is the theme's `bottom`. */
export const TYPE_SAFE = {side: 160, top: 110};

export type TypeCardProps = {text?: string; line?: string; pill?: string; treatment?: string; tone?: string};

/** The words a treatment sets: `line` (the narration's own case) for typed and turn, else `text`. */
export const typeWords = (p: TypeCardProps, t: TypeTreatment): string => {
  const raw = (t === 'typed' || t === 'turn') && p.line ? str(p.line) : str(p.text);
  return (t === 'stamp' ? raw.toUpperCase() : raw).replace(/\s+/g, ' ').trim();
};

/** The words over 1..`most` lines at the largest size that fits `maxW` and `maxH` (line pitch `lead` em). A break
 *  must buy `gain` more size (default 12%): a short phrase stays on one line. Exported for the test. */
export const typeLayout = (words: string, family: string, o: {maxW: number; maxH: number; max: number; most: number; lead: number;
  weight?: number | string; italic?: boolean; gain?: number}): {lines: string[]; size: number} => {
  const n = words.split(/\s+/).filter(Boolean).length;
  let best = {lines: [words], size: 0};
  for (let k = 1; k <= Math.min(o.most, Math.max(1, n)); k++) {
    const lines = k === 1 ? [words] : breakInto(words, k, (l) => measure(l, family, 100, o.weight ?? 400, o.italic));
    const size = Math.min(o.max, o.maxH / (lines.length * o.lead),
      ...lines.map((l) => fitSize(l, family, o.maxW, o.max, o.weight ?? 400, 8)));
    if (size > best.size * (k === 1 ? 1 : o.gain ?? 1.12)) best = {lines, size};
  }
  return best;
};

/** typed: the type and the sheet (1080p px). The sheet is cut to its words: pads around the block, a header row. */
export const TYPED = {max: 112, most: 3, lead: 1.3, gain: 1.35, family: 'DM Mono', weight: 500, padX: 110, padTop: 118, padBottom: 96,
  sheetW: 1460, sheetMin: 1000};
export const TURN = {max: 190, most: 3, lead: 1.1, ruleGap: 64, pillGap: 54};
export const STAMP = {max: 230, most: 2, lead: 1.02, gain: 1.12, pad: 0.32, overshoot: 1.16, sheetW: 1360};
/** typed: characters on the sheet by frame (a fast typist: the line is complete by TYPED_DONE frames). */
export const TYPED_DONE = 22;
export const typedCount = (frame: number, n: number): number => Math.max(0, Math.min(n, Math.round((frame / TYPED_DONE) * n)));

/** The typed sheet's box for `lines` set at `size`, centred in the type-safe band [TYPE_SAFE.top, bottom]. */
export const typedSheet = (lines: number, size: number, bottom: number, textW = TYPED.sheetW) => {
  const h = TYPED.padTop + lines * size * TYPED.lead + TYPED.padBottom;
  const y0 = TYPE_SAFE.top + Math.max(0, (bottom - TYPE_SAFE.top - h) / 2);
  const w = Math.max(TYPED.sheetMin, Math.min(TYPED.sheetW, textW + 2 * TYPED.padX));
  return {x0: 960 - w / 2, x1: 960 + w / 2, y0, y1: y0 + h};
};

/** The stamp's outer box (1080p px) for words laid out at `size`: the widest line plus the border pad. */
export const stampBox = (lines: string[], size: number, family: string) => {
  const w = Math.max(...lines.map((l) => measure(l, family, size, 400))) + 2 * STAMP.pad * size;
  const h = lines.length * size * STAMP.lead + 2 * STAMP.pad * size;
  return {w, h};
};

export const TypeCard: React.FC<{props: TypeCardProps; duration: number}> = ({props, duration}) => {
  const t = (TYPE_TREATMENTS as string[]).includes(str(props.treatment)) ? (props.treatment as TypeTreatment) : 'slab';
  if (t === 'typed') return <Typed props={props} duration={duration} />;
  if (t === 'turn') return <Turn props={props} duration={duration} />;
  return <StampCard props={props} duration={duration} />;
};

type Box = {x0: number; x1: number; y0: number; y1: number};

/** A sheet of the story's paper on the ground, lit from the upper left, its faint rules every `pitch` px. */
const Sheet: React.FC<{box: Box; rot: number; pitch: number; offset: number}> = ({box, rot, pitch, offset}) => {
  const {u} = useTheme();
  const w = useWorld();
  const rule = alpha(mix(w.paper, w.ink, 0.5), 0.16);
  return (
    <div style={{position: 'absolute', left: box.x0 * u, top: box.y0 * u, width: (box.x1 - box.x0) * u, height: (box.y1 - box.y0) * u,
      background: w.paper, transform: `rotate(${rot}deg)`, boxShadow: `${10 * u}px ${18 * u}px ${46 * u}px ${w.shadow}`,
      backgroundImage: `repeating-linear-gradient(180deg, transparent 0, transparent ${(pitch - 2) * u}px, ${rule} ${(pitch - 2) * u}px, ${rule} ${pitch * u}px)`,
      backgroundPosition: `0 ${offset * u}px`}} />
  );
};

const Typed: React.FC<{props: TypeCardProps; duration: number}> = ({props, duration}) => {
  const w = useWorld();
  const {u, bottom} = useTheme();
  const frame = useCurrentFrame();
  const words = typeWords(props, 'typed');
  const seed = seedOf(words);
  const rot = (hash01(seed) - 0.5) * 1.0;
  const innerW = TYPED.sheetW - 2 * TYPED.padX;
  const maxH = bottom - TYPE_SAFE.top - TYPED.padTop - TYPED.padBottom;
  const {lines, size} = typeLayout(words, TYPED.family, {maxW: innerW, maxH, max: TYPED.max, most: TYPED.most, lead: TYPED.lead, weight: TYPED.weight,
    gain: TYPED.gain});
  const box = typedSheet(lines.length, size, bottom, Math.max(...lines.map((l) => measure(l, TYPED.family, size, TYPED.weight))));
  const total = lines.reduce((a, l) => a + l.length, 0);
  const typed = typedCount(frame, total);
  const pitch = size * TYPED.lead;
  let k = 0;
  return (
    <StageBackdrop duration={duration} tone="ink" seed={seed} light={{x: 46, y: 44}}>
      <AbsoluteFill style={{transform: `rotate(${rot}deg)`}}>
        {/* the rules run under the typed lines */}
        <Sheet box={box} rot={0} pitch={pitch} offset={TYPED.padTop + size * 1.1} />
        {props.pill ? (
          <div style={{position: 'absolute', left: (box.x0 + TYPED.padX) * u, top: (box.y0 + 44) * u}}>
            <Label size={24} color={alpha(w.ink, 0.6)}>{str(props.pill)}</Label>
          </div>
        ) : null}
        <div {...slot('figure')} style={{position: 'absolute', left: (box.x0 + TYPED.padX) * u, top: (box.y0 + TYPED.padTop) * u, width: innerW * u,
          fontFamily: TYPED.family, fontWeight: TYPED.weight, fontSize: size * u, lineHeight: TYPED.lead, color: w.ink, whiteSpace: 'nowrap'}}>
          {lines.map((l, i) => (
            <div key={i}>
              {[...l].map((ch, j) => {
                const on = k++ < typed;
                return <span key={j} style={{opacity: on ? 1 : TYPE_CUT_FLOOR * 0.6}}>{ch}</span>;
              })}
            </div>
          ))}
        </div>
        {/* the reader's mark: a short rule in the accent under the block once it is typed */}
        <div data-qc="dressing" style={{position: 'absolute', left: (box.x0 + TYPED.padX) * u, top: (box.y0 + TYPED.padTop + lines.length * pitch + 10) * u,
          width: 220 * u, height: 6 * u, background: w.accent, opacity: typed >= total ? 0.85 : 0}} />
      </AbsoluteFill>
    </StageBackdrop>
  );
};

const Turn: React.FC<{props: TypeCardProps; duration: number}> = ({props, duration}) => {
  const st = useStage();
  const w = useWorld();
  const {u, fps, bottom} = useTheme();
  const frame = useCurrentFrame();
  const words = typeWords(props, 'turn');
  const ink = w.palette.ink;
  const maxW = 1920 - 2 * TYPE_SAFE.side;
  const head = TURN.ruleGap + (props.pill ? TURN.pillGap : 0);
  // the push-in (~1%) and the italic's overhang: 4% of the room is kept back
  const maxH = (bottom - TYPE_SAFE.top - head) * 0.96;
  const {lines, size} = typeLayout(words, st.serif, {maxW: maxW * 0.97, maxH, max: TURN.max, most: TURN.most, lead: TURN.lead, weight: 500, italic: true});
  const blockH = lines.length * size * TURN.lead;
  const top = TYPE_SAFE.top + head + Math.max(0, (bottom - TYPE_SAFE.top - head - blockH) / 2 - 10);
  const ruleIn = interpolate(frame, [0, 12], [0.3, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const all = words.split(/\s+/).filter(Boolean).length;
  let k = 0;
  return (
    <StageBackdrop duration={duration} tone="ink" seed={seedOf(words)} light={{x: 50, y: 48}}>
      <AbsoluteFill>
        {props.pill ? (
          <div style={{position: 'absolute', left: 0, right: 0, top: (top - head) * u, textAlign: 'center'}}>
            <Label size={26} color={alpha(ink, 0.75)}>{str(props.pill)}</Label>
          </div>
        ) : null}
        <div data-qc="dressing" style={{position: 'absolute', left: (960 - 90 * ruleIn) * u, top: (top - TURN.ruleGap / 2 - 3) * u, width: 180 * ruleIn * u,
          height: 6 * u, background: w.accent}} />
        <div {...slot('figure')} style={{position: 'absolute', left: TYPE_SAFE.side * u, width: maxW * u, top: top * u, textAlign: 'center',
          fontFamily: st.serif, fontStyle: 'italic', fontWeight: 500, fontSize: size * u, lineHeight: TURN.lead, color: ink,
          whiteSpace: 'nowrap', textShadow: w.light ? 'none' : `0 ${4 * u}px ${18 * u}px rgba(0,0,0,0.35)`}}>
          {lines.map((l, i) => (
            <div key={i}>
              {l.split(' ').map((wd, j) => {
                // the words come up in reading order over the first ~0.6 s; all are on the cut at the floor
                const at = (k++ / Math.max(1, all)) * 0.6 * fps;
                const o = Math.max(TYPE_CUT_FLOOR, interpolate(frame, [at, at + 6], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}));
                return <span key={j} style={{opacity: o}}>{(j ? ' ' : '') + wd}</span>;
              })}
            </div>
          ))}
        </div>
      </AbsoluteFill>
    </StageBackdrop>
  );
};

/** stamp: the sheet the stamp comes down on (1080p px), from under the chapter tag to just past the caption line. */
export const stampSheet = (bottom: number): Box => ({x0: 960 - STAMP.sheetW / 2, x1: 960 + STAMP.sheetW / 2, y0: TYPE_SAFE.top - 10,
  y1: Math.min(1010, bottom + 40)});

const StampCard: React.FC<{props: TypeCardProps; duration: number}> = ({props, duration}) => {
  const st = useStage();
  const w = useWorld();
  const {u, fps, bottom} = useTheme();
  const frame = useCurrentFrame();
  const sync = useSync();
  const words = typeWords(props, 'stamp');
  const seed = seedOf(words);
  const rot = -3 - hash01(seed + 3) * 2.5;
  const sheet = stampSheet(bottom);
  // the box, at the slam's overshoot, fits the sheet's middle: 84% of its width, 64% of its height
  const maxW = ((sheet.x1 - sheet.x0) * 0.84) / STAMP.overshoot;
  const maxH = ((sheet.y1 - sheet.y0) * 0.64) / STAMP.overshoot;
  const lay = typeLayout(words, st.display, {maxW: maxW * 0.9, maxH: maxH / (1 + STAMP.pad), max: STAMP.max,
    most: STAMP.most, lead: STAMP.lead, gain: STAMP.gain});
  let size = lay.size;
  let box = stampBox(lay.lines, size, st.display);
  if (box.w > maxW || box.h > maxH) {
    size *= Math.min(maxW / box.w, maxH / box.h);
    box = stampBox(lay.lines, size, st.display);
  }
  const land = sync.frameOf('land') ?? Math.round(Math.min(duration * 0.25, 0.4 * fps));
  const kick = spring({frame: frame - land, fps, config: {damping: 14, stiffness: 220, mass: 0.6}});
  const down = frame >= land;
  const scale = down ? STAMP.overshoot - (STAMP.overshoot - 1) * kick : 1;
  const ink = down ? 0.92 : TYPE_CUT_FLOOR;
  const cx = (sheet.x0 + sheet.x1) / 2;
  const cy = (sheet.y0 + sheet.y1) / 2 + 20;
  // stamp ink: the world's accent, deepened so it reads on the paper
  const red = mix(w.accent, '#5A0B08', 0.38);
  const bw = Math.max(8, size * 0.07);
  return (
    <StageBackdrop duration={duration} tone="ink" seed={seed} light={{x: 50, y: 46}}>
      <Sheet box={sheet} rot={(hash01(seed) - 0.5) * 1.2} pitch={58} offset={30} />
      {props.pill ? (
        <div style={{position: 'absolute', left: (sheet.x0 + 100) * u, top: (sheet.y0 + 44) * u}}>
          <Label size={24} color={alpha(w.ink, 0.55)}>{str(props.pill)}</Label>
        </div>
      ) : null}
      <div {...slot('figure')} style={{position: 'absolute', left: (cx - box.w / 2) * u, top: (cy - box.h / 2) * u, width: box.w * u, height: box.h * u,
        transform: `rotate(${rot}deg) scale(${scale})`, opacity: ink, border: `${bw * u}px solid ${red}`, borderRadius: 6 * u,
        boxSizing: 'border-box', display: 'flex', flexDirection: 'column', justifyContent: 'center', alignItems: 'center',
        fontFamily: st.display, fontSize: size * u, lineHeight: STAMP.lead, color: red, whiteSpace: 'nowrap', letterSpacing: '0.01em',
        mixBlendMode: 'multiply'}}>
        {/* the stamp's inner rule: a second, thin border inside the first */}
        <div data-qc="dressing" style={{position: 'absolute', inset: bw * 0.9 * u, border: `${Math.max(2, bw * 0.32) * u}px solid ${red}`, borderRadius: 3 * u}} />
        {lay.lines.map((l, i) => <div key={i}>{l}</div>)}
      </div>
    </StageBackdrop>
  );
};
