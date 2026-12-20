// v3.1 Look: world-native compositions. A world is not a reskin. The same story moment is SHOT differently in each
// world: on the Desk the real page fills the frame and a highlighter sweeps the line; in the Archive a comparison is
// inked as ledger entries over a ruled total; in the Spotlight the number is type-as-image, cropped off the frame;
// on the Street the figure is painted into the photograph's perspective. Macro inserts (a stamp landing, a
// signature, the cents) are their own frames.
//
// A composition takes the SAME props as the kit component it stands in for (doc_quote, comparison, hero_number),
// so a plan only says `world.compose`; the graphic and its props stay as the fallback. studio/look.py `compose_for`
// picks the composition. Sizes are authored at 1080p and scaled by `u`.
import React from 'react';
import {AbsoluteFill, Img, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {alpha, easeOut, formatNumber, num, resolveSrc, str} from '../common';
import {useSync} from '../sync';
import {useStage, useTheme} from '../theme';
import {mix} from '../stage/tokens';
import {fitSize, measure} from '../stage/parts';
import {bindPhrase, breakPhrase} from '../stage/linebreak';
import {heroSubStands, pillQualifies, qualifierSize} from '../stage/HeroNumber';
import {TypeCard} from '../stage/TypeCard';
import {useCaptionEcho} from '../../beats/captionTrack';
import {stripOuterQuotes} from '../stage/DocQuote';
import {hash01, seedOf} from '../stage/Stage';
import {Guilloche, Highlighter, PaperClip, STREET_FILTER, Stamp, StreetGrade} from './grounds';
import {WorldPalette, WorldSpec, worldPalette} from './looks';
import {paperTexture} from './textures';

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type CP = {props: any; duration: number; spec: WorldSpec};

/** 1080p y where a composition's text must end when captions are on: useTheme's `bottom` (840 caption-safe, 970
 *  without), less a tape's height. Was: a source slip at y=950, a certificate's source at 952 and a spotlight quote
 *  box down to 990 sat in the caption band, the pill painted over 'Nov. 20' (salad_back u006, u019, u024, u112,
 *  u145). */
const ramp = (f: number, a: number, len: number) => interpolate(f, [a, a + Math.max(1, len)], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: easeOut});
const seedNum = (spec: WorldSpec) => seedOf(spec.seed ?? spec.name) % 997;
const figure = (p: Record<string, unknown>) =>
  p.text ? str(p.text) : formatNumber(num(p.value), p.decimals === undefined ? (Number.isInteger(num(p.value)) ? 0 : 1) : num(p.decimals), str(p.prefix), str(p.suffix));
const MULT: Record<string, number> = {K: 1e3, M: 1e6, B: 1e9, T: 1e12};
/** $21.9B as a clerk writes it in a ledger: $21,900,000,000. */
const longMoney = (p: Record<string, unknown>) => {
  const m = MULT[str(p.suffix)];
  if (!m || p.text) return figure(p);
  return `${str(p.prefix)}${Math.round(num(p.value) * m).toLocaleString('en-US')}`;
};

/** Shallow depth of field for a macro: the band is sharp, the rest of the frame goes soft. */
const DOF: React.FC<{band: [number, number]; angle?: number; blur?: number; children: React.ReactNode}> = ({band, angle = 180, blur = 7, children}) => {
  const {u} = useTheme();
  const [a, b] = band;
  return (
    <AbsoluteFill>
      <AbsoluteFill style={{filter: `blur(${blur * u}px)`}}>{children}</AbsoluteFill>
      <AbsoluteFill style={{WebkitMaskImage: `linear-gradient(${angle}deg, transparent ${a - 14}%, black ${a}%, black ${b}%, transparent ${b + 14}%)`}}>{children}</AbsoluteFill>
    </AbsoluteFill>
  );
};

/** A source line as the tape types it: the outlet after the last ' - ' / ' \u00B7 ' / ' \u2014 ' kept whole (no-break spaces:
 *  'THE NEW YORK TIMES' never splits) and bindPhrase's short last word bound, so a wrap never strands a word.
 *  Exported for the test. */
export const tapeText = (text: string): string => {
  const t = str(text).trim().replace(/\s+/g, ' ');
  const m = t.match(/^(.*\s[-\u00B7\u2014\u2013]\s)([^-\u00B7\u2014\u2013]+)$/);
  return m ? bindPhrase(m[1].trim()) + ' ' + m[2].trim().replace(/ /g, '\u00A0') : bindPhrase(t);
};

/** The smallest type these compositions set (1080p px): a source line or the tape's label is read on a phone. Was
 *  15-17px letter-spaced caps (the certificate's source, the bleed quote's source, the tape), unreadable at phone size. */
export const SMALL_TYPE = {tape: 22, source: 24};

/** A strip of masking tape with a typed label (the source, stuck to the evidence). */
const Tape: React.FC<{x: number; y: number; rot: number; text: string; ink: string; w?: number}> = ({x, y, rot, text, ink, w = 760}) => {
  const {u} = useTheme();
  const st = useStage();
  // the tape takes the width its line needs (up to the frame's right margin) and never strands a word: was
  // 'FOOD-OIL CHECKING DESCRIBED AS WEAK - THE NEW YORK / TIMES' on a 760px strip (salad_back u009, u049)
  const line = tapeText(text);
  const need = measure(line.toUpperCase(), st.label, SMALL_TYPE.tape, 700) + 0.18 * SMALL_TYPE.tape * line.length + 2 * 26 + 8;
  const width = Math.max(w, Math.min(need, 1920 - x - 60));
  return (
    <div style={{position: 'absolute', left: x * u, top: y * u, width: width * u, padding: `${12 * u}px ${26 * u}px`, transform: `rotate(${rot}deg)`,
      background: 'linear-gradient(180deg, rgba(236,226,196,0.9), rgba(224,212,178,0.88))', boxShadow: `0 ${2 * u}px ${5 * u}px rgba(40,25,10,0.25)`,
      clipPath: 'polygon(0 6%, 2% 0, 98% 3%, 100% 0, 99% 96%, 97% 100%, 3% 97%, 0 100%)',
      fontFamily: st.label, fontWeight: 700, fontSize: SMALL_TYPE.tape * u, letterSpacing: '0.18em', textTransform: 'uppercase', color: alpha(ink, 0.82)}}>
      {line}
    </div>
  );
};

const Paper: React.FC<{p: WorldPalette; s: number; opacity?: number}> = ({p, s, opacity = 0.22}) => (
  <AbsoluteFill style={{background: p.paper}}>
    <Img src={paperTexture(s % 4)} style={{position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover', mixBlendMode: 'multiply', opacity}} />
  </AbsoluteFill>
);

// ------------------------------------------------------------------------------------------------ the Desk

/** The real page, top-down, filling the frame at an angle; the highlighter physically sweeps the line. Without a
 * page scan the quote is typeset on the sheet and swept the same way. Takes doc_quote props. */
export const DeskPage: React.FC<CP> = ({props, duration, spec}) => {
  const {u, bottom} = useTheme();
  const tapeY = Math.min(950, bottom - 60);
  const st = useStage();
  const frame = useCurrentFrame();
  const p = worldPalette(spec);
  const s = seedNum(spec);
  const hl = useSync().frameOf('highlight') ?? 16;
  const sweep = ramp(frame, hl, 16);
  const push = interpolate(frame, [0, Math.max(1, duration)], [1, 1.045]);
  const rot = -3.2 + (hash01(s + 3) - 0.5) * 3;
  const ink = mix(p.ink, '#2B3A67', 0.65);
  const src = str(props.thumb_src);
  const mark = props.thumb_mark as {x: number; y: number; w: number; h: number} | undefined;
  const hlColor = mix(st.accent, '#FFFFFF', 0.25);   // the accent itself: the one mark (house hue)
  if (src && mark) {
    const PW = Math.max(1400, Math.min(2300, 660 / Math.max(0.05, mark.w)));
    const mx = mark.x + mark.w / 2;
    const my = mark.y + mark.h / 2;
    return (
      <AbsoluteFill style={{overflow: 'hidden'}}>
        <AbsoluteFill style={{transform: `scale(${push})`, transformOrigin: '48% 50%'}}>
          <div style={{position: 'absolute', left: 900 * u, top: 560 * u, width: PW * u, transformOrigin: '0 0',
            transform: `rotate(${rot}deg) translate(${-mx * 100}%, ${-my * 100}%)`}}>
            <div style={{position: 'relative', background: '#FFFFFF', boxShadow: `0 ${2 * u}px ${3 * u}px rgba(40,25,10,0.4), ${10 * u}px ${30 * u}px ${60 * u}px rgba(40,25,10,0.45)`}}>
              <Img src={resolveSrc(src)} style={{display: 'block', width: '100%', filter: 'grayscale(0.85) contrast(1.05) sepia(0.12)'}} />
              <Img src={paperTexture((s + 1) % 4)} style={{position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover', mixBlendMode: 'multiply', opacity: 0.3}} />
              {/* the sweep: ink-yellow over the printed line, multiplied so the type shows through */}
              <div style={{position: 'absolute', left: `${(mark.x - 0.006) * 100}%`, top: `${(mark.y - mark.h * 0.25) * 100}%`, width: `${(mark.w + 0.012) * sweep * 100}%`,
                height: `${mark.h * 1.5 * 100}%`, background: hlColor, mixBlendMode: 'multiply', opacity: 0.78, borderRadius: `${4 * u}px ${12 * u}px ${10 * u}px ${3 * u}px`}} />
              {/* the pen rides the head of the sweep, then lifts */}
              <div style={{position: 'absolute', left: `${(mark.x + mark.w * sweep) * 100}%`, top: `${(mark.y + mark.h * 0.5) * 100}%`,
                transform: `translate(${-8 * u}px, ${-35 * u}px) translateY(${-30 * ramp(frame, hl + 22, 14) * u}px)`, opacity: frame < hl - 6 ? 0 : 1}}>
                <Highlighter x={0} y={0} rot={24} color={st.accent} />
              </div>
            </div>
          </div>
          <PaperClip x={1500 + hash01(s) * 160} y={-40} rot={-12 + hash01(s + 1) * 10} scale={1.25} />
          <Stamp x={120 + hash01(s + 5) * 80} y={720} rot={-14 + hash01(s + 6) * 10} color={ink} word="EXHIBIT" ring="LINE ITEM · FROM THE RECORD · " size={260} opacity={0.6} />
        </AbsoluteFill>
        {props.source ? <Tape x={1100} y={tapeY} rot={-1.6} text={str(props.source)} ink={p.ink} /> : null}
      </AbsoluteFill>
    );
  }
  // no scan: the words typeset on the sheet, swept the same way
  const text = stripOuterQuotes(props.text);
  const h = str(props.highlight);
  const at = h ? text.toLowerCase().indexOf(h.toLowerCase()) : -1;
  const parts = at >= 0 ? [text.slice(0, at), text.slice(at, at + h.length), text.slice(at + h.length)] : [text, '', ''];
  const size = text.length > 120 ? 58 : 70;
  return (
    <AbsoluteFill style={{overflow: 'hidden'}}>
      <AbsoluteFill style={{transform: `scale(${push})`, transformOrigin: '40% 50%'}}>
        <div style={{position: 'absolute', left: 150 * u, top: 70 * u, width: 1560 * u, height: 1200 * u, transform: `rotate(${rot * 0.6}deg)`, background: p.paper,
          boxShadow: `0 ${2 * u}px ${3 * u}px rgba(40,25,10,0.35), ${10 * u}px ${30 * u}px ${60 * u}px rgba(40,25,10,0.4)`, overflow: 'hidden'}}>
          <Img src={paperTexture((s + 1) % 4)} style={{position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover', mixBlendMode: 'multiply', opacity: 0.2}} />
          {props.doc_label ? (
            <div style={{position: 'absolute', left: 120 * u, top: 110 * u, fontFamily: st.label, fontWeight: 700, fontSize: 20 * u, letterSpacing: '0.24em',
              textTransform: 'uppercase', color: alpha(p.ink, 0.6), borderBottom: `${2 * u}px solid ${alpha(p.ink, 0.35)}`, paddingBottom: 10 * u}}>{str(props.doc_label)}</div>
          ) : null}
          <div style={{position: 'absolute', left: 120 * u, top: 220 * u, width: 1300 * u, fontFamily: st.serif, fontSize: size * u, lineHeight: 1.42, color: p.ink}}>
            {parts[0]}
            <span style={{backgroundImage: `linear-gradient(${alpha(hlColor, 0.8)}, ${alpha(hlColor, 0.8)})`, backgroundRepeat: 'no-repeat',
              backgroundSize: `${sweep * 100}% 72%`, backgroundPosition: '0 70%', WebkitBoxDecorationBreak: 'clone', boxDecorationBreak: 'clone'}}>{parts[1]}</span>
            {parts[2]}
          </div>
        </div>
        <Highlighter x={1180} y={940} rot={-10} color={st.accent} />
      </AbsoluteFill>
      {props.source ? <Tape x={170} y={tapeY} rot={1.2} text={str(props.source)} ink={p.ink} /> : null}
    </AbsoluteFill>
  );
};

/** A photograph as a print lying on the desk: big, at an angle, a second print under it, a clip, the place and year
 * written on the border and the credit on tape. Takes photo_prop props. */
/** A print's focus, on the schema's 0-100 scale (as PhotoProp reads it), clamped. Was read as 0-1 and multiplied by
 *  100: focus 50/45 put the picture at 5000%/4500%, off its print, and the print rendered blank. Exported for the test. */
export const printFocus = (v: unknown, fallback: number): number => {
  const n = Number(v);
  return Number.isFinite(n) && v !== null && v !== undefined && v !== '' ? Math.max(0, Math.min(100, n)) : fallback;
};

/** The words written on a print's border: 'title, year', the year alone when there is no title (was ', 1957'),
 *  the title alone when there is no year. Exported for the test. */
export const printCaption = (title: unknown, pill: unknown): string => [str(title).trim(), str(pill).trim()].filter(Boolean).join(', ');

export const DeskPrint: React.FC<CP> = ({props, duration, spec}) => {
  const {u, bottom} = useTheme();
  const st = useStage();
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const p = worldPalette(spec);
  const s = seedNum(spec);
  const src = str(props.src);
  const portrait = props.aspect === 'portrait';
  const W0 = portrait ? 640 : 1160;
  const H0 = portrait ? 820 : 760;
  const rot = (hash01(s + 2) - 0.5) * 7 + (hash01(s + 9) > 0.5 ? 2 : -2);
  const x0 = portrait ? 560 + hash01(s + 4) * 300 : 300 + hash01(s + 4) * 220;
  const k = spring({frame: frame - 2, fps, config: {damping: 14, stiffness: 120}});
  const push = interpolate(frame, [0, Math.max(1, duration)], [1, 1.04]);
  const bw = props.treatment === 'bw' || props.treatment === 'duotone';
  const border = 34;
  return (
    <AbsoluteFill style={{overflow: 'hidden', transform: `scale(${push})`, transformOrigin: '50% 50%'}}>
      {/* the print under it */}
      <div style={{position: 'absolute', left: (x0 + 90) * u, top: 70 * u, width: (W0 * 0.9) * u, height: (H0 * 0.9) * u, background: mix(p.paper, '#D8D0C0', 0.4),
        transform: `rotate(${rot + 6}deg)`, boxShadow: `0 ${3 * u}px ${8 * u}px rgba(40,25,10,0.35)`}} />
      <div style={{position: 'absolute', left: x0 * u, top: (44 + (1 - k) * 60) * u, width: W0 * u, height: H0 * u, background: '#F7F3EA', padding: border * u,
        paddingBottom: border * 2.6 * u, boxSizing: 'border-box', transform: `rotate(${rot}deg)`,
        boxShadow: `0 ${2 * u}px ${3 * u}px rgba(40,25,10,0.4), ${14 * u}px ${32 * u}px ${60 * u}px rgba(40,25,10,0.45)`}}>
        {src ? <Img src={resolveSrc(src)} style={{display: 'block', width: '100%', height: '100%', objectFit: 'cover',
          objectPosition: `${printFocus(props.focus_x, 50)}% ${printFocus(props.focus_y, 45)}%`,
          filter: bw ? 'grayscale(1) contrast(1.08) sepia(0.12)' : 'saturate(0.85) contrast(1.04) sepia(0.08)'}} /> : null}
        <Img src={paperTexture((s + 3) % 4)} style={{position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover', mixBlendMode: 'multiply', opacity: 0.18}} />
        {/* written on the border: the place, the year */}
        <div style={{position: 'absolute', left: border * u, bottom: border * 0.55 * u, fontFamily: st.serif, fontStyle: 'italic', fontSize: 44 * u, color: mix(p.ink, '#2B3A67', 0.5),
          whiteSpace: 'nowrap', transform: 'rotate(-0.6deg)'}}>{printCaption(props.title, props.pill)}</div>
      </div>
      <PaperClip x={x0 + W0 * 0.62} y={0} rot={rot + 4} scale={1.3} />
      {props.caption || props.subtitle ? <Tape x={1180} y={Math.min(940, bottom - 60)} rot={-1.4} w={640} text={str(props.caption ?? props.subtitle)} ink={p.ink} /> : null}
    </AbsoluteFill>
  );
};

/** A type card in the Spotlight: the words set as large as the frame allows, balanced over lines, never cropped.
 * Takes hero_number props with `text`.
 * Was (salad-oil film, 57 cards): lines cut by equal word count ("THE CASH A / POSITION DEMANDS") and every line
 * faded up from opacity 0 starting on frame 2, so each cut showed ~8 frames of an empty colour field. Lines now
 * break where the phrase does (linebreak.ts) and arrive from SPOT_TYPE_FLOOR: the words are on the cut frame. */
export const SPOT_TYPE_FLOOR = 0.45;
/** SpotType's block (1080p): under the chapter tag (top) and at least `gap` px above the caption pill, whose top is
 *  ~62 px under the theme's caption-safe foot (`bottom`), allowing for the beat's push-in. A three-line card centred
 *  in the whole frame ended ~25 px over the pill (caption crowding). */
export const SPOT_TYPE = {top: 110, pill: 30, pillGap: 22, lead: 0.98, gap: 40, pillTop: 62, push: 1.045, focus: 0.46};
/** The card's size and top: `fit` is the width-fitted size; the block (pill + n lines) is shrunk to fit between the
 *  top and the foot and centred there. Exported for the test. */
export const spotTypeLayout = (fit: number, n: number, pill: boolean, foot: number): {size: number; top: number; end: number} => {
  // the lowest the block may end, before the push-in carries it down toward the pill
  const pillTop = foot + SPOT_TYPE.pillTop;
  const fy = 1080 * SPOT_TYPE.focus;
  const floor = fy + (pillTop - SPOT_TYPE.gap - fy) / SPOT_TYPE.push;
  const ph = pill ? SPOT_TYPE.pill * 1.2 + SPOT_TYPE.pillGap : 0;
  const room = floor - SPOT_TYPE.top;
  const size = Math.floor(Math.min(fit, (room - ph) / (Math.max(1, n) * SPOT_TYPE.lead)));
  const h = ph + n * size * SPOT_TYPE.lead;
  const top = SPOT_TYPE.top + (room - h) / 2;
  return {size, top, end: top + h};
};

export const SpotType: React.FC<CP> = (cp) =>
  // a type card's other house treatments (typed, turn, stamp: TypeCard.tsx) are set on the Spotlight's field too
  cp.props?.treatment && cp.props.treatment !== 'slab' ? <TypeCard props={cp.props} duration={cp.duration} /> : <SpotSlab {...cp} />;

const SpotSlab: React.FC<CP> = ({props, spec}) => {
  const {u, bottom} = useTheme();
  const st = useStage();
  const frame = useCurrentFrame();
  const p = worldPalette(spec);
  const text = str(props.text).toUpperCase().split(/\s+/).filter(Boolean).join(' ');
  const count = text ? text.split(' ').length : 0;
  // three lines only when no word is left alone on one (breakPhrase): 'AND THE OIL / IS / IN BAYONNE' (u040)
  const lines = breakPhrase(text, count <= 2 ? 1 : count <= 5 ? 2 : 3, (l) => measure(l, st.display, 100, 400));
  const n = lines.length;
  const {size, top} = spotTypeLayout(Math.min(...lines.map((l) => fitSize(l, st.display, 1680, n === 1 ? 420 : n === 2 ? 300 : 220))), n, Boolean(props.pill), bottom);
  return (
    <AbsoluteFill style={{paddingLeft: 110 * u, paddingTop: top * u}}>
      {props.pill ? <div style={{fontFamily: st.label, fontWeight: 700, fontSize: SPOT_TYPE.pill * u, lineHeight: 1.2, letterSpacing: '0.24em', textTransform: 'uppercase', color: p.ink, marginBottom: SPOT_TYPE.pillGap * u, opacity: 0.85}}>{str(props.pill)}</div> : null}
      {lines.map((l, i) => {
        const r = ramp(frame, i * 4, 12);
        return (
          <div key={i} style={{fontFamily: st.display, fontSize: size * u, lineHeight: 0.98, color: p.ink, letterSpacing: '-0.015em', whiteSpace: 'nowrap',
            opacity: SPOT_TYPE_FLOOR + (1 - SPOT_TYPE_FLOOR) * r, transform: `translateY(${-(1 - r) * 18 * u}px)`}}>{l}</div>
        );
      })}
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------------------------------------ the Archive

/** A comparison inked as ledger entries over a ruled total, the figure that matters circled in red. Takes
 * comparison props ({kicker, title, left, right, source}). */
export const LedgerEntries: React.FC<CP> = ({props, spec}) => {
  const {u, width, height} = useTheme();
  const st = useStage();
  const frame = useCurrentFrame();
  const sync = useSync();
  const p = worldPalette(spec);
  const red = p.accent;
  const blue = mix('#5F86A8', p.paper, 0.2);
  const rows = [props.left, props.right].filter(Boolean) as Record<string, unknown>[];
  const step = 92;
  const top = 150;
  const land = sync.frameOf('land', 'right') ?? 22;
  const writes = [ramp(frame, 4, 16), ramp(frame, Math.max(10, land - 12), 14)];
  const total = ramp(frame, land + 2, 10);
  const circle = ramp(frame, land + 10, 16);
  const hot = Math.max(0, rows.findIndex((r) => r.tone === 'accent'));
  const v = rows.map((r) => num(r.value));
  const diff = rows.length === 2 ? {...rows[0], value: Math.abs(v[0] - v[1]), tone: undefined} : null;
  const money = 1780;
  const y0 = top + step * 3;
  return (
    <AbsoluteFill>
      <svg width={width} height={height} style={{position: 'absolute', inset: 0}}>
        {Array.from({length: 11}).map((_, i) => <line key={i} x1={0} x2={width} y1={(top + i * step) * u} y2={(top + i * step) * u} stroke={blue} strokeOpacity={0.55} strokeWidth={1.3 * u} />)}
        {[150, 158].map((x) => <line key={x} x1={x * u} x2={x * u} y1={0} y2={height} stroke={red} strokeOpacity={0.6} strokeWidth={1.5 * u} />)}
        {[1180, 1196].map((x) => <line key={x} x1={x * u} x2={x * u} y1={0} y2={height} stroke={red} strokeOpacity={0.45} strokeWidth={1.3 * u} />)}
      </svg>
      {/* the page head: date in the margin, the heading in the clerk's hand */}
      <div style={{position: 'absolute', left: 190 * u, top: (top + step - 74) * u, fontFamily: st.serif, fontStyle: 'italic', fontSize: 58 * u, color: p.ink}}>{str(props.title)}</div>
      <div style={{position: 'absolute', left: 1230 * u, top: (top + step - 48) * u, fontFamily: st.label, fontWeight: 700, fontSize: 20 * u, letterSpacing: '0.2em',
        textTransform: 'uppercase', color: alpha(p.ink, 0.7)}}>{str(props.kicker)}</div>
      {rows.map((r, i) => {
        const y = y0 + i * step * 2;
        return (
          <div key={i} style={{position: 'absolute', left: 0, top: 0, width: '100%', height: '100%', clipPath: `inset(0 ${(1 - writes[i]) * 100}% 0 0)`}}>
            <div style={{position: 'absolute', left: 190 * u, top: (y - 62) * u, fontFamily: st.serif, fontStyle: 'italic', fontSize: 50 * u, color: p.ink}}>{str(r.label)}</div>
            {r.caption ? <div style={{position: 'absolute', left: 194 * u, top: (y + 14) * u, fontFamily: st.label, fontWeight: 700, fontSize: 17 * u, letterSpacing: '0.16em',
              textTransform: 'uppercase', color: alpha(p.ink, 0.55)}}>{str(r.caption)}</div> : null}
            <div style={{position: 'absolute', right: (width / u - money) * u, top: (y - 70) * u, fontFamily: st.serif, fontSize: 64 * u, color: p.ink,
              fontVariantNumeric: 'tabular-nums', letterSpacing: '0.01em'}}>{longMoney(r)}</div>
          </div>
        );
      })}
      {/* the total: single rule over, double rule under, the difference in the money column */}
      {diff ? (
        <>
          <svg width={width} height={height} style={{position: 'absolute', inset: 0}}>
            <line x1={1230 * u} x2={(1230 + 550 * total) * u} y1={(y0 + step * 3 - 22) * u} y2={(y0 + step * 3 - 22) * u} stroke={p.ink} strokeWidth={2.4 * u} />
            {[0, 9].map((d) => <line key={d} x1={1230 * u} x2={(1230 + 550 * total) * u} y1={(y0 + step * 4 + 8 + d) * u} y2={(y0 + step * 4 + 8 + d) * u} stroke={p.ink} strokeWidth={2 * u} />)}
          </svg>
          <div style={{position: 'absolute', left: 190 * u, top: (y0 + step * 4 - 62) * u, opacity: total, fontFamily: st.serif, fontStyle: 'italic', fontSize: 50 * u, color: alpha(p.ink, 0.8)}}>
            Difference
          </div>
          <div style={{position: 'absolute', right: (width / u - money) * u, top: (y0 + step * 4 - 70) * u, opacity: total, fontFamily: st.serif, fontSize: 64 * u, color: p.ink,
            fontVariantNumeric: 'tabular-nums'}}>{longMoney(diff)}</div>
        </>
      ) : null}
      {/* the one mark: the figure that matters circled in red ink */}
      <svg width={width} height={height} style={{position: 'absolute', inset: 0, overflow: 'visible'}}>
        <path d={(() => {
          const cy = (y0 + hot * step * 2 - 32) * u;
          const cx = 1500 * u;
          const rx = 330 * u;
          const ry = 62 * u;
          return `M ${cx + rx * 0.9} ${cy - ry * 0.7} C ${cx + rx * 1.15} ${cy + ry * 0.3}, ${cx + rx * 0.4} ${cy + ry * 1.25}, ${cx - rx * 0.3} ${cy + ry * 1.05} ` +
            `C ${cx - rx * 1.1} ${cy + ry * 0.9}, ${cx - rx * 1.12} ${cy - ry * 0.8}, ${cx - rx * 0.2} ${cy - ry * 1.12} C ${cx + rx * 0.5} ${cy - ry * 1.3}, ${cx + rx} ${cy - ry * 0.95}, ${cx + rx * 1.02} ${cy - ry * 0.2}`;
        })()} fill="none" stroke={red} strokeWidth={4.5 * u} strokeLinecap="round" pathLength={1} strokeDasharray={1} strokeDashoffset={1 - circle} />
      </svg>
      {props.source ? <div style={{position: 'absolute', left: 190 * u, bottom: 70 * u, fontFamily: st.label, fontWeight: 700, fontSize: 16 * u, letterSpacing: '0.18em',
        textTransform: 'uppercase', color: alpha(p.ink, 0.5)}}>{str(props.source)}</div> : null}
    </AbsoluteFill>
  );
};

/** The certificate's figure is on the cut frame as an outline at this stroke opacity (a quiet fill), engraved on the
 *  land. */
export const ENGRAVED_CUT_FLOOR = 0.35;
/** The certificate border's top (1080p): its corner medallion (r 30) clears the chapter tag's foot (y 70). */
export const ENGRAVED_TOP = 120;

/** The certificate's vertical layout (1080p): the figure's centre `cy` (560, lifted so the sub (46px) and the source
 *  slug (SMALL_TYPE.source) end above `bottom`, the theme's caption-safe foot) and the source's baseline `srcY`. Was: the source
 *  at y~950 and a 440px figure's sub at ~880, under the caption pill (salad_back u024, u145). Exported for the test:
 *  the sub ends at cy + size/2 + 50 + 58, the source spans srcY - 24 .. srcY. */
export const engravedLayout = (size: number, sub: boolean, bottom: number): {cy: number; srcY: number} => {
  const srcY = bottom - 22;
  return {cy: Math.min(560, srcY - 40 - (sub ? 50 + 58 : 30) - size * 0.5), srcY};
};

/** A hero number engraved like a banknote: hatched numerals over a guilloche, a frame with corner rosettes, the
 * date as an inked stamp. Takes hero_number props. */
export const EngravedNumber: React.FC<CP> = ({props, duration, spec}) => {
  const {u, width, height, bottom} = useTheme();
  const st = useStage();
  const frame = useCurrentFrame();
  const p = worldPalette(spec);
  const s = seedNum(spec);
  const land = useSync().frameOf('land') ?? 14;
  const text = figure(props);
  const size = fitSize(text, st.display, 1180, 440);
  const subEcho = useCaptionEcho(str(props.sub), duration);
  const sub = heroSubStands(props.sub) && !subEcho ? str(props.sub) : '';
  const {cy, srcY} = engravedLayout(size, !!sub, bottom);
  const engrave = ramp(frame, Math.max(0, land - 10), 16);
  const rule = ramp(frame, land + 4, 12);
  const id = `eng${s}`;
  const ink = p.ink;
  return (
    <AbsoluteFill>
      <Guilloche cx={960} cy={cy - 40} r={470} color={ink} opacity={0.13} seed={s} />
      <svg width={width} height={height} style={{position: 'absolute', inset: 0}}>
        <defs>
          <pattern id={id} width={6 * u} height={6 * u} patternUnits="userSpaceOnUse" patternTransform="rotate(0)">
            <rect width={6 * u} height={3.1 * u} fill={ink} />
          </pattern>
          <clipPath id={`${id}c`}><rect x={0} y={0} width={width * engrave} height={height} /></clipPath>
        </defs>
        {/* the note's frame: double rule, corner rosettes */}
        {/* the border's top sits under the chapter tag (22px, y 34..70): at y 90 the top-left medallion was under it (u024) */}
        <rect x={110 * u} y={ENGRAVED_TOP * u} width={width - 220 * u} height={(990 - ENGRAVED_TOP) * u} fill="none" stroke={ink} strokeOpacity={0.6} strokeWidth={2 * u} />
        <rect x={124 * u} y={(ENGRAVED_TOP + 14) * u} width={width - 248 * u} height={(990 - ENGRAVED_TOP - 28) * u} fill="none" stroke={ink} strokeOpacity={0.45} strokeWidth={1 * u} />
        {[[110, ENGRAVED_TOP], [1810, ENGRAVED_TOP], [110, 990], [1810, 990]].map(([x, y], i) => (
          <g key={i}>
            <circle cx={x * u} cy={y * u} r={30 * u} fill={p.paper} stroke={ink} strokeOpacity={0.6} strokeWidth={1.4 * u} />
            <circle cx={x * u} cy={y * u} r={20 * u} fill="none" stroke={ink} strokeOpacity={0.5} strokeWidth={0.9 * u} strokeDasharray={`${2 * u} ${2 * u}`} />
          </g>
        ))}
        {/* the figure's outline is on the cut frame (ENGRAVED_CUT_FLOOR), the engraving wipes in over it on the land.
            Was: an empty certificate until the figure was said (salad_back u145: 84 frames of blank note) */}
        <text x={width / 2} y={(cy + size * 0.36) * u} textAnchor="middle" fontFamily={st.display} fontSize={size * u} fill="none" stroke={ink}
          strokeOpacity={ENGRAVED_CUT_FLOOR} strokeWidth={2.2 * u}>{text}</text>
        <g clipPath={`url(#${id}c)`}>
          <text x={width / 2} y={(cy + size * 0.36) * u} textAnchor="middle" fontFamily={st.display} fontSize={size * u} fill={`url(#${id})`} stroke={ink} strokeWidth={2.2 * u}>{text}</text>
        </g>
        {/* the accent: one red double rule under the figure, the ledger's mark for a total */}
        {[0, 12].map((d) => <line key={d} x1={(960 - 420 * rule) * u} x2={(960 + 420 * rule) * u} y1={(cy + size * 0.5 + d) * u} y2={(cy + size * 0.5 + d) * u} stroke={p.accent} strokeWidth={3 * u} />)}
      </svg>
      {props.pill && pillQualifies(props.pill) ? (
        // a qualifier is the start of the figure's phrase: right over the figure's cap height, centred on it, scaled
        // with it (u024: 'MORE THAN' in 22px caps at the certificate's head, far over '$4')
        <div style={{position: 'absolute', left: 0, right: 0, top: (cy - size * 0.46 - 14 - qualifierSize(size) * 1.15) * u, textAlign: 'center',
          fontFamily: st.serif, fontStyle: 'italic', fontSize: qualifierSize(size) * u, lineHeight: 1.15, color: ink}}>{str(props.pill)}</div>
      ) : props.pill ? (
        <div style={{position: 'absolute', left: 0, right: 0, top: 168 * u, display: 'flex', justifyContent: 'center', alignItems: 'center', gap: 22 * u,
          fontFamily: st.label, fontWeight: 700, fontSize: 22 * u, letterSpacing: '0.34em', textTransform: 'uppercase', color: ink}}>
          <div style={{width: 120 * u, height: 1.5 * u, background: ink}} />{str(props.pill)}<div style={{width: 120 * u, height: 1.5 * u, background: ink}} />
        </div>
      ) : null}
      {sub ? <div style={{position: 'absolute', left: 0, right: 0, top: (cy + size * 0.5 + 50) * u, textAlign: 'center', fontFamily: st.serif, fontStyle: 'italic',
        fontSize: 46 * u, color: ink, opacity: rule}}>{sub}</div> : null}
      {props.source ? <div style={{position: 'absolute', left: 0, right: 0, top: (srcY - SMALL_TYPE.source) * u, textAlign: 'center', fontFamily: st.label, fontWeight: 700,
        fontSize: SMALL_TYPE.source * u, letterSpacing: '0.24em', textTransform: 'uppercase', color: alpha(ink, 0.75)}}>{str(props.source)}</div> : null}
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------------------------------------ the Spotlight

/** Type as image: the number so big it runs off the frame. Takes hero_number props. */
export const SPOT_BLEED_MAX = 900;
/** 1080p y the figure's baseline never goes below: the top of the caption band, so captions never cross the digits. */
export const SPOT_BLEED_BASELINE = 832;  // was 860, then 846: under the push the "$" descender of a 276px "$233,509.93" still ended 3px into the caption pill (ep02 u038)
/** 1080p px at least between the figure and the frame edge on its side: no glyph is cut. */
export const SPOT_BLEED_MARGIN = 60;
/** 1080p room a sub takes under the bleed figure (46px italic line + air): the figure's baseline rises by it. */
export const SPOT_SUB_ROOM = 100;
/** 1080p y the bleed figure's ink (with its qualifier over it and its sub under it) is centred on: the frame's optical
 *  centre, a little above the middle, where the beat's push-in focuses (focus_y 0.46). */
export const SPOT_BLEED_CENTRE = 497;
/** The display face's ink around the baseline, share of the size: the '$' rises 0.81 and drops 0.14 (measured). */
export const SPOT_INK = {up: 0.81, down: 0.14};
/** The bleed figure's gutter on its side (1080p px; `figureWidth` as drawn): centred across the frame, never closer
 *  to its edge than SPOT_BLEED_MARGIN. Was: always SPOT_BLEED_MARGIN, so a max-size "$8M" hugged its side with the
 *  far third empty (salad u079). Exported for the test. */
export const spotBleedGutter = (figureWidth: number): number => Math.max(SPOT_BLEED_MARGIN, (1920 - figureWidth) / 2);
/** The bleed figure's baseline: its group centred on SPOT_BLEED_CENTRE, never below `floor` (the caption band's top,
 *  less the sub's room). Was: always ON the floor, so a long figure fitted by width (a 264px "$233,509.93", ep02
 *  u038) sat on the caption band with the top 57% of the frame empty green, a fallen picture. A group too tall to
 *  centre (a qualifier over a figure whose floor a sub raised) stands on its floor. `above` / `below`: the group's
 *  ink over / under the baseline. Exported for the test. */
export const spotBleedBase = (floor: number, above: number, below: number): number =>
  Math.min(floor, SPOT_BLEED_CENTRE + (above - below) / 2);
/** The bleed figure's entrance scale for spring progress k: from 0.9 to 1, never past 1 (an overshoot would push
 *  the figure past its gutter). Exported for the test. */
export const spotBleedScale = (k: number): number => 0.9 + 0.1 * Math.min(1, Math.max(0, k));
export const SpotBleed: React.FC<CP> = ({props, duration, spec}) => {
  const {u} = useTheme();
  const st = useStage();
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const p = worldPalette(spec);
  const s = seedNum(spec);
  const land = useSync().frameOf('land') ?? 14;
  const text = figure(props);
  const k = spring({frame: frame - (land - 6), fps, config: {damping: 11, stiffness: 190}});
  // the figure overruns the frame at ONE SIDE (type as image) but every glyph stays readable. Was: it also ran 22%
  // off the bottom, through the caption band: "$40M" / "$8M" with their feet cut and the caption painted across
  // the digits. Its baseline now sits on the caption band's top edge (SPOT_BLEED_BASELINE). And it was fitted
  // to 1980px and hung 5% past one edge, drifting further out: the "$" of "$40M" / "$8M" was cut by the left edge
  // (x=-86). It now fills the frame between SPOT_BLEED_MARGIN gutters and drifts inward, away from its edge.
  const subEcho = useCaptionEcho(str(props.sub), duration);
  const sub = heroSubStands(props.sub) && !subEcho ? str(props.sub) : '';
  const floor = SPOT_BLEED_BASELINE - (sub ? SPOT_SUB_ROOM : 0);
  // with a sub the figure's baseline rises: its '$' (0.85 of the size above the baseline) keeps 150px of headroom
  // a qualifier pill ('More than') stands right over the figure on its side, so the figure leaves it room under the tag
  const qual = pillQualifies(props.pill);
  const size = Math.min(SPOT_BLEED_MAX, sub ? (floor - 150) / 0.85 : SPOT_BLEED_MAX, qual ? (floor - 8 - 84 * 1.15 - 110) / 0.86 : SPOT_BLEED_MAX,
    fitSize(text, st.display, 1920 - 2 * SPOT_BLEED_MARGIN - 40, SPOT_BLEED_MAX));
  // the figure (with its qualifier over it and its sub under it) on the optical centre; the floor only stops it
  const base = spotBleedBase(floor, qual ? 0.86 * size + 8 + qualifierSize(size) * 1.15 : SPOT_INK.up * size,
    sub ? 0.05 * size + 10 + 46 * 1.15 : SPOT_INK.down * size);
  const right = hash01(s) > 0.5;
  const drift = interpolate(frame, [0, Math.max(1, duration)], [0, right ? -30 : 30]);
  // its side gutter: SPOT_BLEED_MARGIN when it fills the width, else the figure is centred across the frame (a
  // max-size "$8M" hugged its side with the far third empty, salad u079; it no longer runs off its edge)
  const gutter = spotBleedGutter(measure(text, st.display, size, 400) * 0.97);
  const shadow = mix(p.ground, '#000000', 0.38);
  // The sub sits UNDER the figure, on its side, or is dropped (heroSubStands). Was: it hung in the opposite top
  // corner, 700-900px from the figure: '90%' with no label and 'of them' floating top-right (salad_back u068),
  // the lone hedge 'about' (u023, u061), half a clause 'of capital is short' (u079).
  return (
    <AbsoluteFill style={{overflow: 'hidden'}}>
      <div style={{position: 'absolute', [right ? 'right' : 'left']: gutter * u, top: (base - 0.98 * size) * u, whiteSpace: 'nowrap', fontFamily: st.display,
        fontSize: size * u, lineHeight: 1.2, color: p.ink, letterSpacing: '-0.03em',
        textShadow: `${0.018 * size * u}px ${0.018 * size * u}px 0 ${shadow}`,
        // the entrance grows from its baseline corner: it never rises from below (was: 120px low on the cut, the
        // caption pill over the "4" and "0" of $40M until the spring settled, u061)
        transformOrigin: `${right ? '100%' : '0%'} ${0.98 * size * u}px`,  // its baseline: every glyph moves toward it
        transform: `translateX(${drift * u}px) scale(${spotBleedScale(k)})`, opacity: 0.45 + 0.55 * Math.min(1, Math.max(0, k))}}>{text}</div>
      <div style={{position: 'absolute', [right ? 'left' : 'right']: 96 * u, top: 96 * u, maxWidth: 1300 * u, textAlign: right ? 'left' : 'right', opacity: ramp(frame, land, 12)}}>
        {props.pill && !qual ? <div style={{fontFamily: st.label, fontWeight: 700, fontSize: 22 * u, letterSpacing: '0.28em', textTransform: 'uppercase', color: p.ink, marginBottom: 14 * u}}>{str(props.pill)}</div> : null}
      </div>
      {qual ? (
        // the qualifier is the start of the figure's phrase: at the figure's left edge, right over its '$' (0.86 of the size
        // above the baseline), scaled with it. Was: 22px caps in the opposite top corner, far from the figure (u024)
        <div style={{position: 'absolute', left: (right ? 1920 - gutter - measure(text, st.display, size, 400) * 0.97 + 12 : gutter + 12) * u,
          top: (base - 0.86 * size - 8 - qualifierSize(size) * 1.15) * u,
          fontFamily: st.serif, fontStyle: 'italic', fontSize: qualifierSize(size) * u, lineHeight: 1.15, color: p.ink, whiteSpace: 'nowrap',
          transform: `translateX(${drift * u}px)`, opacity: 0.45 + 0.55 * Math.min(1, Math.max(0, k))}}>{str(props.pill)}</div>
      ) : null}
      {sub ? <div style={{position: 'absolute', [right ? 'right' : 'left']: (gutter + 12) * u, top: (base + 0.05 * size + 10) * u, maxWidth: 1500 * u,  // under the '$' descender
        fontFamily: st.serif, fontStyle: 'italic', fontSize: 46 * u, lineHeight: 1.15, color: p.ink, whiteSpace: 'nowrap', textAlign: right ? 'right' : 'left',
        opacity: ramp(frame, land, 12)}}>{sub}</div> : null}
    </AbsoluteFill>
  );
};

/** When a split side's figure and caption arrive: with that side's `land` (6 frames before the spoken word), else on
 *  the cut. Was: both figures on the cut, so ep01 u025's right side read '80%' six seconds before the line said it
 *  (a planner merge of two spoken figures into one card). The label stays from the cut: it sets up the question.
 *  Exported for the test. */
export const spotSplitShowAt = (land: number | undefined) => (land === undefined ? 0 : Math.max(0, land - 6));

/** A split field: each side of the comparison owns its share of the frame, the split lands on the spoken figure.
 * Takes comparison props. */
export const SpotSplit: React.FC<CP> = ({props, spec}) => {
  const {u, width} = useTheme();
  const st = useStage();
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const p = worldPalette(spec);
  const L = props.left as Record<string, unknown>;
  const R = props.right as Record<string, unknown>;
  const a = Math.max(1e-9, num(L?.value, 1));
  const b = Math.max(1e-9, num(R?.value, 1));
  const share = Math.min(0.78, Math.max(0.22, a / (a + b)));
  const land = useSync().frameOf('land', 'right') ?? 18;
  const k = spring({frame: frame - land, fps, config: {damping: 13, stiffness: 160}});
  const split = 0.5 + (share - 0.5) * k;
  const xw = split * width;
  const cream = '#F3ECDD';
  const fl = fitSize(figure(L), st.display, (share * 1920) * 0.8, 400);
  const fr = Math.max(90, fl * (b / a));
  const sync = useSync();
  const side = (r: Record<string, unknown>, fg: string, x0: number, w: number, fs: number, which: 'left' | 'right') => {
    const shown = ramp(frame, spotSplitShowAt(sync.frameOf('land', which)), 6);
    return (
    <div style={{position: 'absolute', left: x0, top: 0, width: w, height: '100%', overflow: 'hidden'}}>
      <div style={{position: 'absolute', left: 80 * u, top: 150 * u, fontFamily: st.label, fontWeight: 700, fontSize: 22 * u, letterSpacing: '0.24em', textTransform: 'uppercase', color: fg,
        whiteSpace: 'nowrap'}}>{str(r.label)}</div>
      <div style={{position: 'absolute', left: 72 * u, top: 560 * u - fs * 0.62 * u, fontFamily: st.display, fontSize: fs * u, lineHeight: 1, color: fg, whiteSpace: 'nowrap',
        letterSpacing: '-0.02em', opacity: shown}}>{figure(r)}</div>
      {r.caption ? <div style={{position: 'absolute', left: 80 * u, top: (560 + fs * 0.5) * u, fontFamily: st.serif, fontStyle: 'italic', fontSize: 38 * u, color: alpha(fg, 0.85),
        whiteSpace: 'nowrap', opacity: shown}}>{str(r.caption)}</div> : null}
    </div>
    );
  };
  return (
    <AbsoluteFill style={{overflow: 'hidden'}}>
      <div style={{position: 'absolute', left: xw, top: 0, right: 0, bottom: 0, background: cream}}>
        <Img src={paperTexture(2)} style={{position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover', mixBlendMode: 'multiply', opacity: 0.25}} />
      </div>
      {side(L, p.ink, 0, xw, fl, 'left')}
      {side(R, '#1B1A17', xw, width - xw, fr, 'right')}
      <div style={{position: 'absolute', left: xw - 3 * u, top: 0, bottom: 0, width: 6 * u, background: st.accent}} />
      {props.source ? <div style={{position: 'absolute', right: 70 * u, bottom: 64 * u, fontFamily: st.label, fontWeight: 700, fontSize: 15 * u, letterSpacing: '0.2em',
        textTransform: 'uppercase', color: alpha('#1B1A17', 0.55)}}>{str(props.source)}</div> : null}
    </AbsoluteFill>
  );
};

/** Words the bleed never sets: pronouns, auxiliaries, function words (the background read 'IT HAD BORROWED', u023). */
const SPOT_SKIP = new Set(('a an the and or but nor so yet of to in on at by for from with into onto over under than as that this these those ' +
  'it its it\'s he him his she her hers they them their we us our you your i me my who whom whose which what ' +
  'is was are were be been being am has had have having do does did will would can could shall should may might must ' +
  'not no very also just then there here when where while if all some any each both such own same only up out about ' +
  'against after before between through during without within around across along')
  .split(' '));
/** Determiners: a noun after one reads alone ('the oil', 'these brokerage houses'). */
const SPOT_MONTH = /^(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*$/i;
const SPOT_DET = new Set('the a an this that these those its their his her our your my each every'.split(' '));
/** The bleed's words: ONE noun phrase from the highlight that reads alone, at most SPOT_WORDS.max words: a figure
 *  ('$20,000,000', one word with its commas, u109), else a name ('IRA HAUPT'), else a noun with its modifier or its
 *  determiner ('FULL DISCRETION', 'BROKERAGE HOUSES', 'OIL' after 'the'). None reads alone: no bleed ([]). Was: the
 *  phrase's content words wherever they stood, which read as junk ('FULL DISCRETION USE', 'FUTURE UAL MPH', ep01/ep02)
 *  or as a sentence fragment ('IT HAD BORROWED', u023). Exported for the test. */
export const spotWordsPick = (phrase: string): string[] => {
  const raw = str(phrase).replace(/[\u2018\u2019]/g, "'").replace(/[\u201c\u201d"]/g, ' ').split(/\s+/)
    .map((w) => w.replace(/^[^A-Za-z0-9$&]+/, '').replace(/[^A-Za-z0-9%&]+$/, '')).filter(Boolean);
  const isFig = (w: string) => /\d/.test(w);
  const skip = (w: string) => !isFig(w) && SPOT_SKIP.has(w.toLowerCase());
  const acronym = (w: string) => !isFig(w) && w.length >= 2 && /^[A-Z&]+$/.test(w) && w !== '&';
  const title = (w: string) => /^[A-Z][a-z]/.test(w) || w === '&';
  const verbish = (w: string) => /(ed|ing)$/i.test(w);
  const up = (ws: string[]) => ws.map((w) => (isFig(w) ? w.replace(/[^0-9$%.,]/g, '') : w.toUpperCase()));
  // a figure reads alone: an amount, a share, a year, or a day with its month ('NOV 20'); a bare '20' does not
  for (let i = 0; i < raw.length; i++) {
    const w = raw[i];
    if (!isFig(w)) continue;
    if (i > 0 && SPOT_MONTH.test(raw[i - 1])) return up([raw[i - 1], w]);
    if (/[$%,]/.test(w) || /^\d{4}$/.test(w)) return up([w]);
  }
  // runs of content words: a function word or an acronym ends a run ('UAL' reads as noise on its own)
  const runs: {ws: string[]; at: number; det: boolean}[] = [];
  let cur: string[] = [];
  let at = 0;
  const close = (i: number) => {
    if (cur.length) runs.push({ws: cur, at, det: at > 0 && SPOT_DET.has(raw[at - 1].toLowerCase())});
    cur = [];
    at = i + 1;
  };
  raw.forEach((w, i) => {
    if (skip(w) || acronym(w) || (w === '&' && !cur.length)) close(i);
    else {
      if (!cur.length) at = i;
      cur.push(w);
    }
  });
  close(raw.length);
  // a name: Title-case words ('Ira Haupt', 'Williston & Beane'); a lone one only mid-phrase (not a sentence's first word)
  for (const r of runs) {
    const name: string[] = [];
    for (const w of r.ws) {
      if (title(w)) name.push(w);
      else break;
    }
    while (name.length && name[name.length - 1] === '&') name.pop();
    if (name.length >= 2 || (name.length === 1 && r.at > 0 && r.ws.length === 1)) return up(name.slice(0, SPOT_WORDS.max));
  }
  // a noun with its modifier, or after a determiner; a trailing verb form is not part of it ('the money moved')
  for (const r of runs) {
    const ws = [...r.ws];
    while (ws.length && verbish(ws[ws.length - 1])) ws.pop();
    if (ws.length >= 2 || (ws.length === 1 && r.det)) return up(ws.slice(-SPOT_WORDS.max));
  }
  return [];
};

/** SpotWords' bleed type: left margin, line advance, the tone toward the ink (0 = the ground), the drift (px). */
export const SPOT_WORDS = {margin: 96, lead: 0.88, tone: 0.2, drift: 40, max: 3, top: 96, minSize: 200, gap: 24};  // top: under the chapter tag
/** The bleed words' layout (1080p): at most SPOT_WORDS.max whole words, one per line, sized so the widest word
 *  (plus the drift) and the stack fit inside the frame: nothing is cut by an edge. `width100` measures a word at
 *  100px. Exported for the test. */
export const spotWordsLayout = (phrase: string, width100: (w: string) => number, maxBottom = 1040): {words: string[]; size: number; top: number} => {
  const all = spotWordsPick(phrase);
  const room = 1920 - 2 * SPOT_WORDS.margin - SPOT_WORDS.drift - 40;
  const fit = (words: string[]) => {
    const byW = Math.min(...words.map((w) => (room / Math.max(1, width100(w))) * 100));
    const byH = (maxBottom - SPOT_WORDS.top) / (words.length * SPOT_WORDS.lead + (1 - SPOT_WORDS.lead));
    return Math.floor(Math.min(560, byW, byH));
  };
  // fewer, larger words rather than a stack of small ones: a word is dropped while the stack would set under 200px
  let words = all;
  while (words.length > 1 && fit(words) < SPOT_WORDS.minSize) words = words.slice(0, -1);
  if (!words.length) return {words, size: 0, top: 0};
  const size = fit(words);
  const h = size * (words.length * SPOT_WORDS.lead + (1 - SPOT_WORDS.lead));
  return {words, size, top: Math.max(SPOT_WORDS.top, (SPOT_WORDS.top + maxBottom - h) / 2)};
};
/** The quote box's opacity on the cut frame: the box is readable from the cut (it faded in on the highlight sync, so
 *  the first ~1 s of salad_back u006 showed only the bleed words and the caption). Exported for the test. */
export const SPOT_QUOTE_CUT_FLOOR = 0.85;
/** 1080p top of SpotWords' quote box (its bottom sits on the caption-safe foot): estimated from the quote's length
 *  (40px italic, ~62 characters a line in the 1148px measure) and the source line. Exported for the test. */
export const spotQuoteTop = (text: string, source: boolean, foot: number): number => {
  const lines = Math.max(1, Math.ceil(text.length / 62));
  return foot - 10 - (36 + lines * 50 + (source ? 40 : 0));
};

/** The quoted words as the picture: the highlight set enormous and cropped, the whole line small under it as the
 * record. Takes doc_quote props. */
export const SpotWords: React.FC<CP> = ({props, duration, spec}) => {
  const {u, bottom} = useTheme();
  const st = useStage();
  const frame = useCurrentFrame();
  const p = worldPalette(spec);
  const quote = stripOuterQuotes(props.text);
  // the words stand ABOVE the quote box, never behind it: a word half under the box read as a cut word ('...AGE', u019)
  const lay = spotWordsLayout(str(props.highlight) || quote, (w) => measure(w, st.display, 100, 400),
    spotQuoteTop(quote, Boolean(props.source), bottom) - SPOT_WORDS.gap);
  const drift = interpolate(frame, [0, Math.max(1, duration)], [0, -SPOT_WORDS.drift]);
  return (
    <AbsoluteFill style={{overflow: 'hidden'}}>
      {/* the words are texture behind the quote (set dressing, for the probe): whole words, stacked inside the frame,
          one tone off the ground. Was: cream at full strength at 560px, cut by the frame on both sides ('HAU', 'INDIC',
          salad_back u006, u017), which read as a broken word competing with the quote box */}
      {/* a flush-left poster: the stacked words and the quote card hold the left third, the rest is its air (balance) */}
      <div data-balance="thirds" style={{display: 'none'}} />
      {lay.words.map((w, i) => (
        <div key={i} data-qc="dressing" style={{position: 'absolute', left: SPOT_WORDS.margin * u, top: (lay.top + i * lay.size * SPOT_WORDS.lead) * u, whiteSpace: 'nowrap',
          fontFamily: st.display, fontSize: lay.size * u, lineHeight: 1, letterSpacing: '-0.02em', color: mix(p.ground, p.ink, SPOT_WORDS.tone),
          opacity: 0.5 + 0.5 * ramp(frame, i * 4, 16), transform: `translateX(${(drift + (1 - ramp(frame, i * 4, 16)) * 40) * u}px)`}}>{w}</div>
      ))}
      <div style={{position: 'absolute', left: 96 * u, bottom: (1080 - bottom + 10) * u, maxWidth: 1200 * u, padding: `${18 * u}px ${26 * u}px`, background: alpha(mix(p.ground, '#000000', 0.45), 0.85),
        opacity: SPOT_QUOTE_CUT_FLOOR + (1 - SPOT_QUOTE_CUT_FLOOR) * ramp(frame, 0, 8)}}>
        <div style={{fontFamily: st.serif, fontStyle: 'italic', fontSize: 40 * u, lineHeight: 1.25, color: p.ink}}>&ldquo;{quote}&rdquo;</div>
        {props.source ? <div style={{marginTop: 10 * u, fontFamily: st.label, fontWeight: 700, fontSize: SMALL_TYPE.source * u, letterSpacing: '0.16em', textTransform: 'uppercase',
          color: alpha(p.ink, 0.78)}}>{str(props.source)}</div> : null}
      </div>
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------------------------------------ the Street

/** The figure painted into the photograph: a ground marking in the picture's own perspective (an apron, a road, a
 * wall). Needs `world.photo`; takes hero_number props. `props.paint` = {x, y, tilt, size} places it (1080p, deg). */
export const StreetPaint: React.FC<CP> = ({props, duration, spec}) => {
  const {u} = useTheme();
  const st = useStage();
  const frame = useCurrentFrame();
  const land = useSync().frameOf('land') ?? 14;
  const p = worldPalette(spec);
  const text = figure(props);
  const paint = {x: 960, y: 850, tilt: 64, size: 340, ...(props.paint ?? {})} as {x: number; y: number; tilt: number; size: number};
  const push = interpolate(frame, [0, Math.max(1, duration)], [1.02, 1.09]);
  const wipe = ramp(frame, Math.max(0, land - 8), 14);
  const paintColor = mix(st.accent, '#F2C14E', 0.35);
  const mark = (style: React.CSSProperties) => (
    <div style={{position: 'absolute', left: paint.x * u, top: paint.y * u, transform: `translate(-50%, -100%) perspective(${900 * u}px) rotateX(${paint.tilt}deg)`,
      transformOrigin: '50% 100%', whiteSpace: 'nowrap', fontFamily: st.display, fontSize: paint.size * u, lineHeight: 1, letterSpacing: '0.02em',
      clipPath: `inset(0 ${(1 - wipe) * 100}% 0 0)`, ...style}}>{text}</div>
  );
  return (
    <AbsoluteFill style={{overflow: 'hidden', background: '#0B0D10'}}>
      <AbsoluteFill style={{transform: `scale(${push})`, transformOrigin: `${(paint.x / 1920) * 100}% ${(paint.y / 1080) * 100}%`}}>
        {spec.photo ? <Img src={resolveSrc(spec.photo)} style={{position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover', filter: STREET_FILTER}} /> : null}
        {/* paint: a flat coat, then the same mark in overlay so the asphalt's texture shows through it */}
        {mark({color: paintColor, opacity: 0.55, filter: `blur(${0.6 * u}px)`})}
        {mark({color: paintColor, mixBlendMode: 'overlay'})}
        <StreetGrade spec={spec} />
      </AbsoluteFill>
      <AbsoluteFill style={{background: 'linear-gradient(180deg, rgba(5,7,10,0.55) 0%, rgba(5,7,10,0) 30%)'}} />
      <div style={{position: 'absolute', left: 96 * u, top: 96 * u, maxWidth: 900 * u, opacity: ramp(frame, land + 4, 12)}}>
        {props.pill ? <div style={{display: 'flex', alignItems: 'center', gap: 14 * u, fontFamily: st.label, fontWeight: 700, fontSize: 22 * u, letterSpacing: '0.22em',
          textTransform: 'uppercase', color: p.ink, marginBottom: 12 * u}}><div style={{width: 34 * u, height: 6 * u, background: p.accent}} />{str(props.pill)}</div> : null}
        {props.sub ? <div style={{fontFamily: st.serif, fontStyle: 'italic', fontSize: 48 * u, lineHeight: 1.15, color: p.ink, textShadow: `0 ${2 * u}px ${14 * u}px rgba(0,0,0,0.6)`}}>{str(props.sub)}</div> : null}
      </div>
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------------------------------------ macro inserts

/** Macro: the stamp coming down on the page. props: {word, ring, page_src, date}. */
export const MacroStamp: React.FC<CP> = ({props, spec}) => {
  const {u} = useTheme();
  const frame = useCurrentFrame();
  const p = worldPalette(spec);
  const s = seedNum(spec);
  const sy = useSync();
  const land = sy.frameOf('hit') ?? sy.frameOf('land') ?? 10;
  const down = frame >= land;
  const slam = interpolate(frame, [land - 6, land], [1.35, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const shake = frame >= land && frame < land + 3 ? (frame - land === 1 ? -3 : 2) : 0;
  const ink = mix(p.accent, '#7A1F12', 0.45);
  const page = str(props.page_src);
  return (
    <AbsoluteFill style={{overflow: 'hidden', transform: `translateY(${shake * u}px)`}}>
      <DOF band={[30, 72]} angle={168} blur={8}>
        <AbsoluteFill style={{background: p.paper}}>
          {page ? <Img src={resolveSrc(page)} style={{position: 'absolute', left: -700 * u, top: -380 * u, width: 3400 * u, filter: 'grayscale(1) contrast(1.05) sepia(0.15)', opacity: 0.9}} /> : null}
          <Img src={paperTexture(s % 4)} style={{position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover', mixBlendMode: 'multiply', opacity: 0.35}} />
          <div style={{position: 'absolute', inset: 0, opacity: down ? 1 : 0.0, transform: `scale(${slam})`, transformOrigin: '50% 50%'}}>
            <Stamp x={540} y={110} rot={-11 + hash01(s) * 8} color={ink} word={str(props.word, 'EXHIBIT')} ring={str(props.ring, 'LINE ITEM · FROM THE RECORD · ')} size={860} opacity={0.88} />
          </div>
        </AbsoluteFill>
      </DOF>
      <AbsoluteFill style={{background: 'radial-gradient(ellipse 80% 80% at 45% 40%, rgba(0,0,0,0) 55%, rgba(40,25,10,0.35) 100%)'}} />
    </AbsoluteFill>
  );
};

/** Macro: a signature being written on the line. props: {lines: [typed lines], name?, title?}. The stroke is a
 * generated pen line (not anyone's handwriting); `name` and `title` are typed under it only when given. */
export const MacroSignature: React.FC<CP> = ({props, duration, spec}) => {
  const {u, width, height} = useTheme();
  const st = useStage();
  const frame = useCurrentFrame();
  const p = worldPalette(spec);
  const s = seedNum(spec);
  const write = ramp(frame, 8, Math.max(20, Math.min(40, duration * 0.4)));
  const lines = (props.lines as string[] | undefined) ?? [];
  // a cursive-like pen line: a run of loops riding a slow baseline
  // a run of cursive loops (tall and short like letters, a capital swoop first, a trailing flourish); the x advance
  // per loop is under the loop width, so the pen crosses itself the way handwriting does
  let d = '';
  const loops = 13;
  const n = loops * 30;
  for (let i = 0; i <= n; i++) {
    const t = i / n;
    const k = Math.min(loops - 1, Math.floor(t * loops));
    const tall = k === 0 ? 2.8 : hash01(s + k * 7) > 0.6 ? 2.1 : 0.6 + 0.5 * hash01(s + k * 3);
    const wide = 18 + 26 * hash01(s + k * 11);
    const a = t * loops * Math.PI * 2;
    const x = 560 + 860 * t - wide * Math.sin(a) + (k === 0 ? -40 * Math.sin(a / 2) : 0) + 14 * Math.sin(t * 9 + s);
    const y = 672 - 34 * tall * (0.5 - 0.5 * Math.cos(a)) - 26 * t + (k === loops - 1 ? 30 * Math.sin(a / 3) : 0);
    d += `${i ? 'L' : 'M'}${(x * u).toFixed(1)},${(y * u).toFixed(1)}`;
  }
  const pen = mix('#1F2B5C', p.ink, 0.25);
  return (
    <AbsoluteFill style={{overflow: 'hidden'}}>
      <DOF band={[38, 74]} angle={180} blur={7}>
        <Paper p={p} s={s} opacity={0.3} />
        <AbsoluteFill style={{transform: 'rotate(-2deg) scale(1.02)'}}>
          {lines.map((l, i) => (
            <div key={i} style={{position: 'absolute', left: 200 * u, top: (90 + i * 74) * u, width: 1500 * u, fontFamily: st.serif, fontSize: 46 * u, color: alpha(p.ink, 0.85),
              letterSpacing: '0.01em', fontWeight: l === l.toUpperCase() ? 700 : 400}}>{l}</div>
          ))}
          <div style={{position: 'absolute', left: 420 * u, top: 640 * u, fontFamily: st.serif, fontSize: 48 * u, color: p.ink}}>By:</div>
          <div style={{position: 'absolute', left: 520 * u, top: 700 * u, width: 1000 * u, height: 2.5 * u, background: alpha(p.ink, 0.8)}} />
          {props.name ? <div style={{position: 'absolute', left: 520 * u, top: 724 * u, fontFamily: st.serif, fontSize: 40 * u, color: alpha(p.ink, 0.85)}}>{str(props.name)}</div> : null}
          {props.title ? <div style={{position: 'absolute', left: 520 * u, top: 776 * u, fontFamily: st.serif, fontStyle: 'italic', fontSize: 34 * u, color: alpha(p.ink, 0.7)}}>{str(props.title)}</div> : null}
          <svg width={width} height={height} style={{position: 'absolute', inset: 0}}>
            <path d={d} fill="none" stroke={pen} strokeWidth={5 * u} strokeLinecap="round" strokeLinejoin="round" pathLength={1} strokeDasharray={1} strokeDashoffset={1 - write} />
          </svg>
        </AbsoluteFill>
      </DOF>
      <AbsoluteFill style={{background: 'radial-gradient(ellipse 75% 70% at 50% 55%, rgba(0,0,0,0) 50%, rgba(40,25,10,0.32) 100%)'}} />
    </AbsoluteFill>
  );
};

/** Macro: one small figure, very close (the cents). Takes hero_number props; the figure prints in the accent. */
export const MacroFigure: React.FC<CP> = ({props, duration, spec}) => {
  const {u, width, height} = useTheme();
  const st = useStage();
  const frame = useCurrentFrame();
  const p = worldPalette(spec);
  const s = seedNum(spec);
  const land = useSync().frameOf('land') ?? 10;
  const text = figure(props);
  const push = interpolate(frame, [0, Math.max(1, duration)], [1.0, 1.06]);
  const inked = ramp(frame, land - 4, 8);
  // close, never cropped: a cropped figure is a different number ($0.01 read as $0.0)
  const fsz = fitSize(text, st.serif, 1380, 760);
  return (
    <AbsoluteFill style={{overflow: 'hidden'}}>
      <DOF band={[36, 66]} angle={160} blur={9}>
        <Paper p={p} s={s} opacity={0.4} />
        <AbsoluteFill style={{transform: `scale(${push}) rotate(-4deg)`, transformOrigin: '55% 50%'}}>
          <svg width={width} height={height} style={{position: 'absolute', inset: 0}}>
            {Array.from({length: 6}).map((_, i) => <line key={i} x1={0} x2={width} y1={(140 + i * 190) * u} y2={(140 + i * 190) * u} stroke="#5F86A8" strokeOpacity={0.45} strokeWidth={3 * u} />)}
            <line x1={330 * u} x2={330 * u} y1={0} y2={height} stroke={p.accent} strokeOpacity={0.5} strokeWidth={3 * u} />
          </svg>
          <div style={{position: 'absolute', left: 400 * u, top: (560 - fsz * 0.55) * u, fontFamily: st.serif, fontSize: fsz * u, lineHeight: 1, color: p.accent, opacity: inked,
            letterSpacing: '-0.02em', textShadow: `0 0 ${1.5 * u}px ${alpha(p.accent, 0.6)}`, whiteSpace: 'nowrap'}}>{text}</div>
        </AbsoluteFill>
      </DOF>
      <div style={{position: 'absolute', left: 96 * u, top: 80 * u}}>
        {props.pill ? <div style={{fontFamily: st.label, fontWeight: 700, fontSize: 20 * u, letterSpacing: '0.24em', textTransform: 'uppercase', color: alpha(p.ink, 0.75)}}>{str(props.pill)}</div> : null}
        {props.sub ? <div style={{marginTop: 10 * u, fontFamily: st.serif, fontStyle: 'italic', fontSize: 50 * u, color: p.ink, opacity: inked}}>{str(props.sub)}</div> : null}
      </div>
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------------------------------------ the registry

/** world.compose -> the composition, and whether the world's set dressing stays off (`bare`: the composition IS
 * the set; the ground keeps its material and light, not its props). */
export const WORLD_KIT: Record<string, {C: React.FC<CP>; bare: boolean; balance?: string}> = {
  // `balance`: the composition's declared placement for the geometry probe's balance check (data-balance): a sheet
  // or a print laid on the desk where the hand left it is placed by its desk, not on the frame's centre
  desk_page: {C: DeskPage, bare: true, balance: 'paper'},
  desk_print: {C: DeskPrint, bare: true, balance: 'paper'},
  spot_type: {C: SpotType, bare: false},
  ledger_entries: {C: LedgerEntries, bare: true},
  engraved_number: {C: EngravedNumber, bare: true},
  spot_bleed: {C: SpotBleed, bare: false},
  spot_split: {C: SpotSplit, bare: false},
  spot_words: {C: SpotWords, bare: false},
  street_paint: {C: StreetPaint, bare: true},
  macro_stamp: {C: MacroStamp, bare: true},
  macro_signature: {C: MacroSignature, bare: true},
  macro_figure: {C: MacroFigure, bare: true},
};
