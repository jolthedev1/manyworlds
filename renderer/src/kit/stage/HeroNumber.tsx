import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame} from 'remotion';
import {alpha, decimalsOf, formatNumber, num, str} from '../common';
import {countWindow, useSync} from '../sync';
import {StageTheme, useStage, useTheme} from '../theme';
import {Label, Pill, SourceSlug, SubLine, fitSize, measure, useLand} from './parts';
import {breakInto} from './linebreak';
import {useGroundBox} from '../worlds/active';
import {useCaptionEcho} from '../../beats/captionTrack';
import {StageBackdrop, StageTone, seedOf} from './Stage';
import {slot, useCarryArrival, useMicro, arrive, useArrival} from '../../motion/context';
import {Sheen} from '../../motion/micro';
import {TypeCard} from './TypeCard';

export type HeroNumberProps = {
  value?: number;
  from?: number;
  prefix?: string;
  suffix?: string;
  decimals?: number;
  text?: string;
  count?: 'pop' | 'roll';
  pill?: string;
  sub?: string;
  label?: string;
  bar?: {value: number; label?: string};
  tone?: StageTone;
  ghost?: string;
  source?: string;
  /** a word card's house treatment (TypeCard.tsx): slab (this card), typed, turn or stamp */
  treatment?: 'slab' | 'typed' | 'turn' | 'stamp';
  /** typed / turn: the words in the narration's own case */
  line?: string;
};

/** Share of the frame width the figure fills (the rule is 45-60%). maxFigure caps a long figure; a short one
 *  ("$4") is not capped there but by the height the card has (heroFigureMax). */
export const HERO_FILL = {figure: 0.52, word: 0.62, wordTwoLine: 0.66, maxFigure: 400, maxWord: 190};

/** The tallest a figure can be set (1080p px) between the top safe edge and the caption band, with its pill and
 *  sub-line: was a flat 400 cap, so "$4" (salad_back u024) stood no bigger than "$60M" on a half-empty card. */
export const heroFigureMax = (o: {pill: boolean; sub: boolean; captionSafe: boolean; onPaper?: boolean}): number => {
  const bottom = o.captionSafe ? 220 : 60;
  const room = 1080 - bottom - 2 * 64 - (o.pill ? 46 : 0) - (o.sub ? 64 : 0);
  // on a ground's paper the figure's whole text box (the face's ascent + descent, HERO_TEXT_BOX em) stays on the
  // sheet: a lone "5" set to the 1.0 em line ran 7 px past the Desk's page (ep01 u091, content_off_paper)
  return Math.floor(room / ((o.onPaper ? HERO_TEXT_BOX : 1) + (o.pill ? 0.16 : 0) + (o.sub ? 0.12 : 0)));
};
/** The display face's text box per em (ascent + descent): what the geometry probe measures a figure by. */
export const HERO_TEXT_BOX = 1.1;
/** The land's slam scale (the figure comes down from this onto its size). On a ground's paper there is none: the
 *  slam carried the figure past the sheet's edge (the ink presses on, it does not fly at the lens). */
export const heroPopScale = (kick: number, onPaper: boolean): number => (onPaper ? 1 : 1.16 - 0.16 * kick);

/** Words that cannot carry a hero sub on their own: function words and hedges. */
const SUB_EMPTY = new Set(('a an the of to in on at by for from with and or but as than that this these those it its them they ' +
  'their he she his her we our you is are was were be been about around roughly nearly almost some approximately over ' +
  'under more less just only least most up down out per each every all one').split(' '));
/** A hero sub is drawn only when it says something: at least one content word and 4+ letters. Was: the lone hedge
 *  'about' (salad_back u023, u061) and 'of them' (u068) were set as corner kickers far from their figure, reading
 *  as stray words. A sub that fails this is dropped, never moved to a corner. Exported for the test. */
export const heroSubStands = (sub?: string): boolean => {
  const w = str(sub).toLowerCase().replace(/[^a-z0-9'\u2019\s-]/g, ' ').split(/\s+/).filter(Boolean);
  return w.join('').length >= 4 && w.some((x) => !SUB_EMPTY.has(x.replace(/['\u2019]s$/, '')));
};

/** A pill that qualifies the figure ('More than', 'about', 'up to', 'nearly'): it is part of the figure's phrase, so it is
 *  set as words right above the figure, aligned with it and scaled with it, not as a chip high above (salad_back
 *  u024: 'More than' as a 34px chip far over '$4'). Any other pill (a topic, 'Who Pays') stays a chip. Exported for
 *  the test. */
const QUALIFIERS = new Set(['more than', 'less than', 'fewer than', 'over', 'under', 'about', 'around', 'nearly', 'almost',
  'up to', 'at least', 'at most', 'roughly', 'only', 'just', 'some', 'approximately', 'close to', 'as much as', 'as many as',
  'as little as', 'well over', 'just over', 'just under', 'more than double', 'barely', 'an estimated', 'a total of']);
export const pillQualifies = (pill?: unknown): boolean =>
  QUALIFIERS.has(str(pill).toLowerCase().replace(/[^a-z\s]/g, ' ').replace(/\s+/g, ' ').trim());
/** A qualifier's size (1080p px) for a figure set at `size`: scaled with it, never under the 40px floor. */
export const qualifierSize = (size: number): number => Math.round(Math.max(40, Math.min(84, size * 0.2)));

/** A roll needs room before the spoken figure: a count squeezed into the first frames (land 3 in the salad-oil
 *  film) showed false figures on the cut ($73M for $82M, $53M for $60M, $67M for $100M). Under this many frames
 *  the card pops the true figure instead. */
export const ROLL_MIN_FRAMES = 15;
/** The figure is on the cut frame at this opacity (SpotType's floor): a hero card's cut is never an empty field. */
export const HERO_CUT_FLOOR = 0.45;

/** A rolling figure as a counter's wheels, never as a passing value: every digit of the TRUE figure has its
 *  wheel; an unlocked wheel spins under a vertical motion blur heavy enough that no digit reads; the wheels lock on
 *  their true digits left to right, the last on `b` (the spoken figure). The prefix, suffix and separators are
 *  sharp throughout and the width never changes. Was: a value counted 0 -> v, so every frame before the land
 *  showed a false figure ($73M for $82M). Exported for the test: one entry per character of `text`. */
export const ROLL_BLUR = 0.24;      // vertical blur, as a share of the type size, on a spinning wheel
export const ROLL_LOCK_STEP = 4;    // frames between one wheel locking and the next
export const rollWheels = (text: string, frame: number, b: number): Array<{ch: string; spinning: boolean}> => {
  const digits = [...text].map((c, i) => (/[0-9]/.test(c) ? i : -1)).filter((i) => i >= 0);
  return [...text].map((c, i) => {
    const k = digits.indexOf(i);
    if (k < 0) return {ch: c, spinning: false};
    const lock = b - (digits.length - 1 - k) * ROLL_LOCK_STEP;
    if (frame >= lock) return {ch: c, spinning: false};
    return {ch: String((Number(c) + 3 + Math.floor(frame * 1.7) + k * 7) % 10), spinning: true};
  });
};

/** A word card's lines: one line for one word or a short pair, else the two-line split whose widest line is
 *  narrowest ("DEANGELIS / INDICTED": one line of two long words stood small on an empty page), marked up when a
 *  line ends on a word that leans on the next ("HOW MUCH A / FIRM OWES" -> "HOW MUCH / A FIRM OWES"; linebreak.ts). */
export const balanceLines = (text: string, family: string): string[] => {
  const w = text.split(/\s+/).filter(Boolean);
  if (w.length < 2 || (w.length === 2 && text.length < 14)) return [text];
  return breakInto(text, 2, (l) => measure(l, family, 100, 400));
};

/**
 * v2.5 HeroNumber: ONE number on a full-bleed accent field (or the ink stage), fitted to ~52% of the frame
 * width by its real glyphs; a pill label above; an italic serif sub-line below. The figure LANDS on the
 * `land` sync (the spoken number): `count: "pop"` (default) shows only the true value, popping in on that
 * frame; `"roll"` counts up and finishes exactly on it. `text` instead of `value` makes the chapter card
 * ("THE LITIGATION") with the same grammar.
 */
export const HeroNumber: React.FC<{props: HeroNumberProps; duration: number}> = ({props, duration}) => (
  <StageTheme force>
    {props.text && props.treatment && props.treatment !== 'slab' && (props.value === undefined || props.value === null)
      ? <TypeCard props={props} duration={duration} />
      : <HeroInner props={props} duration={duration} />}
  </StageTheme>
);

/** The stroke opacity of the true figure's outline, drawn over the wheels while a roll tumbles. */
export const HERO_ROLL_OUTLINE = 0.8;
/** A spinning wheel's opacity: the blur is motion behind the outline, not the figure. */
export const HERO_ROLL_WHEEL = 0.35;

const HeroInner: React.FC<{props: HeroNumberProps; duration: number}> = ({props, duration}) => {
  const st = useStage();
  const {u, fps, captionSafe} = useTheme();
  const frame = useCurrentFrame();
  const arr = useArrival();
  const sync = useSync();
  const tone: StageTone = props.tone === 'ink' ? 'ink' : 'accent';
  const isWord = props.value === undefined || props.value === null || (props.text && String(props.value) === '');
  const value = num(props.value);
  const decimals = props.decimals ?? decimalsOf(value);
  const prefix = str(props.prefix);
  const suffix = str(props.suffix);
  const finalText = isWord ? str(props.text).toUpperCase() : formatNumber(value, decimals, prefix, suffix);
  // v2.6: a figure carried in from the previous scene lands where the flight ends (it is already said)
  const carried = useCarryArrival('figure');
  const land = carried ?? sync.frameOf('land') ?? Math.round(Math.min(duration * 0.3, 0.75 * fps));
  const pop = (props.count ?? 'pop') === 'pop' || isWord || carried !== undefined || land < ROLL_MIN_FRAMES;

  // the figure. roll: the digits tumble blurred (no passing value reads as a figure) and land sharp on the true one
  const wheels = pop ? null : rollWheels(finalText, frame, countWindow(2, Math.round(0.9 * fps), land)[1]);
  const rolling = !!wheels && wheels.some((w) => w.spinning);
  // pop: until the word lands the TRUE figure waits in place (never an empty field, never a false number), then
  // hits full strength on the land frame. Was: it faded up from 0 from frame 0 (and a roll from 0 over 4 frames), so
  // every hero card's cut frame was an empty field (salad_back u024, u134, u151). It is on the cut at HERO_CUT_FLOOR.
  const wait = HERO_CUT_FLOOR;
  const appear = pop
    ? Math.max(wait, interpolate(frame, [land - 3, land], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}))
    : interpolate(frame, [arrive(0, arr), arrive(0, arr) + 4], [HERO_CUT_FLOOR, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const kick = spring({frame: frame - (pop ? land - 3 : land), fps, config: {damping: 11, stiffness: 190, mass: 0.7}});
  const onPaper = useGroundBox() !== null;
  let scale = pop ? (frame < land - 3 ? 1 : heroPopScale(kick, onPaper)) : frame >= land && !onPaper ? 1 + 0.05 * Math.max(0, 1 - (frame - land) / 8) : 1;
  let flash = Math.max(0, 1 - Math.abs(frame - land) / 9) * (frame >= land - 1 ? 1 : 0);
  const shownAppear = carried !== undefined ? 1 : appear;
  if (carried !== undefined) {
    scale = 1; // the flight is the landing: no second pop
    flash *= 0.6;
  }
  const micro = useMicro();

  const fill = isWord ? HERO_FILL.word : HERO_FILL.figure;
  // a phrase of 3+ words sets on two balanced lines: one nowrap line of "VALID AND FORGED RECEIPTS" stood ~75px
  // tall on a near-empty stage (QC: graphic_fill, empty_graphic); two lines double it
  const lines = isWord ? balanceLines(finalText, st.display) : [finalText];
  // a short figure is not capped at maxFigure: it fills the card up to the height it has
  // a sub (or label) that the caption is saying at the same moment is dropped: it is the caption again (u079)
  const subEcho = useCaptionEcho(props.sub, duration);
  const labelEcho = useCaptionEcho(props.label, duration);
  const sub = heroSubStands(props.sub) && !subEcho ? str(props.sub) : '';
  const qualifies = !isWord && pillQualifies(props.pill);
  const figMax = Math.max(HERO_FILL.maxFigure, heroFigureMax({pill: !!props.pill, sub: !!sub, captionSafe: !!captionSafe, onPaper}));
  const size = Math.min(...lines.map((l) => fitSize(l, st.display, 1920 * (lines.length > 1 ? HERO_FILL.wordTwoLine : fill), isWord ? HERO_FILL.maxWord : figMax, 400)));
  const figW = Math.max(...lines.map((l) => measure(l, st.display, size, 400)));

  const pillIn = Math.max(HERO_CUT_FLOOR, useLand(0, 10));
  const subIn = useLand(pop ? land + 3 : Math.max(4, land - 6), 14);
  const barIn = useLand(land + 6, 22);
  const sizeSub = Math.min(60, Math.max(40, size * 0.24));
  const bottomSafe = captionSafe ? 220 : 60;

  return (
    <StageBackdrop duration={duration} tone={tone} ghost={props.ghost} seed={seedOf(finalText)} light={{x: 50, y: 46}}>
      {/* landing flash: the field brightens for a few frames as the number hits */}
      <AbsoluteFill style={{background: `radial-gradient(ellipse 50% 45% at 50% 47%, ${alpha('#FFFFFF', 0.1 * flash)} 0%, ${alpha('#FFFFFF', 0)} 70%)`}} />
      <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center', paddingBottom: bottomSafe * u}}>
        <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center'}}>
          {props.pill && qualifies ? (
            // a qualifier reads as the start of the figure's phrase: left-aligned with the figure, directly over it
            <div {...slot('pill')} style={{width: figW * u, textAlign: 'left', marginBottom: 0, fontFamily: st.serif, fontStyle: 'italic',
              fontSize: qualifierSize(size) * u, lineHeight: 1.15, color: tone === 'accent' ? '#FFFCF5' : st.secondary, opacity: pillIn}}>{str(props.pill)}</div>
          ) : props.pill ? <div {...slot('pill')} style={{marginBottom: size * 0.16 * u}}><Pill text={props.pill} tone="ink" size={34} enter={pillIn} /></div> : null}
          <div
            {...slot('figure')}
            style={{
              fontFamily: st.display,
              fontSize: size * u,
              lineHeight: lines.length > 1 ? 0.98 : 1,
              color: tone === 'accent' ? '#FFFCF5' : st.secondary,
              letterSpacing: isWord ? '0.005em' : '-0.02em',
              whiteSpace: 'nowrap',
              opacity: shownAppear,
              transform: `scale(${scale})`,
              textShadow: `0 ${6 * u}px ${22 * u}px rgba(0,0,0,${tone === 'accent' ? 0.28 : 0.45})`,
              minWidth: pop ? undefined : figW * u,
              textAlign: 'center',
              position: 'relative',
              fontVariantNumeric: 'tabular-nums',
            }}
          >
            {lines.length > 1 ? lines.map((l, i) => <div key={i}>{l}</div>) : !rolling || !wheels ? finalText : (
              <>
                {wheels.map((w, i) => (w.spinning
                  ? <span key={i} style={{filter: 'url(#herorollblur)', opacity: HERO_ROLL_WHEEL}}>{w.ch}</span>
                  : <span key={i}>{w.ch}</span>))}
                {/* the true figure's outline OVER the tumbling wheels, at a contrast that reads at phone size: the cut
                    frame reads as this figure arriving. Under the wheels at 0.35 it was lost in the blur (u135) */}
                <span data-qc="dressing" style={{position: 'absolute', left: 0, right: 0, top: 0, textAlign: 'center', color: 'transparent',
                  WebkitTextStroke: `${Math.max(3, size * 0.012) * u}px ${alpha(tone === 'accent' ? '#FFFCF5' : st.secondary, HERO_ROLL_OUTLINE)}`, textShadow: 'none'}}>{finalText}</span>
                <svg width={0} height={0} style={{position: 'absolute'}}>
                  <filter id="herorollblur" x="-10%" y="-60%" width="120%" height="220%">
                    <feGaussianBlur stdDeviation={`${0.8 * u} ${ROLL_BLUR * size * u}`} />
                  </filter>
                </svg>
              </>
            )}
          </div>
          {sub ? (
            <SubLine slotName="sub" size={sizeSub} color={st.secondary} style={{marginTop: size * 0.12 * u, opacity: subIn, transform: `translateY(${(1 - subIn) * 16 * u}px)`, maxWidth: 1400 * u, textAlign: 'center'}}>
              {sub}
            </SubLine>
          ) : null}
          {props.label && !props.bar && !labelEcho ? (
            <Label size={22} color={alpha(st.secondary, 0.85)} style={{marginTop: 26 * u, opacity: subIn}}>
              {props.label}
            </Label>
          ) : null}
          {props.bar ? <ShareBar value={num(props.bar.value)} label={props.bar.label ?? props.label} p={barIn} width={Math.max(620, figW * 0.8)} tone={tone} micro={micro} /> : null}
        </div>
      </AbsoluteFill>
      {props.source ? (
        <SourceSlug text={props.source} color={alpha(st.secondary, 0.6)} />
      ) : null}
    </StageBackdrop>
  );
};

/** A thick share bar under the figure (e.g. the equity slice of a deal): track, fill, tracked-caps label. */
const ShareBar: React.FC<{value: number; label?: string; p: number; width: number; tone: StageTone; micro?: boolean}> = ({value, label, p, width, tone, micro}) => {
  const st = useStage();
  const {u} = useTheme();
  const v = Math.max(0, Math.min(1, value));
  return (
    <div {...slot('bar')} style={{marginTop: 44 * u, width: width * u, opacity: Math.min(1, p * 3)}}>
      <div style={{position: 'relative', height: 30 * u, borderRadius: 15 * u, background: alpha(tone === 'accent' ? '#FFFFFF' : st.secondary, 0.28), overflow: 'hidden'}}>
        <div style={{position: 'absolute', left: 0, top: 0, bottom: 0, width: `${v * p * 100}%`, borderRadius: 15 * u, background: tone === 'accent' ? st.base : st.accent, overflow: 'hidden'}}>
          {micro && p >= 1 ? <Sheen /> : null}
        </div>
      </div>
      {label ? (
        <Label size={20} color={alpha(st.secondary, 0.9)} style={{marginTop: 14 * u}}>
          {label}
        </Label>
      ) : null}
    </div>
  );
};
