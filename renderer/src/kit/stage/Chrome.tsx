// v2.5 Stage chrome: the chapter tag (top-left) and the channel bug (bottom-right), drawn once over the
// whole picture so they never jump between scenes.
import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {RenderBeat} from '../../types';
import {useStage, useTheme} from '../theme';
import {ChapterTag, StageBug, StageTone} from './Stage';
import {useMotion} from '../../motion/context';

/** The chapter in effect at `frame` (the last one whose start_frame <= frame), or null. */
export const chapterAt = <C extends {start_frame: number}>(chapters: C[], frame: number): C | null => {
  let cur: C | null = null;
  for (const c of chapters) if (frame >= c.start_frame) cur = c;
  return cur;
};

const STAGE_SCENES = new Set(['hero_number', 'portrait_frame', 'portrait_roster', 'photo_prop', 'doc_quote', 'name_wall', 'illustration_plate', 'money_pipe', 'spine_diagram', 'running_ledger', 'scale_chart', 'unit_grid', 'macro_insert']);

export const StageChrome: React.FC<{beats: RenderBeat[]}> = ({beats}) => {
  const st = useStage();
  const {fps, stage} = useTheme();
  const frame = useCurrentFrame();
  if (!stage) return null;
  const beat = beats.find((b) => frame >= b.start_frame && frame < b.start_frame + b.duration_frames);
  const graphic = beat?.kind === 'graphic' && !beat.backdrop?.src ? beat.graphic?.component ?? '' : '';
  const onStage = Boolean(graphic) && (STAGE_SCENES.has(graphic) || st.charts);
  const ch = chapterAt(st.chapters, frame);
  const showTag = ch && (st.chapterTag === 'always' || (st.chapterTag === 'stage' && onStage));
  const props = (beat?.graphic?.props ?? {}) as Record<string, unknown>;
  const tone: StageTone = graphic === 'hero_number' && props.tone !== 'ink' ? 'accent' : 'ink';
  // the tag eases in with each new scene so a cut never shows it popping
  const local = beat ? frame - beat.start_frame : 0;
  // v2.6: across a continuous cut (a pan inside one world, a carry) the same chapter's tag stays put
  const {worlds} = useMotion();
  const prevBeat = beat ? beats.find((b) => b.start_frame + b.duration_frames === beat.start_frame) : undefined;
  const steady = Boolean(beat && prevBeat && (beat.carry || (worlds.get(beat.id) && worlds.get(beat.id)?.group === worlds.get(prevBeat.id)?.group)) &&
    chapterAt(st.chapters, prevBeat.start_frame + prevBeat.duration_frames - 1) === ch);
  const tagIn = steady ? 1 : interpolate(local, [2, 8], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const bugIn = interpolate(frame, [0.5 * fps, 1.2 * fps], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  return (
    <AbsoluteFill data-qc="chrome" style={{pointerEvents: 'none'}}>
      {showTag && ch ? <ChapterTag number={ch.number} label={ch.label} tone={tone} opacity={tagIn} /> : null}
      {st.bug ? <StageBug text={st.bug} opacity={bugIn} /> : null}
    </AbsoluteFill>
  );
};
