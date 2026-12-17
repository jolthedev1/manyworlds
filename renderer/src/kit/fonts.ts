// Vendored SIL OFL fonts (renderer/public/fonts, from @fontsource). Loaded once per render so the
// style card's typography is what actually appears; unknown families fall back to the CSS stack.
import {continueRender, delayRender, staticFile} from 'remotion';

const FILES: Record<string, number[]> = {
  'Playfair Display': [400, 500, 700, 800, 900],
  'Archivo Black': [400],
  'DM Sans': [400, 500, 700, 800, 900],
  'DM Mono': [400, 500],
  'Patrick Hand': [400],
  'Libre Franklin': [400, 500, 700, 800, 900],
  Nunito: [400, 500, 700, 800, 900],
  Gelasio: [400, 500, 700],
  Fraunces: [400, 600, 700, 800, 900],
  'Archivo Narrow': [500, 600, 700],
  // v2.5 Stage: heavy condensed for names and name walls
  Oswald: [500, 600, 700],
};
// Italic cuts we vendor (v2.1: editor's annotations in Fraunces italic).
const ITALIC: Record<string, number[]> = {Fraunces: [400, 600, 700], 'Playfair Display': [400, 500, 700]};
// (v2.5 Stage: Playfair Display italic is the sub-line voice)
// System families absent from the render machine, served by a metric-compatible OFL twin.
const ALIASES: Record<string, string> = {Georgia: 'Gelasio'};

const slug = (family: string) => family.toLowerCase().replace(/\s+/g, '-');
let started = false;

export const loadVendoredFonts = () => {
  if (started || typeof document === 'undefined') return;
  started = true;
  const handle = delayRender('vendored fonts');
  const loads: Promise<unknown>[] = [];
  for (const [family, weights] of Object.entries(FILES)) {
    for (const w of weights) {
      const url = staticFile(`fonts/${slug(family)}-latin-${w}-normal.woff2`);
      const face = new FontFace(family, `url(${url}) format('woff2')`, {weight: String(w), style: 'normal'});
      loads.push(face.load().then((f) => (document.fonts as unknown as {add: (x: FontFace) => void}).add(f)).catch(() => undefined));
    }
  }
  for (const [family, weights] of Object.entries(ITALIC)) {
    for (const w of weights) {
      const url = staticFile(`fonts/${slug(family)}-latin-${w}-italic.woff2`);
      const face = new FontFace(family, `url(${url}) format('woff2')`, {weight: String(w), style: 'italic'});
      loads.push(face.load().then((f) => (document.fonts as unknown as {add: (x: FontFace) => void}).add(f)).catch(() => undefined));
    }
  }
  for (const [alias, family] of Object.entries(ALIASES)) {
    for (const w of FILES[family]) {
      const url = staticFile(`fonts/${slug(family)}-latin-${w}-normal.woff2`);
      const face = new FontFace(alias, `url(${url}) format('woff2')`, {weight: String(w), style: 'normal'});
      loads.push(face.load().then((f) => (document.fonts as unknown as {add: (x: FontFace) => void}).add(f)).catch(() => undefined));
    }
  }
  Promise.all(loads).then(() => continueRender(handle));
};
