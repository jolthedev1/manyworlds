import React, {createContext, useContext} from 'react';
import {useVideoConfig} from 'remotion';
import {DEFAULT_PALETTE, DEFAULT_TYPOGRAPHY, Palette, RenderBrand, RenderGraphics, RenderTexture, Typography} from '../types';
import {DEFAULT_STAGE, StageTokens} from './stage/tokens';

/** v1.2 graphics treatment as multipliers on the kit's authored values (1 = kit default). */
export type GraphicsScale = {line: number; radius: number; labels: boolean};
const DEFAULT_G: GraphicsScale = {line: 1, radius: 1, labels: true};
const resolveGraphics = (g?: RenderGraphics | null): GraphicsScale => {
  const n = (v: unknown, d: number) => (Number.isFinite(Number(v)) ? Number(v) : d);
  if (!g) return DEFAULT_G;
  return {
    line: Math.max(0.3, Math.min(4, n(g.line_weight, 3) / 3)),
    radius: Math.max(0, Math.min(6, n(g.corner_radius, 6) / 6)),
    labels: g.label_provenance ?? true,
  };
};

export type ResolvedTexture = Required<RenderTexture>;

type ThemeValue = {
  palette: Palette;
  type: Typography;
  captionSafe: boolean;
  /** v1.1 global finishing layer, or null (1.0 look: each kit card has its own grain). */
  texture: ResolvedTexture | null;
  g: GraphicsScale;
  /** v1.9 channel identity, or null (neutral kit). */
  brand: RenderBrand | null;
  /** True inside a full-screen graphic drawn on the brand's paper card. */
  paper: boolean;
  /** v2.5 the plan's Stage tokens, or null (no stage: paper/neutral kit as before). */
  stage: StageTokens | null;
  /** v2.5 true inside a full-screen graphic drawn on the Stage. */
  onStage: boolean;
};

const ThemeContext = createContext<ThemeValue>({
  palette: DEFAULT_PALETTE,
  type: DEFAULT_TYPOGRAPHY,
  captionSafe: false,
  texture: null,
  g: DEFAULT_G,
  brand: null,
  paper: false,
  stage: null,
  onStage: false,
});

export const ThemeProvider: React.FC<{
  palette?: Partial<Palette>;
  typography?: Partial<Typography>;
  /** True when captions are burned in: kit layouts keep clear of the subtitle zone. */
  captionSafe?: boolean;
  texture?: ResolvedTexture | null;
  graphics?: RenderGraphics | null;
  brand?: RenderBrand | null;
  stage?: StageTokens | null;
  children: React.ReactNode;
}> = ({palette, typography, captionSafe = false, texture = null, graphics = null, brand = null, stage = null, children}) => {
  const value: ThemeValue = {
    palette: {...DEFAULT_PALETTE, ...(palette ?? {})},
    type: {...DEFAULT_TYPOGRAPHY, ...(typography ?? {})},
    captionSafe,
    texture,
    g: resolveGraphics(graphics),
    brand: brand ?? null,
    paper: false,
    stage: stage ?? null,
    onStage: false,
  };
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
};

/**
 * Theme plus layout units. All kit sizes are authored for 1920x1080 and multiplied
 * by `u`, so the same plan renders correctly at 1280x720 or 3840x2160.
 */
/** v2.1: luminance of a #RRGGBB colour (0..1). */
export const luma = (hex: string): number => {
  const h = hex.replace('#', '');
  if (h.length < 6) return 0.5;
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16) / 255);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};

/** v2.1: type that sits over footage on a dark plate must be light, whatever the palette (a light
 * "paper" palette has dark text). The lighter of the palette's text and background colours. */
export const overFootage = (palette: {text: string; background: string}): string =>
  luma(palette.text) >= luma(palette.background) ? palette.text : palette.background;

export const useTheme = () => {
  const ctx = useContext(ThemeContext);
  const {width, height, fps} = useVideoConfig();
  const u = Math.min(width / 1920, height / 1080);
  // Lowest y (in 1080-reference units) that kit content may use.
  const bottom = ctx.captionSafe ? 840 : 970;
  return {...ctx, u, width, height, fps, bottom};
};

/** The brand's paper colours with defaults. */
export const paperColours = (brand: RenderBrand | null) => ({
  paper: brand?.paper?.paper ?? '#EEE8DC',
  surface: brand?.paper?.surface ?? '#F6F2EA',
  ink: brand?.paper?.ink ?? '#17191E',
  muted: brand?.paper?.muted ?? '#6E6A62',
  rule: brand?.paper?.rule ?? '#CFC6B4',
  margin: brand?.paper?.margin ?? brand?.pen ?? '#D8452B',
});

/**
 * v1.9: a full-screen graphic on a brand with `card: "paper"` is drawn on the paper page: the
 * palette is re-pointed (background = paper, text = ink, accent = pen) so every kit component
 * follows without knowing about brands. Over footage (backdrop/overlays) nothing changes.
 */
export const PaperTheme: React.FC<{children: React.ReactNode}> = ({children}) => {
  const ctx = useContext(ThemeContext);
  if (!ctx.brand || ctx.brand.card !== 'paper') return <>{children}</>;
  const c = paperColours(ctx.brand);
  const pen = ctx.brand.pen ?? c.margin;
  const value: ThemeValue = {
    ...ctx,
    paper: true,
    palette: {
      ...ctx.palette,
      background: c.paper,
      surface: c.surface,
      text: c.ink,
      muted: c.muted,
      accent: pen,
      negative: pen,
    },
  };
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
};

/** v2.5: the Stage tokens in effect (the plan's, else the house defaults). */
export const useStage = (): StageTokens => useContext(ThemeContext).stage ?? DEFAULT_STAGE;

/**
 * v2.5 Stage: a full-screen graphic sits on the Stage. The palette and type are re-pointed to the Stage
 * tokens (background = ink navy, text = paper cream, accent = the one accent; heading/numeric = the display
 * face, body/label = tracked label sans) so every existing kit component (charts, cards) follows without
 * knowing about the stage, and `Backdrop` draws the Stage instead of a flat or paper ground.
 * `force` puts a Stage component on the stage even when the plan has no `stage` (house defaults).
 */
export const StageTheme: React.FC<{children: React.ReactNode; force?: boolean}> = ({children, force = false}) => {
  const ctx = useContext(ThemeContext);
  if (!force && (!ctx.stage || !ctx.stage.charts)) return <>{children}</>;
  if (ctx.onStage) return <>{children}</>;
  return <ThemeContext.Provider value={stageValue(ctx, ctx.stage ?? DEFAULT_STAGE)}>{children}</ThemeContext.Provider>;
};

/**
 * v3 Look: a world (renderer/src/kit/worlds) re-points the Stage tokens for everything inside it (a light world's
 * base is its paper, its secondary the ink), exactly as StageTheme points the kit at the Stage. Nested StageThemes
 * pass through, so every Stage component and kit graphic follows the world without knowing about it.
 */
export const WorldTheme: React.FC<{stage: StageTokens; children: React.ReactNode}> = ({stage, children}) => {
  const ctx = useContext(ThemeContext);
  return <ThemeContext.Provider value={stageValue(ctx, stage)}>{children}</ThemeContext.Provider>;
};

const stageValue = (ctx: ThemeValue, st: StageTokens): ThemeValue => {
  const value: ThemeValue = {
    ...ctx,
    paper: false,
    onStage: true,
    stage: st,
    palette: {
      ...ctx.palette,
      background: st.base,
      surface: st.lift,
      text: st.secondary,
      muted: st.muted,
      accent: st.accent,
      accent_2: st.secondary,
      negative: st.accent,
    },
    type: {
      ...ctx.type,
      heading: st.display,
      body: st.label,
      numeric: st.display,
      heading_weight: 400,
      heading_tracking: '-0.01em',
      label: st.label,
    },
  };
  return value;
};
