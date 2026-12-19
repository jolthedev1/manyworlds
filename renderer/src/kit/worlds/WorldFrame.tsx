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
import {GroundContent, STREET_FILTER, StreetGrade, WorldGround, WorldOver, groundBox} from './grounds';
import {WorldSpec, adaptProps, worldPalette, worldTokens} from './looks';
import {WORLD_KIT} from './compositions';
import {ActiveWorld, GroundBoxProvider} from './active';

export const WorldFrame: React.FC<{spec: WorldSpec; duration: number; component?: string; props?: Record<string, unknown> | null; children: React.ReactNode}> = ({
  spec,
  duration,
  component,
  props,
  children,
}) => {
  return (
    <ActiveWorld spec={spec}>
      <WorldBody spec={spec} duration={duration} component={component} props={props}>
        {children}
      </WorldBody>
    </ActiveWorld>
  );
};

const WorldBody: React.FC<{spec: WorldSpec; duration: number; component?: string; props?: Record<string, unknown> | null; children: React.ReactNode}> = ({
  spec,
  duration,
  component,
  props,
  children,
}) => {
  const house = useStage();
  const tokens = worldTokens(spec, house);
  // v3.1: a world-native composition shoots the moment its own way (the graphic is only the fallback)
  const comp = spec.compose ? WORLD_KIT[spec.compose] : undefined;
  if (comp) {
    const p = worldPalette(spec);
    const C = comp.C;
    return (
      <AbsoluteFill style={{overflow: 'hidden'}}>
        <WorldTheme stage={tokens}>
          <WorldGround spec={spec} p={p} duration={duration} bare={comp.bare} />
          <WorldSceneProvider>
            <C props={props ?? {}} duration={duration} spec={spec} />
            {comp.balance ? <div data-balance={comp.balance} style={{display: 'none'}} /> : null}
          </WorldSceneProvider>
          <WorldOver spec={spec} p={p} duration={duration} component={component} bare={comp.bare} />
        </WorldTheme>
      </AbsoluteFill>
    );
  }
  if (spec.name === 'vault') {
    return <WorldTheme stage={{...tokens, texture: house.texture, paper: undefined}}>{children}</WorldTheme>;
  }
  const p = worldPalette(spec);
  // a macro insert IS the set: the world keeps its material and light, not its props (no clip floating over a close-up)
  const bare = component === 'macro_insert';
  // a ground with a sheet (the Desk's page) publishes the box its component is laid in: nothing leaves the paper
  const box = groundBox(spec, {bare});
  return (
    <AbsoluteFill style={{overflow: 'hidden'}}>
      <WorldTheme stage={tokens}>
        <WorldGround spec={spec} p={p} duration={duration} bare={bare} />
        <WorldSceneProvider>
          <GroundBoxProvider box={box}>
            <GroundContent box={box}>
              <AbsoluteFill>{children}</AbsoluteFill>
            </GroundContent>
          </GroundBoxProvider>
        </WorldSceneProvider>
        <WorldOver spec={spec} p={p} duration={duration} component={component} bare={bare} />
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
