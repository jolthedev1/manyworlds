// v2.5 Stage chrome: the chapter tag (top-left) and the channel bug (bottom-right), drawn once over the
// whole picture so they never jump between scenes.
import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {RenderBeat} from '../../types';
import {useStage, useTheme} from '../theme';
import {ChapterTag, StageBug, StageTone} from './Stage';
import {useMotion} from '../../motion/context';
import {WorldSpec, worldPalette} from '../worlds/looks';

/** RGB distance between two #rrggbb colours (0..441). */
export const colourDistance = (a: string, b: string): number => {
  const c = (h: string) => [0, 1, 2].map((i) => parseInt(h.slice(1 + i * 2, 3 + i * 2), 16));
  const [x, y] = [c(a), c(b)];
  return Math.hypot(x[0] - y[0], x[1] - y[1], x[2] - y[2]);
};
/** Under this distance the tag's accent number block vanishes into the ground (orange on the amber field). */
export const TAG_GROUND_MIN = 90;

/** The chapter in effect at `frame` (the last one whose start_frame <= frame), or null. */
export const chapterAt = <C extends {start_frame: number}>(chapters: C[], frame: number): C | null => {
  let cur: C | null = null;
  for (const c of chapters) if (frame >= c.start_frame) cur = c;
  return cur;
};

const norm = (x: unknown) => String(x ?? '').toUpperCase().replace(/[^A-Z0-9]+/g, '');
/** The label props a component actually draws, where that is not all of kicker / pill / chapter. Was: every card
 *  counted its kicker, so macro_insert (which never draws one) stood the chapter tag down and 9 salad_back cards
 *  (u011, u041, u057, u060, u071, u083, u085, u127, u131) had no chapter mark at all. */
export const DRAWN_LABELS: Record<string, string[]> = {
  macro_insert: [],
  hero_number: ['pill'],
  portrait_frame: [],
  photo_prop: ['pill'],
};
/** True when a card's own kicker, pill or chapter label, one it DRAWS, already says the chapter's label. Exported
 *  for the test. */
export const cardNamesChapter = (props: Record<string, unknown>, label: string, component = ''): boolean => {
  const l = norm(label);
  if (!l) return false;
  return (DRAWN_LABELS[component] ?? ['kicker', 'pill', 'chapter']).some((k) => norm(props[k]) === l);
};

/** Ids of the film's end: the last beat, and when that is an outro title card, the closing beat before it. */
export const endRun = (beats: RenderBeat[]): Set<string> => {
  const sorted = [...beats].sort((x, y) => x.start_frame - y.start_frame);
  const out = new Set<string>();
  if (sorted.length < 2) return out;
  const last = sorted[sorted.length - 1];
  out.add(last.id);
  if (last.graphic?.component === 'title_card') out.add(sorted[sorted.length - 2].id);
  return out;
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
  // the chapter tag does not follow the story onto its end: the outro card (a trailing title_card) and the closing
  // card before it ("A FRIDAY IN BAYONNE", salad_back u155) carry no chapter tag
  const endCard = Boolean(beat && endRun(beats).has(beat.id));
  const props0 = (beat?.graphic?.props ?? {}) as Record<string, unknown>;
  // one chapter mark per card: a card whose own kicker or pill already names the chapter ("Q2" on the route map,
  // the comparison, a type card) keeps it and the chrome tag stands down (was "02 Q2" over the card's "Q2": u015,
  // u057, u075, u106, u132)
  const namesChapter = Boolean(ch && cardNamesChapter(props0, ch.label, beat?.graphic?.component ?? ''));
  const showTag = ch && !endCard && !namesChapter && (st.chapterTag === 'always' || (st.chapterTag === 'stage' && onStage));
  const props = (beat?.graphic?.props ?? {}) as Record<string, unknown>;
  // Was: a world's colour field never reached the tag, so on the Spotlight's amber field (salad-oil film, 30 cards)
  // the orange number block sat orange-on-orange. A ground that close to the accent takes the accent-field tag.
  const world = (beat as {world?: WorldSpec | null} | undefined)?.world;
  const ground = world?.name ? worldPalette(world).ground : null;
  const nearAccent = Boolean(ground && /^#[0-9a-f]{6}$/i.test(ground) && colourDistance(ground, st.accent) < TAG_GROUND_MIN);
  const tone: StageTone = (graphic === 'hero_number' && props.tone !== 'ink') || nearAccent ? 'accent' : 'ink';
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
