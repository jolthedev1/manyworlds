// v3 Look: a beat set in a world. The world draws its ground under the content and its light, props and grain over
// it, and re-points the Stage tokens (WorldTheme) so the content draws in the world's palette. Inside a world the
// Stage components skip their own navy backdrop (WorldSceneProvider), so ANY component can sit in ANY world.
//
// The Vault is the house Stage itself: it only shifts the navy with the act's temperature and lets the components
// draw their own backdrop, exactly as before.
import React from 'react';
import {AbsoluteFill} from 'remotion';
import {WorldSceneProvider} from '../../motion/context';
import {useStage, WorldTheme} from '../theme';
import {STREET_FILTER, StreetGrade, WorldGround, WorldOver} from './grounds';
import {WorldSpec, adaptProps, worldPalette, worldTokens} from './looks';

export const WorldFrame: React.FC<{spec: WorldSpec; duration: number; component?: string; children: React.ReactNode}> = ({
  spec,
  duration,
  component,
  children,
}) => {
  const house = useStage();
  const tokens = worldTokens(spec, house);
  if (spec.name === 'vault') {
    return <WorldTheme stage={{...tokens, texture: house.texture, paper: undefined}}>{children}</WorldTheme>;
  }
  const p = worldPalette(spec);
  return (
    <AbsoluteFill style={{overflow: 'hidden'}}>
      <WorldTheme stage={tokens}>
        <WorldGround spec={spec} p={p} duration={duration} />
        <WorldSceneProvider>
          <AbsoluteFill>{children}</AbsoluteFill>
        </WorldSceneProvider>
        <WorldOver spec={spec} p={p} duration={duration} component={component} />
      </WorldTheme>
    </AbsoluteFill>
  );
};

/** Real footage or a photograph in the Street world: the house grade and the house type over the picture. */
export const WorldMedia: React.FC<{spec: WorldSpec; duration: number; children: React.ReactNode}> = ({spec, duration, children}) => {
  const house = useStage();
  const st = {...spec, name: 'street' as const};
  return (
    <AbsoluteFill style={{overflow: 'hidden'}}>
      <AbsoluteFill style={{filter: STREET_FILTER}}>{children}</AbsoluteFill>
      <StreetGrade spec={st} />
      <WorldTheme stage={worldTokens(st, house)}>
        <WorldOver spec={st} p={worldPalette(st)} duration={duration} />
      </WorldTheme>
    </AbsoluteFill>
  );
};

/** The props a component takes in its world (see looks.adaptProps). */
export const worldProps = (spec: WorldSpec | null | undefined, component: string, props: Record<string, unknown>) =>
  spec ? adaptProps(spec, component, props) : props;
