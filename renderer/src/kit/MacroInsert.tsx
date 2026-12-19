// v3.2 Look: macro inserts. An extreme close-up of ONE physical detail the narration names: the stamp coming down
// on the word, the pen on the signature line, the perforated edge of a ticket, one inked line of a ledger, the torn
// edge of a receipt. The object fills the frame and bleeds off it; shallow depth of field keeps one band sharp; the
// camera creeps in. Everything takes its paper, ink, accent and light from the ACTIVE world (useWorld): the same
// insert is cream paper under a key light in the Vault, white bond on the walnut Desk, ledger stock in the Archive.
//
// props (studio/schemas/graphics.py MacroInsertProps):
//   kind: stamp | signature | ticket | ledger | receipt
//   stamp:     word, line?, value?          the word slams down on the `hit` sync
//   signature: lines?                       a generated pen line writes on (never anyone's handwriting)
//   ticket:    title?, fields? [[L, V]]     a punch lands on the `hit` sync
//   ledger:    label, value, prefix, suffix, decimals    the amount inks on the `land` sync
//   receipt:   label, value, ...            the amount prints on the `land` sync
// Illustrative props: only the narration's own words and figure; no names, logos or record numbers it did not say.
import React from 'react';
import {AbsoluteFill, Img, interpolate, spring, useCurrentFrame} from 'remotion';
import {alpha, easeOut, formatNumber, num, str} from './common';
import {useSync} from './sync';
import {useStage, useTheme} from './theme';
import {fitSize, measure} from './stage/parts';
import {bindPhrase} from './stage/linebreak';
import {hash01, seedOf} from './stage/Stage';
import {mix} from './stage/tokens';
import {paperTexture} from './worlds/textures';
import {WorldObject, useWorld} from './worlds/active';

export type MacroInsertProps = {
  kind: 'stamp' | 'signature' | 'ticket' | 'ledger' | 'receipt';
  word?: string;
  line?: string;
  lines?: string[];
  title?: string;
  fields?: string[][];
  label?: string;
  value?: number;
  prefix?: string;
  suffix?: string;
  decimals?: number;
  kicker?: string;
  /** ledger: the figure's qualifier as said ('about', 'more than'), written over the amount */
  pill?: string;
};

const ramp = (f: number, a: number, len: number) =>
  interpolate(f, [a, a + Math.max(1, len)], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: easeOut});

const figureOf = (p: MacroInsertProps) => {
  const v = num(p.value);
  const d = p.decimals ?? (Number.isInteger(v) ? 0 : 2);
  return formatNumber(v, d, str(p.prefix), str(p.suffix));
};

/** Shallow depth of field: the band (in % of the frame, along `angle`) is sharp, the rest goes soft. */
const DOF: React.FC<{band: [number, number]; angle?: number; blur?: number; children: React.ReactNode}> = ({band, angle = 180, blur = 7, children}) => {
  const {u} = useTheme();
  const [a, b] = band;
  return (
    <AbsoluteFill>
      <AbsoluteFill style={{filter: `blur(${blur * u}px)`}}>{children}</AbsoluteFill>
      <AbsoluteFill style={{WebkitMaskImage: `linear-gradient(${angle}deg, transparent ${a - 12}%, black ${a}%, black ${b}%, transparent ${b + 12}%)`}}>{children}</AbsoluteFill>
    </AbsoluteFill>
  );
};

/** Where the sheet sits: on a light world the paper fills the frame (the world is the paper and its edge); on a dark
 * world (the Vault, a dark Spotlight field, the Street) the whole sheet is set down smaller and a little to the lower
 * right, so the world's own ground and light read around the close-up. Scaling (not shifting) keeps every word on it. */
const seatTransform = (w: WorldObject, u: number) => (w.light ? '' : `translate(${50 * u}px, ${46 * u}px) scale(0.84) `);

/** The sheet the detail is printed on: the world's paper, its tooth, the key light's falloff and the cast shadow. */
const Sheet: React.FC<{w: WorldObject; x: number; y: number; width: number; height: number; rot: number; tint?: string; clip?: string; children?: React.ReactNode}> = ({
  w, x, y, width, height, rot, tint, clip, children,
}) => {
  const {u} = useTheme();
  const s = seedOf(w.seed) % 4;
  return (
    <div style={{position: 'absolute', left: x * u, top: y * u, width: width * u, height: height * u, transform: `${seatTransform(w, u)}rotate(${rot}deg)`, transformOrigin: `${(960 - x) * u}px ${(540 - y) * u}px`}}>
      <div style={{position: 'absolute', inset: 0, clipPath: clip, background: 'transparent', filter: `drop-shadow(${-14 * u}px ${22 * u}px ${30 * u}px ${w.shadow})`}}>
        <div style={{position: 'absolute', inset: 0, clipPath: clip, background: tint ?? w.paper, overflow: 'hidden'}}>
          <Img src={paperTexture(s)} style={{position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover', mixBlendMode: 'multiply', opacity: 0.32}} />
          {/* the key light from the upper left */}
          <div style={{position: 'absolute', inset: 0, background: 'linear-gradient(135deg, rgba(255,250,235,0.22) 0%, rgba(255,250,235,0) 45%, rgba(30,20,10,0.10) 100%)'}} />
          {children}
        </div>
      </div>
    </div>
  );
};

/** What the sheet lies on when the world does not draw its own ground (the Vault): the ground and a pool of light. */
const Bed: React.FC<{w: WorldObject}> = ({w}) =>
  w.grounded ? null : (
    <AbsoluteFill style={{background: w.palette.ground}}>
      <AbsoluteFill style={{background: `radial-gradient(ellipse 70% 65% at 42% 40%, ${alpha(mix(w.palette.ground, '#FFFFFF', 0.16), 1)} 0%, ${alpha(w.palette.ground, 0)} 70%)`}} />
    </AbsoluteFill>
  );

/** A slow creep in towards the detail: the insert is a camera move, not a held card. */
const useCreep = (duration: number, from = 1.0, to = 1.07) => {
  const frame = useCurrentFrame();
  return interpolate(frame, [0, Math.max(1, duration)], [from, to], {extrapolateRight: 'clamp'});
};

// ------------------------------------------------------------------------------------------------ the stamp

/** The insert's rubber stamp, drawn as a real one is cut: the word on a band across the middle, the ring text on two
 * arcs (top and bottom) that stop short of the band, and the inner circle knocked out where the band crosses it.
 * The shared worlds Stamp runs the ring text and the inner circle straight through the band word, so in a close-up
 * the band's first and last letters read as other glyphs ("$USPENDED": the ring's S and the inner circle over the
 * word, salad_back u083/u124). Geometry in a 200-unit box; exported for the geometry test (stampGeometry). */
export const stampGeometry = (word: string) => {
  const long = word.length > 6;
  const band: [number, number] = long ? [84, 116] : [80, 120];
  // the word stays inside the outer ring's inner edge at the band's edges (the inner circle is knocked out there)
  const half = band[1] - 100;
  const chord = 2 * Math.sqrt(Math.max(0, 88 * 88 - half * half)) - 8;  // inside the outer ring's inner edge
  // A word too long for the band is set smaller, never cut ("DISCONTINUED" was sliced to "DISCONTINUE") and never
  // squeezed narrower than its own face. STAMP_ADVANCE: the display face's caps advance, per unit of size.
  const base = long ? 26 : 32;
  const wordSize = Math.min(base, chord / Math.max(1, word.length * STAMP_ADVANCE));
  const wordLen = Math.min(chord, word.length * wordSize * STAMP_ADVANCE);
  // ring arcs: keep clear of the band (its half-height plus the ring glyph height, as an angle at the ring radius)
  const clear = (Math.asin(Math.min(1, (half + 14) / 74)) * 180) / Math.PI;
  // the ring words shrink the same way to fit their arc (the shorter, inner one), at most 15
  const arc = ((180 - 2 * clear) * Math.PI * 72) / 180 * 0.9;
  const ringSize = Math.min(15, arc / Math.max(1, word.length * 0.97));
  return {band, wordLen, clear, wordSize, ringSize};
};
export const STAMP_ADVANCE = 0.73;

const arcPath = (r: number, a0: number, a1: number, sweep: 0 | 1) => {
  const pt = (a: number) => [100 + r * Math.cos((a * Math.PI) / 180), 100 + r * Math.sin((a * Math.PI) / 180)];
  const [x0, y0] = pt(a0);
  const [x1, y1] = pt(a1);
  return `M${x0.toFixed(2)} ${y0.toFixed(2)} A${r} ${r} 0 0 ${sweep} ${x1.toFixed(2)} ${y1.toFixed(2)}`;
};

const InkStamp: React.FC<{x: number; y: number; rot: number; color: string; word: string; size: number; opacity: number; seed: number}> = ({
  x, y, rot, color, word, size, opacity, seed,
}) => {
  const {u} = useTheme();
  const st = useStage();
  const id = `mstamp${seed}`;
  const g = stampGeometry(word);
  const [b0, b1] = g.band;
  // top arc reads left to right over the top; bottom arc reads left to right under the bottom (glyphs upright)
  const top = arcPath(72, 180 + g.clear, 360 - g.clear, 1);
  const bottom = arcPath(84, 180 - g.clear, g.clear, 0);
  const arcLen = (r: number) => ((180 - 2 * g.clear) * Math.PI * r) / 180;
  const ringText = (r: number) => Math.min(arcLen(r) * 0.9, word.length * g.ringSize * 0.97);
  return (
    <svg width={size * u} height={size * u} viewBox="0 0 200 200" data-label="stamp"
      style={{position: 'absolute', left: x * u, top: y * u, transform: `rotate(${rot}deg)`, opacity, mixBlendMode: 'multiply', overflow: 'visible'}}>
      <defs>
        <filter id={`${id}f`} x="-10%" y="-10%" width="120%" height="120%">
          <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed={seed % 97} result="n" />
          <feColorMatrix in="n" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -2.2 1.7" result="m" />
          <feComposite in="SourceGraphic" in2="m" operator="in" result="ink" />
          <feTurbulence type="fractalNoise" baseFrequency="0.035" numOctaves="1" seed={7} result="w" />
          <feDisplacementMap in="ink" in2="w" scale="3" />
        </filter>
        <mask id={`${id}m`} maskUnits="userSpaceOnUse" x="0" y="0" width="200" height="200">
          <rect x="0" y="0" width="200" height="200" fill="white" />
          <rect x="0" y={b0 - 2} width="200" height={b1 - b0 + 4} fill="black" />
        </mask>
        <path id={`${id}t`} d={top} />
        <path id={`${id}b`} d={bottom} />
      </defs>
      <g filter={`url(#${id}f)`} fill="none" stroke={color}>
        <circle cx="100" cy="100" r="93" strokeWidth="6" />
        <circle cx="100" cy="100" r="58" strokeWidth="2.5" mask={`url(#${id}m)`} />
        <text fill={color} stroke="none" fontFamily={st.label} fontWeight={700} fontSize={g.ringSize} letterSpacing={3 * g.ringSize / 15}>
          <textPath href={`#${id}t`} startOffset="50%" textAnchor="middle" textLength={ringText(72)} lengthAdjust="spacingAndGlyphs">{word}</textPath>
        </text>
        <text fill={color} stroke="none" fontFamily={st.label} fontWeight={700} fontSize={g.ringSize} letterSpacing={3 * g.ringSize / 15}>
          <textPath href={`#${id}b`} startOffset="50%" textAnchor="middle" textLength={ringText(84)} lengthAdjust="spacingAndGlyphs">{word}</textPath>
        </text>
        <line x1="12" x2="188" y1={b0} y2={b0} strokeWidth="3" />
        <line x1="12" x2="188" y1={b1} y2={b1} strokeWidth="3" />
        <text x="100" y={(b0 + b1) / 2 + g.wordSize * 0.36} textAnchor="middle" fill={color} stroke="none" fontFamily={st.display} fontSize={g.wordSize}
          letterSpacing="1" textLength={g.wordLen} lengthAdjust="spacingAndGlyphs">
          {word}
        </text>
      </g>
    </svg>
  );
};

/** The stamp's place in time. Before the hit the stamp is already in shot, coming down at the lens (large, soft,
 * faint); it slams onto the paper on the hit. A stamp that only appears on a late hit left the insert an empty
 * ruled sheet for 0.8-1.7 s after the cut (salad_back u083, u124, u131: blank_entry). Exported for the test. */
export const stampPhase = (frame: number, land: number) => {
  const pre = Math.max(0, land - 6);   // the hover ends, the slam begins
  if (frame >= land) return {scale: 1, opacity: 0.9, blur: 0};
  if (frame >= pre) {
    const k = (frame - pre) / Math.max(1, land - pre);
    return {scale: 1.06 - 0.06 * k, opacity: 0.4 + 0.5 * k, blur: 3 * (1 - k)};
  }
  // the hover stays small enough that the soft ring never reaches the typed line on the left
  const k = pre > 0 ? frame / pre : 1;
  return {scale: 1.08 - 0.02 * k, opacity: 0.34 + 0.06 * k, blur: 3};
};

/** The stamp's ring on the sheet (sheet units; the sheet sits at y -140): its lower rim ends ~840 on screen at the
 *  shot's end. Exported for the test. */
export const STAMP_LAYOUT = {size: 720, y: 240, sizeValue: 700, yValue: 260, sheetY: -140};

const StampInsert: React.FC<{p: MacroInsertProps; duration: number; w: WorldObject}> = ({p, duration, w}) => {
  const {u} = useTheme();
  const st = useStage();
  const frame = useCurrentFrame();
  const sy = useSync();
  const s = seedOf(w.seed);
  const land = sy.frameOf('hit') ?? sy.frameOf('land') ?? 12;
  const ph = stampPhase(frame, land);
  const shake = frame >= land && frame < land + 3 ? (frame - land === 1 ? -4 : 2) : 0;
  // a gentle creep: with the beat's own 4.5% push-in a 5-6% creep carried the typed line off the left edge by the end
  const creep = useCreep(duration, 1.0, 1.025);
  const ink = mix(w.accent, '#5A140C', 0.4);
  const line = str(p.line);
  const word = str(p.word, 'FILED').toUpperCase();
  const hasValue = p.value !== undefined && p.value !== null;
  // the typed line sits left of the stamp and wraps there: a stamp that clips the line's last word reads as a
  // layout collision, not a stamp (seen in the v3.2 frames: 'revoked.' half under the ring). The line is typed
  // already: it is on the sheet on the cut frame (the insert never opens on a bare ruled sheet).
  const stampX = hasValue ? 1040 : 920;
  // the ring ends >= ~60 px above the caption pill after the push-in and the creep: at 780 from sheet y 280 its
  // lower rim met the pill (salad_back u057 'FORGED', u131 'RECEIVED')
  const size = hasValue ? STAMP_LAYOUT.sizeValue : STAMP_LAYOUT.size;
  const stampY = hasValue ? STAMP_LAYOUT.yValue : STAMP_LAYOUT.y;
  const lineX = 340;   // >= 180 px inside the frame at the shot's end (push-in and creep included)
  const lineW = stampX - lineX - 50;
  const lineSize = line.length > 60 ? 54 : line.length > 36 ? 62 : 80;
  // the stamp's centre on the sheet; the slam and the hover scale about it, so the ring stays whole in frame
  const cx = stampX + size / 2;
  const cy = stampY + size / 2;
  return (
    <AbsoluteFill style={{overflow: 'hidden', transform: `translateY(${shake * u}px)`}}>
      <Bed w={w} />
      <AbsoluteFill style={{transform: `scale(${creep})`, transformOrigin: '50% 52%'}}>
        <DOF band={[18, 88]} angle={172} blur={8}>
          <Sheet w={w} x={-160} y={-140} width={2300} height={1420} rot={-4 + hash01(s) * 2}>
            {Array.from({length: 8}).map((_, i) => (
              <div key={i} style={{position: 'absolute', left: 250 * u, right: 160 * u, top: (300 + i * 130) * u, height: 2 * u, background: alpha(w.ink, 0.12)}} />
            ))}
            <div style={{position: 'absolute', left: lineX * u, top: (hasValue ? 330 : 500) * u, width: lineW * u, fontFamily: st.serif, fontSize: lineSize * u, lineHeight: 1.22,
              color: alpha(w.ink, 0.88)}}>
              {bindPhrase(line)}
            </div>
            {hasValue ? (
              <div style={{position: 'absolute', left: lineX * u, top: 620 * u, fontFamily: st.display, fontSize: 250 * u, lineHeight: 1, color: alpha(w.ink, 0.9), letterSpacing: '-0.01em'}}>
                {formatNumber(num(p.value), p.decimals ?? 0, '', '')}
              </div>
            ) : null}
            <div style={{position: 'absolute', inset: 0, transform: `scale(${ph.scale})`, transformOrigin: `${cx * u}px ${cy * u}px`,
              filter: ph.blur > 0 ? `blur(${ph.blur * u}px)` : undefined}}>
              <InkStamp x={stampX} y={stampY} rot={-12 + hash01(s + 3) * 7} color={ink} word={word}
                size={size} opacity={ph.opacity} seed={s % 9973} />
            </div>
          </Sheet>
        </DOF>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------------------------------------ the signature

/** A generated pen line: slanted cursive strokes of varied height and width, a capital swoop first, a flourish under
 * the end. Never anyone's handwriting, never a name. Points in sheet units. */
const penLine = (s: number): [number, number][] => {
  const pts: [number, number][] = [];
  const letters = 9 + Math.floor(hash01(s) * 4);
  const n = letters * 30;
  for (let i = 0; i <= n; i++) {
    const t = i / n;
    const k = Math.min(letters - 1, Math.floor(t * letters));
    const lt = t * letters - k;
    // a capital, then a run of small humps with the odd ascender/descender: tight loops and cusps, never a row of o's
    const r = hash01(s + k * 7);
    const tall = k === 0 ? 3.4 : r > 0.78 ? 2.6 : r < 0.14 ? -1.6 : 0.55 + 0.5 * hash01(s + k * 13);
    const wide = k === 0 ? 34 : 7 + 9 * hash01(s + k * 11);
    const a = lt * Math.PI * 2;
    const yb = -34 * tall * (0.5 - 0.5 * Math.cos(a));
    const xb = 600 + 860 * t - wide * Math.sin(a);
    // italic slant: the higher the stroke, the further right
    pts.push([xb - yb * 0.5, 700 + yb - 26 * t + 5 * Math.sin(t * 9 + s)]);
  }
  // the flourish: a long underline swoop back under the name
  for (let i = 1; i <= 60; i++) {
    const t = i / 60;
    pts.push([1460 - 900 * t + 60 * Math.sin(t * Math.PI), 690 + 46 * Math.sin(t * Math.PI * 0.9) - 10 * t]);
  }
  return pts;
};

/** How much of the pen line is written at `frame`: from the cut, done by the hit (the spoken word) or after 44
 * frames, whichever comes first (never under 24), so the insert opens with the pen already on paper. Exported for
 * the test. */
export const signatureProgress = (frame: number, hit: number | null | undefined, duration: number) => {
  const len = Math.max(24, Math.min(44, hit && hit > 0 ? hit : duration * 0.5));
  return interpolate(frame, [0, len], [0.06, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: easeOut});
};

/** The pen's length (sheet units, nib included). Exported for the test. */
export const SIGN_PEN_LEN = 190;

const SignatureInsert: React.FC<{p: MacroInsertProps; duration: number; w: WorldObject}> = ({p, duration, w}) => {
  const {u} = useTheme();
  const st = useStage();
  const frame = useCurrentFrame();
  const sy = useSync();
  const s = seedOf(w.seed) % 997;
  // the pen is on the line on the cut frame and the name finishes on the hit (the word the narration lands on).
  // Writing only FROM a late hit left the insert a blank line under two blurred lines for 3.2 s (salad_back u071).
  const write = signatureProgress(frame, sy.frameOf('hit'), duration);
  const creep = useCreep(duration, 1.0, 1.05);
  const lines = (p.lines ?? []).slice(0, 4);
  const pts = penLine(s);
  const d = pts.map(([x, y], i) => `${i ? 'L' : 'M'}${(x * u).toFixed(1)},${(y * u).toFixed(1)}`).join('');
  const head = pts[Math.min(pts.length - 1, Math.round(write * (pts.length - 1)))];
  const pen = mix('#1F2B5C', w.ink, 0.2);
  return (
    <AbsoluteFill style={{overflow: 'hidden'}}>
      <Bed w={w} />
      <AbsoluteFill style={{transform: `scale(${creep})`, transformOrigin: '52% 64%'}}>
        <DOF band={[22, 86]} angle={180} blur={7}>
          <Sheet w={w} x={-120} y={-160} width={2200} height={1420} rot={-2}>
            <div style={{position: 'absolute', left: 120 * u, top: 160 * u, width: 1920 * u, height: 1080 * u}}>
              {lines.map((l, i) => (
                <div key={i} style={{position: 'absolute', left: 220 * u, top: (230 + i * 90) * u, width: 1460 * u, fontFamily: i === 0 ? st.label : st.serif,
                  fontSize: (i === 0 ? 34 : 56) * u, lineHeight: 1.15, letterSpacing: i === 0 ? '0.3em' : '0.005em', fontWeight: i === 0 ? 700 : 400,
                  color: alpha(w.ink, i === 0 ? 0.7 : 0.86)}}>{l}</div>
              ))}
              <div style={{position: 'absolute', left: 400 * u, top: 660 * u, fontFamily: st.serif, fontSize: 56 * u, color: alpha(w.ink, 0.85)}}>By:</div>
              <div style={{position: 'absolute', left: 520 * u, top: 734 * u, width: 1080 * u, height: 3 * u, background: alpha(w.ink, 0.75)}} />
              <svg width={1920 * u} height={1080 * u} style={{position: 'absolute', inset: 0, overflow: 'visible'}}>
                <path d={d} fill="none" stroke={pen} strokeWidth={6.5 * u} strokeLinecap="round" strokeLinejoin="round" pathLength={1} strokeDasharray={1} strokeDashoffset={1 - write} />
                {write > 0 && write < 1 ? (
                  // the pen's body ends under the text block: at 300 units it reached up through the lines above the
                  // signature ("Lets a contra|ct hand one side", ep02 u095). SIGN_PEN_LEN keeps its top below them.
                  <g transform={`translate(${head[0] * u}, ${head[1] * u}) rotate(-34)`}>
                    <path d={`M0 0 L${-15 * u} ${-74 * u} L${15 * u} ${-74 * u} Z`} fill={mix(w.ink, '#000000', 0.3)} />
                    <rect x={-17 * u} y={-SIGN_PEN_LEN * u} width={34 * u} height={(SIGN_PEN_LEN - 72) * u} fill={mix('#2A2A2E', w.accent, 0.12)} />
                  </g>
                ) : null}
              </svg>
            </div>
          </Sheet>
        </DOF>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------------------------------------ the ticket

/** The ticket's field block (sheet units): the value size `big` and the block's top. The sheet sits at y 130,
 *  tilted up to -6deg (its left end ~90 lower) and creeps to 1.09x, so a value's foot at sheet y TICKET_FOOT lands
 *  at frame y ~830, clear of the caption band (880). Was: centred in 170..880 of the sheet, the second row of a
 *  two-row ticket ("COMPANION", ep02 u082) ended at frame y ~950, under the caption. Exported for the test. */
export const TICKET_TOP = 200;
export const TICKET_FOOT = 610;
export const ticketBlock = (rows: number, fit: number): {big: number; top: number} => {
  const n = Math.max(1, rows);
  const room = TICKET_FOOT - TICKET_TOP;
  // the block: n rows of (label 38 + value big) with 52 between rows
  const cap = Math.floor((room - 38 * n - 52 * (n - 1)) / n);
  const big = Math.max(0, Math.min(rows === 1 ? 260 : 190, fit, cap));
  const h = n * (38 + big) + 52 * (n - 1);
  return {big, top: TICKET_TOP + Math.max(0, (room - h) / 2)};
};

const TicketInsert: React.FC<{p: MacroInsertProps; duration: number; w: WorldObject}> = ({p, duration, w}) => {
  const {u} = useTheme();
  const st = useStage();
  const frame = useCurrentFrame();
  const sy = useSync();
  const s = seedOf(w.seed);
  const hit = sy.frameOf('hit') ?? 12;
  const creep = useCreep(duration, 1.02, 1.09);
  const fields = (p.fields ?? []).filter((f) => Array.isArray(f) && f.length === 2).slice(0, 4);
  const title = str(p.title, 'TICKET').toUpperCase();
  const punched = frame >= hit;
  const punchPop = spring({frame: frame - hit, fps: 30, config: {damping: 11, stiffness: 190}});
  const card = mix(w.paper, w.light ? '#FFFFFF' : w.paper, 0.3);
  const cols = fields.length >= 3 ? 2 : 1;
  const rows = Math.max(1, Math.ceil(fields.length / cols));
  const colW = cols === 1 ? 1250 : 640;
  const longest = fields.map((f) => f[1]).reduce((a, b) => (a.length > b.length ? a : b), '');
  const block = ticketBlock(rows, fields.length ? fitSize(longest, st.display, colW, rows === 1 ? 260 : 190) : 0);
  const big = fields.length ? block.big : 0;
  const rowH = big + 38 + 52;
  // the block sits in the middle of the area under the band that stays clear of the caption (no empty half-ticket)
  const top0 = block.top;
  // a ticket with no fields is its title, set large on the ticket: the band and the stub stay blank rather than
  // print the same word three times ("TICKET" / "Ticket" / "TICKET", ep02 u003, u043, u071)
  const bare = !fields.length;
  const hole = w.grounded ? mix(w.palette.ground, '#000000', 0.25) : w.palette.ground;
  return (
    <AbsoluteFill style={{overflow: 'hidden'}}>
      {/* a close-up of a ticket the frame crops: its printing sits where the ticket puts it (geometry balance) */}
      <div data-balance="bleed" style={{display: 'none'}} />
      <Bed w={w} />
      <AbsoluteFill style={{transform: `scale(${creep})`, transformOrigin: '40% 55%'}}>
        <DOF band={[16, 88]} angle={160} blur={9}>
          <Sheet w={w} x={-80} y={130} width={2180} height={900} rot={-6 + hash01(s) * 3} tint={card}>
            <div style={{position: 'absolute', left: 0, right: 0, top: 0, height: 170 * u, background: w.ink}} />
            {bare ? null : (
              <div style={{position: 'absolute', left: 230 * u, top: 42 * u, fontFamily: st.display, fontSize: 90 * u, lineHeight: 1, letterSpacing: '0.06em', color: card}}>{title}</div>
            )}
            {fields.length ? (
              fields.map(([k, v], i) => {
                const col = i % cols;
                const row = Math.floor(i / cols);
                const last = i === fields.length - 1;
                return (
                  <div key={i} style={{position: 'absolute', left: (230 + col * 720) * u, top: (top0 + row * rowH) * u}}>
                    <div style={{fontFamily: st.label, fontWeight: 700, fontSize: 30 * u, letterSpacing: '0.3em', color: alpha(w.ink, 0.55)}}>{k}</div>
                    <div style={{position: 'relative', marginTop: 8 * u, fontFamily: st.display, fontSize: big * u, lineHeight: 1, color: w.ink, whiteSpace: 'nowrap'}}>
                      {v}
                      {last && punched ? (
                        <div style={{position: 'absolute', left: -30 * u, top: -22 * u, right: -30 * u, bottom: -22 * u, border: `${8 * u}px solid ${w.accent}`, borderRadius: '50%',
                          transform: `rotate(-4deg) scale(${0.6 + 0.4 * punchPop})`, opacity: Math.min(1, punchPop * 1.5), mixBlendMode: 'multiply'}} />
                      ) : null}
                    </div>
                  </div>
                );
              })
            ) : (
              <div style={{position: 'absolute', left: 230 * u, top: 330 * u, fontFamily: st.serif, fontStyle: 'italic', fontSize: 200 * u, lineHeight: 1, color: alpha(w.ink, 0.88)}}>
                {title.charAt(0) + title.slice(1).toLowerCase()}
              </div>
            )}
            {/* the stub: a perforated tear line, and the punch that lands on the word */}
            <div style={{position: 'absolute', right: 470 * u, top: 170 * u, bottom: 0, width: 0, borderLeft: `${4 * u}px dashed ${alpha(w.ink, 0.35)}`}} />
            {Array.from({length: 9}).map((_, i) => (
              <div key={i} style={{position: 'absolute', right: (470 - 9) * u, top: (210 + i * 78) * u, width: 18 * u, height: 18 * u, borderRadius: '50%', background: hole}} />
            ))}
            {bare ? null : (
              <div style={{position: 'absolute', right: 150 * u, top: 230 * u, fontFamily: st.label, fontWeight: 700, fontSize: 30 * u, letterSpacing: '0.3em', color: alpha(w.ink, 0.55),
                writingMode: 'vertical-rl'}}>{title}</div>
            )}
            {punched ? (
              <div style={{position: 'absolute', right: 250 * u, top: 560 * u, width: 120 * u, height: 120 * u, borderRadius: '50%', background: hole,
                boxShadow: `inset ${4 * u}px ${6 * u}px ${10 * u}px rgba(0,0,0,0.45)`, transform: `scale(${Math.min(1, 0.2 + punchPop)})`}} />
            ) : null}
          </Sheet>
        </DOF>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------------------------------------ the ledger line

const MONEY_R = 1830;

/** How much of the ledger amount is inked: written from the cut (a stroke already on the line) and complete on the
 * land (the spoken figure), at least 14 frames. Exported for the test. */
export const ledgerInk = (frame: number, land: number) =>
  interpolate(frame, [0, Math.max(14, land)], [0.12, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: easeOut});

/** One glyph's opacity while the amount is written: glyph i appears whole over its own slice of the ink. */
export const glyphInk = (ink: number, i: number, n: number) => Math.max(0, Math.min(1, ink * n - i));

/** Where the ledger amount sits (sheet units): with a label it owns the money columns (x 1060..MONEY_R, right-aligned)
 *  and the label the description column; with NO label it is centred on the frame (sheet x 1100 is the frame's
 *  centre) and set larger, so the line doesn't read as a missing description (salad_back u011: "8,043" alone at the
 *  right of an empty line). `width` measures the amount at a size. Exported for the test. */
export const LEDGER_CENTRE = 1100;
export const ledgerLayout = (label: string, fit: (maxW: number, max: number) => number, width: (size: number) => number):
  {size: number; left: number; right: number} => {
  if (label.trim()) {
    const size = Math.min(250, fit(MONEY_R - 1060, 250));
    return {size, left: MONEY_R - width(size), right: MONEY_R};
  }
  const size = Math.min(300, fit(1240, 300));
  const w = width(size);
  return {size, left: LEDGER_CENTRE - w / 2, right: LEDGER_CENTRE + w / 2};
};

/** The whole amount is on the cut frame as a faint outline and each glyph inks over its own outline: a cut frame
 *  never shows a part of the figure that reads as another number ('8,04' for 8,043, salad_back u011, u041). */
export const LEDGER_OUTLINE = 0.35;
export const ledgerGlyphStyle = (g: number, red: string, u: number): React.CSSProperties => ({
  color: g > 0 ? alpha(red, g) : 'transparent',
  WebkitTextStroke: g < 1 ? `${2 * u}px ${alpha(red, LEDGER_OUTLINE + (1 - LEDGER_OUTLINE) * g)}` : undefined,
});

/** The ledger qualifier's size for an amount set at `size` (scaled with it, 44..92) and its top: right over the
 *  amount's cap height (0.86 of the size above the ruled line), clear of it by 12. Exported for the test. */
export const ledgerPillSize = (size: number) => Math.round(Math.max(44, Math.min(92, size * 0.34)));
export const ledgerPillTop = (base: number, size: number, pillSize: number) => base - size * 0.86 - 12 - pillSize * 1.15;

/** The double rule under the amount (offsets below the written line, sheet units): under the figure's descenders.
 *  Was 18 / 34 whatever the size: a 270px "2,523" had its comma's tail drawn over by the rule (ep02 u073). The
 *  rule is the clerk's, drawn after the figure, so it goes under the ink. Exported for the test. */
export const ledgerRules = (size: number): [number, number] => {
  const d = Math.round(0.24 * size + 8);
  return [d, d + 16];
};

const LedgerInsert: React.FC<{p: MacroInsertProps; duration: number; w: WorldObject}> = ({p, duration, w}) => {
  const {u} = useTheme();
  const st = useStage();
  const frame = useCurrentFrame();
  const sy = useSync();
  const land = sy.frameOf('land') ?? 14;
  // the amount is being written from the cut and is complete on the spoken figure: inking only in the 10 frames
  // before a late land left the line empty for 2 s after the cut (salad_back u105)
  const ink = ledgerInk(frame, land);
  const creep = useCreep(duration, 1.0, 1.03);
  const text = figureOf(p);
  // the amount owns the money columns (x 1060..MONEY_R on the sheet); the label owns the description column. The
  // right edge stays ~180 px inside the frame at the shot's end: at 1990 the beat's push-in and the creep carried
  // 8,043 off the right edge (salad_back u011, u041, u085, u146)
  const label = str(p.label);
  const lay = ledgerLayout(label, (maxW, max) => fitSize(text, st.display, maxW, max), (size) => measure(text, st.display, size));
  const fsz = lay.size;
  const lsz = Math.min(92, fitSize(label, st.serif, 580, 92));
  const pill = str(p.pill).trim();
  const psz = ledgerPillSize(fsz);
  const blue = mix('#5F86A8', w.paper, 0.15);
  const red = mix(w.accent, '#A8321A', 0.5);
  const base = 760;   // the ruled line the entry is written on (sheet units)
  const gap = 250;
  return (
    <AbsoluteFill style={{overflow: 'hidden'}}>
      {/* a labelled line is the ledger's own layout (description column, then the amount): a close-up of a page the
          frame crops. An unlabelled amount is centred and judged (geometry balance) */}
      {label ? <div data-balance="bleed" style={{display: 'none'}} /> : null}
      <Bed w={w} />
      <AbsoluteFill style={{transform: `scale(${creep}) rotate(-3deg)`, transformOrigin: '62% 52%'}}>
        <DOF band={[30, 74]} angle={177} blur={8}>
          <Sheet w={w} x={-140} y={-160} width={2260} height={1420} rot={0}>
            {/* the page's printed rules are its ground (data-qc="terrain"): the entry is written over them, as a map's
                labels sit on its land, so a descender on a rule is not a line crossing the text */}
            <svg width={2260 * u} height={1420 * u} style={{position: 'absolute', inset: 0}} data-qc="terrain">
              {[-3, -2, -1, 0, 1, 2].map((i) => (
                <line key={i} x1={0} x2={2260 * u} y1={(base + i * gap) * u} y2={(base + i * gap) * u} stroke={blue} strokeOpacity={i === 0 ? 0.7 : 0.45} strokeWidth={3 * u} />
              ))}
              <line x1={380 * u} x2={380 * u} y1={0} y2={1420 * u} stroke={red} strokeOpacity={0.7} strokeWidth={3 * u} />
              <line x1={392 * u} x2={392 * u} y1={0} y2={1420 * u} stroke={red} strokeOpacity={0.7} strokeWidth={3 * u} />
              {[1120, 1560, 2000].map((x) => (
                <line key={x} x1={x * u} x2={x * u} y1={0} y2={1420 * u} stroke={blue} strokeOpacity={0.4} strokeWidth={2.5 * u} />
              ))}
            </svg>
            <div style={{position: 'absolute', left: 440 * u, top: (base - lsz * 1.08) * u, width: 600 * u, fontFamily: st.serif, fontStyle: 'italic', fontSize: lsz * u, lineHeight: 1,
              whiteSpace: 'nowrap', color: alpha(w.ink, 0.9)}}>{label}</div>
            <div style={{position: 'absolute', right: (2260 - lay.right) * u, top: (base - fsz * 0.86) * u, fontFamily: st.display, fontSize: fsz * u, lineHeight: 1, color: red,
              whiteSpace: 'nowrap', letterSpacing: '-0.01em'}}>
              {/* written glyph by glyph, each one whole as it lands: a wipe through the figure showed half-glyphs
                  ("4,00(" mid-shot, salad_back u105) */}
              {Array.from(text).map((ch, i) => (
                <span key={i} style={ledgerGlyphStyle(glyphInk(ink, i, text.length), red, u)}>{ch}</span>
              ))}
            </div>
            {pill ? (
              // the qualifier is the start of the figure's phrase ('about $15,000'): in the clerk's italic, over the
              // amount's first glyph. It was not drawn, and the line read as an exact figure (ep02 u056).
              <div data-qc="ledger-pill" style={{position: 'absolute', left: lay.left * u, top: ledgerPillTop(base, fsz, psz) * u, fontFamily: st.serif,
                fontStyle: 'italic', fontSize: psz * u, lineHeight: 1.15, whiteSpace: 'nowrap', color: alpha(w.ink, 0.9)}}>{pill}</div>
            ) : null}
            {/* the double rule under the amount: a ledger's "this is the line" */}
            {ledgerRules(fsz).map((dy) => (
              <div key={dy} style={{position: 'absolute', left: (label ? 1080 : lay.left - 40) * u, width: (lay.right - (label ? 1080 : lay.left - 40)) * u * ink, top: (base + dy) * u, height: 4.5 * u, background: alpha(w.ink, 0.82)}} />
            ))}
          </Sheet>
        </DOF>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------------------------------------ the receipt

/** Where the receipt's amount is printed (slip units; the slip is RECEIPT_W wide): under a label, in the amount column
 *  (right-aligned, 140 in); with NO label, centred on the slip. Was: always in the amount column, so a lone "93¢"
 *  sat at the slip's right with its left half bare paper (ep02 u039), as the unlabelled ledger amount did before it
 *  was centred (LEDGER_CENTRE). `width`: the amount's printed width. Exported for the test. */
export const RECEIPT_W = 1560;
/** The receipt amount's ink on the cut frame, before it prints (faded thermal ink): the whole figure reads from
 *  frame 0 and fades out under the print as it lands. Exported for the test. */
export const RECEIPT_LATENT = 0.3;
export const receiptAmount = (label: string, width: number): {left: number; right: number} =>
  label.trim() ? {left: RECEIPT_W - 140 - width, right: RECEIPT_W - 140} : {left: (RECEIPT_W - width) / 2, right: (RECEIPT_W + width) / 2};

const ReceiptInsert: React.FC<{p: MacroInsertProps; duration: number; w: WorldObject}> = ({p, duration, w}) => {
  const {u} = useTheme();
  const st = useStage();
  const frame = useCurrentFrame();
  const sy = useSync();
  const land = sy.frameOf('land') ?? 14;
  // printing from the cut, done on the spoken figure (a late land no longer leaves a blank slip)
  const printed = interpolate(frame, [0, Math.max(8, land)], [0.15, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: easeOut});
  const circle = ramp(frame, land + 6, 14);
  const creep = useCreep(duration, 1.02, 1.08);
  const text = figureOf(p);
  const label = str(p.label).toUpperCase();
  const teeth = 28;
  const zig = Array.from({length: teeth + 1}).map((_, i) => `${(i / teeth) * 100}% ${i % 2 ? 2.2 : 0}%`).join(', ');
  const clip = `polygon(${zig}, 100% 100%, 0 100%)`;
  const paper = mix(w.light ? '#FBFAF6' : '#F3F1EA', w.paper, 0.25);
  const fsz = Math.min(280, fitSize(text, st.display, 1150, 280));
  const tw = measure(text, st.display, fsz);   // the printed amount's width (was 0.62 of the size per glyph)
  const at = receiptAmount(label, tw);
  const cx = (at.left + at.right) / 2;        // the pen circle rings the amount where it is printed
  return (
    <AbsoluteFill style={{overflow: 'hidden'}}>
      <Bed w={w} />
      <AbsoluteFill style={{transform: `scale(${creep})`, transformOrigin: '56% 56%'}}>
        <DOF band={[26, 86]} angle={170} blur={8}>
          <Sheet w={w} x={220} y={90} width={1560} height={1300} rot={-5} tint={paper} clip={clip}>
            <div style={{position: 'absolute', left: 120 * u, right: 120 * u, top: 230 * u, borderTop: `${4 * u}px dashed ${alpha(w.ink, 0.4)}`}} />
            <div style={{position: 'absolute', left: 120 * u, top: 290 * u, fontFamily: st.label, fontWeight: 700, fontSize: 52 * u, letterSpacing: '0.14em', color: alpha(w.ink, 0.82), opacity: printed}}>
              {label}
            </div>
            {/* the whole amount is on the slip from the cut, faint, and the print darkens it top-down. Was: only the
                printed top of the glyphs, so the cut frame showed three dashes for "93¢" (ep02 u039) */}
            <div style={{position: 'absolute', left: at.left * u, top: 410 * u, fontFamily: st.display, fontSize: fsz * u, lineHeight: 1,
              color: alpha(w.ink, RECEIPT_LATENT * (1 - printed)), whiteSpace: 'nowrap'}}>{text}</div>
            <div style={{position: 'absolute', left: at.left * u, top: 410 * u, fontFamily: st.display, fontSize: fsz * u, lineHeight: 1, color: w.ink, whiteSpace: 'nowrap',
              clipPath: `inset(0 0 ${(1 - printed) * 100}% 0)`}}>{text}</div>
            <svg width={1560 * u} height={1300 * u} style={{position: 'absolute', inset: 0, overflow: 'visible'}}>
              <ellipse cx={cx * u} cy={(410 + fsz * 0.52) * u} rx={(tw / 2 + 60) * u} ry={(fsz * 0.66) * u}
                fill="none" stroke={w.accent} strokeWidth={9 * u} strokeLinecap="round" pathLength={1} strokeDasharray={1} strokeDashoffset={1 - circle}
                transform={`rotate(-3 ${cx * u} ${(410 + fsz * 0.52) * u})`} />
            </svg>
            <div style={{position: 'absolute', left: 120 * u, right: 120 * u, top: (470 + fsz + 40) * u, borderTop: `${4 * u}px dashed ${alpha(w.ink, 0.4)}`}} />
          </Sheet>
        </DOF>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------------------------------------ dispatch

export const MacroInsert: React.FC<{props: MacroInsertProps; duration: number}> = ({props, duration}) => {
  const w = useWorld();
  switch (props.kind) {
    case 'signature':
      return <SignatureInsert p={props} duration={duration} w={w} />;
    case 'ticket':
      return <TicketInsert p={props} duration={duration} w={w} />;
    case 'ledger':
      return <LedgerInsert p={props} duration={duration} w={w} />;
    case 'receipt':
      return <ReceiptInsert p={props} duration={duration} w={w} />;
    case 'stamp':
    default:
      return <StampInsert p={props} duration={duration} w={w} />;
  }
};
