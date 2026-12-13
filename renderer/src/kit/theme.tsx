import React, {createContext, useContext} from 'react';
import {useVideoConfig} from 'remotion';
import {DEFAULT_PALETTE, DEFAULT_TYPOGRAPHY, Palette, RenderGraphics, RenderTexture, Typography} from '../types';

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
};

const ThemeContext = createContext<ThemeValue>({
  palette: DEFAULT_PALETTE,
  type: DEFAULT_TYPOGRAPHY,
  captionSafe: false,
  texture: null,
  g: DEFAULT_G,
});

export const ThemeProvider: React.FC<{
  palette?: Partial<Palette>;
  typography?: Partial<Typography>;
  /** True when captions are burned in: kit layouts keep clear of the subtitle zone. */
  captionSafe?: boolean;
  texture?: ResolvedTexture | null;
  graphics?: RenderGraphics | null;
  children: React.ReactNode;
}> = ({palette, typography, captionSafe = false, texture = null, graphics = null, children}) => {
  const value: ThemeValue = {
    palette: {...DEFAULT_PALETTE, ...(palette ?? {})},
    type: {...DEFAULT_TYPOGRAPHY, ...(typography ?? {})},
    captionSafe,
    texture,
    g: resolveGraphics(graphics),
  };
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
};

/**
 * Theme plus layout units. All kit sizes are authored for 1920x1080 and multiplied
 * by `u`, so the same plan renders correctly at 1280x720 or 3840x2160.
 */
export const useTheme = () => {
  const ctx = useContext(ThemeContext);
  const {width, height, fps} = useVideoConfig();
  const u = Math.min(width / 1920, height / 1080);
  // Lowest y (in 1080-reference units) that kit content may use.
  const bottom = ctx.captionSafe ? 840 : 970;
  return {...ctx, u, width, height, fps, bottom};
};
