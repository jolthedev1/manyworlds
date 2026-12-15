import React from 'react';
import {Kicker, Rise, WordReveal} from './common';
import {useTheme} from './theme';

/** Title block shared by charts/lists: kicker, title, subtitle at the top-left. */
export const ChartHeader: React.FC<{
  kicker?: string;
  title?: string;
  subtitle?: string;
  left?: number;
  top?: number;
  maxWidth?: number;
}> = ({kicker, title, subtitle, left = 140, top = 96, maxWidth = 1300}) => {
  const {palette, type, u} = useTheme();
  if (!title && !subtitle && !kicker) return null;
  return (
    <div style={{position: 'absolute', left: left * u, top: top * u, maxWidth: maxWidth * u}}>
      {kicker ? <Kicker text={kicker} style={{marginBottom: 18 * u}} /> : null}
      {title ? (
        <div
          style={{
            fontFamily: type.heading,
            fontSize: 76 * u,
            lineHeight: 1.04,
            fontWeight: type.heading_weight ?? 400,
            letterSpacing: type.heading_tracking ?? '-0.01em',
            color: palette.text,
          }}
        >
          <WordReveal text={title} delay={2} stagger={2} />
        </div>
      ) : null}
      {subtitle ? (
        <Rise delay={10} style={{marginTop: 14 * u}}>
          <div style={{fontFamily: type.body, fontSize: 28 * u, color: palette.muted, lineHeight: 1.4}}>
            {subtitle}
          </div>
        </Rise>
      ) : null}
    </div>
  );
};
