// v3.2 Look: the active world, for components that draw physical objects. WorldTheme already re-points the Stage
// tokens (ground, ink, accent), which is all a chart needs; a component that draws a PROP (a sheet of paper, a
// ticket, a receipt, a ledger page) also needs to know what an object looks like lying in this world: the paper it is
// printed on, the ink, the rule colour, the shadow the world's key light casts, and whether the world draws its own
// ground under it. `useWorld()` answers that for every world, and for a beat with no world (the house Stage).
import React, {createContext, useContext} from 'react';
import {LOOK_TOKENS} from '../stage/brand.gen';
import {mix} from '../stage/tokens';
import {useStage} from '../theme';
import {WorldName, WorldPalette, WorldSpec, worldPalette} from './looks';
import type {GroundBox} from './grounds';

const Ctx = createContext<WorldSpec | null>(null);

export const ActiveWorld: React.FC<{spec: WorldSpec | null | undefined; children: React.ReactNode}> = ({spec, children}) => (
  <Ctx.Provider value={spec ?? null}>{children}</Ctx.Provider>
);

const BoxCtx = createContext<GroundBox | null>(null);

/** The box the world's ground lays the component in (the Desk's page; null when the ground is the whole frame). The
 * ground fits the component's layout into it already (GroundContent); a component reads it only to know its sheet. */
export const GroundBoxProvider: React.FC<{box: GroundBox | null; children: React.ReactNode}> = ({box, children}) => (
  <BoxCtx.Provider value={box}>{children}</BoxCtx.Provider>
);
export const useGroundBox = (): GroundBox | null => useContext(BoxCtx);

export type WorldObject = {
  /** the world this beat is set in ('vault' when the plan gave none) */
  name: WorldName;
  spec: WorldSpec | null;
  palette: WorldPalette;
  /** a printed object lying in this world: its paper, ink, faint rule and the accent mark */
  paper: string;
  ink: string;
  rule: string;
  accent: string;
  /** the cast shadow of the world's key light (upper left) */
  shadow: string;
  /** the world draws its own ground (light worlds, the Spotlight); else the component paints `palette.ground` */
  grounded: boolean;
  light: boolean;
  /** seed for deterministic variation (the beat's id when the plan gave one) */
  seed: string;
};

const A = LOOK_TOKENS.worlds.archive;
const D = LOOK_TOKENS.worlds.desk;

export const useWorld = (): WorldObject => {
  const spec = useContext(Ctx);
  const st = useStage();
  const name: WorldName = spec?.name ?? 'vault';
  const palette: WorldPalette =
    spec && name !== 'vault'
      ? worldPalette(spec)
      : {ground: st.base, paper: st.secondary, ink: st.secondary, accent: st.accent, muted: st.muted, light: false};
  // paper on a dark ground is the house cream under the key light; on a light world it is the world's own paper
  const paper =
    name === 'desk' ? D.paper : name === 'archive' ? mix(A.paper, '#FFFFFF', 0.25) : name === 'map' ? mix(palette.ground, '#FFFFFF', 0.45)
      : palette.light ? mix(palette.paper, '#FFFFFF', 0.2) : mix(LOOK_TOKENS.worlds.vault.ink, '#FFFFFF', 0.18);
  const ink = palette.light ? palette.ink : A.ink;
  // the accent grammar holds: the world's accent, deepened when it would vanish on paper (the amber field's accent is ink)
  const accent = name === 'spotlight' && palette.accent.toUpperCase() === '#1B1A17' ? A.accent : palette.accent;
  return {
    name,
    spec,
    palette,
    paper,
    ink,
    rule: mix(paper, ink, 0.16),
    accent,
    shadow: palette.light ? 'rgba(40,25,10,0.34)' : 'rgba(0,0,0,0.55)',
    grounded: Boolean(spec && name !== 'vault'),
    light: palette.light,
    seed: String(spec?.seed ?? name),
  };
};
