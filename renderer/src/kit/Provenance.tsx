import React from 'react';
import {interpolate, useCurrentFrame} from 'remotion';
import {useTheme} from './theme';

/**
 * v1.2 provenance tag: illustrative graphics and recreated documents say so on screen, so a
 * viewer can tell evidence from illustration. Sourced data needs no tag (its source line shows);
 * unsourced data is blocked by QC before publishing, not labelled.
 */
const LABEL: Record<string, string> = {illustrative: 'Illustrative', recreated: 'Recreation'};

export const ProvenanceTag: React.FC<{provenance?: string | null; corner?: 'top_right' | 'bottom_right'}> = ({
  provenance,
  corner = 'top_right',
}) => {
  const frame = useCurrentFrame();
  const {type, u, g, bottom} = useTheme();
  const label = provenance ? LABEL[provenance] : undefined;
  if (!label || !g.labels) return null;
  const o = interpolate(frame, [6, 16], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  return (
    <div
      style={{
        position: 'absolute',
        right: 64 * u,
        ...(corner === 'top_right' ? {top: 56 * u} : {top: (bottom - 40) * u}),
        opacity: o * 0.9,
        fontFamily: type.body,
        fontSize: 18 * u,
        fontWeight: 600,
        letterSpacing: '0.14em',
        textTransform: 'uppercase',
        color: '#F3F1EA',
        background: 'rgba(8,9,11,0.62)',
        border: `${1 * u}px solid rgba(255,255,255,0.28)`,
        borderRadius: 4 * u * g.radius,
        padding: `${5 * u}px ${12 * u}px`,
      }}
    >
      {label}
    </div>
  );
};
