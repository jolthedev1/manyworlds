import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame} from 'remotion';
import {alpha, decimalsOf, formatNumber, num, str} from '../common';
import {countEase, countWindow, useSync} from '../sync';
import {StageTheme, useStage, useTheme} from '../theme';
import {Label, Pill, SubLine, fitSize, measure, useLand} from './parts';
import {StageBackdrop, StageTone, seedOf} from './Stage';
import {slot, useCarryArrival, useMicro, arrive, useArrival} from '../../motion/context';
import {Sheen} from '../../motion/micro';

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
};

/** Share of the frame width the figure fills (the rule is 45-60%). */
export const HERO_FILL = {figure: 0.52, word: 0.62, wordTwoLine: 0.66, maxFigure: 400, maxWord: 190};

/** A word card's lines: one line for one word or a short pair, else the split into two lines whose longer line is
 *  shortest ("DEANGELIS / INDICTED": one line of two long words stood small on an empty page). */
export const balanceLines = (text: string, family: string): string[] => {
  const w = text.split(/\s+/).filter(Boolean);
  if (w.length < 2 || (w.length === 2 && text.length < 14)) return [text];
  let best: string[] = [text];
  let bestW = Infinity;
  for (let k = 1; k < w.length; k++) {
    const a = w.slice(0, k).join(' ');
    const b = w.slice(k).join(' ');
    const m = Math.max(measure(a, family, 100, 400), measure(b, family, 100, 400));
    if (m < bestW) {
      bestW = m;
      best = [a, b];
    }
  }
  return best;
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
    <HeroInner props={props} duration={duration} />
  </StageTheme>
);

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
  const pop = (props.count ?? 'pop') === 'pop' || isWord || carried !== undefined;

  // the figure
  let shown = finalText;
  if (!pop) {
    const [a, b] = countWindow(2, Math.round(0.9 * fps), land);
    const t = interpolate(frame, [a, b], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: countEase(sync.frameOf('land') !== undefined)});
    const from = num(props.from, 0);
    shown = formatNumber(from + (value - from) * t, decimals, prefix, suffix);
  }
  // pop: until the word lands the TRUE figure waits faintly in place (never an empty field, never a false
  // number), then hits full strength on the land frame
  const wait = interpolate(frame, [arrive(0, arr), arrive(0, arr) + 5], [0, 0.16], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const appear = pop
    ? Math.max(wait, interpolate(frame, [land - 3, land], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}))
    : interpolate(frame, [0, 4], [0, 1], {extrapolateRight: 'clamp'});
  const kick = spring({frame: frame - (pop ? land - 3 : land), fps, config: {damping: 11, stiffness: 190, mass: 0.7}});
  let scale = pop ? (frame < land - 3 ? 1 : 1.16 - 0.16 * kick) : frame >= land ? 1 + 0.05 * Math.max(0, 1 - (frame - land) / 8) : 1;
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
  const size = Math.min(...lines.map((l) => fitSize(l, st.display, 1920 * (lines.length > 1 ? HERO_FILL.wordTwoLine : fill), isWord ? HERO_FILL.maxWord : HERO_FILL.maxFigure, 400)));
  const figW = Math.max(...lines.map((l) => measure(l, st.display, size, 400)));

  const pillIn = useLand(0, 10);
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
          {props.pill ? <div {...slot('pill')} style={{marginBottom: size * 0.16 * u}}><Pill text={props.pill} tone="ink" size={34} enter={pillIn} /></div> : null}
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
              fontVariantNumeric: 'tabular-nums',
            }}
          >
            {lines.length > 1 && shown === finalText ? lines.map((l, i) => <div key={i}>{l}</div>) : shown}
          </div>
          {props.sub ? (
            <SubLine slotName="sub" size={sizeSub} color={st.secondary} style={{marginTop: size * 0.12 * u, opacity: subIn, transform: `translateY(${(1 - subIn) * 16 * u}px)`, maxWidth: 1400 * u, textAlign: 'center'}}>
              {props.sub}
            </SubLine>
          ) : null}
          {props.label && !props.bar ? (
            <Label size={22} color={alpha(st.secondary, 0.85)} style={{marginTop: 26 * u, opacity: subIn}}>
              {props.label}
            </Label>
          ) : null}
          {props.bar ? <ShareBar value={num(props.bar.value)} label={props.bar.label ?? props.label} p={barIn} width={Math.max(620, figW * 0.8)} tone={tone} micro={micro} /> : null}
        </div>
      </AbsoluteFill>
      {props.source ? (
        <Label size={16} color={alpha(st.secondary, 0.6)} style={{position: 'absolute', left: 40 * u, bottom: 30 * u, letterSpacing: '0.14em'}}>
          {props.source}
        </Label>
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
