// v3 Look: the worlds an episode is shot in (docs/LOOK.md). The style DNA (faces, type scale, line, accent grammar,
// grain, chrome, motion, captions) never changes; a world changes the ground, the light, the palette VALUES and the
// composition defaults. Every palette here comes from studio/craft/brand_tokens.json (`look.worlds`) through the
// generated brand.gen.ts, so Python (studio/look.py) and the renderer read the same colours.
//
// A world is applied by re-pointing the Stage tokens (WorldTheme): on a light world `base` is the paper and
// `secondary` is the ink, so every Stage component and kit graphic draws ink line art on paper without knowing it.
import {LOOK_TOKENS} from '../stage/brand.gen';
import {DEFAULT_STAGE, StageTokens, contrast, deepen, mix} from '../stage/tokens';

export type WorldName = 'vault' | 'desk' | 'archive' | 'map' | 'street' | 'spotlight';
export const WORLD_NAMES: WorldName[] = ['vault', 'desk', 'archive', 'map', 'street', 'spotlight'];
export type FieldName = keyof typeof LOOK_TOKENS.worlds.spotlight.fields;

/** What a beat says about its world (RenderBeat.world). */
export type WorldSpec = {
  name: WorldName;
  /** the act's temperature, -1 (cool, calm) .. +1 (hot, crisis): the story's arc in colour */
  temp?: number;
  /** Spotlight: the colour field (default: from the temperature) */
  field?: FieldName | null;
  /** Street: the photograph or still under the type */
  photo?: string | null;
  /** Street: a kicker and a title set in the house overlay treatment */
  kicker?: string | null;
  title?: string | null;
  /** the act's set piece: the world plays its bigger version (desk sequence, map flyover, ledger spread) */
  set_piece?: boolean;
  /** Desk / Archive: the props on the set ("clip", "stamp", "pen", "coffee", "tape") */
  props?: string[] | null;
  /** deterministic variation of prop placement and light */
  seed?: string | null;
  /** v3.1: the world-native composition the moment is shot as (compositions.tsx WORLD_KIT); the graphic is the fallback */
  compose?: string | null;
};

const W = LOOK_TOKENS.worlds;
const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));
export const tempOf = (spec?: Partial<WorldSpec> | null) => clamp(Number(spec?.temp ?? 0) || 0, -1, 1);

/** The Spotlight field for a temperature: cool acts cobalt / bottle, warm amber, hot oxblood. */
export const fieldFor = (temp: number): FieldName => (temp <= -0.55 ? 'cobalt' : temp < 0 ? 'bottle' : temp < 0.6 ? 'amber' : 'oxblood');

export const isLight = (spec: WorldSpec): boolean =>
  spec.name === 'spotlight' ? Boolean((W.spotlight.fields[spec.field ?? fieldFor(tempOf(spec))] as {light?: boolean}).light) : Boolean(W[spec.name].light);

/** The paper colour objects sit on in this world (photo mats, retypeset page props). */
export type WorldPalette = {
  ground: string;
  paper: string;
  ink: string;
  accent: string;
  muted: string;
  light: boolean;
};

export const worldPalette = (spec: WorldSpec): WorldPalette => {
  const t = tempOf(spec);
  switch (spec.name) {
    case 'vault': {
      const g = t >= 0 ? mix(W.vault.ground, W.vault.ground_hot, t) : mix(W.vault.ground, W.vault.ground_cool, -t);
      return {ground: g, paper: W.vault.ink, ink: W.vault.ink, accent: W.vault.accent, muted: W.vault.muted, light: false};
    }
    case 'desk':
      return {ground: t >= 0 ? W.desk.ground : mix(W.desk.ground, W.desk.ground_cool, -t), paper: W.desk.paper, ink: W.desk.ink,
        accent: W.desk.accent, muted: W.desk.muted, light: true};
    case 'archive': {
      const g = mix(W.archive.ground, W.archive.ground_hot, clamp(0.25 + 0.6 * t, 0, 1));
      return {ground: g, paper: g, ink: W.archive.ink, accent: W.archive.accent, muted: W.archive.muted, light: true};
    }
    case 'map':
      return {ground: W.map.ground, paper: W.map.ground, ink: W.map.ink, accent: W.map.accent, muted: W.map.muted, light: true};
    case 'street':
      return {ground: '#0B0D10', paper: '#F4EFE6', ink: W.street.ink, accent: W.street.accent, muted: mix(W.street.ink, '#000000', 0.35), light: false};
    case 'spotlight': {
      const f = W.spotlight.fields[spec.field ?? fieldFor(t)] as {field: string; ink: string; accent: string; light?: boolean};
      return {ground: f.field, paper: f.light ? '#FBF7EE' : f.ink, ink: f.ink, accent: f.accent, muted: mix(f.ink, f.field, 0.45), light: Boolean(f.light)};
    }
  }
};

/**
 * The Stage tokens inside a world. Dark worlds keep the house mapping (base = ground, secondary = cream type);
 * light worlds invert it (base = paper, secondary = ink). The accent keeps its job everywhere; its deep shade is
 * recomputed so cream type on it still reaches 4.5:1.
 */
export const worldTokens = (spec: WorldSpec, house: StageTokens = DEFAULT_STAGE): StageTokens => {
  const p = worldPalette(spec);
  const base = p.light ? p.paper : p.ground;
  const cream = '#FFFCF5';
  // the amber field's "accent" is ink: the field itself is the statement, the mark is the ink underline
  const accentDeep = contrast(cream, p.accent) >= 4.5 ? p.accent : deepen(p.accent, cream);
  return {
    ...house,
    base,
    lift: p.light ? mix(base, '#FFFFFF', 0.35) : mix(base, p.ink, 0.07),
    accent: p.accent,
    accentDeep,
    secondary: p.ink,
    muted: p.muted,
    paper: p.light ? mix(p.paper, '#FFFFFF', 0.4) : house.secondary,
    texture: 'plain',
  };
};

/** Props a component should take in a world (the component never knows about worlds). */
export const adaptProps = (spec: WorldSpec, component: string, props: Record<string, unknown>): Record<string, unknown> => {
  const out = {...props};
  if (component === 'hero_number') {
    // the accent FIELD belongs to the Spotlight; in every other world the figure is ink (or cream) on the ground
    out.tone = spec.name === 'spotlight' && !isLight(spec) ? 'accent' : 'ink';
    if (spec.name === 'spotlight') out.ghost = null;
  }
  if (component === 'running_ledger' || component === 'scale_chart' || component === 'unit_grid' ||
      component === 'calendar') {
    // the number moves are world-agnostic: the world is the ground; the accent field is the dark Spotlight's alone
    out.tone = spec.name === 'spotlight' && !isLight(spec) ? 'accent' : 'ink';
  }
  if (component === 'photo_prop' && isLight(spec) && !out.style) out.style = 'print';
  if (component === 'doc_quote' && spec.name === 'street') out.thumb_src = undefined;
  return out;
};
