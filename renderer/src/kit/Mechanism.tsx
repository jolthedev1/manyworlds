import React from 'react';
import {AbsoluteFill, OffthreadVideo} from 'remotion';
import {Backdrop, resolveSrc, SourceNote} from './common';
import {ChartHeader} from './Header';

type MechanismProps = {
  template?: string;
  kicker?: string;
  title?: string;
  subtitle?: string;
  source?: string;
  clip?: string; // set by the studio: the transparent Manim render of this beat
};

/**
 * v2.0 mechanism kit: an animated explanation (flow, breakdown, cycle, transform, curve_shift).
 * Manim draws only the diagram, into a transparent clip; the page, header and source line are the
 * same components every chart uses, so the beat cannot drift from the brand.
 */
export const Mechanism: React.FC<{props: MechanismProps; duration: number}> = ({props, duration}) => (
  <Backdrop duration={duration}>
    <ChartHeader kicker={props.kicker} title={props.title} subtitle={props.subtitle} />
    {props.clip ? (
      <AbsoluteFill>
        <OffthreadVideo src={resolveSrc(props.clip)} transparent muted style={{width: '100%', height: '100%'}} />
      </AbsoluteFill>
    ) : null}
    <SourceNote text={props.source} />
  </Backdrop>
);
