import React from 'react';
import {CalculateMetadataFunction, Composition} from 'remotion';
import demoPlan from '../public/demo/demo-plan.json';
import {RenderPlan} from './types';
import {Video} from './Video';

const calculateMetadata: CalculateMetadataFunction<RenderPlan> = ({props}) => ({
  width: props.width ?? 1920,
  height: props.height ?? 1080,
  fps: props.fps ?? 30,
  durationInFrames: Math.max(1, props.duration_frames),
});

export const RemotionRoot: React.FC = () => (
  <Composition
    id="Video"
    component={Video}
    // The demo plan is the default so `npx remotion studio` previews something useful;
    // render.mjs always passes the real plan as inputProps.
    defaultProps={demoPlan as unknown as RenderPlan}
    calculateMetadata={calculateMetadata}
    width={1920}
    height={1080}
    fps={30}
    durationInFrames={300}
  />
);
