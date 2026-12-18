// v2.5 Stage: the house scene grammar's design tokens. Mirrors studio/schemas/stage.py (StageStyle).
//
// The values come from ONE source, studio/craft/brand_tokens.json, through the generated brand.gen.ts
// (`python -m studio.tokens --write`); nothing here hard-codes a colour or a face. A plan's `stage`
// overrides the palette per channel.
//
// ONE stage: an ink-navy textured backdrop, ONE accent, ONE secondary (paper cream). THREE type roles:
//   display  heavy sans for numbers and titles (Archivo Black; Oswald is its condensed cut for names
//            on walls and long words)
//   serif    italic serif for sub-lines, names on frames and retypeset quotes (Playfair Display)
//   label    small tracked caps for labels, roles, sources, chapter tags (DM Sans 700)
import {RenderBrand, RenderStage, RenderStageChapter} from '../../types';
import {HOUSE_TOKENS} from './brand.gen';

export type StageTokens = {
  base: string;
  lift: string;
  accent: string;
  /** the accent's deep shade: the full-bleed hero field and the highlighter (cream type on it >= 4.5:1) */
  accentDeep: string;
  secondary: string;
  muted: string;
  display: string;
  condensed: string;
  serif: string;
  label: string;
  texture: 'ledger' | 'plain';
  grain: number;
  drift: boolean;
  bug: string | null;
  chapters: RenderStageChapter[];
  chapterTag: 'stage' | 'always' | 'off';
  charts: boolean;
  /** v3 Look: the paper objects are mounted on (photo mats); a light world sets it, the Stage uses `secondary` */
  paper?: string;
};

export const STAGE_FONTS = {
  display: HOUSE_TOKENS.fonts.display as string,
  condensed: HOUSE_TOKENS.fonts.condensed as string,
  serif: HOUSE_TOKENS.fonts.serif as string,
  label: HOUSE_TOKENS.fonts.label as string,
};

/** The house type scale at 1080p (QC enforces it: studio.editorial.layout_qc). */
export const TYPE_SCALE = HOUSE_TOKENS.typeScale;
/** Burned-in caption style: size, weight, role and how the spoken word is marked. */
export const CAPTION_TOKENS = HOUSE_TOKENS.caption;

export const DEFAULT_STAGE: StageTokens = {
  base: HOUSE_TOKENS.stage.base,
  lift: HOUSE_TOKENS.stage.lift, // = mix(base, secondary, 0.07)
  accent: HOUSE_TOKENS.stage.accent,
  accentDeep: HOUSE_TOKENS.stage.accentDeep, // = deepen(accent, secondary)
  secondary: HOUSE_TOKENS.stage.secondary,
  muted: HOUSE_TOKENS.stage.muted,
  ...STAGE_FONTS,
  texture: 'ledger',
  grain: 0.07,
  drift: true,
  bug: null,
  chapters: [],
  chapterTag: 'stage',
  charts: true,
};

const HEX = /^#[0-9a-fA-F]{6}$/;
const hex = (v: unknown, d: string) => (typeof v === 'string' && HEX.test(v) ? v : d);

/** Mix two #RRGGBB colours (t = 0 -> a, 1 -> b). */
export const mix = (a: string, b: string, t: number): string => {
  const p = (h: string, i: number) => parseInt(h.slice(1 + i * 2, 3 + i * 2), 16);
  const c = [0, 1, 2].map((i) => Math.round(p(a, i) + (p(b, i) - p(a, i)) * t));
  return `#${c.map((x) => x.toString(16).padStart(2, '0')).join('')}`;
};

const lumOf = (h: string) => {
  const ch = [0, 1, 2].map((i) => parseInt(h.slice(1 + i * 2, 3 + i * 2), 16) / 255)
    .map((v) => (v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4)));
  return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2];
};
export const contrast = (a: string, b: string): number => {
  const [x, y] = [lumOf(a), lumOf(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
};
const toHsl = (h: string): [number, number, number] => {
  const [r, g, b] = [0, 1, 2].map((i) => parseInt(h.slice(1 + i * 2, 3 + i * 2), 16) / 255);
  const mx = Math.max(r, g, b);
  const mn = Math.min(r, g, b);
  const L = (mx + mn) / 2;
  if (mx === mn) return [0, 0, L];
  const d = mx - mn;
  const S = L > 0.5 ? d / (2 - mx - mn) : d / (mx + mn);
  const H = (mx === r ? (g - b) / d + (g < b ? 6 : 0) : mx === g ? (b - r) / d + 2 : (r - g) / d + 4) / 6;
  return [H, S, L];
};
const fromHsl = (H: number, S: number, L: number): string => {
  const f = (n: number) => {
    const k = (n + H * 12) % 12;
    const a = S * Math.min(L, 1 - L);
    return L - a * Math.max(-1, Math.min(k - 3, 9 - k, 1));
  };
  return `#${[0, 8, 4].map((n) => Math.round(f(n) * 255).toString(16).padStart(2, '0')).join('')}`;
};

/**
 * The accent's deep shade (same hue, a touch redder, saturation >= 0.82): lightness steps down until cream
 * type on it reaches 4.5:1. Mirrors studio.schemas.stage.deep_accent.
 */
export const deepen = (accent: string, cream: string): string => {
  const [H, S, L0] = toHsl(accent);
  const h = (H - 0.012 + 1) % 1;
  let l = L0;
  let out = accent;
  while (contrast(cream, out) < 4.5 && l > 0.2) {
    l -= 0.01;
    out = fromHsl(h, Math.max(S, 0.82), l);
  }
  return out;
};

/** Plan `stage` (+ brand for the bug) -> tokens; null when the plan has no stage. */
export const resolveStage = (s?: RenderStage | null, brand?: RenderBrand | null): StageTokens | null => {
  if (!s) return null;
  return tokensFrom(s, brand);
};

export const tokensFrom = (s: RenderStage = {}, brand?: RenderBrand | null): StageTokens => {
  const base = hex(s.base, DEFAULT_STAGE.base);
  const accent = hex(s.accent, DEFAULT_STAGE.accent);
  const secondary = hex(s.secondary, DEFAULT_STAGE.secondary);
  const g = Number(s.grain);
  const bugText = s.show_bug === false ? null : (s.bug || brand?.name || null);
  return {
    ...DEFAULT_STAGE,
    base,
    lift: mix(base, secondary, 0.07),
    accent,
    accentDeep: deepen(accent, secondary),
    secondary,
    muted: hex(s.muted, mix(base, secondary, 0.55)),
    texture: s.texture === 'plain' ? 'plain' : 'ledger',
    grain: Number.isFinite(g) ? Math.max(0, Math.min(0.3, g)) : DEFAULT_STAGE.grain,
    drift: s.drift ?? true,
    bug: bugText,
    chapters: [...(s.chapters ?? [])].filter((c) => c && Number.isFinite(Number(c.start_frame)))
      .sort((a, b) => a.start_frame - b.start_frame),
    chapterTag: s.chapter_tag ?? 'stage',
    charts: s.charts ?? true,
  };
};
